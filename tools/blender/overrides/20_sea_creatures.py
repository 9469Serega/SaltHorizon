# Sea creatures, detailed pass: ray, turtle, barracuda, hammerhead, eel, fish.
# Every creature is one merged mesh with ONE material whose texture is a painted
# atlas (the in-game swim shader only keeps albedo/roughness/metallic, so all the
# surface detail - countershading, scutes, spots, scales - is painted into albedo).
# Forward = +Y (nose), tail toward -Y, centred on the origin, +Z up.
import sys, runpy, math, random
L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
globals().update({k: v for k, v in L.items() if not k.startswith("__")})
import bpy
from mathutils import Vector, Matrix
import numpy as np

# ============================================================== texture painting

def uvgrid(H, W):
    V, U = np.meshgrid((np.arange(H) + 0.5) / H, (np.arange(W) + 0.5) / W, indexing="ij")
    return U, V

def vnoise(H, W, cy, cx, seed):
    rng = np.random.default_rng(seed)
    cy = max(1, int(cy)); cx = max(1, int(cx))
    g = rng.random((cy + 2, cx + 2)).astype(np.float32)
    ys = np.linspace(0, cy, H, endpoint=False); xs = np.linspace(0, cx, W, endpoint=False)
    yi = ys.astype(int); yf = ys - yi; yf = yf * yf * (3 - 2 * yf)
    xi = xs.astype(int); xf = xs - xi; xf = xf * xf * (3 - 2 * xf)
    a = g[yi][:, xi]; b = g[yi][:, xi + 1]; c = g[yi + 1][:, xi]; d = g[yi + 1][:, xi + 1]
    top = a + (b - a) * xf[None, :]; bot = c + (d - c) * xf[None, :]
    return top + (bot - top) * yf[:, None]

def fbm(H, W, cy, cx, seed, octaves=4):
    acc = np.zeros((H, W), np.float32); amp = 1.0; tot = 0.0
    for o in range(octaves):
        acc += vnoise(H, W, cy * 2 ** o, cx * 2 ** o, seed + 17 * o) * amp
        tot += amp; amp *= 0.5
    return acc / tot

def cellular(H, W, cy, cx, seed, jit=0.85):
    """Jittered-grid Voronoi. Returns F1, F2 (in cell units) and the cell id."""
    rng = np.random.default_rng(seed)
    cy = max(1, int(cy)); cx = max(1, int(cx))
    pts = rng.random((cy, cx, 2)) * jit + (1 - jit) / 2
    Y, X = np.meshgrid((np.arange(H) + 0.5) / H * cy, (np.arange(W) + 0.5) / W * cx, indexing="ij")
    iy = np.floor(Y).astype(int); ix = np.floor(X).astype(int)
    d1 = np.full((H, W), 9.0); d2 = np.full((H, W), 9.0); cid = np.zeros((H, W), int)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            ny = iy + dy; nx = ix + dx
            p = pts[ny % cy, nx % cx]
            d = np.sqrt((Y - ny - p[..., 0]) ** 2 + (X - nx - p[..., 1]) ** 2)
            idn = (ny % cy) * cx + (nx % cx)
            closer = d < d1
            d2 = np.where(closer, d1, np.minimum(d2, d))
            cid = np.where(closer, idn, cid)
            d1 = np.where(closer, d, d1)
    return d1, d2, cid

def vn_at(X, Y, seed=0):
    """value noise evaluated at float coordinate arrays (hash lattice)"""
    xi = np.floor(X); yi = np.floor(Y); xf = X - xi; yf = Y - yi
    xf = xf * xf * (3 - 2 * xf); yf = yf * yf * (3 - 2 * yf)
    def h(i, j):
        v = np.sin(i * 12.9898 + j * 78.233 + seed * 37.719) * 43758.5453
        return v - np.floor(v)
    a = h(xi, yi); b = h(xi + 1, yi); c = h(xi, yi + 1); d = h(xi + 1, yi + 1)
    return (a + (b - a) * xf) * (1 - yf) + (c + (d - c) * xf) * yf

def mix(a, b, t):
    t = np.clip(t, 0, 1)[..., None]
    return np.asarray(a, np.float32) * (1 - t) + np.asarray(b, np.float32) * t

def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)

def solid(c):
    return lambda H, W: np.ones((H, W, 3), np.float32) * np.asarray(c, np.float32)

def eye_paint(iris, pupil=(0.01, 0.01, 0.012), pr=0.38, ir=0.78, rim=(0.03, 0.03, 0.03)):
    def f(H, W):
        U, V = uvgrid(H, W)
        r = np.hypot(U - 0.5, V - 0.5) * 2
        ang = np.arctan2(V - 0.5, U - 0.5)
        streak = 0.85 + 0.15 * np.sin(ang * 23) * np.sin(ang * 7 + 1)
        c = mix(np.asarray(iris) * streak[..., None], rim, sstep(ir - 0.08, ir + 0.04, r))
        c = mix(pupil, c, sstep(pr - 0.04, pr + 0.03, r))
        hl = np.exp(-((U - 0.4) ** 2 + (V - 0.62) ** 2) / 0.004)   # wet highlight
        return c + hl[..., None] * 0.6
    return f

class Atlas:
    def __init__(self, W, H):
        self.W, self.H = W, H
        self.rgb = np.full((H, W, 3), 0.5, np.float32)
        self.pad = 3.0
    def paint(self, reg, fn):
        u0, v0, u1, v1 = reg
        x0, x1 = int(round(u0 * self.W)), int(round(u1 * self.W))
        y0, y1 = int(round(v0 * self.H)), int(round(v1 * self.H))
        self.rgb[y0:y1, x0:x1] = fn(y1 - y0, x1 - x0)
    def map(self, reg, u, v):
        """local (u,v) in [0,1] -> atlas uv, inset by a few pixels against bleeding."""
        u0, v0, u1, v1 = reg
        pu = self.pad / self.W; pv = self.pad / self.H
        u = min(1.0, max(0.0, u)); v = min(1.0, max(0.0, v))
        return (u0 + pu + (u1 - u0 - 2 * pu) * u, v0 + pv + (v1 - v0 - 2 * pv) * v)

def atlas_mat(name, atlas, rough=0.5, metal=0.0, bump=1.5):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    rgb = np.clip(atlas.rgb, 0, 1)
    img = bpy.data.images.new(name + "_tex", atlas.W, atlas.H, alpha=False)
    rgba = np.ones((atlas.H, atlas.W, 4), np.float32); rgba[:, :, :3] = rgb
    img.pixels.foreach_set(rgba.ravel()); img.pack()
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = img
    nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
    if bump > 0:
        h = rgb.mean(axis=2)
        h = (h - h.mean()) / (h.std() + 1e-6)
        gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * bump * 0.05
        gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * bump * 0.05
        nrm = np.dstack([-gx, -gy, np.ones_like(h)])
        nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
        nimg = bpy.data.images.new(name + "_nrm", atlas.W, atlas.H, alpha=False)
        rgba[:, :, :3] = nrm * 0.5 + 0.5
        nimg.pixels.foreach_set(rgba.ravel()); nimg.pack()
        nimg.colorspace_settings.name = "Non-Color"
        tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = nimg
        nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 0.6
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return m

# ============================================================== mesh helpers

def _consistent(o):
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False); bpy.ops.object.mode_set(mode="OBJECT")

def mk(verts, faces, fuv, m, name="part", smooth=True):
    """faces: vertex index tuples; fuv: per face list of (u,v) atlas coordinates."""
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

def body_loft(st, n, A, reg, m, name="body", tail=None, nose=None, vmode="angle"):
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
            uvs = [vuv[k] for k in idx]
            if i2 == 0:  # wrap: vertex 0 has v=0 on both sides; fine (mirrored)
                pass
            F(idx, uvs)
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
    return mk(verts, faces, fuv, m, name)

def fin2(outline, core, thick, O, P, Q, N, A, regA, regB=None, K=2, edge=0.18, warp=None, name="fin", tex_box=None):
    """Lens-section fin. outline: [(p,q)] polygon in the fin plane (O + P*p + Q*q), core: thickest point.
    Side A (+N) maps to regA, side B (-N) to regB (default regA); local uv = normalised (p,q)."""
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
                w = warp(pp, qq) if warp else 0.0
                verts.append(tuple(O + P * pp + Q * qq + N * (side * tk + w))); v2.append((pp, qq)); ids.append(len(verts) - 1)
            ring_ids.append(ids)
        w = warp(*core) if warp else 0.0
        verts.append(tuple(O + P * core[0] + Q * core[1] + N * (side * thick * 0.5 + w))); v2.append(tuple(core))
        ring_ids.append(len(verts) - 1)
        rings.append(ring_ids)
    for si, side in enumerate((1, -1)):
        reg = regA if side == 1 else regB
        R = rings[si]
        for k in range(K):
            for i in range(m_):
                i2 = (i + 1) % m_
                idx = (R[k][i], R[k][i2], R[k + 1][i2], R[k + 1][i])
                faces.append(idx); fuv.append([A.map(reg, *luv(*v2[t])) for t in idx])
        c = R[K + 1]
        for i in range(m_):
            i2 = (i + 1) % m_
            idx = (R[K][i], R[K][i2], c)
            faces.append(idx); fuv.append([A.map(reg, *luv(*v2[t])) for t in idx])
    a0, b0 = rings[0][0], rings[1][0]
    for i in range(m_):
        i2 = (i + 1) % m_
        idx = (a0[i], a0[i2], b0[i2], b0[i])
        faces.append(idx); fuv.append([A.map(regA, *luv(*v2[t])) for t in idx])
    return mk(verts, faces, fuv, None if False else _CUR_MAT[0], name)

_CUR_MAT = [None]

def eye_ball(c, r, d, A, reg, scale=(1, 1, 1), seg=12, ring=8, name="eye"):
    """UV sphere whose front (toward d) shows the painted eye in reg."""
    c = Vector(c); d = Vector(d).normalized()
    e1 = d.cross(Vector((0, 0, 1)));
    if e1.length < 1e-4: e1 = Vector((1, 0, 0))
    e1.normalize(); e2 = e1.cross(d).normalized()
    verts, faces, fuv = [], [], []
    for j in range(ring + 1):
        th = math.pi * j / ring
        for i in range(seg):
            ph = 2 * math.pi * i / seg
            loc = Vector((math.sin(th) * math.cos(ph) * scale[0], math.sin(th) * math.sin(ph) * scale[1], math.cos(th) * scale[2])) * r
            # sphere pole points along d
            w = e1 * loc.x + e2 * loc.y + d * loc.z
            verts.append(tuple(c + w))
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
    o = mk(verts, faces, fuv, _CUR_MAT[0], name)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-6); bpy.ops.object.mode_set(mode="OBJECT")
    return o

