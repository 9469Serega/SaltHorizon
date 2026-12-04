import sys, runpy, math, random
L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
globals().update({k: v for k, v in L.items() if not k.startswith("__")})
"""Debris & materials group, detailed pass: the floating debris (plank, scrap, leaves, bottle) and the
inventory / hand-held resource items (stick, rope_coil, vine, cloth_fold, nails, hide, ingot, ore,
obsidian, stone_item, clay_item, turtle_shell, coconut).
Every builder exports the same .glb name, origin (world 0,0,0), up axis (+Z), forward (+Y) and bounding
box (within ~10%) as the base builder it replaces: debris floats with its origin just under the water
line, items sit on the first-person fist at 0.5 scale and are framed by the icon renderer.
Surfaces are painted in numpy onto real UV layouts, or baked from a dense sculpt (vertex colours +
geometry) onto a decimated low-poly cage. Helpers are copied from overrides/50_nature.py and
overrides/70_raft_props.py (not imported: importing an override module would re-run its builders)."""
import os
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, noise
import numpy as np

# ====================================================================== numpy texture painting

_TEXC = {}

def _tc(key, fn):
    if key not in _TEXC:
        _TEXC[key] = fn()
    return _TEXC[key]

def grid(H, W):
    """u (columns) and v (rows) in [0, 1); row 0 is v = 0 (bottom of the Blender image)."""
    v, u = np.mgrid[0:H, 0:W].astype(np.float32)
    return u / W, v / H

def fn2(H, W, sy, sx, seed):
    """Tileable gaussian-filtered noise (unit variance); sy/sx = feature size in px along v/u."""
    rng = np.random.default_rng(seed)
    w = rng.standard_normal((H, W))
    fy = np.fft.fftfreq(H)[:, None]; fx = np.fft.fftfreq(W)[None, :]
    filt = np.exp(-((fx * sx) ** 2 + (fy * sy) ** 2) * (math.pi ** 2) * 0.5)
    n = np.real(np.fft.ifft2(np.fft.fft2(w) * filt))
    return ((n - n.mean()) / (n.std() + 1e-9)).astype(np.float32)

def cellular(H, W, n, seed, aniso=(1.0, 1.0)):
    """Tileable Worley noise: F1, F2 (uv units) and cell index."""
    rng = np.random.default_rng(seed)
    pts = rng.random((n, 2)).astype(np.float32)
    u, v = grid(H, W)
    f1 = np.full((H, W), 9.0, np.float32); f2 = f1.copy(); idx = np.zeros((H, W), np.int32)
    for i, (px, py) in enumerate(pts):
        du = np.abs(u - px); du = np.minimum(du, 1 - du) * aniso[0]
        dv = np.abs(v - py); dv = np.minimum(dv, 1 - dv) * aniso[1]
        d = np.sqrt(du * du + dv * dv)
        c = d < f1
        f2 = np.where(c, f1, np.minimum(f2, d))
        idx = np.where(c, i, idx)
        f1 = np.where(c, d, f1)
    return f1, f2, idx

def sst(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)

def lerp(a, b, t):
    if isinstance(t, np.ndarray) and t.ndim == 2:
        t = t[..., None]
    return a + (b - a) * t

def colr(val, base):
    return np.stack([val * base[0], val * base[1], val * base[2]], -1).astype(np.float32)

def blur(h, k=1):
    for _ in range(k):
        h = (h + np.roll(h, 1, 0) + np.roll(h, -1, 0) + np.roll(h, 1, 1) + np.roll(h, -1, 1)) / 5.0
    return h

def stamp(H, W, n, rmin, rmax, seed, mask=None, aspect=1.0, ring=False):
    """n soft discs (wrap-around). mask(row, col) -> placement probability. Returns (cover, height)."""
    rng = np.random.default_rng(seed)
    cov = np.zeros((H, W), np.float32); hgt = np.zeros((H, W), np.float32)
    placed = 0; tries = 0
    while placed < n and tries < n * 30:
        tries += 1
        cy, cx = rng.random() * H, rng.random() * W
        if mask is not None and rng.random() > mask(int(cy) % H, int(cx) % W):
            continue
        placed += 1
        r = rng.uniform(rmin, rmax); rx = r * aspect
        y0, y1 = int(cy - r) - 1, int(cy + r) + 2
        x0, x1 = int(cx - rx) - 1, int(cx + rx) + 2
        yy, xx = np.mgrid[y0:y1, x0:x1]
        d = np.sqrt(((yy - cy) / r) ** 2 + ((xx - cx) / rx) ** 2)
        c = np.clip((1 - d) * 3, 0, 1)
        hh = np.clip(1 - d * d, 0, 1) ** 0.5
        if ring:
            hh = hh * (1 - 0.8 * np.exp(-(d / 0.35) ** 2))
        cov[yy % H, xx % W] = np.maximum(cov[yy % H, xx % W], c)
        hgt[yy % H, xx % W] = np.maximum(hgt[yy % H, xx % W], hh)
    return cov, hgt

def _img2(name, arr, noncolor=False):
    arr = np.asarray(arr, np.float32)
    if arr.ndim == 2:
        arr = np.repeat(arr[..., None], 3, 2)
    H, W = arr.shape[:2]
    img = bpy.data.images.new(name, W, H, alpha=False)
    if noncolor:
        img.colorspace_settings.name = "Non-Color"
    rgba = np.ones((H, W, 4), np.float32)
    rgba[:, :, :3] = np.clip(arr[:, :, :3], 0, 1)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img

def h2n(h, strength, norm=True):
    hn = (h - h.mean()) / (h.std() + 1e-6) if norm else h
    gx = (np.roll(hn, -1, 1) - np.roll(hn, 1, 1)) * strength * 0.25
    gy = (np.roll(hn, -1, 0) - np.roll(hn, 1, 0)) * strength * 0.25
    n = np.dstack([-gx, -gy, np.ones_like(hn)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return n * 0.5 + 0.5

def tmat(name, rgb, h=None, rough=0.8, metal=0.0, nstr=1.0, rmap=None, mmap=None, double=False, hnorm=True):
    """Material from painted maps: colour, normal (from height h), optional roughness/metal maps."""
    name = "dm_" + name
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = _img2(name + "_tex", rgb)
    nt.links.new(t.outputs["Color"], bs.inputs["Base Color"])
    if h is not None and nstr > 0:
        tq = nt.nodes.new("ShaderNodeTexImage"); tq.image = _img2(name + "_nrm", h2n(h, nstr, hnorm), True)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(tq.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bs.inputs["Normal"])
    if rmap is not None or mmap is not None:
        H, W = rgb.shape[:2]
        rr = rmap if rmap is not None else np.full((H, W), rough, np.float32)
        mm = mmap if mmap is not None else np.full((H, W), metal, np.float32)
        tm = nt.nodes.new("ShaderNodeTexImage")
        tm.image = _img2(name + "_mr", np.dstack([np.zeros((H, W), np.float32), rr, mm]), True)
        sp = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tm.outputs["Color"], sp.inputs["Color"])
        nt.links.new(sp.outputs["Green"], bs.inputs["Roughness"]); nt.links.new(sp.outputs["Blue"], bs.inputs["Metallic"])
    m.use_backface_culling = not double
    return m

# ---------------------------------------------------------------- shared texture recipes

def T_rust(seed, S=512, base=(0.33, 0.19, 0.11), pit=1.0, scale=1.0):
    n = fn2(S, S, 40 * scale, 40 * scale, seed); n2 = fn2(S, S, 6 * scale, 6 * scale, seed + 1); n3 = fn2(S, S, 2, 2, seed + 2)
    flake = np.clip(n2 - 0.8, 0, 1)
    val = 0.8 + 0.12 * n + 0.08 * n2 + 0.06 * n3
    col = colr(val, base)
    col = lerp(col, colr(val, (0.17, 0.11, 0.08)), np.clip(-n * 0.6, 0, 1))
    col = lerp(col, colr(val, (0.52, 0.30, 0.14)), flake * 0.6)
    h = 0.6 * n2 + 0.4 * n3 * pit + flake
    return col, h

def T_rope(base, seed, S=256, twists=3, strands=3):
    """Laid rope: u along the rope (twists strand crossings per tile), v around (strands lobes)."""
    u, v = grid(S, S)
    ph = (u * twists + v * strands) * 2 * math.pi
    s = np.sin(ph) * 0.5 + 0.5
    groove = (1 - s) ** 4
    # yarns inside each strand: finer diagonal lines at a steeper angle
    yarn = np.sin((u * twists * 5 - v * strands * 2) * 2 * math.pi) * 0.5 + 0.5
    fib = fn2(S, S, 1.5, 6, seed)
    big = fn2(S, S, 120, 120, seed + 1)
    val = 0.9 - 0.45 * groove + 0.06 * fib + 0.05 * big + 0.05 * yarn * s
    h = s * 1.2 + 0.25 * fib + 0.15 * yarn * s
    return colr(val, base), h

# ====================================================================== geometry helpers

_R = random.Random(0)

def begin(seed=0):
    reset()
    _R.seed(seed)

def mk(verts, faces, mats, name="mesh", smooth=True, fuv=None, fmi=None, recalc=False):
    if not isinstance(mats, (list, tuple)):
        mats = [mats]
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    for m in mats:
        if m is not None:
            me.materials.append(m)
    if fmi is not None:
        me.polygons.foreach_set("material_index", list(fmi))
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    uvl = me.uv_layers.new(name="UVMap")
    if fuv is not None:
        flat = [c for f in fuv for uv in f for c in uv]
        uvl.data.foreach_set("uv", flat)
    if recalc:
        recalc_normals(o)
    me.update()
    return o

def recalc_normals(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data); bm.free()

def frames(pts):
    """Parallel-transport frames (T, N, B) along a polyline."""
    n = len(pts); T = []
    for i in range(n):
        d = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
        T.append(d.normalized())
    up = Vector((0, 0, 1)) if abs(T[0].z) < 0.9 else Vector((1, 0, 0))
    N = [T[0].cross(up).normalized()]
    for i in range(1, n):
        q = T[i - 1].rotation_difference(T[i])
        nn = q @ N[-1]
        nn = (nn - T[i] * nn.dot(T[i])).normalized()
        N.append(nn)
    B = [T[i].cross(N[i]).normalized() for i in range(n)]
    return T, N, B

def tube(pts, r, mats, n=8, name="tube", rfn=None, us=10.0, vrep=1.0, caps=(True, True), cap_mi=None,
         mfn=None, uoff=0.0, smooth=True, up=None, cap_dome=0.0):
    """Sweep a ring along pts (parallel transport). r: float or t->float; rfn(t, th) radius factor.
    UV: u = length * us (+uoff), v = around * vrep. Caps get planar UVs and material cap_mi."""
    pts = [Vector(p) for p in pts]
    N_ = len(pts)
    T, Nn, Bn = frames(pts)
    if up is not None:      # orient the first frame so N points along `up` (twist control)
        u0 = Vector(up); u0 = (u0 - T[0] * u0.dot(T[0])).normalized()
        ang = Nn[0].angle(u0)
        if Nn[0].cross(u0).dot(T[0]) < 0: ang = -ang
        Nn = [(Matrix.Rotation(ang, 3, T[i]) @ Nn[i]) for i in range(N_)]
        Bn = [T[i].cross(Nn[i]).normalized() for i in range(N_)]
    Ls = [0.0]
    for i in range(1, N_):
        Ls.append(Ls[-1] + (pts[i] - pts[i - 1]).length)
    tot = max(Ls[-1], 1e-6)
    verts, faces, fuv, fmi = [], [], [], []
    for i in range(N_):
        t = Ls[i] / tot
        rr0 = r(t) if callable(r) else r
        for k in range(n + 1):
            th = 2 * math.pi * k / n
            rr = rr0 * (rfn(t, th) if rfn else 1.0)
            verts.append(pts[i] + (Nn[i] * math.cos(th) + Bn[i] * math.sin(th)) * rr)
    W = n + 1
    for i in range(N_ - 1):
        mi = mfn((Ls[i] + Ls[i + 1]) * 0.5 / tot) if mfn else 0
        for k in range(n):
            a = i * W + k
            faces.append((a, a + 1, a + W + 1, a + W))
            u0_, u1_ = uoff + Ls[i] * us, uoff + Ls[i + 1] * us
            fuv.append(((u0_, k / n * vrep), (u0_, (k + 1) / n * vrep), (u1_, (k + 1) / n * vrep), (u1_, k / n * vrep)))
            fmi.append(mi)
    for (i, flag, sgn) in ((0, caps[0], -1), (N_ - 1, caps[1], 1)):
        if not flag:
            continue
        rr0 = r(i / max(N_ - 1, 1)) if callable(r) else r
        c = len(verts); verts.append(pts[i] + T[i] * sgn * cap_dome * rr0)
        for k in range(n):
            a = i * W + k
            f = (a, a + 1, c) if sgn > 0 else (a + 1, a, c)
            faces.append(f)
            uv = []
            for vi in f:
                dlt = verts[vi] - pts[i]
                uv.append((0.5 + dlt.dot(Nn[i]) / (2.2 * max(rr0, 1e-4)), 0.5 + dlt.dot(Bn[i]) / (2.2 * max(rr0, 1e-4))))
            fuv.append(tuple(uv)); fmi.append(cap_mi if cap_mi is not None else 0)
    o = mk(verts, faces, mats, name, smooth, fuv=fuv, fmi=fmi)
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bm.to_mesh(o.data); bm.free()
    return o

def lathe(prof, n, mats, name="lathe", smooth=True, rfn=None, fmi_fn=None, phase=0.0, vmap=None):
    """Revolve (r, z) profile around Z. UV: u = angle 0..1, v = vmap(j) (default: normalised profile length)."""
    Ls = [0.0]
    for j in range(1, len(prof)):
        Ls.append(Ls[-1] + math.hypot(prof[j][0] - prof[j - 1][0], prof[j][1] - prof[j - 1][1]))
    tot = max(Ls[-1], 1e-6)
    V = [vmap(j) if vmap else Ls[j] / tot for j in range(len(prof))]
    verts, faces, fuv, fmi, rings = [], [], [], [], []
    for j, (r, z) in enumerate(prof):
        if r < 1e-7:
            rings.append([len(verts)]); verts.append((0, 0, z)); continue
        idx = []
        for k in range(n + 1):
            a = 2 * math.pi * k / n + phase
            rr = r * (rfn(j, k % n, a) if rfn else 1.0)
            idx.append(len(verts)); verts.append((math.cos(a) * rr, math.sin(a) * rr, z))
        rings.append(idx)
    for j in range(len(prof) - 1):
        A, B = rings[j], rings[j + 1]
        for k in range(n):
            mi = fmi_fn(j, k) if fmi_fn else 0
            if len(A) == 1 and len(B) == 1:
                continue
            if len(A) == 1:
                faces.append((A[0], B[k + 1], B[k])); fuv.append((((k + 0.5) / n, V[j]), ((k + 1) / n, V[j + 1]), (k / n, V[j + 1])))
            elif len(B) == 1:
                faces.append((A[k], A[k + 1], B[0])); fuv.append(((k / n, V[j]), ((k + 1) / n, V[j]), ((k + 0.5) / n, V[j + 1])))
            else:
                faces.append((A[k], A[k + 1], B[k + 1], B[k])); fuv.append(((k / n, V[j]), ((k + 1) / n, V[j]), ((k + 1) / n, V[j + 1]), (k / n, V[j + 1])))
            fmi.append(mi)
    o = mk(verts, faces, mats, name, smooth, fuv=fuv, fmi=fmi)
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bm.to_mesh(o.data); bm.free()
    return o

def blade(pts_fn, segs, cols, m, name="blade", uv_fn=None):
    """Ribbon/leaf surface: pts_fn(t, s) for t in [0,1] along, s in [-1,1] across. UV (t, (s+1)/2)."""
    vs, fs, fuv = [], [], []
    for i in range(segs + 1):
        for j in range(cols + 1):
            vs.append(pts_fn(i / segs, -1 + 2 * j / cols))
    W = cols + 1
    for i in range(segs):
        for j in range(cols):
            a = i * W + j
            fs.append((a, a + 1, a + W + 1, a + W))
            q = [(i / segs, j / cols), (i / segs, (j + 1) / cols), ((i + 1) / segs, (j + 1) / cols), ((i + 1) / segs, j / cols)]
            fuv.append([uv_fn(*c) for c in q] if uv_fn else q)
    return mk(vs, fs, m, name, True, fuv=fuv)

def bbox(objs=None):
    mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
    bpy.context.view_layer.update()
    for o in (objs or [o for o in bpy.context.scene.objects if o.type == "MESH"]):
        dg = bpy.context.evaluated_depsgraph_get()
        e = o.evaluated_get(dg); me = e.to_mesh()
        for v in me.vertices:
            w = o.matrix_world @ v.co
            mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
        e.to_mesh_clear()
    return mn, mx

def fit_bbox(o, tmin, tmax, axes=(0, 1, 2)):
    """Per-axis affine map of joined object o's bbox onto the target box (origin stays world 0)."""
    co = np.zeros(len(o.data.vertices) * 3, np.float32); o.data.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    mn = co.min(0); mx = co.max(0)
    for a in axes:
        s = (tmax[a] - tmin[a]) / max(mx[a] - mn[a], 1e-6)
        co[:, a] = tmin[a] + (co[:, a] - mn[a]) * s
    o.data.vertices.foreach_set("co", co.ravel()); o.data.update()

def tris_count():
    t = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for o in bpy.context.scene.objects:
        if o.type != "MESH":
            continue
        e = o.evaluated_get(dg); me = e.to_mesh()
        me.calc_loop_triangles(); t += len(me.loop_triangles)
        e.to_mesh_clear()
    return t

def finish(name, fit=None):
    """Join everything (origin = world 0), optionally fit to the base bbox, export."""
    o = everything_joined(name)
    if fit is not None:
        mn, mx = bbox([o])
        print("PREFIT %-12s min=(%.3f %.3f %.3f) max=(%.3f %.3f %.3f)" % (name, *mn, *mx))
        fit_bbox(o, fit[0], fit[1], fit[2] if len(fit) > 2 else (0, 1, 2))
    mn, mx = bbox([o])
    print("STATS %-13s tris=%5d min=(%.3f %.3f %.3f) max=(%.3f %.3f %.3f)" % (name, tris_count(), *mn, *mx))
    export(name)
    return o

# ---------------------------------------------------------------- dense sculpt -> low-poly bake

def lin(c):
    return tuple(x ** 2.2 for x in c)

def ico_np(subdiv, name="ico"):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    return o

def np_noise(P, freq, off=(0, 0, 0)):
    o = Vector(off)
    return np.array([noise.noise(Vector(p) * freq + o) for p in P], np.float32)

def np_set_co(o, P):
    o.data.vertices.foreach_set("co", np.asarray(P, np.float32).ravel()); o.data.update()

def np_get(o):
    me = o.data
    me.update()
    co = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co)
    nr = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("normal", nr)
    return co.reshape(-1, 3), nr.reshape(-1, 3)

def set_vcol(o, rgb_srgb, name="Col"):
    me = o.data
    ca = me.color_attributes.new(name, "FLOAT_COLOR", "POINT")
    c = np.ones((len(me.vertices), 4), np.float32)
    c[:, :3] = np.clip(rgb_srgb, 0, 1) ** 2.2
    ca.data.foreach_set("color", c.ravel())

def set_attr(o, arr3, name):
    me = o.data
    ca = me.color_attributes.new(name, "FLOAT_COLOR", "POINT")
    c = np.ones((len(me.vertices), 4), np.float32); c[:, :3] = arr3
    ca.data.foreach_set("color", c.ravel())

def decimate_copy(o, tris, name):
    lo = o.copy(); lo.data = o.data.copy(); lo.name = name
    bpy.context.collection.objects.link(lo)
    for c in list(lo.data.color_attributes):
        lo.data.color_attributes.remove(c)
    cur = sum(len(p.vertices) - 2 for p in lo.data.polygons)
    md = lo.modifiers.new("dec", "DECIMATE"); md.ratio = min(1.0, tris / max(cur, 1))
    bpy.context.view_layer.objects.active = lo
    bpy.ops.object.select_all(action="DESELECT"); lo.select_set(True)
    bpy.ops.object.modifier_apply(modifier=md.name)
    for p in lo.data.polygons: p.use_smooth = True
    return lo

def uv_unwrap(o, angle=66, margin=0.004):
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    me = o.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(angle), island_margin=margin)
    bpy.ops.object.mode_set(mode="OBJECT")

