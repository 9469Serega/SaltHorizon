"""Milestone 24 models: wood_table, wood_chair, storage_shelf, canopy, wall_lamp,
boat_dock, shark_net, and paint_brush.
Conventions: Blender +Z up, forward +Y (= Godot -Z), metres.
Run: py -3.13 tools/blender/build_one.py overrides/99_m24.py assets/models"""
import sys, runpy, math, os
import bpy
from mathutils import Vector, Matrix
import numpy as np

L10 = runpy.run_path("tools/blender/overrides/10_land_animals.py", run_name="lib10")
_reset = L10["reset"]
_export = L10["export"]
_tex_mat = L10["tex_mat"]
_plain = L10["plain"]
_fnoise = L10["fnoise"]
_cloth_tex2 = L10["cloth_tex2"]


def _join_all(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    objs[0].name = name
    return objs[0]


def _box(loc, size, mat, rot=(0, 0, 0), name="box"):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(mat)
    o.name = name
    return o


def _cyl(loc, rad, depth, mat, rot=(0, 0, 0), seg=12, name="cyl"):
    bpy.ops.mesh.primitive_cylinder_add(vertices=seg, radius=rad, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.data.materials.append(mat)
    for p in o.data.polygons: p.use_smooth = True
    o.name = name
    return o


def _wood_mats(seed):
    n = _fnoise(256, 3, 18, seed)
    w1 = _tex_mat(f"w24_{seed}", np.array((0.55, 0.37, 0.22), np.float32) * (0.86 + 0.24 * n)[..., None], n, 0.78, 0.7)
    w2 = _tex_mat(f"w24d_{seed}", np.array((0.40, 0.26, 0.15), np.float32) * (0.86 + 0.24 * n)[..., None], n, 0.82, 0.8)
    rope = _plain(f"r24_{seed}", (0.76, 0.64, 0.42), 0.88)
    return w1, w2, rope


# ================================================================== 1. WOOD TABLE
def m_wood_table():
    """Crafted plank table with cross-braced legs and rope lashings (1.2 x 0.76 x 0.78 m)."""
    _reset()
    w1, w2, rope = _wood_mats(2401)
    objs = []
    # 4 plank boards forming the tabletop
    for i in range(4):
        y = -0.27 + i * 0.18
        objs.append(_box((0, y, 0.76), (1.22, 0.165, 0.055), w1))
    # Under-frame rails
    objs.append(_box((0, -0.26, 0.69), (1.06, 0.055, 0.08), w2))
    objs.append(_box((0,  0.26, 0.69), (1.06, 0.055, 0.08), w2))
    # 4 sturdy corner legs + lower stretcher bar
    for sx in (-0.50, 0.50):
        for sy in (-0.26, 0.26):
            objs.append(_box((sx, sy, 0.37), (0.075, 0.075, 0.74), w2))
        objs.append(_box((sx, 0, 0.22), (0.055, 0.52, 0.065), w2))
        objs.append(_cyl((sx, 0, 0.22), 0.045, 0.06, rope, (math.pi / 2, 0, 0), 10))
    objs.append(_box((0, 0, 0.22), (1.00, 0.055, 0.065), w2))
    _join_all(objs, "wood_table")
    _export("wood_table")


# ================================================================== 2. WOOD CHAIR
def m_wood_chair():
    """Sturdy wooden island chair with slatted backrest (0.54 x 0.54 x 0.94 m)."""
    _reset()
    w1, w2, rope = _wood_mats(2402)
    objs = []
    for i in range(3):
        y = -0.15 + i * 0.15
        objs.append(_box((0, y, 0.46), (0.50, 0.135, 0.045), w1))
    # Front legs
    for sx in (-0.21, 0.21):
        objs.append(_box((sx, 0.20, 0.23), (0.055, 0.055, 0.46), w2))
        # Tall back posts
        objs.append(_box((sx, -0.20, 0.47), (0.058, 0.058, 0.94), w2))
        objs.append(_box((sx, 0.0, 0.18), (0.04, 0.40, 0.045), w2))
    # Backrest slats
    for z in (0.64, 0.78, 0.90):
        objs.append(_box((0, -0.20, z), (0.44, 0.032, 0.085), w1))
    objs.append(_box((0, 0.20, 0.18), (0.42, 0.04, 0.045), w2))
    _join_all(objs, "wood_chair")
    _export("wood_chair")


# ================================================================== 3. STORAGE SHELF
def m_storage_shelf():
    """Three-tier wooden storage rack with woven crate baskets (1.45 x 0.56 x 1.55 m)."""
    _reset()
    w1, w2, rope = _wood_mats(2403)
    crate_m = _plain("sh_crate", (0.66, 0.50, 0.30), 0.86)
    objs = []
    for sx in (-0.68, 0.68):
        for sy in (-0.24, 0.24):
            objs.append(_box((sx, sy, 0.78), (0.07, 0.07, 1.56), w2))
        objs.append(_box((sx, 0, 0.78), (0.04, 0.52, 0.06), w2, (0.65, 0, 0)))
    for z in (0.24, 0.78, 1.32):
        objs.append(_box((0, 0, z), (1.42, 0.52, 0.055), w1))
    # Storage crates resting neatly on the shelves
    for (cx, cz, sx, sz) in [(-0.36, 0.43, 0.42, 0.30), (0.28, 0.41, 0.48, 0.26),
                             (-0.30, 0.95, 0.44, 0.26), (0.34, 0.97, 0.40, 0.30),
                             (0.0, 1.46, 0.52, 0.22)]:
        objs.append(_box((cx, 0.0, cz), (sx, 0.38, sz), crate_m))
        objs.append(_box((cx, 0.0, cz), (sx + 0.02, 0.40, 0.03), rope))
    _join_all(objs, "storage_shelf")
    _export("storage_shelf")


# ================================================================== 4. SAILCLOTH CANOPY
def m_canopy():
    """Four-post wooden shade canopy with draped sailcloth awning (2.0 x 2.0 x 2.45 m)."""
    _reset()
    w1, w2, rope = _wood_mats(2404)
    crgb, ch = _cloth_tex2(256, (0.92, 0.87, 0.75), 2404, wrinkle=1.2)
    cloth_m = _tex_mat("canopy_cloth", crgb, ch, 0.90, 0.9, double=True)
    objs = []
    # 4 corner posts + upper beams
    for sx in (-0.92, 0.92):
        for sy in (-0.92, 0.92):
            objs.append(_cyl((sx, sy, 1.18), 0.045, 2.36, w2, seg=10))
            objs.append(_cyl((sx, sy, 2.26), 0.065, 0.08, rope, seg=10))
        objs.append(_cyl((sx, 0, 2.28), 0.035, 1.92, w1, (math.pi / 2, 0, 0), 10))
    for sy in (-0.92, 0.92):
        objs.append(_cyl((0, sy, 2.28), 0.035, 1.92, w1, (0, math.pi / 2, 0), 10))
    # Gently pitched draped sailcloth roof (two angled panels + side valances)
    objs.append(_box((-0.52, 0, 2.38), (1.12, 2.02, 0.04), cloth_m, (0, -0.18, 0)))
    objs.append(_box(( 0.52, 0, 2.38), (1.12, 2.02, 0.04), cloth_m, (0,  0.18, 0)))
    for sy in (-0.98, 0.98):
        objs.append(_box((0, sy, 2.18), (1.96, 0.03, 0.18), cloth_m))
    _join_all(objs, "canopy")
    _export("canopy")


# ================================================================== 5. WARM OIL LAMP
def m_wall_lamp():
    """Carved wooden stand with brass-framed warm amber lantern (0.42 x 0.42 x 1.35 m)."""
    _reset()
    w1, w2, rope = _wood_mats(2405)
    brass = _plain("lamp_brass", (0.76, 0.58, 0.24), 0.30, 0.85)
    glass = _plain("lamp_amber", (0.98, 0.78, 0.36), 0.15)
    objs = []
    objs.append(_cyl((0, 0, 0.04), 0.18, 0.08, w2, seg=14))
    objs.append(_cyl((0, 0, 0.65), 0.042, 1.24, w1, seg=12))
    objs.append(_box((0.12, 0, 1.24), (0.30, 0.055, 0.055), w2))
    # Hanging amber lantern body
    objs.append(_cyl((0.24, 0, 1.06), 0.095, 0.22, glass, seg=14))
    objs.append(_cyl((0.24, 0, 0.94), 0.115, 0.05, brass, seg=14))
    objs.append(_cyl((0.24, 0, 1.18), 0.120, 0.04, brass, seg=14))
    bpy.ops.mesh.primitive_cone_add(vertices=14, radius1=0.135, radius2=0.03, depth=0.10, location=(0.24, 0, 1.24))
    cap = bpy.context.active_object; cap.data.materials.append(brass); objs.append(cap)
    _join_all(objs, "wall_lamp")
    _export("wall_lamp")


# ================================================================== 6. BOAT DOCK / MOORING POST
def m_boat_dock():
    """Timber mooring bollard with coiled hawser rope and iron cleat on plank deck (1.6 x 1.0 x 1.0 m)."""
    _reset()
    w1, w2, rope = _wood_mats(2406)
    iron = _plain("dock_iron", (0.28, 0.30, 0.33), 0.45, 0.80)
    objs = []
    # Raised timber dock platform
    for i in range(5):
        y = -0.40 + i * 0.20
        objs.append(_box((0, y, 0.10), (1.65, 0.18, 0.08), w1))
    # Heavy mooring bollard pilings on left and right
    for sx in (-0.64, 0.64):
        objs.append(_cyl((sx, 0.26, 0.52), 0.13, 1.04, w2, seg=14))
        objs.append(_cyl((sx, 0.26, 1.03), 0.145, 0.06, iron, seg=14))
    # Coiled mooring rope around right bollard + cross iron cleat
    for rz in (0.22, 0.30, 0.38):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.155, minor_radius=0.032, location=(0.64, 0.26, rz))
        t = bpy.context.active_object; t.data.materials.append(rope); objs.append(t)
    objs.append(_box((0.0, 0.36, 0.20), (0.36, 0.07, 0.06), iron))
    objs.append(_box((0.0, 0.36, 0.16), (0.12, 0.06, 0.10), iron))
    _join_all(objs, "boat_dock")
    _export("boat_dock")


# ================================================================== 7. SHARK DEFENSE NET
def m_shark_net():
    """Reinforced timber-and-rope shark barrier fence mounted on a raft edge (2.0 x 0.2 x 1.5 m)."""
    _reset()
    w1, w2, rope = _wood_mats(2407)
    iron = _plain("snet_iron", (0.36, 0.38, 0.42), 0.42, 0.85)
    objs = []
    # Vertical side posts extending underwater (-0.9 to +0.55)
    for sx in (-0.94, 0.0, 0.94):
        objs.append(_cyl((sx, 0, -0.18), 0.048, 1.48, w2, seg=10))
    # Top and bottom crossbars
    objs.append(_cyl((0, 0, 0.52), 0.042, 1.98, w1, (0, math.pi / 2, 0), 10))
    objs.append(_cyl((0, 0, -0.82), 0.038, 1.98, w2, (0, math.pi / 2, 0), 10))
    # Heavy braided rope mesh grid + metal spike studs
    for z in (-0.60, -0.35, -0.10, 0.15, 0.35):
        objs.append(_cyl((0, 0, z), 0.018, 1.92, rope, (0, math.pi / 2, 0), 8))
    for i in range(7):
        x = -0.78 + i * 0.26
        objs.append(_cyl((x, 0, -0.15), 0.016, 1.32, rope, seg=8))
        bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.025, radius2=0.004, depth=0.14, location=(x, 0.08, -0.25), rotation=(-math.pi / 2, 0, 0))
        sp = bpy.context.active_object; sp.data.materials.append(iron); objs.append(sp)
    _join_all(objs, "shark_net")
    _export("shark_net")


# ================================================================== 8. PAINT BRUSH (hand tool)
def m_paint_brush():
    """Wooden tropical paint brush with tin ferrule and turquoise-dipped bristles."""
    _reset()
    w1, w2, rope = _wood_mats(2408)
    metal = _plain("pb_ferr", (0.72, 0.74, 0.78), 0.28, 0.90)
    bristle = _plain("pb_brist", (0.78, 0.68, 0.48), 0.85)
    paint = _plain("pb_tip", (0.14, 0.68, 0.68), 0.30)
    objs = []
    # Handle along -Z..+Z for hand tool grip
    objs.append(_cyl((0, 0, -0.06), 0.014, 0.22, w1, seg=12))
    objs.append(_box((0, 0, 0.075), (0.048, 0.018, 0.045), metal))
    objs.append(_box((0, 0, 0.120), (0.052, 0.015, 0.048), bristle))
    objs.append(_box((0, 0, 0.152), (0.054, 0.014, 0.026), paint))
    _join_all(objs, "paint_brush")
    _export("paint_brush")


BUILDERS = [
    m_wood_table,
    m_wood_chair,
    m_storage_shelf,
    m_canopy,
    m_wall_lamp,
    m_boat_dock,
    m_shark_net,
    m_paint_brush,
]
