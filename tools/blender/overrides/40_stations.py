import sys, runpy, math, random
L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
globals().update({k: v for k, v in L.items() if not k.startswith("__")})
# Stations & crafted props rebuilt as believable castaway / salvage objects.
# Every piece keeps the base export name, footprint, origin, up axis (+Z) and front (-Y for the
# chest-like pieces, +Y for the lantern arm) so the game code (lights, fire particles, water disc,
# crop mounting, collision boxes) still lines up.
# Exports: campfire, chest, bed, purifier, crop_plot, crop_plant, smelter, desalinator,
# research_table, rain_catcher, drying_rack, clay_pot, net, motor, torch, lantern, barrel, crate,
# treasure_chest.
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, noise
import numpy as np

# ====================================================================== textures
TS = 512
_TEXC = {}

def _tc(key, fn):
    if key not in _TEXC:
        _TEXC[key] = fn()
    return _TEXC[key]

def uvgrid(S=TS):
    v, u = np.mgrid[0:S, 0:S].astype(np.float32)
    return u / S, v / S

def fnoise(S, sx, sy, seed):
    """Tileable gaussian-filtered noise (unit variance); sx/sy = feature size in px along u/v."""
    rng = np.random.default_rng(seed)
    w = rng.standard_normal((S, S))
    fy = np.fft.fftfreq(S)[:, None]; fx = np.fft.fftfreq(S)[None, :]
    filt = np.exp(-((fx * sx) ** 2 + (fy * sy) ** 2) * (math.pi ** 2) * 0.5)
    n = np.real(np.fft.ifft2(np.fft.fft2(w) * filt))
    return ((n - n.mean()) / (n.std() + 1e-9)).astype(np.float32)

def cellular(S, n, seed, aniso=(1.0, 1.0)):
    """Tileable Worley noise: returns F1, F2 (in uv units) and cell index."""
    rng = np.random.default_rng(seed)
    pts = rng.random((n, 2)).astype(np.float32)
    u, v = uvgrid(S)
    f1 = np.full((S, S), 9.0, np.float32); f2 = f1.copy(); idx = np.zeros((S, S), np.int32)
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
    return a + (b - a) * t

def colr(val, base):
    return np.stack([val * base[0], val * base[1], val * base[2]], -1).astype(np.float32)

