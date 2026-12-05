"""T63 PIE check: walk on grass and on beach sand, add an item (pickup), switch hotbar slot,
dive for 5 s and surface. Sound plays are logged by ASHCharacter as 'SHSound ...' (LogTemp Verbose)."""
import sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
st = {"n": 0, "move": None, "down": False}

def pawn():
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    w = ws[0] if ws else None
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    return pc, (pc.get_controlled_pawn() if pc else None), w

def comp(p, cls_name):
    for c in p.get_components_by_class(unreal.ActorComponent):
        if c.get_class().get_name() == cls_name:
            return c

def ground(w, p, x, y):
    h = unreal.SystemLibrary.line_trace_single(w, unreal.Vector(x, y, 3000), unreal.Vector(x, y, -3000),
        unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [p], unreal.DrawDebugTrace.NONE, True)
    t = h.to_tuple() if h else None
    return (float(t[4].z), t[9]) if t and t[0] else (None, None)

def beach_point(w, p):
    for i in range(60):
        f = i / 59.0
        x = 1500 + (6325 - 1500) * f; y = -1500 + (3080 + 1500) * f
        z, a = ground(w, p, x, y)
        if z is not None and 45 < z < 130:
            return unreal.Vector(x, y, z + 110)

def rock_point(w, p):
    for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.StaticMeshActor):
        smc = a.static_mesh_component
        m = smc.static_mesh if smc else None
        if m and "Rock" in m.get_name():
            o, e = a.get_actor_bounds(False)
            if 120 < e.x < 400 and 120 < e.y < 400 and o.z + e.z > 30:
                return unreal.Vector(o.x, o.y, o.z + e.z + 120), m.get_name()
    return None, None

def tick(dt):
    st["n"] += 1; n = st["n"]
    pc, p, w = pawn() if n > 12 else (None, None, None)
    if n == 10:
        C.lvl_sub.editor_request_begin_play()
    elif n == 30 and w:
        unreal.SystemLibrary.execute_console_command(w, "log LogTemp Verbose")
    elif n == 80 and p:
        C.log("T63", "phase grass"); p.set_actor_location(unreal.Vector(1500, -1500, 400), False, True)
        pc.set_control_rotation(unreal.Rotator(roll=0, pitch=0, yaw=40)); st["move"] = 1.0
    elif n == 140 and w:
        C.log("T63", "fps", unreal.GameplayStatics.get_time_seconds(w))
    elif n == 200 and p:
        bp = beach_point(w, p)
        C.log("T63", "phase sand", bp)
        if bp:
            p.set_actor_location(bp, False, True)
        pc.set_control_rotation(unreal.Rotator(roll=0, pitch=0, yaw=-50))
    elif n == 260 and p:
        rp, name = rock_point(w, p)
        C.log("T63", "phase rock", rp, name)
        if rp:
            p.set_actor_location(rp, False, True); st["move"] = 0.35
    elif n == 320 and p:
        st["move"] = None
        inv = comp(p, "SHInventoryComponent")
        C.log("T63", "phase pickup", inv)
        if inv:
            inv.add_item("wood", 2)
    elif n == 360 and p:
        inv = comp(p, "SHInventoryComponent")
        C.log("T63", "phase hotbar")
        if inv:
            inv.select_hotbar_slot(2)
    elif n == 400 and p:
        C.log("T63", "phase dive"); p.set_actor_location(unreal.Vector(6325, 3080, -250), False, True)
        st["down"] = True
    elif n == 900 and p:
        C.log("T63", "phase surface"); st["down"] = False
        p.set_actor_location(unreal.Vector(6325, 3080, 10), False, True)
    elif n == 1020:
        C.lvl_sub.editor_request_end_play()
    elif n >= 1060:
        unreal.unregister_slate_post_tick_callback(st["cb"])
        unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
    if p and st["move"]:
        p.add_movement_input(p.get_actor_forward_vector(), st["move"], True)
    if p and st["down"]:
        p.add_movement_input(unreal.Vector(0, 0, -1), 1.0, True)

st["cb"] = unreal.register_slate_post_tick_callback(tick)
