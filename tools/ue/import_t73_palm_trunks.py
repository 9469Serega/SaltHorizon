"""T73: realistic palm trunks. Re-imports SM_PalmCoconut_A..C (new slot 1 "Trunk": dense trunk with real leaf-scar
rings, roots at the foot) and gives the trunk its own tiling bark.

  /Game/SaltHorizon/Nature/PalmTrunk/T_PalmTrunk_BC (alpha = lichen mask) / _N / _ORM   2048 x 4096
  /Game/SaltHorizon/Materials/M_PalmTrunk   copy of M_Foliage (same wind WPO, so the trunk stays glued to the crown),
                                            Default Lit, one-sided, base colour = bark + lichen (LichenColor, LichenAmount)
  /Game/SaltHorizon/Nature/PalmCoconut_X/MI_PalmCoconut_X_Trunk   wind parameters copied from the crown MI

UVs of the trunk: U = once around, V = 2.4 m of trunk per tile (texture is 2048 wide x 4096 tall).
Foliage instances keep working: the static meshes are re-imported in place under the same names.

Run (editor closed):
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/import_t73_palm_trunks.py"
"""
import os
import sys
import unreal

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()

ROOT = "C:/SaltHorizon"
TEX_SRC = f"{ROOT}/SourceArt/Textures/Nature"
TEX_DEST = "/Game/SaltHorizon/Nature/PalmTrunk"
MAT_DIR = "/Game/SaltHorizon/Materials"
PALMS = ["PalmCoconut_A", "PalmCoconut_B", "PalmCoconut_C"]
WIND_PARAMS = ["WindHeightScale", "WindStrength", "WindFlutterStrength"]


def L(*a):
    unreal.log_warning("T73: " + " ".join(str(x) for x in a))


def import_bark():
    out = {}
    for k in ("BC", "N", "ORM"):
        nm = f"T_PalmTrunk_{k}"
        t = unreal.AssetImportTask()
        t.filename = f"{TEX_SRC}/{nm}.png"
        t.destination_path = TEX_DEST
        t.destination_name = nm
        t.replace_existing = True
        t.automated = True
        t.save = False
        atools.import_asset_tasks([t])
        tex = eal.load_asset(f"{TEX_DEST}/{nm}")
        assert tex, nm
        tex.set_editor_property("srgb", k == "BC")
        tex.set_editor_property("compression_settings", {
            "BC": unreal.TextureCompressionSettings.TC_DEFAULT,
            "N": unreal.TextureCompressionSettings.TC_NORMALMAP,
            "ORM": unreal.TextureCompressionSettings.TC_MASKS}[k])
        if k == "N":
            tex.set_editor_property("flip_green_channel", False)
        tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD)
        eal.save_asset(f"{TEX_DEST}/{nm}", only_if_is_dirty=False)
        out[k] = tex
    L("bark textures imported")
    return out


def trunk_material():
    path = f"{MAT_DIR}/M_PalmTrunk"
    if eal.does_asset_exist(path):
        L("M_PalmTrunk exists, kept")
        return eal.load_asset(path)
    src = eal.load_asset(f"{MAT_DIR}/M_Foliage")
    m = atools.duplicate_asset("M_PalmTrunk", MAT_DIR, src)
    assert m, "duplicate M_Foliage failed"
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    m.set_editor_property("two_sided", False)
    bc = None
    for e in mel.get_material_expressions(m):
        if isinstance(e, unreal.MaterialExpressionTextureSampleParameter2D) and \
                str(e.get_editor_property("parameter_name")) == "BaseColorTex":
            bc = e
    assert bc, "BaseColorTex parameter not found in M_Foliage copy"
    x, y = bc.get_editor_property("material_expression_editor_x"), bc.get_editor_property("material_expression_editor_y")
    lc = mel.create_material_expression(m, unreal.MaterialExpressionVectorParameter, x, y - 260)
    lc.set_editor_property("parameter_name", "LichenColor")
    lc.set_editor_property("default_value", unreal.LinearColor(0.45, 0.46, 0.38, 1.0))   # linear, ~sRGB 0.70 0.71 0.65
    la = mel.create_material_expression(m, unreal.MaterialExpressionScalarParameter, x, y - 120)
    la.set_editor_property("parameter_name", "LichenAmount")
    la.set_editor_property("default_value", 0.6)
    tint = mel.create_material_expression(m, unreal.MaterialExpressionVectorParameter, x, y - 400)
    tint.set_editor_property("parameter_name", "BarkTint")
    tint.set_editor_property("default_value", unreal.LinearColor(1.0, 1.0, 1.0, 1.0))
    am = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, x + 260, y - 140)
    mel.connect_material_expressions(bc, "A", am, "A")
    mel.connect_material_expressions(la, "", am, "B")
    tm = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, x + 260, y - 320)
    mel.connect_material_expressions(bc, "RGB", tm, "A")
    mel.connect_material_expressions(tint, "", tm, "B")
    lp = mel.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, x + 460, y - 220)
    mel.connect_material_expressions(tm, "", lp, "A")
    mel.connect_material_expressions(lc, "", lp, "B")
    mel.connect_material_expressions(am, "", lp, "Alpha")
    mel.connect_material_property(lp, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    L("M_PalmTrunk created from M_Foliage (wind kept), Default Lit, one-sided")
    return m


def main():
    tex = import_bark()
    parent = trunk_material()

    sys.path.append(f"{ROOT}/tools/ue")
    import import_source_art
    sys.argv = ["import_source_art.py", "Nature", "--only", ",".join(PALMS)]
    import_source_art.main()

    for name in PALMS:
        dest = f"/Game/SaltHorizon/Nature/{name}"
        crown = eal.load_asset(f"{dest}/MI_{name}")
        mi_path = f"{dest}/MI_{name}_Trunk"
        mi = eal.load_asset(mi_path) if eal.does_asset_exist(mi_path) else \
            atools.create_asset(f"MI_{name}_Trunk", dest, unreal.MaterialInstanceConstant,
                                unreal.MaterialInstanceConstantFactoryNew())
        mel.set_material_instance_parent(mi, parent)
        mel.set_material_instance_texture_parameter_value(mi, "BaseColorTex", tex["BC"])
        mel.set_material_instance_texture_parameter_value(mi, "NormalTex", tex["N"])
        mel.set_material_instance_texture_parameter_value(mi, "ORMTex", tex["ORM"])
        for p in WIND_PARAMS:  # identical wind on trunk and crown, or the crown slides off the trunk
            v = mel.get_material_instance_scalar_parameter_value(crown, p)
            mel.set_material_instance_scalar_parameter_value(mi, p, v)
        mel.update_material_instance(mi)
        eal.save_asset(mi_path, only_if_is_dirty=False)

        sm = eal.load_asset(f"{dest}/SM_{name}")
        n = 0
        for i, s in enumerate(sm.static_materials):
            if "trunk" in str(s.material_slot_name).lower():
                sm.set_material(i, mi)
                n += 1
        assert n == 1, f"{name}: Trunk slot not found ({[str(s.material_slot_name) for s in sm.static_materials]})"
        eal.save_asset(sm.get_path_name(), only_if_is_dirty=False)
        L(name, "slots", [str(s.material_slot_name) for s in sm.static_materials], "trunk MI", mi.get_name())
    L("DONE")


main()
