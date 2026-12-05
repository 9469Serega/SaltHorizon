"""Salt Horizon hero nature assets for UE5 (T6): coconut palms, coastal rocks, beach bush,
driftwood, coconut. Real geometry everywhere (Nanite), procedural materials baked by ue_export.

    python tools/blender/ue/nature_hero.py [--out SourceArt/Models] [--tex 2048] [names...]
    names: PalmCoconut_A PalmCoconut_B PalmCoconut_C RockCoastal_A..D BushBeach_A Driftwood_A Coconut_A
"""
import argparse
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector, noise  # noqa: E402

from hero_lib import MeshBuilder, NodeMat, frames, reset_scene, tube, weld  # noqa: E402
from ue_export import export_asset  # noqa: E402
import palm_bark  # noqa: E402

GOLDEN = math.radians(137.508)

# ================================================================== materials


def mat_palm_bark():
    nm = NodeMat("palm_trunk")
    x, y, z = nm.sep(nm.uv)              # u around, v = metres along the trunk
    ring = nm.math("FRACT", nm.mul(y, 1.0 / 0.075))
    groove = nm.add(nm.sstep(ring, 0.78, 0.97), nm.sstep(nm.math("SUBTRACT", 1.0, ring), 0.9, 1.0))
    fib = nm.noise(nm.vec(nm.obj, (60, 60, 3)), 1.0, detail=6, rough=0.65)
    patch = nm.noise(nm.obj, 0.9, detail=3)
    lich = nm.sstep(nm.voronoi(nm.vec(nm.obj, (5, 5, 2.5)), 1.0), 0.32, 0.18)
    lich = nm.mul(lich, nm.sstep(nm.noise(nm.obj, 2.5), 0.5, 0.65))
    base = nm.mix((0.47, 0.43, 0.38), (0.36, 0.30, 0.24), patch)
    base = nm.mix(base, (0.58, 0.55, 0.49), nm.mul(fib, 0.35), "OVERLAY")
    base = nm.mix(base, (0.18, 0.15, 0.12), nm.mul(groove, 0.75))
    base = nm.mix(base, (0.62, 0.64, 0.55), nm.mul(lich, 0.7))
    wet = nm.sstep(y, 0.45, 0.05)        # damp dark foot
    base = nm.mix(base, (0.22, 0.19, 0.15), nm.mul(wet, 0.6))
    h = nm.add(nm.mul(nm.math("SUBTRACT", 1.0, groove), 0.6), nm.mul(fib, 0.4))
    rough = nm.remap(groove, 0.0, 1.0, 0.86, 0.95)
    return nm.out(base, rough, height=h, bump=0.9, bump_dist=0.006)


def mat_palm_roots():
    nm = NodeMat("palm_roots")
    n = nm.noise(nm.vec(nm.obj, (40, 40, 40)), 1.0, detail=4)
    c = nm.mix((0.36, 0.26, 0.19), (0.22, 0.16, 0.12), n)
    return nm.out(c, 0.9, height=n, bump=0.4, bump_dist=0.002)


TRUNK_TEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "SourceArt", "Textures", "Nature")


def mat_trunk_tiling():
    """Preview/export material of slot Trunk: the tiling bark set (UE builds its own M_PalmTrunk)."""
    m = bpy.data.materials.new("Trunk")
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes["Principled BSDF"]

    def img(k, cs):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(os.path.join(TRUNK_TEX, f"T_PalmTrunk_{k}.png"), check_existing=True)
        t.image.colorspace_settings.name = cs
        t.image.alpha_mode = "CHANNEL_PACKED"
        return t
    bc = img("BC", "sRGB")
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = 0.6
    nt.links.new(bc.outputs["Alpha"], mul.inputs[0])
    nt.links.new(mul.outputs[0], mix.inputs[0])
    nt.links.new(bc.outputs["Color"], mix.inputs[6])
    mix.inputs[7].default_value = (0.70, 0.70, 0.63, 1)
    nt.links.new(mix.outputs[2], bs.inputs["Base Color"])
    orm = img("ORM", "Non-Color")
    sp = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(orm.outputs[0], sp.inputs[0])
    nt.links.new(sp.outputs[1], bs.inputs["Roughness"])
    n = img("N", "Non-Color")
    s2 = nt.nodes.new("ShaderNodeSeparateColor")
    c2 = nt.nodes.new("ShaderNodeCombineColor")
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1
    nt.links.new(n.outputs[0], s2.inputs[0])
    nt.links.new(s2.outputs[0], c2.inputs[0])
    nt.links.new(s2.outputs[1], inv.inputs[1])
    nt.links.new(inv.outputs[0], c2.inputs[1])
    nt.links.new(s2.outputs[2], c2.inputs[2])
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(c2.outputs[0], nmap.inputs[1])
    nt.links.new(nmap.outputs[0], bs.inputs["Normal"])
    return m


