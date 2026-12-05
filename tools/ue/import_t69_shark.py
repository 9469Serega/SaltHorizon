"""T69: great hammerhead shark. Imports SK_Shark_Hammerhead (own skeleton, 13 bones), its 4K textures, a material
and the 7 animation clips, then builds 4 automatic LODs.

  /Game/SaltHorizon/Fauna/Shark_Hammerhead/
    SK_Shark_Hammerhead (+ _Skeleton), T_Shark_Hammerhead_BC / _N / _ORM, MI_Shark_Hammerhead
    A_Shark_Hammerhead_Swim, _SwimFast, _TurnL, _TurnR (loops), _Bite, _Hit, _Death (one-shots)
  /Game/SaltHorizon/Materials/M_Shark (default lit; ORM = R AO, G roughness, B metallic 0; normal is DirectX)

Source: SourceArt/Models/Fauna/Shark_Hammerhead (tools/blender/ue/shark_real.py). Length 3.6 m, nose +X, origin at the
body centre, 42k tris at LOD0. Bite: jaw opens 0-0.30 s, snaps shut ~0.42-0.48 s (apply damage at 0.45 s), head shake
to 1.2 s. Death: thrash then rolls belly-up between 0.8 s and 3.2 s.

Run (editor closed):
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -dpcvars="Interchange.FeatureFlags.Import.FBX=0" -run=pythonscript -script="C:/SaltHorizon/tools/ue/import_t69_shark.py"
"""
import json
import unreal

eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary

SRC = "C:/SaltHorizon/SourceArt/Models/Fauna/Shark_Hammerhead"
DEST = "/Game/SaltHorizon/Fauna/Shark_Hammerhead"
MAT_DIR = "/Game/SaltHorizon/Materials"
NAME = "Shark_Hammerhead"
rig = json.load(open(f"{SRC}/rig.json", encoding="utf-8"))


def run_task(filename, dest, name, opts=None):
    t = unreal.AssetImportTask()
    t.filename = filename
    t.destination_path = dest
    t.destination_name = name
    t.replace_existing = True
    t.replace_existing_settings = True
    t.automated = True
    t.save = False
    if opts is not None:
        t.options = opts
    atools.import_asset_tasks([t])
    return eal.load_asset(f"{dest}/{name}")


def import_tex(kind):
    name = f"T_{NAME}_{kind}"
    t = run_task(f"{SRC}/{name}.png", DEST, name)
    assert t, name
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
    t.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_CHARACTER)
    eal.save_asset(f"{DEST}/{name}", only_if_is_dirty=False)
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


