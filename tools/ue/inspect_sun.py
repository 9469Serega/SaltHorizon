import unreal
L = lambda *a: unreal.log_warning("SUN " + " ".join(str(x) for x in a))
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/SaltHorizon/Maps/L_IslandSlice")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for a in eas.get_all_level_actors():
    cn = a.get_class().get_name()
    if any(k in cn for k in ("Light", "Day", "Sun", "Time", "Sky", "PostProcess", "Fog")) or any(k in a.get_actor_label() for k in ("Sun", "Moon", "Day")):
        L(a.get_actor_label(), cn, a.get_actor_rotation(), "hidden", a.is_hidden_ed())
        for c in a.get_components_by_class(unreal.LightComponentBase):
            v = ["int=%s" % c.get_editor_property("intensity"), "vis=%s" % c.get_editor_property("visible"), "affworld=%s" % c.get_editor_property("affects_world")]
            for p in ("contact_shadow_length", "light_source_angle", "temperature", "use_temperature", "atmosphere_sun_light", "atmosphere_sun_light_index", "volumetric_scattering_intensity", "source_type", "real_time_capture", "indirect_lighting_intensity"):
                try: v.append("%s=%s" % (p, c.get_editor_property(p)))
                except Exception: pass
            L("   ", c.get_name(), " ".join(v))
        if isinstance(a, unreal.PostProcessVolume):
            s = a.get_editor_property("settings")
            for p in ("auto_exposure_bias", "auto_exposure_min_brightness", "auto_exposure_max_brightness", "ambient_occlusion_intensity", "color_contrast", "color_saturation", "film_toe", "film_slope", "film_shoulder", "lumen_skylight_leaking", "bloom_intensity"):
                try: L("    PP", p, s.get_editor_property(p), s.get_editor_property("override_" + p))
                except Exception as e: L("    PP", p, "?")
unreal.SystemLibrary.quit_editor()
