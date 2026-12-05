"""Audit what gives models volume: M_Prop wiring, texture settings, lights and post-process on L_IslandSlice."""
import unreal
L = lambda *a: unreal.log_warning("VOL " + " ".join(str(x) for x in a))
MEL = unreal.MaterialEditingLibrary
for path in ["/Game/SaltHorizon/Materials/M_Prop", "/Game/SaltHorizon/Fauna/M_FishSwim"]:
    m = unreal.load_asset(path)
    if not m:
        L("missing", path); continue
    for prop in ["MP_BASE_COLOR", "MP_NORMAL", "MP_AMBIENT_OCCLUSION", "MP_ROUGHNESS", "MP_METALLIC", "MP_SPECULAR"]:
        n = MEL.get_material_property_input_node(m, getattr(unreal.MaterialProperty, prop))
        desc = None
        if n:
            desc = n.get_class().get_name()
            if isinstance(n, unreal.MaterialExpressionTextureSampleParameter2D) or isinstance(n, unreal.MaterialExpressionTextureSample):
                desc += " tex=%s st=%s" % (n.get_editor_property("parameter_name") if hasattr(n, "parameter_name") else "", n.get_editor_property("sampler_type"))
            out = MEL.get_material_property_input_node_output_name(m, getattr(unreal.MaterialProperty, prop))
            desc += " out=" + str(out)
        L(path.split("/")[-1], prop, desc)
    L(path.split("/")[-1], "shading", m.get_editor_property("shading_model"), "blend", m.get_editor_property("blend_mode"))
ar = unreal.AssetRegistryHelpers.get_asset_registry()
seen = 0
for a in ar.get_assets_by_class(unreal.TopLevelAssetPath("/Script/Engine", "Texture2D")):
    p = str(a.package_name)
    if not p.startswith("/Game/SaltHorizon") or not (p.endswith("_N") or p.endswith("_ORM")):
        continue
    if seen > 40: break
    seen += 1
    t = unreal.load_asset(p)
    L("TEX", p.split("/")[-1], t.get_editor_property("compression_settings"), "srgb", t.get_editor_property("srgb"), "flipG", t.get_editor_property("flip_green_channel"), "%dx%d" % (t.blueprint_get_size_x(), t.blueprint_get_size_y()))
# fish/rock material instances: which parent, which textures
for path in ["/Game/SaltHorizon/Fauna/Fish_Snapper_A", "/Game/SaltHorizon/Props"]:
    for a in ar.get_assets_by_path(path, True):
        if str(a.asset_class_path.asset_name) == "MaterialInstanceConstant":
            mi = unreal.load_asset(str(a.package_name))
            texs = [(str(t.parameter_info.name), t.parameter_value.get_name() if t.parameter_value else None) for t in mi.get_editor_property("texture_parameter_values")]
            L("MI", a.asset_name, "parent", mi.get_editor_property("parent").get_name(), texs)
