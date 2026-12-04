import sys, runpy, math, random
L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
globals().update({k: v for k, v in L.items() if not k.startswith("__")})
"""Raft props group, detailed pass: the starting raft foundation tile, the reef wreck, the far-island
lighthouse, the underwater sea cave, the abandoned survivor camp tent, the clay bank and the berry bush.
Every builder exports the same .glb name, origin, up axis (+Z), forward (+Y) and footprint as the base
builder it replaces (game code places crates, lights, notes, collision and the beacon fire relative to them).
Texture/geometry helpers are copied from overrides/40_stations.py (not imported: importing an override
module would re-run its builders).
Exports: foundation, wreck, lighthouse, sea_cave, camp_tent, clay_deposit, bush_berry."""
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


# ====================================================================== shared extras (this module)

def _img(name, rgb):
    """Packed image from an (H, W, 3) array (non-square allowed; overrides the square-only base helper)."""
    H, W = rgb.shape[:2]
    img = bpy.data.images.new(name, W, H, alpha=False)
    rgba = np.ones((H, W, 4), np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0, 1)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img

def fnoise2(H, W, sy, sx, seed):
    """Tileable gaussian-filtered noise on an HxW grid (rows = v, cols = u); sy/sx = feature size in px."""
    rng = np.random.default_rng(seed)
    w = rng.standard_normal((H, W))
    fy = np.fft.fftfreq(H)[:, None]; fx = np.fft.fftfreq(W)[None, :]
    filt = np.exp(-((fx * sx) ** 2 + (fy * sy) ** 2) * (math.pi ** 2) * 0.5)
    n = np.real(np.fft.ifft2(np.fft.fft2(w) * filt))
    return ((n - n.mean()) / (n.std() + 1e-9)).astype(np.float32)

def stamp(H, W, n, rmin, rmax, seed, mask=None, aspect=1.0, ring=False):
    """Rasterise n soft discs (wrap-around). mask(row, col)->prob filters placement. Returns (cover, height)."""
    rng = np.random.default_rng(seed)
    cov = np.zeros((H, W), np.float32); hgt = np.zeros((H, W), np.float32)
    placed = 0; tries = 0
    while placed < n and tries < n * 20:
        tries += 1
        cy, cx = rng.random() * H, rng.random() * W
        if mask is not None and rng.random() > mask(int(cy) % H, int(cx) % W):
            continue
        placed += 1
        r = rng.uniform(rmin, rmax)
        rx = r * aspect
        y0, y1 = int(cy - r) - 1, int(cy + r) + 2
        x0, x1 = int(cx - rx) - 1, int(cx + rx) + 2
        yy, xx = np.mgrid[y0:y1, x0:x1]
        d = np.sqrt(((yy - cy) / r) ** 2 + ((xx - cx) / rx) ** 2)
        c = np.clip((1 - d) * 3, 0, 1)
        hh = np.clip(1 - d * d, 0, 1) ** 0.5
        if ring:   # volcano-shaped (barnacle): dark pit in the middle
            hh = hh * (1 - 0.8 * np.exp(-(d / 0.35) ** 2))
        cov[yy % H, xx % W] = np.maximum(cov[yy % H, xx % W], c)
        hgt[yy % H, xx % W] = np.maximum(hgt[yy % H, xx % W], hh)
    return cov, hgt

def loop_tube(pts, nrm, r, m, sides=5, us=12.0, name="loop"):
    """Closed rope loop in (roughly) one plane with normal nrm: twist-free frames, seamless UVs."""
    P = [Vector(p) for p in pts]
    N = len(P); nrm = Vector(nrm).normalized()
    verts, faces, fuv = [], [], []
    Ls = [0.0]
    for i in range(1, N + 1):
        Ls.append(Ls[-1] + (P[i % N] - P[i - 1]).length)
    tot = Ls[-1]
    for i in range(N):
        T = (P[(i + 1) % N] - P[i - 1]).normalized()
        a = (nrm - T * nrm.dot(T)).normalized(); b = T.cross(a)
        for k in range(sides):
            th = 2 * math.pi * k / sides
            verts.append(P[i] + (a * math.cos(th) + b * math.sin(th)) * r)
    rep = max(1, round(tot * us))
    for i in range(N):
        i2 = (i + 1) % N
        for k in range(sides):
            k2 = (k + 1) % sides
            faces.append((i * sides + k, i * sides + k2, i2 * sides + k2, i2 * sides + k))
            u0 = Ls[i] / tot * rep; u1 = Ls[i + 1] / tot * rep
            fuv.append(((u0, k / sides), (u0, (k + 1) / sides), (u1, (k + 1) / sides), (u1, k / sides)))
    o = mk(verts, faces, m, name, True, fuv=fuv)
    recalc_normals(o)
    return o

def spans(x0, x1, rnd, wmin=0.2, wmax=0.32):
    """Split [x0,x1] into random widths that fill it exactly."""
    n = max(1, round((x1 - x0) / ((wmin + wmax) / 2)))
    ws = [rnd.uniform(wmin, wmax) for _ in range(n)]
    k = (x1 - x0) / sum(ws)
    out = []; x = x0
    for w in ws:
        out.append((x, x + w * k)); x += w * k
    return out

# ====================================================================== FOUNDATION (2 x 2 m raft tile, deck top at z=0)

def T_deck(seed=7000, S=1024):
    """Deck-board atlas: 4 horizontal bands (v), one board type each. Inside a band u runs along the
    2 m board (0..1), v across its width, so edge grime, end checks and the rusty halo of every nail
    (boards are nailed to the stringers at x=+-0.63) line up with the geometry."""
    B = S // 4
    specs = [((0.60, 0.56, 0.50), 0.70, 36, None), ((0.53, 0.43, 0.32), 0.42, 44, None),
             ((0.66, 0.61, 0.54), 0.55, 30, None), ((0.46, 0.38, 0.30), 0.45, 48, (0.30, 0.42, 0.42))]
    rgb = np.zeros((S, S, 3), np.float32); hh = np.zeros((S, S), np.float32)
    u, v = uvgrid(S)
    rng = np.random.default_rng(seed)
    for bi, (base, weat, rings, paint) in enumerate(specs):
        c, h = T_wood(base, seed + 13 * bi, weather=weat, rings=rings, knots=2 + bi % 2, cracks=9, S=S)
        rows = slice(bi * B, (bi + 1) * B)
        c = c[rows].copy(); h = h[rows].copy()
        bu = u[rows]; bv = (v[rows] * S - bi * B) / B
        um, vm = bu * 2.0, bv * 0.25                    # metres along / across a typical board
        e = np.minimum(bv, 1 - bv)
        en = np.minimum(bu, 1 - bu)
        n1 = fnoise(S, 30, 30, seed + 100 + bi)[rows]; n2 = fnoise(S, 6, 6, seed + 120 + bi)[rows]
        # rounded, grimy long edges and dirty end grain
        c *= (1 - 0.38 * np.exp(-e / 0.035))[..., None]
        h -= 1.4 * sst(0.07, 0.0, e)
        c *= (1 - 0.3 * np.exp(-en / 0.012))[..., None]
        # end checks running in from both board ends
        for _ in range(5):
            cv = rng.uniform(0.15, 0.85); ln = rng.uniform(0.02, 0.09); side = rng.random() < 0.5
            d_end = bu if side else 1 - bu
            on = np.clip(1 - d_end / ln, 0, 1)
            cr = np.exp(-(((bv - cv) * B) / 0.9) ** 2) * on
            c *= (1 - 0.6 * cr)[..., None]; h -= 3.0 * cr
        # nails: dark hole, rust halo, rust bleeding along the grain
        for nu in (0.1835, 0.8165):
            for nv in (0.27, 0.73):
                du = (bu - nu - rng.uniform(-0.002, 0.002)) * 2.0; dv = (bv - nv) * 0.25
                d = np.sqrt(du * du + dv * dv)
                halo = np.exp(-(d / 0.014) ** 2) * (0.7 + 0.3 * n2)
                streak = np.exp(-(dv / 0.005) ** 2) * np.exp(-np.abs(du) / 0.06) * (0.5 + 0.5 * np.clip(n1, 0, 1))
                rust = np.clip(halo * 0.75 + streak * 0.45, 0, 1)[..., None]
                c = lerp(c, colr(0.8 + 0.2 * n2, (0.30, 0.17, 0.09)), rust * 0.8)
                h -= 2.0 * np.exp(-(d / 0.006) ** 2)
        # old nail holes from the board's previous life
        for _ in range(7):
            hu, hv = rng.random(), rng.uniform(0.15, 0.85)
            d = np.sqrt(((bu - hu) * 2.0) ** 2 + ((bv - hv) * 0.25) ** 2)
            hol = np.exp(-(d / 0.0035) ** 2)
            c *= (1 - 0.7 * hol)[..., None]; c = lerp(c, colr(0.8, (0.33, 0.2, 0.12)), (np.exp(-(d / 0.01) ** 2) * 0.4)[..., None])
            h -= 2.0 * hol
        # salvaged boat board: flaking old paint, worn away along the edges and where feet go
        if paint is not None:
            pn = fnoise(S, 26, 14, seed + 140)[rows] + 0.5 * fnoise(S, 5, 5, seed + 141)[rows]
            pm = np.clip((pn - 0.45 - 1.2 * np.exp(-e / 0.08) - 0.6 * sst(0.25, 0.5, e)) * 4.0, 0, 1)
            pcol = colr(0.85 + 0.12 * n2, paint)
            pcol = lerp(pcol, colr(0.9, (0.55, 0.62, 0.6)), np.clip(n1 * 0.4, 0, 1)[..., None])   # chalky fade
            c = lerp(c, pcol, pm[..., None])
            edge = np.clip(pm * (1 - pm) * 4, 0, 1)
            c *= (1 - 0.25 * edge)[..., None]
            h += 0.5 * pm
        # foot-polished middle, water stains near the ends
        c *= (1 + 0.05 * sst(0.15, 0.4, e))[..., None]
        st = np.clip(fnoise(S, 60, 40, seed + 160 + bi)[rows] - 1.0, 0, 1) * sst(0.25, 0.0, en)
        c *= (1 - 0.3 * st)[..., None]
        rgb[rows] = c; hh[rows] = h
    return rgb, hh

def T_driftlog(seed=7100, S=1024):
    """Sun-bleached debarked log. u along the log (tiles), v around it: v=0 top, 0.25/0.75 the
    flanks at the waterline, 0.5 the keel. Below the line: dark wet wood, a green algae fringe,
    slime and barnacles; just above: damp band with a crust of salt."""
    u, v = uvgrid(S)
    fib = fnoise(S, 110, 1.2, seed)
    grain = np.abs(fnoise(S, 240, 2.4, seed + 1))
    big = fnoise(S, 300, 180, seed + 2)
    crk = np.abs(fnoise(S, 420, 1.6, seed + 3)) * (1.0 + 0.6 * np.clip(fnoise(S, 120, 60, seed + 4), -1, 1))
    crack = np.exp(-(crk / 0.03) ** 2) * np.clip(fnoise(S, 260, 40, seed + 5) - 0.5, 0, 1) * 1.5
    holes = np.clip(fnoise(S, 3, 3, seed + 6) - 2.7, 0, 1)
    val = 0.84 + 0.035 * fib - 0.12 * np.clip(1 - grain * 2.2, 0, 1) ** 3 + 0.07 * big - 0.5 * crack - 0.6 * holes
    col = colr(val, (0.71, 0.68, 0.62))
    col = lerp(col, colr(val, (0.64, 0.55, 0.44)), np.clip(0.35 - 0.3 * big, 0, 1)[..., None])
    h = 0.5 * fib - 0.9 * np.clip(1 - grain * 2.2, 0, 1) ** 3 - 2.4 * crack - 2.0 * holes
    # knots
    rng = np.random.default_rng(seed)
    for _ in range(4):
        cu, cv = rng.random(), rng.choice([rng.uniform(0.05, 0.2), rng.uniform(0.8, 0.95)])
        du = np.minimum(abs(u - cu), 1 - abs(u - cu)); dv = np.minimum(abs(v - cv), 1 - abs(v - cv))
        d = np.sqrt((du / 1.6) ** 2 + dv ** 2) * S
        k = np.exp(-(d / 9.0) ** 2); sw = np.exp(-(d / 26.0) ** 2) * (np.sin(d * 0.6) * 0.5 + 0.5)
        col *= (1 - 0.5 * k - 0.1 * sw)[..., None]; h -= 1.5 * k - 0.4 * sw
    # --- waterline (ragged, slightly different along the log)
    wl = 0.245 + 0.012 * fnoise(S, 60, 60, seed + 7)[0:1, :] + 0.006 * fnoise(S, 8, 8, seed + 8)
    depth = np.minimum(v - wl, (1 - wl) - v)                     # >0 under water
    nA = fnoise(S, 14, 14, seed + 9); nB = fnoise(S, 40, 30, seed + 10)
    damp = sst(-0.07, -0.005, depth)
    col = lerp(col, col * np.array((0.62, 0.62, 0.58), np.float32), damp[..., None] * 0.8)
    salt = np.exp(-((depth + 0.022) / 0.01) ** 2) * np.clip(nA + 0.3, 0, 1)
    col = lerp(col, colr(0.9 + 0.08 * nA, (0.86, 0.85, 0.81)), salt[..., None] * 0.7)
    wet = sst(-0.004, 0.01, depth)
    wetc = col * np.array((0.42, 0.44, 0.36), np.float32)
    col = lerp(col, wetc, wet[..., None])
    fringe = np.exp(-((depth - 0.035) / 0.03) ** 2) * np.clip(0.6 + 0.5 * nA + 0.3 * nB, 0, 1) * wet
    col = lerp(col, colr(0.85 + 0.25 * nA, (0.22, 0.33, 0.10)), fringe[..., None] * 0.9)
    slime = sst(0.05, 0.13, depth) * np.clip(0.7 + 0.4 * nB, 0, 1)
    col = lerp(col, colr(0.8 + 0.2 * nA, (0.11, 0.15, 0.07)), slime[..., None] * 0.85)
    h = h * (1 - 0.5 * wet) + 0.6 * fringe * nA + 0.4 * slime * nA
    deep = lambda r, c: float(np.clip((0.5 - abs(r / S - 0.5) - 0.32) * 12, 0, 1))
    bc, bh = stamp(S, S, 900, 2.0, 5.5, seed + 11, mask=deep, aspect=0.5, ring=True)
    col = lerp(col, colr(0.75 + 0.15 * nA, (0.74, 0.72, 0.66)) * (0.55 + 0.45 * bh[..., None]), bc[..., None] * 0.9)
    h += 1.6 * bh
    return col, h

def T_endgrain_bleached(seed=7200, S=512):
    """Weathered saw-cut end of a driftwood log (disc centred at 0.5,0.5, radius ~0.22)."""
    u, v = uvgrid(S)
    du = u - 0.5; dv = v - 0.5
    r = np.sqrt(du * du + dv * dv); ang = np.arctan2(dv, du)
    n = fnoise(S, 30, 30, seed); n2 = fnoise(S, 4, 4, seed + 1)
    ring = np.sin((r * 130 + n * 0.7) * 2 * math.pi) * 0.5 + 0.5
    crk = np.zeros_like(r)
    rng = np.random.default_rng(seed)
    for _ in range(5):
        a0 = rng.uniform(-math.pi, math.pi); ln = rng.uniform(0.05, 0.17)
        da = np.angle(np.exp(1j * (ang - a0 - 0.15 * n)))
        w = np.exp(-((da * r * S) / (0.6 + 1.2 * r / 0.22)) ** 2)
        crk = np.maximum(crk, w * sst(0.22 - ln, 0.22 - ln + 0.03, r) * (r < 0.235) * rng.uniform(0.5, 1.0))
    pith = np.exp(-(r / 0.012) ** 2)
    val = 0.78 + 0.1 * ring + 0.06 * n + 0.05 * n2 - 0.35 * crk - 0.3 * pith
    col = colr(val, (0.64, 0.60, 0.54))
    col = lerp(col, colr(val, (0.58, 0.50, 0.40)), np.clip(0.5 - r / 0.22, 0, 1)[..., None] * 0.6)
    col = lerp(col, colr(val * 0.8, (0.45, 0.43, 0.40)), sst(0.19, 0.235, r)[..., None])
    return col, ring * 0.5 - crk * 2.5 + 0.3 * n2

def M_DECK():
    return cached("deck", lambda: tex_mat("rp_deck", *_tc("deck", lambda: T_deck(7000)), 0.86, 1.5))

def M_LOGW():
    return cached("logw", lambda: tex_mat("rp_driftlog", *_tc("logw", lambda: T_driftlog(7100)), 0.88, 1.8))

def M_ENDB():
    return cached("endb", lambda: tex_mat("rp_endgrain", *_tc("endb", lambda: T_endgrain_bleached(7200)), 0.9, 1.4))

def M_ROPEW():
    """Sun-greyed hemp rope."""
    return cached("ropew", lambda: tex_mat("rp_rope", *_tc("ropew", lambda: T_rope((0.58, 0.51, 0.40), 7300, twists=3, strands=3)), 0.95, 2.0))

def _driftlog(x0, x1, y, zc, r, rnd, uoff, nseg=12, sides=14, seed=0):
    """Debarked log along X: irregular round section, gentle taper and sweep, angled saw cuts.
    UV: u along (2 m = 0.5), v around from the top (matches T_driftlog's waterline)."""
    lw, le = M_LOGW(), M_ENDB()
    taper = rnd.uniform(-0.12, 0.12); ph = rnd.uniform(0, 6.28)
    sweep_y = rnd.uniform(-0.01, 0.01)
    cut = (rnd.uniform(-0.05, 0.05), rnd.uniform(-0.05, 0.05))
    off = Vector((seed * 3.1, seed * 1.7, seed * 2.3))
    verts, faces, fuv, fmi = [], [], [], []
    ring_c = []
    ts = [0.0, 0.012] + [i / (nseg - 2) for i in range(1, nseg - 2)] + [0.988, 1.0]
    nseg = len(ts) - 1
    for i, t in enumerate(ts):
        x = x0 + (x1 - x0) * t
        rr = r * (1 + taper * (t - 0.5)) * (1 + 0.025 * math.sin(t * 6.0 + ph))
        if i in (0, nseg):
            rr *= 0.93     # weathered, rounded-off saw cut
        cy = y + sweep_y * math.sin(math.pi * t)
        ring_c.append(Vector((x, cy, zc)))
        for k in range(sides):
            th = 2 * math.pi * k / sides
            nz = noise.noise(Vector((x * 2.2, math.cos(th) * 0.9, math.sin(th) * 0.9)) + off)
            ro = rr * (1 + 0.04 * nz) * (1 + 0.03 * math.cos(2 * th))
            if math.cos(th) > 0:       # keep the crest straight: the stringers rest on it
                ro = rr + (ro - rr) * (1 - math.cos(th) ** 4)
            py = math.sin(th) * ro; pz = math.cos(th) * ro
            px = x
            if i == 0: px = x0 + cut[0] * pz
            if i == nseg: px = x1 + cut[1] * pz
            verts.append((px, cy + py, zc + pz))
    for i in range(nseg):
        for k in range(sides):
            k2 = (k + 1) % sides
            faces.append((i * sides + k, i * sides + k2, (i + 1) * sides + k2, (i + 1) * sides + k))
            u0 = uoff + (verts[i * sides][0] - x0) * 0.25; u1 = uoff + (verts[(i + 1) * sides][0] - x0) * 0.25
            fuv.append(((u0, k / sides), (u0, (k + 1) / sides), (u1, (k + 1) / sides), (u1, k / sides)))
            fmi.append(0)
    # end caps: fan around a slightly domed, checked centre
    for i, sgn in ((0, -1), (nseg, 1)):
        c = len(verts)
        cc = ring_c[i]
        verts.append((cc.x + sgn * 0.004, cc.y, cc.z))
        rot = rnd.uniform(0, 6.28)
        for k in range(sides):
            k2 = (k + 1) % sides
            f = (c, i * sides + k, i * sides + k2) if sgn > 0 else (c, i * sides + k2, i * sides + k)
            faces.append(f)
            uvs = []
            for vi in f:
                if vi == c:
                    uvs.append((0.5, 0.5))
                else:
                    p = Vector(verts[vi]) - cc
                    a = math.atan2(p.z, p.y) + rot; rad = 0.225 * (Vector((0, p.y, p.z)).length / r)
                    uvs.append((0.5 + math.cos(a) * rad, 0.5 + math.sin(a) * rad))
            fuv.append(tuple(uvs)); fmi.append(1)
    o = mk(verts, faces, [lw, le], "log", True, fuv=fuv, fmi=fmi)
    recalc_normals(o)
    return o

def _half_round(x, y0, y1, ztop, hw, depth, rnd, nseg=8, sides=7):
    """Split pole (flat face up at ztop) along Y: the stringer under the deck boards."""
    lw, le = M_LOGW(), M_ENDB()
    verts, faces, fuv, fmi = [], [], [], []
    prof = [(-hw, 0.0)] + [(-hw * math.cos(math.pi * k / sides), -depth * math.sin(math.pi * k / sides)) for k in range(1, sides)] + [(hw, 0.0)]
    P = len(prof)
    for i in range(nseg + 1):
        t = i / nseg
        y = y0 + (y1 - y0) * t
        wob = 0.006 * math.sin(t * 5 + x * 3)
        for (px, pz) in prof:
            verts.append((x + px + wob, y, ztop + pz * (1 + 0.04 * math.sin(t * 7 + px * 20))))
    for i in range(nseg):
        for k in range(P):
            k2 = (k + 1) % P
            faces.append((i * P + k, i * P + k2, (i + 1) * P + k2, (i + 1) * P + k))
            ua = (verts[i * P][1] - y0) * 0.25 + 0.37; ub = (verts[(i + 1) * P][1] - y0) * 0.25 + 0.37
            va = -0.12 + 0.24 * k / (P - 1); vb = -0.12 + 0.24 * ((k + 1) if k2 else P - 1) / (P - 1)
            fuv.append(((ua, va), (ua, vb), (ub, vb), (ub, va))); fmi.append(0)
    for i in (0, nseg):
        f = tuple(i * P + k for k in range(P))
        faces.append(f if i else f[::-1])
        fuv.append(tuple((0.5 + verts[q][0] - x, 0.5 + (verts[q][2] - ztop) * 2.0 + 0.1) for q in (f if i else f[::-1])))
        fmi.append(1)
    o = mk(verts, faces, [lw, le], "stringer", True, fuv=fuv, fmi=fmi)
    recalc_normals(o)
    return o

