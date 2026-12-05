"""T69: unlit translucent materials for the pooled shark effects (USHFXPuffs): bubbles, blood cloud, wake ring.
Per-instance custom data 0 is the fade (1 -> 0). Headless: UnrealEditor-Cmd -run=pythonscript -script=..."""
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
    print("T69FX", path, "OK")

# Bubbles: bright rim, clear middle.
m, p = new_mat("M_FX_Bubble")
fr = node(m, unreal.MaterialExpressionFresnel, -600, 0, exponent=2.0, base_reflect_fraction=0.08)
op = bin_(m, unreal.MaterialExpressionMultiply, fr, c1(m, 0.75, -600, 120), -400, 60)
op = bin_(m, unreal.MaterialExpressionMultiply, op, fade(m), -200, 120)
finish(m, p, c3(m, 0.85, 0.95, 1.0, -300, -150), op)

# Blood: dark red cloud, soft edges (opaque in the middle, clear at the rim).
m, p = new_mat("M_FX_Blood")
fr = node(m, unreal.MaterialExpressionFresnel, -600, 0, exponent=1.3, base_reflect_fraction=0.0)
inv = node(m, unreal.MaterialExpressionOneMinus, -450, 0); mel.connect_material_expressions(fr, "", inv, "")
op = bin_(m, unreal.MaterialExpressionMultiply, inv, c1(m, 0.6, -600, 120), -300, 60)
op = bin_(m, unreal.MaterialExpressionMultiply, op, fade(m), -150, 120)
finish(m, p, c3(m, 0.16, 0.008, 0.006, -300, -150), op)

# Wake: a thin foam ring on a plane.
m, p = new_mat("M_FX_Wake")
uv = node(m, unreal.MaterialExpressionTextureCoordinate, -900, 0)
d = bin_(m, unreal.MaterialExpressionDistance, uv, node(m, unreal.MaterialExpressionConstant2Vector, -900, 120, r=0.5, g=0.5), -750, 40)
d2 = bin_(m, unreal.MaterialExpressionMultiply, d, c1(m, 2.0, -750, 160), -620, 60)
off = bin_(m, unreal.MaterialExpressionSubtract, d2, c1(m, 0.78, -620, 180), -500, 80)
ab = node(m, unreal.MaterialExpressionAbs, -400, 80); mel.connect_material_expressions(off, "", ab, "")
k = bin_(m, unreal.MaterialExpressionMultiply, ab, c1(m, 7.0, -400, 180), -300, 100)
ring = node(m, unreal.MaterialExpressionOneMinus, -200, 100); mel.connect_material_expressions(k, "", ring, "")
sat = node(m, unreal.MaterialExpressionSaturate, -100, 100); mel.connect_material_expressions(ring, "", sat, "")
op = bin_(m, unreal.MaterialExpressionMultiply, sat, c1(m, 0.6, -100, 200), 0, 120)
op = bin_(m, unreal.MaterialExpressionMultiply, op, fade(m), 100, 160)
finish(m, p, c3(m, 0.95, 0.97, 1.0, -100, -150), op)
