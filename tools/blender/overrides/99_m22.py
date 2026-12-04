"""Milestone 22 models: dolphin, humpback whale, coconut crab, tropical island bird,
plus farm/kitchen items (milk, salt, tropical_stew, coco_milk, salted_food, spoiled_food).
Conventions: Blender +Z up, forward +Y (= Godot -Z), metres.
Run: py -3.13 tools/blender/build_one.py overrides/99_m22.py assets/models"""
import sys, runpy, math, os
import bpy
from mathutils import Vector, Matrix
import numpy as np

L20 = runpy.run_path("tools/blender/overrides/20_sea_creatures.py", run_name="lib20")
globals().update({k: v for k, v in L20.items() if not k.startswith("__") and k != "BUILDERS"})
L10 = runpy.run_path("tools/blender/overrides/10_land_animals.py", run_name="lib10")
_tex_mat = L10["tex_mat"]
_plain = L10["plain"]
_ROPE = L10["ROPE"]
_fnoise = L10["fnoise"]
_cloth_tex2 = L10["cloth_tex2"]


def _sphere_atlas(center, rx, ry, rz, A, reg, m, name="ball", seg=14, rings=10):
    verts, faces, fuv = [], [], []
    for r in range(rings + 1):
        v = r / rings
        phi = (v - 0.5) * math.pi
        cp, sp = math.cos(phi), math.sin(phi)
        for s in range(seg):
            u = s / seg
            th = u * 2 * math.pi
            verts.append((center[0] + rx * cp * math.cos(th),
                          center[1] + ry * cp * math.sin(th),
                          center[2] + rz * sp))
    for r in range(rings):
        for s in range(seg):
            s2 = (s + 1) % seg
            a = r * seg + s; b = r * seg + s2
            c = (r + 1) * seg + s2; d = (r + 1) * seg + s
            u0, u1 = s / seg, (s + 1) / seg
            v0, v1 = r / rings, (r + 1) / rings
            faces.append((a, b, c, d))
            fuv.append([A.map(reg, u0, v0), A.map(reg, u1, v0), A.map(reg, u1, v1), A.map(reg, u0, v1)])
    return mk(verts, faces, fuv, m, name)


def _tube_atlas(pts, radii, seg, A, reg, m, name="tube", cap=True):
    """pts: list of (x,y,z), radii: list of float or (rx, rz)."""
    verts, faces, fuv = [], [], []
    N = len(pts)
    prev_t = Vector((0, 1, 0))
    for j, p in enumerate(pts):
        P = Vector(p)
        if j == 0:
            T = (Vector(pts[1]) - P).normalized()
        elif j == N - 1:
            T = (P - Vector(pts[j - 1])).normalized()
        else:
            T = (Vector(pts[j + 1]) - Vector(pts[j - 1])).normalized()
        if T.length < 1e-6:
            T = prev_t
        prev_t = T
        up = Vector((0, 0, 1)) if abs(T.z) < 0.92 else Vector((1, 0, 0))
        X = T.cross(up).normalized()
        Y = X.cross(T).normalized()
        rad = radii[j]
        rx, ry = (rad, rad) if isinstance(rad, (int, float)) else rad
        for i in range(seg):
            a = 2 * math.pi * i / seg
            q = P + X * (math.cos(a) * rx) + Y * (math.sin(a) * ry)
            verts.append((q.x, q.y, q.z))
    for j in range(N - 1):
        u0, u1 = j / (N - 1), (j + 1) / (N - 1)
        for i in range(seg):
            i2 = (i + 1) % seg
            v0, v1 = i / seg, (i + 1) / seg
            faces.append((j * seg + i, j * seg + i2, (j + 1) * seg + i2, (j + 1) * seg + i))
            fuv.append([A.map(reg, u0, v0), A.map(reg, u0, v1), A.map(reg, u1, v1), A.map(reg, u1, v0)])
    if cap:
        for end, uend in ((0, 0.0), (N - 1, 1.0)):
            verts.append(tuple(pts[end]))
            ci = len(verts) - 1
            for i in range(seg):
                i2 = (i + 1) % seg
                if end == 0:
                    faces.append((i2, i, ci))
                else:
                    faces.append((end * seg + i, end * seg + i2, ci))
                fuv.append([A.map(reg, uend, 0.2), A.map(reg, uend, 0.8), A.map(reg, uend, 0.5)])
    return mk(verts, faces, fuv, m, name)


