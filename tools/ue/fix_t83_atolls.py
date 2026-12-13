"""T83: the distant atolls had no simple collision (the player fell through to the sea, the station and camps
stood inside the mesh and rendered black): use the complex mesh as collision, like the home island.
Remove the Archipelago_AtollPalm_* palms that float over open water (their island is gone)."""
import sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal

try:
    sm = unreal.load_asset("/Game/SaltHorizon/Environment/Archipelago/SM_Distant_Atoll")
    bs = sm.get_editor_property("body_setup")
    bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    sm.modify()
    unreal.EditorAssetLibrary.save_loaded_asset(sm, False)
    C.log("T83", "atoll collision: complex as simple")

    water = [a for a in C.actor_sub.get_all_level_actors() if a.get_class().get_name().startswith("Water")]
    removed = 0
    for a in list(C.actor_sub.get_all_level_actors()):
        if not a.get_actor_label().startswith("Archipelago_AtollPalm"):
            continue
        o = a.get_actor_location()
        h = unreal.SystemLibrary.line_trace_single(C.world(), unreal.Vector(o.x, o.y, o.z + 50), unreal.Vector(o.x, o.y, -3000),
            unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, water + [a], unreal.DrawDebugTrace.NONE, True)
        gz = h.to_tuple()[4].z if h and h.to_tuple()[0] else None
        if gz is None or o.z - gz > 150:
            C.actor_sub.destroy_actor(a)
            removed += 1
    C.log("T83", f"removed {removed} floating palms")
    C.lvl_sub.save_current_level()
finally:
    unreal.SystemLibrary.quit_editor()
