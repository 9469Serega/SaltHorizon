"""Survivor outfit colours: a sun-faded, dirty shirt and khaki shorts on the MetaHuman default garment, then rebuild
BP_Survivor. Logs every outfit/groom instance parameter (MHOUT) so they can be tuned."""
import os
import unreal
def log(*a): unreal.log_warning("MHOUT: " + " ".join(str(x) for x in a))
PATH = "/Game/SaltHorizon/Characters/MetaHuman/MHC_Survivor"
OUT = "/Game/SaltHorizon/Characters/MetaHuman/Survivor"
COLORS = {"PrimaryColorShirt": unreal.LinearColor(0.32, 0.36, 0.38, 1), "SecondaryColorShirt": unreal.LinearColor(0.25, 0.28, 0.3, 1),
          "PrimaryColorShort": unreal.LinearColor(0.42, 0.36, 0.24, 1), "SecondaryColorShort": unreal.LinearColor(0.33, 0.28, 0.19, 1),
          "PrimaryColorPants": unreal.LinearColor(0.42, 0.36, 0.24, 1)}
sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
try:
    c = unreal.load_asset(PATH)
    log("add", sub.try_add_object_to_edit(c))
    pc = sub.get_preview_collection(c)
    sub.assemble_for_preview(character=c)
    for s in pc.default_instance.get_slot_selection_data():
        slot = str(s.selection.slot_name)
        if slot == "Character":
            continue
        for p in pc.default_instance.get_instance_parameters(item_path=unreal.MetaHumanPaletteItemPath(item_key=s.selection.selected_item)):
            v = {unreal.MetaHumanCharacterInstanceParameterType.BOOL: p.get_bool, unreal.MetaHumanCharacterInstanceParameterType.FLOAT: p.get_float,
                 unreal.MetaHumanCharacterInstanceParameterType.COLOR: p.get_color}.get(p.type, lambda: "?")()
            log("param", slot, p.name, p.type, v)
            if slot == "Outfits" and str(p.name) in COLORS and p.type == unreal.MetaHumanCharacterInstanceParameterType.COLOR:
                p.set_color(value=COLORS[str(p.name)]); log("set", p.name)
            if slot in ("Hair", "Beard", "Mustache", "Eyebrows") and str(p.name) == "Melanin":
                p.set_float(value=0.72); log("set", slot, p.name)
    sub.on_edit_preview_collection(c)
    unreal.EditorAssetLibrary.save_asset(PATH, only_if_is_dirty=False)
    if os.environ.get("SH_MH_BUILD", "1") == "1":
        bp = unreal.MetaHumanCharacterEditorBuildParameters()
        bp.absolute_build_path = OUT; bp.name_override = "Survivor"
        bp.pipeline_type = unreal.MetaHumanDefaultPipelineType.OPTIMIZED; bp.pipeline_quality = unreal.MetaHumanQualityLevel.HIGH
        sub.build_meta_human(c, bp)
        unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
        log("built")
except Exception as e:
    import traceback; log("FAILED", e, traceback.format_exc())
log("DONE")
unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
