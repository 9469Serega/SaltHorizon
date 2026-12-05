"""T71: unlit translucent cloud materials for the creature effects (USHFXPuffs): octopus ink and crab sand.
Per-instance custom data 0 is the fade. Headless: UnrealEditor-Cmd -run=pythonscript -script=..."""
import unreal
eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
DIR = "/Game/SaltHorizon/Materials"

def new_mat(name):
    path = f"{DIR}/{name}"
    if eal.does_asset_exist(path):
        m = eal.load_asset(path); mel.delete_all_material_expressions(m)
    else:
        m = atools.create_asset(name, DIR, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    m.set_editor_property("two_sided", True)
    return m, path

def node(m, cls, x, y, **props):
    n = mel.create_material_expression(m, cls, x, y)
    for k, v in props.items():
        n.set_editor_property(k, v)
    return n

def c1(m, v, x, y):
    return node(m, unreal.MaterialExpressionConstant, x, y, r=float(v))

def c3(m, r, g, b, x, y):
    return node(m, unreal.MaterialExpressionConstant3Vector, x, y, constant=unreal.LinearColor(r, g, b, 1))

def bin_(m, cls, a, b, x, y, ao="", bo=""):
    n = node(m, cls, x, y)
    mel.connect_material_expressions(a, ao, n, "A"); mel.connect_material_expressions(b, bo, n, "B")
    return n

def fade(m):
    return node(m, unreal.MaterialExpressionPerInstanceCustomData, -600, 300, data_index=0)

def finish(m, path, color, opacity):
    mel.connect_material_property(color, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.connect_material_property(opacity, "", unreal.MaterialProperty.MP_OPACITY)
    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    print("T71FX", path, "OK")


def cloud(name, rgb, opacity, exponent):
    m, p = new_mat(name)
    fr = node(m, unreal.MaterialExpressionFresnel, -600, 0, exponent=exponent, base_reflect_fraction=0.0)
    inv = node(m, unreal.MaterialExpressionOneMinus, -450, 0); mel.connect_material_expressions(fr, "", inv, "")
    op = bin_(m, unreal.MaterialExpressionMultiply, inv, c1(m, opacity, -600, 120), -300, 60)
    op = bin_(m, unreal.MaterialExpressionMultiply, op, fade(m), -150, 120)
    finish(m, p, c3(m, rgb[0], rgb[1], rgb[2], -300, -150), op)

# Octopus ink: near-black blue-brown cloud, thick in the middle.
cloud("M_FX_Ink", (0.012, 0.010, 0.016), 0.85, 1.1)
# Sand kicked up by a burrowing crab: pale beige dust, thin.
cloud("M_FX_Sand", (0.55, 0.47, 0.34), 0.5, 1.5)
