"""T76 axe in the MetaHuman hand: same grip frame as the knife (origin mid-grip, X to the head), the thicker grip
sits a little further out of the fist. Checked in PIE with pie_mh_fp.py (fp_axe.png).
Env SH_AXE_OFF="x,y,z,pitch,yaw,roll" overrides for tuning."""
import os, unreal
v6 = [float(s) for s in os.environ.get("SH_AXE_OFF", "0.46,-4.7,-1.65,19.3,95.6,86.6").split(",")]
da = unreal.load_asset("/Game/SaltHorizon/Data/DA_ItemVisuals")
items = da.get_editor_property("items")
key = [k for k in items.keys() if str(k) == "axe"][0]
v = items[key]
v.set_editor_property("hand_offset", unreal.Transform(unreal.Vector(*v6[:3]), unreal.Rotator(roll=v6[5], pitch=v6[3], yaw=v6[4]), unreal.Vector(1, 1, 1)))
items[key] = v
da.set_editor_property("items", items)
unreal.EditorAssetLibrary.save_asset(da.get_path_name(), only_if_is_dirty=False)
unreal.log_warning("AXESET %s" % v6)
