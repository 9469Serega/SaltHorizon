"""MetaHuman face expressions in PIE (USHFaceAnimInstance): the debug outside camera looks at the survivor's face
while the mood is forced to each state. Output: Docs/shots/MH/face_*.png (+ log "MHF")."""
import os, sys, glob, shutil, time
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\Docs\shots\MH"; os.makedirs(OUT, exist_ok=True)
SHOTDIR = r"C:\SaltHorizon\Saved\Screenshots"
MOODS = [("neutral", {}), ("pain", {"pain": 1.0}), ("weary", {"weary": 1.0, "sleepy": 0.6}),
         ("hold_breath", {"hold_breath": 1.0}), ("panic", {"panic": 1.0, "hold_breath": 0.3}),
         ("exertion", {"exertion": 1.0}), ("dead", {"dead": 1.0}), ("blink", {"blink": 1.0})]
st = {"n": 0, "i": 0, "wait": None}

def newest():
    fs = glob.glob(os.path.join(SHOTDIR, "**", "*.png"), recursive=True)
    return max(fs, key=os.path.getmtime) if fs else None

def tick(dt):
    if st["wait"]:
        if not st["wait"](): return
        st["wait"] = None
    st["n"] += 1; n = st["n"]
    if n == 10: C.lvl_sub.editor_request_begin_play(); return
    if n < 200: return
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False); w = ws[0] if ws else None
    if st.get("quit"):
        if n >= st["quit"]:
            unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
        return
    pc = unreal.GameplayStatics.get_player_controller(w, 0); p = pc.get_controlled_pawn()
    if n == 200:
        for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.LevelSequenceActor):
            sp = a.get_editor_property("sequence_player")
            if sp: sp.go_to_end_and_stop()
        p.set_actor_rotation(unreal.Rotator(0, 0, 0), False)
        va = p.get_editor_property("body_visual").get_editor_property("child_actor")
        for c in va.get_components_by_class(unreal.PrimitiveComponent): c.set_owner_no_see(False)
        face = [x for x in va.get_components_by_class(unreal.SkeletalMeshComponent) if "FaceMesh" in str(x.get_skeletal_mesh_asset())][0]
        st["anim"] = face.get_anim_instance()
        C.log("MHF", "face anim", st["anim"], "post", face.get_post_process_instance() if hasattr(face, "get_post_process_instance") else None)
        p.get_editor_property("first_person_mesh").set_visibility(False, True)
        pl = p.get_actor_location()
        st["head"] = face.get_socket_location("head")
        C.log("MHF", "pawn", pl, "head", st["head"])
        return
    if n < 230: return
    k = (n - 230) // 50
    if k >= len(MOODS):
        C.lvl_sub.editor_request_end_play(); st["quit"] = n + 40; return
    if (n - 230) % 50 == 0:
        name, vals = MOODS[k]
        m = unreal.SHFaceMood()
        for f, v in vals.items(): m.set_editor_property(f, v)
        st["anim"].set_mood_override(True, m)
        h = st["head"]
        p.debug_outside_view(True, h + unreal.Vector(-6, 44, 6), h + unreal.Vector(0, 8, 4))
    elif (n - 230) % 50 == 45:
        name = MOODS[k][0]; t0 = time.time(); dst = os.path.join(OUT, "face_%s.png" % name)
        unreal.SystemLibrary.execute_console_command(w, "HighResShot 1280x720")
        C.log("MHF", "shot", name, st["anim"].get_mood())
        def done():
            f = newest()
            if f and os.path.getmtime(f) > t0 and os.path.getsize(f) > 0:
                time.sleep(0.2); shutil.copyfile(f, dst); return True
            return False
        st["wait"] = done
st["cb"] = unreal.register_slate_post_tick_callback(tick)
