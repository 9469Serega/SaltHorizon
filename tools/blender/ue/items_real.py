"""Salt Horizon — inventory items for UE5 (T70): a model for every item of Data/Items.json that has
none yet (knife, spear, hook and coconut are made elsewhere).

    python tools/blender/ue/items_real.py [--out SourceArt/Models] [--tex 1024] [names...]

Each item becomes SourceArt/Models/Items/Item_<name>/ (SM_Item_<name>.fbx + T_Item_<name>_BC/N/ORM +
asset.json + preview.png), imported by tools/ue/import_source_art.py and wired into DA_ItemVisuals by
tools/ue/wire_t70_item_visuals.py (the key is the item's row name).

Conventions
- Tools and hand gear (axes, hammer, pickaxe, spears, bow, rod, paddle, brush, spyglass, lamp):
  origin at the middle of the grip, X forward along the handle toward the working end, the
  working edge / face looking +Z. HandOffset in DA_ItemVisuals starts from identity.
- Everything else: origin at the centre of the bounds (pickups simulate physics).
Built on the primitives of stations_real.py (sweep, lathe, blob, sheet, rope, lash, pole, board) with
the same baked vertex-colour pipeline; an extra per-vertex 'Smooth' turns the crusty shader micro
relief off for glass, pearl, wet flesh, polished metal and plastic.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402

import stations_real as st  # noqa: E402
from hero_lib import reset_scene  # noqa: E402
from reef_real import set_scalar, smooth  # noqa: E402
from stations_real import (TAU, SAcc, _cap, bark_col, blob, board, cloth_col, coil, frond_col, lash,  # noqa: E402
                           lathe, leather_col, metal_col, n3, palm_leaflet, pole, rope, rope_col, rot, sheet,
                           station_material, stone_col, sweep, wood_col, xform)
from ue_export import export_asset  # noqa: E402
from wreck_real import WAcc, mix, unit, wrap_faces  # noqa: E402

# ====================================================================== accumulator + material


class IAcc(SAcc):
    """SAcc + a per-vertex 'Smooth' (1 = no crusty micro relief in the shader)."""

    def __init__(self):
        super().__init__()
        self.sm = []
        self.smooth = 0.0

    def add(self, V, F, C, R, B, G, mat=0, UV=None, metal=0.0):
        base = super().add(V, F, C, R, B, G, mat, UV=UV, metal=metal)
        self.sm.append(np.full(len(np.asarray(V).reshape(-1, 3)), float(self.smooth)))
        return base

    def build(self, name, mats):
        o = super().build(name, mats)
        set_scalar(o, np.concatenate(self.sm), "Smooth")
        return o


class smooth_as:
    """with smooth_as(acc, 1.0): parts added inside skip the crusty micro relief."""

    def __init__(self, acc, v):
        self.acc, self.v = acc, v

    def __enter__(self):
        self.old = self.acc.smooth
        self.acc.smooth = self.v

    def __exit__(self, *a):
        self.acc.smooth = self.old


def item_material(name):
    m = station_material(name)
    nt = m.node_tree
    bump = next(n for n in nt.nodes if n.type == "BUMP")
    bump.inputs["Distance"].default_value = 0.0009          # items are small: a finer relief
    src = bump.inputs["Strength"].links[0].from_socket
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = "Smooth"
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(a.outputs["Fac"], inv.inputs[1])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(src, mul.inputs[0])
    nt.links.new(inv.outputs[0], mul.inputs[1])
    nt.links.new(mul.outputs[0], bump.inputs["Strength"])
    return m


def finish_item(acc, name, notes, tex, out, tool=False, ao=0.03, sockets=None):
    mats = [item_material(f"{name}_mat"), item_material(f"{name}_open")]
    o = acc.build(name, mats)
    acc.pack_uv(o, margin=0.002)
    V = np.array([v.co[:] for v in o.data.vertices])
    mn, mx = V.min(0), V.max(0)
    print(f"[Item_{name}] size cm {np.round((mx - mn) * 100, 1).tolist()}  verts {len(V)}")
    note = notes + (" Инструмент: начало координат — середина хвата, X — вперёд к рабочей части, лезвие/боёк смотрит в +Z."
                    if tool else " Начало координат — центр габаритов.")
    res = export_asset(f"Item_{name}", "Items", out_root=out, tex=tex, collision="hull",
                       origin="none" if tool else "centre", material="M_Prop", nanite=True, ao_distance=ao,
                       uv="keep", sockets=sockets, notes=note)
    if os.environ.get("ITEM_ICON_DIR"):
        icon_view(bpy.data.objects[f"SM_Item_{name}"], os.path.join(os.environ["ITEM_ICON_DIR"], f"{name}.png"))
    return res


def icon_view(o, path, res=384):
    """Review render like an inventory icon: orthographic 3/4 view fitted to the object."""
    from mathutils import Vector
    sc = bpy.context.scene
    for ob in list(sc.collection.objects):
        if ob.type in ("LIGHT", "CAMERA"):
            bpy.data.objects.remove(ob)
    for ob in sc.objects:
        if ob.type == "MESH":
            ob.hide_render = ob != o
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 32
    sc.render.resolution_x = sc.render.resolution_y = res
    for kind, e, r in (("SUN", 3.2, (48, 0, 35)), ("SUN", 1.0, (70, 0, 215)), ("SUN", 2.0, (105, 0, 160))):
        ld = bpy.data.lights.new(kind, kind)
        ld.energy = e
        lo = bpy.data.objects.new(kind, ld)
        sc.collection.objects.link(lo)
        lo.rotation_euler = [math.radians(v) for v in r]
    V = np.array([o.matrix_world @ v.co for v in o.data.vertices])
    c = (V.min(0) + V.max(0)) / 2
    d = unit(np.array([0.9, -1.0, 0.75]))
    cam = bpy.data.objects.new("icam", bpy.data.cameras.new("icam"))
    sc.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.location = Vector((c + d * 10).tolist())
    cam.rotation_euler = (Vector(c.tolist()) - cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    M = np.array(cam.matrix_world.inverted())
    Q = (np.c_[V, np.ones(len(V))] @ M.T)[:, :2]
    ext = Q.max(0) - Q.min(0)
    mid = (Q.max(0) + Q.min(0)) / 2
    cam.data.ortho_scale = float(ext.max()) * 1.12
    cam.data.shift_x, cam.data.shift_y = float(mid[0] / cam.data.ortho_scale), float(mid[1] / cam.data.ortho_scale)
    cam.data.clip_end = 100
    sc.camera = cam
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


# ====================================================================== colours


def flat(col, rough, metal=0.0, var=0.08, scale=20.0):
    col = np.asarray(col, float)

    def f(V, N, sd, aux=None):
        k = n3(V, scale, sd, 3)
        c = col[None] * (1 + var * k)[:, None]
        return c, np.full(len(V), rough) + 0.04 * k, np.zeros(len(V)), np.full(len(V), metal)
    return f


def obsidian_col(V, N, sd, aux=None):
    n1 = n3(V, 30, sd, 3)
    n2 = n3(V, 6, sd + 1, 2)
    col = mix((0.035, 0.035, 0.04), (0.09, 0.085, 0.08), smooth(0.25, 0.7, n2) * 0.6)
    col = mix(col, (0.16, 0.15, 0.14), smooth(0.55, 0.85, n1) * 0.4)           # cortex flecks
    return col, 0.10 + 0.08 * smooth(0.3, 0.8, n1), np.zeros(len(V))


def steel_col(rust=0.15, base=(0.56, 0.57, 0.58)):
    return metal_col(base, rust=rust)


def brass_col(V, N, sd, aux=None):
    n1 = n3(V, 12, sd, 3)
    n2 = n3(V, 50, sd + 1, 2)
    col = mix((0.78, 0.60, 0.32), (0.62, 0.46, 0.22), smooth(-0.3, 0.5, n1) * 0.5)
    pat = smooth(0.25, 0.65, n1 + 0.4 * n2) * 0.55                               # verdigris in recesses
    col = mix(col, (0.30, 0.48, 0.40), pat)
    mt = 1 - pat
    return col, 0.32 + 0.1 * n2 + 0.45 * pat, np.zeros(len(V)), mt


def paint_metal(base, chip=0.35, rust=0.4):
    base = np.asarray(base, float)

    def f(V, N, sd, aux=None):
        n1 = n3(V, 9, sd, 3)
        n2 = n3(V, 40, sd + 1, 3)
        c = base[None] * (1 + 0.06 * n1)[:, None]
        ch = smooth(0.35, 0.5, n2 + 0.5 * n1 - (0.5 - chip)) * chip * 2
        ch = np.clip(ch, 0, 1)
        metal = mix((0.55, 0.55, 0.54), (0.42, 0.25, 0.13), smooth(-0.2, 0.4, n1) * rust)
        c = mix(c, metal, ch)
        return c, 0.42 + 0.3 * ch + 0.05 * n2, np.zeros(len(V)), ch * (1 - rust * 0.6)
    return f


# ====================================================================== shapes


def loft(acc, xs, a, b, seed, colfn, cy=None, cz=None, K=36, e=2.0, warp=None, caps=(True, True), mat=0):
    """Rings of ellipses (superellipse exponent e) in the YZ plane along X. a: half-width (Y),
    b: half-height (Z), cy / cz: centre offsets, all (n,). warp(P (n,K,3), X, PHI) -> P."""
    xs = np.asarray(xs, float)
    n = len(xs)
    a = np.broadcast_to(np.asarray(a, float), (n,))
    b = np.broadcast_to(np.asarray(b, float), (n,))
    cy = np.zeros(n) if cy is None else np.broadcast_to(np.asarray(cy, float), (n,))
    cz = np.zeros(n) if cz is None else np.broadcast_to(np.asarray(cz, float), (n,))
    phi = np.linspace(0, TAU, K, endpoint=False)
    c, s = np.cos(phi), np.sin(phi)
    sc = np.sign(c) * np.abs(c) ** (2 / e)
    ss = np.sign(s) * np.abs(s) ** (2 / e)
    X = np.repeat(xs[:, None], K, 1)
    P = np.stack([X, cy[:, None] + a[:, None] * sc[None], cz[:, None] + b[:, None] * ss[None]], -1)
    PHI = np.repeat(phi[None], n, 0)
    if warp is not None:
        P = warp(P, X, PHI)
    ln = np.r_[0, np.cumsum(np.abs(np.diff(xs)))]
    rm = float(np.mean(np.maximum(a, b)))
    Fw, UVw = wrap_faces(n, K, ln, np.r_[phi, TAU] * rm)
    V = list(P.reshape(-1, 3))
    F = [list(f) for f in Fw]
    UV = list(UVw)
    G = np.stack([np.repeat(ln, K), np.tile(phi * rm, n)], -1)
    dx = np.sign(xs[-1] - xs[0])
    if caps[0]:
        _cap(acc, V, F, UV, list(range(K)), P[0].mean(0) - np.array([dx, 0, 0]) * 0.0005, P[0], flip=True)
        G = np.vstack([G, G[:1]])
    if caps[1]:
        _cap(acc, V, F, UV, list(range((n - 1) * K, n * K)), P[-1].mean(0) + np.array([dx, 0, 0]) * 0.0005, P[-1], flip=False)
        G = np.vstack([G, G[-1:]])
    V = np.array(V)
    cen = np.stack([xs, cy, cz], -1)
    cv = np.repeat(cen, K, 0)
    if caps[0]:
        cv = np.vstack([cv, cen[:1] - np.array([dx, 0, 0])])
    if caps[1]:
        cv = np.vstack([cv, cen[-1:] + np.array([dx, 0, 0])])
    Nv = unit(V - cv)
    aux = {"u": np.r_[np.repeat((xs - xs[0]) / (xs[-1] - xs[0] + 1e-9), K), [0.0] * caps[0], [1.0] * caps[1]],
           "phi": np.r_[PHI.ravel(), [0.0] * (caps[0] + caps[1])]}
    col, r, bb, mt = st._cr(colfn(V, Nv, seed, aux))
    acc.add(V, F, col, r, bb, G, mat, UV=UV, metal=mt)
    return V


def blobw(acc, centre, radii, seed, colfn, warp=None, n=24, K=40, amp=0.12, R=np.eye(3), sq=None, facets=0,
          fscale=1.0, flat=None, hard=False):
    """blob() with an optional warp(P_local) applied before rotation (wedges, leaf blades, lumps)."""
    rng = np.random.default_rng(seed)
    th = np.linspace(0, math.pi, n + 2)[1:-1]
    ph = np.linspace(0, TAU, K, endpoint=False)
    TH, PH = np.meshgrid(th, ph, indexing="ij")
    D = np.stack([np.sin(TH) * np.cos(PH), np.sin(TH) * np.sin(PH), np.cos(TH)], -1)
    if sq is not None:
        sx, sz = (sq, sq) if np.isscalar(sq) else sq
        D = np.stack([np.sign(D[..., 0]) * np.abs(np.sin(TH)) ** sz * np.abs(np.cos(PH)) ** sx,
                      np.sign(D[..., 1]) * np.abs(np.sin(TH)) ** sz * np.abs(np.sin(PH)) ** sx,
                      np.sign(D[..., 2]) * np.abs(np.cos(TH)) ** sz], -1)
    off = rng.random(3) * 50
    d = n3(D.reshape(-1, 3) + off, 1.1 * fscale, seed, 4).reshape(n, K)
    d2 = n3(D.reshape(-1, 3) + off, 4.0 * fscale, seed + 1, 3).reshape(n, K)
    rr = 1 + amp * d + amp * 0.25 * d2
    a = np.asarray(radii, float)
    P = D * a * rr[..., None]
    for _ in range(facets):
        nf = unit(rng.normal(size=3))
        dmax = np.max(P.reshape(-1, 3) @ nf)
        cut = dmax * rng.uniform(0.70, 0.88)
        h = P @ nf
        over = np.maximum(h - cut, 0)
        if hard:                                       # flat knapped facet with a slight conchoidal dish
            P = P - nf * (over * (1.0 + 0.0 * over))[..., None]
            q = P - nf * cut
            dish = np.linalg.norm(q - nf * (q @ nf)[..., None], axis=-1)
            P = P - nf * (0.0015 * np.exp(-(dish / (0.4 * float(np.max(a)))) ** 2) * (h > cut))[..., None]
        else:
            P = P - nf * (over - 0.004 * np.log1p(over / 0.004))[..., None] * smooth(0.0, 0.002, over)[..., None]
    if flat is not None:
        zc = -a[2] * flat
        P[..., 2] = np.where(P[..., 2] < zc, zc + (P[..., 2] - zc) * 0.08, P[..., 2])
    if warp is not None:
        P = warp(P)
    P = P @ np.asarray(R).T + np.asarray(centre, float)
    Fw, UVw = wrap_faces(n, K, th * float(np.mean(a)), np.r_[ph, TAU] * float(np.mean(a)))
    V = list(P.reshape(-1, 3))
    F = [list(f) for f in Fw]
    UV = list(UVw)
    G = np.stack([(TH * np.mean(a)).ravel(), (PH * np.mean(a)).ravel()], -1)
    top = P[0].mean(0)
    bot = P[-1].mean(0)
    _cap(acc, V, F, UV, list(range(K)), top, P[0], flip=True)
    _cap(acc, V, F, UV, list(range((n - 1) * K, n * K)), bot, P[-1], flip=False)
    V = np.array(V)
    Nv = unit(V - P.reshape(-1, 3).mean(0))
    col, r, b, mt = st._cr(colfn(V, Nv, seed, None))
    G = np.vstack([G, G[:1], G[-1:]])
    acc.add(V, F, col, r, b, G, 0, UV=UV, metal=mt)
    return V


def outline_sheet(acc, L, wfn, thick, seed, colfn, nu=50, nv=14, zfn=None, R=np.eye(3), t=(0, 0, 0)):
    """Flat-ish sheet along X (0..L) with half-width wfn(u) and height zfn(U, V) (u, v in 0..1 / -1..1)."""
    u = np.linspace(0, 1, nu)
    v = np.linspace(-1, 1, nv)
    U, Vv = np.meshgrid(u, v, indexing="ij")
    W = wfn(U)
    P = np.stack([U * L, Vv * W, zfn(U, Vv) if zfn is not None else 0 * U], -1)
    P = P @ np.asarray(R).T + np.asarray(t, float)
    return sheet(acc, P, thick, seed, colfn)


def handle(acc, x0, x1, R, seed, bark=False, crook=0.008, taper=0.08, colfn=None):
    return pole(acc, (x0, 0, 0), (x1, 0, 0), R, seed, colfn=colfn, bark=bark, knots=True, taper=taper, crook=crook,
                ends=(0.012, 0.0))


def stone_head(acc, c, radii, seed, colfn, edge_axis=2, facets=3, sharp=0.75, hard=False):
    """Wedge-shaped head: thickness (Y) thins toward the +edge_axis end."""
    def warp(P):
        z = P[..., edge_axis] / radii[edge_axis]
        k = 1 - sharp * smooth(-0.3, 1.0, z)
        P = P.copy()
        P[..., 1] *= k
        return P
    return blobw(acc, c, radii, seed, colfn, warp=warp, facets=facets, amp=0.10, hard=hard, n=30, K=48)


# ====================================================================== tools


def build_axe(out, tex, kind="stone"):
    reset_scene()
    acc = IAcc()
    handle(acc, -0.12, 0.38, 0.0165, 101, bark=(kind == "stone"))
    hx = 0.33
    if kind == "stone":
        stone_head(acc, (hx, 0, 0.035), (0.032, 0.022, 0.085), 102, stone_col("basalt"), facets=4)
        lash(acc, (hx, 0, 0.0), (1, 0, 0), 0.018, 0.055, 7, 0.0032, 103, cross=(0, 0, 1))
        name, txt = "axe", "Каменный топор: рукоять из ветки с корой, клиновидное базальтовое тесло с оббитыми гранями, " \
                           "примотано крест-накрест верёвкой."
    elif kind == "obsidian":
        with smooth_as(acc, 1.0):
            stone_head(acc, (hx, 0, 0.038), (0.030, 0.020, 0.090), 112, obsidian_col, facets=9, sharp=0.85, hard=True)
        lash(acc, (hx, 0, 0.0), (1, 0, 0), 0.018, 0.06, 8, 0.0032, 113, cross=(0, 0, 1))
        name, txt = "axe_obsidian", "Обсидиановый топор: стеклянно-чёрное лезвие с раковистыми сколами, обмотка и смола."
    else:
        def warp(P):
            z = P[..., 2] / 0.075
            P = P.copy()
            P[..., 1] *= 1 - 0.82 * smooth(-0.2, 1.0, z)                        # thin toward the bit
            P[..., 0] *= 1 + 0.9 * smooth(0.1, 1.0, z) - 0.25 * smooth(-0.2, -1.0, z)   # flared bit, narrow poll
            return P
        with smooth_as(acc, 0.7):
            blobw(acc, (hx, 0, 0.03), (0.026, 0.017, 0.075), 122, steel_col(0.12), warp=warp, sq=(0.45, 0.6), amp=0.02)
        name, txt = "axe_metal", "Стальной топор: кованый клин с расширенным лезвием и обухом, рукоять из гладкой древесины."
    return finish_item(acc, name, txt, tex, out, tool=True, ao=0.04)


def build_hammer(out, tex):
    reset_scene()
    acc = IAcc()
    handle(acc, -0.11, 0.25, 0.0145, 201, crook=0.004, colfn=wood_col((0.55, 0.42, 0.28), silver=0.1))

    def warp(P):
        z = P[..., 2]
        P = P.copy()
        k = 1 - 0.45 * smooth(-0.01, -0.06, z)                                    # cross peen
        P[..., 1] *= k * (1 - 0.6 * smooth(-0.03, -0.06, z))
        return P
    with smooth_as(acc, 0.6):
        blobw(acc, (0.235, 0, 0.012), (0.019, 0.019, 0.062), 202, steel_col(0.25, (0.45, 0.45, 0.46)), warp=warp,
              sq=(0.35, 0.3), amp=0.015)
    lash(acc, (0.20, 0, 0), (1, 0, 0), 0.0148, 0.02, 3, 0.0022, 203)
    return finish_item(acc, "hammer", "Молоток: кованая стальная головка с бойком (+Z) и узким носком, деревянная "
                       "рукоять с обмоткой под головкой.", tex, out, tool=True)


def build_pickaxe(out, tex):
    reset_scene()
    acc = IAcc()
    handle(acc, -0.16, 0.44, 0.017, 301, crook=0.006, colfn=wood_col((0.52, 0.40, 0.27), silver=0.15))
    z = np.linspace(-0.22, 0.22, 60)
    C = np.stack([0.42 - 0.07 * (z / 0.22) ** 2, 0 * z, z], -1)
    rad = 0.004 + 0.013 * (1 - np.abs(z / 0.22)) ** 0.8
    with smooth_as(acc, 0.5):
        sweep(acc, C, rad, 302, steel_col(0.45, (0.47, 0.47, 0.47)), K=8,
              rfn=lambda S, PHI, P0: -0.25 * np.abs(np.sin(2 * PHI)) * np.interp(S, [0, S.max()], [0.003, 0.003]))
        blobw(acc, (0.42, 0, 0), (0.026, 0.024, 0.03), 303, steel_col(0.45, (0.45, 0.45, 0.45)), sq=0.5, amp=0.03)
    return finish_item(acc, "pickaxe", "Кирка: изогнутая кованая головка с остриём и лопаткой (по Z), насажена на "
                       "деревянную рукоять.", tex, out, tool=True, ao=0.04)


def leaf_blade(acc, x0, L, W, T, seed, colfn, facets=0, smooth_v=0.6):
    """Leaf-shaped blade along +X from x0 (flat in XY, thickness along Z) with a mid ridge."""
    def warp(P):
        u = (P[..., 0] / (L / 2) + 1) / 2
        w = np.sin(np.clip(u, 0, 1) * math.pi) ** 0.55 * (1 - 0.35 * u) + 0.15 * smooth(0.25, 0.0, u)
        P = P.copy()
        P[..., 1] *= w
        P[..., 2] *= w * (0.45 + 0.55 * (1 - np.abs(P[..., 1]) / (W / 2 + 1e-6)))
        return P
    with smooth_as(acc, smooth_v):
        return blobw(acc, (x0 + L / 2, 0, 0), (L / 2, W / 2, T / 2), seed, colfn, warp=warp, facets=facets, amp=0.02,
                     n=30, K=36)


def build_spear(out, tex, kind="metal"):
    reset_scene()
    acc = IAcc()
    handle(acc, -0.85, 1.12, 0.0155, 401, crook=0.01, taper=0.14, bark=False)
    if kind == "metal":
        leaf_blade(acc, 1.08, 0.24, 0.045, 0.008, 402, steel_col(0.2))
        z = np.linspace(1.0, 1.12, 12)
        with smooth_as(acc, 0.5):
            sweep(acc, np.stack([z, 0 * z, 0 * z], -1), np.linspace(0.0175, 0.012, 12), 403, steel_col(0.35), K=20)
        name, txt = "spear_metal", "Стальное копьё ~2,2 м: кованый листовидный наконечник с ребром и втулкой на древке."
    else:
        leaf_blade(acc, 1.06, 0.20, 0.05, 0.010, 412, obsidian_col, facets=10, smooth_v=1.0)
        lash(acc, (1.08, 0, 0), (1, 0, 0), 0.014, 0.06, 9, 0.0026, 413)
        name, txt = "spear_obsidian", "Обсидиановое копьё ~2,2 м: наконечник из обсидиана с раковистыми сколами, " \
                                      "примотан верёвкой к древку."
    lash(acc, (0.0, 0, 0), (1, 0, 0), 0.0158, 0.12, 14, 0.0024, 404, colfn=leather_col())
    return finish_item(acc, name, txt, tex, out, tool=True, ao=0.05, sockets={"Tip": [1.32, 0, 0]})


def build_bow(out, tex):
    reset_scene()
    acc = IAcc()
    z = np.linspace(-0.66, 0.66, 140)
    x = 0.09 * (1 - (z / 0.66) ** 2) - 0.09 + 0.012 * (np.abs(z) / 0.66) ** 3         # slight reflex at the tips
    C = np.stack([x, 0 * z, z], -1)
    rad = 0.0075 + 0.008 * (1 - np.abs(z / 0.66)) ** 0.7 + 0.004 * smooth(0.08, 0.0, np.abs(z))
    sweep(acc, C, rad, 501, wood_col((0.56, 0.40, 0.24), silver=0.05, rough=0.5), K=20,
          rfn=lambda S, PHI, P0: -0.3 * np.abs(np.cos(PHI)) ** 2 * np.interp(S, [0, S.max()], [0.006, 0.006]))
    lash(acc, (0.0, 0, 0), (0, 0, 1), 0.016, 0.10, 12, 0.002, 502, colfn=leather_col((0.30, 0.18, 0.10)))
    tipz = 0.645
    tipx = float(np.interp(tipz, z, x))
    rope(acc, np.array([[tipx - 0.004, 0, -tipz], [tipx - 0.004, 0, tipz]]), 0.0013, 503, K=6, colfn=rope_col((0.75, 0.70, 0.58)))
    for s in (-1, 1):
        lash(acc, (tipx, 0, s * (tipz - 0.004)), (0, 0, 1), 0.007, 0.01, 3, 0.0013, 504 + s, colfn=rope_col((0.75, 0.70, 0.58)))
    return finish_item(acc, "bow", "Лук ~1,3 м: цельная выструганная дуга (+X — спинка, к лучнику — тетива), обмотка "
                       "кожей на рукояти, тетива из скрученного волокна. Хват в начале координат, дуга вдоль Z.",
                       tex, out, tool=True, ao=0.04)


def build_arrow(out, tex):
    reset_scene()
    acc = IAcc()
    x = np.linspace(-0.37, 0.36, 80)
    sweep(acc, np.stack([x, 0 * x, 0 * x], -1), 0.0042, 601, wood_col((0.66, 0.54, 0.38), silver=0.05, rough=0.55), K=12)
    leaf_blade(acc, 0.345, 0.055, 0.018, 0.005, 602, obsidian_col, facets=6, smooth_v=1.0)
    lash(acc, (0.35, 0, 0), (1, 0, 0), 0.0044, 0.016, 5, 0.0011, 603)
    u = np.linspace(0, 1, 24)
    v = np.linspace(0, 1, 6)
    U, Vv = np.meshgrid(u, v, indexing="ij")
    for k in range(3):
        Rk = rot((1, 0, 0), k * TAU / 3 + 0.3)
        h = 0.0005 + 0.010 * np.sin(np.clip(U, 0, 1) * math.pi) ** 0.6 * (0.55 + 0.45 * U)
        P = np.stack([-0.355 + U * 0.10 - Vv * 0.012, 0.0008 * np.sin(U * 9) * Vv, 0.0045 + Vv * h], -1) @ Rk.T
        sheet(acc, P, 0.0006, 604 + k, flat((0.78, 0.74, 0.66) if k else (0.55, 0.22, 0.14), 0.75, var=0.15, scale=60))
    lash(acc, (-0.36, 0, 0), (1, 0, 0), 0.0044, 0.008, 3, 0.0009, 607)
    return finish_item(acc, "arrow", "Стрела ~75 см: древко, обсидиановый наконечник на обмотке, три пера.", tex, out,
                       ao=0.02)


def build_rod(out, tex):
    reset_scene()
    acc = IAcc()
    x = np.linspace(-0.30, 1.55, 220)
    t = (x + 0.30) / 1.85
    C = np.stack([x, 0 * x, 0.06 * t ** 2.2], -1)                             # tip bends up a little
    sweep(acc, C, 0.0125 * (1 - t) + 0.0035 * t, 701, st.bamboo_col(0.2) if hasattr(st, "bamboo_col") else wood_col(), K=16)
    for k, xx in enumerate(np.linspace(0.1, 1.4, 6)):                         # bamboo nodes
        rr = float(np.interp(xx, x, 0.0125 * (1 - t) + 0.0035 * t))
        lash(acc, (xx, 0, float(np.interp(xx, x, C[:, 2]))), (1, 0, 0), rr, 0.004, 2, 0.0016, 702 + k,
             colfn=flat((0.50, 0.44, 0.24), 0.6))
    # line wound on the handle (a hand reel) and the free end with a hook and a float
    lash(acc, (-0.12, 0, 0), (1, 0, 0), 0.0135, 0.09, 30, 0.0012, 710, colfn=flat((0.82, 0.80, 0.72), 0.7))
    tip = C[-1]
    line = np.array([tip, tip + np.array([0.03, 0, -0.10]), tip + np.array([0.04, 0, -0.30])])
    rope(acc, line, 0.0007, 711, K=6, colfn=flat((0.82, 0.80, 0.72), 0.7))
    with smooth_as(acc, 1.0):
        blobw(acc, tip + np.array([0.034, 0, -0.18]), (0.006, 0.006, 0.014), 712, flat((0.85, 0.30, 0.12), 0.4), amp=0.0)
    a = np.linspace(0, 1.25 * math.pi, 20)
    hk = tip + np.array([0.04, 0, -0.30]) + np.stack([0.006 * np.sin(a), 0 * a, -0.012 + 0.006 * np.cos(a) - 0.012 * (a < 0.01)], -1)
    with smooth_as(acc, 0.6):
        sweep(acc, hk, 0.0008, 713, steel_col(0.4), K=6)
    return finish_item(acc, "rod", "Удочка ~1,9 м: бамбуковое удилище с узлами, кончик чуть изогнут, леска намотана "
                       "на рукоять и свисает с кончика с поплавком и крючком.", tex, out, tool=True, ao=0.03,
                       sockets={"Tip": np.round(tip * 100, 1).tolist()})


def build_paddle(out, tex):
    reset_scene()
    acc = IAcc()
    handle(acc, -0.55, 0.78, 0.0165, 801, crook=0.003, taper=0.05, colfn=wood_col((0.56, 0.44, 0.30), silver=0.3))
    lash(acc, (-0.57, 0, 0), (0, 1, 0), 0.012, 0.04, 2, 0.006, 804, colfn=wood_col((0.56, 0.44, 0.30), silver=0.3))

    def warp(P):
        u = (P[..., 0] / 0.27 + 1) / 2
        w = 0.25 + 0.75 * np.sin(np.clip(u * 1.1, 0, 1) * math.pi * 0.5) ** 0.5 - 0.15 * smooth(0.85, 1.0, u)
        P = P.copy()
        P[..., 1] *= w
        P[..., 2] *= 0.5 + 0.5 * (1 - np.abs(P[..., 1]) / 0.08)
        return P
    blobw(acc, (0.98, 0, 0), (0.27, 0.085, 0.011), 802, wood_col((0.56, 0.44, 0.30), silver=0.35), warp=warp,
          sq=(0.5, 1.0), amp=0.02, n=30)
    return finish_item(acc, "paddle", "Весло ~1,6 м: древко с поперечной рукоятью на конце, вытесанная лопасть с "
                       "утолщённым ребром посередине.", tex, out, tool=True, ao=0.04)


def build_paint_brush(out, tex):
    reset_scene()
    acc = IAcc()
    handle(acc, -0.09, 0.16, 0.009, 901, crook=0.006, bark=True)
    rng = np.random.default_rng(902)
    paint = np.array([0.10, 0.55, 0.58])
    for k in range(60):
        a, r = rng.random() * TAU, 0.0075 * math.sqrt(rng.random())
        y0, z0 = r * math.cos(a), r * math.sin(a)
        L = rng.uniform(0.045, 0.06)
        x = np.linspace(0.14, 0.14 + L, 8)
        spread = 1 + 0.6 * ((x - 0.14) / L) ** 1.5
        C = np.stack([x, y0 * spread + rng.normal() * 0.0008 * (x - 0.14) / L, z0 * spread], -1)

        def col(V, N, sd, aux, L=L):
            u = (V[:, 0] - 0.14) / L
            c = mix((0.62, 0.52, 0.34), paint, smooth(0.35, 0.6, u))
            return c, 0.6 - 0.25 * smooth(0.35, 0.6, u), np.zeros(len(V))
        sweep(acc, C, 0.0009, 903 + k, col, K=5)
    lash(acc, (0.142, 0, 0), (1, 0, 0), 0.0085, 0.016, 6, 0.0011, 980)
    return finish_item(acc, "paint_brush", "Кисть с краской: палочка с корой, пучок волокон примотан нитью, кончик "
                       "в бирюзовой краске.", tex, out, tool=True, ao=0.015)


def build_spyglass(out, tex):
    reset_scene()
    acc = IAcc()
    # three draw tubes along Z first, then turned to +X
    start = len(acc.v)
    prof = [(0.0005, -0.12), (0.019, -0.12), (0.021, -0.115), (0.021, -0.10), (0.0205, 0.10), (0.023, 0.105),
            (0.023, 0.125), (0.018, 0.125), (0.0005, 0.12)]
    with smooth_as(acc, 0.8):
        lathe(acc, prof, 1001, brass_col, K=48)
        lathe(acc, [(0.0005, 0.12), (0.0175, 0.12), (0.0175, 0.24), (0.0195, 0.245), (0.0195, 0.255), (0.0005, 0.255)],
              1002, brass_col, K=48)
        lathe(acc, [(0.0005, 0.25), (0.0145, 0.25), (0.0145, 0.33), (0.0165, 0.335), (0.0165, 0.345),
                    (0.012, 0.345), (0.0005, 0.343)], 1003, brass_col, K=48)
        lathe(acc, [(0.0005, -0.124), (0.016, -0.124), (0.0165, -0.121), (0.0005, -0.1205)], 1004,
              flat((0.10, 0.14, 0.15), 0.05, var=0.02), K=48)                      # objective lens
    lathe(acc, [(0.0005, -0.07), (0.0222, -0.07), (0.0222, 0.07), (0.0005, 0.07)], 1005, leather_col((0.30, 0.17, 0.09)),
          K=48)
    xform(acc, start, rot((0, 1, 0), -math.pi / 2))                          # objective (-Z) -> forward (+X)
    return finish_item(acc, "spyglass", "Подзорная труба: три латунных колена с патиной в углублениях, кожаная "
                       "обмотка, объектив смотрит в +X.", tex, out, tool=True, ao=0.03)


def build_dive_lamp(out, tex):
    reset_scene()
    acc = IAcc()
    start = len(acc.v)
    body = paint_metal((0.85, 0.62, 0.08), chip=0.25, rust=0.2)
    with smooth_as(acc, 0.8):
        lathe(acc, [(0.0005, -0.09), (0.026, -0.09), (0.029, -0.085), (0.029, 0.04), (0.038, 0.07), (0.040, 0.095),
                    (0.0005, 0.095)], 1101, body, K=48)
        lathe(acc, [(0.0005, 0.095), (0.041, 0.095), (0.042, 0.11), (0.033, 0.112), (0.0005, 0.106)], 1102,
              flat((0.06, 0.06, 0.06), 0.55), K=48)
        lathe(acc, [(0.0005, 0.104), (0.033, 0.104), (0.033, 0.108), (0.0005, 0.109)], 1103,
              flat((0.70, 0.74, 0.70), 0.05, var=0.02), K=48)                       # lens
    for z in (-0.06, -0.035, -0.01):
        lathe(acc, [(0.0295, z), (0.031, z + 0.004), (0.0295, z + 0.008)], 1104, flat((0.08, 0.08, 0.08), 0.7), K=48)
    xform(acc, start, rot((0, 1, 0), math.pi / 2))
    a = np.linspace(0, TAU, 60)
    loop = np.stack([-0.095 - 0.05 * (1 - np.cos(a)) / 2 * 1.6, 0.03 * np.sin(a), 0 * a - 0.0], -1)
    rope(acc, loop, 0.003, 1105, K=8, colfn=flat((0.12, 0.12, 0.13), 0.8))
    return finish_item(acc, "dive_lamp", "Подводный фонарь: жёлтый крашеный корпус с потёртостями, резиновые кольца "
                       "под пальцы, отражатель и стекло спереди (+X), темляк сзади.", tex, out, tool=True, ao=0.03,
                       sockets={"Light": [11.0, 0, 0]})


# ====================================================================== resources


def build_stick(out, tex):
    reset_scene()
    acc = IAcc()
    pole(acc, (-0.27, 0, 0), (0.27, 0, 0), 0.0135, 1201, bark=True, taper=0.25, crook=0.03, ends=(0.015, 0.02))
    pole(acc, (0.05, 0, 0.004), (0.12, 0.05, 0.02), 0.005, 1202, bark=True, taper=0.5, crook=0.02, ends=(0.0, 0.01))
    return finish_item(acc, "stick", "Палка: сухая ветка с корой, сучок с отломанной веточкой, обрубленные концы.", tex, out)


def build_wood(out, tex):
    reset_scene()
    acc = IAcc()
    board(acc, (-0.30, 0, -0.012), (0.30, 0, -0.012), (0, 0, 1), 0.13, 0.026, 1301,
          colfn=wood_col((0.56, 0.45, 0.32), silver=0.35))
    return finish_item(acc, "wood", "Доска: колотая вдоль волокон, неровные кромки, торцы темнее.", tex, out)


def build_leaves(out, tex):
    reset_scene()
    acc = IAcc()
    x = np.linspace(-0.30, 0.32, 60)
    C = np.stack([x, 0 * x, -0.04 * ((x + 0.3) / 0.62) ** 2 + 0.02], -1)
    sweep(acc, C, 0.006 - 0.004 * (x + 0.3) / 0.62, 1401, frond_col(0.15), K=10)
    rng = np.random.default_rng(1402)
    for k, xx in enumerate(np.linspace(-0.22, 0.30, 18)):
        zz = -0.04 * ((xx + 0.3) / 0.62) ** 2 + 0.02
        for s in (-1, 1):
            L = 0.30 * (1 - 0.6 * ((xx + 0.22) / 0.52) ** 1.5) * rng.uniform(0.9, 1.05)
            palm_leaflet(acc, (xx, s * 0.004, zz), (0.55, s * 1.0, -0.25), (1.0, -0.55 * s, 0.0), L, 0.028,
                         1403 + 2 * k + (s > 0), frond_col(0.1 + 0.25 * rng.random()))
    return finish_item(acc, "leaves", "Пальмовый лист: часть вайи с черешком и двумя рядами поникших листочков.",
                       tex, out)


def build_stone(out, tex):
    reset_scene()
    acc = IAcc()
    blobw(acc, (0, 0, 0), (0.055, 0.042, 0.032), 1501, stone_col("basalt"), amp=0.16, flat=0.7, sq=0.9)
    return finish_item(acc, "stone", "Камень: окатанный тёмный базальтовый голыш с плоским низом.", tex, out)


def build_scrap(out, tex):
    reset_scene()
    acc = IAcc()
    u = np.linspace(0, 1, 40)
    v = np.linspace(-1, 1, 26)
    U, Vv = np.meshgrid(u, v, indexing="ij")
    X = (U - 0.5) * 0.24
    Y = Vv * 0.075 * (1 - 0.15 * np.sin(U * 7))
    Z = 0.04 * np.maximum(U - 0.55, 0) ** 1.2 * 3 + 0.006 * np.sin(Vv * 3 + U * 5) + 0.01 * n3(
        np.stack([X, Y, 0 * X], -1).reshape(-1, 3), 8, 1502, 3).reshape(X.shape)
    with smooth_as(acc, 0.4):
        sheet(acc, np.stack([X, Y, Z], -1), 0.0025, 1503, metal_col((0.50, 0.50, 0.48), rust=0.8))
        x = np.linspace(-0.09, 0.07, 20)
        sweep(acc, np.stack([x, 0.03 + 0 * x, 0.022 + 0.0 * x], -1), 0.013, 1504, metal_col((0.46, 0.46, 0.45), rust=0.6),
              K=24, caps=(False, False), rfn=lambda S, PHI, P0: 0 * S)
        sweep(acc, np.stack([x, 0.03 + 0 * x, 0.022 + 0.0 * x], -1)[::-1], 0.0105, 1505,
              flat((0.18, 0.12, 0.08), 0.9), K=24, caps=(False, False))
        for k, (bx, by) in enumerate(((-0.08, -0.05), (0.06, -0.045), (-0.03, 0.06))):
            blobw(acc, (bx, by, 0.003), (0.006, 0.006, 0.004), 1510 + k, metal_col((0.4, 0.4, 0.4), rust=0.7), sq=(0.25, 1.0),
                  amp=0.0, K=6, n=6)
    return finish_item(acc, "scrap", "Металлолом: ржавый гнутый лист с заклёпками и кусок трубы.", tex, out)


def build_plastic(out, tex):
    reset_scene()
    acc = IAcc()
    start = len(acc.v)
    h = 0.24
    prof = [(0.0005, 0.0), (0.028, 0.0), (0.033, 0.006), (0.034, 0.02), (0.034, 0.14), (0.030, 0.17), (0.016, 0.20),
            (0.0125, 0.215), (0.0125, 0.225), (0.0005, 0.225)]

    def dfn(P, Nr):
        a = np.arctan2(P[:, 1], P[:, 0])
        return (-0.008 * np.exp(-((a - 1.0) ** 2) / 0.3 - ((P[:, 2] - 0.08) ** 2) / 0.002)
                - 0.005 * np.exp(-((a + 2.0) ** 2) / 0.2 - ((P[:, 2] - 0.12) ** 2) / 0.001)
                + 0.0012 * np.sin(P[:, 2] * 180) * smooth(0.02, 0.05, P[:, 2]) * smooth(0.15, 0.12, P[:, 2]))

    def pcol(V, N, sd, aux):
        n1 = n3(V, 15, sd, 3)
        col = mix((0.50, 0.68, 0.74), (0.62, 0.72, 0.70), smooth(-0.4, 0.4, n1))
        col = mix(col, (0.76, 0.74, 0.66), smooth(0.3, 0.7, n3(V, 40, sd + 1, 2)) * 0.45)       # sun-bleached scuffs
        return col, 0.28 + 0.15 * smooth(0.3, 0.7, n1), np.zeros(len(V))
    with smooth_as(acc, 0.85):
        lathe(acc, prof, 1601, pcol, K=48, dfn=dfn)
        lathe(acc, [(0.0005, 0.222), (0.0145, 0.222), (0.0145, 0.238), (0.0005, 0.238)], 1602,
              flat((0.12, 0.30, 0.62), 0.4), K=32, dfn=lambda P, Nr: 0.0005 * np.sin(np.arctan2(P[:, 1], P[:, 0]) * 24))
    xform(acc, start, rot((0, 1, 0), math.pi / 2), (-h / 2, 0, 0))
    return finish_item(acc, "plastic", "Пластик: мятая выцветшая пластиковая бутылка с синей крышкой, лежит на боку.",
                       tex, out)


def build_rope(out, tex):
    reset_scene()
    acc = IAcc()
    coil(acc, (0, 0, 0), 0.085, 0.0065, 5.5, 1701)
    return finish_item(acc, "rope", "Верёвка: бухта трёхпрядной кокосовой верёвки, свободный конец сбоку.", tex, out)


def build_cloth(out, tex):
    reset_scene()
    acc = IAcc()
    for k in range(3):
        u = np.linspace(0, 1, 40)
        v = np.linspace(-1, 1, 30)
        U, Vv = np.meshgrid(u, v, indexing="ij")
        X = (U - 0.5) * 0.26
        Y = Vv * 0.10
        z0 = k * 0.011
        P = np.stack([X, Y, z0 + 0.003 * np.sin(U * 13 + k) * np.cos(Vv * 4) + 0.004 * smooth(0.6, 1.0, np.abs(Vv))
                      - 0.002 * k * smooth(0.8, 1.0, np.abs(Vv))], -1)
        sheet(acc, P, 0.004, 1801 + k, cloth_col((0.74, 0.68, 0.56) if k != 1 else (0.66, 0.60, 0.48), stains=0.6))
    for s in (-1, 1):                                                       # rolled fold edges
        x = np.linspace(-0.13, 0.13, 30)
        sweep(acc, np.stack([x, s * 0.10 + 0 * x, 0.011 + 0 * x], -1), 0.011, 1810 + s, cloth_col(stains=0.6), K=16)
    return finish_item(acc, "cloth", "Ткань: сложенный кусок старой парусины в разводах от воды.", tex, out)


def build_vine(out, tex):
    reset_scene()
    acc = IAcc()
    t = np.linspace(0, TAU * 3.2, 400)
    rr = 0.075 + 0.006 * np.sin(t * 2.3) + 0.004 * np.sin(t * 5.1)
    C = np.stack([rr * np.cos(t), rr * np.sin(t), 0.008 + 0.012 * np.sin(t * 0.5) ** 2 + 0.004 * np.sin(t * 3)], -1)

    def vcol(V, N, sd, aux):
        n1 = n3(V, 30, sd, 3)
        col = mix((0.36, 0.30, 0.16), (0.26, 0.30, 0.14), smooth(-0.3, 0.5, n1))
        return col, 0.7 + 0.08 * n1, np.zeros(len(V))
    sweep(acc, C, 0.0055, 1901, vcol, K=10,
          rfn=lambda S, PHI, P0: 0.0008 * np.sin(S * 260) + 0.0006 * np.cos(3 * PHI + S * 40))
    rng = np.random.default_rng(1902)
    for k in range(7):
        i = rng.integers(20, 380)
        p = C[i]
        d = unit(np.r_[p[:2], 0.0]) + np.array([0, 0, 0.3])
        sd_ = unit(np.cross(d, [0, 0, 1]))
        palm_leaflet(acc, p, d, sd_, rng.uniform(0.05, 0.08), 0.035, 1910 + k, frond_col(0.1))
    return finish_item(acc, "vine", "Лиана: свёрнутый в кольцо гибкий стебель с несколькими листьями.", tex, out)


def build_clay(out, tex):
    reset_scene()
    acc = IAcc()

    def warp(P):
        P = P.copy()
        for (cx, cy, r) in ((0.02, 0.01, 0.018), (-0.025, -0.005, 0.02)):
            d2 = (P[..., 0] - cx) ** 2 + (P[..., 1] - cy) ** 2
            P[..., 2] -= 0.008 * np.exp(-d2 / r ** 2) * (P[..., 2] > 0)
        return P

    def ccol(V, N, sd, aux):
        n1 = n3(V, 20, sd, 3)
        col = mix((0.56, 0.38, 0.26), (0.46, 0.30, 0.20), smooth(-0.4, 0.4, n1))
        return col, 0.5 + 0.15 * n1, np.zeros(len(V))
    with smooth_as(acc, 0.6):
        blobw(acc, (0, 0, 0), (0.06, 0.05, 0.035), 2001, ccol, warp=warp, amp=0.14, flat=0.6)
    return finish_item(acc, "clay", "Глина: влажный ком красной глины с вмятинами от пальцев.", tex, out)


def build_salt(out, tex):
    reset_scene()
    acc = IAcc()
    palm_leaflet(acc, (-0.10, 0, 0.0), (1, 0, 0.05), (0, 1, 0), 0.22, 0.12, 2101, frond_col(0.35))

    def scol(V, N, sd, aux):
        n1 = n3(V, 120, sd, 2)
        col = mix((0.90, 0.89, 0.86), (0.74, 0.73, 0.70), smooth(0.2, 0.7, n1) * 0.6)
        return col, 0.38 + 0.2 * n1, np.zeros(len(V))
    st.heightdisk(acc, 0.05, lambda X, Y, R: 0.028 * np.exp(-(R / 0.03) ** 2) * (1 + 0.15 * np.sin(X * 300) * np.sin(Y * 280)),
                  2102, scol, nr=30, K=72, centre=(0.0, 0.0))
    xform(acc, len(acc.v) - 1, np.eye(3), (0, 0, 0.004))
    rng = np.random.default_rng(2103)
    for k in range(10):
        a, r = rng.random() * TAU, rng.uniform(0.01, 0.05)
        with smooth_as(acc, 0.7):
            blobw(acc, (r * math.cos(a), r * math.sin(a), 0.006 + 0.02 * math.exp(-(r / 0.03) ** 2)),
                  (0.0035, 0.003, 0.003), 2110 + k, scol, sq=0.2, amp=0.0, n=6, K=8, R=rot(rng.normal(size=3), rng.random() * 3))
    return finish_item(acc, "salt", "Морская соль: горка крупных кристаллов на сухом пальмовом листке.", tex, out)


def build_nails(out, tex):
    reset_scene()
    acc = IAcc()
    rng = np.random.default_rng(2201)
    for k in range(6):
        L = rng.uniform(0.07, 0.09)
        a = rng.random() * TAU
        c = np.array([rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03), 0.004 + 0.005 * k])
        d = np.array([math.cos(a), math.sin(a), 0.0])
        x = np.linspace(0, L, 16)
        C = c + d[None] * (x - L / 2)[:, None] + np.array([0, 0, 1.0]) * (0.002 * np.sin(x / L * math.pi))[:, None]
        with smooth_as(acc, 0.3):
            sweep(acc, C, 0.0028 * (1 - 0.85 * (x / L) ** 1.6), 2202 + k, metal_col((0.40, 0.39, 0.38), rust=0.6), K=4)
            blobw(acc, C[0] - d * 0.001, (0.0055, 0.0055, 0.002), 2210 + k, metal_col((0.40, 0.39, 0.38), rust=0.6),
                  amp=0.1, n=8, K=12, R=np.column_stack([unit(np.cross(d, [0, 0, 1])), [0, 0, 1.0], d]))
    return finish_item(acc, "nails", "Гвозди: горсть кованых квадратных гвоздей с плоскими шляпками, в ржавчине.", tex, out)


def build_ingot(out, tex):
    reset_scene()
    acc = IAcc()

    def warp(P):
        P = P.copy()
        top = smooth(-0.3, 1.0, P[..., 2] / 0.022)
        P[..., 0] *= 1 - 0.12 * top
        P[..., 1] *= 1 - 0.22 * top
        return P

    def icol(V, N, sd, aux):
        n1 = n3(V, 25, sd, 3)
        n2 = n3(V, 80, sd + 1, 2)
        col = mix((0.52, 0.52, 0.53), (0.22, 0.21, 0.21), smooth(-0.2, 0.5, n1) * 0.7)        # forge scale
        col = mix(col, (0.45, 0.27, 0.15), smooth(0.4, 0.8, n2) * 0.4)
        mt = 1 - smooth(0.0, 0.6, n1) * 0.6
        return col, 0.45 + 0.25 * smooth(0.0, 0.6, n1), np.zeros(len(V)), mt
    with smooth_as(acc, 0.5):
        blobw(acc, (0, 0, 0), (0.085, 0.034, 0.02), 2301, icol, warp=warp, sq=(0.2, 0.25), amp=0.015)
    return finish_item(acc, "ingot", "Металлический слиток: литой брусок-трапеция с окалиной и пятнами ржавчины.", tex, out)


def build_iron_ore(out, tex):
    reset_scene()
    acc = IAcc()

    def ocol(V, N, sd, aux):
        n1 = n3(V, 14, sd, 3)
        n2 = n3(V, 70, sd + 1, 2)
        col = mix((0.40, 0.22, 0.13), (0.24, 0.16, 0.12), smooth(-0.4, 0.4, n1))
        fl = smooth(0.55, 0.75, n2)
        col = mix(col, (0.30, 0.30, 0.32), fl)
        col = mix(col, (0.62, 0.36, 0.16), smooth(0.3, 0.7, n1) * 0.4)
        return col, 0.85 - 0.45 * fl, np.zeros(len(V)), fl * 0.8
    blobw(acc, (0, 0, 0), (0.055, 0.045, 0.04), 2401, ocol, amp=0.22, facets=6, hard=True, fscale=1.8, n=36, K=56)
    return finish_item(acc, "iron_ore", "Железная руда: тяжёлый бурый камень с ржавыми потёками и блёстками.", tex, out)


def build_obsidian(out, tex):
    reset_scene()
    acc = IAcc()
    with smooth_as(acc, 1.0):
        blobw(acc, (0, 0, 0), (0.06, 0.045, 0.035), 2501, obsidian_col, amp=0.08, facets=11, hard=True, n=40, K=64)
    return finish_item(acc, "obsidian", "Обсидиан: стеклянно-чёрный осколок с острыми раковистыми гранями.", tex, out)


def build_hide(out, tex):
    reset_scene()
    acc = IAcc()

    def fur(V, N, sd, aux):
        n1 = n3(V * np.array([1, 4, 4]), 60, sd, 3)
        n2 = n3(V, 8, sd + 1, 2)
        col = mix((0.42, 0.33, 0.24), (0.25, 0.19, 0.14), smooth(-0.4, 0.4, n1 + 0.5 * n2))
        return col, 0.85, np.zeros(len(V))
    x = np.linspace(-0.17, 0.17, 40)
    sweep(acc, np.stack([x, 0 * x, 0 * x], -1), 0.055, 2601, fur, K=40,
          rfn=lambda S, PHI, P0: 0.004 * np.sin(PHI * 7 + S * 30) + 0.006 * n3(P0, 20, 2602, 2).reshape(S.shape))
    for k, xx in enumerate((-0.10, 0.10)):
        lash(acc, (xx, 0, 0), (1, 0, 0), 0.058, 0.012, 2, 0.003, 2603 + k)
    # loose flap of the skin side
    u = np.linspace(0, 1, 30)
    v = np.linspace(-1, 1, 12)
    U, Vv = np.meshgrid(u, v, indexing="ij")
    P = np.stack([Vv * 0.15, -0.057 - U * 0.06, -U * 0.055 + 0.01 * np.sin(Vv * 5)], -1)
    sheet(acc, P, 0.004, 2610, leather_col((0.62, 0.50, 0.36)))
    return finish_item(acc, "hide", "Шкура: свёрнутая мехом наружу и перевязанная двумя шнурами, край мездрой вверх.",
                       tex, out)


def build_seeds(out, tex):
    reset_scene()
    acc = IAcc()
    palm_leaflet(acc, (-0.07, 0, 0.0), (1, 0, 0.0), (0, 1, 0), 0.15, 0.08, 2701, frond_col(0.5))
    rng = np.random.default_rng(2702)

    def seedc(V, N, sd, aux):
        n1 = n3(V, 200, sd, 2)
        col = mix((0.30, 0.20, 0.12), (0.16, 0.10, 0.06), smooth(-0.3, 0.5, n1))
        return col, 0.4 + 0.1 * n1, np.zeros(len(V))
    for k in range(16):
        a, r = rng.random() * TAU, 0.025 * math.sqrt(rng.random())
        with smooth_as(acc, 0.8):
            blobw(acc, (0.005 + r * math.cos(a), r * math.sin(a), 0.006 + 0.004 * (r < 0.012)), (0.0065, 0.0042, 0.0032),
                  2710 + k, seedc, amp=0.05, n=10, K=14, R=rot((0, 0, 1), rng.random() * TAU))
    return finish_item(acc, "seeds", "Семена: горсть блестящих коричневых семян на сухом листе.", tex, out)


def build_croc_tooth(out, tex):
    reset_scene()
    acc = IAcc()
    t = np.linspace(0, 1, 40)
    C = np.stack([0 * t, 0.012 * t ** 2, -0.035 + t * 0.07], -1)

    def tcol(V, N, sd, aux):
        u = aux["s"] / 0.072
        col = mix((0.62, 0.52, 0.38), (0.90, 0.86, 0.74), smooth(0.2, 0.5, u))
        col = mix(col, (0.45, 0.36, 0.26), smooth(0.08, 0.0, u))
        return col, 0.35 - 0.1 * smooth(0.3, 0.9, u), np.zeros(len(V))
    with smooth_as(acc, 0.8):
        sweep(acc, C, 0.0095 * (1 - t ** 1.4) + 0.0005, 2801, tcol, K=24,
              rfn=lambda S, PHI, P0: -0.0012 * np.abs(np.sin(PHI)) - 0.0004 * np.cos(9 * PHI))
    a = np.linspace(0, TAU, 50)
    loop = np.stack([0.004 * np.sin(a) * 0, 0.02 * np.sin(a), -0.03 - 0.03 * (1 - np.cos(a)) / 2], -1)
    rope(acc, loop + np.array([0, 0, 0.004]), 0.0016, 2802, K=6, colfn=leather_col((0.30, 0.18, 0.10)))
    return finish_item(acc, "croc_tooth", "Зуб солёного крокодила: изогнутый конический клык цвета слоновой кости с "
                       "тёмным корнем на кожаном шнурке.", tex, out, ao=0.01)


def build_grouper_scale(out, tex):
    reset_scene()
    acc = IAcc()
    u = np.linspace(0, 1, 40)
    v = np.linspace(0, TAU, 60)

    def gcol(V, N, sd, aux):
        uv = aux["uv"]
        r = np.hypot(V[:, 0] + 0.012, V[:, 1])
        ring = 0.5 + 0.5 * np.sin(r * 4200)
        col = mix((0.62, 0.58, 0.50), (0.80, 0.78, 0.72), ring * 0.4)
        col = mix(col, (0.38, 0.32, 0.26), smooth(0.014, 0.025, V[:, 0]) * 0.8)       # exposed pigmented field
        col = mix(col, (0.70, 0.78, 0.80), smooth(0.5, 0.9, n3(V, 80, sd, 2)) * 0.25)  # sheen
        return col, 0.3 + 0.1 * ring, np.zeros(len(V))
    u = np.linspace(0, 1, 90)
    U, Vv = np.meshgrid(u, np.linspace(-1, 1, 70), indexing="ij")
    X = (U - 0.5) * 0.055
    W = 0.026 * np.sqrt(np.clip(1 - ((U - 0.45) / 0.55) ** 2, 0, 1)) + 0.002
    Y = Vv * W
    Z = -0.003 * (X / 0.03) ** 2 - 0.003 * (Y / 0.026) ** 2 + 0.00008 * np.sin(np.hypot(X + 0.012, Y) * 4200)
    Z += 0.00012 * np.sin(np.arctan2(Y, X + 0.012) * 26) * smooth(0.012, 0.025, X)      # radii on the exposed field
    with smooth_as(acc, 0.8):
        sheet(acc, np.stack([X, Y, Z], -1), 0.0007, 2901, gcol)
    return finish_item(acc, "grouper_scale", "Чешуя каменного групера: крупная овальная чешуйка с концентрическими "
                       "кольцами роста, перламутровый отлив, тёмный свободный край.", tex, out, ao=0.005)


def build_turtle_shell(out, tex):
    reset_scene()
    acc = IAcc()
    rng = np.random.default_rng(3001)
    cells = np.array([[0, 0], [0.09, 0], [-0.09, 0], [0.16, 0], [-0.15, 0]] +
                     [[x, s * 0.09] for x in (-0.12, -0.04, 0.04, 0.12) for s in (-1, 1)] +
                     [[0.2 * math.cos(a), 0.15 * math.sin(a)] for a in np.linspace(0, TAU, 24, endpoint=False)])

    def tcol(V, N, sd, aux):
        d = np.linalg.norm(V[:, None, :2] - cells[None], axis=-1)
        ds = np.sort(d, 1)
        edge = smooth(0.006, 0.0, ds[:, 1] - ds[:, 0])
        idx = np.argmin(d, 1)
        n1 = n3(V, 30, sd, 3)
        rad = np.linalg.norm(V[:, :2] - cells[idx], axis=1)
        flame = 0.5 + 0.5 * np.sin(np.arctan2(V[:, 1] - cells[idx, 1], V[:, 0] - cells[idx, 0]) * 5 + rad * 80 + n1 * 3)
        col = mix((0.52, 0.30, 0.12), (0.18, 0.10, 0.05), smooth(0.3, 0.8, flame) * 0.8)
        col = mix(col, (0.78, 0.58, 0.28), smooth(0.85, 1.0, flame) * 0.5)
        col = mix(col, (0.12, 0.08, 0.05), edge * 0.8)
        under = smooth(0.0, -0.6, N[:, 2])
        col = mix(col, (0.80, 0.70, 0.50), under)
        return col, 0.35 + 0.2 * edge + 0.3 * under, np.zeros(len(V))

    def warp(P):
        P = P.copy()
        P[..., 2] = np.where(P[..., 2] < 0, P[..., 2] * 0.15, P[..., 2])
        P[..., 0] *= 1 + 0.08 * smooth(0, -0.2, P[..., 0])
        P[..., 2] += 0.004 * np.sin(np.abs(P[..., 1]) * 60) * (P[..., 2] > 0)
        return P
    with smooth_as(acc, 0.6):
        blobw(acc, (0, 0, 0), (0.22, 0.17, 0.085), 3002, tcol, warp=warp, amp=0.03, n=40, K=72)
    return finish_item(acc, "turtle_shell", "Черепаший панцирь: выпуклый карапакс с роговыми щитками в янтарно-бурых "
                       "разводах (как у бисы), светлый низ.", tex, out, ao=0.04)


def build_pearl(out, tex):
    reset_scene()
    acc = IAcc()

    def pcol(V, N, sd, aux):
        n1 = n3(V, 400, sd, 3)
        col = mix((0.93, 0.91, 0.87), (0.92, 0.84, 0.84), smooth(-0.3, 0.6, n1) * 0.5)
        col = mix(col, (0.84, 0.88, 0.90), smooth(0.4, 0.9, n3(V, 150, sd + 1, 2)) * 0.4)
        return col, 0.12 + 0.03 * n1, np.zeros(len(V))
    with smooth_as(acc, 1.0):
        blobw(acc, (0, 0, 0), (0.0062, 0.006, 0.0058), 3101, pcol, amp=0.03, n=30, K=48)
    return finish_item(acc, "pearl", "Жемчужина ~12 мм: почти круглая, молочно-белая с розовым и серебристым отливом.",
                       tex, out, ao=0.002)


def oyster_valve(acc, c, L, W, H, seed, top=True, R=np.eye(3)):
    def warp(P):
        P = P.copy()
        r = np.hypot(P[..., 0] / L, P[..., 1] / W)
        P[..., 2] = np.where(P[..., 2] > 0, P[..., 2] * (1 if top else 0.25), P[..., 2] * (0.25 if top else 1))
        P[..., 2] += 0.0015 * np.sin(r * 40) * smooth(0.2, 0.9, r)                 # growth lamellae
        P[..., 0] += 0.004 * np.sin(np.arctan2(P[..., 1], P[..., 0]) * 7) * smooth(0.6, 1.0, r)
        return P

    def ocol(V, N, sd, aux):
        n1 = n3(V, 40, sd, 3)
        n2 = n3(V, 9, sd + 1, 2)
        col = mix((0.52, 0.49, 0.44), (0.34, 0.31, 0.30), smooth(-0.3, 0.5, n1))
        col = mix(col, (0.40, 0.30, 0.38), smooth(0.2, 0.6, n2) * 0.35)
        col = mix(col, (0.80, 0.78, 0.72), smooth(0.45, 0.8, n1) * 0.4)
        return col, 0.82, np.zeros(len(V))
    blobw(acc, c, (L, W, H), seed, ocol, warp=warp, amp=0.12, R=R)


def build_oyster(out, tex):
    reset_scene()
    acc = IAcc()
    oyster_valve(acc, (0, 0, 0.004), 0.05, 0.035, 0.010, 3201, top=True)
    oyster_valve(acc, (0, 0, -0.004), 0.052, 0.037, 0.016, 3202, top=False)
    return finish_item(acc, "oyster", "Устрица: закрытая раковина из двух створок со слоистыми пластинами роста, "
                       "серо-бурая с лиловыми пятнами.", tex, out, ao=0.01)


def build_octopus_ink(out, tex):
    reset_scene()
    acc = IAcc()

    def glass(V, N, sd, aux):
        n1 = n3(V, 30, sd, 2)
        col = mix((0.03, 0.03, 0.06), (0.10, 0.12, 0.20), smooth(0.0, 0.6, N[:, 2]) * 0.4 + 0.1 * smooth(0.3, 0.8, n1))
        return col, 0.06, np.zeros(len(V))
    with smooth_as(acc, 1.0):
        lathe(acc, [(0.0005, 0.0), (0.020, 0.0), (0.023, 0.006), (0.023, 0.07), (0.012, 0.085), (0.010, 0.095),
                    (0.0115, 0.10), (0.0005, 0.10)], 3301, glass, K=48)
    lathe(acc, [(0.0005, 0.096), (0.0095, 0.096), (0.0105, 0.118), (0.0005, 0.120)], 3302,
          flat((0.62, 0.48, 0.32), 0.85, var=0.15, scale=80), K=24)
    lash(acc, (0, 0, 0.09), (0, 0, 1), 0.0102, 0.006, 3, 0.0012, 3303)
    xform(acc, 0, np.eye(3), (0, 0, -0.06))
    return finish_item(acc, "octopus_ink", "Чернила гигантского осьминога: стеклянный пузырёк с чёрно-синими "
                       "чернилами, пробка и обвязка шнуром.", tex, out, ao=0.01)


def build_bandage(out, tex):
    reset_scene()
    acc = IAcc()
    bc = cloth_col((0.86, 0.83, 0.75), stains=0.25)
    lathe(acc, [(0.012, -0.03), (0.030, -0.03), (0.0315, -0.028), (0.0315, 0.028), (0.030, 0.03), (0.012, 0.03),
                (0.012, -0.03)], 3401, bc, K=64,
          dfn=lambda P, Nr: 0.0004 * np.sin(P[:, 2] * 400))
    u = np.linspace(0, 1, 30)
    v = np.linspace(-1, 1, 10)
    U, Vv = np.meshgrid(u, v, indexing="ij")
    a = -U * 1.2
    P = np.stack([0.0318 * np.cos(a) + U * 0.05, 0.0318 * np.sin(a) * 0 - U * 0.0 + 0.0318 * np.sin(-U * 0.0),
                  Vv * 0.029], -1)
    P = np.stack([0.032 + U * 0.07, -0.012 * U ** 2, Vv * 0.029 * (1 - 0.1 * U)], -1)
    P[..., 0] = 0.032 * np.cos(-U * 0.6) + U * 0.06
    P[..., 1] = 0.032 * np.sin(-U * 0.6) * 0.3 - 0.02 * U
    sheet(acc, P + np.array([0, 0, 0]), 0.0015, 3402, bc)
    xform(acc, 0, rot((1, 0, 0), math.pi / 2))
    return finish_item(acc, "bandage", "Бинт: скатанный рулон чистой ткани, конец размотан.", tex, out, ao=0.01)


def build_splint(out, tex):
    reset_scene()
    acc = IAcc()
    for k, y in enumerate((-0.018, 0.018)):
        board(acc, (-0.15, y, -0.004), (0.15, y, -0.004), (0, 0, 1), 0.025, 0.008, 3501 + k,
              colfn=wood_col((0.62, 0.50, 0.36), silver=0.2))
    for k, x in enumerate((-0.09, 0.0, 0.09)):
        rope(acc, np.array([[x - 0.001, -0.04, 0.0], [x, 0.0, 0.0066], [x + 0.001, 0.04, 0.0]]), 0.0055, 3510 + k, K=10,
             colfn=cloth_col((0.84, 0.80, 0.72), stains=0.3))
        lash(acc, (x, 0, 0), (1, 0, 0), 0.031, 0.022, 3, 0.0024, 3520 + k, colfn=cloth_col((0.84, 0.80, 0.72), stains=0.3))
    return finish_item(acc, "splint", "Шина: две выструганные дощечки, связанные полосками ткани.", tex, out, ao=0.01)


# ====================================================================== gear


def build_air_tank(out, tex):
    reset_scene()
    acc = IAcc()
    pc = paint_metal((0.82, 0.62, 0.10), chip=0.3, rust=0.5)
    with smooth_as(acc, 0.7):
        lathe(acc, [(0.0005, 0.0), (0.06, 0.0), (0.085, 0.012), (0.09, 0.04), (0.09, 0.52), (0.08, 0.57), (0.05, 0.605),
                    (0.022, 0.62), (0.0005, 0.62)], 3601, pc, K=64,
              dfn=lambda P, Nr: -0.002 * np.exp(-((np.arctan2(P[:, 1], P[:, 0]) - 1.0) ** 2) / 0.05 - ((P[:, 2] - 0.3) ** 2) / 0.002))
        lathe(acc, [(0.0005, 0.615), (0.017, 0.615), (0.017, 0.665), (0.0005, 0.665)], 3602, brass_col, K=32)
        blobw(acc, (0.03, 0, 0.645), (0.022, 0.012, 0.012), 3603, brass_col, sq=0.4, amp=0.0)
        lathe(acc, [(0.0005, 0.0), (0.016, 0.0), (0.016, 0.01), (0.022, 0.014), (0.022, 0.024), (0.0005, 0.024)], 3604,
              flat((0.10, 0.10, 0.10), 0.6), K=32)
    start = len(acc.v)
    xform(acc, start - 1, rot((0, 1, 0), math.pi / 2), (0.045, 0, 0.665))
    # print-like band
    lathe(acc, [(0.0905, 0.36), (0.0905, 0.40)], 3605, flat((0.10, 0.10, 0.10), 0.5), K=64)
    xform(acc, 0, np.eye(3), (0, 0, -0.33))
    return finish_item(acc, "air_tank", "Воздушный баллон: жёлтый стальной баллон ~65 см со сколами краски и "
                       "ржавчиной, латунный вентиль с маховиком, чёрная полоса.", tex, out, ao=0.05)


def build_flippers(out, tex):
    reset_scene()
    acc = IAcc()

    def rub(base):
        base = np.asarray(base, float)

        def f(V, N, sd, aux):
            n1 = n3(V, 40, sd, 2)
            col = base[None] * (1 + 0.08 * n1)[:, None]
            col = mix(col, (0.55, 0.55, 0.50), smooth(0.5, 0.85, n3(V, 12, sd + 1, 2)) * 0.25)   # salt residue
            return col, 0.55 + 0.05 * n1, np.zeros(len(V))
        return f
    for k, y in enumerate((-0.075, 0.075)):
        u = np.linspace(0, 1, 50)
        v = np.linspace(-1, 1, 20)
        U, Vv = np.meshgrid(u, v, indexing="ij")
        W = 0.045 + 0.055 * smooth(0.25, 1.0, U) - 0.012 * smooth(0.9, 1.0, U) * (1 - Vv ** 2)
        X = U * 0.42 - 0.12
        Z = 0.012 * (1 - U) + 0.006 * Vv ** 2 * U - 0.01 * U ** 2
        P = np.stack([X, y + Vv * W, Z + 0.002 * np.sin(Vv * 3)], -1)
        with smooth_as(acc, 0.7):
            sheet(acc, P, 0.004 + 0.0, 3701 + k, rub((0.10, 0.28, 0.48)))
            for s in (-1, 1):
                x = np.linspace(-0.08, 0.28, 30)
                uu = (x + 0.12) / 0.42
                w = 0.045 + 0.055 * smooth(0.25, 1.0, uu)
                sweep(acc, np.stack([x, y + s * (w - 0.004), 0.012 * (1 - uu) - 0.01 * uu ** 2 + 0.006 * uu], -1),
                      0.0045 * (1 - 0.6 * uu), 3710 + 2 * k + (s > 0), rub((0.06, 0.06, 0.07)), K=10)
            blobw(acc, (-0.05, y, 0.03), (0.09, 0.045, 0.03), 3720 + k, rub((0.06, 0.06, 0.07)), amp=0.03, flat=0.3,
                  warp=lambda P: P * np.array([1, 1, 1]) + np.array([0, 0, 1]) * (-0.6 * np.maximum(P[..., 0:1], 0) * 0.3))
    return finish_item(acc, "flippers", "Ласты: пара — чёрные калоши и синие лопасти с рёбрами по краям, следы соли.",
                       tex, out, ao=0.03)


def map_col(V, N, sd, aux):
    uv = aux["uv"]
    u, v = uv[:, 0], uv[:, 1]
    n1 = n3(V, 20, sd, 3)
    col = mix((0.84, 0.76, 0.58), (0.74, 0.64, 0.46), smooth(-0.3, 0.5, n1))
    col = mix(col, (0.55, 0.42, 0.28), smooth(0.4, 0.75, n3(V, 5, sd + 1, 2)) * 0.5)
    P2 = np.stack([u * 9, v * 9, 0 * u + 3], -1)
    land = n3(P2, 1.0, 77, 4) - 0.25
    coast = smooth(0.06, 0.0, np.abs(land))
    col = mix(col, (0.62, 0.66, 0.46), smooth(0.0, 0.04, land) * 0.55)                  # islands tinted
    col = mix(col, (0.48, 0.62, 0.64), smooth(0.0, -0.3, land) * 0.25)                  # sea wash
    col = mix(col, (0.18, 0.13, 0.09), coast * 0.85)
    route = smooth(0.004, 0.0, np.abs(v - 0.09 - 0.03 * np.sin(u * 20))) * (np.sin(u * 260) > 0) * (u > 0.03) * (u < 0.2)
    col = mix(col, (0.55, 0.10, 0.06), route)
    xm = np.minimum(np.abs((u - 0.2) - (v - 0.12)), np.abs((u - 0.2) + (v - 0.12)))
    col = mix(col, (0.60, 0.08, 0.05), smooth(0.003, 0.001, xm) * (np.hypot(u - 0.2, v - 0.12) < 0.012))
    cr = np.hypot(u - 0.04, v - 0.04)
    col = mix(col, (0.20, 0.14, 0.10), smooth(0.0015, 0.0, np.abs(cr - 0.018)) + smooth(0.0012, 0.0, np.abs(u - 0.04)) *
              (cr < 0.025) + smooth(0.0012, 0.0, np.abs(v - 0.04)) * (cr < 0.025))
    return col, 0.88, np.zeros(len(V))


def build_map(out, tex):
    reset_scene()
    acc = IAcc()
    W, H = 0.25, 0.18
    nu, nv = 70, 50
    u = np.linspace(0, 1, nu)
    v = np.linspace(0, 1, nv)
    U, Vv = np.meshgrid(u, v, indexing="ij")
    # flat sheet that rolls up at the right end (a scroll left half open)
    s = U * (W + 0.10)
    X = np.where(s < W, s, W + 0.016 * np.sin((s - W) / 0.016))
    Z = np.where(s < W, 0.0015 * np.sin(Vv * 7) * smooth(0.8, 1.0, U), 0.016 - 0.016 * np.cos((s - W) / 0.016))
    rr = 1 - 0.25 * (s - W) / 0.10 * (s > W)
    X = np.where(s < W, X, W + (X - W) * rr)
    Z = np.where(s < W, Z, 0.016 + (Z - 0.016) * rr)
    P = np.stack([X - W / 2, Vv * H - H / 2, Z + 0.003 * np.sin(U * 11) * (s < W)], -1)
    sheet(acc, P, 0.0008, 3801, map_col)
    rope(acc, np.array([[W / 2 + 0.01, -H / 2 - 0.03, 0.002], [W / 2 + 0.004, -H / 2 + 0.02, 0.034],
                        [W / 2 + 0.006, H / 2 - 0.02, 0.034], [W / 2 + 0.02, H / 2 + 0.03, 0.0]]), 0.0018, 3802, K=6)
    return finish_item(acc, "map", "Карта: лист потёртого пергамента, правый край свёрнут в трубку; острова, курс "
                       "пунктиром, крестик и роза ветров, шнурок.", tex, out, ao=0.02)


def build_canoe_item(out, tex):
    old = st.finish

    def redirect(acc, name, notes, tex_, out_, **kw):
        return finish_item(acc, "canoe", notes, tex_, out_, ao=0.3)
    st.finish = redirect
    try:
        IAcc_orig = st.SAcc
        st.SAcc = IAcc
        return st.build_canoe(out, tex)
    finally:
        st.finish = old
        st.SAcc = IAcc_orig


# ====================================================================== food: fish


FISH_US = np.array([0.0, 0.05, 0.14, 0.28, 0.44, 0.60, 0.72, 0.83, 0.92, 0.97, 1.0])
FISH_H = np.array([0.10, 0.11, 0.20, 0.52, 0.85, 1.0, 0.97, 0.84, 0.58, 0.30, 0.04])
FISH_W = np.array([0.22, 0.22, 0.30, 0.55, 0.82, 1.0, 1.0, 0.92, 0.72, 0.42, 0.05])


def fish_col(kind):
    def f(V, N, sd, aux):
        u = aux["u"] if aux is not None and "u" in aux else np.full(len(V), 0.5)
        z = N[:, 2]
        n1 = n3(V, 60, sd, 3)
        n2 = n3(V, 12, sd + 1, 2)
        if kind in ("raw", "lion"):
            back = (0.20, 0.30, 0.33) if kind == "raw" else (0.62, 0.20, 0.12)
            side = (0.70, 0.73, 0.74) if kind == "raw" else (0.86, 0.80, 0.72)
            col = mix(side, back, smooth(-0.1, 0.6, z))
            col = mix(col, (0.92, 0.92, 0.90), smooth(-0.3, -0.8, z))
            if kind == "raw":
                col = mix(col, (0.62, 0.70, 0.40), smooth(0.4, 0.8, n2) * 0.15 * smooth(0.0, 0.5, z))
                col = mix(col, (0.18, 0.24, 0.26), (np.sin(V[:, 0] * 160 + V[:, 2] * 40) > 0.6) * smooth(0.2, 0.6, z) * 0.5)
            else:
                band = np.sin(V[:, 0] * 75 + 0.6 * np.sin(V[:, 2] * 40)) > 0.15
                col = mix(col, (0.56, 0.14, 0.08), band * 0.85)
            col = mix(col, col * 0.6, smooth(0.008, 0.0, np.abs(u - 0.83)) * smooth(-0.6, 0.2, z))   # gill cover edge
            r = 0.28 + 0.05 * n1
        elif kind == "cooked":
            col = mix((0.62, 0.40, 0.18), (0.46, 0.24, 0.08), smooth(-0.4, 0.5, n2))
            col = mix(col, (0.80, 0.62, 0.34), smooth(-0.2, -0.8, z) * 0.6)
            grill = (np.abs(np.sin((V[:, 0] + V[:, 2] * 0.6) * 95)) > 0.92) * smooth(-0.2, 0.3, np.abs(N[:, 1]) - 0.5)
            char = smooth(0.35, 0.75, n1 + 0.3 * n2)
            col = mix(col, (0.10, 0.06, 0.03), np.clip(grill * 0.85 + char * 0.6, 0, 1))
            r = 0.55 + 0.1 * n1
        else:                                                     # dried / salted
            col = mix((0.52, 0.44, 0.32), (0.36, 0.28, 0.20), smooth(-0.4, 0.5, n2))
            col = mix(col, (0.62, 0.58, 0.50), smooth(-0.2, -0.8, z) * 0.5)
            if kind == "salted":
                col = mix(col, (0.90, 0.89, 0.85), smooth(0.15, 0.55, n1 + 0.4 * n2) * 0.85)
            r = 0.75 + 0.1 * n1
        eye = smooth(0.006, 0.003, np.hypot(V[:, 0] - aux.get("eye_x", 9), np.abs(V[:, 1]) * 0 + V[:, 2] - aux.get("eye_z", 9))) \
            if aux is not None and "eye_x" in aux else 0 * u
        return col, r, np.zeros(len(V))
    return f


def fish_fin(acc, P0, d_len, d_out, L, H, seed, colfn, nu=16, nv=8, fork=0.0, thick=0.0012):
    """Thin fin sheet from the base line P0 + t*d_len (t in 0..1, length L) outwards along d_out with height
    H(t); fork > 0 notches the middle of the outer edge (tail)."""
    t = np.linspace(0, 1, nu)
    v = np.linspace(0, 1, nv)
    T, Vv = np.meshgrid(t, v, indexing="ij")
    h = H(T)
    if fork > 0:
        h = h * (1 - fork * np.exp(-((T - 0.5) / 0.16) ** 2))
    P = (np.asarray(P0, float) + np.asarray(d_len, float) * (T * L)[..., None]
         + np.asarray(d_out, float) * (Vv * h)[..., None]
         + np.array([0, 1.0, 0]) * (0.0006 * np.sin(T * 40) * Vv)[..., None])
    sheet(acc, P, thick, seed, colfn)


def fin_col(base, rays=(0.0, 0.0, 0.0), alpha=0.5):
    base = np.asarray(base, float)

    def f(V, N, sd, aux):
        n1 = n3(V, 40, sd, 2)
        uv = aux["uv"]
        ray = np.abs(np.sin(uv[:, 0] * 900)) > 0.85
        col = mix(base[None] * (1 + 0.08 * n1)[:, None], rays, ray * alpha)
        return col, 0.35, np.zeros(len(V))
    return f


def fish(acc, L, seed, kind="raw", H=None, W=None, bend=0.0):
    H = H or 0.22 * L
    W = W or 0.085 * L
    k = 0.6 if kind in ("dried", "salted") else 1.0
    xs = -L / 2 + FISH_US * L
    xs_f = np.linspace(xs[0], xs[-1], 60)
    hb = np.interp(xs_f, xs, FISH_H) * H / 2
    wa = np.interp(xs_f, xs, FISH_W) * W / 2 * k
    uu = (xs_f + L / 2) / L
    cz = -0.08 * H * np.sin(uu * math.pi) + 0.02 * H

    def warp(P, X, PHI):
        P = P.copy()
        P[..., 1] += bend * L * ((X + L / 2) / L - 0.5) ** 2
        if kind in ("dried", "salted"):
            P[..., 1] += 0.0015 * np.sin(X * 120 + P[..., 2] * 90)       # shrivelled skin
        return P
    with smooth_as(acc, 0.6 if kind in ("raw", "lion") else 0.0):
        V = loft(acc, xs_f, wa, hb, seed, fish_col("lion" if kind == "lion" else kind), cz=cz, K=40, e=2.2, warp=warp)
    fcol = {"raw": fin_col((0.50, 0.56, 0.58), (0.3, 0.35, 0.38)), "lion": fin_col((0.85, 0.70, 0.62), (0.55, 0.12, 0.08), 0.9),
            "cooked": fin_col((0.36, 0.20, 0.08), (0.12, 0.07, 0.03)), "dried": fin_col((0.42, 0.34, 0.24), (0.3, 0.24, 0.16)),
            "salted": fin_col((0.62, 0.58, 0.50), (0.85, 0.85, 0.82))}[kind]
    x0 = xs[0]
    # tail
    t = np.linspace(-1, 1, 20)
    tv = np.linspace(0, 1, 10)
    T, Vv = np.meshgrid(t, tv, indexing="ij")
    span = 0.32 * H if kind != "lion" else 0.28 * H
    reach = 0.20 * L * (1 - 0.55 * np.exp(-(T / 0.35) ** 2)) * (1 if kind != "dried" else 0.85)
    P = np.stack([x0 + 0.01 * L - Vv * reach, 0.0005 * np.sin(T * 6) * Vv, T * span * (0.35 + 0.65 * Vv) + 0.01 * H], -1)
    sheet(acc, P, 0.0012, seed + 2, fcol)
    # dorsal, anal, pectorals
    top = lambda x: float(np.interp(x, xs_f, cz + hb))
    bot = lambda x: float(np.interp(x, xs_f, cz - hb))
    dx0, dx1 = -0.20 * L, 0.18 * L
    t = np.linspace(0, 1, 24)
    tv = np.linspace(0, 1, 8)
    T, Vv = np.meshgrid(t, tv, indexing="ij")
    xx = dx0 + T * (dx1 - dx0)
    base = np.array([top(x) for x in xx[:, 0]])[:, None] - 0.003
    hh = (0.18 * H * (0.4 + 0.6 * np.sin(T * math.pi) ** 0.5) if kind != "lion" else 0.55 * H * (0.6 + 0.4 * np.sin(T * 9) ** 2))
    P = np.stack([xx - Vv * 0.03 * L, 0 * xx, base + Vv * hh], -1)
    sheet(acc, P, 0.0012, seed + 3, fcol)
    ax0, ax1 = -0.30 * L, -0.12 * L
    xx = ax0 + T * (ax1 - ax0)
    base = np.array([bot(x) for x in xx[:, 0]])[:, None] + 0.003
    P = np.stack([xx - Vv * 0.03 * L, 0 * xx, base - Vv * 0.12 * H * np.sin(T * math.pi) ** 0.5], -1)
    sheet(acc, P, 0.0012, seed + 4, fcol)
    for s in (-1, 1):
        xp = 0.26 * L
        w = float(np.interp(xp, xs_f, wa))
        pl = 0.16 * L if kind != "lion" else 0.42 * L
        fish_fin(acc, (xp, s * (w - 0.001), float(np.interp(xp, xs_f, cz)) - 0.25 * H / 2), (0, 0, 1), unit(np.array([-1, s * 0.5, -0.3])),
                 0.08 * H if kind != "lion" else 0.3 * H, lambda T: pl * (0.6 + 0.4 * np.sin(T * math.pi)), seed + 5 + s,
                 fcol if kind != "lion" else fin_col((0.85, 0.70, 0.62), (0.55, 0.12, 0.08), 0.9))
        # eye
        xe = 0.40 * L
        we = float(np.interp(xe, xs_f, wa)) * 0.92
        ze = float(np.interp(xe, xs_f, cz)) + 0.18 * H / 2
        ecol = flat((0.03, 0.03, 0.03), 0.05) if kind in ("raw", "lion") else flat((0.75, 0.72, 0.62), 0.5)
        with smooth_as(acc, 1.0):
            blobw(acc, (xe, s * we, ze), (0.045 * H, 0.012 * H, 0.045 * H), seed + 9 + s, ecol, amp=0.0, n=10, K=16)
            if kind in ("raw", "lion"):
                blobw(acc, (xe, s * (we - 0.0006), ze), (0.06 * H, 0.010 * H, 0.06 * H), seed + 12 + s,
                      flat((0.80, 0.70, 0.40), 0.2), amp=0.0, n=10, K=16)
    if kind == "lion":                                             # venomous spines
        for i, xx in enumerate(np.linspace(-0.15 * L, 0.20 * L, 12)):
            b0 = top(xx)
            Ls = 0.55 * H * (0.8 + 0.2 * math.sin(i))
            C = np.array([[xx, 0, b0 - 0.002], [xx - 0.03 * L, 0, b0 + Ls]])
            sweep(acc, C, np.array([0.0012, 0.0002]), seed + 20 + i, flat((0.75, 0.55, 0.50), 0.4), K=6)
    return V


def build_fish_item(out, tex, kind):
    reset_scene()
    acc = IAcc()
    L = {"raw": 0.34, "cooked": 0.33, "dried": 0.30, "salted": 0.30, "lion": 0.26}[kind]
    fish(acc, L, 4001 + len(kind), kind, H=0.26 * L if kind == "lion" else None, bend=0.06 if kind == "dried" else 0.0)
    if kind == "cooked":                                           # roasted on a skewer
        pole(acc, (-0.24, 0, 0.0), (0.26, 0, 0.0), 0.004, 4050, bark=True, taper=0.3, crook=0.01, ends=(0.0, 0.01))
    if kind == "salted":
        rope(acc, np.array([[-0.10, -0.03, 0.0], [-0.11, 0.0, 0.04], [-0.12, 0.03, 0.0]]), 0.0025, 4060, K=8)
    names = {"raw": ("raw_fish", "Сырая рыба: свежая серебристая рыба с сине-зелёной спиной, мокрый блеск, "
                                 "чёрный глаз в золотом ободке, плавники с лучами."),
             "cooked": ("cooked_fish", "Жареная рыба на палочке: золотисто-коричневая кожа с полосами от углей и "
                                       "подгорелыми пятнами, белёсый запечённый глаз."),
             "dried": ("dried_fish", "Вяленая рыба: худая, сморщенная, тёмная серо-коричневая, слегка изогнута."),
             "salted": ("salted_fish", "Солёная рыба: вяленая тушка в белой соляной корке, перевязана бечёвкой."),
             "lion": ("lionfish", "Крылатка: красно-белые полосы, веер огромных грудных плавников и длинные ядовитые "
                                  "лучи спинного плавника.")}
    name, txt = names[kind]
    return finish_item(acc, name, txt, tex, out, ao=0.02)


# ====================================================================== food: meat


def meat_marble(kind):
    def f(V, N, sd, aux):
        n1 = n3(V * np.array([1, 2.5, 1]), 35, sd, 4)
        n2 = n3(V, 10, sd + 1, 2)
        vein = smooth(0.07, 0.0, np.abs(n1 - 0.1)) * smooth(-0.2, 0.3, n3(V, 18, sd + 2, 2))
        fat = np.clip(vein * 0.9 + smooth(0.45, 0.6, n1) * 0.5, 0, 1)
        side = smooth(0.4, 0.0, np.abs(N[:, 2]))                       # fat cap around the edge
        if kind == "raw":
            col = mix((0.55, 0.12, 0.10), (0.38, 0.07, 0.06), smooth(-0.4, 0.4, n2))
            col = mix(col, (0.92, 0.86, 0.78), np.clip(fat * 0.8 + side * smooth(0.0, 0.6, n2 + 0.4) * 0.7, 0, 1))
            r = 0.30 + 0.1 * n1
        elif kind == "salted":
            col = mix((0.52, 0.24, 0.22), (0.40, 0.18, 0.16), smooth(-0.4, 0.4, n2))
            col = mix(col, (0.88, 0.80, 0.74), np.clip(fat * 0.6 + side * 0.4, 0, 1))
            col = mix(col, (0.92, 0.91, 0.88), smooth(0.25, 0.6, n3(V, 90, sd + 3, 2)) * 0.8)   # salt crystals
            r = 0.75
        elif kind == "spoiled":
            col = mix((0.40, 0.30, 0.22), (0.30, 0.34, 0.20), smooth(-0.3, 0.5, n2))
            col = mix(col, (0.18, 0.20, 0.12), smooth(0.2, 0.5, n1) * 0.6)
            mold = smooth(0.35, 0.6, n3(V, 45, sd + 4, 3) + 0.3 * n2)
            col = mix(col, mix((0.84, 0.86, 0.80), (0.42, 0.58, 0.34), smooth(-0.2, 0.4, n1)), mold)
            r = 0.45 + 0.4 * mold
        else:                                                           # cooked / roasted
            col = mix((0.48, 0.24, 0.10), (0.30, 0.13, 0.05), smooth(-0.4, 0.4, n2))
            col = mix(col, (0.70, 0.46, 0.20), smooth(0.2, 0.6, n1) * 0.4)
            col = mix(col, (0.08, 0.05, 0.03), smooth(0.45, 0.8, n1 + 0.4 * n2) * 0.7)
            r = 0.45 + 0.15 * n1
        return col, r, np.zeros(len(V))
    return f


def slab(acc, c, radii, seed, colfn, sm=0.5):
    def warp(P):
        P = P.copy()
        a = np.arctan2(P[..., 1], P[..., 0])
        k = 1 + 0.12 * np.sin(a * 2 + seed) + 0.07 * np.sin(a * 5 + seed * 0.3)
        P[..., 0] *= k
        P[..., 1] *= k
        return P
    with smooth_as(acc, sm):
        return blobw(acc, c, radii, seed, colfn, warp=warp, sq=(1.0, 0.35), amp=0.06)


def build_raw_meat(out, tex):
    reset_scene()
    acc = IAcc()
    slab(acc, (0, 0, 0), (0.085, 0.06, 0.02), 4101, meat_marble("raw"), sm=0.7)
    return finish_item(acc, "raw_meat", "Сырое мясо: толстый кусок тёмно-красной мякоти с мраморными прожилками и "
                       "жировой каймой, влажный блеск.", tex, out, ao=0.02)


def drumstick(acc, c, L, R, seed, colfn, yaw=0.0):
    x = np.linspace(0, 1, 40)
    a = R * (0.35 + 0.65 * np.sin(np.clip(x * 1.05, 0, 1) * math.pi * 0.62) ** 0.7) * (1 - 0.35 * smooth(0.85, 1.0, x))
    start = len(acc.v)
    loft(acc, x * L, a, a * 0.85, seed, colfn, K=40,
         warp=lambda P, X, PHI: P + np.array([0, 0, 1.0]) * (0.002 * np.sin(X * 90 + PHI * 3))[..., None])
    xb = np.linspace(-0.045, 0.004, 12)
    sweep(acc, np.stack([xb, 0 * xb, 0 * xb], -1), 0.0065, seed + 1, flat((0.86, 0.80, 0.68), 0.5), K=16)
    blobw(acc, (-0.046, 0, 0), (0.008, 0.012, 0.008), seed + 2, flat((0.88, 0.82, 0.70), 0.5), amp=0.05, n=10, K=16)
    xform(acc, start, rot((0, 0, 1), yaw), c)


def build_cooked_meat(out, tex):
    reset_scene()
    acc = IAcc()
    drumstick(acc, (-0.05, 0, 0), 0.13, 0.034, 4201, meat_marble("cooked"))
    return finish_item(acc, "cooked_meat", "Жареное мясо: окорочок на кости с румяной, местами обугленной корочкой.",
                       tex, out, ao=0.02)


def jerky(acc, c, L, W, seed, colfn, yaw=0.0, thick=0.004):
    u = np.linspace(0, 1, 40)
    v = np.linspace(-1, 1, 8)
    U, Vv = np.meshgrid(u, v, indexing="ij")
    w = W * (0.7 + 0.3 * np.sin(U * 7 + seed)) * (1 - 0.3 * np.abs(U - 0.5))
    P = np.stack([(U - 0.5) * L, Vv * w / 2, 0.006 * np.sin(U * 8 + seed) + 0.002 * np.sin(Vv * 3 + U * 20)], -1)
    P = P @ rot((0, 0, 1), yaw).T + np.asarray(c, float)
    sheet(acc, P, thick, seed, colfn)


def jerky_col(dark=0.0):
    def f(V, N, sd, aux):
        n1 = n3(V, 60, sd, 3)
        n2 = n3(V, 15, sd + 1, 2)
        col = mix((0.36, 0.14, 0.08), (0.22, 0.08, 0.05), smooth(-0.4, 0.4, n2))
        col = mix(col, (0.50, 0.30, 0.20), smooth(0.4, 0.8, n1) * 0.3)
        col = mix(col, (0.04, 0.035, 0.03), dark * (0.75 + 0.25 * smooth(-0.3, 0.3, n1)))
        col = mix(col, (0.55, 0.22, 0.06), dark * smooth(0.55, 0.75, n1) * 0.6)        # embers in cracks
        return col, 0.7 + 0.15 * dark, np.zeros(len(V))
    return f


def build_dried_meat(out, tex):
    reset_scene()
    acc = IAcc()
    for k, (y, z, yaw) in enumerate(((-0.025, 0.0, 0.1), (0.0, 0.006, -0.12), (0.028, 0.012, 0.05))):
        jerky(acc, (0, y, z), 0.15, 0.03, 4301 + k, jerky_col(), yaw=yaw)
    return finish_item(acc, "dried_meat", "Вяленое мясо: три тёмные волокнистые полоски.", tex, out, ao=0.01)


def build_salted_meat(out, tex):
    reset_scene()
    acc = IAcc()
    slab(acc, (0, 0, 0), (0.08, 0.055, 0.024), 4401, meat_marble("salted"), sm=0.0)
    for k, x in enumerate((-0.03, 0.03)):
        lash(acc, (x, 0, 0), (1, 0, 0), 0.0, 0.004, 1, 0.0025, 4410 + k)
        rope(acc, np.array([[x, -0.065, 0.0], [x, -0.05, 0.026], [x, 0.05, 0.026], [x, 0.065, 0.0], [x, 0.05, -0.026],
                            [x, -0.05, -0.026], [x, -0.065, 0.0]]), 0.0022, 4420 + k, K=6)
    return finish_item(acc, "salted_meat", "Солёное мясо: кусок в соляной корке, перетянут бечёвкой.", tex, out, ao=0.02)


def build_burnt_food(out, tex):
    reset_scene()
    acc = IAcc()
    for k, (x, y, yaw) in enumerate(((0.0, -0.02, 0.3), (0.01, 0.02, -0.2))):
        jerky(acc, (x, y, k * 0.008), 0.13, 0.04, 4501 + k, jerky_col(1.0), yaw=yaw, thick=0.009)
    return finish_item(acc, "burnt_food", "Подгоревшая еда: обугленные, потрескавшиеся куски с тлеющими краями.", tex,
                       out, ao=0.01)


def build_spoiled_food(out, tex):
    reset_scene()
    acc = IAcc()
    slab(acc, (0, 0, 0), (0.075, 0.055, 0.022), 4601, meat_marble("spoiled"), sm=0.3)
    rng = np.random.default_rng(4602)
    for k in range(5):
        a = rng.random() * TAU
        r = rng.uniform(0.01, 0.05)
        blobw(acc, (r * math.cos(a), r * math.sin(a) * 0.7, 0.018), (0.009, 0.008, 0.005), 4610 + k,
              flat((0.80, 0.84, 0.74), 0.9, var=0.2, scale=200), amp=0.3, fscale=3.0)
    return finish_item(acc, "spoiled_food", "Испорченная еда: серо-зелёный кусок мяса с пятнами пушистой плесени.",
                       tex, out, ao=0.02)


def steak_col(cooked):
    def f(V, N, sd, aux):
        n1 = n3(V, 50, sd, 3)
        r_ = np.hypot(V[:, 0] / 0.09, V[:, 1] / 0.06)
        ring = 0.5 + 0.5 * np.sin(r_ * 18 + np.arctan2(V[:, 1], V[:, 0]) * 2 + n1 * 2)
        skin = smooth(0.35, 0.85, 1 - np.abs(N[:, 2])) * smooth(0.85, 0.98, r_)
        if cooked:
            col = mix((0.70, 0.54, 0.38), (0.56, 0.40, 0.26), ring * 0.5)
            col = mix(col, (0.10, 0.06, 0.03), (np.abs(np.sin((V[:, 0] - V[:, 1] * 0.7) * 90)) > 0.9) * (np.abs(N[:, 2]) > 0.6) * 0.9)
            col = mix(col, (0.32, 0.26, 0.20), skin)
            r = 0.5
        else:
            col = mix((0.90, 0.78, 0.74), (0.80, 0.62, 0.60), ring * 0.6)
            col = mix(col, (0.55, 0.20, 0.20), smooth(0.25, 0.0, r_) * 0.6)            # dark red muscle core
            col = mix(col, (0.30, 0.31, 0.32), skin)
            r = 0.3 + 0.3 * skin
        return col, r + 0.05 * n1, np.zeros(len(V))
    return f


def build_shark_steak(out, tex, cooked):
    reset_scene()
    acc = IAcc()

    def warp(P):
        P = P.copy()
        a = np.arctan2(P[..., 1], P[..., 0])
        k = 1 - 0.10 * np.exp(-((a + math.pi / 2) / 0.5) ** 2)                            # flattened at the spine side
        P[..., 0] *= k
        P[..., 1] *= k
        return P
    with smooth_as(acc, 0.0 if cooked else 0.7):
        blobw(acc, (0, 0, 0), (0.09, 0.06, 0.016), 4701 + cooked, steak_col(cooked), warp=warp, sq=(1.0, 0.25), amp=0.03)
    return finish_item(acc, "cooked_shark" if cooked else "raw_shark",
                       ("Стейк из акулы: поперечный срез с полосами гриля, серая кожа по краю." if cooked else
                        "Мясо акулы: поперечный срез — бледно-розовая мякоть с кольцами мышц, тёмное ядро, серая кожа."),
                       tex, out, ao=0.02)


# ====================================================================== food: crab, sea cucumber, kelp, urchin


def crab(acc, seed, cooked):
    if cooked:
        shell = lambda V, N, sd, aux: (mix((0.86, 0.34, 0.12), (0.70, 0.20, 0.08), smooth(-0.3, 0.6, n3(V, 25, sd, 3)))
                                       if True else None, np.full(len(V), 0.45), np.zeros(len(V)))
        under = (0.95, 0.78, 0.58)
    else:
        shell = lambda V, N, sd, aux: (mix((0.30, 0.34, 0.26), (0.18, 0.20, 0.17), smooth(-0.3, 0.6, n3(V, 25, sd, 3))),
                                       np.full(len(V), 0.38), np.zeros(len(V)))
        under = (0.80, 0.76, 0.66)

    def cshell(V, N, sd, aux):
        c, r, b = shell(V, N, sd, aux)
        c = mix(c, under, smooth(0.0, -0.6, N[:, 2]))
        c = mix(c, c * 0.6, smooth(0.6, 0.85, n3(V, 90, sd + 3, 2)) * 0.5)          # granules
        return c, r, b

    def warp(P):
        P = P.copy()
        x, y = P[..., 0], P[..., 1]
        P[..., 0] += 0.006 * np.cos(np.arctan2(y, x) * 9) * smooth(0.0, 0.04, x) * smooth(0.04, 0.05, np.hypot(x, y))
        P[..., 2] = np.where(P[..., 2] < 0, P[..., 2] * 0.5, P[..., 2])
        return P
    with smooth_as(acc, 0.5):
        blobw(acc, (0, 0, 0.022), (0.045, 0.068, 0.022), seed, cshell, warp=warp, amp=0.04, sq=(0.8, 1.0))
        for s in (-1, 1):
            for i in range(4):
                a0 = math.radians(-60 + i * 30)
                base = np.array([0.025 * math.sin(a0) * 1.0 - 0.005, s * 0.055 * math.cos(a0 * 0.6), 0.018])
                d = unit(np.array([math.sin(a0) * 0.8, s * 1.0, 0.0]))
                p1 = base + d * 0.04 + np.array([0, 0, 0.022])
                p2 = p1 + d * 0.035 + np.array([0, 0, -0.02])
                p3 = p2 + d * 0.022 + np.array([0, 0, -0.022])
                C = np.vstack([np.linspace(base, p1, 6), np.linspace(p1, p2, 6)[1:], np.linspace(p2, p3, 6)[1:]])
                rr = np.r_[np.linspace(0.0055, 0.0045, 6), np.linspace(0.0045, 0.0035, 5), np.linspace(0.003, 0.0006, 5)]
                sweep(acc, C, rr, seed + 10 + i * 2 + (s > 0), cshell, K=10)
            # cheliped + claw
            base = np.array([0.035, s * 0.04, 0.02])
            p1 = base + np.array([0.025, s * 0.03, 0.012])
            p2 = p1 + np.array([0.028, -s * 0.01, -0.006])
            C = np.vstack([np.linspace(base, p1, 6), np.linspace(p1, p2, 6)[1:]])
            sweep(acc, C, np.r_[np.linspace(0.007, 0.008, 6), np.linspace(0.008, 0.009, 5)], seed + 20 + (s > 0), cshell, K=12)
            blobw(acc, p2 + np.array([0.018, 0, 0]), (0.024, 0.013, 0.011), seed + 22 + (s > 0), cshell, amp=0.05)
            tip = p2 + np.array([0.05, 0, 0.002])
            for k, dz in enumerate((0.004, -0.004)):
                C = np.array([p2 + np.array([0.035, 0, dz * 1.5]), tip + np.array([0, 0, dz * 0.5]), tip + np.array([0.012, 0, -dz * 0.2])])
                sweep(acc, C, np.array([0.0045, 0.0025, 0.0006]), seed + 24 + k + 2 * (s > 0),
                      flat((0.12, 0.10, 0.09), 0.3) if not cooked else flat((0.20, 0.10, 0.06), 0.3), K=8)
            blobw(acc, (0.044, s * 0.012, 0.034), (0.003, 0.003, 0.003), seed + 30 + (s > 0), flat((0.02, 0.02, 0.02), 0.1),
                  amp=0.0, n=8, K=10)


def build_crab_item(out, tex, cooked):
    reset_scene()
    acc = IAcc()
    crab(acc, 4801 + 50 * cooked, cooked)
    return finish_item(acc, "cooked_crab" if cooked else "crab_meat",
                       ("Печёный краб: ярко-оранжевый панцирь после огня, светлое брюшко, чёрные кончики клешней."
                        if cooked else "Сырой краб: оливково-бурый мангровый краб с зернистым панцирем и массивными "
                                       "клешнями."), tex, out, ao=0.02)


def cuc_col(cooked):
    def f(V, N, sd, aux):
        n1 = n3(V, 70, sd, 3)
        n2 = n3(V, 15, sd + 1, 2)
        if cooked:
            col = mix((0.52, 0.36, 0.20), (0.32, 0.20, 0.10), smooth(-0.4, 0.4, n2))
            col = mix(col, (0.08, 0.05, 0.03), smooth(0.4, 0.8, n1) * 0.7)
            r = 0.55
        else:
            col = mix((0.36, 0.25, 0.16), (0.20, 0.14, 0.09), smooth(-0.4, 0.4, n2))
            col = mix(col, (0.62, 0.50, 0.36), smooth(0.0, -0.7, N[:, 2]))
            col = mix(col, (0.46, 0.34, 0.20), smooth(0.55, 0.8, n1) * 0.6)
            r = 0.35
        return col, r + 0.05 * n1, np.zeros(len(V))
    return f


def build_sea_cucumber(out, tex):
    reset_scene()
    acc = IAcc()
    rng = np.random.default_rng(4901)
    D = unit(rng.normal(size=(90, 3)))
    D[:, 2] = np.abs(D[:, 2])
    pts = unit(D) * np.array([0.10, 0.032, 0.03])

    def warp(P):
        P = P.copy()
        top = P[..., 2] > 0
        for p in pts:
            d2 = ((P - p) ** 2).sum(-1)
            P = P + unit(P) * (0.0065 * np.exp(-d2 / 0.005 ** 2) * top)[..., None]
        P[..., 2] = np.where(P[..., 2] < 0, P[..., 2] * 0.45, P[..., 2])
        return P
    with smooth_as(acc, 0.7):
        blobw(acc, (0, 0, 0), (0.10, 0.032, 0.03), 4902, cuc_col(False), warp=warp, amp=0.06, n=36, K=48)
    return finish_item(acc, "sea_cucumber", "Морской огурец: толстый мягкий цилиндр, тёмно-бурый сверху с "
                       "сосочками-бугорками, светлая подошва.", tex, out, ao=0.02)


def build_cooked_cucumber(out, tex):
    reset_scene()
    acc = IAcc()
    pole(acc, (-0.13, 0, 0.0), (0.13, 0, 0.0), 0.003, 5001, bark=True, taper=0.3, crook=0.01, ends=(0.0, 0.01))
    for k, x in enumerate(np.linspace(-0.08, 0.08, 5)):
        with smooth_as(acc, 0.0):
            blobw(acc, (x, 0, 0), (0.012, 0.024, 0.02), 5010 + k, cuc_col(True), amp=0.1, sq=(1.0, 0.6),
                  R=rot((1, 0, 0), k * 0.7))
    return finish_item(acc, "cooked_cucumber", "Жареный трепанг: пять толстых кружков на палочке, обжарены дочерна "
                       "по краям.", tex, out, ao=0.02)


def build_kelp_leaf(out, tex):
    reset_scene()
    acc = IAcc()

    def kcol(V, N, sd, aux):
        n1 = n3(V, 20, sd, 3)
        col = mix((0.42, 0.34, 0.12), (0.28, 0.22, 0.08), smooth(-0.4, 0.4, n1))
        col = mix(col, (0.52, 0.44, 0.18), smooth(0.02, 0.0, np.abs(V[:, 1])) * 0.4)        # midrib lighter
        return col, 0.25 + 0.08 * n1, np.zeros(len(V))
    u = np.linspace(0, 1, 70)
    v = np.linspace(-1, 1, 16)
    U, Vv = np.meshgrid(u, v, indexing="ij")
    W = 0.045 * np.sin(np.clip(U * 1.15 + 0.04, 0, 1) * math.pi) ** 0.6 + 0.004
    ruffle = 0.008 * np.sin(U * 40 + Vv * 2) * np.abs(Vv) ** 2
    P = np.stack([(U - 0.5) * 0.48, Vv * W, ruffle + 0.012 * np.sin(U * 5)], -1)
    with smooth_as(acc, 0.9):
        sheet(acc, P, 0.0015, 5101, kcol)
        x = np.linspace(-0.30, -0.235, 10)
        sweep(acc, np.stack([x, 0 * x, 0.012 * np.sin((x / 0.48 + 0.5) * 5)], -1), 0.0035, 5102, kcol, K=10)
    return finish_item(acc, "kelp_leaf", "Морская ламинария: длинная волнистая оливково-бурая пластина с влажным "
                       "блеском и кусочком стебля.", tex, out, ao=0.01)


def build_urchin_roe(out, tex):
    reset_scene()
    acc = IAcc()

    def test_col(V, N, sd, aux):
        n1 = n3(V, 60, sd, 3)
        inside = smooth(0.2, -0.4, N[:, 2]) * 0
        col = mix((0.24, 0.12, 0.22), (0.12, 0.06, 0.12), smooth(-0.3, 0.5, n1))
        col = mix(col, (0.40, 0.30, 0.34), smooth(0.6, 0.85, n1) * 0.6)
        return col, 0.6, np.zeros(len(V))
    lathe(acc, [(0.0005, 0.0), (0.03, 0.002), (0.045, 0.012), (0.05, 0.025), (0.047, 0.03), (0.042, 0.022),
                (0.028, 0.008), (0.0005, 0.006)], 5201, test_col, K=64,
          dfn=lambda P, Nr: 0.0015 * np.sin(np.arctan2(P[:, 1], P[:, 0]) * 10) * smooth(0.005, 0.02, P[:, 2]))
    rng = np.random.default_rng(5202)
    for k in range(40):
        a = rng.random() * TAU
        z = rng.uniform(0.004, 0.024)
        r = float(np.interp(z, [0.0, 0.012, 0.025], [0.03, 0.045, 0.05]))
        p = np.array([r * math.cos(a), r * math.sin(a), z])
        d = unit(np.array([math.cos(a), math.sin(a), -0.3]))
        sweep(acc, np.array([p, p + d * rng.uniform(0.004, 0.012)]), np.array([0.0012, 0.0006]), 5210 + k,
              flat((0.20, 0.10, 0.18), 0.5), K=5)

    def roe(V, N, sd, aux):
        n1 = n3(V, 300, sd, 2)
        col = mix((0.96, 0.58, 0.12), (0.86, 0.42, 0.06), smooth(-0.3, 0.5, n1))
        return col, 0.35, np.zeros(len(V))
    for k in range(5):
        a = k * TAU / 5
        with smooth_as(acc, 0.8):
            blobw(acc, (0.022 * math.cos(a), 0.022 * math.sin(a), 0.022), (0.016, 0.007, 0.006), 5260 + k, roe,
                  R=rot((0, 0, 1), a), amp=0.15, fscale=3)
    return finish_item(acc, "urchin_roe", "Икра морского ежа: вскрытый панцирь ежа с обломками игл, внутри пять "
                       "оранжевых долек икры.", tex, out, ao=0.02)


def build_berries(out, tex):
    reset_scene()
    acc = IAcc()
    rng = np.random.default_rng(5301)
    C = np.array([[-0.05, 0, 0.03], [-0.01, 0.005, 0.02], [0.02, 0.0, 0.016]])
    pole(acc, C[0], C[-1], 0.0018, 5302, bark=True, taper=0.3, crook=0.05, knots=False)
    for k in range(13):
        p = np.array([rng.uniform(-0.02, 0.04), rng.uniform(-0.025, 0.025), rng.uniform(-0.01, 0.008)])
        r = rng.uniform(0.006, 0.0085)
        t = np.clip((p[0] + 0.05) / 0.07, 0, 1)
        q = C[0] + (C[-1] - C[0]) * t
        sweep(acc, np.array([q, p + np.array([0, 0, r * 0.8])]), 0.0006, 5310 + k, flat((0.30, 0.32, 0.16), 0.7), K=5)
        ripe = rng.random()
        base = mix((0.40, 0.04, 0.10), (0.18, 0.04, 0.16), ripe)

        def bcol(V, N, sd, aux, base=base):
            n1 = n3(V, 300, sd, 2)
            col = base[None] * (1 + 0.15 * n1)[:, None]
            col = mix(col, (0.55, 0.45, 0.55), smooth(0.4, 0.9, n1) * 0.25)          # bloom
            return col, 0.22 + 0.1 * n1, np.zeros(len(V))
        with smooth_as(acc, 1.0):
            blobw(acc, p, (r, r, r * 0.95), 5330 + k, bcol, amp=0.03, n=14, K=20)
    for s in (-1, 1):
        palm_leaflet(acc, C[0] + np.array([0.004, 0, 0]), (-0.6, s * 0.7, -0.2), (0.7, s * 0.6, 0), 0.06, 0.03, 5390 + s,
                     frond_col(0.0))
    return finish_item(acc, "berries", "Ягоды: гроздь тёмно-красных и лиловых ягод с налётом на веточке с двумя листьями.",
                       tex, out, ao=0.01)


# ====================================================================== containers and dishes


def coconut_col(polished=False):
    def f(V, N, sd, aux):
        n1 = n3(V * np.array([1, 1, 3]), 90, sd, 3)
        n2 = n3(V, 12, sd + 1, 2)
        col = mix((0.40, 0.26, 0.15), (0.24, 0.15, 0.08), smooth(-0.4, 0.4, n1 + 0.4 * n2))
        if not polished:
            col = mix(col, (0.55, 0.40, 0.24), smooth(0.35, 0.75, n1) * 0.6)               # fibres
        return col, (0.35 if polished else 0.85) + 0.05 * n1, np.zeros(len(V))
    return f


def white(V, N, sd, aux):
    n1 = n3(V, 60, sd, 2)
    return mix((0.95, 0.93, 0.88), (0.88, 0.86, 0.80), smooth(-0.3, 0.5, n1)), 0.45, np.zeros(len(V))


def liquid(col, rough=0.04):
    col = np.asarray(col, float)

    def f(V, N, sd, aux):
        n1 = n3(V, 30, sd, 2)
        return col[None] * (1 + 0.04 * n1)[:, None], np.full(len(V), rough), np.zeros(len(V))
    return f


def shell_bowl(acc, R, H, seed, colfn_out, colfn_in, t=0.006, lip=0.0, centre=(0, 0, 0)):
    """Half sphere-ish bowl (coconut shell / carved) open at the top: outside, rim, inside."""
    a = np.linspace(0.02, 1.0, 20)
    out_prof = [(R * math.sin(x * math.pi / 2), H * (1 - math.cos(x * math.pi / 2))) for x in a]
    in_prof = [(max((R - t) * math.sin(x * math.pi / 2), 0.0005), t + (H - t) * (1 - math.cos(x * math.pi / 2))) for x in a[::-1]]
    lathe(acc, [(0.0005, 0.0)] + out_prof + [(R - t / 2, H + lip)] + in_prof, seed, colfn_out, K=64, centre=centre)
    return in_prof


def surface(acc, R, z, seed, colfn, centre=(0, 0, 0), wob=0.0):
    lathe(acc, [(0.0005, z - 0.002), (R, z - 0.002), (R, z), (0.0005, z)], seed, colfn, K=64, centre=centre,
          dfn=(lambda P, Nr: wob * np.sin(np.arctan2(P[:, 1], P[:, 0]) * 5)) if wob else None)


def build_coconut_open(out, tex):
    reset_scene()
    acc = IAcc()
    R, Hc = 0.065, 0.10
    zs = np.linspace(0, 1, 24)
    prof = [(max(R * math.sin(math.pi * (0.04 + 0.96 * x) * 0.5 / 0.5 * 0.5 + 0.0) * (1.0 if x < 1 else 1), 0.0005),
             -0.065 + 0.13 * (1 - math.cos(math.pi * x * 0.5 / 0.5 * 0.5)) * 0.5 / 0.5) for x in zs]
    prof = [(R * math.sin(th), -R * math.cos(th) * 1.05) for th in np.linspace(0.05, math.pi * 0.72, 24)]
    top_r = prof[-1][0]
    top_z = prof[-1][1]
    inner = [(r * 0.80, z * 0.80 + top_z * 0.2) for (r, z) in prof[::-1]]
    lathe(acc, [(0.0005, -R * 1.05)] + prof + [(top_r - 0.004, top_z + 0.001)] + [(top_r * 0.85, top_z)] + inner[1:],
          5401, coconut_col(), K=64)
    lathe(acc, [(top_r * 0.86, top_z + 0.0005), (top_r * 0.80, top_z - 0.003), (top_r * 0.79, top_z - 0.012)], 5402,
          white, K=64)
    surface(acc, top_r * 0.80, top_z - 0.012, 5403, liquid((0.85, 0.84, 0.78), 0.1))
    return finish_item(acc, "coconut_open", "Вскрытый кокос: срезанная верхушка, белая мякоть по краю и кокосовое "
                       "молоко внутри.", tex, out, ao=0.03)


def build_coconut_cup(out, tex, name, drink, notes, straw=False, leaves=0):
    reset_scene()
    acc = IAcc()
    R, H = 0.06, 0.055
    shell_bowl(acc, R, H, 5501, coconut_col(True), coconut_col(True))
    with smooth_as(acc, 1.0):
        surface(acc, R - 0.009, H - 0.012, 5502, liquid(drink, 0.1))
    if straw:
        pole(acc, (-0.01, 0.0, H - 0.03), (-0.05, 0.02, H + 0.09), 0.003, 5503, colfn=st.bamboo_col(0.1)
             if hasattr(st, "bamboo_col") else wood_col(), knots=False, taper=0.0, crook=0.0)
    rng = np.random.default_rng(5504)
    for k in range(leaves):
        a = rng.random() * TAU
        p = np.array([0.025 * math.cos(a), 0.025 * math.sin(a), H - 0.0115])
        palm_leaflet(acc, p, (math.cos(a + 1), math.sin(a + 1), 0.0), (-math.sin(a + 1), math.cos(a + 1), 0), 0.025, 0.012,
                     5510 + k, frond_col(0.0))
    xform(acc, 0, np.eye(3), (0, 0, -H / 2))
    return finish_item(acc, name, notes, tex, out, ao=0.02)


def mug(acc, seed, drink=None, rough=0.05, salt=False):
    R, H, t = 0.040, 0.085, 0.006
    prof = [(0.0005, 0.0), (R - 0.004, 0.0), (R, 0.005), (R + 0.002, 0.04), (R + 0.001, H - 0.004), (R - 0.001, H),
            (R - t, H - 0.002), (R - t, 0.012), (0.0005, 0.012)]
    lathe(acc, prof, seed, st.clay_col((0.58, 0.38, 0.25)), K=64,
          dfn=lambda P, Nr: 0.0007 * np.sin(np.arctan2(P[:, 1], P[:, 0]) * 3 + P[:, 2] * 60))
    a = np.linspace(-1.2, 1.2, 30)
    C = np.stack([R + 0.004 + 0.022 * np.cos(a), 0 * a, 0.045 + 0.026 * np.sin(a)], -1)
    sweep(acc, C, 0.0055, seed + 1, st.clay_col((0.58, 0.38, 0.25)), K=12)
    if drink is not None:
        with smooth_as(acc, 1.0):
            surface(acc, R - t - 0.0005, H - 0.016, seed + 2, liquid(drink, rough))
    if salt:
        a = np.linspace(0, TAU, 97)
        rr = R - t - 0.0008
        sweep(acc, np.stack([rr * np.cos(a), rr * np.sin(a), H - 0.014 + 0.0015 * np.sin(a * 7)], -1), 0.0022, seed + 3,
              flat((0.90, 0.89, 0.85), 0.6), K=8,
              rfn=lambda S, PHI, P0: 0.0008 * n3(P0, 300, seed + 4, 2).reshape(S.shape))
    return H


def build_cup(out, tex, kind):
    reset_scene()
    acc = IAcc()
    drink = {"cup": None, "cup_fresh": (0.30, 0.38, 0.40), "cup_salt": (0.30, 0.36, 0.30),
             "herbal_tea": (0.38, 0.26, 0.10), "milk": (0.94, 0.93, 0.88)}[kind]
    H = mug(acc, 5601, drink, rough=0.25 if kind == "milk" else 0.04, salt=(kind == "cup_salt"))
    if kind == "herbal_tea":
        rng = np.random.default_rng(5602)
        for k in range(4):
            a = rng.random() * TAU
            p = np.array([0.018 * math.cos(a), 0.018 * math.sin(a), H - 0.0155])
            palm_leaflet(acc, p, (math.cos(a + 2), math.sin(a + 2), 0.0), (-math.sin(a + 2), math.cos(a + 2), 0), 0.02,
                         0.01, 5610 + k, frond_col(0.0))
    xform(acc, 0, np.eye(3), (0, 0, -H / 2))
    notes = {"cup": "Пустая кружка: глиняная обожжённая кружка ручной лепки с ручкой.",
             "cup_fresh": "Пресная вода: глиняная кружка с чистой водой.",
             "cup_salt": "Солёная вода: глиняная кружка с мутной морской водой, по краю соляной налёт.",
             "herbal_tea": "Травяной отвар: глиняная кружка с янтарным настоем и плавающими листочками.",
             "milk": "Козье молоко: глиняная кружка до краёв с молоком."}[kind]
    return finish_item(acc, kind, notes, tex, out, ao=0.02)


def stew_col(base, var):
    base = np.asarray(base, float)

    def f(V, N, sd, aux):
        n1 = n3(V, 80, sd, 3)
        col = base[None] * (1 + var * n1)[:, None]
        col = mix(col, base * 1.3, smooth(0.5, 0.9, n3(V, 200, sd + 1, 2)) * 0.4)      # fat droplets
        return col, 0.08 + 0.05 * n1, np.zeros(len(V))
    return f


def build_bowl_dish(out, tex, kind):
    reset_scene()
    acc = IAcc()
    R, H = 0.075, 0.05
    shell_bowl(acc, R, H, 5701, wood_col((0.50, 0.36, 0.22), silver=0.0, rough=0.5), None)
    rng = np.random.default_rng(5702)
    zc = H - 0.011
    rr = R - 0.012
    chunk = []
    if kind == "fish_soup":
        with smooth_as(acc, 1.0):
            surface(acc, rr, zc, 5703, stew_col((0.78, 0.68, 0.45), 0.08))
        chunk = [((0.92, 0.88, 0.80), 0.012, 0.5, 6), ((0.95, 0.55, 0.20), 0.007, 0.4, 3), ((0.30, 0.42, 0.18), 0.005, 0.5, 4)]
        name, txt = "fish_soup", "Уха: деревянная миска с золотистым бульоном, белыми кусками рыбы, морковью и зеленью."
    elif kind == "meat_stew":
        with smooth_as(acc, 1.0):
            surface(acc, rr, zc, 5703, stew_col((0.40, 0.18, 0.08), 0.1))
        chunk = [((0.36, 0.16, 0.08), 0.013, 0.55, 6), ((0.35, 0.04, 0.12), 0.006, 0.2, 7)]
        name, txt = "meat_stew", "Тушёное мясо с ягодами: густое тёмное рагу с кусками мяса и тёмно-красными ягодами."
    elif kind == "tropical_stew":
        with smooth_as(acc, 1.0):
            surface(acc, rr, zc, 5703, stew_col((0.80, 0.50, 0.18), 0.1))
        chunk = [((0.92, 0.86, 0.76), 0.011, 0.5, 5), ((0.45, 0.04, 0.14), 0.006, 0.2, 6), ((0.95, 0.80, 0.25), 0.009, 0.4, 3)]
        name, txt = "tropical_stew", "Тропическая похлёбка: оранжевый наваристый суп с рыбой, ягодами и кусочками фруктов."
    else:
        zc = H - 0.02
        chunk = []
        for k in range(9):
            a = rng.random() * TAU
            p = np.array([0.03 * rng.random() * math.cos(a), 0.03 * rng.random() * math.sin(a), zc + 0.004 * k / 9])
            d = np.array([math.cos(a + 1.5), math.sin(a + 1.5), 0.1])
            outline_sheet(acc, 0.07, lambda U: 0.008 * np.sin(np.clip(U, 0, 1) * math.pi) ** 0.5 + 0.001, 0.0012, 5720 + k,
                          flat((0.36, 0.30, 0.10), 0.25), nu=20, nv=6,
                          zfn=lambda U, Vv: 0.006 * np.sin(U * 12 + k) * (0.3 + 0.7 * Vv ** 2),
                          R=rot((0, 0, 1), a + 1.5), t=p - rot((0, 0, 1), a + 1.5) @ np.array([0.035, 0, 0]))
        oyster_valve(acc, (0.02, -0.015, zc + 0.012), 0.022, 0.016, 0.004, 5740, top=False, R=rot((0, 1, 0), 0.3))
        for k in range(12):
            a = rng.random() * TAU
            r = 0.035 * math.sqrt(rng.random())
            blobw(acc, (r * math.cos(a), r * math.sin(a), zc + 0.008), (0.0015, 0.0015, 0.0015), 5750 + k,
                  flat((0.92, 0.91, 0.88), 0.5), sq=0.3, amp=0.0, n=6, K=8)
        name, txt = "kelp_salad", "Салат из ламинарии: деревянная миска с лентами ламинарии, устрицей и крупной солью."
    for (col, size, flatz, cnt) in chunk:
        for k in range(cnt):
            a = rng.random() * TAU
            r = (rr - size) * math.sqrt(rng.random())
            blobw(acc, (r * math.cos(a), r * math.sin(a), zc + size * 0.2), (size, size * 0.85, size * flatz),
                  5760 + int(size * 1e4) + k, flat(col, 0.35, var=0.12, scale=120), amp=0.15, R=rot((0, 0, 1), rng.random() * 6))
    xform(acc, 0, np.eye(3), (0, 0, -H / 2))
    return finish_item(acc, name, txt, tex, out, ao=0.02)


# @@BUILDERS@@
BUILDERS = {
    "axe": build_axe,
    "axe_obsidian": lambda o, t: build_axe(o, t, "obsidian"),
    "axe_metal": lambda o, t: build_axe(o, t, "metal"),
    "hammer": build_hammer,
    "pickaxe": build_pickaxe,
    "spear_metal": build_spear,
    "spear_obsidian": lambda o, t: build_spear(o, t, "obsidian"),
    "bow": build_bow,
    "arrow": build_arrow,
    "rod": build_rod,
    "paddle": build_paddle,
    "paint_brush": build_paint_brush,
    "spyglass": build_spyglass,
    "dive_lamp": build_dive_lamp,
    "stick": build_stick,
    "wood": build_wood,
    "leaves": build_leaves,
    "stone": build_stone,
    "scrap": build_scrap,
    "plastic": build_plastic,
    "rope": build_rope,
    "cloth": build_cloth,
    "vine": build_vine,
    "clay": build_clay,
    "salt": build_salt,
    "nails": build_nails,
    "ingot": build_ingot,
    "iron_ore": build_iron_ore,
    "obsidian": build_obsidian,
    "hide": build_hide,
    "seeds": build_seeds,
    "croc_tooth": build_croc_tooth,
    "grouper_scale": build_grouper_scale,
    "turtle_shell": build_turtle_shell,
    "pearl": build_pearl,
    "oyster": build_oyster,
    "octopus_ink": build_octopus_ink,
    "bandage": build_bandage,
    "splint": build_splint,
    "air_tank": build_air_tank,
    "flippers": build_flippers,
    "map": build_map,
    "canoe": build_canoe_item,
    "raw_fish": lambda o, t: build_fish_item(o, t, "raw"),
    "cooked_fish": lambda o, t: build_fish_item(o, t, "cooked"),
    "dried_fish": lambda o, t: build_fish_item(o, t, "dried"),
    "salted_fish": lambda o, t: build_fish_item(o, t, "salted"),
    "lionfish": lambda o, t: build_fish_item(o, t, "lion"),
    "raw_meat": build_raw_meat,
    "cooked_meat": build_cooked_meat,
    "dried_meat": build_dried_meat,
    "salted_meat": build_salted_meat,
    "burnt_food": build_burnt_food,
    "spoiled_food": build_spoiled_food,
    "raw_shark": lambda o, t: build_shark_steak(o, t, False),
    "cooked_shark": lambda o, t: build_shark_steak(o, t, True),
    "crab_meat": lambda o, t: build_crab_item(o, t, False),
    "cooked_crab": lambda o, t: build_crab_item(o, t, True),
    "sea_cucumber": build_sea_cucumber,
    "cooked_cucumber": build_cooked_cucumber,
    "kelp_leaf": build_kelp_leaf,
    "urchin_roe": build_urchin_roe,
    "berries": build_berries,
    "coconut_open": build_coconut_open,
    "coco_milk": lambda o, t: build_coconut_cup(o, t, "coco_milk", (0.93, 0.90, 0.82),
                                                "Кокосово-молочный напиток: полированная половинка кокоса с молочным "
                                                "напитком и тростниковой соломинкой.", straw=True),
    "cup": lambda o, t: build_cup(o, t, "cup"),
    "cup_fresh": lambda o, t: build_cup(o, t, "cup_fresh"),
    "cup_salt": lambda o, t: build_cup(o, t, "cup_salt"),
    "herbal_tea": lambda o, t: build_cup(o, t, "herbal_tea"),
    "milk": lambda o, t: build_cup(o, t, "milk"),
    "fish_soup": lambda o, t: build_bowl_dish(o, t, "fish_soup"),
    "meat_stew": lambda o, t: build_bowl_dish(o, t, "meat_stew"),
    "tropical_stew": lambda o, t: build_bowl_dish(o, t, "tropical_stew"),
    "kelp_salad": lambda o, t: build_bowl_dish(o, t, "kelp_salad"),
}
# tools in hand: bigger atlas
TEX_SCALE = {"axe": 2, "axe_obsidian": 2, "axe_metal": 2, "hammer": 2, "pickaxe": 2, "spear_metal": 2,
             "spear_obsidian": 2, "bow": 2, "rod": 2, "paddle": 2, "paint_brush": 2, "spyglass": 2, "dive_lamp": 2,
             "canoe": 2}


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("names", nargs="*")
    p.add_argument("--out", default="SourceArt/Models")
    p.add_argument("--tex", type=int, default=1024)
    a = p.parse_args(argv)
    import time
    for n in a.names or list(BUILDERS):
        t0 = time.time()
        BUILDERS[n](a.out, a.tex * TEX_SCALE.get(n, 1))
        print(f"ITEM {n} done in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
