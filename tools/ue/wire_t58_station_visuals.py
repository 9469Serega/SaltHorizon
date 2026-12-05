"""T58: import the station, furniture, boat and stone build-piece models made by tools/blender/ue/stations_real.py
and wire each into DA_BuildVisuals under its piece row name (Data/BuildPieces.json).

- SourceArt/Models/Stations/Station_<piece>/  -> /Game/SaltHorizon/Stations/Station_<piece>/SM_Station_<piece>
- SourceArt/Models/Raft/Raft_<piece>/ (plank_hull, hull_bow, hull_stern) -> /Game/SaltHorizon/Raft/Raft_<piece>/...
- SourceArt/Models/Build/Build_<piece>/ (stone_floor, stone_wall, stone_wall_door, stone_wall_window) -> /Game/SaltHorizon/Build/...
- HandOffset = identity. Objects: origin at the bottom centre on the floor (Z=0), X forward, inside SizeCm.
  Hull and stone floor tiles: origin at the cell centre, deck/floor top at Z=0. Walls: like the T20 raft walls.
  The sails are wider than their 80x80 cell on purpose (the yard spans Y).
The T20 raft pieces (foundation, floor, wall, ...) are not touched.

Run (editor closed):
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/wire_t58_station_visuals.py"
"""
import json
import os
import sys

import unreal

ROOT = "C:/SaltHorizon"
sys.path.insert(0, f"{ROOT}/tools/ue")
eal = unreal.EditorAssetLibrary

pieces = {r["Name"] for r in json.load(open(f"{ROOT}/Data/BuildPieces.json", encoding="utf-8"))}
T20 = {"foundation", "floor", "wall", "wall_door", "door", "wall_window", "railing", "roof", "stairs"}
src = f"{ROOT}/SourceArt/Models"

found = {}  # piece -> (category, asset name)
for cat, prefix in (("Stations", "Station_"), ("Raft", "Raft_"), ("Build", "Build_")):
    for d in sorted(os.listdir(f"{src}/{cat}")):
        if not d.startswith(prefix) or not os.path.isfile(f"{src}/{cat}/{d}/asset.json"):
            continue
        piece = d[len(prefix):]
        if piece in pieces and piece not in T20:
            found[piece] = (cat, d)
unknown = sorted(set(os.listdir(f"{src}/Stations")) - {v[1] for v in found.values()})
if unknown:
    unreal.log_warning(f"T58: station folders without a piece row (skipped): {unknown}")

# 1) import meshes, textures and material instances with the shared importer
import import_source_art  # noqa: E402

for cat in ("Stations", "Raft", "Build"):
    names = [d for c, d in found.values() if c == cat]
    if names:
        sys.argv = ["import_source_art.py", cat, "--only", ",".join(names)]
        import_source_art.main()

# 2) wire DA_BuildVisuals
DA = "/Game/SaltHorizon/Data/DA_BuildVisuals"
da = unreal.load_asset(DA)
vis = dict(da.get_editor_property("items"))
done, missing = [], []
for piece, (cat, d) in sorted(found.items()):
    sm = unreal.load_asset(f"/Game/SaltHorizon/{cat}/{d}/SM_{d}")
    if sm is None:
        missing.append(piece)
        continue
    v = unreal.SHItemVisual()
    v.set_editor_property("mesh", sm)
    v.set_editor_property("hand_offset", unreal.Transform())
    v.set_editor_property("hide_in_hand", False)
    vis[unreal.Name(piece)] = v
    done.append(piece)
da.set_editor_property("items", vis)
eal.save_asset(DA, only_if_is_dirty=False)
no_model = sorted(p for p in pieces if unreal.Name(p) not in vis or not vis[unreal.Name(p)].get_editor_property("mesh"))
print(f"T58: wired {len(done)} pieces: {done}")
print(f"T58: missing meshes {missing}; pieces still without a model: {no_model}")
print("T58: DONE")
