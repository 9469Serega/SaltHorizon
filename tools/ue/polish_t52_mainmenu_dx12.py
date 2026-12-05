"""T52 DX12 polish & gallery for L_MainMenu:
1. Re-ground coastal rocks & driftwood flush into sand.
2. Expand WaterZone to 4.2 km.
3. Save L_MainMenu in DX12 and capture gallery_02_archipelago_sunset.png.
"""
import os
import unreal

OUT_SHOT = r"C:\SaltHorizon\shots\gallery_02_archipelago_sunset.png"
os.makedirs(os.path.dirname(OUT_SHOT), exist_ok=True)

lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
ue_sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
world = ue_sub.get_editor_world()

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
print(f"T52_MM: Re-grounded {grounded} beach props flush into sand OK!")

for a in actor_sub.get_all_level_actors():
    if a.get_class().get_name() == "WaterZone":
        a.set_editor_property("zone_extent", unreal.Vector2D(420000.0, 420000.0))
    elif a.get_class().get_name() == "WaterBodyOcean":
        a.on_water_body_changed(True, True)

ue_sub.set_level_viewport_camera_info(
    unreal.Vector(8200.0, 400.0, 214.5),
    unreal.Rotator(roll=0.0, pitch=-3.0, yaw=126.0),
)

state = {"tick": 0, "done": False}
handle_box = [None]


def on_tick(delta):
    state["tick"] += 1
    if state["tick"] == 30:
        lvl_sub.save_current_level()
        print("T52_MM: Saved L_MainMenu in DX12 OK!")
    elif state["tick"] == 45:
        unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, OUT_SHOT)
        print(f"T52_MM: Shot -> {OUT_SHOT}")
    elif state["tick"] >= 70 and not state["done"]:
        state["done"] = True
        if handle_box[0] is not None:
            unreal.unregister_slate_post_tick_callback(handle_box[0])
        print("T52_MM: Quitting cleanly...")
        unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")


handle_box[0] = unreal.register_slate_post_tick_callback(on_tick)
