"""Render a model from 3 angles into one sheet: <outdir>/<name>_views.png
usage: python3 tools/blender/preview_views.py <models_dir> <outdir> name [name...]
Note: glTF is +Y up; imported back into Blender the model's forward (+Y in the builder) is +Y again."""
import bpy, sys, os, math
from mathutils import Vector
import numpy as np
src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
VIEWS = [Vector((1.0, 1.3, 0.7)), Vector((1.6, 0.0, 0.35)), Vector((-1.0, -1.3, 0.8))]
S = 384
for n in sys.argv[3:]:
    tiles = []
    for vi, vdir in enumerate(VIEWS):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=os.path.join(src, n + ".glb"))
        objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
        mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
        for o in objs:
            for c in o.bound_box:
                w = o.matrix_world @ Vector(c)
                mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
        ctr = (mn + mx) / 2; size = (mx - mn).length
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); bpy.context.collection.objects.link(cam)
        cam.location = ctr + vdir.normalized() * size * 1.25
        cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
        cam.data.clip_start = size * 0.01
        bpy.context.scene.camera = cam
        sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); bpy.context.collection.objects.link(sun)
        sun.rotation_euler = (0.75, 0.15, 0.9); sun.data.energy = 3.5
        sc = bpy.context.scene
        sc.render.engine = "CYCLES"; sc.cycles.samples = 24; sc.cycles.device = "CPU"
        sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True
        sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.65, 0.75, 1)
        sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.8
        sc.render.resolution_x = S; sc.render.resolution_y = S
        p = os.path.join(out, "_tmp_%d.png" % vi)
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(p)
        a = np.array(img.pixels[:], dtype=np.float32).reshape(S, S, 4)[::-1]
        tiles.append(a)
    sheet = np.concatenate(tiles, axis=1)
    im = bpy.data.images.new(n + "_views", sheet.shape[1], sheet.shape[0], alpha=True)
    im.pixels.foreach_set(sheet[::-1].ravel())
    im.filepath_raw = os.path.join(out, n + "_views.png"); im.file_format = "PNG"; im.save()
    print("sheet", im.filepath_raw)
