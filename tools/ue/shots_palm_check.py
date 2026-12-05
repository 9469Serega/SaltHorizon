"""Palm look-check (holes / back faces): 4 views around one palm near the start beach + up into the crown."""
import sys, math; sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C, unreal
OUT = r"C:\SaltHorizon\Docs\shots\Palms"
best = None
for comp in unreal.EditorLevelLibrary.get_all_level_actors_components() if hasattr(unreal.EditorLevelLibrary, "get_all_level_actors_components") else []:
    pass
for a in C.actor_sub.get_all_level_actors():
    if a.get_class().get_name() != "InstancedFoliageActor": continue
    for c in a.get_components_by_class(unreal.InstancedStaticMeshComponent):
        sm = c.get_editor_property("static_mesh")
        if not sm or "PalmCoconut_A" not in sm.get_name(): continue
        for i in range(c.get_instance_count()):
            t = c.get_instance_transform(i, True)
            d = math.hypot(t.translation.x - 4290, t.translation.y - 330)
            if best is None or d < best[0]: best = (d, t.translation, t.scale3d.z)
d, p, s = best
C.log("PALMCHK", "palm at", p, "scale", s, "dist", d)
shots = []
for k, yaw in enumerate([0, 90, 180, 270]):
    r = math.radians(yaw)
    eye = C.V(p.x - 700 * math.cos(r), p.y - 700 * math.sin(r), p.z + 350)
    shots.append(("palm_view%d.png" % k, eye, C.R(8, yaw)))
shots.append(("palm_up.png", C.V(p.x + 150, p.y + 60, p.z + 160), C.R(70, 200)))
shots.append(("palm_trunk.png", C.V(p.x + 120, p.y, p.z + 200), C.R(0, 180)))
C.ShotRunner(C.shot_steps(shots, OUT, settle=300))
