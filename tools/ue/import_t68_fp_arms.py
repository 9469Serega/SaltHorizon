"""T68: realistic first-person arms. Re-imports SK_FPArms (same SK_Mannequin skeleton, so every A_FP_* clip of
T67 keeps working) with two material slots and new textures, and rebuilds the materials:

  slot 0  MI_FPArms      <- M_Skin_FPArms   Subsurface Profile skin, 4K T_FPArms_BC / _N / _ORM
  slot 1  MI_FPArmsGear  <- M_FPArmsGear    default lit cloth/cord/shell, 2K T_FPArmsGear_BC / _N / _ORM

ORM = R ambient occlusion, G roughness (used as is, no remap), B metallic (0). Normal maps are DirectX (green down).

Run (editor closed):
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -dpcvars="Interchange.FeatureFlags.Import.FBX=0" -run=pythonscript -script="C:/SaltHorizon/tools/ue/import_t68_fp_arms.py"
"""
import unreal

eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary

SRC_DIR = "C:/SaltHorizon/SourceArt/Models/Characters/FPArms"
DEST_DIR = "/Game/SaltHorizon/Characters/FPArms"
MAT_DIR = "/Game/SaltHorizon/Materials"
SKEL_PATH = "/Game/Characters/Mannequins/Meshes/SK_Mannequin"
BP_PATH = "/Game/FirstPerson/Blueprints/BP_FirstPersonCharacter"


def import_tex(name, kind):
    task = unreal.AssetImportTask()
    task.filename = f"{SRC_DIR}/{name}.png"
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
    else:
        t.set_editor_property("srgb", False)
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
    # first-person arms are always close to the camera: keep the full 4K mip resident
    t.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_CHARACTER)
    eal.save_asset(f"{DEST_DIR}/{name}", only_if_is_dirty=False)
    return t


def tex_param(m, name, tex, x, y, sampler):
    p = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
    p.set_editor_property("parameter_name", name)
    p.set_editor_property("texture", tex)
    p.set_editor_property("sampler_type", sampler)
    return p


def scalar(m, name, value, x, y):
    s = mel.create_material_expression(m, unreal.MaterialExpressionScalarParameter, x, y)
    s.set_editor_property("parameter_name", name)
    s.set_editor_property("default_value", value)
    return s


def get_material(name):
    path = f"{MAT_DIR}/{name}"
    if eal.does_asset_exist(path):
        return eal.load_asset(path), path
    return atools.create_asset(name, MAT_DIR, unreal.Material, unreal.MaterialFactoryNew()), path


def build_material(name, bc, n, orm, skin):
    m, path = get_material(name)
    mel.delete_all_material_expressions(m)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    m.set_editor_property("used_with_skeletal_mesh", True)
    if skin:
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SUBSURFACE_PROFILE)
    else:
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    p_bc = tex_param(m, "BaseColorTex", bc, -700, -300, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    tint = mel.create_material_expression(m, unreal.MaterialExpressionVectorParameter, -700, -120)
    tint.set_editor_property("parameter_name", "Tint")
    tint.set_editor_property("default_value", unreal.LinearColor(1.0, 1.0, 1.0, 1.0))
    mul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -380, -240)
    mel.connect_material_expressions(p_bc, "RGB", mul, "A")
    mel.connect_material_expressions(tint, "", mul, "B")
    mel.connect_material_property(mul, "", unreal.MaterialProperty.MP_BASE_COLOR)

    p_orm = tex_param(m, "ORMTex", orm, -700, 80, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    mel.connect_material_property(p_orm, "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    rs = scalar(m, "RoughnessScale", 1.0, -700, 300)
    rmul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -380, 160)
    mel.connect_material_expressions(p_orm, "G", rmul, "A")
    mel.connect_material_expressions(rs, "", rmul, "B")
    mel.connect_material_property(rmul, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(p_orm, "B", unreal.MaterialProperty.MP_METALLIC)

    p_n = tex_param(m, "NormalTex", n, -700, 420, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mel.connect_material_property(p_n, "", unreal.MaterialProperty.MP_NORMAL)

    spec = scalar(m, "Specular", 0.38 if skin else 0.5, -380, 360)
    mel.connect_material_property(spec, "", unreal.MaterialProperty.MP_SPECULAR)
    if skin:
        # Subsurface Profile: Opacity scales the scatter radius (1 = full skin scattering). No profile asset is
        # set, so the engine's default (human skin) profile is used.
        sss = scalar(m, "ScatterAmount", 1.0, -380, 480)
        mel.connect_material_property(sss, "", unreal.MaterialProperty.MP_OPACITY)
    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    mi_name = "MI_FPArms" if skin else "MI_FPArmsGear"
    mi_path = f"{DEST_DIR}/{mi_name}"
    if eal.does_asset_exist(mi_path):
        mi = eal.load_asset(mi_path)
    else:
        mi = atools.create_asset(mi_name, DEST_DIR, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, m)
    mel.set_material_instance_texture_parameter_value(mi, "BaseColorTex", bc)
    mel.set_material_instance_texture_parameter_value(mi, "NormalTex", n)
    mel.set_material_instance_texture_parameter_value(mi, "ORMTex", orm)
    mel.update_material_instance(mi)
    eal.save_asset(mi_path, only_if_is_dirty=False)
    print(f"T68: {name} + {mi_name} OK")
    return mi


skin = {k: import_tex(f"T_FPArms_{k}", k) for k in ("BC", "N", "ORM")}
gear = {k: import_tex(f"T_FPArmsGear_{k}", k) for k in ("BC", "N", "ORM")}
print("T68: textures OK (skin 4K, gear 2K)")
mi_skin = build_material("M_Skin_FPArms", skin["BC"], skin["N"], skin["ORM"], True)
mi_gear = build_material("M_FPArmsGear", gear["BC"], gear["N"], gear["ORM"], False)

skel = eal.load_asset(SKEL_PATH)
assert skel is not None, f"Skeleton not found: {SKEL_PATH}"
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
assert skm is not None, "SK_FPArms import failed"
mats = list(skm.get_editor_property("materials"))
names = []
for i, sm in enumerate(mats):
    slot = str(sm.get_editor_property("material_slot_name"))
    names.append(slot)
    use_gear = "Gear" in slot or (i == 1 and "FPArms" not in slot)
    sm.set_editor_property("material_interface", mi_gear if use_gear else mi_skin)
skm.set_editor_property("materials", mats)
eal.save_asset(f"{DEST_DIR}/SK_FPArms", only_if_is_dirty=False)
print(f"T68: SK_FPArms OK | slots={names} | skeleton={skm.get_editor_property('skeleton').get_name()}")

bp = eal.load_asset(BP_PATH)
if bp:
    cdo = unreal.get_default_object(bp.generated_class())
    fp = cdo.get_editor_property("first_person_mesh")
    if fp:
        fp.set_editor_property("skeletal_mesh_asset", skm)
        try:
            fp.set_editor_property("override_materials", [])
        except Exception as e:  # property name differs between versions; harmless
            unreal.log_warning(f"T68: override_materials: {e}")
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        eal.save_asset(BP_PATH, only_if_is_dirty=False)
        print(f"T68: FirstPersonMesh -> SK_FPArms (anim class kept: {fp.get_editor_property('anim_class')})")
print("T68: DONE")
