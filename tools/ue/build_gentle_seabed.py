"""Gentle seabed + more reef (Serhii 2026-12-05: "не такой резкий спуск под водой и добавь под водой больше
растений типа кораллы").
1) reimports SM_IslandSlice_Terrain from the new island_height_m (gen_island_slice.py, OBJ regenerated first),
   keeps the full-detail Nanite fallback (collision = visible sand);
2) moves every prop of the home island by the seabed change under it (old vs new height, both analytic);
3) on L_IslandSlice only (SH_REEF=1): scatters patch reefs of the existing reef models over the new slope.
Run: py -3.13 -c "...write_island_obj(...)" ; tools/ue/run_editor.sh build_gentle_seabed.py seabed [map]"""
import os, sys, math, random
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import importlib, sh_common as C
importlib.reload(C)
import unreal
import island_height_pre_seabed as OLD
import gen_island_slice as NEW
importlib.reload(NEW)

K = 0.55  # T60 terrain XY scale
RADIUS = 26000.0
SKIP_CLASSES = {"WaterZone", "WaterBodyOcean", "SHOceanLevel", "DirectionalLight", "SkyLight", "SkyAtmosphere",
                "VolumetricCloud", "ExponentialHeightFog", "PostProcessVolume", "LevelSequenceActor", "WorldSettings",
                "Brush", "DefaultPhysicsVolume"}
SKIP_LABELS = ("OceanSeabed_Far", "NightSkyStars", "T55_Atoll", "Archipelago_Atoll", "MoonLight", "Sun")
TERRAIN = "/Game/SaltHorizon/Environment/IslandSlice/SM_IslandSlice_Terrain"


def h_old(x, y):
    return OLD.island_height_m(x / (100 * K), y / (100 * K)) * 100.0


def h_new(x, y):
    return NEW.island_height_m(x / (100 * K), y / (100 * K)) * 100.0


def reimport():
    t = unreal.AssetImportTask()
    t.filename = "C:/SaltHorizon/logs/island_gen/SM_IslandSlice_Terrain.obj"
    t.destination_path = "/Game/SaltHorizon/Environment/IslandSlice"
    t.destination_name = "SM_IslandSlice_Terrain"
    t.replace_existing = True; t.replace_existing_settings = False; t.automated = True; t.save = False
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    sm = unreal.load_asset(TERRAIN)
    mat = unreal.load_asset("/Game/SaltHorizon/Materials/M_IslandTerrain")
    if mat: sm.set_material(0, mat)
    bs = sm.get_editor_property("body_setup")
    if bs: bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    ns = sm.get_editor_property("nanite_settings")
    ns.set_editor_property("fallback_target", unreal.NaniteFallbackTarget.PERCENT_TRIANGLES)
    ns.set_editor_property("fallback_percent_triangles", 1.0)
    ns.set_editor_property("fallback_relative_error", 0.0)
    sm.set_editor_property("nanite_settings", ns)
    unreal.EditorAssetLibrary.save_asset(TERRAIN, only_if_is_dirty=False)
    b = sm.get_bounds()
    C.log("SEABED", "terrain reimported, z range", b.origin.z - b.box_extent.z, b.origin.z + b.box_extent.z)


def reground():
    terr = C.terrain_actor()
    moved = 0
    for a in C.actor_sub.get_all_level_actors():
        if a == terr: continue
        cn = a.get_class().get_name(); lbl = a.get_actor_label()
        if cn in SKIP_CLASSES or lbl.startswith(SKIP_LABELS): continue
        l = a.get_actor_location()
        if math.hypot(l.x, l.y) > RADIUS: continue
        d = h_new(l.x, l.y) - h_old(l.x, l.y)
        if abs(d) < 1.0: continue
        a.set_actor_location(unreal.Vector(l.x, l.y, l.z + d), False, False)
        moved += 1
    C.log("SEABED", C.world().get_name(), "props moved with the seabed", moved)


