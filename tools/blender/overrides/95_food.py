import sys, runpy, math, random
L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
globals().update({k: v for k, v in L.items() if not k.startswith("__")})
"""Food group, detailed pass: meat_raw, meat_cooked, fish_cooked, shark_raw, shark_cooked, jerky,
soup_bowl, berries, herbs, seeds.
All of these are inventory / hand-held items: the game shows them on the first-person fist at 0.5 scale
(non-tool items: rotation (0.3, 0.4, 0)), in the third-person hand and as inventory icons. So every
builder keeps the base model's export name, origin (world 0,0,0), up axis (+Z), forward (+Y) and
bounding box (within a few percent).
Organic pieces (meat, shark steaks) are sculpted as dense meshes coloured per vertex from 3D procedural
fields (muscle, fat, bone, crust, grill marks) and baked onto decimated low-poly cages (colour, normal,
roughness). Fish, jerky, bowl, berries, herbs and the seed pouch are modelled directly with painted
UV layouts. Helpers are copied from overrides/20_sea_creatures.py, 40_stations.py and
80_debris_materials.py (not imported: importing an override module would re-run its builders)."""
import os
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, noise
import numpy as np
from scipy.spatial import cKDTree

# ====================================================================== numpy texture painting

_TEXC = {}

def _tc(key, fn):
    if key not in _TEXC:
        _TEXC[key] = fn()
    return _TEXC[key]

def grid(H, W):
    """u (columns) and v (rows) in [0, 1); row 0 is v = 0 (bottom of the Blender image)."""
    v, u = np.mgrid[0:H, 0:W].astype(np.float32)
    return (u + 0.5) / W, (v + 0.5) / H

def fn2(H, W, sy, sx, seed):
    """Tileable gaussian-filtered noise (unit variance); sy/sx = feature size in px along v/u."""
    rng = np.random.default_rng(seed)
    w = rng.standard_normal((H, W))
    fy = np.fft.fftfreq(H)[:, None]; fx = np.fft.fftfreq(W)[None, :]
    filt = np.exp(-((fx * sx) ** 2 + (fy * sy) ** 2) * (math.pi ** 2) * 0.5)
    n = np.real(np.fft.ifft2(np.fft.fft2(w) * filt))
    return ((n - n.mean()) / (n.std() + 1e-9)).astype(np.float32)

def sst(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)

def lerp(a, b, t):
    if isinstance(t, np.ndarray) and t.ndim == 2 and np.ndim(a) == 3:
        t = t[..., None]
    if isinstance(t, np.ndarray) and t.ndim == 1 and np.ndim(a) == 2:
        t = t[:, None]
    return a + (np.asarray(b, np.float32) - a) * t

def colr(val, base):
    return np.stack([val * base[0], val * base[1], val * base[2]], -1).astype(np.float32)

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

def tmat(name, rgb, h=None, rough=0.8, metal=0.0, nstr=1.0, rmap=None, double=False, hnorm=True):
    """Material from painted maps: colour, normal (from height h), optional roughness map."""
    name = "fd_" + name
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
    if rmap is not None:
        H, W = rgb.shape[:2]
        tm = nt.nodes.new("ShaderNodeTexImage")
        tm.image = _img2(name + "_mr", np.dstack([np.zeros((H, W), np.float32), rmap, np.full((H, W), metal, np.float32)]), True)
        sp = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tm.outputs["Color"], sp.inputs["Color"])
        nt.links.new(sp.outputs["Green"], bs.inputs["Roughness"]); nt.links.new(sp.outputs["Blue"], bs.inputs["Metallic"])
    m.use_backface_culling = not double
    return m

def T_rope(base, seed, S=256, twists=3, strands=3):
    """Laid twine: u along, v around."""
    u, v = grid(S, S)
    ph = (u * twists + v * strands) * 2 * math.pi
    s = np.sin(ph) * 0.5 + 0.5
    groove = (1 - s) ** 4
    fib = fn2(S, S, 1.5, 6, seed)
    big = fn2(S, S, 120, 120, seed + 1)
    val = 0.9 - 0.45 * groove + 0.06 * fib + 0.05 * big
    return colr(val, base), s * 1.2 + 0.25 * fib

# ====================================================================== 3D procedural fields (numpy)

def vn3(P, freq, seed=0):
    """Vectorised 3D value noise in [-1, 1]."""
    X = np.asarray(P, np.float64) * freq + np.array((seed * 7.13 + 0.37, seed * 3.71 + 1.91, seed * 5.19 + 2.53))
    i = np.floor(X); f = X - i; f = f * f * (3 - 2 * f)
    def h(dx, dy, dz):
        v = np.sin((i[:, 0] + dx) * 127.1 + (i[:, 1] + dy) * 311.7 + (i[:, 2] + dz) * 74.7 + seed * 1.37) * 43758.5453
        return v - np.floor(v)
    x0 = h(0, 0, 0) * (1 - f[:, 0]) + h(1, 0, 0) * f[:, 0]
    x1 = h(0, 1, 0) * (1 - f[:, 0]) + h(1, 1, 0) * f[:, 0]
    x2 = h(0, 0, 1) * (1 - f[:, 0]) + h(1, 0, 1) * f[:, 0]
    x3 = h(0, 1, 1) * (1 - f[:, 0]) + h(1, 1, 1) * f[:, 0]
    y0 = x0 * (1 - f[:, 1]) + x1 * f[:, 1]
    y1 = x2 * (1 - f[:, 1]) + x3 * f[:, 1]
    return ((y0 * (1 - f[:, 2]) + y1 * f[:, 2]) * 2 - 1).astype(np.float32)

def fbm3(P, freq, seed=0, octaves=4, gain=0.5):
    acc = np.zeros(len(P), np.float32); amp = 1.0; tot = 0.0
    for k in range(octaves):
        acc += amp * vn3(P, freq * 2.03 ** k, seed + 31 * k)
        tot += amp; amp *= gain
    return acc / tot

def ridge3(P, freq, seed=0, octaves=3):
    """Network of thin lines: ~1 on the zero set of an fbm field."""
    return 1 - np.abs(fbm3(P, freq, seed, octaves))

def worley(P, pts):
    d, i = cKDTree(pts).query(P, k=2)
    return d[:, 0].astype(np.float32), d[:, 1].astype(np.float32), i[:, 0]

def C(*c):
    return np.array(c, np.float32)

def mixc(col, c2, t):
    t = np.clip(t, 0, 1)[:, None]
    return col * (1 - t) + np.asarray(c2, np.float32)[None] * t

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
    if up is not None:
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

def ico_np(subdiv, name="ico"):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    return o

def np_set_co(o, P):
    o.data.vertices.foreach_set("co", np.asarray(P, np.float32).ravel()); o.data.update()

def np_get(o):
    me = o.data
    me.update()
    co = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co)
    nr = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("normal", nr)
    return co.reshape(-1, 3), nr.reshape(-1, 3)

def refresh(o):
    o.data.update()
    return np_get(o)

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

def mr_attr(o, rough):
    a = np.zeros((len(o.data.vertices), 3), np.float32); a[:, 1] = np.clip(rough, 0.02, 1)
    set_attr(o, a, "MR")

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

def bake_hi(hi, lo, name, res=512, rough=0.8, extrusion=0.004, ray=0.012, angle=66):
    """Bake hi (vertex colour 'Col', 'MR' attr = (0, rough, 0)) onto lo's fresh UVs: colour, tangent normal,
    roughness. lo gets the final material, hi is deleted."""
    name = "fd_" + name
    uv_unwrap(lo, angle)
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
    kw = dict(use_selected_to_active=True, cage_extrusion=extrusion, max_ray_distance=ray, margin=6)
    ci = bpy.data.images.new(name + "_tex", res, res); tgt.image = ci
    bpy.ops.object.bake(type="EMIT", **kw); ci.pack()
    hn.links.new(hb.outputs[0], hout.inputs["Surface"])
    ni = bpy.data.images.new(name + "_nrm", res, res); ni.colorspace_settings.name = "Non-Color"; tgt.image = ni
    bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT", **kw); ni.pack()
    vc.layer_name = "MR"
    hn.links.new(em.outputs[0], hout.inputs["Surface"])
    mi = bpy.data.images.new(name + "_mr", res, res); mi.colorspace_settings.name = "Non-Color"; tgt.image = mi
    bpy.ops.object.bake(type="EMIT", **kw); mi.pack()
    m = bpy.data.materials.new(name); m.use_nodes = True; fn = m.node_tree; m.use_backface_culling = True
    fb = fn.nodes["Principled BSDF"]
    fb.inputs["Roughness"].default_value = rough; fb.inputs["Metallic"].default_value = 0.0
    t = fn.nodes.new("ShaderNodeTexImage"); t.image = ci; fn.links.new(t.outputs["Color"], fb.inputs["Base Color"])
    t = fn.nodes.new("ShaderNodeTexImage"); t.image = ni
    nm = fn.nodes.new("ShaderNodeNormalMap"); fn.links.new(t.outputs["Color"], nm.inputs["Color"]); fn.links.new(nm.outputs["Normal"], fb.inputs["Normal"])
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

def sdf_mesh(sdf, center=(0, 0, 0), rmax=0.3, subdiv=6, name="hi"):
    c = np.array(center, np.float32)
    o = star_mesh(lambda Q: sdf(Q + c), subdiv, rmax, name)
    P, _ = np_get(o)
    np_set_co(o, P + c)
    return o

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

def smooth_vals(o, vals, iters=2):
    ed = edges_np(o)
    i = np.concatenate([ed[:, 0], ed[:, 1]]); j = np.concatenate([ed[:, 1], ed[:, 0]])
    deg = np.bincount(i, minlength=len(vals)).astype(np.float32)
    for _ in range(iters):
        vals = 0.5 * vals + 0.5 * np.bincount(i, weights=vals[j], minlength=len(vals)) / np.maximum(deg, 1)
    return vals.astype(np.float32)

def remesh(objs, voxel, name="hi"):
    """Union of closed meshes -> one uniform voxel-remeshed surface."""
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.active_object; o.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    md = o.modifiers.new("rm", "REMESH"); md.mode = "VOXEL"; md.voxel_size = voxel; md.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier=md.name)
    return o

def seg_dist(P, a, b):
    """distance of points P (N,3) to segment a-b, and the segment parameter t."""
    a = np.asarray(a, np.float32); b = np.asarray(b, np.float32); ab = b - a
    t = np.clip(((P - a) @ ab) / float(ab @ ab), 0, 1)
    return np.linalg.norm(P - (a[None] + t[:, None] * ab[None]), axis=1), t

def poly_dist(P, pts):
    best = np.full(len(P), 1e9, np.float32); bt = np.zeros(len(P), np.float32)
    n = len(pts) - 1
    for k in range(n):
        d, t = seg_dist(P, pts[k], pts[k + 1])
        c = d < best
        best = np.where(c, d, best); bt = np.where(c, (k + t) / n, bt)
    return best, bt

def catmull_np(pts, per=16):
    """closed Catmull-Rom spline through 2D points -> dense (N, 2) array"""
    P = np.asarray(pts, np.float64); n = len(P); out = []
    for i in range(n):
        p0, p1, p2, p3 = P[(i - 1) % n], P[i], P[(i + 1) % n], P[(i + 2) % n]
        for s in range(per):
            t = s / per; t2 = t * t; t3 = t2 * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    return np.array(out)

def polar_table(pts, center, per=24):
    """R(theta) of a star-shaped closed outline around center (vectorised, periodic interpolation)"""
    D = catmull_np(pts, per) - np.asarray(center)[None]
    th = np.arctan2(D[:, 1], D[:, 0]); r = np.hypot(D[:, 0], D[:, 1])
    o = np.argsort(th); th = th[o]; r = r[o]
    def R(theta):
        return np.interp(theta, th, r, period=2 * math.pi).astype(np.float32)
    return R

# ====================================================================== MEAT (meat_raw / meat_cooked)
# A thick bone-in rib chop off a wild boar, the long rib frenched so it sticks out toward -X like the
# base model's bone handle. The rib runs inside the chop along its straight -Y edge (its outer face shows
# as a membrane-covered band in the side wall). On the cut faces: the big eye muscle, the cap muscle
# wrapped round it behind a fat seam, a fat cap along the curved outer edge, marbling, and darker
# intercostal meat along the rib side.
# Raw: wet, glossy deep red with creamy fat. Cooked: seared crust with grill marks, rendered golden fat,
# toasted bone with a charred tip, and one end sliced off to show the pink, juicy inside.
# 0.58 x 0.32 x 0.126, centred on z like the base model.

MEAT_BOX = ((-0.345, -0.162, -0.063), (0.234, 0.162, 0.063))
MC = np.array((0.03, 0.0), np.float32)
MEAT_OUT = [(-0.165, -0.118), (-0.10, -0.141), (0.0, -0.148), (0.10, -0.145), (0.172, -0.123), (0.218, -0.066),
            (0.232, 0.004), (0.217, 0.072), (0.166, 0.128), (0.075, 0.157), (-0.025, 0.155), (-0.105, 0.127),
            (-0.153, 0.075), (-0.174, 0.006), (-0.173, -0.062)]
MEAT_BONE = [(0.168, -0.103, 0.0), (0.10, -0.122, 0.0), (0.0, -0.126, 0.0), (-0.10, -0.119, 0.0), (-0.165, -0.112, 0.0),
             (-0.225, -0.106, 0.002), (-0.285, -0.101, 0.004), (-0.343, -0.096, 0.006)]
M_CUT_N = np.array((0.72, 0.69, 0.0), np.float32); M_CUT_N /= np.linalg.norm(M_CUT_N)
M_CUT_D = 0.150

def _meat_fields(seed, cooked):
    rng = np.random.default_rng(seed)
    ph = rng.uniform(0, 2 * math.pi, 8)
    R0 = polar_table(MEAT_OUT, MC)
    sc = 0.985 if cooked else 1.0
    def R(theta):
        return (R0(theta) * (1 + 0.012 * np.sin(5 * theta + ph[0]) + 0.007 * np.sin(9 * theta + ph[1]))) * sc
    dome = 0.009 if cooked else 0.005
    def htop(x, y, u):
        return 0.041 + dome * (1 - np.clip(u, 0, 1) ** 2) + 0.002 * np.sin(x * 15 + ph[3]) * np.cos(y * 11 + ph[4]) - 0.003 * (y / 0.15)
    def hbot(x, y, u):
        return 0.043 + 0.002 * (1 - np.clip(u, 0, 1) ** 2) + 0.0015 * np.sin(x * 12 + ph[5])
    def warp(x, y):
        """the chop sags a little in the middle, its ends and the fat edge lift (x, y relative to MC)"""
        return 0.024 * (x / 0.2) ** 2 + 0.009 * np.clip(y / 0.15, 0, 1) ** 2 - 0.011
    return R, htop, hbot, warp

def _meat_hi(seed, cooked):
    R, htop, hbot, warp = _meat_fields(seed, cooked)
    Rr = 0.018 if cooked else 0.015
    def sdf(Q):
        x = Q[:, 0] - MC[0]; y = Q[:, 1] - MC[1]; z = Q[:, 2] - warp(Q[:, 0] - MC[0], Q[:, 1] - MC[1])
        th = np.arctan2(y, x); rad = np.hypot(x, y); Rt = R(th); u = rad / Rt
        h = np.where(z > 0, htop(x, y, u), hbot(x, y, u))
        bulge = 0.005 * (1 - np.clip(z / h, -1, 1) ** 2)
        d2 = rad - Rt - bulge
        dz = np.abs(z) - h
        qx = d2 + Rr; qz = dz + Rr
        d = np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qz, 0) ** 2) + np.minimum(np.maximum(qx, qz), 0) - Rr
        if cooked:
            d = np.maximum(d, x * M_CUT_N[0] + y * M_CUT_N[1] - M_CUT_D)
        return d
    slab = sdf_mesh(sdf, center=(MC[0], MC[1], 0.0), rmax=0.32, subdiv=6, name="slab")
    # rib: flattened oval section, following the chop's sag, rough-sawn square end with a slight flare
    bp = [(x, y, float(warp(np.array([max(x, -0.175) - MC[0]]), np.array([y - MC[1]]))[0]) + max(0.0, -0.175 - x) * 0.05)
          for (x, y, z) in MEAT_BONE]
    pts = [Vector(p) for p in bp]
    def brf(t, th):
        tip = max(0.0, (t - 0.93) / 0.07)
        a = (0.019 - 0.0025 * t) * (1 + 0.08 * tip) * (1 + 0.04 * math.sin(t * 23))
        b = (0.027 - 0.004 * t) * (1 + 0.1 * tip)
        return a * b / math.sqrt((b * math.cos(th)) ** 2 + (a * math.sin(th)) ** 2)
    bone = tube(pts, 1.0, None, 18, "bone", rfn=brf, up=(0, 0, 1))
    hi = remesh([slab, bone], 0.0015, "meat_hi")
    P, N = np_get(hi)
    P = lap_smooth(hi, P, 4, 0.5)
    junction = np.exp(-((P[:, 0] + 0.17) / 0.03) ** 2) * (np.abs(P[:, 1] + 0.112) < 0.06)
    P = lap_smooth(hi, P, 14, 0.5, mask=junction.astype(np.float32))
    # lumpy, uneven walls and edges (meat is soft), applied before painting so the paint follows
    np_set_co(hi, P); P, N = refresh(hi)
    lump = fbm3(P, 14, seed + 50, 3) * (1 - np.abs(N[:, 2])) * (P[:, 0] > -0.16)
    P = P + N * (0.0035 * lump)[:, None]
    bl = fbm3(P * C(0.35, 1, 1), 40, seed + 53, 2) * sst(-0.165, -0.19, P[:, 0])
    P = P + N * (0.0011 * bl)[:, None]
    np_set_co(hi, P)
    return hi, R, htop, hbot, warp, bp

