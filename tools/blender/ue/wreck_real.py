"""Salt Horizon — sunken schooner wreck for the U5 dive site (T49, used by T41).

    python tools/blender/ue/wreck_real.py [--out SourceArt/Models] [--tex 4096] [names...]

A ~17 m two-masted trading schooner that broke its back on the outer reef and has lain at
6-9 m for decades. Modular pieces in the ship's own frame (X to the bow, Z up, origin at the
underside of the keel amidships), so both hull halves placed at the same transform rebuild the
ship with the break between them; they can also be pulled apart and tilted on the seabed.

Built like the real thing, not from boxes: a faired hull surface (sheer, fine entry, counter
stern, full bilge amidships) carries carvel planking strake by strake (bevelled, seamed, butts
staggered, broken ends splintered, holes where planks fell away), sawn frames following the
inside of the planking, keel, keelson, stem and sternpost, deck beams, treenails, and sand that
has silted the bilge. Wood is waterlogged and eroded with real grain and shipworm holes in the
material; everything carries algae film, coralline crust, encrusting sponge, silt on up-facing
surfaces and acorn barnacles.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import bmesh  # noqa: E402
import numpy as np  # noqa: E402

from hero_lib import reset_scene  # noqa: E402
from reef_real import mix as _mix, set_colors, set_scalar, smooth, value_noise3  # noqa: E402
from ue_export import export_asset  # noqa: E402


def mix(a, b, f):
    f = np.asarray(f, np.float64)
    while f.ndim and f.shape[-1] == 1:
        f = f[..., 0]
    return _mix(a, b, f)


def unit(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


# ====================================================================== mesh accumulator


class WAcc:
    """Vertices with colour, roughness, 'bare wood' amount and grain coordinates (metres along /
    across the fibre). Material 0: closed solids (normals recalculated), 1: open shells whose
    winding the builder already made outward."""

    def __init__(self):
        self.v, self.f, self.c, self.r, self.b, self.g, self.m = [], [], [], [], [], [], []
        self.uv = []
        self.n = 0

    def add(self, V, F, C, R, B, G, mat=0, UV=None):
        """G: per-vertex metric UV; UV: optional per-face loop UVs (list of (k,2)) overriding G,
        needed where a closed loop of faces wraps around (seams)."""
        V = np.asarray(V, float).reshape(-1, 3)
        G = np.asarray(G, float).reshape(-1, 2)
        if UV is None:
            UV = [G[np.asarray(f)] for f in F]
        for u in UV:
            self.uv.append(np.asarray(u, float).reshape(-1, 2))
        self.v.append(V)
        self.c.append(np.broadcast_to(np.asarray(C, float).reshape(-1, 3), (len(V), 3)).copy())
        self.r.append(np.broadcast_to(np.asarray(R, float), (len(V),)).copy())
        self.b.append(np.broadcast_to(np.asarray(B, float), (len(V),)).copy())
        self.g.append(np.asarray(G, float).reshape(-1, 2))
        for face in F:
            self.f.append([int(i) + self.n for i in face])
            self.m.append(mat)
        base = self.n
        self.n += len(V)
        return base

    @staticmethod
    def grid_faces(rows, cols, wrap=False):
        idx = np.arange(rows * cols).reshape(rows, cols)
        if wrap:
            a, b = idx[:-1], np.roll(idx, -1, axis=1)[:-1]
            c, d = np.roll(idx, -1, axis=1)[1:], idx[1:]
        else:
            a, b, c, d = idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]
        return np.stack([a, b, c, d], -1).reshape(-1, 4)

    def verts(self):
        return np.concatenate(self.v)

    def build(self, name, mats):
        V = self.verts()
        me = bpy.data.meshes.new(name)
        me.from_pydata(V.tolist(), [], self.f)
        me.update()
        o = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(o)
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        for m in mats:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", np.array(self.m, np.int32))
        me.polygons.foreach_set("use_smooth", np.ones(len(self.f), bool))
        set_colors(o, np.concatenate(self.c))
        set_scalar(o, np.concatenate(self.r), "Rough")
        set_scalar(o, np.concatenate(self.b), "Bare")
        loops = np.concatenate(self.uv).astype(np.float32)
        for nm in ("UVMap", "Grain"):
            uvl = me.uv_layers.new(name=nm)
            uvl.data.foreach_set("uv", loops.ravel())
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        closed = [f for f in bm.faces if f.material_index == 0]
        bmesh.ops.recalc_face_normals(bm, faces=closed)
        bm.to_mesh(me)
        bm.free()
        # one material slot in the end: index only separated closed / open faces
        me.polygons.foreach_set("material_index", np.zeros(len(self.f), np.int32))
        return o

    @staticmethod
    def pack_uv(o, margin=0.0007):
        """Metric UV islands packed into the atlas at one texel density."""
        me = o.data
        me.uv_layers.active = me.uv_layers["UVMap"]
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        ts = bpy.context.scene.tool_settings
        ts.use_uv_select_sync = True
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.pack_islands(rotate=True, margin_method="FRACTION", margin=margin, shape_method="AABB")
        bpy.ops.object.mode_set(mode="OBJECT")


def wrap_faces(rows, K, ucoord, vcoord):
    """Quads of a (rows x K) vertex grid closed around K, with seam-aware loop UVs.
    ucoord (rows,), vcoord (K+1,). Returns faces (M,4) and loop UVs (M,4,2)."""
    r = np.arange(rows - 1)[:, None]
    k = np.arange(K)[None, :]
    a, b = r * K + k, r * K + (k + 1) % K
    c, d = (r + 1) * K + (k + 1) % K, (r + 1) * K + k
    F = np.stack([a, b, c, d], -1).reshape(-1, 4)
    u0, u1 = ucoord[r] + 0 * k, ucoord[r + 1] + 0 * k
    v0, v1 = vcoord[k] + 0 * r, vcoord[k + 1] + 0 * r
    UV = np.stack([np.stack([u0, v0], -1), np.stack([u0, v1], -1), np.stack([u1, v1], -1), np.stack([u1, v0], -1)], -2)
    return F, UV.reshape(-1, 4, 2)


# ====================================================================== material


def wreck_material(name, grain=True):
    """Vertex colour / roughness, with eroded wood grain, raised latewood, shipworm holes and a
    crusty micro relief added in the shader, modulated by the 'Bare' attribute."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    N = nt.nodes.new
    L = nt.links.new

    def attr(n, kind="Fac"):
        a = N("ShaderNodeAttribute")
        a.attribute_name = n
        return a.outputs[kind]

    def math_(op, a, b=None, c=None, clamp=False):
        n = N("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = float(v)
            else:
                L(v, n.inputs[i])
        return n.outputs[0]

    def maprange(v, a0, a1, b0=0.0, b1=1.0):
        n = N("ShaderNodeMapRange")
        n.clamp = True
        L(v, n.inputs["Value"])
        n.inputs["From Min"].default_value = a0
        n.inputs["From Max"].default_value = a1
        n.inputs["To Min"].default_value = b0
        n.inputs["To Max"].default_value = b1
        return n.outputs["Result"]

    col = attr("Col", "Color")
    rough = attr("Rough")
    bare = attr("Bare")
    # crust / silt micro relief everywhere
    tc = N("ShaderNodeTexCoord")
    crn = N("ShaderNodeTexNoise")
    crn.inputs["Scale"].default_value = 55.0
    crn.inputs["Detail"].default_value = 8.0
    crn.inputs["Roughness"].default_value = 0.72
    L(tc.outputs["Object"], crn.inputs["Vector"])
    crust_h = crn.outputs["Fac"]
    # turf / silt mottling in metres (object space), on top of the vertex colour
    mo = N("ShaderNodeTexNoise")
    mo.inputs["Scale"].default_value = 9.0
    mo.inputs["Detail"].default_value = 5.0
    mo.inputs["Roughness"].default_value = 0.65
    L(tc.outputs["Object"], mo.inputs["Vector"])
    mottle = math_("ADD", math_("MULTIPLY", math_("SUBTRACT", mo.outputs["Fac"], 0.5), 0.55),
                   math_("MULTIPLY", math_("SUBTRACT", crust_h, 0.5), 0.35))
    if grain:
        uvn = N("ShaderNodeUVMap")
        uvn.uv_map = "Grain"
        sep = N("ShaderNodeSeparateXYZ")
        L(uvn.outputs["UV"], sep.inputs[0])
        def stretched(ku, kv, scale, detail, rough_, off):
            c = N("ShaderNodeCombineXYZ")
            L(math_("MULTIPLY", sep.outputs[0], ku), c.inputs[0])
            L(math_("MULTIPLY", sep.outputs[1], kv), c.inputs[1])
            c.inputs[2].default_value = off
            nz = N("ShaderNodeTexNoise")
            nz.inputs["Scale"].default_value = scale
            nz.inputs["Detail"].default_value = detail
            nz.inputs["Roughness"].default_value = rough_
            L(c.outputs[0], nz.inputs["Vector"])
            return nz.outputs["Fac"]
        fibre = stretched(0.6, 25.0, 4.0, 8.0, 0.62, 0.37)            # streaks ~1 cm wide, 40 cm long
        broad = stretched(0.12, 4.0, 3.0, 4.0, 0.5, 7.1)              # tonal bands of the growth rings
        late = maprange(broad, 0.45, 0.70)
        vor = N("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = 7.0
        cmb2 = N("ShaderNodeCombineXYZ")
        L(sep.outputs[0], cmb2.inputs[0])
        L(sep.outputs[1], cmb2.inputs[1])
        L(cmb2.outputs[0], vor.inputs["Vector"])
        sel = N("ShaderNodeSeparateColor")
        L(vor.outputs["Color"], sel.inputs[0])
        pick = maprange(sel.outputs[0], 0.30, 0.27)                    # ~30 % of cells hold a hole
        hole = math_("MULTIPLY", maprange(vor.outputs["Distance"], 0.040, 0.022), pick)
        hole = math_("MULTIPLY", hole, bare)
        # colour factor: grain darkens soft early wood, fibres streak, holes are black
        g = math_("ADD", math_("MULTIPLY", late, -0.16), math_("MULTIPLY", math_("SUBTRACT", fibre, 0.5), 0.55))
        g = math_("MULTIPLY", g, bare)
        fac = math_("SUBTRACT", math_("ADD", g, 1.0), math_("MULTIPLY", hole, 0.85))
        h = math_("ADD", math_("MULTIPLY", math_("ADD", math_("MULTIPLY", late, 0.3), math_("MULTIPLY", fibre, 0.9)), bare),
                  math_("MULTIPLY", math_("MULTIPLY", crust_h, 0.8), math_("SUBTRACT", 1.0, bare)))
        h = math_("SUBTRACT", h, math_("MULTIPLY", hole, 1.6))
        rough = math_("ADD", rough, math_("MULTIPLY", math_("MULTIPLY", late, -0.08), bare))
        rough = math_("ADD", rough, math_("MULTIPLY", hole, 0.15), clamp=True)
    else:
        fac = math_("ADD", math_("MULTIPLY", crust_h, 0.2), 0.9)
        h = math_("MULTIPLY", crust_h, 0.8)
    fac = math_("MULTIPLY", fac, math_("ADD", mottle, 1.0))
    sc = N("ShaderNodeVectorMath")
    sc.operation = "SCALE"
    L(col, sc.inputs[0])
    L(fac, sc.inputs["Scale"])
    L(sc.outputs[0], bs.inputs["Base Color"])
    L(rough, bs.inputs["Roughness"])
    bump = N("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.0025
    bump.inputs["Strength"].default_value = 0.9
    L(h, bump.inputs["Height"])
    L(bump.outputs["Normal"], bs.inputs["Normal"])
    return m


# ====================================================================== fouling


WOOD = np.array([0.40, 0.33, 0.25])
SILT = np.array([0.62, 0.58, 0.47])


def foul(P, N, base, seed, inside=None, crust=1.0, silt=1.0, wood=True):
    """Colour, roughness and bare-wood amount for points P with normals N on a wreck that has
    lain ~7 m deep for decades. base: (n,3) or (3,) clean colour."""
    n = len(P)
    base = np.broadcast_to(np.asarray(base, float), (n, 3)).copy()
    up = N[:, 2]
    n1 = value_noise3(P, 0.9, seed + 1, 4)
    n2 = value_noise3(P, 3.5, seed + 2, 3)
    n3 = value_noise3(P, 11.0, seed + 3, 2)
    col = base * (0.9 + 0.15 * n2[:, None])
    rough = np.full(n, 0.78 if wood else 0.6)
    bare = np.full(n, 1.0 if wood else 0.0)
    # dark waterlogged streaks and old tar along seams
    col = col * (1 - 0.18 * smooth(0.2, 0.8, n3)[:, None])
    # algae / diatom film: olive to brown, thicker on surfaces facing the light
    film = (0.30 + 0.40 * smooth(-0.3, 0.9, up)) * smooth(-0.6, 0.4, n1 + 0.4 * n2)
    algae = mix((0.26, 0.27, 0.15), (0.34, 0.27, 0.15), smooth(-0.5, 0.5, n2))
    col = mix(col, algae, film * 0.65)
    bare = bare * (1 - 0.45 * film)
    rough = rough - 0.1 * film
    # coralline crust (pink / lilac / chalky white) in irregular patches, mostly outside & up
    cr = smooth(0.18, 0.34, n1 * 0.45 + n2 * 0.55 + n3 * 0.25 + 0.12 * up) * crust
    if inside is not None:
        cr = cr * (1 - 0.6 * inside)
    ccol = mix((0.62, 0.47, 0.47), (0.52, 0.45, 0.48), smooth(-0.4, 0.4, n3))
    ccol = mix(ccol, (0.74, 0.72, 0.66), smooth(0.35, 0.7, n2) * 0.6)
    ccol = ccol * (0.85 + 0.2 * smooth(-0.6, 0.6, n3))[:, None]
    col = mix(col, ccol, cr * 0.8)
    bare = bare * (1 - cr)
    rough = rough * (1 - cr) + 0.88 * cr
    # encrusting sponge, rare bright patches
    sp = smooth(0.62, 0.68, value_noise3(P, 2.2, seed + 9, 2)) * crust
    spc = mix((0.66, 0.36, 0.16), (0.55, 0.30, 0.20), smooth(-0.3, 0.3, n2))
    col = mix(col, spc, sp * 0.7)
    bare = bare * (1 - sp)
    # silt on up-facing surfaces
    s = smooth(0.35, 0.85, up) * smooth(-0.5, 0.3, n2 + 0.3) * silt
    col = mix(col, SILT * (0.9 + 0.1 * n3[:, None]), s * 0.75)
    bare = bare * (1 - 0.7 * s)
    rough = rough * (1 - s) + 0.92 * s
    # black anoxic stain low inside the hull
    if inside is not None:
        dark = inside * smooth(1.1, 0.5, P[:, 2])
        col = col * (1 - 0.45 * dark[:, None])
    return np.clip(col, 0, 1), np.clip(rough, 0.05, 1), np.clip(bare, 0, 1)


# ====================================================================== hull form

HB, KW, ZR, T_PL = 2.30, 0.11, 0.30, 0.065
NS = 22                                     # strakes per side


def x_fwd(u):
    return 6.9 + 1.3 * np.clip(u, 0, None) ** 1.4


def x_aft(u):
    return -7.0 - 0.9 * np.clip(u, 0, None) ** 1.2


def sheer(a):
    d = (np.asarray(a) - 0.5) / 0.5
    return 2.55 + np.where(d > 0, 0.65, 0.35) * d * d


def fullness(a):
    a = np.asarray(a, float)
    tf = np.clip((a - 0.5) / 0.5, 0, 1)
    ta = np.clip((0.5 - a) / 0.5, 0, 1)
    return np.clip(np.where(a >= 0.5, 1 - tf ** 1.9, 1 - ta ** 2.6), 0, 1)


def hull_pt(a, u, side):
    a, u = np.broadcast_arrays(np.asarray(a, float), np.clip(np.asarray(u, float), 0.0, 1.0))
    f = fullness(a)
    end = np.where(a >= 0.5, KW, KW + 1.25 * u ** 2)
    p = 1.3 + 2.6 * f
    sec = KW + (HB - KW) * (1 - (1 - u) ** p) * (1 - 0.035 * u ** 6)
    y = end + (sec - end) * f ** 0.55
    x = x_aft(u) + a * (x_fwd(u) - x_aft(u))
    z = ZR + u * (sheer(a) - ZR)
    return np.stack([x, side * y, z], -1)


def hull_frame(a, u, side):
    e = 1e-4
    P = hull_pt(a, u, side)
    da = hull_pt(np.asarray(a) + e, u, side) - hull_pt(np.asarray(a) - e, u, side)
    du = hull_pt(a, np.asarray(u) + e, side) - hull_pt(a, np.asarray(u) - e, side)
    n = unit(np.cross(da, du))
    ref = P - np.stack([P[..., 0], np.zeros_like(P[..., 0]), np.full_like(P[..., 0], 1.6)], -1)
    s = np.sign(np.sum(n * ref, -1, keepdims=True))
    n = n * np.where(s == 0, 1, s)
    return P, n


def a_of_x(x, u):
    return (x - x_aft(u)) / (x_fwd(u) - x_aft(u))


def strake_bounds():
    """Equal-girth strake boundaries at midship."""
    u = np.linspace(0, 1, 2001)
    P = hull_pt(np.full_like(u, 0.5), u, 1)
    g = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    tg = np.linspace(0, g[-1], NS + 1)
    return np.interp(tg, g, u), g[-1]


UB, GIRTH = strake_bounds()


# ====================================================================== timbers


def rrect(K=16, e=5.0):
    th = np.linspace(0, 2 * math.pi, K, endpoint=False) + math.pi / K
    c, s = np.cos(th), np.sin(th)
    return np.sign(c) * np.abs(c) ** (2 / e), np.sign(s) * np.abs(s) ** (2 / e), th


def beam(acc, C, Up, Xv, W, H, seed, base=WOOD, jag=(0.0, 0.0), erode=0.012, inside=None, K=16, crust=1.0, silt=1.0,
         e=5.0, colfn=None, bare_mul=1.0, mat=0):
    """Sweep a rounded-rectangle timber along C (n,3). Up: (n,3) direction of H, Xv: (n,3)
    direction of W. jag: splinter length at the start / end (0 = sawn end)."""
    rng = np.random.default_rng(seed)
    C = np.asarray(C, float)
    Up = unit(np.asarray(Up, float))
    Xv = unit(np.asarray(Xv, float))
    T = unit(np.gradient(C, axis=0))
    cx, cy, th = rrect(K, e)
    n = len(C)
    W = np.broadcast_to(np.asarray(W, float), (n,))[:, None]
    H = np.broadcast_to(np.asarray(H, float), (n,))[:, None]
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    L = s[-1]
    off = Xv[:, None, :] * (W / 2 * cx[None])[..., None] + Up[:, None, :] * (H / 2 * cy[None])[..., None]
    P = C[:, None, :] + off
    Nrm = unit(off)
    # erosion: soft edges eaten away, deeper toward broken ends
    endw = np.maximum(smooth(0.25, 0.0, s) * (jag[0] > 0), smooth(L - 0.25, L, s) * (jag[1] > 0))
    ev = value_noise3(P.reshape(-1, 3), 6.0, seed, 3).reshape(n, K)
    corner = (np.abs(cx) * np.abs(cy))[None, :] ** 0.5 if e > 2.5 else np.full((1, K), 0.5)
    d = erode * (0.4 + 0.6 * smooth(-0.4, 0.6, ev)) * (0.5 + corner) + 0.008 * endw[:, None] * smooth(-0.2, 0.6, ev)
    P = P - Nrm * d[..., None]
    # splintered ends: ring pushed along the axis by a per-vertex random length
    for end, ln in ((0, jag[0]), (1, jag[1])):
        if ln <= 0:
            continue
        i = 0 if end == 0 else n - 1
        sgn = -1 if end == 0 else 1
        spl = rng.uniform(0.0, 1.0, K) ** 3 * ln * (rng.random(K) < 0.45)
        spl = np.maximum(spl, np.roll(spl, 1) * 0.35) + rng.uniform(0, 0.02, K)
        for k in range(1, 4):
            j = i - sgn * k
            if 0 <= j < n:
                P[j] += sgn * T[j][None] * spl[:, None] * (1 - k / 4) * 0.5
        P[i] += sgn * T[i][None] * spl[:, None]
        P[i] -= (P[i] - C[i]) * 0.08
    V = P.reshape(-1, 3)
    ring = np.linalg.norm(np.diff(np.vstack([P[n // 2], P[n // 2][:1]]), axis=0), axis=1)
    vco = np.r_[0, np.cumsum(ring)]
    Fw, UVw = wrap_faces(n, K, s, vco)
    G = np.stack([np.repeat(s, K), np.tile(vco[:-1], n)], -1)
    F = [list(f) for f in Fw]
    UV = list(UVw)
    cap0 = n * K
    cap1 = n * K + 1
    V = np.vstack([V, C[0] - T[0] * (jag[0] * 0.3), C[-1] + T[-1] * (jag[1] * 0.3)])
    G = np.vstack([G, G[:1], G[-1:]])
    for i0, cap in ((0, cap0), (n - 1, cap1)):
        loc = np.stack([np.sum((P[i0] - C[i0]) * Xv[i0], -1), np.sum((P[i0] - C[i0]) * Up[i0], -1)], -1)
        for k in range(K):
            if i0 == 0:
                F.append([cap, (k + 1) % K, k])
                UV.append(np.array([[0.0, 0.0], loc[(k + 1) % K], loc[k]]))
            else:
                F.append([cap, (n - 1) * K + k, (n - 1) * K + (k + 1) % K])
                UV.append(np.array([[0.0, 0.0], loc[k], loc[(k + 1) % K]]))
    Nv = np.vstack([Nrm.reshape(-1, 3), -T[:1], T[-1:]])
    ins = None
    if inside is not None:
        ins = np.broadcast_to(inside, (len(V),)).astype(float)
    if colfn is not None:
        col, r, b = colfn(V, Nv, seed + 5)
    else:
        col, r, b = foul(V, Nv, base * rng.uniform(0.85, 1.1), seed + 5, inside=ins, crust=crust, silt=silt)
    b = b * (1 - 0.4 * np.r_[np.repeat(endw, K), 1.0, 1.0]) * bare_mul
    acc.add(V, F, col, r, b, G, mat, UV=UV)
    return V, Nv


# ====================================================================== planking


def plank(acc, side, k, a0, a1, end0, end1, seed, inside_col=False):
    """One run of carvel planking in strake k between a0 and a1. end: 'butt', 'break', 'stem'."""
    rng = np.random.default_rng(seed)
    u0, u1 = UB[k] + 0.0007, UB[k + 1] - 0.0007
    J = 6
    uj = np.linspace(u0, u1, J)
    um = 0.5 * (u0 + u1)
    Lx = float(hull_pt(a1, um, 1)[0] - hull_pt(a0, um, 1)[0])
    if Lx < 0.12:
        return []
    na = max(6, int(Lx / 0.025))
    span = float(x_fwd(um) - x_aft(um))

    def ends(kind, sgn):
        if kind == "break":
            j = np.convolve(rng.uniform(-1, 1, J + 2), [0.3, 0.4, 0.3], "valid") * 0.10 / span
            if rng.random() < 0.5:
                j[rng.integers(1, J - 1)] += sgn * 0.14 / span * rng.uniform(0.3, 1)    # an odd long splinter
            return j
        if kind == "butt":
            return np.full(J, -sgn * 0.003 / span)
        return np.zeros(J)

    A0 = a0 + ends(end0, -1)
    A1 = a1 + ends(end1, 1)
    t = np.linspace(0, 1, na)[:, None]
    A = A0[None] + (A1 - A0)[None] * t
    U = np.repeat(uj[None], na, 0)
    S, n = hull_frame(A, U, side)
    X = S[..., 0]
    tj = np.array([0.90, 0.99, 1.0, 1.0, 0.99, 0.90]) * T_PL
    ev = value_noise3(S.reshape(-1, 3), 4.0, seed, 3).reshape(na, J)
    brk0 = smooth(0.35, 0.0, (X - X[:1]) ) if end0 == "break" else 0 * X
    brk1 = smooth(0.35, 0.0, (X[-1:] - X)) if end1 == "break" else 0 * X
    brk = np.maximum(brk0, brk1)
    th = tj[None] * (1 - 0.05 * smooth(-0.2, 0.8, ev) - 0.5 * brk * smooth(-0.6, 0.6, ev))
    outer = S + n * th[..., None]
    inner = S + n * (0.004 * brk)[..., None]
    loop = np.concatenate([outer, inner[:, ::-1]], 1)                # (na, 2J)
    Nl = np.concatenate([n, -n[:, ::-1]], 1)
    V = loop.reshape(-1, 3)
    mid = loop[na // 2]
    vco = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.vstack([mid, mid[:1]]), axis=0), axis=1))]
    sco = np.r_[0, np.cumsum(np.linalg.norm(np.diff(loop[:, J // 2], axis=0), axis=1))]
    Fw, UVw = wrap_faces(na, 2 * J, sco, vco)
    F = [list(f) for f in Fw]
    UV = list(UVw)
    # end caps between the outer and inner rows
    for row in (0, na - 1):
        b0 = row * 2 * J
        for j in range(J - 1):
            F.append([b0 + j, b0 + j + 1, b0 + 2 * J - 2 - j, b0 + 2 * J - 1 - j])
            w0, w1 = vco[j], vco[j + 1]
            UV.append(np.array([[w0, 0.0], [w1, 0.0], [w1, T_PL], [w0, T_PL]]))
    G = np.stack([np.repeat(sco, 2 * J), np.tile(vco[:-1], na)], -1)
    inside = np.concatenate([np.zeros((na, J)), np.ones((na, J))], 1).ravel()
    tint = WOOD * rng.uniform(0.82, 1.12) * np.array([1.0, rng.uniform(0.95, 1.03), rng.uniform(0.9, 1.05)])
    col, r, b = foul(V, Nl.reshape(-1, 3), tint, seed + 1, inside=inside)
    b = b * (1 - 0.3 * np.concatenate([brk, brk], 1).ravel())
    acc.add(V, F, col, r, b, G, 0, UV=UV)
    return [(outer.reshape(-1, 3), n.reshape(-1, 3))]


def runs_for(mask, a, butts):
    """Contiguous kept runs of a sampled mask, split at butt positions. Returns (a0, a1, e0, e1)."""
    out = []
    i = 0
    n = len(a)
    while i < n:
        if not mask[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and mask[j + 1]:
            j += 1
        e0 = "stem" if i == 0 and a[0] <= 0.001 else "break"
        e1 = "stem" if j == n - 1 and a[-1] >= 0.999 else "break"
        cuts = [b for b in butts if a[i] < b < a[j]]
        pts = [a[i]] + cuts + [a[j]]
        kinds = [e0] + ["butt"] * len(cuts) + [e1]
        for q in range(len(pts) - 1):
            out.append((pts[q], pts[q + 1], kinds[q], kinds[q + 1]))
        i = j + 1
    return out


def treenails(acc, pts, nrms, seed):
    """Oak treenail heads, a few mm proud of eroded planking."""
    rng = np.random.default_rng(seed)
    K = 8
    for p, n in zip(pts, nrms):
        n = n / np.linalg.norm(n)
        t1 = unit(np.cross(n, [0.0, 0.0, 1.0] if abs(n[2]) < 0.9 else [1.0, 0.0, 0.0]))
        t2 = np.cross(n, t1)
        r = 0.016 * rng.uniform(0.85, 1.1)
        a = np.linspace(0, 2 * math.pi, K, endpoint=False)
        ring = p[None] + r * (np.cos(a)[:, None] * t1 + np.sin(a)[:, None] * t2)
        V = np.vstack([ring - n * 0.01, ring + n * 0.004, p + n * 0.006])
        F = [[k, (k + 1) % K, K + (k + 1) % K, K + k] for k in range(K)] + [[K + k, K + (k + 1) % K, 2 * K] for k in range(K)]
        Nv = np.vstack([np.repeat(n[None], 2 * K, 0), n[None]])
        col, rr, b = foul(V, Nv, WOOD * 0.7, seed + 3)
        G = np.c_[(V - p) @ t1, (V - p) @ t2]
        G[K:2 * K] *= 1.6
        acc.add(V, [f[::-1] for f in F], col, rr, b * 0.6, G, 1)
        seed += 1


def barnacles(acc, pts, nrms, seed, scale=1.0):
    """Acorn barnacles: six-plated volcano cones with a dark operculum."""
    rng = np.random.default_rng(seed)
    S = 10
    prof = np.array([(1.0, 0.0), (0.92, 0.35), (0.70, 0.75), (0.48, 1.0), (0.38, 0.97), (0.30, 0.78), (0.0, 0.68)])
    a = np.linspace(0, 2 * math.pi, S, endpoint=False)
    for p, n in zip(pts, nrms):
        n = unit(np.asarray(n, float))
        t1 = unit(np.cross(n, [0.0, 0.0, 1.0] if abs(n[2]) < 0.9 else [1.0, 0.0, 0.0]))
        t2 = np.cross(n, t1)
        r0 = rng.uniform(0.004, 0.011) * scale
        h = r0 * rng.uniform(0.7, 1.2)
        rad = 1 + 0.10 * np.cos(6 * a + rng.uniform(0, 6)) + rng.normal(0, 0.04, S)
        V = []
        for (pr, pz) in prof:
            ring = p + n * (pz * h - 0.002) + r0 * pr * rad[:, None] * (np.cos(a)[:, None] * t1 + np.sin(a)[:, None] * t2)
            V.append(ring)
        V = np.concatenate(V)
        R = len(prof)
        F = []
        for i in range(R - 2):
            for k in range(S):
                F.append([i * S + k, i * S + (k + 1) % S, (i + 1) * S + (k + 1) % S, (i + 1) * S + k])
        # last ring collapses to the operculum centre: use the ring itself as a fan to its mean
        V = np.vstack([V[: (R - 1) * S], p + n * (0.68 * h - 0.002)])
        c = len(V) - 1
        for k in range(S):
            F.append([(R - 2) * S + k, (R - 2) * S + (k + 1) % S, c])
        # outward winding
        V_ = np.asarray(V)
        ref = p - n * h
        F2 = []
        for f in F:
            q = V_[f]
            fn = np.cross(q[1] - q[0], q[2] - q[0])
            F2.append(f if np.dot(fn, q.mean(0) - ref) > 0 else f[::-1])
        ringi = np.repeat(np.arange(R - 1), S)
        col = np.zeros((len(V_), 3))
        shell = mix((0.66, 0.63, 0.56), (0.50, 0.48, 0.43), rng.uniform(0, 1))
        col[:] = shell
        col[: (R - 1) * S] = mix(shell, (0.36, 0.40, 0.26), smooth(1.5, 0.0, ringi)[:, None] * 0.6)
        col[(R - 3) * S:] = (0.16, 0.14, 0.13)
        G = np.c_[(V_ - p) @ t1, (V_ - p) @ t2] * (1 + 0.6 * (np.arange(len(V_)) >= S)[:, None])
        acc.add(V_, F2, col, 0.7, 0.0, G, 1)


def sand_bed(acc, x0, x1, seed, z0=0.62, rise=0.55, zcap=9.0):
    """Silt and sand filling the bilge, sloping up against the frames."""
    xs = np.arange(x0, x1 + 1e-6, 0.035)
    ys = np.linspace(-2.4, 2.4, 141)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    rng = np.random.default_rng(seed)
    nz = value_noise3(np.stack([X, Y, np.zeros_like(X)], -1).reshape(-1, 3), 0.7, seed, 4).reshape(X.shape)
    rip = np.sin(X * 24.0 + Y * 6.0 + nz * 5.0) * 0.010 * (0.4 + 0.6 * smooth(-0.5, 0.5, nz))
    # inner half breadth at the sand height, by fixed point on (a, u)
    Z = z0 + 0.12 * nz
    u = np.clip((Z - ZR) / (2.6 - ZR), 0, 1)
    for _ in range(4):
        a = np.clip(a_of_x(X, u), 0, 1)
        u = np.clip((Z - ZR) / (sheer(a) - ZR), 0, 1)
    yin = np.abs(hull_pt(a, u, 1)[..., 1]) - 0.20
    q = np.abs(Y) / np.maximum(yin, 0.05)
    Z = np.minimum(Z + rise * smooth(0.55, 1.05, q) ** 2, zcap + 0.05 * nz) + rip
    # re-evaluate the width at the raised sand line so the edge tucks under the frames
    u2 = np.clip((Z - ZR) / (sheer(a) - ZR), 0, 1)
    yin2 = np.abs(hull_pt(a, u2, 1)[..., 1]) - 0.16
    keep = (np.abs(Y) < yin2) & (a > 0.03) & (a < 0.97)
    # fill pin holes: per station keep the whole span between the outermost kept cells
    ii = np.arange(keep.shape[1])[None, :]
    first = np.where(keep.any(1), keep.argmax(1), keep.shape[1])[:, None]
    last = np.where(keep.any(1), keep.shape[1] - 1 - keep[:, ::-1].argmax(1), -1)[:, None]
    keep = (ii >= first) & (ii <= last)
    Z = np.where(np.isfinite(Z), Z, z0)
    P = np.stack([X, Y, Z], -1)
    Nn = unit(np.stack([-np.gradient(Z, axis=0) / 0.035, -np.gradient(Z, axis=1) / (ys[1] - ys[0]), np.ones_like(Z)], -1))
    cells = keep[:-1, :-1] & keep[1:, :-1] & keep[:-1, 1:] & keep[1:, 1:]
    Fq = WAcc.grid_faces(*X.shape)
    Fq = Fq[cells.ravel()]
    V = P.reshape(-1, 3)
    # winding: +Z up
    Fl = []
    for f in Fq:
        q = V[f]
        fn = np.cross(q[1] - q[0], q[2] - q[0])
        Fl.append(list(f) if fn[2] > 0 else list(f[::-1]))
    sc = SILT * (0.88 + 0.12 * value_noise3(V, 5.0, seed + 4, 3)[:, None])
    sc = mix(sc, sc * np.array([0.8, 0.82, 0.7]), smooth(0.2, 0.7, value_noise3(V, 1.2, seed + 6, 2)) * 0.5)
    sc = mix(sc, (0.35, 0.34, 0.22), smooth(0.4, 0.8, value_noise3(V, 2.5, seed + 7, 2)) * 0.4)   # algae on sand
    G = V[:, :2]
    acc.add(V, Fl, sc, 0.93, 0.0, G, 1)
    return V.reshape(X.shape + (3,)), keep


# ====================================================================== hull pieces


def keel_parts(acc, x0, x1, seed, brk0=False, brk1=False):
    xs = np.linspace(x0, x1, max(8, int((x1 - x0) / 0.08)))
    n = len(xs)
    C = np.stack([xs, np.zeros(n), np.full(n, 0.175)], -1)
    beam(acc, C, np.tile([0, 0, 1.0], (n, 1)), np.tile([0, 1.0, 0], (n, 1)), 0.26, 0.35, seed,
         jag=(0.25 if brk0 else 0, 0.25 if brk1 else 0), inside=0.3, erode=0.02)
    # keelson on the floors
    k0, k1 = max(x0, -6.2), min(x1, 6.0)
    if k1 - k0 > 0.4:
        xs = np.linspace(k0, k1, max(8, int((k1 - k0) / 0.08)))
        n = len(xs)
        C = np.stack([xs, np.zeros(n), np.full(n, 0.60)], -1)
        beam(acc, C, np.tile([0, 0, 1.0], (n, 1)), np.tile([0, 1.0, 0], (n, 1)), 0.24, 0.20, seed + 1,
             jag=(0.2 if (brk0 or k0 > x0 + 0.01) else 0, 0.2 if (brk1 or k1 < x1 - 0.01) else 0), inside=1.0)


def frame_timber(acc, x, utop, seed, skip=(False, False)):
    """Sawn frame at station x: port arm from its broken top down over the keel and up the
    starboard side. utop: (port, starboard) height reached (girth fraction)."""
    pts, ups = [], []
    for side, ut, sk in ((-1, utop[0], skip[0]), (1, utop[1], skip[1])):
        if sk:
            ut = 0.06
        m = max(4, int(ut * 40))
        us = np.linspace(0.0, ut, m)
        a = a_of_x(x, us)
        S, n = hull_frame(a, us, side)
        C = S - n * 0.095
        if side < 0:
            C, n = C[::-1], n[::-1]
        pts.append(C)
        ups.append(-n)
    C = np.vstack(pts)
    Up = np.vstack(ups)
    T = unit(np.gradient(C, axis=0))
    Xv = unit(np.cross(T, Up))
    Up = unit(np.cross(Xv, T))
    beam(acc, C, Up, Xv, 0.15, 0.17, seed, jag=(0.18, 0.18), inside=1.0, erode=0.014)


def stem_post(acc, seed, which):
    if which == "stem":
        us = np.linspace(0, 1, 40)
        x = x_fwd(us) + 0.03
        z = ZR + us * (sheer(1.0) - ZR)
        C = np.stack([x, np.zeros_like(x), z], -1)
        C = np.vstack([[[x[0] - 0.6, 0, 0.175], [x[0] - 0.25, 0, 0.2]], C, [C[-1] + [0.12, 0, 0.35]]])
        jag = (0.0, 0.3)
    else:
        us = np.linspace(0, 0.62, 30)
        x = x_aft(us) - 0.02
        z = ZR + us * (sheer(0.0) - ZR)
        C = np.stack([x, np.zeros_like(x), z], -1)[::-1]
        C = np.vstack([C, [[x[0] + 0.25, 0, 0.2], [x[0] + 0.6, 0, 0.175]]])
        jag = (0.35, 0.0)
    T = unit(np.gradient(C, axis=0))
    Xv = np.tile([0, 1.0, 0], (len(C), 1))
    Up = unit(np.cross(Xv, T)) * (1 if which == "stem" else -1)
    beam(acc, C, Up, Xv, 0.24, 0.30, seed, jag=jag, erode=0.02)


def hull_piece(acc, piece, seed):
    rng = np.random.default_rng(seed)
    outer_pts, outer_n = [], []
    runs = {}
    a_s = np.linspace(0, 1, 1201)
    for side in (-1, 1):
        for k in range(NS):
            um = 0.5 * (UB[k] + UB[k + 1])
            xa = hull_pt(a_s, um, side)[..., 0]
            kn = value_noise3(np.c_[a_s * 6, np.full_like(a_s, k * 0.37 + side), np.zeros_like(a_s)], 1.0, seed + 11, 2)
            if piece == "bow":
                brk = 0.49 + 0.05 * kn[0] + 0.10 * (k / NS) ** 1.5 + rng.uniform(-0.012, 0.012)
                mask = a_s >= brk
                if side > 0:
                    hole = (a_s > 0.585 + 0.03 * kn) & (a_s < 0.80 + 0.03 * kn) & (um > 0.56 + 0.10 * np.sin(a_s * 30) * 0.5 + 0.06 * kn)
                    hole |= (a_s > 0.86) & (a_s < 0.905) & (um > 0.30) & (um < 0.50)
                else:
                    hole = (a_s > 0.69 + 0.02 * kn) & (a_s < 0.765 + 0.02 * kn) & (um > 0.18) & (um < 0.42 + 0.05 * kn)
                    hole |= (a_s > 0.55) & (a_s < 0.66) & (um > 0.82 + 0.06 * kn)
                mask &= ~hole
            else:
                brk = 0.41 - 0.05 * kn[-1] - 0.10 * (k / NS) ** 1.4 + rng.uniform(-0.012, 0.012)
                mask = a_s <= brk
                ukeep = 0.30 + 0.20 * kn + 0.30 * smooth(0.16, 0.02, a_s) + (0.10 if side < 0 else 0.0)
                mask &= um < ukeep
            # odd planks fallen away
            for _ in range(rng.poisson(0.6)):
                c = rng.uniform(0.05, 0.95)
                w = rng.uniform(0.015, 0.05)
                mask &= ~((a_s > c - w) & (a_s < c + w))
            off = rng.uniform(0, 6.0)
            bx = np.arange(-9 + off, 9, 6.0)
            butts = list(np.interp(bx, xa, a_s, left=-1, right=2))
            for (a0, a1, e0, e1) in runs_for(mask, a_s, butts):
                if piece == "bow" and e0 == "stem":
                    e0 = "break"
                if piece == "stern" and e1 == "stem":
                    e1 = "break"
                runs.setdefault((side, k), []).append((a0, a1))
                res = plank(acc, side, k, a0, a1, e0, e1, int(rng.integers(1e9)))
                for p, n in res:
                    outer_pts.append(p)
                    outer_n.append(n)
    # frames
    if piece == "bow":
        xs = np.arange(-0.10, 6.5, 0.42)
    else:
        xs = np.arange(-6.6, -0.6, 0.42)
    tops = []
    for i, x in enumerate(xs):
        kn = rng.uniform(0, 1, 2)
        if piece == "bow":
            ut = (0.93 + 0.07 * kn[0], 0.86 + 0.14 * kn[1])
            if x < 0.9:                                  # near the break the frames are torn short
                ut = (0.25 + 0.5 * kn[0], 0.25 + 0.6 * kn[1])
            skip = (False, rng.random() < 0.08)
        else:
            ut = (0.35 + 0.6 * kn[0] ** 0.7, 0.30 + 0.55 * kn[1])
            if x > -1.6:
                ut = (0.15 + 0.35 * kn[0], 0.12 + 0.3 * kn[1])
            skip = (rng.random() < 0.1, rng.random() < 0.15)
        if rng.random() < (0.05 if piece == "bow" else 0.12):
            continue                                    # frame rotted away completely
        frame_timber(acc, x, ut, int(rng.integers(1e9)), skip)
        tops.append((x, ut))
        # treenails through each plank into this frame
        tp, tn = [], []
        for si, side in enumerate((-1, 1)):
            for k in range(NS):
                for um in (UB[k] + (UB[k + 1] - UB[k]) * 0.3, UB[k] + (UB[k + 1] - UB[k]) * 0.7):
                    if um > (0.06 if skip[si] else ut[si]) - 0.01:
                        continue
                    a = float(a_of_x(x, um))
                    if not any(a0 + 0.004 < a < a1 - 0.004 for a0, a1 in runs.get((side, k), [])):
                        continue
                    S, n = hull_frame(a, um, side)
                    tp.append(S + n * T_PL * 0.86)
                    tn.append(n)
        if tp:
            treenails(acc, np.array(tp), np.array(tn), int(rng.integers(1e9)))
    # backbone
    if piece == "bow":
        keel_parts(acc, -0.35, x_fwd(0) - 0.55, seed + 21, brk0=True)
        stem_post(acc, seed + 22, "stem")
        # deck beams with their camber, some gone, one dropped into the hold
        for j, x in enumerate(np.arange(1.0, 6.3, 0.95)):
            r = rng.random()
            if r < 0.3:
                continue
            a = np.clip(a_of_x(x, 1.0), 0, 1)
            zs = float(sheer(a)) - 0.14
            yb = abs(float(hull_pt(a, 0.97, 1)[1])) - 0.08
            frac = 1.0 if r > 0.55 else rng.uniform(0.35, 0.7)
            ys = np.linspace(-yb, -yb + 2 * yb * frac, max(6, int(2 * yb * frac / 0.1)))
            z = zs + 0.10 * (1 - (ys / yb) ** 2)
            C = np.stack([np.full_like(ys, x), ys, z], -1)
            if rng.random() < 0.5:
                C[:, 1] *= -1
                C = C[::-1]
            n = len(C)
            beam(acc, C, np.tile([0, 0, 1.0], (n, 1)), np.tile([1.0, 0, 0], (n, 1)), 0.17, 0.16, int(rng.integers(1e9)),
                 jag=(0, 0.25 if frac < 1 else 0), inside=0.4, erode=0.015)
        # forward deck planking remnant on the last beams
        for j in range(9):
            if rng.random() < 0.35:
                continue
            y = -1.0 + j * 0.24
            x0, x1 = 4.6 + rng.uniform(-0.2, 0.3), 6.2 + rng.uniform(-0.3, 0.1)
            xs_ = np.linspace(x0, x1, 30)
            a = np.clip(a_of_x(xs_, 1.0), 0, 1)
            yb = np.abs(hull_pt(a, 0.97, 1)[..., 1]) - 0.08
            ok = np.abs(y) < yb - 0.1
            if ok.sum() < 6:
                continue
            xs_ = xs_[ok]
            z = sheer(np.clip(a_of_x(xs_, 1.0), 0, 1)) - 0.14 + 0.10 * (1 - (y / 1.9) ** 2) + 0.08 + 0.03
            C = np.stack([xs_, np.full_like(xs_, y), z], -1)
            n = len(C)
            beam(acc, C, np.tile([0, 0, 1.0], (n, 1)), np.tile([0, 1.0, 0], (n, 1)), 0.22, 0.055, int(rng.integers(1e9)),
                 jag=(0.2, 0.15 * rng.random()), erode=0.008)
        # a fallen beam lying across the silt
        C = np.stack([np.linspace(2.2, 3.4, 20), np.linspace(-1.2, 0.9, 20), np.linspace(1.02, 0.86, 20)], -1)
        n = len(C)
        beam(acc, C, np.tile([0.1, 0, 1.0], (n, 1)), unit(np.tile([0.85, -0.5, 0], (n, 1))), 0.17, 0.16, seed + 31, jag=(0.2, 0.3), erode=0.02)
        sand_bed(acc, -0.2, 6.3, seed + 41, z0=0.66)
    else:
        keel_parts(acc, x_aft(0) + 0.55, -0.85, seed + 21, brk1=True)
        stem_post(acc, seed + 22, "post")
        # lower transom planks still on the sternpost
        for j in range(3):
            u = 0.50 + 0.07 * j
            yb = float(KW + 1.25 * u ** 2) + 0.05
            frac = rng.uniform(0.5, 1.0)
            ys = np.linspace(-yb, -yb + 2 * yb * frac, 24)
            x = float(x_aft(u)) - 0.06
            z = ZR + u * (float(sheer(0.0)) - ZR)
            C = np.stack([np.full_like(ys, x), ys, np.full_like(ys, z)], -1)
            n = len(C)
            beam(acc, C, np.tile([0, 0, 1.0], (n, 1)), np.tile([1.0, 0, 0], (n, 1)), 0.06, 0.15, int(rng.integers(1e9)),
                 jag=(0, 0.2 if frac < 0.95 else 0), erode=0.01)
        for c, d, z in (((-3.8, 0.4), (1.0, 0.35), 0.82), ((-2.4, -0.9), (0.7, 0.6), 0.80)):
            t = np.linspace(-1, 1, 20)[:, None]
            C = np.c_[c[0] + d[0] * t[:, 0], c[1] + d[1] * t[:, 0], z + 0.04 * t[:, 0]]
            n = len(C)
            beam(acc, C, np.tile([0, 0, 1.0], (n, 1)), unit(np.tile([-d[1], d[0], 0], (n, 1))), 0.15, 0.16, int(rng.integers(1e9)),
                 jag=(0.25, 0.25), erode=0.02)
        sand_bed(acc, -6.6, -0.7, seed + 41, z0=0.56, rise=0.30, zcap=0.92)
    P = np.concatenate(outer_pts) if outer_pts else np.zeros((0, 3))
    Nn = np.concatenate(outer_n) if outer_pts else np.zeros((0, 3))
    return P, Nn, tops


def pick_points(P, N, n, seed, weight):
    rng = np.random.default_rng(seed)
    w = np.clip(weight, 0, None)
    if w.sum() <= 0 or len(P) == 0:
        return P[:0], N[:0]
    idx = rng.choice(len(P), size=n, p=w / w.sum())
    return P[idx], N[idx]


def clusters(P, N, nclust, per, spread, seed, weight):
    rng = np.random.default_rng(seed)
    cp, cn = pick_points(P, N, nclust, seed, weight)
    out_p, out_n = [], []
    for p, nn in zip(cp, cn):
        d = np.linalg.norm(P - p, axis=1)
        near = np.nonzero(d < spread)[0]
        if len(near) == 0:
            continue
        sel = rng.choice(near, size=min(len(near), int(rng.integers(*per))), replace=False)
        out_p.append(P[sel])
        out_n.append(N[sel])
    if not out_p:
        return P[:0], N[:0]
    return np.concatenate(out_p), np.concatenate(out_n)


def finish(acc, name, notes, tex, out, collision="none", ao=0.6, grain=True):
    mats = [wreck_material(f"{name}_wood", grain), wreck_material(f"{name}_open", grain)]
    o = acc.build(name, mats)
    acc.pack_uv(o)
    return export_asset(f"Wreck_{name}", "Wreck", out_root=out, tex=tex, collision=collision, origin="none",
                        material="M_ShipwreckWood", nanite=True, ao_distance=ao, uv="keep", preview_style="underwater",
                        notes=notes)


HULL_NOTE = ("Общая система координат шхуны: X — к носу, Z — вверх, начало — низ киля на миделе. "
             "SM_Wreck_HullBow и SM_Wreck_HullStern, поставленные в одну точку с одинаковым поворотом, складываются в цельный "
             "корпус ~17 м с проломом посередине; их можно развести на 1–3 м и наклонить (крен 15–25°), нижние 0,3–0,6 м "
             "утопить в грунт. Внутри — песок, осевший в трюме. Коллизии UCX нет: включить «Use Complex Collision As Simple» "
             "(сквозь пробоины и между шпангоутами можно проплыть). Один слот M_ShipwreckWood, Nanite, текстуры 4096. ")


def build_hull_bow(out, tex):
    reset_scene()
    acc = WAcc()
    P, N, tops = hull_piece(acc, "bow", 4901)
    w = smooth(-0.2, 0.3, N[:, 2]) * 0.4 + smooth(1.8, 0.8, P[:, 2]) + 0.2
    bp, bn = clusters(P, N, 70, (8, 30), 0.12, 4911, w)
    barnacles(acc, bp, bn, 4912, scale=1.5)
    return finish(acc, "HullBow", HULL_NOTE + "Носовая половина: форштевень, бимсы и остаток палубы у бака, большая пробоина по правому борту.", tex, out)


def build_hull_stern(out, tex):
    reset_scene()
    acc = WAcc()
    P, N, tops = hull_piece(acc, "stern", 5901)
    w = smooth(-0.2, 0.3, N[:, 2]) * 0.4 + smooth(1.8, 0.8, P[:, 2]) + 0.2
    bp, bn = clusters(P, N, 50, (8, 30), 0.12, 5911, w)
    barnacles(acc, bp, bn, 5912, scale=1.5)
    return finish(acc, "HullStern", HULL_NOTE + "Кормовая половина: ахтерштевень, остатки транца, обшивка уцелела только снизу — сверху голые обломанные шпангоуты.", tex, out)


# ====================================================================== loose pieces


def iron_col(V, N, seed):
    """Wrought iron after decades in the sea: rust under a lumpy grey concretion, coralline."""
    n1 = value_noise3(V, 6.0, seed, 3)
    n2 = value_noise3(V, 22.0, seed + 1, 2)
    conc = mix((0.40, 0.35, 0.29), (0.50, 0.46, 0.39), smooth(-0.5, 0.5, n1))
    rust = mix((0.46, 0.22, 0.10), (0.30, 0.15, 0.09), smooth(-0.3, 0.5, n1))
    base = mix(conc, rust, smooth(0.25, 0.55, n2) * 0.85)
    col, r, b = foul(V, N, base, seed + 2, wood=False, crust=0.8, silt=0.8)
    return col, r * 0 + 0.86, b * 0


def splinter_ring(acc, C, T, r, n_spl, seed, base=WOOD):
    """Long splinters sticking out of a broken round timber end."""
    rng = np.random.default_rng(seed)
    T = unit(np.asarray(T, float))
    t1 = unit(np.cross(T, [0.0, 0.0, 1.0] if abs(T[2]) < 0.9 else [1.0, 0.0, 0.0]))
    t2 = np.cross(T, t1)
    for i in range(n_spl):
        a = rng.uniform(0, 2 * math.pi)
        rr = r * rng.uniform(0.35, 0.92)
        p0 = C + rr * (math.cos(a) * t1 + math.sin(a) * t2) - T * 0.05
        L = rng.uniform(0.12, 0.45) * (r / 0.15)
        d = unit(T + rng.normal(0, 0.12, 3))
        m = 8
        t = np.linspace(0, 1, m)[:, None]
        P = p0 + d * L * t + (math.cos(a) * t1 + math.sin(a) * t2) * (t ** 2) * L * rng.uniform(0.0, 0.25)
        side = unit(np.cross(d, math.cos(a) * t1 + math.sin(a) * t2))
        up = unit(np.cross(side, d))
        w = rng.uniform(0.02, 0.06) * (1 - 0.92 * t[:, 0])
        beam(acc, P, np.tile(up, (m, 1)), np.tile(side, (m, 1)), w, w * rng.uniform(0.3, 0.6), int(rng.integers(1e9)),
             base=base, erode=0.002, K=8)


def build_mast(out, tex):
    """Broken lower mast (~9.4 m) lying on the seabed: splintered foot, hounds with cheeks,
    masthead, rusted iron bands and two loose mast hoops."""
    reset_scene()
    acc = WAcc()
    rng = np.random.default_rng(6901)
    L = 9.4
    xs = np.linspace(0, L, 260)
    r = np.interp(xs, [0, 1.0, 7.9, 8.0, 9.4], [0.165, 0.17, 0.125, 0.105, 0.095])
    r = r * (1 + 0.012 * np.sin(xs * 1.7))                       # hand-adzed, not lathe-true
    C = np.stack([xs, 0.04 * np.sin(xs * 0.35), r], -1)            # lies on its side, slight sweep
    n = len(C)
    mast_r = r
    beam(acc, C, np.tile([0, 0, 1.0], (n, 1)), np.tile([0, 1.0, 0], (n, 1)), 2 * r, 2 * r, 6902, jag=(0.45, 0.0),
         erode=0.02, K=28, e=2.0)
    splinter_ring(acc, C[0] + [0.03, 0, 0], [-1.0, 0, 0], 0.16, 9, 6903)
    # hounds: cheek blocks either side below the masthead
    for side in (-1, 1):
        xs2 = np.linspace(7.35, 8.05, 16)
        rr = np.interp(xs2, xs, r)
        C2 = np.stack([xs2, side * (rr + 0.04), np.interp(xs2, xs, r)], -1)
        m = len(C2)
        beam(acc, C2, np.tile([0, 0, 1.0], (m, 1)), np.tile([0, 1.0, 0], (m, 1)), 0.09, np.linspace(0.10, 0.24, m), 6904 + side,
             erode=0.012)
    # trestle-tree remnant across the hounds
    C3 = np.stack([np.full(12, 8.08), np.linspace(-0.55, 0.38, 12), np.full(12, 0.105)], -1)
    beam(acc, C3, np.tile([1.0, 0, 0], (12, 1)), np.tile([0, 0, 1.0], (12, 1)), 0.11, 0.13, 6907, jag=(0, 0.25), erode=0.015)
    # iron bands
    for xb in (0.9, 2.6, 5.2, 7.25, 8.9):
        rb = float(np.interp(xb, xs, r)) + 0.011
        xs3 = np.linspace(xb - 0.045, xb + 0.045, 4)
        C4 = np.stack([xs3, np.interp(xs3, xs, C[:, 1]), np.interp(xs3, xs, r)], -1)
        beam(acc, C4, np.tile([0, 0, 1.0], (4, 1)), np.tile([0, 1.0, 0], (4, 1)), 2 * rb, 2 * rb, int(rng.integers(1e9)),
             erode=-0.006, K=28, e=2.0, colfn=iron_col)
    # loose mast hoops lying beside it
    for c, tilt in (((3.6, 0.42), 0.25), ((6.1, -0.40), -0.4)):
        a = np.linspace(0, 2 * math.pi, 40)
        R0 = 0.24
        C5 = np.stack([c[0] + R0 * np.cos(a), c[1] + R0 * np.sin(a) * math.cos(tilt), 0.03 + R0 * (1 + np.sin(a)) * abs(math.sin(tilt)) * 0.5], -1)
        m = len(C5)
        Up = np.tile([0, 0, 1.0], (m, 1))
        T = unit(np.gradient(C5, axis=0))
        Xv = unit(np.cross(T, Up))
        beam(acc, C5, Up, Xv, 0.022, 0.05, int(rng.integers(1e9)), erode=0.005)
    V = acc.verts()
    P, N = V[: 260 * 28], None
    Nn = unit(np.c_[np.zeros(len(P)), P[:, 1] - np.repeat(C[:, 1], 28), P[:, 2] - np.repeat(C[:, 2], 28)])
    bp, bn = clusters(P, Nn, 30, (6, 22), 0.15, 6911, smooth(-0.3, 0.5, Nn[:, 2]) + 0.2)
    barnacles(acc, bp, bn, 6912)
    return finish(acc, "Mast", "Сломанная нижняя мачта шхуны (~9,4 м), лежит на боку вдоль X, начало — у расщеплённого шпора "
                  "на уровне грунта (Z=0 — низ мачты). Топ с чиксами и остатком салинга, ржавые бугели, два соскочивших "
                  "сегарса рядом. Коллизия — hull. Один слот M_ShipwreckWood (железо — тот же материал по текстуре).",
                  tex, out, collision="hull", ao=0.3)


def board(acc, p0, p1, up, w, t, seed, jag=(0.0, 0.0), n=None, colfn=None, erode=0.006, base=WOOD):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    L = np.linalg.norm(p1 - p0)
    n = n or max(4, int(L / 0.04))
    C = p0 + (p1 - p0) * np.linspace(0, 1, n)[:, None]
    d = unit(p1 - p0)
    up = unit(np.asarray(up, float) - d * np.dot(up, d))
    xv = np.cross(d, up)
    return beam(acc, C, np.tile(up, (n, 1)), np.tile(xv, (n, 1)), w, t, seed, jag=jag, erode=erode, colfn=colfn, base=base, e=9.0, K=20)


def build_deck(out, tex):
    """Section of collapsed main deck: three cambered beams with a carling, broken deck planks
    and the coaming of the main hatch, lying flat on the seabed."""
    reset_scene()
    acc = WAcc()
    rng = np.random.default_rng(7901)
    yb = 1.55
    for j, x in enumerate((-1.0, 0.0, 1.05)):
        frac = (1.0, 0.8, 1.0)[j]
        ys = np.linspace(-yb, -yb + 2 * yb * frac, 40)
        z = 0.08 + 0.06 * (1 - (ys / yb) ** 2)
        C = np.stack([np.full_like(ys, x) + 0.03 * ys, ys, z], -1)
        beam(acc, C, np.tile([0, 0, 1.0], (40, 1)), np.tile([1.0, 0, 0], (40, 1)), 0.17, 0.16, int(rng.integers(1e9)),
             jag=(0.2, 0.3 if frac < 1 else 0.2), erode=0.018)
    # hatch coaming between beams
    hx, hy = (-0.55, 0.55), (-0.62, 0.45)
    zc = 0.16 + 0.07
    for (a, b) in (((hx[0], hy[0]), (hx[1], hy[0])), ((hx[0], hy[1]), (hx[1], hy[1])),
                   ((hx[0], hy[0]), (hx[0], hy[1])), ((hx[1], hy[0]), (hx[1], hy[1] - 0.35))):
        board(acc, (a[0], a[1], zc + 0.12), (b[0], b[1], zc + 0.12), (0, 0, 1.0), 0.07, 0.30, int(rng.integers(1e9)),
              jag=(0, 0.2 if b[1] == hy[1] - 0.35 else 0), erode=0.01)
    # deck planks along X, broken at different lengths, skipping the hatch opening
    for i, y in enumerate(np.arange(-1.45, 1.5, 0.215)):
        if rng.random() < 0.18:
            continue
        x0 = -1.45 + rng.uniform(-0.2, 0.3)
        x1 = 1.55 - rng.uniform(-0.1, 0.7)
        z = 0.08 + 0.06 * (1 - (y / yb) ** 2) + 0.08 + 0.03
        segs = [(x0, x1)]
        if hy[0] - 0.1 < y < hy[1] + 0.1:
            segs = [(x0, hx[0] - 0.04), (hx[1] + 0.04, x1)]
        for (a, b) in segs:
            if b - a < 0.25:
                continue
            board(acc, (a, y, z), (b, y, z), (0, 0, 1.0), 0.205, 0.055, int(rng.integers(1e9)),
                  jag=(0.18 * rng.random(), 0.25 * rng.random()), erode=0.01)
    # a loose plank and a block lying on top
    board(acc, (-0.9, -1.9, 0.03), (0.9, -1.4, 0.06), (0.05, 0, 1.0), 0.2, 0.05, 7921, jag=(0.2, 0.3))
    V = acc.verts()
    up = np.c_[np.zeros(len(V)), np.zeros(len(V)), np.ones(len(V))]
    bp, bn = clusters(V, up, 18, (5, 18), 0.12, 7931, (V[:, 2] > 0.25).astype(float) + 0.05)
    barnacles(acc, bp, bn, 7932)
    return finish(acc, "DeckSection", "Обломок главной палубы ~3 × 3,4 м: три бимса, палубный настил, комингс главного люка. "
                  "Лежит плашмя, начало — низ в центре. Коллизия — hull (можно заменить на complex).", tex, out, collision="hull", ao=0.4)


def build_crate(out, tex):
    """Cargo crate from the hold: corner battens, side boards with gaps, the lid caved in,
    one board gone so the silt inside shows."""
    reset_scene()
    acc = WAcc()
    rng = np.random.default_rng(8901)
    hx, hy, hz = 0.45, 0.30, 0.56
    bw, bt = 0.13, 0.022
    for sx in (-1, 1):
        for sy in (-1, 1):
            board(acc, (sx * (hx - 0.025), sy * (hy - 0.025), 0.0), (sx * (hx - 0.025), sy * (hy - 0.025), hz), (sx, 0, 0), 0.05, 0.05,
                  int(rng.integers(1e9)), erode=0.008)
    nb = 4
    for i in range(nb):
        z = 0.02 + bw / 2 + i * (hz - 0.04) / nb
        for sy in (-1, 1):
            if sy == 1 and i == 2:
                continue                                 # missing board
            jag = (0, 0.15) if (sy == 1 and i == 3) else (0, 0)
            x1 = hx if jag[1] == 0 else hx * 0.3
            board(acc, (-hx, sy * hy, z), (x1, sy * hy, z), (0, sy, 0), bw - 0.012, bt, int(rng.integers(1e9)), jag=jag)
        for sx in (-1, 1):
            board(acc, (sx * hx, -hy + 0.02, z), (sx * hx, hy - 0.02, z), (sx, 0, 0), bw - 0.012, bt, int(rng.integers(1e9)))
    for i in range(4):
        x = -hx + 0.07 + i * 0.25
        board(acc, (x, -hy, 0.011), (x, hy, 0.011), (0, 0, 1.0), 0.2, bt, int(rng.integers(1e9)))
    # caved-in lid: boards sag into the box, two broken in the middle
    for i in range(5):
        y = -hy + 0.06 + i * 0.12
        sag = 0.0 if i in (0, 4) else 0.10 + 0.05 * rng.random()
        if i == 2:
            board(acc, (-hx, y, hz + 0.01), (-0.05, y, hz - sag), (0, 0, 1.0), 0.11, bt, int(rng.integers(1e9)), jag=(0, 0.12))
            board(acc, (hx, y, hz + 0.01), (0.12, y, hz - sag * 0.8), (0, 0, 1.0), 0.11, bt, int(rng.integers(1e9)), jag=(0, 0.12))
            continue
        xs = np.linspace(-hx, hx, 24)
        z = hz + 0.01 - sag * np.sin(np.linspace(0, math.pi, 24))
        C = np.stack([xs, np.full_like(xs, y), z], -1)
        beam(acc, C, np.tile([0, 0, 1.0], (24, 1)), np.tile([0, 1.0, 0], (24, 1)), 0.11, bt, int(rng.integers(1e9)), erode=0.006)
    # silt inside, seen through the gaps
    X, Y = np.meshgrid(np.linspace(-hx + 0.03, hx - 0.03, 30), np.linspace(-hy + 0.03, hy - 0.03, 20), indexing="ij")
    Z = 0.30 + 0.05 * value_noise3(np.stack([X, Y, 0 * X], -1).reshape(-1, 3), 4, 8933, 3).reshape(X.shape) + 0.08 * (np.abs(Y) / hy) ** 2
    V = np.stack([X, Y, Z], -1).reshape(-1, 3)
    F = [list(f) for f in WAcc.grid_faces(*X.shape)]
    Fo = []
    for f in F:
        q = V[f]
        Fo.append(f if np.cross(q[1] - q[0], q[2] - q[0])[2] > 0 else f[::-1])
    acc.add(V, Fo, SILT * 0.9, 0.93, 0.0, V[:, :2], 1)
    Vv = acc.verts()
    Nn = unit(Vv - np.array([0, 0, hz * 0.4]))
    bp, bn = clusters(Vv, Nn, 14, (6, 20), 0.08, 8941, smooth(0.0, 0.6, Nn[:, 2]) + 0.3)
    barnacles(acc, bp, bn, 8942, scale=0.8)
    return finish(acc, "Crate", "Грузовой ящик из трюма 90 × 60 × 57 см: стойки, доски с щелями, провалившаяся крышка, "
                  "одной доски нет — внутри ил. Начало — низ в центре. Коллизия — hull.", tex, out, collision="hull", ao=0.15)


def build_barrel(out, tex):
    """Oak cask lying on its side: 22 bent staves, four rusted iron hoops (one burst and sprung),
    heads in the chime, one stave missing."""
    reset_scene()
    acc = WAcc()
    rng = np.random.default_rng(9901)
    Hh, Rb, Rh = 0.88, 0.31, 0.26
    nst = 22
    ax = np.linspace(-Hh / 2, Hh / 2, 36)
    prof = Rh + (Rb - Rh) * (1 - (ax / (Hh / 2)) ** 2)
    for i in range(nst):
        if i == 7:
            continue
        a = (i + 0.5) / nst * 2 * math.pi + rng.normal(0, 0.01)
        rad = prof + 0.012 * (i == 8)
        dirr = np.array([0.0, math.cos(a), math.sin(a)])
        C = np.stack([ax, rad * dirr[1], rad * dirr[2]], -1)
        w = 2 * math.pi * prof / nst * 0.97
        beam(acc, C, np.tile(dirr, (36, 1)), np.tile(np.cross([1.0, 0, 0], dirr), (36, 1)), w, 0.026, int(rng.integers(1e9)),
             erode=0.0025, K=16, e=10.0)
    for xh in (-0.36, -0.25, 0.25, 0.36):
        if xh == 0.25:
            continue                                     # this hoop rusted through and fell off
        rr = float(Rh + (Rb - Rh) * (1 - (xh / (Hh / 2)) ** 2)) + 0.016
        a = np.linspace(0, 2 * math.pi, 64)
        C = np.stack([np.full_like(a, xh), rr * np.cos(a), rr * np.sin(a)], -1)
        Up = unit(np.c_[np.zeros_like(a), np.cos(a), np.sin(a)])
        beam(acc, C, Up, np.tile([1.0, 0, 0], (64, 1)), 0.045, 0.007, int(rng.integers(1e9)), erode=-0.003, colfn=iron_col, K=8)
    # the burst hoop lying sprung on the sand beside the cask
    a = np.linspace(0.3, 2 * math.pi - 0.2, 60)
    C = np.stack([0.15 + 0.36 * np.cos(a), -0.55 + 0.33 * np.sin(a), np.full_like(a, -Rb + 0.01) + 0.02 * np.sin(a * 2)], -1)
    beam(acc, C, np.tile([0, 0, 1.0], (60, 1)), unit(np.c_[np.cos(a), np.sin(a), 0 * a]), 0.045, 0.007, 9911, erode=-0.003, colfn=iron_col, K=8)
    # heads
    for sx in (-1, 1):
        for j in range(5):
            y = -Rh + 0.02 + j * (2 * Rh - 0.04) / 4
            half = math.sqrt(max(Rh ** 2 - y ** 2, 0.001)) - 0.01
            board(acc, (sx * (Hh / 2 - 0.035), y, -half), (sx * (Hh / 2 - 0.035), y, half), (sx, 0, 0), (2 * Rh - 0.04) / 5 - 0.004,
                  0.03, int(rng.integers(1e9)), erode=0.004)
    Vv = acc.verts()
    Nn = unit(Vv * np.array([0, 1, 1.0]))
    bp, bn = clusters(Vv, Nn, 16, (6, 22), 0.09, 9921, smooth(0.0, 0.6, Nn[:, 2]) + 0.2)
    barnacles(acc, bp, bn, 9922, scale=0.8)
    acc.v = [v + np.array([0, 0, Rb + 0.01]) for v in acc.v]
    return finish(acc, "Barrel", "Дубовая бочка ~200 л, лежит на боку вдоль X: 22 клёпки (одной нет), ржавые железные обручи, "
                  "один лопнул и лежит рядом. Начало — низ в центре. Коллизия — hull.", tex, out, collision="hull", ao=0.15)


def build_anchor(out, tex):
    """Admiralty-pattern iron anchor (~1.9 m shank) lying as such anchors fall: iron stock flat on
    the sand, arms vertical, the lower fluke dug in and the upper one raised; thick concretion."""
    reset_scene()
    acc = WAcc()
    rng = np.random.default_rng(10901)
    Ls = 1.9
    parts = []                                       # (C, Up, Xv, W, H, K, e, erode)
    xs = np.linspace(0, Ls, 60)
    r = np.interp(xs, [0, 0.15, Ls - 0.2, Ls], [0.070, 0.064, 0.048, 0.050])
    C = np.stack([xs, 0 * xs, 0 * xs], -1)
    parts.append((C, np.tile([0, 0, 1.0], (60, 1)), np.tile([0, 1.0, 0], (60, 1)), 2 * r, 2 * r * 1.2, 16, 2.6, -0.010))
    # arms: arcs of one circle centred on the shank, in the XZ plane
    R = 0.78
    for sgn in (-1, 1):
        ang = np.linspace(math.pi, math.pi - 1.08, 34)
        P = np.stack([R + R * np.cos(ang), np.zeros_like(ang), -sgn * R * np.sin(ang)], -1)
        P[:, 2] *= -1 if sgn < 0 else 1
        P[:, 2] = sgn * np.abs(R * np.sin(ang))
        t = np.linspace(0, 1, len(P))
        rr = 0.072 - 0.036 * t
        T = unit(np.gradient(P, axis=0))
        Xv = np.tile([0, 1.0, 0], (len(P), 1))
        Up = unit(np.cross(T, Xv))
        parts.append((P, Up, Xv, 2 * rr * 1.15, 2 * rr, 14, 2.4, -0.012))
        # palm: broad spade across the arm plane, on the inner side near the bill
        m = 16
        tip = P[-1] + T[-1] * 0.07
        base_ = P[-14]
        Cf = base_ + (tip - base_) * np.linspace(0, 1, m)[:, None]
        Cf = Cf - Up[-8] * 0.02
        wf = 0.36 * np.sin(np.linspace(0.3, math.pi - 0.25, m)) ** 0.6
        parts.append((Cf, np.tile(Up[-8], (m, 1)), Xv[:m], wf, 0.04, 16, 4.0, -0.008))
    # ring through the eye
    a = np.linspace(0, 2 * math.pi, 48)
    Cr = np.stack([Ls + 0.19 + 0.17 * np.cos(a), np.zeros_like(a), 0.17 * np.sin(a)], -1)
    T = unit(np.gradient(Cr, axis=0))
    Xv = np.tile([0, 1.0, 0], (48, 1))
    parts.append((Cr, unit(np.cross(T, Xv)), Xv, 0.065, 0.065, 12, 2.0, -0.008))
    # stock across the arms' plane with ball ends
    ys = np.linspace(-1.0, 1.0, 50)
    Cs = np.stack([np.full_like(ys, Ls - 0.16), ys, np.zeros_like(ys)], -1)
    rs = 0.042 + 0.012 * (1 - np.abs(ys))
    parts.append((Cs, np.tile([0, 0, 1.0], (50, 1)), np.tile([1.0, 0, 0], (50, 1)), 2 * rs, 2 * rs, 14, 2.0, -0.008))
    for yb in (-1.0, 1.0):
        q = np.linspace(-1, 1, 10)
        Cb = np.stack([np.full(10, Ls - 0.16), yb + q * 0.06, np.zeros(10)], -1)
        wb = 0.12 * np.sqrt(np.clip(1 - q ** 2, 0.05, 1))
        parts.append((Cb, np.tile([0, 0, 1.0], (10, 1)), np.tile([1.0, 0, 0], (10, 1)), wb, wb, 14, 2.0, -0.006))
    # lay it down: stock flat on the sand, lower bill dug in
    low_tip = np.array([R + R * math.cos(math.pi - 1.08), 0, -R * math.sin(math.pi - 1.08)])
    stock_low = np.array([Ls - 0.16, 0, -0.054])
    th = math.atan2(stock_low[2] - low_tip[2], stock_low[0] - low_tip[0])
    c, s_ = math.cos(-th), math.sin(-th)
    Ry = np.array([[c, 0, s_], [0, 1, 0], [-s_, 0, c]])
    lift = -(Ry @ stock_low)[2]
    for (C, Up, Xv, W, H, K, e, er) in parts:
        C2 = C @ Ry.T + [0, 0, lift]
        beam(acc, C2, Up @ Ry.T, Xv @ Ry.T, W, H, int(rng.integers(1e9)), erode=er, K=K, e=e, colfn=iron_col)
    Vv = acc.verts()
    Nn = unit(Vv - Vv.mean(0))
    bp, bn = clusters(Vv, Nn, 14, (5, 16), 0.08, 10951, smooth(0.0, 0.6, Nn[:, 2]) + 0.2)
    barnacles(acc, bp, bn, 10952, scale=0.9)
    return finish(acc, "Anchor", "Адмиралтейский якорь шхуны (веретено 1,9 м), лежит как падают такие якоря: железный шток "
                  "плашмя на грунте, рога вертикально, нижняя лапа на 5–10 см в песке (Z=0 — уровень грунта), верхняя поднята; "
                  "рым, толстая корка ржавчины и известковых наростов. Коллизия — hull.",
                  tex, out, collision="hull", ao=0.2, grain=False)


BUILDERS = {
    "HullBow": build_hull_bow,
    "HullStern": build_hull_stern,
    "Mast": build_mast,
    "DeckSection": build_deck,
    "Crate": build_crate,
    "Barrel": build_barrel,
    "Anchor": build_anchor,
}


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("names", nargs="*")
    p.add_argument("--out", default="SourceArt/Models")
    p.add_argument("--tex", type=int, default=4096)
    a = p.parse_args(argv)
    for n in a.names or list(BUILDERS):
        BUILDERS[n](a.out, a.tex)


if __name__ == "__main__":
    main(sys.argv[1:])
