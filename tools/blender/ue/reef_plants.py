"""Salt Horizon U1 reef and island greenery for UE5 (T19): five coral forms, barrel sponge,
sea urchin, kelp; fern, banana plant, dry leaf litter. Real geometry, procedural materials
baked by ue_export.

    python tools/blender/ue/reef_plants.py [--out SourceArt/Models] [--tex 2048] [names...]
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
from props_u1 import slab  # noqa: E402
from ue_export import export_asset  # noqa: E402


def unit(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) + 1e-12)


def perp(d):
    ref = np.array([0, 0, 1.0]) if abs(d[2]) < 0.9 else np.array([1.0, 0, 0])
    a = unit(np.cross(d, ref))
    return a, np.cross(d, a)


def revolve(mb, profile, mat, sides=48, radial_fn=None):
    """Lathe a (r, z) profile around Z. radial_fn(i, ang) scales r."""
    R = len(profile)
    pts = np.zeros((R, sides + 1, 3))
    uvs = np.zeros((R, sides + 1, 2))
    L = np.concatenate([[0], np.cumsum([math.dist(profile[i], profile[i - 1]) for i in range(1, R)])])
    for i, (r, z) in enumerate(profile):
        for k in range(sides + 1):
            a = k / sides * math.tau
            ak = a if k < sides else 0.0
            rr = r * (radial_fn(i, ak) if radial_fn else 1.0)
            pts[i, k] = (math.cos(ak) * rr, math.sin(ak) * rr, z)
            uvs[i, k] = (k / sides, L[i])
    mb.grid(pts, uvs, mat, flip=True)


def ribbon(mb, centre, side_dir, width_fn, mat, cols=3, up_fn=None):
    """Leaf / strap: centre (R,3) polyline, side_dir (R,3) unit, width_fn(t) half width.
    up_fn(t, x) adds a fold/cup along the normal."""
    R = len(centre)
    pts = np.zeros((R, cols, 3))
    uvs = np.zeros((R, cols, 2))
    T = np.gradient(centre, axis=0)
    for r in range(R):
        t = r / (R - 1)
        n = unit(np.cross(T[r], side_dir[r]))
        for c in range(cols):
            x = -1 + 2 * c / (cols - 1)
            p = centre[r] + side_dir[r] * x * width_fn(t)
            if up_fn:
                p = p + n * up_fn(t, x)
            pts[r, c] = p
            uvs[r, c] = ((x + 1) / 2, t)
    mb.grid(pts, uvs, mat)


# ================================================================== materials


def mat_coral(name, base, tip, pores=60.0):
    nm = NodeMat(name)
    x, y, z = nm.sep(nm.obj)
    v = nm.voronoi(nm.vec(nm.obj, (pores, pores, pores)), 1.0)
    pit = nm.sstep(v, 0.22, 0.0)
    n = nm.noise(nm.obj, 8.0, detail=4)
    c = nm.mix(base, tip, nm.sstep(z, 0.05, 0.5))
    c = nm.mix(c, (0.15, 0.12, 0.10), nm.mul(pit, 0.45))
    c = nm.mix(c, (0.40, 0.42, 0.30), nm.mul(nm.sstep(n, 0.6, 0.75), 0.25))   # algae film
    return nm.out(c, 0.7, height=nm.math("SUBTRACT", 1.0, pit), bump=0.7, bump_dist=0.0015)


def mat_brain():
    nm = NodeMat("coral_brain")
    n = nm.noise(nm.obj, 9.0, detail=2, distortion=1.5)
    groove = nm.sstep(nm.math("ABSOLUTE", nm.math("SINE", nm.mul(n, 40.0))), 0.0, 0.35)
    c = nm.mix((0.42, 0.40, 0.18), (0.78, 0.70, 0.42), groove)
    return nm.out(c, 0.65, height=groove, bump=1.0, bump_dist=0.004)


def mat_sponge():
    nm = NodeMat("sponge_barrel")
    v = nm.voronoi(nm.vec(nm.obj, (45, 45, 45)), 1.0)
    pit = nm.sstep(v, 0.3, 0.0)
    c = nm.mix((0.80, 0.42, 0.12), (0.35, 0.15, 0.06), pit)
    return nm.out(c, 0.85, height=nm.math("SUBTRACT", 1.0, pit), bump=1.0, bump_dist=0.004)


def mat_urchin():
    nm = NodeMat("urchin")
    n = nm.noise(nm.obj, 60.0, detail=3)
    c = nm.mix((0.05, 0.03, 0.07), (0.28, 0.12, 0.30), nm.mul(n, 0.6))
    return nm.out(c, 0.35, height=n, bump=0.2, bump_dist=0.0005)


def mat_leafy(name, base, tip, edge, vein_w=0.04, two_sided=True, rough=0.5):
    """Leaf blade: u across (midrib at 0.5), v along. Edge colour creeps in at the margins."""
    nm = NodeMat(name, two_sided=two_sided)
    u, v, _ = nm.sep(nm.uv)
    d = nm.math("ABSOLUTE", nm.math("SUBTRACT", u, 0.5))
    midrib = nm.sstep(d, vein_w, 0.0)
    side_veins = nm.sstep(nm.math("ABSOLUTE", nm.math("SINE", nm.add(nm.mul(v, 70.0), nm.mul(d, 25.0)))), 0.93, 1.0)
    n = nm.noise(nm.obj, 3.0, detail=4)
    c = nm.mix(base, tip, nm.sstep(v, 0.2, 1.0))
    c = nm.mix(c, edge, nm.mul(nm.sstep(d, 0.38, 0.5), nm.sstep(n, 0.35, 0.65)))
    c = nm.mix(c, (0.85, 0.85, 0.60), nm.mul(midrib, 0.35))
    h = nm.add(midrib, nm.mul(side_veins, 0.4))
    return nm.out(c, rough, height=h, bump=0.35, bump_dist=0.0008)


def mat_stalk(name, a, b):
    nm = NodeMat(name)
    n = nm.noise(nm.vec(nm.obj, (25, 25, 4)), 1.0, detail=5)
    c = nm.mix(a, b, n)
    return nm.out(c, 0.7, height=n, bump=0.4, bump_dist=0.002)


# ================================================================== corals


def build_coral_branch(out, tex):
    """Staghorn: thick antler branches, rounded tips."""
    reset_scene()
    rng = np.random.default_rng(10)
    mb = MeshBuilder()

    def branch(p, d, length, r, depth):
        n = max(4, int(length / 0.025))
        pts, radii = [], []
        dd = unit(d)
        for i in range(n):
            t = i / (n - 1)
            wob = Vector(tuple(p * 7 + i * 0.3))
            dd = unit(dd + np.array([noise.noise(wob), noise.noise(wob + Vector((5, 0, 0))), 0.15]) * 0.08)
            pts.append(p + dd * length * t)
            radii.append(r * (1 - 0.45 * t))
        tube(mb, np.array(pts), np.array(radii), 0, sides=12, cap_end=True)
        if depth <= 0:
            return
        for _ in range(rng.integers(2, 4)):
            t = rng.uniform(0.45, 0.9)
            i = int(t * (n - 1))
            a, b = perp(dd)
            nd = unit(dd + (a * math.cos(rng.uniform(0, 6.3)) + b * math.sin(rng.uniform(0, 6.3))) * rng.uniform(0.6, 1.1) + np.array([0, 0, 0.3]))
            branch(pts[i], nd, length * rng.uniform(0.55, 0.8), radii[i] * 0.85, depth - 1)

    for k in range(6):
        ang = k / 6 * math.tau + rng.uniform(-0.3, 0.3)
        d = unit([math.cos(ang) * 0.6, math.sin(ang) * 0.6, 1.0])
        branch(np.array([math.cos(ang) * 0.04, math.sin(ang) * 0.04, 0.0]), d, rng.uniform(0.22, 0.32), 0.022, 3)
    o = mb.build("coral_branch", [mat_coral("coral_staghorn", (0.62, 0.48, 0.30), (0.85, 0.72, 0.52))])
    return export_asset("Coral_Branch_A", "Reef", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        notes="Ветвистый коралл ~0,8 м. Риф и лагуна, группами по 3–7.")


def build_coral_brain(out, tex):
    reset_scene()
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=7, radius=1.0)
    o = bpy.context.active_object
    for v in o.data.vertices:
        p = Vector(v.co)
        n = noise.noise(p * 2.5, noise_basis="PERLIN_ORIGINAL")
        groove = abs(math.sin(n * 40.0)) ** 0.35
        r = 1.0 + 0.055 * groove + 0.06 * noise.noise(p * 1.3)
        q = p * r
        q.z = max(q.z, -0.15) * 0.7
        v.co = q * 0.35
    for poly in o.data.polygons:
        poly.use_smooth = True
    o.data.materials.append(mat_brain())
    return export_asset("Coral_Brain_A", "Reef", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        notes="Мозговой коралл ~0,7 м, извилины геометрией и картой высот.")


def build_coral_table(out, tex):
    reset_scene()
    mb = MeshBuilder()
    R, C = 26, 96
    pts = np.zeros((R, C, 3))
    for r in range(R):
        rr = r / (R - 1)
        for c in range(C):
            a = c / (C - 1) * math.tau
            edge = 1 + 0.12 * noise.noise(Vector((math.cos(a) * 2, math.sin(a) * 2, 0.3))) + 0.04 * math.sin(a * 13)
            rad = 0.62 * rr * edge
            z = 0.42 + 0.06 * rr ** 2 + 0.03 * noise.noise(Vector((math.cos(a) * rad * 4, math.sin(a) * rad * 4, 1.0)))
            pts[r, c] = (math.cos(a) * rad, math.sin(a) * rad * 0.85, z)
    slab(mb, pts, lambda r, c: 0.035 * (1 - 0.6 * r / (R - 1)) + 0.006, 0)
    tube(mb, np.array([[0, 0, 0], [0.01, 0, 0.2], [0, 0.01, 0.44]]), [0.07, 0.05, 0.09], 0, sides=20, cap_end=False, cap_start=True)
    o = mb.build("coral_table", [mat_coral("coral_table", (0.48, 0.40, 0.42), (0.70, 0.55, 0.62), pores=110.0)])
    weld(o)
    return export_asset("Coral_Table_A", "Reef", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        notes="Столовый коралл ~1,2 м: плоская шляпка на ножке, под ней тень и рыбы.")


def build_coral_fan(out, tex):
    """Sea fan: a flat lattice of thin branches in one plane."""
    reset_scene()
    rng = np.random.default_rng(14)
    mb = MeshBuilder()

    def br(p, ang, length, r, depth):
        n = max(3, int(length / 0.02))
        pts = []
        a = ang
        for i in range(n):
            a += rng.uniform(-0.12, 0.12)
            p = p + np.array([math.cos(a), 0.01 * rng.uniform(-1, 1), math.sin(a)]) * length / n
            pts.append(p)
        tube(mb, np.array(pts), np.linspace(r, r * 0.6, n), 0, sides=6, cap_end=True)
        if depth > 0:
            for i in (n // 3, 2 * n // 3, n - 1):
                for s in (-1, 1):
                    br(pts[i], a + s * rng.uniform(0.35, 0.6), length * 0.62, r * 0.75, depth - 1)
    br(np.array([0, 0, 0.0]), math.pi / 2, 0.25, 0.012, 4)
    o = mb.build("coral_fan", [mat_coral("coral_fan", (0.45, 0.12, 0.30), (0.75, 0.30, 0.55), pores=200.0)])
    return export_asset("Coral_Fan_A", "Reef", out_root=out, tex=tex, collision="none", material="M_Prop",
                        notes="Горгонария (морской веер) ~0,9 м, фиолетовая. Без коллизии, можно качать WPO.")


def build_coral_finger(out, tex):
    reset_scene()
    rng = np.random.default_rng(15)
    mb = MeshBuilder()
    for k in range(34):
        a = rng.uniform(0, math.tau)
        rr = 0.18 * math.sqrt(rng.uniform(0, 1))
        base = np.array([math.cos(a) * rr, math.sin(a) * rr, -0.02])
        h = rng.uniform(0.12, 0.3) * (1 - rr * 2)
        d = unit([math.cos(a) * rr * 2, math.sin(a) * rr * 2, 1.0])
        pts = [base + d * h * t + np.array([0, 0, 0.0]) for t in np.linspace(0, 1, 8)]
        tube(mb, np.array(pts), np.linspace(0.022, 0.017, 8), 0, sides=12, cap_end=True, cap_start=True)
    o = mb.build("coral_finger", [mat_coral("coral_finger", (0.70, 0.52, 0.18), (0.95, 0.80, 0.35))])
    weld(o)
    return export_asset("Coral_Finger_A", "Reef", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        notes="Пальчиковый коралл ~0,4 м, жёлтый. Подушки между камнями рифа.")


def build_sponge(out, tex):
    reset_scene()
    mb = MeshBuilder()
    prof = [(0.10, 0.0), (0.16, 0.06), (0.20, 0.25), (0.23, 0.45), (0.24, 0.52), (0.22, 0.54), (0.18, 0.50), (0.15, 0.30), (0.10, 0.12), (0.0, 0.10)]

    def lumpy(i, a):
        return 1 + 0.06 * noise.noise(Vector((math.cos(a) * 3, math.sin(a) * 3, i * 0.4))) + 0.03 * math.sin(a * 9)
    revolve(mb, prof, 0, sides=56, radial_fn=lumpy)
    o = mb.build("sponge", [mat_sponge()])
    weld(o)
    return export_asset("Sponge_Barrel_A", "Reef", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        notes="Бочкообразная губка ~0,55 м, полая внутри.")


def build_urchin(out, tex):
    reset_scene()
    rng = np.random.default_rng(16)
    mb = MeshBuilder()
    prof = [(0.0, 0.0), (0.035, 0.005), (0.048, 0.03), (0.04, 0.055), (0.0, 0.065)]
    revolve(mb, prof, 0, sides=24)
    for k in range(160):
        z = rng.uniform(0.05, 1.0)
        a = rng.uniform(0, math.tau)
        d = unit([math.cos(a) * math.sqrt(1 - z * z), math.sin(a) * math.sqrt(1 - z * z), z])
        root = np.array([0, 0, 0.03]) + d * 0.04
        L = rng.uniform(0.08, 0.14)
        tube(mb, np.array([root + d * L * t for t in np.linspace(0, 1, 4)]), [0.0025, 0.002, 0.0012, 0.0003], 0, sides=5, cap_end=False)
    o = mb.build("urchin", [mat_urchin()])
    return export_asset("Urchin_A", "Reef", out_root=out, tex=min(tex, 1024), collision="hull", material="M_Prop",
                        notes="Морской ёж ~0,3 м с иглами. Колется (зона урона ~0,2 м) — как в Godot-версии.")


def build_kelp(out, tex):
    reset_scene()
    rng = np.random.default_rng(17)
    mb = MeshBuilder()
    for k in range(12):
        a = rng.uniform(0, math.tau)
        base = np.array([math.cos(a), math.sin(a), 0.0]) * rng.uniform(0, 0.12)
        H = rng.uniform(1.0, 1.9)
        n = 40
        ph = rng.uniform(0, 6)
        centre = np.array([base + np.array([0.12 * math.sin(t * 3 + ph) * t, 0.08 * math.cos(t * 2 + ph) * t, H * t]) for t in np.linspace(0, 1, n)])
        side = np.array([unit([math.cos(a + t * 2.5), math.sin(a + t * 2.5), 0.0]) for t in np.linspace(0, 1, n)])
        ribbon(mb, centre, side, lambda t: 0.035 * math.sin(math.pi * min(1, 0.05 + t)) ** 0.5 + 0.004, 0, cols=5,
               up_fn=lambda t, x: 0.012 * math.sin(x * 9 + t * 40))
    o = mb.build("kelp", [mat_leafy("kelp", (0.30, 0.26, 0.08), (0.50, 0.44, 0.14), (0.62, 0.55, 0.22), rough=0.4)])
    return export_asset("Seaweed_Kelp_A", "Reef", out_root=out, tex=min(tex, 1024), collision="none", two_sided=True,
                        foliage=True, material="M_Foliage",
                        notes="Пучок ламинарии 1–1,9 м, 12 лент. Двусторонний; течение — WPO по высоте.")


# ================================================================== island greenery


def build_fern(out, tex):
    reset_scene()
    rng = np.random.default_rng(18)
    mb = MeshBuilder()
    for k in range(11):
        a = k / 11 * math.tau + rng.uniform(-0.2, 0.2)
        L = rng.uniform(0.6, 0.9)
        dirh = np.array([math.cos(a), math.sin(a), 0])
        n = 30
        rach = np.array([dirh * L * t * 0.9 + np.array([0, 0, L * (0.75 * t - 0.6 * t * t)]) for t in np.linspace(0, 1, n)])
        tube(mb, rach, np.linspace(0.006, 0.0015, n), 1, sides=6, cap_end=True)
        T = np.gradient(rach, axis=0)
        for i in range(2, n - 1, 1):
            t = i / (n - 1)
            tang = unit(T[i])
            side = unit(np.cross(tang, [0, 0, 1]))
            for s in (-1, 1):
                ll = 0.11 * math.sin(math.pi * min(1, t * 1.05)) ** 0.7 + 0.01
                d = unit(side * s + tang * 0.35 + np.array([0, 0, -0.15]))
                c = np.array([rach[i] + d * ll * u for u in np.linspace(0, 1, 6)])
                sd = np.tile(unit(np.cross(d, [0, 0, 1])) if abs(d[2]) < 0.95 else np.array([1, 0, 0]), (6, 1))
                ribbon(mb, c, sd, lambda u: 0.011 * math.sin(math.pi * min(1, 0.1 + u)) ** 0.6, 0, cols=3,
                       up_fn=lambda u, x: 0.004 * (1 - x * x))
    o = mb.build("fern", [mat_leafy("fern", (0.16, 0.34, 0.10), (0.30, 0.48, 0.14), (0.45, 0.40, 0.16), vein_w=0.06),
                          mat_stalk("fern_rachis", (0.22, 0.30, 0.10), (0.35, 0.30, 0.15))])
    return export_asset("Fern_A", "Nature", out_root=out, tex=tex, collision="none", two_sided=True, foliage=True,
                        material="M_Foliage", notes="Папоротник ~1,3 м в обхвате. Подлесок джунглей и тень пальм.")


def build_banana(out, tex):
    reset_scene()
    rng = np.random.default_rng(19)
    mb = MeshBuilder()
    H = 1.8
    stem = np.array([[0.02 * math.sin(t * 3), 0, H * t] for t in np.linspace(0, 1, 30)])
    tube(mb, stem, np.linspace(0.14, 0.10, 30), 1, sides=24, cap_end=True,
         radial_fn=lambda i, a: 1 + 0.03 * math.sin(a * 5 + i))
    for k in range(8):
        a = k * 2.4 + rng.uniform(-0.2, 0.2)
        dirh = np.array([math.cos(a), math.sin(a), 0])
        L = rng.uniform(1.4, 2.0)
        n = 34
        droop = rng.uniform(0.6, 1.2)
        top = stem[-1] + np.array([0, 0, -0.1 * k / 8])
        mid = np.array([top + dirh * L * t * 0.95 + np.array([0, 0, L * (0.85 * t - droop * t * t)]) for t in np.linspace(0, 1, n)])
        tube(mb, mid[:6], np.linspace(0.03, 0.012, 6), 1, sides=8, cap_end=False)   # petiole
        blade = mid[5:]
        side = np.tile(unit(np.cross(dirh, [0, 0, 1])), (len(blade), 1))
        # torn blade: separate strips per side, gaps where the wind split it
        cuts = sorted(rng.uniform(0.15, 0.95, rng.integers(2, 6)))
        for s in (-1, 1):
            edges = [0.0] + list(cuts) + [1.0]
            for j in range(len(edges) - 1):
                i0 = int(edges[j] * (len(blade) - 1))
                i1 = max(i0 + 2, int(edges[j + 1] * (len(blade) - 1)) + 1)
                seg = blade[i0:i1]
                if len(seg) < 2:
                    continue
                sd = side[i0:i1] * s
                pts = np.zeros((len(seg), 4, 3))
                uvs = np.zeros((len(seg), 4, 2))
                for r in range(len(seg)):
                    tt = (i0 + r) / (len(blade) - 1)
                    w = 0.36 * math.sin(math.pi * min(1, 0.06 + tt * 0.98)) ** 0.5
                    for c in range(4):
                        x = c / 3
                        pts[r, c] = seg[r] + sd[r] * x * w + np.array([0, 0, -0.05 * x * x])
                        uvs[r, c] = (0.5 + 0.5 * x * s, tt)
                mb.grid(pts, uvs, 0, flip=s < 0)
    o = mb.build("banana", [mat_leafy("banana_leaf", (0.24, 0.42, 0.12), (0.30, 0.50, 0.16), (0.55, 0.45, 0.20), vein_w=0.03, rough=0.45),
                            mat_stalk("banana_stem", (0.30, 0.40, 0.16), (0.45, 0.40, 0.25))])
    return export_asset("Banana_A", "Nature", out_root=out, tex=tex, collision="hull", two_sided=True, foliage=True,
                        material="M_Foliage", notes="Дикий банан ~3 м: ложный ствол и 8 рваных листьев. Опушка джунглей.")


def build_leaf_litter(out, tex):
    reset_scene()
    rng = np.random.default_rng(20)
    mb = MeshBuilder()
    for k in range(36):
        c0 = np.array([rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), 0.004 + 0.002 * k / 36])
        a = rng.uniform(0, math.tau)
        d = np.array([math.cos(a), math.sin(a), 0])
        L = rng.uniform(0.08, 0.2)
        curl = rng.uniform(0.0, 0.03)
        centre = np.array([c0 + d * L * t + np.array([0, 0, curl * math.sin(math.pi * t)]) for t in np.linspace(0, 1, 8)])
        side = np.tile(unit(np.cross(d, [0, 0, 1])), (8, 1))
        ribbon(mb, centre, side, lambda t, L=L: L * 0.22 * math.sin(math.pi * min(1, 0.05 + t)) ** 0.7, 0, cols=5,
               up_fn=lambda t, x, cu=curl: 0.25 * cu * x * x)
    o = mb.build("litter", [mat_leafy("dry_leaf", (0.48, 0.34, 0.18), (0.62, 0.48, 0.26), (0.30, 0.20, 0.10), rough=0.8)])
    return export_asset("LeafLitter_A", "Nature", out_root=out, tex=min(tex, 1024), collision="none", two_sided=True,
                        material="M_Prop", notes="Опавшие сухие листья ~1×1 м, для PCG под пальмами и в джунглях.")


BUILDERS = {
    "Coral_Branch_A": build_coral_branch,
    "Coral_Brain_A": build_coral_brain,
    "Coral_Table_A": build_coral_table,
    "Coral_Fan_A": build_coral_fan,
    "Coral_Finger_A": build_coral_finger,
    "Sponge_Barrel_A": build_sponge,
    "Urchin_A": build_urchin,
    "Seaweed_Kelp_A": build_kelp,
    "Fern_A": build_fern,
    "Banana_A": build_banana,
    "LeafLitter_A": build_leaf_litter,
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
