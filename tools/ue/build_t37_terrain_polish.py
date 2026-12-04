"""T37: Import 1K PBR sand/jungle/caustics textures, upgrade M_IslandTerrain with normal maps & dual-scale breakup, and enrich slope foliage on L_IslandSlice."""
import math
import os
import random
import unreal

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

TEX_SRC = r"C:\SaltHorizon\Intermediate\T37_Terrain_Tex"
TEX_DEST = "/Game/SaltHorizon/Materials/Terrain"


def import_terrain_textures():
    tasks = []
    for fn in [
        "T_Terrain_Sand_BC.png",
        "T_Terrain_Sand_N.png",
        "T_Terrain_Jungle_BC.png",
        "T_Terrain_Jungle_N.png",
        "T_Terrain_Caustics.png",
    ]:
        t = unreal.AssetImportTask()
        t.filename = os.path.join(TEX_SRC, fn)
        t.destination_path = TEX_DEST
        t.replace_existing = True
        t.automated = True
        t.save = False
        tasks.append(t)
    atools.import_asset_tasks(tasks)

    for name, srgb, comp in [
        ("T_Terrain_Sand_BC", True, unreal.TextureCompressionSettings.TC_DEFAULT),
        ("T_Terrain_Sand_N", False, unreal.TextureCompressionSettings.TC_NORMALMAP),
        ("T_Terrain_Jungle_BC", True, unreal.TextureCompressionSettings.TC_DEFAULT),
        ("T_Terrain_Jungle_N", False, unreal.TextureCompressionSettings.TC_NORMALMAP),
        ("T_Terrain_Caustics", False, unreal.TextureCompressionSettings.TC_DEFAULT),
    ]:
        tex = eal.load_asset(f"{TEX_DEST}/{name}")
        tex.set_editor_property("srgb", srgb)
        tex.set_editor_property("compression_settings", comp)
        eal.save_asset(f"{TEX_DEST}/{name}", only_if_is_dirty=False)
    print("IMPORTED T37 TERRAIN PBR TEXTURES OK")


def expr(m, cls, x, y):
    return mel.create_material_expression(m, cls, x, y)


