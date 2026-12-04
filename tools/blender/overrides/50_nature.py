import sys, runpy, math, random
L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
globals().update({k: v for k, v in L.items() if not k.startswith("__")})
# Nature group, detailed pass: mangroves, sapling, driftlog, corals, kelp, ore / obsidian
# rocks, hanging vine, starfish, shell, oysters, sea cucumber, anemones, palm polish.
# Every builder exports the same .glb names, origin, up axis (+Z) and footprint as the
# base builders. Surfaces use textures painted in numpy (tileable, real UVs) or baked
# from a high-res sculpt onto a low-poly cage (rocks, brain coral).
import os
import bpy
from mathutils import Vector, Matrix, noise as mnoise
import numpy as np

# ============================================================== texture painting (numpy)

def tn(H, W, cy, cx, seed):
    """Tileable value noise with a cy x cx lattice."""
    rng = np.random.default_rng(seed)
    cy = max(1, int(cy)); cx = max(1, int(cx))
    g = rng.random((cy, cx)).astype(np.float32)
    ys = np.arange(H) / H * cy; xs = np.arange(W) / W * cx
    yi = ys.astype(int); yf = ys - yi; xi = xs.astype(int); xf = xs - xi
    yf = yf * yf * (3 - 2 * yf); xf = xf * xf * (3 - 2 * xf)
    y0 = yi % cy; y1 = (yi + 1) % cy; x0 = xi % cx; x1 = (xi + 1) % cx
    a = g[y0][:, x0]; b = g[y0][:, x1]; c = g[y1][:, x0]; d = g[y1][:, x1]
    top = a + (b - a) * xf[None, :]; bot = c + (d - c) * xf[None, :]
    return top + (bot - top) * yf[:, None]

def fbm(H, W, cy, cx, seed, octaves=4, gain=0.5):
    acc = np.zeros((H, W), np.float32); amp = 1.0; tot = 0.0
    for o in range(octaves):
        acc += tn(H, W, cy * 2 ** o, cx * 2 ** o, seed + 31 * o) * amp
        tot += amp; amp *= gain
    return acc / tot

def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)

def lerp3(a, b, t):
    t = np.asarray(t, np.float32)[..., None]
    return np.asarray(a, np.float32) * (1 - t) + np.asarray(b, np.float32) * t

def blur(h, k=1):
    for _ in range(k):
        h = (h + np.roll(h, 1, 0) + np.roll(h, -1, 0) + np.roll(h, 1, 1) + np.roll(h, -1, 1)) / 5.0
    return h

def stamp_dots(H, W, n, rmin, rmax, seed, sx=1.0, sy=1.0, ymask=None):
    """Tileable soft dots (returns height 0..1 and coverage mask). sx/sy stretch in px."""
    rng = np.random.default_rng(seed)
    out = np.zeros((H, W), np.float32)
    for _ in range(n):
        cy, cx = rng.random() * H, rng.random() * W
        if ymask is not None and rng.random() > ymask(cy / H):
            continue
        r = rng.uniform(rmin, rmax)
        ry, rx = r * sy, r * sx
        y0, y1 = int(cy - ry) - 1, int(cy + ry) + 2
        x0, x1 = int(cx - rx) - 1, int(cx + rx) + 2
        yy, xx = np.mgrid[y0:y1, x0:x1]
        d = np.sqrt(((yy - cy) / ry) ** 2 + ((xx - cx) / rx) ** 2)
        v = np.clip(1 - d, 0, 1) ** 0.6
        out[yy % H, xx % W] = np.maximum(out[yy % H, xx % W], v)
    return out

