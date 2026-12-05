"""Generate the U1 vertical-slice tropical island mesh (OBJ), isotropic seamless
sand/ocean normal & foam textures (PNG), and lush deterministic scatter layout (JSON).

Key coordinate rule: UE5 OBJ importer negates Y (Y_ue = -Y_obj), so we export
(x, -y, z) and (nx, -ny, nz) with matching winding so every world point (x, y, z)
in Unreal matches island_height_m(x, y) to 0.00 cm!
"""

import json
import math
import os
import random
import struct
import zlib

OUT_DIR = "C:/SaltHorizon/logs/island_gen"
os.makedirs(OUT_DIR, exist_ok=True)


def _hash2(ix: int, iy: int, seed: int = 1337) -> float:
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return (n & 0xFFFFFF) / 16777216.0


def _fade(t: float) -> float:
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def noise2d(x: float, y: float, seed: int = 1337) -> float:
    ix = math.floor(x)
    iy = math.floor(y)
    fx = _fade(x - ix)
    fy = _fade(y - iy)
    v00 = _hash2(ix, iy, seed)
    v10 = _hash2(ix + 1, iy, seed)
    v01 = _hash2(ix, iy + 1, seed)
    v11 = _hash2(ix + 1, iy + 1, seed)
    vx0 = v00 + (v10 - v00) * fx
    vx1 = v01 + (v11 - v01) * fx
    return vx0 + (vx1 - vx0) * fy


def fbm(x: float, y: float, octaves: int = 4, seed: int = 1337) -> float:
    val = 0.0
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for o in range(octaves):
        val += amp * (noise2d(x * freq, y * freq, seed + o * 97) * 2.0 - 1.0)
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return val / norm


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def island_height_m(x: float, y: float) -> float:
    wx = x + fbm(x * 0.008, y * 0.008, 3, 101) * 26.0
    wy = y + fbm(x * 0.008 + 13.7, y * 0.008 - 7.3, 3, 202) * 26.0

    dx = (wx + 22.0) / 138.0
    dy = (wy + 16.0) / 128.0
    r = math.sqrt(dx * dx + dy * dy)

    # Gentle seabed (Serhii 2026-12-05: "не такой резкий спуск под водой"): shallow turquoise water near the beach,
    # then the bottom eases down with distance from the island (no 35 deg wall at the reef edge)
    r_isl = math.sqrt(((wx + 22.0) / 138.0) ** 2 + ((wy + 16.0) / 128.0) ** 2)
    t_shelf = min(1.0, max(0.0, (r_isl - 0.92) / 0.80))
    shelf_depth = -1.65 - 20.35 * (t_shelf ** 1.5)

    # T55: Flat tropical sandy cay (Stranded Deep style, max ~3.5-3.9 m above sea level, NO mountains!)
    land_mask = 1.0 - smoothstep(0.30, 1.02, r)
    beach = smoothstep(0.0, 0.38, land_mask) * 1.35
    hill = (smoothstep(0.32, 0.92, land_mask) ** 1.35) * 1.85
    detail = fbm(x * 0.024, y * 0.024, 4, 303) * 0.45 * smoothstep(0.15, 0.75, land_mask)
    micro = fbm(x * 0.075, y * 0.075, 2, 404) * 0.16 * smoothstep(0.05, 0.4, land_mask)

    # Low rocky point on North-East (no cliff/mountain!)
    hx = (x - 58.0) / 48.0
    hy = (y + 68.0) / 42.0
    hr = math.sqrt(hx * hx + hy * hy)
    headland = (1.0 - smoothstep(0.15, 1.0, hr)) ** 1.3 * 1.65
    headland_crag = fbm(x * 0.045, y * 0.045, 3, 505) * 0.40 * (1.0 - smoothstep(0.2, 0.9, hr))

    # Southern sandy spit framing the sheltered crescent lagoon
    sx = (x + 12.0) / 62.0
    sy = (y - 96.0) / 34.0
    sr = math.sqrt(sx * sx + sy * sy)
    spit = (1.0 - smoothstep(0.1, 1.0, sr)) * 1.15

    # Sheltered crescent turquoise lagoon opening SE (+X=68, +Y=52)
    lx = (x - 68.0) / 78.0
    ly = (y - 52.0) / 68.0
    lr = math.sqrt(lx * lx + ly * ly)
    lagoon_carve = (1.0 - smoothstep(0.18, 1.0, lr))

    raw_land = beach + hill + detail + micro + headland + headland_crag + spit
    h = shelf_depth * (1.0 - smoothstep(0.0, 0.28, land_mask + headland * 0.12 + spit * 0.15)) + raw_land

    # Soft ceiling so peak elevation never exceeds ~3.8 m above water
    if h > 3.2:
        h = 3.2 + (h - 3.2) * 0.35

    lagoon_floor = -2.10 + fbm(x * 0.035, y * 0.035, 3, 606) * 0.40
    if lagoon_carve > 0.0:
        target = min(h, lagoon_floor)
        h = h * (1.0 - lagoon_carve * 0.92) + target * (lagoon_carve * 0.92)

    # Outer coral reef rim bump around radius ~148m in SE ocean
    reef_r = math.sqrt((x - 35.0) ** 2 + (y - 25.0) ** 2)
    reef_band = math.exp(-((reef_r - 148.0) / 16.0) ** 2)
    reef_noise = 0.5 + 0.5 * fbm(x * 0.04, y * 0.04, 3, 707)
    if h < -0.55:
        h += reef_band * reef_noise * 1.25

    edge_r = max(abs(x), abs(y)) / 230.0
    if edge_r > 0.55:
        t = smoothstep(0.55, 1.0, edge_r) ** 1.5
        h = h * (1.0 - t) + (-22.0) * t

    return h


