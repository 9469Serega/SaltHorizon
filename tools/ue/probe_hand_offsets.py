"""Log hand_offset of every item visual (HANDOFF lines)."""
import unreal
da = unreal.load_asset("/Game/SaltHorizon/Data/DA_ItemVisuals")
for k, v in da.get_editor_property("items").items():
    t = v.get_editor_property("hand_offset")
    unreal.log_warning("HANDOFF %s loc %s rot %s scale %s" % (k, t.translation, t.rotation.rotator(), t.scale3d))