def _join_all(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    objs[0].name = name
    return objs[0]


# ================================================================== 1. DOLPHIN
def m_dolphin():
    """Bottlenose dolphin (~2.5 m, +Y nose, -Y tail, +Z up). Single merged mesh + atlas for swim shader."""
    reset()
    A = Atlas(512, 512)
    BODY = (0.0, 0.0, 1.0, 0.65)
    FIN = (0.0, 0.65, 0.65, 1.0)
    EYE = (0.65, 0.65, 1.0, 1.0)

    def paint_body(H, W):
        U, V = uvgrid(H, W)  # u=0 tail..1 nose, v=0 belly..1 back
        n = fbm(H, W, 6, 12, 2201, 4)
        back = np.array([0.23, 0.30, 0.38], np.float32)
        flank = np.array([0.46, 0.53, 0.60], np.float32)
        belly = np.array([0.84, 0.86, 0.88], np.float32)
        # Countershading cape (wider on head/back, smooth pale belly)
        cape = sstep(0.32, 0.64, V + 0.06 * np.sin(U * 5.0))
        mid = mix(belly, flank, sstep(0.18, 0.45, V))
        c = mix(mid, back, cape)
        # Subtle pale rake scars & mottling
        scar = sstep(0.76, 0.86, fbm(H, W, 14, 24, 2202, 3)) * sstep(0.35, 0.7, V) * 0.10
        c = c * (0.94 + 0.12 * n)[..., None] + scar[..., None]
        # Dark bridle stripe from eye toward beak
        bridle = np.exp(-((V - 0.52) / 0.055) ** 2) * sstep(0.76, 0.84, U) * (1.0 - sstep(0.92, 0.97, U))
        c = mix(c, (0.12, 0.15, 0.19), bridle * 0.65)
        # Dark mouth crease along rostrum
        mouth = np.exp(-((V - 0.36) / 0.025) ** 2) * sstep(0.84, 0.88, U)
        c = mix(c, (0.09, 0.10, 0.12), mouth * 0.75)
        return np.clip(c, 0, 1)

    def paint_fin(H, W):
        U, V = uvgrid(H, W)
        n = fbm(H, W, 6, 6, 2203, 3)
        base = np.array([0.20, 0.27, 0.35], np.float32)
        edge = np.array([0.13, 0.17, 0.23], np.float32)
        c = mix(base, edge, sstep(0.55, 0.98, np.maximum(U, V))) * (0.92 + 0.14 * n)[..., None]
        return np.clip(c, 0, 1)

    A.paint(BODY, paint_body)
    A.paint(FIN, paint_fin)
    A.paint(EYE, eye_paint((0.18, 0.15, 0.13), pr=0.48, ir=0.82))
    m = atlas_mat("dolphin_mat", A, rough=0.22, bump=0.35)
    _CUR_MAT[0] = m

    # Streamlined torso from tail peduncle (-1.18) to rostrum tip (+1.26)
    st = [
        (-1.18, 0.0, 0.00, 0.032, 0.050, 0.048, 1.0),
        (-0.98, 0.0, 0.00, 0.058, 0.088, 0.078, 1.0),
        (-0.70, 0.0, 0.00, 0.105, 0.148, 0.128, 1.0),
        (-0.35, 0.0, 0.01, 0.175, 0.215, 0.188, 1.0),
        ( 0.05, 0.0, 0.02, 0.228, 0.258, 0.225, 1.0),
        ( 0.42, 0.0, 0.02, 0.225, 0.248, 0.210, 1.0),
        ( 0.72, 0.0, 0.01, 0.185, 0.215, 0.165, 1.0),
        ( 0.90, 0.0, 0.01, 0.135, 0.178, 0.115, 1.0),  # melon forehead
        ( 1.02, 0.0, -0.02, 0.078, 0.095, 0.068, 1.0),  # melon-beak crease
        ( 1.15, 0.0, -0.04, 0.052, 0.048, 0.045, 1.0),  # rostrum
        ( 1.25, 0.0, -0.04, 0.028, 0.026, 0.024, 1.0),
    ]
    objs = [body_loft(st, 22, A, BODY, m, "dolphin_body", tail=(0, -1.24, 0), nose=(0, 1.28, -0.04))]

    # Falcate dorsal fin
    dorsal = [
        ( 0.24, 0.00), ( 0.12, 0.14), (-0.04, 0.29), (-0.18, 0.34),
        (-0.24, 0.31), (-0.18, 0.18), (-0.22, 0.00),
    ]
    objs.append(fin2(dorsal, (0.0, 0.10), 0.055, (0, -0.02, 0.22), (0, 1, 0), (0, 0, 1), (1, 0, 0),
                     A, FIN, name="dorsal"))

    # Pair of curved pectoral flippers
    pect = [
        (0.00, 0.12), (0.14, 0.08), (0.34, -0.06), (0.44, -0.18),
        (0.40, -0.24), (0.24, -0.18), (0.04, -0.10),
    ]
    for sgn in (1, -1):
        objs.append(fin2(pect, (0.12, -0.02), 0.040,
                         (sgn * 0.17, 0.44, -0.10),
                         (sgn * 0.94, 0.0, -0.34), (0, 1, 0), (sgn * 0.34, 0.0, 0.94),
                         A, FIN, name="pect_" + ("r" if sgn > 0 else "l")))

    # Horizontal tail flukes with central notch (two mirrored blades)
    fluke = [
        (0.00, 0.08), (0.12, 0.04), (0.34, -0.14), (0.42, -0.25),
        (0.36, -0.28), (0.18, -0.20), (0.04, -0.14), (0.00, -0.08),
    ]
    for sgn in (1, -1):
        objs.append(fin2(fluke, (0.14, -0.08), 0.036,
                         (0.0, -1.14, 0.0),
                         (sgn, 0, 0), (0, 1, 0), (0, 0, 1),
                         A, FIN, name="fluke_" + ("r" if sgn > 0 else "l")))

    # Eyes
    for sgn in (1, -1):
        objs.append(_sphere_atlas((sgn * 0.132, 0.87, -0.005), 0.022, 0.025, 0.022, A, EYE, m, "eye"))

    _join_all(objs, "dolphin")
    export("dolphin")


# ================================================================== 2. HUMPBACK WHALE
def m_whale():
    """Humpback whale (~13 m, +Y nose, -Y tail, +Z up). Single mesh + painted atlas for swim shader."""
    reset()
    A = Atlas(512, 512)
    BODY = (0.0, 0.0, 1.0, 0.68)
    FIN = (0.0, 0.68, 0.72, 1.0)
    EYE = (0.72, 0.68, 1.0, 1.0)

    def paint_body(H, W):
        U, V = uvgrid(H, W)  # u=0 tail..1 nose, v=0 belly..1 back
        n = fbm(H, W, 8, 12, 2210, 4)
        top = np.array([0.11, 0.14, 0.19], np.float32)
        side = np.array([0.17, 0.21, 0.27], np.float32)
        belly = np.array([0.66, 0.70, 0.74], np.float32)
        c = mix(belly, side, sstep(0.16, 0.42, V))
        c = mix(c, top, sstep(0.45, 0.76, V))
        # Ventral throat pleats (parallel dark grooves under chin/chest)
        pleats = (0.5 + 0.5 * np.sin(V * 95.0)) * (1.0 - sstep(0.24, 0.38, V)) * sstep(0.48, 0.58, U)
        c = mix(c, (0.10, 0.12, 0.16), pleats * 0.55)
        # White barnacle patches on snout & chin
        barn = sstep(0.66, 0.78, fbm(H, W, 18, 28, 2211, 3)) * sstep(0.75, 0.90, U) * (1.0 - sstep(0.42, 0.75, V))
        c = mix(c, (0.86, 0.87, 0.84), barn * 0.75)
        c = c * (0.92 + 0.16 * n)[..., None]
        return np.clip(c, 0, 1)

    def paint_fin(H, W):
        U, V = uvgrid(H, W)
        n = fbm(H, W, 6, 8, 2212, 3)
        dark = np.array([0.12, 0.15, 0.20], np.float32)
        pale = np.array([0.78, 0.81, 0.84], np.float32)
        # White leading edge / underside mottling typical of humpbacks
        c = mix(dark, pale, sstep(0.45, 0.88, V + (n - 0.5) * 0.35))
        return np.clip(c, 0, 1)

    A.paint(BODY, paint_body)
    A.paint(FIN, paint_fin)
    A.paint(EYE, eye_paint((0.12, 0.10, 0.09), pr=0.52, ir=0.84))
    m = atlas_mat("whale_mat", A, rough=0.34, bump=0.6)
    _CUR_MAT[0] = m

    # Massive humpback silhouette (-6.2 m tail to +6.4 m snout)
    st = [
        (-6.2, 0.0, 0.00, 0.20, 0.26, 0.24, 1.0),
        (-5.0, 0.0, 0.02, 0.42, 0.54, 0.46, 1.0),
        (-3.2, 0.0, 0.05, 0.78, 0.92, 0.82, 1.0),
        (-1.2, 0.0, 0.08, 1.24, 1.32, 1.28, 1.0),
        ( 1.0, 0.0, 0.08, 1.56, 1.46, 1.58, 1.0),
        ( 3.0, 0.0, 0.04, 1.50, 1.24, 1.48, 1.0),
        ( 4.6, 0.0, 0.02, 1.18, 0.86, 1.06, 1.0),
        ( 5.8, 0.0, 0.04, 0.68, 0.44, 0.56, 1.0),
        ( 6.4, 0.0, 0.05, 0.28, 0.18, 0.22, 1.0),
    ]
    objs = [body_loft(st, 22, A, BODY, m, "whale_body", tail=(0, -6.5, 0), nose=(0, 6.65, 0.05))]

    # Signature small humpback dorsal knob/fin
    dorsal = [(0.75, 0.0), (0.15, 0.34), (-0.40, 0.54), (-0.75, 0.46), (-0.65, 0.0)]
    objs.append(fin2(dorsal, (-0.1, 0.18), 0.26, (0, -2.0, 1.08), (0, 1, 0), (0, 0, 1), (1, 0, 0),
                     A, FIN, name="whale_dorsal"))

    # Long wing-like scalloped pectoral flippers (~3.8 m span each)
    pect = [
        (0.0, 0.62), (1.0, 0.46), (2.2, 0.10), (3.4, -0.45), (3.85, -0.82),
        (3.55, -1.06), (2.5, -0.82), (1.3, -0.58), (0.15, -0.46),
    ]
    for sgn in (1, -1):
        objs.append(fin2(pect, (1.1, -0.05), 0.24,
                         (sgn * 1.28, 2.25, -0.45),
                         (sgn * 0.96, 0.0, -0.28), (0, 1, 0), (sgn * 0.28, 0.0, 0.96),
                         A, FIN, name="whale_pect_" + ("r" if sgn > 0 else "l")))

    # Broad horizontal tail flukes (~4.4 m total span)
    fluke = [
        (0.0, 0.50), (0.6, 0.30), (1.7, -0.55), (2.25, -1.18),
        (1.95, -1.35), (1.15, -1.02), (0.35, -0.74), (0.0, -0.42),
    ]
    for sgn in (1, -1):
        objs.append(fin2(fluke, (0.7, -0.35), 0.20,
                         (0.0, -6.15, 0.0),
                         (sgn, 0, 0), (0, 1, 0), (0, 0, 1),
                         A, FIN, name="whale_fluke_" + ("r" if sgn > 0 else "l")))

    # Snout tubercles & eyes
    for y in (4.7, 5.2, 5.7, 6.1):
        for sgn in (1, -1):
            w = 0.85 - (y - 4.7) * 0.34
            objs.append(_sphere_atlas((sgn * w, y, 0.32), 0.09, 0.11, 0.08, A, BODY, m, "tub", 8, 6))
    for sgn in (1, -1):
        objs.append(_sphere_atlas((sgn * 1.26, 3.65, -0.10), 0.09, 0.10, 0.09, A, EYE, m, "weye", 10, 8))

    _join_all(objs, "whale")
    export("whale")


# ================================================================== 3. COCONUT CRAB
def m_coconut_crab():
    """Coconut crab (~0.75 m across, +Y forward, +Z up). Single mesh + cobalt/amber chitin atlas."""
    reset()
    A = Atlas(512, 512)
    SHELL = (0.0, 0.0, 0.65, 1.0)
    LEG = (0.65, 0.0, 1.0, 0.65)
    EYE = (0.65, 0.65, 1.0, 1.0)

    def paint_shell(H, W):
        U, V = uvgrid(H, W)
        n = fbm(H, W, 10, 10, 2220, 4)
        c1, c2, _ = cellular(H, W, 12, 12, 2221)
        bump_dots = sstep(0.28, 0.12, c1)
        cobalt = np.array([0.14, 0.22, 0.40], np.float32)
        rust = np.array([0.48, 0.24, 0.12], np.float32)
        cream = np.array([0.78, 0.72, 0.60], np.float32)
        c = mix(cobalt, rust, sstep(0.32, 0.72, n + 0.25 * (1.0 - V)))
        c = mix(c, cream, bump_dots * 0.22)
        return np.clip(c, 0, 1)

    def paint_leg(H, W):
        U, V = uvgrid(H, W)
        n = fbm(H, W, 8, 12, 2222, 3)
        band = 0.5 + 0.5 * np.sin(U * 22.0)
        blue = np.array([0.16, 0.24, 0.42], np.float32)
        amber = np.array([0.56, 0.27, 0.13], np.float32)
        c = mix(blue, amber, sstep(0.3, 0.7, band * 0.7 + n * 0.4))
        return np.clip(c, 0, 1)

    A.paint(SHELL, paint_shell)
    A.paint(LEG, paint_leg)
    A.paint(EYE, eye_paint((0.68, 0.14, 0.10), pr=0.55, ir=0.86))
    m = atlas_mat("coco_crab_mat", A, rough=0.38, bump=1.1)

    objs = []
    # Cephalothorax (shield carapace)
    objs.append(_sphere_atlas((0.0, 0.06, 0.16), 0.145, 0.165, 0.088, A, SHELL, m, "carapace", 16, 10))
    # Armored segmented abdomen tucked behind carapace
    abd = [
        (-0.28, 0.0, 0.09, 0.085, 0.055, 0.045, 1.0),
        (-0.18, 0.0, 0.14, 0.145, 0.092, 0.075, 1.0),
        (-0.06, 0.0, 0.16, 0.155, 0.096, 0.082, 1.0),
        ( 0.02, 0.0, 0.16, 0.132, 0.084, 0.070, 1.0),
    ]
    objs.append(body_loft(abd, 16, A, SHELL, m, "abdomen"))

    # Massive asymmetric claws (left claw noticeably larger, like real Birgus latro)
    for sgn, scale in ((-1, 1.18), (1, 0.96)):
        arm = [
            (sgn * 0.11, 0.14, 0.14),
            (sgn * 0.22, 0.24, 0.15),
            (sgn * 0.20, 0.35, 0.13),
            (sgn * 0.11, 0.42, 0.12),
        ]
        objs.append(_tube_atlas(arm, [0.040 * scale, 0.048 * scale, 0.058 * scale, 0.042 * scale], 10, A, LEG, m, "claw_arm"))
        # Upper & lower pincers
        p_up = [(sgn * 0.11, 0.40, 0.14), (sgn * 0.05, 0.48, 0.15), (sgn * 0.01, 0.51, 0.13)]
        p_lo = [(sgn * 0.11, 0.40, 0.10), (sgn * 0.05, 0.47, 0.09), (sgn * 0.01, 0.50, 0.11)]
        objs.append(_tube_atlas(p_up, [0.036 * scale, 0.028 * scale, 0.011 * scale], 8, A, SHELL, m, "pincer_u"))
        objs.append(_tube_atlas(p_lo, [0.032 * scale, 0.024 * scale, 0.010 * scale], 8, A, SHELL, m, "pincer_l"))

    # 3 pairs of stout jointed walking legs
    leg_defs = [
        (0.08, 0.26, 0.36, 0.24, 0.14),
        (-0.02, 0.06, 0.39, 0.22, 0.00),
        (-0.12, -0.14, 0.34, 0.20, -0.20),
    ]
    for sgn in (-1, 1):
        for y0, y_knee, x_knee, z_knee, y_tip in leg_defs:
            pts = [
                (sgn * 0.12, y0, 0.14),
                (sgn * (x_knee * 0.62), (y0 + y_knee) * 0.5, z_knee + 0.04),
                (sgn * x_knee, y_knee, z_knee * 0.72),
                (sgn * (x_knee + 0.06), y_tip, 0.01),
            ]
            objs.append(_tube_atlas(pts, [0.030, 0.028, 0.021, 0.008], 8, A, LEG, m, "leg"))

    # Stalked eyes & crimson antennae
    for sgn in (-1, 1):
        objs.append(_tube_atlas([(sgn * 0.045, 0.20, 0.18), (sgn * 0.058, 0.24, 0.22)], [0.010, 0.012], 8, A, LEG, m, "stalk"))
        objs.append(_sphere_atlas((sgn * 0.060, 0.25, 0.225), 0.016, 0.016, 0.016, A, EYE, m, "eye", 8, 6))
        ant = [(sgn * 0.03, 0.21, 0.17), (sgn * 0.09, 0.32, 0.22), (sgn * 0.16, 0.42, 0.25)]
        objs.append(_tube_atlas(ant, [0.007, 0.005, 0.002], 6, A, EYE, m, "ant"))

    _join_all(objs, "coconut_crab")
    export("coconut_crab")


# ================================================================== 4. TROPICAL ISLAND BIRD
def m_tropibird():
    """Vibrant tropical island parrot/kingfisher (~0.45 m, +Y forward, +Z up).
    Named parts: body, wing_l, wing_r, tail (pivots at shoulder/rump for flap animation)."""
    reset()
    n1 = _fnoise(256, 12, 18, 2230)
    emerald = _tex_mat("bird_emerald", np.array((0.08, 0.56, 0.44), np.float32) * (0.90 + 0.20 * n1)[..., None], n1, 0.55, 0.4)
    gold = _tex_mat("bird_gold", np.array((0.92, 0.72, 0.16), np.float32) * (0.92 + 0.16 * n1)[..., None], n1, 0.58, 0.3)
    coral = _tex_mat("bird_coral", np.array((0.86, 0.24, 0.18), np.float32) * (0.90 + 0.20 * n1)[..., None], n1, 0.52, 0.4)
    beak_m = _plain("bird_beak", (0.92, 0.78, 0.34), 0.32)
    eye_m = _plain("bird_eye", (0.04, 0.04, 0.05), 0.08)
    foot_m = _plain("bird_foot", (0.48, 0.34, 0.22), 0.70)

    def _ell(center, rx, ry, rz, mat, name):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=1.0, location=center)
        o = bpy.context.active_object
        o.scale = (rx, ry, rz)
        bpy.ops.object.transform_apply(scale=True)
        o.data.materials.append(mat)
        for p in o.data.polygons: p.use_smooth = True
        o.name = name
        return o

    # ---- BODY (torso + breast + head + crest + curved beak + eyes + feet)
    bparts = []
    bparts.append(_ell((0.0, 0.00, 0.16), 0.072, 0.118, 0.075, emerald, "torso"))
    bparts.append(_ell((0.0, 0.04, 0.145), 0.062, 0.095, 0.062, gold, "breast"))
    bparts.append(_ell((0.0, 0.11, 0.245), 0.052, 0.060, 0.052, emerald, "head"))
    # Coral head crest
    for i, (dy, dz, r) in enumerate([(0.09, 0.30, 0.022), (0.065, 0.315, 0.018), (0.04, 0.305, 0.014)]):
        bparts.append(_ell((0.0, dy, dz), 0.012, r * 1.4, r, coral, f"crest_{i}"))
    # Curved parrot beak
    bparts.append(_ell((0.0, 0.175, 0.242), 0.020, 0.042, 0.022, beak_m, "beak_u"))
    bparts.append(_ell((0.0, 0.205, 0.224), 0.012, 0.022, 0.018, beak_m, "beak_tip"))
    bparts.append(_ell((0.0, 0.165, 0.222), 0.016, 0.026, 0.012, beak_m, "beak_l"))
    # Eyes
    for sgn in (-1, 1):
        bparts.append(_ell((sgn * 0.042, 0.135, 0.258), 0.011, 0.011, 0.011, eye_m, "be"))
    # Legs & claws
    for sgn in (-1, 1):
        bparts.append(_ell((sgn * 0.032, 0.01, 0.06), 0.009, 0.009, 0.058, foot_m, "leg"))
        bparts.append(_ell((sgn * 0.032, 0.03, 0.008), 0.016, 0.032, 0.008, foot_m, "foot"))
    body = _join_all(bparts, "body")

    # ---- WINGS (pivoted at shoulder (±0.065, 0.02, 0.185) so local Y-rotation flaps naturally)
    for sgn, wname in ((1, "wing_l"), (-1, "wing_r")):
        wparts = []
        # Inner emerald covert + outer coral flight feathers
        wparts.append(_ell((sgn * 0.08, -0.01, 0.0), 0.095, 0.068, 0.016, emerald, "w_in"))
        wparts.append(_ell((sgn * 0.18, -0.03, 0.0), 0.105, 0.056, 0.011, coral, "w_out"))
        wparts.append(_ell((sgn * 0.26, -0.05, 0.0), 0.065, 0.036, 0.008, gold, "w_tip"))
        w = _join_all(wparts, wname)
        w.location = (sgn * 0.065, 0.02, 0.185)

    # ---- TAIL (pivoted at rump (0, -0.10, 0.145))
    tparts = []
    tparts.append(_ell((0.0, -0.09, -0.01), 0.036, 0.11, 0.010, coral, "t_mid"))
    for sgn in (-1, 1):
        tparts.append(_ell((sgn * 0.026, -0.075, -0.01), 0.022, 0.090, 0.008, emerald, "t_side"))
    tail = _join_all(tparts, "tail")
    tail.location = (0.0, -0.10, 0.145)

    export("tropibird")


