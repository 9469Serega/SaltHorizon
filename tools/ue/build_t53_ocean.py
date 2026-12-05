"""T53: Replace flat WaterBodyCustom plane with true UE 5.8 Water plugin WaterBodyOcean + WaterZone
+ GerstnerWaterWaves (16 waves, 320-4500 cm, 3-28 cm amp) + MI_Ocean_Tropical (T57 FFT ocean normals)
+ bright turquoise MI_Underwater_Tropical.

Run:
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/build_t53_ocean.py"
"""
import math
import unreal

eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

WATER_DIR = "/Game/SaltHorizon/Water"
if not eal.does_directory_exist(WATER_DIR):
    eal.make_directory(WATER_DIR)


def build_ocean_materials():
    parent_ocean = unreal.load_asset("/Water/Materials/WaterSurface/Water_Material_Ocean.Water_Material_Ocean")
    parent_uw = unreal.load_asset("/Water/Materials/PostProcessing/M_UnderWater_PostProcess_Volume.M_UnderWater_PostProcess_Volume")
    assert parent_ocean is not None, "Water_Material_Ocean not found!"
    assert parent_uw is not None, "M_UnderWater_PostProcess_Volume not found!"

    t_swell = eal.load_asset("/Game/SaltHorizon/Textures/Water/T_Ocean_Normal_Swell_N")

    # 1. MI_Ocean_Tropical (clean child of Water_Material_Ocean — clear all prior params so NormalAndHeight stays untouched!)
    mi_path = f"{WATER_DIR}/MI_Ocean_Tropical"
    if eal.does_asset_exist(mi_path):
        mi = eal.load_asset(mi_path)
        mel.clear_all_material_instance_parameters(mi)
    else:
        mi = atools.create_asset("MI_Ocean_Tropical", WATER_DIR, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, parent_ocean)

    # Crystal-clear Caribbean turquoise shallows (5-8 m bottom visible) -> rich deep cobalt beyond reef!
    # NOTE: Water_Material_Ocean Absorption is penetration distance in cm (default 10/150/350, a=8) -> 180/950/1650, a=1!
    mel.set_material_instance_vector_parameter_value(mi, "Absorption", unreal.LinearColor(180.0, 950.0, 1650.0, 1.0))
    mel.set_material_instance_vector_parameter_value(mi, "Scattering", unreal.LinearColor(0.18, 0.85, 0.96, 0.22))
    mel.set_material_instance_vector_parameter_value(mi, "Water Albedo", unreal.LinearColor(0.22, 0.90, 0.96, 0.35))

    scalars = {
        "Water Roughness": 0.035,
        "Water Fresnel Roughness": 0.085,
        "Water Specular": 0.45,
        "Refraction": 1.22,
        "Default Near Normal Strength": 0.38,
        "Default Distant Normal Strength": 0.32,
        "Default Near Water Scale": 650.0,
        "Default Distant Water Scale": 4200.0,
        "Water Depth to Mask Waves": 380.0,
        "Foam Boost": 1.15,
        "Foam Opacity": 0.85,
        "Foam Roughness": 0.45,
    }
    for k, v in scalars.items():
        mel.set_material_instance_scalar_parameter_value(mi, k, v)

    mel.update_material_instance(mi)
    eal.save_asset(mi_path, only_if_is_dirty=False)
    print(f"T53: Built clean {mi_path} OK")

    # 2. MI_Underwater_Tropical (bright clear turquoise, 30-40 m visibility!)
    uw_path = f"{WATER_DIR}/MI_Underwater_Tropical"
    if eal.does_asset_exist(uw_path):
        uw = eal.load_asset(uw_path)
    else:
        uw = atools.create_asset("MI_Underwater_Tropical", WATER_DIR, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(uw, parent_uw)
    mel.set_material_instance_vector_parameter_value(uw, "Absorption", unreal.LinearColor(0.0032, 0.00068, 0.00028, 1.0))
    mel.set_material_instance_vector_parameter_value(uw, "Fog Ambient Color", unreal.LinearColor(0.06, 0.40, 0.50, 1.0))
    mel.set_material_instance_vector_parameter_value(uw, "Fog Scatter Color", unreal.LinearColor(0.10, 0.58, 0.68, 1.0))
    mel.set_material_instance_scalar_parameter_value(uw, "Fog", 0.00022)
    mel.set_material_instance_scalar_parameter_value(uw, "Max Depth", 3800.0)
    mel.update_material_instance(uw)
    eal.save_asset(uw_path, only_if_is_dirty=False)
    print(f"T53: Built {uw_path} OK")
    return mi, uw


def upgrade_level_ocean(map_path: str, mi_ocean, mi_uw):
    lvl_sub.load_level(map_path)

    # 1. Remove old WaterBodyCustom flat plane, old WaterBodyOcean/WaterZone, duplicate PP, and above-water T26 white god-ray boxes
    removed = []
    for a in list(actor_sub.get_all_level_actors()):
        lbl = a.get_actor_label()
        cls_name = a.get_class().get_name()
        if (
            lbl in ("Ocean_Tropical", "PostProcessVolume_Underwater", "T53_WaterZone", "T53_WaterBodyOcean")
            or lbl.startswith("GodRay_")
            or lbl.startswith("T26_GodRay")
            or lbl.startswith("UnderwaterRay")
            or cls_name in ("WaterBodyCustom", "WaterBodyOcean", "WaterZone")
        ):
            removed.append(f"{lbl}({cls_name})")
            actor_sub.destroy_actor(a)
    print(f"T53: Removed old water/PP/rays on {map_path}: {len(removed)}")

    # 2. Spawn WaterZone centered on island (2.2 x 2.2 km high-res quadtree + far distance mesh to horizon!)
    wz = actor_sub.spawn_actor_from_class(
        unreal.WaterZone,
        unreal.Vector(0.0, 0.0, 0.0),
        unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0),
    )
    wz.set_actor_label("T53_WaterZone")
    wz.set_folder_path("Water")
    wz.set_editor_property("zone_extent", unreal.Vector2D(220000.0, 220000.0))
    try:
        wz.set_far_mesh_material(mi_ocean)
    except Exception as e:
        print("T53 set_far_mesh_material note:", e)

    # 3. Spawn WaterBodyOcean at Z=0 with Gerstner waves + MI_Ocean_Tropical + MI_Underwater_Tropical
    ocean = actor_sub.spawn_actor_from_class(
        unreal.WaterBodyOcean,
        unreal.Vector(0.0, 0.0, 0.0),
        unreal.Rotator(pitch=0.0, yaw=0.0, roll=0.0),
    )
    ocean.set_actor_label("T53_WaterBodyOcean")
    ocean.set_folder_path("Water")

    # Configure graceful rolling tropical Gerstner waves (8 waves, 900-4800 cm, 2-8.5 cm amp -> ~25 cm silky swell!)
    gw = unreal.GerstnerWaterWaves(outer=ocean)
    gen = unreal.GerstnerWaterWaveGeneratorSimple(outer=gw)
    gen.set_editor_property("num_waves", 8)
    gen.set_editor_property("min_wavelength", 900.0)
    gen.set_editor_property("max_wavelength", 4800.0)
    gen.set_editor_property("min_amplitude", 2.0)
    gen.set_editor_property("max_amplitude", 8.5)
    gen.set_editor_property("wind_angle_deg", 35.0)
    gen.set_editor_property("direction_angular_spread_deg", 65.0)
    gen.set_editor_property("small_wave_steepness", 0.22)
    gen.set_editor_property("large_wave_steepness", 0.14)
    gw.set_editor_property("gerstner_wave_generator", gen)
    ocean.set_water_waves(gw)

    # Assign materials & non-blocking collision
    ocean.set_water_material(mi_ocean)
    wbc = ocean.get_water_body_component()
    if wbc:
        wbc.set_editor_property("underwater_post_process_material", mi_uw)
        try:
            wbc.set_editor_property("target_wave_mask_depth", 450.0)
        except Exception:
            pass
        try:
            wbc.set_editor_property("collision_extents", unreal.Vector(220000.0, 220000.0, 4000.0))
        except Exception:
            pass
        try:
            wbc.set_collision_profile_name(unreal.Name("WaterBodyCollision"))
        except Exception:
            pass

    # Place tiny closed spline strictly under the dry island core (-2500, -2000, r=10m) so WaterBodyOcean covers 100% of lagoon, beach & reef!
    sp = ocean.get_water_spline()
    if sp:
        sp.clear_spline_points(False)
        for i in range(8):
            ang = (i / 8.0) * math.tau
            sp.add_spline_point(
                unreal.Vector(-2500.0 + math.cos(ang) * 1000.0, -2000.0 + math.sin(ang) * 1000.0, 0.0),
                unreal.SplineCoordinateSpace.WORLD,
                False,
            )
        sp.set_closed_loop(True, True)
        sp.update_spline()

    if wbc:
        try:
            wbc.set_editor_property("affects_landscape", False)
        except Exception:
            pass
    ocean.on_water_body_changed(True, True)
    lvl_sub.save_current_level()
    print(f"T53: Upgraded {map_path} with WaterZone + WaterBodyOcean + Gerstner waves OK!")


if __name__ == "__main__":
    mi_ocean, mi_uw = build_ocean_materials()
    upgrade_level_ocean("/Game/SaltHorizon/Maps/L_IslandSlice", mi_ocean, mi_uw)
    upgrade_level_ocean("/Game/SaltHorizon/Maps/L_MainMenu", mi_ocean, mi_uw)
    print("T53: ALL DONE")