def _meat_paint(hi, seed, cooked, R, htop, hbot, warp, bp):
    P, N = refresh(hi)
    rng = np.random.default_rng(seed + 1)
    nP = len(P)
    x = P[:, 0]; y = P[:, 1]
    xr = x - MC[0]; yr = y - MC[1]
    zr = P[:, 2] - warp(xr, yr)
    ang = np.arctan2(yr, xr); rad = np.hypot(xr, yr); Rt = R(ang); u = rad / Rt
    din = np.clip(Rt - rad, -0.05, 0.3)                  # inward distance from the outline
    face = sst(0.5, 0.8, np.abs(N[:, 2]))
    wall = 1 - face
    # rib bone
    dax, tax = poly_dist(P, bp)
    handle = sst(-0.152, -0.175, x) * (dax < 0.05)
    endcut = sst(-0.335, -0.341, x) * sst(-0.6, -0.85, N[:, 0]) * handle
    collar = sst(-0.125, -0.145, x) * sst(-0.215, -0.19, x) * (dax < 0.055) * (1 - endcut)
    bwall = sst(-2.75, -2.45, np.arctan2(yr, xr)) * sst(-0.35, -0.6, np.arctan2(yr, xr))
    ribband = sst(0.0135, 0.009, np.abs(zr + 0.001 * fbm3(P, 30, seed + 44, 2))) * wall * bwall * (1 - sst(-0.15, -0.17, x))   # rib face in the -Y wall
    # regions on the cut faces
    win = sst(0.15, 0.45, ang) * sst(2.95, 2.6, ang)                    # outer curve: fat cap
    fatw = (0.027 + 0.008 * np.sin(ang * 2.3 + 0.7) + 0.005 * fbm3(P, 25, seed + 2, 2)) * win
    ang2 = np.where(ang < -2.0, ang + 2 * math.pi, ang)              # the fat wraps round the -X corner and peters out
    tend = sst(2.55, 3.45, ang2)
    fw = sst(0.05, 0.6, ang2) * (1 - tend) + 0.25 * fbm3(P * C(1, 1, 2.5), 14, seed + 57, 2) - 0.8 * tend * np.clip(0.4 - zr / 0.03, 0, 1) \
        - 0.35 * np.clip(-zr / 0.04, 0, 1) * (1 - win) * (1 - tend) + 0.45 * tend * (1 - tend) * 4 * np.clip(zr / 0.03 + 0.6, 0, 1)
    fatcap = np.maximum(sst(fatw + 0.002, fatw - 0.002, din) * (win > 0.03), sst(0.3, 0.65, fw) * wall) * (1 - handle)
    seam_d = fatw + 0.03 + 0.008 * np.sin(ang * 3.1 + 1.3) + 0.005 * fbm3(P, 18, seed + 3, 2)
    seamw = np.clip(0.0050 + 0.003 * fbm3(P, 12, seed + 4, 2), 0.0015, 0.009)
    swin = sst(0.35, 0.7, ang) * sst(2.8, 2.45, ang)
    seam = sst(seamw, seamw * 0.2, np.abs(din - seam_d)) * swin * (1 - fatcap) * sst(-0.15, 0.35, fbm3(P, 9, seed + 40, 2) + 0.2)
    capm = sst(seam_d + 0.003, seam_d - 0.003, din) * swin * (1 - fatcap)
    bwin = sst(-2.8, -2.5, ang) * sst(-0.2, -0.5, ang)                 # rib side: intercostal meat + membrane
    imem_d = 0.021 + 0.004 * fbm3(P, 20, seed + 41, 2)
    imem = sst(0.0018, 0.0005, np.abs(din - imem_d)) * bwin * face
    icost = sst(imem_d + 0.001, imem_d - 0.001, din) * bwin
    pocket = sst(0.3, 0.45, fbm3(P * C(1, 1, 0.2), 8, seed + 5, 3)) * sst(0.06, 0.1, din) * (1 - capm) * face
    seeds = np.column_stack([rng.uniform(-0.2, 0.27, 30000), rng.uniform(-0.17, 0.17, 30000)]).astype(np.float32)
    d1, d2, cid = worley(P[:, :2], seeds)
    cell = sst(0.0006, 0.0, d2 - d1)
    cellv = (np.sin(cid * 12.9898) * 43758.5453) % 1.0
    Pm = P * C(1, 1, 0.3)
    blobs = sst(0.22, 0.42, fbm3(Pm, 55, seed + 6, 3)) * sst(0.0, 0.5, fbm3(P, 8, seed + 7, 2) + 0.3)
    net = sst(0.95, 0.99, ridge3(Pm, 17, seed + 8, 3)) * sst(-0.1, 0.4, fbm3(P, 6, seed + 9, 2))
    fleck = sst(0.32, 0.5, fbm3(P, 170, seed + 10, 2))
    marb = np.clip(blobs * 0.8 + net * 0.6 + fleck * 0.2, 0, 1) * (0.45 + 0.75 * capm) * (1 - fatcap) * face
    big = fbm3(P, 6, seed + 11, 3)
    sil = sst(0.15, 0.7, fbm3(P * C(1, 1, 4.0), 30, seed + 15, 3))
    if not cooked:
        mus = mixc(np.tile(C(0.58, 0.11, 0.10), (nP, 1)), C(0.38, 0.055, 0.075), sst(-0.3, 0.6, big))
        mus = mixc(mus, C(0.70, 0.17, 0.15), sst(0.35, 0.85, fbm3(P, 14, seed + 12, 2)) * 0.45)
        mus = mixc(mus, C(0.44, 0.07, 0.075), capm * 0.6)
        mus = mixc(mus, C(0.42, 0.07, 0.07), icost * 0.7)
        mus *= (0.93 + 0.09 * cellv)[:, None]
        mus *= (1 - 0.14 * cell)[:, None]
        mus = mixc(mus, C(0.40, 0.10, 0.08), sst(0.016, 0.0, din) * face * 0.4)   # oxidised rim
        fatc = mixc(np.tile(C(0.84, 0.74, 0.61), (nP, 1)), C(0.80, 0.65, 0.48), sst(-0.2, 0.6, fbm3(P * C(1, 1, 0.3), 25, seed + 13, 2)) * 0.6)
        fatc = mixc(fatc, C(0.84, 0.58, 0.52), sst(0.35, 0.75, fbm3(P, 60, seed + 46, 2)) * 0.45)
        fatc = mixc(fatc, C(0.66, 0.24, 0.20), sst(0.3, 0.8, fbm3(P * C(1, 1, 0.25), 35, seed + 47, 2)) * 0.55 * wall)
        fatc = mixc(fatc, C(0.74, 0.62, 0.50), sst(0.0, 0.03, -zr) * wall * 0.4)
        fatc = mixc(fatc, C(0.88, 0.70, 0.66), np.clip(np.sin(din * 1300 + 3 * fbm3(P, 30, seed + 14, 2)), 0, 1) ** 8 * 0.3 * face)
        fatc = mixc(fatc, C(0.86, 0.58, 0.54), sst(0.005, 0.0, np.abs(din - fatw)) * 0.45 * face)
        fatc = mixc(fatc, C(0.82, 0.76, 0.74), sil * wall * 0.15)
        col = mus
        col = mixc(col, C(0.93, 0.82, 0.76), marb * 0.85)
        col = mixc(col, C(0.86, 0.70, 0.64), seam * 0.7)
        col = mixc(col, C(0.93, 0.85, 0.77), pocket * 0.9)
        col = mixc(col, C(0.86, 0.74, 0.74), imem * 0.7)
        # walls: membrane over the muscle with silverskin streaks; the rib band
        wallm = mixc(np.tile(C(0.50, 0.105, 0.10), (nP, 1)), C(0.80, 0.70, 0.72), sil * 0.45)
        ribc = mixc(np.tile(C(0.82, 0.66, 0.58), (nP, 1)), C(0.74, 0.46, 0.42), sst(-0.3, 0.7, fbm3(P * C(0.3, 1, 1), 25, seed + 16, 2)) * 0.55)
        ribc = mixc(ribc, C(0.55, 0.12, 0.11), sst(0.2, 0.6, fbm3(P, 40, seed + 45, 2)) * 0.6)
        wallm = mixc(wallm, ribc, ribband)
        col = mixc(col, wallm, wall)
        col = mixc(col, fatc, fatcap)
        # handle: clean ivory, pink blush and dried blood near the meat, sawn end with red marrow
        bcol = mixc(np.tile(C(0.84, 0.77, 0.64), (nP, 1)), C(0.72, 0.60, 0.46), sst(-0.3, 0.7, fbm3(P * C(0.25, 1, 1), 45, seed + 17, 2)) * 0.6)
        bcol = mixc(bcol, C(0.74, 0.42, 0.38), sst(0.25, 0.65, fbm3(P * C(0.2, 1, 1), 30, seed + 54, 2)) * 0.55)
        bcol = mixc(bcol, C(0.80, 0.50, 0.44), sst(-0.22, -0.175, x) * 0.6 + sst(0.35, 0.75, fbm3(P, 25, seed + 18, 2)) * 0.2)
        bcol = mixc(bcol, C(0.36, 0.06, 0.06), sst(0.55, 0.8, fbm3(P, 30, seed + 19, 2)) * sst(-0.26, -0.2, x) * 0.8)
        por = sst(0.0, 0.6, fbm3(P, 300, seed + 20, 2))
        endc = mixc(np.tile(C(0.62, 0.22, 0.18), (nP, 1)), C(0.86, 0.80, 0.68), sst(0.011, 0.016, dax) + por * 0.35)
        bcol = mixc(bcol, endc, endcut)
        col = mixc(col, bcol, handle)
        col = mixc(col, C(0.62, 0.20, 0.18), collar * 0.7)
        col = mixc(col, C(0.84, 0.74, 0.74), collar * sil * 0.45)
        wet = sst(0.0, 0.6, fbm3(P, 12, seed + 21, 2))
        rough = 0.30 - 0.1 * wet + 0.02 * fatcap + 0.04 * marb
        rough = rough * face + (0.36 + 0.06 * sil) * wall
        rough = rough * (1 - handle) + (0.5 - 0.08 * endcut) * handle
        disp = (0.0002 * (1 - cell) * face + 0.0006 * fatcap * face + 0.0003 * marb - 0.0004 * seam - 0.0003 * imem
                + 0.0008 * fbm3(P, 55, seed + 22, 3) * wall * (1 - handle) + 0.0003 * fbm3(P * C(0.3, 1, 1), 80, seed + 23, 2) * handle
                - 0.0004 * por * endcut)
    else:
        cutf = sst(-0.004, -0.0008, xr * M_CUT_N[0] + yr * M_CUT_N[1] - M_CUT_D) * sst(0.6, 0.85, N[:, 0] * M_CUT_N[0] + N[:, 1] * M_CUT_N[1])
        face = face * (1 - cutf); wall = wall * (1 - cutf); fatcap = fatcap * (1 - cutf)
        def bars(theta, spacing, width, off, sd):
            t = (x * math.cos(theta) + y * math.sin(theta)) / spacing + off
            fr = np.abs((t % 1.0) - 0.5) * spacing
            wv = width * (0.7 + 0.45 * fbm3(P, 14, sd, 2))
            return sst(wv, wv * 0.25, fr) * sst(-0.6, 0.1, fbm3(P, 8, sd + 1, 2)) * (0.75 + 0.25 * sst(0.0, 0.5, fbm3(P, 40, sd + 2, 2)))
        g1 = bars(0.62, 0.056, 0.0105, 0.3, seed + 30)
        g2 = bars(0.62 + 1.57, 0.062, 0.009, 0.1, seed + 32) * 0.45
        grill = np.clip(g1 + g2, 0, 1) * face
        crustv = fbm3(P, 30, seed + 24, 3)
        pits = sst(0.35, 0.7, fbm3(P, 160, seed + 25, 2))
        crust = mixc(np.tile(C(0.40, 0.19, 0.085), (nP, 1)), C(0.22, 0.095, 0.045), sst(-0.4, 0.5, crustv))
        crust = mixc(crust, C(0.58, 0.32, 0.13), sst(0.3, 0.8, fbm3(P, 12, seed + 26, 2)) * 0.5)
        crust = mixc(crust, C(0.12, 0.055, 0.03), pits * 0.4)
        crust = mixc(crust, C(0.30, 0.12, 0.05), sst(0.2, 0.6, fbm3(P, 70, seed + 48, 2)) * 0.45)
        crust = mixc(crust, C(0.68, 0.42, 0.2), sst(0.55, 0.8, fbm3(P, 110, seed + 49, 2)) * 0.35)
        crust = mixc(crust, C(0.58, 0.36, 0.15), marb * 0.4)
        crust = mixc(crust, C(0.56, 0.36, 0.16), (seam + pocket * 0.6) * 0.35)
        crust = mixc(crust, C(0.52, 0.33, 0.15), imem * 0.5)
        crust = mixc(crust, C(0.16, 0.07, 0.035), sst(0.02, 0.004, din) * 0.55 * face)   # darker, more charred rim
        fatc = mixc(np.tile(C(0.58, 0.35, 0.14), (nP, 1)), C(0.34, 0.17, 0.06), sst(0.0, 0.7, fbm3(P, 45, seed + 27, 2)) * 0.8)
        fatc = mixc(fatc, C(0.80, 0.58, 0.28), sst(0.35, 0.8, fbm3(P, 22, seed + 28, 2)) * 0.5)
        fatc = mixc(fatc, C(0.30, 0.14, 0.06), sst(0.025, 0.045, np.abs(zr)) * wall * 0.7)
        crackle = sst(0.3, 0.6, fbm3(P, 90, seed + 51, 2))
        fatc = mixc(fatc, C(0.30, 0.15, 0.06), crackle * 0.3)
        fatc = mixc(fatc, C(0.22, 0.10, 0.04), sst(0.6, 0.85, fbm3(P, 70, seed + 42, 2)) * 0.3)
        col = mixc(crust, fatc, fatcap)
        col = mixc(col, C(0.09, 0.045, 0.025), grill * (0.85 + 0.15 * pits))
        stri = fbm3(P * C(1, 1, 5.0), 40, seed + 29, 2)
        wallm = mixc(np.tile(C(0.36, 0.18, 0.085), (nP, 1)), C(0.50, 0.34, 0.24), sst(0.0, 0.8, stri) * 0.5)
        wallm = mixc(wallm, C(0.16, 0.08, 0.04), sst(0.4, 0.8, fbm3(P, 16, seed + 31, 2)) * 0.5)
        wallm = mixc(wallm, C(0.52, 0.36, 0.22), ribband * 0.7)
        col = mixc(col, wallm, wall * (1 - fatcap))
        # the sliced end: thin crust, grey-brown band, rosy centre, faint fibres running through
        ds = np.where(zr > 0, htop(xr, yr, u), hbot(xr, yr, u)) - np.abs(zr)
        fib = fbm3(P * C(1, 1, 0.2), 160, seed + 33, 2)
        inner = mixc(np.tile(C(0.80, 0.44, 0.40), (nP, 1)), C(0.68, 0.32, 0.30), sst(-0.2, 0.7, fbm3(P, 30, seed + 43, 2)) * 0.55)
        inner = mixc(inner, C(0.72, 0.42, 0.35), sst(0.028, 0.016, ds) * 0.6)
        inner *= (1 - 0.08 * sst(0.3, 0.9, fib))[:, None]
        band = 0.017 + 0.003 * fbm3(P, 20, seed + 58, 2)
        inner = mixc(inner, C(0.56, 0.39, 0.30), sst(band, band - 0.006, ds))                 # grey-brown cooked band
        inner = mixc(inner, C(0.30, 0.15, 0.07), sst(0.0085, 0.0045, ds))                     # crust seen in section
        inner = mixc(inner, C(0.86, 0.70, 0.46), sst(fatw + 0.002, fatw - 0.002, din) * sst(0.1, 0.4, win) * 0.9)
        inner = mixc(inner, C(0.84, 0.66, 0.50), np.clip(seam * 0.45 + marb * 0.5 + pocket * 0.6, 0, 1) * 0.6 * (0.6 + 0.4 * sst(-0.3, 0.4, fbm3(P, 25, seed + 59, 2))))
        col = mixc(col, inner, cutf)
        bv = fbm3(P * C(0.3, 1, 1), 30, seed + 55, 3)
        bcol = mixc(np.tile(C(0.66, 0.50, 0.31), (nP, 1)), C(0.44, 0.27, 0.13), np.clip(sst(-0.2, -0.33, x) * 0.7 + sst(-0.2, 0.6, bv) * 0.5, 0, 1))
        bcol = mixc(bcol, C(0.22, 0.12, 0.06), sst(0.35, 0.75, fbm3(P, 38, seed + 56, 2)) * 0.55)
        bcol = mixc(bcol, C(0.16, 0.10, 0.06), sst(-0.29, -0.343, x) * (0.35 + 0.45 * sst(-0.3, 0.5, fbm3(P, 60, seed + 34, 2))))
        bcol = mixc(bcol, C(0.40, 0.22, 0.10), sst(-0.22, -0.175, x) * 0.7)
        bcol = mixc(bcol, C(0.30, 0.17, 0.10), endcut)
        col = mixc(col, bcol, handle)
        col = mixc(col, C(0.38, 0.20, 0.10), collar * 0.8)
        juice = sst(0.2, 0.7, fbm3(P, 10, seed + 35, 2))
        rough = 0.5 - 0.18 * juice + 0.22 * grill - 0.14 * fatcap
        rough = rough * (1 - cutf) + (0.26 + 0.1 * sst(0.0, 0.01, -ds)) * cutf
        rough = rough * (1 - handle) + 0.6 * handle
        disp = (0.0007 * crustv * face + 0.0005 * fbm3(P, 140, seed + 52, 2) * face + 0.0004 * pits * face - 0.001 * grill - 0.0005 * crackle * fatcap + 0.0006 * fatcap * sst(0.0, 0.6, fbm3(P, 70, seed + 36, 2))
                + 0.0008 * fbm3(P, 50, seed + 37, 3) * wall * (1 - handle)
                + 0.0002 * fib * cutf + 0.0003 * fbm3(P, 90, seed + 38, 2) * handle)
    np_set_co(hi, P + N * disp[:, None])
    return col, rough

def _meat(name, seed, cooked):
    begin(seed)
    hi, R, htop, hbot, warp, bp = _meat_hi(seed, cooked)
    col, rough = _meat_paint(hi, seed, cooked, R, htop, hbot, warp, bp)
    lo = decimate_copy(hi, 2600, name)
    set_vcol(hi, col); mr_attr(hi, rough)
    bake_hi(hi, lo, name, res=1024, rough=0.4, extrusion=0.004, ray=0.012)
    finish(name, fit=MEAT_BOX)

def m_meat_raw(): _meat("meat_raw", 9501, False)
def m_meat_cooked(): _meat("meat_cooked", 9501, True)

