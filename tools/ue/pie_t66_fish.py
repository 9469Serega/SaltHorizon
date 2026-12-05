"""T66 PIE check: put the player under water ~3.5 m from a reef fish looking at it and shoot a few frames;
log fish scale and custom primitive data (tail phase/amplitude)."""
import os, sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\shots\t66"; os.makedirs(OUT, exist_ok=True)
st = {"n": 0, "wait": None, "fish": None, "k": 0}

def pie():
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    w = ws[0] if ws else None
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    return w, pc, (pc.get_controlled_pawn() if pc else None)

def fishes(w):
    out = []
    for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):
        cn = a.get_class().get_name()
        if cn.startswith("BP_Fish_") or cn.startswith("BP_Barracuda"):
            out.append(a)
    return out

def aim(pc, p, f, dist):
    fl = f.get_actor_location()
    pos = fl + unreal.Vector(-dist * 0.7, -dist * 0.7, 40)
    p.set_actor_location(pos, False, True)
    d = fl - pos
    rot = unreal.MathLibrary.find_look_at_rotation(pos, fl)
    pc.set_control_rotation(rot)

def tick(dt):
    if st["wait"] is not None:
        if not st["wait"](): return
        st["wait"] = None
    st["n"] += 1; n = st["n"]
    w, pc, p = pie() if n > 12 else (None, None, None)
    if n == 10:
        C.lvl_sub.editor_request_begin_play()
    elif n == 120 and w:
        fs = fishes(w)
        for f in fs[:40]:
            m = f.get_components_by_class(unreal.StaticMeshComponent)[0]
            C.log("T66", f.get_class().get_name(), "scale=%.2f" % f.get_actor_scale3d().x, "len=%.0fcm" % (2 * f.get_actor_bounds(False)[1].x), "cpd=", list(m.get_editor_property("custom_primitive_data").get_editor_property("data"))[:2] if hasattr(m, "custom_primitive_data") else "?")
        snaps = [f for f in fs if "Snapper" in f.get_class().get_name()] or fs
        st["fish"] = snaps[0]
    elif n in (200, 260, 320) and p and st["fish"]:
        f = st["fish"]
        if n == 260:
            bar = [x for x in fishes(w) if "Barracuda" in x.get_class().get_name()]
            if bar: st["fish"] = f = bar[0]
        if n == 320:
            par = [x for x in fishes(w) if "Parrot" in x.get_class().get_name()]
            if par: st["fish"] = f = par[0]
        aim(pc, p, f, 420 if "Barracuda" in f.get_class().get_name() else 260)
    elif n in (215, 222, 229, 275, 282, 335, 342) and p and st["fish"]:
        f = st["fish"]
        aim(pc, p, f, 420 if "Barracuda" in f.get_class().get_name() else 260)
        st["k"] += 1
        st["wait"] = C._shoot(os.path.join(OUT, "t66_fish_%02d.png" % st["k"]))
    elif n == 400:
        C.lvl_sub.editor_request_end_play()
    elif n >= 440:
        unreal.unregister_slate_post_tick_callback(st["cb"])
        unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")

st["cb"] = unreal.register_slate_post_tick_callback(tick)
