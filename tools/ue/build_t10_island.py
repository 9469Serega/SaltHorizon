import json
import os
import unreal

asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
mat_lib = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary

GEN_DIR = "C:/SaltHorizon/logs/island_gen"
ENV_DIR = "/Game/SaltHorizon/Environment/IslandSlice"
MAT_DIR = "/Game/SaltHorizon/Materials"
MAP_PATH = "/Game/SaltHorizon/Maps/L_IslandSlice"

for d in ("/Game/SaltHorizon/Environment", ENV_DIR, MAT_DIR, "/Game/SaltHorizon/Maps"):
    if not eal.does_directory_exist(d):
        eal.make_directory(d)


# ---------------------------------------------------------------------------
# 1. Import seamless textures
# ---------------------------------------------------------------------------
def import_tex(filename: str, asset_name: str, kind: str):
    full_path = f"{ENV_DIR}/{asset_name}"
    task = unreal.AssetImportTask()
    task.filename = os.path.join(GEN_DIR, filename).replace("\\", "/")
    task.destination_path = ENV_DIR
    task.destination_name = asset_name
    task.replace_existing = True
    task.automated = True
    task.save = False
    asset_tools.import_asset_tasks([task])
    tex = eal.load_asset(full_path)
    if kind == "N":
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("flip_green_channel", False)
    elif kind == "MASKS":
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
    eal.save_asset(full_path, only_if_is_dirty=False)
    return tex


t_sand_n = import_tex("T_Island_Sand_N.png", "T_Island_Sand_N", "N")
t_wave_n = import_tex("T_Ocean_Wave_N.png", "T_Ocean_Wave_N", "N")
t_masks = import_tex("T_Island_Masks.png", "T_Island_Masks", "MASKS")
print("ISLAND TEXTURES IMPORTED OK")


# ---------------------------------------------------------------------------
# Helpers for material graph building
# ---------------------------------------------------------------------------
def get_or_new_mat(name: str):
    path = f"{MAT_DIR}/{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    return asset_tools.create_asset(name, MAT_DIR, unreal.Material, unreal.MaterialFactoryNew()), path


def make_const(mat, val: float, x: int, y: int):
    n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionConstant, x, y)
    n.set_editor_property("r", float(val))
    return n


def make_const3(mat, r: float, g: float, b: float, x: int, y: int):
    n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, x, y)
    n.set_editor_property("constant", unreal.LinearColor(r, g, b, 1.0))
    return n


def make_scalar(mat, name: str, val: float, x: int, y: int):
    n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, x, y)
    n.set_editor_property("parameter_name", name)
    n.set_editor_property("default_value", float(val))
    return n


def make_vec(mat, name: str, rgba, x: int, y: int):
    n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, x, y)
    n.set_editor_property("parameter_name", name)
    n.set_editor_property("default_value", unreal.LinearColor(*rgba))
    return n


def make_op(mat, cls, a, a_out, b, b_out, x: int, y: int):
    n = mat_lib.create_material_expression(mat, cls, x, y)
    mat_lib.connect_material_expressions(a, a_out, n, "A")
    mat_lib.connect_material_expressions(b, b_out, n, "B")
    return n


def make_lerp(mat, a, a_out, b, b_out, alpha, alpha_out, x: int, y: int):
    n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionLinearInterpolate, x, y)
    mat_lib.connect_material_expressions(a, a_out, n, "A")
    mat_lib.connect_material_expressions(b, b_out, n, "B")
    mat_lib.connect_material_expressions(alpha, alpha_out, n, "Alpha")
    return n


def make_mask(mat, src, src_out, r=False, g=False, b=False, a=False, x=0, y=0):
    n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionComponentMask, x, y)
    n.set_editor_property("r", r)
    n.set_editor_property("g", g)
    n.set_editor_property("b", b)
    n.set_editor_property("a", a)
    mat_lib.connect_material_expressions(src, src_out, n, "")
    return n


def make_range01(mat, val_node, val_out, low: float, high: float, x: int, y: int):
    """saturate((val - low) / (high - low))"""
    sub = make_op(mat, unreal.MaterialExpressionSubtract, val_node, val_out, make_const(mat, low, x - 260, y + 60), "", x - 140, y)
    div = make_op(mat, unreal.MaterialExpressionDivide, sub, "", make_const(mat, max(0.001, high - low), x - 140, y + 70), "", x - 20, y)
    sat = mat_lib.create_material_expression(mat, unreal.MaterialExpressionSaturate, x + 90, y)
    mat_lib.connect_material_expressions(div, "", sat, "")
    return sat