# ====================================================================== SHARK STEAKS (shark_raw / shark_cooked)
# Two thick cross-cut steaks from a reef shark's trunk, one lying flat and one leaning on it. The outline is
# the trunk's section (a little peaked at the back, flatter at the belly), not a disc. The flat steak was cut
# from the belly region, so it has the open V of the body cavity with two thinner belly flaps, lined with
# pale membrane and a strip of dark kidney under the backbone; the leaning one is from behind the cavity.
# Each face shows the cartilage vertebra with its arches, the white septa, the concentric myomere whorls in
# the four muscle quadrants (with slight flake grooves), a wedge of dark red muscle under the skin at each
# lateral line, and the skin round the edge: grey on the back, white on the belly. Thickness varies (the
# knife was not parallel) and the soft flesh sags. Raw: translucent pink, wet. Cooked: golden seared crust,
# broken grill marks, opening flakes, opaque white edge, charred and blistered skin.
# 0.695 x 0.39 x 0.15 like the base model, centred on z.

SHARK_BOX = ((-0.414, -0.194, -0.076), (0.281, 0.194, 0.076))
SH_OUT = [(0.0, 0.180), (0.042, 0.170), (0.088, 0.140), (0.130, 0.090), (0.160, 0.026), (0.176, -0.040), (0.170, -0.098),
          (0.134, -0.140), (0.068, -0.158), (0.0, -0.162), (-0.068, -0.158), (-0.134, -0.140), (-0.170, -0.098),
          (-0.176, -0.040), (-0.160, 0.026), (-0.130, 0.090), (-0.088, 0.140), (-0.042, 0.170)]
SH_T = 0.068
SH_VC = 0.034          # vertebra centre (local v)
SH_NA, SH_NAL, SH_NR = -0.030, 0.40, 0.009     # body-cavity notch: apex v, half angle, apex rounding

def _shark_outline(seed, notch):
    """2D signed distances in the steak's local (w, v) plane: outer skin outline and the body-cavity notch."""
    rng = np.random.default_rng(seed)
    ph = rng.uniform(0, 2 * math.pi, 6)
    R0 = polar_table(SH_OUT, (0.0, 0.0))
    def R(th):
        return R0(th) * (1 + 0.012 * np.sin(4 * th + ph[0]) + 0.007 * np.sin(7 * th + ph[1]) + 0.004 * np.sin(13 * th + ph[2]))
    th = np.linspace(-math.pi, math.pi, 5000, endpoint=False)
    rr = R(th)
    tree = cKDTree(np.c_[np.cos(th) * rr, np.sin(th) * rr])
    def sdo(w, v):
        d, _ = tree.query(np.c_[w, v])
        return np.where(np.hypot(w, v) < R(np.arctan2(v, w)), -d, d).astype(np.float32)
    ea = np.array((math.sin(SH_NAL), math.cos(SH_NAL)), np.float32)
    na = np.array((math.cos(SH_NAL), -math.sin(SH_NAL)), np.float32)
    va = SH_NA - SH_NR / math.sin(SH_NAL)
    def sdn(w, v):
        """>0 in the flesh, <0 inside the cavity (a wedge opening toward the belly, rounded apex)"""
        if not notch:
            return np.full(len(w), 1.0, np.float32)
        wig = 0.003 * np.sin(v * 60 + ph[3])
        qx = np.abs(w + wig); qy = -(v - va)
        along = qx * ea[0] + qy * ea[1]
        d = np.where(along >= 0, qx * na[0] + qy * na[1], np.hypot(qx, qy)) - SH_NR
        return d.astype(np.float32)
    return R, sdo, sdn, ph

def _shark_h(w, v, R, ph, notch, cooked):
    """half thickness: slight dome, the knife's wedge, soft lumps, thinner belly flaps"""
    u = np.hypot(w, v) / R(np.arctan2(v, w))
    dome = 0.004 if cooked else 0.002
    h = (SH_T * 0.5 + dome * (1 - np.clip(u, 0, 1) ** 2) + 0.0068 * (w * math.cos(ph[4]) + v * math.sin(ph[4])) / 0.17
         + 0.0018 * np.sin(w * 21 + ph[2]) * np.cos(v * 17 + ph[3]) + 0.0012 * np.sin(w * 47 + ph[5]) * np.sin(v * 39 + ph[1]))
    if notch:
        h = h - 0.0075 * sst(-0.05, -0.155, v)
    return h

def _shark_steak(seed, cooked, rot_z, tilt, loc, notch=False):
    """one steak: dense remeshed surface in its local frame + world Matrix and its outline functions"""
    R, sdo, sdn, ph = _shark_outline(seed, notch)
    Rr = 0.010 if cooked else 0.007
    def sdf(Q):
        x, y, z = Q[:, 0], Q[:, 1], Q[:, 2]
        sd2 = np.maximum(sdo(x, y), -sdn(x, y))
        hh = _shark_h(x, y, R, ph, notch, cooked)
        d2 = sd2 - (0.003 if cooked else 0.0018) * (1 - np.clip(z / hh, -1, 1) ** 2)
        dz = np.abs(z) - hh
        qx = d2 + Rr; qz = dz + Rr
        return np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qz, 0) ** 2) + np.minimum(np.maximum(qx, qz), 0) - Rr
    o = sdf_mesh(sdf, rmax=0.25, subdiv=7 if notch else 6, name="steak")
    o = remesh([o], 0.0014, "steak_hi")
    P, N = np_get(o)
    P = lap_smooth(o, P, 2, 0.5); np_set_co(o, P)
    # the soft flesh sags toward the edges and the belly flaps droop
    P, N = refresh(o)
    rad = np.hypot(P[:, 0], P[:, 1]) / R(np.arctan2(P[:, 1], P[:, 0]))
    sag = -0.004 * np.clip(rad, 0, 1) ** 3 - (0.004 * sst(-0.06, -0.16, P[:, 1]) if notch else 0.0)
    P[:, 2] += sag
    P += N * (0.0012 * fbm3(P, 16, seed + 77, 2) * (1 - np.abs(N[:, 2])))[:, None]
    np_set_co(o, P)
    M = Matrix.Translation(loc) @ Matrix.Rotation(tilt, 4, "Y") @ Matrix.Rotation(rot_z, 4, "Z")
    return o, M, (R, sdo, sdn, ph, notch)

def _shark_paint(o, M, OL, seed, cooked):
    """colours/roughness/displacement computed in the steak's local frame; then moved to world"""
    R, sdo, sdn, ph, notch = OL
    P, N = refresh(o)
    nP = len(P)
    w, v, z = P[:, 0], P[:, 1], P[:, 2]
    do = -sdo(w, v); dn = sdn(w, v)
    din = np.clip(np.minimum(do, dn), -0.03, 0.3)
    near_skin = (do <= dn).astype(np.float32)
    face = sst(0.45, 0.8, np.abs(N[:, 2]))
    wall = 1 - face
    # anatomy on the cut faces
    dv = np.hypot(w, v - SH_VC)
    centrum = sst(0.031, 0.029, dv)
    crings = sst(0.25, 0.0, np.abs(((dv + 0.0007 * fbm3(P, 200, seed, 2)) / 0.0042) % 1.0 - 0.5) - 0.25) * centrum
    cdot = sst(0.005, 0.003, dv)
    narch = sst(0.011, 0.009, np.abs(w) + 0.25 * np.maximum(0, v - SH_VC - 0.02)) * sst(SH_VC + 0.02, SH_VC + 0.026, v) * sst(SH_VC + 0.084, SH_VC + 0.078, v)
    ncord = sst(0.0062, 0.0045, np.hypot(w, v - SH_VC - 0.05))
    if notch:
        harch = np.zeros(nP, np.float32); hves = np.zeros(nP, np.float32)
        kid = sst(0.010, 0.004, dn) * sst(SH_NA - 0.035, SH_NA - 0.005, v) * sst(0.035, 0.02, np.abs(w))   # kidney strip at the apex
    else:
        harch = sst(0.010, 0.008, np.abs(w) + 0.2 * np.maximum(0, SH_VC - 0.02 - v)) * sst(SH_VC - 0.02, SH_VC - 0.026, v) * sst(SH_VC - 0.075, SH_VC - 0.069, v)
        hves = sst(0.0065, 0.0045, np.hypot(w, v - SH_VC + 0.047))
        kid = np.zeros(nP, np.float32)
    lining = sst(0.0035, 0.0015, dn) * (1 - near_skin) if notch else np.zeros(nP, np.float32)
    sepw = 0.0008 + 0.0009 * sst(-0.3, 0.6, fbm3(P, 25, seed + 19, 2))
    vsep = sst(sepw, 0.0, np.abs(w + 0.0025 * fbm3(P, 22, seed + 1, 2))) * (1 - sst(0.034, 0.03, dv)) * (1 - narch) * (1 - harch) * 0.6
    hsep = sst(sepw, 0.0, np.abs(v - SH_VC + 0.003 * fbm3(P, 22, seed + 2, 2))) * sst(0.03, 0.034, dv) * 0.6
    if notch:
        vsep = vsep * sst(SH_NA + 0.004, SH_NA + 0.012, v)
    # myomere whorls: concentric, slightly squashed rings round a centre in each quadrant
    top = v > SH_VC
    cx = np.where(w >= 0, 1.0, -1.0) * np.where(top, 0.070, 0.064)
    cy = np.where(top, SH_VC + 0.060, SH_VC - 0.080)
    dq = np.hypot((w - cx) * 1.0, (v - cy) * 1.3) + 0.006 * fbm3(P, 14, seed + 3, 3) + 0.0015 * fbm3(P, 70, seed + 13, 2)
    per = 0.0125 + 0.003 * fbm3(P, 9, seed + 14, 2)
    fr = (dq / per) % 1.0
    myo = sst(0.08, 0.012, np.minimum(fr, 1 - fr)) * sst(0.006, 0.016, dq) * sst(0.003, 0.012, din) * (1 - centrum) \
        * sst(-0.3, 0.3, fbm3(P, 22, seed + 15, 2)) * (0.55 + 0.45 * sst(-0.2, 0.4, fbm3(P, 60, seed + 17, 2)))
    flake = np.sin(math.pi * fr) * sst(0.006, 0.016, dq) * sst(0.003, 0.012, din) * (1 - centrum)
    # dark red muscle: a wedge under the skin at each lateral line, pointing in toward the backbone
    lv = v - (SH_VC - 0.006) - 0.004 * fbm3(P, 12, seed + 4, 2)
    wid = 0.006 + 0.32 * np.clip(0.062 - do, 0, 0.06)
    rmus = sst(wid, wid * 0.55, np.abs(lv)) * sst(0.064, 0.05, do) * sst(0.003, 0.007, do) * (np.abs(w) > 0.06) * near_skin
    rmus = np.clip(rmus * (0.85 + 0.3 * fbm3(P, 30, seed + 16, 2)), 0, 1)
    skinr = sst(0.0045, 0.003, do) * near_skin                 # skin seen on the face edge
    subd = sst(0.0068, 0.0048, do) * (1 - skinr) * near_skin   # white layer under the skin
    belly = sst(SH_VC - 0.005, SH_VC - 0.05, v + 0.012 * fbm3(P, 15, seed + 5, 2))   # countershading boundary
    den = fbm3(P, 900, seed + 6, 1)
    big = fbm3(P, 9, seed + 7, 3)
    skinw = np.clip(skinr + wall * near_skin, 0, 1)
    linw = np.clip(lining + wall * (1 - near_skin), 0, 1) if notch else np.zeros(nP, np.float32)
    if not cooked:
        flesh = mixc(np.tile(C(0.90, 0.70, 0.66), (nP, 1)), C(0.80, 0.54, 0.52), sst(-0.3, 0.6, big) * 0.7)
        flesh = mixc(flesh, C(0.76, 0.48, 0.48), sst(0.03, 0.09, din) * 0.45)                    # deeper, more translucent inside
        flesh = mixc(flesh, C(0.94, 0.82, 0.77), sst(0.3, 0.8, fbm3(P, 25, seed + 8, 2)) * 0.35)
        flesh = mixc(flesh, C(0.97, 0.88, 0.85), myo * 0.42)
        flesh = mixc(flesh, C(0.80, 0.52, 0.51), (1 - flake) * sst(0.006, 0.016, dq) * sst(0.003, 0.012, din) * (1 - centrum) * 0.18)
        flesh = mixc(flesh, mixc(np.tile(C(0.56, 0.16, 0.17), (nP, 1)), C(0.36, 0.05, 0.08), sst(0.3, 0.9, rmus) * 0.8 + 0.2 * sst(0.0, 0.6, fbm3(P, 50, seed + 9, 2))), rmus * 0.95)
        flesh = mixc(flesh, C(0.97, 0.93, 0.90), np.clip(vsep + hsep, 0, 1))
        cart = mixc(np.tile(C(0.82, 0.82, 0.83), (nP, 1)), C(0.66, 0.67, 0.70), crings * 0.45)
        cart = mixc(cart, C(0.86, 0.70, 0.68), sst(0.02, 0.031, dv) * 0.5)
        cart = mixc(cart, C(0.40, 0.34, 0.33), cdot)
        flesh = mixc(flesh, cart, centrum)
        flesh = mixc(flesh, C(0.90, 0.88, 0.86), np.clip(narch + harch, 0, 1) * 0.75)
        flesh = mixc(flesh, C(0.70, 0.56, 0.54), ncord)
        flesh = mixc(flesh, C(0.40, 0.07, 0.08), hves)
        flesh = mixc(flesh, C(0.36, 0.08, 0.09), kid * 0.9)
        flesh = mixc(flesh, C(0.97, 0.94, 0.90), subd)
        skin = mixc(np.tile(C(0.86, 0.85, 0.82), (nP, 1)), C(0.34, 0.37, 0.40), 1 - belly)
        skin *= (0.9 + 0.1 * den)[:, None]
        skin = mixc(skin, C(0.26, 0.28, 0.31), sst(0.3, 0.8, fbm3(P, 30, seed + 10, 2)) * (1 - belly) * 0.5)
        skin = mixc(skin, C(0.47, 0.45, 0.42), sst(0.2, 0.7, fbm3(P * C(1, 1, 0.2), 25, seed + 18, 2)) * 0.3)
        lin = mixc(np.tile(C(0.88, 0.84, 0.82), (nP, 1)), C(0.70, 0.62, 0.62), sst(0.0, 0.7, fbm3(P, 40, seed + 27, 2)) * 0.5)
        lin = mixc(lin, C(0.48, 0.16, 0.16), sst(0.45, 0.8, fbm3(P, 22, seed + 28, 2)) * 0.5)
        col = mixc(flesh, lin, linw)
        col = mixc(col, skin, skinw)
        wet = sst(0.0, 0.6, fbm3(P, 14, seed + 11, 2))
        rough = (0.26 - 0.08 * wet + 0.12 * centrum + 0.05 * myo) * face + 0.5 * wall
        rough = np.where(skinr > 0.5, 0.5, rough)
        disp = (-0.0004 * myo + 0.0005 * flake - 0.0005 * (vsep + hsep) + 0.0004 * centrum - 0.0003 * crings - 0.0007 * (ncord + hves)
                + 0.0003 * rmus + 0.00012 * den * wall + 0.0003 * fbm3(P, 60, seed + 12, 2) * face)
    else:
        def bars(theta, spacing, width, off, sd):
            wv_ = 0.006 * fbm3(P, 3.5, sd + 5, 2)
            t = (w * math.cos(theta) + v * math.sin(theta) + wv_) / spacing + off
            frb = np.abs((t % 1.0) - 0.5) * spacing
            wv = width * (0.75 + 0.4 * fbm3(P, 12, sd, 2))
            return sst(wv, wv * 0.3, frb) * sst(-0.55, 0.2, fbm3(P, 7, sd + 1, 2)) * (0.7 + 0.3 * sst(-0.2, 0.5, fbm3(P, 45, sd + 2, 2)))
        g1 = bars(0.62, 0.062, 0.0150, 0.2, seed + 20)
        g2 = bars(0.62 + 1.35, 0.068, 0.0110, 0.6, seed + 40) * 0.2
        grill = np.clip(g1 + g2, 0, 1) * face * sst(0.004, 0.014, din)
        halo = np.clip(bars(0.62, 0.062, 0.026, 0.2, seed + 20) + 0.25 * bars(0.62 + 1.35, 0.068, 0.019, 0.6, seed + 40), 0, 1) * face * (1 - grill)
        # opaque white cooked flesh; the sear is patchy golden-brown (heavier toward the edges and on the
        # raised flakes), never an even tan, and the flake breaks show only as short broken cracks
        flk = mixc(np.tile(C(0.93, 0.89, 0.81), (nP, 1)), C(0.86, 0.80, 0.69), sst(-0.3, 0.6, fbm3(P, 30, seed + 26, 2)) * 0.6)
        flk = mixc(flk, C(0.96, 0.94, 0.89), myo * 0.3)
        # --- M18 seared shark: the whole cut face is browned (golden to deep caramel, darker toward the
        # edges and on the raised flakes); white cooked flesh shows only where a flake has cracked open
        patch = sst(-0.12, 0.5, fbm3(P, 7, seed + 33, 3))
        edge = sst(0.026, 0.004, din) * (0.6 + 0.4 * sst(-0.3, 0.3, fbm3(P, 15, seed + 34, 2)))
        searm = np.clip(0.80 + 0.2 * patch + 0.3 * edge, 0, 1)
        seared = mixc(np.tile(C(0.66, 0.44, 0.22), (nP, 1)), C(0.47, 0.28, 0.12), sst(-0.3, 0.6, fbm3(P, 25, seed + 21, 2)))
        seared = mixc(seared, C(0.34, 0.19, 0.08), sst(0.25, 0.75, fbm3(P, 55, seed + 31, 2)) * 0.55)
        seared = mixc(seared, C(0.74, 0.54, 0.30), sst(0.45, 0.85, fbm3(P, 18, seed + 37, 2)) * 0.35)
        seared = mixc(seared, C(0.33, 0.17, 0.06), edge * 0.6)
        seared = mixc(seared, C(0.62, 0.40, 0.18), flake * 0.25)
        crust = mixc(flk, seared, searm)
        brk = sst(0.5, 0.75, fbm3(P, 26, seed + 18, 2))      # only a few segments of the flake lines open
        gap = sst(0.04, 0.0, np.minimum(fr, 1 - fr)) * sst(0.006, 0.016, dq) * sst(0.006, 0.016, din) * (1 - centrum) * brk
        crust = mixc(crust, C(0.88, 0.82, 0.70), gap * 0.7)
        crust = mixc(crust, C(0.36, 0.20, 0.08), halo * 0.6)
        pep = sst(0.55, 0.75, fbm3(P, 400, seed + 28, 1)) * sst(0.0, 0.4, fbm3(P, 10, seed + 30, 2))
        crust = mixc(crust, C(0.50, 0.32, 0.15), np.clip(vsep + hsep, 0, 1) * 0.4)
        crust = mixc(crust, C(0.34, 0.22, 0.14), rmus * 0.85)
        cart = mixc(np.tile(C(0.78, 0.66, 0.48), (nP, 1)), C(0.60, 0.48, 0.32), crings * 0.45)   # --- M18 browned cartilage
        cart = mixc(cart, C(0.45, 0.30, 0.16), sst(0.020, 0.0295, dv) * 0.8)       # browned rim of the cartilage disc
        crust = mixc(crust, cart, centrum)
        crust = mixc(crust, C(0.72, 0.60, 0.42), np.clip(narch + harch, 0, 1))
        crust = mixc(crust, C(0.30, 0.20, 0.14), np.clip(ncord + hves + kid, 0, 1))
        crust = mixc(crust, C(0.11, 0.055, 0.03), grill * 0.95)
        crust = mixc(crust, C(0.10, 0.06, 0.04), pep * 0.55)
        # grilled skin: dark slate on the back, dirty cream on the belly, glossy, small pale blisters, singed brown at the face rims
        skin = mixc(np.tile(C(0.56, 0.46, 0.35), (nP, 1)), C(0.21, 0.21, 0.21), 1 - belly)
        skin = mixc(skin, C(0.12, 0.11, 0.10), sst(0.2, 0.7, fbm3(P, 22, seed + 22, 3)) * 0.45)
        blis = sst(0.62, 0.8, fbm3(P, 150, seed + 32, 2))
        wrk = sst(0.6, 0.95, ridge3(P * C(1, 1, 0.5), 45, seed + 36, 2)) * wall
        skin = mixc(skin, C(0.66, 0.58, 0.48), blis * 0.5)
        skin = mixc(skin, C(0.20, 0.15, 0.11), wrk * 0.12)
        rim = sst(0.022, 0.031, np.abs(z)) * wall * sst(0.0, 0.5, fbm3(P, 20, seed + 35, 2))
        skin = mixc(skin, C(0.42, 0.28, 0.15), rim * 0.5)
        skin *= (0.92 + 0.08 * den)[:, None]
        lin = mixc(np.tile(C(0.62, 0.44, 0.24), (nP, 1)), C(0.40, 0.25, 0.12), sst(-0.2, 0.6, fbm3(P, 40, seed + 27, 2)) * 0.7)
        col = mixc(crust, lin, linw)
        col = mixc(col, skin, skinw)
        juice = sst(0.2, 0.7, fbm3(P, 12, seed + 23, 2))
        rough = (0.36 - 0.14 * juice + 0.22 * grill + 0.05 * searm) * face + (0.38 + 0.2 * blis) * wall
        disp = (0.0003 * flake * brk - 0.0010 * gap - 0.0004 * (vsep + hsep) - 0.0008 * grill + 0.0005 * fbm3(P, 80, seed + 24, 2) * face
                - 0.0003 * centrum + 0.0004 * blis * wall - 0.0007 * wrk + 0.0004 * sst(0.3, 0.7, fbm3(P, 120, seed + 25, 2)) * wall)
    P = P + N * disp[:, None]
    Pw = (np.c_[P, np.ones(nP)] @ np.array(M).T)[:, :3]
    np_set_co(o, Pw)
    return col, rough