# ================================================================== 5-10. M22 FARM & KITCHEN ITEMS
def m_milk():
    """Clay/wood mug filled with fresh goat milk (hand item & icon)."""
    reset()
    n = _fnoise(256, 10, 10, 2240)
    clay = _tex_mat("milk_clay", np.array((0.64, 0.39, 0.24), np.float32) * (0.94 + 0.10 * n)[..., None], n, 0.72, 0.35)
    milk_m = _plain("milk_liq", (0.98, 0.96, 0.91), 0.14)
    objs = []
    bpy.ops.mesh.primitive_cylinder_add(vertices=22, radius=0.055, depth=0.112, location=(0, 0, 0.056))
    mug = bpy.context.active_object; mug.data.materials.append(clay)
    for p in mug.data.polygons: p.use_smooth = True
    objs.append(mug)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.055, minor_radius=0.0085, location=(0, 0, 0.114))
    rim = bpy.context.active_object; rim.data.materials.append(clay); objs.append(rim)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.036, minor_radius=0.009, location=(0.062, 0, 0.060), rotation=(math.pi / 2, 0, 0))
    hdl = bpy.context.active_object; hdl.data.materials.append(clay); objs.append(hdl)
    # Creamy milk surface sits cleanly inside the raised torus rim, above cylinder cap
    bpy.ops.mesh.primitive_cylinder_add(vertices=22, radius=0.050, depth=0.008, location=(0, 0, 0.114))
    liq = bpy.context.active_object; liq.data.materials.append(milk_m); objs.append(liq)
    _join_all(objs, "milk")
    export("milk")


