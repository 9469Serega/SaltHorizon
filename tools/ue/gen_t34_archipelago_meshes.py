"""T34: Generate procedural OBJ meshes for distant archipelago landmark islands (Volcano, Atoll, Crags) and Lighthouse tower."""
import os
import math
import numpy as np

OUT_DIR = r"C:\SaltHorizon\Intermediate\T34_Archipelago"
os.makedirs(OUT_DIR, exist_ok=True)


def write_obj(path: str, verts: np.ndarray, uvs: np.ndarray, faces: np.ndarray):
    with open(path, "w", encoding="ascii") as f:
        f.write("# Salt Horizon T34 Procedural Archipelago Mesh (cm)\n")
        for x, y, z in verts:
            f.write(f"v {x:.2f} {y:.2f} {z:.2f}\n")
        for u, v in uvs:
            f.write(f"vt {u:.4f} {v:.4f}\n")
        for i0, i1, i2 in faces:
            a, b, c = i0 + 1, i1 + 1, i2 + 1
            f.write(f"f {a}/{a} {b}/{b} {c}/{c}\n")
    print(f"Saved {path} ({len(verts)} verts, {len(faces)} tris)")


def build_height_island(filename: str, radius_cm: float, grid_n: int, height_fn):
    xs = np.linspace(-radius_cm, radius_cm, grid_n, dtype=np.float32)
    ys = np.linspace(-radius_cm, radius_cm, grid_n, dtype=np.float32)
    xx, yy = np.meshgrid(xs, ys)
    zz = height_fn(xx, yy, radius_cm)

    # UE OBJ importer preserves raw (X, Y, Z) -> export Z-up directly so height is along +Z!
    verts = np.stack([xx.ravel(), yy.ravel(), zz.ravel()], axis=-1)
    u = ((xx / (2.0 * radius_cm)) + 0.5) * 6.0
    v = ((yy / (2.0 * radius_cm)) + 0.5) * 6.0
    uvs = np.stack([u.ravel(), v.ravel()], axis=-1)

    faces = []
    for j in range(grid_n - 1):
        for i in range(grid_n - 1):
            v00 = j * grid_n + i
            v10 = v00 + 1
            v01 = v00 + grid_n
            v11 = v01 + 1
            # Keep only quads where at least 1 vertex is above -1800 cm
            if max(zz[j, i], zz[j, i + 1], zz[j + 1, i], zz[j + 1, i + 1]) > -1800.0:
                faces.append((v00, v10, v11))
                faces.append((v00, v11, v01))
    write_obj(os.path.join(OUT_DIR, filename), verts, uvs, np.array(faces, dtype=np.int32))


def volcano_fn(x, y, rad):
    r = np.sqrt((x / rad) ** 2 + (y / (rad * 0.85)) ** 2)
    ang = np.arctan2(y, x)
    # Dramatic sculpted volcanic ridges radiating down from summit caldera
    ridges = (
        0.10 * np.sin(ang * 5.0 + 0.4)
        + 0.06 * np.sin(ang * 9.0 - 1.1)
        + 0.04 * np.cos(ang * 13.0 + r * 5.0)
    ) * np.clip(r * 1.4, 0.0, 1.0)
    rn = np.maximum(0.0, r + ridges * 0.65)
    # Steep volcanic cone (~175 m tall) with shallow summit crater dip
    cone = 17800.0 * np.exp(-((rn / 0.48) ** 1.55))
    crater = 3200.0 * np.exp(-((rn / 0.11) ** 2.4))
    # Secondary flanking shoulder ridge
    r2 = np.sqrt(((x - rad * 0.34) / (rad * 0.48)) ** 2 + ((y + rad * 0.14) / (rad * 0.42)) ** 2)
    shoulder = 7600.0 * np.exp(-((r2 / 0.60) ** 1.8))
    h = np.maximum(cone - crater, shoulder)
    # Submerge rim cleanly below ocean
    rim_drop = np.clip((r - 0.78) / 0.22, 0.0, 1.0) * 2600.0
    return h - 1100.0 - rim_drop


