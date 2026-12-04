"""Milestone 23 models: giant kelp stalk, kelp leaf item, kelp salad bowl,
freshwater waterfall/spring pool, rocky land cave grotto, and waterspout funnel.
Conventions: Blender +Z up, forward +Y (= Godot -Z), metres.
Run: py -3.13 tools/blender/build_one.py overrides/99_m23.py assets/models"""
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


def _join_all(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    objs[0].name = name
    return objs[0]


def _smooth(o):
    for p in o.data.polygons:
        p.use_smooth = True


# ================================================================== 1. GIANT KELP STALK (~7 m tall)
def m_kelp_giant():
    """Tall swaying giant kelp frond cluster (~7 m tall, base at z=0) for MultiMesh kelp forests."""
    _reset()
    n = _fnoise(256, 6, 18, 2301)
    stem_m = _tex_mat("kelp_stem", np.array((0.18, 0.34, 0.14), np.float32) * (0.85 + 0.25 * n)[..., None], n, 0.55, 0.4)
    leaf_m = _tex_mat("kelp_blade", np.array((0.24, 0.46, 0.17), np.float32) * (0.82 + 0.30 * n)[..., None], n, 0.48, 0.5, double=True)
    bulb_m = _plain("kelp_bulb", (0.48, 0.56, 0.22), 0.32)
    objs = []
    # 3 gently curving stalks rising from a holdfast mound
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.32, location=(0, 0, 0.12))
    hf = bpy.context.active_object; hf.scale = (1.2, 1.1, 0.45); bpy.ops.object.transform_apply(scale=True)
    hf.data.materials.append(stem_m); _smooth(hf); objs.append(hf)
    for si, (ox, oy, hmax, ph) in enumerate([(0.0, 0.0, 7.2, 0.0), (0.28, -0.18, 5.8, 2.1), (-0.24, 0.22, 6.4, 4.2)]):
        segs = 14
        prev = Vector((ox, oy, 0.0))
        for k in range(1, segs + 1):
            f = k / segs
            z = f * hmax
            x = ox + math.sin(f * 3.8 + ph) * 0.26 * f
            y = oy + math.cos(f * 3.1 + ph) * 0.22 * f
            cur = Vector((x, y, z))
            mid = (prev + cur) * 0.5
            dv = cur - prev
            bpy.ops.mesh.primitive_cylinder_add(vertices=7, radius=0.045 * (1.0 - 0.5 * f), depth=dv.length * 1.04, location=mid)
            seg_o = bpy.context.active_object
            seg_o.rotation_euler = dv.to_track_quat('Z', 'Y').to_euler()
            seg_o.data.materials.append(stem_m); _smooth(seg_o); objs.append(seg_o)
            # Pneumatocyst air bladder + wavy frond blades every segment above z=0.9
            if k >= 2:
                ang = k * 2.1 + ph
                dx, dy = math.cos(ang), math.sin(ang)
                bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.048, location=(x + dx * 0.07, y + dy * 0.07, z))
                bl = bpy.context.active_object; bl.data.materials.append(bulb_m); _smooth(bl); objs.append(bl)
                bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.14,
                                                     location=(x + dx * 0.34, y + dy * 0.34, z + 0.06),
                                                     rotation=(0.35 * dy, -0.35 * dx, ang))
                lf = bpy.context.active_object
                lf.scale = (2.8, 0.72, 0.08); bpy.ops.object.transform_apply(scale=True)
                lf.data.materials.append(leaf_m); _smooth(lf); objs.append(lf)
            prev = cur
    _join_all(objs, "kelp_giant")
    _export("kelp_giant")


# ================================================================== 2. KELP LEAF (harvestable item)
def m_kelp_leaf():
    """Fresh bundle of glossy olive-emerald kelp blades (hand item & icon)."""
    _reset()
    n = _fnoise(256, 8, 16, 2305)
    leaf_m = _tex_mat("kl_blade", np.array((0.20, 0.46, 0.19), np.float32) * (0.86 + 0.24 * n)[..., None], n, 0.36, 0.5)
    bulb_m = _plain("kl_bulb", (0.50, 0.58, 0.22), 0.30)
    objs = []
    for i, (dx, dy, rz, sc) in enumerate([(0.0, 0.0, 0.0, 1.0), (0.04, 0.02, 0.35, 0.88), (-0.04, -0.01, -0.32, 0.90)]):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.055 * sc,
                                             location=(dx, dy, 0.04 + i * 0.008), rotation=(0.12, 0.1, rz))
        lf = bpy.context.active_object
        lf.scale = (2.4, 0.68, 0.14); bpy.ops.object.transform_apply(scale=True)
        lf.data.materials.append(leaf_m); _smooth(lf); objs.append(lf)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=0.024, location=(-0.10, 0.0, 0.045))
    b = bpy.context.active_object; b.data.materials.append(bulb_m); _smooth(b); objs.append(b)
    _join_all(objs, "kelp_leaf")
    _export("kelp_leaf")