def mat_rachis():
    nm = NodeMat("palm_rachis", two_sided=True)
    x, y, z = nm.sep(nm.uv)
    n = nm.noise(nm.vec(nm.obj, (30, 30, 30)), 1.0, detail=4)
    c = nm.ramp(nm.sstep(y, 0.0, 3.5), [(0.0, (0.55, 0.50, 0.28)), (0.4, (0.50, 0.56, 0.24)), (1.0, (0.36, 0.48, 0.17))])
    c = nm.mix(c, (0.30, 0.26, 0.16), nm.mul(n, 0.25))
    return nm.out(c, 0.6, height=n, bump=0.3, bump_dist=0.002)


def mat_leaf(name, mid, tip, dry=0.0):
    """Leaflet: u across (0..1, midrib at 0.5), v along (0 = base, 1 = tip)."""
    nm = NodeMat(name, two_sided=True)
    u, v, _ = nm.sep(nm.uv)
    d = nm.math("ABSOLUTE", nm.math("SUBTRACT", u, 0.5))
    midrib = nm.sstep(d, 0.035, 0.0)
    veins = nm.mul(nm.math("SINE", nm.mul(u, 70.0)), 0.5)
    var = nm.noise(nm.obj, 1.6, detail=3)
    spots = nm.sstep(nm.noise(nm.vec(nm.obj, (14, 14, 14)), 1.0, detail=5), 0.62, 0.72)
    c = nm.mix(mid, (mid[0] * 0.8, mid[1] * 0.85, mid[2] * 0.7), var)
    c = nm.mix(c, tip, nm.sstep(v, 0.55 - dry * 0.5, 1.0))
    c = nm.mix(c, (0.70, 0.70, 0.40), nm.mul(midrib, 0.3))
    c = nm.mix(c, (0.42, 0.34, 0.18), nm.mul(spots, 0.5 + dry * 0.4))
    edge = nm.sstep(d, 0.40, 0.5)
    c = nm.mix(c, (0.55, 0.45, 0.22), nm.mul(edge, 0.4 + dry * 0.5))
    h = nm.add(nm.mul(midrib, 0.6), nm.mul(veins, 0.25))
    return nm.out(c, 0.48 + dry * 0.35, height=h, bump=0.35, bump_dist=0.0015)


def mat_coconut(name, green):
    nm = NodeMat(name)
    n = nm.noise(nm.obj, 9.0, detail=6)
    f = nm.noise(nm.vec(nm.obj, (80, 80, 8)), 1.0, detail=4)
    if green:
        c = nm.ramp(n, [(0.3, (0.30, 0.42, 0.13)), (0.6, (0.46, 0.52, 0.16)), (0.9, (0.62, 0.52, 0.20))])
        rough = 0.42
    else:
        c = nm.ramp(n, [(0.3, (0.32, 0.20, 0.11)), (0.65, (0.48, 0.32, 0.17)), (0.95, (0.60, 0.45, 0.28))])
        fib = nm.noise(nm.vec(nm.obj, (160, 160, 12)), 1.0, detail=8, rough=0.75)
        c = nm.mix(c, (0.70, 0.56, 0.36), nm.mul(f, 0.35))
        c = nm.mix(c, (0.20, 0.13, 0.07), nm.mul(nm.sstep(fib, 0.55, 0.75), 0.6))
        f = nm.add(f, nm.mul(fib, 1.5))
        rough = 0.9
    return nm.out(c, rough, height=nm.add(n, nm.mul(f, 0.5)), bump=0.4, bump_dist=0.003)


def mat_sheath():
    nm = NodeMat("palm_sheath", two_sided=True)
    w = nm.noise(nm.vec(nm.obj, (90, 90, 22)), 1.0, detail=7, rough=0.7)
    cr = nm.noise(nm.vec(nm.obj, (22, 22, 90)), 1.0, detail=7, rough=0.7)
    weave = nm.math("MAXIMUM", nm.sstep(w, 0.55, 0.7), nm.sstep(cr, 0.55, 0.7))
    c = nm.mix((0.24, 0.17, 0.10), (0.55, 0.42, 0.26), weave)
    return nm.out(c, 0.93, height=weave, bump=0.8, bump_dist=0.004)


# ================================================================== coconut palm


def _trunk_curve(rng, H, lean, yaw, n=260):
    t = np.linspace(0, 1, n)
    d = np.array([math.cos(yaw), math.sin(yaw), 0.0])
    side = np.array([-d[1], d[0], 0.0])
    off = lean * (np.sin(t * math.pi / 2) ** 1.4)
    off -= lean * 0.18 * np.clip((t - 0.75) / 0.25, 0, 1) ** 2      # crown turns back up to the light
    wob = 0.06 * np.sin(t * 5.3 + rng.random() * 6) * t
    P = np.outer(off, d) + np.outer(wob, side)
    P[:, 2] = t * H
    return P