def m_salt():
    """Sailcloth pouch tied with rope, brimming with coarse white sea salt crystals."""
    reset()
    rgb, h = _cloth_tex2(256, (0.76, 0.68, 0.54), 2250, wrinkle=1.2)
    sack_m = _tex_mat("salt_sack", rgb, h, 0.90, 1.2)
    rope_m = _plain("twine", (0.76, 0.64, 0.42), 0.88)
    salt_m = _plain("salt_crys", (0.96, 0.97, 0.99), 0.25)
    objs = []
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=0.085, location=(0, 0, 0.075))
    bag = bpy.context.active_object; bag.scale = (1.0, 0.92, 0.96); bpy.ops.object.transform_apply(scale=True)
    bag.data.materials.append(sack_m)
    for p in bag.data.polygons: p.use_smooth = True
    objs.append(bag)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.054, minor_radius=0.010, location=(0, 0, 0.138))
    tie = bpy.context.active_object; tie.data.materials.append(rope_m); objs.append(tie)
    bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=0.056, radius2=0.072, depth=0.042, location=(0, 0, 0.156))
    cuff = bpy.context.active_object; cuff.data.materials.append(sack_m); objs.append(cuff)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=8, radius=0.054, location=(0, 0, 0.160))
    mound = bpy.context.active_object; mound.scale = (1.0, 1.0, 0.55); bpy.ops.object.transform_apply(scale=True)
    mound.data.materials.append(salt_m); objs.append(mound)
    for px, py, pz, s in ((0.08, 0.05, 0.014, 0.016), (-0.07, 0.07, 0.012, 0.013), (0.02, 0.02, 0.188, 0.012)):
        bpy.ops.mesh.primitive_cube_add(size=s, location=(px, py, pz), rotation=(0.4, 0.7, 0.2))
        cr = bpy.context.active_object; cr.data.materials.append(salt_m); objs.append(cr)
    _join_all(objs, "salt")
    export("salt")


