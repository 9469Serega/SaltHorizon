"""Debug shot: SK_MH_FPArms in its reference pose on a slab above the island (nothing saved)."""
import os, sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\Docs\shots\MH"
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
X, Y, Z = 1500.0, -1500.0, 6000.0
m = unreal.load_asset("/Game/SaltHorizon/Characters/MetaHuman/FP/SK_MH_FPArms")
a = eas.spawn_actor_from_class(unreal.SkeletalMeshActor, unreal.Vector(X, Y, Z), unreal.Rotator(0, 0, 0))
a.skeletal_mesh_component.set_skeletal_mesh_asset(m)
o, e = a.get_actor_bounds(False)
C.log("MHA", "bounds", o, e, "nmat", a.skeletal_mesh_component.get_num_materials())
shots = [("fparms_asset.png", unreal.Vector(o.x, o.y + 260, o.z + 20), C.R(-3, -90))]
C.ShotRunner(C.shot_steps(shots, OUT, settle=200))
