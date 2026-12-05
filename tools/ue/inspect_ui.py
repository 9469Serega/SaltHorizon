import unreal
from collections import Counter
for name in ["WBP_HUD","WBP_Inventory","WBP_Journal","WBP_Map","WBP_Skills","WBP_PauseMenu","WBP_MainMenu"]:
    bp = unreal.load_asset(f"/Game/SaltHorizon/UI/{name}")
    wt = bp.get_editor_property("widget_tree")
    ws = wt.get_all_widgets() if hasattr(wt, "get_all_widgets") else []
    c = Counter(w.get_class().get_name() for w in ws)
    unreal.log_warning("XX %s parent=%s n=%d %s" % (name, bp.get_editor_property("parent_class").get_name(), len(ws), dict(c)))
    res = Counter()
    for w in ws:
        for prop in ("background", "brush"):
            try:
                b = w.get_editor_property(prop)
                r = b.get_editor_property("resource_object")
                res["%s.%s=%s" % (w.get_class().get_name(), prop, r.get_name() if r else "none:%s" % b.get_editor_property("draw_as"))] += 1
            except Exception:
                pass
        try:
            f = w.get_editor_property("font")
            fo = f.get_editor_property("font_object")
            res["font=%s/%s" % (fo.get_name() if fo else None, f.get_editor_property("typeface_font_name"))] += 1
        except Exception:
            pass
    for k, v in res.most_common(12):
        unreal.log_warning("XX    %s x%d" % (k, v))
