"""T73: tileable coconut-palm trunk bark (numpy only) + the ring layout shared with the trunk geometry.

    /opt/bpyenv/bin/python tools/blender/ue/palm_bark.py [--out SourceArt/Textures/Nature] [--preview]

One tile = the whole circumference (U 0..1) x TILE_V metres of trunk (V). Writes
  T_PalmTrunk_BC.png   sRGB bark without lichen; ALPHA = lichen mask (the material decides how much shows)
  T_PalmTrunk_N.png    DirectX normal
  T_PalmTrunk_ORM.png  R AO, G roughness, B 0
Real Cocos nucifera trunk: grey weathered surface, leaf-scar rings every 5-10 cm (a raised rounded lip with a dark
groove under it, slightly tilted and wavy, now and then broken), fine vertical fibre fissures and longer cracks
between the rings, small lenticel pits, crustose lichen in pale grey-green lobed patches.
"""
import argparse
import math
import os

import numpy as np

TILE_V = 2.4            # metres of trunk per texture tile (V)
W, HPX = 2048, 4096     # texture size (U around, V along)


def ring_positions(seed=7307):
    """Ring centres (metres, 0..TILE_V) with natural spacing jitter; periodic over TILE_V."""
    rng = np.random.default_rng(seed)
    n = 32
    base = np.arange(n) * TILE_V / n
    jit = (rng.random(n) - 0.5) * 0.030
    jit[0] = 0.0
    return np.sort((base + jit) % TILE_V), rng.random(n), rng.random(n)


def ring_profile(v, u=None, seed=7307):
    """Height profile of the leaf-scar rings at trunk distance v (metres; any range, tiled by TILE_V).
    Returns (lip, groove) in 0..1. With u (0..1 around) the rings tilt and wave like the texture does."""
    pos, ph, amp = ring_positions(seed)
    v = np.asarray(v, np.float64) % TILE_V
    lip = np.zeros_like(v)
    groove = np.zeros_like(v)
    for c, p, a in zip(pos, ph, amp):
        off = 0.0
        if u is not None:
            off = (0.010 * math.sin(p * 6.28) * np.sin(2 * math.pi * u + p * 9) + 0.005 * a * np.sin(4 * math.pi * u + p * 3)
                   + 0.002 * np.sin(14 * math.pi * u + p * 21))
        d = v - (c + off)
        d = (d + TILE_V / 2) % TILE_V - TILE_V / 2
        lip = np.maximum(lip, np.exp(-((d - 0.006) / 0.012) ** 2))
        groove = np.maximum(groove, np.exp(-((d + 0.008) / 0.0045) ** 2) * (0.6 + 0.4 * a))
    return lip, groove


# ---------------------------------------------------------------- periodic noise
def fft_noise(h, w, rng, kx_lo, kx_hi, ky_lo, ky_hi, slope=1.0):
    """Periodic noise; frequency bands set separately in U (kx) and V (ky) -> anisotropic streaks."""
    kx = np.abs(np.fft.fftfreq(w) * w)[None, :]
    ky = np.abs(np.fft.fftfreq(h) * h)[:, None]
    ex = (kx / max(kx_hi, 1e-6)) ** 2 + (ky / max(ky_hi, 1e-6)) ** 2
    K = np.sqrt(kx ** 2 + ky ** 2) + 1e-6
    band = (ex <= 1.0) & ((kx >= kx_lo) | (ky >= ky_lo))
    amp = np.where(band, K ** -slope, 0.0)
    amp[0, 0] = 0
    ph = rng.standard_normal((h, w)) + 1j * rng.standard_normal((h, w))
    f = np.real(np.fft.ifft2(amp * ph))
    return ((f - f.mean()) / (f.std() + 1e-12)).astype(np.float32)


