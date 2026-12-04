"""Raft / base-building pieces rebuilt as castaway carpentry: individual weathered planks with
gaps and nails, debarked poles with rope lashings, layered dried-palm thatch, patched canvas
sails with bolt ropes and sheets, a carved ship wheel, clinker-planked hulls and mortared
fieldstone. Same export names, extents, origins and orientation as the base builders.
Exports: floor, wall, wall_window, wall_door, railing, stairs, roof, sail, big_sail, helm,
anchor, plank_hull, hull_bow, hull_stern, outrigger, door_panel, stone_floor, stone_wall,
stone_wall_window, stone_wall_door."""
import sys, runpy, math, random
L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
globals().update({k: v for k, v in L.items() if not k.startswith("__")})
import bpy, bmesh
from mathutils import Vector, Matrix, Euler
import numpy as np

# ================================================================ tileable textures

def fnoise(S, sx, sy, seed):
    """Tileable gaussian-filtered noise, unit variance; sx/sy = feature size (px) along u/v."""
    rng = np.random.default_rng(seed)
    w = rng.standard_normal((S, S))
    fy = np.fft.fftfreq(S)[:, None]; fx = np.fft.fftfreq(S)[None, :]
    filt = np.exp(-((fx * sx) ** 2 + (fy * sy) ** 2) * (math.pi ** 2) * 0.5)
    n = np.real(np.fft.ifft2(np.fft.fft2(w) * filt))
    return ((n - n.mean()) / (n.std() + 1e-9)).astype(np.float32)

def _uvgrid(S):
    v, u = np.mgrid[0:S, 0:S].astype(np.float32)
    return u / S, v / S

def tex_mat(name, rgb, height=None, rough=0.8, bump=1.0, metal=0.0, double=False):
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
    m.use_backface_culling = not double
    return m

_MC = {}
def _cached(key, fn):
    m = _MC.get(key)
    try:
        if m is not None and m.name in bpy.data.materials and bpy.data.materials[m.name] == m:
            return m
    except ReferenceError:
        pass
    m = fn(); _MC[key] = m
    return m

def _lerp(a, b, t):
    return a + (b - a) * t

def wood_tex(S, base, seed, weather=0.35, rings=11.0, knots=2, cracks=4):
    """Sawn/split plank: grain runs along u. Weathered silver-grey toward the surface."""
    rng = np.random.default_rng(seed)
    u, v = _uvgrid(S)
    fib = fnoise(S, 90, 1.6, seed)
    warp = fnoise(S, 260, 60, seed + 1)
    big = fnoise(S, 140, 140, seed + 2)
    ring = np.sin((v * rings + warp * 0.35 + 0.08 * fnoise(S, 60, 10, seed + 3)) * 2 * math.pi) * 0.5 + 0.5
    lines = ring ** 7
    h = 0.35 * fib - 0.8 * lines
    val = 0.86 + 0.06 * fib - 0.22 * lines + 0.05 * big
    # knots (wrap-around distances so the texture still tiles)
    for _ in range(knots):
        cu, cv = rng.random(), rng.random()
        du = np.minimum(abs(u - cu), 1 - abs(u - cu)); dv = np.minimum(abs(v - cv), 1 - abs(v - cv))
        d = np.sqrt((du / 2.4) ** 2 + dv ** 2) * S
        k = np.exp(-(d / 7.0) ** 2)
        val -= 0.45 * k; h -= 1.5 * k
        swirl = np.exp(-(d / 22.0) ** 2) * (np.sin(d * 0.7) * 0.5 + 0.5)
        val -= 0.08 * swirl
    # drying checks / cracks along the grain
    for _ in range(cracks):
        cv = rng.random(); cu = rng.random(); ln = rng.uniform(0.15, 0.45)
        du = (u - cu) % 1.0
        on = (du < ln) * np.sin(np.clip(du / ln, 0, 1) * math.pi)
        dv = np.minimum(abs(v - cv), 1 - abs(v - cv)) * S
        c = np.exp(-(dv / 0.9) ** 2) * on
        val -= 0.45 * c; h -= 2.5 * c
    val = np.clip(val, 0.2, 1.2)
    col = np.stack([val * base[i] for i in range(3)], -1)
    lum = col.mean(-1, keepdims=True)
    grey = np.concatenate([lum * 1.05, lum * 1.03, lum * 1.0], -1) + 0.05
    wmask = np.clip(weather + 0.25 * big, 0, 1)[..., None]
    col = _lerp(col, grey, wmask)
    return col.astype(np.float32), h

def WOODP(i=0):
    """Plank wood: four tones of weathered, salvaged planking."""
    tones = [(0.60, 0.44, 0.28), (0.52, 0.38, 0.24), (0.66, 0.52, 0.36), (0.47, 0.36, 0.25), (0.58, 0.50, 0.40)]
    weat = [0.30, 0.22, 0.42, 0.30, 0.6]
    i = i % len(tones)
    def mk():
        rgb, h = wood_tex(512, tones[i], 400 + i * 7, weat[i], rings=9 + i * 1.5)
        return tex_mat("plank%d" % i, rgb, h, 0.85, 1.6)
    return _cached("plank%d" % i, mk)

def BEAM():
    def mk():
        rgb, h = wood_tex(512, (0.36, 0.25, 0.16), 470, 0.18, rings=7, knots=3, cracks=6)
        return tex_mat("beam", rgb, h, 0.85, 1.8)
    return _cached("beam", mk)

def bark_tex(S, base, seed, peeled=0.0):
    u, v = _uvgrid(S)
    fur = fnoise(S, 60, 5, seed)
    ridges = np.abs(fnoise(S, 40, 9, seed + 1))
    big = fnoise(S, 160, 120, seed + 2)
    h = -ridges * 1.0 + 0.3 * fur
    val = 0.78 + 0.1 * fur - 0.32 * np.clip(1.0 - ridges * 1.6, 0, 1) ** 2 + 0.06 * big
    col = np.stack([val * base[i] for i in range(3)], -1)
    if peeled > 0:   # patches of pale bare wood where the bark came off
        pm = np.clip((fnoise(S, 320, 22, seed + 3) - (1.0 - peeled * 2)) * 2.5, 0, 1)[..., None]
        fib = fnoise(S, 80, 1.5, seed + 4)
        bare = np.stack([(0.82 + 0.06 * fib) * c for c in (0.78, 0.66, 0.5)], -1)
        col = _lerp(col, bare, pm)
        h = h * (1 - pm[..., 0]) + 0.3 * fib * pm[..., 0]
    return col.astype(np.float32), h

def POLE():
    """Debarked, sun-bleached pole with a few remaining bark strips."""
    def mk():
        rgb, h = bark_tex(512, (0.50, 0.40, 0.30), 480, peeled=0.65)
        return tex_mat("pole", rgb, h, 0.9, 2.0)
    return _cached("pole", mk)

def LOGB():
    def mk():
        rgb, h = bark_tex(512, (0.42, 0.33, 0.24), 481, peeled=0.18)
        return tex_mat("logbark", rgb, h, 0.95, 2.4)
    return _cached("logbark", mk)

def rope_tex(S, base, seed):
    u, v = _uvgrid(S)
    s = (u * 12 + v * 3) % 1.0
    strand = np.sin(s * math.pi) ** 0.6
    fib = fnoise(S, 10, 2, seed)
    h = strand + 0.15 * fib
    val = 0.55 + 0.45 * strand + 0.06 * fib
    return np.stack([val * base[i] for i in range(3)], -1).astype(np.float32), h

def ROPEB(dark=False):
    key = "ropeb%d" % dark
    def mk():
        c = (0.62, 0.52, 0.36) if dark else (0.78, 0.67, 0.47)
        rgb, h = rope_tex(256, c, 490 + dark)
        return tex_mat(key, rgb, h, 0.95, 2.0)
    return _cached(key, mk)

