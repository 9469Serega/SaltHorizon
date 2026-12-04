# Salt Horizon - procedural model factory.
# Run headless:  python3 tools/blender/make_models.py [out_dir] [only_name ...]
# Uses Blender as a Python module (pip install bpy). Every model is built
# from primitives + modifiers, textured with procedurally painted images,
# and exported to .glb. Models face Blender +Y (=> Godot -Z, forward).
import zlib
import bpy, bmesh, math, random, sys, os
import numpy as np
from mathutils import Vector, Matrix, Euler

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "..", "assets", "models")
ONLY = set(sys.argv[2:])
os.makedirs(OUT, exist_ok=True)
TEX = 512

# ---------------------------------------------------------------- textures

def _noise(size, scale, seed):
    rng = np.random.default_rng(seed)
    acc = np.zeros((size, size), np.float32)
    amp, tot = 1.0, 0.0
    s = scale
    while s <= size:
        g = rng.random((s + 1, s + 1)).astype(np.float32)
        # bilinear upsample (tileable-ish)
        xs = np.linspace(0, s, size, endpoint=False)
        xi = xs.astype(int); xf = xs - xi
        xf = xf * xf * (3 - 2 * xf)
        a = g[xi][:, xi]; b = g[xi][:, xi + 1]; c = g[xi + 1][:, xi]; d = g[xi + 1][:, xi + 1]
        top = a + (b - a) * xf[None, :]
        bot = c + (d - c) * xf[None, :]
        acc += (top + (bot - top) * xf[:, None]) * amp
        tot += amp; amp *= 0.5; s *= 2
    return acc / tot

def _img(name, rgb):
    size = rgb.shape[0]
    img = bpy.data.images.new(name, size, size, alpha=False)
    rgba = np.ones((size, size, 4), np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0, 1)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img

def tex_wood(base, seed, rings=18.0):
    """Planed wood: fine fibres along x, warped grain lines, occasional knots."""
    rng = np.random.default_rng(seed)
    n = _noise(TEX, 4, seed)
    n2 = _noise(TEX, 16, seed + 1)
    fib = rng.random((TEX, TEX)).astype(np.float32)
    k = 24
    fib = np.cumsum(np.concatenate([fib, fib[:, :k]], 1), 1)
    fib = (fib[:, k:] - fib[:, :-k])[:, :TEX] / k            # streaks along x
    fib = (fib - fib.mean()) / (fib.std() + 1e-6)
    y = np.linspace(0, 1, TEX)[:, None]
    x = np.linspace(0, 1, TEX)[None, :]
    g = np.sin((y * rings * 2.2 + n * 2.5 + 0.15 * np.sin(x * 6.28 * 2)) * math.pi * 2) * 0.5 + 0.5
    g = g ** 4
    v = 0.8 + 0.12 * n2 - 0.2 * g + 0.05 * fib
    # knots
    for _ in range(rng.integers(0, 3)):
        cx, cy = rng.random() * TEX, rng.random() * TEX
        yy, xx = np.mgrid[0:TEX, 0:TEX]
        d = np.sqrt(((xx - cx) / 2.2) ** 2 + (yy - cy) ** 2)
        v -= 0.25 * np.exp(-d / 6.0) * (0.6 + 0.4 * np.sin(d * 0.9))
    return np.stack([v * base[0], v * base[1], v * base[2]], -1)

def tex_rope(base, seed):
    x = np.linspace(0, 1, TEX)[None, :]
    y = np.linspace(0, 1, TEX)[:, None]
    tw = np.sin((x * 10 + y * 10) * math.pi * 2) * 0.5 + 0.5
    n = _noise(TEX, 16, seed)
    v = 0.7 + 0.3 * tw * (0.8 + 0.2 * n)
    return np.stack([v * base[0], v * base[1], v * base[2]], -1)

def tex_stone(base, seed):
    n = _noise(TEX, 4, seed); n2 = _noise(TEX, 32, seed + 7)
    v = 0.65 + 0.35 * n * 0.7 + 0.3 * n2 * 0.5
    return np.stack([v * base[0], v * base[1], v * base[2]], -1)

def tex_cloth(base, seed):
    x = np.arange(TEX)[None, :]; y = np.arange(TEX)[:, None]
    weave = ((x // 2 + y // 2) % 2) * 0.06
    n = _noise(TEX, 8, seed)
    v = 0.86 + weave + 0.1 * n
    return np.stack([v * base[0], v * base[1], v * base[2]], -1)

def tex_leaf(base, seed):
    x = np.linspace(0, 1, TEX)[None, :]
    n = _noise(TEX, 8, seed)
    vein = np.exp(-((x - 0.5) ** 2) / 0.0008) * 0.35
    v = 0.75 + 0.25 * n + vein
    return np.stack([v * base[0], v * base[1], v * base[2]], -1)

def tex_bark(base, seed):
    y = np.linspace(0, 1, TEX)[:, None]
    n = _noise(TEX, 8, seed)
    rings = (np.sin(y * 40 * math.pi + n * 2) * 0.5 + 0.5) ** 6
    v = 0.8 + 0.2 * n - 0.35 * rings
    return np.stack([v * base[0], v * base[1], v * base[2]], -1)

def tex_flat(base, seed, var=0.12):
    n = _noise(TEX, 8, seed)
    v = 1.0 - var * 0.5 + var * n
    return np.stack([v * base[0], v * base[1], v * base[2]], -1)

MATS = {}

def mat(name, kind="flat", color=(0.5, 0.5, 0.5), rough=0.85, metal=0.0, seed=1, emit=None):
    key = name
    if key in MATS:
        return MATS[key]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    gen = {"wood": tex_wood, "rope": tex_rope, "stone": tex_stone, "cloth": tex_cloth,
           "leaf": tex_leaf, "bark": tex_bark, "flat": tex_flat}[kind]
    rgb = gen(color, seed)
    img = _img(name + "_tex", rgb)
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = img
    nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
    # normal map derived from the texture's luminance: gives grain/relief to every surface
    bump = {"wood": 3.0, "bark": 5.0, "stone": 4.0, "rope": 4.0, "cloth": 2.0, "leaf": 1.5}.get(kind, 0.0)
    if bump > 0.0:
        h = rgb.mean(axis=2)
        h = (h - h.mean()) / (h.std() + 1e-6)
        gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * bump * 0.05
        gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * bump * 0.05
        nrm = np.dstack([-gx, -gy, np.ones_like(h)])
        nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
        nimg = _img(name + "_nrm", nrm * 0.5 + 0.5)
        nimg.colorspace_settings.name = "Non-Color"
        tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = nimg
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if emit:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1)
        bsdf.inputs["Emission Strength"].default_value = 3.0
    if kind == "leaf":
        m.use_backface_culling = False
    MATS[key] = m
    return m

def WOOD(i=0):
    tones = [(0.62, 0.43, 0.25), (0.56, 0.38, 0.21), (0.68, 0.49, 0.30), (0.50, 0.34, 0.19)]
    return mat("wood%d" % i, "wood", tones[i % 4], 0.8, seed=10 + i)
def DARKWOOD(): return mat("darkwood", "wood", (0.33, 0.22, 0.13), 0.8, seed=20)
def LOG(): return mat("log", "bark", (0.47, 0.35, 0.22), 0.9, seed=21)
def ROPE(): return mat("rope", "rope", (0.78, 0.66, 0.44), 0.95, seed=22)
def METAL(): return mat("metal", "flat", (0.62, 0.63, 0.66), 0.35, 0.9, seed=23, )
def RUST(): return mat("rust", "stone", (0.55, 0.3, 0.18), 0.8, 0.3, seed=24)
def CLOTH(): return mat("cloth", "cloth", (0.93, 0.89, 0.78), 0.9, seed=25)
def STONE(i=0): return mat("stone%d" % i, "stone", [(0.52, 0.52, 0.5), (0.46, 0.45, 0.43), (0.58, 0.56, 0.52)][i % 3], 0.9, seed=26 + i)
def LEAF(i=0): return mat("leaf%d" % i, "leaf", [(0.24, 0.52, 0.18), (0.30, 0.58, 0.20), (0.20, 0.45, 0.16)][i % 3], 0.7, seed=30 + i)
def BARK(): return mat("palmbark", "bark", (0.55, 0.45, 0.32), 0.95, seed=33)
def PLASTIC(c=(0.2, 0.45, 0.8), n="plastic"): return mat(n, "flat", c, 0.4, seed=34, var=0.05) if False else mat(n, "flat", c, 0.4, seed=34)
def SKIN(): return mat("skin", "flat", (0.86, 0.66, 0.52), 0.7, seed=35)
def FLAT(name, c, rough=0.8, metal=0.0, emit=None): return mat(name, "flat", c, rough, metal, seed=zlib.crc32(name.encode()) % 1000, emit=emit)

# ---------------------------------------------------------------- helpers

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MATS.clear()

def _finish(o, m, smooth, bevel=0.0, uv="cube", uv_scale=1.0):
    if m is not None:
        o.data.materials.clear()
        o.data.materials.append(m)
    if bevel > 0:
        b = o.modifiers.new("bev", "BEVEL"); b.width = bevel; b.segments = 2; b.limit_method = "ANGLE"
    for p in o.data.polygons:
        p.use_smooth = smooth
    _uv(o, uv, uv_scale)
    return o

def _uv(o, mode, scale):
    me = o.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    uvl = me.uv_layers.active.data
    for poly in me.polygons:
        n = poly.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if mode == "cyl":
                ang = math.atan2(co.y, co.x) / (2 * math.pi)
                uvl[li].uv = (ang * scale, co.z * 0.5 * scale)
            elif mode == "long":  # grain along the object's longest local axis
                dims = o.dimensions
                la = max(range(3), key=lambda i: dims[i])
                other = [i for i in range(3) if i != la]
                uvl[li].uv = ((co[other[0]] + co[other[1]]) * scale, co[la] * 0.35 * scale)
            else:
                if ax == 0: u, v = co.y, co.z
                elif ax == 1: u, v = co.x, co.z
                else: u, v = co.x, co.y
                uvl[li].uv = (u * 0.5 * scale, v * 0.5 * scale)

def box(size, loc=(0, 0, 0), rot=(0, 0, 0), m=None, bevel=0.015, name="box", uv="long"):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object; o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return _finish(o, m, False, bevel, uv)

def cyl(r, depth, loc=(0, 0, 0), rot=(0, 0, 0), m=None, verts=12, smooth=True, name="cyl", r2=None, bevel=0.0, uv="cyl"):
    if r2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, radius2=r2, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object; o.name = name
    return _finish(o, m, smooth, bevel, uv)

def sphere(r, loc=(0, 0, 0), scale=(1, 1, 1), m=None, seg=16, ring=10, smooth=True, name="sph", ico=0):
    if ico:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=ico, radius=r, location=loc)
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=ring, radius=r, location=loc)
    o = bpy.context.active_object; o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return _finish(o, m, smooth, 0, "cube")

def torus(R, r, loc=(0, 0, 0), rot=(0, 0, 0), m=None, name="tor", maj=16, mn=6):
    bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, location=loc, rotation=rot, major_segments=maj, minor_segments=mn)
    o = bpy.context.active_object; o.name = name
    return _finish(o, m, True, 0, "cyl", 4)

