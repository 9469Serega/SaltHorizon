"""T40: clean main-menu game mode for L_MainMenu (no pawn, no gameplay HUD, MenuCamera auto-activates).

Run:
  UnrealEditor-Cmd.exe SaltHorizon.uproject -run=pythonscript -script="C:/SaltHorizon/tools/ue/build_t40_menu_gamemode.py" -unattended -nullrhi
"""
import unreal

eal = unreal.EditorAssetLibrary
asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
level_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

BP_DIR = "/Game/SaltHorizon/Blueprints"
PC_PATH = f"{BP_DIR}/BP_MainMenuPlayerController"
GM_PATH = f"{BP_DIR}/BP_MainMenuGameMode"


def make_bp(path, parent_cls):
    if eal.does_asset_exist(path):
        return eal.load_asset(path)
    name = path.rsplit("/", 1)[1]
    f = unreal.BlueprintFactory()
    f.set_editor_property("parent_class", parent_cls)
    return asset_tools.create_asset(name, BP_DIR, unreal.Blueprint, f)


# Plain APlayerController (NOT ASaltHorizonPlayerController, which auto-creates WBP_HUD)
pc_bp = make_bp(PC_PATH, unreal.PlayerController)
unreal.BlueprintEditorLibrary.compile_blueprint(pc_bp)
pc_cdo = unreal.get_default_object(pc_bp.generated_class())
pc_cdo.set_editor_property("show_mouse_cursor", True)
pc_cdo.set_editor_property("enable_click_events", True)
pc_cdo.set_editor_property("auto_manage_active_camera_target", False)
eal.save_asset(PC_PATH, only_if_is_dirty=False)

gm_bp = make_bp(GM_PATH, unreal.GameModeBase)
unreal.BlueprintEditorLibrary.compile_blueprint(gm_bp)
gm_cdo = unreal.get_default_object(gm_bp.generated_class())
gm_cdo.set_editor_property("default_pawn_class", None)
gm_cdo.set_editor_property("hud_class", unreal.HUD)
gm_cdo.set_editor_property("player_controller_class", pc_bp.generated_class())
eal.save_asset(GM_PATH, only_if_is_dirty=False)
print(f"T40: {GM_PATH} pawn={gm_cdo.get_editor_property('default_pawn_class')} pc={gm_cdo.get_editor_property('player_controller_class')}")

# L_MainMenu: GameMode override + MenuCamera auto-activates for Player 0
level_sub.load_level("/Game/SaltHorizon/Maps/L_MainMenu")
world = unreal.EditorLevelLibrary.get_editor_world()
ws = world.get_world_settings()
ws.set_editor_property("default_game_mode", gm_bp.generated_class())

cam_found = False
for a in actor_sub.get_all_level_actors():
    if a.get_actor_label() == "MenuCamera" and isinstance(a, unreal.CameraActor):
        a.set_editor_property("auto_activate_for_player", unreal.AutoReceiveInput.PLAYER0)
        if "MenuCamera" not in [str(t) for t in a.tags]:
            a.tags = list(a.tags) + [unreal.Name("MenuCamera")]
        cam_found = True
print(f"T40: MenuCamera found={cam_found}, GameMode override={ws.get_editor_property('default_game_mode')}")

level_sub.save_current_level()
print("T40: DONE")
