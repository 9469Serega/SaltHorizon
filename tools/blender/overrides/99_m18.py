"""Milestone 18 models: canoe (dugout), paddle (single blade, hand item).
Conventions: Blender +Z up, forward +Y (= Godot -Z), metres. Helpers are borrowed (not copied) from
overrides/40_stations.py through a runpy namespace (loading it only defines functions; nothing is built).
  * canoe: dugout carved from one log, 4.2 m long (y -2.1 .. +2.1, bow at +Y), 0.75 m wide, hull 0.45 m deep;
    origin at the keel bottom centre (z = 0 is the lowest point of the keel amidships). Open interior,
    two carved thwart seats at y = +0.9 and y = -1.0 whose tops are at z = 0.28.
  * paddle: hand item, same convention as the long tools (spear / rod / axe): shaft along +Y, the fist grips
    the shaft at y = +0.1 (the default tool placement in player.gd: v.position = (0, -0.1, 0)). The T-grip
    is at the top (+Y, y = +0.92) and the leaf blade hangs below the fist (-Y, tip at y = -0.53): 1.45 m."""
import sys, runpy, math, random
L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
globals().update({k: v for k, v in L.items() if not k.startswith("__")})
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, noise
import numpy as np

ST = runpy.run_path("tools/blender/overrides/40_stations.py", run_name="lib40")
HI = runpy.run_path("tools/blender/overrides/90_hand_items.py", run_name="lib90")


def begin(seed=0):
    ST["begin"](seed)
    MATS.clear()


def tris_now(objs=None):
    objs = objs or [o for o in bpy.context.scene.objects if o.type == "MESH"]
    dg = bpy.context.evaluated_depsgraph_get(); t = 0
    for o in objs:
        e = o.evaluated_get(dg); me = e.to_mesh(); me.calc_loop_triangles(); t += len(me.loop_triangles); e.to_mesh_clear()
    return t


def sst1(e0, e1, x):
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3 - 2 * t)


# ====================================================================== CANOE (dugout)
# One tropical log, hollowed by fire and adze. The loft is a closed section loop per station (outer skin,
# rounded gunwale, inner skin) so the hull is watertight and open on top. Both skins get unique UVs
# (u = along the log, v = signed arc length from the keel / floor centre line) and textures painted from
# the real geometry (height of every texel is known): waterline fouling + salt line, sun bleaching,
# bark remnants low on the hull, adze scallops, burnt-and-scraped char in the bilge, seat polish.
CN_LB = 2.15          # bow (+Y) length from the origin, including the carved prow lug
CN_LS = 2.07          # stern
CN_W = 0.375          # max half width (outer, at the sheer)
CN_S = 0.45           # sheer height amidships
CN_TW = 0.042         # side wall thickness
CN_TB = 0.075         # bottom thickness
CN_E = 2.6            # section superellipse exponent: firm bilge, steep sides
CN_K = 15             # points per skin
CN_PO = 1.7           # outer arc length mapped to v 0..1
CN_PI = 1.7           # inner arc length mapped to v 0..1
SEATS = (0.9, -1.0)
SEAT_TOP = 0.28
SEAT_D = 0.17


def cn_u(y):
    return (y + CN_LS) / (CN_LB + CN_LS)


def cn_station(y):
    """Outer half width w, sheer height s, keel z, hollow factor hf (1 = open interior, 0 = solid end)
    and lateral bend dx of the log."""
    bow = y > 0
    a = min(abs(y) / (CN_LB if bow else CN_LS), 1.0)
    p = 2.3 if bow else 2.0
    w = CN_W * max(0.0, 1.0 - a ** p) ** (0.62 if bow else 0.55)
    # the carved lug: the very end keeps a small solid beak instead of closing to a point
    wb = (0.034 if bow else 0.04) * (1.0 - 0.45 * sst1(0.965, 1.0, a))
    w = max(w, wb * sst1(0.80, 0.93, a))
    w *= 1.0 - 0.02 * math.sin(y * 1.7 + 0.4)
    s = CN_S + 0.010 * math.cos(y * 1.2) + 0.006 * math.sin(y * 4.1 + 1.0)
    s += (0.115 if bow else 0.06) * sst1(0.5, 1.0, a) ** 1.6
    zk = (0.21 if bow else 0.17) * sst1(0.42, 1.0, a) ** 1.8
    beak = 0.085 if bow else 0.11                    # beak height at the very tip
    zk = zk + max(0.0, (s - beak) - zk) * sst1(0.86, 0.985, a) ** 1.4
    hf = 1.0 - sst1(0.68, 0.85 if bow else 0.83, a)
    dx = 0.012 * math.sin((y + 0.3) * 0.75)          # a log is never quite straight
    return w, s, zk, hf, dx


def cn_section(y, K=CN_K):
    """Closed section loop (x, z) + part per point: 0 outer, 1 rim, 2 inner.
    Order: left rim outer -> down the outer skin -> right rim -> right gunwale crown -> down the inner skin ->
    left gunwale crown (closes back to the start)."""
    w, s, zk, hf, dx = cn_station(y)
    e = CN_E
    wi = max(w - CN_TW, 0.0) * (hf ** 0.35)
    zi = s - (s - (zk + CN_TB)) * (hf ** 0.6)
    pts = []; parts = []
    for i in range(K + 1):
        ph = -math.pi / 2 + math.pi * i / K
        sx, cz = math.sin(ph), math.cos(ph)
        pts.append((w * math.copysign(abs(sx) ** (2 / e), sx), zk + (s - zk) * (1 - abs(cz) ** (2 / e)))); parts.append(0)
    tw = min(CN_TW, w * 0.5)
    pts.append((w - tw * 0.2, s + 0.011)); parts.append(1)
    pts.append((w - tw * 0.8, s + 0.009)); parts.append(1)
    for i in range(K + 1):
        ph = math.pi / 2 - math.pi * i / K
        sx, cz = math.sin(ph), math.cos(ph)
        pts.append((wi * math.copysign(abs(sx) ** (2 / e), sx), zi + (s - zi) * (1 - abs(cz) ** (2 / e)))); parts.append(2)
    pts.append((-(w - tw * 0.8), s + 0.009)); parts.append(1)
    pts.append((-(w - tw * 0.2), s + 0.011)); parts.append(1)
    return [(x + dx, z) for (x, z) in pts], parts


