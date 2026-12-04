"""T37: Generate seamless 1K PBR textures (BaseColor + DirectX Normal) for tropical coral sand, jungle turf/soil, and underwater caustics."""
import os
import math
import struct
import zlib
import numpy as np

OUT_DIR = r"C:\SaltHorizon\Intermediate\T37_Terrain_Tex"
os.makedirs(OUT_DIR, exist_ok=True)


def save_png_rgb(path: str, rgb_u8: np.ndarray):
    h, w, _ = rgb_u8.shape
    raw = b"".join(b"\x00" + rgb_u8[y].tobytes() for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def tileable_fbm(size: int, octaves: int = 5, base_freq: int = 4, seed: int = 3701) -> np.ndarray:
    rng = np.random.default_rng(seed)
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    for o in range(octaves):
        freq = base_freq * (2 ** o)
        g = rng.random((freq, freq), dtype=np.float32)
        ys = np.linspace(0, freq, size, endpoint=False)
        xs = np.linspace(0, freq, size, endpoint=False)
        y0 = np.floor(ys).astype(np.int32) % freq
        x0 = np.floor(xs).astype(np.int32) % freq
        y1 = (y0 + 1) % freq
        x1 = (x0 + 1) % freq
        fy = (ys - np.floor(ys)).astype(np.float32)
        fx = (xs - np.floor(xs)).astype(np.float32)
        fy = fy * fy * (3.0 - 2.0 * fy)
        fx = fx * fx * (3.0 - 2.0 * fx)
        v00 = g[y0[:, None], x0[None, :]]
        v10 = g[y0[:, None], x1[None, :]]
        v01 = g[y1[:, None], x0[None, :]]
        v11 = g[y1[:, None], x1[None, :]]
        val = (v00 * (1 - fx[None, :]) + v10 * fx[None, :]) * (1 - fy[:, None]) + (v01 * (1 - fx[None, :]) + v11 * fx[None, :]) * fy[:, None]
        acc += val * amp
        tot += amp
        amp *= 0.5
    return np.clip(acc / tot, 0.0, 1.0)


def height_to_normal_dx(h: np.ndarray, strength: float = 3.5) -> np.ndarray:
    """Convert periodic heightmap [0,1] into DirectX tangent-space normal map (UE5 convention: -Y green)."""
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = dy  # DirectX Y-down!
    nz = np.ones_like(h)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=-1)
    return (np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8)


def make_sand(size: int = 1024):
    """Wind-rippled tropical white-gold coral sand + fine shell-grain sparkle."""
    rng = np.random.default_rng(3710)
    n_macro = tileable_fbm(size, octaves=4, base_freq=4, seed=3711)
    n_med = tileable_fbm(size, octaves=5, base_freq=10, seed=3712)
    grain = rng.random((size, size), dtype=np.float32)

    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    u = xx / float(size)
    v = yy / float(size)
    # Periodic wind ripples warped gently by macro noise
    phase = 2.0 * math.pi * (v * 9.0 + u * 2.0) + (n_macro - 0.5) * 3.8 + (n_med - 0.5) * 1.1
    ripples = 0.5 + 0.5 * np.sin(phase)
    # Slight asymmetric dune crest profile
    ripples = np.power(ripples, 0.78)

    h = ripples * 0.58 + n_med * 0.28 + grain * 0.14
    norm = height_to_normal_dx(h, strength=4.2)
    p_n = os.path.join(OUT_DIR, "T_Terrain_Sand_N.png")
    save_png_rgb(p_n, norm)

    # Warm sunlit ivory-cream coral sand with subtle darker trough shade & tiny shell flecks
    flecks = (grain > 0.965).astype(np.float32) * 0.09 - (grain < 0.045).astype(np.float32) * 0.11
    val = 0.88 + 0.06 * (ripples - 0.5) + 0.07 * (n_macro - 0.5) + flecks
    r = np.clip(val * 0.98, 0.0, 1.0)
    g = np.clip(val * 0.91, 0.0, 1.0)
    b = np.clip(val * 0.77, 0.0, 1.0)
    p_bc = os.path.join(OUT_DIR, "T_Terrain_Sand_BC.png")
    save_png_rgb(p_bc, (np.stack([r, g, b], axis=-1) * 255.0).astype(np.uint8))
    print(f"Saved {p_bc} and {p_n}")