def _frond(mb, rng, base, yaw, pitch, length, age, M):
    """One pinnate coconut frond: rachis tube + folded leaflets. age 0 young .. 3 dead."""
    seg = 34
    up = np.array([0.0, 0.0, 1.0])
    d0 = np.array([math.sin(pitch) * math.cos(yaw), math.sin(pitch) * math.sin(yaw), math.cos(pitch)])
    pts = [np.array(base, float)]
    d = d0.copy()
    droop = (1.3 + 0.6 * rng.random()) * (1.0 + 0.7 * age)
    step = length / seg
    for i in range(seg):
        s = (i + 1) / seg
        d = d - up * (droop * 0.055 * s)
        d /= np.linalg.norm(d)
        pts.append(pts[-1] + d * step)
    pts = np.array(pts)
    radii = np.linspace(0.042, 0.007, len(pts))
    radii[:4] *= np.array([1.6, 1.35, 1.15, 1.05])
    tube(mb, pts, radii, M["rachis"], sides=7, cap_end=False)

    T, N, B = frames(pts)
    leaf_mat = M["leaf"][min(age, 3)]
    pairs = int(96 + 18 * rng.random())
    s0, s1 = 0.2, 0.985
    dist = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    for j in range(pairs):
        u = j / (pairs - 1)
        s = s0 + (s1 - s0) * u
        k = s * length
        i = int(np.searchsorted(dist, k)) - 1
        i = max(0, min(i, len(pts) - 2))
        f = (k - dist[i]) / max(1e-6, dist[i + 1] - dist[i])
        p = pts[i] * (1 - f) + pts[i + 1] * f
        t_, n_, b_ = T[i], N[i], B[i]
        # local frame of the frond: "side" lies horizontal-ish, "nrm" faces up
        side = np.cross(t_, up)
        if np.linalg.norm(side) < 1e-4:
            side = n_
        side /= np.linalg.norm(side)
        nrm = np.cross(side, t_)
        L = (0.22 + 0.72 * math.sin(math.pi * min(1.0, u * 1.08)) ** 0.75) * (0.9 + 0.2 * rng.random())
        L *= length / 4.0
        if rng.random() < 0.06 + 0.06 * age:
            L *= 0.35 + 0.4 * rng.random()             # torn leaflet
        if age >= 1 and rng.random() < 0.04:
            continue                                     # missing leaflet
        W = 0.013 + 0.011 * math.sin(math.pi * u) ** 0.7
        for sgn in (-1, 1):
            a = math.radians(58 + 12 * rng.random())
            vlift = math.radians((10 if age == 0 else -18 - 12 * age) + 14 * rng.random())
            e = t_ * math.cos(a) + side * sgn * math.sin(a)
            e = e * math.cos(vlift) + nrm * math.sin(vlift)
            e /= np.linalg.norm(e)
            _leaflet(mb, rng, p + side * sgn * 0.006, e, nrm, sgn, L, W, age, leaf_mat)


def _leaflet(mb, rng, p0, e, nrm, sgn, L, W, age, mat, segs=11):
    up = np.array([0.0, 0.0, 1.0])
    pts, dirs = [p0], [e]
    d = e.copy()
    g = (1.1 + 0.7 * rng.random()) * (1 + 0.6 * age)
    for i in range(segs):
        s = (i + 1) / segs
        d = d - up * g * 0.12 * s
        d /= np.linalg.norm(d)
        pts.append(pts[-1] + d * L / segs)
        dirs.append(d)
    rows = []
    uvs = []
    for i, (p, d) in enumerate(zip(pts, dirs)):
        s = i / segs
        w = W * (math.sin(math.pi * min(1.0, 0.12 + s * 0.95)) ** 0.8) * (1.0 - 0.85 * s ** 3)
        across = np.cross(d, nrm)
        across /= np.linalg.norm(across) + 1e-9
        lift = np.cross(across, d)
        fold = w * 0.38                                   # V fold along the midrib
        curl = w * 0.25 * age                             # dry leaflets curl
        left = p - across * w + lift * (-fold * 0.1 + curl)
        mid = p + lift * fold * 0.5
        right = p + across * w + lift * (-fold * 0.1 + curl)
        rows.append([left, mid, right])
        uvs.append([(0.0, s), (0.5, s), (1.0, s)])
    mb.grid(np.array(rows), np.array(uvs), mat)


def _coconut_mesh(mb, c, r, mat, rng, axis=None):
    """Three-sided egg-shaped coconut with ridges, centred at c."""
    axis = np.array(axis if axis is not None else (0, 0, -1.0), float)
    axis /= np.linalg.norm(axis)
    rings, sides = 26, 48
    P = np.array([c + axis * r * 1.2 * (-1 + 2 * i / (rings - 1)) for i in range(rings)])
    radii = []
    for i in range(rings):
        t = i / (rings - 1)
        radii.append(r * max(0.02, math.sin(math.pi * t) ** 0.62) * (1 + 0.08 * (0.5 - t)))

    def tri(i, a):
        return 1.0 + 0.09 * abs(math.cos(1.5 * a)) ** 3 - 0.04 + 0.015 * noise.noise(Vector((math.cos(a) * 18, math.sin(a) * 18, i * 0.9))) + 0.02 * noise.noise(Vector((math.cos(a) * 3, math.sin(a) * 3, i * 0.3)))
    tube(mb, P, radii, mat, sides=sides, radial_fn=tri, cap_end=True)