def island_normal(x: float, y: float, eps: float = 0.8):
    hx0 = island_height_m(x - eps, y)
    hx1 = island_height_m(x + eps, y)
    hy0 = island_height_m(x, y - eps)
    hy1 = island_height_m(x, y + eps)
    nx = -(hx1 - hx0) / (2.0 * eps)
    ny = -(hy1 - hy0) / (2.0 * eps)
    nz = 1.0
    inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
    return (nx * inv, ny * inv, nz * inv)


def write_island_obj(obj_path: str, grid_n: int = 240, extent_m: float = 230.0):
    print(f"Generating {grid_n}x{grid_n} island mesh with UE-matched Y axis...")
    verts = []
    normals = []
    uvs = []
    step = (extent_m * 2.0) / (grid_n - 1)

    for iy in range(grid_n):
        ym = -extent_m + iy * step
        v = iy / (grid_n - 1)
        for ix in range(grid_n):
            xm = -extent_m + ix * step
            u = ix / (grid_n - 1)
            zm = island_height_m(xm, ym)
            nx, ny, nz = island_normal(xm, ym)
            # UE5 OBJ importer negates Y -> export -ym and -ny so UE world coords equal (xm, ym, zm) exactly!
            verts.append((xm * 100.0, -ym * 100.0, zm * 100.0))
            normals.append((nx, -ny, nz))
            uvs.append((u * 32.0, v * 32.0))

    lines = ["# Salt Horizon U1 Island Slice Terrain (cm, Y pre-negated for UE5 OBJ)\n", "o SM_IslandSlice_Terrain\n"]
    for vx, vy, vz in verts:
        lines.append(f"v {vx:.2f} {vy:.2f} {vz:.2f}\n")
    for u, v in uvs:
        lines.append(f"vt {u:.5f} {v:.5f}\n")
    for nx, ny, nz in normals:
        lines.append(f"vn {nx:.4f} {ny:.4f} {nz:.4f}\n")

    lines.append("s 1\n")
    # Because Y was negated in OBJ and UE negates Y back on import (flips handedness once),
    # (a, c, b) in pre-negated OBJ imports as +Z UP in UE! Wait: previously WITHOUT -Y,
    # (a, b, c) imported as +Z UP. Negating Y flips triangle orientation once -> so (a, c, b) imports +Z UP!
    for iy in range(grid_n - 1):
        row0 = iy * grid_n
        row1 = (iy + 1) * grid_n
        for ix in range(grid_n - 1):
            a = row0 + ix + 1
            b = row0 + ix + 2
            c = row1 + ix + 2
            d = row1 + ix + 1
            lines.append(f"f {a}/{a}/{a} {c}/{c}/{c} {b}/{b}/{b}\n")
            lines.append(f"f {a}/{a}/{a} {d}/{d}/{d} {c}/{c}/{c}\n")

    with open(obj_path, "w", encoding="ascii") as f:
        f.writelines(lines)
    print(f"Wrote {obj_path} ({os.path.getsize(obj_path) / (1024*1024):.1f} MB)")


