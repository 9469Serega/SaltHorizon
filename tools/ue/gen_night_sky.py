"""Generate a seamless 2048x1024 equirectangular tropical night sky (stars + Milky Way) PNG."""
import math
import os
import random
import struct
import zlib

OUT_DIR = "C:/SaltHorizon/logs/sky_gen"
os.makedirs(OUT_DIR, exist_ok=True)


def write_png_rgba(path: str, w: int, h: int, rows_bytes: list):
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw = b"".join(b"\x00" + r for r in rows_bytes)
    comp = zlib.compress(raw, level=6)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b"IDAT", comp))
        f.write(chunk(b"IEND", b""))


def generate_night_sky(w: int = 2048, h: int = 1024):
    print(f"Generating {w}x{h} tropical night starfield & Milky Way...")
    # Float RGB buffer
    buf_r = [0.0] * (w * h)
    buf_g = [0.0] * (w * h)
    buf_b = [0.0] * (w * h)

    # 1. Subtle tilted Milky Way band (galactic plane tilted ~48 deg across upper hemisphere)
    # Normal vector of galactic plane in unit-sphere coords
    nx, ny, nz = 0.42, -0.58, 0.70
    nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx / nlen, ny / nlen, nz / nlen

    for y in range(h):
        # v=0 is zenith (+Z), v=0.5 is horizon (Z=0), v=1 is nadir (-Z)
        v = y / (h - 1)
        theta = v * math.pi  # 0..pi
        sin_t = math.sin(theta)
        cos_t = math.cos(theta)
        # Fade out below horizon slightly so Additive never glows under the ocean
        hemi_fade = max(0.0, min(1.0, (cos_t + 0.12) / 0.22))
        if hemi_fade <= 0.001:
            continue
        row_off = y * w
        for x in range(w):
            u = x / w
            phi = u * math.tau
            dx = sin_t * math.cos(phi)
            dy = sin_t * math.sin(phi)
            dz = cos_t
            # Distance from galactic plane
            g_dist = abs(dx * nx + dy * ny + dz * nz)
            band = math.exp(-(g_dist * g_dist) / 0.022)
            # Soft multi-frequency dust rifts & bright star-cloud patches along the Milky Way
            cloud = (
                0.55
                + 0.25 * math.sin(phi * 3.0 + theta * 5.0)
                + 0.20 * math.cos(phi * 7.0 - theta * 9.0 + 1.1)
                + 0.15 * math.sin(phi * 13.0 + theta * 11.0 + 2.3)
            )
            rift = 1.0 - 0.55 * math.exp(-((g_dist - 0.015) ** 2) / 0.0016) * max(0.0, math.sin(phi * 5.0 + 0.7))
            mw = max(0.0, band * cloud * rift) * 0.26 * hemi_fade
            # Subtle deep indigo night ambient + silvery-blue/warm Milky Way glow
            idx = row_off + x
            buf_r[idx] = mw * 0.68
            buf_g[idx] = mw * 0.78
            buf_b[idx] = mw * 1.05

    # 2. Procedural Stars (4200 stars distributed uniformly on upper hemisphere + extra dense along Milky Way!)
    rng = random.Random(202614)
    star_colors = [
        (0.76, 0.86, 1.00),  # Blue-white O/B
        (0.92, 0.95, 1.00),  # Crisp white A
        (1.00, 0.97, 0.88),  # Warm white F/G
        (1.00, 0.86, 0.66),  # Golden K
        (1.00, 0.72, 0.52),  # Warm amber M
    ]

    for i in range(4800):
        # Uniform on upper sphere (cos_t in [-0.05, 1.0])
        cos_t = rng.uniform(-0.04, 1.0)
        theta = math.acos(max(-1.0, min(1.0, cos_t)))
        phi = rng.uniform(0.0, math.tau)
        dx = math.sin(theta) * math.cos(phi)
        dy = math.sin(theta) * math.sin(phi)
        dz = cos_t

        # Boost probability of faint stars in Milky Way
        g_dist = abs(dx * nx + dy * ny + dz * nz)
        if i >= 2600 and g_dist > 0.22:
            continue

        cx = (phi / math.tau) * w
        cy = (theta / math.pi) * (h - 1)
        ix = int(cx) % w
        iy = max(1, min(h - 2, int(cy)))

        # Crisp pinpoint stars (at 4096x2048: radius 1 for brightest navigators, 0-pixel pinpoint for faint stars!)
        u_mag = rng.random()
        if u_mag < 0.03:
            bright = rng.uniform(1.35, 2.2)
            radius = 1
        elif u_mag < 0.16:
            bright = rng.uniform(0.65, 1.25)
            radius = 1
        else:
            bright = rng.uniform(0.20, 0.55)
            radius = 0

        cr, cg, cb = rng.choice(star_colors)
        if radius == 0:
            idx = iy * w + ix
            buf_r[idx] += cr * bright
            buf_g[idx] += cg * bright
            buf_b[idx] += cb * bright
        else:
            for dy_p in range(-radius, radius + 1):
                py = iy + dy_p
                if py < 0 or py >= h:
                    continue
                for dx_p in range(-radius, radius + 1):
                    px = (ix + dx_p) % w
                    d2 = dx_p * dx_p + dy_p * dy_p
                    falloff = 1.0 if d2 == 0 else (0.35 if d2 == 1 else 0.12)
                    idx = py * w + px
                    buf_r[idx] += cr * bright * falloff
                    buf_g[idx] += cg * bright * falloff
                    buf_b[idx] += cb * bright * falloff

    # Convert to sRGB 8-bit RGBA rows
    rows = []
    for y in range(h):
        row = bytearray(w * 4)
        row_off = y * w
        for x in range(w):
            idx = row_off + x
            o = x * 4
            row[o] = int(max(0.0, min(1.0, buf_r[idx])) * 255.0)
            row[o + 1] = int(max(0.0, min(1.0, buf_g[idx])) * 255.0)
            row[o + 2] = int(max(0.0, min(1.0, buf_b[idx])) * 255.0)
            row[o + 3] = 255
        rows.append(bytes(row))

    out_path = os.path.join(OUT_DIR, "T_NightSky_Stars.png")
    write_png_rgba(out_path, w, h, rows)
    print(f"Wrote {out_path} ({os.path.getsize(out_path) / 1024:.1f} KB)")


if __name__ == "__main__":
    generate_night_sky(4096, 2048)
