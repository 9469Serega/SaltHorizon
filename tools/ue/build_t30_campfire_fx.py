"""T30: Import campfire FX textures & audio, build M_CampfireFlame/M_CampfireEmbers/M_CampfireSmoke, and BP_CampfireFX."""
import math
import os
import unreal

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()

TEX_SRC = r"C:\SaltHorizon\Intermediate\T30_FX_Tex"
AUD_SRC = r"C:\SaltHorizon\Intermediate\T30_Audio"
TEX_DEST = "/Game/SaltHorizon/Materials/FX/Textures"
MAT_DEST = "/Game/SaltHorizon/Materials/FX"
AUD_DEST = "/Game/SaltHorizon/Audio/U3"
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


def setup_textures():
    files = [
        os.path.join(TEX_SRC, "T_FX_FlameNoise.png"),
        os.path.join(TEX_SRC, "T_FX_FlameMask.png"),
        os.path.join(TEX_SRC, "T_FX_EmberBed_D.png"),
        os.path.join(TEX_SRC, "T_FX_EmberBed_E.png"),
        os.path.join(TEX_SRC, "T_FX_SmokeWisp.png"),
    ]
    import_assets(files, TEX_DEST)
    for name, srgb, clamp in [
        ("T_FX_FlameNoise", False, False),
        ("T_FX_FlameMask", False, True),
        ("T_FX_EmberBed_D", True, True),
        ("T_FX_EmberBed_E", True, True),
        ("T_FX_SmokeWisp", False, False),
    ]:
        t = eal.load_asset(f"{TEX_DEST}/{name}")
        t.set_editor_property("srgb", srgb)
        if clamp:
            t.set_editor_property("address_x", unreal.TextureAddress.TA_CLAMP)
            t.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
        eal.save_asset(f"{TEX_DEST}/{name}", only_if_is_dirty=False)
    print("IMPORTED T30 FX TEXTURES OK")


