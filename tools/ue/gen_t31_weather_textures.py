"""T31: Generate seamless procedural rain streaks and branching lightning bolt PNG textures (pure numpy + zlib)."""
import os
import math
import struct
import zlib
import numpy as np

OUT_DIR = r"C:\SaltHorizon\Intermediate\T31_Weather_Tex"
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


def make_rain_streaks(size: int = 512):
    """Seamless 2-layer wind-slanted tropical rain streaks (R=near crisp, G=mid dense, B=fine mist)."""
    rng = np.random.default_rng(3101)
    near = np.zeros((size, size), dtype=np.float32)
    mid = np.zeros((size, size), dtype=np.float32)

    def draw_streak(buf, x0, y0, length, width, slant, brightness):
        steps = max(4, int(length * 1.5))
        for s in range(steps):
            t = s / float(steps - 1)
            # Taper sharply at head & tail
            prof = math.sin(t * math.pi) ** 0.75
            cx = (x0 + slant * t * length) % size
            cy = (y0 + t * length) % size
            ix = int(cx)
            iy = int(cy)
            w_rad = max(1, int(math.ceil(width)))
            for dx in range(-w_rad, w_rad + 1):
                wx = math.exp(-((dx / max(width, 0.45)) ** 2) * 1.8)
                px = (ix + dx) % size
                buf[iy, px] = max(buf[iy, px], brightness * prof * wx)

    # Near crisp drops (130 streaks)
    for _ in range(130):
        draw_streak(
            near,
            float(rng.uniform(0, size)),
            float(rng.uniform(0, size)),
            float(rng.uniform(34, 78)),
            float(rng.uniform(0.7, 1.35)),
            slant=0.11,
            brightness=float(rng.uniform(0.55, 1.0)),
        )

    # Mid softer rain sheet (240 thinner streaks)
    for _ in range(240):
        draw_streak(
            mid,
            float(rng.uniform(0, size)),
            float(rng.uniform(0, size)),
            float(rng.uniform(22, 52)),
            float(rng.uniform(0.5, 0.95)),
            slant=0.14,
            brightness=float(rng.uniform(0.35, 0.80)),
        )

    # Fine spray mist (soft vertical-blurred noise)
    mist = rng.random((size, size)).astype(np.float32)
    mist = (mist + np.roll(mist, 1, axis=0) + np.roll(mist, -1, axis=0) + np.roll(mist, 2, axis=0)) * 0.25
    mist = np.clip((mist - 0.35) * 1.2, 0.0, 1.0) * 0.35

    rgb = np.stack([near, mid, mist], axis=-1)
    path = os.path.join(OUT_DIR, "T_FX_RainStreaks.png")
    save_png_rgb(path, (np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8))
    print(f"Saved {path}")


def make_lightning_bolt(w: int = 512, h: int = 1024):
    """High-contrast branching tropical lightning bolt (R=white-hot core, G=wide electric glow halo, B=soft corona)."""
    rng = np.random.default_rng(3105)
    core = np.zeros((h, w), dtype=np.float32)
    glow = np.zeros((h, w), dtype=np.float32)

    def subdivide(p0, p1, disp, depth):
        if depth == 0:
            return [p0, p1]
        mx = 0.5 * (p0[0] + p1[0]) + float(rng.uniform(-disp, disp))
        my = 0.5 * (p0[1] + p1[1])
        mx = max(36.0, min(w - 36.0, mx))
        left = subdivide(p0, (mx, my), disp * 0.54, depth - 1)
        right = subdivide((mx, my), p1, disp * 0.54, depth - 1)
        return left[:-1] + right

    def raster_polyline(pts, core_r, glow_r, strength=1.0):
        # Distance field rasterizer per segment
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            pad = int(glow_r * 2.5) + 4
            min_x = max(0, int(min(x0, x1)) - pad)
            max_x = min(w - 1, int(max(x0, x1)) + pad)
            min_y = max(0, int(min(y0, y1)) - pad)
            max_y = min(h - 1, int(max(y0, y1)) + pad)
            if min_x >= max_x or min_y >= max_y:
                continue
            yy, xx = np.mgrid[min_y:max_y + 1, min_x:max_x + 1]
            dx = x1 - x0
            dy = y1 - y0
            seg_len2 = dx * dx + dy * dy + 1e-6
            t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / seg_len2, 0.0, 1.0)
            px = x0 + t * dx
            py = y0 + t * dy
            dist = np.sqrt((xx - px) ** 2 + (yy - py) ** 2)
            c_val = np.exp(-((dist / core_r) ** 2)) * strength
            g_val = np.exp(-((dist / glow_r) ** 1.55)) * strength
            core[min_y:max_y + 1, min_x:max_x + 1] = np.maximum(core[min_y:max_y + 1, min_x:max_x + 1], c_val)
            glow[min_y:max_y + 1, min_x:max_x + 1] = np.maximum(glow[min_y:max_y + 1, min_x:max_x + 1], g_val)

    # Main razor-thin jagged trunk from cloud base (y=6) all the way down to ocean surface (y=1018)
    trunk = subdivide((w * 0.52, 6.0), (w * 0.45, 1018.0), disp=118.0, depth=7)
    raster_polyline(trunk, core_r=1.15, glow_r=7.0, strength=1.0)

    # 5 crisp downward-branching electric forks
    fork_specs = [
        (0.18, -115.0, 260.0, 0.72),
        (0.32, 128.0, 310.0, 0.68),
        (0.46, -98.0, 240.0, 0.56),
        (0.60, 92.0, 220.0, 0.48),
        (0.74, -68.0, 165.0, 0.38),
    ]
    for frac, fx_off, fy_len, fstr in fork_specs:
        idx = int(frac * (len(trunk) - 1))
        sx, sy = trunk[idx]
        ex = max(18.0, min(w - 18.0, sx + fx_off))
        ey = min(h - 10.0, sy + fy_len)
        fork = subdivide((sx, sy), (ex, ey), disp=34.0, depth=5)
        raster_polyline(fork, core_r=0.65, glow_r=4.2, strength=fstr)

    # Keep top/bottom continuous into clouds & sea; guard only side edges strictly to 0
    yy, xx = np.mgrid[0:h, 0:w]
    v = yy / float(h - 1)
    u = xx / float(w - 1)
    guard = (
        np.clip(v / 0.02, 0.0, 1.0)
        * np.clip((1.0 - v) / 0.01, 0.0, 1.0)
        * np.clip(u / 0.04, 0.0, 1.0)
        * np.clip((1.0 - u) / 0.04, 0.0, 1.0)
    )
    core *= guard
    glow *= guard
    corona = np.power(glow, 0.75) * 0.40

    rgb = np.stack([core, glow, corona], axis=-1)
    path = os.path.join(OUT_DIR, "T_FX_LightningBolt.png")
    save_png_rgb(path, (np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8))
    print(f"Saved {path}")


if __name__ == "__main__":
    make_rain_streaks()
    make_lightning_bolt()
    print("ALL T31 WEATHER TEXTURES GENERATED")
