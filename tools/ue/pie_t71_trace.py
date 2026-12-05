"""T71 debug: what WorldStatic traces hit on the beach and over the reef (ground snapping of crabs and octopuses)."""
import sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
st = {"n": 0}
def tick(dt):
    st["n"] += 1; n = st["n"]
    if n == 10:
        C.lvl_sub.editor_request_begin_play()
    elif n == 120:
        w = unreal.EditorLevelLibrary.get_pie_worlds(False)[0]
        for x, y in ((4540, 410), (8190, 1210)):
            hits = unreal.SystemLibrary.line_trace_multi_for_objects(w, unreal.Vector(x, y, 400), unreal.Vector(x, y, -3000),
                [unreal.ObjectTypeQuery.OBJECT_TYPE_QUERY1], False, [], unreal.DrawDebugTrace.NONE, True)
            C.log("T71T", x, y, [(h.to_tuple()[9].get_name() if h.to_tuple()[9] else None, h.to_tuple()[10].get_name() if h.to_tuple()[10] else None, round(h.to_tuple()[4].z, 1)) for h in hits])
            hits = unreal.SystemLibrary.line_trace_multi(w, unreal.Vector(x, y, 400), unreal.Vector(x, y, -3000),
                unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], unreal.DrawDebugTrace.NONE, True)
            C.log("T71T vis", x, y, [(h.to_tuple()[9].get_name() if h.to_tuple()[9] else None, round(h.to_tuple()[4].z, 1)) for h in hits])
        C.lvl_sub.editor_request_end_play(); st["q"] = n + 30
    elif st.get("q") and n >= st["q"]:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
st["cb"] = unreal.register_slate_post_tick_callback(tick)
