"""T55: Reimport flat (<= 3.8m) SM_IslandSlice_Terrain, re-ground all island props & PlayerStart to exact
new elevation, and replace all distant volcano/crag islands with low flat palm atolls (<= 5m) on L_IslandSlice & L_MainMenu.

Run:
  py -3.13 C:/SaltHorizon/tools/ue/gen_island_slice.py
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/build_t55_flat_islands.py"
"""
import math
import random
import sys
import unreal

sys.path.insert(0, "C:/SaltHorizon/tools/ue")
from gen_island_slice import island_height_m

eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def reimport_flat_terrain():
    obj_path = "C:/SaltHorizon/logs/island_gen/SM_IslandSlice_Terrain.obj"
    dest_dir = "/Game/SaltHorizon/Environment/IslandSlice"
    task = unreal.AssetImportTask()
    task.filename = obj_path
    task.destination_path = dest_dir
    task.destination_name = "SM_IslandSlice_Terrain"
    task.replace_existing = True
    task.replace_existing_settings = False
    task.automated = True
    task.save = False
    atools.import_asset_tasks([task])

    sm = eal.load_asset(f"{dest_dir}/SM_IslandSlice_Terrain")
    assert sm is not None, "Failed to reimport SM_IslandSlice_Terrain"
    mat = eal.load_asset("/Game/SaltHorizon/Materials/M_IslandTerrain")
    if mat:
        sm.set_material(0, mat)
    bs = sm.get_editor_property("body_setup")
    if bs:
        bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    eal.save_asset(f"{dest_dir}/SM_IslandSlice_Terrain", only_if_is_dirty=False)
    b = sm.get_bounds()
    print(f"T55: Reimported flat SM_IslandSlice_Terrain OK | max_z={(b.origin.z + b.box_extent.z):.1f}cm min_z={(b.origin.z - b.box_extent.z):.1f}cm")


