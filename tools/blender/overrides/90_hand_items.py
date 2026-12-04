import sys, runpy, math, random
L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
globals().update({k: v for k, v in L.items() if not k.startswith("__")})
"""Hand-held items group: the always-visible first-person arm (fp_arm) and the held / inventory items
bow, arrow, rod, map, note_scroll, bandage, flippers, air_tank, dive_lamp, cup, cup_fresh, cup_salt.
Every builder exports the same .glb name, origin, up axis (+Z), forward (+Y) and bounding box (within
~10%) as the base builder it replaces, because scripts/player.gd places them blindly:
  * fp_arm: grip axis = +Z through the origin (FP_GRIP), forearm toward FP_FORE; tool handles pass
    through the fist, so the fist hugs a 21 mm handle centred on the Z axis.
  * tools (rod, dive_lamp): handle along +Y, the fist grips at y = +0.1 (rod: y = +0.35).
  * bow: riser at (0, 0.18, 0) runs through the fist along Z, string at y = 0 toward the eye.
  * other items rest on the fist at 0.5 scale; arrow also flies point-first along +Y.
Skin of the arm is a high-res sculpt (voxel-remeshed union of anatomical volumes + phalanx tubes)
decimated to a game mesh and baked (normal, AO, 3D procedural colour) in Cycles. Other surfaces are
painted in numpy onto explicit UV layouts. Helpers are copied from overrides/40_stations.py,
overrides/10_land_animals.py and overrides/80_debris_materials.py (not imported: importing an override
module would re-run its builders)."""
import os
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, noise
import numpy as np

# ====================================================================== numpy texture painting
TS = 512
_TEXC = {}

def _tc(key, fn):
    if key not in _TEXC:
        _TEXC[key] = fn()
    return _TEXC[key]

def grid(H, W=None):
    """u (columns) and v (rows) in [0, 1); row 0 is v = 0 (bottom of the Blender image)."""
    W = H if W is None else W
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

def _img2(name, arr, noncolor=False, alpha=None):
    arr = np.asarray(arr, np.float32)
    if arr.ndim == 2:
        arr = np.repeat(arr[..., None], 3, 2)
    H, W = arr.shape[:2]
    img = bpy.data.images.new(name, W, H, alpha=alpha is not None)
    if noncolor:
        img.colorspace_settings.name = "Non-Color"
    rgba = np.ones((H, W, 4), np.float32)
    rgba[:, :, :3] = np.clip(arr[:, :, :3], 0, 1)
    if alpha is not None:
        rgba[:, :, 3] = np.clip(alpha, 0, 1)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img