def mesh_from(verts, faces, m=None, name="mesh", smooth=False, loc=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    me.from_pydata([Vector(v) for v in verts], [], faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    o.location = loc
    bpy.context.view_layer.objects.active = o
    return _finish(o, m, smooth, 0, "cube")

def tube_path(points, radius, m=None, verts=8, name="tube", taper=None):
    """Sweep a circle along points (list of Vector)."""
    vs, fs = [], []
    n = len(points)
    for i, p in enumerate(points):
        p = Vector(p)
        if i < n - 1: d = (Vector(points[i + 1]) - p).normalized()
        else: d = (p - Vector(points[i - 1])).normalized()
        up = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
        a = d.cross(up).normalized(); b = d.cross(a).normalized()
        r = radius * (taper(i / (n - 1)) if taper else 1.0)
        for k in range(verts):
            t = 2 * math.pi * k / verts
            vs.append(p + (a * math.cos(t) + b * math.sin(t)) * r)
    for i in range(n - 1):
        for k in range(verts):
            k2 = (k + 1) % verts
            fs.append((i * verts + k, i * verts + k2, (i + 1) * verts + k2, (i + 1) * verts + k))
    fs.append(tuple(range(verts))[::-1])
    fs.append(tuple((n - 1) * verts + k for k in range(verts)))
    return mesh_from([tuple(v) for v in vs], fs, m, name, True)

def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    for o in objs:
        for md in list(o.modifiers):
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.modifier_apply(modifier=md.name)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return o

def set_origin(o, point):
    """Move geometry so that `point` becomes the object's origin."""
    off = Vector(point)
    o.data.transform(Matrix.Translation(-off))
    o.location = (0, 0, 0)

def export(name, objs=None):
    if ONLY and name not in ONLY:
        return
    path = os.path.join(OUT, name + ".glb")
    tmp_dir = os.path.join(OUT, ".tmp"); os.makedirs(tmp_dir, exist_ok=True)
    tmp = os.path.join(tmp_dir, name + ".glb")
    bpy.ops.object.select_all(action="DESELECT")
    for o in (objs or bpy.context.scene.objects):
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=tmp, export_format="GLB", use_selection=True,
                              export_apply=True, export_yup=True, export_image_format="JPEG", export_jpeg_quality=90)
    os.replace(tmp, path)   # atomic: readers never see a half-written file
    print("exported", path)

def everything_joined(name, origin=None):
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    o = join(objs, name)
    if origin is not None:
        set_origin(o, origin)
    return o

def want(name):
    return not ONLY or name in ONLY

# ================================================================ BUILDING PIECES
CELL = 2.0
LEVEL = 3.0

def m_foundation():
    reset(); rnd = random.Random(1)
    parts = []
    for i in range(5):  # logs along X
        y = -0.8 + i * 0.4
        r = 0.19 + rnd.uniform(-0.015, 0.015)
        parts.append(cyl(r, 2.05 + rnd.uniform(-0.05, 0.05), (rnd.uniform(-0.03, 0.03), y, -0.2), (0, math.pi / 2, 0), LOG(), 10, True, "log", uv="cyl"))
        # cut ends (wood face)
    for x in (-0.75, 0.75):  # cross beams under
        parts.append(box((0.18, 2.0, 0.14), (x, 0, -0.42), m=DARKWOOD()))
        for i in range(5):  # rope lashings
            parts.append(torus(0.215, 0.03, (x, -0.8 + i * 0.4, -0.22), (0, math.pi / 2, 0), ROPE()))
    # deck planks over logs: irregular widths, small gaps, nails
    y = -0.98
    i = 0
    nail = FLAT("nailhead", (0.25, 0.24, 0.23), 0.4, 0.8)
    while y < 0.95:
        w = rnd.uniform(0.2, 0.3)
        if y + w > 0.99: w = 0.99 - y
        cy = y + w / 2
        pl = box((2.0 + rnd.uniform(-0.06, 0.02), w - 0.012, 0.045), (rnd.uniform(-0.02, 0.02), cy, -0.022), (0, 0, rnd.uniform(-0.01, 0.01)), m=WOOD(i % 4), bevel=0.008)
        for v in pl.data.vertices:
            v.co.z += rnd.uniform(-0.004, 0.004)
        parts.append(pl)
        for x in (-0.75, 0.75):
            for q in (-1, 1):
                parts.append(cyl(0.008, 0.006, (x + rnd.uniform(-0.02, 0.02), cy + q * w * 0.25, 0.002), m=nail, verts=6))
        y += w; i += 1
    everything_joined("foundation")
    export("foundation")

def m_floor():
    reset(); parts = []
    for i in range(5):
        parts.append(box((2.0, 0.38, 0.06), (0, -0.8 + i * 0.4, -0.03), m=WOOD(i), bevel=0.01))
    for x in (-0.9, 0.0, 0.9):
        parts.append(box((0.12, 2.0, 0.14), (x, 0, -0.13), m=DARKWOOD()))
    everything_joined("floor"); export("floor")

def _wall_frame(parts):
    for x in (-0.95, 0.95):
        parts.append(box((0.12, 0.14, 3.0), (x, 0, 1.5), m=DARKWOOD()))
    parts.append(box((2.0, 0.14, 0.12), (0, 0, 2.94), m=DARKWOOD()))
    parts.append(box((2.0, 0.14, 0.12), (0, 0, 0.06), m=DARKWOOD()))

def m_wall():
    reset(); parts = []; rnd = random.Random(3)
    _wall_frame(parts)
    for i in range(6):
        x = -0.75 + i * 0.3
        parts.append(box((0.28, 0.08, 2.8 + rnd.uniform(-0.04, 0.0)), (x, 0.0, 1.45), m=WOOD(i)))
    parts.append(box((1.9, 0.06, 0.12), (0, 0.07, 1.0), m=DARKWOOD()))
    parts.append(box((1.9, 0.06, 0.12), (0, 0.07, 2.1), m=DARKWOOD()))
    everything_joined("wall"); export("wall")

def m_wall_window():
    reset(); parts = []
    _wall_frame(parts)
    for i in range(6):
        x = -0.75 + i * 0.3
        if abs(x) < 0.5:
            parts.append(box((0.28, 0.08, 1.0), (x, 0.0, 0.6), m=WOOD(i)))
            parts.append(box((0.28, 0.08, 0.7), (x, 0.0, 2.5), m=WOOD(i)))
        else:
            parts.append(box((0.28, 0.08, 2.8), (x, 0.0, 1.45), m=WOOD(i)))
    parts.append(box((1.1, 0.16, 0.08), (0, 0, 1.12), m=DARKWOOD()))
    parts.append(box((1.1, 0.16, 0.08), (0, 0, 2.12), m=DARKWOOD()))
    parts.append(box((0.05, 0.05, 1.0), (0, 0.0, 1.62), m=DARKWOOD()))
    everything_joined("wall_window"); export("wall_window")

def m_wall_door():
    reset(); parts = []
    _wall_frame(parts)
    for i in range(6):
        x = -0.75 + i * 0.3
        if abs(x) < 0.5:
            parts.append(box((0.28, 0.08, 0.65), (x, 0.0, 2.55), m=WOOD(i)))
        else:
            parts.append(box((0.28, 0.08, 2.8), (x, 0.0, 1.45), m=WOOD(i)))
    for x in (-0.55, 0.55):
        parts.append(box((0.1, 0.16, 2.3), (x, 0, 1.15), m=DARKWOOD()))
    parts.append(box((1.2, 0.16, 0.1), (0, 0, 2.25), m=DARKWOOD()))
    everything_joined("wall_door"); export("wall_door")

def m_railing():
    reset(); parts = []
    for x in (-0.95, 0.0, 0.95):
        parts.append(cyl(0.06, 1.1, (x, 0, 0.55), m=LOG(), verts=8))
    parts.append(cyl(0.045, 2.0, (0, 0, 1.0), (0, math.pi / 2, 0), m=LOG(), verts=8))
    parts.append(tube_path([(-0.95, 0, 0.55), (-0.5, 0, 0.45), (0, 0, 0.55), (0.5, 0, 0.45), (0.95, 0, 0.55)], 0.025, ROPE(), 6, "rope"))
    everything_joined("railing"); export("railing")

def m_stairs():
    reset(); parts = []
    n = 8
    for i in range(n):
        y = -0.9 + (i + 0.5) * (1.8 / n)
        z = (i + 1) * (LEVEL / n) - 0.05
        parts.append(box((1.5, 0.3, 0.07), (0, y, z), m=WOOD(i)))
    for x in (-0.78, 0.78):
        L = math.hypot(2.0, LEVEL)
        ang = math.atan2(LEVEL, 2.0)
        parts.append(box((0.08, L, 0.25), (x, 0, LEVEL / 2), (ang, 0, 0), m=DARKWOOD()))
    everything_joined("stairs"); export("stairs")

def m_roof():
    reset(); parts = []
    # thatched roof panel 2x2 slightly pitched
    for i in range(7):
        y = -0.9 + i * 0.3
        parts.append(box((2.1, 0.34, 0.08), (0, y, 0.04 + (i % 2) * 0.03), (0.15, 0, 0), m=LEAF(2), bevel=0.02))
    for x in (-0.9, 0.9):
        parts.append(box((0.1, 2.0, 0.12), (x, 0, -0.06), m=DARKWOOD()))
    everything_joined("roof"); export("roof")

# ================================================================ RAFT OBJECTS

def m_sail():
    reset(); parts = []
    parts.append(box((0.8, 0.8, 0.3), (0, 0, 0.15), m=DARKWOOD()))
    parts.append(cyl(0.08, 5.0, (0, 0, 2.6), m=LOG(), verts=10))
    parts.append(cyl(0.05, 2.6, (0, 0.05, 4.7), (0, math.pi / 2, 0), m=LOG(), verts=8))
    parts.append(cyl(0.05, 2.4, (0, 0.05, 1.3), (0, math.pi / 2, 0), m=LOG(), verts=8))
    # cloth: billowing grid
    W, H, nx, nz = 2.4, 3.3, 10, 12
    vs, fs = [], []
    for j in range(nz + 1):
        for i in range(nx + 1):
            u = i / nx; v = j / nz
            x = (u - 0.5) * W
            z = 1.35 + v * H
            belly = math.sin(u * math.pi) * math.sin(v * math.pi) * 0.45
            vs.append((x, 0.12 + belly, z))
    for j in range(nz):
        for i in range(nx):
            a = j * (nx + 1) + i
            fs.append((a, a + 1, a + nx + 2, a + nx + 1))
    c = mesh_from(vs, fs, CLOTH(), "cloth", True)
    sol = c.modifiers.new("sol", "SOLIDIFY"); sol.thickness = 0.03
    for x in (-1.2, 1.2):
        parts.append(tube_path([(x, 0.1, 1.35), (x * 0.5, 0.0, 0.5), (0, 0, 0.3)], 0.015, ROPE(), 5))
    everything_joined("sail"); export("sail")

def m_helm():
    reset(); parts = []
    parts.append(box((0.5, 0.4, 0.25), (0, 0, 0.12), m=DARKWOOD()))
    parts.append(box((0.22, 0.22, 1.0), (0, 0, 0.7), m=WOOD(1)))
    parts.append(cyl(0.05, 0.3, (0, -0.2, 1.1), (math.pi / 2, 0, 0), m=METAL(), verts=8))
    W = []
    W.append(torus(0.45, 0.035, (0, -0.32, 1.1), (math.pi / 2, 0, 0), WOOD(2), maj=24, mn=6))
    parts += W
    for k in range(8):
        a = k * math.pi / 4
        d = Vector((math.cos(a), 0, math.sin(a)))
        parts.append(cyl(0.02, 0.62, (d.x * 0.3, -0.32, 1.1 + d.z * 0.3), (0, -a + math.pi / 2, 0), m=WOOD(2), verts=6))
        parts.append(cyl(0.025, 0.15, (d.x * 0.58, -0.32, 1.1 + d.z * 0.58), (0, -a + math.pi / 2, 0), m=WOOD(3), verts=6))
    parts.append(sphere(0.06, (0, -0.33, 1.1), m=METAL()))
    everything_joined("helm"); export("helm")

def m_campfire():
    reset(); parts = []; rnd = random.Random(5)
    for k in range(9):
        a = k / 9 * 2 * math.pi
        s = sphere(0.14, (math.cos(a) * 0.48, math.sin(a) * 0.48, 0.08), (1.2, 1.0, 0.8), STONE(k % 3), 8, 6, False, ico=1)
        parts.append(s)
    for k in range(5):
        a = k / 5 * 2 * math.pi
        parts.append(cyl(0.05, 0.6, (math.cos(a) * 0.12, math.sin(a) * 0.12, 0.2), (0.6 * math.sin(a), -0.6 * math.cos(a), 0), m=LOG(), verts=8))
    parts.append(sphere(0.18, (0, 0, 0.08), (1, 1, 0.4), FLAT("ash", (0.15, 0.13, 0.12)), 10, 6))
    for x in (-0.45, 0.45):
        parts.append(cyl(0.03, 0.8, (x, 0, 0.4), m=METAL(), verts=6))
    parts.append(cyl(0.02, 1.0, (0, 0, 0.78), (0, math.pi / 2, 0), m=METAL(), verts=6))
    # base board so it can sit on a raft
    parts.append(box((1.2, 1.2, 0.04), (0, 0, 0.0), m=STONE(1)))
    everything_joined("campfire"); export("campfire")

def m_chest():
    reset(); parts = []
    parts.append(box((1.0, 0.6, 0.5), (0, 0, 0.25), m=WOOD(0)))
    parts.append(box((1.02, 0.62, 0.18), (0, 0, 0.6), m=WOOD(2)))
    for x in (-0.4, 0.4):
        parts.append(box((0.06, 0.64, 0.7), (x, 0, 0.35), m=METAL()))
    parts.append(box((0.1, 0.04, 0.12), (0, -0.32, 0.5), m=METAL()))
    everything_joined("chest"); export("chest")

def m_bed():
    reset(); parts = []
    parts.append(box((1.0, 2.0, 0.25), (0, 0, 0.25), m=WOOD(1)))
    for x in (-0.45, 0.45):
        for y in (-0.95, 0.95):
            parts.append(box((0.08, 0.08, 0.35), (x, y, 0.17), m=DARKWOOD()))
    parts.append(box((0.92, 1.85, 0.14), (0, 0.02, 0.44), m=CLOTH(), bevel=0.05))
    parts.append(box((0.6, 0.3, 0.1), (0, 0.72, 0.56), m=FLAT("pillow", (0.85, 0.8, 0.72)), bevel=0.04))
    parts.append(box((0.94, 1.1, 0.05), (0, -0.35, 0.53), m=FLAT("blanket", (0.55, 0.22, 0.18)), bevel=0.02))
    everything_joined("bed"); export("bed")

def m_purifier():
    reset(); parts = []
    parts.append(cyl(0.3, 0.5, (0, 0, 0.25), m=METAL(), verts=16))
    parts.append(cyl(0.32, 0.06, (0, 0, 0.52), m=RUST(), verts=16))
    parts.append(cyl(0.04, 0.6, (0.25, 0, 0.75), (0, 0.6, 0), m=METAL(), verts=8))
    parts.append(cyl(0.12, 0.25, (0.5, 0, 0.12), m=PLASTIC((0.3, 0.6, 0.85), "plastic_blue"), verts=12))
    for k in range(4):
        a = k * math.pi / 2
        parts.append(box((0.08, 0.08, 0.2), (math.cos(a) * 0.32, math.sin(a) * 0.32, 0.1), m=STONE(0)))
    everything_joined("purifier"); export("purifier")

def m_crop_plot():
    reset(); parts = []
    parts.append(box((1.2, 0.8, 0.3), (0, 0, 0.15), m=WOOD(3)))
    parts.append(box((1.1, 0.7, 0.05), (0, 0, 0.29), m=FLAT("soil", (0.28, 0.18, 0.1), 1.0)))
    everything_joined("crop_plot"); export("crop_plot")

def m_crop_plant():
    reset(); parts = []
    for k in range(5):
        a = k / 5 * 2 * math.pi
        vs = [(0, 0, 0), (math.cos(a) * 0.08 - math.sin(a) * 0.05, math.sin(a) * 0.08 + math.cos(a) * 0.05, 0.25),
              (math.cos(a) * 0.25, math.sin(a) * 0.25, 0.4), (math.cos(a) * 0.08 + math.sin(a) * 0.05, math.sin(a) * 0.08 - math.cos(a) * 0.05, 0.25)]
        o = mesh_from(vs, [(0, 1, 2, 3)], LEAF(1), "lf")
        o.data.materials[0].use_backface_culling = False
    parts.append(sphere(0.07, (0, 0, 0.35), m=FLAT("fruit", (0.9, 0.25, 0.1), 0.5)))
    everything_joined("crop_plant"); export("crop_plant")

def m_anchor():
    reset(); parts = []
    parts.append(box((0.7, 0.5, 0.4), (0, 0, 0.2), m=DARKWOOD()))
    parts.append(cyl(0.12, 0.6, (0, 0, 0.55), (0, math.pi / 2, 0), m=LOG(), verts=12))
    parts.append(cyl(0.14, 0.4, (0, 0, 0.55), (0, math.pi / 2, 0), m=ROPE(), verts=12))
    parts.append(tube_path([(0, -0.14, 0.55), (0, -0.4, 0.3), (0, -0.45, -0.3)], 0.02, ROPE(), 6))
    everything_joined("anchor"); export("anchor")

# ================================================================ FLOATING DEBRIS / ITEMS

def m_plank():
    reset()
    box((1.2, 0.22, 0.05), (0, 0, 0), m=WOOD(0))
    everything_joined("plank"); export("plank")

def m_barrel():
    reset(); parts = []
    vs, fs = [], []
    n, rings = 16, 8
    for j in range(rings + 1):
        z = -0.45 + j * 0.9 / rings
        r = 0.3 + 0.06 * math.cos((j / rings - 0.5) * math.pi)
        for i in range(n):
            a = i / n * 2 * math.pi
            vs.append((math.cos(a) * r, math.sin(a) * r, z))
    for j in range(rings):
        for i in range(n):
            i2 = (i + 1) % n
            fs.append((j * n + i, j * n + i2, (j + 1) * n + i2, (j + 1) * n + i))
    fs.append(tuple(range(n))[::-1]); fs.append(tuple(rings * n + i for i in range(n)))
    b = mesh_from(vs, fs, WOOD(1), "barrel", True)
    for z in (-0.32, 0.0, 0.32):
        r = 0.3 + 0.06 * math.cos((z / 0.9) * math.pi)
        torus(r + 0.005, 0.02, (0, 0, z), m=METAL(), maj=20, mn=4)
    everything_joined("barrel"); export("barrel")

def m_crate():
    reset()
    box((0.7, 0.7, 0.7), (0, 0, 0), m=WOOD(2))
    for x in (-0.36, 0.36):
        for z in (-0.36, 0.36):
            box((0.06, 0.74, 0.06), (x, 0, z), m=DARKWOOD())
    for y in (-0.36, 0.36):
        for z in (-0.36, 0.36):
            box((0.74, 0.06, 0.06), (0, y, z), m=DARKWOOD())
    box((0.06, 0.74, 0.06), (0, -0.37, 0), (0, math.pi / 4, 0), m=DARKWOOD())
    everything_joined("crate"); export("crate")

def m_leaves():
    reset()
    for k in range(3):
        a = k * 0.5 - 0.5
        _frond((0, 0, 0.02 * k), a, 0.9, 0.0, LEAF(k), segs=6, width=0.18)
    everything_joined("leaves"); export("leaves")

def m_bottle():
    reset()
    cyl(0.12, 0.3, (0, 0, 0), m=PLASTIC((0.85, 0.85, 0.9), "plastic_white"), verts=12)
    cyl(0.12, 0.1, (0, 0, 0.2), m=PLASTIC((0.85, 0.85, 0.9), "plastic_white"), verts=12, r2=0.04)
    cyl(0.045, 0.06, (0, 0, 0.27), m=PLASTIC((0.2, 0.45, 0.8)), verts=10)
    everything_joined("bottle"); export("bottle")

def m_scrap():
    reset(); rnd = random.Random(9)
    for k in range(4):
        box((0.3 + rnd.random() * 0.2, 0.15, 0.03), (rnd.uniform(-0.1, 0.1), rnd.uniform(-0.1, 0.1), k * 0.03), (0, 0, rnd.random() * 3), m=RUST() if k % 2 else METAL(), bevel=0.0)
    everything_joined("scrap"); export("scrap")

# ================================================================ NATURE

def _frond(base, ang, length, droop, m, segs=8, width=0.35, pitch=0.5, leaflets=0):
    d = Vector((math.cos(ang), math.sin(ang), 0))
    side = Vector((-d.y, d.x, 0))
    def spine(t):
        return Vector(base) + d * (t * length) + Vector((0, 0, math.sin(t * math.pi * 0.6) * length * pitch - (t ** 2) * droop))
    vs, fs = [], []
    if leaflets:
        # thin rachis + many narrow leaflets hanging from both sides (feather palm look)
        for i in range(segs + 1):
            t = i / segs; p = spine(t); w = 0.025 * (1 - t) + 0.006
            vs += [tuple(p - side * w), tuple(p + Vector((0, 0, w))), tuple(p + side * w)]
        for i in range(segs):
            a = i * 3
            fs.append((a, a + 1, a + 4, a + 3)); fs.append((a + 1, a + 2, a + 5, a + 4))
        rnd = random.Random(int(ang * 1000) + int(length * 100))
        for k in range(leaflets):
            t = 0.06 + 0.92 * k / (leaflets - 1)
            p = spine(t); p2 = spine(min(1.0, t + 0.02))
            fwd = (p2 - p).normalized() if (p2 - p).length > 1e-5 else d
            L = width * 2.6 * math.sin(math.pi * min(1.0, t * 0.95 + 0.08)) + 0.08
            lw = 0.045 + 0.02 * math.sin(math.pi * t)
            for sgn in (-1, 1):
                hang = 0.35 + 0.35 * t + rnd.uniform(-0.08, 0.08)
                tip = p + side * sgn * L * (1 - hang * 0.5) + fwd * L * 0.35 + Vector((0, 0, -L * hang))
                mid = p.lerp(tip, 0.5) + Vector((0, 0, L * 0.08))
                b0 = len(vs)
                vs += [tuple(p - fwd * lw * 0.5), tuple(p + fwd * lw * 0.5),
                       tuple(mid + fwd * lw * 0.6), tuple(mid - fwd * lw * 0.6), tuple(tip)]
                fs.append((b0, b0 + 1, b0 + 2, b0 + 3)); fs.append((b0 + 3, b0 + 2, b0 + 4))
        return mesh_from(vs, fs, m, "frond", True)
    for i in range(segs + 1):
        t = i / segs
        p = spine(t)
        w = width * math.sin(math.pi * min(1.0, t * 1.1 + 0.05))
        vs.append(tuple(p - side * w + Vector((0, 0, -w * 0.25))))
        vs.append(tuple(p))
        vs.append(tuple(p + side * w + Vector((0, 0, -w * 0.25))))
    for i in range(segs):
        a = i * 3
        fs.append((a, a + 1, a + 4, a + 3)); fs.append((a + 1, a + 2, a + 5, a + 4))
    o = mesh_from(vs, fs, m, "frond", True)
    return o

def m_palm(variant):
    reset(); rnd = random.Random(100 + variant)
    H = 6.0 + variant * 1.2
    lean = rnd.uniform(0.6, 1.4)
    pts = []
    for i in range(14):
        t = i / 13
        pts.append((math.sin(t * 1.4) * lean, 0.2 * math.sin(t * 2.0), t * H))
    tube_path(pts, 0.22, BARK(), 12, "trunk", taper=lambda t: (1.45 - 1.6 * t) if t < 0.2 else (1.15 - 0.5 * t))
    # trunk rings (leaf scars)
    for i in range(1, 13):
        t = i / 13
        p = pts[i]
        torus(0.2 * (1.15 - 0.5 * t) + 0.02, 0.028, p, (0, -math.atan2(lean * 1.4 * math.cos(t * 1.4), H), 0), BARK(), maj=12, mn=4)
    # root flare
    for k in range(7):
        a = k / 7 * 2 * math.pi + rnd.uniform(-0.2, 0.2)
        tube_path([(math.cos(a) * 0.12, math.sin(a) * 0.12, 0.45), (math.cos(a) * 0.3, math.sin(a) * 0.3, 0.08), (math.cos(a) * 0.42, math.sin(a) * 0.42, -0.1)],
                  0.06, BARK(), 6, "root", taper=lambda t: 1.0 - 0.6 * t)
    top = Vector(pts[-1])
    # crown shaft
    sphere(0.26, (top.x, top.y, top.z - 0.15), (1, 1, 1.4), FLAT("crown", (0.42, 0.4, 0.22), 0.9), 12, 8)
    n = 13
    for k in range(n):
        a = k / n * 2 * math.pi + rnd.uniform(-0.15, 0.15)
        up = k % 2
        _frond(top, a, rnd.uniform(2.7, 3.5) - up * 0.4, rnd.uniform(1.4, 2.2) - up * 0.7, LEAF(k % 3), 16, 0.42, 0.42 + up * 0.15, leaflets=22)
    # dry hanging fronds
    dry = mat("dryleaf", "leaf", (0.55, 0.45, 0.25), 0.9, seed=41)
    for k in range(3):
        a = rnd.uniform(0, 2 * math.pi)
        _frond((top.x, top.y, top.z - 0.3), a, 2.2, 3.2, dry, 10, 0.3, 0.05, leaflets=14)
    for k in range(6):
        a = k / 6 * 2 * math.pi + 0.3
        sphere(0.15, (top.x + math.cos(a) * 0.24, top.y + math.sin(a) * 0.24, top.z - 0.32 - (k % 2) * 0.1), (1, 1, 1.15), FLAT("coconut", (0.36, 0.25, 0.14), 0.8), 10, 8)
    everything_joined("palm%d" % variant); export("palm%d" % variant)

def m_rock(variant):
    reset(); rnd = random.Random(200 + variant)
    o = sphere(1.0, (0, 0, 0), (1.3 + rnd.random() * 0.5, 1.0 + rnd.random() * 0.4, 0.7 + rnd.random() * 0.3), STONE(variant), ico=3, smooth=False)
    me = o.data
    for v in me.vertices:
        n = v.co.normalized()
        f = 1 + 0.18 * math.sin(n.x * 5 + variant) * math.cos(n.y * 4) + rnd.uniform(-0.06, 0.06)
        v.co *= f
        if v.co.z < -0.2: v.co.z = -0.2 - (v.co.z + 0.2) * 0.2
    _uv(o, "cube", 1.0)
    everything_joined("rock%d" % variant, (0, 0, 0)); export("rock%d" % variant)

def m_bush(berries):
    reset(); rnd = random.Random(300 + berries)
    for k in range(7):
        a = rnd.random() * 6.28
        r = rnd.uniform(0.0, 0.45)
        sphere(rnd.uniform(0.35, 0.55), (math.cos(a) * r, math.sin(a) * r, 0.4 + rnd.uniform(0, 0.3)), (1, 1, 0.8), LEAF(k % 3), ico=2, smooth=False)
    if berries:
        for k in range(14):
            a = rnd.random() * 6.28; z = rnd.uniform(0.3, 0.9)
            sphere(0.06, (math.cos(a) * 0.65, math.sin(a) * 0.65, z), m=FLAT("berry", (0.75, 0.08, 0.2), 0.4), seg=8, ring=6)
    everything_joined("bush" if not berries else "bush_berry"); export("bush" if not berries else "bush_berry")

def m_grass():
    reset(); rnd = random.Random(7)
    for k in range(14):
        a = rnd.random() * 6.28; r = rnd.random() * 0.4
        x, y = math.cos(a) * r, math.sin(a) * r
        h = rnd.uniform(0.3, 0.6); lean = rnd.uniform(-0.2, 0.2)
        mesh_from([(x - 0.04, y, 0), (x + 0.04, y, 0), (x + lean, y + lean * 0.5, h)], [(0, 1, 2)], LEAF(k % 3), "g")
    everything_joined("grass"); export("grass")

def m_driftlog():
    reset()
    cyl(0.25, 2.5, (0, 0, 0), (0, math.pi / 2, 0), m=LOG(), verts=10)
    cyl(0.06, 0.5, (0.4, 0.1, 0.25), (0.8, 0, 0), m=LOG(), verts=6)
    everything_joined("driftlog"); export("driftlog")

# ================================================================ CREATURES

def _loft(profile, length, m, n=14, name="body", squash=(1.0, 1.0), axis_off=None):
    """Loft along +Y. profile(t)->(radius_x, radius_z, z_offset). t in [0,1] from tail(0) to nose(1)."""
    rings = len(profile)
    vs, fs = [], []
    for j, (rx, rz, zo) in enumerate(profile):
        y = -length / 2 + length * j / (rings - 1)
        for i in range(n):
            a = i / n * 2 * math.pi
            vs.append((math.cos(a) * rx, y, math.sin(a) * rz + zo))
    for j in range(rings - 1):
        for i in range(n):
            i2 = (i + 1) % n
            fs.append((j * n + i, (j + 1) * n + i, (j + 1) * n + i2, j * n + i2))
    vs.append((0, -length / 2 - 0.01, profile[0][2])); vs.append((0, length / 2 + 0.01, profile[-1][2]))
    t0, t1 = len(vs) - 2, len(vs) - 1
    for i in range(n):
        fs.append((t0, i, (i + 1) % n)) if False else fs.append((t0, (i + 1) % n, i))
        fs.append((t1, (rings - 1) * n + i, (rings - 1) * n + (i + 1) % n))
    o = mesh_from(vs, fs, None, name, True)
    o.data.materials.append(m if not isinstance(m, tuple) else m[0])
    if isinstance(m, tuple):  # belly material
        o.data.materials.append(m[1])
        for p in o.data.polygons:
            if p.center.z < -0.02 + (profile[0][2] if False else 0) and p.normal.z < -0.15:
                p.material_index = 1
    return o

def _fin(pts, thick, m, name="fin"):
    # pts: 3D triangle/quad outline in XZ or YZ; extrude by thickness along normal X
    vs = [(p[0] - thick, p[1], p[2]) for p in pts] + [(p[0] + thick, p[1], p[2]) for p in pts]
    n = len(pts)
    fs = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    for i in range(n):
        i2 = (i + 1) % n
        fs.append((i, n + i, n + i2, i2))
    return mesh_from(vs, fs, m, name, False)

def m_shark():
    reset()
    top = FLAT("shark_top", (0.32, 0.38, 0.44), 0.5)
    belly = FLAT("shark_belly", (0.86, 0.87, 0.85), 0.5)
    prof = []
    rings = 16
    for j in range(rings):
        t = j / (rings - 1)
        r = math.sin(min(1, t * 1.05) * math.pi) ** 0.8 * 0.42 + 0.03
        if t > 0.85: r *= 1 - (t - 0.85) * 2.5
        prof.append((r * 0.85, r, 0.0))
    _loft(prof, 3.2, (top, belly), 16, "body")
    _fin([(0, -0.1, 0.35), (0, 0.4, 0.35), (0, -0.25, 1.0)], 0.03, top, "dorsal")
    _fin([(0, -1.5, 0.0), (0, -1.75, 0.65), (0, -1.95, 0.7), (0, -1.75, 0.0), (0, -1.95, -0.45), (0, -1.75, -0.4)], 0.025, top, "tail")
    for s in (-1, 1):
        f = _paddle([(0.0, 0.6), (0.0, 0.25), (0.75, -0.05), (0.62, 0.12)], 0.0, 0.018, top)
        for v in f.data.vertices:
            dx = v.co.x
            v.co.x = s * (0.28 + dx); v.co.z += -0.12 - dx * 0.35
        sphere(0.035, (s * 0.2, 1.25, 0.08), m=FLAT("eye", (0.02, 0.02, 0.02), 0.2), seg=8, ring=6)
    # gills
    for s in (-1, 1):
        for k in range(4):
            box((0.01, 0.015, 0.18), (s * 0.33, 0.85 - k * 0.07, 0.0), m=FLAT("gill", (0.2, 0.22, 0.25)), bevel=0)
    everything_joined("shark"); export("shark")

def m_fish():
    reset()
    top = FLAT("fish_top", (0.25, 0.45, 0.55), 0.4, 0.2)
    belly = FLAT("fish_belly", (0.85, 0.82, 0.7), 0.4, 0.2)
    prof = []
    for j in range(10):
        t = j / 9
        r = math.sin(t * math.pi) ** 0.7 * 0.09 + 0.01
        prof.append((r * 0.5, r, 0))
    _loft(prof, 0.45, (top, belly), 10, "body")
    _fin([(0, -0.22, 0), (0, -0.32, 0.1), (0, -0.32, -0.1)], 0.005, top, "tail")
    _fin([(0, 0.05, 0.08), (0, -0.08, 0.08), (0, -0.05, 0.14)], 0.004, top, "dorsal")
    everything_joined("fish"); export("fish")

def m_boar():
    reset()
    fur = mat("boar_fur", "cloth", (0.34, 0.25, 0.18), 0.95, seed=501)
    dark = FLAT("boar_dark", (0.17, 0.12, 0.09), 0.95)
    # body: loft from rump (t=0) to shoulders (t=1); high shoulders, lower rump like a real boar
    prof = []
    for j in range(12):
        t = j / 11
        r = 0.16 + 0.3 * math.sin(min(1.0, t * 1.08 + 0.03) * math.pi) ** 0.55
        rz = r * (1.05 + 0.15 * t)
        prof.append((r * 0.78, rz, 0.02 * t))
    body = _loft(prof, 1.25, fur, 16, "bodyl")
    body.location = (0, -0.02, 0.78)
    # bristle ridge along the back
    rnd = random.Random(7)
    for k in range(14):
        y = -0.45 + k * 0.08
        h = 0.05 + 0.06 * (k / 13)
        tt = min(1.0, max(0.0, (y + 0.645) / 1.25))
        rr = 0.16 + 0.3 * math.sin(min(1.0, tt * 1.08 + 0.03) * math.pi) ** 0.55
        cyl(0.03, h, (0, y, 0.78 + 0.02 * tt + rr * (1.05 + 0.15 * tt) + h * 0.25), (rnd.uniform(-0.5, -0.3), 0, 0), m=dark, verts=4, r2=0.004)
    sphere(0.3, (0, 0.05, 0.62), (0.9, 1.6, 0.6), dark, 12, 8)
    everything_joined("body")
    # head: wedge-shaped skull -> snout with disc
    hp = []
    for j in range(9):
        t = j / 8
        r = 0.27 * (1 - t * 0.62)
        hp.append((r * 0.85, r * 1.05, -0.06 * t))
    hd = _loft(hp, 0.62, fur, 14, "headl")
    hd.location = (0, 0.86, 0.86); hd.rotation_euler = (-0.28, 0, 0)
    cyl(0.085, 0.05, (0, 1.17, 0.73), (math.pi / 2 - 0.28, 0, 0), m=FLAT("snout", (0.62, 0.42, 0.38), 0.6), verts=14)
    for s in (-1, 1):
        sphere(0.018, (s * 0.035, 1.2, 0.74), m=FLAT("nostril", (0.1, 0.05, 0.05), 0.5), seg=6, ring=4)
        cyl(0.022, 0.17, (s * 0.075, 1.08, 0.72), (-1.1, s * 0.5, 0), m=FLAT("tusk", (0.95, 0.92, 0.82), 0.4), verts=6, r2=0.004)
        sphere(0.026, (s * 0.13, 0.93, 0.95), m=FLAT("eye", (0.02, 0.02, 0.02), 0.2), seg=8, ring=6)
        e = _fin([(0, 0, 0), (0, -0.06, 0.17), (0, -0.12, 0.02)], 0.012, dark, "ear")
        e.location = (s * 0.17, 0.78, 1.04); e.rotation_euler = (0.2, s * 0.5, s * 0.35)
    hd2 = join([o for o in bpy.context.scene.objects if o.name != "body"], "head")
    set_origin(hd2, (0, 0.6, 0.85)); hd2.location = (0, 0.6, 0.85)
    for nm, x, y in (("leg_fl", 0.19, 0.38), ("leg_fr", -0.19, 0.38), ("leg_bl", 0.18, -0.42), ("leg_br", -0.18, -0.42)):
        up = cyl(0.1, 0.32, (x, y, 0.5), m=fur, verts=10, r2=0.06)
        lo = cyl(0.05, 0.3, (x, y + 0.02, 0.2), m=dark, verts=8, r2=0.04)
        hf = cyl(0.05, 0.07, (x, y + 0.035, 0.035), m=FLAT("hoof", (0.08, 0.07, 0.06), 0.5), verts=8, r2=0.055)
        lg = join([up, lo, hf], nm)
        set_origin(lg, (x, y, 0.6)); lg.location = (x, y, 0.6)
    tube_path([(0, -0.62, 0.95), (0, -0.72, 0.88), (0, -0.76, 0.72)], 0.022, dark, 5, "tail", taper=lambda t: 1 - 0.5 * t)
    export("boar")

def m_seagull():
    reset()
    white = FLAT("gull_white", (0.95, 0.95, 0.95), 0.6)
    grey = FLAT("gull_grey", (0.55, 0.58, 0.62), 0.6)
    sphere(0.12, (0, 0, 0), (0.8, 2.0, 0.8), white, 12, 8, True, "body")
    sphere(0.08, (0, 0.24, 0.06), m=white, seg=10, ring=8)
    cyl(0.025, 0.08, (0, 0.33, 0.05), (math.pi / 2, 0, 0), m=FLAT("beak", (0.95, 0.75, 0.15), 0.5), verts=6, r2=0.005)
    bd = everything_joined("body")
    for s, nm in ((1, "wing_l"), (-1, "wing_r")):
        w = mesh_from([(0, 0.08, 0), (s * 0.55, 0.0, 0.02), (s * 0.6, -0.1, 0.0), (0, -0.12, 0)], [(0, 1, 2, 3) if s > 0 else (3, 2, 1, 0)], grey, nm)
        sol = w.modifiers.new("s", "SOLIDIFY"); sol.thickness = 0.01
        w.data.materials[0].use_backface_culling = False
    export("seagull")

# ================================================================ PLAYER

def loft_z(rings, m, n=16, name="loft", yoff=0.0):
    """rings: list of (z, rx, ry, y_center)."""
    vs, fs = [], []
    for (z, rx, ry, yc) in rings:
        for i in range(n):
            a = i / n * 2 * math.pi
            vs.append((math.cos(a) * rx, math.sin(a) * ry + yc + yoff, z))
    R = len(rings)
    for j in range(R - 1):
        for i in range(n):
            i2 = (i + 1) % n
            fs.append((j * n + i, j * n + i2, (j + 1) * n + i2, (j + 1) * n + i))
    vs.append((0, rings[0][3] + yoff, rings[0][0])); vs.append((0, rings[-1][3] + yoff, rings[-1][0]))
    b, t = len(vs) - 2, len(vs) - 1
    for i in range(n):
        fs.append((b, (i + 1) % n, i)); fs.append((t, (R - 1) * n + i, (R - 1) * n + (i + 1) % n))
    return mesh_from(vs, fs, m, name, True)

def m_player():
    reset()
    shirt = FLAT("shirt", (0.85, 0.85, 0.85), 0.9)   # tinted per player in game
    pants = FLAT("pants", (0.28, 0.32, 0.42), 0.9)
    skin = SKIN()
    hair = FLAT("hair", (0.22, 0.14, 0.08), 0.9)
    belt = FLAT("belt", (0.32, 0.2, 0.1), 0.7)
    sandal = FLAT("shoe", (0.35, 0.22, 0.12), 0.8)
    def part(name, objs, pivot):
        o = join(objs, name)
        set_origin(o, pivot); o.location = pivot
        return o
    # torso: chest -> waist -> hips
    tor = loft_z([(0.86, 0.17, 0.11, 0.0), (0.95, 0.18, 0.115, 0.0), (1.08, 0.165, 0.11, 0.0), (1.22, 0.19, 0.12, 0.01),
                  (1.36, 0.21, 0.125, 0.0), (1.45, 0.2, 0.115, 0.0), (1.5, 0.13, 0.09, 0.0)], shirt, 16, "tor")
    for p in tor.data.polygons:
        if p.center.z < 0.97: p.material_index = 0
    tor.data.materials.append(pants)
    for p in tor.data.polygons:
        if p.center.z < 0.96: p.material_index = 1
    bl = torus(0.17, 0.02, (0, 0, 0.97), m=belt, maj=20, mn=4)
    bl.scale = (1.06, 0.68, 1); bpy.ops.object.transform_apply(scale=True)
    bk = box((0.06, 0.02, 0.04), (0, 0.118, 0.97), m=METAL(), bevel=0.005)
    part("torso", [tor, bl, bk], (0, 0, 0.9))
    # head
    sk = loft_z([(1.53, 0.05, 0.05, 0.0), (1.56, 0.1, 0.1, 0.01), (1.62, 0.12, 0.125, 0.01), (1.7, 0.125, 0.13, 0.0),
                 (1.78, 0.115, 0.125, -0.005), (1.83, 0.08, 0.09, -0.01), (1.855, 0.02, 0.02, -0.01)], skin, 18, "skull")
    nose = cyl(0.02, 0.05, (0, 0.135, 1.67), (-1.2, 0, 0), m=skin, verts=8, r2=0.012)
    ears = [sphere(0.03, (s * 0.125, 0, 1.69), (0.4, 0.8, 1.2), skin, 8, 6) for s in (-1, 1)]
    eyes = [sphere(0.016, (s * 0.045, 0.12, 1.71), m=FLAT("eye", (0.06, 0.05, 0.05), 0.2), seg=8, ring=6) for s in (-1, 1)]
    brows = [box((0.045, 0.012, 0.01), (s * 0.045, 0.125, 1.738), (0, 0, s * 0.1), m=hair, bevel=0) for s in (-1, 1)]
    hr = loft_z([(1.7, 0.13, 0.135, -0.01), (1.77, 0.132, 0.137, -0.01), (1.83, 0.105, 0.115, -0.015), (1.88, 0.05, 0.06, -0.02)], hair, 18, "hair")
    for v in hr.data.vertices:  # leave the face open
        if v.co.y > 0.09 and v.co.z < 1.76: v.co.z += 0.06
    fringe = box((0.2, 0.05, 0.035), (0, 0.11, 1.785), (-0.3, 0, 0), m=hair, bevel=0.012)
    nk = cyl(0.055, 0.1, (0, 0, 1.52), m=skin, verts=12)
    part("head", [sk, nose, *ears, *eyes, *brows, hr, fringe, nk], (0, 0, 1.5))
    for s, nm in ((1, "arm_l"), (-1, "arm_r")):
        x = s * 0.235
        dl = sphere(0.085, (x - s * 0.01, 0, 1.43), (0.9, 1.0, 0.85), shirt, 12, 8)
        sl = loft_z([(1.45, 0.075, 0.075, 0), (1.38, 0.07, 0.07, 0), (1.3, 0.062, 0.064, 0), (1.27, 0.06, 0.062, 0)], shirt, 12, "sleeve")
        for v in sl.data.vertices: v.co.x += x
        cuff = torus(0.061, 0.01, (x, 0, 1.275), m=shirt, maj=12, mn=4)
        up = cyl(0.05, 0.12, (x, 0, 1.22), m=skin, verts=10, r2=0.046)
        el = sphere(0.046, (x, -0.005, 1.16), m=skin, seg=10, ring=8)
        fo = cyl(0.046, 0.27, (x, 0, 1.03), m=skin, verts=10, r2=0.034)
        palm = box((0.035, 0.075, 0.09), (x, 0.012, 0.86), m=skin, bevel=0.016)
        fing = box((0.03, 0.07, 0.06), (x, 0.022, 0.79), (0.25, 0, 0), m=skin, bevel=0.013)
        th = sphere(0.017, (x, 0.055, 0.86), (1, 1, 2.0), skin, 8, 6)
        wb = torus(0.038, 0.008, (x, 0, 0.915), m=belt, maj=10, mn=4) if s > 0 else torus(0.037, 0.006, (x, 0, 0.915), m=ROPE(), maj=10, mn=4)
        part(nm, [dl, sl, cuff, up, el, fo, palm, fing, th, wb], (x, 0, 1.45))
    # collar and rolled pant cuffs
    col = torus(0.11, 0.022, (0, 0.0, 1.49), (0.12, 0, 0), m=shirt, maj=16, mn=5)
    col.scale = (1.15, 0.85, 1); bpy.ops.object.transform_apply(scale=True)
    t0 = bpy.context.scene.objects["torso"]
    set_origin(col, (0, 0, 0.9)); col.location = (0, 0, 0.9)
    tj = join([t0, col], "torso")
    set_origin(tj, (0, 0, 0.9)); tj.location = (0, 0, 0.9)
    for s, nm in ((1, "leg_l"), (-1, "leg_r")):
        x = s * 0.095
        th = loft_z([(0.92, 0.09, 0.09, 0), (0.8, 0.088, 0.088, 0), (0.62, 0.075, 0.078, 0)], pants, 12, "thigh")
        for v in th.data.vertices: v.co.x += x
        kn = sphere(0.06, (x, 0.005, 0.58), m=skin, seg=10, ring=8)
        sh = cyl(0.058, 0.44, (x, 0, 0.34), m=skin, verts=10, r2=0.042)
        ft = box((0.09, 0.22, 0.05), (x, 0.045, 0.03), m=sandal, bevel=0.02)
        fs = sphere(0.045, (x, 0.07, 0.07), (1, 1.6, 0.6), skin, 10, 8)
        cf = torus(0.078, 0.018, (x, 0, 0.62), m=pants, maj=12, mn=4)
        part(nm, [th, kn, sh, ft, fs, cf], (x, 0, 0.9))
    export("player")

def m_research_table():
    reset()
    box((1.4, 0.8, 0.07), (0, 0, 0.85), m=WOOD(2))
    for x in (-0.62, 0.62):
        for y in (-0.32, 0.32):
            box((0.07, 0.07, 0.85), (x, y, 0.42), m=DARKWOOD())
    box((1.25, 0.06, 0.06), (0, 0.32, 0.25), m=DARKWOOD())
    for k, (x, y, r) in enumerate([(-0.35, 0.05, 0.2), (-0.15, -0.1, -0.3), (0.3, 0.1, 0.5)]):
        box((0.3, 0.22, 0.005), (x, y, 0.89 + k * 0.004), (0, 0, r), m=FLAT("paper", (0.93, 0.89, 0.76), 0.9), bevel=0)
    cyl(0.07, 0.02, (0.35, -0.15, 0.9), (0.1, 0, 0), m=FLAT("glass", (0.7, 0.85, 0.95), 0.1, 0.0), verts=16)
    torus(0.072, 0.01, (0.35, -0.15, 0.905), m=METAL(), maj=16, mn=4)
    cyl(0.012, 0.15, (0.45, -0.22, 0.9), (0, math.pi / 2, 0.6), m=DARKWOOD(), verts=6)
    cyl(0.04, 0.1, (-0.5, -0.25, 0.93), m=FLAT("ink", (0.08, 0.1, 0.2), 0.3), verts=10)
    cyl(0.005, 0.2, (-0.48, -0.24, 1.0), (0.3, 0, 0), m=FLAT("feather", (0.95, 0.95, 0.95)), verts=4)
    everything_joined("research_table"); export("research_table")

def m_motor():
    reset()
    box((0.7, 0.5, 0.5), (0, 0.1, 0.3), m=FLAT("engine", (0.25, 0.32, 0.3), 0.5, 0.6), bevel=0.04)
    box((0.5, 0.4, 0.15), (0, 0.1, 0.62), m=RUST(), bevel=0.02)
    for k in range(5):
        box((0.72, 0.04, 0.03), (0, -0.16 + k * 0.1, 0.56), m=METAL(), bevel=0)
    cyl(0.05, 0.6, (0.25, 0.25, 0.85), m=METAL(), verts=10)
    cyl(0.07, 0.05, (0.25, 0.25, 1.15), m=FLAT("soot", (0.1, 0.1, 0.1)), verts=10)
    cyl(0.04, 0.9, (0, -0.45, 0.1), (math.pi / 2 - 0.4, 0, 0), m=METAL(), verts=8)
    for k in range(3):
        a = k * 2 * math.pi / 3
        b = box((0.05, 0.03, 0.22), (math.cos(a) * 0.12, -0.86, -0.08 + math.sin(a) * 0.12), (0, a, 0), m=FLAT("brass", (0.8, 0.6, 0.25), 0.3, 0.9), bevel=0)
    cyl(0.12, 0.12, (-0.22, 0.32, 0.65), (0, math.pi / 2, 0), m=FLAT("fuel", (0.7, 0.15, 0.1), 0.5), verts=12)
    box((0.9, 0.75, 0.06), (0, 0.1, 0.03), m=DARKWOOD())
    everything_joined("motor"); export("motor")

def m_pickaxe():
    reset()
    cyl(0.022, 0.6, (0, 0.2, 0), (math.pi / 2, 0, 0), m=WOOD(3), verts=8)
    pts = [(0, 0.45, -0.22), (0, 0.5, -0.1), (0, 0.52, 0.0), (0, 0.5, 0.1), (0, 0.45, 0.22)]
    tube_path(pts, 0.03, STONE(0), 6, "head", taper=lambda t: 0.4 + 0.6 * math.sin(math.pi * t))
    torus(0.035, 0.012, (0, 0.47, 0.0), (math.pi / 2, 0, 0), ROPE())
    everything_joined("pickaxe"); export("pickaxe")

def m_ore_rock():
    reset(); rnd = random.Random(250)
    o = sphere(1.0, (0, 0, 0), (1.3, 1.1, 0.8), STONE(1), ico=3, smooth=False)
    for v in o.data.vertices:
        n = v.co.normalized()
        v.co *= 1 + 0.15 * math.sin(n.x * 6) * math.cos(n.y * 5) + rnd.uniform(-0.05, 0.05)
        if v.co.z < -0.2: v.co.z = -0.2
    _uv(o, "cube", 1.0)
    ore = FLAT("ore", (0.55, 0.3, 0.18), 0.45, 0.6)
    for k in range(9):
        a = rnd.random() * 6.28; z = rnd.uniform(0.0, 0.55)
        r = 1.05 * math.sqrt(max(0.05, 1 - (z / 0.8) ** 2))
        sphere(rnd.uniform(0.12, 0.2), (math.cos(a) * r * 1.25, math.sin(a) * r * 1.05, z), m=ore, ico=1, smooth=False)
    everything_joined("ore_rock"); export("ore_rock")

def m_ore():
    reset(); rnd = random.Random(251)
    for k in range(3):
        sphere(0.07, (rnd.uniform(-0.06, 0.06), rnd.uniform(-0.06, 0.06), k * 0.03), m=FLAT("ore", (0.55, 0.3, 0.18), 0.45, 0.6), ico=1, smooth=False)
    everything_joined("ore"); export("ore")

def m_eel():
    reset()
    body = FLAT("eel", (0.32, 0.36, 0.18), 0.5)
    pts = [(0, -1.0 + i * 0.12, 0.05 * math.sin(i * 0.9)) for i in range(18)]
    tube_path(pts, 0.11, body, 10, "eel", taper=lambda t: 0.25 + 0.75 * math.sin(min(1, t * 1.2) * math.pi / 2) * (1 - max(0, t - 0.9) * 4))
    _fin([(0, -0.9, 0.06), (0, 0.6, 0.1), (0, 0.6, 0.16), (0, -0.9, 0.12)], 0.006, FLAT("eelfin", (0.4, 0.42, 0.2)), "fin")
    for s in (-1, 1):
        sphere(0.025, (s * 0.07, 1.0, 0.08), m=FLAT("eye", (0.9, 0.85, 0.2), 0.2), seg=8, ring=6)
    for k in range(4):
        cyl(0.008, 0.04, (0.03 * (k - 1.5), 1.07, 0.0), m=FLAT("tooth", (0.95, 0.95, 0.9)), verts=4, r2=0.0)
    everything_joined("eel"); export("eel")

def m_map_item():
    reset()
    o = cyl(0.04, 0.32, (0, 0, 0), (0, math.pi / 2, 0), m=FLAT("paper", (0.93, 0.89, 0.76), 0.9), verts=12)
    box((0.3, 0.25, 0.004), (0, -0.14, -0.035), m=FLAT("paper", (0.93, 0.89, 0.76), 0.9), bevel=0)
    torus(0.042, 0.008, (0, 0, 0), (0, math.pi / 2, 0), m=FLAT("ribbon", (0.7, 0.15, 0.12)))
    everything_joined("map"); export("map")

# ================================================================ TOOLS (held in right hand, grip at origin, pointing +Y)

def m_hook():
    reset()
    cyl(0.03, 0.45, (0, 0.1, 0), (math.pi / 2, 0, 0), m=PLASTIC((0.2, 0.45, 0.8)), verts=8)
    torus(0.06, 0.02, (0, 0.33, 0.0), (0, math.pi / 2, 0), ROPE())
    pts = [(0, 0.35, 0), (0, 0.5, 0.0), (0, 0.6, 0.06), (0, 0.6, 0.14), (0, 0.52, 0.17)]
    tube_path(pts, 0.012, METAL(), 6, "hook")
    pts2 = [(0, 0.5, 0), (0.08, 0.6, 0.06), (0.08, 0.6, 0.14)]
    tube_path(pts2, 0.012, METAL(), 6, "hook2")
    pts3 = [(0, 0.5, 0), (-0.08, 0.6, 0.06), (-0.08, 0.6, 0.14)]
    tube_path(pts3, 0.012, METAL(), 6, "hook3")
    everything_joined("hook"); export("hook")

def m_hook_head():
    reset()
    pts = [(0, -0.1, 0), (0, 0.05, 0.0), (0, 0.15, 0.06), (0, 0.15, 0.14), (0, 0.07, 0.17)]
    tube_path(pts, 0.015, METAL(), 6, "h1")
    tube_path([(0, 0.05, 0), (0.08, 0.15, 0.06), (0.08, 0.15, 0.14)], 0.015, METAL(), 6, "h2")
    tube_path([(0, 0.05, 0), (-0.08, 0.15, 0.06), (-0.08, 0.15, 0.14)], 0.015, METAL(), 6, "h3")
    everything_joined("hook_head"); export("hook_head")

def m_axe():
    reset()
    cyl(0.025, 0.6, (0, 0.2, 0), (math.pi / 2, 0, 0), m=WOOD(3), verts=8)
    vs = [(-0.015, 0.42, 0.02), (-0.015, 0.52, 0.02), (-0.015, 0.56, 0.2), (-0.015, 0.36, 0.2)]
    o = mesh_from(vs, [(0, 1, 2, 3)], STONE(0), "blade")
    sol = o.modifiers.new("s", "SOLIDIFY"); sol.thickness = 0.04
    torus(0.035, 0.012, (0, 0.47, 0.0), (math.pi / 2, 0, 0), ROPE())
    everything_joined("axe"); export("axe")

def m_hammer():
    reset()
    cyl(0.022, 0.42, (0, 0.13, 0), (math.pi / 2, 0, 0), m=WOOD(3), verts=8)
    box((0.07, 0.08, 0.2), (0, 0.36, 0.03), m=STONE(1))
    torus(0.04, 0.012, (0, 0.33, 0.0), (math.pi / 2, 0, 0), ROPE())
    everything_joined("hammer"); export("hammer")

def m_spear():
    reset()
    cyl(0.02, 1.8, (0, 0.5, 0), (math.pi / 2, 0, 0), m=WOOD(2), verts=8)
    cyl(0.04, 0.25, (0, 1.5, 0), (-math.pi / 2, 0, 0), m=STONE(2), verts=4, r2=0.0)
    torus(0.025, 0.01, (0, 1.38, 0), (math.pi / 2, 0, 0), ROPE())
    everything_joined("spear"); export("spear")

def m_rod():
    reset()
    cyl(0.018, 1.5, (0, 0.6, 0.0), (math.pi / 2, 0, 0), m=WOOD(0), verts=8, r2=0.008)
    cyl(0.05, 0.06, (0.05, 0.1, 0), (0, math.pi / 2, 0), m=PLASTIC((0.8, 0.2, 0.15), "plastic_red"), verts=10)
    everything_joined("rod"); export("rod")

def m_cup():
    reset()
    o = cyl(0.06, 0.13, (0, 0, 0.065), m=PLASTIC((0.85, 0.85, 0.9), "plastic_white"), verts=14, r2=0.07)
    everything_joined("cup"); export("cup")

def m_coconut():
    reset()
    sphere(0.12, (0, 0, 0), (1, 1, 1.1), FLAT("coconut", (0.36, 0.25, 0.14), 0.8), 12, 10)
    everything_joined("coconut"); export("coconut")

def m_stone_item():
    reset()
    sphere(0.1, (0, 0, 0), (1.3, 1, 0.7), STONE(0), ico=2, smooth=False)
    everything_joined("stone_item"); export("stone_item")


# ================================================================ INVENTORY-ONLY ITEMS (also used for icons)

def m_rope_coil():
    reset()
    for k in range(5):
        torus(0.16 - k * 0.0, 0.025, (0, 0, k * 0.045), m=ROPE(), maj=24, mn=6)
    tube_path([(0.16, 0, 0.2), (0.22, 0.05, 0.1), (0.3, 0.1, 0.0)], 0.025, ROPE(), 6)
    everything_joined("rope_coil"); export("rope_coil")

def m_cloth_fold():
    reset()
    for k in range(3):
        box((0.5, 0.35, 0.04), (0, 0, k * 0.045), (0, 0, k * 0.08), m=CLOTH(), bevel=0.015)
    everything_joined("cloth_fold"); export("cloth_fold")

def m_nails():
    reset(); rnd = random.Random(4)
    for k in range(5):
        x, y = rnd.uniform(-0.1, 0.1), rnd.uniform(-0.1, 0.1)
        a = rnd.random() * 6.28
        cyl(0.01, 0.22, (x, y, 0.012), (math.pi / 2, 0, a), m=METAL(), verts=6)
        cyl(0.022, 0.01, (x + math.cos(a) * 0.11, y + math.sin(a) * 0.11, 0.012), (math.pi / 2, 0, a + math.pi / 2), m=METAL(), verts=8)
    everything_joined("nails"); export("nails")

def m_hide():
    reset(); rnd = random.Random(8)
    n = 14; vs = [(0, 0, 0)]
    for i in range(n):
        a = i / n * 2 * math.pi
        r = 0.3 + rnd.uniform(-0.06, 0.06) + (0.08 if i % 4 == 0 else 0)
        vs.append((math.cos(a) * r * 1.2, math.sin(a) * r, rnd.uniform(-0.01, 0.02)))
    fs = [(0, i + 1, (i + 1) % n + 1) for i in range(n)]
    o = mesh_from(vs, fs, FLAT("hide", (0.5, 0.36, 0.24), 0.95), "hide", True)
    sol = o.modifiers.new("s", "SOLIDIFY"); sol.thickness = 0.03
    everything_joined("hide"); export("hide")

def m_seeds():
    reset(); rnd = random.Random(2)
    for k in range(14):
        sphere(0.025, (rnd.uniform(-0.08, 0.08), rnd.uniform(-0.08, 0.08), rnd.uniform(0, 0.04)), (1.4, 1, 0.8), FLAT("seed", (0.72, 0.6, 0.3), 0.7), 8, 6)
    everything_joined("seeds"); export("seeds")

def m_berries():
    reset(); rnd = random.Random(3)
    for k in range(9):
        sphere(0.05, (rnd.uniform(-0.08, 0.08), rnd.uniform(-0.08, 0.08), rnd.uniform(0, 0.08)), m=FLAT("berry", (0.75, 0.08, 0.2), 0.4), seg=10, ring=8)
    for k in range(3):
        a = k * 2.1
        mesh_from([(0, 0, 0.1), (math.cos(a) * 0.12, math.sin(a) * 0.12, 0.14), (math.cos(a + 0.4) * 0.1, math.sin(a + 0.4) * 0.1, 0.12)], [(0, 1, 2)], LEAF(0), "lf")
    everything_joined("berries"); export("berries")

def _steak(name, c1, c2, scale=1.0):
    reset()
    o = sphere(0.18 * scale, (0, 0, 0), (1.3, 0.9, 0.35), FLAT(name + "_a", c1, 0.6), 16, 10)
    sphere(0.05 * scale, (0.12 * scale, 0.05, 0.02), (1, 1, 0.8), FLAT(name + "_b", c2, 0.6), 10, 8)
    cyl(0.025, 0.25 * scale, (-0.22 * scale, 0, 0), (0, math.pi / 2, 0), m=FLAT("bone", (0.93, 0.9, 0.8), 0.6), verts=8)
    everything_joined(name); export(name)

def m_food():
    _steak("meat_raw", (0.78, 0.25, 0.25), (0.95, 0.85, 0.8))
    _steak("meat_cooked", (0.45, 0.24, 0.12), (0.7, 0.5, 0.3))
    _steak("shark_raw", (0.82, 0.62, 0.62), (0.9, 0.85, 0.85), 1.2)
    _steak("shark_cooked", (0.5, 0.33, 0.2), (0.75, 0.6, 0.4), 1.2)
    # cooked fish: reuse fish shape with grilled colour
    reset()
    top = FLAT("fishc_top", (0.55, 0.36, 0.18), 0.6)
    prof = []
    for j in range(10):
        t = j / 9
        r = math.sin(t * math.pi) ** 0.7 * 0.09 + 0.01
        prof.append((r * 0.5, r, 0))
    _loft(prof, 0.45, top, 10, "body")
    _fin([(0, -0.22, 0), (0, -0.32, 0.1), (0, -0.32, -0.1)], 0.005, top, "tail")
    for k in range(3):
        box((0.12, 0.01, 0.2), (0, -0.1 + k * 0.1, 0), (0, 0, 0.4), m=FLAT("grill", (0.15, 0.08, 0.04)), bevel=0)
    everything_joined("fish_cooked"); export("fish_cooked")

def m_bandage():
    reset()
    cyl(0.08, 0.12, (0, 0, 0), m=CLOTH(), verts=16)
    cyl(0.03, 0.125, (0, 0, 0), m=FLAT("bandage_core", (0.85, 0.82, 0.75)), verts=10)
    box((0.12, 0.08, 0.005), (0.1, -0.05, -0.04), (0, 0.3, 0.3), m=CLOTH(), bevel=0)
    everything_joined("bandage"); export("bandage")

def m_cups():
    for name, col in (("cup_salt", (0.25, 0.5, 0.55)), ("cup_fresh", (0.45, 0.75, 1.0))):
        reset()
        cyl(0.06, 0.13, (0, 0, 0.065), m=PLASTIC((0.85, 0.85, 0.9), "plastic_white"), verts=14, r2=0.07)
        cyl(0.067, 0.012, (0, 0, 0.126), m=FLAT(name + "_w", col, 0.1), verts=14)
        everything_joined(name); export(name)

def m_ingot():
    reset()
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.active_object
    o.scale = (0.32, 0.14, 0.08)
    bpy.ops.object.transform_apply(scale=True)
    for v in o.data.vertices:
        if v.co.z > 0: v.co.x *= 0.8; v.co.y *= 0.7
    _finish(o, FLAT("ingot", (0.72, 0.72, 0.75), 0.3, 0.9), False, 0.01)
    everything_joined("ingot"); export("ingot")

def m_metal_tools():
    reset()
    cyl(0.025, 0.65, (0, 0.2, 0), (math.pi / 2, 0, 0), m=DARKWOOD(), verts=8)
    vs = [(-0.012, 0.42, 0.02), (-0.012, 0.56, 0.02), (-0.012, 0.6, 0.24), (-0.012, 0.36, 0.24)]
    o = mesh_from(vs, [(0, 1, 2, 3)], FLAT("steel", (0.78, 0.8, 0.84), 0.25, 1.0), "blade")
    sol = o.modifiers.new("s", "SOLIDIFY"); sol.thickness = 0.03
    cyl(0.035, 0.1, (0, 0.49, 0.0), (math.pi / 2, 0, 0), m=FLAT("steel", (0.78, 0.8, 0.84), 0.25, 1.0), verts=10)
    everything_joined("axe_metal"); export("axe_metal")
    reset()
    cyl(0.02, 1.9, (0, 0.55, 0), (math.pi / 2, 0, 0), m=DARKWOOD(), verts=8)
    cyl(0.045, 0.35, (0, 1.65, 0), (-math.pi / 2, 0, 0), m=FLAT("steel", (0.78, 0.8, 0.84), 0.25, 1.0), verts=4, r2=0.0)
    cyl(0.03, 0.08, (0, 1.47, 0), (math.pi / 2, 0, 0), m=FLAT("steel", (0.78, 0.8, 0.84), 0.25, 1.0), verts=8)
    everything_joined("spear_metal"); export("spear_metal")

def m_smelter():
    reset(); rnd = random.Random(12)
    for ring in range(4):
        z = 0.15 + ring * 0.25
        r = 0.55 - ring * 0.07
        for k in range(10):
            a = k / 10 * 2 * math.pi + ring * 0.3
            sphere(0.14, (math.cos(a) * r, math.sin(a) * r, z), (1.2, 1.0, 0.9), STONE(k % 3), ico=1, smooth=False)
    cyl(0.32, 0.3, (0, 0, 1.15), m=STONE(1), verts=12, r2=0.2)
    box((0.35, 0.2, 0.3), (0, -0.5, 0.3), m=FLAT("ember", (1.0, 0.45, 0.1), 0.6, emit=(1.0, 0.4, 0.1)))
    cyl(0.12, 0.15, (0, 0, 1.35), m=METAL(), verts=12)
    box((1.4, 1.4, 0.05), (0, 0, 0.0), m=STONE(2))
    everything_joined("smelter"); export("smelter")

def m_desalinator():
    reset()
    box((0.9, 0.6, 0.08), (0, 0, 0.04), m=DARKWOOD())
    cyl(0.22, 0.5, (-0.2, 0, 0.33), m=METAL(), verts=16)
    cyl(0.1, 0.06, (-0.2, 0, 0.11), m=FLAT("ember", (1.0, 0.45, 0.1), 0.6, emit=(1.0, 0.4, 0.1)), verts=10)
    tube_path([(-0.2, 0, 0.58), (-0.2, 0, 0.75), (0.15, 0, 0.75), (0.25, 0, 0.45)], 0.025, METAL(), 8)
    cyl(0.1, 0.25, (0.25, 0, 0.2), m=PLASTIC((0.85, 0.85, 0.9), "plastic_white"), verts=12)
    everything_joined("desalinator"); export("desalinator")

def m_net():
    reset()
    for x in (-0.95, 0.95):
        cyl(0.05, 1.4, (x, 0, 0.1), m=LOG(), verts=8)
    cyl(0.035, 2.0, (0, 0, 0.78), (0, math.pi / 2, 0), m=LOG(), verts=8)
    cyl(0.035, 2.0, (0, 0, -0.55), (0, math.pi / 2, 0), m=LOG(), verts=8)
    for i in range(9):
        x = -0.85 + i * 0.2125
        tube_path([(x, 0, 0.78), (x, 0.05, 0.1), (x, 0, -0.55)], 0.008, ROPE(), 4)
    for j in range(6):
        z = -0.5 + j * 0.25
        tube_path([(-0.95, 0.03, z), (0, 0.06, z), (0.95, 0.03, z)], 0.008, ROPE(), 4)
    everything_joined("net"); export("net")

def m_wreck():
    reset(); rnd = random.Random(21)
    # broken hull: ribs and planks, tilted, half sunk
    for i in range(9):
        y = -3.6 + i * 0.9
        pts = []
        for k in range(9):
            a = math.pi * (k / 8)
            pts.append((math.cos(a) * 1.8, y, -math.sin(a) * 1.6 + 1.2))
        if i in (6, 7): pts = pts[:5]
        tube_path(pts, 0.09, DARKWOOD(), 6, "rib")
    for j in range(7):
        a = math.pi * (j + 0.5) / 7
        if j in (2, 3) : continue
        x, z = math.cos(a) * 1.85, -math.sin(a) * 1.65 + 1.2
        L = 7.2 - (2.5 if j > 3 else 0)
        box((0.07, L, 0.38), (x, -3.6 + L / 2, z), (0, a - math.pi / 2, 0), m=WOOD(j), bevel=0.01)
    cyl(0.14, 5.0, (0.2, 0.5, 2.2), (0.3, 0.9, 0), m=LOG(), verts=10)
    for k in range(3):
        box((0.6, 0.6, 0.6), (rnd.uniform(-0.8, 0.8), rnd.uniform(-2.5, 1.5), 0.0), (0, 0, rnd.random()), m=WOOD(2))
    o = everything_joined("wreck")
    o.rotation_euler = (0.15, 0.25, 0.1)
    bpy.ops.object.transform_apply(rotation=True)
    export("wreck")

# ================================================================ REEF & NATURE (milestone 4)

def _branch(base, d, length, r, m, depth, rnd, out):
    end = Vector(base) + Vector(d) * length
    out.append(tube_path([tuple(base), tuple(Vector(base) + Vector(d) * length * 0.5 + Vector((rnd.uniform(-0.03, 0.03), rnd.uniform(-0.03, 0.03), 0))), tuple(end)], r, m, 6, "br", taper=lambda t: 1 - 0.4 * t))
    if depth > 0:
        for k in range(2):
            nd = (Vector(d) + Vector((rnd.uniform(-0.7, 0.7), rnd.uniform(-0.7, 0.7), rnd.uniform(0.1, 0.5)))).normalized()
            _branch(end, nd, length * 0.7, r * 0.7, m, depth - 1, rnd, out)
    else:
        sphere(r * 1.3, tuple(end), m=m, seg=8, ring=6)

def m_corals():
    cols = [("coral_pink", (0.95, 0.45, 0.55)), ("coral_orange", (0.98, 0.55, 0.2)), ("coral_purple", (0.55, 0.3, 0.75))]
    for i, (n, c) in enumerate(cols):
        reset(); rnd = random.Random(400 + i)
        m = FLAT(n, c, 0.7)
        out = []
        for k in range(3):
            a = k * 2.1
            _branch((math.cos(a) * 0.1, math.sin(a) * 0.1, 0), (math.cos(a) * 0.3, math.sin(a) * 0.3, 1), 0.35, 0.05, m, 2, rnd, out)
        everything_joined("coral_branch%d" % i); export("coral_branch%d" % i)
    reset(); rnd = random.Random(410)
    o = sphere(0.45, (0, 0, 0.15), (1.2, 1.1, 0.7), FLAT("coral_brain", (0.85, 0.75, 0.45), 0.8), ico=4, smooth=True)
    for v in o.data.vertices:
        n = v.co.normalized()
        v.co *= 1 + 0.06 * math.sin(n.x * 30 + math.sin(n.y * 12) * 3) 
        if v.co.z < 0: v.co.z = 0
    everything_joined("coral_brain"); export("coral_brain")
    reset(); rnd = random.Random(411)
    vs = [(0, 0, 0)]; fs = []
    n = 12
    for i in range(n + 1):
        a = -1.1 + 2.2 * i / n
        r = 0.7 + rnd.uniform(-0.1, 0.1)
        vs.append((math.sin(a) * r, rnd.uniform(-0.04, 0.04), math.cos(a) * r))
    for i in range(n): fs.append((0, i + 1, i + 2))
    o = mesh_from(vs, fs, FLAT("coral_fan", (0.75, 0.2, 0.45), 0.8), "fan", True)
    o.data.materials[0].use_backface_culling = False
    s2 = o.modifiers.new("s", "SOLIDIFY"); s2.thickness = 0.02
    everything_joined("coral_fan"); export("coral_fan")

def m_kelp():
    reset(); rnd = random.Random(420)
    m = mat("kelp", "leaf", (0.35, 0.45, 0.15), 0.6, seed=420)
    for k in range(4):
        x, y = rnd.uniform(-0.3, 0.3), rnd.uniform(-0.3, 0.3)
        H = rnd.uniform(3.0, 6.0)
        vs, fs = [], []
        seg = 14
        for i in range(seg + 1):
            t = i / seg
            z = t * H
            ox = math.sin(t * 5 + k) * 0.25
            w = 0.12 * (1 - t * 0.6)
            vs.append((x + ox - w, y, z)); vs.append((x + ox + w, y + 0.02, z))
        for i in range(seg):
            fs.append((i * 2, i * 2 + 1, i * 2 + 3, i * 2 + 2))
        o = mesh_from(vs, fs, m, "kelp", True)
        o.rotation_euler = (0, 0, rnd.random() * 3)
    m.use_backface_culling = False
    everything_joined("kelp"); export("kelp")

def m_starfish():
    reset()
    vs = [(0, 0, 0.03)]; fs = []
    n = 10
    for i in range(n):
        a = i / n * 2 * math.pi
        r = 0.16 if i % 2 == 0 else 0.06
        vs.append((math.cos(a) * r, math.sin(a) * r, 0.0))
    for i in range(n): fs.append((0, i + 1, (i + 1) % n + 1))
    o = mesh_from(vs, fs, FLAT("starfish", (0.95, 0.45, 0.2), 0.7), "star", True)
    s2 = o.modifiers.new("s", "SOLIDIFY"); s2.thickness = 0.025
    everything_joined("starfish"); export("starfish")

def m_shell():
    reset()
    vs, fs = [], []
    n, rings = 14, 10
    for j in range(rings + 1):
        t = j / rings
        for i in range(n):
            a = -1.3 + 2.6 * i / (n - 1)
            r = 0.13 * math.sin(t * math.pi * 0.95 + 0.1)
            vs.append((math.sin(a) * r * 1.0, -0.1 + t * 0.2, math.cos(a) * r * 0.5 + 0.01 * math.sin(i * 1.5)))
    for j in range(rings):
        for i in range(n - 1):
            fs.append((j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i))
    o = mesh_from(vs, fs, FLAT("shell", (0.95, 0.85, 0.75), 0.4), "shell", True)
    o.data.materials[0].use_backface_culling = False
    s2 = o.modifiers.new("s", "SOLIDIFY"); s2.thickness = 0.01
    everything_joined("shell"); export("shell")

def m_crab():
    reset()
    shell = FLAT("crab", (0.85, 0.3, 0.15), 0.5)
    sphere(0.14, (0, 0, 0.1), (1.3, 1.0, 0.45), shell, 14, 10)
    for s in (-1, 1):
        cyl(0.012, 0.06, (s * 0.04, 0.12, 0.17), m=shell, verts=6)
        sphere(0.018, (s * 0.04, 0.12, 0.2), m=FLAT("eye", (0.05, 0.05, 0.05), 0.2), seg=8, ring=6)
        tube_path([(s * 0.13, 0.08, 0.1), (s * 0.22, 0.16, 0.12), (s * 0.18, 0.24, 0.1)], 0.025, shell, 6, "arm")
        sphere(0.045, (s * 0.17, 0.27, 0.1), (1.0, 1.4, 0.7), shell, 10, 8)
        for k in range(3):
            y = 0.05 - k * 0.06
            tube_path([(s * 0.14, y, 0.08), (s * 0.24, y - 0.02, 0.12), (s * 0.3, y - 0.03, 0.0)], 0.012, shell, 5, "leg")
    everything_joined("crab"); export("crab")

def m_sapling():
    reset(); rnd = random.Random(430)
    tube_path([(0, 0, 0), (0.05, 0, 0.6), (0.08, 0.02, 1.2)], 0.05, BARK(), 8, "trunk", taper=lambda t: 1 - 0.5 * t)
    for k in range(6):
        a = k / 6 * 2 * math.pi
        _frond((0.08, 0.02, 1.2), a, 0.9, 0.5, LEAF(k % 3), 8, 0.18, 0.4)
    everything_joined("sapling"); export("sapling")

def m_stick():
    reset()
    cyl(0.025, 0.9, (0, 0, 0), (0, math.pi / 2, 0), m=LOG(), verts=7, r2=0.018)
    cyl(0.012, 0.15, (0.15, 0.04, 0), (0, math.pi / 2, 0.6), m=LOG(), verts=5)
    everything_joined("stick"); export("stick")

def m_vine():
    reset()
    pts = [(math.cos(i * 0.7) * 0.12, math.sin(i * 0.7) * 0.12, i * 0.02) for i in range(24)]
    tube_path(pts, 0.015, FLAT("vine", (0.35, 0.45, 0.18), 0.8), 6, "vine")
    for k in range(5):
        p = pts[k * 4]
        mesh_from([p, (p[0] + 0.06, p[1], p[2] + 0.03), (p[0] + 0.03, p[1] + 0.05, p[2] + 0.05)], [(0, 1, 2)], LEAF(0), "lf")
    everything_joined("vine"); export("vine")

def m_knife():
    reset()
    cyl(0.02, 0.18, (0, 0.0, 0), (math.pi / 2, 0, 0), m=LOG(), verts=8)
    for k in range(3): torus(0.022, 0.006, (0, -0.05 + k * 0.04, 0), (math.pi / 2, 0, 0), FLAT("vine", (0.35, 0.45, 0.18), 0.8), maj=10, mn=4)
    vs = [(-0.008, 0.09, -0.015), (-0.008, 0.09, 0.025), (-0.008, 0.3, 0.0)]
    o = mesh_from(vs, [(0, 1, 2)], FLAT("flint", (0.25, 0.25, 0.28), 0.3), "blade")
    s2 = o.modifiers.new("s", "SOLIDIFY"); s2.thickness = 0.016
    everything_joined("knife"); export("knife")

def m_hanging_vine():
    reset(); rnd = random.Random(440)
    for k in range(5):
        x = rnd.uniform(-0.4, 0.4); y = rnd.uniform(-0.4, 0.4)
        L = rnd.uniform(1.5, 3.0)
        tube_path([(x, y, 0), (x + 0.05, y, -L * 0.5), (x - 0.03, y + 0.04, -L)], 0.02, FLAT("vine", (0.35, 0.45, 0.18), 0.8), 6, "v")
        for j in range(4):
            z = -L * (j + 0.5) / 4
            mesh_from([(x, y, z), (x + 0.09, y, z - 0.04), (x + 0.04, y + 0.06, z - 0.09)], [(0, 1, 2)], LEAF(j % 3), "lf")
    everything_joined("hanging_vine"); export("hanging_vine")

# ================================================================ MILESTONE 5: DEEP WATER
def _displace(o, amp, freq, seed=0, along_normal=True):
    from mathutils import noise
    off = Vector((seed * 13.1, seed * 7.7, seed * 3.3))
    for v in o.data.vertices:
        n = noise.noise(v.co * freq + off)
        n2 = noise.noise(v.co * freq * 3.1 + off)
        d = v.normal if along_normal else v.co.normalized()
        v.co += d * (n * amp + n2 * amp * 0.35)

def _boolean(o, cutter, op="DIFFERENCE"):
    md = o.modifiers.new("b", "BOOLEAN"); md.operation = op; md.object = cutter; md.solver = "EXACT"
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=md.name)
    bpy.data.objects.remove(cutter, do_unlink=True)