def tex_mat(name, rgb, h=None, rough=0.8, bump=1.0, metal=0.0, double=False, emit=None, estr=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = _img(name + "_tex", np.clip(rgb, 0, 1))
    nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
    if h is not None and bump > 0:
        hn = (h - h.mean()) / (h.std() + 1e-6)
        gx = (np.roll(hn, -1, 1) - np.roll(hn, 1, 1)) * bump * 0.25
        gy = (np.roll(hn, -1, 0) - np.roll(hn, 1, 0)) * bump * 0.25
        nrm = np.dstack([-gx, -gy, np.ones_like(hn)])
        nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
        nimg = _img(name + "_nrm", nrm * 0.5 + 0.5)
        nimg.colorspace_settings.name = "Non-Color"
        tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = nimg
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if emit is not None:
        if isinstance(emit, np.ndarray):
            te = nt.nodes.new("ShaderNodeTexImage"); te.image = _img(name + "_emi", np.clip(emit, 0, 1))
            nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
        else:
            bsdf.inputs["Emission Color"].default_value = (*emit, 1)
        bsdf.inputs["Emission Strength"].default_value = estr
    m.use_backface_culling = not double
    return m

# ---------------------------------------------------------------- texture recipes (rgb, height)

def T_wood(base, seed, weather=0.3, rings=10.0, knots=2, cracks=4, S=TS):
    """Sawn plank, grain along u, weathering toward silver-grey."""
    rng = np.random.default_rng(seed)
    u, v = uvgrid(S)
    fib = fnoise(S, 80, 1.4, seed)
    warp = fnoise(S, 240, 50, seed + 1)
    big = fnoise(S, 160, 110, seed + 2)
    ring = np.sin((v * rings + warp * 0.32 + 0.06 * fnoise(S, 50, 8, seed + 3)) * 2 * math.pi) * 0.5 + 0.5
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

def T_bark(base, seed, S=TS, peel=0.0, ridge=1.0):
    """Branch bark for tubes (u = along the branch)."""
    fur = fnoise(S, 50, 4, seed)
    ridges = np.abs(fnoise(S, 34, 6, seed + 1))
    big = fnoise(S, 150, 100, seed + 2)
    h = -ridges * ridge + 0.3 * fur
    val = 0.8 + 0.1 * fur - 0.32 * ridge * np.clip(1.0 - ridges * 1.6, 0, 1) ** 2 + 0.07 * big
    col = colr(val, base)
    if peel > 0:
        pm = np.clip((fnoise(S, 300, 24, seed + 3) - (1.0 - peel * 2)) * 2.5, 0, 1)[..., None]
        fib = fnoise(S, 80, 1.5, seed + 4)
        bare = colr(0.84 + 0.06 * fib, (0.80, 0.70, 0.55))
        col = lerp(col, bare, pm)
        h = h * (1 - pm[..., 0]) + 0.3 * fib * pm[..., 0]
    return col, h

def T_drift(seed, S=TS, tint=(0.74, 0.70, 0.64)):
    """Sun-bleached driftwood: silver grey, smooth, open grain and worm tracks."""
    fib = fnoise(S, 110, 1.6, seed)
    grain = np.abs(fnoise(S, 160, 3.0, seed + 1))
    big = fnoise(S, 180, 120, seed + 2)
    holes = np.clip(fnoise(S, 3, 3, seed + 3) - 2.6, 0, 1)
    val = 0.86 + 0.05 * fib - 0.22 * np.clip(1 - grain * 2.2, 0, 1) ** 3 + 0.06 * big - 0.6 * holes
    h = 0.5 * fib - 0.9 * np.clip(1 - grain * 2.2, 0, 1) ** 3 - 2.0 * holes
    col = colr(val, tint)
    warm = colr(val, (0.62, 0.50, 0.38))
    col = lerp(col, warm, np.clip(0.3 - 0.25 * big, 0, 1)[..., None])
    return col, h

def T_char(seed, S=TS, ash=0.3):
    """Charcoal: alligator-cracked black wood with grey ash on the ridges. Returns (rgb, h, crackmask)."""
    f1, f2, idx = cellular(S, 120, seed, aniso=(0.55, 1.0))
    edge = (f2 - f1) * S
    crack = np.exp(-(edge / 1.6) ** 2)
    n = fnoise(S, 30, 30, seed + 1)
    dome = np.clip(edge / 12.0, 0, 1)
    val = 0.07 + 0.025 * n + 0.04 * dome
    col = colr(val, (1.0, 0.95, 0.9))
    am = np.clip((fnoise(S, 50, 50, seed + 2) * 0.6 + dome - (1.3 - ash)) * 2.0, 0, 1)[..., None]
    col = lerp(col, colr(0.42 + 0.06 * n, (1.0, 0.98, 0.95)), am * 0.9)
    col = col * (1 - 0.8 * crack[..., None])
    h = dome * 1.0 - crack * 1.5 + 0.2 * n
    return col, h, crack

def T_stone(base, seed, S=TS, speck=0.6, lichen=0.0, vein=0.0):
    rng = np.random.default_rng(seed)
    n1 = fnoise(S, 130, 130, seed); n2 = fnoise(S, 26, 26, seed + 1); n3 = fnoise(S, 3, 3, seed + 2)
    val = 0.84 + 0.08 * n1 + 0.06 * n2 + 0.05 * n3 * speck
    sp = (rng.random((S, S)) > 0.985).astype(np.float32)
    sp = np.clip(sp + np.roll(sp, 1, 0) * 0.6 + np.roll(sp, 1, 1) * 0.6, 0, 1)
    val += (rng.random() * 0.2 + 0.15) * sp * speck * np.where(n2 > 0, 1, -1)
    h = 0.45 * n1 + 0.5 * n2 + 0.35 * n3
    if vein > 0:
        vv = np.exp(-(np.abs(fnoise(S, 150, 150, seed + 3)) / 0.05) ** 2)
        val += 0.18 * vein * vv
    col = colr(val, base)
    if lichen > 0:
        lm = np.clip((fnoise(S, 18, 18, seed + 4) + 0.6 * n1 - (2.3 - lichen * 2)) * 2.5, 0, 1)[..., None]
        col = lerp(col, colr(0.9 + 0.1 * n3, (0.62, 0.62, 0.45)), lm * 0.7)
    return col, h

def T_clay(base, seed, S=TS, cracks=0.5, smear=1.0, grit=0.5):
    rng = np.random.default_rng(seed)
    n1 = fnoise(S, 140, 140, seed); sm = fnoise(S, 60, 9, seed + 1) * smear
    sm2 = fnoise(S, 30, 22, seed + 5) * smear * 0.6
    f1, f2, _ = cellular(S, 50, seed + 2)
    crack = np.exp(-(((f2 - f1) * S) / 1.4) ** 2) * cracks
    crack *= np.clip(fnoise(S, 60, 60, seed + 3) + 0.3, 0, 1)
    gr = (rng.random((S, S)) > 0.97).astype(np.float32) * grit
    val = 0.86 + 0.07 * n1 + 0.05 * sm + 0.03 * sm2 - 0.45 * crack + 0.08 * gr
    h = 0.6 * sm + 0.4 * sm2 + 0.3 * n1 - 2.2 * crack + 0.5 * gr
    return colr(val, base), h

def T_rope(base, seed, S=TS, twists=3, strands=3):
    u, v = uvgrid(S)
    ph = (u * twists + v * strands) * 2 * math.pi
    s = np.sin(ph) * 0.5 + 0.5
    groove = (1 - s) ** 4
    fib = fnoise(S, 6, 1.5, seed)
    big = fnoise(S, 120, 120, seed + 1)
    val = 0.88 - 0.4 * groove + 0.07 * fib + 0.05 * big
    h = s * 1.2 + 0.25 * fib
    return colr(val, base), h

def T_drypalm(seed, S=TS, base=(0.66, 0.55, 0.36)):
    u, v = uvgrid(S)
    vein = (np.sin(v * 2 * math.pi * 26 + fnoise(S, 200, 20, seed) * 0.6) * 0.5 + 0.5) ** 3
    fib = fnoise(S, 90, 1.2, seed + 1)
    big = fnoise(S, 120, 50, seed + 2)
    spots = np.clip(fnoise(S, 14, 10, seed + 3) - 1.6, 0, 1)
    val = 0.86 + 0.06 * fib - 0.12 * vein + 0.06 * big - 0.4 * spots
    col = colr(val, base)
    col = lerp(col, colr(val, (0.50, 0.40, 0.26)), np.clip(-big * 0.5, 0, 1)[..., None])
    h = 0.4 * fib - 0.8 * vein - spots
    return col, h

def T_leaf(seed, S=TS, base=(0.22, 0.42, 0.13), lateral=14.0, yellow=0.2):
    """Leaf blade: u along the blade, v across (0..1), midrib at v=0.5."""
    u, v = uvgrid(S)
    side = v - 0.5
    mid = np.exp(-(side / 0.012) ** 2)
    lat = (np.sin((u * lateral - np.abs(side) * lateral * 0.9) * 2 * math.pi) * 0.5 + 0.5) ** 8
    lat *= np.clip(np.abs(side) * 8, 0, 1)
    n = fnoise(S, 40, 40, seed); n2 = fnoise(S, 6, 6, seed + 1)
    val = 0.82 + 0.08 * n + 0.04 * n2 + 0.25 * mid + 0.1 * lat
    col = colr(val, base)
    edge = np.clip((np.abs(side) - 0.38) * 6, 0, 1)[..., None]
    col = lerp(col, colr(val, (0.55, 0.55, 0.2)), edge * yellow + np.clip(n[..., None] - 1.2, 0, 1) * yellow)
    h = 0.6 * mid + 0.4 * lat + 0.2 * n2
    return col, h

def T_canvas(base, seed, S=TS, stain=0.5, stripes=None):
    u, v = uvgrid(S)
    wx = np.sin(u * S * math.pi * 0.5) * 0.5 + 0.5
    wy = np.sin(v * S * math.pi * 0.5) * 0.5 + 0.5
    weave = (wx * wy) * 0.5 + 0.5 * (1 - wx) * (1 - wy)
    n = fnoise(S, 60, 60, seed); n2 = fnoise(S, 4, 4, seed + 1)
    st = np.clip(fnoise(S, 90, 90, seed + 2) - 0.9, 0, 1) * stain
    val = 0.88 + 0.05 * weave + 0.05 * n + 0.03 * n2 - 0.25 * st
    col = colr(val, base)
    if stripes:
        for (v0, w, c) in stripes:
            dv = np.minimum(np.abs(v - v0), 1 - np.abs(v - v0))
            m = sst(w, w * 0.7, dv)[..., None]
            col = lerp(col, colr(val, c), m)
    col = lerp(col, colr(val, (0.45, 0.38, 0.28)), st[..., None] * 0.5)
    h = weave * 0.6 + 0.3 * n2 + 0.2 * n
    return col, h

def T_paint_rust(paint, seed, S=TS, rust=0.45, chip=0.35, streak=0.5):
    """Painted steel: chipped paint, bare metal edges of chips, rust patches + vertical run streaks (v up)."""
    n = fnoise(S, 70, 70, seed); n2 = fnoise(S, 14, 14, seed + 1); n3 = fnoise(S, 2.5, 2.5, seed + 2)
    rm = np.clip((n * 0.8 + n2 * 0.45 - (1.7 - rust * 3.0)) * 2.2, 0, 1)
    cm = np.clip((n2 + 0.5 * n3 - (2.1 - chip * 3.0)) * 4, 0, 1)
    rustc = lerp(np.array((0.22, 0.11, 0.06), np.float32), np.array((0.50, 0.28, 0.13), np.float32), (np.clip(n3 * 0.35 + 0.5, 0, 1))[..., None])
    col = colr(0.9 + 0.05 * n2 + 0.03 * n3, paint)
    stk = np.clip(fnoise(S, 2.2, 70, seed + 3) - 0.6, 0, 1) * streak
    col = lerp(col, rustc * 0.9, (stk * 0.6)[..., None])
    edge = np.clip(cm * (1 - cm) * 4, 0, 1)
    col = lerp(col, colr(0.55 + 0.1 * n3, (0.62, 0.62, 0.64)), (cm * 0.7)[..., None])
    col = lerp(col, rustc, np.maximum(rm, cm * 0.55)[..., None])
    col = lerp(col, col * 0.65, edge[..., None] * 0.6)
    h = rm * 0.9 + 0.5 * n3 * rm - 0.8 * cm + 0.15 * n2
    return col, h

def T_rust(seed, S=TS, base=(0.33, 0.19, 0.11), pit=1.0):
    n = fnoise(S, 40, 40, seed); n2 = fnoise(S, 6, 6, seed + 1); n3 = fnoise(S, 2, 2, seed + 2)
    flake = np.clip(n2 - 0.8, 0, 1)
    val = 0.8 + 0.12 * n + 0.08 * n2 + 0.06 * n3
    col = colr(val, base)
    col = lerp(col, colr(val, (0.20, 0.13, 0.09)), np.clip(-n * 0.6, 0, 1)[..., None])
    col = lerp(col, colr(val, (0.50, 0.29, 0.14)), flake[..., None] * 0.6)
    h = 0.6 * n2 + 0.4 * n3 * pit + flake
    return col, h

def T_patina(base, seed, S=TS, green=0.5):
    n = fnoise(S, 50, 50, seed); n2 = fnoise(S, 5, 5, seed + 1)
    gm = np.clip((n + 0.4 * n2 - (1.3 - green * 2)) * 1.6, 0, 1)
    col = colr(0.9 + 0.08 * n2, base)
    col = lerp(col, colr(0.85 + 0.1 * n2, (0.30, 0.55, 0.45)), gm[..., None] * 0.85)
    col = lerp(col, col * 0.6, np.clip(-n - 0.8, 0, 1)[..., None])
    return col, 0.5 * n2 + 0.6 * gm

def T_soil(seed, S=TS, base=(0.22, 0.15, 0.09), straw=0.6, pebble=0.6):
    rng = np.random.default_rng(seed)
    f1, f2, idx = cellular(S, 260, seed)
    clump = np.clip(1 - f1 * S / 14.0, 0, 1)
    n = fnoise(S, 40, 40, seed + 1); n2 = fnoise(S, 3, 3, seed + 2)
    val = 0.75 + 0.25 * clump + 0.07 * n + 0.08 * n2
    col = colr(val, base)
    pb = np.clip(fnoise(S, 3.5, 3.5, seed + 3) - 2.4, 0, 1) * pebble
    col = lerp(col, colr(0.9 + 0.1 * n2, (0.55, 0.50, 0.44)), np.clip(pb * 3, 0, 1)[..., None])
    sw = np.zeros((S, S), np.float32)
    if straw > 0:
        u, v = uvgrid(S)
        for _ in range(int(60 * straw)):
            cu, cv, a, ln = rng.random(), rng.random(), rng.random() * math.pi, rng.uniform(0.02, 0.06)
            ca, sa = math.cos(a), math.sin(a)
            du = (u - cu + 0.5) % 1.0 - 0.5; dv = (v - cv + 0.5) % 1.0 - 0.5
            along = du * ca + dv * sa; across = -du * sa + dv * ca
            sw = np.maximum(sw, (np.abs(along) < ln) * np.exp(-(across * S / 1.2) ** 2))
        col = lerp(col, colr(0.85 + 0.1 * n2, (0.62, 0.52, 0.32)), sw[..., None] * 0.8)
    h = clump * 1.2 + 0.4 * n2 + pb * 2 + sw
    return col, h

def T_ash(seed, S=TS):
    rng = np.random.default_rng(seed)
    n = fnoise(S, 50, 50, seed); n2 = fnoise(S, 4, 4, seed + 1)
    val = 0.5 + 0.08 * n + 0.06 * n2
    col = colr(val, (0.92, 0.9, 0.86))
    bits = np.clip(fnoise(S, 2.5, 2.5, seed + 2) - 1.7, 0, 1)
    col = lerp(col, colr(0.08, (1, 1, 1)), np.clip(bits * 3, 0, 1)[..., None])
    wh = np.clip(fnoise(S, 3, 3, seed + 3) - 2.0, 0, 1)
    col = lerp(col, colr(0.85, (1, 1, 1)), np.clip(wh * 3, 0, 1)[..., None] * 0.6)
    return col, 0.4 * n + 0.5 * n2 - bits

def T_flat(base, seed, S=256, var=0.06, fine=0.04):
    n = fnoise(S, 30, 30, seed); n2 = fnoise(S, 3, 3, seed + 1)
    return colr(1.0 + var * n + fine * n2, base), 0.5 * n2 + 0.3 * n

# ---------------------------------------------------------------- material cache (per build)
_MC = {}

def begin(seed=0):
    reset()
    _MC.clear()
    _R.seed(seed)

def cached(key, fn):
    m = _MC.get(key)
    if m is None:
        m = fn(); _MC[key] = m
    return m

_R = random.Random(0)

def M_PLANK(i=0):
    tones = [(0.58, 0.43, 0.28), (0.50, 0.37, 0.24), (0.64, 0.50, 0.34), (0.46, 0.35, 0.24)]
    weat = [0.32, 0.22, 0.42, 0.3]
    i %= 4
    def mk():
        rgb, h = _tc(("plank", i), lambda: T_wood(tones[i], 4000 + i * 7, weat[i], rings=9 + i * 1.5))
        return tex_mat("st_plank%d" % i, rgb, h, 0.85, 1.4)
    return cached(("plank", i), mk)

def M_DARKWOOD():
    def mk():
        rgb, h = _tc("dark", lambda: T_wood((0.36, 0.25, 0.16), 4050, 0.15, rings=7, knots=3, cracks=6))
        return tex_mat("st_darkwood", rgb, h, 0.8, 1.6)
    return cached("dark", mk)

def M_SOAKED():
    """Waterlogged old oak for the sunken chest."""
    def mk():
        rgb, h = _tc("soak", lambda: T_wood((0.30, 0.22, 0.15), 4060, 0.12, rings=12, knots=2, cracks=8))
        n = fnoise(TS, 90, 90, 4061)
        alg = np.clip(n - 0.6, 0, 1)[..., None]
        rgb = lerp(rgb, rgb * np.array((0.7, 0.95, 0.8), np.float32), alg)
        return tex_mat("st_soaked", rgb, h, 0.75, 1.8)
    return cached("soak", mk)

def M_DRIFT(i=0):
    tints = [(0.74, 0.70, 0.64), (0.66, 0.62, 0.56), (0.78, 0.74, 0.66)]
    i %= 3
    def mk():
        rgb, h = _tc(("drift", i), lambda: T_drift(4100 + i, tint=tints[i]))
        return tex_mat("st_drift%d" % i, rgb, h, 0.88, 1.6)
    return cached(("drift", i), mk)

def M_BARK(i=0):
    tones = [(0.42, 0.33, 0.23), (0.36, 0.29, 0.21), (0.48, 0.38, 0.27)]
    i %= 3
    def mk():
        rgb, h = _tc(("bark", i), lambda: T_bark(tones[i], 4200 + i, peel=0.25))
        return tex_mat("st_bark%d" % i, rgb, h, 0.92, 2.0)
    return cached(("bark", i), mk)

def M_CHAR():
    def mk():
        rgb, h, _ = _tc("char", lambda: T_char(4300))
        return tex_mat("st_char", rgb, h, 0.95, 2.0)
    return cached("char", mk)

def M_EMBER(strength=4.0):
    def mk():
        rgb, h, cr = _tc("ember", lambda: T_char(4310, ash=0.15))
        n = fnoise(TS, 40, 40, 4311)
        glow = np.clip(cr * 1.3 + np.clip(n - 0.4, 0, 1) * 0.4, 0, 1)
        emi = colr(glow, (1.0, 0.36, 0.06))
        rgb2 = lerp(rgb, colr(0.25 + 0.0 * n, (1.0, 0.4, 0.1)), (glow * 0.8)[..., None])
        return tex_mat("st_ember", rgb2, h, 0.9, 1.5, emit=emi, estr=strength)
    return cached(("ember", strength), mk)

def M_STONE(i=0):
    tones = [(0.50, 0.49, 0.47), (0.56, 0.52, 0.46), (0.40, 0.39, 0.38), (0.60, 0.57, 0.52)]
    i %= 4
    def mk():
        rgb, h = _tc(("stone", i), lambda: T_stone(tones[i], 4400 + i, speck=0.7, lichen=0.25 if i % 2 else 0.0, vein=0.4 if i == 3 else 0.0))
        return tex_mat("st_stone%d" % i, rgb, h, 0.88, 1.6)
    return cached(("stone", i), mk)

def M_CLAY(kind="raw"):
    cols = {"raw": (0.62, 0.50, 0.38), "fired": (0.66, 0.37, 0.22), "mud": (0.50, 0.40, 0.30)}
    def mk():
        rgb, h = _tc(("clay", kind), lambda: T_clay(cols[kind], 4500 + len(kind), cracks=0.6 if kind != "fired" else 0.15, smear=0.45 if kind != "fired" else 0.3))
        return tex_mat("st_clay_" + kind, rgb, h, 0.92 if kind != "fired" else 0.8, 1.4)
    return cached(("clay", kind), mk)

def M_SOOT():
    def mk():
        rgb, h = _tc("soot", lambda: T_clay((0.09, 0.08, 0.07), 4550, cracks=0.3, smear=0.6))
        return tex_mat("st_soot", rgb, h, 0.95, 1.0)
    return cached("soot", mk)

def M_ASH():
    def mk():
        rgb, h = _tc("ash", lambda: T_ash(4600))
        return tex_mat("st_ash", rgb, h, 1.0, 1.0)
    return cached("ash", mk)

def M_ROPE(kind="rope"):
    cols = {"rope": (0.70, 0.58, 0.38), "twine": (0.55, 0.47, 0.30), "vine": (0.36, 0.36, 0.18), "tar": (0.24, 0.20, 0.15)}
    def mk():
        rgb, h = _tc(("rope", kind), lambda: T_rope(cols[kind], 4700 + len(kind), twists=3, strands=3))
        return tex_mat("st_" + kind, rgb, h, 0.95, 2.0)
    return cached(("rope", kind), mk)

def M_DRYPALM():
    def mk():
        rgb, h = _tc("drypalm", lambda: T_drypalm(4800))
        return tex_mat("st_drypalm", rgb, h, 0.9, 1.2, double=True)
    return cached("drypalm", mk)

def M_LEAF(i=0):
    tones = [(0.20, 0.40, 0.12), (0.26, 0.46, 0.14), (0.17, 0.34, 0.10)]
    i %= 3
    def mk():
        rgb, h = _tc(("leaf", i), lambda: T_leaf(4900 + i, base=tones[i]))
        return tex_mat("st_leaf%d" % i, rgb, h, 0.6, 1.0, double=True)
    return cached(("leaf", i), mk)

def M_CANVAS(name="canvas", base=(0.78, 0.72, 0.60), stripes=None, stain=0.6):
    def mk():
        rgb, h = _tc(("canvas", name), lambda: T_canvas(base, 5000 + len(name), stain=stain, stripes=stripes))
        return tex_mat("st_" + name, rgb, h, 0.95, 1.0)
    return cached(("canvas", name), mk)

def M_PAINT(name, c, rust=0.45, chip=0.35, metal=0.25, rough=0.6):
    def mk():
        rgb, h = _tc(("paint", name), lambda: T_paint_rust(c, 5100 + len(name) * 3, rust=rust, chip=chip))
        return tex_mat("st_" + name, rgb, h, rough, 1.2, metal=metal)
    return cached(("paint", name), mk)

def M_RUST():
    def mk():
        rgb, h = _tc("rust", lambda: T_rust(5200))
        return tex_mat("st_rust", rgb, h, 0.85, 1.6, metal=0.3)
    return cached("rust", mk)

def M_IRON():
    """Dark forged iron with rust bloom."""
    return M_PAINT("iron", (0.16, 0.15, 0.14), rust=0.5, chip=0.2, metal=0.55, rough=0.55)

def M_BRASS(green=0.35):
    def mk():
        rgb, h = _tc(("brass", green), lambda: T_patina((0.72, 0.55, 0.26), 5300, green=green))
        return tex_mat("st_brass", rgb, h, 0.4, 0.8, metal=0.85)
    return cached(("brass", green), mk)

def M_BRONZE():
    def mk():
        rgb, h = _tc("bronze", lambda: T_patina((0.50, 0.33, 0.18), 5305, green=0.3))
        return tex_mat("st_bronze", rgb, h, 0.45, 0.8, metal=0.8)
    return cached("bronze", mk)

def M_COPPER():
    def mk():
        rgb, h = _tc("copper", lambda: T_patina((0.70, 0.38, 0.22), 5310, green=0.25))
        return tex_mat("st_copper", rgb, h, 0.38, 0.8, metal=0.9)
    return cached("copper", mk)

def M_STEEL():
    def mk():
        rgb, h = _tc("steel", lambda: T_paint_rust((0.60, 0.61, 0.62), 5320, rust=0.25, chip=0.0, streak=0.3))
        return tex_mat("st_steel", rgb, h, 0.45, 0.8, metal=0.8)
    return cached("steel", mk)

def M_FLAT(name, c, rough=0.6, metal=0.0, var=0.06, emit=None, estr=1.0, double=False):
    def mk():
        rgb, h = _tc(("flat", name, c), lambda: T_flat(c, 5400 + len(name), var=var))
        return tex_mat("st_" + name, rgb, h, rough, 0.5, metal=metal, emit=emit, estr=estr, double=double)
    return cached(("flat", name), mk)

def M_SOIL():
    def mk():
        rgb, h = _tc("soil", lambda: T_soil(5500))
        return tex_mat("st_soil", rgb, h, 0.97, 2.2)
    return cached("soil", mk)

def M_SAND():
    def mk():
        rgb, h = _tc("sand", lambda: T_soil(5510, base=(0.58, 0.52, 0.42), straw=0.0, pebble=1.0))
        return tex_mat("st_sand", rgb, h, 0.97, 1.4)
    return cached("sand", mk)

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
    """Weighted normals: flat big faces, soft bevels."""
    for p in o.data.polygons:
        p.use_smooth = True
    w = o.modifiers.new("wn", "WEIGHTED_NORMAL"); w.keep_sharp = True; w.weight = weight
    return o

def bx(size, loc=(0, 0, 0), rot=(0, 0, 0), m=None, bev=0.006, seg=2, name="bx", s=1.0, grain=None, jit=0.0):
    """Beveled box (weighted normals), UV grain along the longest local axis."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
        if jit > 0:
            v.co += Vector((_R.uniform(-jit, jit), _R.uniform(-jit, jit), _R.uniform(-jit, jit)))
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

def plank(p0, p1, w, t, m, up=(0, 0, 1), bev=0.004, name="plank", jit=0.0, s=1.0):
    """Board from p0 to p1 (centerline), width w along `up`x dir, thickness t along up."""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0; L = d.length
    o = bx((L, w, t), m=m, bev=bev, name=name, s=s, grain=0, jit=jit)
    x = d.normalized(); z = Vector(up).normalized()
    y = z.cross(x).normalized(); z = x.cross(y).normalized()
    mtx = Matrix((x, y, z)).transposed().to_4x4()
    mtx.translation = (p0 + p1) / 2
    o.matrix_world = mtx
    return o

def tube(pts, r, m, n=8, name="tube", rfn=None, caps=True, us=None, vs=1.0, mats=None, mfn=None, smooth=True, cap_m=None):
    """Sweep a circle along pts with parallel-transport frames. u = length (grain), v = around."""
    pts = [Vector(p) for p in pts]
    N = len(pts)
    T = []
    for i in range(N):
        d = (pts[min(i + 1, N - 1)] - pts[max(i - 1, 0)])
        T.append(d.normalized())
    up = Vector((0, 0, 1)) if abs(T[0].z) < 0.9 else Vector((1, 0, 0))
    nn = T[0].cross(up).normalized()
    frames = []
    for i in range(N):
        if i > 0:
            q = T[i - 1].rotation_difference(T[i])
            nn = (q @ nn); nn = (nn - T[i] * nn.dot(T[i])).normalized()
        frames.append((nn.copy(), T[i].cross(nn).normalized()))
    Ls = [0.0]
    for i in range(1, N):
        Ls.append(Ls[-1] + (pts[i] - pts[i - 1]).length)
    tot = max(Ls[-1], 1e-6)
    if us is None:
        r_ = r(0.0) if callable(r) else r
        us = 1.0 / max(r_ * 12.0, 0.02)
    voff = _R.random()
    uoff = _R.random() * 5
    verts, faces, fuv, fmi = [], [], [], []
    for i in range(N):
        t = Ls[i] / tot
        a, b = frames[i]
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
            a, b = frames[i]
            cu = []
            for vi in f:
                dlt = verts[vi] - pts[i]
                cu.append((dlt.dot(a) * 4 + 0.5, dlt.dot(b) * 4 + 0.5))
            fuv.append(tuple(cu))
            fmi.append(cap_m if cap_m is not None else (mfn(-1.0 if i == 0 else 2.0) if mfn else 0))
    ml = mats if mats else [m]
    return mk(verts, faces, ml, name, smooth, fuv=fuv, fmi=fmi)

def lathe(prof, n, mats, name="lathe", smooth=True, us=1.0, vs=1.0, grain_profile=False, fmi_fn=None, rfn=None, phase=0.0, uv_unit=False):
    """Revolve (r, z) profile around Z. Profile direction: outward surface on the right (bottom->top outside).
    uv_unit: u = angle 0..1, v = profile length normalised 0..1 (for unique painted textures)."""
    if not isinstance(mats, (list, tuple)):
        mats = [mats]
    Ls = [0.0]
    for j in range(1, len(prof)):
        Ls.append(Ls[-1] + math.hypot(prof[j][0] - prof[j - 1][0], prof[j][1] - prof[j - 1][1]))
    tot = max(Ls[-1], 1e-6)
    verts, faces, fuv, fmi, rings = [], [], [], [], []
    for j, (r, z) in enumerate(prof):
        if r < 1e-6:
            rings.append([len(verts)] * 1); verts.append((0, 0, z)); continue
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
        a = k / n * circ * vs
        l = Ls[j] * us
        return (l, a) if grain_profile else (a, l)
    for j in range(len(prof) - 1):
        A, B = rings[j], rings[j + 1]
        two = fmi_fn is not None and fmi_fn.__code__.co_argcount >= 2
        mi = fmi_fn(j) if (fmi_fn and not two) else 0
        for k in range(n):
            if two:
                mi = fmi_fn(j, k)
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

def rock(r, loc, scale=(1, 1, 1), m=None, seed=0, sub=2, amp=0.22, freq=1.6, flat=None, rot=(0, 0, 0), name="rock", s=2.0, sharp=False):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
    off = Vector((seed * 3.17, seed * 1.31, seed * 2.53))
    for v in bm.verts:
        p = v.co.copy()
        nv = noise.noise(p * freq + off) + 0.45 * noise.noise(p * freq * 2.4 + off * 1.7)
        p *= (1 + amp * nv)
        p = Vector((p.x * scale[0], p.y * scale[1], p.z * scale[2])) * r
        if flat is not None and p.z < flat * r:
            p.z = flat * r + (p.z - flat * r) * 0.12
        v.co = p
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    o.location = loc; o.rotation_euler = rot
    if m is not None:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = not sharp
    uv_box(o, s, None)
    return o

def helix(p0, p1, r, turns, thick, m, n=5, seg=10, name="lash", phase=0.0, rjit=0.0):
    """Rope wrapped around the axis p0->p1 (radius r)."""
    p0, p1 = Vector(p0), Vector(p1)
    d = (p1 - p0); L = d.length; dn = d.normalized()
    up = Vector((0, 0, 1)) if abs(dn.z) < 0.9 else Vector((1, 0, 0))
    a = dn.cross(up).normalized(); b = dn.cross(a).normalized()
    pts = []
    tot = int(turns * seg)
    for i in range(tot + 1):
        t = i / tot
        th = t * turns * 2 * math.pi + phase
        rr = r * (1 + rjit * math.sin(th * 3.7))
        pts.append(p0 + d * t + (a * math.cos(th) + b * math.sin(th)) * rr)
    return tube(pts, thick, m, n, name)

def ring_band(z0, z1, rfun, t, m, n=32, name="band", s=1.0):
    """Closed band hugging a surface of revolution r = rfun(z) from z0 to z1, thickness t."""
    prof = [(rfun(z0) - 0.002, z0), (rfun(z0) + t, z0), (rfun((z0 + z1) / 2) + t * 1.05, (z0 + z1) / 2), (rfun(z1) + t, z1), (rfun(z1) - 0.002, z1)]
    return lathe(prof, n, m, name, smooth=True, us=s, vs=s)

def prism(outline, y0, y1, m, name="prism"):
    """Extrude a 2D (x, z) outline (CCW seen from -Y) between y0 and y1 -> closed solid."""
    n = len(outline)
    vs = [(x, y0, z) for x, z in outline] + [(x, y1, z) for x, z in outline]
    fs = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    for i in range(n):
        i2 = (i + 1) % n
        fs.append((i, n + i, n + i2, i2))
    o = mk(vs, fs, m, name, False)
    recalc_normals(o)
    return o

def place(o, loc=(0, 0, 0), rot=(0, 0, 0), scale=None):
    o.location = loc; o.rotation_euler = rot
    if scale is not None:
        o.scale = scale
    return o

def blade(pts_fn, segs, cols, m, name="blade", thick=0.0):
    """Generic ribbon/leaf surface: pts_fn(t, s) -> Vector for t in [0,1] along, s in [-1,1] across.
    UV: u = t, v = (s+1)/2 (matches T_leaf). Optional solidify thickness."""
    vs, fs, fuv = [], [], []
    for i in range(segs + 1):
        for j in range(cols + 1):
            vs.append(pts_fn(i / segs, -1 + 2 * j / cols))
    W = cols + 1
    for i in range(segs):
        for j in range(cols):
            a = i * W + j
            fs.append((a, a + 1, a + W + 1, a + W))
            fuv.append(((i / segs, j / cols), (i / segs, (j + 1) / cols), ((i + 1) / segs, (j + 1) / cols), ((i + 1) / segs, j / cols)))
    o = mk(vs, fs, m, name, True, fuv=fuv)
    if thick > 0:
        sd = o.modifiers.new("sd", "SOLIDIFY"); sd.thickness = thick; sd.offset = 0
    return o

def nail(p, nrm, m, r=0.006, h=0.004, n=6):
    nrm = Vector(nrm).normalized()
    o = tube([Vector(p) - nrm * 0.001, Vector(p) + nrm * h * 0.6, Vector(p) + nrm * h], lambda t: r * (1.0 if t < 0.7 else 0.6), m, n, "nail", us=4)
    return o

def branch(p0, p1, r0, r1, m, seed=0, n=8, segs=6, bend=0.02, knots=0.08, name="branch", mfn=None, mats=None):
    """Natural branch: slight curve + irregular radius."""
    rnd = random.Random(seed)
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    side = d.cross(Vector((0, 0, 1)) if abs(d.normalized().z) < 0.9 else Vector((1, 0, 0))).normalized()
    side2 = d.normalized().cross(side)
    ph = rnd.random() * 6.28
    pts = []
    for i in range(segs + 1):
        t = i / segs
        off = side * math.sin(t * math.pi) * bend * rnd.uniform(0.6, 1.0) + side2 * math.sin(t * math.pi * 2 + ph) * bend * 0.4
        pts.append(p0 + d * t + off)
    def rf(t, th):
        return 1.0 + knots * noise.noise(Vector((t * 6.0 + seed, math.cos(th) * 0.8, math.sin(th) * 0.8)))
    return tube(pts, lambda t: r0 + (r1 - r0) * t, m, n, name, rfn=rf, mfn=mfn, mats=mats)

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

def squash(sx, sy, sz=1.0, objs=None):
    """Bake object transforms and rescale the whole build (or objs) about the origin (keeps the base footprint)."""
    D = Matrix.Diagonal((sx, sy, sz, 1.0))
    bpy.context.view_layer.update()
    for o in list(objs if objs is not None else bpy.context.scene.objects):
        if o.type == "MESH":
            o.data.transform(D @ o.matrix_world); o.matrix_world = Matrix.Identity(4)

def finish(name, origin=None):
    tris_report(name)
    everything_joined(name, origin)
    export(name)

def T_endgrain(seed, S=TS, base=(0.62, 0.47, 0.30)):
    u, v = uvgrid(S)
    du = u - 0.5; dv = v - 0.5
    r = np.sqrt(du * du + dv * dv)
    ang = np.arctan2(dv, du)
    n = fnoise(S, 30, 30, seed)
    ring = np.sin((r * 110 + n * 0.8) * 2 * math.pi) * 0.5 + 0.5
    crack = np.exp(-((np.sin(ang * 3 + n * 0.3) * r * S * 0.5) / 1.2) ** 2) * (r < 0.2) * (r > 0.03)
    val = 0.82 + 0.1 * ring + 0.05 * n - 0.5 * crack
    col = colr(val, base)
    col = lerp(col, colr(val * 0.7, (0.45, 0.42, 0.40)), sst(0.16, 0.24, r)[..., None])
    return col, ring * 0.6 - crack * 2

def M_ENDGRAIN():
    def mk():
        rgb, h = _tc("endgrain", lambda: T_endgrain(5600))
        return tex_mat("st_endgrain", rgb, h, 0.9, 1.2)
    return cached("endgrain", mk)

# ====================================================================== builders

def m_campfire():
    """Stone ring on a packed-sand hearth, star of half-burnt logs, teepee of charred sticks,
    glowing coals in the ash and a green-stick spit on two forked stakes. Flames come from the game."""
    begin(5); rnd = random.Random(5)
    sand, ash = M_SAND(), M_ASH()
    bark, char, endg = M_BARK(0), M_CHAR(), M_ENDGRAIN()
    # hearth bed of packed sand
    def hr(j, k, a): return 1.0 + 0.02 * math.sin(a * 3 + 1.0) + 0.012 * math.sin(a * 7 + 2.0)
    lathe([(0.0, 0.0), (0.575, 0.0), (0.585, 0.012), (0.56, 0.026), (0.45, 0.034), (0.25, 0.038), (0.0, 0.04)], 40, sand, "hearth", rfn=hr, us=1.5, vs=1.5)
    # ash mound inside the ring
    def ar(j, k, a): return 1.0 + 0.08 * math.sin(a * 4 + 0.5) + 0.05 * math.sin(a * 9)
    lathe([(0.0, 0.03), (0.36, 0.03), (0.33, 0.042), (0.22, 0.058), (0.1, 0.066), (0.0, 0.068)], 32, ash, "ash", rfn=ar, us=1.5, vs=1.5)
    # ring of field stones (gaps at +-X for the spit stakes)
    N = 10
    for k in range(N):
        a = (k + 0.5) / N * 2 * math.pi + rnd.uniform(-0.06, 0.06)
        rr = 0.455 + rnd.uniform(-0.015, 0.015)
        size = rnd.uniform(0.085, 0.105)
        sc = (rnd.uniform(1.1, 1.3), rnd.uniform(0.85, 1.0), rnd.uniform(0.7, 0.85))
        rock(size, (math.cos(a) * rr, math.sin(a) * rr, 0.034 + size * 0.5), sc, M_STONE(k % 2 * 2), seed=k + 10, sub=2,
             flat=-0.5, rot=(rnd.uniform(-0.12, 0.12), rnd.uniform(-0.12, 0.12), a + math.pi / 2))
    # star of logs: bark outside, charcoal where they burnt in the fire
    def T_scorch(seed, S=TS):
        rgb, h = T_bark((0.42, 0.33, 0.23), 4200, S, peel=0.25)
        n = fnoise(S, 40, 12, seed); n2 = fnoise(S, 6, 6, seed + 1)
        u, v = uvgrid(S)
        blk = np.clip(0.55 + 0.6 * n, 0, 1)                       # blistered patches of black char in scorched bark
        rgb = lerp(rgb * 0.55, colr(0.06 + 0.03 * n2, (1.0, 0.95, 0.9)), blk[..., None])
        return rgb, h
    scorch = cached("scorch", lambda: tex_mat("st_scorch", *_tc("scorch", lambda: T_scorch(4320)), 0.93, 2.0))
    def logmat(t):
        if t < 0: return 2
        return 0 if t < 0.4 else (3 if t < 0.52 else 1)
    for k in range(5):
        a = k / 5 * 2 * math.pi + 0.63 + rnd.uniform(-0.1, 0.1)
        d = Vector((math.cos(a), math.sin(a), 0))
        r0 = rnd.uniform(0.042, 0.052)
        p_out = d * 0.585 + Vector((0, 0, 0.215))
        p_in = d * 0.07 + Vector((0, 0, 0.085)) + Vector((-d.y, d.x, 0)) * rnd.uniform(-0.03, 0.03)
        branch(p_out, p_in, r0, r0 * 0.6, bark, seed=k + 30, n=9, segs=10, bend=0.015, knots=0.1,
               mats=[bark, char, endg, scorch], mfn=logmat)
    # teepee of thin sticks, upper parts burnt
    def stickmat(t):
        return 0 if t < 0.4 else 1
    for k in range(7):
        a = k / 7 * 2 * math.pi + rnd.uniform(-0.2, 0.2)
        fr = rnd.uniform(0.15, 0.2)
        foot = Vector((math.cos(a) * fr, math.sin(a) * fr, 0.06))
        top = Vector((rnd.uniform(-0.03, 0.03), rnd.uniform(-0.03, 0.03), rnd.uniform(0.3, 0.38)))
        if k in (2, 5):   # burnt through & slumped
            top = foot.lerp(top, 0.6) + Vector((0, 0, -0.04))
        branch(foot, top, rnd.uniform(0.014, 0.02), 0.009, bark, seed=k + 50, n=6, segs=4, bend=0.01,
               mats=[bark, char], mfn=stickmat)
    # glowing coals in the ash
    emb = M_EMBER(3.0)
    for k in range(16):
        a = rnd.random() * 6.283; rr = math.sqrt(rnd.random()) * 0.17
        s = rnd.uniform(0.018, 0.034)
        rock(s, (math.cos(a) * rr, math.sin(a) * rr, 0.06 + s * 0.3), (1.2, 1.0, 0.7), emb if k % 3 else char, seed=k + 70, sub=1, amp=0.3, rot=(0, 0, rnd.random() * 3))
    # spit: two forked stakes + green stick
    sp = M_BARK(2)
    for sx in (-1, 1):
        x = sx * 0.555
        branch((x, 0, 0.0), (x - sx * 0.01, 0.004, 0.69), 0.021, 0.017, sp, seed=80 + sx, n=7, segs=5, bend=0.008, knots=0.06)
        branch((x - sx * 0.01, 0.004, 0.685), (x - sx * 0.01, -0.06, 0.85), 0.016, 0.011, sp, seed=82 + sx, n=6, segs=3, bend=0.005)
        branch((x - sx * 0.01, 0.004, 0.685), (x - sx * 0.012, 0.055, 0.835), 0.015, 0.01, sp, seed=84 + sx, n=6, segs=3, bend=0.005)
    pts = [(-0.6, 0.0, 0.762), (-0.3, 0.0, 0.756), (0.0, 0.0, 0.752), (0.3, 0.0, 0.756), (0.6, 0.0, 0.762)]
    tube(pts, 0.0135, M_DRIFT(1), 7, "spit", mats=[M_DRIFT(1), endg], mfn=lambda t: 1 if (t < 0 or t > 1) else 0)
    finish("campfire")

def m_chest():
    """Plank storage chest: board walls with nailed corners, iron corner brackets and straps,
    strap hinges, hasp with a wooden toggle peg, rope handles on cleats."""
    begin(11); rnd = random.Random(11)
    W, D, z0, H, t = 1.0, 0.6, 0.03, 0.49, 0.024
    iron = M_IRON(); dark = M_DARKWOOD(); rope = M_ROPE("rope")
    for x in (-0.36, 0.36):
        bx((0.07, D - 0.03, 0.03), (x, 0, 0.015), m=dark, bev=0.006)
    bx((W - 0.012, D - 0.012, 0.02), (0, 0, z0 + 0.01), m=M_PLANK(3), bev=0.003)
    pal(bx((W - 2 * t - 0.006, D - 2 * t - 0.006, H - 0.03), (0, 0, z0 + H / 2), m=M_PAL(), bev=0), "dark")
    hs = [0.166, 0.160, 0.164]
    for side in (-1, 1):
        zc = z0
        for i, h in enumerate(hs):
            bx((W, t, h - 0.004), (rnd.uniform(-0.002, 0.002), side * (D / 2 - t / 2), zc + h / 2), m=M_PLANK((i + (side > 0)) % 3), bev=0.004, grain=0)
            bx((t, D - 2 * t, h - 0.004), (side * (W / 2 - t / 2), 0, zc + h / 2), m=M_PLANK((i + 2) % 3), bev=0.004, grain=1)
            for sx in (-1, 1):
                for dz in (-0.045, 0.045):
                    pnail((sx * (W / 2 - 0.012), side * D / 2, zc + h / 2 + dz), (0, side, 0), r=0.005)
            zc += h
    # lid: skirt + top boards
    LW, LD, lz0, lz1 = W + 0.02, D + 0.02, 0.523, 0.632
    for side in (-1, 1):
        bx((LW, t, lz1 - lz0), (0, side * (LD / 2 - t / 2), (lz0 + lz1) / 2), m=M_PLANK(2), bev=0.004, grain=0)
        bx((t, LD - 2 * t, lz1 - lz0), (side * (LW / 2 - t / 2), 0, (lz0 + lz1) / 2), m=M_PLANK(1), bev=0.004, grain=1)
    pal(bx((LW - 2 * t - 0.004, LD - 2 * t - 0.004, 0.02), (0, 0, lz1 - 0.015), m=M_PAL(), bev=0), "dark")
    nb = 4; bw = LD / nb
    for i in range(nb):
        y = -LD / 2 + bw * (i + 0.5)
        bx((LW + rnd.uniform(-0.006, 0.004), bw - 0.004, 0.026), (rnd.uniform(-0.003, 0.003), y, lz1 + 0.013), (0, 0, rnd.uniform(-0.004, 0.004)), m=M_PLANK(i % 3), bev=0.005, grain=0)
    ztop = lz1 + 0.026
    # iron straps (body front/back, lid skirt, lid top)
    for x in (-0.3, 0.3):
        for side in (-1, 1):
            bx((0.046, 0.005, H - 0.01), (x, side * (D / 2 + 0.0025), z0 + H / 2), m=iron, bev=0.0015)
            bx((0.046, 0.005, lz1 - lz0 + 0.022), (x, side * (LD / 2 + 0.0025), (lz0 + ztop) / 2 + 0.002), m=iron, bev=0.0015)
            for z in (z0 + 0.06, z0 + 0.25, z0 + 0.43):
                nail((x, side * (D / 2 + 0.005), z), (0, side, 0), iron, r=0.0065, h=0.004)
            nail((x, side * (LD / 2 + 0.005), 0.58), (0, side, 0), iron, r=0.0065, h=0.004)
        bx((0.046, LD + 0.011, 0.005), (x, 0, ztop + 0.0025), m=iron, bev=0.0015)
        for y in (-0.2, 0.0, 0.2):
            nail((x, y, ztop + 0.005), (0, 0, 1), iron, r=0.0065, h=0.004)
        # hinge knuckle at the back
        tube([(x - 0.035, D / 2 + 0.011, lz0 - 0.002), (x + 0.035, D / 2 + 0.011, lz0 - 0.002)], 0.009, iron, 8, "knuckle")
    # corner brackets
    for sx in (-1, 1):
        for sy in (-1, 1):
            for z in (z0 + 0.045, z0 + H - 0.045):
                bx((0.075, 0.004, 0.075), (sx * (W / 2 - 0.0375), sy * (D / 2 + 0.002), z), m=iron, bev=0.0012)
                bx((0.004, 0.075, 0.075), (sx * (W / 2 + 0.002), sy * (D / 2 - 0.0375), z), m=iron, bev=0.0012)
                nail((sx * (W / 2 - 0.045), sy * (D / 2 + 0.004), z), (0, sy, 0), iron, r=0.006)
                nail((sx * (W / 2 + 0.004), sy * (D / 2 - 0.045), z), (sx, 0, 0), iron, r=0.006)
    # hasp + staple + wooden toggle peg
    bx((0.045, 0.006, 0.13), (0, -(LD / 2 + 0.003), 0.535), m=iron, bev=0.002)
    tube([(0, -0.302, 0.475), (0, -0.33, 0.478), (0, -0.333, 0.5), (0, -0.33, 0.522), (0, -0.302, 0.525)], 0.005, iron, 6, "staple")
    branch((-0.045, -0.335, 0.5), (0.05, -0.336, 0.502), 0.008, 0.007, dark, seed=3, n=6, segs=2, bend=0.002)
    # rope handles through wooden cleats on the sides
    for sx in (-1, 1):
        x = sx * (W / 2)
        for y in (-0.11, 0.11):
            bx((0.03, 0.05, 0.05), (x + sx * 0.015, y, 0.39), m=dark, bev=0.006)
        pts = [(x + sx * 0.03, -0.11, 0.39), (x + sx * 0.034, -0.085, 0.35), (x + sx * 0.036, -0.03, 0.325),
               (x + sx * 0.036, 0.03, 0.325), (x + sx * 0.034, 0.085, 0.35), (x + sx * 0.03, 0.11, 0.39)]
        tube(pts, 0.0095, rope, 7, "handle", us=8)
        for y in (-0.11, 0.11):
            rock(0.014, (x + sx * 0.032, y, 0.415), (1, 1, 0.8), rope, seed=int(y * 100) + sx, sub=1, amp=0.2)
    finish("chest")

def disc_boards(R, z, nb, gap, mats, up=True, name="head", seg=24, rnd=None):
    """Round head made of nb straight boards (n-gons clipped to the circle) over a dark backing disc."""
    vs, fs, fuv, fmi = [], [], [], []
    w = 2 * R / nb
    for i in range(nb):
        x0 = -R + i * w + gap / 2; x1 = -R + (i + 1) * w - gap / 2
        pts = []
        def yat(x): return math.sqrt(max(R * R - x * x, 0.0))
        steps = 6
        for s in range(steps + 1):
            x = x0 + (x1 - x0) * s / steps; pts.append((x, -yat(x)))
        for s in range(steps + 1):
            x = x1 - (x1 - x0) * s / steps; pts.append((x, yat(x)))
        base = len(vs)
        ou, ov = (rnd.random() * 5, rnd.random() * 5) if rnd else (0, 0)
        for (x, y) in pts:
            vs.append((x, y, z))
        f = list(range(base, base + len(pts)))
        if not up:
            f = f[::-1]
        fs.append(tuple(f))
        fuv.append(tuple((vs[k][1] * 1.2 + ou, vs[k][0] * 1.2 + ov) for k in f))
        fmi.append(i % max(1, len(mats) - 1))
    # dark backing disc slightly behind
    base = len(vs)
    zz = z - (0.004 if up else -0.004)
    for k in range(seg):
        a = 2 * math.pi * k / seg
        vs.append((math.cos(a) * R, math.sin(a) * R, zz))
    f = list(range(base, base + seg))
    if not up:
        f = f[::-1]
    fs.append(tuple(f)); fuv.append(tuple((0.5, 0.5) for _ in f)); fmi.append(len(mats) - 1)
    return mk(vs, fs, mats, name, False, fuv=fuv, fmi=fmi)

def m_barrel():
    """Coopered barrel: 18 grooved staves with chimes, board heads, 4 rusty hoops, bung."""
    begin(21); rnd = random.Random(21)
    H, t, chime = 0.45, 0.022, 0.03
    def R(z): return 0.302 + 0.058 * math.cos(z / H * math.pi / 2)
    ns, per = 18, 4
    n = ns * per
    def rf(j, k, a):
        return 0.986 if k % per == 0 else (1.0 + 0.002 * ((k // per) % 3))
    zs = [-H + i * 2 * H / 14 for i in range(15)]
    prof = [(R(-H + chime) - t, -H + chime), (R(-H) - t, -H), (R(-H), -H)] + [(R(z), z) for z in zs[1:-1]] + \
           [(R(H), H), (R(H) - t, H), (R(H - chime) - t, H - chime)]
    wood = M_PLANK(1)
    lathe(prof, n, wood, "staves", rfn=rf, grain_profile=True, us=1.2, vs=1.2)
    dark = M_PAL()
    for (z, up) in ((H - chime, True), (-H + chime, False)):
        o = disc_boards(R(z) - t + 0.002, z, 5, 0.004, [M_PLANK(0), M_PLANK(2), dark], up=up, rnd=rnd)
        i0 = _PAL_KEYS.index("dark"); uv0 = ((i0 % PG + 0.5) / PG, (i0 // PG + 0.5) / PG)
        for pgn in o.data.polygons:
            if pgn.material_index == 2:
                for li in pgn.loop_indices:
                    o.data.uv_layers.active.data[li].uv = uv0
    iron = M_PAINT("hoop", (0.18, 0.16, 0.15), rust=0.4, chip=0.0, metal=0.35, rough=0.6)
    for (z0, z1) in ((0.355, 0.40), (0.15, 0.19), (-0.19, -0.15), (-0.40, -0.355)):
        ring_band(z0, z1, R, 0.0055, iron, n=54, name="hoop", s=3.0)
        for k in range(6):
            a = k / 6 * 2 * math.pi + z0 * 7
            zz = (z0 + z1) / 2; rr = R(zz) + 0.006
            nail((math.cos(a) * rr, math.sin(a) * rr, zz), (math.cos(a), math.sin(a), 0), iron, r=0.0045, h=0.003)
    # bung in the belly
    a = 0.5 * 2 * math.pi / ns * 1.0
    rr = R(0.0)
    tube([(math.cos(a) * (rr - 0.01), math.sin(a) * (rr - 0.01), 0.0), (math.cos(a) * (rr + 0.008), math.sin(a) * (rr + 0.008), 0.0)],
         lambda tt: 0.026 - 0.004 * tt, M_PAL(), 10, "bung")
    pal([o for o in bpy.context.scene.objects if o.name.startswith("bung")][0], "cork")
    finish("barrel")

def m_crate():
    """Slatted shipping crate: four boards per face with dark gaps, edge battens, diagonal braces, nails."""
    begin(31); rnd = random.Random(31)
    h = 0.39; bt, bw = 0.05, 0.05     # batten thickness / width
    pal(bx((0.70, 0.70, 0.70), (0, 0, 0), m=M_PAL(), bev=0), "dark")
    inner, outer = 0.36, 0.378
    # boards per face
    for ax in range(3):
        for sgn in (-1, 1):
            for i in range(4):
                c = -0.36 + 0.18 * (i + 0.5)
                size = [0, 0, 0]; loc = [0, 0, 0]
                a1, a2 = [k for k in range(3) if k != ax]
                size[ax] = outer - inner; loc[ax] = sgn * (inner + outer) / 2
                size[a1] = 0.172; loc[a1] = c + rnd.uniform(-0.002, 0.002)
                size[a2] = 0.72; loc[a2] = 0
                bx(tuple(size), tuple(loc), (rnd.uniform(-0.004, 0.004) if ax != 0 else 0, 0, 0), m=M_PLANK(rnd.randint(0, 3)), bev=0.003, grain=a2)
    # 12 edge battens: verticals full length, horizontals butt between them
    for sx in (-1, 1):
        for sy in (-1, 1):
            bx((bw, bw, 2 * h), (sx * (h - bw / 2), sy * (h - bw / 2), 0), m=M_PLANK(2), bev=0.005, grain=2)
            bx((2 * (h - bw), bw, bw), (0, sy * (h - bw / 2), sx * (h - bw / 2)), m=M_PLANK(0), bev=0.005, grain=0)
            bx((bw, 2 * (h - bw), bw), (sy * (h - bw / 2), 0, sx * (h - bw / 2)), m=M_PLANK(3), bev=0.005, grain=1)
    # diagonal braces on the four sides (slightly lower than battens so their ends tuck under)
    L = math.sqrt(2) * 2 * (h - bw) + 0.02
    for k, (ax, sgn) in enumerate(((0, -1), (0, 1), (1, -1), (1, 1))):
        if ax == 0:
            o = bx((0.016, 0.085, L), (sgn * (outer + 0.008), 0, 0), (math.pi / 4 * (1 if k % 2 else -1), 0, 0), m=M_PLANK(k), bev=0.004, grain=2)
        else:
            o = bx((0.085, 0.016, L), (0, sgn * (outer + 0.008), 0), (0, math.pi / 4 * (1 if k % 2 else -1), 0), m=M_PLANK(k + 1), bev=0.004, grain=2)
    # nails at batten ends
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                p = Vector((sx * (h - bw / 2), sy * (h - bw / 2), sz * (h - bw / 2)))
                pnail((sx * h, p.y, p.z - sz * 0.0), (sx, 0, 0), r=0.005)
                pnail((p.x, sy * h, p.z), (0, sy, 0), r=0.005)
                pnail((p.x, p.y, sz * h), (0, 0, sz), r=0.005)
    finish("crate")


def uv_planar(o, s=1.0, off=(0.5, 0.5), axes=(0, 1)):
    me = o.data
    uvl = me.uv_layers.active.data
    for p in me.polygons:
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uvl[li].uv = (co[axes[0]] * s + off[0], co[axes[1]] * s + off[1])

def rbox(half, r, res, loc, m, lump=0.0, freq=6.0, seed=0, name="rbox", bulge=0.0, dimples=None, us=1.0, rot=(0, 0, 0)):
    """Rounded, optionally lumpy/puffy box (cushions, mattresses, sacks)."""
    hx, hy, hz = half
    verts, faces = [], []
    for ax in range(3):
        a1, a2 = [(1, 2), (2, 0), (0, 1)][ax]
        for sgn in (-1, 1):
            n1 = max(2, int(round(2 * half[a1] / res))); n2 = max(2, int(round(2 * half[a2] / res)))
            base = len(verts)
            for i in range(n1 + 1):
                for j in range(n2 + 1):
                    p = [0.0, 0.0, 0.0]
                    p[ax] = sgn * half[ax]; p[a1] = -half[a1] + 2 * half[a1] * i / n1; p[a2] = -half[a2] + 2 * half[a2] * j / n2
                    verts.append(p)
            for i in range(n1):
                for j in range(n2):
                    a = base + i * (n2 + 1) + j
                    f = (a, a + n2 + 1, a + n2 + 2, a + 1)
                    faces.append(f if sgn > 0 else f[::-1])
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    inner = Vector((hx - r, hy - r, hz - r))
    off = Vector((seed * 1.7, seed * 2.9, seed * 0.7))
    for v in bm.verts:
        p = v.co.copy()
        q = Vector((max(-inner.x, min(inner.x, p.x)), max(-inner.y, min(inner.y, p.y)), max(-inner.z, min(inner.z, p.z))))
        d = p - q
        if d.length > 1e-9:
            p = q + d.normalized() * r
        nrm = d.normalized() if d.length > 1e-9 else Vector((0, 0, 1))
        if bulge and p.z > 0:
            p.z += bulge * max(0.0, 1 - (p.x / hx) ** 2) * max(0.0, 1 - (p.y / hy) ** 2)
        if dimples and p.z > 0:
            for (dx, dy, dep, rad) in dimples:
                p.z -= dep * math.exp(-((p.x - dx) ** 2 + (p.y - dy) ** 2) / (rad * rad))
        if lump:
            p += nrm * lump * noise.noise(p * freq + off)
        v.co = p
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True
    recalc_normals(o)
    uv_box(o, us, None)
    o.location = loc; o.rotation_euler = rot
    return o

def M_CLOTH(name, base, stripes=None, stain=0.5):
    return M_CANVAS(name, base, stripes, stain)

def m_bed():
    """Driftwood frame lashed with rope, slat bed of sticks, layer of dried palm fronds,
    stuffed sailcloth mattress with tufts, ticking pillow and a striped wool blanket."""
    begin(41); rnd = random.Random(41)
    dw, rope, endg = M_DRIFT(0), M_ROPE("rope"), M_ENDGRAIN()
    dmats = [dw, endg]
    capm = lambda t: 1 if (t < 0 or t > 1) else 0
    for sx in (-1, 1):
        for sy in (-1, 1):
            branch((sx * 0.44, sy * 0.9, 0.0), (sx * 0.44 + rnd.uniform(-0.01, 0.01), sy * 0.9, 0.27), 0.05, 0.046, dw, seed=sx * 3 + sy, n=9, segs=3, bend=0.006, knots=0.08, mats=dmats, mfn=capm)
        branch((sx * 0.44, -0.995, 0.27), (sx * 0.44, 0.995, 0.27), 0.046, 0.042, dw, seed=10 + sx, n=10, segs=8, bend=0.02, knots=0.07, mats=[M_DRIFT(1), endg], mfn=capm)
    for sy in (-1, 1):
        branch((-0.5, sy * 0.905, 0.355), (0.5, sy * 0.905, 0.355), 0.04, 0.038, M_DRIFT(1), seed=20 + sy, n=9, segs=6, bend=0.012, knots=0.07, mats=[M_DRIFT(1), endg], mfn=capm)
        for sx in (-1, 1):
            helix((sx * 0.44 - 0.04, sy * 0.905, 0.355), (sx * 0.44 + 0.04, sy * 0.905, 0.355), 0.046, 4, 0.0055, rope, rjit=0.06)
            helix((sx * 0.44, sy * 0.905 - 0.035, 0.27), (sx * 0.44, sy * 0.905 + 0.035, 0.27), 0.052, 3, 0.0055, rope, phase=1.0, rjit=0.06)
    # slats of thin poles
    for i in range(11):
        y = -0.8 + i * 0.16 + rnd.uniform(-0.015, 0.015)
        branch((-0.48, y, 0.334), (0.48, y + rnd.uniform(-0.02, 0.02), 0.334), 0.018, 0.015, M_BARK(0), seed=40 + i, n=6, segs=4, bend=0.01)
    # dried palm leaflets poking out from under the mattress
    pm = M_DRYPALM()
    for k in range(52):
        side = k % 4
        if side < 2:
            sx = -1 if side == 0 else 1
            y0 = rnd.uniform(-0.85, 0.85)
            p0 = Vector((sx * 0.25, y0, 0.356)); dvec = Vector((sx, rnd.uniform(-0.35, 0.35), 0)).normalized()
            L = rnd.uniform(0.2, 0.27)
        else:
            sy = -1 if side == 2 else 1
            x0 = rnd.uniform(-0.38, 0.38)
            p0 = Vector((x0, sy * 0.72, 0.356)); dvec = Vector((rnd.uniform(-0.4, 0.4), sy, 0)).normalized()
            L = rnd.uniform(0.2, 0.27)
        w = rnd.uniform(0.028, 0.04)
        sd = Vector((-dvec.y, dvec.x, 0))
        droop = rnd.uniform(0.04, 0.09)
        def fn(t, s, p0=p0, dvec=dvec, sd=sd, L=L, w=w, droop=droop):
            ww = w * (1 - 0.85 * t ** 1.5)
            return p0 + dvec * (t * L) + sd * (s * ww) + Vector((0, 0, -droop * max(0.0, t - 0.55) ** 2 * 4 + 0.004 * abs(s)))
        blade(fn, 5, 1, pm, "frond")
    # mattress: stuffed sailcloth sack with tufts
    canvas = M_CLOTH("mattress", (0.80, 0.75, 0.63), stain=0.8)
    dims = [(x, y, 0.016, 0.05) for x in (-0.2, 0.2) for y in (-0.6, -0.2, 0.2, 0.6)]
    rbox((0.43, 0.88, 0.062), 0.05, 0.05, (0, 0, 0.414), canvas, lump=0.006, freq=7, seed=3, bulge=0.012, dimples=dims, us=1.5)
    # pillow: blue-ticking stripes
    tick = M_CLOTH("ticking", (0.82, 0.80, 0.74), stripes=[(v, 0.02, (0.32, 0.38, 0.5)) for v in (0.1, 0.3, 0.5, 0.7, 0.9)], stain=0.5)
    rbox((0.26, 0.14, 0.04), 0.04, 0.035, (0, 0.69, 0.51), tick, lump=0.006, freq=9, seed=5, bulge=0.028, us=1.4, rot=(0.05, 0, 0.03))
    # draped wool blanket over the lower half
    blk = M_CLOTH("blanket", (0.48, 0.20, 0.14), stripes=[(0.08, 0.025, (0.80, 0.72, 0.55)), (0.14, 0.012, (0.15, 0.12, 0.1)), (0.86, 0.025, (0.80, 0.72, 0.55))], stain=0.3)
    top = 0.478; R = 0.05; ex, ey = 0.40, 0.84
    def drape(e):
        if e <= 0: return 0.0, 0.0
        if e < math.pi / 2 * R:
            th = e / R; return R * math.sin(th), R * (1 - math.cos(th))
        return R, R + (e - math.pi / 2 * R)
    nx, ny = 22, 26
    HW = ex + math.pi / 2 * R + 0.06
    vs, fs, fuv = [], [], []
    for i in range(ny + 1):
        tv = i / ny
        yy = 0.08 - tv * (0.08 + ey + math.pi / 2 * R + 0.05)
        for j in range(nx + 1):
            s = -1 + 2 * j / nx
            ax_ = abs(s) * HW
            dx, dz1 = drape(ax_ - ex)
            x = math.copysign(min(ax_, ex) + dx, s)
            dy, dz2 = drape(-yy - ey)
            y = -(min(-yy, ey) + dy) if yy < 0 else yy
            z = 0.488 + 0.012 * max(0.0, 1 - (x / 0.43) ** 2) * max(0.0, 1 - (y / 0.88) ** 2) - dz1 - dz2
            wob = noise.noise(Vector((x * 6, y * 6, 0.3))) * 0.006
            hang = max(dz1, dz2)
            fold = 0.012 * math.sin(y * 28 + s * 2) * min(1.0, hang / 0.05) if dz1 > 0 else 0.0
            fold2 = 0.012 * math.sin(x * 30) * min(1.0, dz2 / 0.05) if dz2 > 0 else 0.0
            nx_ = math.copysign(1, s) if dz1 > 0.03 else 0.0
            vs.append((x + fold * nx_, y + fold2 * (-1 if dz2 > 0.03 else 0), z + wob))
            fuv.append(None)
    for i in range(ny):
        for j in range(nx):
            a = i * (nx + 1) + j
            fs.append((a, a + 1, a + nx + 2, a + nx + 1))
    uvs = [((j / nx), (i / ny)) for i in range(ny + 1) for j in range(nx + 1)]
    fu = [tuple(uvs[k] for k in f) for f in fs]
    o = mk(vs, fs, blk, "blanket", True, fuv=fu)
    recalc_normals(o)
    sd = o.modifiers.new("sd", "SOLIDIFY"); sd.thickness = 0.008; sd.offset = 1.0
    # rolled-back edge of the blanket
    tube([(-0.43, 0.08, top + 0.012), (0.0, 0.085, top + 0.016), (0.43, 0.08, top + 0.012)], 0.017, blk, 10, "roll", us=2)
    finish("bed")

def m_crop_plot():
    """Raised garden bed: two-board plank frame on corner stakes, crowned tilled soil with furrow,
    straw mulch and a few pebbles. Plant mounts at z=0.30 in the centre."""
    begin(51); rnd = random.Random(51)
    for k, h0 in enumerate((0.0, 0.152)):
        for sy in (-1, 1):
            bx((1.2 + rnd.uniform(-0.01, 0.0), 0.03, 0.148), (rnd.uniform(-0.004, 0.004), sy * 0.385, h0 + 0.074), m=M_PLANK((k * 2 + (sy > 0)) % 3), bev=0.005, grain=0)
        for sx in (-1, 1):
            bx((0.03, 0.74, 0.148), (sx * 0.585, 0, h0 + 0.074), m=M_PLANK((k + 1 + (sx > 0)) % 3), bev=0.005, grain=1)
    for sx in (-1, 1):
        for sy in (-1, 1):
            bx((0.05, 0.05, 0.325), (sx * 0.545, sy * 0.345, 0.1625 - 0.0), (0, 0, rnd.uniform(-0.05, 0.05)), m=M_DARKWOOD(), bev=0.006, grain=2)
            for h0 in (0.074, 0.226):
                pnail((sx * 0.555, sy * 0.4, h0), (0, sy, 0), r=0.005)
                pnail((sx * 0.6, sy * 0.35, h0), (sx, 0, 0), r=0.005)
    # soil surface
    nx, ny = 40, 26
    vs, fs = [], []
    X, Y = 0.572, 0.372
    off = Vector((3.1, 1.7, 0.0))
    for i in range(ny + 1):
        y = -Y + 2 * Y * i / ny
        for j in range(nx + 1):
            x = -X + 2 * X * j / nx
            crown = 0.022 * (1 - (y / Y) ** 4) * (1 - (x / X) ** 6)
            furrow = -0.006 * math.exp(-((abs(y) - 0.2) / 0.04) ** 2)
            clump = 0.006 * noise.noise(Vector((x * 18, y * 18, 0)) + off) + 0.003 * noise.noise(Vector((x * 50, y * 50, 1)) + off)
            vs.append((x, y, 0.272 + crown + furrow + clump))
    for i in range(ny):
        for j in range(nx):
            a = i * (nx + 1) + j
            fs.append((a, a + 1, a + nx + 2, a + nx + 1))
    o = mk(vs, fs, M_SOIL(), "soil", True, us=1.6)
    # skirt down to the bottom so no gap shows under the soil at the boards
    bx((1.15, 0.75, 0.24), (0, 0, 0.14), m=M_SOIL(), bev=0)
    # straw mulch & pebbles
    pm = M_DRYPALM()
    for k in range(30):
        x, y = rnd.uniform(-0.52, 0.52), rnd.uniform(-0.33, 0.33)
        if abs(x) < 0.1 and abs(y) < 0.1:
            continue
        a = rnd.random() * math.pi; L = rnd.uniform(0.06, 0.13); w = 0.004
        d = Vector((math.cos(a), math.sin(a), 0)); sd = Vector((-d.y, d.x, 0))
        zc = 0.272 + 0.022 * (1 - (y / Y) ** 4) * (1 - (x / X) ** 6) + 0.006
        def fn(t, s, x=x, y=y, d=d, sd=sd, L=L, w=w, zc=zc):
            return Vector((x, y, zc)) + d * ((t - 0.5) * L) + sd * (s * w) + Vector((0, 0, 0.004 * math.sin(t * 3.1)))
        blade(fn, 2, 1, pm, "straw")
    for k in range(9):
        x, y = rnd.uniform(-0.5, 0.5), rnd.uniform(-0.32, 0.32)
        zc = 0.272 + 0.022 * (1 - (y / Y) ** 4) * (1 - (x / X) ** 6)
        rock(rnd.uniform(0.01, 0.018), (x, y, zc + 0.004), (1.2, 1, 0.7), M_STONE(0), seed=k + 5, sub=1, amp=0.25)
    finish("crop_plot")

def T_tomato(seed, S=256):
    n = fnoise(S, 20, 20, seed); n2 = fnoise(S, 3, 3, seed + 1)
    return colr(0.92 + 0.05 * n + 0.03 * n2, (1, 1, 1)), 0.2 * n2

def m_crop_plant():
    """Staked tomato plant: hairy green stem with side shoots, pinnate leaves, trusses of
    tomatoes in different stages of ripeness with star-shaped calyxes."""
    begin(61); rnd = random.Random(61)
    stem = M_PAL()
    lf = [M_LEAF(0), M_LEAF(1)]
    def leaflet(base, d, side, L, W, m, curl=0.3, droop=0.25):
        d = Vector(d).normalized(); side = Vector(side).normalized()
        nrm = d.cross(side)
        if nrm.z < 0: nrm = -nrm
        def fn(t, s):
            w = W * math.sin(math.pi * min(1.0, 0.12 + t * 0.95)) ** 0.9 * (1 - 0.15 * t)
            return Vector(base) + d * (t * L) + side * (s * w) + nrm * (curl * W * s * s - droop * L * t * t)
        return blade(fn, 4, 2, m, "leaflet")
    def compound(p0, d, L, m):
        d = Vector(d).normalized()
        side = d.cross(Vector((0, 0, 1))).normalized()
        pts = [p0 + d * (L * t) + Vector((0, 0, -0.35 * L * t * t)) for t in (0, 0.33, 0.66, 1.0)]
        tube(pts, lambda t: 0.003 * (1 - 0.5 * t), stem, 4, "rachis", caps=False)
        tip = pts[-1]; tdir = (pts[-1] - pts[-2]).normalized()
        leaflet(tip, tdir, side, L * 0.55, L * 0.17, m)
        for k, t in enumerate((0.3, 0.55, 0.8)):
            p = p0 + d * (L * t) + Vector((0, 0, -0.35 * L * t * t))
            for sg in (-1, 1):
                dd = (side * sg + tdir * 0.6).normalized()
                ll = L * (0.32 + 0.1 * t)
                leaflet(p, dd, tdir * -sg, ll, ll * 0.32, m, droop=0.3)
    # main stem
    spts = [Vector((0, 0, 0)), Vector((0.006, 0.003, 0.08)), Vector((0.014, -0.004, 0.17)), Vector((0.02, -0.012, 0.26)), Vector((0.018, -0.02, 0.34)), Vector((0.012, -0.024, 0.39))]
    tube(spts, lambda t: 0.011 * (1 - 0.55 * t), stem, 7, "stem")
    def stem_at(z):
        for i in range(len(spts) - 1):
            if spts[i].z <= z <= spts[i + 1].z:
                f = (z - spts[i].z) / (spts[i + 1].z - spts[i].z)
                return spts[i].lerp(spts[i + 1], f)
        return spts[-1]
    # stake + twine ties
    branch((0.05, -0.045, -0.02), (0.052, -0.05, 0.42), 0.0075, 0.006, M_BARK(1), seed=3, n=6, segs=3, bend=0.004)
    for z in (0.14, 0.28):
        sp = stem_at(z)
        mid = (sp + Vector((0.05, -0.047, z))) / 2
        tube([sp + Vector((0, 0.008, 0)), mid + Vector((0, 0.012, 0.004)), Vector((0.05, -0.04, z)), Vector((0.058, -0.05, z)), Vector((0.05, -0.056, z)), mid + Vector((0, -0.01, -0.004)), sp + Vector((0, -0.009, 0))], 0.0018, M_ROPE("twine"), 4, "tie", caps=False)
    # leaves (phyllotaxis)
    ga = math.radians(137.5)
    for k in range(9):
        z = 0.05 + k * 0.038
        a = k * ga + 0.4
        d = Vector((math.cos(a), math.sin(a), 0.55 - k * 0.03))
        L = 0.2 - k * 0.011 + rnd.uniform(-0.01, 0.01)
        compound(stem_at(z), d, L, lf[k % 2])
    # top shoot
    for a in (0.3, 2.4, 4.4):
        leaflet(spts[-1], (math.cos(a) * 0.6, math.sin(a) * 0.6, 0.8), (-math.sin(a), math.cos(a), 0), 0.05, 0.016, lf[1], droop=0.1)
    # trusses with tomatoes
    red, orange, green, sep = "tom_red", "tom_orange", "tom_green", M_PAL()
    trusses = [(0.11, 2.2, [red, red, orange]), (0.19, 4.9, [red, orange, green]), (0.27, 0.9, [orange, green])]
    for (z, a, cols) in trusses:
        p0 = stem_at(z)
        d = Vector((math.cos(a), math.sin(a), 0))
        p1 = p0 + d * 0.05 + Vector((0, 0, 0.01)); p2 = p0 + d * 0.085 + Vector((0, 0, -0.02))
        tube([p0, p1, p2], 0.0028, stem, 4, "truss", caps=False)
        for i, cm in enumerate(cols):
            side = Vector((-d.y, d.x, 0)) * (0.032 * (i - (len(cols) - 1) / 2))
            r = rnd.uniform(0.024, 0.031) * (0.85 if cm is green else 1.0)
            c = p2 + side + d * (0.01 * i) + Vector((0, 0, -0.035 - r))
            tube([p2 + side * 0.4, c + Vector((0, 0, r * 0.95))], 0.0022, stem, 4, "pedicel", caps=False)
            prof = []
            for j in range(9):
                th = -math.pi / 2 + math.pi * j / 8
                rr = r * math.cos(th)
                prof.append((max(rr, 0.0) if 0 < j < 8 else 0.0, r * 0.82 * math.sin(th)))
            def lob(j, k, a): return 1.0 + 0.045 * math.cos(6 * a) * math.sin(math.pi * j / 8)
            o = pal(lathe(prof, 14, M_PAL(), "tomato", rfn=lob, us=3, vs=3), cm)
            o.location = c; o.rotation_euler = (rnd.uniform(-0.2, 0.2), rnd.uniform(-0.2, 0.2), rnd.random() * 6)
            # calyx star
            top = c + Vector((0, 0, r * 0.8))
            for s in range(5):
                aa = s / 5 * 2 * math.pi + rnd.random()
                dd = Vector((math.cos(aa), math.sin(aa), 0))
                def fn(t, q, dd=dd, top=top, r=r):
                    sd = Vector((-dd.y, dd.x, 0))
                    return top + dd * (t * r * 0.75) + sd * (q * 0.004 * (1 - t)) + Vector((0, 0, 0.003 - 0.008 * t * t))
                pal(blade(fn, 2, 1, sep, "sepal"), "calyx")
    for o in list(bpy.context.scene.objects):
        if o.name.startswith(("stem", "rachis", "truss", "pedicel")):
            pal(o, "stem")
    squash(0.9, 1.0)
    finish("crop_plant")

def T_shell(seed, S=TS):
    """Turtle carapace seen from below/above, planar-mapped: vertebral, costal and marginal scutes."""
    rng = np.random.default_rng(seed)
    u, v = uvgrid(S)
    seeds = []
    for k in range(-2, 3):
        seeds.append((0.5, 0.5 + k * 0.17))
    for sx in (-1, 1):
        for k in (-1.5, -0.5, 0.5, 1.5):
            seeds.append((0.5 + sx * 0.22, 0.5 + k * 0.2))
    for k in range(24):
        a = k / 24 * 2 * math.pi
        seeds.append((0.5 + math.cos(a) * 0.43, 0.5 + math.sin(a) * 0.47))
    seeds = np.array(seeds, np.float32) + rng.normal(0, 0.008, (len(seeds), 2)).astype(np.float32)
    f1 = np.full((S, S), 9.0, np.float32); f2 = f1.copy(); idx = np.zeros((S, S), np.int32)
    for i, (px, py) in enumerate(seeds):
        d = np.sqrt((u - px) ** 2 + (v - py) ** 2)
        c = d < f1
        f2 = np.where(c, f1, np.minimum(f2, d)); idx = np.where(c, i, idx); f1 = np.where(c, d, f1)
    edge = (f2 - f1) * S
    seam = np.exp(-(edge / 2.0) ** 2)
    growth = np.sin(f1 * S * 0.35) * 0.5 + 0.5
    ang = np.zeros((S, S), np.float32)
    for i, (px, py) in enumerate(seeds):
        m = idx == i
        ang[m] = np.arctan2(v[m] - py, u[m] - px)
    n = fnoise(S, 20, 20, seed + 1)
    flame = np.sin(ang * 7 + n * 1.5 + idx * 1.3) * 0.5 + 0.5
    flame = flame ** 2 * np.clip(f1 * S / 40.0, 0, 1)
    base = np.array((0.22, 0.13, 0.07), np.float32); amber = np.array((0.62, 0.40, 0.16), np.float32)
    col = lerp(base, amber, (flame * 0.8 + 0.1 * n)[..., None].clip(0, 1))
    col = col * (0.85 + 0.15 * growth[..., None])
    col = col * (1 - 0.65 * seam[..., None])
    h = growth * 0.5 - seam * 2.0 + 0.2 * n
    return col.astype(np.float32), h

def M_SHELL():
    def mk():
        rgb, h = _tc("shell", lambda: T_shell(5700))
        return tex_mat("st_shell", rgb, h, 0.45, 1.2)
    return cached("shell", mk)

def M_BONE():
    def mk():
        rgb, h = _tc("bone", lambda: T_clay((0.80, 0.74, 0.60), 5710, cracks=0.25, smear=0.4))
        return tex_mat("st_bone", rgb, h, 0.6, 1.0)
    return cached("bone", mk)

def m_rain_catcher():
    """Upturned turtle carapace cradled in a rope-lashed driftwood tripod, broad leaves laid over
    the rim and shingled into a funnel collar. Bowl interior holds the game's water disc (r 0.32 at z 0.88-0.98)."""
    begin(71); rnd = random.Random(71)
    # tripod
    dmats = [M_DRIFT(0), M_ENDGRAIN()]
    capm = lambda t: 1 if (t < 0 or t > 1) else 0
    C = Vector((0, 0, 0.5))
    for k in range(3):
        a = k / 3 * 2 * math.pi + 0.5
        F = Vector((0.45 * math.cos(a), 0.45 * math.sin(a), 0.0))
        tang = Vector((-math.sin(a), math.cos(a), 0)) * 0.022
        T = C + (C - F) * 0.72
        branch(F, T + tang * 2, 0.028, 0.022, dmats[0], seed=k + 3, n=8, segs=6, bend=0.012, knots=0.08, mats=dmats, mfn=capm)
    helix((0, 0, 0.46), (0, 0, 0.55), 0.05, 6, 0.006, M_ROPE("rope"), rjit=0.12)
    helix((0, 0, 0.47), (0, 0, 0.53), 0.056, 3, 0.006, M_ROPE("rope"), phase=1.4, rjit=0.15)
    # carapace bowl (normalised R, scaled to 0.386 x 0.42)
    R = 0.42
    zin = lambda rho: 0.80 + 0.19 * rho ** 2.2
    outer = [(0.0, 0.77)] + [(R * rho, zin(rho) - 0.03 - 0.004 * rho) for rho in (0.15, 0.3, 0.45, 0.6, 0.72, 0.82, 0.9, 0.96)]
    rim = [(R * 1.012, zin(1.0) - 0.022), (R * 1.012, zin(1.0) - 0.004), (R * 0.995, zin(1.0) + 0.003)]
    inner = [(R * rho, zin(rho)) for rho in (0.96, 0.88, 0.76, 0.6, 0.42, 0.24, 0.1)] + [(0.0, 0.80)]
    prof = outer + rim + inner
    no = len(outer) + 1
    def scal(j, k, a):
        rho = prof[j][0] / R
        return 1.0 + 0.014 * math.cos(a * 12) * max(0.0, rho - 0.8) * 5
    o = lathe(prof, 48, [M_SHELL(), M_BONE()], "shell", rfn=scal, fmi_fn=lambda j: 0 if j < no else 1)
    uv_planar(o, 1.15, (0.5, 0.5))
    o.scale = (0.92, 1.0, 1.0)
    # broad leaves laid into the bowl and over the rim, shingled like aperture blades into a funnel collar
    zrim = zin(1.0)
    def zs(rho, ell):
        if rho < 0.96:
            return zin(rho) + 0.014
        if rho < 1.03:
            tt = (rho - 0.96) / 0.07
            return (zin(0.96) + 0.014) * (1 - tt) + (zrim + 0.02) * tt + 0.006 * math.sin(math.pi * tt)
        dr = (rho - 1.03) * ell
        return zrim + 0.02 + 0.5 * dr - 0.35 * dr * dr
    NL = 11
    for k in range(NL):
        a = k / NL * 2 * math.pi + 0.2 + rnd.uniform(-0.06, 0.06)
        W = rnd.uniform(0.13, 0.15); L1 = rnd.uniform(0.6, 0.64); r0 = 0.2
        tw = 0.16; cup = rnd.uniform(0.06, 0.1); flop = rnd.uniform(0.0, 0.025)
        def fn(t, s, a=a, W=W, L1=L1, tw=tw, cup=cup, flop=flop):
            r = r0 + (L1 - r0) * t
            w = W * (math.sin(math.pi * (0.07 + 0.93 * t)) ** 0.7) * (0.55 + 0.45 * min(1.0, t * 2.5))
            ca, sa = math.cos(a), math.sin(a)
            x = ca * r - sa * s * w * math.cos(tw); y = sa * r + ca * s * w * math.cos(tw)
            ell = 1.0 / math.sqrt((ca / 0.386) ** 2 + (sa / 0.42) ** 2)
            rho = math.sqrt((x / 0.386) ** 2 + (y / 0.42) ** 2)
            z = zs(rho, ell) + s * w * math.sin(tw) + cup * w * s * s - flop * t ** 3 + 0.004 * math.sin(t * 17 + k) * abs(s)
            return Vector((x, y, z))
        blade(fn, 12, 4, M_LEAF(k % 3), "leaf")
    finish("rain_catcher", (0, 0, 0))

def m_torch():
    """Branch torch set in a small cairn: a bundle of husk fibre lashed to the stick, wrapped in a
    resin-soaked rag that is charred black and smouldering at the tip (game adds flame at z=1.4)."""
    begin(81); rnd = random.Random(81)
    for k in range(6):
        a = k / 6 * 2 * math.pi + rnd.uniform(-0.2, 0.2)
        s = rnd.uniform(0.062, 0.08)
        d = 0.118 + rnd.uniform(0.0, 0.02)
        rock(s, (math.cos(a) * d, math.sin(a) * d, s * 0.55), (1.3, 1.0, 0.8), M_STONE(k % 2), seed=k + 2, sub=2, flat=-0.6, rot=(0, rnd.uniform(-0.2, 0.2), a))
    for k in range(2):
        a = k * 3.0 + 1.0
        rock(0.05, (math.cos(a) * 0.06, math.sin(a) * 0.06, 0.1), (1.2, 1.0, 0.75), M_STONE(1 - k), seed=k + 9, sub=2, rot=(0.3, 0.2, a))
    squash(0.92, 1.06, 1.0, [o for o in bpy.context.scene.objects if o.type == "MESH"])   # cairn footprint ~0.4 x 0.42 like the base
    stick = cached("torchstick", lambda: tex_mat("st_torchstick", *_tc("torchstick", lambda: T_bark((0.33, 0.26, 0.19), 4230, peel=0.06)), 0.92, 2.0))
    branch((0, 0, 0.0), (0.012, 0.006, 1.26), 0.03, 0.024, stick, seed=5, n=8, segs=7, bend=0.012, knots=0.08)
    # head: fibre bundle -> charred rag -> glowing crown
    fib = M_DRYPALM()
    crag = M_CLOTH("charrag", (0.25, 0.20, 0.155), stain=1.0)
    emb = M_EMBER(2.0)
    hx, hy = 0.012, 0.006
    # a bound bundle, not an egg: swells over the binding, stays near-cylindrical, and ends in a blunt,
    # burnt-down crown that dips slightly in the middle where it is smouldering
    prof = [(0.022, 1.15), (0.036, 1.17), (0.048, 1.195), (0.056, 1.225), (0.06, 1.26), (0.062, 1.3), (0.063, 1.34),
            (0.062, 1.372), (0.058, 1.398), (0.05, 1.418), (0.04, 1.432), (0.028, 1.441), (0.015, 1.438), (0.0, 1.432)]
    NJ = len(prof)
    def lump(a, z):
        return (1.0 + 0.09 * noise.noise(Vector((math.cos(a) * 1.6, math.sin(a) * 1.6, z * 9)))
                + 0.035 * noise.noise(Vector((math.cos(a) * 4.0, math.sin(a) * 4.0, z * 30 + 3.0))))
    def Rh(a, z):
        return prof_r(prof[:-1], z) * lump(a, z)
    def hr(j, k, a):
        return lump(a, prof[j][1])
    def emb_at(a, z):
        return noise.noise(Vector((math.cos(a) * 2.2 + 7.0, math.sin(a) * 2.2, z * 22)))
    def hm(j, k):
        if j < 3: return 0
        a = 2 * math.pi * (k + 0.5) / 22
        if j >= 10: return 2 if emb_at(a, prof[j][1]) > -0.2 else 3
        return 1
    core = M_CLOTH("charcore", (0.085, 0.075, 0.066), stain=1.0)
    o = lathe(prof, 22, [fib, core, emb, M_CHAR()], "head", rfn=hr, fmi_fn=hm, us=7, vs=7)
    # ragged burnt crown: jitter the top rings in height
    for v in o.data.vertices:
        if v.co.z > 1.395:
            a = math.atan2(v.co.y, v.co.x)
            v.co.z += 0.009 * noise.noise(Vector((math.cos(a) * 3.0, math.sin(a) * 3.0, 11.0))) * min(1.0, (v.co.z - 1.395) / 0.02)
    o.location = (hx, hy, 0)
    # charred fibre ends sticking up out of the crown, some still glowing at the tips
    for k in range(26):
        a = k / 26 * 2 * math.pi + rnd.uniform(-0.12, 0.12)
        rr = rnd.uniform(0.01, 0.052)
        crown = [(0.0, 1.432), (0.015, 1.438), (0.028, 1.441), (0.04, 1.432), (0.05, 1.418), (0.058, 1.398)]
        z0 = next(z0_ + (z1_ - z0_) * (rr - r0_) / (r1_ - r0_) for (r0_, z0_), (r1_, z1_) in zip(crown, crown[1:]) if r0_ <= rr <= r1_)
        lean = 0.45 + rr * 14.0
        L = rnd.uniform(0.01, 0.026)
        p0 = Vector((hx + math.cos(a) * rr * 0.92, hy + math.sin(a) * rr * 0.92, z0 - 0.006))
        dvec = Vector((math.cos(a) * lean, math.sin(a) * lean, 1.0)).normalized()
        side = Vector((-math.sin(a), math.cos(a), 0)) * rnd.uniform(-0.25, 0.25)
        p1 = p0 + dvec * L * 0.55 + side * L * 0.2
        p2 = p0 + (dvec + side + Vector((0, 0, -0.35))).normalized() * L
        glow = rnd.random() < 0.45
        tube([p0, p1, p2], lambda t: 0.0024 * (1 - 0.7 * t), M_CHAR(), 4, "fibre", us=3,
             mats=[M_CHAR(), emb] if glow else None, mfn=(lambda t: 1 if t > 0.5 else 0) if glow else None)
    # rag wound over the head in two layers (lower one barely scorched, upper one charred)
    def ragband(z0, z1, turns, wid, m, ph, lift):
        def f(t, s):
            s = -s   # winding: keep the face normals pointing outward
            th = t * turns * 2 * math.pi + ph
            wv = wid * (1.0 + 0.22 * math.sin(t * 23 + ph) + 0.12 * math.sin(t * 61 + 2 * ph)) * (1 - 0.15 * t)
            z = z0 + (z1 - z0) * t + s * wv
            r = Rh(th, z) + lift + 0.0025 * (s + 1) + 0.0015 * math.sin(t * 37 + ph) * (s + 1)
            return Vector((hx + math.cos(th) * r, hy + math.sin(th) * r, z))
        return blade(f, int(turns * 30), 2, m, "rag")
    lrag = M_CLOTH("torchrag", (0.46, 0.39, 0.30), stain=1.0)
    ragband(1.205, 1.27, 1.25, 0.017, lrag, 0.3, 0.0035)
    ragband(1.27, 1.375, 1.6, 0.02, crag, 2.2, 0.0035)
    # loose rag ends peeling off the wrap (ragged, curling away from the bundle)
    def tail(a, z, L, w, m, sweep):
        def f(t, s):
            th = a + t * sweep
            r = Rh(th, z) + 0.004 + t * t * 0.018
            zz = z - t * L + s * w * (1 - 0.55 * t) + 0.004 * math.sin(t * 9 + a) * (s + 1)
            return Vector((hx + math.cos(th) * r, hy + math.sin(th) * r, zz))
        return blade(f, 7, 1, m, "ragtail", thick=0.0016)
    tail(2.0, 1.262, 0.06, 0.011, lrag, 0.55)
    tail(4.6, 1.33, 0.05, 0.012, crag, -0.5)
    tail(0.4, 1.365, 0.04, 0.01, crag, 0.45)
    # frayed fibre ends below the binding
    for k in range(14):
        a = k / 14 * 2 * math.pi + rnd.uniform(-0.15, 0.15)
        r0 = 0.03 + rnd.uniform(0.0, 0.006); L = rnd.uniform(0.04, 0.07)
        p0 = Vector((hx + math.cos(a) * r0, hy + math.sin(a) * r0, 1.19))
        p1 = Vector((hx + math.cos(a) * (r0 + 0.012), hy + math.sin(a) * (r0 + 0.012), 1.19 - L * 0.6))
        p2 = Vector((hx + math.cos(a + 0.1) * (r0 + 0.02 + L * 0.15), hy + math.sin(a + 0.1) * (r0 + 0.02 + L * 0.15), 1.19 - L))
        tube([p0, p1, p2], lambda t: 0.0035 * (1 - 0.7 * t), fib, 4, "fray", us=3)
    # twine lashing: tight on the stick under the bundle, and a band hugging the fibre
    helix((0.0107, 0.0053, 1.14), (0.0112, 0.0056, 1.185), 0.0262, 5, 0.0032, M_ROPE("twine"))
    pts = []
    for i in range(65):
        t = i / 64; th = t * 2.2 * 2 * math.pi + 0.8; z = 1.2 + t * 0.012
        r = Rh(th, z) + 0.0045
        pts.append((hx + math.cos(th) * r, hy + math.sin(th) * r, z))
    tube(pts, 0.0034, M_ROPE("twine"), 5, "bind")
    finish("torch", (0, 0, 0))


def _boolean_mat(o, cutter, op="DIFFERENCE"):
    """Exact boolean; faces from the cutter keep the cutter's material."""
    md = o.modifiers.new("b", "BOOLEAN"); md.operation = op; md.object = cutter; md.solver = "EXACT"
    try:
        md.material_mode = "TRANSFER"
    except Exception:
        pass
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=md.name)
    bpy.data.objects.remove(cutter, do_unlink=True)

