"""Salt Horizon — shared pipeline for rigged creatures made from signed-distance models (T71: crab, turtle,
octopus; generalised from shark_real.py, T69).

A creature module provides
    sdf(P) -> distance (m) for points P (N, 3), part(P) -> integer part id per point (for UV charts and
    paint), maps(P, N, part) -> (height 0..1, colour (N, 3) linear, roughness), bones as
    {name: (head, tail, parent)} plus weight segments, and pose(clip, t, T) -> {bone: [(axis, deg), ...]}
and calls build_creature(spec). Output, like the shark:
    SK_<Name>.fbx (centimetres, no node scale: checked), A_<Name>_<Clip>.fbx, T_<Name>_BC/N/ORM.png, rig.json,
    preview.png (4 views) and preview_anim.png (6 frames per clip, two views).
"""
import json
import math
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402

from shark_real import (_emit_attr, _float_image, _geo_material, axis_in_bone, check_fbx_rig,  # noqa: E402,F401
                        export_anim, export_sk, mesh_obj, polygonise, to_scene_cm)

FPS = 30


def nrm(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


def smooth(e0, e1, x):
    t = np.clip((np.asarray(x, float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def capsule(P, a, b, ra, rb=None):
    """Tapered capsule (round cone approximation) from a (radius ra) to b (radius rb)."""
    rb = ra if rb is None else rb
    a, b = np.asarray(a, float), np.asarray(b, float)
    ab = b - a
    t = np.clip(((P - a) @ ab) / (ab @ ab), 0, 1)
    r = ra + (rb - ra) * t
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=-1) - r, t


def ellipsoid(P, c, r, R=None):
    """Approximate SDF of an ellipsoid with centre c, radii r, optional rotation R (columns = local axes)."""
    q = P - np.asarray(c, float)
    if R is not None:
        q = q @ np.asarray(R, float)
    r = np.asarray(r, float)
    k0 = np.linalg.norm(q / r, axis=-1)
    k1 = np.linalg.norm(q / (r * r), axis=-1)
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)


def rot(axis, ang):
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K


def hash3(c, seed, k):
    h = (c[..., 0].astype(np.int64) * 73856093) ^ (c[..., 1].astype(np.int64) * 19349663) ^ \
        (c[..., 2].astype(np.int64) * 83492791) ^ (seed * 2654435761 + k * 97531)
    h = (h ^ (h >> 13)) * 1274126177
    return ((h ^ (h >> 16)) & 0xFFFF).astype(np.float32) / 65535.0


def worley(P, cell, seed):
    """Distance to the nearest and second nearest feature point (cellular noise), in cells, plus the cell id."""
    g = P / cell
    c0 = np.floor(g).astype(np.int64)
    d1 = np.full(len(P), 9.0)
    d2 = np.full(len(P), 9.0)
    rid = np.zeros(len(P), np.float32)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                c = c0 + np.array([dx, dy, dz])
                f = c + np.stack([hash3(c, seed, 1), hash3(c, seed, 2), hash3(c, seed, 3)], -1)
                d = np.linalg.norm(g - f, axis=-1)
                closer = d < d1
                d2 = np.where(closer, d1, np.minimum(d2, d))
                rid = np.where(closer, hash3(c, seed, 4), rid)
                d1 = np.where(closer, d, d1)
    return d1, d2, rid


def vnoise(P, cell, seed):
    """Smooth value noise in -1..1."""
    g = P / cell
    c0 = np.floor(g).astype(np.int64)
    f = g - c0
    u = f * f * (3 - 2 * f)
    out = np.zeros(len(P))
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (u[:, 0] if dx else 1 - u[:, 0]) * (u[:, 1] if dy else 1 - u[:, 1]) * (u[:, 2] if dz else 1 - u[:, 2])
                out += w * hash3(c0 + np.array([dx, dy, dz]), seed, 0)
    return out * 2 - 1


def fbm(P, cell, seed, oct=3):
    out, amp, tot = np.zeros(len(P)), 1.0, 0.0
    for i in range(oct):
        out += amp * vnoise(P, cell / 2 ** i, seed + i)
        tot += amp
        amp *= 0.5
    return out / tot


# ---------------------------------------------------------------- UVs


def unwrap(o, part_fn, margin=0.003):
    """Seams where the part id of neighbouring faces differs (plus the given splits), angle-based unwrap, pack."""
    import bmesh
    me = o.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name="UVMap")
    C = np.array([p.center for p in me.polygons])
    reg = part_fn(C)
    bm = bmesh.new()
    bm.from_mesh(me)
    for e in bm.edges:
        fs = e.link_faces
        e.seam = bool(len(fs) == 2 and reg[fs[0].index] != reg[fs[1].index])
    bm.to_mesh(me)
    bm.free()
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.0)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="ANY", shape_method="CONCAVE", margin_method="FRACTION", margin=margin)
    bpy.ops.object.mode_set(mode="OBJECT")
    uv = np.zeros(len(me.loops) * 2, np.float32)
    me.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    area = 0.0
    for p in me.polygons:
        q = uv[p.loop_start:p.loop_start + p.loop_total]
        area += 0.5 * abs(np.dot(q[:, 0], np.roll(q[:, 1], 1)) - np.dot(q[:, 1], np.roll(q[:, 0], 1)))
    print("UV charts", len(np.unique(reg)), "cover", round(area * 100, 1), "%", flush=True)