def m_sea_cave():
    reset(); rnd = random.Random(500)
    rockm = mat("cave_rock", "stone", (0.36, 0.38, 0.36), 0.95, seed=500)
    floorm = mat("cave_sand", "stone", (0.62, 0.58, 0.48), 0.95, seed=501)
    outer = sphere(1.0, (0, 0, 0), (8.0, 7.0, 5.4), rockm, ico=4)
    _displace(outer, 0.9, 0.28, 1)
    inner = sphere(1.0, (0, 0, 0.2), (6.2, 5.2, 3.9), rockm, ico=4)
    _displace(inner, 0.45, 0.35, 2)
    _boolean(outer, inner)
    door = cyl(2.3, 6.0, (0, 6.0, 1.6), (math.pi / 2, 0, 0), rockm, verts=20)
    for v in door.data.vertices:
        v.co.x *= 1.0 + 0.12 * math.sin(v.co.y * 3 + 1)
    _boolean(outer, door)
    cutter = box((30, 30, 10), (0, 0, -8.0), m=rockm, bevel=0)
    _boolean(outer, cutter)
    # sandy floor slab and skirt down into the seabed
    fl = cyl(6.6, 3.0, (0, 0, -1.5), m=floorm, verts=28)
    sk = cyl(8.2, 3.0, (0, 0, -4.4), m=rockm, verts=28, r2=7.6)
    parts = [outer, fl, sk]
    # stalactites
    for k in range(9):
        a = rnd.random() * 2 * math.pi; r = rnd.uniform(0.5, 4.2)
        x, y = math.cos(a) * r, math.sin(a) * r * 0.8
        q = 1 - (x / 6.2) ** 2 - (y / 5.2) ** 2
        if q <= 0.05: continue
        top = 0.2 + 3.9 * math.sqrt(q) + 0.4
        L = rnd.uniform(0.6, 1.6)
        parts.append(cyl(rnd.uniform(0.18, 0.32), L, (x, y, top - L / 2), (math.pi, 0, 0), rockm, verts=7, r2=0.02))
    # boulders on the floor
    for k in range(5):
        a = rnd.random() * 2 * math.pi; r = rnd.uniform(3.6, 5.0)
        b = sphere(rnd.uniform(0.4, 0.8), (math.cos(a) * r, math.sin(a) * r * 0.85, 0.1), (1.2, 1.0, 0.7), rockm, ico=2)
        parts.append(b)
    for o in parts:
        for p in o.data.polygons: p.use_smooth = False
        _uv(o, "cube", 0.5)
    everything_joined("sea_cave"); export("sea_cave")