def _shark(name, seed, cooked):
    begin(seed)
    # steak A (belly cut, with the cavity notch at its free -X end) flat on the -X side;
    # steak B rests its -X edge on A's thick back and its +X edge on the ground
    ta = math.atan2(SH_T, 0.31)
    xa, xb, xc = -0.228, 0.066, -0.088          # A centre, B centre, contact line on A's top face
    zb_bot = -0.076 + SH_T - math.tan(ta) * (xb - xc)
    A = _shark_steak(seed, cooked, math.radians(-84), 0.0, Vector((xa, 0.006, -0.076 + SH_T * 0.5)), notch=True)
    B = _shark_steak(seed + 7, cooked, math.radians(-64), ta, Vector((xb, -0.004, zb_bot + SH_T * 0.5 / math.cos(ta))))
    hs, cols, roughs = [], [], []
    for k, (o, M, OL) in enumerate((A, B)):
        c, r = _shark_paint(o, M, OL, seed + 100 * k, cooked)
        hs.append(o); cols.append(c); roughs.append(r)
    # settle B: its outer edge down onto the ground (its inner edge then presses ~2 mm into A's soft top)
    PA, _ = np_get(hs[0]); PB, _ = np_get(hs[1])
    PB[:, 2] -= PB[:, 2].min() - PA[:, 2].min()
    np_set_co(hs[1], PB)
    los = [decimate_copy(o, 1250, name + "_lo%d" % k) for k, o in enumerate(hs)]
    for o, c, r in zip(hs, cols, roughs):
        set_vcol(o, c); mr_attr(o, r)
    bpy.ops.object.select_all(action="DESELECT")
    for o in hs: o.select_set(True)
    bpy.context.view_layer.objects.active = hs[0]; bpy.ops.object.join(); hi = bpy.context.active_object
    bpy.ops.object.select_all(action="DESELECT")
    for o in los: o.select_set(True)
    bpy.context.view_layer.objects.active = los[0]; bpy.ops.object.join(); lo = bpy.context.active_object; lo.name = name
    bake_hi(hi, lo, name, res=1024, rough=0.45, extrusion=0.004, ray=0.012)
    finish(name, fit=SHARK_BOX)

def m_shark_raw(): _shark("shark_raw", 9601, False)
def m_shark_cooked(): _shark("shark_cooked", 9601, True)

# ====================================================================== FISH (fish_cooked)
# The reef fish (same body, fins and proportions as overrides/20_sea_creatures.py m_fish) roasted whole
# on a peeled green stick: the stick goes in through the mouth and out through the tail fork. Golden,
# blistered skin with the ghost of the yellow stripe, three diagonal scores opened up to show the white
# flaky flesh, charred fin edges, a cooked white eye.
# Helpers below are copied from 20_sea_creatures.py (atlas painting, body loft, lens-section fins).

def uvgrid(H, W):
    V, U = np.meshgrid((np.arange(H) + 0.5) / H, (np.arange(W) + 0.5) / W, indexing="ij")
    return U, V

def vnoise2(H, W, cy, cx, seed):
    rng = np.random.default_rng(seed)
    cy = max(1, int(cy)); cx = max(1, int(cx))
    g = rng.random((cy + 2, cx + 2)).astype(np.float32)
    ys = np.linspace(0, cy, H, endpoint=False); xs = np.linspace(0, cx, W, endpoint=False)
    yi = ys.astype(int); yf = ys - yi; yf = yf * yf * (3 - 2 * yf)
    xi = xs.astype(int); xf = xs - xi; xf = xf * xf * (3 - 2 * xf)
    a = g[yi][:, xi]; b = g[yi][:, xi + 1]; c = g[yi + 1][:, xi]; d = g[yi + 1][:, xi + 1]
    top = a + (b - a) * xf[None, :]; bot = c + (d - c) * xf[None, :]
    return top + (bot - top) * yf[:, None]

def fbm2(H, W, cy, cx, seed, octaves=4):
    acc = np.zeros((H, W), np.float32); amp = 1.0; tot = 0.0
    for o in range(octaves):
        acc += vnoise2(H, W, cy * 2 ** o, cx * 2 ** o, seed + 17 * o) * amp
        tot += amp; amp *= 0.5
    return acc / tot

def mix2(a, b, t):
    t = np.clip(t, 0, 1)[..., None]
    return np.asarray(a, np.float32) * (1 - t) + np.asarray(b, np.float32) * t

class Atlas:
    """Painted texture atlas with parallel height and roughness layers."""
    def __init__(self, W, H):
        self.W, self.H = W, H
        self.rgb = np.full((H, W, 3), 0.5, np.float32)
        self.hgt = np.zeros((H, W), np.float32)
        self.rgh = np.full((H, W), 0.5, np.float32)
        self.pad = 3.0
    def paint(self, reg, fn):
        u0, v0, u1, v1 = reg
        x0, x1 = int(round(u0 * self.W)), int(round(u1 * self.W))
        y0, y1 = int(round(v0 * self.H)), int(round(v1 * self.H))
        r = fn(y1 - y0, x1 - x0)
        if isinstance(r, tuple):
            self.rgb[y0:y1, x0:x1] = r[0]; self.hgt[y0:y1, x0:x1] = r[1]; self.rgh[y0:y1, x0:x1] = r[2]
        else:
            self.rgb[y0:y1, x0:x1] = r
    def map(self, reg, u, v):
        u0, v0, u1, v1 = reg
        pu = self.pad / self.W; pv = self.pad / self.H
        u = min(1.0, max(0.0, u)); v = min(1.0, max(0.0, v))
        return (u0 + pu + (u1 - u0 - 2 * pu) * u, v0 + pv + (v1 - v0 - 2 * pv) * v)

_CUR_MAT = [None]

def _consistent(o):
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False); bpy.ops.object.mode_set(mode="OBJECT")

def mk_uv(verts, faces, fuv, m, name="part", smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([Vector(v) for v in verts], [], [tuple(f) for f in faces])
    me.update()
    uvl = me.uv_layers.new(name="UVMap").data
    for p, uvs in zip(me.polygons, fuv):
        for k, li in enumerate(p.loop_indices):
            uvl[li].uv = uvs[k]
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(m)
    for p in me.polygons:
        p.use_smooth = smooth
    _consistent(o)
    return o

def body_loft(st, n, A, reg, m, name="body", tail=None, nose=None):
    """st: list of (y, xc, zc, rx, rz_top, rz_bot[, px]) from tail to nose. Ring vertex 0 is the belly.
    uv: u = position along the body, v = 0 belly .. 1 back (mirrored on both flanks)."""
    verts, vuv = [], []
    ys = [s[0] for s in st]
    y0, y1 = ys[0], ys[-1]
    for j, s in enumerate(st):
        y, xc, zc, rx, rt, rb = s[:6]
        px = s[6] if len(s) > 6 else 1.0
        u = (y - y0) / (y1 - y0)
        for i in range(n):
            a = 2 * math.pi * i / n
            sx, cz = math.sin(a), -math.cos(a)
            x = xc + rx * math.copysign(abs(sx) ** px, sx)
            z = zc + (rt if cz > 0 else rb) * cz
            verts.append((x, y, z))
            vuv.append((u, min(i, n - i) / (n / 2)))
    S = len(st)
    faces, fuv = [], []
    def F(idx, uvs):
        faces.append(idx); fuv.append([A.map(reg, *q) for q in uvs])
    for j in range(S - 1):
        for i in range(n):
            i2 = (i + 1) % n
            idx = (j * n + i, j * n + i2, (j + 1) * n + i2, (j + 1) * n + i)
            F(idx, [vuv[k] for k in idx])
    for end, tip, uend in ((0, tail, 0.0), (S - 1, nose, 1.0)):
        if tip is None:
            y, xc, zc = st[end][0], st[end][1], st[end][2]
            tip = (xc, y + (-0.002 if end == 0 else 0.002), zc)
        verts.append(tuple(tip)); t = len(verts) - 1
        for i in range(n):
            i2 = (i + 1) % n
            a, b = end * n + i, end * n + i2
            vt = (vuv[a][1] + vuv[b][1]) / 2
            F((a, b, t), [vuv[a], vuv[b], (uend, vt)])
    return mk_uv(verts, faces, fuv, m, name)

def fin2(outline, core, thick, O, P, Q, N, A, regA, regB=None, K=2, edge=0.18, name="fin", tex_box=None):
    """Lens-section fin. outline: [(p,q)] polygon in the fin plane (O + P*p + Q*q), core: thickest point."""
    regB = regB or regA
    O, P, Q, N = Vector(O), Vector(P).normalized(), Vector(Q).normalized(), Vector(N).normalized()
    m_ = len(outline)
    ps = [p for p, q in outline]; qs = [q for p, q in outline]
    if tex_box is None:
        tex_box = (min(ps), min(qs), max(ps), max(qs))
    pb0, qb0, pb1, qb1 = tex_box
    def luv(p, q):
        return ((p - pb0) / max(1e-6, pb1 - pb0), (q - qb0) / max(1e-6, qb1 - qb0))
    verts, v2, faces, fuv = [], [], [], []
    rings = []
    for side in (1, -1):
        ring_ids = []
        for k in range(K + 1):
            f = k / (K + 1)
            tk = thick * (edge + (1 - edge) * (f ** 0.55)) * 0.5
            ids = []
            for (p, q) in outline:
                pp = p + (core[0] - p) * f; qq = q + (core[1] - q) * f
                verts.append(tuple(O + P * pp + Q * qq + N * (side * tk))); v2.append((pp, qq)); ids.append(len(verts) - 1)
            ring_ids.append(ids)
        verts.append(tuple(O + P * core[0] + Q * core[1] + N * (side * thick * 0.5))); v2.append(tuple(core))
        ring_ids.append(len(verts) - 1)
        rings.append(ring_ids)
    for si, side in enumerate((1, -1)):
        reg = regA if side == 1 else regB
        R_ = rings[si]
        for k in range(K):
            for i in range(m_):
                i2 = (i + 1) % m_
                idx = (R_[k][i], R_[k][i2], R_[k + 1][i2], R_[k + 1][i])
                faces.append(idx); fuv.append([A.map(reg, *luv(*v2[t])) for t in idx])
        c = R_[K + 1]
        for i in range(m_):
            i2 = (i + 1) % m_
            idx = (R_[K][i], R_[K][i2], c)
            faces.append(idx); fuv.append([A.map(reg, *luv(*v2[t])) for t in idx])
    a0, b0 = rings[0][0], rings[1][0]
    for i in range(m_):
        i2 = (i + 1) % m_
        idx = (a0[i], a0[i2], b0[i2], b0[i])
        faces.append(idx); fuv.append([A.map(regA, *luv(*v2[t])) for t in idx])
    return mk_uv(verts, faces, fuv, _CUR_MAT[0], name)

def eye_ball(c, r, d, A, reg, scale=(1, 1, 1), seg=12, ring=8, name="eye"):
    """UV sphere whose front (toward d) shows the painted eye in reg."""
    c = Vector(c); d = Vector(d).normalized()
    e1 = d.cross(Vector((0, 0, 1)))
    if e1.length < 1e-4: e1 = Vector((1, 0, 0))
    e1.normalize(); e2 = e1.cross(d).normalized()
    verts, faces, fuv = [], [], []
    for j in range(ring + 1):
        th = math.pi * j / ring
        for i in range(seg):
            ph = 2 * math.pi * i / seg
            loc = Vector((math.sin(th) * math.cos(ph) * scale[0], math.sin(th) * math.sin(ph) * scale[1], math.cos(th) * scale[2])) * r
            verts.append(tuple(c + e1 * loc.x + e2 * loc.y + d * loc.z))
    def uvof(k):
        w = Vector(verts[k]) - c
        if w.dot(d) < -0.2 * r:
            return A.map(reg, 0.02, 0.02)
        return A.map(reg, 0.5 + w.dot(e1) / r * 0.5 / scale[0], 0.5 + w.dot(e2) / r * 0.5 / scale[1])
    for j in range(ring):
        for i in range(seg):
            i2 = (i + 1) % seg
            idx = (j * seg + i, j * seg + i2, (j + 1) * seg + i2, (j + 1) * seg + i)
            faces.append(idx); fuv.append([uvof(k) for k in idx])
    o = mk_uv(verts, faces, fuv, _CUR_MAT[0], name)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-6); bpy.ops.object.mode_set(mode="OBJECT")
    return o

def st_at(st, y):
    for a, b in zip(st, st[1:]):
        if a[0] <= y <= b[0]:
            f = (y - a[0]) / (b[0] - a[0])
            return tuple(a[k] + (b[k] - a[k]) * f for k in range(1, 6))
    s = st[0] if y < st[0][0] else st[-1]
    return tuple(s[1:6])

def charred_fin(base, edge, k, lean=0.0, origin=None, seed=707, burn=0.3):
    """Fin membrane with rays, browned, its free edge burnt black and ragged (V=0 base, V=1 edge)."""
    def f(H, W):
        U, V = uvgrid(H, W)
        n = fbm2(H, W, 3, 8, seed); n2 = fbm2(H, W, 8, 24, seed + 1)
        w = (np.arctan2(U - origin[0], V - origin[1]) * k) if origin is not None else (U + lean * V) * k
        w = w + 0.35 * (n - 0.5)
        fr = np.abs((w % 1.0) - 0.5) * 2
        ray = sst(0.70, 0.96, fr)
        c = mix2(base, edge, sst(0.15, 0.9, V) * (0.8 + 0.4 * n))
        c = c * (1 - 0.25 * ray)[..., None]
        char = sst(1 - burn - 0.15 * (n2 - 0.5), 1.0 - burn * 0.3, V)
        c = mix2(c, (0.05, 0.035, 0.03), char)
        h = ray * 0.6 - char * 0.3
        r = 0.45 + 0.3 * char
        return c, h, r
    return f

def cooked_eye(H, W):
    U, V = uvgrid(H, W)
    r = np.hypot(U - 0.5, V - 0.5) * 2
    n = fbm2(H, W, 6, 6, 77)
    c = mix2((0.70, 0.67, 0.60), (0.56, 0.52, 0.46), sst(0.45, 0.0, r) * 0.6)
    c = mix2(c, (0.44, 0.40, 0.35), sst(0.2, 0.05, r) * 0.35)
    c = mix2(c, (0.60, 0.55, 0.47), n * 0.4)
    c = mix2(c, (0.22, 0.14, 0.09), sst(0.62, 0.85, r))
    return c, -0.3 * sst(0.8, 0.95, r), 0.35 + 0.2 * r

