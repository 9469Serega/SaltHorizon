"""T72: realistic tileable sand texture sets (numpy only, no bpy needed).

    /opt/bpyenv/bin/python tools/blender/ue/sand_real.py [--out SourceArt/Textures/Terrain] [--size 2048] [--preview]

Writes T_<Name>_BC.png (sRGB), _N.png (DirectX normal), _ORM.png (R AO, G roughness, B 0) for
  Terrain_Sand   dry tropical coral beach sand, one tile = TILE_M["Terrain_Sand"] metres (M_IslandTerrain samples
                 it at 220 cm): warm white grains with pink foraminifera, broken shell and coral bits, faint wind
                 ripples, heavy dark grains gathered in the ripple troughs.
  Seabed_Sand    underwater sand, one tile = 3 m: wave ripples (~11 cm, symmetric, wavy crests with forks), coarse
                 shell hash and rubble in the troughs, faint green-brown biofilm patches.
Everything is periodic (FFT noise, wrapped stamps, np.roll gradients), so the tiles repeat without seams.
"""
import argparse
import math
import os

import numpy as np
from PIL import Image
from scipy import ndimage

TILE_M = {"Terrain_Sand": 2.2, "Seabed_Sand": 3.0}


# ---------------------------------------------------------------- periodic noise
def fft_noise(n, rng, k_lo, k_hi, slope=1.0):
    """Band-limited periodic noise: wavenumbers k_lo..k_hi cycles per tile, amplitude ~ k^-slope. Std 1."""
    kx = np.fft.fftfreq(n) * n
    K = np.sqrt(kx[None, :] ** 2 + kx[:, None] ** 2)
    amp = np.where((K >= k_lo) & (K <= k_hi), np.maximum(K, 1e-6) ** -slope, 0.0)
    ph = rng.standard_normal((n, n)) + 1j * rng.standard_normal((n, n))
    f = np.real(np.fft.ifft2(amp * ph))
    return ((f - f.mean()) / (f.std() + 1e-12)).astype(np.float32)