def build_palm(variant, out, tex):
    rng = np.random.default_rng(4100 + variant)
    random.seed(4100 + variant)
    reset_scene()
    M = {
        "bark": mat_palm_bark(), "roots": mat_palm_roots(), "rachis": mat_rachis(), "sheath": mat_sheath(),
        "nut_g": mat_coconut("nut_green", True), "nut_b": mat_coconut("nut_brown", False),
        "leaf": [mat_leaf("leaf_young", (0.30, 0.48, 0.13), (0.42, 0.52, 0.16)),
                 mat_leaf("leaf_mature", (0.17, 0.33, 0.08), (0.34, 0.40, 0.12)),
                 mat_leaf("leaf_old", (0.42, 0.46, 0.16), (0.62, 0.52, 0.22), dry=0.4),
                 mat_leaf("leaf_dead", (0.50, 0.40, 0.24), (0.42, 0.32, 0.18), dry=1.0)],
    }
    mats = [M["bark"], M["roots"], M["rachis"], M["sheath"], M["nut_g"], M["nut_b"]] + M["leaf"]
    idx = {id(m): i for i, m in enumerate(mats)}
    MI = {k: (idx[id(v)] if not isinstance(v, list) else [idx[id(x)] for x in v]) for k, v in M.items()}

    H = [8.6, 7.1, 9.8][variant] + rng.random() * 0.4
    lean = [1.7, 0.7, 2.6][variant]
    yaw = rng.random() * math.tau
    mb = MeshBuilder()
    # T73: dense trunk (rings are real geometry, ~6 rows per ring) with its own tiling bark (slot Trunk)
    P = _trunk_curve(rng, H, lean, yaw, n=int(H / 0.0125))
    n = len(P)
    t = np.linspace(0, 1, n)
    dist = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    r_base, r_mid, r_top = 0.26, 0.17, 0.14
    radii = r_top + (r_mid - r_top) * (1 - t) + (r_base - r_mid) * np.exp(-t * H / 0.9)
    seed = float(variant * 13.1)
    SIDES = 40
    ua = np.arange(SIDES + 1) / SIDES
    ring_rows = [palm_bark.ring_profile(np.full(SIDES + 1, dv), ua) for dv in dist]
    wear = np.clip((dist - 0.4) / 2.5, 0.35, 1.0)        # rings worn flatter near the foot

    def radial(i, a):
        z = t[i] * H
        k = int(round(a / (2 * math.pi) * SIDES)) % SIDES
        lip, grv = ring_rows[i][0][k], ring_rows[i][1][k]
        bump = (0.030 * lip - 0.016 * grv) * wear[i]
        flare = 0.0
        if z < 0.6:
            flare = (0.6 - z) / 0.6 * 0.35 * max(0.0, noise.noise(Vector((math.cos(a) * 2.5, math.sin(a) * 2.5, seed))) + 0.3)
        fis = 0.010 * noise.noise(Vector((math.cos(a) * 9, math.sin(a) * 9, z * 0.6 + seed)))
        return 1.0 + bump + flare + fis
    tube(mb, P, radii, MI["bark"], sides=SIDES, radial_fn=radial, cap_end=True)

    # adventitious roots fanning out over the sand around the foot
    T0, N0, B0 = frames(P)
    for k in range(int(rng.integers(60, 80))):
        a = rng.random() * math.tau
        z0 = 0.03 + 0.25 * rng.random() ** 1.5
        i0 = int(z0 / H * (n - 1))
        rr0 = radii[i0] * radial(i0, a) * 0.92
        dirr = N0[i0] * math.cos(a) + B0[i0] * math.sin(a)
        start = P[i0] + dirr * rr0
        L = 0.08 + 0.24 * rng.random() ** 1.3
        ss = np.linspace(0, 1, 9)
        out_d = dirr * L * ss[:, None]
        zz = start[2] * (1 - ss) ** 1.6 + 0.004
        pts = np.column_stack([start[0] + out_d[:, 0], start[1] + out_d[:, 1], zz])
        rad0 = 0.010 + 0.010 * rng.random()
        tube(mb, pts, rad0 * (1 - 0.55 * ss), MI["roots"], sides=8, cap_end=True)

    top = P[-1]
    T, N, B = frames(P)
    tdir = T[-1]
    # fibrous sheath collar around the crown
    sp = np.array([top - tdir * 0.55 + tdir * 0.05 * i for i in range(16)])
    sr = np.linspace(r_top * 1.08, r_top * 1.45, 16)
    tube(mb, sp, sr, MI["sheath"], sides=24, cap_end=False,
         radial_fn=lambda i, a: 1 + 0.06 * noise.noise(Vector((math.cos(a) * 4, math.sin(a) * 4, i * 0.4))))

    # fronds: phyllotaxis, older ones lower and drooping
    count = [27, 23, 30][variant]
    for k in range(count):
        frac = k / (count - 1)
        age = 0 if frac > 0.85 else (1 if frac > 0.3 else 2)
        if k < 5:
            age = 3
        pitch = math.radians(22 + (1 - frac) * 62 + rng.random() * 10) if age < 3 else math.radians(150 + rng.random() * 18)
        yawk = k * GOLDEN + rng.random() * 0.2
        base = top - tdir * (0.35 * (1 - frac)) + np.array([math.cos(yawk), math.sin(yawk), 0]) * r_top * 1.1
        length = (3.9 + 1.2 * math.sin(math.pi * min(1, frac * 1.2))) * (0.9 + 0.2 * rng.random())
        if age == 3:
            length *= 0.85
        _frond(mb, rng, base, yawk, pitch, length, age, MI)

    # coconut cluster under the crown
    nuts = [8, 5, 11][variant]
    for k in range(nuts):
        a = k * GOLDEN * 1.3 + rng.random()
        rr = r_top * 1.5 + 0.06 * rng.random()
        c = top - tdir * (0.42 + 0.12 * rng.random()) + np.array([math.cos(a), math.sin(a), 0]) * rr
        mat = MI["nut_g"] if rng.random() < 0.65 else MI["nut_b"]
        _coconut_mesh(mb, c, 0.115 + 0.02 * rng.random(), mat, rng, axis=(math.cos(a) * 0.4, math.sin(a) * 0.4, -1))

    o = mb.build(f"palm{variant}", mats)
    weld(o)
    name = f"PalmCoconut_{'ABC'[variant]}"
    # remember the trunk + root faces and their tiling UVs (u around 0..1, v metres) before the atlas bake
    me = o.data
    trunk_ids = {MI["bark"]}   # roots stay in the atlas (reddish brown, no lichen)
    polys = [p.index for p in me.polygons if p.material_index in trunk_ids]
    is_root = {p.index for p in me.polygons if p.material_index == MI["roots"]}
    uvsrc = me.uv_layers[0].data
    keep = {}
    for pi in polys:
        p = me.polygons[pi]
        su = 0.15 if pi in is_root else 1.0
        for li in p.loop_indices:
            u, v = uvsrc[li].uv
            keep[li] = (u * su, v / palm_bark.TILE_V)

    def trunk_slot(ob):
        ob.data.materials.append(mat_trunk_tiling())
        slot = len(ob.data.materials) - 1
        for pi in polys:
            ob.data.polygons[pi].material_index = slot
        uv = ob.data.uv_layers["UVMap"].data
        for li, val in keep.items():
            uv[li].uv = val

    meta = export_asset(name, "Nature", out_root=out, tex=tex, two_sided=True, foliage=True,
                        collision="bands:palm_trunk:4", material="M_Foliage", post_bake=trunk_slot,
                        notes="Кокосовая пальма: настоящая геометрия листьев (Nanite foliage), без альфы. "
                              "Слот 0 — крона (атлас, M_Foliage, двусторонний, Two Sided Foliage). "
                              "Слот 1 Trunk (T73) — ствол и корни с тайлящейся корой "
                              "SourceArt/Textures/Nature/T_PalmTrunk_BC/N/ORM: U = окружность ствола (0..1), "
                              "V = 2,4 м ствола на тайл; альфа BC = маска лишайника. Материал M_PalmTrunk "
                              "(tools/ue/import_t73_palm_trunks.py). Ветер: ствол качается слабо, листья сильнее "
                              "(World Position Offset по высоте), у ствола и кроны должен быть один и тот же WPO.")
    meta["material_slots"] = ["M_Foliage", "Trunk"]
    meta["trunk_textures"] = {k: f"SourceArt/Textures/Nature/T_PalmTrunk_{k}.png" for k in ("BC", "N", "ORM")}
    with open(os.path.join(out, "Nature", name, "asset.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return meta


# ================================================================== coastal rocks


def mat_rock(variant):
    nm = NodeMat(f"rock_coastal_{variant}")
    x, y, z = nm.sep(nm.obj)
    big = nm.noise(nm.obj, 0.7, detail=3)
    fine = nm.noise(nm.obj, 9.0, detail=8, rough=0.6)
    grain = nm.noise(nm.obj, 60.0, detail=4)
    strata = nm.math("SINE", nm.add(nm.mul(z, 14.0), nm.mul(nm.noise(nm.obj, 1.4), 6.0)))
    pal = [((0.50, 0.48, 0.44), (0.36, 0.34, 0.31)), ((0.42, 0.40, 0.38), (0.27, 0.26, 0.25)),
           ((0.58, 0.54, 0.47), (0.43, 0.39, 0.33)), ((0.33, 0.31, 0.30), (0.20, 0.19, 0.19))][variant % 4]
    c = nm.mix(pal[0], pal[1], big)
    c = nm.mix(c, (pal[0][0] * 1.15, pal[0][1] * 1.15, pal[0][2] * 1.12), nm.mul(nm.sstep(strata, 0.6, 1.0), 0.35))
    c = nm.mix(c, (0.15, 0.14, 0.13), nm.mul(nm.sstep(fine, 0.62, 0.4), 0.35))
    c = nm.mix(c, (0.75, 0.73, 0.68), nm.mul(grain, 0.12), "OVERLAY")
    lich = nm.mul(nm.sstep(nm.noise(nm.obj, 3.0, detail=6), 0.58, 0.68), nm.sstep(z, 0.35, 0.6))
    c = nm.mix(c, (0.70, 0.62, 0.40), nm.mul(lich, 0.55))
    wet = nm.sstep(z, 0.28, 0.08)
    barn = nm.mul(nm.sstep(nm.voronoi(nm.obj, 45.0), 0.18, 0.08), nm.sstep(z, 0.35, 0.12))
    c = nm.mix(c, (0.13, 0.12, 0.11), nm.mul(wet, 0.55))
    c = nm.mix(c, (0.72, 0.70, 0.64), nm.mul(barn, 0.8))
    rough = nm.remap(wet, 0.0, 1.0, 0.9, 0.55)
    h = nm.add(nm.add(nm.mul(fine, 0.6), nm.mul(grain, 0.2)), nm.mul(barn, 0.5))
    return nm.out(c, rough, height=h, bump=0.7, bump_dist=0.01)


def build_rock(variant, out, tex):
    reset_scene()
    rng = np.random.default_rng(5200 + variant)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=7, radius=1.0)
    o = bpy.context.active_object
    o.name = f"rock{variant}"
    # Unwrap the smooth sphere: a few large islands. After displacement smart UV would cut
    # the noisy surface into thousands of slivers (dark spots, seams).
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(70), island_margin=0.004, area_weight=0.0)
    bpy.ops.object.mode_set(mode="OBJECT")
    o.data.uv_layers[0].name = "UVMap"
    sx, sy, sz = [(1.6, 1.15, 0.75), (1.0, 0.9, 0.95), (2.3, 1.2, 0.6), (0.7, 0.6, 0.55)][variant]
    seed = Vector((variant * 7.3, variant * 3.1, 11.0))
    vs = o.data.vertices
    co = np.empty(len(vs) * 3, np.float64)
    vs.foreach_get("co", co)
    co = co.reshape(-1, 3)
    out_co = np.empty_like(co)
    for i, p in enumerate(co):
        v = Vector(p)
        q = v * 1.3 + seed
        d = 0.22 * noise.noise(q * 0.8)
        d += 0.16 * noise.ridged_multi_fractal(q * 1.6, 0.9, 2.1, 5, 0.9, 2.0) * 0.5
        cell = noise.voronoi(q * 2.2)[0]
        d -= 0.22 * min(cell[0], 0.5) ** 0.7
        d += 0.03 * noise.noise(q * 9.0)
        r = 1.0 + d
        w = Vector((v.x * sx, v.y * sy, v.z * sz)) * r
        out_co[i] = w
    zmin = out_co[:, 2].min()
    floor = zmin + (out_co[:, 2].max() - zmin) * 0.18
    out_co[:, 2] = np.where(out_co[:, 2] < floor, floor - (floor - out_co[:, 2]) * 0.15, out_co[:, 2])
    vs.foreach_set("co", out_co.ravel())
    o.data.update()
    for poly in o.data.polygons:
        poly.use_smooth = True
    o.data.materials.append(mat_rock(variant))
    name = f"RockCoastal_{'ABCD'[variant]}"
    return export_asset(name, "Nature", out_root=out, tex=tex, collision="hull", material="M_Prop", uv="keep",
                        notes="Прибрежный камень: тёмная мокрая полоса снизу, усоногие, лишайник сверху. "
                              "Ставить с утоплением 10–20 см в песок. Nanite.")