def setup_audio():
    import_assets(
        [
            os.path.join(AUD_SRC, "SFX_Campfire_Loop.wav"),
            os.path.join(AUD_SRC, "SFX_Cook_Sizzle_Loop.wav"),
        ],
        AUD_DEST,
    )

    # Create attenuation SA_Campfire
    sa_path = f"{AUD_DEST}/SA_Campfire"
    if not eal.does_asset_exist(sa_path):
        sa = atools.create_asset("SA_Campfire", AUD_DEST, unreal.SoundAttenuation, unreal.SoundAttenuationFactory())
    else:
        sa = eal.load_asset(sa_path)
    att = sa.get_editor_property("attenuation")
    att.set_editor_property("attenuation_shape_extents", unreal.Vector(140.0, 0.0, 0.0))
    att.set_editor_property("falloff_distance", 1350.0)
    att.set_editor_property("distance_algorithm", unreal.AttenuationDistanceModel.LOGARITHMIC)
    sa.set_editor_property("attenuation", att)
    eal.save_asset(sa_path, only_if_is_dirty=False)

    for wav_name, cue_name, vol in [
        ("SFX_Campfire_Loop", "SC_Campfire_Loop", 0.90),
        ("SFX_Cook_Sizzle_Loop", "SC_Cook_Sizzle_Loop", 0.72),
    ]:
        sw = eal.load_asset(f"{AUD_DEST}/{wav_name}")
        sw.set_editor_property("looping", True)
        sw.set_editor_property("attenuation_settings", sa)
        eal.save_asset(f"{AUD_DEST}/{wav_name}", only_if_is_dirty=False)

        cue_path = f"{AUD_DEST}/{cue_name}"
        if eal.does_asset_exist(cue_path):
            cue = eal.load_asset(cue_path)
        else:
            cue = atools.create_asset(cue_name, AUD_DEST, unreal.SoundCue, unreal.SoundCueFactoryNew())
        cue.set_editor_property("attenuation_settings", sa)
        cue.set_editor_property("volume_multiplier", vol)

        wp = unreal.new_object(unreal.SoundNodeWavePlayer, outer=cue)
        wp.set_editor_property("sound_wave_asset_ptr", sw)
        wp.set_editor_property("looping", True)

        mod = unreal.new_object(unreal.SoundNodeModulator, outer=cue)
        mod.set_editor_property("pitch_min", 0.96)
        mod.set_editor_property("pitch_max", 1.04)
        mod.set_editor_property("volume_min", 0.92)
        mod.set_editor_property("volume_max", 1.05)
        mod.set_editor_property("child_nodes", [wp])

        cue.set_editor_property("first_node", mod)
        eal.save_asset(cue_path, only_if_is_dirty=False)
    print("IMPORTED T30 AUDIO & SOUND CUES OK")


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
    t_noise = eal.load_asset(f"{TEX_DEST}/T_FX_FlameNoise")
    t_mask = eal.load_asset(f"{TEX_DEST}/T_FX_FlameMask")
    t_emb_d = eal.load_asset(f"{TEX_DEST}/T_FX_EmberBed_D")
    t_emb_e = eal.load_asset(f"{TEX_DEST}/T_FX_EmberBed_E")
    t_smoke = eal.load_asset(f"{TEX_DEST}/T_FX_SmokeWisp")

    # 1. M_CampfireFlame (Additive, Unlit, Two-Sided, dual upward-scrolling tongues + breeze flicker)
    m, path = get_or_create_mat("M_CampfireFlame")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)

    uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1100, -100)
    # Primary upward scroll
    pan1 = expr(m, unreal.MaterialExpressionPanner, -880, -240)
    pan1.set_editor_property("speed_x", 0.04)
    pan1.set_editor_property("speed_y", 0.78)
    mel.connect_material_expressions(uv, "", pan1, "Coordinate")

    tex_n1 = expr(m, unreal.MaterialExpressionTextureSample, -660, -260)
    tex_n1.set_editor_property("texture", t_noise)
    tex_n1.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    mel.connect_material_expressions(pan1, "", tex_n1, "UVs")

    # Secondary faster counter-swirl
    uv_mul = expr(m, unreal.MaterialExpressionMultiply, -960, 40)
    uv_mul.set_editor_property("const_b", 1.55)
    mel.connect_material_expressions(uv, "", uv_mul, "A")

    pan2 = expr(m, unreal.MaterialExpressionPanner, -780, 40)
    pan2.set_editor_property("speed_x", -0.14)
    pan2.set_editor_property("speed_y", 0.54)
    mel.connect_material_expressions(uv_mul, "", pan2, "Coordinate")

    tex_n2 = expr(m, unreal.MaterialExpressionTextureSample, -580, 40)
    tex_n2.set_editor_property("texture", t_noise)
    tex_n2.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    mel.connect_material_expressions(pan2, "", tex_n2, "UVs")

    # Combine noise
    n1_w = expr(m, unreal.MaterialExpressionMultiply, -420, -220)
    n1_w.set_editor_property("const_b", 0.65)
    mel.connect_material_expressions(tex_n1, "R", n1_w, "A")

    n2_w = expr(m, unreal.MaterialExpressionMultiply, -420, 40)
    n2_w.set_editor_property("const_b", 0.55)
    mel.connect_material_expressions(tex_n2, "G", n2_w, "A")

    n_sum = expr(m, unreal.MaterialExpressionAdd, -260, -100)
    mel.connect_material_expressions(n1_w, "", n_sum, "A")
    mel.connect_material_expressions(n2_w, "", n_sum, "B")

    # Static flame teardrop silhouette mask
    tex_m = expr(m, unreal.MaterialExpressionTextureSample, -660, 280)
    tex_m.set_editor_property("texture", t_mask)
    tex_m.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    mel.connect_material_expressions(uv, "", tex_m, "UVs")

    # Add steady core bias so flame never disappears completely between noise gaps
    n_bias = expr(m, unreal.MaterialExpressionAdd, -120, -40)
    n_bias.set_editor_property("const_b", 0.28)
    mel.connect_material_expressions(n_sum, "", n_bias, "A")

    masked = expr(m, unreal.MaterialExpressionMultiply, 20, 40)
    mel.connect_material_expressions(n_bias, "", masked, "A")
    mel.connect_material_expressions(tex_m, "R", masked, "B")

    # Crisp edge ramp: Clamp((masked - 0.14) * 1.9, 0, 1)
    sub_e = expr(m, unreal.MaterialExpressionSubtract, 160, 40)
    sub_e.set_editor_property("const_b", 0.14)
    mel.connect_material_expressions(masked, "", sub_e, "A")

    mul_e = expr(m, unreal.MaterialExpressionMultiply, 300, 40)
    mul_e.set_editor_property("const_b", 1.95)
    mel.connect_material_expressions(sub_e, "", mul_e, "A")

    shape_raw = expr(m, unreal.MaterialExpressionClamp, 440, 40)
    mel.connect_material_expressions(mul_e, "", shape_raw, "")

    shape = expr(m, unreal.MaterialExpressionPower, 560, 40)
    shape.set_editor_property("const_exponent", 1.55)
    mel.connect_material_expressions(shape_raw, "", shape, "Base")

    # Color gradient: deep fiery crimson-orange outer -> rich golden-amber core (distinct licking tongues!)
    c_outer = expr(m, unreal.MaterialExpressionVectorParameter, 180, -340)
    c_outer.set_editor_property("parameter_name", "FlameOuterColor")
    c_outer.set_editor_property("default_value", unreal.LinearColor(0.95, 0.08, 0.004, 1.0))

    c_core = expr(m, unreal.MaterialExpressionVectorParameter, 180, -160)
    c_core.set_editor_property("parameter_name", "FlameCoreColor")
    c_core.set_editor_property("default_value", unreal.LinearColor(1.0, 0.56, 0.08, 1.0))

    core_alpha = expr(m, unreal.MaterialExpressionAdd, 300, 240)
    mel.connect_material_expressions(tex_m, "G", core_alpha, "A")
    core_s = expr(m, unreal.MaterialExpressionMultiply, 140, 280)
    core_s.set_editor_property("const_b", 0.30)
    mel.connect_material_expressions(shape, "", core_s, "A")
    mel.connect_material_expressions(core_s, "", core_alpha, "B")

    core_cl = expr(m, unreal.MaterialExpressionClamp, 450, 240)
    mel.connect_material_expressions(core_alpha, "", core_cl, "")

    lerp_col = expr(m, unreal.MaterialExpressionLinearInterpolate, 600, -160)
    mel.connect_material_expressions(c_outer, "", lerp_col, "A")
    mel.connect_material_expressions(c_core, "", lerp_col, "B")
    mel.connect_material_expressions(core_cl, "", lerp_col, "Alpha")

    col_shaped = expr(m, unreal.MaterialExpressionMultiply, 760, -60)
    mel.connect_material_expressions(lerp_col, "", col_shaped, "A")
    mel.connect_material_expressions(shape, "", col_shaped, "B")

    boost = expr(m, unreal.MaterialExpressionScalarParameter, 760, 100)
    boost.set_editor_property("parameter_name", "EmissiveIntensity")
    boost.set_editor_property("default_value", 2.4)

    em_out = expr(m, unreal.MaterialExpressionMultiply, 920, -20)
    mel.connect_material_expressions(col_shaped, "", em_out, "A")
    mel.connect_material_expressions(boost, "", em_out, "B")
    mel.connect_material_property(em_out, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    # Subtle tip sway in WPO (anchored at bottom V=1, free at top V=0)
    tm = expr(m, unreal.MaterialExpressionTime, -200, 520)
    tm_mul = expr(m, unreal.MaterialExpressionMultiply, -40, 520)
    tm_mul.set_editor_property("const_b", 1.75)
    mel.connect_material_expressions(tm, "", tm_mul, "A")
    sn = expr(m, unreal.MaterialExpressionSine, 100, 520)
    mel.connect_material_expressions(tm_mul, "", sn, "")

    mask_v = expr(m, unreal.MaterialExpressionComponentMask, -200, 660)
    mask_v.set_editor_property("r", False)
    mask_v.set_editor_property("g", True)
    mel.connect_material_expressions(uv, "", mask_v, "")
    om_v = expr(m, unreal.MaterialExpressionOneMinus, -40, 660)
    mel.connect_material_expressions(mask_v, "", om_v, "")

    sway_amp = expr(m, unreal.MaterialExpressionMultiply, 240, 560)
    mel.connect_material_expressions(sn, "", sway_amp, "A")
    mel.connect_material_expressions(om_v, "", sway_amp, "B")

    sway_vec = expr(m, unreal.MaterialExpressionConstant3Vector, 240, 720)
    sway_vec.set_editor_property("constant", unreal.LinearColor(4.5, 3.0, 0.0, 1.0))

    wpo = expr(m, unreal.MaterialExpressionMultiply, 460, 600)
    mel.connect_material_expressions(sway_amp, "", wpo, "A")
    mel.connect_material_expressions(sway_vec, "", wpo, "B")
    mel.connect_material_property(wpo, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)

    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    print("BUILT M_CampfireFlame OK")

    # 2. M_CampfireEmbers (Opaque, DefaultLit, breathing incandescent charcoal cracks)
    m, path = get_or_create_mat("M_CampfireEmbers")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)

    td = expr(m, unreal.MaterialExpressionTextureSample, -420, -180)
    td.set_editor_property("texture", t_emb_d)
    mel.connect_material_property(td, "", unreal.MaterialProperty.MP_BASE_COLOR)

    rgh = expr(m, unreal.MaterialExpressionConstant, -180, -40)
    rgh.set_editor_property("r", 0.98)
    mel.connect_material_property(rgh, "", unreal.MaterialProperty.MP_ROUGHNESS)

    spc = expr(m, unreal.MaterialExpressionConstant, -180, 40)
    spc.set_editor_property("r", 0.04)
    mel.connect_material_property(spc, "", unreal.MaterialProperty.MP_SPECULAR)

    te = expr(m, unreal.MaterialExpressionTextureSample, -480, 120)
    te.set_editor_property("texture", t_emb_e)

    tm2 = expr(m, unreal.MaterialExpressionTime, -560, 360)
    tm2_m = expr(m, unreal.MaterialExpressionMultiply, -420, 360)
    tm2_m.set_editor_property("const_b", 0.32)
    mel.connect_material_expressions(tm2, "", tm2_m, "A")
    sn2 = expr(m, unreal.MaterialExpressionSine, -280, 360)
    mel.connect_material_expressions(tm2_m, "", sn2, "")
    sn2_a = expr(m, unreal.MaterialExpressionMultiply, -140, 360)
    sn2_a.set_editor_property("const_b", 0.30)
    mel.connect_material_expressions(sn2, "", sn2_a, "A")
    pulse = expr(m, unreal.MaterialExpressionAdd, 0, 360)
    pulse.set_editor_property("const_b", 0.85)
    mel.connect_material_expressions(sn2_a, "", pulse, "A")

    emb_boost = expr(m, unreal.MaterialExpressionScalarParameter, 0, 220)
    emb_boost.set_editor_property("parameter_name", "EmberGlow")
    emb_boost.set_editor_property("default_value", 9.5)

    p_mul = expr(m, unreal.MaterialExpressionMultiply, 160, 260)
    mel.connect_material_expressions(pulse, "", p_mul, "A")
    mel.connect_material_expressions(emb_boost, "", p_mul, "B")

    em_fin = expr(m, unreal.MaterialExpressionMultiply, 320, 160)
    mel.connect_material_expressions(te, "", em_fin, "A")
    mel.connect_material_expressions(p_mul, "", em_fin, "B")
    mel.connect_material_property(em_fin, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    print("BUILT M_CampfireEmbers OK")

    # 3. M_CampfireSmoke (Translucent, DefaultLit, Two-Sided, soft rising wisps with view-angle fade so crossed planes never show a seam!)
    m, path = get_or_create_mat("M_CampfireSmoke")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    m.set_editor_property("two_sided", True)

    s_col = expr(m, unreal.MaterialExpressionVectorParameter, -160, -180)
    s_col.set_editor_property("parameter_name", "SmokeColor")
    s_col.set_editor_property("default_value", unreal.LinearColor(0.24, 0.22, 0.21, 1.0))
    mel.connect_material_property(s_col, "", unreal.MaterialProperty.MP_BASE_COLOR)

    s_rgh = expr(m, unreal.MaterialExpressionConstant, -160, -20)
    s_rgh.set_editor_property("r", 0.96)
    mel.connect_material_property(s_rgh, "", unreal.MaterialProperty.MP_ROUGHNESS)

    suv = expr(m, unreal.MaterialExpressionTextureCoordinate, -780, 160)
    span = expr(m, unreal.MaterialExpressionPanner, -580, 100)
    span.set_editor_property("speed_x", 0.05)
    span.set_editor_property("speed_y", 0.24)
    mel.connect_material_expressions(suv, "", span, "Coordinate")

    ts_noise = expr(m, unreal.MaterialExpressionTextureSample, -380, 80)
    ts_noise.set_editor_property("texture", t_smoke)
    ts_noise.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    mel.connect_material_expressions(span, "", ts_noise, "UVs")

    ts_mask = expr(m, unreal.MaterialExpressionTextureSample, -380, 300)
    ts_mask.set_editor_property("texture", t_smoke)
    ts_mask.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    mel.connect_material_expressions(suv, "", ts_mask, "UVs")

    sm_m = expr(m, unreal.MaterialExpressionMultiply, -140, 180)
    mel.connect_material_expressions(ts_noise, "R", sm_m, "A")
    mel.connect_material_expressions(ts_mask, "G", sm_m, "B")

    # Edge-on grazing-angle fade: pow(abs(dot(CameraVector, VertexNormalWS)), 1.8) removes crossed-plane seam!
    cam_v = expr(m, unreal.MaterialExpressionCameraVectorWS, -540, 520)
    v_norm = expr(m, unreal.MaterialExpressionVertexNormalWS, -540, 660)
    dot_cn = expr(m, unreal.MaterialExpressionDotProduct, -340, 580)
    mel.connect_material_expressions(cam_v, "", dot_cn, "A")
    mel.connect_material_expressions(v_norm, "", dot_cn, "B")
    abs_cn = expr(m, unreal.MaterialExpressionAbs, -180, 580)
    mel.connect_material_expressions(dot_cn, "", abs_cn, "")
    pow_cn = expr(m, unreal.MaterialExpressionPower, -20, 580)
    pow_cn.set_editor_property("const_exponent", 1.85)
    mel.connect_material_expressions(abs_cn, "", pow_cn, "Base")

    sm_faded = expr(m, unreal.MaterialExpressionMultiply, 140, 260)
    mel.connect_material_expressions(sm_m, "", sm_faded, "A")
    mel.connect_material_expressions(pow_cn, "", sm_faded, "B")

    s_op = expr(m, unreal.MaterialExpressionScalarParameter, 140, 420)
    s_op.set_editor_property("parameter_name", "SmokeOpacity")
    s_op.set_editor_property("default_value", 0.16)

    op_out = expr(m, unreal.MaterialExpressionMultiply, 320, 280)
    mel.connect_material_expressions(sm_faded, "", op_out, "A")
    mel.connect_material_expressions(s_op, "", op_out, "B")
    mel.connect_material_property(op_out, "", unreal.MaterialProperty.MP_OPACITY)

    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    print("BUILT M_CampfireSmoke OK")


def build_campfire_bp():
    # First check exact rotation vector for upright plane where local +Y (V=1, flame base) points DOWN (-Z)
    r_pos90 = unreal.MathLibrary.get_right_vector(unreal.Rotator(0.0, 0.0, 90.0))
    r_neg90 = unreal.MathLibrary.get_right_vector(unreal.Rotator(0.0, 0.0, -90.0))
    print(f"Roll +90 maps +Y to {r_pos90}; Roll -90 maps +Y to {r_neg90}")
    upright_roll = 90.0 if r_pos90.z < -0.5 else -90.0
    print(f"Chosen upright_roll={upright_roll} (puts V=1 base at bottom, V=0 tip at top)")

    bp_path = f"{BP_DEST}/BP_CampfireFX"
    if eal.does_asset_exist(bp_path):
        eal.delete_asset(bp_path)

    factory = unreal.BlueprintFactory()
    factory.set_editor_property("parent_class", unreal.Actor)
    bp = atools.create_asset("BP_CampfireFX", BP_DEST, unreal.Blueprint, factory)

    sub = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    handles = sub.k2_gather_subobject_data_for_blueprint(bp)
    actor_handle = handles[0]

    # Explicitly create a clean SceneComponent root at (0,0,0) scale (1,1,1) so NO mesh becomes root!
    rp = unreal.AddNewSubobjectParams()
    rp.set_editor_property("parent_handle", actor_handle)
    rp.set_editor_property("new_class", unreal.SceneComponent)
    rp.set_editor_property("blueprint_context", bp)
    root_handle, _ = sub.add_new_subobject(rp)
    sub.rename_subobject(root_handle, unreal.Name("CampfireRoot"))

    def add_comp(cls, name):
        p = unreal.AddNewSubobjectParams()
        p.set_editor_property("parent_handle", root_handle)
        p.set_editor_property("new_class", cls)
        p.set_editor_property("blueprint_context", bp)
        h, fail = sub.add_new_subobject(p)
        sub.rename_subobject(h, unreal.Name(name))
        data = sub.k2_find_subobject_data_from_handle(h)
        obj = unreal.SubobjectDataBlueprintFunctionLibrary.get_associated_object(data)
        return h, obj

    sm_plane = eal.load_asset("/Engine/BasicShapes/Plane")
    sm_rock_c = eal.load_asset("/Game/SaltHorizon/Nature/RockCoastal_C/SM_RockCoastal_C")
    sm_rock_d = eal.load_asset("/Game/SaltHorizon/Nature/RockCoastal_D/SM_RockCoastal_D")
    sm_log = eal.load_asset("/Game/SaltHorizon/Nature/Driftwood_A/SM_Driftwood_A")

    m_flame = eal.load_asset(f"{MAT_DEST}/M_CampfireFlame")
    m_embers = eal.load_asset(f"{MAT_DEST}/M_CampfireEmbers")
    m_smoke = eal.load_asset(f"{MAT_DEST}/M_CampfireSmoke")
    sc_fire = eal.load_asset(f"{AUD_DEST}/SC_Campfire_Loop")

    # 1) Stone firepit ring (10 natural cobbles ~22 cm nestled into the sand around 44 cm radius)
    for i in range(10):
        ang = i * (2.0 * math.pi / 10.0) + (0.07 if i % 2 else -0.05)
        rad = 44.0 + (2.5 if i % 2 else -2.0)
        _, rc = add_comp(unreal.StaticMeshComponent, f"Stone_{i}")
        rc.set_static_mesh(sm_rock_d)
        sc = 0.155 + 0.025 * (i % 3)
        rc.set_editor_property("relative_location", unreal.Vector(math.cos(ang) * rad, math.sin(ang) * rad, -4.5))
        rc.set_editor_property("relative_rotation", unreal.Rotator(pitch=float((i * 19) % 14 - 7), yaw=math.degrees(ang) + 90.0, roll=float((i * 11) % 12 - 6)))
        rc.set_editor_property("relative_scale3d", unreal.Vector(sc, sc * 0.94, sc * 0.80))

    # 2) Firewood logs (6 logs resting inside the stone ring & leaning gently onto the ember pile)
    for i in range(6):
        ang = i * (2.0 * math.pi / 6.0) + 0.25
        _, lc = add_comp(unreal.StaticMeshComponent, f"Log_{i}")
        lc.set_static_mesh(sm_log)
        lc.set_editor_property("relative_location", unreal.Vector(math.cos(ang) * 16.0, math.sin(ang) * 16.0, 5.0))
        lc.set_editor_property("relative_rotation", unreal.Rotator(pitch=18.0 + (i % 2) * 5.0, yaw=math.degrees(ang) + 180.0, roll=float((i * 47) % 360)))
        lc.set_editor_property("relative_scale3d", unreal.Vector(0.24, 0.16, 0.16))

    # 3) Lumpy charred ember & ash bed mound (flattened irregular rock mesh -> zero glossy dome!)
    _, ec = add_comp(unreal.StaticMeshComponent, "EmberBed")
    ec.set_static_mesh(sm_rock_c)
    ec.set_material(0, m_embers)
    ec.set_editor_property("relative_location", unreal.Vector(0.0, 0.0, -2.0))
    ec.set_editor_property("relative_scale3d", unreal.Vector(0.16, 0.26, 0.09))
    ec.set_collision_profile_name("NoCollision")
    ec.set_cast_shadow(False)

    # 4) Volumetric 4-plane crossed campfire flame cluster (rich warm licking tongues from 360°)
    flame_specs = [
        (0.0, 0.0, 35.0, 0.0, 0.58, 0.68),
        (0.0, 0.0, 37.0, 60.0, 0.54, 0.74),
        (0.0, 0.0, 34.0, 120.0, 0.56, 0.64),
        (3.0, -2.0, 27.0, 30.0, 0.42, 0.48),
    ]
    for idx, (fx, fy, fz, yaw_deg, sx, sy) in enumerate(flame_specs):
        _, fc = add_comp(unreal.StaticMeshComponent, f"Flame_{idx}")
        fc.set_static_mesh(sm_plane)
        fc.set_material(0, m_flame)
        fc.set_editor_property("relative_location", unreal.Vector(fx, fy, fz))
        fc.set_editor_property("relative_rotation", unreal.Rotator(pitch=0.0, yaw=yaw_deg, roll=upright_roll))
        fc.set_editor_property("relative_scale3d", unreal.Vector(sx, sy, 1.0))
        fc.set_collision_profile_name("NoCollision")
        fc.set_cast_shadow(False)

    # 5) Soft rising smoke plume (2 crossed cards with grazing-angle fade -> 0 seam!)
    for idx, yaw_deg in enumerate([25.0, 115.0]):
        _, smc = add_comp(unreal.StaticMeshComponent, f"Smoke_{idx}")
        smc.set_static_mesh(sm_plane)
        smc.set_material(0, m_smoke)
        smc.set_editor_property("relative_location", unreal.Vector(0.0, 0.0, 108.0))
        smc.set_editor_property("relative_rotation", unreal.Rotator(pitch=0.0, yaw=yaw_deg, roll=upright_roll))
        smc.set_editor_property("relative_scale3d", unreal.Vector(0.92, 1.45, 1.0))
        smc.set_collision_profile_name("NoCollision")
        smc.set_cast_shadow(False)

    # 6) Warm Firelight PointLight (calibrated for UE5 night auto-exposure: rich unclipped golden-orange!)
    _, pl = add_comp(unreal.PointLightComponent, "FireLight")
    pl.set_editor_property("relative_location", unreal.Vector(0.0, 0.0, 44.0))
    pl.set_editor_property("intensity_units", unreal.LightUnits.LUMENS)
    pl.set_editor_property("intensity", 480.0)
    pl.set_editor_property("light_color", unreal.Color(r=255, g=98, b=24, a=255))
    pl.set_editor_property("attenuation_radius", 950.0)
    pl.set_editor_property("source_radius", 24.0)
    pl.set_editor_property("cast_shadows", True)
    pl.set_editor_property("use_temperature", False)

    # 7) Spatial crackling fire AudioComponent
    _, ac = add_comp(unreal.AudioComponent, "FireAudio")
    ac.set_sound(sc_fire)
    ac.set_editor_property("auto_activate", True)
    ac.set_editor_property("relative_location", unreal.Vector(0.0, 0.0, 26.0))

    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    eal.save_asset(bp_path, only_if_is_dirty=False)
    print("BUILT & COMPILED BP_CampfireFX OK")


setup_textures()
setup_audio()
build_materials()
build_campfire_bp()
print("ALL T30 ASSETS BUILT SUCCESSFULLY")