REEF = {
    "table": "/Game/SaltHorizon/Reef/Coral_Table_A/SM_Coral_Table_A",
    "brain": "/Game/SaltHorizon/Reef/Coral_Brain_A/SM_Coral_Brain_A",
    "branch": "/Game/SaltHorizon/Reef/Coral_Branch_A/SM_Coral_Branch_A",
    "finger": "/Game/SaltHorizon/Reef/Coral_Finger_A/SM_Coral_Finger_A",
    "fan": "/Game/SaltHorizon/Reef/Coral_Fan_A/SM_Coral_Fan_A",
    "sponge": "/Game/SaltHorizon/Reef/Sponge_Barrel_A/SM_Sponge_Barrel_A",
    "urchin": "/Game/SaltHorizon/Reef/Urchin_A/SM_Urchin_A",
    "kelp": "/Game/SaltHorizon/Reef/Seaweed_Kelp_A/SM_Seaweed_Kelp_A",
    # T74 species
    "boulder": "/Game/SaltHorizon/Reef/Coral_Boulder_A/SM_Coral_Boulder_A",
    "elkhorn": "/Game/SaltHorizon/Reef/Coral_Elkhorn_A/SM_Coral_Elkhorn_A",
    "pillar": "/Game/SaltHorizon/Reef/Coral_Pillar_A/SM_Coral_Pillar_A",
    "mushroom": "/Game/SaltHorizon/Reef/Coral_Mushroom_A/SM_Coral_Mushroom_A",
    "leather": "/Game/SaltHorizon/Reef/Coral_Leather_A/SM_Coral_Leather_A",
    "searod": "/Game/SaltHorizon/Reef/SeaRod_A/SM_SeaRod_A",
    "tube": "/Game/SaltHorizon/Reef/Sponge_Tube_A/SM_Sponge_Tube_A",
    "anemone": "/Game/SaltHorizon/Reef/Anemone_A/SM_Anemone_A",
    "seagrass": "/Game/SaltHorizon/Reef/Seagrass_A/SM_Seagrass_A",
    "halimeda": "/Game/SaltHorizon/Reef/Halimeda_A/SM_Halimeda_A",
}
# (kind, weight, min depth cm, max depth cm, scale range)
MIX = [("brain", 5, 90, 1600, (0.7, 1.6)), ("branch", 6, 90, 1200, (0.7, 1.5)), ("finger", 5, 90, 1000, (0.7, 1.4)),
       ("table", 3, 150, 1400, (0.7, 1.5)), ("fan", 3, 200, 1800, (0.8, 1.6)), ("sponge", 3, 250, 2000, (0.8, 1.7)),
       ("urchin", 4, 80, 1500, (0.7, 1.3)), ("kelp", 4, 350, 2100, (0.8, 1.4)),
       # T74: boulder / elkhorn / pillar build the reef, the soft ones fill in, mushrooms lie loose
       ("boulder", 5, 100, 1700, (0.7, 1.4)), ("elkhorn", 4, 80, 900, (0.8, 1.4)), ("pillar", 2, 150, 1400, (0.8, 1.3)),
       ("leather", 3, 100, 1400, (0.8, 1.3)), ("searod", 3, 150, 1800, (0.8, 1.4)), ("tube", 3, 200, 2000, (0.8, 1.4)),
       ("anemone", 3, 80, 1200, (0.8, 1.3)), ("mushroom", 3, 100, 1600, (0.8, 1.5))]