def m_fish_cooked():
    begin(9701)
    A = Atlas(1024, 1024)
    R_BODY = (0, 0.5, 1, 1); R_DORS = (0, 0.25, 0.5, 0.5); R_CAUD = (0, 0, 0.5, 0.25)
    R_PALE = (0.5, 0.375, 1, 0.5); R_ANAL = (0.5, 0.25, 1, 0.375)
    R_EYE = (0.5, 0, 0.75, 0.25); R_DARK = (0.75, 0, 1, 0.25)
    SC = [(0.36, 0.34, 0.74), (0.48, 0.32, 0.78), (0.60, 0.33, 0.78)]      # scores: (u at belly side, v0, v1)
    def body_tex(H, W):
        U, V = uvgrid(H, W)
        n = fbm2(H, W, 4, 8, 701); n2 = fbm2(H, W, 16, 40, 702); n3 = fbm2(H, W, 40, 110, 703)
        # roasted skin: pale gold belly, amber flanks, dark mahogany back; ghost of the stripe
        c = mix2((0.82, 0.64, 0.38), (0.66, 0.42, 0.19), sst(0.2, 0.5, V))
        c = mix2(c, (0.36, 0.20, 0.09), sst(0.66, 0.9, V) * (0.8 + 0.3 * n))
        vc = 0.6 + 0.02 * np.sin(U * 9); hw = 0.06 + 0.07 * (1 - U)
        band = sst(hw + 0.015, hw - 0.01, np.abs(V - vc)) * sst(0.93, 0.80, U)
        c = mix2(c, (0.74, 0.50, 0.17), band * 0.45)
        c = c * (0.9 + 0.18 * n2)[..., None]
        # blisters: small bubbles of crisp skin with darker rims
        bl = sst(0.66, 0.74, n3) ; blr = sst(0.6, 0.66, n3) - bl
        c = mix2(c, (0.84, 0.66, 0.40), bl * 0.3)
        c = mix2(c, (0.30, 0.16, 0.07), np.clip(blr, 0, 1) * 0.25)
        # charring: patches on the back, the thin tail, the head and the edges of the gill cover
        ch = sst(0.55, 0.75, n * 0.6 + n2 * 0.4 + 0.25 * sst(0.75, 1.0, V) + 0.3 * sst(0.15, 0.0, U) + 0.2 * sst(0.85, 1.0, U))
        c = mix2(c, (0.09, 0.05, 0.03), ch * 0.85)
        # scale texture survives as faint lattice
        sc = np.abs(np.sin(U * 140 + V * 55)) * np.abs(np.sin(U * 140 - V * 55))
        c = c * (0.94 + 0.06 * sc[..., None])
        # gill cover, mouth
        gill = np.exp(-((U - 0.80 - 0.04 * (V - 0.5) ** 2 * 4) / 0.009) ** 2) * sst(0.85, 0.6, V)
        c = mix2(c, (0.12, 0.06, 0.03), gill * 0.8)
        mouth = np.exp(-((V - 0.42) / 0.035) ** 2) * sst(0.95, 0.99, U)
        c = mix2(c, (0.15, 0.08, 0.05), mouth)
        h = 0.5 * bl - 0.3 * np.clip(blr, 0, 1) + 0.15 * n3 - 0.6 * gill
        r = 0.42 - 0.12 * sst(0.3, 0.8, n2) + 0.25 * ch
        # three diagonal scores opened by the heat: white flaky flesh between charred lips
        for (us, v0, v1) in SC:
            t = np.clip((V - v0) / (v1 - v0), 0, 1)
            inside = sst(-0.03, 0.03, V - v0) * sst(0.03, -0.03, V - v1)
            uc = us + 0.16 * (V - v0) + 0.002 * np.sin(V * 23 + us * 9)
            gap = (0.003 + 0.0055 * np.sin(t * math.pi) ** 0.7) * inside
            d = np.abs(U - uc)
            flesh = sst(gap, gap * 0.5, d) * inside
            lip = sst(gap + 0.012, gap, d) * inside * (1 - flesh)
            fl = mix2((0.82, 0.72, 0.55), (0.64, 0.50, 0.33), fbm2(H, W, 30, 6, 710) * 0.8)
            fl = fl * (1 - 0.45 * sst(-0.4, 1.0, (U - uc) / np.maximum(gap, 1e-4)))[..., None]   # shadowed far wall of the cut
            fl = fl * (1 - 0.2 * (np.abs(np.sin(V * 300 + n * 6)) ** 8))[..., None]
            c = mix2(c, fl, flesh)
            c = mix2(c, (0.20, 0.10, 0.04), lip * 0.7)
            h = h - 1.6 * flesh - 0.3 * lip
            r = np.where(flesh > 0.5, 0.38, r)
        return c, h, np.clip(r, 0.2, 0.9)
    A.paint(R_BODY, body_tex)
    A.paint(R_DORS, charred_fin((0.42, 0.26, 0.12), (0.30, 0.18, 0.09), 24, lean=0.2, seed=707, burn=0.35))
    A.paint(R_CAUD, charred_fin((0.48, 0.30, 0.13), (0.32, 0.19, 0.09), 16, origin=(0.5, -0.35), seed=708, burn=0.3))
    A.paint(R_PALE, charred_fin((0.62, 0.44, 0.22), (0.42, 0.26, 0.12), 12, seed=709, burn=0.3))
    A.paint(R_ANAL, charred_fin((0.58, 0.40, 0.20), (0.40, 0.25, 0.12), 16, lean=0.45, seed=710, burn=0.35))
    A.paint(R_EYE, cooked_eye)
    A.paint(R_DARK, lambda H, W: (np.ones((H, W, 3), np.float32) * np.array((0.1, 0.06, 0.04), np.float32), np.zeros((H, W), np.float32), np.full((H, W), 0.7, np.float32)))
    m = tmat("fish_cooked", A.rgb, A.hgt, 0.45, 0.0, 2.0, rmap=A.rgh)
    _CUR_MAT[0] = m
    st = [(-0.20, 0, 0.0, 0.006, 0.013, 0.013), (-0.165, 0, 0, 0.011, 0.021, 0.021), (-0.10, 0, 0.002, 0.022, 0.045, 0.042, 0.85),
          (-0.02, 0, 0.003, 0.031, 0.066, 0.060, 0.8), (0.06, 0, 0.002, 0.035, 0.071, 0.062, 0.8), (0.12, 0, 0.002, 0.033, 0.063, 0.052, 0.85),
          (0.17, 0, 0.004, 0.025, 0.046, 0.036), (0.205, 0, 0.004, 0.016, 0.026, 0.019), (0.225, 0, 0.0, 0.008, 0.011, 0.009)]
    body_loft(st, 18, A, R_BODY, m, "body", nose=(0, 0.232, -0.002))
    X = (1, 0, 0)
    def back(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc + rt
    def belly(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc - rb
    # dorsal: shrivelled by the heat (lower), spines still showing
    top = []
    hs = [0.012, 0.019, 0.022, 0.023, 0.022, 0.020, 0.019, 0.018, 0.017, 0.015]
    for i, hh in enumerate(hs):
        y = 0.122 - i * 0.0128
        top.append((y, back(y) + hh))
        top.append((y - 0.0064, back(y - 0.0064) + hh * 0.72))
    for y, hh in ((-0.010, 0.016), (-0.025, 0.019), (-0.045, 0.020), (-0.065, 0.020), (-0.083, 0.018), (-0.098, 0.015),
                  (-0.110, 0.011), (-0.119, 0.006)):
        top.append((y, back(y) + hh))
    top.append((-0.126, back(-0.114) + 0.002))
    base = [(-0.112, back(-0.112) - 0.009), (-0.06, back(-0.06) - 0.010), (0.0, back(0.0) - 0.010), (0.06, back(0.06) - 0.010),
            (0.128, back(0.128) - 0.010)]
    fin2(top + base, (0.0, 0.07), 0.005, (0, 0, 0), (0, 1, 0), (0, 0, 1), X, A, R_DORS, K=3, name="dorsal",
         tex_box=(-0.128, 0.035, 0.13, 0.1))
    # caudal: forked, lobe tips burnt off short and ragged
    up = [(0.019, -0.012), (0.024, 0.012), (0.034, 0.040), (0.050, 0.075), (0.072, 0.108), (0.094, 0.132),
          (0.090, 0.139), (0.080, 0.134), (0.070, 0.136), (0.052, 0.125), (0.026, 0.112)]
    cau = up + [(0.0, 0.106)] + [(-p, q) for (p, q) in up[::-1]]
    fin2(cau, (0.0, 0.03), 0.008, (0, -0.172, 0.0), (0, 0, 1), (0, -1, 0), X, A, R_CAUD, name="caudal",
         tex_box=(-0.113, -0.012, 0.113, 0.153))
    an = [(-0.024, belly(-0.024) + 0.008), (-0.030, belly(-0.030) - 0.006), (-0.040, belly(-0.040) - 0.015),
          (-0.052, belly(-0.052) - 0.021), (-0.066, belly(-0.066) - 0.023), (-0.082, belly(-0.082) - 0.021),
          (-0.098, belly(-0.098) - 0.016), (-0.111, belly(-0.111) - 0.009), (-0.119, belly(-0.116) - 0.002),
          (-0.110, belly(-0.110) + 0.008), (-0.07, belly(-0.07) + 0.009)]
    an = [(y, -z) for (y, z) in an]
    fin2(an, (-0.065, 0.054), 0.005, (0, 0, 0), (0, 1, 0), (0, 0, -1), X, A, R_ANAL, name="anal",
         tex_box=(-0.121, 0.025, -0.022, 0.085))
    for s_ in (-1, 1):
        q = Vector((s_ * 0.4, -1, -0.3)).normalized()
        fin2([(-0.008, -0.004), (0.007, -0.004), (0.009, 0.015), (0.005, 0.030), (0.0, 0.038), (-0.004, 0.028), (-0.007, 0.013)],
             (0.0, 0.010), 0.004, (s_ * 0.013, 0.085, -0.05), (0, 1, 0), q, Vector((1, 0, 0)), A, R_PALE, name="pelvic",
             tex_box=(-0.009, -0.004, 0.010, 0.049))
        qd = Vector((s_ * 0.55, -1, -0.15)).normalized()           # pectorals wilted back against the flank
        nd = Vector((0, 0, 1)).cross(qd).normalized()
        fin2([(-0.011, -0.002), (0.011, -0.002), (0.014, 0.016), (0.012, 0.034), (0.007, 0.050), (0.002, 0.054),
              (-0.002, 0.045), (-0.006, 0.030), (-0.010, 0.014)], (0.0, 0.012), 0.004,
             (s_ * 0.031, 0.115, -0.012), (0, 0, 1), qd, nd, A, R_PALE, name="pect", tex_box=(-0.012, -0.002, 0.016, 0.068))
        eye_ball((s_ * 0.0175, 0.172, 0.014), 0.0105, (s_ * 1, 0.25, 0.08), A, R_EYE, scale=(1, 1, 0.75), name="eye")
    # the skewer: a peeled green stick, cut square at the tail end, whittled to a scorched point at the mouth
    rng = random.Random(9702)
    def T_stick(S=256):
        u, v = grid(S, S)
        fib = fn2(S, S, 2, 40, 9703); big = fn2(S, S, 60, 60, 9704)
        col = colr(0.86 + 0.06 * fib + 0.05 * big, (0.80, 0.69, 0.48))
        bark = sst(0.6, 1.0, fn2(S, S, 30, 80, 9705))
        col = lerp(col, colr(0.9 + 0.1 * fib, (0.36, 0.27, 0.17)), bark[..., None] * 0.9)
        return col, 0.6 * fib + 0.8 * bark
    scol, sh = T_stick()
    char = sst(0.55, 0.95, grid(256, 256)[0])
    sm = tmat("skewer", scol, sh, 0.7, 0.0, 1.5)
    pts = [Vector((0.0005 * math.sin(k * 1.7), -0.333 + k * 0.0595, -0.002 + 0.0008 * math.cos(k * 2.3))) for k in range(11)]
    tube(pts, lambda t: 0.0056 * (1.0 if t < 0.93 else max(0.15, 1 - (t - 0.93) / 0.07 * 0.85)), sm, 9, "skewer", us=6.0)
    o = finish("fish_cooked", fit=((-0.057, -0.333, -0.100), (0.057, 0.262, 0.100), (0, 2)))
    return o

# ====================================================================== JERKY
# A small bundle of sun-dried meat strips tied in the middle with plant-fibre twine: dark mahogany,
# leathery and wrinkled, with torn ragged ends, lighter translucent edges, fibres running along the strip,
# a few streaks of dried fat and crusted salt. 0.21 x 0.13 x 0.055 like the base model.

def T_jerky(seed, W=1024, H=128):
    u, v = grid(H, W)
    fib = fn2(H, W, 1.0, 14, seed); fib2 = fn2(H, W, 3, 40, seed + 1); big = fn2(H, W, 30, 90, seed + 2)
    mot = fn2(H, W, 10, 22, seed + 7)
    val = 0.88 + 0.035 * fib + 0.03 * fib2 + 0.07 * big + 0.06 * mot
    col = colr(val, (0.26, 0.085, 0.045))
    col = lerp(col, colr(val, (0.17, 0.055, 0.035)), np.clip(-big * 0.5 - mot * 0.3, 0, 1))
    edge = sst(0.36, 0.5, np.abs(v - 0.5) + 0.03 * fn2(H, W, 6, 20, seed + 3))
    col = lerp(col, colr(val, (0.46, 0.17, 0.07)), edge * 0.5)                     # thin, translucent edges
    fat = np.clip(fn2(H, W, 3, 50, seed + 4) - 1.6, 0, 1)
    col = lerp(col, colr(val, (0.52, 0.30, 0.15)), np.clip(fat * 1.5, 0, 1) * 0.45)
    wr = np.sin(u * 2 * math.pi * 34 + fn2(H, W, 30, 30, seed + 5) * 3.0 + v * 4) * 0.5 + 0.5     # cross wrinkles
    rng = np.random.default_rng(seed + 6)
    salt = (rng.random((H, W)) > 0.997).astype(np.float32)
    salt = np.maximum(salt, np.roll(salt, 1, 1) * 0.6)
    col = lerp(col, colr(1.0, (0.70, 0.64, 0.58)), salt * 0.55)
    pep = (rng.random((H, W)) > 0.996).astype(np.float32)
    col = lerp(col, colr(1.0, (0.05, 0.03, 0.02)), pep * 0.8)
    h = 0.3 * fib + 0.3 * fib2 + 0.9 * wr * (0.6 + 0.4 * mot) + 0.3 * salt
    rough = np.clip(0.6 + 0.1 * big - 0.1 * fat + 0.2 * salt, 0.35, 0.85)
    return col, h, rough

def m_jerky():
    begin(9801); rng = random.Random(9801)
    jc, jh, jr = _tc("jerky", lambda: T_jerky(9801))
    jm = tmat("jerky", jc, jh, rough=0.6, nstr=1.3, rmap=jr)
    strips = []
    specs = [(-0.031, 0.0045, 0.039, 0.203), (-0.006, 0.0150, 0.043, 0.196), (0.024, 0.0255, 0.038, 0.207), (0.052, 0.0360, 0.040, 0.190)]
    xt = 0.004                                                      # the tie
    for k, (yk, zk, Wk, Lk) in enumerate(specs):
        ph = [rng.uniform(0, 6.28) for _ in range(8)]
        x0 = -0.098 + rng.uniform(-0.004, 0.006)
        rag = [rng.uniform(-1, 1) for _ in range(4)]
        def fn(t, s, yk=yk, zk=zk, Wk=Wk, Lk=Lk, ph=ph, x0=x0, rag=rag):
            x = x0 + t * Lk
            d = (x - xt) / 0.1
            pinch = min(1.0, abs(d) ** 1.2 * 1.2)                    # strips gather at the tie
            yc = 0.012 + (yk - 0.012) * (0.22 + 0.78 * pinch) + 0.003 * math.sin(t * 4 + ph[0])
            end = min(1.0, t / 0.05, (1 - t) / 0.05)
            wv = Wk * (0.86 + 0.08 * math.sin(t * 9 + ph[1]) + 0.05 * math.sin(t * 23 + ph[2])) * (0.6 + 0.4 * end)
            wv *= 0.62 + 0.38 * pinch
            if t <= 0.0 or t >= 1.0:                                   # torn ends: irregular, not square
                ss = (s + 1) / 2
                x += (-1 if t <= 0 else 1) * 0.004 * (rag[0] * math.sin(ss * 3.1) + rag[1] * math.sin(ss * 7.3 + ph[6]) * 0.6)
            z = zk * (0.62 + 0.38 * pinch) + 0.004 * math.sin(t * math.pi * 2.6 + ph[4]) * pinch + 0.0022 * (s * s) \
                + 0.001 * math.sin(t * 31 + s * 2 + ph[5]) + 0.003 * pinch + 0.0015 * s * math.sin(t * 6 + ph[7])
            return Vector((x, yc + s * wv * 0.5, z))
        o = blade(fn, 24, 3, jm, "strip", uv_fn=lambda a, b: (a, 0.02 + b * 0.96))
        sd = o.modifiers.new("sd", "SOLIDIFY"); sd.thickness = rng.uniform(0.0028, 0.0036); sd.offset = 0.0
        strips.append(o)
    # twine: two tight turns round the gathered bundle, a knot on top, two short frayed tails
    bpy.context.view_layer.update()
    yz = []
    for o in strips:
        me = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        for v in me.vertices:
            if abs(v.co.x - xt) < 0.005:
                yz.append((v.co.y, v.co.z))
    from scipy.spatial import ConvexHull
    yz = np.array(yz)
    Hh = yz[ConvexHull(yz).vertices]                                 # counter-clockwise hull of the gathered strips
    per = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.vstack([Hh, Hh[:1]]), axis=0), axis=1))]
    ss = np.linspace(0, per[-1], 35)[:-1]
    ring = np.c_[np.interp(ss, per, np.r_[Hh[:, 0], Hh[0, 0]]), np.interp(ss, per, np.r_[Hh[:, 1], Hh[0, 1]])]
    for _ in range(3):                                               # round the hull's corners a little
        ring = (np.roll(ring, 1, 0) + ring * 2 + np.roll(ring, -1, 0)) / 4
    tg = np.roll(ring, -1, 0) - np.roll(ring, 1, 0); tg /= np.linalg.norm(tg, axis=1, keepdims=True)
    ring = ring + np.c_[tg[:, 1], -tg[:, 0]] * 0.0021                # twine radius + a hair, outward
    i0 = int(np.argmin(ring[:, 1]))
    ring = np.roll(ring, -i0, 0)
    tw = tmat("twine", *T_rope((0.60, 0.50, 0.32), 9802, 128, 3, 3), rough=0.92, nstr=1.5)
    pts = []
    nr = len(ring)
    for i in range(2 * nr + 1):
        q = ring[i % nr]
        pts.append(Vector((xt - 0.004 + 0.008 * i / (2 * nr), q[0], q[1])))
    tube(pts, 0.0019, tw, 5, "twine", us=60.0)
    itop = int(np.argmax(ring[:, 1]))
    k0 = Vector((xt, ring[itop, 0], ring[itop, 1] + 0.0012))
    tl0 = [k0 + Vector((-0.002, -0.004, -0.0005)), k0 + Vector((0.0, 0.0, 0.0018)), k0 + Vector((0.002, 0.004, -0.0005))]
    tube(tl0, 0.0026, tw, 6, "knot", us=60.0)
    for sgn, ph in ((-1, 0.3), (1, 1.1)):
        tl = [k0 + Vector((sgn * 0.005 * i, 0.007 * i + 0.002 * math.sin(i + ph), -0.0012 * i * i)) for i in range(4)]
        tube(tl, lambda t: 0.0017 * (1 - 0.45 * t), tw, 5, "tail", us=60.0)
    finish("jerky", fit=((-0.100, -0.050, 0.000), (0.111, 0.078, 0.055)))