def _deck_board(xa, xb, ya, yb, band, flip, rnd, t=0.038, nx=6, cutA=0.0, cutB=0.0, ufull=(-1.0, 1.0)):
    """One deck board, top face at z<=0 (cupped, sagging between the stringers, slightly twisted).
    UV into the T_deck band `band`: u along the board (normalised to ufull), v across its width."""
    m = M_DECK()
    w = yb - ya; cy = (ya + yb) / 2; c = 0.006
    cup = rnd.uniform(0.0008, 0.0028); sag = rnd.uniform(0.0, 0.003); tw = rnd.uniform(-0.003, 0.003)
    prof = [(-w / 2, -t), (w / 2, -t), (w / 2, -c), (w / 2 - c, 0.0), (0.0, -cup), (-w / 2 + c, 0.0), (-w / 2, -c)]
    P = len(prof)
    def U(x):
        uu = (x - ufull[0]) / (ufull[1] - ufull[0])
        return 1 - uu if flip else uu
    def V(py):
        return (band + 0.012 + 0.976 * (py + w / 2) / w) / 4.0
    verts = []
    for i in range(nx + 1):
        tt = i / nx
        for (py, pz) in prof:
            xA = xa + cutA * (py / w); xB = xb + cutB * (py / w)
            x = xA + (xB - xA) * tt
            dz = -sag * math.sin(math.pi * tt) + tw * (tt - 0.5) * (py / w) * 2 - abs(tw) * 0.5
            verts.append((x, cy + py, pz + dz))
    faces, fuv = [], []
    for i in range(nx):
        for k in range(P):
            k2 = (k + 1) % P
            q = (i * P + k, i * P + k2, (i + 1) * P + k2, (i + 1) * P + k)
            faces.append(q)
            uvs = []
            for vi, kk in zip(q, (k, k2, k2, k)):
                x = verts[vi][0]
                # side faces sample a strip just inside the band: the band's outer texels carry the dark edge
                # grime and a steep normal ramp, which made the board sides read as a dark teal stripe
                if k == 1:   # right side face
                    vv = (band + 0.91 + 0.03 * (prof[kk][1] / t)) / 4.0
                elif k == 6:
                    vv = (band + 0.09 - 0.03 * (prof[kk][1] / t)) / 4.0
                else:
                    vv = V(prof[kk][0])
                uvs.append((U(x), vv))
            fuv.append(tuple(uvs))
    for i in (0, nx):
        f = tuple(i * P + k for k in range(P))
        faces.append(f)
        ue = 0.004 if (i == 0) != flip else 0.996
        fuv.append(tuple((ue, V(prof[k][0])) for k in range(P)))
    o = mk(verts, faces, m, "board", True, fuv=fuv)
    recalc_normals(o)
    wn(o, 60)
    return o

def _nail_head(x, y, z, rnd, r=0.0075):
    o = lathe([(0.0, 0.0028), (r * 0.6, 0.0024), (r, 0.0012), (r * 1.02, -0.004)], 7, M_RUST(), "nail", smooth=True, us=4, vs=4)
    o.location = (x, y, z); o.rotation_euler = (rnd.uniform(-0.08, 0.08), rnd.uniform(-0.08, 0.08), rnd.uniform(0, 6.28))
    return o

def _lashing_loop(xs, y, zc, r, d, ztop, hw, rope_r, m):
    """Diagonal rope turn binding a stringer (half-width hw, flat top ztop) onto the log (y, zc, r):
    goes over the stringer, down its flank and round under the log, in the vertical plane along d."""
    d = Vector((d[0], d[1], 0)).normalized()
    rp = r + rope_r * 0.9
    sx = abs(d.x) if abs(d.x) > 1e-6 else 1.0
    sy = abs(d.y) if abs(d.y) > 1e-6 else 1.0
    def P(s, z):
        return Vector((xs, y, 0)) + d * s + Vector((0, 0, z))
    pts = []
    top_hw = (hw + rope_r) / sx
    for s in (-0.55 * top_hw, 0.0, 0.55 * top_hw):
        pts.append(P(s, ztop - rope_r * 0.2))
    pts.append(P(top_hw * 1.02, ztop - 0.016))
    # round the log: ellipse in this plane (log axis along X, so distance from axis = s*|d.y|)
    phi0 = math.asin(min(0.95, (top_hw * 1.15) * sy / rp))
    n = 10
    for j in range(n + 1):
        ph = phi0 + (2 * math.pi - 2 * phi0) * j / n
        pts.append(P(rp * math.sin(ph) / sy, zc + rp * math.cos(ph)))
    pts.append(P(-top_hw * 1.02, ztop - 0.016))
    return loop_tube(pts, d.cross(Vector((0, 0, 1))), rope_r, m, 5, us=14.0, name="lash")

def m_foundation():
    begin(7001); rnd = random.Random(7001)
    ropem = M_ROPEW()
    # --- five bleached logs along X; crests level at z=-0.10, so the deck stays at z=0
    logs = []
    for i, y in enumerate((-0.8, -0.4, 0.0, 0.4, 0.8)):
        r = rnd.uniform(0.172, 0.19)
        y = y + rnd.uniform(-0.012, 0.012)
        y = max(-0.975 + r, min(0.975 - r, y))
        ztop = -0.10 - rnd.uniform(0.0, 0.005)
        zc = ztop - r
        x0 = -0.978 + rnd.uniform(0.0, 0.045); x1 = 0.978 - rnd.uniform(0.0, 0.045)
        _driftlog(x0, x1, y, zc, r, rnd, uoff=rnd.random(), seed=i + 1)
        logs.append((y, zc, r))
    # --- two split-pole stringers across the logs, lashed at every crossing
    XS = (-0.63, 0.63)
    for xs in XS:
        _half_round(xs, -0.988, 0.988, -0.04, 0.066, 0.072, rnd)
        for (y, zc, r) in logs:
            for d in ((1, 1), (1, -1)):
                _lashing_loop(xs, y, zc, r, d, -0.04, 0.066, 0.0085, ropem)
    # --- deck boards of uneven width with gaps, nailed to the stringers
    sp = spans(-0.995, 0.995, rnd, 0.18, 0.30)
    bands = []
    for k in range(len(sp)):
        cand = [b for b in range(4) if (not bands or b != bands[-1]) and not (b == 3 and 3 in bands)]
        cand = [b for b in cand if bands.count(b) < 3] or cand
        bands.append(rnd.choice(cand))
    split_k = len(sp) // 2 - 1
    for k, (a, b) in enumerate(sp):
        g = rnd.uniform(0.006, 0.013)
        ya = a + (g / 2 if k > 0 else 0.003); yb = b - (g / 2 if k < len(sp) - 1 else 0.003)
        w = yb - ya; cy = (ya + yb) / 2
        flip = rnd.random() < 0.5
        cutA = rnd.uniform(-0.02, 0.02); cutB = rnd.uniform(-0.02, 0.02)
        if k == 2:
            cutB = -0.045   # broken, splintered end
        xa = -0.995 + abs(cutA) / 2 + rnd.uniform(0.0, 0.025); xb = 0.995 - abs(cutB) / 2 - rnd.uniform(0.0, 0.025)
        if k == split_k:     # board made of two lengths butted over a stringer
            jx = XS[1]
            _deck_board(xa, jx - 0.004, ya, yb, bands[k], flip, rnd, cutA=cutA, ufull=(-1.0, 1.0))
            _deck_board(jx + 0.004, xb, ya, yb, 2 if bands[k] != 2 else 0, not flip, rnd, nx=2, cutB=cutB, ufull=(-1.0, 1.0))
            nail_x = [XS[0], jx - 0.03, jx + 0.03]
        else:
            _deck_board(xa, xb, ya, yb, bands[k], flip, rnd, cutA=cutA, cutB=cutB, ufull=(-1.0, 1.0))
            nail_x = list(XS)
        for nx_ in nail_x:
            for q in (-1, 1):
                if w < 0.2 and q == 1 and rnd.random() < 0.5:
                    continue
                _nail_head(nx_ + rnd.uniform(-0.012, 0.012), cy + q * w * 0.23 + rnd.uniform(-0.01, 0.01), 0.0, rnd)
    finish("foundation")

# ====================================================================== WRECK (half-sunk fishing boat on the reef)
# Game: origin sits 0.45 m below the sea surface (water at z=+0.45); three crates are dropped at
# (x in +-0.7, y = 2.4 / 0.5 / -1.4, z centre -0.1) and a note at (0.3, -0.4, 0.1); collision = trimesh.

WR_YB, WR_YS = -3.9, 3.5          # stem head / transom (upright hull coordinates)
WR_WATER = 0.45
WR_PIV = Vector((0.0, 0.5, -0.52))
WR_ROT = (Matrix.Rotation(-0.035, 4, "X") @ Matrix.Rotation(0.18, 4, "Y"))   # bow lifted onto the reef, listing to starboard
WR_TAGS = {}

def wr_B(y):
    if y < 0.3:
        un = min(1.0, (0.3 - y) / (0.3 - WR_YB))
        return 1.4 * max(0.0, 1 - un ** 2.2) ** 0.62
    vn = (y - 0.3) / (WR_YS - 0.3)
    return 1.4 * (1 - 0.3 * vn ** 2)

def wr_Zs(y):
    if y < 0.3:
        un = min(1.0, (0.3 - y) / (0.3 - WR_YB)); return 0.8 + 0.58 * un ** 2
    vn = (y - 0.3) / (WR_YS - 0.3); return 0.8 + 0.22 * vn ** 2

def wr_Zk(y):
    if y < -2.5:
        q = min(1.0, (-2.5 - y) / (-2.5 - WR_YB))
        return -0.84 + (wr_Zs(WR_YB) - 0.02 + 0.84) * q ** 1.9
    return -0.84 + 0.05 * max(0.0, (y - 2.0) / 1.5)

def wr_S(y, t, side):
    B = wr_B(y); Zs = wr_Zs(y); Zk = wr_Zk(y); D = Zs - Zk
    th = t * math.pi / 2
    bow = min(1.0, max(0.0, ((0.3 - y) / (0.3 - WR_YB)) * 1.6 - 0.6)) if y < 0.3 else 0.0
    xs = math.sin(th) * (1 - bow) + t * bow
    zz = ((1 - math.cos(th)) * 0.8 + 0.2 * t) * (1 - bow) + t ** 1.15 * bow
    return Vector((side * B * xs, y, Zk + D * zz))

def wr_N(y, t, side):
    e = 1e-3
    a = wr_S(y, min(1, t + e), side) - wr_S(y, max(0, t - e), side)
    b = wr_S(y + e, t, side) - wr_S(y - e, t, side)
    n = a.cross(b)
    if n.length < 1e-9:
        n = Vector((side, 0, -0.3))
    n.normalize()
    q = Vector((0, y, wr_Zk(y) + 0.6 * (wr_Zs(y) - wr_Zk(y))))
    if n.dot(wr_S(y, t, side) - q) < 0:
        n = -n
    return n

def wr_xh(y, z, side=1, inset=0.0):
    """Half-width of the hull's inner skin at height z (bisection on t)."""
    lo, hi = 0.0, 1.0
    if z <= wr_S(y, 0, side).z: return 0.0
    if z >= wr_S(y, 1, side).z: return abs(wr_S(y, 1, side).x) - inset
    for _ in range(30):
        m = (lo + hi) / 2
        if wr_S(y, m, side).z < z: lo = m
        else: hi = m
    return abs(wr_S(y, lo, side).x) - inset

def strip(C, W, N, w, th, tags=(1, 0, 0), us=0.8, vs=0.8, name="strip", jag=(0.0, 0.0), rnd=None):
    """Board along centreline C (outer-face centre), across W, outward N; width w (scalar or list),
    thickness th inward. tags = (outer, inner, edges+caps). jag: random splinter length at each end."""
    n = len(C)
    verts = []
    for i in range(n):
        ww = w[i] if isinstance(w, (list, tuple)) else w
        a = C[i] - W[i] * ww / 2; b = C[i] + W[i] * ww / 2
        q = [a, b, b - N[i] * th, a - N[i] * th]
        if rnd is not None and ((i == 0 and jag[0] > 0) or (i == n - 1 and jag[1] > 0)):
            d = (C[1] - C[0]) if i == 0 else (C[-1] - C[-2])
            d.normalize(); j = jag[0] if i == 0 else jag[1]
            sgn = -1 if i == 0 else 1
            q = [p + d * sgn * rnd.uniform(-j, j) for p in q]
        verts += q
    Ls = [0.0]
    for i in range(1, n):
        Ls.append(Ls[-1] + (C[i] - C[i - 1]).length)
    uo = (rnd.random() * 5) if rnd else 0.0
    faces, fuv, tg = [], [], []
    for i in range(n - 1):
        o, p = 4 * i, 4 * (i + 1)
        wo = w[i] if isinstance(w, (list, tuple)) else w
        wp = w[i + 1] if isinstance(w, (list, tuple)) else w
        u0, u1 = Ls[i] * us + uo, Ls[i + 1] * us + uo
        faces.append((o, p, p + 1, o + 1)); fuv.append(((u0, 0), (u1, 0), (u1, wp * vs), (u0, wo * vs))); tg.append(tags[0])
        faces.append((o + 3, o + 2, p + 2, p + 3)); fuv.append(((u0, 0.5), (u0, 0.5 + wo * vs), (u1, 0.5 + wp * vs), (u1, 0.5))); tg.append(tags[1])
        faces.append((o + 1, p + 1, p + 2, o + 2)); fuv.append(((u0, 0.3), (u1, 0.3), (u1, 0.3 + th * vs), (u0, 0.3 + th * vs))); tg.append(tags[2])
        faces.append((o, o + 3, p + 3, p)); fuv.append(((u0, 0.2), (u0, 0.2 + th * vs), (u1, 0.2 + th * vs), (u1, 0.2))); tg.append(tags[2])
    for i in (0, n - 1):
        o = 4 * i
        faces.append((o, o + 1, o + 2, o + 3) if i else (o + 3, o + 2, o + 1, o))
        fuv.append(((0.1, 0.1), (0.1 + 0.1, 0.1), (0.2, 0.12), (0.1, 0.12))); tg.append(tags[2])
    o = mk(verts, faces, WR_MATS(), name, False, fuv=fuv)
    recalc_normals(o)
    WR_TAGS[o.name] = tg
    return o

def WR_MATS():
    def wet_wood():
        S = TS
        rgb, h = T_wood((0.32, 0.27, 0.21), 7400, 0.15, rings=11, knots=2, cracks=5)
        n = fnoise(S, 40, 30, 7401); n2 = fnoise(S, 6, 6, 7402)
        alg = np.clip(0.55 + 0.5 * n, 0, 1)[..., None]
        rgb = lerp(rgb * 0.7, colr(0.85 + 0.3 * n2, (0.15, 0.21, 0.09)), alg * 0.75)
        cl = fnoise(S, 30, 30, 7404)
        bc, bh = stamp(S, S, 260, 2.0, 5.0, 7403, mask=lambda r, c: float(cl[r, c] > 0.9), ring=True)
        rgb = lerp(rgb, colr(0.75 + 0.15 * n2, (0.58, 0.56, 0.50)) * (0.45 + 0.55 * bh[..., None]), bc[..., None] * 0.85)
        return rgb, h * 0.5 + 0.5 * n2 * alg[..., 0] + 1.6 * bh
    def paint(base, seed, cover=0.55):
        S = TS
        rgb, h = T_wood((0.50, 0.46, 0.40), seed, 0.7, rings=12, knots=1, cracks=7)
        pn = fnoise(S, 24, 5, seed + 1) + 0.4 * fnoise(S, 4, 3, seed + 2)
        pm = np.clip((pn + cover) * 3.5, 0, 1)
        n = fnoise(S, 80, 60, seed + 3)
        pc = colr(0.86 + 0.1 * fnoise(S, 3, 3, seed + 4) + 0.05 * n, base)
        pc = lerp(pc, colr(0.92, (0.80, 0.80, 0.76)), np.clip(0.25 + 0.2 * n, 0, 1)[..., None])   # chalky, sun-faded
        rgb = lerp(rgb, pc, pm[..., None])
        rgb *= (1 - 0.3 * np.clip(pm * (1 - pm) * 4, 0, 1))[..., None]
        return rgb, h * (1 - pm) + 0.6 * pm
    def antifoul():
        S = TS
        rgb, h = paint((0.38, 0.15, 0.10), 7420, 0.8)
        n = fnoise(S, 50, 22, 7425); n2 = fnoise(S, 5, 5, 7426)
        alg = np.clip(0.35 + 0.6 * n, 0, 1)[..., None]
        rgb = lerp(rgb * 0.75, colr(0.8 + 0.3 * n2, (0.14, 0.19, 0.08)), alg * 0.8)
        cl = fnoise(S, 34, 30, 7428)
        bc, bh = stamp(S, S, 420, 2.0, 5.5, 7427, mask=lambda r, c: float(cl[r, c] > 0.6), ring=True)
        rgb = lerp(rgb, colr(0.75 + 0.15 * n2, (0.60, 0.58, 0.52)) * (0.45 + 0.55 * bh[..., None]), bc[..., None] * 0.9)
        return rgb, h * 0.5 + 0.5 * n2 * alg[..., 0] + 1.8 * bh
    wd = cached("wr_wdry", lambda: tex_mat("wr_wood", *_tc("wr_wdry", lambda: T_wood((0.52, 0.46, 0.39), 7410, 0.62, rings=12, knots=2, cracks=8)), 0.85, 1.6))
    ww = cached("wr_wwet", lambda: tex_mat("wr_wood_wet", *_tc("wr_wwet", wet_wood), 0.55, 1.6))
    pd = cached("wr_pdry", lambda: tex_mat("wr_paint", *_tc("wr_pdry", lambda: paint((0.20, 0.37, 0.42), 7430, 0.35)), 0.75, 1.3))
    pw = cached("wr_pwet", lambda: tex_mat("wr_antifoul", *_tc("wr_pwet", antifoul), 0.55, 1.6))
    ps = cached("wr_psheer", lambda: tex_mat("wr_paint_white", *_tc("wr_psheer", lambda: paint((0.80, 0.77, 0.68), 7440, 0.3)), 0.75, 1.3))
    rp = cached("wr_rope", lambda: tex_mat("wr_rope", *_tc("wr_rope", lambda: T_rope((0.40, 0.35, 0.27), 7450)), 0.9, 2.0))
    return [wd, ww, pd, pw, ps, rp, M_RUST()]

def wr_assign():
    """Per-face material from the face tag and its final height: wet/algae below the splash zone."""
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or o.name not in WR_TAGS:
            continue
        tg = WR_TAGS[o.name]
        mw = o.matrix_world
        for p in o.data.polygons:
            t = tg[p.index] if p.index < len(tg) else 0
            z = (mw @ p.center).z
            wet = z < WR_WATER - 0.12 + 0.05 * math.sin(p.center.y * 3.1 + p.center.x)
            if t in (5, 6): p.material_index = t
            elif t == 1: p.material_index = 3 if wet else 2
            elif t == 2: p.material_index = 3 if wet else 4
            else: p.material_index = 1 if wet else 0

def wr_tag_all(o, t):
    """Register a helper-built object (tube/lathe) for wr_assign with one tag for every face."""
    mats = WR_MATS()
    me = o.data
    me.materials.clear()
    for m in mats:
        me.materials.append(m)
    WR_TAGS[o.name] = [t] * len(me.polygons)
    return o

def _wr_plank(k, side, y0, y1, tb, rnd, n=None, sprung=None, jag=(0.0, 0.0), tags=None):
    t0, t1 = tb[k] + 0.006, tb[k + 1] - 0.006
    n = n or max(3, int((y1 - y0) / 0.28) + 2)
    C, W, N, ws = [], [], [], []
    for i in range(n):
        y = y0 + (y1 - y0) * i / (n - 1)
        a = wr_S(y, t0, side); b = wr_S(y, t1, side)
        nn = (wr_N(y, t0, side) + wr_N(y, t1, side)).normalized()
        c = (a + b) / 2
        if sprung is not None:            # plank torn off its frames: end bent outward and down
            ys, amt = sprung
            f = max(0.0, (y - ys) / (y1 - ys)) if y1 != ys else 0
            c = c + nn * amt * f * f + Vector((0, 0, -0.08 * f * f))
        C.append(c); W.append((b - a).normalized()); N.append(nn); ws.append((b - a).length)
    tg = tags or ((2 if k == len(tb) - 2 else 1), 0, 0)
    return strip(C, W, N, ws, 0.038, tg, us=0.8, vs=0.8, name="plank", jag=jag, rnd=rnd)

def _wr_frame(y, rnd, port_t=1.0, star_t=1.0, w=0.075, th=0.08):
    C, W, N = [], [], []
    ts = [1 - i / 8 for i in range(9)]
    pts = [(-1, t) for t in ts if t <= port_t + 1e-6] + [(1, t) for t in reversed(ts[:-1]) if t <= star_t + 1e-6]
    for side, t in pts:
        nn = wr_N(y, max(t, 0.02), side)
        if t < 0.03: nn = Vector((0, 0, -1))
        C.append(wr_S(y, t, side) - nn * 0.042); W.append(Vector((0, 1, 0))); N.append(nn)
    return strip(C, W, N, w, th, (0, 0, 0), us=1.0, vs=1.0, name="frame", jag=(0.05 if port_t < 1 else 0, 0.05 if star_t < 1 else 0), rnd=rnd)