def m_tropical_stew():
    """Carved wooden bowl with rich golden fish-berry tropical stew and spoon."""
    reset()
    n = _fnoise(256, 4, 18, 2260)
    wood_m = _tex_mat("stew_wood", np.array((0.46, 0.29, 0.16), np.float32) * (0.92 + 0.14 * n)[..., None], n, 0.74, 0.5)
    broth_m = _plain("stew_broth", (0.78, 0.44, 0.13), 0.14)
    fish_m = _plain("stew_fish", (0.92, 0.80, 0.64), 0.42)
    berry_m = _plain("stew_berry", (0.82, 0.12, 0.20), 0.25)
    herb_m = _plain("stew_herb", (0.18, 0.58, 0.18), 0.50)
    objs = []
    # Open tapered bowl (frustum) + thick carved rim so stew top is completely open and visible
    bpy.ops.mesh.primitive_cone_add(vertices=22, radius1=0.064, radius2=0.104, depth=0.078, location=(0, 0, 0.039))
    bowl = bpy.context.active_object; bowl.data.materials.append(wood_m)
    for p in bowl.data.polygons: p.use_smooth = True
    objs.append(bowl)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.102, minor_radius=0.010, location=(0, 0, 0.079))
    rim = bpy.context.active_object; rim.data.materials.append(wood_m); objs.append(rim)
    bpy.ops.mesh.primitive_cylinder_add(vertices=22, radius=0.095, depth=0.008, location=(0, 0, 0.079))
    br = bpy.context.active_object; br.data.materials.append(broth_m); objs.append(br)
    for px, py, mat, r in [
        (-0.034, 0.022, fish_m, 0.022), (0.036, -0.016, fish_m, 0.020), (0.004, -0.042, fish_m, 0.017),
        (0.012, 0.044, berry_m, 0.013), (-0.046, -0.026, berry_m, 0.012), (0.052, 0.024, berry_m, 0.011),
        (0.038, 0.036, herb_m, 0.014), (-0.010, -0.006, herb_m, 0.013), (-0.042, 0.045, herb_m, 0.011),
    ]:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=r, location=(px, py, 0.086))
        ch = bpy.context.active_object; ch.scale = (1.1, 0.9, 0.55); bpy.ops.object.transform_apply(scale=True)
        ch.data.materials.append(mat); objs.append(ch)
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.008, depth=0.17, location=(0.068, 0.0, 0.118), rotation=(0, -0.82, 0))
    sp = bpy.context.active_object; sp.data.materials.append(wood_m); objs.append(sp)
    _join_all(objs, "tropical_stew")
    export("tropical_stew")