# ====================================================================== SOUP BOWL
# A hand-thrown earthenware bowl (same clay, burnish and incised zigzag band as the clay cooking pot)
# filled with a thick stew: glossy brown broth with beads of fat, browned meat chunks, flakes of white
# fish, orange root vegetable, wilted greens and herb flecks. 0.24 x 0.24 x 0.132, base on z = 0.004.

BOWL_PROF = [(0.0, 0.0040), (0.040, 0.0040), (0.052, 0.0050), (0.056, 0.0090), (0.055, 0.0160), (0.062, 0.0210),
             (0.082, 0.0360), (0.100, 0.0590), (0.112, 0.0850), (0.1185, 0.1100), (0.1200, 0.1255), (0.1190, 0.1330),
             (0.1150, 0.1360), (0.1105, 0.1335), (0.1080, 0.1200), (0.1040, 0.1000), (0.0, 0.0950)]
STEW_Z = 0.1065

def T_bowl(seed, vs_soot, vs_dec, vs_rim, S=512):
    """u = around, v = profile (0 bottom centre -> 1 inside centre)."""
    u, v = grid(S, S)
    n = fn2(S, S, 40, 80, seed); n2 = fn2(S, S, 4, 4, seed + 1); n3 = fn2(S, S, 10, 30, seed + 2)
    burn = fn2(S, S, 2, 6, seed + 6)
    val = 0.88 + 0.05 * n + 0.025 * n2 + 0.025 * burn
    col = colr(val, (0.66, 0.39, 0.23))
    cloud = np.clip(fn2(S, S, 70, 140, seed + 3) * 0.5 - 0.1, 0, 1)
    col = lerp(col, colr(val, (0.40, 0.29, 0.21)), cloud * 0.5)
    tongues = np.abs(np.sin((u * 5.0 + 0.15 * fn2(S, S, 60, 60, seed + 7)) * math.pi)) ** 1.5
    edge = vs_soot + 0.05 * tongues + 0.02 * n3
    soot = sst(edge + 0.04, edge - 0.04, v) * 0.75
    col = lerp(col, colr(0.09 + 0.03 * n2, (1, 0.93, 0.86)), soot)
    # incised band: two lines and a zigzag, like the cooking pot
    d0 = np.abs(v - vs_dec); d1 = np.abs(v - (vs_dec + 0.03))
    lines = np.exp(-(d0 * S / 1.1) ** 2) + np.exp(-(d1 * S / 1.1) ** 2)
    zz = vs_dec + 0.015 + 0.011 * (2 * np.abs((u * 20) % 1.0 - 0.5) * 2 - 1)
    zig = np.exp(-((v - zz) * S / 1.2) ** 2) * (np.abs(v - vs_dec - 0.015) < 0.014)
    inc = np.clip(lines + zig, 0, 1)
    col = col * (1 - 0.5 * inc[..., None])
    # rim worn paler, inside stained dark by the stew
    rim = np.exp(-((v - vs_rim) / 0.012) ** 2)
    col = lerp(col, colr(val, (0.74, 0.50, 0.34)), rim * 0.5)
    inside = sst(vs_rim + 0.01, vs_rim + 0.05, v)
    col = lerp(col, colr(0.7 + 0.1 * n, (0.34, 0.19, 0.10)), inside * 0.85)
    h = 0.15 * n2 + 0.08 * n3 + 0.05 * burn - 1.6 * inc
    rough = np.clip(0.68 - 0.18 * sst(0.0, 1.0, burn + 0.5) + 0.15 * soot - 0.3 * inside, 0.2, 0.95)
    return col, h, rough

def T_stew(seed, S=512):
    """planar top view of the broth: u, v = (x, y) / 0.24 + 0.5"""
    u, v = grid(S, S)
    rng = np.random.default_rng(seed)
    n = fn2(S, S, 30, 30, seed); n2 = fn2(S, S, 5, 5, seed + 1); swirl = fn2(S, S, 60, 12, seed + 2)
    col = colr(0.86 + 0.08 * n + 0.04 * n2 + 0.05 * swirl, (0.40, 0.22, 0.09))
    col = lerp(col, colr(1.0, (0.26, 0.13, 0.05)), np.clip(-n * 0.5, 0, 1))
    rough = np.full((S, S), 0.16, np.float32)
    h = 0.2 * n + 0.2 * swirl
    # beads of fat: golden discs with bright rims
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    for k in range(34):
        cx, cy = rng.random() * S, rng.random() * S
        r = rng.uniform(2.5, 11.0) * (0.5 + rng.random())
        d = np.hypot(xx - cx, yy - cy) / r
        m = sst(1.0, 0.8, d)
        col = lerp(col, colr(1.0, (0.78, 0.55, 0.20)), m * 0.55)
        col = lerp(col, colr(1.0, (0.92, 0.75, 0.40)), sst(0.75, 0.9, d) * m * 0.6)
        rough = np.minimum(rough, 0.16 - 0.1 * m)
        h += 0.5 * m
    # herb flecks and pepper
    herb = (rng.random((S, S)) > 0.995).astype(np.float32)
    herb = np.clip(herb + np.roll(herb, 1, 0) + np.roll(herb, 1, 1), 0, 1)
    col = lerp(col, colr(1.0, (0.16, 0.30, 0.07)), herb * 0.9)
    pep = (rng.random((S, S)) > 0.997).astype(np.float32)
    col = lerp(col, colr(1.0, (0.05, 0.03, 0.02)), pep * 0.8)
    return col, h, np.clip(rough, 0.05, 1)

def T_chunks(seed, S=512):
    """4 swatch columns: browned meat (fibres), orange root vegetable (cut, starchy), wilted greens,
    white fish (flake layers); all stained by the broth in blotches"""
    u, v = grid(S, S)
    n = fn2(S, S, 10, 10, seed); n2 = fn2(S, S, 2.5, 2.5, seed + 1); fib = fn2(S, S, 1.2, 14, seed + 2)
    stain = sst(0.1, 0.9, fn2(S, S, 22, 22, seed + 3))
    cols = [(0.44, 0.23, 0.11), (0.84, 0.52, 0.20), (0.16, 0.30, 0.08), (0.90, 0.85, 0.72)]
    col = np.zeros((S, S, 3), np.float32); rough = np.zeros((S, S), np.float32); hh = np.zeros((S, S), np.float32)
    for k, c in enumerate(cols):
        m = (u >= k / 4) & (u < (k + 1) / 4)
        val = 0.85 + 0.10 * n + 0.05 * n2
        h = n2 * 0.6 + n * 0.3
        if k == 0:                                                   # stewed meat: torn fibres, dark seams
            val = val + 0.05 * fib
            cc = colr(val, c)
            cc = lerp(cc, colr(val, (0.22, 0.10, 0.05)), np.clip(-fib - 0.6, 0, 1) * 0.5 + np.clip(-n2, 0, 1) * 0.3)
            h = fib * 0.12 + n * 0.5 + n2 * 0.35
        elif k == 3:                                                 # fish: stacked flakes with thin gaps
            fl = np.abs(np.sin((v * 7 + 0.35 * n) * math.pi))
            val = val - 0.16 * sst(0.2, 0.0, fl) + 0.04 * fl
            cc = colr(val, c)
            h = fl * 0.9 + n2 * 0.3
        else:
            cc = colr(val, c)
            if k == 1:
                cc = lerp(cc, colr(val, (0.95, 0.70, 0.36)), sst(0.3, 0.9, n2) * 0.4)
        cc = lerp(cc, colr(1.0, (0.40, 0.22, 0.10)), stain * (0.3, 0.3, 0.12, 0.22)[k])
        col[m] = cc[m]; hh[m] = h[m]
        rough[m] = (0.3, 0.28, 0.3, 0.34)[k]
    return col, hh, rough

def m_soup_bowl():
    begin(9901); rng = random.Random(9901)
    Ls = [0.0]
    for j in range(1, len(BOWL_PROF)):
        Ls.append(Ls[-1] + math.hypot(BOWL_PROF[j][0] - BOWL_PROF[j - 1][0], BOWL_PROF[j][1] - BOWL_PROF[j - 1][1]))
    vat = lambda j: Ls[j] / Ls[-1]
    bc, bh, br = T_bowl(9902, vat(5), vat(9) - 0.02, vat(12))
    bowl_m = tmat("bowl", bc, bh, 0.6, 0.0, 0.7, rmap=br)
    lathe(BOWL_PROF, 40, bowl_m, "bowl", rfn=lambda j, k, a: 1 + 0.010 * math.sin(a * 3 + 0.5) + 0.005 * math.sin(a * 7 + 1.3)
          + (0.004 * math.sin(a * 5 + 2.0) if j >= 10 else 0.0))
    # broth surface: a disc that climbs the wall a little (meniscus)
    sc_, sh_, sr_ = T_stew(9903)
    stew_m = tmat("stew", sc_, sh_, 0.16, 0.0, 0.8, rmap=sr_)
    prof = [(0.0, STEW_Z - 0.0005), (0.05, STEW_Z), (0.09, STEW_Z + 0.0005), (0.1035, STEW_Z + 0.0018), (0.1075, STEW_Z + 0.004)]
    o = lathe(prof[::-1], 40, stew_m, "stew", rfn=lambda j, k, a: 1 + 0.010 * math.sin(a * 3 + 0.5) + 0.005 * math.sin(a * 7 + 1.3))
    me = o.data
    uvl = me.uv_layers.active.data
    for p in me.polygons:
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uvl[li].uv = (co.x / 0.24 + 0.5, co.y / 0.24 + 0.5)
    # chunks, half sunk in the broth
    cc, ch, cr = T_chunks(9904)
    chunk_m = tmat("stew_chunks", cc, ch, 0.35, 0.0, 0.7, rmap=cr)
    items = [0] * 8 + [1] * 5 + [3] * 5
    placed = []
    for k, kind in enumerate(items):
        for _ in range(40):
            a = rng.uniform(0, 2 * math.pi); rr = math.sqrt(rng.random()) * 0.078
            px, py = math.cos(a) * rr, math.sin(a) * rr
            if all(math.hypot(px - qx, py - qy) > 0.025 for qx, qy in placed):
                break
        placed.append((px, py))
        sz = {0: 0.0125, 1: 0.011, 3: 0.012}[kind] * rng.uniform(0.85, 1.15)
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=2.0)
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=1, use_grid_fill=True)
        sx, sy, sz_ = (1.1, 0.95, 0.85) if kind == 0 else ((1.2, 0.9, 0.8) if kind == 1 else (1.5, 1.1, 0.45))
        off = rng.uniform(0, 50)
        for v in bm.verts:
            p = v.co.copy()
            p = p.lerp(p.normalized() * 1.1, 0.45 if kind != 3 else 0.6)                 # soft rounded cubes / flakes
            p *= 1 + 0.12 * noise.noise(p * 2.0 + Vector((off, off, off)))
            v.co = Vector((p.x * sx, p.y * sy, p.z * sz_)) * sz
        me = bpy.data.meshes.new("chunk"); bm.to_mesh(me); bm.free()
        ob = bpy.data.objects.new("chunk", me); bpy.context.collection.objects.link(ob)
        ob.location = (px, py, STEW_Z - sz * sz_ * rng.uniform(0.4, 0.75))
        ob.rotation_euler = (rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0, 6.28))
        me.materials.append(chunk_m)
        uvl = me.uv_layers.new(name="UVMap").data
        for p in me.polygons:
            p.use_smooth = True
            for li in p.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co
                uvl[li].uv = ((kind + 0.5 + 0.30 * co.x / max(sz * sx, 1e-4)) / 4, 0.5 + 0.26 * co.y / max(sz * sy, 1e-4) + 0.1 * co.z / max(sz, 1e-4) + 0.12 * (k % 3 - 1))
    # wilted greens floating flat
    for k in range(3):
        a = rng.uniform(0, 2 * math.pi); rr = rng.uniform(0.02, 0.08)
        cx, cy, yaw = math.cos(a) * rr, math.sin(a) * rr, rng.uniform(0, 6.28)
        L, W_ = rng.uniform(0.035, 0.05), rng.uniform(0.016, 0.022)
        def fn(t, s, cx=cx, cy=cy, yaw=yaw, L=L, W_=W_):
            wv = W_ * math.sin(math.pi * min(1, max(0, t)) ** 0.8) * 0.5
            lx, ly = (t - 0.5) * L, s * wv
            return Vector((cx + lx * math.cos(yaw) - ly * math.sin(yaw), cy + lx * math.sin(yaw) + ly * math.cos(yaw),
                           STEW_Z + 0.0012 + 0.0015 * math.sin(t * 5 + s)))
        blade(fn, 5, 2, chunk_m, "green", uv_fn=lambda a, b: ((2 + 0.2 + 0.6 * a) / 4, 0.2 + 0.6 * b))
    finish("soup_bowl", fit=((-0.120, -0.120, 0.004), (0.120, 0.120, 0.136)))

# ====================================================================== BERRIES
# A handful of ripe berries from the island bush (same reds as overrides/70_raft_props.py bush_berry):
# a loose heap of glossy round berries in mixed ripeness, each with its dry five-pointed calyx scar,
# a few still on a snapped-off sprig with two glossy leaves, and two loose leaves under the heap.
# 0.245 x 0.254 x 0.185, origin 4.5 cm above the bottom like the base model.

BERRY_PAL = [(0.74, 0.07, 0.07), (0.60, 0.04, 0.06), (0.46, 0.03, 0.08), (0.84, 0.30, 0.08)]

def T_berry(seed, W=512, H=512):
    """4 rows of lat-long berry skins: u = longitude, v (in row) = latitude 0 (blossom end) .. 1 (stem end)"""
    col = np.zeros((H, W, 3), np.float32); hgt = np.zeros((H, W), np.float32); rgh = np.zeros((H, W), np.float32)
    rh = H // 4
    for k, base in enumerate(BERRY_PAL):
        u, v = grid(rh, W)
        n = fn2(rh, W, 20, 30, seed + k); n2 = fn2(rh, W, 2, 2, seed + 10 + k)
        c = colr(0.9 + 0.08 * n, base)
        c = lerp(c, colr(1.0, np.array(base) * 0.6), sst(0.3, 0.0, v) * 0.5)          # darker blossom end
        c = lerp(c, colr(1.0, np.array(base) * 1.25 + 0.05), sst(0.55, 0.8, v) * 0.25)
        dots = np.clip(n2 - 2.2, 0, 1)
        c = lerp(c, colr(1.0, (0.95, 0.75, 0.6)), np.clip(dots * 2, 0, 1) * 0.4)
        r = 1 - v
        ang = u * 2 * math.pi
        star = sst(0.012, 0.0, r - (0.035 + 0.06 * np.abs(np.cos(ang * 2.5)) ** 3))
        c = lerp(c, colr(1.0, (0.22, 0.16, 0.08)), star)
        c = lerp(c, colr(1.0, (0.12, 0.08, 0.05)), sst(0.03, 0.015, r))
        c = lerp(c, colr(1.0, (0.20, 0.06, 0.05)), sst(0.05, 0.02, v) * 0.7)
        h = 0.6 * star - 0.8 * sst(0.06, 0.0, v) + 0.1 * n2
        rr = 0.16 + 0.5 * star + 0.04 * n
        col[k * rh:(k + 1) * rh] = c; hgt[k * rh:(k + 1) * rh] = h; rgh[k * rh:(k + 1) * rh] = rr
    return col, hgt, np.clip(rgh, 0.08, 1)

def T_leaf2(seed, S=512, base=(0.12, 0.28, 0.07)):
    """leaf blade: u along (0 base .. 1 tip), v across (midrib at 0.5)"""
    u, v = grid(S, S)
    side = v - 0.5
    mid = np.exp(-(side / 0.012) ** 2)
    lat = (np.sin((u * 9.0 - np.abs(side) * 5.0) * 2 * math.pi) * 0.5 + 0.5) ** 10 * np.clip(np.abs(side) * 8, 0, 1)
    n = fn2(S, S, 30, 30, seed); n2 = fn2(S, S, 3, 3, seed + 1)
    val = 0.84 + 0.07 * n + 0.03 * n2 + 0.3 * mid + 0.1 * lat
    col = colr(val, base)
    col = lerp(col, colr(val, (0.45, 0.46, 0.16)), sst(0.40, 0.5, np.abs(side)) * 0.35 + np.clip(n - 1.4, 0, 1) * 0.4)
    h = 0.8 * mid + 0.5 * lat + 0.15 * n2
    rough = np.clip(0.38 + 0.08 * n - 0.1 * mid, 0.2, 0.7)
    return col, h, rough