def prof_r(prof, z):
    """Interpolate radius of an (r, z) profile (monotonic part) at height z."""
    for i in range(len(prof) - 1):
        (r0, z0), (r1, z1) = prof[i], prof[i + 1]
        if z0 <= z <= z1 and z1 > z0:
            return r0 + (r1 - r0) * (z - z0) / (z1 - z0)
    return prof[-1][0]

def m_smelter():
    """Bloomery-style furnace: stones set in clay daub on a flagstone plinth, arched firing mouth
    (facing -Y, glowing coals inside), clay tuyere, sooty chimney with a hot throat, charcoal and
    ore heaps, iron tongs."""
    begin(91); rnd = random.Random(91)
    clay, soot = M_CLAY("raw"), M_SOOT()
    bx((1.38, 1.38, 0.03), (0, 0, 0.015), m=M_SAND(), bev=0.012)
    for i in range(3):
        for j in range(3):
            cx = (i - 1) * 0.455 + rnd.uniform(-0.012, 0.012); cy = (j - 1) * 0.455 + rnd.uniform(-0.012, 0.012)
            bx((0.43 + rnd.uniform(-0.03, 0.0), 0.43 + rnd.uniform(-0.03, 0.0), 0.04), (cx, cy, 0.048),
               (rnd.uniform(-0.012, 0.012), rnd.uniform(-0.012, 0.012), rnd.uniform(-0.05, 0.05)), m=M_STONE((i + j) % 2 * 2), bev=0.014, jit=0.006)
    # furnace body (clay) + chimney neck as a separate solid with a unique soot-stained texture
    zb = 0.065
    body_out = [(0.0, zb), (0.555, zb), (0.565, 0.1), (0.56, 0.22), (0.548, 0.36), (0.525, 0.5), (0.49, 0.63), (0.44, 0.76),
                (0.38, 0.87), (0.31, 0.96), (0.25, 1.03), (0.215, 1.08)]
    NECK = [(0.215, 1.08), (0.2, 1.16), (0.19, 1.26), (0.188, 1.34), (0.198, 1.4), (0.205, 1.425)]
    neck = [(prof_r(NECK, z), z) for z in (1.08, 1.1, 1.13, 1.16, 1.19, 1.22, 1.25, 1.28, 1.31, 1.34, 1.37, 1.4)] + [(0.205, 1.425)]
    outer = body_out + neck[1:]
    lip = [(0.19, 1.442), (0.15, 1.446), (0.128, 1.432)]
    flue = [(0.122, 1.36), (0.125, 1.26), (0.13, 1.18), (0.0, 1.14)]
    def rfz(z, a):
        if z > 1.42: return 1.0 + 0.012 * noise.noise(Vector((math.cos(a) * 3, math.sin(a) * 3, 0.5)))
        return 1.0 + 0.022 * noise.noise(Vector((math.cos(a) * 2.2, math.sin(a) * 2.2, z * 2.5)))
    bprof = body_out + [(0.0, 1.08)]
    body = lathe(bprof, 56, [clay, soot], "furnace", rfn=lambda j, k, a: rfz(bprof[j][1], a), us=1.2, vs=1.2)
    cprof = [(0.0, 1.08)] + neck + lip + flue
    Ls = [0.0]
    for j in range(1, len(cprof)):
        Ls.append(Ls[-1] + math.hypot(cprof[j][0] - cprof[j - 1][0], cprof[j][1] - cprof[j - 1][1]))
    def v_at_z(z):
        for j in range(1, len(neck) + 1):
            z0, z1 = cprof[j][1], cprof[j + 1][1]
            if z0 <= z <= z1:
                return (Ls[j] + (Ls[j + 1] - Ls[j]) * (z - z0) / (z1 - z0)) / Ls[-1]
        return Ls[len(neck)] / Ls[-1]
    vz = (v_at_z(1.1), v_at_z(1.3), v_at_z(1.425))
    def T_chimney(seed, S=TS):
        u, v = uvgrid(S)
        col, h = T_clay((0.62, 0.50, 0.38), 4503, S, cracks=0.6, smear=0.45)
        n = fnoise(S, 40, 12, seed); n2 = fnoise(S, 8, 8, seed + 1); n3 = fnoise(S, 3, 30, seed + 2)
        rng = np.random.default_rng(seed)
        drip = np.zeros_like(u)
        for i in range(16):
            uc = rng.random(); wd = rng.uniform(0.004, 0.014); ln = rng.uniform(0.03, 0.12) * (vz[1] - vz[0]) / 0.18
            du = np.minimum(np.abs(u - uc), 1 - np.abs(u - uc))
            drip = np.maximum(drip, ln * np.exp(-(du / wd) ** 2))
        edge = vz[1] + 0.025 * n + 0.012 * n3 - drip
        amt = sst(edge - 0.035, edge + 0.03, v) * (0.82 + 0.12 * n2)
        amt = np.maximum(amt, sst(edge - 0.11, edge, v) * 0.35 * np.clip(0.6 + 0.5 * n2, 0, 1))
        amt = np.where(v > vz[2] - 0.005, np.maximum(amt, 0.97), amt)
        sc = colr(0.075 + 0.03 * n2 + 0.02 * n, (1.0, 0.95, 0.9))
        col = lerp(col, sc, np.clip(amt, 0, 1)[..., None])
        return col, h * (1 - 0.5 * amt)
    chim = cached("chimney", lambda: tex_mat("st_chimney", *_tc("chimney", lambda: T_chimney(9150)), 0.93, 1.3))
    lathe(cprof, 56, [chim, M_EMBER(5.0)], "chimney", rfn=lambda j, k, a: rfz(cprof[j][1], a),
          fmi_fn=lambda j: 1 if j >= len(cprof) - 2 else 0, uv_unit=True)
    # clay collar luted over the joint between body and neck
    def Rz0(z): return prof_r(outer[1:], z)
    cz = [(1.04, -0.004), (1.05, 0.006), (1.065, 0.011), (1.08, 0.013), (1.095, 0.011), (1.11, 0.006), (1.12, -0.004)]
    cpro = [(Rz0(z) + off, z) for z, off in cz]
    lathe(cpro, 56, clay, "collar", rfn=lambda j, k, a: rfz(cpro[j][1], a) * (1 + 0.03 * noise.noise(Vector((math.cos(a) * 5, math.sin(a) * 5, j * 0.35)))), us=2.3, vs=2.3)
    # arched firing mouth (boolean)
    arch = [(-0.19, 0.09), (0.19, 0.09), (0.19, 0.29)] + [(0.19 * math.cos(math.pi * k / 10), 0.29 + 0.19 * math.sin(math.pi * k / 10)) for k in range(1, 10)] + [(-0.19, 0.29)]
    cut = prism(arch, -0.9, -0.16, soot, "mouthcut")
    _boolean_mat(body, cut)
    # coals in the mouth + hot back wall
    emb = M_EMBER(5.0)
    for k in range(18):
        x = rnd.uniform(-0.15, 0.15); y = rnd.uniform(-0.42, -0.2); s = rnd.uniform(0.025, 0.045)
        rock(s, (x, y, 0.09 + s * 0.4), (1.2, 1.0, 0.75), emb if k % 4 else M_CHAR(), seed=k + 300, sub=1, amp=0.3, rot=(0, 0, rnd.random() * 3))
    # back wall of the firebox: soot-black, lit from below by the coals (glow fades with height),
    # with hot cracks in the lining - instead of a flat bright card
    def T_firewall(seed, S=256):
        u, v = uvgrid(S)
        n = fnoise(S, 24, 24, seed); n2 = fnoise(S, 5, 5, seed + 1)
        f1, f2, _ = cellular(S, 40, seed + 2)
        crack = np.exp(-(((f2 - f1) * S) / 1.3) ** 2)
        heat = np.exp(-(v / 0.28) ** 2) * (0.75 + 0.25 * n)
        heat = np.clip(heat + crack * np.exp(-(v / 0.55) ** 2) * 0.7, 0, 1)
        base = colr(0.06 + 0.03 * n2, (1.0, 0.92, 0.85))
        col = lerp(base, colr(0.35, (1.0, 0.45, 0.15)), (heat * 0.6)[..., None])
        emi = colr(heat ** 1.5, (1.0, 0.33, 0.06))
        return col, 0.5 * n2 - crack, emi
    def mkglow():
        col, h, emi = _tc("firewall", lambda: T_firewall(9160))
        return tex_mat("st_firewall", col, h, 0.95, 1.0, emit=emi, estr=3.0)
    glow = cached("firewall", mkglow)
    mk([(-0.18, -0.17, 0.09), (0.18, -0.17, 0.09), (0.18, -0.17, 0.42), (-0.18, -0.17, 0.42)], [(0, 1, 2, 3)], glow, "glow", False,
       fuv=[((0, 0), (1, 0), (1, 1), (0, 1))])
    # stones bedded in the clay, in rough courses
    def Rz(z): return prof_r(outer[1:], z)
    zc_, ci = 0.135, 0
    while zc_ < 0.93:
        rr = Rz(zc_)
        sz = 0.1 - ci * 0.007
        n = max(7, int(2 * math.pi * rr / (sz * 2.05)))
        for k in range(n):
            a = (k + 0.5 * (ci % 2) + rnd.uniform(-0.18, 0.18)) / n * 2 * math.pi
            if zc_ < 0.6 and abs(((a + math.pi / 2 + math.pi) % (2 * math.pi)) - math.pi) < 0.6:
                continue
            s = sz * rnd.uniform(0.82, 1.15)
            zz = zc_ + rnd.uniform(-0.018, 0.018)
            rp = Rz(zz) - 0.024
            slope = math.atan2(Rz(zz - 0.05) - Rz(zz + 0.05), 0.1)
            o = rock(s, (0, 0, 0), (rnd.uniform(1.15, 1.5), rnd.uniform(0.55, 0.68), rnd.uniform(0.72, 0.92)), M_STONE((k + ci) % 2 * 2), seed=ci * 40 + k,
                     sub=2, amp=0.28, freq=1.4)
            p = Vector((math.cos(a) * rp, math.sin(a) * rp, zz))
            o.matrix_world = Matrix.Translation(p) @ Matrix.Rotation(a + math.pi / 2, 4, "Z") @ Matrix.Rotation(-slope, 4, "X") @ Matrix.Rotation(rnd.uniform(-0.3, 0.3), 4, "Y")
            o.name = "wallstone"
        zc_ += sz * 1.5
        ci += 1
    # arch stones around the mouth
    for k in range(9):
        t = k / 8
        ang = math.pi * t
        x = 0.235 * math.cos(ang); z = 0.29 + 0.235 * math.sin(ang)
        rr = Rz(z)
        y = -math.sqrt(max(rr * rr - x * x, 0.0)) + 0.01
        o = rock(0.062, (x, y, z), (0.75, 0.7, 1.15), M_STONE(k % 2 * 2), seed=500 + k, sub=2, amp=0.15)
        o.matrix_world = Matrix.Translation(Vector((x, y, z))) @ Matrix.Rotation(-ang + math.pi / 2, 4, "Y")
    for sx in (-1, 1):
        for z in (0.12, 0.21):
            x = sx * 0.245; rr = Rz(z)
            y = -math.sqrt(max(rr * rr - x * x, 0.0)) + 0.012
            rock(0.058, (x, y, z), (0.8, 0.7, 0.85), M_STONE(2 * (z > 0.15)), seed=520 + int(z * 100) + sx, sub=2, amp=0.15)
    # clay tuyere (bellows pipe) on +X
    tube([(0.45, 0.0, 0.2), (0.6, 0.0, 0.225), (0.675, 0.0, 0.238)], 0.043, M_CLAY("fired"), 10, "tuyere", rfn=lambda t, th: 1 + 0.04 * math.sin(th * 3 + t * 5), mats=[M_CLAY("fired"), soot], mfn=lambda t: 1 if t > 1 else 0)
    helix((0.62, 0.0, 0.229), (0.65, 0.0, 0.235), 0.046, 3, 0.005, M_ROPE("rope"))
    # charcoal heap (front left) and ore (front right)
    for k in range(14):
        x = -0.47 + rnd.uniform(-0.12, 0.12); y = -0.47 + rnd.uniform(-0.12, 0.12)
        d = math.hypot(x + 0.47, y + 0.47)
        s = rnd.uniform(0.03, 0.05)
        rock(s, (x, y, 0.07 + s * 0.6 + max(0.0, 0.1 - d) * 0.6), (1.4, 0.9, 0.8), M_CHAR(), seed=600 + k, sub=1, amp=0.3, rot=(rnd.random(), rnd.random(), rnd.random() * 3))
    ore = mat("st_ore", "stone", (0.42, 0.22, 0.14), 0.85, 0.2, seed=610)
    for k in range(6):
        x = 0.48 + rnd.uniform(-0.08, 0.08); y = -0.5 + rnd.uniform(-0.08, 0.08)
        s = rnd.uniform(0.035, 0.055)
        rock(s, (x, y, 0.07 + s * 0.6), (1.2, 1.0, 0.8), ore, seed=620 + k, sub=2, amp=0.3, rot=(rnd.random(), 0, rnd.random() * 3), sharp=True)
    # tongs leaning on the furnace
    st = M_IRON()
    for sgn in (-1, 1):
        tube([(0.33 + sgn * 0.02, -0.62, 0.07), (0.3 + sgn * 0.008, -0.5, 0.45), (0.29 + sgn * 0.012, -0.47, 0.56), (0.29 + sgn * 0.03, -0.455, 0.6)], 0.007, st, 6, "tong")
    tube([(0.27, -0.49, 0.5), (0.33, -0.49, 0.5)], 0.01, st, 6, "rivet")
    finish("smelter")

