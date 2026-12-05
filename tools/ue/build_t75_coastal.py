"""T75: coastal plants on the home island via Foliage: a scaevola band along the beach crest, beach creeper on
the upper beach, a few pandanus on the crest and jungle edge (with collision), fallen palm fronds and palm sprouts
under the palms. Same sampler as build_t61_greenery.py. Run: run_map.sh <map> build_t75_coastal.py <log>."""
import sys, math, random
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import importlib, sh_common as C
importlib.reload(C)
import unreal

SEED = 7575
FT_DIR = "/Game/SaltHorizon/Foliage"
EXTENT = 13500.0  # cm, half size of the sampling square (island ~ +-8500 after T60)
N = "/Game/SaltHorizon/Nature"
# name, mesh, cell(cm), zmin, zmax, scale range, cull end(cm), align_to_normal, random tilt deg, shadows
LAYERS = [
    ("Scaevola_Crest", f"{N}/Scaevola_A/SM_Scaevola_A", 420, 95, 230, (0.8, 1.3), 15000, True, 4, True),
    ("Creeper_Beach", f"{N}/BeachCreeper_A/SM_BeachCreeper_A", 520, 55, 150, (0.8, 1.4), 7000, True, 0, False),
    ("Pandanus_Edge", f"{N}/Pandanus_A/SM_Pandanus_A", 2600, 130, 450, (0.8, 1.15), 0, False, 6, True),
    ("Frond_Fallen", f"{N}/PalmFrond_Fallen_A/SM_PalmFrond_Fallen_A", 650, 100, 900, (0.8, 1.2), 6000, True, 0, False),
    ("Palm_Sprout", f"{N}/PalmSprout_A/SM_PalmSprout_A", 1000, 100, 900, (0.7, 1.3), 8000, True, 5, False),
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
    if "Pandanus" in name:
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
        C.log("T75", "remove_all_instances n/a", e)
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
            z = p.z - (12.0 if "Pandanus" in name else 2.0)
            xf.append(unreal.Transform(unreal.Vector(p.x, p.y, z), rot, unreal.Vector(s, s, s)))
    if xf:
        unreal.InstancedFoliageActor.add_instances(world, ft, xf)
    total += len(xf)
    C.log("T75", mapname, name, len(xf))
C.log("T75", "total", total)
C.lvl_sub.save_current_level()
C.log("T75", "saved", mapname)
C.quit_soon()