def m_coco_milk():
    """Half coconut cup with creamy white coconut-milk drink and green palm leaf garnish."""
    reset()
    n = _fnoise(256, 12, 12, 2270)
    shell_m = _tex_mat("cm_shell", np.array((0.36, 0.22, 0.12), np.float32) * (0.90 + 0.16 * n)[..., None], n, 0.84, 0.9)
    flesh_m = _plain("cm_flesh", (0.95, 0.94, 0.89), 0.36)
    drink_m = _plain("cm_drink", (0.99, 0.98, 0.94), 0.12)
    leaf_m = _plain("cm_leaf", (0.24, 0.62, 0.22), 0.48)
    objs = []
    bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=0.048, radius2=0.082, depth=0.072, location=(0, 0, 0.036))
    sh = bpy.context.active_object; sh.data.materials.append(shell_m)
    for p in sh.data.polygons: p.use_smooth = True
    objs.append(sh)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.078, minor_radius=0.009, location=(0, 0, 0.073))
    fl = bpy.context.active_object; fl.data.materials.append(flesh_m); objs.append(fl)
    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.071, depth=0.008, location=(0, 0, 0.073))
    dr = bpy.context.active_object; dr.data.materials.append(drink_m); objs.append(dr)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.026, location=(0.062, 0.0, 0.086), rotation=(0.2, 0.5, 0.3))
    lf = bpy.context.active_object; lf.scale = (1.6, 0.55, 0.12); bpy.ops.object.transform_apply(scale=True)
    lf.data.materials.append(leaf_m); objs.append(lf)
    _join_all(objs, "coco_milk")
    export("coco_milk")


