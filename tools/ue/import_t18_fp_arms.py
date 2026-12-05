"""T18: Import custom first-person survivor arms SK_FPArms + A_FP_Swim + A_FP_Strike onto SK_Mannequin,
build warm subsurface skin material M_Skin_FPArms / MI_FPArms, and assign to BP_FirstPersonCharacter.FirstPersonMesh.

Run:
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -dpcvars="Interchange.FeatureFlags.Import.FBX=0" -run=pythonscript -script="C:/SaltHorizon/tools/ue/import_t18_fp_arms.py"
"""
import os
import unreal

eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary

SRC_DIR = "C:/SaltHorizon/SourceArt/Models/Characters/FPArms"
DEST_DIR = "/Game/SaltHorizon/Characters/FPArms"
SKEL_PATH = "/Game/Characters/Mannequins/Meshes/SK_Mannequin"

if not eal.does_directory_exist("/Game/SaltHorizon/Characters"):
    eal.make_directory("/Game/SaltHorizon/Characters")
if not eal.does_directory_exist(DEST_DIR):
    eal.make_directory(DEST_DIR)


def import_tex(fn, name, kind):
    task = unreal.AssetImportTask()
    task.filename = f"{SRC_DIR}/{fn}"
    task.destination_path = DEST_DIR
    task.destination_name = name
    task.replace_existing = True
    task.automated = True
    task.save = False
    atools.import_asset_tasks([task])
    t = eal.load_asset(f"{DEST_DIR}/{name}")
    if kind == "BC":
        t.set_editor_property("srgb", True)
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)
    elif kind == "N":
        t.set_editor_property("srgb", False)
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        t.set_editor_property("flip_green_channel", False)
    elif kind == "ORM":
        t.set_editor_property("srgb", False)
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
    eal.save_asset(f"{DEST_DIR}/{name}", only_if_is_dirty=False)
    return t


t_bc = import_tex("T_FPArms_BC.png", "T_FPArms_BC", "BC")
t_n = import_tex("T_FPArms_N.png", "T_FPArms_N", "N")
t_orm = import_tex("T_FPArms_ORM.png", "T_FPArms_ORM", "ORM")
print("T18: Imported 2K textures OK")

# Create warm Subsurface skin material M_Skin_FPArms
mat_path = "/Game/SaltHorizon/Materials/M_Skin_FPArms"
if eal.does_asset_exist(mat_path):
    m = eal.load_asset(mat_path)
else:
    m = atools.create_asset("M_Skin_FPArms", "/Game/SaltHorizon/Materials", unreal.Material, unreal.MaterialFactoryNew())

mel.delete_all_material_expressions(m)
m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SUBSURFACE)

p_bc = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -520, -240)
p_bc.set_editor_property("parameter_name", "BaseColorTex")
p_bc.set_editor_property("texture", t_bc)
mel.connect_material_property(p_bc, "", unreal.MaterialProperty.MP_BASE_COLOR)

p_orm = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -520, 40)
p_orm.set_editor_property("parameter_name", "ORMTex")
p_orm.set_editor_property("texture", t_orm)
p_orm.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
# Soften mirrored-UV AO baking contrast on forearms: Lerp(0.85, 1.0, ORM.R)
ao_soft = mel.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -220, -20)
ao_soft.set_editor_property("const_a", 0.85)
ao_soft.set_editor_property("const_b", 1.0)
mel.connect_material_expressions(p_orm, "R", ao_soft, "Alpha")
mel.connect_material_property(ao_soft, "", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)

# Natural skin/linen roughness range [0.48, 0.90]
r_soft = mel.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -220, 120)
r_soft.set_editor_property("const_a", 0.48)
r_soft.set_editor_property("const_b", 0.90)
mel.connect_material_expressions(p_orm, "G", r_soft, "Alpha")
mel.connect_material_property(r_soft, "", unreal.MaterialProperty.MP_ROUGHNESS)
mel.connect_material_property(p_orm, "B", unreal.MaterialProperty.MP_METALLIC)

p_n = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -520, 320)
p_n.set_editor_property("parameter_name", "NormalTex")
p_n.set_editor_property("texture", t_n)
p_n.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
mel.connect_material_property(p_n, "", unreal.MaterialProperty.MP_NORMAL)

# Subtle realistic skin subsurface scatter (high opacity = crisp skin, gentle glow on finger edges)
sss_tint = mel.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, -520, 560)
sss_tint.set_editor_property("constant", unreal.LinearColor(0.24, 0.08, 0.04, 1.0))
sss_mul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -220, 480)
mel.connect_material_expressions(p_bc, "", sss_mul, "A")
mel.connect_material_expressions(sss_tint, "", sss_mul, "B")
mel.connect_material_property(sss_mul, "", unreal.MaterialProperty.MP_SUBSURFACE_COLOR)