def leaf_blade(base, d, up, L, W, m, name="leaf", fold=0.25, droop=0.25, curl=0.0):
    """Leaf from base along direction d, blade normal ~ up; elliptic with a pointed tip, folded on the midrib."""
    d = Vector(d).normalized(); up = Vector(up); side = d.cross(up).normalized(); nrm = side.cross(d).normalized()
    base = Vector(base)
    def fn(t, s):
        w = W * 0.5 * (math.sin(math.pi * min(1.0, t * 1.05)) ** 0.9) * (1 - 0.25 * t)
        p = base + d * (t * L) + side * (s * w) + nrm * (abs(s) * w * fold - droop * L * t * t + curl * s * t * w)
        return p
    return blade(fn, 7, 2, m, name)

def m_berries():
    begin(9951); rng = np.random.default_rng(9951); rnd = random.Random(9951)
    bc, bh, br = T_berry(9952)
    bm_ = tmat("berry", bc, bh, 0.16, 0.0, 0.45, rmap=br)
    lc, lh, lr = T_leaf2(9953)
    leaf_m = tmat("berry_leaf", lc, lh, 0.4, 0.0, 1.2, rmap=lr, double=True)
    twig_c, twig_h = colr(0.85 + 0.1 * fn2(128, 128, 2, 20, 9954), (0.36, 0.26, 0.17)), fn2(128, 128, 2, 20, 9954)
    twig_m = tmat("berry_twig", twig_c, twig_h, 0.8, 0.0, 1.0)
    ZB = -0.045
    # heap: relax overlapping spheres under gravity into a rounded mound
    N = 16
    rad = rng.uniform(0.027, 0.033, N)
    pos = np.column_stack([rng.uniform(-0.07, 0.07, N), rng.uniform(-0.07, 0.07, N), rng.uniform(0.0, 0.12, N)])
    for it in range(400):
        for i in range(N):
            for j in range(i + 1, N):
                dv = pos[i] - pos[j]; dd = np.linalg.norm(dv); mn = rad[i] + rad[j]
                if dd < mn:
                    push = (mn - dd) * 0.5 * dv / max(dd, 1e-6)
                    pos[i] += push; pos[j] -= push
        pos[:, 2] -= 0.0012                                       # gravity
        hr = np.hypot(pos[:, 0], pos[:, 1])
        lim = 0.098 - 0.3 * np.maximum(0, pos[:, 2] - ZB)         # the heap slopes in toward the top
        over = hr > lim
        pos[over, 0] *= (lim[over] / hr[over]); pos[over, 1] *= (lim[over] / hr[over])
        pos[:, 2] = np.maximum(pos[:, 2], ZB + rad)
    for i in range(N):
        bmh = bmesh.new()
        bmesh.ops.create_uvsphere(bmh, u_segments=12, v_segments=7, radius=1.0)
        me = bpy.data.meshes.new("berry"); bmh.to_mesh(me); bmh.free()
        ob = bpy.data.objects.new("berry", me); bpy.context.collection.objects.link(ob)
        me.materials.append(bm_)
        row = 0 if rnd.random() < 0.45 else (1 if rnd.random() < 0.55 else (2 if rnd.random() < 0.6 else 3))
        uvl = me.uv_layers.new(name="UVMap").data
        for p in me.polygons:
            p.use_smooth = True
            us = [ (math.atan2(me.vertices[me.loops[li].vertex_index].co.y, me.vertices[me.loops[li].vertex_index].co.x) / (2 * math.pi)) % 1.0 for li in p.loop_indices]
            if max(us) - min(us) > 0.5:
                us = [x + 1.0 if x < 0.5 else x for x in us]
            for k, li in enumerate(p.loop_indices):
                co = me.vertices[me.loops[li].vertex_index].co
                lat = math.asin(max(-1, min(1, co.z))) / math.pi + 0.5
                uvl[li].uv = (us[k], (row + 0.03 + 0.94 * lat) / 4)
        for v in me.vertices:
            v.co = Vector((v.co.x, v.co.y, v.co.z * 0.93))
        ob.scale = (rad[i],) * 3
        # stem end mostly up or sideways
        ob.rotation_euler = (rnd.uniform(-0.9, 0.9), rnd.uniform(-0.9, 0.9), rnd.uniform(0, 6.28))
        ob.location = tuple(pos[i])
    # snapped-off sprig: twig out of the top of the heap, two leaves, two berries on short stalks
    top = pos[np.argmax(pos[:, 2])]
    t0 = Vector((top[0] - 0.02, top[1] + 0.01, top[2] - 0.01)); t1 = t0 + Vector((0.040, -0.016, 0.022)); t2 = t1 + Vector((0.034, -0.006, 0.006))
    tube([t0 - Vector((0.01, -0.012, 0.02)), t0, t1, t2], lambda t: 0.0034 * (1 - 0.35 * t), twig_m, 6, "twig", us=20.0)
    leaf_blade(t2, (0.35, -0.3, 0.8), (0.5, 0.6, 0.1), 0.085, 0.056, leaf_m, fold=0.2, droop=0.3)
    leaf_blade(t2, (0.55, 0.6, 0.05), (0.0, 0.0, 1.0), 0.095, 0.058, leaf_m, fold=0.22, droop=0.3)
    for k, (dv, rr) in enumerate((((0.1, -0.75, -0.65), 0.027), ((0.55, -0.35, -0.75), 0.025))):
        pa = t1 + (t2 - t1) * (0.3 + 0.4 * k)
        pb = pa + Vector(dv).normalized() * 0.022
        tube([pa, pa + (pb - pa) * 0.5 + Vector((0, 0, 0.004)), pb], 0.0015, twig_m, 4, "pedicel", us=40.0)
        bmh = bmesh.new(); bmesh.ops.create_uvsphere(bmh, u_segments=12, v_segments=7, radius=rr)
        for v in bmh.verts: v.co = v.co + pb + Vector(dv).normalized() * rr * 0.95
        me = bpy.data.meshes.new("berry2"); bmh.to_mesh(me); bmh.free()
        ob = bpy.data.objects.new("berry2", me); bpy.context.collection.objects.link(ob); me.materials.append(bm_)
        uvl = me.uv_layers.new(name="UVMap").data
        c0 = pb + Vector(dv).normalized() * rr * 0.95
        for p in me.polygons:
            p.use_smooth = True
            for li in p.loop_indices:
                co = (me.vertices[me.loops[li].vertex_index].co - c0) / rr
                lat = 0.5 - 0.5 * co.dot(Vector(dv).normalized())
                uvl[li].uv = ((math.atan2(co.y, co.x) / (2 * math.pi)) % 1.0, (k + 0.03 + 0.94 * lat) / 4)
    # two loose leaves under the heap
    leaf_blade((-0.03, 0.03, ZB + 0.002), (-1.0, 0.45, 0.04), (0, 0, 1), 0.1, 0.056, leaf_m, fold=0.15, droop=-0.05)
    leaf_blade((0.03, -0.03, ZB + 0.003), (0.9, -0.6, 0.06), (0, 0, 1), 0.085, 0.052, leaf_m, fold=0.15, droop=-0.06)
    finish("berries", fit=((-0.125, -0.125, -0.045), (0.120, 0.129, 0.140)))

# ====================================================================== HERBS
# A small bunch of fresh herb sprigs (a mint-like island herb) tied at the stems with grass twine, lying
# on its side: square green stems, opposite pairs of soft, veined, toothed leaves getting smaller toward a
# tight tip cluster, pale cut stem ends. Icon of the herbal tea. 0.114 x 0.12 x 0.048 like the base model.

def T_herbleaf(seed, S=256, base=(0.20, 0.42, 0.11)):
    u, v = grid(S, S)
    side = v - 0.5
    mid = np.exp(-(side / 0.016) ** 2)
    lat = (np.sin((u * 5.0 - np.abs(side) * 3.2) * 2 * math.pi) * 0.5 + 0.5) ** 8 * np.clip(np.abs(side) * 6, 0, 1)
    n = fn2(S, S, 20, 20, seed); n2 = fn2(S, S, 2, 2, seed + 1)
    val = 0.84 + 0.06 * n + 0.05 * n2 - 0.12 * lat + 0.18 * mid
    col = colr(val, base)
    teeth = (np.abs(((u * 9) % 1.0) - 0.5) * 2) ** 2 * sst(0.38, 0.48, np.abs(side))
    col = lerp(col, colr(val, (0.35, 0.50, 0.16)), teeth * 0.5)
    h = 0.5 * mid - 0.9 * lat + 0.3 * n2 + 0.3 * n
    return col, h, np.clip(0.55 + 0.1 * n, 0.3, 0.8)

def m_herbs():
    begin(9971); rnd = random.Random(9971)
    lc, lh, lr = T_herbleaf(9972)
    leaf_m = tmat("herb_leaf", lc, lh, 0.55, 0.0, 1.2, rmap=lr, double=True)
    sv = fn2(64, 64, 2, 10, 9973); su, svv = grid(64, 64)
    stc = lerp(colr(0.85 + 0.1 * sv, (0.24, 0.36, 0.12)), colr(0.9, (0.34, 0.20, 0.16)), sst(0.25, 0.0, su) * 0.6)   # purplish cut ends
    stem_m = tmat("herb_stem", stc, sv, 0.6, 0.0, 0.8)
    tw = tmat("herb_twine", *T_rope((0.66, 0.58, 0.38), 9974, 128, 3, 3), rough=0.92, nstr=1.2)
    ax = Vector((0.68, 0.73, 0.0)).normalized(); side = Vector((-ax.y, ax.x, 0.0))
    base = Vector((-0.05, -0.054, 0.0))
    L = 0.128
    tie = base + ax * 0.03
    def leaf(p, d, up, Ll, Wl):
        d = Vector(d).normalized(); up = Vector(up).normalized(); sd = d.cross(up).normalized(); nr = sd.cross(d).normalized()
        def fn(t, s):
            w = Wl * 0.5 * math.sin(math.pi * min(1.0, t * 1.08)) ** 0.75 * (1 - 0.35 * t)
            return p + d * (t * Ll) + sd * (s * w) + nr * (abs(s) * w * 0.35 - 0.12 * Ll * t * t + 0.06 * Ll * math.sin(t * 3))
        blade(fn, 7, 2, leaf_m, "leaf")
    # two layers of sprigs: three on the bottom, three resting on top of them (the bunch has some body)
    lay = [(-0.0060, 0.024), (0.0000, 0.023), (0.0060, 0.024), (-0.0030, 0.033), (0.0035, 0.034), (0.0005, 0.041)]
    for k, (off, zz) in enumerate(lay):
        off += rnd.uniform(-0.001, 0.001); zz += rnd.uniform(-0.0012, 0.0012)
        fan = off * 14.0 + rnd.uniform(-0.05, 0.05)
        dirk = (ax * math.cos(fan) + side * math.sin(fan)).normalized()
        p0 = base + side * off + Vector((0, 0, zz)) - ax * rnd.uniform(0.0, 0.008)
        pt = tie + side * off * 0.5 + Vector((0, 0, 0.032 + (zz - 0.032) * 0.5))
        Lk = L * rnd.uniform(0.82, 1.0)
        rise = 0.004 if k >= 3 else -0.002            # top sprigs arch up a little, bottom ones settle
        bend = rnd.uniform(-1, 1) * 0.0035
        pts = [p0, (p0 + pt) * 0.5 + side * rnd.uniform(-0.0012, 0.0012), pt]
        pts += [pt + dirk * (Lk - 0.03) * (i / 4) + side * (bend * (i / 4) ** 2) + Vector((0, 0, rise * math.sin(i / 4 * 3.0) + 0.002 * math.sin(i + k))) for i in range(1, 5)]
        tube(pts, lambda t: 0.0012 * (1 - 0.4 * t), stem_m, 5, "stem", us=40.0)
        # decussate leaf pairs: one pair spreads flat, the next pair is turned up (the lower leaf of it
        # flattened against the ground), smaller toward the tip
        npair = 4 if k < 5 else 3
        for j in range(npair):
            f = 0.25 + 0.6 * j / 3
            p = pts[2] + (pts[-1] - pts[2]) * f
            sz = (1.0 - 0.45 * j / 3) * rnd.uniform(0.9, 1.1)
            sdv0 = dirk.cross(Vector((0, 0, 1))).normalized()
            for sgn in (-1, 1):
                if (j + k) % 2 == 0:
                    lift = (0.15 if k >= 3 else -0.05) + rnd.uniform(-0.1, 0.1)
                else:
                    lift = (0.95 if sgn > 0 else -0.25) + rnd.uniform(-0.15, 0.1)
                sdv = sdv0 * sgn
                dl = (dirk * 0.5 + sdv * math.cos(lift) + Vector((0, 0, math.sin(lift)))).normalized()
                if p.z + dl.z * 0.026 * sz < 0.017:
                    dl.z = (0.017 - p.z) / (0.026 * sz); dl.normalize()
                leaf(p, dl, (0, 0, 1) if abs(lift) < 0.6 else -dirk, 0.026 * sz, 0.016 * sz)
        tip = pts[-1]
        for a in range(3):
            dl = (dirk + sdv0 * math.sin(a * 2.1) * 0.6 + Vector((0, 0, 0.45 + 0.3 * math.cos(a * 2.1)))).normalized()
            leaf(tip, dl, (0, 0, 1), 0.014, 0.0095)
    # tie: grass twine wrapped round the stems
    pts = []
    for i in range(37):
        a = i / 36 * 2 * math.pi * 2
        pts.append(tie + ax * (-0.0035 + 0.007 * i / 36) + side * (0.0058 * math.cos(a)) + Vector((0, 0, 0.032 + 0.0068 * math.sin(a))))
    tube(pts, 0.0013, tw, 5, "tie", us=80.0)
    tl = [tie + side * 0.0055 + Vector((0, 0, 0.037)), tie + side * 0.015 - ax * 0.008 + Vector((0, 0, 0.032)), tie + side * 0.026 - ax * 0.018 + Vector((0, 0, 0.022)), tie + side * 0.030 - ax * 0.026 + Vector((0, 0, 0.0175))]
    tube(tl, 0.0012, tw, 4, "tail", us=80.0)
    finish("herbs", fit=((-0.057, -0.060, 0.016), (0.057, 0.060, 0.064)))

# ====================================================================== SEEDS
# A small soft-leather drawstring pouch lying on its side, mouth loosened, with seeds spilled out of it
# into a low heap: mostly flat cream gourd seeds with a raised rim, some plump striped ones. The pouch is
# gathered at the neck under a twisted cord whose two tails lie on the ground and end in knots.
# 0.226 x 0.18 x 0.071 like the base model (the old seed cluster).

SD_PROF = [(0.000, 0.000), (0.003, 0.014), (0.009, 0.025), (0.018, 0.033), (0.030, 0.038), (0.045, 0.040),
           (0.060, 0.0395), (0.073, 0.036), (0.084, 0.030), (0.093, 0.0225), (0.100, 0.0170), (0.105, 0.0150),
           (0.110, 0.0160), (0.116, 0.0200), (0.122, 0.0240), (0.127, 0.0265),               # rim = index 15
           (0.1262, 0.0240), (0.120, 0.0195), (0.111, 0.0140), (0.100, 0.0100), (0.092, 0.0000)]
SD_RIM = 15
SD_NECK = 0.105
SD_D = Vector((0.92, -0.40, 0.0)).normalized()
SD_S = Vector((-SD_D.y, SD_D.x, 0.0))
SD_O = Vector((-0.110, 0.052, 0.0))
SD_ZG = -0.019
SD_ZA = SD_ZG + 0.0325

def _sd_fold(th, a):
    """radial fold offset (m) of the pouch at angle th, axial position a (numpy, broadcast)"""
    G = np.exp(-((a - SD_NECK) / 0.010) ** 2)
    B = np.exp(-np.maximum(0.0, SD_NECK - a) / 0.022) * (a < SD_NECK) * sst(0.0, 0.03, a)
    Rf = sst(SD_NECK, 0.127, a)
    body = sst(0.015, 0.05, a) * (1 - sst(0.075, 0.098, a))
    F = (0.0019 * G * np.cos(9 * th + 18.0 * (a - SD_NECK) + 0.3)
         + 0.0016 * B * np.cos(6 * th + 1.3 + 30.0 * (SD_NECK - a)) * (0.6 + 0.4 * np.cos(2 * th + 0.8))
         + 0.0048 * Rf * np.cos(7 * th + 0.5 + 0.6 * np.sin(2 * th))
         + 0.0026 * body * (np.sin(3 * th + 40 * a) * np.cos(2 * th - 25 * a + 1.0) + 0.5 * np.sin(5 * th - 60 * a + 2.0)))
    return F

def _sd_xyz(a, th, rr):
    """pouch-local (axial a, angle th from up, radius rr) -> world, with sag of the mouth and the ground squash"""
    a = np.asarray(a, np.float64); th = np.asarray(th, np.float64); rr = np.asarray(rr, np.float64)
    up = np.cos(th) * rr * 0.88; sd = np.sin(th) * rr * 1.10
    up = up - 0.004 * np.clip(np.cos(th), 0, 1) ** 2 * np.exp(-((a - 0.05) / 0.025) ** 2)   # slumped top
    zb = -0.30 * np.maximum(0.0, a - 0.082)
    x = SD_O.x + SD_D.x * a + SD_S.x * sd
    y = SD_O.y + SD_D.y * a + SD_S.y * sd
    z = SD_ZA + up + zb
    zr = z - SD_ZG; k = 0.007
    z = SD_ZG + 0.5 * (zr + np.sqrt(zr * zr + k * k)) - 0.0005
    return np.stack([x, y, z], -1)

