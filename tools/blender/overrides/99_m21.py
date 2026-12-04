"""Milestone 21 models: female survivor character (player_female.glb) and slender first-person arm (fp_arm_female.glb).
Conventions: Blender +Z up, forward +Y (= Godot -Z), metres.
Run: py -3.13 tools/blender/build_one.py overrides/99_m21.py assets/models"""
import sys, runpy, math, os
import bpy
from mathutils import Vector, Matrix
import numpy as np

# Load shared helpers from 10_land_animals.py (which itself loads make_models.py)
L10 = runpy.run_path("tools/blender/overrides/10_land_animals.py", run_name="lib10")
globals().update({k: v for k, v in L10.items() if not k.startswith("__") and k != "BUILDERS"})
L90 = runpy.run_path("tools/blender/overrides/90_hand_items.py", run_name="lib90")


def m_player_female():
    """Female survivor: exact same named rig parts (torso, head, arm_l, arm_r, leg_l, leg_r) and pivots
    so all M18/M19/M21 IK poses and network animations match seamlessly, with a slender waist,
    sculpted tunic top, rolled cropped trousers, braided bracelet and flowing ponytail."""
    reset()
    # ---- materials (shirt*, skin*, hair* can be tinted per player in game)
    shirtm = tex_mat("shirt", *pl_shirt_tex(), 0.88, 1.3, double=True)
    srgb, sh = cloth_tex2(512, (0.93, 0.91, 0.87), 2102, wrinkle=1.1)
    shirt_s = tex_mat("shirt_sleeve", srgb, sh, 0.88, 1.3)
    trous = tex_mat("trousers", *pl_trouser_tex(1024, 2103, False), 0.92, 1.5)
    trous_leg = tex_mat("trousers_leg", *pl_trouser_tex(1024, 2104, True), 0.92, 1.5)
    rr, rh = cloth_tex2(256, (0.46, 0.49, 0.54), 2105, twill=True, wrinkle=0.8)
    rollm = tex_mat("trousers_roll", rr, rh, 0.92, 1.1)
    n1 = fnoise(512, 30, 30, 2110); n2 = fnoise(512, 2, 2, 2111)
    skin = tex_mat("skin", np.array((0.76, 0.54, 0.42), np.float32) * (1 + 0.04 * n1 + 0.02 * n2)[..., None], n2, 0.55, 0.08)
    hr = fnoise(512, 0.7, 26, 2120); hb = fnoise(512, 5, 40, 2121)
    hair_rgb = np.array((0.22, 0.14, 0.09), np.float32) * (1 + 0.25 * np.tanh(hr) + 0.12 * hb)[..., None]
    hairm = tex_mat("hair", hair_rgb, hr + 0.5 * hb, 0.65, 2.0)
    eyem = tex_mat("eye", pl_eye_tex(), None, 0.08, 0)
    cord = ROPE()
    tie_m = plain("hair_tie", (0.72, 0.24, 0.18), 0.65)

    # ================================================================ TORSO (pivot 0,0,0.9)
    parts = []
    # Sculpted linen tunic neatly tucked at the waistband (no cloth-trouser clipping)
    tunic_rows = [
        (0.985, 0.004, 0.142, 0.088, 0.096, 2.3),
        (1.04, 0.006, 0.133, 0.086, 0.090, 2.3),   # tapered waist
        (1.12, 0.008, 0.138, 0.096, 0.091, 2.3),
        (1.22, 0.016, 0.152, 0.124, 0.096, 2.3),   # bust contour
        (1.30, 0.014, 0.156, 0.118, 0.097, 2.3),
        (1.38, 0.006, 0.160, 0.095, 0.093, 2.3),   # narrower shoulders
        (1.43, 0.000, 0.142, 0.080, 0.082, 2.3),
        (1.46, -0.004, 0.104, 0.068, 0.070, 2.2),
    ]
    parts.append(sweep([(0, yc, z, rx, f, b, ex) for (z, yc, rx, f, b, ex) in tunic_rows],
                       28, shirtm, "tunic", seg=2, up=(0, 1, 0), vscale=1.6))
    # Neck & upper collarbone skin emerging from scoop neckline
    neck_rows = [
        (1.42, 0.002, 0.095, 0.072, 0.068, 2.2),
        (1.47, -0.004, 0.064, 0.056, 0.058, 2.2),
        (1.52, -0.008, 0.050, 0.048, 0.050, 2.1),
        (1.56, -0.010, 0.048, 0.047, 0.049, 2.1),
    ]
    parts.append(sweep([(0, yc, z, rx, f, b, ex) for (z, yc, rx, f, b, ex) in neck_rows],
                       18, skin, "neckskin", seg=2, up=(0, 1, 0)))
    # Hips / shorts pelvis with feminine hip flare + rope belt
    hip_rows = [
        (0.79, 0.0, 0.098, 0.058, 0.072),
        (0.84, 0.0, 0.162, 0.094, 0.118),
        (0.90, 0.0, 0.172, 0.098, 0.122),
        (0.96, 0.0, 0.156, 0.092, 0.106),
        (1.01, 0.002, 0.140, 0.086, 0.094),
    ]
    parts.append(sweep([(0, yc, z, rx, f, b, 2.2) for (z, yc, rx, f, b) in hip_rows],
                       24, trous, "trousers_t", seg=2, up=(0, 1, 0), vscale=2.0))
    belt = []
    for k in range(25):
        a = 2 * math.pi * k / 24
        s, c = math.sin(a), math.cos(a)
        belt.append((0.144 * math.copysign(abs(s) ** 0.88, s),
                     0.002 + (0.090 if c > 0 else 0.098) * math.copysign(abs(c) ** 0.88, c),
                     0.992 + 0.004 * math.sin(a * 2 + 0.5)))
    parts.append(sweep([(q[0], q[1], q[2], 0.0042, 0.0042, 0.0042) for q in belt], 5, cord, "belt", seg=1, up=(0, 0, 1)))
    kn = Vector((0.036, 0.092, 0.992))
    parts.append(ellipsoid(0.0085, kn, (1.1, 0.8, 1.0), cord, 8, 5, "knot"))
    part("torso", parts, (0, 0, 0.9))

    # ================================================================ HEAD (pivot 0,0,1.5)
    head_parts = pl_build_head(skin, hairm, eyem)
    # Slightly softer head scale + flowing ponytail with hair tie
    for hp in head_parts:
        for v in hp.data.vertices:
            v.co.x *= 0.94
            v.co.y = v.co.y * 0.96
            v.co.z = 1.5 + (v.co.z - 1.5) * 0.97
        hp.data.update()
    # Hair tie ring at back of head
    tie_c = Vector((0.0, -0.096, 1.662))
    head_parts.append(ellipsoid(0.021, tie_c, (1.0, 0.55, 1.0), tie_m, 10, 6, "hair_tie"))
    # Flowing ponytail sweeping naturally close down the back of the head and neck
    pony = [
        (0.0, -0.094, 1.662, 0.022, 0.020, 0.020),
        (0.0, -0.126, 1.648, 0.034, 0.028, 0.028),
        (0.004, -0.142, 1.588, 0.036, 0.028, 0.030),
        (0.008, -0.136, 1.508, 0.029, 0.022, 0.024),
        (0.010, -0.126, 1.432, 0.019, 0.015, 0.016),
        (0.008, -0.118, 1.380, 0.008, 0.007, 0.007),
    ]
    head_parts.append(sweep(pony, 12, hairm, "ponytail", seg=2, up=(0, 1, 0)))
    part("head", head_parts, (0, 0, 1.5))

    # ================================================================ ARMS (pivot +-0.215, 0, 1.44)
    for sx, nm in ((1, "arm_l"), (-1, "arm_r")):
        parts = []
        X = lambda x: sx * x
        # Short cuffed tunic sleeve
        sl = [
            (X(0.142), -0.004, 1.410, 0.036, 0.044, 0.044),
            (X(0.184), -0.004, 1.398, 0.044, 0.048, 0.047),
            (X(0.212), -0.005, 1.350, 0.046, 0.048, 0.047),
            (X(0.222), -0.006, 1.295, 0.046, 0.047, 0.046),
        ]
        parts.append(pl_orient(sweep(sl, 14, shirt_s, "sleeve", seg=2, up=(0, 1, 0), cap1=False),
                               lambda c: Vector((X(0.215), 0.0, min(c.z, 1.39)))))
        # Slender sculpted arm
        arm = [
            (X(0.216), -0.005, 1.310, 0.040, 0.042, 0.040),
            (X(0.224), -0.006, 1.240, 0.038, 0.040, 0.037),
            (X(0.228), -0.009, 1.165, 0.034, 0.034, 0.035),
            (X(0.230), -0.004, 1.090, 0.036, 0.035, 0.033),
            (X(0.232), 0.004, 1.000, 0.029, 0.029, 0.027),
            (X(0.234), 0.013, 0.922, 0.020, 0.024, 0.022),
            (X(0.234), 0.017, 0.878, 0.016, 0.023, 0.021),
        ]
        parts.append(pl_orient(sweep(arm, 12, skin, "armskin", seg=2, up=(0, 1, 0), cap0=False),
                               lambda c: Vector((X(0.228), 0.0, c.z))))
        palm = [
            (X(0.234), 0.017, 0.885, 0.014, 0.023, 0.021),
            (X(0.235), 0.019, 0.855, 0.015, 0.033, 0.029),
            (X(0.234), 0.019, 0.822, 0.013, 0.036, 0.032),
            (X(0.233), 0.019, 0.800, 0.010, 0.032, 0.028),
        ]
        parts.append(sweep(palm, 10, skin, "palm", seg=2, up=(0, 1, 0)))
        for (yo, L, r0) in ((0.042, 0.070, 0.0074), (0.024, 0.078, 0.0078), (0.006, 0.073, 0.0074), (-0.011, 0.058, 0.0066)):
            p = Vector((X(0.234), yo, 0.808))
            pts = [p.copy()]
            th = math.radians(8)
            for (fr, dth) in ((0.45, 18), (0.3, 22), (0.25, 14)):
                th += math.radians(dth)
                p = p + Vector((-sx * math.sin(th) * 0.9, 0.0, -math.cos(th))) * L * fr
                pts.append(p.copy())
            rr = [r0, r0 * 0.92, r0 * 0.83, r0 * 0.70]
            parts.append(sweep([(q.x, q.y, q.z, w0, w0 * 0.95, w0 * 0.95) for q, w0 in zip(pts, rr)], 6, skin, "finger", seg=1, up=(0, 1, 0)))
        tb = Vector((X(0.229), 0.038, 0.865))
        t1 = tb + Vector((-sx * 0.010, 0.016, -0.022)); t2 = t1 + Vector((-sx * 0.008, 0.011, -0.022))
        parts.append(sweep([(q.x, q.y, q.z, w0, w0, w0) for q, w0 in zip((tb, t1, t2), (0.010, 0.0088, 0.0074))], 6, skin, "thumb", seg=1, up=(0, 1, 0)))
        # Braided cord bracelet on both wrists
        br_ = []
        for k in range(13):
            a = 2 * math.pi * k / 12
            br_.append((X(0.234) + math.cos(a) * 0.018, 0.015 + math.sin(a) * 0.024, 0.902 + 0.002 * math.sin(a * 2)))
        parts.append(sweep([(q[0], q[1], q[2], 0.0024, 0.0024, 0.0024) for q in br_], 4, cord, "bracelet", seg=1, up=(0, 0, 1)))
        part(nm, parts, (sx * 0.215, 0, 1.44))

    # ================================================================ LEGS (pivot +-0.092, 0, 0.9)
    for sx, nm in ((1, "leg_l"), (-1, "leg_r")):
        parts = []
        X = lambda x: sx * x
        ax_ = lambda c: Vector((X(0.092), 0.0, c.z))
        # Cropped rolled canvas trousers (ending below knee)
        tl = [
            (X(0.086), 0.0, 0.92, 0.084, 0.090, 0.098),
            (X(0.094), 0.0, 0.82, 0.088, 0.090, 0.098),
            (X(0.096), 0.002, 0.68, 0.076, 0.078, 0.080),
            (X(0.094), 0.006, 0.54, 0.062, 0.066, 0.064),
            (X(0.092), 0.002, 0.43, 0.056, 0.058, 0.060),
        ]
        parts.append(pl_orient(sweep(tl, 16, trous_leg, "trouserleg", seg=2, up=(0, 1, 0), vscale=0.999, vnorm=True, cap0=False, cap1=False), ax_))
        rl = [
            (X(0.092), 0.002, 0.445, 0.059, 0.060, 0.062),
            (X(0.092), 0.002, 0.425, 0.062, 0.063, 0.065),
            (X(0.092), 0.002, 0.405, 0.056, 0.056, 0.058),
        ]
        parts.append(pl_orient(sweep(rl, 16, rollm, "roll", seg=1, up=(0, 1, 0), vscale=5.0, cap0=False, cap1=False), ax_))
        leg = [
            (X(0.092), 0.0, 0.425, 0.048, 0.046, 0.056),
            (X(0.091), -0.004, 0.31, 0.046, 0.042, 0.054),
            (X(0.091), -0.002, 0.20, 0.032, 0.030, 0.036),
            (X(0.092), 0.0, 0.10, 0.025, 0.025, 0.028),
            (X(0.092), 0.0, 0.032, 0.026, 0.026, 0.028),
        ]
        parts.append(pl_orient(sweep(leg, 12, skin, "legskin", seg=2, up=(0, 1, 0), cap0=False), ax_))
        foot = [
            (X(0.092), -0.044, 0.024, 0.022, 0.024, 0.022),
            (X(0.092), -0.010, 0.032, 0.028, 0.028, 0.026),
            (X(0.093), 0.030, 0.028, 0.031, 0.025, 0.023),
            (X(0.095), 0.095, 0.016, 0.037, 0.016, 0.015),
            (X(0.095), 0.145, 0.010, 0.035, 0.010, 0.008),
        ]
        parts.append(sweep(foot, 12, skin, "foot", seg=2, up=(0, 0, 1)))
        part(nm, parts, (sx * 0.092, 0, 0.9))
    export("player_female")