op_c = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -220, 620)
op_c.set_editor_property("r", 0.90)
mel.connect_material_property(op_c, "", unreal.MaterialProperty.MP_OPACITY)

mel.recompile_material(m)
eal.save_asset(mat_path, only_if_is_dirty=False)

mi_path = f"{DEST_DIR}/MI_FPArms"
if eal.does_asset_exist(mi_path):
    mi = eal.load_asset(mi_path)
else:
    mi = atools.create_asset("MI_FPArms", DEST_DIR, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
mel.set_material_instance_parent(mi, m)
mel.set_material_instance_texture_parameter_value(mi, "BaseColorTex", t_bc)
mel.set_material_instance_texture_parameter_value(mi, "NormalTex", t_n)
mel.set_material_instance_texture_parameter_value(mi, "ORMTex", t_orm)
mel.update_material_instance(mi)
eal.save_asset(mi_path, only_if_is_dirty=False)
print("T18: Built M_Skin_FPArms + MI_FPArms OK")

# Load existing SK_Mannequin skeleton
skel = eal.load_asset(SKEL_PATH)
assert skel is not None, f"Skeleton not found: {SKEL_PATH}"
print("T18: Target skeleton:", skel.get_path_name())

# Import SK_FPArms SkeletalMesh onto SK_Mannequin
opts = unreal.FbxImportUI()
opts.import_mesh = True
opts.import_as_skeletal = True
opts.import_textures = False
opts.import_materials = False
opts.import_animations = False
opts.mesh_type_to_import = unreal.FBXImportType.FBXIT_SKELETAL_MESH
opts.skeleton = skel
opts.create_physics_asset = False
opts.automated_import_should_detect_type = False
sm_d = opts.skeletal_mesh_import_data
sm_d.import_uniform_scale = 1.0
sm_d.normal_import_method = unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS_AND_TANGENTS

task = unreal.AssetImportTask()
task.filename = f"{SRC_DIR}/SK_FPArms.fbx"
task.destination_path = DEST_DIR
task.destination_name = "SK_FPArms"
task.replace_existing = True
task.replace_existing_settings = True
task.automated = True
task.save = False
task.options = opts
atools.import_asset_tasks([task])

skm = eal.load_asset(f"{DEST_DIR}/SK_FPArms")
assert skm is not None, "Failed to import SK_FPArms!"
# Assign MI_FPArms to all material slots
mats = list(skm.get_editor_property("materials"))
for i in range(len(mats)):
    mats[i].set_editor_property("material_interface", mi)
skm.set_editor_property("materials", mats)
eal.save_asset(f"{DEST_DIR}/SK_FPArms", only_if_is_dirty=False)
print(f"T18: Imported SK_FPArms OK | skel={skm.get_editor_property('skeleton').get_name()} | mats={len(mats)}")

# Import A_FP_Swim and A_FP_Strike animations onto SK_Mannequin
for anim_name in ["A_FP_Swim", "A_FP_Strike"]:
    aopts = unreal.FbxImportUI()
    aopts.import_mesh = False
    aopts.import_as_skeletal = False
    aopts.import_animations = True
    aopts.import_textures = False
    aopts.import_materials = False
    aopts.mesh_type_to_import = unreal.FBXImportType.FBXIT_ANIMATION
    aopts.skeleton = skel
    aopts.automated_import_should_detect_type = False

    at = unreal.AssetImportTask()
    at.filename = f"{SRC_DIR}/{anim_name}.fbx"
    at.destination_path = DEST_DIR
    at.destination_name = anim_name
    at.replace_existing = True
    at.replace_existing_settings = True
    at.automated = True
    at.save = False
    at.options = aopts
    atools.import_asset_tasks([at])
    aseq = eal.load_asset(f"{DEST_DIR}/{anim_name}")
    if aseq:
        eal.save_asset(f"{DEST_DIR}/{anim_name}", only_if_is_dirty=False)
        print(f"T18: Imported {anim_name} OK | len={aseq.get_editor_property('sequence_length'):.2f}s")
    else:
        unreal.log_error(f"T18: Failed to import {anim_name}")

# Assign SK_FPArms to BP_FirstPersonCharacter's FirstPersonMesh component
bp_path = "/Game/FirstPerson/Blueprints/BP_FirstPersonCharacter"
bp = eal.load_asset(bp_path)
if bp:
    cdo = unreal.get_default_object(bp.generated_class())
    fp_comp = cdo.get_editor_property("first_person_mesh")
    if fp_comp:
        fp_comp.set_editor_property("skeletal_mesh_asset", skm)
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        eal.save_asset(bp_path, only_if_is_dirty=False)
        print(f"T18: Wired {fp_comp.get_name()} -> SK_FPArms on BP_FirstPersonCharacter OK!")
    else:
        unreal.log_warning("T18: first_person_mesh is None on BP_FirstPersonCharacter CDO!")

print("T18: IMPORT & WIRE COMPLETE")
