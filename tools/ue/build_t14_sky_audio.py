"""T14: Import tropical audio (surf, wind, sand/water footsteps, consume), build night sky starfield & Day/Night cycle on L_IslandSlice."""
import math
import os
import unreal

asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary
mat_lib = unreal.MaterialEditingLibrary
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

def ensure_dir(path: str):
    if not eal.does_directory_exist(path):
        eal.make_directory(path)

ensure_dir("/Game/SaltHorizon/Audio")
ensure_dir("/Game/SaltHorizon/Sky")

# ---------------------------------------------------------------------------
# 1. Import 9 Procedural WAVs into /Game/SaltHorizon/Audio/
# ---------------------------------------------------------------------------
WAV_DIR = "C:/SaltHorizon/logs/audio_gen"
WAV_NAMES = [
    ("SFX_Ocean_Surf_Loop", True),
    ("SFX_Island_Wind_Loop", True),
    ("SFX_Step_Sand_01", False),
    ("SFX_Step_Sand_02", False),
    ("SFX_Step_Sand_03", False),
    ("SFX_Step_Water_01", False),
    ("SFX_Step_Water_02", False),
    ("SFX_Step_Water_03", False),
    ("SFX_Item_Consume", False),
]

waves = {}
for name, looping in WAV_NAMES:
    src = f"{WAV_DIR}/{name}.wav"
    dest = f"/Game/SaltHorizon/Audio/{name}"
    task = unreal.AssetImportTask()
    task.filename = src
    task.destination_path = "/Game/SaltHorizon/Audio"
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
        print(f"IMPORTED AUDIO {name} (looping={looping})")
    else:
        unreal.log_error(f"Failed to import audio {src}")

# ---------------------------------------------------------------------------
# 2. SoundAttenuation Presets (SA_OceanSurf, SA_IslandWind, SA_Footsteps)
# ---------------------------------------------------------------------------
def make_attenuation(name: str, inner_r: float, falloff: float):
    path = f"/Game/SaltHorizon/Audio/{name}"
    sa = eal.load_asset(path) if eal.does_asset_exist(path) else None
    if not sa:
        sa = asset_tools.create_asset(name, "/Game/SaltHorizon/Audio", unreal.SoundAttenuation, unreal.SoundAttenuationFactory())
    att = sa.get_editor_property("attenuation")
    att.set_editor_property("spatialize", True)
    att.set_editor_property("attenuate", True)
    att.set_editor_property("attenuation_shape", unreal.AttenuationShape.SPHERE)
    att.set_editor_property("attenuation_shape_extents", unreal.Vector(inner_r, 0.0, 0.0))
    att.set_editor_property("falloff_distance", falloff)
    att.set_editor_property("distance_algorithm", unreal.AttenuationDistanceModel.NATURAL_SOUND)
    sa.set_editor_property("attenuation", att)
    eal.save_asset(path, only_if_is_dirty=False)
    print(f"SAVED {name} (inner={inner_r}cm, falloff={falloff}cm)")
    return sa

sa_surf = make_attenuation("SA_OceanSurf", 1600.0, 14000.0)
sa_wind = make_attenuation("SA_IslandWind", 1400.0, 12000.0)
sa_steps = make_attenuation("SA_Footsteps", 120.0, 1800.0)

