"""Generate crisp procedural 'dark wood & sailcloth' UI kit + tropical survival icons for T15 UMG HUD."""
import math
import os
import struct
import zlib

OUT_DIR = "C:/SaltHorizon/logs/ui_gen"
os.makedirs(OUT_DIR, exist_ok=True)


def write_png_rgba(path: str, w: int, h: int, pixels):
    """pixels: list of length w*h of (r,g,b,a) floats in 0..1."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    rows = []
    for y in range(h):
        row = bytearray(w * 4)
        base = y * w
        for x in range(w):
            r, g, b, a = pixels[base + x]
            o = x * 4
            row[o] = int(max(0.0, min(1.0, r)) * 255.0)
            row[o + 1] = int(max(0.0, min(1.0, g)) * 255.0)
            row[o + 2] = int(max(0.0, min(1.0, b)) * 255.0)
            row[o + 3] = int(max(0.0, min(1.0, a)) * 255.0)
        rows.append(bytes(row))
    raw = b"".join(b"\x00" + r for r in rows)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw, 6)))
        f.write(chunk(b"IEND", b""))


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / max(1e-6, e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def sdf_rounded_box(px: float, py: float, bx: float, by: float, r: float) -> float:
    qx = abs(px) - bx + r
    qy = abs(py) - by + r
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r


def gen_panel(path: str, w: int, h: int, bg_col, border_col, radius: float, border_w: float, wood_grain: bool = True):
    pix = []
    hx, hy = w * 0.5, h * 0.5
    for y in range(h):
        py = y + 0.5 - hy
        for x in range(w):
            px = x + 0.5 - hx
            d = sdf_rounded_box(px, py, hx - 2.0, hy - 2.0, radius)
            a_outer = 1.0 - smoothstep(-1.0, 1.0, d)
            if a_outer <= 0.001:
                pix.append((0.0, 0.0, 0.0, 0.0))
                continue
            # Border vs interior
            b_mask = smoothstep(-border_w - 1.0, -border_w + 0.5, d)
            # Subtle dark tropical wood / sailcloth weave texture
            grain = 0.0
            if wood_grain:
                grain = 0.028 * math.sin(y * 0.45 + 1.8 * math.sin(x * 0.05)) + 0.014 * math.sin(x * 0.7) * math.cos(y * 0.7)
            else:
                grain = 0.018 * math.sin(x * 0.9) * math.sin(y * 0.9)
            # Subtle top-to-bottom lighting gradient
            grad = 0.04 * (1.0 - y / max(1, h - 1)) - 0.02
            ir = bg_col[0] + grain + grad
            ig = bg_col[1] + grain * 0.85 + grad
            ib = bg_col[2] + grain * 0.65 + grad
            ia = bg_col[3]
            r = ir * (1.0 - b_mask) + border_col[0] * b_mask
            g = ig * (1.0 - b_mask) + border_col[1] * b_mask
            b = ib * (1.0 - b_mask) + border_col[2] * b_mask
            a = (ia * (1.0 - b_mask) + border_col[3] * b_mask) * a_outer
            pix.append((r, g, b, a))
    write_png_rgba(path, w, h, pix)


def gen_icon(path: str, size: int, shape_fn, fill_col):
    pix = []
    for y in range(size):
        ny = (y + 0.5) / size * 2.0 - 1.0  # -1..1 (top=-1, bottom=+1)
        for x in range(size):
            nx = (x + 0.5) / size * 2.0 - 1.0
            d = shape_fn(nx, ny)
            d_sh = shape_fn(nx - 0.05, ny - 0.06)
            a_fg = 1.0 - smoothstep(-0.04, 0.04, d)
            a_sh = (1.0 - smoothstep(-0.08, 0.10, d_sh)) * 0.45
            # Slight specular highlight near top-left
            hl = max(0.0, 0.22 * (1.0 - math.hypot(nx + 0.25, ny + 0.30)))
            fr = min(1.0, fill_col[0] + hl)
            fg = min(1.0, fill_col[1] + hl)
            fb = min(1.0, fill_col[2] + hl)
            out_a = a_fg + a_sh * (1.0 - a_fg)
            if out_a <= 1e-4:
                pix.append((0.0, 0.0, 0.0, 0.0))
            else:
                r = (fr * a_fg) / out_a
                g = (fg * a_fg) / out_a
                b = (fb * a_fg) / out_a
                pix.append((r, g, b, out_a))
    write_png_rgba(path, size, size, pix)


def sdf_heart(x, y):
    # Centered heart (y down)
    y = -y - 0.15
    x = abs(x)
    if x + y > 0.72:
        return math.hypot(x - 0.25, y - 0.48) - 0.38
    d1 = math.hypot(x, y - 0.62)
    t = max(0.0, (x + y) * 0.5)
    d2 = math.hypot(x - t, y - t)
    s = 1.0 if (x - y) > 0.0 else -1.0
    # Smooth simple analytic heart approximation
    px, py = x * 1.15, (y + 0.18) * 1.15
    a = px * px + py * py - 0.48
    return (a * a * a - px * px * py * py * py) * 1.4


def sdf_droplet(x, y):
    # Teardrop pointing up (y=-0.72 tip, round bottom at y=+0.22)
    c = math.hypot(x, y - 0.22) - 0.46
    # Tapered top cone
    if y < 0.22:
        t = max(0.0, min(1.0, (0.22 - y) / 0.96))
        w_at_y = 0.46 * ((1.0 - t) ** 0.85)
        d_top = abs(x) - w_at_y
        if y < -0.74:
            return math.hypot(x, y + 0.74)
        return min(c, max(d_top, -0.74 - y))
    return c


def sdf_food_fish(x, y):
    # Tropical fish silhouette (facing right)
    bx = (x - 0.10) / 0.62
    by = y / 0.34
    body = (math.hypot(bx, by) - 1.0) * 0.35
    # Tail triangle on left (-0.75..-0.40)
    tail_x = max(-0.78 - x, x + 0.32)
    t = max(0.0, min(1.0, (-0.32 - x) / 0.46))
    tail_y = abs(y) - (0.08 + 0.36 * t)
    tail = max(tail_x, tail_y)
    return min(body, tail)


def sdf_bubbles(x, y):
    b1 = math.hypot(x + 0.22, y - 0.22) - 0.34
    b2 = math.hypot(x - 0.28, y + 0.08) - 0.24
    b3 = math.hypot(x + 0.06, y + 0.44) - 0.17
    return min(b1, b2, b3)


def sdf_bolt(x, y):
    # Crisp energy lightning bolt (2 triangles)
    # Upper wedge: (-0.15,-0.75) -> (0.35,-0.75) -> (-0.25,0.05) -> (0.12,0.05)
    d1 = max(abs(x - (-0.05 - y * 0.32)) - (0.20 + (y + 0.75) * 0.10), max(-0.75 - y, y - 0.06))
    d2 = max(abs(x - (0.12 - y * 0.38)) - (0.22 - (y - 0.0) * 0.24), max(-0.04 - y, y - 0.78))
    return min(d1, d2)


def sdf_poison(x, y):
    # Bio-hazard / skull drop
    head = math.hypot(x, y + 0.16) - 0.46
    jaw = sdf_rounded_box(x, y - 0.32, 0.26, 0.22, 0.08)
    skull = min(head, jaw)
    eye_l = math.hypot(x + 0.17, y + 0.10) - 0.11
    eye_r = math.hypot(x - 0.17, y + 0.10) - 0.11
    return max(skull, -min(eye_l, eye_r))


def sdf_crosshair(x, y):
    r = math.hypot(x, y)
    dot = r - 0.13
    ring = abs(r - 0.54) - 0.055
    return min(dot, ring)


def main():
    print("Generating UI kit & tropical icons...")
    # 1. Dark weathered tropical wood & sailcloth panels
    gen_panel(
        os.path.join(OUT_DIR, "T_UI_PanelWood.png"), 256, 256,
        bg_col=(0.075, 0.058, 0.044, 0.84),
        border_col=(0.46, 0.36, 0.22, 0.92),
        radius=16.0, border_w=4.5, wood_grain=True,
    )
    gen_panel(
        os.path.join(OUT_DIR, "T_UI_SlotBg.png"), 128, 128,
        bg_col=(0.09, 0.075, 0.058, 0.80),
        border_col=(0.38, 0.31, 0.21, 0.85),
        radius=12.0, border_w=3.5, wood_grain=False,
    )
    gen_panel(
        os.path.join(OUT_DIR, "T_UI_SlotSelected.png"), 128, 128,
        bg_col=(0.18, 0.14, 0.08, 0.90),
        border_col=(0.95, 0.78, 0.34, 1.00),
        radius=12.0, border_w=5.5, wood_grain=False,
    )
    gen_panel(
        os.path.join(OUT_DIR, "T_UI_PromptPill.png"), 256, 64,
        bg_col=(0.06, 0.05, 0.038, 0.86),
        border_col=(0.76, 0.64, 0.42, 0.95),
        radius=18.0, border_w=3.0, wood_grain=False,
    )

    # 2. Survival icons (128x128 crisp alpha)
    gen_icon(os.path.join(OUT_DIR, "T_Icon_Health.png"), 128, sdf_heart, (0.92, 0.26, 0.26))
    gen_icon(os.path.join(OUT_DIR, "T_Icon_Food.png"), 128, sdf_food_fish, (0.95, 0.66, 0.22))
    gen_icon(os.path.join(OUT_DIR, "T_Icon_Water.png"), 128, sdf_droplet, (0.22, 0.78, 0.96))
    gen_icon(os.path.join(OUT_DIR, "T_Icon_Air.png"), 128, sdf_bubbles, (0.55, 0.94, 1.00))
    gen_icon(os.path.join(OUT_DIR, "T_Icon_Energy.png"), 128, sdf_bolt, (0.96, 0.84, 0.28))
    gen_icon(os.path.join(OUT_DIR, "T_Icon_Poison.png"), 128, sdf_poison, (0.42, 0.92, 0.32))
    gen_icon(os.path.join(OUT_DIR, "T_Icon_Crosshair.png"), 64, sdf_crosshair, (0.98, 0.96, 0.90))
    print("UI kit generated OK (11 textures).")


if __name__ == "__main__":
    main()