def h2n(h, strength):
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    n = np.dstack([-gx, -gy, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return n * 0.5 + 0.5

def img_from(name, arr, noncolor=False):
    arr = np.asarray(arr, np.float32)
    if arr.ndim == 2:
        arr = np.repeat(arr[..., None], 3, 2)
    H, W, ch = arr.shape
    rgba = np.ones((H, W, 4), np.float32)
    rgba[..., :ch] = arr
    img = bpy.data.images.new(name, W, H, alpha=(ch == 4))
    if noncolor:
        img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(np.clip(rgba, 0, 1).ravel())
    img.pack()
    return img

def pmat(name, rgb, rough=0.8, metal=0.0, height=None, nstr=4.0, alpha=None, double=False,
         emit=None, emit_k=1.0, mr=None, nrm=None):
    """Material from painted numpy maps. rgb (H,W,3) sRGB values; alpha -> glTF MASK;
    height -> tangent normal map; mr (H,W,2) roughness/metallic map; emit colour/map."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    arr = rgb if alpha is None else np.dstack([rgb, alpha])
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = img_from(name + "_tex", arr)
    nt.links.new(t.outputs["Color"], bs.inputs["Base Color"])
    if alpha is not None:
        r = nt.nodes.new("ShaderNodeMath"); r.operation = "ROUND"
        nt.links.new(t.outputs["Alpha"], r.inputs[0]); nt.links.new(r.outputs[0], bs.inputs["Alpha"])
    if height is not None or nrm is not None:
        nmap = nrm if nrm is not None else h2n(height, nstr)
        tq = nt.nodes.new("ShaderNodeTexImage"); tq.image = img_from(name + "_nrm", nmap, True)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(tq.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bs.inputs["Normal"])
    if mr is not None:
        z = np.zeros(mr.shape[:2], np.float32)
        tm = nt.nodes.new("ShaderNodeTexImage"); tm.image = img_from(name + "_mr", np.dstack([z, mr[..., 0], mr[..., 1]]), True)
        sp = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tm.outputs["Color"], sp.inputs["Color"])
        nt.links.new(sp.outputs["Green"], bs.inputs["Roughness"]); nt.links.new(sp.outputs["Blue"], bs.inputs["Metallic"])
    if emit is not None:
        if isinstance(emit, np.ndarray):
            te = nt.nodes.new("ShaderNodeTexImage"); te.image = img_from(name + "_emit", emit)
            nt.links.new(te.outputs["Color"], bs.inputs["Emission Color"])
        else:
            bs.inputs["Emission Color"].default_value = (*emit, 1)
        bs.inputs["Emission Strength"].default_value = emit_k
    m.use_backface_culling = not double
    return m

# ============================================================== geometry helpers

def mk(verts, faces, uvs, m, name="m", smooth=True):
    """Mesh with explicit per-face-corner UVs (uvs aligned with faces)."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    uvl = me.uv_layers.new(name="UVMap")
    flat = [c for f in uvs for uv in f for c in uv]
    uvl.data.foreach_set("uv", flat)
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    if m is not None:
        me.materials.append(m)
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    me.update()
    return o

def frames(pts):
    """Parallel-transport frames (T, N, B) along a polyline."""
    n = len(pts); T = []
    for i in range(n):
        if i == 0: d = pts[1] - pts[0]
        elif i == n - 1: d = pts[-1] - pts[-2]
        else: d = (pts[i + 1] - pts[i]).normalized() + (pts[i] - pts[i - 1]).normalized()
        T.append(d.normalized())
    up = Vector((0, 0, 1)) if abs(T[0].z) < 0.9 else Vector((1, 0, 0))
    N = [T[0].cross(up).normalized()]
    for i in range(1, n):
        q = T[i - 1].rotation_difference(T[i])
        N.append((q @ N[-1]).normalized())
    B = [T[i].cross(N[i]) for i in range(n)]
    return T, N, B

def tube(pts, rad, m, verts=8, name="tube", u_rep=1.0, v_scale=1.0, vz=None, cap=True,
         rnoise=0.0, nfreq=4.0, seed=0, v0=0.0, flat=1.0, u0=0.0, v_fit=False):
    """Swept tube with real UVs: u around (u_rep repeats), v along length (or v = z*vz[0]+vz[1]).
    rad: callable t->r or list. cap: rounded end cap at the last ring. flat squashes along B."""
    pts = [Vector(p) for p in pts]
    n = len(pts)
    if isinstance(rad, (int, float)):
        rad = (lambda r0: (lambda t: r0))(rad)
    T, N, B = frames(pts)
    cum = [0.0]
    for i in range(1, n):
        cum.append(cum[-1] + (pts[i] - pts[i - 1]).length)
    Lt = max(cum[-1], 1e-6)
    if v_fit:   # v runs 0..~0.97 over the whole tube incl. the cap (gradient textures)
        r_end = rad(1.0)
        v_scale = 0.97 / (Lt + r_end * 0.6); v0 = 0.0
    vs, vuv = [], []
    so = Vector((seed * 7.31, seed * 3.17, seed * 1.93))
    for i in range(n):
        t = cum[i] / Lt
        r = rad(t) if callable(rad) else rad[i]
        for k in range(verts + 1):
            a = 2 * math.pi * k / verts
            off = N[i] * math.cos(a) + B[i] * math.sin(a) * flat
            rr = r
            if rnoise:
                rr *= 1 + rnoise * mnoise.noise((pts[i] + off * r) * nfreq + so)
            p = pts[i] + off * rr
            vs.append(p)
            v = (p.z * vz[0] + vz[1]) if vz else v0 + cum[i] * v_scale
            vuv.append((u0 + k / verts * u_rep, v))
    fs = []
    for i in range(n - 1):
        for k in range(verts):
            a = i * (verts + 1) + k
            fs.append((a, a + 1, a + verts + 2, a + verts + 1))
    if cap:
        r = rad(1.0) if callable(rad) else rad[-1]
        c = pts[-1] + T[-1] * r * 0.6
        vs.append(c)
        vuv.append((0.5 * u_rep, (c.z * vz[0] + vz[1]) if vz else v0 + (cum[-1] + r * 0.6) * v_scale))
        ci = len(vs) - 1; base = (n - 1) * (verts + 1)
        for k in range(verts):
            fs.append((base + k, base + k + 1, ci))
    uvs = [[vuv[i] for i in f] for f in fs]
    return mk(vs, fs, uvs, m, name, True)

def bezier(p0, p1, p2, p3, n):
    p0, p1, p2, p3 = map(Vector, (p0, p1, p2, p3))
    out = []
    for i in range(n):
        t = i / (n - 1); s = 1 - t
        out.append(p0 * s ** 3 + p1 * 3 * s * s * t + p2 * 3 * s * t * t + p3 * t ** 3)
    return out

def bark_uv(r, tile=0.4):
    """u repeats and v scale so one texture tile covers ~tile metres around and along."""
    circ = 2 * math.pi * r
    u_rep = max(1, round(circ / tile))
    return u_rep, u_rep / circ

def card(center, nrm, up, w, h, uvrect, m, bend=0.0, flipu=False, name="card"):
    """Leaf card: quad (2x2 grid, slightly cupped) centred on `center`, facing nrm."""
    nrm = Vector(nrm).normalized()
    up = (Vector(up) - nrm * Vector(up).dot(nrm)).normalized()
    side = up.cross(nrm)
    u0, v0, u1, v1 = uvrect
    if flipu: u0, u1 = u1, u0
    vs, vuv = [], []
    for j in range(2):
        for i in range(3):
            x = (i / 2 - 0.5); y = (j - 0.5)
            p = Vector(center) + side * x * w + up * y * h + nrm * (-(x * x) * bend * w - (y + 0.5) * bend * 0.5 * h)
            vs.append(p); vuv.append((u0 + (u1 - u0) * i / 2, v0 + (v1 - v0) * j))
    fs = []
    for i in range(2):
        fs.append((i, i + 1, i + 4, i + 3))
    return mk(vs, fs, [[vuv[i] for i in f] for f in fs], m, name, True)

def set_card_normals(o, mat_names, center_fn, blend=0.75):
    """Volumetric foliage shading: bend normals of faces using the given materials
    toward the direction from center_fn(p) (a crown/clump centre) to the vertex."""
    me = o.data
    idx = {i for i, s in enumerate(me.materials) if s and any(s.name.startswith(n) for n in mat_names)}
    cn = [Vector(c.vector) for c in me.corner_normals]
    for p in me.polygons:
        if p.material_index not in idx:
            continue
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            d = (co - Vector(center_fn(co))).normalized()
            n0 = cn[li]
            if n0.dot(d) < 0:
                n0 = -n0
            cn[li] = (n0 * (1 - blend) + d * blend).normalized()
    me.normals_split_custom_set(cn)

def orient_check(tag=""):
    """Warn about single-sided parts whose faces point mostly inward (inside-out)."""
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or not o.data.polygons:
            continue
        mats = o.data.materials
        if mats and all(m is not None and not m.use_backface_culling for m in mats):
            continue
        me = o.data
        n = len(me.polygons)
        nr = np.zeros(n * 3); ce = np.zeros(n * 3); ar = np.zeros(n)
        me.polygons.foreach_get("normal", nr); me.polygons.foreach_get("center", ce); me.polygons.foreach_get("area", ar)
        nr = nr.reshape(-1, 3); ce = ce.reshape(-1, 3)
        c = (ce * ar[:, None]).sum(0) / max(ar.sum(), 1e-9)
        out = ((nr * (ce - c)).sum(1) > 0)
        frac = (ar * out).sum() / max(ar.sum(), 1e-9)
        if frac < 0.5:
            if os.environ.get("NATURE_CHECK"):
                print("ORIENT-WARN %s %s outward=%.2f" % (tag, o.name, frac))

def join_all(name, origin=None):
    orient_check(name)
    return everything_joined(name, origin)

def scene_stats(tag=""):
    tris = 0
    mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
    for o in bpy.context.scene.objects:
        if o.type != "MESH":
            continue
        for p in o.data.polygons:
            tris += len(p.vertices) - 2
        for v in o.data.vertices:
            w = o.matrix_world @ v.co
            mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
    print("STATS %-14s tris=%d min=(%.2f %.2f %.2f) max=(%.2f %.2f %.2f)" % (tag, tris, *mn, *mx))

def export2(name, png=False):
    """export() but PNG textures when the model uses alpha-masked materials."""
    scene_stats(name)
    path = os.path.join(OUT, name + ".glb")
    bpy.ops.object.select_all(action="DESELECT")
    for o in bpy.context.scene.objects:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True, export_image_format="AUTO" if png else "JPEG", export_jpeg_quality=90)
    print("exported", path)

# ============================================================== leaf atlas painting

def _leaf_px(rgba, hmap, base, ang, length, width, col, rng, tipshape=0.85, fold=0.18):
    """Rasterise one leaf (ellipse with acute tip, midrib, fold shading) into rgba/hmap."""
    H, W = rgba.shape[:2]
    d = np.array([math.cos(ang), math.sin(ang)]); pp = np.array([-d[1], d[0]])
    tip = np.array(base) + d * length
    pts = [np.array(base), tip, np.array(base) + pp * width, np.array(base) - pp * width, tip + pp * width, tip - pp * width]
    x0 = int(max(0, min(p[0] for p in pts) - 2)); x1 = int(min(W, max(p[0] for p in pts) + 2))
    y0 = int(max(0, min(p[1] for p in pts) - 2)); y1 = int(min(H, max(p[1] for p in pts) + 2))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    rx = xx - base[0]; ry = yy - base[1]
    s = (rx * d[0] + ry * d[1]) / length
    q = (rx * pp[0] + ry * pp[1]) / width
    sc = np.clip(s, 0, 1)
    half = np.sin(math.pi * sc ** tipshape) ** 0.8 * (1 - 0.15 * sc)
    inside = (s >= 0) & (s <= 1) & (np.abs(q) <= half)
    if not inside.any():
        return
    aq = np.abs(q) / np.maximum(half, 1e-3)
    shade = 1.0 - fold * (q > 0) - 0.12 * aq ** 3
    vein2 = 0.5 + 0.5 * np.sin((s * 11.0 - aq * 2.2) * 2 * math.pi)
    shade = shade * (1 - 0.06 * vein2 * (aq > 0.08))
    mid = np.exp(-(q / 0.05) ** 2) * (s < 0.95)
    c = np.asarray(col, np.float32)[None, None, :] * shade[..., None]
    c = c * (1 - mid[..., None] * 0.3) + np.array([0.75, 0.78, 0.45], np.float32) * c.max(-1, keepdims=True) * mid[..., None] * 0.3 * 1.3
    gloss = np.exp(-((q + 0.45) / 0.22) ** 2) * np.sin(math.pi * sc) * 0.07
    c = c + gloss[..., None]
    sub = rgba[y0:y1, x0:x1]
    sub[inside, :3] = c[inside]
    sub[inside, 3] = 1.0
    hs = hmap[y0:y1, x0:x1]
    hs[inside] = (0.6 + 0.4 * aq - 0.3 * mid)[inside] * (0.85 + 0.15 * np.sin(math.pi * sc))[inside]

def _line_px(rgba, hmap, p0, p1, w0, w1, col):
    H, W = rgba.shape[:2]
    p0 = np.array(p0, np.float32); p1 = np.array(p1, np.float32)
    x0 = int(max(0, min(p0[0], p1[0]) - w0 - 2)); x1 = int(min(W, max(p0[0], p1[0]) + w0 + 2))
    y0 = int(max(0, min(p0[1], p1[1]) - w0 - 2)); y1 = int(min(H, max(p0[1], p1[1]) + w0 + 2))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d = p1 - p0; L2 = max(float(d @ d), 1e-6)
    t = np.clip(((xx - p0[0]) * d[0] + (yy - p0[1]) * d[1]) / L2, 0, 1)
    dist = np.sqrt((xx - p0[0] - t * d[0]) ** 2 + (yy - p0[1] - t * d[1]) ** 2)
    w = w0 + (w1 - w0) * t
    inside = dist <= w
    sh = 1 - 0.35 * (dist / np.maximum(w, 1e-3))
    sub = rgba[y0:y1, x0:x1]
    sub[inside, :3] = (np.asarray(col)[None, None, :] * sh[..., None])[inside]
    sub[inside, 3] = 1.0
    hmap[y0:y1, x0:x1][inside] = 0.8

def leaf_atlas(S, seed, palette, twig_col=(0.32, 0.24, 0.17), leaf_len=(0.17, 0.24), leaf_w=0.36,
               rosettes=7, per=(5, 8), fold=0.18):
    """2x2 atlas of twig clusters with rosettes of elliptic leaves (mangrove-like).
    Each quadrant: twig enters at the bottom centre and branches upward."""
    rng = random.Random(seed)
    rgba = np.zeros((S, S, 4), np.float32)
    hmap = np.full((S, S), 0.5, np.float32)
    Q = S // 2
    for qy in range(2):
        for qx in range(2):
            ox, oy = qx * Q, qy * Q
            # twig skeleton
            base = (ox + Q * 0.5, oy + 2)
            tips = []
            main_top = (ox + Q * rng.uniform(0.42, 0.58), oy + Q * rng.uniform(0.55, 0.68))
            _line_px(rgba, hmap, base, main_top, Q * 0.012, Q * 0.006, twig_col)
            tips.append(main_top)
            for k in range(rosettes - 1):
                t = rng.uniform(0.25, 0.85)
                sp = (base[0] + (main_top[0] - base[0]) * t, base[1] + (main_top[1] - base[1]) * t)
                side = -1 if k % 2 == 0 else 1
                a = math.pi / 2 + side * rng.uniform(0.45, 1.05)
                ln = Q * rng.uniform(0.16, 0.3)
                tp = (sp[0] + math.cos(a) * ln, sp[1] + math.sin(a) * ln)
                tp = (min(max(tp[0], ox + Q * 0.2), ox + Q * 0.8), min(max(tp[1], oy + Q * 0.15), oy + Q * 0.8))
                _line_px(rgba, hmap, sp, tp, Q * 0.008, Q * 0.004, twig_col)
                tips.append(tp)
            # rosettes of leaves at twig tips, back to front
            for tp in tips:
                nl = rng.randint(*per)
                a0 = rng.uniform(0, 2 * math.pi)
                for j in range(nl):
                    a = a0 + j / nl * 2 * math.pi + rng.uniform(-0.25, 0.25)
                    # leaves of a rosette point mostly up / outward
                    a = math.pi / 2 + (a - math.pi / 2) * 0.8
                    ln = Q * rng.uniform(*leaf_len)
                    wd = ln * leaf_w * rng.uniform(0.85, 1.1)
                    bx = tp[0] + math.cos(a) * Q * 0.012; by = tp[1] + math.sin(a) * Q * 0.012
                    # keep the leaf inside the quadrant
                    ex = bx + math.cos(a) * ln; ey = by + math.sin(a) * ln
                    if not (ox + 4 < ex < ox + Q - 4 and oy + 4 < ey < oy + Q - 4):
                        ln *= 0.6
                        ex = bx + math.cos(a) * ln; ey = by + math.sin(a) * ln
                        if not (ox + 4 < ex < ox + Q - 4 and oy + 4 < ey < oy + Q - 4):
                            continue
                    col = palette[rng.randrange(len(palette))]
                    v = rng.uniform(0.85, 1.12)
                    col = tuple(min(1, c * v) for c in col)
                    _leaf_px(rgba, hmap, (bx, by), a, ln, wd, col, rng, fold=fold)
    return rgba, hmap

# ============================================================== bark textures

def tex_bark2(W, H, seed, base=(0.40, 0.34, 0.28), fiss=0.35, lichen=0.25, lent=1.0, wet=None):
    """Tileable-in-u bark: longitudinal fissures, lenticels, lichen; optional wet band (v by z)."""
    n1 = fbm(H, W, 6, 3, seed)
    f = fbm(H, W, 3, 22, seed + 5, 3)
    fis = sstep(0.36, 0.30, f) * fiss
    rough = fbm(H, W, 24, 12, seed + 9, 3)
    lic = sstep(0.62, 0.7, fbm(H, W, 6, 4, seed + 13, 4)) * lichen
    len_ = stamp_dots(H, W, int(260 * lent * W * H / 512 / 512) + 1, 1.5, 3.0, seed + 21, sx=2.2, sy=0.9)
    v = 0.86 + 0.22 * (n1 - 0.5) + 0.12 * (rough - 0.5)
    col = np.dstack([v * base[0], v * base[1], v * base[2]])
    col = lerp3(col, (0.13, 0.10, 0.08), fis)
    col = lerp3(col, (0.62, 0.62, 0.55), lic * (0.6 + 0.4 * rough))
    col = lerp3(col, col * 1.25 + 0.04, len_ * 0.7)
    h = 0.55 + 0.2 * (rough - 0.5) - 0.45 * fis + 0.15 * len_ + 0.05 * lic
    if wet is not None:
        wet(col, h)
    return col, h

# ============================================================== MANGROVE

def _mangrove_wet(z0, z1):
    """Returns a painter for the root-bark texture whose v maps z in [z0, z1]:
    mud + algae below the tide line, barnacles in the splash band, dry bark above."""
    def paint(col, h):
        H, W = h.shape
        z = z0 + (np.arange(H) / H)[:, None] * (z1 - z0) + np.zeros((1, W))
        n = fbm(H, W, 12, 3, 77)
        tide = 0.32 + 0.08 * (n - 0.5)
        wetk = sstep(tide + 0.12, tide - 0.05, z)
        mud = sstep(0.0, -0.25, z)
        bar = stamp_dots(H, W, 700, 2.5, 4.5, 91, sx=1.0, sy=0.28,
                         ymask=lambda t: float(np.exp(-((z0 + t * (z1 - z0) - 0.18) / 0.16) ** 2)))
        col[:] = lerp3(col, col * np.array([0.45, 0.48, 0.38]) + np.array([0.02, 0.05, 0.01]), wetk)
        col[:] = lerp3(col, (0.20, 0.17, 0.12), mud * (0.7 + 0.3 * n))
        col[:] = lerp3(col, (0.70, 0.68, 0.62), sstep(0.15, 0.5, bar))
        salt = np.exp(-((z - tide - 0.13) / 0.03) ** 2) * 0.35
        col[:] = lerp3(col, (0.62, 0.6, 0.55), salt)
        h[:] = h * (1 - wetk * 0.5) + bar * 0.9
    return paint

def fit_xyz(o, target_min, target_max, zpos_only=True, lim=0.2):
    """Scale geometry about the origin so the bounding box size matches the base model's
    (x, y and the z>0 part), clamped to +-lim. Keeps origin and up axis."""
    vs = o.data.vertices
    co = np.zeros(len(vs) * 3, np.float32); vs.foreach_get("co", co); co = co.reshape(-1, 3)
    mn = co.min(0); mx = co.max(0)
    f = np.ones(3, np.float32)
    for ax in (0, 1):
        f[ax] = np.clip((target_max[ax] - target_min[ax]) / max(mx[ax] - mn[ax], 1e-6), 1 - lim, 1 + lim)
    f[2] = np.clip(target_max[2] / max(mx[2], 1e-6), 1 - lim, 1 + lim)
    co[:, 0] *= f[0]; co[:, 1] *= f[1]
    co[:, 2] = np.where(co[:, 2] > 0, co[:, 2] * f[2], co[:, 2])
    vs.foreach_set("co", co.ravel()); o.data.update()
    return f

MANGROVE_BOX = {0: ((-1.98, -2.28, -0.62), (2.48, 2.36, 6.46)), 1: ((-2.48, -2.86, -0.62), (1.98, 2.62, 7.02))}

def m_mangrove(variant):
    reset(); rnd = random.Random(710 + variant)
    # --- materials
    S = 512
    c, h = tex_bark2(S, S, 7100, base=(0.42, 0.36, 0.30))
    bark = pmat("mg_bark", c, 0.92, height=h, nstr=6.0)
    ZR0, ZR1 = -0.75, 2.85
    c, h = tex_bark2(256, 1024, 7110, base=(0.40, 0.33, 0.27), lichen=0.12, lent=0.5, wet=_mangrove_wet(ZR0, ZR1))
    rootbark = pmat("mg_root", c, 0.9, height=h, nstr=5.0)
    rgba, hm = leaf_atlas(1024, 7120 + variant,
                          [(0.15, 0.29, 0.08), (0.19, 0.34, 0.10), (0.13, 0.26, 0.07), (0.22, 0.37, 0.11), (0.17, 0.31, 0.09), (0.27, 0.40, 0.12), (0.42, 0.44, 0.14)],
                          leaf_len=(0.13, 0.19), rosettes=9, per=(6, 9))
    leafm = pmat("mg_leaf", rgba[..., :3], 0.68, height=hm, nstr=3.0, alpha=rgba[..., 3], double=True)
    propm = pmat("mg_prop", np.dstack([fbm(64, 64, 2, 8, 3) * 0.1 + c0 for c0 in (0.30, 0.38, 0.14)]), 0.6)
    vz = (1.0 / (ZR1 - ZR0), -ZR0 / (ZR1 - ZR0))

    fork_z = 2.9 + variant * 0.35
    lean = Vector((rnd.uniform(-0.15, 0.15), rnd.uniform(-0.15, 0.15), 0))
    # --- trunk: suspended on its prop roots, forks into limbs
    tpts = bezier(Vector((0, 0, 0.55)), Vector((0.02, 0.01, 1.3)), Vector((0, 0, 2.1)) + lean * 0.5, Vector((0, 0, fork_z)) + lean, 9)
    tube(tpts, lambda t: 0.19 - 0.06 * t + 0.03 * max(0, 0.2 - t) * 5, rootbark, 12, "trunk", u_rep=3, vz=vz, cap=False, rnoise=0.08, nfreq=3.0, seed=1)
    # --- prop (stilt) roots: leave the trunk, arch outward and plunge into the mud
    nroots = 12 + variant
    for k in range(nroots):
        a = k / nroots * 2 * math.pi + rnd.uniform(-0.2, 0.2)
        z0 = 0.7 + (k * 0.37 % 1.0) * 1.6 + rnd.uniform(-0.1, 0.1)
        R = 0.7 + (z0 - 0.6) * 0.6 + rnd.uniform(-0.1, 0.25)
        dr = Vector((math.cos(a), math.sin(a), 0))
        tz = Vector((0, 0, 1))
        p0 = Vector((0, 0, z0)) + lean * (z0 / fork_z) + dr * 0.06
        sag = rnd.uniform(0.45, 0.65)
        pts = bezier(p0, p0 + dr * R * 0.45 + tz * rnd.uniform(0.05, 0.25), dr * R * 0.92 + tz * (z0 * sag), dr * R + tz * -0.62, 12)
        for i in range(2, len(pts) - 1):   # natural kinks
            pts[i] = pts[i] + Vector((mnoise.noise(pts[i] * 2.2 + Vector((k, 0, 0))), mnoise.noise(pts[i] * 2.2 + Vector((0, k, 3))), 0)) * 0.06
        rr = rnd.uniform(0.035, 0.062) * (1.0 + 0.25 * (z0 - 0.7) / 1.6)
        tube(pts, lambda t, rr=rr: rr * (1.3 - 0.35 * t), rootbark, 6, "root", u_rep=1, vz=vz, cap=False, rnoise=0.14, nfreq=6.0, seed=k)
        # roots fork on the way down
        if rnd.random() < 0.6:
            i = rnd.randint(4, 7)
            q0 = pts[i]
            a2 = a + rnd.choice((-1, 1)) * rnd.uniform(0.3, 0.6)
            d2 = Vector((math.cos(a2), math.sin(a2), 0))
            R2 = Vector((q0.x, q0.y, 0)).length + rnd.uniform(0.25, 0.55)
            pts2 = bezier(q0, q0 + d2 * 0.25 + tz * 0.05, d2 * R2 * 0.97 + tz * (q0.z * 0.45), d2 * R2 + tz * -0.62, 8)
            tube(pts2, rr * 0.75, rootbark, 5, "root2", u_rep=1, vz=vz, cap=False, rnoise=0.12, nfreq=6.0, seed=k + 50)
    # trunk foot: a few short roots straight down from the trunk base
    for k in range(3):
        a = k / 3 * 2 * math.pi + 0.4
        d = Vector((math.cos(a), math.sin(a), 0))
        tube(bezier((0, 0, 0.75), d * 0.12 + Vector((0, 0, 0.35)), d * 0.25 + Vector((0, 0, 0.0)), d * 0.3 + Vector((0, 0, -0.62)), 6),
             0.07, rootbark, 7, "foot", u_rep=1, vz=vz, cap=False, rnoise=0.1, nfreq=6.0, seed=k + 90)
    # --- limbs, branches, twigs -> clump centres for the foliage
    top = tpts[-1]
    clumps = []
    nl = 4
    for k in range(nl):
        a = k / nl * 2 * math.pi + rnd.uniform(-0.35, 0.35) + variant * 0.4
        d = Vector((math.cos(a), math.sin(a), 0))
        tilt = rnd.uniform(0.5, 0.75)
        Ll = rnd.uniform(1.7, 2.1) + variant * 0.25
        e = top + d * Ll * math.sin(tilt) + Vector((0, 0, Ll * math.cos(tilt)))
        mid = top + (e - top) * 0.5
        lpts = bezier(top - Vector((0, 0, 0.3)), top + (mid - top) * 0.7 + Vector((0, 0, -0.05)), mid + (e - mid) * 0.4 + Vector((0, 0, 0.1)), e, 8)
        u, vs_ = bark_uv(0.1)
        tube(lpts, lambda t: 0.12 * (1 - 0.55 * t), bark, 8, "limb", u_rep=u, v_scale=vs_, cap=True, rnoise=0.07, nfreq=4, seed=k + 20)
        # an aerial (drop) root hanging from the lower part of some limbs
        if k % 2 == variant % 2:
            hp = lpts[2]
            tube([hp, hp + Vector((0.03, 0.02, -(hp.z - 0.2) * 0.5)), Vector((hp.x * 1.05, hp.y * 1.05, -0.5))], 0.02, rootbark, 5, "drop", u_rep=1, vz=vz, cap=False)
        clumps.append((lpts[5] + Vector((0, 0, 0.25)), 0.7, 13 - 2 * variant))   # filler clump closing gaps in the canopy
        for j in range(3):
            b = a + (j - 1) * rnd.uniform(0.6, 0.95)
            db = Vector((math.cos(b), math.sin(b), 0))
            st = lpts[rnd.randint(4, 6)] if j != 1 else e
            Lb = rnd.uniform(0.6, 0.9)
            up = rnd.uniform(0.35, 0.8) if j != 1 else rnd.uniform(0.6, 1.0)
            eb = st + db * Lb + Vector((0, 0, Lb * up))
            bpts = bezier(st, st + db * Lb * 0.3 + Vector((0, 0, 0.1)), st + db * Lb * 0.7 + Vector((0, 0, Lb * up * 0.8)), eb, 5)
            u, vs_ = bark_uv(0.05)
            tube(bpts, lambda t: 0.05 * (1 - 0.6 * t), bark, 5, "branch", u_rep=u, v_scale=vs_, cap=True)
            clumps.append((eb, rnd.uniform(0.75, 0.95), 19))
            for q in range(2):
                c2 = b + rnd.uniform(-1.4, 1.4)
                dt = Vector((math.cos(c2), math.sin(c2), rnd.uniform(0.1, 0.8))).normalized()
                tw = eb + dt * rnd.uniform(0.35, 0.5)
                tube([eb - (eb - st).normalized() * 0.1, eb + dt * 0.2 + Vector((0, 0, 0.04)), tw], 0.016, bark, 4, "twig", u_rep=1, v_scale=6.0, cap=True)
    # a crowning clump over the fork
    clumps.append((top + Vector((0, 0, 2.2 + variant * 0.3)), 0.95, 19))
    tube(bezier(top - Vector((0, 0, 0.2)), top + Vector((0.1, 0, 0.8)), top + Vector((-0.1, 0.05, 1.5)), clumps[-1][0], 6), lambda t: 0.08 * (1 - 0.6 * t), bark, 6, "leader", u_rep=1, v_scale=2.0)
    # --- leaf cards around each clump (outward facing, slightly cupped)
    uvq = [(0.0, 0.0, 0.5, 0.5), (0.5, 0.0, 1.0, 0.5), (0.0, 0.5, 0.5, 1.0), (0.5, 0.5, 1.0, 1.0)]
    crown_c = Vector((0, 0, sum(cc.z for cc, _, _ in clumps) / len(clumps) - 0.6))
    centres = []
    for (cc, r, n) in clumps:
        for i in range(n):
            zz = 1 - (i + 0.5) / n * 1.7
            ph = i * 2.39996 + rnd.uniform(-0.3, 0.3)
            rr_ = math.sqrt(max(0, 1 - zz * zz))
            d = Vector((math.cos(ph) * rr_, math.sin(ph) * rr_, zz))
            out = (cc - crown_c); out.z *= 0.4
            d = (d + out.normalized() * 0.35).normalized()
            p = cc + d * r * rnd.uniform(0.3, 0.9)
            nrm = (d + Vector((rnd.uniform(-0.4, 0.4), rnd.uniform(-0.4, 0.4), rnd.uniform(-0.1, 0.5)))).normalized()
            upv = Vector((0, 0, 1)) if abs(nrm.z) < 0.85 else Vector((math.cos(ph), math.sin(ph), 0))
            sz = rnd.uniform(0.8, 1.1)
            card(p, nrm, upv, sz, sz, uvq[rnd.randrange(4)], leafm, bend=0.14, flipu=rnd.random() < 0.5)
        centres.append(cc)
        if rnd.random() < 0.5:
            for q in range(rnd.randint(2, 3)):
                hp = cc + Vector((rnd.uniform(-0.4, 0.4), rnd.uniform(-0.4, 0.4), -r * 0.5))
                Lp = rnd.uniform(0.25, 0.4)
                tube([hp, hp + Vector((0.01, 0, -Lp * 0.5)), hp + Vector((0.02, 0.01, -Lp))], lambda t: 0.012 * (0.6 + 0.6 * math.sin(math.pi * min(1, t * 1.3))), propm, 4, "prop", cap=True)
    o = join_all("mangrove%d" % variant, (0, 0, 0))
    fit_xyz(o, *MANGROVE_BOX[variant])

    def nearest(co):
        best = min(centres, key=lambda c: (c - co).length_squared)
        return best * 0.5 + crown_c * 0.5 - Vector((0, 0, 0.6))
    set_card_normals(o, ["mg_leaf"], nearest, 0.7)
    export2("mangrove%d" % variant, png=True)

def m_mangrove0(): m_mangrove(0)
def m_mangrove1(): m_mangrove(1)

# ============================================================== palm-type leaves

def tex_palmleaf(W, H, seed, base=(0.27, 0.48, 0.14), tip=(0.36, 0.42, 0.14), ribs=8, dry=0.0):
    """Leaf blade texture: u across the blade (0..1), v along it. Parallel veins along v,
    lighter midrib at u=0 / u=1 edges (pleat folds), slight yellowing at base, dry tips."""
    n = fbm(H, W, 8, 4, seed)
    U = (np.arange(W) / W)[None, :] + np.zeros((H, 1)); V = (np.arange(H) / H)[:, None] + np.zeros((1, W))
    fine = 0.5 + 0.5 * np.sin(U * ribs * 6 * 2 * math.pi)
    fold = np.abs(((U * ribs) % 1.0) - 0.5) * 2
    col = lerp3(base, tip, V ** 1.5)
    col = lerp3(col, (0.55, 0.58, 0.22), sstep(0.25, 0.0, V) * 0.6)
    v = 0.9 + 0.15 * (n - 0.5) - 0.05 * fine + 0.08 * (fold > 0.85)
    col = col * v[..., None]
    if dry > 0:
        col = lerp3(col, (0.55, 0.45, 0.25), sstep(1 - dry, 1.0, V + 0.1 * (n - 0.5)))
    h = 0.5 + 0.12 * fine + 0.3 * (fold > 0.85)
    return col, h

def frond_spine(base, yaw, pitch, length, bend, segs):
    """Arching leaf axis: starts at `pitch` above horizontal, bends down by `bend` radians."""
    pts = [Vector(base)]; dirs = []
    d_h = Vector((math.cos(yaw), math.sin(yaw), 0))
    for i in range(segs):
        t = (i + 0.5) / segs
        ang = pitch - bend * t ** 1.4
        dvec = d_h * math.cos(ang) + Vector((0, 0, math.sin(ang)))
        dirs.append(dvec)
        pts.append(pts[-1] + dvec * (length / segs))
    dirs.append(dirs[-1])
    return pts, dirs, Vector((-d_h.y, d_h.x, 0))

def pleated_leaf(base, yaw, pitch, length, width, m, bend=1.0, pleats=4, bifid=0.4, petiole=0.22,
                 depth=0.18, segs=10, curl=0.25, mpet=None):
    """Young palm leaf: petiole + plicate (accordion-folded) blade split at the tip (bifid)."""
    pts, dirs, side = frond_spine(base, yaw, pitch, length, bend, segs)
    vs, fs, uv = [], [], []
    cols = pleats * 2  # vertices per half from midrib to edge
    rows = []
    for i, p in enumerate(pts):
        s = i / segs
        T = dirs[i]
        nrm = side.cross(T).normalized()
        b = max(0.0, (s - petiole) / (1 - petiole))
        if s <= petiole:
            hw = width * 0.06
        else:
            hw = width * (math.sin(math.pi * min(1.0, b * 0.92 + 0.08)) ** 0.55) * (1 - 0.35 * b)
        gap = width * bifid * sstep(0.45, 1.0, b) if s > petiole else 0.0
        row = []
        for sgn in (-1, 1):
            for c in range(cols + 1):
                f = c / cols
                if s >= 1.0 - 1e-6:
                    f = 0.0
                x = sgn * (gap + f * hw * (1 - 0.6 * sstep(0.7, 1.0, b) * (1 - f)))
                lift = (abs(x) / max(width, 1e-6)) ** 2 * curl * width * -1
                z = depth * hw * (0.5 if c % 2 else -0.5) * (1 if c not in (0, cols) else 0)
                q = p + side * x + nrm * (z + lift)
                row.append(len(vs)); vs.append(q)
                uv.append((0.5 + sgn * 0.5 * f, s))
        rows.append(row)
    for i in range(segs):
        r0, r1 = rows[i], rows[i + 1]
        for h in range(2):
            o = h * (cols + 1)
            for c in range(cols):
                a, b2 = r0[o + c], r0[o + c + 1]
                d, e = r1[o + c], r1[o + c + 1]
                fs.append((a, b2, e, d) if h == 1 else (b2, a, d, e))
    return mk(vs, fs, [[uv[i] for i in f] for f in fs], m, "pleat", True)

def pinnate_leaf(base, yaw, pitch, length, m_leaf, m_rachis, bend=1.2, pairs=12, leaflet=0.3,
                 lw=0.035, segs=10, hang=0.45, start=0.18, rnd=None):
    """Feather-palm frond: tapered rachis + V-folded leaflets along both sides."""
    rnd = rnd or random.Random(1)
    pts, dirs, side = frond_spine(base, yaw, pitch, length, bend, segs)
    tube(pts, lambda t: 0.014 * (1 - 0.75 * t) + 0.003, m_rachis, 4, "rachis", u_rep=1, v_scale=3.0, cap=True)
    vs, fs, uv = [], [], []
    for k in range(pairs):
        t = start + (1 - start) * (k + 0.5) / pairs
        fi = t * segs; i0 = min(int(fi), segs - 1); fr = fi - i0
        p = pts[i0].lerp(pts[i0 + 1], fr); T = dirs[i0]
        Lk = leaflet * (0.55 + 0.45 * math.sin(math.pi * min(1.0, t * 1.05))) * rnd.uniform(0.9, 1.1)
        for sgn in (-1, 1):
            out = (side * sgn).normalized()
            hg = hang * (0.6 + 0.6 * t) + rnd.uniform(-0.1, 0.1)
            dvec = (out * math.cos(hg) + T * 0.45 + Vector((0, 0, -math.sin(hg)))).normalized()
            nrm = dvec.cross(T).normalized() * sgn
            if nrm.z < 0: nrm = -nrm
            wv = dvec.cross(nrm).normalized()
            base_i = len(vs)
            n_s = 4
            for j in range(n_s + 1):
                tt = j / n_s
                q = p + dvec * Lk * tt + Vector((0, 0, -0.25 * Lk * tt * tt))
                w = lw * math.sin(math.pi * min(1.0, tt * 0.9 + 0.1)) ** 0.7
                if j == n_s: w = 0.0
                vs += [q - wv * w - nrm * w * 0.3, q, q + wv * w - nrm * w * 0.3]
                uv += [(0.0, tt), (0.5, tt), (1.0, tt)]
            for j in range(n_s):
                a = base_i + j * 3
                fs.append((a, a + 1, a + 4, a + 3)); fs.append((a + 1, a + 2, a + 5, a + 4))
    return mk(vs, fs, [[uv[i] for i in f] for f in fs], m_leaf, "leaflets", True)

# ============================================================== SAPLING (sprouting coconut)

def tex_husk(W, H, seed, base=(0.45, 0.33, 0.2)):
    n = fbm(H, W, 6, 4, seed)
    fib = fbm(H, W, 4, 90, seed + 3, 3)
    fib2 = fbm(H, W, 3, 200, seed + 4, 2)
    v = 0.8 + 0.25 * (n - 0.5) + 0.3 * (fib - 0.5) + 0.2 * (fib2 - 0.5)
    col = np.dstack([v * base[0], v * base[1], v * base[2]])
    grey = sstep(0.55, 0.7, fbm(H, W, 5, 3, seed + 7))
    col = lerp3(col, (0.5, 0.47, 0.42), grey * 0.6)
    h = 0.5 + 0.5 * (fib - 0.5) + 0.3 * (fib2 - 0.5)
    return col, h

def m_sapling():
    reset(); rnd = random.Random(430)
    c, h = tex_palmleaf(256, 512, 4301, base=(0.30, 0.52, 0.16), tip=(0.26, 0.45, 0.13), ribs=4)
    leafm = pmat("sap_leaf", c, 0.6, height=h, nstr=3.0, double=True)
    c, h = tex_palmleaf(128, 256, 4302, base=(0.32, 0.50, 0.16), tip=(0.30, 0.44, 0.14), ribs=1, dry=0.25)
    leaflet_m = pmat("sap_leaflet", c, 0.6, height=h, nstr=2.0, double=True)
    c, h = tex_husk(512, 512, 4303)
    husk = pmat("sap_husk", c, 0.95, height=h, nstr=5.0)
    c, h = tex_bark2(256, 256, 4304, base=(0.42, 0.40, 0.24), fiss=0.1, lichen=0.0, lent=0.0)
    stem = pmat("sap_stem", c, 0.85, height=h, nstr=3.0)
    rootm = FLAT("sap_root", (0.55, 0.45, 0.33), 0.9)
    # husked coconut lying on the sand, half sunk, three-ridged
    vs, fs, uv = [], [], []
    nu, nv = 16, 12
    for j in range(nv + 1):
        t = j / nv
        x = -0.17 + 0.34 * t
        r = 0.115 * math.sin(math.pi * (0.04 + 0.92 * t)) ** 0.75 * (1 + 0.12 * (t - 0.5))
        for i in range(nu + 1):
            a = i / nu * 2 * math.pi
            rr = r * (1 + 0.07 * math.cos(3 * a + 0.4))
            vs.append(Vector((x, math.cos(a) * rr * 1.0, 0.07 + math.sin(a) * rr * 0.92)))
            uv.append((i / nu, t))
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            fs.append((a, a + 1, a + nu + 2, a + nu + 1))
    for (x, j, flip) in ((-0.175, 0, True), (0.175, nv, False)):
        vs.append(Vector((x, 0, 0.07))); uv.append((0.5, j / nv)); ci = len(vs) - 1
        for i in range(nu):
            a = j * (nu + 1) + i
            fs.append((a, a + 1, ci) if flip else (a + 1, a, ci))
    nut = mk(vs, fs, [[uv[i] for i in f] for f in fs], husk, "nut", True)
    nut.rotation_euler = (0, 0, 0.5)
    # roots from the underside of the nut into the sand
    for k in range(5):
        a = rnd.uniform(0, 2 * math.pi)
        p0 = Vector((rnd.uniform(-0.05, 0.12), rnd.uniform(-0.05, 0.05), 0.0))
        d = Vector((math.cos(a), math.sin(a), 0))
        tube([p0, p0 + d * 0.05 + Vector((0, 0, -0.02)), p0 + d * 0.1 + Vector((0, 0, -0.1))], 0.007, rootm, 4, "root", cap=True)
    # shoot: leaf sheaths wrapped into a short swollen stem
    sb = Vector((0.1, 0.05, 0.13))
    stp = [sb + Vector((0, 0, z)) for z in (0.0, 0.08, 0.18, 0.28)]
    tube(stp, lambda t: 0.045 * (1 - 0.35 * t), stem, 10, "stem", u_rep=2, v_scale=4.0, cap=False, rnoise=0.05, nfreq=20)
    top = stp[-1]
    # unopened spear leaf in the centre
    tube([top, top + Vector((0.01, 0.0, 0.35)), top + Vector((0.03, 0.01, 0.72))], lambda t: 0.022 * (1 - 0.9 * t) + 0.002, leafm, 6, "spear", u_rep=1, v_scale=1.2, cap=True)
    # plicate bifid leaves (seedling leaves) arching outward
    n = 5
    for k in range(n):
        yaw = k / n * 2 * math.pi + rnd.uniform(-0.25, 0.25)
        Lk = rnd.uniform(0.85, 1.05) - 0.08 * (k % 2)
        pleated_leaf(top - Vector((0, 0, 0.03 * k)), yaw, rnd.uniform(1.0, 1.2), Lk, rnd.uniform(0.13, 0.17), leafm,
                     bend=rnd.uniform(1.4, 1.9), pleats=4, bifid=0.45, petiole=0.25, depth=0.22, segs=12)
    # two older, already pinnate fronds lower down
    for k in range(2):
        yaw = k * math.pi + 0.8 + rnd.uniform(-0.3, 0.3)
        pinnate_leaf(top - Vector((0, 0, 0.1)), yaw, 0.95, 0.95, leaflet_m, stem, bend=1.25, pairs=11, leaflet=0.24,
                     lw=0.028, hang=0.3, rnd=rnd)
    o = join_all("sapling")
    fit_xyz(o, (-0.82, -0.76, 0.0), (0.98, 0.80, 1.37), lim=0.22)
    export2("sapling")

# ============================================================== DRIFTLOG

def tex_driftwood(W, H, seed):
    """u = around the log (top at u=0.75, waterline/bottom at 0.25), v = along the log."""
    U = (np.arange(W) / W)[None, :] + np.zeros((H, 1))
    V = (np.arange(H) / H)[:, None] + np.zeros((1, W))
    n = fbm(H, W, 6, 3, seed)
    fib = fbm(H, W, 6, 80, seed + 1, 3)
    fib2 = fbm(H, W, 12, 220, seed + 2, 2)
    crack = fbm(H, W, 3, 18, seed + 3, 3)
    cr = sstep(0.31, 0.27, crack) * sstep(0.2, 0.6, fbm(H, W, 4, 2, seed + 4))
    top = np.cos((U - 0.75) * 2 * math.pi) * 0.5 + 0.5         # 1 on top, 0 underneath
    v = 0.82 + 0.18 * (n - 0.5) + 0.22 * (fib - 0.5) + 0.12 * (fib2 - 0.5)
    col = lerp3((0.50, 0.46, 0.40), (0.74, 0.71, 0.65), top) * v[..., None]
    # left-over bark patches (mostly near the root end, v small)
    barkp = sstep(0.66, 0.72, fbm(H, W, 3, 14, seed + 5) + 0.2 * (1 - V) - 0.12) * sstep(0.3, 0.5, fib)
    col = lerp3(col, (0.30, 0.23, 0.17), barkp * (0.8 + 0.2 * fib2))
    # algae + water stain underneath
    alg = sstep(0.55, 0.9, 1 - top + 0.2 * (n - 0.5))
    col = lerp3(col, (0.30, 0.34, 0.22), alg * 0.8)
    col = lerp3(col, (0.12, 0.10, 0.08), cr * 0.9)
    # knots
    rng = np.random.default_rng(seed)
    kn = np.zeros((H, W), np.float32)
    for _ in range(4):
        cy, cx = rng.random() * H, rng.random() * W
        yy, xx = np.mgrid[0:H, 0:W]
        dx = np.minimum(np.abs(xx - cx), W - np.abs(xx - cx))
        d = np.sqrt((dx / 9.0) ** 2 + ((yy - cy) / 22.0) ** 2)
        kn = np.maximum(kn, np.clip(1 - d, 0, 1))
    col = lerp3(col, (0.28, 0.22, 0.17), sstep(0.2, 0.6, kn) * (0.6 + 0.4 * np.sin(kn * 20)))
    h = 0.5 + 0.35 * (fib - 0.5) + 0.2 * (fib2 - 0.5) - 0.6 * cr + 0.2 * barkp + 0.2 * kn
    return col, h

def m_driftlog():
    reset(); rnd = random.Random(724)
    c, h = tex_driftwood(512, 1024, 7240)
    wood = pmat("drift_wood", c, 0.88, height=h, nstr=7.0)
    endc = np.dstack([fbm(256, 256, 8, 8, 7241) * 0.15 + c0 for c0 in (0.58, 0.52, 0.42)])
    yy, xx = np.mgrid[0:256, 0:256]
    rr_ = np.sqrt((xx - 128.0) ** 2 + (yy - 128.0) ** 2)
    rings = 0.5 + 0.5 * np.sin(rr_ * 0.55 + 2 * fbm(256, 256, 6, 6, 7242))
    endc = endc * (0.86 + 0.14 * rings)[..., None]
    endc = lerp3(endc, (0.2, 0.17, 0.14), sstep(0.04, 0.0, np.abs(fbm(256, 256, 5, 5, 7243) - 0.5)) * 0.8)   # radial checks
    endm = pmat("drift_end", endc, 0.9, height=rings * 0.5, nstr=2.0)
    # main log: root flare at -X, tapering to a splintered break at +X, gently S-bent
    n = 20
    pts = [Vector((-1.08 + 2.22 * i / (n - 1), 0.035 * math.sin(i / (n - 1) * math.pi * 1.3), 0.025 * math.sin(i / (n - 1) * 2.4))) for i in range(n)]
    def rad(t):
        return 0.2 - 0.045 * t + 0.055 * sstep(0.14, 0.0, t) - 0.03 * sstep(0.9, 1.0, t)
    T, N, B = frames(pts)
    # two-scale radial erosion: long smooth swells + small worn ridges along the grain
    vs, vuv = [], []
    for i, p in enumerate(pts):
        t = i / (n - 1)
        r = rad(t)
        for k in range(19):
            a = 2 * math.pi * k / 18
            off = N[i] * math.cos(a) + B[i] * math.sin(a) * 0.93
            q = p + off * r
            f = 1 + 0.09 * mnoise.noise(q * 1.6 + Vector((3, 1, 2))) + 0.035 * mnoise.noise(Vector((q.x * 2.0, math.cos(a) * 3, math.sin(a) * 3)) * 2.0)
            vs.append(p + off * r * f); vuv.append((k / 18, t * 2.3 / 2.6))
    fs = []
    for i in range(n - 1):
        for k in range(18):
            a0 = i * 19 + k
            fs.append((a0, a0 + 1, a0 + 20, a0 + 19))
    mk(vs, fs, [[vuv[i] for i in f] for f in fs], wood, "log", True)
    # splintered break at +X: ring -> jagged spikes -> recessed core
    last = (n - 1) * 19
    ring = [vs[last + k] for k in range(18)]
    c0 = pts[-1] + T[-1] * 0.01
    vs2, uv2 = [], []
    for k in range(18):
        vs2.append(ring[k]); a = 2 * math.pi * k / 18
        uv2.append((0.5 + 0.48 * math.cos(a), 0.5 + 0.48 * math.sin(a)))
    for k in range(18):
        a = 2 * math.pi * (k + 0.5) / 18
        q = ring[k].lerp(ring[(k + 1) % 18], 0.5)
        rr = rnd.uniform(0.55, 0.85)
        spike = rnd.uniform(0.0, 0.07) + (0.18 if k % 6 == 2 else 0.0) * rnd.random()
        vs2.append(c0 + (q - c0) * rr + T[-1] * spike)
        uv2.append((0.5 + 0.4 * rr * math.cos(a), 0.5 + 0.4 * rr * math.sin(a)))
    vs2.append(c0 - T[-1] * 0.03); uv2.append((0.5, 0.5))
    ci = len(vs2) - 1
    fs2 = []
    for k in range(18):
        k1 = (k + 1) % 18
        fs2.append((k, k1, 18 + k))
        fs2.append((18 + k, k1, 18 + k1))
        fs2.append((18 + k, 18 + k1, ci))
    mk(vs2, fs2, [[uv2[i] for i in f] for f in fs2], endm, "break", False)
    # root end: rounded, eroded dome
    vs3 = [vs[k] for k in range(18)]
    uv3 = [(k / 18, 0.0) for k in range(18)]
    for k in range(18):
        a = 2 * math.pi * k / 18
        off = N[0] * math.cos(a) + B[0] * math.sin(a) * 0.93
        vs3.append(pts[0] - T[0] * 0.07 + off * rad(0) * 0.7); uv3.append((k / 18, 0.06))
    vs3.append(pts[0] - T[0] * 0.1); uv3.append((0.5, 0.1))
    fs3 = []
    for k in range(18):
        k1 = (k + 1) % 18
        fs3.append((k1, k, 18 + k, 18 + k1)); fs3.append((18 + k1, 18 + k, 36))
    mk(vs3, fs3, [[uv3[i] for i in f] for f in fs3], wood, "rootcap", True)
    # worn root stubs radiating from the flare, bent back along the log
    for k in range(7):
        a = k / 7 * 2 * math.pi + rnd.uniform(-0.25, 0.25)
        d = Vector((0, math.cos(a), math.sin(a)))
        base = Vector((-0.92, 0, 0)) + d * 0.2
        Lr = rnd.uniform(0.2, 0.34)
        tip = base + Vector((-Lr * 0.8, 0, 0)) + d * Lr * 0.35
        tip.y = max(-0.27, min(0.3, tip.y)); tip.z = max(-0.27, min(0.42, tip.z))
        mid = base.lerp(tip, 0.5) + d * 0.04
        tube([base + Vector((0.12, 0, 0)) - d * 0.05, base, mid, tip], lambda t: 0.07 * (1 - 0.6 * t), wood, 7, "rstub", u_rep=0.4, u0=0.55, v_scale=0.6, v0=0.05 * k, cap=True, rnoise=0.15, nfreq=8, seed=k)
    # broken branch stubs (worn smooth)
    # short, swept toward the crown (+X), flaring into the trunk with a collar, worn to a blunt cone
    for (x, a, Lb, rb, lean) in ((0.42, 1.25, 0.3, 0.06, 0.6), (-0.35, -2.2, 0.11, 0.05, 0.9), (0.8, -0.5, 0.08, 0.04, 0.9)):
        d = Vector((lean, math.cos(a), math.sin(a))).normalized()
        p0 = Vector((x, 0, 0)) + Vector((0, math.cos(a), math.sin(a))) * 0.08
        tube([p0, p0 + d * Lb * 0.35, p0 + d * Lb * 0.7, p0 + d * Lb], lambda t, rb=rb: rb * (1.0 + 0.7 * sstep(0.45, 0.0, t) - 0.45 * t), wood, 8, "stub",
             u_rep=0.3, u0=0.6, v_scale=0.5, v0=0.3, cap=True, rnoise=0.16, nfreq=10, seed=int(x * 10))
    join_all("driftlog")
    export2("driftlog")

# ============================================================== baking procedural node materials

def lin(c):
    return tuple(x ** 2.2 for x in c)

def uv_unwrap(o, angle=66, margin=0.004):
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    me = o.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(angle), island_margin=margin)
    bpy.ops.object.mode_set(mode="OBJECT")