def blur(a, s):
    return ndimage.gaussian_filter(a, s, mode="wrap")


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def grains(n, rng, cell):
    """Periodic Worley grains: rounded height per grain and a random id per grain (0..1)."""
    m = int(n // cell)
    c = n / m
    jit = rng.random((m, m, 2))
    gid = rng.random((m, m))
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    cy, cx = (yy / c).astype(int), (xx / c).astype(int)
    best = np.full((n, n), 1e9, np.float32)
    bid = np.zeros((n, n), np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            gy, gx = (cy + dy) % m, (cx + dx) % m
            py = (cy + dy + jit[gy, gx, 0]) * c
            px = (cx + dx + jit[gy, gx, 1]) * c
            d = (yy - py) ** 2 + (xx - px) ** 2
            better = d < best
            best = np.where(better, d, best)
            bid = np.where(better, gid[gy, gx], bid)
    r = np.sqrt(best) / c
    return np.clip(1.0 - r * 1.25, 0, 1) ** 0.6, bid


def stamp_fragments(n, rng, count, size_px, kinds, H, C, R, mask_fn=None):
    """Wrapped stamps of irregular flat fragments (shell, coral, dark grains). kinds: list of
    (weight, colour sRGB, colour jitter, height m, roughness, ribbed)."""
    w = np.array([k[0] for k in kinds], float)
    w /= w.sum()
    placed = 0
    tries = 0
    while placed < count and tries < count * 6:
        tries += 1
        y0, x0 = rng.random(2) * n
        if mask_fn is not None and rng.random() > mask_fn(int(y0) % n, int(x0) % n):
            continue
        kind = kinds[rng.choice(len(kinds), p=w)]
        s = size_px[0] * (size_px[1] / size_px[0]) ** (rng.random() ** 2.2)
        a = rng.random() * math.pi
        ax, ay = s, s * (0.35 + 0.6 * rng.random())
        hw = int(s + 3)
        ys = np.arange(-hw, hw + 1)
        Y, X = np.meshgrid(ys, ys, indexing="ij")
        u = (X * math.cos(a) + Y * math.sin(a)) / ax
        v = (-X * math.sin(a) + Y * math.cos(a)) / ay
        # angular shard: max over a few random half-planes (convex polygon distance), slightly rounded
        k = int(rng.integers(4, 8))
        th = np.sort(rng.random(k) * 2 * math.pi + np.arange(k) * 2 * math.pi / k * 0.6)
        rr = 0.7 + 0.3 * rng.random(k)
        d = np.max([(u * math.cos(t) + v * math.sin(t)) / r for t, r in zip(th, rr)], axis=0)
        d = 0.75 * d + 0.25 * np.sqrt(u * u + v * v)
        m = smooth(1.0, 0.75, d)
        if m.max() <= 0:
            continue
        iy = (int(y0) + Y) % n
        ix = (int(x0) + X) % n
        col = np.array(kind[1]) * (1 + kind[2] * (rng.random(3) - 0.5)) * (0.85 + 0.3 * rng.random())
        h = 2.2 * kind[3] * (0.6 + 0.8 * rng.random()) * np.sqrt(np.clip(1 - d * d, 0, 1))
        if kind[5]:  # ribbed shell piece
            h = h * (0.75 + 0.25 * np.cos(u * math.pi * rng.integers(3, 6)))
            col = col[None, None, :] * (0.95 + 0.05 * np.cos(u * math.pi * 4))[..., None]
        else:
            col = np.broadcast_to(col, m.shape + (3,))
        cur = H[iy, ix]
        H[iy, ix] = np.maximum(cur, cur * (1 - m) + (cur.mean() + h) * m)
        C[iy, ix] = C[iy, ix] * (1 - m[..., None]) + col * m[..., None]
        R[iy, ix] = R[iy, ix] * (1 - m) + kind[4] * m
        placed += 1


def height_to_normal(H, px_m, strength=1.0):
    dx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) / (2 * px_m)
    dy = (np.roll(H, -1, 0) - np.roll(H, 1, 0)) / (2 * px_m)
    nx, ny, nz = -dx * strength, dy * strength, np.ones_like(H)  # image rows go down: +V is up in UE
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx / ln, ny / ln, nz / ln
    # DirectX (UE): green = -Y
    return np.stack([nx * 0.5 + 0.5, -ny * 0.5 + 0.5, nz * 0.5 + 0.5], -1)


def cavity_ao(H, px_m):
    s1 = blur(H, 2.0)
    s2 = blur(H, 14.0)
    c1 = np.clip((H - s1) / (np.std(H - s1) * 3 + 1e-9), -1, 1)
    c2 = np.clip((H - s2) / (np.std(H - s2) * 3 + 1e-9), -1, 1)
    return np.clip(0.86 + 0.10 * c1 + 0.08 * c2, 0.35, 1.0)


def save(path, arr, mode="RGB"):
    a = np.clip(arr * 255 + 0.5, 0, 255).astype(np.uint8)
    Image.fromarray(a, mode).save(path, optimize=True)


# ---------------------------------------------------------------- dry beach sand
def beach_sand(n, rng):
    px = TILE_M["Terrain_Sand"] / n
    g1, id1 = grains(n, rng, 1.6)
    g2, id2 = grains(n, rng, 3.1)
    big = fft_noise(n, rng, 1, 6, 1.0)            # dunes / footprints-scale undulation
    mid = fft_noise(n, rng, 6, 40, 1.2)
    # faint wind ripples, asymmetric (gentle stoss, steep lee), ~7 cm, crest wander
    warp = fft_noise(n, rng, 1, 5, 1.0) * 0.9 + fft_noise(n, rng, 5, 14, 1.0) * 0.18
    yy, xx = np.mgrid[0:n, 0:n] / n
    ph = (xx * 31 + yy * 3 + warp) % 1.0          # integer cycles -> periodic
    rip = np.where(ph < 0.78, ph / 0.78, (1 - ph) / 0.22)
    rip_amp = smooth(-0.6, 0.8, fft_noise(n, rng, 1, 4, 1.0))  # ripples fade in and out
    H = (big * 0.0022 + mid * 0.0008 + rip * 0.0016 * rip_amp + g1 * 0.0005 + g2 * 0.0004 + rng.random((n, n)) * 0.00015).astype(np.float32)
    trough = smooth(0.45, 0.05, rip) * rip_amp

    # colour: per-grain palette (sRGB): cream coral, white, tan quartz, pink foram, grey, rare dark
    pal = np.array([[0.93, 0.86, 0.70], [0.97, 0.94, 0.85], [0.88, 0.76, 0.56],
                    [0.93, 0.75, 0.66], [0.76, 0.71, 0.62], [0.42, 0.37, 0.32]])
    cdf = np.cumsum([0.48, 0.20, 0.19, 0.07, 0.05, 0.01])
    pick = lambda gid: np.searchsorted(cdf, gid * cdf[-1])
    c1 = pal[np.clip(pick(id1), 0, 5)]
    c2 = pal[np.clip(pick(id2), 0, 5)]
    C = (c1 * 0.55 + c2 * 0.45)
    C *= (0.92 + 0.08 * g1)[..., None]
    tone = blur(fft_noise(n, rng, 2, 12, 1.0), 2)
    C *= (1 + 0.035 * tone)[..., None]
    warm = smooth(-1, 1.5, fft_noise(n, rng, 1, 6, 1.0))
    C = C * (1 - 0.10 * warm[..., None]) + np.array([0.90, 0.78, 0.58]) * 0.10 * warm[..., None]
    # heavy dark grains collect in troughs
    dark = (rng.random((n, n)) < 0.006 + 0.05 * trough) & (g1 > 0.3)
    C[dark] = C[dark] * 0.6 + np.array([0.36, 0.32, 0.28]) * 0.4
    R = np.full((n, n), 0.90, np.float32) + 0.04 * (rng.random((n, n)) - 0.5)

    kinds = [  # weight, colour, jitter, height m, roughness, ribbed
        (5, (0.93, 0.90, 0.84), 0.10, 0.0010, 0.55, True),    # bleached shell flake
        (2, (0.90, 0.74, 0.70), 0.12, 0.0009, 0.50, True),    # pink shell
        (3, (0.86, 0.82, 0.74), 0.10, 0.0016, 0.85, False),   # coral rubble bit
        (1, (0.60, 0.55, 0.47), 0.20, 0.0010, 0.80, False),   # grey-brown fragment
        (1, (0.95, 0.95, 0.92), 0.05, 0.0008, 0.40, False),   # white tooth / glossy shell
    ]
    stamp_fragments(n, rng, int(2200 * (n / 2048) ** 2), (1.6, 11.0), kinds, H, C, R)
    return H, C, R, px


# ---------------------------------------------------------------- underwater rippled sand
def seabed_sand(n, rng):
    px = TILE_M["Seabed_Sand"] / n
    g1, id1 = grains(n, rng, 1.3)
    g2, id2 = grains(n, rng, 2.6)
    big = fft_noise(n, rng, 1, 5, 1.0)
    warp = fft_noise(n, rng, 1, 3, 1.2) * 0.55 + fft_noise(n, rng, 3, 8, 1.0) * 0.06
    yy, xx = np.mgrid[0:n, 0:n] / n
    N_RIP = 27                                    # 3 m / 27 = 11 cm wavelength
    ph = (yy * N_RIP + xx * 2 + warp) % 1.0
    # forks: a second ripple train with one more crest, blended in patches -> Y-junction defects
    ph2 = (yy * (N_RIP + 1) + xx * 2 + warp) % 1.0
    sel = smooth(-0.3, 0.3, fft_noise(n, rng, 1, 3, 1.0))
    prof = lambda p: 0.5 - 0.5 * np.cos(2 * math.pi * p)
    rip = prof(ph) * (1 - sel) + prof(ph2) * sel
    rip = 1 - (1 - rip) ** 1.6                    # rounded-sharp crests, broad shallow troughs
    rip_amp = 0.55 + 0.45 * smooth(-1.2, 1.0, fft_noise(n, rng, 1, 4, 1.0))
    H = (big * 0.005 + rip * 0.012 * rip_amp + g1 * 0.00030 + g2 * 0.00025).astype(np.float32)
    trough = smooth(0.45, 0.10, rip)

    pal = np.array([[0.88, 0.82, 0.68], [0.93, 0.90, 0.80], [0.78, 0.69, 0.53],
                    [0.83, 0.68, 0.63], [0.62, 0.61, 0.56], [0.33, 0.31, 0.28]])
    cdf = np.cumsum([0.46, 0.18, 0.20, 0.06, 0.08, 0.02])
    pick = lambda gid: np.clip(np.searchsorted(cdf, gid * cdf[-1]), 0, 5)
    C = pal[pick(id1)] * 0.55 + pal[pick(id2)] * 0.45
    C *= (0.90 + 0.10 * g1)[..., None]
    C *= (1.0 + 0.05 * (rip - 0.5))[..., None]    # crests a touch lighter (sorted fine grains)
    film = smooth(0.2, 1.6, fft_noise(n, rng, 2, 10, 1.1)) * (0.5 + 0.5 * trough)
    C = C * (1 - 0.22 * film[..., None]) + np.array([0.52, 0.53, 0.40]) * 0.22 * film[..., None]
    dark = (rng.random((n, n)) < 0.008 + 0.06 * trough) & (g1 > 0.3)
    C[dark] = C[dark] * 0.55 + np.array([0.30, 0.28, 0.25]) * 0.45
    R = np.full((n, n), 0.78, np.float32) + 0.05 * (rng.random((n, n)) - 0.5)

    tr = trough
    kinds = [
        (6, (0.90, 0.87, 0.80), 0.12, 0.0016, 0.50, True),    # shell halves / flakes
        (2, (0.84, 0.66, 0.62), 0.12, 0.0014, 0.45, True),    # pink shell
        (4, (0.80, 0.77, 0.69), 0.12, 0.0030, 0.85, False),   # coral rubble
        (2, (0.52, 0.48, 0.40), 0.25, 0.0020, 0.80, False),   # old grey rubble
        (0.4, (0.40, 0.38, 0.27), 0.25, 0.0004, 0.70, False),   # seagrass detritus (flat, olive)
    ]
    stamp_fragments(n, rng, int(2600 * (n / 2048) ** 2), (1.6, 14.0), kinds, H, C, R,
                    mask_fn=lambda y, x: 0.12 + 0.88 * tr[y, x])
    return H, C, R, px


def write_set(name, fn, out, n, seed, preview):
    rng = np.random.default_rng(seed)
    H, C, R, px = fn(n, rng)
    N = height_to_normal(H, px, strength=1.0)
    AO = cavity_ao(H, px)
    C = np.clip(C * (0.80 + 0.20 * AO)[..., None], 0, 1)   # bake a little occlusion into albedo
    ORM = np.stack([AO, np.clip(R, 0.05, 1), np.zeros_like(AO)], -1)
    os.makedirs(out, exist_ok=True)
    save(os.path.join(out, f"T_{name}_BC.png"), C)
    save(os.path.join(out, f"T_{name}_N.png"), N)
    save(os.path.join(out, f"T_{name}_ORM.png"), ORM)
    print(f"T72 {name}: {n}px, tile {TILE_M[name]} m ({px * 1000:.2f} mm/px), H range {H.min()*100:.2f}..{H.max()*100:.2f} cm,"
          f" BC mean {C.mean((0, 1)).round(3)}", flush=True)
    if preview:
        render_preview(name, C, N, out)


def render_preview(name, C, N, out):
    """Quick lit 2x2 tiling check (lambert from a low sun) to see seams and repetition."""
    n = C.shape[0]
    nn = N * 2 - 1
    nn[..., 1] *= -1
    L = np.array([0.55, 0.35, 0.45])
    L /= np.linalg.norm(L)
    lam = np.clip((nn * L).sum(-1), 0, 1)
    img = np.clip(C * (0.35 + 0.85 * lam)[..., None], 0, 1)
    tiled = np.tile(img, (2, 2, 1))
    save(os.path.join(out, f"preview_{name}_tiled.png"), tiled[::2, ::2])
    crop = img[: n // 4, : n // 4]
    save(os.path.join(out, f"preview_{name}_closeup.png"), crop)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="SourceArt/Textures/Terrain")
    ap.add_argument("--size", type=int, default=2048)
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("names", nargs="*", default=["Terrain_Sand", "Seabed_Sand"])
    a = ap.parse_args()
    fns = {"Terrain_Sand": (beach_sand, 7201), "Seabed_Sand": (seabed_sand, 7202)}
    for nm in a.names:
        write_set(nm, fns[nm][0], a.out, a.size, fns[nm][1], a.preview)


if __name__ == "__main__":
    main()
