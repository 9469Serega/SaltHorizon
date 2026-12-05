"""T67: import the first-person arm clips A_FP_* onto SK_Mannequin and switch the arms of
BP_FirstPersonCharacter to the native USHFPArmsAnimInstance (no AnimBP graph needed: it loads the
clips from /Game/SaltHorizon/Characters/FPArms by name).

Run (after the C++ of claude/T67-fp-arms-anims is compiled):
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -dpcvars="Interchange.FeatureFlags.Import.FBX=0" -run=pythonscript -script="C:/SaltHorizon/tools/ue/import_t67_fp_arms_anims.py"
"""
import unreal

eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()

SRC_DIR = "C:/SaltHorizon/SourceArt/Models/Characters/FPArms"
DEST_DIR = "/Game/SaltHorizon/Characters/FPArms"
SKEL_PATH = "/Game/Characters/Mannequins/Meshes/SK_Mannequin"
BP_PATH = "/Game/FirstPerson/Blueprints/BP_FirstPersonCharacter"

CLIPS = [
    "A_FP_Idle", "A_FP_Walk", "A_FP_Run", "A_FP_JumpStart", "A_FP_Fall", "A_FP_Land",
    "A_FP_Swim", "A_FP_SwimUnder", "A_FP_Dive", "A_FP_Climb", "A_FP_PickUp", "A_FP_Eat", "A_FP_Drink",
    "A_FP_Hold_Knife", "A_FP_Hold_Spear", "A_FP_Hold_Axe",
    "A_FP_Strike_Knife", "A_FP_Strike_Spear", "A_FP_Strike_Axe",
]
LOOPS = {"A_FP_Idle", "A_FP_Walk", "A_FP_Run", "A_FP_Fall", "A_FP_Swim", "A_FP_SwimUnder", "A_FP_Climb",
         "A_FP_Hold_Knife", "A_FP_Hold_Spear", "A_FP_Hold_Axe"}

skel = eal.load_asset(SKEL_PATH)
assert skel is not None, f"Skeleton not found: {SKEL_PATH}"

ok = 0
for name in CLIPS:
    o = unreal.FbxImportUI()
    o.import_mesh = False
    o.import_as_skeletal = False
    o.import_animations = True
    o.import_textures = False
    o.import_materials = False
    o.mesh_type_to_import = unreal.FBXImportType.FBXIT_ANIMATION
    o.skeleton = skel
    o.automated_import_should_detect_type = False
    ad = o.anim_sequence_import_data
    ad.set_editor_property("import_bone_tracks", True)
    ad.set_editor_property("remove_redundant_keys", False)
    ad.set_editor_property("animation_length", unreal.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)

    t = unreal.AssetImportTask()
    t.filename = f"{SRC_DIR}/{name}.fbx"
    t.destination_path = DEST_DIR
    t.destination_name = name
    t.replace_existing = True
    t.replace_existing_settings = True
    t.automated = True
    t.save = False
    t.options = o
    atools.import_asset_tasks([t])
    seq = eal.load_asset(f"{DEST_DIR}/{name}")
    if not seq:
        unreal.log_error(f"T67: failed to import {name}")
        continue
    # first-person only: no root motion, loop flag for the loops
    try:
        seq.set_editor_property("enable_root_motion", False)
        seq.set_editor_property("loop", name in LOOPS)
    except Exception as e:  # property names differ between engine versions; harmless
        unreal.log_warning(f"T67: {name}: {e}")
    eal.save_asset(f"{DEST_DIR}/{name}", only_if_is_dirty=False)
    ok += 1
    print(f"T67: {name} OK | {seq.get_editor_property('sequence_length'):.2f}s")

print(f"T67: imported {ok}/{len(CLIPS)} clips")

# Switch the first-person arms to the native anim instance.
bp = eal.load_asset(BP_PATH)
cls = unreal.load_class(None, "/Script/SaltHorizon.SHFPArmsAnimInstance")
if bp and cls:
    cdo = unreal.get_default_object(bp.generated_class())
    fp = cdo.get_editor_property("first_person_mesh")
    if fp:
        fp.set_editor_property("animation_mode", unreal.AnimationMode.ANIMATION_BLUEPRINT)
        fp.set_editor_property("anim_class", cls)
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        eal.save_asset(BP_PATH, only_if_is_dirty=False)
        print("T67: FirstPersonMesh -> SHFPArmsAnimInstance OK")
    else:
        unreal.log_warning("T67: first_person_mesh not found on the BP CDO; set Anim Class by hand")
else:
    unreal.log_warning("T67: BP or class missing (is the C++ compiled?)")

print("T67: DONE")
