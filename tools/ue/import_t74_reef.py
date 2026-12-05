"""T74: import the new reef species (tools/blender/ue/reef_more.py) through the usual SourceArt importer.

  /Game/SaltHorizon/Reef/<Name>/SM_<Name>, MI_<Name>, T_<Name>_BC/N/ORM for
  Coral_Elkhorn_A, Coral_Pillar_A, Coral_Boulder_A, Coral_Mushroom_A, Coral_Leather_A, SeaRod_A, Sponge_Tube_A,
  Anemone_A, Seagrass_A (M_Foliage, two-sided, sways), Halimeda_A

Placement is up to the PC thread (L_IslandSlice reef): suggestions are in each asset.json "notes" and in TASKS.md.

Run (editor closed):
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/import_t74_reef.py"
"""
import sys
import unreal

NAMES = ["Coral_Elkhorn_A", "Coral_Pillar_A", "Coral_Boulder_A", "Coral_Mushroom_A", "Coral_Leather_A", "SeaRod_A",
         "Sponge_Tube_A", "Anemone_A", "Seagrass_A", "Halimeda_A"]

sys.path.append("C:/SaltHorizon/tools/ue")
import import_source_art  # noqa: E402

sys.argv = ["import_source_art.py", "Reef", "--only", ",".join(NAMES)]
import_source_art.main()
eal = unreal.EditorAssetLibrary
missing = [n for n in NAMES if not eal.does_asset_exist(f"/Game/SaltHorizon/Reef/{n}/SM_{n}")]
unreal.log_warning(f"T74: imported {len(NAMES) - len(missing)}/{len(NAMES)}, missing {missing}")