# ---------------------------------------------------------------------------
# 3. SoundCues for Randomized Footsteps (SC_Step_Sand, SC_Step_Water)
# ---------------------------------------------------------------------------
def make_random_step_cue(cue_name: str, wave_keys: list, sa):
    path = f"/Game/SaltHorizon/Audio/{cue_name}"
    cue = eal.load_asset(path) if eal.does_asset_exist(path) else None
    if not cue:
        cue = asset_tools.create_asset(cue_name, "/Game/SaltHorizon/Audio", unreal.SoundCue, unreal.SoundCueFactoryNew())
    cue.set_editor_property("attenuation_settings", sa)

    mod = unreal.new_object(unreal.SoundNodeModulator, outer=cue)
    mod.set_editor_property("pitch_min", 0.92)
    mod.set_editor_property("pitch_max", 1.08)
    mod.set_editor_property("volume_min", 0.85)
    mod.set_editor_property("volume_max", 1.05)

    rnd = unreal.new_object(unreal.SoundNodeRandom, outer=cue)
    players = []
    for k in wave_keys:
        sw = waves.get(k)
        if not sw:
            continue
        wp = unreal.new_object(unreal.SoundNodeWavePlayer, outer=cue)
        wp.set_editor_property("sound_wave_asset_ptr", sw)
        wp.set_editor_property("looping", False)
        players.append(wp)

    rnd.set_editor_property("child_nodes", players)
    rnd.set_editor_property("weights", [1.0] * len(players))
    mod.set_editor_property("child_nodes", [rnd])
    cue.set_editor_property("first_node", mod)
    eal.save_asset(path, only_if_is_dirty=False)
    print(f"SAVED {cue_name} with {len(players)} variants")
    return cue

sc_sand = make_random_step_cue("SC_Step_Sand", ["SFX_Step_Sand_01", "SFX_Step_Sand_02", "SFX_Step_Sand_03"], sa_steps)
sc_water = make_random_step_cue("SC_Step_Water", ["SFX_Step_Water_01", "SFX_Step_Water_02", "SFX_Step_Water_03"], sa_steps)

# ---------------------------------------------------------------------------
# 4. Night Sky Starfield Texture, MPC_TimeOfDay, and M_SkyStarsDome
# ---------------------------------------------------------------------------
star_tex_path = "/Game/SaltHorizon/Sky/T_NightSky_Stars"
task = unreal.AssetImportTask()
task.filename = "C:/SaltHorizon/logs/sky_gen/T_NightSky_Stars.png"
task.destination_path = "/Game/SaltHorizon/Sky"
task.destination_name = "T_NightSky_Stars"
task.replace_existing = True
task.automated = True
task.save = False
asset_tools.import_asset_tasks([task])
t_stars = eal.load_asset(star_tex_path)
if t_stars:
    t_stars.set_editor_property("srgb", True)
    t_stars.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)
    t_stars.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    t_stars.set_editor_property("address_x", unreal.TextureAddress.TA_WRAP)
    t_stars.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
    eal.save_asset(star_tex_path, only_if_is_dirty=False)
    print("IMPORTED T_NightSky_Stars (no mips, crisp stars)")

# MaterialParameterCollection MPC_TimeOfDay
mpc_path = "/Game/SaltHorizon/Sky/MPC_TimeOfDay"
mpc = eal.load_asset(mpc_path) if eal.does_asset_exist(mpc_path) else None
if not mpc:
    mpc = asset_tools.create_asset("MPC_TimeOfDay", "/Game/SaltHorizon/Sky", unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
p_star = unreal.CollectionScalarParameter()
p_star.set_editor_property("parameter_name", unreal.Name("StarIntensity"))
p_star.set_editor_property("default_value", 0.0)
p_hour = unreal.CollectionScalarParameter()
p_hour.set_editor_property("parameter_name", unreal.Name("TimeOfDayHours"))
p_hour.set_editor_property("default_value", 10.0)
mpc.set_editor_property("scalar_parameters", [p_star, p_hour])
eal.save_asset(mpc_path, only_if_is_dirty=False)
print("SAVED MPC_TimeOfDay (StarIntensity, TimeOfDayHours)")

# M_SkyStarsDome (Additive Unlit Two-Sided sky sphere -> zero daytime cost, razor-sharp Milky Way at night!)
mat_path = "/Game/SaltHorizon/Sky/M_SkyStarsDome"
mat = eal.load_asset(mat_path) if eal.does_asset_exist(mat_path) else None
if mat:
    mat_lib.delete_all_material_expressions(mat)
else:
    mat = asset_tools.create_asset("M_SkyStarsDome", "/Game/SaltHorizon/Sky", unreal.Material, unreal.MaterialFactoryNew())
mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
mat.set_editor_property("two_sided", True)

uv = mat_lib.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -900, 0)
tex = mat_lib.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -660, 0)
tex.set_editor_property("texture", t_stars)
tex.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
mat_lib.connect_material_expressions(uv, "", tex, "UVs")

