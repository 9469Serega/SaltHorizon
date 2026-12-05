"""T62: write the usage flags the editor had to set at runtime into the base materials,
so a cooked build never falls back to the gray DefaultMaterial. MODE=list|fix via Saved/usage_mode.txt"""
import unreal
FLAGS = {
    "/Game/SaltHorizon/Environment/Archipelago/M_DistantIsland": ["used_with_nanite"],
}
ISM = ["Banana_A/MI_Banana_A","BushBeach_A/MI_BushBeach_A","Fern_A/MI_Fern_A","GrassBeach_A/MI_GrassBeach_A",
       "LeafLitter_A/MI_LeafLitter_A","PalmCoconut_A/MI_PalmCoconut_A","PalmCoconut_B/MI_PalmCoconut_B","PalmCoconut_C/MI_PalmCoconut_C"]
for p in ISM:
    FLAGS["/Game/SaltHorizon/Nature/" + p] = ["used_with_instanced_static_meshes"]
mode = open(r"C:\SaltHorizon\Saved\usage_mode.txt").read().strip()
bases = {}
for path, flags in FLAGS.items():
    a = unreal.load_asset(path)
    b = a.get_base_material() if hasattr(a, "get_base_material") else a
    bases.setdefault(b.get_path_name().split(".")[0], set()).update(flags)
for b, flags in bases.items():
    if mode == "list":
        unreal.log_warning("XX BASE %s %s" % (b, sorted(flags)))
    else:
        m = unreal.load_asset(b)
        for f in flags:
            m.set_editor_property(f, True)
        unreal.MaterialEditingLibrary.recompile_material(m)
        unreal.log_warning("XX FIX %s %s saved=%s" % (b, sorted(flags), unreal.EditorAssetLibrary.save_asset(b, only_if_is_dirty=False)))