# ---------------------------------------------------------------------------
# 2. Build M_IslandTerrain (wet/dry white sand, tropical grass, cliff rock, underwater caustics)
# ---------------------------------------------------------------------------
def build_island_terrain_material():
    mat, path = get_or_new_mat("M_IslandTerrain")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    try:
        mat.set_editor_property("used_with_nanite", True)
    except Exception:
        pass

    wpos = mat_lib.create_material_expression(mat, unreal.MaterialExpressionWorldPosition, -1600, 0)
    wxy = make_mask(mat, wpos, "", r=True, g=True, x=-1400, y=-60)
    wz = make_mask(mat, wpos, "", b=True, x=-1400, y=100)

    vnorm = mat_lib.create_material_expression(mat, unreal.MaterialExpressionVertexNormalWS, -1600, 320)
    nz = make_mask(mat, vnorm, "", b=True, x=-1400, y=320)

    # World UVs
    uv_micro = make_op(mat, unreal.MaterialExpressionDivide, wxy, "", make_const(mat, 380.0, -1350, -160), "", -1200, -120)
    uv_macro = make_op(mat, unreal.MaterialExpressionDivide, wxy, "", make_const(mat, 3600.0, -1350, -240), "", -1200, -240)

    # Macro noise sample (T_Island_Masks.R)
    tex_macro = mat_lib.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -1000, -260)
    tex_macro.set_editor_property("texture", t_masks)
    tex_macro.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    mat_lib.connect_material_expressions(uv_macro, "", tex_macro, "UVs")

    # Micro sand ripple normal sample
    tex_sand_n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -1000, -40)
    tex_sand_n.set_editor_property("texture", t_sand_n)
    tex_sand_n.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mat_lib.connect_material_expressions(uv_micro, "", tex_sand_n, "UVs")
    mat_lib.connect_material_property(tex_sand_n, "RGB", unreal.MaterialProperty.MP_NORMAL)

    # Perturbed height for natural wavy biome borders: wz + (macro.R - 0.5) * 140 cm
    macro_off = make_op(mat, unreal.MaterialExpressionSubtract, tex_macro, "R", make_const(mat, 0.5, -860, -180), "", -740, -180)
    h_jitter = make_op(mat, unreal.MaterialExpressionMultiply, macro_off, "", make_const(mat, 140.0, -740, -100), "", -600, -140)
    wz_noisy = make_op(mat, unreal.MaterialExpressionAdd, wz, "", h_jitter, "", -460, 40)

    # Masks:
    # dry_mask: 0 below +15cm (wet shoreline), 1 above +55cm (dry sun-baked coral sand)
    dry_mask = make_range01(mat, wz, "", 10.0, 58.0, -820, 140)
    # grass_mask: 0 below +210cm, 1 above +360cm (lush tropical inland grass)
    grass_mask = make_range01(mat, wz_noisy, "", 210.0, 360.0, -820, 280)
    # cliff_mask: steep slope (nz < 0.80 -> 1, nz > 0.90 -> 0)
    not_cliff = make_range01(mat, nz, "", 0.76, 0.90, -820, 420)
    cliff_mask = mat_lib.create_material_expression(mat, unreal.MaterialExpressionOneMinus, -600, 420)
    mat_lib.connect_material_expressions(not_cliff, "", cliff_mask, "")

    # Colors (calibrated for 11 lux ACES tropical sunlight — rich & natural, not washed out)
    c_wet_sand = make_vec(mat, "WetSandColor", (0.38, 0.34, 0.25, 1.0), -600, -560)
    c_dry_sand_a = make_vec(mat, "DrySandColorA", (0.64, 0.58, 0.44, 1.0), -600, -440)
    c_dry_sand_b = make_vec(mat, "DrySandColorB", (0.50, 0.45, 0.34, 1.0), -600, -340)
    c_dry_sand = make_lerp(mat, c_dry_sand_a, "", c_dry_sand_b, "", tex_macro, "R", -380, -390)

    c_sand = make_lerp(mat, c_wet_sand, "", c_dry_sand, "", dry_mask, "", -200, -450)

    # Underwater seabed stays bright white coral sand so SingleLayerWater shines luminous turquoise!
    c_seabed = make_vec(mat, "SeabedSandColor", (0.74, 0.70, 0.56, 1.0), -600, -680)
    above_water = make_range01(mat, wz, "", -45.0, 5.0, -820, -660)
    c_sand_water = make_lerp(mat, c_seabed, "", c_sand, "", above_water, "", -40, -520)

    # Lush deep tropical jungle floor & mottled soil/moss grass (macro + mid breakup so hill isn't flat green)
    uv_mid = make_op(mat, unreal.MaterialExpressionDivide, wxy, "", make_const(mat, 850.0, -1350, -320), "", -1200, -320)
    tex_mid = mat_lib.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -1000, -380)
    tex_mid.set_editor_property("texture", t_masks)
    tex_mid.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    mat_lib.connect_material_expressions(uv_mid, "", tex_mid, "UVs")

    c_grass_a = make_vec(mat, "JungleGrassA", (0.045, 0.095, 0.020, 1.0), -600, -240)
    c_grass_b = make_vec(mat, "JungleGrassB", (0.115, 0.145, 0.038, 1.0), -600, -140)
    c_soil = make_vec(mat, "JungleSoilColor", (0.110, 0.088, 0.048, 1.0), -600, -40)
    c_grass_m = make_lerp(mat, c_grass_a, "", c_grass_b, "", tex_macro, "R", -360, -190)
    c_grass = make_lerp(mat, c_grass_m, "", c_soil, "", tex_mid, "G", -180, -140)

    # Blend sand -> grass
    c_land = make_lerp(mat, c_sand_water, "", c_grass, "", grass_mask, "", 120, -320)

    # Blend weathered volcanic-limestone cliff rock on steep slopes
    c_cliff = make_vec(mat, "CliffRockColor", (0.16, 0.15, 0.13, 1.0), -200, 320)
    c_base = make_lerp(mat, c_land, "", c_cliff, "", cliff_mask, "", 280, -160)

    # Animated Underwater Caustics on shallow seabed (-450cm < Z < -2cm)!
    time_n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionTime, -1400, 620)
    c_speed = make_op(mat, unreal.MaterialExpressionMultiply, time_n, "", make_const(mat, 0.055, -1260, 680), "", -1140, 640)
    uv_c_base = make_op(mat, unreal.MaterialExpressionDivide, wxy, "", make_const(mat, 520.0, -1260, 560), "", -1140, 540)
    uv_c_anim = make_op(mat, unreal.MaterialExpressionAdd, uv_c_base, "", c_speed, "", -980, 580)
    tex_caust = mat_lib.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -820, 580)
    tex_caust.set_editor_property("texture", t_masks)
    tex_caust.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    mat_lib.connect_material_expressions(uv_c_anim, "", tex_caust, "UVs")

    # Underwater mask: 1 below Z=-8cm, 0 above Z=0cm; fade out deeper than -550cm
    under_raw = make_range01(mat, wz, "", -12.0, 2.0, -820, 740)
    under_mask = mat_lib.create_material_expression(mat, unreal.MaterialExpressionOneMinus, -600, 740)
    mat_lib.connect_material_expressions(under_raw, "", under_mask, "")
    shallow_fade = make_range01(mat, wz, "", -550.0, -120.0, -820, 860)
    caust_env = make_op(mat, unreal.MaterialExpressionMultiply, under_mask, "", shallow_fade, "", -420, 780)
    caust_amt = make_op(mat, unreal.MaterialExpressionMultiply, tex_caust, "B", caust_env, "", -240, 660)
    caust_col = make_op(mat, unreal.MaterialExpressionMultiply, caust_amt, "", make_const3(mat, 0.40, 0.72, 0.76, -240, 760), "", -40, 680)

    c_final = make_op(mat, unreal.MaterialExpressionAdd, c_base, "", caust_col, "", 440, -120)
    mat_lib.connect_material_property(c_final, "", unreal.MaterialProperty.MP_BASE_COLOR)

    # Roughness: wet glistening shoreline (0.24) vs dry sand/grass/rock (0.86)
    # Wet band only near waterline (-20..+55cm)
    r_shore = make_lerp(mat, make_const(mat, 0.24, -180, 120), "", make_const(mat, 0.87, -180, 200), "", dry_mask, "", 60, 160)
    r_final = make_lerp(mat, make_const(mat, 0.86, 60, 260), "", r_shore, "", above_water, "", 240, 200)
    mat_lib.connect_material_property(r_final, "", unreal.MaterialProperty.MP_ROUGHNESS)

    mat_lib.connect_material_property(make_const(mat, 0.0, 240, 320), "", unreal.MaterialProperty.MP_METALLIC)
    mat_lib.connect_material_property(make_const(mat, 0.42, 240, 400), "", unreal.MaterialProperty.MP_SPECULAR)

    mat_lib.recompile_material(mat)
    eal.save_asset(path, only_if_is_dirty=False)
    print("CREATED M_IslandTerrain OK")
    return mat