# ---------------------------------------------------------------- bake


def sdf_ao(sdf, P, N, size, k=0.5):
    steps = np.array([0.01, 0.025, 0.05, 0.09]) * size
    occ = np.zeros(len(P))
    for i, hgt in enumerate(steps):
        d = sdf(P + N * hgt)
        occ += np.clip(hgt - d, 0, None) / hgt * 0.5 ** i
    return np.clip(1.0 - k * occ, 0.3, 1.0)


def bake_maps(spec, low, high, size, chunk=400000):
    """Position / normal / AO / tangent normal of the high surface onto the low UVs, then paint per texel."""
    from reef_real import set_scalar
    from ue_export import _new_image, _pixels, fill_empty
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 1
    sc.render.bake.margin = 0
    L = spec["size"]
    Vh = np.array([v.co for v in high.data.vertices])
    Nh = np.array([v.normal for v in high.data.vertices])
    set_scalar(high, sdf_ao(spec["sdf"], Vh, Nh, spec.get("ao_size", L * 0.25)), "AO")
    lo3, hi3 = Vh.min(0) - 0.05 * L, Vh.max(0) + 0.05 * L
    scale = 1.0 / float((hi3 - lo3).max())
    tm = bpy.data.materials.new("target")
    tm.use_nodes = True
    tn = tm.node_tree.nodes.new("ShaderNodeTexImage")
    tm.node_tree.nodes.active = tn
    low.data.materials.clear()
    low.data.materials.append(tm)
    ext, dist = spec.get("cage", (0.0035 * L, 0.009 * L))

    def run(img, kind, mat=None, **kw):
        tn.image = img
        if mat is not None:
            high.data.materials.clear()
            high.data.materials.append(mat)
        bpy.ops.object.select_all(action="DESELECT")
        high.select_set(True)
        low.select_set(True)
        bpy.context.view_layer.objects.active = low
        bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=ext, max_ray_distance=dist,
                            margin=0, use_clear=True, **kw)

    pos = _float_image("pos", size)
    run(pos, "EMIT", _geo_material("g_pos", "pos", lo3, scale))
    nor = _float_image("nor", size)
    run(nor, "EMIT", _geo_material("g_nor", "nor", lo3, scale))
    ao = _float_image("ao", size)
    run(ao, "EMIT", _emit_attr("hi_ao", "AO"))
    tsn = _float_image("tsn", size)
    run(tsn, "NORMAL", None, normal_space="TANGENT", normal_r="POS_X", normal_g="POS_Y", normal_b="POS_Z")
    Pimg = _pixels(pos)[..., :3] / scale + lo3
    Nraw = _pixels(nor)[..., :3]
    valid = np.abs(Nraw).sum(-1) > 0.5
    Nimg = Nraw * 2 - 1
    print("texels", int(valid.sum()), "of", size * size, flush=True)
    ii = np.flatnonzero(valid.ravel())
    Pf = Pimg.reshape(-1, 3)[ii]
    Nf = nrm(Nimg.reshape(-1, 3)[ii])
    hgt = np.zeros(size * size, np.float32)
    col = np.zeros((size * size, 3), np.float32)
    rou = np.zeros(size * size, np.float32)
    for c0 in range(0, len(ii), chunk):
        sl = slice(c0, c0 + chunk)
        hh, cc, rr = spec["maps"](Pf[sl], Nf[sl])
        hgt[ii[sl]] = hh
        col[ii[sl]] = cc
        rou[ii[sl]] = rr
        print("  chunk", c0 // chunk + 1, "/", (len(ii) + chunk - 1) // chunk, flush=True)
    hgt = hgt.reshape(size, size)

    def dd(img, axis):
        f = np.roll(img, -1, axis)
        b = np.roll(img, 1, axis)
        vf = np.roll(valid, -1, axis)
        vb = np.roll(valid, 1, axis)
        ex = (lambda m: m[..., None]) if img.ndim == 3 else (lambda m: m)
        out = np.where(ex(vf & vb), (f - b) / 2, 0)
        out = np.where(ex(vf & ~vb), f - img, out)
        return np.where(ex(vb & ~vf), img - b, out)
    du_m = np.linalg.norm(dd(Pimg, 1), axis=-1)
    dv_m = np.linalg.norm(dd(Pimg, 0), axis=-1)
    med = np.median(du_m[valid])
    du_m = np.where(du_m > med * 0.05, du_m, med)
    dv_m = np.where(dv_m > med * 0.05, dv_m, med)
    hs = spec.get("height_m", 0.0006)          # metres of relief for height 0..1
    gx = np.clip(dd(hgt, 1) * hs / du_m, -1.5, 1.5)
    gy = np.clip(dd(hgt, 0) * hs / dv_m, -1.5, 1.5)
    nb = _pixels(tsn)[..., :3] * 2 - 1
    nx, ny, nz = nb[..., 0] - gx, nb[..., 1] - gy, nb[..., 2]
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-9
    nmap = np.stack([nx / ln * 0.5 + 0.5, 1.0 - (ny / ln * 0.5 + 0.5), nz / ln * 0.5 + 0.5, np.ones_like(nx)], -1)
    aoi = _pixels(ao)[..., 0]
    orm = np.stack([np.where(valid, aoi, 1.0), rou.reshape(size, size), np.zeros_like(aoi), np.ones_like(aoi)], -1)
    # AO also darkens the albedo a little in deep creases (Lumen does the rest)
    colr = col.reshape(size, size, 3) * (0.75 + 0.25 * np.where(valid, aoi, 1.0))[..., None]
    bc = np.concatenate([colr, np.ones((size, size, 1), np.float32)], -1)
    imgs = {}
    nm = spec["name"]
    for k, px, nc in (("bc", bc, False), ("n", nmap, True), ("orm", orm, True)):
        im = _new_image(f"T_{nm}_{k.upper()}", size, noncolor=nc)
        im.pixels.foreach_set(fill_empty(px.astype(np.float32), valid.astype(np.float32)).ravel())
        imgs[k] = im
    low.data.materials.clear()
    return imgs


def material(o, imgs, name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = imgs["bc"]
    nt.links.new(t.outputs["Color"], bs.inputs["Base Color"])
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = imgs["n"]
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    comb = nt.nodes.new("ShaderNodeCombineColor")
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(tn.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Red"], comb.inputs["Red"])
    nt.links.new(sep.outputs["Green"], inv.inputs[1])
    nt.links.new(inv.outputs[0], comb.inputs["Green"])
    nt.links.new(sep.outputs["Blue"], comb.inputs["Blue"])
    nmn = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(comb.outputs["Color"], nmn.inputs["Color"])
    nt.links.new(nmn.outputs["Normal"], bs.inputs["Normal"])
    to = nt.nodes.new("ShaderNodeTexImage")
    to.image = imgs["orm"]
    so = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(to.outputs["Color"], so.inputs["Color"])
    nt.links.new(so.outputs["Green"], bs.inputs["Roughness"])
    o.data.materials.clear()
    o.data.materials.append(m)


# ---------------------------------------------------------------- rig


def build_rig(o, bones, weights_fn):
    """bones: list of (name, head, tail, parent or None, connect). weights_fn(V) -> {bone: weights (N,)}."""
    V = np.array([v.co[:] for v in o.data.vertices])
    arm_d = bpy.data.armatures.new("Armature")
    arm = bpy.data.objects.new("Armature", arm_d)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_d.edit_bones
    for nm, h, t, par, con in bones:
        b = eb.new(nm)
        b.head, b.tail = tuple(map(float, h)), tuple(map(float, t))
        if par:
            b.parent = eb[par]
            b.use_connect = bool(con)
    bpy.ops.object.mode_set(mode="OBJECT")
    W = weights_fn(V)
    tot = sum(W.values())
    for k in W:
        w = W[k] / np.maximum(tot, 1e-6)
        g = o.vertex_groups.new(name=k)
        idx = np.nonzero(w > 1e-3)[0]
        for i_ in idx:
            g.add([int(i_)], float(w[i_]), "REPLACE")
    o.parent = arm
    md = o.modifiers.new("Armature", "ARMATURE")
    md.object = arm
    return arm


def segment_weights(V, segs, k, keep=None):
    """Soft nearest-segment skinning: segs {bone: (a, b, r)}; weight exp(-(d - dmin) / k), d = distance to
    the segment minus its radius. keep: optional {bone: mask} forcing zero outside the mask."""
    D = {}
    for nm, (a, b, r) in segs.items():
        d, _ = capsule(V, a, b, r)
        D[nm] = d
    dmin = np.min(np.stack(list(D.values())), 0)
    W = {}
    for nm, d in D.items():
        w = np.exp(-np.clip(d - dmin, 0, None) / k)
        if keep is not None and nm in keep:
            w = w * keep[nm]
        W[nm] = np.where(w > 0.02, w, 0.0)
    return W


def make_action(arm, name, clip, T, pose_fn, extra_loc=None):
    """Bake pose_fn(clip, t, T) -> {bone: [(world axis, deg), ...]} (and optional {bone: world offset m}) to
    quaternion keys (and location keys for bones in extra_loc)."""
    from mathutils import Quaternion, Vector
    n = int(round(T * FPS))
    act = bpy.data.actions.new(name)
    arm.animation_data_create()
    arm.animation_data.action = act
    pbs = arm.pose.bones
    for pb in pbs:
        pb.rotation_mode = "QUATERNION"
    axes = {}
    unit = 1.0 / bpy.context.scene.unit_settings.scale_length          # 100 when the rig is in centimetres
    for f in range(n + 1):
        t = f / n * T
        out = pose_fn(clip, t, T)
        R, Lc = (out if isinstance(out, tuple) else (out, {}))
        for pb in pbs:
            q = Quaternion((1, 0, 0, 0))
            for ax, a in R.get(pb.name, []):
                key = (pb.name, tuple(ax))
                if key not in axes:
                    axes[key] = axis_in_bone(arm, pb.name, ax)
                q = q @ Quaternion(axes[key], math.radians(a))
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f + 1)
            if pb.name in (extra_loc or ()):
                off = Lc.get(pb.name, (0, 0, 0))
                b = arm.data.bones[pb.name]
                pb.location = b.matrix_local.to_3x3().inverted() @ (Vector(off) * unit)
                pb.keyframe_insert("location", frame=f + 1)
    act["frames"] = n
    return act


# ---------------------------------------------------------------- previews


def setup_render(res_x, res_y, bg=(0.42, 0.50, 0.55)):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 24
    sc.render.resolution_x, sc.render.resolution_y = res_x, res_y
    sc.view_settings.view_transform = "AgX"
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (*bg, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.7
    sc.world = w
    if "sun" not in bpy.data.objects:
        ld = bpy.data.lights.new("sun", "SUN")
        ld.energy = 3.2
        lo_ = bpy.data.objects.new("sun", ld)
        sc.collection.objects.link(lo_)
        lo_.rotation_euler = (0.6, 0.25, 0.7)
    if sc.camera is None:
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        sc.collection.objects.link(cam)
        sc.camera = cam
    return sc


def _shot(sc, path):
    sc.render.filepath = path + ".tmp.png"
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(sc.render.filepath)
    px = np.array(im.pixels[:], np.float32).reshape(sc.render.resolution_y, sc.render.resolution_x, 4)
    bpy.data.images.remove(im)
    os.remove(sc.render.filepath)
    return px


def _aim(cam, loc, tgt, ortho=None):
    from mathutils import Vector
    cam.data.type = "ORTHO" if ortho else "PERSP"
    if ortho:
        cam.data.ortho_scale = ortho
    else:
        cam.data.lens = 40
    cam.location = Vector(loc)
    d = Vector(tgt) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y" if abs(d.normalized().z) > 0.95 else "Z").to_euler()


def save_grid(rows, path):
    grid = np.concatenate(rows[::-1], 0)
    out = bpy.data.images.new("grid", grid.shape[1], grid.shape[0], alpha=False)
    out.pixels.foreach_set(grid.ravel())
    out.filepath_raw = path
    out.file_format = "PNG"
    out.save()


def render_views(spec, path, res=800):
    """Two perspective views on top, side and top orthographic below."""
    L, c = spec["size"], np.asarray(spec.get("centre", (0, 0, 0)), float)
    sc = setup_render(res, res // 2 + res // 8)
    cam = sc.camera
    views = spec.get("views") or [(c + np.array([0.9, -1.3, 0.75]) * L, None), (c + np.array([-1.1, -0.9, 0.35]) * L, None),
                                  (c + np.array([0, -3, 0]) * L, 1.45 * L), (c + np.array([0, 0, 3]) * L, 1.45 * L)]
    tiles = []
    for loc, ortho in views:
        _aim(cam, loc, c, ortho)
        tiles.append(_shot(sc, path))
    save_grid([np.concatenate(tiles[:2], 1), np.concatenate(tiles[2:], 1)], path)


def anim_preview(spec, arm, path, clips, res=360):
    L, c = spec["size"], np.asarray(spec.get("centre", (0, 0, 0)), float)
    sc = setup_render(res, int(res * 0.62))
    cam = sc.camera
    rows = []
    for clip in clips:
        T = spec["clips"][clip][0]
        act = make_action(arm, f"prev_{clip}", clip, T, spec["pose"], spec.get("loc_bones"))
        n = act["frames"]
        tiles = []
        for loc, ortho in spec.get("anim_views", [(c + np.array([0.0, -3, 0.6]) * L, 1.3 * L),
                                                   (c + np.array([0, 0, 3]) * L, 1.3 * L)]):
            row = []
            for fr in np.linspace(1, n + 1, 6).astype(int):
                sc.frame_set(int(fr))
                _aim(cam, loc, c, ortho)
                row.append(_shot(sc, path))
            tiles.append(np.concatenate(row, 1))
        rows.append(np.concatenate(tiles[::-1], 0))
    save_grid(rows, path)


# ---------------------------------------------------------------- driver


def build_creature(spec, out, tex, tris, vox, preview=True, reuse_tex=""):
    """spec keys: name, cat ('Fauna'), size (m, overall), bounds (lo, hi), sdf, part, maps, bones, weights,
    clips {name: (seconds, loop)}, pose, loc_bones (bones that also get location keys), notes."""
    from reef_real import laplacian_smooth
    from ue_export import _save_png
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nm = spec["name"]
    lo, hi = spec["bounds"]
    V, F = polygonise(spec["sdf"], lo, hi, vox)
    high = mesh_obj(nm + "_hi", V, F)
    laplacian_smooth(high, 2, 0.5)
    print("HIGH", len(high.data.vertices), "verts", len(high.data.polygons), "tris", flush=True)
    low = high.copy()
    low.data = high.data.copy()
    low.name = f"SK_{nm}"
    bpy.context.scene.collection.objects.link(low)
    dec = low.modifiers.new("dec", "DECIMATE")
    dec.ratio = min(1.0, tris / len(high.data.polygons))
    bpy.context.view_layer.objects.active = low
    bpy.ops.object.modifier_apply(modifier="dec")
    print("LOW", len(low.data.vertices), "verts", len(low.data.polygons), "tris", flush=True)
    unwrap(low, spec["part"])
    for p in low.data.polygons:
        p.use_smooth = True
    out_dir = os.path.join(out, spec.get("cat", "Fauna"), nm)
    os.makedirs(out_dir, exist_ok=True)
    if reuse_tex:
        imgs = {k: bpy.data.images.load(os.path.join(reuse_tex, f"T_{nm}_{s_}.png"))
                for k, s_ in (("bc", "BC"), ("n", "N"), ("orm", "ORM"))}
        for k in ("n", "orm"):
            imgs[k].colorspace_settings.name = "Non-Color"
        for s_ in ("BC", "N", "ORM"):
            src = os.path.join(reuse_tex, f"T_{nm}_{s_}.png")
            if os.path.abspath(src) != os.path.abspath(os.path.join(out_dir, f"T_{nm}_{s_}.png")):
                shutil.copyfile(src, os.path.join(out_dir, f"T_{nm}_{s_}.png"))
    else:
        imgs = bake_maps(spec, low, high, tex)
        for k, suffix in (("bc", "BC"), ("n", "N"), ("orm", "ORM")):
            _save_png(imgs[k], os.path.join(out_dir, f"T_{nm}_{suffix}.png"))
    high.hide_render = True
    material(low, imgs, f"MI_{nm}")
    arm = build_rig(low, spec["bones"](), spec["weights"])
    to_scene_cm(arm, low, 100.0)
    offs = {b.name: (b.head_local - b.parent.head_local).length for b in arm.data.bones if b.parent}
    print("bone offsets cm", {k: round(v, 1) for k, v in offs.items()}, flush=True)
    if max(offs.values()) > spec["size"] * 100 * 1.5:
        raise RuntimeError(f"bone offsets longer than the creature: {offs}")
    first = next(iter(offs))
    export_sk(arm, low, os.path.join(out_dir, f"SK_{nm}.fbx"))
    check_fbx_rig(os.path.join(out_dir, f"SK_{nm}.fbx"), round(offs[first], 1), offs)
    for clip, (T, loop) in spec["clips"].items():
        act = make_action(arm, f"A_{nm}_{clip}", clip, T, spec["pose"], spec.get("loc_bones"))
        export_anim(arm, act, os.path.join(out_dir, f"A_{nm}_{clip}.fbx"))
        # bones with location keys (body bob) legitimately move away from their rest offset in the clips
        check_fbx_rig(os.path.join(out_dir, f"A_{nm}_{clip}.fbx"), round(offs[first], 1),
                      {k: v for k, v in offs.items() if k not in (spec.get("loc_bones") or ())})
    to_scene_cm(arm, low, 0.01)
    info = dict(name=nm, skeletal_mesh=f"SK_{nm}", size_cm=round(spec["size"] * 100, 1), tris=len(low.data.polygons),
                clips={k: dict(file=f"A_{nm}_{k}.fbx", seconds=v[0], loop=v[1]) for k, v in spec["clips"].items()},
                bones=[b.name for b in arm.data.bones], fps=FPS, **spec.get("info", {}))
    with open(os.path.join(out_dir, "rig.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, "asset.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(name=nm, type="skeletal", category=spec.get("cat", "Fauna"), size_cm=info["size_cm"],
                       triangles=info["tris"], texture_size=tex, material="M_Prop (default lit)",
                       textures={"BC": f"T_{nm}_BC.png (sRGB)", "N": f"T_{nm}_N.png (Normalmap, DirectX)",
                                 "ORM": f"T_{nm}_ORM.png (Masks: R AO, G roughness, B metallic 0)"},
                       notes=spec.get("notes", "")), fh, ensure_ascii=False, indent=1)
    print("RIG", json.dumps(info, ensure_ascii=False), flush=True)
    bpy.data.objects.remove(high)
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
    if preview:
        render_views(spec, os.path.join(out_dir, "preview.png"))
        anim_preview(spec, arm, os.path.join(out_dir, "preview_anim.png"), spec.get("preview_clips", list(spec["clips"])))
    return out_dir


def shape_preview(spec, vox, path):
    """Quick grey render of the SDF only (no bake) to iterate on the shape."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    lo, hi = spec["bounds"]
    V, F = polygonise(spec["sdf"], lo, hi, vox)
    o = mesh_obj(spec["name"], V, F)
    print("SHAPE", len(V), "verts", len(F), "tris", flush=True)
    m = bpy.data.materials.new("grey")
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.45, 0.42, 0.38, 1)
    o.data.materials.append(m)
    render_views(spec, path)
    return o
