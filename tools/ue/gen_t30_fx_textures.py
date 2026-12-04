"""T30: Generate high-res procedural textures for campfire flame, embers, and rising smoke."""
import os
import math
import struct
import zlib
import numpy as np

OUT_DIR = r"C:\SaltHorizon\Intermediate\T30_FX_Tex"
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


def tileable_fbm(size: int, octaves: int = 5, base_freq: int = 4, seed: int = 101) -> np.ndarray:
    """Seamless 2D value-noise FBM in [0, 1] using periodic bilinear interpolation."""
    rng = np.random.default_rng(seed)
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    total_amp = 0.0
    for o in range(octaves):
        freq = base_freq * (2 ** o)
        grid = rng.random((freq, freq), dtype=np.float32)
        ys = np.linspace(0, freq, size, endpoint=False)
        xs = np.linspace(0, freq, size, endpoint=False)
        y0 = np.floor(ys).astype(np.int32) % freq
        x0 = np.floor(xs).astype(np.int32) % freq
        y1 = (y0 + 1) % freq
        x1 = (x0 + 1) % freq
        fy = (ys - np.floor(ys)).astype(np.float32)
        fx = (xs - np.floor(xs)).astype(np.float32)
        # Smoothstep
        fy = fy * fy * (3.0 - 2.0 * fy)
        fx = fx * fx * (3.0 - 2.0 * fx)
        v00 = grid[y0[:, None], x0[None, :]]
        v10 = grid[y0[:, None], x1[None, :]]
        v01 = grid[y1[:, None], x0[None, :]]
        v11 = grid[y1[:, None], x1[None, :]]
        top = v00 * (1.0 - fx[None, :]) + v10 * fx[None, :]
        bot = v01 * (1.0 - fx[None, :]) + v11 * fx[None, :]
        val = top * (1.0 - fy[:, None]) + bot * fy[:, None]
        acc += val * amp
        total_amp += amp
        amp *= 0.5
    return np.clip(acc / total_amp, 0.0, 1.0)


def make_flame_noise(size: int = 512):
    """Seamless vertically-stretched turbulent flame density noise (R=turbulence, G=detail, B=flicker)."""
    n1 = tileable_fbm(size, octaves=5, base_freq=4, seed=301)
    # Stretch vertically by taking higher horizontal frequency
    n2 = tileable_fbm(size, octaves=5, base_freq=8, seed=302)
    # Warp n1 horizontally by n2 for organic licking tongues
    yy, xx = np.mgrid[0:size, 0:size]
    wx = (xx + (n2 - 0.5) * 42.0).astype(np.int32) % size
    wy = (yy + (n1 - 0.5) * 24.0).astype(np.int32) % size
    warped = n1[wy, wx]
    # Crisp flame ridges
    ridges = np.clip((warped - 0.25) / 0.65, 0.0, 1.0) ** 1.35
    detail = np.clip((n2 - 0.20) / 0.70, 0.0, 1.0)
    rgb = np.stack([ridges, detail, warped], axis=-1)
    path = os.path.join(OUT_DIR, "T_FX_FlameNoise.png")
    save_png_rgb(path, (np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8))
    print(f"Saved {path}")


def make_flame_mask(size: int = 512):
    """Teardrop campfire flame silhouette mask (bright hot core at base, licking tips upward, 0 at all edges)."""
    yy, xx = np.mgrid[0:size, 0:size]
    u = xx / float(size - 1)  # 0..1 left-right
    v = yy / float(size - 1)  # 0=top (tip), 1=bottom (base)
    cx = (u - 0.5) * 2.0      # -1..1
    # Height from bottom: h=0 at bottom, h=1 at top
    h = 1.0 - v

    # Three overlapping organic flame lobes (main center + two flanking smaller tongues)
    def lobe(x_off, width_base, height_max, lean):
        hn = np.clip(h / height_max, 0.0, 1.2)
        # Taper width from base up to pointed tip
        w = width_base * np.power(np.clip(1.0 - hn, 0.0, 1.0), 0.72) * (0.55 + 0.55 * np.sin(np.clip(hn * math.pi, 0.0, math.pi)))
        w = np.maximum(w, 0.001)
        x_curved = cx - x_off - lean * (hn ** 1.6)
        radial = np.clip(1.0 - (x_curved / w) ** 2, 0.0, 1.0)
        # Smooth bottom fade so flame rises softly from coals without flat edge
        base_fade = np.clip(h / 0.14, 0.0, 1.0)
        base_fade = base_fade * base_fade * (3.0 - 2.0 * base_fade)
        tip_fade = np.clip((height_max - h) / 0.18, 0.0, 1.0)
        return np.power(radial, 1.25) * base_fade * tip_fade

    m_main = lobe(0.0, 0.56, 0.94, 0.04)
    m_left = lobe(-0.24, 0.36, 0.72, -0.10)
    m_right = lobe(0.25, 0.34, 0.68, 0.12)
    mask = np.clip(np.maximum(m_main, np.maximum(m_left * 0.85, m_right * 0.85)), 0.0, 1.0)

    # Hot core channel (G) concentrated near lower center
    core = np.clip(1.0 - ((cx / 0.34) ** 2 + ((h - 0.24) / 0.30) ** 2), 0.0, 1.0) ** 1.4
    core *= mask

    # Subtle edge guard so border pixels are strictly 0
    edge_x = np.clip(np.minimum(u, 1.0 - u) / 0.06, 0.0, 1.0)
    edge_y = np.clip(np.minimum(v, 1.0 - v) / 0.05, 0.0, 1.0)
    guard = edge_x * edge_y
    mask *= guard
    core *= guard

    rgb = np.stack([mask, core, np.clip(h * mask, 0.0, 1.0)], axis=-1)
    path = os.path.join(OUT_DIR, "T_FX_FlameMask.png")
    save_png_rgb(path, (np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8))
    print(f"Saved {path}")