# ---------------------------------------------------------------------------
# 3. Build M_OceanTropical (UE 5.8 SingleLayerWater + Turquoise Absorption + Surf Foam + Ripples)
# ---------------------------------------------------------------------------
def build_ocean_material():
    mat, path = get_or_new_mat("M_OceanTropical")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
    mat.set_editor_property("two_sided", False)

    wpos = mat_lib.create_material_expression(mat, unreal.MaterialExpressionWorldPosition, -1600, 0)
    wxy = make_mask(mat, wpos, "", r=True, g=True, x=-1400, y=0)
    time_n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionTime, -1600, 220)

    # Layer 1 & 2 scrolling wave normals (non-harmonic scales + swapped axes on layer 2 -> zero tiling!)
    uv1_base = make_op(mat, unreal.MaterialExpressionDivide, wxy, "", make_const(mat, 1350.0, -1350, -80), "", -1200, -40)
    pan1 = make_op(mat, unreal.MaterialExpressionMultiply, time_n, "", make_const3(mat, 0.024, 0.014, 0.0, -1350, 180), "", -1180, 160)
    pan1_xy = make_mask(mat, pan1, "", r=True, g=True, x=-1020, y=160)
    uv1 = make_op(mat, unreal.MaterialExpressionAdd, uv1_base, "", pan1_xy, "", -880, 20)

    # Swap X/Y on layer 2 and scale by 2830cm to completely break any directional pattern
    wx_s = make_mask(mat, wpos, "", r=True, x=-1400, y=-260)
    wy_s = make_mask(mat, wpos, "", g=True, x=-1400, y=-180)
    wyx = mat_lib.create_material_expression(mat, unreal.MaterialExpressionAppendVector, -1280, -220)
    mat_lib.connect_material_expressions(wy_s, "", wyx, "A")
    mat_lib.connect_material_expressions(wx_s, "", wyx, "B")
    uv2_base = make_op(mat, unreal.MaterialExpressionDivide, wyx, "", make_const(mat, 2830.0, -1240, -320), "", -1120, -220)
    pan2 = make_op(mat, unreal.MaterialExpressionMultiply, time_n, "", make_const3(mat, -0.015, 0.021, 0.0, -1350, 280), "", -1180, 280)
    pan2_xy = make_mask(mat, pan2, "", r=True, g=True, x=-1020, y=280)
    uv2 = make_op(mat, unreal.MaterialExpressionAdd, uv2_base, "", pan2_xy, "", -880, -140)

    n1 = mat_lib.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -680, -20)
    n1.set_editor_property("texture", t_wave_n)
    n1.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mat_lib.connect_material_expressions(uv1, "", n1, "UVs")

    n2 = mat_lib.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -680, -240)
    n2.set_editor_property("texture", t_wave_n)
    n2.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mat_lib.connect_material_expressions(uv2, "", n2, "UVs")

    # Layer 3: ultra-wide macro ocean swell for silky zero-tiling horizon
    uv3_base = make_op(mat, unreal.MaterialExpressionDivide, wxy, "", make_const(mat, 8900.0, -1240, -420), "", -1120, -380)
    uv3 = make_op(mat, unreal.MaterialExpressionAdd, uv3_base, "", pan2_xy, "", -880, -360)
    n3 = mat_lib.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -680, -440)
    n3.set_editor_property("texture", t_wave_n)
    n3.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mat_lib.connect_material_expressions(uv3, "", n3, "UVs")

    # Distance fade: close-up crisp waves -> distant silky macro swell (eliminates horizon grid!)
    px_d = mat_lib.create_material_expression(mat, unreal.MaterialExpressionPixelDepth, -1000, 580)
    dist_fade = make_range01(mat, px_d, "", 2500.0, 22000.0, -680, -560)

    n_close = make_lerp(mat, n1, "RGB", n2, "RGB", make_const(mat, 0.48, -460, -80), "", -420, -140)
    n_blend = make_lerp(mat, n_close, "", n3, "RGB", dist_fade, "", -300, -240)
    w_str_near = make_scalar(mat, "WaveNormalStrength", 0.36, -340, -40)
    w_str_far = make_const(mat, 0.08, -340, 30)
    w_str = make_lerp(mat, w_str_near, "", w_str_far, "", dist_fade, "", -200, -40)
    n_flat = make_lerp(mat, make_const3(mat, 0.0, 0.0, 1.0, -200, -200), "", n_blend, "", w_str, "", -60, -140)
    mat_lib.connect_material_property(n_flat, "", unreal.MaterialProperty.MP_NORMAL)

    # Water depth for shoreline & rock surf foam: SceneDepthWithoutWater - PixelDepth
    sd_ww = mat_lib.create_material_expression(mat, unreal.MaterialExpressionSceneDepthWithoutWater, -1000, 480)
    water_depth = make_op(mat, unreal.MaterialExpressionSubtract, sd_ww, "", px_d, "", -780, 520)

    # Foam zone: organic lacy surf edge under 95 cm depth
    foam_dist = make_scalar(mat, "ShoreFoamDepth", 95.0, -780, 620)
    foam_norm = make_op(mat, unreal.MaterialExpressionDivide, water_depth, "", foam_dist, "", -600, 560)
    foam_sat = mat_lib.create_material_expression(mat, unreal.MaterialExpressionSaturate, -460, 560)
    mat_lib.connect_material_expressions(foam_norm, "", foam_sat, "")
    foam_inv = mat_lib.create_material_expression(mat, unreal.MaterialExpressionOneMinus, -320, 560)
    mat_lib.connect_material_expressions(foam_sat, "", foam_inv, "")

    uv_f_base = make_op(mat, unreal.MaterialExpressionDivide, wxy, "", make_const(mat, 560.0, -1100, 740), "", -940, 720)
    uv_f = make_op(mat, unreal.MaterialExpressionAdd, uv_f_base, "", pan1_xy, "", -780, 720)
    tex_foam = mat_lib.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -620, 720)
    tex_foam.set_editor_property("texture", t_masks)
    tex_foam.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    mat_lib.connect_material_expressions(uv_f, "", tex_foam, "UVs")

    foam_edge = make_op(mat, unreal.MaterialExpressionMultiply, foam_inv, "", foam_inv, "", -180, 520)
    foam_lacy = make_op(mat, unreal.MaterialExpressionMultiply, foam_inv, "", tex_foam, "G", -180, 680)
    foam_sum = make_op(mat, unreal.MaterialExpressionAdd, foam_edge, "", foam_lacy, "", -20, 600)
    foam_mask = mat_lib.create_material_expression(mat, unreal.MaterialExpressionSaturate, 120, 600)
    mat_lib.connect_material_expressions(foam_sum, "", foam_mask, "")

    c_water_base = make_const3(mat, 0.01, 0.035, 0.045, 80, -340)
    c_foam = make_vec(mat, "FoamColor", (0.94, 0.97, 0.99, 1.0), 80, -240)
    c_out = make_lerp(mat, c_water_base, "", c_foam, "", foam_mask, "", 280, -260)
    mat_lib.connect_material_property(c_out, "", unreal.MaterialProperty.MP_BASE_COLOR)

    r_out = make_lerp(mat, make_scalar(mat, "WaterRoughness", 0.035, 80, 40), "", make_const(mat, 0.62, 80, 120), "", foam_mask, "", 280, 60)
    mat_lib.connect_material_property(r_out, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mat_lib.connect_material_property(make_const(mat, 0.0, 280, 160), "", unreal.MaterialProperty.MP_METALLIC)
    mat_lib.connect_material_property(make_const(mat, 0.65, 280, 240), "", unreal.MaterialProperty.MP_SPECULAR)

    # SingleLayerWater Material Output: vivid electric-turquoise shallows over white coral sand + deep cobalt offshore!
    slw = mat_lib.create_material_expression(mat, unreal.MaterialExpressionSingleLayerWaterMaterialOutput, 280, 380)
    scat = make_vec(mat, "ScatteringCoefficients", (0.010, 0.095, 0.125, 1.0), 0, 340)
    absorp = make_vec(mat, "AbsorptionCoefficients", (0.34, 0.052, 0.022, 1.0), 0, 460)
    phase_g = make_scalar(mat, "PhaseG", 0.25, 0, 560)
    mat_lib.connect_material_expressions(scat, "", slw, "ScatteringCoefficients")
    mat_lib.connect_material_expressions(absorp, "", slw, "AbsorptionCoefficients")
    mat_lib.connect_material_expressions(phase_g, "", slw, "PhaseG")

    # Gentle long-wavelength ocean swell WPO (UE Sine has period=1.0 -> 0.00004 = 250m gentle swell, zero corduroy!)
    wx = make_mask(mat, wpos, "", r=True, x=-1200, y=940)
    wy = make_mask(mat, wpos, "", g=True, x=-1200, y=1040)
    p_x = make_op(mat, unreal.MaterialExpressionMultiply, wx, "", make_const(mat, 0.000042, -1060, 980), "", -920, 940)
    p_y = make_op(mat, unreal.MaterialExpressionMultiply, wy, "", make_const(mat, 0.000028, -1060, 1080), "", -920, 1040)
    p_xy = make_op(mat, unreal.MaterialExpressionAdd, p_x, "", p_y, "", -760, 980)
    t_w = make_op(mat, unreal.MaterialExpressionMultiply, time_n, "", make_const(mat, 0.16, -920, 1140), "", -760, 1100)
    p_tot = make_op(mat, unreal.MaterialExpressionAdd, p_xy, "", t_w, "", -600, 1020)
    s_w = mat_lib.create_material_expression(mat, unreal.MaterialExpressionSine, -440, 1020)
    mat_lib.connect_material_expressions(p_tot, "", s_w, "")
    w_amp = make_op(mat, unreal.MaterialExpressionMultiply, s_w, "", make_scalar(mat, "SwellAmplitudeCm", 4.5, -440, 1120), "", -260, 1040)
    wpo = make_op(mat, unreal.MaterialExpressionMultiply, w_amp, "", make_const3(mat, 0.0, 0.0, 1.0, -260, 1160), "", -60, 1060)
    mat_lib.connect_material_property(wpo, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)

    mat_lib.recompile_material(mat)
    eal.save_asset(path, only_if_is_dirty=False)
    print("CREATED M_OceanTropical OK")
    return mat


m_terrain = build_island_terrain_material()
m_ocean = build_ocean_material()

# ---------------------------------------------------------------------------
# 4. Import SM_IslandSlice_Terrain.obj (exact cm, Nanite + Complex-as-Simple collision)
# ---------------------------------------------------------------------------
sm_path = f"{ENV_DIR}/SM_IslandSlice_Terrain"
opts = unreal.FbxImportUI()
opts.import_mesh = True
opts.import_textures = False
opts.import_materials = False
opts.import_as_skeletal = False
opts.mesh_type_to_import = unreal.FBXImportType.FBXIT_STATIC_MESH
opts.automated_import_should_detect_type = False
sm_data = opts.static_mesh_import_data
sm_data.combine_meshes = True
sm_data.import_uniform_scale = 1.0
sm_data.convert_scene = False
sm_data.auto_generate_collision = False
sm_data.build_nanite = True
sm_data.generate_lightmap_u_vs = False

task = unreal.AssetImportTask()
task.filename = os.path.join(GEN_DIR, "SM_IslandSlice_Terrain.obj").replace("\\", "/")
task.destination_path = ENV_DIR
task.destination_name = "SM_IslandSlice_Terrain"
task.replace_existing = True
task.replace_existing_settings = True
task.automated = True
task.save = False
task.options = opts

asset_tools.import_asset_tasks([task])
sm_island = eal.load_asset(sm_path)
if not sm_island:
    raise RuntimeError("Failed to import SM_IslandSlice_Terrain.obj!")

# Check bounds to verify axis orientation!
b = sm_island.get_bounds()
print(f"ISLAND MESH BOUNDS: origin=({b.origin.x:.0f},{b.origin.y:.0f},{b.origin.z:.0f}) extent=({b.box_extent.x:.0f},{b.box_extent.y:.0f},{b.box_extent.z:.0f})")

# Enforce Nanite & Complex-as-Simple collision for exact walking on sand/hills
ns = sm_island.get_editor_property("nanite_settings")
ns.set_editor_property("enabled", True)
sm_island.set_editor_property("nanite_settings", ns)

bs = sm_island.get_editor_property("body_setup")
if bs:
    bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
sm_island.set_material(0, m_terrain)
eal.save_asset(sm_path, only_if_is_dirty=False)
print("IMPORTED SM_IslandSlice_Terrain OK")

# ---------------------------------------------------------------------------
# 5. Assemble /Game/SaltHorizon/Maps/L_IslandSlice
# ---------------------------------------------------------------------------
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

lvl_sub.new_level(MAP_PATH)
for a in list(actor_sub.get_all_level_actors()):
    actor_sub.destroy_actor(a)

# Spawn Island Terrain
# Check if OBJ importer rotated Z/Y (if extent.z > extent.y, rotate Pitch/Roll to fix!)
terrain_rot = unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0)
if b.box_extent.z > b.box_extent.y * 2.0:
    print("OBJ imported Y-up -> applying Roll=+90 to restore Z-up!")
    terrain_rot = unreal.Rotator(pitch=0.0, yaw=0.0, roll=90.0)

