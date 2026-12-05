"""T44: Import 1K coastal cliff PBR textures and upgrade M_IslandTerrain with true world-space triplanar
projection on jungle & cliff layers + stratified coastal rock on steep slopes (> 32 deg).

Run:
  py -3.13 C:/SaltHorizon/tools/ue/gen_t44_cliff_textures.py
  UnrealEditor-Cmd.exe SaltHorizon.uproject -run=pythonscript -script="C:/SaltHorizon/tools/ue/build_t44_terrain_triplanar.py" -unattended -nullrhi
"""
import os
import unreal

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()

TEX_SRC = r"C:\SaltHorizon\Intermediate\T44_Terrain_Tex"
TEX_DEST = "/Game/SaltHorizon/Materials/Terrain"


def import_cliff_textures():
    tasks = []
    for fn in ["T_Terrain_Cliff_BC.png", "T_Terrain_Cliff_N.png", "T_Terrain_Jungle_BC.png", "T_Terrain_Jungle_N.png"]:
        t = unreal.AssetImportTask()
        t.filename = os.path.join(TEX_SRC, fn)
        t.destination_path = TEX_DEST
        t.replace_existing = True
        t.automated = True
        t.save = False
        tasks.append(t)
    atools.import_asset_tasks(tasks)

    for name, srgb, comp in [
        ("T_Terrain_Cliff_BC", True, unreal.TextureCompressionSettings.TC_DEFAULT),
        ("T_Terrain_Cliff_N", False, unreal.TextureCompressionSettings.TC_NORMALMAP),
        ("T_Terrain_Jungle_BC", True, unreal.TextureCompressionSettings.TC_DEFAULT),
        ("T_Terrain_Jungle_N", False, unreal.TextureCompressionSettings.TC_NORMALMAP),
    ]:
        tex = eal.load_asset(f"{TEX_DEST}/{name}")
        tex.set_editor_property("srgb", srgb)
        tex.set_editor_property("compression_settings", comp)
        if not srgb:
            tex.set_editor_property("flip_green_channel", False)
        eal.save_asset(f"{TEX_DEST}/{name}", only_if_is_dirty=False)
    print("T44: IMPORTED CLIFF + CRISP JUNGLE PBR TEXTURES OK")


def expr(m, cls, x, y):
    return mel.create_material_expression(m, cls, x, y)


def make_mask(m, src, r, g, b, x, y):
    cm = expr(m, unreal.MaterialExpressionComponentMask, x, y)
    cm.set_editor_property("r", r)
    cm.set_editor_property("g", g)
    cm.set_editor_property("b", b)
    mel.connect_material_expressions(src, "", cm, "")
    return cm


def triplanar_sample(m, tex, sampler_type, uv_xy, uv_yz, uv_xz, wx, wy, wz, x0, y0):
    """Sample texture on XY, YZ, XZ planes and blend with normalized triplanar weights (wx, wy, wz)."""
    s_xy = expr(m, unreal.MaterialExpressionTextureSample, x0, y0)
    s_xy.set_editor_property("texture", tex)
    s_xy.set_editor_property("sampler_type", sampler_type)
    mel.connect_material_expressions(uv_xy, "", s_xy, "UVs")

    s_yz = expr(m, unreal.MaterialExpressionTextureSample, x0, y0 + 180)
    s_yz.set_editor_property("texture", tex)
    s_yz.set_editor_property("sampler_type", sampler_type)
    mel.connect_material_expressions(uv_yz, "", s_yz, "UVs")

    s_xz = expr(m, unreal.MaterialExpressionTextureSample, x0, y0 + 360)
    s_xz.set_editor_property("texture", tex)
    s_xz.set_editor_property("sampler_type", sampler_type)
    mel.connect_material_expressions(uv_xz, "", s_xz, "UVs")

    m_xy = expr(m, unreal.MaterialExpressionMultiply, x0 + 220, y0)
    mel.connect_material_expressions(s_xy, "", m_xy, "A")
    mel.connect_material_expressions(wz, "", m_xy, "B")

    m_yz = expr(m, unreal.MaterialExpressionMultiply, x0 + 220, y0 + 180)
    mel.connect_material_expressions(s_yz, "", m_yz, "A")
    mel.connect_material_expressions(wx, "", m_yz, "B")

    m_xz = expr(m, unreal.MaterialExpressionMultiply, x0 + 220, y0 + 360)
    mel.connect_material_expressions(s_xz, "", m_xz, "A")
    mel.connect_material_expressions(wy, "", m_xz, "B")

    a1 = expr(m, unreal.MaterialExpressionAdd, x0 + 380, y0 + 90)
    mel.connect_material_expressions(m_xy, "", a1, "A")
    mel.connect_material_expressions(m_yz, "", a1, "B")

    a2 = expr(m, unreal.MaterialExpressionAdd, x0 + 520, y0 + 180)
    mel.connect_material_expressions(a1, "", a2, "A")
    mel.connect_material_expressions(m_xz, "", a2, "B")
    return a2