def crspline(pts, sub=5):
    """Catmull-Rom resample of a control polyline (keeps the end points) - for bent tubing and wire."""
    P = [Vector(p) for p in pts]
    P = [P[0] * 2 - P[1]] + P + [P[-1] * 2 - P[-2]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for j in range(sub):
            t = j / sub; t2 = t * t; t3 = t2 * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(P[-2])
    return out

def m_desalinator():
    """Pot still: sooty steel pot (lid sealed with clay) on three stones over embers, copper line
    looping down into a coil in a seawater bucket, spout dripping into a tin cup; on a plank base."""
    begin(101); rnd = random.Random(101)
    for i, y in enumerate((-0.2, 0.0, 0.2)):
        bx((0.9 + rnd.uniform(-0.01, 0.0), 0.196, 0.035), (rnd.uniform(-0.004, 0.004), y, 0.0375), m=M_PLANK(0), bev=0.004, grain=0)
    for x in (-0.33, 0.33):
        bx((0.06, 0.58, 0.02), (x, 0, 0.01), m=M_DARKWOOD(), bev=0.004)
    for x in (-0.33, 0.33):
        for y in (-0.2, 0.0, 0.2):
            pnail((x, y, 0.055), (0, 0, 1), r=0.005)
    cx, cy = -0.2, 0.02
    bx((0.42, 0.42, 0.024), (cx, cy, 0.067), (0, 0, 0.06), m=M_STONE(0), bev=0.01, jit=0.005)
    for k in range(3):
        a = k / 3 * 2 * math.pi + 0.3
        rock(0.055, (cx + math.cos(a) * 0.15, cy + math.sin(a) * 0.15, 0.115), (1.1, 1.0, 0.85), M_STONE(0), seed=k + 11, sub=2, flat=-0.6, rot=(0, 0, a))
    for k in range(4):
        a = k / 4 * 2 * math.pi + 0.7
        p0 = Vector((cx + math.cos(a) * 0.22, cy + math.sin(a) * 0.22, 0.1)); p1 = Vector((cx + math.cos(a) * 0.03, cy + math.sin(a) * 0.03, 0.095))
        branch(p0, p1, 0.016, 0.012, M_BARK(0), seed=k + 20, n=6, segs=3, bend=0.005, mats=[M_BARK(0), M_CHAR()], mfn=lambda t: 0 if 0 <= t < 0.45 else 1)
    for k in range(9):
        a = rnd.random() * 6.28; rr = rnd.random() * 0.08
        rock(0.016, (cx + math.cos(a) * rr, cy + math.sin(a) * rr, 0.088), (1.2, 1, 0.7), M_EMBER(3.0), seed=k + 30, sub=1, amp=0.3)
    # boiler pot
    pot = M_PAINT("potsteel", (0.46, 0.46, 0.45), rust=0.35, chip=0.0, metal=0.6, rough=0.5)
    pprof = [(0.0, 0.155), (0.16, 0.155), (0.182, 0.165), (0.19, 0.185), (0.19, 0.44), (0.198, 0.455), (0.2, 0.462)]
    o = lathe(pprof, 32, [pot, M_SOOT()], "pot", fmi_fn=lambda j: 1 if j < 3 else 0, us=2, vs=2)
    o.location = (cx, cy, 0)
    o = lathe([(0.203, 0.455), (0.203, 0.47), (0.19, 0.478), (0.1, 0.49), (0.03, 0.494), (0.0, 0.495)], 32, pot, "lid", us=2, vs=2)
    o.location = (cx, cy, 0)
    o = lathe([(0.197, 0.445), (0.212, 0.448), (0.216, 0.462), (0.21, 0.474), (0.195, 0.478)], 32, M_CLAY("mud"), "seal", us=3, vs=3, rfn=lambda j, k, a: 1 + 0.02 * math.sin(a * 7 + j))
    o.location = (cx, cy, 0)
    for sx in (-1, 1):
        bx((0.012, 0.03, 0.03), (cx + sx * 0.195, cy, 0.43), m=pot, bev=0.003)
    bail = [(cx - 0.2, cy, 0.43)] + [(cx - math.cos(a) * 0.215, cy - math.sin(a) * 0.23, 0.32 + 0.1 * math.cos(a) ** 2)
                                     for a in [math.pi * (0.06 + 0.88 * i / 10) for i in range(11)]] + [(cx + 0.2, cy, 0.43)]
    tube(crspline(bail, 2), 0.004, M_STEEL(), 6, "bail")
    # condenser bucket on a wooden block
    bx((0.27, 0.27, 0.075), (0.22, 0.07, 0.0925), (0, 0, 0.1), m=M_DARKWOOD(), bev=0.008)
    bk = M_STEEL()
    bprof = [(0.0, 0.13), (0.12, 0.13), (0.125, 0.14), (0.14, 0.4), (0.15, 0.405), (0.15, 0.415), (0.138, 0.415), (0.128, 0.16), (0.0, 0.16)]
    o = lathe(bprof, 32, bk, "bucket", us=2, vs=2); o.location = (0.22, 0.07, 0)
    o = pal(lathe([(0.136, 0.37), (0.0, 0.37)], 32, M_PAL(), "water"), "sea"); o.location = (0.22, 0.07, 0)
    for sx in (-1, 1):
        bx((0.01, 0.025, 0.03), (0.22 + sx * 0.146, 0.07, 0.385), m=bk, bev=0.003)
    tube(crspline([(0.22 - 0.148, 0.07, 0.39), (0.22 - 0.12, 0.07 + 0.08, 0.5), (0.22, 0.07 + 0.11, 0.54), (0.22 + 0.12, 0.07 + 0.08, 0.5), (0.22 + 0.148, 0.07, 0.39)], 5),
         0.0035, M_STEEL(), 6, "bucket_bail")
    # copper line: lid -> up -> over -> down into bucket -> coil -> out near the bottom -> spout
    cu = M_COPPER()
    bxc, byc = 0.22, 0.07
    pts = crspline([(cx, cy, 0.48), (cx, cy, 0.62), (cx + 0.02, cy, 0.68), (cx + 0.08, cy + 0.01, 0.71), (0.0, 0.04, 0.72), (0.12, 0.06, 0.7),
                    (bxc - 0.02, byc, 0.64), (bxc - 0.06, byc, 0.5), (bxc - 0.085, byc, 0.43)], 5)[:-1]
    for i in range(1, 49):
        t = i / 48
        th = math.pi + t * 3.0 * 2 * math.pi
        pts.append((bxc + math.cos(th) * 0.085, byc + math.sin(th) * 0.085, 0.43 - t * 0.22))
    pts += [(bxc + 0.0, byc - 0.1, 0.205), (bxc, byc - 0.16, 0.2), (bxc, byc - 0.21, 0.19), (bxc, byc - 0.225, 0.17)]
    tube(pts, 0.011, cu, 8, "copper", caps=True)
    o = lathe([(0.0, 0.0), (0.016, 0.0), (0.016, 0.02), (0.0, 0.02)], 10, M_CLAY("mud"), "gland")
    o.location = (bxc, byc - 0.135, 0.196); o.rotation_euler = (math.pi / 2, 0, 0)
    # tin cup under the spout
    tin = M_STEEL()
    o = lathe([(0.0, 0.055), (0.042, 0.055), (0.046, 0.06), (0.048, 0.15), (0.051, 0.153), (0.045, 0.153), (0.043, 0.065), (0.0, 0.065)], 20, tin, "cup")
    o.location = (bxc, byc - 0.235, 0)
    tube([(bxc + 0.048, byc - 0.235, 0.135), (bxc + 0.078, byc - 0.235, 0.13), (bxc + 0.08, byc - 0.235, 0.09), (bxc + 0.048, byc - 0.235, 0.08)], 0.004, tin, 5, "cuphandle")
    o = pal(lathe([(0.043, 0.12), (0.0, 0.12)], 20, M_PAL(), "cupwater"), "fresh"); o.location = (bxc, byc - 0.235, 0)
    pal(rock(0.006, (bxc, byc - 0.232, 0.162), (0.8, 0.8, 1.4), M_PAL(), seed=1, sub=1, amp=0.0), "fresh")
    # spare firewood
    for k in range(3):
        y = -0.22 + k * 0.025
        branch((-0.42, y, 0.07 + (k == 1) * 0.02), (-0.05, y + rnd.uniform(-0.02, 0.02), 0.07 + (k == 1) * 0.02), 0.018, 0.015, M_BARK(0), seed=40 + k, n=6, segs=3, bend=0.008, mats=[M_BARK(0), M_ENDGRAIN()], mfn=lambda t: 1 if (t < 0 or t > 1) else 0)
    finish("desalinator")

def T_pot(seed, vs_soot, vs_dec, vs_rim, S=TS):
    """Unique painted pot texture: u = around, v = profile (0 bottom centre -> 1 inside)."""
    u, v = uvgrid(S)
    n = fnoise(S, 80, 40, seed); n2 = fnoise(S, 4, 4, seed + 1); n3 = fnoise(S, 30, 10, seed + 2)
    burn = fnoise(S, 6, 2, seed + 6)                       # fine burnished smear marks around the pot
    val = 0.88 + 0.05 * n + 0.025 * n2 + 0.02 * burn
    col = colr(val, (0.66, 0.39, 0.23))
    # open-firing clouds: soft grey-brown blushes, not blotches
    cloud = np.clip(fnoise(S, 140, 70, seed + 3) * 0.5 - 0.1, 0, 1)
    col = lerp(col, colr(val, (0.42, 0.30, 0.22)), cloud[..., None] * 0.45)
    # soot: solid black on the base, fading up the belly in flame-licked tongues
    tongues = np.abs(np.sin((u * 7.0 + 0.15 * fnoise(S, 60, 60, seed + 7)) * math.pi)) ** 1.5
    edge = vs_soot + 0.07 * tongues + 0.02 * n3 + 0.015 * n
    soot = sst(edge + 0.05, edge - 0.05, v)
    soot = np.maximum(soot, sst(edge + 0.14, edge - 0.02, v) * 0.35 * np.clip(0.5 + 0.5 * n, 0, 1))
    sootc = colr(0.075 + 0.03 * n2 + 0.03 * np.clip(n, 0, 1), (1, 0.93, 0.86))
    col = lerp(col, sootc, soot[..., None])
    # incised band: two lines + zigzag
    d0 = np.abs(v - vs_dec); d1 = np.abs(v - (vs_dec + 0.035))
    lines = np.exp(-(d0 * S / 1.2) ** 2) + np.exp(-(d1 * S / 1.2) ** 2)
    zz = vs_dec + 0.0175 + 0.013 * (2 * np.abs((u * 24) % 1.0 - 0.5) * 2 - 1)
    zig = np.exp(-((v - zz) * S / 1.3) ** 2) * (np.abs(v - vs_dec - 0.0175) < 0.016)
    inc = np.clip(lines + zig, 0, 1)
    col = col * (1 - 0.5 * inc[..., None])
    inside = sst(vs_rim - 0.01, vs_rim + 0.02, v)
    col = lerp(col, colr(0.6 + 0.1 * n, (0.35, 0.2, 0.12)), inside[..., None])
    h = 0.12 * n2 + 0.25 * n3 + 0.15 * burn - 1.5 * inc
    return col, h

def T_stew(seed, S=TS):
    rng = np.random.default_rng(seed)
    n = fnoise(S, 20, 20, seed); n2 = fnoise(S, 4, 4, seed + 1)
    col = colr(0.85 + 0.1 * n + 0.05 * n2, (0.42, 0.24, 0.1))
    fat = np.clip(fnoise(S, 5, 5, seed + 2) - 1.6, 0, 1)
    col = lerp(col, colr(1.0, (0.75, 0.55, 0.25)), np.clip(fat * 3, 0, 1)[..., None] * 0.7)
    gr = np.clip(fnoise(S, 3, 6, seed + 3) - 2.0, 0, 1)
    col = lerp(col, colr(1.0, (0.2, 0.35, 0.1)), np.clip(gr * 3, 0, 1)[..., None])
    return col, 0.5 * n + 0.5 * n2

def facet(o, seed=0, n=6, depth=0.15, top=None):
    """Knock flat fracture facets into a rock: vertices beyond random planes are pushed onto them,
    giving the broken, angular faces of real fieldstone. Flat facet faces are shaded flat."""
    rnd = random.Random(seed)
    me = o.data
    cs = [v.co.copy() for v in me.vertices]
    ctr = sum(cs, Vector()) / len(cs)
    planes = []
    for i in range(n):
        d = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.2, 1.0))).normalized()
        ext = max((c - ctr).dot(d) for c in cs)
        planes.append((d, ext * (1.0 - depth * rnd.uniform(0.6, 1.2))))
    if top is not None:
        ext = max((c - ctr).z for c in cs)
        planes.append((Vector((0, 0, 1)), ext * (1.0 - top)))
    on = [False] * len(cs)
    for i, c in enumerate(cs):
        p = c.copy()
        for d, off in planes:
            dist = (p - ctr).dot(d) - off
            if dist > 0:
                p -= d * dist; on[i] = True
        me.vertices[i].co = p
    for poly in me.polygons:
        poly.use_smooth = not all(on[vi] for vi in poly.vertices)
    me.update()
    return o