# ================================================================== 3. KELP SALAD BOWL
def m_kelp_salad():
    """Carved wooden bowl filled with crisp sea kelp salad, oyster pearl meat and salt flakes."""
    _reset()
    n = _fnoise(256, 6, 16, 2310)
    wood_m = _tex_mat("ks_wood", np.array((0.44, 0.28, 0.16), np.float32) * (0.90 + 0.16 * n)[..., None], n, 0.72, 0.5)
    kelp_m = _tex_mat("ks_kelp", np.array((0.18, 0.48, 0.20), np.float32) * (0.88 + 0.20 * n)[..., None], n, 0.35, 0.4)
    oys_m = _plain("ks_oyster", (0.92, 0.86, 0.76), 0.32)
    salt_m = _plain("ks_salt", (0.97, 0.98, 1.0), 0.25)
    objs = []
    bpy.ops.mesh.primitive_cone_add(vertices=22, radius1=0.062, radius2=0.102, depth=0.072, location=(0, 0, 0.036))
    bowl = bpy.context.active_object; bowl.data.materials.append(wood_m); _smooth(bowl); objs.append(bowl)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.100, minor_radius=0.010, location=(0, 0, 0.073))
    rim = bpy.context.active_object; rim.data.materials.append(wood_m); objs.append(rim)
    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.092, depth=0.010, location=(0, 0, 0.072))
    base = bpy.context.active_object; base.data.materials.append(kelp_m); objs.append(base)
    for px, py, rz in [(-0.03, 0.02, 0.4), (0.03, 0.01, -0.5), (0.0, -0.03, 1.1), (-0.02, -0.02, 0.2), (0.02, 0.04, -0.9)]:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.026, location=(px, py, 0.084), rotation=(0.2, 0.1, rz))
        kl = bpy.context.active_object; kl.scale = (1.6, 0.65, 0.28); bpy.ops.object.transform_apply(scale=True)
        kl.data.materials.append(kelp_m); _smooth(kl); objs.append(kl)
    for px, py in ((0.015, -0.01), (-0.028, 0.015)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.017, location=(px, py, 0.092))
        oy = bpy.context.active_object; oy.scale = (1.2, 0.9, 0.55); bpy.ops.object.transform_apply(scale=True)
        oy.data.materials.append(oys_m); _smooth(oy); objs.append(oy)
    for px, py in ((0.0, 0.025), (-0.04, -0.01), (0.04, 0.0)):
        bpy.ops.mesh.primitive_cube_add(size=0.009, location=(px, py, 0.095), rotation=(0.4, 0.6, 0.2))
        st = bpy.context.active_object; st.data.materials.append(salt_m); objs.append(st)
    _join_all(objs, "kelp_salad")
    _export("kelp_salad")


