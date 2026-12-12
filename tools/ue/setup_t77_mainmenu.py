"""T77 (R0): L_MainMenu uses the C++ single-player menu (ASHMainMenuController)."""
import unreal
eal = unreal.EditorAssetLibrary
GM = "/Game/SaltHorizon/Blueprints/BP_MainMenuGameMode"
pc_cls = unreal.load_class(None, "/Script/SaltHorizon.SHMainMenuController")
gm = eal.load_asset(GM)
cdo = unreal.get_default_object(gm.generated_class())
cdo.set_editor_property("player_controller_class", pc_cls)
cdo.set_editor_property("default_pawn_class", None)
eal.save_asset(GM, only_if_is_dirty=False)
unreal.log_warning("T77MENU pc=%s" % cdo.get_editor_property("player_controller_class"))
