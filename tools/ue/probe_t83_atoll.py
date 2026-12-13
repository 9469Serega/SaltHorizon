import sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal

def tr(x, y, cx):
    h = unreal.SystemLibrary.line_trace_single(C.world(), unreal.Vector(x, y, 5000), unreal.Vector(x, y, -5000),
        unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, cx, [a for a in C.actor_sub.get_all_level_actors() if a.get_class().get_name().startswith("Water")], unreal.DrawDebugTrace.NONE, True)
    if h:
        t = h.to_tuple()
        return (round(t[4].z), t[9].get_actor_label() if t[9] else None)
try:
  for a in C.actor_sub.get_all_level_actors():
      lab = a.get_actor_label()
      if lab.startswith("T55_Atoll_") and "Palm" not in lab or lab in ("IslandSlice_Terrain",) or lab.startswith("Archipelago") and "Palm" not in lab:
          smc = a.get_component_by_class(unreal.StaticMeshComponent)
          sm = smc.static_mesh if smc else None
          bs = sm.get_editor_property("body_setup") if sm else None
          flag = bs.get_editor_property("collision_trace_flag") if bs else None
          geo = bs.get_editor_property("agg_geom") if bs else None
          n = None
          o = a.get_actor_location()
          C.log("T83", f"{lab}: mesh {sm.get_path_name() if sm else None} flag {flag} convex/box {n} prof {smc.get_collision_profile_name() if smc else None} simple {tr(o.x+3000, o.y, False)} complex {tr(o.x+3000, o.y, True)}")
  palms = [a for a in C.actor_sub.get_all_level_actors() if a.get_actor_label().startswith("Archipelago")]
  C.log("T83", f"archipelago actors {len(palms)}: " + ", ".join(sorted({a.get_actor_label().rstrip('0123456789_') for a in palms})))
finally:
  unreal.SystemLibrary.quit_editor()
