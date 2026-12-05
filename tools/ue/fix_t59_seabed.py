"""T59: the 30 km seabed plane showed through the far water as a white band at the horizon.
Limit it to the WaterZone (4.2 km), beyond that the far ocean mesh shows deep water."""
import sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import importlib, sh_common as C
importlib.reload(C)
import unreal
n = 0
for a in C.actor_sub.get_all_level_actors():
    if a.get_actor_label() == "OceanSeabed_Far":
        a.set_actor_scale3d(unreal.Vector(4200.0, 4200.0, 1.0))
        l = a.get_actor_location(); a.set_actor_location(unreal.Vector(l.x, l.y, -12000.0), False, False)
        n += 1
C.log("T59", C.world().get_name(), "seabed limited", n)
C.lvl_sub.save_current_level()
C.log("T59", "saved")
C.quit_soon()