# ================================================================== beach bush


def mat_bush_leaf():
    nm = NodeMat("bush_leaf", two_sided=True)
    u, v, _ = nm.sep(nm.uv)
    du = nm.math("ABSOLUTE", nm.math("SUBTRACT", u, 0.5))
    rad = nm.math("LENGTH", nm.vec(nm.uv, (1, 1, 0), (-0.5, -0.5, 0))) if False else nm.math("SQRT", nm.add(nm.mul(nm.math("SUBTRACT", u, 0.5), nm.math("SUBTRACT", u, 0.5)), nm.mul(nm.math("SUBTRACT", v, 0.5), nm.math("SUBTRACT", v, 0.5))))
    vein = nm.sstep(nm.math("ABSOLUTE", nm.math("SINE", nm.mul(nm.math("ARCTAN2", nm.math("SUBTRACT", v, 0.5), nm.math("SUBTRACT", u, 0.5)), 7.0))), 0.08, 0.0)
    var = nm.noise(nm.obj, 2.2, detail=3)
    c = nm.mix((0.20, 0.36, 0.10), (0.32, 0.44, 0.13), var)
    c = nm.mix(c, (0.62, 0.30, 0.22), nm.mul(nm.add(nm.mul(vein, 0.6), nm.sstep(du, 0.06, 0.0)), 0.5))
    c = nm.mix(c, (0.55, 0.48, 0.22), nm.mul(nm.sstep(rad, 0.38, 0.5), 0.35))
    spots = nm.sstep(nm.noise(nm.vec(nm.obj, (18, 18, 18)), 1.0, detail=5), 0.64, 0.74)
    c = nm.mix(c, (0.40, 0.30, 0.16), nm.mul(spots, 0.5))
    return nm.out(c, 0.35, height=vein, bump=0.25, bump_dist=0.001)


