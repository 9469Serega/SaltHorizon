"""T66: automatic LODs for the skeletal fish (~85k tris each) so a school does not cost millions of triangles."""
import unreal
sub = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)
for fish in ("Snapper", "Parrot", "Mackerel", "Barracuda"):
    path = f"/Game/SaltHorizon/Fauna/Fish_{fish}_A/SK_Fish_{fish}_A"
    sk = unreal.load_asset(path)
    ok = sub.regenerate_lod(sk, 4, True, True)
    n = sk.get_lod_num() if hasattr(sk, "get_lod_num") else "?"
    unreal.log_warning("T66L: %s regen=%s lods=%s saved=%s" % (fish, ok, n, unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)))
