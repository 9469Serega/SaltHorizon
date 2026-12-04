"""Land creatures + third-person player, rebuilt with anatomical lofts, painted UV textures
(fur flow along the body, snake scales, feathers, crab shell) and proper joints.
Exports: goat, snake, crab, seagull, boar, player (same names / pivots / sizes as the base)."""
import sys, runpy, math, random
L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
globals().update({k: v for k, v in L.items() if not k.startswith("__")})
import bpy, bmesh
from mathutils import Vector, Matrix, Euler
import numpy as np

# ================================================================ texture helpers (tileable)

def fnoise(S, sx, sy, seed):
    """Perfectly tileable gaussian-filtered noise; sx/sy = feature size in pixels along u/v."""
    rng = np.random.default_rng(seed)
    w = rng.standard_normal((S, S))
    fy = np.fft.fftfreq(S)[:, None]; fx = np.fft.fftfreq(S)[None, :]
    filt = np.exp(-((fx * sx) ** 2 + (fy * sy) ** 2) * (math.pi ** 2) * 0.5)
    n = np.real(np.fft.ifft2(np.fft.fft2(w) * filt))
    return ((n - n.mean()) / (n.std() + 1e-9)).astype(np.float32)

def _grid(S):
    y, x = np.mgrid[0:S, 0:S].astype(np.float32)
    return x / S, y / S          # u (around), v (along)

def _smooth01(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)

def tex_mat(name, rgb, height=None, rough=0.8, bump=1.0, metal=0.0, double=False, spec=0.5):
    """Material from a painted rgb array (S,S,3) + optional height map -> tangent normal map."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = _img(name + "_tex", rgb)
    nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
    if height is not None and bump > 0:
        h = (height - height.mean()) / (height.std() + 1e-6)
        gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * bump * 0.25
        gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * bump * 0.25
        nrm = np.dstack([-gx, -gy, np.ones_like(h)])
        nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
        nimg = _img(name + "_nrm", nrm * 0.5 + 0.5)
        nimg.colorspace_settings.name = "Non-Color"
        tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = nimg
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if double:
        m.use_backface_culling = False
    else:
        m.use_backface_culling = True
    return m

def plain(name, c, rough=0.6, metal=0.0, var=0.06, seed=3, S=64):
    n = fnoise(S, 6, 6, seed)
    rgb = np.stack([np.full((S, S), c[i], np.float32) * (1 + var * n) for i in range(3)], -1)
    return tex_mat(name, rgb, None, rough, 0, metal)

def fur_tex(S, base, seed, streak=18.0, fine=1.4, var=0.12, dark=0.25, stripe=None, belly=None, contrast=1.0):
    """Hair flowing along v. stripe=(rgb, width) along u=0.25 (top), belly=(rgb, width) around u=0.75."""
    u, v = _grid(S)
    h = 0.65 * fnoise(S, fine, streak, seed) + 0.35 * fnoise(S, fine * 3, streak * 2.2, seed + 1)
    clump = fnoise(S, 10, 28, seed + 2)
    big = fnoise(S, 70, 90, seed + 3)
    col = np.stack([np.full((S, S), base[i], np.float32) for i in range(3)], -1)
    if belly is not None:
        bc, bw = belly
        d = np.abs(((u - 0.75 + 0.5) % 1.0) - 0.5)
        w = 1 - _smooth01(bw * 0.55, bw, d + 0.008 * clump)
        col = col * (1 - w[..., None]) + np.array(bc, np.float32) * w[..., None]
    if stripe is not None:
        sc, sw = stripe
        d = np.abs(((u - 0.25 + 0.5) % 1.0) - 0.5)
        w = 1 - _smooth01(sw * 0.4, sw, d + 0.006 * clump)
        col = col * (1 - w[..., None]) + np.array(sc, np.float32) * w[..., None]
    shade = 1 + contrast * (0.16 * np.tanh(h) + 0.07 * clump) + var * big
    shade -= dark * np.clip(-h - 1.2, 0, 2) * 0.5      # dark gaps between locks
    rgb = col * shade[..., None]
    return rgb, h + 0.4 * clump

# ================================================================ mesh helpers

def _catmull(arr, seg):
    """Catmull-Rom resample of an (N,D) array (all columns interpolated together)."""
    P = np.asarray(arr, np.float64)
    if len(P) < 3 or seg <= 1:
        return P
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

def build(verts, faces, uvs, m, name, smooth=True, recalc=True):
    """Mesh with explicit per-face-corner UVs, outward normals."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.update()
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        fu = uvs[poly.index]
        for k, li in enumerate(poly.loop_indices):
            uvl.data[li].uv = fu[k]
    if recalc:
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    if m is not None:
        for mm in (m if isinstance(m, (list, tuple)) else [m]):
            me.materials.append(mm)
    bpy.context.view_layer.objects.active = o
    return o

def ring_pts(n, rx, rzt, rzb, ex=2.0, zoff=0.0, xoff=0.0, rxb=None):
    """2D cross-section (x side, z up) as list of (x,z): superellipse with separate top/bottom heights."""
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        c, s = math.cos(a), math.sin(a)
        e = 2.0 / ex
        x = math.copysign(abs(c) ** e, c)
        z = math.copysign(abs(s) ** e, s)
        rxx = rx if (rxb is None or s >= 0) else rx + (rxb - rx) * min(1, -s * 1.5)
        pts.append((x * rxx + xoff, z * (rzt if s >= 0 else rzb) + zoff))
    return pts

def sweep(ctrl, n=16, m=None, name="sweep", seg=3, up=(0, 0, 1), cap0=True, cap1=True,
          uscale=1.0, vscale=1.0, vmode="len", ring_fn=None, smooth=True, girth_v=False, vnorm=False, mat_fn=None):
    """Loft rings along a path.
    ctrl rows: (x, y, z, rx, rzt, rzb, ex) ; ex optional (superellipse exponent, 2 = ellipse).
    Frames: S = T x up (side), U = S x T (up-ish).  ring_fn(t, j, pts2d) may edit the 2D ring.
    UV: u = around (0.25 = U side / top), v = arc length * vscale (or length / girth if girth_v)."""
    C = [list(r) + [2.0] * (7 - len(r)) for r in ctrl]
    P = _catmull(C, seg)
    N = len(P)
    upv = Vector(up)
    verts, faces, uvs = [], [], []
    vcur = 0.0; vlist = []
    prevS = None
    for j in range(N):
        c = Vector(P[j][:3])
        if j < N - 1: T = (Vector(P[j + 1][:3]) - c)
        else: T = (c - Vector(P[j - 1][:3]))
        if j > 0 and j < N - 1: T = Vector(P[j + 1][:3]) - Vector(P[j - 1][:3])
        T.normalize()
        S = T.cross(upv)
        if S.length < 1e-4: S = prevS if prevS is not None else Vector((1, 0, 0))
        S.normalize(); prevS = S
        U = S.cross(T).normalized()
        rx, rzt, rzb, ex = P[j][3], P[j][4], P[j][5], P[j][6]
        pts = ring_pts(n, rx, rzt, rzb, ex)
        t = j / (N - 1)
        if ring_fn: pts = ring_fn(t, j, pts)
        for (x, z) in pts:
            verts.append(c + S * x + U * z)
        if j > 0:
            ds = (c - Vector(P[j - 1][:3])).length
            if girth_v:
                g = math.pi * (P[j][3] + (P[j][4] + P[j][5]) * 0.5)
                vcur += ds / max(g, 1e-4) * vscale
            else:
                vcur += ds * vscale
        vlist.append(vcur)
    if vnorm:
        vlist = [vv / max(vlist[-1], 1e-6) * vscale for vv in vlist]
    for j in range(N - 1):
        for i in range(n):
            i2 = (i + 1) % n
            faces.append((j * n + i, j * n + i2, (j + 1) * n + i2, (j + 1) * n + i))
            u0, u1 = i / n * uscale, (i + 1) / n * uscale
            uvs.append(((u0, vlist[j]), (u1, vlist[j]), (u1, vlist[j + 1]), (u0, vlist[j + 1])))
    for (cap, j, sgn) in ((cap0, 0, -1), (cap1, N - 1, 1)):
        if not cap: continue
        ring = list(range(j * n, j * n + n))
        ctr = sum((verts[k] for k in ring), Vector()) / n
        verts.append(ctr); ci = len(verts) - 1
        for i in range(n):
            i2 = (i + 1) % n
            faces.append((ring[i], ring[i2], ci))
            uvs.append(((i / n * uscale, vlist[j]), ((i + 1) / n * uscale, vlist[j]), ((i + 0.5) / n * uscale, vlist[j] - sgn * 0.004)))
    o = build(verts, faces, uvs, m, name, smooth)
    if mat_fn is not None:
        nq = (N - 1) * n
        for p in o.data.polygons:
            t = (p.index // n) / max(N - 2, 1) if p.index < nq else (0.0 if (p.index - nq) < n and cap0 else 1.0)
            p.material_index = mat_fn(t)
    return o

def loft_rings(rings, m, name="loft", cap0=True, cap1=True, smooth=True, closed=True, uv_fn=None):
    """rings: list of lists of 3D points (same count). closed=False -> open strip rings."""
    n = len(rings[0]); R = len(rings)
    verts = [Vector(p) for r in rings for p in r]
    faces, uvs = [], []
    cnt = n if closed else n - 1
    for j in range(R - 1):
        for i in range(cnt):
            i2 = (i + 1) % n
            faces.append((j * n + i, j * n + i2, (j + 1) * n + i2, (j + 1) * n + i))
            if uv_fn: uvs.append(tuple(uv_fn(jj, ii) for jj, ii in ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i))))
            else: uvs.append(((i / n, j / R), ((i + 1) / n, j / R), ((i + 1) / n, (j + 1) / R), (i / n, (j + 1) / R)))
    for (cap, j) in ((cap0, 0), (cap1, R - 1)):
        if not cap: continue
        if closed:
            ctr = sum((verts[j * n + i] for i in range(n)), Vector()) / n
            verts.append(ctr); ci = len(verts) - 1
            for i in range(n):
                faces.append((j * n + i, j * n + (i + 1) % n, ci)); uvs.append(((0, 0), (0.01, 0), (0.005, 0.01)))
        else:
            faces.append(tuple(j * n + i for i in range(n))); uvs.append(tuple((i / n, 0) for i in range(n)))
    return build(verts, faces, uvs, m, name, smooth)

def ellipsoid(r, loc, scale=(1, 1, 1), m=None, n=16, rings=10, name="ell", rot=None):
    """UV sphere with spherical UVs (u around Z, v pole to pole)."""
    verts, faces, uvs = [], [], []
    for j in range(1, rings):
        th = math.pi * j / rings
        for i in range(n):
            ph = 2 * math.pi * i / n
            verts.append(Vector((math.sin(th) * math.cos(ph) * r * scale[0], math.sin(th) * math.sin(ph) * r * scale[1], math.cos(th) * r * scale[2])))
    verts.append(Vector((0, 0, r * scale[2]))); verts.append(Vector((0, 0, -r * scale[2])))
    top, bot = len(verts) - 2, len(verts) - 1
    for j in range(rings - 2):
        for i in range(n):
            i2 = (i + 1) % n
            faces.append((j * n + i, j * n + i2, (j + 1) * n + i2, (j + 1) * n + i))
            uvs.append(((i / n, j / rings), ((i + 1) / n, j / rings), ((i + 1) / n, (j + 1) / rings), (i / n, (j + 1) / rings)))
    for i in range(n):
        i2 = (i + 1) % n
        faces.append((top, i2, i)); uvs.append(((i / n, 0), ((i + 1) / n, 0), (i / n, 0.05)))
        b = (rings - 2) * n
        faces.append((b + i, b + i2, bot)); uvs.append(((i / n, 1), ((i + 1) / n, 1), (i / n, 0.95)))
    if rot is not None:
        R = rot.to_matrix() if hasattr(rot, "to_matrix") else Matrix(rot)
        verts = [R @ v for v in verts]
    verts = [v + Vector(loc) for v in verts]
    return build(verts, faces, uvs, m, name, True)

def leaf_blade(length, width, m, name="blade", segs=8, cols=6, thick=0.004, cup=0.3, droop=0.0, shape=None):
    """Closed thin blade along +Y in local space, width along X, cupped toward +Z."""
    rings = []
    for j in range(segs + 1):
        t = j / segs
        w = width * (shape(t) if shape else math.sin(math.pi * min(1.0, 0.08 + t * 0.92)) ** 0.7)
        w = max(w, 0.0008)
        y = length * t
        zc = -droop * length * t * t
        top, bot = [], []
        for i in range(cols + 1):
            s = -1 + 2 * i / cols
            z = cup * w * s * s
            top.append((s * w, y, zc + z + thick * (1 - s * s)))
            bot.append((s * w, y, zc + z - thick * (1 - s * s)))
        rings.append(top + bot[::-1][1:-1])
    return loft_rings(rings, m, name, True, True, True, True)

