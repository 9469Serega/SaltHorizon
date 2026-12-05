"""T41 DX12 placer for L_IslandSlice: places the 7-piece sunken schooner on the outer reef slope (~6-7.5 m deep)
near the T50 kelp basin, saves L_IslandSlice in DX12 (preserving WaterZone!), and captures 2 verification shots.
"""
import math
import os
import unreal

OUT_DIR = r"C:\SaltHorizon\shots"
os.makedirs(OUT_DIR, exist_ok=True)

eal = unreal.EditorAssetLibrary
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
ue_sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
world = ue_sub.get_editor_world()


def trace_seabed_z(x: float, y: float, fallback: float = -620.0) -> float:
    start = unreal.Vector(x, y, 500.0)
    end = unreal.Vector(x, y, -3000.0)
    hit = unreal.SystemLibrary.line_trace_single(
        world,
        start,
        end,
        unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
        True,
        [],
        unreal.DrawDebugTrace.NONE,
        True,
    )
    if hit is not None:
        res = hit.to_tuple()
        # blocking_hit is index 0, impact_point is index 4
        if res[0]:
            return float(res[4].z)
    return fallback


# Clean previous T41 actors AND legacy T50 white god-ray billboard planes that look like white blobs from above
removed = 0
for a in list(actor_sub.get_all_level_actors()):
    lbl = a.get_actor_label()
    if lbl.startswith("T41_Wreck_") or "Ray" in lbl or "GodRay" in lbl or "LightShaft" in lbl:
        actor_sub.destroy_actor(a)
        removed += 1
print(f"T41: Removed old wreck/ray actors: {removed}")

# Find ideal outer-reef shelf spot ~550-750 cm deep near the T50 kelp basin (11600, 10000)
# Sample radially outward along (+X, +Y) from the lagoon to hit ~6.5 m depth cleanly
best_xy = (13200.0, 11400.0)
best_z = -650.0
best_err = 99999.0
for dist in range(11800, 17500, 350):
    ang = math.radians(40.0)
    tx = math.cos(ang) * dist
    ty = math.sin(ang) * dist
    tz = trace_seabed_z(tx, ty, -9999.0)
    err = abs(tz - (-640.0))
    if -850.0 <= tz <= -520.0 and err < best_err:
        best_err = err
        best_xy = (tx, ty)
        best_z = tz

cx, cy = best_xy
print(f"T41: Chosen shipwreck site ({cx:.1f}, {cy:.1f}, seabed Z={best_z:.1f} cm)")

MESH_DIR = "/Game/SaltHorizon/Meshes/Wreck"
yaw_deg = 128.0
rad = math.radians(yaw_deg)
fx, fy = math.cos(rad), math.sin(rad)
rx, ry = -fy, fx


def spawn_wreck(label: str, mesh_name: str, dx: float, dy: float, dz_offset: float, pitch: float, yaw_off: float, roll: float, scale: float = 1.0):
    sm = eal.load_asset(f"{MESH_DIR}/{mesh_name}")
    assert sm is not None, f"Missing {mesh_name}"
    wx = cx + fx * dx + rx * dy
    wy = cy + fy * dx + ry * dy
    gz = trace_seabed_z(wx, wy, best_z)
    loc = unreal.Vector(wx, wy, gz + dz_offset)
    rot = unreal.Rotator(roll=roll, pitch=pitch, yaw=yaw_deg + yaw_off)
    a = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, loc, rot)
    a.set_actor_label(f"T41_Wreck_{label}")
    a.set_folder_path("Reef/Shipwreck")
    smc = a.static_mesh_component
    smc.set_static_mesh(sm)
    a.set_actor_scale3d(unreal.Vector(scale, scale, scale))
    return a, loc


# Main schooner hull (~17 m total, split midship by 150 cm, listing 19 deg to starboard, buried 40 cm into sand)
spawn_wreck("HullBow", "SM_Wreck_HullBow", 85.0, 0.0, -40.0, 3.5, 4.0, 19.0)
spawn_wreck("HullStern", "SM_Wreck_HullStern", -85.0, -18.0, -35.0, -2.5, -5.0, 16.0)

# Broken lower mast lying on seabed beside starboard breach
spawn_wreck("Mast", "SM_Wreck_Mast", 120.0, 380.0, -8.0, 2.0, 34.0, 5.0)

# Detached deck planking near stern break
spawn_wreck("DeckSection", "SM_Wreck_DeckSection", -190.0, 290.0, -6.0, 6.0, -28.0, 11.0)

# Rusted iron anchor forward of the bow
spawn_wreck("Anchor", "SM_Wreck_Anchor", 1020.0, 160.0, -5.0, 4.0, 42.0, 14.0)

