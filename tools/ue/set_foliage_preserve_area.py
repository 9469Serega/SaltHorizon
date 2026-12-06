"""Nanite 'Preserve Area' on thin foliage (palm crowns, fronds, sprouts, coastal plants): without it Nanite
simplifies the leaflet strips away at a distance and the crowns look holey."""
import os, unreal
PATHS = ["/Game/SaltHorizon/Nature/PalmCoconut_%s/SM_PalmCoconut_%s" % (n, n) for n in "ABC"] + [
    "/Game/SaltHorizon/Nature/PalmFrond_Fallen_A/SM_PalmFrond_Fallen_A",
    "/Game/SaltHorizon/Nature/PalmSprout_A/SM_PalmSprout_A",
    "/Game/SaltHorizon/Nature/Pandanus_A/SM_Pandanus_A",
    "/Game/SaltHorizon/Nature/Scaevola_A/SM_Scaevola_A"]
for p in PATHS:
    sm = unreal.load_asset(p)
    if not sm:
        unreal.log_warning("PRESERVE missing " + p); continue
    ns = sm.get_editor_property("nanite_settings")
    before = ns.get_editor_property("shape_preservation")
    ns.set_editor_property("shape_preservation", getattr(unreal.NaniteShapePreservation, os.environ.get("SH_SHAPE", "PRESERVE_AREA")))
    sm.set_editor_property("nanite_settings", ns)
    ok = unreal.EditorAssetLibrary.save_loaded_asset(sm, False)
    unreal.log_warning("PRESERVE %s nanite=%s before=%s saved=%s" % (p, ns.enabled, before, ok))