def xform(o, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    """Bake a transform into the mesh data."""
    M = Matrix.LocRotScale(Vector(loc), Euler(rot), Vector(scale))
    o.data.transform(M)
    o.data.update()
    return o

def tris_of(objs):
    return sum(len(p.vertices) - 2 for o in objs for p in o.data.polygons)

def part(name, objs, pivot):
    o = join(objs, name) if len(objs) > 1 else objs[0]
    o.name = name
    if len(objs) == 1:
        bpy.context.view_layer.objects.active = o
        for md in list(o.modifiers):
            bpy.ops.object.modifier_apply(modifier=md.name)
    set_origin(o, pivot); o.location = pivot
    return o

def orient(o, origin, ydir, zhint):
    """Map the mesh's local +Y to ydir and local +Z toward zhint, then move local origin to `origin`."""
    Y = Vector(ydir).normalized()
    Z = Vector(zhint); Z = (Z - Y * Z.dot(Y)).normalized()
    X = Y.cross(Z).normalized()
    M = Matrix(((X.x, Y.x, Z.x, origin[0]), (X.y, Y.y, Z.y, origin[1]), (X.z, Y.z, Z.z, origin[2]), (0, 0, 0, 1)))
    o.data.transform(M); o.data.update()
    return o

def frame_at(ctrl, t, up=(0, 0, 1), seg=3):
    """Centre, S, U, T and radii of a sweep's path at parameter t (0..1)."""
    C = [list(r) + [2.0] * (7 - len(r)) for r in ctrl]
    P = _catmull(C, seg)
    f = t * (len(P) - 1); j = min(int(f), len(P) - 2); a = f - j
    row = P[j] * (1 - a) + P[j + 1] * a
    T = Vector(P[j + 1][:3]) - Vector(P[j][:3]); T.normalize()
    S = T.cross(Vector(up)).normalized(); U = S.cross(T).normalized()
    return Vector(row[:3]), S, U, T, row[3:]

# ================================================================ GOAT
def _hoof_pair(x, y, m, fwd=1.0, s=1.0):
    """Cloven hoof: two keratin claws + dew claws, sole on z=0, centred under (x, y)."""
    out = []
    for sx in (-1, 1):
        rings = []
        for (z, rr, yo) in ((0.052 * s, 0.62, 0.0), (0.036 * s, 0.85, 0.006), (0.016 * s, 0.98, 0.012), (0.002, 1.0, 0.015), (0.0, 0.9, 0.014)):
            pts = []
            for i in range(14):
                a = 2 * math.pi * i / 14
                cx, cy = math.cos(a), math.sin(a)
                # D-shape: flat inner face toward the cleft, pointed toe at the front
                px = cx * 0.0125 * s * rr
                if px * sx < 0: px *= 0.35
                py = cy * 0.022 * s * rr * (1.25 if cy > 0 else 0.85) + yo * s
                pts.append((x + sx * 0.0095 * s + px, y + fwd * py, z))
            rings.append(pts)
        out.append(loft_rings(rings, m, "claw"))
    for sx in (-1, 1):
        out.append(ellipsoid(0.007 * s, (x + sx * 0.011 * s, y - fwd * 0.024 * s, 0.075 * s), (1, 1.2, 0.8), m, 8, 6, "dew"))
    return out

def m_goat():
    reset()
    rnd = random.Random(900)
    S = 1024
    coat_rgb, coat_h = fur_tex(S, (0.55, 0.40, 0.25), 901, streak=26, fine=1.5, var=0.1,
                               stripe=((0.10, 0.08, 0.06), 0.045), belly=((0.13, 0.10, 0.08), 0.15))
    nr, nh = fur_tex(S, (0.55, 0.40, 0.25), 911, streak=34, fine=1.6, var=0.1, stripe=((0.10, 0.08, 0.06), 0.05))
    neckm = tex_mat("goat_neck", nr, nh, 0.95, 1.8)
    coat = tex_mat("goat_coat", coat_rgb, coat_h, 0.95, 1.6)
    # legs: tan upper / black below the knee (v runs 0 top .. 1 hoof)
    lr, lh = fur_tex(512, (0.55, 0.40, 0.25), 902, streak=14, fine=1.2)
    u, v = _grid(512)
    w = _smooth01(0.5, 0.6, v + 0.02 * fnoise(512, 4, 4, 9))
    lr = lr * (1 - w[..., None]) + lr * np.array((0.2, 0.17, 0.15)) * w[..., None]
    legm = tex_mat("goat_leg", lr, lh, 0.95, 1.2)
    # head: tan with the black face stripes through the eyes and a dark muzzle
    hr, hh = fur_tex(512, (0.57, 0.42, 0.27), 903, streak=10, fine=1.1)
    d0 = np.minimum(np.abs(((u - 0.04 + 0.5) % 1) - 0.5), np.abs(((u - 0.46 + 0.5) % 1) - 0.5))
    face = (1 - _smooth01(0.05, 0.1, d0)) * _smooth01(0.15, 0.35, v)
    muzzle = _smooth01(0.78, 0.9, v)
    k = np.clip(face + muzzle, 0, 1)
    hr = hr * (1 - k[..., None]) + hr * np.array((0.2, 0.17, 0.15)) * k[..., None]
    headm = tex_mat("goat_head", hr, hh, 0.9, 1.0)
    dr, dh = fur_tex(512, (0.11, 0.09, 0.075), 904, streak=30, fine=1.3, contrast=1.6)
    dark = tex_mat("goat_dark", dr, dh, 0.95, 2.0)
    # horn: annular growth ridges + longitudinal fibres
    hn = fnoise(512, 1.5, 40, 905)
    ridge = np.sin(v * 2 * math.pi * 14 + 0.6 * fnoise(512, 30, 30, 906)) * 0.5 + 0.5
    hval = 0.85 + 0.08 * hn - 0.22 * ridge ** 3
    horn_rgb = np.stack([hval * 0.42, hval * 0.37, hval * 0.30], -1)
    horn = tex_mat("goat_horn", horn_rgb, hn * 0.4 - ridge * 1.5, 0.55, 1.5)
    hoof = plain("goat_hoof", (0.07, 0.06, 0.055), 0.45)
    eye = plain("goat_eye", (0.78, 0.55, 0.12), 0.08, var=0.1)
    pupil = plain("goat_pupil", (0.01, 0.01, 0.01), 0.05)
    nose = plain("goat_nose", (0.09, 0.08, 0.075), 0.45)

    # ---- body: barrel + neck + tail (one rigid part)
    prof = [(-0.575, 0.96, 0.84, 0.035), (-0.545, 1.005, 0.73, 0.11), (-0.47, 1.03, 0.665, 0.175), (-0.33, 1.02, 0.64, 0.205),
            (-0.15, 1.0, 0.6, 0.235), (0.03, 1.01, 0.6, 0.235), (0.18, 1.045, 0.635, 0.2), (0.3, 1.055, 0.655, 0.165),
            (0.4, 1.02, 0.705, 0.115), (0.455, 0.96, 0.79, 0.04)]
    ctrl = []
    for (y, top, bot, wd) in prof:
        zc = bot + 0.55 * (top - bot)
        ctrl.append((0, y, zc, wd * 1.045, top - zc, zc - bot, 2.3))   # deep rumen: keeps the width near the base footprint
    def hips(t, j, pts):
        out = []
        for (x, z) in pts:
            # hip bones / shoulder blades just below the topline, slight sag of the rumen on the left
            if z > 0:
                bump = 0.012 * math.exp(-((t - 0.17) / 0.06) ** 2) + 0.008 * math.exp(-((t - 0.72) / 0.07) ** 2)
                z += bump * (abs(x) / 0.2)
            out.append((x, z))
        return out
    parts = [sweep(ctrl, 24, coat, "barrel", seg=4, vscale=2.0, ring_fn=hips)]
    neck = [(0, 0.24, 0.86, 0.14, 0.16, 0.175), (0, 0.38, 0.955, 0.1, 0.12, 0.142), (0, 0.48, 1.05, 0.07, 0.09, 0.098),
            (0, 0.56, 1.13, 0.058, 0.07, 0.075), (0, 0.6, 1.18, 0.05, 0.05, 0.055)]
    parts.append(sweep(neck, 18, neckm, "neck", seg=4, vscale=2.0))
    tail = [(0, -0.54, 0.97, 0.025, 0.014, 0.014), (0, -0.57, 1.02, 0.034, 0.012, 0.012), (0, -0.585, 1.07, 0.03, 0.01, 0.01),
            (0, -0.585, 1.1, 0.012, 0.006, 0.006)]
    parts.append(sweep(tail, 10, dark, "tail", seg=3, up=(0, -1, 0), vscale=6.0))
    part("body", parts, (0, 0, 0))

    # ---- head (pivot at the poll / top of neck, same as base)
    hc = [(0, 0.6, 1.21, 0.045, 0.04, 0.05), (0, 0.625, 1.19, 0.064, 0.058, 0.08), (0, 0.67, 1.155, 0.07, 0.06, 0.076),
          (0, 0.715, 1.118, 0.058, 0.05, 0.068), (0, 0.76, 1.08, 0.048, 0.045, 0.06), (0, 0.8, 1.047, 0.045, 0.043, 0.056),
          (0, 0.826, 1.025, 0.04, 0.036, 0.048), (0, 0.838, 1.015, 0.026, 0.022, 0.03)]
    hs = sweep(hc, 20, headm, "skull", seg=4, vscale=1.0 / 0.32)
    parts = [hs]
    # eyes with horizontal goat pupils
    for sx in (-1, 1):
        c, Sv, Uv, Tv, r = frame_at(hc, 0.36)
        side = Sv * sx
        ep = c + side * (r[0] * 0.86) + Uv * (r[1] * 0.3)
        parts.append(ellipsoid(0.0175, ep, (1, 1, 1), eye, 12, 8, "eye"))
        pu = ellipsoid(0.01, (0, 0, 0), (1.0, 0.3, 0.12), pupil, 10, 6, "pupil")
        orient(pu, ep + side * 0.0155, Tv, side)
        parts.append(pu)
        # brow ridge
        br = ellipsoid(0.018, (0, 0, 0), (1.2, 0.35, 0.35), headm, 10, 6, "brow")
        orient(br, ep - side * 0.002 + Uv * 0.013 - Tv * 0.002, Tv, Uv)
        parts.append(br)
    # nose pad + nostrils + mouth slit
    c, Sv, Uv, Tv, r = frame_at(hc, 0.96)
    np_ = ellipsoid(0.03, (0, 0, 0), (1.0, 0.62, 0.42), nose, 12, 8, "nosepad")
    orient(np_, c + Tv * 0.002 + Uv * 0.004, Uv, Tv)
    parts.append(np_)
    for sx in (-1, 1):
        nn = ellipsoid(0.008, (0, 0, 0), (0.45, 1.2, 0.35), pupil, 8, 6, "nostril")
        orient(nn, c + Tv * 0.0135 + Sv * sx * 0.012 + Uv * 0.007, Uv - Sv * sx * 0.5, Tv)
        parts.append(nn)
    mo = sweep([(sx * 0.028, 0, 0, 0.002, 0.002, 0.002) for sx in (-1, -0.5, 0, 0.5, 1)], 6, pupil, "mouth", seg=2, up=(0, 1, 0))
    c2, S2, U2, T2, r2 = frame_at(hc, 0.9)
    for vtx in mo.data.vertices:
        x = vtx.co.x
        vtx.co = c2 + S2 * x + U2 * (-r2[2] * 0.55 + 0.012 * x * x / 0.0008) + T2 * (0.012 - 0.35 * abs(x))
    parts.append(mo)
    # horns: keeled, ridged scimitars sweeping back
    for sx in (-1, 1):
        c, Sv, Uv, Tv, r = frame_at(hc, 0.25)
        b = c + Uv * (r[1] * 0.75) + Sv * sx * 0.03
        pts = [b - Uv * 0.02, b, b + Vector((sx * 0.015, -0.025, 0.075)), b + Vector((sx * 0.038, -0.08, 0.145)),
               b + Vector((sx * 0.07, -0.165, 0.18)), b + Vector((sx * 0.1, -0.24, 0.155)), b + Vector((sx * 0.118, -0.28, 0.1))]
        rr = [1.0, 1.0, 0.92, 0.75, 0.55, 0.33, 0.08]
        ctrl = [(p.x, p.y, p.z, 0.027 * k, 0.018 * k, 0.018 * k) for p, k in zip(pts, rr)]
        def ridges(t, j, pts2):
            f = 1 + 0.06 * max(0.0, math.sin(t * 2 * math.pi * 11)) * (1 - t)
            return [(x * f + (0.006 * (1 - t) if x > 0 else 0), z * f) for (x, z) in pts2]
        parts.append(sweep(ctrl, 12, horn, "horn", seg=5, up=(sx, 0, 0), vscale=1 / 0.38, ring_fn=ridges))
    # ears: long, held sideways and slightly drooping, cupped forward
    for sx in (-1, 1):
        c, Sv, Uv, Tv, r = frame_at(hc, 0.14)
        e = leaf_blade(0.14, 0.033, headm, "ear", 8, 5, 0.0045, 0.45, 0.25,
                       shape=lambda t: math.sin(math.pi * min(1.0, 0.25 + t * 0.75)) ** 0.8 * (1 - 0.3 * t))
        orient(e, c + Sv * sx * r[0] * 0.8 + Uv * r[1] * 0.5, Sv * sx * 1.0 - Uv * 0.35 - Tv * 0.25, Tv + Uv * 0.3)
        parts.append(e)
    # beard: a few twisted locks hanging from the chin
    c, Sv, Uv, Tv, r = frame_at(hc, 0.68)
    chin = c - Uv * (r[2] * 0.85)
    for k, (dx, ln) in enumerate(((0.0, 0.14), (-0.012, 0.11), (0.012, 0.115), (0.0, 0.09))):
        p0 = chin + Vector((dx, -0.012 + 0.006 * k, 0.012))
        pts = [p0, p0 + Vector((dx * 0.3, 0.004, -ln * 0.35)), p0 + Vector((dx * 0.6, 0.0, -ln * 0.7)), p0 + Vector((dx * 0.4, -0.01, -ln))]
        ctrl = [(p.x, p.y, p.z, w0, w0 * 0.8, w0 * 0.8) for p, w0 in zip(pts, (0.017, 0.013, 0.008, 0.002))]
        parts.append(sweep(ctrl, 8, dark, "beard", seg=3, up=(0, 1, 0), vscale=5.0))
    part("head", parts, (0, 0.5, 1.0))

    # ---- legs: forearm/gaskin muscle, knobbly knees & hocks, thin cannons, cloven hooves
    for nm, x, y in (("leg_fl", 0.15, 0.32), ("leg_fr", -0.15, 0.32), ("leg_bl", 0.15, -0.35), ("leg_br", -0.15, -0.35)):
        front = y > 0
        if front:
            ctrl = [(x * 0.45, y - 0.01, 0.86, 0.03, 0.04, 0.04), (x * 0.72, y, 0.75, 0.058, 0.08, 0.08), (x * 0.9, y + 0.005, 0.62, 0.047, 0.06, 0.06), (x, y, 0.5, 0.037, 0.045, 0.045),
                    (x, y + 0.002, 0.41, 0.03, 0.034, 0.034), (x, y + 0.006, 0.325, 0.03, 0.033, 0.033), (x, y + 0.002, 0.26, 0.019, 0.022, 0.022),
                    (x, y, 0.15, 0.018, 0.021, 0.021), (x, y + 0.003, 0.1, 0.022, 0.026, 0.026), (x, y + 0.018, 0.06, 0.018, 0.022, 0.022),
                    (x, y + 0.025, 0.048, 0.017, 0.022, 0.022)]
            hy = y + 0.035
        else:
            ctrl = [(x * 0.45, y + 0.03, 0.9, 0.04, 0.05, 0.05), (x * 0.78, y + 0.02, 0.78, 0.09, 0.12, 0.12), (x * 0.95, y + 0.01, 0.66, 0.072, 0.1, 0.1), (x, y - 0.03, 0.53, 0.045, 0.065, 0.065),
                    (x, y - 0.075, 0.42, 0.026, 0.036, 0.036), (x, y - 0.1, 0.375, 0.024, 0.034, 0.034), (x, y - 0.075, 0.31, 0.018, 0.022, 0.022),
                    (x, y - 0.045, 0.15, 0.018, 0.021, 0.021), (x, y - 0.043, 0.1, 0.022, 0.026, 0.026), (x, y - 0.028, 0.06, 0.018, 0.022, 0.022),
                    (x, y - 0.02, 0.048, 0.017, 0.022, 0.022)]
            hy = y - 0.01
        lg = sweep(ctrl, 14, legm, nm + "_s", seg=4, up=(0, 1, 0), vscale=0.999, vnorm=True)
        parts = [lg] + _hoof_pair(x, hy, hoof)
        part(nm, parts, (x, y, 0.62))
    export("goat")


# ================================================================ BOAR
def bristle_tex(S, base, seed, tip=(0.62, 0.58, 0.5), grizzle=0.35, streak=34, dark=0.35, stripe=None, belly=None):
    rgb, h = fur_tex(S, base, seed, streak=streak, fine=1.7, var=0.12, dark=dark, contrast=1.5, stripe=stripe, belly=belly)
    sp = fnoise(S, 1.1, streak * 0.45, seed + 11)
    w = np.clip((sp - 1.1) * 1.2, 0, 1) * grizzle
    rgb = rgb * (1 - w[..., None]) + np.array(tip, np.float32) * w[..., None]
    return rgb, h + 0.6 * sp

def m_boar():
    reset()
    rnd = random.Random(501)
    S = 1024
    br, bh = bristle_tex(S, (0.24, 0.18, 0.13), 510, stripe=((0.08, 0.06, 0.05), 0.06), belly=((0.17, 0.13, 0.1), 0.18))
    coat = tex_mat("boar_coat", br, bh, 0.95, 2.2)
    # head coat continues the body coat (same base, dorsal stripe and belly) so the neck join does not show
    hr, hh = bristle_tex(1024, (0.24, 0.18, 0.13), 511, tip=(0.64, 0.6, 0.52), grizzle=0.42, streak=22,
                         stripe=((0.08, 0.06, 0.05), 0.05), belly=((0.17, 0.13, 0.1), 0.18))
    u, v = _grid(1024)
    k = _smooth01(0.55, 0.85, v)          # darker toward the snout
    hr = hr * (1 - 0.55 * k[..., None])
    headm = tex_mat("boar_head", hr, hh, 0.92, 1.8)
    lr, lh = bristle_tex(512, (0.14, 0.11, 0.09), 512, grizzle=0.15, streak=20)
    legm = tex_mat("boar_leg", lr, lh, 0.92, 1.8)
    mr, mh = fur_tex(512, (0.06, 0.05, 0.045), 513, streak=40, fine=1.5, contrast=2.0)
    mane = tex_mat("boar_mane", mr, mh, 0.95, 2.5)
    hoof = plain("boar_hoof", (0.06, 0.055, 0.05), 0.4)
    disc = plain("boar_snout", (0.24, 0.17, 0.16), 0.45, var=0.12)
    dark = plain("boar_nostril", (0.03, 0.02, 0.02), 0.4)
    tusk = plain("boar_tusk", (0.9, 0.86, 0.74), 0.35, var=0.08)
    eye = plain("boar_eye", (0.04, 0.025, 0.02), 0.05)

    # ---- body: heavy shoulders + high withers, narrow sloping rump
    prof = [(-0.69, 0.95, 0.85, 0.02), (-0.672, 0.985, 0.74, 0.1), (-0.62, 1.015, 0.645, 0.175), (-0.52, 1.035, 0.59, 0.215),
            (-0.37, 1.065, 0.555, 0.225), (-0.2, 1.11, 0.505, 0.24), (0.0, 1.17, 0.465, 0.265), (0.18, 1.24, 0.45, 0.295),
            (0.34, 1.285, 0.46, 0.312), (0.48, 1.256, 0.49, 0.3), (0.552, 1.191, 0.555, 0.262)]   # open front: the head continues this exact section
    ctrl = []
    for (y, top, bot, wd) in prof:
        zc = bot + 0.5 * (top - bot)
        ctrl.append((0, y, zc, wd, top - zc, zc - bot, 2.2))
    def crest(t, j, pts):
        y = -0.69 + t * 1.242
        hgt = 0.05 * _smooth01(-0.45, 0.0, y) * (1 - _smooth01(0.45, 0.62, y))
        # scapula bulge behind the neck, ham bulge in front of the tail, tucked flank before the hind legs
        sc = 0.03 * math.exp(-((y - 0.34) / 0.12) ** 2)
        hm = 0.025 * math.exp(-((y + 0.45) / 0.1) ** 2)
        tk = 0.035 * math.exp(-((y + 0.22) / 0.14) ** 2)
        out = []
        for (x, z) in pts:
            if z > 0: z += hgt * math.exp(-(x / 0.07) ** 2)
            side = abs(x) / 0.3
            x *= 1 + (sc + hm) * side * (1.0 if z > -0.1 else 0.4) / 0.3
            if z < 0: z *= 1 - tk / 0.3
            out.append((x, z))
        return out
    parts = [sweep(ctrl, 26, coat, "barrel", seg=4, vscale=1.6, ring_fn=crest, cap1=False)]   # open: the head closes it
    # mane: dense backward-slanting bristle tufts along the spine, longest over the shoulders
    for k in range(37):
        y = -0.4 + k * 0.0255 + rnd.uniform(-0.006, 0.006)
        tt = (y + 0.69) / 1.242
        c, Sv, Uv, Tv, r = frame_at(ctrl, tt)
        hgt = 0.05 * _smooth01(-0.45, 0.0, y) * (1 - _smooth01(0.45, 0.62, y))
        ln = 0.06 + 0.1 * _smooth01(-0.4, 0.15, y) * (1 - 0.5 * _smooth01(0.35, 0.6, y))
        for sx in (-1, 0, 1):
            b = leaf_blade(ln * rnd.uniform(0.75, 1.1), 0.03, mane, "bristle", 3, 2, 0.003, 0.25, 0.25,
                           shape=lambda t: (1 - t) ** 0.7 * 1.0 + 0.04)
            base = c + Uv * (r[1] + hgt * 0.75) + Sv * sx * 0.02
            orient(b, base - Uv * 0.02, Uv * 0.75 - Tv * 1.0 + Sv * sx * 0.35, Uv + Sv * sx * 0.2)
            parts.append(b)
    # tail: thin, hanging, with a flat bristle tuft
    tail = [(0, -0.66, 0.97, 0.02, 0.02, 0.02), (0, -0.705, 0.95, 0.017, 0.017, 0.017), (0, -0.735, 0.87, 0.013, 0.013, 0.013),
            (0, -0.745, 0.79, 0.011, 0.011, 0.011)]
    parts.append(sweep(tail, 8, legm, "tail", seg=3, up=(0, 1, 0), vscale=4.0))
    tf = leaf_blade(0.09, 0.018, mane, "tuft", 5, 2, 0.004, 0.2, 0.0, shape=lambda t: 0.5 + 0.5 * math.sin(math.pi * t))
    orient(tf, (0, -0.745, 0.81), (0, -0.05, -1), (0, -1, 0))
    parts.append(tf)
    part("body", parts, (0, 0, 0))

    # ---- head: massive jowls, long wedge to a flat snout disc
    hc = [(0, 0.552, 0.873, 0.2638, 0.3198, 0.3198, 2.2), (0, 0.635, 0.873, 0.218, 0.242, 0.252, 2.1), (0, 0.72, 0.865, 0.165, 0.152, 0.218),
          (0, 0.84, 0.81, 0.126, 0.116, 0.158), (0, 0.96, 0.758, 0.094, 0.089, 0.108), (0, 1.07, 0.714, 0.074, 0.07, 0.078),
          (0, 1.15, 0.688, 0.068, 0.064, 0.067), (0, 1.172, 0.683, 0.062, 0.058, 0.06)]
    def jowl(t, j, pts):
        out = []
        for (x, z) in pts:
            if z < 0:   # flatter jaw underside, jowls bulge outward behind the eyes
                x *= 1 + 0.1 * math.exp(-((t - 0.3) / 0.12) ** 2) * min(1, -z / 0.1)
            if z > 0:   # dorsal crest of the body continues over the poll and fades out
                yy = 0.552 + t * 0.62
                z += 0.05 * (1 - _smooth01(0.45, 0.62, yy)) * math.exp(-(x / 0.07) ** 2)
            out.append((x, z))
        return out
    hs = sweep(hc, 26, headm, "skull", seg=4, vscale=0.999, vnorm=True, ring_fn=jowl, cap0=False)
    parts = [hs]
    c, Sv, Uv, Tv, r = frame_at(hc, 1.0)
    dk = sweep([(0, -0.006, 0, 0.072, 0.064, 0.062), (0, 0.004, 0, 0.074, 0.066, 0.064), (0, 0.012, 0, 0.066, 0.058, 0.056),
                (0, 0.014, 0, 0.03, 0.03, 0.03)], 20, disc, "disc", seg=2)
    for vt in dk.data.vertices:
        p = vt.co.copy(); vt.co = c + Sv * p.x + Tv * p.y + Uv * p.z
    parts.append(dk)
    for sx in (-1, 1):
        nn = ellipsoid(0.014, (0, 0, 0), (0.75, 0.5, 1.0), dark, 10, 6, "nostril")
        orient(nn, c + Tv * 0.019 + Sv * sx * 0.024 - Uv * 0.004, Tv, Uv)
        parts.append(nn)
        # small deep-set eyes high on the head
        c2, S2, U2, T2, r2 = frame_at(hc, 0.43)
        ep = c2 + S2 * sx * r2[0] * 0.78 + U2 * r2[1] * 0.55
        parts.append(ellipsoid(0.017, ep, (1, 1, 1), eye, 10, 8, "eye"))
        lid = ellipsoid(0.024, (0, 0, 0), (1.1, 0.5, 0.45), headm, 10, 6, "lid")
        orient(lid, ep + U2 * 0.012 - S2 * sx * 0.004, T2, U2)
        parts.append(lid)
        # ears: upright, pointed, hairy, cupped forward-out
        c3, S3, U3, T3, r3 = frame_at(hc, 0.3)
        e = leaf_blade(0.155, 0.068, headm, "ear", 7, 5, 0.008, 0.7, -0.12, shape=lambda t: (1 - t) ** 0.8 * min(1.0, 0.6 + t * 2.5) + 0.03)
        orient(e, c3 + U3 * r3[1] * 0.72 + S3 * sx * r3[0] * 0.55, U3 * 1.0 + S3 * sx * 0.6 - T3 * 0.35, T3 + S3 * sx * 0.3 + U3 * 0.15)
        parts.append(e)
        # mouth: dark gape line running back from the snout under the tusk
        mpts = []
        for tt in (0.97, 0.9, 0.8, 0.7, 0.62):
            c5, S5, U5, T5, r5 = frame_at(hc, tt)
            mpts.append(c5 + S5 * sx * r5[0] * 0.86 - U5 * r5[2] * 0.52)
        parts.append(sweep([(q.x, q.y, q.z, w0, w0, w0) for q, w0 in zip(mpts, (0.004, 0.0045, 0.0045, 0.004, 0.002))], 6, dark, "lip", seg=3, up=(0, 0, 1)))
        # tusks: lower canines curving up and back out of the lip
        c4, S4, U4, T4, r4 = frame_at(hc, 0.83)
        b = c4 + S4 * sx * (r4[0] * 0.92) - U4 * (r4[2] * 0.3)
        pts = [b - S4 * sx * 0.012, b + S4 * sx * 0.014 + U4 * 0.022, b + S4 * sx * 0.034 + U4 * 0.06 - T4 * 0.018,
               b + S4 * sx * 0.04 + U4 * 0.09 - T4 * 0.06]
        ctrl2 = [(p.x, p.y, p.z, w0, w0 * 0.8, w0 * 0.8) for p, w0 in zip(pts, (0.015, 0.014, 0.01, 0.002))]
        parts.append(sweep(ctrl2, 8, tusk, "tusk", seg=4, up=(0, 1, 0)))
    part("head", parts, (0, 0.6, 0.85))

    # ---- legs
    for nm, x, y in (("leg_fl", 0.19, 0.38), ("leg_fr", -0.19, 0.38), ("leg_bl", 0.18, -0.42), ("leg_br", -0.18, -0.42)):
        px = x
        x = math.copysign(0.165, x)
        if y > 0:
            ctrl = [(x * 0.4, y - 0.02, 0.92, 0.07, 0.08, 0.08), (x * 0.8, y, 0.72, 0.11, 0.14, 0.14), (x * 0.96, y + 0.01, 0.52, 0.08, 0.095, 0.095),
                    (x, y + 0.005, 0.38, 0.056, 0.064, 0.064), (x, y + 0.01, 0.28, 0.05, 0.058, 0.058), (x, y + 0.005, 0.2, 0.038, 0.044, 0.044),
                    (x, y + 0.005, 0.13, 0.039, 0.046, 0.046), (x, y + 0.02, 0.085, 0.033, 0.041, 0.041), (x, y + 0.03, 0.075, 0.03, 0.038, 0.038)]
            hy = y + 0.045
        else:
            ctrl = [(x * 0.4, y + 0.04, 0.95, 0.08, 0.1, 0.1), (x * 0.8, y + 0.02, 0.76, 0.14, 0.18, 0.18), (x * 0.96, y - 0.01, 0.56, 0.085, 0.115, 0.115),
                    (x, y - 0.05, 0.4, 0.052, 0.066, 0.066), (x, y - 0.075, 0.31, 0.046, 0.058, 0.058), (x, y - 0.06, 0.22, 0.038, 0.044, 0.044),
                    (x, y - 0.05, 0.13, 0.039, 0.046, 0.046), (x, y - 0.035, 0.085, 0.033, 0.041, 0.041), (x, y - 0.025, 0.075, 0.03, 0.038, 0.038)]
            hy = y - 0.01
        lg = sweep(ctrl, 12, legm, nm + "_s", seg=4, up=(0, 1, 0), vscale=2.0)
        part(nm, [lg] + _hoof_pair(x, hy, hoof, 1.0, 1.7), (px, y, 0.6))
    export("boar")


# ================================================================ SNAKE
def scale_tex(S, cols, rows, base, seed, saddles=True, belly_c=(0.64, 0.58, 0.42), head=False):
    """Snake skin: overlapping diamond scales (cols around, rows per tile), dorsal saddles,
    lateral blotches, cream ventral scutes around u = 0.75. Shading is baked into albedo
    because the in-game slither shader only uses the colour texture."""
    u, v = _grid(S)
    q = v * rows
    row = np.floor(q)
    p = u * cols + 0.5 * (row % 2)
    fu = p - np.floor(p) - 0.5
    fv = q - row - 0.5
    d = np.abs(fu) * 1.05 + np.abs(fv + 0.1) * 0.95
    dome = np.clip(1 - d * 1.9, 0, 1)
    keel = np.exp(-(fu / 0.06) ** 2) * np.clip(0.5 - fv, 0, 1) * 0.3
    groove = _smooth01(0.42, 0.52, d)
    big = fnoise(S, 40, 40, seed)
    du = ((u - 0.25 + 0.5) % 1) - 0.5           # distance from the dorsal midline
    dv = ((u - 0.75 + 0.5) % 1) - 0.5           # distance from the ventral midline
    col = np.empty((S, S, 3), np.float32); col[:] = base
    col *= (1 + 0.1 * big)[..., None]
    if saddles:
        # two saddles per tile: dark rounded bands across the back with a lighter core, wobbly edges
        sv = (v * 2.0) % 1.0
        wob = 0.05 * fnoise(S, 18, 18, seed + 1)
        sad = (1 - _smooth01(0.15, 0.19, np.abs(sv - 0.5) + wob + 0.6 * np.clip(np.abs(du) - 0.1, 0, 1))) * (1 - _smooth01(0.2, 0.25, np.abs(du) + wob))
        core = (1 - _smooth01(0.05, 0.09, np.abs(sv - 0.5) + wob * 0.6 + 0.4 * np.abs(du)))
        col = col * (1 - sad[..., None]) + np.array((0.16, 0.1, 0.06)) * sad[..., None]
        col = col * (1 - core[..., None] * 0.8) + np.array((0.5, 0.36, 0.2)) * core[..., None] * 0.8
        # lateral diamonds between the saddles
        lv = ((v * 2.0) + 0.5) % 1.0
        for cu in (0.02, 0.48):
            dd = np.abs(lv - 0.5) * 1.3 + np.abs(((u - cu + 0.5) % 1) - 0.5) * 1.6 + wob
            lat = 1 - _smooth01(0.07, 0.1, dd)
            col = col * (1 - lat[..., None] * 0.85) + np.array((0.2, 0.13, 0.08)) * lat[..., None] * 0.85
    # belly: cream ventral scutes (one wide plate per row)
    bw = 1 - _smooth01(0.11, 0.15, np.abs(dv))
    spk = np.clip(fnoise(S, 3, 3, seed + 3) - 1.6, 0, 1)
    bcol = np.array(belly_c, np.float32) * (1 - 0.5 * spk)[..., None]
    col = col * (1 - bw[..., None]) + bcol * bw[..., None]
    plate = _smooth01(0.38, 0.5, np.abs(q - np.floor(q) - 0.5))
    shade = (0.84 + 0.16 * dome + keel * 0.6) * (1 - 0.22 * groove)
    shade = shade * (1 - bw) + (1 - 0.3 * plate) * bw
    if head:   # dark mouth line low on both sides + stripe behind the eye
        for cu in (0.985, 0.515):
            ml = 1 - _smooth01(0.006, 0.012, np.abs(((u - cu + 0.5) % 1) - 0.5))
            shade *= 1 - 0.6 * ml
    rgb = col * shade[..., None]
    height = dome * (1 - bw) + (1 - plate) * bw
    return rgb, height

def m_snake():
    reset()
    S = 1024
    rgb, h = scale_tex(S, 36, 64, (0.5, 0.43, 0.27), 920)
    skin = tex_mat("snake_skin", rgb, h, 0.42, 1.2)
    rgb2, h2 = scale_tex(1024, 36, 64, (0.44, 0.37, 0.22), 921, saddles=False, head=True)
    headm = tex_mat("snake_head", rgb2, h2, 0.4, 1.0)
    eye = plain("snake_eye", (0.62, 0.42, 0.08), 0.05, var=0.15)
    pupil = plain("snake_pupil", (0.01, 0.01, 0.01), 0.05)
    tongue = plain("snake_tongue", (0.45, 0.06, 0.08), 0.35)
    # body path: resting in loose S-loops, front third raised in an alert S, head level and forward (+Y)
    path = [(-0.17, -0.205), (-0.06, -0.225), (0.07, -0.225), (0.19, -0.2), (0.275, -0.14), (0.29, -0.06),
            (0.23, 0.0), (0.11, 0.02), (-0.02, 0.0), (-0.15, -0.01), (-0.24, 0.04), (-0.25, 0.12),
            (-0.17, 0.175), (-0.05, 0.18), (0.05, 0.15), (0.11, 0.155)]
    N = len(path)
    def rad(t):   # body radius along length: thin tail tip, thickest mid-body, slimmer neck
        return 0.004 + 0.032 * math.sin(min(1.0, t / 0.55) * math.pi / 2) ** 0.8 * (1 - 0.42 * _smooth01(0.6, 0.95, t))
    ctrl = []
    for i, (x, y) in enumerate(path):
        t = i / (N - 1) * 0.8
        r = rad(t)
        ctrl.append((x, y, r * 0.78 + 0.004, r * 1.12, r * 0.95, r * 0.78, 2.3))
    # raised neck + head (the last 20 % of the length)
    neck = [(0.15, 0.18, 0.07, 0.85), (0.14, 0.195, 0.16, 0.88), (0.11, 0.205, 0.245, 0.91), (0.085, 0.225, 0.292, 0.935)]
    for (x, y, z, t) in neck:
        r = rad(t)
        ctrl.append((x, y, z, r * 1.08, r * 0.95, r * 0.85, 2.2))
    # head: broad behind the jaw hinge, flat-topped, tapering to a rounded snout
    head = [(0.075, 0.247, 0.308, 0.023, 0.018, 0.017, 2.4), (0.07, 0.268, 0.315, 0.032, 0.02, 0.018, 2.7),
            (0.068, 0.293, 0.318, 0.028, 0.018, 0.014, 2.7), (0.067, 0.315, 0.317, 0.02, 0.014, 0.011, 2.5),
            (0.067, 0.329, 0.315, 0.011, 0.01, 0.007, 2.2), (0.067, 0.334, 0.314, 0.005, 0.005, 0.003, 2.0)]
    ctrl += head
    Nn = len(ctrl)
    th = (Nn - 5.6) / (Nn - 1)
    parts = [sweep(ctrl, 16, [skin, headm], "body", seg=6, vscale=0.5, girth_v=True, mat_fn=lambda t: 1 if t > th else 0)]
    hc = ctrl[-6:-1]
    for sx in (-1, 1):
        c, Sv, Uv, Tv, r = frame_at(hc, 0.32, seg=2)
        ep = c + Sv * sx * (r[0] * 0.86) + Uv * (r[1] * 0.35)
        parts.append(ellipsoid(0.0058, ep, (1, 1, 1), eye, 10, 8, "eye"))
        pu = ellipsoid(0.004, (0, 0, 0), (0.25, 0.2, 1.0), pupil, 8, 6, "pupil")
        orient(pu, ep + Sv * sx * 0.0048, Tv, Uv)
        parts.append(pu)
        br = ellipsoid(0.007, (0, 0, 0), (1.3, 0.55, 0.4), headm, 10, 6, "brow")
        orient(br, ep + Uv * 0.0045 - Sv * sx * 0.001, Tv, Uv)
        parts.append(br)
    # forked tongue flicking out of the snout
    c, Sv, Uv, Tv, r = frame_at(hc, 0.97, seg=2)
    b = c - Uv * 0.004
    stem = [b - Tv * 0.01, b + Tv * 0.02 - Uv * 0.004]
    for sx in (-1, 1):
        pts = stem + [b + Tv * 0.033 - Uv * 0.009 + Sv * sx * 0.006, b + Tv * 0.042 - Uv * 0.012 + Sv * sx * 0.011]
        ctrl2 = [(p.x, p.y, p.z, w0, w0, w0) for p, w0 in zip(pts, (0.0018, 0.0016, 0.0012, 0.0004))]
        parts.append(sweep(ctrl2, 6, tongue, "tongue", seg=3))
    everything_joined("snake")
    export("snake")


# ================================================================ CRAB
def shell_tex(S, base, edge, seed, speck=(0.95, 0.85, 0.6), grooves=False, gv=(0.06, 0.28)):
    """Chitin: mottled base, darker toward the top centre, fine pits; optional carapace grooves."""
    u, v = _grid(S)
    n1 = fnoise(S, 30, 30, seed); n2 = fnoise(S, 5, 5, seed + 1); pits = fnoise(S, 1.2, 1.2, seed + 2)
    du = np.abs(((u - 0.25 + 0.5) % 1) - 0.5)                 # 0 at the top centre
    k = _smooth01(0.05, 0.3, du)
    col = np.array(base, np.float32) * (1 - k[..., None]) + np.array(edge, np.float32) * k[..., None]
    col = col * (1 + 0.12 * n1 + 0.06 * n2)[..., None]
    sp = np.clip(pits - 2.0, 0, 1)
    col = col * (1 - sp[..., None]) + np.array(speck, np.float32) * sp[..., None]
    h = 0.3 * n2 - 0.4 * np.clip(pits, -3, 0) * 0.3
    if grooves:   # H-shaped gastric/cardiac grooves on the back
        g0, g1 = gv; gm = (g0 + g1) / 2; gl = g1 - g0
        g = np.exp(-((du - 0.06) / 0.008) ** 2) * _smooth01(g0, g0 + gl * 0.25, v) * (1 - _smooth01(g1 - gl * 0.25, g1, v))
        g += np.exp(-((v - gm) / 0.008) ** 2) * (1 - _smooth01(0.05, 0.07, du))
        g += 0.6 * np.exp(-((du - 0.13) / 0.01) ** 2) * _smooth01(g0, gm, v) * (1 - _smooth01(gm, g1, v))
        col = col * (1 - 0.35 * np.clip(g, 0, 1))[..., None]
        h = h - 1.5 * g
    return col, h

def m_crab():
    reset()
    rgb, h = shell_tex(1024, (0.36, 0.11, 0.07), (0.8, 0.32, 0.13), 940, grooves=True, gv=(0.07, 0.3))
    shell = tex_mat("crab_shell", rgb, h, 0.45, 1.2)
    lrgb, lh = shell_tex(512, (0.85, 0.36, 0.14), (0.72, 0.26, 0.1), 941)
    legm = tex_mat("crab_leg", lrgb, lh, 0.5, 1.0)
    crgb, ch = shell_tex(512, (0.82, 0.3, 0.12), (0.9, 0.42, 0.18), 942)
    claw = tex_mat("crab_claw", crgb, ch, 0.4, 1.0)
    u, v = _grid(512)
    tip = _smooth01(0.35, 0.75, v)
    trgb = crgb * (1 - tip[..., None]) + np.array((0.93, 0.86, 0.72)) * tip[..., None]
    clawtip = tex_mat("crab_clawtip", trgb, ch, 0.35, 1.0)
    under = plain("crab_under", (0.58, 0.26, 0.14), 0.6)
    # plastron: segmented sternites + the folded abdomen flap (apron) down the middle; u = 0.75 is the belly midline
    ur, uv_ = _grid(512)
    dmid = np.abs(((ur - 0.75 + 0.5) % 1) - 0.5)
    un1 = fnoise(512, 20, 20, 943); un2 = fnoise(512, 2, 2, 944)
    ucol = np.empty((512, 512, 3), np.float32); ucol[:] = (0.9, 0.6, 0.38)
    ucol *= (1 + 0.08 * un1 + 0.04 * un2)[..., None]
    ucol = ucol * (1 - _smooth01(0.1, 0.24, dmid))[..., None] + np.array((0.7, 0.28, 0.14), np.float32) * _smooth01(0.1, 0.24, dmid)[..., None]
    apw = 0.055 * np.clip(1 - uv_ / 0.78, 0, 1) ** 0.6 + 0.012
    gro = np.zeros((512, 512), np.float32)
    for vk in (0.2, 0.33, 0.45, 0.57, 0.69):   # sternite sutures slanting out toward each leg base, not crossing the apron
        gro += np.exp(-((uv_ - vk - 0.5 * (dmid - 0.05)) / 0.007) ** 2) * _smooth01(apw + 0.008, apw + 0.02, dmid) * (1 - _smooth01(0.15, 0.19, dmid))
    apr = 1 - _smooth01(apw - 0.006, apw, dmid)
    apr *= _smooth01(0.0, 0.04, uv_) * (1 - _smooth01(0.74, 0.78, uv_))
    gro += np.exp(-((dmid - apw) / 0.005) ** 2) * (uv_ < 0.78)
    for vk in (0.3, 0.45, 0.58, 0.68):
        gro += 0.7 * np.exp(-((uv_ - vk) / 0.006) ** 2) * apr
    ucol = ucol * (1 - 0.1 * apr)[..., None]
    ucol = ucol * (1 - 0.45 * np.clip(gro, 0, 1))[..., None]
    plastron = tex_mat("crab_plastron", ucol, un2 * 0.3 - 2.0 * gro + 0.6 * apr, 0.55, 1.2)
    eye = plain("crab_eye", (0.02, 0.02, 0.025), 0.05)
    parts = []
    # carapace: broad, flat, squarish front, rounded flanks, slightly domed back
    cz = 0.085
    cp = [(-0.098, 0.045, 0.01, 0.008, 2.4), (-0.09, 0.085, 0.024, 0.016, 2.5), (-0.06, 0.118, 0.034, 0.022, 2.6),
          (-0.01, 0.137, 0.039, 0.024, 2.7), (0.035, 0.143, 0.037, 0.023, 2.8), (0.075, 0.132, 0.03, 0.02, 2.9),
          (0.098, 0.112, 0.021, 0.015, 2.9), (0.108, 0.085, 0.011, 0.009, 2.6)]
    ctrl = [(0, y, cz, rx, rt, rb, ex) for (y, rx, rt, rb, ex) in cp]
    def edge_teeth(t, j, pts):   # serrated antero-lateral margin
        out = []
        for (x, z) in pts:
            if t > 0.45 and t < 0.9 and abs(z) < 0.006:
                x *= 1 + 0.06 * max(0.0, math.sin(t * 2 * math.pi * 9))
            out.append((x, z))
        return out
    parts.append(sweep(ctrl, 28, shell, "carapace", seg=4, vscale=1.6, ring_fn=edge_teeth))
    # underside sternum + apron
    sp = [(-0.082, 0.03, 0.006, 0.006, 2.2), (-0.07, 0.065, 0.01, 0.012, 2.4), (-0.04, 0.088, 0.012, 0.017, 2.6), (0.0, 0.098, 0.012, 0.019, 2.7),
          (0.04, 0.096, 0.012, 0.018, 2.7), (0.075, 0.08, 0.011, 0.015, 2.6), (0.095, 0.05, 0.008, 0.01, 2.3)]
    parts.append(sweep([(0, y, cz - 0.008, rx, rt, rb, ex) for (y, rx, rt, rb, ex) in sp], 24, plastron, "sternum", seg=3, vscale=0.999, vnorm=True))
    def limb(seglist, mat_, n=8):
        out = []
        for (a, b, r0, r1, flat) in seglist:
            a, b = Vector(a), Vector(b)
            pts = [a, a.lerp(b, 0.15), a.lerp(b, 0.5), a.lerp(b, 0.85), b]
            rs = [r0 * 0.75, r0, (r0 + r1) * 0.55, r1, r1 * 0.7]
            c = [(p.x, p.y, p.z, rr, rr * flat, rr * flat) for p, rr in zip(pts, rs)]
            out.append(sweep(c, n, mat_, "seg", seg=2, vscale=0.999, vnorm=True))
        return out
    # 4 pairs of walking legs: coxa -> high merus knee -> carpus/propodus -> pointed dactyl on the sand
    for sx in (-1, 1):
        for k, (y0, ang, ln) in enumerate(((0.045, 32, 1.0), (0.012, 10, 1.08), (-0.025, -12, 1.05), (-0.055, -30, 0.9))):
            a = math.radians(ang)
            d = Vector((sx * math.cos(a), math.sin(a), 0))
            base = Vector((sx * 0.105, y0, cz - 0.005))
            knee = base + d * 0.1 * ln + Vector((0, 0, 0.045))
            ank = knee + d * 0.072 * ln + Vector((0, 0, -0.045))
            tipp = ank + d * 0.045 * ln + Vector((0, 0.0, -ank.z + 0.003))
            parts += limb([(base - d * 0.02, knee, 0.016, 0.014, 0.55), (knee, ank, 0.0125, 0.0105, 0.7), (ank, tipp, 0.0095, 0.0015, 0.8)], legm)
            parts.append(ellipsoid(0.012, knee, (1, 1, 0.75), legm, 8, 6, "j"))
            parts.append(ellipsoid(0.0098, ank, (1, 1, 0.8), legm, 8, 6, "j"))
    # claws (chelipeds): the right one is the bigger "crusher"
    for sx in (-1, 1):
        sc = 1.2 if sx < 0 else 0.95
        b = Vector((sx * 0.075, 0.085, cz - 0.01))
        mer = b + Vector((sx * 0.07, 0.05, 0.025)) * sc
        car = mer + Vector((sx * 0.01, 0.045, -0.005)) * sc
        parts += limb([(b, mer, 0.014 * sc, 0.016 * sc, 0.8), (mer, car, 0.016 * sc, 0.018 * sc, 0.85)], claw, 10)
        parts.append(ellipsoid(0.016 * sc, mer, (1, 1, 0.9), claw, 10, 8, "j"))
        # palm (propodus): swollen, laterally flattened
        pd = Vector((-sx * 0.45, 1.0, -0.1)).normalized()
        palm0 = car + pd * 0.005
        palm1 = car + pd * 0.07 * sc
        pc = [(palm0.x, palm0.y, palm0.z, 0.016 * sc, 0.02 * sc, 0.02 * sc), (car.x + pd.x * 0.03 * sc, car.y + pd.y * 0.03 * sc, car.z + pd.z * 0.03 * sc, 0.021 * sc, 0.031 * sc, 0.028 * sc),
              (palm1.x, palm1.y, palm1.z, 0.017 * sc, 0.026 * sc, 0.024 * sc)]
        parts.append(sweep(pc, 14, claw, "palm", seg=3, vscale=0.5, vnorm=True))
        # fixed finger (lower) and movable dactyl (upper), slightly open, curving inward, pale tips
        f0 = palm1 + Vector((0, 0, -0.008)) * sc
        f1 = f0 + (pd * 0.04 + Vector((sx * -0.008, 0, -0.004))) * sc
        f2 = f1 + (pd * 0.02 + Vector((-sx * 0.01, 0, 0.006))) * sc
        fc = [(p.x, p.y, p.z, w0 * sc, w0 * 0.8 * sc, w0 * 0.8 * sc) for p, w0 in zip((f0, f1, f2), (0.012, 0.007, 0.0015))]
        parts.append(sweep(fc, 10, clawtip, "finger", seg=4, vscale=0.999, vnorm=True))
        d0 = palm1 + Vector((0, 0, 0.012)) * sc - pd * 0.008
        d1 = d0 + (pd * 0.04 + Vector((-sx * 0.006, 0, 0.008))) * sc
        d2 = d1 + (pd * 0.022 + Vector((-sx * 0.01, 0, -0.012))) * sc
        dc = [(p.x, p.y, p.z, w0 * sc, w0 * 0.8 * sc, w0 * 0.8 * sc) for p, w0 in zip((d0, d1, d2), (0.011, 0.0065, 0.0015))]
        parts.append(sweep(dc, 10, clawtip, "dactyl", seg=4, vscale=0.999, vnorm=True))
    # eye stalks on the front margin
    for sx in (-1, 1):
        a = Vector((sx * 0.032, 0.1, cz + 0.015))
        b = Vector((sx * 0.047, 0.12, 0.19))
        parts.append(sweep([(a.x, a.y, a.z, 0.006, 0.006, 0.006), ((a.x + b.x) / 2, (a.y + b.y) / 2 + 0.004, (a.z + b.z) / 2, 0.0055, 0.0055, 0.0055),
                            (b.x, b.y, b.z - 0.006, 0.006, 0.006, 0.006)], 8, legm, "stalk", seg=3, up=(1, 0, 0)))
        parts.append(ellipsoid(0.0095, b + Vector((0, 0, 0.004)), (1, 1, 1.5), eye, 10, 8, "eye"))
        # short antennae between the eyes
        parts.append(sweep([(sx * 0.012, 0.105, cz + 0.012, 0.0018, 0.0018, 0.0018), (sx * 0.02, 0.13, cz + 0.03, 0.0012, 0.0012, 0.0012),
                            (sx * 0.03, 0.15, cz + 0.035, 0.0006, 0.0006, 0.0006)], 5, legm, "ant", seg=3))
    # mouthparts (third maxillipeds) under the front edge
    parts.append(ellipsoid(0.026, (0, 0.088, cz - 0.016), (0.85, 0.35, 0.5), under, 10, 6, "mouth"))
    everything_joined("crab")
    export("crab")

# ================================================================ SEAGULL
def gull_body_tex(S, seed, v0=0.13, v1=0.56):
    """White plumage with soft feather scallops; grey mantle saddle on the back between v0..v1."""
    u, v = _grid(S)
    rows, cols = 46.0, 34.0
    n1 = fnoise(S, 30, 30, seed); n2 = fnoise(S, 1.2, 6, seed + 1); wj = fnoise(S, 14, 14, seed + 2)
    q = v * rows + 0.35 * wj; row = np.floor(q)
    p = u * cols + 0.5 * (row % 2) + 0.3 * fnoise(S, 12, 12, seed + 3)
    fu = p - np.floor(p) - 0.5; fv = q - row
    edge = _smooth01(0.3, 0.5, np.sqrt(fu ** 2 * 1.4 + (fv - 0.15) ** 2 * 0.6))       # feather outline
    du = np.abs(((u - 0.25 + 0.5) % 1) - 0.5)
    # grey mantle: covers the back and runs down to the wing roots so back and wings read as one grey upper side
    mw = 0.12 + 0.07 * _smooth01(v0 + 0.04, v0 + 0.14, v) * (1 - _smooth01(v1 - 0.14, v1 - 0.02, v))
    man = (1 - _smooth01(mw, mw + 0.04, du + 0.008 * n1)) * _smooth01(v0, v0 + 0.06, v) * (1 - _smooth01(v1 - 0.05, v1, v))
    col = np.empty((S, S, 3), np.float32); col[:] = (0.92, 0.92, 0.9)
    col = col * (1 - man[..., None]) + np.array((0.5, 0.54, 0.58)) * man[..., None]
    shade = 1 - 0.035 * edge + 0.025 * n1 + 0.02 * n2
    # faint grey wash on the flanks below the wings, slightly cooler on the belly
    flank = np.exp(-((du - 0.27) / 0.08) ** 2) * _smooth01(0.1, 0.3, v) * (1 - _smooth01(0.55, 0.7, v))
    shade -= 0.04 * flank
    return col * shade[..., None], 0.6 * (1 - edge) + 0.3 * n2

def gull_wing_tex(S, seed):
    """u = span (root 0 -> tip 1), v = around the airfoil (0..0.5 upper LE->TE, 0.5..1 lower TE->LE)."""
    u, v = _grid(S)
    top = v < 0.5
    c = np.where(top, v * 2, (1 - v) * 2)            # chord fraction 0 = leading edge, 1 = trailing edge
    n1 = fnoise(S, 20, 20, seed); n2 = fnoise(S, 1.0, 8, seed + 1)
    grey = np.array((0.5, 0.54, 0.58), np.float32); white = np.array((0.93, 0.93, 0.92), np.float32)
    black = np.array((0.05, 0.05, 0.055), np.float32)
    col = np.empty((S, S, 3), np.float32)
    col[:] = grey
    # underside is white with a pale grey wash
    under = np.array((0.84, 0.86, 0.87), np.float32)
    col = np.where(top[..., None], col, under)
    # white trailing-edge band along the secondaries/tertials (upper side)
    te = _smooth01(0.8, 0.88, c + 0.02 * n1) * (1 - _smooth01(0.6, 0.68, u)) * top
    col = col * (1 - te[..., None]) + white * te[..., None]
    # black primaries at the hand with white 'mirror' spots near the tip
    bt = _smooth01(0.7, 0.76, u + 0.12 * (c - 0.3) + 0.01 * n1)
    bb = _smooth01(0.8, 0.86, u + 0.1 * (c - 0.3))
    bk = np.where(top, bt, bb * 0.9)
    col = col * (1 - bk[..., None]) + black * bk[..., None]
    mir = (1 - _smooth01(0.025, 0.04, np.sqrt(((u - 0.925) / 1.2) ** 2 + ((c - 0.45) / 2.6) ** 2)))
    col = col * (1 - mir[..., None]) + white * mir[..., None]
    tipw = _smooth01(0.975, 0.995, u)
    col = col * (1 - tipw[..., None]) + white * tipw[..., None]
    # feather structure: covert rows near the leading edge, then long flight feathers toward the TE
    fe = np.where(c < 0.42, np.sin(c * 2 * math.pi * 9) * 0.5 + 0.5, np.abs(np.sin(u * math.pi * 26 + c * 3.0)) ** 8)
    shade = 1 - 0.06 * fe + 0.03 * n1 + 0.025 * n2
    shade -= 0.08 * _smooth01(0.0, 0.08, 0.08 - c)        # leading edge darker crease
    return col * shade[..., None], fe + 0.4 * n2

def m_seagull():
    reset()
    S = 1024
    brgb, bh = gull_body_tex(S, 960)
    bodym = tex_mat("gull_body", brgb, bh, 0.75, 1.0)
    trgb, th_ = gull_body_tex(512, 962, v0=2.0, v1=3.0)       # pure white tail feathers (no mantle grey)
    tailm = tex_mat("gull_tail", trgb, th_, 0.75, 1.0, double=True)
    wrgb, wh = gull_wing_tex(S, 961)
    wingm = tex_mat("gull_wing", wrgb, wh, 0.7, 1.2, double=True)
    u, v = _grid(256)
    yel = np.empty((256, 256, 3), np.float32); yel[:] = (0.93, 0.74, 0.16)
    gon = (1 - _smooth01(0.08, 0.13, np.abs(((u - 0.75 + 0.5) % 1) - 0.5))) * (1 - _smooth01(0.08, 0.12, np.abs(v - 0.72)))
    yel = yel * (1 - gon[..., None]) + np.array((0.78, 0.12, 0.06)) * gon[..., None]
    tipc = _smooth01(0.9, 0.98, v)
    yel = yel * (1 - tipc[..., None]) + np.array((0.95, 0.88, 0.6)) * tipc[..., None]
    for cu in (0.0, 0.5):   # gape line along both sides
        ml = (1 - _smooth01(0.01, 0.025, np.abs(((u - cu + 0.5) % 1) - 0.5))) * (1 - _smooth01(0.55, 0.75, v))
        yel *= (1 - 0.6 * ml)[..., None]
    beakm = tex_mat("gull_beak", yel, None, 0.35)
    iris = plain("gull_iris", (0.85, 0.78, 0.35), 0.1)
    pupil = plain("gull_pupil", (0.01, 0.01, 0.01), 0.05)
    ring = plain("gull_ring", (0.85, 0.35, 0.12), 0.4)
    foot = plain("gull_foot", (0.86, 0.6, 0.55), 0.5)

    # ---- body + neck + head as one smooth loft (+Y forward), evenly spaced rows so t ~ y
    keys = [(-0.165, 0.012, 0.022, 0.008, 0.01), (-0.12, 0.006, 0.045, 0.03, 0.038), (-0.06, -0.002, 0.066, 0.05, 0.062),
            (0.0, -0.006, 0.076, 0.058, 0.07), (0.06, -0.004, 0.074, 0.056, 0.068), (0.12, 0.008, 0.06, 0.05, 0.06),
            (0.17, 0.03, 0.043, 0.04, 0.043), (0.205, 0.052, 0.037, 0.036, 0.033), (0.235, 0.07, 0.041, 0.041, 0.034),
            (0.265, 0.075, 0.039, 0.038, 0.031), (0.285, 0.072, 0.03, 0.03, 0.025), (0.298, 0.068, 0.018, 0.017, 0.016),
            (0.303, 0.067, 0.01, 0.01, 0.01)]
    K = np.array(keys)
    ys = np.linspace(K[0, 0], K[-1, 0], 32)
    ctrl = [(0.0, y, float(np.interp(y, K[:, 0], K[:, 1])), float(np.interp(y, K[:, 0], K[:, 2])),
             float(np.interp(y, K[:, 0], K[:, 3])), float(np.interp(y, K[:, 0], K[:, 4])), 2.1) for y in ys]
    parts = [sweep(ctrl, 22, bodym, "gbody", seg=2, vscale=0.999, vnorm=True)]
    def at(y):
        return (y - ys[0]) / (ys[-1] - ys[0])
    # tail: short square white fan
    # tail: thin, slightly fanned white feathers with a gently rounded, finely notched square end
    def tail_w(t):
        w = 0.42 + 0.58 * math.sin(min(1.0, t * 1.5) * math.pi / 2)
        if t > 0.84: w *= math.sqrt(max(0.0, 1 - ((t - 0.84) / 0.165) ** 2)) * 0.7 + 0.3
        return w
    tl = leaf_blade(0.11, 0.052, tailm, "tail", 12, 10, 0.0022, -0.12, 0.0, shape=tail_w)
    for vt in tl.data.vertices:     # feather-tip notches along the end + taper the root into the rump
        if vt.co.y > 0.09:
            vt.co.y -= 0.004 * abs(math.sin(vt.co.x / 0.052 * math.pi * 3.5))
    orient(tl, (0, -0.125, 0.008), (0, -1, 0.07), (0, 0, 1))
    parts.append(tl)
    # beak: deep, laterally compressed, gonys bulge, hooked tip
    bk = [(0, 0.29, 0.066, 0.0105, 0.0115, 0.0105), (0, 0.31, 0.066, 0.008, 0.0095, 0.0095), (0, 0.33, 0.0655, 0.0062, 0.008, 0.0098),
          (0, 0.345, 0.065, 0.005, 0.0075, 0.009), (0, 0.357, 0.064, 0.0042, 0.0072, 0.0045), (0, 0.366, 0.059, 0.003, 0.005, 0.002),
          (0, 0.369, 0.052, 0.0012, 0.002, 0.001)]
    parts.append(sweep(bk, 12, beakm, "beak", seg=3, vscale=0.999, vnorm=True))
    # eyes: pale iris, black pupil, orange orbital ring
    for sx in (-1, 1):
        c, Sv, Uv, Tv, r = frame_at(ctrl, at(0.262), seg=2)
        ep = c + Sv * sx * (r[0] * 0.93) + Uv * (r[1] * 0.28)
        nrm = (Sv * sx * 1.0 + Uv * 0.15).normalized()
        e = ellipsoid(0.0062, (0, 0, 0), (1, 1, 0.55), iris, 10, 6, "eye"); orient(e, ep, Tv, nrm); parts.append(e)
        pu = ellipsoid(0.0028, (0, 0, 0), (1, 1, 0.4), pupil, 8, 5, "pupil"); orient(pu, ep + nrm * 0.0032, Tv, nrm); parts.append(pu)
        rg = ellipsoid(0.0078, (0, 0, 0), (1, 1, 0.3), ring, 10, 5, "ring"); orient(rg, ep - nrm * 0.0008, Tv, nrm); parts.append(rg)
    # legs tucked back under the tail: pink tarsi + folded webbed feet
    for sx in (-1, 1):
        a = Vector((sx * 0.022, -0.045, -0.052)); b = Vector((sx * 0.024, -0.105, -0.05))
        parts.append(sweep([(a.x, a.y, a.z, 0.0055, 0.0055, 0.0055), (b.x, b.y, b.z, 0.0045, 0.0045, 0.0045)], 8, foot, "tarsus", seg=2, up=(0, 0, 1)))
        ft = leaf_blade(0.034, 0.011, foot, "foot", 5, 4, 0.0025, -0.25, 0.0,
                        shape=lambda t: 0.35 + 0.65 * math.sin(min(1.0, t * 1.3) * math.pi / 2) * (1 - 0.5 * t ** 3))
        orient(ft, b, (0, -1, 0.1), (0, 0, 1))
        parts.append(ft)
    part("body", parts, (0, 0, 0))

    # ---- wings: spread for gliding, cambered airfoil sections, gull-wing dihedral, swept pointed hand
    NS, NC = 44, 24
    for sx, nm in ((1, "wing_l"), (-1, "wing_r")):
        rings = []
        for j in range(NS + 1):
            s = j / NS
            x = 0.03 + 0.57 * s
            if s < 0.45:
                yle = 0.07 + 0.035 * math.sin(math.pi / 2 * s / 0.45)
                ch = 0.16 - 0.012 * s / 0.45
            else:
                k = (s - 0.45) / 0.55
                yle = 0.105 - 0.2 * k ** 1.5
                ch = 0.148 * math.sqrt(max(0.0, 1 - k ** 2.2)) + 0.012 * (1 - k)
                # separated primary tips along the trailing edge of the hand
                ch *= 1 - 0.07 * abs(math.sin(k * math.pi * 4.5)) * _smooth01(0.15, 0.4, k)
            ch = max(ch, 0.006)
            z = 0.012 + 0.045 * math.sin(math.pi / 2 * min(s / 0.45, 1.0)) - 0.06 * max(0.0, (s - 0.45) / 0.55) ** 1.6
            th = 0.034 * (1 - s) ** 1.1 + 0.004
            camber = 0.045 * ch
            pts = []
            for i in range(NC):
                a = 2 * math.pi * i / NC
                cf = (1 - math.cos(a)) / 2                 # 0 LE .. 1 TE
                tt = th * (1.6 * math.sqrt(cf) - 1.1 * cf - 0.5 * cf * cf) * (1 if math.sin(a) >= 0 else -1) * 0.5
                tt = max(tt, 0.0006) if math.sin(a) >= 0 else min(tt, -0.0006)
                zc = camber * math.sin(math.pi * cf) * (0.9 if math.sin(a) >= 0 else 0.6)
                pts.append((sx * x, yle - ch * cf, z + zc + tt))
            rings.append(pts)
        w = loft_rings(rings, wingm, nm, True, True, True, True,
                       uv_fn=lambda jj, ii: (jj / NS, ii / NC))
        # loft_rings winding depends on side: make sure normals face outward
        bm = bmesh.new(); bm.from_mesh(w.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(w.data); bm.free()
        part(nm, [w], (0, 0, 0))
    export("seagull")

# ================================================================ PLAYER (third-person castaway; M19 remodel: shipwreck survivor)
def cloth_tex2(S, base, seed, weave=1.0, wrinkle=1.0, twill=False):
    """Woven cloth: fine weave + soft wrinkles + slight dirt.  Returns rgb, height."""
    u, v = _grid(S)
    x = np.arange(S)[None, :]; y = np.arange(S)[:, None]
    if twill:
        w = (np.sin((x + y) * math.pi / 2.0) * 0.5 + 0.5)
    else:
        w = (((x // 2) + (y // 2)) % 2).astype(np.float32)
    wr = fnoise(S, 3, 40, seed) + 0.6 * fnoise(S, 40, 6, seed + 1)        # folds
    big = fnoise(S, 60, 60, seed + 2); dirt = np.clip(fnoise(S, 25, 25, seed + 3) - 1.0, 0, 1)
    shade = 1 - 0.05 * weave * w + 0.025 * wrinkle * np.tanh(wr) + 0.03 * big - 0.05 * dirt
    rgb = np.array(base, np.float32) * shade[..., None]
    rgb = rgb * (1 - 0.1 * dirt[..., None]) + np.array((0.45, 0.36, 0.25)) * 0.1 * dirt[..., None]
    return rgb, 0.4 * w * weave + 0.7 * wrinkle * np.tanh(wr)

def sculpt(o, fn):
    for vt in o.data.vertices:
        vt.co = fn(vt.co.copy())
    o.data.update()

# ================================================================ PLAYER head: SDF sculpt ray-cast onto a face-dense grid
# The head (with the neck) is a smooth union of ellipsoids / capsules (skull, face, jaw, chin, cheekbones, brow, nose,
# lips, neck) with carved eye sockets.  Rays from a point inside the skull find the surface for every vertex of a
# (theta, phi) grid whose columns / rows crowd on the face; the same rays at texel resolution paint the skin texture
# (stubble, brows, lips, scalp) and bake the fine relief (lip line, nostrils, folds) into a tangent normal map.
PL_C = np.array((0.0, -0.006, 1.655))          # ray origin (inside the skull)
PL_EYE = np.array((0.0315, 0.0600, 1.669))      # left eye centre (+X); the right one mirrors
PL_ER = 0.0121
PL_NA, PL_NE = 48, 28


def _pl_ell(P, c, r):
    c = np.asarray(c, np.float64); r = np.asarray(r, np.float64)
    q = (P - c) / r
    k0 = np.sqrt((q * q).sum(-1)); k1 = np.sqrt(((q / r) ** 2).sum(-1))
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)


def _pl_cap(P, a, b, ra, rb):
    a = np.asarray(a, np.float64); b = np.asarray(b, np.float64)
    pa = P - a; ba = b - a
    h = np.clip((pa @ ba) / (ba @ ba), 0, 1)
    return np.sqrt(((pa - h[..., None] * ba) ** 2).sum(-1)) - (ra + (rb - ra) * h)


def _pl_smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def _pl_smax(a, b, k):
    return -_pl_smin(-a, -b, k)


def pl_head_sdf(P):
    Q = P.copy(); Q[..., 0] = np.abs(Q[..., 0])
    d = _pl_ell(P, (0, -0.016, 1.688), (0.0735, 0.097, 0.089))                       # cranium
    d = _pl_smin(d, _pl_ell(P, (0, 0.034, 1.630), (0.054, 0.052, 0.060)), 0.03)        # mid face / maxilla
    d = _pl_smin(d, _pl_cap(Q, (0.046, -0.006, 1.603), (0.018, 0.071, 1.563), 0.0135, 0.012), 0.018)   # mandible
    d = _pl_smin(d, _pl_ell(P, (0, 0.074, 1.566), (0.023, 0.020, 0.0165)), 0.012)      # chin
    d = _pl_smin(d, _pl_ell(Q, (0.049, 0.032, 1.655), (0.016, 0.026, 0.015)), 0.03)    # cheekbones
    d = _pl_smin(d, _pl_ell(P, (0, 0.064, 1.694), (0.057, 0.022, 0.012)), 0.012)       # brow ridge
    d = _pl_smin(d, _pl_ell(P, (0, 0.062, 1.598), (0.030, 0.030, 0.026)), 0.016)       # muzzle
    d = _pl_smin(d, _pl_cap(P, (0, 0.076, 1.686), (0, 0.099, 1.636), 0.0068, 0.0088), 0.008)   # nose bridge
    d = _pl_smin(d, _pl_ell(P, (0, 0.0985, 1.6325), (0.0098, 0.0092, 0.0086)), 0.006)   # nose tip
    d = _pl_smin(d, _pl_ell(Q, (0.0110, 0.0893, 1.6255), (0.0074, 0.0092, 0.0070)), 0.009)   # alae
    d = _pl_smin(d, _pl_ell(P, (0, 0.0870, 1.5978), (0.0195, 0.0090, 0.0043)), 0.004)  # upper lip
    d = _pl_smin(d, _pl_ell(P, (0, 0.0848, 1.5878), (0.0175, 0.0090, 0.0048)), 0.004)  # lower lip
    d = _pl_smin(d, _pl_cap(P, (0, -0.017, 1.45), (0, -0.009, 1.62), 0.056, 0.053), 0.018)   # neck
    d = _pl_smin(d, _pl_ell(P, (0, 0.040, 1.552), (0.011, 0.011, 0.013)), 0.012)       # larynx
    d = _pl_smax(d, -_pl_ell(Q, (0.0318, 0.077, 1.6695), (0.0165, 0.0125, 0.0105)), 0.006)   # eye sockets
    d = _pl_smin(d, _pl_ell(Q, (0.0318, 0.0600, 1.6772), (0.0158, 0.0136, 0.0076)), 0.003)   # upper lids
    d = _pl_smin(d, _pl_ell(Q, (0.0318, 0.0598, 1.6618), (0.0150, 0.0129, 0.0056)), 0.003)   # lower lids
    return d


def pl_sdf_nrm(P, sdf, e=0.0004):
    g = np.zeros_like(P)
    for k in range(3):
        dv = np.zeros(3); dv[k] = e
        g[..., k] = sdf(P + dv) - sdf(P - dv)
    return g / np.maximum(np.linalg.norm(g, axis=-1, keepdims=True), 1e-12)


def pl_cast(D, sdf=None, C=PL_C, tmax=0.34, step=0.0025):
    """first exit of rays C + t D (D (N,3) unit) from the inside of sdf"""
    sdf = sdf or pl_head_sdf
    N = len(D)
    lo = np.zeros(N); hi = np.full(N, tmax); act = np.ones(N, bool)
    t = step
    while t <= tmax and act.any():
        idx = np.nonzero(act)[0]
        d = sdf(C + D[idx] * t)
        out = d > 0
        hit = idx[out]
        lo[hit] = t - step; hi[hit] = t; act[hit] = False
        t += step
    for _ in range(13):
        mid = (lo + hi) * 0.5
        out = sdf(C + D * mid[:, None]) > 0
        hi = np.where(out, mid, hi); lo = np.where(out, lo, mid)
    return C + D * hi[:, None]


def pl_theta(s):
    """column fraction (0 = back seam) -> azimuth from the front (+Y), radians; columns crowd on the face"""
    x = 2.0 * np.asarray(s, np.float64) - 1.0
    a = 0.42
    return math.pi * x * (a + (1 - a) * x * x)


_PL_PHI_T = np.linspace(-90.0, 90.0, 3601)
_PL_DENS = 1.0 + 2.3 * _smooth01(-62.0, -50.0, _PL_PHI_T) * (1 - _smooth01(16.0, 26.0, _PL_PHI_T))
_PL_CUM = np.concatenate([[0.0], np.cumsum((_PL_DENS[1:] + _PL_DENS[:-1]) * 0.5)]); _PL_CUM /= _PL_CUM[-1]


def pl_phi(v):
    """row fraction (0 = bottom pole) -> elevation, radians; rows crowd between the chin and the brow"""
    return np.radians(np.interp(np.asarray(v, np.float64), _PL_CUM, _PL_PHI_T))


def pl_dirs(s, v):
    th = pl_theta(s); ph = pl_phi(v)
    return np.stack([np.sin(th) * np.cos(ph), np.cos(th) * np.cos(ph), np.sin(ph)], -1)


# hairline height vs azimuth from the face (degrees): forehead, temples, sideburn, over the ear, behind it, nape
PL_HL_A = [0, 20, 34, 48, 60, 68, 74, 79, 84, 92, 104, 116, 128, 145, 165, 180]
PL_HL_Z = [1.747, 1.745, 1.737, 1.725, 1.717, 1.71, 1.698, 1.688, 1.695, 1.705, 1.705, 1.69, 1.662, 1.634, 1.622, 1.62]


def pl_hairline(th_deg):
    return np.interp(np.abs(th_deg), PL_HL_A, PL_HL_Z)


def _pl_resample(A, S):
    """bilinear resample of a (H, W[, C]) grid to (S, S): wraps along u (axis 1), clamps along v"""
    H, W = A.shape[:2]
    y = (np.arange(S) + 0.5) * H / S - 0.5; x = (np.arange(S) + 0.5) * W / S - 0.5
    y0 = np.clip(np.floor(y).astype(int), 0, H - 2); fy = np.clip(y - y0, 0, 1)
    x0 = np.floor(x).astype(int); fx = x - x0; x0 = x0 % W; x1 = (x0 + 1) % W
    if A.ndim == 3:
        fy = fy[:, None, None]; fx = fx[None, :, None]
    else:
        fy = fy[:, None]; fx = fx[None, :]
    a = A[y0][:, x0]; b = A[y0][:, x1]; c = A[y0 + 1][:, x0]; d = A[y0 + 1][:, x1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def pl_head_mesh():
    """grid vertices (NE+1 rows incl. poles collapsed) -> verts, faces, uvs, and the grid of points"""
    NA, NE = PL_NA, PL_NE
    s = np.arange(NA) / NA
    rows = []
    for j in range(1, NE):
        D = pl_dirs(s, np.full(NA, j / NE))
        rows.append(pl_cast(D))
    bot = pl_cast(np.array([[0.0, 0.0, -1.0]]))[0]; top = pl_cast(np.array([[0.0, 0.0, 1.0]]))[0]
    verts = [Vector(p) for r in rows for p in r] + [Vector(bot), Vector(top)]
    ib, it = len(verts) - 2, len(verts) - 1
    faces, uvs = [], []
    nr = NE - 1
    for j in range(nr - 1):
        for i in range(NA):
            i2 = (i + 1) % NA
            faces.append((j * NA + i, (j + 1) * NA + i, (j + 1) * NA + i2, j * NA + i2))
            uvs.append(((i / NA, (j + 1) / NE), (i / NA, (j + 2) / NE), ((i + 1) / NA, (j + 2) / NE), ((i + 1) / NA, (j + 1) / NE)))
    for i in range(NA):
        i2 = (i + 1) % NA
        faces.append((ib, i2, i)); uvs.append((((i + 0.5) / NA, 0.0), ((i + 1) / NA, 1 / NE), (i / NA, 1 / NE)))
        b = (nr - 1) * NA
        faces.append((b + i, b + i2, it)); uvs.append(((i / NA, (NE - 1) / NE), ((i + 1) / NA, (NE - 1) / NE), ((i + 0.5) / NA, 1.0)))
    return verts, faces, uvs, np.array(rows)


def pl_head_tex(S=1024, S0=512, seed=1100):
    """skin texture + baked tangent normal map for the head grid uv (index space)."""
    NA, NE = PL_NA, PL_NE
    sc = (np.arange(S0) + 0.5) / S0
    U0, V0 = np.meshgrid(sc, sc)                      # rows = v (bottom = 0), cols = u
    D = pl_dirs(U0.ravel(), V0.ravel())
    P = pl_cast(D)
    Nh = pl_sdf_nrm(P, pl_head_sdf)
    P = P.reshape(S0, S0, 3); Nh = Nh.reshape(S0, S0, 3)
    # low-poly surface at the same texels: bilinear patch of the grid vertices (index space) + its smooth normal
    _, _, _, G = pl_head_mesh()
    bot = pl_cast(np.array([[0.0, 0.0, -1.0]]))[0]; top = pl_cast(np.array([[0.0, 0.0, 1.0]]))[0]
    Gf = np.concatenate([np.repeat(bot[None, None], NA, 1), G, np.repeat(top[None, None], NA, 1)], 0)   # (NE+1, NA, 3)
    fy = V0 * NE; fx = U0 * NA
    j0 = np.clip(np.floor(fy).astype(int), 0, NE - 1); ay = (fy - j0)[..., None]
    i0 = np.floor(fx).astype(int) % NA; ax = (fx - np.floor(fx))[..., None]; i1 = (i0 + 1) % NA
    A = Gf[j0, i0]; B = Gf[j0, i1]; Cc = Gf[j0 + 1, i0]; Dd = Gf[j0 + 1, i1]
    Pl = (A * (1 - ax) + B * ax) * (1 - ay) + (Cc * (1 - ax) + Dd * ax) * ay
    # vertex normals of the grid (central differences), interpolated like the positions
    Gn = np.cross(np.roll(Gf, -1, 1) - np.roll(Gf, 1, 1), np.concatenate([Gf[1:2], Gf[2:], Gf[-1:]], 0) - np.concatenate([Gf[:1], Gf[:-2], Gf[-2:-1]], 0))
    Gn[0] = (0, 0, -1); Gn[-1] = (0, 0, 1)
    Gn /= np.maximum(np.linalg.norm(Gn, axis=-1, keepdims=True), 1e-12)
    out = ((Gf - PL_C) * Gn).sum(-1) < 0
    Gn[out] *= -1
    A = Gn[j0, i0]; B = Gn[j0, i1]; Cc = Gn[j0 + 1, i0]; Dd = Gn[j0 + 1, i1]
    Nl = (A * (1 - ax) + B * ax) * (1 - ay) + (Cc * (1 - ax) + Dd * ax) * ay
    Nl /= np.maximum(np.linalg.norm(Nl, axis=-1, keepdims=True), 1e-12)
    Tu = (Gf[j0, i1] - Gf[j0, i0]) * (1 - ay) + (Gf[j0 + 1, i1] - Gf[j0 + 1, i0]) * ay
    Tv = (Gf[j0 + 1, i0] - Gf[j0, i0]) * (1 - ax) + (Gf[j0 + 1, i1] - Gf[j0, i1]) * ax
    Tu = Tu - Nl * (Tu * Nl).sum(-1, keepdims=True); Tu /= np.maximum(np.linalg.norm(Tu, axis=-1, keepdims=True), 1e-12)
    Tv = Tv - Nl * (Tv * Nl).sum(-1, keepdims=True) - Tu * (Tv * Tu).sum(-1, keepdims=True)
    Tv /= np.maximum(np.linalg.norm(Tv, axis=-1, keepdims=True), 1e-12)
    nts = np.stack([(Nh * Tu).sum(-1), (Nh * Tv).sum(-1), (Nh * Nl).sum(-1)], -1)
    nts[..., 2] = np.maximum(nts[..., 2], 0.2)
    nts /= np.linalg.norm(nts, axis=-1, keepdims=True)
    # ---- to texture resolution
    P = _pl_resample(P, S); nts = _pl_resample(nts, S); Nh = _pl_resample(Nh, S)
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    axx = np.abs(x)
    u, v = _grid(S)
    th = np.degrees(np.arctan2(x, y - PL_C[1]))
    G2 = lambda a, b: np.exp(-a * a - b * b)
    n1 = fnoise(S, 40, 40, seed); n2 = fnoise(S, 2, 2, seed + 1); n3 = fnoise(S, 9, 9, seed + 2)
    skin = np.array((0.73, 0.50, 0.38), np.float32)
    rgb = np.empty((S, S, 3), np.float32); rgb[:] = skin
    rgb *= (1 + 0.045 * n1 + 0.02 * n2 + 0.025 * n3)[..., None]

    def blend(rgb, w, c, k=1.0):
        w = np.clip(w * k, 0, 1)[..., None]
        return rgb * (1 - w) + np.array(c, np.float32) * w
    front = _smooth01(0.02, 0.06, y)
    # sun: redder nose, cheeks, forehead; slightly darker under the eyes
    rgb = blend(rgb, G2(x / 0.016, (z - 1.632) / 0.014) * _smooth01(0.085, 0.1, y), (0.78, 0.42, 0.34), 0.55)
    rgb = blend(rgb, G2((axx - 0.045) / 0.017, (z - 1.645) / 0.014) * front, (0.76, 0.45, 0.36), 0.3)
    rgb = blend(rgb, G2(x / 0.04, (z - 1.72) / 0.02) * front, (0.75, 0.47, 0.35), 0.25)
    rgb = blend(rgb, G2((axx - 0.031) / 0.014, (z - 1.656) / 0.006) * front, (0.56, 0.38, 0.33), 0.35)
    # lips
    lu = _pl_ell(P, (0, 0.0870, 1.5978), (0.0195, 0.0090, 0.0043)); ll = _pl_ell(P, (0, 0.0848, 1.5878), (0.0175, 0.0090, 0.0048))
    lip = _smooth01(0.0009, -0.0004, np.minimum(lu, ll)) * _smooth01(0.076, 0.085, y) * _smooth01(0.022, 0.016, axx)
    rgb = blend(rgb, lip, (0.62, 0.36, 0.31), 0.85)
    mline = G2(x / 0.018, (z - 1.5933) / 0.0009) * _smooth01(0.08, 0.09, y)
    rgb = blend(rgb, mline, (0.25, 0.12, 0.1), 0.8)
    # nostrils
    nos = G2((axx - 0.0068) / 0.0026, (z - 1.6195) / 0.002) * _smooth01(0.088, 0.094, y) * _smooth01(-0.2, -0.6, Nh[..., 2])
    rgb = blend(rgb, nos, (0.22, 0.11, 0.09), 1.0)
    # stubble: jaw, chin, upper lip, cheeks below the cheekbones, under the jaw; a short moustache
    btop = np.interp(axx, [0.0, 0.012, 0.022, 0.034, 0.048, 0.058, 0.066, 0.075], [1.6165, 1.6168, 1.617, 1.615, 1.62, 1.632, 1.648, 1.662])
    bw = _smooth01(btop + 0.006, btop - 0.005, z) * _smooth01(1.522, 1.548, z) * _smooth01(-0.03, 0.0, y)
    bw *= 1 - 0.95 * lip
    bw *= 1 - G2(x / 0.009, (z - 1.575) / 0.006) * 0.35          # sparse under the lower lip
    dots = np.clip(fnoise(S, 0.6, 0.6, seed + 3) * 0.45 + 0.5, 0, 1)
    stub_c = np.array((0.34, 0.24, 0.18), np.float32)
    rgb = blend(rgb, bw * (0.1 + 0.36 * dots ** 2) * (0.75 + 0.25 * _smooth01(1.56, 1.6, z)), stub_c, 1.0)
    # brows
    bx = np.clip((axx - 0.008) / 0.048, 0, 1)
    zc = 1.6935 + 0.0062 * np.sin(np.pi * np.clip(bx * 0.95, 0, 1)) ** 0.7 - 0.0035 * bx ** 3
    thk = 0.0036 + 0.0022 * (1 - bx)
    stroke = np.clip(fnoise(S, 0.8, 3.0, seed + 4) * 0.5 + 0.6, 0, 1)
    brow = 0.85 * _smooth01(thk, thk * 0.3, np.abs(z - zc)) * _smooth01(0.007, 0.012, axx) * _smooth01(0.059, 0.05, axx) * _smooth01(0.04, 0.06, y)
    rgb = blend(rgb, brow * (0.6 + 0.4 * stroke), (0.13, 0.085, 0.06), 1.0)
    # lash line around the eye opening
    for sx in (-1, 1):
        E = PL_EYE * np.array((sx, 1, 1))
        de = np.linalg.norm(P - E, axis=-1) - PL_ER
        lash = _smooth01(0.0028, 0.0006, de) * _smooth01(0.065, 0.075, y) * (x * sx > 0)
        rgb = blend(rgb, lash, (0.2, 0.12, 0.1), 0.75)
    # scalp under the hair cap (shows at its thin edge) and the sideburns
    hl = pl_hairline(th)
    hair_w = _smooth01(hl - 0.012, hl + 0.004, z)
    hairc = np.array((0.14, 0.095, 0.065), np.float32) * (1 + 0.25 * np.tanh(fnoise(S, 0.8, 6, seed + 5)))[..., None]
    rgb = rgb * (1 - hair_w[..., None]) + hairc * hair_w[..., None]
    # neck: a little lighter / less tanned under the jaw
    rgb = blend(rgb, _smooth01(1.6, 1.55, z) * _smooth01(-0.02, 0.03, y) * (1 - bw), (0.70, 0.5, 0.4), 0.3)
    # pore / skin micro relief on top of the baked normals
    det = fnoise(S, 1.2, 1.2, seed + 6)
    nts = nts.copy()
    hdet = det * 0.12 + 0.5 * bw * dots + 0.4 * brow * stroke
    gx = (np.roll(hdet, -1, 1) - np.roll(hdet, 1, 1)) * 0.25; gy = (np.roll(hdet, -1, 0) - np.roll(hdet, 1, 0)) * 0.25
    nts[..., 0] -= gx; nts[..., 1] -= gy
    nts /= np.linalg.norm(nts, axis=-1, keepdims=True)
    return rgb, nts * 0.5 + 0.5, (P, Nh, hl, hair_w)


def pl_eye_tex(S=256, seed=1150):
    u, v = _grid(S)
    x = (u - 0.5) * 2; z = (v - 0.5) * 2            # planar projection from the front (unit = eyeball radius)
    r = np.hypot(x, z)
    ang = np.arctan2(z, x)
    rgb = np.empty((S, S, 3), np.float32); rgb[:] = (0.86, 0.83, 0.79)
    vein = np.clip(fnoise(S, 1.5, 1.5, seed) - 1.2, 0, 1)
    rgb = rgb * (1 - 0.25 * vein[..., None]) + np.array((0.75, 0.35, 0.3)) * 0.25 * vein[..., None] * _smooth01(0.6, 0.95, r)[..., None]
    ir = 0.49; pu = 0.17
    fib = 0.5 + 0.5 * np.sin(ang * 60 + 3 * fnoise(S, 6, 6, seed + 1))
    iris = np.array((0.33, 0.24, 0.12), np.float32)[None, None] * (0.75 + 0.35 * fib[..., None]) * (0.8 + 0.4 * _smooth01(pu, ir, r))[..., None]
    iris = iris * (1 - 0.5 * _smooth01(ir * 0.8, ir, r))[..., None] + np.array((0.22, 0.3, 0.22)) * 0.25 * _smooth01(ir * 0.55, ir * 0.25, r)[..., None]
    w = _smooth01(ir + 0.02, ir - 0.01, r)[..., None]
    rgb = rgb * (1 - w) + iris * w
    p = _smooth01(pu + 0.015, pu - 0.01, r)[..., None]
    rgb = rgb * (1 - p) + np.array((0.015, 0.012, 0.01)) * p
    return rgb


def pl_build_head(skin_m, hair_m, eye_m):
    """head part objects (pivot handled by the caller)"""
    objs = []
    verts, faces, uvs, G = pl_head_mesh()
    rgb, nrm, (Pt, Nt, hl, hw) = pl_head_tex()
    hm = tex_mat("skin_head", rgb, None, 0.55, 0)
    nt = hm.node_tree; bs = nt.nodes["Principled BSDF"]
    ni = _img("skin_head_nrm", nrm); ni.colorspace_settings.name = "Non-Color"
    tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = ni
    nmn = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tn.outputs["Color"], nmn.inputs["Color"]); nt.links.new(nmn.outputs["Normal"], bs.inputs["Normal"])
    hd = build(verts, faces, uvs, hm, "headskin", True)
    objs.append(hd)
    # ---- eyes: planar-projected iris texture, glossy
    for sx in (-1, 1):
        E = PL_EYE * np.array((sx, 1, 1))
        e = ellipsoid(PL_ER, (0, 0, 0), (1, 1, 1), eye_m, 12, 8, "eyeball", rot=Euler((-math.pi / 2, 0, 0)))
        for lp in e.data.loops:
            co = e.data.vertices[lp.vertex_index].co
            e.data.uv_layers.active.data[lp.index].uv = (0.5 + 0.5 * co.x / PL_ER, 0.5 + 0.5 * co.z / PL_ER)
        xform(e, tuple(E))
        objs.append(e)
    # ---- short hair: a shell over the scalp above the hairline, thin at the edge, fuller on top
    NCa, NJa = 40, 9
    s = np.arange(NCa) / NCa
    th = pl_theta(s)
    hz = pl_hairline(np.degrees(th)) + 0.0012 * np.sin(np.arange(NCa) * 2.7)
    lo = np.full(NCa, math.radians(-40.0)); hi = np.full(NCa, math.radians(88.0))
    for _ in range(22):
        mid = (lo + hi) * 0.5
        Dm = np.stack([np.sin(th) * np.cos(mid), np.cos(th) * np.cos(mid), np.sin(mid)], -1)
        zz = pl_cast(Dm)[:, 2]
        below = zz < hz
        lo = np.where(below, mid, lo); hi = np.where(below, hi, mid)
    el0 = (lo + hi) * 0.5
    from mathutils import noise as mnoise
    hv, cols = [], []
    for j in range(NJa):
        t = j / NJa
        el = el0 + (math.radians(89.0) - el0) * t ** 1.1
        Dm = np.stack([np.sin(th) * np.cos(el), np.cos(th) * np.cos(el), np.sin(el)], -1)
        Pp = pl_cast(Dm); Nn = pl_sdf_nrm(Pp, pl_head_sdf)
        for i in range(NCa):
            p = Vector(Pp[i]); n = Vector(Nn[i])
            top = _smooth01(1.72, 1.78, p.z)
            ramp = _smooth01(0.0, 0.28, t)
            nz = mnoise.noise(p * 45.0) * 0.6 + mnoise.noise(p * 110.0) * 0.3
            fr = math.exp(-(math.degrees(th[i]) / 30.0) ** 2) * _smooth01(0.1, 0.3, t) * (1 - _smooth01(0.45, 0.8, t))
            thk = 0.0006 + ramp * (0.0032 + 0.0065 * top + 0.003 * nz * (0.4 + 0.6 * top)) + 0.003 * fr
            hv.append(p + n * thk)
    tl = pl_cast(np.array([[0.0, 0.0, 1.0]]))[0]
    hv.append(Vector(tl) + Vector((0, 0, 0.0115)))
    pole = len(hv) - 1
    hf, hu = [], []
    for j in range(NJa - 1):
        for i in range(NCa):
            i2 = (i + 1) % NCa
            hf.append((j * NCa + i, j * NCa + i2, (j + 1) * NCa + i2, (j + 1) * NCa + i))
            hu.append(((i / NCa, j / NJa), ((i + 1) / NCa, j / NJa), ((i + 1) / NCa, (j + 1) / NJa), (i / NCa, (j + 1) / NJa)))
    b = (NJa - 1) * NCa
    for i in range(NCa):
        i2 = (i + 1) % NCa
        hf.append((b + i, b + i2, pole)); hu.append(((i / NCa, (NJa - 1) / NJa), ((i + 1) / NCa, (NJa - 1) / NJa), ((i + 0.5) / NCa, 1.0)))
    cap = build(hv, hf, hu, hair_m, "haircap", True)
    me = cap.data
    if sum(1 for p in me.polygons if p.normal.dot(p.center - Vector(PL_C)) < 0) > len(me.polygons) / 2:
        for p in me.polygons:
            p.flip()
        me.update()
    objs.append(cap)
    # ---- ears: thin closed shells (helix rim, antihelix ridge, concha bowl), body-skin material
    for sx in (-1, 1):
        objs.append(pl_ear(sx, skin_m))
    return objs


def pl_ear(sx, m):
    E = Vector((sx * 0.0715, -0.0135, 1.6605))
    be, ga = math.radians(21.0), math.radians(14.0)
    A = Vector((-sx * math.sin(be), math.cos(be), 0.0))           # forward in the ear plane
    B = Vector((0.0, -math.sin(ga), math.cos(ga)))                   # up (top tilted back)
    Nv = A.cross(B).normalized()
    if Nv.x * sx < 0:
        Nv = -Nv
    NAe = 16
    def outline(al):
        c, s = math.cos(al), math.sin(al)
        rx = 0.0115 if c > 0 else 0.0185
        ry = 0.0315 if s > 0 else 0.029
        a = rx * c; b = ry * s
        if s < 0:                                   # lobe narrower toward the bottom
            a *= 1 - 0.28 * (-s) ** 2
        return a - 0.002, b
    def height(rho, al):
        s = math.sin(al); c = math.cos(al)
        rim = 1.0 - _smooth01(-0.55, -0.85, s) * 1.0   # no rolled rim on the lobe
        front = _smooth01(0.3, 0.8, c)                  # the front edge (attached) has no rim
        h = 0.0
        h += rim * (1 - front) * (0.0048 * math.exp(-((rho - 0.93) / 0.07) ** 2) - 0.0015 * math.exp(-((rho - 0.78) / 0.06) ** 2))
        h += (1 - front) * 0.0028 * math.exp(-((rho - 0.6) / 0.09) ** 2) * rim
        h -= 0.0045 * math.exp(-(rho / 0.38) ** 2)                 # concha bowl
        h += 0.002 * math.exp(-((rho - 0.5) / 0.12) ** 2) * _smooth01(0.6, 0.95, c) * (1 - _smooth01(0.2, 0.6, abs(s)))   # tragus
        h += 0.0018 * (1 - rim)                                        # fleshy lobe
        return h + 0.0012 * (1 - front) * rho ** 2                      # rim stands off the head toward the back
    rhos = (0.0, 0.32, 0.55, 0.72, 0.86, 1.0)
    verts, faces, uvs = [], [], []
    ring_idx = []
    for k, rho in enumerate(rhos):
        if rho == 0.0:
            verts.append(E + Nv * height(0.0, 0.0)); ring_idx.append([0] * NAe); continue
        row = []
        for i in range(NAe):
            al = 2 * math.pi * i / NAe
            a, b = outline(al)
            verts.append(E + A * (a * rho) + B * (b * rho) + Nv * height(rho, al)); row.append(len(verts) - 1)
        ring_idx.append(row)
    # back shell: outline -> buried centre
    back = []
    for rho, dn in ((0.78, -0.0035), (0.4, -0.0085)):
        row = []
        for i in range(NAe):
            al = 2 * math.pi * i / NAe
            a, b = outline(al)
            verts.append(E + A * (a * rho) + B * (b * rho) + Nv * (dn + 0.0015 * _smooth01(-0.3, -0.9, math.sin(al)))); row.append(len(verts) - 1)
        back.append(row)
    verts.append(E - Nv * 0.012); bc = len(verts) - 1
    uv = lambda rho, i: (0.5 + 0.45 * rho * math.cos(2 * math.pi * i / NAe), 0.5 + 0.45 * rho * math.sin(2 * math.pi * i / NAe))
    for i in range(NAe):
        i2 = (i + 1) % NAe
        faces.append((0, ring_idx[1][i], ring_idx[1][i2])); uvs.append(((0.5, 0.5), uv(rhos[1], i), uv(rhos[1], i + 1)))
        for k in range(1, len(rhos) - 1):
            faces.append((ring_idx[k][i], ring_idx[k + 1][i], ring_idx[k + 1][i2], ring_idx[k][i2]))
            uvs.append((uv(rhos[k], i), uv(rhos[k + 1], i), uv(rhos[k + 1], i + 1), uv(rhos[k], i + 1)))
        o = ring_idx[-1]
        faces.append((o[i], back[0][i], back[0][i2], o[i2])); uvs.append((uv(1, i), uv(0.8, i), uv(0.8, i + 1), uv(1, i + 1)))
        faces.append((back[0][i], back[1][i], back[1][i2], back[0][i2])); uvs.append((uv(0.8, i), uv(0.4, i), uv(0.4, i + 1), uv(0.8, i + 1)))
        faces.append((back[1][i], bc, back[1][i2])); uvs.append((uv(0.4, i), (0.5, 0.5), uv(0.4, i + 1)))
    return build(verts, faces, uvs, m, "ear", True)


def pl_torso_skin_tex(S=512, seed=1200):
    """bare chest / belly seen through the open shirt. u: -80..+80 deg across the front (0.5 = sternum), v: z 0.95 -> 1.56"""
    u, v = _grid(S)
    x = (u - 0.5) * 2 * 0.16
    z = 0.95 + v * 0.61
    ax = np.abs(x)
    G = lambda a, b: np.exp(-a * a - b * b)
    n1 = fnoise(S, 30, 30, seed); n2 = fnoise(S, 1.5, 1.5, seed + 1)
    h = np.zeros((S, S), np.float32)
    h += 1.0 * G((ax - 0.068) / 0.05, (z - 1.335) / 0.045)                       # pectorals
    h -= 0.8 * G((ax - 0.07) / 0.045, (z - 1.285) / 0.01)                        # under the pecs
    h -= 0.5 * G(x / 0.006, 0) * _smooth01(1.22, 1.26, z) * _smooth01(1.47, 1.42, z)   # sternum
    h -= 0.45 * G(x / 0.004, 0) * _smooth01(1.0, 1.03, z) * _smooth01(1.25, 1.21, z)   # linea alba
    for zz in (1.205, 1.14, 1.075):
        h -= 0.3 * G(x / 0.05, (z - zz) / 0.005) * (ax > 0.004)
    h -= 1.2 * G(x / 0.0055, (z - 1.0) / 0.0065)                                 # navel
    h += 0.35 * G((ax - 0.07) / 0.012, (z - 1.5) / 0.008)                       # collar bones
    rgb = np.empty((S, S, 3), np.float32); rgb[:] = (0.74, 0.51, 0.39)
    rgb *= (1 + 0.04 * n1 + 0.02 * n2 + 0.05 * np.clip(h, -1, 1))[..., None]
    hair_w = (0.8 * G(x / 0.045, (z - 1.37) / 0.05) + 0.7 * G(x / 0.009, 0) * _smooth01(1.08, 1.0, z) * _smooth01(0.95, 0.97, z) +
              0.5 * G(x / 0.02, (z - 1.25) / 0.04))
    hd = np.clip(fnoise(S, 0.7, 1.4, seed + 2) * 0.5 + 0.05, 0, 1) * np.clip(hair_w, 0, 1) * 0.7
    rgb = rgb * (1 - 0.4 * hd[..., None]) + np.array((0.2, 0.14, 0.1)) * 0.4 * hd[..., None]
    nav = G(x / 0.004, (z - 1.0) / 0.0045)
    rgb = rgb * (1 - 0.5 * nav[..., None]) + np.array((0.3, 0.18, 0.14)) * 0.5 * nav[..., None]
    rgb *= (1 - 0.1 * _smooth01(1.03, 0.96, z))[..., None]          # waistband shadow
    return rgb, h * 3 + 0.4 * n2 + 1.5 * hd


def pl_shirt_tex(S=1024, seed=1001):
    """open shirt body: u = angle from the front centre / 2pi (+X side = 0.25), v hem 0 -> collar 1"""
    rgb, h = cloth_tex2(S, (0.92, 0.9, 0.86), seed, wrinkle=1.3)
    u, v = _grid(S)
    du = lambda c: np.abs(((u - c + 0.5) % 1) - 0.5)
    seams = sum(np.exp(-(du(c) / 0.0028) ** 2) for c in (0.25, 0.75))
    yoke = np.exp(-((v - 0.86) / 0.004) ** 2) * (du(0.5) < 0.2)
    hem = np.exp(-((v - 0.035) / 0.004) ** 2)
    pk = du(0.105)                                         # chest pocket on the wearer's left
    pocket = ((np.exp(-((pk - 0.032) / 0.0025) ** 2) * ((v > 0.62) & (v < 0.74))) + np.exp(-((v - 0.62) / 0.004) ** 2) * (pk < 0.032) +
              np.exp(-((v - 0.735) / 0.003) ** 2) * (pk < 0.032))
    dk = np.clip(0.15 * seams + 0.12 * yoke + 0.12 * hem + 0.12 * pocket, 0, 0.5)
    rgb = rgb * (1 - dk[..., None])
    # sweat / salt rings, sand and grime toward the hem, a few small tears
    salt = np.clip(fnoise(S, 30, 30, seed + 5) - 0.6, 0, 1)
    ring = np.exp(-((salt - 0.25) / 0.06) ** 2) * (salt > 0)
    grime = np.clip(fnoise(S, 40, 25, seed + 6) * 0.5 + 0.3, 0, 1) * _smooth01(0.35, 0.0, v)
    pits = np.exp(-((du(0.25) / 0.05) ** 2 + ((v - 0.74) / 0.06) ** 2)) + np.exp(-((du(0.75) / 0.05) ** 2 + ((v - 0.74) / 0.06) ** 2))
    rgb = rgb * (1 - 0.1 * ring[..., None]) * (1 - 0.18 * grime[..., None])
    rgb = rgb * (1 - 0.1 * pits[..., None]) + np.array((0.8, 0.72, 0.5)) * 0.1 * pits[..., None]
    rng = np.random.default_rng(seed)
    tears = np.zeros((S, S), np.float32)
    for _ in range(5):
        cu, cv = rng.uniform(0.15, 0.85), rng.uniform(0.04, 0.3)
        tears = np.maximum(tears, np.exp(-((du(cu) / 0.006) ** 2 + ((v - cv) / 0.012) ** 2)))
    rgb = rgb * (1 - 0.55 * _smooth01(0.4, 0.8, tears)[..., None])
    return rgb, h - 3 * (seams + yoke + hem + pocket) - 2 * tears


def pl_trouser_tex(S=1024, seed=1003, legs=True):
    """faded blue-grey canvas trousers. legs: v top 0 -> roll 1 (knee ~0.68), u 0.25 = front"""
    base = (0.33, 0.37, 0.43)
    rgb, h = cloth_tex2(S, base, seed, twill=True, wrinkle=1.4)
    u, v = _grid(S)
    du = lambda c: np.abs(((u - c + 0.5) % 1) - 0.5)
    seams = sum(np.exp(-(du(c) / 0.003) ** 2) for c in ((0.0, 0.5) if legs else (0.0, 0.5, 0.25)))
    rgb = rgb * (1 - 0.18 * np.clip(seams, 0, 1))[..., None]
    fade = np.clip(fnoise(S, 60, 90, seed + 2) * 0.5 + 0.5, 0, 1)
    rgb = rgb * (1 - 0.18 * fade[..., None]) + np.array((0.5, 0.52, 0.53)) * 0.18 * fade[..., None]
    salt = np.clip(fnoise(S, 40, 40, seed + 3) - 1.3, 0, 1)
    rgb = rgb * (1 - 0.25 * salt[..., None]) + np.array((0.7, 0.72, 0.7)) * 0.25 * salt[..., None]
    if legs:
        knee = np.exp(-((du(0.25) / 0.12) ** 2 + ((v - 0.68) / 0.09) ** 2))
        sand = np.clip(fnoise(S, 6, 6, seed + 4) * 0.4 + 0.6, 0, 1) * (0.7 * knee + 0.5 * _smooth01(0.8, 1.0, v))
        rgb = rgb * (1 - 0.45 * sand[..., None]) + np.array((0.56, 0.5, 0.4)) * 0.45 * sand[..., None]
        rip = np.exp(-((du(0.27) / 0.02) ** 2 + ((v - 0.66) / 0.012) ** 2))
        rgb = rgb * (1 - 0.6 * _smooth01(0.4, 0.8, rip)[..., None]) + np.array((0.62, 0.45, 0.34)) * 0.6 * _smooth01(0.4, 0.8, rip)[..., None]
        h = h - 2 * rip
    return rgb, h - 2 * seams


def pl_orient(o, ref_fn):
    """flip an open mesh whose faces mostly point toward ref_fn(face centre)"""
    me = o.data
    bad = sum(1 for p in me.polygons if p.normal.dot(p.center - ref_fn(p.center)) < 0)
    if bad > len(me.polygons) / 2:
        for p in me.polygons:
            p.flip()
        me.update()
    return o


def pl_open_ring(row, a0, a1, n, zfn=None):
    z, yc, rx, f, b, ex = row
    e = 2.0 / ex
    pts = []
    for k in range(n + 1):
        a = a0 + (a1 - a0) * k / n
        s, c = math.sin(a), math.cos(a)
        x = rx * math.copysign(abs(s) ** e, s)
        y = yc + (f if c > 0 else b) * math.copysign(abs(c) ** e, c)
        pts.append(Vector((x, y, z + (zfn(a) if zfn else 0.0))))
    return pts


def m_player():
    reset()
    # ---- materials (shirt* is tinted per player in game -> light and neutral)
    shirtm = tex_mat("shirt", *pl_shirt_tex(), 0.9, 1.4, double=True)
    srgb, sh = cloth_tex2(512, (0.92, 0.9, 0.86), 1002, wrinkle=1.3)
    u5, v5 = _grid(512)
    roll = np.exp(-((((v5 * 3) % 1.0) - 0.5) / 0.05) ** 2)          # fold lines of the rolled sleeve
    shirt_s = tex_mat("shirt_sleeve", srgb * (1 - 0.12 * roll)[..., None], sh - 2 * roll, 0.9, 1.4)
    trous = tex_mat("trousers", *pl_trouser_tex(1024, 1003, False), 0.92, 1.6)
    trous_leg = tex_mat("trousers_leg", *pl_trouser_tex(1024, 1004, True), 0.92, 1.6)
    rr, rh = cloth_tex2(256, (0.44, 0.47, 0.52), 1005, twill=True, wrinkle=0.8)
    rollm = tex_mat("trousers_roll", rr * (1 - 0.15 * np.exp(-((((_grid(256)[1] * 2) % 1.0) - 0.5) / 0.08) ** 2))[..., None], rh, 0.92, 1.2)
    n1 = fnoise(512, 30, 30, 1010); n2 = fnoise(512, 2, 2, 1011)
    skin = tex_mat("skin", np.array((0.72, 0.49, 0.37), np.float32) * (1 + 0.05 * n1 + 0.025 * n2)[..., None], n2, 0.6, 0.12)
    tsk = tex_mat("skin_torso", *pl_torso_skin_tex(), 0.6, 0.6)
    hr = fnoise(512, 0.7, 26, 1020); hb = fnoise(512, 5, 40, 1021)
    hair_rgb = np.array((0.14, 0.095, 0.065), np.float32) * (1 + 0.28 * np.tanh(hr) + 0.12 * hb)[..., None]
    sunb = np.clip(hb - 0.6, 0, 1) * 0.45
    hair_rgb = hair_rgb * (1 - sunb[..., None]) + np.array((0.32, 0.22, 0.14)) * sunb[..., None]
    hairm = tex_mat("hair", hair_rgb, hr + 0.5 * hb, 0.7, 2.2)
    eyem = tex_mat("eye", pl_eye_tex(), None, 0.08, 0)
    button = plain("button", (0.82, 0.78, 0.7), 0.35)
    cord = ROPE()

    def interp_rows(rows, z):
        R = np.array(rows)
        return [float(np.interp(z, R[:, 0], R[:, k])) for k in range(1, R.shape[1])]

    # ================================================================ TORSO (pivot 0,0,0.9)
    parts = []
    # rows: z, yc, rx, front, back, exponent; the shirt hangs open and untucked down to the hips
    shirt_rows = [(0.862, 0.006, 0.187, 0.119, 0.127, 2.5), (0.92, 0.004, 0.181, 0.114, 0.121, 2.5), (0.98, 0.004, 0.176, 0.109, 0.115, 2.5),
                  (1.06, 0.006, 0.166, 0.108, 0.106, 2.5), (1.15, 0.008, 0.164, 0.114, 0.104, 2.5), (1.25, 0.01, 0.171, 0.121, 0.106, 2.5),
                  (1.33, 0.01, 0.177, 0.122, 0.106, 2.5), (1.4, 0.006, 0.185, 0.11, 0.1, 2.5), (1.438, 0.0, 0.186, 0.094, 0.09, 2.5),
                  (1.468, -0.003, 0.158, 0.08, 0.08, 2.5), (1.494, -0.004, 0.112, 0.07, 0.072, 2.5), (1.515, -0.006, 0.078, 0.066, 0.068, 2.5),
                  (1.53, -0.007, 0.07, 0.062, 0.064, 2.5)]
    GZ = [0.862, 0.95, 1.05, 1.15, 1.25, 1.33, 1.4, 1.45, 1.49, 1.53]
    GX = [0.074, 0.066, 0.06, 0.054, 0.05, 0.048, 0.048, 0.047, 0.042, 0.038]
    gap = lambda z, sx: float(np.interp(z, GZ, GX)) * (1.08 if sx > 0 else 0.93)
    NS = 30
    rings = []
    for k, row in enumerate(shirt_rows):
        z, yc, rx, f, b, ex = row
        aL = math.asin(min(0.99, (gap(z, 1) / rx) ** (ex / 2)))
        aR = math.asin(min(0.99, (gap(z, -1) / rx) ** (ex / 2)))
        zfn = (lambda a: 0.011 * math.sin(5 * a + 1.0) + 0.006 * math.sin(11 * a + 2.0) - 0.004) if k == 0 else None
        rings.append((pl_open_ring(row, aL, 2 * math.pi - aR, NS, zfn), aL, 2 * math.pi - aR))
    sv, sf, su = [], [], []
    zr0, zr1 = shirt_rows[0][0], shirt_rows[-1][0]
    for k, (pts, a0, a1) in enumerate(rings):
        for i, p in enumerate(pts):
            # the open panels hang a little proud of the chest near their edges
            sv.append(p)
    for k in range(len(rings) - 1):
        for i in range(NS):
            a = k * (NS + 1) + i; b = (k + 1) * (NS + 1) + i
            sf.append((a, a + 1, b + 1, b))
            uu = lambda kk, ii: (rings[kk][1] + (rings[kk][2] - rings[kk][1]) * ii / NS) / (2 * math.pi)
            vv = lambda kk: (shirt_rows[kk][0] - zr0) / (zr1 - zr0) * 0.999
            su.append(((uu(k, i), vv(k)), (uu(k, i + 1), vv(k)), (uu(k + 1, i + 1), vv(k + 1)), (uu(k + 1, i), vv(k + 1))))
    sht = build(sv, sf, su, shirtm, "shirt_t", True)
    parts.append(sht)
    # button / buttonhole bands along both open edges (give the fabric an edge thickness)
    for sx in (1, -1):
        bring = []
        for k, (pts, a0, a1) in enumerate(rings):
            e = pts[0] if sx > 0 else pts[-1]
            q = pts[1] if sx > 0 else pts[-2]
            zc = shirt_rows[k][0]
            t_in = (q - e); t_in.z = 0; t_in.normalize()
            n_out = Vector((e.x, e.y - shirt_rows[k][1], 0)).normalized()
            w0, th = 0.022, 0.0026
            bring.append([e - n_out * th, e + n_out * th, e + t_in * w0 + n_out * th * 1.2, e + t_in * w0 - n_out * th * 0.5])
        parts.append(loft_rings(bring, shirtm, "placket", True, True, True, True,
                                uv_fn=lambda jj, ii: (0.02 + 0.01 * ii, (shirt_rows[jj][0] - zr0) / (zr1 - zr0))))
        if sx < 0:      # buttons on the wearer's right panel (one lost)
            for zb in (1.38, 1.27, 1.05, 0.94):
                k = float(np.interp(zb, [r[0] for r in shirt_rows], range(len(shirt_rows))))
                k0 = int(k); a = k - k0
                p = bring[k0][1].lerp(bring[k0 + 1][1], a) * 0.5 + bring[k0][2].lerp(bring[k0 + 1][2], a) * 0.5
                nrm = Vector((p.x, p.y, 0)).normalized()
                b_ = ellipsoid(0.0062, (0, 0, 0), (1, 1, 0.35), button, 8, 3, "button")
                orient(b_, p + nrm * 0.0012, (0, 0, 1), tuple(nrm))
                parts.append(b_)
    # spread camp collar lying open on the shoulders
    def shirt_pt(z, x, out=0.004):
        yc, rx, f, b, ex = interp_rows(shirt_rows, z)
        k = max(0.0, 1 - (abs(x) / rx) ** 2.5) ** (1 / 2.5)
        return Vector((x, yc + f * k + out, z))
    for sx in (-1, 1):
        g = lambda z: gap(z, sx)
        pts = [shirt_pt(1.395, sx * (g(1.395) + 0.006), 0.004), shirt_pt(1.44, sx * (g(1.44) + 0.013), 0.005),
               shirt_pt(1.478, sx * (g(1.478) + 0.02), 0.006),
               Vector((sx * 0.088, 0.03, 1.508)), Vector((sx * 0.079, -0.05, 1.53)), Vector((sx * 0.0, -0.077, 1.537)),
               Vector((-sx * 0.016, -0.0765, 1.537))]
        wd = (0.008, 0.017, 0.022, 0.015, 0.008, 0.009, 0.009)
        th = (0.0025, 0.003, 0.003, 0.006, 0.016, 0.016, 0.016)
        parts.append(sweep([(p.x, p.y, p.z, w0, t0, t0, 2.0) for p, w0, t0 in zip(pts, wd, th)], 6, shirtm, "collar", seg=2, up=(0, 0, 1)))
    # bare chest and belly in the opening (front patch only)
    crow = [(0.95, 0.003, 0.15, 0.094, 0.0), (1.05, 0.005, 0.15, 0.094, 0.0), (1.15, 0.007, 0.148, 0.1, 0.0), (1.25, 0.009, 0.155, 0.108, 0.0),
            (1.33, 0.009, 0.16, 0.109, 0.0), (1.4, 0.005, 0.166, 0.097, 0.0), (1.45, 0.0, 0.15, 0.08, 0.0), (1.5, -0.005, 0.1, 0.066, 0.0),
            (1.56, -0.01, 0.058, 0.055, 0.0)]
    AW = math.radians(80)
    crings = []
    for (z, yc, rx, f, _) in crow:
        crings.append(pl_open_ring((z, yc, rx, f, f, 2.4), -AW, AW, 12))
    parts.append(pl_orient(loft_rings(crings, tsk, "chest", False, False, True, False,
                                      uv_fn=lambda jj, ii: (ii / 12.0, (crow[jj][0] - 0.95) / 0.61)), lambda c: Vector((0, 0, c.z))))
    # trousers: hips / seat down to the crotch, waistband, rope belt with a knot
    sh_rows = [(0.79, 0.0, 0.1, 0.06, 0.07), (0.84, 0.0, 0.158, 0.094, 0.11), (0.9, 0.0, 0.171, 0.1, 0.116),
               (0.96, 0.0, 0.166, 0.099, 0.108), (1.0, 0.002, 0.16, 0.1, 0.104), (1.012, 0.002, 0.155, 0.096, 0.1)]
    parts.append(sweep([(0, yc, z, rx, f, b, 2.3) for (z, yc, rx, f, b) in sh_rows], 24, trous, "trousers_t", seg=2, up=(0, 1, 0), vscale=2.0))
    belt = []
    for k in range(25):
        a = 2 * math.pi * k / 24
        s, c = math.sin(a), math.cos(a)
        belt.append((0.164 * math.copysign(abs(s) ** 0.87, s), 0.002 + (0.104 if c > 0 else 0.108) * math.copysign(abs(c) ** 0.87, c), 0.985 + 0.004 * math.sin(a * 2 + 0.5)))
    parts.append(sweep([(q[0], q[1], q[2], 0.0045, 0.0045, 0.0045) for q in belt], 5, cord, "belt", seg=1, up=(0, 0, 1)))
    kn = Vector((0.022, 0.108, 0.985))
    parts.append(ellipsoid(0.009, kn, (1.2, 0.8, 1.0), cord, 8, 5, "knot"))
    for (dx, L) in ((-0.004, 0.11), (0.01, 0.085)):
        a0 = kn + Vector((dx, 0.004, -0.004))
        parts.append(sweep([(a0.x, a0.y, a0.z, 0.004, 0.004, 0.004), (a0.x + dx * 0.5, a0.y + 0.006, a0.z - L * 0.5, 0.004, 0.004, 0.004),
                            (a0.x + dx, a0.y + 0.004, a0.z - L, 0.0035, 0.0035, 0.0035)], 5, cord, "belt_end", seg=2, up=(0, 1, 0)))
    part("torso", parts, (0, 0, 0.9))

    # ================================================================ HEAD (pivot 0,0,1.5)
    part("head", pl_build_head(skin, hairm, eyem), (0, 0, 1.5))

    # ================================================================ ARMS (pivot +-0.235, 0, 1.45)
    for sx, nm in ((1, "arm_l"), (-1, "arm_r")):
        parts = []
        X = lambda x: sx * x
        # sleeve rolled up above the elbow
        sl = [(X(0.158), -0.004, 1.418, 0.04, 0.05, 0.05), (X(0.198), -0.004, 1.405, 0.052, 0.058, 0.056), (X(0.226), -0.005, 1.358, 0.057, 0.059, 0.057),
              (X(0.24), -0.006, 1.3, 0.058, 0.06, 0.057), (X(0.246), -0.007, 1.235, 0.058, 0.06, 0.057)]
        parts.append(pl_orient(sweep(sl, 16, shirt_s, "sleeve", seg=2, up=(0, 1, 0), cap1=False), lambda c: Vector((X(0.235), 0.0, min(c.z, 1.40)))))
        cuff = [(X(0.246), -0.007, 1.252, 0.0605, 0.0625, 0.0595), (X(0.2465), -0.007, 1.236, 0.0625, 0.0645, 0.0615),
                (X(0.247), -0.007, 1.22, 0.0615, 0.0635, 0.0605), (X(0.247), -0.007, 1.208, 0.058, 0.06, 0.057)]
        parts.append(sweep(cuff, 16, shirt_s, "cuff", seg=1, up=(0, 1, 0), vscale=8.0))
        arm = [(X(0.236), -0.006, 1.3, 0.05, 0.052, 0.049), (X(0.246), -0.006, 1.235, 0.047, 0.05, 0.045),
               (X(0.25), -0.01, 1.18, 0.041, 0.043, 0.041), (X(0.252), -0.012, 1.14, 0.04, 0.038, 0.044), (X(0.254), -0.004, 1.085, 0.046, 0.045, 0.041),
               (X(0.256), 0.004, 1.0, 0.036, 0.036, 0.032), (X(0.258), 0.013, 0.925, 0.023, 0.029, 0.027), (X(0.258), 0.017, 0.888, 0.018, 0.026, 0.024),
               (X(0.258), 0.018, 0.872, 0.0175, 0.028, 0.026)]
        parts.append(pl_orient(sweep(arm, 12, skin, "armskin", seg=2, up=(0, 1, 0), cap0=False), lambda c: Vector((X(0.252), 0.0, c.z))))
        palm = [(X(0.258), 0.018, 0.885, 0.0165, 0.026, 0.024), (X(0.2585), 0.02, 0.862, 0.0175, 0.038, 0.033), (X(0.2585), 0.02, 0.832, 0.0165, 0.042, 0.037),
                (X(0.258), 0.02, 0.808, 0.0145, 0.042, 0.037), (X(0.257), 0.02, 0.797, 0.011, 0.037, 0.033)]
        def palm_shape(t, j, pts):
            return [((x * (1.25 if x * (-1) > 0 else 0.85)), z) for (x, z) in pts]
        parts.append(sweep(palm, 10, skin, "palm", seg=2, up=(0, 1, 0), ring_fn=palm_shape))
        for (yo, L, r0) in ((0.047, 0.074, 0.0088), (0.027, 0.082, 0.0092), (0.007, 0.077, 0.0088), (-0.012, 0.062, 0.0078)):
            p = Vector((X(0.2575), yo, 0.808))
            pts = [p.copy()]
            th = math.radians(8)
            for (fr, dth) in ((0.45, 18), (0.3, 22), (0.25, 14)):
                th += math.radians(dth)
                p = p + Vector((-sx * math.sin(th) * 0.9, 0.0, -math.cos(th))) * L * fr
                pts.append(p.copy())
            rr = [r0, r0 * 0.93, r0 * 0.85, r0 * 0.72]
            parts.append(sweep([(q.x, q.y, q.z, w0, w0 * 0.95, w0 * 0.95) for q, w0 in zip(pts, rr)], 6, skin, "finger", seg=1, up=(0, 1, 0)))
        tb = Vector((X(0.252), 0.042, 0.868))
        t1 = tb + Vector((-sx * 0.012, 0.018, -0.024)); t2 = t1 + Vector((-sx * 0.01, 0.012, -0.025)); t3 = t2 + Vector((-sx * 0.006, 0.004, -0.02))
        parts.append(sweep([(q.x, q.y, q.z, w0, w0, w0) for q, w0 in zip((tb, t1, t2, t3), (0.012, 0.0105, 0.0095, 0.0078))], 6, skin, "thumb", seg=1, up=(0, 1, 0)))
        if sx > 0:      # braided cord bracelet
            br_ = []
            for k in range(13):
                a = 2 * math.pi * k / 12
                br_.append((X(0.258) + math.cos(a) * 0.0205, 0.0165 + math.sin(a) * 0.029, 0.9 + 0.003 * math.sin(a * 2)))
            parts.append(sweep([(q[0], q[1], q[2], 0.0028, 0.0028, 0.0028) for q in br_], 4, cord, "bracelet", seg=1, up=(0, 0, 1)))
        part(nm, parts, (sx * 0.235, 0, 1.45))

    # ================================================================ LEGS (pivot +-0.095, 0, 0.9)
    for sx, nm in ((1, "leg_l"), (-1, "leg_r")):
        parts = []
        X = lambda x: sx * x
        tl = [(X(0.088), 0.0, 0.93, 0.082, 0.09, 0.098), (X(0.096), 0.0, 0.84, 0.09, 0.093, 0.102), (X(0.1), 0.002, 0.72, 0.082, 0.085, 0.088),
              (X(0.1), 0.006, 0.6, 0.072, 0.075, 0.074), (X(0.098), 0.008, 0.5, 0.065, 0.07, 0.064), (X(0.096), 0.004, 0.42, 0.062, 0.064, 0.066),
              (X(0.095), 0.0, 0.345, 0.063, 0.062, 0.07), (X(0.095), 0.0, 0.315, 0.062, 0.061, 0.068)]
        ax_ = lambda c: Vector((X(0.095), 0.0, c.z))
        parts.append(pl_orient(sweep(tl, 18, trous_leg, "trouserleg", seg=2, up=(0, 1, 0), vscale=0.999, vnorm=True, cap0=False, cap1=False), ax_))
        # rolled cuff: two fat turns of the lighter inside of the cloth
        rl = [(X(0.095), 0.0, 0.335, 0.064, 0.063, 0.07), (X(0.095), 0.0, 0.324, 0.068, 0.067, 0.074), (X(0.095), 0.0, 0.312, 0.066, 0.065, 0.072),
              (X(0.095), 0.0, 0.3, 0.068, 0.067, 0.074), (X(0.095), 0.0, 0.288, 0.064, 0.063, 0.07), (X(0.095), 0.0, 0.283, 0.051, 0.045, 0.063)]
        parts.append(pl_orient(sweep(rl, 18, rollm, "roll", seg=1, up=(0, 1, 0), vscale=6.0, cap0=False, cap1=False), ax_))
        leg = [(X(0.095), 0.0, 0.33, 0.05, 0.042, 0.062), (X(0.094), -0.004, 0.26, 0.043, 0.036, 0.052),
               (X(0.094), -0.002, 0.17, 0.032, 0.03, 0.036), (X(0.095), 0.0, 0.105, 0.027, 0.027, 0.03), (X(0.095), 0.0, 0.07, 0.031, 0.03, 0.033),
               (X(0.095), 0.0, 0.05, 0.03, 0.03, 0.03)]
        parts.append(pl_orient(sweep(leg, 12, skin, "legskin", seg=2, up=(0, 1, 0), cap0=False), ax_))
        foot = [(X(0.095), -0.064, 0.028, 0.018, 0.018, 0.02), (X(0.095), -0.05, 0.033, 0.029, 0.032, 0.03), (X(0.095), -0.01, 0.039, 0.033, 0.034, 0.035),
                (X(0.097), 0.04, 0.031, 0.038, 0.03, 0.027), (X(0.1), 0.1, 0.018, 0.044, 0.018, 0.016), (X(0.1), 0.14, 0.012, 0.045, 0.012, 0.0095),
                (X(0.1), 0.158, 0.011, 0.043, 0.01, 0.009)]
        parts.append(sweep(foot, 12, skin, "foot", seg=2, up=(0, 0, 1)))
        for k, (dx, ln, r) in enumerate(((-0.026, 0.038, 0.0115), (-0.006, 0.032, 0.0085), (0.009, 0.029, 0.008), (0.022, 0.025, 0.0075), (0.033, 0.02, 0.0068))):
            b0 = Vector((X(0.1) + sx * dx, 0.15 - k * 0.004, 0.0105))
            b1 = b0 + Vector((sx * dx * 0.12, ln, -0.004))
            parts.append(sweep([(b0.x, b0.y, b0.z, r, r * 0.85, r * 0.8), (b1.x, b1.y, b1.z, r * 0.95, r * 0.8, r * 0.7)], 6, skin, "toe", seg=1, up=(0, 0, 1)))
        part(nm, parts, (sx * 0.095, 0, 0.9))
    export("player")

BUILDERS = [m_goat, m_snake, m_crab, m_seagull, m_boar, m_player]
