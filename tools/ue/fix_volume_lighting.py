"""Give models more shape on L_IslandSlice: less washed-out exposure, weaker flat sky fill, a bit more contrast.
The sun's intensity/rotation belong to LS_DayNightCycle and are not touched here.
Run in the editor with the map open; set SH_FIX_SAVE=1 to save the level."""
import os
import unreal
L = lambda *a: unreal.log_warning("FIXVOL " + " ".join(str(x) for x in a))
VALUES = dict(exposure_bias=float(os.environ.get("SH_EXP", "0.2")), sky=float(os.environ.get("SH_SKY", "0.55")),
              contrast=float(os.environ.get("SH_CON", "1.12")))
def apply(save=False, actors=None):
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in (actors if actors is not None else eas.get_all_level_actors()):
        if isinstance(a, unreal.PostProcessVolume) and a.get_editor_property("unbound"):
            s = a.get_editor_property("settings")
            s.set_editor_property("override_auto_exposure_bias", True)
            s.set_editor_property("auto_exposure_bias", VALUES["exposure_bias"])
            s.set_editor_property("override_color_contrast", True)
            c = VALUES["contrast"]
            s.set_editor_property("color_contrast", unreal.Vector4(c, c, c, 1.0))
            s.set_editor_property("override_ambient_occlusion_intensity", True)
            s.set_editor_property("ambient_occlusion_intensity", 0.8)
            a.set_editor_property("settings", s)
            L("pp", a.get_actor_label(), VALUES)
        elif isinstance(a, unreal.SkyLight):
            comp = a.get_editor_property("light_component")
            comp.set_intensity(VALUES["sky"])
            L("sky", a.get_actor_label(), VALUES["sky"])
    if save:
        unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
        L("saved")
if __name__ == "__main__" or os.environ.get("SH_FIX_SAVE") == "1":
    apply(save=os.environ.get("SH_FIX_SAVE") == "1")
    unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