def ground_level_and_flatten_horizon(map_path: str, is_main_menu: bool = False):
    lvl_sub.load_level(map_path)
    sm_atoll = eal.load_asset("/Game/SaltHorizon/Environment/Archipelago/SM_Distant_Atoll")
    sm_palm = eal.load_asset("/Game/SaltHorizon/Nature/PalmCoconut_A/SM_PalmCoconut_A")

    regrounded = 0
    to_remove = []

    for a in list(actor_sub.get_all_level_actors()):
        lbl = a.get_actor_label()
        cls_name = a.get_class().get_name()

        # Remove old tall volcano / crags / lighthouse mountain silhouettes (by label OR mesh name!)
        if any(k in lbl for k in ("T34_Distant", "T34_Volcano", "T34_Crag", "T34_Lighthouse", "T34_Atoll", "T55_Atoll", "Distant_", "Volcano", "Lighthouse")):
            to_remove.append(a)
            continue
        if cls_name == "StaticMeshActor":
            smc0 = a.static_mesh_component
            if smc0 and smc0.static_mesh and any(k in smc0.static_mesh.get_name() for k in ("SM_Distant_Volcano", "SM_Distant_Crags", "SM_Lighthouse_Silhouette", "SM_Distant_Atoll")):
                to_remove.append(a)
                continue

        loc = a.get_actor_location()
        # Only reground actors within the island mesh bounds ([-22500, 22500])
        if abs(loc.x) > 22500.0 or abs(loc.y) > 22500.0:
            continue

        gz = island_height_m(loc.x / 100.0, loc.y / 100.0) * 100.0

        # PlayerStart: keep 105 cm above new flat sandy beach
        if "PlayerStart" in cls_name:
            a.set_actor_location(unreal.Vector(loc.x, loc.y, max(35.0, gz) + 105.0), False, True)
            regrounded += 1
            continue

        # Pickups on land
        if "BP_Pickup" in cls_name or "SHPickupActor" in cls_name:
            if gz > -10.0:
                a.set_actor_location(unreal.Vector(loc.x, loc.y, gz + 18.0), False, True)
                regrounded += 1
            continue

        # StaticMesh props (palms, bushes, rocks, ferns, bananas, grass, driftwood, shells, corals, kelp)
        if cls_name == "StaticMeshActor":
            smc = a.static_mesh_component
            if not smc or not smc.static_mesh:
                continue
            mn = smc.static_mesh.get_name()
            if "IslandSlice_Terrain" in mn or "WaterPlane" in mn or "Sphere" in mn or "Plane" in mn:
                continue
            if any(k in mn for k in ("PalmCoconut", "BushBeach", "Banana", "Fern", "GrassBeach", "LeafLitter", "Driftwood", "RockCoastal", "Shell_", "Starfish_", "Pebbles_", "Coconut_")):
                # Bury root slightly for natural grounding on flat cay
                sink = 14.0 if ("Palm" in mn or "Rock" in mn or "Driftwood" in mn) else 4.0
                a.set_actor_location(unreal.Vector(loc.x, loc.y, gz - sink), False, True)
                regrounded += 1
            elif any(k in mn for k in ("Coral_", "Sponge_", "Urchin_", "Seaweed_")):
                a.set_actor_location(unreal.Vector(loc.x, loc.y, gz - 6.0), False, True)
                regrounded += 1

    for a in to_remove:
        actor_sub.destroy_actor(a)

    # Place 5 LOW FLAT tropical sandy atolls on the distant horizon (1050..1900 m, max height <= 5 m!)
    rng = random.Random(5500)
    atoll_specs = [
        ("T55_Atoll_East", 132000.0, 22000.0, 1.15, 0.28, 25.0),
        ("T55_Atoll_NE", 98000.0, -96000.0, 0.95, 0.24, 110.0),
        ("T55_Atoll_SE", 108000.0, 112000.0, 1.35, 0.32, 205.0),
        ("T55_Atoll_South", -48000.0, 148000.0, 1.05, 0.26, 310.0),
        ("T55_Atoll_West", -138000.0, -42000.0, 1.25, 0.30, 75.0),
    ]
    atoll_cnt = 0
    if sm_atoll:
        for name, ax, ay, sxy, sz, yaw in atoll_specs:
            act = actor_sub.spawn_actor_from_class(
                unreal.StaticMeshActor,
                unreal.Vector(ax, ay, -30.0),
                unreal.Rotator(pitch=0.0, yaw=yaw, roll=0.0),
            )
            act.set_actor_label(name)
            act.set_folder_path("Environment/DistantAtolls")
            act.static_mesh_component.set_static_mesh(sm_atoll)
            act.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            act.set_actor_scale3d(unreal.Vector(sxy, sxy, sz))
            atoll_cnt += 1
            # Crown each flat atoll with 12 palm silhouettes so it reads unmistakably as a Stranded Deep cay!
            if sm_palm:
                for p in range(12):
                    ang = (p / 12.0) * math.tau + rng.uniform(-0.2, 0.2)
                    rad = rng.uniform(800.0, 4800.0) * sxy
                    px = ax + math.cos(ang) * rad
                    py = ay + math.sin(ang) * rad
                    pa = actor_sub.spawn_actor_from_class(
                        unreal.StaticMeshActor,
                        unreal.Vector(px, py, 160.0 * sz),
                        unreal.Rotator(pitch=rng.uniform(-6, 6), yaw=rng.uniform(0, 360), roll=rng.uniform(-6, 6)),
                    )
                    pa.set_actor_label(f"{name}_Palm_{p:02d}")
                    pa.set_folder_path("Environment/DistantAtolls")
                    pa.static_mesh_component.set_static_mesh(sm_palm)
                    pa.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
                    psc = rng.uniform(1.15, 1.65)
                    pa.set_actor_scale3d(unreal.Vector(psc, psc, psc))

    if is_main_menu:
        # Adjust MenuCamera to frame the flat palm beach & low distant atolls cleanly
        for a in actor_sub.get_all_level_actors():
            if a.get_actor_label() == "MenuCamera":
                gz = island_height_m(82.0, 4.0) * 100.0
                a.set_actor_location(unreal.Vector(8200.0, 400.0, max(180.0, gz + 160.0)), False, True)
                a.set_actor_rotation(unreal.Rotator(pitch=-3.0, yaw=126.0, roll=0.0), False)

    lvl_sub.save_current_level()
    print(f"T55: Updated {map_path} OK | regrounded={regrounded} | removed_old_horizon={len(to_remove)} | flat_atolls={atoll_cnt}")


reimport_flat_terrain()
ground_level_and_flatten_horizon("/Game/SaltHorizon/Maps/L_IslandSlice", is_main_menu=False)
ground_level_and_flatten_horizon("/Game/SaltHorizon/Maps/L_MainMenu", is_main_menu=True)
print("T55: DONE")