def m_fp_arm_female():
    """Slender female first-person arm matching fp_arm.glb grip axis (+Z through origin)."""
    # Build using the exact detailed fp_arm builder, then gently refine proportions and re-export as fp_arm_female
    L90["OUT"] = OUT
    # Build into a temp scene by running m_fp_arm's geometry then reshaping
    # Save fp_arm.glb bytes first so m_fp_arm doesn't overwrite existing fp_arm.glb!
    fp_path = os.path.join(OUT, "fp_arm.glb")
    bak = None
    if os.path.exists(fp_path):
        with open(fp_path, "rb") as f:
            bak = f.read()
    L90["m_fp_arm"]()
    if bak is not None:
        with open(fp_path, "wb") as f:
            f.write(bak)
    # Slenderize the joined fp_arm mesh around the grip origin (keep grip bore intact, slim forearm/hand)
    o = bpy.data.objects.get("fp_arm")
    if o is not None:
        o.name = "fp_arm_female"
        for v in o.data.vertices:
            # slender radial profile along forearm/hand (12% slimmer cross-section)
            v.co.x *= 0.88
            v.co.y *= 0.90
            v.co.z *= 0.96
        o.data.update()
        # Rename skin material cleanly if needed and export
        export("fp_arm_female")


BUILDERS = [m_player_female, m_fp_arm_female]
