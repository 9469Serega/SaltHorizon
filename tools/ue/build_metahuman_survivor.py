"""Assemble MHC_Survivor (already rigged, high-res textures fetched) into game assets under
/Game/SaltHorizon/Characters/MetaHuman/Survivor and save everything the build produced."""
import unreal
def log(*a): unreal.log_warning("MHBUILD: " + " ".join(str(x) for x in a))
OUT = "/Game/SaltHorizon/Characters/MetaHuman/Survivor"
try:
    c = unreal.load_asset("/Game/SaltHorizon/Characters/MetaHuman/MHC_Survivor")
    sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
    log("add", sub.try_add_object_to_edit(c))
    bp = unreal.MetaHumanCharacterEditorBuildParameters()
    log("defaults", bp.to_dict())
    for n in ("pipeline_type", "pipeline_quality"):
        v = bp.get_editor_property(n)
        log(n, v, [m for m in dir(type(v)) if m.isupper()])
    bp.set_editor_property("absolute_build_path", OUT)
    bp.set_editor_property("pipeline_type", unreal.MetaHumanDefaultPipelineType.OPTIMIZED)
    bp.set_editor_property("pipeline_quality", unreal.MetaHumanQualityLevel.HIGH)
    bp.set_editor_property("name_override", "Survivor")
    log("can build", sub.can_build_meta_human(c, True))
    sub.build_meta_human(c, bp)
    log("built")
    unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    for path in (OUT, "/Game/MetaHumans"):
        for a in ar.get_assets_by_path(path, recursive=True):
            log("OUT", a.package_name, a.asset_class_path.asset_name)
except Exception as e:
    import traceback
    log("FAILED", e, traceback.format_exc())
log("DONE")
unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
