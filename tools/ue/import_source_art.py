"""Import Claude's SourceArt/Models/* assets into Unreal Engine 5.8 per Docs/ASSET_PIPELINE.md.

Usage:
    UnrealEditor-Cmd.exe SaltHorizon.uproject -run=pythonscript -script=tools/ue/import_source_art.py -unattended -nullrhi -nosplash
"""

import glob
import json
import os
import sys
import unreal

PROJECT_ROOT = "C:/SaltHorizon"
SOURCE_ART_ROOT = os.path.join(PROJECT_ROOT, "SourceArt", "Models")

asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
mat_lib = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary

M_PROP = unreal.load_asset("/Game/SaltHorizon/Materials/M_Prop.M_Prop")
M_FOLIAGE = unreal.load_asset("/Game/SaltHorizon/Materials/M_Foliage.M_Foliage")
M_FOLIAGE_MASKED = unreal.load_asset("/Game/SaltHorizon/Materials/M_Foliage_Masked.M_Foliage_Masked")
M_FISH_SWIM = unreal.load_asset("/Game/SaltHorizon/Materials/M_FishSwim.M_FishSwim")
M_FISH_FIN = unreal.load_asset("/Game/SaltHorizon/Materials/M_FishFin.M_FishFin")


def ensure_dir(content_path: str):
    if not eal.does_directory_exist(content_path):
        eal.make_directory(content_path)


def import_texture(src_path: str, dest_dir: str, asset_name: str, kind: str):
    if not os.path.exists(src_path):
        return None
    full_path = f"{dest_dir}/{asset_name}"
    task = unreal.AssetImportTask()
    task.filename = src_path.replace("\\", "/")
    task.destination_path = dest_dir
    task.destination_name = asset_name
    task.replace_existing = True
    task.replace_existing_settings = False
    task.automated = True
    task.save = False
    asset_tools.import_asset_tasks([task])

    tex = eal.load_asset(full_path)
    if not tex:
        unreal.log_error(f"Failed to import texture {src_path}")
        return None

    if kind == "BC":
        tex.set_editor_property("srgb", True)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)
    elif kind == "N":
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("flip_green_channel", False)
    elif kind == "ORM":
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)

    eal.save_asset(full_path, only_if_is_dirty=False)
    return tex


def create_material_instance(dest_dir: str, name: str, meta: dict, tex_bc, tex_n, tex_orm, suffix: str = "", parent_override=None):
    mi_name = f"MI_{name}{suffix}"
    mi_path = f"{dest_dir}/{mi_name}"
    if eal.does_asset_exist(mi_path):
        mi = eal.load_asset(mi_path)
    else:
        mi = asset_tools.create_asset(mi_name, dest_dir, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())

    is_foliage = bool(meta.get("foliage", False)) or meta.get("material") == "M_Foliage"
    is_masked = bool(meta.get("alpha_mask", False))
    is_fish = meta.get("category") == "Fauna" and name.startswith("Fish_") and M_FISH_SWIM is not None
    if parent_override is not None:
        parent = parent_override
    elif is_foliage:
        parent = M_FOLIAGE_MASKED if is_masked else M_FOLIAGE
    elif is_fish:
        parent = M_FISH_SWIM
    else:
        parent = M_PROP

    mat_lib.set_material_instance_parent(mi, parent)

    if tex_bc:
        mat_lib.set_material_instance_texture_parameter_value(mi, "BaseColorTex", tex_bc)
    if tex_n:
        mat_lib.set_material_instance_texture_parameter_value(mi, "NormalTex", tex_n)
    if tex_orm:
        mat_lib.set_material_instance_texture_parameter_value(mi, "ORMTex", tex_orm)

    if is_foliage:
        size_cm = meta.get("size_cm", [200, 200, 200])
        h = float(size_cm[2]) if len(size_cm) >= 3 else 200.0
        mat_lib.set_material_instance_scalar_parameter_value(mi, "WindHeightScale", max(45.0, h * 0.85))
        if h > 350.0:
            # Tall palm tree: gentle canopy sway + leaflet flutter
            mat_lib.set_material_instance_scalar_parameter_value(mi, "WindStrength", 11.0)
            mat_lib.set_material_instance_scalar_parameter_value(mi, "WindFlutterStrength", 2.8)
            mat_lib.set_material_instance_scalar_parameter_value(mi, "SubsurfaceStrength", 0.42)
        elif h <= 100.0:
            # Beach grass / low ground cover
            mat_lib.set_material_instance_scalar_parameter_value(mi, "WindStrength", 2.4)
            mat_lib.set_material_instance_scalar_parameter_value(mi, "WindFlutterStrength", 1.1)
            mat_lib.set_material_instance_scalar_parameter_value(mi, "SubsurfaceStrength", 0.45)
        else:
            # Coastal bush: compact breezy rustle
            mat_lib.set_material_instance_scalar_parameter_value(mi, "WindStrength", 3.5)
            mat_lib.set_material_instance_scalar_parameter_value(mi, "WindFlutterStrength", 1.4)
            mat_lib.set_material_instance_scalar_parameter_value(mi, "SubsurfaceStrength", 0.38)
    elif is_fish:
        size_cm = meta.get("size_cm", [40, 8, 18])
        length_cm = float(size_cm[0]) if len(size_cm) >= 1 else 40.0
        mat_lib.set_material_instance_scalar_parameter_value(mi, "FishHalfLength", max(10.0, length_cm * 0.5))
        mat_lib.set_material_instance_scalar_parameter_value(mi, "SwimSpeed", 1.35)
        mat_lib.set_material_instance_scalar_parameter_value(mi, "SwimAmplitude", 2.4)

    if bool(meta.get("two_sided", False)) and not is_foliage and parent_override is None:
        bpo = mi.get_editor_property("base_property_overrides")
        bpo.set_editor_property("override_two_sided", True)
        bpo.set_editor_property("two_sided", True)
        mi.set_editor_property("base_property_overrides", bpo)

    mat_lib.update_material_instance(mi)
    eal.save_asset(mi_path, only_if_is_dirty=False)
    return mi


