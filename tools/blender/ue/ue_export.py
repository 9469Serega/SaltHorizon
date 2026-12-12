"""Salt Horizon: Blender -> Unreal Engine 5 asset exporter (rules: Docs/ASSET_PIPELINE.md).

Takes the mesh objects of the current scene (any number of materials, procedural or image
textured, Principled BSDF), joins them, bakes everything into ONE 2K texture set on a fresh
UV atlas and writes SourceArt/Models/<Category>/<Name>/:

    SM_<Name>.fbx      mesh + UCX_ collision, metres in Blender -> centimetres in Unreal
    T_<Name>_BC.png    base colour (sRGB, alpha = opacity mask when alpha=True)
    T_<Name>_N.png     tangent-space normal map, DirectX convention (green = -Y)
    T_<Name>_ORM.png   R = ambient occlusion, G = roughness, B = metallic (linear)
    preview.png        three Cycles views
    asset.json         metadata for the importer

Orientation: Unreal forward = Blender +X, up = +Z. Origin = bottom centre unless given.

Library use (inside bpy):   from ue_export import export_asset
Command line (convert an old Godot .glb):
    python tools/blender/ue/ue_export.py convert <model.glb> <Category> <Name> [options]
    options: --tex 2048  --alpha  --no-nanite  --foliage  --collision hull|none|bands:<mat>:<n>
             --yaw <deg> (extra rotation around Z; Godot models face +Y, so -90 is the default)
             --out SourceArt/Models  --notes "..."
"""
import argparse
import json
import math
import os
import sys

import bpy  # noqa: E402 (bpy must be imported before bmesh/mathutils)
import bmesh
import numpy as np
from mathutils import Matrix, Vector

# ------------------------------------------------------------------ scene helpers


def mesh_objects():
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def _select_only(objs, active=None):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or objs[0]


def join_meshes(objs, name):
    """Apply modifiers and transforms, join into one object called `name`."""
    for o in objs:
        _select_only([o])
        for md in list(o.modifiers):
            bpy.ops.object.modifier_apply(modifier=md.name)
    # Keep each object's own first UV map name consistent before joining.
    for o in objs:
        if not o.data.uv_layers:
            o.data.uv_layers.new(name="UVMap")
        o.data.uv_layers[0].name = "UVMap"
    _select_only(objs)
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = name
    o.data.name = name
    o.parent = None
    _select_only([o])
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return o


def bounds(o):
    co = np.empty(len(o.data.vertices) * 3, np.float32)
    o.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    return co.min(0), co.max(0)


def put_origin_bottom_centre(o):
    mn, mx = bounds(o)
    off = Vector(((mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, mn[2]))
    o.data.transform(Matrix.Translation(-off))
    o.location = (0, 0, 0)


# ------------------------------------------------------------------ baking


def _principled(mat):
    if not mat or not mat.use_nodes:
        return None
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    return None


def _source_input(nt, sock):
    """(linked output socket or None, default value)."""
    if sock.is_linked:
        return sock.links[0].from_socket, None
    return None, sock.default_value


def _pin_source_uvs(o):
    """Image textures without an explicit vector input would follow the ACTIVE uv map, which
    becomes the bake atlas. Pin them to the model's own UV map first."""
    for slot in o.material_slots:
        m = slot.material
        if not m or not m.use_nodes:
            continue
        nt = m.node_tree
        for n in list(nt.nodes):
            if n.type == "TEX_IMAGE" and not n.inputs["Vector"].is_linked:
                uv = nt.nodes.new("ShaderNodeUVMap")
                uv.uv_map = "UVMap"
                nt.links.new(uv.outputs["UV"], n.inputs["Vector"])


def _make_atlas_uv(o, margin):
    me = o.data
    bake_uv = me.uv_layers.new(name="BakeUV")
    me.uv_layers.active = bake_uv
    _select_only([o])
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=margin, area_weight=0.0)
    bpy.ops.object.mode_set(mode="OBJECT")
    return bake_uv


