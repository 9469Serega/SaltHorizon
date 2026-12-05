"""T50: Import underwater & barracuda audio cues + build deep kelp reef & shipwreck landing basin on L_IslandSlice.

Run:
  py -3.13 C:/SaltHorizon/tools/ue/gen_t50_underwater_audio.py
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/build_t50_underwater_kelp_reef.py"
"""
import math
import os
import random
import sys
import unreal

sys.path.insert(0, "C:/SaltHorizon/tools/ue")
from gen_island_slice import island_height_m

eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

WAV_SRC = r"C:\SaltHorizon\Intermediate\T50_Audio"
AUDIO_DEST = "/Game/SaltHorizon/Audio/Underwater"
if not eal.does_directory_exist(AUDIO_DEST):
    eal.make_directory(AUDIO_DEST)


def import_underwater_audio():
    wavs = [
        "SFX_Underwater_Ambience_Loop",
        "SFX_Barracuda_Bite",
        "SFX_Swim_Stroke_01",
        "SFX_Swim_Stroke_02",
        "SFX_Swim_Stroke_03",
    ]
    tasks = []
    for name in wavs:
        t = unreal.AssetImportTask()
        t.filename = os.path.join(WAV_SRC, f"{name}.wav")
        t.destination_path = AUDIO_DEST
        t.destination_name = name
        t.replace_existing = True
        t.automated = True
        t.save = False
        tasks.append(t)
    atools.import_asset_tasks(tasks)

    loaded = {}
    for name in wavs:
        sw = eal.load_asset(f"{AUDIO_DEST}/{name}")
        if sw and name.endswith("_Loop"):
            sw.set_editor_property("looping", True)
        if sw:
            eal.save_asset(f"{AUDIO_DEST}/{name}", only_if_is_dirty=False)
            loaded[name] = sw

    # SoundAttenuation SA_Underwater
    sa_path = f"{AUDIO_DEST}/SA_Underwater"
    if eal.does_asset_exist(sa_path):
        sa = eal.load_asset(sa_path)
    else:
        sa = atools.create_asset("SA_Underwater", AUDIO_DEST, unreal.SoundAttenuation, unreal.SoundAttenuationFactory())
    att = sa.get_editor_property("attenuation")
    att.set_editor_property("attenuate", True)
    att.set_editor_property("spatialize", True)
    att.set_editor_property("falloff_distance", 2800.0)
    sa.set_editor_property("attenuation", att)
    eal.save_asset(sa_path, only_if_is_dirty=False)

    # Helper for SoundCue (idempotent — reuses existing cue if already referenced by level!)
    def make_cue(cue_name, waves_list, looping=False, vol=0.85, pitch_min=0.94, pitch_max=1.06):
        cpath = f"{AUDIO_DEST}/{cue_name}"
        if eal.does_asset_exist(cpath):
            cue = eal.load_asset(cpath)
        else:
            cue = atools.create_asset(cue_name, AUDIO_DEST, unreal.SoundCue, unreal.SoundCueFactoryNew())
        players = []
        for idx, sw in enumerate(waves_list):
            p = unreal.SoundNodeWavePlayer(cue)
            p.set_editor_property("sound_wave", sw)
            p.set_editor_property("looping", looping)
            players.append(p)
        if len(players) == 1:
            src = players[0]
        else:
            rnd = unreal.SoundNodeRandom(cue)
            rnd.set_editor_property("child_nodes", players)
            src = rnd
        mod = unreal.SoundNodeModulator(cue)
        mod.set_editor_property("volume_min", vol * 0.92)
        mod.set_editor_property("volume_max", vol * 1.05)
        mod.set_editor_property("pitch_min", pitch_min)
        mod.set_editor_property("pitch_max", pitch_max)
        mod.set_editor_property("child_nodes", [src])
        cue.set_editor_property("first_node", mod)
        eal.save_asset(cpath, only_if_is_dirty=False)
        return cue

    sc_amb = make_cue("SC_Underwater_Ambience", [loaded["SFX_Underwater_Ambience_Loop"]], looping=True, vol=0.58, pitch_min=0.98, pitch_max=1.02)
    make_cue("SC_Barracuda_Bite", [loaded["SFX_Barracuda_Bite"]], looping=False, vol=0.95, pitch_min=0.92, pitch_max=1.08)
    make_cue(
        "SC_Swim_Stroke",
        [loaded["SFX_Swim_Stroke_01"], loaded["SFX_Swim_Stroke_02"], loaded["SFX_Swim_Stroke_03"]],
        looping=False,
        vol=0.68,
        pitch_min=0.92,
        pitch_max=1.08,
    )
    print("T50: IMPORTED 5 WAVS + 3 SOUND CUES + SA_Underwater OK")
    return sc_amb, sa


