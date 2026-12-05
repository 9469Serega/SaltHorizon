"""T68: SK_FPArms close-up (Lit) on a clean sky stage, plus a log of the skin material setup."""
import os, sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\shots\t68"; os.makedirs(OUT, exist_ok=True)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
sk = unreal.load_asset("/Game/SaltHorizon/Characters/FPArms/SK_FPArms")
for i, m in enumerate(sk.get_editor_property("materials")):
    mi = m.get_editor_property("material_interface"); base = mi.get_base_material() if mi else None
    C.log("T68M", i, mi.get_path_name() if mi else None, "base", base.get_path_name() if base else None,
          "shading", base.get_editor_property("shading_model") if base else None,
          "base_sss_profile", base.get_editor_property("subsurface_profile") if base else None,
          "mi_override_sss", mi.get_editor_property("override_subsurface_profile") if hasattr(mi, "override_subsurface_profile") else "?",
          "mi_sss", mi.get_editor_property("subsurface_profile") if mi else None)
    if isinstance(mi, unreal.MaterialInstanceConstant):
        C.log("T68M", "tex", [(str(t.parameter_info.name), t.parameter_value.get_name() if t.parameter_value else None) for t in mi.get_editor_property("texture_parameter_values")])
        C.log("T68M", "scalars", [(str(t.parameter_info.name), round(t.parameter_value, 3)) for t in mi.get_editor_property("scalar_parameter_values")])
X, Y, Z = 1500.0, -1500.0, 6000.0
slab = eas.spawn_actor_from_object(unreal.load_asset("/Engine/BasicShapes/Cube"), unreal.Vector(X, Y, Z - 50), unreal.Rotator(0, 0, 0))
slab.set_actor_scale3d(unreal.Vector(8, 8, 1))
a = eas.spawn_actor_from_class(unreal.SkeletalMeshActor, unreal.Vector(X, Y, Z - 60), unreal.Rotator(0, 0, 0))
sc = a.get_editor_property("skeletal_mesh_component"); sc.set_skeletal_mesh_asset(sk)
idle = unreal.load_asset("/Game/SaltHorizon/Characters/FPArms/A_FP_Idle")
if idle:
    sc.set_animation_mode(unreal.AnimationMode.ANIMATION_SINGLE_NODE); sc.set_animation(idle); sc.set_position(0.5, False)
o, e = a.get_actor_bounds(False)
C.log("T68M", "bounds", o, e)
# camera roughly where the player's eye is (behind/above the arms) and a side close-up of the right hand
shots = [("t68_asset_eye.png", o + unreal.Vector(-45, 0, 35), unreal.Rotator(roll=0, pitch=-25, yaw=0)),
         ("t68_asset_side.png", o + unreal.Vector(10, 75, 10), unreal.Rotator(roll=0, pitch=-6, yaw=-90)),
         ("t68_asset_hand_r.png", o + unreal.Vector(40, 45, 5), unreal.Rotator(roll=0, pitch=-5, yaw=-120)),
         ("t68_asset_end.png", o + unreal.Vector(40, 45, 5), unreal.Rotator(roll=0, pitch=-5, yaw=-120))]
C.ShotRunner(C.shot_steps(shots, OUT, settle=360))