def _splinters(p, d, r, rnd, n=5, ln=(0.12, 0.35), tag=0):
    """Jagged broken end of a spar/post: a crown of thin wedges along d around point p."""
    d = Vector(d).normalized()
    a = d.cross(Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))).normalized(); b = d.cross(a)
    objs = []
    for k in range(n):
        ang = k / n * 2 * math.pi + rnd.uniform(-0.3, 0.3)
        base = p + (a * math.cos(ang) + b * math.sin(ang)) * r * 0.55
        L = rnd.uniform(*ln)
        tip = base + d * L + (a * math.cos(ang) + b * math.sin(ang)) * rnd.uniform(-0.02, 0.03)
        o = tube([base - d * 0.02, base + d * L * 0.5, tip], lambda t: r * 0.45 * (1 - t) + 0.003, None, 4, "splinter")
        objs.append(wr_tag_all(o, tag))
    return objs

def m_wreck():
    begin(7500); rnd = random.Random(7500)
    WR_TAGS.clear()
    tb = [0.0, 0.1, 0.2, 0.31, 0.42, 0.53, 0.64, 0.75, 0.87, 1.0]
    yb0, ye = WR_YB + 0.07, WR_YS - 0.02
    # ---------------- planking (k=0 garboard ... k=8 sheer strake), with the damage
    for side in (-1, 1):
        for k in range(9):
            pieces = [(yb0, ye, (0, 0), None)]
            if side == -1 and k in (5, 6, 7):        # big hole in the port topsides amidships
                a, b = -1.05 + rnd.uniform(-0.25, 0.1), 0.85 + rnd.uniform(-0.1, 0.3)
                pieces = [(yb0, a, (0, 0.07), None), (b, ye if k < 6 else 2.55 + 0.25 * (k - 6), (0.07, 0.07), None)]
            elif side == -1 and k == 8:
                pieces = [(yb0, -0.75, (0, 0.08), None)]
            elif side == -1 and k == 4:              # sprung plank hanging out of the hole
                pieces = [(yb0, -1.0, (0, 0.05), None), (-1.0, 0.55, (0, 0.08), (-0.4, 0.32)), (0.95, ye, (0.06, 0), None)]
            elif side == 1 and k == 3:
                pieces = [(yb0, 1.55, (0, 0.06), None), (2.5, ye, (0.06, 0), None)]
            for (y0, y1, jg, sp) in pieces:
                _wr_plank(k, side, y0, y1, tb, rnd, sprung=sp, jag=jg)
    # ---------------- frames (ribs), a few snapped on the open port side
    for i in range(14):
        y = -3.05 + i * 0.5
        pt = 1.0
        if y > -0.75: pt = rnd.uniform(0.74, 0.86)
        if -1.2 < y < 1.0 and i % 2 == 0: pt = rnd.uniform(0.5, 0.68)
        if y > 2.4: pt = rnd.uniform(0.45, 0.75)
        _wr_frame(y, rnd, port_t=pt)
    # ---------------- keel + stem as one timber following the profile
    C, W, N = [], [], []
    prof = [(3.42, wr_Zk(3.42))] + [(3.0 - i * 0.5, wr_Zk(3.0 - i * 0.5)) for i in range(12)] + \
           [(-2.6 - i * 0.1, wr_Zk(-2.6 - i * 0.1)) for i in range(1, 14)]
    for i, (y, z) in enumerate(prof):
        ya, za = prof[max(0, i - 1)]; yb_, zb = prof[min(len(prof) - 1, i + 1)]
        tng = Vector((0, yb_ - ya, zb - za)).normalized()
        nn = tng.cross(Vector((1, 0, 0))).normalized()
        if nn.dot(Vector((0, -1.0, 1.0)) - Vector((0, y, z))) > 0: nn = -nn
        C.append(Vector((0, y, z)) + nn * 0.12); W.append(Vector((1, 0, 0))); N.append(nn)
    strip(C, W, N, 0.13, 0.17, (0, 0, 0), name="keel", rnd=rnd)
    # ---------------- transom (port upper boards torn away) + sternpost + rudder
    yT = WR_YS
    zs = [wr_Zk(yT), -0.4, 0.05, 0.5, wr_Zs(yT)]
    for j in range(4):
        z0, z1 = zs[j] + 0.006, zs[j + 1] - 0.006
        x0a, x0b = wr_xh(yT, z0), wr_xh(yT, z1)
        xl0, xl1 = -x0a, -x0b
        if j >= 2: xl0 = xl1 = rnd.uniform(-0.35, -0.15) if j == 2 else 0.25
        C = [Vector(((xl0 + x0a) / 2, yT + 0.02, z0)), Vector(((xl1 + x0b) / 2, yT + 0.02, z1))]
        strip(C, [Vector((1, 0, 0))] * 2, [Vector((0, 1, 0))] * 2, [x0a - xl0, x0b - xl1], 0.045, (2 if j == 3 else 1, 0, 0), name="transom", rnd=rnd, jag=(0, 0))
    strip([Vector((0, yT + 0.03, wr_Zk(yT) - 0.1)), Vector((0, yT + 0.03, wr_Zs(yT) + 0.05))], [Vector((1, 0, 0))] * 2, [Vector((0, 1, 0))] * 2, 0.12, 0.1, (0, 0, 0), name="sternpost", rnd=rnd)
    rud = [Vector((0, yT + 0.12, -0.95)), Vector((0.02, yT + 0.1, 0.0)), Vector((0.03, yT + 0.08, 0.95))]
    o = strip(rud, [Vector((0.25, 1, 0)).normalized()] * 3, [Vector((1, -0.25, 0)).normalized()] * 3, [0.42, 0.3, 0.09], 0.05, (1, 0, 0), name="rudder", rnd=rnd)
    for z in (-0.3, 0.5):
        wr_tag_all(cyl(0.035, 0.12, (0.0, yT + 0.08, z), (0, 0, 0), None, 8, True, "pintle"), 6)
    # ---------------- gunwale rails (outside rubbing strake), port one broken at the hole
    for side in (-1, 1):
        segs = [(yb0 + 0.03, ye - 0.02)] if side == 1 else [(yb0 + 0.03, -0.7)]
        for (y0, y1) in segs:
            n = max(3, int((y1 - y0) / 0.3) + 2)
            C, W, N = [], [], []
            for i in range(n):
                y = y0 + (y1 - y0) * i / (n - 1)
                nn = wr_N(y, 0.99, side)
                up = (wr_S(y, 1.0, side) - wr_S(y, 0.95, side)).normalized()
                C.append(wr_S(y, 1.0, side) + nn * 0.045 - up * 0.04); W.append(up); N.append(nn)
            strip(C, W, N, 0.075, 0.05, (0, 0, 0), name="rail", rnd=rnd, jag=(0.0 if side == 1 else 0.06, 0.06 if side == -1 else 0))
            # inwale / riser on the inside of the frames, carrying thwarts and deck beams
            C2 = [Vector((side * wr_xh(c.y, c.z - 0.08, side, 0.13), c.y, c.z - 0.11)) for c in C]
            strip(C2, [Vector((0, 0, 1))] * n, [Vector((side, 0, 0))] * n, 0.07, 0.045, (0, 0, 0), name="inwale", rnd=rnd)
    # ---------------- foredeck: beams + planks around the mast partner, two boards missing
    for y in (-3.45, -2.95, -2.45, -2.05):
        z = wr_Zs(y) - 0.09; x = wr_xh(y, z, 1, 0.06)
        strip([Vector((-x, y, z)), Vector((0, y, z + 0.03)), Vector((x, y, z))], [Vector((0, 1, 0))] * 3, [Vector((0, 0, 1))] * 3, 0.09, 0.08, (0, 0, 0), name="beam", rnd=rnd)
    for j, xc in enumerate((-0.6, -0.46, -0.32, -0.18, -0.06, 0.06, 0.18, 0.32, 0.46, 0.6)):
        if j in (3, 8): continue
        y1 = -2.0 if j != 1 else -2.75
        ys = [y for y in np.linspace(-3.85, y1, 12) if wr_xh(y, wr_Zs(y) - 0.02, 1, 0.05) > abs(xc) + 0.065]
        if len(ys) < 2: continue
        runs = [ys]
        if j in (4, 5):
            runs = [[y for y in ys if y < -2.48], [y for y in ys if y > -2.2]]
        for rr in runs:
            if len(rr) < 2: continue
            C = [Vector((xc, y, wr_Zs(y) - 0.03 + 0.03 * (1 - abs(xc) / 0.7))) for y in rr]
            strip(C, [Vector((1, 0, 0))] * len(C), [Vector((0, 0, 1))] * len(C), 0.125, 0.035, (0, 0, 0), name="deck", rnd=rnd, jag=(0, 0.05 if rr[-1] > -2.3 or j == 1 else 0))
    # ---------------- thwarts (one at y=-0.4 carries the note) and the cabin sole under the crates
    Ri = WR_ROT.inverted()
    note_up = (Ri @ (Vector((0.3, -0.4, 0.1)) - WR_PIV)) + WR_PIV
    tz = note_up.z - 0.005
    for y in (-0.4,):
        x = wr_xh(y, tz - 0.06, 1, 0.1)
        C = [Vector((-x, y, tz)), Vector((x, y, tz))]
        strip(C, [Vector((0, 1, 0))] * 2, [Vector((0, 0, 1))] * 2, 0.24, 0.05, (0, 0, 0), name="thwart", rnd=rnd)
    sole_up = (Ri @ (Vector((0.0, 0.5, -0.515)) - WR_PIV)) + WR_PIV
    zsole = sole_up.z
    for j, xc in enumerate((-0.62, -0.37, -0.12, 0.12, 0.37, 0.62)):
        ys = np.linspace(-2.0, 3.05, 14)
        ok = [y for y in ys if wr_xh(y, zsole - 0.05, 1, 0.08) > abs(xc) + 0.1]
        runs = [ok]
        if j == 0: runs = [[y for y in ok if y < 0.4], [y for y in ok if y > 1.6]]
        for rr in runs:
            if len(rr) < 2: continue
            C = [Vector((xc, y, zsole)) for y in rr]
            strip(C, [Vector((1, 0, 0))] * len(C), [Vector((0, 0, 1))] * len(C), 0.225, 0.03, (0, 0, 0), name="sole", rnd=rnd, jag=(0.04, 0.04))
    # ---------------- mast stump (stepped on the keel, through the foredeck), snapped high up
    my = -2.3
    mpts = [Vector((0, my, wr_Zk(my) - 0.02 + i * 0.4)) for i in range(10)]
    top = Vector((0, my, 3.0))
    mpts = [p for p in mpts if p.z < top.z - 0.1] + [top]
    o = tube(mpts, lambda t: 0.1 - 0.015 * t, None, 10, "mast")
    wr_tag_all(o, 0)
    _splinters(top, (0, 0, 1), 0.1, rnd, n=6, ln=(0.1, 0.38))
    zd = wr_Zs(my) - 0.02
    wr_tag_all(lathe([(0.108, zd - 0.04), (0.112, zd - 0.02), (0.112, zd + 0.06), (0.108, zd + 0.08)], 12, None, "band", us=3, vs=3), 6).location = (0, my, 0)
    for side in (-1, 1):   # chainplates for the shrouds
        p = wr_S(-2.15, 0.97, side)
        o = cyl(0.012, 0.42, (p.x + side * 0.05, -2.15, p.z - 0.12), (0, side * 0.2, 0), None, 6, True, "chain")
        wr_tag_all(o, 6)
    # ---------------- tilt the whole hull: listing to starboard, bow down, settled on the reef
    bpy.context.view_layer.update()
    M = Matrix.Translation(WR_PIV) @ WR_ROT @ Matrix.Translation(-WR_PIV)
    for o in list(bpy.context.scene.objects):
        if o.type == "MESH":
            o.data.transform(M @ o.matrix_world); o.matrix_world = Matrix.Identity(4)
    mast_top = M @ top
    # ---------------- the broken upper mast: across the awash starboard rail, tip in the sea
    A = Vector((0.28, -1.7, 0.78)); G = Vector((1.55, -0.35, 0.52)); T = Vector((3.2, 1.35, -0.42))
    spar = [A, A.lerp(G, 0.5) + Vector((0, 0, 0.01)), G, G.lerp(T, 0.35), G.lerp(T, 0.7), T]
    o = tube(spar, lambda t: 0.088 - 0.025 * t, None, 10, "spar")
    wr_tag_all(o, 0)
    _splinters(A, A - G, 0.085, rnd, n=5, ln=(0.08, 0.3))
    # ---------------- rigging: a shroud still set up to port, halyard + stay trailing to the spar
    rope = []
    pl = M @ (wr_S(-2.15, 0.97, -1) + Vector((-0.05, 0, -0.3)))
    rope.append([mast_top - Vector((0, 0, 0.25)), mast_top.lerp(pl, 0.5) + Vector((0, 0, -0.04)), pl])
    sb = G.lerp(T, 0.45)
    rope.append([mast_top - Vector((0, 0, 0.3)), mast_top.lerp(sb, 0.35) + Vector((0.1, 0, -0.5)), mast_top.lerp(sb, 0.7) + Vector((0, 0, -0.55)), sb + Vector((0, 0, 0.08))])
    ps = M @ (wr_S(-2.15, 0.97, 1) + Vector((0.05, 0, -0.3)))
    rope.append([mast_top - Vector((0, 0, 0.2)), mast_top.lerp(ps, 0.4) + Vector((0.25, 0.1, -0.6)), mast_top.lerp(ps, 0.75) + Vector((0.15, 0.2, -0.45)), ps + Vector((0.25, 0.4, -0.5)), ps + Vector((0.5, 0.7, -0.9))])
    for pts in rope:
        sm = []
        for i in range(len(pts) - 1):
            for s in range(5):
                sm.append(pts[i].lerp(pts[i + 1], s / 5))
        sm.append(pts[-1])
        wr_tag_all(tube(sm, 0.012, None, 6, "rope"), 5)
    for k in range(3):   # lashings that once held the spar
        wr_tag_all(torus(0.1, 0.012, tuple(A.lerp(G, 0.25 + k * 0.08)), (0, 0, 0), None, "lash", 10, 5), 5)
    # coil of rope and a loose board on the foredeck
    fd = M @ Vector((0.25, -3.05, wr_Zs(-3.05) + 0.02))
    for k in range(4):
        o = torus(0.2 - k * 0.012, 0.014, tuple(fd + Vector((0, 0, 0.025 * k))), (0, 0, 0), None, "coil", 14, 5)
        o.rotation_euler = (0.04, -0.16, 0); wr_tag_all(o, 5)
    o = strip([Vector((-0.55, -0.9, -0.12)), Vector((-0.2, 0.15, -0.2))], [Vector((1, -0.3, 0.4)).normalized()] * 2, [Vector((-0.4, 0, 1)).normalized()] * 2, 0.16, 0.03, (0, 0, 0), name="loose", rnd=rnd, jag=(0.05, 0.05))
    wr_assign()
    finish("wreck")

# ====================================================================== LIGHTHOUSE (abandoned, far island)
# Game: collision cylinder r=2.4, 0..13 m; the rescue beacon (omni light at z=13.2, fire x3 at z=12.8)
# is added inside the lantern room, so the lantern glazing is mostly smashed out and open.

LH_Z0, LH_Z1 = 0.85, 11.25          # whitewashed shaft (above the plinth, below the gallery corbels)
def lh_r(z):
    """Shaft radius: concave flare toward the base."""
    t = (z - LH_Z0) / (LH_Z1 - LH_Z0)
    return 1.32 + 0.66 * (1 - t) ** 1.6

LH_WINDOWS = [(-math.pi / 2, 3.45), (0.55, 5.6), (2.55, 7.7), (-1.35, 9.6)]   # (angle, sill z); door at -Y

def T_tower(seed=7600, H=2048, W=1024):
    """Unique map for the shaft lathe (u = angle 0..1, v = height 0..1): lime-washed rubble masonry,
    wash flaking off to grey stone, rain and rust streaks under every opening and the gallery,
    green-black grime at the foot, a few long settlement cracks."""
    rng = np.random.default_rng(seed)
    vv, uu = np.mgrid[0:H, 0:W].astype(np.float32)
    u = uu / W; v = vv / H
    zz = LH_Z0 + v * (LH_Z1 - LH_Z0)
    N = lambda sy, sx, s: fnoise2(H, W, sy, sx, seed + s)
    # --- masonry courses (seen where the wash is gone, and faintly through it)
    nc = 30
    row = np.floor(v * nc).astype(np.int32); fv = v * nc - row
    roff = np.array([rng.random() for _ in range(nc + 1)], np.float32)[row]
    nb = 22
    fu = (u * nb + roff) % 1.0
    bid = (np.floor(u * nb + roff).astype(np.int32) * 7 + row * 13) % 97
    btone = (np.sin(bid * 12.9898) * 43758.5453) % 1.0
    mortar = np.maximum(sst(0.07, 0.0, fv), sst(0.93, 1.0, fv))
    mortar = np.maximum(mortar, np.maximum(sst(0.035, 0.0, fu), sst(0.965, 1.0, fu)))
    n1 = N(40, 40, 1); n2 = N(4, 4, 2); n3 = N(160, 60, 3)
    stone = colr(0.74 + 0.14 * btone + 0.06 * n1 + 0.05 * n2, (0.64, 0.61, 0.56))
    stone = lerp(stone, colr(0.8 + 0.1 * n2, (0.66, 0.62, 0.55)), (mortar * 0.8)[..., None])
    hstone = (1 - mortar) * (0.6 + 0.3 * np.sin(fv * math.pi)) + 0.3 * n2
    # --- lime wash
    brush = N(60, 2.5, 4)
    wash = colr(0.9 + 0.035 * brush + 0.03 * n1 + 0.02 * n2, (0.88, 0.86, 0.80))
    wash = lerp(wash, colr(0.9, (0.84, 0.78, 0.64)), np.clip(0.2 + 0.25 * n3, 0, 1)[..., None])   # yellowed
    wash = lerp(wash, wash * 0.86, (mortar * 0.35)[..., None])                                  # courses ghost through
    # flaking: bigger losses low down and on the weather side (u ~ 0.25)
    weather = 0.45 * np.cos((u - 0.25) * 2 * math.pi) + 0.7 * sst(0.3, 0.0, v)
    pk = N(90, 50, 5) + 0.3 * N(14, 10, 6) + 0.15 * N(4, 4, 11) + weather - 1.45
    peel = sst(0.0, 0.08, pk)
    edge = np.exp(-(pk / 0.05) ** 2) * 0.6
    col = lerp(wash, stone, peel[..., None])
    col *= (1 - 0.35 * edge)[..., None]
    h = (1 - peel) * (0.6 + 0.1 * brush) + peel * hstone * 0.8 + 0.4 * edge
    # --- streaks: rain from window sills, rust from the railing posts and gallery
    streak = np.zeros((H, W), np.float32); rust = np.zeros((H, W), np.float32)
    wob = N(30, 1.2, 7) * 0.004
    for (a, zs) in LH_WINDOWS:
        uc = (a / (2 * math.pi)) % 1.0
        du = np.abs(((u + wob - uc + 0.5) % 1.0) - 0.5) * 2 * math.pi * lh_r(zs)
        below = np.clip((zs - zz) / 3.5, 0, 1)
        on = (zz < zs) * np.exp(-(du / (0.38 + 0.25 * below)) ** 2) * (1 - below) ** 1.5
        streak = np.maximum(streak, on * np.clip(0.55 + 0.5 * N(3, 90, 8), 0, 1))
    for k in range(24):
        uc = k / 24 + 0.01
        du = np.abs(((u + wob - uc + 0.5) % 1.0) - 0.5) * 2 * math.pi * 1.4
        dist = np.clip((LH_Z1 - zz) / rng.uniform(0.8, 2.6), 0, 1)
        rust = np.maximum(rust, np.exp(-(du / 0.05) ** 2) * (1 - dist) ** 2 * rng.uniform(0.4, 1.0))
    top = np.clip((zz - (LH_Z1 - 2.2)) / 2.2, 0, 1)
    streak = np.maximum(streak, top ** 1.5 * np.clip(0.4 + 0.6 * N(2.5, 120, 9), 0, 1))
    grime = colr(0.75 + 0.1 * n2, (0.34, 0.33, 0.28))
    col = lerp(col, grime, (streak * 0.55)[..., None])
    col = lerp(col, colr(0.8 + 0.2 * n2, (0.42, 0.22, 0.11)), (rust * 0.75)[..., None])
    # --- foot: rising damp, green-black algae
    foot = sst(1.6, 0.2, zz) * np.clip(0.75 + 0.5 * N(20, 14, 10), 0, 1)
    col = lerp(col, colr(0.8 + 0.2 * n2, (0.22, 0.25, 0.16)), (foot * 0.7)[..., None])
    # --- settlement cracks (random walks)
    for c in range(5):
        x, y = rng.random() * W, rng.uniform(0.05, 0.6) * H
        for s in range(260):
            x = (x + rng.normal(0, 1.4)) % W; y += rng.uniform(1.5, 4.0)
            if y >= H - 2: break
            yi, xi = int(y), int(x)
            col[yi:yi + 3, xi:xi + 2] *= 0.45; h[yi:yi + 3, xi:xi + 2] -= 1.5
    return col, h

def T_masonry(seed=7650, S=512, base=(0.56, 0.54, 0.50), nr=5, nb=3.2, wash=0.0):
    """Tileable dressed-stone courses with recessed mortar joints."""
    rng = np.random.default_rng(seed)
    u, v = uvgrid(S)
    row = np.floor(v * nr).astype(np.int32); fv = v * nr - row
    roff = np.array([rng.random() for _ in range(nr + 1)], np.float32)[row % nr]
    fu = (u * nb * 1.0 + roff) % 1.0
    bid = (np.floor(u * nb + roff).astype(np.int32) * 7 + row * 13) % 97
    tone = (np.sin(bid * 12.9898) * 43758.5453) % 1.0
    jm = np.maximum(np.maximum(sst(0.06, 0.0, fv), sst(0.94, 1.0, fv)), np.maximum(sst(0.03, 0.0, fu), sst(0.97, 1.0, fu)))
    n1 = fnoise(S, 30, 30, seed + 1); n2 = fnoise(S, 3, 3, seed + 2)
    pit = np.clip(fnoise(S, 2.5, 2.5, seed + 3) - 1.8, 0, 1)
    val = 0.78 + 0.14 * tone + 0.06 * n1 + 0.05 * n2 - 0.3 * pit
    col = colr(val, base)
    col = lerp(col, colr(0.7 + 0.1 * n2, (0.48, 0.46, 0.42)), (jm * 0.85)[..., None])
    lic = np.clip((fnoise(S, 14, 14, seed + 4) + 0.5 * n1 - 1.4) * 2, 0, 1)
    col = lerp(col, colr(0.9 + 0.1 * n2, (0.62, 0.62, 0.48)), (lic * 0.6)[..., None])
    if wash > 0:
        wm = np.clip((fnoise(S, 26, 26, seed + 5) + wash * 2 - 1.0) * 3, 0, 1) * (1 - jm * 0.5)
        col = lerp(col, colr(0.92 + 0.04 * n2, (0.86, 0.84, 0.78)), wm[..., None])
    h = (1 - jm) * (0.7 + 0.25 * np.sin(np.clip(fv, 0, 1) * math.pi)) + 0.3 * n2 - 1.0 * pit
    return col, h