terr_actor = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0), terrain_rot)
terr_actor.set_actor_label("IslandSlice_Terrain")
terr_actor.set_folder_path("Terrain")
terr_actor.static_mesh_component.set_static_mesh(sm_island)
terr_actor.static_mesh_component.set_material(0, m_terrain)

# Deep seabed horizon plane at Z=-1850cm (8km x 8km) so SingleLayerWater always has a seabed depth
plane_mesh = unreal.load_asset("/Engine/BasicShapes/Plane.Plane")
seabed_far = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, -1850.0), unreal.Rotator(0, 0, 0))
seabed_far.set_actor_label("OceanSeabed_Far")
seabed_far.set_folder_path("Terrain")
seabed_far.static_mesh_component.set_static_mesh(plane_mesh)
seabed_far.static_mesh_component.set_material(0, m_terrain)
seabed_far.set_actor_scale3d(unreal.Vector(8000.0, 8000.0, 1.0))

# WaterZone + WaterBodyCustom (high-res S_WaterPlane_256 covering 4km x 4km ocean to horizon!) + ASHOceanLevel
wz = actor_sub.spawn_actor_from_class(unreal.WaterZone, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
wz.set_actor_label("WaterZone_Ocean")
wz.set_folder_path("Ocean")

wp_mesh = unreal.load_asset("/Water/Meshes/S_WaterPlane_256.S_WaterPlane_256")
wb = actor_sub.spawn_actor_from_class(unreal.WaterBodyCustom, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
wb.set_actor_label("Ocean_Tropical")
wb.set_folder_path("Ocean")
for c in wb.get_components_by_class(unreal.StaticMeshComponent):
    if c.get_name() == "CustomMeshComponent":
        c.set_static_mesh(wp_mesh)
        c.set_material(0, m_ocean)
        c.set_cast_shadow(False)
wbc = wb.get_water_body_component()
if wbc:
    wbc.set_water_material(m_ocean)
# S_WaterPlane_256 is 256 cm wide -> scale 1600 = 4096m (4.1 km ocean!)
wb.set_actor_scale3d(unreal.Vector(1600.0, 1600.0, 1.0))

# ASHOceanLevel for C++ swimming, diving & buoyancy (Z = 0.0)
ocean_lvl = actor_sub.spawn_actor_from_class(unreal.SHOceanLevel, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
ocean_lvl.set_actor_label("SHOceanLevel")
ocean_lvl.set_folder_path("Ocean")

# --- SKY, SUN & TROPICAL ATMOSPHERE ---
sun_day = actor_sub.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 2000), unreal.Rotator(pitch=-48.0, yaw=-38.0, roll=0.0))
sun_day.set_actor_label("SunLight_Day")
sun_day.set_folder_path("Lighting")
dlc = sun_day.light_component
dlc.set_mobility(unreal.ComponentMobility.MOVABLE)
dlc.set_intensity(11.0)
dlc.set_use_temperature(True)
dlc.set_temperature(5900.0)
dlc.set_editor_property("atmosphere_sun_light", True)
dlc.set_editor_property("atmosphere_sun_light_index", 0)
dlc.set_editor_property("cast_shadows", True)
dlc.set_editor_property("volumetric_scattering_intensity", 1.0)

sun_sunset = actor_sub.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 2000), unreal.Rotator(pitch=-7.5, yaw=-130.0, roll=0.0))
sun_sunset.set_actor_label("SunLight_Sunset")
sun_sunset.set_folder_path("Lighting")
slc = sun_sunset.light_component
slc.set_mobility(unreal.ComponentMobility.MOVABLE)
slc.set_intensity(7.5)
slc.set_use_temperature(True)
slc.set_temperature(3100.0)
slc.set_editor_property("atmosphere_sun_light", True)
slc.set_editor_property("atmosphere_sun_light_index", 0)
slc.set_editor_property("cast_shadows", True)
slc.set_editor_property("volumetric_scattering_intensity", 1.6)
slc.set_editor_property("affects_world", False)
sun_sunset.set_is_temporarily_hidden_in_editor(True)
sun_sunset.set_actor_hidden_in_game(True)

