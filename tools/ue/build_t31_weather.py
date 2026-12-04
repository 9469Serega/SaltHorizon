"""T31: Build MPC_Weather, weather audio/SoundCues, M_RainSheet, M_LightningBolt, and BP_StormFX."""
import math
import os
import unreal

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()

TEX_SRC = r"C:\SaltHorizon\Intermediate\T31_Weather_Tex"
AUD_SRC = r"C:\SaltHorizon\Intermediate\T31_Weather_Audio"
TEX_DEST = "/Game/SaltHorizon/Materials/Weather/Textures"
MAT_DEST = "/Game/SaltHorizon/Materials/Weather"
AUD_DEST = "/Game/SaltHorizon/Audio/Weather"
SKY_DEST = "/Game/SaltHorizon/Sky"
BP_DEST = "/Game/SaltHorizon/Blueprints"


def import_assets(file_list, dest_path):
    tasks = []
    for fpath in file_list:
        t = unreal.AssetImportTask()
        t.filename = fpath
        t.destination_path = dest_path
        t.replace_existing = True
        t.automated = True
        t.save = True
        tasks.append(t)
    atools.import_asset_tasks(tasks)


def setup_mpc_weather():
    path = f"{SKY_DEST}/MPC_Weather"
    if eal.does_asset_exist(path):
        mpc = eal.load_asset(path)
    else:
        mpc = atools.create_asset("MPC_Weather", SKY_DEST, unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    params = []
    for pname, default_val in [
        ("RainIntensity", 0.0),
        ("WindStrength", 0.2),
        ("Wetness", 0.0),
        ("LightningFlash", 0.0),
    ]:
        sp = unreal.CollectionScalarParameter()
        sp.set_editor_property("parameter_name", unreal.Name(pname))
        sp.set_editor_property("default_value", float(default_val))
        params.append(sp)
    mpc.set_editor_property("scalar_parameters", params)
    eal.save_asset(path, only_if_is_dirty=False)
    print("BUILT MPC_Weather OK")


def setup_textures():
    import_assets(
        [
            os.path.join(TEX_SRC, "T_FX_RainStreaks.png"),
            os.path.join(TEX_SRC, "T_FX_LightningBolt.png"),
        ],
        TEX_DEST,
    )
    t_rain = eal.load_asset(f"{TEX_DEST}/T_FX_RainStreaks")
    t_rain.set_editor_property("srgb", False)
    eal.save_asset(f"{TEX_DEST}/T_FX_RainStreaks", only_if_is_dirty=False)

    t_bolt = eal.load_asset(f"{TEX_DEST}/T_FX_LightningBolt")
    t_bolt.set_editor_property("srgb", False)
    t_bolt.set_editor_property("address_x", unreal.TextureAddress.TA_CLAMP)
    t_bolt.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
    eal.save_asset(f"{TEX_DEST}/T_FX_LightningBolt", only_if_is_dirty=False)
    print("IMPORTED T31 WEATHER TEXTURES OK")


def setup_audio():
    import_assets(
        [
            os.path.join(AUD_SRC, "SFX_Rain_Loop.wav"),
            os.path.join(AUD_SRC, "SFX_Storm_Wind_Loop.wav"),
            os.path.join(AUD_SRC, "SFX_Thunder_01.wav"),
            os.path.join(AUD_SRC, "SFX_Thunder_02.wav"),
        ],
        AUD_DEST,
    )
    for loop_name, cue_name, vol in [
        ("SFX_Rain_Loop", "SC_Rain_Loop", 0.80),
        ("SFX_Storm_Wind_Loop", "SC_Storm_Wind_Loop", 0.78),
    ]:
        sw = eal.load_asset(f"{AUD_DEST}/{loop_name}")
        sw.set_editor_property("looping", True)
        eal.save_asset(f"{AUD_DEST}/{loop_name}", only_if_is_dirty=False)

        cpath = f"{AUD_DEST}/{cue_name}"
        cue = eal.load_asset(cpath) if eal.does_asset_exist(cpath) else atools.create_asset(cue_name, AUD_DEST, unreal.SoundCue, unreal.SoundCueFactoryNew())
        cue.set_editor_property("volume_multiplier", vol)
        wp = unreal.new_object(unreal.SoundNodeWavePlayer, outer=cue)
        wp.set_editor_property("sound_wave_asset_ptr", sw)
        wp.set_editor_property("looping", True)
        cue.set_editor_property("first_node", wp)
        eal.save_asset(cpath, only_if_is_dirty=False)

    # Randomized SC_Thunder (2 distinct claps with pitch variance)
    sw1 = eal.load_asset(f"{AUD_DEST}/SFX_Thunder_01")
    sw2 = eal.load_asset(f"{AUD_DEST}/SFX_Thunder_02")
    tpath = f"{AUD_DEST}/SC_Thunder"
    tcue = eal.load_asset(tpath) if eal.does_asset_exist(tpath) else atools.create_asset("SC_Thunder", AUD_DEST, unreal.SoundCue, unreal.SoundCueFactoryNew())
    tcue.set_editor_property("volume_multiplier", 0.95)
    wp1 = unreal.new_object(unreal.SoundNodeWavePlayer, outer=tcue)
    wp1.set_editor_property("sound_wave_asset_ptr", sw1)
    wp2 = unreal.new_object(unreal.SoundNodeWavePlayer, outer=tcue)
    wp2.set_editor_property("sound_wave_asset_ptr", sw2)
    rnd = unreal.new_object(unreal.SoundNodeRandom, outer=tcue)
    rnd.set_editor_property("child_nodes", [wp1, wp2])
    mod = unreal.new_object(unreal.SoundNodeModulator, outer=tcue)
    mod.set_editor_property("pitch_min", 0.85)
    mod.set_editor_property("pitch_max", 1.12)
    mod.set_editor_property("volume_min", 0.88)
    mod.set_editor_property("volume_max", 1.05)
    mod.set_editor_property("child_nodes", [rnd])
    tcue.set_editor_property("first_node", mod)
    eal.save_asset(tpath, only_if_is_dirty=False)
    print("IMPORTED T31 WEATHER AUDIO & SOUND CUES OK")


def get_or_create_mat(name):
    path = f"{MAT_DEST}/{name}"
    if eal.does_asset_exist(path):
        m = eal.load_asset(path)
        mel.delete_all_material_expressions(m)
    else:
        m = atools.create_asset(name, MAT_DEST, unreal.Material, unreal.MaterialFactoryNew())
    return m, path


def expr(mat, cls, x, y):
    return mel.create_material_expression(mat, cls, x, y)


def build_materials():
    t_rain = eal.load_asset(f"{TEX_DEST}/T_FX_RainStreaks")
    t_bolt = eal.load_asset(f"{TEX_DEST}/T_FX_LightningBolt")

    # 1. M_RainSheet (Translucent, Unlit, Two-Sided, dual fast falling rain + grazing fade)
    m, path = get_or_create_mat("M_RainSheet")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)

    uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1040, -60)
    uv.set_editor_property("u_tiling", 4.8)
    uv.set_editor_property("v_tiling", 2.6)

    pan1 = expr(m, unreal.MaterialExpressionPanner, -820, -200)
    pan1.set_editor_property("speed_x", -0.18)
    pan1.set_editor_property("speed_y", -2.65)
    mel.connect_material_expressions(uv, "", pan1, "Coordinate")

    tr1 = expr(m, unreal.MaterialExpressionTextureSample, -600, -220)
    tr1.set_editor_property("texture", t_rain)
    tr1.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    mel.connect_material_expressions(pan1, "", tr1, "UVs")

    uv2 = expr(m, unreal.MaterialExpressionMultiply, -900, 80)
    uv2.set_editor_property("const_b", 1.45)
    mel.connect_material_expressions(uv, "", uv2, "A")

    pan2 = expr(m, unreal.MaterialExpressionPanner, -720, 80)
    pan2.set_editor_property("speed_x", -0.10)
    pan2.set_editor_property("speed_y", -1.75)
    mel.connect_material_expressions(uv2, "", pan2, "Coordinate")

    tr2 = expr(m, unreal.MaterialExpressionTextureSample, -520, 80)
    tr2.set_editor_property("texture", t_rain)
    tr2.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    mel.connect_material_expressions(pan2, "", tr2, "UVs")

    r2_s = expr(m, unreal.MaterialExpressionMultiply, -320, 80)
    r2_s.set_editor_property("const_b", 0.65)
    mel.connect_material_expressions(tr2, "G", r2_s, "A")

    streaks = expr(m, unreal.MaterialExpressionAdd, -140, -60)
    mel.connect_material_expressions(tr1, "R", streaks, "A")
    mel.connect_material_expressions(r2_s, "", streaks, "B")

    # Grazing-angle fade so crossed rain cards never show a sharp edge
    cam_v = expr(m, unreal.MaterialExpressionCameraVectorWS, -540, 360)
    v_norm = expr(m, unreal.MaterialExpressionVertexNormalWS, -540, 480)
    dot_cn = expr(m, unreal.MaterialExpressionDotProduct, -340, 400)
    mel.connect_material_expressions(cam_v, "", dot_cn, "A")
    mel.connect_material_expressions(v_norm, "", dot_cn, "B")
    abs_cn = expr(m, unreal.MaterialExpressionAbs, -180, 400)
    mel.connect_material_expressions(dot_cn, "", abs_cn, "")
    pow_cn = expr(m, unreal.MaterialExpressionPower, -20, 400)
    pow_cn.set_editor_property("const_exponent", 1.45)
    mel.connect_material_expressions(abs_cn, "", pow_cn, "Base")

    rain_col = expr(m, unreal.MaterialExpressionVectorParameter, 60, -240)
    rain_col.set_editor_property("parameter_name", "RainColor")
    rain_col.set_editor_property("default_value", unreal.LinearColor(0.68, 0.78, 0.88, 1.0))

    em_mul = expr(m, unreal.MaterialExpressionMultiply, 280, -180)
    mel.connect_material_expressions(rain_col, "", em_mul, "A")
    em_b = expr(m, unreal.MaterialExpressionConstant, 100, -100)
    em_b.set_editor_property("r", 0.85)
    mel.connect_material_expressions(em_b, "", em_mul, "B")
    mel.connect_material_property(em_mul, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    rain_int = expr(m, unreal.MaterialExpressionScalarParameter, 40, 220)
    rain_int.set_editor_property("parameter_name", "RainIntensity")
    rain_int.set_editor_property("default_value", 0.85)

    op1 = expr(m, unreal.MaterialExpressionMultiply, 140, 60)
    mel.connect_material_expressions(streaks, "", op1, "A")
    mel.connect_material_expressions(pow_cn, "", op1, "B")

    op2 = expr(m, unreal.MaterialExpressionMultiply, 280, 120)
    mel.connect_material_expressions(op1, "", op2, "A")
    mel.connect_material_expressions(rain_int, "", op2, "B")

    op3 = expr(m, unreal.MaterialExpressionMultiply, 420, 120)
    op3.set_editor_property("const_b", 0.25)
    mel.connect_material_expressions(op2, "", op3, "A")

    op_cl = expr(m, unreal.MaterialExpressionClamp, 560, 120)
    mel.connect_material_expressions(op3, "", op_cl, "")
    mel.connect_material_property(op_cl, "", unreal.MaterialProperty.MP_OPACITY)

    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    print("BUILT M_RainSheet OK")

    # 2. M_LightningBolt (Additive, Unlit, Two-Sided, white-hot branching core + electric cyan-violet halo)
    m, path = get_or_create_mat("M_LightningBolt")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)

    tb = expr(m, unreal.MaterialExpressionTextureSample, -620, 0)
    tb.set_editor_property("texture", t_bolt)
    tb.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)

    c_core = expr(m, unreal.MaterialExpressionConstant3Vector, -420, -240)
    c_core.set_editor_property("constant", unreal.LinearColor(0.95, 0.98, 1.0, 1.0))
    m_core = expr(m, unreal.MaterialExpressionMultiply, -200, -180)
    mel.connect_material_expressions(tb, "R", m_core, "A")
    mel.connect_material_expressions(c_core, "", m_core, "B")
    m_core_b = expr(m, unreal.MaterialExpressionMultiply, -40, -180)
    m_core_b.set_editor_property("const_b", 9.5)
    mel.connect_material_expressions(m_core, "", m_core_b, "A")

    c_halo = expr(m, unreal.MaterialExpressionConstant3Vector, -420, 180)
    c_halo.set_editor_property("constant", unreal.LinearColor(0.40, 0.66, 1.0, 1.0))
    m_halo = expr(m, unreal.MaterialExpressionMultiply, -200, 120)
    mel.connect_material_expressions(tb, "G", m_halo, "A")
    mel.connect_material_expressions(c_halo, "", m_halo, "B")
    m_halo_b = expr(m, unreal.MaterialExpressionMultiply, -40, 120)
    m_halo_b.set_editor_property("const_b", 1.8)
    mel.connect_material_expressions(m_halo, "", m_halo_b, "A")

    b_sum = expr(m, unreal.MaterialExpressionAdd, 120, -20)
    mel.connect_material_expressions(m_core_b, "", b_sum, "A")
    mel.connect_material_expressions(m_halo_b, "", b_sum, "B")

    flash_a = expr(m, unreal.MaterialExpressionScalarParameter, 120, 160)
    flash_a.set_editor_property("parameter_name", "FlashAlpha")
    flash_a.set_editor_property("default_value", 1.0)

    b_out = expr(m, unreal.MaterialExpressionMultiply, 300, 20)
    mel.connect_material_expressions(b_sum, "", b_out, "A")
    mel.connect_material_expressions(flash_a, "", b_out, "B")
    mel.connect_material_property(b_out, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    print("BUILT M_LightningBolt OK")


def build_storm_bp():
    r_pos90 = unreal.MathLibrary.get_right_vector(unreal.Rotator(0.0, 0.0, 90.0))
    upright_roll = 90.0 if r_pos90.z < -0.5 else -90.0

    bp_path = f"{BP_DEST}/BP_StormFX"
    if eal.does_asset_exist(bp_path):
        eal.delete_asset(bp_path)
    factory = unreal.BlueprintFactory()
    factory.set_editor_property("parent_class", unreal.Actor)
    bp = atools.create_asset("BP_StormFX", BP_DEST, unreal.Blueprint, factory)

    sub = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    actor_handle = sub.k2_gather_subobject_data_for_blueprint(bp)[0]

    rp = unreal.AddNewSubobjectParams()
    rp.set_editor_property("parent_handle", actor_handle)
    rp.set_editor_property("new_class", unreal.SceneComponent)
    rp.set_editor_property("blueprint_context", bp)
    root_handle, _ = sub.add_new_subobject(rp)
    sub.rename_subobject(root_handle, unreal.Name("StormRoot"))

    def add_comp(cls, name):
        p = unreal.AddNewSubobjectParams()
        p.set_editor_property("parent_handle", root_handle)
        p.set_editor_property("new_class", cls)
        p.set_editor_property("blueprint_context", bp)
        h, _ = sub.add_new_subobject(p)
        sub.rename_subobject(h, unreal.Name(name))
        data = sub.k2_find_subobject_data_from_handle(h)
        return h, unreal.SubobjectDataBlueprintFunctionLibrary.get_associated_object(data)

    sm_plane = eal.load_asset("/Engine/BasicShapes/Plane")
    m_rain = eal.load_asset(f"{MAT_DEST}/M_RainSheet")
    sc_rain = eal.load_asset(f"{AUD_DEST}/SC_Rain_Loop")
    sc_wind = eal.load_asset(f"{AUD_DEST}/SC_Storm_Wind_Loop")

    # 2 concentric hexagonal rings of vertical rain curtains around origin (near 4.2m, mid 9.0m)
    idx = 0
    for ring_rad, sx, sy, z_off in [(420.0, 7.5, 9.0, 260.0), (920.0, 15.0, 14.0, 420.0)]:
        for i in range(6):
            ang = i * (2.0 * math.pi / 6.0) + (0.26 if ring_rad > 500 else 0.0)
            _, rc = add_comp(unreal.StaticMeshComponent, f"RainCurtain_{idx}")
            rc.set_static_mesh(sm_plane)
            rc.set_material(0, m_rain)
            rc.set_editor_property("relative_location", unreal.Vector(math.cos(ang) * ring_rad, math.sin(ang) * ring_rad, z_off))
            rc.set_editor_property("relative_rotation", unreal.Rotator(pitch=0.0, yaw=math.degrees(ang) + 90.0, roll=upright_roll))
            rc.set_editor_property("relative_scale3d", unreal.Vector(sx, sy, 1.0))
            rc.set_collision_profile_name("NoCollision")
            rc.set_cast_shadow(False)
            idx += 1

    # Looping rain & howling storm-wind AudioComponents (activated when weather transitions to rain/storm)
    _, a_rain = add_comp(unreal.AudioComponent, "RainAudio")
    a_rain.set_sound(sc_rain)
    a_rain.set_editor_property("auto_activate", False)

    _, a_wind = add_comp(unreal.AudioComponent, "StormWindAudio")
    a_wind.set_sound(sc_wind)
    a_wind.set_editor_property("auto_activate", False)

    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    eal.save_asset(bp_path, only_if_is_dirty=False)
    print("BUILT & COMPILED BP_StormFX OK")


setup_mpc_weather()
setup_textures()
setup_audio()
build_materials()
build_storm_bp()
print("ALL T31 WEATHER ASSETS BUILT SUCCESSFULLY")