def m_lighthouse():
    begin(7600); rnd = random.Random(7600)
    tower = cached("lh_tower", lambda: tex_mat("lh_tower", *_tc("lh_tower", lambda: T_tower(7600)), 0.92, 1.4))
    mas = cached("lh_mas", lambda: tex_mat("lh_masonry", *_tc("lh_mas", lambda: T_masonry(7650)), 0.9, 1.8))
    masw = cached("lh_masw", lambda: tex_mat("lh_dressed", *_tc("lh_masw", lambda: T_masonry(7660, base=(0.74, 0.72, 0.66), nr=4, nb=2.6)), 0.9, 1.4))
    iron = M_PAINT("lh_iron", (0.13, 0.13, 0.12), rust=0.55, chip=0.3, metal=0.5, rough=0.6)
    red = M_PAINT("lh_dome", (0.50, 0.13, 0.09), rust=0.5, chip=0.4, metal=0.35, rough=0.6)
    door = M_PLANK(3)
    glass = cached("lh_glass", lambda: None)
    def mk_glass():
        m = bpy.data.materials.new("lh_glass"); m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (0.32, 0.38, 0.36, 1.0); b.inputs["Roughness"].default_value = 0.12
        b.inputs["Alpha"].default_value = 0.35; m.use_backface_culling = False
        return m
    glass = cached("lh_glass2", mk_glass)
    # ---------------- plinth: battered rubble-stone drum with a coped top, stair to the door at -Y
    def pr(j, k, a): return 1.0 + 0.012 * math.sin(a * 5 + 1) + 0.008 * math.sin(a * 13)
    lathe([(0.0, -0.3), (2.42, -0.3), (2.36, 0.55), (2.4, 0.6), (2.4, 0.72), (2.3, 0.76), (2.02, 0.8), (0.0, 0.8)], 40, mas, "plinth", rfn=pr, us=0.9, vs=0.9)
    # dressed base course of the shaft
    lathe([(lh_r(LH_Z0) + 0.1, 0.78), (lh_r(LH_Z0) + 0.1, 1.05), (lh_r(1.2) + 0.02, 1.15)], 48, masw, "basecourse", us=0.8, vs=0.8)
    # ---------------- shaft (unique UV)
    zs = [LH_Z0 + (LH_Z1 - LH_Z0) * i / 14 for i in range(15)]
    lathe([(lh_r(z), z) for z in zs], 56, tower, "shaft", uv_unit=True, phase=0.0)
    # ---------------- doorway: stone surround with lintel, plank door, worn threshold + steps
    a = -math.pi / 2; rz = lh_r(1.6)
    dvec = Vector((math.cos(a), math.sin(a), 0)); side = Vector((-math.sin(a), math.cos(a), 0))
    def at(off_side, out, z):
        return dvec * (lh_r(z) + out) + side * off_side + Vector((0, 0, z))
    for sx in (-1, 1):   # jambs
        bx((0.22, 0.24, 2.15), tuple(at(sx * 0.56, 0.06, 2.0)), (0, 0, a + math.pi / 2), masw, bev=0.02, name="jamb", s=1.2)
    bx((1.42, 0.3, 0.32), tuple(at(0, 0.08, 3.18)), (0, 0, a + math.pi / 2), masw, bev=0.02, name="lintel", s=1.2)
    bx((0.5, 0.3, 0.22), tuple(at(0, 0.1, 3.42)), (0, 0, a + math.pi / 2), masw, bev=0.02, name="keystone", s=1.2)
    for k in range(6):   # door boards, one split and sagging
        x = -0.4 + k * 0.16 + 0.08
        hgt = 2.02 if k != 4 else 1.78
        bx((0.15, 0.055, hgt), tuple(at(x, 0.05, 0.95 + hgt / 2)), (0, 0.0 if k != 4 else 0.03, a + math.pi / 2), door, bev=0.006, name="door", s=1.5, grain=2)
    bx((0.95, 0.1, 2.1), tuple(at(0, -0.02, 2.0)), (0, 0, a + math.pi / 2), M_FLAT("lh_void", (0.03, 0.03, 0.03), 0.95), bev=0.0, name="reveal")
    for z in (1.35, 2.5):   # ledges + strap hinges
        bx((0.78, 0.04, 0.12), tuple(at(0, 0.095, z)), (0, 0, a + math.pi / 2), door, bev=0.005, name="ledge", grain=0)
        bx((0.5, 0.012, 0.05), tuple(at(-0.15, 0.12, z)), (0, 0, a + math.pi / 2), iron, bev=0.0, name="hinge")
    for k, (w, d, z) in enumerate([(1.5, 0.36, 0.62), (1.7, 0.36, 0.36), (1.9, 0.4, 0.1)]):
        c = dvec * (2.38 + 0.18 + k * 0.17) + Vector((0, 0, z - 0.1))
        bx((w, d, 0.24 + k * 0.06), (c.x, c.y, z - 0.1 - k * 0.025), (rnd.uniform(-0.02, 0.02), rnd.uniform(-0.02, 0.02), a + math.pi / 2 + rnd.uniform(-0.04, 0.04)), mas, bev=0.03, name="step", s=1.2, jit=0.01)
    # ---------------- windows: dressed surrounds, dark reveal, broken shutters
    for (wa, wz) in LH_WINDOWS[1:] + [LH_WINDOWS[0]]:
        dv = Vector((math.cos(wa), math.sin(wa), 0)); sd = Vector((-math.sin(wa), math.cos(wa), 0))
        rr = lh_r(wz + 0.45)
        def P(o_s, out, z): return dv * (rr + out) + sd * o_s + Vector((0, 0, z))
        rot = (0, 0, wa + math.pi / 2)
        bx((0.78, 0.22, 0.12), tuple(P(0, 0.05, wz - 0.04)), rot, masw, bev=0.015, name="sill", s=1.4)
        bx((0.8, 0.2, 0.16), tuple(P(0, 0.04, wz + 1.02)), rot, masw, bev=0.015, name="lintel", s=1.4)
        for sx in (-1, 1):
            bx((0.13, 0.18, 1.0), tuple(P(sx * 0.33, 0.03, wz + 0.47)), rot, masw, bev=0.012, name="jamb", s=1.4)
        bx((0.53, 0.06, 0.96), tuple(P(0, -0.035, wz + 0.47)), rot, M_FLAT("lh_void", (0.03, 0.03, 0.03), 0.95), bev=0.0, name="void")
        # one shutter hanging from a single hinge, the other gone
        o = bx((0.28, 0.03, 0.9), (0, 0, 0), (0, 0, 0), door, bev=0.004, name="shutter", grain=2)
        hp = P(0.4, 0.06, wz + 0.5)
        o.location = hp + sd * 0.14 * math.cos(1.1) + dv * 0.14 * math.sin(1.1)
        o.rotation_euler = (0.0, 0.12, wa + math.pi / 2 + 1.1)
    # ---------------- gallery: corbel table, overhanging stone deck, iron railing (bent, posts lost)
    lathe([(lh_r(LH_Z1) - 0.02, LH_Z1 - 0.62), (1.46, LH_Z1 - 0.62), (1.5, LH_Z1 - 0.52), (1.5, LH_Z1 - 0.46), (lh_r(LH_Z1) - 0.02, LH_Z1 - 0.46)], 48, masw, "corbel_band", us=0.9, vs=0.9)
    for k in range(16):
        ca = k / 16 * 2 * math.pi + 0.1
        dv = Vector((math.cos(ca), math.sin(ca), 0))
        for j, (r0, r1, z0, z1) in enumerate([(1.3, 1.62, LH_Z1 - 0.46, LH_Z1 - 0.2), (1.3, 1.86, LH_Z1 - 0.2, LH_Z1 + 0.02)]):
            c = dv * ((r0 + r1) / 2) + Vector((0, 0, (z0 + z1) / 2))
            bx((r1 - r0, 0.24, z1 - z0), tuple(c), (0, 0, ca), masw, bev=0.02, name="corbel", s=1.3)
    zg = LH_Z1 + 0.02
    def gr(j, k, a): return 1.0 + 0.006 * math.sin(a * 7)
    lathe([(1.0, zg), (2.02, zg), (2.06, zg + 0.06), (2.06, zg + 0.16), (2.0, zg + 0.22), (1.0, zg + 0.22)], 48, mas, "gallery", rfn=gr, us=0.9, vs=0.9)
    zd = zg + 0.22
    Rr = 1.93; NP = 24
    lost = {5, 6, 17}
    bend = lambda k: (0.25 if k in (4, 5, 6, 7) else 0.0)
    for k in range(NP):
        if k in lost: continue
        pa = k / NP * 2 * math.pi
        p0 = Vector((math.cos(pa) * Rr, math.sin(pa) * Rr, zd))
        lean = Vector((math.cos(pa), math.sin(pa), 0)) * bend(k) * 0.6
        tube([p0, p0 + Vector((0, 0, 0.5)) + lean * 0.4, p0 + Vector((0, 0, 0.98)) + lean], 0.022, iron, 6, "post")
    for zr, rad in ((0.98, 0.026), (0.5, 0.018)):
        pts = []
        for k in range(NP * 3 + 1):
            pa = k / (NP * 3) * 2 * math.pi
            kk = k / 3
            if 16.6 < kk < 17.6:       # rail broken through at a lost post
                if pts:
                    tube(pts, rad, iron, 6, "rail"); pts = []
                continue
            bb = 0.0
            if 3.5 < kk < 7.5: bb = math.sin((kk - 3.5) / 4 * math.pi) * 0.25
            droop = -0.2 * math.sin((kk - 3.5) / 4 * math.pi) if (3.5 < kk < 7.5 and zr > 0.9) else 0.0
            pts.append(Vector((math.cos(pa) * (Rr + bb * 0.6 * (zr / 0.98)), math.sin(pa) * (Rr + bb * 0.6 * (zr / 0.98)), zd + zr + droop)))
        if pts: tube(pts, rad, iron, 6, "rail")
    # ---------------- lantern room: 12-sided iron parapet, glazing bars, smashed panes, domed roof
    NL = 12; RL = 1.02
    zp0, zp1, zg1 = zd, zd + 0.5, 13.3
    lathe([(RL, zp0), (RL + 0.02, zp0 + 0.04), (RL, zp1 - 0.05), (RL + 0.04, zp1), (RL - 0.06, zp1), (RL - 0.06, zp0)], NL, iron, "parapet", smooth=False, us=1, vs=1)
    lathe([(0.0, zp0 + 0.02), (RL - 0.05, zp0 + 0.02)], NL, iron, "floor", smooth=False)
    corners = [Vector((math.cos((k + 0.5) / NL * 2 * math.pi) * RL, math.sin((k + 0.5) / NL * 2 * math.pi) * RL, 0)) for k in range(NL)]
    for k in range(NL):
        c = corners[k]
        tube([c + Vector((0, 0, zp1)), c + Vector((0, 0, zg1))], 0.035, iron, 6, "mullion")
    RH = (zg1 - zp1 - 0.02) / 3
    for zb in (zp1 + 0.02, zp1 + 0.02 + RH, zp1 + 0.02 + 2 * RH, zg1):
        for k in range(NL):
            a_, b_ = corners[k], corners[(k + 1) % NL]
            tube([a_ + Vector((0, 0, zb)), b_ + Vector((0, 0, zb))], 0.022 if zb not in (zp1 + 0.02, zg1) else 0.035, iron, 5, "astragal")
    intact = [(7, 0), (8, 0), (8, 1), (9, 1), (2, 1)]
    for (k, row) in intact:
        a_, b_ = corners[k], corners[(k + 1) % NL]
        z0 = zp1 + 0.02 + row * RH; z1 = z0 + RH
        mk([a_ + Vector((0, 0, z0)), b_ + Vector((0, 0, z0)), b_ + Vector((0, 0, z1)), a_ + Vector((0, 0, z1))], [(0, 1, 2, 3)], glass, "pane", False)
    for k in range(12):   # jagged shards left in the frames
        kk = rnd.randrange(NL); row = rnd.randrange(3)
        a_, b_ = corners[kk], corners[(kk + 1) % NL]
        z0 = zp1 + 0.02 + row * RH
        s0 = rnd.choice([0.0, 1.0]); L_ = rnd.uniform(0.15, 0.35)
        p0 = a_.lerp(b_, s0) + Vector((0, 0, z0)); p1 = a_.lerp(b_, abs(s0 - L_)) + Vector((0, 0, z0))
        p2 = a_.lerp(b_, abs(s0 - L_ * 0.3)) + Vector((0, 0, z0 + rnd.uniform(0.12, 0.3)))
        if rnd.random() < 0.5:
            p0.z = p1.z = z0 + RH; p2.z = z0 + RH - rnd.uniform(0.12, 0.3)
        mk([p0, p1, p2], [(0, 1, 2)], glass, "shard", False)
    # lamp pedestal + iron fire basket where the beacon fire is lit
    lathe([(0.0, zp0 + 0.02), (0.32, zp0 + 0.02), (0.26, zp0 + 0.12), (0.12, zp0 + 0.2), (0.1, 12.25), (0.22, 12.32), (0.0, 12.34)], 12, iron, "pedestal", us=2, vs=2)
    for k in range(8):
        ba = k / 8 * 2 * math.pi
        tube([Vector((math.cos(ba) * 0.2, math.sin(ba) * 0.2, 12.32)), Vector((math.cos(ba) * 0.42, math.sin(ba) * 0.42, 12.62))], 0.016, iron, 5, "basket")
    tube([Vector((math.cos(k / 16 * 6.283) * 0.42, math.sin(k / 16 * 6.283) * 0.42, 12.62)) for k in range(17)], 0.018, iron, 5, "basketrim")
    # roof: drip ring, ribbed dome, ventilator ball, lightning rod
    lathe([(RL + 0.14, zg1), (RL + 0.16, zg1 + 0.05), (RL + 0.02, zg1 + 0.1), (0.85, zg1 + 0.22), (0.55, zg1 + 0.38), (0.25, zg1 + 0.48), (0.12, zg1 + 0.5), (0.0, zg1 + 0.51)], NL * 2, red, "dome", smooth=True, us=1.2, vs=1.2)
    lathe([(RL + 0.14, zg1 - 0.002), (0.0, zg1 - 0.002)], NL * 2, iron, "ceiling", smooth=False)
    for k in range(NL):
        ra = (k + 0.5) / NL * 2 * math.pi
        d = Vector((math.cos(ra), math.sin(ra), 0))
        tube([d * (RL + 0.12) + Vector((0, 0, zg1 + 0.06)), d * 0.86 + Vector((0, 0, zg1 + 0.23)), d * 0.5 + Vector((0, 0, zg1 + 0.41)), d * 0.12 + Vector((0, 0, zg1 + 0.52))], 0.018, red, 5, "rib")
    lathe([(0.0, zg1 + 0.48), (0.07, zg1 + 0.5), (0.08, zg1 + 0.54)] + [(0.13 * math.sin(math.pi * i / 6), zg1 + 0.66 - 0.13 * math.cos(math.pi * i / 6)) for i in range(1, 6)] + [(0.0, zg1 + 0.79)], 10, iron, "vent", us=2, vs=2)
    tube([Vector((0, 0, zg1 + 0.76)), Vector((0, 0.0, 13.98))], lambda t: 0.012 * (1 - t) + 0.004, iron, 5, "rod")
    # ---------------- rubble: fallen dressed blocks, a broken railing length, scree
    for k, (x, y, s) in enumerate([(2.75, 0.6, 0.32), (2.55, 1.3, 0.24), (-2.85, -0.9, 0.3), (-2.6, 1.6, 0.36), (0.7, 2.75, 0.28), (-1.0, 2.6, 0.22), (2.25, -1.85, 0.2), (-2.95, 0.2, 0.18)]):
        bx((s * 1.6, s * 1.1, s * 0.9), (x, y, s * 0.35 - 0.05), (rnd.uniform(-0.25, 0.25), rnd.uniform(-0.3, 0.3), rnd.uniform(0, 3)), masw if k % 2 else mas, bev=0.05, name="block", s=1.2, jit=0.03)
    for k in range(14):
        aa = rnd.uniform(0, 6.28); rr = rnd.uniform(2.45, 3.05)
        x, y = math.cos(aa) * rr, math.sin(aa) * rr
        if y < -2.0 and abs(x) < 1.2: continue
        rock(rnd.uniform(0.06, 0.13), (x, y, 0.0), (1.2, 1.0, 0.6), mas, seed=k + 3, sub=1, amp=0.3, sharp=True)
    tube([Vector((2.1, 2.05, 0.05)), Vector((2.5, 1.7, 0.08)), Vector((2.85, 1.15, 0.12))], 0.024, iron, 6, "fallen_rail")
    for t in (0.15, 0.6):
        p = Vector((2.1, 2.05, 0.05)).lerp(Vector((2.85, 1.15, 0.12)), t)
        tube([p, p + Vector((0.55, 0.42, 0.25))], 0.02, iron, 6, "fallen_post")
    finish("lighthouse", (0, 0, 0))

# ====================================================================== SEA CAVE (layered limestone outcrop, arched entrance at +Y)
# Game: floor at z=0 inside (anemones at r 3..5, chest at y=-4, note at (-1.6,-3.2)), light at (0,-2,2.2),
# entrance faces +Y; origin = 0.3 m below the highest nearby seabed sample; collision = trimesh.

def T_strata(seed=7700, S=1024):
    """Bedded limestone (u around, v = height, 4 m per tile): fine laminations, pitted bands, dark joints,
    pink coralline crust and olive algae patches, pale sponge-like spots."""
    rng = np.random.default_rng(seed)
    u, v = uvgrid(S)
    warp = fnoise(S, 200, 60, seed) * 0.02
    lam = np.sin((v + warp) * 2 * math.pi * 26) * 0.5 + 0.5
    band = fnoise(S, 900, 40, seed + 1)
    n1 = fnoise(S, 40, 40, seed + 2); n2 = fnoise(S, 5, 5, seed + 3); n3 = fnoise(S, 120, 90, seed + 4)
    pit = np.clip(fnoise(S, 3, 3, seed + 5) - 1.6, 0, 1) * np.clip(band + 0.3, 0, 1)
    val = 0.8 + 0.05 * lam + 0.08 * band + 0.06 * n1 + 0.05 * n2 - 0.35 * pit
    col = colr(val, (0.56, 0.54, 0.49))
    col = lerp(col, colr(val, (0.60, 0.52, 0.42)), np.clip(0.4 + 0.5 * band, 0, 1)[..., None] * 0.5)
    joint = np.exp(-(np.abs(fnoise(S, 300, 8, seed + 6)) / 0.04) ** 2) * np.clip(n3, 0, 1)
    col *= (1 - 0.55 * joint)[..., None]
    cor = np.clip((fnoise(S, 26, 22, seed + 7) + 0.5 * n1 - 1.0) * 2.5, 0, 1)
    cor = cor * np.clip(fnoise(S, 90, 90, seed + 12) - 0.3, 0, 1)
    col = lerp(col, colr(0.85 + 0.15 * n2, (0.58, 0.50, 0.49)), cor[..., None] * 0.22)
    alg = np.clip((fnoise(S, 30, 24, seed + 8) + 0.4 * n3 - 1.0) * 2.0, 0, 1)
    col = lerp(col, colr(0.8 + 0.2 * n2, (0.32, 0.34, 0.22)), alg[..., None] * 0.4)
    sc, sh = stamp(S, S, 160, 2.5, 6.0, seed + 9)
    col = lerp(col, colr(0.9, (0.78, 0.72, 0.55)), sc[..., None] * 0.6)
    h = 0.4 * lam + 0.4 * n1 + 0.5 * n2 - 1.4 * pit - 1.6 * joint + 0.6 * cor * n2 + 0.8 * sh
    return col, h

def T_rocktop(seed=7720, S=512):
    """Up-facing ledges: dusted with sand, olive turf algae and coralline crust."""
    n1 = fnoise(S, 30, 30, seed); n2 = fnoise(S, 3, 3, seed + 1); n3 = fnoise(S, 90, 90, seed + 2)
    sand = colr(0.85 + 0.08 * n2 + 0.05 * n1, (0.66, 0.61, 0.50))
    turf = colr(0.8 + 0.2 * n2, (0.30, 0.33, 0.16))
    col = lerp(sand, turf, np.clip(0.25 + 0.5 * n3, 0, 1)[..., None] * 0.6)
    cor = np.clip((n1 - 0.9) * 2, 0, 1)
    col = lerp(col, colr(0.9, (0.60, 0.50, 0.50)), cor[..., None] * 0.25)
    return col, 0.6 * n2 + 0.4 * n1

def T_seasand(seed=7740, S=512):
    """Rippled coral sand with shell grit."""
    u, v = uvgrid(S)
    rip = np.sin((v * 9 + fnoise(S, 120, 120, seed) * 0.25) * 2 * math.pi) * 0.5 + 0.5
    n1 = fnoise(S, 40, 40, seed + 1); n2 = fnoise(S, 2.5, 2.5, seed + 2)
    grit = np.clip(n2 - 1.5, 0, 1)
    val = 0.86 + 0.05 * rip + 0.04 * n1 + 0.04 * n2
    col = colr(val, (0.70, 0.66, 0.56))
    col = lerp(col, colr(0.95, (0.88, 0.85, 0.80)), grit[..., None] * 0.6)
    return col, 1.0 * rip + 0.3 * n2