def cn_arcs(pts, K=CN_K):
    """Signed arc lengths: outer skin (from the keel), and the chain right rim -> crown -> inner -> crown -> left
    rim (from the floor centre)."""
    n = len(pts)
    so = [0.0]
    for k in range(1, K + 1):
        so.append(so[-1] + math.dist(pts[k], pts[k - 1]))
    so = [v - so[-1] / 2 for v in so]
    chain = list(range(K, n)) + [0]
    sc = [0.0]
    for j in range(1, len(chain)):
        sc.append(sc[-1] + math.dist(pts[chain[j]], pts[chain[j - 1]]))
    sc = [v - sc[-1] / 2 for v in sc]
    return so, chain, sc


def cn_ys(NY):
    ys = []
    for i in range(NY + 1):
        t = -1 + 2 * i / NY
        L_ = CN_LB if t > 0 else CN_LS
        ys.append(L_ * 0.997 * math.copysign(abs(t) ** 0.78, t))
    return ys


def cn_hull(mats, NY=72, K=CN_K):
    """Loft the section loops along Y. mats: [outer, inner]."""
    ys = cn_ys(NY)
    verts, faces, fuv, fmi = [], [], [], []
    rings = []; uvo = []; uvi = []
    n = 2 * K + 6
    for y in ys:
        pts, parts = cn_section(y, K)
        so, chain, sc = cn_arcs(pts, K)
        rings.append(len(verts))
        w = cn_station(y)[0]
        for k, (x, z) in enumerate(pts):
            # hand-carved skin: low waviness, independent on the two skins (wall thickness varies)
            ph = 0.0 if parts[k] == 0 else 7.7
            j = noise.noise(Vector((x * 2.5 + ph, y * 1.6, z * 2.5))) * 0.0045 * min(1.0, w / 0.12)
            sx = 1.0 if x >= 0 else -1.0
            verts.append(Vector((x + sx * j, y, z + (0.0 if parts[k] == 1 else j * 0.4))))
        u = cn_u(y)
        uvo.append([(u, 0.5 + so[k] / CN_PO) if k <= K else None for k in range(n)])
        ui = [None] * n
        for c, idx in enumerate(chain):
            ui[idx] = (u, 0.5 + sc[c] / CN_PI)
        uvi.append(ui)
    for r in range(len(ys) - 1):
        a0, a1 = rings[r], rings[r + 1]
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((a0 + k, a1 + k, a1 + k2, a0 + k2))
            if k < K:
                fmi.append(0); U = uvo
            else:
                fmi.append(1); U = uvi
            fuv.append((U[r][k], U[r + 1][k], U[r + 1][k2], U[r][k2]))
    # end caps (the cut end-grain of the lug): fan to the centroid, painted from a corner of the outer map
    for (r, rev) in ((0, False), (len(ys) - 1, True)):
        a = rings[r]
        c = sum((verts[a + k] for k in range(n)), Vector()) / n
        ci = len(verts); verts.append(c)
        u = cn_u(ys[r])
        for k in range(n):
            k2 = (k + 1) % n
            f = (a + k, a + k2, ci) if not rev else (a + k2, a + k, ci)
            faces.append(f); fmi.append(0)
            d1 = verts[a + k] - c; d2 = verts[a + k2] - c
            fuv.append(((u, 0.5 + d1.z * 0.6), (u, 0.5 + d2.z * 0.6), (u, 0.5)) if not rev else ((u, 0.5 + d2.z * 0.6), (u, 0.5 + d1.z * 0.6), (u, 0.5)))
    o = ST["mk"](verts, faces, mats, "hull", True, fuv=fuv, fmi=fmi)
    ST["recalc_normals"](o)
    return o


def cn_inner_at(y, z):
    """Inner half width at height z and the inner floor height."""
    w, s, zk, hf, dx = cn_station(y)
    e = CN_E
    wi = max(w - CN_TW, 0.0) * (hf ** 0.35)
    zi = s - (s - (zk + CN_TB)) * (hf ** 0.6)
    q = min(max(1 - (z - zi) / max(s - zi, 1e-6), 0.0), 1.0)
    cz = q ** (e / 2)
    sx = math.sqrt(max(0.0, 1 - cz * cz))
    return wi * sx ** (2 / e), zi