def bake_hi(hi, lo, name, res=512, rough=0.8, metal=0.0, extrusion=0.01, ray=0.03, mr_attr=None):
    """Bake hi (vertex colour 'Col', optional 'MR' attr = (0, rough, metal)) onto lo's fresh UVs:
    colour + tangent normal (+ rough/metal). lo gets the final material, hi is deleted."""
    name = "dm_" + name
    uv_unwrap(lo)
    hm = bpy.data.materials.new(name + "_hi"); hm.use_nodes = True; hn = hm.node_tree
    vc = hn.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"
    em = hn.nodes.new("ShaderNodeEmission"); hn.links.new(vc.outputs["Color"], em.inputs["Color"])
    hout = hn.nodes["Material Output"]; hb = hn.nodes["Principled BSDF"]
    hn.links.new(em.outputs[0], hout.inputs["Surface"])
    hi.data.materials.clear(); hi.data.materials.append(hm)
    for p in hi.data.polygons: p.use_smooth = True
    lm = bpy.data.materials.new(name + "_lo"); lm.use_nodes = True; ln = lm.node_tree
    tgt = ln.nodes.new("ShaderNodeTexImage"); ln.nodes.active = tgt
    lo.data.materials.clear(); lo.data.materials.append(lm)
    sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.samples = 1; sc.cycles.device = "CPU"
    bpy.ops.object.select_all(action="DESELECT"); hi.select_set(True); lo.select_set(True); bpy.context.view_layer.objects.active = lo
    kw = dict(use_selected_to_active=True, cage_extrusion=extrusion, max_ray_distance=ray, margin=4)
    ci = bpy.data.images.new(name + "_tex", res, res); tgt.image = ci
    bpy.ops.object.bake(type="EMIT", **kw); ci.pack()
    hn.links.new(hb.outputs[0], hout.inputs["Surface"])
    ni = bpy.data.images.new(name + "_nrm", res, res); ni.colorspace_settings.name = "Non-Color"; tgt.image = ni
    bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT", **kw); ni.pack()
    mi = None
    if mr_attr:
        vc.layer_name = mr_attr
        hn.links.new(em.outputs[0], hout.inputs["Surface"])
        mi = bpy.data.images.new(name + "_mr", res, res); mi.colorspace_settings.name = "Non-Color"; tgt.image = mi
        bpy.ops.object.bake(type="EMIT", **kw); mi.pack()
    m = bpy.data.materials.new(name); m.use_nodes = True; fn = m.node_tree; m.use_backface_culling = True
    fb = fn.nodes["Principled BSDF"]
    fb.inputs["Roughness"].default_value = rough; fb.inputs["Metallic"].default_value = metal
    t = fn.nodes.new("ShaderNodeTexImage"); t.image = ci; fn.links.new(t.outputs["Color"], fb.inputs["Base Color"])
    t = fn.nodes.new("ShaderNodeTexImage"); t.image = ni
    nm = fn.nodes.new("ShaderNodeNormalMap"); fn.links.new(t.outputs["Color"], nm.inputs["Color"]); fn.links.new(nm.outputs["Normal"], fb.inputs["Normal"])
    if mi is not None:
        t = fn.nodes.new("ShaderNodeTexImage"); t.image = mi
        sp = fn.nodes.new("ShaderNodeSeparateColor"); fn.links.new(t.outputs["Color"], sp.inputs["Color"])
        fn.links.new(sp.outputs["Green"], fb.inputs["Roughness"]); fn.links.new(sp.outputs["Blue"], fb.inputs["Metallic"])
    lo.data.materials.clear(); lo.data.materials.append(m)
    bpy.data.objects.remove(hi, do_unlink=True)
    for mm in (hm, lm):
        bpy.data.materials.remove(mm)
    return m

def star_mesh(sdf, subdiv=6, rmax=1.0, name="hi", iters=26):
    """Dense star-shaped surface: bisect sdf(P) = 0 along rays from the origin (ico directions)."""
    o = ico_np(subdiv, name)
    U, _ = np_get(o)
    U = U / np.linalg.norm(U, axis=1, keepdims=True)
    lo_ = np.zeros(len(U), np.float32); hi_ = np.full(len(U), rmax, np.float32)
    for _ in range(iters):
        mid = (lo_ + hi_) * 0.5
        inside = sdf(U * mid[:, None]) < 0
        lo_ = np.where(inside, mid, lo_); hi_ = np.where(inside, hi_, mid)
    np_set_co(o, U * ((lo_ + hi_) * 0.5)[:, None])
    return o

def vnoise(P, freq, seed, octaves=1):
    """mathutils noise at points P (N,3), fbm-summed."""
    acc = np.zeros(len(P), np.float32); amp = 1.0; tot = 0.0
    for k in range(octaves):
        acc += amp * np_noise(P, freq * 2 ** k, (seed * 3.1 + k * 17.3, seed * 1.7 + k * 5.1, seed * 2.9 - k * 9.7))
        tot += amp; amp *= 0.5
    return acc / tot

def smooth_vals(o, vals, iters=2):
    """Average a per-vertex scalar with its edge neighbours."""
    me = o.data
    ed = np.zeros(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ed); ed = ed.reshape(-1, 2)
    i = np.concatenate([ed[:, 0], ed[:, 1]]); j = np.concatenate([ed[:, 1], ed[:, 0]])
    deg = np.bincount(i, minlength=len(vals)).astype(np.float32)
    for _ in range(iters):
        vals = 0.5 * vals + 0.5 * np.bincount(i, weights=vals[j], minlength=len(vals)) / np.maximum(deg, 1)
    return vals.astype(np.float32)

def mr_attr(o, rough, metal=None):
    n = len(o.data.vertices)
    a = np.zeros((n, 3), np.float32); a[:, 1] = rough
    if metal is not None: a[:, 2] = metal
    set_attr(o, a, "MR")


# ====================================================================== PLANK (floating debris + "wood" item)
# 1.2 x 0.22 x 0.05 board along X, centred on the origin. One sawn, worn end (-X), one end torn off
# a structure (+X): stepped break with splinters. A clinched nail point bent over on the top face,
# a flush nail head, empty nail holes with rust halos, checks, a knot, old paint left in the grain,
# algae film on the underside and along the waterline.

PL_HW, PL_HT = 0.104, 0.023
PL_V = {"top": (0.02, 0.40), "bot": (0.44, 0.82), "sp": (0.85, 0.91), "sn": (0.93, 0.99)}

def _pl_uv(x, y, z, reg):
    u = (x + 0.6) / 1.2
    v0, v1 = PL_V[reg]
    if reg == "top":   f = (y + PL_HW) / (2 * PL_HW)
    elif reg == "bot": f = (PL_HW - y) / (2 * PL_HW)
    else:              f = (z + PL_HT) / (2 * PL_HT)
    return (u, v0 + (v1 - v0) * min(max(f, 0.0), 1.0))

def T_plank(seed, holes, heads, H=512, W=1024):
    rng = np.random.default_rng(seed)
    u, v = grid(H, W)
    fib = fn2(H, W, 0.9, 40, seed); fib2 = fn2(H, W, 2.0, 140, seed + 1)
    warp = fn2(H, W, 70, 600, seed + 2); big = fn2(H, W, 80, 260, seed + 3)
    ring = np.sin((v * 36 + warp * 0.8 + 0.15 * fn2(H, W, 6, 50, seed + 4)) * 2 * math.pi) * 0.5 + 0.5
    late = ring ** 4
    val = 0.9 + 0.05 * fib + 0.03 * fib2 - 0.22 * late + 0.05 * big
    h = 0.35 * fib + 0.2 * fib2 + 0.8 * late
    # checks along the grain
    for k in range(14):
        v0 = rng.random(); u0 = rng.random(); ln = rng.uniform(0.04, 0.22)
        du = (u - u0) % 1.0
        on = (du < ln) * np.clip(np.sin(np.clip(du / ln, 0, 1) * math.pi), 0, 1) ** 0.5
        dv = (v - v0 - 0.002 * np.sin(u * 40 + k)) * H
        c = np.exp(-(dv / 0.7) ** 2) * on
        val -= 0.5 * c; h -= 2.5 * c
    # a knot on the top and one on the underside
    for (ku, kv) in ((0.31, 0.24), (0.72, 0.6)):
        du = (u - ku) * W; dv = (v - kv) * H
        d = np.sqrt((du / 2.6) ** 2 + dv ** 2)
        k = np.exp(-(d / 7.0) ** 2)
        val -= 0.45 * k + 0.12 * np.exp(-(d / 18.0) ** 2) * (np.sin(d * 0.8) * 0.5 + 0.5); h -= 1.2 * k
    col = colr(np.clip(val, 0.2, 1.2), (0.55, 0.42, 0.29))
    # sun weathering toward silver grey (strongest on the top face)
    lum = col.mean(-1, keepdims=True)
    grey = np.concatenate([lum * 1.03, lum * 1.02, lum * 1.0], -1) + 0.07
    top = ((v > PL_V["top"][0] - 0.02) & (v < PL_V["top"][1] + 0.02)).astype(np.float32)
    wth = np.clip(0.45 + 0.25 * big + 0.25 * top, 0, 0.95)
    col = lerp(col, grey, wth)
    rough = np.full((H, W), 0.86, np.float32) + 0.04 * fib
    # old pale-blue paint left in the low grain and in a few flaking patches on the top face
    pm = np.clip(fn2(H, W, 25, 90, seed + 5) * 0.8 - 0.55, 0, 1) * top
    pm = np.clip(pm * (0.2 + 1.4 * (1 - ring) ** 2) + np.clip(fn2(H, W, 10, 30, seed + 6) - 1.9, 0, 1) * top * 1.5, 0, 1)
    pcol = colr(0.92 + 0.05 * fib, (0.42, 0.54, 0.55))
    col = lerp(col, pcol, pm * 0.7)
    rough = rough - 0.2 * pm; h += 0.6 * pm
    # underside and lower side edges: waterlogged, green-brown algae film
    bot = ((v > PL_V["bot"][0] - 0.02) & (v < PL_V["bot"][1] + 0.02)).astype(np.float32)
    side = np.zeros((H, W), np.float32)
    for reg in ("sp", "sn"):
        a, b = PL_V[reg]
        zz = np.clip((v - a) / (b - a), 0, 1)
        side += ((v >= a - 0.01) & (v <= b + 0.01)) * sst(0.62, 0.25, zz)
    alg = np.clip(bot * (0.55 + 0.35 * fn2(H, W, 30, 60, seed + 7)) + side * (0.7 + 0.3 * fn2(H, W, 8, 30, seed + 8)), 0, 1)
    acol = colr(0.85 + 0.1 * fn2(H, W, 4, 4, seed + 9), (0.25, 0.27, 0.16))
    col = lerp(col * (1 - 0.25 * bot[..., None]), acol, alg * 0.75)
    rough = rough - 0.22 * alg
    # empty nail holes and flush heads: dark core, rust halo, rust bleeding along the grain
    px = lambda x: (x + 0.6) / 1.2 * W
    py = lambda y: (PL_V["top"][0] + (y + PL_HW) / (2 * PL_HW) * (PL_V["top"][1] - PL_V["top"][0])) * H
    for (x, y, hole) in [(a, b, True) for a, b in holes] + [(a, b, False) for a, b in heads]:
        cx, cy = px(x), py(y)
        du = u * W - cx; dv = v * H - cy
        d = np.sqrt(du * du + dv * dv)
        streak = np.exp(-(dv / 2.5) ** 2) * np.exp(-np.abs(du) / 26.0)
        halo = np.clip(np.exp(-(d / 9.0) ** 2) + 0.7 * streak, 0, 1)
        rc = colr(0.9 + 0.1 * fib, (0.36, 0.20, 0.10))
        col = lerp(col, rc, halo * 0.8)
        rough = rough + 0.05 * halo
        if hole:
            core = np.clip((3.2 - d) * 0.8, 0, 1)
            col = lerp(col, colr(np.full((H, W), 0.08, np.float32), (1, 1, 1)), core)
            h -= 3.0 * core
    return np.clip(col, 0, 1), h, np.clip(rough, 0.3, 1.0)

def T_endgrain(seed, fresh=False, S=256):
    u, v = grid(S, S)
    n = fn2(S, S, 20, 20, seed)
    r = np.sqrt(((u - 0.5) * 1.0) ** 2 + (v + 1.1) ** 2)       # pith far below the board: arcs
    ring = np.sin((r * 26 + n * 0.25) * 2 * math.pi) * 0.5 + 0.5
    pores = fn2(S, S, 1.2, 1.2, seed + 1)
    val = 0.82 + 0.1 * ring + 0.04 * pores + 0.04 * n
    if fresh:   # torn fibres: lighter, streaky
        fib = fn2(S, S, 1.0, 14, seed + 2)
        col = colr(np.clip(0.86 + 0.1 * fib + 0.05 * n, 0, 1.2), (0.60, 0.50, 0.39))
        return col, 1.2 * fib + 0.3 * n
    col = colr(val, (0.50, 0.42, 0.33))
    lum = col.mean(-1, keepdims=True)
    col = lerp(col, np.concatenate([lum, lum, lum * 0.97], -1) + 0.05, 0.55)
    chk = np.exp(-((np.abs(u - 0.47 - 0.05 * n) * S) / 0.9) ** 2) * (v > 0.3)
    col = col * (1 - 0.6 * chk[..., None])
    return col, ring * 0.8 + 0.3 * pores - 2.0 * chk

def M_RUST(seed=8100, base=(0.33, 0.19, 0.11)):
    rgb, h = _tc(("rust", seed, base), lambda: T_rust(seed, 256, base))
    return tmat("rust%d" % seed, rgb, h, 0.85, 0.25, 1.6)

def m_plank():
    begin(8000); rnd = random.Random(8000)
    holes = [(-0.47, -0.05), (0.0, 0.055), (0.47, 0.06)]
    heads = [(0.0, -0.052)]
    nail_pt = (-0.47, 0.046)
    rgb, h, rough = T_plank(8000, holes, heads + [nail_pt])
    wood = tmat("plank", rgb, h, 0.86, 0.0, 1.5, rmap=rough)
    eg = T_endgrain(8010); endm = tmat("plank_end", eg[0], eg[1], 0.9, 0.0, 1.2)
    fr = T_endgrain(8011, fresh=True); fresh = tmat("plank_torn", fr[0], fr[1], 0.9, 0.0, 1.6)
    rust = M_RUST(8100)
    hw, ht, c = PL_HW, PL_HT, 0.0065
    def corner(cy, cz, a0):
        return [(cy + math.cos(math.radians(a0 + k * 45)) * c, cz + math.sin(math.radians(a0 + k * 45)) * c) for k in range(3)]
    NI = 6
    ring = corner(hw - c, ht - c, 0)
    ring += [(hw - c - (2 * hw - 2 * c) * (i + 1) / (NI + 1), ht) for i in range(NI)]
    ring += corner(-hw + c, ht - c, 90) + corner(-hw + c, -ht + c, 180)
    ring += [(-hw + c + (2 * hw - 2 * c) * (i + 1) / (NI + 1), -ht) for i in range(NI)]
    ring += corner(hw - c, -ht + c, 270)
    NR = len(ring)
    arris = {1, NI + 4, NI + 7, 2 * NI + 10}          # the 45-degree vertex of each rounded corner
    seg_reg = []
    for k in range(NR):
        (y0, z0), (y1, z1) = ring[k], ring[(k + 1) % NR]
        ym, zm = (y0 + y1) / 2, (z0 + z1) / 2
        seg_reg.append("top" if zm >= ht - c * 0.5 else ("bot" if zm <= -ht + c * 0.5 else ("sp" if ym > 0 else "sn")))
    # torn end: stepped break in plan, upper fibres reach a little further than the lower ones
    jy = [-hw, -0.075, -0.045, -0.01, 0.025, 0.06, hw]
    jx = [0.0, 0.07, 0.025, 0.115, 0.05, 0.1, 0.035]
    def jag(y):
        for i in range(len(jy) - 1):
            if y <= jy[i + 1]:
                t = (y - jy[i]) / (jy[i + 1] - jy[i])
                t = t * t * (3 - 2 * t)
                return jx[i] + (jx[i + 1] - jx[i]) * t
        return jx[-1]
    def xend(y, z):
        return 0.6 - jag(y) - (0.016 if z < 0 else 0.0) * (0.5 + 0.5 * math.sin(y * 90))
    ss = [0.0, 0.006, 0.02] + [0.04 + 0.92 * i / 26 for i in range(27)] + [0.985, 1.0]
    verts, rest, faces, fuv, fmi = [], [], [], [], []
    off = Vector((3.3, 1.7, 0.4))
    for i, s in enumerate(ss):
        for k, (y, z) in enumerate(ring):
            sh = 0.86 if i == 0 else (0.92 if i == len(ss) - 1 else 1.0)
            y2, z2 = y * sh, z * sh
            x = -0.6 + s * (xend(y, z) + 0.6) if i else -0.6
            if i == 1: x = -0.596
            # dings on the arrises, a chipped notch on one edge
            p = Vector((x * 7.0, y2 * 7.0, z2 * 7.0)) + off
            if k in arris:
                d = 0.0022 * max(0.0, noise.noise(p * 1.3)) + 0.0012
                y2 -= math.copysign(d, y); z2 -= math.copysign(d * 0.7, z)
            if y > 0 and -0.16 < x < -0.07:
                y2 -= 0.011 * math.sin((x + 0.16) / 0.09 * math.pi) ** 2 * (0.6 + 0.4 * (z > 0)) * min(1.0, (y / hw) ** 3 * 1.5)
            y2 += 0.0006 * noise.noise(p * 3.0); z2 += 0.0004 * noise.noise(p * 3.0 + Vector((5, 0, 0)))
            verts.append(Vector((x, y2, z2))); rest.append((x, y, z))
    S_ = len(ss)
    for i in range(S_ - 1):
        for k in range(NR):
            k2 = (k + 1) % NR
            f = (i * NR + k, i * NR + k2, (i + 1) * NR + k2, (i + 1) * NR + k)
            faces.append(f); reg = seg_reg[k]
            fuv.append(tuple(_pl_uv(*rest[q], reg) for q in f)); fmi.append(0)
    for (i, sgn, mi) in ((0, -1, 1), (S_ - 1, 1, 2)):
        cidx = len(verts)
        cx = -0.6 - 0.0 if sgn < 0 else 0.6 - 0.065
        verts.append(Vector((cx, 0.0, 0.0))); rest.append((cx, 0.0, 0.0))
        for k in range(NR):
            k2 = (k + 1) % NR
            f = (i * NR + k2, i * NR + k, cidx) if sgn < 0 else (i * NR + k, i * NR + k2, cidx)
            faces.append(f)
            fuv.append(tuple((0.5 + verts[q].y / 0.24, 0.5 + verts[q].z / 0.06) for q in f)); fmi.append(mi)
    board = mk(verts, faces, [wood, endm, fresh], "board", True, fuv=fuv, fmi=fmi, recalc=True)
    # splinters standing out of the torn end
    for (ys, zs, L, w, th, bend) in ((-0.062, 0.012, 0.042, 0.009, 0.004, 0.004), (-0.02, -0.006, 0.03, 0.012, 0.005, -0.003),
                                     (0.045, 0.014, 0.05, 0.007, 0.003, 0.006), (0.075, -0.01, 0.026, 0.01, 0.004, -0.002),
                                     (-0.088, 0.0, 0.022, 0.006, 0.004, 0.0)):
        xb = xend(ys, zs) - 0.012
        xt = min(0.597, xb + L + 0.012)
        pts = [Vector((xb + (xt - xb) * t, ys + 0.002 * math.sin(t * 3), zs + bend * t * t)) for t in (0.0, 0.35, 0.7, 1.0)]
        tube(pts, lambda t, w=w: w * 0.5 * (1 - 0.92 * t ** 1.3), [fresh], 4, "splinter", up=(0, 1, 0),
             rfn=lambda t, a, th=th, w=w: 1.0 if abs(math.cos(a)) > 0.5 else th / w, us=6.0, caps=(False, True))
    # clinched nail point: comes up through the board and is hammered over along the grain
    nx, ny = nail_pt
    tube([(nx, ny, ht - 0.006), (nx, ny, ht + 0.003), (nx + 0.002, ny, ht + 0.0055), (nx + 0.008, ny + 0.001, ht + 0.0058),
          (nx + 0.02, ny + 0.003, ht + 0.005), (nx + 0.031, ny + 0.004, ht + 0.0045)],
         lambda t: 0.0021 * (1.0 - 0.75 * max(0.0, t - 0.7) / 0.3), [rust], 6, "nail", us=30.0)
    # flush nail head
    for (hx, hy) in heads:
        lathe([(0.0, ht + 0.0011), (0.0035, ht + 0.0008), (0.0047, ht - 0.0004), (0.004, ht - 0.002)], 10, [rust], "head").location = (hx, hy, 0)
    # warp the whole board: cupping, bow, twist, slight sweep
    bpy.context.view_layer.update()
    for o in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
        mw = o.matrix_world.copy(); o.matrix_world = Matrix.Identity(4)
        o.data.transform(mw)
        for vv in o.data.vertices:
            x, y, z = vv.co
            vv.co.z = z + 0.0022 * (y / PL_HW) ** 2 - 0.0011 + 0.0028 * (1 - (x / 0.6) ** 2) - 0.0014 + 0.025 * x * y
            vv.co.y = y + 0.004 * (1 - (x / 0.6) ** 2) - 0.002
    finish("plank")


