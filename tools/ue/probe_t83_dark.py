"""T83: what is over/around the weather station (objects there render black) and under the floating palms."""
import sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal

pts = {"station": unreal.Vector(-48318, 148318, 530), "palms": unreal.Vector(-37000, 93000, 0), "home": unreal.Vector(4290, 330, 100)}
for name, p in pts.items():
    for a in C.actor_sub.get_all_level_actors():
        o, e = a.get_actor_bounds(False)
        if abs(p.x - o.x) <= e.x and abs(p.y - o.y) <= e.y and e.x < 400000:
            C.log("T83", f"{name}: inside {a.get_actor_label()} [{a.get_class().get_name()}] o=({o.x:.0f},{o.y:.0f},{o.z:.0f}) e=({e.x:.0f},{e.y:.0f},{e.z:.0f}) hidden={a.is_hidden_ed()}")
    hits = unreal.SystemLibrary.line_trace_multi(C.world(), unreal.Vector(p.x, p.y, p.z + 200), unreal.Vector(p.x, p.y, p.z + 100000),
                                                 unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, [], unreal.DrawDebugTrace.NONE, True)
    for h in hits or []:
        t = h.to_tuple()
        C.log("T83", f"{name}: above hit {t[9].get_actor_label() if t[9] else None} z={t[4].z:.0f}")
for a in C.actor_sub.get_all_level_actors():
    cn = a.get_class().get_name()
    if "Light" in cn or "Fog" in cn or "PostProcess" in cn or "Sky" in cn or "Cloud" in cn:
        C.log("T83", f"light: {a.get_actor_label()} [{cn}] at {a.get_actor_location()}")
unreal.SystemLibrary.quit_editor()