def mat_stem():
    nm = NodeMat("bush_stem")
    n = nm.noise(nm.vec(nm.obj, (40, 40, 6)), 1.0, detail=5)
    c = nm.mix((0.36, 0.27, 0.19), (0.22, 0.16, 0.11), n)
    return nm.out(c, 0.85, height=n, bump=0.5, bump_dist=0.003)


def _leaf_disc(mb, c, nrm, fwd, size, mat, rng, segs=18):
    nrm = nrm / np.linalg.norm(nrm)
    fwd = fwd - nrm * np.dot(fwd, nrm)
    fwd /= np.linalg.norm(fwd) + 1e-9
    side = np.cross(nrm, fwd)
    ctr = mb.add_verts([c + nrm * size * 0.05])
    ring = []
    for k in range(segs):
        a = k / segs * math.tau
        r = size * (1.0 - 0.12 * math.cos(a) ** 2) * (0.95 + 0.1 * rng.random())
        cup = size * 0.22 * (0.5 + 0.5 * math.cos(2 * a))
        ring.append(c + fwd * math.cos(a) * r + side * math.sin(a) * r * 0.9 + nrm * cup)
    b = mb.add_verts(ring)
    for k in range(segs):
        a0, a1 = k / segs * math.tau, (k + 1) / segs * math.tau
        mb.face((ctr, b + k, b + (k + 1) % segs),
                ((0.5, 0.5), (0.5 + 0.5 * math.cos(a0), 0.5 + 0.5 * math.sin(a0)), (0.5 + 0.5 * math.cos(a1), 0.5 + 0.5 * math.sin(a1))), mat)


