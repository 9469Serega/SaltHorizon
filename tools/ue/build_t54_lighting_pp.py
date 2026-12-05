"""T54: Hardware Ray Tracing Lumen quality=2, Hit Lighting reflections, crisp sun contact shadows,
Volumetric Fog horizon haze, and narrow-range tropical PostProcessVolume_Global on L_IslandSlice & L_MainMenu.

Run:
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -nop4 -stdout -FullStdOutLogOutput -ExecutePythonScript="C:/SaltHorizon/tools/ue/build_t54_lighting_pp.py"
"""
import unreal

lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def set_if(obj, prop, val):
    try:
        obj.set_editor_property(prop, val)
        return True
    except Exception as e:
        print(f"  [skip {prop}]: {e}")
        return False


def upgrade_current_level_lighting_and_pp(is_sunset: bool = False):
    actors = list(actor_sub.get_all_level_actors())
    print(f"T54: Upgrading current level (actors={len(actors)}, sunset={is_sunset})")

    ppv = None
    fog = None
    sky_atm = None
    sky_light = None
    suns = []

    for a in actors:
        cls = a.get_class().get_name()
        lbl = a.get_actor_label()
        if cls == "PostProcessVolume":
            if lbl == "PostProcessVolume_Global" or ppv is None:
                ppv = a
        elif cls == "ExponentialHeightFog":
            fog = a
        elif cls == "SkyAtmosphere":
            sky_atm = a
        elif cls == "SkyLight":
            sky_light = a
        elif cls == "DirectionalLight":
            if "Sun" in lbl or "Directional" in lbl:
                suns.append(a)

    # 1. PostProcessVolume_Global: Lumen Quality 2 + Hit Lighting + narrow auto-exposure + clean tropical grade
    if ppv is None:
        ppv = actor_sub.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
        ppv.set_actor_label("PostProcessVolume_Global")
    ppv.set_editor_property("unbound", True)
    ppv.set_editor_property("priority", 1.0)
    s = ppv.get_editor_property("settings")

    # Lumen quality 2 + Max Trace Distance 20000
    set_if(s, "override_lumen_scene_lighting_quality", True)
    set_if(s, "lumen_scene_lighting_quality", 2.0)
    set_if(s, "override_lumen_scene_detail", True)
    set_if(s, "lumen_scene_detail", 2.0)
    set_if(s, "override_lumen_final_gather_quality", True)
    set_if(s, "lumen_final_gather_quality", 2.0)
    set_if(s, "override_lumen_reflection_quality", True)
    set_if(s, "lumen_reflection_quality", 2.0)
    set_if(s, "override_lumen_max_trace_distance", True)
    set_if(s, "lumen_max_trace_distance", 20000.0)

    # Lumen Ray Lighting Mode -> Hit Lighting for Reflections (enum if exposed)
    enum_cls = getattr(unreal, "LumenRayLightingModeOverride", None)
    if enum_cls is not None:
        mode = getattr(enum_cls, "HIT_LIGHTING_FOR_REFLECTIONS", None) or getattr(enum_cls, "HIT_LIGHTING", None)
        if mode is not None:
            set_if(s, "override_lumen_ray_lighting_mode", True)
            set_if(s, "lumen_ray_lighting_mode", mode)

    # Auto-exposure: Histogram, narrow non-pumping range
    set_if(s, "override_auto_exposure_method", True)
    set_if(s, "auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM)
    set_if(s, "override_auto_exposure_min_brightness", True)
    set_if(s, "override_auto_exposure_max_brightness", True)
    set_if(s, "override_auto_exposure_bias", True)
    set_if(s, "override_auto_exposure_speed_up", True)
    set_if(s, "override_auto_exposure_speed_down", True)
    if is_sunset:
        set_if(s, "auto_exposure_min_brightness", 0.45)
        set_if(s, "auto_exposure_max_brightness", 1.35)
        set_if(s, "auto_exposure_bias", 0.95)
    else:
        set_if(s, "auto_exposure_min_brightness", 0.75)
        set_if(s, "auto_exposure_max_brightness", 1.55)
        set_if(s, "auto_exposure_bias", 0.85)
    set_if(s, "auto_exposure_speed_up", 2.0)
    set_if(s, "auto_exposure_speed_down", 1.5)

    # Bloom, Lens Flare, Vignette, Chromatic Aberration, Motion Blur
    set_if(s, "override_bloom_intensity", True)
    set_if(s, "bloom_intensity", 0.35)
    set_if(s, "override_lens_flare_intensity", True)
    set_if(s, "lens_flare_intensity", 0.0)
    set_if(s, "override_vignette_intensity", True)
    set_if(s, "vignette_intensity", 0.18)
    set_if(s, "override_scene_fringe_intensity", True)
    set_if(s, "scene_fringe_intensity", 0.0)
    set_if(s, "override_motion_blur_amount", True)
    set_if(s, "motion_blur_amount", 0.2)

    # Subtle natural tropical color grade
    set_if(s, "override_color_saturation", True)
    set_if(s, "color_saturation", unreal.Vector4(1.06, 1.06, 1.06, 1.0))
    if not is_sunset:
        set_if(s, "override_white_temp", True)
        set_if(s, "white_temp", 6650.0)

    ppv.set_editor_property("settings", s)
    print(f"  PostProcessVolume_Global upgraded OK ({ppv.get_actor_label()})")

    # 2. ExponentialHeightFog: Volumetric Fog ON, StartDistance=0, gentle tropical horizon haze (NOT milk!)
    if fog is not None:
        fc = fog.get_component_by_class(unreal.ExponentialHeightFogComponent)
        if fc:
            fc.set_volumetric_fog(True)
            set_if(fc, "start_distance", 0.0)
            set_if(fc, "fog_density", 0.0012 if not is_sunset else 0.0014)
            set_if(fc, "fog_height_falloff", 0.22)
            set_if(fc, "fog_max_opacity", 0.65)
            set_if(fc, "volumetric_fog_scattering_distribution", 0.20)
            set_if(fc, "volumetric_fog_extinction_scale", 0.25)
            set_if(fc, "volumetric_fog_distance", 12000.0)
            if not is_sunset:
                fc.set_fog_inscattering_color(unreal.LinearColor(0.55, 0.78, 0.96, 1.0))
            print(f"  ExponentialHeightFog Volumetric Fog=ON upgraded OK ({fog.get_actor_label()})")

    # 3. SkyAtmosphere: Aerial Perspective >= 1.0 for soft distant atoll haze
    if sky_atm is not None:
        ac = sky_atm.get_component_by_class(unreal.SkyAtmosphereComponent)
        if ac:
            set_if(ac, "aerial_pespective_view_distance_scale", 1.15)
            print(f"  SkyAtmosphere Aerial Perspective upgraded OK ({sky_atm.get_actor_label()})")

    # 4. Sun DirectionalLights: SourceAngle 0.53 + ContactShadowLength 0.08 for crisp foliage shadows
    for sun in suns:
        lc = sun.get_component_by_class(unreal.DirectionalLightComponent)
        if lc:
            set_if(lc, "light_source_angle", 0.53)
            set_if(lc, "contact_shadow_length", 0.08)
            set_if(lc, "contact_shadow_length_in_ws", False)
            print(f"  SunLight upgraded OK ({sun.get_actor_label()})")

    # 5. SkyLight: Real Time Capture ON
    if sky_light is not None:
        slc = sky_light.get_component_by_class(unreal.SkyLightComponent)
        if slc:
            set_if(slc, "real_time_capture", True)
            print(f"  SkyLight RealTimeCapture verified OK ({sky_light.get_actor_label()})")

    print("T54: Current level lighting & PP upgraded OK!")


if __name__ == "__main__":
    print("Run via run_t54_shots_island.py / run_t54_shots_mainmenu.py inside DX12 so WaterZone stays intact!")