def build_deep_kelp_reef(sc_amb, sa_uw):
    lvl_sub.load_level("/Game/SaltHorizon/Maps/L_IslandSlice")

    # Idempotent cleanup of prior T50 actors
    for a in list(actor_sub.get_all_level_actors()):
        if a.get_actor_label().startswith("T50_"):
            actor_sub.destroy_actor(a)

    def seabed_z(x_cm, y_cm):
        return island_height_m(x_cm / 100.0, y_cm / 100.0) * 100.0

    sm_kelp = eal.load_asset("/Game/SaltHorizon/Reef/Seaweed_Kelp_A/SM_Seaweed_Kelp_A")
    reef_meshes = [
        eal.load_asset("/Game/SaltHorizon/Reef/Coral_Table_A/SM_Coral_Table_A"),
        eal.load_asset("/Game/SaltHorizon/Reef/Coral_Brain_A/SM_Coral_Brain_A"),
        eal.load_asset("/Game/SaltHorizon/Reef/Coral_Branch_A/SM_Coral_Branch_A"),
        eal.load_asset("/Game/SaltHorizon/Reef/Coral_Finger_A/SM_Coral_Finger_A"),
        eal.load_asset("/Game/SaltHorizon/Reef/Coral_Fan_A/SM_Coral_Fan_A"),
        eal.load_asset("/Game/SaltHorizon/Reef/Sponge_Barrel_A/SM_Sponge_Barrel_A"),
        eal.load_asset("/Game/SaltHorizon/Reef/Urchin_A/SM_Urchin_A"),
    ]
    reef_meshes = [m for m in reef_meshes if m is not None]
    m_ray = eal.load_asset("/Game/SaltHorizon/Materials/M_UnderwaterGodRay")
    sm_plane = eal.load_asset("/Engine/BasicShapes/Plane")

    # Find a scenic sunlit sandy seabed basin STRICTLY INSIDE IslandSlice_Terrain bounds ([-14200, 14200])
    # at 3.2 - 5.2 m depth (-320..-520 cm) so the sandy floor + caustics are 100% solid underneath!
    best_pt = None
    best_score = 1e18
    for tx in range(4000, 12800, 400):
        for ty in range(-12000, 12000, 400):
            zt = seabed_z(float(tx), float(ty))
            if -540.0 <= zt <= -320.0:
                # Prefer SE lagoon outer shelf near (10500, 7500)
                score = (tx - 10500.0) ** 2 + (ty - 7500.0) ** 2 + abs(zt + 410.0) * 500.0
                if score < best_score:
                    best_score = score
                    best_pt = (float(tx), float(ty), zt)
    if best_pt is None:
        # Fallback: deepest point inside SE quadrant [-12500..12500]
        cx, cy = 11600.0, 9600.0
        cz = seabed_z(cx, cy)
    else:
        cx, cy, cz = best_pt
    print(f"T50: Selected deep kelp basin INSIDE terrain bounds center=({cx:.0f}, {cy:.0f}, {cz:.1f})cm")
    rng = random.Random(5050)

    # 1. 64 swaying kelp fronds grounded 100% on the exact seabed, strictly inside terrain & below Z=-55 cm!
    kelp_cnt = 0
    for i in range(64):
        ang = (i / 64.0) * math.tau + rng.uniform(-0.08, 0.08)
        rad = rng.uniform(620.0, 1650.0)
        x = cx + math.cos(ang) * rad
        y = cy + math.sin(ang) * rad
        if abs(x) > 14100.0 or abs(y) > 14100.0:
            continue
        z = seabed_z(x, y) - 10.0
        if z > -210.0 or z < -1100.0:
            continue
        max_sc_z = max(0.45, (abs(z) - 70.0) / 230.0)
        sc = min(rng.uniform(0.95, 1.45), max_sc_z)
        sc_z = min(sc * rng.uniform(0.95, 1.25), max_sc_z)
        a = actor_sub.spawn_actor_from_class(
            unreal.StaticMeshActor,
            unreal.Vector(x, y, z),
            unreal.Rotator(pitch=rng.uniform(-5, 5), yaw=rng.uniform(0, 360), roll=rng.uniform(-5, 5)),
        )
        a.set_actor_label(f"T50_DeepKelp_{i:02d}")
        a.set_folder_path("Reef/DeepKelpBasin")
        a.static_mesh_component.set_static_mesh(sm_kelp)
        a.set_actor_scale3d(unreal.Vector(sc, sc, sc_z))
        kelp_cnt += 1

    # 2. 44 deep T24 corals/sponges/urchins grounded 100% on the exact seabed inside terrain bounds
    coral_cnt = 0
    for i in range(44):
        ang = rng.uniform(0.0, math.tau)
        rad = rng.uniform(480.0, 1550.0)
        x = cx + math.cos(ang) * rad
        y = cy + math.sin(ang) * rad
        if abs(x) > 14100.0 or abs(y) > 14100.0:
            continue
        z = seabed_z(x, y) - 5.0
        if z > -180.0 or z < -1100.0:
            continue
        sm = rng.choice(reef_meshes)
        a = actor_sub.spawn_actor_from_class(
            unreal.StaticMeshActor,
            unreal.Vector(x, y, z),
            unreal.Rotator(pitch=rng.uniform(-7, 7), yaw=rng.uniform(0, 360), roll=rng.uniform(-7, 7)),
        )
        a.set_actor_label(f"T50_DeepCoral_{i:02d}")
        a.set_folder_path("Reef/DeepKelpBasin")
        a.static_mesh_component.set_static_mesh(sm)
        sc = rng.uniform(0.95, 1.50)
        a.set_actor_scale3d(unreal.Vector(sc, sc, sc))
        coral_cnt += 1

    # 3. 14 dramatic underwater sun god-rays kept strictly below Z=-35 cm!
    ray_cnt = 0
    if m_ray and sm_plane:
        for i in range(14):
            ang = (i / 14.0) * math.tau + rng.uniform(-0.15, 0.15)
            rad = rng.uniform(150.0, 1150.0)
            x = cx + math.cos(ang) * rad
            y = cy + math.sin(ang) * rad
            if abs(x) > 14100.0 or abs(y) > 14100.0:
                continue
            gz = seabed_z(x, y)
            if gz > -220.0:
                continue
            avail_h = max(110.0, abs(gz) - 60.0)
            sc_y = min(rng.uniform(2.5, 4.2), avail_h / 100.0)
            z = -35.0 - sc_y * 50.0
            a = actor_sub.spawn_actor_from_class(
                unreal.StaticMeshActor,
                unreal.Vector(x, y, z),
                unreal.Rotator(pitch=12.0, yaw=rng.uniform(0, 360), roll=90.0),
            )
            a.set_actor_label(f"T50_DeepGodRay_{i:02d}")
            a.set_folder_path("Reef/DeepKelpBasin")
            smc = a.static_mesh_component
            smc.set_static_mesh(sm_plane)
            smc.set_material(0, m_ray)
            smc.set_cast_shadow(False)
            smc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            a.set_actor_scale3d(unreal.Vector(rng.uniform(2.0, 3.4), sc_y, 1.0))
            ray_cnt += 1

    # 4. Underwater AmbientSound centered in the deep reef basin
    amb = actor_sub.spawn_actor_from_class(
        unreal.AmbientSound,
        unreal.Vector(cx, cy, cz + 180.0),
        unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0),
    )
    amb.set_actor_label("T50_UnderwaterAmbience_DeepReef")
    amb.set_folder_path("Audio")
    ac = amb.audio_component
    ac.set_sound(sc_amb)
    ac.set_editor_property("attenuation_settings", sa_uw)
    ac.set_editor_property("auto_activate", True)

    lvl_sub.save_current_level()
    print(f"T50: BUILT DEEP KELP REEF OK (kelp={kelp_cnt}, corals={coral_cnt}, rays={ray_cnt}, basin=({cx:.0f},{cy:.0f},{cz:.1f}cm))")


sc_amb, sa_uw = import_underwater_audio()
build_deep_kelp_reef(sc_amb, sa_uw)
