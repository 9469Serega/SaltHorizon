"""Seamless PBR ground textures (albedo + normal + roughness in alpha) for island terrain.
Spectral synthesis (FFT) gives tileable noise; wrapped Voronoi gives pebbles and the fractures on rock tops.
  python3 tools/make_textures.py [OUT_DIR] [name ...]     (names: sand grass rock rocktop mud; default all)
M18: "rock" is now the cliff face (bedded, jointed, weathered rock; used by the side projections of the
triplanar terrain shader, rows = world up) and "rocktop" the same rock seen from above (no strata)."""
import numpy as np, os, sys
from PIL import Image
N = 1024
OUT = sys.argv[1] if len(sys.argv) > 1 else "assets/textures"
ONLY = set(sys.argv[2:])
def want(name):
    return not ONLY or name in ONLY
rng = np.random.default_rng(7)
fy = np.fft.fftfreq(N)[:, None]; fx = np.fft.fftfreq(N)[None, :]
FR = np.sqrt(fx * fx + fy * fy); FR[0, 0] = 1.0

def fnoise(beta, lo=0.0, hi=0.5, seed=None, aniso=None):
    r = np.random.default_rng(seed)
    w = r.standard_normal((N, N)) + 1j * r.standard_normal((N, N))
    f = FR.copy()
    if aniso is not None:  # stretch: (sx, sy)
        f = np.sqrt((fx * aniso[0]) ** 2 + (fy * aniso[1]) ** 2); f[0, 0] = 1.0
    amp = f ** (-beta / 2.0)
    amp[(f < lo) | (f > hi)] = 0.0
    x = np.real(np.fft.ifft2(w * amp))
    x -= x.min(); x /= x.max() + 1e-9
    return x

def voronoi(cells, seed):
    r = np.random.default_rng(seed)
    pts = r.random((cells, 2)) * N
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    d1 = np.full((N, N), 1e9, np.float32); d2 = np.full((N, N), 1e9, np.float32); idx = np.zeros((N, N), np.int32)
    for i, (px, py) in enumerate(pts):
        dx = np.abs(xx - px); dx = np.minimum(dx, N - dx)
        dy = np.abs(yy - py); dy = np.minimum(dy, N - dy)
        d = np.sqrt(dx * dx + dy * dy)
        m = d < d1
        d2 = np.where(m, d1, np.minimum(d2, d)); idx = np.where(m, i, idx); d1 = np.where(m, d, d1)
    return d1, d2, idx

def normal_from_height(h, strength):
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    n = np.dstack([-gx, gy, np.ones_like(h)])   # OpenGL-style green up, Godot expects this
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return ((n * 0.5 + 0.5) * 255).astype(np.uint8)

def save(name, rgb, rough, h, strength):
    a = np.clip(rgb, 0, 1)
    img = np.dstack([a, np.clip(rough, 0, 1)])
    Image.fromarray((img * 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, name + "_albedo.png"))
    Image.fromarray(normal_from_height(h, strength), "RGB").save(os.path.join(OUT, name + "_normal.png"))
    print("saved", name)

def col(c, x):  # colour ramp helper: c=(r,g,b) times scalar field
    return np.dstack([x * c[0], x * c[1], x * c[2]])

