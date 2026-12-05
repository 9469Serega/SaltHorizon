"""PIE: first person with the MetaHuman forearms (SK_MH_FPArms on the first-person mesh). Shots: empty hands at
rest, looking down, holding the axe, walking. Output: Docs/shots/MH/fp_*.png (+ log "MHFP").
"""
import os, sys, glob, shutil, time
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\Docs\shots\MH"; os.makedirs(OUT, exist_ok=True)
SHOTDIR = r"C:\SaltHorizon\Saved\Screenshots"
st = {"n": 0, "walk": False, "pending": None, "hold": 0}


def pie():
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    w = ws[0] if ws else None
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    return w, pc, (pc.get_controlled_pawn() if pc else None)


def newest():
    fs = glob.glob(os.path.join(SHOTDIR, "**", "*.png"), recursive=True)
    return max(fs, key=os.path.getmtime) if fs else None


def shoot(w, p, name):
    pc = unreal.GameplayStatics.get_player_controller(w, 0)
    cm = pc.player_camera_manager
    C.log("MHFP", "shot", name, "pawn", p.get_actor_location() if p else None, "cam", cm.get_camera_location(), cm.get_camera_rotation(), "vt", pc.get_view_target().get_name())
    # HighResShot run in the PIE world captures the game viewport; take_high_res_screenshot after the first shot
    # sometimes grabbed the editor viewport instead (no arms, wrong pitch)
    t0 = time.time(); dst = os.path.join(OUT, name); k = {"n": 0}
    unreal.SystemLibrary.execute_console_command(w, "HighResShot 1920x1080")
    def done():
        k["n"] += 1
        f = newest()
        if f and os.path.getmtime(f) > t0 and os.path.getsize(f) > 0:
            time.sleep(0.2); shutil.copyfile(f, dst); return True
        if k["n"] % 150 == 0:
            unreal.SystemLibrary.execute_console_command(w, "HighResShot 1920x1080")
        return False
    st["wait"] = done


def select(p, item):
    inv = p.get_component_by_class(unreal.SHInventoryComponent)
    for i in range(9):
        if str(inv.get_slot(i).get_editor_property("item")) == item:
            inv.select_hotbar_slot(i); return True
    return False


def tick(dt):
    if st.get("wait"):
        if not st["wait"](): return
        st["wait"] = None
    st["n"] += 1; n = st["n"]
    w, pc, p = pie() if n > 12 else (None, None, None)
    if n == 10:
        C.lvl_sub.editor_request_begin_play()
    elif n == 120 and p:
        # the level opens with an intro sequence that owns the camera: end it and look through the player
        for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.LevelSequenceActor):
            sp = a.get_editor_property("sequence_player") if hasattr(a, "get_editor_property") else None
            if sp: sp.go_to_end_and_stop()
        pc.set_view_target_with_blend(p, 0.0)
        C.log("MHFP", "view target", pc.get_view_target())
        st["yaw"] = pc.get_control_rotation().yaw
        pc.set_control_rotation(C.R(-5, st["yaw"]))
        fm = p.get_editor_property("first_person_mesh")
        C.log("MHFP", "bones", fm.get_num_bones(), [str(fm.get_bone_name(i)) for i in range(fm.get_num_bones())])
        C.log("MHFP", "fp mesh", fm.get_skeletal_mesh_asset(), "socket", fm.does_socket_exist("HandGrip_R"), "pawn", p.get_actor_location())
        av = p.get_editor_property("fp_arms_visual")
        if os.environ.get("SH_FPTEST") == "fparms":
            av.set_skeletal_mesh_asset(unreal.load_asset("/Game/SaltHorizon/Characters/FPArms/SK_FPArms"))
        if os.environ.get("SH_FPTEST") == "mat":
            av.set_material(0, unreal.load_asset("/Game/SaltHorizon/Characters/FPArms/MI_FPArms"))
        C.log("MHFP", "visual", av.get_skeletal_mesh_asset(), av.is_visible(), av.get_editor_property("leader_pose_component"))
        inv = p.get_component_by_class(unreal.SHInventoryComponent)
        inv.add_item("axe", 1); inv.add_item("coconut", 2); inv.add_item("knife", 1); inv.add_item("spear", 1)
        for i in range(9):  # empty hands first
            if not str(inv.get_slot(i).get_editor_property("item")) or str(inv.get_slot(i).get_editor_property("item")) == "None":
                inv.select_hotbar_slot(i); break
    elif n == 260: shoot(w, p, "fp_rest.png")
    elif n == 270 and pc: pc.set_control_rotation(C.R(-50, st["yaw"]))
    elif n == 340: shoot(w, p, "fp_look_down.png")
    elif n == 350 and p:
        pc.set_control_rotation(C.R(-8, st["yaw"])); select(p, "axe")
    elif n == 450: shoot(w, p, "fp_axe.png")
    elif n == 460 and p: select(p, "knife")
    elif n == 560: shoot(w, p, "fp_knife.png")
    elif n == 570 and p: select(p, "spear")
    elif n == 670: shoot(w, p, "fp_spear.png")
    elif n == 680 and p: select(p, "coconut")
    elif n == 780: shoot(w, p, "fp_coconut.png")
    elif n == 790 and p: select(p, "axe"); st["walk"] = True
    elif n == 850: shoot(w, p, "fp_walk.png")
    elif n == 860: st["walk"] = False; C.lvl_sub.editor_request_end_play()
    elif n >= 910:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
    if st["walk"] and p: p.add_movement_input(p.get_actor_forward_vector() * -1.0, 1.0, True)


st["cb"] = unreal.register_slate_post_tick_callback(tick)