# ====================================================================== LEAVES (floating debris + item)
# A bundle of three cut coconut-palm frond sections, fanned out from their cut stalk ends at the
# origin and tied together with a few turns of fibre. Pinnate leaflets folded in a shallow V,
# drooping at the tips; some torn or browning. Footprint of the base model: x 0..0.9, y +-0.43.

def T_leaflet(seed, base, dry=0.0, W=512, H=96):
    """u along the leaflet (0 = rachis, 1 = tip), v across (midrib at 0.5)."""
    u, v = grid(H, W)
    side = v - 0.5
    mid = np.exp(-(side / 0.035) ** 2)
    veins = (np.sin(v * 2 * math.pi * 11 + 0.3 * fn2(H, W, 30, 200, seed)) * 0.5 + 0.5) ** 6
    n = fn2(H, W, 20, 80, seed + 1); n2 = fn2(H, W, 3, 6, seed + 2)
    val = 0.86 + 0.06 * n + 0.03 * n2 + 0.22 * mid - 0.06 * veins
    col = colr(val, base)
    edge = sst(0.32, 0.5, np.abs(side))
    col = lerp(col, colr(val, (0.62, 0.58, 0.22)), edge * (0.25 + 0.5 * dry))
    # browning from the tip (and along the edges of dry ones), ragged boundary
    tipm = sst(0.78 - 0.35 * dry, 0.98, u + 0.06 * fn2(H, W, 8, 20, seed + 3) + 0.25 * dry * edge)
    col = lerp(col, colr(val, (0.50, 0.38, 0.20)), tipm * (0.55 + 0.4 * dry))
    spots = np.clip(fn2(H, W, 5, 12, seed + 4) - 2.0 + dry, 0, 1)
    col = lerp(col, colr(val, (0.32, 0.25, 0.14)), np.clip(spots * 2, 0, 1) * 0.7)
    h = 0.7 * mid - 0.4 * veins + 0.15 * n2
    return col, h

def T_rachis(seed, S=256):
    u, v = grid(S, S)
    fib = fn2(S, S, 1.5, 40, seed); big = fn2(S, S, 60, 120, seed + 1)
    groove = (np.sin(v * 2 * math.pi * 9 + 0.4 * fib) * 0.5 + 0.5) ** 3
    val = 0.86 + 0.05 * fib + 0.04 * big - 0.1 * groove
    col = colr(val, (0.62, 0.62, 0.30))
    col = lerp(col, colr(val, (0.52, 0.42, 0.24)), np.clip(0.3 - 0.4 * big, 0, 1))
    return col, 0.6 * fib - 0.6 * groove

def T_cut(seed, S=128, base=(0.78, 0.74, 0.55)):
    u, v = grid(S, S)
    n = fn2(S, S, 10, 10, seed)
    dots, dh = stamp(S, S, 70, 1.0, 2.0, seed + 1)
    val = 0.9 + 0.05 * n - 0.25 * dots
    return colr(val, base), dh * -1.0 + 0.3 * n

def m_leaves():
    begin(8200); rnd = random.Random(8200)
    lg = [tmat("leaflet%d" % i, *T_leaflet(8200 + i, b, d), rough=0.55, nstr=1.0, double=True)
          for i, (b, d) in enumerate((((0.21, 0.40, 0.12), 0.0), ((0.27, 0.44, 0.13), 0.15), ((0.42, 0.45, 0.17), 0.7)))]
    rach = tmat("rachis", *T_rachis(8210), rough=0.6, nstr=1.2)
    cut = tmat("frond_cut", *T_cut(8211), rough=0.8, nstr=0.8)
    twine = tmat("leaf_tie", *T_rope((0.46, 0.36, 0.22), 8212, 128, 2, 2), rough=0.95, nstr=1.5)
    Z = Vector((0, 0, 1))
    fronds = [(-0.36, (0.0, -0.016, 0.0), 0.88, 0.62, 0.22, 0), (0.03, (0.0, 0.0, 0.02), 0.94, 0.68, 0.26, 1), (0.36, (0.0, 0.016, 0.003), 0.84, 0.6, 0.2, 2)]
    tie_pts = []
    for fi, (yaw, b, Lf, pitch, bend, older) in enumerate(fronds):
        d = Vector((math.cos(yaw), math.sin(yaw), 0))
        sd = Vector((-d.y, d.x, 0))
        b = Vector(b)
        def spine(t, d=d, b=b, Lf=Lf, pitch=pitch, bend=bend, sd=sd, fi=fi):
            return b + d * (Lf * t) + Z * (Lf * (math.sin(pitch) * t - bend * t * t)) + sd * (0.03 * math.sin(t * 2.5 + fi) * t)
        pts = [spine(i / 10) for i in range(11)]
        tie_pts.append(spine(0.055))
        tube(pts, lambda t: 0.0115 * (1 - 0.78 * t) + 0.0015, [rach, cut], 7, "rachis", us=5.0, up=(0, 0, 1),
             rfn=lambda t, a: 1.0 - 0.3 * max(0.0, math.cos(a)), caps=(True, True), cap_mi=1)
        npair = 18
        for i in range(npair):
            ti = 0.12 + 0.86 * i / (npair - 1)
            A = spine(ti); f = (spine(ti + 0.01) - spine(ti - 0.01)).normalized()
            right = f.cross(Z).normalized()
            for s in (-1, 1):
                if rnd.random() < 0.06:
                    continue      # torn off
                al = math.radians(rnd.uniform(40, 52)); be = math.radians(rnd.uniform(16, 28))
                sideDir = right * s
                d0 = (f * math.cos(al) + sideDir * math.sin(al)).normalized()
                dr = (d0 * math.cos(be) + Z * math.sin(be)).normalized()
                ll = 0.44 * (Lf / 0.95) * math.sin(math.pi * (0.1 + 0.8 * ti)) ** 0.6 * rnd.uniform(0.85, 1.05)
                if rnd.random() < 0.12:
                    ll *= rnd.uniform(0.45, 0.7)       # broken leaflet
                wmax = rnd.uniform(0.016, 0.021)
                perp = dr.cross(Z).normalized()
                droop = rnd.uniform(1.3, 2.0)
                def P(tt, sv, A=A, dr=dr, ll=ll, wmax=wmax, perp=perp, droop=droop):
                    w = wmax * (min(1.0, tt / 0.22) ** 0.5) * (1 - max(0.0, (tt - 0.22) / 0.78) ** 1.6)
                    return A + dr * (ll * tt) - Z * (droop * (ll * tt) ** 2) + perp * (sv * w) + Z * (abs(sv) * w * 0.5)
                mi = 2 if (older and rnd.random() < 0.45) or rnd.random() < 0.12 else (0 if rnd.random() < 0.6 else 1)
                blade(P, 4, 2, lg[mi], "leaflet")
    # a few turns of fibre lashing the three stalks together
    c = sum(tie_pts, Vector()) / 3
    ry = max(abs(p.y - c.y) for p in tie_pts) + 0.016
    rz = max(abs(p.z - c.z) for p in tie_pts) + 0.014
    pts = []
    for i in range(3 * 16 + 1):
        th = i / 16 * 2 * math.pi
        pts.append(Vector((c.x - 0.016 + 0.032 * i / 48, c.y + ry * math.cos(th), c.z + rz * math.sin(th))))
    tube(pts, 0.0028, [twine], 5, "tie", us=40.0)
    finish("leaves", fit=((-0.013, -0.431, -0.007), (0.900, 0.431, 0.490)))


# ====================================================================== BOTTLE (floating debris + "plastic" item)
# A big sun-faded PET water bottle (upright, as the base model): petaloid-free flat base with a
# recessed centre, grip ribs, a torn faded label, shoulder, neck support ring and a knurled screw
# cap with a tamper ring. One side is crushed in. Algae film and goose-barnacle bases near the
# bottom from drifting. r = 0.12, z -0.15..0.30 like the base model.

def T_bottle(seed, vlab, vbot, W=512, H=512):
    rng = np.random.default_rng(seed)
    u, v = grid(H, W)
    n = fn2(H, W, 40, 40, seed); n2 = fn2(H, W, 3, 3, seed + 1)
    val = 0.95 + 0.03 * n + 0.01 * n2
    col = colr(val, (0.56, 0.68, 0.72))
    rough = np.full((H, W), 0.16, np.float32)
    h = 0.04 * n2
    # torn label: ragged left/right edges, part of the top edge peeled
    ra = 0.04 + 0.025 * fn2(H, W, 22, 5, seed + 2) + 0.01 * fn2(H, W, 4, 3, seed + 12); rb = 0.68 + 0.035 * fn2(H, W, 26, 6, seed + 3) + 0.01 * fn2(H, W, 3, 3, seed + 13)
    top_tear = vlab[1] - (0.035 + 0.025 * fn2(H, W, 6, 26, seed + 4)) * sst(0.4, 0.5, u)
    lab = ((u > ra) & (u < rb) & (v > vlab[0]) & (v < top_tear)).astype(np.float32)
    lab = blur(lab, 1)
    lv = (v - vlab[0]) / (vlab[1] - vlab[0])
    lcol = colr(0.92 + 0.04 * n + 0.02 * n2, (0.84, 0.84, 0.80))
    wave = 0.45 + 0.06 * np.sin(u * 2 * math.pi * 5 + 1.0)
    band = sst(wave - 0.01, wave + 0.01, lv) * sst(wave + 0.22, wave + 0.2, lv)
    lcol = lerp(lcol, colr(0.9 + 0.05 * n, (0.30, 0.47, 0.66)), band * 0.85)
    stripe = np.exp(-((lv - 0.82) / 0.025) ** 2)
    lcol = lerp(lcol, colr(0.9, (0.66, 0.30, 0.24)), stripe * 0.7)
    # sun fade + water stains on the label
    lcol = lerp(lcol, colr(np.ones_like(n), (0.80, 0.78, 0.70)), np.clip(0.35 + 0.3 * n, 0, 0.8))
    lcol = lcol * (1 - 0.12 * np.clip(fn2(H, W, 12, 12, seed + 5) - 0.5, 0, 1)[..., None])
    col = lerp(col, lcol, lab)
    rough = rough * (1 - lab) + 0.6 * lab
    h += 0.4 * lab
    # scuffs and fine scratches
    sc = np.clip(fn2(H, W, 1.0, 14, seed + 6) - 2.2, 0, 1) + np.clip(fn2(H, W, 12, 1.0, seed + 7) - 2.4, 0, 1)
    col = lerp(col, colr(np.ones_like(n), (0.78, 0.82, 0.84)), np.clip(sc * 2, 0, 0.6) * (1 - lab))
    rough = np.maximum(rough, np.clip(sc * 2, 0, 1) * 0.45)
    # algae film and barnacle bases toward the bottom (v < vbot = lower ribs)
    bm = sst(vbot + 0.06, vbot - 0.04, v + 0.05 * fn2(H, W, 14, 30, seed + 8))
    alg = np.clip(bm * (0.6 + 0.5 * fn2(H, W, 10, 10, seed + 9)), 0, 1)
    col = lerp(col, colr(0.85 + 0.15 * n2, (0.30, 0.36, 0.20)), alg * 0.7)
    rough = rough * (1 - alg) + 0.7 * alg
    bc, bh = stamp(H, W, 26, 2.0, 4.5, seed + 10, mask=lambda r, c: float(r / H < vbot + 0.02), ring=True)
    col = lerp(col, colr(0.9 + 0.1 * n2, (0.84, 0.82, 0.76)), bc * 0.9)
    rough = np.maximum(rough, bc * 0.8)
    h += 1.5 * bh
    return np.clip(col, 0, 1), h, np.clip(rough, 0.05, 1)

def T_cap(seed, W=256, H=64):
    u, v = grid(H, W)
    n = fn2(H, W, 10, 30, seed)
    knurl = np.sin(u * 2 * math.pi * 40) * 0.5 + 0.5
    val = 0.92 + 0.04 * n - 0.08 * knurl
    col = colr(val, (0.14, 0.33, 0.62))
    col = lerp(col, colr(val, (0.42, 0.52, 0.62)), np.clip(0.3 + 0.3 * n, 0, 1))      # sun faded
    return col, knurl * 1.0 + 0.2 * n

def m_bottle():
    begin(8300)
    prof = [(0.0, -0.128), (0.03, -0.131), (0.06, -0.140), (0.085, -0.147), (0.103, -0.150), (0.114, -0.1475),
            (0.119, -0.141), (0.120, -0.128),
            (0.120, -0.113), (0.1125, -0.107), (0.120, -0.101), (0.120, -0.092), (0.1125, -0.086), (0.120, -0.080),
            (0.120, -0.068), (0.1195, -0.060), (0.1195, -0.035), (0.1195, -0.01), (0.1195, 0.015), (0.1195, 0.04), (0.1195, 0.064), (0.120, 0.072),
            (0.120, 0.080), (0.1125, 0.086), (0.120, 0.092), (0.120, 0.101), (0.1125, 0.107), (0.120, 0.113),
            (0.1188, 0.127), (0.1152, 0.145), (0.106, 0.164), (0.092, 0.183), (0.075, 0.200), (0.058, 0.215),
            (0.044, 0.227), (0.034, 0.236), (0.031, 0.242), (0.042, 0.2435), (0.042, 0.2485), (0.031, 0.250),
            (0.0295, 0.256), (0.0, 0.257)]
    Ls = [0.0]
    for j in range(1, len(prof)):
        Ls.append(Ls[-1] + math.hypot(prof[j][0] - prof[j - 1][0], prof[j][1] - prof[j - 1][1]))
    vl = (Ls[15] / Ls[-1], Ls[20] / Ls[-1]); vb = Ls[8] / Ls[-1]
    rgb, h, rough = T_bottle(8300, vl, vb)
    pet = tmat("bottle", rgb, h, 0.16, 0.0, 1.0, rmap=rough, hnorm=False)
    cap = tmat("bottle_cap", *T_cap(8301), rough=0.45, nstr=1.2)
    body = lathe(prof, 28, [pet], "body")
    # crushed-in side: a soft dent with a crease
    for vv in body.data.vertices:
        x, y, z = vv.co
        a = math.atan2(y, x); r = math.hypot(x, y)
        if r < 0.05 or z < -0.14 or z > 0.2:
            continue
        da = (a - 0.7 + math.pi) % (2 * math.pi) - math.pi
        f = math.exp(-((da / 0.5) ** 2 + ((z - 0.01) / 0.075) ** 2))
        crease = math.exp(-(((z - 0.02 - 0.06 * da) / 0.012) ** 2)) * math.exp(-(da / 0.45) ** 2)
        k = 1 - 0.22 * f - 0.03 * crease
        vv.co.x, vv.co.y = x * k, y * k
    body.data.update()
    cprof = [(0.0, 0.300), (0.030, 0.300), (0.0336, 0.2986), (0.0345, 0.2955), (0.0345, 0.2600), (0.0336, 0.2585),
             (0.0352, 0.2575), (0.0352, 0.2525), (0.031, 0.2518), (0.0, 0.252)]
    lathe(cprof, 32, [cap], "cap", rfn=lambda j, k, a: (1.0 + 0.025 * (k % 2)) if 3 <= j <= 4 else 1.0)
    finish("bottle")

# ====================================================================== SCRAP (floating debris + item)
# A torn, folded piece of rusty galvanised corrugated sheet, a crushed length of threaded steel pipe
# with flaking red primer lying across it, and a loose bolt and nut. Footprint like the base model.

def T_galv(seed, holes, S=512):
    """Galvanised steel sheet: zinc spangle + white oxide bloom, rust from the edges, the fold and the
    nail holes, rust run-off along the corrugation valleys (v = along the ribs)."""
    u, v = grid(S, S)
    n = fn2(S, S, 50, 50, seed); n2 = fn2(S, S, 6, 6, seed + 1); n3 = fn2(S, S, 2, 2, seed + 2)
    f1, f2, idx = cellular(S, S, 90, seed + 3)
    spang = (idx % 7) / 7.0
    val = 0.86 + 0.06 * spang + 0.04 * n + 0.03 * n3
    col = colr(val, (0.52, 0.53, 0.52))
    bloom = np.clip(fn2(S, S, 12, 40, seed + 4) - 0.6, 0, 1)
    col = lerp(col, colr(0.95 + 0.05 * n3, (0.80, 0.80, 0.76)), bloom * 0.5)
    edge = np.minimum(np.minimum(u, 1 - u), np.minimum(v, 1 - v))
    fold = np.exp(-((v - 0.7) / 0.06) ** 2)
    rm = np.clip(sst(0.14, 0.0, edge) * 1.2 + fold * 0.9 + 0.75 * n + 0.45 * n2 - 0.45, 0, 1)
    valley = (np.cos(u * 2 * math.pi * 6) * 0.5 + 0.5) ** 3
    run = np.clip(fn2(S, S, 60, 2.0, seed + 5) * 0.8 + valley - 0.9, 0, 1) * sst(0.9, 0.3, v)
    rust_c = lerp(colr(0.9 + 0.1 * n3, (0.30, 0.16, 0.08)), colr(0.9 + 0.1 * n3, (0.55, 0.30, 0.13)), np.clip(n2 * 0.4 + 0.5, 0, 1))
    for (hu, hv) in holes:
        d = np.sqrt(((u - hu) * S) ** 2 + ((v - hv) * S) ** 2)
        rm = np.maximum(rm, np.exp(-(d / 14.0) ** 2))
        col = lerp(col, colr(np.full_like(n, 0.05), (1, 1, 1)), np.clip((4.0 - d) * 0.7, 0, 1))
    col = lerp(col, rust_c, np.clip(rm + run * 0.6, 0, 1))
    rough = 0.55 + 0.35 * np.clip(rm + run * 0.5, 0, 1) + 0.15 * bloom
    metal = 0.55 * (1 - np.clip(rm * 1.3 + bloom * 0.6, 0, 1))
    h = 0.5 * n2 * rm + 0.4 * n3 * rm + 0.2 * spang
    return np.clip(col, 0, 1), h, np.clip(rough, 0, 1), np.clip(metal, 0, 1)

def T_primer(seed, S=256):
    """Pipe steel: red primer flaking off a heavily rusted surface."""
    n = fn2(S, S, 30, 30, seed); n2 = fn2(S, S, 5, 5, seed + 1); n3 = fn2(S, S, 2, 2, seed + 2)
    rcol, rh = T_rust(seed + 3, S)
    paint = np.clip((n * 0.8 + n2 * 0.5 - 0.35) * 2.2, 0, 1)
    pc = colr(0.9 + 0.05 * n3, (0.38, 0.16, 0.11))
    col = lerp(rcol, pc, paint)
    edge = np.clip(paint * (1 - paint) * 4, 0, 1)
    col = col * (1 - 0.3 * edge[..., None])
    rough = 0.55 + 0.35 * (1 - paint)
    return np.clip(col, 0, 1), rh * (1 - paint) + 0.8 * paint, np.clip(rough, 0, 1)

def T_steel(seed, S=128):
    n = fn2(S, S, 10, 10, seed); n2 = fn2(S, S, 2, 2, seed + 1)
    rm = np.clip(n * 0.7 + n2 * 0.4 - 0.1, 0, 1)
    col = lerp(colr(0.85 + 0.05 * n2, (0.36, 0.36, 0.36)), colr(0.9 + 0.1 * n2, (0.40, 0.22, 0.11)), rm)
    return col, n2 * 0.6 + rm, np.clip(0.45 + 0.4 * rm, 0, 1), np.clip(0.7 * (1 - rm), 0, 1)