def m_anemones():
    for i, (c, e) in enumerate([((0.2, 0.8, 0.9), (0.2, 0.9, 1.0)), ((0.95, 0.4, 0.7), (1.0, 0.35, 0.7))]):
        reset(); rnd = random.Random(510 + i)
        body = FLAT("anem_body%d" % i, (0.55, 0.35, 0.3), 0.7)
        tip = FLAT("anem_tip%d" % i, c, 0.4, emit=e)
        cyl(0.12, 0.18, (0, 0, 0.09), m=body, verts=10, r2=0.15)
        for k in range(18):
            a = k / 18 * 2 * math.pi + rnd.uniform(-0.1, 0.1)
            rr = 0.11 + rnd.uniform(0, 0.03)
            L = rnd.uniform(0.18, 0.32)
            p0 = (math.cos(a) * rr, math.sin(a) * rr, 0.17)
            p1 = (math.cos(a) * (rr + L * 0.5), math.sin(a) * (rr + L * 0.5), 0.17 + L * 0.6)
            tube_path([p0, p1], 0.016, tip, 5, "t", taper=lambda t: 1 - 0.7 * t)
        everything_joined("anemone%d" % i); export("anemone%d" % i)

def _shell_half(r, m, flip=1, open_ang=0.0, loc=(0, 0, 0), ripple=10):
    vs, fs = [], []
    n, rings = 16, 8
    for j in range(rings + 1):
        t = j / rings
        for i in range(n):
            a = i / n * 2 * math.pi
            rr = r * t
            x = math.cos(a) * rr * 1.15; y = math.sin(a) * rr
            z = flip * (0.35 * r * (1 - t * t) + 0.012 * math.sin(a * ripple))
            vs.append((x, y, z))
    for j in range(rings):
        for i in range(n):
            i2 = (i + 1) % n
            fs.append((j * n + i, j * n + i2, (j + 1) * n + i2, (j + 1) * n + i))
    o = mesh_from(vs, fs, m, "sh", True)
    o.data.materials[0].use_backface_culling = False
    s2 = o.modifiers.new("s", "SOLIDIFY"); s2.thickness = 0.012
    o.rotation_euler = (0, open_ang, 0)
    o.location = loc
    return o

