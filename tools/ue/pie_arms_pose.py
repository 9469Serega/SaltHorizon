"""PIE: is the first-person arms pose animating? Logs hand_r / lowerarm_l in component space over time
while idle and while walking, plus the anim instance class and animation mode."""
import sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
st = {"n": 0, "walk": False}
def pie():
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    w = ws[0] if ws else None
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    return w, pc, (pc.get_controlled_pawn() if pc else None)
def fp(p):
    for c in p.get_components_by_class(unreal.SkeletalMeshComponent):
        if "First" in c.get_name(): return c
def tick(dt):
    st["n"] += 1; n = st["n"]
    w, pc, p = pie() if n > 12 else (None, None, None)
    if n == 10: C.lvl_sub.editor_request_begin_play()
    elif n == 80 and p:
        p.set_actor_location(unreal.Vector(1500, -1500, 400), False, True)
        m = fp(p); ai = m.get_anim_instance()
        C.log("ARMS", "mode", m.get_editor_property("animation_mode"), "anim_class", m.get_editor_property("anim_class"), "instance", ai.get_class().get_name() if ai else None,
              "mesh", m.get_skeletal_mesh_asset().get_name(), "update", m.get_editor_property("visibility_based_anim_tick_option"), "pause", m.get_editor_property("pause_anims") if hasattr(m, "pause_anims") else "?")
    elif n in range(100, 400, 25) and p:
        m = fp(p)
        cam = p.get_component_by_class(unreal.CameraComponent)
        ct = cam.get_world_transform()
        h = ct.inverse_transform_location(m.get_socket_location("hand_r"))
        l = ct.inverse_transform_location(m.get_socket_location("lowerarm_l"))
        hb = m.get_socket_location("head") - p.get_actor_location()
        C.log("ARMS", "cam_parent", cam.get_attach_parent().get_name(), cam.get_attach_socket_name(), "head_rel_actor=(%.1f,%.1f,%.1f)" % (hb.x, hb.y, hb.z))
        C.log("ARMS", "t", n, "walk" if st["walk"] else "idle", "hand_r=(%.1f,%.1f,%.1f)" % (h.x, h.y, h.z), "lowerarm_l=(%.1f,%.1f,%.1f)" % (l.x, l.y, l.z), "speed=%.0f" % p.get_velocity().length())
    if n == 250: st["walk"] = True
    if st["walk"] and p: p.add_movement_input(p.get_actor_forward_vector(), 1.0, True)
    if n == 420: C.lvl_sub.editor_request_end_play()
    if n >= 460:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
st["cb"] = unreal.register_slate_post_tick_callback(tick)