def m_scrap():
    begin(8400); rnd = random.Random(8400)
    holes = [(0.22, 0.28), (0.78, 0.31)]
    rgb, h, rough, metal = T_galv(8400, holes)
    galv = tmat("galv", rgb, h, 0.6, 0.6, 1.4, rmap=rough, mmap=metal)
    rgb, h, rough = T_primer(8401)
    pipe_m = tmat("pipe", rgb, h, 0.7, 0.2, 1.6, rmap=rough)
    rgb, h, rough, metal = T_steel(8402)
    steel = tmat("bolt", rgb, h, 0.5, 0.6, 1.0, rmap=rough, mmap=metal)
    # ---- corrugated sheet: ribs along local Y, folded up across the ribs, one torn corner
    nx, ny = 24, 14
    X0, X1, Y0, Y1 = -0.2, 0.2, -0.15, 0.15
    A, P = 0.0085, 0.0667
    yf, rb, ang = 0.03, 0.03, math.radians(66)
    verts, faces, fuv = [], [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            X = X0 + (X1 - X0) * i / nx; Y = Y0 + (Y1 - Y0) * j / ny
            Xc = min(X, X1 - 0.065 * max(0.0, (-0.04 - Y) / 0.11) - 0.008 * (0.5 + 0.5 * math.sin(Y * 140)))
            Xc = max(Xc, X0 + 0.01 * max(0.0, math.sin(Y * 60)) * (Y > 0.08))
            z = A * math.sin(2 * math.pi * Xc / P)
            # crumple near the fold
            z += 0.006 * noise.noise(Vector((Xc * 18, Y * 18, 0.3))) * math.exp(-((Y - yf) / 0.04) ** 2)
            # fold across the ribs around a cylinder of radius rb
            d = Y - yf
            if d > 0:
                th = min(d / rb, ang)
                Yp = yf + rb * math.sin(th); zp = rb * (1 - math.cos(th))
                rem = max(0.0, d - rb * ang)
                Yp += rem * math.cos(ang); zp += rem * math.sin(ang)
                nrm = Vector((0, -math.sin(th), math.cos(th)))
                p = Vector((Xc, Yp, zp)) + nrm * z
            else:
                p = Vector((Xc, Y, z))
            verts.append(p)
    W_ = nx + 1
    for j in range(ny):
        for i in range(nx):
            a = j * W_ + i
            faces.append((a, a + 1, a + W_ + 1, a + W_))
            fuv.append(tuple(((verts and (i + di) / nx), (j + dj) / ny) for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1))))
    # UV from the flat (unfolded) sheet position
    fuv = []
    for j in range(ny):
        for i in range(nx):
            q = []
            for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1)):
                q.append(((i + di) / nx, (j + dj) / ny))
            fuv.append(tuple(q))
    sheet = mk(verts, faces, [galv], "sheet", True, fuv=fuv)
    sd = sheet.modifiers.new("sd", "SOLIDIFY"); sd.thickness = 0.0018; sd.offset = 0.0; sd.use_even_offset = True
    SR = 0.8
    sheet.rotation_euler = (0.0, 0.0, SR); sheet.location = (-0.02, -0.07, -0.005)
    # ---- crushed threaded pipe caught in the crease of the fold: it lies along the fold line on the
    # corrugation crests, against the bent-up flap (it used to run straight through the flap)
    L, ro, ri = 0.3, 0.024, 0.0195
    pro = [(ri, 0.0), (ro, 0.0)]
    for k in range(9):
        pro.append((ro if k % 2 == 0 else ro - 0.0018, 0.005 + k * 0.0045))
    pro += [(ro, 0.06), (ro, L - 0.004), (ro - 0.002, L), (ri + 0.001, L), (ri, L - 0.003), (ri, 0.003)]
    Ls = [0.0]
    for j in range(1, len(pro)):
        Ls.append(Ls[-1] + math.hypot(pro[j][0] - pro[j - 1][0], pro[j][1] - pro[j - 1][1]))
    pipe = lathe(pro + [pro[0]], 16, [pipe_m], "pipe", vmap=lambda j: (Ls[j] if j < len(Ls) else Ls[-1] + 0.005) * 3.2)
    for vv in pipe.data.vertices:
        z = vv.co.z
        f = max(0.0, (z - (L - 0.09)) / 0.09) ** 1.5
        vv.co.x *= 1 - 0.55 * f; vv.co.y *= 1 + 0.42 * f          # flattened by a weight from above
        vv.co.y += 0.002 * noise.noise(Vector((vv.co.x * 40, vv.co.y * 40, z * 40)))
    recalc_normals(pipe)
    pipe.rotation_euler = (0.0, math.pi / 2, SR + 0.04)
    Msh = Matrix.Translation(sheet.location) @ Matrix.Rotation(SR, 4, "Z")
    pc = Msh @ Vector((-0.17, 0.021, 0.0))
    pipe.location = (pc.x, pc.y, 0.06)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    from mathutils.bvhtree import BVHTree
    es_ = sheet.evaluated_get(dg); sme = es_.to_mesh()
    tsh = BVHTree.FromPolygons([sheet.matrix_world @ v.co for v in sme.vertices], [tuple(q.vertices) for q in sme.polygons])
    es_.to_mesh_clear()
    PV = [v.co.copy() for v in pipe.data.vertices]; PF = [tuple(q.vertices) for q in pipe.data.polygons]
    def hits(zz):
        mw = Matrix.Translation((pc.x, pc.y, zz)) @ pipe.rotation_euler.to_matrix().to_4x4()
        return bool(tsh.overlap(BVHTree.FromPolygons([mw @ v for v in PV], PF)))
    zlo, zhi = -0.01, 0.06
    for _ in range(22):
        zm = (zlo + zhi) / 2
        if hits(zm): zlo = zm
        else: zhi = zm
    pipe.location = (pc.x, pc.y, zhi + 0.0004)
    bpy.context.view_layer.update()
    # ---- roofing bolt still through the sheet's first nail hole (on a crest), head on top, the
    # rusty nut half wound down the shank underneath
    Xh = X0 + (X1 - X0) * holes[0][0]; Yh = Y0 + (Y1 - Y0) * holes[0][1]
    zh = A * math.sin(2 * math.pi * Xh / P)
    hw = Msh @ Vector((Xh, Yh, zh))
    bolt = lathe([(0.0, -0.005), (0.0118, -0.005), (0.0125, -0.004), (0.0125, 0.0), (0.0055, 0.0)] +
                 [(0.0055 if k % 2 == 0 else 0.0047, 0.004 + k * 0.0035) for k in range(7)] + [(0.0045, 0.027), (0.0, 0.028)],
                 6, [steel], "bolt", rfn=lambda j, k, a: 1.0)
    bolt.rotation_euler = (math.pi, 0.0, 0.3); bolt.location = (hw.x, hw.y, hw.z + 0.0009 - 0.0012)
    nut = lathe([(0.0050, -0.0045), (0.0115, -0.0045), (0.0122, -0.0035), (0.0122, 0.0035), (0.0115, 0.0045), (0.0050, 0.0045), (0.0050, -0.0045)], 6, [steel], "nut")
    nut.rotation_euler = (0.0, 0.0, 0.7); nut.location = (hw.x, hw.y, hw.z - 0.0009 - 0.0105)
    finish("scrap", fit=((-0.240, -0.310, -0.015), (0.221, 0.212, 0.105)))

# ====================================================================== STICK (item)
# A 0.9 m branch along X: thick end chopped off at an angle, thin end snapped, a side twig stub
# cut short, knots, smooth grey-brown bark with lenticels and lichen, a patch where the bark peeled.

def T_branch_bark(seed, W=512, H=256, base=(0.40, 0.32, 0.24), peel=0.2, lichen=0.25):
    """u along the branch, v around."""
    u, v = grid(H, W)
    fur = fn2(H, W, 2.5, 30, seed); big = fn2(H, W, 60, 160, seed + 1); n3 = fn2(H, W, 2, 2, seed + 2)
    fiss = np.abs(fn2(H, W, 5, 60, seed + 3))
    val = 0.86 + 0.05 * fur + 0.06 * big + 0.03 * n3 - 0.18 * np.clip(0.35 - fiss, 0, 1) * 2
    col = colr(val, base)
    # lenticels: short pale dashes across the branch (long along v)
    lc, lh = stamp(H, W, 140, 1.2, 1.8, seed + 4, aspect=0.35)
    col = lerp(col, colr(np.ones_like(val) * 0.95, (0.62, 0.56, 0.46)), lc * 0.7)
    h = 0.4 * fur - 0.8 * np.clip(0.35 - fiss, 0, 1) + 0.6 * lh
    if lichen > 0:
        lm = np.clip(fn2(H, W, 10, 10, seed + 5) * 0.9 + 0.5 * big - (2.0 - lichen * 1.5), 0, 1)
        lm = np.clip(lm * 1.5, 0, 1) * np.clip(0.6 + 0.5 * fn2(H, W, 2, 2, seed + 8), 0, 1)
        col = lerp(col, colr(0.95 + 0.05 * n3, (0.52, 0.53, 0.42)), lm * 0.55)
        h += 0.5 * lm
    pm = np.zeros((H, W), np.float32)
    if peel > 0:
        pm = np.clip((fn2(H, W, 40, 200, seed + 6) + 0.35 * fn2(H, W, 4, 12, seed + 9) - (1.6 - peel * 2)) * 3.0, 0, 1)
        fib = fn2(H, W, 1.0, 50, seed + 7)
        bare = colr(0.86 + 0.08 * fib, (0.58, 0.50, 0.38))
        col = lerp(col, bare, pm)
        h = h * (1 - pm) + (0.4 * fib - 0.6) * pm
    return np.clip(col, 0, 1), h, np.clip(0.88 - 0.25 * pm, 0, 1)

def T_xcut(seed, S=128, base=(0.74, 0.64, 0.47), bark=(0.36, 0.30, 0.24)):
    """Cross-cut end: growth rings, pith, dark bark rim (uv centre = pith, radius 0.45 = bark)."""
    u, v = grid(S, S)
    n = fn2(S, S, 8, 8, seed)
    r = np.sqrt((u - 0.5) ** 2 + (v - 0.5) ** 2) + 0.01 * n
    ring = np.sin(r * 2 * math.pi * 9) * 0.5 + 0.5
    val = 0.9 + 0.06 * ring + 0.03 * n - 0.25 * np.exp(-(r / 0.03) ** 2)
    col = colr(val, base)
    col = lerp(col, colr(np.ones_like(val) * 0.9, bark), sst(0.4, 0.44, r))
    return col, ring * 0.5 + 0.3 * n

def m_stick():
    begin(8500); rnd = random.Random(8500)
    rgb, h, rough = T_branch_bark(8500)
    bark = tmat("stick_bark", rgb, h, 0.88, 0.0, 1.6, rmap=rough)
    endm = tmat("stick_end", *T_xcut(8501), rough=0.85, nstr=1.0)
    off = Vector((1.3, 4.2, 2.2))
    N = 24
    pts = []
    for i in range(N + 1):
        t = i / N; x = -0.45 + 0.9 * t
        pts.append(Vector((x, 0.012 * math.sin(t * math.pi * 1.1 + 0.3) + 0.003 * noise.noise(Vector((t * 6, 0.5, 0)) + off),
                           0.003 * math.sin(t * math.pi * 2.3) + 0.001 * noise.noise(Vector((t * 6, 2.5, 0)) + off))))
    knots = [0.18, 0.56, 0.84]
    def rf(t, th):
        k = sum(0.12 * math.exp(-((t - kt) / 0.025) ** 2) for kt in knots)
        return 1.0 + 0.05 * noise.noise(Vector((t * 9.0, math.cos(th) * 0.9, math.sin(th) * 0.9)) + off) + k
    st = tube(pts, lambda t: 0.0235 - 0.0075 * t, [bark, endm], 10, "stick", rfn=rf, us=2.2, vrep=1.0, caps=(True, True), cap_mi=1, up=(0, 0, 1))
    # chopped thick end (oblique plane through the first ring), snapped thin end (jagged ring + spike)
    for vv in st.data.vertices:
        x, y, z = vv.co
        if x < -0.449:
            vv.co.x = -0.45 + 0.6 * (z - 0.0) + 0.012
        elif x > 0.449:
            vv.co.x = 0.45 - 0.006 + 0.005 * noise.noise(Vector((y * 300, z * 300, 1.0)))
    st.data.update()
    for vv in st.data.vertices:
        if vv.co.x > 0.455:
            vv.co.x = 0.448
    # side twig, cut short (bbox y up to 0.09)
    tw = [Vector((0.12, 0.004, 0.002)), Vector((0.145, 0.03, 0.004)), Vector((0.168, 0.058, 0.006)), Vector((0.188, 0.082, 0.007))]
    tube(tw, lambda t: 0.0105 - 0.003 * t, [bark, endm], 8, "twig", us=2.2, caps=(False, True), cap_mi=1, up=(0, 0, 1))
    finish("stick", fit=((-0.450, -0.023, -0.024), (0.450, 0.092, 0.024), (0, 1, 2)))

# ====================================================================== ROPE COIL (item "rope")
# Three-strand natural-fibre rope coiled in stacked turns; the working end leaves the top turn, runs
# over the rim and down to the ground, whipped with twine and frayed at the tip.

def m_rope_coil():
    begin(8600); rnd = random.Random(8600)
    rgb, h = T_rope((0.70, 0.58, 0.40), 8600, 256, 3, 3)
    n = fn2(256, 256, 60, 60, 8601)
    rgb = rgb * (0.92 + 0.08 * n[..., None])
    rope = tmat("rope", rgb, h, 0.95, 0.0, 2.0)
    wh = T_rope((0.40, 0.31, 0.20), 8602, 128, 12, 1)
    whip = tmat("rope_whip", wh[0], wh[1], 0.95, 0.0, 2.0)
    frayc, frayh = T_rope((0.76, 0.66, 0.48), 8603, 128, 6, 2)
    fray = tmat("rope_fray", frayc, frayh, 0.95, 0.0, 1.5)
    R0, rr, pitch, turns, spt = 0.152, 0.022, 0.0415, 4.55, 26
    off = Vector((0.4, 2.2, 1.3))
    pts = []
    th0 = -turns * 2 * math.pi
    nseg = int(turns * spt)
    for i in range(nseg + 1):
        th = th0 + (0 - th0) * i / nseg
        q = (th - th0) / (2 * math.pi)
        R = R0 + 0.006 * noise.noise(Vector((math.cos(th) * 1.5, math.sin(th) * 1.5, q * 0.7)) + off) - 0.004 * (q > 3.6)
        lean = 0.004 * q
        pts.append(Vector((math.cos(th) * R + lean, math.sin(th) * R, q * pitch + 0.0015 * noise.noise(Vector((q * 3, 0.0, 0.0)) + off))))
    ztop = pts[-1].z
    P = pts[-1]
    tail = [P + Vector((0.03, 0.012, 0.006)), P + Vector((0.065, 0.022, -0.012)), P + Vector((0.09, 0.028, -0.05)),
            Vector((0.262, 0.036, 0.07)), Vector((0.272, 0.04, 0.035)), Vector((0.282, 0.042, 0.012)), Vector((0.29, 0.043, 0.0))]
    allp = pts + tail
    us = 1.0 / 0.135
    tube(allp, rr, [rope], 8, "rope", us=us, vrep=1.0, caps=(True, False))
    # whipping (a tight band of twine) and frayed strands at the working end
    end = Vector((0.29, 0.043, 0.0)); dirv = Vector((0.4, 0.05, -0.92)).normalized()
    a = end - dirv * 0.03; b = end - dirv * 0.004
    tube([a, (a + b) / 2, b], rr * 1.08, [whip], 10, "whip", us=1.0 / 0.03, caps=(True, True))
    Bv = dirv.cross(Vector((0, 1, 0))).normalized(); Cv = dirv.cross(Bv).normalized()
    for k in range(3):
        ang = k / 3 * 2 * math.pi + 0.4
        o_ = (Bv * math.cos(ang) + Cv * math.sin(ang))
        s0 = end + o_ * 0.009
        sp = [s0 - dirv * 0.004, s0 + dirv * 0.008 + o_ * 0.004, s0 + dirv * 0.02 + o_ * 0.012 + Vector((0.01, 0, 0)) * (k == 0)]
        tube(sp, lambda t: 0.0085 * (1 - 0.5 * t), [fray], 5, "strand", us=1.0 / 0.04, caps=(False, True), cap_dome=0.6)
    finish("rope_coil", fit=((-0.185, -0.185, -0.022), (0.320, 0.185, 0.213)))

# ====================================================================== VINE (item)
# A length of woody liana stripped off the tree it twined around: an irregular corkscrew with a
# thinner companion stem wound around it, a few heart-shaped leaves on short stalks, curling
# tendrils and pale fresh-cut ends.

def T_liana(seed, W=512, H=128, base=(0.38, 0.33, 0.22)):
    u, v = grid(H, W)
    fib = fn2(H, W, 2, 50, seed); fiss = np.abs(fn2(H, W, 4, 45, seed + 1)); big = fn2(H, W, 30, 200, seed + 2)
    val = 0.86 + 0.06 * fib - 0.25 * np.clip(0.3 - fiss, 0, 1) * 2.5 + 0.05 * big
    col = colr(val, base)
    col = lerp(col, colr(val, (0.36, 0.42, 0.20)), np.clip(0.35 + 0.4 * big, 0, 1))     # green under the cork
    lc, lh = stamp(H, W, 60, 1.0, 1.6, seed + 3, aspect=0.4)
    col = lerp(col, colr(np.ones_like(val), (0.60, 0.55, 0.40)), lc * 0.6)
    return col, 0.5 * fib - 0.9 * np.clip(0.3 - fiss, 0, 1) + 0.4 * lh

def T_heartleaf(seed, S=256, base=(0.17, 0.36, 0.11)):
    """u along the leaf (0 = stalk, 1 = tip), v across (0.5 = midrib)."""
    u, v = grid(S, S)
    sd = v - 0.5
    mid = np.exp(-(sd / 0.012) ** 2)
    vein = np.zeros_like(u)
    for k in range(1, 5):
        u0 = 0.02 + k * 0.17
        cur = u0 + np.abs(sd) * 1.3 - (np.abs(sd) ** 2) * 1.2
        vein = np.maximum(vein, np.exp(-((u - cur) / 0.01) ** 2) * (np.abs(sd) < 0.45))
    n = fn2(S, S, 25, 25, seed); n2 = fn2(S, S, 3, 3, seed + 1)
    val = 0.86 + 0.07 * n + 0.03 * n2 + 0.3 * mid + 0.15 * vein
    col = colr(val, base)
    col = lerp(col, colr(val, (0.42, 0.44, 0.16)), np.clip(n - 1.0, 0, 1) * 0.6)
    return col, 0.8 * mid + 0.5 * vein + 0.15 * n2

def m_vine():
    begin(8700); rnd = random.Random(8700)
    liana = tmat("liana", *T_liana(8700), rough=0.8, nstr=1.6)
    l2 = tmat("liana_young", *T_liana(8701, base=(0.30, 0.36, 0.16)), rough=0.7, nstr=1.2)
    cut = tmat("liana_cut", *T_cut(8702, 64, (0.70, 0.72, 0.52)), rough=0.7, nstr=0.6)
    leaf = tmat("vine_leaf", *T_heartleaf(8703), rough=0.45, nstr=0.9, double=True)
    off = Vector((2.1, 0.3, 4.4))
    turns, z0, z1 = 3.15, 0.012, 0.448
    N = int(turns * 26)
    path = []
    for i in range(N + 1):
        t = i / N; th = t * turns * 2 * math.pi + 0.3
        R = 0.094 + 0.014 * noise.noise(Vector((t * 4.0, 0.0, 0.0)) + off)
        zz = z0 + (z1 - z0) * (t + 0.035 * math.sin(t * 17.0))
        path.append(Vector((math.cos(th) * R + 0.022, math.sin(th) * R + 0.01, zz)))
    def rf(t, th):
        return 1.0 + 0.08 * noise.noise(Vector((t * 30.0, math.cos(th), math.sin(th))) + off)
    tube(path, lambda t: 0.0108 - 0.0025 * t, [liana, cut], 7, "liana", rfn=rf, us=1.0 / 0.25, caps=(True, True), cap_mi=1)
    # companion stem twisting around the main one over part of its length
    T, Nn, Bn = frames(path)
    sp = []
    i0, i1 = int(N * 0.08), int(N * 0.7)
    Lc = 0.0
    for i in range(i0, i1 + 1):
        if i > i0:
            Lc += (path[i] - path[i - 1]).length
        ph = Lc / 0.25 * 2 * math.pi
        sp.append(path[i] + (Nn[i] * math.cos(ph) + Bn[i] * math.sin(ph)) * 0.0152)
    tube(sp, 0.0052, [l2, cut], 5, "stem2", us=1.0 / 0.25, caps=(True, True), cap_mi=1)
    # leaves on short stalks at a few nodes, and two tendrils
    for (t, side, L, yaw) in ((0.18, 1, 0.085, 0.3), (0.36, -1, 0.075, -0.4), (0.55, 1, 0.09, 0.6), (0.74, -1, 0.07, 0.1), (0.9, 1, 0.08, -0.5)):
        i = int(t * N); p = path[i]
        outw = Vector((p.x - 0.022, p.y - 0.01, 0)).normalized()
        d = (outw * 0.45 + Vector((0, 0, 0.5)) + T[i] * 0.55 * side).normalized()
        q0 = p + outw * 0.011
        q1 = q0 + d * 0.025; q2 = q1 + d * 0.012 + Vector((0, 0, -0.004))
        tube([q0, (q0 + q1) / 2, q1, q2], 0.0022, [l2], 4, "petiole", us=10.0, caps=(False, True))
        ld = (d * 0.6 + T[i] * 0.4 * side + Vector((0, 0, -0.9))).normalized()
        sv = ld.cross(Vector((0, 0, 1))).normalized()
        if sv.length < 0.1: sv = Vector((1, 0, 0))
        nv = sv.cross(ld).normalized()
        def P(tt, s, q2=q2, ld=ld, sv=sv, nv=nv, L=L):
            w = 0.62 * L * (math.sin(math.pi * min(1.0, tt * 1.05)) ** 0.8) * (1 + 0.35 * max(0.0, 0.25 - tt) / 0.25) * (1 - 0.3 * tt)
            curl = -0.25 * L * tt * tt
            return q2 + ld * (L * tt) + sv * (s * w * 0.5) + nv * (curl + abs(s) * w * 0.12)
        blade(P, 4, 2, leaf, "leaf")
    for (t, k) in ((0.28, 0), (0.64, 1)):
        i = int(t * N); p = path[i]
        outw = Vector((p.x - 0.022, p.y - 0.01, 0)).normalized()
        c0 = p + outw * 0.007            # rooted inside the stem, then coiling outward
        cp = []
        for j in range(14):
            a = j / 13 * 2.6 * math.pi
            rad = 0.018 * (1 - 0.6 * j / 13) * min(1.0, j / 3)
            cp.append(c0 + outw * (0.034 * j / 13) + Vector((0, 0, 0.012 * j / 13)) + (Vector((0, 0, 1)) * math.cos(a) + T[i] * math.sin(a)) * rad - Vector((0, 0, 1)) * rad)
        tube(cp, lambda t: 0.0016 * (1 - 0.5 * t), [l2], 4, "tendril", us=10.0, caps=(False, True))
    # --- M18: same size as before but centred on the origin (the coil's middle) like the other small hand items:
    # the first-person fist holds items by their origin, and with it under the coil the vine floated above the hand
    finish("vine", fit=((-0.1545, -0.142, -0.243), (0.1545, 0.142, 0.243)))