def m_oysters():
    shellm = lambda: mat("oyster_shell", "stone", (0.55, 0.53, 0.48), 0.8, seed=520)
    nacre = lambda: FLAT("nacre", (0.9, 0.88, 0.92), 0.25, 0.3)
    pearlm = lambda: FLAT("pearl", (0.97, 0.95, 0.92), 0.12, 0.25)
    # single oyster (item)
    reset()
    _shell_half(0.1, shellm(), 1)
    _shell_half(0.1, shellm(), -1)
    everything_joined("oyster"); export("oyster")
    # pearl (item)
    reset()
    sphere(0.035, (0, 0, 0.035), m=pearlm(), seg=14, ring=10)
    everything_joined("pearl"); export("pearl")
    # oyster bed (seabed resource)
    reset(); rnd = random.Random(521)
    sphere(0.4, (0, 0, -0.05), (1.3, 1.0, 0.45), mat("bed_rock", "stone", (0.42, 0.44, 0.4), 0.95, seed=522), ico=2)
    for k in range(5):
        a = k / 5 * 2 * math.pi + rnd.uniform(-0.3, 0.3)
        r = rnd.uniform(0.15, 0.35)
        x, y = math.cos(a) * r, math.sin(a) * r
        sz = rnd.uniform(0.1, 0.15)
        o1 = _shell_half(sz, shellm(), -1, 0, (x, y, 0.14))
        o2 = _shell_half(sz, shellm() if k else nacre(), 1, -0.5 if k == 0 else 0.0, (x, y, 0.14))
        o1.rotation_euler = (0, 0, a); o2.rotation_euler = (0, -0.5 if k == 0 else 0.0, a)
        if k == 0:
            sphere(0.03, (x, y, 0.16), m=pearlm(), seg=10, ring=8)
    everything_joined("oyster_bed"); export("oyster_bed")

def m_sea_cucumber():
    reset(); rnd = random.Random(530)
    m = mat("seacuke", "stone", (0.42, 0.27, 0.2), 0.6, seed=530)
    pts = [(0, -0.2 + i * 0.04, 0.05 + 0.01 * math.sin(i * 0.9)) for i in range(11)]
    tube_path(pts, 0.055, m, 10, "body", taper=lambda t: 0.6 + 0.4 * math.sin(t * math.pi))
    for k in range(16):
        i = rnd.randrange(1, 10); a = rnd.uniform(0.2, math.pi - 0.2)
        p = pts[i]
        cyl(0.012, 0.03, (p[0] + math.cos(a) * 0.05, p[1], p[2] + math.sin(a) * 0.05), (0, math.pi / 2 - a, 0), m, verts=5, r2=0.002)
    everything_joined("sea_cucumber"); export("sea_cucumber")

def m_dive_gear():
    # air tank
    reset()
    yel = FLAT("tank_yellow", (0.95, 0.72, 0.12), 0.35, 0.4)
    cyl(0.09, 0.5, (0, 0, 0.25), m=yel, verts=20)
    sphere(0.09, (0, 0, 0.5), (1, 1, 0.6), yel, 16, 8)
    sphere(0.09, (0, 0, 0.0), (1, 1, 0.4), yel, 16, 8)
    cyl(0.025, 0.08, (0, 0, 0.58), m=METAL(), verts=10)
    cyl(0.018, 0.08, (0.03, 0, 0.61), (0, math.pi / 2, 0), m=METAL(), verts=8)
    torus(0.042, 0.006, (0, 0, 0.61), m=FLAT("knob", (0.1, 0.1, 0.1), 0.5), maj=12, mn=4)
    for z in (0.12, 0.38): torus(0.093, 0.01, (0, 0, z), m=FLAT("strap", (0.08, 0.08, 0.1), 0.8), maj=20, mn=4)
    everything_joined("air_tank"); export("air_tank")
    # flippers
    reset()
    blue = FLAT("fin_blue", (0.12, 0.38, 0.85), 0.45)
    dark = FLAT("fin_dark", (0.06, 0.08, 0.12), 0.6)
    for s in (-1, 1):
        x0 = s * 0.1
        vs = [(x0 - 0.05, 0.0, 0), (x0 + 0.05, 0.0, 0), (x0 + 0.1, 0.42, 0), (x0 - 0.1, 0.42, 0)]
        o = mesh_from(vs, [(0, 1, 2, 3)], blue, "fin")
        o.modifiers.new("s", "SOLIDIFY").thickness = 0.012
        sphere(0.05, (x0, 0.02, 0.03), (1.0, 1.6, 0.6), dark, 12, 8)
    everything_joined("flippers"); export("flippers")
    # dive lamp
    reset()
    body = FLAT("lamp_body", (0.15, 0.16, 0.18), 0.4, 0.5)
    cyl(0.035, 0.22, (0, 0, 0), (math.pi / 2, 0, 0), m=body, verts=16)
    cyl(0.05, 0.06, (0, 0.13, 0), (math.pi / 2, 0, 0), m=FLAT("lamp_ring", (0.95, 0.72, 0.12), 0.4, 0.3), verts=16, r2=0.04)
    cyl(0.044, 0.01, (0, 0.165, 0), (math.pi / 2, 0, 0), m=FLAT("lamp_glass", (1.0, 0.95, 0.7), 0.1, emit=(1.0, 0.95, 0.7)), verts=16)
    box((0.02, 0.05, 0.02), (0, 0.0, 0.04), m=FLAT("lamp_btn", (0.8, 0.1, 0.1), 0.5))
    everything_joined("dive_lamp"); export("dive_lamp")

def m_treasure_chest():
    reset()
    wd = mat("chest_old", "wood", (0.38, 0.27, 0.17), 0.9, seed=540)
    band = mat("chest_band", "stone", (0.32, 0.4, 0.32), 0.6, 0.5, seed=541)
    box((0.8, 0.5, 0.42), (0, 0, 0.21), m=wd)
    cyl(0.25, 0.8, (0, 0, 0.42), (0, math.pi / 2, 0), m=wd, verts=14, smooth=False)
    for x in (-0.3, 0.3):
        box((0.05, 0.52, 0.44), (x, 0, 0.22), m=band, bevel=0)
        torus(0.255, 0.025, (x, 0, 0.42), (0, math.pi / 2, 0), band, maj=14, mn=4)
    box((0.1, 0.04, 0.12), (0, -0.26, 0.4), m=FLAT("gold", (0.9, 0.7, 0.2), 0.3, 0.9))
    for k in range(6):
        sphere(0.03, (-0.3 + k * 0.12, -0.15 + (k % 2) * 0.3, 0.68), m=FLAT("barnacle", (0.8, 0.8, 0.75), 0.9), seg=6, ring=4)
    everything_joined("treasure_chest", (0, 0, 0)); export("treasure_chest")

BUILDERS_M5 = [m_sea_cave, m_anemones, m_oysters, m_sea_cucumber, m_dive_gear, m_treasure_chest]

# ================================================================ MILESTONE 6: SEA LIFE
def _paddle(pts, z, thick, m):
    """Flat fin/flipper outline in the XY plane at height z, extruded along Z."""
    n = len(pts)
    vs = [(x, y, z - thick) for x, y in pts] + [(x, y, z + thick) for x, y in pts]
    fs = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    for i in range(n):
        i2 = (i + 1) % n
        fs.append((i, i2, n + i2, n + i))
    o = mesh_from(vs, fs, m, "paddle", False)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False); bpy.ops.object.mode_set(mode="OBJECT")
    return o

def m_ray():
    reset()
    top = mat("ray_top", "stone", (0.42, 0.36, 0.28), 0.6, seed=600)
    belly = FLAT("ray_belly", (0.92, 0.9, 0.86), 0.6)
    # diamond disc: rings along Y, wide in X, thin in Z
    prof = []
    rings = 14
    for j in range(rings):
        t = j / (rings - 1)
        w = (t / 0.55) if t < 0.55 else (1 - (t - 0.55) / 0.45)
        w = max(0.04, w) ** 0.8 * 0.75
        prof.append((w, 0.035 + 0.07 * math.sin(t * math.pi), 0.0))
    o = _loft(prof, 1.0, (top, belly), 14, "disc")
    for v in o.data.vertices:  # wing tips curl down slightly
        v.co.z -= abs(v.co.x) ** 2 * 0.25
    tube_path([(0, -0.5, 0), (0, -0.9, 0.0), (0, -1.4, 0.02)], 0.022, top, 6, "tail", taper=lambda t: 1 - 0.9 * t)
    _fin([(0, -1.0, 0.0), (0, -1.12, 0.07), (0, -1.15, 0.0)], 0.003, top, "spine")
    for sx in (-1, 1):
        sphere(0.022, (sx * 0.08, 0.3, 0.07), m=FLAT("eye", (0.02, 0.02, 0.02), 0.2), seg=8, ring=6)
    everything_joined("ray"); export("ray")