def _new_image(name, size, alpha=False, noncolor=False):
    img = bpy.data.images.new(name, size, size, alpha=alpha, float_buffer=False)
    img.colorspace_settings.name = "Non-Color" if noncolor else "sRGB"
    img.generated_color = (0, 0, 0, 1)
    return img


class _BakeRig:
    """Adds, per material, an emission shader that can be fed from one Principled input,
    plus an active target image node. Restores the material on cleanup."""

    def __init__(self, o):
        self.o = o
        self.mats = []
        for slot in o.material_slots:
            m = slot.material
            if m and m.use_nodes and m not in [x[0] for x in self.mats]:
                nt = m.node_tree
                out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
                if out is None:
                    out = nt.nodes.new("ShaderNodeOutputMaterial")
                orig = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].is_linked else None
                em = nt.nodes.new("ShaderNodeEmission")
                tgt = nt.nodes.new("ShaderNodeTexImage")
                tgt.interpolation = "Closest"
                self.mats.append((m, out, orig, em, tgt))

    def target(self, img):
        for m, out, orig, em, tgt in self.mats:
            tgt.image = img
            m.node_tree.nodes.active = tgt

    def emit_from(self, input_name, fallback):
        """Route a Principled input (colour or float) into the emission shader."""
        for m, out, orig, em, tgt in self.mats:
            nt = m.node_tree
            bs = _principled(m)
            for l in list(em.inputs["Color"].links):
                nt.links.remove(l)
            src, val = (None, fallback)
            if bs is not None:
                src, val = _source_input(nt, bs.inputs[input_name])
            if src is not None:
                nt.links.new(src, em.inputs["Color"])
            else:
                v = val if val is not None else fallback
                if isinstance(v, float) or isinstance(v, int):
                    v = (v, v, v, 1.0)
                em.inputs["Color"].default_value = tuple(v)[:3] + (1.0,)
            em.inputs["Strength"].default_value = 1.0
            nt.links.new(em.outputs[0], out.inputs["Surface"])

    def emit_const(self, v):
        """Constant emission on every material (coverage mask)."""
        for m, out, orig, em, tgt in self.mats:
            nt = m.node_tree
            for l in list(em.inputs["Color"].links):
                nt.links.remove(l)
            em.inputs["Color"].default_value = (v, v, v, 1.0)
            em.inputs["Strength"].default_value = 1.0
            nt.links.new(em.outputs[0], out.inputs["Surface"])

    def surface(self):
        for m, out, orig, em, tgt in self.mats:
            if orig is not None:
                m.node_tree.links.new(orig, out.inputs["Surface"])

    def cleanup(self):
        self.surface()
        for m, out, orig, em, tgt in self.mats:
            m.node_tree.nodes.remove(em)
            m.node_tree.nodes.remove(tgt)


def fill_empty(px, mask):
    """Push-pull fill: every texel outside the UV islands (mask == 0) gets the colour of the
    nearest islands, so mipmaps and filtering never pull in black. px (H, W, C), mask (H, W)."""
    h, w, ch = px.shape
    m = (mask > 0.5).astype(np.float32)
    levels = [(px * m[..., None], m)]
    while levels[-1][1].shape[0] > 1 and levels[-1][1].shape[1] > 1:
        c, wt = levels[-1]
        hh, ww = wt.shape[0] // 2, wt.shape[1] // 2
        c2 = c[:hh * 2, :ww * 2].reshape(hh, 2, ww, 2, ch).sum((1, 3))
        w2 = wt[:hh * 2, :ww * 2].reshape(hh, 2, ww, 2).sum((1, 3))
        levels.append((c2, w2))
    c, wt = levels[-1]
    col = c / np.maximum(wt, 1e-8)[..., None]
    for c, wt in reversed(levels[:-1]):
        up = np.repeat(np.repeat(col, 2, 0), 2, 1)[:wt.shape[0], :wt.shape[1]]
        own = c / np.maximum(wt, 1e-8)[..., None]
        col = np.where(wt[..., None] > 0, own, up)
    out = px.copy()
    out[m < 0.5] = col[m < 0.5]
    return out