def m_clay_pot():
    """Round-bellied earthenware cooking pot with incised shoulder band and sooted base, on three
    hearth stones over ash and charred sticks; stew with chunks and a carved spoon resting on the rim."""
    begin(131); rnd = random.Random(131)
    for k in range(3):
        a = k / 3 * 2 * math.pi
        o = rock(0.13, (math.cos(a) * 0.28, math.sin(a) * 0.28, 0.085), (1.05, 0.9, 0.85), M_STONE(k % 2 * 2), seed=k + 4, sub=3, amp=0.2, freq=1.1, flat=-0.62, rot=(0, 0, a + 0.3 * (k - 1)))
        facet(o, seed=k + 4, n=7, depth=0.3, top=0.22)
    lathe([(0.0, 0.0), (0.24, 0.0), (0.22, 0.012), (0.12, 0.022), (0.0, 0.026)], 24, M_ASH(), "ash", rfn=lambda j, k, a: 1 + 0.1 * math.sin(a * 5 + 1), us=2, vs=2)
    for k in range(4):
        a = k / 4 * 2 * math.pi + 1.0
        branch((math.cos(a) * 0.3, math.sin(a) * 0.3, 0.03), (math.cos(a) * 0.04, math.sin(a) * 0.04, 0.05), 0.018, 0.013, M_BARK(0), seed=k + 10, n=6, segs=3, bend=0.008,
               mats=[M_BARK(0), M_CHAR()], mfn=lambda t: 0 if 0 <= t < 0.4 else 1)
    for k in range(8):
        a = rnd.random() * 6.28; rr = rnd.random() * 0.1
        rock(0.016, (math.cos(a) * rr, math.sin(a) * rr, 0.035), (1.2, 1, 0.7), M_EMBER(1.5), seed=k + 20, sub=1, amp=0.3)
    prof = [(0.0, 0.172), (0.08, 0.174), (0.15, 0.19), (0.21, 0.225), (0.26, 0.28), (0.29, 0.35), (0.30, 0.42), (0.29, 0.49),
            (0.265, 0.55), (0.23, 0.6), (0.205, 0.635), (0.198, 0.66), (0.21, 0.688), (0.236, 0.71), (0.243, 0.72),
            (0.236, 0.728), (0.22, 0.724), (0.196, 0.705), (0.18, 0.672), (0.186, 0.645), (0.198, 0.625), (0.0, 0.625)]
    Ls = [0.0]
    for j in range(1, len(prof)):
        Ls.append(Ls[-1] + math.hypot(prof[j][0] - prof[j - 1][0], prof[j][1] - prof[j - 1][1]))
    tot = Ls[-1]
    def vat(j): return Ls[j] / tot
    vs_soot, vs_dec, vs_rim = vat(5), vat(8) + 0.005, vat(15)
    def mkpot():
        rgb, h = _tc("pot", lambda: T_pot(5800, vs_soot, vs_dec, vs_rim))
        return tex_mat("st_pot", rgb, h, 0.72, 0.8)
    potm = cached("pot", mkpot)
    stew = cached("stew", lambda: tex_mat("st_stew", *_tc("stew", lambda: T_stew(5810)), rough=0.25, bump=0.6))
    lathe(prof, 40, [potm, stew], "pot", uv_unit=True, fmi_fn=lambda j: 1 if j == len(prof) - 2 else 0,
          rfn=lambda j, k, a: 1 + 0.008 * math.sin(a * 3 + 0.5) + 0.004 * math.sin(a * 7))
    # stew chunks
    cols = ["meat", "carrot", "greens", "potato"]
    for k in range(9):
        a = rnd.random() * 6.28; rr = math.sqrt(rnd.random()) * 0.15
        pal(rock(rnd.uniform(0.014, 0.022), (math.cos(a) * rr, math.sin(a) * rr, 0.626), (1.3, 1, 0.6), M_PAL(), seed=k + 40, sub=1, amp=0.25), cols[k % 4])
    # carved wooden spoon resting across the rim
    sw = M_PLANK(2)
    h0 = Vector((-0.02, 0.04, 0.64)); h1 = Vector((-0.2, 0.15, 0.735)); h2 = Vector((-0.33, 0.235, 0.76))
    tube([h0, h1, h2], lambda t: 0.009 + 0.004 * t, sw, 7, "spoonhandle")
    o = rock(0.035, (0.03, 0.01, 0.63), (1.3, 0.9, 0.35), sw, seed=50, sub=2, amp=0.02)
    finish("clay_pot", (0, 0, 0))