def make_jungle_turf(size: int = 1024):
    """Rich dappled tropical grass, mossy soil, dark humus, and scattered dry palm fibers."""
    rng = np.random.default_rng(3720)
    n_patch = tileable_fbm(size, octaves=4, base_freq=4, seed=3721)
    n_clump = tileable_fbm(size, octaves=5, base_freq=14, seed=3722)
    n_micro = tileable_fbm(size, octaves=4, base_freq=32, seed=3723)
    speck = rng.random((size, size), dtype=np.float32)

    # Blend between rich lush moss-grass (where n_patch > 0.42) and dark warm tropical loam/humus
    grass_w = np.clip((n_patch - 0.34) / 0.32, 0.0, 1.0)
    grass_w = grass_w * (0.65 + 0.35 * n_clump)

    # Rich tropical moss-grass RGB (varied deep emerald + warm sunlit olive tips)
    g_r = 0.12 + 0.12 * n_clump + 0.06 * n_micro
    g_g = 0.24 + 0.17 * n_clump + 0.08 * n_micro
    g_b = 0.06 + 0.06 * n_clump + 0.03 * n_micro

    # Dark rich tropical earth / fallen palm fiber mulch
    s_r = 0.17 + 0.11 * n_clump + 0.05 * speck
    s_g = 0.13 + 0.08 * n_clump + 0.04 * speck
    s_b = 0.08 + 0.05 * n_clump + 0.02 * speck

    r = s_r * (1.0 - grass_w) + g_r * grass_w
    g = s_g * (1.0 - grass_w) + g_g * grass_w
    b = s_b * (1.0 - grass_w) + g_b * grass_w

    # Tiny dry golden fallen straw/leaf flecks for photorealistic ground breakup
    litter = (n_micro > 0.78).astype(np.float32) * (speck > 0.65).astype(np.float32) * 0.55
    r = r * (1.0 - litter) + 0.36 * litter
    g = g * (1.0 - litter) + 0.27 * litter
    b = b * (1.0 - litter) + 0.14 * litter

    p_bc = os.path.join(OUT_DIR, "T_Terrain_Jungle_BC.png")
    save_png_rgb(p_bc, (np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0) * 255.0).astype(np.uint8))

    h = n_clump * 0.52 + n_micro * 0.33 + grass_w * 0.15
    norm = height_to_normal_dx(h, strength=6.5)
    p_n = os.path.join(OUT_DIR, "T_Terrain_Jungle_N.png")
    save_png_rgb(p_n, norm)
    print(f"Saved {p_bc} and {p_n}")


def make_caustics(size: int = 512):
    """Crisp seamless Voronoi-ridge sunlit underwater caustic light web."""
    rng = np.random.default_rng(3730)
    num_pts = 36
    pts = rng.random((num_pts, 2), dtype=np.float32)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)
    d1 = np.full((size, size), 10.0, dtype=np.float32)
    d2 = np.full((size, size), 10.0, dtype=np.float32)
    for px, py in pts:
        # Periodic torus distance
        dx = np.abs(xx - px)
        dx = np.minimum(dx, 1.0 - dx)
        dy = np.abs(yy - py)
        dy = np.minimum(dy, 1.0 - dy)
        dist = np.sqrt(dx * dx + dy * dy)
        swap = dist < d1
        d2 = np.where(swap, d1, np.minimum(d2, dist))
        d1 = np.where(swap, dist, d1)
    # Ridge = where d2 - d1 approaches 0!
    edge = np.clip(1.0 - (d2 - d1) / 0.032, 0.0, 1.0) ** 2.4
    rgb = np.stack([edge, edge, edge], axis=-1)
    p = os.path.join(OUT_DIR, "T_Terrain_Caustics.png")
    save_png_rgb(p, (rgb * 255.0).astype(np.uint8))
    print(f"Saved {p}")


if __name__ == "__main__":
    make_sand()
    make_jungle_turf()
    make_caustics()
    print("ALL T37 TERRAIN TEXTURES GENERATED")