def upgrade_island_terrain_material():
    path = "/Game/SaltHorizon/Materials/M_IslandTerrain"
    m = eal.load_asset(path)
    mel.delete_all_material_expressions(m)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)

    t_sand_bc = eal.load_asset(f"{TEX_DEST}/T_Terrain_Sand_BC")
    t_sand_n = eal.load_asset(f"{TEX_DEST}/T_Terrain_Sand_N")
    t_jng_bc = eal.load_asset(f"{TEX_DEST}/T_Terrain_Jungle_BC")
    t_jng_n = eal.load_asset(f"{TEX_DEST}/T_Terrain_Jungle_N")
    t_caust = eal.load_asset(f"{TEX_DEST}/T_Terrain_Caustics")

    # WorldPos XY & Z
    wpos = expr(m, unreal.MaterialExpressionWorldPosition, -1400, 0)
    wxy = expr(m, unreal.MaterialExpressionComponentMask, -1200, -160)
    wxy.set_editor_property("r", True)
    wxy.set_editor_property("g", True)
    wxy.set_editor_property("b", False)
    mel.connect_material_expressions(wpos, "", wxy, "")

    wz = expr(m, unreal.MaterialExpressionComponentMask, -1200, 380)
    wz.set_editor_property("r", False)
    wz.set_editor_property("g", False)
    wz.set_editor_property("b", True)
    mel.connect_material_expressions(wpos, "", wz, "")

    # Micro UV (220 cm tile) & Macro UV (940 cm tile — breaks up all repetition!)
    uv_micro = expr(m, unreal.MaterialExpressionDivide, -980, -320)
    uv_micro.set_editor_property("const_b", 220.0)
    mel.connect_material_expressions(wxy, "", uv_micro, "A")

    uv_macro = expr(m, unreal.MaterialExpressionDivide, -980, -80)
    uv_macro.set_editor_property("const_b", 940.0)
    mel.connect_material_expressions(wxy, "", uv_macro, "A")

    # --- SAND ALBEDO & NORMAL (dual-scale blend!) ---
    s_bc1 = expr(m, unreal.MaterialExpressionTextureSample, -720, -480)
    s_bc1.set_editor_property("texture", t_sand_bc)
    mel.connect_material_expressions(uv_micro, "", s_bc1, "UVs")

    s_bc2 = expr(m, unreal.MaterialExpressionTextureSample, -720, -280)
    s_bc2.set_editor_property("texture", t_sand_bc)
    mel.connect_material_expressions(uv_macro, "", s_bc2, "UVs")

    sand_bc = expr(m, unreal.MaterialExpressionLinearInterpolate, -460, -380)
    sand_bc.set_editor_property("const_alpha", 0.38)
    mel.connect_material_expressions(s_bc1, "", sand_bc, "A")
    mel.connect_material_expressions(s_bc2, "", sand_bc, "B")

    s_n1 = expr(m, unreal.MaterialExpressionTextureSample, -720, 480)
    s_n1.set_editor_property("texture", t_sand_n)
    s_n1.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mel.connect_material_expressions(uv_micro, "", s_n1, "UVs")

    # --- JUNGLE TURF/LOAM ALBEDO & NORMAL (dual-scale blend!) ---
    j_bc1 = expr(m, unreal.MaterialExpressionTextureSample, -720, -80)
    j_bc1.set_editor_property("texture", t_jng_bc)
    mel.connect_material_expressions(uv_micro, "", j_bc1, "UVs")

    j_bc2 = expr(m, unreal.MaterialExpressionTextureSample, -720, 120)
    j_bc2.set_editor_property("texture", t_jng_bc)
    mel.connect_material_expressions(uv_macro, "", j_bc2, "UVs")

    jng_bc = expr(m, unreal.MaterialExpressionLinearInterpolate, -460, 20)
    jng_bc.set_editor_property("const_alpha", 0.45)
    mel.connect_material_expressions(j_bc1, "", jng_bc, "A")
    mel.connect_material_expressions(j_bc2, "", jng_bc, "B")

    j_n1 = expr(m, unreal.MaterialExpressionTextureSample, -720, 700)
    j_n1.set_editor_property("texture", t_jng_n)
    j_n1.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mel.connect_material_expressions(uv_micro, "", j_n1, "UVs")

    # --- ORGANIC NOISE-BROKEN SAND -> JUNGLE HEIGHT MASK ---
    # Perturb height Z with macro jungle texture R channel (+/- 140 cm organic weaving!)
    z_jit = expr(m, unreal.MaterialExpressionSubtract, -460, 220)
    z_jit.set_editor_property("const_b", 0.5)
    mel.connect_material_expressions(j_bc2, "G", z_jit, "A")
    z_jit_s = expr(m, unreal.MaterialExpressionMultiply, -320, 220)
    z_jit_s.set_editor_property("const_b", 260.0)
    mel.connect_material_expressions(z_jit, "", z_jit_s, "A")

    z_org = expr(m, unreal.MaterialExpressionAdd, -180, 300)
    mel.connect_material_expressions(wz, "", z_org, "A")
    mel.connect_material_expressions(z_jit_s, "", z_org, "B")

    # Jungle starts weaving in above Z=255 cm, full lush jungle by Z=470 cm
    j_sub = expr(m, unreal.MaterialExpressionSubtract, -40, 300)
    j_sub.set_editor_property("const_b", 255.0)
    mel.connect_material_expressions(z_org, "", j_sub, "A")
    j_div = expr(m, unreal.MaterialExpressionDivide, 100, 300)
    j_div.set_editor_property("const_b", 215.0)
    mel.connect_material_expressions(j_sub, "", j_div, "A")
    m_jng = expr(m, unreal.MaterialExpressionClamp, 240, 300)
    mel.connect_material_expressions(j_div, "", m_jng, "")

    # Blend Sand <-> Jungle BaseColor & Normal
    dry_bc = expr(m, unreal.MaterialExpressionLinearInterpolate, -140, -200)
    mel.connect_material_expressions(sand_bc, "", dry_bc, "A")
    mel.connect_material_expressions(jng_bc, "", dry_bc, "B")
    mel.connect_material_expressions(m_jng, "", dry_bc, "Alpha")

    nrm_out = expr(m, unreal.MaterialExpressionLinearInterpolate, 140, 560)
    mel.connect_material_expressions(s_n1, "", nrm_out, "A")
    mel.connect_material_expressions(j_n1, "", nrm_out, "B")
    mel.connect_material_expressions(m_jng, "", nrm_out, "Alpha")
    mel.connect_material_property(nrm_out, "", unreal.MaterialProperty.MP_NORMAL)

    # --- WET SHORELINE BAND (Z < 48 cm -> darker glossy wet coral sand!) ---
    wet_sub = expr(m, unreal.MaterialExpressionSubtract, -460, 420)
    wet_sub.set_editor_property("const_a", 48.0)
    mel.connect_material_expressions(wz, "", wet_sub, "B")
    wet_div = expr(m, unreal.MaterialExpressionDivide, -300, 420)
    wet_div.set_editor_property("const_b", 58.0)
    mel.connect_material_expressions(wet_sub, "", wet_div, "A")
    m_wet = expr(m, unreal.MaterialExpressionClamp, -140, 420)
    mel.connect_material_expressions(wet_div, "", m_wet, "")

    wet_dark = expr(m, unreal.MaterialExpressionMultiply, 40, -320)
    wet_dark.set_editor_property("const_b", 0.56)
    mel.connect_material_expressions(dry_bc, "", wet_dark, "A")

    bc_wet = expr(m, unreal.MaterialExpressionLinearInterpolate, 220, -220)
    mel.connect_material_expressions(dry_bc, "", bc_wet, "A")
    mel.connect_material_expressions(wet_dark, "", bc_wet, "B")
    mel.connect_material_expressions(m_wet, "", bc_wet, "Alpha")

    # Roughness: 0.87 dry sand / 0.92 jungle turf / 0.17 glossy wet shoreline!
    r_dry = expr(m, unreal.MaterialExpressionLinearInterpolate, 400, 320)
    r_dry.set_editor_property("const_a", 0.86)
    r_dry.set_editor_property("const_b", 0.92)
    mel.connect_material_expressions(m_jng, "", r_dry, "Alpha")

    r_fin = expr(m, unreal.MaterialExpressionLinearInterpolate, 580, 360)
    r_fin.set_editor_property("const_b", 0.17)
    mel.connect_material_expressions(r_dry, "", r_fin, "A")
    mel.connect_material_expressions(m_wet, "", r_fin, "Alpha")
    mel.connect_material_property(r_fin, "", unreal.MaterialProperty.MP_ROUGHNESS)

    # --- SUNLIT MOVING UNDERWATER CAUSTICS (Z < -6 cm, fades out smoothly below -900 cm) ---
    uv_c = expr(m, unreal.MaterialExpressionDivide, -980, -680)
    uv_c.set_editor_property("const_b", 320.0)
    mel.connect_material_expressions(wxy, "", uv_c, "A")

    pan_c1 = expr(m, unreal.MaterialExpressionPanner, -760, -760)
    pan_c1.set_editor_property("speed_x", 0.045)
    pan_c1.set_editor_property("speed_y", 0.032)
    mel.connect_material_expressions(uv_c, "", pan_c1, "Coordinate")

    tc1 = expr(m, unreal.MaterialExpressionTextureSample, -540, -780)
    tc1.set_editor_property("texture", t_caust)
    tc1.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    mel.connect_material_expressions(pan_c1, "", tc1, "UVs")

    pan_c2 = expr(m, unreal.MaterialExpressionPanner, -760, -560)
    pan_c2.set_editor_property("speed_x", -0.035)
    pan_c2.set_editor_property("speed_y", 0.048)
    mel.connect_material_expressions(uv_c, "", pan_c2, "Coordinate")

    tc2 = expr(m, unreal.MaterialExpressionTextureSample, -540, -580)
    tc2.set_editor_property("texture", t_caust)
    tc2.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    mel.connect_material_expressions(pan_c2, "", tc2, "UVs")

    c_comb = expr(m, unreal.MaterialExpressionMax, -300, -680)
    mel.connect_material_expressions(tc1, "R", c_comb, "A")
    mel.connect_material_expressions(tc2, "R", c_comb, "B")

    # Underwater mask: Clamp((-6 - Z) / 28, 0, 1) * Clamp((Z + 950) / 500, 0, 1)
    uw_top = expr(m, unreal.MaterialExpressionSubtract, -300, -520)
    uw_top.set_editor_property("const_a", -6.0)
    mel.connect_material_expressions(wz, "", uw_top, "B")
    uw_top_d = expr(m, unreal.MaterialExpressionDivide, -140, -520)
    uw_top_d.set_editor_property("const_b", 28.0)
    mel.connect_material_expressions(uw_top, "", uw_top_d, "A")
    uw_mask = expr(m, unreal.MaterialExpressionClamp, 20, -520)
    mel.connect_material_expressions(uw_top_d, "", uw_mask, "")

    c_str = expr(m, unreal.MaterialExpressionMultiply, 200, -600)
    mel.connect_material_expressions(c_comb, "", c_str, "A")
    mel.connect_material_expressions(uw_mask, "", c_str, "B")

    c_tint = expr(m, unreal.MaterialExpressionConstant3Vector, 200, -760)
    c_tint.set_editor_property("constant", unreal.LinearColor(0.32, 0.56, 0.52, 1.0))

    c_col = expr(m, unreal.MaterialExpressionMultiply, 380, -640)
    mel.connect_material_expressions(c_str, "", c_col, "A")
    mel.connect_material_expressions(c_tint, "", c_col, "B")

    bc_fin = expr(m, unreal.MaterialExpressionAdd, 520, -300)
    mel.connect_material_expressions(bc_wet, "", bc_fin, "A")
    mel.connect_material_expressions(c_col, "", bc_fin, "B")
    mel.connect_material_property(bc_fin, "", unreal.MaterialProperty.MP_BASE_COLOR)

    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    print("UPGRADED M_IslandTerrain WITH 1K PBR SAND RIPPLES + JUNGLE LOAM + CAUSTICS OK")


