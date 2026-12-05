import unreal
mel = unreal.MaterialEditingLibrary
for n in ("Mackerel","Parrot","Snapper","Barracuda"):
    sm = unreal.load_asset(f"/Game/SaltHorizon/Fauna/Fish_{n}_A/SM_Fish_{n}_A")
    b = sm.get_bounding_box()
    mats = [m.material_interface.get_path_name() for m in sm.static_materials]
    unreal.log_warning("XX %s bbox min=%s max=%s mats=%s" % (n, b.min, b.max, mats))
mi = unreal.load_asset("/Game/SaltHorizon/Fauna/Fish_Mackerel_A/MI_Fish_Mackerel_A")
base = mi.get_base_material()
unreal.log_warning("XX parent=%s base=%s" % (mi.get_editor_property("parent").get_path_name(), base.get_path_name()))
for p in mi.get_editor_property("scalar_parameter_values"):
    unreal.log_warning("XX SCL %s=%s" % (p.parameter_info.name, p.parameter_value))
n = mel.get_material_property_input_node(base, unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
unreal.log_warning("XX WPO node=%s" % (n.get_name() if n else None))
for e in mel.get_material_expressions(base):
    extra=""
    for prop in ("parameter_name","default_value","constant"):
        try: extra += " %s=%s" % (prop, e.get_editor_property(prop))
        except Exception: pass
    unreal.log_warning("XX EXPR %s%s" % (e.get_name(), extra))
for bpn in ("BP_Fish_Mackerel","BP_Fish_Parrot","BP_Fish_Snapper","BP_Barracuda","BP_FishSchoolSpawner"):
    r = unreal.AssetRegistryHelpers.get_asset_registry().get_assets_by_package_name  # noqa
for a in unreal.EditorAssetLibrary.list_assets("/Game/SaltHorizon", recursive=True):
    if "BP_Fish" in a or "BP_Barracuda" in a:
        unreal.log_warning("XX BP %s" % a)
