"""T51: Create AM_FP_Strike and AM_FP_Swim AnimMontages from A_FP_Strike / A_FP_Swim on SK_Mannequin,
and inspect BP_FirstPersonCharacter's FirstPersonMesh AnimClass for Docs/FP_ARMS_ANIM_CONTRACT.md.

Run:
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/build_t51_fp_montages.py"
"""
import unreal

eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
DEST_DIR = "/Game/SaltHorizon/Characters/FPArms"


def make_montage(seq_name: str, montage_name: str, blend_in: float, blend_out: float):
    seq = eal.load_asset(f"{DEST_DIR}/{seq_name}")
    assert seq is not None, f"Missing AnimSequence: {DEST_DIR}/{seq_name}"
    mpath = f"{DEST_DIR}/{montage_name}"
    if eal.does_asset_exist(mpath):
        eal.delete_asset(mpath)
    factory = unreal.AnimMontageFactory()
    factory.set_editor_property("source_animation", seq)
    factory.set_editor_property("target_skeleton", seq.get_editor_property("skeleton"))
    montage = atools.create_asset(montage_name, DEST_DIR, unreal.AnimMontage, factory)
    assert montage is not None, f"Failed to create {montage_name}"
    try:
        bi = montage.get_editor_property("blend_in")
        bi.set_editor_property("blend_time", blend_in)
        montage.set_editor_property("blend_in", bi)
        bo = montage.get_editor_property("blend_out")
        bo.set_editor_property("blend_time", blend_out)
        montage.set_editor_property("blend_out", bo)
    except Exception as e:
        print(f"T51: blend note for {montage_name}: {e}")
    eal.save_asset(mpath, only_if_is_dirty=False)
    slots = [str(s.get_editor_property("slot_name")) for s in montage.get_editor_property("slot_anim_tracks")]
    print(f"T51: Created {mpath} OK | len={montage.get_editor_property('sequence_length'):.2f}s | slots={slots}")
    return montage


make_montage("A_FP_Strike", "AM_FP_Strike", 0.08, 0.14)
make_montage("A_FP_Swim", "AM_FP_Swim", 0.18, 0.20)

# Inspect BP_FirstPersonCharacter FirstPersonMesh AnimClass & sockets
bp = eal.load_asset("/Game/FirstPerson/Blueprints/BP_FirstPersonCharacter")
if bp:
    cdo = unreal.get_default_object(bp.generated_class())
    fp = cdo.get_editor_property("first_person_mesh")
    if fp:
        skm = fp.get_editor_property("skeletal_mesh_asset")
        anim_cls = fp.get_editor_property("anim_class")
        print(f"T51: BP_FirstPersonCharacter.FirstPersonMesh -> mesh={skm.get_path_name() if skm else None} | anim_class={anim_cls.get_path_name() if anim_cls else None}")

print("T51: DONE")
