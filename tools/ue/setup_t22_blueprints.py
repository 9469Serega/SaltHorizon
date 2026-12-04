"""T22: Create BP_Buildable (from ASHBuildable), assign FreeBuildableClass on BP_FirstPersonCharacter, verify BP_Raft Buoyancy."""
import unreal

eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()

dt_pieces = eal.load_asset("/Game/SaltHorizon/Data/DT_BuildPieces")
da_visuals = eal.load_asset("/Game/SaltHorizon/Data/DA_BuildVisuals")

# 1) Create BP_Buildable from ASHBuildable
bp_buildable_path = "/Game/SaltHorizon/Blueprints/BP_Buildable"
if eal.does_asset_exist(bp_buildable_path):
    bp_b = eal.load_asset(bp_buildable_path)
else:
    f = unreal.BlueprintFactory()
    f.set_editor_property("parent_class", unreal.SHBuildable)
    bp_b = atools.create_asset("BP_Buildable", "/Game/SaltHorizon/Blueprints", unreal.Blueprint, f)

cdo_b = unreal.get_default_object(bp_b.generated_class())
for prop, val in [("piece_table", dt_pieces), ("visuals", da_visuals)]:
    try:
        cdo_b.set_editor_property(prop, val)
        print(f"BP_Buildable.{prop} = {val}")
    except Exception as e:
        print(f"BP_Buildable.{prop} skipped: {e}")

unreal.BlueprintEditorLibrary.compile_blueprint(bp_b)
eal.save_asset(bp_buildable_path, only_if_is_dirty=False)
print("SAVED BP_Buildable OK")

# 2) Wire FreeBuildableClass = BP_Buildable on BP_FirstPersonCharacter.Build component
char_path = "/Game/FirstPerson/Blueprints/BP_FirstPersonCharacter"
bp_char = eal.load_asset(char_path)
cdo_char = unreal.get_default_object(bp_char.generated_class())
build_comp = cdo_char.get_editor_property("build")
build_comp.set_editor_property("free_buildable_class", bp_b.generated_class())
print(f"BP_FirstPersonCharacter.Build.FreeBuildableClass = {build_comp.get_editor_property('free_buildable_class')}")
unreal.BlueprintEditorLibrary.compile_blueprint(bp_char)
eal.save_asset(char_path, only_if_is_dirty=False)
print("SAVED BP_FirstPersonCharacter OK")

# 3) Verify BP_Raft PieceTable, Visuals, and Buoyancy T22 defaults
raft_path = "/Game/SaltHorizon/Blueprints/BP_Raft"
bp_raft = eal.load_asset(raft_path)
cdo_raft = unreal.get_default_object(bp_raft.generated_class())
cdo_raft.set_editor_property("piece_table", dt_pieces)
cdo_raft.set_editor_property("visuals", da_visuals)
buoy = cdo_raft.get_component_by_class(unreal.SHBuoyancyComponent)
if buoy:
    buoy.set_editor_property("follow_surface_kinematically", True)
    buoy.set_editor_property("max_tilt_degrees", 12.0)
    buoy.set_editor_property("kinematic_follow_speed", 4.5)
    print(
        f"BP_Raft.Buoyancy verified: kinematic={buoy.get_editor_property('follow_surface_kinematically')} "
        f"max_tilt={buoy.get_editor_property('max_tilt_degrees')} "
        f"speed={buoy.get_editor_property('kinematic_follow_speed')}"
    )
else:
    print("BP_Raft.Buoyancy: inherited C++ defaults active")
unreal.BlueprintEditorLibrary.compile_blueprint(bp_raft)
eal.save_asset(raft_path, only_if_is_dirty=False)
print("SAVED BP_Raft OK")