def build_bush(out, tex):
    reset_scene()
    rng = np.random.default_rng(6300)
    mats = [mat_stem(), mat_bush_leaf()]
    mb = MeshBuilder()
    up = np.array([0, 0, 1.0])
    tips = []
    for s in range(9):
        a = s / 9 * math.tau + rng.random() * 0.5
        out_d = np.array([math.cos(a), math.sin(a), 0])
        L = 0.9 + 0.5 * rng.random()
        pts = [np.array([0, 0, 0.0]) + out_d * 0.05]
        d = out_d * 0.55 + up * 0.85
        for i in range(10):
            d = d + (rng.random(3) - 0.5) * 0.15
            d[2] = max(d[2], 0.25)
            d /= np.linalg.norm(d)
            pts.append(pts[-1] + d * L / 10)
        tube(mb, np.array(pts), np.linspace(0.028, 0.008, len(pts)), 0, sides=7)
        for j in (4, 6, 8):
            bd = d + out_d * 0.6 + (rng.random(3) - 0.5) * 0.6
            bd /= np.linalg.norm(bd)
            bp = [pts[j]]
            for i in range(5):
                bp.append(bp[-1] + bd * 0.07)
            tube(mb, np.array(bp), np.linspace(0.012, 0.004, len(bp)), 0, sides=5)
            tips.append((bp[-1], bd))
        tips.append((pts[-1], d))
    for tip, d in tips:
        for k in range(int(14 + rng.integers(0, 8))):
            off = (rng.random(3) - 0.5) * np.array([0.32, 0.32, 0.22])
            c = tip + off
            nrm = up * 0.8 + (c - tip) * 1.5 + (rng.random(3) - 0.5) * 0.6
            fwd = (c - tip) + d * 0.2 + (rng.random(3) - 0.5) * 0.2
            _leaf_disc(mb, c, nrm, fwd, 0.055 + 0.035 * rng.random(), 1, rng)
    o = mb.build("bush", mats)
    weld(o)
    return export_asset("BushBeach_A", "Nature", out_root=out, tex=tex, two_sided=True, foliage=True,
                        collision="none", material="M_Foliage",
                        notes="Приморский куст с круглыми глянцевыми листьями (вымышленный вид). Без коллизии: "
                              "сквозь него проходят. Листья двусторонние.")


# ================================================================== driftwood


def mat_driftwood():
    nm = NodeMat("driftwood")
    x, y, z = nm.sep(nm.obj)
    grain = nm.noise(nm.vec(nm.obj, (2.0, 30.0, 30.0)), 1.0, detail=8, rough=0.65, distortion=0.4)
    crack = nm.sstep(nm.noise(nm.vec(nm.obj, (1.0, 14.0, 14.0)), 1.0, detail=7), 0.40, 0.30)
    patch = nm.noise(nm.obj, 1.2, detail=3)
    c = nm.mix((0.62, 0.60, 0.56), (0.45, 0.42, 0.38), patch)
    c = nm.mix(c, (0.85, 0.82, 0.76), nm.mul(grain, 0.35), "OVERLAY")
    c = nm.mix(c, (0.22, 0.19, 0.16), nm.mul(crack, 0.85))
    sand = nm.mul(nm.sstep(z, 0.05, -0.05), 0.4)
    c = nm.mix(c, (0.70, 0.62, 0.48), sand)
    h = nm.math("SUBTRACT", nm.mul(grain, 0.7), nm.mul(crack, 0.8))
    return nm.out(c, 0.88, height=h, bump=1.0, bump_dist=0.008)