def blur(a, s):
    from scipy import ndimage
    return ndimage.gaussian_filter(a, s, mode="wrap")


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def make_bark(seed=7307):
    rng = np.random.default_rng(seed + 1)
    v = (np.arange(HPX)[:, None] + 0.5) / HPX * TILE_V * np.ones((1, W))     # row 0 = V 0 (bottom of tile)
    u = (np.arange(W)[None, :] + 0.5) / W * np.ones((HPX, 1))
    lip, groove = ring_profile(v, u, seed)
    # rings are worn through in places
    wear = smooth(-0.6, 0.6, fft_noise(HPX, W, rng, 3, 24, 2, 40, 1.0))
    lip = lip * (0.45 + 0.55 * wear)
    groove = groove * (0.55 + 0.45 * wear)

    # rings broken up along their length
    brk = smooth(-0.9, 0.4, fft_noise(HPX, W, rng, 20, 120, 0, 60, 0.9))
    groove = groove * brk
    fib = fft_noise(HPX, W, rng, 80, 600, 0, 40, 0.8)                   # fine vertical fibres
    # short vertical fissures: ridged anisotropic noise, two scales -> a cork-like net
    f1 = (1 - smooth(0.0, 0.16, np.abs(fft_noise(HPX, W, rng, 20, 110, 0, 7, 0.9)))) * smooth(-0.2, 0.5, fft_noise(HPX, W, rng, 10, 60, 6, 40, 1.0))
    f2 = (1 - smooth(0.0, 0.14, np.abs(fft_noise(HPX, W, rng, 50, 260, 0, 16, 0.8)))) * smooth(-0.1, 0.6, fft_noise(HPX, W, rng, 20, 120, 12, 90, 1.0))
    fis_mask = smooth(-0.4, 0.9, fft_noise(HPX, W, rng, 3, 30, 3, 60, 1.0))
    cracks = np.clip(f1 * (0.5 + 0.5 * fis_mask) + 0.55 * f2 * fis_mask, 0, 1) * (1 - 0.7 * lip)
    bumps = fft_noise(HPX, W, rng, 4, 60, 4, 120, 1.2)                  # irregular surface
    cork = fft_noise(HPX, W, rng, 80, 420, 20, 200, 0.6)                # pitted cork-like grain
    pits = blur((fft_noise(HPX, W, rng, 200, 600, 200, 1200, 0.0) > 2.9).astype(np.float32), 0.9)

    hgt = (lip * 0.0050 - groove * 0.0028 + fib * 0.00020 - cracks * 0.0016 + bumps * 0.0008
           + cork * 0.00015 - pits * 0.0008).astype(np.float32)

    # colour (sRGB): weathered grey-brown, paler worn lips, dark brown fissures
    grey = np.array([0.55, 0.51, 0.45])
    warm = np.array([0.49, 0.41, 0.33])
    dark = np.array([0.21, 0.16, 0.12])
    pale = np.array([0.66, 0.63, 0.57])
    tone = smooth(-1.4, 1.4, fft_noise(HPX, W, rng, 2, 16, 2, 30, 1.0))
    C = grey[None, None] * (1 - tone[..., None] * 0.6) + warm[None, None] * (tone[..., None] * 0.6)
    C = C * (1 + 0.05 * fib[..., None] + 0.05 * cork[..., None])
    pl = np.clip(lip * 0.55 * (0.5 + 0.5 * smooth(-1, 1, bumps)), 0, 1)
    C = C * (1 - pl[..., None]) + pale[None, None] * pl[..., None]
    shade = np.clip(groove * 0.55 + cracks * 0.6 + pits * 0.5, 0, 1)
    C = C * (1 - shade[..., None]) + dark[None, None] * shade[..., None]
    stain = smooth(0.6, 2.0, fft_noise(HPX, W, rng, 1, 8, 1, 14, 1.0))    # dark rain streaks
    C = C * (1 - 0.18 * stain[..., None] * smooth(0, 1, 0.5 + 0.5 * fft_noise(HPX, W, rng, 2, 30, 0, 3, 1.0))[..., None])

    # lichen: lobed patches (alpha only)
    ln = fft_noise(HPX, W, rng, 2, 40, 2, 70, 1.1) + 0.35 * fft_noise(HPX, W, rng, 40, 220, 60, 440, 0.6)
    lich = smooth(1.35, 1.6, ln) * (1 - 0.8 * groove) * (1 - 0.6 * cracks)
    lich = np.clip(lich + 0.4 * (smooth(2.8, 3.1, fft_noise(HPX, W, rng, 60, 300, 100, 600, 0.3))), 0, 1)

    rough = np.clip(0.88 + 0.06 * shade - 0.04 * lip + 0.02 * fib, 0.6, 1.0)

    # normals (DirectX), pixel sizes: U ~ circumference 1.2 m / W, V = TILE_V / HPX
    pu, pv = 1.2 / W, TILE_V / HPX
    dx = (np.roll(hgt, -1, 1) - np.roll(hgt, 1, 1)) / (2 * pu)
    dy = (np.roll(hgt, -1, 0) - np.roll(hgt, 1, 0)) / (2 * pv)
    nx, ny, nz = -dx, -dy, np.ones_like(hgt)
    ln_ = np.sqrt(nx * nx + ny * ny + 1)
    N = np.stack([nx / ln_ * 0.5 + 0.5, -(ny / ln_) * 0.5 + 0.5, nz / ln_ * 0.5 + 0.5], -1)
    cav = hgt - blur(hgt, 6)
    ao = np.clip(0.88 + cav / (np.std(cav) * 3 + 1e-9) * 0.12 - 0.25 * groove - 0.15 * cracks, 0.3, 1)
    C = np.clip(C * (0.82 + 0.18 * ao)[..., None], 0, 1)
    ORM = np.stack([ao, rough, np.zeros_like(ao)], -1)
    BC = np.concatenate([C, lich[..., None]], -1)
    # image rows go top-down while V goes up: flip so V 0 is the bottom row in UE / Blender
    return BC[::-1], N[::-1], ORM[::-1]


def save(path, arr, mode):
    from PIL import Image
    a = np.clip(arr * 255 + 0.5, 0, 255).astype(np.uint8)
    Image.fromarray(a, mode).save(path, optimize=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="SourceArt/Textures/Nature")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    BC, N, ORM = make_bark()
    save(os.path.join(a.out, "T_PalmTrunk_BC.png"), BC, "RGBA")
    save(os.path.join(a.out, "T_PalmTrunk_N.png"), N, "RGB")
    save(os.path.join(a.out, "T_PalmTrunk_ORM.png"), ORM, "RGB")
    print("T73 bark", BC.shape, "lichen cover %.2f" % BC[..., 3].mean(), "rgb mean", BC[..., :3].mean((0, 1)).round(3))


if __name__ == "__main__":
    main()