def _sd_seed_tex(seed, W=256, H=128):
    """two seed swatches: u 0..0.5 cream gourd seed, 0.5..1 striped seed; local X along, Y across"""
    u, v = grid(H, W)
    sw = (u >= 0.5).astype(np.float32)
    X = ((u % 0.5) / 0.5 - 0.5) / 0.92; Y = (v - 0.5) / 0.92
    hw = _sd_hw(X)
    de = (hw - np.abs(Y)) / np.maximum(hw, 0.05)            # 1 at the midline, 0 at the edge
    de = np.where(np.abs(X) < 0.5, de, -0.1)
    n = fn2(H, W, 3, 6, seed); n2 = fn2(H, W, 1.2, 1.2, seed + 1)
    # cream gourd seed: pale raised rim, thin groove inside it, faint long veins, dark hilum at the tip
    rim = sst(0.22, 0.08, de); groove = np.exp(-((de - 0.26) / 0.05) ** 2)
    c1 = colr(0.94 + 0.04 * n + 0.02 * n2, (0.83, 0.74, 0.54))
    c1 = lerp(c1, colr(1.0, (0.92, 0.86, 0.68)), rim * 0.7)
    c1 = lerp(c1, colr(1.0, (0.62, 0.52, 0.34)), groove * 0.55)
    c1 = lerp(c1, colr(1.0, (0.46, 0.36, 0.22)), sst(0.40, 0.48, X) * sst(0.25, 0.05, np.abs(Y)))
    c1 = lerp(c1, colr(1.0, (0.70, 0.62, 0.44)), np.clip(n2 - 1.6, 0, 1) * 0.6)
    h1 = 0.8 * rim - 0.6 * groove + 0.08 * n
    # striped seed: near-black with pale long stripes, broken
    sy = Y / np.maximum(hw, 0.05)
    st = sst(0.55, 0.85, np.cos(sy * math.pi * 3.5 + 0.4 * n) * 0.5 + 0.5 + 0.12 * n2)
    c2 = colr(0.9 + 0.08 * n2, (0.09, 0.085, 0.08))
    c2 = lerp(c2, colr(0.95 + 0.05 * n, (0.62, 0.60, 0.54)), st * 0.85)
    c2 = lerp(c2, colr(1.0, (0.35, 0.32, 0.28)), sst(0.36, 0.48, X) * 0.6)
    h2 = 0.25 * st + 0.1 * n
    col = lerp(c1, c2, sw)
    h = h1 * (1 - sw) + h2 * sw
    rough = np.where(sw > 0.5, 0.42 + 0.06 * n, 0.52 + 0.08 * n - 0.1 * rim)
    return col, h.astype(np.float32), np.clip(rough, 0.2, 0.9).astype(np.float32)

def _sd_hw(X):
    """half width (normalised) of the teardrop outline at X in [-0.5, 0.5]; widest toward -X, pointed at +X"""
    c = np.clip(2 * X, -1, 1)
    return 0.5 * np.sqrt(np.clip(1 - c * c, 0, 1)) ** 0.9 * (1 - 0.30 * (c + 1) / 2) / 0.86

def _sd_pouch_tex(seed, S=512):
    """leather: u = angle/2pi, v = profile parameter (outside 0..V_RIM, inside beyond)"""
    u, v = grid(S, S)
    th = u * 2 * math.pi
    Ls = [0.0]
    for j in range(1, len(SD_PROF)):
        Ls.append(Ls[-1] + math.hypot(SD_PROF[j][0] - SD_PROF[j - 1][0], SD_PROF[j][1] - SD_PROF[j - 1][1]))
    V = np.array(Ls) / Ls[-1]; A = np.array([p[0] for p in SD_PROF])
    a = np.interp(v, V, A)
    inner = v > V[SD_RIM]
    F = _sd_fold(th, a)
    Fn = F / 0.003
    n = fn2(S, S, 40, 40, seed); n2 = fn2(S, S, 1.3, 1.3, seed + 1); n3 = fn2(S, S, 6, 6, seed + 2)
    # outside: brown leather, darker in the creases, rubbed lighter on raised folds and the rim, dusty below
    base = (0.36, 0.215, 0.115)
    col = colr(0.9 + 0.07 * n + 0.03 * n3, base)
    col = lerp(col, colr(1.0, (0.18, 0.10, 0.055)), np.clip(-Fn, 0, 1) * 0.55)
    col = lerp(col, colr(1.0, (0.52, 0.37, 0.23)), np.clip(Fn - 0.3, 0, 1) * 0.45)
    down = np.clip(-np.cos(th), 0, 1)
    col = lerp(col, colr(1.0, (0.46, 0.40, 0.33)), down ** 3 * 0.4 * (0.6 + 0.4 * np.clip(n3, -1, 1)))
    col = lerp(col, colr(1.0, (0.50, 0.36, 0.22)), sst(0.88, 1.0, v / V[SD_RIM]) * 0.35 * (~inner))
    # side seam with whip-stitches (on the +side of the pouch)
    du = (u - 0.25 + 0.5) % 1.0 - 0.5
    seam_on = (a < 0.096) & (~inner) & (a > 0.006)
    seam = np.exp(-(du / 0.004) ** 2) * seam_on
    stitch = (np.abs(((a / 0.0065 + du / 0.01 * 0.6) % 1.0) - 0.5) < 0.2) * (np.abs(du) < 0.010) * seam_on
    col = lerp(col, colr(1.0, (0.12, 0.07, 0.04)), seam * 0.8)
    col = lerp(col, colr(0.9 + 0.1 * n, (0.55, 0.44, 0.30)), stitch * 0.9)
    h = 1.0 * Fn + 0.15 * n2 + 0.25 * n3 - 1.2 * seam + 0.6 * stitch
    rough = 0.58 + 0.06 * n - 0.10 * np.clip(Fn, 0, 1) + 0.15 * down ** 2
    # inside: suede, falling into darkness
    dep = np.clip((v - V[SD_RIM]) / (1 - V[SD_RIM]), 0, 1)
    ci = colr(0.9 + 0.1 * n2, (0.46, 0.33, 0.21)) * (1 - 0.88 * dep ** 0.55)[..., None]
    col = np.where(inner[..., None], ci, col)
    h = np.where(inner, 0.3 * n2, h)
    rough = np.where(inner, 0.92, rough)
    return col, h.astype(np.float32), np.clip(rough, 0.2, 1.0).astype(np.float32)

def _cr_open(pts, per=6):
    P = [Vector(p) for p in pts]; out = []
    P = [P[0] * 2 - P[1]] + P + [P[-1] * 2 - P[-2]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for s in range(per):
            t = s / per; t2 = t * t; t3 = t2 * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(P[-2])
    return out

def m_seeds():
    begin(9981); rng = np.random.default_rng(9981)
    pc, ph, pr = _sd_pouch_tex(9982)
    pouch_m = tmat("seed_pouch", pc, ph, 0.6, 0.0, 1.1, rmap=pr, double=True)
    sc, sh, sr = _sd_seed_tex(9983)
    seed_m = tmat("seed", sc, sh, 0.5, 0.0, 0.9, rmap=sr)
    cord_m = tmat("seed_cord", *T_rope((0.30, 0.20, 0.12), 9984, 128, 4, 2), rough=0.85, nstr=1.2)
    # ---- pouch shell (outside, rim, inside) as one revolved grid
    NA = 28
    Ls = [0.0]
    for j in range(1, len(SD_PROF)):
        Ls.append(Ls[-1] + math.hypot(SD_PROF[j][0] - SD_PROF[j - 1][0], SD_PROF[j][1] - SD_PROF[j - 1][1]))
    V = [l / Ls[-1] for l in Ls]
    verts, faces, fuv, rings = [], [], [], []
    for j, (a, r) in enumerate(SD_PROF):
        if r < 1e-6:
            rings.append([len(verts)] * (NA + 1)); verts.append(tuple(_sd_xyz(a, 0.0, 0.0))); continue
        th = np.arange(NA + 1) / NA * 2 * math.pi
        rr = r + _sd_fold(th, a) * (1.0 if j <= SD_RIM else 0.9)
        P = _sd_xyz(np.full_like(th, a), th, rr)
        idx = []
        for k in range(NA + 1):
            if k == NA:
                idx.append(idx[0]); continue
            idx.append(len(verts)); verts.append(tuple(P[k]))
        rings.append(idx)
    for j in range(len(SD_PROF) - 1):
        A_, B_ = rings[j], rings[j + 1]
        for k in range(NA):
            q = [A_[k], A_[k + 1], B_[k + 1], B_[k]]
            uvq = [(k / NA, V[j]), ((k + 1) / NA, V[j]), ((k + 1) / NA, V[j + 1]), (k / NA, V[j + 1])]
            if q[0] == q[1]:
                faces.append((q[0], q[2], q[3])); fuv.append([((k + 0.5) / NA, V[j]), uvq[2], uvq[3]])
            elif q[2] == q[3]:
                faces.append((q[0], q[1], q[2])); fuv.append([uvq[0], uvq[1], ((k + 0.5) / NA, V[j + 1])])
            else:
                faces.append(tuple(q)); fuv.append(uvq)
    pouch = mk(verts, faces, pouch_m, "pouch", True, fuv=fuv)
    # ---- drawstring cord round the neck, a knot on top, two tails on the ground ending in knots
    a_n = SD_NECK
    th = np.linspace(0, 2 * math.pi, 31)
    rr = SD_PROF[11][1] + 0.0021 + 0.0004 * np.cos(9 * th + 0.3)
    ring = [Vector(p) for p in _sd_xyz(np.full_like(th, a_n), th, rr)]
    tube(ring, 0.0016, cord_m, 5, "cord_ring", us=90.0, caps=(False, False))
    kth = 0.55
    kp = Vector(_sd_xyz(a_n, kth, SD_PROF[11][1] + 0.0045))
    bmh = bmesh.new(); bmesh.ops.create_icosphere(bmh, subdivisions=1, radius=1.0)
    me = bpy.data.meshes.new("knot"); bmh.to_mesh(me); bmh.free()
    ko = bpy.data.objects.new("knot", me); bpy.context.collection.objects.link(ko); me.materials.append(cord_m)
    ko.scale = (0.0042, 0.0036, 0.0034); ko.location = kp
    for p in me.polygons: p.use_smooth = True
    zg = SD_ZG + 0.0015
    def surf(a_, th_, lift=0.0021):
        r_ = float(np.interp(a_, [p[0] for p in SD_PROF[:SD_RIM + 1]], [p[1] for p in SD_PROF[:SD_RIM + 1]]))
        return Vector(_sd_xyz(a_, th_, r_ + float(_sd_fold(np.array(th_), np.array(a_))) + lift))
    # tail 1 drapes down the +side of the pouch and out over the ground; tail 2 goes over the top to the -side
    t1 = [kp] + [surf(a_, th_) for (a_, th_) in ((0.101, 0.95), (0.095, 1.35), (0.088, 1.75), (0.080, 2.10), (0.073, 2.45))]
    e1 = surf(0.068, 2.75); e1.z = zg
    t1 += [e1, e1 + SD_S * 0.010 - SD_D * 0.012, e1 + SD_S * 0.014 - SD_D * 0.030]
    t2 = [kp] + [surf(a_, th_) for (a_, th_) in ((0.101, 0.15), (0.096, -0.35), (0.090, -0.90), (0.084, -1.45), (0.078, -1.95), (0.073, -2.35))]
    e2 = surf(0.069, -2.7); e2.z = zg
    t2 += [e2, e2 - SD_S * 0.010 - SD_D * 0.010, e2 - SD_S * 0.012 - SD_D * 0.026]
    for tl in (t1, t2):
        for p in tl:
            p.z = max(p.z, zg)
    for nm, tl in (("tail1", t1), ("tail2", t2)):
        P = _cr_open(tl, 3)
        for q in P: q.z = max(q.z, zg)
        tube(P, lambda t: 0.0015 * (1.0 + 0.9 * sst(0.9, 0.97, t)) * (1 - 0.4 * sst(0.985, 1.0, t)), cord_m, 5, nm, us=90.0)
    # ---- seeds: rasterise the pouch top surface, then drop seeds one by one onto a height map
    X0, Y0, CS = -0.16, -0.13, 0.0012
    GX, GY = 260, 230
    hm = np.full((GX, GY), SD_ZG, np.float64)
    aa, tt = np.meshgrid(np.linspace(0.0, 0.127, 260), np.linspace(0, 2 * math.pi, 240), indexing="ij")
    r_o = np.interp(aa, [p[0] for p in SD_PROF[:SD_RIM + 1]], [p[1] for p in SD_PROF[:SD_RIM + 1]])
    PP = _sd_xyz(aa, tt, r_o + _sd_fold(tt, aa)).reshape(-1, 3)
    ix = ((PP[:, 0] - X0) / CS).astype(int); iy = ((PP[:, 1] - Y0) / CS).astype(int)
    ok = (ix >= 0) & (ix < GX) & (iy >= 0) & (iy < GY)
    pouch_top = np.full((GX, GY), SD_ZG, np.float64)
    np.maximum.at(pouch_top, (ix[ok], iy[ok]), PP[ok, 2])
    from scipy.ndimage import maximum_filter
    pouch_top = maximum_filter(pouch_top, size=3)
    hm = np.maximum(hm, pouch_top)
    M = SD_O + SD_D * 0.127; M.z = SD_ZG
    C = M + SD_D * 0.018
    seeds = []
    def outline(Ls_, Ws_, n=10):
        out = []
        for i in range(n):
            ph_ = 2 * math.pi * i / n
            X = 0.5 * math.copysign(abs(math.cos(ph_)) ** 0.9, math.cos(ph_))
            out.append((X, math.copysign(float(_sd_hw(np.array(X))), math.sin(ph_)) if abs(math.sin(ph_)) > 1e-6 else 0.0))
        return out
    OUT = outline(1, 1)
    def place(px, py, yaw, L_, W_, T_, kind, force_z=None):
        ca, sa = math.cos(yaw), math.sin(yaw)
        # footprint cells
        xs = np.linspace(-0.5, 0.5, 9); ys = np.linspace(-0.5, 0.5, 5)
        FX, FY = np.meshgrid(xs, ys, indexing="ij")
        inside = np.abs(FY) <= _sd_hw(FX) + 0.02
        wx = px + (FX * L_) * ca - (FY * W_) * sa; wy = py + (FX * L_) * sa + (FY * W_) * ca
        cx = ((wx - X0) / CS).astype(int); cy = ((wy - Y0) / CS).astype(int)
        if cx.min() < 0 or cy.min() < 0 or cx.max() >= GX or cy.max() >= GY:
            return None
        hh = hm[cx, cy]
        if force_z is None and (pouch_top[cx, cy][inside] > SD_ZG + 0.009).any():
            return None
        h_tip = hh[-2:, :].max(); h_tail = hh[:2, :].max(); h_l = hh[:, -2:].max(); h_r = hh[:, :2].max()
        pitch = max(-0.55, min(0.55, math.atan2(h_tip - h_tail, L_) * 0.9))
        roll = max(-0.55, min(0.55, math.atan2(h_l - h_r, W_) * 0.9))
        off_ = np.tan(pitch) * FX * L_ + np.tan(roll) * FY * W_
        base_z = (hh - off_)[inside].max() if force_z is None else force_z
        zc = base_z + T_ * 0.5 - 0.0003
        top = zc + T_ * 0.5 + np.tan(pitch) * FX * L_ + np.tan(roll) * FY * W_
        hm[cx[inside], cy[inside]] = np.maximum(hm[cx[inside], cy[inside]], top[inside])
        seeds.append((px, py, zc, yaw, pitch, roll, L_, W_, T_, kind))
        return zc
    # a few seeds still in the mouth, lying on the lower lip and sliding out
    for k, (aa_, off, yaw_off) in enumerate(((0.112, -0.004, 0.2), (0.118, 0.006, -0.35), (0.124, -0.001, 0.05))):
        P = _sd_xyz(aa_, math.pi, np.interp(aa_, [0.100, 0.111, 0.120, 0.1262], [0.0100, 0.0140, 0.0195, 0.0240]))
        px = P[0] + SD_S.x * off; py = P[1] + SD_S.y * off
        yaw = math.atan2(SD_D.y, SD_D.x) + yaw_off
        place(px, py, yaw, 0.021, 0.0125, 0.0034, 0, force_z=P[2] + 0.0006)
    tries = 0
    target = 44
    while len(seeds) < target and tries < 6000:
        tries += 1
        if rng.random() < 0.7:
            dd = rng.normal(0.0, 0.017); ss = rng.normal(0.0, 0.021)
        else:
            dd = rng.normal(0.0, 0.030); ss = rng.normal(0.0, 0.050)
        p = C + SD_D * dd + SD_S * ss
        kind = 0 if rng.random() < 0.72 else 1
        if kind == 0:
            L_ = rng.uniform(0.019, 0.023); W_ = L_ * rng.uniform(0.56, 0.62); T_ = rng.uniform(0.0030, 0.0038)
        else:
            L_ = rng.uniform(0.016, 0.019); W_ = L_ * rng.uniform(0.48, 0.54); T_ = rng.uniform(0.0050, 0.0058)
        dist = math.hypot(p.x - C.x, p.y - C.y)
        cap = SD_ZG + 0.013 - 0.22 * dist
        yaw = rng.uniform(0, 2 * math.pi)
        saved = hm.copy()
        zc = place(p.x, p.y, yaw, L_, W_, T_, kind)
        if zc is None:
            continue
        if zc - T_ * 0.5 > max(cap, SD_ZG + 0.0005) + 0.0006:
            hm[:] = saved; seeds.pop(); continue
    print("SEEDS placed", len(seeds), "tries", tries)
    # ---- seed meshes: lens of a teardrop outline (10 points) + centre top/bottom, planar UV into the swatch
    for (px, py, zc, yaw, pitch, roll, L_, W_, T_, kind) in seeds:
        vs = [(x * L_, y * W_, 0.0) for (x, y) in OUT]
        ctr = 0.06
        vs += [(-ctr * L_, 0.0, T_ * 0.5), (-ctr * L_, 0.0, -T_ * 0.5)]
        n = len(OUT); fs = []; fu = []
        def uv(i):
            if i < n:
                x, y = OUT[i]
            else:
                x, y = -ctr, 0.0
            return (kind * 0.5 + (0.5 + x * 0.92) * 0.5, 0.5 + y * 0.92)
        for i in range(n):
            j = (i + 1) % n
            fs.append((i, j, n)); fu.append([uv(i), uv(j), uv(n)])
            fs.append((j, i, n + 1)); fu.append([uv(j), uv(i), uv(n + 1)])
        o = mk(vs, fs, seed_m, "seed", True, fuv=fu)
        R = Matrix.Rotation(yaw, 4, "Z") @ Matrix.Rotation(-pitch, 4, "Y") @ Matrix.Rotation(roll, 4, "X")
        o.data.transform(R)
        o.location = (px, py, zc)
    finish("seeds", fit=((-0.111, -0.083, -0.019), (0.115, 0.097, 0.052)))

BUILDERS = [m_meat_raw, m_meat_cooked, m_fish_cooked, m_shark_raw, m_shark_cooked, m_jerky, m_soup_bowl, m_berries, m_herbs, m_seeds]
