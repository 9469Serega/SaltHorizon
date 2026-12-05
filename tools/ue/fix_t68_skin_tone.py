"""T68: the skin tone is now baked into T_FPArms_BC (linear x (1.22, 1.13, 1.07), the tint the PC thread found in
game). Re-imports the texture over the existing asset and puts MI_FPArms' Tint back to white, so the tone is not
applied twice.

Run (editor closed):
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/fix_t68_skin_tone.py"
"""
import unreal

eal = unreal.EditorAssetLibrary
DEST = "/Game/SaltHorizon/Characters/FPArms"
t = unreal.AssetImportTask()
t.filename = "C:/SaltHorizon/SourceArt/Models/Characters/FPArms/T_FPArms_BC.png"
t.destination_path = DEST
t.destination_name = "T_FPArms_BC"
t.replace_existing = True
t.automated = True
t.save = False
unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
tex = eal.load_asset(f"{DEST}/T_FPArms_BC")
tex.set_editor_property("srgb", True)
tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)
tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_CHARACTER)
eal.save_asset(f"{DEST}/T_FPArms_BC", only_if_is_dirty=False)
mi = eal.load_asset(f"{DEST}/MI_FPArms")
unreal.MaterialEditingLibrary.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(1, 1, 1, 1))
unreal.MaterialEditingLibrary.update_material_instance(mi)
eal.save_asset(f"{DEST}/MI_FPArms", only_if_is_dirty=False)
print("T68 skin tone: T_FPArms_BC re-imported, MI_FPArms Tint = 1")
