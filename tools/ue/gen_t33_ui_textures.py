"""T33: Generate procedural weathered sea-chart parchment, journal page, and map pin RGBA PNG textures."""
import os
import math
import struct
import zlib
import numpy as np

OUT_DIR = r"C:\SaltHorizon\Intermediate\T33_UI_Tex"
os.makedirs(OUT_DIR, exist_ok=True)


def save_png_rgba(path: str, rgba_u8: np.ndarray):
    h, w, _ = rgba_u8.shape
    raw = b"".join(b"\x00" + rgba_u8[y].tobytes() for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def fbm_2d(h: int, w: int, octaves: int = 5, base: int = 4, seed: int = 3301) -> np.ndarray:
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    for o in range(octaves):
        fh = max(2, int(base * (2 ** o)))
        fw = max(2, int(base * (2 ** o) * w / h))
        g = rng.random((fh + 1, fw + 1), dtype=np.float32)
        ys = np.linspace(0, fh, h, endpoint=False)
        xs = np.linspace(0, fw, w, endpoint=False)
        y0 = np.floor(ys).astype(np.int32)
        x0 = np.floor(xs).astype(np.int32)
        fy = (ys - y0).astype(np.float32)
        fx = (xs - x0).astype(np.float32)
        fy = fy * fy * (3.0 - 2.0 * fy)
        fx = fx * fx * (3.0 - 2.0 * fx)
        v00 = g[y0[:, None], x0[None, :]]
        v10 = g[y0[:, None], x0[None, :] + 1]
        v01 = g[y0[:, None] + 1, x0[None, :]]
        v11 = g[y0[:, None] + 1, x0[None, :] + 1]
        val = (v00 * (1 - fx[None, :]) + v10 * fx[None, :]) * (1 - fy[:, None]) + (v01 * (1 - fx[None, :]) + v11 * fx[None, :]) * fy[:, None]
        acc += val * amp
        tot += amp
        amp *= 0.5
    return np.clip(acc / tot, 0.0, 1.0)


def make_parchment_map(w: int = 1024, h: int = 768):
    n_paper = fbm_2d(h, w, octaves=5, base=5, seed=3301)
    n_stain = fbm_2d(h, w, octaves=3, base=3, seed=3302)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / float(w - 1)
    v = yy / float(h - 1)

    # Warm aged sea-chart cream-parchment with slight weathered teal sea wash in center
    base_r = 0.84 + 0.08 * (n_paper - 0.5) - 0.10 * np.clip(n_stain - 0.55, 0.0, 1.0)
    base_g = 0.77 + 0.07 * (n_paper - 0.5) - 0.09 * np.clip(n_stain - 0.55, 0.0, 1.0)
    base_b = 0.62 + 0.07 * (n_paper - 0.5) - 0.08 * np.clip(n_stain - 0.55, 0.0, 1.0)

    # Subtle weathered edge vignette / burned parchment border
    ex = np.minimum(u, 1.0 - u)
    ey = np.minimum(v, 1.0 - v)
    edge = np.minimum(ex * 1.33, ey)
    vig = np.clip(edge / 0.14, 0.0, 1.0)
    dark = 0.58 + 0.42 * (vig ** 0.65)
    r = base_r * dark
    g = base_g * dark * (0.94 + 0.06 * vig)
    b = base_b * dark * (0.86 + 0.14 * vig)

    # Crisp double ink cartographer border frame
    ink_r, ink_g, ink_b = 0.24, 0.17, 0.11
    b_outer = ((np.abs(xx - 26) < 1.6) | (np.abs(xx - (w - 26)) < 1.6)) & (yy >= 24) & (yy <= h - 24)
    b_outer |= ((np.abs(yy - 24) < 1.6) | (np.abs(yy - (h - 24)) < 1.6)) & (xx >= 26) & (xx <= w - 26)
    b_inner = ((np.abs(xx - 34) < 0.9) | (np.abs(xx - (w - 34)) < 0.9)) & (yy >= 32) & (yy <= h - 32)
    b_inner |= ((np.abs(yy - 32) < 0.9) | (np.abs(yy - (h - 32)) < 0.9)) & (xx >= 34) & (xx <= w - 34)

    # Delicate nautical latitude/longitude grid inside chart
    in_chart = (xx > 36) & (xx < w - 36) & (yy > 34) & (yy < h - 34)
    grid = np.zeros((h, w), dtype=np.float32)
    for gx in range(128, w - 64, 128):
        grid = np.maximum(grid, np.exp(-((xx - gx) ** 2) * 1.8) * 0.22)
    for gy in range(128, h - 64, 128):
        grid = np.maximum(grid, np.exp(-((yy - gy) ** 2) * 1.8) * 0.22)

    # 8-point nautical Compass Rose + rhumb lines centered at bottom-right (cx=882, cy=638)
    cx, cy = 882.0, 638.0
    dx = xx - cx
    dy = yy - cy
    dist = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)

    # Faint rhumb lines radiating across the sea chart
    rhumb = np.zeros((h, w), dtype=np.float32)
    for k in range(8):
        a = k * (math.pi / 8.0)
        perp = np.abs(dx * math.sin(a) - dy * math.cos(a))
        rhumb = np.maximum(rhumb, np.exp(-(perp ** 2) * 1.5) * 0.11)
    grid = np.maximum(grid, rhumb) * in_chart

    # Compass rose rings + 4 primary & 4 secondary star points
    rose = np.zeros((h, w), dtype=np.float32)
    ring1 = np.exp(-(((dist - 62.0) / 1.6) ** 2)) * 0.85
    ring2 = np.exp(-(((dist - 54.0) / 1.1) ** 2)) * 0.55
    rose = np.maximum(ring1, ring2)

    # Primary 4-point star (N/E/S/W)
    star4 = np.abs(np.cos(2.0 * ang)) ** 5.5
    rad4 = 72.0 * star4 + 12.0 * (1.0 - star4)
    rose = np.maximum(rose, np.clip((rad4 - dist) / 2.2, 0.0, 1.0) * 0.82)

    # Secondary 4-point diagonal star (NE/SE/SW/NW)
    star4d = np.abs(np.sin(2.0 * ang)) ** 6.5
    rad4d = 48.0 * star4d + 10.0 * (1.0 - star4d)
    rose = np.maximum(rose, np.clip((rad4d - dist) / 2.2, 0.0, 1.0) * 0.55)

    # Center dot
    rose = np.maximum(rose, np.clip((6.5 - dist) / 1.5, 0.0, 1.0) * 0.95)

    ink_mask = np.clip(grid + rose + b_outer.astype(np.float32) * 0.72 + b_inner.astype(np.float32) * 0.45, 0.0, 1.0)
    r = r * (1.0 - ink_mask) + ink_r * ink_mask
    g = g * (1.0 - ink_mask) + ink_g * ink_mask
    b = b * (1.0 - ink_mask) + ink_b * ink_mask

    # Soft rounded corner alpha
    a = np.ones((h, w), dtype=np.float32)
    rgba = np.stack([np.clip(r, 0, 1), np.clip(g, 0, 1), np.clip(b, 0, 1), a], axis=-1)
    path = os.path.join(OUT_DIR, "T_UI_ParchmentMap.png")
    save_png_rgba(path, (rgba * 255.0).astype(np.uint8))
    print(f"Saved {path}")


