"""Salt Horizon T74: more reef life (word of Serhii: "add more plants under water, like corals").

    python tools/blender/ue/reef_more.py [--out SourceArt/Models] [--tex 2048] [names...]

Same pipeline as reef_real.py (T24): real geometry (Nanite), colour in a vertex attribute, baked with AO into
BC / N / ORM by ue_export. New species, all Caribbean / Indo-Pacific shallow reef:
  Coral_Elkhorn_A    Acropora palmata: flattened antler blades spreading outward, ~1.1 m
  Coral_Pillar_A     Dendrogyra cylindrus: upright fuzzy pillars from one base, ~0.8 m
  Coral_Boulder_A    Orbicella: lobed boulder with star-shaped corallite cups, ~1.2 m
  Coral_Mushroom_A   Fungia: free disc lying on sand, radial septa, ~20 cm
  Coral_Leather_A    Sarcophyton: toadstool leather coral, wavy cap, ~45 cm
  SeaRod_A           Plexaura sea rods: candelabra of fuzzy purple-brown rods, ~70 cm (no collision)
  Sponge_Tube_A      tube sponge cluster, violet, open thick-rimmed tubes, ~55 cm
  Anemone_A          Heteractis magnifica: bulging column and ~150 waving tentacles, ~40 cm (no collision)
  Seagrass_A         turtle grass (Thalassia) patch 1.4 x 1.4 m, ~120 shoots (foliage, two-sided)
  Halimeda_A         calcified green algae: branching chains of kidney-shaped segments, ~25 cm
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from hero_lib import MeshBuilder, reset_scene, tube  # noqa: E402
from reef_real import (apply_mod, corallite_displace, grow, keep_largest, laplacian_smooth, mix,  # noqa: E402
                       normals_of, set_colors, set_scalar, set_verts, skeleton_mesh, smart_uv, smooth,
                       value_noise3, vcol_material, verts_of)
from ue_export import export_asset  # noqa: E402


def unit(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) + 1e-12)


def finish(o, name, colour_name, out, tex, notes, collision="hull", ao=0.06, uv="keep", micro=0.0003, micro_scale=1600,
           two_sided=False, foliage=False, material="M_Prop", decimate=None):
    if decimate:
        apply_mod(o, "DECIMATE", ratio=decimate)
    o.data.materials.clear()
    o.data.materials.append(vcol_material(colour_name, micro=micro, micro_scale=micro_scale))
    for pg in o.data.polygons:
        pg.use_smooth = True
    return export_asset(name, "Reef", out_root=out, tex=tex, collision=collision, material=material, nanite=True,
                        ao_distance=ao, uv=uv, two_sided=two_sided, foliage=foliage, notes=notes)


def join_all(name):
    objs = [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for ob in objs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = name
    # joined data lives in the first object's local frame: bake its transform so coordinates are world metres
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return o


def skeleton_points(branches, step=0.004):
    P, R = [], []
    for pts, rad in branches:
        for i in range(len(pts) - 1):
            n = max(1, int(np.linalg.norm(pts[i + 1] - pts[i]) / step))
            for s in np.linspace(0, 1, n, endpoint=False):
                P.append(pts[i] * (1 - s) + pts[i + 1] * s)
                R.append(rad[i] * (1 - s) + rad[i + 1] * s)
    return np.array(P), np.array(R)


# ---------------------------------------------------------------- elkhorn
def build_elkhorn(out, tex):
    reset_scene()
    rng = np.random.default_rng(301)
    roots = []
    for k in range(6):
        a = k / 6 * math.tau + rng.normal(0, 0.3)
        d = np.array([math.cos(a), math.sin(a), rng.uniform(0.35, 0.7)])
        roots.append(((math.cos(a) * 0.03, math.sin(a) * 0.03, 0.06), d, rng.uniform(0.45, 0.62)))

    def rad(depth, s):
        return (0.042 - 0.006 * min(depth, 3)) * (1.0 - 0.2 * s)

    branches, tips = grow(301, roots, step=0.022, max_len=0.6, branch_p=0.08, branch_ang=30, up_bias=0.06,
                          out_bias=0.05, wobble=0.08, radius_fn=rad, min_z=0.03, max_tips=40)
    trunk = np.linspace([0, 0, 0], [0, 0, 0.09], 6)
    branches.append((trunk, np.linspace(0.07, 0.05, 6)))
    o = skeleton_mesh(branches, tips, [rad(2, 1.0)] * len(tips), sides=16)
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.006, adaptivity=0.0)
    keep_largest(o)
    # flatten into blades: squash across the local "up" of each branch, widen sideways
    P, R = skeleton_points(branches)
    v = verts_of(o)
    _, idx = cKDTree(P).query(v)
    c = P[idx]
    off = v - c
    hor = np.linalg.norm(c[:, :2], axis=1)
    flat = smooth(0.06, 0.16, hor)[:, None]
    off = off * (1 - flat * np.array([0, 0, 0.55])) + flat * off * np.array([1.3, 1.3, 0])
    v = c + off
    v[:, 2] += 0.05 * smooth(0.1, 0.5, hor) * (hor / 0.5)   # blades curl up toward the tips
    set_verts(o, v)
    laplacian_smooth(o, 4, 0.5)
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.003, adaptivity=0.0)
    laplacian_smooth(o, 2, 0.5)
    smart_uv(o, 55)
    disp, rim = corallite_displace(o, spacing=0.0055, height=0.0018, radius=0.0028, seed=302)
    v = verts_of(o)
    nrm = normals_of(o)
    up = smooth(-0.2, 0.6, nrm[:, 2])
    tip_pts = np.array([t[0] for t in tips])
    td, _ = cKDTree(tip_pts).query(v)
    n1 = value_noise3(v, 9, 303)
    n2 = value_noise3(v, 70, 304)
    col = mix((0.70, 0.52, 0.30), (0.78, 0.60, 0.36), 0.5 + 0.5 * n1)          # mustard brown
    col = mix(col, (0.58, 0.44, 0.27), (1 - up) * 0.5)                        # undersides darker
    col = mix(col, (0.92, 0.88, 0.76), smooth(0.05, 0.01, td))               # pale growing edges
    col = mix(col, col * 1.15, rim * 0.5)
    col = mix(col, mix((0.40, 0.42, 0.34), (0.52, 0.50, 0.42), 0.5 + 0.5 * n2), smooth(0.10, 0.02, v[:, 2]) * 0.9)
    col = col * (1 + 0.06 * n2[:, None])
    set_colors(o, col)
    set_scalar(o, np.clip(0.74 - 0.1 * rim + 0.05 * n2, 0.3, 1), "Rough")
    return finish(o, "Coral_Elkhorn_A", "coral_elkhorn", out, tex, decimate=0.5, ao=0.10,
                  notes="Лосерогий коралл (Acropora palmata) ~1,1 м: плоские лопасти-рога расходятся от одной ножки, "
                        "светлые растущие края, тёмная нижняя сторона, кораллиты в геометрии (Nanite). Мелководье 0,5–4 м.")


# ---------------------------------------------------------------- pillar coral
def build_pillar(out, tex):
    reset_scene()
    rng = np.random.default_rng(311)
    mb = MeshBuilder()
    branches, tips = [], []
    for k in range(9):
        a = rng.uniform(0, math.tau)
        r0 = rng.uniform(0.0, 0.16)
        H = rng.uniform(0.35, 0.82) * (1 - 0.5 * r0 / 0.16)
        base = np.array([math.cos(a) * r0, math.sin(a) * r0, 0.0])
        lean = np.array([math.cos(a), math.sin(a), 0]) * rng.uniform(0.0, 0.08)
        s = np.linspace(0, 1, 14)
        pts = base[None] + np.outer(s, lean) + np.outer(s * H, [0, 0, 1])
        r = rng.uniform(0.045, 0.065)
        branches.append((pts, np.full(len(s), r) * (1 + 0.25 * (1 - s) ** 3)))
        tips.append((pts[-1], np.array([0, 0, 1.0])))
    o = skeleton_mesh(branches, tips, [b[1][-1] for b in branches], sides=20)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.2, location=(0, 0, 0.0))
    bpy.context.active_object.scale = (1.1, 1.0, 0.35)
    o = join_all("pillar")
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.005, adaptivity=0.0)
    keep_largest(o)
    v = verts_of(o)
    v[:, 2] = np.maximum(v[:, 2], -0.005)
    set_verts(o, v)
    laplacian_smooth(o, 5, 0.5)
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.0028, adaptivity=0.0)
    smart_uv(o, 55)
    v = verts_of(o)
    nrm = normals_of(o)
    # extended polyps: dense soft fuzz (many tiny bumps), shorter near the base
    fz = value_noise3(v, 260, 312, octaves=2)
    fz2 = value_noise3(v, 90, 313, octaves=2)
    fuzz = np.clip(0.5 + 0.5 * fz, 0, 1) ** 1.5 * smooth(0.0, 0.12, v[:, 2])
    set_verts(o, v + nrm * (fuzz * 0.0032 + fz2 * 0.0012)[:, None])
    v = verts_of(o)
    n1 = value_noise3(v, 8, 314)
    col = mix((0.62, 0.52, 0.34), (0.72, 0.62, 0.40), 0.5 + 0.5 * n1)
    col = mix(col, (0.86, 0.80, 0.62), fuzz * 0.45)                          # polyp tips pale
    col = mix(col, (0.45, 0.40, 0.30), (1 - fuzz) * 0.35)
    col = mix(col, (0.42, 0.42, 0.34), smooth(0.08, 0.0, v[:, 2]) * 0.8)
    set_colors(o, col)
    set_scalar(o, np.clip(0.82 - 0.1 * fuzz, 0.3, 1), "Rough")
    return finish(o, "Coral_Pillar_A", "coral_pillar", out, tex, decimate=0.45, ao=0.12, micro_scale=2400,
                  notes="Колонновидный коралл (Dendrogyra) ~0,8 м: 9 вертикальных колонн из общего основания, "
                        "пушистые вытянутые полипы (геометрия). Ставить по одному на рифе.")


# ---------------------------------------------------------------- boulder star coral
def build_boulder(out, tex):
    reset_scene()
    rng = np.random.default_rng(321)
    for k in range(16):
        a = rng.uniform(0, math.tau)
        r = rng.uniform(0, 0.42)
        z = 0.12 + rng.uniform(0, 0.35) * (1 - r / 0.5)
        rad = rng.uniform(0.16, 0.28)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=rad,
                                             location=(math.cos(a) * r, math.sin(a) * r * 0.85, z))
    o = join_all("boulder")
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.012, adaptivity=0.0)
    laplacian_smooth(o, 8, 0.6)
    v = verts_of(o)
    v[:, 2] = np.maximum(v[:, 2] - 0.05, 0.0)
    set_verts(o, v)
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.004, adaptivity=0.0)
    laplacian_smooth(o, 3, 0.5)
    keep_largest(o)
    smart_uv(o, 60)
    v = verts_of(o)
    nrm = normals_of(o)
    lump = value_noise3(v, 7, 322)
    set_verts(o, v + nrm * (lump * 0.02)[:, None])
    disp, rim = corallite_displace(o, spacing=0.0075, height=0.0028, radius=0.0042, seed=323,
                                   mask=smooth(0.01, 0.06, v[:, 2]))
    v = verts_of(o)
    nrm = normals_of(o)
    n1 = value_noise3(v, 5, 324)
    n2 = value_noise3(v, 60, 325)
    top = smooth(0.2, 0.9, nrm[:, 2])
    col = mix((0.47, 0.44, 0.28), (0.58, 0.52, 0.32), 0.5 + 0.5 * n1)          # olive-brown
    col = mix(col, (0.38, 0.48, 0.34), smooth(0.2, 0.8, n1) * 0.4)           # greenish patches
    col = mix(col, (0.78, 0.74, 0.58), rim * 0.55)                          # pale star rims
    col = mix(col, col * 0.6, smooth(0.2, 0.7, -disp) * 0.5)
    col = mix(col, (0.36, 0.38, 0.30), smooth(0.08, 0.0, v[:, 2]) * 0.8)
    col = mix(col, (0.34, 0.40, 0.24), (1 - top) * smooth(0.3, 0.8, n2) * 0.5)  # algae turf in shade
    set_colors(o, col)
    set_scalar(o, np.clip(0.76 - 0.1 * rim + 0.05 * n2, 0.3, 1), "Rough")
    return finish(o, "Coral_Boulder_A", "coral_boulder", out, tex, decimate=0.5, ao=0.15,
                  notes="Звёздчатый коралл-валун (Orbicella) ~1,2 м: бугристые доли, кораллиты-звёздочки в геометрии, "
                        "водорослевый налёт в тени. Опора рифа, хорошо смотрится полузасыпанным в песок.")


# ---------------------------------------------------------------- mushroom coral
def build_mushroom(out, tex):
    reset_scene()
    rng = np.random.default_rng(331)
    R1, R2 = 0.105, 0.075
    nr, na = 64, 400
    mb = MeshBuilder()
    rr = np.linspace(0, 1, nr)
    aa = np.linspace(0, math.tau, na + 1)
    S = 64                                                     # septa count (major)
    pts = np.zeros((nr, na + 1, 3))
    uvs = np.zeros((nr, na + 1, 2))
    jit = rng.normal(0, 0.15, S * 2)
    for i, r in enumerate(rr):
        for k, a in enumerate(aa):
            ak = a if k < na else 0.0
            x, y = math.cos(ak) * R1 * r, math.sin(ak) * R2 * r
            dome = 0.032 * (1 - r ** 2.2)
            sp = (ak / math.tau * S * 2 + jit[int(ak / math.tau * S * 2) % (S * 2)]) % 2.0
            major = abs(sp - 1.0) < 0.5
            sept = math.cos(sp * math.pi) ** 2
            teeth = 0.5 + 0.5 * math.sin(r * 160 + k * 0.3)
            h = (0.0030 if major else 0.0017) * sept * (0.75 + 0.25 * teeth) * smooth(0.05, 0.2, r) * smooth(1.0, 0.9, r)
            slit = math.exp(-(x / 0.03) ** 2 - (y / 0.004) ** 2)
            pts[i, k] = (x, y, dome + h - 0.006 * slit)
            uvs[i, k] = (0.5 + 0.5 * x / R1, 0.5 + 0.5 * y / R2)
    mb.grid(pts, uvs, 0, flip=True)
    # underside: flat dish
    under = pts.copy()
    under[..., 2] = 0.004 * (1 - rr[:, None] ** 2)
    mb.grid(under, uvs, 0, flip=False)
    o = mb.build("mushroom", [bpy.data.materials.new("tmp")])
    apply_mod(o, "WELD", merge_threshold=0.0003)
    v = verts_of(o)
    r = np.sqrt((v[:, 0] / R1) ** 2 + (v[:, 1] / R2) ** 2)
    n1 = value_noise3(v, 30, 332)
    col = mix((0.62, 0.50, 0.40), (0.74, 0.62, 0.50), 0.5 + 0.5 * n1)
    col = mix(col, (0.55, 0.38, 0.45), smooth(0.4, 0.9, n1) * 0.4)           # mauve tint
    col = mix(col, (0.90, 0.85, 0.75), smooth(0.85, 1.0, r) * 0.5)          # pale rim
    col = mix(col, col * 0.65, smooth(0.015, 0.0, v[:, 2] - 0.032 * (1 - r ** 2.2) + 0.002) * 0.6)
    set_colors(o, col)
    set_scalar(o, np.full(len(v), 0.55), "Rough")
    return finish(o, "Coral_Mushroom_A", "coral_mushroom", out, min(tex, 1024), collision="hull", uv="smart", ao=0.02,
                  micro_scale=3000,
                  notes="Грибовидный коралл (Fungia) ~21 см: свободный диск на песке, радиальные септы с зубчиками, "
                        "ротовая щель. Разбрасывать по песку между рифами, по 3–8 штук.")


# ---------------------------------------------------------------- leather coral (toadstool)
def build_leather(out, tex):
    reset_scene()
    rng = np.random.default_rng(341)
    mb = MeshBuilder()
    # stalk + cap as one revolved profile with a wavy margin
    prof = [(0.07, 0.0), (0.075, 0.03), (0.065, 0.09), (0.07, 0.15), (0.11, 0.19), (0.17, 0.215), (0.22, 0.225),
            (0.235, 0.215), (0.225, 0.2), (0.18, 0.195), (0.11, 0.175), (0.06, 0.17), (0.0, 0.168)]
    sides = 160

    def radial(i, a):
        edge = smooth(4, 8, i)
        return 1.0 + edge * (0.10 * math.sin(a * 7 + 0.4) + 0.05 * math.sin(a * 13 + 1.3))
    R = len(prof)
    pts = np.zeros((R, sides + 1, 3))
    uvs = np.zeros((R, sides + 1, 2))
    for i, (r, z) in enumerate(prof):
        for k in range(sides + 1):
            a = k / sides * math.tau
            ak = a if k < sides else 0.0
            rr = r * radial(i, ak)
            wave = smooth(4, 8, i) * 0.03 * math.sin(ak * 7 + 0.4)
            pts[i, k] = (math.cos(ak) * rr, math.sin(ak) * rr, z + wave)
            uvs[i, k] = (k / sides, i / R)
    mb.grid(pts, uvs, 0, flip=True)
    o = mb.build("leather", [bpy.data.materials.new("tmp")])
    apply_mod(o, "SOLIDIFY", thickness=0.01)
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.003, adaptivity=0.0)
    keep_largest(o)
    laplacian_smooth(o, 3, 0.5)
    smart_uv(o, 60)
    v = verts_of(o)
    nrm = normals_of(o)
    capf = smooth(0.16, 0.19, v[:, 2]) * smooth(-0.2, 0.5, nrm[:, 2])
    polyps = np.clip(0.5 + 0.5 * value_noise3(v, 320, 342, octaves=2), 0, 1) ** 2 * capf
    set_verts(o, v + nrm * (polyps * 0.004)[:, None])
    v = verts_of(o)
    n1 = value_noise3(v, 10, 343)
    col = mix((0.80, 0.74, 0.52), (0.86, 0.80, 0.60), 0.5 + 0.5 * n1)        # cream-yellow
    col = mix(col, (0.62, 0.56, 0.34), capf * (1 - polyps) * 0.5)
    col = mix(col, (0.92, 0.90, 0.78), polyps * 0.6)                       # extended polyps
    col = mix(col, (0.66, 0.60, 0.44), smooth(0.1, 0.0, v[:, 2]) * 0.5)
    set_colors(o, col)
    set_scalar(o, np.clip(0.7 + 0.1 * polyps, 0.3, 1), "Rough")
    return finish(o, "Coral_Leather_A", "coral_leather", out, tex, decimate=0.5, ao=0.08,
                  notes="Мягкий кожистый коралл (Sarcophyton) ~45 см: ножка и волнистая шляпка, "
                        "вытянутые полипы на шляпке (геометрия). Можно лёгкое покачивание WPO.")


# ---------------------------------------------------------------- sea rods
def build_searod(out, tex):
    reset_scene()
    rng = np.random.default_rng(351)
    roots = [((rng.normal(0, 0.01), rng.normal(0, 0.01), 0.0), np.array([rng.normal(0, 0.25), rng.normal(0, 0.25), 1.0]), rng.uniform(0.5, 0.7)) for _ in range(3)]

    def rad(depth, s):
        return (0.0075 - 0.0006 * min(depth, 4)) * (1.0 - 0.15 * s)

    branches, tips = grow(351, roots, step=0.018, max_len=0.7, branch_p=0.30, branch_ang=32, up_bias=0.20,
                          out_bias=0.01, wobble=0.07, radius_fn=rad, min_z=0.0, max_tips=90)
    o = skeleton_mesh(branches, tips, [rad(3, 1.0)] * len(tips), sides=10)
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.0018, adaptivity=0.0)
    keep_largest(o)
    laplacian_smooth(o, 2, 0.5)
    smart_uv(o, 55)
    v = verts_of(o)
    nrm = normals_of(o)
    hold = smooth(0.04, 0.0, v[:, 2])
    pol = np.clip(0.5 + 0.5 * value_noise3(v, 700, 352, octaves=1), 0, 1) ** 2 * (1 - hold)
    set_verts(o, v + nrm * (pol * 0.0018)[:, None])
    v = verts_of(o)
    n1 = value_noise3(v, 6, 353)
    col = mix((0.36, 0.22, 0.30), (0.46, 0.30, 0.36), 0.5 + 0.5 * n1)          # purple-brown
    col = mix(col, (0.70, 0.56, 0.48), pol * 0.55)                          # pale polyp tufts
    col = mix(col, (0.30, 0.26, 0.20), hold)
    set_colors(o, col)
    set_scalar(o, np.full(len(v), 0.8), "Rough")
    return finish(o, "SeaRod_A", "sea_rod", out, tex, collision="none", ao=0.03, micro_scale=3000,
                  notes="Морские прутья (горгонария Plexaura) ~70 см: канделябр гибких веток с пушистыми полипами. "
                        "Без коллизии, медленное покачивание WPO по высоте (как ламинария).")


# ---------------------------------------------------------------- tube sponge
def build_tube_sponge(out, tex):
    reset_scene()
    from mathutils import Vector
    rng = np.random.default_rng(361)

    def cyl(base, top, r, verts=40):
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=1.0)
        cy = bpy.context.active_object
        d = top - base
        L = np.linalg.norm(d)
        cy.scale = (1, 1, L)
        cy.location = tuple((base + top) / 2)
        cy.rotation_mode = "QUATERNION"
        cy.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector(tuple(d / L)))
        return cy

    tubes = []
    for k in range(6):
        a = rng.uniform(0, math.tau)
        r0 = rng.uniform(0.0, 0.07)
        H = rng.uniform(0.25, 0.55)
        lean = rng.uniform(0.05, 0.25)
        base = np.array([math.cos(a) * r0, math.sin(a) * r0, 0.0])
        top = base + np.array([math.cos(a) * lean * H, math.sin(a) * lean * H, H])
        r = rng.uniform(0.032, 0.048)
        tubes.append((base, top, r))
        cyl(base, top, r)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=0.09, location=(0, 0, 0.0))
    bpy.context.active_object.scale = (1.2, 1.0, 0.5)
    o = join_all("tubes")
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.004, adaptivity=0.0)
    laplacian_smooth(o, 4, 0.5)
    # hollow: one boolean cutter per tube from just above the rim down to ~45 % of its height
    cutters = []
    for base, top, r in tubes:
        d = (top - base) / np.linalg.norm(top - base)
        H = np.linalg.norm(top - base)
        cutters.append(cyl(top - d * H * 0.55, top + d * 0.05, r * 0.62, verts=32))
    bpy.ops.object.select_all(action="DESELECT")
    for c in cutters:
        c.select_set(True)
    bpy.context.view_layer.objects.active = cutters[0]
    bpy.ops.object.join()
    cutter = bpy.context.view_layer.objects.active
    bpy.context.view_layer.objects.active = o
    m = o.modifiers.new("hollow", "BOOLEAN")
    m.operation = "DIFFERENCE"
    m.object = cutter
    m.solver = "EXACT"
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(cutter)
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.0025, adaptivity=0.0)
    keep_largest(o)
    laplacian_smooth(o, 2, 0.5)
    smart_uv(o, 55)
    v = verts_of(o)
    nrm = normals_of(o)
    pores = value_noise3(v, 220, 362, octaves=2)
    ridges = np.abs(value_noise3(v * np.array([1, 1, 0.3]), 40, 363))
    set_verts(o, v + nrm * (pores * 0.0012 - smooth(0.0, 0.15, ridges) * 0.0015)[:, None])
    v = verts_of(o)
    # inside of the tubes darker (shade + paler inner wall tone)
    inner = np.zeros(len(v))
    for base, top, r in tubes:
        d = (top - base) / np.linalg.norm(top - base)
        rel = v - base
        al = rel @ d
        rad_ = np.linalg.norm(rel - np.outer(al, d), axis=1)
        inner = np.maximum(inner, (rad_ < r * 0.7) * smooth(0.3, 0.6, al / np.linalg.norm(top - base)))
    n1 = value_noise3(v, 9, 364)
    col = mix((0.42, 0.24, 0.52), (0.55, 0.32, 0.62), 0.5 + 0.5 * n1)          # violet
    col = mix(col, (0.30, 0.16, 0.36), smooth(0.4, -0.4, pores) * 0.35)
    col = mix(col, (0.36, 0.22, 0.40), inner * 0.6)
    col = mix(col, (0.40, 0.38, 0.32), smooth(0.05, 0.0, v[:, 2]) * 0.7)
    set_colors(o, col)
    set_scalar(o, np.full(len(v), 0.85), "Rough")
    return finish(o, "Sponge_Tube_A", "sponge_tube", out, tex, decimate=0.5, ao=0.08,
                  notes="Трубчатая губка ~55 см: 6 полых трубок с толстым краем и порами, фиолетовая. "
                        "Тинт MI можно менять (жёлтая, оранжевая).")


# ---------------------------------------------------------------- anemone
def build_anemone(out, tex):
    reset_scene()
    rng = np.random.default_rng(371)
    mb = MeshBuilder()
    # column
    prof = [(0.06, 0.0), (0.075, 0.02), (0.08, 0.06), (0.09, 0.09), (0.12, 0.105), (0.05, 0.11), (0.0, 0.105)]
    R = len(prof)
    sides = 48
    pts = np.zeros((R, sides + 1, 3))
    uvs = np.zeros((R, sides + 1, 2))
    for i, (r, z) in enumerate(prof):
        for k in range(sides + 1):
            a = (k % sides) / sides * math.tau
            rr = r * (1 + 0.06 * math.sin(a * 5))
            pts[i, k] = (math.cos(a) * rr, math.sin(a) * rr, z)
            uvs[i, k] = (k / sides, 0.1 * i / R)
    mb.grid(pts, uvs, 0, flip=True)
    # tentacles on the oral disc, in rings
    n_t = 0
    for ring, (rr, count, L) in enumerate([(0.118, 60, 0.065), (0.104, 54, 0.07), (0.09, 48, 0.07), (0.076, 40, 0.068),
                                          (0.062, 32, 0.064), (0.048, 24, 0.06), (0.034, 16, 0.055)]):
        for k in range(count):
            a = k / count * math.tau + ring * 0.3 + rng.normal(0, 0.04)
            base = np.array([math.cos(a) * rr, math.sin(a) * rr, 0.106])
            out_d = np.array([math.cos(a), math.sin(a), 0.0])
            Lk = L * rng.uniform(0.8, 1.2)
            s = np.linspace(0, 1, 10)
            sway = rng.normal(0, 1, 3) * 0.02
            p = base[None] + np.outer(s * Lk, unit(out_d * (0.3 + 0.6 * rr / 0.12) + np.array([0, 0, 1.0]))) \
                + np.outer(s ** 2, out_d * 0.02 + sway * 0.6) - np.outer(s ** 2 * Lk * 0.25 * rr / 0.12, [0, 0, 1])
            r = 0.0052 * (1 - 0.25 * s) + 0.001 * np.sin(s * math.pi)
            tube(mb, p, r, 1, sides=10, cap_end=True)
            n_t += 1
    o = mb.build("anemone", [bpy.data.materials.new("col"), bpy.data.materials.new("tent")])
    v = verts_of(o)
    mi = np.empty(len(o.data.polygons), np.int32)
    o.data.polygons.foreach_get("material_index", mi)
    is_t = np.zeros(len(v), bool)
    for pg in o.data.polygons:
        if pg.material_index == 1:
            is_t[list(pg.vertices)] = True
    smart_uv(o, 60)
    rad = np.linalg.norm(v[:, :2], axis=1)
    n1 = value_noise3(v, 30, 372)
    tip = smooth(0.13, 0.19, v[:, 2]) * is_t
    col = np.where(is_t[:, None], mix((0.46, 0.44, 0.26), (0.56, 0.54, 0.30), 0.5 + 0.5 * n1)[...],
                   mix((0.62, 0.16, 0.24), (0.74, 0.22, 0.30), 0.5 + 0.5 * n1))       # red-magenta column
    col = mix(col, (0.86, 0.82, 0.48), tip * 0.7)
    set_colors(o, col)
    set_scalar(o, np.where(is_t, 0.45, 0.5), "Rough")
    return finish(o, "Anemone_A", "anemone", out, min(tex, 1024), collision="none", uv="keep", ao=0.03,
                  micro_scale=2500,
                  notes=f"Актиния (Heteractis magnifica) ~40 см: красно-малиновая колонна, {n_t} щупалец "
                        "жёлто-зелёных. Без коллизии; щупальца колышутся WPO (сильнее к краю диска).")


# ---------------------------------------------------------------- seagrass
def build_seagrass(out, tex):
    reset_scene()
    rng = np.random.default_rng(381)
    mb = MeshBuilder()
    shoots = 0
    for k in range(230):
        c = rng.uniform(-0.7, 0.7, 2)
        if np.linalg.norm(c) > 0.75 and rng.random() < 0.7:
            continue
        shoots += 1
        nb = int(rng.integers(2, 5))
        yaw = rng.uniform(0, math.tau)
        for b in range(nb):
            L = rng.uniform(0.18, 0.42) * (1.0 if b else 0.8)
            w = rng.uniform(0.0045, 0.0055)
            a = yaw + (b - nb / 2) * 0.25
            lean = np.array([math.cos(a), math.sin(a), 0]) * rng.uniform(0.15, 0.45)
            s = np.linspace(0, 1, 14)
            bend = rng.uniform(0.1, 0.5)
            cen = np.array([c[0], c[1], 0.0])[None] + np.outer(s * L, unit(lean + [0, 0, 1])) \
                + np.outer(s ** 2 * L * bend, unit(lean + [0, 0, -0.2]))
            side = np.tile(np.array([-math.sin(a), math.cos(a), 0.0]), (len(s), 1))
            R_ = len(cen)
            pts = np.zeros((R_, 3, 3))
            uvs = np.zeros((R_, 3, 2))
            for i in range(R_):
                for j, x in enumerate((-1, 0, 1)):
                    tip = 1 - smooth(0.9, 1.0, s[i]) * 0.6
                    pts[i, j] = cen[i] + side[i] * x * w * tip + np.array([0, 0, 0.0015 * (1 - abs(x))])
                    uvs[i, j] = ((x + 1) / 2, s[i])
            mb.grid(pts, uvs, 0)
    o = mb.build("seagrass", [bpy.data.materials.new("tmp")])
    v = verts_of(o)
    # colour by height along each blade (UV v) + epiphyte spots + brown dead tips
    uvd = np.zeros((len(o.data.loops), 2))
    o.data.uv_layers[0].data.foreach_get("uv", uvd.ravel())
    lv = np.zeros(len(o.data.loops), np.int64)
    o.data.loops.foreach_get("vertex_index", lv)
    t = np.zeros(len(v))
    t[lv] = uvd[:, 1]
    n1 = value_noise3(v, 40, 382)
    n2 = value_noise3(v, 400, 383, octaves=1)
    col = mix((0.20, 0.32, 0.10), (0.30, 0.44, 0.14), 0.5 + 0.5 * n1)
    col = mix(col, (0.46, 0.40, 0.20), smooth(0.75, 1.0, t) * 0.8)               # browning tips
    col = mix(col, (0.72, 0.70, 0.62), smooth(0.55, 0.8, n2) * smooth(0.3, 0.9, t) * 0.6)  # epiphyte crust
    col = mix(col, (0.16, 0.20, 0.08), smooth(0.1, 0.0, t) * 0.6)
    set_colors(o, col)
    set_scalar(o, np.full(len(v), 0.5), "Rough")
    o.data.materials.clear()
    m = vcol_material("seagrass", micro=0.0002, micro_scale=2000)
    m.use_backface_culling = False
    o.data.materials.append(m)
    for pg in o.data.polygons:
        pg.use_smooth = True
    return export_asset("Seagrass_A", "Reef", out_root=out, tex=min(tex, 1024), collision="none", material="M_Foliage",
                        nanite=True, ao_distance=0.05, uv="smart", two_sided=True, foliage=True,
                        notes=f"Морская трава (Thalassia) — куртина 1,4 × 1,4 м, {shoots} побегов по 2–4 ленточных листа "
                              "до 42 см, бурые кончики и известковый налёт. Двусторонний foliage, покачивание WPO. "
                              "Сажать сплошными лугами на песке 1–6 м.")


# ---------------------------------------------------------------- halimeda
def build_halimeda(out, tex):
    reset_scene()
    rng = np.random.default_rng(391)
    segs = []

    def chain(p, d, depth, n):
        for i in range(n):
            size = 0.009 * (1 - 0.1 * depth) * rng.uniform(0.85, 1.15)
            d = unit(d + rng.normal(0, 0.2, 3) + np.array([0, 0, 0.45]))
            p = p + d * size * 1.25
            segs.append((p.copy(), d.copy(), size))
            if depth < 3 and rng.random() < 0.17:
                a = np.cross(d, rng.normal(0, 1, 3))
                chain(p.copy(), unit(d + unit(a) * 0.9), depth + 1, max(2, n - i - 1))
    for k in range(5):
        a = rng.uniform(0, math.tau)
        chain(np.array([math.cos(a) * 0.02, math.sin(a) * 0.02, 0.0]), np.array([math.cos(a) * 0.3, math.sin(a) * 0.3, 1]), 0, 14)
    from mathutils import Vector
    for p, d, s in segs:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=8, radius=1.0, location=tuple(p))
        ob = bpy.context.active_object
        ob.scale = (s * 1.1, s * 0.95, s * 0.15)                       # flat kidney disc
        ob.rotation_mode = "QUATERNION"
        side = unit(np.cross(d, [0, 0, 1]) + rng.normal(0, 0.3, 3))
        ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector(tuple(side)))
    o = join_all("halimeda")
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    v = verts_of(o)
    v[:, 2] = np.maximum(v[:, 2], 0.0)
    set_verts(o, v)
    smart_uv(o, 66)
    n1 = value_noise3(v, 25, 392)
    col = mix((0.36, 0.56, 0.24), (0.52, 0.68, 0.34), 0.5 + 0.5 * n1)
    col = mix(col, (0.80, 0.84, 0.70), smooth(0.4, 0.9, n1) * smooth(0.12, 0.0, v[:, 2]) * 0.7)  # calcified old base
    set_colors(o, col)
    set_scalar(o, np.full(len(v), 0.7), "Rough")
    return finish(o, "Halimeda_A", "halimeda", out, min(tex, 1024), collision="none", uv="keep", ao=0.02,
                  micro_scale=3000,
                  notes=f"Известковая водоросль Halimeda ~25 см: {len(segs)} плоских почковидных члеников цепочками, "
                        "ярко-зелёная, белёсая у основания. Без коллизии, ставить кустиками у рифа и в траве.")


BUILDERS = {
    "Coral_Elkhorn_A": build_elkhorn,
    "Coral_Pillar_A": build_pillar,
    "Coral_Boulder_A": build_boulder,
    "Coral_Mushroom_A": build_mushroom,
    "Coral_Leather_A": build_leather,
    "SeaRod_A": build_searod,
    "Sponge_Tube_A": build_tube_sponge,
    "Anemone_A": build_anemone,
    "Seagrass_A": build_seagrass,
    "Halimeda_A": build_halimeda,
}


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("names", nargs="*")
    p.add_argument("--out", default="SourceArt/Models")
    p.add_argument("--tex", type=int, default=2048)
    a = p.parse_args(argv)
    for n in a.names or list(BUILDERS):
        BUILDERS[n](a.out, a.tex)


if __name__ == "__main__":
    main(sys.argv[1:])