def import_static_mesh(fbx_path: str, dest_dir: str, mesh_name: str, meta: dict, mi, mi_fins=None):
    full_path = f"{dest_dir}/{mesh_name}"
    collision_spec = str(meta.get("collision", "")).strip().lower()
    want_nanite = bool(meta.get("nanite", True))
    want_auto_col = False  # UCX comes from FBX; "none" means intentionally no collision

    opts = unreal.FbxImportUI()
    opts.import_mesh = True
    opts.import_textures = False
    opts.import_materials = False
    opts.import_as_skeletal = False
    opts.mesh_type_to_import = unreal.FBXImportType.FBXIT_STATIC_MESH
    opts.automated_import_should_detect_type = False

    sm_data = opts.static_mesh_import_data
    sm_data.combine_meshes = True
    sm_data.import_uniform_scale = 1.0
    sm_data.normal_import_method = unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS_AND_TANGENTS
    sm_data.auto_generate_collision = want_auto_col
    sm_data.one_convex_hull_per_ucx = True
    sm_data.remove_degenerates = False
    sm_data.build_nanite = want_nanite
    sm_data.generate_lightmap_u_vs = False

    task = unreal.AssetImportTask()
    task.filename = fbx_path.replace("\\", "/")
    task.destination_path = dest_dir
    task.destination_name = mesh_name
    task.replace_existing = True
    task.replace_existing_settings = True
    task.automated = True
    task.save = False
    task.options = opts

    asset_tools.import_asset_tasks([task])

    sm = eal.load_asset(full_path)
    if not sm:
        unreal.log_error(f"Failed to import mesh {fbx_path}")
        return None

    # Enforce Nanite & collision rules explicitly on the StaticMesh asset
    try:
        ns = sm.get_editor_property("nanite_settings")
        ns.set_editor_property("enabled", want_nanite)
        sm.set_editor_property("nanite_settings", ns)
    except Exception as e:
        unreal.log_warning(f"Nanite setting note for {mesh_name}: {e}")

    # Assign our Material Instance(s) to all material slots (supports 2-slot Fish: Body + Fins!)
    num_mats = len(sm.static_materials)
    for idx in range(max(1, num_mats)):
        slot_name = str(sm.static_materials[idx].material_slot_name).lower() if idx < num_mats else ""
        if mi_fins is not None and ("fin" in slot_name or idx == 1):
            sm.set_material(idx, mi_fins)
        else:
            sm.set_material(idx, mi)

    # If asset.json says collision == "none", ensure zero simple collision
    if collision_spec == "none":
        try:
            unreal.EditorStaticMeshLibrary.remove_collisions(sm)
        except Exception:
            pass
        bs = sm.get_editor_property("body_setup")
        if bs:
            bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_SIMPLE_AS_COMPLEX)

    # Create named StaticMeshSockets from asset.json ("sockets": {"Grip": [x_m, y_m, z_m], ...})
    sockets_meta = meta.get("sockets")
    if isinstance(sockets_meta, dict) and sockets_meta:
        added_names = []
        for sname, scoords in sockets_meta.items():
            if isinstance(scoords, (list, tuple)) and len(scoords) >= 3:
                if not sm.find_socket(unreal.Name(sname)):
                    sock = unreal.StaticMeshSocket(outer=sm)
                    sock.set_editor_property("socket_name", unreal.Name(sname))
                    sock.set_editor_property(
                        "relative_location",
                        unreal.Vector(float(scoords[0]) * 100.0, float(scoords[1]) * 100.0, float(scoords[2]) * 100.0),
                    )
                    sm.add_socket(sock)
                    added_names.append(sname)
        if added_names:
            print(f"  Sockets added on {mesh_name}: {added_names}")

    eal.save_asset(full_path, only_if_is_dirty=False)
    return sm


