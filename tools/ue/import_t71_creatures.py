"""T71: live fauna for the resource items (Data/Items.json).

  Fish (skeletal, like T66) -> new Blueprints copied from BP_Fish_Snapper, DropItem set:
    Fish_Grouper_A  -> BP_Fish_Grouper  (grouper_scale), 0.75 m SL, adults x0.9-1.4
    Fish_Lionfish_A -> BP_Fish_Lionfish (lionfish),      0.28 m SL
  Creatures (own skeletons, like T69 shark), material M_Creature (default lit, ORM):
    Crab_Mud     (crab_meat)    44 bones: Idle, Walk, Run (loops), Attack, Burrow, Hit, Death
    Turtle_Green (turtle_shell) 17 bones: Swim, SwimFast, Glide, TurnL, TurnR, Crawl (loops), Breathe, Hit, Death
    Octopus_Day  (octopus_ink)  70 bones: Idle, Crawl, Swim (loops), Ink, Grab, Hit, Death
  Each creature lands in /Game/SaltHorizon/Fauna/<Name>/: SK_, _Skeleton, _PhysicsAsset, T_*_BC/N/ORM, MI_, A_*,
  plus 4 automatic LODs. Event times for AI / FX are the *_time_s keys of each SourceArt rig.json.

Run (editor closed):
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -dpcvars="Interchange.FeatureFlags.Import.FBX=0" -run=pythonscript -script="C:/SaltHorizon/tools/ue/import_t71_creatures.py"
"""
import json
import sys
import unreal

eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary

ROOT = "C:/SaltHorizon"
SRC = f"{ROOT}/SourceArt/Models/Fauna"
FAUNA = "/Game/SaltHorizon/Fauna"
MAT_DIR = "/Game/SaltHorizon/Materials"
BP_DIR = "/Game/SaltHorizon/Blueprints"

FISH = {  # folder suffix -> (Blueprint, DropItem)
    "Grouper": ("BP_Fish_Grouper", "grouper_scale"),
    "Lionfish": ("BP_Fish_Lionfish", "lionfish"),
}
CREATURES = ["Crab_Mud", "Turtle_Green", "Octopus_Day"]


def log(msg):
    unreal.log_warning("T71: " + msg)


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


def sk_options():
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
    return o


def anim_options(skel):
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
    return ao


def import_clip(src_dir, dest, base, clip, skel, info=None):
    name = f"A_{base}_{clip}"
    a = run_task(f"{src_dir}/{name}.fbx", dest, name, anim_options(skel))
    assert a, name
    a.set_editor_property("enable_root_motion", False)
    eal.save_asset(f"{dest}/{name}", only_if_is_dirty=False)
    exp = f" (expected {info['seconds']}s, loop={info['loop']})" if info else ""
    log(f"{name} len={a.get_play_length():.2f}s{exp}")
    return a


def save_folder(dest, sk):
    # the FBX import leaves _Skeleton and _PhysicsAsset in memory only: save them and the whole folder
    for extra in (sk.get_editor_property("skeleton"), sk.get_editor_property("physics_asset")):
        if extra:
            eal.save_asset(extra.get_path_name(), only_if_is_dirty=False)
    eal.save_directory(dest, only_if_is_dirty=False, recursive=True)


# ---------------------------------------------------------------- fish
def import_fish():
    # static mesh + MI_Fish_*_A / _Fins through the usual SourceArt importer
    sys.path.append(f"{ROOT}/tools/ue")
    import import_source_art
    sys.argv = ["import_source_art.py", "Fauna", "--only", ",".join(f"Fish_{f}_A" for f in FISH)]
    import_source_art.main()

    template = unreal.load_asset(f"{BP_DIR}/BP_Fish_Snapper")
    for fish, (bp_name, drop) in FISH.items():
        folder = f"Fish_{fish}_A"
        dest = f"{FAUNA}/{folder}"
        rig = json.load(open(f"{SRC}/{folder}/rig.json", encoding="utf-8"))
        sk = run_task(f"{SRC}/{folder}/SK_{folder}.fbx", dest, f"SK_{folder}", sk_options())
        assert sk, folder
        mats = sk.get_editor_property("materials")
        for i, sm in enumerate(mats):
            slot = str(sm.get_editor_property("material_slot_name"))
            mi = eal.load_asset(f"{dest}/MI_{folder}" + ("_Fins" if "Fin" in slot else ""))
            sm.set_editor_property("material_interface", mi)
            mats[i] = sm
        sk.set_editor_property("materials", mats)
        eal.save_asset(sk.get_path_name(), only_if_is_dirty=False)
        skel = sk.get_editor_property("skeleton")
        anims = {c: import_clip(f"{SRC}/{folder}", dest, folder, c, skel) for c in ("Swim", "Idle", "TurnL", "TurnR")}
        sub = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)
        sub.regenerate_lod(sk, 4, True, True)
        save_folder(dest, sk)

        bp_path = f"{BP_DIR}/{bp_name}"
        bp = eal.load_asset(bp_path) if eal.does_asset_exist(bp_path) else \
            atools.duplicate_asset(bp_name, BP_DIR, template)
        assert bp, bp_name
        cdo = unreal.get_default_object(bp.generated_class())
        cdo.set_editor_property("body_mesh", sk)
        cdo.set_editor_property("swim_anim", anims["Swim"])
        lo, hi = rig.get("adult_scale_range", [1.0, 1.0])
        cdo.set_editor_property("size_range", unreal.Vector2D(lo, hi))
        cdo.set_editor_property("drop_item", drop)
        if fish == "Grouper":  # slow, heavy, sits near the bottom
            cdo.set_editor_property("cruise_speed", 55.0)
            cdo.set_editor_property("health", 45.0)
            cdo.set_editor_property("max_depth", 700.0)
        else:  # lionfish hovers, barely flees (it relies on its spines)
            cdo.set_editor_property("cruise_speed", 25.0)
            cdo.set_editor_property("flee_speed", 90.0)
            cdo.set_editor_property("fear_radius", 80.0)
            cdo.set_editor_property("health", 10.0)
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        log(f"{bp_name}: mesh={sk.get_name()} drop={drop} size=({lo},{hi}) "
            f"saved={eal.save_asset(bp.get_path_name(), only_if_is_dirty=False)}")


