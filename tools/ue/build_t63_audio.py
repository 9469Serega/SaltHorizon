"""T63: import the T63 action/UI WAVs (tools/audio/make_sfx_t63.py) and build randomized SoundCues."""
import unreal
at = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary
WAV = "C:/SaltHorizon/SourceArt/Audio/T63"
A = "/Game/SaltHorizon/Audio"

def imp(name, folder):
    t = unreal.AssetImportTask()
    t.filename = f"{WAV}/{name}.wav"; t.destination_path = folder; t.destination_name = name
    t.replace_existing = True; t.automated = True; t.save = True
    at.import_asset_tasks([t])
    sw = eal.load_asset(f"{folder}/{name}")
    assert sw, name
    return sw

def cue(name, folder, waves, att, vol=1.0, pitch=(0.94, 1.06)):
    path = f"{folder}/{name}"
    c = eal.load_asset(path) if eal.does_asset_exist(path) else at.create_asset(name, folder, unreal.SoundCue, unreal.SoundCueFactoryNew())
    c.set_editor_property("attenuation_settings", att)
    c.set_editor_property("override_attenuation", False)
    c.set_editor_property("volume_multiplier", vol)
    mod = unreal.new_object(unreal.SoundNodeModulator, outer=c)
    mod.set_editor_property("pitch_min", pitch[0]); mod.set_editor_property("pitch_max", pitch[1])
    mod.set_editor_property("volume_min", 0.9); mod.set_editor_property("volume_max", 1.05)
    players = []
    for w in waves:
        wp = unreal.new_object(unreal.SoundNodeWavePlayer, outer=c)
        wp.set_editor_property("sound_wave_asset_ptr", w)
        players.append(wp)
    if len(players) > 1:
        rnd = unreal.new_object(unreal.SoundNodeRandom, outer=c)
        rnd.set_editor_property("child_nodes", players)
        rnd.set_editor_property("weights", [1.0] * len(players))
        mod.set_editor_property("child_nodes", [rnd])
    else:
        mod.set_editor_property("child_nodes", players)
    c.set_editor_property("first_node", mod)
    eal.save_asset(path, only_if_is_dirty=False)
    unreal.log_warning(f"T63: cue {path} ({len(players)} variants)")

sa_steps = eal.load_asset(f"{A}/SA_Footsteps")
sa_act = eal.load_asset(f"{A}/SA_GameplayAction")
ACT = f"{A}/Actions"; UI = f"{A}/UI"
for d in (ACT, UI):
    if not eal.does_directory_exist(d):
        eal.make_directory(d)

def group(prefix, n, folder):
    return [imp(f"{prefix}_{i:02d}", folder) for i in range(1, n + 1)]

cue("SC_Step_Grass", A, group("SFX_Step_Grass", 3, A), sa_steps, 0.8, (0.92, 1.08))
cue("SC_Step_Wood", A, group("SFX_Step_Wood", 3, A), sa_steps, 0.75, (0.92, 1.08))
cue("SC_Step_Rock", A, group("SFX_Step_Rock", 3, A), sa_steps, 0.75, (0.92, 1.08))
cue("SC_Item_Pickup", ACT, group("SFX_Item_Pickup", 3, ACT), sa_act, 0.8)
cue("SC_Chop_Wood", ACT, group("SFX_Chop_Wood", 2, ACT), sa_act, 1.0)
cue("SC_Hit_Stone", ACT, group("SFX_Hit_Stone", 2, ACT), sa_act, 1.0)
cue("SC_Build_Place", ACT, group("SFX_Build_Place", 2, ACT), sa_act, 1.0)
cue("SC_Eat", ACT, [imp("SFX_Eat_Crunch", ACT)], None, 0.8)
cue("SC_Drink", ACT, [imp("SFX_Drink_Gulp", ACT)], None, 0.8)
cue("SC_Harvest_Leaves", ACT, [imp("SFX_Harvest_Leaves", ACT)], sa_act, 0.9)
cue("SC_Dive_Under", ACT, [imp("SFX_Dive_Under", ACT)], None, 0.6, (0.96, 1.04))
cue("SC_Surface_Gasp", ACT, [imp("SFX_Surface_Gasp", ACT)], None, 0.65, (0.96, 1.04))
cue("SC_Craft_Done", ACT, [imp("SFX_Craft_Done", ACT)], None, 0.6, (0.98, 1.02))
cue("SC_UI_Open", UI, [imp("SFX_UI_Open", UI)], None, 0.45, (0.98, 1.02))
cue("SC_UI_Close", UI, [imp("SFX_UI_Close", UI)], None, 0.45, (0.98, 1.02))
cue("SC_UI_Notify", UI, [imp("SFX_UI_Notify", UI)], None, 0.4, (1.0, 1.0))
cue("SC_UI_Click", UI, [imp("SFX_UI_Click_01", UI), imp("SFX_UI_Click_02", UI)], None, 0.25, (0.97, 1.03))
unreal.log_warning("T63: AUDIO DONE")
