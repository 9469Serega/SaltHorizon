"""T66 fix: the skeletal fish lost their material slots (WorldGridMaterial checker). Assign MI_Fish_*_A / _Fins
to every slot and every LOD section, and make sure both base materials allow skeletal meshes."""
import unreal
eal = unreal.EditorAssetLibrary
MEL = unreal.MaterialEditingLibrary
for p in ["/Game/SaltHorizon/Materials/M_FishSwim", "/Game/SaltHorizon/Materials/M_FishFin"]:
    m = unreal.load_asset(p)
    if not m.get_editor_property("used_with_skeletal_mesh"):
        m.set_editor_property("used_with_skeletal_mesh", True)
        MEL.recompile_material(m)
        eal.save_asset(p)
        unreal.log_warning("T66M: skeletal usage on %s" % p)
for fish in ["Snapper", "Parrot", "Mackerel", "Barracuda"]:
    dest = f"/Game/SaltHorizon/Fauna/Fish_{fish}_A"
    sk = unreal.load_asset(f"{dest}/SK_Fish_{fish}_A")
    mats = sk.get_editor_property("materials")
    for i, sm in enumerate(mats):
        slot = str(sm.get_editor_property("material_slot_name"))
        mi = unreal.load_asset(f"{dest}/MI_Fish_{fish}_A" + ("_Fins" if "Fin" in slot else ""))
        assert mi, (fish, slot)
        sm.set_editor_property("material_interface", mi)
        mats[i] = sm
    sk.set_editor_property("materials", mats)
    ok = eal.save_asset(sk.get_path_name(), only_if_is_dirty=False)
    chk = [str(s.get_editor_property("material_interface").get_name()) for s in unreal.load_asset(sk.get_path_name()).get_editor_property("materials")]
    unreal.log_warning("T66M: %s saved=%s slots=%s" % (fish, ok, chk))
