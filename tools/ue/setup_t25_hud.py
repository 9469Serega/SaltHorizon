"""T25: Reparent WBP_HUD -> USHHUDWidget and assign HUDWidgetClass = WBP_HUD on BP_FirstPersonPlayerController."""
import unreal

eal = unreal.EditorAssetLibrary

# 1) Reparent WBP_HUD -> USHHUDWidget & enable neat wrapping inside hotbar slot labels
hud_path = "/Game/SaltHorizon/UI/WBP_HUD"
wb_hud = eal.load_asset(hud_path)
wt = unreal.find_object(wb_hud, "WidgetTree")
if wt:
    for i in range(9):
        lbl = unreal.find_object(wt, f"Txt_SlotItem_{i}")
        if lbl:
            lbl.set_editor_property("auto_wrap_text", True)
            lbl.set_editor_property("wrap_text_at", 58.0)
            f = lbl.get_editor_property("font")
            f.set_editor_property("size", 9)
            lbl.set_editor_property("font", f)
ok_rep = unreal.BlueprintEditorLibrary.reparent_blueprint(wb_hud, unreal.SHHUDWidget)
unreal.BlueprintEditorLibrary.compile_blueprint(wb_hud)
eal.save_asset(hud_path, only_if_is_dirty=False)
print(f"Reparented WBP_HUD -> USHHUDWidget ok={ok_rep}, class={wb_hud.generated_class()}")

# 2) Assign HUDWidgetClass = WBP_HUD on BP_FirstPersonPlayerController (ensure parent is ASaltHorizonPlayerController)
pc_path = "/Game/FirstPerson/Blueprints/BP_FirstPersonPlayerController"
bp_pc = eal.load_asset(pc_path)
cdo_pc = unreal.get_default_object(bp_pc.generated_class())
cdo_pc.set_editor_property("hud_widget_class", wb_hud.generated_class())
unreal.BlueprintEditorLibrary.compile_blueprint(bp_pc)
eal.save_asset(pc_path, only_if_is_dirty=False)
print(f"BP_FirstPersonPlayerController.HUDWidgetClass = {cdo_pc.get_editor_property('hud_widget_class')}")
print("SAVED T25 HUD BINDINGS OK")
