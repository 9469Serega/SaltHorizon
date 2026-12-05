"""T54 DX12 runner for L_IslandSlice: upgrades lighting/PP in DX12, saves with live WaterZone, captures 3 shots."""
import os
import sys
import unreal

sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import build_t54_lighting_pp as t54

OUT_DIR = r"C:\SaltHorizon\shots"
os.makedirs(OUT_DIR, exist_ok=True)
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
ue_sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)

t54.upgrade_current_level_lighting_and_pp(is_sunset=False)

SHOTS = [
    ("t54_shore_day.png", unreal.Vector(8200.0, 400.0, 215.0), unreal.Rotator(roll=0.0, pitch=-7.0, yaw=126.0)),
    ("t54_lagoon_aerial.png", unreal.Vector(13500.0, 9500.0, 5200.0), unreal.Rotator(roll=0.0, pitch=-24.0, yaw=-145.0)),
    ("t54_underwater.png", unreal.Vector(11600.0, 10000.0, -210.0), unreal.Rotator(roll=0.0, pitch=4.0, yaw=-135.0)),
]

# Start with camera 0 immediately so exposure & Lumen converge
ue_sub.set_level_viewport_camera_info(SHOTS[0][1], SHOTS[0][2])

state = {"tick": 0, "done": False}
handle_box = [None]


def on_tick(delta):
    state["tick"] += 1
    if state["tick"] == 25:
        lvl_sub.save_current_level()
        print("T54_ISLAND: Saved L_IslandSlice in DX12 OK!")
    elif state["tick"] == 40:
        unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, os.path.join(OUT_DIR, SHOTS[0][0]))
        print(f"T54_ISLAND: Shot 0 -> {SHOTS[0][0]}")
    elif state["tick"] == 70:
        ue_sub.set_level_viewport_camera_info(SHOTS[1][1], SHOTS[1][2])
        print("T54_ISLAND: Camera 1 set")
    elif state["tick"] == 95:
        unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, os.path.join(OUT_DIR, SHOTS[1][0]))
        print(f"T54_ISLAND: Shot 1 -> {SHOTS[1][0]}")
    elif state["tick"] == 125:
        ue_sub.set_level_viewport_camera_info(SHOTS[2][1], SHOTS[2][2])
        print("T54_ISLAND: Camera 2 set")
    elif state["tick"] == 150:
        unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, os.path.join(OUT_DIR, SHOTS[2][0]))
        print(f"T54_ISLAND: Shot 2 -> {SHOTS[2][0]}")
    elif state["tick"] >= 175 and not state["done"]:
        state["done"] = True
        if handle_box[0] is not None:
            unreal.unregister_slate_post_tick_callback(handle_box[0])
        print("T54_ISLAND: Quitting cleanly...")
        unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")


handle_box[0] = unreal.register_slate_post_tick_callback(on_tick)