# ====================================================================== CLOTH FOLD (item "cloth")
# Three folded pieces of coarse plant-fibre cloth stacked slightly askew, pillowy fold edges,
# creases and wrinkles, tied round with a length of twine finished in a knot on top.

def T_layers(seed, base, W=256, H=64):
    """Hem edge of a folded stack: v = up the wall (0..1), three fabric layers with dark gaps, fraying."""
    u, v = grid(H, W)
    fr = fn2(H, W, 2, 3, seed)
    gaps = np.zeros_like(u)
    for g in (0.3, 0.5, 0.7):
        gaps = np.maximum(gaps, np.exp(-((v - g - 0.015 * fn2(H, W, 30, 40, seed + 1)) / 0.035) ** 2))
    val = 0.85 + 0.06 * fr - 0.55 * gaps
    col = colr(val, base)
    return col, 0.5 * fr - 1.5 * gaps

def T_weave(seed, base, S=512, stain=0.5):
    u, v = grid(S, S)
    tu = np.sin(u * S * math.pi * 0.5 + 0.6 * fn2(S, S, 8, 8, seed)) * 0.5 + 0.5
    tv = np.sin(v * S * math.pi * 0.5 + 0.6 * fn2(S, S, 8, 8, seed + 1)) * 0.5 + 0.5
    chk = ((np.floor(u * S / 4) + np.floor(v * S / 4)) % 2).astype(np.float32)
    weave = chk * tu + (1 - chk) * tv
    slub = fn2(S, S, 1.0, 30, seed + 2) * 0.5 + fn2(S, S, 30, 1.0, seed + 3) * 0.5
    n = fn2(S, S, 60, 60, seed + 4); n2 = fn2(S, S, 3, 3, seed + 5)
    val = 0.84 + 0.1 * weave + 0.05 * slub + 0.04 * n + 0.02 * n2
    col = colr(val, base)
    st = np.clip(fn2(S, S, 70, 70, seed + 6) - 1.3, 0, 1) * stain
    col = lerp(col, colr(val, (0.46, 0.38, 0.27)), st * 0.5)
    return np.clip(col, 0, 1), weave * 0.8 + 0.3 * slub + 0.2 * n2

def pillow(a, b, t, nx, ny, mats, name, px=3.2, py=6.0, seed=0, uvs=0.25, wrinkle=0.0025):
    """Folded-cloth slab: top and bottom surfaces meeting along a rounded perimeter."""
    off = Vector((seed * 1.3, seed * 0.7, 0.2))
    X = [-a * math.cos(math.pi * i / nx) for i in range(nx + 1)]
    Y = [-b * math.cos(math.pi * j / ny) for j in range(ny + 1)]
    def prof(x, y):
        fx = max(0.0, 1 - abs(x / a) ** px) ** (1 / px); fy = max(0.0, 1 - abs(y / b) ** py) ** (1 / py)
        return fx * fy
    verts, faces, fuv = [], [], []
    top = {}; bot = {}
    for j in range(ny + 1):
        for i in range(nx + 1):
            x, y = X[i], Y[j]
            f = prof(x, y)
            w = wrinkle * noise.noise(Vector((x * 9, y * 30, 0)) + off) * f + 0.0015 * noise.noise(Vector((x * 40, y * 40, 1)) + off) * f
            top[(i, j)] = len(verts); verts.append(Vector((x, y, t * f + w)))
    for j in range(1, ny):
        for i in range(1, nx):
            x, y = X[i], Y[j]
            bot[(i, j)] = len(verts); verts.append(Vector((x, y, -t * 0.85 * prof(x, y))))
    def B(i, j):
        return bot.get((i, j), top[(i, j)])
    for j in range(ny):
        for i in range(nx):
            q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            faces.append(tuple(top[k] for k in q)); fuv.append(tuple((X[k[0]] / uvs, Y[k[1]] / uvs) for k in q))
            fb = tuple(B(*k) for k in q[::-1])
            faces.append(fb); fuv.append(tuple((0.37 + X[k[0]] / uvs, 0.61 + Y[k[1]] / uvs) for k in q[::-1]))
    o = mk(verts, faces, mats, name, True, fuv=fuv)
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-7)
    bm.to_mesh(o.data); bm.free()
    recalc_normals(o)
    if len(mats) > 1:
        # open (hemmed) edges show the stacked layers: separate material, u along the edge, v up the wall
        me = o.data; uvl = me.uv_layers.active.data
        for p in me.polygons:
            c = p.center
            if abs(p.normal.z) < 0.75 and abs(c.y) > 0.85 * b and abs(c.x) < 0.9 * a:
                p.material_index = 1
                for li in p.loop_indices:
                    co = me.vertices[me.loops[li].vertex_index].co
                    uvl[li].uv = (co.x / uvs, 0.5 + co.z / (2.0 * t))
    return o

def m_cloth_fold():
    begin(8800); rnd = random.Random(8800)
    c1 = tmat("cloth_a", *T_weave(8800, (0.70, 0.62, 0.47)), rough=0.95, nstr=1.4)
    c2 = tmat("cloth_b", *T_weave(8801, (0.58, 0.54, 0.45), stain=0.4), rough=0.95, nstr=1.4)
    tw = T_rope((0.48, 0.38, 0.24), 8802, 128, 3, 2)
    twine = tmat("cloth_twine", tw[0], tw[1], 0.95, 0.0, 1.5)
    e1 = tmat("cloth_hem_a", *T_layers(8803, (0.70, 0.62, 0.47)), rough=0.95, nstr=1.2)
    e2 = tmat("cloth_hem_b", *T_layers(8804, (0.58, 0.54, 0.45)), rough=0.95, nstr=1.2)
    layers = [(0.252, 0.171, 0.021, 0.0, 0.0, c1, e1), (0.248, 0.168, 0.021, 0.0375, 0.08, c2, e2), (0.243, 0.165, 0.021, 0.075, 0.16, c1, e1)]
    tie_x = 0.055
    objs = []
    for k, (a, b, t, z, rot, m, me_) in enumerate(layers):
        o = pillow(a, b, t, 14, 10, [m, me_], "fold%d" % k, seed=k, wrinkle=0.004)
        # pressed in under the twine; upper pieces sag a little at their edges and corners
        for vv in o.data.vertices:
            x, y, zz = vv.co
            xr = x * math.cos(rot) - y * math.sin(rot)
            e = max(abs(x) / a, abs(y) / b)
            if k > 0:
                vv.co.z = zz - (0.004 + 0.003 * k) * max(0.0, (e - 0.75) / 0.25) ** 2 - 0.004 * max(0.0, (abs(x) / a) * (abs(y) / b) - 0.6) / 0.4
            if k == 2:
                vv.co.z -= 0.004 * math.exp(-((xr - tie_x) / 0.02) ** 2) * (zz > 0)
        o.rotation_euler = (0, 0, rot); o.location = (0.0, 0.0, z)
        objs.append(o)
    # sag: the upper pieces drape a little over the lower ones' edges
    bpy.context.view_layer.update()
    # twine around the stack, pulled tight: it follows the convex hull of the stack's real cross
    # section in the plane x = tie_x (so it neither floats off the skewed layers nor cuts into them)
    sec = []
    for o in objs:
        mw = o.matrix_world
        W = [mw @ v.co for v in o.data.vertices]
        for e in o.data.edges:
            p1, p2 = W[e.vertices[0]], W[e.vertices[1]]
            d1, d2 = p1.x - tie_x, p2.x - tie_x
            if d1 * d2 < 0:
                q = p1 + (p2 - p1) * (d1 / (d1 - d2))
                sec.append((q.y, q.z))
    sec = sorted(set(sec))
    def cross2(o_, a_, b_):
        return (a_[0] - o_[0]) * (b_[1] - o_[1]) - (a_[1] - o_[1]) * (b_[0] - o_[0])
    lower, upper = [], []
    for pt in sec:
        while len(lower) >= 2 and cross2(lower[-2], lower[-1], pt) <= 0: lower.pop()
        lower.append(pt)
    for pt in reversed(sec):
        while len(upper) >= 2 and cross2(upper[-2], upper[-1], pt) <= 0: upper.pop()
        upper.append(pt)
    hull = lower[:-1] + upper[:-1]          # counter-clockwise in (y, z)
    rt = 0.0024; off = rt + 0.0003
    ring = []
    for i in range(len(hull)):
        p0, p1_, p2_ = hull[i - 1], hull[i], hull[(i + 1) % len(hull)]
        n0 = (p1_[1] - p0[1], -(p1_[0] - p0[0])); l0 = math.hypot(*n0) or 1.0; n0 = (n0[0] / l0, n0[1] / l0)
        n1 = (p2_[1] - p1_[1], -(p2_[0] - p1_[0])); l1 = math.hypot(*n1) or 1.0; n1 = (n1[0] / l1, n1[1] / l1)
        a0, a1 = math.atan2(n0[1], n0[0]), math.atan2(n1[1], n1[0])
        while a1 < a0: a1 += 2 * math.pi
        steps = max(1, int((a1 - a0) / math.radians(25)))
        for k in range(steps + 1):
            aa = a0 + (a1 - a0) * k / steps
            ring.append((p1_[0] + math.cos(aa) * off, p1_[1] + math.sin(aa) * off))
    # resample evenly, start just right of the knot on top and go once around
    Ls = [0.0]
    for i in range(1, len(ring) + 1):
        Ls.append(Ls[-1] + math.dist(ring[i - 1], ring[i % len(ring)]))
    tot = Ls[-1]; nres = 54
    res = []
    for k in range(nres):
        t = k / nres * tot
        i = max(j for j in range(len(ring)) if Ls[j] <= t)
        f = (t - Ls[i]) / max(Ls[i + 1] - Ls[i], 1e-9)
        pa, pb = ring[i], ring[(i + 1) % len(ring)]
        res.append((pa[0] + (pb[0] - pa[0]) * f, pa[1] + (pb[1] - pa[1]) * f))
    top_i = min(range(nres), key=lambda k: abs(res[k][0]) - res[k][1] * 5)
    res = res[top_i:] + res[:top_i]
    ztop = res[0][1]
    seq = [Vector((tie_x + 0.0015 * math.sin(k * 0.7), y, z)) for k, (y, z) in enumerate(res[2:-1])]
    tube(seq, rt, [twine], 5, "twine", us=1.0 / 0.03, caps=(True, True))
    # knot on top + two loose ends lying on the cloth
    kz = ztop + 0.0015
    tube([Vector((tie_x - 0.008, -0.004, kz)), Vector((tie_x, 0.002, kz + 0.004)), Vector((tie_x + 0.008, -0.002, kz)),
          Vector((tie_x + 0.002, -0.008, kz - 0.001)), Vector((tie_x - 0.006, 0.0, kz + 0.001))], 0.0032, [twine], 6, "knot", us=1.0 / 0.03)
    tube([Vector((tie_x, 0.0, kz + 0.001)), Vector((tie_x + 0.03, 0.01, ztop - 0.001)), Vector((tie_x + 0.055, 0.03, ztop - 0.003))], 0.0022, [twine], 5, "end1", us=1.0 / 0.03)
    tube([Vector((tie_x, 0.0, kz + 0.001)), Vector((tie_x + 0.025, -0.015, ztop - 0.002)), Vector((tie_x + 0.04, -0.045, ztop - 0.004))], 0.0022, [twine], 5, "end2", us=1.0 / 0.03)
    finish("cloth_fold", fit=((-0.272, -0.210, -0.020), (0.272, 0.210, 0.110)))

# ====================================================================== NAILS (item)
# A loose handful of hand-forged square boat nails: tapered square shanks, hammered rose heads,
# chisel points; two of them bent. Rust in two tones. They rest on each other (lever over crossings).

def nail_geo(pts, s0, mats, name):
    """pts: 3D centre line from the head to the tip."""
    P = [Vector(p) for p in pts]
    out = []
    for i in range(len(P) - 1):
        for k in range(3):
            out.append(P[i].lerp(P[i + 1], k / 3))
    out.append(P[-1])
    rfun = lambda t: s0 * (1.0 - 0.4 * t) * (1.0 if t < 0.84 else max(0.14, 1 - (t - 0.84) / 0.16 * 0.86))
    tube(out, rfun, mats, 4, name, us=1.0 / 0.05, caps=(False, True), up=(0, 0, 1),
         rfn=lambda t, a: 1.0 if t < 0.88 else (1.0 if abs(math.sin(a)) > 0.7 else 0.5))
    # hammered rose head: low four-faceted pyramid
    d = (out[1] - out[0]).normalized()
    hd = lathe([(0.0, 0.0048), (s0 * 1.3, 0.0038), (s0 * 2.2, 0.0014), (s0 * 2.2, -0.0008), (s0 * 1.1, -0.0018), (0.0, -0.0018)],
               4, mats, name + "_hd", smooth=False, phase=math.pi / 4)
    q = Vector((0, 0, 1)).rotation_difference(-d)
    hd.matrix_world = Matrix.Translation(out[0]) @ q.to_matrix().to_4x4()

def m_nails():
    begin(8900); rnd = random.Random(8900)
    r1 = M_RUST(8900, (0.34, 0.18, 0.09)); r2 = M_RUST(8901, (0.22, 0.14, 0.10))
    ground = -0.0105
    specs = [  # head (x, y), angle (deg), length, half-width, bend (kind, frac, deg) or None, material
        ((-0.168, -0.092), 12, 0.18, 0.0050, None, 0),
        ((0.186, 0.058), 200, 0.17, 0.0048, None, 1),
        ((-0.07, 0.116), -76, 0.16, 0.0046, None, 0),
        ((0.10, -0.172), 116, 0.15, 0.0046, None, 1),
        ((0.05, -0.012), 58, 0.13, 0.0044, ("xy", 0.45, -48), 0),
        ((0.142, -0.03), 176, 0.12, 0.0042, None, 1),
        ((-0.03, -0.172), 96, 0.13, 0.0042, None, 0),
        ((-0.105, -0.135), 42, 0.11, 0.0040, None, 1),
        ((0.03, 0.07), -120, 0.1, 0.0040, None, 1),
        ((-0.06, -0.03), 160, 0.095, 0.0038, None, 0),
        ((-0.135, 0.022), -16, 0.145, 0.0045, ("z", 0.6, 38), 0),
    ]
    placed = []
    def seg_x(a0, a1, b0, b1):
        d1 = a1 - a0; d2 = b1 - b0
        den = d1.x * d2.y - d1.y * d2.x
        if abs(den) < 1e-9: return None
        w = b0 - a0
        t = (w.x * d2.y - w.y * d2.x) / den; u = (w.x * d1.y - w.y * d1.x) / den
        return (t, u) if (0 <= t <= 1 and 0 <= u <= 1) else None
    for (hx, hy), ang, L, s0, bend, mi in specs:
        a = math.radians(ang)
        d = Vector((math.cos(a), math.sin(a), 0))
        head = Vector((hx, hy, 0))
        rise = []
        if bend and bend[0] == "xy":
            fb, bd = bend[1], bend[2]
            k = head + d * L * fb
            d2 = Matrix.Rotation(math.radians(bd), 3, "Z") @ d
            path = [head, head + d * L * fb * 0.5, k, k + d2 * L * (1 - fb) * 0.5, k + d2 * L * (1 - fb)]
        elif bend and bend[0] == "z":
            fb, bd = bend[1], math.radians(bend[2])
            path = [head + d * L * fb * t for t in (0.0, 0.5, 1.0)]
            k = path[-1]
            rise = [k + (d * math.cos(bd) * t + Vector((0, 0, math.sin(bd) * t))) * L * (1 - fb) for t in (0.5, 1.0)]
        else:
            path = [head + d * L * t for t in (0.0, 0.33, 0.66, 1.0)]
        Ls = [0.0]
        for i in range(1, len(path)):
            Ls.append(Ls[-1] + (path[i] - path[i - 1]).length)
        tot = Ls[-1]
        hr = s0 * 2.2
        base = lambda t, hr=hr, s0=s0: ground + 0.0018 + (hr - 0.0018) * (1 - t) * 0.7 + s0 * 0.6 * t
        cons = []
        for (segs, zf, s1) in placed:
            for i in range(len(path) - 1):
                for (b0, b1, tb0, tb1) in segs:
                    r = seg_x(path[i], path[i + 1], b0, b1)
                    if r:
                        t = (Ls[i] + r[0] * (Ls[i + 1] - Ls[i])) / tot
                        tb = tb0 + r[1] * (tb1 - tb0)
                        cons.append((t, zf(tb) + s1 * 0.95 + s0 * 0.95))
        def z_of(t, cons=cons, base=base, rise=rise):
            z = base(t)
            for (tc, hc) in cons:
                if tc < 0.5 or rise:
                    z = max(z, base(1.0) + (hc - base(1.0)) * (1 - t) / max(1 - tc, 1e-3)) if not rise else max(z, hc + (base(0.0) - hc) * (1 - t / max(tc, 1e-3)) * 0.0 if t >= tc else base(0.0) + (hc - base(0.0)) * t / max(tc, 1e-3))
                else:
                    z = max(z, base(0.0) + (hc - base(0.0)) * t / max(tc, 1e-3))
            return z
        pts3 = [Vector((p.x, p.y, z_of(Ls[i] / tot))) for i, p in enumerate(path)]
        if rise:
            zk = pts3[-1].z
            pts3 += [Vector((q.x, q.y, zk + q.z)) for q in rise]
        nail_geo(pts3, s0, [r1 if mi == 0 else r2], "nail")
        segs = [(path[i], path[i + 1], Ls[i] / tot, Ls[i + 1] / tot) for i in range(len(path) - 1)]
        placed.append((segs, z_of, s0))
    finish("nails", fit=((-0.175, -0.181, -0.010), (0.194, 0.124, 0.034), (0, 1)))

# ====================================================================== HIDE (item)
# A skinned, roughly scraped pelt (boar/goat): body with four leg flaps, neck and tail stub,
# irregular knife-cut edge that has dried and curled a little. Coarse bristly fur on top (hair flows
# from the neck to the tail and down the flanks, darker along the spine), and one leg flap folded
# back over so the pale flesh side shows. Flat lying item, centred like the base model.

HIDE_EXT = 0.42

def lic(noise_img, fx, fy, steps=14):
    """Line-integral convolution of noise along the (fx, fy) pixel-step field (nearest sampling)."""
    H, W = noise_img.shape
    acc = noise_img.copy(); cnt = 1.0
    for sgn in (1, -1):
        py, px = np.mgrid[0:H, 0:W].astype(np.float32)
        for k in range(steps):
            iy = np.clip(py.astype(np.int32), 0, H - 1); ix = np.clip(px.astype(np.int32), 0, W - 1)
            px = px + sgn * fx[iy, ix]; py = py + sgn * fy[iy, ix]
            iy = np.clip(py.astype(np.int32), 0, H - 1); ix = np.clip(px.astype(np.int32), 0, W - 1)
            wgt = 1.0 - k / steps
            acc += noise_img[iy, ix] * wgt; cnt += wgt
    return acc / cnt