def bake_nodes(o, name, build, res=1024, rough=0.8, metal=0.0, bump_dist=0.02, bump_str=1.0, margin=6, unwrap=True, double=False):
    """Bake a procedural (object-space, seamless) node network onto o's UVs:
    build(nt, coord) -> {"color": socket, "height": socket?, "rough": socket?, "metal": socket?}.
    o ends up with one image-textured material (colour, tangent normal, rough/metal)."""
    if unwrap:
        uv_unwrap(o)
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    me = o.data
    tm = bpy.data.materials.new(name + "_bake"); tm.use_nodes = True; nt = tm.node_tree
    out = nt.nodes["Material Output"]; bs = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    S = build(nt, tc.outputs["Object"])
    em = nt.nodes.new("ShaderNodeEmission")
    tgt = nt.nodes.new("ShaderNodeTexImage"); nt.nodes.active = tgt
    me.materials.clear(); me.materials.append(tm)
    sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.samples = 1; sc.cycles.device = "CPU"
    sc.render.bake.margin = margin
    imgs = {}
    ci = bpy.data.images.new(name + "_tex", res, res); tgt.image = ci
    nt.links.new(S["color"], em.inputs["Color"]); nt.links.new(em.outputs[0], out.inputs["Surface"])
    bpy.ops.object.bake(type="EMIT", margin=margin); ci.pack(); imgs["c"] = ci
    if "height" in S:
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = bump_dist; bump.inputs["Strength"].default_value = bump_str
        nt.links.new(S["height"], bump.inputs["Height"]); nt.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
        nt.links.new(bs.outputs[0], out.inputs["Surface"])
        ni = bpy.data.images.new(name + "_nrm", res, res); ni.colorspace_settings.name = "Non-Color"; tgt.image = ni
        bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT", margin=margin); ni.pack(); imgs["n"] = ni
    if "rough" in S or "metal" in S:
        cc = nt.nodes.new("ShaderNodeCombineColor")
        cc.inputs["Red"].default_value = 0.0
        cc.inputs["Green"].default_value = rough; cc.inputs["Blue"].default_value = metal
        if "rough" in S: nt.links.new(S["rough"], cc.inputs["Green"])
        if "metal" in S: nt.links.new(S["metal"], cc.inputs["Blue"])
        nt.links.new(cc.outputs[0], em.inputs["Color"]); nt.links.new(em.outputs[0], out.inputs["Surface"])
        mi = bpy.data.images.new(name + "_mr", res, res); mi.colorspace_settings.name = "Non-Color"; tgt.image = mi
        bpy.ops.object.bake(type="EMIT", margin=margin); mi.pack(); imgs["mr"] = mi
    # final material
    m = bpy.data.materials.new(name); m.use_nodes = True; fn = m.node_tree
    fb = fn.nodes["Principled BSDF"]
    fb.inputs["Roughness"].default_value = rough; fb.inputs["Metallic"].default_value = metal
    t = fn.nodes.new("ShaderNodeTexImage"); t.image = imgs["c"]; fn.links.new(t.outputs["Color"], fb.inputs["Base Color"])
    if "n" in imgs:
        t = fn.nodes.new("ShaderNodeTexImage"); t.image = imgs["n"]
        nm = fn.nodes.new("ShaderNodeNormalMap"); fn.links.new(t.outputs["Color"], nm.inputs["Color"]); fn.links.new(nm.outputs["Normal"], fb.inputs["Normal"])
    if "mr" in imgs:
        t = fn.nodes.new("ShaderNodeTexImage"); t.image = imgs["mr"]
        sp = fn.nodes.new("ShaderNodeSeparateColor"); fn.links.new(t.outputs["Color"], sp.inputs["Color"])
        fn.links.new(sp.outputs["Green"], fb.inputs["Roughness"]); fn.links.new(sp.outputs["Blue"], fb.inputs["Metallic"])
    m.use_backface_culling = not double
    me.materials.clear(); me.materials.append(m)
    bpy.data.materials.remove(tm)
    return m

class NB:
    """Tiny node-building helper for bake networks."""
    def __init__(self, nt): self.nt = nt
    def node(self, kind, **inputs):
        n = self.nt.nodes.new(kind)
        for k, v in inputs.items():
            self.set(n, k, v)
        return n
    def set(self, n, k, v):
        if k.startswith("_"):
            setattr(n, k[1:], v); return
        sock = n.inputs[k]
        if hasattr(v, "is_output") or isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        else:
            sock.default_value = v
    def math(self, op, a, b=None, clamp=False):
        n = self.nt.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, bpy.types.NodeSocket): self.nt.links.new(v, n.inputs[i])
            else: n.inputs[i].default_value = v
        return n.outputs[0]
    def noise(self, co, scale, detail=2.0, rough=0.5, distortion=0.0, w=None):
        n = self.nt.nodes.new("ShaderNodeTexNoise")
        if w is not None:
            n.noise_dimensions = "4D"; n.inputs["W"].default_value = w
        self.nt.links.new(co, n.inputs["Vector"])
        n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough; n.inputs["Distortion"].default_value = distortion
        return n
    def voronoi(self, co, scale, feature="F1", metric="EUCLIDEAN", rand=1.0):
        n = self.nt.nodes.new("ShaderNodeTexVoronoi"); n.feature = feature; n.distance = metric
        self.nt.links.new(co, n.inputs["Vector"]); n.inputs["Scale"].default_value = scale
        n.inputs["Randomness"].default_value = rand
        return n
    def mix(self, a, b, f):
        n = self.nt.nodes.new("ShaderNodeMix"); n.data_type = "RGBA"
        for sock, v in ((n.inputs[6], a), (n.inputs[7], b), (n.inputs[0], f)):
            if isinstance(v, bpy.types.NodeSocket): self.nt.links.new(v, sock)
            else: sock.default_value = v if len(v) == 4 else (*v, 1.0)
        return n.outputs[2]
    def ramp(self, f, stops):
        n = self.nt.nodes.new("ShaderNodeValToRGB")
        self.nt.links.new(f, n.inputs["Fac"])
        el = n.color_ramp.elements
        while len(el) > 1: el.remove(el[-1])
        el[0].position = stops[0][0]; el[0].color = (*lin(stops[0][1]), 1)
        for pos, c in stops[1:]:
            e = el.new(pos); e.color = (*lin(c), 1)
        return n.outputs["Color"]
    def sstep(self, a, b, x):
        n = self.nt.nodes.new("ShaderNodeMapRange"); n.interpolation_type = "SMOOTHSTEP"
        self.nt.links.new(x, n.inputs["Value"])
        n.inputs["From Min"].default_value = a; n.inputs["From Max"].default_value = b
        return n.outputs["Result"]
    def scale_vec(self, co, sx, sy, sz, off=(0, 0, 0)):
        n = self.nt.nodes.new("ShaderNodeMapping")
        self.nt.links.new(co, n.inputs["Vector"]); n.inputs["Scale"].default_value = (sx, sy, sz)
        n.inputs["Location"].default_value = off
        return n.outputs[0]
    def add_vec(self, a, b, scale=1.0):
        n = self.nt.nodes.new("ShaderNodeVectorMath"); n.operation = "MULTIPLY_ADD"
        self.nt.links.new(b, n.inputs[0]); n.inputs[1].default_value = (scale, scale, scale)
        self.nt.links.new(a, n.inputs[2])
        return n.outputs[0]

