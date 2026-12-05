"""T71 check in PIE: spawns a crab on the beach by the player start, an octopus on the sea floor and a turtle in
open water, then shoots each one calm, scared (crab burrows, octopus inks and jets) and the turtle at the surface
for a breath. Output: shots/t71/ (+ log lines "T71P").
Run: sh tools/ue/run_map.sh /Game/SaltHorizon/Maps/L_IslandSlice pie_t71_creatures.py t71pie
"""
import os, sys, glob, shutil, time, math
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\shots\t71"; os.makedirs(OUT, exist_ok=True)
SHOTDIR = r"C:\SaltHorizon\Saved\Screenshots"
st = {"n": 0, "pending": None, "i": 0, "acts": {}}

def pie():
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    w = ws[0] if ws else None
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    return w, pc, (pc.get_controlled_pawn() if pc else None)

def newest():
    fs = glob.glob(os.path.join(SHOTDIR, "**", "*.png"), recursive=True)
    return max(fs, key=os.path.getmtime) if fs else None

def ground(w, x, y):
    hit = unreal.SystemLibrary.line_trace_single(w, unreal.Vector(x, y, 3000), unreal.Vector(x, y, -6000),
                                                 unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], unreal.DrawDebugTrace.NONE, True)
    t = hit.to_tuple() if hit else None
    return t[4].z if t and t[0] else None

def find_spot(w, start, step, lo, hi):
    x, y = start
    for i in range(80):
        g = ground(w, x, y)
        if g is not None and lo <= -g <= hi:
            return unreal.Vector(x, y, g)
        x += step[0]; y += step[1]
    return None

def look_at(pc, p, eye, target):
    p.set_actor_location(eye - unreal.Vector(0, 0, 60), False, True)
    pc.set_control_rotation(unreal.MathLibrary.find_look_at_rotation(eye, target))

def loc(a):
    return a.get_actor_location()

# (name, actor key, eye offset from actor, wait frames before shot, action before aiming)
SHOTS = [("crab_calm", "crab", (-90, -70, 45), 60, None),
         ("crab_run", "crab", (-120, -90, 60), 25, "scare"),
         ("crab_burrowed", "crab", (-90, -70, 45), 260, None),
         ("octopus_calm", "octo", (-330, -200, 120), 60, None),
         ("octopus_ink", "octo", (-420, -260, 140), 45, "scare"),
         ("octopus_jet", "octo", (-500, -300, 160), 40, None),
         ("turtle_swim", "turtle", (-380, -260, 60), 60, None),
         ("turtle_breathe", "turtle", (-380, -300, 80), 0, "breathe")]

def tick(dt):
    st["n"] += 1; n = st["n"]
    w, pc, p = pie() if n > 12 else (None, None, None)
    if st["pending"]:
        name, t0 = st["pending"]; f = newest()
        if f and os.path.getmtime(f) >= t0 - 0.5:
            shutil.copyfile(f, os.path.join(OUT, name)); st["pending"] = None; st["wait"] = n + 10
        return
    if n == 10:
        C.lvl_sub.editor_request_begin_play()
    elif n == 120 and p:
        P0 = loc(p)
        S = unreal.SHCreatureActor
        g = ground(w, P0.x + 250, P0.y + 80)
        crab = S.spawn_creature(w, unreal.SHCrabActor.static_class(), unreal.Vector(P0.x + 250, P0.y + 80, (g or P0.z - 90) + 10), unreal.Rotator(0, 0, 30))
        o = find_spot(w, (P0.x + 600, P0.y), (150, 40), 250, 700)
        octo = S.spawn_creature(w, unreal.SHOctopusActor.static_class(), o + unreal.Vector(0, 0, 40), unreal.Rotator(0, 0, 0)) if o else None
        t = find_spot(w, (P0.x + 1500, P0.y + 300), (200, 60), 500, 1500)
        turtle = S.spawn_creature(w, unreal.SHTurtleActor.static_class(), t + unreal.Vector(0, 0, 300), unreal.Rotator(0, 0, 0)) if t else None
        st["acts"] = {"crab": crab, "octo": octo, "turtle": turtle}
        C.log("T71P", "spawned", {k: (str(loc(v)) if v else None) for k, v in st["acts"].items()}, "octo floor", o, "turtle floor", t)
        p.character_movement.set_movement_mode(unreal.MovementMode.MOVE_FLYING)
        p.character_movement.gravity_scale = 0.0
        st["wait"] = n + 150
    elif n > 120 and p and n >= st.get("wait", 1e9) and st["i"] < len(SHOTS):
        name, key, off, wait, action = SHOTS[st["i"]]
        a = st["acts"].get(key)
        if not a:
            C.log("T71P", "skip", name); st["i"] += 1; return
        if st.get("prepared") != st["i"]:
            st["prepared"] = st["i"]
            if action == "scare":
                a.debug_scare()
            elif action == "breathe":
                a.debug_breathe(); st["breathe_wait"] = n
            st["wait"] = n + wait; return
        if action == "breathe":
            # wait until the turtle is at the surface (mode 3) or give up after ~25 s
            if a.get_mode() != 3 and n - st["breathe_wait"] < 4000:
                return
            st["wait_extra"] = st.get("wait_extra", 0)
        al = loc(a)
        eye = al + unreal.Vector(*off)
        if st.get("aimed") != st["i"]:
            look_at(pc, p, eye, al); st["aimed"] = st["i"]; st["wait"] = n + 12; return
        look_at(pc, p, eye, al)
        C.log("T71P", name, "mode", a.get_mode(), "at", al)
        st["pending"] = (name + ".png", time.time()); st["i"] += 1
        unreal.SystemLibrary.execute_console_command(w, "HighResShot 1")
    elif st["i"] >= len(SHOTS) and n >= st.get("wait", 1e9):
        C.lvl_sub.editor_request_end_play(); st["i"] = 99; st["quit"] = n + 40
    elif st.get("quit") and n >= st["quit"]:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
st["cb"] = unreal.register_slate_post_tick_callback(tick)
