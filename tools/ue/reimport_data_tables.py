"""Reimport Data/*.json into the DataTables (Data/README.md). Run headless:
UnrealEditor-Cmd SaltHorizon.uproject -run=pythonscript -script=C:/SaltHorizon/tools/ue/reimport_data_tables.py -nullrhi
Only the tables named in SH_TABLES (comma list, default all) are filled."""
import os
import unreal
TABLES = {
    "Items": "DT_Items", "Recipes": "DT_Recipes", "BuildPieces": "DT_BuildPieces",
    "Research": "DT_Research", "Debris": "DT_Debris",
}
want = [t for t in os.environ.get("SH_TABLES", ",".join(TABLES)).split(",") if t]
for name in want:
    path = f"/Game/SaltHorizon/Data/{TABLES[name]}"
    dt = unreal.EditorAssetLibrary.load_asset(path)
    ok = unreal.DataTableFunctionLibrary.fill_data_table_from_json_file(dt, f"C:/SaltHorizon/Data/{name}.json")
    rows = unreal.DataTableFunctionLibrary.get_data_table_row_names(dt)
    unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)
    unreal.log_warning(f"SHDATA {name} -> {TABLES[name]} ok={ok} rows={len(rows)}")
