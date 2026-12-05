"""T48 & T57: Wire SM_Fish_Barracuda_A into BP_Barracuda (scale 1.0) and import 4 FFT 2K ocean textures."""
import os
import unreal

eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary

# 1. Wire SM_Fish_Barracuda_A into BP_Barracuda at scale 1.0
bp = eal.load_asset("/Game/SaltHorizon/Blueprints/BP_Barracuda")
sm = eal.load_asset("/Game/SaltHorizon/Fauna/Fish_Barracuda_A/SM_Fish_Barracuda_A")
if bp and sm:
    cdo = unreal.get_default_object(bp.generated_class())
    mc = cdo.get_component_by_class(unreal.StaticMeshComponent)
    if mc:
        mc.set_static_mesh(sm)
        mc.set_editor_property("relative_scale3d", unreal.Vector(1.0, 1.0, 1.0))
    eal.save_asset("/Game/SaltHorizon/Blueprints/BP_Barracuda", only_if_is_dirty=False)
    print("T48: Wired SM_Fish_Barracuda_A (scale 1.0) onto BP_Barracuda OK")

# Slightly gentler WPO wag amplitude on the long 133cm barracuda body + fins
for mi_path in [
    "/Game/SaltHorizon/Fauna/Fish_Barracuda_A/MI_Fish_Barracuda_A",
    "/Game/SaltHorizon/Fauna/Fish_Barracuda_A/MI_Fish_Barracuda_A_Fins",
]:
    mi = eal.load_asset(mi_path)
    if mi:
        mel.set_material_instance_scalar_parameter_value(mi, "SwimAmplitude", 1.75)
        mel.set_material_instance_scalar_parameter_value(mi, "SwimSpeed", 1.25)
        mel.update_material_instance(mi)
        eal.save_asset(mi_path, only_if_is_dirty=False)

# 2. Import 4 FFT ocean textures from SourceArt/Textures/Water/ -> /Game/SaltHorizon/Textures/Water/
src_dir = "C:/SaltHorizon/SourceArt/Textures/Water"
dest_dir = "/Game/SaltHorizon/Textures/Water"
if not eal.does_directory_exist("/Game/SaltHorizon/Textures"):
    eal.make_directory("/Game/SaltHorizon/Textures")
if not eal.does_directory_exist(dest_dir):
    eal.make_directory(dest_dir)

specs = [
    ("T_Ocean_Normal_Swell_N", "N"),
    ("T_Ocean_Normal_Chop_N", "N"),
    ("T_Ocean_Foam_M", "M"),
    ("T_Ocean_Caustics_FB", "M"),
]
tasks = []
for name, kind in specs:
    t = unreal.AssetImportTask()
    t.filename = f"{src_dir}/{name}.png"
    t.destination_path = dest_dir
    t.destination_name = name
    t.replace_existing = True
    t.automated = True
    t.save = False
    tasks.append(t)
atools.import_asset_tasks(tasks)

for name, kind in specs:
    tex = eal.load_asset(f"{dest_dir}/{name}")
    assert tex is not None, f"Failed to import {name}"
    tex.set_editor_property("srgb", False)
    if kind == "N":
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("flip_green_channel", False)
    else:
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
    eal.save_asset(f"{dest_dir}/{name}", only_if_is_dirty=False)
    print(f"T57: Imported {dest_dir}/{name} ({kind}) OK")

print("T48_T57: DONE")