def inspect_mesh(sm, meta: dict):
    b = sm.get_bounds()
    imp_size = (b.box_extent.x * 2.0, b.box_extent.y * 2.0, b.box_extent.z * 2.0)
    exp_size = meta.get("size_cm", [0, 0, 0])
    nanite_on = False
    try:
        nanite_on = bool(sm.get_editor_property("nanite_settings").get_editor_property("enabled"))
    except Exception:
        pass
    convex_cnt = -1
    simple_cnt = -1
    try:
        convex_cnt = unreal.EditorStaticMeshLibrary.get_convex_collision_count(sm)
        simple_cnt = unreal.EditorStaticMeshLibrary.get_simple_collision_count(sm)
    except Exception:
        pass
    print(
        f"IMPORTED {meta['category']}/{meta['name']}: "
        f"size=({imp_size[0]:.1f},{imp_size[1]:.1f},{imp_size[2]:.1f})cm "
        f"expected=({exp_size[0]:.1f},{exp_size[1]:.1f},{exp_size[2]:.1f})cm | "
        f"nanite={nanite_on} | convex={convex_cnt} simple={simple_cnt} (spec={meta.get('collision')}) | "
        f"mats={len(sm.static_materials)}"
    )


def main():
    args = sys.argv[1:]
    only_filter = None
    categories = []
    i = 0
    while i < len(args):
        if args[i] == "--only" and i + 1 < len(args):
            only_filter = {s.strip() for s in args[i + 1].split(",") if s.strip()}
            i += 2
        else:
            categories.append(args[i])
            i += 1
    if not categories:
        categories = ["Nature", "Items", "Fauna", "Beach"]
    pattern_dirs = []
    for cat in categories:
        cat_dir = os.path.join(SOURCE_ART_ROOT, cat)
        if not os.path.isdir(cat_dir):
            continue
        for entry in sorted(os.listdir(cat_dir)):
            if only_filter is not None and entry not in only_filter and f"{cat}/{entry}" not in only_filter:
                continue
            ad = os.path.join(cat_dir, entry)
            if os.path.isfile(os.path.join(ad, "asset.json")):
                pattern_dirs.append((cat, entry, ad))

    print(f"=== IMPORTING {len(pattern_dirs)} ASSETS FROM {categories} ===")
    for cat, entry, ad in pattern_dirs:
        with open(os.path.join(ad, "asset.json"), "r", encoding="utf-8") as f:
            meta = json.load(f)
        name = meta["name"]
        dest_dir = f"/Game/SaltHorizon/{cat}/{name}"
        ensure_dir(f"/Game/SaltHorizon/{cat}")
        ensure_dir(dest_dir)

        tex_bc = import_texture(os.path.join(ad, f"T_{name}_BC.png"), dest_dir, f"T_{name}_BC", "BC")
        tex_n = import_texture(os.path.join(ad, f"T_{name}_N.png"), dest_dir, f"T_{name}_N", "N")
        tex_orm = import_texture(os.path.join(ad, f"T_{name}_ORM.png"), dest_dir, f"T_{name}_ORM", "ORM")

        mi = create_material_instance(dest_dir, name, meta, tex_bc, tex_n, tex_orm)
        mi_fins = None
        slots = [str(s).lower() for s in (meta.get("material_slots") or [])]
        if any("fin" in s for s in slots) and M_FISH_FIN is not None:
            mi_fins = create_material_instance(dest_dir, name, meta, tex_bc, tex_n, tex_orm, suffix="_Fins", parent_override=M_FISH_FIN)
        sm = import_static_mesh(os.path.join(ad, f"SM_{name}.fbx"), dest_dir, f"SM_{name}", meta, mi, mi_fins=mi_fins)
        if sm:
            inspect_mesh(sm, meta)

    print("=== IMPORT COMPLETE ===")


if __name__ == "__main__":
    main()