# --- M18 terrain: helpers and the new rock (cliff strata + rock top)
def sst(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def contour_dist(f, levels):
    """Pixel distance to the nearest iso-line f*levels = integer (periodic field -> periodic lines)."""
    q = f * levels
    d = 0.5 - np.abs(np.mod(q, 1.0) - 0.5)
    g = np.sqrt((np.roll(q, -1, 1) - np.roll(q, 1, 1)) ** 2 + (np.roll(q, -1, 0) - np.roll(q, 1, 0)) ** 2) * 0.5 + 1e-4
    return d / g, np.floor(q).astype(int)
def lerp(a, b, t):
    return a * (1 - t[..., None]) + b * t[..., None]

yy, xx = np.mgrid[0:N, 0:N].astype(np.float64)
yi = yy.astype(int); xi = xx.astype(int)

def strata(seed=200):
    """Cliff faces (side projections, rows = world up): weathered bedded limestone / sandstone. Beds of uneven
    thickness with a dark recess under each one, staggered near-vertical joints that split the beds into blocks,
    grain, solution pits on some beds, dark rain streaks, a little moss in the recesses and crust lichen."""
    rng = np.random.default_rng(seed)
    K = 6
    warp = (fnoise(3.2, 0.0, 0.006, seed + 1) - 0.5) * 0.32 + (fnoise(2.2, 0.004, 0.05, seed + 2) - 0.5) * 0.05
    yc = yy / N * K + warp
    tw = rng.uniform(0.45, 1.6, K); tw *= K / tw.sum()          # bed thicknesses, none paper thin
    bnd = np.concatenate([[0.0], np.cumsum(tw)]) + rng.random() * 0.5
    ycm = np.mod(yc - bnd[0], K) + bnd[0]
    li = np.clip(np.searchsorted(bnd, ycm, side="right") - 1, 0, K - 1)
    th = (bnd[1:] - bnd[:-1])
    thick_px = th[li] * N / K
    t = (ycm - bnd[li]) / th[li]                 # 0 at the base of a bed, 1 at its top
    ero = (fnoise(1.6, 0.01, 0.15, seed + 20) - 0.5) * 14.0     # chipped, eroded bed edges
    dbot = np.maximum(t * thick_px + ero, 0.0); dtop = np.maximum((1 - t) * thick_px - ero * 0.6, 0.0)
    hard = rng.uniform(0.5, 1.0, K)[li]
    ltone = rng.uniform(-1, 1, K)[li]
    lhue = rng.uniform(-1, 1, K)[li]
    lpit = (rng.random(K) < 0.45)[li].astype(float)
    # joints: 2-5 per bed, near vertical (common tilt per bed) with a small wobble, staggered from bed to bed
    wob = (fnoise(1.8, 0.005, 0.1, seed + 3) - 0.5) * 9.0
    jd = np.full((N, N), 1e9); blk = np.zeros((N, N), int)
    for i in range(K):
        m = li == i
        nj = rng.integers(2, 6)
        xs = np.sort(rng.random(nj) * N)
        tilt = rng.uniform(-0.25, 0.25)
        xe = xx[m] - tilt * (ycm[m] - bnd[i]) * N / K + wob[m]
        best = np.full(xe.shape, 1e9)
        for xk in xs:
            d = np.abs(np.mod(xe - xk + N / 2, N) - N / 2)
            best = np.minimum(best, d)
        jd[m] = best
        blk[m] = np.searchsorted(xs, np.mod(xe, N)) % nj + i * 8
    jbrk = sst(0.25, 0.5, fnoise(2.2, 0.0, 0.03, seed + 4))   # joints close up in places
    # bed partings close up along a bed in places (no endless contour lines across a whole cliff)
    rbrk = 0.25 + 0.75 * sst(0.32, 0.6, fnoise(2.2, 0.0, 0.035, seed + 25))
    dbe = dbot + (1.0 - rbrk) * 22.0; dte = dtop + (1.0 - rbrk) * 9.0
    edge = np.minimum(np.minimum(jd / 7.0, dbe / 18.0), dte / 7.0)
    blockh = sst(0.0, 1.0, edge)
    btone = np.random.default_rng(seed + 5).uniform(-1, 1, 64)[blk % 64]
    recess = np.exp(-(dbe / 9.0) ** 2)
    jline = np.exp(-(jd / 1.4) ** 2) * jbrk
    blockh = 1.0 - (1.0 - blockh) * np.maximum(jbrk, sst(0.0, 1.0, np.minimum(dbe / 18.0, dte / 7.0)))
    grain = fnoise(0.4, 0.1, 0.5, seed + 6)
    mid = fnoise(1.8, 0.008, 0.25, seed + 7)
    big = fnoise(2.8, 0.0, 0.03, seed + 8)
    pits = sst(0.74, 0.86, fnoise(0.8, 0.05, 0.5, seed + 9)) * lpit * sst(0.35, 0.6, fnoise(2.2, 0.002, 0.08, seed + 10))
    # fine laminae inside the beds and spalled patches where a skin of rock has flaked off
    lam = np.sin(ycm * 2 * np.pi * 9.0 + (fnoise(2.0, 0.002, 0.05, seed + 21) - 0.5) * 6.0) * sst(0.4, 0.7, fnoise(2.2, 0.0, 0.05, seed + 22))
    spn = fnoise(2.2, 0.003, 0.08, seed + 23)
    spall = sst(0.66, 0.69, spn)
    srim = np.exp(-((spn - 0.675) / 0.008) ** 2)
    bump = fnoise(1.4, 0.01, 0.2, seed + 24)
    h = (0.55 * blockh * (0.7 + 0.3 * hard) + 0.06 * btone * blockh + 0.3 * mid + 0.18 * bump + 0.06 * grain - 0.42 * recess
         - 0.35 * jline - 0.14 * pits + 0.025 * lam - 0.08 * spall)
    val = 0.93 + 0.05 * ltone + 0.04 * btone + 0.17 * (mid - 0.5) + 0.1 * (bump - 0.5) + 0.16 * (grain - 0.5) + 0.12 * (big - 0.5) + 0.025 * lam
    val *= 1.0 - 0.32 * recess - 0.38 * jline - 0.28 * pits - 0.1 * (1 - blockh) - 0.18 * srim
    val += 0.035 * spall
    val += 0.06 * np.exp(-(dtop / 5.0) ** 2) * hard              # sunlit worn lip at the top of each bed
    warm = np.array([0.64, 0.585, 0.5]); grey = np.array([0.58, 0.57, 0.545]); ochre = np.array([0.66, 0.55, 0.42])
    hue = np.clip(0.5 + 0.4 * lhue + 0.5 * (big - 0.5), 0, 1)
    base = lerp(np.broadcast_to(warm, (N, N, 3)), np.broadcast_to(grey, (N, N, 3)), hue)
    base = lerp(base, np.broadcast_to(ochre, (N, N, 3)), sst(0.6, 0.85, fnoise(2.4, 0.0, 0.05, seed + 11)) * 0.5)
    rgb = base * val[..., None]
    # rain streaks running down from the bed lips (down = -row): long in y, thin in x
    st = fnoise(1.2, 0.006, 0.07, seed + 12, aniso=(1.0, 12.0))
    smask = sst(0.35, 0.75, fnoise(2.4, 0.0, 0.04, seed + 13))
    streak = sst(0.58, 0.78, st) * smask * (0.4 + 0.6 * t)
    rgb *= (1.0 - 0.2 * streak)[..., None]
    mn = fnoise(1.6, 0.002, 0.2, seed + 14)
    moss = np.clip((recess * 1.3 + jline * 0.8) * sst(0.42, 0.66, mn), 0, 1) * 0.85
    moss += sst(0.62, 0.8, mn) * np.exp(-(dtop / 10.0) ** 2) * 0.35
    moss = np.clip(moss, 0, 0.85)
    mcol = np.dstack([0.25 + 0.08 * mid, 0.3 + 0.08 * mid, 0.15 + 0.03 * mid])
    rgb = lerp(rgb, mcol, moss)
    lich = sst(0.7, 0.78, fnoise(1.0, 0.01, 0.3, seed + 15)) * sst(0.5, 0.75, fnoise(2.0, 0.0, 0.06, seed + 16)) * blockh
    rgb = lerp(rgb, np.broadcast_to(np.array([0.8, 0.8, 0.74]), (N, N, 3)), lich * 0.5)
    lich2 = sst(0.8, 0.85, fnoise(0.9, 0.02, 0.3, seed + 17)) * sst(0.6, 0.8, fnoise(2.0, 0.0, 0.06, seed + 18)) * blockh
    rgb = lerp(rgb, np.broadcast_to(np.array([0.8, 0.58, 0.25]), (N, N, 3)), lich2 * 0.45)
    rough = 0.84 + 0.06 * moss - 0.06 * np.exp(-(dtop / 5.0) ** 2) + 0.06 * (grain - 0.5)
    return rgb, rough, h

def voronoi_w(cells, seed, wx, wy):
    """Wrapped Voronoi on a domain-warped grid: f1, f2 distances (px) and the cell index."""
    r = np.random.default_rng(seed)
    pts = r.random((cells, 2)) * N
    px_ = xx + wx; py_ = yy + wy
    d1 = np.full((N, N), 1e9); d2 = np.full((N, N), 1e9); idx = np.zeros((N, N), np.int32)
    for i, (cx, cy) in enumerate(pts):
        dx = np.abs(np.mod(px_ - cx + N / 2, N) - N / 2)
        dy = np.abs(np.mod(py_ - cy + N / 2, N) - N / 2)
        d = np.sqrt(dx * dx + dy * dy)
        m = d < d1
        d2 = np.where(m, d1, np.minimum(d2, d)); idx = np.where(m, i, idx); d1 = np.where(m, d, d1)
    return d1, d2, idx

def rocktop(seed=300):
    """Rock seen from above (top projection, no strata): wind- and rain-worn surface with a sparse, broken and
    jagged fracture network (domain-warped, most edges closed up, so no outlined cells), solution pits, grit in
    the hollows, crust lichen and moss in the cracks."""
    big = fnoise(2.8, 0.0, 0.03, seed + 1)
    mid = fnoise(1.8, 0.006, 0.25, seed + 2)
    grain = fnoise(0.4, 0.1, 0.5, seed + 3)
    wx = (fnoise(2.0, 0.002, 0.08, seed + 4) - 0.5) * 70.0
    wy = (fnoise(2.0, 0.002, 0.08, seed + 5) - 0.5) * 70.0
    d1, d2, idx = voronoi_w(22, seed + 6, wx, wy)
    e1 = (d2 - d1) * 0.5
    b1 = sst(0.42, 0.58, fnoise(2.4, 0.0, 0.03, seed + 7))      # about half of the edges are open cracks
    crack1 = np.exp(-(e1 / 1.6) ** 2) * b1
    wx2 = (fnoise(1.8, 0.004, 0.06, seed + 8) - 0.5) * 30.0
    wy2 = (fnoise(1.8, 0.004, 0.06, seed + 9) - 0.5) * 30.0
    f1, f2, _ = voronoi_w(90, seed + 10, wx2, wy2)
    e2 = (f2 - f1) * 0.5
    b2 = sst(0.55, 0.7, fnoise(2.0, 0.0, 0.06, seed + 11))
    crack2 = np.exp(-(e2 / 1.0) ** 2) * b2
    near = sst(0.0, 1.0, e1 / 10.0)
    hollow = sst(0.55, 0.3, mid * 0.7 + big * 0.3)
    pits = sst(0.75, 0.87, fnoise(0.8, 0.05, 0.5, seed + 12)) * sst(0.4, 0.65, fnoise(2.2, 0.0, 0.06, seed + 13))
    h = 0.55 * big + 0.3 * mid + 0.05 * grain + 0.12 * (1 - (1 - near) * b1) - 0.5 * crack1 - 0.3 * crack2 - 0.15 * pits
    val = 0.92 + 0.14 * (big - 0.5) + 0.12 * (mid - 0.5) + 0.14 * (grain - 0.5)
    val *= 1.0 - 0.42 * crack1 - 0.3 * crack2 - 0.25 * pits
    hue = sst(0.3, 0.7, fnoise(2.6, 0.0, 0.04, seed + 14))
    base = lerp(np.broadcast_to(np.array([0.63, 0.58, 0.5]), (N, N, 3)), np.broadcast_to(np.array([0.585, 0.57, 0.535]), (N, N, 3)), hue)
    rgb = base * val[..., None]
    grit = np.clip(hollow * 0.5 + crack1 * 0.4, 0, 1) * sst(0.4, 0.6, fnoise(1.0, 0.02, 0.4, seed + 15))
    rgb = lerp(rgb, np.broadcast_to(np.array([0.5, 0.43, 0.34]), (N, N, 3)) * (0.85 + 0.3 * grain)[..., None], grit * 0.6)
    mn = fnoise(1.6, 0.002, 0.2, seed + 16)
    moss = np.clip((crack1 * 0.9 + crack2 * 0.5 + hollow * 0.4) * sst(0.52, 0.72, mn), 0, 0.8)
    rgb = lerp(rgb, np.dstack([0.26 + 0.08 * mid, 0.31 + 0.08 * mid, 0.15 + 0.03 * mid]), moss)
    lich = sst(0.7, 0.78, fnoise(1.0, 0.01, 0.3, seed + 17)) * sst(0.5, 0.75, fnoise(2.0, 0.0, 0.06, seed + 18)) * (1 - hollow)
    rgb = lerp(rgb, np.broadcast_to(np.array([0.8, 0.8, 0.74]), (N, N, 3)), lich * 0.45)
    rough = 0.85 + 0.06 * moss + 0.06 * (grain - 0.5)
    return rgb, rough, h

def save_rock(name, fn):
    rgb, rough, h = fn()
    save(name, rgb, rough, h, 7.0)

# ---------- sand: fine grains + wind ripples + few shell bits
if want("sand"):
    grain = fnoise(0.2, 0.15, 0.5, 1)
    mid = fnoise(2.2, 0.004, 0.2, 2)
    rip = fnoise(2.6, 0.01, 0.12, 3, aniso=(0.25, 1.6))
    h = rip * 0.25 + mid * 0.35 + grain * 0.25
    base = np.array([0.86, 0.77, 0.58])
    v = 0.88 + 0.12 * (mid - 0.5) + 0.2 * (grain - 0.5) + 0.03 * (rip - 0.5)
    rgb = col(base, v)
    speck = (fnoise(0.0, 0.2, 0.5, 4) > 0.83)
    rgb[speck] = rgb[speck] * np.array([0.7, 0.68, 0.66])
    light = (fnoise(0.0, 0.2, 0.5, 5) > 0.86)
    rgb[light] = np.minimum(rgb[light] * 1.15 + 0.05, 1)
    save("sand", rgb, 0.92 - 0.1 * grain, h, 2.5)

# ---------- grass: dense blades (anisotropic streaks in several directions) over soil
if want("grass"):
    soil_n = fnoise(1.8, 0.004, 0.3, 10)
    blades = np.zeros((N, N))
    for k, ang in enumerate(np.linspace(0, np.pi, 7, endpoint=False)):
        ca, sa = np.cos(ang), np.sin(ang)
        st = fnoise(0.4, 0.02, 0.5, 20 + k, aniso=(1.0 * abs(ca) * 6 + 0.2, abs(sa) * 6 + 0.2))
        blades = np.maximum(blades, st)
    blades = np.clip((blades - 0.55) / 0.35, 0, 1)
    clump = fnoise(2.0, 0.003, 0.08, 30)
    cover = np.clip(0.35 + blades * (0.7 + 0.6 * clump) + 0.25 * (tone_pre := fnoise(1.2, 0.003, 0.5, 33)) - 0.15, 0, 1)
    soil = col((0.38, 0.3, 0.2), 0.8 + 0.3 * soil_n)
    g1 = np.array([0.36, 0.56, 0.2]); g2 = np.array([0.62, 0.66, 0.3]); g3 = np.array([0.2, 0.4, 0.14])
    tone = fnoise(1.5, 0.005, 0.5, 31)
    grass = col(g1, 1.0) * (1 - tone[..., None]) + col(g2, 1.0) * tone[..., None] * 0.6 + col(g3, 1.0) * tone[..., None] * 0.4
    grass *= (0.7 + 0.5 * blades)[..., None]
    rgb = soil * (1 - cover[..., None]) + grass * cover[..., None]
    save("grass", rgb, 0.85 - 0.15 * cover, cover * 0.8 + soil_n * 0.2, 5.0)

# ---------- mud / wet ground (mangrove, deep sand) with pebbles
if want("mud"):
    d1, d2, idx = voronoi(260, 50)
    peb = np.clip(1 - d1 / 6.0, 0, 1) ** 0.8 * (np.random.default_rng(51).random(260)[idx] > 0.75)
    m = fnoise(2.0, 0.003, 0.5, 52)
    h = m * 0.6 + peb * 0.6
    rgb = col((0.42, 0.34, 0.25), 0.75 + 0.4 * (m - 0.5))
    rgb = rgb * (1 - peb[..., None]) + col((0.45, 0.42, 0.38), 0.8 + 0.3 * m) * peb[..., None]
    save("mud", rgb, 0.55 + 0.3 * m - 0.2 * peb, h, 7.0)

# ---------- rock (M18): cliff faces and rock tops
if want("rock"): save_rock("rock", strata)
if want("rocktop"): save_rock("rocktop", rocktop)