def strata_solid(zs, R, N, mats, name, top_z=None, top_bump=None, uv_s=0.25, dip=0.0):
    """Closed solid from horizontal rings: ring at height zs[i] has radius R(theta, i, z).
    Bottom cap at zs[0] (fan), top cap fan to a centre at top_z. UV: u = theta*Rmean, v = z (metres*uv_s)."""
    verts, faces, fuv = [], [], []
    rings = []
    for i, z in enumerate(zs):
        ring = []
        for k in range(N):
            th = 2 * math.pi * k / N
            r = R(th, i, z)
            cx = cy = 0.0
            if isinstance(r, tuple): r, cx, cy = r
            x, y = cx + math.cos(th) * r, cy + math.sin(th) * r
            ring.append(len(verts)); verts.append((x, y, z + dip * x))
        rings.append(ring)
    for i in range(len(zs) - 1):
        for k in range(N):
            k2 = (k + 1) % N
            a, b, c, d = rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]
            faces.append((a, b, c, d))
            uu0 = k / N * 2 * math.pi * 6.0 * uv_s; uu1 = (k + 1) / N * 2 * math.pi * 6.0 * uv_s
            fuv.append(((uu0, verts[a][2] * uv_s), (uu1, verts[b][2] * uv_s), (uu1, verts[c][2] * uv_s), (uu0, verts[d][2] * uv_s)))
    cb = len(verts); verts.append((0, 0, zs[0]))
    for k in range(N):
        k2 = (k + 1) % N
        faces.append((cb, rings[0][k2], rings[0][k]))
        fuv.append(((0.5, 0.5), (verts[rings[0][k2]][0] * uv_s, verts[rings[0][k2]][1] * uv_s), (verts[rings[0][k]][0] * uv_s, verts[rings[0][k]][1] * uv_s)))
    # top: an inner ring + centre so the cap can undulate
    tz = top_z if top_z is not None else zs[-1]
    inner = []
    for k in range(N):
        x, y, z = verts[rings[-1][k]]
        f = 0.55
        zz = tz + (top_bump(x * f, y * f) if top_bump else 0.0) + dip * x * f
        inner.append(len(verts)); verts.append((x * f, y * f, zz))
    ct = len(verts); verts.append((0, 0, tz + (top_bump(0, 0) if top_bump else 0.0)))
    for k in range(N):
        k2 = (k + 1) % N
        q = (rings[-1][k], rings[-1][k2], inner[k2], inner[k])
        faces.append(q); fuv.append(tuple((verts[j][0] * uv_s, verts[j][1] * uv_s) for j in q))
        t = (inner[k], inner[k2], ct)
        faces.append(t); fuv.append(tuple((verts[j][0] * uv_s, verts[j][1] * uv_s) for j in t))
    o = mk(verts, faces, mats, name, False, fuv=fuv)
    recalc_normals(o)
    return o

def poly_r(th, angs, rads):
    """Radius at angle th of the closed polygon with corners at polar (angs[i], rads[i]) (angs ascending)."""
    n = len(angs)
    for i in range(n):
        a0, a1 = angs[i], angs[(i + 1) % n]
        if i == n - 1: a1 += 2 * math.pi
        t_ = th if th >= angs[0] else th + 2 * math.pi
        if a0 <= t_ <= a1 or (i == n - 1):
            p0 = Vector((math.cos(a0) * rads[i], math.sin(a0) * rads[i]))
            p1 = Vector((math.cos(a1) * rads[(i + 1) % n], math.sin(a1) * rads[(i + 1) % n]))
            d = Vector((math.cos(th), math.sin(th)))
            e = p1 - p0
            den = d.x * e.y - d.y * e.x
            if abs(den) < 1e-9: return rads[i]
            t = (p0.x * e.y - p0.y * e.x) / den
            return t
    return rads[0]

def joint_set(rnd, n, jitter=0.0, base=None):
    """Vertical joint angles (shared between beds, jittered) for blocky bed outlines."""
    if base is None:
        a = sorted(rnd.uniform(0, 2 * math.pi) for _ in range(n))
    else:
        a = sorted((x + rnd.uniform(-jitter, jitter)) % (2 * math.pi) for x in base if rnd.random() > 0.15)
        if rnd.random() < 0.5: a = sorted(a + [rnd.uniform(0, 2 * math.pi)])
    return a

def _layers(z0, z1, rnd, tmin=0.55, tmax=1.1):
    """Bed boundaries between z0 and z1 and, per bed, ring heights (recessed joint at the bed's base)."""
    beds = []; z = z0
    while z < z1 - 0.2:
        t = rnd.uniform(tmin, tmax)
        beds.append((z, min(z + t, z1))); z += t
    zs, lid = [], []
    for L, (a, b) in enumerate(beds):
        h = b - a
        for f in (0.0, 0.1, 0.22, 0.6, 0.93):
            zs.append(a + h * f); lid.append((L, f))
    zs.append(beds[-1][1]); lid.append((len(beds) - 1, 1.0))
    return zs, lid