def cn_seat(y0, m, m_face, top=SEAT_TOP, depth=SEAT_D):
    """Thwart left standing when the log was hollowed: its cross-section is the inner hull section below
    `top` pushed 12 mm into the walls; rounded top edges, faces dished by the adze (thinner at mid height)."""
    wt, zi = cn_inner_at(y0, top)
    dx = cn_station(y0)[4]
    N = 16
    bot = []
    for i in range(N + 1):
        t = -1 + 2 * i / N
        x = wt * t
        lo, hi = zi, top
        for _ in range(30):
            mid = (lo + hi) / 2
            if cn_inner_at(y0, mid)[0] < abs(x): lo = mid
            else: hi = mid
        bot.append((x + math.copysign(0.012, x) * abs(t) ** 4, lo - 0.012))
    xl, xr = bot[0][0], bot[-1][0]
    tp = [(xr - 0.02 - (xr - xl - 0.04) * k / 6, top) for k in range(7)]          # flat seat top, subdivided
    outline = bot + [(xr, top - 0.022), (xr - 0.006, top - 0.006)] + tp + [(xl + 0.006, top - 0.006), (xl, top - 0.022)]
    # loft the outline through 5 slices along y: dished faces (the middle slices are full, the faces are
    # pinched toward mid height) and rounded fore/aft top edges
    zmid = (zi + top) / 2
    slices = [(-0.5, 0.94, -0.012), (-0.47, 0.985, -0.003), (0.0, 1.0, 0.0), (0.47, 0.985, -0.003), (0.5, 0.94, -0.012)]
    verts, faces, fuv = [], [], []
    no = len(outline)
    for (f, sc, dz) in slices:
        yy = y0 + f * depth
        for (x, z) in outline:
            # faces dished: the further from the top/bottom edge, the deeper the scoop (only on the end slices)
            dish = 0.0
            if abs(f) > 0.49:
                dish = 0.007 * max(0.0, 1 - ((z - zmid) / max(top - zmid, 1e-3)) ** 2) * (1 - abs(x) / max(xr, 1e-3)) ** 0.5
            zz = z if z < top - 0.03 else top + dz + (z - top) * sc
            verts.append(Vector((x + dx, yy - math.copysign(dish, f), zz)))
    for s_ in range(len(slices) - 1):
        for k in range(no):
            k2 = (k + 1) % no
            faces.append((s_ * no + k, s_ * no + k2, (s_ + 1) * no + k2, (s_ + 1) * no + k))
    faces.append(tuple(range(no))[::-1])
    faces.append(tuple((len(slices) - 1) * no + k for k in range(no)))
    o = ST["mk"](verts, faces, [m, m_face], "seat", True)
    ST["recalc_normals"](o)
    # top/bottom: uvs inside the seat's own patch of the inner map (painted as polished seat wood);
    # the two adzed faces (flat shaded caps): their own material, planar uvs
    uvl = o.data.uv_layers.active.data
    for p in o.data.polygons:
        cap = abs(p.normal.y) > 0.6
        if cap:
            p.material_index = 1; p.use_smooth = False
        for li in p.loop_indices:
            co = o.data.vertices[o.data.loops[li].vertex_index].co
            if cap:
                uvl[li].uv = (0.5 + (co.x - dx) * 1.2, 0.2 + co.z * 1.2 + (0.3 if co.y > y0 else 0.0))
            else:
                uvl[li].uv = (cn_u(min(max(co.y, y0 - 0.084), y0 + 0.084)), 0.5 + (co.x - dx) / CN_PI)
    return o


# ---------------------------------------------------------------- canoe textures (painted from geometry)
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


def mix(a, b, t):
    t = np.asarray(t, np.float32)
    if t.ndim == 2:
        t = t[..., None]
    return a + (b - a) * t


def colr(val, base):
    return np.stack([val * base[0], val * base[1], val * base[2]], -1).astype(np.float32)


def _h2(i, j, seed):
    v = np.sin(i * 127.1 + j * 311.7 + seed * 74.7) * 43758.5453
    return v - np.floor(v)


def vor(X, Y, seed=0, jit=0.85):
    """Jittered-lattice Voronoi at float coords (cell units): F1, F2, cell id hash."""
    ix = np.floor(X); iy = np.floor(Y)
    f1 = np.full(X.shape, 9.0, np.float32); f2 = np.full(X.shape, 9.0, np.float32); cid = np.zeros(X.shape, np.float32)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            nx = ix + dx; ny = iy + dy
            fx = nx + 0.5 + jit * (_h2(nx, ny, seed) - 0.5)
            fy = ny + 0.5 + jit * (_h2(nx, ny, seed + 7) - 0.5)
            d = np.sqrt((X - fx) ** 2 + (Y - fy) ** 2)
            c = d < f1
            f2 = np.where(c, f1, np.minimum(f2, d)); cid = np.where(c, _h2(nx, ny, seed + 13), cid); f1 = np.where(c, d, f1)
    return f1, f2, cid


def tmat2(name, rgb, h, rough, nstr=1.0, rmap=None):
    return HI["tmat"]("cn_" + name, np.clip(rgb, 0, 1), h, rough, 0.0, nstr, rmap=rmap)


def cn_geo_maps(H, W, inner):
    """Per texel of the (u along the log, v = arc) map: Y, S, Z, X and the chain part (inner/rim)."""
    Y = np.zeros((H, W), np.float32); Z = np.zeros((H, W), np.float32); X = np.zeros((H, W), np.float32)
    P = np.zeros((H, W), np.float32); D = np.zeros((H, W), np.float32)
    v = (np.arange(H) + 0.5) / H
    PP = CN_PI if inner else CN_PO
    S = ((v - 0.5) * PP).astype(np.float32)
    for c in range(W):
        u = (c + 0.5) / W
        y = u * (CN_LB + CN_LS) - CN_LS
        pts, parts = cn_section(y)
        so, chain, sc = cn_arcs(pts)
        if inner:
            idx = chain; arc = np.array(sc)
        else:
            idx = list(range(CN_K + 1)); arc = np.array(so)
        xs = np.array([pts[i][0] for i in idx]); zs = np.array([pts[i][1] for i in idx])
        ps = np.array([1.0 if parts[i] == 1 else 0.0 for i in idx])
        Y[:, c] = y
        Z[:, c] = np.interp(S, arc, zs); X[:, c] = np.interp(S, arc, xs); P[:, c] = np.interp(S, arc, ps)
        D[:, c] = np.abs(S) - arc[-1]           # > 0: outside the used range
    return Y, np.repeat(S[:, None], W, 1), Z, X, P, D