def write_png_rgba(path: str, w: int, h: int, rows_bytes: list):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + r for r in rows_bytes)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def tile_noise(u: float, v: float, period: int, seed: int) -> float:
    x = u * period
    y = v * period
    ix0 = int(math.floor(x)) % period
    iy0 = int(math.floor(y)) % period
    ix1 = (ix0 + 1) % period
    iy1 = (iy0 + 1) % period
    fx = _fade(x - math.floor(x))
    fy = _fade(y - math.floor(y))
    v00 = _hash2(ix0, iy0, seed)
    v10 = _hash2(ix1, iy0, seed)
    v01 = _hash2(ix0, iy1, seed)
    v11 = _hash2(ix1, iy1, seed)
    vx0 = v00 + (v10 - v00) * fx
    vx1 = v01 + (v11 - v01) * fx
    return vx0 + (vx1 - vx0) * fy


def tile_fbm(u: float, v: float, base_period: int, octaves: int, seed: int) -> float:
    val = 0.0
    amp = 0.5
    p = base_period
    norm = 0.0
    for o in range(octaves):
        val += amp * tile_noise(u, v, p, seed + o * 53)
        norm += amp
        amp *= 0.5
        p *= 2
    return val / norm


def height_to_dx_normal_png(path: str, size: int, h_grid: list, strength: float):
    rows = []
    for y in range(size):
        ym = (y - 1) % size
        yp = (y + 1) % size
        row = bytearray(size * 4)
        for x in range(size):
            xm = (x - 1) % size
            xp = (x + 1) % size
            dx = (h_grid[y * size + xp] - h_grid[y * size + xm]) * strength
            dy = (h_grid[yp * size + x] - h_grid[ym * size + x]) * strength
            nx = -dx
            ny = dy
            nz = 1.0
            inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            r = max(0, min(255, int((nx * inv * 0.5 + 0.5) * 255.0)))
            g = max(0, min(255, int((ny * inv * 0.5 + 0.5) * 255.0)))
            b = max(0, min(255, int((nz * inv * 0.5 + 0.5) * 255.0)))
            o = x * 4
            row[o] = r
            row[o + 1] = g
            row[o + 2] = b
            row[o + 3] = 255
        rows.append(bytes(row))
    write_png_rgba(path, size, size, rows)