# ================================================================== 4. FRESHWATER SPRING / WATERFALL POOL
def m_spring_pool():
    """Mossy basalt rock cascade with crystal-clear turquoise-blue freshwater basin (~3.6 m wide, ~2.6 m high)."""
    _reset()
    n = _fnoise(256, 8, 8, 2320)
    rock_m = _tex_mat("spr_rock", np.array((0.36, 0.37, 0.35), np.float32) * (0.80 + 0.34 * n)[..., None], n, 0.88, 1.3)
    moss_m = _tex_mat("spr_moss", np.array((0.20, 0.42, 0.17), np.float32) * (0.84 + 0.28 * n)[..., None], n, 0.85, 0.8)
    water_m = _plain("spr_water", (0.28, 0.78, 0.88), 0.08)
    foam_m = _plain("spr_foam", (0.88, 0.96, 0.99), 0.25)
    objs = []
    # Ring of rounded mossy boulders forming the freshwater catch basin
    for i in range(11):
        a = i * math.tau / 11.0
        r = 1.45 + 0.18 * math.sin(i * 2.3)
        sx = 0.52 + 0.16 * math.cos(i * 1.7)
        sz = 0.38 + 0.14 * math.sin(i * 2.9)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0, location=(math.cos(a) * r, math.sin(a) * r, sz * 0.45))
        b = bpy.context.active_object
        b.scale = (sx, sx * 0.88, sz); bpy.ops.object.transform_apply(scale=True)
        b.data.materials.append(moss_m if i % 3 == 0 else rock_m); _smooth(b); objs.append(b)
    # Stepped rock cliff ledge on the -Y back side for the waterfall cascade
    for (x, y, z, sx, sy, sz, mat) in [
        (0.0, -1.55, 1.05, 1.35, 0.85, 1.25, rock_m),
        (-0.95, -1.25, 0.85, 0.78, 0.72, 0.95, moss_m),
        (0.95, -1.25, 0.90, 0.82, 0.70, 1.00, rock_m),
        (0.0, -1.70, 2.05, 1.10, 0.65, 0.65, moss_m),
    ]:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0, location=(x, y, z))
        r = bpy.context.active_object; r.scale = (sx, sy, sz); bpy.ops.object.transform_apply(scale=True)
        r.data.materials.append(mat); _smooth(r); objs.append(r)
    # Crystal freshwater pool disk
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=1.38, depth=0.14, location=(0, 0.05, 0.24))
    pool = bpy.context.active_object; pool.data.materials.append(water_m); _smooth(pool); objs.append(pool)
    # Waterfall stream pouring cleanly from beneath the mossy upper ledge into the pool
    bpy.ops.mesh.primitive_cylinder_add(vertices=14, radius=0.26, depth=1.55, location=(0, -0.92, 1.02), rotation=(-0.28, 0, 0))
    st = bpy.context.active_object; st.scale = (1.35, 0.28, 1.0); bpy.ops.object.transform_apply(scale=True)
    st.data.materials.append(water_m); _smooth(st); objs.append(st)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.38, minor_radius=0.075, location=(0, -0.68, 0.32))
    fm = bpy.context.active_object; fm.scale = (1.15, 0.85, 0.35); bpy.ops.object.transform_apply(scale=True)
    fm.data.materials.append(foam_m); _smooth(fm); objs.append(fm)
    _join_all(objs, "spring_pool")
    _export("spring_pool")