def cn_tex_outer(H=512, W=2048, seed=1810):
    Y, S, Z, X, P, D = cn_geo_maps(H, W, False)
    # grain + adze scallops (elongated along the grain)
    fib = fn2(H, W, 1.1, 70, seed)
    fib2 = fn2(H, W, 2.5, 220, seed + 1)
    big = fn2(H, W, 60, 160, seed + 2)
    wq = fn2(H, W, 40, 120, seed + 15)
    f1, f2, cid = vor(Y / 0.16 + 0.15 * wq, S / 0.07 + 0.1 * wq, seed + 3, jit=0.9)
    dish = f1 ** 2
    ridge = np.exp(-((f2 - f1) / 0.07) ** 2)
    h = 0.22 * fib + 4.5 * dish - 1.0 * ridge + 0.08 * fib2
    val = 0.9 + 0.035 * fib + 0.02 * fib2 + 0.05 * big + 0.08 * (cid - 0.5) + 0.05 * ridge - 0.12 * dish
    # long checks (drying cracks) along the grain
    rng = np.random.default_rng(seed + 4)
    crk = np.zeros((H, W), np.float32)
    wob = fn2(H, W, 30, 200, seed + 5)
    for _ in range(34):
        y0 = rng.uniform(-1.9, 1.9); s0 = rng.uniform(-0.7, 0.7); ln = rng.uniform(0.12, 0.6)
        t = (Y - y0) / ln
        on = np.clip(1 - np.abs(t * 2 - 1) ** 2, 0, 1) * (t > 0) * (t < 1)
        dv = np.abs(S - s0 - 0.004 * wob) * H / CN_PO
        crk = np.maximum(crk, np.exp(-(dv / 0.9) ** 2) * on)
    val -= 0.42 * crk; h -= 2.4 * crk
    wood = colr(val, (0.50, 0.37, 0.25))
    # sun bleaching toward the gunwale, warmer and darker lower down
    bleach = sst(0.16, 0.42, Z) * (0.55 + 0.2 * big)
    lum = wood.mean(-1, keepdims=True)
    grey = np.concatenate([lum * 1.06, lum * 1.03, lum * 0.98], -1) + 0.07
    col = mix(wood, grey, np.clip(bleach, 0, 1))
    # bark remnants: low on the hull and toward the ends, ragged edges
    bn = fn2(H, W, 55, 260, seed + 6) + 0.3 * fn2(H, W, 9, 30, seed + 7) + 0.12 * fn2(H, W, 2, 6, seed + 16)
    ends = sst(1.2, 1.9, np.abs(Y))
    bark_m = np.clip((bn + 0.9 * sst(0.36, 0.06, Z) + 0.35 + 0.4 * ends - 1.15) * 4.0, 0, 1)
    bark_m *= sst(0.42, 0.34, Z)                      # none near the gunwale (that was the cut face)
    fiss = np.abs(fn2(H, W, 5, 60, seed + 8))
    flake = fn2(H, W, 8, 20, seed + 9)
    bval = 0.8 + 0.12 * flake - 0.4 * np.clip(1 - fiss * 1.8, 0, 1) ** 2
    bark = colr(bval, (0.38, 0.32, 0.25))
    lich = np.clip(fn2(H, W, 4, 6, seed + 10) - 1.7, 0, 1) * sst(0.08, 0.2, Z)
    bark = mix(bark, colr(0.9 + 0.1 * flake, (0.58, 0.58, 0.50)), np.clip(lich * 2.5, 0, 1))
    col = mix(col, bark, bark_m)
    h = h * (1 - bark_m) + bark_m * (1.8 + 0.6 * flake - 1.6 * np.clip(1 - fiss * 1.8, 0, 1) ** 2)
    edge = np.clip(bark_m * (1 - bark_m) * 4, 0, 1)            # torn bark edge: a lighter fibrous lip
    col = mix(col, colr(0.95 + 0.0 * flake, (0.55, 0.44, 0.32)), edge * 0.5)
    # waterline: dark wet fouling below, crusty salt line just above it
    wl = 0.165 + 0.012 * np.sin(Y * 2.7) + 0.006 * fn2(H, W, 4, 30, seed + 11)
    below = sst(wl + 0.01, wl - 0.02, Z)
    alg = np.clip(fn2(H, W, 6, 18, seed + 12) * 0.6 + 0.5 * sst(wl, wl - 0.12, Z), 0, 1)
    foul = mix(col * 0.62, colr(0.75 + 0.1 * flake, (0.24, 0.27, 0.16)), alg * 0.75)
    col = mix(col, foul, below)
    salt = np.exp(-((Z - wl - 0.018) / 0.012) ** 2) * np.clip(0.4 + fn2(H, W, 3, 12, seed + 13) * 0.6, 0, 1)
    col = mix(col, colr(0.85 + 0.0 * flake, (0.80, 0.79, 0.74)), np.clip(salt, 0, 1) * 0.55)
    h += 0.6 * salt
    # keel scraped on beaches: pale scratches along the length
    scr = np.clip(fn2(H, W, 0.8, 160, seed + 14) - 1.6, 0, 1) * sst(0.06, 0.0, Z)
    col = mix(col, colr(0.8, (0.62, 0.55, 0.45)), np.clip(scr * 3, 0, 1) * 0.7)
    # the split near the stern (starboard, just under the gunwale, along the grain) that the twine stitches hold
    col, h = cn_split(col, h, Y, Z, X, outer=True)
    rough = 0.9 - 0.25 * below - 0.05 * bleach + 0.05 * bark_m
    return np.clip(col, 0, 1), h, np.clip(rough, 0.3, 1.0)