sky_atm = actor_sub.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0))
sky_atm.set_actor_label("SkyAtmosphere")
sky_atm.set_folder_path("Lighting")

sky_light = actor_sub.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 2200))
sky_light.set_actor_label("SkyLight")
sky_light.set_folder_path("Lighting")
sky_lc = sky_light.light_component
sky_lc.set_mobility(unreal.ComponentMobility.MOVABLE)
sky_lc.set_editor_property("real_time_capture", True)
sky_lc.set_intensity(1.0)

clouds = actor_sub.spawn_actor_from_class(unreal.VolumetricCloud, unreal.Vector(0, 0, 0))
clouds.set_actor_label("VolumetricCloud")
clouds.set_folder_path("Lighting")
cloud_mat = unreal.load_asset("/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud_Inst.m_SimpleVolumetricCloud_Inst")
if cloud_mat:
    clouds.get_component_by_class(unreal.VolumetricCloudComponent).set_material(cloud_mat)

fog = actor_sub.spawn_actor_from_class(unreal.ExponentialHeightFog, unreal.Vector(0, 0, 0))
fog.set_actor_label("ExponentialHeightFog")
fog.set_folder_path("Lighting")
fc = fog.component
fc.set_fog_density(0.0045)
fc.set_start_distance(16000.0)
fc.set_fog_height_falloff(0.18)