# Smooth Milky Way + razor-sharp pinpoint stars (zero vertical banding!)
# Raise star peaks slightly with Power(tex, 1.35) so Milky Way stays soft & silky while stars sparkle sharply
c_pow = mat_lib.create_material_expression(mat, unreal.MaterialExpressionConstant, -500, 140)
c_pow.set_editor_property("r", 1.35)
sharp_tex = mat_lib.create_material_expression(mat, unreal.MaterialExpressionPower, -360, 20)
mat_lib.connect_material_expressions(tex, "RGB", sharp_tex, "Base")
mat_lib.connect_material_expressions(c_pow, "", sharp_tex, "Exp")

# CollectionParameter: MPC_TimeOfDay.StarIntensity
cp = mat_lib.create_material_expression(mat, unreal.MaterialExpressionCollectionParameter, -440, 240)
cp.set_editor_property("collection", mpc)
cp.set_editor_property("parameter_name", unreal.Name("StarIntensity"))

boost = mat_lib.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -440, 320)
boost.set_editor_property("parameter_name", "StarEmissiveBoost")
boost.set_editor_property("default_value", 1.45)

star_gain = mat_lib.create_material_expression(mat, unreal.MaterialExpressionMultiply, -200, 260)
mat_lib.connect_material_expressions(cp, "", star_gain, "A")
mat_lib.connect_material_expressions(boost, "", star_gain, "B")

emissive = mat_lib.create_material_expression(mat, unreal.MaterialExpressionMultiply, 80, 40)
mat_lib.connect_material_expressions(sharp_tex, "", emissive, "A")
mat_lib.connect_material_expressions(star_gain, "", emissive, "B")