def cn_tex_inner(H=1024, W=2048, seed=1830):
    Y, S, Z, X, P, D = cn_geo_maps(H, W, True)
    fib = fn2(H, W, 1.2, 60, seed)
    fib2 = fn2(H, W, 3, 200, seed + 1)
    big = fn2(H, W, 80, 200, seed + 2)
    # adze scallops in rows across the grain (inner work is finer and more regular)
    wq = fn2(H, W, 50, 120, seed + 15)
    f1, f2, cid = vor(Y / 0.09 + 0.2 * wq, S / 0.06 + 0.12 * wq, seed + 3, jit=0.85)
    dish = f1 ** 2
    ridge = np.exp(-((f2 - f1) / 0.07) ** 2)
    chatter = np.sin((Y / 0.09) * 2 * math.pi * 7 + fib2 * 2 + wq * 3) * 0.5 + 0.5
    h = 0.18 * fib + 3.5 * dish - 0.7 * ridge + 0.15 * chatter * (1 - ridge)
    val = 0.9 + 0.03 * fib + 0.02 * fib2 + 0.05 * big + 0.05 * (cid - 0.5) + 0.03 * ridge
    wood = colr(val, (0.56, 0.38, 0.24))
    # burnt out and scraped: char survives in the scallop ridges and in blotches low in the hull
    floorz = Z - np.min(np.where(D < 0, Z, 9.0), axis=0, keepdims=True)
    cm = fn2(H, W, 40, 120, seed + 4) + 0.35 * fn2(H, W, 6, 12, seed + 5)
    char_m = np.clip((cm + 0.8 * sst(0.2, 0.03, floorz) + 0.5 * sst(1.3, 1.75, np.abs(Y)) - 1.25) * 1.4, 0, 1) * (1 - P)
    gator_f1, gator_f2, _ = vor(Y / 0.018, S / 0.014, seed + 6)
    gator = np.exp(-((gator_f2 - gator_f1) / 0.08) ** 2)
    scraped = np.clip(1.25 - dish * 2.4 - ridge * 0.4 + 0.35 * fn2(H, W, 5, 9, seed + 17), 0, 1)   # cell centres scraped clean
    charc = colr(0.13 + 0.05 * fib2 - 0.02 * gator, (1.0, 0.88, 0.76))
    keep = char_m * np.clip(1 - scraped * 0.7, 0, 1)
    col = mix(wood, mix(wood * 0.5, charc, 0.6), keep * 0.85)
    h -= 0.3 * gator * keep
    # floor: trodden, damp and darker along the centre, a dusting of sand
    fl = sst(0.2, 0.06, floorz) * sst(0.45, 0.25, np.abs(S)) * (1 - P)
    col = mix(col, col * 0.78, fl * 0.7)
    h *= 1 - 0.45 * fl
    sand = np.clip(fn2(H, W, 2.0, 2.0, seed + 7) - 2.4, 0, 1) * fl * sst(0.1, 0.02, floorz)
    col = mix(col, colr(1.0, (0.66, 0.60, 0.48)), np.clip(sand * 2, 0, 1) * 0.6)
    bilge = sst(0.035, 0.0, floorz) * (1 - P)
    col = mix(col, col * 0.62 + colr(1.0, (0.02, 0.02, 0.0)), bilge * 0.8)
    # gunwale crown: weathered silver, hand-polished; the upper inner wall sun-bleached
    lum = col.mean(-1, keepdims=True)
    grey = np.concatenate([lum * 1.05, lum * 1.03, lum * 0.98], -1) + 0.1
    up = np.clip(P + 0.5 * sst(0.3, 0.45, Z) * (1 - P), 0, 1)
    col = mix(col, grey, up * 0.7)
    h = h * (1 - 0.6 * P)
    # seats (their patches of this map): pale, polished, no char, worn smooth on top
    for y0 in SEATS:
        sm = sst(0.095, 0.08, np.abs(Y - y0)) * (1 - P)
        seat = colr(0.95 + 0.04 * fib + 0.05 * fib2 + 0.05 * (cid - 0.5), (0.58, 0.42, 0.28))
        seat = mix(seat, seat * 0.85, sst(0.12, 0.0, np.abs(S)) * 0.3)
        col = mix(col, seat, sm)
        h = h * (1 - 0.6 * sm)
    col, h = cn_split(col, h, Y, Z, X, outer=False)
    rough = 0.88 - 0.25 * P - 0.1 * fl + 0.05 * keep
    return np.clip(col, 0, 1), h, np.clip(rough, 0.3, 1.0)


def cn_split(col, h, Y, Z, X, outer):
    """Longitudinal split under the starboard gunwale near the stern (y -1.86 .. -1.40): a dark, slightly
    open crack wandering along the grain, ~3 cm below the sheer, on both skins (stitched by the twine loops)."""
    ys0, ys1 = -1.86, -1.40
    on = sst(ys1, ys1 - 0.06, Y) * sst(ys0 - 0.01, ys0 + 0.03, Y) * (X > 0.05)
    zc = np.zeros_like(Z)
    for c in range(Z.shape[1]):
        y = Y[0, c]
        if ys0 - 0.02 < y < ys1 + 0.02:
            zc[:, c] = cn_station(y)[1] - 0.032 + 0.006 * math.sin(y * 23.0) + 0.003 * math.sin(y * 61.0)
    taper = np.clip((ys1 - Y) / 0.3, 0.25, 1.0)
    d = np.abs(Z - zc) / (0.0016 * taper + 0.0004)
    crack = np.exp(-d ** 2) * on
    lip = np.exp(-(d / 4.0) ** 2) * on
    col = mix(col, col * 0.8, lip * 0.5)
    col = mix(col, colr(1.0, (0.06, 0.045, 0.03)), np.clip(crack * 1.2, 0, 1))
    h = h - 3.0 * crack - 0.5 * lip
    return col, h


def cn_seat_face_mat(S=256, seed=1860):
    """Adzed faces of the thwarts: short scallops across the face, end-ish grain, a little char in the corners."""
    v, u = np.mgrid[0:S, 0:S].astype(np.float32)
    u = (u + 0.5) / S; v = (v + 0.5) / S
    fib = fn2(S, S, 2.5, 0.9, seed)
    big = fn2(S, S, 40, 40, seed + 1)
    f1, f2, cid = vor(u / 0.16, v / 0.2, seed + 2, jit=0.8)
    dish = f1 ** 2
    ridge = np.exp(-((f2 - f1) / 0.06) ** 2)
    val = 0.9 + 0.025 * fib + 0.04 * big + 0.05 * (cid - 0.5) + 0.03 * ridge - 0.05 * dish
    col = colr(val, (0.56, 0.40, 0.26))
    soot = np.clip(fn2(S, S, 30, 30, seed + 3) - 1.3, 0, 1) * np.clip(1 - ridge, 0, 1)
    col = mix(col, col * 0.55, np.clip(soot, 0, 1) * 0.4)
    h = 0.15 * fib + 3.0 * dish - 0.6 * ridge
    return tmat2("seat_face", col, h, 0.85, nstr=1.2)