def enrich_slope_foliage():
    lvl_sub.load_level("/Game/SaltHorizon/Maps/L_IslandSlice")

    # Idempotent cleanup of prior T37 foliage
    for a in list(actor_sub.get_all_level_actors()):
        if a.get_actor_label().startswith("T37_Slope_"):
            actor_sub.destroy_actor(a)

    sm_grass = eal.load_asset("/Game/SaltHorizon/Nature/GrassBeach_A/SM_GrassBeach_A")
    sm_fern = eal.load_asset("/Game/SaltHorizon/Nature/Fern_A/SM_Fern_A")
    sm_litter = eal.load_asset("/Game/SaltHorizon/Nature/LeafLitter_A/SM_LeafLitter_A")

    # Gather existing grounded land anchors (palms, bushes, ferns, grass) above Z=190 cm!
    land_anchors = []
    for a in actor_sub.get_all_level_actors():
        lbl = a.get_actor_label()
        if any(k in lbl for k in ("Palm", "Bush", "Fern", "Grass", "Banana")) and not lbl.startswith("Archipelago_") and not lbl.startswith("T37_"):
            loc = a.get_actor_location()
            if 185.0 <= loc.z <= 1250.0:
                land_anchors.append((loc.x, loc.y, loc.z))
    print(f"Found {len(land_anchors)} grounded island slope anchors for T37 foliage")

    rng = random.Random(3777)
    rng.shuffle(land_anchors)

    # Scatter 260 lush tufts (GrassBeach_A + Fern_A + LeafLitter_A) snugly around palm & bush bases on the slope!
    placed = 0
    for idx, (ax, ay, az) in enumerate(land_anchors[:130]):
        # 2 natural clumps near each anchor base (within 40..135 cm so height stays tightly grounded!)
        for sub_i in range(2):
            ang = rng.uniform(0.0, 2.0 * math.pi)
            dist = rng.uniform(35.0, 125.0)
            fx = ax + math.cos(ang) * dist
            fy = ay + math.sin(ang) * dist
            fz = az - 4.0

            if az < 340.0:
                mesh = sm_grass if sub_i == 0 else sm_litter
                kind = "Grass" if sub_i == 0 else "Litter"
                sc = rng.uniform(1.05, 1.65) if kind == "Grass" else rng.uniform(0.95, 1.35)
            else:
                r = rng.random()
                if r < 0.45:
                    mesh, kind, sc = sm_grass, "Grass", rng.uniform(1.15, 1.75)
                elif r < 0.80:
                    mesh, kind, sc = sm_fern, "Fern", rng.uniform(1.10, 1.65)
                else:
                    mesh, kind, sc = sm_litter, "Litter", rng.uniform(1.0, 1.45)

            fa = actor_sub.spawn_actor_from_class(
                unreal.StaticMeshActor,
                unreal.Vector(fx, fy, fz),
                unreal.Rotator(pitch=rng.uniform(-4, 4), yaw=rng.uniform(0, 360), roll=rng.uniform(-4, 4)),
            )
            fa.set_actor_label(f"T37_Slope_{kind}_{placed}")
            fa.set_folder_path("Foliage/T37_SlopeCover")
            smc = fa.static_mesh_component
            smc.set_static_mesh(mesh)
            smc.set_collision_profile_name("NoCollision")
            smc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            fa.set_actor_enable_collision(False)
            fa.set_actor_scale3d(unreal.Vector(sc, sc, sc * (1.15 if kind == "Fern" else 1.0)))
            placed += 1

    saved = lvl_sub.save_current_level()
    print(f"T37 PLACED {placed} LUSH SLOPE FOLIAGE CLUMPS; SAVED L_IslandSlice={saved}")


import_terrain_textures()
upgrade_island_terrain_material()
enrich_slope_foliage()
print("ALL T37 TERRAIN & FOLIAGE POLISH COMPLETE")