def cone(base, tip, r, A, reg, verts=5, name="cone"):
    base, tip = Vector(base), Vector(tip)
    d = (tip - base).normalized()
    e1 = d.cross(Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))).normalized(); e2 = d.cross(e1)
    vs = [tuple(base + (e1 * math.cos(2 * math.pi * i / verts) + e2 * math.sin(2 * math.pi * i / verts)) * r) for i in range(verts)]
    vs.append(tuple(tip)); vs.append(tuple(base - d * r * 0.5))
    fs = [(i, (i + 1) % verts, verts) for i in range(verts)] + [((i + 1) % verts, i, verts + 1) for i in range(verts)]
    uv = A.map(reg, 0.5, 0.5)
    return mk(vs, fs, [[uv] * 3 for _ in fs], _CUR_MAT[0], name)

def tube_uv(points, radius, A, reg, verts=8, taper=None, name="tube", flat=1.0):
    """tube along points with uv u=along, v=around(mirrored); closed ends."""
    pts = [Vector(p) for p in points]
    n = len(pts)
    vs, vuv = [], []
    for i, p in enumerate(pts):
        d = (pts[min(n - 1, i + 1)] - pts[max(0, i - 1)]).normalized()
        up = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
        a = d.cross(up).normalized(); b = d.cross(a).normalized()
        r = radius * (taper(i / (n - 1)) if taper else 1.0)
        for k in range(verts):
            t = 2 * math.pi * k / verts
            vs.append(tuple(p + (a * math.cos(t) + b * math.sin(t) * flat) * r))
            vuv.append((i / (n - 1), min(k, verts - k) / (verts / 2)))
    fs, fuv = [], []
    for i in range(n - 1):
        for k in range(verts):
            k2 = (k + 1) % verts
            idx = (i * verts + k, i * verts + k2, (i + 1) * verts + k2, (i + 1) * verts + k)
            fs.append(idx); fuv.append([A.map(reg, *vuv[q]) for q in idx])
    for e in (0, n - 1):
        idx = tuple(e * verts + k for k in range(verts))
        fs.append(idx); fuv.append([A.map(reg, *vuv[q]) for q in idx])
    return mk(vs, fs, fuv, _CUR_MAT[0], name)

def catmull_closed(pts, per=8):
    out = []
    n = len(pts)
    for i in range(n):
        p0, p1, p2, p3 = [Vector(pts[(i + k) % n]) for k in (-1, 0, 1, 2)]
        for s in range(per):
            t = s / per
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    return out

def resample_closed(pts, n):
    pts = [Vector(p) for p in pts]
    seg = [(pts[(i + 1) % len(pts)] - pts[i]).length for i in range(len(pts))]
    tot = sum(seg); out = []; acc = 0.0; i = 0
    for k in range(n):
        target = tot * k / n
        while acc + seg[i] < target:
            acc += seg[i]; i += 1
        f = (target - acc) / max(seg[i], 1e-9)
        out.append(pts[i].lerp(pts[(i + 1) % len(pts)], f))
    return out

def mirror_outline(half):
    """half: points on +x side from front (x=0) to back (x=0). returns closed loop."""
    back = [(-x, y) for (x, y) in half[-2:0:-1]]
    return half + back

def polar_disc(outline, center, K, ztop, zbot, A, regT, regB, uvT, uvB, name="disc", sfn=None):
    """Disc mesh: rings scaled from center to outline; top/bottom surfaces meet at the outline (knife edge)."""
    c = Vector((center[0], center[1], 0))
    M = len(outline)
    verts = []; info = []
    sk = [sfn(k / K) if sfn else k / K for k in range(K + 1)]
    idx_top = {}; idx_bot = {}
    for side, fz, store in ((1, ztop, idx_top), (-1, zbot, idx_bot)):
        verts.append((c.x, c.y, fz(c.x, c.y, 0.0))); store["c"] = len(verts) - 1
        for k in range(1, K + 1):
            for i, p in enumerate(outline):
                if k == K and side == -1:
                    store[(k, i)] = idx_top[(k, i)]; continue
                x = c.x + (p.x - c.x) * sk[k]; y = c.y + (p.y - c.y) * sk[k]
                verts.append((x, y, fz(x, y, sk[k]))); store[(k, i)] = len(verts) - 1
    faces, fuv = [], []
    for store, reg, uvf in ((idx_top, regT, uvT), (idx_bot, regB, uvB)):
        def U(vi): return A.map(reg, *uvf(verts[vi][0], verts[vi][1]))
        for i in range(M):
            i2 = (i + 1) % M
            idx = (store["c"], store[(1, i)], store[(1, i2)])
            faces.append(idx); fuv.append([U(v) for v in idx])
            for k in range(1, K):
                idx = (store[(k, i)], store[(k + 1, i)], store[(k + 1, i2)], store[(k, i2)])
                faces.append(idx); fuv.append([U(v) for v in idx])
    return mk(verts, faces, fuv, _CUR_MAT[0], name)

def finish(name):
    everything_joined(name)
    export(name)

# ============================================================== reef fish (schools)

def fin_rays(base, edge, k, lean=0.0, origin=None, seed=707, tip=None, tipw=0.25):
    """Fin membrane with thin rays. V=0 is the fin base, V=1 the free edge.
    origin=(u0, v0): rays fan out from that point (k rays per radian); otherwise rays are lines of U + lean*V (k per unit)."""
    def f(H, W):
        U, V = uvgrid(H, W)
        n = fbm(H, W, 3, 8, seed)
        if origin is not None:
            w = np.arctan2(U - origin[0], V - origin[1]) * k
        else:
            w = (U + lean * V) * k
        w = w + 0.35 * (n - 0.5)
        fr = np.abs((w % 1.0) - 0.5) * 2                     # 1 on a ray, 0 midway between rays
        ray = sstep(0.70, 0.96, fr)
        c = mix(base, edge, sstep(0.2, 1.0, V) * (0.85 + 0.3 * n))
        c = c * (1 - 0.20 * ray)[..., None]
        c = c * (1 + 0.07 * sstep(0.2, 0.55, fr) * (1 - ray))[..., None]
        if tip is not None:                                   # dusky / pale margin
            c = mix(c, tip, sstep(1 - tipw, 1.0, V) * 0.6)
        return c
    return f