def cn_mats():
    co, ho, ro = cn_tex_outer()
    ci, hi_, ri = cn_tex_inner()
    outer = tmat2("hull_out", co, ho, 0.88, nstr=2.2, rmap=ro)
    inner = tmat2("hull_in", ci, hi_, 0.85, nstr=1.3, rmap=ri)
    return outer, inner


def cn_coir():
    rgb, h = ST["T_rope"]((0.46, 0.35, 0.22), 1840, twists=3, strands=3)
    return ST["tex_mat"]("cn_coir", rgb, h, 0.95, 2.0)


def m_canoe():
    begin(1801)
    outer, inner = cn_mats()
    rope = cn_coir()
    cn_hull([outer, inner])
    sf = cn_seat_face_mat()
    for y0 in SEATS:
        cn_seat(y0, inner, sf)
    # ---- painter: lashed round the neck of the bow lug, the tail hanging over the starboard bow
    wb, sb, zb, _, dxb = cn_station(2.03)
    zc = (sb + zb) / 2 + 0.008
    for k in range(4):     # turns hug the beak: an ellipse round its section
        yk = 2.015 + k * 0.016
        w_, s_, z_, _, d_ = cn_station(yk)
        ring = []
        for j in range(13):
            a = 2 * math.pi * j / 12
            ring.append((d_ + math.cos(a) * (w_ + 0.007), yk + 0.004 * math.sin(a), (s_ + z_) / 2 + math.sin(a) * ((s_ - z_) / 2 + 0.007)))
        ST["tube"](ring, 0.0068, rope, 6, "turn", caps=False)
    w1, s1, z1, _, d1 = cn_station(2.0)
    tail = [(d1 + w1 + 0.006, 2.04, (s1 + z1) / 2), (d1 + w1 + 0.022, 2.0, z1 + 0.005), (d1 + w1 + 0.04, 1.95, z1 - 0.06),
            (d1 + w1 + 0.058, 1.885, z1 - 0.12), (d1 + w1 + 0.075, 1.84, z1 - 0.17), (d1 + w1 + 0.1, 1.83, z1 - 0.2),
            (d1 + w1 + 0.12, 1.85, z1 - 0.215)]
    ST["tube"](tail, 0.0075, rope, 6, "painter")
    kn = tail[-1]
    ST["rock"](0.014, (kn[0], kn[1], kn[2] + 0.004), (1.0, 1.0, 1.2), rope, seed=3, sub=1, amp=0.25)
    # ---- a split near the stern, stitched across the gunwale with twine
    for k, yk in enumerate((-1.50, -1.56, -1.62, -1.68)):
        w_, s_, z_, _, d_ = cn_station(yk)
        cx = d_ + w_ - CN_TW / 2
        loop = []
        for j in range(11):
            a = 2 * math.pi * j / 10
            loop.append((cx + math.cos(a) * (CN_TW / 2 + 0.006), yk + 0.012 * math.cos(a), s_ - 0.03 + math.sin(a) * 0.048))
        ST["tube"](loop, 0.0035, rope, 5, "stitch", caps=False)
    # ---- coconut-shell bailer behind the stern seat
    yb = -1.42
    wt, zf = cn_inner_at(yb, 0.2)
    shell = ST["M_FLAT"]("coco_shell", (0.27, 0.17, 0.10), rough=0.55, var=0.12)
    prof = [(0.0, 0.0), (0.035, 0.004), (0.058, 0.02), (0.068, 0.045), (0.07, 0.062), (0.064, 0.064), (0.062, 0.046),
            (0.052, 0.024), (0.032, 0.011), (0.0, 0.007)]
    b = ST["lathe"](prof, 18, shell, "bailer", us=6, vs=6)
    b.location = (0.06, yb, zf - 0.008); b.rotation_euler = (0.2, -0.32, 0.4)
    print("TRIS canoe", tris_now())
    everything_joined("canoe"); export("canoe")


# ====================================================================== PADDLE
# Carved from one board of hardwood: leaf blade with a raised spine on both faces, slightly oval shaft with
# long knife facets, the T-grip carved in one piece with a flared neck. A coir whipping above the throat
# holds a split. One painted map: u along the paddle (y -0.54 .. 1.0), v = arc length round the section
# (the +x edge at v = 0); the T-grip bar is mapped into a free corner (u > 0.85, v 0.3 .. 0.9).
PD_Y0, PD_Y1 = -0.54, 1.0
PD_P = 0.38           # arc length mapped to v 0..1
PD_TIP, PD_THROAT, PD_NECK, PD_TOP = -0.53, -0.05, 0.80, 0.875
PD_GY = 0.888         # T-grip bar centre


def pd_u(y):
    return (y - PD_Y0) / (PD_Y1 - PD_Y0)


