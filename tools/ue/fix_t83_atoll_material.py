"""T83: the atolls are reachable now (the station and camps stand on them): give them the home island's
world-space triplanar terrain material instead of the flat distant-silhouette one."""
import sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
try:
    mat = unreal.load_asset("/Game/SaltHorizon/Materials/M_IslandTerrain")
    n = 0
    for a in C.actor_sub.get_all_level_actors():
        lab = a.get_actor_label()
        if lab.startswith("T55_Atoll_") and "Palm" not in lab:
            smc = a.get_component_by_class(unreal.StaticMeshComponent)
            if smc and smc.static_mesh and smc.static_mesh.get_name() == "SM_Distant_Atoll":
                a.modify()
                smc.set_material(0, mat)
                n += 1
    C.log("T83", f"atoll material on {n} atolls")
    C.lvl_sub.save_current_level()
finally:
    unreal.SystemLibrary.quit_editor()