def mesh_arrays(o):
    me = o.data
    co = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co)
    nr = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("normal", nr)
    ed = np.zeros(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ed)
    return co.reshape(-1, 3), nr.reshape(-1, 3), ed.reshape(-1, 2)

def set_vcol(o, rgb_srgb, name="Col"):
    me = o.data
    ca = me.color_attributes.new(name, "FLOAT_COLOR", "POINT")
    c = np.ones((len(me.vertices), 4), np.float32)
    c[:, :3] = np.clip(rgb_srgb, 0, 1) ** 2.2
    ca.data.foreach_set("color", c.ravel())

def gray_scott(co, ed, iters=3000, F=0.029, k=0.057, Du=0.8, Dv=0.4, seed=0):
    """Reaction-diffusion on a mesh (graph Laplacian) -> labyrinth stripes (brain coral)."""
    N = len(co)
    i = np.concatenate([ed[:, 0], ed[:, 1]]); j = np.concatenate([ed[:, 1], ed[:, 0]])
    deg = np.bincount(i, minlength=N).astype(np.float32)
    rng = np.random.default_rng(seed)
    u = np.ones(N, np.float32); v = np.zeros(N, np.float32)
    seeds = rng.random(N) < 0.02
    v[seeds] = 0.5; u[seeds] = 0.5
    v += rng.random(N).astype(np.float32) * 0.02
    for _ in range(iters):
        lu = np.bincount(i, weights=u[j], minlength=N) / deg - u
        lv = np.bincount(i, weights=v[j], minlength=N) / deg - v
        uvv = u * v * v
        u += Du * lu - uvv + F * (1 - u)
        v += Dv * lv + uvv - (F + k) * v
    return u, v

def bake_hi(hi, lo, name, res=1024, rough=0.8, metal=0.0, extrusion=0.03, ray=0.08, mr_attr=None, double=False):
    """Bake hi (vertex colour 'Col', optional 'MR' attr = (0, rough, metal)) onto lo's fresh UVs:
    colour + tangent normal (+ rough/metal). lo gets the final material, hi is deleted."""
    uv_unwrap(lo)
    hm = bpy.data.materials.new(name + "_hi"); hm.use_nodes = True; hn = hm.node_tree
    vc = hn.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"
    em = hn.nodes.new("ShaderNodeEmission"); hn.links.new(vc.outputs["Color"], em.inputs["Color"])
    hout = hn.nodes["Material Output"]; hb = hn.nodes["Principled BSDF"]
    hn.links.new(em.outputs[0], hout.inputs["Surface"])
    hi.data.materials.clear(); hi.data.materials.append(hm)
    for p in hi.data.polygons: p.use_smooth = True
    lm = bpy.data.materials.new(name + "_lo"); lm.use_nodes = True; ln = lm.node_tree
    tgt = ln.nodes.new("ShaderNodeTexImage"); ln.nodes.active = tgt
    lo.data.materials.clear(); lo.data.materials.append(lm)
    sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.samples = 1; sc.cycles.device = "CPU"
    bpy.ops.object.select_all(action="DESELECT"); hi.select_set(True); lo.select_set(True); bpy.context.view_layer.objects.active = lo
    kw = dict(use_selected_to_active=True, cage_extrusion=extrusion, max_ray_distance=ray, margin=6)
    ci = bpy.data.images.new(name + "_tex", res, res); tgt.image = ci
    bpy.ops.object.bake(type="EMIT", **kw); ci.pack()
    hn.links.new(hb.outputs[0], hout.inputs["Surface"])
    ni = bpy.data.images.new(name + "_nrm", res, res); ni.colorspace_settings.name = "Non-Color"; tgt.image = ni
    bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT", **kw); ni.pack()
    mi = None
    if mr_attr:
        vc.layer_name = mr_attr
        hn.links.new(em.outputs[0], hout.inputs["Surface"])
        mi = bpy.data.images.new(name + "_mr", res, res); mi.colorspace_settings.name = "Non-Color"; tgt.image = mi
        bpy.ops.object.bake(type="EMIT", **kw); mi.pack()
    m = bpy.data.materials.new(name); m.use_nodes = True; fn = m.node_tree
    fb = fn.nodes["Principled BSDF"]
    fb.inputs["Roughness"].default_value = rough; fb.inputs["Metallic"].default_value = metal
    t = fn.nodes.new("ShaderNodeTexImage"); t.image = ci; fn.links.new(t.outputs["Color"], fb.inputs["Base Color"])
    t = fn.nodes.new("ShaderNodeTexImage"); t.image = ni
    nm = fn.nodes.new("ShaderNodeNormalMap"); fn.links.new(t.outputs["Color"], nm.inputs["Color"]); fn.links.new(nm.outputs["Normal"], fb.inputs["Normal"])
    if mi is not None:
        t = fn.nodes.new("ShaderNodeTexImage"); t.image = mi
        sp = fn.nodes.new("ShaderNodeSeparateColor"); fn.links.new(t.outputs["Color"], sp.inputs["Color"])
        fn.links.new(sp.outputs["Green"], fb.inputs["Roughness"]); fn.links.new(sp.outputs["Blue"], fb.inputs["Metallic"])
    m.use_backface_culling = not double
    lo.data.materials.clear(); lo.data.materials.append(m)
    bpy.data.objects.remove(hi, do_unlink=True)
    for mm in (hm, lm):
        bpy.data.materials.remove(mm)
    return m

def drop_faces_below(o, z):
    import bmesh
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(vv.co.z < z for vv in f.verts)], context="FACES")
    bm.to_mesh(o.data); bm.free()

# ============================================================== CORALS

def tex_coral_branch(W, H, seed, body, tip=None, pore=(0.35, 0.2, 0.3), dens=1.0, pr=(2.0, 3.2)):
    """Branch coral skin: raised corallite cups with dark pores. tip: whitening toward v=1."""
    n = fbm(H, W, 4, 4, seed)
    cups = stamp_dots(H, W, int(380 * dens * W * H / 65536), pr[0], pr[1], seed + 1)
    pores = stamp_dots(H, W, int(380 * dens * W * H / 65536), 0.8, 1.2, seed + 1)
    v = 0.9 + 0.18 * (n - 0.5)
    col = np.dstack([np.full((H, W), c) for c in body]) * v[..., None]
    col = lerp3(col, np.minimum(1, np.asarray(body) * 1.25 + 0.06), sstep(0.2, 0.7, cups) * 0.7)
    col = lerp3(col, pore, sstep(0.3, 0.9, pores) * 0.6)
    if tip is not None:
        V = (np.arange(H) / H)[:, None] + np.zeros((1, W))
        col = lerp3(col, tip, sstep(0.35, 1.0, V + 0.08 * (n - 0.5)))
    h = 0.4 + 0.5 * cups - 0.4 * sstep(0.3, 0.9, pores)
    return col, h

def coral_seg(pts, r0, r1, m, verts=7, tip=False, vlen=0.18, flat=1.0):
    u, vs_ = 1, 1.0 / vlen
    if tip:
        Ls = sum((Vector(pts[i + 1]) - Vector(pts[i])).length for i in range(len(pts) - 1))
        return tube(pts, lambda t: r0 + (r1 - r0) * t, m, verts, "ctip", u_rep=1, v_scale=1.0 / (Ls + r1), cap=True, flat=flat)
    return tube(pts, lambda t: r0 + (r1 - r0) * t, m, verts, "cseg", u_rep=1, v_scale=vs_, cap=True, flat=flat)

def m_coral_staghorn():
    """coral_branch0: staghorn coral - long cylindrical antler branches with pale growing tips."""
    reset(); rnd = random.Random(400)
    c, h = tex_coral_branch(256, 256, 4001, (0.80, 0.52, 0.62))
    body = pmat("stag_body", c, 0.75, height=h, nstr=5.0)
    c, h = tex_coral_branch(256, 256, 4002, (0.80, 0.52, 0.62), tip=(0.93, 0.84, 0.86))
    tipm = pmat("stag_tip", c, 0.7, height=h, nstr=5.0)
    def grow(p, d, L, r, depth):
        side = d.cross(Vector((0, 0, 1)))
        if side.length < 1e-3: side = Vector((1, 0, 0))
        side.normalize()
        wob = side * rnd.uniform(-0.08, 0.08) + d.cross(side) * rnd.uniform(-0.08, 0.08)
        pts = [p + d * L * t + wob * L * math.sin(math.pi * t) for t in (0, 0.33, 0.66, 1.0)]
        end = pts[-1]; dn = (pts[-1] - pts[-2]).normalized()
        terminal = depth == 0
        coral_seg(pts, r, r * (0.62 if terminal else 0.9), tipm if terminal else body, 7 if depth > 1 else 6, tip=terminal)
        if terminal:
            return
        nb = 2 if rnd.random() < 0.75 else 3
        for i in range(nb):
            ax = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.2, 0.2))).cross(dn).normalized()
            ang = rnd.uniform(0.35, 0.7) * (1 if i else rnd.uniform(0.2, 0.6))
            nd = (Matrix.Rotation(ang, 3, ax) @ dn)
            nd = (nd + Vector((0, 0, 0.25))).normalized()
            grow(end, nd, L * rnd.uniform(0.7, 0.9), r * 0.86, depth - 1)
    ns = 5
    # encrusted basal plate the colony is cemented with (anchors the branches to the seabed)
    bs_ = sphere(0.085, (0, 0, -0.02), (1.25, 1.1, 0.42), body, seg=14, ring=7)
    _displace(bs_, 0.006, 40.0, seed=4, along_normal=True)
    for k in range(ns):
        a = k / ns * 2 * math.pi + rnd.uniform(-0.3, 0.3)
        el = rnd.uniform(0.45, 1.0)
        d = Vector((math.cos(a) * math.cos(el), math.sin(a) * math.cos(el), math.sin(el)))
        grow(Vector((math.cos(a) * 0.04, math.sin(a) * 0.04, -0.03)), d, rnd.uniform(0.2, 0.26), 0.03, 3)
    o = join_all("coral_branch0")
    fit_xyz(o, (-0.31, -0.35, -0.01), (0.45, 0.41, 0.79), lim=0.3)
    export2("coral_branch0")

def flat_branch(pts, wfn, tfn, m, verts=10, name="fb", vscale=4.0, round_end=True):
    """Branch with an elliptic (flattened) section whose broad side faces up (elkhorn);
    rounded, blunt end."""
    pts = [Vector(p) for p in pts]; n = len(pts)
    T, _, _ = frames(pts)
    cum = [0.0]
    for i in range(1, n): cum.append(cum[-1] + (pts[i] - pts[i - 1]).length)
    vs, vuv = [], []
    rings = []
    for i in range(n):
        t = cum[i] / cum[-1]
        rings.append((pts[i], T[i], wfn(t), tfn(t), cum[i]))
    if round_end:
        p, Tn, w, th, c = rings[-1]
        for f, s_ in ((0.5, 0.82), (0.85, 0.5)):
            rings.append((p + Tn * th * f * 1.4, Tn, w * s_, th * s_, c + th * f * 1.4))
    for (p, Tn, w, th, c) in rings:
        W_ = Tn.cross(Vector((0, 0, 1)))
        if W_.length < 1e-3: W_ = Vector((1, 0, 0))
        W_.normalize(); Hn = W_.cross(Tn).normalized()
        if Hn.z < 0: Hn = -Hn; W_ = -W_
        for k in range(verts + 1):
            a = 2 * math.pi * k / verts
            vs.append(p + W_ * math.cos(a) * w + Hn * math.sin(a) * th)
            vuv.append((k / verts * 2, c * vscale))
    nr = len(rings)
    fs = [(i * (verts + 1) + k, i * (verts + 1) + k + verts + 1, i * (verts + 1) + k + verts + 2, i * (verts + 1) + k + 1)
          for i in range(nr - 1) for k in range(verts)]
    p, Tn, w, th, c = rings[-1]
    vs.append(p + Tn * th * 0.5); vuv.append((1.0, (c + th * 0.5) * vscale)); ci = len(vs) - 1
    b = (nr - 1) * (verts + 1)
    for k in range(verts):
        fs.append((b + k, b + k + 1, ci))
    return mk(vs, fs, [[vuv[i] for i in f] for f in fs], m, name, True)

def m_coral_cauliflower():
    """coral_branch1: cauliflower coral (Pocillopora) - a compact, rounded bush of thick,
    repeatedly forking branches with flattened knobby ends, covered in verrucae; warm orange."""
    reset(); rnd = random.Random(401)
    c, h = tex_coral_branch(256, 256, 4011, (0.88, 0.50, 0.26), pore=(0.50, 0.26, 0.14), dens=1.6, pr=(2.6, 4.2))
    body = pmat("cauli_body", c, 0.72, height=h, nstr=6.0)
    c, h = tex_coral_branch(256, 256, 4012, (0.88, 0.50, 0.26), tip=(0.97, 0.78, 0.6), pore=(0.50, 0.26, 0.14), dens=1.6, pr=(2.6, 4.2))
    tipm = pmat("cauli_tip", c, 0.72, height=h, nstr=6.0)
    ctr = Vector((0.03, 0.04, 0.32))
    def grow(p, d, L, r, depth):
        # bias every branch outward from the colony centre so the bush is a rounded head
        out = (p - ctr); out.z *= 0.5
        if out.length > 1e-3:
            d = (d + out.normalized() * 0.25 + Vector((0, 0, 0.35))).normalized()
        side = d.cross(Vector((0, 0, 1)))
        if side.length < 1e-3: side = Vector((1, 0, 0))
        side.normalize()
        wob = side * rnd.uniform(-0.12, 0.12)
        pts = [p + d * L * t + wob * L * math.sin(math.pi * t) for t in (0, 0.5, 1.0)]
        end = pts[-1]; dn = (pts[-1] - pts[-2]).normalized()
        terminal = depth == 0
        coral_seg(pts, r, r * (1.05 if terminal else 0.92), tipm if terminal else body, 8 if depth > 1 else 7, tip=terminal, flat=0.7 if terminal else 1.0)
        if terminal:
            return
        nb = 2 if rnd.random() < 0.6 else 3
        for i in range(nb):
            ax = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.3, 0.3))).cross(dn).normalized()
            nd = Matrix.Rotation(rnd.uniform(0.35, 0.65), 3, ax) @ dn
            grow(end, nd.normalized(), L * rnd.uniform(0.78, 0.95), r * 0.88, depth - 1)
    sphere(0.12, (0.03, 0.04, -0.02), (1.1, 1.0, 0.35), body, seg=14, ring=7)
    for k in range(4):
        a = k / 4 * 2 * math.pi + rnd.uniform(-0.3, 0.3)
        el = rnd.uniform(0.9, 1.25)
        d = Vector((math.cos(a) * math.cos(el), math.sin(a) * math.cos(el), math.sin(el)))
        grow(Vector((0.03 + math.cos(a) * 0.04, 0.04 + math.sin(a) * 0.04, -0.02)), d, rnd.uniform(0.15, 0.19), 0.036, 3)
    o = join_all("coral_branch1")
    fit_xyz(o, (-0.38, -0.24, -0.02), (0.43, 0.32, 0.78), lim=0.25)
    export2("coral_branch1")

def tex_table_top(S, seed, base, edge, under=False):
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    dx = (xx - S / 2) / (S / 2); dy = (yy - S / 2) / (S / 2)
    r = np.sqrt(dx * dx + dy * dy); th = np.arctan2(dy, dx)
    n = fbm(S, S, 6, 6, seed)
    # fused radial branchlets: angular stripes whose count grows with radius
    stripes = 0.5 + 0.5 * np.sin(th * (40 + 140 * r) + 6 * n) * sstep(0.03, 0.2, r)   # fade the pole
    dots = stamp_dots(S, S, 2600 if not under else 600, 1.2, 2.4, seed + 1)
    col = lerp3(base, edge, sstep(0.55, 1.0, r + 0.15 * (n - 0.5)))
    if under:
        net = sstep(0.55, 0.9, fbm(S, S, 18, 18, seed + 7))
        col = col * (0.9 + 0.06 * stripes + 0.12 * (n - 0.5) - 0.08 * net)[..., None]
    else:
        col = col * (0.85 + 0.15 * stripes + 0.1 * (n - 0.5))[..., None]
    if not under:
        col = lerp3(col, np.minimum(1, np.asarray(edge) * 1.1), sstep(0.3, 0.8, dots) * 0.65)
    h = 0.4 + 0.25 * stripes + (0.45 * dots if not under else 0.1 * dots)
    return col, h

def table_plate(c, R, th, rnd, top_m, bot_m, segs=28, rings=6, dish=0.06):
    vs, fs, uv = [], [], []
    seed = rnd.random() * 10
    tilt = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), 0)) * 0.12
    def rad(a):
        return R * (1 + 0.2 * mnoise.noise(Vector((math.cos(a) * 1.3 + seed, math.sin(a) * 1.3, seed))) + 0.05 * math.sin(a * 6 + seed))
    def z_top(f, a):
        return c.z + dish * R * f ** 2 + 0.01 * mnoise.noise(Vector((math.cos(a) * f * 6, math.sin(a) * f * 6, seed))) + R * f * (math.cos(a) * tilt.x + math.sin(a) * tilt.y)
    top_idx = []; bot_idx = []
    for side, store in ((0, top_idx), (1, bot_idx)):
        vs.append(Vector((c.x, c.y, z_top(0, 0) - (th if side else 0)))); uv.append((0.5, 0.5)); ctr = len(vs) - 1
        ringrows = []
        for j in range(1, rings + 1):
            f = j / rings
            row = []
            for i in range(segs):
                a = i / segs * 2 * math.pi
                rr = rad(a) * f
                z = z_top(f, a) - (th * (1 - 0.55 * f) if side else 0)
                vs.append(Vector((c.x + math.cos(a) * rr, c.y + math.sin(a) * rr, z)))
                uv.append((0.5 + 0.49 * f * math.cos(a), 0.5 + 0.49 * f * math.sin(a)))
                row.append(len(vs) - 1)
            ringrows.append(row)
        store.append((ctr, ringrows))
    faces_top, faces_bot = [], []
    for side, store, flist in ((0, top_idx, faces_top), (1, bot_idx, faces_bot)):
        ctr, rows = store[0]
        for i in range(segs):
            i2 = (i + 1) % segs
            f = (ctr, rows[0][i], rows[0][i2])
            flist.append(f if side == 0 else f[::-1])
            for j in range(rings - 1):
                q = (rows[j][i], rows[j + 1][i], rows[j + 1][i2], rows[j][i2])
                flist.append(q if side == 0 else q[::-1])
    # rim
    ot = top_idx[0][1][-1]; ob = bot_idx[0][1][-1]
    for i in range(segs):
        i2 = (i + 1) % segs
        faces_top.append((ot[i], ob[i], ob[i2], ot[i2]))
    o1 = mk(vs, faces_top, [[uv[i] for i in f] for f in faces_top], top_m, "plate_top", True)
    o2 = mk(vs, faces_bot, [[uv[i] for i in f] for f in faces_bot], bot_m, "plate_bot", True)
    return o1, o2

def reef_rock(o, name, res=512, pink=0.5):
    """Bake a dead-coral limestone look (pitted, tan-grey, coralline algae patches) onto o."""
    def build(nt, co):
        B = NB(nt)
        n = B.noise(co, 3.0, 4.0, 0.55)
        pits = B.voronoi(co, 30.0, "F1")
        pit = B.sstep(0.03, 0.16, pits.outputs["Distance"])
        n2 = B.noise(co, 14.0, 3.0, 0.6)
        pit = B.math("MINIMUM", pit, B.math("ADD", B.sstep(0.3, 0.45, n2.outputs["Fac"]), 0.25))
        patch = B.sstep(0.5, 0.62, B.noise(co, 2.2, 3.0, 0.5).outputs["Fac"])
        col = B.ramp(n.outputs["Fac"], [(0.3, (0.42, 0.40, 0.34)), (0.7, (0.62, 0.58, 0.50))])
        col = B.mix(col, lin((0.66, 0.42, 0.52)), B.math("MULTIPLY", patch, pink))
        col = B.mix(lin((0.18, 0.16, 0.13)), col, B.math("ADD", B.math("MULTIPLY", pit, 0.7), 0.3))
        h = B.math("ADD", B.math("MULTIPLY", pit, 0.5), B.math("MULTIPLY", n.outputs["Fac"], 0.5))
        return {"color": col, "height": h}
    return bake_nodes(o, name, build, res=res, rough=0.9, bump_dist=0.015)

