"""Volume check: PIE at the player start, shots in 6 directions plus close-ups (no UI). Output shots/vol2/."""
import os, sys, glob, shutil, time
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = os.path.join(r"C:\SaltHorizon\shots\vol2", os.environ.get("SH_LOOK_TAG", ""));os.makedirs(OUT, exist_ok=True)
SHOTDIR = r"C:\SaltHorizon\Saved\Screenshots"
st = {"n": 0, "pending": None, "i": 0}
VIEWS = [(y, -8) for y in (0, 60, 120, 180, 240, 300)] + [(30, -35), (210, -35)]
def pie():
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    w = ws[0] if ws else None
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    return w, pc, (pc.get_controlled_pawn() if pc else None)
def newest():
    fs = glob.glob(os.path.join(SHOTDIR, "**", "*.png"), recursive=True)
    return max(fs, key=os.path.getmtime) if fs else None
def tick(dt):
    st["n"] += 1; n = st["n"]
    w, pc, p = pie() if n > 12 else (None, None, None)
    if st["pending"]:
        name, t0 = st["pending"]; f = newest()
        if f and os.path.getmtime(f) >= t0 - 0.5:
            shutil.copyfile(f, os.path.join(OUT, name)); st["pending"] = None; st["wait"] = n + 40
        return
    if n == 10:
        C.lvl_sub.editor_request_begin_play()
    elif n == 120 and p:
        C.log("VOLL", "pawn", p.get_actor_location())
        if os.environ.get("SH_LOOK_APPLY") == "1":
            import fix_volume_lighting as F
            F.apply(False, unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor))
        st["wait"] = n + 60
    elif n > 120 and p and n >= st.get("wait", 1e9) and st["i"] < len(VIEWS):
        yaw, pitch = VIEWS[st["i"]]
        if st.get("aimed") != st["i"]:
            pc.set_control_rotation(unreal.Rotator(roll=0, pitch=pitch, yaw=yaw)); st["aimed"] = st["i"]; st["wait"] = n + 90; return
        st["pending"] = ("view_%d.png" % st["i"], time.time()); st["i"] += 1
        unreal.SystemLibrary.execute_console_command(w, "HighResShot 1")
    elif st["i"] >= len(VIEWS) and n >= st.get("wait", 1e9):
        C.lvl_sub.editor_request_end_play(); st["i"] = 99; st["quit"] = n + 40
    elif st.get("quit") and n >= st["quit"]:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
st["cb"] = unreal.register_slate_post_tick_callback(tick)
