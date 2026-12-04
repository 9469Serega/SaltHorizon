"""T26: Build underwater depth-fog post-process (M_PP_Underwater), sun god-rays (M_UnderwaterGodRay), M_RopeHemp, M_WaterSplashRing, and populate L_IslandSlice lagoon."""
import math
import random
import sys
import unreal

sys.path.insert(0, "C:/SaltHorizon/tools/ue")
import gen_island_slice as island_math

asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary
mat_lib = unreal.MaterialEditingLibrary
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def get_or_new_mat(name: str):
    path = f"/Game/SaltHorizon/Materials/{name}"
    mat = eal.load_asset(path) if eal.does_asset_exist(path) else None
    if mat:
        mat_lib.delete_all_material_expressions(mat)
    else:
        mat = asset_tools.create_asset(name, "/Game/SaltHorizon/Materials", unreal.Material, unreal.MaterialFactoryNew())
    return mat, path


def op(mat, cls, a, a_out, b, b_out, x, y):
    n = mat_lib.create_material_expression(mat, cls, x, y)
    mat_lib.connect_material_expressions(a, a_out, n, "A")
    mat_lib.connect_material_expressions(b, b_out, n, "B")
    return n


def const(mat, val, x, y):
    n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionConstant, x, y)
    n.set_editor_property("r", float(val))
    return n


def const3(mat, r, g, b, x, y):
    n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, x, y)
    n.set_editor_property("constant", unreal.LinearColor(r, g, b, 1.0))
    return n


def scalar(mat, name, val, x, y):
    n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, x, y)
    n.set_editor_property("parameter_name", name)
    n.set_editor_property("default_value", float(val))
    return n


def vec_param(mat, name, rgba, x, y):
    n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, x, y)
    n.set_editor_property("parameter_name", name)
    n.set_editor_property("default_value", unreal.LinearColor(*rgba))
    return n


def lerp(mat, a, a_out, b, b_out, alpha, alpha_out, x, y):
    n = mat_lib.create_material_expression(mat, unreal.MaterialExpressionLinearInterpolate, x, y)
    mat_lib.connect_material_expressions(a, a_out, n, "A")
    mat_lib.connect_material_expressions(b, b_out, n, "B")
    mat_lib.connect_material_expressions(alpha, alpha_out, n, "Alpha")
    return n


# ---------------------------------------------------------------------------
# 1. M_PP_Underwater (Post-Process Depth-Based Turquoise -> Cobalt Fog + Absorption)
# ---------------------------------------------------------------------------
mat_pp, pp_path = get_or_new_mat("M_PP_Underwater")
mat_pp.set_editor_property("material_domain", unreal.MaterialDomain.MD_POST_PROCESS)
try:
    mat_pp.set_editor_property("blendable_location", unreal.BlendableLocation.BL_SCENE_COLOR_AFTER_TONEMAPPING)
except Exception:
    pass

st_col = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionSceneTexture, -1100, -180)
st_col.set_editor_property("scene_texture_id", unreal.SceneTextureId.PPI_POST_PROCESS_INPUT0)

# Use native SceneDepth expression (reliable cm distance in SM6 Deferred/Lumen!)
depth_r = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionSceneDepth, -900, 120)

# Fog factor: crystal clear within 1.4m, silky Caribbean turquoise fog smoothly hiding far horizon by 18m!
fog_start = scalar(mat_pp, "FogStartCm", 140.0, -880, 260)
fog_dist = scalar(mat_pp, "FogDistanceCm", 1750.0, -880, 340)
d_sub = op(mat_pp, unreal.MaterialExpressionSubtract, depth_r, "", fog_start, "", -700, 140)
d_div = op(mat_pp, unreal.MaterialExpressionDivide, d_sub, "", fog_dist, "", -540, 160)
t_sat = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionSaturate, -400, 160)
mat_lib.connect_material_expressions(d_div, "", t_sat, "")

# Smooth underwater fog curve: 1 - (1 - t)^2
one_minus_t = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionOneMinus, -260, 160)
mat_lib.connect_material_expressions(t_sat, "", one_minus_t, "")
omt_sq = op(mat_pp, unreal.MaterialExpressionMultiply, one_minus_t, "", one_minus_t, "", -120, 160)
fog_alpha = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionOneMinus, 20, 160)
mat_lib.connect_material_expressions(omt_sq, "", fog_alpha, "")

# Post-tonemap sRGB-calibrated Caribbean turquoise -> deep oceanic cobalt
c_shallow = vec_param(mat_pp, "ShallowWaterFog", (0.04, 0.36, 0.45, 1.0), -420, -40)
c_deep = vec_param(mat_pp, "DeepWaterFog", (0.015, 0.14, 0.24, 1.0), -420, 40)
c_fog = lerp(mat_pp, c_shallow, "", c_deep, "", t_sat, "", -80, -20)