def T_fur(seed, S=512):
    """Planar top-view map: u = x, v = y over [-HIDE_EXT, HIDE_EXT]."""
    rng = np.random.default_rng(seed)
    u, v = grid(S, S)
    x = (u - 0.5) * 2 * HIDE_EXT; y = (v - 0.5) * 2 * HIDE_EXT
    # hair flow: neck (+x) -> tail (-x) along the back, turning down the flanks
    fx = -np.ones_like(x); fy = np.sign(y) * np.clip(np.abs(y) / 0.12, 0, 1) * 1.4
    wv = fn2(S, S, 40, 40, seed)
    fx = fx + 0.35 * wv; fy = fy + 0.35 * fn2(S, S, 40, 40, seed + 1)
    nrm = np.sqrt(fx * fx + fy * fy) + 1e-6
    fx, fy = fx / nrm * 1.2, fy / nrm * 1.2
    base = rng.random((S, S)).astype(np.float32)
    streak = lic(base, fx, fy, 16)
    streak = (streak - streak.mean()) / (streak.std() + 1e-6)
    fine = lic(rng.random((S, S)).astype(np.float32), fx * 0.7, fy * 0.7, 6)
    fine = (fine - fine.mean()) / (fine.std() + 1e-6)
    clump = fn2(S, S, 6, 6, seed + 2)
    hair = np.clip(0.5 + 0.3 * streak + 0.12 * fine + 0.16 * clump, 0, 1)
    spine = np.exp(-(y / 0.06) ** 2)
    flank = np.clip(np.abs(y) / 0.25, 0, 1)
    big = fn2(S, S, 60, 60, seed + 3)
    dark = np.array((0.16, 0.12, 0.09), np.float32); mid = np.array((0.36, 0.27, 0.19), np.float32); light = np.array((0.56, 0.46, 0.34), np.float32)
    t = np.clip(0.45 + 0.35 * flank - 0.45 * spine + 0.12 * big, 0, 1)
    col = lerp(dark[None, None] + 0 * u[..., None], mid[None, None] + 0 * u[..., None], np.clip(t * 1.6, 0, 1))
    col = lerp(col, light[None, None] + 0 * u[..., None], np.clip((t - 0.62) * 2.5, 0, 1))
    col = col * (0.62 + 0.6 * hair)[..., None]
    h = hair * 1.0 + 0.25 * fine + 0.3 * clump
    return np.clip(col, 0, 1), h, np.clip(0.9 - 0.15 * hair, 0, 1)

def T_flesh(seed, S=256):
    u, v = grid(S, S)
    n = fn2(S, S, 30, 30, seed); n2 = fn2(S, S, 4, 4, seed + 1); n3 = fn2(S, S, 10, 50, seed + 2)
    val = 0.88 + 0.06 * n + 0.03 * n2
    col = colr(val, (0.74, 0.61, 0.47))
    fat = np.clip(fn2(S, S, 12, 12, seed + 3) - 0.6, 0, 1)
    col = lerp(col, colr(val, (0.86, 0.80, 0.66)), fat * 0.6)
    dry = np.clip(fn2(S, S, 40, 40, seed + 4) - 0.4, 0, 1)
    col = lerp(col, colr(val, (0.48, 0.30, 0.20)), dry * 0.55)
    blood = np.clip(fn2(S, S, 5, 5, seed + 5) - 2.0, 0, 1)
    col = lerp(col, colr(val, (0.30, 0.10, 0.07)), np.clip(blood * 3, 0, 1) * 0.6)
    return np.clip(col, 0, 1), 0.5 * n2 + 0.4 * n3 + 0.4 * fat, np.clip(0.65 + 0.2 * dry, 0, 1)

def m_hide():
    begin(9000); rnd = random.Random(9000)
    fur = tmat("hide_fur", *T_fur(9000)[:2], rough=0.9, nstr=2.2, rmap=T_fur(9000)[2])
    fl = T_flesh(9001)
    flesh = tmat("hide_flesh", fl[0], fl[1], 0.7, 0.0, 1.2, rmap=fl[2])
    off = Vector((0.7, 1.9, 3.3))
    lobes = [(0.0, 0.07, 0.22), (0.88, 0.1, 0.2), (-0.88, 0.1, 0.2), (2.3, 0.11, 0.22), (-2.3, 0.11, 0.22), (math.pi, 0.06, 0.12)]
    def rb(th):
        a, b = 0.31, 0.25
        r = a * b / math.sqrt((b * math.cos(th)) ** 2 + (a * math.sin(th)) ** 2)
        for (c, e, w) in lobes:
            d = (th - c + math.pi) % (2 * math.pi) - math.pi
            r += e * math.exp(-(d / w) ** 2)
        r += 0.012 * noise.noise(Vector((math.cos(th) * 3, math.sin(th) * 3, 0)) + off)
        r += 0.004 * noise.noise(Vector((math.cos(th) * 14, math.sin(th) * 14, 0.5)) + off)
        return r
    NA, NJ = 64, 8
    verts = [Vector((0, 0, 0))]
    for j in range(1, NJ + 1):
        f = (j / NJ) ** 0.85
        for i in range(NA):
            th = 2 * math.pi * i / NA
            r = rb(th) * f
            verts.append(Vector((math.cos(th) * r, math.sin(th) * r, 0.0)))
    faces = []
    for i in range(NA):
        faces.append((0, 1 + i, 1 + (i + 1) % NA))
    for j in range(1, NJ):
        for i in range(NA):
            a0 = 1 + (j - 1) * NA; a1 = 1 + j * NA
            faces.append((a0 + i, a1 + i, a1 + (i + 1) % NA, a0 + (i + 1) % NA))
    # relief: wrinkles, slack folds, edges dried and curling up
    for k, p in enumerate(verts):
        rr = p.length / max(rb(math.atan2(p.y, p.x)), 1e-6)
        p.z = 0.006 * noise.noise(p * 9.0 + off) + 0.009 * noise.noise(p * 3.5 + off * 2) + 0.016 * rr ** 5
    # fold the front-right leg flap back over the hide (flesh side up), around a cylinder of radius rb_
    fdir = Vector((math.cos(-0.82), math.sin(-0.82), 0)); d0 = 0.255; rb_ = 0.009; ang = math.radians(168)
    side = Vector((-fdir.y, fdir.x, 0))
    for p in verts:
        dd = p.dot(fdir) - d0
        if dd <= 0:
            continue
        along = p.dot(side)
        z0 = p.z * 0.3
        th = min(dd / rb_, ang)
        rem = max(0.0, dd - rb_ * ang)
        q = fdir * (d0 + rb_ * math.sin(th)) + side * along
        z = rb_ * (1 - math.cos(th))
        q += fdir * (rem * math.cos(ang)) ; z += rem * math.sin(ang)
        p.x, p.y, p.z = q.x, q.y, z + z0 + 0.004
    fuv = [tuple((0.5 + verts[q].x / (2 * HIDE_EXT), 0.5 + verts[q].y / (2 * HIDE_EXT)) for q in f) for f in faces]
    o = mk(verts, faces, [fur, flesh], "hide", True, fuv=fuv)
    # the folded flap must show its flesh side: faces whose normal now points down belong to it
    # (solidify below gives the opposite shell, so swap materials on the flap)
    bpy.context.view_layer.update()
    for p in o.data.polygons:
        c = p.center
        if c.x * fdir.x + c.y * fdir.y - d0 > rb_ * 1.2:
            p.material_index = 1
    sd = o.modifiers.new("sd", "SOLIDIFY"); sd.thickness = 0.006; sd.offset = -1.0; sd.material_offset = 1; sd.material_offset_rim = 1
    sd.use_even_offset = False
    # the opposite shell of the flap shows fur: handled by material_offset clamping (index 1 + 1 -> last = flesh);
    finish("hide", fit=((-0.349, -0.278, -0.037), (0.418, 0.387, 0.020)))

# ====================================================================== TURTLE SHELL (item)
# Sea-turtle carapace lying dome-up, head end toward +Y: heart-shaped outline with a nuchal notch,
# serrated rear margin, low vertebral keel. Scutes (5 vertebral, 4+4 costal, 12+12 marginal + nuchal)
# with sunken seams, growth rings following each scute outline, amber/dark-brown tortoiseshell
# mottling, sun-bleached high spots and a few barnacles. Hollow underneath with a pale bony inside.

TS_A, TS_B = 0.255, 0.30          # half width (x), half length (y)
TS_ZR, TS_H = -0.058, 0.205       # rim height, dome height above the rim

def ts_outline(th):
    """Boundary point for polar angle th (0 = front/+Y, pi/2 = +X)."""
    s, c = math.sin(th), math.cos(th)
    x = TS_A * s * (1 - 0.34 * max(0.0, -c) ** 1.6) * (1 + 0.07 * c)
    y = TS_B * c * (1 + 0.04 * max(0.0, -c))
    k = 1.0
    if c > 0.93:                       # nuchal notch at the front centre
        k -= 0.035 * (c - 0.93) / 0.07
    if c < 0.2:                        # serrated marginals toward the rear
        ph = (th / (2 * math.pi) * 25 + 0.5) % 1.0
        k += 0.016 * min(1.0, (0.2 - c) / 0.6) * (1 - abs(ph - 0.5) * 2) ** 2
    return x * k, y * k

def ts_height(u):
    """Low dome with sloping flanks and a thin, slightly flared marginal lip."""
    core = max(0.0, 1 - u ** 2.4) ** 0.97         # arched, sloping flanks (not a steep helmet)
    lip = 0.06 * max(0.0, (u - 0.86) / 0.14)
    return TS_ZR + TS_H * max(core, 0.0) + TS_H * lip * (1 - u) * 6

def T_turtle(seed, S=1024):
    rng = np.random.default_rng(seed)
    u_, v_ = grid(S, S)
    x = (u_ - 0.5) * 0.62; y = (v_ - 0.5) * 0.62
    wx = x + 0.006 * fn2(S, S, 40, 40, seed); wy = y + 0.006 * fn2(S, S, 40, 40, seed + 1)
    th = np.arctan2(wx / TS_A, wy / TS_B)
    bx = np.zeros_like(th); by = np.zeros_like(th)
    # vectorised boundary radius (same shape as ts_outline without the notch/serration details)
    s_, c_ = np.sin(th), np.cos(th)
    bx = TS_A * s_ * (1 - 0.30 * np.clip(-c_, 0, None) ** 2) * (1 + 0.05 * c_)
    by = TS_B * c_ * (1 + 0.04 * np.clip(-c_, 0, None))
    r = np.sqrt(wx * wx + wy * wy) / (np.sqrt(bx * bx + by * by) + 1e-6)
    W_y = np.maximum(TS_A * np.sqrt(np.clip(1 - (wy / TS_B) ** 2, 0, 1)) * (1 - 0.3 * np.clip(-wy / TS_B, 0, 1) ** 2), 0.01)
    X = wx / W_y; Y = wy / TS_B
    sid = np.zeros_like(r, np.int32)
    marg = r > 0.83
    sec = np.floor(((th + np.pi * 2) % (np.pi * 2)) / (2 * np.pi) * 25 + 0.5).astype(np.int32) % 25
    sid = np.where(marg, 100 + sec, sid)
    # vertebral band (hexagon-ish), costals beside it
    vb = [-0.56, -0.24, 0.08, 0.4]
    vid = np.digitize(Y, vb)
    ph = np.zeros_like(Y)
    edges = [-0.83] + vb + [0.83]
    for k in range(5):
        lo_, hi_ = edges[k], edges[k + 1]
        m = (Y >= lo_) & (Y < hi_)
        ph = np.where(m, (Y - lo_) / (hi_ - lo_), ph)
    vhalf = 0.24 + 0.08 * np.sin(np.clip(ph, 0, 1) * np.pi)
    vert = (np.abs(X) < vhalf) & ~marg
    cb = [-0.4, -0.08, 0.24]
    cid = np.digitize(Y, cb)
    sid = np.where(vert, 10 + vid, sid)
    sid = np.where(~vert & ~marg, np.where(X > 0, 20 + cid, 30 + cid), sid)
    inside = r <= 1.02
    seam = np.zeros_like(r)
    for (dy, dx) in ((0, 1), (1, 0), (1, 1), (1, -1)):
        seam = np.maximum(seam, (sid != np.roll(np.roll(sid, dy, 0), dx, 1)).astype(np.float32))
    seam *= inside
    # distance from the seams (in px) by repeated dilation: growth rings follow the scute outline
    dist = np.full(r.shape, 60.0, np.float32); front = seam > 0
    dist[front] = 0.0
    cur = front.copy()
    for k in range(1, 60):
        nb = cur | np.roll(cur, 1, 0) | np.roll(cur, -1, 0) | np.roll(cur, 1, 1) | np.roll(cur, -1, 1)
        dist = np.where(nb & ~cur, float(k), dist)
        cur = nb
    seam = np.clip(seam + np.roll(seam, 1, 0) + np.roll(seam, 1, 1), 0, 1)
    seam_s = blur(seam, 2)
    rings = np.sin(dist * 0.9 + 0.8 * fn2(S, S, 6, 6, seed + 2)) * 0.5 + 0.5
    rings *= np.clip(1 - dist / 55.0, 0, 1)
    # per-scute tone + tortoiseshell flames radiating from each scute's growth centre (areola)
    tone = (np.sin(sid * 12.9898) * 43758.5453) % 1.0
    flat_id = sid.ravel(); cnt = np.bincount(flat_id, minlength=200).astype(np.float32) + 1e-6
    cx = np.bincount(flat_id, weights=x.ravel(), minlength=200) / cnt
    cy = np.bincount(flat_id, weights=y.ravel(), minlength=200) / cnt
    # areola sits toward the rear/midline of each scute
    ax = cx[sid] * 0.9; ay = cy[sid] - 0.02
    dxs = x - ax; dys = y - ay
    ang = np.arctan2(dxs, dys)
    rr_ = np.sqrt(dxs ** 2 + dys ** 2)
    lowf = fn2(S, S, 20, 20, seed + 5); nf = fn2(S, S, 60, 60, seed + 11)
    # many narrow, broken rays fanning out from the areola (hawksbill-like), not big blobs
    flame = np.sin(ang * (7 + 2 * (sid % 4)) + tone * 6.28 + 0.8 * lowf + 10.0 * rr_) * 0.5 + 0.5
    blot = fn2(S, S, 14, 14, seed + 3)
    darkm = sst(0.66, 0.9, flame + 0.07 * nf + 0.08 * blot) * sst(0.012, 0.06, rr_) * np.clip(0.45 + 0.35 * blot + 0.3 * tone, 0, 1)
    amber = colr(0.9 + 0.14 * tone + 0.03 * fn2(S, S, 3, 3, seed + 4), (0.62, 0.42, 0.18))
    amber = amber * (1.08 - 0.35 * np.clip(rr_ / 0.09, 0, 1))[..., None]
    olive = colr(np.ones_like(r), (0.46, 0.40, 0.21))
    dark = colr(0.9 + 0.1 * fn2(S, S, 3, 3, seed + 6), (0.20, 0.11, 0.06))
    col = lerp(amber, olive, np.clip(0.15 + 0.2 * fn2(S, S, 7, 7, seed + 7), 0, 1))
    col = lerp(col, dark, darkm * 0.7)
    col = col * (0.88 + 0.14 * rings)[..., None]
    # seams: dark groove with a slightly lighter, raised scute edge beside it
    edge_l = np.clip(blur(seam, 4) * 3 - seam_s * 2, 0, 1)
    col = lerp(col, colr(np.ones_like(r) * 0.9, (0.70, 0.56, 0.36)), edge_l * 0.35)
    col = lerp(col, colr(np.ones_like(r) * 0.85, (0.10, 0.07, 0.04)), np.clip(seam_s * 2.0, 0, 1) * 0.95)
    mot = blot
    # sun bleaching on the high middle, algae/grime toward the margin
    bleach = np.clip((1 - r) * 1.2 - 0.3 + 0.3 * fn2(S, S, 30, 30, seed + 8), 0, 1)
    col = lerp(col, colr(np.ones_like(r) * 0.95, (0.72, 0.66, 0.54)), bleach * 0.35)
    grime = np.clip((r - 0.8) * 4 + 0.4 * fn2(S, S, 15, 15, seed + 9), 0, 1)
    col = lerp(col, colr(np.ones_like(r) * 0.9, (0.26, 0.27, 0.17)), grime * 0.35)
    bc, bh = stamp(S, S, 9, 5.0, 9.0, seed + 10, mask=lambda rr, cc: float(0.55 < r[rr, cc] < 0.95), ring=True)
    col = lerp(col, colr(np.ones_like(r) * 0.92, (0.86, 0.84, 0.78)), bc * 0.9)
    h = -2.6 * seam_s + 0.3 * rings + 0.7 * np.clip(dist / 30.0, 0, 1) + 0.1 * mot + 1.6 * bh
    rough = np.clip(0.55 - 0.15 * (1 - darkm) + 0.3 * bleach + 0.3 * bc + 0.15 * grime, 0.3, 0.95)
    return np.clip(col, 0, 1), h, rough

def T_bone(seed, S=256):
    u, v = grid(S, S)
    x = (u - 0.5); y = (v - 0.5)
    n = fn2(S, S, 20, 20, seed); n2 = fn2(S, S, 3, 3, seed + 1)
    ang = np.arctan2(x, y)
    ribs = (np.sin(ang * 9) * 0.5 + 0.5) ** 3 * np.clip(np.abs(x) * 6, 0, 1)
    spine = np.exp(-(x / 0.03) ** 2)
    val = 0.88 + 0.05 * n + 0.03 * n2 + 0.08 * ribs + 0.1 * spine
    col = colr(val, (0.76, 0.70, 0.58))
    tissue = np.clip(fn2(S, S, 15, 15, seed + 2) - 0.7, 0, 1)
    col = lerp(col, colr(val, (0.40, 0.28, 0.18)), tissue * 0.6)
    return np.clip(col, 0, 1), 0.8 * ribs + spine + 0.3 * n2

def m_turtle_shell():
    begin(9100)
    rgb, h, rough = T_turtle(9100)
    shell = tmat("turtle_carapace", rgb, h, 0.5, 0.0, 1.4, rmap=rough)
    bone = tmat("turtle_bone", *T_bone(9101), rough=0.75, nstr=1.0)
    NA = 56
    us_ = [0.0, 0.08, 0.17, 0.27, 0.37, 0.47, 0.57, 0.66, 0.74, 0.81, 0.87, 0.915, 0.95, 0.975, 0.992, 1.0]
    verts, faces, fuv, fmi = [], [], [], []
    def V(p):
        verts.append(Vector(p)); return len(verts) - 1
    def uvp(p):
        return (0.5 + p[0] / 0.62, 0.5 + p[1] / 0.62)
    outer = []
    for j, u in enumerate(us_):
        if u == 0.0:
            outer.append([V((0.0, 0.02, ts_height(0.0)))]); continue
        row = []
        for i in range(NA):
            th = 2 * math.pi * i / NA
            bx, by = ts_outline(th)
            x, y = bx * u, by * u + 0.02 * (1 - u)
            z = ts_height(u) + 0.007 * math.exp(-(x / 0.04) ** 2) * (1 - u) * (y > -0.2)
            row.append(V((x, y, z)))
        outer.append(row)
    def ring_faces(A, B, mi, flip=False):
        for i in range(NA):
            i2 = (i + 1) % NA
            if len(A) == 1:
                f = (A[0], B[i], B[i2])
            else:
                f = (A[i], B[i], B[i2], A[i2])
            if flip: f = f[::-1]
            faces.append(f); fuv.append(tuple(uvp(verts[q]) for q in f)); fmi.append(mi)
    for j in range(len(outer) - 1):
        ring_faces(outer[j], outer[j + 1], 0)
    # thin rim lip and the hollow underside (inner surface offset inward/down)
    rim_in = []
    for i in range(NA):
        p = verts[outer[-1][i]]
        rim_in.append(V((p.x * 0.955, p.y * 0.955, p.z - 0.002)))
    ring_faces(outer[-1], rim_in, 0, flip=False)
    inner = [rim_in]
    for u in (0.9, 0.75, 0.55, 0.3):
        row = []
        for i in range(NA):
            th = 2 * math.pi * i / NA
            bx, by = ts_outline(th)
            x, y = bx * u * 0.955, by * u * 0.955
            row.append(V((x, y, ts_height(u) - 0.016 - 0.01 * (1 - u))))
        inner.append(row)
    inner.append([V((0.0, 0.0, ts_height(0.0) - 0.03))])
    for j in range(len(inner) - 1):
        A, B = inner[j], inner[j + 1]
        for i in range(NA):
            i2 = (i + 1) % NA
            f = (A[i], A[i2], B[0]) if len(B) == 1 else (A[i], A[i2], B[i2], B[i])
            faces.append(f); fuv.append(tuple(uvp(verts[q]) for q in f)); fmi.append(1)
    o = mk(verts, faces, [shell, bone], "carapace", True, fuv=fuv, fmi=fmi, recalc=True)
    finish("turtle_shell", fit=((-0.255, -0.300, -0.064), (0.255, 0.300, 0.164)))

