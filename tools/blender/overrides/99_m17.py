"""Milestone 17 models: crocodile, grouper, octopus, fish_trap, crab_trap, spit_roast, smoker, splint,
croc_tooth, grouper_scale, octopus_ink, trophy_mount.
Conventions: Blender +Z up, forward +Y, metres. Helpers are borrowed (not copied) from the other override
modules through runpy namespaces: 10_land_animals (sweep/tex_mat/ellipsoid: jointed animals),
20_sea_creatures (painted atlas: swim-shader creatures) and 40_stations (weathered wood/stone/rope
materials, branch/rock/helix/lathe). Loading a module only defines functions; nothing is built."""
import sys, runpy, math, random
L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
globals().update({k: v for k, v in L.items() if not k.startswith("__")})
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, noise
import numpy as np

LA = runpy.run_path("tools/blender/overrides/10_land_animals.py", run_name="lib10")
SC = runpy.run_path("tools/blender/overrides/20_sea_creatures.py", run_name="lib20")
ST = runpy.run_path("tools/blender/overrides/40_stations.py", run_name="lib40")
sweep, tex_mat, ellipsoid, orient, LAbuild = LA["sweep"], LA["tex_mat"], LA["ellipsoid"], LA["orient"], LA["build"]
fnoise, LAplain, catmull = LA["fnoise"], LA["plain"], LA["_catmull"]


def begin(seed=0):
    """Fresh scene: clears every namespace's material caches (the bpy data they point to is gone)."""
    ST["begin"](seed)
    MATS.clear()


def tris_now(objs=None):
    objs = objs or [o for o in bpy.context.scene.objects if o.type == "MESH"]
    dg = bpy.context.evaluated_depsgraph_get(); t = 0
    for o in objs:
        e = o.evaluated_get(dg); me = e.to_mesh(); me.calc_loop_triangles(); t += len(me.loop_triangles); e.to_mesh_clear()
    return t


def part(name, objs, pivot):
    """Join objs into one object whose origin (and location) is `pivot`."""
    o = join(objs, name) if len(objs) > 1 else objs[0]
    if len(objs) == 1:
        bpy.context.view_layer.objects.active = o
        for md in list(o.modifiers):
            bpy.ops.object.modifier_apply(modifier=md.name)
    o.name = name
    o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
    set_origin(o, pivot); o.location = pivot
    return o


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def lerp3(a, b, t):
    t = np.clip(t, 0, 1)[..., None]
    return np.asarray(a, np.float32) * (1 - t) + np.asarray(b, np.float32) * t


def _h2(i, j, seed):
    v = np.sin(i * 127.1 + j * 311.7 + seed * 74.7) * 43758.5453
    return v - np.floor(v)


def cell_at(X, Y, seed=0, px=None, jit=0.8):
    """Jittered-lattice Voronoi evaluated at float coordinates (cell units). px: period along X (tileable).
    Returns F1, F2, cell id (float hash) and the offset to the nearest feature point (dx, dy)."""
    ix = np.floor(X); iy = np.floor(Y)
    f1 = np.full(X.shape, 9.0); f2 = np.full(X.shape, 9.0); cid = np.zeros(X.shape); ddx = np.zeros(X.shape); ddy = np.zeros(X.shape)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            nx = ix + dx; ny = iy + dy
            hx = np.mod(nx, px) if px else nx
            fx = nx + 0.5 + jit * (_h2(hx, ny, seed) - 0.5)
            fy = ny + 0.5 + jit * (_h2(hx, ny, seed + 7) - 0.5)
            ex = X - fx; ey = Y - fy
            d = np.sqrt(ex * ex + ey * ey)
            closer = d < f1
            f2 = np.where(closer, f1, np.minimum(f2, d))
            cid = np.where(closer, _h2(hx, ny, seed + 13), cid)
            ddx = np.where(closer, ex, ddx); ddy = np.where(closer, ey, ddy)
            f1 = np.where(closer, d, f1)
    return f1, f2, cid, ddx, ddy


def keel_mesh(items, m, name="scutes", uvf=None):
    """Keeled osteoderms as low tents: hexagonal base (sunk into the skin) rising to a ridge along T.
    items: (centre, normal, along, half_w, half_l, height, sink). 8 tris each."""
    verts, faces, uvs = [], [], []
    for (c, N, T, w, l, h, sink) in items:
        c = Vector(c); N = Vector(N).normalized(); T = (Vector(T) - N * Vector(T).dot(N)).normalized(); S = T.cross(N).normalized()
        b0 = len(verts)
        for k in range(6):
            a = 2 * math.pi * k / 6
            verts.append(c + S * math.cos(a) * w + T * math.sin(a) * l - N * sink)
        verts.append(c - T * l * 0.62 + N * h * 0.75); verts.append(c + T * l * 0.5 + N * h)
        R0, R1 = b0 + 6, b0 + 7
        fs = [(b0 + 0, b0 + 1, R1), (b0 + 1, b0 + 2, R1), (b0 + 2, b0 + 3, R1), (b0 + 3, b0 + 4, R0), (b0 + 4, b0 + 5, R0),
              (b0 + 5, b0 + 0, R0), (b0 + 0, R1, R0), (b0 + 3, R0, R1)]
        for f in fs:
            faces.append(f); uvs.append([uvf(verts[q]) if uvf else (0.5, 0.5) for q in f])
    return LAbuild(verts, faces, uvs, m, name, True)


def uv_patch(o, u0, v0, su, sv):
    """Squeeze an object's (0..1) uvs into a small patch of its texture (e.g. skin bits on a lofted texture)."""
    uvl = o.data.uv_layers.active.data
    for l in uvl:
        l.uv = (u0 + (l.uv.x % 1.0) * su, v0 + min(max(l.uv.y, 0.0), 1.0) * sv)
    return o


def slit_eye_mat(name, iris=(0.55, 0.52, 0.18), S=128, slit=0.14, seed=5):
    """Eyeball texture for LA.ellipsoid oriented with its pole (local +Z) on the gaze: vertical slit pupil
    along local Y, radial iris streaks, dark limbus, wet highlight."""
    v, u = np.mgrid[0:S, 0:S].astype(np.float32)
    u = (u + 0.5) / S; v = (v + 0.5) / S
    th = v * math.pi; ph = u * 2 * math.pi
    x = np.sin(th) * np.cos(ph); y = np.sin(th) * np.sin(ph); r = np.sin(th) * (np.cos(th) > 0)
    streak = 0.85 + 0.15 * np.sin(ph * 31) * np.sin(ph * 7 + 1.3)
    col = np.asarray(iris, np.float32) * streak[..., None] * (0.75 + 0.5 * r)[..., None]
    col = lerp3(col, (0.05, 0.05, 0.03), sstep(0.78, 0.92, r) + (np.cos(th) <= 0))
    pup = (np.abs(x) < slit * np.sqrt(np.clip(1 - (y / 0.75) ** 2, 0, 1))) & (np.cos(th) > 0)
    col = np.where(pup[..., None], np.float32(0.01), col)
    hl = np.exp(-(((x - 0.25) ** 2 + (y - 0.3) ** 2) / 0.006)) * (np.cos(th) > 0)
    col = col + hl[..., None] * 0.7
    return tex_mat(name, np.clip(col, 0, 1), None, 0.08, 0.0)


def cone_mesh(items, m, name="teeth", n=6):
    """Slightly curved cones. items: (base, tip, radius, bend_vec)."""
    verts, faces, uvs = [], [], []
    for (b, t, r, bend) in items:
        b = Vector(b); t = Vector(t); bend = Vector(bend)
        d = (t - b); L_ = d.length; dn = d.normalized()
        up = Vector((0, 0, 1)) if abs(dn.z) < 0.9 else Vector((1, 0, 0))
        e1 = dn.cross(up).normalized(); e2 = dn.cross(e1).normalized()
        i0 = len(verts)
        for j, (f, rr) in enumerate(((0.0, 1.0), (0.45, 0.72))):
            c = b + d * f + bend * (f * f)
            for k in range(n):
                a = 2 * math.pi * k / n
                verts.append(c + (e1 * math.cos(a) + e2 * math.sin(a)) * r * rr)
        verts.append(t + bend)
        tip = len(verts) - 1
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((i0 + k, i0 + k2, i0 + n + k2, i0 + n + k)); uvs.append([(k / n, 0), ((k + 1) / n, 0), ((k + 1) / n, 0.5), (k / n, 0.5)])
            faces.append((i0 + n + k, i0 + n + k2, tip)); uvs.append([(k / n, 0.5), ((k + 1) / n, 0.5), (k / n, 1)])
    return LAbuild(verts, faces, uvs, m, name, True)


# ====================================================================== CROCODILE
# Layout (Blender, +Y forward): snout tip y=+1.70, tail tip y=-2.50 (4.2 m); belly ~0.10 above the ground,
# back 0.48, scutes to ~0.54. Parts: body (torso + tail root), tail (pivot at the tail root), head (pivot at
# the neck) with jaw as its child (pivot at the jaw hinge), four sprawling legs (pivots at shoulders / hips).
CR_Y0, CR_Y1 = -2.52, 1.10            # v range of the shared body + tail hide texture
CR_BODY = [  # y, zc, rx, rzt, rzb, ex
    (-1.16, 0.270, 0.165, 0.135, 0.125, 2.3), (-0.96, 0.278, 0.215, 0.152, 0.140, 2.4), (-0.72, 0.284, 0.275, 0.170, 0.160, 2.5),
    (-0.42, 0.290, 0.340, 0.186, 0.180, 2.6), (-0.10, 0.292, 0.372, 0.192, 0.186, 2.7), (0.20, 0.292, 0.362, 0.188, 0.182, 2.7),
    (0.48, 0.296, 0.305, 0.178, 0.166, 2.6), (0.72, 0.300, 0.235, 0.150, 0.140, 2.4), (0.90, 0.300, 0.196, 0.124, 0.118, 2.3),
    (1.06, 0.296, 0.150, 0.092, 0.095, 2.2)]
CR_TAIL = [
    (-0.70, 0.282, 0.200, 0.152, 0.142, 2.3), (-0.95, 0.276, 0.182, 0.150, 0.140, 2.3), (-1.22, 0.262, 0.150, 0.146, 0.132, 2.2),
    (-1.52, 0.236, 0.116, 0.136, 0.116, 2.1), (-1.82, 0.202, 0.082, 0.120, 0.100, 2.0), (-2.10, 0.166, 0.052, 0.096, 0.080, 2.0),
    (-2.34, 0.132, 0.029, 0.066, 0.055, 2.0), (-2.50, 0.110, 0.008, 0.026, 0.022, 2.0)]


def _prof(table, seg=4):
    rows = [(0.0, y, zc, rx, rt, rb, ex) for (y, zc, rx, rt, rb, ex) in table]
    P = catmull(rows, seg)
    order = np.argsort(P[:, 1])
    return P[order]


def _prof_at(P, y):
    return [float(np.interp(y, P[:, 1], P[:, k])) for k in (2, 3, 4, 5, 6)]


def _surf(P, x, y, top=True):
    """Point + normal on a superellipse loft surface at lateral offset x (top or bottom side)."""
    zc, rx, rt, rb, ex = _prof_at(P, y)
    q = min(abs(x) / rx, 0.999)
    rz = rt if top else rb
    s = (1 - q ** ex) ** (1 / ex)
    z = zc + (s if top else -s) * rz
    # normal from the implicit superellipse |x/rx|^ex + |dz/rz|^ex = 1
    gx = ex * q ** (ex - 1) / rx * math.copysign(1, x) if q > 1e-6 else 0.0
    gz = ex * s ** (ex - 1) / rz * (1 if top else -1)
    n = Vector((gx, 0.0, gz)).normalized()
    return Vector((x, y, z)), n


def _ring_u(P, x, y, top=True):
    """sweep's u of the point at lateral offset x (u = 0 at +X mid-height, 0.25 top, 0.75 belly)."""
    zc, rx, rt, rb, ex = _prof_at(P, y)
    c = math.copysign(min(abs(x) / rx, 1.0) ** (ex / 2), x)
    s = math.sqrt(max(0.0, 1 - c * c)) * (1 if top else -1)
    return (math.atan2(s, c) / (2 * math.pi)) % 1.0


def _restamp_uv(o, y0, y1, ushift=0.25):
    """u -> u + ushift (moves the texture seam to the belly midline), v -> position along Y."""
    me = o.data; uvl = me.uv_layers.active.data
    for p in me.polygons:
        for li in p.loop_indices:
            y = me.vertices[me.loops[li].vertex_index].co.y
            uvl[li].uv = (uvl[li].uv.x + ushift, (y - y0) / (y1 - y0))


