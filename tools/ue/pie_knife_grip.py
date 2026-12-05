"""PIE: work out the knife HandOffset (relative to HandGrip_R) that points the blade forward and a little up
from the right fist in the idle hold pose, and log the held item's current world direction."""
import os, sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
st = {"n": 0}
UP_DEG = float(os.environ.get("SH_KNIFE_UP", "20"))
def pie():
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    w = ws[0] if ws else None
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    return w, pc, (pc.get_controlled_pawn() if pc else None)
def tick(dt):
    st["n"] += 1; n = st["n"]
    w, pc, p = pie() if n > 12 else (None, None, None)
    if n == 10: C.lvl_sub.editor_request_begin_play()
    elif n == 80 and p:
        p.set_actor_location(unreal.Vector(1500, -1500, 400), False, True); pc.set_control_rotation(C.R(-5, 40))
    elif n == 250 and p:
        fp = [c for c in p.get_components_by_class(unreal.SkeletalMeshComponent) if "First" in c.get_name()][0]
        cam = p.get_component_by_class(unreal.CameraComponent)
        sock = fp.get_socket_transform("HandGrip_R", unreal.RelativeTransformSpace.RTS_WORLD)
        cr = cam.get_world_rotation()
        want_rot = unreal.Rotator(roll=0.0, pitch=cr.pitch + UP_DEG, yaw=cr.yaw)
        want = unreal.Transform(sock.translation, want_rot, unreal.Vector(1, 1, 1))
        rel = want.make_relative(sock)
        r = rel.rotation.rotator()
        C.log("KNIFE", "rel_rot pitch=%.1f yaw=%.1f roll=%.1f" % (r.pitch, r.yaw, r.roll))
        for c in p.get_components_by_class(unreal.StaticMeshComponent):
            sm = c.get_editor_property("static_mesh")
            if sm and "Knife" in sm.get_name():
                f = c.get_forward_vector(); cf = cam.get_forward_vector()
                C.log("KNIFE", "held fwd·cam=%.2f fwd·camRight=%.2f fwd·camUp=%.2f" % (f.dot(cf), f.dot(cam.get_right_vector()), f.dot(cam.get_up_vector())))
        C._shoot(os.path.join(r"C:\SaltHorizon\shots\t68", os.environ.get("SH_KNIFE_SHOT", "knife_grip.png")))
    elif n == 320: C.lvl_sub.editor_request_end_play()
    elif n >= 360:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
st["cb"] = unreal.register_slate_post_tick_callback(tick)