def _pixels(img):
    s = img.size[0]
    return np.array(img.pixels[:], np.float32).reshape(s, s, 4)


def bake_atlas(o, name, size=2048, alpha=False, margin_px=16, ao_samples=32, ao_distance=0.25, uv="smart"):
    """Bake o's materials into BC / N / ORM images on a new atlas UV. Returns dict of images."""
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.render.bake.margin = margin_px
    sc.render.bake.margin_type = "EXTEND"
    sc.render.bake.use_selected_to_active = False
    _pin_source_uvs(o)
    if uv == "keep" and o.data.uv_layers.get("UVMap"):
        # The builder already unwrapped the model well (e.g. a rock unwrapped before displacement).
        o.data.uv_layers.active = o.data.uv_layers["UVMap"]
        o.data.uv_layers.active = o.data.uv_layers.new(name="BakeUV", do_init=True)
    else:
        _make_atlas_uv(o, margin=margin_px / size * 1.5)
    _select_only([o])
    rig = _BakeRig(o)
    imgs = {}

    def bake(img, kind, samples=1, **kw):
        sc.cycles.samples = samples
        rig.target(img)
        bpy.ops.object.bake(type=kind, margin=margin_px, use_clear=True, **kw)

    # Coverage of the UV islands (no margin) for the final fill.
    cover = _new_image(f"{name}_cover", size, noncolor=True)
    rig.emit_const(1.0)
    sc.cycles.samples = 1
    rig.target(cover)
    bpy.ops.object.bake(type="EMIT", margin=0, use_clear=True)
    mask = _pixels(cover)[..., 0]
    bpy.data.images.remove(cover)

    imgs["bc"] = _new_image(f"T_{name}_BC", size, alpha=alpha)
    if alpha:
        imgs["bc"].alpha_mode = "CHANNEL_PACKED"
    rig.emit_from("Base Color", (0.5, 0.5, 0.5, 1.0))
    bake(imgs["bc"], "EMIT")
    if alpha:
        a_img = _new_image(f"{name}_alpha", size, noncolor=True)
        rig.emit_from("Alpha", 1.0)
        bake(a_img, "EMIT")
        px = np.array(imgs["bc"].pixels[:], np.float32).reshape(-1, 4)
        px[:, 3] = np.array(a_img.pixels[:], np.float32).reshape(-1, 4)[:, 0]
        imgs["bc"].pixels.foreach_set(px.ravel())
        bpy.data.images.remove(a_img)

    rough = _new_image(f"{name}_rough", size, noncolor=True)
    rig.emit_from("Roughness", 0.8)
    bake(rough, "EMIT")
    metal = _new_image(f"{name}_metal", size, noncolor=True)
    rig.emit_from("Metallic", 0.0)
    bake(metal, "EMIT")

    rig.surface()
    ao = _new_image(f"{name}_ao", size, noncolor=True)
    sc.world = sc.world or bpy.data.worlds.new("bake_world")
    sc.world.light_settings.distance = ao_distance
    bake(ao, "AO", samples=ao_samples)
    imgs["n"] = _new_image(f"T_{name}_N", size, noncolor=True)
    imgs["n"].generated_color = (0.5, 0.5, 1.0, 1.0)
    # DirectX normal map: green channel points down (-Y).
    bake(imgs["n"], "NORMAL", normal_space="TANGENT", normal_r="POS_X", normal_g="NEG_Y", normal_b="POS_Z")
    rig.cleanup()

    orm = np.zeros((size * size, 4), np.float32)
    orm[:, 0] = np.array(ao.pixels[:], np.float32).reshape(-1, 4)[:, 0]
    orm[:, 1] = np.array(rough.pixels[:], np.float32).reshape(-1, 4)[:, 0]
    orm[:, 2] = np.array(metal.pixels[:], np.float32).reshape(-1, 4)[:, 0]
    orm[:, 3] = 1.0
    imgs["orm"] = _new_image(f"T_{name}_ORM", size, noncolor=True)
    imgs["orm"].pixels.foreach_set(fill_empty(orm.reshape(size, size, 4), mask).ravel())
    for i in (ao, rough, metal):
        bpy.data.images.remove(i)
    for key in ("bc", "n"):
        imgs[key].pixels.foreach_set(fill_empty(_pixels(imgs[key]), mask).ravel())

    # Only the atlas UV survives, as channel 0 named UVMap.
    me = o.data
    for uv in [u for u in me.uv_layers if u.name != "BakeUV"]:
        me.uv_layers.remove(uv)
    me.uv_layers["BakeUV"].name = "UVMap"
    return imgs


