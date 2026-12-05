"""MetaHuman body check in PIE: the player stands on the beach, the debug camera (ToggleDebugCamera) looks at the
player from outside, so the third-person body is drawn as other players see it. Output: Docs/shots/MH/pie_*.png."""
import os, sys, glob, shutil, time
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\Docs\shots\MH"; os.makedirs(OUT, exist_ok=True)
SHOTDIR = r"C:\SaltHorizon\Saved\Screenshots"
st = {"n": 0, "pending": None, "i": 0}
SHOTS = [("pie_body_front.png", (300, 60, 120)), ("pie_body_side.png", (60, 300, 110)), ("pie_body_face.png", (70, 0, 75))]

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
    if st["pending"]:
        name, t0 = st["pending"]; f = newest()
        if f and os.path.getmtime(f) >= t0 - 0.5:
            shutil.copyfile(f, os.path.join(OUT, name)); st["pending"] = None; st["wait"] = n + 10
        return
    if n == 10:
        C.lvl_sub.editor_request_begin_play(); return
    if n < 200:
        return
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    w = ws[0] if ws else None
    if w is None and not st.get("quit"):
        st["quit"] = n + 5; return
    if w is None:
        if n >= st["quit"]:
            unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
        return
    if n == 200:
        _, pc, p = pie()
        st["p"] = p
        p.set_actor_rotation(unreal.Rotator(0, 0, 0), False)
        bv = p.get_editor_property("body_visual")
        va = bv.get_editor_property("child_actor") if bv else None
        C.log("MHP", "pawn", p, "visual", va, "mesh", p.mesh.get_skeletal_mesh_asset())
        # show the body to the local camera: drop owner-no-see, hide first person arms, move the camera outside
        for c in va.get_components_by_class(unreal.PrimitiveComponent):
            c.set_owner_no_see(False)
            C.log("MHP", "prim", c.get_name(), type(c).__name__, "vis", c.is_visible(), "hig", c.get_editor_property("hidden_in_game"), "loc", c.get_world_location(), "b", c.bounds.box_extent if hasattr(c, "bounds") else None)
        d = p.mesh
        C.log("MHP", "driver", d.get_skeletal_mesh_asset().get_path_name(), "rel", d.get_editor_property("relative_location"), d.get_editor_property("relative_scale3d"), "world", d.get_world_location())
        for b in ("root", "pelvis", "foot_l", "head"):
            body = [x for x in va.get_components_by_class(unreal.SkeletalMeshComponent) if x.get_name() == "Body"][0]
            C.log("MHP", "bone", b, "driver", d.get_socket_location(b), "body", body.get_socket_location(b))
        C.log("MHP", "pawn loc", p.get_actor_location(), "visual loc", va.get_actor_location(), "hidden", va.is_hidden_ed() if hasattr(va, "is_hidden_ed") else None, va.get_editor_property("hidden"))
        p.get_editor_property("first_person_mesh").set_visibility(False, True)
        st["cam"] = p.get_editor_property("first_person_camera_component")
        st["wait"] = n + 60; return
    if n < st.get("wait", 0):
        return
    if st["i"] < len(SHOTS):
        name, off = SHOTS[st["i"]]
        pl = st["p"].get_actor_location()
        tgt = pl + unreal.Vector(0, 0, 40 if "face" not in name else 70)
        eye = pl + unreal.Vector(*off)
        st["p"].debug_outside_view(True, eye, tgt)
        manny = name.startswith("pie_manny")
        st["p"].mesh.set_render_in_main_pass(manny)
        st["p"].mesh.set_owner_no_see(False)
        st["p"].get_editor_property("body_visual").get_editor_property("child_actor").set_actor_hidden_in_game(manny)
        st["pc"] = st.get("pc") or unreal.GameplayStatics.get_player_controller(w, 0)
        if st.get("aimed") != st["i"]:
            st["aimed"] = st["i"]; st["wait"] = n + 30; return
        st["pending"] = (name, time.time()); st["i"] += 1
        unreal.SystemLibrary.execute_console_command(w, "HighResShot 1")
    elif not st.get("quit"):
        C.lvl_sub.editor_request_end_play(); st["quit"] = n + 40
    elif n >= st["quit"]:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
st["cb"] = unreal.register_slate_post_tick_callback(tick)