def scatter_reef():
    rng = random.Random(20261205)
    meshes = {k: unreal.load_asset(p) for k, p in REEF.items()}
    for old in [a for a in C.actor_sub.get_all_level_actors() if a.get_actor_label().startswith("Reef2_")]:
        C.actor_sub.destroy_actor(old)
    wreck = [a.get_actor_location() for a in C.actor_sub.get_all_level_actors() if a.get_actor_label().startswith("T41_Wreck_")]
    centers = []
    tries = 0
    while len(centers) < 150 and tries < 40000:
        tries += 1
        ang = rng.uniform(0, 2 * math.pi); r = rng.uniform(5500, 12500)
        x, y = r * math.cos(ang), r * math.sin(ang)
        z = h_new(x, y)
        if not (-1700 < z < -120): continue
        if any(math.hypot(x - c[0], y - c[1]) < 650 for c in centers): continue
        if any(math.hypot(x - w.x, y - w.y) < 900 for w in wreck): continue
        centers.append((x, y))
    n = 0
    wsum = sum(m[1] for m in MIX)
    for ci, (cx, cy) in enumerate(centers):
        for j in range(rng.randint(14, 26)):
            x = cx + rng.gauss(0, 260); y = cy + rng.gauss(0, 260)
            z = h_new(x, y); depth = -z
            pick = rng.uniform(0, wsum)
            for kind, wgt, dmin, dmax, sr in MIX:
                pick -= wgt
                if pick <= 0: break
            if not (dmin <= depth <= dmax) or meshes[kind] is None: continue
            s = rng.uniform(*sr)
            a = C.actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x, y, z), unreal.Rotator(rng.uniform(-6, 6), rng.uniform(0, 360), rng.uniform(-6, 6)))
            smc = a.static_mesh_component
            smc.set_static_mesh(meshes[kind])
            a.set_actor_scale3d(unreal.Vector(s, s, s))
            smc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            smc.set_editor_property("cast_shadow", kind in ("table", "kelp"))
            o, e = a.get_actor_bounds(False)
            bottom = o.z - e.z
            top_room = -40.0 - (o.z + e.z)  # keep the top under the surface
            dz = (z - 6.0) - bottom
            if top_room + (-dz) < 0 and o.z + e.z + dz > -40.0:
                C.actor_sub.destroy_actor(a); continue
            a.set_actor_location(unreal.Vector(x, y, a.get_actor_location().z + dz), False, False)
            a.set_actor_label("Reef2_%s_%03d_%02d" % (kind, ci, j))
            a.set_folder_path("Reef/GentleSlope")
            n += 1
    C.log("SEABED", "patch reefs", len(centers), "pieces", n)
    scatter_meadows(meshes)


def scatter_meadows(meshes):
    """Seagrass meadows with Halimeda tufts on the sand between the beach and the reef (T74)."""
    rng = random.Random(20261206)
    n = 0; patches = 0; tries = 0
    while patches < 140 and tries < 30000:
        tries += 1
        ang = rng.uniform(0, 2 * math.pi); r = rng.uniform(4000, 10000)
        cx, cy = r * math.cos(ang), r * math.sin(ang)
        if not (-600 < h_new(cx, cy) < -50): continue
        patches += 1
        for j in range(rng.randint(5, 11)):
            x = cx + rng.gauss(0, 220); y = cy + rng.gauss(0, 220)
            z = h_new(x, y)
            if not (-650 < z < -45): continue
            kind = "halimeda" if rng.random() < 0.3 else "seagrass"
            s = rng.uniform(0.7, 1.3) if kind == "seagrass" else rng.uniform(0.9, 1.6)
            a = C.actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x, y, z - 3.0), unreal.Rotator(rng.uniform(-4, 4), rng.uniform(0, 360), rng.uniform(-4, 4)))
            smc = a.static_mesh_component
            smc.set_static_mesh(meshes[kind])
            a.set_actor_scale3d(unreal.Vector(s, s, s * (0.6 if kind == "seagrass" and z > -120 else 1.0)))
            smc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            smc.set_editor_property("cast_shadow", False)
            a.set_actor_label("Reef2_meadow_%s_%03d_%02d" % (kind, patches, j))
            a.set_folder_path("Reef/Meadows")
            n += 1
    C.log("SEABED", "meadows", patches, "pieces", n)


if os.environ.get("SH_REEF_ONLY") == "1":
    scatter_reef(); C.lvl_sub.save_current_level(); C.log("SEABED", "saved reef"); C.quit_soon(); raise SystemExit
reimport()
if os.environ.get("SH_TERRAIN_ONLY") == "1":
    C.quit_soon(); raise SystemExit
reground()
if os.environ.get("SH_REEF") == "1":
    scatter_reef()
C.lvl_sub.save_current_level()
C.log("SEABED", "saved", C.world().get_name())
C.quit_soon()
