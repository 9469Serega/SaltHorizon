"""Palm trunks looked see-through: the generated trunk faces point into the trunk (nature_hero tube winding), and
M_PalmTrunk (T73) is one-sided, so the camera saw the inner far wall. Two-sided: the near (back-facing) wall is
drawn with its normal flipped, i.e. pointing out, so shading and shadows are right again."""
import unreal
m = unreal.load_asset("/Game/SaltHorizon/Materials/M_PalmTrunk")
m.set_editor_property("two_sided", True)
unreal.MaterialEditingLibrary.recompile_material(m)
unreal.EditorAssetLibrary.save_loaded_asset(m, False)
unreal.log_warning("TRUNK2S two_sided=%s" % m.get_editor_property("two_sided"))