def T_meat(seed, S=TS, base=(0.36, 0.12, 0.07)):
    n = fnoise(S, 40, 8, seed); n2 = fnoise(S, 3, 3, seed + 1)
    fib = fnoise(S, 30, 1.5, seed + 2)
    val = 0.85 + 0.12 * n + 0.06 * n2 + 0.06 * fib
    col = colr(val, base)
    fat = np.clip(fnoise(S, 60, 4, seed + 3) - 1.1, 0, 1)
    col = lerp(col, colr(val, (0.62, 0.45, 0.32)), np.clip(fat * 2, 0, 1)[..., None])
    return col, 0.5 * fib + 0.4 * n2 + 0.3 * n

def T_fishskin(seed, S=TS):
    u, v = uvgrid(S)
    n = fnoise(S, 30, 30, seed); n2 = fnoise(S, 3, 3, seed + 1)
    sc = (np.sin(u * S * 0.35 + np.sin(v * S * 0.35) * 1.5) * 0.5 + 0.5) * (np.sin(v * S * 0.35) * 0.5 + 0.5)
    back = np.exp(-((v - 0.75) / 0.13) ** 2)
    belly = np.exp(-((v - 0.25) / 0.12) ** 2)
    col = colr(0.85 + 0.06 * n + 0.06 * sc, (0.66, 0.62, 0.50))
    col = lerp(col, colr(0.75 + 0.1 * n, (0.22, 0.24, 0.2)), back[..., None])
    col = lerp(col, colr(0.95, (0.82, 0.76, 0.6)), belly[..., None] * 0.6)
    return col, 0.4 * sc + 0.3 * n2

def m_drying_rack():
    """Two lashed A-frames of branches carrying a ridge pole and two side rails; strips of jerky and
    whole fish hang on twine to dry."""
    begin(121); rnd = random.Random(121)
    bmats = [M_BARK(0), M_ENDGRAIN()]
    capm = lambda t: 1 if (t < 0 or t > 1) else 0
    rope = M_ROPE("rope"); twine = M_ROPE("twine")
    for sx in (-1, 1):
        x = sx * 0.8
        top = Vector((x, 0, 1.4))
        for sy in (-1, 1):
            F = Vector((x + sx * 0.03, sy * 0.5, 0))
            T = top + (top - F) * 0.11
            branch(F + Vector((sy * 0.012, 0, 0)), T + Vector((sy * 0.012, 0, 0)), 0.036, 0.026, bmats[0], seed=int(sx * 10 + sy), n=8, segs=7, bend=0.02, knots=0.08, mats=bmats, mfn=capm)
        helix((x - 0.045, 0, 1.4), (x + 0.045, 0, 1.4), 0.042, 5, 0.006, rope, rjit=0.25)
        for sy in (-1, 1):
            y = sy * 0.5 * (1 - 0.97 / 1.4)
            helix((x - 0.03, y, 0.97), (x + 0.03, y, 0.97), 0.033, 3, 0.0055, rope, rjit=0.15)
    branch((-0.9, 0.0, 1.462), (0.9, 0.0, 1.462), 0.032, 0.027, M_BARK(1), seed=5, n=9, segs=8, bend=0.02, knots=0.06, mats=[M_BARK(1), M_ENDGRAIN()], mfn=capm)
    for sy in (-1, 1):
        y = sy * 0.5 * (1 - 0.97 / 1.4)
        branch((-0.87, y, 0.97 + 0.0), (0.87, y, 0.97), 0.022, 0.019, M_BARK(0), seed=8 + sy, n=7, segs=6, bend=0.015, mats=[M_BARK(0), M_ENDGRAIN()], mfn=capm)
    # jerky strips on the ridge pole
    meat = cached("meat", lambda: tex_mat("st_meat", *_tc("meat", lambda: T_meat(5900)), rough=0.45, bump=1.4))
    for k, x in enumerate((-0.62, -0.42, -0.22, 0.2, 0.4, 0.6)):
        x += rnd.uniform(-0.03, 0.03)
        L = rnd.uniform(0.24, 0.32); W = rnd.uniform(0.045, 0.06)
        z0 = 1.40
        tube([(x, -0.03, 1.462), (x, -0.036, z0 + 0.02), (x, 0.0, z0), (x, 0.036, z0 + 0.02), (x, 0.03, 1.462)], 0.0025, twine, 4, "loop", caps=False)
        tw = rnd.uniform(-0.6, 0.6); ph = rnd.random() * 6
        def fn(t, s, x=x, L=L, W=W, z0=z0, tw=tw, ph=ph):
            ww = W * (0.7 + 0.3 * math.sin(t * 3 + ph)) * (1 - 0.3 * t)
            ang = tw * t
            return Vector((x + math.cos(ang) * s * ww + 0.012 * math.sin(t * 7 + ph), math.sin(ang) * s * ww + 0.01 * math.sin(t * 5 + ph), z0 - t * L))
        blade(fn, 8, 2, meat, "jerky", thick=0.007)
    # fish hung by the tail from the side rails
    skin = cached("fish", lambda: tex_mat("st_fishskin", *_tc("fish", lambda: T_fishskin(5910)), rough=0.4, bump=0.8))
    eye = M_PAL()
    for (x, sy) in ((-0.45, -1), (0.1, -1), (-0.15, 1), (0.45, 1)):
        y = sy * 0.5 * (1 - 0.97 / 1.4)
        x += rnd.uniform(-0.03, 0.03)
        L = rnd.uniform(0.3, 0.36)
        ztail = 0.92
        tube([(x, y - 0.02, 0.97), (x, y - 0.03, 0.945), (x, y, ztail + 0.005), (x, y + 0.03, 0.945), (x, y + 0.02, 0.97)], 0.0025, twine, 4, "loop", caps=False)
        rings = []
        for i in range(10):
            t = i / 9
            body = math.sin(math.pi * min(1.0, 0.04 + t * 0.92)) ** 0.7
            hgt = (0.008 + 0.048 * body * (0.55 + 0.45 * min(1.0, t * 1.6))) * L / 0.33
            if t > 0.86:
                hgt *= 1.0 - (t - 0.86) * 2.2
            th = hgt * 0.38
            rings.append((ztail - 0.035 - t * (L - 0.035), th, hgt))
        vsx, fsx = [], []
        n = 10
        for (z, rx, ry) in rings:
            for k in range(n):
                a = 2 * math.pi * k / n
                vsx.append((x + math.cos(a) * rx, y + math.sin(a) * ry, z))
        for j in range(len(rings) - 1):
            for k in range(n):
                k2 = (k + 1) % n
                fsx.append((j * n + k, (j + 1) * n + k, (j + 1) * n + k2, j * n + k2))
        vsx.append((x, y, rings[0][0] + 0.004)); vsx.append((x, y, rings[-1][0] - 0.012))
        a0, a1 = len(vsx) - 2, len(vsx) - 1
        for k in range(n):
            fsx.append((a0, j * 0 + (k + 1) % n, k)); fsx.append((a1, (len(rings) - 1) * n + k, (len(rings) - 1) * n + (k + 1) % n))
        fuv = []
        for f in fsx:
            fuv.append(tuple(((vsx[i][2] - ztail) * 3.0, (math.atan2(vsx[i][1] - y, vsx[i][0] - x) / math.pi * 0.5 + 0.5)) for i in f))
        o = mk(vsx, fsx, skin, "fish", True, fuv=fuv)
        recalc_normals(o)
        # tail fin (forked) at the top
        def tf(t, s, x=x, y=y, ztail=ztail):
            spread = 0.045 * t
            fork = 0.02 * t * (1 - abs(s))
            return Vector((x, y + s * spread, ztail - 0.035 + t * 0.06 - fork))
        blade(tf, 3, 2, skin, "tail", thick=0.003)
        zd0, zd1 = rings[2][0], rings[6][0]
        def dors(t, s, x=x, y=y, zd0=zd0, zd1=zd1, rings=rings):
            z = zd0 + (zd1 - zd0) * t
            hh = rings[2 + int(t * 4)][2]
            ext = 0.035 * math.sin(math.pi * t) ** 0.7 * (1 - 0.6 * t)
            return Vector((x, y + hh * 0.92 + ext * (s + 1) / 2, z - ext * (s + 1) / 2 * 0.6))
        blade(dors, 4, 1, skin, "dorsal", thick=0.002)
        for sxe in (-1, 1):
            zp = rings[7][0]
            def pec(t, s, sxe=sxe, zp=zp, x=x, y=y, rings=rings):
                return Vector((x + sxe * (rings[7][1] + 0.02 * t), y - rings[7][2] * 0.4 + 0.012 * s, zp + 0.035 * t))
            blade(pec, 2, 1, skin, "pec", thick=0.002)
            pal(rock(0.0065, (x + sxe * rings[-2][1] * 0.85, y + rings[-2][2] * 0.25, rings[-2][0] + 0.004), (1, 1, 1), eye, seed=1, sub=1, amp=0.0), "black")
    finish("drying_rack", (0, 0, 0))

def T_paper(seed, S=TS, lines=True, scrib=True, mapdraw=False):
    rng = np.random.default_rng(seed)
    u, v = uvgrid(S)
    n = fnoise(S, 60, 60, seed); n2 = fnoise(S, 3, 3, seed + 1)
    val = 0.9 + 0.04 * n + 0.02 * n2
    col = colr(val, (0.88, 0.83, 0.70))
    st = np.clip(fnoise(S, 70, 70, seed + 2) - 1.0, 0, 1)
    col = lerp(col, colr(val, (0.66, 0.55, 0.38)), st[..., None] * 0.6)
    ink = np.zeros((S, S), np.float32)
    if lines:
        ink += 0.25 * np.exp(-((((v * 24) % 1.0) - 0.5) * S / 24 / 0.7) ** 2)
    if scrib:
        row = np.floor(v * 24); fr = (v * 24) % 1.0
        word = (fnoise(S, 9, 400, seed + 3) > 0.15) * (fnoise(S, 1.5, 1.5, seed + 4) > 0.3)
        wav = np.abs(fr - 0.45 - 0.08 * np.sin(u * S * 0.9 + row * 3)) < 0.06
        ink += 0.8 * word * wav * (u > 0.08) * (u < 0.92)
    if mapdraw:
        land = fnoise(S, 90, 90, seed + 5) + 1.2 * np.exp(-(((u - 0.5) ** 2 + (v - 0.5) ** 2) / 0.04))
        coast = np.exp(-((land - 1.0) / 0.05) ** 2)
        ink = 0.9 * coast + 0.15 * (land > 1.0) + 0.2 * np.exp(-((((u * 8) % 1.0) - 0.5) * S / 8 / 0.6) ** 2) * 0.5
        ink += 0.8 * (np.abs(u - 0.68) < 0.004) * (np.abs(v - 0.4) < 0.03) + 0.8 * (np.abs(v - 0.4) < 0.004) * (np.abs(u - 0.68) < 0.03)
    ink = np.clip(ink, 0, 1)
    col = lerp(col, colr(1.0, (0.12, 0.1, 0.12)), ink[..., None] * 0.85)
    return col, 0.4 * n2 - 0.4 * ink