def pd_shape(y):
    """Half width hw (x), half thickness at the centre tc (z), spine half width sw, edge half thickness te,
    and the 'roundness' r (1 = shaft ellipse, 0 = blade lens)."""
    shaft_hw = 0.0168 - 0.0012 * sst1(0.1, 0.8, y)
    shaft_tc = 0.0156 - 0.001 * sst1(0.1, 0.8, y)
    if y <= PD_THROAT:
        t = (y - PD_TIP) / (PD_THROAT - PD_TIP)              # 0 tip -> 1 throat
        if t < 0.42:                                          # ogive tip, rounded point
            hw = 0.081 * math.sin(math.pi / 2 * t / 0.42) ** 0.62
        else:                                                 # long taper into the throat
            hw = shaft_hw + (0.081 - shaft_hw) * math.cos(math.pi / 2 * (t - 0.42) / 0.58) ** 1.25
        hw = max(hw, 0.003)
        tc = 0.0055 + 0.0085 * sst1(0.0, 1.0, t) ** 1.3
        tc = max(tc, shaft_tc * sst1(0.8, 1.0, t))
        sw = 0.012 + 0.006 * t
        te = 0.0018 + 0.0008 * t
        r = sst1(0.86, 1.0, t)
        return hw, tc, sw, te, r
    if y < PD_NECK:
        k = sst1(PD_THROAT, PD_THROAT + 0.03, y)
        return shaft_hw, shaft_tc, 0.012, 0.004, 1.0
    t = (y - PD_NECK) / (PD_TOP - PD_NECK)
    return shaft_hw + 0.017 * sst1(0.0, 1.0, t) ** 1.6, shaft_tc + 0.0035 * sst1(0.0, 1.0, t), 0.012, 0.004, 1.0


def pd_section(y, n=20):
    """Closed loop of (x, z), starting at the +x edge, over the +z face, back under the -z face."""
    hw, tc, sw, te, r = pd_shape(y)
    pts = []
    for k in range(n):
        a = 2 * math.pi * k / n
        c, s_ = math.cos(a), math.sin(a)
        # shaft: ellipse
        xe, ze = hw * c, tc * s_
        # blade: lens with a raised spine
        xb = hw * math.copysign(abs(c) ** 0.8, c)
        q = abs(xb) / max(hw, 1e-6)
        zb = te + (tc - te) * 0.45 * (1 - q ** 1.6) + (tc - te) * 0.55 * math.exp(-(xb / sw) ** 2)
        zb = math.copysign(zb, s_) * min(1.0, abs(s_) * 3.0)
        pts.append((xe * r + xb * (1 - r), ze * r + zb * (1 - r)))
    return pts


def pd_arcs(pts):
    s_ = [0.0]
    for k in range(1, len(pts) + 1):
        s_.append(s_[-1] + math.dist(pts[k % len(pts)], pts[k - 1]))
    return s_


def pd_ys():
    ys = [PD_TIP + 0.0006]
    for i in range(1, 25):
        t = i / 24
        ys.append(PD_TIP + (PD_THROAT - PD_TIP) * (t ** 0.85))
    for y in (-0.03, -0.01, 0.02, 0.1, 0.25, 0.4, 0.55, 0.68, 0.78):
        ys.append(y)
    for i in range(0, 7):
        ys.append(PD_NECK + (PD_TOP - PD_NECK) * i / 6)
    return ys


def pd_body(m, n=20):
    ys = pd_ys()
    verts, faces, fuv = [], [], []
    for y in ys:
        pts = pd_section(y, n)
        bend = 0.0025 * math.sin((y + 0.53) / 1.4 * math.pi)        # the board's slight bow
        for (x, z) in pts:
            verts.append(Vector((x, y, z + bend)))
    for i in range(len(ys) - 1):
        pa = pd_arcs(pd_section(ys[i], n)); pb = pd_arcs(pd_section(ys[i + 1], n))
        ua, ub = pd_u(ys[i]), pd_u(ys[i + 1])
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((i * n + k, i * n + k2, (i + 1) * n + k2, (i + 1) * n + k))
            fuv.append(((ua, pa[k] / PD_P), (ua, pa[k + 1] / PD_P), (ub, pb[k + 1] / PD_P), (ub, pb[k] / PD_P)))
    # tip cap (tiny) and the top cap (hidden inside the grip bar)
    last = len(ys) - 1
    faces.append(tuple(range(n))[::-1]); fuv.append(tuple((pd_u(ys[0]), 0.02 * k / n) for k in range(n))[::-1])
    faces.append(tuple(last * n + k for k in range(n))); fuv.append(tuple((0.99, 0.95) for k in range(n)))
    o = ST["mk"](verts, faces, [m], "paddle", True, fuv=fuv)
    ST["recalc_normals"](o)
    return o


def pd_grip(m):
    """T-grip bar along x: a turned capsule, thickest in the middle, rounded ends that dip a little (palm swell)."""
    prof = []
    L_ = 0.075
    for i in range(7):                                   # hemispherical end
        a = -math.pi / 2 + (math.pi / 2) * i / 6
        prof.append((0.0158 * math.cos(a), -L_ + 0.0158 + 0.0158 * math.sin(a)))
    for i in range(1, 8):
        t = i / 8
        z = -L_ + 0.0158 + (L_ - 0.0158) * t
        prof.append((0.0158 + 0.0037 * math.sin(math.pi / 2 * t), z))
    prof = prof + [(r, -z) for (r, z) in reversed(prof[:-1])]
    o = ST["lathe"](prof, 14, [m], "tgrip", smooth=True, uv_unit=True, phase=math.pi / 14)
    me = o.data
    R = Matrix.Rotation(math.pi / 2, 4, "Y")
    me.transform(R)
    for v in me.vertices:
        v.co.y += PD_GY - 0.009 * (v.co.x / 0.072) ** 2
    uvl = me.uv_layers.active.data
    for l in uvl:
        l.uv = (0.86 + l.uv.x * 0.12, 0.3 + l.uv.y * 0.6)
    return o


def pd_geo_maps(H, W, n=20):
    """Per texel: Y, lateral x, z, face (+1 top / -1 bottom), distance to the edge (m), inside-range mask."""
    Y = np.zeros((H, W), np.float32); X = np.zeros((H, W), np.float32); Z = np.zeros((H, W), np.float32)
    E = np.zeros((H, W), np.float32); M = np.zeros((H, W), np.float32)
    v = (np.arange(H) + 0.5) / H * PD_P
    for c in range(W):
        y = PD_Y0 + (c + 0.5) / W * (PD_Y1 - PD_Y0)
        yc = min(max(y, PD_TIP), PD_TOP)
        pts = pd_section(yc, n); arc = np.array(pd_arcs(pts))
        xs = np.array([p[0] for p in pts] + [pts[0][0]]); zs = np.array([p[1] for p in pts] + [pts[0][1]])
        Y[:, c] = y; X[:, c] = np.interp(v, arc, xs); Z[:, c] = np.interp(v, arc, zs)
        hw = pd_shape(yc)[0]
        E[:, c] = hw - np.abs(X[:, c]); M[:, c] = v <= arc[-1]
    return Y, X, Z, E, M