# Scattered barnacle-encrusted barrels & crates around the wreck
spawn_wreck("Barrel_01", "SM_Wreck_Barrel", 240.0, -310.0, -4.0, 78.0, 15.0, 12.0)
spawn_wreck("Barrel_02", "SM_Wreck_Barrel", -420.0, 220.0, -4.0, 4.0, 65.0, 8.0)
spawn_wreck("Barrel_03", "SM_Wreck_Barrel", 580.0, 290.0, -4.0, 82.0, -40.0, 22.0)
spawn_wreck("Crate_01", "SM_Wreck_Crate", 120.0, -260.0, -4.0, 5.0, 25.0, -9.0)
spawn_wreck("Crate_02", "SM_Wreck_Crate", -350.0, -290.0, -4.0, -4.0, -55.0, 7.0)
spawn_wreck("Crate_03", "SM_Wreck_Crate", 490.0, -180.0, -4.0, 8.0, 110.0, 14.0)

# Surround wreck with extra kelp clusters so it blends seamlessly into the reef
kelp_sm = eal.load_asset("/Game/SaltHorizon/Meshes/Reef/SM_Seaweed_Kelp_A")
if kelp_sm:
    kelp_offsets = [
        (750, 420, 1.35), (420, 560, 1.5), (-280, 520, 1.4), (-680, 320, 1.3),
        (-740, -280, 1.45), (-220, -520, 1.3), (380, -480, 1.55), (860, -360, 1.25),
    ]
    for idx, (kx, ky, sc) in enumerate(kelp_offsets):
        wx = cx + fx * kx + rx * ky
        wy = cy + fy * kx + ry * ky
        gz = trace_seabed_z(wx, wy, best_z)
        ka = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(wx, wy, gz - 5.0), unreal.Rotator(0.0, 0.0, idx * 47.0))
        ka.set_actor_label(f"T41_Wreck_Kelp_{idx:02d}")
        ka.set_folder_path("Reef/Shipwreck")
        ka.static_mesh_component.set_static_mesh(kelp_sm)
        ka.set_actor_scale3d(unreal.Vector(sc, sc, sc))

# Trigger WaterBodyOcean rebuild so WaterZone GPU texture stays 100% live after spawning shipwreck
for a in actor_sub.get_all_level_actors():
    if a.get_class().get_name() == "WaterBodyOcean":
        a.on_water_body_changed(True, True)
        print("T41: Triggered WaterBodyOcean.on_water_body_changed(True, True) OK")

# Camera 0: surface/aerial view looking at 35 deg through turquoise water at the sunken schooner
cam0_loc = unreal.Vector(cx + rx * 1450.0, cy + ry * 1450.0, 950.0)
cam0_dir = unreal.Vector(cx - cam0_loc.x, cy - cam0_loc.y, (best_z + 100.0) - cam0_loc.z)
cam0_yaw = math.degrees(math.atan2(cam0_dir.y, cam0_dir.x))
cam0_pitch = math.degrees(math.atan2(cam0_dir.z, math.hypot(cam0_dir.x, cam0_dir.y)))
cam0_rot = unreal.Rotator(roll=0.0, pitch=cam0_pitch, yaw=cam0_yaw)

# Camera 1: underwater heroic 3/4 view of the sunken schooner
cam1_loc = unreal.Vector(cx + fx * 620.0 + rx * 980.0, cy + fy * 620.0 + ry * 980.0, best_z + 290.0)
cam1_dir = unreal.Vector(cx - cam1_loc.x, cy - cam1_loc.y, (best_z + 110.0) - cam1_loc.z)
cam1_yaw = math.degrees(math.atan2(cam1_dir.y, cam1_dir.x))
cam1_pitch = math.degrees(math.atan2(cam1_dir.z, math.hypot(cam1_dir.x, cam1_dir.y)))
cam1_rot = unreal.Rotator(roll=0.0, pitch=cam1_pitch, yaw=cam1_yaw)

ue_sub.set_level_viewport_camera_info(cam0_loc, cam0_rot)

state = {"tick": 0, "done": False}
handle_box = [None]


def on_tick(delta):
    state["tick"] += 1
    if state["tick"] == 30:
        lvl_sub.save_current_level()
        print("T41: Saved L_IslandSlice in DX12 with Shipwreck + live WaterZone OK!")
    elif state["tick"] == 45:
        unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, os.path.join(OUT_DIR, "t41_shipwreck_surface.png"))
        print("T41: Shot 0 -> t41_shipwreck_surface.png")
    elif state["tick"] == 75:
        ue_sub.set_level_viewport_camera_info(cam1_loc, cam1_rot)
    elif state["tick"] == 95:
        unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, os.path.join(OUT_DIR, "t41_shipwreck_underwater.png"))
        print("T41: Shot 1 -> t41_shipwreck_underwater.png")
    elif state["tick"] >= 120 and not state["done"]:
        state["done"] = True
        if handle_box[0] is not None:
            unreal.unregister_slate_post_tick_callback(handle_box[0])
        print("T41: Quitting cleanly...")
        unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")


handle_box[0] = unreal.register_slate_post_tick_callback(on_tick)
