import sys; sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import unreal
def L(*a): unreal.log_warning("FACEP " + " ".join(str(x) for x in a))
try:
    bp = unreal.load_asset("/Game/SaltHorizon/Characters/MetaHuman/Survivor/Survivor/BP_Survivor")
    cdo = unreal.get_default_object(bp.generated_class())
    for c in cdo.get_components_by_class(unreal.ActorComponent):
        L("comp", c.get_name(), c.get_class().get_name())
        if isinstance(c, unreal.SkeletalMeshComponent):
            L("  mesh", c.get_skeletal_mesh_asset(), "animclass", c.get_editor_property("anim_class"), "mode", c.get_editor_property("animation_mode"))
    sub = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    for h in sub.k2_gather_subobject_data_for_blueprint(bp):
        d = unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h)
        o = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(d)
        if o:
            L("sub", o.get_name(), o.get_class().get_name())
            if isinstance(o, unreal.SkeletalMeshComponent):
                L("  mesh", o.get_skeletal_mesh_asset(), "animclass", o.get_editor_property("anim_class"), "mode", o.get_editor_property("animation_mode"))
    face = unreal.load_asset("/Game/SaltHorizon/Characters/MetaHuman/Survivor/Survivor/Face/SKM_MHC_Survivor_FaceMesh")
    L("face skel", face.skeleton.get_path_name(), "morphs", len(face.get_editor_property("morph_targets")), "post", face.get_editor_property("post_process_anim_blueprint"))
    curves = unreal.AnimationLibrary  # placeholder
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    for a in reg.get_assets_by_path("/MetaHumanCharacter", True)[:0]: pass
    for p in ["/MetaHumanCharacter", "/Game/MetaHumans", "/MetaHuman"]:
        lst = unreal.EditorAssetLibrary.list_assets(p, True, False) if unreal.EditorAssetLibrary.does_directory_exist(p) else []
        L("dir", p, len(lst), [x for x in lst if "Anim" in x or "Pose" in x or "Expression" in x][:40])
except Exception as e:
    L("ERR", e)
