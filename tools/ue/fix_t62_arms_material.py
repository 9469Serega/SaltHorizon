"""T62: M_Skin_FPArms had no SkeletalMesh usage -> engine drew the arms with the gray DefaultMaterial."""
import unreal
mel = unreal.MaterialEditingLibrary
m = unreal.load_asset("/Game/SaltHorizon/Materials/M_Skin_FPArms")
m.set_editor_property("used_with_skeletal_mesh", True)
m.set_editor_property("used_with_morph_targets", True)
prof = unreal.load_asset("/Engine/EngineMaterials/DefaultSkinProfile") if unreal.EditorAssetLibrary.does_asset_exist("/Engine/EngineMaterials/DefaultSkinProfile") else None
mel.recompile_material(m)
ok = unreal.EditorAssetLibrary.save_asset(m.get_path_name(), only_if_is_dirty=False)
unreal.log_warning("XX saved=%s skel=%s" % (ok, m.get_editor_property("used_with_skeletal_mesh")))