ppv = actor_sub.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0))
ppv.set_actor_label("PostProcessVolume_Global")
ppv.set_folder_path("Lighting")
ppv.set_editor_property("unbound", True)
pps = ppv.get_editor_property("settings")
pps.set_editor_property("override_auto_exposure_min_brightness", True)
pps.set_editor_property("auto_exposure_min_brightness", 0.35)
pps.set_editor_property("override_auto_exposure_max_brightness", True)
pps.set_editor_property("auto_exposure_max_brightness", 2.4)
ppv.set_editor_property("settings", pps)

# --- POPULATE ISLAND FROM DETERMINISTIC LAYOUT ---
with open(os.path.join(GEN_DIR, "island_layout.json"), "r", encoding="utf-8") as f:
    layout = json.load(f)

mesh_cache = {}
def load_sm(cat: str, name: str):
    key = f"{cat}/{name}"
    if key not in mesh_cache:
        mesh_cache[key] = eal.load_asset(f"/Game/SaltHorizon/{cat}/{name}/SM_{name}")
    return mesh_cache[key]

# Palms
for i, p in enumerate(layout["palms"]):
    sm = load_sm("Nature", p["variant"])
    if not sm:
        continue
    a = actor_sub.spawn_actor_from_class(
        unreal.StaticMeshActor,
        unreal.Vector(p["x"], p["y"], p["z"]),
        unreal.Rotator(pitch=p["pitch"], yaw=p["yaw"], roll=p["roll"]),
    )
    a.set_actor_label(f"{p['variant']}_{i:02d}")
    a.set_folder_path("Foliage/Palms")
    a.static_mesh_component.set_static_mesh(sm)
    a.set_actor_scale3d(unreal.Vector(p["scale"], p["scale"], p["scale"]))