def canvas_tex(S, base, seed, stain=0.5):
    u, v = _uvgrid(S)
    x = np.arange(S)[None, :]; y = np.arange(S)[:, None]
    weave = (((x // 2) + (y // 2)) % 2).astype(np.float32)
    thr = fnoise(S, 1.0, 30, seed) * 0.5 + fnoise(S, 30, 1.0, seed + 1) * 0.5
    big = fnoise(S, 120, 120, seed + 2); st = fnoise(S, 140, 140, seed + 3)
    val = 0.88 + 0.05 * weave + 0.04 * thr + 0.04 * big
    col = np.stack([val * base[i] for i in range(3)], -1)
    drip = fnoise(S, 40, 160, seed + 4)
    smask = np.clip((st * 0.6 + drip * 0.6 - 1.1) * 0.8, 0, 1)[..., None] * stain
    col = _lerp(col, col * np.array([0.72, 0.62, 0.48]), smask)
    h = weave * 0.6 + thr * 0.4
    return col.astype(np.float32), h

def CANVAS(i=0):
    tones = [(0.86, 0.82, 0.72), (0.74, 0.64, 0.48), (0.52, 0.56, 0.56), (0.66, 0.60, 0.50), (0.80, 0.74, 0.60)]
    i = i % len(tones)
    def mk():
        rgb, h = canvas_tex(512, tones[i], 500 + i, stain=0.7 if i == 0 else 0.4)
        return tex_mat("canvas%d" % i, rgb, h, 0.92, 1.0, double=True)
    return _cached("canvas%d" % i, mk)

def thatch_tex(S, base, seed):
    """Dried palm leaflet: u along blade, v across. Fibre streaks, midrib, frayed darker tip."""
    u, v = _uvgrid(S)
    fib = fnoise(S, 70, 1.2, seed)
    big = fnoise(S, 200, 40, seed + 1)
    rib = np.exp(-((v - 0.5) / 0.03) ** 2)
    edge = np.clip(np.abs(v - 0.5) * 2, 0, 1) ** 3
    val = 0.85 + 0.1 * fib + 0.08 * big + 0.12 * rib - 0.2 * edge
    tip = np.clip((u - 0.6) / 0.4, 0, 1)
    col = np.stack([val * base[i] for i in range(3)], -1)
    col = _lerp(col, col * np.array([0.62, 0.52, 0.42]), tip[..., None] * 0.7)
    h = fib * 0.5 + rib * 0.8
    return col.astype(np.float32), h

def THATCH(i=0):
    tones = [(0.66, 0.54, 0.32), (0.56, 0.45, 0.26), (0.60, 0.55, 0.32), (0.48, 0.38, 0.22)]
    i = i % len(tones)
    def mk():
        rgb, h = thatch_tex(256, tones[i], 520 + i)
        return tex_mat("thatch%d" % i, rgb, h, 0.9, 1.2, double=True)
    return _cached("thatch%d" % i, mk)

def stone_tex(S, base, seed, lichen=0.3):
    u, v = _uvgrid(S)
    n1 = fnoise(S, 90, 90, seed); n2 = fnoise(S, 22, 22, seed + 1); n3 = fnoise(S, 5, 5, seed + 2)
    pits = np.clip(-fnoise(S, 3, 3, seed + 3) - 1.6, 0, 3)
    val = 0.82 + 0.08 * n1 + 0.06 * n2 + 0.04 * n3 - 0.25 * pits
    col = np.stack([val * base[i] for i in range(3)], -1)
    lm = np.clip((fnoise(S, 30, 30, seed + 4) - (1.6 - lichen * 1.5)) * 1.5, 0, 1)[..., None]
    col = _lerp(col, np.array([0.72, 0.72, 0.62]) * val[..., None], lm * 0.7)
    h = 0.4 * n1 + 0.5 * n2 + 0.3 * n3 - 1.2 * pits
    return col.astype(np.float32), h

def STONEB(i=0):
    tones = [(0.55, 0.53, 0.49), (0.47, 0.45, 0.42), (0.62, 0.58, 0.51), (0.52, 0.47, 0.40)]
    i = i % len(tones)
    def mk():
        rgb, h = stone_tex(512, tones[i], 540 + i, 0.25 + 0.15 * i)
        return tex_mat("stoneb%d" % i, rgb, h, 0.9, 2.2)
    return _cached("stoneb%d" % i, mk)

def MORTARB():
    def mk():
        S = 256
        n = fnoise(S, 2, 2, 560); n2 = fnoise(S, 30, 30, 561)
        val = 0.86 + 0.04 * n + 0.05 * n2
        rgb = np.stack([val * c for c in (0.50, 0.47, 0.42)], -1).astype(np.float32)
        return tex_mat("mortarb", rgb, n * 0.6 + n2 * 0.4, 0.97, 0.5)
    return _cached("mortarb", mk)

def NAIL():
    # fixed seed: FLAT() seeds from hash(name), which Python randomises per process
    return _cached("nail", lambda: mat("nailhead", "flat", (0.22, 0.2, 0.19), 0.45, 0.75, seed=77))

def TAR():
    """Pitch-blackened hull planking."""
    def mk():
        rgb, h = wood_tex(512, (0.24, 0.17, 0.11), 570, 0.12, rings=8, knots=1, cracks=3)
        return tex_mat("tarwood", rgb, h, 0.6, 1.6)
    return _cached("tarwood", mk)

# ================================================================ geometry helpers

def mk_mesh(verts, faces, uvs, m, name, smooth=False, recalc=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    uvl = me.uv_layers.new(name="UVMap").data
    for poly in me.polygons:
        for li in poly.loop_indices:
            uvl[li].uv = uvs[me.loops[li].vertex_index]
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    if m is not None:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = smooth
    if recalc:
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me); bm.free()
    return o

def _frames(P, closed=False):
    n = len(P)
    T = []
    for i in range(n):
        if closed:
            d = P[(i + 1) % n] - P[i - 1]
        else:
            d = P[min(i + 1, n - 1)] - P[max(i - 1, 0)]
        T.append(d.normalized())
    up = Vector((0, 0, 1)) if abs(T[0].z) < 0.9 else Vector((1, 0, 0))
    a = T[0].cross(up).normalized()
    F = []
    for i in range(n):
        a = (a - T[i] * a.dot(T[i])).normalized()
        F.append((a.copy(), T[i].cross(a).normalized(), T[i]))
    return F

def sweep(pts, r, m, verts=8, name="sweep", taper=None, closed=False, caps=True,
          us=1.0, vs=1.0, smooth=True, prof=None):
    """Sweep a circle (or prof(k)->(x,y) unit profile) along pts. UV: u along length (metres*us),
    v around (0..vs). Bark/rope/grain textures run along u."""
    P = [Vector(p) for p in pts]
    n = len(P)
    F = _frames(P, closed)
    vs_, uv_, fs = [], [], []
    s = 0.0
    nn = n + 1 if closed else n
    for i in range(nn):
        ii = i % n
        if i > 0:
            s += (P[ii] - P[i - 1]).length
        a, b, t = F[ii]
        rr = r * (taper(i / (nn - 1)) if taper else 1.0)
        for k in range(verts + 1):
            ang = 2 * math.pi * k / verts
            if prof:
                px, py = prof(k % verts)
            else:
                px, py = math.cos(ang), math.sin(ang)
            vs_.append(P[ii] + (a * px + b * py) * rr)
            uv_.append((s * us, k / verts * vs))
    R = verts + 1
    for i in range(nn - 1):
        for k in range(verts):
            fs.append((i * R + k, i * R + k + 1, (i + 1) * R + k + 1, (i + 1) * R + k))
    if caps and not closed:
        for end in (0, nn - 1):
            base = len(vs_)
            for k in range(verts):
                vs_.append(vs_[end * R + k]); uv_.append((0.5 + 0.5 * math.cos(2 * math.pi * k / verts) * 0.1, 0.5 + 0.5 * math.sin(2 * math.pi * k / verts) * 0.1))
            fs.append(tuple(range(base, base + verts)))
    # Orient every face explicitly. Both caps used to share one winding and are separate vertex
    # islands, so recalc_face_normals left one cap facing inward: with back-face culling (Godot)
    # one end of every pole/rope rendered as an open hole.
    nside = nn - 1
    def _newell(idx):
        nx = ny = nz = 0.0
        for q in range(len(idx)):
            a_, b_ = vs_[idx[q]], vs_[idx[(q + 1) % len(idx)]]
            nx += (a_.y - b_.y) * (a_.z + b_.z); ny += (a_.z - b_.z) * (a_.x + b_.x); nz += (a_.x - b_.x) * (a_.y + b_.y)
        return Vector((nx, ny, nz))
    best, best_a = None, -1.0
    for i in range(nside):
        f = fs[i * verts + verts // 2]
        a_ = _newell(f).length
        if a_ > best_a: best, best_a = i, a_
    if best is not None and best_a > 0:
        f = fs[best * verts + verts // 2]
        ctr = sum((vs_[q] for q in f), Vector()) / 4
        axis_pt = (P[best % n] + P[(best + 1) % n]) / 2
        if _newell(f).dot(ctr - axis_pt) < 0:
            fs[:nside * verts] = [tuple(reversed(f_)) for f_ in fs[:nside * verts]]
    if caps and not closed:
        for ci, want in ((len(fs) - 2, -F[0][2]), (len(fs) - 1, F[(nn - 1) % n][2])):
            if _newell(fs[ci]).dot(want) < 0:
                fs[ci] = tuple(reversed(fs[ci]))
    o = mk_mesh(vs_, fs, uv_, m, name, smooth, recalc=False)
    if caps and not closed:
        for p in o.data.polygons:
            if len(p.vertices) > 4:
                p.use_smooth = False
    return o

def pole(p0, p1, r, m, rnd=None, verts=10, bend=0.0, wob=0.0, taper=(1.0, 0.85), seg=8, name="pole", us=1.2):
    """Slightly irregular round pole between two points."""
    p0 = Vector(p0); p1 = Vector(p1)
    d = p1 - p0
    side = d.cross(Vector((0, 0, 1)) if abs(d.normalized().z) < 0.9 else Vector((1, 0, 0))).normalized()
    side2 = d.normalized().cross(side)
    rnd = rnd or random.Random(1)
    ph = rnd.uniform(0, 6.28)
    pts = []
    for i in range(seg + 1):
        t = i / seg
        off = side * (math.sin(t * math.pi) * bend) + (side * math.sin(t * 7 + ph) + side2 * math.cos(t * 5 + ph)) * wob * (0.0 if i in (0, seg) else 1.0)
        pts.append(p0 + d * t + off)
    t0, t1 = taper
    return sweep(pts, r, m, verts, name, taper=lambda t: t0 + (t1 - t0) * t, us=us, vs=1.0)

def wrap(c, axis, r, turns, m, pitch=0.024, thick=0.011, seg=9, name="lash"):
    """Helical rope lashing around an axis through c."""
    c = Vector(c); axis = Vector(axis).normalized()
    up = Vector((0, 0, 1)) if abs(axis.z) < 0.9 else Vector((1, 0, 0))
    a = axis.cross(up).normalized(); b = axis.cross(a)
    n = int(turns * seg)
    pts = []
    for i in range(n + 1):
        t = i / seg * 2 * math.pi
        hh = (i / n - 0.5) * pitch * turns
        pts.append(c + (a * math.cos(t) + b * math.sin(t)) * (r + thick) + axis * hh)
    return sweep(pts, thick, m, 5, name, us=30.0, vs=0.35)

def loop(c, axis, ra, rb, m, thick=0.011, seg=14, name="loop", rot=0.0):
    """Closed elliptical rope loop around `axis` (ra along a, rb along b)."""
    c = Vector(c); axis = Vector(axis).normalized()
    up = Vector((0, 0, 1)) if abs(axis.z) < 0.9 else Vector((1, 0, 0))
    a = axis.cross(up).normalized(); b = axis.cross(a)
    if rot:
        q = Matrix.Rotation(rot, 3, axis)
        a = q @ a; b = q @ b
    pts = [c + a * math.cos(2 * math.pi * i / seg) * ra + b * math.sin(2 * math.pi * i / seg) * rb for i in range(seg)]
    return sweep(pts, thick, m, 5, name, closed=True, us=30.0, vs=0.35)

def _uv_board(o, su=0.45, sv=0.9):
    """Grain along the longest local axis (u), across the faces (v)."""
    me = o.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    uvl = me.uv_layers.active.data
    xs = [v.co for v in me.vertices]
    dims = [max(c[i] for c in xs) - min(c[i] for c in xs) for i in range(3)]
    la = max(range(3), key=lambda i: dims[i])
    oth = [i for i in range(3) if i != la]
    k = sum(v.co.x * 3.1 + v.co.y * 7.3 + v.co.z * 11.7 for v in me.vertices[:8])
    off = random.Random(int(abs(k) * 1000) % 100003).random() * 3   # per-object, order independent
    for poly in me.polygons:
        n = poly.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if ax == la:      # end grain
                uvl[li].uv = (co[oth[0]] * 2 + off, co[oth[1]] * 2)
            else:
                w = co[oth[0]] if ax != oth[0] else co[oth[1]]
                uvl[li].uv = (co[la] * su + off, w * sv + off * 0.37)

def board(size, loc, rot=(0, 0, 0), m=None, bevel=0.008, rnd=None, jit=0.003, name="board"):
    o = box(size, loc, rot, m, bevel, name)
    if rnd is not None and jit > 0:
        for v in o.data.vertices:
            v.co += Vector((rnd.uniform(-jit, jit), rnd.uniform(-jit, jit), rnd.uniform(-jit, jit)))
    _uv_board(o)
    return o

def beam(p0, p1, w, h, m, up=(0, 0, 1), bevel=0.01, rnd=None, jit=0.003, name="beam", ext=0.0):
    """Squared timber from p0 to p1 (width w across, height h along `up`)."""
    p0 = Vector(p0); p1 = Vector(p1)
    d = (p1 - p0); L = d.length + 2 * ext; d.normalize()
    upv = Vector(up); upv = (upv - d * upv.dot(d)).normalized()
    x = d.cross(upv).normalized()
    R = Matrix((x, d, upv)).transposed()
    return board((w, L, h), (p0 + p1) / 2, R.to_euler(), m, bevel, rnd, jit, name)

def nail(loc, axis="z", r=0.0075):
    rot = {"z": (0, 0, 0), "y": (math.pi / 2, 0, 0), "x": (0, math.pi / 2, 0)}[axis]
    return cyl(r, 0.006, loc, rot, NAIL(), 6, False, "nail")

def tris_now():
    t = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for o in bpy.context.scene.objects:
        if o.type == "MESH":
            me = o.evaluated_get(dg).to_mesh()
            me.calc_loop_triangles(); t += len(me.loop_triangles)
            o.evaluated_get(dg).to_mesh_clear()
    return t

def finish(name, origin=None):
    print("TRIS", name, tris_now())
    everything_joined(name, origin)
    export(name)

def spans(x0, x1, rnd, wmin=0.2, wmax=0.32):
    """Split [x0,x1] into random plank widths that fill it exactly."""
    n = max(1, round((x1 - x0) / ((wmin + wmax) / 2)))
    ws = [rnd.uniform(wmin, wmax) for _ in range(n)]
    k = (x1 - x0) / sum(ws)
    out = []; x = x0
    for w in ws:
        out.append((x, x + w * k)); x += w * k
    return out

# ================================================================ FLOOR

def m_floor():
    reset(); rnd = random.Random(3001)
    for x in (-0.9, 0.0, 0.9):   # joists (squared timbers) underneath
        beam((x, -1.0, -0.12), (x, 1.0, -0.12), 0.12, 0.15, BEAM(), rnd=rnd, jit=0.004, bevel=0.012)
    y = -1.0; i = 0
    while y < 0.99:
        w = rnd.uniform(0.17, 0.27)
        if y + w > 1.0 - 0.1: w = 1.0 - y
        cy = y + w / 2
        ln = 2.0 - rnd.uniform(0.0, 0.03)
        board((ln, w - 0.012, 0.045), (rnd.uniform(-0.01, 0.01), cy, -0.0235), (0, 0, rnd.uniform(-0.006, 0.006)),
              m=WOODP(rnd.randrange(5)), bevel=0.007, rnd=rnd, jit=0.002)
        for x in (-0.9, 0.0, 0.9):
            for q in (-1, 1):
                nail((x + rnd.uniform(-0.02, 0.02), cy + q * w * 0.25, 0.0015))
        y += w; i += 1
    finish("floor")

# ================================================================ TIMBER WALLS

PY, PT = -0.05, 0.04          # plank centre-y and thickness (front face at y=-0.07)

PX = 0.945                    # corner-post centre: posts reach just past x=+-1 so two walls in a row close up

def _wall_frame(rnd, rails, posts=True):
    for sx in (-1, 1):
        pole((sx * PX, 0.0, 0.0), (sx * PX, 0.0, 3.0), 0.064, POLE(), rnd, verts=10, wob=0.002, taper=(1.0, 0.97), seg=6)
    for z in (0.06, 2.94):
        beam((-0.9, 0.02, z), (0.9, 0.02, z), 0.1, 0.12, BEAM(), up=(0, 0, 1), rnd=rnd, jit=0.004)
    for (xa, xb, z) in rails:   # horizontal battens behind the planks
        beam((xa, -0.005, z), (xb, -0.005, z), 0.05, 0.1, BEAM(), rnd=rnd, jit=0.003)
    # lashings where plates meet the posts
    for sx in (-1, 1):
        for z in (0.07, 2.93):
            wrap((sx * PX, 0, z), (0, 0, 1), 0.064, 4, ROPEB(), pitch=0.026)

def _joint_strips(xs, y, z0, z1):
    """Battens behind the plank joints (board-and-batten): the joints stay visibly open from the
    front but show a shadowed strip instead of daylight from inside the hut."""
    for x in xs:
        box((0.042, 0.012, z1 - z0), (x, y, (z0 + z1) / 2), m=BEAM(), bevel=0, name="jstrip")

def _planks(rnd, x0, x1, z0, z1, nails_z, wmin=0.18, wmax=0.3, ends=(False, False)):
    sp = spans(x0, x1, rnd, wmin, wmax)
    # interior joints, plus the region edges named in `ends` (an edge that butts onto an opening or a
    # neighbouring region); each edge gets one strip only, never two coincident ones (z-fighting)
    js = [b for (a, b) in sp[:-1]] + [x for x, e in zip((x0, x1), ends) if e]
    _joint_strips(js, PY + PT / 2 + 0.0055, z0 + 0.01, min(z1 - 0.005, 2.9))
    for (a, b) in sp:
        g = rnd.uniform(0.004, 0.007)
        top = z1 - rnd.uniform(0.0, 0.025) if z1 > 2.9 else z1
        cx = (a + b) / 2
        board((b - a - g, PT, top - z0), (cx, PY + rnd.uniform(-0.003, 0.003), (z0 + top) / 2),
              (0, rnd.uniform(-0.0015, 0.0015), 0), WOODP(rnd.randrange(5)), 0.007, rnd, 0.0008)
        for z in nails_z:
            if z0 + 0.03 < z < top - 0.03:
                for q in (-1, 1):
                    if b - a > 0.12 or q == 1:
                        nail((cx + q * (b - a) * 0.22 + rnd.uniform(-0.01, 0.01), PY - PT / 2 - 0.0015, z + rnd.uniform(-0.015, 0.015)), "y")

def m_wall():
    reset(); rnd = random.Random(3101)
    _wall_frame(rnd, [(-0.88, 0.88, 1.0), (-0.88, 0.88, 2.0)])
    _planks(rnd, -0.9, 0.9, 0.02, 2.98, (0.06, 1.0, 2.0, 2.94))
    # diagonal brace behind the planks (stops racking)
    beam((-0.8, -0.005, 0.16), (0.8, -0.005, 0.93), 0.05, 0.09, BEAM(), up=(0, -1, 0), rnd=rnd)
    finish("wall")

def m_wall_window():
    reset(); rnd = random.Random(3102)
    _wall_frame(rnd, [(-0.88, 0.88, 0.7), (-0.88, -0.56, 2.0), (0.56, 0.88, 2.0)])
    nz = (0.06, 0.7, 2.0, 2.94)
    _planks(rnd, -0.9, -0.53, 0.02, 2.98, nz, ends=(False, True))
    _planks(rnd, 0.53, 0.9, 0.02, 2.98, nz, ends=(True, False))
    _planks(rnd, -0.53, 0.53, 0.02, 1.05, nz, 0.2, 0.28)
    _planks(rnd, -0.53, 0.53, 2.23, 2.98, nz, 0.2, 0.28)
    # window frame: protruding sill, jambs, lintel
    board((1.22, 0.15, 0.05), (0, -0.025, 1.075), m=BEAM(), bevel=0.01, rnd=rnd)
    for sx in (-1, 1):
        board((0.06, 0.12, 1.08), (sx * 0.535, -0.03, 1.64), m=BEAM(), bevel=0.008, rnd=rnd)
        nail((sx * 0.535, -0.0915, 1.2), "y"); nail((sx * 0.535, -0.0915, 2.05), "y")
    board((1.2, 0.13, 0.08), (0, -0.03, 2.19), m=BEAM(), bevel=0.01, rnd=rnd)
    # rolled-up palm-mat blind tucked under the lintel, tied with two cords
    roll = sweep([(-0.48, -0.03, 2.105), (0.48, -0.03, 2.105)], 0.042, THATCH(1), 12, "blind", us=1.0, vs=1.0)
    for x in (-0.3, 0.3):
        loop((x, -0.03, 2.115), (1, 0, 0), 0.05, 0.05, ROPEB(True), 0.008, 12)
    finish("wall_window")

def m_wall_door():
    reset(); rnd = random.Random(3103)
    _wall_frame(rnd, [(-0.88, -0.6, 1.0), (-0.88, -0.6, 2.0), (0.6, 0.88, 1.0), (0.6, 0.88, 2.0)])
    nz = (0.06, 1.0, 2.0, 2.94)
    _planks(rnd, -0.9, -0.6, 0.02, 2.98, nz, 0.12, 0.2, ends=(False, True))
    _planks(rnd, 0.6, 0.9, 0.02, 2.98, nz, 0.12, 0.2, ends=(True, False))
    _planks(rnd, -0.6, 0.6, 2.26, 2.98, (2.94,), 0.2, 0.3)
    # hewn door posts + lintel. The lintel's underside sits at z=2.2 so the 2.22 m door panel tucks
    # behind it (as in the base piece); at 2.3 it left an 8 cm see-through gap over the closed door.
    for sx in (-1, 1):
        board((0.1, 0.15, 2.2), (sx * 0.55, -0.01, 1.1), m=BEAM(), bevel=0.012, rnd=rnd, jit=0.004)
        wrap((sx * 0.55, -0.01, 2.1), (0, 0, 1), 0.085, 3, ROPEB(), pitch=0.026)
    board((1.26, 0.15, 0.11), (0, -0.01, 2.255), m=BEAM(), bevel=0.012, rnd=rnd, jit=0.004)
    for sx in (-1, 1):
        nail((sx * 0.55, -0.0865, 2.26), "y")
    finish("wall_door")

# ================================================================ DOOR PANEL (hinge at x=-0.55)

def m_door_panel():
    reset(); rnd = random.Random(3110)
    sp = spans(-0.55, 0.55, rnd, 0.24, 0.3)
    _joint_strips([b for (a, b) in sp[:-1]], 0.0285, 0.06, 2.16)
    for (a, b) in sp:
        g = rnd.uniform(0.003, 0.006)
        top = 2.22 - rnd.uniform(0, 0.02)
        board((b - a - g, 0.045, top - 0.02), ((a + b) / 2, 0, (0.02 + top) / 2), m=WOODP(rnd.randrange(5)), bevel=0.007, rnd=rnd, jit=0.001)
    # ledges and brace on the inside (+Y): Z-pattern, brace rises away from the hinge
    for z in (0.36, 1.86):
        board((1.02, 0.04, 0.13), (0.0, 0.0425, z), m=BEAM(), bevel=0.008, rnd=rnd)
    beam((-0.42, 0.0425, 0.44), (0.42, 0.0425, 1.78), 0.11, 0.04, BEAM(), up=(0, 1, 0), rnd=rnd)
    # clenched nail heads on the outside face
    for (a, b) in sp:
        cx = (a + b) / 2
        for z in (0.33, 0.39, 1.83, 1.89):
            nail((cx + rnd.uniform(-0.05, 0.05), -0.024, z), "y", 0.0065)
    # rope hinges: loops through the hinge edge at the ledges
    for z in (0.36, 1.86):
        loop((-0.515, 0.012, z), (0, 0, 1), 0.034, 0.058, ROPEB(True), 0.011, 12)
        loop((-0.515, 0.012, z + 0.035), (0, 0, 1), 0.034, 0.058, ROPEB(True), 0.011, 12, rot=0.2)
    # carved pull handle outside + latch bar inside
    pts = [(0.38, -0.024, 0.92), (0.38, -0.07, 0.96), (0.38, -0.075, 1.1), (0.38, -0.07, 1.24), (0.38, -0.024, 1.28)]
    sweep(pts, 0.016, POLE(), 8, "handle", us=2)
    for z in (0.95, 1.25):
        wrap((0.38, -0.03, z), (0, 0, 1), 0.016, 2, ROPEB(True), pitch=0.02, thick=0.006)
    pts = [(0.38, 0.022, 0.95), (0.38, 0.06, 0.98), (0.38, 0.066, 1.1), (0.38, 0.06, 1.22), (0.38, 0.022, 1.25)]
    sweep(pts, 0.015, POLE(), 8, "handle2", us=2)
    finish("door_panel", (0, 0, 0))

# ================================================================ RAILING

def m_railing():
    reset(); rnd = random.Random(3120)
    xs = (-0.95, 0.0, 0.95)
    for x in xs:
        pole((x, 0, 0.0), (x, 0, 1.03), 0.052, POLE(), rnd, verts=10, wob=0.004, taper=(1.0, 0.9), seg=5)
    # top rail rests in saddle notches on the post tops, lashed down
    pole((-1.0, 0, 1.05), (1.0, 0, 1.05), 0.042, POLE(), rnd, verts=10, bend=0.006, wob=0.003, taper=(1.0, 0.85), seg=10)
    for x in xs:
        for k in (-1, 0, 1):
            loop((x + k * 0.02, 0, 1.025), (math.cos(k * 0.4), math.sin(k * 0.4), 0), 0.053, 0.072, ROPEB(), 0.0095, 14)
        wrap((x, 0, 0.93), (0, 0, 1), 0.05, 3, ROPEB(), pitch=0.024)
    # sagging rope mid-rail, turned once around each post
    pts = []
    for i in range(41):
        t = i / 40
        x = -1.0 + 2.0 * t
        local = min(abs(x - p) for p in xs)
        sag = 0.06 * (1 - (local / 0.475) ** 2) if local < 0.475 else 0
        pts.append((x, 0.0, 0.55 - sag))
    sweep(pts, 0.016, ROPEB(), 6, "midrope", us=20, vs=0.35)
    for x in xs:
        wrap((x, 0, 0.55), (0, 0, 1), 0.052, 2, ROPEB(), pitch=0.034, thick=0.016)
    finish("railing")

# ================================================================ STAIRS

def m_stairs():
    reset(); rnd = random.Random(3130)
    n = 8
    Ls = math.hypot(2.0, LEVEL); ang = math.atan2(LEVEL, 2.0)
    for x in (-0.78, 0.78):
        board((0.08, Ls, 0.25), (x, 0, LEVEL / 2), (ang, 0, 0), m=BEAM(), bevel=0.012, rnd=rnd, jit=0.004)
    for i in range(n):
        y = -0.9 + (i + 0.5) * (1.8 / n)
        z = (i + 1) * (LEVEL / n) - 0.05
        # tread = two boards with a gap, overhanging the stringers a little
        for q in (-1, 1):
            board((1.5 + rnd.uniform(-0.03, 0.0), 0.142, 0.05), (rnd.uniform(-0.01, 0.01), y + q * 0.077, z + 0.01),
                  (0, 0, rnd.uniform(-0.01, 0.01)), WOODP(rnd.randrange(5)), 0.007, rnd)
            for x in (-0.78, 0.78):
                nail((x + rnd.uniform(-0.01, 0.01), y + q * 0.077, z + 0.0365))
        # cleats nailed inside the stringers carry each tread
        for sx in (-1, 1):
            board((0.05, 0.26, 0.07), (sx * 0.715, y, z - 0.05), m=BEAM(), bevel=0.006, rnd=rnd)
            nail((sx * 0.6895, y - 0.07, z - 0.05), "x", 0.006); nail((sx * 0.6895, y + 0.07, z - 0.05), "x", 0.006)
    # rope-lashed spreader pole under the stairs keeps the stringers apart
    pole((-0.84, 0.15, 1.725), (0.84, 0.15, 1.725), 0.035, POLE(), rnd, verts=8, seg=4)
    for sx in (-1, 1):
        wrap((sx * 0.7, 0.15, 1.725), (1, 0, 0), 0.035, 3, ROPEB(), pitch=0.024, thick=0.009)
    finish("stairs")

# ================================================================ THATCHED ROOF

def _thatch_row(rnd, y0, length, z_root, z_tip, x0, x1, m, spacing, width, name):
    """One course of dried palm leaflets: roots along y0, tips hanging toward -Y (downslope)."""
    vs, uv, fs = [], [], []
    x = x0
    while x < x1:
        w = width * rnd.uniform(0.75, 1.2)
        L = length * rnd.uniform(0.86, 1.08)
        yaw = rnd.uniform(-0.14, 0.14)
        cx = x + rnd.uniform(-0.01, 0.01)
        dz = rnd.uniform(-0.008, 0.008)
        segs = 3
        base = len(vs)
        for s in range(segs + 1):
            t = s / segs
            hw = w * 0.5 * (1.0 - 0.75 * t ** 1.6)
            yy = y0 - L * t
            xx = cx + math.sin(yaw) * L * t
            zz = z_root + (z_tip - z_root) * (t ** 0.8) + dz + 0.012 * math.sin(t * math.pi)
            curl = 0.008 * rnd.uniform(-1, 1)
            for side in (-1, 1):
                vs.append((min(max(xx + side * hw * math.cos(yaw), -1.05), 1.05), max(yy - side * hw * math.sin(yaw), -1.07), zz + side * curl))
                uv.append((t, 0.5 + side * 0.5))
        for s in range(segs):
            a = base + s * 2
            fs.append((a, a + 1, a + 3, a + 2))
        x += spacing * rnd.uniform(0.8, 1.2)
    return mk_mesh(vs, fs, uv, m, name, True, recalc=False)

def m_roof():
    reset(); rnd = random.Random(3140)
    # rafters underneath and thin laths across
    for x in (-0.9, 0.9):
        pole((x, -1.04, -0.06), (x, 1.04, -0.06), 0.06, POLE(), rnd, verts=10, wob=0.004, seg=6, taper=(1.0, 0.9))
    rows = 7
    pitch = 2.0 / rows
    ys = [1.04 - i * pitch for i in range(rows)]
    for y in ys:
        pole((-1.04, y - 0.04, 0.012), (1.04, y - 0.04, 0.012), 0.014, POLE(), rnd, verts=6, seg=4)
    for x in (-0.9, 0.9):
        for y in ys:
            loop((x, y - 0.04, -0.02), (0, 1, 0), 0.03, 0.06, ROPEB(True), 0.006, 10)
    # courses from the bottom of the slope upward so each upper course overlaps the one below
    for i, y in enumerate(reversed(ys)):
        L = pitch + 0.2
        top_course = (i == rows - 1)
        for layer in range(3):
            _thatch_row(rnd, y + 0.02 - layer * 0.025, L - layer * 0.04, 0.026 + layer * 0.01, 0.075 + layer * 0.014,
                        -1.06, 1.06, THATCH(rnd.randrange(4)), 0.03, 0.08, "thatch")
    # binding pole across the ridge end of the top course
    pole((-1.03, 0.98, 0.07), (1.03, 0.98, 0.07), 0.028, POLE(), rnd, verts=8, seg=6)
    for x in (-0.6, 0.0, 0.6):
        loop((x, 0.98, 0.02), (1, 0, 0), 0.06, 0.035, ROPEB(True), 0.007, 10)
    finish("roof")

# ================================================================ SAILS

def _sail_surface(W, H, z0, y0, belly, rnd):
    ph = rnd.uniform(0, 6.28)
    def S(u, v):
        inset = 0.035 * math.sin(math.pi * v)          # leeches pulled in under tension
        x = (u - 0.5) * W
        x = x - math.copysign(inset, x) * (abs(x) / (W / 2)) ** 3
        bel = belly * math.sin(math.pi * v) ** 0.9 * (0.45 + 0.55 * math.sin(math.pi * u))
        # tension wrinkles running diagonally out of the four corners
        cw = (max(0, 1 - 3 * min(u, 1 - u)) * max(0, 1 - 3 * min(v, 1 - v)))
        wr = 0.018 * cw * math.sin((u * (1 if (u < 0.5) == (v < 0.5) else -1) + v) * 26 + ph)
        wr += 0.006 * math.sin(u * 11 + v * 7 + ph) * math.sin(math.pi * v)
        return Vector((x, y0 + bel + wr, z0 + v * H))
    return S

def _grid_sheet(S, u0, u1, v0, v1, nu, nv, m, name, off=0.0, thick=0.012, uvs=1.0, uvo=(0.0, 0.0)):
    vs, uv, fs = [], [], []
    for j in range(nv + 1):
        for i in range(nu + 1):
            u = u0 + (u1 - u0) * i / nu; v = v0 + (v1 - v0) * j / nv
            p = S(u, v)
            if off:
                du = S(min(u + 0.01, 1), v) - S(max(u - 0.01, 0), v)
                dv = S(u, min(v + 0.01, 1)) - S(u, max(v - 0.01, 0))
                nrm = du.cross(dv).normalized()
                if nrm.y < 0: nrm = -nrm
                p = p + nrm * off
            vs.append(p); uv.append((p.x * uvs + uvo[0], p.z * uvs + uvo[1]))
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            fs.append((a, a + 1, a + nu + 2, a + nu + 1))
    o = mk_mesh(vs, fs, uv, m, name, True, recalc=False)
    if thick > 0:
        sol = o.modifiers.new("sol", "SOLIDIFY"); sol.thickness = thick; sol.offset = 0.0
    return o

def _surface_line(S, pts_uv, r, m, off=0.0, name="seam", verts=5, us=30.0):
    pts = []
    for (u, v) in pts_uv:
        p = S(u, v)
        if off:
            p = p + Vector((0, off, 0))
        pts.append(p)
    return sweep(pts, r, m, verts, name, us=us, vs=0.35)

def _sail(W, H, z0, y0, belly, rnd, nu=14, nv=16, patches=(), seams=3, bolt=True):
    S = _sail_surface(W, H, z0, y0, belly, rnd)
    _grid_sheet(S, 0, 1, 0, 1, nu, nv, CANVAS(0), "sail", thick=0.012, uvs=0.37, uvo=(rnd.random(), rnd.random()))
    # sewn-on repair patches (offset to the belly side)
    for (u0, u1, v0, v1, ci) in patches:
        _grid_sheet(S, u0, u1, v0, v1, 4, 4, CANVAS(ci), "patch", off=0.009, thick=0.004)
        # stitched border
        border = [(u0, v0), (u1, v0), (u1, v1), (u0, v1), (u0, v0)]
        dense = []
        for k in range(4):
            a, b = border[k], border[k + 1]
            for t in range(6):
                dense.append((a[0] + (b[0] - a[0]) * t / 6, a[1] + (b[1] - a[1]) * t / 6))
        dense.append(border[0])
        pts = []
        for (u, v) in dense:
            pts.append((u, v))
        o = _surface_line(S, pts, 0.0035, ROPEB(True), 0.0, "stitch", 4, 80)
        for vv in o.data.vertices:
            vv.co.y += 0.013
    # vertical cloth-panel seams (raised double stitching, both faces)
    for k in range(1, seams + 1):
        u = k / (seams + 1) + rnd.uniform(-0.02, 0.02)
        _surface_line(S, [(u, j / 16) for j in range(17)], 0.0075, CANVAS(4), 0.0, "seam", 5)
    if bolt:   # bolt rope sewn along both free edges
        for u in (0.0, 1.0):
            _surface_line(S, [(u, j / 16) for j in range(17)], 0.012, ROPEB(), 0.0, "bolt", 6)
    return S

def _yard(x0, x1, y, z, r, rnd, lacing=0, m=None):
    pole((x0, y, z), (x1, y, z), r, m or POLE(), rnd, verts=10, bend=0.01, wob=0.003, taper=(0.85, 0.8), seg=10)
    if lacing:
        n = lacing
        for i in range(n):
            x = x0 + 0.1 + (x1 - x0 - 0.2) * (i + 0.5) / n
            loop((x, y, z - 0.015), (1, 0, 0.35), r + 0.012, r + 0.03, ROPEB(), 0.007, 10)

def _parrel(c, r, m):
    for ax in ((1, 0, 1), (1, 0, -1)):
        for k in range(2):
            loop((c[0] + (k - 0.5) * 0.015, c[1], c[2]), ax, r[0], r[1], m, 0.01, 14)

def m_sail():
    reset(); rnd = random.Random(3200)
    # mast step: two crossed timbers with wedges, spiked to the deck
    beam((-0.4, 0, 0.07), (0.4, 0, 0.07), 0.2, 0.14, BEAM(), rnd=rnd, jit=0.005, bevel=0.015)
    beam((0, -0.4, 0.21), (0, 0.4, 0.21), 0.2, 0.14, BEAM(), rnd=rnd, jit=0.005, bevel=0.015)
    for a in range(4):
        ang = a * math.pi / 2 + math.pi / 4
        d = Vector((math.cos(ang), math.sin(ang), 0))
        o = box((0.07, 0.05, 0.12), (d.x * 0.115, d.y * 0.115, 0.33), (0, 0, ang + math.pi / 2), BEAM(), 0.005, "wedge")
        for v in o.data.vertices:
            if v.co.z < 0: v.co.y *= 0.3
        _uv_board(o)
    for x in (-0.34, 0.34):
        nail((x, 0.05, 0.1415)); nail((x, -0.05, 0.1415))
    for y in (-0.34, 0.34):
        nail((0.05, y, 0.2815)); nail((-0.05, y, 0.2815))
    # mast: peeled log, tapering
    pole((0, 0, 0.0), (0, 0, 5.02), 0.085, POLE(), rnd, verts=12, bend=0.02, wob=0.004, taper=(1.0, 0.68), seg=14, us=0.8)
    wrap((0, 0, 0.36), (0, 0, 1), 0.085, 5, ROPEB(), pitch=0.024)
    cyl(0.064, 0.06, (0, 0, 5.05), m=BEAM(), verts=12)
    # yard and boom, parrel-lashed to the mast
    _yard(-1.3, 1.3, 0.1, 4.72, 0.05, rnd, lacing=11)
    _yard(-1.2, 1.2, 0.1, 1.3, 0.045, rnd, lacing=0)
    _parrel((0, 0.04, 4.72), (0.12, 0.1), ROPEB())
    _parrel((0, 0.04, 1.3), (0.12, 0.1), ROPEB())
    S = _sail(2.36, 3.36, 1.34, 0.12, 0.42, rnd,
              patches=[(0.12, 0.3, 0.55, 0.72, 2), (0.62, 0.8, 0.2, 0.33, 1), (0.55, 0.66, 0.78, 0.88, 3)])
    # foot of the sail lashed to the boom
    for i in range(10):
        x = -1.05 + 2.1 * (i + 0.5) / 10
        loop((x, 0.11, 1.32), (1, 0, -0.35), 0.06, 0.035, ROPEB(), 0.006, 10)
    # standing rigging: two shrouds + backstay down to the step timbers
    for (ex, ey, ez) in ((-0.38, 0, 0.14), (0.38, 0, 0.14), (0, -0.38, 0.28)):
        top = Vector((0, 0, 4.9)); bot = Vector((ex, ey, ez))
        pts = [top.lerp(bot, t) + Vector((0, 0, -0.03 * math.sin(math.pi * t))) for t in (0, 0.25, 0.5, 0.75, 1.0)]
        sweep(pts, 0.009, ROPEB(True), 5, "shroud", us=30, vs=0.35)
        wrap((ex * 0.94, ey * 0.94, ez + 0.0), (0, 0, 1) if ey == 0 else (1, 0, 0), 0.05, 2, ROPEB(True), thick=0.009)
    loop((0, 0, 4.9), (0, 0, 1), 0.07, 0.07, ROPEB(True), 0.014, 14)
    # sheets from the boom ends down to the step
    for sx in (-1, 1):
        a = Vector((sx * 1.15, 0.1, 1.28)); b = Vector((sx * 0.36, 0.05, 0.16))
        pts = [a.lerp(b, t) + Vector((0, 0.03 * math.sin(math.pi * t), -0.05 * math.sin(math.pi * t))) for t in (0, 0.2, 0.4, 0.6, 0.8, 1.0)]
        sweep(pts, 0.011, ROPEB(), 5, "sheet", us=30, vs=0.35)
    # halyard: over the masthead and down the back of the mast to a cleat
    pts = [(0, 0.06, 4.78), (0, 0.03, 4.98), (0, -0.07, 4.95), (0, -0.08, 4.0), (0, -0.09, 2.5), (0, -0.098, 1.0)]
    sweep(pts, 0.01, ROPEB(), 5, "halyard", us=30, vs=0.35)
    board((0.04, 0.05, 0.22), (0, -0.105, 0.95), m=BEAM(), bevel=0.008)
    wrap((0, -0.1, 0.96), (0, 0, 1), 0.03, 3, ROPEB(), pitch=0.02, thick=0.008)
    finish("sail")

def m_big_sail():
    reset(); rnd = random.Random(3210)
    # tabernacle base: crossed timbers + collar
    beam((-0.25, 0, 0.07), (0.25, 0, 0.07), 0.22, 0.14, BEAM(), rnd=rnd, bevel=0.015)
    beam((0, -0.25, 0.2), (0, 0.25, 0.2), 0.22, 0.13, BEAM(), rnd=rnd, bevel=0.015)
    wrap((0, 0, 0.32), (0, 0, 1), 0.1, 5, ROPEB(), pitch=0.024)
    pole((0, 0, 0.0), (0, 0, 7.5), 0.1, POLE(), rnd, verts=12, bend=0.03, wob=0.004, taper=(1.0, 0.6), seg=18, us=0.7)
    cyl(0.075, 0.08, (0, 0, 7.52), m=BEAM(), verts=12)
    sphere(0.06, (0, 0, 7.58), m=BEAM(), seg=10, ring=6)
    loop((0, 0, 7.2), (0, 0, 1), 0.075, 0.075, ROPEB(True), 0.014, 14)
    # two square sails
    specs = [(1.4, 2.6, 2.6, [(0.15, 0.32, 0.6, 0.75, 1), (0.7, 0.86, 0.25, 0.4, 2)]),
             (4.3, 2.0, 2.4, [(0.55, 0.75, 0.55, 0.7, 3)])]
    for (z, w, h, pt) in specs:
        _yard(-(w / 2 + 0.2), w / 2 + 0.2, 0.09, z + h, 0.05, rnd, lacing=int(w * 4))
        _yard(-(w / 2 + 0.2), w / 2 + 0.2, 0.09, z, 0.045, rnd)
        _parrel((0, 0.03, z + h), (0.13, 0.1), ROPEB()); _parrel((0, 0.03, z), (0.13, 0.1), ROPEB())
        _sail(w - 0.04, h - 0.06, z + 0.03, 0.1, 0.33, rnd, nu=12, nv=12, patches=pt, seams=2 if w < 2.4 else 3)
        for i in range(int(w * 4)):
            x = -w / 2 + 0.15 + (w - 0.3) * (i + 0.5) / int(w * 4)
            loop((x, 0.1, z + 0.02), (1, 0, -0.35), 0.055, 0.032, ROPEB(), 0.006, 10)
        # braces from the yard arms
        for sx in (-1, 1):
            a = Vector((sx * (w / 2 + 0.15), 0.09, z + h)); b = Vector((sx * 0.22, -0.02, 0.2))
            pts = [a.lerp(b, t) + Vector((0, -0.04 * math.sin(math.pi * t), 0)) for t in (0, 0.33, 0.66, 1.0)]
            sweep(pts, 0.008, ROPEB(True), 5, "brace", us=30, vs=0.35)
    # shrouds
    for (ex, ey) in ((-0.24, 0), (0.24, 0), (0, -0.24)):
        top = Vector((0, 0, 7.15)); bot = Vector((ex, ey, 0.14 if ey == 0 else 0.27))
        sweep([top.lerp(bot, t) for t in (0, 0.5, 1.0)], 0.009, ROPEB(True), 5, "shroud", us=30, vs=0.35)
    # pennant on a small staff at the masthead, pointing +Y
    pole((0, 0.0, 7.1), (0, 0.0, 7.62), 0.014, BEAM(), rnd, verts=6, seg=2)
    vs_, uv_, fs = [], [], []
    nu, nv = 8, 2
    for j in range(nv + 1):
        for i in range(nu + 1):
            t = i / nu
            hh = 0.15 * (1 - t * 0.9)
            z = 7.45 - hh * (1 - 2 * j / nv) * 0.5 - 0.06 * t
            vs_.append((0.04 * math.sin(t * 7.0) * t, 0.02 + 0.58 * t, z)); uv_.append((t, j / nv))
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            fs.append((a, a + 1, a + nu + 2, a + nu + 1))
    def flagm():
        rgb, h = canvas_tex(128, (0.72, 0.18, 0.12), 3299, 0.5)
        return tex_mat("flag", rgb, h, 0.85, 0.6, double=True)
    mk_mesh(vs_, fs, uv_, _cached("flag", flagm), "flag", True, recalc=False)
    finish("big_sail", (0, 0, 0))

# ================================================================ HELM (carved ship wheel)

def _lathe_along(c, d, profile, m, verts=10, name="turned", us=2.0):
    """profile: list of (dist_along, radius). Turned piece starting at c along direction d."""
    d = Vector(d).normalized(); c = Vector(c)
    pts = [c + d * s for s, r in profile]
    rs = [r for s, r in profile]
    rmax = max(rs)
    n = len(pts)
    return sweep(pts, rmax, m, verts, name, taper=lambda t: rs[min(n - 1, int(round(t * (n - 1))))] / rmax, us=us, vs=1.0)

def m_helm():
    reset(); rnd = random.Random(3300)
    # base: crossed timbers, spiked down
    beam((-0.25, 0, 0.065), (0.25, 0, 0.065), 0.18, 0.13, BEAM(), rnd=rnd, bevel=0.015, jit=0.004)
    beam((0, -0.2, 0.19), (0, 0.2, 0.19), 0.2, 0.12, BEAM(), rnd=rnd, bevel=0.015, jit=0.004)
    for x in (-0.2, 0.2):
        nail((x, 0.04, 0.1315)); nail((x, -0.04, 0.1315))
    # post: hewn, chamfered, slightly tapered
    o = board((0.19, 0.19, 1.0), (0, 0, 0.75), m=WOODP(1), bevel=0.025, rnd=rnd, jit=0.004)
    for v in o.data.vertices:
        if v.co.z > 0: v.co.x *= 0.88; v.co.y *= 0.88
    # knee braces from base to post
    for sx in (-1, 1):
        beam((sx * 0.22, 0, 0.13), (sx * 0.07, 0, 0.5), 0.06, 0.06, BEAM(), up=(0, 1, 0), rnd=rnd, bevel=0.008)
    for sy in (-1, 1):
        beam((0, sy * 0.18, 0.25), (0, sy * 0.07, 0.52), 0.06, 0.06, BEAM(), up=(1, 0, 0), rnd=rnd, bevel=0.008)
    wrap((0, 0, 0.48), (0, 0, 1), 0.1, 4, ROPEB(), pitch=0.026)
    # bearing cap
    board((0.24, 0.24, 0.09), (0, 0, 1.25), m=BEAM(), bevel=0.02, rnd=rnd)
    # axle through the post, rope drum behind it (steering lines run aft to the rudder)
    cyl(0.032, 0.52, (0, -0.1, 1.1), (math.pi / 2, 0, 0), BEAM(), 10)
    cyl(0.05, 0.08, (0, 0.135, 1.1), (math.pi / 2, 0, 0), BEAM(), 12)
    wrap((0, 0.135, 1.1), (0, 1, 0), 0.05, 3, ROPEB(), pitch=0.022, thick=0.009)
    for sx in (-1, 1):
        a = Vector((sx * 0.05, 0.14, 1.08))
        sweep([a, a + Vector((sx * 0.04, 0.03, -0.3)), a + Vector((sx * 0.08, 0.05, -0.7)), Vector((sx * 0.12, 0.19, 0.27))],
              0.009, ROPEB(), 5, "tline", us=30, vs=0.35)
    # --- the wheel (in the XZ plane at y = -0.32)
    wy = -0.32; cz = 1.1
    W = Vector((0, wy, cz))
    # hub / nave: turned
    _lathe_along((0, wy + 0.06, cz), (0, -1, 0), [(0, 0.07), (0.01, 0.085), (0.03, 0.09), (0.07, 0.09), (0.09, 0.085), (0.1, 0.06), (0.12, 0.04), (0.13, 0.0)], BEAM(), 14, "hub")
    # rim (felloes): rounded-rectangle section swept around a circle
    def prof(k):
        a = 2 * math.pi * k / 10
        x, y = math.cos(a), math.sin(a)
        sx = math.copysign(abs(x) ** 0.6, x); sy = math.copysign(abs(y) ** 0.6, y)
        return sx * 1.0, sy * 0.72
    ring = [W + Vector((math.cos(2 * math.pi * i / 48), 0, math.sin(2 * math.pi * i / 48))) * 0.455 for i in range(48)]
    sweep(ring, 0.034, WOODP(2), 10, "rim", closed=True, prof=prof, us=2.0)
    # inner decorative ring
    ring2 = [W + Vector((math.cos(2 * math.pi * i / 40), 0, math.sin(2 * math.pi * i / 40))) * 0.2 for i in range(40)]
    sweep(ring2, 0.016, WOODP(2), 8, "ring2", closed=True, us=2.0)
    # spokes with turned handles
    prof_sp = [(0.0, 0.02), (0.12, 0.022), (0.25, 0.019), (0.38, 0.017), (0.43, 0.019), (0.49, 0.019), (0.505, 0.025), (0.515, 0.025),
               (0.53, 0.015), (0.56, 0.022), (0.59, 0.026), (0.62, 0.021), (0.635, 0.014), (0.645, 0.019), (0.655, 0.017), (0.662, 0.0)]
    for k in range(8):
        a = k * math.pi / 4 + math.pi / 2
        d = Vector((math.cos(a), 0, math.sin(a)))
        _lathe_along(W + d * 0.04, d, [(s * 0.92, r) for s, r in prof_sp], WOODP(2), 8, "spoke")
        # wooden peg through rim at each spoke
        p = W + d * 0.455 + Vector((0, -0.026, 0))
        cyl(0.009, 0.006, tuple(p), (math.pi / 2, 0, 0), BEAM(), 6)
    # king spoke (straight up) marked with a rope turk's-head
    wrap(W + Vector((0, 0, 0.545)), (0, 0, 1), 0.024, 4, ROPEB(True), pitch=0.012, thick=0.006)
    finish("helm")

# ================================================================ ANCHOR (windlass + kellick stone)

def m_anchor():
    reset(); rnd = random.Random(3400)
    # base frame: two sills + cross piece
    for x in (-0.28, 0.28):
        beam((x, -0.25, 0.06), (x, 0.25, 0.06), 0.11, 0.12, BEAM(), rnd=rnd, bevel=0.012)
    beam((-0.33, 0.12, 0.17), (0.33, 0.12, 0.17), 0.1, 0.1, BEAM(), rnd=rnd, bevel=0.01)
    # cheeks: uprights carrying the drum, with diagonal struts
    for x in (-0.29, 0.29):
        board((0.06, 0.14, 0.58), (x, 0.0, 0.39), m=WOODP(3), bevel=0.01, rnd=rnd)
        beam((x, 0.22, 0.12), (x, 0.05, 0.44), 0.05, 0.05, BEAM(), up=(1, 0, 0), rnd=rnd, bevel=0.006)
        nail((x + math.copysign(0.031, x), 0.0, 0.1), "x"); nail((x + math.copysign(0.031, x), 0.04, 0.12), "x")
    # drum: barked log with axle stubs, rope wound on it
    pole((-0.26, 0, 0.55), (0.26, 0, 0.55), 0.1, LOGB(), rnd, verts=14, taper=(1.0, 1.0), seg=4)
    cyl(0.035, 0.7, (0, 0, 0.55), (0, math.pi / 2, 0), BEAM(), 10)
    for layer in range(2):
        wrap((0.02 * layer, 0, 0.55), (1, 0, 0), 0.1 + layer * 0.024, 13 - 3 * layer, ROPEB(), pitch=0.026, thick=0.012, seg=18)
    # handspikes through the drum end (crossed bars)
    for ang in (0.3, 0.3 + math.pi / 2):
        d = Vector((0, math.cos(ang), math.sin(ang)))
        c = Vector((0.2, 0, 0.55))
        pole(c - d * 0.18, c + d * 0.18, 0.017, POLE(), rnd, verts=8, seg=3, taper=(0.9, 1.0))
    # pawl resting on the drum
    beam((-0.26, 0.13, 0.66), (-0.2, 0.05, 0.62), 0.04, 0.03, BEAM(), up=(1, 0, 0), bevel=0.004)
    # rode: off the drum, over the front and down to a stone kellick
    pts = [(0.0, -0.11, 0.57), (0.0, -0.2, 0.5), (0.0, -0.3, 0.32), (0.01, -0.37, 0.1), (0.02, -0.41, -0.06), (0.02, -0.42, -0.14)]
    sweep(pts, 0.013, ROPEB(), 6, "rode", us=30, vs=0.35)
    # kellick: a fist-and-a-half sized beach stone, cross-lashed (big enough to read as an anchor)
    st = sphere(1.0, (0.02, -0.42, -0.235), (0.115, 0.08, 0.085), STONEB(1), 14, 9)
    _displace(st, 0.01, 7.0, seed=4)
    for ax in ((0, 1, 0), (1, 0, 0)):
        loop((0.02, -0.42, -0.235), ax, 0.118 if ax[0] == 0 else 0.084, 0.09, ROPEB(), 0.01, 16)
    finish("anchor")

# ================================================================ HULLS

def slab(quad, thick, nrm, m, name="slab", bevel=0.006):
    """Board from 4 coplanar corner points (outer face) extruded `thick` along -nrm."""
    q = [Vector(p) for p in quad]
    n = Vector(nrm).normalized()
    vs = q + [p - n * thick for p in q]
    fs = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    o = mesh_from([tuple(v) for v in vs], fs, m, name, False)
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(o.data); bm.free()
    if bevel:
        b = o.modifiers.new("bev", "BEVEL"); b.width = bevel; b.segments = 1; b.limit_method = "ANGLE"
    _uv_board(o)
    return o

def _hull_body(top, depth, shrink, rnd, strakes=4, keel=True, skip_edges=()):
    """Clinker-planked hull under a polygon deck outline (z=0). Outermost strake = polygon face."""
    n = len(top)
    cx = sum(p[0] for p in top) / n; cy = sum(p[1] for p in top) / n
    bot = [(cx + (x - cx) * shrink, cy + (y - cy) * shrink) for x, y in top]
    inset = 0.012 * strakes + 0.02
    # tarred core, inset so only the strakes show
    core_top = [(cx + (x - cx) * (1 - inset / 1.0), cy + (y - cy) * (1 - inset / 1.0)) for x, y in top]
    core_bot = [(cx + (x - cx) * (shrink - inset), cy + (y - cy) * (shrink - inset)) for x, y in top]
    vs = [(x, y, -0.03) for x, y in core_top] + [(x, y, -depth + 0.01) for x, y in core_bot]
    fs = [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)] + [tuple(range(2 * n - 1, n - 1, -1)), tuple(range(n))]
    core = mesh_from(vs, fs, TAR(), "core", False)
    bm = bmesh.new(); bm.from_mesh(core.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(core.data); bm.free()
    for i in range(n):
        if i in skip_edges:
            continue
        A = Vector((top[i][0], top[i][1], 0.0)); B = Vector((top[(i + 1) % n][0], top[(i + 1) % n][1], 0.0))
        A2 = Vector((bot[i][0], bot[i][1], -depth)); B2 = Vector((bot[(i + 1) % n][0], bot[(i + 1) % n][1], -depth))
        nrm = (B - A).cross(A2 - A).normalized()
        mid = (A + B) / 2
        if nrm.dot(mid - Vector((cx, cy, -depth / 2))) < 0: nrm = -nrm
        for k in range(strakes):
            t0 = k / strakes; t1 = min(1.0, (k + 1) / strakes + 0.05)
            off = -k * 0.012
            def P(s_, t_):
                a = A.lerp(A2, t_); b = B.lerp(B2, t_)
                return a.lerp(b, s_) + nrm * off
            e = 0.0
            quad = [P(-e, t0), P(1 + e, t0), P(1 + e, t1), P(-e, t1)]
            slab(quad, 0.024, nrm, TAR() if k > 0 else BEAM(), "strake", 0.005)
        # rivet heads along the laps
        L = (B - A).length
        nr = max(2, int(L / 0.25))
        for k in range(1, strakes):
            t = k / strakes + 0.03
            for j in range(nr):
                sj = (j + 0.5) / nr
                p = A.lerp(A2, t).lerp(B.lerp(B2, t), sj) + nrm * (-(k - 1) * 0.012 + 0.002)
                o = cyl(0.008, 0.006, tuple(p), (0, 0, 0), NAIL(), 6, False, "rivet")
                o.rotation_euler = nrm.to_track_quat('Z', 'Y').to_euler()
    return cx, cy, bot

def _deck(xs_spans, y_lo, y_hi, rnd, nails_y=(), name="deck"):
    """Planks along Y. y_lo/y_hi: functions of x giving the plank's end at that x."""
    for (a, b) in xs_spans:
        g = rnd.uniform(0.006, 0.012)
        a2, b2 = a + g / 2, b - g / 2
        quad = [(a2, y_lo(a2), 0.045), (b2, y_lo(b2), 0.045), (b2, y_hi(b2), 0.045), (a2, y_hi(a2), 0.045)]
        o = slab(quad, 0.045, (0, 0, 1), WOODP(rnd.randrange(5)), name, 0.006)
        for v in o.data.vertices:
            v.co.z += rnd.uniform(-0.002, 0.002)
        cx = (a + b) / 2
        for y in nails_y:
            if y_lo(cx) + 0.05 < y < y_hi(cx) - 0.05:
                for q in (-1, 1):
                    nail((cx + q * (b - a) * 0.25, y + rnd.uniform(-0.01, 0.01), 0.0465))

def m_plank_hull():
    reset(); rnd = random.Random(3500)
    top = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
    _hull_body(top, 0.6, 0.75, rnd)
    _deck(spans(-1.0, 1.0, rnd, 0.22, 0.3), lambda x: -1.0, lambda x: 1.0, rnd, (-0.7, 0.0, 0.7))
    # deck beams visible at the ends + keel
    for y in (-0.94, 0.94):
        beam((-0.96, y, -0.05), (0.96, y, -0.05), 0.1, 0.1, BEAM(), rnd=rnd)
    beam((0, -1.0, -0.62), (0, 1.0, -0.62), 0.12, 0.13, BEAM(), up=(0, 0, 1), rnd=rnd, bevel=0.015)
    finish("plank_hull")

def _bow_ymax(ax):
    ax = min(abs(ax), 1.0)
    if ax > 0.55: return 0.1 + (1.0 - ax) / 0.45 * 0.8
    return 0.9 + (0.55 - ax) / 0.55 * 0.6

def _rail_z(y):
    """Bow cap-rail height (centre) along y: level aft, sweeping up toward the stem."""
    return 0.31 + 0.12 * max(0.0, y - 0.5) ** 2

def m_hull_bow():
    reset(); rnd = random.Random(3510)
    top = [(-1.0, -1.0), (1.0, -1.0), (1.0, 0.1), (0.55, 0.9), (0.0, 1.5), (-0.55, 0.9), (-1.0, 0.1)]
    cx, cy, bot = _hull_body(top, 0.6, 0.7, rnd)
    _deck(spans(-0.95, 0.95, rnd, 0.22, 0.3), lambda x: -1.0, lambda x: _bow_ymax(x) - 0.1, rnd, (-0.7, 0.0, 0.6))
    # stem timber along the bow edge, rising above the deck
    pts = [(0, bot[4][1] + 0.02, -0.6), (0, 1.33, -0.3), (0, 1.52, 0.0), (0, 1.56, 0.25), (0, 1.53, 0.48)]
    sweep(pts, 0.055, BEAM(), 8, "stem", taper=lambda t: 1.0 - 0.25 * t, us=1.5)
    # bulwarks along the angled sides: stanchions, two planks, cap rail
    segs = [((1.0, 0.1), (0.55, 0.9)), ((0.55, 0.9), (0.0, 1.5))]
    for sx in (-1, 1):
        for (a, b) in segs:
            A = Vector((sx * a[0], a[1], 0)); B = Vector((sx * b[0], b[1], 0))
            d = (B - A).normalized()
            inw = Vector((0, 0, 1)).cross(d) * (1 if sx > 0 else -1)
            if inw.dot(Vector((cx, cy, 0)) - A) < 0: inw = -inw
            A2 = A + inw * 0.03; B2 = B + inw * 0.03
            for (z0, z1) in ((0.02, 0.15), (0.155, 0.285)):
                q = [A2 + Vector((0, 0, z0)), B2 + Vector((0, 0, z0)), B2 + Vector((0, 0, z1)), A2 + Vector((0, 0, z1))]
                slab(q, 0.03, -inw, WOODP(rnd.randrange(5)), "bulwark", 0.005)
            # sheer strake: a tapered top plank that follows the cap rail as it sweeps up to the stem,
            # so the rail is carried all the way (it used to float up to 9 cm above the planks)
            tm = WOODP(rnd.randrange(5))
            for j in range(3):
                P0 = A2.lerp(B2, j / 3); P1 = A2.lerp(B2, (j + 1) / 3)
                h0 = _rail_z(P0.y) - 0.022; h1 = _rail_z(P1.y) - 0.022
                if max(h0, h1) > 0.292:
                    q = [P0 + Vector((0, 0, 0.29)), P1 + Vector((0, 0, 0.29)), P1 + Vector((0, 0, max(h1, 0.296))), P0 + Vector((0, 0, max(h0, 0.296)))]
                    slab(q, 0.03, -inw, tm, "sheer", 0.004)
            L = (B - A).length
            for k in range(int(L / 0.35) + 1):
                p = A2.lerp(B2, (k + 0.5) / (int(L / 0.35) + 1)) + inw * 0.035
                beam(p + Vector((0, 0, 0.0)), p + Vector((0, 0, _rail_z(p.y) - 0.012)), 0.05, 0.04, BEAM(), up=tuple(inw), bevel=0.005)
        rail = [(sx * 1.0, 0.1), (sx * 0.55, 0.9), (0.0, 1.5)]
        pts = []
        for i in range(2):
            a = Vector((rail[i][0], rail[i][1], 0)); b = Vector((rail[i + 1][0], rail[i + 1][1], 0))
            for t in (0, 0.25, 0.5, 0.75):
                p = a.lerp(b, t)
                pts.append((p.x * 0.985, p.y - 0.01, _rail_z(p.y)))
        pts.append((0.0, 1.47, 0.43))
        sweep(pts, 0.035, BEAM(), 8, "caprail", prof=lambda k: (math.cos(2 * math.pi * k / 8), 0.75 * math.sin(2 * math.pi * k / 8)), us=1.5)
    # breasthook (triangular knee) at the bow and a mooring cleat
    board((0.32, 0.07, 0.06), (0, 0.95, 0.075), m=BEAM(), bevel=0.012, rnd=rnd)
    for x in (-0.1, 0.1):
        board((0.05, 0.05, 0.05), (x, 0.95, 0.06), m=BEAM(), bevel=0.006)
    wrap((0.0, 0.95, 0.075), (1, 0, 0), 0.04, 3, ROPEB(), pitch=0.025)
    finish("hull_bow")

def m_hull_stern():
    reset(); rnd = random.Random(3520)
    top = [(-1.0, -0.8), (-0.75, -1.15), (0.75, -1.15), (1.0, -0.8), (1.0, 1.0), (-1.0, 1.0)]
    _hull_body(top, 0.6, 0.75, rnd)
    def ylo(x):
        ax = abs(x)
        return -1.1 if ax < 0.75 else -1.1 + (ax - 0.75) / 0.25 * 0.33
    _deck(spans(-0.97, 0.97, rnd, 0.22, 0.3), ylo, lambda x: 1.0, rnd, (-0.7, 0.0, 0.7))
    # transom: three planks on two cleats, rising above the deck
    for i, (z0, z1) in enumerate(((-0.02, 0.13), (0.135, 0.28), (0.285, 0.425))):
        w = 1.6 - i * 0.06
        board((w, 0.04, z1 - z0), (0, -1.15, (z0 + z1) / 2), m=WOODP(rnd.randrange(5)), bevel=0.006, rnd=rnd)
    for x in (-0.45, 0.45):
        board((0.07, 0.05, 0.44), (x, -1.105, 0.2), m=BEAM(), bevel=0.006, rnd=rnd)
        for z in (0.05, 0.2, 0.35):
            nail((x, -1.172, z), "y")
    # rudder stock hung on rope gudgeons, plank blade, tiller over the deck
    pole((0, -1.3, -0.75), (0, -1.3, 0.38), 0.038, POLE(), rnd, verts=10, seg=6, taper=(1.0, 0.9))
    for z in (0.0, 0.25):
        loop((0, -1.235, z), (0, 0, 1), 0.08, 0.1, ROPEB(), 0.012, 14)
        loop((0, -1.235, z + 0.03), (0, 0, 1), 0.08, 0.1, ROPEB(), 0.012, 14)
    for i, (ya, yb) in enumerate(((-1.33, -1.49), (-1.49, -1.63), (-1.63, -1.775))):
        zt = -0.12 - i * 0.02
        board((0.045, yb - ya + 0.01, zt + 0.8), (0, (ya + yb) / 2, (zt - 0.8) / 2), m=WOODP(rnd.randrange(5)), bevel=0.006, rnd=rnd)
    for z in (-0.25, -0.65):
        board((0.07, 0.46, 0.06), (0, -1.55, z), m=BEAM(), bevel=0.006, rnd=rnd)
        wrap((0, -1.3, z), (0, 0, 1), 0.038, 3, ROPEB(), pitch=0.022, thick=0.009)
    pts = [(0, -1.3, 0.36), (0, -1.15, 0.45), (0, -0.95, 0.5), (0, -0.75, 0.53)]
    sweep(pts, 0.028, POLE(), 8, "tiller", taper=lambda t: 1.0 - 0.3 * t, us=1.5)
    wrap((0, -0.85, 0.515), (0, 1, 0.15), 0.024, 4, ROPEB(True), pitch=0.02, thick=0.007)
    # quarter knees
    for sx in (-1, 1):
        beam((sx * 0.8, -1.05, 0.05), (sx * 0.62, -1.12, 0.3), 0.06, 0.06, BEAM(), up=(0, 1, 0), bevel=0.006)
    beam((0, -1.15, -0.62), (0, 1.0, -0.62), 0.12, 0.13, BEAM(), up=(0, 0, 1), rnd=rnd, bevel=0.015)
    finish("hull_stern")

def m_outrigger():
    reset(); rnd = random.Random(3530)
    # float (ama): a log shaped with upswept, tapered ends
    pts = []; N = 22
    for i in range(N + 1):
        t = i / N; x = -1.4 + 2.8 * t
        e = abs(2 * t - 1)
        pts.append((x, 1.9, -0.25 + 0.12 * e ** 3))
    sweep(pts, 0.2, LOGB(), 14, "ama", taper=lambda t: max(0.2, (1.0 - abs(2 * t - 1) ** 3.5) ** 0.6), us=0.9)
    # booms from the hull out over the float
    for x in (-0.6, 0.6):
        pole((x, 0.05, 0.05), (x, 2.05, 0.05), 0.045, POLE(), rnd, verts=10, bend=0.015, wob=0.003, seg=8, taper=(1.0, 0.85))
        # stanchion pegs (X-pair) between boom and float, lashed
        for sy in (-1, 1):
            a = Vector((x + sy * 0.05, 1.9, -0.12)); b = Vector((x - sy * 0.05, 1.9, 0.08))
            pole(a, b, 0.024, POLE(), rnd, verts=8, seg=2)
        wrap((x, 1.9, 0.05), (0, 1, 0), 0.045, 4, ROPEB(), pitch=0.022)
        for ax in ((1, 0, 1), (1, 0, -1)):
            loop((x, 1.9, -0.06), ax, 0.11, 0.06, ROPEB(), 0.01, 14)
        wrap((x, 0.22, 0.05), (0, 1, 0), 0.045, 4, ROPEB(), pitch=0.022)
    # cross spar under the booms at the hull end, X-lashed
    pole((-0.85, 0.22, -0.035), (0.85, 0.22, -0.035), 0.035, POLE(), rnd, verts=8, seg=6)
    for x in (-0.6, 0.6):
        for ax in ((1, 1, 0), (1, -1, 0)):
            loop((x, 0.22, 0.008), (ax[0], ax[1], 0.0), 0.09, 0.07, ROPEB(), 0.009, 14)
    finish("outrigger", (0, 0, 0))

# ================================================================ STONE MASONRY

def _rough_stone(size, loc, m, rnd, clamp, amp=0.012, name="stone", tilt=0.0, snap=(False, False)):
    """Beveled block with noise displacement; clamp = (x0,x1,z0,z1) world bounds to keep edges flat."""
    o = box(size, (0, 0, 0), (0, 0, 0), m, 0, name)
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(size) * 0.12, segments=2, affect="EDGES")
    bm.to_mesh(o.data); bm.free()
    o.data.update()
    seed = rnd.randrange(1000)
    _displace(o, amp, 7.0, seed=seed, along_normal=False)
    x0, x1, z0, z1 = clamp
    lx, ly, lz = loc
    R = Matrix.Rotation(tilt, 3, 'Y')
    for v in o.data.vertices:
        v.co = R @ v.co
        v.co.y *= 1.0 + rnd.uniform(-0.04, 0.04)
        w = Vector((v.co.x + lx, v.co.y + ly, v.co.z + lz))
        w.x = min(max(w.x, x0), x1); w.z = min(max(w.z, z0), z1)
        v.co = w - Vector(loc)
    # stones in the first/last course are squared off flush with the region bottom/top
    zs = [v.co.z + lz for v in o.data.vertices]
    if snap[1]:
        zt = max(zs)
        for v in o.data.vertices:
            if v.co.z + lz > zt - 0.05: v.co.z += (z1 - zt) * (1 - (zt - (v.co.z + lz)) / 0.05)
    if snap[0]:
        zb = min(zs)
        for v in o.data.vertices:
            if v.co.z + lz < zb + 0.05: v.co.z -= (zb - z0) * (1 - ((v.co.z + lz) - zb) / 0.05)
    o.location = loc
    me = o.data
    uvl = me.uv_layers.active.data if me.uv_layers else me.uv_layers.new(name="UVMap").data
    off = (rnd.random(), rnd.random())
    for poly in me.polygons:
        n = poly.normal; ax = max(range(3), key=lambda i: abs(n[i]))
        for li in poly.loop_indices:
            c = me.vertices[me.loops[li].vertex_index].co
            u, v = [(c.y, c.z), (c.x, c.z), (c.x, c.y)][ax]
            uvl[li].uv = (u * 0.8 + off[0], v * 0.8 + off[1])
    for p in me.polygons: p.use_smooth = True
    return o

def _courses(rnd, x0, x1, z0, z1, thick=0.27, region=None, hmin=0.2, hmax=0.34):
    z = z0; row = rnd.randrange(2)
    while z < z1 - 0.01:
        hh = rnd.uniform(hmin, hmax)
        if z1 - (z + hh) < hmin * 0.8: hh = z1 - z
        x = x0 - (rnd.uniform(0.1, 0.25) if row % 2 else 0.0)
        while x < x1 - 0.01:
            w = rnd.uniform(0.28, 0.52)
            if x1 - (x + w) < 0.12: w = x1 - x
            a = max(x, x0); b = min(x + w, x1)
            if b - a > 0.06:
                g = 0.016
                hs = hh - g - rnd.uniform(0.0, 0.02)
                cl = (x0, x1, z0, z1)
                sb = z <= z0 + 1e-6; stp = z + hh >= z1 - 1e-6
                tl = rnd.uniform(-0.04, 0.04)
                if b - a > 0.3 and rnd.random() < 0.22:      # two smaller stones stacked in one slot
                    h1 = hs * rnd.uniform(0.4, 0.6); h2 = hs - h1 - g
                    _rough_stone((b - a - g, thick + rnd.uniform(-0.015, 0.015), h1), ((a + b) / 2, rnd.uniform(-0.01, 0.01), z + g / 2 + h1 / 2),
                                 STONEB(rnd.randrange(4)), rnd, cl, amp=0.012, tilt=tl, snap=(sb, False))
                    w2 = (b - a) * rnd.uniform(0.45, 0.6)
                    for (aa, bb) in ((a, a + w2), (a + w2, b)):
                        _rough_stone((bb - aa - g, thick + rnd.uniform(-0.015, 0.015), h2), ((aa + bb) / 2, rnd.uniform(-0.01, 0.01), z + g + h1 + h2 / 2),
                                     STONEB(rnd.randrange(4)), rnd, cl, amp=0.01, tilt=rnd.uniform(-0.05, 0.05), snap=(False, stp))
                else:
                    _rough_stone((b - a - g, thick + rnd.uniform(-0.015, 0.015), hs), ((a + b) / 2, rnd.uniform(-0.012, 0.012), z + hh / 2),
                                 STONEB(rnd.randrange(4)), rnd, cl, amp=0.016, tilt=tl, snap=(sb, stp))
            x += w
        z += hh; row += 1
    # mortar core, inset at the region boundary so clamped stone ends never share a plane with it
    box((x1 - x0 - 0.024, thick - 0.06, z1 - z0 - 0.024), ((x0 + x1) / 2, 0, (z0 + z1) / 2), m=MORTARB(), bevel=0, uv="cube")

def m_stone_wall():
    reset(); rnd = random.Random(3601)
    _courses(rnd, -1.0, 1.0, 0.0, 3.0)
    finish("stone_wall")

def m_stone_wall_window():
    reset(); rnd = random.Random(3602)
    _courses(rnd, -1.0, -0.55, 0.0, 3.0); _courses(rnd, 0.55, 1.0, 0.0, 3.0)
    _courses(rnd, -0.55, 0.55, 0.0, 1.04); _courses(rnd, -0.55, 0.55, 2.25, 3.0)
    # stone sill slab, timber lintel log
    _rough_stone((1.26, 0.34, 0.08), (0, -0.0, 1.08), STONEB(2), rnd, (-0.63, 0.63, 1.04, 1.12), amp=0.008)
    board((1.3, 0.3, 0.13), (0, 0, 2.185), m=BEAM(), bevel=0.015, rnd=rnd, jit=0.005)
    finish("stone_wall_window")

def m_stone_wall_door():
    reset(); rnd = random.Random(3603)
    _courses(rnd, -1.0, -0.56, 0.0, 3.0); _courses(rnd, 0.56, 1.0, 0.0, 3.0)
    _courses(rnd, -0.56, 0.56, 2.33, 3.0)
    board((1.32, 0.3, 0.13), (0, 0, 2.265), m=BEAM(), bevel=0.015, rnd=rnd, jit=0.005)
    # timber door frame posts set into the opening
    for sx in (-1, 1):
        board((0.06, 0.3, 2.2), (sx * 0.53, 0, 1.1), m=BEAM(), bevel=0.01, rnd=rnd, jit=0.003)
    finish("stone_wall_door")

def m_stone_floor():
    reset(); rnd = random.Random(3604)
    # jittered lattice -> irregular flagstones (outer border kept straight so tiles meet)
    n = 5
    P = {}
    for i in range(n + 1):
        for j in range(n + 1):
            x = -1.0 + 2.0 * i / n; y = -1.0 + 2.0 * j / n
            if 0 < i < n: x += rnd.uniform(-0.09, 0.09)
            if 0 < j < n: y += rnd.uniform(-0.09, 0.09)
            P[i, j] = Vector((x, y, 0))
    for i in range(n):
        for j in range(n):
            q = [P[i, j], P[i + 1, j], P[i + 1, j + 1], P[i, j + 1]]
            c = sum(q, Vector()) / 4
            # 8-sided outline: corners chamfered + edge midpoints wobbled
            pts = []
            for k in range(4):
                a, b = q[k], q[(k + 1) % 4]
                pts.append(a.lerp(b, rnd.uniform(0.1, 0.18)))
                pts.append(a.lerp(b, 0.5) + (c - a.lerp(b, 0.5)).normalized() * rnd.uniform(-0.015, 0.02))
                pts.append(a.lerp(b, rnd.uniform(0.82, 0.9)))
            pts = [c + (p - c) * 1.0 for p in pts]
            # pull 1.2 cm in for mortar joints but keep the outer border flush
            out = []
            for p in pts:
                d = (c - p); d.z = 0
                pp = p + d.normalized() * 0.009
                if abs(p.x) > 0.98: pp.x = math.copysign(0.996, p.x)
                if abs(p.y) > 0.98: pp.y = math.copysign(0.996, p.y)
                out.append(pp)
            ztop = -rnd.uniform(0.0, 0.012); th = 0.1
            tilt = (rnd.uniform(-0.01, 0.01), rnd.uniform(-0.01, 0.01))
            m_ = len(out)
            vs = [(p.x, p.y, ztop + tilt[0] * (p.x - c.x) + tilt[1] * (p.y - c.y)) for p in out] + [(p.x, p.y, ztop - th) for p in out]
            fs = [tuple(range(m_)), tuple(range(2 * m_ - 1, m_ - 1, -1))] + [(k, (k + 1) % m_, m_ + (k + 1) % m_, m_ + k) for k in range(m_)]
            st = mesh_from(vs, fs, STONEB(rnd.randrange(4)), "flag", False)
            bm = bmesh.new(); bm.from_mesh(st.data)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            top_edges = [e for e in bm.edges if all(v.co.z > ztop - 0.03 for v in e.verts)]
            bmesh.ops.bevel(bm, geom=top_edges, offset=0.018, segments=2, affect="EDGES")
            bm.to_mesh(st.data); bm.free()
            for v in st.data.vertices:
                if v.co.z > -0.03:
                    v.co.z += rnd.uniform(-0.002, 0.002)
            for p in st.data.polygons: p.use_smooth = p.normal.z < 0.9
            me = st.data
            uvl = me.uv_layers.active.data
            o2 = (rnd.random(), rnd.random())
            for poly in me.polygons:
                for li in poly.loop_indices:
                    cc = me.vertices[me.loops[li].vertex_index].co
                    uvl[li].uv = (cc.x * 0.7 + o2[0], (cc.y + cc.z) * 0.7 + o2[1])
    box((2.0, 2.0, 0.135), (0, 0, -0.0925), m=MORTARB(), bevel=0, uv="cube")
    finish("stone_floor")

BUILDERS = [m_floor, m_wall, m_wall_window, m_wall_door, m_door_panel, m_railing, m_stairs, m_roof,
            m_sail, m_big_sail, m_helm, m_anchor, m_plank_hull, m_hull_bow, m_hull_stern, m_outrigger,
            m_stone_wall, m_stone_wall_window, m_stone_wall_door, m_stone_floor]