def m_turtle():
    reset()
    shellm = mat("turtle_shell", "stone", (0.38, 0.33, 0.18), 0.5, seed=610)
    skin = mat("turtle_skin", "stone", (0.45, 0.48, 0.32), 0.7, seed=611)
    belly = FLAT("turtle_plastron", (0.85, 0.78, 0.55), 0.7)
    sh = sphere(0.5, (0, 0, 0.05), (0.85, 1.0, 0.38), shellm, ico=3, smooth=False)
    for v in sh.data.vertices:
        if v.co.z < 0.05: v.co.z = 0.05 - (0.05 - v.co.z) * 0.3
    sphere(0.46, (0, 0, 0.02), (0.8, 0.95, 0.12), belly, 16, 8)
    # scutes
    for k, (x, y) in enumerate([(0, 0.2), (0, -0.05), (0, -0.28), (0.22, 0.1), (-0.22, 0.1), (0.22, -0.18), (-0.22, -0.18)]):
        sphere(0.13, (x, y, 0.21 - abs(x) * 0.3 - abs(y) * 0.12), (1.0, 1.1, 0.25), mat("turtle_scute", "stone", (0.45, 0.38, 0.2), 0.45, seed=612), ico=1, smooth=False)
    sphere(0.12, (0, 0.6, 0.05), (0.9, 1.3, 0.8), skin, 12, 8)
    for sx in (-1, 1):
        sphere(0.02, (sx * 0.08, 0.68, 0.1), m=FLAT("eye", (0.02, 0.02, 0.02), 0.2), seg=8, ring=6)
        _paddle([(sx * 0.3, 0.3), (sx * 0.85, 0.05), (sx * 0.95, -0.05), (sx * 0.3, 0.12)], 0.0, 0.03, skin)
        _paddle([(sx * 0.25, -0.3), (sx * 0.5, -0.42), (sx * 0.45, -0.52), (sx * 0.2, -0.4)], 0.0, 0.025, skin)
    cyl(0.04, 0.12, (0, -0.52, 0.0), (math.pi / 2, 0, 0), m=skin, verts=6, r2=0.005)
    everything_joined("turtle"); export("turtle")

def m_barracuda():
    reset()
    top = FLAT("barr_top", (0.35, 0.42, 0.46), 0.3, 0.5)
    belly = FLAT("barr_belly", (0.88, 0.9, 0.92), 0.3, 0.5)
    prof = []
    for j in range(14):
        t = j / 13
        r = math.sin(min(1.0, t * 1.1) * math.pi) ** 0.6 * 0.09 + 0.008
        if t > 0.8: r *= 1 - (t - 0.8) * 3.0
        prof.append((r * 0.7, r, 0.0))
    _loft(prof, 1.3, (top, belly), 12, "body")
    _fin([(0, -0.62, 0), (0, -0.8, 0.18), (0, -0.74, 0), (0, -0.8, -0.18)], 0.006, top, "tail")
    _fin([(0, 0.05, 0.08), (0, -0.1, 0.08), (0, -0.05, 0.17)], 0.005, top, "d1")
    _fin([(0, -0.35, 0.06), (0, -0.45, 0.06), (0, -0.44, 0.13)], 0.005, top, "d2")
    for sx in (-1, 1):
        sphere(0.018, (sx * 0.045, 0.5, 0.03), m=FLAT("eye_y", (0.85, 0.8, 0.3), 0.2), seg=8, ring=6)
    for k in range(5):
        box((0.004, 0.012, 0.03), (0.0, 0.6 - k * 0.015, -0.025), m=FLAT("tooth", (0.95, 0.95, 0.9)), bevel=0)
    everything_joined("barracuda"); export("barracuda")

def m_hammerhead():
    reset()
    top = FLAT("hh_top", (0.42, 0.44, 0.4), 0.5)
    belly = FLAT("hh_belly", (0.9, 0.9, 0.86), 0.5)
    prof = []
    rings = 16
    for j in range(rings):
        t = j / (rings - 1)
        r = math.sin(min(1, t * 1.05) * math.pi) ** 0.8 * 0.46 + 0.03
        if t > 0.85: r *= 1 - (t - 0.85) * 2.5
        prof.append((r * 0.85, r, 0.0))
    _loft(prof, 3.8, (top, belly), 16, "body")
    # hammer: flattened wide head
    sphere(0.5, (0, 1.85, 0.05), (1.6, 0.35, 0.18), top, 18, 8)
    for sx in (-1, 1):
        sphere(0.05, (sx * 0.78, 1.85, 0.07), m=FLAT("eye", (0.02, 0.02, 0.02), 0.2), seg=8, ring=6)
    _fin([(0, -0.1, 0.4), (0, 0.45, 0.4), (0, -0.2, 1.25)], 0.03, top, "dorsal")
    _fin([(0, -1.8, 0.0), (0, -2.05, 0.75), (0, -2.25, 0.8), (0, -2.05, 0.0), (0, -2.2, -0.4), (0, -2.05, -0.35)], 0.025, top, "tail")
    for sx in (-1, 1):
        _paddle([(sx * 0.3, 0.75), (sx * 1.05, 0.05), (sx * 0.95, -0.02), (sx * 0.3, 0.35)], -0.2, 0.025, top)
    everything_joined("hammerhead"); export("hammerhead")

def m_turtle_shell_item():
    reset()
    sphere(0.3, (0, 0, 0.05), (0.85, 1.0, 0.38), mat("turtle_shell", "stone", (0.38, 0.33, 0.18), 0.5, seed=610), ico=3, smooth=False)
    everything_joined("turtle_shell"); export("turtle_shell")

def m_rain_catcher():
    reset()
    shellm = mat("turtle_shell", "stone", (0.38, 0.33, 0.18), 0.5, seed=610)
    # three lashed sticks (tripod)
    for k in range(3):
        a = k / 3 * 2 * math.pi
        tube_path([(math.cos(a) * 0.4, math.sin(a) * 0.4, 0.0), (math.cos(a) * 0.12, math.sin(a) * 0.12, 0.85)], 0.03, LOG(), 6, "leg")
    torus(0.13, 0.03, (0, 0, 0.78), m=FLAT("vine", (0.35, 0.45, 0.18), 0.8), maj=10, mn=4)
    # shell bowl (upside-down shell)
    o = sphere(0.36, (0, 0, 0.95), (1.0, 1.0, 0.4), shellm, ico=3, smooth=False)
    for v in o.data.vertices:
        if v.co.z > 0.95: v.co.z = 0.95 - (v.co.z - 0.95)
    # leaf funnel petals
    for k in range(6):
        a = k / 6 * 2 * math.pi
        p0 = (math.cos(a) * 0.3, math.sin(a) * 0.3, 0.92)
        p1 = (math.cos(a + 0.35) * 0.65, math.sin(a + 0.35) * 0.65, 1.12)
        p2 = (math.cos(a - 0.35) * 0.65, math.sin(a - 0.35) * 0.65, 1.12)
        lf = mesh_from([p0, p1, p2], [(0, 1, 2)], LEAF(k % 3), "lf")
        lf.modifiers.new("s", "SOLIDIFY").thickness = 0.01
    everything_joined("rain_catcher", (0, 0, 0)); export("rain_catcher")

BUILDERS_M6 = [m_ray, m_turtle, m_barracuda, m_hammerhead, m_turtle_shell_item, m_rain_catcher]

# ================================================================ MILESTONE 7: BIOMES
def OBS(): return FLAT("obsidian", (0.06, 0.05, 0.08), 0.08, 0.2)

def m_obsidian_rock():
    reset(); rnd = random.Random(700)
    base = sphere(1.0, (0, 0, 0), (1.3, 1.1, 0.75), mat("basalt", "stone", (0.2, 0.19, 0.19), 0.95, seed=700), ico=3, smooth=False)
    for v in base.data.vertices:
        v.co *= 1 + rnd.uniform(-0.08, 0.08)
        if v.co.z < -0.2: v.co.z = -0.2
    for k in range(7):
        a = rnd.random() * 2 * math.pi
        r = rnd.uniform(0.3, 0.9)
        h = rnd.uniform(0.35, 0.9)
        c = cyl(rnd.uniform(0.1, 0.2), h, (math.cos(a) * r, math.sin(a) * r, 0.45 + h * 0.3), (rnd.uniform(-0.4, 0.4), rnd.uniform(-0.4, 0.4), 0), OBS(), verts=5, r2=0.02, smooth=False)
    everything_joined("obsidian_rock", (0, 0, 0)); export("obsidian_rock")

def m_obsidian_item():
    reset(); rnd = random.Random(701)
    o = sphere(0.09, (0, 0, 0.05), (1.3, 0.9, 0.7), OBS(), ico=1, smooth=False)
    for v in o.data.vertices: v.co *= 1 + rnd.uniform(-0.2, 0.2)
    everything_joined("obsidian"); export("obsidian")

def m_obsidian_tools():
    reset()
    cyl(0.02, 1.8, (0, 0.5, 0), (math.pi / 2, 0, 0), m=WOOD(2), verts=8)
    o = cyl(0.05, 0.32, (0, 1.54, 0), (-math.pi / 2, 0, 0), m=OBS(), verts=4, r2=0.0, smooth=False)
    o.scale = (1.0, 1.0, 0.45)
    for k in range(3): torus(0.026, 0.009, (0, 1.32 + k * 0.035, 0), (math.pi / 2, 0, 0), FLAT("vine", (0.35, 0.45, 0.18), 0.8), maj=10, mn=4)
    everything_joined("spear_obsidian"); export("spear_obsidian")
    reset()
    cyl(0.025, 0.62, (0, 0.2, 0), (math.pi / 2, 0, 0), m=WOOD(3), verts=8)
    vs = [(-0.015, 0.4, 0.02), (-0.015, 0.54, 0.02), (-0.015, 0.6, 0.24), (-0.015, 0.33, 0.22)]
    o = mesh_from(vs, [(0, 1, 2, 3)], OBS(), "blade")
    o.modifiers.new("s", "SOLIDIFY").thickness = 0.035
    for k in range(3): torus(0.034, 0.01, (0, 0.43 + k * 0.035, 0.0), (math.pi / 2, 0, 0), FLAT("vine", (0.35, 0.45, 0.18), 0.8), maj=10, mn=4)
    everything_joined("axe_obsidian"); export("axe_obsidian")

def m_mangrove(variant):
    reset(); rnd = random.Random(710 + variant)
    bark = mat("mangrove_bark", "bark", (0.38, 0.3, 0.22), 0.95, seed=710)
    H = 3.2 + variant * 0.8
    base_z = 1.2
    # stilt roots arching into the mud/water
    for k in range(7):
        a = k / 7 * 2 * math.pi + rnd.uniform(-0.2, 0.2)
        R = rnd.uniform(1.0, 1.6)
        pts = [(math.cos(a) * R, math.sin(a) * R, -0.6), (math.cos(a) * R * 0.8, math.sin(a) * R * 0.8, 0.6),
               (math.cos(a) * R * 0.4, math.sin(a) * R * 0.4, 1.1), (0, 0, base_z)]
        tube_path(pts, 0.1, bark, 7, "root", taper=lambda t: 0.7 + 0.3 * t)
    tube_path([(0, 0, base_z - 0.2), (0.1, 0.05, base_z + H * 0.5), (rnd.uniform(-0.3, 0.3), 0.1, base_z + H)], 0.24, bark, 8, "trunk", taper=lambda t: 1 - 0.4 * t)
    # branches + leaf clumps
    top = (0, 0.1, base_z + H)
    for k in range(5):
        a = k / 5 * 2 * math.pi + rnd.uniform(-0.3, 0.3)
        L = rnd.uniform(1.0, 1.8)
        end = (math.cos(a) * L, math.sin(a) * L, top[2] + rnd.uniform(0.2, 0.8))
        tube_path([(top[0], top[1], top[2] - 0.4), end], 0.06, bark, 6, "br", taper=lambda t: 1 - 0.6 * t)
        for j in range(2):
            sphere(rnd.uniform(0.7, 1.0), (end[0] + rnd.uniform(-0.3, 0.3), end[1] + rnd.uniform(-0.3, 0.3), end[2] + 0.3 + j * 0.3), (1.2, 1.2, 0.7), LEAF(k % 3), ico=2, smooth=False)
    sphere(1.2, (top[0], top[1], top[2] + 0.7), (1.3, 1.3, 0.7), LEAF(1), ico=2, smooth=False)
    everything_joined("mangrove%d" % variant, (0, 0, 0)); export("mangrove%d" % variant)

BUILDERS_M7 = [m_obsidian_rock, m_obsidian_item, m_obsidian_tools, lambda: m_mangrove(0), lambda: m_mangrove(1)]

# ================================================================ MILESTONE 8: BASE BUILDING
def MORTAR(): return mat("mortar", "stone", (0.62, 0.57, 0.5), 0.95, seed=800)

def _stone_courses(parts, x0, x1, z0, z1, rnd, thick=0.26, h=0.3):
    z = z0
    row = 0
    while z < z1 - 0.01:
        hh = min(h, z1 - z)
        x = x0 - (0.2 if row % 2 else 0.0)
        while x < x1 - 0.01:
            w = rnd.uniform(0.32, 0.5)
            a = max(x, x0); b = min(x + w, x1)
            if b - a > 0.05:
                parts.append(box((b - a - 0.025, thick + rnd.uniform(-0.02, 0.02), hh - 0.025), ((a + b) / 2, rnd.uniform(-0.01, 0.01), z + hh / 2), m=STONE(rnd.randrange(3)), bevel=0.02))
            x += w
        z += hh; row += 1
    parts.append(box((x1 - x0, thick - 0.06, z1 - z0), ((x0 + x1) / 2, 0, (z0 + z1) / 2), m=MORTAR(), bevel=0))

def m_stone_pieces():
    reset(); rnd = random.Random(801); parts = []
    _stone_courses(parts, -1.0, 1.0, 0.0, 3.0, rnd)
    everything_joined("stone_wall"); export("stone_wall")
    reset(); rnd = random.Random(802); parts = []
    _stone_courses(parts, -1.0, -0.5, 0.0, 3.0, rnd); _stone_courses(parts, 0.5, 1.0, 0.0, 3.0, rnd)
    _stone_courses(parts, -0.5, 0.5, 0.0, 1.1, rnd); _stone_courses(parts, -0.5, 0.5, 2.15, 3.0, rnd)
    parts.append(box((1.1, 0.34, 0.08), (0, 0, 1.12), m=DARKWOOD()))
    parts.append(box((1.1, 0.34, 0.1), (0, 0, 2.12), m=DARKWOOD()))
    everything_joined("stone_wall_window"); export("stone_wall_window")
    reset(); rnd = random.Random(803); parts = []
    _stone_courses(parts, -1.0, -0.56, 0.0, 3.0, rnd); _stone_courses(parts, 0.56, 1.0, 0.0, 3.0, rnd)
    _stone_courses(parts, -0.56, 0.56, 2.3, 3.0, rnd)
    parts.append(box((1.2, 0.34, 0.1), (0, 0, 2.25), m=DARKWOOD()))
    everything_joined("stone_wall_door"); export("stone_wall_door")
    reset(); rnd = random.Random(804); parts = []
    for i in range(5):
        for j in range(5):
            parts.append(box((0.38 + rnd.uniform(-0.02, 0.0), 0.38 + rnd.uniform(-0.02, 0.0), 0.16), (-0.8 + i * 0.4, -0.8 + j * 0.4, -0.08), m=STONE((i + j) % 3), bevel=0.02))
    parts.append(box((2.0, 2.0, 0.12), (0, 0, -0.1), m=MORTAR(), bevel=0))
    everything_joined("stone_floor"); export("stone_floor")

def m_door_panel():
    reset(); rnd = random.Random(810)
    for i in range(4):
        box((0.27, 0.06, 2.2), (-0.41 + i * 0.275, 0, 1.12), m=WOOD(i))
    for z in (0.4, 1.8):
        box((1.1, 0.05, 0.14), (0, 0.055, z), m=DARKWOOD())
    box((0.06, 0.05, 1.5), (0.0, 0.06, 1.1), (0, 0.75, 0), m=DARKWOOD())
    sphere(0.035, (0.42, -0.06, 1.1), m=METAL(), seg=8, ring=6)
    everything_joined("door_panel", (0, 0, 0)); export("door_panel")

def m_torch():
    reset()
    cyl(0.035, 1.3, (0, 0, 0.65), m=LOG(), verts=7, r2=0.03)
    for k in range(3): torus(0.042, 0.01, (0, 0, 1.05 + k * 0.05), m=FLAT("vine", (0.35, 0.45, 0.18), 0.8), maj=8, mn=4)
    sphere(0.09, (0, 0, 1.32), (1.0, 1.0, 1.4), FLAT("torch_head", (0.3, 0.2, 0.1), 0.9), seg=10, ring=8)
    for k in range(3):
        a = k / 3 * 2 * math.pi
        cyl(0.03, 0.25, (math.cos(a) * 0.15, math.sin(a) * 0.15, 0.08), (math.cos(a + math.pi / 2) * 0.6, math.sin(a + math.pi / 2) * 0.6, 0), m=STONE(k), verts=5)
    everything_joined("torch", (0, 0, 0)); export("torch")

def m_lantern():
    reset()
    blk = FLAT("lantern_metal", (0.12, 0.12, 0.13), 0.4, 0.8)
    cyl(0.04, 1.5, (0, 0, 0.75), m=blk, verts=8)
    cyl(0.25, 0.05, (0, 0, 0.025), m=blk, verts=12)
    box((0.04, 0.4, 0.04), (0, 0.18, 1.48), m=blk, bevel=0)
    cyl(0.12, 0.04, (0, 0.38, 1.42), m=blk, verts=10)
    cyl(0.1, 0.24, (0, 0.38, 1.27), m=FLAT("lantern_glass", (1.0, 0.85, 0.5), 0.1, emit=(1.0, 0.8, 0.45)), verts=10)
    cyl(0.12, 0.03, (0, 0.38, 1.13), m=blk, verts=10)
    for k in range(4):
        a = k / 4 * 2 * math.pi + 0.4
        box((0.015, 0.015, 0.26), (math.cos(a) * 0.105, 0.38 + math.sin(a) * 0.105, 1.27), m=blk, bevel=0)
    everything_joined("lantern", (0, 0, 0)); export("lantern")

def m_clay():
    reset(); rnd = random.Random(820)
    cm = mat("clay", "stone", (0.62, 0.38, 0.26), 0.85, seed=820)
    o = sphere(0.9, (0, 0, -0.25), (1.4, 1.1, 0.5), cm, ico=3, smooth=True)
    for v in o.data.vertices: v.co *= 1 + rnd.uniform(-0.05, 0.05)
    for k in range(4):
        a = rnd.random() * 6.28
        sphere(0.2, (math.cos(a) * 0.6, math.sin(a) * 0.5, 0.1), (1.2, 1.0, 0.6), cm, ico=2)
    everything_joined("clay_deposit", (0, 0, 0)); export("clay_deposit")
    reset()
    o = sphere(0.1, (0, 0, 0.06), (1.3, 1.0, 0.7), mat("clay", "stone", (0.62, 0.38, 0.26), 0.85, seed=820), ico=2)
    everything_joined("clay_item"); export("clay_item")

BUILDERS_M8 = [m_stone_pieces, m_door_panel, m_torch, m_lantern, m_clay]

# ================================================================ MILESTONE 9: HUNTING & COOKING
def m_goat():
    reset()
    fur = mat("goat_fur", "cloth", (0.78, 0.74, 0.66), 0.95, seed=900)
    dark = FLAT("goat_dark", (0.3, 0.26, 0.22), 0.9)
    horn = FLAT("goat_horn", (0.45, 0.4, 0.33), 0.6)
    sphere(0.42, (0, 0, 0.8), (0.65, 1.25, 0.72), fur, 16, 12, True, "body")
    everything_joined("body")
    sphere(0.2, (0, 0.62, 1.05), (0.75, 1.3, 0.85), fur, 14, 10, True, "headm")
    sphere(0.08, (0, 0.85, 1.0), (1.0, 1.1, 0.9), dark, 10, 8)
    tube_path([(0, 0.82, 0.92), (0, 0.8, 0.8), (0, 0.78, 0.72)], 0.03, fur, 6, "beard", taper=lambda t: 1 - 0.8 * t)
    for sx in (-1, 1):
        tube_path([(sx * 0.07, 0.6, 1.2), (sx * 0.12, 0.5, 1.38), (sx * 0.16, 0.36, 1.42), (sx * 0.17, 0.3, 1.32)], 0.03, horn, 6, "horn", taper=lambda t: 1 - 0.8 * t)
        sphere(0.025, (sx * 0.1, 0.75, 1.1), m=FLAT("eye_goat", (0.75, 0.6, 0.15), 0.2), seg=8, ring=6)
        cyl(0.05, 0.14, (sx * 0.16, 0.55, 1.12), (0, sx * 1.2, 0), m=fur, verts=6, r2=0.01)
    hd = join([o for o in bpy.context.scene.objects if o.name != "body"], "head")
    set_origin(hd, (0, 0.5, 1.0)); hd.location = (0, 0.5, 1.0)
    for nm, x, y in (("leg_fl", 0.15, 0.32), ("leg_fr", -0.15, 0.32), ("leg_bl", 0.15, -0.35), ("leg_br", -0.15, -0.35)):
        l = cyl(0.05, 0.58, (x, y, 0.33), m=fur, verts=8, r2=0.035, name=nm)
        h = cyl(0.04, 0.07, (x, y, 0.035), m=dark, verts=8, name=nm + "h")
        lo = join([l, h], nm)
        set_origin(lo, (x, y, 0.62)); lo.location = (x, y, 0.62)
    tube_path([(0, -0.5, 0.95), (0, -0.58, 1.05)], 0.04, fur, 6, "tail")
    export("goat")

