"""T69 debug: two sharks in front of the player start; A animated, B in reference pose. One shot from above."""
import os, sys, glob, shutil, time
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\shots\t69"; os.makedirs(OUT, exist_ok=True)
SHOTDIR = r"C:\SaltHorizon\Saved\Screenshots"
st = {"n": 0, "pending": None}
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
            shutil.copyfile(f, os.path.join(OUT, name)); st["pending"] = None
        return
    if n == 10:
        C.lvl_sub.editor_request_begin_play()
    elif n == 120 and p:
        L = p.get_actor_location()
        a = unreal.SHSharkActor.spawn_shark(p, L + unreal.Vector(700, -250, 300), unreal.Rotator(0, 0, 90))
        b = unreal.SHSharkActor.spawn_shark(p, L + unreal.Vector(700, 250, 300), unreal.Rotator(0, 0, 90))
        b.set_actor_tick_enabled(False)
        st["a"] = a
        bb = b.get_editor_property("body"); bb.stop(); bb.set_animation_mode(unreal.AnimationMode.ANIMATION_BLUEPRINT)
        for s in (a, b):
            body = s.get_editor_property("body")
            C.log("T69D", s.get_name(), s.get_actor_location(), "hiddenGame", s.is_hidden_ed(), "bodyvis", body.is_visible(), "bounds", body.get_editor_property("bounds_scale"), body.get_num_bones() if hasattr(body, "get_num_bones") else None)
            for bone in ("root", "spine_03", "head", "jaw", "caudal_02"):
                C.log("T69D", "  bone", bone, body.get_socket_location(bone))
        pc.set_control_rotation(unreal.Rotator(roll=0, pitch=12, yaw=0))
        st["shoot"] = n + 60
    elif st.get("shoot") == n + 20:
        body = st["a"].get_editor_property("body")
        C.log("T69D", "A after anim", st["a"].get_actor_location(), body.get_editor_property("animation_mode"), body.get_editor_property("animation_data"))
        for bone in ("root", "spine_03", "head", "jaw", "caudal_02"):
            C.log("T69D", "  Abone", bone, "S", body.get_socket_transform(bone).scale3d, "Rel", body.get_socket_transform(bone, unreal.RelativeTransformSpace.RTS_COMPONENT))
    elif st.get("shoot") == n:
        st["pending"] = ("debug_two.png", time.time()); st["end"] = n + 60
        unreal.SystemLibrary.execute_console_command(w, "HighResShot 1")
    elif st.get("end") == n:
        C.lvl_sub.editor_request_end_play()
    elif st.get("end") and n > st["end"] + 40:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
st["cb"] = unreal.register_slate_post_tick_callback(tick)