mat_lib.connect_material_property(emissive, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
mat_lib.recompile_material(mat)
eal.save_asset(mat_path, only_if_is_dirty=False)
print("CREATED M_SkyStarsDome OK")

# ---------------------------------------------------------------------------
# 5. Update L_IslandSlice: Expand Ocean Horizon, Add NightSkyStars, MoonLight, Spatial Audio, Day/Night Sequence
# ---------------------------------------------------------------------------
lvl_sub.load_level("/Game/SaltHorizon/Maps/L_IslandSlice")

# Clean prior T14 actors if re-run
for a in list(actor_sub.get_all_level_actors()):
    lbl = a.get_actor_label()
    if lbl.startswith(("MoonLight", "NightSkyStars", "AmbientSound_Surf", "AmbientSound_Wind", "DayNightSequencer")):
        actor_sub.destroy_actor(a)

sun_actor = None
fog_actor = None
for a in actor_sub.get_all_level_actors():
    lbl = a.get_actor_label()
    if lbl == "OceanSeabed_Far":
        a.set_actor_scale3d(unreal.Vector(30000.0, 30000.0, 1.0))
        print("EXPANDED OceanSeabed_Far")
    elif lbl in ("SunLight_Day", "SunLight"):
        sun_actor = a
        a.light_component.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
        a.light_component.set_editor_property("atmosphere_sun_light", True)
        a.light_component.set_editor_property("atmosphere_sun_light_index", 0)
        print(f"FOUND PRIMARY SUN: {lbl}")
    elif lbl == "SunLight_Sunset":
        # Keep legacy static sunset light disabled so LS_DayNightCycle drives SunLight_Day cleanly
        a.light_component.set_editor_property("intensity", 0.0)
        a.light_component.set_editor_property("atmosphere_sun_light", False)
        a.set_actor_hidden_in_game(True)
    elif lbl in ("ExponentialHeightFog", "HeightFog"):
        fog_actor = a
        print(f"FOUND FOG: {lbl}")

# Add MoonLight (Atmosphere Sun Index 1 — silvery tropical moonlight at night)
moon = actor_sub.spawn_actor_from_class(
    unreal.DirectionalLight,
    unreal.Vector(0.0, 0.0, 600.0),
    unreal.Rotator(pitch=-38.0, yaw=45.0, roll=0.0),
)
moon.set_actor_label("MoonLight")
moon.set_folder_path("Lighting")
mlc = moon.light_component
mlc.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
mlc.set_editor_property("atmosphere_sun_light", True)
mlc.set_editor_property("atmosphere_sun_light_index", 1)
mlc.set_editor_property("intensity", 0.0)  # 0 in daytime, animated to 0.65 at night!
mlc.set_editor_property("light_color", unreal.Color(r=150, g=190, b=255, a=255))
mlc.set_editor_property("cast_shadows", True)
print("ADDED MoonLight (index=1)")

# Add NightSkyStars giant dome (radius ~8km, unshadowed, no collision)
sm_sphere = eal.load_asset("/Engine/BasicShapes/Sphere")
stars_actor = actor_sub.spawn_actor_from_class(
    unreal.StaticMeshActor,
    unreal.Vector(0.0, 0.0, 0.0),
    unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0),
)
stars_actor.set_actor_label("NightSkyStars")
stars_actor.set_folder_path("Lighting")
smc = stars_actor.static_mesh_component
smc.set_static_mesh(sm_sphere)
smc.set_material(0, mat)
smc.set_editor_property("cast_shadow", False)
smc.set_collision_profile_name("NoCollision")
smc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
smc.set_editor_property("generate_overlap_events", False)
stars_actor.set_actor_enable_collision(False)
stars_actor.set_actor_scale3d(unreal.Vector(80000.0, 80000.0, 80000.0))
print("ADDED NightSkyStars dome (40km radius, behind volumetric clouds)")

# Add 6 Spatial Ocean Surf AmbientSound actors around the shoreline & lagoon
surf_coords = [
    (8200.0, 1200.0, 150.0),   # Lagoon NW beach (near PlayerStart)
    (6000.0, 7500.0, 150.0),   # Lagoon NE headland
    (11000.0, -3500.0, 150.0), # South cove beach
    (-11500.0, 2000.0, 150.0), # West surf beach
    (-4000.0, -11500.0, 150.0),# South-West rocky coast
    (1000.0, 11800.0, 150.0),  # North surf shoreline
]
for i, (sx, sy, sz) in enumerate(surf_coords):
    snd = actor_sub.spawn_actor_from_class(unreal.AmbientSound, unreal.Vector(sx, sy, sz), unreal.Rotator(0, 0, 0))
    snd.set_actor_label(f"AmbientSound_Surf_{i:02d}")
    snd.set_folder_path("Audio/Ambience")
    ac = snd.audio_component
    ac.set_sound(waves["SFX_Ocean_Surf_Loop"])
    ac.set_editor_property("attenuation_settings", sa_surf)
    ac.set_editor_property("override_attenuation", False)
    ac.set_editor_property("volume_multiplier", 0.62)
    ac.set_editor_property("auto_activate", True)

# Add 3 Tropical Island Wind AmbientSound actors inland
wind_coords = [
    (0.0, 0.0, 1100.0),       # Hilltop palm canopy
    (-5200.0, 3200.0, 700.0), # West jungle grove
    (3800.0, -4800.0, 650.0), # South palm grove
]
for i, (wx, wy, wz) in enumerate(wind_coords):
    snd = actor_sub.spawn_actor_from_class(unreal.AmbientSound, unreal.Vector(wx, wy, wz), unreal.Rotator(0, 0, 0))
    snd.set_actor_label(f"AmbientSound_Wind_{i:02d}")
    snd.set_folder_path("Audio/Ambience")
    ac = snd.audio_component
    ac.set_sound(waves["SFX_Island_Wind_Loop"])
    ac.set_editor_property("attenuation_settings", sa_wind)
    ac.set_editor_property("override_attenuation", False)
    ac.set_editor_property("volume_multiplier", 0.48)
    ac.set_editor_property("auto_activate", True)

