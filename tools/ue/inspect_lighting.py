import unreal
L = lambda *a: unreal.log_warning("VOL " + " ".join(str(x) for x in a))
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for a in eas.get_all_level_actors():
    cn = a.get_class().get_name()
    if cn in ("DirectionalLight", "SkyLight", "PostProcessVolume", "ExponentialHeightFog", "SkyAtmosphere", "VolumetricCloud") or "Sun" in cn or "Sky" in cn:
        L("ACTOR", a.get_name(), cn, "rot", a.get_actor_rotation())
        for c in a.get_components_by_class(unreal.LightComponentBase):
            props = ["intensity", "cast_shadows", "light_color"]
            if isinstance(c, unreal.SkyLightComponent):
                props += ["source_type", "real_time_capture", "lower_hemisphere_is_black", "indirect_lighting_intensity"]
            if isinstance(c, unreal.DirectionalLightComponent):
                props += ["dynamic_shadow_distance_movable_light", "cascade_shadow_distance" if False else "atmosphere_sun_light", "light_source_angle", "indirect_lighting_intensity"]
            vals = []
            for p in props:
                try: vals.append("%s=%s" % (p, c.get_editor_property(p)))
                except Exception as e: vals.append("%s=?" % p)
            L("  LIGHT", c.get_name(), " ".join(vals), "mob", c.get_editor_property("mobility"))
        if isinstance(a, unreal.PostProcessVolume):
            s = a.get_editor_property("settings")
            L("  PPV unbound", a.get_editor_property("unbound"), "enabled", a.get_editor_property("enabled"))
            for p in ["dynamic_global_illumination_method", "reflection_method", "ambient_occlusion_intensity", "ambient_occlusion_radius", "auto_exposure_method", "auto_exposure_min_brightness", "auto_exposure_max_brightness", "auto_exposure_bias", "lumen_scene_lighting_quality", "lumen_final_gather_quality", "indirect_lighting_intensity", "lumen_skylight_leaking", "lumen_max_trace_distance"]:
                try: L("  PP", p, s.get_editor_property(p), "override", s.get_editor_property("override_" + p))
                except Exception as e: L("  PP", p, "?", e)