def m_snake():
    reset()
    skin = mat("snake_skin", "stone", (0.3, 0.42, 0.12), 0.45, seed=910)
    pts = []
    for i in range(24):
        t = i / 23
        a = t * 5.0
        r = 0.35 * (1 - t * 0.5)
        pts.append((math.cos(a) * r if t < 0.75 else math.cos(a) * r, math.sin(a) * r, 0.05 + (max(0, t - 0.8) * 1.2)))
    tube_path(pts, 0.045, skin, 8, "body", taper=lambda t: 0.25 + 0.75 * math.sin(min(1, t * 1.3) * math.pi / 2))
    hp = pts[-1]
    sphere(0.06, (hp[0], hp[1], hp[2] + 0.02), (1.0, 1.5, 0.7), skin, 10, 8)
    for sx in (-1, 1):
        sphere(0.012, (hp[0] + sx * 0.035, hp[1] + 0.03, hp[2] + 0.05), m=FLAT("eye_snake", (0.9, 0.7, 0.1), 0.2), seg=6, ring=4)
    everything_joined("snake"); export("snake")

def m_bow():
    reset()
    wd = WOOD(1)
    pts = [(0, 0.05 * math.sin(t / 10 * math.pi) * 6, -0.6 + t * 0.12) for t in range(11)]
    pts = [(0, 0.18 * math.sin(i / 10 * math.pi), -0.6 + i * 0.12) for i in range(11)]
    tube_path(pts, 0.022, wd, 7, "limb", taper=lambda t: 0.6 + 0.4 * math.sin(t * math.pi))
    cyl(0.003, 1.2, (0, 0, 0), m=FLAT("bowstring", (0.9, 0.88, 0.8), 0.7), verts=4)
    torus(0.028, 0.012, (0, 0.18, 0), m=ROPE(), maj=8, mn=4)
    everything_joined("bow"); export("bow")
    reset()
    cyl(0.008, 0.7, (0, 0, 0), (math.pi / 2, 0, 0), m=LOG(), verts=5)
    cyl(0.018, 0.06, (0, 0.37, 0), (-math.pi / 2, 0, 0), m=STONE(1), verts=4, r2=0.0)
    for k in range(3):
        a = k / 3 * 2 * math.pi
        mesh_from([(0, -0.3, 0), (math.cos(a) * 0.03, -0.33, math.sin(a) * 0.03), (0, -0.22, 0)], [(0, 1, 2)], FLAT("fletch", (0.9, 0.9, 0.85), 0.8), "f")
    everything_joined("arrow"); export("arrow")

def m_cookware():
    reset()
    cm = mat("clay_fired", "stone", (0.66, 0.36, 0.22), 0.8, seed=920)
    # three stones + clay pot
    for k in range(3):
        a = k / 3 * 2 * math.pi
        sphere(0.13, (math.cos(a) * 0.28, math.sin(a) * 0.28, 0.08), (1.0, 1.0, 0.8), STONE(k), ico=2, smooth=False)
    pot = sphere(0.3, (0, 0, 0.42), (1.0, 1.0, 0.85), cm, 18, 12)
    cyl(0.22, 0.08, (0, 0, 0.66), m=cm, verts=18)
    torus(0.22, 0.03, (0, 0, 0.7), m=cm, maj=18, mn=6)
    cyl(0.2, 0.02, (0, 0, 0.62), m=FLAT("stew", (0.45, 0.28, 0.12), 0.4), verts=18)
    everything_joined("clay_pot", (0, 0, 0)); export("clay_pot")
    reset()
    cm = mat("clay_fired", "stone", (0.66, 0.36, 0.22), 0.8, seed=920)
    o = sphere(0.12, (0, 0, 0.07), (1.0, 1.0, 0.55), cm, 16, 10)
    for v in o.data.vertices:
        if v.co.z > 0.09: v.co.z = 0.09
    cyl(0.1, 0.01, (0, 0, 0.085), m=FLAT("soup", (0.75, 0.55, 0.25), 0.3), verts=16)
    everything_joined("soup_bowl"); export("soup_bowl")
    reset()
    for x in (-0.8, 0.8):
        for y in (-0.15, 0.15):
            cyl(0.04, 1.5, (x, y * 3, 0.75), (y * 0.5, 0, 0), m=LOG(), verts=7)
    for z in (1.0, 1.4):
        cyl(0.03, 1.8, (0, 0, z), (0, math.pi / 2, 0), m=LOG(), verts=6)
    for k in range(5):
        x = -0.6 + k * 0.3
        box((0.16, 0.03, 0.32), (x, 0, 0.82), (0, 0, 0), m=FLAT("jerky", (0.45, 0.2, 0.12), 0.8), bevel=0.01)
        cyl(0.004, 0.2, (x, 0, 0.9 + 0.1), m=ROPE(), verts=4)
    everything_joined("drying_rack", (0, 0, 0)); export("drying_rack")
    reset()
    box((0.2, 0.05, 0.03), (0, 0, 0.015), (0, 0, 0.3), m=FLAT("jerky", (0.45, 0.2, 0.12), 0.8), bevel=0.01)
    box((0.18, 0.045, 0.03), (0.02, 0.04, 0.04), (0, 0, -0.2), m=FLAT("jerky", (0.45, 0.2, 0.12), 0.8), bevel=0.01)
    everything_joined("jerky"); export("jerky")
    reset()
    o = sphere(0.06, (0, 0, 0.04), (1.0, 1.0, 0.4), FLAT("tea_leaf", (0.3, 0.5, 0.2), 0.7), 10, 6)
    everything_joined("herbs"); export("herbs")

BUILDERS_M9 = [m_goat, m_snake, m_bow, m_cookware]

# ================================================================ MILESTONE 10: BOAT SHAPES
def _hull_prism(top, depth, shrink, m_side, m_top, name):
    """top: list of (x,y) CCW polygon at z=0; bottom ring shrunk toward centroid at z=-depth."""
    n = len(top)
    cx = sum(p[0] for p in top) / n; cy = sum(p[1] for p in top) / n
    vs = [(x, y, 0.0) for x, y in top] + [(cx + (x - cx) * shrink, cy + (y - cy) * shrink, -depth) for x, y in top]
    fs_side = []
    for i in range(n):
        i2 = (i + 1) % n
        fs_side.append((i, n + i, n + i2, i2))
    fs_side.append(tuple(range(2 * n - 1, n - 1, -1)))
    o = mesh_from(vs, fs_side, m_side, name + "_side", False)
    t = mesh_from([(x, y, 0.0) for x, y in top], [tuple(range(n))], m_top, name + "_top", False)
    return o, t

def _deck_planks(poly_fn, y0, y1, m_list, n=7):
    """Planks running along Y, clipped by half-width function poly_fn(y)->half width."""
    parts = []
    for i in range(n):
        pass
    return parts

def m_hulls():
    # --- bow (pointed front), one cell; tip toward +Y (Godot -Z)
    reset()
    hullm = mat("hull_paint", "wood", (0.32, 0.22, 0.14), 0.7, seed=1000)
    top = [(-1.0, -1.0), (1.0, -1.0), (1.0, 0.1), (0.55, 0.9), (0.0, 1.5), (-0.55, 0.9), (-1.0, 0.1)]
    _hull_prism(top, 0.6, 0.7, hullm, WOOD(0), "bow")
    def ymax(ax):
        ax = min(ax, 1.0)
        if ax > 0.55: return 0.1 + (1.0 - ax) / 0.45 * 0.8
        return 0.9 + (0.55 - ax) / 0.55 * 0.6
    for i in range(6):
        x = -0.85 + i * 0.34
        L = ymax(abs(x) + 0.15) + 1.0 - 0.05
        box((0.3, L, 0.05), (x, -1.0 + L / 2, 0.025), m=WOOD(i), bevel=0.008)
    # gunwales along the angled sides
    for sx in (-1, 1):
        tube_path([(sx * 1.0, 0.1, 0.3), (sx * 0.55, 0.9, 0.32), (0.0, 1.5, 0.45)], 0.06, DARKWOOD(), 6, "gw")
        for k, (a, b) in enumerate([((sx * 1.0, 0.1), (sx * 0.55, 0.9)), ((sx * 0.55, 0.9), (0.0, 1.5))]):
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            ang = math.atan2(b[1] - a[1], b[0] - a[0])
            box((L, 0.05, 0.3), (mx, my, 0.15), (0, 0, ang), m=hullm, bevel=0.0)
    cyl(0.05, 0.5, (0, 1.5, 0.2), m=DARKWOOD(), verts=8)
    everything_joined("hull_bow"); export("hull_bow")
    # --- stern with rudder (back at -Y)
    reset()
    hullm = mat("hull_paint", "wood", (0.32, 0.22, 0.14), 0.7, seed=1000)
    top = [(-1.0, -0.8), (-0.75, -1.15), (0.75, -1.15), (1.0, -0.8), (1.0, 1.0), (-1.0, 1.0)]
    _hull_prism(top, 0.6, 0.75, hullm, WOOD(1), "stern")
    for i in range(6):
        x = -0.85 + i * 0.34
        box((0.3, 2.05, 0.05), (x, -0.07, 0.025), m=WOOD(i), bevel=0.008)
    box((1.6, 0.08, 0.45), (0, -1.15, 0.2), m=hullm, bevel=0.01)
    box((0.06, 0.08, 1.1), (0, -1.3, -0.2), m=DARKWOOD(), bevel=0.0)
    box((0.05, 0.45, 0.7), (0, -1.55, -0.45), m=DARKWOOD(), bevel=0.01)
    box((0.05, 0.6, 0.06), (0, -1.0, 0.45), (0.3, 0, 0), m=DARKWOOD(), bevel=0.0)
    everything_joined("hull_stern"); export("hull_stern")
    # --- planked hull section (sturdy foundation)
    reset()
    hullm = mat("hull_paint", "wood", (0.32, 0.22, 0.14), 0.7, seed=1000)
    top = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
    _hull_prism(top, 0.6, 0.75, hullm, WOOD(2), "mid")
    for i in range(6):
        box((0.3, 1.98, 0.05), (-0.85 + i * 0.34, 0, 0.025), m=WOOD(i), bevel=0.008)
    for y in (-0.7, 0.0, 0.7):
        for x in (-0.6, 0.6):
            cyl(0.02, 0.02, (x, y, 0.055), m=METAL(), verts=6)
    box((0.12, 2.0, 0.12), (0, 0, -0.62), m=DARKWOOD(), bevel=0.0)
    everything_joined("plank_hull"); export("plank_hull")
    # --- outrigger: float on two poles, sticking out of an edge (+Y side, local)
    reset()
    for x in (-0.6, 0.6):
        cyl(0.045, 1.9, (x, 1.0, 0.05), (math.pi / 2, 0, 0), m=LOG(), verts=7)
        torus(0.06, 0.02, (x, 0.2, 0.05), (math.pi / 2, 0, 0), ROPE(), maj=8, mn=4)
    o = cyl(0.2, 2.2, (0, 1.9, -0.25), (0, math.pi / 2, 0), LOG(), verts=10)
    sphere(0.2, (1.1, 1.9, -0.25), (1.6, 1.0, 1.0), LOG(), 10, 8)
    sphere(0.2, (-1.1, 1.9, -0.25), (1.6, 1.0, 1.0), LOG(), 10, 8)
    everything_joined("outrigger", (0, 0, 0)); export("outrigger")
    # --- big sail: tall mast with two sails
    reset()
    cyl(0.1, 7.5, (0, 0, 3.75), m=LOG(), verts=10)
    cyl(0.25, 0.3, (0, 0, 0.15), m=DARKWOOD(), verts=10)
    for z, w, h in ((1.4, 2.6, 2.6), (4.3, 2.0, 2.4)):
        cyl(0.05, w + 0.4, (0, 0.08, z + h), (0, math.pi / 2, 0), m=LOG(), verts=6)
        cyl(0.05, w + 0.4, (0, 0.08, z), (0, math.pi / 2, 0), m=LOG(), verts=6)
        vs = []; fs = []
        nx, nz = 8, 6
        for j in range(nz + 1):
            for i in range(nx + 1):
                u = i / nx; v = j / nz
                bil = math.sin(u * math.pi) * math.sin(v * math.pi) * 0.35
                vs.append(((u - 0.5) * w, 0.15 + bil, z + v * h))
        for j in range(nz):
            for i in range(nx):
                a = j * (nx + 1) + i
                fs.append((a, a + 1, a + nx + 2, a + nx + 1))
        sl = mesh_from(vs, fs, CLOTH(), "sail", True)
        sl.data.materials[0].use_backface_culling = False
        sl.modifiers.new("s", "SOLIDIFY").thickness = 0.02
    sphere(0.1, (0, 0, 7.55), m=DARKWOOD(), seg=8, ring=6)
    vs = [(0, 0, 7.3), (0, 0, 7.0), (0.0, 0.6, 7.15)]
    fl = mesh_from(vs, [(0, 1, 2)], FLAT("flag", (0.85, 0.15, 0.12), 0.7), "flag")
    fl.data.materials[0].use_backface_culling = False
    everything_joined("big_sail", (0, 0, 0)); export("big_sail")

BUILDERS_M10 = [m_hulls]

# ================================================================ MILESTONE 11: STORY
def m_story():
    reset()
    paper = FLAT("paper", (0.93, 0.88, 0.74), 0.9)
    cyl(0.03, 0.26, (0, 0, 0.03), (0, math.pi / 2, 0), m=paper, verts=10)
    torus(0.033, 0.006, (0, 0, 0.03), (0, math.pi / 2, 0), FLAT("string_red", (0.7, 0.12, 0.1), 0.8), maj=10, mn=4)
    box((0.2, 0.16, 0.004), (0.05, 0.1, 0.002), (0, 0, 0.3), m=paper, bevel=0)
    everything_joined("note_scroll", (0, 0, 0)); export("note_scroll")
    # abandoned camp tent
    reset()
    canvas = mat("tent_canvas", "cloth", (0.62, 0.58, 0.45), 0.95, seed=1100)
    for x in (-1.1, 1.1):
        cyl(0.04, 1.7, (x, -0.55, 0.8), (0, 0.6, 0), m=LOG(), verts=6)
        cyl(0.04, 1.7, (x, 0.55, 0.8), (0, -0.6, 0), m=LOG(), verts=6)
    cyl(0.035, 2.5, (0, 0, 1.45), (0, math.pi / 2, 0), m=LOG(), verts=6)
    for sy in (-1, 1):
        vs = [(-1.2, 0, 1.45), (1.2, 0, 1.45), (1.2, sy * 1.05, 0.0), (-1.2, sy * 1.05, 0.0)]
        o = mesh_from(vs, [(0, 1, 2, 3)], canvas, "flap")
        o.data.materials[0].use_backface_culling = False
        o.modifiers.new("s", "SOLIDIFY").thickness = 0.02
    box((0.6, 0.45, 0.4), (1.6, 0.5, 0.2), (0, 0, 0.3), m=WOOD(2), bevel=0.02)
    for k in range(5):
        a = k / 5 * 2 * math.pi
        sphere(0.12, (2.0 + math.cos(a) * 0.35, -0.9 + math.sin(a) * 0.35, 0.06), (1, 1, 0.7), STONE(k % 3), ico=1, smooth=False)
    cyl(0.03, 0.6, (2.0, -0.9, 0.1), (1.2, 0, 0.4), m=FLAT("charcoal", (0.08, 0.07, 0.07), 0.9), verts=5)
    everything_joined("camp_tent", (0, 0, 0)); export("camp_tent")
    # lighthouse ruin
    reset(); rnd = random.Random(1110)
    wallm = mat("lh_wall", "stone", (0.82, 0.8, 0.74), 0.9, seed=1110)
    redm = mat("lh_red", "stone", (0.62, 0.18, 0.14), 0.85, seed=1111)
    cyl(2.6, 1.0, (0, 0, 0.5), m=STONE(1), verts=20, smooth=False)
    for i in range(6):
        z0 = 1.0 + i * 1.8
        r0 = 2.2 - i * 0.18; r1 = 2.2 - (i + 1) * 0.18
        cyl(r0, 1.8, (0, 0, z0 + 0.9), m=(redm if i % 2 else wallm), verts=20, r2=r1, smooth=True)
    top_z = 1.0 + 6 * 1.8
    cyl(1.6, 0.25, (0, 0, top_z + 0.12), m=STONE(2), verts=20)
    for k in range(10):
        a = k / 10 * 2 * math.pi
        cyl(0.05, 1.0, (math.cos(a) * 1.4, math.sin(a) * 1.4, top_z + 0.75), m=FLAT("lh_iron", (0.15, 0.15, 0.16), 0.5, 0.7), verts=5)
    torus(1.4, 0.05, (0, 0, top_z + 1.0), m=FLAT("lh_iron", (0.15, 0.15, 0.16), 0.5, 0.7), maj=24, mn=4)
    cyl(0.7, 0.45, (0, 0, top_z + 0.5), m=FLAT("lh_iron", (0.15, 0.15, 0.16), 0.5, 0.7), verts=14, r2=0.9)
    box((0.9, 0.3, 1.7), (0, -2.3, 1.85), m=DARKWOOD(), bevel=0.02)
    for k in range(3):
        box((0.5, 0.2, 0.7), (0.0, -2.05 - 0.02 * k, 4.2 + k * 2.6), (0, 0, 0), m=FLAT("lh_window", (0.08, 0.1, 0.12), 0.3), bevel=0)
    for k in range(8):
        a = rnd.random() * 6.28
        sphere(rnd.uniform(0.2, 0.45), (math.cos(a) * 3.0, math.sin(a) * 3.0, 0.1), (1.2, 1.0, 0.6), wallm, ico=1, smooth=False)
    everything_joined("lighthouse", (0, 0, 0)); export("lighthouse")

BUILDERS_M11 = [m_story]


# ================================================================ M14: first-person arm
def m_fp_arm():
    """Right forearm + fist gripping a handle along local Z, grip centre at origin.
    Blender +Y = view forward, +Z = up (exported to Godot -Z forward)."""
    reset()
    skin = mat("fp_skin", "cloth", (0.82, 0.6, 0.46), 0.65, seed=901)
    nail = FLAT("fp_nail", (0.9, 0.75, 0.68), 0.35)
    sleeve = mat("fp_sleeve", "cloth", (0.86, 0.86, 0.84), 0.95, seed=902)
    r0 = 0.02
    parts = []
    for k in range(4):
        z = 0.032 - k * 0.0205
        fr = 0.0105 - k * 0.0007
        pts = []
        for i in range(8):
            th = math.radians(40 + i * 27)
            rr = r0 + fr + (0.004 if i == 0 else 0.0)
            pts.append((math.cos(th) * rr, math.sin(th) * rr, z - i * 0.001))
        parts.append(tube_path(pts, fr, skin, 12, "finger", taper=lambda t: 1.0 - 0.2 * t))
        th = math.radians(40 + 7 * 27 + 6)
        parts.append(sphere(fr * 0.8, (math.cos(th) * (r0 + fr), math.sin(th) * (r0 + fr), z - 0.008), (1.0, 1.0, 0.7), skin, 10, 8))
        # knuckle bump
        ka = math.radians(30)
        parts.append(sphere(fr * 1.3, (math.cos(ka) * (r0 + fr + 0.006), math.sin(ka) * (r0 + fr + 0.006), z), m=skin, seg=10, ring=8))
    # back of hand: a thick rounded slab on the right/back side of the handle
    palm = loft_z([(-0.052, 0.02, 0.028, 0.0), (-0.025, 0.024, 0.034, 0.0), (0.02, 0.024, 0.034, 0.0), (0.045, 0.019, 0.028, 0.0)], skin, 16, "palm")
    for v in palm.data.vertices:
        x, y = v.co.x, v.co.y
        a = math.radians(-35)
        v.co.x = x * math.cos(a) - y * math.sin(a) + 0.03
        v.co.y = x * math.sin(a) + y * math.cos(a) - 0.006
    parts.append(palm)
    # thumb wrapping over the back of the fingers
    parts.append(tube_path([(0.03, -0.035, -0.03), (0.022, -0.04, 0.02), (0.0, -0.034, 0.045), (-0.022, -0.02, 0.046)], 0.0125, skin, 12, "thumb", taper=lambda t: 1.1 - 0.3 * t))
    parts.append(sphere(0.008, (-0.026, -0.018, 0.049), (1, 0.7, 1), nail, 8, 6))
    # wrist + forearm toward the elbow (down, back, right)
    fa = [(0.03, -0.012, -0.055), (0.045, -0.05, -0.1), (0.075, -0.14, -0.17), (0.11, -0.27, -0.25), (0.15, -0.42, -0.33)]
    parts.append(tube_path(fa, 0.028, skin, 16, "forearm", taper=lambda t: 0.85 + 0.45 * t))
    parts.append(tube_path(fa[3:] + [(0.2, -0.56, -0.4)], 0.047, sleeve, 16, "sleeve", taper=lambda t: 1.0 + 0.1 * t))
    parts.append(torus(0.047, 0.013, fa[3], (math.radians(58), 0, math.radians(-14)), sleeve, maj=16, mn=6))
    # simple rope bracelet
    parts.append(torus(0.03, 0.005, (0.052, -0.06, -0.11), (math.radians(40), 0, math.radians(-15)), ROPE(), maj=14, mn=5))
    everything_joined("fp_arm")
    export("fp_arm")