print("PLACED 6 Surf + 3 Wind spatial AmbientSound actors on L_IslandSlice")

# ---------------------------------------------------------------------------
# 6. Create LevelSequence LS_DayNightCycle (20-min full 24h tropical cycle, starts at bright 09:30 morning!)
# ---------------------------------------------------------------------------
seq_path = "/Game/SaltHorizon/Sky/LS_DayNightCycle"
seq = eal.load_asset(seq_path) if eal.does_asset_exist(seq_path) else None
if seq:
    # Clear existing tracks & possessables cleanly so re-run is idempotent
    for t in list(seq.get_tracks()):
        seq.remove_track(t)
    for b in list(seq.get_possessables()):
        b.remove()
else:
    seq = asset_tools.create_asset("LS_DayNightCycle", "/Game/SaltHorizon/Sky", unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
fps = 30
day_seconds = 1200  # 20 minutes per full day-night cycle
total_frames = day_seconds * fps
seq.set_display_rate(unreal.FrameRate(fps, 1))
seq.set_playback_start(0)
seq.set_playback_end(total_frames)

def add_float_keys(channel, keys):
    for frac, val in keys:
        fn = unreal.FrameNumber(int(round(frac * total_frames)))
        channel.add_key(fn, float(val))

# Bind SunLight (pitch rotation + intensity)
if sun_actor:
    sun_bind = seq.add_possessable(sun_actor)
    tf_track = sun_bind.add_track(unreal.MovieScene3DTransformTrack)
    tf_sec = tf_track.add_section()
    tf_sec.set_range(0, total_frames)
    chans = tf_sec.get_all_channels()
    # Channel order in UE5 3DTransform: 0=LocX,1=LocY,2=LocZ, 3=RotX(Roll),4=RotY(Pitch),5=RotZ(Yaw), 6..8=Scale
    # Start at frac=0 (09:30 morning, pitch=-42), noon frac=0.12 (-72), sunset frac=0.38 (-6), midnight frac=0.65 (+55), dawn frac=0.88 (-6), loop to -42!
    loc = sun_actor.get_actor_location()
    for c_idx, v in ((0, loc.x), (1, loc.y), (2, loc.z)):
        add_float_keys(chans[c_idx], [(0.0, v), (1.0, v)])
    add_float_keys(chans[3], [(0.0, 0.0), (1.0, 0.0)])  # Roll
    add_float_keys(chans[4], [
        (0.00, -42.0),  # 09:30 morning
        (0.14, -70.0),  # 12:30 midday zenith
        (0.32, -26.0),  # 16:45 late afternoon
        (0.40, -5.5),   # 18:30 golden sunset
        (0.45, 6.0),    # 19:30 twilight
        (0.65, 55.0),   # 00:00 midnight (sun below horizon)
        (0.84, 6.0),    # 04:30 pre-dawn
        (0.89, -6.5),   # 05:45 golden sunrise
        (1.00, -42.0),  # 09:30 loop
    ])
    add_float_keys(chans[5], [
        (0.00, -145.0),
        (0.40, -108.0),
        (0.89, -172.0),
        (1.00, -145.0),
    ])

    # Bind SunLightComponent intensity
    sl_bind = seq.add_possessable(sun_actor.light_component)
    int_track = sl_bind.add_track(unreal.MovieSceneFloatTrack)
    int_track.set_property_name_and_path("Intensity", "Intensity")
    int_sec = int_track.add_section()
    int_sec.set_range(0, total_frames)
    add_float_keys(int_sec.get_all_channels()[0], [
        (0.00, 11.0),
        (0.14, 12.0),
        (0.35, 8.0),
        (0.40, 4.5),
        (0.44, 0.0),
        (0.85, 0.0),
        (0.89, 4.8),
        (0.95, 9.5),
        (1.00, 11.0),
    ])

# Bind MoonLight intensity (rises at dusk, fades at dawn)
ml_bind = seq.add_possessable(moon.light_component)
m_track = ml_bind.add_track(unreal.MovieSceneFloatTrack)
m_track.set_property_name_and_path("Intensity", "Intensity")
m_sec = m_track.add_section()
m_sec.set_range(0, total_frames)
add_float_keys(m_sec.get_all_channels()[0], [
    (0.00, 0.0),
    (0.42, 0.0),
    (0.48, 0.65),
    (0.65, 0.78),
    (0.82, 0.60),
    (0.88, 0.0),
    (1.00, 0.0),
])

# Bind MPC_TimeOfDay StarIntensity via MovieSceneMaterialParameterCollectionTrack
try:
    mpc_track = seq.add_track(unreal.MovieSceneMaterialParameterCollectionTrack)
    mpc_track.set_editor_property("mpc", mpc)
    mpc_sec = mpc_track.add_section()
    mpc_sec.set_range(0, total_frames)
    mpc_sec.add_scalar_parameter_key(unreal.Name("StarIntensity"), unreal.FrameNumber(0), 0.0)
    mpc_sec.add_scalar_parameter_key(unreal.Name("StarIntensity"), unreal.FrameNumber(int(0.41 * total_frames)), 0.0)
    mpc_sec.add_scalar_parameter_key(unreal.Name("StarIntensity"), unreal.FrameNumber(int(0.47 * total_frames)), 1.0)
    mpc_sec.add_scalar_parameter_key(unreal.Name("StarIntensity"), unreal.FrameNumber(int(0.82 * total_frames)), 1.0)
    mpc_sec.add_scalar_parameter_key(unreal.Name("StarIntensity"), unreal.FrameNumber(int(0.88 * total_frames)), 0.0)
    mpc_sec.add_scalar_parameter_key(unreal.Name("StarIntensity"), unreal.FrameNumber(total_frames), 0.0)
    print("BOUND MPC_TimeOfDay.StarIntensity to LS_DayNightCycle")
except Exception as e:
    unreal.log_warning(f"MPC track note: {e}")

# Bind HeightFog density (misty dawn -> clear tropical day -> warm dusk -> cool night)
if fog_actor:
    fog_bind = seq.add_possessable(fog_actor.component)
    f_track = fog_bind.add_track(unreal.MovieSceneFloatTrack)
    f_track.set_property_name_and_path("FogDensity", "FogDensity")
    f_sec = f_track.add_section()
    f_sec.set_range(0, total_frames)
    add_float_keys(f_sec.get_all_channels()[0], [
        (0.00, 0.0022),
        (0.14, 0.0018),
        (0.40, 0.0032),
        (0.65, 0.0036),
        (0.89, 0.0046),
        (1.00, 0.0022),
    ])

eal.save_asset(seq_path, only_if_is_dirty=False)
print("CREATED LS_DayNightCycle (20-min full 24h loop)")

# Place LevelSequenceActor in L_IslandSlice (auto-play infinite loop)
lsa = actor_sub.spawn_actor_from_class(
    unreal.LevelSequenceActor,
    unreal.Vector(0.0, 0.0, 0.0),
    unreal.Rotator(0.0, 0.0, 0.0),
)
lsa.set_actor_label("DayNightSequencer")
lsa.set_folder_path("Lighting")
lsa.set_sequence(seq)
ps = lsa.get_editor_property("playback_settings")
ps.set_editor_property("auto_play", True)
ps.set_editor_property("loop_count", unreal.MovieSceneSequenceLoopCount(-1))
ps.set_editor_property("play_rate", 1.0)
lsa.set_editor_property("playback_settings", ps)

saved = lvl_sub.save_current_level()
print(f"T14 SKY/DAYNIGHT/AUDIO BUILT & SAVED={saved}")