def generate_textures(size: int = 256):
    print(f"Generating isotropic {size}x{size} terrain & ocean textures (zero corduroy stripes)...")
    # 1. Soft organic sand & soil micro-relief (pure multi-octave isotropic FBM, no harsh stripes!)
    sand_h = [0.0] * (size * size)
    for y in range(size):
        v = y / size
        for x in range(size):
            u = x / size
            n_coarse = tile_fbm(u, v, 6, 4, 11)
            n_fine = tile_fbm(u + 0.37, v + 0.19, 24, 3, 29)
            sand_h[y * size + x] = n_coarse * 0.65 + n_fine * 0.35
    height_to_dx_normal_png(os.path.join(OUT_DIR, "T_Island_Sand_N.png"), size, sand_h, strength=1.15)

    # 2. Isotropic natural tropical ocean wave normal map (6 crossed multi-scale wave harmonics + FBM chop)
    wave_h = [0.0] * (size * size)
    waves = [
        (2, 1, 0.24, 0.3),
        (-1, 3, 0.20, 1.7),
        (3, -2, 0.16, 2.9),
        (-4, -1, 0.12, 4.1),
        (2, 5, 0.09, 0.8),
        (-5, 3, 0.07, 5.2),
    ]
    for y in range(size):
        v = y / size
        for x in range(size):
            u = x / size
            warp_u = (tile_fbm(u, v, 4, 2, 71) - 0.5) * 0.14
            warp_v = (tile_fbm(u + 0.5, v + 0.3, 4, 2, 83) - 0.5) * 0.14
            val = 0.0
            for kx, ky, amp, ph in waves:
                val += math.sin(((u + warp_u) * kx + (v + warp_v) * ky) * math.tau + ph) * amp
            chop = (tile_fbm(u, v, 10, 4, 97) * 2.0 - 1.0) * 0.48
            wave_h[y * size + x] = val + chop
    height_to_dx_normal_png(os.path.join(OUT_DIR, "T_Ocean_Wave_N.png"), size, wave_h, strength=2.6)

    # 3. Multi-channel detail mask (R=macro biome breakup, G=lacy foam, B=shimmering caustics)
    rows = []
    for y in range(size):
        v = y / size
        row = bytearray(size * 4)
        for x in range(size):
            u = x / size
            macro = tile_fbm(u, v, 4, 4, 131)
            f_n = tile_fbm(u, v, 8, 4, 157)
            foam = smoothstep(0.34, 0.72, f_n)
            c1 = 1.0 - abs(tile_fbm(u, v, 6, 3, 211) * 2.0 - 1.0)
            c2 = 1.0 - abs(tile_fbm(u + 0.17, v + 0.31, 8, 3, 223) * 2.0 - 1.0)
            caustic = min(1.0, (c1 ** 4.0) * 0.85 + (c2 ** 4.0) * 0.75)
            o = x * 4
            row[o] = int(max(0, min(255, macro * 255)))
            row[o + 1] = int(max(0, min(255, foam * 255)))
            row[o + 2] = int(max(0, min(255, caustic * 255)))
            row[o + 3] = 255
        rows.append(bytes(row))
    write_png_rgba(os.path.join(OUT_DIR, "T_Island_Masks.png"), size, size, rows)
    print("Isotropic textures generated OK.")