# ---------------------------------------------------------------- creatures
def import_tex(src_dir, dest, base, kind):
    name = f"T_{base}_{kind}"
    t = run_task(f"{src_dir}/{name}.png", dest, name)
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
    eal.save_asset(f"{dest}/{name}", only_if_is_dirty=False)
    return t


def creature_material():
    path = f"{MAT_DIR}/M_Creature"
    if eal.does_asset_exist(path):
        return eal.load_asset(path)
    m = atools.create_asset("M_Creature", MAT_DIR, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    m.set_editor_property("used_with_skeletal_mesh", True)

    def tex_param(name, x, y, sampler):
        p = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
        p.set_editor_property("parameter_name", name)
        p.set_editor_property("sampler_type", sampler)
        return p

    def scalar(name, value, x, y):
        s = mel.create_material_expression(m, unreal.MaterialExpressionScalarParameter, x, y)
        s.set_editor_property("parameter_name", name)
        s.set_editor_property("default_value", value)
        return s

    bc = tex_param("BaseColorTex", -700, -300, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    tint = mel.create_material_expression(m, unreal.MaterialExpressionVectorParameter, -700, -120)
    tint.set_editor_property("parameter_name", "Tint")
    tint.set_editor_property("default_value", unreal.LinearColor(1.0, 1.0, 1.0, 1.0))
    mul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -380, -240)
    mel.connect_material_expressions(bc, "RGB", mul, "A")
    mel.connect_material_expressions(tint, "", mul, "B")
    mel.connect_material_property(mul, "", unreal.MaterialProperty.MP_BASE_COLOR)
    orm = tex_param("ORMTex", -700, 80, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    mel.connect_material_property(orm, "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    rs = scalar("RoughnessScale", 1.0, -700, 300)
    rmul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -380, 160)
    mel.connect_material_expressions(orm, "G", rmul, "A")
    mel.connect_material_expressions(rs, "", rmul, "B")
    mel.connect_material_property(rmul, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(orm, "B", unreal.MaterialProperty.MP_METALLIC)
    n = tex_param("NormalTex", -700, 420, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mel.connect_material_property(n, "", unreal.MaterialProperty.MP_NORMAL)
    spec = scalar("Specular", 0.5, -380, 360)
    mel.connect_material_property(spec, "", unreal.MaterialProperty.MP_SPECULAR)
    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    return m


def import_creature(base, parent):
    src_dir = f"{SRC}/{base}"
    dest = f"{FAUNA}/{base}"
    rig = json.load(open(f"{src_dir}/rig.json", encoding="utf-8"))
    tex = {k: import_tex(src_dir, dest, base, k) for k in ("BC", "N", "ORM")}
    mi_path = f"{dest}/MI_{base}"
    mi = eal.load_asset(mi_path) if eal.does_asset_exist(mi_path) else \
        atools.create_asset(f"MI_{base}", dest, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, parent)
    mel.set_material_instance_texture_parameter_value(mi, "BaseColorTex", tex["BC"])
    mel.set_material_instance_texture_parameter_value(mi, "NormalTex", tex["N"])
    mel.set_material_instance_texture_parameter_value(mi, "ORMTex", tex["ORM"])
    mel.update_material_instance(mi)
    eal.save_asset(mi_path, only_if_is_dirty=False)

    sk = run_task(f"{src_dir}/SK_{base}.fbx", dest, f"SK_{base}", sk_options())
    assert sk, base
    mats = sk.get_editor_property("materials")
    for i, sm in enumerate(mats):
        sm.set_editor_property("material_interface", mi)
        mats[i] = sm
    sk.set_editor_property("materials", mats)
    eal.save_asset(sk.get_path_name(), only_if_is_dirty=False)
    skel = sk.get_editor_property("skeleton")
    log(f"{base}: SK bones={len(rig.get('bones', []))} bounds={sk.get_bounds().box_extent}")
    for clip, info in rig["clips"].items():
        import_clip(src_dir, dest, base, clip, skel, info)
    sub = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)
    ok = sub.regenerate_lod(sk, 4, True, True)
    log(f"{base}: LOD regen={ok}")
    save_folder(dest, sk)
    log(f"{base}: saved {[str(p) for p in eal.list_assets(dest, recursive=False)]}")


import_fish()
parent = creature_material()
for c in CREATURES:
    import_creature(c, parent)
log("DONE")