def m_research_table():
    """Workbench of debarked poles and thick salvaged planks, rope-lashed, lower shelf; on top an
    open journal, a hand-drawn map under a stone, ink pot and quill, magnifier, compass, shells."""
    begin(111); rnd = random.Random(111)
    dw, endg = M_DRIFT(0), M_ENDGRAIN()
    capm = lambda t: 1 if (t < 0 or t > 1) else 0
    rope = M_ROPE("rope")
    for sx in (-1, 1):
        for sy in (-1, 1):
            branch((sx * 0.62, sy * 0.32, 0.0), (sx * 0.615, sy * 0.318, 0.81), 0.04, 0.036, M_DRIFT(0), seed=sx * 5 + sy, n=9, segs=5, bend=0.01, knots=0.07, mats=[M_DRIFT(0), endg], mfn=capm)
    for sy in (-1, 1):
        branch((-0.69, sy * 0.32, 0.783), (0.69, sy * 0.32, 0.783), 0.03, 0.028, M_DRIFT(0), seed=20 + sy, n=8, segs=6, bend=0.01, mats=[M_DRIFT(0), endg], mfn=capm)
        branch((-0.67, sy * 0.36, 0.22), (0.67, sy * 0.36, 0.22), 0.026, 0.024, M_DRIFT(0), seed=24 + sy, n=8, segs=6, bend=0.012, mats=[M_DRIFT(0), endg], mfn=capm)
        for sx in (-1, 1):
            helix((sx * 0.62 - 0.035, sy * 0.32, 0.783), (sx * 0.62 + 0.035, sy * 0.32, 0.783), 0.037, 3.5, 0.005, rope, rjit=0.15)
            helix((sx * 0.62 - 0.03, sy * 0.36, 0.22), (sx * 0.62 + 0.03, sy * 0.36, 0.22), 0.032, 3, 0.005, rope, rjit=0.15)
    for sx in (-1, 1):
        branch((sx * 0.655, -0.38, 0.745), (sx * 0.655, 0.38, 0.745), 0.026, 0.024, M_DRIFT(0), seed=30 + sx, n=8, segs=5, bend=0.008, mats=[M_DRIFT(0), endg], mfn=capm)
    # shelf slats across the low rails
    for i in range(6):
        x = -0.5 + i * 0.2 + rnd.uniform(-0.01, 0.01)
        bx((0.15, 0.82, 0.022), (x, 0, 0.257), (0, 0, rnd.uniform(-0.03, 0.03)), m=M_PLANK(i % 2), bev=0.004, grain=1)
    # thick top planks
    for i in range(4):
        y = -0.3 + i * 0.2
        bx((1.4 + rnd.uniform(-0.02, 0.0), 0.196, 0.05), (rnd.uniform(-0.006, 0.006), y, 0.838), (0, 0, rnd.uniform(-0.004, 0.004)), m=M_PLANK(i % 2), bev=0.006, grain=0)
    for i in range(4):
        for sx in (-1, 1):
            pnail((sx * 0.6, -0.3 + i * 0.2, 0.863), (0, 0, 1), r=0.006)
    z0 = 0.863
    paper = cached("paper", lambda: tex_mat("st_paper", *_tc("paper", lambda: T_paper(6000)), rough=0.85, bump=0.6))
    mapm = cached("map", lambda: tex_mat("st_mapsheet", *_tc("map", lambda: T_paper(6010, lines=False, scrib=False, mapdraw=True)), rough=0.85, bump=0.6))
    leather = mat("st_leather", "cloth", (0.33, 0.19, 0.11), 0.6, seed=6020)
    # open journal
    jx, jy, ja = -0.26, 0.02, 0.18
    J = Matrix.Translation((jx, jy, z0)) @ Matrix.Rotation(ja, 4, "Z")
    o = bx((0.37, 0.25, 0.006), (0, 0, 0.003), m=leather, bev=0.002); o.matrix_world = J @ o.matrix_world
    for sx in (-1, 1):
        def pg(t, s, sx=sx):
            x = sx * (0.004 + t * 0.168)
            return Vector((x, s * 0.115, 0.006 + 0.016 * math.sin(math.pi * min(1.0, t * 1.15)) ** 0.6 + 0.004))
        o = blade(pg, 6, 2, paper, "page", thick=0.012)
        o.matrix_world = J
        me = o.data
        uvl = me.uv_layers.active.data
        for p in me.polygons:
            for li in p.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co
                uvl[li].uv = (co.x * 2.6 + 0.5, co.y * 2.6 + 0.5)
    o = tube([(0, -0.118, 0.008), (0, 0.118, 0.008)], 0.007, leather, 6, "spine"); o.matrix_world = J
    # map sheet under a stone, slightly curled
    mx_, my_, ma = 0.16, 0.12, -0.35
    Mm = Matrix.Translation((mx_, my_, z0 + 0.001)) @ Matrix.Rotation(ma, 4, "Z")
    def mp(t, s):
        x = -0.16 + t * 0.32
        curl = 0.025 * max(0.0, t - 0.8) ** 2 * 25 + 0.015 * max(0.0, 0.15 - t) ** 2 * 44
        return Vector((x, s * 0.12, 0.001 + curl))
    o = blade(mp, 10, 2, mapm, "map", thick=0.0015); o.matrix_world = Mm
    rock(0.04, (mx_ + 0.02, my_ - 0.03, z0 + 0.018), (1.3, 1.0, 0.6), M_STONE(0), seed=77, sub=2)
    # ink pot + quill
    o = pal(lathe([(0.0, 0.0), (0.03, 0.0), (0.034, 0.03), (0.028, 0.05), (0.014, 0.058), (0.014, 0.068), (0.0, 0.068)], 14, M_PAL(), "inkpot"), "ink")
    o.location = (-0.55, -0.26, z0)
    quill = M_PAL()
    q0 = Vector((-0.55, -0.26, z0 + 0.03)); q1 = Vector((-0.5, -0.31, z0 + 0.24))
    pal(tube([q0, q1], lambda t: 0.003 * (1 - 0.6 * t), quill, 5, "shaft"), "quill")
    dq = (q1 - q0).normalized(); sq = Vector((0.7, 0.7, 0)).normalized()
    def vane(t, s):
        tt = 0.3 + 0.7 * t
        w = 0.018 * math.sin(math.pi * min(1.0, t * 1.05 + 0.02)) ** 0.6 * (1.0 if s > 0 else 0.6)
        return q0 + dq * ((q1 - q0).length * tt) + sq * (s * w) + Vector((0, 0, -0.004 * s * s))
    pal(blade(vane, 6, 2, quill, "vane"), "quill")
    # magnifying glass
    br = M_BRASS(0.25)
    mgx, mgy = 0.36, -0.2
    o = torus(0.045, 0.006, (mgx, mgy, z0 + 0.008), (0, 0, 0), br, "ring", 24, 6)
    o = pal(lathe([(0.0, 0.0), (0.042, 0.0), (0.042, 0.004), (0.0, 0.006)], 20, M_PAL(), "lens"), "lens"); o.location = (mgx, mgy, z0 + 0.006)
    tube([(mgx + 0.05, mgy - 0.02, z0 + 0.008), (mgx + 0.07, mgy - 0.028, z0 + 0.008)], 0.006, br, 8, "ferrule")
    pal(tube([(mgx + 0.07, mgy - 0.028, z0 + 0.008), (mgx + 0.16, mgy - 0.065, z0 + 0.01)], lambda t: 0.009 - 0.002 * t, M_PAL(), 8, "mghandle"), "dark")
    # brass compass
    o = lathe([(0.0, 0.0), (0.04, 0.0), (0.043, 0.004), (0.043, 0.016), (0.036, 0.018), (0.034, 0.018)], 20, br, "compass")
    o.location = (0.06, -0.24, z0)
    o = pal(lathe([(0.0345, 0.0172), (0.0, 0.0172)], 20, M_PAL(), "dial"), "cream"); o.location = (0.06, -0.24, z0)
    pal(bx((0.06, 0.004, 0.002), (0.06, -0.24, z0 + 0.0185), (0, 0, 0.6), m=M_PAL(), bev=0), "red")
    # spiral shell specimens
    shellm = mat("st_conch", "stone", (0.86, 0.76, 0.62), 0.5, seed=6030)
    for (sx_, sy_, rot) in ((0.55, 0.18, 0.4), (0.44, 0.27, 2.2)):
        pts = []
        for i in range(40):
            t = i / 39
            th = t * 3.2 * 2 * math.pi
            r = 0.028 * (1 - t) + 0.002
            pts.append((r * math.cos(th), r * math.sin(th), t * 0.07))
        o = tube(pts, lambda t: 0.017 * (1 - t) + 0.002, shellm, 8, "shell")
        o.matrix_world = Matrix.Translation((sx_, sy_, z0 + 0.018)) @ Matrix.Rotation(rot, 4, "Z") @ Matrix.Rotation(math.pi / 2 - 0.2, 4, "Y")
    # shelf: rope coil and a small crate
    pts = []
    for i in range(161):
        t = i / 160; th = t * 5 * 2 * math.pi
        r = 0.09 - 0.012 * (i // 32 % 2)
        pts.append((-0.35 + math.cos(th) * r, 0.05 + math.sin(th) * r, 0.288 + 0.016 * t * 2))
    tube(pts, 0.012, rope, 6, "coil")
    bx((0.28, 0.24, 0.18), (0.3, 0.02, 0.358), (0, 0, 0.1), m=M_PLANK(1), bev=0.008)
    finish("research_table")


# ---------------------------------------------------------------- palette material for small bits
PAL = {"iron": (0.16, 0.15, 0.14), "ink": (0.06, 0.08, 0.11), "quill": (0.92, 0.9, 0.85), "red": (0.55, 0.08, 0.05),
       "cream": (0.85, 0.82, 0.72), "lens": (0.55, 0.65, 0.68), "black": (0.03, 0.03, 0.03), "cork": (0.45, 0.33, 0.2),
       "tom_red": (0.72, 0.07, 0.04), "tom_orange": (0.85, 0.36, 0.06), "tom_green": (0.42, 0.56, 0.16), "calyx": (0.18, 0.36, 0.1),
       "stem": (0.22, 0.36, 0.13), "fresh": (0.30, 0.40, 0.43), "sea": (0.10, 0.22, 0.24), "dark": (0.06, 0.045, 0.03),
       "meat": (0.5, 0.28, 0.16), "carrot": (0.82, 0.5, 0.18), "greens": (0.3, 0.45, 0.15), "potato": (0.75, 0.62, 0.4),
       "rubber": (0.08, 0.08, 0.08), "orange": (0.9, 0.42, 0.08), "white": (0.86, 0.86, 0.82), "blue": (0.18, 0.36, 0.62),
       "barnacle": (0.50, 0.47, 0.43), "gold": (0.85, 0.65, 0.22), "brass": (0.66, 0.5, 0.24), "glow": (1.0, 0.72, 0.35),
       "yellow": (0.85, 0.7, 0.15), "teal": (0.2, 0.45, 0.42), "grey": (0.45, 0.45, 0.45), "bone": (0.82, 0.78, 0.66)}
_PAL_KEYS = list(PAL.keys())
PG = 8

def M_PAL():
    def mk():
        def gen():
            S = 256; c = S // PG
            rgb = np.zeros((S, S, 3), np.float32)
            n = fnoise(S, 6, 6, 6100)
            for i, k in enumerate(_PAL_KEYS):
                gx, gy = i % PG, i // PG
                rgb[gy * c:(gy + 1) * c, gx * c:(gx + 1) * c] = np.array(PAL[k], np.float32)
            rgb *= (1 + 0.05 * n)[..., None]
            return rgb, n
        rgb, h = _tc("pal", gen)
        return tex_mat("st_palette", rgb, h, 0.45, 0.3, double=True)
    return cached("pal", mk)

def pal(o, key):
    """Point every UV of object o at the palette swatch `key`."""
    i = _PAL_KEYS.index(key)
    gx, gy = i % PG, i // PG
    u = (gx + 0.5) / PG; v = (gy + 0.5) / PG
    me = o.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    for d in me.uv_layers.active.data:
        d.uv = (u + (d.uv[0] % 1.0 - 0.5) * 0.3 / PG, v + (d.uv[1] % 1.0 - 0.5) * 0.3 / PG)
    me.materials.clear(); me.materials.append(M_PAL())
    return o

def pnail(p, nrm, r=0.005, h=0.004, key="iron"):
    return pal(nail(p, nrm, M_PAL(), r=r, h=h), key)

def m_net():
    """Debris catch net: knotted diamond-mesh netting bulging between two driftwood posts, laced to
    the top pole, head- and foot-ropes, stones lashed to the foot pole as sinkers."""
    begin(141); rnd = random.Random(141)
    endg = M_ENDGRAIN(); capm = lambda t: 1 if (t < 0 or t > 1) else 0
    rope, twine = M_ROPE("rope"), M_ROPE("twine")
    for sx in (-1, 1):
        branch((sx * 0.955, 0.0, -0.6), (sx * 0.95, 0.002, 0.81), 0.04, 0.035, M_DRIFT(0), seed=sx, n=9, segs=6, bend=0.008, knots=0.07, mats=[M_DRIFT(0), endg], mfn=capm)
    branch((-1.0, 0.018, 0.755), (1.0, 0.018, 0.755), 0.031, 0.029, M_DRIFT(1), seed=5, n=9, segs=8, bend=0.01, knots=0.06, mats=[M_DRIFT(1), endg], mfn=capm)
    branch((-1.0, 0.016, -0.515), (1.0, 0.016, -0.515), 0.028, 0.027, M_DRIFT(2), seed=7, n=8, segs=8, bend=0.01, knots=0.06, mats=[M_DRIFT(2), endg], mfn=capm)
    for sx in (-1, 1):
        for z in (0.755, -0.515):
            helix((sx * 0.95, 0.001, z - 0.035), (sx * 0.95, 0.001, z + 0.035), 0.047, 4, 0.0055, rope, rjit=0.1)
    X0, X1, Z0, Z1 = -0.905, 0.905, -0.48, 0.72
    def surf(x, z):
        bx_ = math.sin(math.pi * (x - X0) / (X1 - X0)); bz = math.sin(math.pi * (z - Z0) / (Z1 - Z0))
        return Vector((x, 0.022 + 0.03 * bx_ * bz ** 0.8, z - 0.03 * bx_ * bz))
    s = 0.12
    cs_a = [X0 - Z1 + s * (i + 0.5) for i in range(int(((X1 - Z0) - (X0 - Z1)) / s))]
    cs_b = [X0 + Z0 + s * (i + 0.5) for i in range(int(((X1 + Z1) - (X0 + Z0)) / s))]
    def inside(x, z): return X0 <= x <= X1 and Z0 <= z <= Z1
    # hand-knotted mesh is never a perfect lattice: knots wander a little, and every bar of twine
    # droops slightly between its two knots (this is what stops it reading as chain-link fence)
    def kpos(x, z):
        m = min(1.0, (x - X0) / 0.06, (X1 - x) / 0.06, (z - Z0) / 0.06, (Z1 - z) / 0.06)
        jx = 0.009 * noise.noise(Vector((x * 9.0, z * 9.0, 0.5))) * m
        jz = 0.009 * noise.noise(Vector((x * 9.0 + 17.0, z * 9.0, 2.5))) * m
        return surf(x + jx, z + jz)
    def sagged(pts):
        out = [pts[0]]
        for p, q in zip(pts, pts[1:]):
            mid = (p + q) / 2
            mid += Vector((0, 0.003 * noise.noise(mid * 13.0), -0.0065 - 0.003 * noise.noise(mid * 7.0 + Vector((3, 0, 0)))))
            out += [mid, q]
        return out
    knots = []
    for ca in cs_a:
        pts = []
        for cb in cs_b:
            x = (ca + cb) / 2; z = (cb - ca) / 2
            if inside(x, z):
                pts.append(kpos(x, z)); knots.append((x, z))
        if len(pts) >= 2:
            tube(sagged(pts), 0.0042, twine, 3, "strand", caps=False, us=20)
    for cb in cs_b:
        pts = []
        for ca in cs_a:
            x = (ca + cb) / 2; z = (cb - ca) / 2
            if inside(x, z):
                pts.append(kpos(x, z))
        if len(pts) >= 2:
            pts.sort(key=lambda p: p.x)
            tube(sagged(pts), 0.0042, twine, 3, "strand", caps=False, us=20)
    # knots (tiny octahedra)
    kv, kf = [], []
    for (x, z) in knots:
        p = kpos(x, z); b = len(kv)
        r = 0.0075
        kv += [p + Vector((r, 0, 0)), p + Vector((-r, 0, 0)), p + Vector((0, r, 0)), p + Vector((0, -r, 0)), p + Vector((0, 0, r)), p + Vector((0, 0, -r))]
        for (a1, a2, a3) in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)):
            kf.append((b + a1, b + a2, b + a3))
    mk(kv, kf, twine, "knots", True, us=20)
    # border ropes: head rope laced to the top pole, foot rope, side ropes
    for z in (Z0, Z1):
        tube([surf(X0 + (X1 - X0) * i / 24, z) for i in range(25)], 0.007, rope, 6, "border", caps=False)
    for x in (X0, X1):
        tube([surf(x, Z0 + (Z1 - Z0) * i / 12) for i in range(13)], 0.007, rope, 6, "border", caps=False)
    pts = []
    turns = 26
    for i in range(turns * 8 + 1):
        t = i / (turns * 8); th = t * turns * 2 * math.pi
        x = X0 + (X1 - X0) * t
        c = Vector((x, 0.018, 0.755))
        top = c + Vector((0, math.cos(th) * 0.038, math.sin(th) * 0.038))
        k = 0.5 - 0.5 * math.cos(th)
        lower = surf(x, Z1)
        pts.append(top.lerp(lower, max(0.0, -math.sin(th)) * 0.0 + 0.0) if math.sin(th) > -0.2 else top.lerp(lower, 0.6))
    tube(pts, 0.0045, twine, 4, "lacing", caps=False)
    for sx in (-1, 1):
        cxp = sx * 0.932
        pts = []
        turns = 11
        for i in range(turns * 10 + 1):
            t = i / (turns * 10); th = t * turns * 2 * math.pi
            z = Z0 + 0.03 + (Z1 - Z0 - 0.06) * t
            pts.append((cxp + math.cos(th) * 0.04, 0.004 + math.sin(th) * 0.042, z))
        tube(pts, 0.0035, twine, 4, "sidelace", caps=False)
    # sinker stones hung under the foot pole in rope slings
    for k, x in enumerate((-0.55, 0.0, 0.55)):
        zc = -0.6
        rock(0.048, (x, 0.012, zc), (1.3, 0.7, 0.85), M_STONE(k % 2 * 2), seed=k + 3, sub=2)
        tube([(x + math.cos(t) * 0.066, 0.012 + math.sin(t) * 0.0, zc + math.sin(t) * 0.046) for t in [i / 16 * 2 * math.pi for i in range(17)]], 0.0045, rope, 5, "sling", caps=False)
        tube([(x, 0.012 + math.cos(t) * 0.036, zc + math.sin(t) * 0.046) for t in [i / 16 * 2 * math.pi for i in range(17)]], 0.0045, rope, 5, "sling", caps=False)
        tube([(x - 0.01, 0.012, zc + 0.045), (x - 0.012, 0.012, -0.54), (x - 0.02, 0.05, -0.515), (x, 0.0, -0.482), (x + 0.02, -0.018, -0.53), (x + 0.012, 0.012, zc + 0.045)], 0.0045, rope, 5, "hanger", caps=False)
    finish("net")

def m_motor():
    """Salvaged single-cylinder inboard engine on timber bearers: finned cast cylinder, head and rocker
    cover, flywheel with crank handle, exhaust stack with rain cap, fuel tank on a bracket, gearbox
    and inclined prop shaft with strut bearing and a bronze 3-blade propeller."""
    begin(151); rnd = random.Random(151)
    paint = M_PAINT("enginepaint", (0.21, 0.33, 0.28), rust=0.28, chip=0.3, metal=0.3, rough=0.55)
    cast = M_PAINT("castiron", (0.2, 0.2, 0.2), rust=0.42, chip=0.0, metal=0.45, rough=0.6)
    tankp = M_PAINT("tankpaint", (0.6, 0.13, 0.08), rust=0.3, chip=0.35, metal=0.3, rough=0.5)
    steel, rust = M_STEEL(), M_RUST()
    # base planks + bearers
    for i, y in enumerate((-0.18, 0.005, 0.19, 0.375)):
        bx((0.9 + rnd.uniform(-0.01, 0.0), 0.18, 0.04), (0, y, 0.02), m=M_PLANK(i % 2), bev=0.004, grain=0)
    for x in (-0.2, 0.2):
        bx((0.09, 0.62, 0.08), (x, 0.12, 0.08), m=M_DARKWOOD(), bev=0.008)
    # crankcase with feet
    rbox((0.19, 0.21, 0.13), 0.04, 0.05, (0, 0.12, 0.25), paint, us=2)
    for x in (-0.2, 0.2):
        for y in (-0.03, 0.27):
            bx((0.1, 0.08, 0.025), (x, y, 0.1325), m=paint, bev=0.004)
            pnail((x, y, 0.145), (0, 0, 1), r=0.011, h=0.012)
    rbox((0.205, 0.1, 0.05), 0.02, 0.05, (0, 0.12, 0.16), cast, us=2)
    # cylinder with cooling fins
    cp = [(0.1, 0.37), (0.108, 0.39)]
    for k in range(8):
        z0 = 0.40 + k * 0.032
        cp += [(0.108, z0), (0.165, z0 + 0.004), (0.165, z0 + 0.012), (0.108, z0 + 0.016)]
    cp += [(0.108, 0.67), (0.0, 0.67)]
    o = lathe(cp, 28, cast, "cylinder", us=3, vs=3); o.location = (0, 0.12, 0)
    rbox((0.15, 0.15, 0.045), 0.015, 0.05, (0, 0.12, 0.705), cast, us=2)
    rbox((0.1, 0.12, 0.035), 0.025, 0.04, (0, 0.12, 0.775), paint, us=2)
    for sx in (-1, 1):
        for sy in (-1, 1):
            pnail((sx * 0.12, 0.12 + sy * 0.12, 0.75), (0, 0, 1), r=0.011, h=0.014)
    tube([(0.0, 0.2, 0.79), (0.0, 0.25, 0.83), (0.0, 0.26, 0.86)], 0.009, steel, 8, "injector")
    # exhaust stack + muffler + rain cap
    ex = [(0.14, 0.12, 0.71), (0.21, 0.12, 0.71), (0.245, 0.14, 0.73), (0.26, 0.2, 0.77), (0.262, 0.245, 0.83), (0.262, 0.25, 0.9), (0.262, 0.25, 1.1)]
    tube(ex, 0.026, rust, 10, "exhaust")
    o = lathe([(0.0, 0.0), (0.05, 0.0), (0.058, 0.02), (0.058, 0.14), (0.05, 0.16), (0.0, 0.16)], 16, [rust, M_SOOT()], "muffler", fmi_fn=lambda j: 0)
    o.location = (0.262, 0.25, 0.9)
    o = lathe([(0.0, 0.0), (0.034, 0.0), (0.034, 0.006), (0.0, 0.008)], 14, rust, "cap")
    o.location = (0.262, 0.25, 1.112); o.rotation_euler = (0.0, -0.5, 0.0)
    o = lathe([(0.0, 0.0), (0.024, 0.0), (0.022, 0.02), (0.0, 0.02)], 12, M_SOOT(), "soot"); o.location = (0.262, 0.25, 1.095)
    # flywheel with crank handle (-X side)
    fw = [(0.0, -0.032), (0.04, -0.032), (0.045, -0.012), (0.15, -0.012), (0.155, -0.026), (0.18, -0.026), (0.18, 0.026), (0.155, 0.026), (0.15, 0.012), (0.045, 0.012), (0.04, 0.032), (0.0, 0.032)]
    o = lathe(fw, 36, cast, "flywheel", us=3, vs=3)
    o.location = (-0.27, 0.12, 0.27); o.rotation_euler = (0, math.pi / 2, 0)
    tube([(-0.2, 0.12, 0.27), (-0.245, 0.12, 0.27)], 0.03, steel, 12, "shaftstub")
    tube([(-0.3, 0.12 + 0.11, 0.27 + 0.03), (-0.37, 0.12 + 0.11, 0.27 + 0.03)], 0.012, M_DARKWOOD(), 8, "crank")
    # gearbox + prop shaft + strut + propeller
    rbox((0.09, 0.07, 0.08), 0.025, 0.05, (0, -0.15, 0.24), paint, us=2)
    sh0 = Vector((0.0, -0.21, 0.22)); sh1 = Vector((0.0, -0.84, -0.085))
    d = (sh1 - sh0).normalized()
    tube([sh0, sh1], 0.021, steel, 10, "propshaft")
    tube([sh0 + d * 0.02, sh0 + d * 0.08], 0.036, cast, 12, "coupling")
    pb = sh0 + d * 0.5
    tube([pb - d * 0.04, pb + d * 0.04], 0.034, M_BRONZE(), 12, "bearing")
    plank((0.0, -0.27, 0.0), (pb.x, pb.y + 0.01, pb.z + 0.03), 0.05, 0.016, cast, up=(1, 0, 0), bev=0.003)
    hub = sh1 + d * 0.0
    tube([hub - d * 0.05, hub + d * 0.04, hub + d * 0.07], lambda t: 0.04 * (1 - 0.7 * t ** 2), M_BRONZE(), 12, "prophub")
    up = Vector((0, 0, 1)); a = d.cross(up).normalized(); b = d.cross(a).normalized()
    bronze = M_BRONZE()
    for k in range(3):
        ang = k / 3 * 2 * math.pi + 0.3
        rd = a * math.cos(ang) + b * math.sin(ang)
        td = d.cross(rd).normalized()
        def bl(t, s, rd=rd, td=td):
            r = 0.03 + t * 0.155
            w = 0.04 + 0.04 * math.sin(math.pi * min(1.0, t * 0.9 + 0.1)) - 0.035 * t ** 3
            pitch = 0.6 - 0.25 * t
            return hub + rd * r + td * (s * w * math.cos(pitch)) + d * (s * w * math.sin(pitch))
        blade(bl, 6, 2, bronze, "propblade", thick=0.006)
    # fuel tank on a bracket
    o = lathe([(0.0, -0.18), (0.085, -0.18), (0.095, -0.17), (0.095, 0.17), (0.085, 0.18), (0.0, 0.18)], 20, tankp, "tank", us=2, vs=2)
    o.location = (-0.12, 0.37, 0.62); o.rotation_euler = (0, math.pi / 2, 0)
    for x in (-0.25, 0.01):
        bx((0.04, 0.04, 0.52), (x, 0.37, 0.3), m=M_DARKWOOD(), bev=0.005)
        bx((0.03, 0.2, 0.012), (x, 0.37, 0.524), m=M_IRON(), bev=0.002)
        pts = [(x, 0.37 + 0.1 * math.cos(t), 0.62 + 0.1 * math.sin(t)) for t in [-0.2 + i * (math.pi + 0.4) / 12 for i in range(13)]]
        tube(pts, 0.006, M_IRON(), 5, "tankstrap")
    tube([(-0.12, 0.37, 0.71), (-0.12, 0.37, 0.735)], 0.022, steel, 10, "fillcap")
    tube([(-0.12, 0.28, 0.6), (-0.08, 0.24, 0.55), (-0.05, 0.2, 0.5), (-0.03, 0.2, 0.45), (-0.02, 0.21, 0.4)], 0.005, M_PAL(), 5, "fuelline")
    pal(bpy.context.scene.objects[-1] if False else [o for o in bpy.context.scene.objects if o.name.startswith("fuelline")][0], "rubber")
    # air filter canister
    o = lathe([(0.0, 0.0), (0.06, 0.0), (0.065, 0.01), (0.065, 0.09), (0.06, 0.1), (0.0, 0.1)], 16, paint, "airfilter")
    o.location = (-0.17, 0.12, 0.56); o.rotation_euler = (0, math.pi / 2, 0)
    tube([(-0.1, 0.12, 0.61), (-0.13, 0.12, 0.61)], 0.025, cast, 10, "intake")
    finish("motor")

