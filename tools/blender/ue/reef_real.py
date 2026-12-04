"""Salt Horizon — realistic reef for UE5 (T24, replaces the T19 corals and sponge).

    python tools/blender/ue/reef_real.py [--out SourceArt/Models] [--tex 2048] [names...]

Real geometry first (all Nanite):
- branching corals grow as skeletons (random walk with phototropism and branching), are
  fused into one watertight surface by voxel remesh (rounded tips, smooth forks), then get
  every corallite as a displaced cup on a 0.5 mm mesh;
- brain coral: Gray-Scott reaction-diffusion on a dense dome gives the meandering valleys;
- barrel sponge: revolved shell with irregular knobby flanges, thick rim and cavity;
- colour lives in a vertex colour attribute (growth tips, valleys, ridge crests, dead base,
  algae), baked with AO into BC / N / ORM by ue_export.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import bmesh  # noqa: E402
import numpy as np  # noqa: E402
from scipy import sparse  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from hero_lib import MeshBuilder, reset_scene, tube  # noqa: E402
from ue_export import export_asset  # noqa: E402


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def mix(a, b, f):
    f = np.asarray(f, np.float64)
    if f.ndim:
        f = f[..., None]
    return np.asarray(a) * (1 - f) + np.asarray(b) * f


# ---------------------------------------------------------------- mesh utilities


def verts_of(o):
    n = len(o.data.vertices)
    v = np.empty(n * 3, np.float64)
    o.data.vertices.foreach_get("co", v)
    return v.reshape(-1, 3)


def set_verts(o, v):
    o.data.vertices.foreach_set("co", v.astype(np.float32).ravel())
    o.data.update()


def normals_of(o):
    o.data.update()
    n = len(o.data.vertices)
    nn = np.empty(n * 3, np.float64)
    o.data.vertices.foreach_get("normal", nn)
    return nn.reshape(-1, 3)


def apply_mod(o, kind, **kw):
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    m = o.modifiers.new(kind.lower(), kind)
    for k, v in kw.items():
        setattr(m, k, v)
    bpy.ops.object.modifier_apply(modifier=m.name)
    return o


def _adj(o):
    e = edges_of(o)
    n = len(o.data.vertices)
    return sparse.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(n, n)).tocsr()


def edges_of(o):
    e = np.empty(len(o.data.edges) * 2, np.int64)
    o.data.edges.foreach_get("vertices", e)
    return e.reshape(-1, 2)


def smart_uv(o, angle=60, margin=0.003):
    """Unwrap the smooth base shape before the fine displacement, so islands stay large."""
    me = o.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name="UVMap")
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(angle), island_margin=margin, area_weight=0.0)
    bpy.ops.object.mode_set(mode="OBJECT")


def keep_largest(o):
    """Drop stray islands left by the voxel remesh."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    seen, comps = set(), []
    for v0 in bm.verts:
        if v0.index in seen:
            continue
        stack, comp = [v0], []
        seen.add(v0.index)
        while stack:
            v = stack.pop()
            comp.append(v)
            for e in v.link_edges:
                w = e.other_vert(v)
                if w.index not in seen:
                    seen.add(w.index)
                    stack.append(w)
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    drop = [v for c in comps[1:] if len(c) < len(comps[0]) * 0.02 for v in c]
    bmesh.ops.delete(bm, geom=drop, context="VERTS")
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def laplacian_smooth(o, iters=2, lam=0.5):
    v = verts_of(o)
    e = edges_of(o)
    n = len(v)
    A = sparse.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(n, n)).tocsr()
    deg = np.asarray(A.sum(1)).ravel()
    for _ in range(iters):
        avg = (A @ v) / np.maximum(deg, 1)[:, None]
        v = v + lam * (avg - v)
    set_verts(o, v)


def set_colors(o, col, name="Col"):
    me = o.data
    if name in me.color_attributes:
        me.color_attributes.remove(me.color_attributes[name])
    a = me.color_attributes.new(name, "FLOAT_COLOR", "POINT")
    c = np.ones((len(col), 4), np.float32)
    c[:, :3] = np.clip(col, 0, 1) ** 2.2          # sRGB-ish authoring -> linear
    a.data.foreach_set("color", c.ravel())


def set_scalar(o, val, name):
    me = o.data
    if name in me.attributes:
        me.attributes.remove(me.attributes[name])
    a = me.attributes.new(name, "FLOAT", "POINT")
    a.data.foreach_set("value", np.asarray(val, np.float32))