def m_coral_table():
    """coral_branch2: a table-coral formation (plate Acropora) on a dead-coral boulder: one
    broad, lobed, slightly tilted table on a thick short trunk, a second overlapping tier and
    a young table, plus corymbose Acropora tufts on the boulder. Olive-brown plates with pale
    growing rims, a nubby branchlet 'carpet' on top and a radial branch network underneath."""
    reset(); rnd = random.Random(402)
    c, h = tex_table_top(512, 4021, (0.47, 0.44, 0.28), (0.80, 0.86, 0.80))
    top_m = pmat("table_top", c, 0.75, height=h, nstr=4.5)
    c, h = tex_table_top(256, 4022, (0.36, 0.33, 0.24), (0.46, 0.44, 0.34), under=True)
    bot_m = pmat("table_bot", c, 0.85, height=h, nstr=3.0)
    c, h = tex_coral_branch(256, 256, 4023, (0.40, 0.37, 0.27), pore=(0.22, 0.2, 0.15))
    stalk_m = pmat("table_stalk", c, 0.85, height=h, nstr=4.0)
    c, h = tex_coral_branch(128, 128, 4024, (0.58, 0.40, 0.66), tip=(0.90, 0.84, 0.92), pore=(0.3, 0.18, 0.34), dens=1.4)
    tuft_m = pmat("table_tuft", c, 0.75, height=h, nstr=5.0)
    # a reef 'bommie': a pile of old dead-coral heads (lumpy, with overhangs) that the tables
    # grow out of, so the trunks stay short
    lumps = [((0.08, -0.06, 0.0), (0.27, 0.25, 0.36), 3, 3), ((-0.06, 0.05, 0.02), (0.17, 0.16, 0.2), 2, 7),
             ((0.22, -0.16, 0.0), (0.16, 0.15, 0.17), 2, 9), ((0.06, -0.07, 0.36), (0.2, 0.18, 0.21), 3, 13),
             ((0.2, 0.06, 0.04), (0.13, 0.12, 0.2), 2, 17)]
    parts = []
    for (lc, ls, ico, sd) in lumps:
        o_ = sphere(1.0, (0, 0, 0), ls, None, ico=ico, smooth=True)
        _displace(o_, 0.045, 5.0, seed=sd, along_normal=False)
        _displace(o_, 0.014, 14.0, seed=sd + 1, along_normal=False)
        for v in o_.data.vertices:
            v.co += Vector(lc)
            if v.co.z < -0.04: v.co.z = -0.04
        o_.location = (0, 0, 0)
        drop_faces_below(o_, -0.035)
        parts.append(o_)
    rock = join(parts, "bommie")
    rock.data.update()
    RC = Vector((0.08, -0.05, 0.0))
    def rock_pt(x, y):
        hit, loc, nrm, _ = rock.ray_cast(Vector((x, y, 2.0)), Vector((0, 0, -1)))
        return (loc, nrm) if hit else (Vector((x, y, 0.2)), Vector((0, 0, 1)))
    def rock_side(p):
        d = (Vector((RC.x, RC.y, p.z)) - p).normalized()
        hit, loc, nrm, _ = rock.ray_cast(p, d)
        return loc if hit else p
    # (plate centre, radius, trunk radius, foot on the boulder)
    top_, _ = rock_pt(0.05, -0.07)
    pA = Vector((-0.11, 0.07, 0.34)); pB = Vector((0.27, -0.22, 0.2))
    plates = [(Vector((0.1, -0.07, 0.69)), 0.33, 0.05, top_ - Vector((0, 0, 0.05))),
              (pA, 0.19, 0.03, rock_side(pA + Vector((0, 0, -0.07))) + (RC - pA).normalized() * 0.04),
              (pB, 0.14, 0.026, rock_side(pB + Vector((0, 0, -0.06))) + (RC - pB).normalized() * 0.04)]
    for k, (cc, R, sr, foot) in enumerate(plates):
        mid = foot.lerp(cc, 0.5) + Vector((0, 0, 0.02))
        pts = bezier(foot, foot.lerp(cc, 0.3) + Vector((0, 0, 0.0 if k else 0.04)), mid + Vector((0, 0, 0.02)), cc - Vector((0, 0, 0.034 if k == 0 else 0.026)), 6)
        tube(pts, lambda t, sr=sr: sr * (1.35 - 0.5 * t + 0.35 * t ** 6), stalk_m, 10, "stalk", u_rep=1, v_scale=5.0, cap=False, rnoise=0.14, nfreq=12, seed=k)
        table_plate(cc, R, 0.032 if k == 0 else 0.024, rnd, top_m, bot_m, segs=32 if k == 0 else 24, rings=6 if k == 0 else 5, dish=0.07 if k == 0 else 0.1)
        # radiating support branches fanning out under the plate
        nsup = 7 if k == 0 else 4
        for j in range(nsup):
            a = j / nsup * 2 * math.pi + rnd.uniform(-0.3, 0.3)
            d = Vector((math.cos(a), math.sin(a), 0))
            p0 = cc - Vector((0, 0, 0.055 if k == 0 else 0.03)); p1 = cc + d * R * rnd.uniform(0.45, 0.7) - Vector((0, 0, 0.022 if k == 0 else 0.015))
            tube([p0, p0.lerp(p1, 0.5) - Vector((0, 0, 0.006)), p1], lambda t, sr=sr: sr * (0.5 - 0.3 * t), stalk_m, 5, "sup", u_rep=1, v_scale=6.0, cap=True)
    # corymbose Acropora tufts and pale encrusting knobs on the boulder
    for (tx, ty, z) in [(-0.12, -0.2, 0.18), (0.33, 0.02, 0.15), (-0.13, 0.13, 0.12), (0.15, 0.17, 0.28), (-0.05, -0.17, 0.42)]:
        p0 = Vector((tx, ty, z))
        p = rock_side(p0)
        n = (p - Vector((RC.x, RC.y, p.z - 0.15))).normalized()
        n = (n + Vector((0, 0, 0.9))).normalized()
        side = n.cross(Vector((1, 0, 0))).normalized(); side2 = n.cross(side)
        for q in range(8):
            a = q / 8 * 2 * math.pi + rnd.uniform(-0.3, 0.3)
            rr = 0.0 if q == 0 else rnd.uniform(0.02, 0.038)
            b0 = p + (side * math.cos(a) + side2 * math.sin(a)) * rr - n * 0.012
            d = (n + (side * math.cos(a) + side2 * math.sin(a)) * (0.3 if q else 0.0)).normalized()
            Lb = rnd.uniform(0.05, 0.08)
            coral_seg([b0, b0 + d * Lb * 0.5, b0 + d * Lb], 0.011, 0.008, tuft_m, 6, tip=True)
    reef_rock(rock, "table_rock", pink=0.35)
    o = join_all("coral_branch2")
    fit_xyz(o, (-0.23, -0.37, -0.02), (0.43, 0.24, 0.79), lim=0.15)
    export2("coral_branch2")

def _brain_shape(o):
    for v in o.data.vertices:
        n = v.co.normalized()
        f = 1 + 0.07 * mnoise.noise(n * 1.8 + Vector((4, 1, 2))) + 0.03 * mnoise.noise(n * 4.0)
        c = Vector((n.x * 0.56, n.y * 0.51, n.z * 0.5)) * f
        if c.z < 0.04:
            c.z = 0.04 + (c.z - 0.04) * 0.08
        c.z = c.z * 0.88 - 0.02
        v.co = c

def m_coral_brain():
    """coral_brain: dome covered in labyrinthine ridges/valleys (reaction-diffusion grown on a
    high-res mesh, baked to colour + normal maps on a low-poly dome) resting on the seabed."""
    reset()
    lo = sphere(1.0, (0, 0, 0), (1, 1, 1), None, ico=4, smooth=True); lo.name = "brain"
    _brain_shape(lo); drop_faces_below(lo, -0.015)
    hi = sphere(1.0, (0, 0, 0), (1, 1, 1), None, ico=7, smooth=True); hi.name = "brain_hi"
    _brain_shape(hi); drop_faces_below(hi, -0.015)
    hi.data.update()
    co, nr, ed = mesh_arrays(hi)
    u, v = gray_scott(co, ed, iters=3200, Du=0.26, Dv=0.13, seed=7)
    vv = (v - v.min()) / (np.ptp(v) + 1e-6)
    ridge = sstep(0.22, 0.5, vv)                          # 1 on the ridges, 0 in the valleys
    crest = sstep(0.78, 0.95, vv)                         # fine groove along each ridge crest
    blot = np.array([mnoise.noise(Vector(p) * 3.0) for p in co], np.float32)
    h = ridge * 0.9 - crest * 0.22 + 0.1 * blot
    co2 = co + nr * (h[:, None] * 0.02)
    hi.data.vertices.foreach_set("co", co2.ravel()); hi.data.update()
    valley = np.array([0.40, 0.38, 0.22]); mid = np.array([0.62, 0.55, 0.33]); top = np.array([0.80, 0.70, 0.46])
    col = valley[None] * (1 - ridge[:, None]) + top[None] * ridge[:, None]
    col = col * (1 - 0.6 * np.exp(-((ridge - 0.5) / 0.15) ** 2))[:, None] + mid[None] * 0.6 * np.exp(-((ridge - 0.5) / 0.15) ** 2)[:, None]
    col = col * (1 - 0.25 * crest[:, None])
    col = col * (0.92 + 0.16 * blot[:, None])
    set_vcol(hi, col)
    bake_hi(hi, lo, "brain", res=1024, rough=0.8, extrusion=0.035, ray=0.08)
    join_all("coral_brain")
    export2("coral_brain")

