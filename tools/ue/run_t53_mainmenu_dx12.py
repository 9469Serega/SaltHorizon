"""T53 DX12 runner for L_MainMenu ONLY: upgrades ocean with WaterZone + WaterBodyOcean, saves, captures t53_sunset_horizon.png."""
import os
import sys
import unreal

sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import build_t53_ocean as t53

OUT_SHOT = r"C:\SaltHorizon\shots\t53_sunset_horizon.png"
os.makedirs(os.path.dirname(OUT_SHOT), exist_ok=True)

eal = unreal.EditorAssetLibrary
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
ue_sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)

mi_ocean = eal.load_asset("/Game/SaltHorizon/Water/MI_Ocean_Tropical")
mi_uw = eal.load_asset("/Game/SaltHorizon/Water/MI_Underwater_Tropical")
assert mi_ocean and mi_uw, "Missing MI_Ocean_Tropical or MI_Underwater_Tropical"

t53.upgrade_level_ocean("/Game/SaltHorizon/Maps/L_MainMenu", mi_ocean, mi_uw)

# Position viewport camera at the actual MenuCamera on the beach overlooking the sunset lagoon!
ue_sub.set_level_viewport_camera_info(
    unreal.Vector(8200.0, 400.0, 214.5),
    unreal.Rotator(roll=0.0, pitch=-3.0, yaw=126.0),
)

state = {"tick": 0, "saved": False, "shot_started": False, "done": False}
handle_box = [None]


def on_tick(delta):
    state["tick"] += 1
    if state["tick"] == 25 and not state["saved"]:
        lvl_sub.save_current_level()
        state["saved"] = True
        print("T53_MM: Saved L_MainMenu after 25 DX12 ticks!")
    elif state["tick"] == 32 and not state["shot_started"]:
        state["shot_started"] = True
        unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, OUT_SHOT)
        print(f"T53_MM: Triggered screenshot -> {OUT_SHOT}")
    elif state["tick"] >= 50 and not state["done"]:
        state["done"] = True
        if handle_box[0] is not None:
            unreal.unregister_slate_post_tick_callback(handle_box[0])
        print("T53_MM: Quitting editor cleanly...")
        unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")


handle_box[0] = unreal.register_slate_post_tick_callback(on_tick)