# ====================================================================== baked small items: shared tools

def edges_np(o):
    me = o.data
    ed = np.zeros(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ed)
    return ed.reshape(-1, 2)

def lap_smooth(o, P, iters=2, lam=0.5, mask=None):
    ed = edges_np(o)
    i = np.concatenate([ed[:, 0], ed[:, 1]]); j = np.concatenate([ed[:, 1], ed[:, 0]])
    deg = np.bincount(i, minlength=len(P)).astype(np.float32)[:, None]
    for _ in range(iters):
        avg = np.stack([np.bincount(i, weights=P[j, k], minlength=len(P)) for k in range(3)], 1) / np.maximum(deg, 1)
        step = (avg - P) * lam
        if mask is not None: step *= mask[:, None]
        P = P + step
    return P.astype(np.float32)

def convexity(o, P, N):
    """(P - neighbour average) . N : > 0 on ridges and edges, < 0 in creases (scaled by edge length)."""
    ed = edges_np(o)
    i = np.concatenate([ed[:, 0], ed[:, 1]]); j = np.concatenate([ed[:, 1], ed[:, 0]])
    deg = np.bincount(i, minlength=len(P)).astype(np.float32)[:, None]
    avg = np.stack([np.bincount(i, weights=P[j, k], minlength=len(P)) for k in range(3)], 1) / np.maximum(deg, 1)
    elen = np.bincount(i, weights=np.linalg.norm(P[i] - P[j], axis=1), minlength=len(P)) / np.maximum(deg[:, 0], 1)
    return ((P - avg) * N).sum(1) / np.maximum(elen, 1e-6)

def radial_mesh(rfun, subdiv=6, center=(0, 0, 0), name="hi"):
    """Star-shaped dense mesh: r = rfun(U) along unit directions U (N, 3) from center."""
    o = ico_np(subdiv, name)
    U, _ = np_get(o)
    U = U / np.linalg.norm(U, axis=1, keepdims=True)
    r = rfun(U)
    np_set_co(o, U * r[:, None] + np.array(center, np.float32))
    return o

def sdf_mesh(sdf, center=(0, 0, 0), rmax=0.3, subdiv=6, name="hi"):
    c = np.array(center, np.float32)
    o = star_mesh(lambda Q: sdf(Q + c), subdiv, rmax, name)
    P, _ = np_get(o)
    np_set_co(o, P + c)
    return o

def refresh(o):
    o.data.update()
    return np_get(o)

def scoop(Q, n_scoops, rng, rmin, rmax, depth=(0.1, 0.25), elev=(-0.3, 1.0), offc=0.3, avoid=None):
    """Conchoidal fractures: points inside a scoop sphere are pushed onto its surface.
    avoid = (direction, cos) keeps that side unflaked (the original cortex)."""
    Q = Q.copy(); sid = np.full(len(Q), -1, np.int64); S = []
    for k in range(n_scoops):
        while True:
            a = rng.uniform(0, 2 * math.pi); el = rng.uniform(*elev)
            dv = np.array([math.cos(a) * math.cos(el), math.sin(a) * math.cos(el), math.sin(el)], np.float32)
            if avoid is None or float(dv @ np.array(avoid[0], np.float32)) < avoid[1]:
                break
        ext = (Q @ dv).max()
        R = rng.uniform(rmin, rmax)
        c = dv * (ext + R - rng.uniform(*depth) * R)
        side = np.cross(dv, np.array([0, 0, 1.0], np.float32)); side /= (np.linalg.norm(side) + 1e-6)
        c = c + side * rng.uniform(-offc, offc) * R
        d = Q - c[None]; Ln = np.linalg.norm(d, axis=1)
        inside = Ln < R
        Q[inside] = c[None] + d[inside] / Ln[inside, None] * R
        sid[inside] = k; S.append((c.astype(np.float32), R))
    return Q, sid, S

def bake_item(hi, lo, name, col, rough, metal=None, res=512, ext=0.004, ray=0.012, base_rough=0.8, base_metal=0.0):
    set_vcol(hi, col)
    mr_attr(hi, rough, metal)
    return bake_hi(hi, lo, name, res=res, rough=base_rough, metal=base_metal, extrusion=ext, ray=ray, mr_attr="MR")

# ====================================================================== STONE (item)
# Fist-sized beach cobble: water-worn, flattened, a couple of rounded-off old fracture faces,
# dark fine-grained greywacke with pale speckles, a white quartz vein wrapping around it and
# faint rusty staining. 0.25 x 0.2 x 0.14, centred.

def m_stone_item():
    begin(9200); rng = random.Random(9200)
    a, b, c, pe = 0.124, 0.1, 0.07, 2.5
    def rf(U):
        r = 1.0 / (np.abs(U[:, 0] / a) ** pe + np.abs(U[:, 1] / b) ** pe + np.abs(U[:, 2] / c) ** pe) ** (1 / pe)
        r *= 1 + 0.05 * vnoise(U, 1.4, 1) + 0.02 * vnoise(U, 3.5, 2)
        return r
    hi = radial_mesh(rf, 7, name="stone_hi")
    P, N = np_get(hi)
    # two old fracture faces, worn round
    for (nv, f) in (((0.8, -0.3, 0.5), 0.85), ((-0.5, 0.7, -0.2), 0.9)):
        n = np.array(nv, np.float32); n /= np.linalg.norm(n)
        d = (P @ n); cut = d.max() * f
        over = d - cut
        P = P - n[None] * (np.log1p(np.exp(over / 0.004)) * 0.004 * 0.9)[:, None]
    np_set_co(hi, P); P, N = refresh(hi)
    P = lap_smooth(hi, P, 12, 0.5); np_set_co(hi, P); P, N = refresh(hi)
    lo = decimate_copy(hi, 760, "stone_item")
    grain = vnoise(P, 160.0, 3); grain2 = vnoise(P, 45.0, 4); big = vnoise(P, 9.0, 5)
    pits = np.clip(vnoise(P, 70.0, 6) - 0.45, 0, 1)
    np_set_co(hi, P + N * (0.00025 * grain + 0.0006 * grain2 - 0.0012 * pits)[:, None]); P2, N = refresh(hi)
    vn = np.array((0.35, 0.2, 0.92), np.float32); vn /= np.linalg.norm(vn)
    vd = P @ vn + 0.004 * vnoise(P, 20.0, 7)
    vein = sst(0.0055, 0.0025, np.abs(vd - 0.01))
    vein2 = sst(0.0026, 0.0011, np.abs(vd + 0.03 + 0.006 * vnoise(P, 12.0, 8))) * sst(-0.4, 0.1, vnoise(P, 9.0, 10))
    base = np.array((0.30, 0.30, 0.29), np.float32)
    col = base[None] * (0.88 + 0.12 * big[:, None] + 0.06 * grain2[:, None])
    speck = np.clip(grain - 0.55, 0, 1) * 2.5
    col = col * (1 - speck[:, None]) + np.array((0.62, 0.60, 0.56))[None] * speck[:, None]
    rust = np.clip(vnoise(P, 6.0, 9) - 0.35, 0, 1) * 1.5
    col = col * (1 - 0.5 * rust[:, None]) + np.array((0.42, 0.28, 0.17))[None] * 0.5 * rust[:, None]
    q = np.clip(vein + vein2 * 0.8, 0, 1)
    col = col * (1 - q[:, None]) + np.array((0.82, 0.80, 0.76))[None] * (0.9 + 0.1 * grain[:, None]) * q[:, None]
    col = col * (1 - 0.5 * pits[:, None])
    rough = 0.72 - 0.15 * q + 0.1 * pits
    bake_item(hi, lo, "stone_item", col, rough, None, 512, 0.004, 0.012, 0.75)
    finish("stone_item", fit=((-0.124, -0.100, -0.070), (0.124, 0.100, 0.070)))

# ====================================================================== CLAY (item)
# A lump of freshly dug clay, squeezed together from a few handfuls: soft folds, finger and
# thumb dents, smeared shiny wet surface with drying cracks on the rims, grit specks; grey clay
# with orange mottles like the clay bank. Flat underside where it was set down.

def m_clay_item():
    begin(9300); rng = np.random.default_rng(9300)
    blobs = [((0.0, 0.0, 0.055), (0.105, 0.085, 0.062)), ((0.06, 0.02, 0.05), (0.07, 0.06, 0.05)),
             ((-0.065, -0.015, 0.048), (0.065, 0.06, 0.05)), ((0.01, -0.035, 0.075), (0.06, 0.05, 0.045))]
    def sdf(Q):
        d = None
        for (c, r) in blobs:
            q = (Q - np.array(c, np.float32)) / np.array(r, np.float32)
            dd = (np.linalg.norm(q, axis=1) - 1.0) * min(r)
            d = dd if d is None else -np.log(np.exp(-d / 0.012) + np.exp(-dd / 0.012)) * 0.012
        return np.maximum(d, -(Q[:, 2] + 0.01))
    hi = sdf_mesh(sdf, center=(0.0, 0.0, 0.05), rmax=0.2, name="clay_hi")
    P, N = np_get(hi)
    # where a hand squeezed it: three parallel finger grooves over the top, a thumb print on the
    # side, a couple of smaller prods
    grooves = [((-0.055, -0.07, 0.10), (0.03, 0.06, 0.125), 0.013, 0.006),
               ((-0.03, -0.085, 0.10), (0.055, 0.045, 0.122), 0.012, 0.0055),
               ((-0.005, -0.095, 0.09), (0.08, 0.025, 0.11), 0.011, 0.005),
               ((-0.105, 0.02, 0.06), (-0.098, 0.035, 0.075), 0.02, 0.007),
               ((0.09, -0.04, 0.085), (0.092, -0.035, 0.087), 0.016, 0.005)]
    for (a, b, r, dep) in grooves:
        a = np.array(a, np.float32); b = np.array(b, np.float32); ab = b - a
        t = np.clip(((P - a) @ ab) / float(ab @ ab), 0, 1)
        d = np.linalg.norm(P - (a[None] + t[:, None] * ab[None]), axis=1)
        f = np.clip(1 - (d / r) ** 2, 0, 1) ** 1.5
        P = P - N * (dep * f)[:, None]
        # the displaced clay piles up as a soft lip beside each groove
        lip = np.clip(1 - ((d - r * 1.15) / (r * 0.45)) ** 2, 0, 1) * (d > r)
        P = P + N * (dep * 0.25 * lip)[:, None]
    # kneading fold: a shallow crease across one end
    crease = np.exp(-(((P[:, 0] * 0.8 - P[:, 1] * 0.6) + 0.06 + 0.006 * vnoise(P, 20.0, 1)) / 0.005) ** 2) * (P[:, 2] > 0.04)
    P = P - N * (0.005 * crease)[:, None]
    P[:, 2] = np.maximum(P[:, 2], -0.01)
    np_set_co(hi, P); P, N = refresh(hi)
    P = lap_smooth(hi, P, 3, 0.5); np_set_co(hi, P); P, N = refresh(hi)
    lo = decimate_copy(hi, 820, "clay_item")
    smear = vnoise(P * np.array((1, 1, 3.0), np.float32), 30.0, 2)
    grit = np.clip(vnoise(P, 140.0, 3) - 0.6, 0, 1)
    # drying cracks: short polygonal cracks (3D Voronoi cell borders) on the drier upper flanks
    seeds = (rng.uniform(-1, 1, (260, 3)) * np.array((0.14, 0.11, 0.08)) + np.array((0, 0, 0.06))).astype(np.float32)
    d1 = np.full(len(P), 1e9, np.float32); d2 = np.full(len(P), 1e9, np.float32)
    for k0 in range(0, len(seeds), 64):
        D = np.linalg.norm(P[:, None, :] - seeds[None, k0:k0 + 64], axis=2)
        for k in range(D.shape[1]):
            dk = D[:, k]; n1 = dk < d1
            d2 = np.where(n1, d1, np.minimum(d2, dk)); d1 = np.where(n1, dk, d1)
    dry = sst(0.05, 0.4, vnoise(P, 5.0, 8) + 0.5 * np.clip(convexity(hi, P, N) * 2, 0, 1)) * np.clip((P[:, 2] + 0.0) / 0.04, 0, 1)
    crk = sst(0.0022, 0.0006, d2 - d1) * dry * sst(-0.2, 0.2, vnoise(P, 30.0, 4))
    np_set_co(hi, P + N * (0.0006 * smear + 0.0008 * grit - 0.0014 * crk)[:, None]); _, N2 = refresh(hi)
    # warm red-brown clay with grey-blue gley mottles and a paler, drier skin where it cracks
    big = vnoise(P, 12.0, 5); mott = np.clip(vnoise(P, 16.0, 6) * 1.1 + 0.3 * big - 0.3, 0, 1)
    col = np.array((0.55, 0.38, 0.27), np.float32)[None] * (0.92 + 0.08 * big[:, None] + 0.05 * smear[:, None])
    col = col * (1 - 0.55 * mott[:, None]) + np.array((0.47, 0.44, 0.40))[None] * 0.55 * mott[:, None]
    col = col * (1 - 0.35 * dry[:, None]) + np.array((0.66, 0.53, 0.42))[None] * 0.35 * dry[:, None]
    wet = np.clip(0.75 - 0.9 * dry + 0.3 * vnoise(P, 9.0, 7), 0, 1)
    col = col * (1 - 0.16 * wet[:, None])
    col = col * (1 - 0.55 * crk[:, None])
    col = col * (1 - grit[:, None] * 0.6) + np.array((0.70, 0.66, 0.58))[None] * grit[:, None] * 0.6
    dirt = np.clip(-(P[:, 2] - 0.005) / 0.015, 0, 1)
    col = col * (1 - 0.35 * dirt[:, None]) + np.array((0.30, 0.25, 0.19))[None] * 0.35 * dirt[:, None]
    rough = np.clip(0.42 + 0.45 * (1 - wet) + 0.2 * grit + 0.2 * crk, 0, 1)
    bake_item(hi, lo, "clay_item", col, rough, None, 512, 0.004, 0.012, 0.6)
    finish("clay_item", fit=((-0.124, -0.100, -0.010), (0.124, 0.100, 0.130)))

# ====================================================================== ORE (item "iron_ore")
# A broken chunk of banded iron ore: angular fracture faces, layers of steel-grey metallic
# hematite alternating with red-brown jasper, ochre limonite crust in the hollows and on the old
# weathered faces. 0.145 x 0.132 x 0.2, origin a third of the way up like the base model.

def m_ore():
    begin(9400); rng = random.Random(9406)
    ctr = np.array((0.0, -0.008, 0.03), np.float32)
    # blocky chunk: a superellipsoid broken by deep planar fractures
    def rf(U):
        pe = 3.0
        r = 1.0 / (np.abs(U[:, 0] / 0.074) ** pe + np.abs(U[:, 1] / 0.068) ** pe + np.abs(U[:, 2] / 0.104) ** pe) ** (1 / pe)
        return r * (1 + 0.1 * vnoise(U, 1.3, 11) + 0.04 * vnoise(U, 3.0, 12))
    hi = radial_mesh(rf, 7, name="ore_hi")
    P, _ = np_get(hi)
    planes = []
    for k in range(10):
        n = np.array([rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.9, 0.9)], np.float32); n /= np.linalg.norm(n)
        d = P @ n; cut = d.max() * rng.uniform(0.66, 0.86)
        P = P - n[None] * np.maximum(d - cut, 0)[:, None]
        planes.append((n, cut))
    np_set_co(hi, P + ctr); P, N = refresh(hi)
    P = lap_smooth(hi, P, 1, 0.25); np_set_co(hi, P); P, N = refresh(hi)
    Q = P - ctr
    fresh = np.zeros(len(P), np.float32)
    for (n, cut) in planes:
        fresh = np.maximum(fresh, sst(-0.004, -0.0005, Q @ n - cut))
    # hackly, uneven fracture surfaces (not saw cuts) and a lumpy old weathered rind
    hack = vnoise(Q, 45.0, 19) * 0.0016 + vnoise(Q, 110.0, 20) * 0.0005
    P = P + N * (hack * fresh + (1 - fresh) * (0.0012 * vnoise(Q, 30.0, 21)))[:, None]
    np_set_co(hi, P); P, N = refresh(hi)
    lo = decimate_copy(hi, 760, "ore")
    es = lo.modifiers.new("es", "EDGE_SPLIT"); es.split_angle = math.radians(42)
    bpy.context.view_layer.objects.active = lo; bpy.ops.object.modifier_apply(modifier=es.name)
    Q = P - ctr
    ax = np.array((0.25, 0.15, 0.95), np.float32); ax /= np.linalg.norm(ax)
    # fine, wavy, pinching laminae (~5 mm) in zones; some zones are massive hematite or jasper
    ph = (Q @ ax + 0.01 * vnoise(Q, 7.0, 13) + 0.002 * vnoise(Q, 30.0, 17)) * 1250
    lam = sst(-0.4, 0.4, np.sin(ph) + 0.6 * np.sin(ph * 0.37 + 1.3) + 0.8 * vnoise(Q, 9.0, 18))
    zone = vnoise(Q * np.array((1, 1, 2.5), np.float32), 11.0, 22)
    hemf = np.clip(lam * sst(-0.9, -0.2, zone) + sst(0.05, 0.45, zone), 0, 1)        # hematite fraction
    chert = sst(0.86, 0.97, np.sin(ph * 0.21 + 0.4)) * (1 - hemf) * 0.5
    grain = vnoise(Q, 140.0, 14); grain2 = vnoise(Q, 40.0, 15)
    conv = convexity(hi, P, N)
    hollow = np.clip(-conv * 3, 0, 1)
    rind = 1 - fresh
    ochre = np.clip(rind * sst(0.1, 0.6, vnoise(Q, 12.0, 16) + 0.3 * grain2) * 0.6 + hollow * 0.5, 0, 1)
    sparkle = np.clip(vnoise(Q, 220.0, 23) - 0.55, 0, 1) * 4 * fresh
    pits = np.clip(vnoise(Q, 90.0, 24) - 0.35, 0, 1) * 2.5 * rind
    disp = 0.00025 * grain + 0.0003 * hemf * fresh - 0.0006 * ochre - 0.0009 * pits
    np_set_co(hi, P + N * disp[:, None]); _, N2 = refresh(hi)
    hem = np.array((0.2, 0.2, 0.21), np.float32); jas = np.array((0.3, 0.13, 0.095), np.float32)
    col = hem[None] * hemf[:, None] + jas[None] * (1 - hemf[:, None])
    col = col * (1 - chert[:, None]) + np.array((0.42, 0.35, 0.32))[None] * chert[:, None]
    col = col * (0.88 + 0.12 * grain2[:, None] + 0.07 * grain[:, None])
    # old weathered surface: dark rusty brown, layering only faintly showing, ochre crust in hollows
    rc = np.array((0.24, 0.16, 0.12), np.float32)[None] * (0.8 + 0.25 * (grain[:, None] * 0.5 + 0.5) + 0.1 * grain2[:, None])
    rmix = rind * 0.8
    col = col * (1 - rmix[:, None]) + rc * rmix[:, None]
    oc = np.array((0.52, 0.33, 0.15), np.float32)[None] * (0.85 + 0.15 * grain[:, None])
    col = col * (1 - ochre[:, None] * 0.85) + oc * (ochre[:, None] * 0.85)
    col = col * (1 - 0.45 * np.clip(pits, 0, 1)[:, None])
    col = col + sparkle[:, None] * np.array((0.12, 0.12, 0.13))[None]
    edge = np.clip(conv * 2.0, 0, 1) * fresh
    col = col + edge[:, None] * 0.05
    metal = np.clip((0.55 * hemf + 0.4 * sparkle) * fresh * (1 - ochre), 0, 1)
    rough = np.clip(0.88 - 0.3 * hemf * fresh - 0.35 * sparkle, 0.3, 1) + 0.08 * ochre
    bake_item(hi, lo, "ore", col, np.clip(rough, 0, 1), metal, 512, 0.004, 0.012, 0.75, 0.0)
    finish("ore", fit=((-0.073, -0.074, -0.070), (0.072, 0.058, 0.130)))