def m_salted_food():
    """Bundle of cured salted fish/meat with white salt crust tied with twine."""
    reset()
    n = _fnoise(256, 12, 12, 2280)
    meat_m = _tex_mat("salt_meat", np.array((0.62, 0.38, 0.28), np.float32) * (0.88 + 0.22 * n)[..., None], n, 0.72, 0.8)
    crust_m = _plain("salt_crust", (0.94, 0.95, 0.96), 0.32)
    rope_m = _plain("twine", (0.76, 0.64, 0.42), 0.88)
    objs = []
    for dz, rot in ((0.022, 0.12), (0.056, -0.15)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=8, radius=0.075, location=(0, 0, dz), rotation=(0, 0, rot))
        sl = bpy.context.active_object; sl.scale = (1.45, 0.62, 0.24); bpy.ops.object.transform_apply(scale=True)
        sl.data.materials.append(meat_m)
        for p in sl.data.polygons: p.use_smooth = True
        objs.append(sl)
    for x in (-0.04, 0.04):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.042, minor_radius=0.006, location=(x, 0, 0.039), rotation=(0, math.pi / 2, 0))
        bd = bpy.context.active_object; bd.data.materials.append(rope_m); objs.append(bd)
    for px, py, pz in ((-0.02, 0.01, 0.076), (0.03, -0.01, 0.075), (0.0, 0.02, 0.077), (-0.06, 0.0, 0.072)):
        bpy.ops.mesh.primitive_cube_add(size=0.012, location=(px, py, pz), rotation=(0.5, 0.4, 0.3))
        cr = bpy.context.active_object; cr.data.materials.append(crust_m); objs.append(cr)
    _join_all(objs, "salted_food")
    export("salted_food")


def m_spoiled_food():
    """Greenish-brown spoiled food chunk."""
    reset()
    n = _fnoise(256, 10, 10, 2290)
    rot_m = _tex_mat("spoiled_m", np.array((0.32, 0.38, 0.20), np.float32) * (0.80 + 0.35 * n)[..., None], n, 0.85, 1.4)
    mold_m = _plain("spoiled_mold", (0.48, 0.58, 0.28), 0.90)
    objs = []
    bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=0.075, location=(0, 0, 0.042))
    o = bpy.context.active_object; o.scale = (1.2, 0.85, 0.55); bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(rot_m); objs.append(o)
    for px, py, pz, r in ((0.03, 0.02, 0.072, 0.022), (-0.035, -0.01, 0.068, 0.018), (0.0, -0.025, 0.074, 0.015)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=r, location=(px, py, pz))
        m2 = bpy.context.active_object; m2.data.materials.append(mold_m); objs.append(m2)
    _join_all(objs, "spoiled_food")
    export("spoiled_food")


BUILDERS = [
    m_dolphin,
    m_whale,
    m_coconut_crab,
    m_tropibird,
    m_milk,
    m_salt,
    m_tropical_stew,
    m_coco_milk,
    m_salted_food,
    m_spoiled_food,
]