BUILDERS_M14 = [m_fp_arm]


def _leaf(base, yaw, pitch, length, width, m, droop=0.35, segs=6, fold=0.25):
    """Broad tropical leaf: tapered blade with a folded midrib, bending down toward the tip."""
    d = Vector((math.cos(yaw) * math.cos(pitch), math.sin(yaw) * math.cos(pitch), math.sin(pitch)))
    side = Vector((-math.sin(yaw), math.cos(yaw), 0))
    vs, fs = [], []
    for i in range(segs + 1):
        t = i / segs
        p = Vector(base) + d * (t * length) + Vector((0, 0, -droop * length * t * t))
        w = width * math.sin(math.pi * min(1.0, t * 0.92 + 0.08)) ** 0.8
        vs += [tuple(p - side * w + Vector((0, 0, -w * fold))), tuple(p), tuple(p + side * w + Vector((0, 0, -w * fold)))]
    for i in range(segs):
        a = i * 3
        fs.append((a, a + 1, a + 4, a + 3)); fs.append((a + 1, a + 2, a + 5, a + 4))
    return mesh_from(vs, fs, m, "leaf", True)

def m_bush(berries):
    reset(); rnd = random.Random(300 + berries)
    stem = mat("stem", "bark", (0.35, 0.3, 0.18), 0.9, seed=310)
    leafm = [mat("bushleaf%d" % i, "leaf", c, 0.55, seed=311 + i) for i, c in enumerate([(0.18, 0.42, 0.13), (0.24, 0.5, 0.16), (0.14, 0.36, 0.1)])]
    for k in range(9):
        a = k / 9 * 6.28 + rnd.uniform(-0.3, 0.3)
        tilt = rnd.uniform(0.25, 0.6)
        L = rnd.uniform(0.6, 1.05)
        top = Vector((math.cos(a) * math.sin(tilt) * L, math.sin(a) * math.sin(tilt) * L, math.cos(tilt) * L))
        tube_path([(0, 0, 0), tuple(top * 0.5 + Vector((0, 0, 0.05))), tuple(top)], 0.018, stem, 6, "stem", taper=lambda t: 1.0 - 0.6 * t)
        for j in range(6):
            t = 0.35 + j * 0.13
            p = top * t
            yaw = a + rnd.uniform(-1.4, 1.4)
            _leaf(tuple(p), yaw, rnd.uniform(0.0, 0.5), rnd.uniform(0.32, 0.5), rnd.uniform(0.09, 0.13), leafm[(k + j) % 3], droop=rnd.uniform(0.3, 0.6))
    if berries:
        bm = FLAT("berry", (0.75, 0.08, 0.2), 0.3)
        for k in range(7):
            a = rnd.random() * 6.28; r = rnd.uniform(0.25, 0.5); z = rnd.uniform(0.35, 0.75)
            for q in range(5):
                sphere(0.035, (math.cos(a) * r + rnd.uniform(-0.04, 0.04), math.sin(a) * r + rnd.uniform(-0.04, 0.04), z - q * 0.03 + rnd.uniform(-0.02, 0.02)), m=bm, seg=8, ring=6)
    everything_joined("bush" if not berries else "bush_berry"); export("bush" if not berries else "bush_berry")

def m_grass():
    reset(); rnd = random.Random(7)
    gm = [mat("grassblade%d" % i, "leaf", c, 0.7, seed=320 + i) for i, c in enumerate([(0.3, 0.52, 0.17), (0.42, 0.56, 0.2), (0.55, 0.55, 0.28)])]
    for k in range(34):
        a = rnd.random() * 6.28; r = rnd.random() ** 0.5 * 0.3
        x, y = math.cos(a) * r, math.sin(a) * r
        h = rnd.uniform(0.25, 0.65); lean_a = rnd.random() * 6.28; lean = rnd.uniform(0.05, 0.3)
        w = rnd.uniform(0.012, 0.02)
        vs, fs = [], []
        side = Vector((-math.sin(lean_a), math.cos(lean_a), 0))
        for i in range(5):
            t = i / 4
            c = Vector((x + math.cos(lean_a) * lean * t * t, y + math.sin(lean_a) * lean * t * t, h * t))
            ww = w * (1 - t * 0.9)
            vs += [tuple(c - side * ww), tuple(c + side * ww)]
        for i in range(4):
            fs.append((i * 2, i * 2 + 1, i * 2 + 3, i * 2 + 2))
        mesh_from(vs, fs, gm[k % 3], "g", True)
    everything_joined("grass"); export("grass")

def m_fern():
    reset(); rnd = random.Random(55)
    for k in range(9):
        a = k / 9 * 6.28 + rnd.uniform(-0.2, 0.2)
        _frond((0, 0, 0.05), a, rnd.uniform(0.6, 0.9), rnd.uniform(0.4, 0.7), LEAF(k % 3), 12, 0.13, 0.9, leaflets=16)
    everything_joined("fern"); export("fern")

def m_rock(variant):
    reset(); rnd = random.Random(200 + variant)
    o = sphere(1.0, (0, 0, 0), (1.3 + rnd.random() * 0.5, 1.0 + rnd.random() * 0.4, 0.7 + rnd.random() * 0.3), STONE(variant), ico=5, smooth=True)
    _displace(o, 0.22, 1.3, seed=variant, along_normal=False)
    _displace(o, 0.05, 5.0, seed=variant + 9, along_normal=False)
    for v in o.data.vertices:
        if v.co.z < -0.2: v.co.z = -0.2 - (v.co.z + 0.2) * 0.2
        # flatten some facets for a weathered, chipped look
        if v.co.z > 0.45: v.co.z = 0.45 + (v.co.z - 0.45) * 0.45
    _uv(o, "cube", 1.0)
    everything_joined("rock%d" % variant, (0, 0, 0)); export("rock%d" % variant)

BUILDERS_M14B = [lambda: m_bush(0), lambda: m_bush(1), m_grass, m_fern, lambda: m_rock(0), lambda: m_rock(1), lambda: m_rock(2)]


def _shark_mat(name, top, belly, seed):
    """Countershaded skin: dark back fading to a white belly; UV v = height on the body."""
    S = 512
    n = _noise(S, 8, seed); n2 = _noise(S, 64, seed + 3)
    v = np.linspace(0, 1, S)[:, None] * np.ones((1, S))           # image rows bottom->top after pack
    edge = 0.42 + 0.05 * (n - 0.5) + 0.02 * np.sin(np.linspace(0, 40, S))[None, :]
    k = np.clip((v - edge) / 0.07, 0, 1)
    k = k * k * (3 - 2 * k)
    rgb = np.dstack([belly[c] * (1 - k) + top[c] * k for c in range(3)])
    rgb *= (0.92 + 0.08 * n2)[..., None]
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.42
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = _img(name + "_tex", rgb)
    nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
    return m

def _side_uv(o, zmin, zmax):
    """UV: u along body (y), v = height -> countershading follows the body."""
    me = o.data
    if not me.uv_layers: me.uv_layers.new()
    uv = me.uv_layers.active.data
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv[li].uv = ((co.y + 3.0) / 6.0, min(0.98, max(0.02, (co.z - zmin) / (zmax - zmin))))

def m_shark():
    reset()
    skin = _shark_mat("shark_skin", (0.25, 0.31, 0.37), (0.9, 0.9, 0.88), 61)
    L = 3.2
    rings = []
    for j in range(22):
        t = j / 21                      # 0 tail .. 1 nose
        r = 0.42 * math.sin(min(1.0, t * 1.02 + 0.02) * math.pi) ** 0.75
        if t > 0.82: r *= 1 - ((t - 0.82) / 0.18) ** 1.6 * 0.82          # conical snout
        if t < 0.25: r *= 0.55 + 0.45 * (t / 0.25)                         # slim caudal peduncle
        zo = -0.03 * (1 - t) + (0.04 if t > 0.85 else 0.0) * (t - 0.85) / 0.15
        rings.append((r * 0.82, r * 0.95 + 0.02, zo))
    body = _loft(rings, L, skin, 20, "body")
    for v in body.data.vertices:            # flatter belly, rounder back
        if v.co.z < 0: v.co.z *= 0.82
    _side_uv(body, -0.4, 0.42)
    fins = []
    fins.append(_fin([(0, -0.15, 0.3), (0, 0.42, 0.33), (0, 0.05, 0.62), (0, -0.28, 0.98), (0, -0.35, 0.95)], 0.028, skin, "dorsal"))
    fins.append(_fin([(0, -0.95, 0.16), (0, -0.75, 0.17), (0, -0.95, 0.32)], 0.015, skin, "dorsal2"))
    fins.append(_fin([(0, -1.48, 0.02), (0, -1.62, 0.25), (0, -1.9, 0.78), (0, -2.0, 0.8), (0, -1.82, 0.22), (0, -1.95, -0.05), (0, -2.02, -0.42), (0, -1.92, -0.44), (0, -1.6, -0.08)], 0.022, skin, "tail"))
    fins.append(_fin([(0, -0.9, -0.15), (0, -0.7, -0.17), (0, -0.95, -0.3)], 0.012, skin, "anal"))
    for s_ in (-1, 1):
        f = _paddle([(0.0, 0.62), (0.0, 0.28), (0.82, -0.12), (0.75, 0.02), (0.55, 0.2)], 0.0, 0.016, skin)
        for v in f.data.vertices:
            dx = v.co.x
            v.co.x = s_ * (0.26 + dx); v.co.z += -0.16 - dx * 0.32
        fins.append(f)
        p2 = _paddle([(0.0, -0.55), (0.0, -0.72), (0.26, -0.82), (0.2, -0.66)], 0.0, 0.01, skin)
        for v in p2.data.vertices:
            dx = v.co.x
            v.co.x = s_ * (0.12 + dx); v.co.z += -0.2 - dx * 0.25
        fins.append(p2)
    for o in fins: _side_uv(o, -0.4, 0.42)
    for o in fins[4:]: _side_uv(o, -2.0, -1.0)
    eye = FLAT("shark_eye", (0.02, 0.02, 0.03), 0.1)
    for s_ in (-1, 1):
        sphere(0.03, (s_ * 0.17, 1.3, 0.07), (0.6, 1.0, 1.0), eye, 10, 8)
        for k in range(5):
            g = box((0.012, 0.012, 0.16 - k * 0.01), (s_ * (0.3 - k * 0.01), 0.82 - k * 0.065, -0.02), (0, 0.12 * s_, 0), m=FLAT("gill", (0.12, 0.14, 0.17), 0.6), bevel=0.004)
    # mouth line
    tube_path([(-0.13, 1.18, -0.12), (0, 1.27, -0.15), (0.13, 1.18, -0.12)], 0.01, FLAT("mouth", (0.1, 0.06, 0.07), 0.6), 6, "mouth")
    everything_joined("shark"); export("shark")

BUILDERS_M14C = [m_shark]


# ---------------------------------------------------------------- M14: detailed hand tools
def _handle(y0, y1, r, m, seed=0, bend=0.02, verts=12):
    rnd = random.Random(seed)
    pts = []
    for i in range(9):
        t = i / 8
        pts.append((math.sin(t * math.pi) * bend + rnd.uniform(-0.002, 0.002), y0 + (y1 - y0) * t, math.sin(t * 2.3) * bend * 0.5))
    o = tube_path(pts, r, m, verts, "handle", taper=lambda t: 1.08 - 0.12 * t)
    _displace(o, r * 0.08, 30.0, seed=seed)
    return o

def _lashing(y, r, turns, m, pitch=0.012, thick=0.006, axis_z=False):
    pts = []
    n = turns * 10
    for i in range(n + 1):
        a = i / 10 * 2 * math.pi
        yy = y + (i / n - 0.5) * pitch * turns
        pts.append((math.cos(a) * r, yy, math.sin(a) * r) if not axis_z else (math.cos(a) * r, math.sin(a) * r, yy))
    return tube_path(pts, thick, m, 6, "lash")

def _knapped(size, m, seed, flat=0.35, sharp=True):
    """Chipped stone head: ico sphere, squashed, displaced, then edge sharpened."""
    o = sphere(1.0, (0, 0, 0), (size[0], size[1], size[2]), m, ico=3, smooth=False)
    _displace(o, 0.12 * min(size), 9.0, seed=seed, along_normal=False)
    for v in o.data.vertices:
        v.co.x *= flat if sharp else 1.0
    return o

def m_axe():
    reset()
    bark = WOOD(3); stone = STONE(0); cord = FLAT("cord", (0.55, 0.45, 0.28), 0.9)
    _handle(-0.1, 0.55, 0.022, bark, 11)
    hd = _knapped((0.05, 0.075, 0.12), stone, 12)
    hd.location = (0, 0.46, 0.11); hd.rotation_euler = (0.25, 0, 0)
    _lashing(0.46, 0.03, 6, cord, pitch=0.01)
    for k in range(3): torus(0.03, 0.006, (0, 0.44 + k * 0.012, 0.03), (0.9, 0, 0), cord, maj=10, mn=4)
    everything_joined("axe"); export("axe")

def m_hammer():
    reset()
    _handle(-0.08, 0.42, 0.02, WOOD(3), 21)
    hd = _knapped((0.07, 0.07, 0.11), STONE(1), 22, sharp=False)
    hd.location = (0, 0.36, 0.03)
    _lashing(0.36, 0.035, 7, FLAT("cord", (0.55, 0.45, 0.28), 0.9), pitch=0.009)
    everything_joined("hammer"); export("hammer")

def m_knife():
    reset()
    _handle(-0.09, 0.09, 0.019, LOG(), 31, bend=0.004)
    _lashing(0.0, 0.021, 9, FLAT("vine", (0.35, 0.45, 0.18), 0.8), pitch=0.012, thick=0.005)
    bl = _knapped((0.014, 0.12, 0.03), FLAT("flint", (0.26, 0.26, 0.29), 0.25), 32)
    for v in bl.data.vertices:
        if v.co.y > 0: v.co.z *= max(0.1, 1 - v.co.y / 0.12)   # taper to a point
    bl.location = (0, 0.19, 0.0)
    everything_joined("knife"); export("knife")

def _spear(name, head_fn, metal=False, seed=40):
    reset()
    head_m = head_fn()
    _handle(-0.3, 1.5, 0.019, WOOD(2) if not metal else DARKWOOD(), seed, bend=0.015)
    if metal:
        cyl(0.04, 0.32, (0, 1.66, 0), (-math.pi / 2, 0, 0), m=head_m, verts=4, r2=0.0)
        cyl(0.028, 0.08, (0, 1.47, 0), (math.pi / 2, 0, 0), m=head_m, verts=10)
    else:
        hd = _knapped((0.016, 0.16, 0.04), head_m, seed + 1)
        for v in hd.data.vertices:
            if v.co.y > 0: v.co.z *= max(0.08, 1 - v.co.y / 0.16)
        hd.location = (0, 1.6, 0)
        _lashing(1.47, 0.022, 8, FLAT("vine", (0.35, 0.45, 0.18), 0.8), pitch=0.011, thick=0.006)
    everything_joined(name); export(name)

def m_spear(): _spear("spear", lambda: STONE(2), seed=40)

def m_hook():
    reset()
    _handle(-0.15, 0.35, 0.02, WOOD(1), 51)
    m = METAL()
    for k in range(3):
        a = k / 3 * 2 * math.pi
        tube_path([(0, 0.35, 0), (math.cos(a) * 0.03, 0.42, math.sin(a) * 0.03), (math.cos(a) * 0.075, 0.5, math.sin(a) * 0.075), (math.cos(a) * 0.07, 0.56, math.sin(a) * 0.07), (math.cos(a) * 0.035, 0.55, math.sin(a) * 0.035)], 0.009, m, 8, "prong", taper=lambda t: 1.0 - 0.5 * t)
    cyl(0.02, 0.06, (0, 0.36, 0), (math.pi / 2, 0, 0), m=m, verts=10)
    _lashing(0.3, 0.024, 6, ROPE(), pitch=0.012)
    everything_joined("hook"); export("hook")

def m_obsidian_tools():
    _spear("spear_obsidian", lambda: OBS(), seed=60)
    reset()
    _handle(-0.1, 0.56, 0.022, WOOD(3), 61)
    hd = _knapped((0.045, 0.08, 0.13), OBS(), 62)
    hd.location = (0, 0.47, 0.12); hd.rotation_euler = (0.25, 0, 0)
    _lashing(0.47, 0.03, 6, FLAT("vine", (0.35, 0.45, 0.18), 0.8), pitch=0.01)
    everything_joined("axe_obsidian"); export("axe_obsidian")

def m_metal_tools():
    reset()
    steel = FLAT("steel", (0.78, 0.8, 0.84), 0.25, 1.0)
    _handle(-0.1, 0.58, 0.022, DARKWOOD(), 71, bend=0.01)
    # forged head: eye + tapered bit with a curved edge
    cyl(0.032, 0.09, (0, 0.5, 0.0), (math.pi / 2, 0, 0), m=steel, verts=14)
    vs, fs = [], []
    for i in range(7):
        t = i / 6
        z = 0.03 + t * 0.2
        hw = 0.03 + t * t * 0.06
        th = 0.02 * (1 - t) + 0.002
        vs += [(-th, 0.5 - hw, z), (th, 0.5 - hw, z), (th, 0.5 + hw, z), (-th, 0.5 + hw, z)]
    for i in range(6):
        a = i * 4
        for q in range(4):
            fs.append((a + q, a + (q + 1) % 4, a + 4 + (q + 1) % 4, a + 4 + q))
    fs.append((0, 1, 2, 3)[::-1]); fs.append((24, 25, 26, 27))
    mesh_from(vs, fs, steel, "bit", False)
    everything_joined("axe_metal"); export("axe_metal")
    _spear("spear_metal", lambda: FLAT("steel", (0.78, 0.8, 0.84), 0.25, 1.0), metal=True, seed=72)

BUILDERS_M14D = [m_axe, m_hammer, m_knife, m_spear, m_hook, m_obsidian_tools, m_metal_tools]

BUILDERS_M12 = [lambda: m_palm(0), lambda: m_palm(1), lambda: m_palm(2), m_boar, m_shark, m_player]
BUILDERS = BUILDERS_M14 + [m_fern] + BUILDERS_M11 + BUILDERS_M10 + BUILDERS_M9 + BUILDERS_M8 + BUILDERS_M7 + BUILDERS_M6 + BUILDERS_M5 + [m_corals, m_kelp, m_starfish, m_shell, m_crab, m_sapling, m_stick, m_vine, m_knife, m_hanging_vine, m_research_table, m_motor, m_pickaxe, m_ore_rock, m_ore, m_eel, m_map_item, m_rope_coil, m_cloth_fold, m_nails, m_hide, m_seeds, m_berries, m_food, m_bandage, m_cups, m_ingot, m_metal_tools, m_smelter, m_desalinator, m_net, m_wreck,
            m_foundation, m_floor, m_wall, m_wall_window, m_wall_door, m_railing, m_stairs, m_roof,
            m_sail, m_helm, m_campfire, m_chest, m_bed, m_purifier, m_crop_plot, m_crop_plant, m_anchor,
            m_plank, m_barrel, m_crate, m_leaves, m_bottle, m_scrap, m_driftlog,
            lambda: m_palm(0), lambda: m_palm(1), lambda: m_palm(2),
            lambda: m_rock(0), lambda: m_rock(1), lambda: m_rock(2),
            lambda: m_bush(0), lambda: m_bush(1), m_grass,
            m_shark, m_fish, m_boar, m_seagull, m_player,
            m_hook, m_hook_head, m_axe, m_hammer, m_spear, m_rod, m_cup, m_coconut, m_stone_item]

if __name__ == "__main__":
    for b in BUILDERS:
        try:
            b()
        except Exception as e:
            import traceback; traceback.print_exc()
            print("FAILED", b)
            sys.exit(1)
