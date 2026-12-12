"""T80: import the R3 models converted from Poly Haven (CC0) and wire them.

Items    -> DA_ItemVisuals  (herbal_kit, jerrycan, compass; jerrycan_fresh uses the jerrycan mesh)
Stations -> DA_BuildVisuals (salt_pan, signal_fire)
Only these folders are imported, so no other asset is touched.

Run (editor closed):
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/wire_t80_models.py"
"""
import sys

import unreal

ROOT = "C:/SaltHorizon"
sys.path.insert(0, f"{ROOT}/tools/ue")
eal = unreal.EditorAssetLibrary
import import_source_art  # noqa: E402

ITEMS = ["herbal_kit", "jerrycan", "compass"]
ALIASES = {"jerrycan_fresh": "jerrycan"}
STATIONS = ["salt_pan", "signal_fire"]

sys.argv = ["import_source_art.py", "Items", "--only", ",".join(f"Item_{n}" for n in ITEMS)]
import_source_art.main()
sys.argv = ["import_source_art.py", "Stations", "--only", ",".join(f"Station_{n}" for n in STATIONS)]
import_source_art.main()


def wire(da_path, mapping, folder, prefix, hide):
    da = unreal.load_asset(da_path)
    vis = dict(da.get_editor_property("items"))
    for key, model in mapping.items():
        sm = unreal.load_asset(f"/Game/SaltHorizon/{folder}/{prefix}{model}/SM_{prefix}{model}")
        if sm is None:
            unreal.log_error(f"T80: missing mesh for {key}")
            continue
        name = unreal.Name(key)
        v = vis[name] if name in vis else unreal.SHItemVisual()
        v.set_editor_property("mesh", sm)
        v.set_editor_property("hand_offset", unreal.Transform())
        v.set_editor_property("hide_in_hand", hide)
        vis[name] = v
        print(f"T80: {key} -> {sm.get_path_name()}")
    da.set_editor_property("items", vis)
    eal.save_asset(da_path, only_if_is_dirty=False)


items = {n: n for n in ITEMS}
items.update(ALIASES)
wire("/Game/SaltHorizon/Data/DA_ItemVisuals", items, "Items", "Item_", True)
wire("/Game/SaltHorizon/Data/DA_BuildVisuals", {n: n for n in STATIONS}, "Stations", "Station_", False)
print("T80: DONE")
