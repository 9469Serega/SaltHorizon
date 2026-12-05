"""Import the MetaHuman first-person arms and sleeves (cut in Blender, tools/blender/ue/mh_fp_arms.py) and give them
the survivor's baked skin and shirt materials."""
import unreal
def log(*a): unreal.log_warning("MHIMP: " + " ".join(str(x) for x in a))
SRC = r"C:\SaltHorizon\SourceArt\Characters\MetaHuman"
DST = "/Game/SaltHorizon/Characters/MetaHuman/FP"
MH = "/Game/SaltHorizon/Characters/MetaHuman/Survivor/Survivor"
MATS = {"SK_MH_FPArms": {"*": MH + "/Body/Materials/MI_Body_Baked_VT"},
        "SK_MH_FPSleeves": {"Shirt": MH + "/Clothing/MI_WI_DefaultGarment_M_DG_bodyShapeE_Shirt", "Short": MH + "/Clothing/MI_WI_DefaultGarment_M_DG_bodyShapeE_Short"}}
for old in ("SK_MH_FPArms", "SK_MH_FPArms_Skeleton", "SK_MH_FPArms_PhysicsAsset"):
    if unreal.EditorAssetLibrary.does_asset_exist(DST + "/" + old):
        unreal.EditorAssetLibrary.delete_asset(DST + "/" + old)
for fbx, name in [("MH_FPArms.fbx", "SK_MH_FPArms")]:  # short sleeves: nothing of the shirt reaches the forearms
    t = unreal.AssetImportTask()
    t.filename = SRC + "\\" + fbx; t.destination_path = DST; t.destination_name = name
    t.automated = True; t.replace_existing = True; t.save = True
    ui = unreal.FbxImportUI()
    ui.import_mesh = True; ui.import_as_skeletal = True; ui.import_animations = False; ui.import_materials = False; ui.import_textures = False
    ui.mesh_type_to_import = unreal.FBXImportType.FBXIT_SKELETAL_MESH
    ui.skeletal_mesh_import_data.set_editor_property("import_morph_targets", False)
    ui.skeletal_mesh_import_data.set_editor_property("convert_scene", True)
    # on the mannequin skeleton: the first-person mesh plays every A_FP_* clip on it directly
    ui.skeleton = unreal.load_asset("/Game/Characters/Mannequins/Meshes/SK_Mannequin")
    ui.create_physics_asset = False
    t.options = ui
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    m = unreal.load_asset(DST + "/" + name)
    if not m:
        log("FAILED import", fbx); continue
    mats = m.materials
    for i, sm in enumerate(mats):
        slot = str(sm.get_editor_property("material_slot_name"))
        want = MATS[name].get("*") or next((v for k, v in MATS[name].items() if k in slot), None)
        if want:
            sm.set_editor_property("material_interface", unreal.load_asset(want)); mats[i] = sm
    m.set_editor_property("materials", mats)
    unreal.EditorAssetLibrary.save_asset(DST + "/" + name, only_if_is_dirty=False)
    log(name, "socket HandGrip_R", m.find_socket("HandGrip_R"), "skeleton", m.skeleton.get_path_name(), "bounds", m.get_bounds().box_extent, "slots", [str(x.get_editor_property("material_slot_name")) for x in m.materials])
unreal.EditorAssetLibrary.save_directory(DST, only_if_is_dirty=False, recursive=True)
unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