def h2n(h, strength):
    hn = (h - h.mean()) / (h.std() + 1e-6)
    gx = (np.roll(hn, -1, 1) - np.roll(hn, 1, 1)) * strength * 0.25
    gy = (np.roll(hn, -1, 0) - np.roll(hn, 1, 0)) * strength * 0.25
    n = np.dstack([-gx, -gy, np.ones_like(hn)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return n * 0.5 + 0.5

def tmat(name, rgb, h=None, rough=0.8, metal=0.0, nstr=1.0, rmap=None, mmap=None, double=False,
         nrm=None, emit=None, estr=1.0, alpha=None, blend=False):
    """Material from painted maps: colour, normal (from height h or a ready normal image), optional
    roughness/metal maps (packed G/B), emission colour, constant alpha (glTF BLEND)."""
    name = "hi_" + name
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = _img2(name + "_tex", rgb)
    nt.links.new(t.outputs["Color"], bs.inputs["Base Color"])
    nmap = nrm if nrm is not None else (h2n(h, nstr) if (h is not None and nstr > 0) else None)
    if nmap is not None:
        tq = nt.nodes.new("ShaderNodeTexImage"); tq.image = _img2(name + "_nrm", nmap, True)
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
    if emit is not None:
        if isinstance(emit, np.ndarray):
            te = nt.nodes.new("ShaderNodeTexImage"); te.image = _img2(name + "_emi", emit)
            nt.links.new(te.outputs["Color"], bs.inputs["Emission Color"])
        else:
            bs.inputs["Emission Color"].default_value = (*emit, 1)
        bs.inputs["Emission Strength"].default_value = estr
    if alpha is not None:
        bs.inputs["Alpha"].default_value = alpha
        try:
            m.surface_render_method = "BLENDED"
        except Exception:
            pass
        try:
            m.blend_method = "BLEND"
        except Exception:
            pass
    m.use_backface_culling = not double
    return m

def plain(name, c, rough=0.6, metal=0.0, var=0.05, seed=3, S=64, **kw):
    n = fn2(S, S, 6, 6, seed)
    return tmat(name, colr(1 + var * n, c), None, rough, metal, **kw)

# ---------------------------------------------------------------- shared texture recipes

def T_wood(base, seed, weather=0.3, rings=10.0, knots=2, cracks=4, S=TS):
    """Wood, grain along u."""
    rng = np.random.default_rng(seed)
    u, v = grid(S)
    fib = fn2(S, S, 1.4, 80, seed)
    warp = fn2(S, S, 50, 240, seed + 1)
    big = fn2(S, S, 110, 160, seed + 2)
    ring = np.sin((v * rings + warp * 0.32 + 0.06 * fn2(S, S, 8, 50, seed + 3)) * 2 * math.pi) * 0.5 + 0.5
    lines = ring ** 6
    h = 0.45 * fib - 0.7 * lines
    val = 0.88 + 0.06 * fib - 0.2 * lines + 0.05 * big
    for _ in range(knots):
        cu, cv = rng.random(), rng.random()
        du = np.minimum(abs(u - cu), 1 - abs(u - cu)); dv = np.minimum(abs(v - cv), 1 - abs(v - cv))
        d = np.sqrt((du / 2.4) ** 2 + dv ** 2) * S
        k = np.exp(-(d / 6.0) ** 2)
        val -= 0.45 * k; h -= 1.5 * k
        val -= 0.08 * np.exp(-(d / 20.0) ** 2) * (np.sin(d * 0.7) * 0.5 + 0.5)
    for _ in range(cracks):
        cv = rng.random(); cu = rng.random(); ln = rng.uniform(0.15, 0.45)
        du = (u - cu) % 1.0
        on = (du < ln) * np.sin(np.clip(du / ln, 0, 1) * math.pi)
        dv = np.minimum(abs(v - cv), 1 - abs(v - cv)) * S
        c = np.exp(-(dv / 0.9) ** 2) * on
        val -= 0.45 * c; h -= 2.5 * c
    val = np.clip(val, 0.2, 1.2)
    col = colr(val, base)
    lum = col.mean(-1, keepdims=True)
    grey = np.concatenate([lum * 1.04, lum * 1.03, lum * 1.0], -1) + 0.06
    col = lerp(col, grey, np.clip(weather + 0.22 * big, 0, 1)[..., None])
    return col, h

def T_rope(base, seed, S=256, twists=3, strands=3):
    u, v = grid(S)
    ph = (u * twists + v * strands) * 2 * math.pi
    s = np.sin(ph) * 0.5 + 0.5
    groove = (1 - s) ** 4
    fib = fn2(S, S, 1.5, 6, seed)
    big = fn2(S, S, 60, 60, seed + 1)
    val = 0.88 - 0.4 * groove + 0.07 * fib + 0.05 * big
    h = s * 1.2 + 0.25 * fib
    return colr(val, base), h

def T_flat(base, seed, S=256, var=0.06, fine=0.04):
    n = fn2(S, S, 30, 30, seed); n2 = fn2(S, S, 3, 3, seed + 1)
    return colr(1.0 + var * n + fine * n2, base), 0.5 * n2 + 0.3 * n

def T_cloth(S, base, seed, weave=1.0, wrinkle=1.0, dirt=1.0, period=2):
    """Plain-weave linen: fine weave + slubs + soft wrinkles + slight dirt. Returns rgb, height."""
    x = np.arange(S)[None, :]; y = np.arange(S)[:, None]
    if period == 1:
        w = ((x + y) % 2).astype(np.float32) * np.ones((S, S), np.float32)
    else:
        wx = np.sin(x * math.pi / period) * 0.5 + 0.5
        wy = np.sin(y * math.pi / period) * 0.5 + 0.5
        w = wx * wy + (1 - wx) * (1 - wy)
    slub = fn2(S, S, 0.7, 30, seed + 5) * 0.5 + fn2(S, S, 30, 0.7, seed + 6) * 0.5
    wr = fn2(S, S, 40, 3, seed) + 0.6 * fn2(S, S, 6, 40, seed + 1)
    big = fn2(S, S, 60, 60, seed + 2)
    dm = np.clip(fn2(S, S, 25, 25, seed + 3) - 0.8, 0, 1) * dirt
    shade = 1 - 0.06 * weave * w + 0.03 * slub + 0.025 * wrinkle * np.tanh(wr) + 0.03 * big - 0.06 * dm
    rgb = np.array(base, np.float32) * shade[..., None]
    rgb = lerp(rgb, np.array((0.45, 0.37, 0.27), np.float32) * shade[..., None], dm * 0.35)
    return rgb, 0.5 * w * weave + 0.25 * slub + 0.7 * wrinkle * np.tanh(wr)

# ---------------------------------------------------------------- material cache (per build)
_MC = {}
_R = random.Random(0)

def begin(seed=0):
    reset()
    _MC.clear()
    _R.seed(seed)

def cached(key, fn):
    m = _MC.get(key)
    if m is None:
        m = fn(); _MC[key] = m
    return m

# ====================================================================== geometry helpers

def mk(verts, faces, mats, name="mesh", smooth=True, fuv=None, fmi=None, us=1.0, grain=None, recalc=False):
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
        for p in me.polygons:
            p.material_index = fmi[p.index]
    for p in me.polygons:
        p.use_smooth = smooth
    me.uv_layers.new(name="UVMap")
    if fuv is not None:
        uvl = me.uv_layers.active.data
        for p in me.polygons:
            for k, li in enumerate(p.loop_indices):
                uvl[li].uv = fuv[p.index][k]
    else:
        uv_box(o, us, grain)
    if recalc:
        recalc_normals(o)
    return o

def recalc_normals(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data); bm.free()

def uv_box(o, s=1.0, grain=None, off=None):
    me = o.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    uvl = me.uv_layers.active.data
    if grain is None:
        d = [max(v.co[i] for v in me.vertices) - min(v.co[i] for v in me.vertices) for i in range(3)]
        grain = max(range(3), key=lambda i: d[i])
    if off is None:
        off = (_R.random() * 7.0, _R.random() * 7.0)
    for p in me.polygons:
        n = p.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        oth = [i for i in range(3) if i != ax]
        if grain in oth:
            a = grain; b = oth[0] if oth[1] == grain else oth[1]
        else:
            a, b = oth
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uvl[li].uv = (co[a] * s + off[0], co[b] * s + off[1])

def wn(o, weight=50):
    for p in o.data.polygons:
        p.use_smooth = True
    w = o.modifiers.new("wn", "WEIGHTED_NORMAL"); w.keep_sharp = True; w.weight = weight
    return o

def bx(size, loc=(0, 0, 0), rot=(0, 0, 0), m=None, bev=0.006, seg=2, name="bx", s=1.0, grain=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    o.location = loc; o.rotation_euler = rot
    if m is not None:
        me.materials.append(m)
    uv_box(o, s, grain)
    if bev > 0:
        b = o.modifiers.new("bev", "BEVEL"); b.width = min(bev, min(size) * 0.45); b.segments = seg
        b.limit_method = "ANGLE"
    wn(o)
    return o

def frames_of(pts, up0=None):
    """Parallel-transport frames (a, b) along a polyline."""
    N = len(pts)
    T = [(pts[min(i + 1, N - 1)] - pts[max(i - 1, 0)]).normalized() for i in range(N)]
    up = Vector(up0) if up0 is not None else (Vector((0, 0, 1)) if abs(T[0].z) < 0.9 else Vector((1, 0, 0)))
    nn = (up - T[0] * up.dot(T[0])).normalized()
    out = []
    for i in range(N):
        if i > 0:
            q = T[i - 1].rotation_difference(T[i])
            nn = (q @ nn); nn = (nn - T[i] * nn.dot(T[i])).normalized()
        out.append((nn.copy(), T[i].cross(nn).normalized(), T[i]))
    return out

def tube(pts, r, m, n=8, name="tube", rfn=None, caps=True, us=None, vs=1.0, mats=None, mfn=None,
         smooth=True, cap_m=None, up0=None, uoff=None):
    """Sweep a circle along pts with parallel-transport frames. u = length, v = around."""
    pts = [Vector(p) for p in pts]
    N = len(pts)
    frames = frames_of(pts, up0)
    Ls = [0.0]
    for i in range(1, N):
        Ls.append(Ls[-1] + (pts[i] - pts[i - 1]).length)
    tot = max(Ls[-1], 1e-6)
    if us is None:
        r_ = r(0.0) if callable(r) else r
        us = 1.0 / max(r_ * 12.0, 0.02)
    voff = _R.random()
    uoff = _R.random() * 5 if uoff is None else uoff
    verts, faces, fuv, fmi = [], [], [], []
    for i in range(N):
        t = Ls[i] / tot
        a, b, _ = frames[i]
        rr0 = r(t) if callable(r) else r
        for k in range(n):
            th = 2 * math.pi * k / n
            rr = rr0 * (rfn(t, th) if rfn else 1.0)
            verts.append(pts[i] + (a * math.cos(th) + b * math.sin(th)) * rr)
    for i in range(N - 1):
        mi = mfn((Ls[i] + Ls[i + 1]) * 0.5 / tot) if mfn else 0
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((i * n + k, i * n + k2, (i + 1) * n + k2, (i + 1) * n + k))
            u0, u1 = Ls[i] * us + uoff, Ls[i + 1] * us + uoff
            v0, v1 = k / n * vs + voff, (k + 1) / n * vs + voff
            fuv.append(((u0, v0), (u0, v1), (u1, v1), (u1, v0)))
            fmi.append(mi)
    if caps:
        for (i, rev) in ((0, True), (N - 1, False)):
            f = [i * n + k for k in range(n)]
            if rev:
                f = f[::-1]
            faces.append(tuple(f))
            a, b, _ = frames[i]
            cu = []
            for vi in f:
                dlt = verts[vi] - pts[i]
                cu.append((dlt.dot(a) * 4 + 0.5, dlt.dot(b) * 4 + 0.5))
            fuv.append(tuple(cu))
            fmi.append(cap_m if cap_m is not None else (mfn(-1.0 if i == 0 else 2.0) if mfn else 0))
    ml = mats if mats else [m]
    return mk(verts, faces, ml, name, smooth, fuv=fuv, fmi=fmi)

def lathe(prof, n, mats, name="lathe", smooth=True, us=1.0, vs=1.0, fmi_fn=None, rfn=None, phase=0.0, uv_unit=False):
    """Revolve (r, z) profile around Z (bottom->top = outside on the right)."""
    if not isinstance(mats, (list, tuple)):
        mats = [mats]
    Ls = [0.0]
    for j in range(1, len(prof)):
        Ls.append(Ls[-1] + math.hypot(prof[j][0] - prof[j - 1][0], prof[j][1] - prof[j - 1][1]))
    tot = max(Ls[-1], 1e-6)
    verts, faces, fuv, fmi, rings = [], [], [], [], []
    for j, (r, z) in enumerate(prof):
        if r < 1e-6:
            rings.append([len(verts)]); verts.append((0, 0, z)); continue
        idx = []
        for k in range(n):
            a = 2 * math.pi * k / n + phase
            rr = r * (rfn(j, k, a) if rfn else 1.0)
            idx.append(len(verts)); verts.append((math.cos(a) * rr, math.sin(a) * rr, z))
        rings.append(idx)
    circ = 2 * math.pi * max(p[0] for p in prof)
    def UV(j, k):
        if uv_unit:
            return (k / n, Ls[j] / tot)
        return (k / n * circ * vs, Ls[j] * us)
    for j in range(len(prof) - 1):
        A, B = rings[j], rings[j + 1]
        mi = fmi_fn(j) if fmi_fn else 0
        for k in range(n):
            k2 = k + 1
            kk2 = k2 % n
            if len(A) == 1 and len(B) == 1:
                continue
            if len(A) == 1:
                faces.append((A[0], B[kk2], B[k])); fuv.append((UV(j, k + 0.5), UV(j + 1, k2), UV(j + 1, k)))
            elif len(B) == 1:
                faces.append((A[k], A[kk2], B[0])); fuv.append((UV(j, k), UV(j, k2), UV(j + 1, k + 0.5)))
            else:
                faces.append((A[k], A[kk2], B[kk2], B[k])); fuv.append((UV(j, k), UV(j, k2), UV(j + 1, k2), UV(j + 1, k)))
            fmi.append(mi)
    return mk(verts, faces, mats, name, smooth, fuv=fuv, fmi=fmi)

def helix(p0, p1, r, turns, thick, m, n=5, seg=10, name="lash", phase=0.0, rjit=0.0, rfun=None):
    """Cord wrapped around the axis p0->p1 (radius r, or rfun(t))."""
    p0, p1 = Vector(p0), Vector(p1)
    d = (p1 - p0); dn = d.normalized()
    up = Vector((0, 0, 1)) if abs(dn.z) < 0.9 else Vector((1, 0, 0))
    a = dn.cross(up).normalized(); b = dn.cross(a).normalized()
    pts = []
    tot = int(turns * seg)
    for i in range(tot + 1):
        t = i / tot
        th = t * turns * 2 * math.pi + phase
        rr = (rfun(t) if rfun else r) * (1 + rjit * math.sin(th * 3.7))
        pts.append(p0 + d * t + (a * math.cos(th) + b * math.sin(th)) * rr)
    return tube(pts, thick, m, n, name)

def blade(pts_fn, segs, cols, m, name="blade", thick=0.0, mats=None, fmi_fn=None, smooth=True):
    """Ribbon surface: pts_fn(t, s) -> Vector, t in [0,1] along, s in [-1,1] across. UV u = t, v = (s+1)/2."""
    vs, fs, fuv, fmi = [], [], [], []
    for i in range(segs + 1):
        for j in range(cols + 1):
            vs.append(pts_fn(i / segs, -1 + 2 * j / cols))
    W = cols + 1
    for i in range(segs):
        for j in range(cols):
            a = i * W + j
            fs.append((a, a + 1, a + W + 1, a + W))
            fuv.append(((i / segs, j / cols), (i / segs, (j + 1) / cols), ((i + 1) / segs, (j + 1) / cols), ((i + 1) / segs, j / cols)))
            fmi.append(fmi_fn(i, j) if fmi_fn else 0)
    o = mk(vs, fs, mats if mats else m, name, smooth, fuv=fuv, fmi=fmi)
    if thick > 0:
        sd = o.modifiers.new("sd", "SOLIDIFY"); sd.thickness = thick; sd.offset = 0
    return o

def rockm(r, loc, scale=(1, 1, 1), m=None, seed=0, sub=2, amp=0.22, freq=1.6, rot=(0, 0, 0), name="rock", s=2.0, sharp=False):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
    off = Vector((seed * 3.17, seed * 1.31, seed * 2.53))
    for v in bm.verts:
        p = v.co.copy()
        nv = noise.noise(p * freq + off) + 0.45 * noise.noise(p * freq * 2.4 + off * 1.7)
        p *= (1 + amp * nv)
        v.co = Vector((p.x * scale[0], p.y * scale[1], p.z * scale[2])) * r
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    o.location = loc; o.rotation_euler = rot
    if m is not None:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = not sharp
    uv_box(o, s, None)
    return o

def apply_mods(o):
    bpy.context.view_layer.objects.active = o
    for md in list(o.modifiers):
        bpy.ops.object.modifier_apply(modifier=md.name)

def bake_xf(o):
    """Apply the object transform into the mesh."""
    o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
    return o

def tris_report(name):
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    dg = bpy.context.evaluated_depsgraph_get()
    t = 0
    for o in objs:
        e = o.evaluated_get(dg); me = e.to_mesh()
        me.calc_loop_triangles(); t += len(me.loop_triangles)
        e.to_mesh_clear()
    print("TRIS", name, t)
    return t

def finish(name, origin=None):
    tris_report(name)
    everything_joined(name, origin)
    export(name)

def place_m(o, M):
    o.data.transform(M); o.data.update()
    return o


# ====================================================================== FIRST-PERSON ARM
# Canonical frame used while sculpting: handle along +Z through the origin, palm on the +X side of the
# handle (back of the hand faces +X), fingers wrap from the front-right (+Y) around the left (-X), the
# forearm leaves along F0 (back and down). At the end everything is turned about Z by ARM_YAW so the
# forearm matches FP_FORE in player.gd (Godot (0.254, -0.516, 0.819) = Blender (0.254, -0.819, -0.516)).
RH = 0.021                                   # handle radius the fist closes around
F0 = Vector((0.0, -0.857, -0.516)).normalized()
XD = Vector((1.0, 0.0, 0.0))                 # dorsal (back of the hand)
RR = F0.cross(XD).normalized()               # radial (thumb side): up and back
ARM_YAW = math.atan2(0.254, 0.819)
WRIST = Vector((0.031, -0.046, -0.043))
# M16 in-game check: the sculpted fist is ~2 cm shorter than the base mitten, so its top (index finger + thumb)
# sat ~1 cm lower on the grip axis. player.gd rests every small held item (cups, bowls, jerky, clay, ...) at a
# fixed y = 0.06 on top of the fist, so they all floated ~1 cm above it. Sliding the whole arm up the grip axis
# restores the base fist-top height (~0.057) without changing the axis or the forearm direction.
FP_LIFT = 0.010

def _sgnpow(x, e):
    return math.copysign(abs(x) ** e, x)

def _catmull_rows(rows, seg):
    P = np.asarray(rows, np.float64)
    out = []
    for i in range(len(P) - 1):
        p0 = P[i - 1] if i > 0 else 2 * P[i] - P[i + 1]
        p1, p2 = P[i], P[i + 1]
        p3 = P[i + 2] if i + 2 < len(P) else 2 * P[i + 1] - P[i]
        for k in range(seg):
            t = k / seg
            out.append(0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-1])
    return np.array(out)

def loft_frames(rows, n=24, seg=3, m=None, name="loft", cap0=True, cap1=True, ringfn=None):
    """Loft with explicit frames. rows: (c(3), w(3), t(3), a, bt, bb, ex). Ring: superellipse,
    a along w, bt toward +t, bb toward -t. ringfn(j, i, x, y) -> (x, y) may sculpt the ring."""
    R = [list(c) + list(w) + list(t) + [a, bt, bb, ex] for (c, w, t, a, bt, bb, ex) in rows]
    P = _catmull_rows(R, seg)
    verts, faces = [], []
    for j, row in enumerate(P):
        c = Vector(row[0:3]); w = Vector(row[3:6]); t = Vector(row[6:9])
        tan = (Vector(P[min(j + 1, len(P) - 1)][0:3]) - Vector(P[max(j - 1, 0)][0:3])).normalized()
        w = (w - tan * w.dot(tan)).normalized()
        t = (t - tan * t.dot(tan) - w * t.dot(w)).normalized()
        a, bt, bb, ex = row[9:13]
        e = 2.0 / ex
        for i in range(n):
            ang = 2 * math.pi * i / n
            x = _sgnpow(math.cos(ang), e) * a
            y = _sgnpow(math.sin(ang), e) * (bt if math.sin(ang) >= 0 else bb)
            if ringfn:
                x, y = ringfn(j / (len(P) - 1), ang, x, y)
            verts.append(c + w * x + t * y)
    N = len(P)
    for j in range(N - 1):
        for i in range(n):
            i2 = (i + 1) % n
            faces.append((j * n + i, j * n + i2, (j + 1) * n + i2, (j + 1) * n + i))
    for (cap, j) in ((cap0, 0), (cap1, N - 1)):
        if not cap:
            continue
        ring = list(range(j * n, j * n + n))
        ctr = sum((verts[k] for k in ring), Vector()) / n
        verts.append(ctr); ci = len(verts) - 1
        for i in range(n):
            faces.append((ring[i], ring[(i + 1) % n], ci))
    o = mk(verts, faces, m, name, True)
    recalc_normals(o)
    return o

def ellip(c, axes, radii, m=None, n=16, rings=10, name="ell"):
    """Ellipsoid with arbitrary orthonormal axes (3 vectors) and radii."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=n, v_segments=rings, radius=1.0)
    A = [Vector(a).normalized() for a in axes]
    for v in bm.verts:
        p = v.co
        v.co = Vector(c) + A[0] * p.x * radii[0] + A[1] * p.y * radii[1] + A[2] * p.z * radii[2]
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    if m is not None:
        me.materials.append(m)
    recalc_normals(o)
    return o

def _basis_from(a):
    a = Vector(a).normalized()
    up = Vector((0, 0, 1)) if abs(a.z) < 0.9 else Vector((1, 0, 0))
    b = a.cross(up).normalized(); c = a.cross(b).normalized()
    return a, b, c

# ---------------------------------------------------------------- digits
# (name, z of the wrap plane, MCP angle deg, MCP radius, phalanx lengths, half-width, tip z drift)
FINGERS = [("index", 0.0313, 36.0, 0.0405, (0.041, 0.025, 0.021), 0.0092, -0.0015),
           ("middle", 0.0104, 41.0, 0.0418, (0.045, 0.028, 0.022), 0.0096, -0.0006),
           ("ring", -0.0100, 47.0, 0.0405, (0.042, 0.027, 0.021), 0.0090, 0.0008),
           ("pinky", -0.0285, 55.0, 0.0385, (0.034, 0.020, 0.018), 0.0079, 0.0020)]

def finger_joints(z, a_mcp, R_mcp, lens, w, dz):
    """Joint centres MCP, PIP, DIP, TIP wrapping the handle; phalanx chords just clear the handle."""
    pt = 0.86 * w
    need = [math.sqrt((RH + pt) ** 2 + (L / 2) ** 2) for L in lens]
    radii = [R_mcp, max(need[0], need[1]) + 0.0012, max(need[1], need[2]) + 0.0006, need[2] - 0.0012]
    ang = math.radians(a_mcp)
    pts = [Vector((math.cos(ang) * radii[0], math.sin(ang) * radii[0], z))]
    for k, L in enumerate(lens):
        r1, r2 = radii[k], radii[k + 1]
        c = max(-1.0, min(1.0, (r1 * r1 + r2 * r2 - L * L) / (2 * r1 * r2)))
        ang += math.acos(c)
        pts.append(Vector((math.cos(ang) * r2, math.sin(ang) * r2, z + dz * (k + 1) / 3)))
    return pts

def _fillet_path(J, d=0.35, steps=4):
    """Polyline through joints with each interior corner rounded by a quadratic bezier."""
    out = [J[0]]
    for i in range(1, len(J) - 1):
        a, b, c = J[i - 1], J[i], J[i + 1]
        la, lc = (b - a).length, (c - b).length
        p0 = b + (a - b).normalized() * la * d * 0.5
        p2 = b + (c - b).normalized() * lc * d * 0.5
        for k in range(steps + 1):
            t = k / steps
            out.append(p0 * (1 - t) ** 2 + b * 2 * t * (1 - t) + p2 * t * t)
    out.append(J[-1])
    # resample at ~2 mm
    dense = []
    for i in range(len(out) - 1):
        L = (out[i + 1] - out[i]).length
        n = max(1, int(L / 0.0031))
        for k in range(n):
            dense.append(out[i].lerp(out[i + 1], k / n))
    dense.append(out[-1])
    return dense

def digit_mesh(J, w, m, name, lat_hint, n=9, start_back=0.006, prof=None, flat_in=0.9, flat_out=0.82, nail=None):
    """Finger/thumb tube along joints J (MCP..TIP). Cross-section: half-width r laterally (along lat_hint),
    dorsal (outer) half-thickness r*flat_out, palmar r*flat_in. Rounded tip. Returns (obj, sampler)
    where sampler(s, ang) gives a surface point (for nails)."""
    J = [Vector(p) for p in J]
    J0 = J[0] - (J[1] - J[0]).normalized() * start_back
    path = _fillet_path([J0] + J[1:])
    S = [0.0]
    for i in range(1, len(path)):
        S.append(S[-1] + (path[i] - path[i - 1]).length)
    tot = S[-1]
    # joint arc positions (closest path sample to each joint)
    sj = [min(range(len(path)), key=lambda k: (path[k] - jj).length) for jj in J]
    sj = [S[k] for k in sj]
    prof = prof or [(0.0, 1.12), (sj[0], 1.1), ((sj[0] + sj[1]) / 2, 0.95), (sj[1], 1.03), ((sj[1] + sj[2]) / 2, 0.9),
                    (sj[2], 0.93), ((sj[2] + tot) / 2, 0.92), (tot - w * 0.9, 0.86)]
    xs = [p[0] for p in prof]; ys = [p[1] for p in prof]
    rc = w * 0.86
    def rad(s):
        if s > tot - rc:
            q = (s - (tot - rc)) / rc
            return w * float(np.interp(tot - rc, xs, ys)) * math.sqrt(max(0.0, 1 - q * q)) / 0.86 * 0.86
        return w * float(np.interp(s, xs, ys))
    latf = lat_hint if callable(lat_hint) else (lambda p, v=Vector(lat_hint): v)
    verts, faces = [], []
    frames = []
    for i, p in enumerate(path):
        T = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        lat0 = latf(p)
        Lz = (lat0 - T * lat0.dot(T)).normalized()
        Nn = T.cross(Lz).normalized()
        frames.append((T, Lz, Nn))
    # make Nn point away from the handle axis (outer = dorsal side of a curled digit)
    sgn = 1.0
    mid = len(path) // 2
    radial = Vector((path[mid].x, path[mid].y, 0.0))
    if frames[mid][2].dot(radial) < 0:
        sgn = -1.0
    rings = []
    for i, p in enumerate(path):
        T, Lz, Nn = frames[i]
        Nn = Nn * sgn
        r = max(rad(S[i]), w * 0.08)
        ring = []
        for k in range(n):
            a = 2 * math.pi * k / n
            x = _sgnpow(math.cos(a), 2 / 2.3) * r
            y = _sgnpow(math.sin(a), 2 / 2.2) * r * (flat_out if math.sin(a) >= 0 else flat_in)
            ring.append(len(verts)); verts.append(p + Lz * x + Nn * y)
        rings.append(ring)
    for i in range(len(rings) - 1):
        A, B = rings[i], rings[i + 1]
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((A[k], A[k2], B[k2], B[k]))
    tip = path[-1] + frames[-1][0] * w * 0.05
    verts.append(tip); ti = len(verts) - 1
    for k in range(n):
        faces.append((rings[-1][k], rings[-1][(k + 1) % n], ti))
    verts.append(path[0]); bi = len(verts) - 1
    for k in range(n):
        faces.append((rings[0][(k + 1) % n], rings[0][k], bi))
    o = mk(verts, faces, m, name, True)
    recalc_normals(o)
    def sampler(s, ang, off=0.0, rfloor=0.0):
        s = max(0.0, min(tot, s))
        i = int(np.searchsorted(S, s)); i = max(1, min(len(S) - 1, i))
        f = (s - S[i - 1]) / max(S[i] - S[i - 1], 1e-9)
        p = path[i - 1].lerp(path[i], f)
        T, Lz, Nn = frames[i]
        Nn = Nn * sgn
        r = max(rad(s), w * 0.08, rfloor)
        x = _sgnpow(math.cos(ang), 2 / 2.3) * r
        y = _sgnpow(math.sin(ang), 2 / 2.2) * r * (flat_out if math.sin(ang) >= 0 else flat_in)
        nrm = (Lz * math.cos(ang) + Nn * math.sin(ang)).normalized()
        return p + Lz * x + Nn * y + nrm * off, nrm, T
    return o, sampler, tot, sj

def nail_mesh(sampler, tot, length, half_ang, m, name="nail", lift=0.00045, nu=5, nv=4, w=0.009):
    """Fingernail patch on the dorsal side of a digit's distal end: domed, edges tucked under the skin,
    ending where the fingertip starts to round off (free edge slightly proud of the flesh)."""
    verts, faces, fuv = [], [], []
    rc = w * 0.86
    s1 = tot - rc * 0.45
    s0 = s1 - length
    _, _, _ = sampler(s0, math.pi / 2)
    rf = None
    for i in range(nu + 1):
        u = i / nu
        s = s0 + u * length
        for j in range(nv + 1):
            v = j / nv
            a = math.pi / 2 + (v * 2 - 1) * half_ang
            edge = max(abs(v * 2 - 1) ** 2, (1 - min(1.0, u * 3.5)) ** 2)      # lateral folds + cuticle
            off = lift * (1.0 - 2.6 * edge)
            p, nrm, T = sampler(s, a, off, rfloor=w * 0.8)
            if i == nu:
                p = p + T * 0.0004
            verts.append(p)
    W = nv + 1
    for i in range(nu):
        for j in range(nv):
            a0 = i * W + j
            faces.append((a0, a0 + W, a0 + W + 1, a0 + 1))
            fuv.append(((i / nu, j / nv), ((i + 1) / nu, j / nv), ((i + 1) / nu, (j + 1) / nv), (i / nu, (j + 1) / nv)))
    o = mk(verts, faces, m, name, True, fuv=fuv)
    _, nref, _ = sampler(s0 + length * 0.5, math.pi / 2)
    me = o.data
    p0 = me.polygons[(nu // 2) * nv + nv // 2]
    if p0.normal.dot(nref) < 0:
        for p in me.polygons: p.flip()
        me.update()
    return o

def _surface_path(bvh, pts, inward, r, protrude, cast_dir=None):
    """Project control points onto the body surface (ray from outside) and sink a tube of radius r
    so it stands `protrude` above the skin. Returns the centreline."""
    out = []
    for p in pts:
        p = Vector(p)
        d = Vector(cast_dir) if cast_dir is not None else Vector(inward)
        d.normalize()
        hit = bvh.ray_cast(p - d * 0.05, d, 0.12)
        if hit[0] is None:
            continue
        loc, nrm = hit[0], hit[1]
        out.append(loc - nrm * (r - protrude))
    return out

def arm_sculpt(skin):
    """High-res skin volumes of the hand + forearm (without fingers). Returns (body_obj, digits, info)."""
    from mathutils.bvhtree import BVHTree
    joints = [finger_joints(z, a, R, lens, w, dz) for (_, z, a, R, lens, w, dz) in FINGERS]
    mcp = [j[0] for j in joints]
    kc = sum(mcp, Vector()) / 4
    wk = (mcp[0] - mcp[3]).normalized()
    tA = (XD + Vector((0, 0.62, 0))).normalized()
    parts = []
    def W(s):
        return WRIST + F0 * s
    rows = [
        (kc + F0 * 0.004 + Vector((0.002, 0.0, 0.0)), wk, tA, 0.036, 0.0118, 0.0088, 2.2),
        (Vector((0.0335, 0.004, -0.014)), (wk + RR).normalized(), (XD + Vector((0, 0.22, 0))).normalized(), 0.040, 0.0130, 0.0118, 2.15),
        (Vector((0.0335, -0.026, -0.031)), RR, XD, 0.0345, 0.0145, 0.0138, 2.1),
        (W(0.0), RR, XD, 0.0295, 0.018, 0.0165, 2.25),
        (W(0.035), RR, XD, 0.031, 0.0198, 0.019, 2.15),
        (W(0.09), RR, XD, 0.036, 0.0258, 0.025, 2.05),
        (W(0.15), RR, XD, 0.0415, 0.0308, 0.030, 2.0),
        (W(0.21), RR, XD, 0.0438, 0.0328, 0.032, 2.0),
        (W(0.27), RR, XD, 0.0442, 0.0338, 0.033, 2.0),
        (W(0.33), RR, XD, 0.0432, 0.0338, 0.033, 2.0),
    ]
    base = loft_frames(rows, 28, 4, skin, "armloft")
    parts.append(base)
    # knuckle heads (metacarpal heads) - bulge along the metacarpal and dorsally
    for k, (j, f) in enumerate(zip(joints, FINGERS)):
        w = f[5]
        d1 = (j[0] - j[1]).normalized()              # back along the proximal phalanx = metacarpal direction
        c = j[0] + d1 * 0.002 + XD * 0.002
        parts.append(ellip(c, (d1, Vector((0, 0, 1)), d1.cross(Vector((0, 0, 1)))), (w * 1.15, w * 1.02, w * 1.08), skin, 14, 9, "knuckle"))
    # metacarpal shafts under the dorsal skin (give the back of the hand its long-bone relief)
    for k, j in enumerate(joints):
        a = j[0] + XD * 0.001
        b = WRIST + RR * (0.012 - k * 0.008) + XD * 0.006 + F0 * (-0.004)
        parts.append(tube([a, a.lerp(b, 0.5) + XD * 0.0015, b], lambda t: 0.0068 - 0.0012 * t, skin, 8, "metacarpal"))
    # thenar (thumb ball) and hypothenar (heel on the little-finger side)
    u1 = Vector((-0.42, 0.02, 0.9)).normalized()
    u2 = u1.cross(XD).normalized(); u3 = u1.cross(u2).normalized()
    u1 = Vector((-0.47, -0.07, 0.88)).normalized()
    u2 = u1.cross(XD).normalized(); u3 = u1.cross(u2).normalized()
    parts.append(ellip(Vector((0.006, -0.0335, 0.005)), (u1, u2, u3), (0.027, 0.0165, 0.0148), skin, 18, 12, "thenar"))
    parts.append(ellip(Vector((0.0265, -0.0185, -0.036)), (F0, RR, XD), (0.026, 0.0155, 0.0125), skin, 18, 12, "hypothenar"))
    parts.append(ellip(Vector((0.0255, -0.004, -0.026)), (F0, RR, XD), (0.02, 0.014, 0.011), skin, 14, 10, "palmpad"))
    # wrist bones
    parts.append(ellip(W(0.012) - RR * 0.0235 + XD * 0.0085, (F0, RR, XD), (0.009, 0.0055, 0.0055), skin, 12, 8, "ulnar_styloid"))
    parts.append(ellip(W(0.016) + RR * 0.0205 + XD * 0.002, (F0, RR, XD), (0.013, 0.0065, 0.0075), skin, 12, 8, "radial_styloid"))
    # forearm muscle masses: extensors / brachioradialis on the radial-dorsal side, flexors inside
    parts.append(ellip(W(0.21) + RR * 0.0155 + XD * 0.004, (F0, RR, XD), (0.11, 0.029, 0.029), skin, 20, 12, "brachiorad"))
    parts.append(ellip(W(0.22) - RR * 0.004 - XD * 0.006, (F0, RR, XD), (0.105, 0.032, 0.028), skin, 20, 12, "flexors"))
    # thumb metacarpal inside the thenar, so the thumb grows out of the hand
    th = thumb_joints()
    parts.append(tube([th[0] + (th[0] - th[1]).normalized() * 0.006, th[0], th[1]], lambda t: 0.0135 - 0.001 * t, skin, 10, "thumb_mc"))
    # surface features: tendons and veins, placed on the skin of the base volumes
    bm = bmesh.new()
    for p in parts:
        me = p.data.copy(); me.transform(p.matrix_world)
        bm.from_mesh(me); bpy.data.meshes.remove(me)
    bvh = BVHTree.FromBMesh(bm)
    feats = []
    for k, j in enumerate(joints):
        a = j[0] + XD * 0.004 + (j[0] - j[1]).normalized() * 0.006
        b = WRIST + F0 * 0.012 + RR * (0.009 - k * 0.006)
        ctrl = [a.lerp(b, t) + XD * 0.02 for t in np.linspace(0, 1, 9)]
        c = _surface_path(bvh, ctrl[1:-1], -XD, 0.0019, 0.0006)
        if len(c) > 3:
            feats.append(tube(c, lambda t: 0.0019 * (0.55 + 0.45 * math.sin(math.pi * min(1.0, t * 1.15))), skin, 6, "tendon"))
    rnd = random.Random(7)
    def vein(ctrl, r=0.0016, pro=0.0005):
        c = _surface_path(bvh, ctrl, None, r, pro, cast_dir=-XD)
        if len(c) > 3:
            feats.append(tube(c, lambda t: r * (1 - 0.3 * t), skin, 6, "vein"))
    # dorsal venous network of the hand + cephalic vein up the radial forearm
    v0 = [kc + XD * 0.03 + Vector((0, -0.012, 0.012)), W(0.0) + RR * 0.012 + XD * 0.03, W(0.06) + RR * 0.02 + XD * 0.03,
          W(0.13) + RR * 0.025 + XD * 0.03, W(0.2) + RR * 0.028 + XD * 0.03, W(0.27) + RR * 0.027 + XD * 0.03]
    pts = []
    for i in range(len(v0) - 1):
        for t in np.linspace(0, 1, 7, endpoint=False):
            p = v0[i].lerp(v0[i + 1], t)
            pts.append(p + RR * 0.003 * math.sin(i * 3 + t * 6))
    vein(pts)
    v1 = [mcp[1] + XD * 0.03 + F0 * 0.012, W(-0.01) - RR * 0.004 + XD * 0.03, W(0.05) - RR * 0.008 + XD * 0.03, W(0.12) - RR * 0.004 + XD * 0.03]
    pts = []
    for i in range(len(v1) - 1):
        for t in np.linspace(0, 1, 7, endpoint=False):
            pts.append(v1[i].lerp(v1[i + 1], t) + RR * 0.002 * math.sin(i * 2.3 + t * 7))
    vein(pts, 0.0014, 0.0004)
    v2 = [mcp[3] + XD * 0.03 + F0 * 0.01, W(0.0) - RR * 0.02 + XD * 0.03, W(0.06) - RR * 0.024 + XD * 0.03]
    pts = [v2[i].lerp(v2[i + 1], t) for i in range(len(v2) - 1) for t in np.linspace(0, 1, 7, endpoint=False)]
    vein(pts, 0.0013, 0.0004)
    bm.free()
    body = join(parts + feats, "arm_hi")
    return body, joints

def thumb_joints():
    """CMC, MCP, IP, TIP of the thumb wrapped round the back of the handle onto the index/middle fingers."""
    return [Vector((0.013, -0.036, -0.012)), Vector((-0.0083, -0.0391, 0.026)), Vector((-0.0294, -0.0191, 0.037)),
            Vector((-0.0453, 0.0080, 0.036))]

def thumb_lat(p):
    """Thumb cross-section lateral axis: nail faces up and out, pad presses down onto the index finger."""
    rad = Vector((p.x, p.y, 0.0))
    rad = rad.normalized() if rad.length > 1e-6 else Vector((1, 0, 0))
    return (Vector((0, 0, 1)) - rad * 0.75).normalized()

def carve_handle(o, r=RH + 0.0006, z0=-0.06, z1=0.075):
    """Nothing may enter the tool handle: push vertices out radially (palm flattens on the handle)."""
    for v in o.data.vertices:
        p = v.co
        if z0 < p.z < z1:
            d = math.hypot(p.x, p.y)
            if d < r:
                if d < 1e-6:
                    p.x = r
                else:
                    p.x *= r / d; p.y *= r / d
    o.data.update()

def _float_img(name, S):
    img = bpy.data.images.new(name, S, S, alpha=False, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    return img

def _img_np(img):
    S = img.size[0]
    return np.array(img.pixels[:], np.float32).reshape(img.size[1], S, 4)[..., :3]

def _set_active(objs, active):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active

def _uv_islands(me):
    """Face islands of the active UV map (faces sharing an edge with identical UVs on both sides)."""
    bm = bmesh.new(); bm.from_mesh(me)
    uvl = bm.loops.layers.uv.active
    parent = list(range(len(bm.faces)))
    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    for e in bm.edges:
        lf = e.link_loops
        if len(lf) != 2:
            continue
        l1, l2 = lf
        a1, b1 = l1[uvl].uv, l1.link_loop_next[uvl].uv
        a2, b2 = l2[uvl].uv, l2.link_loop_next[uvl].uv
        if (a1 - b2).length < 1e-5 and (b1 - a2).length < 1e-5:
            ra, rb = find(l1.face.index), find(l2.face.index)
            if ra != rb:
                parent[ra] = rb
    isl = {}
    for f in bm.faces:
        isl.setdefault(find(f.index), []).append(f.index)
    bm.free()
    return list(isl.values())

def unwrap_weighted(o, weight_fn, margin=0.004):
    """Smart-project, then scale each island by weight_fn(face centre) (texel density) and re-pack."""
    _set_active([o], o)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=margin, area_weight=0.0)
    bpy.ops.object.mode_set(mode="OBJECT")
    me = o.data
    uvl = me.uv_layers.active.data
    for isl in _uv_islands(me):
        cs = [me.polygons[i].center for i in isl]
        c3 = sum(cs, Vector()) / len(cs)
        k = weight_fn(c3)
        lis = [li for i in isl for li in me.polygons[i].loop_indices]
        cu = sum((uvl[li].uv.x for li in lis)) / len(lis); cv = sum((uvl[li].uv.y for li in lis)) / len(lis)
        for li in lis:
            uvl[li].uv = (cu + (uvl[li].uv.x - cu) * k, cv + (uvl[li].uv.y - cv) * k)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    try:
        bpy.ops.uv.select_all(action="SELECT")
    except Exception:
        pass
    try:
        bpy.ops.uv.pack_islands(rotate=True, margin=margin)
    except Exception as e:
        print("pack_islands failed:", e)
    bpy.ops.object.mode_set(mode="OBJECT")

def _sample_tex(tex, x, y):
    """Bilinear, wrapping lookup of a 2D array at float pixel coords (arrays)."""
    H, W = tex.shape
    x0 = np.floor(x).astype(np.int64); y0 = np.floor(y).astype(np.int64)
    fx = x - x0; fy = y - y0
    x0 %= W; y0 %= H; x1 = (x0 + 1) % W; y1 = (y0 + 1) % H
    return (tex[y0, x0] * (1 - fx) * (1 - fy) + tex[y0, x1] * fx * (1 - fy) +
            tex[y1, x0] * (1 - fx) * fy + tex[y1, x1] * fx * fy)

def _seg_dist(P, a, b):
    """Distance of points P (...,3) to segment a-b."""
    a = np.array(a, np.float32); b = np.array(b, np.float32)
    d = b - a
    t = np.clip(((P - a) @ d) / max(float(d @ d), 1e-12), 0, 1)
    return np.linalg.norm(P - (a + t[..., None] * d), axis=-1)

def T_nail(seed=950, H=64, W=128):
    u, v = grid(H, W)                       # u along the nail (0 cuticle -> 1 free edge), v across
    ridge = fn2(H, W, 1.2, 40, seed) * 0.5
    big = fn2(H, W, 20, 20, seed + 1)
    col = colr(1 + 0.03 * big + 0.02 * ridge, (0.80, 0.56, 0.50))
    lun = sst(0.24, 0.08, u) * sst(0.5, 0.25, np.abs(v - 0.5))
    col = lerp(col, colr(1.0, (0.86, 0.70, 0.66)), lun * 0.5)
    side = sst(0.36, 0.5, np.abs(v - 0.5))
    col = lerp(col, colr(1.0, (0.72, 0.50, 0.44)), side * 0.5)
    free = sst(0.84, 0.92, u + 0.03 * np.sin(v * 9.0))
    col = lerp(col, colr(1 + 0.04 * big, (0.84, 0.76, 0.66)), free * 0.85)
    grime = np.exp(-((u - 0.86 - 0.02 * np.sin(v * 7)) / 0.025) ** 2) * (0.6 + 0.4 * big)
    col = lerp(col, colr(1.0, (0.36, 0.26, 0.19)), np.clip(grime, 0, 1) * 0.35)
    cut = sst(0.07, 0.0, u)
    col = lerp(col, colr(1.0, (0.62, 0.42, 0.36)), cut * 0.6)
    return col, ridge * 0.6 + big * 0.1

def T_linen_sleeve(S=512, seed=902):
    """Rolled linen sleeve. u around, v along s in [0.25, 0.67] (cuff creases at the roll folds)."""
    rgb, h = T_cloth(S, (0.88, 0.86, 0.81), seed, weave=0.35, wrinkle=1.0, dirt=0.5, period=1)
    u, v = grid(S)
    s = 0.25 + v * 0.42
    crease = np.zeros_like(s)
    brk = 0.35 + 0.65 * sst(-0.8, 1.0, fn2(S, S, 4, 30, seed + 9))
    for c in (0.2575, 0.268, 0.2855, 0.303, 0.309):
        crease += np.exp(-((s - c) / 0.0016) ** 2) * brk
    grime = sst(0.03, -0.01, s - 0.255) * 0.35 + np.clip(fn2(S, S, 60, 90, seed + 11) - 1.0, 0, 1) * 0.15
    rgb = rgb * (1 - 0.16 * np.clip(crease, 0, 1))[..., None]
    rgb = lerp(rgb, rgb * np.array((0.78, 0.72, 0.62), np.float32), np.clip(grime, 0, 1) * 0.6)
    return rgb, h - 2.0 * crease

def _paint_skin(Pm, Nm, Zm, AOm, joints, th):
    """Skin colour + roughness from baked maps (canonical frame): sun tan on the outer arm, paler inner
    side, ruddy knuckles and fingertips, mottling, freckles, fine arm hair, healed scratches, grime in
    the creases and baked ambient occlusion."""
    P = Pm; N = Nm / np.maximum(np.linalg.norm(Nm, axis=-1, keepdims=True), 1e-6)
    W3 = np.array(WRIST, np.float32); F3 = np.array(F0, np.float32); X3 = np.array(XD, np.float32); R3 = np.array(RR, np.float32)
    rel = P - W3
    s_ax = rel @ F3
    dors = N @ X3; radl = N @ R3
    n_f, n_m, n_l = (Zm[..., 0] - 0.5) * 4, (Zm[..., 1] - 0.5) * 4, (Zm[..., 2] - 0.5) * 4
    tanm = np.clip(0.42 + 0.62 * dors + 0.3 * radl, 0, 1)
    tanm *= np.clip(1.0 - 0.35 * sst(0.0, 0.05, -s_ax), 0, 1)
    inner = np.array((0.80, 0.62, 0.52), np.float32); tanc = np.array((0.67, 0.47, 0.35), np.float32)
    col = inner + (tanc - inner) * tanm[..., None]
    fing = sst(0.0, -0.045, s_ax)
    col = lerp(col, col * np.array((1.03, 0.95, 0.92), np.float32), fing * 0.7)
    kn = np.zeros(s_ax.shape, np.float32); tips = np.zeros_like(kn)
    for J, f in zip(joints, FINGERS):
        w = f[5]
        dm_ = (XD * 0.55 + (J[0] - J[1]).normalized()).normalized()
        pts = [J[0] + dm_ * 0.011]
        for q in (1, 2):
            rad = Vector((J[q].x, J[q].y, 0)).normalized()
            pts.append(J[q] + rad * w * 0.85)
        for q, pp in enumerate(pts):
            d = np.linalg.norm(P - np.array(pp, np.float32), axis=-1)
            kn = np.maximum(kn, np.exp(-(d / (0.0075 if q == 0 else 0.0055)) ** 2))
        d = np.linalg.norm(P - np.array(J[3], np.float32), axis=-1)
        tips = np.maximum(tips, np.exp(-(d / 0.009) ** 2))
    d = np.linalg.norm(P - np.array(th[3], np.float32), axis=-1); tips = np.maximum(tips, np.exp(-(d / 0.011) ** 2))
    d = np.linalg.norm(P - np.array(th[2] + Vector((0, 0, 0.009)), np.float32), axis=-1); kn = np.maximum(kn, np.exp(-(d / 0.006) ** 2))
    col = lerp(col, np.array((0.76, 0.50, 0.44), np.float32), kn * 0.45)
    col = lerp(col, np.array((0.84, 0.60, 0.54), np.float32), tips * 0.4)
    # mottling (ruddy / sallow blotches), fine grain, freckles on sun-exposed skin
    col = col * (1 + 0.045 * np.tanh(n_l) + 0.018 * n_f)[..., None]
    col = lerp(col, col * np.array((1.05, 0.93, 0.91), np.float32), np.clip(n_m * 0.5, 0, 1) * 0.4)
    col = lerp(col, col * np.array((0.97, 1.0, 0.97), np.float32), np.clip(-n_m * 0.5, 0, 1) * 0.3)
    spots = np.clip((n_f * 0.7 + n_m * 0.5 - 1.6) * 3.0, 0, 1) * np.clip(tanm * 1.4 - 0.4, 0, 1) * (s_ax > -0.035)
    col = lerp(col, col * np.array((0.82, 0.72, 0.64), np.float32), spots * 0.5)
    # fine arm hair: short slanted dark strokes toward the elbow, densest on the outer forearm
    th_ang = np.arctan2(rel @ R3, rel @ X3)
    circ = th_ang * 0.034
    HN = _tc("hairtex", lambda: fn2(1024, 1024, 0.6, 7.0, 9911))
    sl = 0.4
    px = (s_ax * math.cos(sl) + circ * math.sin(sl)) / 0.00042
    py = (-s_ax * math.sin(sl) + circ * math.cos(sl)) / 0.00042
    strands = np.clip((_sample_tex(HN, px, py) - 1.45) * 1.4, 0, 1)
    dens = np.clip(0.1 + 0.9 * dors + 0.55 * radl, 0, 1) * sst(-0.004, 0.04, s_ax) * sst(0.3, 0.26, s_ax)
    dens_hand = np.clip(dors * 1.3, 0, 1) * sst(-0.045, -0.025, s_ax) * sst(0.02, 0.0, s_ax) * 0.35
    dd = np.clip(dens + dens_hand, 0, 1)
    col = col * (1 - 0.06 * dd)[..., None]
    hair = strands * dd
    col = lerp(col, np.array((0.30, 0.21, 0.15), np.float32), hair * 0.32)
    # a couple of healed scratches on the outer forearm
    scr = np.zeros_like(s_ax)
    for (a0, b0, wdt) in (((0.06, 0.012, 0.024), (0.095, 0.004, 0.03), 0.00045), ((0.13, -0.006, 0.027), (0.15, 0.006, 0.03), 0.0004),
                          ((0.07, -0.016, 0.022), (0.082, -0.012, 0.024), 0.0005)):
        A = WRIST + F0 * a0[0] + RR * a0[1] + XD * a0[2]; B = WRIST + F0 * b0[0] + RR * b0[1] + XD * b0[2]
        scr = np.maximum(scr, np.exp(-(_seg_dist(P, A, B) / wdt) ** 2) * (dors > 0.2))
    col = lerp(col, np.array((0.60, 0.36, 0.30), np.float32), np.clip(scr, 0, 1) * 0.5)
    # grime in the creases and round the fingertips, then ambient occlusion
    cav = np.clip(1.0 - AOm, 0, 1)
    col = lerp(col, np.array((0.40, 0.29, 0.22), np.float32), np.clip(cav * 0.5 + tips * 0.1, 0, 1) * 0.4)
    col = col * (0.62 + 0.38 * np.clip(AOm, 0, 1) ** 1.3)[..., None]
    rough = np.clip(0.6 - 0.08 * kn - 0.1 * tips + 0.06 * dd + 0.1 * cav + 0.03 * n_m, 0.35, 0.85)
    return col, rough

def m_fp_arm():
    """Right forearm + fist around a 42 mm handle (grip axis +Z through the origin), tanned skin with
    knuckles, nails, tendons, veins and fine arm hair, a rolled linen sleeve below the elbow and a
    braided cord bracelet. Blender +Y = view forward, +Z = up (exported to Godot -Z forward)."""
    begin(901)
    sc = bpy.context.scene
    # ---- high-res sculpt material (skin grain as bump, baked into the normal map)
    hm = bpy.data.materials.new("arm_hi_mat"); hm.use_nodes = True
    nt = hm.node_tree; bs = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz1 = nt.nodes.new("ShaderNodeTexNoise"); nz1.inputs["Scale"].default_value = 900.0; nz1.inputs["Detail"].default_value = 4.0
    nz2 = nt.nodes.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 160.0; nz2.inputs["Detail"].default_value = 2.0
    nt.links.new(tc.outputs["Object"], nz1.inputs["Vector"]); nt.links.new(tc.outputs["Object"], nz2.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMath"); mix.operation = "ADD"
    nt.links.new(nz1.outputs["Fac"], mix.inputs[0]); nt.links.new(nz2.outputs["Fac"], mix.inputs[1])
    bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.22; bump.inputs["Distance"].default_value = 0.00025
    nt.links.new(mix.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    # ---- sculpt: anatomical volumes + thumb + fingers, voxel-remeshed into one continuous skin (the
    #      fingers keep ~1.3 mm gaps, wider than 2 voxels, so they stay separate), handle carved out
    body, joints = arm_sculpt(hm)
    th = thumb_joints()
    thumb_o, th_smp, th_tot, _ = digit_mesh(th[1:], 0.0113, hm, "thumb", thumb_lat, n=24, start_back=0.004)
    digits, samplers = [], []
    for (nm, z, a, R, lens, w, dz), J in zip(FINGERS, joints):
        o, smp, tot, sj = digit_mesh(J, w, hm, nm, (0, 0, 1), n=24)
        digits.append(o); samplers.append((smp, tot, w, nm))
    body = join([body, thumb_o] + digits, "arm_hi")
    md = body.modifiers.new("r", "REMESH"); md.mode = "VOXEL"; md.voxel_size = 0.0006
    apply_mods(body)
    carve_handle(body)
    sm = body.modifiers.new("s", "SMOOTH"); sm.factor = 0.6; sm.iterations = 12
    apply_mods(body)
    carve_handle(body)
    for p in body.data.polygons:
        p.use_smooth = True
    # ---- game mesh: decimated skin (the part hidden under the sleeve removed)
    low = body.copy(); low.data = body.data.copy(); sc.collection.objects.link(low); low.name = "arm_lo"
    bm = bmesh.new(); bm.from_mesh(low.data)
    kill = [f for f in bm.faces if (f.calc_center_median() - WRIST).dot(F0) > 0.30]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bm.to_mesh(low.data); bm.free()
    want_tris = 6000
    cur = len(low.data.polygons) * 2
    dm = low.modifiers.new("d", "DECIMATE"); dm.ratio = want_tris / max(cur, 1); dm.use_collapse_triangulate = True
    apply_mods(low)
    bm = bmesh.new(); bm.from_mesh(low.data)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges[:])
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    bm.to_mesh(low.data); bm.free()
    low.data.validate()
    hi_digits = []
    for p in low.data.polygons:
        p.use_smooth = True
    def tex_weight(c):
        s = (c - WRIST).dot(F0)
        if s < 0.0:
            return 2.1                    # hand and fingers: most texels
        return 1.5 - 1.15 * min(1.0, s / 0.24)
    unwrap_weighted(low, tex_weight, margin=0.0035)
    # ---- bakes (canonical frame)
    S = 1024
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"
    sc.render.bake.margin = 6
    bk = bpy.data.materials.new("bake_tmp"); bk.use_nodes = True
    bt = bk.node_tree
    for n in list(bt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            bt.nodes.remove(n)
    out = [n for n in bt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    em = bt.nodes.new("ShaderNodeEmission"); bt.links.new(em.outputs[0], out.inputs["Surface"])
    geo = bt.nodes.new("ShaderNodeNewGeometry"); tco = bt.nodes.new("ShaderNodeTexCoord")
    timg = bt.nodes.new("ShaderNodeTexImage")
    low.data.materials.clear(); low.data.materials.append(bk)
    def bake(kind, img, src=None, samples=1, **kw):
        timg.image = img; bt.nodes.active = timg
        sc.cycles.samples = samples
        if src is not None:
            bt.links.new(src, em.inputs["Color"])
        bpy.ops.object.bake(type=kind, **kw)
        return _img_np(img)
    for o in [body] + hi_digits:
        o.hide_render = True
    _set_active([low], low)
    Pm = bake("EMIT", _float_img("bk_pos", S), geo.outputs["Position"])
    Nm = bake("EMIT", _float_img("bk_nrm", S), geo.outputs["Normal"])
    nzs = []
    for (scale, det) in ((420.0, 2.0), (60.0, 3.0), (14.0, 2.0)):
        nn = bt.nodes.new("ShaderNodeTexNoise"); nn.inputs["Scale"].default_value = scale; nn.inputs["Detail"].default_value = det
        bt.links.new(tco.outputs["Object"], nn.inputs["Vector"])
        nzs.append(nn)
    cc = bt.nodes.new("ShaderNodeCombineColor")
    for k in range(3):
        bt.links.new(nzs[k].outputs["Fac"], cc.inputs[k])
    Zm = bake("EMIT", _float_img("bk_noise", S), cc.outputs["Color"])
    sc.world = bpy.data.worlds.new("bkw"); sc.world.light_settings.distance = 0.013
    AOm = bake("AO", _float_img("bk_ao", S), None, samples=96)[..., 0]
    for o in [body] + hi_digits:
        o.hide_render = False
    # custom cage: generous on the forearm, tight on the fist (about 1.3 mm gaps between the fingers)
    cage = low.copy(); cage.data = low.data.copy(); sc.collection.objects.link(cage); cage.name = "arm_cage"
    for v in cage.data.vertices:
        sv = (v.co - WRIST).dot(F0)
        k = min(1.0, max(0.0, (sv - 0.0) / 0.03))
        v.co = v.co + v.normal * (0.0006 + 0.0022 * k)
    cage.hide_render = True
    _set_active([body] + hi_digits, low)
    NRm = bake("NORMAL", _float_img("bk_tn", S), None, samples=4, use_selected_to_active=True, use_cage=True,
               cage_object=cage.name, max_ray_distance=0.0, normal_space="TANGENT")
    for o in [body, cage] + hi_digits:
        bpy.data.objects.remove(o, do_unlink=True)
    # ---- paint the skin from the baked position / normal / noise / AO maps
    col, rough = _paint_skin(Pm, Nm, Zm, AOm, joints, th)
    skin = tmat("fp_skin", np.clip(col, 0, 1), nrm=NRm, rough=0.6, rmap=rough)
    low.data.materials.clear(); low.data.materials.append(skin)
    bpy.data.materials.remove(bk)
    # ---- nails
    ncol, nh = _tc("nailtex", lambda: T_nail())
    nailm = tmat("fp_nail", ncol, nh, rough=0.42, nstr=0.8)
    for (smp, tot, w, nm) in samplers:
        nail_mesh(smp, tot, w * 1.15, 0.82, nailm, "nail_" + nm, w=w)
    nail_mesh(th_smp, th_tot, 0.0122, 0.85, nailm, "nail_thumb", w=0.0113)
    # ---- skin radius probe (sleeve and bracelet hug the real skin, not the analytic loft)
    from mathutils.bvhtree import BVHTree
    bvh = BVHTree.FromObject(low, bpy.context.evaluated_depsgraph_get())
    def skin_r(s, ang):
        c = WRIST + F0 * s
        d = RR * math.cos(ang) + XD * math.sin(ang)
        hit = bvh.ray_cast(c + d * 0.09, -d, 0.09)
        return 0.09 - hit[3] if hit[0] is not None else None
    def arm_dims(s):
        tab = [(0.0, 0.0295, 0.018, 0.0165), (0.035, 0.031, 0.0198, 0.019), (0.09, 0.036, 0.0258, 0.025), (0.15, 0.0415, 0.0308, 0.03),
               (0.21, 0.0438, 0.0328, 0.032), (0.27, 0.0442, 0.0338, 0.033), (0.33, 0.0436, 0.0338, 0.033), (0.45, 0.043, 0.036, 0.035),
               (0.6, 0.044, 0.038, 0.037)]
        A = np.array(tab)
        return [float(np.interp(s, A[:, 0], A[:, k])) for k in (1, 2, 3)]
    def ell_r(s, ang):
        a, bt_, bb_ = arm_dims(s)
        bb2 = bt_ if math.sin(ang) >= 0 else bb_
        return 1.0 / math.sqrt((math.cos(ang) / a) ** 2 + (math.sin(ang) / bb2) ** 2)
    S_LAST = 0.292
    ratio = {}
    def rr_at(s, ang):
        if s <= S_LAST:
            r = skin_r(s, ang)
            if r is not None:
                return r
        k = round(ang, 4)
        if k not in ratio:
            r0 = skin_r(S_LAST, ang)
            ratio[k] = (r0 / ell_r(S_LAST, ang)) if r0 else 1.0
        return ell_r(s, ang) * ratio[k]
    # ---- rolled linen sleeve
    lrgb, lh = _tc("sleeve", lambda: T_linen_sleeve())
    sleeve_m = tmat("fp_sleeve", lrgb, lh, rough=0.92, nstr=1.6)
    prof = [(0.254, -0.0012), (0.2575, 0.0045), (0.2615, 0.0095), (0.2665, 0.0112), (0.2705, 0.0098), (0.2735, 0.0104),
            (0.2795, 0.0128), (0.2855, 0.0108), (0.2895, 0.0118), (0.2965, 0.0124), (0.3025, 0.0104), (0.3075, 0.0072),
            (0.312, 0.0062), (0.33, 0.0078), (0.37, 0.0098), (0.43, 0.012), (0.5, 0.0135), (0.56, 0.0142), (0.6, 0.014), (0.645, 0.0142)]
    n_ar = 26
    sv, sf, suv = [], [], []
    rnd = random.Random(5)
    ph = [rnd.uniform(0, 6.28) for _ in range(6)]
    for j, (s_, dd) in enumerate(prof):
        c = WRIST + F0 * s_
        for i in range(n_ar + 1):
            ang = 2 * math.pi * i / n_ar
            if s_ > 0.31:
                k = min(1.0, (s_ - 0.31) / 0.05)
                fold = k * (0.0022 * math.sin(ang * 3 + ph[0] + s_ * 18) + 0.0014 * math.sin(ang * 5 + ph[1] - s_ * 31) + 0.0009 * math.sin(ang * 8 + ph[2]))
            else:
                fold = 0.0008 * math.sin(ang * 7 + ph[3] + j * 1.7) + 0.0005 * math.sin(ang * 11 + ph[4])
            r = rr_at(s_, ang) + dd + fold
            sv.append(c + (RR * math.cos(ang) + XD * math.sin(ang)) * r)
    for j in range(len(prof) - 1):
        for i in range(n_ar):
            a0 = j * (n_ar + 1) + i
            sf.append((a0, a0 + 1, a0 + n_ar + 2, a0 + n_ar + 1))
            v0 = (prof[j][0] - 0.25) / 0.42; v1 = (prof[j + 1][0] - 0.25) / 0.42
            suv.append(((i / n_ar, v0), ((i + 1) / n_ar, v0), ((i + 1) / n_ar, v1), (i / n_ar, v1)))
    last = (len(prof) - 1) * (n_ar + 1)
    sv.append(WRIST + F0 * 0.66); ci = len(sv) - 1
    for i in range(n_ar):
        sf.append((last + i, last + i + 1, ci)); suv.append(((i / n_ar, 0.99), ((i + 1) / n_ar, 0.99), ((i + 0.5) / n_ar, 1.0)))
    so = mk(sv, sf, sleeve_m, "sleeve", True, fuv=suv)
    recalc_normals(so)
    # ---- braided cord bracelet on the wrist
    crgb, ch = _tc("cordtex", lambda: T_rope((0.50, 0.38, 0.25), 960, S=256, twists=6, strands=2))
    cord = tmat("fp_cord", crgb, ch, rough=0.9, nstr=1.6)
    pts = []
    NB = 36
    for i in range(NB):
        ang = 2 * math.pi * i / NB
        s_ = 0.027 + 0.0025 * math.cos(ang + 0.6)
        r = rr_at(s_, ang) + 0.0019
        pts.append(WRIST + F0 * s_ + (RR * math.cos(ang) + XD * math.sin(ang)) * r)
    pts.append(pts[0])
    tube(pts, 0.0023, cord, 5, "bracelet", caps=False, us=60)
    ka = math.pi * 1.05
    kp = WRIST + F0 * 0.026 + (RR * math.cos(ka) + XD * math.sin(ka)) * (rr_at(0.026, ka) + 0.003)
    ellip(kp, (F0, RR, XD), (0.0045, 0.0035, 0.0038), cord, 8, 6, "knot")
    # ---- turn the canonical sculpt so the forearm matches FP_FORE, slide it up the grip axis (FP_LIFT), export
    for o in [o for o in sc.objects if o.type == "MESH"]:
        o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
        o.data.transform(Matrix.Rotation(ARM_YAW, 4, "Z"))
        o.data.transform(Matrix.Translation((0.0, 0.0, FP_LIFT)))
    tris_report("fp_arm")
    everything_joined("fp_arm")
    export("fp_arm")


# ====================================================================== shared helpers for the held items

def ell_uv(c, axes, radii, m, n=10, rings=6, name="ell", s=40.0):
    o = ellip(c, axes, radii, m, n, rings, name)
    uv_box(o, s)
    for p in o.data.polygons:
        p.use_smooth = True
    return o

def _seg_cov(cov, a, b, w, val=1.0):
    """Anti-aliased stroke of width w (px) from a to b (x = column, y = row) into coverage cov (max blend)."""
    H, W = cov.shape
    r = w * 0.5 + 1.5
    x0 = max(0, int(math.floor(min(a[0], b[0]) - r))); x1 = min(W, int(math.ceil(max(a[0], b[0]) + r)) + 1)
    y0 = max(0, int(math.floor(min(a[1], b[1]) - r))); y1 = min(H, int(math.ceil(max(a[1], b[1]) + r)) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    xx += 0.5; yy += 0.5
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = np.clip(((xx - a[0]) * dx + (yy - a[1]) * dy) / max(L2, 1e-9), 0, 1)
    d = np.hypot(xx - (a[0] + t * dx), yy - (a[1] + t * dy))
    c = np.clip(w * 0.5 + 0.5 - d, 0, 1) * val
    cov[y0:y1, x0:x1] = np.maximum(cov[y0:y1, x0:x1], c)

def polyline(cov, pts, w, val=1.0, closed=False):
    P = list(pts) + ([pts[0]] if closed else [])
    for i in range(len(P) - 1):
        _seg_cov(cov, P[i], P[i + 1], w, val)

def dashed(cov, pts, w, on=6.0, off=4.0, val=1.0):
    acc, draw = 0.0, True
    for i in range(len(pts) - 1):
        a = np.array(pts[i], float); b = np.array(pts[i + 1], float)
        L = float(np.linalg.norm(b - a)); pos = 0.0
        while pos < L - 1e-9:
            lim = on if draw else off
            step = min(lim - acc, L - pos)
            if draw:
                _seg_cov(cov, tuple(a + (b - a) * (pos / L)), tuple(a + (b - a) * ((pos + step) / L)), w, val)
            pos += step; acc += step
            if acc >= lim - 1e-9:
                acc = 0.0; draw = not draw

def scribble(cov, x0, y0, length, h, rng, w=1.0, val=1.0, slant=0.3, dirx=1.0):
    """Cursive-looking handwriting along +x (prolate trochoid loops, varying heights, word gaps)."""
    x = x0
    while x < x0 + length - h * 2:
        nl = int(rng.integers(2, 8))
        pts = []
        for k in range(nl):
            tall = rng.random() < 0.22; desc = (not tall) and rng.random() < 0.12
            hk = h * rng.uniform(0.7, 1.05) * (1.9 if tall else 1.0)
            for j in range(9):
                f = k + j / 9.0
                if x + f * h * 0.9 > x0 + length:
                    break
                t = f * 2 * math.pi
                px = x + f * h * 0.9 - 0.42 * h * math.sin(t)
                py = (1 - math.cos(t)) * 0.5 * hk
                if desc and 3 <= j <= 6:
                    py -= h * 0.8 * math.sin((j - 3) / 3 * math.pi)
                pts.append((px + slant * py, y0 + py * dirx))
        if len(pts) > 1:
            polyline(cov, pts, w, val * rng.uniform(0.75, 1.0))
        x += nl * h * 0.9 + h * rng.uniform(0.9, 1.6)

def stamp_blob(arr, cx, cy, r, val, hard=2.0):
    """Add a soft round blob (gaussian-ish) into 2D arr at (cx, cy) px (wraps around)."""
    H, W = arr.shape
    R = int(r * 2.5) + 2
    xs = np.arange(int(cx) - R, int(cx) + R + 1); ys = np.arange(int(cy) - R, int(cy) + R + 1)
    yy, xx = np.meshgrid(ys, xs, indexing="ij")
    d = np.hypot(xx + 0.5 - cx, yy + 0.5 - cy) / max(r, 1e-6)
    k = np.exp(-d ** hard) * val
    np.add.at(arr, (yy % H, xx % W), k)

def T_paper(H, W, seed, base=(0.86, 0.79, 0.62), age=1.0, edge=True):
    """Hand-made paper: fibres, mottling, foxing, water tide-lines, darkened worn edges. rgb, height."""
    rng = np.random.default_rng(seed)
    u, v = grid(H, W)
    fib = fn2(H, W, 0.7, 7, seed) * 0.5 + fn2(H, W, 7, 0.7, seed + 1) * 0.5
    mott = fn2(H, W, 30, 30, seed + 2); big = fn2(H, W, 110, 110, seed + 3)
    val = 1 + 0.03 * fib + 0.03 * mott + 0.04 * big
    col = colr(val, base)
    spots = np.zeros((H, W), np.float32)
    for _ in range(int(60 * age)):
        stamp_blob(spots, rng.random() * W, rng.random() * H, rng.uniform(0.7, 3.5), rng.uniform(0.3, 1.0))
    st = fn2(H, W, 70, 70, seed + 4)
    tide = np.exp(-((st - 1.25) / 0.05) ** 2) * age
    inside = sst(1.2, 1.5, st) * 0.5 * age
    stain = np.clip(spots * 0.6 + tide * 0.7 + inside * 0.4, 0, 1)
    if edge:
        e = np.minimum(np.minimum(u, 1 - u) * W, np.minimum(v, 1 - v) * H)
        en = e + 6 * fn2(H, W, 8, 8, seed + 5)
        stain = np.maximum(stain, (1 - sst(0, 22, en)) * 0.75 * age)
    brown = np.array((0.52, 0.36, 0.2), np.float32)
    col = lerp(col, colr(val, brown), stain * 0.55)
    return col, 0.6 * fib + 0.25 * mott

def T_wrap(n_wraps, base, seed, H=64, W=1024, strands=1):
    """Cord / vine whipping: helical wraps along u (n_wraps over the texture), fibre noise."""
    u, v = grid(H, W)
    ph = (u * n_wraps + v * strands) * 2 * math.pi
    s = np.sin(ph) * 0.5 + 0.5
    groove = (1 - s) ** 3
    fib = fn2(H, W, 4, 0.8, seed)
    big = fn2(H, W, 30, 120, seed + 1)
    val = 0.92 - 0.45 * groove + 0.07 * fib + 0.06 * big
    return colr(val, base), s * 1.3 + 0.2 * fib

def sheet2(path, xa, xs, mf, mb, thick=0.0005, name="sheet", off_fn=None):
    """Two-sided thin sheet swept along centre-line `path` (list of Vector), width along unit xa at offsets xs.
    Front faces (normal xa x T) use mf, back faces mb; uv u = arc / length, v = (x - xs[0]) / span.
    off_fn(s, x) -> Vector offset (creases, waves). Returns (obj, arc lengths)."""
    path = [Vector(p) for p in path]; xa = Vector(xa).normalized()
    N = len(path)
    L = [0.0]
    for i in range(1, N):
        L.append(L[-1] + (path[i] - path[i - 1]).length)
    tot = L[-1]
    W = len(xs); span = xs[-1] - xs[0]
    vf, vb = [], []
    for i in range(N):
        T = (path[min(i + 1, N - 1)] - path[max(i - 1, 0)]).normalized()
        nrm = xa.cross(T).normalized()
        for x in xs:
            p = path[i] + xa * x + (off_fn(L[i], x) if off_fn else Vector())
            vf.append(p + nrm * thick * 0.5); vb.append(p - nrm * thick * 0.5)
    NV = len(vf)
    faces, fuv, fmi = [], [], []
    for i in range(N - 1):
        for j in range(W - 1):
            a = i * W + j
            uv = ((L[i] / tot, (xs[j] - xs[0]) / span), (L[i] / tot, (xs[j + 1] - xs[0]) / span),
                  (L[i + 1] / tot, (xs[j + 1] - xs[0]) / span), (L[i + 1] / tot, (xs[j] - xs[0]) / span))
            faces.append((a, a + 1, a + W + 1, a + W)); fuv.append(uv); fmi.append(0)
            faces.append((NV + a + W, NV + a + W + 1, NV + a + 1, NV + a)); fuv.append((uv[3], uv[2], uv[1], uv[0])); fmi.append(1)
    return mk(vf + vb, faces, [mf, mb], name, True, fuv=fuv, fmi=fmi), L

def ring_mesh(rings, m, name="rings", closed=True, uv_v=None, cap0=None, cap1=None):
    """Quad strip mesh between successive rings (lists of points, same count). u = around, v = along."""
    n = len(rings[0]); N = len(rings)
    verts = [p for r in rings for p in r]
    faces, fuv = [], []
    vv = uv_v or [i / (N - 1) for i in range(N)]
    kmax = n if closed else n - 1
    for i in range(N - 1):
        for k in range(kmax):
            k2 = (k + 1) % n
            faces.append((i * n + k, i * n + k2, (i + 1) * n + k2, (i + 1) * n + k))
            fuv.append(((k / n, vv[i]), ((k + 1) / n, vv[i]), ((k + 1) / n, vv[i + 1]), (k / n, vv[i + 1])))
    for cap, idx, rev in ((cap0, 0, True), (cap1, N - 1, False)):
        if cap is None:
            continue
        verts.append(Vector(cap)); c = len(verts) - 1
        for k in range(kmax):
            k2 = (k + 1) % n
            f = (idx * n + k2, idx * n + k, c) if rev else (idx * n + k, idx * n + k2, c)
            faces.append(f); fuv.append(((k / n, vv[idx]), ((k + 1) / n, vv[idx]), ((k + 0.5) / n, vv[idx])))
    return mk(verts, faces, m, name, True, fuv=fuv)

def prof_v(prof):
    """Normalised arc-length (v) of each (r, z) profile point, as lathe(uv_unit=True) assigns it."""
    Ls = [0.0]
    for j in range(1, len(prof)):
        Ls.append(Ls[-1] + math.hypot(prof[j][0] - prof[j - 1][0], prof[j][1] - prof[j - 1][1]))
    return [l / Ls[-1] for l in Ls]


# ====================================================================== BOW + ARROW

BOW_R = 1.0596          # limb arc radius: grip centre at y = 0.18, string (y ~ 0.002) on the nocks at z = +-0.578

def bow_c(z):
    return 0.18 - (BOW_R - math.sqrt(BOW_R * BOW_R - z * z))

def bow_dims(z):
    a = abs(z)
    if a < 0.055:
        hw, ht, e = 0.0150, 0.0182, 2.0
    elif a < 0.13:
        f = sst(0.055, 0.13, a)
        hw, ht, e = 0.0150 + (0.0205 - 0.0150) * f, 0.0182 + (0.0090 - 0.0182) * f, 2.0 + 1.2 * f
    else:
        f = (a - 0.13) / 0.47
        hw, ht, e = 0.0205 - (0.0205 - 0.0068) * f ** 1.1, 0.0090 - (0.0090 - 0.0050) * f, 3.2 - 0.9 * f
    return hw, ht, e

def bow_frame(z):
    c = Vector((0.0, bow_c(z), z))
    dy = z / math.sqrt(BOW_R * BOW_R - z * z)           # d(-s)/dz -> dy/dz = -z/sqrt(..)
    T = Vector((0.0, -dy, 1.0)).normalized()
    N = Vector((1, 0, 0)).cross(T).normalized()          # +y-ish: the back of the bow
    if N.y < 0:
        N = -N
    return c, T, N

def bow_ring(z, n, grow=0.0):
    c, T, N = bow_frame(z)
    hw, ht, e = bow_dims(z)
    pts = []
    for k in range(n):
        th = 2 * math.pi * k / n
        cx, sy = math.cos(th), math.sin(th)
        eb = e if sy >= 0 else max(2.0, e - 0.6)         # belly a little rounder than the back
        pts.append(c + Vector((1, 0, 0)) * (_sgnpow(cx, 2 / e) * (hw + grow)) + N * (_sgnpow(sy, 2 / eb) * (ht + grow)))
    return pts

def T_bowwood(seed=911, H=128, W=1024):
    rng = np.random.default_rng(seed)
    u, v = grid(H, W)
    back = sst(-0.1, 0.95, np.sin(v * 2 * math.pi) + 0.18 * fn2(H, W, 6, 90, seed))
    fib = fn2(H, W, 0.8, 50, seed + 1)
    warp = fn2(H, W, 20, 300, seed + 2)
    ring = np.sin((v * 7 + warp * 0.35 + u * 0.8) * 2 * math.pi) * 0.5 + 0.5
    heart = np.array((0.48, 0.29, 0.16), np.float32); sap = np.array((0.70, 0.56, 0.37), np.float32)
    base = lerp(heart, sap, back)
    val = 1 + 0.07 * fib - 0.12 * ring ** 5 * (1 - back) + 0.05 * fn2(H, W, 30, 200, seed + 3)
    h = 0.5 * fib - 0.5 * ring ** 5
    for _ in range(4):                                  # pin knots
        cu, cv = rng.uniform(0.15, 0.85), rng.uniform(0, 1)
        if abs(cu - 0.5) < 0.08:
            continue
        du = np.minimum(abs(u - cu), 1 - abs(u - cu)) * W; dv = np.minimum(abs(v - cv), 1 - abs(v - cv)) * H
        d = np.hypot(du / 2.2, dv)
        k = np.exp(-(d / 2.2) ** 2)
        val -= 0.5 * k; h -= 1.2 * k
        val -= 0.12 * np.exp(-(d / 7.0) ** 2)
    tips = sst(0.06, 0.0, np.minimum(u, 1 - u))         # fire-hardened, darker tips
    grip = np.exp(-((u - 0.5) / 0.07) ** 2)             # handling patina around the grip
    val = val * (1 - 0.35 * tips) * (1 - 0.18 * grip)
    col = base * val[..., None]
    return np.clip(col, 0, 1), h

def m_bow():
    """Flat-limbed wooden self bow: one continuous stave (sapwood back, heartwood belly), vine-wrapped grip
    with tie-off tails, plant-fibre string with a served centre, nock loops at the tips."""
    begin(911)
    wrgb, wh = _tc("bowwood", T_bowwood)
    wood = tmat("bow_wood", wrgb, wh, rough=0.55, nstr=1.2)
    vrgb, vh = _tc("bowwrap", lambda: T_wrap(44, (0.40, 0.34, 0.20), 912))
    wrap = tmat("bow_wrap", vrgb, vh, rough=0.85, nstr=2.0)
    srgb, sh = _tc("bowstring", lambda: T_wrap(120, (0.80, 0.74, 0.60), 913, H=16, W=512))
    strm = tmat("bow_string", srgb, sh, rough=0.8, nstr=1.0)
    # ---- stave
    zs = []
    for k in range(41):
        f = k / 40.0
        zs.append(-0.6 + 1.2 * (0.5 - 0.5 * math.cos(f * math.pi)) * 0.35 + 1.2 * f * 0.65)
    zs = sorted(set([round(z, 5) for z in zs] + [-0.13, -0.09, -0.055, 0.055, 0.09, 0.13]))
    n = 10
    rings = [bow_ring(z, n) for z in zs]
    vv = [(z + 0.6) / 1.2 for z in zs]
    for sgn in (-1, 1):                                  # rounded tip ends
        c, T, N = bow_frame(0.6 * sgn)
        base = rings[0] if sgn < 0 else rings[-1]
        extra = []
        for f, d in ((0.78, 0.0028), (0.45, 0.0048)):
            extra.append([c + (p - c) * f + T * (d * sgn) for p in base])
        if sgn < 0:
            rings = extra[::-1] + rings; vv = [-0.002, -0.001] + vv
        else:
            rings = rings + extra; vv = vv + [1.001, 1.002]
    tipb = bow_frame(-0.6)[0] - bow_frame(-0.6)[1] * 0.0058; tipt = bow_frame(0.6)[0] + bow_frame(0.6)[1] * 0.0058
    st = ring_mesh(rings, wood, "stave", True, vv, cap0=tipb, cap1=tipt)
    # ring_mesh u = around, v = along; the wood texture runs grain along its u -> swap uv
    uvl = st.data.uv_layers.active.data
    for l in uvl:
        l.uv = (l.uv.y, l.uv.x)
    # ---- grip wrap (vine) with whipped ends and tie-off tails
    gz = [(-0.052 + 0.108 * k / 12.0) for k in range(13)]
    grings = [bow_ring(z, 12, 0.0024) for z in gz]
    gw = ring_mesh(grings, wrap, "gripwrap", True, [i / 12.0 for i in range(13)])
    uvl = gw.data.uv_layers.active.data
    for l in uvl:
        l.uv = (l.uv.y, l.uv.x)
    for z in (-0.054, -0.049, 0.053, 0.058):
        pts = bow_ring(z, 14, 0.0036)
        tube(pts + [pts[0]], 0.0019, wrap, 5, "whip", caps=False, us=40)
    c, T, N = bow_frame(0.05)
    hw, ht, _ = bow_dims(0.05)
    kp = c + Vector((hw + 0.004, 0, 0)) + N * 0.002
    ell_uv(kp, ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.0042, 0.0050, 0.0048), wrap, 8, 6, "knot")
    tail1 = [kp + Vector((0.002, 0.0, -0.001)), kp + Vector((0.010, -0.002, -0.009)), kp + Vector((0.016, -0.001, -0.022)),
             kp + Vector((0.019, 0.003, -0.036))]
    tube(tail1, lambda t: 0.0021 * (1 - 0.5 * t), wrap, 5, "tail1", us=40)
    tail2 = [kp + Vector((0.001, 0.002, 0.001)), kp + Vector((0.008, 0.006, 0.008)), kp + Vector((0.013, 0.004, 0.019))]
    tube(tail2, lambda t: 0.0019 * (1 - 0.5 * t), wrap, 5, "tail2", us=40)
    c2, T2, N2 = bow_frame(-0.05)
    kp2 = c2 - Vector((bow_dims(-0.05)[0] + 0.0035, 0, 0))
    ell_uv(kp2, ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.0036, 0.0042, 0.0045), wrap, 8, 6, "knot2")
    tail3 = [kp2 + Vector((-0.002, 0, 0)), kp2 + Vector((-0.010, -0.003, -0.006)), kp2 + Vector((-0.017, -0.002, -0.018))]
    tube(tail3, lambda t: 0.0019 * (1 - 0.5 * t), wrap, 5, "tail3", us=40)
    # ---- nock loops + string (straight, on the belly side of both nocks)
    ys = None
    for sgn in (-1, 1):
        z = 0.578 * sgn
        pts = bow_ring(z, 12, 0.0015)
        tube(pts + [pts[0]], 0.0016, strm, 4, "nockloop", caps=False, us=80)
        c, T, N = bow_frame(z)
        bel = c - N * (bow_dims(z)[1] + 0.0015)
        ys = bel.y if ys is None else min(ys, bel.y)
        pts2 = bow_ring(z + 0.007 * sgn, 12, 0.0012)
        tube(pts2 + [pts2[0]], 0.0013, strm, 4, "nockwrap", caps=False, us=80)
    zz = [-0.578, -0.30, -0.062, -0.05, 0.0, 0.05, 0.062, 0.30, 0.578]
    spts = [Vector((0.0, ys, z)) for z in zz]
    def srad(t):
        z = -0.578 + 1.156 * t
        return 0.0023 if abs(z) < 0.05 else (0.0013 + 0.001 * max(0.0, 1 - (abs(z) - 0.05) / 0.012) if abs(z) < 0.062 else 0.0013)
    tube(spts, srad, strm, 5, "string", us=120)
    ell_uv(Vector((0.0, ys, 0.014)), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.0033, 0.0033, 0.0030), strm, 8, 5, "nockpt")
    finish("bow")


def T_leaf_vane(seed=921, H=64, W=128):
    u, v = grid(H, W)                                    # u along the vane, v from shaft (0) to edge (1)
    veins = np.exp(-((np.mod(u * 7 + v * 1.2, 1.0) - 0.5) / 0.03) ** 2) * sst(0.1, 0.3, v)
    rib = np.exp(-(v / 0.06) ** 2)
    blot = fn2(H, W, 8, 14, seed)
    base = lerp(np.array((0.40, 0.42, 0.20), np.float32), np.array((0.52, 0.42, 0.24), np.float32), sst(-0.6, 1.4, blot + 1.2 * v))
    val = 1 - 0.06 * veins + 0.15 * rib + 0.05 * fn2(H, W, 1.2, 8, seed + 1)
    col = base * val[..., None]
    col = lerp(col, col * 0.7, sst(0.82, 1.0, v) * 0.6)  # dried, darker trimmed edge
    return np.clip(col, 0, 1), 0.3 * veins + 0.8 * rib

def worley(H, W, n, seed):
    """Nearest / second-nearest distances (px) and cell id to n random points (tileable)."""
    rng = np.random.default_rng(seed)
    pts = rng.random((n, 2)) * (W, H)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d1 = np.full((H, W), 1e9, np.float32); d2 = np.full((H, W), 1e9, np.float32); cid = np.zeros((H, W), np.int32)
    for k, (px, py) in enumerate(pts):
        dx = np.abs(xx - px); dx = np.minimum(dx, W - dx)
        dy = np.abs(yy - py); dy = np.minimum(dy, H - dy)
        d = np.hypot(dx, dy)
        closer = d < d1
        d2 = np.where(closer, d1, np.minimum(d2, d))
        cid = np.where(closer, k, cid)
        d1 = np.where(closer, d, d1)
    return d1, d2, cid

def T_flint(seed=922, S=128):
    """Knapped flint: flake-scar cells with ridges between them, ripple marks inside each scar."""
    rng = np.random.default_rng(seed)
    d1, d2, cid = worley(S, S, 30, seed)
    shade = rng.uniform(-1, 1, 30)[cid]
    ridge = np.exp(-((d2 - d1) / 1.2) ** 2)
    ripple = np.sin(d1 * 1.3) * 0.5 + 0.5
    n1 = fn2(S, S, 12, 12, seed + 1)
    base = lerp(np.array((0.17, 0.16, 0.15), np.float32), np.array((0.34, 0.30, 0.25), np.float32), sst(-1.2, 1.2, shade + 0.6 * n1))
    col = base * (1 + 0.05 * ripple + 0.12 * ridge)[..., None]
    h = -0.6 * d1 / 10.0 + 0.15 * ripple + 0.8 * ridge
    return np.clip(col, 0, 1), h

def m_arrow():
    """Stone-tipped arrow: peeled shoot shaft, knapped flint head lashed into a split, three trimmed leaf
    vanes, sinew whippings, cut nock. Points along +Y (it is also the flying projectile)."""
    begin(921)
    shrgb, shh = _tc("arrowshaft", lambda: T_wood((0.74, 0.60, 0.40), 923, weather=0.15, rings=6.0, knots=1, cracks=1, S=256))
    shaft = tmat("arrow_shaft", shrgb, shh, rough=0.6, nstr=0.8)
    lrgb, lh = _tc("vane", T_leaf_vane)
    vane = tmat("arrow_vane", lrgb, lh, rough=0.75, nstr=0.8, double=True)
    frgb, fh = _tc("flint", T_flint)
    flint = tmat("arrow_flint", frgb, fh, rough=0.5, nstr=1.0)
    snrgb, snh = _tc("sinew", lambda: T_wrap(30, (0.72, 0.62, 0.45), 924, H=32, W=256))
    sinew = tmat("arrow_sinew", snrgb, snh, rough=0.7, nstr=1.4)
    R = 0.0042
    tube([Vector((0, y, 0)) for y in (-0.346, -0.2, 0.0, 0.2, 0.336)], lambda t: R * (1.0 - 0.12 * t), shaft, 6, "shaft", us=4.0)
    # nock: two prongs either side of the cut slot
    for sx in (-1, 1):
        ell_uv(Vector((sx * 0.0024, -0.3485, 0)), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.0016, 0.004, 0.0036), shaft, 6, 4, "nock")
    # whippings
    for (y0, y1) in ((-0.318, -0.306), (-0.222, -0.212), (0.316, 0.333)):
        rr = R * 1.0 + 0.0009
        tube([Vector((0, y0, 0)), Vector((0, y1, 0))], rr, sinew, 6, "whip", us=1.0 / 0.012)
    # leaf vanes (three, 120 deg apart; one cock vane straight up along +x as in the base layout)
    for k in range(3):
        a = k / 3 * 2 * math.pi
        rad = Vector((math.cos(a), 0, math.sin(a))); tng = Vector((-math.sin(a), 0, math.cos(a)))
        def vp(t, s, rad=rad, tng=tng, k=k):
            y = -0.312 + 0.094 * t
            hgt = 0.0256 * min(1.0, sst(0.0, 0.06, t) ** 0.5 * ((1 - t) / 0.94) ** 0.55) * (1 - 0.15 * t) + 0.0010
            q = (s + 1) * 0.5
            jag = 0.0012 * math.sin(t * 37 + k) * q ** 4
            r = R * 0.9 + q * (hgt + jag)
            return Vector((0, y, 0)) + rad * r + tng * (0.0035 * q * q * (0.5 - t))
        blade(vp, 7, 3, vane, "vane")
    # knapped flint head (leaf-shaped, lenticular section, faceted)
    rng = random.Random(925)
    segs, cols = 9, 6
    verts, faces, fuv = [], [], []
    top, bot = [], []
    for i in range(segs + 1):
        t = i / segs
        y = 0.322 + 0.078 * t
        hw = 0.0158 * math.sin(math.pi * min(1.0, 0.12 + t * 0.95)) ** 0.8 * (1 - 0.35 * t) + 0.0006
        if t < 0.15:
            hw = 0.0042 + (0.0158 * 0.84 - 0.0042) * (t / 0.15)    # tang narrows into the split shaft
        xs_ = [(-1 + 2 * j / cols) * hw + (rng.uniform(-0.0005, 0.0005) if j in (0, cols) and 0 < i < segs else 0.0)
               for j in range(cols + 1)]
        for sgn, lst in ((1, top), (-1, bot)):
            row = []
            for j in range(cols + 1):
                s = -1 + 2 * j / cols
                th = 0.0036 * (1 - s * s) ** 0.6 * (1 - 0.6 * t) + 0.0002
                jit = rng.uniform(-0.0004, 0.0004) if 0 < j < cols and 0 < i < segs else 0.0
                row.append(len(verts)); verts.append(Vector((xs_[j], y, sgn * (th + jit) if 0 < j < cols else 0.0)))
            lst.append(row)
    for i in range(segs):
        for j in range(cols):
            a, b, c, d = top[i][j], top[i][j + 1], top[i + 1][j + 1], top[i + 1][j]
            faces.append((a, b, c, d)); fuv.append(((j / cols, i / segs), ((j + 1) / cols, i / segs), ((j + 1) / cols, (i + 1) / segs), (j / cols, (i + 1) / segs)))
            a, b, c, d = bot[i][j], bot[i + 1][j], bot[i + 1][j + 1], bot[i][j + 1]
            faces.append((a, b, c, d)); fuv.append(((j / cols, i / segs), (j / cols, (i + 1) / segs), ((j + 1) / cols, (i + 1) / segs), ((j + 1) / cols, i / segs)))
    hd = mk(verts, faces, flint, "head", False, fuv=fuv)
    bm = bmesh.new(); bm.from_mesh(hd.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bm.to_mesh(hd.data); bm.free()
    recalc_normals(hd)
    finish("arrow")


# ====================================================================== FISHING ROD

def T_sapling(seed=931, H=64, W=1024, nodes=(0.17, 0.33, 0.52, 0.68, 0.81, 0.92)):
    rng = np.random.default_rng(seed)
    u, v = grid(H, W)                                    # u: butt (0) -> tip (1), v: around
    fib = fn2(H, W, 0.8, 40, seed)
    pn = fn2(H, W, 5, 70, seed + 1) + 0.5 * fn2(H, W, 2, 25, seed + 2)
    bark = sst(0.85, 1.05, pn)
    wood = np.array((0.78, 0.67, 0.50), np.float32); barkc = np.array((0.33, 0.27, 0.20), np.float32)
    val = 1 + 0.07 * fib + 0.05 * fn2(H, W, 20, 200, seed + 3)
    h = 0.4 * fib + 1.2 * bark
    lent = np.zeros((H, W), np.float32)                  # lenticels on the bark strips
    for _ in range(260):
        stamp_blob(lent, rng.random() * W, rng.random() * H, 1.0, 1.0)
    for nu in nodes:                                     # nodes: dark ring + bud scar on one side
        d = np.minimum(abs(u - nu), 1 - abs(u - nu)) * W
        ring = np.exp(-(d / 2.5) ** 2)
        cv = rng.random()
        dv = np.minimum(abs(v - cv), 1 - abs(v - cv)) * H
        knot = np.exp(-((d / 3.0) ** 2 + (dv / 4.0) ** 2))
        val -= 0.18 * ring + 0.45 * knot; h += 1.0 * ring - 1.2 * knot
    grime = sst(0.1, 0.0, u) * 0.3
    col = lerp(wood, barkc, bark) * val[..., None]
    col = lerp(col, col * 0.75, np.clip(lent * 0.6 * bark + grime, 0, 1))
    return np.clip(col, 0, 1), h

def m_rod():
    """Peeled sapling rod (natural taper, nodes, bark strips), vine-wrapped grip, salvaged red plastic spool
    on a wooden axle peg with a crank knob, wire guides bound with thread, line tied off at the tip with
    a split-shot and hook. Handle along +Y, fist at y = 0.35."""
    begin(931)
    prgb, ph = _tc("sapling", T_sapling)
    pole_m = tmat("rod_pole", prgb, ph, rough=0.7, nstr=1.4)
    vrgb, vh = _tc("rodwrap", lambda: T_wrap(48, (0.38, 0.35, 0.20), 932))
    vine = tmat("rod_vine", vrgb, vh, rough=0.85, nstr=2.0)
    rrgb, rh = _tc("redplastic", lambda: T_flat((0.62, 0.10, 0.07), 933, S=128, var=0.05, fine=0.03))
    red = tmat("rod_spool", rrgb, rh, rough=0.42, nstr=0.12)
    lrgb, lh = _tc("rodline", lambda: T_wrap(90, (0.84, 0.83, 0.76), 934, H=32, W=512))
    linem = tmat("rod_line", lrgb, lh, rough=0.5, nstr=1.0)
    steel = plain("rod_wire", (0.55, 0.55, 0.56), 0.35, 1.0)
    thread = plain("rod_thread", (0.12, 0.09, 0.07), 0.8)
    lead = plain("rod_lead", (0.35, 0.36, 0.38), 0.5, 0.6)
    # ---- pole
    NP = 34
    def pole_p(t):
        return Vector((0.0032 * math.sin(t * 2.3 + 0.4), -0.15 + 1.5 * t, -0.010 * t * t + 0.0025 * math.sin(t * 5.0)))
    nodes = (0.17, 0.33, 0.52, 0.68, 0.81, 0.92)
    def pole_r(t):
        r = 0.0176 * (1 - t) + 0.0056 * t
        for nu in nodes:
            r *= 1 + 0.07 * math.exp(-((t - nu) / 0.012) ** 2)
        return r
    ts = sorted(set([k / NP for k in range(NP + 1)] + list(nodes)))
    pts = [pole_p(t) for t in ts]
    o = tube(pts, lambda tt: pole_r(tt), pole_m, 8, "pole", us=1.0 / 1.5, uoff=0.0)
    # tube() evaluates r(t) at normalised arc length; ts is close to that already (nearly straight pole)
    def t_of_y(y):
        return (y + 0.15) / 1.5
    # ---- grip wrap
    gt = [t_of_y(0.24 + 0.22 * k / 10.0) for k in range(11)]
    tube([pole_p(t) for t in gt], lambda tt: pole_r(gt[0] + (gt[-1] - gt[0]) * tt) + 0.0026, vine, 10, "gripwrap", caps=False, us=1.0 / 0.22, uoff=0.0)
    for y in (0.238, 0.462):
        t = t_of_y(y); c = pole_p(t); r = pole_r(t) + 0.0036
        ring = [c + Vector((math.cos(a) * r, 0, math.sin(a) * r)) for a in [2 * math.pi * k / 12 for k in range(13)]]
        tube(ring, 0.0021, vine, 5, "whip", caps=False, us=40)
    # ---- spool on an axle peg through the pole at y = 0.1
    Y0 = 0.1
    cpole = pole_p(t_of_y(Y0))
    peg = tube([Vector((-0.0178, Y0, cpole.z)), Vector((0.0865, Y0, cpole.z))], 0.0056, pole_m, 8, "axle", us=4.0)
    sp = [(0.0058, 0.021), (0.044, 0.021), (0.0478, 0.0225), (0.0482, 0.0255), (0.0462, 0.028), (0.0165, 0.028),
          (0.0165, 0.072), (0.0462, 0.072), (0.0482, 0.0745), (0.0478, 0.0775), (0.044, 0.079), (0.0058, 0.079)]
    spool = lathe(sp, 20, red, "spool", smooth=True, uv_unit=True)
    for p in spool.data.polygons:
        p.use_smooth = True
    ln = [(0.0163, 0.0282), (0.0302, 0.0286), (0.0328, 0.0325), (0.0336, 0.05), (0.0328, 0.0675), (0.0302, 0.0714), (0.0163, 0.0718)]
    wound = lathe(ln, 20, linem, "wound", uv_unit=True)
    uvl = wound.data.uv_layers.active.data
    for l in uvl:
        l.uv = (l.uv.y * 3.0, l.uv.x)
    M = Matrix.Translation((0, Y0, cpole.z)) @ Matrix.Rotation(math.pi / 2, 4, "Y")
    for ob in (spool, wound):
        place_m(ob, M)
    # crank knob on the outer flange
    tube([Vector((0.0785, Y0 + 0.031, cpole.z)), Vector((0.0868, Y0 + 0.031, cpole.z))], 0.0042, pole_m, 8, "crank", us=10.0)
    # lashing that holds the axle in its hole
    t0 = t_of_y(Y0)
    helix(pole_p(t_of_y(Y0 - 0.017)), pole_p(t_of_y(Y0 + 0.017)), pole_r(t0) + 0.0015, 4.5, 0.0017, vine, 4, 8, "axlelash")
    # ---- guides (wire loops facing +x) with thread bindings
    gys = (0.53, 0.80, 1.04, 1.24)
    gcs = []
    for gy in gys:
        t = t_of_y(gy); c = pole_p(t); r = pole_r(t)
        gc = c + Vector((r + 0.0058, 0, 0)); gcs.append(gc)
        loop = [gc + Vector((math.cos(a) * 0.0032, 0, math.sin(a) * 0.0032)) for a in [2 * math.pi * k / 8 for k in range(9)]]
        tube(loop, 0.00075, steel, 4, "guide", caps=False)
        for dy in (-1, 1):
            tube([gc + Vector((-0.0032, 0, 0)), c + Vector((r + 0.0004, dy * 0.009, 0))], 0.0007, steel, 4, "foot")
        tube([pole_p(t_of_y(gy - 0.012)), pole_p(t_of_y(gy + 0.012))], r + 0.0009, thread, 8, "bind", us=20.0)
    # ---- line: spool top -> guides -> over the tip -> split shot + hook hanging under the tip
    tip = pole_p(1.0)
    lp = [Vector((0.05, Y0, cpole.z + 0.0338))] + [g + Vector((0.0, 0, -0.0022)) for g in gcs] + [tip + Vector((0.0, 0.0, 0.0062))]
    tube(lp, 0.00055, linem, 3, "line", caps=False, us=200)
    tube([pole_p(t_of_y(1.338)), pole_p(t_of_y(1.346))], pole_r(1.0) + 0.0005, thread, 8, "tipwrap", caps=False, us=20.0)
    hang = [tip + Vector((0.0, 0.004, 0.0062)), tip + Vector((0.0, 0.0065, 0.0)), tip + Vector((0.0, 0.0068, -0.012)), tip + Vector((0.0, 0.0068, -0.026))]
    tube(hang, 0.0005, linem, 3, "dangle", caps=False, us=200)
    sh = tip + Vector((0.0, 0.0068, -0.0215))
    ell_uv(sh, ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.0028, 0.0028, 0.0032), lead, 8, 6, "shot")
    hb = tip + Vector((0.0, 0.0068, -0.026))
    hook = [hb + Vector((0, 0, 0)), hb + Vector((0, 0, -0.008)), hb + Vector((0, 0.0012, -0.0115)), hb + Vector((0, 0.0042, -0.0122)),
            hb + Vector((0, 0.0062, -0.0098)), hb + Vector((0, 0.0062, -0.0068))]
    tube(hook, 0.0006, steel, 4, "hook")
    finish("rod")


# ====================================================================== MAP (folded, hand drawn)

def _arc(c, r, a0, a1, n):
    return [Vector((0.0, c[0] + r * math.cos(a0 + (a1 - a0) * k / n), c[1] + r * math.sin(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]

def _line(p0, p1, n, sag=0.0):
    out = []
    for k in range(n + 1):
        f = k / n
        out.append(Vector((0.0, p0[0] + (p1[0] - p0[0]) * f, p0[1] + (p1[1] - p0[1]) * f + sag * 4 * f * (1 - f))))
    return out

def map_path():
    """Centre-line (y, z) of the accordion-folded sheet: hanging end panel, two open panels, folded stack
    with the top panel lifted. Returns (points, indices of the fold rows)."""
    P = []
    folds = []
    def add(seq):
        for p in seq:
            if P and (p - P[-1]).length < 1e-7:
                continue
            P.append(p)
    add(_line((-0.265, -0.047), (-0.163, -0.0195), 6, 0.003)); folds.append(len(P) - 1)
    add(_line((-0.163, -0.0195), (-0.058, -0.0062), 6, 0.0025)); folds.append(len(P) - 1)
    add(_line((-0.058, -0.0062), (0.0446, -0.0062), 6, 0.0012)); folds.append(len(P) - 1)
    rr = 0.0025
    add(_arc((0.0446, -0.0062 + rr), rr, -math.pi / 2, math.pi / 2, 5)); folds.append(len(P) - 3)
    add(_line((0.0446, -0.0062 + 2 * rr), (-0.0565, -0.0062 + 2 * rr), 4))
    c4 = (-0.0565, -0.0062 + 3 * rr)
    add(_arc(c4, rr, -math.pi / 2, -math.pi / 2 - math.radians(155), 6)); folds.append(len(P) - 4)
    a = math.radians(25)
    p0 = P[-1]
    d = Vector((0.0, math.cos(a), math.sin(a)))
    nrm = Vector((0.0, -math.sin(a), math.cos(a)))
    for k in range(1, 7):
        f = k / 6
        P.append(p0 + d * (0.101 * f) + nrm * (0.004 * 4 * f * (1 - f)))
    return P, folds

def T_mapdraw(H=512, W=1024, seed=941, fold_u=()):
    """Hand-drawn chart in sepia ink on rag paper: islands with washes and water-lines, reefs, mountains,
    palms, compass rose, dotted route to a red X, scribbled labels, a double border, fold wear."""
    rng = np.random.default_rng(seed)
    col, h = T_paper(H, W, seed, base=(0.85, 0.78, 0.60), age=1.0)
    u, v = grid(H, W)
    X = u * W; Y = v * H
    ink = np.zeros((H, W), np.float32); red = np.zeros((H, W), np.float32)
    land = np.zeros((H, W), np.float32); shallow = np.zeros((H, W), np.float32)
    isl = [(300, 300, 92, 1), (125, 118, 40, 2), (470, 105, 52, 3), (905, 250, 72, 4), (720, 380, 30, 5), (600, 210, 16, 6), (210, 440, 14, 7)]
    coasts = []
    for (cx, cy, R, s) in isl:
        r2 = np.random.default_rng(seed + s)
        amps = [(k, r2.uniform(0.05, 0.22) / (1 + 0.25 * k), r2.uniform(0, 6.28)) for k in range(2, 9)]
        def rf(th, amps=amps, R=R):
            out = 1.0
            for k, a, p in amps:
                out = out + a * np.sin(k * th + p)
            return R * out
        dx, dy = X - cx, Y - cy
        th = np.arctan2(dy, dx); d = np.hypot(dx, dy); rr = rf(th)
        land = np.maximum(land, sst(1.0, -1.0, d - rr))
        for kk, k in enumerate((1.10, 1.22, 1.36)):
            ln = np.exp(-((d - rr * k) / 0.7) ** 2) * (0.75 - 0.18 * kk)
            ink = np.maximum(ink, ln * (0.5 + 0.5 * sst(-0.5, 0.8, fn2(H, W, 3, 3, seed + s * 7 + kk))))
        shallow = np.maximum(shallow, sst(1.45, 1.0, d / np.maximum(rr, 1)) * (1 - sst(1.0, -1.0, d - rr)))
        ths = np.linspace(0, 2 * math.pi, 160)
        pts = [(cx + float(rf(t)) * math.cos(t), cy + float(rf(t)) * math.sin(t)) for t in ths]
        coasts.append(pts)
        polyline(ink, pts, 1.5, 1.0)
        for _ in range(int(R / 7)):                           # mountains (^) and palms (*)
            a_ = r2.uniform(0, 6.28); f_ = r2.uniform(0.0, 0.6)
            px, py = cx + math.cos(a_) * float(rf(a_)) * f_, cy + math.sin(a_) * float(rf(a_)) * f_
            if r2.random() < 0.6:
                sz = r2.uniform(5, 9)
                polyline(ink, [(px - sz, py - sz * 0.6), (px - sz * 0.1, py + sz * 0.7), (px + sz * 0.9, py - sz * 0.6)], 1.2, 0.9)
                polyline(ink, [(px - sz * 0.1, py + sz * 0.7), (px + sz * 0.3, py - sz * 0.2)], 0.9, 0.6)
            else:
                polyline(ink, [(px, py - 6), (px + 1, py + 3)], 1.0, 0.85)
                for b in range(4):
                    ang = 0.6 + b * 0.65
                    polyline(ink, [(px + 1, py + 3), (px + 1 + 5 * math.cos(ang), py + 3 + 3 * math.sin(ang))], 0.9, 0.8)
    for _ in range(18):                                       # reef crosses and dotted shoals
        px, py = rng.uniform(20, W - 20), rng.uniform(20, H - 20)
        if land[int(py), int(px)] > 0.1:
            continue
        sz = rng.uniform(2.5, 4)
        polyline(ink, [(px - sz, py - sz), (px + sz, py + sz)], 1.0, 0.8)
        polyline(ink, [(px - sz, py + sz), (px + sz, py - sz)], 1.0, 0.8)
    for _ in range(140):
        px, py = rng.uniform(150, 560), rng.uniform(380, 500)
        stamp_blob(ink, px, py, 0.8, 0.8)
    for _ in range(30):                                       # wave marks
        px, py = rng.uniform(20, W - 30), rng.uniform(20, H - 20)
        if land[int(py), int(px)] > 0.05 or shallow[int(py), int(px)] > 0.2:
            continue
        polyline(ink, [(px + k * 2.0, py + 2.2 * math.sin(k * 1.2)) for k in range(8)], 0.9, 0.55)
    # compass rose
    cx, cy, R = 560, 400, 46
    th = np.linspace(0, 2 * math.pi, 90)
    polyline(ink, [(cx + R * math.cos(t), cy + R * math.sin(t)) for t in th], 1.2, 0.9)
    polyline(ink, [(cx + R * 0.86 * math.cos(t), cy + R * 0.86 * math.sin(t)) for t in th], 0.9, 0.7)
    for k in range(8):
        a = k * math.pi / 4 + math.pi / 2
        L = R * (1.25 if k % 2 == 0 else 0.7)
        tipp = (cx + L * math.cos(a), cy + L * math.sin(a))
        for s in (-1, 1):
            b = a + s * math.pi / 2
            polyline(ink, [(cx + 5 * math.cos(b), cy + 5 * math.sin(b)), tipp], 1.1, 0.95)
    nx, ny = cx, cy + R * 1.25 + 10
    polyline(ink, [(nx - 4, ny), (nx - 4, ny + 11), (nx + 4, ny), (nx + 4, ny + 11)], 1.4, 1.0)
    # route from the raft sketch to the X
    rx, ry = 70, 430
    polyline(ink, [(rx - 9, ry - 5), (rx + 9, ry - 5), (rx + 9, ry + 5), (rx - 9, ry + 5)], 1.2, 1.0, closed=True)
    for k in range(-2, 3):
        polyline(ink, [(rx + k * 4, ry - 5), (rx + k * 4, ry + 5)], 0.8, 0.7)
    xx, xy = 330, 318
    route = []
    for k in range(60):
        f = k / 59
        bx_ = (1 - f) ** 2 * rx + 2 * f * (1 - f) * 190 + f * f * xx
        by_ = (1 - f) ** 2 * ry + 2 * f * (1 - f) * 470 + f * f * xy
        route.append((bx_ + 4 * math.sin(f * 9), by_))
    dashed(red, route[3:-4], 1.6, 7, 5, 1.0)
    for s in (-1, 1):
        polyline(red, [(xx - 9, xy - 9 * s), (xx + 9, xy + 9 * s)], 2.6, 1.0)
    # labels, scale bar, border, faint pencil grid
    for (lx, ly, ll) in ((240, 420, 120), (90, 60, 90), (430, 40, 110), (840, 140, 140), (650, 330, 80), (760, 470, 150), (380, 240, 70)):
        scribble(ink, lx, ly, ll, 6.0, rng, 1.0, 0.9)
    polyline(ink, [(60, 30), (160, 30)], 1.2, 0.9)
    for k in range(5):
        polyline(ink, [(60 + 25 * k, 26), (60 + 25 * k, 34)], 1.0, 0.9)
    for ins in (16, 22):
        polyline(ink, [(ins, ins), (W - ins, ins), (W - ins, H - ins), (ins, H - ins)], 1.3 if ins == 16 else 0.8, 0.9, closed=True)
    grid_l = (np.exp(-((np.mod(X, 128) - 64) / 0.6) ** 2) + np.exp(-((np.mod(Y, 128) - 64) / 0.6) ** 2)) * 0.18
    # ink density varies (pen pressure, fading)
    dens = 0.72 + 0.2 * sst(-1.5, 1.5, fn2(H, W, 25, 25, seed + 50))
    paper = col.copy()
    col = lerp(col, col * np.array((0.86, 0.8, 0.55), np.float32), land * 0.55)
    col = lerp(col, col * np.array((0.84, 0.9, 0.88), np.float32), shallow * 0.5)
    col = lerp(col, np.array((0.40, 0.36, 0.30), np.float32), grid_l)
    col = lerp(col, np.array((0.17, 0.11, 0.06), np.float32), np.clip(ink * dens, 0, 1))
    col = lerp(col, np.array((0.52, 0.12, 0.07), np.float32), np.clip(red * dens, 0, 1))
    # fold wear: creases (dark line + light rubbed band) across at the folds and along the middle
    cre = np.zeros((H, W), np.float32); rub = np.zeros((H, W), np.float32)
    for fu in fold_u:
        d = np.abs(X - fu * W)
        cre = np.maximum(cre, np.exp(-(d / 0.9) ** 2)); rub = np.maximum(rub, np.exp(-(d / 5.0) ** 2))
    d = np.abs(Y - H * 0.5)
    cre = np.maximum(cre, np.exp(-(d / 0.9) ** 2)); rub = np.maximum(rub, np.exp(-(d / 5.0) ** 2))
    col = lerp(col, paper * 1.04, rub * 0.45)
    col = col * (1 - 0.3 * cre)[..., None]
    h = h + 1.5 * cre - 0.3 * rub
    return np.clip(col, 0, 1), h, np.clip(ink, 0, 1)

def m_map():
    """Hand-drawn sea chart on rag paper, accordion folded: the end panel hangs, two panels lie open,
    the rest is still folded with its top panel lifted; lengthwise centre crease."""
    begin(941)
    P, folds = map_path()
    L = [0.0]
    for i in range(1, len(P)):
        L.append(L[-1] + (P[i] - P[i - 1]).length)
    fu = [L[i] / L[-1] for i in folds]
    def mk_tex():
        c, h, ink = T_mapdraw(fold_u=fu)
        bc, bh = T_paper(512, 1024, 942, base=(0.84, 0.77, 0.60))
        bc = lerp(bc, bc * 0.82, ink * 0.18)               # ink faintly shows through
        return c, h, bc, bh
    c, h, bc, bh = _tc("maptex", mk_tex)
    front = tmat("map_front", c, h, rough=0.85, nstr=0.9)
    back = tmat("map_back", bc, bh, rough=0.88, nstr=0.9)
    xs = [-0.16, -0.135, -0.105, -0.075, -0.045, -0.018, 0.0, 0.018, 0.045, 0.075, 0.105, 0.135, 0.16]
    def off(s, x):
        tent = 0.0045 * (1 - abs(x) / 0.16) ** 1.2
        wav = 0.0012 * math.sin(s * 31 + x * 20) * (abs(x) / 0.16)
        curl = 0.0 if s > 0.03 else 0.004 * ((0.03 - s) / 0.03) ** 2 * (abs(x) / 0.16) ** 2
        return Vector((0.0, 0.0, tent + wav + curl))
    sheet2(P, (1, 0, 0), xs, front, back, 0.0006, "map", off)
    finish("map")


# ====================================================================== NOTE SCROLL (world prop, lies on the ground)

def T_notepaper(H=256, W=512, seed=951, lines=11, margin=0.08):
    rng = np.random.default_rng(seed)
    col, h = T_paper(H, W, seed, base=(0.88, 0.82, 0.66), age=0.8)
    ink = np.zeros((H, W), np.float32)
    for k in range(lines):
        y = H * (1 - margin) - k * (H * (1 - 2 * margin) / (lines - 1))
        ll = W * rng.uniform(0.55, 0.84)
        scribble(ink, W * 0.08, y, ll, H * 0.022, rng, 1.0, 0.95)
    dens = 0.75 + 0.2 * sst(-1.5, 1.5, fn2(H, W, 20, 20, seed + 5))
    col = lerp(col, np.array((0.13, 0.11, 0.12), np.float32), np.clip(ink * dens, 0, 1))
    return np.clip(col, 0, 1), h

def m_note_scroll():
    """A rolled note tied with a cord and knot, lying on the ground next to a loose, curling handwritten
    page. Origin on the ground."""
    begin(951)
    def tex():
        a = T_notepaper(256, 512, 951, lines=10)
        b = T_paper(256, 512, 952, base=(0.87, 0.81, 0.65), age=0.7)
        c = T_notepaper(256, 512, 953, lines=12, margin=0.1)
        return a, b, c
    (rc, rh), (bc, bh), (pc, ph) = _tc("notetex", tex)
    roll_f = tmat("note_inside", rc, rh, rough=0.85, nstr=0.8)
    roll_b = tmat("note_outside", bc, bh, rough=0.87, nstr=0.8)
    page_f = tmat("note_page", pc, ph, rough=0.85, nstr=0.8)
    crgb, chh = _tc("notecord", lambda: T_rope((0.55, 0.18, 0.12), 954, S=128, twists=6, strands=2))
    cord = tmat("note_cord", crgb, chh, rough=0.85, nstr=1.4)
    # roll: spiral of one sheet around X (outer r 0.03 -> inner 0.015), outer end lies flat on the ground
    CZ = 0.0302
    P = []
    for k in range(8):                                  # short tongue on the ground (+y), lifting at its edge
        f = k / 7
        P.append(Vector((0.0, 0.034 - 0.034 * f, 0.0003 + 0.003 * (1 - f) ** 2)))
    turns, segs = 2.25, 18
    N = int(turns * segs)
    for k in range(1, N + 1):
        f = k / N
        ph_ = f * turns * 2 * math.pi
        r = 0.0300 - 0.0145 * f
        P.append(Vector((0.0, -r * math.sin(ph_), CZ - r * math.cos(ph_))))
    xs = [-0.13 + 0.26 * k / 8 for k in range(9)]
    def off(s, x):
        return Vector((0.0, 0.0, 0.0006 * math.sin(x * 40 + s * 9)))
    # path runs from the tongue into the roll; xa = -X makes the written (front) face point up on the tongue
    sheet2(P, (-1, 0, 0), xs, roll_f, roll_b, 0.0006, "roll", off)
    # tie: two turns of cord around the middle + knot on top with two short tails
    for k, dx in enumerate((-0.0035, 0.0035)):
        ring = []
        for j in range(21):
            a = 2 * math.pi * j / 20
            ring.append(Vector((dx + 0.0006 * math.sin(a * 2 + k), 0.0315 * math.sin(a), CZ - 0.0315 * math.cos(a))))
        tube(ring, 0.0016, cord, 5, "tie", caps=False, us=60)
    kp = Vector((0.0, 0.0, CZ + 0.0322))
    ell_uv(kp, ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.0062, 0.0042, 0.0032), cord, 8, 6, "knot")
    for sgn in (-1, 1):
        tail = [kp + Vector((0.003 * sgn, 0.002, 0.0)), kp + Vector((0.008 * sgn, 0.012, -0.002)), kp + Vector((0.012 * sgn, 0.022, -0.009)),
                kp + Vector((0.015 * sgn, 0.029, -0.02)), kp + Vector((0.018 * sgn, 0.035, -0.0295))]
        tube(tail, lambda t: 0.0015 * (1 - 0.3 * t), cord, 5, "tail", us=60)
    # loose page lying next to the roll, edge curling up
    PL = []
    for k in range(11):
        f = k / 10
        y = -0.075 + 0.15 * f
        z = 0.0005 + 0.012 * sst(0.75, 1.0, f) ** 1.6 + 0.002 * sst(0.25, 0.0, f)
        PL.append(Vector((0.0, y, z)))
    pxs = [-0.095 + 0.19 * k / 6 for k in range(7)]
    def poff(s, x):
        return Vector((0.0, 0.0, 0.0012 * (1 + math.sin(x * 30 + 1.0)) * (abs(x) / 0.095) ** 2))
    page, _ = sheet2(PL, (1, 0, 0), pxs, page_f, roll_b, 0.0005, "page", poff)
    place_m(page, Matrix.Translation((0.06, 0.125, 0.0)) @ Matrix.Rotation(0.3, 4, "Z"))
    finish("note_scroll", (0, 0, 0))


# ====================================================================== BANDAGE

def T_bandend(S=256, seed=961, R0=0.012, R1=0.079, layers=26):
    """End face of a rolled bandage, polar-mapped: spiral layer lines, frayed fibres, slight soiling."""
    u, v = grid(S)
    x = (u - 0.5) * 2 * R1; y = (v - 0.5) * 2 * R1
    r = np.hypot(x, y); th = np.arctan2(y, x)
    ph = (r - R0) / (R1 - R0) * layers - th / (2 * math.pi)
    s = np.mod(ph, 1.0)
    gap = np.exp(-((s - 0.5) / 0.08) ** 2)
    fz = fn2(S, S, 1.5, 1.5, seed)
    base = np.array((0.90, 0.88, 0.82), np.float32)
    val = 1 - 0.28 * gap + 0.04 * fz - 0.05 * sst(0.5, 1.0, r / R1)
    col = base * val[..., None]
    return np.clip(col, 0, 1), -gap + 0.2 * fz

def T_gauze(S=256, seed=964, period=4, base=(0.90, 0.88, 0.80)):
    """Loose plain-weave cotton gauze: threads with see-through gaps, slubs, slight yellowing, few stains."""
    x = np.arange(S)[None, :].astype(np.float32); y = np.arange(S)[:, None].astype(np.float32)
    wob = fn2(S, S, 6, 6, seed) * 0.35
    tx = np.cos(math.pi * (x + wob) / period) ** 2; ty = np.cos(math.pi * (y - wob) / period) ** 2
    thread = np.clip(np.maximum(tx * (0.75 + 0.25 * ((x // period + y // period) % 2)), ty), 0, 1)
    hole = (1 - tx) * (1 - ty)
    slub = fn2(S, S, 0.8, 24, seed + 1) * 0.5 + fn2(S, S, 24, 0.8, seed + 2) * 0.5
    yel = sst(-0.5, 2.0, fn2(S, S, 50, 50, seed + 3))
    st = sst(2.3, 2.9, fn2(S, S, 14, 14, seed + 4))
    col = np.array(base, np.float32) * (0.82 + 0.18 * thread + 0.04 * slub)[..., None]
    col = col * (1 - 0.35 * hole)[..., None]
    col = lerp(col, col * np.array((0.97, 0.92, 0.8), np.float32), yel * 0.5)
    col = lerp(col, col * np.array((0.8, 0.62, 0.5), np.float32), st * 0.5)
    return np.clip(col, 0, 1), thread + 0.3 * slub

def m_bandage():
    """Rolled linen bandage: woven outer layer, spiral layers on the slightly telescoped ends, a loose tail
    peeling off tangentially with a frayed, curling end."""
    begin(961)
    lrgb, lh = _tc("bandgauze", T_gauze)
    linen = tmat("band_linen", lrgb, lh, rough=0.95, nstr=1.4, double=True)
    ergb, eh = _tc("bandend", T_bandend)
    endm = tmat("band_end", ergb, eh, rough=0.95, nstr=1.2)
    R0, R1, HZ = 0.012, 0.0790, 0.059
    n = 32
    # outer wall
    rings = []
    zs = [-HZ, -HZ * 0.6, -HZ * 0.2, HZ * 0.2, HZ * 0.6, HZ]
    for z in zs:
        rr = R1 * (1 + 0.006 * math.cos(z * 60))
        rings.append([Vector((math.cos(2 * math.pi * k / n) * rr, math.sin(2 * math.pi * k / n) * rr, z)) for k in range(n)])
    wall = ring_mesh(rings, linen, "wall", True, [(z + HZ) / (2 * HZ) * 1.2 for z in zs])
    uvl = wall.data.uv_layers.active.data
    for l in uvl:
        l.uv = (l.uv.x * 4.0, l.uv.y)
    # ends: annuli, layers slightly telescoped (z wobbles with radius), polar uv
    for sgn in (-1, 1):
        nr = 6
        verts, faces, fuv = [], [], []
        idx = []
        for i in range(nr + 1):
            f = i / nr
            r = R0 + (R1 - R0) * f
            row = []
            for k in range(n):
                a = 2 * math.pi * k / n
                dz = 0.0016 * math.sin(f * 9.0 + a) * f * (1 - f) * 4 - 0.0012 * (1 - f)
                z = sgn * (HZ + dz) if i < nr else sgn * HZ
                row.append(len(verts)); verts.append(Vector((math.cos(a) * r, math.sin(a) * r, z)))
            idx.append(row)
        for i in range(nr):
            for k in range(n):
                k2 = (k + 1) % n
                f = (idx[i][k], idx[i][k2], idx[i + 1][k2], idx[i + 1][k])
                if sgn > 0:
                    f = f[::-1]
                faces.append(f)
                fuv.append(tuple((0.5 + verts[q].x / (2 * R1), 0.5 + verts[q].y / (2 * R1)) for q in f))
        mk(verts, faces, endm, "end", True, fuv=fuv)
    # inner hole wall
    hr = [[Vector((math.cos(2 * math.pi * k / 16) * R0, math.sin(2 * math.pi * k / 16) * R0, z)) for k in range(16)] for z in (HZ - 0.0012, -HZ + 0.0012)]
    ring_mesh(hr, linen, "hole", True)
    # loose tail: leaves the roll tangentially at -y, runs toward +x, droops and twists, frayed end
    th0 = math.radians(-112)
    p0 = Vector((math.cos(th0) * R1, math.sin(th0) * R1, 0.0))
    t0 = Vector((-math.sin(th0), math.cos(th0), 0.0))
    path = [p0 - t0 * 0.012 + (p0.normalized() * -0.0004)]
    ctrl = [p0, p0 + t0 * 0.045, Vector((0.1, -0.097, -0.002)), Vector((0.14, -0.087, -0.007)), Vector((0.162, -0.073, -0.016))]
    for k in range(1, 15):
        f = k / 14 * (len(ctrl) - 1)
        i = min(int(f), len(ctrl) - 2); g = f - i
        a, b = ctrl[i], ctrl[i + 1]
        pa = ctrl[i - 1] if i > 0 else a * 2 - b
        pb = ctrl[i + 2] if i + 2 < len(ctrl) else b * 2 - a
        P = 0.5 * (2 * a + (-pa + b) * g + (2 * pa - 5 * a + 4 * b - pb) * g * g + (-pa + 3 * a - 3 * b + pb) * g ** 3)
        path.append(P)
    # sheet width runs along Z (roll height), tilting as the tail droops
    xs = [-0.054 + 0.108 * k / 6 for k in range(7)]
    verts, faces, fuv = [], [], []
    W = len(xs); N = len(path)
    Ls = [0.0]
    for i in range(1, N):
        Ls.append(Ls[-1] + (path[i] - path[i - 1]).length)
    rngt = random.Random(963)
    for i in range(N):
        f = Ls[i] / Ls[-1]
        T = (path[min(i + 1, N - 1)] - path[max(i - 1, 0)]).normalized()
        tw = math.radians(20) * sst(0.35, 1.0, f)
        up = Vector((0, 0, 1))
        side = T.cross(up).normalized()
        wdir = (up * math.cos(tw) + side * math.sin(tw)).normalized()
        nrm = T.cross(wdir).normalized()
        for j, x in enumerate(xs):
            sag = -0.005 * sst(0.4, 1.0, f) * (1 - x / 0.054) * 0.5
            wob = 0.0025 * math.sin(f * 12 + x * 70) * f
            fray = rngt.uniform(-0.004, 0.004) if i == N - 1 else 0.0
            verts.append(path[i] + wdir * x * (1 - 0.06 * f) + nrm * wob + Vector((0, 0, sag)) + T * fray)
    for i in range(N - 1):
        for j in range(W - 1):
            a = i * W + j
            faces.append((a, a + 1, a + W + 1, a + W))
            fuv.append(((Ls[i] * 6, j / (W - 1)), (Ls[i] * 6, (j + 1) / (W - 1)), (Ls[i + 1] * 6, (j + 1) / (W - 1)), (Ls[i + 1] * 6, j / (W - 1))))
    mk(verts, faces, linen, "tail", True, fuv=fuv)
    # loose threads at the frayed end
    for j in range(5):
        q = verts[(N - 1) * W + 1 + j]
        tube([q, q + Vector((0.004, -0.001, -0.002 - 0.001 * j)), q + Vector((0.007, 0.0, -0.004 - 0.0015 * j))], 0.0006, linen, 3, "thread", us=40)
    finish("bandage")


# ====================================================================== FLIPPERS

def T_finblade(seed=971, H=256, W=512):
    rng = np.random.default_rng(seed)
    u, v = grid(H, W)                                     # u: root -> trailing edge, v: across (s = 2v - 1)
    s = np.abs(v * 2 - 1)
    rail = sst(0.76, 0.86, s)
    rib = np.exp(-((s - 0.42) / 0.035) ** 2)
    blue = np.array((0.09, 0.27, 0.66), np.float32); railc = np.array((0.04, 0.07, 0.14), np.float32)
    col = lerp(blue, railc, rail)
    flow = fn2(H, W, 3, 120, seed)                        # moulding flow lines along the blade
    val = 1 + 0.02 * flow + 0.08 * rib * (1 - rail) + 0.04 * fn2(H, W, 40, 40, seed + 1)
    scr = np.zeros((H, W), np.float32)
    for _ in range(70):
        x0 = rng.random() * W; y0 = rng.random() * H; L = rng.uniform(8, 50); a = rng.normal(0, 0.35)
        polyline(scr, [(x0, y0), (x0 + L * math.cos(a), y0 + L * math.sin(a) * 0.6)], rng.uniform(0.6, 1.2), rng.uniform(0.3, 0.8))
    scuff = sst(0.9, 1.6, fn2(H, W, 10, 30, seed + 2)) * 0.6
    salt = np.zeros((H, W), np.float32)
    for _ in range(220):
        stamp_blob(salt, rng.random() * W * 0.35, rng.random() * H, rng.uniform(0.6, 2.0), rng.uniform(0.3, 1.0))
    col = col * val[..., None]
    col = lerp(col, col * 1.6 + 0.08, np.clip(scr * 0.6 + scuff * 0.35, 0, 1))
    col = lerp(col, np.array((0.78, 0.78, 0.74), np.float32), np.clip(salt * 0.45, 0, 0.8))
    rough = 0.34 + 0.25 * rail + 0.25 * np.clip(scuff + scr, 0, 1) + 0.2 * np.clip(salt, 0, 1)
    return np.clip(col, 0, 1), 0.8 * rib - 0.6 * scr + 0.08 * flow, np.clip(rough, 0, 1)

def T_rubber(seed=972, H=128, W=256, base=(0.05, 0.05, 0.055), ribs=0.0):
    u, v = grid(H, W)
    n = fn2(H, W, 2, 2, seed); big = fn2(H, W, 30, 30, seed + 1)
    rb = (np.sin(v * ribs * 2 * math.pi) * 0.5 + 0.5) if ribs else np.zeros((H, W), np.float32)
    dust = sst(1.4, 2.4, fn2(H, W, 12, 12, seed + 2)) * 0.25
    col = colr(1 + 0.08 * n + 0.1 * big + 0.25 * rb, base)
    col = lerp(col, np.array((0.42, 0.40, 0.36), np.float32), dust)
    return np.clip(col, 0, 1), 0.4 * n + 1.0 * rb

def _slab(top, bot, segs, ss, m, name):
    """Closed thin slab: top(t, s) / bot(t, s) surfaces over t in [0,1] and the given s list, side walls."""
    C = len(ss)
    V, F, UV = [], [], []
    T_ = [[None] * C for _ in range(segs + 1)]; B_ = [[None] * C for _ in range(segs + 1)]
    for i in range(segs + 1):
        t = i / segs
        for j, s in enumerate(ss):
            T_[i][j] = len(V); V.append(top(t, s))
            B_[i][j] = len(V); V.append(bot(t, s))
    def vv(s):
        return (s + 1) * 0.5
    for i in range(segs):
        t0, t1 = i / segs, (i + 1) / segs
        for j in range(C - 1):
            s0, s1 = ss[j], ss[j + 1]
            F.append((T_[i][j], T_[i][j + 1], T_[i + 1][j + 1], T_[i + 1][j])); UV.append(((t0, vv(s0)), (t0, vv(s1)), (t1, vv(s1)), (t1, vv(s0))))
            F.append((B_[i][j], B_[i + 1][j], B_[i + 1][j + 1], B_[i][j + 1])); UV.append(((t0, vv(s0)), (t1, vv(s0)), (t1, vv(s1)), (t0, vv(s1))))
        for j, e in ((0, 0.0), (C - 1, 1.0)):
            a, b, c, d = T_[i][j], T_[i + 1][j], B_[i + 1][j], B_[i][j]
            F.append((a, b, c, d) if j == 0 else (a, d, c, b)); UV.append(((t0, e), (t1, e), (t1, e), (t0, e)))
    for i, e in ((0, 0.0), (segs, 1.0)):
        for j in range(C - 1):
            a, b, c, d = T_[i][j], T_[i][j + 1], B_[i][j + 1], B_[i][j]
            F.append((a, b, c, d) if i == segs else (a, d, c, b)); UV.append(((e, vv(ss[j])), (e, vv(ss[j + 1])), (e, vv(ss[j + 1])), (e, vv(ss[j]))))
    o = mk(V, F, m, name, True, fuv=UV)
    recalc_normals(o)
    return o

def m_flippers():
    """A pair of open-heel diving fins lying side by side: moulded blue blades with stiff dark rails and
    ribs, black rubber foot pockets, rope heel straps knotted through the pocket sides."""
    begin(971)
    brgb, bh, brough = _tc("finblade", T_finblade)
    bladem = tmat("fin_blade", brgb, bh, rough=0.4, nstr=1.0, rmap=brough)
    prgb, ph = _tc("finpocket", lambda: T_rubber(973, ribs=0.0))
    pocket_m = tmat("fin_pocket", prgb, ph, rough=0.68, nstr=0.07)
    irgb, ih = _tc("fininside", lambda: T_rubber(974, base=(0.012, 0.012, 0.014)))
    inside_m = tmat("fin_inside", irgb, ih, rough=0.9, nstr=0.5)
    rrgb, rh = _tc("finrope", lambda: T_rope((0.62, 0.55, 0.42), 975, S=128, twists=8, strands=3))
    rope = tmat("fin_rope", rrgb, rh, rough=0.9, nstr=1.6)
    ss = [-1.0, -0.94, -0.84, -0.62, -0.42, -0.2, 0.0, 0.2, 0.42, 0.62, 0.84, 0.94, 1.0]
    for side in (-1, 1):
        x0 = side * 0.1
        def hw(t):
            return 0.045 + 0.055 * t ** 0.85
        def yy(t, s):
            yend = 0.42 - 0.022 * (1 - s * s)
            return 0.045 + (yend - 0.045) * t
        def th(s):
            a = abs(s)
            rail = sst(0.76, 0.88, a) * (1 - 0.45 * sst(0.95, 1.0, a))
            return 0.0017 + 0.0040 * rail + 0.0007 * math.exp(-((a - 0.42) / 0.04) ** 2)
        def zc(t, s):
            return 0.0035 + 0.0045 * s * s * (1 - 0.3 * t) + 0.002 * t
        top = lambda t, s: Vector((x0 + s * hw(t), yy(t, s), zc(t, s) + th(s)))
        bot = lambda t, s: Vector((x0 + s * hw(t), yy(t, s), zc(t, s) - th(s) * 0.75))
        _slab(top, bot, 10, ss, bladem, "blade")
        # foot pocket (closed shell, heel opening recessed)
        Ys = [0.132, 0.118, 0.098, 0.074, 0.048, 0.022, 0.0, -0.016, -0.028, -0.036]
        As = [0.016, 0.027, 0.036, 0.042, 0.045, 0.046, 0.046, 0.045, 0.043, 0.040]
        Ts = [0.0085, 0.014, 0.024, 0.036, 0.047, 0.055, 0.057, 0.055, 0.05, 0.043]
        Bz = -0.0105                                      # thick moulded sole
        n = 14
        rings = []
        def ring(y, a, top_, sc=1.0, dy=0.0):
            zc_ = (top_ + Bz) * 0.5; b = (top_ - Bz) * 0.5
            pts = []
            for k in range(n):
                q = 2 * math.pi * k / n
                pts.append(Vector((x0 + _sgnpow(math.cos(q), 2 / 2.6) * a * sc, y + dy, zc_ + _sgnpow(math.sin(q), 2 / 2.4) * b * sc + (1 - sc) * 0.004)))
            return pts
        for y, a, t_ in zip(Ys, As, Ts):
            rings.append(ring(y, a, t_))
        rings.append(ring(Ys[-1], As[-1], Ts[-1], 0.86, 0.004))
        nv = len(rings)
        po = ring_mesh(rings, pocket_m, "pocket", True, [i / (nv - 1) for i in range(nv)], cap0=Vector((x0, 0.135, 0.0005)))
        inner = [ring(Ys[-1], As[-1], Ts[-1], 0.86, 0.004), ring(-0.02, 0.040, 0.046, 0.78, 0.012), ring(0.02, 0.036, 0.042, 0.66, 0.0)]
        io = ring_mesh(inner, inside_m, "pocket_in", True, cap1=Vector((x0, 0.024, 0.02)))
        recalc_normals(po)
        # inside of the opening faces backward/inward: flip if needed (normals point to -y at the cap)
        me = io.data
        cap_f = me.polygons[-1]
        if cap_f.normal.y > 0:
            for p in me.polygons:
                p.flip()
        # rope heel strap knotted through the pocket sides
        strap = []
        for k in range(13):
            a = math.pi * k / 12
            strap.append(Vector((x0 - math.cos(a) * 0.046, -0.018 - math.sin(a) * 0.044, 0.027 + 0.006 * math.sin(a))))
        tube(strap, 0.0042, rope, 6, "strap", us=30)
        for sx in (-1, 1):
            kp = Vector((x0 + sx * 0.0472, -0.016, 0.027))
            ell_uv(kp, ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.0055, 0.0065, 0.0062), rope, 7, 5, "knot")
            tail = [kp + Vector((sx * 0.002, 0.004, -0.002)), kp + Vector((sx * 0.006, 0.014, -0.008)), kp + Vector((sx * 0.007, 0.024, -0.016))]
            tube(tail, lambda t: 0.0036 * (1 - 0.3 * t), rope, 5, "tail", us=30)
    finish("flippers")


# ====================================================================== AIR TANK

TANK_PROF = [(0.0, -0.022), (0.035, -0.021), (0.062, -0.014), (0.080, -0.001), (0.0885, 0.016), (0.0902, 0.04), (0.0902, 0.15),
             (0.0902, 0.30), (0.0902, 0.44), (0.0896, 0.46), (0.0878, 0.483), (0.0835, 0.505),
             (0.0765, 0.524), (0.066, 0.54), (0.052, 0.553), (0.036, 0.562), (0.0268, 0.566), (0.0245, 0.570), (0.0242, 0.576), (0.0, 0.576)]

def T_tank(seed=981, H=512, W=512):
    rng = np.random.default_rng(seed)
    u, v = grid(H, W)
    pv = prof_v(TANK_PROF); pz = [p[1] for p in TANK_PROF]
    Z = np.interp(v, pv, pz).astype(np.float32)
    X = u * W; Yr = v * H
    paint = np.array((0.84, 0.60, 0.08), np.float32); alu = np.array((0.64, 0.65, 0.67), np.float32)
    big = fn2(H, W, 40, 40, seed); fine = fn2(H, W, 2, 2, seed + 1)
    col = colr(1 + 0.035 * big + 0.012 * fine, paint)
    shoulder = sst(0.45, 0.52, Z)
    band = np.exp(-((Z - 0.17) / 0.01) ** 2) + np.exp(-((Z - 0.405) / 0.01) ** 2)
    chips = sst(2.15, 2.32, fn2(H, W, 3, 3, seed + 2) + 0.15 * shoulder + 0.6 * band + 0.5 * fn2(H, W, 30, 30, seed + 3))
    scr = np.zeros((H, W), np.float32)
    for _ in range(90):
        x0 = rng.random() * W; y0 = rng.random() * H; L = rng.uniform(6, 40); a = rng.normal(0, 0.25) + (math.pi / 2 if rng.random() < 0.2 else 0)
        polyline(scr, [(x0, y0), (x0 + L * math.cos(a), y0 + L * math.sin(a))], rng.uniform(0.6, 1.3), rng.uniform(0.4, 1.0))
    bare = np.clip(chips + scr * 0.8, 0, 1)
    neck = sst(0.558, 0.566, Z)
    bare = np.maximum(bare, neck)
    # sticker band with printed lines, peeling edge
    lab = ((u > 0.06) & (u < 0.33)).astype(np.float32) * ((Z > 0.255) & (Z < 0.345)).astype(np.float32)
    lab *= (fn2(H, W, 3, 3, seed + 4) > -1.6).astype(np.float32)
    txt = np.zeros((H, W), np.float32)
    for k in range(6):
        zz = 0.335 - k * 0.013
        row = float(np.interp(zz, pz, pv)) * H
        scribble(txt, 0.08 * W, row, 0.2 * W, 3.2, rng, 1.0, 1.0, slant=0.0)
    polyline(txt, [(0.075 * W, float(np.interp(0.258, pz, pv)) * H), (0.315 * W, float(np.interp(0.258, pz, pv)) * H)], 2.0, 1.0)
    # stencilled AIR
    letters = np.zeros((H, W), np.float32)
    r0 = float(np.interp(0.16, pz, pv)) * H; r1 = float(np.interp(0.225, pz, pv)) * H
    def LX(c, f):
        return (c * W + f * 0.045 * W)
    A = [[(0, 0), (0.5, 1), (1, 0)], [(0.22, 0.42), (0.78, 0.42)]]
    I_ = [[(0.5, 0), (0.5, 1)]]
    Rr = [[(0, 0), (0, 1), (0.75, 1), (0.95, 0.82), (0.95, 0.64), (0.75, 0.5), (0, 0.5)], [(0.45, 0.5), (1.0, 0)]]
    for c0, glyph in ((0.55, A), (0.62, I_), (0.66, Rr)):
        for strk in glyph:
            polyline(letters, [(LX(c0, x), r0 + (r1 - r0) * y) for x, y in strk], 4.0, 1.0)
    letters *= (fn2(H, W, 2, 2, seed + 5) > -1.0).astype(np.float32)
    # hydro-test stamps on the shoulder
    st = np.zeros((H, W), np.float32)
    for k in range(3):
        zz = 0.5 + k * 0.011
        row = float(np.interp(zz, pz, pv)) * H
        x = 0.35 * W
        while x < 0.62 * W:
            if rng.random() < 0.8:
                polyline(st, [(x, row), (x + rng.uniform(1, 3), row + rng.uniform(4, 6))], 0.9, 1.0)
            x += rng.uniform(4, 7)
    streak = sst(0.6, 1.8, fn2(H, W, 60, 2, seed + 6)) * (1 - sst(0.1, 0.4, Z)) * 0.6 + sst(0.12, 0.0, Z) * 0.5
    col = lerp(col, np.array((0.86, 0.85, 0.8), np.float32), lab * 0.95)
    col = lerp(col, np.array((0.1, 0.1, 0.12), np.float32), np.clip(txt * lab * 0.9, 0, 1))
    col = lerp(col, np.array((0.05, 0.05, 0.05), np.float32), letters * 0.92)
    col = lerp(col, colr(1 + 0.05 * fine, alu), bare)
    col = col * (1 - 0.3 * st)[..., None]
    col = lerp(col, col * np.array((0.6, 0.55, 0.45), np.float32), np.clip(streak, 0, 1))
    rough = 0.42 - 0.12 * bare + 0.3 * lab + 0.2 * np.clip(streak, 0, 1)
    metal = bare * 0.95
    h = -1.2 * chips - 0.5 * scr - 0.8 * st + 0.3 * lab
    return np.clip(col, 0, 1), h, np.clip(rough, 0, 1), metal

def m_air_tank():
    """Small salvaged aluminium scuba cylinder: worn yellow paint with chips and scratches, peeling sticker,
    stencil and shoulder stamps, black rubber boot, chrome pillar valve with rubber handwheel and capped
    outlet, two rope bands and a rope carry loop."""
    begin(981)
    c, h, r, mt = _tc("tank", T_tank)
    tank_m = tmat("tank_paint", c, h, rough=0.42, nstr=0.45, rmap=r, mmap=mt)
    brgb, bh = _tc("tankboot", lambda: T_rubber(982, H=256, W=256, ribs=14.0))
    boot_m = tmat("tank_boot", brgb, bh, rough=0.75, nstr=1.4)
    chrome = plain("tank_chrome", (0.80, 0.80, 0.82), 0.16, 1.0, var=0.06)
    knob_m = plain("tank_knob", (0.03, 0.03, 0.035), 0.6)
    cap_m = plain("tank_cap", (0.08, 0.22, 0.55), 0.5)
    rrgb, rh_ = _tc("tankrope", lambda: T_rope((0.70, 0.58, 0.40), 983, S=128, twists=40, strands=3))
    rope = tmat("tank_rope", rrgb, rh_, rough=0.9, nstr=1.6)
    lathe(TANK_PROF, 28, tank_m, "tank", uv_unit=True)
    boot = [(0.0, -0.036), (0.066, -0.036), (0.0875, -0.034), (0.0955, -0.027), (0.0968, -0.012), (0.0968, 0.072), (0.0955, 0.081),
            (0.092, 0.0855), (0.0899, 0.083)]
    bo = lathe(boot, 28, boot_m, "boot", uv_unit=True)
    uvl = bo.data.uv_layers.active.data
    for l in uvl:
        l.uv = (l.uv.x * 3.0, l.uv.y)
    # valve: hex collar, round body, top cap
    lathe([(0.0, 0.5745), (0.0285, 0.5745), (0.0285, 0.5885), (0.0, 0.5885)], 6, chrome, "collar", smooth=False, phase=0.5)
    lathe([(0.0, 0.588), (0.0205, 0.588), (0.0195, 0.592), (0.0192, 0.616), (0.0205, 0.6185), (0.0205, 0.6245), (0.017, 0.628), (0.0, 0.628)],
          16, chrome, "vbody", uv_unit=True)
    # outlet toward +x with a plastic dust cap
    tube([Vector((0.015, 0.0, 0.604)), Vector((0.05, 0.0, 0.604))], 0.0108, chrome, 14, "outlet", us=10)
    tube([Vector((0.0495, 0.0, 0.604)), Vector((0.0525, 0.0, 0.604)), Vector((0.0622, 0.0, 0.604))], lambda t: 0.0128 if t < 0.95 else 0.011, cap_m, 14, "dustcap", us=10)
    # handwheel toward -y
    tube([Vector((0.0, -0.016, 0.604)), Vector((0.0, -0.033, 0.604))], 0.0055, chrome, 10, "stem", us=10)
    wheel = lathe([(0.0, 0.0), (0.017, 0.0), (0.0205, 0.0018), (0.0216, 0.006), (0.0205, 0.0102), (0.017, 0.012), (0.0, 0.012)], 20, knob_m, "wheel",
                  rfn=lambda j, k, a: 1.0 + (0.05 if (k % 2 == 0 and 1 < j < 5) else 0.0), uv_unit=True)
    place_m(wheel, Matrix.Translation((0.0, -0.032, 0.604)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
    # burst-disc plug toward +y
    bd = lathe([(0.0, 0.0), (0.0085, 0.0), (0.0085, 0.009), (0.0, 0.009)], 6, chrome, "burst", smooth=False)
    place_m(bd, Matrix.Translation((0.0, 0.017, 0.601)) @ Matrix.Rotation(-math.pi / 2, 4, "X"))
    # rope bands with knots, carry loop on +y
    for z, ka in ((0.17, 0.35), (0.405, 0.35)):
        ring = [Vector((math.cos(a) * 0.0944, math.sin(a) * 0.0944, z + 0.0015 * math.sin(a * 3))) for a in [2 * math.pi * k / 28 for k in range(29)]]
        tube(ring, 0.0047, rope, 5, "band", caps=False, us=40)
        kp = Vector((math.cos(ka) * 0.0975, math.sin(ka) * 0.0975, z))
        ell_uv(kp, (Vector((math.cos(ka), math.sin(ka), 0)), Vector((-math.sin(ka), math.cos(ka), 0)), (0, 0, 1)), (0.005, 0.0065, 0.006), rope, 8, 6, "knot")
        tail = [kp + Vector((0, 0, -0.003)), kp + Vector((0.002, 0.001, -0.012)), kp + Vector((0.0035, 0.002, -0.024))]
        tube(tail, lambda t: 0.0036 * (1 - 0.3 * t), rope, 5, "tail", us=40)
    loop = [Vector((0.0, 0.0965, 0.17)), Vector((0.0, 0.0995, 0.21)), Vector((0.0, 0.1003, 0.29)), Vector((0.0, 0.0995, 0.365)), Vector((0.0, 0.0965, 0.405))]
    tube(loop, 0.0037, rope, 6, "carry", us=40)
    finish("air_tank")


# ====================================================================== DIVE LAMP

LAMP_PROF = [(0.0, -0.108), (0.011, -0.108), (0.0165, -0.1066), (0.0196, -0.1032), (0.0206, -0.0985), (0.0224, -0.097), (0.0228, -0.0935),
             (0.0228, -0.0868), (0.0214, -0.0852), (0.0214, -0.0828), (0.0219, -0.0812), (0.0219, 0.1255),
             (0.0213, 0.1268), (0.0213, 0.1296), (0.0226, 0.1306),
             # head: rounded convex shoulder (no trumpet flare), then a straight barrel with grip grooves
             (0.0262, 0.1322), (0.0312, 0.1345), (0.0365, 0.1376), (0.0408, 0.1412), (0.0438, 0.1452), (0.0456, 0.1495),
             (0.0462, 0.1535), (0.0462, 0.1600),
             # stainless bezel: a step out, rounded top edge, inner chamfer down to the reflector rim
             (0.0472, 0.1606), (0.0490, 0.1614), (0.0497, 0.1632), (0.0497, 0.1668), (0.0491, 0.1690), (0.0478, 0.1700),
             (0.0458, 0.1702), (0.0445, 0.1694), (0.0438, 0.1680)]
LAMP_MONO = 30                      # LAMP_PROF[:LAMP_MONO] has rising z (for z -> v lookups)
LAMP_REFL = (0.0438, 0.1680)        # reflector rim

def T_lamp(seed=991, H=512, W=256):
    rng = np.random.default_rng(seed)
    u, v = grid(H, W)
    pv = prof_v(LAMP_PROF); pz = [p[1] for p in LAMP_PROF]
    Z = np.interp(v, pv, pz).astype(np.float32)
    zr = lambda z: float(np.interp(z, pz[:LAMP_MONO], pv[:LAMP_MONO])) * H
    anod = np.array((0.055, 0.058, 0.065), np.float32); alu = np.array((0.62, 0.63, 0.65), np.float32)
    yel = np.array((0.88, 0.62, 0.05), np.float32); rub = np.array((0.1, 0.1, 0.11), np.float32); steel = np.array((0.70, 0.70, 0.72), np.float32)
    tail = sst(-0.0975, -0.0985, Z)
    vb = float(pv[LAMP_MONO - 1])                        # inside the bezel lip: dark rubber o-ring
    lip = (v > vb).astype(np.float32)
    head = sst(0.1296, 0.1304, Z) * (1 - sst(0.1600, 0.1606, Z))
    bezel = sst(0.1600, 0.1606, Z) * (1 - lip)
    knurl_zone = sst(-0.079, -0.077, Z) * (1 - sst(0.1235, 0.1255, Z))
    kn = (np.abs(np.sin((u * 56 + v * 150) * math.pi)) + np.abs(np.sin((u * 56 - v * 150) * math.pi))) * 0.5
    knurl = kn * knurl_zone
    col = colr(np.ones((H, W), np.float32), anod)
    col = lerp(col, rub, tail)
    hn = fn2(H, W, 20, 20, seed)
    col = lerp(col, colr(1 + 0.04 * hn, yel), head)
    col = lerp(col, steel, bezel)
    col = lerp(col, rub, lip)
    # three moulded grip grooves around the head barrel
    grooves = np.zeros((H, W), np.float32)
    for z in (0.1548, 0.1566, 0.1584):
        grooves = np.maximum(grooves, np.exp(-((v * H - zr(z)) / 0.9) ** 2))
    grooves *= head
    col = col * (1 - 0.35 * grooves)[..., None]
    edges = np.zeros((H, W), np.float32)
    for z in (-0.097, -0.0852, -0.0812, 0.1250):
        edges = np.maximum(edges, np.exp(-((v * H - zr(z)) / 1.5) ** 2) * sst(0.2, 1.2, fn2(H, W, 2, 6, seed + int(z * 1e4))))
    wear = np.clip(edges + knurl_zone * sst(0.82, 0.95, kn) * 0.6 * sst(0.0, 1.0, fn2(H, W, 8, 8, seed + 3)), 0, 1)
    scr = np.zeros((H, W), np.float32)
    for _ in range(50):
        x0 = rng.random() * W; y0 = rng.random() * H; L = rng.uniform(5, 30); a = rng.uniform(0, 6.28)
        polyline(scr, [(x0, y0), (x0 + L * math.cos(a), y0 + L * math.sin(a))], 0.8, rng.uniform(0.3, 0.9))
    metal_zone = 1 - np.clip(tail + head + lip, 0, 1)
    bare = np.clip(wear + scr * 0.7, 0, 1) * metal_zone * (1 - bezel)
    col = lerp(col, alu, bare)
    # scuffed, slightly sun-faded yellow plastic: lighter scratches, grime in the grooves and at the shoulder
    col = lerp(col, col * 1.35 + 0.05, scr * head * 0.5)
    grime = head * np.clip(0.5 * grooves + 0.25 * sst(0.8, 2.0, fn2(H, W, 6, 30, seed + 7)), 0, 1)
    col = lerp(col, col * np.array((0.55, 0.5, 0.4), np.float32), grime)
    rough = 0.38 + 0.4 * tail - 0.14 * bezel + 0.12 * head - 0.08 * bare + 0.35 * lip
    metal = np.clip((1 - tail - head - lip) * 0.7 + bare * 0.3 + bezel * 0.3, 0, 1)
    h = 1.2 * knurl - 0.6 * edges - 0.4 * scr - 1.2 * grooves
    return np.clip(col, 0, 1), h, np.clip(rough, 0, 1), metal

def T_reflector(S=256, seed=992):
    """Polished reflector bowl seen through the glass: radial facet seams and fine orange peel, rendered as a
    bright mirror with a faint warm glow; dark LED pad in the middle. uv = planar (x, y) over the rim."""
    u, v = grid(S)
    x, y = (u - 0.5) * 2, (v - 0.5) * 2
    r = np.hypot(x, y); a = np.arctan2(y, x)
    peel = fn2(S, S, 7, 7, seed)
    seams = np.exp(-((np.mod(a * 8 / math.pi, 1.0) - 0.5) / 0.025) ** 2) * sst(0.2, 0.35, r)
    pad = 1 - sst(0.13, 0.17, r)
    col = colr(np.clip(0.9 - 0.12 * seams + 0.02 * peel, 0, 1), np.array((0.92, 0.92, 0.93), np.float32))
    col = lerp(col, np.array((0.06, 0.06, 0.07), np.float32), pad)
    emi = colr(np.clip(0.55 * (1 - r) ** 1.2 + 0.08, 0, 1) * (1 - pad), np.array((1.0, 0.93, 0.75), np.float32))
    rough = 0.08 + 0.06 * seams + 0.5 * pad
    metal = 1 - pad
    return np.clip(col, 0, 1), np.clip(emi, 0, 1), 0.12 * peel - 1.5 * seams, rough, metal

def m_dive_lamp():
    """Dive torch: black anodised knurled aluminium body (held in the fist at y = 0.1), a yellow moulded head
    with a rounded shoulder and grip grooves, stainless bezel, polished faceted reflector with the LED in the
    middle (faint warm glow), rubber tail cap with a lanyard bar, split ring and a paracord lanyard loop,
    side push button. Handle along +Y, light toward +Y."""
    begin(991)
    c, h, r, mt = _tc("lamp", T_lamp)
    body_m = tmat("lamp_body", c, h, rough=0.4, nstr=1.6, rmap=r, mmap=mt)
    rc_, re_, rh_, rr_, rm_ = _tc("reflector", T_reflector)
    refl_m = tmat("lamp_lens", rc_, rh_, rough=0.08, metal=1.0, nstr=0.5, rmap=rr_, mmap=rm_, emit=re_, estr=1.0)
    led_m = plain("lamp_led", (1.0, 0.94, 0.7), 0.2, emit=(1.0, 0.92, 0.7), estr=8.0)
    steel = plain("lamp_ring", (0.72, 0.72, 0.74), 0.25, 1.0)
    cord_rgb, cord_h = _tc("lampcord", lambda: T_rope((0.78, 0.36, 0.08), 993, S=128, twists=10, strands=3))
    cord = tmat("lamp_cord", cord_rgb, cord_h, rough=0.85, nstr=1.4)
    btn = plain("lamp_button", (0.08, 0.08, 0.085), 0.65)
    RZY = Matrix.Rotation(-math.pi / 2, 4, "X")           # lathe axis Z -> +Y
    body = lathe(LAMP_PROF, 28, body_m, "lamp", uv_unit=True)
    place_m(body, RZY)
    # parabolic reflector bowl from the bezel lip down to the LED, then the LED (emissive dome on a dark pad)
    R0, Z0 = LAMP_REFL
    prof = []
    for i in range(8):
        t = i / 7
        rr = 0.0065 + (R0 - 0.0065) * t
        prof.append((rr, 0.1572 + (Z0 - 0.1572) * ((rr - 0.0065) / (R0 - 0.0065)) ** 2 * 0.85 + (Z0 - 0.1572) * 0.15 * t))
    prof = [(0.0, 0.1572)] + prof
    refl = lathe(prof, 24, refl_m, "reflector")
    me = refl.data
    if me.polygons[0].normal.z < 0:
        for p in me.polygons:
            p.flip()
    uvl = me.uv_layers.active.data
    for p in me.polygons:
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uvl[li].uv = (0.5 + co.x / (2 * R0), 0.5 + co.y / (2 * R0))
    place_m(refl, RZY)
    led = lathe([(0.0, 0.1572), (0.0036, 0.1572), (0.0036, 0.1586), (0.0028, 0.1597), (0.0, 0.1601)], 12, led_m, "led")
    place_m(led, RZY)
    # side push button (rubber dome) just behind the head
    ell_uv(Vector((0.0, 0.112, 0.0215)), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.0058, 0.0075, 0.0028), btn, 10, 6, "button")
    # lanyard bar moulded on the tail cap rim, a split ring through it and a paracord loop
    bar_c = Vector((0.0, -0.1068, -0.0182))
    tube([bar_c + Vector((-0.0045, 0, 0)), bar_c + Vector((0.0045, 0, 0))], 0.0016, steel, 8, "lbar")
    for sx in (-1, 1):
        ell_uv(bar_c + Vector((sx * 0.0047, 0.0012, 0.0012)), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.0016, 0.0032, 0.0032), btn, 6, 4, "lbar_post")
    rc = bar_c + Vector((0.0, -0.0022, -0.0018))
    ring = [rc + Vector((0.0, math.cos(a) * 0.0056, math.sin(a) * 0.0056)) for a in [2 * math.pi * k / 16 for k in range(17)]]
    tube(ring, 0.0008, steel, 5, "split", caps=False)
    top = rc + Vector((0.0, -0.0050, -0.0020))
    ctrl = [(0.0012, 0.0, 0.0), (0.0040, -0.0045, -0.0040), (0.0046, -0.0085, -0.0120), (0.0030, -0.0105, -0.0205),
            (0.0, -0.0108, -0.0245), (-0.0030, -0.0100, -0.0205), (-0.0046, -0.0080, -0.0120), (-0.0040, -0.0040, -0.0040), (-0.0012, 0.0, 0.0)]
    lp = [top + Vector(tuple(q)) for q in _catmull_rows(ctrl, 2)]
    tube(lp, 0.0017, cord, 6, "lanyard", caps=False, us=40)
    ell_uv(top + Vector((0, -0.0006, -0.0018)), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.0034, 0.0030, 0.0040), cord, 10, 6, "lknot")
    # the fist moved FP_LIFT up the grip axis: move the torch along with it so it still grips the body just
    # below the head (player.gd puts y = 0.1 of the model in the fist)
    for o in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
        o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
        o.data.transform(Matrix.Translation((0.0, FP_LIFT, 0.0)))
    finish("dive_lamp")


# ====================================================================== CUPS (enamel tin mug; fresh / salt water)

CUP_PROF = [(0.0, 0.0016), (0.046, 0.0016), (0.0515, 0.0), (0.0552, 0.0012), (0.0572, 0.0042), (0.0580, 0.0085), (0.0583, 0.013),
            (0.0594, 0.04), (0.0606, 0.07), (0.0618, 0.1), (0.0628, 0.1225), (0.0635, 0.1262), (0.0637, 0.1288), (0.0627, 0.1305),
            (0.0612, 0.1299), (0.0605, 0.1274), (0.0603, 0.1225), (0.0593, 0.1), (0.0581, 0.07), (0.0569, 0.04), (0.0558, 0.014),
            (0.0546, 0.0082), (0.0505, 0.0058), (0.04, 0.0053), (0.0, 0.0053)]
CUP_RIM_I = 12                                            # index of the rim top in CUP_PROF

def cup_inner_r(z):
    inner = CUP_PROF[CUP_RIM_I + 2:]
    zs = [p[1] for p in inner][::-1]; rs = [p[0] for p in inner][::-1]
    return float(np.interp(z, zs, rs))

def T_enamel(seed=1001, H=512, W=512, water_z=None):
    rng = np.random.default_rng(seed)
    u, v = grid(H, W)
    pv = prof_v(CUP_PROF); pz = [p[1] for p in CUP_PROF]
    Z = np.interp(v, pv, pz).astype(np.float32)
    vr = pv[CUP_RIM_I]
    outer = (v < vr).astype(np.float32)
    white = np.array((0.90, 0.90, 0.87), np.float32); blue = np.array((0.09, 0.14, 0.32), np.float32)
    poles = np.clip(sst(pv[-2], pv[-2] + 0.3 * (1 - pv[-2]), v) + 1 - sst(0.4 * pv[1], pv[1], v), 0, 1)   # flat bottoms (uv poles)
    col = colr(1 + (0.02 * fn2(H, W, 20, 20, seed) + 0.01 * fn2(H, W, 2, 2, seed + 1)) * (1 - poles), white)
    rim = sst(0.1205, 0.1222, Z)
    base_band = outer * sst(0.0068, 0.0052, Z) * (v > pv[1]).astype(np.float32)
    col = lerp(col, blue, np.clip(rim + base_band, 0, 1))
    # chips: irregular flakes knocked out of the enamel. Each shows dark steel (rusty in the middle), a crisp
    # blue-grey ground-coat ring at the broken edge, and a brown rust halo bleeding under the enamel with a
    # short run-down streak. Most sit on the rim and the base edge where a mug gets knocked; a few on the wall.
    chip = np.zeros((H, W), np.float32); ring = np.zeros((H, W), np.float32); halo = np.zeros((H, W), np.float32)
    jag = fn2(H, W, 1.6, 1.6, seed + 11)
    rimrow = vr * H
    specs = []
    for k in range(26):                                   # rim (both faces of the rolled edge)
        specs.append((rng.random() * W, rimrow + rng.normal(0, 4.5), rng.uniform(1.6, 4.5), rng.uniform(1.4, 2.6), 0.0))
    for k in range(12):                                   # base edge
        specs.append((rng.random() * W, pv[4] * H + rng.normal(0, 3.5), rng.uniform(1.5, 3.8), rng.uniform(1.4, 2.4), 0.0))
    for k in range(5):                                    # a few knocks on the outer wall
        specs.append((rng.random() * W, (pv[6] + rng.uniform(0.1, 0.85) * (vr - pv[6])) * H, rng.uniform(2.5, 6.0),
                      rng.uniform(0.8, 1.5), rng.uniform(-0.6, 0.6)))
    for (cx, cy, rr, el, ang) in specs:
        R = int(rr * el * 3.2) + 4
        xs = np.arange(int(cx) - R, int(cx) + R + 1); ys = np.arange(int(cy) - R, int(cy) + R + 1)
        yy, xx = np.meshgrid(ys, xs, indexing="ij")
        dx = xx + 0.5 - cx; dy = yy + 0.5 - cy
        ca, sa = math.cos(ang), math.sin(ang)
        qx = (dx * ca + dy * sa) / el; qy = -dx * sa + dy * ca
        d = np.hypot(qx, qy) / rr + 0.38 * jag[yy % H, xx % W]
        iy, ix = yy % H, xx % W
        chip[iy, ix] = np.maximum(chip[iy, ix], sst(1.0, 0.86, d))
        ring[iy, ix] = np.maximum(ring[iy, ix], sst(1.22, 1.06, d))
        run = np.exp(-(qx / (rr * 0.8)) ** 2) * sst(0.0, 1.0, -dy / (rr * 2.2)) * sst(4.5, 1.0, -dy / rr) * (rng.random() < 0.5)
        halo[iy, ix] = np.maximum(halo[iy, ix], np.clip(sst(2.3, 1.0, np.hypot(qx, qy) / rr) * 0.8 + run * 0.6, 0, 1))
    ring = np.clip(ring - chip, 0, 1); halo = np.clip(halo - ring - chip, 0, 1)
    rust = sst(-0.4, 1.2, fn2(H, W, 2.5, 2.5, seed + 2))
    col = lerp(col, col * np.array((0.86, 0.72, 0.58), np.float32), halo * 0.55)
    col = lerp(col, np.array((0.20, 0.23, 0.30), np.float32), ring * 0.9)
    steelc = lerp(np.array((0.10, 0.10, 0.11), np.float32), np.array((0.36, 0.18, 0.08), np.float32), rust)
    col = lerp(col, steelc, chip)
    # faint use wear: grey scuffs on the lower wall and a few fine scratches
    scuff = outer * sst(0.8, 2.2, fn2(H, W, 16, 16, seed + 12)) * 0.07
    col = col * (1 - scuff)[..., None]
    # inside: tea-coloured staining toward the bottom, a faint tide line, scuffs
    inner = 1 - outer
    # the flat inner bottom is a uv pole (u = angle): fade the u-dependent noise out there (it would pinch into a
    # star) and use a radial dried-tea ring instead
    vp = float(pv[-2])
    pole = sst(vp - 0.01, vp + 0.25 * (1 - vp), v)
    rn = np.clip((1 - v) / (1 - vp), 0, 1)
    stain = inner * (sst(0.05, 0.0, Z) * 0.5 + 0.25 * sst(0.4, 1.6, fn2(H, W, 25, 25, seed + 3)) * sst(0.1, 0.02, Z) * (1 - pole)
                     + (v > vp) * (0.18 * np.exp(-((rn - 0.82) / 0.07) ** 2) - 0.08 * (1 - rn)))
    if water_z is not None:
        stain = stain + inner * np.exp(-((Z - water_z - 0.006) / 0.0015) ** 2) * 0.35
    col = lerp(col, col * np.array((0.78, 0.66, 0.5), np.float32), np.clip(stain, 0, 1))
    grime = outer * sst(0.03, 0.0, Z) * 0.25
    col = col * (1 - grime)[..., None]
    rough = 0.16 + 0.55 * chip + 0.2 * ring + 0.25 * np.clip(stain, 0, 1)
    metal = chip * (1 - rust) * 0.6
    h = -1.6 * chip - 0.5 * ring
    return np.clip(col, 0, 1), h, np.clip(rough, 0, 1), np.clip(metal, 0, 1)

def T_water(S=256, seed=1010, salt=False):
    rng = np.random.default_rng(seed)
    u, v = grid(S)
    rip = fn2(S, S, 6, 6, seed) + 0.4 * fn2(S, S, 2, 2, seed + 1)
    if not salt:
        return colr(1 + 0.03 * rip, (0.50, 0.67, 0.73)), rip
    murk = np.array((0.20, 0.33, 0.30), np.float32)
    foam = np.zeros((S, S), np.float32)
    for _ in range(140):
        a = rng.uniform(0, 6.28); r = 0.5 * (1 - rng.random() ** 2.5)
        stamp_blob(foam, (0.5 + r * math.cos(a)) * S, (0.5 + r * math.sin(a)) * S, rng.uniform(0.7, 2.5), rng.uniform(0.5, 1.0))
    edge = sst(0.38, 0.5, np.hypot(u - 0.5, v - 0.5))
    col = colr(1 + 0.08 * fn2(S, S, 20, 20, seed + 2), murk)
    col = lerp(col, np.array((0.82, 0.83, 0.78), np.float32), np.clip(foam * 0.7 + edge * 0.5, 0, 0.9))
    return np.clip(col, 0, 1), rip + foam

def _cup_build(name, water):
    """water: None (empty), 'fresh' or 'salt'."""
    begin(1001)
    WZ = 0.1115
    c, h, r, mt = _tc("enamel_" + str(water), lambda: T_enamel(water_z=WZ if water else None))
    enamel = tmat("cup_enamel", c, h, rough=0.18, nstr=0.8, rmap=r, mmap=mt)
    hc, hh = _tc("cuphandle", lambda: T_flat((0.9, 0.9, 0.87), 1002, S=128, var=0.03, fine=0.02))
    hmat = tmat("cup_handle", hc, hh, rough=0.2, nstr=0.0)
    lathe(CUP_PROF, 32, enamel, "mug", uv_unit=True)
    hp = [Vector((0.0598, 0.0, 0.1125)), Vector((0.0702, 0.0, 0.1148)), Vector((0.0798, 0.0, 0.1095)), Vector((0.0848, 0.0, 0.094)),
          Vector((0.0852, 0.0, 0.074)), Vector((0.0812, 0.0, 0.0555)), Vector((0.0712, 0.0, 0.0458)), Vector((0.0592, 0.0, 0.0438))]
    hp = [Vector((0.0598 + (q.x - 0.0598) * 0.86, q.y, q.z)) if q.x > 0.0598 else q for q in hp]
    hp = [p for p in _catmull_rows([tuple(q) for q in hp], 3)]
    hp = [Vector(tuple(q)) for q in hp]
    A, B = 0.0068, 0.0018
    tube(hp, 1.0, hmat, 10, "handle", rfn=lambda t, th: 1.0 / math.sqrt((math.cos(th) / A) ** 2 + (math.sin(th) / B) ** 2),
         up0=(0, 1, 0), us=20)
    if water:
        rw = cup_inner_r(WZ)
        wc, wh = _tc("water_" + water, lambda: T_water(salt=(water == "salt")))
        if water == "fresh":
            wm = tmat("cup_water", wc, wh, rough=0.03, nstr=0.5, alpha=0.5)
        else:
            wm = tmat("cup_seawater", wc, wh, rough=0.12, nstr=0.6, alpha=0.88)
        wo = lathe([(0.0, WZ), (rw * 0.55, WZ), (rw - 0.0012, WZ + 0.0001), (rw - 0.0002, WZ + 0.0011)], 32, wm, "water")
        me = wo.data
        for p in me.polygons:
            p.flip()
        uvl = me.uv_layers.active.data
        for p in me.polygons:
            for li in p.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co
                uvl[li].uv = (0.5 + co.x / (2 * rw), 0.5 + co.y / (2 * rw))
        if water == "salt":
            # salt crust ring left on the wall above the waterline (ragged upper edge)
            sc, sh = _tc("saltcrust", lambda: T_flat((0.90, 0.89, 0.84), 1011, S=128, var=0.12, fine=0.15))
            sm = tmat("cup_salt", sc, sh, rough=0.92, nstr=2.0)
            rngs = random.Random(1012)
            n = 40
            rows = []
            for i, (zb, off) in enumerate(((WZ + 0.0002, -0.0008), (WZ + 0.004, -0.0010), (None, -0.0007))):
                row = []
                for k in range(n):
                    a = 2 * math.pi * k / n
                    z = zb if zb is not None else WZ + 0.0065 + 0.0035 * (0.5 + 0.5 * math.sin(a * 5 + 1.3)) * rngs.uniform(0.4, 1.0)
                    rr = cup_inner_r(z) + off
                    row.append(Vector((math.cos(a) * rr, math.sin(a) * rr, z)))
                rows.append(row)
            so = ring_mesh(rows, sm, "crust", True)
            for p in so.data.polygons:
                p.flip()
    finish(name)

def m_cup():
    _cup_build("cup", None)

def m_cup_fresh():
    _cup_build("cup_fresh", "fresh")

def m_cup_salt():
    _cup_build("cup_salt", "salt")


BUILDERS = [m_fp_arm, m_bow, m_arrow, m_rod, m_map, m_note_scroll, m_bandage, m_flippers, m_air_tank, m_dive_lamp,
            m_cup, m_cup_fresh, m_cup_salt]