# Bushes
sm_bush = load_sm("Nature", "BushBeach_A")
for i, b_it in enumerate(layout["bushes"]):
    if not sm_bush:
        break
    a = actor_sub.spawn_actor_from_class(
        unreal.StaticMeshActor,
        unreal.Vector(b_it["x"], b_it["y"], b_it["z"]),
        unreal.Rotator(pitch=0.0, yaw=b_it["yaw"], roll=0.0),
    )
    a.set_actor_label(f"BushBeach_{i:02d}")
    a.set_folder_path("Foliage/Bushes")
    a.static_mesh_component.set_static_mesh(sm_bush)
    a.set_actor_scale3d(unreal.Vector(b_it["scale"], b_it["scale"], b_it["scale"]))

# Rocks
for i, r_it in enumerate(layout["rocks"]):
    sm = load_sm("Nature", r_it["variant"])
    if not sm:
        continue
    a = actor_sub.spawn_actor_from_class(
        unreal.StaticMeshActor,
        unreal.Vector(r_it["x"], r_it["y"], r_it["z"]),
        unreal.Rotator(pitch=r_it["pitch"], yaw=r_it["yaw"], roll=r_it["roll"]),
    )
    a.set_actor_label(f"{r_it['variant']}_{i:02d}")
    a.set_folder_path("Props/Rocks")
    a.static_mesh_component.set_static_mesh(sm)
    a.set_actor_scale3d(unreal.Vector(r_it["scale"], r_it["scale"], r_it["scale"]))

