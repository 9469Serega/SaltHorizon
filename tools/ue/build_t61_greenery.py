"""T61: much more greenery on the (now smaller, T60) home island via Foliage (HISM instances, cheap):
knee-high grass carpet inland, grass tufts on the upper beach, ferns, bushes, bananas, an extra dense palm cap
and leaf litter. Deterministic (seed). Run per map: run_editor.sh / run_map.sh build_t61_greenery.py <log>."""
import sys, math, random
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import importlib, sh_common as C
importlib.reload(C)
import unreal

SEED = 6161
FT_DIR = "/Game/SaltHorizon/Foliage"
EXTENT = 13500.0  # cm, half size of the sampling square (island ~ +-8500 after T60)
N = "/Game/SaltHorizon/Nature"
# name, mesh, cell(cm), zmin, zmax, scale range, cull end(cm), align_to_normal, random tilt deg, shadows
LAYERS = [
    ("Grass_Inland", f"{N}/GrassBeach_A/SM_GrassBeach_A", 95, 150, 900, (0.9, 1.6), 9000, True, 8, False),
    ("Grass_Beach", f"{N}/GrassBeach_A/SM_GrassBeach_A", 260, 45, 150, (0.7, 1.2), 7000, True, 8, False),
    ("Fern_Inland", f"{N}/Fern_A/SM_Fern_A", 230, 140, 900, (0.9, 1.7), 8000, True, 6, False),
    ("Bush_Inland", f"{N}/BushBeach_A/SM_BushBeach_A", 520, 110, 900, (0.8, 1.5), 20000, True, 4, True),
    ("Banana_Inland", f"{N}/Banana_A/SM_Banana_A", 900, 160, 900, (0.8, 1.25), 25000, False, 5, True),
    ("Palm_A", f"{N}/PalmCoconut_A/SM_PalmCoconut_A", 1500, 90, 900, (0.8, 1.15), 0, False, 10, True),
    ("Palm_B", f"{N}/PalmCoconut_B/SM_PalmCoconut_B", 1600, 90, 900, (0.8, 1.2), 0, False, 12, True),
    ("Palm_C", f"{N}/PalmCoconut_C/SM_PalmCoconut_C", 1700, 120, 900, (0.85, 1.2), 0, False, 8, True),
    ("Litter_Inland", f"{N}/LeafLitter_A/SM_LeafLitter_A", 300, 140, 900, (0.8, 1.6), 5000, True, 0, False),
]

terr = C.terrain_actor()
smc = terr.static_mesh_component
world = C.world()
mapname = world.get_name()
at = unreal.AssetToolsHelpers.get_asset_tools()


def ground(x, y):
    r = smc.line_trace_component(unreal.Vector(x, y, 3000.0), unreal.Vector(x, y, -3000.0), True, False, False)
    # 5.8 python: (location, normal, bone, hit_result); a miss gives a zero normal
    if r and (abs(r[1].z) + abs(r[1].x) + abs(r[1].y)) > 0.5:
        return r[0], r[1]
    return None, None


def foliage_type(name, mesh_path, cull, shadows):
    path = f"{FT_DIR}/FT_{name}"
    ft = unreal.load_asset(path) if unreal.EditorAssetLibrary.does_asset_exist(path) else None
    if ft is None:
        ft = at.create_asset(f"FT_{name}", FT_DIR, unreal.FoliageType_InstancedStaticMesh, unreal.FoliageType_InstancedStaticMeshFactory())
    ft.set_editor_property("mesh", unreal.load_asset(mesh_path))
    if cull > 0:
        ft.set_editor_property("cull_distance", unreal.Int32Interval(min=int(cull * 0.7), max=int(cull)))
    ft.set_editor_property("cast_shadow", shadows)
    try:
        ft.set_editor_property("collision_with_world", False)
    except Exception:
        pass
    if "Palm" in name or "Banana" in name:
        ft.set_editor_property("body_instance", ft.get_editor_property("body_instance"))
    else:
        bi = ft.get_editor_property("body_instance")
        bi.set_editor_property("collision_enabled", unreal.CollisionEnabled.NO_COLLISION)
        ft.set_editor_property("body_instance", bi)
    unreal.EditorAssetLibrary.save_loaded_asset(ft)
    return ft


rng = random.Random(SEED)
total = 0
for (name, mesh, cell, zmin, zmax, (s0, s1), cull, align, tilt, shadows) in LAYERS:
    ft = foliage_type(name, mesh, cull, shadows)
    try:
        unreal.InstancedFoliageActor.remove_all_instances(world, ft)
    except Exception as e:
        C.log("T61", "remove_all_instances n/a", e)
    xf = []
    n = int(2 * EXTENT / cell)
    for i in range(n):
        for j in range(n):
            x = -EXTENT + (i + rng.random()) * cell
            y = -EXTENT + (j + rng.random()) * cell
            p, nrm = ground(x, y)
            if p is None or not (zmin <= p.z <= zmax):
                continue
            if nrm.z < 0.93:
                continue
            # soft edge: fewer instances near zmin
            if p.z < zmin + 40 and rng.random() < (zmin + 40 - p.z) / 40.0:
                continue
            yaw = rng.uniform(0, 360)
            pit = rng.uniform(-tilt, tilt)
            rol = rng.uniform(-tilt, tilt)
            rot = unreal.Rotator(roll=rol, pitch=pit, yaw=yaw)
            if align:
                # tilt slightly towards the ground normal
                rot = unreal.Rotator(roll=rol + math.degrees(math.asin(max(-1, min(1, nrm.y)))) * 0.5,
                                     pitch=pit - math.degrees(math.asin(max(-1, min(1, nrm.x)))) * 0.5, yaw=yaw)
            s = rng.uniform(s0, s1)
            z = p.z - (3.0 if "Palm" not in name else 15.0)
            xf.append(unreal.Transform(unreal.Vector(p.x, p.y, z), rot, unreal.Vector(s, s, s)))
    if xf:
        unreal.InstancedFoliageActor.add_instances(world, ft, xf)
    total += len(xf)
    C.log("T61", mapname, name, len(xf))
C.log("T61", "total", total)
C.lvl_sub.save_current_level()
C.log("T61", "saved", mapname)
C.quit_soon()
