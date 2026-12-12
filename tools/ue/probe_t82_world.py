"""T82: print the atolls and the wreck of L_IslandSlice (positions for Story.json)."""
import sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
out = []
for a in C.actor_sub.get_all_level_actors():
    lbl = a.get_actor_label()
    if (lbl.startswith("T55_Atoll_") and "_Palm" not in lbl) or lbl.startswith("T41_Wreck_") or lbl.startswith("Archipelago") or "Shark" in lbl or "Barracuda" in lbl:
        o, e = a.get_actor_bounds(False)
        out.append(f"{lbl} | {a.get_class().get_name()} | loc {a.get_actor_location()} | ext {e}")
for x in sorted(out):
    unreal.log_warning("T82PROBE " + x)
unreal.SystemLibrary.quit_editor()
