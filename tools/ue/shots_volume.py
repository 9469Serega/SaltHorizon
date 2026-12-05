"""Side-by-side volume check: a fish and a rock in Lit / Lighting Only / AO views (editor viewport, nothing saved)."""
import os, sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = os.environ.get("SH_VOL_OUT", r"C:\SaltHorizon\shots\volume")
os.makedirs(OUT, exist_ok=True)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
X, Y = float(os.environ.get("SH_VOL_X", "1500")), float(os.environ.get("SH_VOL_Y", "-1500"))
z = float(os.environ.get("SH_VOL_Z", "6000"))
# clean test stage in the sky: a sandy slab, so nothing from the jungle covers the subjects
slab = eas.spawn_actor_from_object(unreal.load_asset("/Engine/BasicShapes/Cube"), unreal.Vector(X, Y, z - 50), unreal.Rotator(0, 0, 0))
slab.set_actor_scale3d(unreal.Vector(12, 12, 1))
sand = unreal.load_asset("/Game/SaltHorizon/Materials/MI_Sand") or None
if sand: slab.static_mesh_component.set_material(0, sand)
rock = eas.spawn_actor_from_object(unreal.load_asset("/Game/SaltHorizon/Nature/RockCoastal_B/SM_RockCoastal_B"), unreal.Vector(X, Y + 70, z), unreal.Rotator(0, 0, 20))
rock.set_actor_scale3d(unreal.Vector(0.6, 0.6, 0.6))
fish = eas.spawn_actor_from_class(unreal.SkeletalMeshActor, unreal.Vector(X, Y - 70, z + 70), unreal.Rotator(0, 0, 90))
fc = fish.get_editor_property("skeletal_mesh_component")
fc.set_skeletal_mesh_asset(unreal.load_asset("/Game/SaltHorizon/Fauna/Fish_Snapper_A/SK_Fish_Snapper_A"))
fish.set_actor_scale3d(unreal.Vector(2.5, 2.5, 2.5))
C.log("VOL", "ground", z, "rock_bounds", rock.get_actor_bounds(False)[1], "fish_bounds", fish.get_actor_bounds(False)[1])
cam_loc = unreal.Vector(X + 260, Y, z + 110)
cam_rot = C.R(-12, 180)
AL = unreal.AutomationLibrary
VM = unreal.ViewModeIndex
def mode(vm, buf=None):
    AL.set_editor_viewport_view_mode(vm)
    if buf:
        AL.set_editor_viewport_visualize_buffer(buf)
    C.log("VOL", "mode", AL.get_editor_active_viewport_view_mode())
modes = [("vol_lit.png", (VM.VMI_LIT, None)),
         ("vol_lighting_only.png", (VM.VMI_LIGHTING_ONLY, None)),
         ("vol_ao.png", (VM.VMI_VISUALIZE_BUFFER, "AmbientOcclusion")),
         ("vol_normals.png", (VM.VMI_VISUALIZE_BUFFER, "WorldNormal"))]
steps = [(40, lambda: C.ue_sub.set_level_viewport_camera_info(cam_loc, cam_rot))]
for name, m in modes:
    steps.append((30, lambda m=m: mode(*m)))
    steps.append((360, lambda n=name: C._shoot(os.path.join(OUT, n))))
steps.append((20, lambda: mode(VM.VMI_LIT)))
C.ShotRunner(steps)
