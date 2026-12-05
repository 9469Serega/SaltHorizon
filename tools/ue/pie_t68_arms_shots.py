"""PIE: first-person arms with the T67 anim instance. Logs anim class, arm pose in camera space (idle/walk),
the FP mesh materials (and Subsurface Profile), and takes shots: beach at rest, looking down at the hands, walking."""
import os, sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\shots\t68"; os.makedirs(OUT, exist_ok=True)
st = {"n": 0, "walk": False, "wait": None}
def pie():
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    w = ws[0] if ws else None
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    return w, pc, (pc.get_controlled_pawn() if pc else None)
def fp(p):
    for c in p.get_components_by_class(unreal.SkeletalMeshComponent):
        if "First" in c.get_name(): return c
def pose(p, tag):
    m = fp(p); cam = p.get_component_by_class(unreal.CameraComponent); ct = cam.get_world_transform()
    h = ct.inverse_transform_location(m.get_socket_location("hand_r")); l = ct.inverse_transform_location(m.get_socket_location("hand_l"))
    C.log("T68", tag, "hand_r=(%.1f,%.1f,%.1f)" % (h.x, h.y, h.z), "hand_l=(%.1f,%.1f,%.1f)" % (l.x, l.y, l.z), "speed=%.0f" % p.get_velocity().length(), "fov=%.1f" % cam.field_of_view)
def info(p):
    m = fp(p); ai = m.get_anim_instance()
    C.log("T68", "anim", ai.get_class().get_name() if ai else None, "mode", m.get_editor_property("animation_mode"))
    for i, mi in enumerate(m.get_materials()):
        base = mi.get_base_material() if mi else None
        sss = None
        try:
            sss = mi.get_editor_property("subsurface_profile") if mi else None
        except Exception: pass
        C.log("T68", "mat", i, mi.get_path_name() if mi else None, "base", base.get_path_name() if base else None,
              "shading", base.get_editor_property("shading_model") if base else None, "sss", sss)
def tick(dt):
    if st["wait"] is not None:
        if not st["wait"](): return
        st["wait"] = None
    st["n"] += 1; n = st["n"]
    w, pc, p = pie() if n > 12 else (None, None, None)
    if n == 10: C.lvl_sub.editor_request_begin_play()
    elif n == 80 and p:
        p.set_actor_location(unreal.Vector(1500, -1500, 400), False, True)
        pc.set_control_rotation(C.R(-5, 40)); info(p)
    elif n in (150, 200, 230) and p: pose(p, "idle")
    elif n == 240: st["wait"] = C._shoot(os.path.join(OUT, "t68_rest.png"))
    elif n == 260 and pc: pc.set_control_rotation(C.R(-55, 40))
    elif n == 320 and p: pose(p, "look_down"); st["wait"] = C._shoot(os.path.join(OUT, "t68_look_down.png"))
    elif n == 340 and pc: pc.set_control_rotation(C.R(-5, 40)); st["walk"] = True
    elif n in (400, 415, 430, 445) and p: pose(p, "walk")
    elif n == 450: st["wait"] = C._shoot(os.path.join(OUT, "t68_walk.png"))
    elif n == 470: st["walk"] = False; C.lvl_sub.editor_request_end_play()
    elif n >= 520:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
    if st["walk"] and p: p.add_movement_input(p.get_actor_forward_vector(), 1.0, True)
st["cb"] = unreal.register_slate_post_tick_callback(tick)