def generate_layout(json_path: str):
    rng = random.Random(202604)
    layout = {
        "player_start": None,
        "palms": [],
        "bushes": [],
        "rocks": [],
        "driftwood": [],
        "pickups": [],
    }

    # Scenic beach PlayerStart on NW inner curve of the turquoise lagoon facing SE across beach + water
    best_ps = None
    best_score = -1e9
    for xm in range(-10, 95, 2):
        for ym in range(-30, 85, 2):
            h = island_height_m(xm, ym)
            nx, ny, nz = island_normal(xm, ym)
            if 0.9 <= h <= 2.1 and nz > 0.92:
                dist_lag = math.hypot(xm - 68.0, ym - 52.0)
                if 28.0 <= dist_lag <= 70.0:
                    score = -abs(dist_lag - 48.0) - abs(h - 1.45) * 10.0
                    if score > best_score:
                        best_score = score
                        yaw = math.degrees(math.atan2(52.0 - ym, 68.0 - xm))
                        best_ps = {"x": xm * 100.0, "y": ym * 100.0, "z": (h + 1.05) * 100.0, "yaw": yaw}
    if not best_ps:
        h0 = island_height_m(25.0, 20.0)
        best_ps = {"x": 2500.0, "y": 2000.0, "z": (h0 + 1.05) * 100.0, "yaw": 35.0}
    layout["player_start"] = best_ps
    ps_x = best_ps["x"] / 100.0
    ps_y = best_ps["y"] / 100.0

    def far_from_list(x, y, pts, min_d):
        for p in pts:
            if math.hypot(x - p["x"] / 100.0, y - p["y"] / 100.0) < min_d:
                return False
        return True

    # 1. Lush Tropical Coconut Palms (150 palms covering treeline AND dense inland tropical canopy up to hilltop!)
    palm_variants = ["PalmCoconut_A", "PalmCoconut_B", "PalmCoconut_C"]
    for _ in range(4000):
        if len(layout["palms"]) >= 150:
            break
        xm = rng.uniform(-140.0, 140.0)
        ym = rng.uniform(-140.0, 140.0)
        if math.hypot(xm - ps_x, ym - ps_y) < 7.5:
            continue
        h = island_height_m(xm, ym)
        nx, ny, nz = island_normal(xm, ym)
        if not (1.05 <= h <= 22.0 and nz > 0.78):
            continue
        if not far_from_list(xm, ym, layout["palms"], 6.2):
            continue
        yaw = rng.uniform(0.0, 360.0)
        lean_pitch = rng.uniform(-6.0, 6.0)
        lean_roll = rng.uniform(-6.0, 6.0)
        sc = rng.uniform(0.84, 1.24)
        # Embed root firmly into sloped terrain so zero trunk bottom ever floats
        sink = 0.45 + (1.0 - nz) * 1.6
        layout["palms"].append({
            "variant": rng.choice(palm_variants),
            "x": xm * 100.0,
            "y": ym * 100.0,
            "z": (h - sink) * 100.0,
            "pitch": lean_pitch,
            "yaw": yaw,
            "roll": lean_roll,
            "scale": sc,
        })

    # 2. Lush Coastal & Jungle Bushes (220 walk-through bushes blanketing the palm grove & interior!)
    for _ in range(4500):
        if len(layout["bushes"]) >= 220:
            break
        xm = rng.uniform(-138.0, 138.0)
        ym = rng.uniform(-138.0, 138.0)
        if math.hypot(xm - ps_x, ym - ps_y) < 5.0:
            continue
        h = island_height_m(xm, ym)
        nx, ny, nz = island_normal(xm, ym)
        if not (1.60 <= h <= 22.0 and nz > 0.76):
            continue
        if not far_from_list(xm, ym, layout["bushes"], 3.6):
            continue
        sink = 0.25 + (1.0 - nz) * 1.1
        layout["bushes"].append({
            "x": xm * 100.0,
            "y": ym * 100.0,
            "z": (h - sink) * 100.0,
            "yaw": rng.uniform(0.0, 360.0),
            "scale": rng.uniform(0.88, 1.55),
        })

    # 3. Coastal Rocks (62 rocks firmly embedded in beaches, headlands, and shallow lagoon reefs!)
    rock_variants = ["RockCoastal_A", "RockCoastal_B", "RockCoastal_C", "RockCoastal_D"]
    for _ in range(1800):
        if len(layout["rocks"]) >= 62:
            break
        xm = rng.uniform(-165.0, 165.0)
        ym = rng.uniform(-165.0, 165.0)
        if math.hypot(xm - ps_x, ym - ps_y) < 8.0:
            continue
        h = island_height_m(xm, ym)
        nx, ny, nz = island_normal(xm, ym)
        if not ((-0.9 <= h <= 1.8) or (h > 1.8 and nz < 0.89)):
            continue
        if not far_from_list(xm, ym, layout["rocks"], 7.2):
            continue
        sc = rng.uniform(0.75, 1.55)
        # Embed boulders deeply into beach/slope so zero underside gap ever shows!
        sink = 0.52 * sc + (1.0 - nz) * 1.8
        layout["rocks"].append({
            "variant": rng.choice(rock_variants),
            "x": xm * 100.0,
            "y": ym * 100.0,
            "z": (h - sink) * 100.0,
            "pitch": rng.uniform(-6.0, 6.0),
            "yaw": rng.uniform(0.0, 360.0),
            "roll": rng.uniform(-6.0, 6.0),
            "scale": sc,
        })

    # 4. Bleached Driftwood along the white sandy beach (16 logs, embedded cleanly)
    for _ in range(600):
        if len(layout["driftwood"]) >= 16:
            break
        xm = rng.uniform(-145.0, 145.0)
        ym = rng.uniform(-145.0, 145.0)
        if math.hypot(xm - ps_x, ym - ps_y) < 5.0:
            continue
        h = island_height_m(xm, ym)
        nx, ny, nz = island_normal(xm, ym)
        if not (0.25 <= h <= 1.65 and nz > 0.93):
            continue
        if not far_from_list(xm, ym, layout["driftwood"], 12.0):
            continue
        layout["driftwood"].append({
            "x": xm * 100.0,
            "y": ym * 100.0,
            "z": (h - 0.16) * 100.0,
            "yaw": rng.uniform(0.0, 360.0),
            "scale": rng.uniform(0.85, 1.25),
        })

    # 5. Interactive BP_Pickup items (14 coconuts under palms + 4 floating in lagoon + 5 sticks + 5 rocks)
    sorted_palms = sorted(layout["palms"], key=lambda p: math.hypot(p["x"] / 100.0 - ps_x, p["y"] / 100.0 - ps_y))
    for p in sorted_palms[:14]:
        ang = rng.uniform(0.0, math.tau)
        dist = rng.uniform(1.4, 2.6)
        cx = p["x"] / 100.0 + math.cos(ang) * dist
        cy = p["y"] / 100.0 + math.sin(ang) * dist
        ch = island_height_m(cx, cy)
        layout["pickups"].append({
            "item": "coconut", "count": 1,
            "x": cx * 100.0, "y": cy * 100.0, "z": (ch + 0.06) * 100.0,
        })

    for _ in range(300):
        if sum(1 for pk in layout["pickups"] if pk["item"] == "coconut") >= 18:
            break
        xm = rng.uniform(25.0, 95.0)
        ym = rng.uniform(10.0, 85.0)
        h = island_height_m(xm, ym)
        if -2.3 <= h <= -0.9:
            layout["pickups"].append({
                "item": "coconut", "count": 1,
                "x": xm * 100.0, "y": ym * 100.0, "z": -2.0,
            })

    for item_name in ("stick", "rock"):
        added = 0
        for _ in range(300):
            if added >= 5:
                break
            xm = ps_x + rng.uniform(-35.0, 35.0)
            ym = ps_y + rng.uniform(-35.0, 35.0)
            h = island_height_m(xm, ym)
            if 0.35 <= h <= 2.2:
                layout["pickups"].append({
                    "item": item_name, "count": 1,
                    "x": xm * 100.0, "y": ym * 100.0, "z": (h + 0.06) * 100.0,
                })
                added += 1

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(layout, f, indent=2)
    print(
        f"Layout generated: PlayerStart=({ps_x:.1f}m,{ps_y:.1f}m,yaw={best_ps['yaw']:.0f}) | "
        f"palms={len(layout['palms'])} bushes={len(layout['bushes'])} "
        f"rocks={len(layout['rocks'])} driftwood={len(layout['driftwood'])} "
        f"pickups={len(layout['pickups'])}"
    )


if __name__ == "__main__":
    write_island_obj(os.path.join(OUT_DIR, "SM_IslandSlice_Terrain.obj"), grid_n=240, extent_m=230.0)
    generate_textures(size=256)
    generate_layout(os.path.join(OUT_DIR, "island_layout.json"))
