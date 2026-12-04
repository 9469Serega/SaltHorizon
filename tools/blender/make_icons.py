# Render inventory/build icons from the exported .glb models (headless Blender).
# python3 tools/blender/make_icons.py
import bpy, os, sys, math
from mathutils import Vector
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
MODELS = os.path.join(ROOT, "assets", "models")
OUT = os.path.join(ROOT, "assets", "icons")
os.makedirs(OUT, exist_ok=True)
ITEMS = {
    "wood": "plank", "leaves": "leaves", "plastic": "bottle", "scrap": "scrap", "stone": "stone_item",
    "rope": "rope_coil", "nails": "nails", "cloth": "cloth_fold", "hide": "hide", "coconut": "coconut",
    "berries": "berries", "raw_fish": "fish", "cooked_fish": "fish_cooked", "raw_meat": "meat_raw",
    "cooked_meat": "meat_cooked", "raw_shark": "shark_raw", "cooked_shark": "shark_cooked", "cup": "cup",
    "cup_salt": "cup_salt", "cup_fresh": "cup_fresh", "bandage": "bandage", "seeds": "seeds", "hook": "hook",
    "hammer": "hammer", "axe": "axe", "spear": "spear", "rod": "rod", "ingot": "ingot",
    "axe_metal": "axe_metal", "spear_metal": "spear_metal", "pickaxe": "pickaxe", "iron_ore": "ore", "map": "map",
    "coconut_open": "coconut", "stick": "stick", "vine": "vine", "knife": "knife", "crab_meat": "crab", "cooked_crab": "crab",
    "pearl": "pearl", "oyster": "oyster", "sea_cucumber": "sea_cucumber", "cooked_cucumber": "sea_cucumber",
    "air_tank": "air_tank", "flippers": "flippers", "dive_lamp": "dive_lamp", "turtle_shell": "turtle_shell", "obsidian": "obsidian", "clay": "clay_item", "bow": "bow", "arrow": "arrow", "dried_meat": "jerky", "dried_fish": "jerky", "fish_soup": "soup_bowl", "meat_stew": "soup_bowl", "herbal_tea": "herbs", "spear_obsidian": "spear_obsidian", "axe_obsidian": "axe_obsidian",
    "canoe": "canoe", "paddle": "paddle",   # M18
    "spyglass": "spyglass",                  # M19
    "milk": "milk", "salt": "salt", "tropical_stew": "tropical_stew", "coco_milk": "coco_milk",
    "salted_fish": "salted_food", "salted_meat": "salted_food", "spoiled_food": "spoiled_food",   # M22
    "kelp_leaf": "kelp_leaf", "kelp_salad": "kelp_salad",                                          # M23
    "paint_brush": "paint_brush",                                                                  # M24
}
PIECES = ["foundation", "floor", "roof", "wall", "wall_window", "wall_door", "railing", "stairs", "sail", "helm",
          "anchor", "campfire", "chest", "bed", "crop_plot", "smelter", "desalinator", "net", "research_table", "motor", "rain_catcher", "door", "torch", "lantern", "stone_floor", "stone_wall", "stone_wall_window", "stone_wall_door", "clay_pot", "drying_rack", "plank_hull", "hull_bow", "hull_stern", "outrigger", "big_sail",
          "wood_table", "wood_chair", "storage_shelf", "canopy", "wall_lamp", "boat_dock", "shark_net"]
PIECE_MODEL = {"door": "door_panel"}
only = set(sys.argv[1:])

def render(model, out, size=128):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(MODELS, model + ".glb"))
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
    ctr = (mn + mx) / 2; rad = (mx - mn).length / 2
    sc = bpy.context.scene
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
    cam.data.type = "ORTHO"; cam.data.ortho_scale = rad * 2.05
    d = Vector((1.0, -1.15, 0.9)).normalized()
    cam.location = ctr + d * rad * 4
    cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.data.clip_end = rad * 10
    sc.camera = cam
    for rot, e in (((0.8, 0.1, 0.7), 3.2), ((1.2, 0.0, -2.2), 1.2)):
        L = bpy.data.objects.new("l", bpy.data.lights.new("l", "SUN")); sc.collection.objects.link(L)
        L.rotation_euler = rot; L.data.energy = e
    sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.6, 0.65, 0.7, 1)
    sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.8
    sc.render.engine = "CYCLES"; sc.cycles.samples = 24; sc.cycles.device = "CPU"
    sc.render.film_transparent = True
    sc.render.resolution_x = size; sc.render.resolution_y = size
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"
    sc.render.filepath = out
    bpy.ops.render.render(write_still=True)

for item, model in ITEMS.items():
    if only and item not in only: continue
    render(model, os.path.join(OUT, item + ".png"))
for p in PIECES:
    if only and p not in only: continue
    render(PIECE_MODEL.get(p, p), os.path.join(OUT, "piece_" + p + ".png"))
