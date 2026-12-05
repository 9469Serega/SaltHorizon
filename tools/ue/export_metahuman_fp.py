"""Export the survivor's MetaHuman body and outfit meshes (LOD0) to FBX for cutting the first-person arms in Blender."""
import unreal
OUT = r"C:\SaltHorizon\SourceArt\Characters\MetaHuman"
def log(*a): unreal.log_warning("MHEXP: " + " ".join(str(x) for x in a))
for p, name in [("/Game/SaltHorizon/Characters/MetaHuman/Survivor/Survivor/Body/SKM_MHC_Survivor_BodyMesh", "MH_Body"),
                ("/Game/SaltHorizon/Characters/MetaHuman/Survivor/Survivor/Clothing/MHC_Survivor_Outfits", "MH_Outfit")]:
    a = unreal.load_asset(p)
    t = unreal.AssetExportTask()
    t.object = a; t.filename = OUT + "\\" + name + ".fbx"; t.automated = True; t.prompt = False; t.replace_identical = True
    o = unreal.FbxExportOption(); o.level_of_detail = False; o.collision = False; o.export_morph_targets = False
    t.options = o
    log(name, unreal.Exporter.run_asset_export_task(t), [m.get_editor_property("material_slot_name") for m in a.materials])
unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
