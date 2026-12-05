"""Set the knife's HandOffset in DA_ItemVisuals: blade forward and ~20° up out of the right fist (hammer grip).
Rotation measured in PIE by pie_knife_grip.py (relative to HandGrip_R in the A_FP_Hold_Knife pose)."""
import os, unreal
P, Y, R = (float(v) for v in os.environ.get("SH_KNIFE_ROT", "19.3,95.6,86.6").split(","))
SHIFT = float(os.environ.get("SH_KNIFE_SHIFT", "-5"))   # move the handle so the palm sits on its middle
da = unreal.load_asset("/Game/SaltHorizon/Data/DA_ItemVisuals")
items = da.get_editor_property("items")
key = [k for k in items.keys() if str(k) == "knife"][0]
v = items[key]
rot = unreal.Rotator(roll=R, pitch=P, yaw=Y)
loc = unreal.MathLibrary.greater_greater_vector_rotator(unreal.Vector(SHIFT, 0, 0), rot)
v.set_editor_property("hand_offset", unreal.Transform(loc, rot, unreal.Vector(1, 1, 1)))
items[key] = v
da.set_editor_property("items", items)
unreal.EditorAssetLibrary.save_asset(da.get_path_name(), only_if_is_dirty=False)
unreal.log_warning("KNIFESET loc=%s rot=%s" % (loc, rot))
