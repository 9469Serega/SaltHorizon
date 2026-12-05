"""Realistic tropical coral sand, seamless 2K (BaseColor + DirectX normal) for M_IslandTerrain.

The tile covers 220 cm (material UV scale), so one pixel is ~1.1 mm: grains are per-pixel colour noise from a real
coral-sand palette (cream quartz, white coral, pink/orange coral bits, rare dark mineral grains), plus shell
fragments (3-14 mm), small wind ripples (~11 cm, warped, asymmetric) and soft macro tone variation.
All noise is FFT-filtered white noise, so it tiles by construction.
Run: py -3.13 tools/ue/gen_sand_realistic.py  -> Intermediate/T37_Terrain_Tex/T_Terrain_Sand_BC.png, _N.png
"""
import os, struct, zlib
import numpy as np

OUT = r"C:\SaltHorizon\Intermediate\T37_Terrain_Tex"
N = 2048
rng = np.random.default_rng(5150)


def save_png(path, img):
    h, w, c = img.shape
    raw = b"".join(b"\x00" + img[y].tobytes() for y in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2 if c == 3 else 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def band_noise(lo, hi, seed):
    """Periodic noise with energy between lo and hi cycles per tile, normalised to [-1, 1]."""
    r = np.random.default_rng(seed)
    f = np.fft.fft2(r.standard_normal((N, N)).astype(np.float32))
    fy = np.fft.fftfreq(N)[:, None] * N
    fx = np.fft.fftfreq(N)[None, :] * N
    k = np.sqrt(fx * fx + fy * fy)
    m = np.clip((k - lo) / max(lo * 0.5, 1), 0, 1) * np.exp(-((k / hi) ** 2))
    out = np.real(np.fft.ifft2(f * m)).astype(np.float32)
    return out / (np.abs(out).max() + 1e-6)


yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / N

# --- height ---
macro = band_noise(1, 4, 11)
warp = band_noise(1, 5, 12) * 2.2 + band_noise(4, 10, 13) * 0.5
phase = 2 * np.pi * (19 * xx + 6 * yy) + warp * 2 * np.pi * 0.9
rip = np.sin(phase) + 0.38 * np.sin(2 * phase + 0.6)          # asymmetric: gentle stoss, steeper lee
rip *= 0.55 + 0.45 * (0.5 + 0.5 * band_noise(1, 3, 14))         # ripples fade in and out
grain_h = rng.random((N, N), dtype=np.float32)
clump = band_noise(60, 200, 15)
height = rip * 0.55 + macro * 0.35 + clump * 0.18 + grain_h * 0.22

# --- colour: per-pixel grains from a palette ---
pal = np.array([
    (0.86, 0.79, 0.66),   # cream quartz
    (0.93, 0.89, 0.80),   # white coral
    (0.78, 0.69, 0.54),   # beige
    (0.70, 0.60, 0.46),   # tan
    (0.90, 0.74, 0.64),   # pink coral
    (0.88, 0.70, 0.50),   # orange foraminifera
    (0.38, 0.34, 0.30),   # dark mineral
    (0.60, 0.56, 0.50),   # grey shell grit
], np.float32)
w = np.array([0.30, 0.22, 0.20, 0.11, 0.06, 0.04, 0.025, 0.045]); w /= w.sum()
idx = rng.choice(len(pal), size=(N, N), p=w)
col = pal[idx]
# grains are ~0.3-1 mm: soften by averaging with a neighbour so it is not pure pixel noise
col = (col * 0.6 + np.roll(col, 1, 0) * 0.2 + np.roll(col, 1, 1) * 0.2)
bright = 1.0 + 0.06 * (rng.random((N, N), dtype=np.float32) - 0.5)
col *= bright[..., None]
# ripple troughs collect darker/heavier grains; crests are bleached
col *= (1.0 + 0.07 * rip[..., None])
# macro tone: patches slightly warmer/greyer
tone = 0.5 + 0.5 * macro
col *= (0.94 + 0.08 * tone)[..., None]
col[..., 2] *= (0.97 + 0.05 * (1 - tone))

# --- shell fragments and coral bits ---
shell_cols = np.array([(0.97, 0.95, 0.90), (0.95, 0.86, 0.80), (0.90, 0.84, 0.74), (0.75, 0.66, 0.58)], np.float32)
for i in range(520):
    cx, cy = rng.integers(0, N, 2)
    a, b = rng.uniform(1.5, 7.0), rng.uniform(1.0, 3.5)
    th = rng.uniform(0, np.pi)
    R = int(a) + 2
    ys, xs = np.mgrid[-R:R + 1, -R:R + 1].astype(np.float32)
    u = (xs * np.cos(th) + ys * np.sin(th)) / a
    v = (-xs * np.sin(th) + ys * np.cos(th)) / b
    d = u * u + v * v
    m = np.clip(1.0 - d, 0, 1) ** 0.5
    if rng.random() < 0.5:   # curved fragment: cut a bite out
        m *= np.clip((u + 0.3) ** 2 + (v - 0.9) ** 2 - 0.5, 0, 1) > 0
    if not m.any():
        continue
    iy = (np.arange(cy - R, cy + R + 1) % N)[:, None]
    ix = (np.arange(cx - R, cx + R + 1) % N)[None, :]
    sc = shell_cols[rng.integers(0, len(shell_cols))] * rng.uniform(0.9, 1.05)
    half = rng.uniform(0.35, 0.8)   # partly buried
    col[iy, ix] = col[iy, ix] * (1 - m[..., None] * half) + sc * (m[..., None] * half)
    height[iy, ix] += m * 0.9 * half

col = np.clip(col, 0, 1)
# overall albedo for sunlit coral sand ~0.55-0.65 linear-ish; the material already tints, keep it natural
bc = (np.power(col, 1 / 1.0) * 255).astype(np.uint8)

# --- normal (DirectX: green down) ---
h = height - height.mean()
dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5
dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5
s = 2.2
nx, ny, nz = -dx * s, dy * s, np.ones_like(h)
l = np.sqrt(nx * nx + ny * ny + nz * nz)
nrm = np.stack([nx / l, ny / l, nz / l], -1)
nrm = ((nrm * 0.5 + 0.5) * 255).astype(np.uint8)

os.makedirs(OUT, exist_ok=True)
save_png(os.path.join(OUT, "T_Terrain_Sand_BC.png"), bc)
save_png(os.path.join(OUT, "T_Terrain_Sand_N.png"), nrm)
print("sand ok", bc.mean(axis=(0, 1)))
