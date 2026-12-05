"""T72: realistic sand. Imports the 2K sand sets from SourceArt/Textures/Terrain (tools/blender/ue/sand_real.py)
and patches M_IslandTerrain so the sea floor uses rippled seabed sand.

  /Game/SaltHorizon/Materials/Terrain/
    T_Terrain_Sand_BC / _N   replaced in place (were 1K): every existing sand sample picks them up
    T_Terrain_Sand_ORM       new (R AO, G roughness), imported for later use, not wired yet
    T_Seabed_Sand_BC / _N / _ORM   new, one tile = 3 m (11 cm wave ripples, shell hash in the troughs)

Material patch (idempotent: skipped when a T_Seabed_Sand sample already exists): every TextureSample of
T_Terrain_Sand_BC / _N gets a twin that samples T_Seabed_Sand_* with the same UVs scaled by 2.2/3.0, and a Lerp
between them by  Underwater = saturate((SEABED_FROM_Z - WorldZ) / SEABED_BLEND_CM). The Lerp takes over the old
sample's outputs. Above water nothing changes except the sharper 2K texture.

Run (editor closed):
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/build_t72_sand.py"
"""
import os
import unreal

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()

SRC = r"C:\SaltHorizon\SourceArt\Textures\Terrain"
DEST = "/Game/SaltHorizon/Materials/Terrain"
MAT = "/Game/SaltHorizon/Materials/M_IslandTerrain"
SEABED_FROM_Z = -25.0      # cm: sea level is Z 0; the wet band above stays beach sand
SEABED_BLEND_CM = 90.0     # fully seabed sand from ~-1.15 m down
UV_SCALE = 2.2 / 3.0       # beach tile 2.2 m -> seabed tile 3.0 m at the same UVs


def L(*a):
    unreal.log_warning("T72: " + " ".join(str(x) for x in a))


def import_textures():
    names = [f"T_{s}_{k}" for s in ("Terrain_Sand", "Seabed_Sand") for k in ("BC", "N", "ORM")]
    tasks = []
    for nm in names:
        t = unreal.AssetImportTask()
        t.filename = os.path.join(SRC, nm + ".png")
        t.destination_path = DEST
        t.destination_name = nm
        t.replace_existing = True
        t.automated = True
        t.save = False
        tasks.append(t)
    atools.import_asset_tasks(tasks)
    out = {}
    for nm in names:
        tex = eal.load_asset(f"{DEST}/{nm}")
        assert tex, nm
        kind = nm.rsplit("_", 1)[1]
        tex.set_editor_property("srgb", kind == "BC")
        tex.set_editor_property("compression_settings", {
            "BC": unreal.TextureCompressionSettings.TC_DEFAULT,
            "N": unreal.TextureCompressionSettings.TC_NORMALMAP,
            "ORM": unreal.TextureCompressionSettings.TC_MASKS}[kind])
        if kind == "N":
            tex.set_editor_property("flip_green_channel", False)
        tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD)
        eal.save_asset(f"{DEST}/{nm}", only_if_is_dirty=False)
        out[nm] = tex
        L("imported", nm, tex.blueprint_get_size_x(), "px")
    return out


def patch_material(tex):
    m = eal.load_asset(MAT)
    exprs = list(mel.get_material_expressions(m))

    def tex_name(e):
        if not isinstance(e, unreal.MaterialExpressionTextureSample):
            return None
        t = e.get_editor_property("texture")
        return t.get_name() if t else None

    if any((tex_name(e) or "").startswith("T_Seabed_Sand") for e in exprs):
        L("material already patched, only textures refreshed")
        return

    def consumers_of(node):
        out = []
        for e in exprs:
            try:
                ins = mel.get_inputs_for_material_expression(m, e)
                names = mel.get_material_expression_input_names(e)
            except Exception:
                continue
            for idx, i in enumerate(ins):
                if i == node and idx < len(names):
                    out.append((e, names[idx]))
        return out

    def X(cls, x, y):
        return mel.create_material_expression(m, cls, x, y)

    # Underwater mask from world Z
    wp = X(unreal.MaterialExpressionWorldPosition, -2600, -1700)
    wz = X(unreal.MaterialExpressionComponentMask, -2450, -1700)
    wz.set_editor_property("b", True)
    mel.connect_material_expressions(wp, "", wz, "")
    sub = X(unreal.MaterialExpressionSubtract, -2300, -1700)
    sub.set_editor_property("const_a", SEABED_FROM_Z)
    mel.connect_material_expressions(wz, "", sub, "B")           # A (const) - Z
    dv = X(unreal.MaterialExpressionDivide, -2150, -1700)
    dv.set_editor_property("const_b", SEABED_BLEND_CM)
    mel.connect_material_expressions(sub, "", dv, "A")
    uw = X(unreal.MaterialExpressionSaturate, -2000, -1700)
    mel.connect_material_expressions(dv, "", uw, "")

    pairs = {"T_Terrain_Sand_BC": "T_Seabed_Sand_BC", "T_Terrain_Sand_N": "T_Seabed_Sand_N"}
    n = 0
    for e in exprs:
        nm = tex_name(e)
        if nm not in pairs:
            continue
        cons = consumers_of(e)
        uv = mel.get_inputs_for_material_expression(m, e)[0]   # input 0 = UVs
        pos = (e.get_editor_property("material_expression_editor_x"), e.get_editor_property("material_expression_editor_y"))
        y = pos[1] + 90
        sc = X(unreal.MaterialExpressionMultiply, pos[0] - 160, y)
        sc.set_editor_property("const_b", UV_SCALE)
        if uv:
            mel.connect_material_expressions(uv, "", sc, "A")
        else:
            tc = X(unreal.MaterialExpressionTextureCoordinate, pos[0] - 300, y)
            mel.connect_material_expressions(tc, "", sc, "A")
        twin = X(unreal.MaterialExpressionTextureSample, pos[0], y)
        twin.set_editor_property("texture", tex[pairs[nm]])
        twin.set_editor_property("sampler_type", e.get_editor_property("sampler_type"))
        mel.connect_material_expressions(sc, "", twin, "UVs")
        lp = X(unreal.MaterialExpressionLinearInterpolate, pos[0] + 200, pos[1] + 40)
        mel.connect_material_expressions(e, "RGB", lp, "A")
        mel.connect_material_expressions(twin, "RGB", lp, "B")
        mel.connect_material_expressions(uw, "", lp, "Alpha")
        for c, inp in cons:
            mel.connect_material_expressions(lp, "", c, inp)
        n += 1
        L("seabed twin for", e.get_name(), nm, "consumers", [(c.get_name(), i) for c, i in cons])
    assert n, "no T_Terrain_Sand samples found in M_IslandTerrain"
    mel.recompile_material(m)
    eal.save_asset(MAT, only_if_is_dirty=False)
    L("M_IslandTerrain patched,", n, "samples, saved")


tex = import_textures()
patch_material(tex)
L("DONE")
