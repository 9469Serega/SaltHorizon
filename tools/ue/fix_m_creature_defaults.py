"""M_Creature failed to compile in the cook (texture parameters without a default texture): give each texture
parameter the mud crab's matching texture as default (same sampler type), recompile, save."""
import unreal
mel = unreal.MaterialEditingLibrary
m = unreal.load_asset("/Game/SaltHorizon/Materials/M_Creature")
D = "/Game/SaltHorizon/Fauna/Crab_Mud/T_Crab_Mud_"
want = {"BaseColorTex": D + "BC", "ORMTex": D + "ORM", "NormalTex": D + "N"}
n = 0
for e in unreal.ObjectIterator(unreal.MaterialExpressionTextureSampleParameter2D):
    if e.get_outer() != m and e.get_typed_outer(unreal.Material) != m:
        continue
    name = str(e.get_editor_property("parameter_name"))
    unreal.log_warning("MCFIX param %s tex %s" % (name, e.get_editor_property("texture")))
    if name in want:
        e.set_editor_property("texture", unreal.load_asset(want[name])); n += 1
mel.recompile_material(m)
unreal.EditorAssetLibrary.save_asset(m.get_path_name(), only_if_is_dirty=False)
unreal.log_warning("MCFIX done %d" % n)
