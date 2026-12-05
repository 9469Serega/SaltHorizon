"""T66: import the skeletal fish (SourceArt/Models/Fauna/Fish_*_A: SK_ + A_*_Swim/Idle/TurnL/TurnR),
assign the existing MI_Fish_*_A (Body) / MI_Fish_*_A_Fins (Fins) and set BodyMesh + SwimAnim + adult
SizeRange (rig.json) on the fish Blueprints."""
import json, unreal
eal = unreal.EditorAssetLibrary
at = unreal.AssetToolsHelpers.get_asset_tools()
SRC = "C:/SaltHorizon/SourceArt/Models/Fauna"
FISH = {"Snapper": "BP_Fish_Snapper", "Parrot": "BP_Fish_Parrot", "Mackerel": "BP_Fish_Mackerel", "Barracuda": "BP_Barracuda"}

m = unreal.load_asset("/Game/SaltHorizon/Materials/M_FishSwim")
if not m.get_editor_property("used_with_skeletal_mesh"):
    m.set_editor_property("used_with_skeletal_mesh", True)
    unreal.MaterialEditingLibrary.recompile_material(m)
    eal.save_asset(m.get_path_name())

def task(fbx, dest, name, opts):
    t = unreal.AssetImportTask()
    t.filename = fbx; t.destination_path = dest; t.destination_name = name
    t.replace_existing = True; t.automated = True; t.save = True; t.options = opts
    at.import_asset_tasks([t])
    return unreal.load_asset(f"{dest}/{name}")

for fish, bp_name in FISH.items():
    folder = f"Fish_{fish}_A"
    dest = f"/Game/SaltHorizon/Fauna/{folder}"
    rig = json.load(open(f"{SRC}/{folder}/rig.json", encoding="utf-8"))
    o = unreal.FbxImportUI()
    o.import_mesh = True; o.import_as_skeletal = True; o.import_animations = False
    o.import_materials = False; o.import_textures = False
    o.mesh_type_to_import = unreal.FBXImportType.FBXIT_SKELETAL_MESH
    o.skeletal_mesh_import_data.set_editor_property("import_morph_targets", False)
    o.skeletal_mesh_import_data.set_editor_property("convert_scene", True)
    sk = task(f"{SRC}/{folder}/SK_Fish_{fish}_A.fbx", dest, f"SK_Fish_{fish}_A", o)
    assert sk, fish
    skel = sk.get_editor_property("skeleton")
    # materials by slot name
    mats = sk.get_editor_property("materials")
    for i, sm in enumerate(mats):
        slot = str(sm.get_editor_property("material_slot_name"))
        mi = unreal.load_asset(f"{dest}/MI_Fish_{fish}_A" + ("_Fins" if "Fin" in slot else ""))
        sm.set_editor_property("material_interface", mi)
        mats[i] = sm
    sk.set_editor_property("materials", mats)
    eal.save_asset(sk.get_path_name())
    anims = {}
    for an in ("Swim", "Idle", "TurnL", "TurnR"):
        ao = unreal.FbxImportUI()
        ao.import_mesh = False; ao.import_as_skeletal = True; ao.import_animations = True
        ao.import_materials = False; ao.import_textures = False
        ao.mesh_type_to_import = unreal.FBXImportType.FBXIT_ANIMATION
        ao.skeleton = skel
        ao.anim_sequence_import_data.set_editor_property("convert_scene", True)
        a = task(f"{SRC}/{folder}/A_Fish_{fish}_A_{an}.fbx", dest, f"A_Fish_{fish}_A_{an}", ao)
        anims[an] = a
        unreal.log_warning("T66I: %s %s len=%s" % (fish, an, a.get_play_length() if a else None))
    b = sk.get_bounds()
    sm_static = unreal.load_asset(f"{dest}/SM_Fish_{fish}_A").get_bounding_box()
    unreal.log_warning("T66I: %s SK bounds origin=%s ext=%s | SM min=%s max=%s" % (fish, b.origin, b.box_extent, sm_static.min, sm_static.max))
    bp = unreal.load_asset(f"/Game/SaltHorizon/Blueprints/{bp_name}")
    cdo = unreal.get_default_object(bp.generated_class())
    cdo.set_editor_property("body_mesh", sk)
    cdo.set_editor_property("swim_anim", anims["Swim"])
    lo, hi = rig.get("adult_scale_range", [1.0, 1.0])
    cdo.set_editor_property("size_range", unreal.Vector2D(lo, hi))
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    unreal.log_warning("T66I: %s -> %s size=(%s,%s) saved=%s" % (bp_name, sk.get_name(), lo, hi, eal.save_asset(bp.get_path_name(), only_if_is_dirty=False)))