def pd_tex(H=256, W=1024, seed=1850):
    Y, X, Z, E, M = pd_geo_maps(H, W)
    u = (np.arange(W)[None, :] + 0.5) / W; vv = (np.arange(H)[:, None] + 0.5) / H
    fib = fn2(H, W, 0.9, 50, seed)
    big = fn2(H, W, 40, 200, seed + 1)
    # quarter-sawn grain: straight growth lines along the paddle, wandering a little
    gl = np.sin((X * 160 + Y * 3.0 + 0.6 * fn2(H, W, 30, 300, seed + 2)) * 2 * math.pi) * 0.5 + 0.5
    lines = gl ** 8
    val = 0.9 + 0.025 * fib + 0.05 * big - 0.12 * lines
    h = 0.25 * fib - 0.7 * lines
    # long knife facets on the shaft (bands round the section that change every ~15 cm)
    shaft = sst(PD_THROAT, PD_THROAT + 0.04, Y) * sst(PD_NECK + 0.02, PD_NECK - 0.01, Y)
    ang = np.arctan2(Z, X)
    fid = np.floor((ang + math.pi) / (2 * math.pi) * 9 + np.floor(Y / 0.15) * 0.37)
    fac = _h2(fid, np.floor(Y / 0.15), seed) - 0.5
    val += 0.06 * fac * shaft
    col = colr(val, (0.50, 0.34, 0.21))
    # blade: dark water-stained below a soft tide line, pale abraded edges and tip
    tide = -0.3 + 0.012 * np.sin(X * 60) + 0.008 * fn2(H, W, 6, 20, seed + 3)
    wet = sst(tide + 0.06, tide - 0.08, Y)
    col = mix(col, col * np.array((0.68, 0.64, 0.6), np.float32), wet * 0.8)
    tl = np.exp(-((Y - tide) / 0.01) ** 2) * (Y < PD_THROAT)
    col = mix(col, colr(0.9, (0.6, 0.55, 0.47)), np.clip(tl * 0.2, 0, 1))
    blade = (Y < PD_THROAT).astype(np.float32)
    worn = (sst(0.008, 0.0, E) * blade + sst(PD_TIP + 0.06, PD_TIP, Y)) * np.clip(0.6 + 0.6 * fn2(H, W, 3, 10, seed + 4), 0, 1)
    col = mix(col, colr(0.95 + 0.05 * fib, (0.70, 0.58, 0.44)), np.clip(worn, 0, 1) * 0.75)
    h -= 0.6 * np.clip(fn2(H, W, 2, 4, seed + 5) - 1.2, 0, 1) * np.clip(worn, 0, 1)
    # a hairline split running up from the tip
    sp = np.exp(-((X - 0.006 - 0.002 * np.sin(Y * 40)) / 0.0008) ** 2) * sst(-0.36, -0.44, Y) * blade
    col = mix(col, col * 0.35, np.clip(sp, 0, 1)); h -= 2.0 * sp
    # handling patina (darker, polished) where the hands go: lower grip and the T-grip
    pat = (np.exp(-((Y - 0.1) / 0.09) ** 2) + sst(0.78, 0.86, Y)) * (1 - 0.3 * fn2(H, W, 10, 40, seed + 6) ** 2)
    col = mix(col, col * np.array((0.72, 0.66, 0.6), np.float32), np.clip(pat, 0, 1) * 0.55)
    h *= 1 - 0.4 * np.clip(pat, 0, 1)
    # T-grip bar region: grain along v, end grain at both ends
    gr = (u > 0.85) & (vv > 0.28) & (vv < 0.92)
    gb = np.sin((u * 40 + 0.3 * fn2(H, W, 30, 40, seed + 7)) * 2 * math.pi) * 0.5 + 0.5
    gfib = fn2(H, W, 40, 0.9, seed + 8)
    gval = (0.9 + 0.05 * gfib - 0.15 * gb ** 8) * 0.75
    eg = sst(0.33, 0.30, vv) + sst(0.87, 0.9, vv)
    gcol = colr(gval, (0.50, 0.34, 0.21))
    gcol = mix(gcol, gcol * 0.7, np.clip(eg, 0, 1))
    col = np.where(gr[..., None], gcol, col)
    h = np.where(gr, 0.35 * gfib - 0.8 * gb ** 8, h)
    rough = 0.72 - 0.25 * np.clip(pat, 0, 1) - 0.12 * wet + 0.1 * np.clip(worn, 0, 1)
    rough = np.where(gr, 0.5, rough)
    return np.clip(col, 0, 1), h, np.clip(rough, 0.3, 1.0)


def m_paddle():
    begin(1802)
    rgb, h, rr = pd_tex()
    wood = tmat2("paddle", rgb, h, 0.7, nstr=0.8, rmap=rr)
    pd_body(wood)
    pd_grip(wood)
    # coir whipping above the throat
    coir = cn_coir()
    ST["helix"]((0, 0.012, 0), (0, 0.05, 0), 0.0188, 7, 0.0022, coir, n=5, seg=12)
    for y in (0.012, 0.05):
        ring = [(math.cos(a) * 0.0195, y, math.sin(a) * 0.0185) for a in [2 * math.pi * k / 12 for k in range(13)]]
        ST["tube"](ring, 0.0024, coir, 5, "whip", caps=False)
    print("TRIS paddle", tris_now())
    everything_joined("paddle"); export("paddle")


BUILDERS = [m_canoe, m_paddle]