def m_fish():
    reset()
    A = Atlas(512, 512)
    R_BODY = (0, 0.5, 1, 1); R_DORS = (0, 0.25, 0.5, 0.5); R_CAUD = (0, 0, 0.5, 0.25)
    R_PALE = (0.5, 0.375, 1, 0.5); R_ANAL = (0.5, 0.25, 1, 0.375)
    R_EYE = (0.5, 0, 0.75, 0.25); R_DARK = (0.75, 0, 1, 0.25)
    def body_tex(H, W):
        U, V = uvgrid(H, W)
        n = fbm(H, W, 4, 8, 701)
        back = mix((0.05, 0.17, 0.46), (0.13, 0.34, 0.72), sstep(1.0, 0.7, V) * 0.8 + 0.2 * n)
        belly = mix((0.95, 0.93, 0.88), (0.80, 0.80, 0.82), sstep(0.15, 0.45, V))
        vc = 0.6 + 0.02 * np.sin(U * 9)
        hw = 0.06 + 0.07 * (1 - U)
        band = sstep(hw + 0.015, hw - 0.01, np.abs(V - vc)) * sstep(0.93, 0.80, U)
        c = mix(belly, back, sstep(0.62, 0.72, V))
        c = mix(c, (0.98, 0.80, 0.08), band)
        edge = np.exp(-((np.abs(V - vc) - hw) / 0.012) ** 2) * sstep(0.93, 0.8, U) * (V > vc)
        c = c * (1 - 0.35 * edge[..., None])
        # second thin yellow line on the back
        c = mix(c, (0.95, 0.85, 0.25), np.exp(-((V - 0.84) / 0.025) ** 2) * sstep(0.85, 0.3, U) * sstep(0.0, 0.2, U) * 0.8)
        # irregular yellow spots scattered over the blue back
        rng = np.random.default_rng(705)
        for k in range(46):
            su, sv = rng.uniform(0.12, 0.8), rng.uniform(0.72, 0.97)
            r = rng.uniform(0.006, 0.011)
            d = np.hypot((U - su) * 2.0, V - sv) / r
            c = mix(c, (0.90, 0.78, 0.22), sstep(1.0, 0.55, d) * rng.uniform(0.45, 0.8))
        # scales: diagonal lattice
        sc = np.abs(np.sin(U * 140 + V * 55)) * np.abs(np.sin(U * 140 - V * 55))
        c = c * (0.95 + 0.05 * sc[..., None])
        # gill cover arc + mouth
        gill = np.exp(-((U - 0.80 - 0.04 * (V - 0.5) ** 2 * 4) / 0.008) ** 2) * sstep(0.85, 0.6, V)
        c = c * (1 - 0.35 * gill[..., None])
        mouth = np.exp(-((V - 0.42) / 0.03) ** 2) * sstep(0.955, 0.99, U)
        c = mix(c, (0.25, 0.12, 0.1), mouth)
        return c
    A.paint(R_BODY, body_tex)
    A.paint(R_DORS, fin_rays((0.88, 0.74, 0.30), (0.97, 0.86, 0.46), 24, lean=0.2, seed=707, tip=(0.70, 0.58, 0.25), tipw=0.15))
    A.paint(R_CAUD, fin_rays((0.96, 0.74, 0.06), (0.99, 0.84, 0.22), 16, origin=(0.5, -0.35), seed=708, tip=(0.62, 0.50, 0.12), tipw=0.18))
    A.paint(R_PALE, fin_rays((0.90, 0.86, 0.68), (0.97, 0.94, 0.80), 12, lean=0.0, seed=709))
    A.paint(R_ANAL, fin_rays((0.92, 0.86, 0.60), (0.97, 0.92, 0.72), 16, lean=0.45, seed=710))
    A.paint(R_EYE, eye_paint((0.75, 0.55, 0.15)))
    A.paint(R_DARK, solid((0.1, 0.08, 0.1)))
    m = atlas_mat("reef_fish", A, 0.35, 0.15, 0.8); _CUR_MAT[0] = m
    st = [(-0.20, 0, 0.0, 0.006, 0.013, 0.013), (-0.165, 0, 0, 0.011, 0.021, 0.021), (-0.10, 0, 0.002, 0.021, 0.045, 0.042, 0.85),
          (-0.02, 0, 0.003, 0.029, 0.066, 0.060, 0.8), (0.06, 0, 0.002, 0.033, 0.072, 0.062, 0.8), (0.12, 0, 0.002, 0.031, 0.064, 0.052, 0.85),
          (0.17, 0, 0.004, 0.024, 0.046, 0.036), (0.205, 0, 0.004, 0.015, 0.026, 0.019), (0.225, 0, 0.0, 0.007, 0.010, 0.008)]
    body_loft(st, 16, A, R_BODY, m, "body", nose=(0, 0.232, -0.002))
    X = (1, 0, 0)
    def back(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc + rt
    def belly(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc - rb
    # dorsal: low, continuous; ten spines with notched membrane in front, rounded soft-rayed lobe behind
    top = []
    hs = [0.016, 0.027, 0.032, 0.033, 0.032, 0.030, 0.028, 0.026, 0.024, 0.022]
    for i, h in enumerate(hs):
        y = 0.122 - i * 0.0128
        top.append((y, back(y) + h))
        top.append((y - 0.0064, back(y - 0.0064) + h * 0.80))
    for y, h in ((-0.010, 0.024), (-0.025, 0.028), (-0.045, 0.030), (-0.065, 0.030), (-0.083, 0.028), (-0.098, 0.024),
                 (-0.110, 0.017), (-0.119, 0.009)):
        top.append((y, back(y) + h))
    top.append((-0.126, back(-0.114) + 0.002))
    base = [(-0.112, back(-0.112) - 0.009), (-0.06, back(-0.06) - 0.010), (0.0, back(0.0) - 0.010), (0.06, back(0.06) - 0.010),
            (0.128, back(0.128) - 0.010)]
    outl = top + base
    fin2(outl, (0.0, 0.072), 0.0045, (0, 0, 0), (0, 1, 0), (0, 0, 1), X, A, R_DORS, K=3, name="dorsal",
         tex_box=(-0.128, 0.035, 0.13, 0.108))
    # caudal: deeply forked with pointed lobes, flaring out of the narrow peduncle
    up = [(0.019, -0.012), (0.024, 0.012), (0.036, 0.040), (0.056, 0.078), (0.084, 0.118), (0.113, 0.151),
          (0.104, 0.153), (0.080, 0.142), (0.052, 0.127), (0.026, 0.113)]
    cau = up + [(0.0, 0.107)] + [(-p, q) for (p, q) in up[::-1]]
    fin2(cau, (0.0, 0.03), 0.007, (0, -0.172, 0.0), (0, 0, 1), (0, -1, 0), X, A, R_CAUD, name="caudal",
         tex_box=(-0.113, -0.012, 0.113, 0.153))
    # anal: swept back below the rear belly, short spines in front
    an = [(-0.024, belly(-0.024) + 0.008), (-0.030, belly(-0.030) - 0.008), (-0.040, belly(-0.040) - 0.020),
          (-0.052, belly(-0.052) - 0.028), (-0.066, belly(-0.066) - 0.031), (-0.082, belly(-0.082) - 0.029),
          (-0.098, belly(-0.098) - 0.022), (-0.111, belly(-0.111) - 0.012), (-0.119, belly(-0.116) - 0.002),
          (-0.110, belly(-0.110) + 0.008), (-0.07, belly(-0.07) + 0.009)]
    an = [(y, -z) for (y, z) in an]
    fin2(an, (-0.065, 0.056), 0.005, (0, 0, 0), (0, 1, 0), (0, 0, -1), X, A, R_ANAL, name="anal",
         tex_box=(-0.121, 0.025, -0.022, 0.085))
    for s in (-1, 1):
        # pelvic: small pointed fins below the pectorals
        q = Vector((s * 0.25, -1, -0.35)).normalized()
        fin2([(-0.009, -0.004), (0.008, -0.004), (0.010, 0.018), (0.006, 0.036), (0.0, 0.049), (-0.005, 0.034), (-0.008, 0.016)],
             (0.0, 0.012), 0.004, (s * 0.012, 0.085, -0.05), (0, 1, 0), q, Vector((1, 0, 0)), A, R_PALE, name="pelvic",
             tex_box=(-0.009, -0.004, 0.010, 0.049))
        # pectoral: long and pointed (sickle-like), angled out from the flank
        qd = Vector((s * 0.36, -1, -0.05)).normalized()
        nd = Vector((0, 0, 1)).cross(qd).normalized()
        fin2([(-0.012, -0.002), (0.012, -0.002), (0.016, 0.018), (0.014, 0.040), (0.008, 0.062), (0.003, 0.068),
              (-0.002, 0.056), (-0.007, 0.036), (-0.011, 0.016)], (0.0, 0.014), 0.004,
             (s * 0.029, 0.115, -0.012), (0, 0, 1), qd, nd, A, R_PALE, name="pect", tex_box=(-0.012, -0.002, 0.016, 0.068))
        eye_ball((s * 0.0205, 0.172, 0.014), 0.0125, (s * 1, 0.25, 0.08), A, R_EYE, name="eye")
    finish("fish")

def st_at(st, y):
    """interpolate (xc, zc, rx, rt, rb) of a station list at y"""
    for a, b in zip(st, st[1:]):
        if a[0] <= y <= b[0]:
            f = (y - a[0]) / (b[0] - a[0])
            return tuple(a[k] + (b[k] - a[k]) * f for k in range(1, 6))
    s = st[0] if y < st[0][0] else st[-1]
    return tuple(s[1:6])

# ============================================================== barracuda

def m_barracuda():
    reset()
    A = Atlas(1024, 512)
    R_BODY = (0, 0.5, 1, 1); R_JAW = (0, 0.375, 0.5, 0.5); R_FIN = (0, 0, 0.5, 0.375); R_TAIL = (0.5, 0, 1, 0.375)
    R_EYE = (0.5, 0.375, 0.625, 0.5); R_TOOTH = (0.625, 0.375, 0.75, 0.5); R_MOUTH = (0.75, 0.375, 0.875, 0.5)
    R_PFIN = (0.875, 0.375, 1, 0.5)
    Y0, Y1 = -0.645, 0.625
    def body_tex(H, W):
        U, V = uvgrid(H, W)
        y = Y0 + (Y1 - Y0) * U
        n = fbm(H, W, 3, 24, 811); n2 = fbm(H, W, 12, 96, 812)
        c = mix((0.90, 0.91, 0.92), (0.70, 0.74, 0.76), sstep(0.18, 0.45, V))
        c = mix(c, (0.36, 0.43, 0.44), sstep(0.55, 0.78, V + 0.04 * (n - 0.5)))
        c = mix(c, (0.13, 0.19, 0.21), sstep(0.78, 0.95, V))
        # oblique dark bars on the upper flank, leaning back toward the dorsal
        w = y + 0.07 * V + 0.012 * (n - 0.5)
        bar = sstep(0.35, 0.8, np.cos(2 * math.pi * w / 0.048))
        bar *= sstep(0.47, 0.6, V) * sstep(-0.56, -0.45, y) * sstep(0.30, 0.22, y)
        c = c * (1 - 0.45 * bar[..., None])
        # scattered black blotches on the rear lower flank
        rng = np.random.default_rng(813)
        for k in range(11):
            cy_, cv = rng.uniform(-0.55, -0.12), rng.uniform(0.3, 0.5)
            d = ((y - cy_) / 0.007) ** 2 + ((V - cv) / 0.03) ** 2
            c = c * (1 - 0.75 * np.exp(-d ** 2)[..., None])
        # lateral line
        c = c * (1 - 0.12 * np.exp(-((V - 0.52 - 0.03 * np.sin(U * 3)) / 0.008) ** 2)[..., None])
        # gill cover (operculum) edge and darker head top
        g = np.exp(-((y - 0.335 - 0.05 * (V - 0.45) ** 2) / 0.004) ** 2) * sstep(0.75, 0.55, V)
        c = c * (1 - 0.4 * g[..., None])
        c = mix(c, (0.10, 0.14, 0.16), sstep(0.585, 0.62, y))
        # fine scale sheen
        sc = np.abs(np.sin(y * 900 + V * 60)) * np.abs(np.sin(y * 900 - V * 60))
        c = c * (0.92 + 0.08 * sc[..., None]) * (0.95 + 0.1 * n2[..., None])
        return c
    def jaw_tex(H, W):
        U, V = uvgrid(H, W)
        c = mix((0.9, 0.9, 0.9), (0.66, 0.7, 0.72), sstep(0.2, 0.5, V))
        c = mix(c, (0.32, 0.2, 0.2), sstep(0.62, 0.75, V))
        return mix(c, (0.15, 0.17, 0.18), sstep(0.88, 0.98, U))
    def fin_tex(base, tip):
        def f(H, W):
            U, V = uvgrid(H, W)
            n = fbm(H, W, 4, 4, 820)
            c = mix(base, tip, sstep(0.3, 1.0, V) * (0.8 + 0.4 * n))
            return c * (0.88 + 0.12 * np.abs(np.sin(U * 40)))[..., None]
        return f
    A.paint(R_BODY, body_tex); A.paint(R_JAW, jaw_tex)
    A.paint(R_FIN, fin_tex((0.34, 0.38, 0.40), (0.12, 0.14, 0.16)))
    A.paint(R_TAIL, fin_tex((0.30, 0.34, 0.36), (0.10, 0.11, 0.13)))
    A.paint(R_EYE, eye_paint((0.78, 0.72, 0.55), ir=0.82))
    A.paint(R_TOOTH, solid((0.93, 0.92, 0.86))); A.paint(R_MOUTH, solid((0.18, 0.08, 0.08)))
    A.paint(R_PFIN, fin_rays((0.62, 0.64, 0.60), (0.74, 0.74, 0.66), 10, seed=815, tip=(0.42, 0.44, 0.44), tipw=0.3))
    m = atlas_mat("barracuda_skin", A, 0.32, 0.25, 0.6); _CUR_MAT[0] = m
    st = [(-0.645, 0, 0, 0.005, 0.010, 0.010), (-0.60, 0, 0, 0.010, 0.017, 0.017), (-0.53, 0, 0, 0.016, 0.025, 0.025),
          (-0.42, 0, 0, 0.026, 0.042, 0.040), (-0.28, 0, 0, 0.037, 0.060, 0.057), (-0.12, 0, 0, 0.046, 0.075, 0.072),
          (0.05, 0, 0, 0.051, 0.083, 0.080), (0.20, 0, 0, 0.051, 0.082, 0.078), (0.31, 0, 0.002, 0.047, 0.074, 0.068),
          (0.40, 0, 0.006, 0.040, 0.060, 0.050), (0.47, 0, 0.010, 0.033, 0.046, 0.030), (0.53, 0, 0.010, 0.024, 0.033, 0.016),
          (0.58, 0, 0.008, 0.015, 0.020, 0.010), (0.61, 0, 0.006, 0.008, 0.010, 0.006)]
    body_loft(st, 16, A, R_BODY, m, "body", nose=(0, 0.625, 0.004))
    jaw = [(0.25, 0, -0.03, 0.022, 0.012, 0.012), (0.30, 0, -0.037, 0.031, 0.017, 0.02), (0.35, 0, -0.04, 0.035, 0.02, 0.025), (0.42, 0, -0.038, 0.032, 0.016, 0.02), (0.50, 0, -0.033, 0.025, 0.012, 0.014),
           (0.57, 0, -0.026, 0.017, 0.009, 0.011), (0.63, 0, -0.019, 0.010, 0.007, 0.009), (0.655, 0, -0.014, 0.005, 0.005, 0.006)]
    body_loft(jaw, 12, A, R_JAW, m, "jaw", nose=(0, 0.668, -0.008))
    inner = [(0.44, 0, -0.024, 0.024, 0.014, 0.008), (0.52, 0, -0.014, 0.019, 0.010, 0.008), (0.58, 0, -0.011, 0.012, 0.008, 0.007), (0.62, 0, -0.008, 0.005, 0.005, 0.004)]
    body_loft(inner, 8, A, R_MOUTH, m, "mouth")
    # teeth: upper row points down, lower row points up, big fangs at the front
    for s in (-1, 1):
        for k, y in enumerate((0.47, 0.495, 0.52, 0.545, 0.57, 0.59)):
            xc, zc, rx, rt, rb = st_at(st, y)
            L = 0.007 + 0.004 * (k % 2)
            b = Vector((s * rx * 0.72, y, zc - rb * 0.85)); cone(b, b + Vector((0, 0.002, -L)), 0.0022, A, R_TOOTH)
        for k, y in enumerate((0.45, 0.48, 0.51, 0.54, 0.57, 0.6, 0.632)):
            xc, zc, rx, rt, rb = st_at(jaw, y)
            L = 0.006 + 0.003 * (k % 2) + (0.006 if k == 6 else 0)
            b = Vector((s * rx * 0.7, y, zc + rt * 0.8)); cone(b, b + Vector((0, 0.001, L)), 0.0022 + (0.0008 if k == 6 else 0), A, R_TOOTH)
    X = (1, 0, 0)
    fin2([(0.10, 0.07), (0.075, 0.13), (0.055, 0.162), (0.04, 0.157), (0.012, 0.12), (-0.03, 0.095), (-0.065, 0.082), (-0.05, 0.068), (0.02, 0.068)],
         (0.03, 0.08), 0.007, (0, 0, 0), (0, 1, 0), (0, 0, 1), X, A, R_FIN, name="dorsal1", tex_box=(-0.065, 0.068, 0.10, 0.162))
    fin2([(-0.325, 0.042), (-0.343, 0.09), (-0.357, 0.126), (-0.372, 0.122), (-0.38, 0.09), (-0.405, 0.05), (-0.43, 0.04), (-0.40, 0.033)],
         (-0.37, 0.048), 0.006, (0, 0, 0), (0, 1, 0), (0, 0, 1), X, A, R_FIN, name="dorsal2", tex_box=(-0.43, 0.033, -0.325, 0.126))
    fin2([(-0.335, 0.04), (-0.353, 0.085), (-0.367, 0.118), (-0.382, 0.114), (-0.39, 0.085), (-0.415, 0.048), (-0.44, 0.038), (-0.41, 0.031)],
         (-0.38, 0.045), 0.006, (0, 0, 0), (0, 1, 0), (0, 0, -1), X, A, R_FIN, name="anal", tex_box=(-0.44, 0.031, -0.335, 0.118))
    fin2([(0.012, 0.0), (0.06, 0.08), (0.12, 0.16), (0.176, 0.205), (0.158, 0.212), (0.10, 0.165), (0.05, 0.125), (0.0, 0.112),
          (-0.05, 0.125), (-0.10, 0.165), (-0.158, 0.212), (-0.176, 0.205), (-0.12, 0.16), (-0.06, 0.08), (-0.012, 0.0)],
         (0.0, 0.03), 0.008, (0, -0.60, 0), (0, 0, 1), (0, -1, 0), X, A, R_TAIL, name="caudal")
    for s in (-1, 1):
        qd = Vector((s * 0.5, -1, -0.25)).normalized(); nd = Vector((0, 0, 1)).cross(qd).normalized()
        fin2([(-0.011, -0.003), (0.011, -0.003), (0.014, 0.015), (0.012, 0.035), (0.007, 0.055), (0.002, 0.070),
              (-0.003, 0.060), (-0.007, 0.040), (-0.010, 0.018)], (0.0, 0.016), 0.0035,
             (s * 0.04, 0.30, -0.035), (0, 0, 1), qd, nd, A, R_PFIN, name="pect", tex_box=(-0.011, -0.003, 0.014, 0.070))
        qd = Vector((s * 0.3, -1, -0.2)).normalized()
        fin2([(-0.008, -0.003), (0.008, -0.003), (0.010, 0.016), (0.006, 0.034), (0.0, 0.048), (-0.005, 0.032), (-0.008, 0.014)],
             (0.0, 0.012), 0.0035, (s * 0.018, 0.04, -0.07), Vector((0, 0.2, 1)).cross(qd).normalized(), qd, (1, 0, 0), A, R_PFIN,
             name="pelvic", tex_box=(-0.008, -0.003, 0.010, 0.048))
        eye_ball((s * 0.024, 0.472, 0.017), 0.0155, (s * 1, 0.15, 0.12), A, R_EYE, scale=(1, 1, 0.75))
    finish("barracuda")

def polar_table(outline, center):
    """returns R(theta) sampler (numpy) for a star-shaped closed outline"""
    th = np.array([math.atan2(p.y - center[1], p.x - center[0]) for p in outline])
    r = np.array([math.hypot(p.x - center[0], p.y - center[1]) for p in outline])
    o = np.argsort(th); th, r = th[o], r[o]
    th = np.concatenate([th - 2 * np.pi, th, th + 2 * np.pi]); r = np.concatenate([r, r, r])
    return lambda t: np.interp(t, th, r)

# ============================================================== stingray

def m_ray():
    reset()
    A = Atlas(1024, 1024)
    R_TOP = (0, 0.5, 1, 1); R_BELLY = (0, 0, 0.625, 0.5); R_TAIL = (0.625, 0.25, 1, 0.5)
    R_EYE = (0.625, 0, 0.75, 0.125); R_BARB = (0.75, 0, 0.875, 0.125)
    half = [(0, 0.51), (0.05, 0.503), (0.14, 0.45), (0.30, 0.33), (0.48, 0.19), (0.63, 0.07), (0.715, -0.005), (0.74, -0.05),
            (0.71, -0.11), (0.60, -0.20), (0.45, -0.30), (0.30, -0.38), (0.21, -0.425), (0.175, -0.46), (0.14, -0.505),
            (0.08, -0.52), (0.04, -0.495), (0, -0.48)]
    outline = resample_closed(catmull_closed(mirror_outline(half), 10), 76)
    C = (0.0, 0.0)
    Rt = polar_table(outline, C)
    X0, XW, Y0, YH = -0.76, 1.52, -0.56, 1.1
    def torso(x, y):
        b = 1 - (x / 0.26) ** 2 - ((y + 0.03) / 0.47) ** 2
        return np.maximum(b, 0) if isinstance(b, np.ndarray) else max(b, 0.0)
    eyes = [(-0.075, 0.262), (0.075, 0.262)]
    def ztop(x, y, s):
        z = 0.02 * (1 - s * s) + 0.072 * torso(x, y) ** 0.7
        for ex, ey in eyes:
            z += 0.016 * math.exp(-((x - ex) ** 2 + (y - ey) ** 2) / 0.022 ** 2)
            z -= 0.005 * math.exp(-((x - ex * 1.1) ** 2 + (y - ey + 0.06) ** 2) / 0.015 ** 2)
        return z - 0.30 * max(0.0, abs(x) - 0.18) ** 2
    def zbot(x, y, s):
        return -(0.007 * (1 - s * s) + 0.034 * torso(x, y) ** 0.8) - 0.30 * max(0.0, abs(x) - 0.18) ** 2
    def sgrid(H, W):
        U, V = uvgrid(H, W)
        x = X0 + XW * U; y = Y0 + YH * V
        sv = np.hypot(x - C[0], y - C[1]) / Rt(np.arctan2(y - C[1], x - C[0]))
        return U, V, x, y, sv
    def top_tex(H, W):
        U, V, x, y, sv = sgrid(H, W)
        n = fbm(H, W, 5, 7, 901); n2 = fbm(H, W, 40, 56, 902)
        c = mix((0.27, 0.22, 0.15), (0.43, 0.35, 0.23), n)
        c = c * (1 - 0.18 * torso(x, y))[..., None]
        c = mix(c, (0.47, 0.42, 0.33), sstep(0.55, 1.0, sv) * 0.45)
        rng = np.random.default_rng(903)
        k = 0
        while k < 150:
            px, py = rng.uniform(-0.72, 0.72), rng.uniform(-0.5, 0.5)
            if abs(px) / 0.74 + abs(py) / 0.52 > 1.0: continue
            k += 1
            r = rng.uniform(0.005, 0.013)
            d = np.hypot(x - px, (y - py) * rng.uniform(0.8, 1.2)) / r
            c = mix(c, (0.58, 0.52, 0.40), sstep(1.0, 0.5, d) * rng.uniform(0.35, 0.7))
            c = c * (1 - 0.2 * np.exp(-((d - 1.15) / 0.25) ** 2))[..., None]
        for yy in np.arange(0.2, -0.46, -0.024):     # thorn row along the midline
            c = mix(c, (0.72, 0.66, 0.54), sstep(0.006, 0.003, np.hypot(x, y - yy)))
        for ex, ey in eyes:
            c = c * (1 - 0.55 * sstep(0.02, 0.012, np.hypot((x - ex * 1.1) / 0.8, y - ey + 0.06)))[..., None]   # spiracle
            c = c * (1 - 0.3 * sstep(0.03, 0.018, np.hypot(x - ex, y - ey)))[..., None]
        c = c * (1 - 0.35 * sstep(0.93, 1.0, sv))[..., None]    # darker rim
        return c * (0.92 + 0.12 * n2[..., None])
    def belly_tex(H, W):
        U, V, x, y, sv = sgrid(H, W)
        n = fbm(H, W, 4, 6, 905)
        c = mix((0.94, 0.92, 0.88), (0.86, 0.84, 0.80), n)
        c = mix(c, (0.74, 0.62, 0.60), sstep(0.8, 1.0, sv) * 0.7)
        for sx in (-1, 1):
            for k in range(5):           # two rows of five gill slits
                gx, gy = sx * (0.10 - k * 0.007), 0.13 - k * 0.042
                L = 0.022 - k * 0.002
                d = np.hypot((x - gx) / L, (y - gy - 0.15 * (x - gx) * sx) / 0.0035)
                c = c * (1 - 0.6 * sstep(1.0, 0.6, d))[..., None]
            c = c * (1 - 0.5 * sstep(1.0, 0.5, np.hypot((x - sx * 0.03) / 0.008, (y - 0.33) / 0.006)))[..., None]  # nostrils
        mouth = np.hypot(x / 0.04, (y - 0.295 + 2.0 * x * x) / 0.005)
        c = c * (1 - 0.65 * sstep(1.0, 0.6, mouth))[..., None]
        c = c * (1 - 0.4 * sstep(1.0, 0.5, np.hypot(x / 0.012, (y + 0.44) / 0.018)))[..., None]  # vent
        return c
    def tail_tex(H, W):
        U, V = uvgrid(H, W)
        c = mix((0.55, 0.5, 0.42), (0.24, 0.19, 0.13), sstep(0.3, 0.7, V))
        return mix(c, (0.12, 0.1, 0.08), sstep(0.6, 1.0, U))
    A.paint(R_TOP, top_tex); A.paint(R_BELLY, belly_tex); A.paint(R_TAIL, tail_tex)
    A.paint(R_EYE, eye_paint((0.35, 0.3, 0.2), pr=0.45)); A.paint(R_BARB, solid((0.82, 0.78, 0.66)))
    m = atlas_mat("ray_skin", A, 0.55, 0.0, 1.0); _CUR_MAT[0] = m
    uvp = lambda x, y: ((x - X0) / XW, (y - Y0) / YH)
    polar_disc(outline, C, 11, ztop, zbot, A, R_TOP, R_BELLY, uvp, uvp, "disc", sfn=lambda t: t ** 0.9)
    pts = []
    for i in range(16):
        t = i / 15
        pts.append((0.025 * math.sin(t * 2.6) * t, -0.42 - 0.98 * t, 0.012 - 0.03 * t + 0.02 * t * t))
    tube_uv(pts, 0.028, A, R_TAIL, 8, taper=lambda t: (1 - t) ** 1.15 * 0.93 + 0.06, name="tail", flat=0.75)
    # serrated barb lying on top of the tail, pointing back
    serr = [(0, -0.003), (0.03, -0.006)]
    for k in range(5):
        serr += [(0.045 + k * 0.016, -0.009), (0.053 + k * 0.016, -0.006)]
    serr += [(0.14, 0.0)]
    serr += [(p, -q) for p, q in serr[-2:0:-1]] + [(0, 0.003)]
    by = -0.74; bz = pts[0][2] - 0.03 * 0.33 + 0.012
    fin2(serr, (0.03, 0.0), 0.004, (0.008, by, bz), (0.03, -1, 0.12), (1, 0, 0), (0, 0.12, 1), A, R_BARB, name="barb")
    for ex, ey in eyes:
        ez = ztop(ex, ey, 0.42)
        eye_ball((ex, ey, ez - 0.006), 0.0135, (ex * 8, 0.3, 1.0), A, R_EYE, scale=(1, 1, 0.8))
    finish("ray")

# ============================================================== sea turtle

def m_turtle():
    reset()
    A = Atlas(1024, 1024)
    R_SHELL = (0, 0.375, 0.625, 1); R_PLAS = (0.625, 0.625, 1, 1); R_HEAD = (0.625, 0.375, 1, 0.625)
    R_FT = (0, 0, 0.4375, 0.375); R_FB = (0.4375, 0, 0.875, 0.375)
    R_EYE = (0.875, 0, 1, 0.125); R_DARK = (0.875, 0.125, 1, 0.25); R_CLAW = (0.875, 0.25, 1, 0.375)
    half = [(0, 0.445), (0.06, 0.457), (0.16, 0.442), (0.29, 0.385), (0.38, 0.275), (0.425, 0.125), (0.432, 0.0), (0.41, -0.13),
            (0.35, -0.27), (0.26, -0.39), (0.15, -0.48), (0.06, -0.525), (0, -0.537)]
    C = (0.0, -0.02)
    outline = resample_closed(catmull_closed(mirror_outline(half), 10), 84)
    # serrated rear marginals
    for p in outline:
        if p.y < -0.18:
            d = Vector((p.x - C[0], p.y - C[1])); ang = math.atan2(d.y, d.x)
            saw = abs(((ang / (2 * math.pi / 26)) % 1.0) - 0.5) * 2
            p += d.normalized() * 0.011 * saw * min(1.0, (-0.18 - p.y) / 0.1)
    Rt = polar_table(outline, C)
    X0, XW, Y0, YH = -0.46, 0.92, -0.57, 1.06
    def ztop(x, y, s):
        return 0.035 + 0.195 * max(0.0, 1 - s * s) ** 0.62 * (1 + 0.05 * y) + 0.008 * math.exp(-(x / 0.035) ** 2) * (1 - s)
    def zbot(x, y, s):
        return 0.03 - 0.08 * max(0.0, 1 - s * s) ** 0.5
    def sgrid(H, W):
        U, V = uvgrid(H, W)
        x = X0 + XW * U; y = Y0 + YH * V
        sv = np.hypot(x - C[0], y - C[1]) / Rt(np.arctan2(y - C[1], x - C[0]))
        return U, V, x, y, sv
    def shell_tex(H, W):
        U, V, x, y, sv = sgrid(H, W)
        n = fbm(H, W, 6, 6, 1001); n2 = fbm(H, W, 48, 48, 1002)
        seeds = [(0, yy) for yy in (0.30, 0.15, -0.01, -0.17, -0.33)] + [(sx * 0.215, yy) for sx in (-1, 1) for yy in (0.23, 0.065, -0.105, -0.27)]
        d1 = np.full((H, W), 9.0); d2 = np.full((H, W), 9.0); cid = np.zeros((H, W), int)
        for i, (sx_, sy_) in enumerate(seeds):
            d = np.hypot((x - sx_) * (1.0 if sx_ == 0 else 0.95), y - sy_)
            cl = d < d1
            d2 = np.where(cl, d1, np.minimum(d2, d)); cid = np.where(cl, i, cid); d1 = np.where(cl, d, d1)
        seam_in = (d2 - d1)                                  # 0 on a seam
        band = 0.86 + 0.01 * np.sin(np.arctan2(y - C[1], x - C[0]) * 26)
        ang = np.arctan2(y - C[1], x - C[0])
        segw = 2 * np.pi / 26
        fa = ((ang - np.pi / 2 + segw / 2) / segw) % 1.0
        seam_m = np.minimum(fa, 1 - fa) * segw * np.hypot(x - C[0], y - C[1])
        marg = sv > band
        seam = np.where(marg, np.minimum(seam_m, (sv - band) * 0.4), np.minimum(seam_in * 0.5, (band - sv) * 0.4))
        seg_id = np.floor((ang - np.pi / 2 + segw / 2) / segw).astype(int) + 100
        cell = np.where(marg, seg_id, cid)
        # per-scute colour + radial streaks from the growth centre (rear part of each scute)
        rng = np.random.default_rng(1003)
        pal = rng.random((140, 3))
        base = mix((0.24, 0.15, 0.07), (0.40, 0.27, 0.12), pal[cell % 140, 0])
        sx_arr = np.array([p[0] for p in seeds]); sy_arr = np.array([p[1] for p in seeds])
        gx = np.where(marg, x, sx_arr[cid % len(seeds)]); gy = np.where(marg, y - 0.03, sy_arr[cid % len(seeds)] - 0.05)
        th = np.arctan2(y - gy, x - gx); dd = np.hypot(x - gx, y - gy)
        ph = pal[cell % 140, 1] * 50
        streak = 0.65 * vn_at(th * 5 + ph, dd * 14, 3) + 0.35 * vn_at(th * 13 + ph, dd * 30, 4)
        c = mix(base, (0.58, 0.40, 0.17), sstep(0.45, 0.85, streak) * 0.6)
        c = mix(c, (0.13, 0.09, 0.05), sstep(0.5, 0.2, streak) * 0.45)
        rings = 0.5 + 0.5 * np.sin(seam * 900)
        c = c * (0.93 + 0.07 * rings[..., None])
        c = c * (0.55 + 0.45 * sstep(0.002, 0.014, seam))[..., None]                 # seam groove (darker)
        c = mix(c, (0.62, 0.55, 0.38), np.exp(-((seam - 0.016) / 0.004) ** 2) * 0.25)  # worn ridge next to it
        # algae film + a few barnacles near the rear
        c = mix(c, (0.30, 0.33, 0.17), sstep(0.62, 0.8, fbm(H, W, 8, 8, 1004)) * 0.4)
        for k in range(7):
            bx, by = rng.uniform(-0.3, 0.3), rng.uniform(-0.45, -0.05)
            r = rng.uniform(0.007, 0.012)
            d = np.hypot(x - bx, y - by) / r
            c = mix(c, (0.62, 0.60, 0.52), sstep(1.0, 0.75, d) * 0.85)            # barnacle plates
            c = c * (1 - 0.25 * np.exp(-((d - 0.6) / 0.12) ** 2))[..., None]      # plate seams
            c = mix(c, (0.16, 0.13, 0.10), sstep(0.35, 0.2, d))                   # dark opening
        return c * (0.9 + 0.14 * n2[..., None])
    def plas_tex(H, W):
        U, V, x, y, sv = sgrid(H, W)
        n = fbm(H, W, 6, 6, 1010)
        c = mix((0.86, 0.78, 0.52), (0.74, 0.64, 0.40), n)
        sm = np.minimum(np.abs(x), 1.0)
        for yy in (0.27, 0.12, -0.08, -0.27, -0.42):
            sm = np.minimum(sm, np.abs(y - yy - 0.12 * np.abs(x)))
        sm = np.minimum(sm, np.abs(sv - 0.78) * 0.3)
        c = c * (0.6 + 0.4 * sstep(0.0015, 0.008, sm))[..., None]
        skin = mix((0.60, 0.57, 0.46), (0.48, 0.46, 0.36), n)
        c = mix(c, skin, sstep(0.76, 0.8, sv))
        return mix(c, (0.36, 0.27, 0.15), sstep(0.9, 0.96, sv))
    def scales(H, W, cy, cx, seed, dark, light, border=(0.66, 0.60, 0.44), bw=0.1):
        f1, f2, cid = cellular(H, W, cy, cx, seed)
        n = fbm(H, W, 4, 4, seed + 1)
        rng = np.random.default_rng(seed + 2)
        pv = rng.random(int(cy) * int(cx) + 1)[cid]
        c = mix(dark, light, pv * 0.6 + n * 0.4)
        return mix(c, border, sstep(bw, bw * 0.3, f2 - f1)), f2 - f1
    def head_tex(H, W):
        U, V = uvgrid(H, W)
        c, e = scales(H, W, 7, 16, 1020, (0.20, 0.15, 0.08), (0.36, 0.28, 0.14))
        cn, en = scales(H, W, 14, 40, 1023, (0.30, 0.26, 0.17), (0.42, 0.36, 0.24), (0.60, 0.55, 0.42), 0.16)
        c = mix(cn, c, sstep(0.45, 0.6, U))
        c = mix(c, (0.80, 0.72, 0.52), sstep(0.4, 0.15, V) * 0.75)               # pale throat
        c = mix(c, (0.52, 0.44, 0.27), sstep(0.9, 0.95, U))                       # horny beak
        return c
    def flip_tex(top):
        def f(H, W):
            U, V = uvgrid(H, W)
            if top:
                c, e = scales(H, W, 6, 14, 1030, (0.18, 0.13, 0.07), (0.34, 0.26, 0.13))
                cs, es = scales(H, W, 14, 30, 1031, (0.22, 0.17, 0.10), (0.34, 0.27, 0.15), (0.55, 0.50, 0.38), 0.16)
                c = mix(cs, c, sstep(0.45, 0.65, V))     # big plates on the leading edge
            else:
                c, e = scales(H, W, 10, 24, 1032, (0.62, 0.55, 0.38), (0.78, 0.70, 0.50), (0.86, 0.80, 0.64), 0.15)
            return mix(c, (0.80, 0.74, 0.58), sstep(0.12, 0.0, V) * 0.8)      # pale trailing edge
        return f
    A.paint(R_SHELL, shell_tex); A.paint(R_PLAS, plas_tex); A.paint(R_HEAD, head_tex)
    A.paint(R_FT, flip_tex(True)); A.paint(R_FB, flip_tex(False))
    A.paint(R_EYE, eye_paint((0.18, 0.12, 0.06), pr=0.5, ir=0.85)); A.paint(R_DARK, solid((0.09, 0.07, 0.05))); A.paint(R_CLAW, solid((0.45, 0.40, 0.30)))
    m = atlas_mat("turtle_skin", A, 0.5, 0.0, 1.8); _CUR_MAT[0] = m
    uvp = lambda x, y: ((x - X0) / XW, (y - Y0) / YH)
    polar_disc(outline, C, 12, ztop, zbot, A, R_SHELL, R_PLAS, uvp, uvp, "shell", sfn=lambda t: t ** 0.85)
    st = [(0.30, 0, -0.01, 0.10, 0.065, 0.055), (0.40, 0, -0.005, 0.095, 0.064, 0.055), (0.48, 0, 0.004, 0.084, 0.062, 0.054),
          (0.54, 0, 0.014, 0.084, 0.068, 0.056), (0.60, 0, 0.022, 0.083, 0.072, 0.056), (0.65, 0, 0.026, 0.077, 0.068, 0.052),
          (0.695, 0, 0.027, 0.066, 0.060, 0.045), (0.73, 0, 0.024, 0.050, 0.048, 0.035), (0.752, 0, 0.018, 0.032, 0.033, 0.024),
          (0.764, 0, 0.012, 0.016, 0.018, 0.013)]
    body_loft(st, 18, A, R_HEAD, m, "head", nose=(0, 0.769, 0.006))
    # mouth line (jaw edge) running round the beak
    path = []
    for s_ in (-1, 1):
        side = []
        for y in (0.62, 0.655, 0.69, 0.72, 0.745, 0.76):
            xc, zc, rx, rt, rb = st_at(st, y)
            side.append((s_ * rx * 0.93, y, zc - rb * 0.36))
        path += side if s_ > 0 else side[::-1]
        if s_ < 0: path.append((0, 0.768, 0.0))
    tube_uv(path, 0.0035, A, R_DARK, 6, name="mouth")
    for s_ in (-1, 1):
        xc, zc, rx, rt, rb = st_at(st, 0.655)
        eye_ball((s_ * (rx * 0.86), 0.655, zc + rt * 0.32), 0.0175, (s_, 0.45, 0.25), A, R_EYE, scale=(1, 1, 0.8))
        # front flipper: long, curved, leading edge thick
        P = Vector((s_ * 0.66, -0.30, -0.02)).normalized(); Q = Vector((s_ * 0.30, 0.66, 0)).normalized()
        fo = [(0, 0.07), (0.12, 0.078), (0.25, 0.074), (0.40, 0.058), (0.55, 0.036), (0.66, 0.012), (0.705, -0.006), (0.66, -0.028),
              (0.53, -0.048), (0.38, -0.066), (0.22, -0.085), (0.08, -0.098), (0, -0.09)]
        fin2(fo, (0.14, 0.03), 0.042, (s_ * 0.27, 0.24, 0.0), P, Q, (0, 0, 1), A, R_FT, R_FB, K=3, edge=0.2,
             warp=lambda p, q: -0.05 * (p / 0.7) ** 2 + 0.012 * (q / 0.08), name="fflip")
        cb = Vector((s_ * 0.27, 0.24, 0.0)) + P * 0.24 + Q * 0.07
        cone(cb - Q * 0.006, cb + P * 0.016 + Q * 0.004, 0.0045, A, R_CLAW)
        P = Vector((s_ * 0.55, -0.62, -0.06)).normalized(); Q = Vector((s_ * 0.62, 0.55, 0)).normalized()
        ro = [(0, 0.045), (0.08, 0.056), (0.16, 0.066), (0.23, 0.066), (0.28, 0.052), (0.31, 0.026), (0.318, 0.0), (0.305, -0.032),
              (0.265, -0.060), (0.20, -0.072), (0.12, -0.064), (0.05, -0.052), (0, -0.045)]
        fin2(ro, (0.08, 0.0), 0.03, (s_ * 0.16, -0.33, 0.0), P, Q, (0, 0, 1), A, R_FT, R_FB, K=2, name="rflip",
             warp=lambda p, q: -0.015 * (p / 0.3) ** 2)
    tube_uv([(0, -0.44, 0.0), (0, -0.52, -0.004), (0, -0.585, -0.012)], 0.03, A, R_HEAD, 8, taper=lambda t: 1 - 0.85 * t, name="tail", flat=0.6)
    finish("turtle")

# ============================================================== hammerhead

def m_hammerhead():
    reset()
    A = Atlas(1024, 1024)
    R_BODY = (0, 0.5, 1, 1); R_HTOP = (0, 0.25, 0.5, 0.5); R_HBOT = (0.5, 0.25, 1, 0.5)
    R_FIN = (0, 0, 0.375, 0.25); R_PT = (0.375, 0, 0.6875, 0.25); R_PB = (0.6875, 0, 0.9375, 0.25); R_EYE = (0.9375, 0, 1, 0.0625)
    TOP = (0.34, 0.37, 0.36); BELLY = (0.90, 0.90, 0.87)
    YT, YN = -1.9, 1.88
    def body_tex(H, W):
        U, V = uvgrid(H, W)
        y = YT + (YN - YT) * U
        n = fbm(H, W, 4, 24, 1101); n2 = fbm(H, W, 24, 160, 1102)
        edge = 0.42 + 0.05 * (n - 0.5) + 0.012 * np.sin(U * 60)
        k = sstep(edge - 0.03, edge + 0.04, V)
        top = mix(TOP, (0.27, 0.30, 0.30), sstep(0.75, 1.0, V))
        c = mix(BELLY, top, k)
        c = c * (0.93 + 0.1 * n2[..., None])
        for gy in np.linspace(1.08, 0.80, 5):                 # gill slits
            d = np.hypot((y - gy + 0.03 * (V - 0.55)) / 0.007, (V - 0.55) / 0.09)
            c = c * (1 - 0.55 * sstep(1.0, 0.7, d))[..., None]
        mouth = np.hypot((y - 1.58 + 0.9 * V ** 2) / 0.01, V / 0.16)
        c = mix(c, (0.25, 0.18, 0.18), sstep(1.0, 0.7, mouth))
        rng = np.random.default_rng(1103)
        for i in range(6):                                     # a few healed scars
            sy, sv = rng.uniform(-1.0, 1.0), rng.uniform(0.55, 0.9)
            d = np.abs((V - sv) - (y - sy) * rng.uniform(-0.6, 0.6)) / 0.006
            c = mix(c, (0.62, 0.62, 0.6), sstep(1.0, 0.3, d) * sstep(0.08, 0.0, np.abs(y - sy)) * 0.6)
        return c
    def head_tex(top):
        def f(H, W):
            U, V = uvgrid(H, W)
            n = fbm(H, W, 4, 12, 1110)
            if top:
                c = mix(TOP, (0.27, 0.30, 0.30), n * 0.6)
                c = c * (1 - 0.35 * sstep(0.04, 0.0, V) * (np.abs(U - 0.5) > 0.12))[..., None]   # nostril groove
                return c
            c = mix(BELLY, (0.80, 0.80, 0.78), n)
            rng = np.random.default_rng(1111)
            pts = rng.random((260, 2))
            for px, pv in pts:                                 # ampullae pores
                c = c * (1 - 0.35 * sstep(0.006, 0.002, np.hypot((U - px) * 2, V - pv)))[..., None]
            return mix(c, TOP, sstep(0.08, 0.0, V) * 0.7)
        return f
    def fin_tex(top_side, white=False):
        def f(H, W):
            U, V = uvgrid(H, W)
            n = fbm(H, W, 4, 4, 1120)
            c = mix(TOP, (0.18, 0.20, 0.20), sstep(0.6, 1.0, V) * (0.7 + 0.3 * n))
            if white:
                c = mix(BELLY, (0.30, 0.32, 0.32), sstep(0.78, 1.0, V))
            return c * (0.94 + 0.06 * np.abs(np.sin(U * 50)))[..., None]
        return f
    A.paint(R_BODY, body_tex); A.paint(R_HTOP, head_tex(True)); A.paint(R_HBOT, head_tex(False))
    A.paint(R_FIN, fin_tex(True)); A.paint(R_PT, fin_tex(True)); A.paint(R_PB, fin_tex(False, True))
    A.paint(R_EYE, eye_paint((0.12, 0.1, 0.06), pr=0.55))
    m = atlas_mat("hammerhead_skin", A, 0.42, 0.0, 0.6); _CUR_MAT[0] = m
    st = []
    for j in range(26):
        t = j / 25
        r = 0.42 * math.sin(min(0.6, t) * 1.02 * math.pi + 0.02 * math.pi) ** 0.75
        if t > 0.6: r *= 1 - 0.56 * ((t - 0.6) / 0.4) ** 1.6
        if t < 0.25: r *= 0.55 + 0.45 * (t / 0.25)
        rr = (r * 0.95 + 0.02) * (1 - 0.3 * sstep(0.75, 1.0, t))
        y = YT + (YN - YT) * t
        row = (y, 0, -0.03 * (1 - t) + 0.03 * max(0, t - 0.85) / 0.15, r * 0.82, rr, rr * 0.8)
        # head: narrows and flattens into the cephalofoil instead of ending in a blunt cap
        HEAD = [(1.20, 0.250, 0.290, 0.232, -0.005), (1.40, 0.218, 0.222, 0.172, 0.000), (1.55, 0.186, 0.162, 0.120, 0.008),
                (1.68, 0.156, 0.110, 0.078, 0.018), (1.78, 0.130, 0.072, 0.048, 0.028), (1.88, 0.100, 0.034, 0.022, 0.036)]
        if y > 1.2:
            for a_, b_ in zip(HEAD, HEAD[1:]):
                if a_[0] <= y <= b_[0] + 1e-6:
                    f = (y - a_[0]) / (b_[0] - a_[0])
                    rx_, rt_, rb_, zc_ = [a_[k] + (b_[k] - a_[k]) * f for k in (1, 2, 3, 4)]
                    row = (y, 0, zc_, rx_, rt_, rb_)
        st.append(row)
    body_loft(st, 20, A, R_BODY, m, "body")
    # ---- cephalofoil (the "hammer"): a swept wing with an airfoil section, eyes at the tips
    W = 0.66
    qs = [0, 0.03, 0.1, 0.22, 0.38, 0.56, 0.75, 0.9, 1.0]
    ring = [(q, 1) for q in qs] + [(q, -1) for q in qs[-2:0:-1]]
    NR = len(ring)
    verts, vinfo = [], []
    ss = [math.copysign(abs(math.sin(math.pi / 2 * k / 14)), k) for k in range(-14, 15)]
    ss[0] = -0.995; ss[-1] = 0.995
    def sec(s_):
        a = abs(s_)
        yf = 2.03 - 0.17 * s_ * s_ - 0.016 * math.exp(-(s_ / 0.07) ** 2) - 0.01 * math.exp(-((a - 0.42) / 0.07) ** 2)
        ch = 0.19 + 0.23 * (1 - a) ** 1.6                                # deep chord where it joins the head
        th = 0.07 * (1 - 0.35 * a) + 0.028 * sstep(0.80, 0.96, a)      # thin blade, slightly thickened eye lobes at the tips
        zc = 0.03 - 0.035 * s_ * s_
        e = math.sqrt(max(0.0, 1 - ((a - 0.88) / 0.12) ** 2)) if a > 0.88 else 1.0
        return yf, ch, th, zc, e
    for s_ in ss:
        yf, ch, th, zc, e = sec(s_)
        ye = yf - ch * 0.32          # eye/rounding centre
        for q, side in ring:
            f = (math.sqrt(q) * (1 - q)) / 0.385
            if abs(s_) > 0.8: f = f + (math.sin(math.pi * q) - f) * sstep(0.8, 0.95, abs(s_))     # rounder section at the eye lobe
            y = yf - q * ch; z = zc + (th * 0.6 if side > 0 else -th * 0.4) * f
            y = ye + (y - ye) * e; z = zc + (z - zc) * (0.35 + 0.65 * e)
            verts.append((W * s_, y, z)); vinfo.append(((s_ + 1) / 2, q))
    faces, fuv = [], []
    NS = len(ss)
    for i in range(NS - 1):
        for k in range(NR):
            k2 = (k + 1) % NR
            idx = (i * NR + k, i * NR + k2, (i + 1) * NR + k2, (i + 1) * NR + k)
            reg = R_HTOP if (k < len(qs) - 1) else R_HBOT
            faces.append(idx); fuv.append([A.map(reg, *vinfo[t]) for t in idx])
    for i, s_ in ((0, ss[0]), (NS - 1, ss[-1])):
        yf, ch, th, zc, e = sec(s_)
        verts.append((W * s_ * 1.002, yf - ch * 0.32, zc)); c = len(verts) - 1; vinfo.append(((s_ + 1) / 2, 0.3))
        for k in range(NR):
            idx = (i * NR + k, i * NR + (k + 1) % NR, c)
            faces.append(idx); fuv.append([A.map(R_HTOP, *vinfo[t]) for t in idx])
    mk(verts, faces, fuv, m, "hammer")
    for s_ in (-1, 1):
        yf, ch, th, zc, e = sec(0.99)
        eye_ball((s_ * (W * 0.985), yf - ch * 0.32, zc + th * 0.08), 0.022, (s_, 0.2, 0.0), A, R_EYE, scale=(1, 1, 0.9))
    X = (1, 0, 0)
    fin2([(0.62, 0.36), (0.45, 0.62), (0.25, 0.95), (0.08, 1.19), (-0.02, 1.255), (-0.065, 1.22), (-0.035, 1.02), (-0.07, 0.78),
          (-0.15, 0.55), (-0.27, 0.41), (-0.22, 0.36), (0.1, 0.34)], (0.2, 0.45), 0.055, (0, 0, 0), (0, 1, 0), (0, 0, 1), X, A, R_FIN,
         K=3, name="dorsal", tex_box=(-0.27, 0.34, 0.62, 1.255))
    fin2([(-1.06, 0.22), (-1.12, 0.36), (-1.16, 0.42), (-1.19, 0.39), (-1.22, 0.31), (-1.32, 0.25), (-1.28, 0.21)], (-1.16, 0.25), 0.03,
         (0, 0, 0), (0, 1, 0), (0, 0, 1), X, A, R_FIN, name="dorsal2", tex_box=(-1.32, 0.21, -1.06, 0.42))
    fin2([(-1.04, 0.18), (-1.11, 0.37), (-1.15, 0.43), (-1.19, 0.41), (-1.24, 0.31), (-1.35, 0.24), (-1.3, 0.18)], (-1.16, 0.24), 0.03,
         (0, 0, 0), (0, 1, 0), (0, 0, -1), X, A, R_PB, name="anal", tex_box=(-1.35, 0.18, -1.04, 0.43))
    fin2([(-1.66, 0.10), (-1.80, 0.30), (-1.98, 0.58), (-2.12, 0.78), (-2.20, 0.82), (-2.225, 0.785), (-2.15, 0.66), (-2.17, 0.58),
          (-2.06, 0.42), (-1.99, 0.22), (-1.95, 0.08), (-1.97, -0.06), (-2.06, -0.30), (-2.12, -0.42), (-2.07, -0.44), (-1.92, -0.26),
          (-1.78, -0.09), (-1.66, -0.07)], (-1.80, 0.04), 0.05, (0, 0, 0), (0, 1, 0), (0, 0, 1), X, A, R_FIN, K=3, name="caudal",
         tex_box=(-2.225, -0.44, -1.66, 0.82))
    for s_ in (-1, 1):
        P = Vector((s_ * 0.74, -0.66, -0.30)).normalized()
        Q = (Vector((0, 1, 0)) - P * P.y).normalized()
        N = P.cross(Q); N = N if N.z > 0 else -N
        fin2([(0, 0.20), (0.25, 0.15), (0.55, 0.09), (0.85, 0.025), (1.04, -0.055), (1.0, -0.09), (0.8, -0.06), (0.55, -0.04),
              (0.3, -0.06), (0.12, -0.12), (0, -0.14)], (0.2, 0.04), 0.05, (s_ * 0.27, 0.72, -0.16), P, Q, N, A, R_PT, R_PB, K=3,
             name="pect", warp=lambda p, q: -0.03 * p * p)
        P = Vector((s_ * 0.35, -1, -0.25)).normalized()
        Q = Vector((s_ * 1, 0, -0.55)).normalized(); Q = (Q - P * Q.dot(P)).normalized()
        N = P.cross(Q); N = N if N.z > 0 else -N
        fin2([(0, 0.0), (0.0, 0.04), (0.17, 0.16), (0.24, 0.15), (0.21, 0.05), (0.14, 0.0)], (0.06, 0.04), 0.03,
             (s_ * 0.14, -0.68, -0.26), P, Q, N, A, R_PT, R_PB, name="pelvic")
    finish("hammerhead")

# ============================================================== moray eel

def ribbon_fin(base, edge, thick, A, reg, name="ribbon"):
    """Continuous fin: lists of base points (buried in the body) and edge points; lens section, X-normal thickness."""
    n = len(base); vs, vuv = [], []
    for i in range(n):
        B, E = Vector(base[i]), Vector(edge[i])
        M = B.lerp(E, 0.45); t = thick * 0.5
        u = i / (n - 1)
        for pnt, v in ((E, 1.0), (M + Vector((t, 0, 0)), 0.45), (B + Vector((t * 1.3, 0, 0)), 0.0),
                       (B - Vector((t * 1.3, 0, 0)), 0.0), (M - Vector((t, 0, 0)), 0.45)):
            vs.append(tuple(pnt)); vuv.append((u, v))
    fs, fuv = [], []
    for i in range(n - 1):
        for k in range(5):
            k2 = (k + 1) % 5
            idx = (i * 5 + k, i * 5 + k2, (i + 1) * 5 + k2, (i + 1) * 5 + k)
            fs.append(idx); fuv.append([A.map(reg, *vuv[q]) for q in idx])
    for e in (0, n - 1):
        idx = tuple(e * 5 + k for k in range(5))
        fs.append(idx); fuv.append([A.map(reg, *vuv[q]) for q in idx])
    return mk(vs, fs, fuv, _CUR_MAT[0], name)

def m_eel():
    reset()
    A = Atlas(1024, 1024)
    YT, YN = -1.0, 1.075
    R_BODY = (0, 0.5, 1, 1); R_FIN = (0, 0.25, 1, 0.5); R_JAW = (0, 0.125, 0.5, 0.25); R_MOUTH = (0.5, 0.125, 0.75, 0.25)
    R_EYE = (0.75, 0.125, 0.875, 0.25); R_TOOTH = (0.875, 0.125, 1, 0.25)
    def sub(reg, ya, yb):
        u0, v0, u1, v1 = reg
        return (u0 + (u1 - u0) * (ya - YT) / (YN - YT), v0, u0 + (u1 - u0) * (yb - YT) / (YN - YT), v1)
    def mottle(H, W, cy, cx, seed, dark=1.0):
        """olive-green skin broken by irregular dark brown blotches and fine pale freckles"""
        n = fbm(H, W, cy, cx, seed, 5)
        n2 = fbm(H, W, cy * 2.3, cx * 2.3, seed + 5, 4)
        c = mix((0.34, 0.33, 0.14), (0.42, 0.42, 0.18), n2)
        blot = sstep(0.50, 0.60, n * 0.65 + n2 * 0.35)
        c = mix(c, (0.13, 0.11, 0.05), blot * 0.85 * dark)
        c = mix(c, (0.22, 0.20, 0.08), sstep(0.47, 0.5, n * 0.65 + n2 * 0.35) * (1 - blot) * 0.5)   # soft blotch halo
        f1, f2, cid = cellular(H, W, cy * 3, cx * 3, seed + 9)
        rng = np.random.default_rng(seed + 2)
        keep = (rng.random(int(cy * 3) * int(cx * 3) + 1) < 0.45)[cid]
        c = mix(c, (0.62, 0.62, 0.34), sstep(0.22, 0.12, f1) * keep * 0.75)            # pale freckles
        return c
    def body_tex(H, W):
        U, V = uvgrid(H, W)
        y = YT + (YN - YT) * U
        c = mottle(H, W, 6, 40, 1201)
        belly = mix((0.55, 0.54, 0.30), (0.45, 0.44, 0.22), fbm(H, W, 4, 30, 1205))
        belly = mix(belly, c, 0.35)
        c = mix(belly, c, sstep(0.10, 0.34, V + 0.08 * (fbm(H, W, 3, 40, 1206) - 0.5)))
        c = c * (1 - 0.28 * sstep(0.55, 1.0, V))[..., None]    # darker back
        # gill opening: small dark round pore low on the flank behind the head
        d = np.hypot((y - 0.64) / 0.012, (V - 0.40) / 0.07)
        c = c * (1 - 0.85 * sstep(1.0, 0.5, d))[..., None]
        # head: finer mottling, pale lip line on the upper jaw
        hd = mottle(H, W, 12, 80, 1210) * 0.92
        c = mix(c, hd, sstep(0.70, 0.80, y))
        lip = np.exp(-((V - 0.07) / 0.06) ** 2) * sstep(0.82, 0.88, y)
        c = mix(c, (0.62, 0.58, 0.42), lip * 0.6)
        return c * (0.94 + 0.08 * fbm(H, W, 30, 200, 1207)[..., None])
    def fin_tex(H, W):
        U, V = uvgrid(H, W)
        c = mottle(H, W, 3, 40, 1220) * 0.8
        c = mix(c, (0.08, 0.08, 0.03), sstep(0.65, 0.95, V) * 0.7)        # dark rim
        c = mix(c, (0.66, 0.66, 0.36), np.exp(-((V - 0.97) / 0.025) ** 2) * 0.7)   # thin pale edge line
        return c
    def jaw_tex(H, W):
        U, V = uvgrid(H, W)
        c = mottle(H, W, 4, 26, 1230)
        c = mix((0.58, 0.56, 0.36), c, sstep(0.05, 0.3, V))
        return mix(c, (0.62, 0.42, 0.38), sstep(0.72, 0.85, V))        # pinkish inner lip
    def mouth_tex(H, W):
        U, V = uvgrid(H, W)
        c = mix((0.26, 0.10, 0.09), (0.05, 0.02, 0.02), sstep(0.85, 0.15, U))
        return c * (0.55 + 0.45 * sstep(0.0, 0.8, V))[..., None]
    A.paint(R_BODY, body_tex); A.paint(R_FIN, fin_tex); A.paint(R_JAW, jaw_tex); A.paint(R_MOUTH, mouth_tex)
    A.paint(R_EYE, eye_paint((0.70, 0.74, 0.62), pr=0.42, ir=0.8)); A.paint(R_TOOTH, solid((0.90, 0.88, 0.80)))
    m = atlas_mat("eel_skin", A, 0.35, 0.0, 1.2); _CUR_MAT[0] = m
    # body: laterally compressed, thickest just behind the head, compressed paddle-like tail
    prof = [(-1.0, 0.005, 0.014, 0.012), (-0.95, 0.014, 0.036, 0.032), (-0.85, 0.025, 0.054, 0.050),
            (-0.70, 0.038, 0.070, 0.066), (-0.50, 0.054, 0.088, 0.083), (-0.25, 0.068, 0.100, 0.095),
            (0.0, 0.077, 0.108, 0.102), (0.25, 0.083, 0.113, 0.106), (0.45, 0.087, 0.117, 0.108),
            (0.60, 0.091, 0.122, 0.106), (0.70, 0.093, 0.130, 0.100), (0.76, 0.090, 0.130, 0.088)]
    def bend(y):     # gentle lateral S, none at the head
        w = sstep(0.55, -0.4, y)
        return 0.026 * math.sin((y + 0.2) * 3.4) * w
    st = [(y, bend(y), (0.0 if y < 0.55 else 0.012 * (y - 0.55) / 0.21), rx * 1.13, rt, rb) for (y, rx, rt, rb) in prof]
    head = [(0.76, 0, 0.012, 0.090, 0.130, 0.088), (0.81, 0, 0.020, 0.083, 0.116, 0.062), (0.87, 0, 0.029, 0.070, 0.088, 0.040),
            (0.93, 0, 0.034, 0.056, 0.060, 0.028), (0.98, 0, 0.035, 0.044, 0.045, 0.022), (1.02, 0, 0.033, 0.032, 0.032, 0.017),
            (1.05, 0, 0.030, 0.020, 0.020, 0.012), (1.066, 0, 0.028, 0.010, 0.010, 0.008)]
    head = [(y, xc, zc, rx * (1.13 - 0.13 * sstep(0.76, 1.0, y)), rt, rb) for (y, xc, zc, rx, rt, rb) in head]
    body_loft(st + head[1:], 18, A, sub(R_BODY, -1.0, 1.066), m, "body", tail=(bend(-1.0), -1.012, 0.0), nose=(0, 1.075, 0.027))
    jaw = [(0.70, 0, -0.040, 0.084, 0.050, 0.062), (0.77, 0, -0.064, 0.076, 0.034, 0.050), (0.84, 0, -0.084, 0.064, 0.024, 0.038),
           (0.91, 0, -0.100, 0.051, 0.018, 0.028), (0.97, 0, -0.111, 0.038, 0.014, 0.021), (1.01, 0, -0.117, 0.026, 0.011, 0.015),
           (1.035, 0, -0.120, 0.013, 0.008, 0.009)]
    jaw = [(y, xc, zc - 0.012 * sstep(0.75, 1.0, y), rx * (1.12 - 0.1 * sstep(0.75, 1.0, y)), rt, rb) for (y, xc, zc, rx, rt, rb) in jaw]
    body_loft(jaw, 14, A, R_JAW, m, "jaw", nose=(0, 1.046, -0.132))
    # mouth cavity between the jaws
    cav = []
    for y in (0.74, 0.80, 0.86, 0.92, 0.96, 0.99):
        hx, hz, hrx, hrt, hrb = st_at(head, y); jx, jz, jrx, jrt, jrb = st_at(jaw, y)
        up = hz - hrb * 0.6; lo = jz + jrt * 0.4
        cav.append((y, 0, (up + lo) / 2, 0.72 * min(hrx, jrx), (up - lo) / 2, (up - lo) / 2))
    body_loft(cav, 10, A, R_MOUTH, m, "mouth")
    # teeth: two rows of slender backward-hooked teeth + a pair of long median fangs in the upper jaw
    for s in (-1, 1):
        for k, y in enumerate(np.linspace(0.83, 1.02, 7)):
            hx, hz, hrx, hrt, hrb = st_at(head, y)
            b = Vector((s * hrx * 0.62, y, hz - hrb * 0.8)); L = 0.010 + 0.004 * (k % 2)
            cone(b, b + Vector((0, -0.003, -L)), 0.0024, A, R_TOOTH, name="tooth")
        for k, y in enumerate(np.linspace(0.80, 1.02, 8)):
            jx, jz, jrx, jrt, jrb = st_at(jaw, y)
            b = Vector((s * jrx * 0.62, y, jz + jrt * 0.7)); L = 0.009 + 0.004 * (k % 2)
            cone(b, b + Vector((0, -0.003, L)), 0.0024, A, R_TOOTH, name="tooth")
    for y in (0.995, 1.025):
        hx, hz, hrx, hrt, hrb = st_at(head, y)
        b = Vector((0, y, hz - hrb * 0.7)); cone(b, b + Vector((0, -0.004, -0.02)), 0.003, A, R_TOOTH, name="fang")
    # small eyes high on the head, tubular front nostrils at the snout tip
    for s in (-1, 1):
        hx, hz, hrx, hrt, hrb = st_at(head, 0.935)
        eye_ball((s * hrx * 0.72, 0.93, hz + hrt * 0.52), 0.0135, (s, 0.35, 0.5), A, R_EYE, scale=(1, 1, 0.85))
        tube_uv([(s * 0.010, 1.054, 0.040), (s * 0.012, 1.062, 0.046), (s * 0.013, 1.066, 0.050)], 0.0045, A, R_JAW, 6, name="nostril")
    # continuous dorsal fin from behind the head, round the tail tip, into the anal fin under the rear half
    sil = []      # side silhouette of the body (y, z) with outward normal, running dorsal -> tail tip -> belly
    ys_top = np.linspace(0.66, -0.99, 34)
    for y in ys_top:
        xc, zc, rx, rt, rb = st_at(st, y); sil.append((y, zc + rt))
    for a in np.linspace(0.25, 0.75, 5):        # round the tail tip
        ang = math.pi * a
        sil.append((-1.0 - 0.006 * math.sin(ang), 0.012 * math.cos(ang) * 0.8))
    for y in np.linspace(-0.99, -0.02, 22):
        xc, zc, rx, rt, rb = st_at(st, y); sil.append((y, zc - rb))
    S = len(sil); base, edge = [], []
    lens = [0.0]
    for i in range(1, S):
        lens.append(lens[-1] + math.hypot(sil[i][0] - sil[i - 1][0], sil[i][1] - sil[i - 1][1]))
    tot = lens[-1]; ltip = lens[34 + 2]
    for i in range(S):
        y, z = sil[i]
        a = sil[max(0, i - 1)]; b = sil[min(S - 1, i + 1)]
        ty, tz = b[0] - a[0], b[1] - a[1]; ln = math.hypot(ty, tz) or 1
        ny, nz = -tz / ln, ty / ln                 # left normal of the travel direction (outward here)
        if i < 34 + 2: nz = abs(nz) if i < 34 else nz
        L = lens[i]
        if L <= ltip:
            f = L / ltip
            h = 0.016 + 0.030 * sstep(0.0, 0.10, f) + 0.012 * f        # dorsal grows toward the tail
        else:
            f = (L - ltip) / (tot - ltip)
            h = 0.048 * (1 - f) ** 0.7 * sstep(1.0, 0.8, f) + 0.004
        if L < 0.02: h *= L / 0.02 + 0.2
        bx = bend(y)
        base.append((bx, y - ny * 0.016, z - nz * 0.016)); edge.append((bx, y + ny * h, z + nz * h))
    ribbon_fin(base, edge, 0.008, A, R_FIN, name="fin")
    finish("eel")

BUILDERS = [m_fish, m_barracuda, m_ray, m_turtle, m_hammerhead, m_eel]
