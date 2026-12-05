import unreal
def L(*a): unreal.log_warning("FACEQ " + " ".join(str(x) for x in a))
for path in ["/MetaHumanCharacter/Face/ABP_Face", "/MetaHumanCharacter/Face/ABP_Face_PostProcess"]:
    bp = unreal.load_asset(path)
    if not bp: L("missing", path); continue
    gc = bp.generated_class() if hasattr(bp, "generated_class") else unreal.load_object(None, path + "." + path.split("/")[-1] + "_C")
    L(path, "class", gc)
    try:
        for v in unreal.BlueprintEditorLibrary.get_blueprint_variables(bp) if hasattr(unreal, "BlueprintEditorLibrary") and hasattr(unreal.BlueprintEditorLibrary, "get_blueprint_variables") else []:
            L(" var", v)
    except Exception as e: L("vars err", e)
    cdo = unreal.get_default_object(gc)
    names = [n for n in dir(cdo) if not n.startswith("_")]
    base = set(dir(unreal.get_default_object(unreal.AnimInstance)))
    L(" props", [n for n in names if n not in base][:80])
skel = unreal.load_asset("/MetaHumanCharacter/Face/Face_Archetype_Skeleton")
L("skel", skel)
try:
    cn = unreal.AnimationLibrary.get_animation_curve_names
except Exception as e: L(e)
# curve names on skeleton via a face anim if any
reg = unreal.AssetRegistryHelpers.get_asset_registry()
f = unreal.ARFilter(class_paths=[unreal.TopLevelAssetPath("/Script/Engine", "AnimSequence")], package_paths=["/MetaHumanCharacter"], recursive_paths=True)
for a in reg.get_assets(f)[:30]: L(" anim", a.package_name)
f = unreal.ARFilter(class_paths=[unreal.TopLevelAssetPath("/Script/Engine", "PoseAsset")], package_paths=["/MetaHumanCharacter"], recursive_paths=True)
for a in reg.get_assets(f)[:30]: L(" pose", a.package_name)