# ================================================================== 5. ROCKY LAND CAVE GROTTO
def m_land_cave():
    """Organic sculpted volcanic-rock land grotto (~7.5 m wide, ~4.5 m tall, open at +Y) with mossy overhang."""
    _reset()
    n = _fnoise(256, 10, 10, 2330)
    rock_m = _tex_mat("lc_rock", np.array((0.35, 0.33, 0.30), np.float32) * (0.80 + 0.34 * n)[..., None], n, 0.92, 1.4)
    moss_m = _tex_mat("lc_moss", np.array((0.22, 0.40, 0.16), np.float32) * (0.84 + 0.26 * n)[..., None], n, 0.88, 0.9)
    # Sculpted double-wall rocky dome shell (continuous organic rock, not bubble spheres)
    ny, na = 14, 18
    verts, faces = [], []
    def _rock_disp(x, y, z):
        return (0.38 * math.sin(x * 1.1 + y * 0.9) + 0.26 * math.cos(y * 1.6 - z * 1.3)
                + 0.18 * math.sin(z * 2.4 + x * 1.9))
    for layer, rad_mul in ((0, 1.0), (1, 1.38)):
        for j in range(ny + 1):
            fy = j / ny   # 0 = closed back (-4.2), 1 = open mouth (+2.6)
            y = -4.2 + fy * 6.8
            back_taper = math.sin(min(1.0, fy * 2.2) * math.pi * 0.5)
            for i in range(na + 1):
                ang = math.pi * (i / na)
                rx = math.cos(ang) * (3.1 * back_taper + 0.55) * rad_mul
                rz = math.sin(ang) * (3.0 * back_taper + 0.55) * rad_mul
                if layer == 0:
                    rx *= 0.96; rz *= 0.92
                d = _rock_disp(rx, y, rz) * (0.55 if layer == 0 else 1.0)
                vx = rx + math.cos(ang) * d
                vz = max(-0.4, rz + math.sin(ang) * d * 0.75)
                verts.append((vx, y, vz))
    ring_sz = (ny + 1) * (na + 1)
    for layer in (0, 1):
        base = layer * ring_sz
        for j in range(ny):
            for i in range(na):
                a = base + j * (na + 1) + i
                b = a + 1
                c = a + (na + 1) + 1
                d = a + (na + 1)
                faces.append((a, d, c, b) if layer == 0 else (a, b, c, d))
    # Cap front entrance rim (j = ny) connecting inner and outer shell
    for i in range(na):
        a = ny * (na + 1) + i; b = a + 1
        c = ring_sz + b; d = ring_sz + a
        faces.append((a, b, c, d))
    # Cap back wall (j = 0)
    for i in range(na):
        a = i; b = i + 1
        c = ring_sz + b; d = ring_sz + a
        faces.append((a, d, c, b))
    me = bpy.data.meshes.new("cave_shell")
    me.from_pydata([Vector(v) for v in verts], [], faces)
    me.update()
    shell = bpy.data.objects.new("cave_shell", me)
    bpy.context.collection.objects.link(shell)
    shell.data.materials.append(rock_m)
    for p in shell.data.polygons: p.use_smooth = False   # faceted rocky crags
    objs = [shell]
    # Mossy cap boulders resting naturally on the top ridge
    for (x, y, z, sx, sy, sz) in [
        (-0.8, 1.1, 3.85, 1.7, 1.4, 0.65),
        ( 1.1, 0.2, 3.70, 1.5, 1.6, 0.60),
        ( 0.0, -1.6, 3.60, 1.9, 1.5, 0.70),
    ]:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0, location=(x, y, z))
        m = bpy.context.active_object; m.scale = (sx, sy, sz); bpy.ops.object.transform_apply(scale=True)
        m.data.materials.append(moss_m); objs.append(m)
    _join_all(objs, "land_cave")
    _export("land_cave")


# ================================================================== 6. WATERSPOUT FUNNEL
def m_waterspout():
    """Tall swirling storm waterspout funnel (~38 m tall, narrow base at z=0, wide cloud top at z=38)."""
    _reset()
    n = _fnoise(256, 4, 24, 2340)
    spout_m = _tex_mat("ws_funnel", np.array((0.68, 0.76, 0.82), np.float32) * (0.86 + 0.24 * n)[..., None], n, 0.55, 0.4, double=True)
    foam_m = _plain("ws_spray", (0.86, 0.92, 0.96), 0.40)
    # Build curved tapered tornado funnel via vertices/faces
    rings = 20
    seg = 20
    verts, faces = [], []
    for j in range(rings + 1):
        f = j / rings
        z = f * 38.0
        r = 1.6 + 0.8 * math.sin(f * math.pi) + (f ** 2.4) * 11.5
        cx = math.sin(f * 3.0) * 1.4 * f
        cy = math.cos(f * 2.2) * 1.1 * f
        for i in range(seg):
            a = i * math.tau / seg + f * 3.5
            verts.append((cx + math.cos(a) * r, cy + math.sin(a) * r, z))
    for j in range(rings):
        for i in range(seg):
            i2 = (i + 1) % seg
            faces.append((j * seg + i, j * seg + i2, (j + 1) * seg + i2, (j + 1) * seg + i))
    me = bpy.data.meshes.new("spout_tube")
    me.from_pydata([Vector(v) for v in verts], [], faces)
    me.update()
    o = bpy.data.objects.new("spout_tube", me)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(spout_m); _smooth(o)
    objs = [o]
    # Sea-surface spray collar ring
    bpy.ops.mesh.primitive_torus_add(major_radius=3.4, minor_radius=1.1, location=(0, 0, 0.9))
    col = bpy.context.active_object; col.scale = (1.0, 1.0, 0.7); bpy.ops.object.transform_apply(scale=True)
    col.data.materials.append(foam_m); _smooth(col); objs.append(col)
    _join_all(objs, "waterspout")
    _export("waterspout")


BUILDERS = [
    m_kelp_giant,
    m_kelp_leaf,
    m_kelp_salad,
    m_spring_pool,
    m_land_cave,
    m_waterspout,
]