def m_lantern():
    """Lantern post: chamfered timber post on a braced cross foot, forged iron bracket arm, and a
    red hurricane lamp (glowing globe, wire guards, side air tubes, bail on a hook) at y=+0.38."""
    begin(161); rnd = random.Random(161)
    wood, dark = M_PLANK(1), M_DARKWOOD()
    iron = M_IRON()
    lampp = M_PAINT("lamppaint", (0.58, 0.1, 0.07), rust=0.35, chip=0.4, metal=0.4, rough=0.5)
    bx((0.5, 0.075, 0.062), (0, 0, 0.031), m=dark, bev=0.008, grain=0)
    bx((0.075, 0.5, 0.058), (0, 0, 0.029), m=dark, bev=0.008, grain=1)
    bx((0.072, 0.072, 1.45), (0, 0, 0.06 + 0.725), m=wood, bev=0.012, grain=2)
    bx((0.09, 0.09, 0.025), (0, 0, 1.4975 - 0.0), m=dark, bev=0.006)
    for (dx, dy) in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        p0 = (dx * 0.215, dy * 0.215, 0.07); p1 = (dx * 0.03, dy * 0.03, 0.3)
        plank(p0, p1, 0.045, 0.03, wood, up=(-dy, dx, 0) if False else (dy, -dx, 0) if dx == 0 else (0, 1, 0), bev=0.005)
        pnail((dx * 0.19, dy * 0.19, 0.066 + 0.0), (0, 0, 1), r=0.006)
    # bracket arm: flat bar + diagonal brace + scroll + hook
    bx((0.014, 0.41, 0.032), (0, 0.24, 1.445), m=iron, bev=0.003)
    plank((0, 0.04, 1.2), (0, 0.32, 1.43), 0.014, 0.022, iron, up=(1, 0, 0), bev=0.002)
    bx((0.04, 0.006, 0.12), (0, 0.039, 1.40), m=iron, bev=0.002)
    for z in (1.36, 1.44):
        pnail((0, 0.043, z), (0, 1, 0), r=0.008, h=0.006)
    bx((0.04, 0.006, 0.07), (0, 0.039, 1.2), m=iron, bev=0.002)
    pts = []
    for i in range(14):
        t = i / 13; th = t * 1.6 * math.pi
        pts.append((0, 0.43 - 0.03 * math.sin(th) - 0.0, 1.445 - 0.03 + 0.03 * math.cos(th) * 1.0))
    tube(pts, 0.006, iron, 6, "scroll")
    tube([(0, 0.38, 1.43), (0, 0.38, 1.405), (0, 0.371, 1.395), (0, 0.362, 1.405)], 0.0045, iron, 5, "hook")
    # hurricane lamp centred at (0, 0.38)
    L = Vector((0, 0.38, 0))
    def place_l(o):
        o.location = L; return o
    place_l(lathe([(0.0, 1.1), (0.078, 1.1), (0.087, 1.112), (0.087, 1.145), (0.074, 1.165), (0.05, 1.174), (0.0, 1.174)], 24, lampp, "font", us=3, vs=3))
    glass = M_FLAT("globe", (1.0, 0.78, 0.45), 0.15, emit=(1.0, 0.66, 0.32), estr=1.6)
    place_l(lathe([(0.0, 1.172), (0.04, 1.172), (0.06, 1.19), (0.072, 1.23), (0.073, 1.265), (0.064, 1.298), (0.045, 1.318), (0.0, 1.318)], 24, glass, "globe"))
    place_l(lathe([(0.0, 1.316), (0.06, 1.316), (0.068, 1.324), (0.06, 1.338), (0.036, 1.35), (0.032, 1.368), (0.04, 1.372), (0.0, 1.374)], 24, lampp, "capr", us=3, vs=3))
    gr = [(1.18, 0.066), (1.21, 0.08), (1.245, 0.084), (1.28, 0.077), (1.31, 0.058)]
    for k in range(4):
        a = k / 4 * 2 * math.pi + math.pi / 4
        tube([L + Vector((math.cos(a) * r, math.sin(a) * r, z)) for (z, r) in gr], 0.0028, iron, 4, "guard", caps=False)
    tube([L + Vector((math.cos(t) * 0.084, math.sin(t) * 0.084, 1.245)) for t in [i / 24 * 2 * math.pi for i in range(25)]], 0.0028, iron, 4, "guardring", caps=False)
    for sx in (-1, 1):
        tube([L + Vector((sx * 0.088, 0, 1.15)), L + Vector((sx * 0.098, 0, 1.2)), L + Vector((sx * 0.098, 0, 1.3)), L + Vector((sx * 0.07, 0, 1.335))], 0.008, lampp, 8, "airtube")
    tube([L + Vector((-0.1, 0, 1.33)), L + Vector((-0.08, 0, 1.37)), L + Vector((-0.03, 0, 1.394)), L + Vector((0, -0.002, 1.398)), L + Vector((0.03, 0, 1.394)), L + Vector((0.08, 0, 1.37)), L + Vector((0.1, 0, 1.33))], 0.0026, iron, 4, "bail")
    o = tube([L + Vector((0, -0.085, 1.135)), L + Vector((0, -0.105, 1.135))], 0.008, M_PAL(), 8, "knob"); pal(o, "brass")
    finish("lantern", (0, 0, 0))

def m_purifier():
    """Gravity water filter from a cut steel drum on stone blocks: sand/charcoal bed under a cloth
    strainer tied on with rope, inlet pipe with a cut-bottle funnel, brass tap dripping into a jug."""
    begin(171); rnd = random.Random(171)
    drum = M_PAINT("drum", (0.17, 0.32, 0.5), rust=0.12, chip=0.14, metal=0.35, rough=0.55)
    for k in range(4):
        a = k * math.pi / 2 + 0.4
        bx((0.13, 0.11, 0.2), (math.cos(a) * 0.24, math.sin(a) * 0.24, 0.1), (0, 0, a + rnd.uniform(-0.1, 0.1)), m=M_STONE(k % 2), bev=0.02, jit=0.01)
    R = 0.29
    dp = [(0.0, 0.2), (R - 0.01, 0.2), (R, 0.21), (R, 0.33), (R + 0.008, 0.335), (R + 0.008, 0.345), (R, 0.35), (R, 0.5), (R + 0.008, 0.505), (R + 0.008, 0.515), (R, 0.52), (R, 0.62), (R - 0.006, 0.625), (R - 0.006, 0.5), (0.0, 0.5)]
    lathe(dp, 40, [drum, M_SAND()], "drum", us=2, vs=2, fmi_fn=lambda j: 1 if j == len(dp) - 2 else 0)
    # cloth strainer: sags well down into the drum, rolls over the rim, cinched under a rope and
    # hanging in a wavy skirt. Planar-mapped unique texture with a silty tea-coloured stain where
    # the water lands.
    def T_strainer(seed, S=TS):
        u, v = uvgrid(S)
        col, h = T_canvas((0.80, 0.76, 0.64), seed, S, stain=0.6)
        r = np.sqrt((u - 0.5) ** 2 + (v - 0.5) ** 2) / 0.5           # 0 centre .. ~1 at the hem
        n = fnoise(S, 40, 40, seed + 9); n2 = fnoise(S, 8, 8, seed + 10)
        wet = sst(0.62 + 0.06 * n, 0.3 + 0.05 * n, r)
        silt = sst(0.36 + 0.05 * n2, 0.12, r)
        tide = np.exp(-((r - (0.6 + 0.05 * n)) / 0.025) ** 2)        # dried tide-line at the edge of the wet patch
        col = lerp(col, col * np.array((0.70, 0.64, 0.55), np.float32), wet[..., None] * 0.8)
        col = lerp(col, colr(0.85 + 0.1 * n2, (0.36, 0.28, 0.18)), (silt * 0.75)[..., None])
        col = lerp(col, colr(0.8, (0.45, 0.36, 0.24)), (tide * 0.5)[..., None])
        hem = sst(0.92, 1.0, r)
        col = lerp(col, colr(0.8 + 0.1 * n, (0.55, 0.45, 0.32)), (hem * 0.5)[..., None])
        return col, h
    cl = cached("strainer", lambda: tex_mat("st_strainer", *_tc("strainer", lambda: T_strainer(5190)), 0.95, 1.0))
    ring = [(t * (R - 0.016), 0.602 - 0.072 * (1 - t * t)) for t in [i / 9 for i in range(10)]]
    ring += [(R - 0.008, 0.62), (R - 0.002, 0.633), (R + 0.006, 0.638), (R + 0.013, 0.628), (R + 0.015, 0.606),
             (R + 0.0135, 0.582), (R + 0.0125, 0.562), (R + 0.0125, 0.548), (R + 0.016, 0.534), (R + 0.024, 0.517)]
    na = 48
    vs, fs, fu = [], [], []
    for i, (r0, z0) in enumerate(ring):
        skirt = max(0.0, (0.6 - z0) / 0.085) if i > 10 else 0.0       # 0 at the rope .. 1 at the hem
        for k in range(na):
            a = 2 * math.pi * k / na
            wav = noise.noise(Vector((math.cos(a) * 2.5, math.sin(a) * 2.5, 0.3)))
            rr = r0 + (0.006 * math.sin(a * 11 + 0.7) + 0.005 * wav) * skirt ** 1.5
            zz = z0 + (0.012 * math.sin(a * 11 + 2.2) + 0.008 * wav) * skirt ** 1.5
            if i < 10:   # pulled into shallow radial folds by the sag
                zz += 0.004 * math.sin(a * 7 + 0.4) * math.sin(math.pi * i / 9)
            vs.append((math.cos(a) * rr, math.sin(a) * rr, zz))
    for i in range(len(ring) - 1):
        for k in range(na):
            k2 = (k + 1) % na
            fs.append((i * na + k, i * na + k2, (i + 1) * na + k2, (i + 1) * na + k))
    # planar UV over the whole cloth; the hem lies at the texture rim
    ext = R + 0.03 + 0.09
    def cuv(q):
        x, y, z = vs[q]
        rr = math.hypot(x, y); a = math.atan2(y, x)
        rp = rr if z > 0.6 else rr + (0.6 - z)          # unfold the skirt outward
        return (0.5 + math.cos(a) * rp / (2 * ext), 0.5 + math.sin(a) * rp / (2 * ext))
    fu = [tuple(cuv(q) for q in f) for f in fs]
    o = mk(vs, fs, cl, "cloth", True, fuv=fu)
    o.modifiers.new("sd", "SOLIDIFY").thickness = 0.004
    helix((0, 0, 0.548), (0, 0, 0.562), R + 0.0185, 2, 0.0058, M_ROPE("rope"), seg=40)
    # inlet pipe with funnel
    pipe = M_FLAT("pvc", (0.78, 0.78, 0.74), 0.5)
    tube([(0.06, 0.0, 0.575), (0.06, 0.0, 0.66), (0.064, 0.0, 0.7), (0.085, 0.0, 0.735), (0.12, 0.0, 0.765), (0.3, 0.0, 0.93)], 0.024, pipe, 10, "pipe")
    o = lathe([(0.028, 0.0), (0.03, 0.03), (0.05, 0.06), (0.075, 0.1), (0.078, 0.13), (0.072, 0.13), (0.068, 0.1), (0.044, 0.065), (0.022, 0.035), (0.02, 0.0)], 18, M_FLAT("bottleplastic", (0.55, 0.7, 0.72), 0.2), "funnel")
    o.location = (0.3, 0.0, 0.91); o.rotation_euler = (0, 0.45, 0)
    # tap + drip + jug
    br = M_BRASS(0.3)
    tube([(R - 0.01, 0.0, 0.28), (R + 0.06, 0.0, 0.28), (R + 0.075, 0.0, 0.265), (R + 0.08, 0.0, 0.24)], 0.014, br, 10, "tap")
    tube([(R + 0.045, 0.0, 0.28), (R + 0.045, 0.0, 0.31)], 0.006, br, 6, "tapstem")
    tube([(R + 0.02, 0.0, 0.312), (R + 0.07, 0.0, 0.312)], 0.007, br, 6, "taphandle")
    jug = M_FLAT("jug", (0.18, 0.38, 0.62), 0.45, var=0.08)
    o = lathe([(0.0, 0.0), (0.1, 0.0), (0.11, 0.012), (0.11, 0.16), (0.095, 0.2), (0.04, 0.22), (0.035, 0.235), (0.0, 0.235)], 20, jug, "jug", us=2, vs=2)
    o.location = (R + 0.12, -0.02, 0)
    o.scale = (1.0, 0.85, 1.0)
    tube([(R + 0.12 + 0.03, -0.02 - 0.08, 0.2), (R + 0.12 + 0.07, -0.02 - 0.09, 0.19), (R + 0.12 + 0.1, -0.02 - 0.06, 0.12), (R + 0.12 + 0.105, -0.02 - 0.02, 0.1)], 0.01, jug, 6, "jughandle")
    o = lathe([(0.0, 0.0), (0.037, 0.0), (0.037, 0.012), (0.0, 0.012)], 12, M_PAL(), "jugcap"); pal(o, "white"); o.location = (R + 0.08, -0.02, 0.235)
    squash(1.1, 1.1)
    finish("purifier")

def arc_band(cx, r0, a0, a1, width, thick, m, zc, yc=0.0, n=16, name="arcband"):
    """Curved strap around the X axis: centre (cx, yc, zc), inner radius r0, from angle a0 to a1 (in YZ)."""
    vs, fs = [], []
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        for (dx, rr) in ((-width / 2, r0), (width / 2, r0), (width / 2, r0 + thick), (-width / 2, r0 + thick)):
            vs.append((cx + dx, yc + math.cos(a) * rr, zc + math.sin(a) * rr))
    for i in range(n):
        b = i * 4
        for q in range(4):
            fs.append((b + q, b + (q + 1) % 4, b + 4 + (q + 1) % 4, b + 4 + q))
    fs.append((0, 1, 2, 3)[::-1]); fs.append((n * 4, n * 4 + 1, n * 4 + 2, n * 4 + 3))
    o = mk(vs, fs, m, name, False)
    recalc_normals(o)
    return o

def m_treasure_chest():
    """Sunken sea chest: waterlogged plank body, barrel-vaulted stave lid, corroded iron straps and
    corner plates studded with rivets, brass lock plate with keyhole, drop-ring handles, barnacle
    clusters and kelp tufts rooted at the base."""
    begin(181); rnd = random.Random(181)
    wd = M_SOAKED()
    band = M_PAINT("chestiron", (0.19, 0.17, 0.15), rust=0.55, chip=0.0, metal=0.15, rough=0.75)
    W, D, H, t = 0.78, 0.5, 0.42, 0.022
    bx((W - 2 * t, D - 2 * t, H - 0.02), (0, 0, H / 2), m=M_PAL(), bev=0)
    pal([o for o in bpy.context.scene.objects][-1], "dark")
    for side in (-1, 1):
        zc = 0.0
        for i, h in enumerate((0.14, 0.14, 0.14)):
            bx((W, t, h - 0.004), (0, side * (D / 2 - t / 2), zc + h / 2), (0, rnd.uniform(-0.003, 0.003), 0), m=wd, bev=0.004, grain=0)
            bx((t, D - 2 * t, h - 0.004), (side * (W / 2 - t / 2), 0, zc + h / 2), m=wd, bev=0.004, grain=1)
            zc += h
    bx((W - 0.004, D - 0.004, 0.02), (0, 0, 0.01), m=wd, bev=0.004)
    # barrel-vaulted lid: 7 staves + end boards
    Rl = 0.25; zc = H
    nst = 7
    for k in range(nst):
        a0 = math.pi * k / nst; a1 = math.pi * (k + 1) / nst; am = (a0 + a1) / 2
        w = 2 * Rl * math.sin((a1 - a0) / 2) - 0.004
        o = bx((W + 0.01, w, 0.022), (0, math.cos(am) * (Rl - 0.011), zc + math.sin(am) * (Rl - 0.011)), (am - math.pi / 2, 0, 0), m=wd, bev=0.004, grain=0)
    for sx in (-1, 1):
        outline = [(math.cos(math.pi * i / 14) * (Rl - 0.02), math.sin(math.pi * i / 14) * (Rl - 0.02)) for i in range(15)]
        vs = [(sx * (W / 2 - 0.012), y, zc + z) for (y, z) in outline] + [(sx * (W / 2 - 0.034), y, zc + z) for (y, z) in outline]
        n = len(outline)
        fs = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, n + i, n + i + 1, i + 1) for i in range(n - 1)] + [(n - 1, 2 * n - 1, n, 0)]
        o = mk(vs, fs, wd, "lidend", False); recalc_normals(o)
    for side in (-1, 1):
        bx((W + 0.01, 0.024, 0.04), (0, side * (D / 2 - 0.012 + 0.002), H + 0.02), m=wd, bev=0.004, grain=0)
    # iron straps over lid and down the body
    for x in (-0.27, 0.0, 0.27):
        if x != 0.0:
            arc_band(x, Rl + 0.002, 0.0, math.pi, 0.045, 0.006, band, zc, n=20)
            for side in (-1, 1):
                bx((0.045, 0.006, H + 0.04), (x, side * (D / 2 + 0.003), (H + 0.04) / 2), m=band, bev=0.0015)
                for z in (0.06, 0.2, 0.34, 0.44):
                    pnail((x, side * (D / 2 + 0.006), z), (0, side, 0), r=0.007, h=0.004)
            for a in (0.4, 1.1, 1.57, 2.04, 2.74):
                pnail((x, math.cos(a) * (Rl + 0.008), zc + math.sin(a) * (Rl + 0.008)), (0, math.cos(a), math.sin(a)), r=0.007, h=0.004)
    # corner plates
    for sx in (-1, 1):
        for sy in (-1, 1):
            for z in (0.045, H - 0.045):
                bx((0.07, 0.005, 0.07), (sx * (W / 2 - 0.035), sy * (D / 2 + 0.0025), z), m=band, bev=0.0012)
                bx((0.005, 0.07, 0.07), (sx * (W / 2 + 0.0025), sy * (D / 2 - 0.035), z), m=band, bev=0.0012)
                pnail((sx * (W / 2 - 0.04), sy * (D / 2 + 0.005), z), (0, sy, 0), r=0.006)
    # lock plate + hasp + keyhole
    br = M_BRASS(0.55)
    rbox((0.06, 0.006, 0.07), 0.005, 0.02, (0, -(D / 2 + 0.006), 0.33), br, us=4)
    bx((0.05, 0.008, 0.1), (0, -(D / 2 + 0.012), 0.43), m=br, bev=0.003)
    o = mk([(-0.008, 0, 0.33), (0.008, 0, 0.33), (0.004, 0, 0.3), (-0.004, 0, 0.3)], [(0, 1, 2, 3)], M_PAL(), "keyhole", False)
    o.location = (0, -(D / 2 + 0.0125), 0.0); pal(o, "black")
    o = tube([Vector((0, -(D / 2 + 0.013), 0.336)) + Vector((math.cos(t) * 0.009, 0, math.sin(t) * 0.009)) for t in [i / 10 * 2 * math.pi for i in range(11)]], 0.002, M_PAL(), 4, "kh"); pal(o, "black")
    # drop-ring handles
    for sx in (-1, 1):
        bx((0.006, 0.08, 0.05), (sx * (W / 2 + 0.003), 0, 0.3), m=band, bev=0.0015)
        tube([(sx * (W / 2 + 0.012), math.cos(t) * 0.045, 0.27 + math.sin(t) * 0.045 - 0.0) for t in [math.pi / 2 + i / 20 * 2 * math.pi for i in range(21)]], 0.007, band, 6, "ring", caps=False)
    # barnacles and weed
    spots = []
    for (x, a, cnt) in ((-0.33, 0.35, 7), (0.12, 2.75, 6), (0.36, 1.9, 5), (-0.1, 1.35, 3)):
        for i in range(cnt):
            aa = a + rnd.uniform(-0.18, 0.18); xx = x + rnd.uniform(-0.05, 0.05)
            nrm = Vector((0, math.cos(aa), math.sin(aa)))
            spots.append((Vector((xx, 0, zc)) + nrm * (Rl + 0.003), nrm))
    for (sx, sy, cnt) in ((-1, -1, 8), (1, 1, 7), (1, -1, 4)):
        for i in range(cnt):
            if i % 2:
                nrm = Vector((0, sy, 0)); p = Vector((sx * (W / 2 - rnd.uniform(0.08, 0.16)), sy * (D / 2 + 0.002), rnd.uniform(0.015, 0.12)))
            else:
                nrm = Vector((sx, 0, 0)); p = Vector((sx * (W / 2 + 0.002), sy * (D / 2 - rnd.uniform(0.08, 0.15)), rnd.uniform(0.015, 0.12)))
            spots.append((p, nrm))
    for k, (p, nrm) in enumerate(spots):
        s = rnd.uniform(0.45, 1.1)
        o = lathe([(0.0, 0.0), (0.016 * s, 0.0), (0.014 * s, 0.007 * s), (0.009 * s, 0.014 * s), (0.005 * s, 0.015 * s), (0.004 * s, 0.01 * s), (0.0, 0.009 * s)], 7, M_PAL(), "barnacle", smooth=False,
                  rfn=lambda j, kk, aa: 1 + 0.15 * math.sin(aa * 3 + j))
        pal(o, "barnacle")
        q = Vector((0, 0, 1)).rotation_difference(nrm)
        o.matrix_world = Matrix.Translation(p) @ q.to_matrix().to_4x4()
    # kelp tufts rooted at the base, rising against the walls (blades parallel to the wall)
    kelp = M_FLAT("kelp", (0.22, 0.21, 0.07), 0.55, var=0.12, double=True)
    tufts = (((-W / 2 + 0.1, -(D / 2 + 0.024)), (1, 0, 0), (0, -1, 0), 6), ((W / 2 - 0.12, D / 2 + 0.024), (1, 0, 0), (0, 1, 0), 5),
             ((W / 2 + 0.024, -D / 2 + 0.1), (0, 1, 0), (1, 0, 0), 4))
    for ti, (c, along, out, cnt) in enumerate(tufts):
        along, out = Vector(along), Vector(out)
        for i in range(cnt):
            base = Vector((c[0], c[1], 0.0)) + along * rnd.uniform(-0.05, 0.05) + out * rnd.uniform(-0.004, 0.006)
            Lh = rnd.uniform(0.14, 0.34); ph = rnd.uniform(0, 6.28); lean = rnd.uniform(-0.06, 0.06); tw0 = rnd.uniform(-0.35, 0.35)
            wb = rnd.uniform(0.009, 0.014)
            def kf(t, s, base=base, Lh=Lh, ph=ph, lean=lean, tw0=tw0, wb=wb, along=along, out=out):
                p = base + Vector((0, 0, Lh * t)) + along * (lean * t ** 1.3 + 0.012 * math.sin(t * 8 + ph) * t) + out * (0.01 * t * t)
                th = tw0 * (1 - t) + 0.3 * math.sin(t * 5 + ph)
                w = wb * (0.35 + 0.65 * math.sin(math.pi * min(1.0, 0.15 + t * 0.95)) ** 0.5)
                ruff = 0.0025 * math.sin(t * 40 + ph) * abs(s)
                return p + (along * math.cos(th) + out * math.sin(th)) * (s * w) + out * ruff
            blade(kf, 10, 1, kelp, "kelp")
    finish("treasure_chest", (0, 0, 0))

BUILDERS = [m_campfire, m_chest, m_bed, m_purifier, m_crop_plot, m_crop_plant, m_smelter, m_desalinator,
            m_research_table, m_rain_catcher, m_drying_rack, m_clay_pot, m_net, m_motor, m_torch, m_lantern,
            m_barrel, m_crate, m_treasure_chest]
