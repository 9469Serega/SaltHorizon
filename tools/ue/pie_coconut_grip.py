"""PIE: try coconut placements relative to HandGrip_R (A_FP_Hold pose) and shoot each. Output Docs/shots/MH/coco_*.png"""
import os, sys, glob, shutil, time
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\Docs\shots\MH"; SHOTDIR = r"C:\SaltHorizon\Saved\Screenshots"
# (name, loc in socket space, scale)
TRY = [("base", (0, 0, 0), 1.0), ("s07", (0, 0, 0), 0.7), ("zp", (0, 0, 7), 0.7), ("zn", (0, 0, -7), 0.7),
       ("yp", (0, 7, 0), 0.7), ("yn", (0, -7, 0), 0.7), ("xp", (7, 0, 0), 0.7), ("xn", (-7, 0, 0), 0.7)]
st = {"n": 0, "i": 0, "wait": None}

def newest():
    fs = glob.glob(os.path.join(SHOTDIR, "**", "*.png"), recursive=True)
    return max(fs, key=os.path.getmtime) if fs else None

def shoot(w, name):
    t0 = time.time(); dst = os.path.join(OUT, name)
    unreal.SystemLibrary.execute_console_command(w, "HighResShot 1920x1080")
    def done():
        f = newest()
        if f and os.path.getmtime(f) > t0 and os.path.getsize(f) > 0:
            time.sleep(0.2); shutil.copyfile(f, dst); return True
        return False
    st["wait"] = done

def tick(dt):
    if st["wait"]:
        if not st["wait"](): return
        st["wait"] = None
    st["n"] += 1; n = st["n"]
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False) if n > 12 else []
    w = ws[0] if ws else None
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    p = pc.get_controlled_pawn() if pc else None
    if n == 10: C.lvl_sub.editor_request_begin_play()
    elif n == 120 and p:
        for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.LevelSequenceActor):
            sp = a.get_editor_property("sequence_player")
            if sp: sp.go_to_end_and_stop()
        pc.set_view_target_with_blend(p, 0.0)
        pc.set_control_rotation(C.R(-8, pc.get_control_rotation().yaw))
        inv = p.get_component_by_class(unreal.SHInventoryComponent)
        inv.add_item("coconut", 2)
        for i in range(9):
            if str(inv.get_slot(i).get_editor_property("item")) == "coconut": inv.select_hotbar_slot(i); break
    elif n >= 220 and p and (n - 220) % 60 == 0:
        i = (n - 220) // 60
        if i >= len(TRY):
            C.lvl_sub.editor_request_end_play(); st["end"] = n; return
        name, l, s = TRY[i]
        h = p.get_editor_property("held_item_fp")
        if i == 0:
            m = h.static_mesh; b = m.get_bounds()
            C.log("COCO", "mesh", m.get_path_name(), "origin", b.origin, "extent", b.box_extent, "rel", h.get_relative_transform())
            fm = p.get_editor_property("first_person_mesh")
            C.log("COCO", "socket", fm.get_socket_transform("HandGrip_R"), "cam", pc.player_camera_manager.get_camera_location())
        h.set_relative_transform(unreal.Transform(unreal.Vector(*l), unreal.Rotator(), unreal.Vector(s, s, s)), False, False)
    elif n >= 250 and p and (n - 250) % 60 == 0 and (n - 250) // 60 < len(TRY):
        shoot(w, "coco_%s.png" % TRY[(n - 250) // 60][0])
    if st.get("end") and n > st["end"] + 40:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")

st["cb"] = unreal.register_slate_post_tick_callback(tick)