def _croc_hide(S=1024, seed=1701):
    """Body + tail hide. u' = 0 belly midline, 0.5 spine; v = (y - CR_Y0) / (CR_Y1 - CR_Y0)."""
    Pb = _prof(CR_BODY); Pt = _prof(CR_TAIL)
    v, u = np.mgrid[0:S, 0:S].astype(np.float32)
    u = (u + 0.5) / S; v = (v + 0.5) / S
    Y = CR_Y0 + v * (CR_Y1 - CR_Y0)
    yy = Y[:, 0]
    # circumference along y (body where it exists, the tail behind)
    def circ(P, y):
        zc, rx, rt, rb, ex = _prof_at(P, y)
        return math.pi * (rx + (rt + rb) / 2) * (1.0 + 0.12 * (ex - 2))
    C = np.array([circ(Pt, y) if y < -0.85 else circ(Pb, y) for y in yy], np.float32)[:, None]
    d = np.abs(u - 0.5) * 2                    # 0 spine .. 1 belly midline
    sb = (1 - d) * 0.5 * C                     # metres from the belly midline (around)
    st = d * 0.5 * C                           # metres from the spine
    n1 = fnoise(S, 60, 60, seed); n2 = fnoise(S, 8, 8, seed + 1); n3 = fnoise(S, 180, 140, seed + 2)
    tail = sstep(-0.80, -0.95, Y)
    # --- belly: rectangular ventral scales in transverse rows
    rowl = 0.04 + 0.008 * tail
    by = Y / rowl; bx = sb / 0.036
    fx = bx - np.floor(bx); fy = by - np.floor(by)
    bedge = np.minimum(np.minimum(fx, 1 - fx) * 0.036, np.minimum(fy, 1 - fy) * rowl)
    bplate = sstep(0.0, 0.006, bedge)
    # --- flanks: irregular rounded scales + scattered larger tubercles
    F1, F2, cid, _, _ = cell_at(st / 0.026 + 0.3 * n2 * 0, Y / 0.026, seed + 3)
    fl_edge = sstep(0.02, 0.16, F2 - F1)
    fl_dome = np.clip(1 - F1 * 1.1, 0, 1)
    T1, T2, tid, _, _ = cell_at(st / 0.07, Y / 0.07, seed + 4, jit=0.6)
    tub = np.clip(1 - T1 / 0.32, 0, 1) * (tid > 0.55)
    # --- back: big plates in transverse rows (the 3D scutes sit on them)
    pr = Y / 0.085 + 0.5
    px = st / 0.068 + 0.5
    pfx = px - np.floor(px); pfy = pr - np.floor(pr)
    pedge = np.minimum(np.minimum(pfx, 1 - pfx) * 0.068, np.minimum(pfy, 1 - pfy) * 0.085)
    pplate = sstep(0.0, 0.009, pedge)
    # --- tail: rings of squarish scales all the way round
    tr = Y / 0.056; tc = st / (0.05 * np.clip(C / 0.9, 0.35, 1.0))
    tfx = tc - np.floor(tc); tfy = tr - np.floor(tr)
    tedge = np.minimum(np.minimum(tfx, 1 - tfx), np.minimum(tfy, 1 - tfy))
    tplate = sstep(0.0, 0.12, tedge)
    back_w = sstep(0.42, 0.30, d) * (1 - tail)
    belly_w = sstep(0.70, 0.80, d) * (1 - tail * 0.35)
    flank_w = np.clip(1 - back_w - belly_w, 0, 1) * (1 - tail)
    tail_w = tail * (1 - belly_w)
    h = (back_w * (pplate * 1.0) + flank_w * (fl_dome * 0.9 + fl_edge * 0.4 + tub * 1.2)
         + belly_w * bplate * 0.8 + tail_w * tplate * 1.0) + 0.15 * n2
    # --- colour: dark olive-grey back, olive-tan flanks with dark blotches, cream-yellow belly
    top = np.array((0.20, 0.20, 0.12), np.float32); mid = np.array((0.36, 0.33, 0.17), np.float32)
    low = np.array((0.55, 0.49, 0.30), np.float32); bel = np.array((0.74, 0.68, 0.48), np.float32)
    col = lerp3(top, mid, sstep(0.25, 0.55, d + 0.05 * n1))
    col = lerp3(col, low, sstep(0.55, 0.75, d + 0.04 * n1))
    col = lerp3(col, bel, sstep(0.74, 0.84, d))
    blot = sstep(0.35, 0.9, fnoise(S, 26, 20, seed + 5)) * sstep(0.2, 0.4, d) * (1 - sstep(0.7, 0.8, d))
    col = col * (1 - 0.45 * blot)[..., None]
    band = sstep(0.2, 0.75, np.cos(2 * math.pi * (Y + 0.04 * n1) / 0.21)) * sstep(-0.9, -1.1, Y)   # dark tail bands
    col = col * (1 - 0.5 * band * (1 - sstep(0.72, 0.85, d)))[..., None]
    spk = np.clip(n2 - 1.4, 0, 1)
    col = col * (1 + 0.35 * spk * sstep(0.5, 0.7, d))[..., None]
    # scale relief into the colour: grooves dark, worn tops a touch lighter
    relief = back_w * (pplate - 1) + flank_w * (fl_edge - 1) * 0.8 + belly_w * (bplate - 1) * 0.7 + tail_w * (tplate - 1)
    col = col * (1 + 0.45 * relief)[..., None]
    col = col * (1 + 0.10 * (back_w * pplate + flank_w * fl_dome) * np.clip(n2, -1, 1))[..., None]
    col = col * (0.92 + 0.12 * (n3 * 0.5 + 0.5))[..., None]
    mud = sstep(0.6, 1.4, fnoise(S, 40, 30, seed + 6)) * sstep(0.4, 0.6, d) * sstep(0.8, 0.7, d)
    col = lerp3(col, np.array((0.32, 0.27, 0.19), np.float32) * (1 + 0.1 * n2)[..., None], mud * 0.5)
    return np.clip(col, 0, 1), h


def _croc_head_tex(S=1024, seed=1711, jaw=False):
    """Head / jaw skin. sweep uv: u around (0.25 top, 0.75 bottom), v 0..1 back to snout."""
    v, u = np.mgrid[0:S, 0:S].astype(np.float32)
    u = (u + 0.5) / S; v = (v + 0.5) / S
    dtop = np.abs(((u - 0.25 + 0.5) % 1) - 0.5) * 2      # 0 top .. 1 bottom
    n1 = fnoise(S, 60, 60, seed); n2 = fnoise(S, 6, 6, seed + 1)
    F1, F2, cid, _, _ = cell_at(u * 64, v * 48, seed + 2, px=64)
    sc = sstep(0.02, 0.2, F2 - F1)
    dome = np.clip(1 - F1, 0, 1)
    pits = np.clip(fnoise(S, 2.2, 2.2, seed + 3) - 1.9, 0, 1)      # sensory pits on the jaws
    ridges = np.clip(np.abs(fnoise(S, 3, 40, seed + 4)) - 0.8, 0, 1)
    if not jaw:
        skin = lerp3((0.21, 0.21, 0.13), (0.42, 0.38, 0.22), sstep(0.35, 0.62, dtop + 0.05 * n1))
        palate = lerp3((0.80, 0.68, 0.48), (0.72, 0.52, 0.40), np.clip(n1 * 0.5 + 0.5, 0, 1))
        pal_w = sstep(0.66, 0.74, dtop)
        col = lerp3(skin, palate, pal_w)
        col = col * (1 - 0.35 * sstep(0.62, 0.66, dtop) * (1 - sstep(0.66, 0.70, dtop)))[..., None]   # lip line
        blot = sstep(0.5, 1.1, fnoise(S, 20, 16, seed + 5)) * (1 - pal_w)
        col = col * (1 - 0.35 * blot)[..., None]
        col = col * (1 + (0.32 * (sc - 1) - 0.35 * pits * sstep(0.45, 0.6, dtop) - 0.2 * ridges * sstep(0.4, 0.2, dtop)) * (1 - pal_w))[..., None]
        h = (dome * 0.8 + sc * 0.5 - 1.6 * pits * sstep(0.45, 0.6, dtop) + ridges * 0.8) * (1 - pal_w) + pal_w * (0.3 * n2)
    else:
        # jaw: u 0.25 = inside the mouth (tongue / gums), 0.75 = throat
        skin = lerp3((0.40, 0.36, 0.21), (0.72, 0.66, 0.47), sstep(0.45, 0.75, dtop + 0.04 * n1))
        mouth = lerp3((0.80, 0.66, 0.46), (0.70, 0.50, 0.38), np.clip(n1 * 0.5 + 0.5, 0, 1))
        mo_w = sstep(0.36, 0.28, dtop)
        col = lerp3(skin, mouth, mo_w)
        gy = v * 30; gx = np.abs(dtop - 1) * 18
        fx = gx - np.floor(gx); fy = gy - np.floor(gy)
        gul = sstep(0.0, 0.1, np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy))) * sstep(0.7, 0.8, dtop)
        col = col * (1 + (0.3 * (sc - 1) * (1 - sstep(0.7, 0.8, dtop)) + 0.3 * (gul - 1) * sstep(0.7, 0.8, dtop)
                          - 0.35 * pits * sstep(0.32, 0.45, dtop) * sstep(0.7, 0.6, dtop)) * (1 - mo_w))[..., None]
        h = (dome * 0.7 + sc * 0.5 - 1.4 * pits * sstep(0.32, 0.45, dtop)) * (1 - mo_w) * (1 - sstep(0.7, 0.8, dtop)) \
            + gul * sstep(0.7, 0.8, dtop) * 0.8 + mo_w * 0.3 * n2
    col = col * (0.94 + 0.08 * n2)[..., None]
    return np.clip(col, 0, 1), h


def _croc_leg_tex(S=512, seed=1721):
    v, u = np.mgrid[0:S, 0:S].astype(np.float32)
    u = (u + 0.5) / S; v = (v + 0.5) / S
    dtop = np.abs(((u - 0.25 + 0.5) % 1) - 0.5) * 2
    n1 = fnoise(S, 30, 30, seed); n2 = fnoise(S, 4, 4, seed + 1)
    F1, F2, _, _, _ = cell_at(u * 40, v * 44, seed + 2, px=40)
    sc = sstep(0.03, 0.22, F2 - F1); dome = np.clip(1 - F1, 0, 1)
    col = lerp3((0.22, 0.21, 0.13), (0.62, 0.56, 0.38), sstep(0.35, 0.8, dtop + 0.06 * n1))
    blot = sstep(0.5, 1.2, fnoise(S, 14, 14, seed + 3)) * sstep(0.7, 0.4, dtop)
    col = col * (1 - 0.4 * blot)[..., None] * (1 + 0.35 * (sc - 1))[..., None] * (0.94 + 0.08 * n2)[..., None]
    return np.clip(col, 0, 1), dome * 0.8 + sc * 0.6 + 0.2 * n2


