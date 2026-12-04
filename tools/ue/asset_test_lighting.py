"""Switch L_AssetTest lighting between tropical Day and golden Sunset.

Usage inside Unreal Editor Output Log (Python) or CLI:
    py tools/ue/asset_test_lighting.py day
    py tools/ue/asset_test_lighting.py sunset
    py tools/ue/asset_test_lighting.py toggle
"""

import sys
import unreal


def set_asset_test_lighting(mode: str = "toggle") -> str:
    actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    sun_day = None
    sun_sunset = None
    sky_light = None

    for actor in actor_sub.get_all_level_actors():
        lbl = actor.get_actor_label()
        if lbl == "SunLight_Day":
            sun_day = actor
        elif lbl == "SunLight_Sunset":
            sun_sunset = actor
        elif lbl == "SkyLight":
            sky_light = actor

    if not sun_day or not sun_sunset:
        unreal.log_warning("L_AssetTest: SunLight_Day or SunLight_Sunset not found in current level.")
        return "missing"

    mode_l = (mode or "toggle").strip().lower()
    if mode_l == "toggle":
        currently_sunset = bool(sun_sunset.light_component.get_editor_property("affects_world"))
        use_sunset = not currently_sunset
    elif mode_l in ("sunset", "закат"):
        use_sunset = True
    else:
        use_sunset = False

    sun_day.light_component.set_editor_property("affects_world", not use_sunset)
    sun_day.set_is_temporarily_hidden_in_editor(use_sunset)
    sun_day.set_actor_hidden_in_game(use_sunset)

    sun_sunset.light_component.set_editor_property("affects_world", use_sunset)
    sun_sunset.set_is_temporarily_hidden_in_editor(not use_sunset)
    sun_sunset.set_actor_hidden_in_game(not use_sunset)

    if sky_light:
        sky_light.light_component.recapture_sky()

    active = "sunset" if use_sunset else "day"
    unreal.log(f"L_AssetTest lighting set to: {active}")
    return active


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "toggle"
    set_asset_test_lighting(arg)
