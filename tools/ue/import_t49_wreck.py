"""T49/T41: Import all 7 sunken schooner models from SourceArt/Models/Wreck/* with Nanite + 4K PBR
and Complex-As-Simple collision on HullBow/HullStern so players can swim through breaches!
"""
import glob
import json
import os
import sys
import unreal

sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import import_source_art as isa

# Force legacy FBX importer so UCX collision & smoothing match asset.json 1:1
unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX 0")

WRECK_SRC = r"C:\SaltHorizon\SourceArt\Models\Wreck"
MESH_DIR = "/Game/SaltHorizon/Meshes/Wreck"
TEX_DIR = "/Game/SaltHorizon/Textures/Wreck"
MAT_DIR = "/Game/SaltHorizon/Materials/Wreck"

for d in (MESH_DIR, TEX_DIR, MAT_DIR):
    isa.ensure_dir(d)

eal = unreal.EditorAssetLibrary
asset_tools = unreal.AssetToolsHelpers.get_asset_tools()

dirs = sorted(glob.glob(os.path.join(WRECK_SRC, "Wreck_*")))
assert len(dirs) == 7, f"Expected 7 wreck dirs, got {len(dirs)}"

for d in dirs:
    meta_path = os.path.join(d, "asset.json")
    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)
    name = meta["name"]
    fbx_path = os.path.join(d, f"SM_{name}.fbx")
    assert os.path.exists(fbx_path), f"Missing {fbx_path}"

    tex_bc = isa.import_texture(os.path.join(d, f"T_{name}_BC.png"), TEX_DIR, f"T_{name}_BC", "BC")
    tex_n = isa.import_texture(os.path.join(d, f"T_{name}_N.png"), TEX_DIR, f"T_{name}_N", "N")
    tex_orm = isa.import_texture(os.path.join(d, f"T_{name}_ORM.png"), TEX_DIR, f"T_{name}_ORM", "ORM")

    mi = isa.create_material_instance(MAT_DIR, name, meta, tex_bc, tex_n, tex_orm)

    # Import FBX static mesh
    sm_name = f"SM_{name}"
    sm_path = f"{MESH_DIR}/{sm_name}"
    opts = unreal.FbxImportUI()
    opts.import_mesh = True
    opts.import_textures = False
    opts.import_materials = False
    opts.import_as_skeletal = False
    opts.mesh_type_to_import = unreal.FBXImportType.FBXIT_STATIC_MESH
    sdata = opts.static_mesh_import_data
    sdata.combine_meshes = True
    sdata.auto_generate_collision = False
    sdata.one_convex_hull_per_ucx = True
    sdata.convert_scene = True
    sdata.force_front_x_axis = False
    sdata.normal_import_method = unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS_AND_TANGENTS

    task = unreal.AssetImportTask()
    task.filename = fbx_path.replace("\\", "/")
    task.destination_path = MESH_DIR
    task.destination_name = sm_name
    task.replace_existing = True
    task.replace_existing_settings = True
    task.automated = True
    task.save = False
    task.options = opts
    asset_tools.import_asset_tasks([task])

    sm = eal.load_asset(sm_path)
    assert sm is not None, f"Failed to import {sm_path}"

    # Assign MI
    sm.set_material(0, mi)

    # Enable Nanite
    ns = sm.get_editor_property("nanite_settings")
    ns.enabled = True
    sm.set_editor_property("nanite_settings", ns)

    # Complex-As-Simple collision on HullBow & HullStern so players can swim through breaches & ribs
    if name in ("Wreck_HullBow", "Wreck_HullStern"):
        bs = sm.get_editor_property("body_setup")
        if bs is not None:
            bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)

    eal.save_asset(sm_path, only_if_is_dirty=False)
    b = sm.get_bounds().box_extent
    sz = (round(b.x * 2, 1), round(b.y * 2, 1), round(b.z * 2, 1))
    print(f"T49_IMPORT: {sm_name} size_cm={sz} expected={meta['size_cm']} nanite=ON OK")

print("T49_IMPORT: ALL 7 WRECK ASSETS IMPORTED OK!")