def make_ember_bed(size: int = 512):
    """Glowing cracked charcoal & ash bed (Albedo + Emissive heat map)."""
    n_large = tileable_fbm(size, octaves=4, base_freq=5, seed=310)
    n_fine = tileable_fbm(size, octaves=5, base_freq=14, seed=311)

    # Cracks = sharp valleys where n_large crosses 0.48
    crack_dist = np.abs(n_large - 0.48)
    cracks = np.clip(1.0 - crack_dist / 0.11, 0.0, 1.0) ** 2.1
    # Hot ember pockets in cracks + fine glowing specs
    heat = np.clip(cracks * (0.65 + 0.55 * n_fine) + np.clip((n_fine - 0.72) / 0.28, 0.0, 1.0) * 0.55, 0.0, 1.0)

    # Radial falloff so outer edges of the ember mound turn into grey ash & dark charcoal
    yy, xx = np.mgrid[0:size, 0:size]
    u = (xx / float(size - 1) - 0.5) * 2.0
    v = (yy / float(size - 1) - 0.5) * 2.0
    r = np.sqrt(u * u + v * v)
    radial = np.clip(1.0 - (r / 0.92) ** 2.2, 0.0, 1.0)
    heat *= (0.25 + 0.75 * radial)

    # Albedo: dark charcoal chunks (0.04..0.11) + dusty pale ash on outer edges (0.24)
    ash = np.clip((r - 0.48) / 0.42, 0.0, 1.0) * (0.4 + 0.6 * n_fine)
    charcoal = 0.035 + 0.065 * n_large + 0.04 * n_fine
    alb_r = np.clip(charcoal + ash * 0.24, 0.0, 1.0)
    alb_g = np.clip(charcoal * 0.96 + ash * 0.22, 0.0, 1.0)
    alb_b = np.clip(charcoal * 0.92 + ash * 0.20, 0.0, 1.0)
    alb = np.stack([alb_r, alb_g, alb_b], axis=-1)
    p_alb = os.path.join(OUT_DIR, "T_FX_EmberBed_D.png")
    save_png_rgb(p_alb, (alb * 255.0).astype(np.uint8))

    # Emissive color (orange-red glow with hot golden-yellow cores)
    em_r = np.clip(heat * 1.4, 0.0, 1.0)
    em_g = np.clip(np.power(heat, 1.85) * 0.95, 0.0, 1.0)
    em_b = np.clip(np.power(heat, 3.6) * 0.45, 0.0, 1.0)
    em = np.stack([em_r, em_g, em_b], axis=-1)
    p_em = os.path.join(OUT_DIR, "T_FX_EmberBed_E.png")
    save_png_rgb(p_em, (em * 255.0).astype(np.uint8))
    print(f"Saved {p_alb} and {p_em}")


def make_smoke_wisp(size: int = 512):
    """Soft billowing curling smoke texture (R=tileable cloud noise, G=soft radial plume mask)."""
    n_smoke = tileable_fbm(size, octaves=5, base_freq=3, seed=320)
    n_curl = tileable_fbm(size, octaves=4, base_freq=6, seed=321)
    yy, xx = np.mgrid[0:size, 0:size]
    wx = (xx + (n_curl - 0.5) * 54.0).astype(np.int32) % size
    wy = (yy + (n_smoke - 0.5) * 32.0).astype(np.int32) % size
    cloud = np.clip((n_smoke[wy, wx] - 0.22) / 0.68, 0.0, 1.0) ** 1.15

    u = xx / float(size - 1)
    v = yy / float(size - 1)  # 0=top, 1=bottom
    h = 1.0 - v
    cx = (u - 0.5) * 2.0
    # Plume widens as it rises!
    w = 0.34 + 0.52 * h
    radial = np.clip(1.0 - (cx / w) ** 2, 0.0, 1.0) ** 1.5
    bot_fade = np.clip(h / 0.22, 0.0, 1.0)
    top_fade = np.clip((1.0 - h) / 0.35, 0.0, 1.0)
    edge_x = np.clip(np.minimum(u, 1.0 - u) / 0.08, 0.0, 1.0)
    plume = radial * bot_fade * top_fade * edge_x

    rgb = np.stack([cloud, plume, cloud * plume], axis=-1)
    path = os.path.join(OUT_DIR, "T_FX_SmokeWisp.png")
    save_png_rgb(path, (np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8))
    print(f"Saved {path}")


if __name__ == "__main__":
    make_flame_noise()
    make_flame_mask()
    make_ember_bed()
    make_smoke_wisp()
    print("ALL T30 FX TEXTURES GENERATED")
