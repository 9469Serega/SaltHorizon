"""T44: Generate seamless 1K coastal cliff rock + crisp high-frequency tropical jungle floor BC & DirectX Normal maps."""
import os
import struct
import zlib
import numpy as np

OUT_DIR = r"C:\SaltHorizon\Intermediate\T44_Terrain_Tex"
os.makedirs(OUT_DIR, exist_ok=True)
N = 1024


def write_png(path: str, rgb_u8: np.ndarray):
    h, w, c = rgb_u8.shape
    assert c == 3
    raw = b"".join(b"\x00" + rgb_u8[y].tobytes() for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", ihdr))
        f.write(chunk(b"IDAT", zlib.compress(raw, level=6)))
        f.write(chunk(b"IEND", b""))


def tileable_fbm(seed: int, size: int, freqs, weights):
    rng = np.random.default_rng(seed)
    acc = np.zeros((size, size), dtype=np.float32)
    y = np.linspace(0, 1, size, endpoint=False, dtype=np.float32)
    x = np.linspace(0, 1, size, endpoint=False, dtype=np.float32)
    xx, yy = np.meshgrid(x, y)
    for freq, w in zip(freqs, weights):
        grid = rng.random((freq, freq), dtype=np.float32)
        gx = (xx * freq) % freq
        gy = (yy * freq) % freq
        ix = np.floor(gx).astype(np.int32)
        iy = np.floor(gy).astype(np.int32)
        fx = gx - ix
        fy = gy - iy
        ux = fx * fx * (3.0 - 2.0 * fx)
        uy = fy * fy * (3.0 - 2.0 * fy)
        ix1 = (ix + 1) % freq
        iy1 = (iy + 1) % freq
        a = grid[iy, ix]
        b = grid[iy, ix1]
        c = grid[iy1, ix]
        d = grid[iy1, ix1]
        val = (a * (1 - ux) + b * ux) * (1 - uy) + (c * (1 - ux) + d * ux) * uy
        acc += val * w
    acc -= acc.min()
    acc /= max(1e-6, acc.max())
    return acc


def height_to_normal_dx(h: np.ndarray, strength: float) -> np.ndarray:
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = dy  # DirectX green-down
    nz = np.ones_like(h)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([(nx * inv) * 0.5 + 0.5, (ny * inv) * 0.5 + 0.5, (nz * inv) * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


# --- 1. STRATIFIED VOLCANIC / KARST COASTAL CLIFF ROCK ---
y_norm = np.linspace(0, 1, N, endpoint=False, dtype=np.float32)[:, None]
warp = tileable_fbm(4401, N, [4, 8, 16], [0.55, 0.30, 0.15])
strata = np.sin((y_norm * 14.0 + warp * 1.45) * 2.0 * np.pi) * 0.5 + 0.5
strata = np.power(strata, 0.75)

cracks = np.abs(tileable_fbm(4402, N, [8, 16, 32, 64], [0.35, 0.30, 0.22, 0.13]) - 0.5) * 2.0
cracks = np.clip(cracks * 2.2, 0.0, 1.0)
grain = tileable_fbm(4403, N, [16, 32, 64, 128, 256], [0.26, 0.26, 0.22, 0.16, 0.10])
moss_n = tileable_fbm(4404, N, [6, 12, 24], [0.5, 0.32, 0.18])

height = 0.38 * strata + 0.34 * cracks + 0.28 * grain
height = (height - height.min()) / max(1e-6, height.max() - height.min())

col_dark = np.array([0.14, 0.12, 0.10], dtype=np.float32)
col_mid = np.array([0.31, 0.27, 0.22], dtype=np.float32)
col_light = np.array([0.46, 0.41, 0.33], dtype=np.float32)
col_moss = np.array([0.17, 0.25, 0.10], dtype=np.float32)

t1 = np.clip(height * 1.6, 0.0, 1.0)[..., None]
t2 = np.clip((height - 0.5) * 2.0, 0.0, 1.0)[..., None]
bc = col_dark * (1.0 - t1) + col_mid * t1
bc = bc * (1.0 - t2) + col_light * t2
bc *= (1.0 - np.clip((1.0 - cracks) * 0.75, 0.0, 0.6)[..., None])
moss_mask = np.clip((moss_n - 0.56) * 3.2, 0.0, 1.0) * np.clip(strata * 1.1, 0.0, 1.0)
moss_mask = np.clip(moss_mask * 0.52, 0.0, 0.52)[..., None]
bc = bc * (1.0 - moss_mask) + col_moss * moss_mask

write_png(os.path.join(OUT_DIR, "T_Terrain_Cliff_BC.png"), np.clip(np.power(np.clip(bc, 0, 1), 1 / 2.2) * 255, 0, 255).astype(np.uint8))
write_png(os.path.join(OUT_DIR, "T_Terrain_Cliff_N.png"), height_to_normal_dx(height, strength=9.5))


# --- 2. CRISP HIGH-FREQUENCY TROPICAL JUNGLE TURF, SOIL GRIT & FALLEN LEAF FLECKS ---
rng = np.random.default_rng(4410)
macro_patch = tileable_fbm(4411, N, [4, 8, 16], [0.50, 0.32, 0.18])
mid_clump = tileable_fbm(4412, N, [16, 32, 64], [0.42, 0.35, 0.23])
fine_grit = tileable_fbm(4413, N, [64, 128, 256], [0.40, 0.35, 0.25])
micro_speck = rng.random((N, N), dtype=np.float32)

# Sharp directional turf blades / rootlets (anisotropic high-freq)
blades_a = tileable_fbm(4414, N, [32, 64, 128, 256], [0.22, 0.28, 0.28, 0.22])
blades_b = np.abs(tileable_fbm(4415, N, [48, 96, 192], [0.35, 0.40, 0.25]) - 0.5) * 2.0

# Scatter 2,800 crisp dried leaf flecks, twigs & tiny coral pebbles (tileable wrap!)
fleck_h = np.zeros((N, N), dtype=np.float32)
fleck_leaf = np.zeros((N, N), dtype=np.float32)
fleck_peb = np.zeros((N, N), dtype=np.float32)
yy_i, xx_i = np.mgrid[-9:10, -9:10]
for _ in range(2600):
    cx = int(rng.integers(0, N))
    cy = int(rng.integers(0, N))
    ang = float(rng.uniform(0.0, np.pi))
    rx = float(rng.uniform(3.2, 8.2))
    ry = float(rng.uniform(1.3, 3.2))
    ca, sa = np.cos(ang), np.sin(ang)
    xr = (xx_i * ca + yy_i * sa) / rx
    yr = (-xx_i * sa + yy_i * ca) / ry
    mask = np.clip(1.0 - (xr * xr + yr * yr), 0.0, 1.0)
    ys = (cy + yy_i) % N
    xs = (cx + xx_i) % N
    if rng.random() < 0.78:
        fleck_leaf[ys, xs] = np.maximum(fleck_leaf[ys, xs], mask * float(rng.uniform(0.55, 1.0)))
        fleck_h[ys, xs] = np.maximum(fleck_h[ys, xs], mask * 0.45)
    else:
        fleck_peb[ys, xs] = np.maximum(fleck_peb[ys, xs], mask * float(rng.uniform(0.6, 1.0)))
        fleck_h[ys, xs] = np.maximum(fleck_h[ys, xs], mask * 0.85)

# Rich dark tropical loam + lush emerald-olive turf + dry golden-brown leaf litter + coral pebbles
c_loam_dark = np.array([0.11, 0.085, 0.055], dtype=np.float32)
c_loam_warm = np.array([0.21, 0.16, 0.10], dtype=np.float32)
c_turf_deep = np.array([0.11, 0.21, 0.065], dtype=np.float32)
c_turf_sun = np.array([0.22, 0.34, 0.095], dtype=np.float32)
c_leaf_dry = np.array([0.34, 0.23, 0.11], dtype=np.float32)
c_pebble = np.array([0.45, 0.41, 0.34], dtype=np.float32)

# Base soil with gritty micro-variation
soil_t = np.clip(0.55 * fine_grit + 0.30 * mid_clump + 0.15 * micro_speck, 0.0, 1.0)[..., None]
j_bc = c_loam_dark * (1.0 - soil_t) + c_loam_warm * soil_t

# Clumpy tropical moss/turf patches (high-contrast edges, not blurry wash!)
turf_m = np.clip((macro_patch * 0.55 + mid_clump * 0.45 - 0.36) * 3.1, 0.0, 1.0)
turf_m *= np.clip(0.45 + 0.85 * blades_a, 0.0, 1.0)
turf_shade = np.clip(0.5 * blades_a + 0.35 * blades_b + 0.15 * fine_grit, 0.0, 1.0)[..., None]
turf_col = c_turf_deep * (1.0 - turf_shade) + c_turf_sun * turf_shade
j_bc = j_bc * (1.0 - turf_m[..., None]) + turf_col * turf_m[..., None]

# Overlay crisp fallen leaf flecks & coral pebbles
j_bc = j_bc * (1.0 - fleck_leaf[..., None] * 0.85) + c_leaf_dry * (fleck_leaf[..., None] * 0.85)
j_bc = j_bc * (1.0 - fleck_peb[..., None] * 0.80) + c_pebble * (fleck_peb[..., None] * 0.80)

j_h = 0.22 * mid_clump + 0.32 * fine_grit + 0.24 * blades_a + 0.22 * fleck_h
j_h = (j_h - j_h.min()) / max(1e-6, j_h.max() - j_h.min())

write_png(os.path.join(OUT_DIR, "T_Terrain_Jungle_BC.png"), np.clip(np.power(np.clip(j_bc, 0, 1), 1 / 2.2) * 255, 0, 255).astype(np.uint8))
write_png(os.path.join(OUT_DIR, "T_Terrain_Jungle_N.png"), height_to_normal_dx(j_h, strength=10.0))
print("GENERATED T44 CLIFF + CRISP JUNGLE TEXTURES OK:", OUT_DIR)
