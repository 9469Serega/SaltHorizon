"""T27: Import all 13 procedural U2 audio WAVs into /Game/SaltHorizon/Audio/ and build SoundAttenuation & randomized SoundCues."""
import unreal

asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary

WAV_DIR = "C:/SaltHorizon/logs/audio_u2"
AUDIO_DEST = "/Game/SaltHorizon/Audio"

WAV_SPECS = [
    ("SFX_Hook_Throw", False),
    ("SFX_Water_Splash_01", False),
    ("SFX_Water_Splash_02", False),
    ("SFX_Water_Splash_03", False),
    ("SFX_Raft_Build_01", False),
    ("SFX_Raft_Build_02", False),
    ("SFX_Raft_Break", False),
    ("SFX_Raft_Creak_Loop", True),
    ("SFX_Tool_Swing_01", False),
    ("SFX_Tool_Swing_02", False),
    ("SFX_Coconut_Crack", False),
    ("SFX_Fish_Catch", False),
    ("SFX_Debris_Pickup", False),
]

waves = {}
for name, looping in WAV_SPECS:
    dest = f"{AUDIO_DEST}/{name}"
    task = unreal.AssetImportTask()
    task.filename = f"{WAV_DIR}/{name}.wav"
    task.destination_path = AUDIO_DEST
    task.destination_name = name
    task.replace_existing = True
    task.automated = True
    task.save = False
    asset_tools.import_asset_tasks([task])
    sw = eal.load_asset(dest)
    if sw:
        sw.set_editor_property("looping", looping)
        eal.save_asset(dest, only_if_is_dirty=False)
        waves[name] = sw
        print(f"IMPORTED U2 AUDIO {name} (looping={looping})")
    else:
        unreal.log_error(f"Failed to import {name}")


def make_att(name: str, inner_r: float, falloff: float):
    path = f"{AUDIO_DEST}/{name}"
    sa = eal.load_asset(path) if eal.does_asset_exist(path) else None
    if not sa:
        sa = asset_tools.create_asset(name, AUDIO_DEST, unreal.SoundAttenuation, unreal.SoundAttenuationFactory())
    att = sa.get_editor_property("attenuation")
    att.set_editor_property("spatialize", True)
    att.set_editor_property("attenuate", True)
    att.set_editor_property("attenuation_shape", unreal.AttenuationShape.SPHERE)
    att.set_editor_property("attenuation_shape_extents", unreal.Vector(inner_r, 0.0, 0.0))
    att.set_editor_property("falloff_distance", falloff)
    att.set_editor_property("distance_algorithm", unreal.AttenuationDistanceModel.NATURAL_SOUND)
    sa.set_editor_property("attenuation", att)
    eal.save_asset(path, only_if_is_dirty=False)
    print(f"SAVED {name}")
    return sa


sa_action = make_att("SA_GameplayAction", 180.0, 2800.0)
sa_creak = make_att("SA_RaftCreak", 220.0, 1400.0)


def make_cue(cue_name: str, wave_keys: list, sa, pitch_range=(0.93, 1.07)):
    path = f"{AUDIO_DEST}/{cue_name}"
    cue = eal.load_asset(path) if eal.does_asset_exist(path) else None
    if not cue:
        cue = asset_tools.create_asset(cue_name, AUDIO_DEST, unreal.SoundCue, unreal.SoundCueFactoryNew())
    cue.set_editor_property("attenuation_settings", sa)
    mod = unreal.new_object(unreal.SoundNodeModulator, outer=cue)
    mod.set_editor_property("pitch_min", pitch_range[0])
    mod.set_editor_property("pitch_max", pitch_range[1])
    mod.set_editor_property("volume_min", 0.88)
    mod.set_editor_property("volume_max", 1.05)

    players = []
    for k in wave_keys:
        sw = waves.get(k)
        if not sw:
            continue
        wp = unreal.new_object(unreal.SoundNodeWavePlayer, outer=cue)
        wp.set_editor_property("sound_wave_asset_ptr", sw)
        wp.set_editor_property("looping", False)
        players.append(wp)

    if len(players) > 1:
        rnd = unreal.new_object(unreal.SoundNodeRandom, outer=cue)
        rnd.set_editor_property("child_nodes", players)
        rnd.set_editor_property("weights", [1.0] * len(players))
        mod.set_editor_property("child_nodes", [rnd])
    elif players:
        mod.set_editor_property("child_nodes", [players[0]])

    cue.set_editor_property("first_node", mod)
    eal.save_asset(path, only_if_is_dirty=False)
    print(f"SAVED {cue_name} ({len(players)} variants)")
    return cue


make_cue("SC_Water_Splash", ["SFX_Water_Splash_01", "SFX_Water_Splash_02", "SFX_Water_Splash_03"], sa_action)
make_cue("SC_Raft_Build", ["SFX_Raft_Build_01", "SFX_Raft_Build_02"], sa_action)
make_cue("SC_Tool_Swing", ["SFX_Tool_Swing_01", "SFX_Tool_Swing_02"], sa_action, (0.95, 1.08))
make_cue("SC_Hook_Throw", ["SFX_Hook_Throw"], sa_action)
make_cue("SC_Raft_Break", ["SFX_Raft_Break"], sa_action)
make_cue("SC_Coconut_Crack", ["SFX_Coconut_Crack"], sa_action)
make_cue("SC_Fish_Catch", ["SFX_Fish_Catch"], sa_action)
make_cue("SC_Debris_Pickup", ["SFX_Debris_Pickup"], sa_action)
print("T27 U2 AUDIO COMPLETE")
