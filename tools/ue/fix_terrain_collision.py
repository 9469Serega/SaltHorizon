"""The island terrain is Nanite; its complex collision comes from the Nanite fallback mesh, which was reduced to
~320 triangles (fallback relative error 1.0), so players and creatures stood up to 40 cm below the visible sand.
Keep the full-detail fallback so collision matches what is drawn."""
import sys; sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C, unreal
P = "/Game/SaltHorizon/Environment/IslandSlice/SM_IslandSlice_Terrain"
sm = unreal.load_asset(P)
ns = sm.get_editor_property("nanite_settings")
ns.set_editor_property("fallback_target", unreal.NaniteFallbackTarget.PERCENT_TRIANGLES)
ns.set_editor_property("fallback_percent_triangles", 1.0)
ns.set_editor_property("fallback_relative_error", 0.0)
sm.set_editor_property("nanite_settings", ns)
sm.post_edit_change() if hasattr(sm, "post_edit_change") else None
unreal.EditorAssetLibrary.save_asset(P, only_if_is_dirty=False)
C.log("TERFIX", "tris lod0 now", sm.get_num_triangles(0), sm.get_editor_property("nanite_settings"))
z = C.trace_z(4270, 330)
C.log("TERFIX", "trace z at player spot", z)
C.quit_soon()