def upgrade_material():
    path = "/Game/SaltHorizon/Materials/M_IslandTerrain"
    m = eal.load_asset(path)
    mel.delete_all_material_expressions(m)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)

    t_sand_bc = eal.load_asset(f"{TEX_DEST}/T_Terrain_Sand_BC")
    t_sand_n = eal.load_asset(f"{TEX_DEST}/T_Terrain_Sand_N")
    t_jng_bc = eal.load_asset(f"{TEX_DEST}/T_Terrain_Jungle_BC")
    t_jng_n = eal.load_asset(f"{TEX_DEST}/T_Terrain_Jungle_N")
    t_clf_bc = eal.load_asset(f"{TEX_DEST}/T_Terrain_Cliff_BC")
    t_clf_n = eal.load_asset(f"{TEX_DEST}/T_Terrain_Cliff_N")
    t_caust = eal.load_asset(f"{TEX_DEST}/T_Terrain_Caustics")

    # WorldPosition & component masks for triplanar UVs
    wpos = expr(m, unreal.MaterialExpressionWorldPosition, -2200, 0)
    wxy = make_mask(m, wpos, True, True, False, -1980, -260)
    wyz = make_mask(m, wpos, False, True, True, -1980, -100)
    wxz = make_mask(m, wpos, True, False, True, -1980, 60)
    wz = make_mask(m, wpos, False, False, True, -1980, 260)

    # Triplanar weights from Abs(VertexNormalWS)^4
    vnrm = expr(m, unreal.MaterialExpressionVertexNormalWS, -2200, 520)
    vnrm_z = make_mask(m, vnrm, False, False, True, -1980, 720)
    abs_n = expr(m, unreal.MaterialExpressionAbs, -1980, 520)
    mel.connect_material_expressions(vnrm, "", abs_n, "")

    pow_n = expr(m, unreal.MaterialExpressionPower, -1800, 520)
    pow_n.set_editor_property("const_exponent", 4.0)
    mel.connect_material_expressions(abs_n, "", pow_n, "Base")

    nx = make_mask(m, pow_n, True, False, False, -1620, 440)
    ny = make_mask(m, pow_n, False, True, False, -1620, 520)
    nz = make_mask(m, pow_n, False, False, True, -1620, 600)

    s_xy_w = expr(m, unreal.MaterialExpressionAdd, -1440, 480)
    mel.connect_material_expressions(nx, "", s_xy_w, "A")
    mel.connect_material_expressions(ny, "", s_xy_w, "B")
    s_tot = expr(m, unreal.MaterialExpressionAdd, -1300, 540)
    mel.connect_material_expressions(s_xy_w, "", s_tot, "A")
    mel.connect_material_expressions(nz, "", s_tot, "B")
    s_safe = expr(m, unreal.MaterialExpressionAdd, -1160, 540)
    s_safe.set_editor_property("const_b", 0.0001)
    mel.connect_material_expressions(s_tot, "", s_safe, "A")

    wx = expr(m, unreal.MaterialExpressionDivide, -980, 420)
    mel.connect_material_expressions(nx, "", wx, "A")
    mel.connect_material_expressions(s_safe, "", wx, "B")
    wy = expr(m, unreal.MaterialExpressionDivide, -980, 520)
    mel.connect_material_expressions(ny, "", wy, "A")
    mel.connect_material_expressions(s_safe, "", wy, "B")
    wz_w = expr(m, unreal.MaterialExpressionDivide, -980, 620)
    mel.connect_material_expressions(nz, "", wz_w, "A")
    mel.connect_material_expressions(s_safe, "", wz_w, "B")

    # UV scales: micro (240 cm), cliff (340 cm), macro (940 cm)
    def div_uv(uv, scale, x, y):
        d = expr(m, unreal.MaterialExpressionDivide, x, y)
        d.set_editor_property("const_b", scale)
        mel.connect_material_expressions(uv, "", d, "A")
        return d

    # Tighter 110 cm micro scale for crisp up-close grass/soil/leaf flecks + 220 cm sand ripples + 240 cm cliff
    uv_xy_sand = div_uv(wxy, 220.0, -1640, -390)
    uv_xy_micro = div_uv(wxy, 115.0, -1640, -340)
    uv_xy_macro = div_uv(wxy, 860.0, -1640, -240)
    uv_yz_micro = div_uv(wyz, 130.0, -1640, -120)
    uv_xz_micro = div_uv(wxz, 130.0, -1640, -20)

    uv_xy_clf = div_uv(wxy, 240.0, -1640, 100)
    uv_yz_clf = div_uv(wyz, 240.0, -1640, 180)
    uv_xz_clf = div_uv(wxz, 240.0, -1640, 260)

    # --- 1. SAND (dual-scale XY ripples + normal) ---
    s_bc1 = expr(m, unreal.MaterialExpressionTextureSample, -1200, -780)
    s_bc1.set_editor_property("texture", t_sand_bc)
    mel.connect_material_expressions(uv_xy_sand, "", s_bc1, "UVs")
    s_bc2 = expr(m, unreal.MaterialExpressionTextureSample, -1200, -580)
    s_bc2.set_editor_property("texture", t_sand_bc)
    mel.connect_material_expressions(uv_xy_macro, "", s_bc2, "UVs")
    sand_bc = expr(m, unreal.MaterialExpressionLinearInterpolate, -920, -680)
    sand_bc.set_editor_property("const_alpha", 0.38)
    mel.connect_material_expressions(s_bc1, "", sand_bc, "A")
    mel.connect_material_expressions(s_bc2, "", sand_bc, "B")

    sand_n = expr(m, unreal.MaterialExpressionTextureSample, -1200, -380)
    sand_n.set_editor_property("texture", t_sand_n)
    sand_n.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mel.connect_material_expressions(uv_xy_sand, "", sand_n, "UVs")

    # --- 2. JUNGLE LOAM (TRUE TRIPLANAR BC + NORMAL + macro breakup!) ---
    jng_tri_bc = triplanar_sample(
        m, t_jng_bc, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR,
        uv_xy_micro, uv_yz_micro, uv_xz_micro, wx, wy, wz_w, -1200, -160
    )
    jng_macro = expr(m, unreal.MaterialExpressionTextureSample, -1200, 420)
    jng_macro.set_editor_property("texture", t_jng_bc)
    mel.connect_material_expressions(uv_xy_macro, "", jng_macro, "UVs")

    jng_bc = expr(m, unreal.MaterialExpressionLinearInterpolate, -520, -40)
    jng_bc.set_editor_property("const_alpha", 0.32)
    mel.connect_material_expressions(jng_tri_bc, "", jng_bc, "A")
    mel.connect_material_expressions(jng_macro, "", jng_bc, "B")

    jng_n = triplanar_sample(
        m, t_jng_n, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL,
        uv_xy_micro, uv_yz_micro, uv_xz_micro, wx, wy, wz_w, -1200, 760
    )

    # --- 3. STEEP COASTAL CLIFF ROCK (TRUE TRIPLANAR BC + NORMAL!) ---
    clf_bc = triplanar_sample(
        m, t_clf_bc, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR,
        uv_xy_clf, uv_yz_clf, uv_xz_clf, wx, wy, wz_w, -1200, 1340
    )
    clf_n = triplanar_sample(
        m, t_clf_n, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL,
        uv_xy_clf, uv_yz_clf, uv_xz_clf, wx, wy, wz_w, -1200, 1920
    )

    # --- ORGANIC SAND -> JUNGLE HEIGHT MASK ---
    z_jit = expr(m, unreal.MaterialExpressionSubtract, -520, 320)
    z_jit.set_editor_property("const_b", 0.5)
    mel.connect_material_expressions(jng_macro, "G", z_jit, "A")
    z_jit_s = expr(m, unreal.MaterialExpressionMultiply, -380, 320)
    z_jit_s.set_editor_property("const_b", 260.0)
    mel.connect_material_expressions(z_jit, "", z_jit_s, "A")
    z_org = expr(m, unreal.MaterialExpressionAdd, -240, 320)
    mel.connect_material_expressions(wz, "", z_org, "A")
    mel.connect_material_expressions(z_jit_s, "", z_org, "B")

    # T55 flat tropical cay: wide white coral sand ring (0..135 cm), lush green jungle core above 135..235 cm!
    j_sub = expr(m, unreal.MaterialExpressionSubtract, -100, 320)
    j_sub.set_editor_property("const_b", 135.0)
    mel.connect_material_expressions(z_org, "", j_sub, "A")
    j_div = expr(m, unreal.MaterialExpressionDivide, 40, 320)
    j_div.set_editor_property("const_b", 105.0)
    mel.connect_material_expressions(j_sub, "", j_div, "A")
    m_jng = expr(m, unreal.MaterialExpressionClamp, 180, 320)
    mel.connect_material_expressions(j_div, "", m_jng, "")

    # --- STEEP SLOPE CLIFF MASK (> ~21 deg on dry land Z > 50 cm) ---
    # slope_raw = Clamp((0.935 - vnrm_z) / 0.16, 0, 1)
    sl_sub = expr(m, unreal.MaterialExpressionSubtract, -520, 740)
    sl_sub.set_editor_property("const_a", 0.935)
    mel.connect_material_expressions(vnrm_z, "", sl_sub, "B")
    sl_div = expr(m, unreal.MaterialExpressionDivide, -380, 740)
    sl_div.set_editor_property("const_b", 0.16)
    mel.connect_material_expressions(sl_sub, "", sl_div, "A")
    sl_raw = expr(m, unreal.MaterialExpressionClamp, -240, 740)
    mel.connect_material_expressions(sl_div, "", sl_raw, "")

    # Land mask: Clamp((wz - 35) / 80, 0, 1) so underwater floor stays coral sand
    land_sub = expr(m, unreal.MaterialExpressionSubtract, -520, 900)
    land_sub.set_editor_property("const_b", 35.0)
    mel.connect_material_expressions(wz, "", land_sub, "A")
    land_div = expr(m, unreal.MaterialExpressionDivide, -380, 900)
    land_div.set_editor_property("const_b", 80.0)
    mel.connect_material_expressions(land_sub, "", land_div, "A")
    m_land = expr(m, unreal.MaterialExpressionClamp, -240, 900)
    mel.connect_material_expressions(land_div, "", m_land, "")

    m_cliff = expr(m, unreal.MaterialExpressionMultiply, -60, 820)
    mel.connect_material_expressions(sl_raw, "", m_cliff, "A")
    mel.connect_material_expressions(m_land, "", m_cliff, "B")

    # Blend Sand -> Jungle -> Steep Cliff (BaseColor & Normal)
    bc_sj = expr(m, unreal.MaterialExpressionLinearInterpolate, 120, -240)
    mel.connect_material_expressions(sand_bc, "", bc_sj, "A")
    mel.connect_material_expressions(jng_bc, "", bc_sj, "B")
    mel.connect_material_expressions(m_jng, "", bc_sj, "Alpha")

    dry_bc = expr(m, unreal.MaterialExpressionLinearInterpolate, 320, -160)
    mel.connect_material_expressions(bc_sj, "", dry_bc, "A")
    mel.connect_material_expressions(clf_bc, "", dry_bc, "B")
    mel.connect_material_expressions(m_cliff, "", dry_bc, "Alpha")

    n_sj = expr(m, unreal.MaterialExpressionLinearInterpolate, 120, 620)
    mel.connect_material_expressions(sand_n, "", n_sj, "A")
    mel.connect_material_expressions(jng_n, "", n_sj, "B")
    mel.connect_material_expressions(m_jng, "", n_sj, "Alpha")

    n_fin = expr(m, unreal.MaterialExpressionLinearInterpolate, 340, 740)
    mel.connect_material_expressions(n_sj, "", n_fin, "A")
    mel.connect_material_expressions(clf_n, "", n_fin, "B")
    mel.connect_material_expressions(m_cliff, "", n_fin, "Alpha")
    mel.connect_material_property(n_fin, "", unreal.MaterialProperty.MP_NORMAL)

    # --- WET SHORELINE BAND (Z < 48 cm -> glossy wet coral sand!) ---
    wet_sub = expr(m, unreal.MaterialExpressionSubtract, 120, 440)
    wet_sub.set_editor_property("const_a", 48.0)
    mel.connect_material_expressions(wz, "", wet_sub, "B")
    wet_div = expr(m, unreal.MaterialExpressionDivide, 260, 440)
    wet_div.set_editor_property("const_b", 58.0)
    mel.connect_material_expressions(wet_sub, "", wet_div, "A")
    m_wet = expr(m, unreal.MaterialExpressionClamp, 400, 440)
    mel.connect_material_expressions(wet_div, "", m_wet, "")

    wet_dark = expr(m, unreal.MaterialExpressionMultiply, 500, -240)
    wet_dark.set_editor_property("const_b", 0.56)
    mel.connect_material_expressions(dry_bc, "", wet_dark, "A")

    bc_wet = expr(m, unreal.MaterialExpressionLinearInterpolate, 680, -160)
    mel.connect_material_expressions(dry_bc, "", bc_wet, "A")
    mel.connect_material_expressions(wet_dark, "", bc_wet, "B")
    mel.connect_material_expressions(m_wet, "", bc_wet, "Alpha")

    # Roughness: 0.86 sand / 0.92 jungle / 0.78 rock / 0.17 glossy wet shore
    r_sj = expr(m, unreal.MaterialExpressionLinearInterpolate, 580, 340)
    r_sj.set_editor_property("const_a", 0.86)
    r_sj.set_editor_property("const_b", 0.92)
    mel.connect_material_expressions(m_jng, "", r_sj, "Alpha")

    r_sjc = expr(m, unreal.MaterialExpressionLinearInterpolate, 740, 340)
    r_sjc.set_editor_property("const_b", 0.78)
    mel.connect_material_expressions(r_sj, "", r_sjc, "A")
    mel.connect_material_expressions(m_cliff, "", r_sjc, "Alpha")

    r_fin = expr(m, unreal.MaterialExpressionLinearInterpolate, 900, 380)
    r_fin.set_editor_property("const_b", 0.17)
    mel.connect_material_expressions(r_sjc, "", r_fin, "A")
    mel.connect_material_expressions(m_wet, "", r_fin, "Alpha")
    mel.connect_material_property(r_fin, "", unreal.MaterialProperty.MP_ROUGHNESS)

    # --- SUNLIT MOVING UNDERWATER CAUSTICS ---
    uv_c = div_uv(wxy, 320.0, -1200, -1080)
    pan_c1 = expr(m, unreal.MaterialExpressionPanner, -960, -1160)
    pan_c1.set_editor_property("speed_x", 0.045)
    pan_c1.set_editor_property("speed_y", 0.032)
    mel.connect_material_expressions(uv_c, "", pan_c1, "Coordinate")
    tc1 = expr(m, unreal.MaterialExpressionTextureSample, -720, -1180)
    tc1.set_editor_property("texture", t_caust)
    tc1.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    mel.connect_material_expressions(pan_c1, "", tc1, "UVs")

    pan_c2 = expr(m, unreal.MaterialExpressionPanner, -960, -960)
    pan_c2.set_editor_property("speed_x", -0.035)
    pan_c2.set_editor_property("speed_y", 0.048)
    mel.connect_material_expressions(uv_c, "", pan_c2, "Coordinate")
    tc2 = expr(m, unreal.MaterialExpressionTextureSample, -720, -980)
    tc2.set_editor_property("texture", t_caust)
    tc2.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    mel.connect_material_expressions(pan_c2, "", tc2, "UVs")

    c_comb = expr(m, unreal.MaterialExpressionMax, -480, -1080)
    mel.connect_material_expressions(tc1, "R", c_comb, "A")
    mel.connect_material_expressions(tc2, "R", c_comb, "B")

    uw_top = expr(m, unreal.MaterialExpressionSubtract, -480, -920)
    uw_top.set_editor_property("const_a", -6.0)
    mel.connect_material_expressions(wz, "", uw_top, "B")
    uw_top_d = expr(m, unreal.MaterialExpressionDivide, -320, -920)
    uw_top_d.set_editor_property("const_b", 28.0)
    mel.connect_material_expressions(uw_top, "", uw_top_d, "A")
    uw_mask = expr(m, unreal.MaterialExpressionClamp, -160, -920)
    mel.connect_material_expressions(uw_top_d, "", uw_mask, "")

    c_str = expr(m, unreal.MaterialExpressionMultiply, 40, -1000)
    mel.connect_material_expressions(c_comb, "", c_str, "A")
    mel.connect_material_expressions(uw_mask, "", c_str, "B")

    c_tint = expr(m, unreal.MaterialExpressionConstant3Vector, 40, -1160)
    c_tint.set_editor_property("constant", unreal.LinearColor(0.32, 0.56, 0.52, 1.0))

    c_col = expr(m, unreal.MaterialExpressionMultiply, 240, -1040)
    mel.connect_material_expressions(c_str, "", c_col, "A")
    mel.connect_material_expressions(c_tint, "", c_col, "B")

    bc_fin = expr(m, unreal.MaterialExpressionAdd, 880, -240)
    mel.connect_material_expressions(bc_wet, "", bc_fin, "A")
    mel.connect_material_expressions(c_col, "", bc_fin, "B")
    mel.connect_material_property(bc_fin, "", unreal.MaterialProperty.MP_BASE_COLOR)

    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    print("T44: UPGRADED M_IslandTerrain WITH TRUE TRIPLANAR JUNGLE + STEEP CLIFF ROCK OK")


import_cliff_textures()
upgrade_material()