# ====================================================================== OBSIDIAN (item)
# A knapping-sized lump of obsidian: black volcanic glass whose whole surface is covered in
# overlapping, shallow concave flake scars that meet in sharp ridges (the look of knapped glass), each
# scar with faint ripple arcs spreading from its point of percussion near the scar edge. One small
# dull grey weathered cortex patch on the -Y side; smoky brown where the ridges are thin.

def _obs_surface(sdf, U, rmax=0.3, iters=24):
    lo_ = np.zeros(len(U), np.float32); hi_ = np.full(len(U), rmax, np.float32)
    for _ in range(iters):
        mid = (lo_ + hi_) * 0.5
        inside = sdf(U * mid[:, None]) < 0
        lo_ = np.where(inside, mid, lo_); hi_ = np.where(inside, hi_, mid)
    return U * ((lo_ + hi_) * 0.5)[:, None]

def m_obsidian():
    begin(9500); rng = np.random.default_rng(9511)
    ctr = np.array((0.007, -0.01, 0.042), np.float32)
    A = np.array((0.124, 0.08, 0.07), np.float32)
    def base(Q):
        tx = np.clip(Q[:, 0] / A[0], 0, 1) ** 1.5
        q = np.stack([Q[:, 0] / A[0], Q[:, 1] / (A[1] * (1 - 0.5 * tx)), Q[:, 2] / (A[2] * (1 - 0.45 * tx))], 1)
        lump = 0.05 * np.sin(Q[:, 0] * 31 + 1.0) * np.sin(Q[:, 1] * 27 + 2.0) + 0.04 * np.sin(Q[:, 2] * 35 + Q[:, 0] * 12)
        return (np.linalg.norm(q, axis=1) - 1.0 - lump) * float(A.min())
    cortex_dir = np.array((0.0, -1.0, 0.3), np.float32); cortex_dir /= np.linalg.norm(cortex_dir)
    S = []      # (centre, R, dv, t1, stretch)
    def term(Q, c, R, dv, t1, st):
        d = Q - c[None]; t2 = np.cross(dv, t1)
        a = d @ t1 / st; b = d @ t2; e = d @ dv
        return R - np.sqrt(a * a + b * b + e * e)
    def sdf(Q):
        d = base(Q)
        for (c, R, dv, t1, st) in S:
            d = np.maximum(d, term(Q, c, R, dv, t1, st))
        return d
    o = ico_np(4, "obs_tmp"); U4, _ = np_get(o); bpy.data.objects.remove(o, do_unlink=True)
    U4 = (U4 / np.linalg.norm(U4, axis=1, keepdims=True)).astype(np.float32)
    def fib_dirs(n, zscale=1.0):
        out = []
        for i in range(n):
            z = (1 - 2 * (i + 0.5) / n) * zscale; r = math.sqrt(max(0.0, 1 - z * z)); a = i * 2.399963 + 0.7
            out.append(np.array((r * math.cos(a), r * math.sin(a), z), np.float32))
        return out
    # 1) big, gently concave conchoidal faces that give the lump its angular, broken-glass form
    # 2) medium elongated flake scars running in from the edges, 3) small retouch scars on the rims
    def strike(ps, dv, R, depth, st):
        # long axis of the flake: from the rim toward the middle of the lump
        inward = -ps + dv * float(ps @ dv); nl = float(np.linalg.norm(inward))
        t1 = inward / nl if nl > 1e-4 else np.cross(dv, np.array((0, 0, 1.0), np.float32))
        t1 = (t1 / (np.linalg.norm(t1) + 1e-6)).astype(np.float32)
        rs = math.sqrt(2 * R * depth)
        c = ps + dv * (R - depth) + t1 * (rs * rng.uniform(0.0, 0.35))
        S.append((c.astype(np.float32), R, dv, t1, st))
    # 1) big, gently concave conchoidal faces that give the lump its angular, broken-glass form
    for i in rng.permutation(13):
        dv = fib_dirs(13)[i] + rng.normal(size=3).astype(np.float32) * 0.15; dv /= np.linalg.norm(dv)
        if dv @ cortex_dir > 0.86:
            continue
        P = _obs_surface(sdf, U4); ps = P[int(np.argmax(P @ dv))]
        strike(ps, dv, rng.uniform(0.2, 0.34), rng.uniform(0.014, 0.022), rng.uniform(1.0, 1.3))
    # 2) medium elongated flake scars wherever the old nodule surface still shows (except the
    #    cortex patch kept on the -Y side)
    for it in range(40):
        P = _obs_surface(sdf, U4)
        left = np.where((base(P) > -1e-4) & ((U4 @ cortex_dir) < 0.72))[0]
        if len(left) < 0.015 * len(P):
            break
        ps = P[rng.choice(left)]
        dv = ps / (A * A); dv = (dv / np.linalg.norm(dv)).astype(np.float32)
        strike(ps + dv * 0.002, dv, rng.uniform(0.06, 0.12), rng.uniform(0.005, 0.009), rng.uniform(1.4, 2.0))
    # 3) small retouch scars nibbling the rims
    for i in rng.permutation(26):
        dv = fib_dirs(26, 0.45)[i] + rng.normal(size=3).astype(np.float32) * 0.15; dv /= np.linalg.norm(dv)
        if dv @ cortex_dir > 0.8:
            continue
        P = _obs_surface(sdf, U4); ps = P[int(np.argmax(P @ dv))]
        strike(ps, dv, rng.uniform(0.022, 0.04), rng.uniform(0.002, 0.0035), rng.uniform(1.3, 1.8))
    hi = ico_np(7, "obs_hi")
    U, _ = np_get(hi); U = (U / np.linalg.norm(U, axis=1, keepdims=True)).astype(np.float32)
    P = _obs_surface(sdf, U, iters=26)
    np_set_co(hi, P + ctr); P, N = refresh(hi)
    Qc = P - ctr
    best = base(Qc); sid = np.full(len(P), -1, np.int64)
    for k, (c, R, dv, t1, st) in enumerate(S):
        d = term(Qc, c, R, dv, t1, st); m = d > best; best = np.where(m, d, best); sid[m] = k
    lo = decimate_copy(hi, 700, "obsidian")
    es = lo.modifiers.new("es", "EDGE_SPLIT"); es.split_angle = math.radians(28)
    bpy.context.view_layer.objects.active = lo; bpy.ops.object.modifier_apply(modifier=es.name)
    # faint ripple arcs on each scar, centred just outside the rim where the flake was struck
    rip = np.zeros(len(P), np.float32); scar_r = np.zeros(len(P), np.float32)
    for k, (c, R, dv, t1, st) in enumerate(S):
        m = sid == k
        if m.sum() < 30: continue
        Qm = Qc[m]
        ip = Qm[int(np.argmax(Qm @ (-t1)))] - t1 * 0.004        # strike point: the rim end of the long axis
        dd = np.linalg.norm(Qm - ip[None], axis=1)
        L = max(float(dd.max()), 0.008)
        lam = L * rng.uniform(0.06, 0.1)
        rip[m] = np.sin(dd / lam * 2 * math.pi + rng.uniform(0, 6)) * (0.35 + 0.65 * np.exp(-dd / (L * 0.5)))
        scar_r[m] = rng.uniform(-1, 1)
    cortex = smooth_vals(hi, (sid == -1).astype(np.float32), 2)
    grit = vnoise(Qc, 160.0, 23); grit2 = vnoise(Qc, 50.0, 25)
    np_set_co(hi, P + N * ((1 - cortex) * 0.00008 * rip + cortex * (0.0005 * grit + 0.0008 * grit2))[:, None]); _, N2 = refresh(hi)
    conv = convexity(hi, P, N)
    ridge = np.clip(conv * 1.2 - 0.05, 0, 1) * (1 - cortex)
    flow = sst(0.25, 0.7, vnoise(Qc * np.array((1.0, 1.0, 7.0), np.float32), 22.0, 24))
    col = np.array((0.03, 0.03, 0.034), np.float32)[None] + np.array((0.03, 0.03, 0.032))[None] * flow[:, None]
    col = col * (1 - ridge[:, None]) + np.array((0.2, 0.15, 0.11))[None] * ridge[:, None]
    cx = np.array((0.25, 0.24, 0.22), np.float32)[None] * (0.8 + 0.25 * (grit[:, None] * 0.5 + 0.5) + 0.1 * grit2[:, None])
    col = col * (1 - cortex[:, None]) + cx * cortex[:, None]
    rough = 0.1 + 0.04 * scar_r + 0.03 * flow + 0.1 * ridge + cortex * 0.72
    bake_item(hi, lo, "obsidian", col, np.clip(rough, 0, 1), None, 512, 0.004, 0.012, 0.1)
    finish("obsidian", fit=((-0.107, -0.083, -0.019), (0.121, 0.062, 0.104)))

# ====================================================================== INGOT (item)
# Crude cast iron ingot (pig) from the island smelter: trapezoidal bar cast in a sand mould,
# rounded edges, sand-grain pitting on the sides, a dished top with shrinkage ripples and gas
# pits, a crude stamped mark, rust bloom on the lower edges, bright worn metal on the arrises.

def m_ingot():
    begin(9600); rng = random.Random(9600)
    hx, hy, hz = 0.1565, 0.0675, 0.04
    tx, ty = 0.8, 0.7
    k = 0.0045
    def sdf(Q):
        x, y, z = Q[:, 0], Q[:, 1], Q[:, 2]
        t = (z + hz) / (2 * hz)
        sx = hx * (1 - (1 - tx) * t); sy = hy * (1 - (1 - ty) * t)
        # slanted side planes as distances (normalised by slope)
        slx = (hx * (1 - tx)) / (2 * hz); sly = (hy * (1 - ty)) / (2 * hz)
        dx = (np.abs(x) - sx) / math.sqrt(1 + slx * slx)
        dy = (np.abs(y) - sy) / math.sqrt(1 + sly * sly)
        dz1 = -z - hz; dz2 = z - hz
        ds = np.stack([dx, dy, dz1, dz2], 1)
        return np.log(np.exp(ds / k).sum(1)) * k
    hi = sdf_mesh(sdf, center=(0, 0, 0), rmax=0.25, subdiv=7, name="ingot_hi")
    P, N = np_get(hi)
    P = lap_smooth(hi, P, 2, 0.3); np_set_co(hi, P); P, N = refresh(hi)
    lo = decimate_copy(hi, 640, "ingot")
    top = sst(0.6, 0.9, N[:, 2]); bottom = sst(-0.6, -0.9, N[:, 2])
    side = 1 - top - bottom
    # dished top: shrinkage sink with a ragged pipe crack down the middle, irregular cold-shut
    # wrinkles and gas pits; sand-cast grain and pits on the sides and bottom
    rr = np.sqrt((P[:, 0] / (hx * tx)) ** 2 + (P[:, 1] / (hy * ty)) ** 2)
    dish = -0.0028 * np.clip(1 - rr ** 2, 0, 1) * top
    # shrinkage trough: a broad, uneven sink wandering along the middle of the top, with a short
    # ragged crack in its floor that branches and breaks off (not a straight slot)
    Px = P * np.array((1, 0, 0), np.float32)
    yc = 0.006 * vnoise(Px, 14.0, 30) + 0.0025 * vnoise(Px, 45.0, 28)
    wt = 0.012 * (1 + 0.35 * vnoise(Px, 20.0, 27))
    tro = np.exp(-((P[:, 1] - yc) / wt) ** 2) * np.clip(1 - (P[:, 0] / 0.105) ** 2, 0, 1) * top
    yk = yc + 0.0022 * vnoise(Px, 90.0, 26) + 0.0007 * vnoise(P, 260.0, 25)
    wk = 0.0013 * (0.65 + 0.35 * vnoise(Px, 60.0, 31))
    seg = sst(-0.05, 0.3, vnoise(Px, 28.0, 29)) * np.clip(1 - (P[:, 0] / 0.065) ** 2, 0, 1)
    crk = np.exp(-((P[:, 1] - yk) / wk) ** 2) * seg
    yb = yk + (P[:, 0] - 0.02) * 0.45 + 0.001 * vnoise(P, 200.0, 24)            # one side branch
    crk = np.maximum(crk, np.exp(-(yb / 0.001) ** 2) * sst(0.02, 0.026, P[:, 0]) * sst(0.045, 0.036, P[:, 0]))
    crk = crk * top
    pipe = -0.0022 * tro - 0.0013 * crk + 0.0004 * vnoise(P * np.array((1.0, 2.5, 1.0), np.float32), 60.0, 23) * tro
    wrink = 0.00035 * vnoise(P * np.array((1.0, 3.0, 1.0), np.float32), 22.0, 31) * top
    gas = -0.0012 * np.clip(vnoise(P, 90.0, 32) - 0.55, 0, 1) * 4 * top
    sand = 0.0005 * vnoise(P, 160.0, 33) * (side + bottom) + 0.0003 * vnoise(P, 60.0, 34)
    pits = -0.0008 * np.clip(vnoise(P, 110.0, 35) - 0.5, 0, 1) * 3 * side
    mark = np.clip(crk, 0, 1)
    disp = dish + pipe + wrink + gas + sand + pits
    np_set_co(hi, P + N * disp[:, None]); P2, N2 = refresh(hi)
    conv = convexity(hi, P, N)
    edge = np.clip(conv * 1.5 - 0.15, 0, 1)
    g1 = vnoise(P, 50.0, 36); g2 = vnoise(P, 150.0, 37)
    col = np.array((0.31, 0.305, 0.30), np.float32)[None] * (0.9 + 0.1 * g1[:, None] + 0.06 * g2[:, None])
    temper = np.clip(0.5 + 0.6 * vnoise(P, 8.0, 38), 0, 1) * top
    col = col * (1 - 0.35 * temper[:, None]) + np.array((0.20, 0.22, 0.30))[None] * 0.35 * temper[:, None]
    rust = np.clip((bottom * 0.6 + side * sst(0.0, -0.035, P[:, 2]) * 0.8) * (0.6 + 0.7 * vnoise(P, 14.0, 39)) + 0.6 * np.clip(vnoise(P, 9.0, 40) - 0.5, 0, 1), 0, 1)
    rc = np.array((0.42, 0.22, 0.11), np.float32)[None] * (0.8 + 0.3 * (g2[:, None] * 0.5 + 0.5))
    col = col * (1 - rust[:, None]) + rc * rust[:, None]
    bright = edge * (1 - rust)
    col = col * (1 - bright[:, None]) + np.array((0.60, 0.60, 0.61))[None] * bright[:, None]
    col = col * (1 - 0.5 * mark[:, None])
    rough = 0.62 - 0.25 * bright + 0.3 * rust + 0.05 * g2
    metal = 0.8 * (1 - rust) + 0.1
    bake_item(hi, lo, "ingot", col, rough, np.clip(metal, 0, 1), 512, 0.004, 0.012, 0.6, 0.7)
    finish("ingot", fit=((-0.156, -0.067, -0.040), (0.156, 0.067, 0.040)))

# ====================================================================== COCONUT (item, also coconut_open)
# A husked coconut: ovoid brown shell with three faint longitudinal ridges meeting at the eye end
# (+Z, three dark germination pores between the ridges), covered in coarse coir fibres that
# run pole to pole, bald darker patches where they were scraped off, a few loose fibre strands.

def m_coconut():
    begin(9700); rng = random.Random(9700)
    R = (0.12, 0.12, 0.132)
    eyes = []
    for k in range(3):
        az = math.radians(60 + 120 * k); pol = math.radians(24 if k else 21)
        eyes.append(np.array((math.sin(pol) * math.cos(az), math.sin(pol) * math.sin(az), math.cos(pol)), np.float32))
    def rf(U):
        az = np.arctan2(U[:, 1], U[:, 0])
        r = 1.0 / np.sqrt((U[:, 0] / R[0]) ** 2 + (U[:, 1] / R[1]) ** 2 + (U[:, 2] / R[2]) ** 2)
        lat = np.clip(1 - np.abs(U[:, 2]) ** 4, 0, 1)
        ridge = sum(np.exp(-(((az - math.radians(120 * k) + np.pi) % (2 * np.pi) - np.pi) / 0.22) ** 2) for k in range(3))
        r *= 1 + 0.028 * ridge * (0.4 + 0.6 * lat)
        r *= 1 + 0.06 * np.clip(U[:, 2], 0, 1) ** 6          # slightly pointed eye end
        r *= 1 + 0.02 * vnoise(U, 2.0, 41)
        return r
    hi = radial_mesh(rf, 7, name="coco_hi")
    P, N = np_get(hi)
    U = P / np.linalg.norm(P, axis=1, keepdims=True)
    eyem = np.zeros(len(P), np.float32)
    for e in eyes:
        d = np.linalg.norm(U - e[None], axis=1)
        eyem = np.maximum(eyem, np.clip(1 - d / 0.075, 0, 1))
    P = P - N * (0.007 * eyem ** 1.5)[:, None]
    np_set_co(hi, P); P, N = refresh(hi)
    lo = decimate_copy(hi, 900, "coconut")
    az = np.arctan2(P[:, 1], P[:, 0])
    K = 17.0
    fq = np.stack([np.cos(az) * K, np.sin(az) * K, P[:, 2] * 5.0], 1).astype(np.float32)
    fib = vnoise(fq, 1.0, 42) * 0.6 + vnoise(fq * np.array((2.2, 2.2, 1.6), np.float32), 1.0, 43) * 0.4
    fib2 = vnoise(fq * np.array((4.5, 4.5, 2.0), np.float32), 1.0, 44)
    bald = sst(0.25, 0.55, vnoise(P, 14.0, 45) + 0.25 * vnoise(P, 40.0, 46)) * (1 - eyem)
    ridge_c = np.clip(convexity(hi, P, N) * 4, 0, 1)
    disp = (0.0016 * (fib * 0.5 + 0.5) + 0.0006 * fib2) * (1 - bald) * (1 - eyem) - 0.0006 * bald
    np_set_co(hi, P + N * disp[:, None]); _, N2 = refresh(hi)
    fcol = np.array((0.36, 0.245, 0.15), np.float32)[None] * (0.72 + 0.45 * (fib[:, None] * 0.5 + 0.5)) + 0.04 * fib2[:, None]
    light = np.clip(fib2 - 0.4, 0, 1)
    fcol = fcol * (1 - light[:, None]) + np.array((0.56, 0.43, 0.29))[None] * light[:, None]
    scol = np.array((0.23, 0.15, 0.095), np.float32)[None] * (0.9 + 0.12 * (vnoise(fq * 0.5, 1.0, 47)[:, None]))
    col = fcol * (1 - bald[:, None]) + scol * bald[:, None]
    col = col * (1 - 0.25 * ridge_c[:, None] * bald[:, None])
    ecol = np.array((0.07, 0.045, 0.03), np.float32)[None]
    em = sst(0.25, 0.55, eyem)
    col = col * (1 - em[:, None]) + ecol * em[:, None]
    rough = 0.92 - 0.3 * bald - 0.2 * em
    bake_item(hi, lo, "coconut", col, rough, None, 512, 0.004, 0.012, 0.85)
    # loose fibre strands lifting off the surface
    coir = tmat("coir", *T_rope((0.47, 0.34, 0.21), 9701, 64, 1, 6), rough=0.95, nstr=1.0, double=True)
    # (each strand is rooted on the baked low-poly surface: both ends sit on it, the middle lifts)
    shell = lo
    for k in range(16):
        az0 = rng.uniform(0, 2 * math.pi); z0 = rng.uniform(-0.09, 0.08)
        L = rng.uniform(0.04, 0.08); lift = rng.uniform(0.003, 0.010); w = rng.uniform(0.0015, 0.003)
        def pt(t, s, az0=az0, z0=z0, L=L, lift=lift, w=w, k=k):
            z = z0 + L * (t - 0.5) * 1.0
            zz = max(-0.95, min(0.95, z / R[2]))
            rr = math.sqrt(max(0.0, 1 - zz * zz)) * R[0]
            a = az0 + 0.15 * t * (1 if k % 2 else -1)
            tang = Vector((-math.sin(a), math.cos(a), 0))
            ok, loc, nrm, _ = shell.closest_point_on_mesh(Vector((math.cos(a) * rr, math.sin(a) * rr, z)))
            return loc + nrm * (lift * math.sin(t * math.pi) ** 2 + 0.0004) + tang * (s * w)
        blade(pt, 4, 1, coir, "strand")
    finish("coconut", fit=((-0.120, -0.120, -0.132), (0.120, 0.120, 0.132)))

BUILDERS = [m_plank, m_leaves, m_bottle, m_scrap, m_stick, m_rope_coil, m_vine, m_cloth_fold, m_nails, m_hide, m_turtle_shell,
            m_stone_item, m_clay_item, m_ore, m_obsidian, m_ingot, m_coconut]
if os.environ.get("DM_ONLY"):
    BUILDERS = [b for b in BUILDERS if b.__name__[2:] in os.environ["DM_ONLY"].split(",")]