# Gentle Beer-Lambert underwater tint on scene color
scene_rgb = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionComponentMask, -880, -180)
scene_rgb.set_editor_property("r", True)
scene_rgb.set_editor_property("g", True)
scene_rgb.set_editor_property("b", True)
mat_lib.connect_material_expressions(st_col, "Color", scene_rgb, "")
tinted = op(mat_pp, unreal.MaterialExpressionMultiply, scene_rgb, "", const3(mat_pp, 0.72, 0.96, 1.04, -880, -60), "", -560, -160)

final_under_base = lerp(mat_pp, tinted, "", c_fog, "", fog_alpha, "", 220, -80)

# Subtle dreamy underwater sun-shafts streaming diagonally down through the upper water column
scr_uv = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionScreenPosition, -880, 520)
sx = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionComponentMask, -680, 500)
sx.set_editor_property("r", True)
sx.set_editor_property("g", False)
mat_lib.connect_material_expressions(scr_uv, "", sx, "")
sy = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionComponentMask, -680, 580)
sy.set_editor_property("r", False)
sy.set_editor_property("g", True)
mat_lib.connect_material_expressions(scr_uv, "", sy, "")

# Slanted diagonal ray coordinate: sx * 3.8 + sy * 1.15 + Time * 0.04
t_pp = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionTime, -880, 680)
diag1 = op(mat_pp, unreal.MaterialExpressionAdd, op(mat_pp, unreal.MaterialExpressionMultiply, sx, "", const(mat_pp, 3.8, -680, 440), "", -500, 480), "", op(mat_pp, unreal.MaterialExpressionMultiply, sy, "", const(mat_pp, 1.15, -680, 640), "", -500, 600), "", -340, 540)
diag2 = op(mat_pp, unreal.MaterialExpressionAdd, diag1, "", op(mat_pp, unreal.MaterialExpressionMultiply, t_pp, "", const(mat_pp, 0.035, -680, 740), "", -500, 700), "", -200, 560)
s_ray1 = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionSine, -60, 560)
mat_lib.connect_material_expressions(diag2, "", s_ray1, "")
s_ray01 = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionSaturate, 60, 560)
mat_lib.connect_material_expressions(s_ray1, "", s_ray01, "")
# Square to create distinct soft shafts + fade out toward bottom of screen (1 - sy)^1.5
ray_sharp = op(mat_pp, unreal.MaterialExpressionMultiply, s_ray01, "", s_ray01, "", 180, 560)
top_fade = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionOneMinus, -60, 680)
mat_lib.connect_material_expressions(sy, "", top_fade, "")
top_sq = op(mat_pp, unreal.MaterialExpressionMultiply, top_fade, "", top_fade, "", 80, 680)
ray_amt = op(mat_pp, unreal.MaterialExpressionMultiply, op(mat_pp, unreal.MaterialExpressionMultiply, ray_sharp, "", top_sq, "", 280, 600), "", const(mat_pp, 0.095, 280, 700), "", 400, 600)
ray_tint = op(mat_pp, unreal.MaterialExpressionMultiply, const3(mat_pp, 0.35, 0.92, 0.96, 400, 500), "", ray_amt, "", 540, 540)
final_under = op(mat_pp, unreal.MaterialExpressionAdd, final_under_base, "", ray_tint, "", 320, -40)

# Camera-height gate: 100% active when CameraPositionWS.Z < -4cm, 0% above water (works across infinite ocean!)
cam_pos = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionCameraPositionWS, -420, 320)
cam_z = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionComponentMask, -240, 320)
cam_z.set_editor_property("r", False)
cam_z.set_editor_property("g", False)
cam_z.set_editor_property("b", True)
mat_lib.connect_material_expressions(cam_pos, "", cam_z, "")
below_raw = op(mat_pp, unreal.MaterialExpressionDivide, op(mat_pp, unreal.MaterialExpressionSubtract, const(mat_pp, -2.0, -240, 410), "", cam_z, "", -80, 360), "", const(mat_pp, 8.0, -80, 440), "", 80, 360)
under_mask = mat_lib.create_material_expression(mat_pp, unreal.MaterialExpressionSaturate, 220, 360)
mat_lib.connect_material_expressions(below_raw, "", under_mask, "")

