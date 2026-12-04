"""T24: Duplicate M_FishSwim -> M_FishFin (Two-Sided Translucent Surface Lit, BC.A -> Opacity, identical WPO tail-wag!)."""
import unreal

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary

src = "/Game/SaltHorizon/Materials/M_FishSwim"
dst = "/Game/SaltHorizon/Materials/M_FishFin"
if not eal.does_asset_exist(dst):
    eal.duplicate_asset(src, dst)

m = eal.load_asset(dst)
m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
m.set_editor_property("two_sided", True)
m.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE)

# Find the BaseColorTex TextureSampleParameter2D expression and wire its Alpha channel to MP_OPACITY!
wired = False
for prop_expr in mel.get_material_property_input_node(m, unreal.MaterialProperty.MP_BASE_COLOR) and [mel.get_material_property_input_node(m, unreal.MaterialProperty.MP_BASE_COLOR)] or []:
    mel.connect_material_property(prop_expr, "A", unreal.MaterialProperty.MP_OPACITY)
    wired = True
    print(f"Connected {prop_expr.get_name()}.A -> MP_OPACITY on M_FishFin")

if not wired:
    # Fallback: add BaseColorTex sample parameter directly for alpha
    ts = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -320, 420)
    ts.set_editor_property("parameter_name", "BaseColorTex")
    mel.connect_material_property(ts, "A", unreal.MaterialProperty.MP_OPACITY)
    print("Created fallback BaseColorTex.A -> MP_OPACITY on M_FishFin")

mel.recompile_material(m)
eal.save_asset(dst, only_if_is_dirty=False)
print("BUILT & SAVED M_FishFin OK")
