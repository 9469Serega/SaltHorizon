"""T20: Wire all 9 Raft meshes into DA_BuildVisuals, 7 Debris meshes into DA_DebrisVisuals,
and Hook_A into DA_ItemVisuals + BP_Hook.

Run:
  UnrealEditor-Cmd.exe SaltHorizon.uproject -run=pythonscript -script="C:/SaltHorizon/tools/ue/wire_t20_visuals.py" -unattended -nullrhi
"""
import unreal

eal = unreal.EditorAssetLibrary

RAFT_MAP = {
    "foundation": "/Game/SaltHorizon/Raft/Raft_foundation/SM_Raft_foundation",
    "floor": "/Game/SaltHorizon/Raft/Raft_floor/SM_Raft_floor",
    "wall": "/Game/SaltHorizon/Raft/Raft_wall/SM_Raft_wall",
    "wall_door": "/Game/SaltHorizon/Raft/Raft_wall_door/SM_Raft_wall_door",
    "door": "/Game/SaltHorizon/Raft/Raft_door/SM_Raft_door",
    "wall_window": "/Game/SaltHorizon/Raft/Raft_wall_window/SM_Raft_wall_window",
    "railing": "/Game/SaltHorizon/Raft/Raft_railing/SM_Raft_railing",
    "roof": "/Game/SaltHorizon/Raft/Raft_roof/SM_Raft_roof",
    "stairs": "/Game/SaltHorizon/Raft/Raft_stairs/SM_Raft_stairs",
}

DEBRIS_MAP = {
    "barrel": "/Game/SaltHorizon/Debris/Debris_barrel/SM_Debris_barrel",
    "bottle": "/Game/SaltHorizon/Debris/Debris_bottle/SM_Debris_bottle",
    "crate": "/Game/SaltHorizon/Debris/Debris_crate/SM_Debris_crate",
    "driftlog": "/Game/SaltHorizon/Debris/Debris_driftlog/SM_Debris_driftlog",
    "leaves": "/Game/SaltHorizon/Debris/Debris_leaves/SM_Debris_leaves",
    "plank": "/Game/SaltHorizon/Debris/Debris_plank/SM_Debris_plank",
    "scrap": "/Game/SaltHorizon/Debris/Debris_scrap/SM_Debris_scrap",
}


def wire_visual_da(da_path: str, mapping: dict):
    da = eal.load_asset(da_path)
    if not da:
        unreal.log_error(f"Missing DataAsset: {da_path}")
        return
    items = dict(da.get_editor_property("items"))
    wired = 0
    for key, mesh_path in mapping.items():
        sm = eal.load_asset(mesh_path)
        if not sm:
            unreal.log_error(f"Missing mesh for {key}: {mesh_path}")
            continue
        vis = unreal.SHItemVisual()
        vis.set_editor_property("mesh", sm)
        vis.set_editor_property("hand_offset", unreal.Transform())
        vis.set_editor_property("hide_in_hand", False)
        items[unreal.Name(key)] = vis
        wired += 1
    da.set_editor_property("items", items)
    eal.save_asset(da_path, only_if_is_dirty=False)
    print(f"T20_WIRE: {da_path} wired {wired}/{len(mapping)} meshes")


wire_visual_da("/Game/SaltHorizon/Data/DA_BuildVisuals", RAFT_MAP)
wire_visual_da("/Game/SaltHorizon/Data/DA_DebrisVisuals", DEBRIS_MAP)

# Wire Hook_A into DA_ItemVisuals ("hook")
da_items = eal.load_asset("/Game/SaltHorizon/Data/DA_ItemVisuals")
sm_hook = eal.load_asset("/Game/SaltHorizon/Items/Hook_A/SM_Hook_A")
if da_items and sm_hook:
    items = dict(da_items.get_editor_property("items"))
    vis = unreal.SHItemVisual()
    vis.set_editor_property("mesh", sm_hook)
    # Grip socket is at (0, 0, -14 cm), hook hangs along -Z -> tilt forward in hand
    vis.set_editor_property(
        "hand_offset",
        unreal.Transform(
            location=unreal.Vector(0.0, 0.0, 14.0),
            rotation=unreal.Rotator(pitch=-15.0, yaw=0.0, roll=0.0),
            scale=unreal.Vector(1.0, 1.0, 1.0),
        ),
    )
    vis.set_editor_property("hide_in_hand", False)
    items[unreal.Name("hook")] = vis
    da_items.set_editor_property("items", items)
    eal.save_asset("/Game/SaltHorizon/Data/DA_ItemVisuals", only_if_is_dirty=False)
    print("T20_WIRE: DA_ItemVisuals wired hook -> SM_Hook_A")

# Wire Hook_A onto BP_Hook Mesh component
bp_hook = eal.load_asset("/Game/SaltHorizon/Blueprints/BP_Hook")
if bp_hook and sm_hook:
    cdo = unreal.get_default_object(bp_hook.generated_class())
    mc = cdo.get_component_by_class(unreal.StaticMeshComponent)
    if mc:
        mc.set_static_mesh(sm_hook)
        mc.set_editor_property("relative_scale3d", unreal.Vector(1.0, 1.0, 1.0))
        mc.set_editor_property("relative_location", unreal.Vector(0.0, 0.0, 0.0))
    eal.save_asset("/Game/SaltHorizon/Blueprints/BP_Hook", only_if_is_dirty=False)
    print("T20_WIRE: BP_Hook Mesh -> SM_Hook_A")

print("T20_WIRE: DONE")
