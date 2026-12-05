"""Preview shots of the assembled MetaHuman BP_Survivor on a sand slab above the island (nothing saved)."""
import os, sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\Docs\shots\MH"
os.makedirs(OUT, exist_ok=True)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
X, Y, Z = 1500.0, -1500.0, 6000.0
slab = eas.spawn_actor_from_object(unreal.load_asset("/Engine/BasicShapes/Cube"), unreal.Vector(X, Y, Z - 50), unreal.Rotator(0, 0, 0))
slab.set_actor_scale3d(unreal.Vector(8, 8, 1))
sand = unreal.load_asset("/Game/SaltHorizon/Materials/MI_Sand")
if sand: slab.static_mesh_component.set_material(0, sand)
bp = unreal.load_asset("/Game/SaltHorizon/Characters/MetaHuman/Survivor/Survivor/BP_Survivor")
a = eas.spawn_actor_from_object(bp, unreal.Vector(X, Y, Z), unreal.Rotator(0, 0, 0))
C.log("MHS", "actor", a, a.get_actor_bounds(False) if a else None)
for c in (a.get_components_by_class(unreal.SkeletalMeshComponent) if a else []):
    C.log("MHS", "comp", c.get_name(), c.get_skeletal_mesh_asset())
# MetaHumans face +Y
shots = [("survivor_front.png", unreal.Vector(X, Y + 330, Z + 100), C.R(-3, -90)),
         ("survivor_face.png", unreal.Vector(X, Y + 70, Z + 168), C.R(-2, -90)),
         ("survivor_side.png", unreal.Vector(X + 230, Y + 230, Z + 110), C.R(-4, -135)),
         ("survivor_back.png", unreal.Vector(X, Y - 300, Z + 120), C.R(-5, 90))]
_i = os.environ.get("SH_SHOT")
if _i is not None: shots = [shots[int(_i)]]
C.ShotRunner(C.shot_steps(shots, OUT, settle=240))
