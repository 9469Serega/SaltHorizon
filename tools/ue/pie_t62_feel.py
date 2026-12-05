"""T62 PIE check: walk on the island and swim in the lagoon, log movement/arm state, take 2 shots."""
import os, sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\shots\t62"
os.makedirs(OUT, exist_ok=True)
st = {"n": 0, "walk": False, "swim": False, "wait": None}

def pie():
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    return ws[0] if ws else None

def pawn():
    w = pie()
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    return (pc, pc.get_controlled_pawn() if pc else None)

def report(tag):
    pc, p = pawn()
    if not p:
        C.log("T62", tag, "no pawn"); return
    cmc = p.get_component_by_class(unreal.CharacterMovementComponent)
    fp = p.get_editor_property("first_person_mesh") if hasattr(p, "first_person_mesh") else None
    fpm = None
    for c in p.get_components_by_class(unreal.SkeletalMeshComponent):
        if "First" in c.get_name():
            fpm = c
    for c in p.get_components_by_class(unreal.SkeletalMeshComponent):
        mats = [str(m.get_path_name()) if m else None for m in c.get_materials()]
        C.log("T62", tag, f"COMP {c.get_name()} mesh={c.get_skeletal_mesh_asset().get_path_name() if c.get_skeletal_mesh_asset() else None} vis={c.is_visible()} mats={mats}")
    l = p.get_actor_location(); v = p.get_velocity()
    C.log("T62", tag, f"loc=({l.x:.0f},{l.y:.0f},{l.z:.0f}) speed={v.length():.0f} mode={cmc.get_editor_property('movement_mode')} custom={cmc.get_editor_property('custom_movement_mode')} fpmode={fpm.get_editor_property('animation_mode') if fpm else None}")

def tick(dt):
    if st["wait"] is not None:
        if not st["wait"]():
            return
        st["wait"] = None
    st["n"] += 1
    n = st["n"]
    pc, p = pawn() if n > 12 else (None, None)
    if n == 10:
        C.lvl_sub.editor_request_begin_play()
    elif n == 80 and p:
        p.set_actor_location(unreal.Vector(1500, -1500, 400), False, True)
        pc.set_control_rotation(unreal.Rotator(roll=0, pitch=-8, yaw=40))
        st["walk"] = True
    elif n == 260:
        report("walk")
        st["wait"] = C._shoot(os.path.join(OUT, "t62_walk.png"))
    elif n == 280 and p:
        st["walk"] = False
        p.set_actor_location(unreal.Vector(6325, 3080, -20), False, True)
        pc.set_control_rotation(unreal.Rotator(roll=0, pitch=-5, yaw=-140))
        st["swim"] = True
    elif n == 480:
        report("swim")
        st["wait"] = C._shoot(os.path.join(OUT, "t62_swim.png"))
    elif n == 500 and p:
        st["swim"] = False
        p.set_actor_location(unreal.Vector(1500, -1500, 400), False, True)
        pc.set_control_rotation(unreal.Rotator(roll=0, pitch=-8, yaw=40))
    elif n == 560 and p:
        for c in p.get_components_by_class(unreal.SkeletalMeshComponent):
            if "First" in c.get_name():
                c.play_animation(unreal.load_asset("/Game/SaltHorizon/Characters/FPArms/A_FP_Swim"), True)
    elif n == 600:
        st["wait"] = C._shoot(os.path.join(OUT, "t62_arms_land.png"))
    elif n == 620:
        C.lvl_sub.editor_request_end_play()
    elif n >= 660:
        unreal.unregister_slate_post_tick_callback(st["cb"])
        unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
    if (st["walk"] or st["swim"]) and p:
        p.add_movement_input(p.get_actor_forward_vector(), 1.0, True)

st["cb"] = unreal.register_slate_post_tick_callback(tick)
