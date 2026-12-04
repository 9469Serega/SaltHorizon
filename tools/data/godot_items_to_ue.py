#!/usr/bin/env python3
"""Convert the Godot item database (Salt Horizon, branch `godot`) into Unreal DataTable JSON.

Step 1 (once, needs Godot 4.3 and a checkout of branch `godot`):
    godot --headless --path <godot_checkout> -s <this_repo>/tools/data/godot_dump_items.gd
    -> writes <godot_checkout>/items.json (all constants of scripts/items.gd)
Step 2:
    python3 tools/data/godot_items_to_ue.py <godot_checkout>/items.json Data/

Writes Data/Items.json, Recipes.json, BuildPieces.json, Research.json, Debris.json and
Strings_RU.csv. Row structs: Source/SaltHorizon/Items/SHItemTypes.h. Godot metres become
centimetres; Godot (x, y-up, z) becomes Unreal (x, y, z-up).
"""
import csv, json, sys
from pathlib import Path

KIND = {"res": "Resource", "food": "Food", "drink": "Drink", "tool": "Tool", "heal": "Heal",
        "gear": "Gear", "trophy": "Trophy", "boat": "Boat", "cup": "Container", "map": "Map"}
SLOT = {"f": "Floor", "w": "Edge", "o": "Object"}
CATEGORY = {"Материалы": "Materials", "Инструменты": "Tools", "Кухня": "Cooking", "Выживание": "Survival",
            "Ныряние": "Diving", "Металл": "Metal", "Транспорт": "Transport"}
STATIONS = {"campfire": "Костёр", "smelter": "Плавильня", "clay_pot": "Глиняный котелок"}


def hex_color(h):
    # sRGB hex -> FLinearColor fields (linear), as the DataTable JSON importer expects.
    def lin(c):
        c /= 255.0
        return round(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4, 4)
    h = h.lstrip("#")
    return {"R": lin(int(h[0:2], 16)), "G": lin(int(h[2:4], 16)), "B": lin(int(h[4:6], 16)), "A": 1.0}


def cost_map(c):
    return {str(k): int(v) for k, v in sorted(c.items())}


def main(src, out_dir):
    d = json.loads(Path(src).read_text(encoding="utf-8"))
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    spoil = d.get("M22_SPOIL_SECS", {})

    items = []
    for iid, v in d["ITEMS"].items():
        treats = v.get("treats")
        cures = [treats] if isinstance(treats, str) else list(treats or [])
        if v.get("cure"):
            cures.append("poison")
        items.append({
            "Name": iid,
            "DisplayName": v["name"],
            "Description": v.get("desc", ""),
            "Kind": KIND[v["kind"]],
            "MaxStack": int(v.get("stack", 1)),
            "Food": float(v.get("food", 0)), "Water": float(v.get("water", 0)),
            "Health": float(v.get("hp", 0)), "Energy": float(v.get("energy", 0)),
            "PoisonChance": float(v.get("poison_chance", 0)),
            "Cures": cures,
            "ReturnsItem": v.get("returns", "None"),
            "Damage": float(v.get("dmg", 0)), "ReachCm": float(v.get("reach", 0)) * 100.0,
            "ChopMultiplier": float(v.get("chop", 1)),
            "SpoilSeconds": float(spoil.get(iid, 0)),
            "ModelName": v.get("model", iid),
            "IconTint": hex_color(v.get("icon", "#ffffff")),
        })

    recipes, seen = [], {}
    for r in d["RECIPES"]:
        o = r["out"]; seen[o] = seen.get(o, 0) + 1
        recipes.append({
            "Name": o if seen[o] == 1 else f"{o}_{seen[o]}",
            "Output": o, "OutputCount": int(r.get("n", 1)),
            "Cost": cost_map(r["cost"]),
            "RequiredTool": r.get("tool", "None"),
            "Station": r.get("station", "None"),
            "Research": r.get("research", "None"),
            "Category": CATEGORY[r["cat"]],
            "ReturnsItem": r.get("returns", "None"),
        })

    order = {k: i for i, k in enumerate(d["BUILD_ORDER"])}
    pieces = []
    for pid, v in d["PIECES"].items():
        bx = v.get("box", [0, 0, 0])
        flags = [f for f in ("hull", "raft_only", "door", "window", "stairs", "stern", "bow", "boat", "free", "no_collide") if v.get(f)]
        pieces.append({
            "Name": pid, "DisplayName": v["name"], "Slot": SLOT[v["slot"]],
            "Cost": cost_map(v.get("cost", {})), "MaxHealth": float(v.get("hp", 100)),
            "Research": v.get("research", "None"),
            "SizeCm": {"X": round(bx[0] * 100, 1), "Y": round(bx[2] * 100, 1), "Z": round(bx[1] * 100, 1)},
            "OffsetZCm": round(float(v.get("box_y", 0)) * 100, 1),
            "Flags": flags, "MenuOrder": order.get(pid, 999),
        })

    research = [{"Name": r["id"], "DisplayName": r["name"], "Description": r.get("desc", ""),
                 "NeedsItems": list(r.get("needs", []))} for r in d["RESEARCH"]]

    debris = []
    for k, v in d["DEBRIS"].items():
        debris.append({"Name": k, "Weight": int(d["DEBRIS_WEIGHTS"].get(k, 1)), "ModelName": v.get("model", k),
                       "Loot": [{"Item": i, "Min": int(mm[0]), "Max": int(mm[1])} for i, mm in sorted(v.get("loot", {}).items())]})

    for name, rows in (("Items", items), ("Recipes", recipes), ("BuildPieces", pieces), ("Research", research), ("Debris", debris)):
        (out / f"{name}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    with open(out / "Strings_RU.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["Key", "SourceString"])
        for ru, en in CATEGORY.items():
            w.writerow([f"Category.{en}", ru])
        for st, ru in STATIONS.items():
            w.writerow([f"Station.{st}", ru])
    print(f"{len(items)} items, {len(recipes)} recipes, {len(pieces)} pieces, {len(research)} research, {len(debris)} debris")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
