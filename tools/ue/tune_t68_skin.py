"""T68: lighten the first-person skin a little (it reads dark-brown in the island light)."""
import unreal
mel = unreal.MaterialEditingLibrary
p = "/Game/SaltHorizon/Characters/FPArms/MI_FPArms"
mi = unreal.EditorAssetLibrary.load_asset(p)
mel.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(1.22, 1.13, 1.07, 1.0))
mel.update_material_instance(mi)
unreal.EditorAssetLibrary.save_asset(p, only_if_is_dirty=False)
print("T68 tint OK")
