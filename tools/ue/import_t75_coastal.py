"""T75: import the coastal plants (tools/blender/ue/coastal_real.py) through the usual SourceArt importer.

  /Game/SaltHorizon/Nature/<Name>/SM_<Name>, MI_<Name>, T_<Name>_BC/N/ORM for
  Pandanus_A (3 UCX on the trunk), Scaevola_A, BeachCreeper_A, PalmSprout_A, PalmFrond_Fallen_A
  All on M_Foliage (two-sided, wind); the fallen frond lies on the ground, so its MI gets no wind.

Placement is up to the PC thread (L_IslandSlice): suggestions in each asset.json "notes" and in TASKS.md.

Run (editor closed):
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/import_t75_coastal.py"
"""
import sys
import unreal

NAMES = ["Pandanus_A", "Scaevola_A", "BeachCreeper_A", "PalmSprout_A", "PalmFrond_Fallen_A"]
NO_WIND = ["PalmFrond_Fallen_A"]

sys.path.append("C:/SaltHorizon/tools/ue")
import import_source_art  # noqa: E402

sys.argv = ["import_source_art.py", "Nature", "--only", ",".join(NAMES)]
import_source_art.main()

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
for n in NO_WIND:
    path = f"/Game/SaltHorizon/Nature/{n}/MI_{n}"
    mi = eal.load_asset(path)
    if mi is None:
        continue
    for p in ("WindStrength", "WindFlutterStrength"):
        mel.set_material_instance_scalar_parameter_value(mi, p, 0.0)
    mel.update_material_instance(mi)
    eal.save_asset(path, only_if_is_dirty=False)
missing = [n for n in NAMES if not eal.does_asset_exist(f"/Game/SaltHorizon/Nature/{n}/SM_{n}")]
unreal.log_warning(f"T75: imported {len(NAMES) - len(missing)}/{len(NAMES)}, missing {missing}")
