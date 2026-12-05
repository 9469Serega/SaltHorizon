"""T69: PIE check of the hammerhead. The player swims offshore, a shark is spawned ahead and hunts; a second one
cruises at the surface for the wake. Takes a shot every ~25 frames (camera kept on the hunter) and logs state/health."""
import os, sys, glob, shutil, time
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\shots\t69"; os.makedirs(OUT, exist_ok=True)
SHOTDIR = r"C:\SaltHorizon\Saved\Screenshots"
P0 = unreal.Vector(11500, 5600, -60)
PD = unreal.Vector(11500, 5600, -380)
st = {"n": 0, "pending": None, "k": 0, "sharks": []}
def pie():
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    w = ws[0] if ws else None
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    return w, pc, (pc.get_controlled_pawn() if pc else None)
def newest():
    fs = glob.glob(os.path.join(SHOTDIR, "**", "*.png"), recursive=True)
    return max(fs, key=os.path.getmtime) if fs else None
def look(pc, p, target):
    d = target - p.get_actor_location()
    pc.set_control_rotation(unreal.MathLibrary.find_look_at_rotation(p.get_actor_location(), target))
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
    elif n == 110 and p:
        p.set_actor_location(P0, False, True)
    elif n == 140 and p:
        cls = unreal.SHSharkActor
        def spawn(loc, yaw):
            return cls.spawn_shark(p, loc, unreal.Rotator(roll=0, pitch=0, yaw=yaw))
        a = spawn(PD + unreal.Vector(900, 0, -40), 180)
        b = spawn(P0 + unreal.Vector(450, 250, -20), 90)
        b.set_editor_property("detection_radius", 100.0); b.set_editor_property("min_depth", 30.0); b.set_editor_property("max_depth", 60.0)
        st["sharks"] = [a, b]
        body = a.get_editor_property("body")
        C.log("T69", "body", body.get_skeletal_mesh_asset(), "vis", body.is_visible(), "mat", body.get_material(0), "loc", body.get_world_location(), "actor", a.get_actor_location(), "bounds", body.bounds.box_extent if hasattr(body, "bounds") else None)
        C.log("T69", "spawned", a)
    elif n > 160 and p and n % 25 == 0 and st["k"] < 16:
        if st["k"] < 12:
            p.set_actor_location(PD, False, True)
        elif st["k"] == 12:
            p.set_actor_location(P0, False, True)
        sharks = st["sharks"]
        if sharks:
            s = sharks[0] if st["k"] < 12 else sharks[1]
            look(pc, p, s.get_actor_location())
            surv = p.get_component_by_class(unreal.SHSurvivalComponent)
            C.log("T69", "k", st["k"], "state", s.get_state(), "dist", round((s.get_actor_location() - p.get_actor_location()).length()), "hp", surv.get_editor_property("vitals") if surv else None)
        st["pending"] = ("shark_%02d.png" % st["k"], time.time()); st["k"] += 1
        unreal.SystemLibrary.execute_console_command(w, "HighResShot 1")
    elif st["k"] >= 16 and not st.get("end"):
        st["end"] = n; C.lvl_sub.editor_request_end_play()
    elif st.get("end") and n > st["end"] + 40:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
st["cb"] = unreal.register_slate_post_tick_callback(tick)