def m_crocodile():
    begin(17)
    rnd = random.Random(1717)
    hide_rgb, hide_h = _croc_hide()
    hide = tex_mat("croc_hide", hide_rgb, hide_h, 0.62, 1.6)
    hr, hh = _croc_head_tex()
    headm = tex_mat("croc_head", hr, hh, 0.58, 1.5)
    jr, jh = _croc_head_tex(512, 1712, jaw=True)
    jawm = tex_mat("croc_jaw", jr, jh, 0.6, 1.3)
    lr, lh = _croc_leg_tex()
    legm = tex_mat("croc_leg", lr, lh, 0.65, 1.5)
    tooth = LAplain("croc_teeth", (0.86, 0.80, 0.62), 0.35, var=0.08)
    claw = LAplain("croc_claw", (0.10, 0.09, 0.07), 0.4)
    eye = slit_eye_mat("croc_eye", (0.50, 0.50, 0.20))
    pupil = LAplain("croc_pupil", (0.03, 0.025, 0.02), 0.3)
    Pb = _prof(CR_BODY); Pt = _prof(CR_TAIL)

    def hide_uv(p):
        """uv of the shared hide at a 3D point near the body/tail surface."""
        P = Pt if p.y < -0.85 else Pb
        top = p.z >= _prof_at(P, p.y)[0]
        return (_ring_u(P, p.x, p.y, top) + 0.25, (p.y - CR_Y0) / (CR_Y1 - CR_Y0))

    # ---------------- body: torso + tail root, flat belly that bulges a little to the sides
    def belly(t, j, pts):
        out = []
        for (x, z) in pts:
            if z < 0:
                x *= 1 + 0.06 * min(1.0, -z / 0.12)
            out.append((x, z))
        return out
    ctrl = [(0, y, zc, rx, rt, rb, ex) for (y, zc, rx, rt, rb, ex) in CR_BODY]
    body = sweep(ctrl, 24, hide, "torso", seg=4, ring_fn=belly, vnorm=True)
    _restamp_uv(body, CR_Y0, CR_Y1)
    parts = [body]
    # dorsal osteoderms: transverse rows of keeled plates from the nuchal shield to the hips
    items = []
    y = 0.50
    while y > -0.98:
        zc, rx, rt, rb, ex = _prof_at(Pb, y)
        ncol = 3 if (y > 0.38 or y < -0.80) else 4 if (y > 0.22 or y < -0.62) else 5
        for k in range(ncol):
            xo = (0.034 + k * 0.066) * (rx / 0.36) ** 0.25
            for sx in (-1, 1):
                p, n = _surf(Pb, sx * xo, y + rnd.uniform(-0.006, 0.006))
                hgt = (0.026 if k < 2 else 0.02 if k < 3 else 0.014) * rnd.uniform(0.85, 1.1)
                items.append((p, n, (0, 1, 0), 0.029 - 0.002 * k, 0.04, hgt, 0.008))
        y -= 0.085
    # nuchal shield: 2 x 2 large scutes on the neck + a pair of small post-occipitals
    for (xo, yo, w, l, hg) in ((0.045, 0.73, 0.034, 0.04, 0.034), (0.115, 0.71, 0.028, 0.034, 0.026), (0.05, 0.63, 0.034, 0.04, 0.03),
                               (0.05, 0.86, 0.02, 0.024, 0.018)):
        for sx in (-1, 1):
            p, n = _surf(Pb, sx * xo, yo)
            items.append((p, n, (0, 1, 0), w, l, hg, 0.008))
    parts.append(keel_mesh(items, hide, "scutes", hide_uv))
    part("body", parts, (0, 0, 0))

    # ---------------- tail: compressed, double crest of upright scutes merging into one
    ctrl = [(0, y, zc, rx, rt, rb, ex) for (y, zc, rx, rt, rb, ex) in CR_TAIL]
    tl = sweep(ctrl, 22, hide, "tail_s", seg=4, vnorm=True)
    _restamp_uv(tl, CR_Y0, CR_Y1)
    parts = [tl]
    crest = []
    y = -0.86
    while y > -2.44:
        zc, rx, rt, rb, ex = _prof_at(Pt, y)
        double = y > -1.78
        f = (y + 2.5) / 1.64
        hgt = 0.026 + 0.03 * min(1.0, f * 1.3)
        for sx in ((-1, 1) if double else (0,)):
            xo = sx * min(0.042, rx * 0.42)
            p, n = _surf(Pt, xo, y)
            nn = Vector((sx * 0.3, 0, 1)).normalized() if double else Vector((0, 0, 1))
            crest.append((p, nn, (0, 1, 0), 0.007 + 0.004 * f, 0.03, hgt, 0.008))
        for sx in (-1, 1):   # lateral row of small keels
            p, n = _surf(Pt, sx * rx * 0.72, y - 0.024)
            crest.append((p, n, (0, 1, 0), 0.012, 0.02, 0.007, 0.004))
        y -= 0.058 if double else 0.052
    parts.append(keel_mesh(crest, hide, "crest", hide_uv))
    part("tail", parts, (0, -0.85, 0.28))

    # ---------------- head (upper jaw + skull). Pivot at the neck.
    HD = [  # y, zc, rx, rzt, rzb, ex
        (0.86, 0.300, 0.180, 0.116, 0.100, 2.3), (0.95, 0.300, 0.198, 0.118, 0.080, 2.4), (1.03, 0.299, 0.200, 0.112, 0.066, 2.5), (1.10, 0.296, 0.196, 0.100, 0.058, 2.6),
        (1.22, 0.288, 0.172, 0.080, 0.046, 2.6), (1.36, 0.279, 0.146, 0.064, 0.038, 2.6), (1.48, 0.273, 0.126, 0.055, 0.034, 2.6),
        (1.56, 0.272, 0.120, 0.053, 0.033, 2.6), (1.62, 0.272, 0.124, 0.054, 0.033, 2.6), (1.672, 0.271, 0.100, 0.047, 0.030, 2.5),
        (1.702, 0.268, 0.050, 0.030, 0.022, 2.2)]
    Ph = _prof(HD)
    hs = sweep([(0, y, zc, rx, rt, rb, ex) for (y, zc, rx, rt, rb, ex) in HD], 24, headm, "skull", seg=4, vnorm=True)
    parts = [hs]
    hv = lambda y: (y - 0.86) / 0.84          # head texture v at a given y
    def skin_bit(o, y, top=True):
        return uv_patch(o, 0.2 if top else 0.05, hv(y) - 0.03, 0.1, 0.06)
    # raised orbits, eyes with vertical pupils, heavy upper lids, ear flaps, pre-orbital ridges
    for sx in (-1, 1):
        p, n = _surf(Ph, sx * 0.072, 1.075)
        orb = ellipsoid(0.042, (0, 0, 0), (1.0, 1.3, 0.42), headm, 10, 6, "orbit")
        orient(orb, p + Vector((0, 0, 0.0)), (0, 1, 0), (sx * 0.3, 0, 1)); parts.append(skin_bit(orb, 1.075))
        gaze = Vector((sx * 0.85, 0.35, 0.45)).normalized()
        ec = p + Vector((sx * 0.016, 0.006, 0.017))
        eb = ellipsoid(0.021, (0, 0, 0), (1, 1, 1), eye, 12, 8, "eye")
        upv = Vector((0, 0, 1)) - gaze * gaze.z
        orient(eb, ec, upv, gaze); parts.append(eb)
        lid = ellipsoid(0.025, (0, 0, 0), (0.9, 1.15, 0.34), headm, 10, 6, "lid")
        orient(lid, ec + Vector((-sx * 0.004, -0.003, 0.0165)), (0, 1, 0), (sx * 0.45, 0, 1)); parts.append(skin_bit(lid, 1.08))
        q, qn = _surf(Ph, sx * 0.118, 1.0)
        ear = ellipsoid(0.03, (0, 0, 0), (0.45, 1.0, 0.18), headm, 8, 4, "ear")
        orient(ear, q + Vector((0, 0, 0.004)), (0, 1, 0), qn); parts.append(skin_bit(ear, 1.0))
        rpts = []
        for yy in (1.14, 1.24, 1.34, 1.44):
            q, qn = _surf(Ph, sx * (0.055 - (yy - 1.14) * 0.06), yy)
            rpts.append(q - qn * 0.003)
        rg = sweep([(q.x, q.y, q.z, w0, w0 * 0.55, w0 * 0.55) for q, w0 in zip(rpts, (0.011, 0.009, 0.007, 0.003))], 6, headm, "ridge", seg=3)
        parts.append(skin_bit(rg, 1.3))
    # nostril mound on the snout tip with two crescent nostrils
    q, qn = _surf(Ph, 0.0, 1.648)
    nm = ellipsoid(0.042, (0, 0, 0), (1.0, 0.85, 0.3), headm, 10, 6, "nares"); orient(nm, q - qn * 0.004, (0, 1, 0), qn)
    parts.append(skin_bit(nm, 1.64))
    for sx in (-1, 1):
        nn = ellipsoid(0.011, (0, 0, 0), (0.35, 1.0, 0.3), pupil, 8, 4, "nostril")
        orient(nn, q + qn * 0.0085 + Vector((sx * 0.015, 0.004, 0)), (sx * 0.4, 1, 0), qn); parts.append(nn)
    # upper teeth along the jaw margin, a few long ones overlapping the lower jaw
    teeth = []
    ys = [1.668, 1.64, 1.605, 1.565, 1.52, 1.475, 1.43, 1.385, 1.34, 1.295, 1.25, 1.205, 1.16, 1.12]
    for i, yt in enumerate(ys):
        zc, rx, rt, rb, ex = _prof_at(Ph, yt)
        L_ = 0.024 + (0.016 if i in (3, 4, 9) else 0.0) - 0.008 * (i > 10)
        for sx in (-1, 1):
            b = Vector((sx * rx * 0.88, yt, zc - rb * 0.6))
            teeth.append((b, b + Vector((sx * 0.004, 0.002, -L_)), 0.0062 + 0.002 * (L_ > 0.03), Vector((sx * 0.002, -0.003, 0))))
    parts.append(cone_mesh(teeth, tooth, "uteeth", 5))
    head = part("head", parts, (0, 1.0, 0.30))

    # ---------------- lower jaw (child of the head; pivot at the jaw hinge behind the eyes)
    JW = [(0.93, 0.212, 0.184, 0.028, 0.050, 2.3), (1.02, 0.206, 0.190, 0.030, 0.062, 2.5), (1.14, 0.210, 0.172, 0.026, 0.052, 2.6),
          (1.28, 0.216, 0.146, 0.023, 0.042, 2.6), (1.42, 0.220, 0.122, 0.020, 0.034, 2.6), (1.54, 0.222, 0.112, 0.019, 0.030, 2.6),
          (1.62, 0.224, 0.115, 0.019, 0.029, 2.6), (1.672, 0.226, 0.092, 0.017, 0.024, 2.5), (1.698, 0.227, 0.044, 0.012, 0.014, 2.2)]
    Pj = _prof(JW)
    js = sweep([(0, y, zc, rx, rt, rb, ex) for (y, zc, rx, rt, rb, ex) in JW], 22, jawm, "jaw_s", seg=4, vnorm=True)
    parts = [js]
    tg = sweep([(0, 1.0, 0.232, 0.13, 0.012, 0.01), (0, 1.2, 0.236, 0.12, 0.012, 0.01), (0, 1.4, 0.238, 0.08, 0.01, 0.008),
                (0, 1.5, 0.238, 0.035, 0.006, 0.006)], 10, jawm, "tongue", seg=3, vnorm=True)
    parts.append(uv_patch(tg, 0.22, 0.2, 0.06, 0.6))
    teeth = []
    ys = [1.675, 1.648, 1.612, 1.572, 1.532, 1.492, 1.452, 1.412, 1.372, 1.332, 1.292, 1.252, 1.212, 1.172]
    for i, yt in enumerate(ys):
        zc, rx, rt, rb, ex = _prof_at(Pj, yt)
        L_ = 0.022 + (0.018 if i in (0, 3) else 0.0) - 0.007 * (i > 10)
        for sx in (-1, 1):
            out = 1.02 if i == 3 else 0.86
            b = Vector((sx * rx * out, yt, zc + rt * 0.4))
            teeth.append((b, b + Vector((sx * 0.004 * (i == 3), 0.002, L_)), 0.006 + 0.002 * (L_ > 0.03), Vector((sx * 0.002, -0.003, 0))))
    parts.append(cone_mesh(teeth, tooth, "lteeth", 5))
    jaw = part("jaw", parts, (0, 0.97, 0.235))
    jaw.parent = head
    jaw.matrix_parent_inverse = Matrix.Identity(4)
    jaw.location = (0, 0.97 - 1.0, 0.235 - 0.30)

    # ---------------- legs: short, thick, sprawling; clawed hands (5 fingers), webbed hind feet (4 toes)
    def digits(base, dirs, lens, r0, webbed=False, claws=3):
        out = []; tips = []
        for k, (dv, ln) in enumerate(zip(dirs, lens)):
            d = Vector(dv).normalized()
            p0 = base; p1 = base + d * ln * 0.45 + Vector((0, 0, 0.01)); p2 = base + d * ln * 0.85 + Vector((0, 0, 0.003)); p3 = base + d * ln
            p3.z = 0.007
            rr = r0 * (1.0 if k < 3 else 0.85)
            dg = sweep([(p.x, p.y, p.z, w0, w0 * 0.7, w0 * 0.7) for p, w0 in zip((p0, p1, p2, p3), (rr * 1.3, rr, rr * 0.8, rr * 0.55))],
                       6, legm, "digit", seg=2, up=(0, 0, 1), vnorm=True)
            out.append(dg); tips.append(p3)
            if k < claws:
                cb = p3 - d * 0.004
                out.append(cone_mesh([(cb + Vector((0, 0, 0.003)), cb + d * 0.026 + Vector((0, 0, -0.004)), rr * 0.55, Vector((0, 0, -0.003)))], claw, "claw", 5))
        if webbed:
            for k in range(len(tips) - 1):
                a, b = tips[k], tips[k + 1]
                ma = base.lerp(a, 0.75); mb = base.lerp(b, 0.75)
                verts = [base + Vector((0, 0, 0.01)), ma + Vector((0, 0, 0.007)), mb + Vector((0, 0, 0.007)),
                         (ma + mb) * 0.5 + (base - (ma + mb) * 0.5) * 0.22 + Vector((0, 0, 0.007))]
                w = LAbuild(verts, [(0, 1, 3), (0, 3, 2)], [[(0.2, 0.7), (0.3, 0.7), (0.25, 0.75)], [(0.2, 0.7), (0.25, 0.75), (0.2, 0.8)]], legm, "web", True)
                sd = w.modifiers.new("sd", "SOLIDIFY"); sd.thickness = 0.004
                out.append(w)
        return out
    for nm, sx, front in (("leg_fl", 1, True), ("leg_fr", -1, True), ("leg_bl", 1, False), ("leg_br", -1, False)):
        if front:
            piv = Vector((sx * 0.24, 0.50, 0.25))
            P = [(0.15, 0.50, 0.25, 0.08), (0.27, 0.49, 0.235, 0.082), (0.37, 0.475, 0.205, 0.07), (0.43, 0.48, 0.165, 0.058),
                 (0.455, 0.52, 0.11, 0.05), (0.47, 0.56, 0.055, 0.043), (0.475, 0.575, 0.035, 0.04)]
            hand = Vector((sx * 0.48, 0.59, 0.02))
            dirs = [(sx * -0.4, 1, 0), (sx * 0.0, 1, 0), (sx * 0.45, 1, 0), (sx * 0.95, 0.6, 0), (sx * 1, -0.05, 0)]
            lens = [0.08, 0.095, 0.09, 0.08, 0.065]
            webbed = False; r0 = 0.013
        else:
            piv = Vector((sx * 0.24, -0.62, 0.25))
            P = [(0.13, -0.60, 0.26, 0.10), (0.28, -0.625, 0.245, 0.105), (0.40, -0.62, 0.21, 0.085), (0.47, -0.61, 0.165, 0.066),
                 (0.505, -0.645, 0.105, 0.056), (0.525, -0.695, 0.05, 0.047), (0.53, -0.71, 0.034, 0.043)]
            hand = Vector((sx * 0.54, -0.68, 0.018))
            dirs = [(sx * -0.25, 1, 0), (sx * 0.12, 1, 0), (sx * 0.5, 1, 0), (sx * 0.92, 0.7, 0)]
            lens = [0.13, 0.155, 0.15, 0.125]
            webbed = True; r0 = 0.015
        ctrlL = [(sx * x, y, z, r, r * 0.88, r * 0.88) for (x, y, z, r) in P]
        lg = sweep(ctrlL, 10, legm, nm + "_s", seg=3, up=(0, 0, 1), vnorm=True)
        parts = [lg]
        sole = ellipsoid(0.055 if front else 0.075, (0, 0, 0), (0.78, 1.0, 0.3), legm, 10, 6, "sole")
        orient(sole, hand + Vector((0, 0.012 if front else 0.025, 0.004)), (0, 1, 0), (0, 0, 1)); parts.append(uv_patch(sole, 0.7, 0.85, 0.1, 0.1))
        if not front:   # heel
            hl = ellipsoid(0.042, (sx * 0.535, -0.735, 0.03), (0.85, 1.2, 0.6), legm, 10, 6, "heel")
            parts.append(uv_patch(hl, 0.2, 0.85, 0.1, 0.1))
        parts += digits(hand + Vector((0, 0.035 if front else 0.055, 0.004)), dirs, lens, r0, webbed)
        part(nm, parts, piv)
    print("TRIS crocodile", tris_now())
    export("crocodile")


