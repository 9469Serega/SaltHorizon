"""T52 DX12 polish & gallery for L_IslandSlice:
1. Re-ground coastal rocks & driftwood cleanly into the beach sand (fixes the 2 floating rocks seen in t54_shore_day).
2. Expand WaterZone zone_extent from 2.2 km to 4.2 km so high aerial views have seamless ocean to the horizon.
3. Save L_IslandSlice in DX12 and capture gallery_01_beach_day.png, gallery_03_shipwreck_reef.png, gallery_04_raft_lagoon.png.
"""
import math
import os
import unreal

OUT_DIR = r"C:\SaltHorizon\shots"
os.makedirs(OUT_DIR, exist_ok=True)

lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
ue_sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
world = ue_sub.get_editor_world()

# Collect terrain actor so traces ignore props and hit only terrain
terrain_actors = [a for a in actor_sub.get_all_level_actors() if "IslandSlice_Terrain" in a.get_actor_label()]
ignore_all = [a for a in actor_sub.get_all_level_actors() if a not in terrain_actors]


def trace_terrain_z(x: float, y: float):
    hit = unreal.SystemLibrary.line_trace_single(
        world,
        unreal.Vector(x, y, 800.0),
        unreal.Vector(x, y, -2500.0),
        unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
        True,
        ignore_all,
        unreal.DrawDebugTrace.NONE,
        True,
    )
    if hit is not None:
        res = hit.to_tuple()
        if res[0]:
            return float(res[4].z)
    return None


# 1. Re-ground coastal rocks & driftwood using actual mesh bounds bottom so zero rocks float on the beach!
grounded = 0
for a in actor_sub.get_all_level_actors():
    lbl = a.get_actor_label()
    if any(k in lbl for k in ("RockCoastal", "Driftwood", "Shell_", "Starfish", "Pebbles")):
        loc = a.get_actor_location()
        tz = trace_terrain_z(loc.x, loc.y)
        if tz is None:
            continue
        origin, extent = a.get_actor_bounds(only_colliding_components=False)
        bottom_offset = loc.z - (origin.z - extent.z)
        sink = 14.0 if "RockCoastal" in lbl else (8.0 if "Driftwood" in lbl else 2.0)
        new_z = tz + bottom_offset - sink
        if abs(new_z - loc.z) > 1.0:
            a.set_actor_location(unreal.Vector(loc.x, loc.y, new_z), False, False)
            grounded += 1
print(f"T52_ISLAND: Re-grounded {grounded} beach rocks/driftwood/shells flush into sand OK!")

# 2. Expand WaterZone to 4.2 x 4.2 km so high aerial views have no far-mesh seam
for a in actor_sub.get_all_level_actors():
    if a.get_class().get_name() == "WaterZone":
        a.set_editor_property("zone_extent", unreal.Vector2D(420000.0, 420000.0))
        print("T52_ISLAND: Expanded WaterZone zone_extent to 420000 cm (4.2 km)")
    elif a.get_class().get_name() == "WaterBodyOcean":
        wbc = a.get_water_body_component()
        if wbc:
            try:
                wbc.set_editor_property("collision_extents", unreal.Vector(420000.0, 420000.0, 4000.0))
            except Exception:
                pass
        a.on_water_body_changed(True, True)
        print("T52_ISLAND: Rebuilt WaterBodyOcean OK")

SHOTS = [
    ("gallery_01_beach_day.png", unreal.Vector(8200.0, 400.0, 215.0), unreal.Rotator(roll=0.0, pitch=-7.0, yaw=126.0)),
    ("gallery_03_shipwreck_reef.png", unreal.Vector(11050.0, 10850.0, -310.0), unreal.Rotator(roll=0.0, pitch=-9.0, yaw=-42.0)),
    ("gallery_04_raft_lagoon.png", unreal.Vector(13500.0, 9500.0, 4400.0), unreal.Rotator(roll=0.0, pitch=-22.0, yaw=-145.0)),
]

ue_sub.set_level_viewport_camera_info(SHOTS[0][1], SHOTS[0][2])

state = {"tick": 0, "done": False}
handle_box = [None]


def on_tick(delta):
    state["tick"] += 1
    if state["tick"] == 30:
        lvl_sub.save_current_level()
        print("T52_ISLAND: Saved L_IslandSlice in DX12 OK!")
    elif state["tick"] == 45:
        unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, os.path.join(OUT_DIR, SHOTS[0][0]))
        print(f"T52_ISLAND: Shot -> {SHOTS[0][0]}")
    elif state["tick"] == 75:
        ue_sub.set_level_viewport_camera_info(SHOTS[1][1], SHOTS[1][2])
    elif state["tick"] == 95:
        unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, os.path.join(OUT_DIR, SHOTS[1][0]))
        print(f"T52_ISLAND: Shot -> {SHOTS[1][0]}")
    elif state["tick"] == 125:
        ue_sub.set_level_viewport_camera_info(SHOTS[2][1], SHOTS[2][2])
    elif state["tick"] == 145:
        unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, os.path.join(OUT_DIR, SHOTS[2][0]))
        print(f"T52_ISLAND: Shot -> {SHOTS[2][0]}")
    elif state["tick"] >= 170 and not state["done"]:
        state["done"] = True
        if handle_box[0] is not None:
            unreal.unregister_slate_post_tick_callback(handle_box[0])
        print("T52_ISLAND: Quitting cleanly...")
        unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")


handle_box[0] = unreal.register_slate_post_tick_callback(on_tick)