def m_sea_cave():
    begin(7700); rnd = random.Random(7700)
    rockm = cached("cv_rock", lambda: tex_mat("cv_rock", *_tc("cv_rock", lambda: T_strata(7700)), 0.92, 2.0))
    topm = cached("cv_top", lambda: tex_mat("cv_ledge", *_tc("cv_top", lambda: T_rocktop(7720)), 0.95, 1.4))
    sandm = cached("cv_sand", lambda: tex_mat("cv_sand", *_tc("cv_sand", lambda: T_seasand(7740)), 0.97, 1.2))
    mats = [rockm, topm]
    off = Vector((3.3, 7.1, 1.9))
    def bed_off(th, L, seed, amp):
        return amp * (noise.noise(Vector((math.cos(th) * 1.3, math.sin(th) * 1.3, L * 1.7 + seed)) + off)
                      + 0.5 * noise.noise(Vector((math.cos(th) * 3.1, math.sin(th) * 3.1, L * 2.3 + seed + 5))))
    def joints(th, z):   # vertical joints (cracks) cutting through several beds
        d = 0.0
        for (tc, z0, z1, w) in ((0.4, -6, 3.5, 0.03), (1.9, -2, 6, 0.025), (2.9, -6, 6, 0.035), (4.3, -1, 4, 0.03), (5.4, -6, 6, 0.028)):
            if z0 < z < z1:
                dt = math.atan2(math.sin(th - tc), math.cos(th - tc))
                d += 0.28 * math.exp(-(dt / w) ** 2)
        return d
    # ---------------- outer rock mass: jointed beds (straight block faces between vertical joints)
    # (review pass: thicker beds and shallower bedding notches/lips: thin beds with deep notches read as a stack of plates)
    zs, lid = _layers(-5.9, 5.05, rnd, 0.75, 1.65)
    nbeds = lid[-1][0] + 1
    master = joint_set(rnd, 9)
    beds = []
    for L in range(nbeds):
        js = joint_set(rnd, 0, 0.03, master)
        beds.append((js, [rnd.uniform(-0.85, 0.45) for _ in js], rnd.uniform(-0.3, 0.3), rnd.random() < 0.35))
    def plan(th):
        return 1.0 + 0.11 * math.sin(th * 2 + 0.7) + 0.07 * math.sin(th * 3 + 2.1) + 0.035 * math.sin(th * 5 + 0.3)
    def weather(th, L):    # 0 = bed flush with its neighbours here, 1 = deeply notched bedding plane / jutting lip
        return min(1.0, max(0.0, 0.45 + 0.9 * noise.noise(Vector((math.cos(th) * 1.6, math.sin(th) * 1.6, L * 0.9 + 11.0)))))
    def cav_env(th, z):
        ex, ey = 5.9, (5.2 if math.sin(th) < 0 else 4.6)
        rr = 1.0 / math.sqrt((math.cos(th) / ex) ** 2 + (math.sin(th) / ey) ** 2)
        return rr * (1 - 0.3 * (max(0.0, z - 1.6) / 2.3) ** 1.6)
    def Rout(th, i, z):
        L, f = lid[i]
        js, offs, hd, lip = beds[L]
        if z < -1.5: base = 7.8 + 0.1 * (-1.5 - z)
        elif z < 2.2: base = 7.8 - 0.06 * (z + 1.5)
        else:                              # upper beds recede by different amounts per sector: broken, stepped skyline
            rec = 0.5 + 0.5 * noise.noise(Vector((math.cos(th) * 1.1, math.sin(th) * 1.1, 7.7)))
            dfr = math.atan2(math.sin(th - math.pi / 2), math.cos(th - math.pi / 2))
            rec *= 1 - 0.85 * math.exp(-(dfr / 0.75) ** 2)          # the mouth stays a steep cliff face
            base = 7.8 - 0.06 * 3.7 - (z - 2.2) / 2.8 * (0.6 + 2.6 * rec)
        r = poly_r(th, js, [base * plan(a_) + hd + o for a_, o in zip(js, offs)])
        notch = 0.0
        for c in js:
            dt = math.atan2(math.sin(th - c), math.cos(th - c))
            notch = max(notch, math.exp(-(dt * r / 0.22) ** 2))
        for c in master[::2]:             # through-going master joints: deep vertical clefts in every bed
            dt = math.atan2(math.sin(th - c), math.cos(th - c))
            notch = max(notch, 1.4 * math.exp(-(dt * r / 0.3) ** 2))
        r -= 0.5 * notch
        w = weather(th, L)
        cx = cy = 0.0
        if z > 3.6:                       # summit beds: smaller, off-centre block on a terrace
            t = min(1.0, (z - 3.6) / 1.4)
            r -= (1.0 + 1.1 * (0.5 + 0.5 * math.sin(th + 2.4))) * (0.5 + 0.5 * t)
            cx, cy = -0.5 * t, -0.4 * t
        if -0.9 < z < 4.3:
            r = max(r, cav_env(th, min(z, 4.0)) + 0.95)
        if f == 0.0: r -= 0.03 + 0.24 * w
        elif f == 0.1: r -= 0.01 + 0.08 * w
        elif f == 0.6 and lip: r += 0.08 * w
        elif f == 0.93: r += (0.1 * w if lip else -0.03 * w)
        elif f == 1.0: r -= 0.03 + 0.1 * w
        return (min(r, 8.12), cx, cy)
    def tb(x, y): return 0.2 * noise.noise(Vector((x * 0.25, y * 0.25, 4.0))) - 0.1
    outer = strata_solid(zs, Rout, 96, mats, "outer", top_z=5.2, top_bump=tb, dip=0.035)
    # ---------------- chamber (carved out): irregular jointed walls, alcoves along soft beds
    crnd = random.Random(7710)
    czs, clid = _layers(-0.7, 3.9, crnd, 0.5, 1.0)
    cmaster = joint_set(crnd, 8)
    cbeds = []
    for L in range(clid[-1][0] + 1):
        js = joint_set(crnd, 0, 0.08, cmaster)
        cbeds.append((js, [crnd.uniform(-0.75, 0.5) for _ in js], crnd.random() < 0.4))
    def Rin(th, i, z):
        L, f = clid[i]
        js, offs, soft = cbeds[L]
        def env(a_):
            ex, ey = 5.6, (4.9 if math.sin(a_) < 0 else 4.4)
            e = 1.0 / math.sqrt((math.cos(a_) / ex) ** 2 + (math.sin(a_) / ey) ** 2)
            return e * (1 - 0.3 * (max(0.0, z - 1.6) / 2.3) ** 1.6)
        rr = poly_r(th, js, [env(a_) + o for a_, o in zip(js, offs)])
        if soft: rr += 0.25                # a soft bed weathered back into a long alcove
        back = abs(math.atan2(math.sin(th + math.pi / 2), math.cos(th + math.pi / 2))) < 0.6
        if z < 0.7: emx, emy = 5.3, (4.95 if math.sin(th) < 0 else 4.2)    # floor ring: room for anemones
        else: emx, emy = 4.2, (4.95 if back else (4.0 if math.sin(th) < 0 else 3.5))   # chest alcove kept clear
        emin = 1.0 / math.sqrt((math.cos(th) / emx) ** 2 + (math.sin(th) / emy) ** 2) * (1 - 0.3 * (max(0.0, z - 1.6) / 2.3) ** 1.6)
        rr = max(rr, emin)
        if f == 0.0: rr += 0.22
        elif f == 0.1: rr += 0.08
        return rr
    def cb(x, y): return 0.18 * noise.noise(Vector((x * 0.4, y * 0.4, 9.0)))
    cav = strata_solid(czs, Rin, 56, mats, "cavity", top_z=4.0, top_bump=cb)
    _boolean_keep(outer, cav)
    # ---------------- entrance tunnel: stepped arch, wider at the mouth
    tri = []
    def hw(z, L):
        if z < 2.0: w = 2.35
        else: w = 2.35 * math.sqrt(max(0.0, 1 - ((z - 2.0) / 1.95) ** 2))
        return max(0.25, w + 0.2 * noise.noise(Vector((L * 1.3, 0.5, 2.0))))
    tzs = [-0.7, -0.05, 0.6, 0.7, 1.3, 1.4, 2.0, 2.1, 2.6, 2.7, 3.15, 3.25, 3.6, 3.95]
    prof = []
    for j, z in enumerate(tzs):
        prof.append((hw(z, j // 2), z))
    ring = [(x, z) for (x, z) in prof] + [(-x, z) for (x, z) in reversed(prof)]
    stations = [(2.6, 0.9), (5.0, 1.0), (7.2, 1.12), (9.5, 1.25)]
    verts, faces = [], []
    for (y, sc) in stations:
        for (x, z) in ring:
            verts.append((x * sc + 0.1 * noise.noise(Vector((x, y, z)) * 0.7), y, z * (1 + (sc - 1) * 0.4) if z > 0 else z))
    n = len(ring)
    for s in range(len(stations) - 1):
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((s * n + k, s * n + k2, (s + 1) * n + k2, (s + 1) * n + k))
    faces.append(tuple(range(n))[::-1]); faces.append(tuple((len(stations) - 1) * n + k for k in range(n)))
    tun = mk(verts, faces, mats, "tunnel", False)
    recalc_normals(tun)
    for p in tun.data.polygons:
        pass
    uv_box(tun, 0.25)
    _boolean_keep(outer, tun)
    # ---------------- per-face: up-facing ledges get the sand/algae material, sharp bed edges
    me_ = outer.data; uvl_ = me_.uv_layers.active.data
    for p in me_.polygons:
        p.material_index = 1 if p.normal.z > 0.62 else 0
        p.use_smooth = True
        cos_ = [me_.vertices[me_.loops[li].vertex_index].co for li in p.loop_indices]
        if abs(p.normal.z) > 0.55:
            for li, co in zip(p.loop_indices, cos_):
                uvl_[li].uv = (co.x * 0.25, co.y * 0.25)
        else:
            th0 = math.atan2(p.center.y, p.center.x)
            for li, co in zip(p.loop_indices, cos_):
                th = math.atan2(co.y, co.x)
                th = th0 + math.atan2(math.sin(th - th0), math.cos(th - th0))
                uvl_[li].uv = (th * 6.0 * 0.25, co.z * 0.25)
    es = outer.modifiers.new("es", "EDGE_SPLIT"); es.split_angle = math.radians(38)
    # ---------------- sand floor: chamber disc + a tongue of sand spilling out of the mouth
    def sz(x, y):
        z = 0.05 * noise.noise(Vector((x * 0.6, y * 0.6, 3.0))) + 0.03 * math.sin(y * 2.2 + x * 0.4)
        z += 0.2 * math.exp(-((x + 3.8) ** 2 + (y + 1.5) ** 2) / 2.0) + 0.15 * math.exp(-((x - 3.6) ** 2 + (y + 3.2) ** 2) / 1.5)
        return z
    verts, faces, fuv = [], [], []
    NR, NA = 7, 48
    verts.append((0, 0, sz(0, 0)))
    for i in range(1, NR + 1):
        for k in range(NA):
            th = 2 * math.pi * k / NA
            ex, ey = 6.1, (5.3 if math.sin(th) < 0 else 4.8)
            rr = (i / NR) / math.sqrt((math.cos(th) / ex) ** 2 + (math.sin(th) / ey) ** 2)
            x, y = math.cos(th) * rr, math.sin(th) * rr
            verts.append((x, y, sz(x, y) - (0.12 if i == NR else 0.0)))
    for k in range(NA):
        faces.append((0, 1 + k, 1 + (k + 1) % NA))
    for i in range(1, NR):
        for k in range(NA):
            a0 = 1 + (i - 1) * NA; a1 = 1 + i * NA; k2 = (k + 1) % NA
            faces.append((a0 + k, a1 + k, a1 + k2, a0 + k2))
    base = len(verts); NX, NY = 10, 14
    for j in range(NY + 1):
        y = 3.4 + (7.3 - 3.4) * j / NY
        wdt = 2.6 - 0.8 * max(0.0, (y - 5.8) / 1.5)
        for i in range(NX + 1):
            s_ = -1 + 2 * i / NX
            x = s_ * wdt + 0.25 * math.sin(y * 1.3)
            z = sz(x, y) - max(0.0, y - 5.8) * 0.5 - 0.35 * max(0.0, abs(s_) - 0.75) / 0.25
            verts.append((x, y, z))
    for j in range(NY):
        for i in range(NX):
            a = base + j * (NX + 1) + i
            faces.append((a, a + 1, a + NX + 2, a + NX + 1))
    fuv = [tuple((verts[k][0] * 0.3, verts[k][1] * 0.3) for k in f) for f in faces]
    sand = mk(verts, faces, sandm, "sand", True, fuv=fuv)
    recalc_normals(sand)
    for p in sand.data.polygons:
        if p.normal.z < 0: p.flip()
    # ---------------- breakdown: fallen slabs inside and outside, kept clear of chest/note/light
    def slab(c, size, rot, seed):
        o = bx(size, c, rot, rockm, bev=0.06, seg=1, name="slab", s=0.25, jit=0.04)
        o.data.materials.append(topm)
        for p in o.data.polygons:
            if p.normal.z > 0.7: p.material_index = 1
        return o
    for (c, size, rot) in [((3.9, -2.6, 0.25), (1.6, 1.1, 0.55), (0.12, -0.08, 0.6)), ((4.4, 0.9, 0.18), (1.2, 0.9, 0.42), (-0.1, 0.15, 1.4)),
                           ((-4.3, 0.4, 0.2), (1.3, 0.8, 0.45), (0.06, 0.1, 2.2)), ((2.4, -4.1, 0.3), (1.0, 0.8, 0.6), (0.2, 0.0, 0.3)),
                           ((-3.0, 2.6, 0.15), (0.9, 0.7, 0.35), (0.0, -0.12, 0.9)), ((-2.6, -0.6, 0.3), (1.5, 1.0, 0.7), (0.15, -0.2, 0.5)),
                           ((2.3, 1.2, 3.75), (1.6, 1.1, 0.6), (0.12, 0.08, 0.4)), ((-1.8, 1.9, 3.8), (1.2, 0.9, 0.5), (-0.1, 0.15, 1.9)),
                           ((-2.6, -2.2, 3.7), (1.0, 1.3, 0.55), (0.1, -0.1, 0.8)),
                           ((5.0, 6.4, -0.9), (2.2, 1.4, 0.8), (0.25, 0.3, 0.5)), ((-5.4, 6.0, -1.0), (1.8, 1.5, 0.9), (-0.3, 0.2, 2.0)),
                           ((-3.4, 7.7, -1.4), (1.4, 1.1, 0.7), (0.3, 0.15, 1.0)), ((7.6, 1.6, -1.9), (1.5, 1.2, 1.0), (0.1, 0.4, 0.2)),
                           ((-7.5, -2.5, -1.8), (1.7, 1.2, 1.1), (0.35, -0.2, 1.2)), ((3.3, 7.6, -1.5), (1.1, 0.9, 0.6), (0.0, 0.3, 0.4))]:
        slab(c, size, rot, 0)
    finish("sea_cave")

def _boolean_keep(o, cutter, op="DIFFERENCE"):
    md = o.modifiers.new("b", "BOOLEAN"); md.operation = op; md.object = cutter; md.solver = "EXACT"
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=md.name)
    bpy.data.objects.remove(cutter, do_unlink=True)

# ====================================================================== CAMP TENT (abandoned survivor camp; origin on the ground)

def T_tarp(seed=7800, S=1024):
    """Unique tarp sheet: u = along the ridge (0..1 over the whole sheet), v = across (0 = one hem, 0.5 = ridge, 1 = other hem)."""
    u, v = uvgrid(S)
    rng = np.random.default_rng(seed)
    wx = np.sin(u * S * math.pi * 0.5) * 0.5 + 0.5
    wy = np.sin(v * S * math.pi * 0.5) * 0.5 + 0.5
    weave = (wx * wy) * 0.5 + 0.5 * (1 - wx) * (1 - wy)
    n1 = fnoise(S, 110, 110, seed); n2 = fnoise(S, 30, 30, seed + 1); n3 = fnoise(S, 6, 6, seed + 2)
    edge = np.minimum(v, 1 - v)                                   # 0 at the hems (near the ground)
    ridge = np.abs(v - 0.5)
    val = 0.90 + 0.03 * n1 + 0.025 * n2 + 0.03 * weave + 0.02 * n3
    col = colr(val, (0.72, 0.66, 0.54))
    # sun bleaching toward the ridge
    bl = sst(0.42, 0.05, ridge)[..., None] * (0.55 + 0.1 * n1[..., None])
    col = lerp(col, colr(val, (0.82, 0.79, 0.71)), np.clip(bl, 0, 1))
    # panel seams across the sheet (sewn widths of sail cloth), slight darker double stitch line
    seam = np.zeros_like(u)
    for uc in (0.27, 0.52, 0.77):
        d = np.abs(u - uc - 0.004 * np.sin(v * 31))
        seam = np.maximum(seam, sst(0.008, 0.002, d))
    col = col * (1 - 0.12 * seam[..., None])
    stitch = np.zeros_like(u)
    for uc in (0.27, 0.52, 0.77):
        for o in (-0.006, 0.006):
            d = np.abs(u - uc - o)
            stitch = np.maximum(stitch, sst(0.0012, 0.0, d) * (np.sin(v * S * 0.9) > -0.2))
    col = col * (1 - 0.18 * stitch[..., None])
    # hems: folded double band at both long edges and the two ends
    hem = np.maximum(sst(0.03, 0.02, edge), sst(0.022, 0.015, np.minimum(u, 1 - u)))
    col = lerp(col, col * 0.86, hem[..., None])
    # ground dirt + rain splash on the lower cloth
    dirt = sst(0.16, 0.0, edge + 0.04 * n2) * (0.75 + 0.25 * n1)
    sp = np.clip(n3 * 0.9 + n2 * 0.4 - 1.2, 0, 1) * sst(0.3, 0.05, edge)
    col = lerp(col, colr(0.85 + 0.1 * n3, (0.42, 0.35, 0.25)), np.clip(dirt * 0.55 + sp * 0.5, 0, 1)[..., None])
    # mildew: grey-green speckle clusters on the damp lower half
    # (soft blooms with a fine speckle inside, kept faint so the sheet does not read as camouflage)
    bloom = np.clip(fnoise(S, 40, 40, seed + 6) * 0.9 - 0.75, 0, 1) * sst(0.42, 0.12, edge)
    mil = bloom * (0.55 + 0.45 * np.clip(fnoise(S, 3, 3, seed + 5) * 0.6 + 0.4, 0, 1))
    col = lerp(col, colr(0.85, (0.40, 0.40, 0.32)), np.clip(mil * 0.45, 0, 0.32)[..., None])
    # faint tide lines of old rain soaking (contours of a broad field), lower parts only
    f = fnoise(S, 160, 160, seed + 7) * 3.0
    tl = sst(0.10, 0.0, np.abs(np.sin(f * 2.2))) * sst(0.36, 0.14, edge) * (fnoise(S, 70, 70, seed + 8) > -0.3)
    col = lerp(col, col * 0.80, (tl * 0.6)[..., None])
    # rust halos + runs below the grommets (pegged points at u 0, 0.5, 1 on both hems)
    for gu in (0.02, 0.5, 0.98):
        for gv in (0.015, 0.985):
            du = np.abs(u - gu); dv = np.abs(v - gv)
            halo = np.exp(-(du ** 2 + dv ** 2) / (2 * 0.012 ** 2))
            col = lerp(col, colr(0.9, (0.44, 0.26, 0.14)), np.clip(halo * 0.8, 0, 1)[..., None])
    # ridge pole rub + grime that ran down from it
    rub = sst(0.012, 0.0, ridge) * (0.7 + 0.3 * n3)
    run = sst(0.14, 0.0, ridge) * np.clip(fnoise2(S, S, 70, 3, seed + 9) * 0.9 - 0.4, 0, 1) * 0.6
    col = lerp(col, colr(0.8, (0.46, 0.42, 0.36)), np.clip(rub * 0.6 + run * 0.4, 0, 1)[..., None])
    # height: soft cloth undulation + raised seams/hems; the weave is far below texel size, so it stays out
    # of the normal map (a 4-texel weave and 6-texel noise read as a lumpy popcorn surface at 1.3 bump)
    h = 0.35 * fnoise(S, 26, 26, seed + 10) + 0.06 * n3 + 0.02 * weave + 0.6 * seam + 0.4 * hem
    return np.clip(col, 0, 1), h

def T_patch(seed=7801, S=256):
    """Sewn-on repair patch (uv 0..1 over the patch): heavier, darker khaki duck with a folded hem and a
    running stitch around it, a few water stains."""
    u, v = uvgrid(S)
    n1 = fnoise(S, 40, 40, seed); n2 = fnoise(S, 6, 6, seed + 1)
    e = np.minimum(np.minimum(u, 1 - u), np.minimum(v, 1 - v))
    val = 0.9 + 0.05 * n1 + 0.02 * n2
    col = colr(val, (0.47, 0.43, 0.31))
    st = np.clip(fnoise(S, 70, 70, seed + 2) - 0.6, 0, 1)
    col = lerp(col, colr(val, (0.36, 0.31, 0.22)), (st * 0.45)[..., None])
    hem = sst(0.075, 0.06, e)
    col = col * (1 - 0.12 * hem[..., None])
    run = (np.sin((u + v) * S * 0.45) > 0.1) * np.exp(-((e - 0.04) / 0.0045) ** 2)
    col = lerp(col, colr(0.8, (0.30, 0.26, 0.20)), np.clip(run, 0, 1)[..., None] * 0.8)
    col = col * (1 - 0.35 * sst(0.012, 0.0, e))[..., None]
    h = 0.5 * hem - 0.6 * run + 0.15 * n2 + 0.2 * n1
    return np.clip(col, 0, 1), h

# --- M18 seat log materials ------------------------------------------------------------------
def T_seatbark(seed=7860, S=TS):
    """Thick fissured trunk bark for a tube (u along the log, v around): corky plates elongated along the
    log, dark fissures between them, grey lichen, two bare patches where the bark fell off (pale weathered
    wood with insect galleries), dirt and damp on the underside (v ~ 0.5..0.75 faces the sand)."""
    u, v = uvgrid(S)
    f1, f2, idx = cellular(S, 420, seed, aniso=(0.34, 1.0))
    edge = (f2 - f1) * S + 1.6 * fnoise(S, 6, 2, seed + 8)
    fiss = np.exp(-(np.maximum(edge, 0) / 4.0) ** 2)
    plate = np.clip(edge / 8.0, 0, 1)
    fur = fnoise(S, 40, 3, seed + 1)
    big = fnoise(S, 160, 120, seed + 2)
    tone = (idx % 7) / 7.0 - 0.5
    val = 0.84 + 0.07 * fur + 0.06 * tone + 0.06 * big + 0.14 * plate - 0.5 * fiss
    col = colr(val, (0.42, 0.33, 0.24))
    col = lerp(col, colr(val, (0.47, 0.44, 0.40)), np.clip(plate * 0.6 + 0.2 * big, 0, 1)[..., None] * 0.45)   # weathered plate tops
    h = 1.2 * plate - 2.0 * fiss + 0.3 * fur
    lich = np.clip(fnoise(S, 4, 5, seed + 3) - 1.5, 0, 1) * plate * np.clip(fnoise(S, 60, 60, seed + 9) + 0.5, 0, 1)
    col = lerp(col, colr(0.85 + 0.1 * fur, (0.56, 0.58, 0.48)), np.clip(lich * 2.0, 0, 1)[..., None] * 0.5)
    # bare patches
    bare = np.clip((fnoise(S, 90, 60, seed + 4) - 1.05) * 3.0, 0, 1)
    wfib = fnoise(S, 70, 1.3, seed + 5)
    gal = np.abs(np.sin((u * 9 + 0.5 * fnoise(S, 30, 30, seed + 6)) * 2 * math.pi + v * 40))
    galm = np.exp(-(gal / 0.05) ** 2) * np.clip(fnoise(S, 20, 20, seed + 7), 0, 1)
    wood = colr(0.86 + 0.05 * wfib - 0.35 * galm, (0.62, 0.55, 0.45))
    col = lerp(col, wood, bare[..., None])
    rim = np.clip(bare * (1 - bare) * 4, 0, 1)
    col = lerp(col, col * 0.6, rim[..., None] * 0.6)
    h = h * (1 - bare) + bare * (-1.0 + 0.3 * wfib - 0.8 * galm) + 0.8 * rim
    # underside on the sand: dirty, damp
    under = np.exp(-((v - 0.62) / 0.14) ** 2)
    col = lerp(col, col * np.array((0.72, 0.68, 0.6), np.float32), under[..., None] * 0.7)
    return np.clip(col, 0, 1), h


def T_seatend(seed=7870, S=TS):
    """Sawn end of the seat log, for caps whose uvs are normalised to a disc of radius 0.48 round (0.5, 0.5):
    heartwood rings round an off-centre pith, paler sapwood, the bark ring, radial drying checks, saw
    scoring and a little grey weathering at the rim."""
    u, v = uvgrid(S)
    du = u - 0.515; dv = v - 0.49
    r = np.sqrt(du * du + dv * dv); ang = np.arctan2(dv, du)
    n = fnoise(S, 30, 30, seed); n2 = fnoise(S, 4, 4, seed + 1)
    re = r * (1 + 0.04 * np.sin(ang * 2 + 0.6) + 0.02 * n)
    ring = np.sin(re * 2 * math.pi * 26 + 0.4 * n) * 0.5 + 0.5
    late = ring ** 5
    R0 = 0.395                                   # wood / bark boundary
    heart = sst(0.30, 0.24, re)
    val = 0.86 + 0.05 * n2 - 0.18 * late
    wood = lerp(colr(val, (0.74, 0.60, 0.42)), colr(val, (0.58, 0.38, 0.22)), heart[..., None])
    crk = np.zeros_like(r)
    rng = np.random.default_rng(seed)
    for _ in range(6):
        a0 = rng.uniform(-math.pi, math.pi); ln = rng.uniform(0.12, 0.36)
        da = np.angle(np.exp(1j * (ang - a0 - 0.12 * n)))
        w = np.exp(-((da * r * S) / (0.5 + 2.2 * r / R0)) ** 2)
        crk = np.maximum(crk, w * sst(R0 - ln, R0 - ln + 0.04, re) * (re < R0) * rng.uniform(0.6, 1.0))
    pith = np.exp(-(r / 0.012) ** 2)
    saw = (np.sin((u * 0.8 + v * 0.6) * S * 0.35 + n * 2) * 0.5 + 0.5) ** 6 * 0.06
    col = wood * (1 - 0.65 * crk - 0.35 * pith - saw)[..., None]
    col = lerp(col, colr(0.8, (0.62, 0.60, 0.56)), sst(0.25, R0, re)[..., None] * 0.25)      # weathered towards the rim
    # cambium line + bark ring (fibrous, dark), outside of it unused
    bark = sst(R0 - 0.004, R0 + 0.006, re)
    bfib = fnoise(S, 3, 12, seed + 2)
    bcol = colr(0.65 + 0.12 * bfib, (0.36, 0.27, 0.19))
    col = lerp(col, colr(0.55, (0.50, 0.36, 0.22)), np.exp(-((re - R0) / 0.006) ** 2)[..., None] * 0.6)
    col = lerp(col, bcol, bark[..., None])
    h = 0.6 * ring - 3.0 * crk - 1.0 * pith + 0.3 * n2 - 0.4 * saw * 10 * (1 - bark) + bark * (0.6 + 0.5 * bfib)
    return np.clip(col, 0, 1), h


def M_SEATBARK():
    return cached("seatbark", lambda: tex_mat("rp_seatbark", *_tc("seatbark", lambda: T_seatbark()), 0.94, 2.2))


def M_SEATEND():
    return cached("seatend", lambda: tex_mat("rp_seatend", *_tc("seatend", lambda: T_seatend()), 0.88, 1.6))


def _cap_uv(o, mi):
    """Re-map the cap faces (material index mi) of a tube to a disc of radius 0.48 round (0.5, 0.5)."""
    me = o.data
    uvl = me.uv_layers.active.data
    for p in me.polygons:
        if p.material_index != mi:
            continue
        c = sum((me.vertices[i].co for i in p.vertices), Vector()) / len(p.vertices)
        nrm = p.normal.normalized()
        a = nrm.cross(Vector((0, 0, 1)))
        if a.length < 0.1:
            a = nrm.cross(Vector((1, 0, 0)))
        a.normalize(); b = nrm.cross(a).normalized()
        rad = max((me.vertices[i].co - c).length for i in p.vertices)
        for li in p.loop_indices:
            d = me.vertices[me.loops[li].vertex_index].co - c
            uvl[li].uv = (0.5 + d.dot(a) / rad * 0.475, 0.5 + d.dot(b) / rad * 0.475)
# --- end M18 seat log materials --------------------------------------------------------------


def m_camp_tent():
    begin(7800); rnd = random.Random(7800)
    canvas = cached("tent_canvas", lambda: tex_mat("tent_canvas", *_tc("tent_canvas", lambda: T_tarp(7800)), 0.95, 0.7, double=True))
    patch = cached("tent_patch", lambda: tex_mat("tent_patch", *_tc("tent_patch", lambda: T_patch(7801)), 0.95, 0.8, double=True))
    drift, ropem, bark = M_DRIFT(0), M_ROPE("rope"), M_BARK(1)
    endg = M_ENDB()
    # ---------------- two lashed A-frames of driftwood and a ridge pole resting in the crotches
    ZR = 1.40
    for x in (-1.1, 1.1):
        for sy in (-1, 1):
            foot = Vector((x + rnd.uniform(-0.03, 0.03), sy * 0.86, -0.05))
            cross = Vector((x, 0.0, ZR))
            tip = cross + (cross - foot).normalized() * 0.2
            branch(foot, tip, 0.045, 0.034, drift, seed=int(40 + x * 10 + sy), n=8, segs=7, bend=0.03, knots=0.1,
                   mats=[drift, endg], mfn=lambda t: 1 if (t < 0 or t > 1) else 0)
        helix(Vector((x - 0.06, 0, ZR - 0.02)), Vector((x + 0.06, 0, ZR - 0.02)), 0.07, 5, 0.008, ropem, n=5, seg=10, rjit=0.15)
    ridge = branch((-1.38, 0.0, ZR + 0.035), (1.36, 0.01, ZR + 0.04), 0.04, 0.034, drift, seed=55, n=8, segs=8, bend=0.02, knots=0.08,
                   mats=[drift, endg], mfn=lambda t: 1 if (t < 0 or t > 1) else 0)
    # ---------------- the tarp: sail-cloth draped over the ridge, pegged at 3 points a side, one corner torn loose
    NU, NV = 22, 28
    X0, X1 = -1.32, 1.32
    ztop = ZR + 0.035 + 0.045
    PEGS = [(X0, -1), (0.0, -1), (X1, -1), (X0, 1), (0.0, 1)]
    verts, faces, fuv, fmi, par = [], [], [], [], []
    def tarp(xi, s):
        x = X0 + (X1 - X0) * xi
        a = abs(s)
        z = ztop * (1 - a) - 0.07 * math.sin(math.pi * a)
        y = s * 1.02
        between = abs(math.sin(math.pi * (x - X0) / ((X1 - X0) / 2)))     # scallop between pegs
        z += 0.1 * between * a ** 3
        y -= s * 0.06 * between * a ** 3
        over = max(0.0, abs(x) - 1.12) / 0.2
        z -= 0.14 * over * over * (1 - 0.6 * a)
        # stress folds fanning up from each pegged grommet + loose cloth noise
        for (px, ps) in PEGS:
            if ps * s <= 0:
                continue
            dx, ds = x - px, (1 - a) * 1.5
            d = math.hypot(dx, ds)
            ang = math.atan2(dx, ds + 0.05)
            z += 0.016 * math.sin(ang * 7.0) * math.exp(-d / 0.45) * min(1.0, d / 0.08) * a
        z += noise.noise(Vector((x * 2.2, s * 2.6, 1.3))) * 0.018 + 0.006 * math.sin((x * 3.0 + s * 4.0) * 3.1) * a
        # the ridge line itself: cloth pulled taut over the pole, a little sag between the A-frames
        if a < 0.08:
            z -= 0.012 * (1 - abs(x) / 1.1) * (abs(x) < 1.1)
        if x > 0.75 and s > 0.55:              # torn-loose corner lifted by the wind, folded back
            t = min(1.0, (x - 0.75) / 0.57) * min(1.0, (s - 0.55) / 0.45)
            z += 0.38 * t * t; y -= 0.25 * t * t; x -= 0.06 * t
        return Vector((x, y, max(z, 0.015)))
    for j in range(NV + 1):
        for i in range(NU + 1):
            verts.append(tarp(j / NV, -1 + 2 * i / NU)); par.append((j / NV, i / NU))
    for j in range(NV):
        for i in range(NU):
            a = j * (NU + 1) + i
            q4 = (a, a + 1, a + NU + 2, a + NU + 1)
            faces.append(q4)
            cx = (verts[a].x + verts[a + NU + 2].x) / 2; cs = -1 + 2 * (i + 0.5) / NU
            if -0.5 < cx < -0.12 and -0.72 < cs < -0.36:                       # sewn-on repair patch
                fmi.append(1); fuv.append(None)
            else:
                fmi.append(0); fuv.append(tuple((par[q][0], par[q][1]) for q in q4))
    # patch uv: 0..1 across the patch (hem + stitches run round its border)
    pq = [q for f_, mi_ in zip(faces, fmi) if mi_ == 1 for q in f_]
    pu0, pu1 = min(par[q][0] for q in pq), max(par[q][0] for q in pq)
    pv0, pv1 = min(par[q][1] for q in pq), max(par[q][1] for q in pq)
    fuv = [uvs if uvs is not None else tuple(((par[q][0] - pu0) / (pu1 - pu0), (par[q][1] - pv0) / (pv1 - pv0)) for q in f_)
           for f_, uvs in zip(faces, fuv)]
    t = mk(verts, faces, [canvas, patch], "tarp", True, fuv=fuv, fmi=fmi)
    recalc_normals(t)
    # ---------------- pegs + tie-downs (tarp edge grommets -> notched stakes)
    def peg(p, lean):
        top = p + Vector((0, 0, 0.17)) + lean * 0.06
        branch(p - Vector((0, 0, 0.055)) - lean * 0.02, top, 0.018, 0.014, bark, seed=int(p.x * 31 + p.y * 17) % 97, n=6, segs=3, bend=0.004, knots=0.05,
               mats=[bark, endg], mfn=lambda t: 1 if (t < 0 or t > 1) else 0)
        return top - Vector((0, 0, 0.05))
    for xi in (0.0, 0.5, 1.0):
        for s in (-1, 1):
            if xi == 1.0 and s == 1:
                # the torn corner's rope hangs loose from its peg
                pt = peg(Vector((1.3, 1.12, 0)), Vector((0.2, 1, 0)).normalized())
                tube([pt, pt + Vector((-0.08, -0.06, -0.08)), pt + Vector((-0.2, -0.12, -0.12)), pt + Vector((-0.32, -0.1, -0.15))], 0.007, ropem, 5, "rope")
                continue
            e = tarp(xi, s * 0.985)
            p = Vector((e.x * 1.0 + (0.05 if xi == 1.0 else -0.05 if xi == 0 else 0), s * 1.16, 0.0))
            pt = peg(p, Vector((0, s, 0)))
            mid = e.lerp(pt, 0.5) + Vector((0, 0, -0.015))
            tube([e, mid, pt], 0.007, ropem, 5, "rope")
    # ridge guy lines
    for sx, px in ((-1, -1.6), (1, 1.6)):
        a_ = Vector((sx * 1.3, 0.0, ZR + 0.04))
        pt = peg(Vector((px, 0.05 * sx, 0)), Vector((sx, 0, 0)))
        tube([a_, a_.lerp(pt, 0.5) + Vector((0, 0, -0.03)), pt], 0.008, ropem, 5, "guy")
        helix(a_ - Vector((sx * 0.03, 0, 0)), a_ + Vector((sx * 0.05, 0, 0)), 0.045, 3, 0.008, ropem, n=5, seg=8)
    # ---------------- inside: woven palm mat, rolled blanket, a bottle
    mat_ = M_DRYPALM()
    mk([(-0.95, -0.5, 0.012), (0.85, -0.55, 0.012), (0.9, 0.45, 0.012), (-0.9, 0.5, 0.012)], [(0, 1, 2, 3)], mat_, "mat", False,
       fuv=[((0, 0), (3.0, 0), (3.0, 1.6), (0, 1.6))])
    blanket = M_CANVAS("blanket", (0.48, 0.20, 0.16), stripes=[(0.2, 0.04, (0.75, 0.68, 0.5)), (0.7, 0.04, (0.75, 0.68, 0.5))], stain=0.5)
    o = tube([Vector((-0.85, -0.42, 0.09)), Vector((-0.85, 0.0, 0.1)), Vector((-0.86, 0.4, 0.09))], lambda t: 0.085 + 0.01 * math.sin(t * 9), blanket, 10, "blanket")
    glass = M_FLAT("bottle_glass", (0.20, 0.32, 0.18), 0.15)
    lathe([(0.0, 0.0), (0.035, 0.0), (0.038, 0.012), (0.038, 0.16), (0.03, 0.2), (0.013, 0.225), (0.013, 0.26), (0.0, 0.26)], 10,
          glass, "bottle").location = (0.55, 0.32, 0.012)
    # ---------------- outside: fire pit with a cooking tripod, driftwood seat log, firewood, coconut shells
    fx, fy = 2.05, -0.78
    ash = M_ASH(); char = M_CHAR()
    def ar(j, k, a): return 1.0 + 0.08 * math.sin(a * 4 + 0.5) + 0.05 * math.sin(a * 9)
    lathe([(0.0, 0.0), (0.3, 0.0), (0.29, 0.012), (0.22, 0.03), (0.1, 0.045), (0.0, 0.05)], 24, ash, "ash", rfn=ar, us=1.5, vs=1.5).location = (fx, fy, 0)
    for k in range(10):
        a = k / 10 * 2 * math.pi + rnd.uniform(-0.1, 0.1)
        rr = 0.35 + rnd.uniform(-0.02, 0.03); sz_ = rnd.uniform(0.065, 0.1)
        rock(sz_, (fx + math.cos(a) * rr, fy + math.sin(a) * rr, sz_ * 0.3), (1.3, 0.9, 0.8), M_STONE(k % 3), seed=k + 20, sub=2, flat=-0.45,
             rot=(rnd.uniform(-0.15, 0.15), rnd.uniform(-0.15, 0.15), a + math.pi / 2 + rnd.uniform(-0.35, 0.35)))
    for k in range(5):
        a = k / 5 * 2 * math.pi + 0.4 + rnd.uniform(-0.2, 0.2)
        d = Vector((math.cos(a), math.sin(a), 0))
        p0 = Vector((fx, fy, 0)) + d * rnd.uniform(0.26, 0.32) + Vector((0, 0, 0.08)); p1 = Vector((fx, fy, 0)) + d * 0.05 + Vector((0, 0, 0.05))
        branch(p0, p1, 0.026, 0.017, char, seed=k + 60, n=6, segs=4, bend=0.01, knots=0.15)
    # tripod of three sticks lashed at the top, a rusty tin hanging on a twine loop
    apex = Vector((fx + 0.02, fy - 0.01, 0.92))
    for k in range(3):
        a = k / 3 * 2 * math.pi + 0.3
        foot = Vector((fx + math.cos(a) * 0.46, fy + math.sin(a) * 0.46, -0.03))
        tip = apex + (apex - foot).normalized() * 0.1
        branch(foot, tip, 0.022, 0.016, drift if k else bark, seed=90 + k, n=6, segs=4, bend=0.015, knots=0.08,
               mats=[drift if k else bark, endg], mfn=lambda t: 1 if (t < 0 or t > 1) else 0)
    helix(apex + Vector((0, 0, -0.05)), apex + Vector((0, 0, 0.04)), 0.03, 4, 0.006, M_ROPE("twine"), n=5, seg=8)
    can_top = Vector((fx + 0.02, fy - 0.01, 0.42))
    tube([apex + Vector((0, 0, -0.04)), can_top + Vector((0, 0, 0.12))], 0.004, M_ROPE("twine"), 4, "hang")
    tube([can_top + Vector((-0.055, 0, 0.0)), can_top + Vector((-0.03, 0, 0.09)), can_top + Vector((0, 0, 0.12)),
          can_top + Vector((0.03, 0, 0.09)), can_top + Vector((0.055, 0, 0.0))], 0.003, M_RUST(), 4, "bail")
    lathe([(0.0, 0.0), (0.05, 0.0), (0.053, 0.008), (0.053, 0.05), (0.051, 0.055), (0.053, 0.06), (0.053, 0.11), (0.055, 0.118),
           (0.051, 0.118), (0.049, 0.112), (0.0, 0.112)], 12, M_RUST(), "tin").location = can_top - Vector((0, 0, 0.11))
    # seat log + small woodpile
    # --- M18 seat log: a cut length of a bark-covered trunk (fissured bark, a few bare patches) with sawn,
    # ringed end grain (heartwood, sapwood, bark ring, radial checks) instead of a pale bleached tube
    lb, le = M_SEATBARK(), M_SEATEND()
    o = branch((1.95, 0.08, 0.11), (1.98, 0.88, 0.12), 0.12, 0.105, lb, seed=77, n=16, segs=8, bend=0.015, knots=0.045,
               mats=[lb, le], mfn=lambda t: 1 if (t < 0 or t > 1) else 0)
    _cap_uv(o, 1)
    for k, (y0, y1, x, z, r) in enumerate([(0.22, 0.95, 2.28, 0.035, 0.035), (0.18, 0.9, 2.37, 0.03, 0.03), (0.28, 0.98, 2.44, 0.03, 0.028),
                                           (0.25, 0.92, 2.33, 0.095, 0.03), (0.2, 0.86, 2.41, 0.088, 0.027)]):
        branch((x + rnd.uniform(-0.03, 0.03), y0, z), (x + rnd.uniform(-0.04, 0.04), y1, z + rnd.uniform(-0.01, 0.01)), r, r * 0.8,
               drift if k % 2 else bark, seed=110 + k, n=6, segs=4, bend=0.02, knots=0.1,
               mats=[drift if k % 2 else bark, endg], mfn=lambda t: 1 if (t < 0 or t > 1) else 0)
    # two coconut half shells by the seat
    husk = M_BARK(2)
    for (cx, cy, rz, tilt) in ((1.66, 0.42, 0.4, 0.0), (1.72, 0.72, 2.1, 1.9)):
        o = lathe([(0.0, 0.0), (0.04, 0.004), (0.068, 0.025), (0.078, 0.055), (0.074, 0.06), (0.066, 0.03), (0.04, 0.012), (0.0, 0.009)], 12,
                  husk, "shell")
        o.rotation_euler = (tilt, 0, rz); o.location = (cx, cy, 0.0 if tilt == 0 else 0.07)
    finish("camp_tent", (0, 0, 0))


# ====================================================================== CLAY DEPOSIT (wet clay bank dug into on one side; origin at ground level)

def rtex_mat(name, rgb, h, rough, bump=1.0, double=False):
    """tex_mat + a roughness map (glTF metallicRoughness: G = roughness, B = metallic)."""
    m = tex_mat(name, rgb, h, 0.8, bump, double=double)
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    z = np.zeros(rough.shape, np.float32)
    img = _img(name + "_mr", np.dstack([z, np.clip(rough, 0, 1), z]))
    img.colorspace_settings.name = "Non-Color"
    tm = nt.nodes.new("ShaderNodeTexImage"); tm.image = img
    sp = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tm.outputs["Color"], sp.inputs["Color"])
    nt.links.new(sp.outputs["Green"], bsdf.inputs["Roughness"]); nt.links.new(sp.outputs["Blue"], bsdf.inputs["Metallic"])
    return m

CL_X, CL_Y = 1.30, 1.06           # half extents of the top-down texture window
CL_PIT = (0.22, -0.36, 0.25, 0.60, 0.43)   # centre x, y, rotation, semi-axes a, b

def cl_pit_local(x, y):
    cx, cy, rot, a, b = CL_PIT
    dx, dy = x - cx, y - cy
    c, s = math.cos(rot), math.sin(rot)
    lx, ly = (dx * c + dy * s) / a, (-dx * s + dy * c) / b
    return lx, ly

def cl_pit_d(x, y):
    lx, ly = cl_pit_local(x, y)
    ph = math.atan2(ly, lx)
    return math.hypot(lx, ly) / (1 + 0.05 * math.sin(7 * ph + 1.0) + 0.03 * math.sin(13 * ph + 0.4)), lx, ly

def cl_outline(th):
    return 1.0 + 0.07 * math.sin(2 * th + 0.6) + 0.05 * math.sin(3 * th + 2.1) + 0.025 * math.sin(5 * th + 0.3)

def cl_height(x, y):
    th = math.atan2(y / 0.84, x)
    rn = math.hypot(x, y / 0.84) / (1.17 * cl_outline(th))
    q = max(0.0, 1 - rn * rn)
    zm = 0.17 * q ** 1.25 + 0.085 * math.exp(-((x - 0.05) ** 2 + (y - 0.12) ** 2) / (2 * 0.42 ** 2)) * q ** 0.5
    zm += (0.03 * noise.noise(Vector((x * 1.5, y * 1.5, 0.7))) + 0.008 * noise.noise(Vector((x * 6.0, y * 6.0, 2.1)))) * q ** 0.6
    zm += 0.06 * math.exp(-((x + 0.62) ** 2 + (y + 0.42) ** 2) / (2 * 0.2 ** 2))          # spoil heap of dug clay
    zm -= 0.02 * max(0.0, (rn - 0.86) / 0.14)
    d, lx, ly = cl_pit_d(x, y)
    if d < 1.25:
        z0 = zm
        zf = 0.022 + 0.012 * noise.noise(Vector((x * 5, y * 5, 4.4))) + 0.15 * max(0.0, -ly - 0.25) ** 1.4
        side = min(1.0, max(0.0, 0.5 + 0.9 * ly / max(d, 0.2)))        # 1 on the back (cut) side, 0 on the open side
        e0 = 0.62 + 0.3 * side; e1 = 1.06 - 0.03 * side
        t = min(1.0, max(0.0, (d - e0) / (e1 - e0))); t = t * t * (3 - 2 * t)
        lip = 0.02 * side * math.exp(-((d - 1.05) / 0.05) ** 2)
        zm = zf + (max(zm, zf) - zf) * t + lip
        fade = min(1.0, max(0.0, (rn - 0.8) / 0.17)); fade = fade * fade * (3 - 2 * fade)
        zm = zm + (z0 - zm) * fade                  # the open side runs out flush with the bank's rim
    return zm, rn

def T_claytop(seed=7900, S=1024):
    u, v = uvgrid(S)
    X = (u * 2 - 1) * CL_X; Y = (v * 2 - 1) * CL_Y
    cx, cy, rot, a, b = CL_PIT
    c, s = math.cos(rot), math.sin(rot)
    lx = ((X - cx) * c + (Y - cy) * s) / a; ly = (-(X - cx) * s + (Y - cy) * c) / b
    dp = np.sqrt(lx ** 2 + ly ** 2)
    n1 = fnoise(S, 90, 90, seed); n2 = fnoise(S, 22, 22, seed + 1); n3 = fnoise(S, 4, 4, seed + 2)
    rn = np.sqrt(X ** 2 + (Y / 0.84) ** 2) / 1.17
    # moisture: soaked in and around the pit and along the low rim, damp elsewhere, a drier crest with a thin crust
    wet = np.clip(sst(1.5, 0.9, dp + 0.15 * n1) + sst(0.8, 1.0, rn + 0.06 * n1) * 0.6 + np.clip(fnoise(S, 70, 70, seed + 3) - 0.9, 0, 1) * 0.6, 0, 1)
    crest = np.exp(-((X + 0.15) ** 2 + (Y - 0.35) ** 2) / (2 * 0.38 ** 2)) * np.clip(0.75 + 0.35 * n1, 0, 1)
    dry = np.clip(crest * (1 - wet) * 1.3, 0, 1)
    damp = 1 - np.maximum(wet, dry)
    # fine shrinkage cracks only on the drying crest
    f1, f2, _ = cellular(S, 1400, seed + 4)
    crack = sst(0.0016, 0.0003, f2 - f1) * sst(0.35, 0.75, dry) * np.clip(fnoise(S, 30, 30, seed + 5) + 0.6, 0, 1)
    plate = np.clip((f2 - f1) / 0.008, 0, 1) * sst(0.35, 0.75, dry)
    val = 0.93 + 0.05 * n1 + 0.035 * n2 + 0.025 * n3
    # (review pass: warm red-brown clay that matches the clay_item lump; the grey version read as a muddy rock)
    col = colr(val, (0.66, 0.47, 0.34)) * dry[..., None] + colr(val, (0.55, 0.36, 0.25)) * damp[..., None] + colr(val, (0.40, 0.25, 0.17)) * wet[..., None]
    # pale silt film where shallow water dried, grey-blue gley in the soaked clay, faint orange iron mottling
    silt = np.clip(fnoise(S, 45, 45, seed + 6) - 0.9, 0, 1) * (1 - wet)
    col = lerp(col, colr(val, (0.70, 0.58, 0.47)), np.clip(silt * 0.9, 0, 0.5)[..., None])
    gl = np.clip(fnoise(S, 50, 50, seed + 8) - 0.5, 0, 1) * wet
    col = lerp(col, colr(val, (0.38, 0.33, 0.30)), np.clip(gl * 0.7, 0, 0.3)[..., None])
    ox = np.clip(fnoise(S, 26, 26, seed + 7) * 0.8 + n1 * 0.4 - 1.25, 0, 1)
    col = lerp(col, colr(val, (0.68, 0.38, 0.19)), np.clip(ox * 0.5, 0, 0.3)[..., None])
    col = col * (1 - 0.32 * crack[..., None])
    # smears and finger scoops around the pit rim (from digging), slick and glossy
    sm = fnoise(S, 36, 8, seed + 11) * sst(1.6, 1.0, dp)
    col = col * (1 + 0.05 * sm[..., None])
    # grit, small stones, organic litter (leaf bits, twigs)
    cov, hp = stamp(S, S, 120, 0.002, 0.006, seed + 9)
    col = lerp(col, colr(0.9 + 0.2 * n3, (0.52, 0.50, 0.47)), cov[..., None] * 0.8)
    lit, hl = stamp(S, S, 60, 0.004, 0.011, seed + 10, aspect=2.5)
    col = lerp(col, colr(0.9, (0.25, 0.19, 0.12)), (lit * 0.7)[..., None])
    rough = np.clip(0.9 * dry + 0.6 * damp + 0.32 * wet + 0.04 * n2 - 0.08 * np.clip(sm, 0, 1), 0.25, 1.0)
    h = 0.45 * n2 + 0.2 * n3 + 0.5 * plate - 1.0 * crack + 1.4 * hp + 0.6 * hl + 0.5 * sm + 0.4 * wet * n1
    return np.clip(col, 0, 1), h, rough

def T_claycut(seed=7950, S=512):
    """Fresh cut face: grey clay with orange mottles, faint horizontal bedding, diagonal scrape marks. v ~ height."""
    u, v = uvgrid(S)
    n1 = fnoise(S, 70, 70, seed); n2 = fnoise(S, 14, 14, seed + 1); n3 = fnoise(S, 3, 3, seed + 2)
    bed = fnoise2(S, S, 6, 160, seed + 3)
    val = 0.92 + 0.05 * n1 + 0.04 * bed + 0.03 * n2
    col = colr(val, (0.60, 0.40, 0.28))
    mot = np.clip(fnoise2(S, S, 10, 22, seed + 4) * 0.9 + 0.5 * n1 - 1.0, 0, 1)
    col = lerp(col, colr(val, (0.72, 0.43, 0.22)), np.clip(mot * 0.6, 0, 0.35)[..., None])
    gley = np.clip(fnoise2(S, S, 8, 40, seed + 8) - 0.8, 0, 1)
    col = lerp(col, colr(val, (0.50, 0.45, 0.40)), np.clip(gley * 0.8, 0, 0.4)[..., None])
    # scrape grooves from fingers / a sharpened stick, running diagonally down the face
    ph = (u * 1.0 + v * 0.55) * 2 * math.pi * 11 + 1.5 * fnoise(S, 80, 80, seed + 5)
    gro = (np.sin(ph) * 0.5 + 0.5) ** 6 * np.clip(fnoise(S, 60, 60, seed + 6) + 0.6, 0, 1)
    col = col * (1 - 0.12 * gro[..., None])
    wet = np.clip(fnoise(S, 40, 40, seed + 7) * 0.5 + 0.6, 0, 1)
    col = col * (1 - 0.25 * wet[..., None])
    rough = np.clip(0.38 + 0.25 * (1 - wet) + 0.05 * n2, 0.25, 0.9)
    h = 0.5 * n2 + 0.3 * n3 + 0.4 * bed - 1.2 * gro
    return np.clip(col, 0, 1), h, rough

def m_clay_deposit():
    begin(7900); rnd = random.Random(7900)
    top = cached("cl_top", lambda: rtex_mat("clay_bank", *_tc("cl_top", lambda: T_claytop(7900)), bump=1.3))
    cut = cached("cl_cut", lambda: rtex_mat("clay_cut", *_tc("cl_cut", lambda: T_claycut(7950)), bump=1.0))
    water = M_FLAT("clay_water", (0.19, 0.14, 0.10), 0.04, var=0.02)
    # ---- heightfield on a polar grid (dense rings), skirt down into the terrain at the rim
    NR, NA = 30, 84
    verts = [Vector((0.0, 0.0, cl_height(0.0, 0.0)[0]))]
    ring_r = [((k + 1) / NR) ** 0.9 for k in range(NR)]
    for k, rr in enumerate(ring_r):
        for j in range(NA):
            th = j / NA * 2 * math.pi
            R = 1.17 * cl_outline(th) * rr
            x, y = math.cos(th) * R, math.sin(th) * R * 0.84
            verts.append(Vector((x, y, cl_height(x, y)[0])))
    # buried underside: a shallow bowl down to -0.69 (keeps the bank sealed on sloped ground)
    under = [(1.012, -0.06), (0.97, -0.24), (0.86, -0.44), (0.66, -0.60), (0.36, -0.68)]
    for (f, z) in under:
        for j in range(NA):
            th = j / NA * 2 * math.pi
            R = 1.17 * cl_outline(th) * f
            verts.append(Vector((math.cos(th) * R, math.sin(th) * R * 0.84, z)))
    bot = len(verts); verts.append(Vector((0.0, 0.0, -0.69)))
    faces = [(0, 1 + j, 1 + (j + 1) % NA) for j in range(NA)]
    for k in range(NR - 1 + len(under)):
        for j in range(NA):
            a_ = 1 + k * NA + j; b_ = 1 + k * NA + (j + 1) % NA
            faces.append((a_, a_ + NA, b_ + NA, b_))
    last = 1 + (NR - 1 + len(under)) * NA
    faces += [(last + j, bot, last + (j + 1) % NA) for j in range(NA)]
    o = mk(verts, faces, [top, cut], "bank", True)
    recalc_normals(o)
    md = o.modifiers.new("dec", "DECIMATE"); md.ratio = 0.33
    bpy.context.view_layer.objects.active = o; o.select_set(True)
    bpy.ops.object.modifier_apply(modifier="dec")
    # ---- materials + UVs per face: cut face (steep, inside the pit) gets the cylindrical cut-face projection
    me = o.data
    uvl = me.uv_layers.active.data
    cx, cy = CL_PIT[0], CL_PIT[1]
    for p in me.polygons:
        c = p.center
        d, lx, ly = cl_pit_d(c.x, c.y)
        steep = p.normal.z < 0.62 and d < 1.12 and c.z > -0.03 and cl_height(c.x, c.y)[1] < 0.86
        p.material_index = 1 if steep else 0
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if steep:
                ang = math.atan2(co.y - cy, co.x - cx)
                if ang < -math.pi / 2: ang += 2 * math.pi
                uvl[li].uv = (ang * 0.5 * 1.4, co.z * 1.4)
            else:
                uvl[li].uv = ((co.x / CL_X + 1) / 2, (co.y / CL_Y + 1) / 2)
    # ---- puddle in the bottom of the pit (edges tucked under the mud)
    PN = 28; WZ = 0.045; pv = [Vector((cx, cy, WZ))]
    rot, a, b = CL_PIT[2], CL_PIT[3], CL_PIT[4]
    for j in range(PN):
        ph = j / PN * 2 * math.pi
        rr = 0.62 + 0.4 * min(1.0, max(0.0, 0.5 + 0.9 * math.sin(ph)))
        lx, ly = math.cos(ph) * rr * a, math.sin(ph) * rr * b
        pv.append(Vector((cx + lx * math.cos(rot) - ly * math.sin(rot), cy + lx * math.sin(rot) + ly * math.cos(rot), WZ)))
    mk(pv, [(0, 1 + j, 1 + (j + 1) % PN) for j in range(PN)], water, "puddle", False,
       fuv=[((0.5, 0.5), (0.5, 0.5), (0.5, 0.5)) for j in range(PN)])
    # ---- dug clods: smooth spade-cut lumps of fresh clay, on the spoil heap and by the pit
    clods = [(-0.62, -0.42, 0.11, 0.10), (-0.48, -0.55, 0.08, 0.085), (-0.75, -0.3, 0.06, 0.07), (-0.58, -0.26, 0.09, 0.06),
             (-0.2, -0.78, 0.0, 0.07), (0.72, -0.62, 0.0, 0.06), (0.62, 0.02, 0.05, 0.055), (-0.86, -0.58, 0.0, 0.05)]
    for k, (x, y, z, r) in enumerate(clods):
        zz = cl_height(x, y)[0]
        c_ = rock(r, (x, y, zz + r * 0.2), (1.3, 1.0, 0.62), top, seed=k + 140, sub=2, amp=0.12, freq=1.2, flat=-0.3,
                  rot=(rnd.uniform(-0.3, 0.3), rnd.uniform(-0.3, 0.3), rnd.uniform(0, 6.28)), s=1.4, sharp=False)
        md = c_.modifiers.new("dec", "DECIMATE"); md.ratio = 0.42
        bpy.context.view_layer.objects.active = c_; bpy.ops.object.modifier_apply(modifier="dec")
    # ---- pebbles worked out of the clay + thin roots poking from the cut face
    for k in range(6):
        a_ = rnd.uniform(0, 2 * math.pi); rr = rnd.uniform(0.3, 1.05)
        x, y = math.cos(a_) * rr, math.sin(a_) * rr * 0.8
        zz = cl_height(x, y)[0]
        rs = rnd.uniform(0.018, 0.035)
        rock(rs, (x, y, zz + rs * 0.2), (1.2, 1.0, 0.7), M_STONE(k % 4), seed=k + 160, sub=1, flat=-0.2, rot=(0, 0, rnd.uniform(0, 6.28)))
    rootm = M_BARK(1)
    for k, ph in enumerate((1.0, 1.55, 2.2)):
        d0 = 1.02
        lx, ly = math.cos(ph) * d0 * a, math.sin(ph) * d0 * b
        px = cx + lx * math.cos(rot) - ly * math.sin(rot); py = cy + lx * math.sin(rot) + ly * math.cos(rot)
        zz = cl_height(px, py)[0] - 0.045 - 0.03 * (k % 2)
        inward = Vector((cx - px, cy - py, 0)).normalized()
        p0 = Vector((px, py, zz)) - inward * 0.05
        pts = [p0, p0 + inward * 0.06 + Vector((0, 0, -0.01)), p0 + inward * 0.09 + Vector((0.01, 0, -0.05)), p0 + inward * 0.1 + Vector((0.015, 0.01, -0.09))]
        tube(pts, lambda t: 0.006 * (1 - 0.7 * t), rootm, 4, "root")
    o = everything_joined("clay_deposit", (0, 0, 0))
    # fit to the base footprint (x -1.25..1.27, y -1.01..1.03)
    co = np.zeros(len(o.data.vertices) * 3, np.float32); o.data.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    mn, mx = co.min(0), co.max(0)
    fx = 2.51 / (mx[0] - mn[0]); fy = 2.04 / (mx[1] - mn[1])
    co[:, 0] *= fx; co[:, 1] *= fy
    o.data.vertices.foreach_set("co", co.ravel()); o.data.update()
    tris_report("clay_deposit")
    export("clay_deposit")


# ====================================================================== BERRY BUSH (multi-stemmed shrub, sprig cards of small leaves, red berry clusters)

def _img_rgba(name, rgba):
    H, W = rgba.shape[:2]
    img = bpy.data.images.new(name, W, H, alpha=True)
    img.pixels.foreach_set(np.clip(rgba, 0, 1).astype(np.float32).ravel())
    img.pack()
    return img

def alpha_mat(name, rgba, h, rough=0.6, bump=1.0):
    """Alpha-clipped, double-sided material (glTF alphaMode MASK via the Round node)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = rough
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = _img_rgba(name + "_tex", rgba)
    nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
    r = nt.nodes.new("ShaderNodeMath"); r.operation = "ROUND"
    nt.links.new(t.outputs["Alpha"], r.inputs[0]); nt.links.new(r.outputs[0], bsdf.inputs["Alpha"])
    hn = (h - h.mean()) / (h.std() + 1e-6)
    gx = (np.roll(hn, -1, 1) - np.roll(hn, 1, 1)) * bump * 0.25
    gy = (np.roll(hn, -1, 0) - np.roll(hn, 1, 0)) * bump * 0.25
    nrm = np.dstack([-gx, -gy, np.ones_like(hn)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    nimg = _img(name + "_nrm", nrm * 0.5 + 0.5); nimg.colorspace_settings.name = "Non-Color"
    tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = nimg
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    m.use_backface_culling = False
    try:
        m.blend_method = "CLIP"
    except Exception:
        pass
    return m

def export_auto(name):
    """export() with lossless/alpha-preserving images (PNG) so alpha-clipped leaves survive."""
    if ONLY and name not in ONLY:
        return
    path = os.path.join(OUT, name + ".glb")
    tmp_dir = os.path.join(OUT, ".tmp"); os.makedirs(tmp_dir, exist_ok=True)
    tmp = os.path.join(tmp_dir, name + ".glb")
    bpy.ops.object.select_all(action="DESELECT")
    for o in bpy.context.scene.objects:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=tmp, export_format="GLB", use_selection=True,
                              export_apply=True, export_yup=True, export_image_format="AUTO")
    os.replace(tmp, path)
    print("exported", path)

def _paint_leaf(rgba, hmap, base, ang, length, width, col, rng, holes=False, spot=False):
    H, W = rgba.shape[:2]
    d = np.array([math.cos(ang), math.sin(ang)]); pp = np.array([-d[1], d[0]])
    tip = np.array(base) + d * length
    pts = [np.array(base) + pp * width, np.array(base) - pp * width, tip + pp * width, tip - pp * width]
    x0 = int(max(0, min(p[0] for p in pts) - 2)); x1 = int(min(W, max(p[0] for p in pts) + 2))
    y0 = int(max(0, min(p[1] for p in pts) - 2)); y1 = int(min(H, max(p[1] for p in pts) + 2))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    rx = xx - base[0]; ry = yy - base[1]
    s = (rx * d[0] + ry * d[1]) / length
    q = (rx * pp[0] + ry * pp[1]) / width
    sc = np.clip(s, 0, 1)
    half = np.sin(math.pi * np.clip(sc * 0.92 + 0.04, 0, 1) ** 0.8) ** 0.75 * (1 - 0.1 * sc)
    inside = (s >= 0) & (s <= 1) & (np.abs(q) <= half)
    if holes:
        for _ in range(rng.randint(1, 3)):
            hs_, hq = rng.uniform(0.3, 0.8), rng.uniform(-0.5, 0.5); hr = rng.uniform(0.04, 0.09)
            inside &= ((s - hs_) ** 2 * (length / width) ** 2 + (q - hq) ** 2) > hr ** 2 * (length / width) ** 2 * 0.25
    if not inside.any():
        return
    aq = np.abs(q) / np.maximum(half, 1e-3)
    shade = 1.0 - 0.16 * (q > 0) - 0.15 * aq ** 3
    vein = 0.5 + 0.5 * np.sin((s * 9.0 - aq * 2.0) * 2 * math.pi)
    shade = shade * (1 - 0.07 * vein * (aq > 0.1))
    mid = np.exp(-(q / 0.06) ** 2) * (s < 0.95)
    c = np.asarray(col, np.float32)[None, None, :] * shade[..., None]
    c = c * (1 - mid[..., None] * 0.25) + np.array([0.70, 0.74, 0.42], np.float32) * mid[..., None] * 0.25 * 0.6
    gloss = np.exp(-((q + 0.4) / 0.25) ** 2) * np.sin(math.pi * sc) * 0.06
    c = c + gloss[..., None]
    edge = sst(0.8, 1.0, aq)
    c = c * (1 - 0.15 * edge[..., None])
    if spot:
        sp = np.exp(-(((s - rng.uniform(0.4, 0.85)) * length / width) ** 2 + (q - rng.uniform(-0.4, 0.4)) ** 2) / 0.06)
        c = lerp(c, np.array([0.36, 0.26, 0.10], np.float32)[None, None, :], np.clip(sp, 0, 1)[..., None] * 0.9)
    sub = rgba[y0:y1, x0:x1]
    sub[inside, :3] = c[inside]
    sub[inside, 3] = 1.0
    hs = hmap[y0:y1, x0:x1]
    hs[inside] = (0.6 + 0.35 * aq - 0.35 * mid + 0.05 * vein)[inside]

def _paint_line(rgba, hmap, p0, p1, w0, w1, col):
    H, W = rgba.shape[:2]
    p0 = np.array(p0, np.float32); p1 = np.array(p1, np.float32)
    x0 = int(max(0, min(p0[0], p1[0]) - w0 - 2)); x1 = int(min(W, max(p0[0], p1[0]) + w0 + 2))
    y0 = int(max(0, min(p0[1], p1[1]) - w0 - 2)); y1 = int(min(H, max(p0[1], p1[1]) + w0 + 2))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d = p1 - p0; L2 = max(float(d @ d), 1e-6)
    t = np.clip(((xx - p0[0]) * d[0] + (yy - p0[1]) * d[1]) / L2, 0, 1)
    dist = np.sqrt((xx - p0[0] - t * d[0]) ** 2 + (yy - p0[1] - t * d[1]) ** 2)
    w = w0 + (w1 - w0) * t
    inside = dist <= w
    sh = 1 - 0.4 * (dist / np.maximum(w, 1e-3))
    sub = rgba[y0:y1, x0:x1]
    sub[inside, :3] = (np.asarray(col)[None, None, :] * sh[..., None])[inside]
    sub[inside, 3] = 1.0
    hmap[y0:y1, x0:x1][inside] = 0.8

def _paint_berry(rgba, hmap, c, r, col):
    H, W = rgba.shape[:2]
    x0, x1 = int(max(0, c[0] - r - 2)), int(min(W, c[0] + r + 2)); y0, y1 = int(max(0, c[1] - r - 2)), int(min(H, c[1] + r + 2))
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    dx, dy = (xx - c[0]) / r, (yy - c[1]) / r
    d2 = dx * dx + dy * dy
    inside = d2 <= 1.0
    nz = np.sqrt(np.clip(1 - d2, 0, 1))
    lit = 0.55 + 0.45 * np.clip(nz * 0.7 - dx * 0.3 + dy * 0.45, 0, 1)
    cc = np.asarray(col, np.float32)[None, None, :] * lit[..., None]
    spec = np.exp(-((dx + 0.35) ** 2 + (dy - 0.4) ** 2) / 0.03) * 0.55
    cc = cc + spec[..., None]
    cal = np.exp(-((dx - 0.0) ** 2 + (dy + 0.85) ** 2) / 0.02)
    cc = lerp(cc, np.array([0.12, 0.06, 0.04], np.float32)[None, None, :], np.clip(cal, 0, 1)[..., None] * 0.8)
    sub = rgba[y0:y1, x0:x1]
    sub[inside, :3] = cc[inside]; sub[inside, 3] = 1.0
    hmap[y0:y1, x0:x1][inside] = (0.6 + 0.6 * nz)[inside]

BB_LEAF_PAL = [(0.17, 0.32, 0.09), (0.21, 0.37, 0.11), (0.14, 0.27, 0.08), (0.24, 0.40, 0.12), (0.19, 0.34, 0.10), (0.30, 0.44, 0.14)]
BB_BERRY_PAL = [(0.74, 0.07, 0.07), (0.62, 0.05, 0.06), (0.82, 0.12, 0.08), (0.52, 0.04, 0.06), (0.84, 0.40, 0.09)]

def T_sprigs(seed=8000, S=1024):
    """2x2 atlas, one leafy sprig per quadrant: the twig enters at the bottom centre and runs up; small elliptic
    leaves in near-opposite pairs, smaller toward the tip. Quadrants 1 and 3 carry berry clusters in the leaf axils."""
    rng = random.Random(seed)
    rgba = np.zeros((S, S, 4), np.float32)
    rgba[..., :3] = np.array((0.15, 0.25, 0.08), np.float32)
    hmap = np.full((S, S), 0.5, np.float32)
    Q = S // 2
    twig = (0.36, 0.27, 0.19)
    for qi in range(4):
        ox, oy = (qi % 2) * Q, (qi // 2) * Q
        berries = qi in (1, 3)
        # twig path (slight S-curve), y up = v up
        npt = 8
        top_y = oy + Q * rng.uniform(0.78, 0.86)
        bend = rng.uniform(-0.08, 0.08) * Q
        path = [(ox + Q * 0.5 + bend * math.sin(math.pi * k / (npt - 1)) * (k / (npt - 1)), oy + 1 + (top_y - oy - 1) * k / (npt - 1)) for k in range(npt)]
        for k in range(npt - 1):
            _paint_line(rgba, hmap, path[k], path[k + 1], Q * (0.014 - 0.009 * k / npt), Q * (0.014 - 0.009 * (k + 1) / npt), twig)
        def at(t):
            f = t * (npt - 1); k = min(int(f), npt - 2); r = f - k
            return (path[k][0] + (path[k + 1][0] - path[k][0]) * r, path[k][1] + (path[k + 1][1] - path[k][1]) * r)
        # leaf pairs from the base up; berries painted first (behind leaves) at a few nodes
        nodes = [0.16, 0.3, 0.43, 0.55, 0.66, 0.76, 0.85, 0.93]
        later = []
        for ni, t in enumerate(nodes):
            p = at(t)
            sz = 1.0 - 0.45 * t
            for side in (-1, 1):
                a = math.pi / 2 + side * rng.uniform(0.95, 1.3) * (1.1 - 0.35 * t) + rng.uniform(-0.1, 0.1)
                ln = Q * rng.uniform(0.27, 0.34) * sz
                wd = ln * rng.uniform(0.21, 0.26)
                col = BB_LEAF_PAL[rng.randrange(len(BB_LEAF_PAL))]
                vv = rng.uniform(0.85, 1.12); col = tuple(min(1, c_ * vv) for c_ in col)
                if t > 0.8:
                    col = BB_LEAF_PAL[5]
                if rng.random() < 0.025:
                    col = (0.40, 0.42, 0.15)
                # short petiole
                pb = (p[0] + math.cos(a) * Q * 0.025, p[1] + math.sin(a) * Q * 0.025)
                _paint_line(rgba, hmap, p, pb, Q * 0.005, Q * 0.004, twig)
                later.append((pb, a, ln, wd, col, rng.random() < 0.08, rng.random() < 0.1))
            if berries and ni in (1, 2, 3, 4, 5):
                nb = rng.randint(4, 7)
                bc = BB_BERRY_PAL[rng.randrange(4)] if rng.random() > 0.15 else BB_BERRY_PAL[4]
                side = rng.choice((-1, 1))
                cx0 = p[0] + side * Q * 0.035; cy0 = p[1] - Q * 0.03
                for b_ in range(nb):
                    bx = cx0 + rng.uniform(-1, 1) * Q * 0.035; by = cy0 + rng.uniform(-1, 0.6) * Q * 0.035
                    _paint_line(rgba, hmap, p, (bx, by), Q * 0.003, Q * 0.003, (0.30, 0.28, 0.12))
                    later.insert(0, ("berry", (bx, by), Q * rng.uniform(0.026, 0.032), bc))
        # paint berries first (deepest), then leaves bottom-up so upper leaves overlap the lower ones
        for it in [x for x in later if x[0] != "berry"]:
            pb, a, ln, wd, col, holes, spot = it
            _paint_leaf(rgba, hmap, pb, a, ln, wd, col, rng, holes=holes, spot=spot)
        for it in sorted([x for x in later if x[0] == "berry"], key=lambda x: -x[1][1]):
            _paint_berry(rgba, hmap, it[1], it[2], it[3])
        # terminal bud pair
        p = at(1.0)
        for side in (-1, 1):
            _paint_leaf(rgba, hmap, p, math.pi / 2 + side * 0.25, Q * 0.1, Q * 0.022, BB_LEAF_PAL[5], rng)
    # bleed leaf colour into the transparent texels (no dark fringes when mip-mapped)
    a = rgba[..., 3:4]
    blur = rgba[..., :3] * a
    wsum = a.copy()
    for k in range(4):
        blur = (np.roll(blur, 2 ** k, 0) + np.roll(blur, -2 ** k, 0) + np.roll(blur, 2 ** k, 1) + np.roll(blur, -2 ** k, 1) + blur)
        wsum = (np.roll(wsum, 2 ** k, 0) + np.roll(wsum, -2 ** k, 0) + np.roll(wsum, 2 ** k, 1) + np.roll(wsum, -2 ** k, 1) + wsum)
    fill = blur / np.maximum(wsum, 1e-4)
    rgba[..., :3] = np.where(a > 0.5, rgba[..., :3], np.where(wsum > 1e-3, fill, np.array((0.15, 0.25, 0.08), np.float32)))
    return rgba, hmap

def T_berryskin(seed=8050, S=64):
    """Five colour swatches (columns) for the berry geometry: ripe reds, one dark, one orange."""
    u, v = uvgrid(S)
    col = np.zeros((S, S, 3), np.float32)
    for k, c in enumerate(BB_BERRY_PAL):
        m = (u >= k / 5) & (u < (k + 1) / 5)
        col[m] = np.array(c, np.float32)
    col *= (0.9 + 0.1 * np.sin(v * math.pi))[..., None]
    return col, np.zeros((S, S), np.float32)

def m_bush_berry():
    begin(8000); rnd = random.Random(8000)
    leafm = cached("bb_leaf", lambda: alpha_mat("bb_leaf", *_tc("bb_sprigs", lambda: T_sprigs(8000)), rough=0.55, bump=0.8))
    berrym = cached("bb_berry", lambda: tex_mat("bb_berry", *_tc("bb_berryskin", lambda: T_berryskin()), 0.28, 0.0))
    stemm = cached("bb_stem", lambda: tex_mat("bb_stem", *_tc("bb_stemtex", lambda: T_bark((0.30, 0.25, 0.19), 8060, peel=0.1)), 0.85, 1.0))
    # ---------------- skeleton: 7 main stems from a tight crown, side branches spreading outward
    segs = []          # (points, r0, r1, sides)
    attach = []        # (point, direction, depth) where sprig cards sit
    def grow(p, d, L, r0, r1, depth, nseg, curve_up=0.35):
        pts = [p.copy()]
        dd = d.copy()
        for k in range(nseg):
            out = Vector((pts[-1].x, pts[-1].y, 0))
            out = out.normalized() if out.length > 1e-4 else Vector((1, 0, 0))
            dd = (dd + Vector((0, 0, curve_up / nseg)) + out * (0.12 / nseg) + Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.5, 0.5))) * 0.08).normalized()
            pts.append(pts[-1] + dd * (L / nseg))
        segs.append((pts, r0, r1, 4 if depth == 0 else 3))
        return pts
    NM = 7
    for i in range(NM):
        az = i / NM * 2 * math.pi + rnd.uniform(-0.3, 0.3)
        el = rnd.uniform(0.8, 1.1) if i % 3 else rnd.uniform(1.2, 1.4)
        d = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
        p0 = Vector((math.cos(az) * 0.03, math.sin(az) * 0.03, -0.03))
        L = rnd.uniform(0.66, 0.86)
        pts = grow(p0, d, L, 0.012, 0.005, 0, 6, curve_up=0.18)
        nb = rnd.randint(3, 4)
        for k in range(nb):
            t = 0.25 + 0.6 * (k + rnd.uniform(0.0, 0.6)) / nb
            f = t * (len(pts) - 1); j = min(int(f), len(pts) - 2)
            q = pts[j].lerp(pts[j + 1], f - j)
            pd = (pts[j + 1] - pts[j]).normalized()
            out = Vector((q.x, q.y, 0)).normalized()
            side = pd.cross(Vector((0, 0, 1)))
            side = side.normalized() if side.length > 1e-3 else Vector((1, 0, 0))
            side = Matrix.Rotation(rnd.uniform(-1.2, 1.2), 3, pd) @ side
            bd = (pd * 0.4 + side * 0.6 + out * 0.45 + Vector((0, 0, 0.05))).normalized()
            L2 = rnd.uniform(0.24, 0.4) * (1.15 - 0.45 * t)
            bp = grow(q, bd, L2, 0.0055, 0.0028, 1, 2, curve_up=0.25)
            for tt in (0.4, 0.72, 1.0):
                ff = tt * (len(bp) - 1); jj = min(int(ff), len(bp) - 2)
                attach.append((bp[jj].lerp(bp[jj + 1], ff - jj), (bp[jj + 1] - bp[jj]).normalized(), 1))
        for tt in (0.45, 0.62, 0.78, 0.9, 1.0):
            ff = tt * (len(pts) - 1); jj = min(int(ff), len(pts) - 2)
            attach.append((pts[jj].lerp(pts[jj + 1], ff - jj), (pts[jj + 1] - pts[jj]).normalized(), 0))
    for (pts, r0, r1, sides) in segs:
        tube(pts, lambda t, r0=r0, r1=r1: r0 + (r1 - r0) * t, stemm, sides, "stem", caps=False)   # ends hidden in the crown / sprigs
    # ---------------- sprig cards (folded along the twig), base on the branch, pointing out/up
    verts, faces, fuv = [], [], []
    for k, (p, d, depth) in enumerate(attach):
        for rep in range(2 if (depth == 0 or rnd.random() < 0.3) else 1):
            out = Vector((p.x, p.y, 0)); out = out.normalized() if out.length > 1e-4 else Vector((1, 0, 0))
            ax = (d * 0.5 + out * 0.6 + Vector((0, 0, 0.25)) + Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.6, 0.6))) * 0.45).normalized()
            if rep == 1:
                ax = (ax + Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), 0)) * 0.9).normalized()
            hgt = rnd.uniform(0.19, 0.26)
            wid = hgt
            ref = Vector((0, 0, 1)) if abs(ax.z) < 0.9 else Vector((1, 0, 0))
            sd = ax.cross(ref).normalized()
            sd = Matrix.Rotation(rnd.uniform(-0.7, 0.7), 3, ax) @ sd
            nrm = sd.cross(ax).normalized()
            if nrm.z < 0:
                nrm = -nrm
            fold = wid * 0.2
            droop = rnd.uniform(0.02, 0.05)
            q = rnd.randrange(4)
            u0, v0 = (q % 2) * 0.5, (q // 2) * 0.5
            b0 = len(verts)
            for row, tr in enumerate((0.0, 1.0)):
                c = p + ax * hgt * tr - nrm * droop * tr
                for col_, sx in enumerate((-1, 0, 1)):
                    verts.append(c + sd * sx * wid * 0.5 - nrm * fold * abs(sx) * (0.5 + 0.5 * tr))
            for col_ in range(2):
                a_ = b0 + col_
                faces.append((a_, a_ + 1, a_ + 4, a_ + 3))
                fuv.append(tuple((u0 + 0.25 * ((i_ - b0) % 3), v0 + 0.003 + 0.494 * ((i_ - b0) // 3)) for i_ in (a_, a_ + 1, a_ + 4, a_ + 3)))
    mk(verts, faces, leafm, "leaf_cards", True, fuv=fuv)
    # ---------------- berry clusters hanging below the outer sprigs
    # (review pass: clusters were 1.5 cm berries tucked under the sprigs and vanished at play distance; now
    #  15 well-spread clusters of 2.1-2.5 cm berries sit on the outside of the canopy, in front of the leaves)
    cand = [a for a in attach if Vector((a[0].x, a[0].y, 0)).length > 0.24 and a[0].z > 0.3]
    rnd.shuffle(cand)
    cand.sort(key=lambda a: -(Vector((a[0].x, a[0].y, 0)).length + 0.5 * a[0].z + rnd.uniform(0, 0.25)))
    picked = []
    for a in cand:
        if all((a[0] - q[0]).length > 0.2 for q in picked):
            picked.append(a)
        if len(picked) >= 15:
            break
    bm = bmesh.new()
    nclus = 0
    for (p, d, depth) in picked:
        nclus += 1
        out = Vector((p.x, p.y, 0)).normalized()
        cc = p + out * 0.06 + d * 0.03 + Vector((0, 0, -0.03))
        tube([p, cc + Vector((0, 0, 0.012))], 0.0022, stemm, 3, "pedicel", caps=False)
        swatch = rnd.randrange(4) if rnd.random() > 0.15 else 4
        nb = rnd.randint(4, 6)
        for b_ in range(nb):
            r = rnd.uniform(0.021, 0.025)
            off = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1.1, 0.5))) * 0.028 + out * 0.012
            ret = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r)
            for v in ret["verts"]:
                v.co += cc + off
            sw = swatch if rnd.random() > 0.2 else rnd.randrange(4)
            for f in {f for v in ret["verts"] for f in v.link_faces}:
                f.smooth = True
            # uv: centre of the swatch column
            uvlay = bm.loops.layers.uv.verify()
            for f in {f for v in ret["verts"] for f in v.link_faces}:
                for l in f.loops:
                    l[uvlay].uv = ((sw + 0.5) / 5, 0.5 + 0.4 * (l.vert.co.z - (cc + off).z) / r)
    me = bpy.data.meshes.new("berries"); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new("berries", me); bpy.context.collection.objects.link(ob); me.materials.append(berrym)
    o = everything_joined("bush_berry", (0, 0, 0))
    # fit to the base model's footprint and height (x -0.72..0.76, y -0.71..0.79, top 0.93)
    co = np.zeros(len(o.data.vertices) * 3, np.float32); o.data.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    mn, mx = co.min(0), co.max(0)
    print("BUSH raw bbox", mn, mx, "clusters", nclus)
    fx = np.clip(1.47 / (mx[0] - mn[0]), 0.85, 1.15); fy = np.clip(1.50 / (mx[1] - mn[1]), 0.85, 1.15); fz = np.clip(0.93 / mx[2], 0.85, 1.15)
    co[:, 0] *= fx; co[:, 1] *= fy; co[:, 2] = np.where(co[:, 2] > 0, co[:, 2] * fz, co[:, 2])
    o.data.vertices.foreach_set("co", co.ravel()); o.data.update()
    tris_report("bush_berry")
    export_auto("bush_berry")


BUILDERS = [m_foundation, m_wreck, m_lighthouse, m_sea_cave, m_camp_tent, m_clay_deposit, m_bush_berry]