def paint_fan(W, H, seed, branches):
    """Sea fan (gorgonian) net: polar-stretched voronoi mesh inside the fan outline + main
    branches. Canvas spans x in [-0.62, 0.62], z in [0, 0.78] (W x H px)."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    X = (xx / W - 0.5) * 1.24; Z = yy / H * 0.78
    r = np.sqrt(X ** 2 + (Z + 0.02) ** 2); th = np.arctan2(X, Z + 0.02)
    # outline: wide kidney shape, ragged edge
    edge_n = fbm(1, 512, 1, 12, seed)[0]
    ti = ((th / math.pi + 0.5) * 511).clip(0, 511).astype(int)
    R = 0.74 * (1 - 0.55 * (np.abs(th) / 1.45) ** 4) * (0.88 + 0.24 * edge_n[ti])
    inside = (r < R) & (np.abs(th) < 1.45) & (Z > 0.0)
    # fine net: jittered-grid cellular noise in (arc length, radius) -> radially elongated meshes
    gx = th * (r + 0.05) / 0.016; gy = r / 0.03
    ix = np.floor(gx).astype(np.int64); iy = np.floor(gy).astype(np.int64)
    d1 = np.full((H, W), 9.0, np.float32); d2 = np.full((H, W), 9.0, np.float32)
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            cx = ix + ox; cy = iy + oy
            hsh = (cx * 73856093 ^ cy * 19349663 ^ seed) & 0xFFFFFF
            jx = (hsh % 1000) / 1000.0 * 0.8 + 0.1; jy = ((hsh // 1000) % 1000) / 1000.0 * 0.8 + 0.1
            d = np.sqrt((gx - cx - jx) ** 2 + (gy - cy - jy) ** 2)
            m = d < d1
            d2 = np.where(m, d1, np.minimum(d2, d)); d1 = np.where(m, d, d1)
    net = sstep(0.26, 0.13, d2 - d1)
    lines = np.zeros((H, W), np.float32)
    for pts, w0 in branches:
        for i in range(len(pts) - 1):
            p0 = np.array(pts[i]); p1 = np.array(pts[i + 1])
            dd = p1 - p0; L2 = float(dd @ dd) + 1e-9
            t = np.clip(((X - p0[0]) * dd[0] + (Z - p0[1]) * dd[1]) / L2, 0, 1)
            dist = np.sqrt((X - p0[0] - t * dd[0]) ** 2 + (Z - p0[1] - t * dd[1]) ** 2)
            w = w0 * (1 - 0.5 * (i + t) / len(pts))
            lines = np.maximum(lines, sstep(w, w * 0.4, dist))
    a = np.maximum(net * inside, lines)
    a = np.where(a > 0.5, 1.0, 0.0).astype(np.float32)
    n = fbm(H, W, 6, 10, seed + 3)
    polyp = stamp_dots(H, W, 2500, 0.8, 1.6, seed + 4)
    base = lerp3((0.46, 0.08, 0.38), (0.62, 0.16, 0.50), n)
    col = lerp3(base, (0.85, 0.55, 0.80), polyp * 0.6)
    col = lerp3(col, (0.40, 0.08, 0.30), lines * 0.5)
    h = 0.3 + 0.5 * np.maximum(net, lines) + 0.2 * polyp
    return col, a, h

def m_coral_fan():
    """coral_fan: gorgonian sea fan - a net of fine branches in one (gently curved) plane."""
    reset(); rnd = random.Random(411)
    # main branches in fan plane coords (x, z)
    branches = []
    stem_top = (0.0, 0.1)
    for k in range(7):
        a = -1.15 + 2.3 * k / 6 + rnd.uniform(-0.1, 0.1)
        L = 0.58 * (1 - 0.35 * (abs(a) / 1.2) ** 3) * rnd.uniform(0.9, 1.05)
        pts = [stem_top]
        for i in range(1, 6):
            t = i / 5
            aa = a * (0.6 + 0.4 * t)
            pts.append((stem_top[0] + math.sin(aa) * L * t + rnd.uniform(-0.01, 0.01), stem_top[1] + math.cos(aa) * L * t * 0.95))
        branches.append((pts, 0.007))
    sub = []
    for pts, w in branches:
        for (i0, sg) in ((2, -1), (3, 1)):
            p0 = pts[i0]; p1 = pts[-1]
            dx, dz = p1[0] - p0[0], p1[1] - p0[1]
            ang = math.atan2(dx, dz) + sg * rnd.uniform(0.25, 0.4)
            Ls = math.hypot(dx, dz) * rnd.uniform(0.7, 0.9)
            sub.append(([p0, (p0[0] + math.sin(ang) * Ls * 0.5, p0[1] + math.cos(ang) * Ls * 0.5), (p0[0] + math.sin(ang) * Ls, p0[1] + math.cos(ang) * Ls)], 0.004))
    branches += sub
    branches.append(([(0.0, 0.0), stem_top], 0.012))
    W, H = 1024, 644
    col, alpha, h = paint_fan(W, H, 4110, branches)
    fan_m = pmat("fan_net", col, 0.8, height=h, nstr=3.0, alpha=alpha, double=True)
    stalk_m = pmat("fan_stalk", np.dstack([np.full((32, 32), c) for c in (0.42, 0.10, 0.32)]), 0.8)
    def bend(x, z):
        return 0.035 * math.sin(x / 0.62 * math.pi * 0.5) * (z / 0.78) - 0.02 * (x / 0.62) ** 2
    # curved card carrying the net
    nx, nz = 12, 7
    vs, uv = [], []
    for j in range(nz + 1):
        for i in range(nx + 1):
            x = -0.62 + 1.24 * i / nx; z = 0.78 * j / nz
            vs.append(Vector((x, bend(x, z), z))); uv.append((i / nx, j / nz))
    fs = [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i) for j in range(nz) for i in range(nx)]
    mk(vs, fs, [[uv[i] for i in f] for f in fs], fan_m, "fan", True)
    # the trunk and lower main branches as real geometry for depth
    tube([(0, 0, -0.03), (0, bend(0, 0.05), 0.05), (0, bend(0, 0.1), 0.1)], 0.014, stalk_m, 6, "stem", cap=False)
    for pts, w0 in branches[:7]:
        p3 = [Vector((x, bend(x, z), z)) for (x, z) in pts[:4]]
        tube(p3, lambda t: 0.0075 * (1 - 0.6 * t), stalk_m, 5, "mb", cap=True)
    # holdfast
    sphere(0.035, (0, 0, -0.005), (1.2, 1.0, 0.5), stalk_m, seg=10, ring=6)
    join_all("coral_fan")
    export2("coral_fan", png=True)

# ============================================================== KELP

def tex_kelp(W, H, seed):
    """Kelp blade: golden-olive brown, darker midline, cross wrinkles (u across, v along)."""
    U = (np.arange(W) / W)[None, :] + np.zeros((H, 1)); V = (np.arange(H) / H)[:, None] + np.zeros((1, W))
    n = fbm(H, W, 6, 3, seed)
    wr = 0.5 + 0.5 * np.sin((V * 46 + 0.6 * np.sin(U * 9 + n * 4)) * 2 * math.pi)
    edge = np.abs(U - 0.5) * 2
    col = lerp3((0.36, 0.28, 0.08), (0.58, 0.46, 0.15), n * 0.6 + edge * 0.5)
    col = lerp3(col, (0.32, 0.22, 0.07), np.exp(-((U - 0.5) / 0.08) ** 2) * 0.5)
    col = col * (0.9 + 0.12 * wr)[..., None]
    col = lerp3(col, (0.62, 0.55, 0.30), sstep(0.85, 1.0, V) * 0.4)
    h = 0.5 + 0.35 * wr * (0.4 + 0.6 * edge)
    return col, h

def kelp_blade(p, d, side, L, w, m, rnd, segs=5):
    nrm = side.cross(d).normalized()
    vs, uv = [], []
    ph = rnd.uniform(0, 6.28)
    for i in range(segs + 1):
        t = i / segs
        q = p + d * L * t + nrm * (0.1 * L * t * t) + side * (0.05 * L * math.sin(t * 3 + ph))
        ww = w * (math.sin(math.pi * min(1.0, t * 0.85 + 0.15)) ** 0.6) * (1 - 0.3 * t)
        if i == segs: ww = 0.0
        ruf = 0.35 * ww * math.sin(t * 17 + ph)
        vs += [q - side * ww + nrm * ruf, q, q + side * ww - nrm * ruf]
        uv += [(0.0, t), (0.5, t), (1.0, t)]
    fs = []
    for i in range(segs):
        a = i * 3
        fs.append((a, a + 1, a + 4, a + 3)); fs.append((a + 1, a + 2, a + 5, a + 4))
    return mk(vs, fs, [[uv[i] for i in f] for f in fs], m, "blade", True)

def m_kelp():
    """Giant kelp: root-like holdfast, swaying stipes, blades on gas bladders, golden brown."""
    reset(); rnd = random.Random(420)
    c, h = tex_kelp(128, 512, 4201)
    blade_m = pmat("kelp_blade", c, 0.55, height=h, nstr=3.0, double=True)
    stipe_m = pmat("kelp_stipe", np.dstack([fbm(64, 64, 2, 8, 4202) * 0.12 + c0 for c0 in (0.30, 0.24, 0.09)]), 0.6)
    bl_m = pmat("kelp_bladder", np.dstack([fbm(64, 64, 4, 4, 4203) * 0.1 + c0 for c0 in (0.52, 0.42, 0.16)]), 0.35)
    # holdfast: tangle of branching haptera
    for k in range(12):
        a = k / 12 * 2 * math.pi + rnd.uniform(-0.2, 0.2)
        d = Vector((math.cos(a), math.sin(a), 0))
        R = rnd.uniform(0.1, 0.2)
        tube([Vector((0, 0, 0.12)), d * R * 0.4 + Vector((0, 0, 0.1)), d * R * 0.85 + Vector((0, 0, 0.03)), d * R + Vector((0, 0, -0.03))],
             lambda t: 0.02 * (1 - 0.5 * t), stipe_m, 5, "hapt", cap=True, rnoise=0.15, nfreq=20, seed=k)
    sphere(0.06, (0, 0, 0.1), (1.0, 1.0, 0.8), stipe_m, seg=8, ring=5)
    tops = [(0.06, 0.05, 5.25), (0.5, -0.1, 4.4), (-0.45, 0.12, 3.7), (0.22, 0.16, 3.0), (-0.28, -0.1, 4.6)]
    for k, (tx, ty, H) in enumerate(tops):
        ph = rnd.uniform(0, 6.28)
        pts = []
        n = 22
        for i in range(n + 1):
            t = i / n
            z = 0.12 + (H - 0.12) * t
            pts.append(Vector((tx * t ** 0.8 + 0.12 * math.sin(t * 5 + ph) * t, ty * t ** 0.8 + 0.1 * math.cos(t * 4 + ph) * t, z)))
        tube(pts, lambda t: 0.013 * (1 - 0.4 * t), stipe_m, 4, "stipe", u_rep=1, v_scale=2.0, cap=True)
        T, N, B = frames(pts)
        nb = int((H - 0.45) / 0.27)
        for j in range(nb):
            t = (0.45 + j * 0.27) / H
            i0 = min(int(t * n), n - 1)
            p = pts[i0]
            sgn = 1 if j % 2 else -1
            ang = j * 2.4 + k
            out = (N[i0] * math.cos(ang) + B[i0] * math.sin(ang)).normalized()
            # gas bladder at the blade base
            bp = p + out * 0.035
            if j % 2 == 0:
                sphere(0.024, tuple(bp), (1.0, 1.0, 1.5), bl_m, seg=5, ring=3)
            out = Vector((out.x, out.y * 0.2, out.z)).normalized()
            d = (T[i0] * 0.85 + out * 0.42).normalized()
            side = d.cross(out).normalized()
            side = Vector((side.x, side.y * 0.6, side.z)).normalized()   # blades face the +-X sides (keeps the base footprint)
            Lb = rnd.uniform(0.68, 0.9) * (0.75 + 0.25 * math.sin(math.pi * min(1.0, t * 1.2)))
            kelp_blade(bp + d * 0.02, d, side, Lb, rnd.uniform(0.07, 0.095), blade_m, rnd, segs=6)
        # apical blade at the stipe tip
        kelp_blade(pts[-1], T[-1], N[-1], 0.45, 0.06, blade_m, rnd)
    o = join_all("kelp")
    fit_xyz(o, (-0.61, -0.28, 0.0), (0.70, 0.44, 5.33), lim=0.3)
    export2("kelp")

# ============================================================== ROCKS (hi-res sculpt -> baked cage)

def ico_np(subdiv, name="ico"):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=1.0)
    o = bpy.context.active_object; o.name = name
    return o

def np_noise(P, freq, off=(0, 0, 0)):
    o = Vector(off)
    return np.array([mnoise.noise(Vector(p) * freq + o) for p in P], np.float32)

def np_set_co(o, P):
    o.data.vertices.foreach_set("co", np.asarray(P, np.float32).ravel()); o.data.update()

def np_get(o):
    me = o.data
    co = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co)
    nr = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("normal", nr)
    return co.reshape(-1, 3), nr.reshape(-1, 3)

def decimate_copy(o, tris, name):
    lo = o.copy(); lo.data = o.data.copy(); lo.name = name
    bpy.context.collection.objects.link(lo)
    cur = sum(len(p.vertices) - 2 for p in lo.data.polygons)
    md = lo.modifiers.new("dec", "DECIMATE"); md.ratio = min(1.0, tris / max(cur, 1))
    bpy.context.view_layer.objects.active = lo
    bpy.ops.object.modifier_apply(modifier=md.name)
    for p in lo.data.polygons: p.use_smooth = True
    return lo

def rock_base(P, scale, seed, planes=8, flat_z=-0.2):
    """Ellipsoid -> noisy boulder -> a few planar fracture cuts -> flat sunk base."""
    rng = random.Random(seed)
    U = P / np.linalg.norm(P, axis=1, keepdims=True)
    f = 1 + 0.22 * np_noise(U, 1.3, (seed, 0, 0)) + 0.08 * np_noise(U, 3.1, (0, seed, 0))
    Q = U * f[:, None] * np.array(scale, np.float32)
    for _ in range(planes):
        n = np.array([rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.3, 1.0)], np.float32); n /= np.linalg.norm(n)
        ext = (Q @ n).max()
        dcut = ext * rng.uniform(0.78, 0.92)
        over = (Q @ n) - dcut
        Q = Q - np.maximum(over, 0)[:, None] * n[None, :] * 0.92
    low = Q[:, 2] < flat_z
    Q[low, 2] = flat_z + (Q[low, 2] - flat_z) * 0.15
    return Q

def m_ore_rock():
    """Iron-ore boulder: weathered grey rock cut by dark metallic hematite veins with rusty
    orange limonite halos and rust streaks bleeding downward."""
    reset()
    hi = ico_np(6, "ore_hi")
    P, _ = np_get(hi)
    Q = rock_base(P, (1.32, 1.1, 0.95), 250, planes=9)
    np_set_co(hi, Q)
    lo = decimate_copy(hi, 4600, "ore")
    drop_faces_below(lo, -0.195)
    P, N = np_get(hi)
    # vein field: zero crossings of warped noise -> sheet-like veins crossing the rock
    warp = np.stack([np_noise(P, 0.9, (1, 2, 3)), np_noise(P, 0.9, (4, 5, 6)), np_noise(P, 0.9, (7, 8, 9))], 1)
    Pw = P + warp * 0.35
    v1 = np.exp(-(np_noise(Pw, 1.1, (11, 0, 0)) / 0.045) ** 2)
    v2 = np.exp(-(np_noise(Pw, 2.3, (0, 13, 0)) / 0.03) ** 2) * 0.8
    vein = np.maximum(v1, v2)
    halo = np.maximum(np.exp(-(np_noise(Pw, 1.1, (11, 0, 0)) / 0.16) ** 2), np.exp(-(np_noise(Pw, 2.3, (0, 13, 0)) / 0.1) ** 2) * 0.8)
    # rust streaks: veins above a point stain it (run-off)
    streak = np.zeros(len(P), np.float32)
    for dz in (0.06, 0.12, 0.2, 0.3, 0.42):
        Pu = Pw + np.array([0, 0, dz], np.float32)
        s1 = np.exp(-(np_noise(Pu, 1.1, (11, 0, 0)) / 0.06) ** 2)
        streak = np.maximum(streak, s1 * (1 - dz / 0.5))
    jag = np_noise(P * np.array([6, 6, 1.5]), 1.0, (3, 3, 3)) * 0.5 + 0.5
    streak *= sstep(0.35, 0.7, jag)
    grain = np_noise(P, 14.0, (2, 2, 2)); grain2 = np_noise(P, 40.0, (5, 1, 2))
    lich = sstep(0.35, 0.5, np_noise(P, 3.0, (9, 9, 9))) * np.clip(N[:, 2], 0, 1)
    # displacement: rough surface, veins stand slightly proud
    disp = 0.03 * grain + 0.012 * grain2 + 0.02 * vein
    Q = P + N * disp[:, None]
    np_set_co(hi, Q)
    rock = np.array([0.50, 0.49, 0.46]); rock2 = np.array([0.40, 0.38, 0.35])
    col = rock[None] * (1 - (grain[:, None] * 0.5 + 0.5)) + rock2[None] * (grain[:, None] * 0.5 + 0.5)
    col = col * (0.9 + 0.2 * (grain2[:, None] * 0.5 + 0.5))
    col = col * (1 - lich[:, None] * 0.5) + np.array([0.62, 0.62, 0.5])[None] * lich[:, None] * 0.5
    rust = np.array([0.55, 0.32, 0.17]); rust2 = np.array([0.75, 0.45, 0.18])
    patchy = sstep(-0.2, 0.4, np_noise(P, 4.0, (6, 1, 1)))
    hal = np.clip(halo ** 2 * 0.75 * (0.5 + 0.5 * patchy) + streak * 0.55, 0, 1)
    col = col * (1 - hal[:, None]) + (rust * (1 - grain2[:, None] * 0.3) + rust2 * grain2[:, None] * 0.3)[None] * hal[:, None] if False else \
        col * (1 - hal[:, None]) + (rust[None] * (0.8 + 0.4 * (grain2[:, None] * 0.5 + 0.5))) * hal[:, None]
    hem = np.array([0.22, 0.13, 0.12])
    col = col * (1 - vein[:, None]) + hem[None] * vein[:, None]
    set_vcol(hi, col)
    mr = np.zeros((len(P), 3), np.float32)
    mr[:, 1] = 0.88 - 0.5 * vein - 0.1 * hal
    mr[:, 2] = 0.65 * vein
    me = hi.data
    ca = me.color_attributes.new("MR", "FLOAT_COLOR", "POINT")
    c4 = np.ones((len(P), 4), np.float32); c4[:, :3] = mr
    ca.data.foreach_set("color", c4.ravel())
    bake_hi(hi, lo, "ore_rock", res=1024, rough=0.85, extrusion=0.06, ray=0.15, mr_attr="MR")
    o = join_all("ore_rock", (0, 0, 0))
    fit_xyz(o, (-1.48, -1.10, -0.20), (1.32, 1.20, 0.87), lim=0.2)
    export2("ore_rock")

def m_obsidian_rock():
    """Obsidian outcrop: black volcanic glass broken into big glossy conchoidal (shell-shaped)
    scallops with sharp ridges and ripple rings, a dull grey weathering rind on the old
    surfaces, sunk in dark volcanic grit; a few loose shards at its foot."""
    reset(); rng = random.Random(700)
    hi = ico_np(6, "obs_hi")
    P, _ = np_get(hi)
    Q = rock_base(P, (1.25, 1.05, 1.2), 701, planes=16, flat_z=-0.2)
    Q[:, 2] = np.where(Q[:, 2] > 0, Q[:, 2] * 1.0, Q[:, 2])
    # conchoidal scoops: points inside a scoop sphere are pushed onto its surface
    scoop = np.full(len(Q), -1, np.int64)
    rings = np.zeros(len(Q), np.float32)
    S = []
    for k in range(46):
        a = rng.uniform(0, 2 * math.pi); el = rng.uniform(-0.15, 1.0)
        dirv = np.array([math.cos(a) * math.cos(el), math.sin(a) * math.cos(el), math.sin(el)], np.float32)
        ext = (Q @ dirv).max()
        R = rng.uniform(0.5, 1.5)
        c = dirv * (ext + R - rng.uniform(0.1, 0.28))
        # impact points off-centre so scallops are shell-shaped, not round pits
        side = np.cross(dirv, np.array([0, 0, 1.0], np.float32)); side /= (np.linalg.norm(side) + 1e-6)
        c = c + side * rng.uniform(-0.3, 0.3) * R
        S.append((c.astype(np.float32), R))
    for k, (c, R) in enumerate(S):
        d = Q - c[None]
        L = np.linalg.norm(d, axis=1)
        inside = L < R
        Q[inside] = c[None] + d[inside] / L[inside, None] * R
        scoop[inside] = k
        rings[inside] = L[inside]
    low = Q[:, 2] < -0.2
    Q[low, 2] = -0.2 + (Q[low, 2] + 0.2) * 0.15
    np_set_co(hi, Q)
    lo = decimate_copy(hi, 4800, "obsidian")
    drop_faces_below(lo, -0.195)
    es = lo.modifiers.new("es", "EDGE_SPLIT"); es.split_angle = math.radians(38); es.use_edge_sharp = False
    bpy.context.view_layer.objects.active = lo; bpy.ops.object.modifier_apply(modifier=es.name)
    P, N = np_get(hi)
    fresh = scoop >= 0
    # continuous 'freshness' from the signed distance to the nearest scoop sphere: linear across
    # each triangle, so the rind/glass boundary bakes as a smooth curve instead of a vertex
    # staircase
    sd = np.full(len(P), -1e9, np.float32)
    for (c, R) in S:
        sd = np.maximum(sd, R - np.linalg.norm(P - c[None], axis=1))
    fw = sstep(-0.03, -0.002, sd).astype(np.float32)
    # ripple rings around each impact point + faint flow banding in the glass
    rip = np.zeros(len(P), np.float32)
    for k, (c, R) in enumerate(S):
        m = scoop == k
        if not m.any(): continue
        dd = np.linalg.norm(P[m] - (c / np.linalg.norm(c) * (np.linalg.norm(c) - R)), axis=1)
        rip[m] = np.sin(dd * 38.0) * np.exp(-dd * 1.2)
    band = np_noise(P * np.array([1, 1, 7.0]), 1.0, (4, 4, 4))
    grit = np_noise(P, 25.0, (1, 7, 3))
    disp = fw * 0.003 * rip + (1 - fw) * 0.012 * grit
    np_set_co(hi, P + N * disp[:, None])
    glass = np.array([0.03, 0.03, 0.035]); glass2 = np.array([0.10, 0.10, 0.11])
    bandk = sstep(0.25, 0.6, band)
    col = glass[None] + (glass2 - glass)[None] * bandk[:, None]
    mahog = sstep(0.35, 0.55, np_noise(P * np.array([1, 1, 5.0]), 1.3, (2, 9, 4))) * 0.7
    col = col * (1 - mahog[:, None]) + np.array([0.16, 0.06, 0.04])[None] * mahog[:, None]
    up = np.clip(N[:, 2], 0, 1)
    rindk = np.clip(sstep(0.35, 0.8, up) * sstep(-0.2, 0.3, np_noise(P, 2.0, (8, 1, 5))), 0, 1)
    rind = np.array([0.30, 0.28, 0.26]) * (0.85 + 0.3 * (grit[:, None] * 0.5 + 0.5))
    old = np.array([0.10, 0.10, 0.105]) * (0.9 + 0.2 * (grit[:, None] * 0.5 + 0.5))
    old = old * (1 - rindk[:, None]) + rind * rindk[:, None]
    col = col * fw[:, None] + old * (1 - fw[:, None])
    dust = sstep(-0.12, -0.02, P[:, 2]) * 0 + sstep(0.0, -0.2, P[:, 2])
    col = col * (1 - 0.6 * dust[:, None]) + np.array([0.16, 0.14, 0.13])[None] * 0.6 * dust[:, None]
    set_vcol(hi, col)
    mr = np.zeros((len(P), 4), np.float32); mr[:, 3] = 1
    mr[:, 1] = fw * (0.05 + 0.04 * (band * 0.5 + 0.5)) + (1 - fw) * (0.45 + 0.45 * rindk)
    mr[:, 2] = 0.0
    ca = hi.data.color_attributes.new("MR", "FLOAT_COLOR", "POINT"); ca.data.foreach_set("color", mr.ravel())
    bake_hi(hi, lo, "obsidian_rock", res=1024, rough=0.3, extrusion=0.05, ray=0.12, mr_attr="MR")
    fit_xyz(lo, (-1.31, -1.18, -0.2), (1.33, 1.12, 1.13), lim=0.2)
    # loose glassy shards at the foot
    shard_m = pmat("obs_shard", np.dstack([np.full((16, 16), c) for c in (0.04, 0.04, 0.045)]), 0.08)
    for k in range(6):
        a = rng.uniform(0, 2 * math.pi); r = rng.uniform(1.0, 1.25)
        o = sphere(1.0, (math.cos(a) * r, math.sin(a) * r * 0.85, -0.12), (rng.uniform(0.08, 0.16), rng.uniform(0.05, 0.1), rng.uniform(0.04, 0.08)), shard_m, ico=1, smooth=False)
        for v in o.data.vertices: v.co *= 1 + rng.uniform(-0.3, 0.3)
        o.rotation_euler = (rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), rng.uniform(0, 6))
    join_all("obsidian_rock", (0, 0, 0))
    export2("obsidian_rock")

# ============================================================== STARFISH

ARMS = 5

def _star_r(th, Rd, Ra, offs, lens):
    """Star outline radius at angle th: disc radius Rd, arm tips Ra (per-arm length/offset)."""
    best = 0.0
    for k in range(ARMS):
        ac = k / ARMS * 2 * math.pi + offs[k]
        d = math.atan2(math.sin(th - ac), math.cos(th - ac))
        L = Ra * lens[k]
        # arm half-angle shrinks with radius -> tapered arm with rounded tip
        w = max(0.0, 1 - abs(d) / 0.8)
        best = max(best, Rd + (L - Rd) * w ** 1.7)
    return best

def m_starfish():
    """Sea star: thick central disc, five tapering, slightly curled arms, tubercle rows."""
    reset(); rnd = random.Random(1350)
    offs = [rnd.uniform(-0.08, 0.08) for _ in range(ARMS)]
    lens = [rnd.uniform(0.9, 1.05) for _ in range(ARMS)]
    Rd, Ra = 0.045, 0.15
    # texture painted top-down in the same frame as the planar UVs (0.34 m across)
    S = 512; ext = 0.17
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    X = (xx / S - 0.5) * 2 * ext; Y = (yy / S - 0.5) * 2 * ext
    n = fbm(S, S, 8, 8, 1351)
    col = lerp3((0.80, 0.32, 0.12), (0.92, 0.45, 0.18), n)
    bumps = np.zeros((S, S), np.float32)
    for k in range(ARMS):
        ac = k / ARMS * 2 * math.pi + offs[k]
        L = Ra * lens[k]
        ax = np.array([math.cos(ac), math.sin(ac)]); px = np.array([-ax[1], ax[0]])
        dd = 0.012
        while dd < L - 0.01:
            wloc = Rd * 0.85 * (1 - dd / L) + 0.008
            for lat in (-0.55, 0.0, 0.55):
                c = ax * dd + px * lat * wloc
                rr = 0.0055 * (1 - 0.5 * dd / L) + 0.002
                d = np.sqrt((X - c[0]) ** 2 + (Y - c[1]) ** 2)
                bumps = np.maximum(bumps, np.clip(1 - d / rr, 0, 1) ** 0.7)
            dd += 0.013
    disc = np.sqrt(X ** 2 + Y ** 2)
    for q in range(10):
        a = q / 10 * 2 * math.pi
        c = np.array([math.cos(a), math.sin(a)]) * 0.022
        d = np.sqrt((X - c[0]) ** 2 + (Y - c[1]) ** 2)
        bumps = np.maximum(bumps, np.clip(1 - d / 0.006, 0, 1) ** 0.7)
    col = lerp3(col, (0.98, 0.78, 0.55), bumps * 0.75)
    col = lerp3(col, (0.62, 0.18, 0.08), sstep(0.004, 0.0, disc - 0.006) * 0.8)   # madreporite-ish centre
    h = 0.3 + 0.7 * bumps + 0.08 * n
    m = pmat("starfish", col, 0.75, height=h, nstr=6.0)
    segs, rings = 100, 9
    vs, uv, fs = [], [], []
    def z_top(rho, th, r_e):
        # thickness from the absolute distance to the centre (smooth domed disc, arms thinning
        # toward the tips); rho only rounds the cross-section toward the outline
        r = rho * r_e
        thick = 0.012 + 0.024 * math.exp(-(r / 0.05) ** 2) + 0.007 * max(0.0, 1 - r / 0.15)
        return -0.012 + thick * (1 - rho ** 2) ** 0.45
    rows_t, rows_b = [], []
    vs.append(Vector((0, 0, -0.012 + 0.012 + 0.024 + 0.007 + 0.0008))); uv.append((0.5, 0.5)); ct = 0
    vs.append(Vector((0, 0, -0.016))); uv.append((0.5, 0.5)); cb = 1
    edge = []
    for j in range(1, rings + 1):
        rho = j / rings
        rt, rb = [], []
        for i in range(segs):
            th = i / segs * 2 * math.pi
            re = _star_r(th, Rd, Ra, offs, lens)
            r = re * rho
            x, y = math.cos(th) * r, math.sin(th) * r
            curl = 0.02 * max(0.0, (r - 0.07) / 0.08) ** 2
            zt = z_top(rho, th, re) + curl
            if j == rings:
                vs.append(Vector((x, y, -0.008 + curl))); uv.append((0.5 + x / (2 * ext), 0.5 + y / (2 * ext)))
                rt.append(len(vs) - 1); rb.append(len(vs) - 1)
                continue
            vs.append(Vector((x, y, zt))); uv.append((0.5 + x / (2 * ext), 0.5 + y / (2 * ext))); rt.append(len(vs) - 1)
            vs.append(Vector((x, y, -0.016 + 0.004 * rho + curl))); uv.append((0.5 + x / (2 * ext) * 0.98, 0.5 + y / (2 * ext) * 0.98)); rb.append(len(vs) - 1)
        rows_t.append(rt); rows_b.append(rb)
    for i in range(segs):
        i2 = (i + 1) % segs
        fs.append((ct, rows_t[0][i], rows_t[0][i2]))
        fs.append((cb, rows_b[0][i2], rows_b[0][i]))
        for j in range(rings - 1):
            fs.append((rows_t[j][i], rows_t[j + 1][i], rows_t[j + 1][i2], rows_t[j][i2]))
            fs.append((rows_b[j][i2], rows_b[j + 1][i2], rows_b[j + 1][i], rows_b[j][i]))
    mk(vs, fs, [[uv[i] for i in f] for f in fs], m, "star", True)
    o = join_all("starfish")
    fit_xyz(o, (-0.13, -0.15, -0.02), (0.16, 0.15, 0.03), lim=0.1)
    export2("starfish")

# ============================================================== SHELL (scallop valve)

def m_shell():
    """Scallop valve lying convex side up: radial ribs, hinge 'ears', growth bands, peach/red
    mottling outside, glossy white inside."""
    reset(); rnd = random.Random(1363)
    W, H = 512, 512
    U = (np.arange(W) / W)[None, :] + np.zeros((H, 1)); V = (np.arange(H) / H)[:, None] + np.zeros((1, W))
    n = fbm(H, W, 6, 6, 1364)
    bands = blur(0.5 + 0.5 * np.sin((V ** 0.8 * 11 + 0.4 * n) * 2 * math.pi), 1)
    mott = sstep(0.55, 0.7, fbm(H, W, 5, 10, 1365))
    col = lerp3((0.93, 0.78, 0.62), (0.86, 0.45, 0.28), bands * 0.3 + mott * 0.5)
    col = lerp3(col, (0.62, 0.22, 0.14), sstep(0.8, 0.95, bands) * mott * 0.6)
    col = lerp3(col, (0.97, 0.92, 0.85), sstep(0.15, 0.0, V) * 0.5)
    rays = 0.5 + 0.5 * np.cos(((U - 0.5) * 2) * 15 * math.pi)
    col = col * (0.85 + 0.2 * rays)[..., None]
    growth = blur(0.5 + 0.5 * np.sin((V * 44 + 0.15 * n) * 2 * math.pi), 1)   # fine growth lines (no aliasing)
    col = col * (0.95 + 0.06 * growth)[..., None]
    h = 0.5 + 0.2 * growth
    outer = pmat("shell_out", col, 0.55, height=h, nstr=2.0)
    inner = pmat("shell_in", lerp3((0.97, 0.94, 0.9), (0.95, 0.80, 0.72), sstep(0.7, 1.0, V) * 0.5), 0.2)
    NR, NA = 16, 40
    ribs = 15
    hinge = Vector((0, -0.105, -0.01))
    amax = 0.88
    def pt(rho, a, inner_side):
        R = 0.21 * (1 - 0.06 * (a / amax) ** 4)
        r = R * rho
        x = math.sin(a) * r; y = hinge.y + math.cos(a) * r
        # the valve edge (ventral rim AND both lateral edges) lies in one plane, the dome
        # rises from it: radial profile x angular profile
        g = (1 - rho ** 2.5) ** 0.75 * rho / (rho + 0.08)
        q = max(0.0, math.cos(math.pi / 2 * a / amax)) ** 0.55
        dome = 0.088 * g * q
        rib = 0.009 * rho ** 0.8 * (0.5 + 0.5 * math.cos(a * ribs / amax * math.pi)) ** 1.5 * (0.3 + 0.7 * q)
        z = hinge.z + dome + (rib if not inner_side else 0.0) - (0.004 if inner_side else 0.0)
        if inner_side: z -= 0.0025 * rho
        return Vector((x, y, z))
    vs, uv, fs_o, fs_i = [], [], [], []
    def grid(inner_side):
        base = len(vs)
        for j in range(NR + 1):
            rho = 0.02 + 0.98 * j / NR
            for i in range(NA + 1):
                a = -amax + 2 * amax * i / NA
                vs.append(pt(rho, a, inner_side)); uv.append((i / NA, rho))
        return base
    bo = grid(False); bi = grid(True)
    for j in range(NR):
        for i in range(NA):
            a = j * (NA + 1) + i
            fs_o.append((bo + a, bo + a + 1, bo + a + NA + 2, bo + a + NA + 1))
            fs_i.append((bi + a + NA + 1, bi + a + NA + 2, bi + a + 1, bi + a))
    # rim joins outer and inner edges
    for i in range(NA):
        a = NR * (NA + 1) + i
        fs_o.append((bo + a + 1, bo + a, bi + a, bi + a + 1))
    for j in range(NR):
        for (i, flip) in ((0, True), (NA, False)):
            a = j * (NA + 1) + i; b = a + NA + 1
            q = (bo + a, bo + b, bi + b, bi + a)
            fs_o.append(q if flip else q[::-1])
    mk(vs, fs_o, [[uv[i] for i in f] for f in fs_o], outer, "valve", True)
    mk(vs, fs_i, [[uv[i] for i in f] for f in fs_i], inner, "valve_in", True)
    # auricles ('ears'): flat wings either side of the umbo that make the straight hinge line
    e = 0.05
    for sgn in (1, -1):
        ev, eu, ef = [], [], []
        NAe, NRe = 5, 4
        for side in (0, 1):
            for i in range(NAe + 1):
                a = amax + (math.pi / 2 - amax) * i / NAe
                rmax = e / math.sin(a)
                for j in range(NRe + 1):
                    r = 0.004 + (rmax - 0.004) * j / NRe
                    x = sgn * math.sin(a) * r; y = hinge.y + math.cos(a) * r
                    zz = hinge.z + 0.003 + 0.003 * (1 - j / NRe) - 0.002 * (i / NAe) * (j / NRe)
                    zz += 0.0012 * math.cos(r * 420) * (j > 0)          # fine growth ridges
                    if side: zz -= 0.0035
                    ev.append(Vector((x, y, zz))); eu.append((0.5 + sgn * (0.5 + 0.12 * i / NAe), r / 0.21))
        off = (NAe + 1) * (NRe + 1)
        for i in range(NAe):
            for j in range(NRe):
                a_ = i * (NRe + 1) + j
                q = (a_, a_ + 1, a_ + NRe + 2, a_ + NRe + 1)
                q = q if sgn < 0 else q[::-1]
                ef.append(q); ef.append(tuple(off + k for k in q[::-1]))
        for i in range(NAe):           # outer edge wall
            a_ = i * (NRe + 1) + NRe; b_ = a_ + NRe + 1
            q = (a_, b_, off + b_, off + a_)
            ef.append(q if sgn > 0 else q[::-1])
        for j in range(NRe):           # hinge-line wall
            a_ = NAe * (NRe + 1) + j
            q = (a_, a_ + 1, off + a_ + 1, off + a_)
            ef.append(q if sgn > 0 else q[::-1])
        mk(ev, ef, [[eu[k] for k in f] for f in ef], outer, "ear", True)
    o = join_all("shell")
    fit_xyz(o, (-0.13, -0.11, -0.02), (0.13, 0.11, 0.07), lim=0.12)
    export2("shell")

# ============================================================== OYSTERS

OY_UMBO = 0.26   # growth centre (umbo) offset toward the hinge, fraction of L

def oyster_valve(c, yaw, L, Wd, H, m_out, rnd, lower, segs=36, rings=8, lamellae=5, open_ang=0.0, m_in=None, tilt=(0.0, 0.0), seed=None, rotm=None):
    """One rough oyster valve: teardrop outline, frilly lamellae concentric about the umbo
    (near the hinge), wavy lip. lower=True -> cupped valve below the lip plane.
    rotm: optional 3x3 world rotation (local +y = bill, +z = upper valve) instead of yaw/tilt."""
    seed = rnd.random() * 50 if seed is None else seed
    rot = rotm if rotm is not None else Matrix.Rotation(yaw, 3, "Z") @ Matrix.Rotation(tilt[0], 3, "X") @ Matrix.Rotation(tilt[1], 3, "Y")
    hingep = Vector((0, -L * 0.5, 0))
    def outline(th):
        # teardrop: narrow at the hinge (-y), broad at the bill (+y)
        r = 1 + 0.2 * math.sin(th) + 0.16 * mnoise.noise(Vector((math.cos(th) * 2 + seed, math.sin(th) * 2, seed))) + 0.04 * math.sin(th * 13 + seed)
        return Vector((math.cos(th) * Wd * 0.5 * r, math.sin(th) * L * 0.5 * r, 0))
    vs, uv = [], []
    sg = -1 if lower else 1
    umbo = Vector((0, -L * OY_UMBO, 0))
    vs.append(umbo + Vector((0, 0, sg * H))); uv.append((0.5, 0.5 - OY_UMBO / 1.3))
    rows = []
    for j in range(1, rings + 1):
        rho = j / rings
        row = []
        for i in range(segs):
            th = i / segs * 2 * math.pi
            e = outline(th)
            p = e * rho + umbo * (1 - rho)
            fr = rho * lamellae + 0.35 * mnoise.noise(Vector((th * 3, seed, 1)))
            ter = (math.floor(fr) + sstep(0.75, 1.0, fr % 1.0)) / lamellae
            prof = (1 - rho ** 2) ** 0.7 * 0.55 + (1 - ter) * 0.45 if j < rings else 0.0
            z = sg * H * prof
            lip = 0.009 * math.sin(th * 9 + seed) * rho ** 4
            z += lip + 0.003 * mnoise.noise(Vector((p.x * 60, p.y * 60, seed + (0 if j == rings else sg))))
            q = Vector((p.x, p.y, z))
            if open_ang and not lower:
                q = Matrix.Rotation(-open_ang, 3, "X") @ (q - hingep) + hingep
            vs.append(q); uv.append((0.5 + p.x / (Wd * 1.3), 0.5 + p.y / (L * 1.3)))
            row.append(len(vs) - 1)
        rows.append(row)
    fs = []
    for i in range(segs):
        i2 = (i + 1) % segs
        f = (0, rows[0][i], rows[0][i2]); fs.append(f if not lower else f[::-1])
        for j in range(rings - 1):
            q = (rows[j][i], rows[j + 1][i], rows[j + 1][i2], rows[j][i2]); fs.append(q if not lower else q[::-1])
    vs = [rot @ v + Vector(c) for v in vs]
    o = mk(vs, fs, [[uv[i] for i in f] for f in fs], m_out, "valve", True)
    if m_in is not None:
        # nacre lining seen when the valve is open: flat-ish inner surface just inside the lip
        vi = [vs[0] + (rot @ Vector((0, 0, -sg * H * 0.6)))]
        ui = [(0.5, 0.5)]
        ring = rows[-2]
        for idx in ring:
            vi.append(vs[idx] + (rot @ Vector((0, 0, -sg * 0.002)))); ui.append(uv[idx])
        fi = [(0, 1 + (i + 1) % segs, 1 + i) if not lower else (0, 1 + i, 1 + (i + 1) % segs) for i in range(segs)]
        mk(vi, fi, [[ui[i] for i in f] for f in fi], m_in, "nacre", True)
    return o

def _oyster_mats():
    S = 256
    n = fbm(S, S, 8, 8, 5201); n2 = fbm(S, S, 24, 24, 5202)
    yy0, xx0 = np.mgrid[0:S, 0:S].astype(np.float32) / S
    vc = 0.5 - OY_UMBO / 1.3
    dyy = yy0 - vc
    rr = np.sqrt(((xx0 - 0.5) / 0.40) ** 2 + (dyy / np.where(dyy > 0, 0.66, 0.16)) ** 2) + 0.15 * (fbm(S, S, 5, 5, 5205) - 0.5) + 0.05 * (fbm(S, S, 20, 20, 5206) - 0.5)
    saw = (rr * 9.0) % 1.0
    brk = sstep(0.3, 0.7, fbm(S, S, 14, 14, 5207))       # lamellae broken / worn away in patches
    saw = saw * (0.35 + 0.65 * brk)
    lam = sstep(0.55, 0.95, saw)                         # frilly lamella edges, lighter
    col = lerp3((0.38, 0.35, 0.32), (0.58, 0.55, 0.50), n)
    col = col * (0.9 + 0.14 * lam)[..., None]
    col = lerp3(col, (0.44, 0.36, 0.40), sstep(0.55, 0.75, n2) * 0.35)
    col = lerp3(col, (0.36, 0.42, 0.28), sstep(0.66, 0.8, fbm(S, S, 5, 5, 5203)) * 0.4)
    shellm = pmat("oyster_shell", col, 0.85, height=blur(saw, 3) * 0.6 + n2 * 0.4, nstr=4.5)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    r = np.sqrt(((xx - S / 2) / (S / 2)) ** 2 + ((yy - S / 2) / (S / 2)) ** 2)
    nac = lerp3((0.92, 0.92, 0.95), (0.85, 0.88, 0.92), fbm(S, S, 6, 6, 5204))
    nac = lerp3(nac, (0.55, 0.45, 0.55), sstep(0.25, 0.1, np.abs(r - 0.35)) * 0.35)   # muscle scar
    nacre = pmat("nacre", nac, 0.18, metal=0.15)
    return shellm, nacre

def m_oysters():
    shellm, nacre = None, None
    # single oyster (item)
    reset(); rnd = random.Random(520)
    shellm, nacre = _oyster_mats()
    oyster_valve((0, 0, 0.0), 0.0, 0.21, 0.2, 0.058, shellm, rnd, lower=True, segs=40, rings=12, lamellae=6, seed=7.0)
    oyster_valve((0, 0, 0.0), 0.0, 0.21, 0.2, 0.034, shellm, rnd, lower=False, segs=40, rings=12, lamellae=6, seed=7.0)
    o = join_all("oyster")
    fit_xyz(o, (-0.12, -0.11, -0.05), (0.12, 0.11, 0.06), lim=0.15)
    export2("oyster")
    # pearl (item): lustrous, very slightly baroque
    reset(); rnd = random.Random(523)
    S = 128
    pc = lerp3((0.96, 0.94, 0.90), (0.94, 0.88, 0.90), fbm(S, S, 4, 4, 5231))
    pc = lerp3(pc, (0.90, 0.93, 0.92), sstep(0.6, 0.8, fbm(S, S, 3, 6, 5232)) * 0.5)
    pm = pmat("pearl", pc, 0.14, metal=0.12)
    # --- M18: origin at the pearl's centre like the other small hand items (the first-person fist holds items
    # by their origin; with the origin on its underside the pearl floated above the fingers)
    o = sphere(0.035, (0, 0, 0.0), (1.0, 1.0, 1.04), pm, seg=24, ring=16)
    for v in o.data.vertices:
        v.co += v.co.normalized() * 0.0008 * mnoise.noise((v.co + Vector((0, 0, 0.035))) * 60)
    join_all("pearl"); export2("pearl")
    # oyster bed (seabed resource): a dense clump of oysters cemented onto a low rubble rock.
    # A first layer lies almost flat in a rosette (bills out) covering the rock; a second
    # layer grows on top of it, more upright. One oyster gapes open with nacre and a pearl.
    reset(); rnd = random.Random(521)
    shellm, nacre = _oyster_mats()
    from mathutils.bvhtree import BVHTree
    rock = sphere(1.0, (0, 0, 0), (0.45, 0.39, 0.14), None, ico=3, smooth=True)
    _displace(rock, 0.04, 5.0, seed=11, along_normal=False)
    _displace(rock, 0.015, 14.0, seed=12, along_normal=False)
    for v in rock.data.vertices:
        v.co.z = v.co.z * 0.85 - 0.12 if v.co.z > 0 else v.co.z - 0.12
        v.co.y += 0.03
        if v.co.z < -0.23: v.co.z = -0.23
    rock.data.update()
    drop_faces_below(rock, -0.225)
    rock.data.update()
    placed = [rock]
    def surf(x, y):
        vs_, ps_ = [], []
        for ob in placed:
            off = len(vs_)
            vs_ += [ob.matrix_world @ v.co for v in ob.data.vertices]
            ps_ += [[off + i for i in pp.vertices] for pp in ob.data.polygons]
        bvh = BVHTree.FromPolygons(vs_, ps_)
        loc, nrm, _, _ = bvh.ray_cast(Vector((x, y, 1.0)), Vector((0, 0, -1)))
        if loc is None:
            return Vector((x, y, -0.2)), Vector((0, 0, 1))
        nrm = nrm.normalized()
        if nrm.z < 0: nrm = -nrm
        return loc, (nrm + Vector((0, 0, 0.6))).normalized()
    def oyster_at(k, x, y, out_ang, elev, Lk, gape=False, sink=0.012):
        sp, n = surf(x, y)
        out = Vector((math.cos(out_ang), math.sin(out_ang), 0))
        o_t = (out - n * out.dot(n)).normalized()
        Y = (o_t * math.cos(elev) + n * math.sin(elev)).normalized()
        Z = (n * math.cos(elev) - o_t * math.sin(elev)).normalized()
        Z = Matrix.Rotation(rnd.uniform(-0.5, 0.5) if not gape else 0.0, 3, Y) @ Z
        X = Y.cross(Z).normalized()
        R = Matrix((X, Y, Z)).transposed()
        Wk = Lk * rnd.uniform(0.64, 0.76)
        Hl = 0.034 * Lk / 0.18
        c = sp - n * sink + Y * (Lk * 0.4) + Z * Hl * 0.75
        sd = 3.0 + k * 5.3
        if gape:
            new_ = [oyster_valve(c, 0, Lk, Wk, Hl, shellm, rnd, lower=True, segs=22, rings=6, m_in=nacre, rotm=R, seed=sd),
                    oyster_valve(c, 0, Lk, Wk, Hl * 0.5, shellm, rnd, lower=False, segs=22, rings=6, open_ang=0.8, m_in=nacre, rotm=R, seed=sd)]
            pp = c + R @ Vector((0, 0.01, 0.004))
            sphere(0.021, tuple(pp), m=FLAT("pearl_b", (0.96, 0.94, 0.9), 0.14, 0.12), seg=12, ring=8)
        else:
            sg_, rg_ = (14, 4) if Lk > 0.16 else (12, 4)
            new_ = [oyster_valve(c, 0, Lk, Wk, Hl, shellm, rnd, lower=True, segs=sg_, rings=rg_, lamellae=4, rotm=R, seed=sd),
                    oyster_valve(c, 0, Lk, Wk, Hl * 0.5, shellm, rnd, lower=False, segs=sg_, rings=rg_, lamellae=4, rotm=R, seed=sd)]
        placed.extend(new_)
    k = 0
    # layer 1: rosette lying on the rock (radius, angle, elevation, length)
    for (rad, ang, elev, Lk) in [(0.30, 0.2, 0.22, 0.17), (0.31, 1.0, 0.18, 0.18), (0.30, 1.8, 0.25, 0.17), (0.30, 2.6, 0.2, 0.18),
                                 (0.29, 3.4, 0.22, 0.17), (0.30, 4.2, 0.18, 0.18), (0.30, 5.0, 0.24, 0.17), (0.31, 5.75, 0.2, 0.16),
                                 (0.13, 0.6, 0.35, 0.18), (0.14, 2.2, 0.4, 0.19), (0.13, 3.8, 0.35, 0.18), (0.12, 5.3, 0.4, 0.17)]:
        ang += rnd.uniform(-0.12, 0.12)
        oyster_at(k, math.cos(ang) * rad * 1.05, math.sin(ang) * rad * 0.95 + 0.03, ang + rnd.uniform(-0.25, 0.25), elev + rnd.uniform(-0.08, 0.08), Lk * rnd.uniform(0.92, 1.08))
        k += 1
    # layer 2: on top of the first, leaning up and out
    for (rad, ang, elev, Lk) in [(0.04, 3.3, 1.05, 0.18), (0.1, 1.4, 0.85, 0.17), (0.1, 2.9, 0.8, 0.16), (0.11, 4.6, 0.9, 0.17),
                                 (0.12, 0.1, 0.75, 0.16), (0.2, 1.9, 0.6, 0.15), (0.21, 3.7, 0.55, 0.15), (0.21, 5.6, 0.6, 0.15)]:
        ang += rnd.uniform(-0.12, 0.12)
        oyster_at(k, math.cos(ang) * rad, math.sin(ang) * rad + 0.03, ang + rnd.uniform(-0.3, 0.3), elev + rnd.uniform(-0.1, 0.1), Lk * rnd.uniform(0.92, 1.08), sink=0.02)
        k += 1
    # the gaping one, front-right on top so the nacre and pearl are on show
    oyster_at(k, 0.12, 0.2, 0.9, 0.2, 0.19, gape=True, sink=0.015)
    def build_rubble(nt, co):
        B = NB(nt)
        n = B.noise(co, 4.0, 4.0, 0.55)
        cells = B.voronoi(co, 48.0, "F1")
        frag = B.math("GREATER_THAN", cells.outputs["Color"], 0.8)    # scattered shell grit
        cra = B.voronoi(co, 48.0, "DISTANCE_TO_EDGE")
        edge = B.math("MULTIPLY", B.sstep(0.0, 0.08, cra.outputs["Distance"]), 0.55)
        pits = B.sstep(0.02, 0.12, B.voronoi(co, 45.0, "F1").outputs["Distance"])
        col = B.ramp(n.outputs["Fac"], [(0.3, (0.30, 0.29, 0.25)), (0.7, (0.44, 0.41, 0.35))])
        col = B.mix(col, (0.58, 0.56, 0.50, 1), B.math("MULTIPLY", frag, edge))
        col = B.mix(col, (0.30, 0.36, 0.22, 1), B.math("MULTIPLY", B.sstep(0.55, 0.68, B.noise(co, 2.5, 3.0, 0.5).outputs["Fac"]), 0.5))
        col = B.mix((0.14, 0.13, 0.11, 1), col, B.math("ADD", B.math("MULTIPLY", pits, 0.6), 0.4))
        h = B.math("ADD", B.math("MULTIPLY", B.math("MULTIPLY", frag, edge), 0.4), B.math("MULTIPLY", pits, 0.4))
        h = B.math("ADD", h, B.math("MULTIPLY", n.outputs["Fac"], 0.3))
        return {"color": col, "height": h}
    bake_nodes(rock, "bed_rock", build_rubble, res=512, rough=0.92, bump_dist=0.012)
    o = join_all("oyster_bed")
    fit_xyz(o, (-0.49, -0.40, -0.23), (0.49, 0.48, 0.22), lim=0.15)
    export2("oyster_bed")

# ============================================================== SEA CUCUMBER

def m_sea_cucumber():
    """Sea cucumber: soft leathery body with flat sole, warty conical papillae on the back,
    a ring of short branched feeding tentacles at the mouth (+Y)."""
    reset(); rnd = random.Random(530)
    W, H = 256, 512
    U = (np.arange(W) / W)[None, :] + np.zeros((H, 1)); V = (np.arange(H) / H)[:, None] + np.zeros((1, W))
    n = fbm(H, W, 12, 6, 5301); n2 = fbm(H, W, 40, 20, 5302)
    back = np.cos((U - 0.25) * 2 * math.pi) * 0.5 + 0.5          # 1 on the back (u = 0.25)
    col = lerp3((0.62, 0.48, 0.34), (0.30, 0.18, 0.12), sstep(0.15, 0.45, back))
    col = col * (0.85 + 0.3 * (n - 0.5) + 0.12 * (n2 - 0.5))[..., None]
    spots = stamp_dots(H, W, 300, 2.0, 4.0, 5303, sx=0.5, sy=1.0)
    col = lerp3(col, (0.55, 0.36, 0.22), spots * sstep(0.3, 0.6, back) * 0.6)
    feet = stamp_dots(H, W, 900, 1.2, 1.8, 5304, sx=0.6)
    col = lerp3(col, (0.75, 0.62, 0.48), feet * sstep(0.35, 0.1, back) * 0.7)
    wr = 0.5 + 0.5 * np.sin((V * 60 + n * 3) * 2 * math.pi)
    hgt = 0.5 + 0.25 * wr * back + 0.4 * spots + 0.3 * feet
    m = pmat("seacuke", col, 0.55, height=hgt, nstr=4.0)
    pap = pmat("seacuke_pap", np.dstack([np.full((16, 16), c) for c in (0.40, 0.26, 0.17)]), 0.6)
    tent = pmat("seacuke_tent", np.dstack([np.full((16, 16), c) for c in (0.62, 0.52, 0.40)]), 0.7)
    na, nl = 18, 22
    vs, uv = [], []
    for j in range(nl + 1):
        t = j / nl
        y = -0.2 + 0.4 * t + 0.0
        r = 0.058 * (math.sin(math.pi * (0.06 + 0.88 * t)) ** 0.5) * (1 + 0.08 * math.sin(t * 9))
        cx = 0.012 * math.sin(t * 3.0)
        for i in range(na + 1):
            a = i / na * 2 * math.pi
            x = math.cos(a) * r
            z = math.sin(a) * r * 0.95
            if z < -r * 0.45: z = -r * 0.45 + (z + r * 0.45) * 0.2    # flat sole
            vs.append(Vector((cx + x, y, z + 0.025 + 0.004 * math.sin(t * 7)))); uv.append((i / na, t))
    fs = []
    for j in range(nl):
        for i in range(na):
            a = j * (na + 1) + i
            fs.append((a, a + na + 1, a + na + 2, a + 1))
    for (j, y0, flip) in ((0, -0.205, False), (nl, 0.205, True)):
        vs.append(Vector((0.0, y0, 0.025))); uv.append((0.5, j / nl)); ci = len(vs) - 1
        for i in range(na):
            a = j * (na + 1) + i
            fs.append((a + 1, a, ci) if not flip else (a, a + 1, ci))
    body = mk(vs, fs, [[uv[i] for i in f] for f in fs], m, "body", True)
    # papillae on the back and flanks
    for k in range(38):
        t = rnd.uniform(0.08, 0.92); a = rnd.uniform(0.15, math.pi - 0.15)
        j = t * nl
        r = 0.058 * (math.sin(math.pi * (0.06 + 0.88 * t)) ** 0.5)
        cx = 0.012 * math.sin(t * 3.0)
        p = Vector((cx + math.cos(a) * r * 0.97, -0.2 + 0.4 * t, math.sin(a) * r * 0.95 * 0.97 + 0.025))
        nrm = Vector((math.cos(a), 0, math.sin(a))).normalized()
        Lp = rnd.uniform(0.009, 0.016)
        tube([p - nrm * 0.004, p + nrm * Lp * 0.5, p + nrm * Lp], lambda t: 0.0075 * (1 - 0.6 * t), pap, 5, "pap", cap=True)
    # feeding tentacles
    mouth = Vector((0.0, 0.2, 0.025))
    for k in range(10):
        a = k / 10 * 2 * math.pi
        d = Vector((math.cos(a) * 0.7, 0.7, math.sin(a) * 0.7)).normalized()
        q0 = mouth + Vector((math.cos(a) * 0.012, 0, math.sin(a) * 0.012))
        tube([q0, q0 + d * 0.012, q0 + d * 0.022 + Vector((0, 0, -0.003))], lambda t: 0.0035 * (1 - 0.5 * t), tent, 4, "tent", cap=True)
        for sgn in (-1, 1):
            q1 = q0 + d * 0.016
            tube([q1, q1 + (d + Vector((sgn * 0.6, 0, 0.3))).normalized() * 0.008], 0.0018, tent, 3, "tb", cap=True)
    o = join_all("sea_cucumber")
    fit_xyz(o, (-0.06, -0.21, -0.01), (0.06, 0.20, 0.12), lim=0.15)
    export2("sea_cucumber")

# ============================================================== HANGING VINE

def tex_heartleaf(S, seed, base=(0.22, 0.45, 0.14)):
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / S
    n = fbm(S, S, 4, 4, seed)
    ax, ay = 0.5, 0.92                                    # petiole attachment (top centre)
    dx, dy = xx - ax, ay - yy
    ang = np.arctan2(dx, dy); r = np.sqrt(dx * dx + dy * dy)
    veins = np.zeros((S, S), np.float32)
    for va in (-1.2, -0.75, -0.35, 0.0, 0.35, 0.75, 1.2):
        d = np.abs(np.sin(ang - va)) * r
        veins = np.maximum(veins, sstep(0.012, 0.0, d) * (np.cos(ang - va) > 0) * (1.2 - r))
    col = lerp3(base, (base[0] * 1.35, base[1] * 1.25, base[2] * 1.1), n * 0.7)
    col = lerp3(col, (0.55, 0.65, 0.3), np.clip(veins, 0, 1) * 0.6)
    col = col * (0.9 + 0.12 * np.exp(-((dx + 0.15) / 0.2) ** 2))[..., None]
    return col, 0.5 - 0.4 * np.clip(veins, 0, 1)

def heart_leaf(base, down, out, L, m, rnd):
    """Heart-shaped leaf hanging from `base`: tip points along `down`, face toward `out`."""
    side = down.cross(out).normalized()
    nrm = side.cross(down).normalized()
    if nrm.dot(out) < 0: nrm = -nrm
    pts, uv = [], []
    N = 16
    for i in range(N):
        t = i / N * 2 * math.pi
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        x /= 34.0; y = (y + 17) / 30.0                       # y: 0 = tip .. ~1 = lobes
        pts.append((x, y))
    vs = []
    for (x, y) in pts:
        along = (1 - y) * L; across = x * L
        cup = -abs(x) * L * 0.25 + (1 - y) ** 2 * L * 0.15
        vs.append(base + down * along + side * across + nrm * cup)
        uv.append((0.5 + x * 0.95, 0.06 + y * 0.86))
    vs.append(base + down * (L * 0.45) + nrm * (L * 0.06)); uv.append((0.5, 0.5))
    c = len(vs) - 1
    fs = [(i, (i + 1) % N, c) for i in range(N)]
    return mk(vs, fs, [[uv[i] for i in f] for f in fs], m, "hleaf", True)

def m_hanging_vine():
    """Hanging lianas: two woody stems twisted together plus leafy green vines with
    heart-shaped leaves (denser near the top) and curling tendrils at the ends."""
    reset(); rnd = random.Random(440)
    c, h = tex_bark2(128, 256, 4401, base=(0.36, 0.30, 0.22), lichen=0.1)
    woody = pmat("liana", c, 0.9, height=h, nstr=4.0)
    c, h = tex_bark2(64, 128, 4402, base=(0.32, 0.42, 0.16), fiss=0.05, lichen=0.0, lent=0.3)
    green = pmat("vine_stem", c, 0.7, height=h, nstr=2.0)
    c, h = tex_heartleaf(256, 4403)
    leafm = pmat("vine_leaf", c, 0.55, height=h, nstr=2.5, double=True)
    c, h = tex_heartleaf(256, 4404, base=(0.30, 0.50, 0.15))
    leafm2 = pmat("vine_leaf2", c, 0.55, height=h, nstr=2.5, double=True)
    # woody pair, twisted around a gently swaying axis
    L0 = 2.4
    for k in range(2):
        pts = []
        for i in range(41):
            t = i / 40
            ax = Vector((0.04 * math.sin(t * 3.0) - 0.08 * t, -0.03 * math.sin(t * 2.2) - 0.08 * t, -L0 * t))
            ang = t * 14 + k * math.pi
            pts.append(ax + Vector((math.cos(ang), math.sin(ang), 0)) * 0.018)
        tube(pts, lambda t: 0.016 * (1 - 0.35 * t), woody, 6, "liana", u_rep=1, v_scale=6.0, cap=True)
    # leafy green vines
    specs = [(-0.2, 0.05, 2.1), (0.12, -0.12, 1.7), (-0.05, -0.28, 2.3), (-0.3, -0.2, 1.4)]
    for k, (x, y, Lk) in enumerate(specs):
        pts = []
        ph = rnd.uniform(0, 6)
        for i in range(25):
            t = i / 24
            pts.append(Vector((x + 0.06 * math.sin(t * 4 + ph) * t, y + 0.05 * math.cos(t * 3 + ph) * t, -Lk * t)))
        tube(pts, lambda t: 0.008 * (1 - 0.4 * t), green, 5, "vine", u_rep=1, v_scale=8.0, cap=True)
        # tendril curl at the end
        e = pts[-1]
        curl = [e + Vector((0.03 * math.cos(q * 0.8) - 0.03, 0.03 * math.sin(q * 0.8), -0.008 * q)) for q in range(9)]
        tube(curl, 0.003, green, 4, "tendril", cap=True)
        # leaves: alternate, denser toward the top
        zz = 0.08
        j = 0
        while zz < Lk - 0.1:
            t = zz / Lk
            i0 = min(int(t * 24), 23); p = pts[i0].lerp(pts[i0 + 1], t * 24 - i0)
            a = j * 2.4 + k
            out = Vector((math.cos(a), math.sin(a), 0))
            pe = p + out * 0.035 + Vector((0, 0, 0.01))
            tube([p, p + out * 0.02 + Vector((0, 0, 0.012)), pe], 0.0025, green, 3, "pet", cap=False)
            down = (Vector((0, 0, -1)) + out * rnd.uniform(0.3, 0.7)).normalized()
            heart_leaf(pe, down, out, rnd.uniform(0.09, 0.14) * (1.1 - 0.3 * t), leafm if j % 3 else leafm2, rnd)
            zz += 0.07 + 0.12 * t + rnd.uniform(0, 0.04)
            j += 1
    # a few leaves on the woody pair near the top
    o = join_all("hanging_vine")
    fit_xyz(o, (-0.38, -0.35, -2.41), (0.20, 0.11, 0.0), lim=0.25)
    # z is negative here: fit only x/y above; match length explicitly
    vs = o.data.vertices
    co = np.zeros(len(vs) * 3, np.float32); vs.foreach_get("co", co); co = co.reshape(-1, 3)
    co[:, 2] *= 2.41 / max(1e-6, -co[:, 2].min())
    vs.foreach_set("co", co.ravel()); o.data.update()
    export2("hanging_vine")

# ============================================================== ANEMONES

def m_anemones():
    """Sea anemones: warty column, striped oral disc with a slit mouth, ~60 tapering
    tentacles in rings with glowing tips. 0: bubble-tip (cyan bulbs), 1: long pink."""
    for i, (tipc, emc, bodyc, bulb) in enumerate([((0.35, 0.85, 0.85), (0.15, 0.75, 0.85), (0.62, 0.30, 0.22), True),
                                                   ((0.95, 0.50, 0.72), (0.9, 0.3, 0.6), (0.50, 0.34, 0.38), False)]):
        reset(); rnd = random.Random(510 + i)
        W, H = 32, 256
        V = (np.arange(H) / H)[:, None] + np.zeros((1, W))
        g = sstep(0.15, 0.85, V)
        col = lerp3(np.array(bodyc) * 1.15, tipc, g)
        stripes = 0.5 + 0.5 * np.sin(V * 30 * 2 * math.pi)
        col = col * (0.92 + 0.08 * stripes)[..., None]
        col = lerp3(col, (0.97, 0.97, 0.95), sstep(0.93, 1.0, V) * 0.7)
        em = lerp3((0, 0, 0), emc, sstep(0.45, 0.95, V))
        tent = pmat("anem_tip%d" % i, col, 0.45, emit=em, emit_k=2.5)
        # column: verrucae + vertical stripes
        S = 256
        n = fbm(S, S, 6, 6, 5110 + i)
        U = (np.arange(S) / S)[None, :] + np.zeros((S, 1)); VV = (np.arange(S) / S)[:, None] + np.zeros((1, S))
        verr = stamp_dots(S, S, 500, 2.5, 4.0, 5111 + i)
        cc = np.dstack([np.full((S, S), c) for c in bodyc]) * (0.85 + 0.25 * n)[..., None]
        cc = lerp3(cc, np.minimum(1, np.array(bodyc) * 1.4), verr * sstep(0.2, 0.6, VV) * 0.6)
        cc = cc * (0.96 + 0.04 * np.sin(U * 24 * 2 * math.pi))[..., None]
        body = pmat("anem_body%d" % i, cc, 0.6, height=0.4 + 0.6 * verr, nstr=3.0)
        # oral disc: radial stripes, dark slit mouth, pale lips
        yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
        dx = (xx - S / 2) / (S / 2); dy = (yy - S / 2) / (S / 2)
        rr = np.sqrt(dx * dx + dy * dy); th = np.arctan2(dy, dx)
        dc = lerp3(np.array(bodyc) * 0.9, np.array(tipc) * 0.6 + np.array(bodyc) * 0.4, 0.5 + 0.5 * np.sin(th * 24))
        slit = np.sqrt((dx / 0.16) ** 2 + (dy / 0.05) ** 2)
        dc = lerp3(dc, (0.95, 0.85, 0.75), sstep(1.8, 1.0, slit) * 0.8)
        dc = lerp3(dc, (0.12, 0.05, 0.05), sstep(1.0, 0.7, slit))
        disc = pmat("anem_disc%d" % i, dc, 0.5, emit=lerp3((0, 0, 0), emc, sstep(0.6, 1.0, rr) * 0.25), emit_k=1.0)
        # column: broad pedal disc gripping the substrate, short waisted column, flaring
        # capitulum. Kept low so the tentacle crown (not a 'pot') dominates the silhouette.
        prof = [(-0.01, 0.135), (0.006, 0.138), (0.02, 0.122), (0.045, 0.102), (0.075, 0.098), (0.10, 0.108), (0.118, 0.124), (0.128, 0.13)]
        vs, uv = [], []
        na = 22
        for j, (z, r) in enumerate(prof):
            for q in range(na + 1):
                a = q / na * 2 * math.pi
                rr_ = r * (1 + 0.05 * math.sin(a * 5 + j * 0.7) + 0.03 * math.sin(a * 3 + 1.3))
                vs.append(Vector((math.cos(a) * rr_, math.sin(a) * rr_, z))); uv.append((q / na, (z + 0.01) / 0.14))
        fs = [(j * (na + 1) + q, j * (na + 1) + q + 1, (j + 1) * (na + 1) + q + 1, (j + 1) * (na + 1) + q) for j in range(len(prof) - 1) for q in range(na)]
        mk(vs, fs, [[uv[k] for k in f] for f in fs], body, "column", True)
        # oral disc (slightly concave), meets the column lip
        zc = 0.128
        vs, uv = [Vector((0, 0, zc - 0.012))], [(0.5, 0.5)]
        for q in range(na):
            a = q / na * 2 * math.pi
            rr_ = 0.13 * (1 + 0.05 * math.sin(a * 5 + 7 * 0.7) + 0.03 * math.sin(a * 3 + 1.3)) * 0.99
            vs.append(Vector((math.cos(a) * rr_, math.sin(a) * rr_, zc))); uv.append((0.5 + 0.49 * math.cos(a), 0.5 + 0.49 * math.sin(a)))
        fs = [(0, 1 + q, 1 + (q + 1) % na) for q in range(na)]
        mk(vs, fs, [[uv[k] for k in f] for f in fs], disc, "disc", True)
        # tentacles: 5 rings; inner ones stand up, outer ones arch out and droop over the
        # column so the animal reads as a soft mop of tentacles
        if bulb:
            rings = [(0.022, 6, 0.20, 0.12, 0.05), (0.048, 11, 0.20, 0.42, 0.10), (0.074, 15, 0.19, 0.75, 0.18),
                     (0.097, 19, 0.17, 1.02, 0.28), (0.118, 23, 0.155, 1.25, 0.36)]
        else:
            rings = [(0.022, 6, 0.21, 0.15, 0.08), (0.048, 11, 0.215, 0.5, 0.16), (0.074, 15, 0.21, 0.82, 0.26),
                     (0.097, 19, 0.19, 1.05, 0.36), (0.118, 23, 0.175, 1.22, 0.46)]
        for ri, (rr0, cnt, L, spr, drp) in enumerate(rings):
            for q in range(cnt):
                a = q / cnt * 2 * math.pi + ri * 0.37 + rnd.uniform(-0.1, 0.1)
                d = Vector((math.cos(a), math.sin(a), 0))
                p0 = d * rr0 + Vector((0, 0, zc - 0.004))
                Lq = L * rnd.uniform(0.85, 1.12)
                spread = spr + rnd.uniform(-0.14, 0.14)
                droop = drp * rnd.uniform(0.8, 1.2)
                curl = rnd.uniform(-0.3, 0.3) * (1.6 if not bulb else 1.0)
                wph = rnd.uniform(0, 6.28); wamp = rnd.uniform(0.02, 0.05)
                side = Vector((-d.y, d.x, 0))
                pts = []
                for k in range(7):
                    t = k / 6
                    out = math.sin(spread) * t + droop * t * t * 0.5
                    up = math.cos(spread) * t - droop * t * t
                    pts.append(p0 + d * out * Lq + Vector((0, 0, up * Lq)) + side * (curl * t * t + wamp * math.sin(t * 4.5 + wph) * t) * Lq)
                if bulb:
                    rf = lambda t: 0.0085 * (1 - 0.3 * t) + 0.0075 * math.exp(-((t - 0.8) / 0.11) ** 2)
                else:
                    rf = lambda t: 0.0068 * (1 - 0.72 * t) + 0.0014
                tube(pts, rf, tent, 5, "tent", u_rep=1, v_fit=True, cap=True)
        o = join_all("anemone%d" % i)
        box_ = [((-0.26, -0.21, 0.0), (0.27, 0.26, 0.35)), ((-0.25, -0.28, 0.0), (0.26, 0.27, 0.36))][i]
        fit_xyz(o, *box_, lim=0.2)
        export2("anemone%d" % i)

# ============================================================== PALMS (polish: same geometry)

def tex_palmbark(W, H, seed):
    """Coconut palm trunk: irregular horizontal leaf-scar rings, fine vertical cracks,
    grey weathering over warm brown (u around, v along ~2 m per tile)."""
    V = (np.arange(H) / H)[:, None] + np.zeros((1, W))
    n = fbm(H, W, 8, 4, seed)
    wob = fbm(H, W, 2, 6, seed + 1)
    ringf = (V * 26 + 0.6 * wob) % 1.0
    scar = sstep(0.0, 0.08, ringf) * sstep(0.22, 0.12, ringf)        # thin raised scar band
    groove = sstep(0.12, 0.0, np.abs(ringf - 0.03))
    cr = sstep(0.36, 0.30, fbm(H, W, 6, 40, seed + 2, 3))
    v = 0.86 + 0.2 * (n - 0.5)
    col = np.dstack([v * 0.50, v * 0.43, v * 0.34])
    col = lerp3(col, (0.62, 0.60, 0.56), sstep(0.45, 0.7, fbm(H, W, 6, 3, seed + 3)) * 0.6)
    col = lerp3(col, (0.30, 0.25, 0.19), groove * 0.7)
    col = lerp3(col, (0.58, 0.52, 0.42), scar * 0.35)
    col = lerp3(col, (0.25, 0.21, 0.17), cr * 0.6)
    h = 0.5 + 0.35 * scar - 0.5 * groove - 0.3 * cr + 0.1 * n
    return col, h

def m_palm(variant):
    reset(); rnd = random.Random(100 + variant)
    c, h = tex_palmbark(512, 1024, 6600 + variant)
    bark = pmat("palm_trunk", c, 0.92, height=h, nstr=6.0)
    c, h = tex_husk(256, 256, 6610, base=(0.40, 0.30, 0.18))
    crown = pmat("palm_crown", c, 0.95, height=h, nstr=5.0)
    c, h = tex_husk(256, 256, 6611, base=(0.40, 0.42, 0.16))
    nut_g = pmat("coconut_green", c, 0.7, height=h, nstr=2.0)
    c, h = tex_husk(256, 256, 6612, base=(0.42, 0.29, 0.15))
    nut_b = pmat("coconut_brown", c, 0.8, height=h, nstr=3.0)
    greens = [(0.27, 0.52, 0.17), (0.20, 0.44, 0.14), (0.32, 0.50, 0.16), (0.38, 0.54, 0.17), (0.24, 0.48, 0.15)]
    leaves = [mat("palmleaf%d" % i, "leaf", cc, 0.65, seed=6620 + i) for i, cc in enumerate(greens)]
    oldleaf = mat("palmleaf_old", "leaf", (0.50, 0.50, 0.19), 0.7, seed=6630)
    H = 6.0 + variant * 1.2
    lean = rnd.uniform(0.6, 1.4)
    pts = []
    for i in range(14):
        t = i / 13
        pts.append((math.sin(t * 1.4) * lean, 0.2 * math.sin(t * 2.0), t * H))
    taper = lambda t: (1.45 - 1.6 * t) if t < 0.2 else (1.15 - 0.5 * t)
    tube(pts, lambda t: 0.22 * taper(t), bark, 12, "trunk", u_rep=2, vz=(1 / 2.0, 0.0), cap=True)
    for i in range(1, 13):
        t = i / 13
        p = pts[i]
        torus(0.2 * (1.15 - 0.5 * t) + 0.02, 0.028, p, (0, -math.atan2(lean * 1.4 * math.cos(t * 1.4), H), 0), bark, maj=12, mn=4)
    for k in range(7):
        a = k / 7 * 2 * math.pi + rnd.uniform(-0.2, 0.2)
        tube([(math.cos(a) * 0.12, math.sin(a) * 0.12, 0.45), (math.cos(a) * 0.3, math.sin(a) * 0.3, 0.08), (math.cos(a) * 0.42, math.sin(a) * 0.42, -0.1)],
             lambda t: 0.06 * (1.0 - 0.6 * t), bark, 6, "root", u_rep=1, vz=(1 / 2.0, 0.0), cap=True)
    top = Vector(pts[-1])
    sphere(0.26, (top.x, top.y, top.z - 0.15), (1, 1, 1.4), crown, 12, 8)
    n = 13
    for k in range(n):
        a = k / n * 2 * math.pi + rnd.uniform(-0.15, 0.15)
        up = k % 2
        lm = leaves[(k * 3 + variant) % 5] if (up or k % 5) else oldleaf
        _frond(top, a, rnd.uniform(2.7, 3.5) - up * 0.4, rnd.uniform(1.4, 2.2) - up * 0.7, lm, 16, 0.42, 0.42 + up * 0.15, leaflets=22)
    dry = mat("dryleaf", "leaf", (0.55, 0.45, 0.25), 0.9, seed=41)
    for k in range(3):
        a = rnd.uniform(0, 2 * math.pi)
        _frond((top.x, top.y, top.z - 0.3), a, 2.2, 3.2, dry, 10, 0.3, 0.05, leaflets=14)
    for k in range(6):
        a = k / 6 * 2 * math.pi + 0.3
        sphere(0.15, (top.x + math.cos(a) * 0.24, top.y + math.sin(a) * 0.24, top.z - 0.32 - (k % 2) * 0.1), (1, 1, 1.15), nut_g if k % 3 else nut_b, 10, 8)
    join_all("palm%d" % variant)
    export2("palm%d" % variant)

def m_palm0(): m_palm(0)
def m_palm1(): m_palm(1)
def m_palm2(): m_palm(2)

BUILDERS = [m_mangrove0, m_mangrove1, m_sapling, m_driftlog, m_coral_staghorn, m_coral_cauliflower, m_coral_table, m_coral_brain, m_coral_fan, m_kelp, m_ore_rock, m_obsidian_rock, m_starfish, m_shell, m_oysters, m_sea_cucumber, m_hanging_vine, m_anemones, m_palm0, m_palm1, m_palm2]
