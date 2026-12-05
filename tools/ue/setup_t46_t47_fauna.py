"""T46 & T47: Create BP_FishSchoolSpawner + BP_Barracuda and place them in L_IslandSlice.

Run:
  UnrealEditor-Cmd.exe SaltHorizon.uproject -run=pythonscript -script="C:/SaltHorizon/tools/ue/setup_t46_t47_fauna.py" -unattended -nullrhi
"""
import unreal

eal = unreal.EditorAssetLibrary
asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
level_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

BP_DIR = "/Game/SaltHorizon/Blueprints"
SPAWNER_PATH = f"{BP_DIR}/BP_FishSchoolSpawner"
BARRA_PATH = f"{BP_DIR}/BP_Barracuda"


def make_bp(path, parent_cls):
    if eal.does_asset_exist(path):
        return eal.load_asset(path)
    name = path.rsplit("/", 1)[1]
    f = unreal.BlueprintFactory()
    f.set_editor_property("parent_class", parent_cls)
    return asset_tools.create_asset(name, BP_DIR, unreal.Blueprint, f)


# 1. BP_FishSchoolSpawner
spawner_cls = unreal.load_class(None, "/Script/SaltHorizon.SHFishSchoolSpawner")
spawner_bp = make_bp(SPAWNER_PATH, spawner_cls)
unreal.BlueprintEditorLibrary.compile_blueprint(spawner_bp)
sp_cdo = unreal.get_default_object(spawner_bp.generated_class())

fish_classes = []
for fbp_path in [
    "/Game/SaltHorizon/Blueprints/BP_Fish_Snapper",
    "/Game/SaltHorizon/Blueprints/BP_Fish_Parrot",
    "/Game/SaltHorizon/Blueprints/BP_Fish_Mackerel",
]:
    fbp = eal.load_asset(fbp_path)
    if fbp:
        fish_classes.append(fbp.generated_class())

sp_cdo.set_editor_property("fish_classes", fish_classes)
sp_cdo.set_editor_property("desired_population", 18)
sp_cdo.set_editor_property("school_radius_cm", 1500.0)
sp_cdo.set_editor_property("min_depth_cm", 60.0)
sp_cdo.set_editor_property("max_depth_cm", 400.0)
sp_cdo.set_editor_property("population_check_interval_seconds", 2.0)
sp_cdo.set_editor_property("spawn_budget_per_check", 3)
eal.save_asset(SPAWNER_PATH, only_if_is_dirty=False)
print(f"T46: {SPAWNER_PATH} classes={len(fish_classes)} pop=18")

# 2. BP_Barracuda
barra_cls = unreal.load_class(None, "/Script/SaltHorizon.SHBarracudaActor")
barra_bp = make_bp(BARRA_PATH, barra_cls)
unreal.BlueprintEditorLibrary.compile_blueprint(barra_bp)
b_cdo = unreal.get_default_object(barra_bp.generated_class())

pickup_bp = eal.load_asset("/Game/SaltHorizon/Blueprints/BP_Pickup")
if pickup_bp:
    b_cdo.set_editor_property("pickup_class", pickup_bp.generated_class())
b_cdo.set_editor_property("drop_item", unreal.Name("raw_meat"))

# Assign sleek silver mackerel mesh scaled as a 1.3 m barracuda until dedicated barracuda mesh lands
mesh_comp = b_cdo.get_component_by_class(unreal.StaticMeshComponent)
sm_mackerel = eal.load_asset("/Game/SaltHorizon/Fauna/Fish_Mackerel_A/SM_Fish_Mackerel_A")
if mesh_comp and sm_mackerel:
    mesh_comp.set_static_mesh(sm_mackerel)
    mesh_comp.set_relative_scale3d(unreal.Vector(2.8, 1.45, 1.55))

eal.save_asset(BARRA_PATH, only_if_is_dirty=False)
print(f"T47: {BARRA_PATH} mesh={sm_mackerel.get_name() if sm_mackerel else None} pickup={pickup_bp is not None}")

# 3. Place on L_IslandSlice (idempotent: clean prior T46/T47 labels)
level_sub.load_level("/Game/SaltHorizon/Maps/L_IslandSlice")
for a in list(actor_sub.get_all_level_actors()):
    lbl = a.get_actor_label()
    if lbl.startswith("T46_") or lbl.startswith("T47_"):
        actor_sub.destroy_actor(a)

# Lagoon reef center for fish school spawner
sp_act = actor_sub.spawn_actor_from_class(
    spawner_bp.generated_class(),
    unreal.Vector(9200.0, 1200.0, -180.0),
    unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0),
)
sp_act.set_actor_label("T46_LagoonFishSchoolSpawner")
sp_act.set_folder_path("Fauna")

# Outer reef drop-off: 2 patrolling barracudas
for idx, loc in enumerate([
    unreal.Vector(13500.0, 2600.0, -260.0),
    unreal.Vector(11800.0, -5200.0, -320.0),
]):
    ba = actor_sub.spawn_actor_from_class(
        barra_bp.generated_class(),
        loc,
        unreal.Rotator(pitch=0.0, yaw=idx * 145.0, roll=0.0),
    )
    ba.set_actor_label(f"T47_OuterReefBarracuda_{idx + 1}")
    ba.set_folder_path("Fauna")

level_sub.save_current_level()
print("T46/T47: L_IslandSlice updated and saved")