final_pp = lerp(mat_pp, scene_rgb, "", final_under, "", under_mask, "", 420, -40)
mat_lib.connect_material_property(final_pp, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
mat_lib.recompile_material(mat_pp)
eal.save_asset(pp_path, only_if_is_dirty=False)
print("CREATED M_PP_Underwater OK")

# ---------------------------------------------------------------------------
# 2. M_UnderwaterGodRay (Soft additive underwater sunbeams with animated light curtains)
# ---------------------------------------------------------------------------
mat_ray, ray_path = get_or_new_mat("M_UnderwaterGodRay")
mat_ray.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
mat_ray.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
mat_ray.set_editor_property("two_sided", True)

uv = mat_lib.create_material_expression(mat_ray, unreal.MaterialExpressionTextureCoordinate, -1200, 0)
u = mat_lib.create_material_expression(mat_ray, unreal.MaterialExpressionComponentMask, -1000, -80)
u.set_editor_property("r", True)
u.set_editor_property("g", False)
mat_lib.connect_material_expressions(uv, "", u, "")
v = mat_lib.create_material_expression(mat_ray, unreal.MaterialExpressionComponentMask, -1000, 120)
v.set_editor_property("r", False)
v.set_editor_property("g", True)
mat_lib.connect_material_expressions(uv, "", v, "")

# Soft horizontal edge fade: sin(u * 0.5) -> UE Sine period = 1.0 so sin(u * 0.5) is 0 at u=0, 1 at u=0.5, 0 at u=1!
u_half = op(mat_ray, unreal.MaterialExpressionMultiply, u, "", const(mat_ray, 0.5, -960, -160), "", -820, -100)
h_env = mat_lib.create_material_expression(mat_ray, unreal.MaterialExpressionSine, -660, -100)
mat_lib.connect_material_expressions(u_half, "", h_env, "")
h_fade = op(mat_ray, unreal.MaterialExpressionMultiply, h_env, "", h_env, "", -500, -100)

# Vertical fade: bright near water surface (v=0.15), fades smoothly to 0 at top edge (v=0) and bottom (v=1)
v_half = op(mat_ray, unreal.MaterialExpressionMultiply, v, "", const(mat_ray, 0.5, -960, 200), "", -820, 120)
v_sin = mat_lib.create_material_expression(mat_ray, unreal.MaterialExpressionSine, -660, 120)
mat_lib.connect_material_expressions(v_half, "", v_sin, "")
one_m_v = mat_lib.create_material_expression(mat_ray, unreal.MaterialExpressionOneMinus, -660, 220)
mat_lib.connect_material_expressions(v, "", one_m_v, "")
v_fade = op(mat_ray, unreal.MaterialExpressionMultiply, v_sin, "", one_m_v, "", -480, 140)

# Animated shimmering caustic light curtains across the shaft
time_r = mat_lib.create_material_expression(mat_ray, unreal.MaterialExpressionTime, -1000, 340)
t_slow = op(mat_ray, unreal.MaterialExpressionMultiply, time_r, "", const(mat_ray, 0.08, -1000, 420), "", -820, 360)
u_bars = op(mat_ray, unreal.MaterialExpressionMultiply, u, "", const(mat_ray, 2.5, -820, 460), "", -660, 420)
curtain_ph = op(mat_ray, unreal.MaterialExpressionAdd, u_bars, "", t_slow, "", -500, 380)
curtain_sin = mat_lib.create_material_expression(mat_ray, unreal.MaterialExpressionSine, -360, 380)
mat_lib.connect_material_expressions(curtain_ph, "", curtain_sin, "")
curtain_01 = op(mat_ray, unreal.MaterialExpressionAdd, op(mat_ray, unreal.MaterialExpressionMultiply, curtain_sin, "", const(mat_ray, 0.35, -360, 480), "", -220, 400), "", const(mat_ray, 0.65, -220, 500), "", -80, 400)

# Camera near-distance fade so swimming through rays never pops
pdepth = mat_lib.create_material_expression(mat_ray, unreal.MaterialExpressionPixelDepth, -500, 560)
cam_div = op(mat_ray, unreal.MaterialExpressionDivide, pdepth, "", const(mat_ray, 220.0, -500, 640), "", -340, 580)
cam_fade = mat_lib.create_material_expression(mat_ray, unreal.MaterialExpressionSaturate, -180, 580)
mat_lib.connect_material_expressions(cam_div, "", cam_fade, "")

m1 = op(mat_ray, unreal.MaterialExpressionMultiply, h_fade, "", v_fade, "", -280, 20)
m2 = op(mat_ray, unreal.MaterialExpressionMultiply, m1, "", curtain_01, "", -60, 80)
m3 = op(mat_ray, unreal.MaterialExpressionMultiply, m2, "", cam_fade, "", 100, 140)
ray_int = scalar(mat_ray, "RayIntensity", 14.0, -60, 240)
m4 = op(mat_ray, unreal.MaterialExpressionMultiply, m3, "", ray_int, "", 240, 140)

ray_col = vec_param(mat_ray, "RayColor", (0.55, 0.96, 1.0, 1.0), 100, -40)
ray_em = op(mat_ray, unreal.MaterialExpressionMultiply, ray_col, "", m4, "", 380, 40)
mat_lib.connect_material_property(ray_em, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
mat_lib.recompile_material(mat_ray)
eal.save_asset(ray_path, only_if_is_dirty=False)
print("CREATED M_UnderwaterGodRay OK")

# ---------------------------------------------------------------------------
# 3. M_RopeHemp & M_WaterSplashRing (U2 Hook Rope & Splash VFX Materials)
# ---------------------------------------------------------------------------
mat_rope, rope_path = get_or_new_mat("M_RopeHemp")
mat_rope.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
mat_rope.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
uv_r = mat_lib.create_material_expression(mat_rope, unreal.MaterialExpressionTextureCoordinate, -700, 0)
uv_rx = mat_lib.create_material_expression(mat_rope, unreal.MaterialExpressionComponentMask, -520, -40)
uv_rx.set_editor_property("r", True)
uv_rx.set_editor_property("g", False)
mat_lib.connect_material_expressions(uv_r, "", uv_rx, "")
uv_ry = mat_lib.create_material_expression(mat_rope, unreal.MaterialExpressionComponentMask, -520, 60)
uv_ry.set_editor_property("r", False)
uv_ry.set_editor_property("g", True)
mat_lib.connect_material_expressions(uv_r, "", uv_ry, "")
twist = op(mat_rope, unreal.MaterialExpressionAdd, op(mat_rope, unreal.MaterialExpressionMultiply, uv_rx, "", const(mat_rope, 18.0, -520, -120), "", -360, -60), "", op(mat_rope, unreal.MaterialExpressionMultiply, uv_ry, "", const(mat_rope, 4.0, -520, 140), "", -360, 80), "", -200, 0)
s_tw = mat_lib.create_material_expression(mat_rope, unreal.MaterialExpressionSine, -60, 0)
mat_lib.connect_material_expressions(twist, "", s_tw, "")
tw01 = op(mat_rope, unreal.MaterialExpressionAdd, op(mat_rope, unreal.MaterialExpressionMultiply, s_tw, "", const(mat_rope, 0.5, -60, 90), "", 80, 20), "", const(mat_rope, 0.5, 80, 110), "", 200, 20)
rope_col = lerp(mat_rope, const3(mat_rope, 0.28, 0.21, 0.12, 80, -140), "", const3(mat_rope, 0.52, 0.42, 0.26, 80, -60), "", tw01, "", 360, -60)
mat_lib.connect_material_property(rope_col, "", unreal.MaterialProperty.MP_BASE_COLOR)
mat_lib.connect_material_property(const(mat_rope, 0.90, 360, 80), "", unreal.MaterialProperty.MP_ROUGHNESS)
mat_lib.recompile_material(mat_rope)
eal.save_asset(rope_path, only_if_is_dirty=False)
print("CREATED M_RopeHemp OK")

mat_spl, spl_path = get_or_new_mat("M_WaterSplashRing")
mat_spl.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
mat_spl.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
mat_spl.set_editor_property("two_sided", True)
uv_s = mat_lib.create_material_expression(mat_spl, unreal.MaterialExpressionTextureCoordinate, -900, 0)
c_half = mat_lib.create_material_expression(mat_spl, unreal.MaterialExpressionConstant2Vector, -900, 100)
c_half.set_editor_property("r", 0.5)
c_half.set_editor_property("g", 0.5)
d_c = mat_lib.create_material_expression(mat_spl, unreal.MaterialExpressionDistance, -700, 20)
mat_lib.connect_material_expressions(uv_s, "", d_c, "A")
mat_lib.connect_material_expressions(c_half, "", d_c, "B")
ring_d = mat_lib.create_material_expression(mat_spl, unreal.MaterialExpressionAbs, -520, 20)
mat_lib.connect_material_expressions(op(mat_spl, unreal.MaterialExpressionSubtract, d_c, "", scalar(mat_spl, "RingRadius", 0.36, -700, 140), "", -600, 20), "", ring_d, "")
ring_a = mat_lib.create_material_expression(mat_spl, unreal.MaterialExpressionOneMinus, -220, 20)
mat_lib.connect_material_expressions(mat_lib.create_material_expression(mat_spl, unreal.MaterialExpressionSaturate, -360, 20), "", ring_a, "")
ring_sat = mat_lib.create_material_expression(mat_spl, unreal.MaterialExpressionSaturate, -380, 120)
mat_lib.connect_material_expressions(op(mat_spl, unreal.MaterialExpressionDivide, ring_d, "", const(mat_spl, 0.11, -520, 120), "", -460, 120), "", ring_sat, "")
ring_op = mat_lib.create_material_expression(mat_spl, unreal.MaterialExpressionOneMinus, -200, 120)
mat_lib.connect_material_expressions(ring_sat, "", ring_op, "")
mat_lib.connect_material_property(const3(mat_spl, 0.88, 0.97, 1.0, 20, -40), "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
mat_lib.connect_material_property(op(mat_spl, unreal.MaterialExpressionMultiply, ring_op, "", const(mat_spl, 0.75, -40, 180), "", 80, 120), "", unreal.MaterialProperty.MP_OPACITY)
mat_lib.recompile_material(mat_spl)
eal.save_asset(spl_path, only_if_is_dirty=False)
print("CREATED M_WaterSplashRing OK")

# ---------------------------------------------------------------------------
# 4. Populate L_IslandSlice with PostProcessVolume_Underwater + 22 Lagoon God Rays
# ---------------------------------------------------------------------------
lvl_sub.load_level("/Game/SaltHorizon/Maps/L_IslandSlice")

for a in list(actor_sub.get_all_level_actors()):
    lbl = a.get_actor_label()
    if lbl.startswith(("PostProcessVolume_Underwater", "GodRay_")):
        actor_sub.destroy_actor(a)

# Unbound PostProcessVolume gated inside M_PP_Underwater by CameraPositionWS.Z < -2cm (works across entire infinite ocean!)
ppv = actor_sub.spawn_actor_from_class(
    unreal.PostProcessVolume,
    unreal.Vector(0.0, 0.0, 0.0),
    unreal.Rotator(0.0, 0.0, 0.0),
)
ppv.set_actor_label("PostProcessVolume_Underwater")
ppv.set_folder_path("Lighting")
ppv.set_editor_property("unbound", True)
ppv.set_editor_property("priority", 10.0)
ppv.set_editor_property("blend_weight", 1.0)

pps = ppv.get_editor_property("settings")
wb_item = unreal.WeightedBlendable()
wb_item.set_editor_property("weight", 1.0)
wb_item.set_editor_property("object", mat_pp)
wbs = unreal.WeightedBlendables()
wbs.set_editor_property("array", [wb_item])
pps.set_editor_property("weighted_blendables", wbs)
ppv.set_editor_property("settings", pps)
print("PLACED PostProcessVolume_Underwater (Unbound + CameraZ<-2cm gated M_PP_Underwater)")

# 22 Shimmering Lagoon Underwater God-Ray Shafts (crossed translucent planes below Z=-6cm)
sm_plane = eal.load_asset("/Engine/BasicShapes/Plane")
rng = random.Random(202626)
rays = 0
for _ in range(800):
    if rays >= 22:
        break
    xm = rng.uniform(20.0, 120.0)
    ym = rng.uniform(-5.0, 105.0)
    h = island_math.island_height_m(xm, ym)
    if -4.5 <= h <= -1.35:
        depth_cm = abs(h) * 100.0
        shaft_len = min(depth_cm * 0.95, 420.0)
        z_mid = -shaft_len * 0.50 - 8.0
        base_yaw = rng.uniform(0.0, 180.0)
        width_sc = rng.uniform(2.2, 4.0)
        len_sc = shaft_len / 100.0
        for sub_i, dyaw in enumerate((0.0, 90.0)):
            a = actor_sub.spawn_actor_from_class(
                unreal.StaticMeshActor,
                unreal.Vector(xm * 100.0, ym * 100.0, z_mid),
                unreal.Rotator(pitch=78.0, yaw=base_yaw + dyaw, roll=0.0),
            )
            a.set_actor_label(f"GodRay_{rays:02d}_{sub_i}")
            a.set_folder_path("Lighting/UnderwaterRays")
            smc = a.static_mesh_component
            smc.set_static_mesh(sm_plane)
            smc.set_material(0, mat_ray)
            smc.set_editor_property("cast_shadow", False)
            smc.set_collision_profile_name("NoCollision")
            smc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            smc.set_editor_property("generate_overlap_events", False)
            a.set_actor_enable_collision(False)
            a.set_actor_scale3d(unreal.Vector(len_sc, width_sc, 1.0))
        rays += 1

saved = lvl_sub.save_current_level()
print(f"T26 UNDERWATER FX BUILT & SAVED={saved} (rays={rays})")
