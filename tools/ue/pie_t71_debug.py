"""T71 debug: spawn each creature in PIE and log skeletal bounds and a few bone positions (checks clip/mesh scale)."""
import sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
st = {"n": 0}
def tick(dt):
    st["n"] += 1; n = st["n"]
    if n == 10:
        C.lvl_sub.editor_request_begin_play()
    elif n == 120:
        w = unreal.EditorLevelLibrary.get_pie_worlds(False)[0]
        st["w"] = w; st["a"] = []
        for i, cls in enumerate([unreal.SHCrabActor, unreal.SHTurtleActor, unreal.SHOctopusActor]):
            st["a"].append(unreal.SHCreatureActor.spawn_creature(w, cls.static_class(), unreal.Vector(20000 + i * 1000, 20000, -300), unreal.Rotator(0, 0, 0)))
    elif n == 240:
        for a in st["a"]:
            sk = a.get_component_by_class(unreal.SkeletalMeshComponent)
            mesh = sk.get_skeletal_mesh_asset()
            names = [sk.get_bone_name(i) for i in range(min(sk.get_num_bones(), 6))]
            C.log("T71D", a.get_class().get_name(), "mesh", mesh.get_name() if mesh else None, 
                  "actor", a.get_actor_location(), [(str(b), sk.get_socket_location(b)) for b in names])
        C.lvl_sub.editor_request_end_play(); st["q"] = n + 30
    elif st.get("q") and n >= st["q"]:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
st["cb"] = unreal.register_slate_post_tick_callback(tick)
