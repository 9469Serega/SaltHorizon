import unreal
m = unreal.load_asset("/Game/SaltHorizon/Materials/M_Skin_FPArms")
for p in dir(m):
    if p.startswith("used_with") or p.startswith("b_used") :
        try: unreal.log_warning("XX %s=%s" % (p, m.get_editor_property(p)))
        except Exception: pass
for p in ("subsurface_profile","two_sided","use_material_attributes"):
    try: unreal.log_warning("XX %s=%s" % (p, m.get_editor_property(p)))
    except Exception as e: unreal.log_warning("XX %s err" % p)
