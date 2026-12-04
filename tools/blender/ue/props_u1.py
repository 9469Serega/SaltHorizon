"""Salt Horizon U1 props for UE5 (T11): stone knife, spear, three reef fish, shells,
starfish, beach grass, pebbles. Real geometry (Nanite where it helps), procedural
materials baked to one 2K/1K PBR set by ue_export.

    python tools/blender/ue/props_u1.py [--out SourceArt/Models] [--tex 2048] [names...]

Fish are static meshes, nose along +X: Antigravity animates them with a sine sway in the
material (World Position Offset), which is how large schools stay cheap.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector, noise  # noqa: E402

from hero_lib import MeshBuilder, NodeMat, reset_scene, tube, weld  # noqa: E402
from ue_export import export_asset  # noqa: E402


# ================================================================== shared geometry


def slab(mb, top, thick_fn, mat, uv_scale=1.0):
    """Closed thin plate from a (R, C, 3) mid-surface grid: offset +/- along the grid normal
    by thick_fn(r, c)/2 and stitch the border. Used for blades and fins."""
    R, C = top.shape[:2]
    du = np.gradient(top, axis=1)
    dv = np.gradient(top, axis=0)
    n = np.cross(du, dv)
    n /= np.linalg.norm(n, axis=2, keepdims=True) + 1e-12
    th = np.array([[thick_fn(r, c) for c in range(C)] for r in range(R)])[..., None] * 0.5
    up, dn = top + n * th, top - n * th
    uv = np.stack(np.meshgrid(np.linspace(0, uv_scale, C), np.linspace(0, uv_scale, R)), -1)
    a = mb.grid(up, uv, mat)
    b = mb.grid(dn, uv, mat, flip=True)
    ring = [(0, c) for c in range(C)] + [(r, C - 1) for r in range(1, R)] + \
           [(R - 1, c) for c in range(C - 2, -1, -1)] + [(r, 0) for r in range(R - 2, 0, -1)]
    for k in range(len(ring)):
        (r0, c0), (r1, c1) = ring[k], ring[(k + 1) % len(ring)]
        i0, i1 = r0 * C + c0, r1 * C + c1
        mb.face((a + i0, b + i0, b + i1, a + i1), ((0, 0), (0, 0.01), (0.01, 0.01), (0.01, 0)), mat)


def lashing(mb, centre, axis, radius, length, turns, mat, cord=0.0028, phase=0.0):
    """Vine/fibre cord wound around a shaft."""
    axis = np.asarray(axis, float)
    axis /= np.linalg.norm(axis)
    ref = np.array([0, 0, 1.0]) if abs(axis[2]) < 0.9 else np.array([1.0, 0, 0])
    e1 = np.cross(axis, ref)
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(axis, e1)
    n = int(turns * 24)
    pts = []
    for i in range(n):
        t = i / (n - 1)
        a = phase + t * turns * math.tau
        r = radius + cord * (1.0 + 0.3 * math.sin(a * 3.0))
        pts.append(centre + axis * (t - 0.5) * length + (e1 * math.cos(a) + e2 * math.sin(a)) * r)
    tube(mb, np.array(pts), np.full(n, cord), mat, sides=8, cap_end=True, cap_start=True)


def knapped_blade(mb, base, axis, side, length, width, thick, mat, seed, rows=48, cols=24):
    """Flint blade: leaf outline, lens section, conchoidal flake scars, ragged edge."""
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    side = np.asarray(side, float) / np.linalg.norm(side)
    nrm = np.cross(axis, side)
    pts = np.zeros((rows, cols, 3))
    sv = Vector((seed * 3.1, seed * 1.7, 0.0))
    for r in range(rows):
        s = r / (rows - 1)
        w = width * max(0.04, math.sin(math.pi * min(1.0, 0.12 + s * 0.88)) ** 0.75) * (1 - 0.25 * s)
        for c in range(cols):
            x = -1 + 2 * c / (cols - 1)
            edge = 1.0 + 0.07 * noise.noise(sv + Vector((s * 22, x * 0.5, 0)))
            pts[r, c] = base + axis * length * s + side * x * w * edge
    scars = {}

    def thick_fn(r, c):
        s = r / (rows - 1)
        x = -1 + 2 * c / (cols - 1)
        lens = max(0.0, 1 - x * x) ** 0.6 * (1 - 0.7 * s) + 0.04
        q = sv + Vector((s * 6.0, x * 2.2, 0.0))
        cell = noise.voronoi(q)[0][0]
        scar = 0.25 * min(cell, 0.6) ** 1.6
        return thick * max(0.08, lens - scar)
    slab(mb, pts, thick_fn, mat)
    return pts


# ================================================================== materials


def mat_wood_handle():
    nm = NodeMat("handle_wood")
    g = nm.noise(nm.vec(nm.obj, (8, 8, 120)), 1.0, detail=6, rough=0.6)
    k = nm.noise(nm.obj, 25.0, detail=3)
    c = nm.mix((0.46, 0.34, 0.22), (0.30, 0.21, 0.13), g)
    c = nm.mix(c, (0.22, 0.15, 0.09), nm.mul(nm.sstep(k, 0.62, 0.75), 0.6))
    return nm.out(c, 0.72, height=g, bump=0.5, bump_dist=0.0015)


def mat_flint():
    nm = NodeMat("flint")
    v = nm.voronoi(nm.vec(nm.obj, (18, 18, 18)), 1.0)
    n = nm.noise(nm.obj, 40.0, detail=6)
    c = nm.ramp(n, [(0.25, (0.17, 0.17, 0.19)), (0.55, (0.30, 0.29, 0.30)), (0.85, (0.46, 0.43, 0.40))])
    c = nm.mix(c, (0.62, 0.58, 0.52), nm.mul(nm.sstep(v, 0.05, 0.0), 0.5))
    return nm.out(c, nm.remap(n, 0.3, 0.8, 0.28, 0.5), height=v, bump=0.35, bump_dist=0.001)


def mat_cord():
    nm = NodeMat("vine_cord")
    f = nm.noise(nm.vec(nm.obj, (300, 300, 300)), 1.0, detail=4)
    c = nm.mix((0.42, 0.36, 0.20), (0.27, 0.23, 0.12), f)
    return nm.out(c, 0.9, height=f, bump=0.6, bump_dist=0.0008)


def mat_fish(name, back, side, belly, pattern):
    """Fish skin: colour by height (dark back, light belly), scale pattern in UV, wet gloss."""
    nm = NodeMat(name)
    x, y, z = nm.sep(nm.obj)
    u, v, _ = nm.sep(nm.uv)
    h = nm.remap(z, -0.6, 0.6)                       # body is scaled into about +/-0.6 below
    c = nm.ramp(h, [(0.0, belly), (0.45, side), (0.8, back), (1.0, back)])
    scales = nm.voronoi(nm.vec(nm.uv, (70, 26, 1)), 1.0, feature="F1")
    edge = nm.sstep(scales, 0.25, 0.5)
    if pattern == "stripes":       # snapper: soft vertical bands
        band = nm.sstep(nm.math("SINE", nm.mul(x, 28.0)), 0.55, 0.9)
        c = nm.mix(c, (0.62, 0.12, 0.10), nm.mul(band, nm.sstep(h, 0.3, 0.6)))
    elif pattern == "parrot":      # parrotfish: patchy turquoise over green, pink edges
        p = nm.noise(nm.obj, 6.0, detail=3)
        c = nm.mix(c, (0.15, 0.62, 0.58), nm.mul(nm.sstep(p, 0.45, 0.6), 0.7))
        c = nm.mix(c, (0.85, 0.45, 0.55), nm.mul(edge, 0.25))
    else:                          # mackerel-like: wavy dark bars on the back
        wav = nm.math("SINE", nm.add(nm.mul(x, 45.0), nm.mul(nm.math("SINE", nm.mul(z, 30.0)), 2.0)))
        c = nm.mix(c, (0.05, 0.12, 0.18), nm.mul(nm.sstep(wav, 0.3, 0.8), nm.sstep(h, 0.62, 0.75)))
    c = nm.mix(c, (0.0, 0.0, 0.0), nm.mul(edge, 0.12))
    return nm.out(c, 0.28, height=edge, bump=0.25, bump_dist=0.0008)


def mat_fin(name, col):
    nm = NodeMat(name)
    u, v, _ = nm.sep(nm.uv)
    ray = nm.sstep(nm.math("ABSOLUTE", nm.math("SINE", nm.mul(u, 60.0))), 0.85, 1.0)
    c = nm.mix(col, (0.08, 0.06, 0.06), nm.mul(ray, 0.35))
    c = nm.mix(c, (0.9, 0.85, 0.75), nm.mul(nm.sstep(v, 0.75, 1.0), 0.25))
    return nm.out(c, 0.35, height=ray, bump=0.2, bump_dist=0.0005)


def mat_eye():
    nm = NodeMat("fish_eye")
    n = nm.noise(nm.obj, 400.0, detail=2)
    c = nm.mix((0.01, 0.01, 0.012), (0.55, 0.45, 0.20), nm.mul(nm.sstep(n, 0.6, 0.75), 0.4))
    return nm.out(c, 0.04)


def mat_shell(name, a, b, ribs=40.0):
    nm = NodeMat(name)
    u, v, _ = nm.sep(nm.uv)
    rib = nm.math("ABSOLUTE", nm.math("SINE", nm.mul(u, ribs)))
    growth = nm.sstep(nm.math("FRACT", nm.mul(v, 14.0)), 0.8, 1.0)
    n = nm.noise(nm.obj, 30.0, detail=4)
    c = nm.mix(a, b, nm.add(nm.mul(rib, 0.4), nm.mul(n, 0.6)))
    c = nm.mix(c, (0.95, 0.92, 0.85), nm.mul(growth, 0.35))
    return nm.out(c, 0.55, height=nm.add(rib, growth), bump=0.6, bump_dist=0.001)


def mat_starfish():
    nm = NodeMat("starfish")
    v = nm.voronoi(nm.vec(nm.obj, (60, 60, 60)), 1.0)
    bumps = nm.sstep(v, 0.35, 0.0)
    c = nm.mix((0.78, 0.36, 0.16), (0.95, 0.70, 0.40), bumps)
    return nm.out(c, 0.75, height=bumps, bump=0.8, bump_dist=0.002)


def mat_pebble():
    nm = NodeMat("pebble")
    n = nm.noise(nm.obj, 18.0, detail=5)
    v = nm.voronoi(nm.vec(nm.obj, (7, 7, 7)), 1.0, out="Color")
    x, y, z = nm.sep(v)
    c = nm.ramp(x, [(0.0, (0.45, 0.42, 0.38)), (0.35, (0.62, 0.58, 0.52)), (0.7, (0.32, 0.30, 0.29)), (1.0, (0.74, 0.70, 0.62))])
    c = nm.mix(c, (0.2, 0.2, 0.2), nm.mul(n, 0.2))
    return nm.out(c, 0.6, height=n, bump=0.3, bump_dist=0.001)


def mat_grass():
    nm = NodeMat("beach_grass", two_sided=True)
    u, v, _ = nm.sep(nm.uv)
    n = nm.noise(nm.obj, 4.0, detail=3)
    c = nm.ramp(v, [(0.0, (0.40, 0.42, 0.20)), (0.35, (0.42, 0.55, 0.20)), (0.8, (0.62, 0.62, 0.30)), (1.0, (0.78, 0.70, 0.45))])
    c = nm.mix(c, (0.70, 0.62, 0.38), nm.mul(nm.sstep(n, 0.55, 0.7), 0.5))
    vein = nm.sstep(nm.math("ABSOLUTE", nm.math("SUBTRACT", u, 0.5)), 0.06, 0.0)
    return nm.out(c, 0.62, height=vein, bump=0.3, bump_dist=0.0005)


# ================================================================== tools


def build_knife(out, tex):
    reset_scene()
    mb = MeshBuilder()
    L = 0.15
    P = np.array([[x, 0.0, 0.0006 * math.sin(x * 40)] for x in np.linspace(0, L, 30)])
    radii = 0.0135 * (1 + 0.06 * np.sin(np.linspace(0, 9, 30))) * np.where(np.linspace(0, 1, 30) < 0.06, 0.85, 1.0)

    def bark(i, a):
        return 1.0 + 0.04 * noise.noise(Vector((math.cos(a) * 3, math.sin(a) * 3, i * 0.4)))
    tube(mb, P, radii, 0, sides=20, radial_fn=bark, cap_end=False, cap_start=True)
    # blade sits in a split at the end of the handle
    knapped_blade(mb, np.array([L - 0.03, 0, 0]), (1, 0, 0.02), (0, 0, 1), 0.13, 0.021, 0.008, 1, seed=1)
    lashing(mb, np.array([L - 0.012, 0, 0]), (1, 0, 0), 0.0145, 0.03, 7.5, 2)
    o = mb.build("knife", [mat_wood_handle(), mat_flint(), mat_cord()])
    weld(o)
    return export_asset("Knife_Stone_A", "Items", out_root=out, tex=min(tex, 1024), collision="hull",
                        origin="none", material="M_Prop",
                        sockets={"Grip": [0.06, 0, 0]},
                        notes="Каменный нож: рукоять из ветки, кремнёвое лезвие, обмотка лианой. "
                              "Начало координат — у торца рукояти, лезвие вдоль +X (в UE — вперёд). "
                              "Хват руки примерно в 6 см от торца.")


def build_spear(out, tex):
    reset_scene()
    mb = MeshBuilder()
    L = 1.95
    n = 90
    t = np.linspace(0, 1, n)
    P = np.stack([t * L, 0.012 * np.sin(t * 2.4), 0.008 * np.sin(t * 4.0 + 1)], 1)
    radii = 0.016 * (1 - 0.28 * t) * (1 + 0.03 * np.sin(t * 40))

    def bark(i, a):
        return 1.0 + 0.05 * noise.noise(Vector((math.cos(a) * 3, math.sin(a) * 3, i * 0.25)))
    tube(mb, P, radii, 0, sides=16, radial_fn=bark, cap_end=False, cap_start=True)
    knapped_blade(mb, P[-1] - np.array([0.035, 0, 0]), (1, 0, 0.0), (0, 0.2, 1), 0.15, 0.03, 0.011, 1, seed=2)
    lashing(mb, P[-1] - np.array([0.012, 0, 0]), (1, 0, 0), radii[-1] + 0.001, 0.045, 10, 2)
    lashing(mb, P[int(n * 0.42)], (1, 0, 0), radii[int(n * 0.42)] + 0.001, 0.09, 16, 2, phase=1.0)  # grip wrap
    o = mb.build("spear", [mat_wood_handle(), mat_flint(), mat_cord()])
    weld(o)
    return export_asset("Spear_A", "Items", out_root=out, tex=tex, collision="hull", origin="none",
                        material="M_Prop", sockets={"Grip": [0.82, 0, 0], "Tip": [2.08, 0, 0]},
                        notes="Копьё: древко 1,95 м, кремнёвый наконечник, обмотка у наконечника и под хват. "
                              "Начало — у заднего торца, остриё вдоль +X. Сокеты Grip (хват) и Tip (остриё).")


# ================================================================== fish

FISH = {
    # name: (length m, height ratio, width ratio, back, side, belly, pattern, fin colour)
    "Fish_Snapper_A": (0.42, 0.34, 0.13, (0.55, 0.13, 0.12), (0.88, 0.35, 0.30), (0.95, 0.80, 0.72), "stripes", (0.85, 0.30, 0.25)),
    "Fish_Parrot_A": (0.46, 0.33, 0.15, (0.12, 0.40, 0.30), (0.25, 0.60, 0.45), (0.70, 0.78, 0.55), "parrot", (0.30, 0.65, 0.70)),
    "Fish_Mackerel_A": (0.36, 0.20, 0.11, (0.10, 0.28, 0.36), (0.55, 0.62, 0.66), (0.93, 0.94, 0.92), "waves", (0.45, 0.50, 0.45)),
}


def build_fish(name, out, tex):
    reset_scene()
    L, hr, wr, back, side, belly, pattern, fin = FISH[name]
    mb = MeshBuilder()
    rings, sides = 64, 36
    H, W = L * hr, L * wr
    pts = np.zeros((rings, sides + 1, 3))
    uvs = np.zeros((rings, sides + 1, 2))
    for i in range(rings):
        s = i / (rings - 1)                       # 0 = nose, 1 = tail base
        prof = math.sin(math.pi * min(1.0, 0.04 + s * 0.96) ** 0.85) ** 0.8
        hh = H * 0.5 * max(0.06, prof) * (1 - 0.55 * s ** 3)
        ww = W * 0.5 * max(0.05, prof) * (1 - 0.65 * s ** 2)
        zc = H * 0.06 * math.sin(math.pi * s) - (H * 0.08 if s < 0.12 else 0) * (1 - s / 0.12)
        for k in range(sides + 1):
            a = k / sides * math.tau
            ca, sa = math.cos(a), math.sin(a)
            belly_flat = 1.0 - 0.12 * max(0.0, -sa)
            pts[i, k] = (L * 0.5 - s * L * 0.82, ww * ca * belly_flat, zc + hh * sa)
            uvs[i, k] = (k / sides, s)
    base = mb.grid(pts, uvs, 0, flip=True)
    nose = mb.add_verts([pts[0].mean(0) + np.array([0.004, 0, 0])])
    for k in range(sides):
        mb.face((base + k, base + k + 1, nose), ((0, 0), (0.02, 0), (0.01, 0.01)), 0)
    tail_x = pts[-1, 0, 0]
    tail_ring = base + (rings - 1) * (sides + 1)
    cap = mb.add_verts([pts[-1].mean(0) - np.array([0.003, 0, 0])])
    for k in range(sides):
        mb.face((tail_ring + k + 1, tail_ring + k, cap), ((0, 0), (0.02, 0), (0.01, 0.01)), 0)

    def fin_grid(root_a, root_b, tip_fn, rows=10, cols=14):
        g = np.zeros((rows, cols, 3))
        for r in range(rows):
            f = r / (rows - 1)
            ra = root_a + (root_b - root_a) * f
            for c in range(cols):
                e = c / (cols - 1)
                g[r, c] = ra + tip_fn(f, e) * e
        return g

    th = lambda r, c: 0.0016  # noqa: E731
    # tail fin (forked)
    tl = L * 0.24
    tail = fin_grid(np.array([tail_x + 0.004, 0, -H * 0.06]), np.array([tail_x + 0.004, 0, H * 0.06]),
                    lambda f, e: np.array([-tl * (1 - 0.45 * math.cos((f - 0.5) * math.pi) ** 2), 0, (f - 0.5) * tl * 2.1]))
    slab(mb, tail, th, 1)
    # dorsal fin along the back
    d0, d1 = 0.32, 0.80
    dors = np.zeros((14, 10, 3))
    for r in range(14):
        s = d0 + (d1 - d0) * r / 13
        i = int(s * (rings - 1))
        top = pts[i, sides // 4]
        hgt = H * (0.28 if pattern != "waves" else 0.16) * math.sin(math.pi * (r / 13) ** 0.7)
        for c in range(10):
            e = c / 9
            dors[r, c] = top + np.array([-0.012 * e, 0, hgt * e - 0.004])
    slab(mb, dors, th, 1)
    # anal fin and pectoral fins
    anal = np.zeros((8, 8, 3))
    for r in range(8):
        s = 0.62 + 0.18 * r / 7
        i = int(s * (rings - 1))
        bot = pts[i, 3 * sides // 4]
        for c in range(8):
            e = c / 7
            anal[r, c] = bot + np.array([-0.01 * e, 0, -H * 0.16 * e * math.sin(math.pi * r / 7) + 0.003])
    slab(mb, anal, th, 1)
    for sgn in (1, -1):
        i = int(0.27 * (rings - 1))
        root = pts[i, sides // 2 if sgn < 0 else 0] * np.array([1, 0.9, 1]) + np.array([0, 0, -H * 0.05])
        pec = fin_grid(root, root + np.array([-L * 0.05, 0, -H * 0.06]),
                       lambda f, e, sgn=sgn: np.array([-L * 0.13, sgn * L * 0.03, -H * 0.06 * f]), rows=6, cols=8)
        slab(mb, pec, th, 1)
    # eyes
    for sgn in (1, -1):
        i = int(0.11 * (rings - 1))
        c = pts[i, sides // 8 if sgn > 0 else sides // 2 - sides // 8] * np.array([1, 0.86, 1])
        e_r = H * 0.048
        er = [e_r * math.sin(math.pi * k / 10) ** 0.5 for k in range(11)]
        ep = np.array([c + np.array([0, sgn * (k / 10 - 0.5) * e_r * 1.1, 0]) for k in range(11)])
        tube(mb, ep, er, 2, sides=16, cap_end=False)
    o = mb.build(name.lower(), [mat_fish(name + "_skin", back, side, belly, pattern), mat_fin(name + "_fin", fin), mat_eye()])
    weld(o)
    return export_asset(name, "Fauna", out_root=out, tex=min(tex, 1024), collision="hull", origin="centre",
                        material="M_Prop", nanite=False,
                        notes=f"Рыба {L * 100:.0f} см, нос вдоль +X, центр — середина тела. Статичный меш: "
                              "плавание — синус-изгиб в материале (WPO) по X, амплитуда растёт к хвосту. "
                              "Как предмет (raw_fish) — тот же меш.")


# ================================================================== beach details


def build_shell_cockle(out, tex):
    reset_scene()
    mb = MeshBuilder()
    R, C = 30, 64
    pts = np.zeros((R, C, 3))
    for r in range(R):
        rr = r / (R - 1)                          # 0 = hinge, 1 = rim
        for c in range(C):
            a = math.pi * (0.08 + 0.84 * c / (C - 1))
            rib = 1 + 0.035 * abs(math.sin(c / (C - 1) * math.pi * 26)) * rr
            rad = 0.045 * rr * rib
            dome = 0.028 * math.sin(math.pi * 0.5 * (1 - rr ** 1.6)) * math.sin(a) ** 0.6
            pts[r, c] = (math.cos(a) * rad, math.sin(a) * rad * 0.95 - 0.012, dome + 0.002)
    slab(mb, pts, lambda r, c: 0.0022, 0)
    o = mb.build("cockle", [mat_shell("cockle", (0.93, 0.86, 0.74), (0.72, 0.52, 0.38), ribs=80.0)])
    weld(o)
    return export_asset("Shell_Cockle_A", "Beach", out_root=out, tex=min(tex, 512), collision="hull",
                        material="M_Prop", notes="Ракушка-сердцевидка ~9 см. Россыпью по пляжу, подбирается как shell.")


def build_shell_spiral(out, tex):
    reset_scene()
    mb = MeshBuilder()
    turns, n = 5.5, 320
    pts, radii = [], []
    for i in range(n):
        t = i / (n - 1)
        a = t * turns * math.tau
        g = 0.008 * math.exp(t * 2.0)             # logarithmic growth
        pts.append((math.cos(a) * g * 0.9, math.sin(a) * g * 0.9, 0.11 * (1 - t) ** 1.3))
        radii.append(g * 1.05)

    def knobs(i, a):
        return 1.0 + 0.08 * max(0.0, math.sin(i * 0.9)) * max(0.0, math.cos(a))
    tube(mb, np.array(pts), np.array(radii), 0, sides=24, radial_fn=knobs, cap_end=True, cap_start=True)
    o = mb.build("spiral", [mat_shell("spiral_shell", (0.88, 0.76, 0.62), (0.52, 0.32, 0.20), ribs=24.0)])
    weld(o)
    return export_asset("Shell_Spiral_A", "Beach", out_root=out, tex=min(tex, 512), collision="hull",
                        material="M_Prop", notes="Спиральная раковина ~11 см. Пляж и мелководье.")


def build_starfish(out, tex):
    reset_scene()
    mb = MeshBuilder()
    R, C = 40, 150
    pts = np.zeros((R, C, 3))
    for r in range(R):
        rr = r / (R - 1)
        for c in range(C):
            a = c / (C - 1) * math.tau
            arm = abs(math.cos(2.5 * a)) ** 2.2
            rad = 0.022 + 0.068 * arm
            pts[r, c] = (math.cos(a) * rad * rr, math.sin(a) * rad * rr, 0.0)
    th = lambda r, c: 0.022 * (1 - (r / (R - 1)) ** 2) ** 0.5 + 0.003  # noqa: E731
    slab(mb, pts, th, 0)
    o = mb.build("starfish", [mat_starfish()])
    weld(o)
    for v in o.data.vertices:                      # sit on the sand
        v.co.z = max(v.co.z, -0.003) + 0.003
    return export_asset("Starfish_A", "Beach", out_root=out, tex=min(tex, 512), collision="hull",
                        material="M_Prop", notes="Морская звезда ~18 см, на песке и на мелководье.")


def build_pebbles(out, tex):
    reset_scene()
    rng = np.random.default_rng(91)
    objs = []
    for k in range(9):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=1.0)
        o = bpy.context.active_object
        s = rng.uniform(0.012, 0.035)
        sc = np.array([1.0, rng.uniform(0.6, 0.9), rng.uniform(0.35, 0.55)]) * s
        off = Vector((rng.uniform(-1, 1) * 5, rng.uniform(-1, 1) * 5, k))
        for v in o.data.vertices:
            p = Vector(v.co)
            p *= 1 + 0.08 * noise.noise(p * 1.5 + off)
            v.co = Vector((p.x * sc[0], p.y * sc[1], p.z * sc[2]))
        o.location = (rng.uniform(-0.12, 0.12), rng.uniform(-0.12, 0.12), sc[2] * 0.6)
        o.rotation_euler = (0, 0, rng.uniform(0, math.tau))
        for poly in o.data.polygons:
            poly.use_smooth = True
        objs.append(o)
    m = mat_pebble()
    for o in objs:
        o.data.materials.append(m)
    return export_asset("Pebbles_A", "Beach", out_root=out, tex=min(tex, 1024), collision="none",
                        material="M_Prop", objs=objs, notes="Россыпь гальки ~30 см, без коллизии. Для PCG-раскидки.")


def build_grass(out, tex):
    reset_scene()
    rng = np.random.default_rng(33)
    mb = MeshBuilder()
    for k in range(46):
        a = rng.uniform(0, math.tau)
        r0 = rng.uniform(0, 0.08)
        root = np.array([math.cos(a) * r0, math.sin(a) * r0, 0.0])
        h = rng.uniform(0.35, 0.7)
        lean = rng.uniform(0.15, 0.6)
        yaw = a + rng.uniform(-0.6, 0.6)
        d = np.array([math.cos(yaw), math.sin(yaw), 0.0])
        w = rng.uniform(0.006, 0.010)
        side = np.array([-d[1], d[0], 0.0])
        rows = 9
        pts = np.zeros((rows, 3, 3))
        uvs = np.zeros((rows, 3, 2))
        for r in range(rows):
            t = r / (rows - 1)
            c = root + d * (lean * h * t ** 2) + np.array([0, 0, h * t * (1 - 0.35 * lean * t)])
            ww = w * (1 - t ** 1.5) + 0.0005
            fold = np.array([0, 0, 0.0025 * (1 - t)])
            for j, x in enumerate((-1, 0, 1)):
                pts[r, j] = c + side * x * ww + (fold if j == 1 else 0)
                uvs[r, j] = ((x + 1) / 2, t)
        mb.grid(pts, uvs, 0)
    o = mb.build("grass", [mat_grass()])
    return export_asset("GrassBeach_A", "Nature", out_root=out, tex=min(tex, 1024), collision="none",
                        two_sided=True, foliage=True, material="M_Foliage",
                        notes="Пучок жёсткой пляжной травы ~0,6 м, 46 травинок-геометрией. Двусторонний, "
                              "ветер по высоте (как у пальмовых листьев). Для PCG по краю пляжа.")


BUILDERS = {
    "Knife_Stone_A": build_knife,
    "Spear_A": build_spear,
    "Fish_Snapper_A": lambda out, tex: build_fish("Fish_Snapper_A", out, tex),
    "Fish_Parrot_A": lambda out, tex: build_fish("Fish_Parrot_A", out, tex),
    "Fish_Mackerel_A": lambda out, tex: build_fish("Fish_Mackerel_A", out, tex),
    "Shell_Cockle_A": build_shell_cockle,
    "Shell_Spiral_A": build_shell_spiral,
    "Starfish_A": build_starfish,
    "Pebbles_A": build_pebbles,
    "GrassBeach_A": build_grass,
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