def make_journal_page(w: int = 512, h: int = 640):
    n = fbm_2d(h, w, octaves=5, base=4, seed=3305)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / float(w - 1)
    v = yy / float(h - 1)
    edge = np.minimum(np.minimum(u, 1.0 - u), np.minimum(v, 1.0 - v))
    vig = 0.72 + 0.28 * np.clip(edge / 0.14, 0.0, 1.0) ** 0.7

    r = (0.87 + 0.06 * (n - 0.5)) * vig
    g = (0.81 + 0.05 * (n - 0.5)) * vig
    b = (0.68 + 0.05 * (n - 0.5)) * vig

    # Faint notebook horizontal ink lines
    lines = np.zeros((h, w), dtype=np.float32)
    for y_line in range(96, h - 40, 34):
        lines = np.maximum(lines, np.exp(-((yy - y_line) ** 2) * 1.4) * 0.12)
    lines *= ((xx > 28) & (xx < w - 28)).astype(np.float32)

    r = r * (1.0 - lines) + 0.30 * lines
    g = g * (1.0 - lines) + 0.22 * lines
    b = b * (1.0 - lines) + 0.15 * lines
    rgba = np.stack([np.clip(r, 0, 1), np.clip(g, 0, 1), np.clip(b, 0, 1), np.ones((h, w), dtype=np.float32)], axis=-1)
    path = os.path.join(OUT_DIR, "T_UI_JournalPage.png")
    save_png_rgba(path, (rgba * 255.0).astype(np.uint8))
    print(f"Saved {path}")


def make_pins():
    # 1) Player heading pin (crisp coral-gold arrow pointing UP)
    s = 64
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    cx, cy = (xx - 31.5) / 26.0, (yy - 31.5) / 26.0
    # Arrow polygon: tip (0, -0.9), left (-0.65, 0.75), notch (0, 0.35), right (0.65, 0.75)
    in_tri = (cy >= -0.92) & (cy <= 0.78) & (np.abs(cx) <= (cy + 0.92) * 0.42) & (cy <= 0.38 + np.abs(cx) * 0.62)
    alpha = in_tri.astype(np.float32)
    # Dark ink outline
    in_out = (cy >= -1.0) & (cy <= 0.86) & (np.abs(cx) <= (cy + 1.0) * 0.48) & (cy <= 0.46 + np.abs(cx) * 0.62)
    outline = np.clip(in_out.astype(np.float32) - alpha, 0.0, 1.0)
    r = alpha * 0.92 + outline * 0.18
    g = alpha * 0.26 + outline * 0.10
    b = alpha * 0.14 + outline * 0.06
    a = np.clip(alpha + outline, 0.0, 1.0)
    p1 = os.path.join(OUT_DIR, "T_UI_PlayerPin.png")
    save_png_rgba(p1, (np.stack([r, g, b, a], axis=-1) * 255.0).astype(np.uint8))

    # 2) Island stamp icon (hand-inked teal-sepia island silhouette + shallow ring)
    dist = np.sqrt(cx * cx + cy * cy)
    ring = np.exp(-(((dist - 0.78) / 0.09) ** 2))
    land = np.clip((0.52 - dist + 0.08 * np.sin(np.arctan2(cy, cx) * 3.0)) / 0.08, 0.0, 1.0)
    a2 = np.clip(np.maximum(land, ring * 0.75), 0.0, 1.0)
    r2 = land * 0.36 + (1.0 - land) * 0.20
    g2 = land * 0.48 + (1.0 - land) * 0.46
    b2 = land * 0.26 + (1.0 - land) * 0.48
    p2 = os.path.join(OUT_DIR, "T_UI_IslandPin.png")
    save_png_rgba(p2, (np.stack([r2, g2, b2, a2], axis=-1) * 255.0).astype(np.uint8))
    print(f"Saved {p1} and {p2}")


if __name__ == "__main__":
    make_parchment_map()
    make_journal_page()
    make_pins()
    print("ALL T33 UI TEXTURES GENERATED")