def final_material(o, name, imgs, alpha=False, two_sided=False, slots=None):
    m = bpy.data.materials.new(f"MI_{name}" + (f"_{slots[0]}" if slots else ""))
    m.use_nodes = True
    nt = m.node_tree
    bs = _principled(m)
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = imgs["bc"]
    nt.links.new(t.outputs["Color"], bs.inputs["Base Color"])
    if alpha:
        nt.links.new(t.outputs["Alpha"], bs.inputs["Alpha"])
    tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = imgs["n"]
    # Preview in Blender expects OpenGL normals: flip green back for display only.
    sep = nt.nodes.new("ShaderNodeSeparateColor"); comb = nt.nodes.new("ShaderNodeCombineColor")
    inv = nt.nodes.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
    nt.links.new(tn.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Red"], comb.inputs["Red"])
    nt.links.new(sep.outputs["Green"], inv.inputs[1]); nt.links.new(inv.outputs[0], comb.inputs["Green"])
    nt.links.new(sep.outputs["Blue"], comb.inputs["Blue"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(comb.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bs.inputs["Normal"])
    to = nt.nodes.new("ShaderNodeTexImage"); to.image = imgs["orm"]
    so = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(to.outputs["Color"], so.inputs["Color"])
    nt.links.new(so.outputs["Green"], bs.inputs["Roughness"])
    nt.links.new(so.outputs["Blue"], bs.inputs["Metallic"])
    m.use_backface_culling = not two_sided
    o.data.materials.clear()
    o.data.materials.append(m)
    for extra in (slots or [])[1:]:
        c = m.copy()
        c.name = f"MI_{name}_{extra}"
        o.data.materials.append(c)
    return m


# ------------------------------------------------------------------ collision


def _hull_object(points, name):
    bm = bmesh.new()
    for p in points:
        bm.verts.new(p)
    if len(bm.verts) < 4:
        bm.free()
        return None
    bmesh.ops.convex_hull(bm, input=bm.verts)
    # Unreal limits convex hulls; simplify dense hulls by vertex welding.
    if len(bm.verts) > 64:
        dims = max((Vector(v.co) for v in bm.verts), key=lambda v: v.length).length
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dims * 0.08)
        bmesh.ops.convex_hull(bm, input=bm.verts)
        for f in [f for f in bm.faces if not f.is_valid]:
            pass
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.display_type = "WIRE"
    return ob


def make_collision(o, mode, sm_name):
    """mode: 'none', 'hull' (one convex hull), 'bands:<material substring>:<n>' (hulls of the faces
    whose ORIGINAL material name contains the substring, split into n height bands; e.g. palm trunks)."""
    if mode == "none":
        return []
    me = o.data
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    if mode == "hull":
        h = _hull_object([tuple(p) for p in co], f"UCX_{sm_name}_00")
        return [h] if h else []
    if mode.startswith("bands:"):
        _, sub, n = mode.split(":")
        n = int(n)
        idx = set()
        names = [s.material.name.lower() if s.material else "" for s in o.material_slots]
        for p in me.polygons:
            if sub.lower() in names[p.material_index]:
                idx.update(p.vertices)
        pts = co[sorted(idx)]
        if len(pts) == 0:
            raise RuntimeError(f"collision: no faces with material containing '{sub}' (have {names})")
        z0, z1 = pts[:, 2].min(), pts[:, 2].max()
        out = []
        for b in range(n):
            lo = z0 + (z1 - z0) * b / n - 1e-4
            hi = z0 + (z1 - z0) * (b + 1) / n + (z1 - z0) * 0.02
            sel = pts[(pts[:, 2] >= lo) & (pts[:, 2] <= hi)]
            h = _hull_object([tuple(p) for p in sel], f"UCX_{sm_name}_{b:02d}")
            if h:
                out.append(h)
        return out
    if mode.startswith("boxes:"):
        # explicit boxes in metres: "x0,y0,z0,x1,y1,z1;..." (e.g. a wall with a doorway)
        out = []
        for b, spec in enumerate(mode[6:].split(";")):
            x0, y0, z0, x1, y1, z1 = map(float, spec.split(","))
            pts = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
            h = _hull_object(pts, f"UCX_{sm_name}_{b:02d}")
            if h:
                out.append(h)
        return out
    raise ValueError(mode)


# ------------------------------------------------------------------ output


def render_preview(o, path, res=512, style="studio"):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 48
    sc.cycles.device = "CPU"
    sc.render.resolution_x = res
    sc.render.resolution_y = res
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    w = bpy.data.worlds.new("preview_world")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    lights = []
    if style == "underwater":
        bg.inputs[0].default_value = (0.10, 0.45, 0.55, 1)
        bg.inputs[1].default_value = 1.0
    else:
        bg.inputs[0].default_value = (0.42, 0.50, 0.58, 1)
        bg.inputs[1].default_value = 0.35
    sc.world = w
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass

    def add_light(kind, energy, rot, size=None, colour=(1, 1, 1)):
        ld = bpy.data.lights.new(kind + str(len(lights)), kind)
        ld.energy = energy
        ld.color = colour
        if kind == "SUN":
            ld.angle = math.radians(size or 2)
        ob = bpy.data.objects.new(ld.name, ld)
        sc.collection.objects.link(ob)
        ob.rotation_euler = rot
        lights.append(ob)
        return ob

    if style == "underwater":
        add_light("SUN", 5.0, (math.radians(30), 0, math.radians(30)), 5, (0.95, 1.0, 1.0))      # sun through the surface
        add_light("SUN", 1.4, (math.radians(75), 0, math.radians(210)), 30, (0.55, 0.85, 0.95))  # water scatter fill
        add_light("SUN", 1.8, (math.radians(150), 0, math.radians(150)), 20, (0.85, 0.95, 0.9))  # bounce from the sand
    else:
        add_light("SUN", 3.6, (math.radians(48), 0, math.radians(35)), 2, (1.0, 0.96, 0.9))     # key
        add_light("SUN", 0.9, (math.radians(70), 0, math.radians(215)), 25, (0.75, 0.85, 1.0))  # fill
        add_light("SUN", 2.2, (math.radians(105), 0, math.radians(160)), 4, (1.0, 1.0, 1.0))   # rim
    sun = lights[0]
    mn, mx = bounds(o)
    ctr = Vector(((mn + mx) / 2).tolist())
    size = float(np.linalg.norm(mx - mn))
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    cam.data.lens = 50
    cam.data.clip_start = max(0.001, size * 0.005)
    sc.camera = cam
    tiles = []
    # three overall views + one close-up (top part of tall assets, centre of the rest)
    hi = Vector((float(ctr.x), float(ctr.y), float(mx[2] - (mx[2] - mn[2]) * 0.15))) if (mx[2] - mn[2]) > 1.5 * max(mx[0] - mn[0], mx[1] - mn[1]) * 0.5 and (mx[2] - mn[2]) > 3 else ctr
    for d, dist, tgt in (((1.0, -1.0, 0.45), 1.55, ctr), ((-1.0, -0.4, 0.25), 1.55, ctr), ((0.25, 1.0, 1.0), 1.55, ctr), ((0.8, -1.0, -0.15), 0.42, hi)):
        cam.location = tgt + Vector(d).normalized() * size * dist
        cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = path + ".tmp.png"
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(sc.render.filepath)
        tiles.append(np.array(im.pixels[:], np.float32).reshape(res, res, 4))
        bpy.data.images.remove(im)
        os.remove(sc.render.filepath)
    strip = np.concatenate(tiles, axis=1)
    out = bpy.data.images.new("preview", res * len(tiles), res, alpha=False)
    out.pixels.foreach_set(strip.ravel())
    out.filepath_raw = path
    out.file_format = "PNG"
    out.save()
    for ob in lights + [cam]:
        bpy.data.objects.remove(ob)


def _save_png(img, path):
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()


def export_fbx(objs, path):
    _select_only(objs)
    bpy.ops.export_scene.fbx(
        filepath=path, use_selection=True, object_types={"MESH"},
        global_scale=1.0, apply_unit_scale=True, apply_scale_options="FBX_SCALE_NONE",
        axis_forward="-Z", axis_up="Y", bake_space_transform=False,
        mesh_smooth_type="FACE", use_mesh_modifiers=True, use_tspace=True,
        add_leaf_bones=False, path_mode="STRIP", embed_textures=False, use_custom_props=False)


def check_fbx(path, expect_size_m):
    """Re-import the FBX in a clean scene and compare its size with the source (cm drift check)."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path)
    new = [o for o in bpy.data.objects if o not in before and o.type == "MESH" and not o.name.startswith("UCX_")]
    mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
    for o in new:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
    got = mx - mn
    for o in [o for o in bpy.data.objects if o not in before]:
        bpy.data.objects.remove(o)
    ok = all(abs(a - b) < 0.01 * max(1.0, b) for a, b in zip(sorted(got), sorted(expect_size_m)))
    return ok, tuple(round(x, 3) for x in got)


def export_asset(name, category, out_root="SourceArt/Models", tex=2048, alpha=False, two_sided=False,
                 nanite=True, foliage=False, collision="hull", origin="bottom", material="M_Prop",
                 sockets=None, notes="", source="", objs=None, uv="smart", ao_distance=0.25, preview_style="studio", slots=None, post_bake=None):
    """Bake + export the scene's mesh objects (or `objs`) as one Unreal static mesh.
    post_bake(o): optional hook after the atlas material is set (e.g. add a tiling slot, T73 palm trunks)."""
    objs = objs or mesh_objects()
    sm = f"SM_{name}"
    o = join_meshes(objs, sm)
    if origin == "bottom":
        put_origin_bottom_centre(o)
    elif origin == "centre":
        mn, mx = bounds(o)
        o.data.transform(Matrix.Translation(-Vector(((mn + mx) / 2).tolist())))
        o.location = (0, 0, 0)
    ucx = make_collision(o, collision, sm)
    for h in ucx:
        h.hide_render = True  # hulls must not occlude the AO bake
    imgs = bake_atlas(o, name, size=tex, alpha=alpha, uv=uv, ao_distance=ao_distance)
    final_material(o, name, imgs, alpha=alpha, two_sided=two_sided, slots=slots)
    if post_bake is not None:
        post_bake(o)
    d = os.path.join(out_root, category, name)
    os.makedirs(d, exist_ok=True)
    _save_png(imgs["bc"], os.path.join(d, f"T_{name}_BC.png"))
    _save_png(imgs["n"], os.path.join(d, f"T_{name}_N.png"))
    _save_png(imgs["orm"], os.path.join(d, f"T_{name}_ORM.png"))
    fbx = os.path.join(d, f"{sm}.fbx")
    export_fbx([o] + ucx, fbx)
    mn, mx = bounds(o)
    size = (mx - mn).tolist()
    ok, got = check_fbx(fbx, size)
    if not ok:
        raise RuntimeError(f"{fbx}: size after re-import {got} != {size}")
    render_preview(o, os.path.join(d, "preview.png"), style=preview_style)
    tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
    meta = {
        "name": name, "type": "static", "category": category,
        "size_cm": [round(v * 100, 1) for v in size],
        "triangles": tris, "nanite": nanite, "foliage": foliage,
        "two_sided": two_sided, "alpha_mask": alpha,
        "collision": "UCX x%d" % len(ucx) if ucx else "none",
        "material": material, "texture_size": tex, "material_slots": slots or [material],
        "textures": {"BC": f"T_{name}_BC.png (sRGB)", "N": f"T_{name}_N.png (Normalmap, DirectX)",
                     "ORM": f"T_{name}_ORM.png (Masks, no sRGB)"},
        "sockets": sockets or [], "source": source, "notes": notes,
    }
    with open(os.path.join(d, "asset.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"UE ASSET {category}/{name}: {tris} tris, {meta['size_cm']} cm, {len(ucx)} UCX -> {d}")
    return meta


# ------------------------------------------------------------------ CLI


def _convert(a):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a.glb)
    objs = mesh_objects()
    for ob in list(bpy.context.scene.objects):
        if ob.type != "MESH":
            # keep transforms of parents baked into children
            pass
    _select_only(objs)
    for ob in objs:
        mw = ob.matrix_world.copy()
        ob.parent = None
        ob.matrix_world = mw
    for ob in [x for x in bpy.context.scene.objects if x.type != "MESH"]:
        bpy.data.objects.remove(ob)
    if a.keep:
        # modular kits: keep only the pieces whose names start with one of the prefixes
        prefixes = tuple(p.strip() for p in a.keep.split(",") if p.strip())
        for ob in [x for x in objs if not x.name.startswith(prefixes)]:
            bpy.data.objects.remove(ob)
        objs = [x for x in bpy.context.scene.objects if x.type == "MESH"]
        if not objs:
            raise SystemExit(f"--keep {a.keep}: no mesh left")
    rot = Matrix.Rotation(math.radians(a.yaw), 4, "Z") @ Matrix.Scale(a.scale, 4)
    for ob in objs:
        ob.matrix_world = rot @ ob.matrix_world
    export_asset(a.name, a.category, out_root=a.out, tex=a.tex, alpha=a.alpha, two_sided=a.alpha or a.two_sided,
                 nanite=not a.no_nanite, foliage=a.foliage, collision=a.collision, origin=a.origin,
                 material="M_Foliage" if a.foliage else "M_Prop", notes=a.notes,
                 source=a.source or f"Godot asset {os.path.basename(a.glb)} (branch godot), rebaked")


def main(argv):
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("convert")
    c.add_argument("glb"); c.add_argument("category"); c.add_argument("name")
    c.add_argument("--tex", type=int, default=2048)
    c.add_argument("--alpha", action="store_true")
    c.add_argument("--two-sided", action="store_true")
    c.add_argument("--no-nanite", action="store_true")
    c.add_argument("--foliage", action="store_true")
    c.add_argument("--collision", default="hull")
    c.add_argument("--yaw", type=float, default=-90.0)
    c.add_argument("--out", default="SourceArt/Models")
    c.add_argument("--notes", default="")
    c.add_argument("--source", default="")
    c.add_argument("--origin", default="bottom")
    c.add_argument("--scale", type=float, default=1.0)
    c.add_argument("--keep", default="")
    a = p.parse_args(argv)
    if a.cmd == "convert":
        _convert(a)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