# Driftwood
sm_drift = load_sm("Nature", "Driftwood_A")
for i, d_it in enumerate(layout["driftwood"]):
    if not sm_drift:
        break
    a = actor_sub.spawn_actor_from_class(
        unreal.StaticMeshActor,
        unreal.Vector(d_it["x"], d_it["y"], d_it["z"]),
        unreal.Rotator(pitch=0.0, yaw=d_it["yaw"], roll=0.0),
    )
    a.set_actor_label(f"Driftwood_{i:02d}")
    a.set_folder_path("Props/Driftwood")
    a.static_mesh_component.set_static_mesh(sm_drift)
    a.set_actor_scale3d(unreal.Vector(d_it["scale"], d_it["scale"], d_it["scale"]))

# Interactive Pickups (BP_Pickup)
bp_pickup_cls = eal.load_blueprint_class("/Game/SaltHorizon/Blueprints/BP_Pickup")
for i, pk in enumerate(layout["pickups"]):
    if not bp_pickup_cls:
        break
    a = actor_sub.spawn_actor_from_class(
        bp_pickup_cls,
        unreal.Vector(pk["x"], pk["y"], pk["z"]),
        unreal.Rotator(pitch=0.0, yaw=float((i * 47) % 360), roll=0.0),
    )
    a.set_actor_label(f"Pickup_{pk['item']}_{i:02d}")
    a.set_folder_path("Gameplay/Pickups")
    a.set_editor_property("item", unreal.Name(pk["item"]))
    a.set_editor_property("count", int(pk["count"]))
    if pk["item"] == "rock":
        a.set_actor_scale3d(unreal.Vector(0.24, 0.24, 0.24))
    elif pk["item"] == "stick":
        a.set_actor_scale3d(unreal.Vector(0.32, 0.32, 0.32))

# PlayerStart on scenic white beach overlooking the turquoise lagoon
ps_data = layout["player_start"]
ps = actor_sub.spawn_actor_from_class(
    unreal.PlayerStart,
    unreal.Vector(ps_data["x"], ps_data["y"], ps_data["z"]),
    unreal.Rotator(pitch=0.0, yaw=ps_data["yaw"], roll=0.0),
)
ps.set_actor_label("PlayerStart")
ps.set_folder_path("Gameplay")

saved = lvl_sub.save_current_level()
print(f"L_IslandSlice BUILT & SAVED={saved} ({len(actor_sub.get_all_level_actors())} actors)")
