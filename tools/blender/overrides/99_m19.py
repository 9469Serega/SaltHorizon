"""Milestone 19 models: reef decoration, swim-shader fish, jellyfish, spyglass (ph_* = first-pass placeholders, kept as fallbacks).
Conventions: Blender +Z up, forward +Y (= Godot -Z), metres.
Run only some builders: M19_ONLY=coral_table,urchin python3 tools/blender/build_one.py overrides/99_m19.py assets/models"""
import sys, runpy, math, random, os
L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
globals().update({k: v for k, v in L.items() if not k.startswith("__")})
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, noise
import numpy as np

ONLY19 = set(x for x in os.environ.get("M19_ONLY", "").split(",") if x)


def wanted(name):
    return not ONLY19 or name in ONLY19


def export19(name, objs=None, png=False, vcol=False):
    """Atomic export (tmp + rename) so the importer never sees half a file."""
    path = os.path.join(OUT, name + ".glb")
    tmp_dir = os.path.join(OUT, ".tmp"); os.makedirs(tmp_dir, exist_ok=True)
    tmp = os.path.join(tmp_dir, name + ".glb")
    bpy.ops.object.select_all(action="DESELECT")
    objs = objs or [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for o in objs:
        o.select_set(True)
    kw = dict(filepath=tmp, export_format="GLB", use_selection=True, export_apply=True, export_yup=True,
              export_image_format="AUTO" if png else "JPEG", export_jpeg_quality=90)
    if vcol:
        kw["export_vertex_color"] = "ACTIVE"
    bpy.ops.export_scene.gltf(**kw)
    os.replace(tmp, path)
    tris = 0
    for o in objs:
        tris += sum(len(p.vertices) - 2 for p in o.data.polygons)
    print("exported %s tris=%d" % (path, tris))


def ph_join(name, origin=(0, 0, 0)):
    o = everything_joined(name)
    set_origin(o, origin)
    return o



NA = runpy.run_path("tools/blender/overrides/50_nature.py", run_name="lib50")
SC = runpy.run_path("tools/blender/overrides/20_sea_creatures.py", run_name="lib20")
HI = runpy.run_path("tools/blender/overrides/90_hand_items.py", run_name="lib90")
fn2 = HI["fn2"]; grid = HI["grid"]; sst = HI["sst"]; h2n = HI["h2n"]; colr = HI["colr"]


def lerpc(a, b, t):
    """colour lerp: a, b colours or (H, W, 3) arrays, t scalar or (H, W) mask"""
    a = np.asarray(a, np.float32); b = np.asarray(b, np.float32)
    t = np.asarray(t, np.float32)
    if t.ndim == 2:
        t = t[..., None]
    return a + (b - a) * np.clip(t, 0, 1)


def img19(name, arr, noncolor=False):
    arr = np.asarray(arr, np.float32)
    if arr.ndim == 2:
        arr = np.repeat(arr[..., None], 3, 2)
    H, W = arr.shape[:2]
    img = bpy.data.images.new(name, W, H, alpha=False)
    if noncolor:
        img.colorspace_settings.name = "Non-Color"
    rgba = np.ones((H, W, 4), np.float32)
    rgba[:, :, :3] = np.clip(arr[:, :, :3], 0, 1)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img


def mat19(name, rgb, nrm=None, h=None, nstr=1.0, rough=0.8, metal=0.0, rmap=None, mmap=None, double=False,
          emit=None, estr=1.0, nscale=1.0):
    """One material from painted maps: colour, tangent normal (ready map or from height), packed rough/metal."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = img19(name + "_tex", rgb)
    nt.links.new(t.outputs["Color"], bs.inputs["Base Color"])
    nmap = nrm if nrm is not None else (h2n(h, nstr) if h is not None else None)
    if nmap is not None:
        tq = nt.nodes.new("ShaderNodeTexImage"); tq.image = img19(name + "_nrm", nmap, True)
        nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = nscale
        nt.links.new(tq.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bs.inputs["Normal"])
    if rmap is not None or mmap is not None:
        H, W = rgb.shape[:2]
        rr = rmap if rmap is not None else np.full((H, W), rough, np.float32)
        mm = mmap if mmap is not None else np.full((H, W), metal, np.float32)
        tm = nt.nodes.new("ShaderNodeTexImage")
        tm.image = img19(name + "_mr", np.dstack([np.zeros((H, W), np.float32), rr, mm]), True)
        sp = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tm.outputs["Color"], sp.inputs["Color"])
        nt.links.new(sp.outputs["Green"], bs.inputs["Roughness"]); nt.links.new(sp.outputs["Blue"], bs.inputs["Metallic"])
    if emit is not None:
        if isinstance(emit, np.ndarray):
            te = nt.nodes.new("ShaderNodeTexImage"); te.image = img19(name + "_emi", emit)
            nt.links.new(te.outputs["Color"], bs.inputs["Emission Color"])
        else:
            bs.inputs["Emission Color"].default_value = (*emit, 1)
        bs.inputs["Emission Strength"].default_value = estr
    m.use_backface_culling = not double
    return m


def tris_scene(objs=None):
    objs = objs or [o for o in bpy.context.scene.objects if o.type == "MESH"]
    return sum(len(p.vertices) - 2 for o in objs for p in o.data.polygons)


def bake_world(objs=None):
    """apply object transforms into mesh data"""
    bpy.context.view_layer.update()
    for o in (objs or [o for o in bpy.context.scene.objects if o.type == "MESH"]):
        o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)


# ====================================================================== SPYGLASS
# Hand item, tool convention (like the dive lamp / paddle): long axis along +Y, the fist grips the leather
# barrel around y = +0.11 (player.gd puts model y = 0.1 in the fist; the FP fist sits FP_LIFT = 1 cm higher),
# objective (big end) toward +Y, eyepiece toward -Y (toward the player when the item points forward).
# Closed length 0.352 m (y -0.130 .. +0.222). One lathe, one material with a painted atlas:
# u = angle around the tube, v = arc length along the profile (eyepiece lens -> objective lens).
SPY_PROF = [  # (r, z, zone)   zone of the segment that STARTS at this point: g glass, k black, b brass, p polished draw, l leather
    (0.0, -0.1268, "g"), (0.0042, -0.1266, "k"), (0.0050, -0.1282, "b"), (0.0090, -0.1300, "b"), (0.0126, -0.1296, "b"),
    (0.0136, -0.1284, "b"), (0.0139, -0.1250, "b"), (0.0135, -0.1200, "b"), (0.0118, -0.1188, "b"),
    (0.0106, -0.1180, "p"), (0.0106, -0.1135, "b"), (0.0114, -0.1130, "b"), (0.0114, -0.1112, "p"), (0.0106, -0.1106, "p"),
    (0.0106, -0.0960, "b"), (0.0126, -0.0954, "b"), (0.0129, -0.0940, "b"), (0.0129, -0.0890, "b"), (0.0124, -0.0884, "b"),
    (0.0150, -0.0880, "p"), (0.0150, -0.0520, "b"), (0.0170, -0.0514, "b"), (0.0174, -0.0500, "b"), (0.0174, -0.0448, "b"),
    (0.0168, -0.0442, "b"), (0.0188, -0.0438, "p"), (0.0188, -0.0090, "b"), (0.0208, -0.0084, "b"), (0.0213, -0.0070, "b"),
    (0.0213, -0.0012, "b"), (0.0222, -0.0006, "b"), (0.0226, 0.0040, "b"), (0.0226, 0.0110, "b"), (0.0222, 0.0128, "l"),
    (0.0226, 0.0150, "l"), (0.0229, 0.0400, "l"), (0.0230, 0.1000, "l"), (0.0229, 0.1600, "l"), (0.0226, 0.1855, "l"),
    (0.0222, 0.1875, "b"), (0.0226, 0.1893, "b"), (0.0226, 0.1985, "b"), (0.0232, 0.2000, "b"), (0.0246, 0.2018, "b"),
    (0.0249, 0.2120, "b"), (0.0246, 0.2205, "b"), (0.0236, 0.2222, "b"), (0.0218, 0.2220, "b"), (0.0208, 0.2196, "k"),
    (0.0200, 0.2150, "k"), (0.0194, 0.2146, "g"), (0.0, 0.2160, "g")]


def spy_tex(S=1024, W=512):
    """atlas rows = profile arc length, cols = angle"""
    prof = SPY_PROF
    Ls = [0.0]
    for j in range(1, len(prof)):
        Ls.append(Ls[-1] + math.hypot(prof[j][0] - prof[j - 1][0], prof[j][1] - prof[j - 1][1]))
    tot = Ls[-1]
    u, v = grid(S, W)
    lv = v * tot                                   # arc length (m) of each row
    seg = np.clip(np.searchsorted(np.array(Ls), lv[:, 0], side="right") - 1, 0, len(prof) - 2)
    zone = np.array([prof[j][2] for j in seg])[:, None] * np.ones((1, W), dtype=object)
    zpos = np.array([prof[j][1] + (prof[j + 1][1] - prof[j][1]) * ((l - Ls[j]) / max(Ls[j + 1] - Ls[j], 1e-9))
                     for j, l in zip(seg, lv[:, 0])], np.float32)[:, None] * np.ones((1, W), np.float32)
    isb = (zone == "b"); isp = (zone == "p"); isl = (zone == "l"); isg = (zone == "g"); isk = (zone == "k")
    n1 = fn2(S, W, 40, 40, 1901); n2 = fn2(S, W, 6, 6, 1902); n3 = fn2(S, W, 1.2, 60, 1903)   # n3: circumferential streaks
    # ---- brass: warm, tarnished brown in hollows, bright on the worn high spots, fine turned rings
    turned = 0.5 + 0.5 * np.sin(lv * 2 * math.pi / 0.0007)
    tarn = np.clip(0.5 + 0.35 * n1 + 0.15 * n2, 0, 1)
    brass = lerpc((0.80, 0.62, 0.30), (0.50, 0.36, 0.16), tarn * 0.75)
    brass = brass * (0.97 + 0.015 * turned + 0.03 * n3)[..., None]
    verd = np.clip(n1 * 0.7 + n2 * 0.5 - 1.5, 0, 1)
    brass = lerpc(brass, (0.30, 0.45, 0.36), verd * 0.7)
    dent = np.clip(fn2(S, W, 3, 3, 1904) - 2.2, 0, 1)
    brass = lerpc(brass, brass * 0.8, dent * 0.4)
    # draw tubes: polished by use, brighter, fine scratches round the tube, a sliding-wear band at both ends
    pol = lerpc((0.80, 0.58, 0.25), (0.58, 0.40, 0.17), np.clip(0.4 + 0.3 * n1, 0, 1) * 0.6)
    pol = pol * (0.96 + 0.04 * n3 + 0.01 * turned)[..., None]
    pol = lerpc(pol, (0.36, 0.25, 0.12), np.clip(n2 * 0.4 + n1 * 0.4 - 0.7, 0, 1) * 0.6)
    # ---- leather: dark brown, pebbled grain, worn paler where the fist grips, seam + stitches along u = 0.5
    d1, d2, cid = SC["cellular"](S, W, 260, 70, 1905)
    peb = np.clip((d2 - d1) * 2.5, 0, 1)
    wear = np.exp(-((zpos - 0.11) / 0.05) ** 2) * (0.6 + 0.4 * np.clip(n2 * 0.5 + 0.5, 0, 1))
    lea = lerpc((0.24, 0.13, 0.07), (0.13, 0.07, 0.04), np.clip(0.5 + 0.4 * n1, 0, 1))
    lea = lea * (0.85 + 0.2 * peb)[..., None]
    lea = lerpc(lea, (0.42, 0.27, 0.15), wear * 0.55)
    du = np.abs(u - 0.5) * W * 2 * math.pi * 0.023 / W       # metres from the seam
    seam = np.exp(-(du / 0.0007) ** 2)
    st_on = (np.sin(zpos * 2 * math.pi / 0.0042) > 0.1) & (np.abs(du - 0.0022) < 0.0006)
    stitch = st_on.astype(np.float32)
    lea = lerpc(lea, lea * 0.55, seam)
    lea = lerpc(lea, (0.62, 0.52, 0.36), stitch * 0.85)
    edge_l = np.exp(-((zpos - 0.0135) / 0.003) ** 2) + np.exp(-((zpos - 0.186) / 0.003) ** 2)
    lea = lerpc(lea, lea * 0.6, np.clip(edge_l, 0, 1))
    # ---- glass: dark, slightly blue-violet coated lens
    rr = np.abs(zpos) * 0 + 0.0
    gl = lerpc((0.06, 0.07, 0.10), (0.12, 0.10, 0.18), np.clip(0.5 + 0.3 * n2, 0, 1))
    col = np.zeros((S, W, 3), np.float32)
    col[isb] = brass[isb]; col[isp] = pol[isp]; col[isl] = lea[isl]; col[isg] = gl[isg]
    col[isk] = np.array((0.03, 0.03, 0.03), np.float32)
    rough = np.where(isb, 0.42 + 0.2 * tarn, 0.0) + np.where(isp, 0.25 + 0.1 * np.abs(n3), 0.0) + \
        np.where(isl, 0.62 - 0.15 * wear, 0.0) + np.where(isg, 0.05, 0.0) + np.where(isk, 0.85, 0.0)
    metal = np.where(isb | isp, 1.0 - 0.6 * verd, 0.0) + np.where(isg, 0.25, 0.0)
    h = np.where(isl, 0.6 * peb - 1.6 * seam + 0.8 * stitch, 0.0) + np.where(isb | isp, 0.03 * turned - 0.6 * dent, 0.0)
    return col, h, rough.astype(np.float32), metal.astype(np.float32)


def m_spyglass():
    reset()
    col, h, rr, mt = spy_tex()
    m = mat19("spyglass", col, h=h, nstr=1.2, rough=0.4, rmap=rr, mmap=mt)
    o = HI["lathe"]([(r, z) for (r, z, _) in SPY_PROF], 24, m, "spyglass", uv_unit=True)
    # sharp shading on the small flat rings: split by angle (keeps the smooth tube faces smooth)
    o.data.transform(Matrix.Rotation(-math.pi / 2, 4, "X"))        # lathe Z -> +Y
    o.data.transform(Matrix.Translation((0.0, 0.0, 0.0)))
    bpy.context.view_layer.objects.active = o
    try:
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True)
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(50))
    except Exception as e:
        print("smooth by angle:", e)
    o.name = "spyglass"
    export19("spyglass", [o])


# ====================================================================== UNDERWATER DECORATION (scattered by the hundred)
# One material per model (painted atlas: colour + tangent normal + roughness), origin at the base centre on the
# seabed (z = 0), a few cm of every model sunk below z = 0 so it sits on uneven ground.
tube19 = NA["tube"]; mk19 = NA["mk"]; fbm19 = NA["fbm"]; dots19 = NA["stamp_dots"]
vnoise = SC["vnoise"]; cellular = SC["cellular"]


class Atl:
    """Painted atlas: colour, height (-> normal map) and roughness, regions in uv units (u0, v0, u1, v1)."""
    def __init__(self, W, H=None):
        H = H or W
        self.W, self.H = W, H
        self.rgb = np.full((H, W, 3), 0.5, np.float32)
        self.h = np.zeros((H, W), np.float32)
        self.r = np.full((H, W), 0.8, np.float32)
        self.pad = 2.0

    def px(self, reg):
        u0, v0, u1, v1 = reg
        return int(round(u0 * self.W)), int(round(v0 * self.H)), int(round(u1 * self.W)), int(round(v1 * self.H))

    def paint(self, reg, fn):
        """fn(H, W) -> (rgb, height, rough)"""
        x0, y0, x1, y1 = self.px(reg)
        c, h, r = fn(y1 - y0, x1 - x0)
        self.rgb[y0:y1, x0:x1] = c
        self.h[y0:y1, x0:x1] = h
        self.r[y0:y1, x0:x1] = r

    def uv(self, reg, u, v, wrap_u=False):
        u0, v0, u1, v1 = reg
        pu = self.pad / self.W; pv = self.pad / self.H
        if not wrap_u:
            u = min(1.0, max(0.0, u))
        v = min(1.0, max(0.0, v))
        return (u0 + pu + (u1 - u0 - 2 * pu) * u, v0 + pv + (v1 - v0 - 2 * pv) * v)

    def material(self, name, nstr=1.0, metal=0.0, double=False, emit=None, estr=1.0):
        # normal from height per region would bleed across borders a little: harmless with padding
        return mat19(name, self.rgb, h=self.h, nstr=nstr, rough=0.8, rmap=self.r, metal=metal, double=double,
                     emit=emit, estr=estr)


def remap_uv(o, fn):
    """fn(u, v) -> (u', v') for every loop uv"""
    uvl = o.data.uv_layers.active.data
    for d in uvl:
        d.uv = fn(d.uv.x, d.uv.y)


def uvg(H, W):
    v, u = np.mgrid[0:H, 0:W].astype(np.float32)
    return (u + 0.5) / W, (v + 0.5) / H


def tnoise(H, W, cy, cx, seed, oct=4):
    """tileable fbm, ~0..1"""
    return fbm19(H, W, cy, cx, seed, oct)


def sunk(objs=None, z=-0.04):
    """make sure the lowest verts reach below the seabed (scatter on slopes)"""
    pass


def join19(name, objs=None):
    objs = objs or [o for o in bpy.context.scene.objects if o.type == "MESH"]
    o = join(objs, name) if len(objs) > 1 else objs[0]
    o.name = name
    for p in o.data.polygons:
        pass
    return o


def finish19(name, png=False):
    o = join19(name)
    print("TRIS", name, tris_scene([o]))
    export19(name, [o], png=png)
    return o


def lump_rock(R, H, seed, nseg=10, nring=5, sink=0.05, flat=0.25, fine=1.0):
    """Low-poly lumpy rock (UV sphere, noisy radius), z from -sink to H. Returns verts/faces/uv(spherical)."""
    rnd = random.Random(seed)
    so = Vector((seed * 3.1, seed * 1.7, seed * 0.9))
    verts, uvs = [], []
    for j in range(nring + 1):
        th = (math.pi / 2) * j / nring           # 0 = equator(bottom ring) .. pi/2 = top
        for i in range(nseg):
            a = 2 * math.pi * i / nseg
            d = Vector((math.cos(a) * math.cos(th), math.sin(a) * math.cos(th), math.sin(th)))
            k = 1 + 0.26 * noise.noise(d * 1.6 + so) + 0.1 * noise.noise(d * 4.0 + so) + 0.04 * fine * noise.noise(d * 9.0 + so)
            p = Vector((d.x * R * k, d.y * R * k * 0.85, d.z * H * k))
            if j == 0:
                p.z = -sink
            verts.append(p); uvs.append((i / nseg, j / nring))
    top = len(verts); verts.append(Vector((0, 0, H * (1 + 0.2 * noise.noise(so))))); uvs.append((0.5, 1.0))
    faces, fuv = [], []
    for j in range(nring):
        for i in range(nseg):
            i2 = (i + 1) % nseg
            a, b, c, d = j * nseg + i, j * nseg + i2, (j + 1) * nseg + i2, (j + 1) * nseg + i
            if j == nring - 1:
                faces.append((a, b, top)); fuv.append([uvs[a], (uvs[a][0] + 1 / nseg, uvs[b][1]), (uvs[a][0] + 0.5 / nseg, 1.0)])
            else:
                faces.append((a, b, c, d)); fuv.append([uvs[a], (uvs[a][0] + 1 / nseg, uvs[b][1]), (uvs[a][0] + 1 / nseg, uvs[c][1]), uvs[d]])
    return verts, faces, fuv


# ---------------------------------------------------------------------- texture recipes (rgb, h, rough)
def T_limestone(H, W, seed, base=(0.55, 0.52, 0.45), pink=0.4, green=0.3):
    """dead-coral limestone: pitted, coralline algae (pink crust), turf algae (olive fuzz)"""
    n = tnoise(H, W, 4, 4, seed); n2 = tnoise(H, W, 16, 16, seed + 1)
    d1, d2, _ = cellular(H, W, max(2, H // 12), max(2, W // 12), seed + 2)
    pits = (1 - sst(0.0, 0.1, d1)) * sst(0.5, 0.65, tnoise(H, W, 6, 6, seed + 5)) * 0.7
    col = lerpc(np.asarray(base) * 0.7, np.asarray(base) * 1.1, n * 0.7 + 0.3 * n2)
    pk = sst(0.55, 0.7, tnoise(H, W, 3, 3, seed + 3)) * pink
    col = lerpc(col, (0.70, 0.45, 0.52), pk * (0.7 + 0.3 * n2))
    gr = sst(0.5, 0.66, tnoise(H, W, 5, 5, seed + 4)) * green
    col = lerpc(col, (0.33, 0.36, 0.20), gr * (0.6 + 0.4 * n2))
    col = lerpc(col, (0.16, 0.15, 0.12), pits * 0.6)
    h = 0.6 * n2 - 0.8 * pits + 0.3 * pk + 0.4 * gr * n2
    return col, h, 0.85 + 0.1 * n2


def T_coralbranch(H, W, seed, body, tip=None, tip_from=0.8, pore=(0.3, 0.2, 0.2), cups=1.0, cup_r=(1.6, 2.6)):
    """branch coral skin (u around, v along to the tip): corallite cups with dark pores, pale growing tips"""
    n = tnoise(H, W, 4, 4, seed)
    dc = dots19(H, W, int(420 * cups * W * H / 65536), cup_r[0], cup_r[1], seed + 1)
    dp = dots19(H, W, int(420 * cups * W * H / 65536), 0.6, 0.9, seed + 1)
    col = np.ones((H, W, 3), np.float32) * np.asarray(body, np.float32) * (0.88 + 0.22 * (n - 0.5))[..., None]
    col = lerpc(col, np.minimum(1, np.asarray(body) * 1.2 + 0.05), sst(0.2, 0.7, dc) * 0.6)
    col = lerpc(col, pore, sst(0.3, 0.9, dp) * 0.55)
    if tip is not None:
        _, V = uvg(H, W)
        tw = sst(tip_from, 1.0, V + 0.05 * (n - 0.5))
        col = lerpc(col, tip, tw)
    h = 0.5 * dc - 0.5 * sst(0.3, 0.9, dp) + 0.2 * n
    return col, h, 0.7 + 0.1 * n


# ---------------------------------------------------------------------- coral_table
def m_coral_table():
    """Table coral: one broad lobed plate (1.4 m) on a short thick trunk that grows out of a dead-coral boulder.
    Plate top: dense carpet of short upright branchlets (normal map) in olive-brown, a pale violet-cream
    growing rim; underside: radial branch network; trunk/boulder: limestone with coralline crust."""
    reset(); rnd = random.Random(1901)
    A = Atl(1024)
    R_TOP = (0.0, 0.0, 0.5, 0.5); R_BOT = (0.5, 0.0, 1.0, 0.5); R_STEM = (0.0, 0.5, 0.5, 1.0); R_ROCK = (0.5, 0.5, 1.0, 1.0)

    def top_tex(H, W):
        U, V = uvg(H, W)
        dx = U * 2 - 1; dy = V * 2 - 1
        r = np.sqrt(dx * dx + dy * dy) / 0.96; th = np.arctan2(dy, dx)
        n = tnoise(H, W, 6, 6, 1902); n2 = tnoise(H, W, 30, 30, 1903); n3 = tnoise(H, W, 12, 12, 1910)
        pole = sst(0.02, 0.12, r)
        # fused radiating branches: fine lines whose count doubles outward (branches fork as the table grows)
        k = np.where(r < 0.35, 90, np.where(r < 0.7, 180, 360)).astype(np.float32)
        ph = th * k / (2 * math.pi) + 1.5 * n3
        lines = np.abs((ph % 1.0) - 0.5) * 2              # 0 on a branch axis, 1 between
        br = (1 - sst(0.25, 0.75, lines)) * pole
        # upright branchlet tips: dots, densest toward the rim
        tips = dots19(H, W, 7000, 1.0, 1.9, 1904)
        tips = tips * (0.5 + 0.5 * sst(0.2, 0.9, r))
        growth = 0.5 + 0.5 * np.sin(r * 2 * math.pi * 9 + 4 * n)
        base = lerpc((0.38, 0.31, 0.20), (0.56, 0.47, 0.32), n * 0.8 + 0.2 * n2)
        base = lerpc(base, (0.44, 0.40, 0.30), sst(0.55, 0.8, tnoise(H, W, 3, 3, 1905)) * 0.6)
        col = base * (0.72 + 0.28 * br + 0.05 * growth)[..., None]
        col = lerpc(col, (0.74, 0.66, 0.50), sst(0.3, 0.9, tips) * 0.7)
        rim = sst(0.86, 0.985, r + 0.03 * (n - 0.5))
        col = lerpc(col, (0.72, 0.66, 0.74), rim * 0.8)
        col = lerpc(col, (0.86, 0.84, 0.86), sst(0.965, 1.0, r) * 0.7)
        h = 1.1 * tips + 0.6 * br + 0.1 * growth + 0.15 * n2
        return col, h, 0.72 + 0.12 * n2

    def bot_tex(H, W):
        U, V = uvg(H, W)
        dx = U * 2 - 1; dy = V * 2 - 1
        r = np.sqrt(dx * dx + dy * dy) / 0.96; th = np.arctan2(dy, dx)
        n = tnoise(H, W, 8, 8, 1906)
        net = 0.5 + 0.5 * np.sin(th * (24 + 90 * r) + 3 * n)
        net = sst(0.55, 0.95, net)
        col = lerpc((0.26, 0.24, 0.18), (0.42, 0.38, 0.28), net * 0.8 + 0.2 * n)
        col = lerpc(col, (0.55, 0.38, 0.45), sst(0.6, 0.75, tnoise(H, W, 4, 4, 1907)) * 0.5)
        col = lerpc(col, (0.70, 0.64, 0.66), sst(0.85, 1.0, r) * 0.5)
        return col, 0.8 * net + 0.2 * n, 0.9

    A.paint(R_TOP, top_tex); A.paint(R_BOT, bot_tex)
    A.paint(R_STEM, lambda H, W: T_coralbranch(H, W, 1908, (0.44, 0.40, 0.30), tip=None, pore=(0.2, 0.18, 0.14)))
    A.paint(R_ROCK, lambda H, W: T_limestone(H, W, 1909, pink=0.55, green=0.35))
    m = A.material("coral_table", nstr=3.0)
    # ---- plate
    C = Vector((0.03, -0.02, 0.36)); RM = 0.70
    segs, rings = 36, 7
    seed = 3.7

    def rad(a):
        r = 1 + 0.12 * noise.noise(Vector((math.cos(a) * 1.2 + seed, math.sin(a) * 1.2, 0.3))) + 0.06 * math.sin(a * 7 + 1.1)
        # two deep bays between lobes
        for (ab, w, dpt) in ((1.3, 0.22, 0.22), (3.9, 0.18, 0.16)):
            da = math.atan2(math.sin(a - ab), math.cos(a - ab))
            r -= dpt * math.exp(-(da / w) ** 2)
        return RM * r * 0.94

    tilt = Vector((0.07, -0.05, 0))

    def ztop(f, a):
        rr = rad(a) * f
        x, y = math.cos(a) * rr, math.sin(a) * rr
        z = C.z + 0.05 * f ** 2.2 + 0.035 * f ** 6 + x * tilt.x + y * tilt.y
        z += 0.012 * noise.noise(Vector((x * 4, y * 4, 1.0))) * f
        return z

    def thick(f):
        return 0.045 * (1 - f) ** 0.7 + 0.012

    vs, fs, uv = [], [], []
    top_rows, bot_rows = [], []
    for side, rows in ((0, top_rows), (1, bot_rows)):
        ci = len(vs)
        vs.append(Vector((C.x, C.y, ztop(0, 0) - (thick(0) if side else 0))))
        uv.append(A.uv(R_TOP if side == 0 else R_BOT, 0.5, 0.5))
        rows.append([ci])
        for j in range(1, rings + 1):
            f = (j / rings) ** 0.85
            row = []
            for i in range(segs):
                a = 2 * math.pi * i / segs
                rr = rad(a) * f
                z = ztop(f, a) - (thick(f) if side else 0.0)
                vs.append(Vector((C.x + math.cos(a) * rr, C.y + math.sin(a) * rr, z)))
                uv.append(A.uv(R_TOP if side == 0 else R_BOT, 0.5 + 0.48 * f * math.cos(a), 0.5 + 0.48 * f * math.sin(a)))
                row.append(len(vs) - 1)
            rows.append(row)
    fuv = []
    for side, rows in ((0, top_rows), (1, bot_rows)):
        for j in range(rings):
            for i in range(segs):
                i2 = (i + 1) % segs
                if j == 0:
                    f = (rows[0][0], rows[1][i], rows[1][i2])
                else:
                    f = (rows[j][i], rows[j + 1][i], rows[j + 1][i2], rows[j][i2])
                if side == 1:
                    f = f[::-1]
                fs.append(f); fuv.append([uv[k] for k in f])
    # rim band (top texture rim colour)
    for i in range(segs):
        i2 = (i + 1) % segs
        f = (top_rows[-1][i], bot_rows[-1][i], bot_rows[-1][i2], top_rows[-1][i2])
        fs.append(f)
        a1 = 2 * math.pi * i / segs; a2 = 2 * math.pi * (i + 1) / segs
        fuv.append([A.uv(R_TOP, 0.5 + 0.48 * math.cos(a1), 0.5 + 0.48 * math.sin(a1)), A.uv(R_TOP, 0.5 + 0.495 * math.cos(a1), 0.5 + 0.495 * math.sin(a1)),
                    A.uv(R_TOP, 0.5 + 0.495 * math.cos(a2), 0.5 + 0.495 * math.sin(a2)), A.uv(R_TOP, 0.5 + 0.48 * math.cos(a2), 0.5 + 0.48 * math.sin(a2))])
    # top / bottom faces were wound so that normals point up / down
    plate = mk19(vs, fs, fuv, m, "plate", True)
    # ---- trunk: thick, short, flaring into the boulder and under the plate
    foot = Vector((0.0, 0.0, 0.10))
    top_ = C - Vector((0, 0, 0.035))
    pts = [foot + (top_ - foot) * t + Vector((0.03 * math.sin(t * math.pi), -0.012 * math.sin(t * math.pi), 0)) for t in np.linspace(0, 1, 6)]
    tr = tube19(pts, lambda t: 0.085 * (1.25 - 0.55 * t + 0.6 * t ** 4), m, 9, "trunk", u_rep=1, v_fit=True, cap=False,
                rnoise=0.12, nfreq=9, seed=2)
    remap_uv(tr, lambda u, v: A.uv(R_STEM, u % 1.0, v, True))
    # support branches fanning out under the plate
    for j in range(6):
        a = j / 6 * 2 * math.pi + rnd.uniform(-0.3, 0.3)
        d = Vector((math.cos(a), math.sin(a), 0))
        p0 = C - Vector((0, 0, 0.04)); p1 = C + d * rad(a) * rnd.uniform(0.35, 0.55) - Vector((0, 0, thick(0.5) + 0.003))
        p1.z = ztop(0.5, a) - thick(0.5) + 0.004 - 0.008
        b = tube19([p0, p0.lerp(p1, 0.5) - Vector((0, 0, 0.012)), p1], lambda t: 0.032 * (1 - 0.6 * t), m, 5, "sup", u_rep=1,
                   v_fit=True, cap=True)
        remap_uv(b, lambda u, v: A.uv(R_STEM, u % 1.0, v, True))
    # ---- dead-coral boulder the colony grew on
    for (lc, R_, H_, sd) in (((0.0, 0.0), 0.26, 0.16, 11), ((0.16, -0.12), 0.15, 0.09, 12), ((-0.14, 0.1), 0.13, 0.07, 13)):
        v_, f_, u_ = lump_rock(R_, H_, sd, 12, 4, 0.06)
        o = mk19([p + Vector((lc[0], lc[1], 0)) for p in v_], f_, [[A.uv(R_ROCK, a % 1.0, b, True) for (a, b) in q] for q in u_], m, "rock", True)
    finish19("coral_table")


# ---------------------------------------------------------------------- coral_staghorn
def m_coral_staghorn():
    """Staghorn thicket (~1.2 m wide, ~0.65 m tall): cylindrical antler branches forking 2-3 times from a rubble
    mound; tan-ochre with pale cream-lilac growing tips. 5-sided tubes; v = distance from the root / max."""
    reset(); rnd = random.Random(1920)
    A = Atl(512)
    R_BR = (0.0, 0.0, 0.5, 1.0); R_ROCK = (0.5, 0.0, 1.0, 0.5); R_RUB = (0.5, 0.5, 1.0, 1.0)
    A.paint(R_BR, lambda H, W: T_coralbranch(H, W, 1921, (0.66, 0.52, 0.36), tip=(0.80, 0.72, 0.80), tip_from=0.8,
                                             pore=(0.30, 0.20, 0.14), cups=1.3, cup_r=(1.3, 2.2)))
    A.paint(R_ROCK, lambda H, W: T_limestone(H, W, 1922, pink=0.4, green=0.45))

    def rubble(H, W):
        c, h, r = T_coralbranch(H, W, 1923, (0.62, 0.60, 0.56), pore=(0.4, 0.38, 0.34))
        n = tnoise(H, W, 5, 5, 1924)
        c = lerpc(c, (0.36, 0.38, 0.26), sst(0.5, 0.7, n) * 0.6)
        return c, h, 0.9
    A.paint(R_RUB, rubble)
    m = A.material("coral_staghorn", nstr=2.5)
    LMAX = 0.6
    segs = []

    def grow(p, d, L, r, depth, dist):
        side = d.cross(Vector((0, 0, 1)))
        if side.length < 1e-3: side = Vector((1, 0, 0))
        side.normalize()
        wob = side * rnd.uniform(-0.07, 0.07) + d.cross(side) * rnd.uniform(-0.07, 0.07)
        pts = [p + d * L * t + wob * L * math.sin(math.pi * t) for t in (0.0, 0.5, 1.0)]
        end = pts[-1]; dn = (pts[-1] - pts[-2]).normalized()
        terminal = depth == 0
        r1 = r * (0.55 if terminal else 0.86)
        segs.append((pts, r, r1, dist, dist + L, terminal))
        if terminal:
            return
        nb = 2 if rnd.random() < 0.8 else 3
        for i in range(nb):
            ax = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.2, 0.2))).cross(dn).normalized()
            ang = rnd.uniform(0.3, 0.65) * (1 if i else rnd.uniform(0.1, 0.5))
            nd = (Matrix.Rotation(ang, 3, ax) @ dn)
            nd = (nd + Vector((0, 0, 0.35))).normalized()
            grow(end, nd, L * rnd.uniform(0.85, 1.05), r * 0.84, depth - 1, dist + L)

    nmain = 8
    for k in range(nmain):
        a = k / nmain * 2 * math.pi + rnd.uniform(-0.25, 0.25)
        el = rnd.uniform(0.35, 0.85) if k % 3 else rnd.uniform(0.9, 1.2)
        d = Vector((math.cos(a) * math.cos(el), math.sin(a) * math.cos(el), math.sin(el)))
        p0 = Vector((math.cos(a) * rnd.uniform(0.02, 0.12), math.sin(a) * rnd.uniform(0.02, 0.12), 0.05))
        grow(p0, d, rnd.uniform(0.17, 0.22), 0.03, 2, 0.0)
    print("staghorn segments", len(segs))
    for (pts, r0, r1, d0, d1, term) in segs:
        Lseg = (pts[-1] - pts[0]).length
        o = tube19(pts, lambda t, r0=r0, r1=r1: r0 + (r1 - r0) * t, m, 5, "br", u_rep=1, v0=d0 / LMAX,
                   v_scale=(d1 - d0) / max(Lseg, 1e-6) / LMAX, cap=term)
        remap_uv(o, lambda u, v: A.uv(R_BR, u % 1.0, v, True))
    # rubble mound of broken branches + a dead-coral stone the colony is cemented to
    v_, f_, u_ = lump_rock(0.2, 0.09, 1925, 12, 3, 0.05)
    mk19(v_, f_, [[A.uv(R_ROCK, a % 1.0, b, True) for (a, b) in q] for q in u_], m, "base", True)
    finish19("coral_staghorn")


# ---------------------------------------------------------------------- coral_soft
def m_coral_soft():
    """Finger leather coral (~0.6 m): a fleshy cream stalk crowned by ~20 soft, blunt, sometimes forked fingers
    that bend outward and up, pastel lilac-pink, covered in tiny extended polyps (fuzzy dots in the normal map)."""
    reset(); rnd = random.Random(1931)
    A = Atl(512)
    R_SK = (0.0, 0.0, 1.0, 0.75); R_ROCK = (0.0, 0.75, 1.0, 1.0)

    def skin(H, W):
        U, V = uvg(H, W)
        n = tnoise(H, W, 4, 8, 1931); n2 = tnoise(H, W, 16, 32, 1932)
        pol = dots19(H, W, int(11000 * W * H / (512 * 384)), 0.8, 1.4, 1933)
        col = lerpc((0.80, 0.74, 0.62), (0.78, 0.62, 0.74), sst(0.2, 0.55, V))
        col = lerpc(col, (0.88, 0.76, 0.86), sst(0.85, 1.0, V) * 0.6)
        col = col * (0.9 + 0.14 * (n - 0.5) + 0.06 * (n2 - 0.5))[..., None]
        col = lerpc(col, (0.95, 0.90, 0.92), sst(0.3, 0.9, pol) * 0.35)
        wr = tnoise(H, W, 30, 3, 1934)                  # longitudinal wrinkles of the contracted skin
        h = 0.8 * pol + 0.4 * sst(0.4, 0.7, wr) + 0.2 * n2
        return col, h, 0.55 + 0.1 * n2
    A.paint(R_SK, skin)
    A.paint(R_ROCK, lambda H, W: T_limestone(H, W, 1935, pink=0.5, green=0.4))
    m = A.material("coral_soft", nstr=1.8)
    VT = 0.35                                            # v where the fingers start
    trunk = [Vector((0, 0, -0.03)), Vector((0.006, 0.0, 0.04)), Vector((0.0, 0.006, 0.10)), Vector((0.0, 0.0, 0.135))]
    o = tube19(trunk, lambda t: 0.115 - 0.03 * t - 0.02 * t ** 6, m, 11, "trunk", u_rep=1, v0=0.0, v_scale=VT / 0.17, cap=True,
               rnoise=0.07, nfreq=9, seed=1)
    remap_uv(o, lambda u, v: A.uv(R_SK, u % 1.0, v, True))
    gold = math.pi * (3 - math.sqrt(5))
    NF = 19
    for k in range(NF):
        t = (k + 0.5) / NF
        a = k * gold + rnd.uniform(-0.2, 0.2)
        rr = 0.075 * math.sqrt(t)
        d0 = Vector((math.cos(a), math.sin(a), 0))
        root = Vector((d0.x * rr * 0.7, d0.y * rr * 0.7, 0.10 + 0.02 * (1 - t)))
        el = math.radians(80 - 55 * t + rnd.uniform(-8, 8))          # inner ones upright, outer ones spread
        L = rnd.uniform(0.15, 0.24) * (1.1 - 0.2 * t)
        r0 = rnd.uniform(0.024, 0.031)
        fd = Vector((d0.x * math.cos(el), d0.y * math.cos(el), math.sin(el)))
        pts = []
        for q in range(5):
            u = q / 4
            # bend: outward first then turning up at the tip
            up = Vector((0, 0, 1)) * (0.25 * u * u * (1 - math.sin(el)) * L)
            pts.append(root + fd * L * u + up + d0 * 0.02 * math.sin(u * math.pi))
        fork = rnd.random() < 0.35 and t > 0.3
        if fork:
            mid = pts[2]
            o = tube19(pts[:3], lambda u_, r0=r0: r0 * (1 - 0.1 * u_), m, 7, "finger", u_rep=1, v0=VT, v_scale=0.3 / (L * 0.5), cap=False)
            remap_uv(o, lambda u, v: A.uv(R_SK, u % 1.0, v, True))
            dn = (pts[2] - pts[1]).normalized()
            side = dn.cross(Vector((0, 0, 1))).normalized()
            for sgn in (-1, 1):
                d2 = (dn + side * sgn * 0.45 + Vector((0, 0, 0.25))).normalized()
                L2 = L * rnd.uniform(0.4, 0.55)
                p2 = [mid - dn * 0.01 + d2 * L2 * u for u in (0.0, 0.5, 1.0)]
                o = tube19(p2, lambda u_, r0=r0: r0 * (0.85 - 0.12 * u_), m, 6, "fork", u_rep=1, v0=VT + 0.3, v_scale=(1 - VT - 0.3) / (L2 + r0), cap=True)
                remap_uv(o, lambda u, v: A.uv(R_SK, u % 1.0, v, True))
        else:
            o = tube19(pts, lambda u_, r0=r0: r0 * (1 - 0.22 * u_), m, 7, "finger", u_rep=1, v0=VT, v_scale=(1 - VT) / (L + r0), cap=True)
            remap_uv(o, lambda u, v: A.uv(R_SK, u % 1.0, v, True))
    v_, f_, u_ = lump_rock(0.19, 0.065, 1936, 14, 4, 0.05)
    mk19(v_, f_, [[A.uv(R_ROCK, a % 1.0, b, True) for (a, b) in q] for q in u_], m, "base", True)
    finish19("coral_soft")


# ---------------------------------------------------------------------- sponges
def lathe_uv(prof, n, m, A, reg, name="lathe", rfn=None, zone_v=None):
    """Revolve (r, z) around Z with atlas uvs: u = angle, v = profile arc length / total (or zone_v[j])."""
    Ls = [0.0]
    for j in range(1, len(prof)):
        Ls.append(Ls[-1] + math.hypot(prof[j][0] - prof[j - 1][0], prof[j][1] - prof[j - 1][1]))
    tot = Ls[-1]
    vs, rings = [], []
    for j, (r, z) in enumerate(prof):
        ring = []
        for k in range(n):
            a = 2 * math.pi * k / n
            rr = r * (rfn(j, k, a, z) if rfn else 1.0)
            vs.append(Vector((math.cos(a) * rr, math.sin(a) * rr, z))); ring.append(len(vs) - 1)
        rings.append(ring)
    fs, fuv = [], []
    for j in range(len(prof) - 1):
        va = zone_v[j] if zone_v else Ls[j] / tot; vb = zone_v[j + 1] if zone_v else Ls[j + 1] / tot
        for k in range(n):
            k2 = (k + 1) % n
            fs.append((rings[j][k], rings[j][k2], rings[j + 1][k2], rings[j + 1][k]))
            fuv.append([A.uv(reg, k / n, va), A.uv(reg, (k + 1) / n, va), A.uv(reg, (k + 1) / n, vb), A.uv(reg, k / n, vb)])
    return mk19(vs, fs, fuv, m, name, True)


def T_sponge(H, W, seed, outer, inner, lip_v=(0.62, 0.7)):
    """porous sponge skin; v: outer wall (0..lip0), lip, inner wall (lip1..1, darker)"""
    U, V = uvg(H, W)
    n = tnoise(H, W, 4, 8, seed); n2 = tnoise(H, W, 24, 48, seed + 1)
    d1, d2, _ = cellular(H, W, max(2, H // 10), max(2, W // 10), seed + 2)
    pores = 1 - sst(0.0, 0.2, d1)
    knob = sst(0.3, 0.8, d2 - d1)
    col = lerpc(np.asarray(outer) * 0.8, np.asarray(outer) * 1.12, n * 0.7 + 0.3 * knob)
    col = lerpc(col, np.asarray(outer) * 0.35, pores * 0.55)
    lip = sst(lip_v[0] - 0.04, lip_v[0], V) * (1 - sst(lip_v[1], lip_v[1] + 0.04, V))
    col = lerpc(col, np.minimum(1, np.asarray(outer) * 1.3 + 0.05), lip * 0.5)
    inn = sst(lip_v[1], lip_v[1] + 0.06, V)
    ci = lerpc(np.asarray(inner) * 0.9, np.asarray(inner) * 0.4, sst(0.75, 1.0, V))
    col = lerpc(col, ci * (0.9 + 0.2 * n2)[..., None], inn)
    h = 0.7 * knob - 0.8 * pores + 0.2 * n2
    return col, h, 0.85


def m_sponge_tube():
    """Cluster of five tube sponges (~0.8 m): three violet tubes and two smaller orange ones fused at the base,
    flared lips, open tops with dark interiors; knobby porous skin."""
    reset(); rnd = random.Random(1940)
    A = Atl(512)
    R_P = (0.0, 0.0, 0.5, 1.0); R_O = (0.5, 0.0, 1.0, 0.75); R_ROCK = (0.5, 0.75, 1.0, 1.0)
    A.paint(R_P, lambda H, W: T_sponge(H, W, 1941, (0.48, 0.24, 0.56), (0.30, 0.14, 0.34)))
    A.paint(R_O, lambda H, W: T_sponge(H, W, 1942, (0.88, 0.50, 0.16), (0.55, 0.26, 0.08)))
    A.paint(R_ROCK, lambda H, W: T_limestone(H, W, 1943, pink=0.3, green=0.5))
    m = A.material("sponge_tube", nstr=2.2)
    tubes = [((0.0, 0.0), 0.80, 0.062, R_P, (0.06, 0.03)), ((0.11, 0.06), 0.62, 0.055, R_P, (0.12, -0.05)),
             ((-0.09, 0.08), 0.52, 0.05, R_P, (-0.1, 0.06)), ((0.05, -0.11), 0.38, 0.042, R_O, (0.05, -0.12)),
             ((-0.1, -0.07), 0.28, 0.038, R_O, (-0.08, -0.08))]
    for (bx, by), Ht, r, reg, (lx, ly) in tubes:
        prof = [(r * 1.25, -0.04), (r * 1.15, 0.03), (r * 1.0, Ht * 0.3), (r * 0.98, Ht * 0.6), (r * 1.05, Ht * 0.88),
                (r * 1.18, Ht - 0.012), (r * 1.12, Ht), (r * 0.78, Ht - 0.008), (r * 0.72, Ht - 0.06), (r * 0.66, Ht - 0.2)]
        zv = [0.0, 0.08, 0.3, 0.45, 0.56, 0.62, 0.66, 0.7, 0.8, 1.0]
        ph = rnd.uniform(0, 6)
        o = lathe_uv(prof, 12, m, A, reg, "tube", rfn=lambda j, k, a, z, ph=ph: 1 + 0.06 * math.sin(a * 3 + ph + z * 7), zone_v=zv)
        # lean: shear with height, then move to its spot
        for v in o.data.vertices:
            t = max(v.co.z, 0) / Ht
            v.co.x += bx + lx * t * t * 0.6
            v.co.y += by + ly * t * t * 0.6
    v_, f_, u_ = lump_rock(0.2, 0.07, 1944, 13, 4, 0.05)
    mk19(v_, f_, [[A.uv(R_ROCK, a % 1.0, b, True) for (a, b) in q] for q in u_], m, "base", True)
    finish19("sponge_tube")


def m_sponge_barrel():
    """Giant barrel sponge (~0.9 m tall): flared barrel with 14 sharp vertical ridges (sheet-like folds), wide
    osculum, dark inner cavity; rust-brown with paler ridge crests and algae at the foot."""
    reset()
    A = Atl(1024)
    R_S = (0.0, 0.0, 1.0, 1.0)
    NR = 14

    def tex(H, W):
        U, V = uvg(H, W)
        c, h, r = T_sponge(H, W, 1951, (0.46, 0.29, 0.24), (0.28, 0.15, 0.12), lip_v=(0.70, 0.76))
        bl = sst(0.55, 0.75, tnoise(H, W, 6, 12, 1954)) * (V < 0.72)
        c = lerpc(c, (0.60, 0.52, 0.46), bl * 0.45)
        ridge = np.abs(np.cos(U * NR * math.pi))       # 1 on the crests (matches the geometry)
        crest = sst(0.85, 1.0, ridge) * (V < 0.72)
        c = lerpc(c, (0.74, 0.52, 0.40), crest * 0.55)
        furrow = sst(0.25, 0.0, ridge) * (V < 0.7)
        c = lerpc(c, c * 0.6, furrow * 0.5)
        foot = sst(0.18, 0.0, V) * sst(0.4, 0.7, tnoise(H, W, 6, 6, 1952))
        c = lerpc(c, (0.35, 0.38, 0.22), foot * 0.8)
        # fine vertical grooves on the outer wall
        g = 0.5 + 0.5 * np.sin(U * NR * 2 * math.pi * 6 + 2 * tnoise(H, W, 8, 8, 1953))
        h = h + 0.3 * g * (V < 0.7) + 0.6 * crest
        return c, h, r
    A.paint(R_S, tex)
    m = A.material("sponge_barrel", nstr=2.5)
    prof = [(0.27, -0.05), (0.29, 0.03), (0.33, 0.15), (0.37, 0.32), (0.39, 0.5), (0.39, 0.66), (0.40, 0.8), (0.41, 0.88),
            (0.40, 0.905), (0.34, 0.9), (0.30, 0.82), (0.25, 0.65), (0.20, 0.5)]
    zv = [0.0, 0.06, 0.16, 0.3, 0.44, 0.55, 0.64, 0.69, 0.72, 0.76, 0.82, 0.92, 1.0]

    def rfn(j, k, a, z):
        cr = abs(math.cos(a * NR / 2))         # NR crests round the barrel
        amp = (0.13 if j < 9 else 0.05) * (0.75 + 0.5 * (0.5 + 0.5 * math.sin(round(a * NR / (2 * math.pi)) * 2.7)))
        if j <= 1: amp = 0.08
        return 1.0 - amp + amp * cr ** 3 * 1.6 + 0.03 * noise.noise(Vector((math.cos(a) * 2, math.sin(a) * 2, z * 3)))
    o = lathe_uv(prof, NR * 4, m, A, R_S, "barrel", rfn=rfn, zone_v=zv)
    for v in o.data.vertices:
        a = math.atan2(v.co.y, v.co.x)
        t = max(v.co.z, 0.0) / 0.9
        # uneven lip (higher on one side, notched), a slight lean and a lumpy outline
        v.co.z += (0.05 * math.sin(a + 0.6) + 0.025 * noise.noise(Vector((math.cos(a) * 2.2, math.sin(a) * 2.2, 0.5)))) * t ** 3
        f = 1 + 0.07 * noise.noise(Vector((math.cos(a) * 1.4, math.sin(a) * 1.4, v.co.z * 1.5 + 3.0)))
        v.co.x *= f; v.co.y *= f
        v.co.x += 0.05 * t * t; v.co.y -= 0.03 * t * t
    finish19("sponge_barrel")


# ---------------------------------------------------------------------- anemone
def m_anemone():
    """Sea anemone on a small reef rock (~0.5 m): short warty column, striped oral disc, 60 tentacles in four
    rings standing up (+Z, roots at z ~0.19, tips up to ~0.42) so a sway shader can bend them by height;
    pale olive-green tentacles with violet tips."""
    reset(); rnd = random.Random(1960)
    A = Atl(512)
    R_T = (0.0, 0.0, 0.25, 1.0); R_COL = (0.25, 0.5, 0.625, 1.0); R_DISC = (0.625, 0.5, 1.0, 1.0); R_ROCK = (0.25, 0.0, 1.0, 0.5)

    def tent(H, W):
        U, V = uvg(H, W)
        n = tnoise(H, W, 2, 16, 1961)
        col = lerpc((0.60, 0.50, 0.38), (0.56, 0.62, 0.36), sst(0.0, 0.45, V))
        col = lerpc(col, (0.66, 0.70, 0.44), sst(0.45, 0.7, V) * 0.6)
        col = lerpc(col, (0.76, 0.36, 0.62), sst(0.74, 0.96, V))
        col = col * (0.94 + 0.1 * (n - 0.5))[..., None]
        return col, 0.2 * n, 0.4

    def column(H, W):
        U, V = uvg(H, W)
        n = tnoise(H, W, 4, 4, 1962)
        ver = dots19(H, W, 300, 2.0, 3.2, 1963)
        col = lerpc((0.46, 0.36, 0.30), (0.58, 0.47, 0.38), n)
        col = lerpc(col, (0.74, 0.56, 0.46), ver * sst(0.2, 0.6, V) * 0.45)
        return col, 0.6 * ver + 0.2 * n, 0.6

    def disc(H, W):
        U, V = uvg(H, W)
        dx = U * 2 - 1; dy = V * 2 - 1
        r = np.sqrt(dx * dx + dy * dy); th = np.arctan2(dy, dx)
        col = lerpc((0.42, 0.46, 0.28), (0.62, 0.66, 0.42), 0.5 + 0.5 * np.sin(th * 20))
        slit = np.sqrt((dx / 0.18) ** 2 + (dy / 0.06) ** 2)
        col = lerpc(col, (0.86, 0.80, 0.70), sst(1.8, 1.0, slit) * 0.8)
        col = lerpc(col, (0.15, 0.08, 0.08), sst(1.0, 0.7, slit))
        return col, 0.3 * np.sin(th * 20) * r - sst(1.0, 0.7, slit), 0.5
    A.paint(R_T, tent); A.paint(R_COL, column); A.paint(R_DISC, disc)
    A.paint(R_ROCK, lambda H, W: T_limestone(H, W, 1964, pink=0.55, green=0.4))
    m = A.material("anemone", nstr=1.6)
    # rock
    v_, f_, u_ = lump_rock(0.21, 0.085, 1965, 14, 4, 0.05)
    mk19(v_, f_, [[A.uv(R_ROCK, a % 1.0, b, True) for (a, b) in q] for q in u_], m, "rock", True)
    # column: from inside the rock top up to the disc
    zc = 0.14
    prof = [(0.075, 0.05), (0.078, 0.085), (0.072, 0.11), (0.082, 0.13), (0.095, zc)]
    lathe_uv(prof, 12, m, A, R_COL, "column")
    vs = [Vector((0, 0, zc - 0.008))]; uvs = [A.uv(R_DISC, 0.5, 0.5)]
    for q in range(12):
        a = q / 12 * 2 * math.pi
        vs.append(Vector((math.cos(a) * 0.092, math.sin(a) * 0.092, zc))); uvs.append(A.uv(R_DISC, 0.5 + 0.48 * math.cos(a), 0.5 + 0.48 * math.sin(a)))
    fs = [(0, 1 + q, 1 + (q + 1) % 12) for q in range(12)]
    mk19(vs, fs, [[uvs[k] for k in f] for f in fs], m, "disc", True)
    # 60 tentacles: rings (radius, count, length, outward lean)
    rings = [(0.022, 8, 0.12, 0.12), (0.045, 13, 0.14, 0.35), (0.066, 18, 0.15, 0.6), (0.086, 21, 0.15, 0.9)]
    for ri, (rr0, cnt, L, lean) in enumerate(rings):
        for q in range(cnt):
            a = q / cnt * 2 * math.pi + ri * 0.41 + rnd.uniform(-0.08, 0.08)
            d = Vector((math.cos(a), math.sin(a), 0))
            p0 = d * rr0 + Vector((0, 0, zc - 0.004))
            Lq = L * rnd.uniform(0.85, 1.15)
            le = lean + rnd.uniform(-0.1, 0.1)
            side = Vector((-d.y, d.x, 0)); cur = rnd.uniform(-0.12, 0.12)
            pts = []
            for k in range(4):
                t = k / 3
                # leave the disc leaning outward, then curl up toward the light (tips always above the roots)
                ang = le * (1 - 0.55 * t)
                pts.append(p0 + d * math.sin(le) * Lq * (t - 0.2 * t * t) + Vector((0, 0, Lq * (math.cos(le) * t + 0.35 * t * t * math.sin(le)))) + side * cur * t * t * Lq)
            o = tube19(pts, lambda t: 0.0068 * (1 - 0.5 * t) + 0.0016, m, 3, "tent", u_rep=1, v_fit=True, cap=True)
            remap_uv(o, lambda u, v: A.uv(R_T, u % 1.0, v, True))
    finish19("anemone")


# ---------------------------------------------------------------------- seagrass
def m_seagrass():
    """Clump of turtle grass (~0.6 m): 26 strap blades (8-12 mm wide) in shoots of 2-4 from a buried rhizome,
    gently arched and twisted, blades along +Z. Thin double-sided geometry (5 segments each), atlas of 8 blade
    variants: fresh green, olive, epiphyte-crusted, brown-tipped and dying."""
    reset(); rnd = random.Random(1970)
    A = Atl(256, 512)
    NV = 8

    def blades(H, W):
        U, V = uvg(H, W)
        col = np.zeros((H, W, 3), np.float32)
        h = np.zeros((H, W), np.float32)
        n = tnoise(H, W, 8, 2, 1971); n2 = tnoise(H, W, 40, 8, 1972)
        epi = dots19(H, W, 900, 1.0, 2.2, 1973)
        cw = W // NV
        for i in range(NV):
            x0, x1 = i * cw, (i + 1) * cw
            u = (U[:, x0:x1] - i / NV) * NV            # 0..1 across this blade
            v = V[:, x0:x1]
            base = [(0.22, 0.42, 0.14), (0.30, 0.46, 0.16), (0.36, 0.44, 0.18), (0.26, 0.40, 0.14),
                    (0.40, 0.46, 0.20), (0.28, 0.44, 0.15), (0.46, 0.42, 0.20), (0.50, 0.40, 0.22)][i]
            c = lerpc(np.asarray(base) * 0.7, np.asarray(base) * 1.15, sst(0.0, 0.5, v))       # paler toward the light
            c = c * (0.9 + 0.15 * (n[:, x0:x1] - 0.5))[..., None]
            veins = 0.5 + 0.5 * np.cos(u * 2 * math.pi * 6)
            c = c * (0.94 + 0.06 * veins)[..., None]
            mid = np.exp(-((u - 0.5) / 0.06) ** 2)
            c = lerpc(c, np.asarray(base) * 1.25, mid * 0.3)
            tipb = [0.15, 0.3, 0.55, 0.2, 0.75, 0.35, 1.0, 1.4][i]
            c = lerpc(c, (0.45, 0.34, 0.16), sst(1.0 - 0.25 * tipb, 1.05 - 0.2 * tipb, v + 0.04 * (n[:, x0:x1] - 0.5)) * min(1.0, tipb))
            e = epi[:, x0:x1] * (0.25 + 0.75 * [0.3, 0.4, 0.9, 0.2, 0.8, 0.5, 0.7, 0.6][i]) * sst(0.2, 0.9, v)
            c = lerpc(c, (0.78, 0.76, 0.66), sst(0.4, 0.9, e) * 0.7)
            edge = sst(0.38, 0.5, np.abs(u - 0.5))
            c = c * (1 - 0.25 * edge)[..., None]
            col[:, x0:x1] = c
            h[:, x0:x1] = 0.3 * veins + 0.6 * e + 0.2 * mid
        return col, h, 0.55 + 0.1 * n2
    A.paint((0, 0, 1, 1), blades)
    m = A.material("seagrass", nstr=1.2, double=True)
    vs, fs, fuv = [], [], []
    SEG = 7
    nshoot = 9
    shoots = []
    for s_ in range(nshoot):
        a = rnd.uniform(0, 2 * math.pi); rr = math.sqrt(rnd.random()) * 0.16
        shoots.append(Vector((math.cos(a) * rr, math.sin(a) * rr, -0.02)))
    nb = 0
    for si, sp in enumerate(shoots):
        k = 3 if si < 8 else 2
        if si % 3 == 0: k += 0
        for b in range(k):
            if nb >= 26: break
            nb += 1
            var = rnd.randrange(NV) if rnd.random() < 0.8 else rnd.choice((6, 7))
            L = rnd.uniform(0.32, 0.62) * (0.6 if var == 7 else 1.0)
            w = rnd.uniform(0.008, 0.012)
            yaw = rnd.uniform(0, 2 * math.pi)
            lean_dir = Vector((math.cos(yaw), math.sin(yaw), 0))
            lean = rnd.uniform(0.05, 0.35)
            arch = rnd.uniform(0.05, 0.3) * (1.6 if var == 7 else 1.0)
            twist = rnd.uniform(-1.2, 1.2)
            face0 = rnd.uniform(0, math.pi)
            base_i = len(vs)
            p = sp + lean_dir * 0.004 * b
            for j in range(SEG + 1):
                t = j / SEG
                c = p + lean_dir * (lean * t + arch * t * t) * L + Vector((0, 0, L * t * (1 - 0.35 * arch * t)))
                ang = face0 + twist * t
                across = Vector((math.cos(ang), math.sin(ang), 0))
                ww = w * (1.0 if t < 0.85 else (1 - (t - 0.85) / 0.15 * 0.6))
                if j == SEG:
                    vs.append(c); 
                else:
                    vs.append(c - across * ww / 2); vs.append(c + across * ww / 2)
            u0 = var / NV
            for j in range(SEG):
                a0 = base_i + 2 * j
                if j < SEG - 1:
                    fs.append((a0, a0 + 1, a0 + 3, a0 + 2))
                    fuv.append([A.uv((u0, 0, u0 + 1 / NV, 1), 0.0, j / SEG), A.uv((u0, 0, u0 + 1 / NV, 1), 1.0, j / SEG),
                                A.uv((u0, 0, u0 + 1 / NV, 1), 1.0, (j + 1) / SEG), A.uv((u0, 0, u0 + 1 / NV, 1), 0.0, (j + 1) / SEG)])
                else:
                    tip = base_i + 2 * SEG
                    fs.append((a0, a0 + 1, tip))
                    fuv.append([A.uv((u0, 0, u0 + 1 / NV, 1), 0.0, j / SEG), A.uv((u0, 0, u0 + 1 / NV, 1), 1.0, j / SEG),
                                A.uv((u0, 0, u0 + 1 / NV, 1), 0.5, 1.0)])
    o = mk19(vs, fs, fuv, m, "seagrass", True)
    print("seagrass blades", nb)
    finish19("seagrass", png=False)


# ---------------------------------------------------------------------- rock_reef
def m_rock_reef():
    """Reef rock (~1.5 m x 1.1 m, 0.75 m tall): a ledged dead-coral boulder with undercuts and crevices, crowned by
    live coral heads (a grooved brain coral, a dimpled boulder coral, small lobe colonies), pink coralline crust,
    olive turf algae on the upward faces, a few dull orange / violet encrusting sponges and white tube-worm dots.
    High-res sculpt (vertex colours) baked onto a ~2.3k tri game mesh (colour + normal, 1024 atlas)."""
    reset(); rnd = random.Random(1981)
    hi = NA["ico_np"](6, "hi")
    P, _ = NA["np_get"](hi)
    U = P / np.linalg.norm(P, axis=1, keepdims=True)
    nz = lambda X, f, off: NA["np_noise"](X, f, off)
    ridged = lambda X, f, off: 1 - np.abs(nz(X, f, off))
    f = 1 + 0.2 * nz(U, 1.1, (3, 1, 0)) + 0.1 * nz(U, 2.6, (0, 7, 1)) + 0.06 * (ridged(U, 4.5, (5, 0, 2)) - 0.5) \
        + 0.025 * nz(U, 9.0, (1, 5, 3))
    scale = np.array((0.75, 0.56, 0.40), np.float32)
    Q = U * f[:, None] * scale
    # ledges: soft terraces in z, flatter top
    zt = Q[:, 2]
    terr = np.round(zt / 0.12) * 0.12
    Q[:, 2] = zt + (terr - zt) * 0.35
    Q[:, 2] = np.where(Q[:, 2] > 0.24, 0.24 + (Q[:, 2] - 0.24) * 0.55, Q[:, 2])
    # coral heads (domes) sitting on the upper surface
    heads = [((0.25, -0.1), 0.2, "brain"), ((-0.3, 0.12), 0.17, "boulder"), ((0.0, 0.22), 0.11, "lobe"),
             ((-0.12, -0.25), 0.1, "lobe"), ((0.45, 0.15), 0.09, "boulder"), ((-0.5, -0.1), 0.08, "brain")]
    bump = np.zeros(len(Q), np.float32); kindmap = np.zeros(len(Q), np.int32); kw = np.zeros(len(Q), np.float32)
    for hi_, ((hx, hy), rad, kind) in enumerate(heads):
        dxy = np.sqrt((Q[:, 0] - hx) ** 2 + (Q[:, 1] - hy) ** 2)
        w = np.clip(1 - (dxy / rad) ** 2, 0, 1) * (Q[:, 2] > -0.05)
        b = rad * 0.62 * np.sqrt(w)
        if kind == "lobe":
            b = b * (1 + 0.35 * np.clip(nz(Q, 18.0, (hi_, 3, 1)), -1, 1))
        sel = b > bump
        bump = np.maximum(bump, b)
        kindmap[sel & (w > 0)] = hi_ + 1; kw = np.where(sel, w, kw)
    Q[:, 2] += bump
    # undercut near the base: pull the lower sides in, flatten and sink the bottom
    Q[:, :2] *= np.where(Q[:, 2] < 0.0, 0.8 + 0.2 * np.clip((Q[:, 2] + 0.3) / 0.3, 0, 1), 1.0)[:, None]
    Q[:, 2] = np.where(Q[:, 2] < -0.1, -0.1 + (Q[:, 2] + 0.1) * 0.12, Q[:, 2])
    Q[:, 2] += 0.08
    NA["np_set_co"](hi, Q); hi.data.update()
    _, N = NA["np_get"](hi)
    # fine surface: pitted skeleton, crevices, boulder-coral dimples, brain grooves
    det = nz(Q, 11.0, (1, 2, 3)) * 0.014 + nz(Q, 27.0, (4, 1, 2)) * 0.006
    crev = np.clip(ridged(Q, 3.0, (8, 8, 1)) - 0.88, 0, 1) * 8           # thin deep cracks
    det -= crev * 0.035
    groove = np.zeros(len(Q), np.float32)
    for hi_, ((hx, hy), rad, kind) in enumerate(heads):
        sel = (kindmap == hi_ + 1) & (kw > 0.02)
        if kind == "brain":
            g = np.sin(nz(Q[sel], 9.0, (hi_, 0, 0)) * 14.0 + Q[sel, 0] * 25)
            groove[sel] = sst(0.2, 0.7, g) * np.clip(kw[sel] * 4, 0, 1)
            det[sel] -= groove[sel] * 0.012
        elif kind == "boulder":
            g = ridged(Q[sel], 70.0, (hi_, 1, 0))
            det[sel] -= sst(0.7, 0.95, g) * 0.004
        else:
            det[sel] += np.clip(nz(Q[sel], 40.0, (0, hi_, 0)), 0, 1) * 0.008
    Q = Q + N * det[:, None]
    NA["np_set_co"](hi, Q); hi.data.update()
    _, N = NA["np_get"](hi)
    # ---- vertex colours (muted, sRGB)
    n1 = nz(Q, 3.0, (9, 9, 9)); n2 = nz(Q, 8.0, (1, 9, 4)); n3 = nz(Q, 1.6, (2, 2, 7))
    up = N[:, 2]
    col = np.zeros((len(Q), 3), np.float32)
    col[:] = np.array((0.55, 0.53, 0.47), np.float32) * (0.82 + 0.22 * n1[:, None] + 0.08 * n2[:, None])
    turf = np.clip((n3 + 0.25) * 2.5, 0, 1) * np.clip(up * 1.6 - 0.2, 0, 1)
    col = col * (1 - turf[:, None] * 0.75) + np.array((0.34, 0.36, 0.20), np.float32) * (0.85 + 0.3 * n2[:, None]) * turf[:, None] * 0.75
    pink = np.clip((nz(Q, 2.4, (6, 1, 1)) - 0.05) * 3, 0, 1) * (1 - turf) * np.clip(1.2 - up, 0, 1)
    col = col * (1 - pink[:, None] * 0.7) + np.array((0.66, 0.44, 0.50), np.float32) * (0.9 + 0.2 * n2[:, None]) * pink[:, None] * 0.7
    hcol = {"brain": (0.62, 0.56, 0.34), "boulder": (0.46, 0.42, 0.28), "lobe": (0.52, 0.42, 0.50)}
    for hi_, ((hx, hy), rad, kind) in enumerate(heads):
        sel = (kindmap == hi_ + 1)
        w = np.clip((kw[sel] - 0.03) * 5, 0, 1)[:, None]
        c = np.array(hcol[kind], np.float32) * (0.9 + 0.2 * n2[sel][:, None])
        if kind == "brain":
            c = c * (1 - 0.4 * groove[sel][:, None]) + np.array((0.25, 0.3, 0.12), np.float32) * 0.4 * groove[sel][:, None]
        col[sel] = col[sel] * (1 - w) + c * w
    for (cc, off, th) in (((0.74, 0.42, 0.20), (3, 1, 1), 0.55), ((0.40, 0.28, 0.44), (7, 3, 2), 0.58)):
        sm = np.clip((nz(Q, 5.0, off) - th) * 8, 0, 1) * (kindmap == 0)
        col = col * (1 - sm[:, None]) + np.array(cc, np.float32) * sm[:, None]
    dotm = np.clip((nz(Q, 70.0, (5, 5, 5)) - 0.66) * 10, 0, 1) * (kindmap == 0)
    col = col * (1 - dotm[:, None] * 0.6) + np.array((0.86, 0.84, 0.78), np.float32) * dotm[:, None] * 0.6
    cav = np.clip(-det * 45, 0, 1)
    col = col * (1 - 0.5 * cav[:, None])
    NA["set_vcol"](hi, np.clip(col, 0, 1))
    NA["drop_faces_below"](hi, -0.03)
    lo = NA["decimate_copy"](hi, 2400, "rock_reef")
    NA["drop_faces_below"](lo, -0.03)
    NA["bake_hi"](hi, lo, "rock_reef", res=1024, rough=0.88, extrusion=0.03, ray=0.08)
    print("TRIS rock_reef", tris_scene([lo]))
    export19("rock_reef", [lo])


# ---------------------------------------------------------------------- urchin
def m_urchin():
    """Long-spined black sea urchin (0.26 m across incl. spines): dark violet-black test with five paired
    ambulacral rows, an orange anal cone on top ringed by iridescent blue spots, ~110 needle spines (black with
    faint banding) radiating out; the lower spines splay onto the seabed and carry it."""
    reset(); rnd = random.Random(1990)
    A = Atl(256)
    R_T = (0.0, 0.0, 0.5, 1.0); R_S = (0.5, 0.0, 1.0, 1.0)

    def test(H, W):
        U, V = uvg(H, W)
        amb = np.abs(np.cos(U * 5 * math.pi))         # five double rows
        col = lerpc((0.06, 0.04, 0.07), (0.16, 0.10, 0.16), sst(0.75, 1.0, amb))
        tub = dots19(H, W, 400, 1.0, 1.6, 1991) * sst(0.6, 0.9, amb)
        col = lerpc(col, (0.30, 0.22, 0.28), tub * 0.6)
        blue = np.exp(-((V - 0.86) / 0.025) ** 2) * sst(0.85, 1.0, amb)
        col = lerpc(col, (0.25, 0.55, 0.85), blue * 0.9)
        anal = sst(0.93, 0.97, V)
        col = lerpc(col, (0.85, 0.42, 0.12), anal)
        return col, 0.5 * tub + 0.3 * amb, 0.45

    def spine(H, W):
        U, V = uvg(H, W)
        band = 0.5 + 0.5 * np.sin(V * 2 * math.pi * 7)
        col = lerpc((0.03, 0.025, 0.03), (0.14, 0.12, 0.13), band * 0.5 + 0.5 * sst(0.85, 1.0, V))
        return col, band * 0.3, 0.35
    A.paint(R_T, test); A.paint(R_S, spine)
    m = A.material("urchin", nstr=1.0)
    C = Vector((0, 0, 0.052)); RT = 0.04
    # test: lathe (flattened sphere), v from bottom (0) to the anal cone (1)
    prof = []
    for j in range(9):
        th = -math.pi / 2 + math.pi * j / 8
        prof.append((max(RT * math.cos(th), 0.004 if 0 < j < 8 else 0.0), C.z + RT * 0.78 * math.sin(th)))
    prof[0] = (0.0012, C.z - RT * 0.78); prof[-1] = (0.0012, C.z + RT * 0.78 + 0.007)
    prof.insert(-1, (0.0075, C.z + RT * 0.78 + 0.002))
    o = lathe_uv(prof, 14, m, A, R_T, "test")
    # spines: needles from points on the test, longer at the equator / top, splayed down below
    gold = math.pi * (3 - math.sqrt(5))
    vs, fs, fuv = [], [], []
    NSP = 110
    for i in range(NSP):
        zt = 1 - 2 * (i + 0.5) / NSP
        rr = math.sqrt(max(0.0, 1 - zt * zt)); a = i * gold
        d = Vector((math.cos(a) * rr, math.sin(a) * rr, zt))
        if zt > 0.93:
            continue
        base = C + Vector((d.x * RT * 0.95, d.y * RT * 0.95, d.z * RT * 0.74))
        dd = (d + Vector((rnd.uniform(-0.15, 0.15), rnd.uniform(-0.15, 0.15), rnd.uniform(-0.1, 0.15)))).normalized()
        if zt < -0.2:                                         # lower spines: splay outward and rest on the ground
            dd = (Vector((d.x, d.y, 0)).normalized() * 1.0 + Vector((0, 0, -0.35))).normalized()
            Ls = rnd.uniform(0.05, 0.075)
        else:
            Ls = rnd.uniform(0.075, 0.125) * (0.85 + 0.25 * (1 - abs(zt)))
        tip = base + dd * Ls
        if tip.z < 0.0:
            tip.z = 0.0 + rnd.uniform(0, 0.004)
        r0 = 0.0021
        e1 = dd.cross(Vector((0, 0, 1)) if abs(dd.z) < 0.9 else Vector((1, 0, 0))).normalized(); e2 = dd.cross(e1)
        b0 = len(vs)
        for k in range(3):
            t = 2 * math.pi * k / 3
            vs.append(base + (e1 * math.cos(t) + e2 * math.sin(t)) * r0)
        vs.append(tip)
        for k in range(3):
            fs.append((b0 + k, b0 + (k + 1) % 3, b0 + 3))
            fuv.append([A.uv(R_S, k / 3, 0.0), A.uv(R_S, (k + 1) / 3, 0.0), A.uv(R_S, (k + 0.5) / 3, 1.0)])
    mk19(vs, fs, fuv, m, "spines", True)
    finish19("urchin")


# ---------------------------------------------------------------------- clam_giant
# Giant clam lying on its lower valve with the hinge at the back (-Y). Two objects:
#   shell_bottom: lower valve + interior + the blue-green mantle that fills it (origin = base centre, z = 0)
#   shell_top:    upper valve, origin ON THE HINGE LINE (0, CL_HY, CL_Z + CL_GAP): rotate it about its local X
#                 (Godot: rotation.x > 0 lifts the front lip) to open the clam.
# Outline from above: front lip at y = +0.27, sides x = +-0.40, straight hinge at y = -0.20 (x = +-0.27); the two
# lips meet in an interlocking zig-zag of five big folds; closed height ~0.42 m.
CL_Z = 0.20          # commissure (lip) mean height
CL_GAP = 0.018       # lips stand this far apart when closed (the mantle edge bulges out in between)
CL_HY = -0.20
CL_PHI = math.radians(137.7)
CL_NF = 5.5          # folds along the lip


def cl_xy(r, phi, inset=0.0):
    px, py = 0.40 * math.sin(phi), 0.27 * math.cos(phi)
    hx, hy = 0.27 * phi / CL_PHI, CL_HY
    k = r * (1 - inset)
    return hx + (px - hx) * k, hy + (py - hy) * k


def cl_wave(phi):
    t = (phi + CL_PHI) / (2 * CL_PHI)
    taper = sst(0.0, 0.12, t) * sst(1.0, 0.88, t) if isinstance(t, np.ndarray) else (min(1, t / 0.12) * min(1, (1 - t) / 0.12))
    return 0.048 * math.sin(2 * math.pi * CL_NF * t) * taper


def cl_dome(r):
    r = min(max(r, 0.0), 1.0)
    return math.sin(math.pi * r ** 0.62) ** 0.8


def cl_z(r, phi, top, depth_scale=1.0):
    te = abs(phi) / CL_PHI                          # 0 front centre .. 1 hinge ends
    D = (0.17 if top else 0.215) * (0.8 + 0.2 * math.cos(phi * 0.75)) * depth_scale * math.sqrt(max(0.0, 1 - te ** 3))
    w = r ** 0.85
    z = CL_Z + cl_wave(phi) * w + (D if top else -D) * cl_dome(r)
    if top:
        z += CL_GAP
    else:
        z = max(z, -0.015 + 0.01 * (z + 0.015))
    return z


def m_clam_giant():
    reset()
    A = Atl(1024)
    R_SH = (0.0, 0.0, 1.0, 0.5); R_IN = (0.0, 0.5, 0.5, 0.75); R_RIM = (0.5, 0.5, 1.0, 0.75); R_MA = (0.0, 0.75, 1.0, 1.0)

    def shell(H, W):
        U, V = uvg(H, W)                 # U along the lip (phi), V hinge (0) -> lip (1)
        n = tnoise(H, W, 4, 8, 2001); n2 = tnoise(H, W, 16, 32, 2002); n3 = tnoise(H, W, 3, 6, 2003)
        fold = np.sin(2 * math.pi * CL_NF * U)
        ribs = 0.5 + 0.5 * np.cos(2 * math.pi * CL_NF * 4 * U + 0.6 * np.sin(V * 5))        # fine radial ribs
        growth = 0.5 + 0.5 * np.sin(V * 2 * math.pi * 26 + 3 * n)                           # concentric growth lines
        # flutes: scale-like plates on the fold crests, in rows along the growth lines
        crest = sst(0.4, 1.0, np.abs(fold))
        scl = (np.sin(V * 2 * math.pi * 11 + 1.5 * n) * 0.5 + 0.5) * (np.sin(U * 2 * math.pi * CL_NF * 8 + 0.8 * n) * 0.5 + 0.5)
        flute = sst(0.55, 0.9, scl) * crest * sst(0.35, 0.7, V) * (0.5 + 0.5 * sst(0.4, 0.7, n2))
        col = lerpc((0.66, 0.63, 0.54), (0.82, 0.79, 0.70), n * 0.6 + 0.4 * ribs)
        col = col * (0.96 + 0.04 * growth)[..., None]
        algae = sst(0.45, 0.65, n3 + 0.15 * (1 - V)) * (1 - crest * 0.5)
        col = lerpc(col, (0.40, 0.43, 0.30), algae * 0.75)
        pink = sst(0.6, 0.75, tnoise(H, W, 5, 10, 2004))
        col = lerpc(col, (0.70, 0.48, 0.52), pink * 0.6)
        col = lerpc(col, (0.84, 0.82, 0.74), flute * 0.25)
        trough = sst(0.6, 1.0, -fold * np.sign(fold + 1e-6)) * 0
        col = lerpc(col, col * 0.55, sst(0.7, 1.0, 1 - np.abs(fold)) * 0.0 + (1 - sst(0.0, 0.25, np.abs(fold))) * 0.35)
        col = lerpc(col, (0.38, 0.36, 0.30), sst(0.95, 1.0, V) * 0.5)
        h = 0.35 * ribs + 0.2 * growth + 0.4 * flute + 0.4 * n2 - 0.4 * algae * n2
        return col, h, 0.85

    def inner(H, W):
        U, V = uvg(H, W)
        n = tnoise(H, W, 4, 8, 2005)
        col = lerpc((0.93, 0.92, 0.87), (0.86, 0.84, 0.78), n)
        col = lerpc(col, (0.80, 0.74, 0.60), sst(0.8, 1.0, V) * 0.6)
        scar = np.exp(-(((U - 0.5) / 0.06) ** 2 + ((V - 0.4) / 0.12) ** 2))     # adductor muscle scar
        col = lerpc(col, (0.78, 0.74, 0.70), scar * 0.5)
        g = 0.5 + 0.5 * np.sin(V * 2 * math.pi * 30)
        return col, 0.15 * g + 0.2 * n, 0.25

    def rim(H, W):
        U, V = uvg(H, W)
        n = tnoise(H, W, 2, 16, 2006)
        col = lerpc((0.84, 0.80, 0.70), (0.66, 0.62, 0.52), V * 0.6 + 0.4 * n)
        g = 0.5 + 0.5 * np.sin(U * 2 * math.pi * 160 + 4 * n)
        return col * (0.92 + 0.08 * g)[..., None], 0.4 * g, 0.6

    def mantle(H, W):
        U, V = uvg(H, W)
        n = tnoise(H, W, 6, 24, 2007); n2 = tnoise(H, W, 12, 48, 2008); n3 = tnoise(H, W, 3, 12, 2009)
        col = lerpc((0.04, 0.22, 0.30), (0.08, 0.42, 0.44), n3)
        col = lerpc(col, (0.20, 0.20, 0.42), sst(0.6, 0.8, tnoise(H, W, 4, 16, 2010)) * 0.6)
        wav = 0.5 + 0.5 * np.sin(V * 2 * math.pi * 9 + 6 * n + U * 40)
        col = lerpc(col, (0.14, 0.50, 0.54), sst(0.7, 0.95, wav) * 0.35)
        mot = sst(0.45, 0.7, tnoise(H, W, 10, 40, 2013))
        col = lerpc(col, (0.10, 0.30, 0.48), mot * 0.5)
        sp = dots19(H, W, 2600, 1.0, 2.0, 2011)
        col = lerpc(col, (0.36, 0.78, 0.76), sst(0.3, 0.8, sp) * 0.7)
        sp2 = dots19(H, W, 500, 1.5, 3.0, 2012)
        col = lerpc(col, (0.82, 0.70, 0.30), sst(0.3, 0.8, sp2) * 0.6)
        # pale edge where it meets the shell + the incurrent siphon (dark slit with a pale frilled rim)
        col = lerpc(col, (0.62, 0.66, 0.46), sst(0.9, 1.0, V) * 0.6)
        sx = (U - 0.5) / 0.09; sy = (V - 0.55) / 0.05
        sd = np.sqrt(sx * sx + sy * sy)
        col = lerpc(col, (0.70, 0.74, 0.60), sst(1.6, 1.0, sd) * 0.8)
        col = lerpc(col, (0.04, 0.05, 0.06), sst(1.0, 0.7, sd))
        h = 0.5 * n2 + 0.4 * sst(0.3, 0.8, sp) + 0.6 * sst(1.6, 1.0, sd) - 1.0 * sst(1.0, 0.7, sd)
        return col, h, 0.35
    A.paint(R_SH, shell); A.paint(R_IN, inner); A.paint(R_RIM, rim); A.paint(R_MA, mantle)
    m = A.material("clam_giant", nstr=2.0)
    NP = 40; NRO = 6; NRI = 4; EPS = 0.05
    phis = [-CL_PHI + 2 * CL_PHI * i / (NP - 1) for i in range(NP)]

    def valve(top):
        vs, fs, fuv = [], [], []
        idx = {}
        def V_(key, p, uvv):
            idx[key] = len(vs); vs.append(Vector(p)); return idx[key]
        rs_o = [(j / NRO) ** 0.9 for j in range(NRO + 1)]
        rs_i = [(j / NRI) ** 0.9 for j in range(NRI + 1)]
        uvs = {}
        for i, ph in enumerate(phis):
            t = i / (NP - 1)
            for j, r in enumerate(rs_o):
                x, y = cl_xy(r, ph)
                k = V_(("o", i, j), (x, y, cl_z(r, ph, top)), None); uvs[k] = A.uv(R_SH, t, r)
            for j, r in enumerate(rs_i):
                x, y = cl_xy(r, ph, EPS)
                z = cl_z(r, ph, top, 0.86) + (0.0 if r > 0.999 else 0.0)
                k = V_(("i", i, j), (x, y, z), None); uvs[k] = A.uv(R_IN, t, r)
        def F(a, b, c, d, reg_uv=None):
            f = (idx[a], idx[b], idx[c], idx[d])
            if not top:
                f = f[::-1]
            fs.append(f)
            fuv.append([uvs[q] for q in f] if reg_uv is None else (reg_uv if top else reg_uv[::-1]))
        for i in range(NP - 1):
            for j in range(NRO):
                F(("o", i, j), ("o", i + 1, j), ("o", i + 1, j + 1), ("o", i, j + 1))
            for j in range(NRI):
                F(("i", i, j + 1), ("i", i + 1, j + 1), ("i", i + 1, j), ("i", i, j))
            t0, t1 = i / (NP - 1), (i + 1) / (NP - 1)
            F(("o", i, NRO), ("o", i + 1, NRO), ("i", i + 1, NRI), ("i", i, NRI),
              [A.uv(R_RIM, t0, 0.0), A.uv(R_RIM, t1, 0.0), A.uv(R_RIM, t1, 1.0), A.uv(R_RIM, t0, 1.0)])
        return vs, fs, fuv

    vs, fs, fuv = valve(False)
    bot = mk19(vs, fs, fuv, m, "shell_bottom", True)
    # mantle: fleshy surface filling the lower valve at lip level, its edge bulging slightly out between the lips
    vs, fs, fuv = [], [], []
    NRM = 5
    for i, ph in enumerate(phis):
        t = i / (NP - 1)
        te = abs(ph) / CL_PHI
        for j in range(NRM + 1):
            if j < NRM:
                r = 0.04 + 0.96 * (j / (NRM - 1)) ** 0.8
                x, y = cl_xy(r, ph, EPS * 0.6)
                z = CL_Z + cl_wave(ph) * r ** 0.85 + CL_GAP * 0.5 + 0.012 * math.sin(math.pi * r) - 0.012 * (1 - r)
            else:                                    # rolled mantle edge pushed out between the lips
                bulge = 0.022 * math.sqrt(max(0.0, 1 - te ** 4))
                x, y = cl_xy(1.0, ph, -bulge / 0.35)
                z = CL_Z + cl_wave(ph) + CL_GAP * 0.45
            vs.append(Vector((x, y, z)))
    for i in range(NP - 1):
        for j in range(NRM):
            a = i * (NRM + 1) + j
            f = (a, a + NRM + 1, a + NRM + 2, a + 1)
            fs.append(f)
            fuv.append([A.uv(R_MA, (q // (NRM + 1)) / (NP - 1), (q % (NRM + 1)) / NRM) for q in f])
    man = mk19(vs, fs, fuv, m, "mantle", True)
    bot = join([bot, man], "shell_bottom")
    vs, fs, fuv = valve(True)
    top = mk19(vs, fs, fuv, m, "shell_top", True)
    hinge = (0.0, CL_HY, CL_Z + CL_GAP)
    set_origin(top, hinge); top.location = hinge
    for o in (bot, top):
        o.data.update()
    print("TRIS clam_giant", tris_scene([bot, top]))
    export19("clam_giant", [bot, top])


# ====================================================================== SWIM-SHADER FISH
# One mesh, one material (painted atlas, the swim shader keeps albedo / roughness / metal), forward +Y (nose),
# tail toward -Y, origin at the body centre, +Z up. Body uv: u along the body (tail 0 -> nose 1), v belly 0 -> back 1.
SAtlas = SC["Atlas"]; s_uv = SC["uvgrid"]; s_fbm = SC["fbm"]; s_mix = SC["mix"]; s_ss = SC["sstep"]
body_loft = SC["body_loft"]; fin2 = SC["fin2"]; eye_ball = SC["eye_ball"]; cone = SC["cone"]; st_at = SC["st_at"]
fin_rays = SC["fin_rays"]; eye_paint = SC["eye_paint"]; solid = SC["solid"]; atlas_mat = SC["atlas_mat"]


def fish_finish(name, m):
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    o = join(objs, name)
    o.name = name
    # one material slot only
    o.data.materials.clear(); o.data.materials.append(m)
    print("TRIS", name, tris_scene([o]))
    export19(name, [o])


def spotted_fin(base, spot, seed, n=60, r=(0.025, 0.05), rays=12, edge=None, tip=None):
    def f(H, W):
        U, V = s_uv(H, W)
        nn = s_fbm(H, W, 3, 6, seed)
        c = s_mix(base, tip if tip is not None else base, s_ss(0.2, 1.0, V) * 0.8)
        fr = np.abs(((U * rays + 0.3 * (nn - 0.5)) % 1.0) - 0.5) * 2
        ray = s_ss(0.75, 0.97, fr)
        c = c * (1 - 0.18 * ray)[..., None]
        rng = np.random.default_rng(seed)
        for k in range(n):
            su, sv = rng.uniform(0.02, 0.98), rng.uniform(0.08, 0.95)
            rr = rng.uniform(*r)
            d = np.hypot((U - su) * (W / H), V - sv) / rr
            c = s_mix(c, spot, s_ss(1.0, 0.6, d) * rng.uniform(0.6, 0.95))
        if edge is not None:
            c = s_mix(c, edge, s_ss(0.9, 0.98, V))
        return c
    return f


def m_lionfish():
    """Lionfish (0.35 m): maroon and cream vertical bands (thin bands between the broad ones), long separate
    venomous dorsal spines with banded flag membranes, huge fan-like pectoral fins with free banded rays,
    spotted soft fins, frilly tentacles over the red eyes, big upturned mouth."""
    reset()
    A = SAtlas(1024, 512)
    R_BODY = (0, 0.5, 1, 1); R_PECT = (0, 0, 0.5, 0.5); R_SPINE = (0.5, 0.25, 0.75, 0.5); R_SOFT = (0.75, 0.25, 1, 0.5)
    R_EYE = (0.5, 0, 0.625, 0.25); R_DARK = (0.625, 0, 0.75, 0.25); R_MOUTH = (0.75, 0, 0.875, 0.25); R_TENT = (0.875, 0, 1, 0.25)
    Y0, Y1 = -0.115, 0.18
    MAR = (0.46, 0.11, 0.07); CRE = (0.93, 0.86, 0.76); BRN = (0.30, 0.10, 0.06)

    def body(H, W):
        U, V = s_uv(H, W)
        y = Y0 + (Y1 - Y0) * U
        n = s_fbm(H, W, 3, 12, 1101)
        # broad maroon bands with thin dark lines between, leaning forward toward the back
        w = y * 1.0 - 0.018 * (V - 0.5) + 0.004 * (n - 0.5)
        ph = (w / 0.026) % 1.0
        broad = s_ss(0.08, 0.16, ph) * s_ss(0.62, 0.54, ph)
        thin = np.exp(-((ph - 0.80) / 0.035) ** 2)
        c = s_mix(CRE, MAR, broad)
        c = s_mix(c, BRN, thin * 0.85)
        # head: bands radiate from the eye, darker snout; belly paler
        # head: narrower bands slanting the other way, one dark band down through the eye
        wh = y + 0.05 * (V - 0.6) ** 2 * 4 + 0.03 * (V - 0.5) + 0.003 * (n - 0.5)
        phh = (wh / 0.017) % 1.0
        hb = s_ss(0.1, 0.2, phh) * s_ss(0.62, 0.52, phh)
        hm = s_ss(0.10, 0.115, y)
        c = s_mix(c, s_mix(CRE, MAR, hb), hm)
        eyeb = np.exp(-((y - 0.138 + 0.02 * (V - 0.62)) / 0.006) ** 2) * s_ss(0.25, 0.45, V)
        c = s_mix(c, BRN, eyeb * 0.9)
        c = s_mix(c, (0.96, 0.92, 0.86), s_ss(0.3, 0.05, V) * 0.6)
        c = c * (0.92 + 0.12 * n)[..., None]
        return c

    def pect(H, W):
        U, V = s_uv(H, W)                     # U across the rays (fan angle), V base -> tip
        n = s_fbm(H, W, 3, 6, 1102)
        k = 13
        fr = np.abs(((U * k) % 1.0) - 0.5) * 2
        ray = s_ss(0.55, 0.9, fr)            # 1 on a ray
        band = 0.5 + 0.5 * np.sin(V * 2 * math.pi * 9 + U * 3)
        rayc = s_mix(MAR, CRE, s_ss(0.3, 0.7, band))
        mem = s_mix((0.74, 0.52, 0.48), (0.84, 0.74, 0.70), V)
        mem = s_mix(mem, (0.62, 0.30, 0.24), s_ss(0.3, 0.7, 0.5 + 0.5 * np.sin(V * 2 * math.pi * 4.5 + 2 * U)) * 0.25)
        rng = np.random.default_rng(1103)
        for q in range(70):
            su, sv = rng.uniform(0, 1), rng.uniform(0.1, 0.8); rr = rng.uniform(0.02, 0.04)
            d = np.hypot((U - su) * 2, V - sv) / rr
            mem = s_mix(mem, BRN, s_ss(1.0, 0.6, d) * 0.7)
        c = s_mix(mem, rayc, ray)
        return c * (0.94 + 0.08 * n)[..., None]

    def spine(H, W):
        U, V = s_uv(H, W)
        band = 0.5 + 0.5 * np.sin(V * 2 * math.pi * 6)
        c = s_mix(MAR, CRE, s_ss(0.35, 0.65, band))
        c = s_mix(c, (0.85, 0.72, 0.66), s_ss(0.6, 1.0, U) * 0.4)
        return c

    A.paint(R_BODY, body); A.paint(R_PECT, pect); A.paint(R_SPINE, spine)
    A.paint(R_SOFT, spotted_fin((0.80, 0.70, 0.64), BRN, 1104, n=50, r=(0.03, 0.06), rays=12))
    A.paint(R_EYE, eye_paint((0.62, 0.14, 0.08), ir=0.8))
    A.paint(R_DARK, spotted_fin((0.12, 0.06, 0.08), (0.85, 0.82, 0.86), 1105, n=30, r=(0.04, 0.07), rays=6))
    A.paint(R_MOUTH, solid((0.88, 0.78, 0.70)))
    A.paint(R_TENT, spine)
    m = atlas_mat("lionfish", A, 0.45, 0.05, 0.6); SC["_CUR_MAT"][0] = m
    st = [(-0.115, 0, 0.0, 0.0065, 0.012, 0.012), (-0.095, 0, 0.0, 0.010, 0.017, 0.016), (-0.06, 0, 0.002, 0.016, 0.028, 0.026, 0.85),
          (-0.02, 0, 0.004, 0.022, 0.040, 0.034, 0.8), (0.02, 0, 0.005, 0.026, 0.047, 0.040, 0.8), (0.06, 0, 0.006, 0.028, 0.049, 0.042, 0.8),
          (0.10, 0, 0.006, 0.027, 0.045, 0.036, 0.85), (0.13, 0, 0.004, 0.022, 0.035, 0.027), (0.155, 0, 0.0, 0.017, 0.023, 0.018),
          (0.172, 0, -0.004, 0.011, 0.013, 0.011)]
    body_loft(st, 16, A, R_BODY, m, "body", nose=(0, 0.18, -0.003))
    # lower jaw of the big upturned mouth
    jaw = [(0.13, 0, -0.022, 0.016, 0.006, 0.008), (0.155, 0, -0.016, 0.014, 0.006, 0.007), (0.178, 0, -0.008, 0.009, 0.005, 0.005)]
    body_loft(jaw, 8, A, R_MOUTH, m, "jaw", nose=(0, 0.186, -0.004))
    X = (1, 0, 0)

    def back(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc + rt

    def belly(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc - rb
    # 13 dorsal spines: long, separate, leaning back, each with a narrow banded flag of membrane behind it
    for k in range(13):
        y = 0.112 - k * 0.0115
        Ls = 0.055 + 0.065 * math.sin(math.pi * min(1.0, (k + 1.5) / 11.0)) - 0.02 * max(0, k - 9)
        lean = math.radians(18 + 2.2 * k)
        b = Vector((0, y, back(y) - 0.004))
        d = Vector((0, -math.sin(lean), math.cos(lean)))
        tip = b + d * Ls
        cone(b, tip, 0.0019, A, R_SPINE, verts=4)
        # flag: from the spine back toward the next spine, notched (membrane only on the lower 2/3)
        p = Vector((0, -math.cos(lean), -math.sin(lean)))    # perpendicular, backward
        outl = [(0.0, 0.0), (0.0, Ls * 0.35), (0.0, Ls * 0.7), (0.007, Ls * 0.62), (0.011, Ls * 0.38), (0.012, 0.0)]
        fin2([(-q[0], q[1]) for q in outl], (-0.005, Ls * 0.25), 0.0012, b + Vector((0, -0.001, 0)), -p, d, X, A, R_SPINE,
             K=1, name="flag", tex_box=(-0.012, 0.0, 0.0, Ls * 0.7))
    # soft dorsal, anal, caudal: rounded and spotted
    top = [(-0.03, back(-0.03) - 0.006), (-0.032, back(-0.032) + 0.03), (-0.05, back(-0.05) + 0.045), (-0.075, back(-0.075) + 0.042),
           (-0.095, back(-0.095) + 0.03), (-0.106, back(-0.104) + 0.012), (-0.1, back(-0.1) - 0.006)]
    fin2(top, (-0.06, back(-0.06) + 0.012), 0.003, (0, 0, 0), (0, 1, 0), (0, 0, 1), X, A, R_SOFT, name="dorsal2",
         tex_box=(-0.106, back(-0.03) - 0.01, -0.03, back(-0.05) + 0.045))
    an = [(-0.035, belly(-0.035) + 0.006), (-0.04, belly(-0.04) - 0.025), (-0.06, belly(-0.06) - 0.038), (-0.085, belly(-0.085) - 0.032),
          (-0.1, belly(-0.1) - 0.015), (-0.096, belly(-0.096) + 0.006)]
    fin2([(y, -z) for (y, z) in an], (-0.065, -belly(-0.065) + 0.01), 0.003, (0, 0, 0), (0, 1, 0), (0, 0, -1), X, A, R_SOFT, name="anal",
         tex_box=(-0.1, 0.0, -0.035, 0.07))
    cau = [(0.012, -0.004), (0.022, 0.015), (0.036, 0.035), (0.042, 0.055), (0.036, 0.068), (0.02, 0.074), (0.0, 0.076),
           (-0.02, 0.074), (-0.036, 0.068), (-0.042, 0.055), (-0.036, 0.035), (-0.022, 0.015), (-0.012, -0.004)]
    fin2(cau, (0.0, 0.02), 0.003, (0, -0.108, 0.0), (0, 0, 1), (0, -1, 0), X, A, R_SOFT, name="caudal", tex_box=(-0.042, -0.004, 0.042, 0.076))
    for s in (-1, 1):
        # pectoral: a huge fan swept back and spread like a wing; comb edge (free ray tips past the membrane)
        base = Vector((s * 0.022, 0.07, -0.012))
        qd = Vector((s * 0.55, -1.0, -0.15)).normalized()        # fan axis (backward / outward)
        nd = Vector((s * 0.35, 0.15, 1.0)); nd = (nd - qd * nd.dot(qd)).normalized()
        pd = qd.cross(nd).normalized() * s
        NRAY = 13
        angs = [0.95 - 1.9 * i / (NRAY - 1) for i in range(NRAY)]
        def rlen(a):
            return 0.12 * (0.66 + 0.34 * math.cos((a + 0.25) * 0.9))
        outl = [(0.012, -0.004)]
        for i, a in enumerate(angs):
            Lr = rlen(a) * (1.06 if i % 2 == 0 else 1.0)
            outl.append((math.sin(a) * Lr * 0.62, math.cos(a) * Lr))
            if i < NRAY - 1:
                an = (a + angs[i + 1]) / 2
                Ln = rlen(an) * 0.9
                outl.append((math.sin(an) * Ln * 0.62, math.cos(an) * Ln))
        outl.append((-0.012, -0.004))
        fin2(outl, (0.0, 0.03), 0.003, base, pd, qd, nd, A, R_PECT, K=2, name="pect",
             tex_box=(-0.075, -0.004, 0.075, 0.13))
        # pelvic: dark, pointed, below the pectorals
        qd2 = Vector((s * 0.2, -0.6, -1.0)).normalized()
        fin2([(-0.006, -0.002), (0.006, -0.002), (0.008, 0.02), (0.004, 0.04), (0.0, 0.05), (-0.004, 0.035), (-0.007, 0.015)], (0.0, 0.012), 0.003,
             (s * 0.01, 0.06, -0.035), Vector((0, 1, 0)).cross(qd2).normalized() * s, qd2, (1, 0, 0), A, R_DARK, name="pelvic",
             tex_box=(-0.008, -0.002, 0.008, 0.05))
        eye_ball((s * 0.0165, 0.138, 0.012), 0.0085, (s * 1, 0.25, 0.25), A, R_EYE, seg=10, ring=6)
        # frilly tentacle over the eye
        b = Vector((s * 0.012, 0.137, 0.024))
        fin2([(-0.003, 0.0), (0.003, 0.0), (0.004, 0.012), (0.001, 0.022), (-0.002, 0.016), (-0.004, 0.008)], (0.0, 0.006), 0.0015,
             b, (0, 1, 0), Vector((s * 0.3, -0.2, 1)).normalized(), (1, 0, 0), A, R_TENT, K=1, name="tent", tex_box=(-0.004, 0.0, 0.004, 0.022))
    fish_finish("lionfish", m)


def scale_pattern(U, V, nu, nv, seed):
    """overlapping fish scales in body uv: returns (edge 0..1 on the scale rims, cell centre distance)"""
    # rows staggered: each scale is a disc whose rear rim shows (scales overlap toward the tail)
    X = U * nu; Y = V * nv
    row = np.floor(Y)
    X2 = X + 0.5 * (row % 2)
    fx = (X2 % 1.0); fy = (Y % 1.0)
    d = np.hypot((fx - 0.62) * 1.0, (fy - 0.5) * 1.2)
    rim = s_ss(0.40, 0.5, d) * s_ss(0.58, 0.51, d) * (fx < 0.75)
    return rim, d


def m_parrotfish():
    """Parrotfish (0.6 m, terminal phase): deep robust body of big outlined scales, blue-green with salmon scale
    margins, a fused beak of pale teal tooth plates, salmon and blue bands around the eyes and mouth, a long low
    dorsal, lunate tail with streaming lobes, blue-edged fins."""
    reset()
    A = SAtlas(1024, 512)
    R_BODY = (0, 0.5, 1, 1); R_CAUD = (0, 0, 0.5, 0.25); R_DORS = (0, 0.25, 0.5, 0.5); R_PECT = (0.5, 0.25, 0.75, 0.5)
    R_EYE = (0.5, 0, 0.625, 0.25); R_BEAK = (0.625, 0, 0.75, 0.25); R_ANAL = (0.75, 0.25, 1, 0.5); R_DARK = (0.75, 0, 0.875, 0.25)
    Y0, Y1 = -0.2, 0.3
    TEAL = (0.10, 0.52, 0.46); BLUE = (0.12, 0.36, 0.58); SAL = (0.88, 0.48, 0.38)

    def body(H, W):
        U, V = s_uv(H, W)
        y = Y0 + (Y1 - Y0) * U
        n = s_fbm(H, W, 3, 10, 1201); n2 = s_fbm(H, W, 8, 30, 1202)
        rim, d = scale_pattern(U, V, 34, 9, 1203)
        c = s_mix(TEAL, BLUE, s_ss(0.55, 0.95, V) * 0.7 + 0.2 * (n - 0.5))
        c = s_mix(c, (0.30, 0.66, 0.56), s_ss(0.35, 0.05, V) * 0.6)                 # paler belly
        cen = s_ss(0.4, 0.0, d)
        c = s_mix(c, np.minimum(1, np.asarray(TEAL) * 1.35), cen * 0.35)
        hm = s_ss(0.17, 0.19, y)                                                  # head: no scales
        c = s_mix(c, s_mix(SAL, (0.55, 0.62, 0.45), s_ss(0.3, 0.8, n2)), rim * 0.55 * (1 - hm))
        # head: teal with salmon bands from the beak past the eye, a blue lip line
        hb = np.abs(((V - 0.55 - 0.9 * (y - 0.25)) / 0.08) % 1.0 - 0.5) * 2
        c = s_mix(c, SAL, s_ss(0.75, 0.9, hb) * hm * 0.8)
        lip = np.exp(-((V - 0.36 - 0.6 * (y - 0.27)) / 0.025) ** 2) * hm
        c = s_mix(c, (0.20, 0.30, 0.70), lip * 0.8)
        # gill cover edge
        g = np.exp(-((y - 0.17 - 0.05 * (V - 0.5) ** 2) / 0.004) ** 2) * s_ss(0.85, 0.6, V)
        c = c * (1 - 0.35 * g[..., None])
        return c * (0.92 + 0.12 * n2)[..., None]

    def fin_b(base, edge, stripe):
        def f(H, W):
            U, V = s_uv(H, W)
            n = s_fbm(H, W, 3, 6, 1204)
            c = s_mix(base, stripe, s_ss(0.35, 0.5, V) * s_ss(0.7, 0.55, V))
            c = s_mix(c, edge, s_ss(0.85, 0.95, V))
            fr = np.abs(((U * 14) % 1.0) - 0.5) * 2
            return c * (1 - 0.12 * s_ss(0.75, 0.95, fr))[..., None] * (0.94 + 0.1 * n)[..., None]
        return f
    A.paint(R_BODY, body)
    A.paint(R_CAUD, fin_b(TEAL, (0.20, 0.30, 0.75), SAL))
    A.paint(R_DORS, fin_b(SAL, (0.20, 0.35, 0.80), TEAL))
    A.paint(R_ANAL, fin_b(SAL, (0.20, 0.35, 0.80), TEAL))
    A.paint(R_PECT, fin_b((0.30, 0.55, 0.55), (0.82, 0.55, 0.45), (0.20, 0.40, 0.65)))
    A.paint(R_EYE, eye_paint((0.85, 0.55, 0.20), ir=0.7))
    A.paint(R_BEAK, lambda H, W: s_mix((0.62, 0.86, 0.80), (0.92, 0.95, 0.88), s_uv(H, W)[1]) * 1.0)
    A.paint(R_DARK, solid((0.12, 0.18, 0.22)))
    m = atlas_mat("parrotfish", A, 0.4, 0.1, 0.7); SC["_CUR_MAT"][0] = m
    st = [(-0.2, 0, 0.0, 0.012, 0.025, 0.025), (-0.175, 0, 0.0, 0.018, 0.034, 0.033), (-0.13, 0, 0.002, 0.032, 0.062, 0.058, 0.85),
          (-0.07, 0, 0.004, 0.045, 0.092, 0.084, 0.8), (0.0, 0, 0.006, 0.053, 0.11, 0.097, 0.8), (0.07, 0, 0.008, 0.056, 0.114, 0.099, 0.8),
          (0.14, 0, 0.008, 0.053, 0.108, 0.09, 0.82), (0.2, 0, 0.006, 0.046, 0.095, 0.07, 0.85), (0.245, 0, 0.0, 0.037, 0.072, 0.048),
          (0.275, 0, -0.008, 0.027, 0.046, 0.03), (0.292, 0, -0.014, 0.017, 0.024, 0.017)]
    body_loft(st, 18, A, R_BODY, m, "body", nose=(0, 0.298, -0.016))
    # beak: fused tooth plates, upper and lower
    for (zc, sgn) in ((-0.006, 1), (-0.026, -1)):
        bk = [(0.278, 0, zc, 0.018, 0.009, 0.009), (0.292, 0, zc - 0.002 * sgn, 0.015, 0.007, 0.007), (0.304, 0, zc - 0.004 * sgn, 0.009, 0.005, 0.005)]
        body_loft(bk, 10, A, R_BEAK, m, "beak", nose=(0, 0.309, zc - 0.005 * sgn))
    X = (1, 0, 0)

    def back(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc + rt

    def belly(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc - rb
    top = [(0.17, back(0.17) - 0.01), (0.165, back(0.165) + 0.03), (0.1, back(0.1) + 0.036), (0.0, back(0.0) + 0.036), (-0.1, back(-0.1) + 0.035),
           (-0.15, back(-0.15) + 0.03), (-0.172, back(-0.172) + 0.012), (-0.165, back(-0.165) - 0.008), (0.0, back(0.0) - 0.012)]
    fin2(top, (0.0, back(0.0) + 0.01), 0.004, (0, 0, 0), (0, 1, 0), (0, 0, 1), X, A, R_DORS, name="dorsal",
         tex_box=(-0.172, back(0.0) - 0.012, 0.17, back(0.0) + 0.036))
    an = [(-0.02, belly(-0.02) + 0.008), (-0.03, belly(-0.03) - 0.028), (-0.1, belly(-0.1) - 0.032), (-0.155, belly(-0.155) - 0.026),
          (-0.172, belly(-0.172) - 0.008), (-0.165, belly(-0.165) + 0.008)]
    fin2([(y, -z) for (y, z) in an], (-0.09, -belly(-0.09) + 0.01), 0.004, (0, 0, 0), (0, 1, 0), (0, 0, -1), X, A, R_ANAL, name="anal",
         tex_box=(-0.172, 0.05, -0.02, 0.12))
    # lunate caudal with streaming lobes
    up = [(0.022, -0.01), (0.032, 0.02), (0.05, 0.05), (0.08, 0.085), (0.112, 0.118), (0.1, 0.112), (0.07, 0.092), (0.04, 0.078), (0.015, 0.07)]
    cau = up + [(0.0, 0.068)] + [(-p, q) for (p, q) in up[::-1]]
    fin2(cau, (0.0, 0.025), 0.005, (0, -0.19, 0.0), (0, 0, 1), (0, -1, 0), X, A, R_CAUD, name="caudal", tex_box=(-0.112, -0.01, 0.112, 0.118))
    for s in (-1, 1):
        qd = Vector((s * 0.35, -1, -0.1)).normalized(); nd = Vector((0, 0, 1)).cross(qd).normalized()
        fin2([(-0.016, -0.003), (0.016, -0.003), (0.021, 0.025), (0.018, 0.05), (0.01, 0.075), (0.0, 0.08), (-0.008, 0.06), (-0.014, 0.03)],
             (0.0, 0.02), 0.004, (s * 0.048, 0.17, -0.025), (0, 0, 1), qd, nd, A, R_PECT, name="pect", tex_box=(-0.016, -0.003, 0.021, 0.08))
        qd2 = Vector((s * 0.25, -0.8, -1.0)).normalized()
        fin2([(-0.008, -0.002), (0.008, -0.002), (0.01, 0.02), (0.005, 0.04), (0.0, 0.05), (-0.006, 0.03)], (0.0, 0.012), 0.004,
             (s * 0.018, 0.12, -0.075), Vector((0, 1, 0)).cross(qd2).normalized() * s, qd2, (1, 0, 0), A, R_PECT, name="pelvic",
             tex_box=(-0.008, -0.002, 0.01, 0.05))
        eye_ball((s * 0.035, 0.232, 0.03), 0.011, (s * 1, 0.3, 0.12), A, R_EYE, seg=10, ring=6)
    fish_finish("parrotfish", m)


def m_butterflyfish():
    """Butterflyfish (0.18 m): a thin, tall disc with continuous dorsal and anal fins, short pointed snout; white
    with fine oblique grey lines, the rear half and fins golden yellow, a black eye band edged white, an
    eye-spot on the soft dorsal and a dark-edged tail."""
    reset()
    A = SAtlas(512, 512)
    R_BODY = (0, 0.5, 1, 1); R_DORS = (0, 0.25, 0.5, 0.5); R_ANAL = (0.5, 0.25, 1, 0.5); R_CAUD = (0, 0, 0.5, 0.25)
    R_EYE = (0.5, 0, 0.75, 0.25); R_PECT = (0.75, 0, 1, 0.25)
    Y0, Y1 = -0.065, 0.085
    YEL = (0.98, 0.80, 0.12); WHT = (0.95, 0.94, 0.90); BLK = (0.05, 0.05, 0.06)

    def body(H, W):
        U, V = s_uv(H, W)
        y = Y0 + (Y1 - Y0) * U
        n = s_fbm(H, W, 3, 6, 1301)
        c = s_mix(WHT, YEL, s_ss(0.02, -0.03, y + 0.05 * (V - 0.5)))
        lines = np.abs((((y + 0.6 * (V - 0.5) * 0.08) / 0.0065) % 1.0) - 0.5) * 2
        c = s_mix(c, (0.55, 0.55, 0.58), s_ss(0.8, 0.95, lines) * 0.5 * s_ss(-0.04, 0.0, y))
        eb = np.abs(y - (0.052 + 0.03 * (V - 0.6)))
        c = s_mix(c, WHT, s_ss(0.012, 0.009, eb))
        c = s_mix(c, BLK, s_ss(0.0085, 0.0065, eb) * s_ss(0.05, 0.2, V))
        c = s_mix(c, (0.85, 0.65, 0.2), s_ss(0.072, 0.08, y) * 0.6)          # snout
        return c * (0.94 + 0.08 * n)[..., None]

    def dors(H, W):
        U, V = s_uv(H, W)
        c = s_mix(YEL, (0.96, 0.72, 0.10), V)
        c = s_mix(c, BLK, s_ss(0.86, 0.9, V) * s_ss(0.96, 0.92, V))
        c = s_mix(c, (0.95, 0.95, 0.9), s_ss(0.94, 0.98, V))
        d = np.hypot((U - 0.28) * 2.0, V - 0.5)
        c = s_mix(c, WHT, s_ss(0.13, 0.1, d)); c = s_mix(c, BLK, s_ss(0.1, 0.08, d))
        return c

    def anal(H, W):
        U, V = s_uv(H, W)
        c = s_mix(YEL, (0.96, 0.72, 0.10), V)
        c = s_mix(c, BLK, s_ss(0.86, 0.9, V) * s_ss(0.96, 0.92, V))
        return s_mix(c, (0.95, 0.95, 0.9), s_ss(0.94, 0.98, V))

    def caud(H, W):
        U, V = s_uv(H, W)
        c = s_mix(YEL, (0.9, 0.86, 0.7), s_ss(0.4, 0.7, V))
        c = s_mix(c, BLK, s_ss(0.72, 0.76, V) * s_ss(0.84, 0.8, V))
        return s_mix(c, (0.85, 0.88, 0.88), s_ss(0.84, 0.9, V))
    A.paint(R_BODY, body); A.paint(R_DORS, dors); A.paint(R_ANAL, anal); A.paint(R_CAUD, caud)
    A.paint(R_EYE, eye_paint((0.15, 0.12, 0.08), ir=0.75))
    A.paint(R_PECT, fin_rays((0.92, 0.88, 0.70), (0.95, 0.92, 0.80), 10, seed=1302))
    m = atlas_mat("butterflyfish", A, 0.35, 0.1, 0.5); SC["_CUR_MAT"][0] = m
    st = [(-0.065, 0, 0.0, 0.004, 0.011, 0.011), (-0.055, 0, 0.0, 0.006, 0.016, 0.016), (-0.035, 0, 0.002, 0.009, 0.032, 0.03, 0.75),
          (-0.01, 0, 0.003, 0.012, 0.045, 0.04, 0.7), (0.02, 0, 0.004, 0.013, 0.048, 0.042, 0.7), (0.045, 0, 0.004, 0.012, 0.04, 0.034, 0.72),
          (0.065, 0, 0.002, 0.009, 0.022, 0.018, 0.8), (0.078, 0, -0.002, 0.005, 0.009, 0.007)]
    body_loft(st, 16, A, R_BODY, m, "body", nose=(0, 0.086, -0.003))
    X = (1, 0, 0)

    def back(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc + rt

    def belly(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc - rb
    top = [(0.042, back(0.042) - 0.006), (0.04, back(0.04) + 0.004), (0.032, back(0.032) + 0.01), (0.018, back(0.018) + 0.014),
           (0.0, back(0.0) + 0.018), (-0.02, back(-0.02) + 0.021), (-0.036, back(-0.036) + 0.023), (-0.048, back(-0.048) + 0.021),
           (-0.057, back(-0.057) + 0.015), (-0.062, back(-0.062) + 0.006), (-0.063, back(-0.063) - 0.003), (-0.01, back(-0.01) - 0.008)]
    fin2(top, (-0.02, back(-0.02) + 0.004), 0.003, (0, 0, 0), (0, 1, 0), (0, 0, 1), X, A, R_DORS, name="dorsal",
         tex_box=(-0.062, back(0.0) - 0.008, 0.04, back(0.0) + 0.024))
    an = [(0.002, belly(0.002) + 0.006), (-0.002, belly(-0.002) - 0.006), (-0.012, belly(-0.012) - 0.014), (-0.028, belly(-0.028) - 0.019),
          (-0.042, belly(-0.042) - 0.019), (-0.054, belly(-0.054) - 0.014), (-0.061, belly(-0.061) - 0.005), (-0.06, belly(-0.06) + 0.005)]
    fin2([(y, -z) for (y, z) in an], (-0.03, -belly(-0.03) + 0.006), 0.003, (0, 0, 0), (0, 1, 0), (0, 0, -1), X, A, R_ANAL, name="anal",
         tex_box=(-0.062, 0.02, 0.0, 0.065))
    cau = [(0.009, -0.004), (0.016, 0.01), (0.02, 0.022), (0.018, 0.03), (0.0, 0.032), (-0.018, 0.03), (-0.02, 0.022), (-0.016, 0.01), (-0.009, -0.004)]
    fin2(cau, (0.0, 0.01), 0.0025, (0, -0.06, 0.0), (0, 0, 1), (0, -1, 0), X, A, R_CAUD, name="caudal", tex_box=(-0.02, -0.004, 0.02, 0.032))
    for s in (-1, 1):
        qd = Vector((s * 0.3, -1, -0.15)).normalized(); nd = Vector((0, 0, 1)).cross(qd).normalized()
        fin2([(-0.006, -0.002), (0.006, -0.002), (0.008, 0.012), (0.006, 0.024), (0.0, 0.028), (-0.005, 0.016)], (0.0, 0.008), 0.0018,
             (s * 0.012, 0.035, -0.01), (0, 0, 1), qd, nd, A, R_PECT, name="pect", tex_box=(-0.006, -0.002, 0.008, 0.028))
        eye_ball((s * 0.0095, 0.058, 0.01), 0.0058, (s * 1, 0.25, 0.1), A, R_EYE, seg=10, ring=6)
    fish_finish("butterflyfish", m)


def m_damselfish():
    """Damselfish (0.1 m): small oval reef fish, electric cobalt blue with two neon-cyan stripes along the back,
    a yellow belly and a forked yellow tail."""
    reset()
    A = SAtlas(512, 256)
    R_BODY = (0, 0.5, 1, 1); R_CAUD = (0, 0, 0.5, 0.5); R_FIN = (0.5, 0, 0.75, 0.5); R_EYE = (0.75, 0, 1, 0.5)
    Y0, Y1 = -0.032, 0.048
    COB = (0.06, 0.22, 0.75); CYN = (0.35, 0.85, 1.0); YEL = (0.98, 0.80, 0.18)

    def body(H, W):
        U, V = s_uv(H, W)
        y = Y0 + (Y1 - Y0) * U
        n = s_fbm(H, W, 3, 8, 1401)
        c = s_mix(YEL, COB, s_ss(0.28, 0.42, V + 0.12 * s_ss(0.0, -0.03, y)))
        c = s_mix(c, (0.03, 0.10, 0.40), s_ss(0.8, 0.98, V) * 0.6)
        for (vc, w) in ((0.62, 0.025), (0.82, 0.02)):
            st_ = np.exp(-((V - vc - 0.05 * (y - 0.0) / 0.05) / w) ** 2) * s_ss(-0.03, -0.015, y) * s_ss(0.046, 0.035, y)
            c = s_mix(c, CYN, st_ * 0.9)
        rim, d = scale_pattern(U, V, 22, 7, 1402)
        c = c * (1 - 0.1 * rim)[..., None]
        return c * (0.95 + 0.08 * n)[..., None]
    A.paint(R_BODY, body)
    A.paint(R_CAUD, fin_rays(YEL, (0.98, 0.88, 0.40), 12, origin=(0.5, -0.35), seed=1403))
    A.paint(R_FIN, fin_rays((0.10, 0.30, 0.80), (0.35, 0.70, 0.95), 10, seed=1404))
    A.paint(R_EYE, eye_paint((0.20, 0.30, 0.55), ir=0.78))
    m = atlas_mat("damselfish", A, 0.3, 0.15, 0.5); SC["_CUR_MAT"][0] = m
    st = [(-0.032, 0, 0.0, 0.003, 0.0055, 0.0055), (-0.025, 0, 0.0, 0.0045, 0.008, 0.008), (-0.012, 0, 0.001, 0.0075, 0.015, 0.014, 0.85),
          (0.005, 0, 0.001, 0.009, 0.02, 0.018, 0.8), (0.022, 0, 0.001, 0.0092, 0.019, 0.016, 0.82), (0.036, 0, 0.0, 0.0075, 0.013, 0.011),
          (0.045, 0, -0.001, 0.0045, 0.006, 0.005)]
    body_loft(st, 14, A, R_BODY, m, "body", nose=(0, 0.049, -0.0015))
    X = (1, 0, 0)

    def back(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc + rt

    def belly(y):
        xc, zc, rx, rt, rb = st_at(st, y); return zc - rb
    top = [(0.024, back(0.024) - 0.003), (0.021, back(0.021) + 0.007), (0.0, back(0.0) + 0.008), (-0.018, back(-0.018) + 0.009),
           (-0.027, back(-0.027) + 0.004), (-0.025, back(-0.025) - 0.002), (0.0, back(0.0) - 0.003)]
    fin2(top, (0.0, back(0.0) + 0.002), 0.0015, (0, 0, 0), (0, 1, 0), (0, 0, 1), X, A, R_FIN, name="dorsal",
         tex_box=(-0.027, back(0.0) - 0.003, 0.024, back(0.0) + 0.009))
    an = [(-0.004, belly(-0.004) + 0.003), (-0.006, belly(-0.006) - 0.006), (-0.02, belly(-0.02) - 0.008), (-0.027, belly(-0.027) - 0.002),
          (-0.024, belly(-0.024) + 0.002)]
    fin2([(y, -z) for (y, z) in an], (-0.015, -belly(-0.015) + 0.002), 0.0015, (0, 0, 0), (0, 1, 0), (0, 0, -1), X, A, R_FIN, name="anal",
         tex_box=(-0.027, 0.01, -0.004, 0.03))
    up = [(0.004, -0.003), (0.007, 0.006), (0.012, 0.014), (0.016, 0.022), (0.012, 0.021), (0.006, 0.016), (0.002, 0.013)]
    cau = up + [(0.0, 0.0125)] + [(-p, q) for (p, q) in up[::-1]]
    fin2(cau, (0.0, 0.005), 0.0015, (0, -0.03, 0.0), (0, 0, 1), (0, -1, 0), X, A, R_CAUD, name="caudal", tex_box=(-0.016, -0.003, 0.016, 0.022))
    for s in (-1, 1):
        qd = Vector((s * 0.3, -1, -0.1)).normalized(); nd = Vector((0, 0, 1)).cross(qd).normalized()
        fin2([(-0.003, -0.001), (0.003, -0.001), (0.004, 0.007), (0.003, 0.013), (0.0, 0.015), (-0.003, 0.009)], (0.0, 0.004), 0.001,
             (s * 0.008, 0.02, -0.004), (0, 0, 1), qd, nd, A, R_FIN, name="pect", tex_box=(-0.003, -0.001, 0.004, 0.015))
        eye_ball((s * 0.0062, 0.036, 0.004), 0.0036, (s * 1, 0.25, 0.1), A, R_EYE, seg=10, ring=6)
    fish_finish("damselfish", m)


# ====================================================================== JELLYFISH
# A moon-jelly-like drifter with long trailing tentacles: bell 0.4 m across (scalloped margin, 10 lappets), 4 frilly
# oral arms (~0.5 m) and 10 marginal tentacles (~1.2 m) hanging along -Z. Origin at the bell centre.
# One mesh, one material "jellyfish" (RGBA texture: alpha = opacity, alpha blended, double sided).
# Data for the translucent pulse shader:
#   UV  (Godot): y = 0 at the bell apex -> 0.2 at the bell margin (exumbrella and subumbrella alike, by distance
#                from the centre), marginal tentacles 0.2 (root) -> 1.0 (tip), oral arms 0.2 (root) -> 0.6 (tip).
#                x picks the atlas column (exumbrella 0..0.5 = angle around, subumbrella 0.5..1 = angle around,
#                tentacles 0..0.5 around the tube, oral arms 0.5..1 across the ribbon).
#   UV2 (Godot): x = part id (1.0 exumbrella, 0.75 subumbrella + margin, 0.5 oral arms, 0.0 tentacles),
#                y = per-strand random phase 0..1 (0 on the bell).
JF_SEG = 40          # around the bell
JF_LAP = 10          # marginal lappets (tentacles hang from the clefts between them)
JF_OUT = [(0.0, 0.080), (0.055, 0.075), (0.105, 0.058), (0.145, 0.033), (0.172, 0.006), (0.188, -0.020),
          (0.197, -0.042), (0.200, -0.060)]
JF_IN = [(0.0, 0.040), (0.06, 0.036), (0.11, 0.024), (0.15, 0.004), (0.175, -0.020), (0.189, -0.042),
         (0.195, -0.060)]


def jf_resample(pts, n):
    """Catmull-Rom through (r, z) points, resampled to n points evenly by arc length -> [(r, z, frac)]"""
    P = [Vector((r, 0.0, z)) for r, z in pts]
    dense = []
    for i in range(len(P) - 1):
        p0 = P[max(i - 1, 0)]; p1 = P[i]; p2 = P[i + 1]; p3 = P[min(i + 2, len(P) - 1)]
        for j in range(24):
            t = j / 24.0
            dense.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                                + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    dense.append(P[-1])
    cum = [0.0]
    for i in range(1, len(dense)):
        cum.append(cum[-1] + (dense[i] - dense[i - 1]).length)
    xs = [d.x for d in dense]; zs = [d.z for d in dense]
    out = []
    for k in range(n):
        tg = cum[-1] * k / (n - 1)
        out.append((float(np.interp(tg, cum, xs)), float(np.interp(tg, cum, zs)), k / (n - 1)))
    return out


def jf_lappet(a):
    """0 in the clefts between lappets, 1 at the lappet centres"""
    return (0.5 + 0.5 * math.cos(JF_LAP * a)) ** 0.6


def jf_tex(N=1024):
    """RGBA + height painted in (u, s) space: rows = Godot UV.y (s), cols = u. Returns arrays with row 0 = s 0."""
    H = W = N
    hw = W // 2
    sb = int(round(0.2 * H))             # bell rows (s 0..0.2)
    so = int(round(0.6 * H))             # oral arms end (s 0.6)
    rgb = np.zeros((H, W, 3), np.float32); al = np.zeros((H, W), np.float32); hh = np.zeros((H, W), np.float32)

    def grid_(h_, w_):
        v, u = np.mgrid[0:h_, 0:w_].astype(np.float32)
        return (u + 0.5) / w_, (v + 0.5) / h_

    gn = fbm19(sb, hw, 6, 24, 29)

    def gonads(A, T, w=0.05):
        g = np.zeros_like(A)
        for k in range(4):
            dA = ((A - k / 4.0 + 0.5) % 1.0) - 0.5
            x = dA * 2 * math.pi * np.maximum(T, 0.05); y = T - 0.47
            d = np.hypot(x, y)
            ring = sst(w * (0.8 + 0.5 * gn), w * 0.1, np.abs(d - 0.15 + 0.03 * (gn - 0.5)))
            th = np.abs(np.arctan2(x, -y))          # 0 = toward the apex: the horseshoe opens there
            g = np.maximum(g, ring * sst(0.55, 1.0, th))
        return g

    # ---- exumbrella (cols 0..hw, rows 0..sb): A = angle 0..1, T = 0 apex .. 1 margin
    A, T = grid_(sb, hw)
    n1 = fbm19(sb, hw, 4, 16, 3); n2 = fbm19(sb, hw, 8, 48, 5)
    Aw = A + 0.004 * (n2 - 0.5)
    d16 = np.abs(((Aw * 16 + 0.5) % 1.0) - 0.5) / 16 * 2 * math.pi * np.maximum(T, 0.05)
    canal = sst(0.009, 0.003, d16) * sst(0.22, 0.4, T) * sst(1.0, 0.94, T)
    d32 = np.abs(((Aw * 32) % 1.0) - 0.5) / 32 * 2 * math.pi * np.maximum(T, 0.05)
    canal = np.maximum(canal, 0.6 * sst(0.007, 0.002, d32) * sst(0.55, 0.75, T) * sst(1.0, 0.94, T))
    ringc = sst(0.012, 0.004, np.abs(T - 0.915))
    gon = gonads(A, T)
    wart = dots19(sb, hw, 260, 0.8, 2.0, 11) * sst(0.1, 0.3, T)
    rim = sst(0.95, 0.995, T)
    d10 = np.abs(((A * JF_LAP) % 1.0) - 0.5) / JF_LAP * 2 * math.pi
    rho = 0.7 * sst(0.035, 0.012, np.hypot(d10, (T - 0.965) * 1.2))
    c = lerpc((0.80, 0.86, 0.98), (0.70, 0.79, 0.95), T) * (0.93 + 0.14 * n1)[..., None]
    c = lerpc(c, (0.93, 0.95, 1.0), canal * 0.8 + ringc * 0.7)
    c = lerpc(c, (0.82, 0.56, 0.90), gon * (0.65 + 0.15 * n2))
    c = lerpc(c, (0.96, 0.97, 1.0), wart * 0.4 + rim * 0.4)
    c = lerpc(c, (0.84, 0.64, 0.46), rho)
    a = 0.30 + 0.12 * T + 0.14 * canal + 0.12 * ringc + 0.36 * gon + 0.1 * wart + 0.25 * rim + 0.3 * rho
    rgb[:sb, :hw] = c; al[:sb, :hw] = a
    hh[:sb, :hw] = 0.5 * canal + 0.3 * ringc + 0.3 * gon * n2 + 0.3 * wart + 0.3 * n1

    # ---- subumbrella (cols hw..W, rows 0..sb): same angle as the exumbrella, T from the centre to the margin
    n3 = fbm19(sb, hw, 4, 16, 7)
    band = 0.5 + 0.5 * np.sin(T * 2 * math.pi * 14 + 0.6 * n3)
    gon2 = gonads(A, T, 0.07) * 0.8
    manu = sst(0.16, 0.06, T)
    c = lerpc((0.76, 0.82, 0.96), (0.70, 0.78, 0.93), T) * (0.94 + 0.1 * n3 + 0.05 * band)[..., None]
    c = lerpc(c, (0.92, 0.94, 1.0), canal * 0.5)
    c = lerpc(c, (0.90, 0.66, 0.92), gon2 * (0.6 + 0.15 * n2))
    c = lerpc(c, (0.92, 0.70, 0.86), manu * 0.7)
    c = lerpc(c, (0.84, 0.64, 0.46), rho)
    a = 0.26 + 0.06 * band * sst(0.3, 0.6, T) + 0.1 * canal + 0.4 * gon2 + 0.25 * manu + 0.2 * rim + 0.3 * rho
    rgb[:sb, hw:] = c; al[:sb, hw:] = a
    hh[:sb, hw:] = 0.25 * band + 0.6 * gon2 * n2 + 0.3 * canal

    # ---- marginal tentacles (cols 0..hw, rows sb..H): w around the tube, t root 0 .. tip 1
    th_, tw_ = H - sb, hw
    Wt, Tt = grid_(th_, tw_)
    rows = np.arange(th_, dtype=np.float32)[:, None] + np.zeros((1, tw_), np.float32)
    n4 = fbm19(th_, tw_, 64, 4, 13)
    nem = sst(0.6, 0.95, 0.5 + 0.5 * np.sin(rows * 2 * math.pi / 8.0 + 3.0 * n4)) * (1 - 0.7 * Tt) * 0.5
    spine = sst(0.14, 0.02, np.abs(Wt - 0.5))
    c = lerpc((0.93, 0.76, 0.80), (0.97, 0.90, 0.94), Tt)
    c = lerpc(c, (0.84, 0.52, 0.58), spine * 0.3 * (1 - 0.5 * Tt))
    c = lerpc(c, (1.0, 0.96, 0.97), nem * 0.7)
    a = (0.55 - 0.25 * Tt) + 0.15 * nem + 0.08 * spine
    rgb[sb:, :hw] = c; al[sb:, :hw] = a
    hh[sb:, :hw] = 0.3 * nem + 0.1 * spine

    # ---- oral arms (cols hw..W, rows sb..so): c across the ribbon (0 / 1 = frilled edges), t along
    oh = so - sb
    Cc, To = grid_(oh, hw)
    edge = np.abs(2 * Cc - 1)
    n5 = fbm19(oh, hw, 40, 8, 17); n6 = fbm19(oh, hw, 80, 16, 19)
    frill = sst(0.45, 0.95, edge)
    crk = sst(0.55, 0.75, n6) * frill
    wart2 = dots19(oh, hw, 500, 0.8, 2.0, 23) * sst(0.3, 0.8, edge)
    c = lerpc((0.88, 0.84, 0.97), (0.94, 0.64, 0.86), frill * (0.7 + 0.3 * n5))
    c = lerpc(c, (0.98, 0.94, 0.99), crk * 0.5 + wart2 * 0.5)
    c = lerpc(c, (0.86, 0.80, 0.96), sst(0.3, 0.0, To) * 0.5)
    a = 0.24 + 0.36 * frill + 0.1 * crk + 0.12 * wart2 - 0.1 * sst(0.7, 1.0, To)
    rgb[sb:so, hw:] = c; al[sb:so, hw:] = a
    hh[sb:so, hw:] = 0.6 * frill * n5 + 0.5 * crk + 0.6 * wart2
    # unused corner (s 0.6..1, cols hw..W): continue the arm tips' colours (mip bleed stays sensible)
    rgb[so:, hw:] = rgb[so - 1:so, hw:]; al[so:, hw:] = al[so - 1:so, hw:]; hh[so:, hw:] = 0.0
    return rgb, np.clip(al, 0.0, 1.0), hh


def jf_material(rgb, al, hh):
    m = bpy.data.materials.new("jellyfish")
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes["Principled BSDF"]
    H, W = al.shape
    rgba = np.dstack([np.clip(rgb, 0, 1), al])[::-1].astype(np.float32)     # rows s -> Blender v = 1 - s
    img = bpy.data.images.new("jellyfish_tex", W, H, alpha=True)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = img
    nt.links.new(t.outputs["Color"], bs.inputs["Base Color"])
    nt.links.new(t.outputs["Alpha"], bs.inputs["Alpha"])
    tq = nt.nodes.new("ShaderNodeTexImage"); tq.image = img19("jellyfish_nrm", h2n(hh[::-1].copy(), 1.4), True)
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 0.45
    nt.links.new(tq.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bs.inputs["Normal"])
    bs.inputs["Roughness"].default_value = 0.18
    bs.inputs["Metallic"].default_value = 0.0
    try:
        m.surface_render_method = "BLENDED"
    except Exception:
        m.blend_method = "BLEND"
    m.use_backface_culling = False
    return m


def m_jellyfish():
    reset()
    rng = random.Random(1919)
    V, F, U0, U1 = [], [], [], []

    def vtx(p):
        V.append((float(p[0]), float(p[1]), float(p[2]))); return len(V) - 1

    def face(idx, uv0, uv1):
        F.append(tuple(idx)); U0.append([(u, 1.0 - s) for u, s in uv0]); U1.append([(x, 1.0 - y) for x, y in uv1])

    S = JF_SEG

    def ring_pts(prof, i, n, lap_w):
        r, z, fr = prof[i]
        out = []
        for k in range(S):
            a = 2 * math.pi * k / S
            g = jf_lappet(a)
            wob = (0.004 * math.sin(2 * a + 0.7) + 0.003 * math.sin(5 * a + 2.1)) * (r / 0.2)
            rr = r + wob + lap_w * (0.008 * g - 0.004)
            zz = z + lap_w * (-0.012 * g + 0.004)
            out.append(vtx((rr * math.cos(a), rr * math.sin(a), zz)))
        return out

    # ---- bell: exumbrella (apex -> margin), margin strip, subumbrella (margin -> centre)
    po = jf_resample(JF_OUT, 10); pi_ = jf_resample(JF_IN, 8)
    no, ni = len(po), len(pi_)
    lapw = lambda i, n: 1.0 if i == n - 1 else (0.45 if i == n - 2 else (0.12 if i == n - 3 else 0.0))
    apex = vtx((0, 0, po[0][1]))
    O = [None] + [ring_pts(po, i, no, lapw(i, no)) for i in range(1, no)]
    cen = vtx((0, 0, pi_[0][1]))
    I = [None] + [ring_pts(pi_, i, ni, lapw(i, ni)) for i in range(1, ni)]
    uo = lambda k: 0.5 * k / S
    ui = lambda k: 0.5 + 0.5 * k / S
    so_ = lambda i: 0.2 * po[i][2]
    si_ = lambda i: 0.2 * pi_[i][2]
    P_EX = (1.0, 0.0); P_SUB = (0.75, 0.0)
    for k in range(S):
        k1 = (k + 1) % S
        face((apex, O[1][k], O[1][k1]), [(0.5 * (k + 0.5) / S, 0.0), (uo(k), so_(1)), (uo(k + 1), so_(1))], [P_EX] * 3)
        for i in range(1, no - 1):
            face((O[i][k], O[i + 1][k], O[i + 1][k1], O[i][k1]),
                 [(uo(k), so_(i)), (uo(k), so_(i + 1)), (uo(k + 1), so_(i + 1)), (uo(k + 1), so_(i))], [P_EX] * 4)
        # margin: outer rim ring -> inner rim ring
        face((O[no - 1][k], I[ni - 1][k], I[ni - 1][k1], O[no - 1][k1]),
             [(uo(k), 0.2), (uo(k), 0.197), (uo(k + 1), 0.197), (uo(k + 1), 0.2)], [P_SUB] * 4)
        for j in range(1, ni - 1):
            face((I[j][k], I[j][k1], I[j + 1][k1], I[j + 1][k]),
                 [(ui(k), si_(j)), (ui(k + 1), si_(j)), (ui(k + 1), si_(j + 1)), (ui(k), si_(j + 1))], [P_SUB] * 4)
        face((cen, I[1][k1], I[1][k]), [(0.5 + 0.5 * (k + 0.5) / S, 0.0), (ui(k + 1), si_(1)), (ui(k), si_(1))], [P_SUB] * 3)

    # ---- marginal tentacles: from the clefts between the lappets, 3-sided tubes, closed tips
    frames_ = NA["frames"]
    NT, NR, SIDES = 10, 19, 3
    for t_i in range(NT):
        a0 = 2 * math.pi * (t_i + 0.5) / JF_LAP + rng.uniform(-0.04, 0.04)
        ca, sa = math.cos(a0), math.sin(a0)
        Lt = 1.2 * rng.uniform(0.86, 1.1)
        ph1, ph2, ph = rng.random(), rng.random(), rng.random()
        amp = rng.uniform(0.035, 0.06)
        pts = []
        for i in range(NR):
            t = i / (NR - 1)
            rho = 0.191 + 0.045 * math.sin(min(t * 3.0, 1.0) * math.pi / 2) - 0.07 * t
            lat = amp * t ** 0.7 * math.sin(2 * math.pi * (1.2 * t + ph1))
            rad_w = 0.03 * t * math.sin(2 * math.pi * (0.8 * t + ph2))
            z = -0.045 - Lt * t * (0.985 - 0.04 * t)
            rr = rho + rad_w
            p = Vector((rr * ca - lat * sa, rr * sa + lat * ca, z))
            p.x += 0.035 * t * t     # all strands trail a little the same way (drift)
            pts.append(p)
        Tn, Nn, Bn = frames_(pts)
        cum = [0.0]
        for i in range(1, NR):
            cum.append(cum[-1] + (pts[i] - pts[i - 1]).length)
        rings = []
        for i in range(NR - 1):
            t = cum[i] / cum[-1]
            r = 0.001 + 0.0029 * (1 - t) ** 0.8
            rings.append([vtx(pts[i] + (Nn[i] * math.cos(2 * math.pi * j / SIDES) + Bn[i] * math.sin(2 * math.pi * j / SIDES)) * r)
                          for j in range(SIDES)])
        tip = vtx(pts[-1])
        sv = lambda i: 0.2 + 0.8 * cum[i] / cum[-1]
        uu = lambda j: 0.5 * j / SIDES
        P_T = (0.0, ph)
        for i in range(NR - 2):
            for j in range(SIDES):
                j1 = (j + 1) % SIDES
                face((rings[i][j], rings[i][j1], rings[i + 1][j1], rings[i + 1][j]),
                     [(uu(j), sv(i)), (uu(j + 1), sv(i)), (uu(j + 1), sv(i + 1)), (uu(j), sv(i + 1))], [P_T] * 4)
        for j in range(SIDES):
            j1 = (j + 1) % SIDES
            face((rings[NR - 2][j], rings[NR - 2][j1], tip),
                 [(uu(j), sv(NR - 2)), (uu(j + 1), sv(NR - 2)), (uu(j + 0.5), 1.0)], [P_T] * 3)

    # ---- oral arms: 4 folded, frilled ribbons from the centre of the subumbrella, ~0.5 m
    NA_R, ACR = 17, (-1.0, -0.5, 0.0, 0.5, 1.0)
    for a_i in range(4):
        b0 = 2 * math.pi * (a_i / 4 + 1 / 8) + rng.uniform(-0.1, 0.1)
        La = 0.5 * rng.uniform(0.9, 1.08)
        ph = rng.random(); fph = rng.random() * 6.28; twist = rng.uniform(0.8, 1.5) * rng.choice((-1, 1))
        rowsv = []
        for i in range(NA_R):
            t = i / (NA_R - 1)
            b = b0 + 0.35 * t * twist
            rho = 0.012 + 0.05 * math.sin(math.pi * min(t * 1.3, 1.0)) - 0.02 * t
            z = 0.045 - La * t
            sp = Vector((rho * math.cos(b), rho * math.sin(b), z))
            sp.x += 0.02 * t * t
            Rv = Vector((math.cos(b), math.sin(b), 0)); Tv = Vector((-math.sin(b), math.cos(b), 0))
            th = 1.4 * t * twist         # the ribbon turns about its spine as it hangs
            ax = Tv * math.cos(th) + Rv * math.sin(th); fo = Rv * math.cos(th) - Tv * math.sin(th)
            w = (0.010 + 0.026 * math.sin(math.pi * (0.15 + 0.85 * t))) * (1 - 0.6 * t ** 4)
            if i == 0:
                w *= 0.5
            row = []
            for cc in ACR:
                fr = 0.011 * abs(cc) ** 1.5 * math.sin(2 * math.pi * 7.0 * t + fph + 2.2 * cc) * min(1.0, t * 5)
                p = sp + ax * (cc * w) + fo * (abs(cc) * w * 0.55 + fr) + Vector((0, 0, 0.006 * abs(cc) * math.sin(fph + t * 30)))
                row.append(vtx(p))
            rowsv.append(row)
        sv = lambda i: 0.2 + 0.4 * i / (NA_R - 1)
        ua = lambda c_: 0.5 + 0.5 * (c_ + 1) / 2
        P_A = (0.5, ph)
        for i in range(NA_R - 1):
            for c_i in range(len(ACR) - 1):
                c0, c1 = ACR[c_i], ACR[c_i + 1]
                face((rowsv[i][c_i], rowsv[i + 1][c_i], rowsv[i + 1][c_i + 1], rowsv[i][c_i + 1]),
                     [(ua(c0), sv(i)), (ua(c0), sv(i + 1)), (ua(c1), sv(i + 1)), (ua(c1), sv(i))], [P_A] * 4)

    rgb, al, hh = jf_tex()
    m = jf_material(rgb, al, hh)
    o = mk19(V, F, U0, m, name="jellyfish")
    uv2 = o.data.uv_layers.new(name="UV2")
    uv2.data.foreach_set("uv", [c for f in U1 for uv in f for c in uv])
    o.data.uv_layers.active_index = 0
    try:
        o.data.uv_layers[0].active_render = True
    except Exception:
        pass
    print("TRIS jellyfish", tris_scene([o]))
    export19("jellyfish", [o], png=True)


# ====================================================================== placeholders
def ph_coral_table():
    reset()
    m = FLAT("ct", (0.55, 0.5, 0.32))
    cyl(0.08, 0.32, (0, 0, 0.16), m=m, verts=10)
    cyl(0.7, 0.06, (0, 0, 0.35), m=m, verts=24)
    ph_join("coral_table"); export19("coral_table")


def ph_coral_staghorn():
    reset(); rnd = random.Random(1)
    m = FLAT("cs", (0.75, 0.6, 0.45))
    for k in range(9):
        a = k / 9 * 6.28; r = rnd.uniform(0.1, 0.45)
        cyl(0.03, 0.6, (math.cos(a) * r, math.sin(a) * r, 0.3), (math.cos(a) * 0.4, math.sin(a) * 0.4, 0), m=m, verts=6, r2=0.015)
    ph_join("coral_staghorn"); export19("coral_staghorn")


def ph_coral_soft():
    reset()
    m = FLAT("cso", (0.85, 0.7, 0.8))
    for k in range(6):
        a = k / 6 * 6.28
        sphere(0.09, (math.cos(a) * 0.15, math.sin(a) * 0.15, 0.2), (0.8, 0.8, 2.2), m=m, seg=8, ring=6)
    ph_join("coral_soft"); export19("coral_soft")


def ph_sponge_tube():
    reset()
    m = FLAT("st", (0.5, 0.25, 0.55))
    for k, (x, y, h) in enumerate(((0, 0, 0.8), (0.12, 0.05, 0.6), (-0.1, 0.08, 0.5), (0.03, -0.12, 0.65))):
        cyl(0.06, h, (x, y, h / 2), m=m, verts=10)
    ph_join("sponge_tube"); export19("sponge_tube")


def ph_sponge_barrel():
    reset()
    m = FLAT("sb", (0.55, 0.35, 0.3))
    cyl(0.3, 0.9, (0, 0, 0.45), m=m, verts=16, r2=0.38)
    ph_join("sponge_barrel"); export19("sponge_barrel")


def ph_anemone():
    reset()
    m = FLAT("an", (0.4, 0.38, 0.33)); t = FLAT("ant", (0.6, 0.85, 0.5))
    sphere(0.2, (0, 0, 0.05), (1, 1, 0.5), m=m, seg=10, ring=6)
    for k in range(20):
        a = k / 20 * 6.28
        cyl(0.012, 0.25, (math.cos(a) * 0.08, math.sin(a) * 0.08, 0.27), m=t, verts=4, r2=0.004)
    ph_join("anemone"); export19("anemone")


def ph_seagrass():
    reset(); rnd = random.Random(3)
    m = FLAT("sg", (0.3, 0.5, 0.2)); m.use_backface_culling = False
    vs, fs = [], []
    for k in range(25):
        x, y = rnd.uniform(-0.15, 0.15), rnd.uniform(-0.15, 0.15)
        b = len(vs)
        vs += [(x - 0.006, y, 0), (x + 0.006, y, 0), (x, y + 0.02, rnd.uniform(0.4, 0.6))]
        fs.append((b, b + 1, b + 2))
    mesh_from(vs, fs, m, "seagrass")
    ph_join("seagrass"); export19("seagrass")


def ph_rock_reef():
    reset()
    m = FLAT("rr", (0.5, 0.46, 0.4))
    sphere(0.75, (0, 0, 0.2), (1, 0.8, 0.6), m=m, ico=2)
    ph_join("rock_reef"); export19("rock_reef")


def ph_urchin():
    reset()
    m = FLAT("ur", (0.05, 0.04, 0.06))
    sphere(0.05, (0, 0, 0.05), m=m, seg=10, ring=6)
    for k in range(16):
        a = k / 16 * 6.28
        cyl(0.004, 0.2, (math.cos(a) * 0.06, math.sin(a) * 0.06, 0.08), (0.9, 0, a + 1.57), m=m, verts=3, r2=0.0)
    ph_join("urchin"); export19("urchin")


def ph_clam_giant():
    reset()
    m = FLAT("cg", (0.75, 0.72, 0.62)); mm = FLAT("cgm", (0.15, 0.5, 0.55))
    a = sphere(0.4, (0, 0, 0.12), (1, 0.6, 0.3), m=m, seg=16, ring=8)
    b = sphere(0.36, (0, 0, 0.2), (1, 0.55, 0.12), m=mm, seg=12, ring=6)
    bot = join([a, b], "shell_bottom")
    top = sphere(0.4, (0, 0, 0.26), (1, 0.6, 0.22), m=m, seg=16, ring=8)
    top.name = "shell_top"
    set_origin(top, (0, -0.24, 0.24)); top.location = (0, -0.24, 0.24)
    export19("clam_giant", [bot, top])


def ph_fish(name, L, H, W, c):
    reset()
    m = FLAT(name + "_m", c)
    sphere(L / 2, (0, 0, 0), (W / L, 1, H / L), m=m, seg=12, ring=8)
    box((0.005, L * 0.25, H * 0.8), (0, -L * 0.55, 0), m=m, bevel=0)
    ph_join(name); export19(name)


def ph_lionfish(): ph_fish("lionfish", 0.35, 0.12, 0.06, (0.8, 0.3, 0.25))
def ph_parrotfish(): ph_fish("parrotfish", 0.6, 0.2, 0.11, (0.2, 0.6, 0.55))
def ph_butterflyfish(): ph_fish("butterflyfish", 0.18, 0.13, 0.03, (0.95, 0.85, 0.3))
def ph_damselfish(): ph_fish("damselfish", 0.1, 0.045, 0.02, (0.2, 0.4, 0.85))


def ph_jellyfish():
    reset()
    m = FLAT("jf", (0.7, 0.75, 0.9))
    sphere(0.2, (0, 0, 0), (1, 1, 0.6), m=m, seg=16, ring=8)
    for k in range(10):
        a = k / 10 * 6.28
        cyl(0.004, 1.2, (math.cos(a) * 0.15, math.sin(a) * 0.15, -0.6), m=m, verts=4)
    ph_join("jellyfish"); export19("jellyfish")


def ph_spyglass():
    reset()
    br = FLAT("brass", (0.75, 0.6, 0.3), 0.35, 1.0); le = FLAT("leather", (0.35, 0.22, 0.12))
    cyl(0.024, 0.24, (0, 0.11, 0), (math.pi / 2, 0, 0), m=le, verts=12)
    cyl(0.02, 0.12, (0, -0.06, 0), (math.pi / 2, 0, 0), m=br, verts=12)
    ph_join("spyglass"); export19("spyglass")



# name -> builder: the refined builder when it exists, else the placeholder
REG = {}
for _n in ("coral_table", "coral_staghorn", "coral_soft", "sponge_tube", "sponge_barrel", "anemone", "seagrass", "rock_reef",
           "urchin", "clam_giant", "lionfish", "parrotfish", "butterflyfish", "damselfish", "jellyfish", "spyglass"):
    REG[_n] = globals().get("m_" + _n) or globals()["ph_" + _n]


def _runner(n, f):
    def run():
        if wanted(n):
            f()
    run.__name__ = "build_" + n
    return run


BUILDERS = [_runner(n, f) for n, f in REG.items()]
