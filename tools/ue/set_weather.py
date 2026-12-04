"""T31: Reusable weather preset switcher for L_IslandSlice (clear / overcast / rain / storm)."""
import sys
import unreal

PRESETS = {
    "clear": {
        "sun_intensity": 10.5,
        "sun_color": unreal.Color(r=255, g=244, b=224, a=255),
        "sky_intensity": 1.0,
        "fog_density": 0.0014,
        "fog_inscatter": unreal.LinearColor(0.45, 0.68, 0.88, 1.0),
        "rain": 0.0,
        "wind": 0.2,
        "wetness": 0.0,
        "lightning": 0.0,
    },
    "overcast": {
        "sun_intensity": 3.4,
        "sun_color": unreal.Color(r=206, g=216, b=230, a=255),
        "sky_intensity": 0.72,
        "fog_density": 0.0042,
        "fog_inscatter": unreal.LinearColor(0.32, 0.40, 0.48, 1.0),
        "rain": 0.0,
        "wind": 0.45,
        "wetness": 0.25,
        "lightning": 0.0,
    },
    "rain": {
        "sun_intensity": 1.8,
        "sun_color": unreal.Color(r=172, g=190, b=212, a=255),
        "sky_intensity": 0.52,
        "fog_density": 0.0075,
        "fog_inscatter": unreal.LinearColor(0.18, 0.25, 0.34, 1.0),
        "rain": 0.65,
        "wind": 0.70,
        "wetness": 0.85,
        "lightning": 0.0,
    },
    "storm": {
        "sun_intensity": 0.65,
        "sun_color": unreal.Color(r=126, g=148, b=182, a=255),
        "sky_intensity": 0.32,
        "fog_density": 0.0115,
        "fog_inscatter": unreal.LinearColor(0.08, 0.12, 0.19, 1.0),
        "rain": 1.0,
        "wind": 1.0,
        "wetness": 1.0,
        "lightning": 0.85,
    },
}


def apply_weather(preset_name: str):
    key = preset_name.lower()
    if key not in PRESETS:
        raise ValueError(f"Unknown weather preset '{preset_name}'. Choose from: {list(PRESETS.keys())}")
    p = PRESETS[key]
    actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    unreal_ed = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    eal = unreal.EditorAssetLibrary

    for a in actor_sub.get_all_level_actors():
        lbl = a.get_actor_label()
        if lbl in ("SunLight_Day", "SunLight"):
            a.light_component.set_editor_property("intensity", p["sun_intensity"])
            a.light_component.set_editor_property("light_color", p["sun_color"])
        elif lbl == "SkyLight":
            a.light_component.set_editor_property("intensity", p["sky_intensity"])
        elif lbl == "ExponentialHeightFog":
            a.component.set_editor_property("fog_density", p["fog_density"])
            try:
                a.component.set_editor_property("fog_inscattering_luminance", p["fog_inscatter"])
            except Exception:
                pass

    mpc = eal.load_asset("/Game/SaltHorizon/Sky/MPC_Weather")
    world = unreal_ed.get_editor_world()
    if mpc and world:
        unreal.MaterialLibrary.set_scalar_parameter_value(world, mpc, "RainIntensity", p["rain"])
        unreal.MaterialLibrary.set_scalar_parameter_value(world, mpc, "WindStrength", p["wind"])
        unreal.MaterialLibrary.set_scalar_parameter_value(world, mpc, "Wetness", p["wetness"])
        unreal.MaterialLibrary.set_scalar_parameter_value(world, mpc, "LightningFlash", p["lightning"])
    print(f"APPLIED WEATHER PRESET: {key}")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "storm"
    apply_weather(mode)
