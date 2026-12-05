"""Coconut in hand: resting on the fingers and palm instead of through the fist. Picked in PIE by pie_coconut_grip.py
(socket +Y = out of the palm in the hold pose). Scale 0.65: the husked model is 21x29 cm."""
import unreal
da = unreal.load_asset("/Game/SaltHorizon/Data/DA_ItemVisuals")
items = da.get_editor_property("items")
key = [k for k in items.keys() if str(k) == "coconut"][0]
v = items[key]
v.set_editor_property("hand_offset", unreal.Transform(unreal.Vector(0, 8, 0), unreal.Rotator(), unreal.Vector(0.65, 0.65, 0.65)))
items[key] = v
da.set_editor_property("items", items)
unreal.EditorAssetLibrary.save_asset(da.get_path_name(), only_if_is_dirty=False)
unreal.log_warning("COCOSET done")
