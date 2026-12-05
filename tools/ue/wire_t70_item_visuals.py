"""T70: import the item models (SourceArt/Models/Items/Item_<item>/, tools/blender/ue/items_real.py) and wire each
into DA_ItemVisuals under its item row name (Data/Items.json).

- Mesh  -> /Game/SaltHorizon/Items/Item_<item>/SM_Item_<item>
- HandOffset = identity: tool models have the grip at the origin, X forward, working edge +Z
  (tune per tool in PIE, like the knife in set_knife_hand_offset.py).
- bHideInHand = True for everything that is not Kind "Tool" (resources, food, drinks, gear, trophies, map, canoe).
Entries that already exist with their own mesh (knife, spear, hook, coconut) are left as they are.

Run (editor closed):
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/wire_t70_item_visuals.py"
then re-render the icons with rendering on: run_map.sh L_IslandSlice render_t64_item_icons.py <log>
"""
import json
import os
import sys

import unreal

ROOT = "C:/SaltHorizon"
sys.path.insert(0, f"{ROOT}/tools/ue")
eal = unreal.EditorAssetLibrary

items = json.load(open(f"{ROOT}/Data/Items.json", encoding="utf-8"))
kind = {r["Name"]: r.get("Kind", "") for r in items}
src = f"{ROOT}/SourceArt/Models/Items"
have = sorted(d[len("Item_"):] for d in os.listdir(src) if d.startswith("Item_") and os.path.isfile(f"{src}/{d}/asset.json"))
unknown = [n for n in have if n not in kind]
if unknown:
    unreal.log_warning(f"T70: models without an item row (skipped): {unknown}")
have = [n for n in have if n in kind]

# 1) import the meshes, textures and material instances with the shared importer
import import_source_art  # noqa: E402
sys.argv = ["import_source_art.py", "Items", "--only", ",".join(f"Item_{n}" for n in have)]
import_source_art.main()

# 2) wire DA_ItemVisuals
DA = "/Game/SaltHorizon/Data/DA_ItemVisuals"
da = unreal.load_asset(DA)
vis = dict(da.get_editor_property("items"))
done, kept, missing = [], [], []
for n in have:
    key = unreal.Name(n)
    if n in ("knife", "spear", "hook", "coconut") and key in vis and vis[key].get_editor_property("mesh"):
        kept.append(n)
        continue
    sm = unreal.load_asset(f"/Game/SaltHorizon/Items/Item_{n}/SM_Item_{n}")
    if sm is None:
        missing.append(n)
        continue
    v = vis[key] if key in vis else unreal.SHItemVisual()
    v.set_editor_property("mesh", sm)
    v.set_editor_property("hand_offset", unreal.Transform())
    v.set_editor_property("hide_in_hand", kind[n] != "Tool")
    vis[key] = v
    done.append(n)
da.set_editor_property("items", vis)
eal.save_asset(DA, only_if_is_dirty=False)
no_model = sorted(k for k in kind if unreal.Name(k) not in vis or not vis[unreal.Name(k)].get_editor_property("mesh"))
print(f"T70: wired {len(done)} items, kept {kept}, missing meshes {missing}")
print(f"T70: items still without a model: {no_model}")
print("T70: DONE")