def build_material(tex):
    path = f"{MAT_DIR}/M_Shark"
    if eal.does_asset_exist(path):
        m = eal.load_asset(path)
    else:
        m = atools.create_asset("M_Shark", MAT_DIR, unreal.Material, unreal.MaterialFactoryNew())
    mel.delete_all_material_expressions(m)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    m.set_editor_property("used_with_skeletal_mesh", True)
    bc = tex_param(m, "BaseColorTex", tex["BC"], -700, -300, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    tint = mel.create_material_expression(m, unreal.MaterialExpressionVectorParameter, -700, -120)
    tint.set_editor_property("parameter_name", "Tint")
    tint.set_editor_property("default_value", unreal.LinearColor(1.0, 1.0, 1.0, 1.0))
    mul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -380, -240)
    mel.connect_material_expressions(bc, "RGB", mul, "A")
    mel.connect_material_expressions(tint, "", mul, "B")
    mel.connect_material_property(mul, "", unreal.MaterialProperty.MP_BASE_COLOR)
    orm = tex_param(m, "ORMTex", tex["ORM"], -700, 80, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    mel.connect_material_property(orm, "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    rs = scalar(m, "RoughnessScale", 1.0, -700, 300)
    rmul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -380, 160)
    mel.connect_material_expressions(orm, "G", rmul, "A")
    mel.connect_material_expressions(rs, "", rmul, "B")
    mel.connect_material_property(rmul, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(orm, "B", unreal.MaterialProperty.MP_METALLIC)
    n = tex_param(m, "NormalTex", tex["N"], -700, 420, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mel.connect_material_property(n, "", unreal.MaterialProperty.MP_NORMAL)
    spec = scalar(m, "Specular", 0.5, -380, 360)
    mel.connect_material_property(spec, "", unreal.MaterialProperty.MP_SPECULAR)
    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    mi_path = f"{DEST}/MI_{NAME}"
    if eal.does_asset_exist(mi_path):
        mi = eal.load_asset(mi_path)
    else:
        mi = atools.create_asset(f"MI_{NAME}", DEST, unreal.MaterialInstanceConstant,
                                 unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, m)
    mel.set_material_instance_texture_parameter_value(mi, "BaseColorTex", tex["BC"])
    mel.set_material_instance_texture_parameter_value(mi, "NormalTex", tex["N"])
    mel.set_material_instance_texture_parameter_value(mi, "ORMTex", tex["ORM"])
    mel.update_material_instance(mi)
    eal.save_asset(mi_path, only_if_is_dirty=False)
    return mi


tex = {k: import_tex(k) for k in ("BC", "N", "ORM")}
mi = build_material(tex)
print("T69: textures + M_Shark / MI_Shark_Hammerhead OK")

o = unreal.FbxImportUI()
o.import_mesh = True
o.import_as_skeletal = True
o.import_animations = False
o.import_materials = False
o.import_textures = False
o.create_physics_asset = True
o.automated_import_should_detect_type = False
o.mesh_type_to_import = unreal.FBXImportType.FBXIT_SKELETAL_MESH
o.skeletal_mesh_import_data.set_editor_property("import_morph_targets", False)
o.skeletal_mesh_import_data.set_editor_property("convert_scene", True)
o.skeletal_mesh_import_data.set_editor_property("normal_import_method",
                                                 unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS_AND_TANGENTS)
sk = run_task(f"{SRC}/SK_{NAME}.fbx", DEST, f"SK_{NAME}", o)
assert sk, "SK_Shark_Hammerhead import failed"
mats = sk.get_editor_property("materials")
for i, sm in enumerate(mats):
    sm.set_editor_property("material_interface", mi)
    mats[i] = sm
sk.set_editor_property("materials", mats)
eal.save_asset(sk.get_path_name(), only_if_is_dirty=False)
skel = sk.get_editor_property("skeleton")
print(f"T69: SK OK skeleton={skel.get_name()} bounds={sk.get_bounds().box_extent}")

for clip, info in rig["clips"].items():
    ao = unreal.FbxImportUI()
    ao.import_mesh = False
    ao.import_as_skeletal = True
    ao.import_animations = True
    ao.import_materials = False
    ao.import_textures = False
    ao.automated_import_should_detect_type = False
    ao.mesh_type_to_import = unreal.FBXImportType.FBXIT_ANIMATION
    ao.skeleton = skel
    ao.anim_sequence_import_data.set_editor_property("convert_scene", True)
    ao.anim_sequence_import_data.set_editor_property("import_bone_tracks", True)
    name = f"A_{NAME}_{clip}"
    a = run_task(f"{SRC}/{name}.fbx", DEST, name, ao)
    assert a, name
    try:
        a.set_editor_property("loop", bool(info["loop"]))  # hint only; looping is set by the player / AnimBP
    except Exception:
        pass
    a.set_editor_property("enable_root_motion", False)
    eal.save_asset(f"{DEST}/{name}", only_if_is_dirty=False)
    print(f"T69: {name} len={a.get_play_length():.2f}s (expected {info['seconds']}s, loop={info['loop']})")

# LODs: 42k -> ~21k -> ~10k -> ~5k (UE default reduction settings for 4 LODs)
sub = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)
ok = sub.regenerate_lod(sk, 4, True, True)
eal.save_asset(sk.get_path_name(), only_if_is_dirty=False)
print(f"T69: LOD regen={ok} lods={sk.get_lod_num() if hasattr(sk, 'get_lod_num') else '?'}")
print("T69: DONE")
# Root-scale fix for the clips (see the script).
exec(open("C:/SaltHorizon/tools/ue/fix_t69_shark_clips.py", encoding="utf-8").read())
# The FBX import creates SK_Shark_Hammerhead_Skeleton and _PhysicsAsset in memory only; save the whole folder,
# or the clips lose their skeleton on the next editor start.
for extra in (skel, sk.get_editor_property("physics_asset")):
    if extra:
        eal.save_asset(extra.get_path_name(), only_if_is_dirty=False)
eal.save_directory(DEST, only_if_is_dirty=False, recursive=True)
print("T69: saved", [str(p) for p in eal.list_assets(DEST, recursive=False)])