def build_driftwood(out, tex):
    reset_scene()
    rng = np.random.default_rng(7400)
    m = mat_driftwood()
    mb = MeshBuilder()
    L = 2.7
    n = 120
    t = np.linspace(0, 1, n)
    P = np.stack([t * L - L / 2, 0.08 * np.sin(t * 3.0), 0.16 - 0.03 * t + 0.02 * np.sin(t * 7)], 1)
    radii = 0.17 * (1 - 0.45 * t) * (1 + 0.5 * np.exp(-t * 14))

    def rad(i, a):
        q = Vector((math.cos(a) * 3, math.sin(a) * 3, t[i] * 18))
        fis = 0.09 * abs(noise.noise(Vector((math.cos(a) * 10, math.sin(a) * 10, t[i] * 4))))
        broken = 1.0
        if t[i] > 0.96:
            broken = max(0.2, 1 - (t[i] - 0.96) / 0.04 * (0.5 + 0.5 * noise.noise(q)))
        return (1 + 0.06 * noise.noise(q) - fis) * broken
    tube(mb, P, radii, 0, sides=28, radial_fn=rad, cap_end=True, cap_start=True)
    for k, (tt, ang) in enumerate(((0.3, 1.0), (0.55, -2.0), (0.72, 2.4))):
        i = int(tt * (n - 1))
        d = np.array([0.35, math.cos(ang), math.sin(ang) * 0.6 + 0.3])
        d /= np.linalg.norm(d)
        base = P[i]
        bp = [base + d * radii[i] * 0.6 * j for j in range(2)]
        nb = 8 + k * 2
        for j in range(nb):
            bend = np.array([0.0, 0.0, 0.004 * j * (1 if k % 2 else -1)])
            bp.append(bp[-1] + d * 0.05 + bend)
        br = np.linspace(radii[i] * 0.45, radii[i] * 0.22, len(bp))
        nbp = len(bp)

        def jag(ii, a, k=k, nbp=nbp):
            # Splintered break: the last rings get ragged, the very tip collapses unevenly.
            tip = max(0.0, (ii - (nbp - 3)) / 2.0)
            q = Vector((math.cos(a) * 4 + k * 5, math.sin(a) * 4, ii * 0.7))
            rag = 1.0 - tip * (0.35 + 0.5 * abs(noise.noise(q * 2.0)))
            return max(0.15, rag + 0.05 * noise.noise(q * 6.0))
        tube(mb, np.array(bp), br, 0, sides=16, radial_fn=jag, cap_end=True)
    o = mb.build("driftwood", [m])
    weld(o)
    return export_asset("Driftwood_A", "Nature", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        notes="Выбеленная морем коряга с обломанными сучьями. Лежит на песке, слегка утопить.")


# ================================================================== coconut (item / pickup)


def build_coconut(out, tex):
    reset_scene()
    rng = np.random.default_rng(8500)
    mb = MeshBuilder()
    _coconut_mesh(mb, np.array([0, 0, 0.13]), 0.12, 0, rng, axis=(0.15, 0, 1))
    cap = np.array([[0, 0, 0.27], [0.004, 0, 0.29], [0.01, 0, 0.31]])
    tube(mb, cap, [0.02, 0.016, 0.01], 1, sides=8)
    o = mb.build("coconut", [mat_coconut("nut_brown", False), mat_stem()])
    weld(o)
    return export_asset("Coconut_A", "Items", out_root=out, tex=min(tex, 1024), collision="hull", material="M_Prop",
                        notes="Кокос-предмет (подбирается). Тот же меш годится для кучки кокосов у пальмы.")


BUILDERS = {
    "PalmCoconut_A": lambda out, tex: build_palm(0, out, tex),
    "PalmCoconut_B": lambda out, tex: build_palm(1, out, tex),
    "PalmCoconut_C": lambda out, tex: build_palm(2, out, tex),
    "RockCoastal_A": lambda out, tex: build_rock(0, out, tex),
    "RockCoastal_B": lambda out, tex: build_rock(1, out, tex),
    "RockCoastal_C": lambda out, tex: build_rock(2, out, tex),
    "RockCoastal_D": lambda out, tex: build_rock(3, out, tex),
    "BushBeach_A": build_bush,
    "Driftwood_A": build_driftwood,
    "Coconut_A": build_coconut,
}


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("names", nargs="*")
    p.add_argument("--out", default="SourceArt/Models")
    p.add_argument("--tex", type=int, default=2048)
    a = p.parse_args(argv)
    for n in a.names or list(BUILDERS):
        BUILDERS[n](a.out, a.tex)


if __name__ == "__main__":
    main(sys.argv[1:])