def vcol_material(name, micro=0.0004, micro_scale=900.0):
    """Base colour and roughness from attributes, a whisper of micro bump."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    ca = nt.nodes.new("ShaderNodeAttribute")
    ca.attribute_name = "Col"
    nt.links.new(ca.outputs["Color"], bs.inputs["Base Color"])
    ra = nt.nodes.new("ShaderNodeAttribute")
    ra.attribute_name = "Rough"
    nt.links.new(ra.outputs["Fac"], bs.inputs["Roughness"])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = micro_scale
    nz.inputs["Detail"].default_value = 4.0
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Distance"].default_value = micro
    b.inputs["Strength"].default_value = 0.6
    nt.links.new(nz.outputs["Fac"], b.inputs["Height"])
    nt.links.new(b.outputs["Normal"], bs.inputs["Normal"])
    return m


def value_noise3(p, scale, seed, octaves=3):
    """Cheap smooth 3D noise for vertex arrays (trilinear value noise, fBm)."""
    rng = np.random.default_rng(seed)
    out = np.zeros(len(p))
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        g = rng.random((32, 32, 32))
        q = p * scale * (2 ** o) + rng.random(3) * 32
        i = np.floor(q).astype(np.int64)
        f = q - i
        f = f * f * (3 - 2 * f)
        acc = 0.0
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                    acc = acc + w * g[(i[:, 0] + dx) % 32, (i[:, 1] + dy) % 32, (i[:, 2] + dz) % 32]
        out += acc * amp
        tot += amp
        amp *= 0.5
    return out / tot * 2 - 1


def poisson_on_surface(v, spacing, seed):
    """Roughly even points among the vertices (dart throwing over a shuffled vertex list)."""
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(v))
    cell = spacing / math.sqrt(3)
    keys = np.floor(v[order] / cell).astype(np.int64)
    _, first = np.unique(keys, axis=0, return_index=True)
    cand = v[order[first]]
    tree = cKDTree(cand)
    keep = np.ones(len(cand), bool)
    for i, nb in enumerate(tree.query_ball_point(cand, spacing * 0.85)):
        if keep[i]:
            for j in nb:
                if j > i:
                    keep[j] = False
    return cand[keep]


# ---------------------------------------------------------------- branching skeletons


def grow(seed, roots, step, max_len, branch_p, branch_ang, up_bias, out_bias, wobble, radius_fn, min_z=0.0, max_tips=400):
    """Random-walk branch growth. Returns a list of (points (n,3), radii (n,)) and tip points."""
    rng = np.random.default_rng(seed)
    stack = [(np.array(p, float), np.array(d, float) / np.linalg.norm(d), 0, L) for p, d, L in roots]
    branches, tips = [], []
    while stack and len(tips) < max_tips:
        p, d, depth, L = stack.pop()
        pts = [p.copy()]
        n_seg = max(2, int(L / step))
        for k in range(n_seg):
            horiz = np.array([p[0], p[1], 0.0])
            hn = np.linalg.norm(horiz)
            outward = horiz / hn if hn > 1e-6 else np.zeros(3)
            d = d + rng.normal(0, wobble, 3) + np.array([0, 0, up_bias]) + outward * out_bias
            d /= np.linalg.norm(d)
            p = p + d * step
            if p[2] < min_z:
                p[2] = min_z
                d[2] = abs(d[2]) + 0.2
            pts.append(p.copy())
            if k > 1 and k < n_seg - 1 and rng.random() < branch_p:
                ax = np.cross(d, rng.normal(0, 1, 3))
                ax /= np.linalg.norm(ax)
                a = math.radians(branch_ang + rng.normal(0, 8))
                nd = d * math.cos(a) + np.cross(ax, d) * math.sin(a)
                rest = (n_seg - k) * step
                stack.append((p.copy(), nd, depth + 1, rest * rng.uniform(0.45, 0.9)))
        pts = np.array(pts)
        s = np.linspace(0, 1, len(pts))
        branches.append((pts, radius_fn(depth, s)))
        tips.append((pts[-1], (pts[-1] - pts[-2]) / max(1e-9, np.linalg.norm(pts[-1] - pts[-2]))))
    return branches, tips


def skeleton_mesh(branches, tips, tip_r, sides=14):
    mb = MeshBuilder()
    for pts, rad in branches:
        if len(pts) >= 2:
            tube(mb, pts, rad, 0, sides=sides, cap_end=True, cap_start=True)
    o = mb.build("coral", [bpy.data.materials.new("tmp")])
    # rounded tips: spheres fused by the remesh
    for (p, d), r in zip(tips, tip_r):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=r, location=tuple(p))
    objs = [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for ob in objs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.join()
    return o


def corallite_displace(o, spacing, height, radius, seed, axis_fn=None, mask=None):
    """Raise a cup-shaped corallite at every Poisson point: a rim with a pit in the middle."""
    v = verts_of(o)
    nrm = normals_of(o)
    centres = poisson_on_surface(v, spacing, seed)
    tree = cKDTree(centres)
    d, idx = tree.query(v, k=3)
    disp = np.zeros(len(v))
    rid = np.zeros(len(v))
    for j in range(3):
        x = d[:, j] / radius
        cup = np.exp(-((x - 0.62) / 0.33) ** 2) - 0.85 * np.exp(-(x / 0.32) ** 2)   # rim and pit
        cup *= x < 1.6
        disp = np.maximum(disp, cup) if j == 0 else disp + np.where(cup > disp, (cup - disp) * 0.5, 0)
        rid = np.maximum(rid, np.exp(-((x - 0.62) / 0.25) ** 2))
    if mask is not None:
        disp *= mask
        rid *= mask
    set_verts(o, v + nrm * (disp * height)[:, None])
    return disp, rid


# ---------------------------------------------------------------- staghorn


def build_staghorn(out, tex):
    reset_scene()
    rng = np.random.default_rng(5)
    roots = []
    for k in range(11):
        a = k / 11 * math.tau + rng.normal(0, 0.25)
        tilt = rng.uniform(0.25, 0.6)
        d = np.array([math.cos(a) * tilt, math.sin(a) * tilt, 1.0])
        r0 = rng.uniform(0.0, 0.06)
        roots.append(((math.cos(a) * r0, math.sin(a) * r0, 0.0), d, rng.uniform(0.28, 0.46)))

    def rad(depth, s):
        r0 = 0.0125 if depth == 0 else 0.0105 - 0.0008 * min(depth, 3)
        return r0 * (1.0 - 0.18 * s)

    branches, tips = grow(5, roots, step=0.016, max_len=0.4, branch_p=0.16, branch_ang=38, up_bias=0.07, out_bias=0.025,
                          wobble=0.14, radius_fn=rad, min_z=0.01)
    tip_r = [rad(1, 1.0) * 1.02 for _ in tips]
    o = skeleton_mesh(branches, tips, tip_r)
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.0024, adaptivity=0.0)
    laplacian_smooth(o, 3, 0.5)
    smart_uv(o, 55)
    apply_mod(o, "SUBSURF", levels=1, render_levels=1)
    v = verts_of(o)
    tip_pts = np.array([t[0] for t in tips])
    td, _ = cKDTree(tip_pts).query(v)
    # axial corallite pit at each tip, radial corallites everywhere else (smaller near the base)
    base = smooth(0.02, 0.06, v[:, 2])
    disp, rim = corallite_displace(o, spacing=0.0048, height=0.0021, radius=0.0026, seed=7, mask=0.35 + 0.65 * base)
    v = verts_of(o)
    nrm = normals_of(o)
    pit = np.exp(-(td / 0.0035) ** 2)
    set_verts(o, v - nrm * (pit * 0.003)[:, None])
    n1 = value_noise3(v, 18, 3)
    n2 = value_noise3(v, 90, 4)
    tipf = smooth(0.022, 0.004, td)
    col = mix((0.60, 0.45, 0.28), (0.68, 0.53, 0.33), 0.5 + 0.5 * n1)
    col = mix(col, (0.93, 0.90, 0.82), tipf)                                      # pale growth tips
    col = mix(col, col * 1.18, rim * 0.6)                                         # corallite rims catch light
    col = mix(col, col * 0.62, smooth(0.2, 0.6, disp) * 0)
    dead = smooth(0.07, 0.015, v[:, 2])
    col = mix(col, mix((0.42, 0.44, 0.36), (0.55, 0.52, 0.44), 0.5 + 0.5 * n2), dead * 0.85)
    col = col * (1 + 0.07 * n2[:, None])
    set_colors(o, col)
    set_scalar(o, np.clip(0.72 - 0.12 * rim + 0.05 * n2, 0.3, 1), "Rough")
    apply_mod(o, "DECIMATE", ratio=0.5)          # keeps the corallites, halves the FBX
    o.data.materials.clear()
    o.data.materials.append(vcol_material("coral_staghorn"))
    for p in o.data.polygons:
        p.use_smooth = True
    return export_asset("Coral_Branch_A", "Reef", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        nanite=True, ao_distance=0.08, uv="keep",
                        notes="Ветвистый коралл (оленерогий тип), ~60 см. Настоящая геометрия кораллитов (Nanite). "
                              "Светлые растущие кончики, мёртвое основание с налётом. Ставить группами, поворот и масштаб 0,7–1,3.")


# ---------------------------------------------------------------- brain coral


def gray_scott(o, iters, F, k, seed, du=1.0, dv=0.5):
    v = verts_of(o)
    e = edges_of(o)
    n = len(v)
    A = sparse.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(n, n)).tocsr()
    deg = np.asarray(A.sum(1)).ravel()
    W = sparse.diags(1.0 / np.maximum(deg, 1)) @ A
    rng = np.random.default_rng(seed)
    U = np.ones(n)
    V = np.zeros(n)
    centres = v[rng.choice(n, 900, replace=False)]
    dd, _ = cKDTree(centres).query(v)
    seeds = dd < 0.008
    U[seeds] = 0.5
    V[seeds] = 0.25
    V += rng.random(n) * 0.02
    for _ in range(iters):
        lu = W @ U - U
        lv = W @ V - V
        uvv = U * V * V
        U += du * lu - uvv + F * (1 - U)
        V += dv * lv + uvv - (F + k) * V
    return V


def build_brain(out, tex):
    reset_scene()
    R = 0.37
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=9, radius=1.0)
    o = bpy.context.active_object
    v = verts_of(o)
    # dome: keep the top, flatten into a cushion, tuck the rim under
    n0 = value_noise3(v, 1.6, 21, 2)
    r = R * (1 + 0.06 * n0)
    p = v * r[:, None]
    p[:, 2] = np.where(v[:, 2] > -0.15, p[:, 2] * 0.80, p[:, 2] * 0.3 - R * 0.11)
    set_verts(o, p)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    low = [vv for vv in bm.verts if vv.co.z < -0.09]
    bmesh.ops.delete(bm, geom=low, context="VERTS")
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    smart_uv(o, 70)
    V = gray_scott(o, 4000, F=0.0545, k=0.062, seed=8, du=0.4, dv=0.2)
    V = V * 0.6 + 0.4 * (sparse.diags(1.0 / np.maximum(np.asarray(_adj(o).sum(1)).ravel(), 1)) @ _adj(o) @ V)
    print("RD done", float(V.min()), float(V.max()), flush=True)
    v = verts_of(o)
    nrm = normals_of(o)
    f = smooth(0.08, 0.28, V)                      # 1 on the ridges, 0 in the valleys
    # ridges with a fine central groove; height fades to the base
    crest = smooth(0.85, 1.0, f)
    h = f * 0.0075 - crest * 0.0012
    base = smooth(-0.02, 0.06, v[:, 2])
    set_verts(o, v + nrm * (h * base)[:, None])
    laplacian_smooth(o, 2, 0.4)
    v = verts_of(o)
    n1 = value_noise3(v, 6, 31)
    n2 = value_noise3(v, 60, 32)
    valley = (0.40, 0.44, 0.30)
    wall = (0.70, 0.60, 0.40)
    top = (0.84, 0.76, 0.56)
    col = mix(valley, wall, smooth(0.05, 0.6, f))
    col = mix(col, top, smooth(0.6, 0.95, f) * (1 - crest * 0.4))
    col = mix(col, col * np.array([0.92, 1.05, 0.88]), (0.5 + 0.5 * n1) * 0.4)
    col = mix(col, (0.80, 0.80, 0.76), smooth(0.03, -0.03, v[:, 2]) * 0.7)       # dead white rim at the base
    col = mix(col, (0.36, 0.40, 0.30), smooth(-0.02, -0.06, v[:, 2]))
    col = col * (1 + 0.06 * n2[:, None])
    set_colors(o, col)
    set_scalar(o, np.clip(0.62 + 0.15 * (1 - f) + 0.05 * n2, 0.3, 1), "Rough")
    o.data.materials.clear()
    o.data.materials.append(vcol_material("coral_brain", micro=0.0003, micro_scale=1400))
    for pg in o.data.polygons:
        pg.use_smooth = True
    return export_asset("Coral_Brain_A", "Reef", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        nanite=True, ao_distance=0.03, uv="keep",
                        notes="Мозговой коралл ~75 см, извилины из реакции-диффузии — настоящая геометрия (Nanite). "
                              "Основание чуть подвёрнуто: ставить на дно с утоплением 2–3 см.")


# ---------------------------------------------------------------- barrel sponge


def build_sponge(out, tex):
    reset_scene()
    H = 0.56
    rows, cols = 260, 420
    rng = np.random.default_rng(12)
    nfl = 27
    ang = np.sort(rng.random(nfl)) * math.tau
    ang += (np.arange(nfl) / nfl * math.tau - ang) * 0.6               # mostly even, a bit irregular
    amp = rng.uniform(0.55, 1.0, nfl)
    th = np.linspace(0, math.tau, cols + 1)
    # path: outer wall bottom -> rim top -> inner wall down to the cavity floor
    s = np.linspace(0, 1, rows)
    outer = s < 0.55
    rim = (s >= 0.55) & (s < 0.62)
    so = s / 0.55
    si = (s - 0.62) / 0.38
    R_out = 0.15 + 0.10 * so ** 1.3 + 0.012 * np.sin(so * math.pi)
    Z_out = H * so
    ra = (s - 0.55) / 0.07
    R_rim = 0.25 - 0.035 * ra
    Z_rim = H + 0.028 * np.sin(ra * math.pi)
    R_in = 0.215 - 0.09 * si ** 1.5
    Z_in = H - (H - 0.17) * si
    Rp = np.where(outer, R_out, np.where(rim, R_rim, R_in))
    Zp = np.where(outer, Z_out, np.where(rim, Z_rim, Z_in))
    P = np.zeros((rows, cols + 1, 3))
    flange = np.zeros((rows, cols + 1))
    for i in range(nfl):
        dth = np.angle(np.exp(1j * (th[None, :] - ang[i] - 0.08 * np.sin(Zp[:, None] * 6 + i))))
        w = 0.055 + 0.02 * np.sin(Zp[:, None] * 5 + i * 1.7)
        flange = np.maximum(flange, amp[i] * np.exp(-(dth / w) ** 2))
    # knobs along the flange crests (digitations)
    g = np.random.default_rng(77).random((40, 64))
    zi = np.clip(Zp / H, 0, 1)[:, None] * 39
    ti = (th / math.tau)[None, :] * 63
    i0, j0 = np.floor(zi).astype(int), np.floor(ti).astype(int)
    fz, ft = zi - i0, ti - j0
    i1, j1 = np.minimum(i0 + 1, 39), (j0 + 1) % 64
    knobs = (g[i0, j0] * (1 - fz) * (1 - ft) + g[i1, j0] * fz * (1 - ft) + g[i0, j1] * (1 - fz) * ft + g[i1, j1] * fz * ft)
    lump = (g[np.minimum(i0 // 4 * 4, 39), (j0 // 6 * 6) % 64] - 0.5)
    outer_w = np.where(outer, 1.0, np.where(rim, 0.6, 0.0))[:, None]
    dr = outer_w * (0.036 * flange * smooth(0.0, 0.12, Zp[:, None]))
    dr += np.where(s >= 0.62, 1.0, 0.0)[:, None] * 0.006 * flange
    Rf = Rp[:, None] + dr
    P[..., 0] = Rf * np.cos(th)[None, :]
    P[..., 1] = Rf * np.sin(th)[None, :]
    P[..., 2] = Zp[:, None]
    mb = MeshBuilder()
    U, Vv = np.meshgrid(np.linspace(0, 1, cols + 1), s, indexing="xy")
    mb.grid(P, np.stack([U, Vv], -1), 0, flip=True)
    floor = mb.add_verts([(0, 0, 0.17)])
    last = (rows - 1) * (cols + 1)
    for k in range(cols):
        mb.face((last + k, last + k + 1, floor), ((0, 0), (0, 0), (0, 0)), 0)
    o = mb.build("sponge", [bpy.data.materials.new("tmp")])
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-5)
    bpy.ops.object.mode_set(mode="OBJECT")
    apply_mod(o, "SUBSURF", levels=1, render_levels=1)
    v = verts_of(o)
    nrm = normals_of(o)
    # pores: small pits everywhere (bigger and denser inside), fine roughness
    pts = poisson_on_surface(v, 0.011, 13)
    d, _ = cKDTree(pts).query(v)
    inside = (np.hypot(v[:, 0], v[:, 1]) < np.interp(v[:, 2], Z_out, R_out) - 0.012) & (v[:, 2] > 0.16)
    pit = np.exp(-(d / np.where(inside, 0.0035, 0.0026)) ** 2)
    rr0 = np.hypot(v[:, 0], v[:, 1])
    crest0 = smooth(0.006, 0.028, rr0 - np.interp(v[:, 2], Z_out, R_out)) * (~inside)
    n1 = value_noise3(v, 9, 14)                      # big soft lumps
    nk = np.abs(value_noise3(v, 38, 17, 2))          # knobby digitations on the flange crests
    n2 = value_noise3(v, 70, 15, 2)
    disp = -pit * 0.0026 + n1 * 0.007 + crest0 * nk * 0.010 + n2 * 0.0006
    set_verts(o, v + nrm * disp[:, None])
    laplacian_smooth(o, 1, 0.3)
    v = verts_of(o)
    rr = np.hypot(v[:, 0], v[:, 1])
    base_r = np.interp(v[:, 2], Z_out, R_out)
    crest = smooth(0.012, 0.04, rr - base_r) * (~inside)
    n3 = value_noise3(v, 5, 16)
    col = mix((0.43, 0.23, 0.19), (0.52, 0.29, 0.23), 0.5 + 0.5 * n3)
    col = mix(col, (0.64, 0.42, 0.33), crest * 0.6)
    col = mix(col, (0.28, 0.14, 0.12), inside * 0.8)
    col = mix(col, col * 0.55, pit * 0.8)
    algae = smooth(0.10, 0.02, v[:, 2]) * (0.5 + 0.5 * n1)
    col = mix(col, (0.33, 0.36, 0.22), algae * 0.8)
    set_colors(o, col)
    set_scalar(o, np.clip(0.82 - 0.1 * crest + 0.05 * n2, 0.4, 1), "Rough")
    o.data.materials.clear()
    o.data.materials.append(vcol_material("sponge_barrel", micro=0.0006, micro_scale=600))
    for pg in o.data.polygons:
        pg.use_smooth = True
    return export_asset("Sponge_Barrel_A", "Reef", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        nanite=True, ao_distance=0.12, uv="keep",
                        notes="Бочонковая губка ~56 см: неровные гребни с наростами, толстый край, полость с порами. Nanite.")


# ---------------------------------------------------------------- table coral


def build_table(out, tex):
    reset_scene()
    rng = np.random.default_rng(31)
    mb = MeshBuilder()
    nr, nt = 70, 260
    th = np.linspace(0, math.tau, nt + 1)
    Rth = 0.62 * (1 + 0.07 * np.sin(th * 3 + 1.0) + 0.05 * np.sin(th * 7 + 2.0) + 0.03 * np.sin(th * 13))
    r = np.linspace(0, 1, nr)[:, None]
    X = r * Rth[None, :] * np.cos(th)[None, :]
    Y = r * Rth[None, :] * np.sin(th)[None, :]
    dish = 0.36 + 0.07 * r ** 2 + 0.015 * np.sin(th * 5)[None, :] * r ** 2
    thick = 0.028 - 0.016 * r
    top = np.stack([X, Y, dish + thick * 0.5], -1)
    bot = np.stack([X * 0.995, Y * 0.995, dish - thick * 0.5], -1)
    uv = np.zeros(top.shape[:2] + (2,))
    bt = mb.grid(top, uv, 0, flip=False)
    bb = mb.grid(bot, uv, 0, flip=True)
    C = nt + 1
    for k in range(nt):                                     # close the rim so the plate is a solid
        a, b = bt + (nr - 1) * C + k, bt + (nr - 1) * C + k + 1
        mb.face((a, bb + (nr - 1) * C + k, bb + (nr - 1) * C + k + 1, b), ((0, 0),) * 4, 0)
    o = mb.build("table", [bpy.data.materials.new("tmp")])
    # stalk
    mb2 = MeshBuilder()
    zz = np.linspace(0.0, 0.37, 12)
    pts = np.stack([0.01 * np.sin(zz * 9), 0.01 * np.cos(zz * 7), zz], -1)
    rad = 0.075 - 0.03 * np.sin(np.linspace(0, math.pi, 12)) ** 0.5 + 0.02 * (zz / 0.37) ** 3
    tube(mb2, pts, rad, 0, sides=20, cap_end=True, cap_start=True)
    st = mb2.build("stalk", [bpy.data.materials.new("tmp2")])
    bpy.ops.object.select_all(action="DESELECT")
    st.select_set(True)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.join()
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-5)
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.0045, adaptivity=0.0)
    keep_largest(o)
    laplacian_smooth(o, 3, 0.5)
    smart_uv(o, 60)
    apply_mod(o, "SUBSURF", levels=1, render_levels=1)
    v = verts_of(o)
    nrm = normals_of(o)
    rr = np.hypot(v[:, 0], v[:, 1])
    up = nrm[:, 2] > 0.3
    # upright branchlets on the top surface, denser toward the rim, radial ridges underneath
    pts = poisson_on_surface(v[up & (rr > 0.05)], 0.016, 33)
    d, _ = cKDTree(pts).query(v)
    let = np.exp(-(d / 0.0055) ** 2) * up * smooth(0.04, 0.15, rr)
    ang = np.arctan2(v[:, 1], v[:, 0])
    ridge = (0.5 + 0.5 * np.cos(ang * np.maximum(8, np.round(rr * 300)))) * (nrm[:, 2] < -0.3) * smooth(0.1, 0.3, rr)
    disp = let * 0.010 + ridge * 0.0025
    set_verts(o, v + nrm * disp[:, None])
    dcor, rim = corallite_displace(o, spacing=0.0055, height=0.0016, radius=0.0028, seed=34)
    v = verts_of(o)
    rr = np.hypot(v[:, 0], v[:, 1])
    n1 = value_noise3(v, 4, 35)
    n2 = value_noise3(v, 60, 36)
    col = mix((0.52, 0.50, 0.34), (0.60, 0.56, 0.38), 0.5 + 0.5 * n1)            # olive-tan top
    col = mix(col, (0.70, 0.74, 0.82), smooth(0.45, 0.66, rr) * 0.55)              # pale blue growing rim
    col = mix(col, (0.80, 0.82, 0.86), let * 0.35)
    col = mix(col, (0.66, 0.62, 0.50), (nrm[:, 2] < -0.3) * 0.6)                   # paler underside
    col = mix(col, (0.45, 0.46, 0.38), smooth(0.25, 0.05, v[:, 2]) * 0.8)          # dead stalk with turf algae
    col = mix(col, col * 1.12, rim * 0.5)
    col = col * (1 + 0.06 * n2[:, None])
    set_colors(o, col)
    set_scalar(o, np.clip(0.7 + 0.05 * n2, 0.3, 1), "Rough")
    apply_mod(o, "DECIMATE", ratio=0.55)
    o.data.materials.clear()
    o.data.materials.append(vcol_material("coral_table"))
    for pg in o.data.polygons:
        pg.use_smooth = True
    return export_asset("Coral_Table_A", "Reef", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        nanite=True, ao_distance=0.10, uv="keep",
                        notes="Столовый коралл ~1,3 м на ножке: веточки на верхней поверхности, светлый растущий край, "
                              "рёбра снизу. Nanite. Под ним хорошо прячутся рыбы.")


# ---------------------------------------------------------------- finger coral


def build_finger(out, tex):
    reset_scene()
    rng = np.random.default_rng(41)
    roots = []
    for k in range(9):
        a = rng.uniform(0, math.tau)
        r0 = rng.uniform(0.0, 0.12)
        d = np.array([math.cos(a) * 0.35, math.sin(a) * 0.35, 1.0])
        roots.append(((math.cos(a) * r0, math.sin(a) * r0, 0.0), d, rng.uniform(0.14, 0.24)))

    def rad(depth, s):
        return (0.012 + 0.001 * rng.random()) * (1.0 + 0.25 * s ** 3)          # blunt, slightly swollen tips

    branches, tips = grow(41, roots, step=0.012, max_len=0.25, branch_p=0.12, branch_ang=30, up_bias=0.16, out_bias=0.02,
                          wobble=0.12, radius_fn=rad, min_z=0.005)
    o = skeleton_mesh(branches, tips, [0.0145] * len(tips))
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.0022, adaptivity=0.0)
    laplacian_smooth(o, 4, 0.5)
    smart_uv(o, 55)
    apply_mod(o, "SUBSURF", levels=1, render_levels=1)
    disp, rim = corallite_displace(o, spacing=0.0028, height=0.0007, radius=0.0015, seed=42)
    v = verts_of(o)
    tip_pts = np.array([t[0] for t in tips])
    td, _ = cKDTree(tip_pts).query(v)
    n1 = value_noise3(v, 14, 43)
    n2 = value_noise3(v, 120, 44)
    col = mix((0.74, 0.64, 0.40), (0.82, 0.72, 0.46), 0.5 + 0.5 * n1)
    col = mix(col, (0.88, 0.80, 0.58), smooth(0.03, 0.0, td) * 0.5)
    col = mix(col, (0.48, 0.48, 0.38), smooth(0.05, 0.01, v[:, 2]) * 0.8)
    col = mix(col, col * 0.8, smooth(0.1, 0.5, -disp) * 0.6)
    col = col * (1 + 0.05 * n2[:, None])
    set_colors(o, col)
    set_scalar(o, np.clip(0.78 + 0.05 * n2, 0.3, 1), "Rough")
    apply_mod(o, "DECIMATE", ratio=0.5)
    o.data.materials.clear()
    o.data.materials.append(vcol_material("coral_finger", micro=0.0003, micro_scale=1600))
    for pg in o.data.polygons:
        pg.use_smooth = True
    return export_asset("Coral_Finger_A", "Reef", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        nanite=True, ao_distance=0.05, uv="keep",
                        notes="Пальчатый коралл ~45 см: толстые пальцы с тупыми кончиками, бархатистые полипы. Nanite.")


# ---------------------------------------------------------------- sea fan


def build_fan(out, tex):
    reset_scene()
    from scipy.spatial import Delaunay
    rng = np.random.default_rng(51)
    W, H = 0.27, 0.56
    # points inside a fan outline (x in the plane, z up)
    pts = []
    while len(pts) < 9000:
        x, z = rng.uniform(-W, W), rng.uniform(0.03, H)
        half = W * (0.2 + 0.8 * math.sin(math.pi * min(1, z / H) ** 0.8)) * (1 - 0.15 * (z / H) ** 4)
        if abs(x) < half:
            pts.append((x, z))
    pts = np.array(pts)
    keep = np.ones(len(pts), bool)
    tree = cKDTree(pts)
    for i, nb in enumerate(tree.query_ball_point(pts, 0.0072)):
        if keep[i]:
            for j in nb:
                if j > i:
                    keep[j] = False
    pts = pts[keep]
    tri = Delaunay(pts)
    edges = set()
    for a, b, c in tri.simplices:
        for e in ((a, b), (b, c), (a, c)):
            edges.add(tuple(sorted(e)))
    mb = MeshBuilder()

    def to3(p2):
        x, z = p2[..., 0], p2[..., 1]
        y = 0.04 * (x / W) ** 2 + 0.012 * np.sin(z * 11)          # gently curved, wavy blade
        return np.stack([x, y, z], -1)

    for a, b in edges:
        d = pts[b] - pts[a]
        L = np.linalg.norm(d)
        if L > 0.0165:
            continue
        # the mesh is stretched along the growth direction: drop many sideways links
        if abs(d[0]) / L > 0.8 and rng.random() < 0.55:
            continue
        seg = to3(np.array([pts[a], (pts[a] + pts[b]) / 2 + rng.normal(0, 0.0012, 2), pts[b]]))
        rr = 0.0008 + 0.0005 * (1 - pts[a][1] / H)
        tube(mb, seg, [rr, rr * 0.9, rr], 0, sides=5, cap_end=False)
    # main stem and primary branches
    for k in range(7):
        ang = math.radians(-42 + k * 84 / 6)
        L = H * (0.45 + 0.30 * math.cos(ang))
        s = np.linspace(0, 1, 18)
        p2 = np.stack([np.sin(ang) * L * s ** 0.8 * 0.75, 0.01 + np.cos(ang * 0.6) * L * s], -1)
        tube(mb, to3(p2), 0.0032 * (1 - 0.7 * s) + 0.0008, 0, sides=8)
    hold = np.linspace(0, 1, 8)
    tube(mb, to3(np.stack([0.002 * hold, -0.01 + 0.03 * hold], -1)), 0.006 * np.ones(8), 0, sides=10, cap_start=True)
    o = mb.build("fan", [bpy.data.materials.new("tmp")])
    v = verts_of(o)
    n1 = value_noise3(v, 12, 52)
    col = mix((0.42, 0.16, 0.40), (0.56, 0.24, 0.52), 0.5 + 0.5 * n1)
    col = mix(col, (0.68, 0.36, 0.60), smooth(0.35, 0.55, v[:, 2]) * 0.35)
    col = mix(col, (0.30, 0.20, 0.22), smooth(0.05, 0.0, v[:, 2]))
    set_colors(o, col)
    set_scalar(o, np.clip(0.7 + 0.05 * n1, 0.3, 1), "Rough")
    o.data.materials.clear()
    o.data.materials.append(vcol_material("coral_fan", micro=0.0002, micro_scale=2500))
    for pg in o.data.polygons:
        pg.use_smooth = True
    return export_asset("Coral_Fan_A", "Reef", out_root=out, tex=min(tex, 1024), collision="none", material="M_Prop",
                        nanite=True, ao_distance=0.02,
                        notes="Горгонария (морской веер) ~55 см: сетка из настоящих веточек. Без коллизии. "
                              "Ставить поперёк течения; лёгкое покачивание WPO по высоте.")


# ---------------------------------------------------------------- long-spined urchin


def build_urchin(out, tex):
    reset_scene()
    rng = np.random.default_rng(61)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=1.0)
    o = bpy.context.active_object
    v = verts_of(o)
    Rt = 0.042
    p = v * Rt
    p[:, 2] = np.where(v[:, 2] > 0, p[:, 2] * 0.62, p[:, 2] * 0.35) + 0.018
    ang = np.arctan2(v[:, 1], v[:, 0])
    p[:, :2] *= (1 + 0.04 * np.cos(ang * 5))[:, None]                 # five-fold test
    set_verts(o, p)
    smart_uv(o, 66)
    mb = MeshBuilder()
    n = 520
    golden = math.pi * (3 - math.sqrt(5))
    for i in range(n):
        zf = 1 - (i + 0.5) / n * 1.15
        if zf < -0.2:
            continue
        r = math.sqrt(max(0, 1 - zf * zf))
        a = i * golden
        base = np.array([math.cos(a) * r * Rt, math.sin(a) * r * Rt, zf * Rt * 0.62 + 0.018])
        d = np.array([math.cos(a) * r, math.sin(a) * r, zf * 1.2 + 0.25])
        d = d / np.linalg.norm(d) + rng.normal(0, 0.06, 3)
        d /= np.linalg.norm(d)
        L = rng.uniform(0.09, 0.17) * (0.6 + 0.4 * r)
        s = np.linspace(0, 1, 6)
        sag = np.array([0, 0, -0.012]) * s[:, None] ** 2
        pts = base + d * (L * s)[:, None] + sag
        tube(mb, pts, 0.0011 * (1 - s) ** 0.9 + 0.00012, 1, sides=5, cap_end=True)
    sp = mb.build("spines", [bpy.data.materials.new("tmp"), bpy.data.materials.new("tmp1")])
    bpy.ops.object.select_all(action="DESELECT")
    sp.select_set(True)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.join()
    smart_uv(o, 66)
    v = verts_of(o)
    rr = np.linalg.norm(v - np.array([0, 0, 0.018]), axis=1)
    test = rr < Rt * 1.05
    n1 = value_noise3(v, 200, 62)
    col = np.tile(np.array([[0.05, 0.035, 0.05]]), (len(v), 1))
    col = mix(col, (0.12, 0.08, 0.10), test * (0.5 + 0.5 * n1) * 0.8)
    top = test & (v[:, 2] > 0.035)
    blue = top * smooth(0.5, 0.8, n1)
    col = mix(col, (0.15, 0.35, 0.75), blue * 0.9)                    # iridescent blue spots on the test
    col = mix(col, (0.55, 0.30, 0.20), (v[:, 2] > 0.043) * test * 0.6)  # orange anal cone
    set_colors(o, col)
    set_scalar(o, np.where(test, 0.55, 0.25), "Rough")
    o.data.materials.clear()
    o.data.materials.append(vcol_material("urchin", micro=0.0002, micro_scale=3000))
    for pg in o.data.polygons:
        pg.use_smooth = True
    return export_asset("Urchin_A", "Reef", out_root=out, tex=min(tex, 1024), collision="hull", material="M_Prop",
                        nanite=True, ao_distance=0.03, uv="keep",
                        notes="Длинноиглый морской ёж ~30 см: чёрные иглы до 17 см, синие пятна на панцире. "
                              "Коллизия — оболочка с иглами. Урон от уколов — задача Codex (тег Urchin).")


BUILDERS = {
    "Coral_Branch_A": build_staghorn,
    "Coral_Brain_A": build_brain,
    "Sponge_Barrel_A": build_sponge,
    "Coral_Table_A": build_table,
    "Coral_Finger_A": build_finger,
    "Coral_Fan_A": build_fan,
    "Urchin_A": build_urchin,
}


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("names", nargs="*")
    p.add_argument("--out", default="SourceArt/Models")
    p.add_argument("--tex", type=int, default=2048)
    a = p.parse_args(argv)
    for n in a.names or list(BUILDERS):
        BUILDERS[n](a.out, a.tex)


if __name__ == "__main__":
    main(sys.argv[1:])
