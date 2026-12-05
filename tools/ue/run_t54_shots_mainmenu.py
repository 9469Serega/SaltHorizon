"""T54 DX12 runner for L_MainMenu: upgrades sunset lighting/PP in DX12, saves with live WaterZone, captures t54_sunset_horizon.png."""
import os
import sys
import unreal

sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import build_t54_lighting_pp as t54

OUT_SHOT = r"C:\SaltHorizon\shots\t54_sunset_horizon.png"
os.makedirs(os.path.dirname(OUT_SHOT), exist_ok=True)
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
ue_sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)

t54.upgrade_current_level_lighting_and_pp(is_sunset=True)

ue_sub.set_level_viewport_camera_info(
    unreal.Vector(8200.0, 400.0, 214.5),
    unreal.Rotator(roll=0.0, pitch=-3.0, yaw=126.0),
)

state = {"tick": 0, "done": False}
handle_box = [None]


def on_tick(delta):
    state["tick"] += 1
    if state["tick"] == 25:
        lvl_sub.save_current_level()
        print("T54_MM: Saved L_MainMenu in DX12 OK!")
    elif state["tick"] == 45:
        unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, OUT_SHOT)
        print(f"T54_MM: Shot -> {OUT_SHOT}")
    elif state["tick"] >= 70 and not state["done"]:
        state["done"] = True
        if handle_box[0] is not None:
            unreal.unregister_slate_post_tick_callback(handle_box[0])
        print("T54_MM: Quitting cleanly...")
        unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")


handle_box[0] = unreal.register_slate_post_tick_callback(on_tick)