def atoll_fn(x, y, rad):
    # Gentle low tropical sandbar & palm hill (~26 m peak)
    r = np.sqrt((x / rad) ** 2 + (y / (rad * 0.68)) ** 2)
    ang = np.arctan2(y, x)
    wob = 0.12 * np.sin(ang * 3.0 + 0.7) + 0.07 * np.cos(ang * 5.0 - 0.5)
    rn = np.maximum(0.0, r + wob)
    h = 2850.0 * np.exp(-((rn / 0.56) ** 2.1))
    # Second low sand spit
    r2 = np.sqrt(((x + rad * 0.38) / (rad * 0.45)) ** 2 + ((y - rad * 0.18) / (rad * 0.32)) ** 2)
    h = np.maximum(h, 1450.0 * np.exp(-((r2 / 0.65) ** 2.0)))
    return h - 650.0


def crags_fn(x, y, rad):
    # Dramatic jagged coastal rocky headland (~88 m twin peaks)
    r1 = np.sqrt(((x + rad * 0.16) / (rad * 0.55)) ** 2 + ((y - rad * 0.08) / (rad * 0.46)) ** 2)
    r2 = np.sqrt(((x - rad * 0.28) / (rad * 0.44)) ** 2 + ((y + rad * 0.12) / (rad * 0.40)) ** 2)
    ang = np.arctan2(y, x)
    crag = 0.08 * np.sin(ang * 7.0 + r1 * 6.0) + 0.05 * np.cos(ang * 11.0 - r2 * 8.0)
    p1 = 9200.0 * np.exp(-(((np.maximum(0.0, r1 + crag)) / 0.52) ** 1.65))
    p2 = 6400.0 * np.exp(-(((np.maximum(0.0, r2 - crag)) / 0.48) ** 1.75))
    return np.maximum(p1, p2) - 950.0


def build_lighthouse(filename: str):
    """Tapered coastal stone lighthouse tower (24 m tall) with lantern gallery & dome (Y-up OBJ)."""
    verts = []
    uvs = []
    faces = []
    segs = 20

    # Profile rings: (height_cm, radius_cm, v_coord)
    profile = [
        (-200.0, 340.0, 0.00),
        (0.0, 320.0, 0.08),
        (1650.0, 210.0, 0.68),
        (1700.0, 265.0, 0.72),  # Gallery floor overhang
        (1790.0, 265.0, 0.76),  # Gallery parapet
        (1810.0, 185.0, 0.78),  # Lantern room base
        (2160.0, 185.0, 0.90),  # Lantern room top
        (2210.0, 225.0, 0.92),  # Roof eave
        (2420.0, 12.0, 1.00),   # Spire tip
    ]

    for ring_i, (h, rad, v) in enumerate(profile):
        for s in range(segs):
            ang = s * (2.0 * math.pi / segs)
            verts.append((math.cos(ang) * rad, math.sin(ang) * rad, h))
            uvs.append((s / float(segs), v))

    for r_i in range(len(profile) - 1):
        base0 = r_i * segs
        base1 = (r_i + 1) * segs
        for s in range(segs):
            sn = (s + 1) % segs
            a, b = base0 + s, base0 + sn
            c, d = base1 + sn, base1 + s
            faces.append((a, b, c))
            faces.append((a, c, d))

    write_obj(
        os.path.join(OUT_DIR, filename),
        np.array(verts, dtype=np.float32),
        np.array(uvs, dtype=np.float32),
        np.array(faces, dtype=np.int32),
    )


if __name__ == "__main__":
    build_height_island("SM_Distant_Volcano.obj", radius_cm=36000.0, grid_n=88, height_fn=volcano_fn)
    build_height_island("SM_Distant_Atoll.obj", radius_cm=22000.0, grid_n=68, height_fn=atoll_fn)
    build_height_island("SM_Distant_Crags.obj", radius_cm=26000.0, grid_n=76, height_fn=crags_fn)
    build_lighthouse("SM_Lighthouse_Silhouette.obj")
    print("ALL T34 ARCHIPELAGO MESHES GENERATED")