# ====================================================================== GIANT GROUPER
# One merged mesh, one painted atlas material (the swim shader keeps albedo / roughness / metallic only).
# 2.2 m: caudal fin edge y=-1.10, protruding lower lip y=+1.10, body centre on the origin.
def m_grouper():
    begin(18)
    Atlas, atlas_mat, body_loft, fin2, eye_ball = SC["Atlas"], SC["atlas_mat"], SC["body_loft"], SC["fin2"], SC["eye_ball"]
    uvgrid, fbm, mix, solid, eye_paint, st_at = SC["uvgrid"], SC["fbm"], SC["mix"], SC["solid"], SC["eye_paint"], SC["st_at"]
    A = Atlas(1024, 1024)
    R_BODY = (0, 0.5, 1, 1); R_JAW = (0, 0.375, 0.5, 0.5); R_DORS = (0, 0.125, 0.5, 0.375); R_CAUD = (0.5, 0.125, 1, 0.375)
    R_PEC = (0.5, 0.375, 0.875, 0.5); R_EYE = (0.875, 0.375, 1, 0.5); R_MOUTH = (0, 0, 0.25, 0.125); R_ANAL = (0.25, 0, 0.625, 0.125)
    R_LIP = (0.625, 0, 1, 0.125)
    Y0, Y1 = -0.80, 1.05
    def body_tex(H, W):
        U, V = uvgrid(H, W)
        y = Y0 + (Y1 - Y0) * U
        n = fbm(H, W, 3, 10, 1801); n2 = fbm(H, W, 16, 60, 1802); n3 = fbm(H, W, 40, 160, 1803)
        c = mix((0.50, 0.47, 0.38), (0.38, 0.36, 0.28), sstep(0.15, 0.45, V))            # pale buff-grey belly
        c = mix(c, (0.31, 0.29, 0.21), sstep(0.45, 0.75, V + 0.06 * (n - 0.5)))          # brown-olive flanks
        c = mix(c, (0.19, 0.18, 0.13), sstep(0.78, 0.98, V))                              # dark back
        # big irregular dark blotches in rough vertical bands, broken by noise
        band = np.cos(2 * math.pi * (y / 0.36 + 0.15 * (n - 0.5) + 0.25 * V))
        bl = sstep(0.25, 0.75, band * 0.6 + (n2 - 0.5) * 1.6) * sstep(0.18, 0.4, V)
        c = c * (1 - 0.42 * bl)[..., None]
        # pale scattered spots and dark freckles on the head
        rng = np.random.default_rng(1804)
        spots = np.zeros_like(U)
        for k in range(70):
            su, sv = rng.uniform(0.05, 0.95), rng.uniform(0.25, 0.95)
            r = rng.uniform(0.005, 0.011)
            d = np.hypot((U - su) * 1.9, V - sv) / r
            spots = np.maximum(spots, sstep(1.0, 0.5, d) * rng.uniform(0.4, 0.9))
        c = mix(c, (0.62, 0.60, 0.48), spots * 0.35)
        fr = sstep(0.62, 0.8, n3) * sstep(0.55, 0.75, y) * sstep(0.3, 0.5, V)
        c = c * (1 - 0.45 * fr)[..., None]
        # --- M18 gill cover: no hard ring line round the body (it read as a mesh seam). The operculum edge is a
        # curve on the side of the head only (bulging back at mid height, fading out before the back and the
        # throat), drawn as a soft shadow on the body behind it and a faint pale lip on the cover; the
        # preopercle is just a slight shading arc.
        vm = sstep(0.18, 0.3, V) * sstep(0.64, 0.54, V)
        dv_ = V - 0.42
        dg = y - (0.405 + np.where(dv_ > 0, 0.9, 3.0) * dv_ ** 2 + 0.004 * (n - 0.5))
        shade = np.exp(-(np.minimum(dg, 0.0) / 0.035) ** 2) * (dg < 0) * vm
        lip = np.exp(-((dg - 0.008) / 0.008) ** 2) * vm
        c = c * (1 - 0.05 * shade)[..., None]
        c = mix(c, (0.50, 0.47, 0.38), lip * 0.02)
        dp = y - (0.53 + 0.7 * (V - 0.45) ** 2)
        c = c * (1 - 0.04 * np.exp(-(dp / 0.02) ** 2) * sstep(0.2, 0.3, V) * sstep(0.62, 0.52, V))[..., None]
        mx_ = np.exp(-((V - 0.40 - 0.6 * (y - 0.9) ** 2) / 0.02) ** 2) * sstep(0.68, 0.76, y) * sstep(1.02, 0.95, y)
        c = mix(c, (0.48, 0.45, 0.36), mx_ * 0.6)
        # dark mouth line where the lips meet, pale upper lip
        mouth = np.exp(-((V - 0.30) / 0.018) ** 2) * sstep(0.8, 0.9, y)
        c = mix(c, (0.10, 0.08, 0.07), mouth * 0.85)
        c = mix(c, (0.62, 0.58, 0.46), np.exp(-((V - 0.34) / 0.02) ** 2) * sstep(0.84, 0.92, y) * 0.6)
        # lateral line
        c = c * (1 - 0.12 * np.exp(-((V - 0.70 + 0.05 * U) / 0.008) ** 2) * sstep(0.95, 0.85, U))[..., None]
        # small ctenoid scales: diagonal lattice, finer on the head
        sc = np.abs(np.sin(U * 420 + V * 160)) * np.abs(np.sin(U * 420 - V * 160))
        c = c * (0.9 + 0.1 * sc[..., None] * (1 - sstep(0.75, 0.85, U))[..., None])
        return c * (0.92 + 0.12 * n2[..., None])
    def jaw_tex(H, W):
        U, V = uvgrid(H, W)
        n = fbm(H, W, 3, 8, 1805)
        c = mix((0.46, 0.43, 0.35), (0.29, 0.28, 0.21), sstep(0.25, 0.7, V + 0.1 * (n - 0.5)))
        c = mix(c, (0.52, 0.49, 0.40), sstep(0.85, 0.95, V) * sstep(0.3, 0.6, U))     # thick pale lip
        return c
    def fin_tex(base, edge, rays, seed, origin=None, lean=0.0):
        def f(H, W):
            U, V = uvgrid(H, W)
            c = SC["fin_rays"](base, edge, rays, lean=lean, origin=origin, seed=seed, tip=(0.62, 0.55, 0.30), tipw=0.14)(H, W)
            rng = np.random.default_rng(seed)
            for k in range(70):
                su, sv = rng.random(), rng.random()
                r = rng.uniform(0.012, 0.03)
                d = np.hypot(U - su, (V - sv) * 1.2) / r
                c = c * (1 - 0.4 * sstep(1.0, 0.5, d))[..., None]
            return c
        return f
    A.paint(R_BODY, body_tex); A.paint(R_JAW, jaw_tex)
    A.paint(R_DORS, fin_tex((0.24, 0.23, 0.16), (0.30, 0.28, 0.18), 30, 1806, lean=0.3))
    A.paint(R_CAUD, fin_tex((0.24, 0.23, 0.16), (0.30, 0.28, 0.17), 14, 1807, origin=(0.5, -0.3)))
    A.paint(R_PEC, fin_tex((0.34, 0.32, 0.22), (0.40, 0.36, 0.22), 10, 1808, origin=(0.5, -0.2)))
    A.paint(R_ANAL, fin_tex((0.26, 0.25, 0.17), (0.32, 0.29, 0.18), 18, 1809, lean=0.4))
    A.paint(R_EYE, eye_paint((0.55, 0.42, 0.18), ir=0.8)); A.paint(R_MOUTH, solid((0.25, 0.12, 0.10)))
    A.paint(R_LIP, solid((0.47, 0.44, 0.36)))
    m = atlas_mat("grouper_skin", A, 0.55, 0.05, 0.7); SC["_CUR_MAT"][0] = m
    ctrl = [(-0.80, 0, 0.0, 0.062, 0.105, 0.100), (-0.70, 0, 0.0, 0.076, 0.13, 0.122), (-0.56, 0, 0.0, 0.112, 0.19, 0.176),
            (-0.38, 0, 0.0, 0.152, 0.240, 0.222), (-0.18, 0, 0.0, 0.196, 0.30, 0.28), (0.02, 0, 0.0, 0.222, 0.33, 0.31),
            (0.22, 0, 0.0, 0.232, 0.33, 0.31), (0.40, 0, 0.0, 0.232, 0.31, 0.30), (0.55, 0, -0.005, 0.226, 0.275, 0.285),
            (0.70, 0, -0.01, 0.212, 0.232, 0.255), (0.82, 0, -0.012, 0.192, 0.19, 0.215), (0.92, 0, -0.015, 0.165, 0.145, 0.170),
            (0.99, 0, -0.02, 0.128, 0.102, 0.118), (1.035, 0, -0.025, 0.08, 0.058, 0.072)]
    st = [tuple(r) for r in catmull(ctrl, 2)]
    body_loft(st, 24, A, R_BODY, m, "body", nose=(0, 1.05, -0.012))
    # protruding lower jaw with a heavy lip; mouth lining behind it
    # --- M18: the jaw grows out of the throat (two tapering rows inside the body) instead of starting with a
    # full-size cut at y = 0.58, which showed as a seam ring round the lower half behind the head
    jw = [(0.40, 0, -0.17, 0.08, 0.025, 0.035), (0.49, 0, -0.19, 0.135, 0.04, 0.065),
          (0.58, 0, -0.205, 0.17, 0.05, 0.085), (0.72, 0, -0.19, 0.168, 0.05, 0.082), (0.86, 0, -0.165, 0.152, 0.048, 0.07),
          (0.96, 0, -0.135, 0.125, 0.044, 0.058), (1.035, 0, -0.108, 0.088, 0.04, 0.046), (1.075, 0, -0.096, 0.045, 0.028, 0.03)]
    body_loft([tuple(r) for r in catmull(jw, 2)], 18, A, R_JAW, m, "jaw", nose=(0, 1.09, -0.094))
    lip = [(0.70, 0, -0.106, 0.12, 0.01, 0.008), (0.80, 0, -0.1, 0.17, 0.024, 0.02), (0.92, 0, -0.088, 0.14, 0.026, 0.022), (1.0, 0, -0.076, 0.104, 0.026, 0.022), (1.05, 0, -0.068, 0.056, 0.022, 0.02)]
    body_loft([tuple(r) for r in catmull(lip, 2)], 14, A, R_LIP, m, "upper_lip", nose=(0, 1.068, -0.066))
    mo = [(0.86, 0, -0.112, 0.13, 0.014, 0.012), (0.96, 0, -0.1, 0.1, 0.014, 0.012), (1.04, 0, -0.09, 0.055, 0.012, 0.01)]
    body_loft(mo, 10, A, R_MOUTH, m, "mouth")
    X = (1, 0, 0)
    def back(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc + rt
    def belly(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc - rb
    # dorsal: 11 spines with a notched membrane, then the tall rounded soft-rayed lobe
    top = []
    for i in range(11):
        y = 0.46 - i * 0.05
        h = 0.07 + 0.05 * math.sin(min(1.0, i / 4.0) * math.pi / 2)
        top.append((y, back(y) + h)); top.append((y - 0.025, back(y - 0.025) + h * 0.72))
    for y, h in ((-0.08, 0.15), (-0.16, 0.19), (-0.26, 0.21), (-0.36, 0.205), (-0.45, 0.18), (-0.53, 0.14), (-0.59, 0.09), (-0.63, 0.04)):
        top.append((y, back(y) + h))
    top.append((-0.65, back(-0.62) + 0.005))
    base = [(-0.62, back(-0.62) - 0.04), (-0.35, back(-0.35) - 0.05), (0.0, back(0.0) - 0.05), (0.3, back(0.3) - 0.05), (0.47, back(0.47) - 0.04)]
    fin2(top + base, (-0.2, back(-0.2) + 0.06), 0.022, (0, 0, 0), (0, 1, 0), (0, 0, 1), X, A, R_DORS, K=3, name="dorsal")
    # caudal: broad, rounded fan
    cau = []
    for k in range(15):
        a = math.pi * (0.5 - k / 14)        # top -> bottom
        p_ = math.sin(a) * 0.29; q_ = 0.03 + math.cos(a) * 0.27 + 0.02
        cau.append((p_, q_))
    cau = [(0.07, 0.0)] + cau[::-1] + [(-0.07, 0.0)]
    cau = [(p_, q_) for (p_, q_) in cau]
    fin2(cau, (0.0, 0.08), 0.02, (0, -0.76, 0.0), (0, 0, 1), (0, -1, 0), X, A, R_CAUD, K=3, name="caudal")
    # anal: rounded lobe under the tail stock
    an = [(-0.30, belly(-0.30) + 0.03), (-0.33, belly(-0.33) - 0.06), (-0.38, belly(-0.38) - 0.13), (-0.45, belly(-0.45) - 0.17),
          (-0.53, belly(-0.53) - 0.16), (-0.59, belly(-0.59) - 0.11), (-0.63, belly(-0.63) - 0.04), (-0.62, belly(-0.62) + 0.03), (-0.45, belly(-0.45) + 0.04)]
    an = [(y, -z) for (y, z) in an]
    fin2(an, (-0.47, -belly(-0.47) + 0.06), 0.02, (0, 0, 0), (0, 1, 0), (0, 0, -1), X, A, R_ANAL, K=2, name="anal")
    for sx in (-1, 1):
        # pectoral: big rounded paddle on the lower flank
        qd = Vector((sx * 0.55, -1, -0.15)).normalized(); nd = Vector((0, 0, 1)).cross(qd).normalized()
        pec = [(-0.06, -0.01), (0.06, -0.01), (0.10, 0.06), (0.12, 0.13), (0.11, 0.2), (0.07, 0.25), (0.0, 0.27), (-0.07, 0.24),
               (-0.10, 0.17), (-0.10, 0.09), (-0.085, 0.03)]
        fin2(pec, (0.0, 0.06), 0.016, (sx * 0.19, 0.42, -0.08), (0, 0, 1), qd, nd, A, R_PEC, K=2, name="pect")
        # pelvic: rounded, under the throat
        qd = Vector((sx * 0.3, -1, -0.35)).normalized()
        pel = [(-0.04, -0.01), (0.04, -0.01), (0.06, 0.06), (0.05, 0.13), (0.0, 0.17), (-0.05, 0.13), (-0.06, 0.06)]
        fin2(pel, (0.0, 0.05), 0.014, (sx * 0.07, 0.36, belly(0.36) + 0.03), Vector((0, 0.2, 1)).cross(qd).normalized(), qd, (1, 0, 0), A, R_PEC,
             K=2, name="pelvic")
        xc_, zc_, rx_, rt_, rb_ = st_at(st, 0.735)
        ez = 0.09; ca = min(0.95, (ez - zc_) / rt_); ex_ = rx_ * math.sqrt(1 - ca * ca)
        eye_ball((sx * (ex_ - 0.012), 0.735, ez), 0.03, (sx * 1, 0.3, 0.35), A, R_EYE, scale=(1, 1, 0.9), name="eye")
        # bony ridge over the eye
        SC["tube_uv"]([(sx * (ex_ - 0.03), 0.70, ez + 0.03), (sx * (ex_ - 0.018), 0.735, ez + 0.036), (sx * (ex_ - 0.03), 0.77, ez + 0.03)],
                      0.012, A, R_JAW, 6, name="brow")
    print("TRIS grouper", tris_now())
    everything_joined("grouper"); export("grouper")


# ====================================================================== GIANT OCTOPUS
# One merged mesh, one painted atlas material. Origin = centre of the arm crown on the seabed, eyes face +Y,
# mantle rises up and back (-Y), 8 arms (~1.65 m) lie in the XY plane (span ~3.5 m), suckers underneath.
def m_octopus():
    begin(19)
    rnd = random.Random(1919)
    Atlas, atlas_mat, body_loft, eye_ball, uvgrid, fbm, mix = SC["Atlas"], SC["atlas_mat"], SC["body_loft"], SC["eye_ball"], SC["uvgrid"], SC["fbm"], SC["mix"]
    mkm = SC["mk"]
    A = Atlas(1024, 1024)
    R_SKIN = (0, 0.5, 1, 1); R_ARM = (0, 0.25, 1, 0.5); R_SUCK = (0, 0, 0.25, 0.25); R_EYE = (0.25, 0, 0.5, 0.25); R_WEB = (0.5, 0, 1, 0.25)
    def skin_tex(H, W, seed=1901, under=(0.78, 0.58, 0.48), streak=1.0):
        U, V = uvgrid(H, W)
        n = fbm(H, W, 4, 8, seed); n2 = fbm(H, W, 20, 40, seed + 1)
        d1, d2, cid = SC["cellular"](H, W, 26, 52 * streak, seed + 2)
        net = np.exp(-((d2 - d1) / 0.07) ** 2)                      # dark reticulated network between patches
        c = mix(under, (0.52, 0.22, 0.14), sstep(0.25, 0.55, V + 0.1 * (n - 0.5)))
        c = mix(c, (0.40, 0.15, 0.09), sstep(0.6, 0.9, V) * (0.6 + 0.4 * n))
        patch = (cid % 7) / 6.0
        c = c * (0.85 + 0.25 * patch)[..., None]
        c = c * (1 - 0.3 * net * sstep(0.2, 0.45, V))[..., None]
        pap = np.clip((1 - d1 / 0.35), 0, 1) ** 2 * ((cid % 5) == 0)   # pale papillae
        c = mix(c, (0.80, 0.62, 0.52), pap * 0.55 * sstep(0.3, 0.5, V))
        c = c * (0.9 + 0.15 * n2)[..., None]
        return c
    def arm_tex(H, W):
        U, V = uvgrid(H, W)
        c = skin_tex(H, W, 1903, under=(0.86, 0.70, 0.60), streak=3.0)
        c = mix(c, (0.84, 0.68, 0.58), sstep(0.32, 0.18, V))                     # pale underside
        return c * (1 - 0.25 * sstep(0.6, 1.0, U))[..., None] + 0.0
    def suck_tex(H, W):
        U, V = uvgrid(H, W)
        r = np.hypot(U - 0.5, V - 0.5) * 2
        c = mix((0.92, 0.80, 0.70), (0.80, 0.62, 0.52), sstep(0.2, 0.9, r))
        rings = np.cos(r * 40) * 0.5 + 0.5
        c = c * (0.92 + 0.08 * rings)[..., None]
        return mix(c, (0.48, 0.28, 0.22), sstep(0.32, 0.12, r))
    def eye_tex(H, W):
        U, V = uvgrid(H, W)
        x = (U - 0.5) * 2; y = (V - 0.5) * 2; r = np.hypot(x, y)
        ang = np.arctan2(y, x)
        c = np.asarray((0.80, 0.62, 0.22), np.float32) * (0.8 + 0.2 * np.sin(ang * 29))[..., None]
        c = mix(c, (0.45, 0.20, 0.10), sstep(0.7, 0.95, r))
        pup = (np.abs(y) < 0.13 * np.clip(1 - (x / 0.55) ** 2, 0, 1) ** 0.3 + 0.0) & (np.abs(x) < 0.55)
        c = np.where(pup[..., None], np.float32(0.02), c)
        hl = np.exp(-((x + 0.25) ** 2 + (y - 0.3) ** 2) / 0.01)
        return c + hl[..., None] * 0.6
    A.paint(R_SKIN, skin_tex); A.paint(R_ARM, arm_tex); A.paint(R_SUCK, suck_tex); A.paint(R_EYE, eye_tex)
    A.paint(R_WEB, lambda H, W: skin_tex(H, W, 1905, under=(0.80, 0.60, 0.50)))
    m = atlas_mat("octopus_skin", A, 0.45, 0.0, 1.0); SC["_CUR_MAT"][0] = m

    def remap(o, reg, f=None):
        uvl = o.data.uv_layers.active.data
        for l in uvl:
            u, v = l.uv
            if f: u, v = f(u, v)
            l.uv = A.map(reg, u, v)
        return o
    # ---- mantle: a big wrinkled sac rising up and back from the head
    mst = [(0.0, 0, 0, 0.22, 0.20, 0.20), (0.10, 0, 0.0, 0.27, 0.25, 0.245), (0.24, 0, 0.01, 0.285, 0.27, 0.26), (0.40, 0, 0.015, 0.29, 0.275, 0.265),
           (0.56, 0, 0.012, 0.272, 0.26, 0.25), (0.70, 0, 0.008, 0.225, 0.215, 0.205), (0.82, 0, 0.004, 0.15, 0.145, 0.14), (0.89, 0, 0.0, 0.07, 0.07, 0.068)]
    man = body_loft([tuple(r) for r in catmull(mst, 2)], 18, A, R_SKIN, m, "mantle", tail=(0, -0.02, 0), nose=(0, 0.905, 0))
    ax = Vector((0, -0.78, 0.62)).normalized(); upv = Vector((0, 0.62, 0.78)).normalized()
    M = Matrix(((1, 0, 0, 0), (0, ax.y, upv.y, -0.06), (0, ax.z, upv.z, 0.25), (0, 0, 0, 1)))
    for vt in man.data.vertices:          # wrinkle the sac a little before tilting it
        p_ = vt.co
        w = 1 + 0.025 * noise.noise(Vector((p_.x * 6, p_.y * 4, p_.z * 6))) + 0.012 * math.sin(p_.y * 40 + p_.x * 10)
        vt.co = Vector((p_.x * w, p_.y, p_.z * w))
    man.data.transform(M)
    # ---- head: broad, between the arm crown and the mantle, with bulging eyes
    hd = ellipsoid(0.27, (0, 0.04, 0.2), (1.0, 0.92, 0.64), m, 18, 10, "head")
    remap(hd, R_SKIN, lambda u, v: (0.3 + 0.4 * u, 0.4 + 0.6 * (1 - v)))
    for sx in (-1, 1):
        ob = ellipsoid(0.095, (sx * 0.16, 0.13, 0.31), (0.9, 1.0, 0.8), m, 12, 8, "orbit")
        remap(ob, R_SKIN, lambda u, v: (0.5 + 0.2 * u, 0.6 + 0.4 * (1 - v)))
        eye_ball((sx * 0.215, 0.165, 0.335), 0.058, (sx * 1, 0.55, 0.25), A, R_EYE, scale=(1, 1, 0.8), name="eye")
        # small horn-like papillae above each eye
        hn = SC["cone"]((sx * 0.16, 0.12, 0.39), (sx * 0.17, 0.11, 0.44), 0.02, A, R_SKIN, 6, name="horn")
    # siphon on the left side
    SC["tube_uv"]([(-0.16, -0.02, 0.14), (-0.24, -0.06, 0.13), (-0.29, -0.1, 0.12)], 0.045, A, R_WEB, 10,
                  taper=lambda t: 1.0 - 0.3 * t, name="siphon")
    # ---- arm crown + web between the arm roots
    NA = 8
    angs = [math.pi / 2 + (k + 0.5) * 2 * math.pi / NA + rnd.uniform(-0.12, 0.12) for k in range(NA)]
    def crown_r(a):
        d = min(abs(math.atan2(math.sin(a - q), math.cos(a - q))) for q in angs)
        return 1.0 + 0.35 * math.exp(-(d / 0.22) ** 2)
    cr = ST["lathe"]([(0.0, 0.015), (0.22, 0.02), (0.30, 0.045), (0.30, 0.09), (0.25, 0.14), (0.15, 0.2), (0.0, 0.23)], 40, m, "crown",
                     rfn=lambda j, k, a: crown_r(a) if j in (1, 2, 3) else 1.0, uv_unit=True)
    remap(cr, R_WEB)
    # ---- arms: flattened tapering tubes curling at the tips, suckers in two alternating rows underneath
    av, af, auv = [], [], []
    sv_, sf, suv = [], [], []
    N = 8
    for k, a0 in enumerate(angs):
        Lk = rnd.uniform(1.85, 1.98)
        bend = rnd.uniform(-0.35, 0.35); curl = rnd.choice((-1, 1)) * rnd.uniform(1.3, 2.4)
        R0 = 0.102 if k not in (3, 4) else 0.096
        steps = 30
        pts = []; ps = Vector((math.cos(a0) * 0.16, math.sin(a0) * 0.16, 0.0)); hd_ = a0
        ds = Lk / steps
        for i in range(steps + 1):
            t = i / steps
            rw = R0 * (1 - t) ** 0.75 + 0.004
            rh = rw * 0.78
            z = rh * 0.92 + 0.045 * (1 - t) ** 3
            pts.append((Vector((ps.x, ps.y, z)), rw, rh, t))
            hd_ += (bend * 1.5 + curl * 3.0 * t * t) * ds / Lk * 1.0
            ps = ps + Vector((math.cos(hd_), math.sin(hd_), 0)) * ds
        base = len(av)
        for i, (c, rw, rh, t) in enumerate(pts):
            T = (pts[min(i + 1, steps)][0] - pts[max(i - 1, 0)][0]).normalized()
            S = T.cross(Vector((0, 0, 1))).normalized(); U_ = S.cross(T).normalized()
            for j in range(N):
                th = 2 * math.pi * j / N - math.pi / 2
                av.append(c + S * math.cos(th) * rw + U_ * math.sin(th) * rh)
            # suckers on the underside, two rows
            if 0 < i < steps - 4:
                for row in (-1, 1):
                    if (i + (row > 0)) % 2: continue
                    th = -math.pi / 2 + row * 0.42
                    nrm = (S * math.cos(th) * rh + U_ * math.sin(th) * rw).normalized()
                    pc = c + S * math.cos(th) * rw * 0.96 + U_ * math.sin(th) * rh * 0.96
                    rs = rw * 0.34
                    e1 = T; e2 = nrm.cross(e1).normalized()
                    sb = len(sv_)
                    for q in range(5):
                        aq = 2 * math.pi * q / 5
                        sv_.append(pc + (e1 * math.cos(aq) + e2 * math.sin(aq)) * rs - nrm * 0.004)
                    for q in range(5):
                        aq = 2 * math.pi * q / 5
                        sv_.append(pc + (e1 * math.cos(aq) + e2 * math.sin(aq)) * rs * 0.85 + nrm * rs * 0.45)
                    sv_.append(pc + nrm * rs * 0.15)
                    for q in range(5):
                        q2 = (q + 1) % 5
                        sf.append((sb + q, sb + q2, sb + 5 + q2, sb + 5 + q))
                        sf.append((sb + 5 + q, sb + 5 + q2, sb + 10))
                    for f in sf[-10:]:
                        uvs = []
                        for vi in f:
                            dd = sv_[vi] - pc
                            uvs.append(A.map(R_SUCK, 0.5 + dd.dot(e1) / rs * 0.5, 0.5 + dd.dot(e2) / rs * 0.5))
                        suv.append(uvs)
        for i in range(steps):
            for j in range(N):
                j2 = (j + 1) % N
                af.append((base + i * N + j, base + i * N + j2, base + (i + 1) * N + j2, base + (i + 1) * N + j))
                vv = lambda jj: abs(((jj / N) * 2 + 1.0) % 2.0 - 1.0)       # 0 underside .. 1 top
                auv.append([A.map(R_ARM, i / steps, vv(j)), A.map(R_ARM, i / steps, vv(j + 1)), A.map(R_ARM, (i + 1) / steps, vv(j + 1)),
                            A.map(R_ARM, (i + 1) / steps, vv(j))])
        tip = len(av); av.append(pts[-1][0] + (pts[-1][0] - pts[-2][0]).normalized() * 0.01)
        for j in range(N):
            af.append((base + steps * N + j, base + steps * N + (j + 1) % N, tip)); auv.append([A.map(R_ARM, 1, 0.5)] * 3)
    mkm(av, af, auv, m, "arms")
    mkm(sv_, sf, suv, m, "suckers")
    print("TRIS octopus", tris_now())
    everything_joined("octopus"); export("octopus")


# ====================================================================== shared prop materials
def M_CANE():
    """Split rattan / cane: pale golden-tan with fine fibres and darker nodes."""
    def mkm():
        def T(seed, S=512):
            u, v = ST["uvgrid"](S)
            fib = ST["fnoise"](S, 60, 1.2, seed); big = ST["fnoise"](S, 160, 90, seed + 1)
            node = np.exp(-((((u * 3.0) % 1.0) - 0.5) / 0.02) ** 2)
            val = 0.86 + 0.06 * fib + 0.06 * big - 0.25 * node
            col = ST["colr"](val, (0.66, 0.54, 0.34))
            col = ST["lerp"](col, ST["colr"](val, (0.52, 0.47, 0.36)), np.clip(0.35 - 0.3 * big, 0, 1)[..., None])
            return col, 0.6 * fib - 1.2 * node
        rgb, h = ST["_tc"]("m17cane", lambda: T(1750))
        return ST["tex_mat"]("m17_cane", rgb, h, 0.8, 1.4)
    return ST["cached"]("m17cane", mkm)


def M_VINE():
    """Split vine / bark strip used for weaving and lashings: dark olive-brown, stringy."""
    def mkm():
        def T(seed, S=512):
            fib = ST["fnoise"](S, 50, 1.0, seed); big = ST["fnoise"](S, 120, 60, seed + 1)
            val = 0.82 + 0.1 * fib + 0.07 * big
            return ST["colr"](val, (0.40, 0.34, 0.20)), 0.8 * fib
        rgb, h = ST["_tc"]("m17vine", lambda: T(1751))
        return ST["tex_mat"]("m17_vine", rgb, h, 0.9, 1.6)
    return ST["cached"]("m17vine", mkm)


def path_circle(c, r, axis, n, wob=None):
    """Points of a circle around `axis` (unit) centred at c; wob(theta) -> radial offset."""
    axis = Vector(axis).normalized()
    a = axis.cross(Vector((0, 0, 1)) if abs(axis.z) < 0.9 else Vector((1, 0, 0))).normalized(); b = axis.cross(a)
    pts = []
    for k in range(n + 1):
        th = 2 * math.pi * k / n
        rr = r + (wob(th) if wob else 0.0)
        pts.append(Vector(c) + (a * math.cos(th) + b * math.sin(th)) * rr)
    return pts


# ====================================================================== FISH TRAP
# Woven cane basket lying along Y: 1.0 x 0.6 x 0.6 m, origin at the bottom centre, funnel mouth on +Y,
# gathered and lashed tail on -Y (opened to empty the catch), two stone sinkers and a rope bridle.
def m_fish_trap():
    begin(171); rnd = random.Random(171)
    cane, vine, rope, bark = M_CANE(), M_VINE(), ST["M_ROPE"]("rope"), ST["M_BARK"](1)
    R = 0.285; ZC = 0.30; K = 18
    def prof(y):
        """basket radius along y (gathered tail at -Y, straight body, rim at +Y)."""
        if y < -0.30:
            t = (y + 0.52) / 0.22
            return 0.035 + (R - 0.035) * math.sin(max(0.0, min(1.0, t)) * math.pi / 2) ** 0.8
        return R
    def at(y, th, dr=0.0):
        r = prof(y) + dr
        return Vector((math.cos(th) * r, y, ZC + math.sin(th) * r * 0.96))
    ys = [-0.52, -0.48, -0.43, -0.38, -0.33, -0.28, -0.18, -0.06, 0.06, 0.18, 0.30, 0.40, 0.445]
    for k in range(K):
        th = 2 * math.pi * (k + 0.5) / K + rnd.uniform(-0.03, 0.03)
        pts = [at(y, th + 0.02 * math.sin(y * 7 + k)) for y in ys]
        ST["tube"](pts, 0.0065, cane, 5, "warp")
    # woven weft rows: strips go over/under the warp canes
    wys = [-0.40, -0.345] + [-0.27 + 0.065 * i for i in range(11)]
    for i, y in enumerate(wys):
        nseg = K * 2
        pts = []
        for j in range(nseg + 1):
            th = 2 * math.pi * j / nseg
            dr = 0.0055 * (1 if (j + i) % 2 else -1)
            pts.append(at(y + 0.004 * math.sin(th * 3 + i), th, dr))
        ST["tube"](pts, lambda t: 0.0048, vine, 4, "weft", rfn=lambda t, th: 1.0 + 0.45 * math.cos(2 * th), caps=False)
    # stiff hoops: tail, middle and the rim
    for y, rr in ((-0.30, 0.012), (0.08, 0.011), (0.445, 0.016)):
        ST["tube"](path_circle((0, y, ZC), prof(y) + 0.01, (0, 1, 0), 36), rr, bark, 6, "hoop")
        if y < 0.4:
            continue
        for k in range(8):   # rim lashings
            th = 2 * math.pi * k / 8 + 0.2
            p0 = at(y, th, 0.01)
            tng = Vector((-math.sin(th), 0, math.cos(th)))
            ST["helix"](p0 - tng * 0.012, p0 + tng * 0.012, 0.02, 2, 0.0028, vine, n=4, seg=8)
    # funnel: canes converging inward from the rim to a throat at y=0.12
    KF = 16
    for k in range(KF):
        th = 2 * math.pi * k / KF
        pts = []
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            y = 0.44 - 0.33 * t
            r = R - 0.015 - (R - 0.08) * (t ** 0.85)
            pts.append(Vector((math.cos(th) * r, y, ZC + math.sin(th) * r * 0.96)))
        pts.append(pts[-1] + (pts[-1] - pts[-2]).normalized() * 0.025)
        ST["tube"](pts, lambda t: 0.005 * (1 - 0.5 * t), cane, 5, "funnel")
    for i, t in enumerate((0.25, 0.55, 0.85)):
        y = 0.44 - 0.33 * t; r = R - 0.015 - (R - 0.08) * (t ** 0.85)
        nseg = KF * 2
        pts = []
        for j in range(nseg + 1):
            th = 2 * math.pi * j / nseg
            rr = r + 0.006 * (1 if (j + i) % 2 else -1)
            pts.append(Vector((math.cos(th) * rr, y, ZC + math.sin(th) * rr * 0.96)))
        ST["tube"](pts, 0.0042, vine, 4, "fweft", rfn=lambda t, th: 1.0 + 0.4 * math.cos(2 * th), caps=False)
    # gathered tail: lashed bundle + a wooden plug
    ST["helix"]((0, -0.47, ZC), (0, -0.53, ZC), 0.045, 6, 0.0045, vine, rjit=0.1)
    ST["branch"]((0, -0.50, ZC), (0, -0.60, ZC), 0.03, 0.026, ST["M_BARK"](0), seed=3, n=8, segs=3, bend=0.004,
                 mats=[ST["M_BARK"](0), ST["M_ENDGRAIN"]()], mfn=lambda t: 1 if (t < 0 or t > 1) else 0)
    # rope bridle over the top, tied to the hoops, and two stone sinkers under the belly
    top = ZC + R * 0.96
    ST["tube"]([(0, -0.30, top + 0.01), (0, -0.2, top + 0.07), (0, -0.05, top + 0.1), (0, 0.1, top + 0.085), (0, 0.2, top + 0.05), (0, 0.28, top + 0.012)],
               0.008, rope, 6, "bridle")
    for y in (-0.30, 0.28):
        ST["helix"]((0, y - 0.015, top + 0.01), (0, y + 0.015, top + 0.01), 0.016, 3, 0.004, rope)
    for sx, y in ((-1, -0.12), (1, 0.2)):
        st = ST["rock"](0.06, (sx * 0.1, y, 0.04), (1.3, 1.0, 0.75), ST["M_STONE"](2), seed=7 + sx, sub=2, flat=-0.6)
        ST["tube"](path_circle((sx * 0.1, y, 0.048), 0.044, (0, 1, 0), 14), 0.004, vine, 4, "sinker_tie")
    print("TRIS fish_trap", tris_now())
    everything_joined("fish_trap"); export("fish_trap")


# ====================================================================== CRAB TRAP
# Square cage of sticks lashed with vine: 0.6 x 0.6 x 0.4 m, origin bottom centre, bait hole in the lid.
def m_crab_trap():
    begin(172); rnd = random.Random(172)
    bk = [ST["M_BARK"](0), ST["M_ENDGRAIN"]()]; bk2 = [ST["M_BARK"](2), ST["M_ENDGRAIN"]()]
    capm = lambda t: 1 if (t < 0 or t > 1) else 0
    vine = M_VINE()
    H = 0.4; E = 0.27
    def stick(p0, p1, r, mats=bk, seed=0, bend=0.006):
        return ST["branch"](p0, p1, r, r * 0.85, mats[0], seed=seed, n=7, segs=4, bend=bend, knots=0.07, mats=mats, mfn=capm)
    # bottom runners + floor slats
    for sy in (-1, 1):
        stick((-0.31, sy * E, 0.022), (0.31, sy * E, 0.022), 0.022, seed=1 + sy)
    for i in range(7):
        x = -0.24 + i * 0.08 + rnd.uniform(-0.008, 0.008)
        stick((x, -0.3, 0.052), (x, 0.3, 0.052), 0.012, bk2, seed=10 + i, bend=0.004)
    # corner posts
    for sx in (-1, 1):
        for sy in (-1, 1):
            stick((sx * E, sy * E, 0.0), (sx * E + rnd.uniform(-0.006, 0.006), sy * E, H + 0.02), 0.018, seed=20 + sx * 3 + sy)
    # top / bottom rails around the cage
    for z in (0.07, H - 0.035):
        for sy in (-1, 1):
            stick((-0.31, sy * (E + 0.02), z), (0.31, sy * (E + 0.02), z), 0.014, seed=int(z * 100) + sy, bend=0.004)
        for sx in (-1, 1):
            stick((sx * (E + 0.035), -0.31, z + 0.02), (sx * (E + 0.035), 0.31, z + 0.02), 0.014, seed=int(z * 100) + 5 + sx, bend=0.004)
    # side bars: thin vertical sticks between the rails
    for sy in (-1, 1):
        for i in range(6):
            x = -0.19 + i * 0.076 + rnd.uniform(-0.006, 0.006)
            stick((x, sy * (E + 0.032), 0.05), (x + rnd.uniform(-0.01, 0.01), sy * (E + 0.032), H - 0.01), 0.0085, bk2, seed=40 + i + sy * 7, bend=0.003)
    for sx in (-1, 1):
        for i in range(6):
            y = -0.19 + i * 0.076 + rnd.uniform(-0.006, 0.006)
            stick((sx * (E + 0.047), y, 0.07), (sx * (E + 0.047), y + rnd.uniform(-0.01, 0.01), H + 0.005), 0.0085, bk2, seed=60 + i + sx * 7, bend=0.003)
    # lid: sticks along X with the square bait hole in the middle, framed by two short cross sticks
    zl = H + 0.012
    for i in range(8):
        y = -0.245 + i * 0.07
        if abs(y) < 0.09:
            for sx in (-1, 1):
                stick((sx * 0.3, y, zl), (sx * 0.085, y, zl), 0.011, bk2, seed=80 + i + sx, bend=0.002)
        else:
            stick((-0.3, y, zl), (0.3, y, zl), 0.011, bk2, seed=80 + i, bend=0.003)
    for sx in (-1, 1):
        stick((sx * 0.085, -0.13, zl + 0.018), (sx * 0.085, 0.13, zl + 0.018), 0.012, bk, seed=95 + sx, bend=0.002)
    # vine lashings: corners top & bottom, hole frame
    for sx in (-1, 1):
        for sy in (-1, 1):
            for z in (0.08, H - 0.02):
                ST["helix"]((sx * E, sy * E, z - 0.02), (sx * E, sy * E, z + 0.02), 0.03, 3, 0.0035, vine, n=4, seg=7, rjit=0.2)
        for y in (-0.105, 0.105):
            ST["helix"]((sx * 0.085 - 0.015, y, zl + 0.008), (sx * 0.085 + 0.015, y, zl + 0.008), 0.02, 3, 0.003, vine, n=4, seg=7)
    # a vine hanging loop to lower it into the water
    ST["tube"]([(-0.085, 0.0, zl + 0.03), (-0.06, 0.0, zl + 0.12), (0.0, 0.0, zl + 0.16), (0.06, 0.0, zl + 0.12), (0.085, 0.0, zl + 0.03)], 0.006, vine, 6, "handle")
    print("TRIS crab_trap", tris_now())
    everything_joined("crab_trap"); export("crab_trap")


# ====================================================================== SPIT ROAST
# Two forked stakes 1.3 m apart along X, a green-wood spit across at ~0.75 m with a crank on +X, ring of
# hearth stones on an ash bed. No fire and no food: the game adds them. Origin at the ground centre.
def m_spit_roast():
    begin(173); rnd = random.Random(173)
    sand, ash = ST["M_SAND"](), ST["M_ASH"]()
    bk = [ST["M_BARK"](2), ST["M_ENDGRAIN"]()]
    capm = lambda t: 1 if (t < 0 or t > 1) else 0
    rope = ST["M_ROPE"]("twine")
    def hr(j, k, a): return 1.0 + 0.03 * math.sin(a * 3 + 1.0) + 0.015 * math.sin(a * 7 + 2.0)
    ST["lathe"]([(0.0, 0.0), (0.56, 0.0), (0.57, 0.01), (0.54, 0.022), (0.42, 0.028), (0.0, 0.032)], 40, sand, "hearth", rfn=hr, us=1.5, vs=1.5)
    def ar(j, k, a): return 1.0 + 0.08 * math.sin(a * 4 + 0.5) + 0.05 * math.sin(a * 9)
    ST["lathe"]([(0.0, 0.026), (0.34, 0.026), (0.3, 0.036), (0.18, 0.046), (0.0, 0.05)], 32, ash, "ash", rfn=ar, us=1.5, vs=1.5)
    for k in range(9):   # a few charcoal crumbs from earlier fires
        a = rnd.random() * 6.283; rr = math.sqrt(rnd.random()) * 0.24; sz = rnd.uniform(0.012, 0.024)
        ST["rock"](sz, (math.cos(a) * rr, math.sin(a) * rr, 0.04 + sz * 0.3), (1.4, 1.0, 0.7), ST["M_CHAR"](), seed=k + 40, sub=1, amp=0.3, rot=(0, 0, rnd.random() * 3))
    N = 11
    for k in range(N):
        a = (k + 0.5) / N * 2 * math.pi + rnd.uniform(-0.06, 0.06)
        rr = 0.43 + rnd.uniform(-0.015, 0.015)
        size = rnd.uniform(0.08, 0.1)
        sc = (rnd.uniform(1.1, 1.35), rnd.uniform(0.85, 1.0), rnd.uniform(0.68, 0.85))
        st = ST["rock"](size, (math.cos(a) * rr, math.sin(a) * rr, 0.03 + size * 0.45), sc, ST["M_STONE"](k % 2 * 2), seed=k + 10, sub=2,
                        flat=-0.5, rot=(rnd.uniform(-0.12, 0.12), rnd.uniform(-0.12, 0.12), a + math.pi / 2))
    # forked stakes hammered in at x = +-0.65 (split, slightly battered tops), fork crotch at z ~0.72
    for sx in (-1, 1):
        x = sx * 0.65
        ST["branch"]((x, 0.0, -0.05), (x - sx * 0.008, 0.004, 0.70), 0.026, 0.021, bk[0], seed=80 + sx, n=8, segs=6, bend=0.01, knots=0.07, mats=bk, mfn=capm)
        ST["branch"]((x - sx * 0.008, 0.004, 0.695), (x - sx * 0.01, -0.07, 0.86), 0.019, 0.013, bk[0], seed=82 + sx, n=7, segs=3, bend=0.006, mats=bk, mfn=capm)
        ST["branch"]((x - sx * 0.008, 0.004, 0.695), (x - sx * 0.012, 0.065, 0.845), 0.018, 0.012, bk[0], seed=84 + sx, n=7, segs=3, bend=0.006, mats=bk, mfn=capm)
        # driven-in collar of disturbed soil
        ST["lathe"]([(0.0, 0.0), (0.06, 0.0), (0.045, 0.012), (0.028, 0.018), (0.0, 0.02)], 12, sand, "collar", us=2.0, vs=2.0).location = (x, 0, 0)
    # spit: peeled green stick resting in the forks; crank arm + handle lashed on the +X end
    green = ST["M_DRIFT"](2)
    ST["tube"]([(-0.78, 0.0, 0.762), (-0.4, 0.0, 0.757), (0.0, 0.0, 0.753), (0.4, 0.0, 0.757), (0.74, 0.0, 0.762)], 0.015, green, 8, "spit",
               mats=[green, ST["M_ENDGRAIN"]()], mfn=lambda t: 1 if (t < 0 or t > 1) else 0)
    ST["branch"]((0.74, 0.0, 0.79), (0.745, 0.0, 0.58), 0.013, 0.011, bk[0], seed=90, n=7, segs=3, bend=0.004, mats=bk, mfn=capm)
    ST["branch"]((0.745, -0.004, 0.61), (0.86, -0.004, 0.61), 0.012, 0.011, bk[0], seed=91, n=7, segs=3, bend=0.003, mats=bk, mfn=capm)
    ST["helix"]((0.742, 0.0, 0.745), (0.742, 0.0, 0.78), 0.022, 4, 0.0032, rope, rjit=0.15)
    ST["helix"]((0.745, 0.0, 0.6), (0.745, 0.0, 0.625), 0.019, 3, 0.003, rope)
    print("TRIS spit_roast", tris_now())
    everything_joined("spit_roast"); export("spit_roast")


# ====================================================================== SMOKER
# Stone-and-clay smokehouse, 1.1 (X) x 1.0 (Y) x 1.7 m (chimney top). Plank door on +Y hung ajar on rope
# hinges, fire mouth below it, stick racks inside, soot-stained chimney at the back. Origin bottom centre.
def m_smoker():
    begin(174); rnd = random.Random(174)
    soot, stone = ST["M_SOOT"](), ST["M_STONE"]
    def T_daub(seed=1741, S=512):
        col, hh = ST["T_clay"]((0.50, 0.41, 0.31), seed, S, cracks=0.22, smear=0.9, grit=0.9)
        u, v = ST["uvgrid"](S)
        rng = np.random.default_rng(seed)
        sw = np.zeros((S, S), np.float32)
        for _ in range(90):                     # chopped straw in the daub
            cu, cv, a, ln = rng.random(), rng.random(), rng.random() * math.pi, rng.uniform(0.01, 0.035)
            ca, sa = math.cos(a), math.sin(a)
            du = (u - cu + 0.5) % 1.0 - 0.5; dv = (v - cv + 0.5) % 1.0 - 0.5
            al = du * ca + dv * sa; ac = -du * sa + dv * ca
            sw = np.maximum(sw, (np.abs(al) < ln) * np.exp(-(ac * S / 0.9) ** 2))
        col = ST["lerp"](col, ST["colr"](0.9, (0.66, 0.56, 0.36)), sw[..., None] * 0.7)
        dirt = np.clip(ST["fnoise"](S, 80, 60, seed + 3), -1, 1) * 0.5 + 0.5
        col = col * (0.82 + 0.2 * dirt)[..., None]
        return col, hh + 0.6 * sw
    clay = ST["cached"]("m17daub", lambda: ST["tex_mat"]("m17_daub", *ST["_tc"]("m17daub", T_daub), 0.95, 1.6))
    rbox = ST["rbox"]
    HX, HY = 0.55, 0.5; T = 0.11; ZB = 0.07; ZT = 1.28
    # flagstone plinth
    ST["bx"]((1.16, 1.06, 0.05), (0, 0, 0.025), m=ST["M_SAND"](), bev=0.012)
    for i in range(3):
        for j in range(3):
            ST["bx"]((0.36 + rnd.uniform(-0.02, 0.0), 0.33 + rnd.uniform(-0.02, 0.0), 0.04), ((i - 1) * 0.375, (j - 1) * 0.345, 0.055),
                     (rnd.uniform(-0.01, 0.01), rnd.uniform(-0.01, 0.01), rnd.uniform(-0.04, 0.04)), m=stone((i + j) % 2 * 2), bev=0.012, jit=0.005)
    h = (ZT - ZB) / 2; zc = ZB + h
    # walls: lumpy clay slabs (outer faces daubed, inner faces sooty)
    rbox((T / 2, HY - 0.01, h), 0.03, 0.06, (-HX + T / 2, 0, zc), clay, lump=0.008, freq=7, seed=1, name="wall_l")
    rbox((T / 2, HY - 0.01, h), 0.03, 0.06, (HX - T / 2, 0, zc), clay, lump=0.008, freq=7, seed=2, name="wall_r")
    rbox((HX - 0.01, T / 2, h), 0.03, 0.06, (0, -HY + T / 2, zc), clay, lump=0.008, freq=7, seed=3, name="wall_b")
    # front wall around the door (0.5 x 0.62 at z 0.42..1.04) and the fire mouth (0.3 x 0.22 at z 0.1..0.32)
    DW, DZ0, DZ1 = 0.25, 0.42, 1.04
    for sx in (-1, 1):
        w = (HX - DW) / 2
        rbox((w, T / 2, h), 0.03, 0.06, (sx * (DW + w), HY - T / 2, zc), clay, lump=0.008, freq=7, seed=4 + sx, name="pier")
    rbox((DW + 0.02, T / 2, (ZT - DZ1) / 2), 0.03, 0.06, (0, HY - T / 2, (ZT + DZ1) / 2), clay, lump=0.008, freq=7, seed=7, name="lintel_daub")
    rbox((DW + 0.02, T / 2, (DZ0 - 0.32) / 2), 0.03, 0.05, (0, HY - T / 2, (DZ0 + 0.32) / 2), clay, lump=0.008, freq=7, seed=8, name="sill")
    for sx in (-1, 1):
        rbox((0.05, T / 2, 0.125), 0.02, 0.05, (sx * 0.2, HY - T / 2, ZB + 0.125), clay, lump=0.006, freq=7, seed=9 + sx, name="mouth_side")
    # sooty interior lining + floor (visible through the door)
    ST["bx"]((2 * HX - 2 * T - 0.004, 2 * HY - 2 * T - 0.004, 0.02), (0, 0, ZB + 0.01), m=ST["M_ASH"](), bev=0.004)
    for (sz, loc) in (((0.004, 2 * HY - 2 * T, ZT - ZB), (-HX + T + 0.002, 0, zc)), ((0.004, 2 * HY - 2 * T, ZT - ZB), (HX - T - 0.002, 0, zc)),
                      ((2 * HX - 2 * T, 0.004, ZT - ZB), (0, -HY + T + 0.002, zc)), ((2 * HX - 2 * T, 2 * HY - 2 * T, 0.004), (0, 0, ZT - 0.01))):
        ST["bx"](sz, loc, m=soot, bev=0.0)
    # roof slab with a slight overhang + chimney at the back
    rbox((HX + 0.05, HY + 0.05, 0.05), 0.03, 0.06, (0, 0, ZT + 0.04), clay, lump=0.01, freq=6, seed=12, name="roof", bulge=0.025)
    def T_chim(seed, S=512):
        u, v = ST["uvgrid"](S)
        col, hh = ST["T_clay"]((0.62, 0.50, 0.38), 4503, S, cracks=0.6, smear=0.45)
        n = ST["fnoise"](S, 40, 12, seed); n2 = ST["fnoise"](S, 8, 8, seed + 1)
        amt = ST["sst"](0.45 + 0.05 * n, 0.85, v) * (0.85 + 0.1 * n2)
        return ST["lerp"](col, ST["colr"](0.08 + 0.03 * n2, (1.0, 0.95, 0.9)), np.clip(amt, 0, 1)[..., None]), hh * (1 - 0.5 * amt)
    chim = ST["cached"]("m17chim", lambda: ST["tex_mat"]("m17_chimney", *ST["_tc"]("m17chim", lambda: T_chim(1740)), 0.93, 1.3))
    cz0, cz1 = ZT + 0.06, 1.70
    def cr(j, k, a): return 1.0 + 0.025 * noise.noise(Vector((math.cos(a) * 2, math.sin(a) * 2, j * 0.7)))
    chp = [(0.0, cz0 - 0.02), (0.15, cz0 - 0.02), (0.15, cz0 + 0.02), (0.13, cz0 + 0.08), (0.115, cz0 + 0.2), (0.11, cz1 - 0.04), (0.122, cz1 - 0.02),
           (0.12, cz1), (0.085, cz1), (0.08, cz1 - 0.08), (0.0, cz1 - 0.1)]
    o = ST["lathe"](chp, 24, [chim, soot], "chimney", rfn=cr, uv_unit=True, fmi_fn=lambda j: 1 if j >= len(chp) - 3 else 0)
    o.location = (0, -0.22, 0)
    # field stones bedded in the lower walls (outer faces), rougher courses at the corners
    def face_stones(axis, sign, span, z0, z1, rows, seed):
        rr = random.Random(seed)
        z = z0
        ci = 0
        while z < z1:
            sz = rr.uniform(0.07, 0.095) - ci * 0.006
            x = -span + rr.uniform(0.0, 0.05)
            while x < span:
                w = sz * rr.uniform(1.0, 1.9)
                px = x + w / 2
                skip = axis == 1 and sign > 0 and ((abs(px) < DW + 0.05 and z > DZ0 - 0.04) or (abs(px) < 0.27 and z < 0.36))
                if not skip:
                    o = ST["rock"](sz, (0, 0, 0), (w / sz * 0.55, 0.5, 0.62 * rr.uniform(0.8, 1.15)), stone((ci + int(x * 10)) % 3), seed=seed + ci * 31 + int(x * 100),
                                   sub=1, amp=0.3, freq=1.3)
                    if axis == 0:
                        o.location = (sign * (HX - 0.012), px, z + rr.uniform(-0.012, 0.012)); o.rotation_euler = (rr.uniform(-0.2, 0.2), 0, math.pi / 2)
                    else:
                        o.location = (px, sign * (HY - 0.012), z + rr.uniform(-0.012, 0.012)); o.rotation_euler = (0, rr.uniform(-0.2, 0.2), 0)
                x += w + 0.012
            z += sz * 1.35; ci += 1
            if ci >= rows: break
    face_stones(0, 1, HY - 0.02, ZB + 0.05, 0.75, 5, 300)
    face_stones(0, -1, HY - 0.02, ZB + 0.05, 0.75, 5, 400)
    face_stones(1, -1, HX - 0.02, ZB + 0.05, 0.75, 5, 500)
    face_stones(1, 1, HX - 0.02, ZB + 0.05, 0.75, 5, 600)
    # fire mouth: sooty arch stones + charcoal inside
    for k in range(5):
        t = k / 4; ang = math.pi * t
        x = 0.17 * math.cos(ang); z = 0.3 + 0.07 * math.sin(ang)
        ST["rock"](0.05, (x, HY + 0.005, z), (0.8, 0.55, 0.8), stone(2), seed=700 + k, sub=2, amp=0.15)
    ST["bx"]((0.28, 0.004, 0.22), (0, HY - T + 0.03, 0.2), m=soot, bev=0.0)
    for k in range(6):
        ST["rock"](rnd.uniform(0.02, 0.03), (rnd.uniform(-0.1, 0.1), HY - 0.06 + rnd.uniform(-0.02, 0.02), ZB + 0.03), (1.3, 1.0, 0.7), ST["M_CHAR"](), seed=720 + k, sub=1, amp=0.3)
    # door frame: two posts + lintel stick, lashed
    bk = [ST["M_BARK"](0), ST["M_ENDGRAIN"]()]
    capm = lambda t: 1 if (t < 0 or t > 1) else 0
    for sx in (-1, 1):
        ST["branch"]((sx * (DW + 0.025), HY + 0.012, DZ0 - 0.05), (sx * (DW + 0.025), HY + 0.012, DZ1 + 0.06), 0.022, 0.019, bk[0], seed=800 + sx, n=7, segs=4,
                     bend=0.004, mats=bk, mfn=capm)
    ST["branch"]((-DW - 0.08, HY + 0.014, DZ1 + 0.035), (DW + 0.08, HY + 0.014, DZ1 + 0.035), 0.022, 0.02, bk[0], seed=803, n=7, segs=4, bend=0.004, mats=bk, mfn=capm)
    # plank door hung on rope hinges at the -X post, swung ~35 deg open
    door = []
    for i in range(3):
        door.append(ST["bx"]((0.158, 0.022, 0.6), (-DW + 0.08 + i * 0.163, 0, 0), m=ST["M_PLANK"](i), bev=0.004, jit=0.002))
    for z in (-0.2, 0.2):
        door.append(ST["bx"]((0.46, 0.02, 0.07), (0.0, 0.021, z), m=ST["M_DARKWOOD"](), bev=0.004))
    door.append(ST["branch"]((0.17, 0.05, -0.02), (0.17, 0.05, 0.06), 0.01, 0.009, bk[0], seed=810, n=6, segs=2, bend=0.0, mats=bk, mfn=capm))   # latch peg
    dj = join(door, "door")
    dj.data.transform(Matrix.Translation(Vector((DW - 0.005, 0, 0))))
    dj.matrix_world = Matrix.Translation(Vector((-DW, HY + 0.02, (DZ0 + DZ1) / 2))) @ Matrix.Rotation(math.radians(35), 4, "Z")
    rope = ST["M_ROPE"]("rope")
    for z in (DZ0 + 0.12, DZ1 - 0.12):
        ST["helix"]((-DW - 0.025, HY + 0.012, z - 0.02), (-DW - 0.025, HY + 0.012, z + 0.02), 0.03, 3, 0.004, rope)
    # racks inside: three levels of thin sticks on side ledges + a few S-hooks of twisted wire
    for z in (0.55, 0.78, 1.0):
        for sx in (-1, 1):
            ST["branch"]((sx * (HX - T - 0.01), -HY + T + 0.02, z), (sx * (HX - T - 0.01), HY - T - 0.02, z), 0.014, 0.013, bk[0], seed=int(z * 100) + sx, n=6, segs=3,
                         bend=0.002, mats=bk, mfn=capm)
        for i in range(5):
            y = -0.26 + i * 0.13
            ST["branch"]((-HX + T + 0.005, y, z + 0.018), (HX - T - 0.005, y + rnd.uniform(-0.01, 0.01), z + 0.018), 0.0085, 0.008, ST["M_DRIFT"](i % 3),
                         seed=int(z * 100) + 10 + i, n=6, segs=3, bend=0.003)
    print("TRIS smoker", tris_now())
    everything_joined("smoker"); export("smoker")


# ====================================================================== SPLINT (hand item)
# Two planed slats bound with linen strips, lying flat along Y; origin at the bottom centre (rests on the fist).
def m_splint():
    begin(175); rnd = random.Random(175)
    wood = ST["M_DRIFT"](2)
    linen = ST["M_CANVAS"]("m17_linen", (0.86, 0.82, 0.72), stain=0.4)
    L_ = 0.30; W = 0.034; TH = 0.009; G = 0.03
    for sx in (-1, 1):
        o = ST["bx"]((W, L_, TH), (sx * G, 0, TH / 2 + 0.001), (0, 0, sx * 0.012), m=wood, bev=0.003, jit=0.0008, grain=1)
        for v in o.data.vertices:      # rounded, whittled ends
            if abs(v.co.y) > L_ / 2 - 0.01:
                v.co.x *= 0.8
    # three cloth wraps binding both slats (flat strips around a rounded rectangle), one with a loose tail
    def wrap(y, w, tail=False, seed=0):
        rr = random.Random(seed)
        hx = G + W / 2 + 0.003; hz = TH / 2 + 0.003; zc = TH / 2 + 0.001
        pts = []
        for k in range(29):
            a = 2 * math.pi * k / 28
            c, s_ = math.cos(a), math.sin(a)
            x = math.copysign(abs(c) ** 0.25, c) * hx
            z = zc + math.copysign(abs(s_) ** 0.25, s_) * hz
            pts.append(Vector((x, y + 0.004 * math.sin(a * 2 + seed), z)))
        if tail:
            p_ = pts[-1]
            pts += [p_ + Vector((0.02, 0.006, 0.004)), p_ + Vector((0.045, 0.014, 0.0)), p_ + Vector((0.068, 0.03, -0.004))]
        def fn(t, s2, pts=pts):
            f = t * (len(pts) - 1); i = min(int(f), len(pts) - 2); g = f - i
            p = pts[i].lerp(pts[i + 1], g)
            return p + Vector((0, s2 * w / 2, 0))
        o = ST["blade"](fn, len(pts) * 2, 2, linen, "wrap", thick=0.0015)
        return o
    wrap(-0.1, 0.03, seed=1); wrap(0.0, 0.034, True, seed=2); wrap(0.1, 0.03, seed=3)
    # loose knot on the middle wrap
    ST["rock"](0.007, (G + W / 2 + 0.006, 0.0, TH / 2 + 0.002), (1.2, 1.0, 0.8), linen, seed=5, sub=1, amp=0.2)
    print("TRIS splint", tris_now())
    everything_joined("splint"); export("splint")


# ====================================================================== CROC TOOTH (trophy)
# A big curved crocodile tooth, the hollow root bound with twine, on a cord loop. ~0.12 m, lying flat,
# origin at the bottom centre.
def m_croc_tooth():
    begin(176)
    S_ = 256
    def T_tooth(seed=1760, S=S_):
        u, v = ST["uvgrid"](S)                      # u around, v root(0) -> tip(1)
        stri = ST["fnoise"](S, 1.2, 60, seed); n = ST["fnoise"](S, 30, 30, seed + 1)
        col = ST["lerp"](ST["colr"](0.85 + 0.04 * stri, (0.62, 0.50, 0.34)), ST["colr"](0.9 + 0.04 * stri, (0.93, 0.89, 0.78)),
                         ST["sst"](0.15, 0.45, v + 0.05 * n)[..., None])
        col = ST["lerp"](col, ST["colr"](1.0, (0.97, 0.95, 0.88)), ST["sst"](0.75, 0.95, v)[..., None])
        car = np.exp(-((np.minimum(np.abs(u - 0.25), np.abs(u - 0.75))) / 0.012) ** 2)       # cutting ridges
        col = col * (1 - 0.08 * car)[..., None]
        crack = np.clip(ST["fnoise"](S, 0.8, 30, seed + 2) - 2.2, 0, 1)
        col = col * (1 - 0.5 * crack)[..., None]
        return col, 0.6 * stri + car * 0.8 - crack
    ivory = ST["cached"]("m17tooth", lambda: ST["tex_mat"]("m17_tooth", *ST["_tc"]("m17tooth", T_tooth), 0.35, 0.9))
    twine = ST["M_ROPE"]("twine"); cord = ST["M_ROPE"]("tar")
    Lt = 0.085
    prof = []
    for i in range(13):
        t = i / 12
        r = 0.0145 * (1 - t) ** 0.75 * (1.0 + 0.12 * math.sin(t * math.pi)) + 0.0008
        prof.append((r, t * Lt))
    prof.append((0.0, Lt + 0.0015))
    o = ST["lathe"]([(0.0, 0.0), (0.009, 0.0)] + prof[1:], 16, ivory, "tooth", uv_unit=True,
                    rfn=lambda j, k, a: 1.0 + 0.08 * math.cos(2 * a) * (j > 2))
    # hollow root: dark pulp cavity disc
    ST["lathe"]([(0.0, 0.0006), (0.008, 0.0006)], 12, ST["M_FLAT"]("pulp", (0.30, 0.22, 0.14), 0.6), "pulp")
    # bend the tooth (backward curve) and lay it flat along +Y
    for ob in (o, bpy.data.objects["pulp"]):
        for v in ob.data.vertices:
            z = v.co.z
            v.co.x += 0.012 * (z / Lt) ** 2
        ob.data.transform(Matrix.Rotation(-math.pi / 2, 4, "X"))   # +Z -> +Y
    # twine binding around the root, cord loop through it
    ST["helix"]((0, 0.004, 0), (0, 0.022, 0), 0.0155, 6, 0.0018, twine, rjit=0.04)
    loop = []
    for k in range(17):
        a = math.pi * 2 * k / 16
        loop.append(Vector((0.022 * math.sin(a) * 0.9, -0.024 + 0.024 * math.cos(a) - 0.002, 0.004 * math.sin(a * 2))))
    ST["tube"](loop, 0.0022, cord, 6, "cord")
    ST["rock"](0.005, (0.0, -0.05, 0.0), (1.4, 1.0, 1.0), cord, seed=3, sub=1, amp=0.25)
    ST["tube"]([(0.0, -0.05, 0.0), (0.009, -0.06, -0.002), (0.015, -0.066, -0.004)], 0.002, cord, 5, "end1")
    ST["tube"]([(0.0, -0.05, 0.0), (-0.008, -0.061, -0.002), (-0.011, -0.068, -0.004)], 0.002, cord, 5, "end2")
    bpy.context.view_layer.update()
    zmin = min((ob.matrix_world @ v.co).z for ob in bpy.context.scene.objects if ob.type == "MESH" for v in ob.data.vertices)
    for ob in bpy.context.scene.objects:
        if ob.type == "MESH":
            ob.location.z -= zmin
    print("TRIS croc_tooth", tris_now())
    everything_joined("croc_tooth"); export("croc_tooth")


# ====================================================================== GROUPER SCALE (trophy)
# A palm-sized rounded scale, slightly cupped, iridescent growth rings; lying flat, origin bottom centre.
def m_grouper_scale():
    begin(177)
    S = 512
    def T_scale(seed=1770):
        u, v = ST["uvgrid"](S)
        x = (u - 0.5) * 2; y = (v - 0.5) * 2              # y: anterior (-1, embedded) .. posterior (+1, exposed)
        fy = y - 0.35                                      # focus toward the posterior field
        r = np.sqrt(x * x + fy * fy)
        ang = np.arctan2(x, -fy)
        n = ST["fnoise"](S, 20, 20, seed); n2 = ST["fnoise"](S, 3, 3, seed + 1)
        circ = np.sin(r * 190 + 1.2 * n) * 0.5 + 0.5                              # circuli
        radii = np.exp(-((np.abs(((ang / (2 * math.pi) * 18) % 1.0) - 0.5)) / 0.04) ** 2) * (fy < -0.1)
        post = ST["sst"](0.15, 0.45, fy)                                          # exposed, pigmented field with ctenii
        # thin-film colours cycling with the ring radius
        ph = r * 7.0 + 0.6 * n
        film = np.stack([0.55 + 0.35 * np.cos(ph), 0.60 + 0.30 * np.cos(ph - 2.1), 0.62 + 0.33 * np.cos(ph - 4.2)], -1)
        base = ST["lerp"](np.full((S, S, 3), (0.78, 0.79, 0.76), np.float32), film, 0.2)
        col = base * (0.88 + 0.12 * circ)[..., None] * (1 - 0.25 * radii)[..., None]
        col = ST["lerp"](col, col * np.array((0.42, 0.40, 0.33), np.float32), (post * (0.7 + 0.3 * n2))[..., None])
        cten = (np.sin(x * 160) * np.sin(fy * 160) > 0.7) * post
        col = col * (1 - 0.25 * cten)[..., None]
        return np.clip(col, 0, 1), 0.6 * circ + 0.8 * radii + 0.5 * cten
    rgb, h = T_scale()
    m = ST["tex_mat"]("m17_gscale", rgb, h, 0.22, 0.8, metal=0.55)
    # outline: rounded, slightly truncated at the anterior (embedded) edge, wavy
    W, Hh = 0.048, 0.056
    def outline(a):
        c, s_ = math.cos(a), math.sin(a)
        rr = 1.0 + 0.03 * math.sin(a * 9) * (s_ < -0.2)
        x = math.copysign(abs(c) ** 0.75, c) * W * rr
        y = math.copysign(abs(s_) ** (0.9 if s_ < 0 else 1.1), s_) * Hh * rr
        return x, y
    verts, faces, fuv = [], [], []
    NR, NA = 6, 40
    for side in (1, -1):
        b0 = len(verts)
        verts.append(Vector((0, 0.01, 0.0075 + (0.0016 if side > 0 else -0.0004))))
        for i in range(1, NR + 1):
            f = i / NR
            for k in range(NA):
                x, y = outline(2 * math.pi * k / NA)
                x *= f; y = 0.01 + (y - 0.01) * f
                z = 0.007 * (1 - f ** 2) * 0.9 + 0.0012 + (0.0008 * (1 - f) if side > 0 else -0.0004 * (1 - f)) + 0.002 * (x / W) ** 2
                verts.append(Vector((x, y, z if f < 1 else 0.0012)))
        for k in range(NA):
            k2 = (k + 1) % NA
            fc = (b0, b0 + 1 + k, b0 + 1 + k2)
            faces.append(fc if side > 0 else fc[::-1])
        for i in range(NR - 1):
            for k in range(NA):
                k2 = (k + 1) % NA
                a_ = b0 + 1 + i * NA; b_ = b0 + 1 + (i + 1) * NA
                fc = (a_ + k, b_ + k, b_ + k2, a_ + k2)
                faces.append(fc if side > 0 else fc[::-1])
    # weld the rims: top and bottom outer rings share positions; a thin edge strip joins them
    tb = 1 + (NR - 1) * NA; bb = len(verts) // 2 + 1 + (NR - 1) * NA
    for k in range(NA):
        k2 = (k + 1) % NA
        verts[bb + k].z = 0.0
        faces.append((tb + k, bb + k, bb + k2, tb + k2))
    for f in faces:
        fuv.append(tuple((0.5 + verts[q].x / (2 * W) * 0.98, 0.5 + (verts[q].y - 0.0) / (2 * Hh) * 0.98) for q in f))
    o = ST["mk"](verts, faces, m, "scale", True, fuv=fuv)
    ST["recalc_normals"](o)
    print("TRIS grouper_scale", tris_now())
    everything_joined("grouper_scale"); export("grouper_scale")


# ====================================================================== OCTOPUS INK (trophy)
# Small corked glass bottle filled with black ink, twine round the neck. ~0.11 m tall, origin bottom centre.
def m_octopus_ink():
    begin(178)
    glass = LAplain("m17_glass", (0.30, 0.36, 0.34), 0.05, var=0.01)
    bs = glass.node_tree.nodes["Principled BSDF"]
    bs.inputs["Alpha"].default_value = 0.16
    try: glass.surface_render_method = "BLENDED"
    except Exception: pass
    try: glass.blend_method = "BLEND"
    except Exception: pass
    glass.use_backface_culling = False
    ink = LAplain("m17_ink", (0.006, 0.005, 0.009), 0.06, var=0.0)
    def T_cork(seed=1780, S=256):
        n = ST["fnoise"](S, 2.0, 2.0, seed); n2 = ST["fnoise"](S, 20, 20, seed + 1)
        pores = np.clip(ST["fnoise"](S, 1.5, 1.5, seed + 2) - 1.6, 0, 1)
        col = ST["colr"](0.85 + 0.08 * n + 0.05 * n2 - 0.4 * pores, (0.62, 0.46, 0.30))
        return col, 0.6 * n - 1.5 * pores
    cork = ST["cached"]("m17cork", lambda: ST["tex_mat"]("m17_cork", *ST["_tc"]("m17cork", T_cork), 0.9, 1.4))
    twine = ST["M_ROPE"]("twine")
    outer = [(0.0, 0.0), (0.026, 0.0), (0.031, 0.004), (0.033, 0.012), (0.033, 0.058), (0.031, 0.068), (0.024, 0.078), (0.015, 0.085),
             (0.0125, 0.09), (0.0125, 0.102), (0.0155, 0.104), (0.0155, 0.109), (0.0105, 0.11)]
    ST["lathe"](outer, 24, glass, "bottle", uv_unit=True)
    ST["lathe"]([(0.0, 0.003), (0.027, 0.003), (0.0295, 0.007), (0.0305, 0.014), (0.0305, 0.058), (0.0285, 0.066), (0.0, 0.066)], 24, ink, "ink", uv_unit=True)
    ST["lathe"]([(0.0, 0.088), (0.0108, 0.088), (0.0112, 0.11), (0.0118, 0.118), (0.0105, 0.121), (0.0, 0.122)], 14, cork, "cork", uv_unit=True)
    ST["helix"]((0, 0, 0.092), (0, 0, 0.099), 0.0135, 4, 0.0012, twine)
    ST["tube"]([(0.013, 0.0, 0.095), (0.02, 0.004, 0.088), (0.024, 0.006, 0.078), (0.026, 0.008, 0.07)], 0.0011, twine, 4, "tie_end")
    print("TRIS octopus_ink", tris_now())
    everything_joined("octopus_ink"); export("octopus_ink")


# ====================================================================== TROPHY MOUNT
# Wall plaque: weathered planks in a frame of round sticks lashed at the corners, a split-log ledge for the
# trophy and a hanging cord. 0.8 x 0.1 x 0.6 m; origin at the bottom centre of the back (y = 0), front +Y.
# Trophy anchor (for the game): top of the ledge at about (0, 0.06, 0.14); board face at y ~0.022, frame front y ~0.067.
def m_trophy_mount():
    begin(179); rnd = random.Random(179)
    rope = ST["M_ROPE"]("rope")
    capm = lambda t: 1 if (t < 0 or t > 1) else 0
    bk = [ST["M_DRIFT"](0), ST["M_ENDGRAIN"]()]
    # backing boards (horizontal, small gaps), 22 mm thick, back face on y = 0
    for i in range(4):
        z = 0.08 + i * 0.13
        ST["bx"]((0.70 + rnd.uniform(-0.02, 0.0), 0.022, 0.125), (rnd.uniform(-0.01, 0.01), 0.011, z), (0, rnd.uniform(-0.01, 0.01), 0),
                 m=ST["M_DRIFT"](i), bev=0.004, jit=0.002, grain=0)
    # frame of round sticks in front of the boards, crossing and overhanging at the corners
    for z in (0.035, 0.565):
        ST["branch"]((-0.4, 0.034, z), (0.4, 0.034, z + rnd.uniform(-0.005, 0.005)), 0.017, 0.015, bk[0], seed=int(z * 100), n=8, segs=5, bend=0.006,
                     mats=bk, mfn=capm)
    for x in (-0.335, 0.335):
        ST["branch"]((x, 0.05, -0.0), (x + rnd.uniform(-0.005, 0.005), 0.05, 0.6), 0.016, 0.014, bk[0], seed=int(x * 100) + 50, n=8, segs=5, bend=0.006,
                     mats=bk, mfn=capm)
    for x in (-0.335, 0.335):
        for z in (0.035, 0.565):
            # X-lashing at each corner
            ST["helix"]((x - 0.022, 0.042, z - 0.022), (x + 0.022, 0.042, z + 0.022), 0.022, 3, 0.0032, rope, rjit=0.15)
            ST["helix"]((x + 0.022, 0.042, z - 0.022), (x - 0.022, 0.042, z + 0.022), 0.022, 3, 0.0032, rope, rjit=0.15, phase=1.2)
    # ledge: split half-log on two pegs
    half = ST["lathe"]([(0.0, -0.18), (0.05, -0.18), (0.05, 0.18), (0.0, 0.18)], 16, ST["M_BARK"](1), "ledge")
    for v in half.data.vertices:
        if v.co.y < 0:
            v.co.y = 0.0
    half.data.transform(Matrix.Rotation(math.pi / 2, 4, "Y"))
    half.data.transform(Matrix.Rotation(-math.pi / 2, 4, "X"))
    half.location = (0, 0.05, 0.14)
    ST["bx"]((0.355, 0.074, 0.006), (0, 0.06, 0.137), m=ST["M_DRIFT"](1), bev=0.002, grain=0)
    for x in (-0.12, 0.12):
        ST["branch"]((x, 0.02, 0.095), (x, 0.07, 0.085), 0.009, 0.008, bk[0], seed=int(x * 100) + 90, n=6, segs=2, bend=0.0, mats=bk, mfn=capm)
    # hanging cord behind the top bar
    ST["tube"]([(-0.3, 0.01, 0.56), (-0.15, 0.006, 0.6), (0.0, 0.004, 0.615), (0.15, 0.006, 0.6), (0.3, 0.01, 0.56)], 0.004, rope, 6, "hang")
    print("TRIS trophy_mount", tris_now())
    everything_joined("trophy_mount"); export("trophy_mount")


BUILDERS = [m_crocodile, m_grouper, m_octopus, m_fish_trap, m_crab_trap, m_spit_roast, m_smoker, m_splint,
            m_croc_tooth, m_grouper_scale, m_octopus_ink, m_trophy_mount]
