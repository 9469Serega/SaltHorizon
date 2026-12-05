"""Salt Horizon — giant mud crab (Scylla serrata) for UE5 (T71, the living source of `crab_meat`).

    python tools/blender/ue/crab_real.py [--stage shape|full] [--out SourceArt/Models] [--tex 2048]

Mud crab of a big adult: carapace 20 cm wide, smooth convex oval shell with nine sharp anterolateral teeth a
side and four blunt frontal teeth between the eye sockets, stalked eyes, massive smooth claws (the right one
the crusher, a little bigger), three pairs of walking legs and a last pair of flattened swimming paddles.

Model: a signed-distance union of anatomical parts (each part belongs to one bone, so skinning is exact),
polygonised, decimated, unwrapped by part, painted per texel (creature_lib). Forward +X, the crab walks
sideways along Y; origin on the ground under the middle of the body, feet at Z = 0.
Skeleton: root -> body -> eye_l/r, claw_{l,r}_1..3 (merus, carpus, palm) -> claw_{l,r}_finger (moving finger),
leg_{l,r}{1..4}_1..4 (merus, carpus, propodus, dactyl; 4 = swimming paddle). l = +Y.
Clips (30 fps, in place): Idle, Walk (sideways to +Y), Run, Attack (claw snap at 0.45 s), Burrow, Hit, Death.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402

import creature_lib as cl  # noqa: E402
from creature_lib import capsule, ellipsoid, fbm, nrm, smin, smooth, worley  # noqa: E402

NAME = "Crab_Mud"
CW = 0.20                    # carapace width (m)
BODY_Z = 0.062               # carapace centre height above the ground
SHELL = dict(c=(0.0, 0.0, BODY_Z + 0.004), r=(0.070, 0.100, 0.024))


def shell_outline_y(x):
    """Half width of the carapace planform at x (front +X)."""
    cx, ry = SHELL["c"][0], SHELL["r"][1]
    u = np.clip((np.asarray(x) - cx) / SHELL["r"][0], -1, 1)
    return ry * np.sqrt(np.clip(1 - u * u, 0, 1))


# ---------------------------------------------------------------- legs and claws (shared by SDF and rig)

LEG_X = [0.030, 0.008, -0.016, -0.040]
LEG_PHI = [math.radians(a) for a in (38, 8, -22, -52)]    # spread of each leg in plan, from straight out to the side
LEG_LEN = [(0.050, 0.027, 0.031, 0.027), (0.056, 0.029, 0.034, 0.029), (0.054, 0.028, 0.032, 0.027),
           (0.046, 0.022, 0.026, 0.026)]
LEG_R = [(0.0105, 0.0092), (0.0088, 0.0078), (0.0074, 0.0062), (0.0058, 0.0016)]


def leg_joints(i, s):
    """Joint positions of walking leg i (0 front .. 3 paddle) on side s (+1 = +Y): coxa, knee, carpus end,
    propodus end, dactyl tip."""
    phi = LEG_PHI[i]
    d = np.array([math.sin(phi), s * math.cos(phi), 0.0])
    yb = float(shell_outline_y(LEG_X[i])) * 0.62
    c = np.array([LEG_X[i], s * yb, BODY_Z - 0.010])
    a, b, p, q = LEG_LEN[i]
    if i == 3:       # swimming leg: held higher and folded back over the side, paddle up
        k1 = c + d * a * 0.95 + np.array([0, 0, 0.022])
        k2 = k1 + d * b * 0.9 + np.array([-0.006, 0, 0.004])
        k3 = k2 + d * p * 0.75 + np.array([-0.012, 0, -0.012])
        k4 = k3 + d * q * 0.8 + np.array([-0.010, 0, -0.020])
        return [c, k1, k2, k3, k4]
    k1 = c + d * a * 0.93 + np.array([0, 0, 0.024])
    k2 = k1 + d * b * 0.88 + np.array([0, 0, -0.006])
    k3 = k2 + d * p * 0.78 + np.array([0, 0, -0.026])
    k4 = k3 + d * q * 0.62 + np.array([0, 0, -k3[2] + 0.002])
    return [c, k1, k2, k3, k4]


def claw_joints(s):
    """Cheliped on side s: coxa, merus end, carpus end (wrist), palm end (finger base), fixed finger tip,
    moving finger base, moving finger tip. The right claw (s = -1) is the crusher, 12 % bigger."""
    k = 1.0 if s > 0 else 1.12
    c = np.array([0.046, s * 0.040, BODY_Z - 0.008])
    m = c + np.array([0.030, s * 0.034, 0.006]) * k
    w = m + np.array([0.030, s * -0.004, 0.004]) * k
    pe = w + np.array([0.046, s * -0.030, -0.008]) * k
    ft = pe + np.array([0.034, s * -0.022, -0.006]) * k
    mb = pe + np.array([-0.004, s * 0.002, 0.012]) * k
    mt = mb + np.array([0.038, s * -0.022, -0.008]) * k
    return [c, m, w, pe, ft, mb, mt], k


# ---------------------------------------------------------------- SDF by part

def d_shell(P):
    c, r = np.array(SHELL["c"]), np.array(SHELL["r"])
    q = P - c
    # flatter on top, the front a little squarer, the back narrower
    rx = np.where(q[:, 0] > 0, r[0], r[0] * 0.92)
    ry = r[1] * (1 - 0.18 * smooth(0.0, -1.0, q[:, 0] / r[0]))
    rz = np.where(q[:, 2] > 0, r[2], r[2] * 0.55)
    k0 = np.sqrt((q[:, 0] / rx) ** 2 + (q[:, 1] / ry) ** 2 + (q[:, 2] / rz) ** 2)
    d = (k0 - 1.0) * np.minimum(np.minimum(rx, ry), rz) * 0.95
    # anterolateral teeth: nine a side from the orbit back to the widest point
    for s in (1, -1):
        for j in range(9):
            a = math.radians(26 + 62 * j / 8)
            base = np.array([c[0] + r[0] * 0.96 * math.cos(a), s * r[1] * 0.97 * math.sin(a), c[2] - 0.004])
            out = np.array([math.cos(a) * 0.55 + 0.45, s * math.sin(a), 0.0])
            out = out / np.linalg.norm(out)
            L = 0.009 if j < 8 else 0.014
            t, _ = capsule(P, base - out * 0.004, base + out * L, 0.0042, 0.0008)
            d = smin(d, t, 0.003)
    # frontal teeth between the eye sockets
    for y in (-0.018, -0.006, 0.006, 0.018):
        base = np.array([c[0] + r[0] * 0.93, y, c[2] - 0.002])
        t, _ = capsule(P, base, base + np.array([0.009, 0, -0.001]), 0.0045, 0.0022)
        d = smin(d, t, 0.003)
    # eye sockets (orbits) cut into the front corners
    for s in (1, -1):
        o = np.array([c[0] + 0.063, s * 0.038, c[2] + 0.005])
        d = np.maximum(d, -(np.linalg.norm(P - o, axis=-1) - 0.0100))
    return d


def d_under(P):
    return ellipsoid(P, (0.004, 0.0, BODY_Z - 0.008), (0.058, 0.078, 0.017))


def d_eye(P, s):
    a = np.array([0.056, s * 0.034, SHELL["c"][2] + 0.002])
    b = np.array([0.071, s * 0.040, SHELL["c"][2] + 0.009])
    st, _ = capsule(P, a, b, 0.0032, 0.0030)
    ball = np.linalg.norm(P - (b + np.array([0.002, s * 0.001, 0.002])), axis=-1) - 0.0046
    return smin(st, ball, 0.002)


def d_mouth(P):
    # third maxillipeds: a flat lid over the mouth under the front edge
    return ellipsoid(P, (0.050, 0.0, BODY_Z - 0.002), (0.012, 0.016, 0.006))


def d_leg_seg(P, i, s, k):
    J = leg_joints(i, s)
    a, b = J[k], J[k + 1]
    r0 = LEG_R[k][0] * (1.15 if i == 1 else 1.0)
    r1 = LEG_R[k][1] * (1.15 if i == 1 else 1.0)
    d, t = capsule(P, a, b, r0, r1)
    if k == 0:
        # merus is flattened (taller than thick): squash across the leg plane
        ax = nrm(b - a)
        side = nrm(np.cross(ax, np.array([0, 0, 1.0])))
        off = (P - a) @ side
        d = d + np.clip(np.abs(off) - 0.0, 0, None) * 0.35
    if i == 3 and k == 3:
        # swimming paddle: a flat oval blade
        c = (a + b) / 2
        ax = nrm(b - a)
        up = nrm(np.cross(ax, np.array([0, s * 1.0, 0])))
        side = np.cross(up, ax)
        R = np.stack([ax, side, up], 1)
        d = ellipsoid(P, c, (np.linalg.norm(b - a) * 0.62, 0.0130, 0.0027), R)
    if i == 3 and k == 2:
        # propodus of the paddle leg is also flattened
        ax = nrm(b - a)
        up = nrm(np.cross(ax, np.array([0, s * 1.0, 0])))
        side = np.cross(up, ax)
        R = np.stack([ax, side, up], 1)
        d = ellipsoid(P, (a + b) / 2, (np.linalg.norm(b - a) * 0.58, 0.0085, 0.0036), R)
    return d


def d_claw_seg(P, s, k):
    J, sc = claw_joints(s)
    c, m, w, pe, ft, mb, mt = J
    if k == 0:                                    # merus, triangular in section, spines on the top edge
        d, t = capsule(P, c, m, 0.0085 * sc, 0.0095 * sc)
        for j in range(3):
            p = c + (m - c) * (0.35 + 0.22 * j) + np.array([0, 0, 0.009 * sc])
            sp_, _ = capsule(P, p, p + np.array([0.003, 0, 0.005]) * sc, 0.0025 * sc, 0.0006)
            d = smin(d, sp_, 0.002)
        return d
    if k == 1:                                    # carpus (wrist) with two sharp spines on the outer face
        d = ellipsoid(P, (m + w) / 2, (0.020 * sc, 0.013 * sc, 0.012 * sc))
        for off in ((0.004, s * 0.010, 0.006), (0.010, s * 0.006, 0.010)):
            p = (m + w) / 2 + np.array(off) * sc
            sp_, _ = capsule(P, p, p + np.array([0.004, s * 0.004, 0.003]) * sc, 0.0030 * sc, 0.0006)
            d = smin(d, sp_, 0.002)
        return d
    if k == 2:                                    # palm (propodus): swollen, smooth, with the fixed finger
        ax = nrm(pe - w)
        side = nrm(np.cross(np.array([0, 0, 1.0]), ax))
        up = np.cross(ax, side)
        R = np.stack([ax, side, up], 1)
        d = ellipsoid(P, w + (pe - w) * 0.50, (np.linalg.norm(pe - w) * 0.62, 0.019 * sc, 0.024 * sc), R)
        # low ridges along the palm
        q = (P - w) @ R
        d = d - 0.0006 * np.cos(q[:, 2] / (0.007 * sc) * math.pi) * smooth(0.2, 0.6, q[:, 0] / np.linalg.norm(pe - w))
        f, t = capsule(P, pe + np.array([-0.010, 0, -0.004]) * sc, ft, 0.0092 * sc, 0.0022)
        # blunt molar teeth along the cutting edge of the fixed finger (facing up)
        for j in range(5):
            p = pe + (ft - pe) * (0.12 + 0.17 * j) + np.array([0, 0, 0.0040]) * sc
            tooth = np.linalg.norm(P - p, axis=-1) - (0.0024 - 0.0002 * j) * sc
            f = smin(f, tooth, 0.0015)
        return smin(d, f, 0.006)
    # k == 3: moving finger (dactyl), curved, teeth facing down
    mid = (mb + mt) / 2 + np.array([0, 0, 0.004]) * sc
    f1, _ = capsule(P, mb, mid, 0.0085 * sc, 0.0064 * sc)
    f2, _ = capsule(P, mid, mt, 0.0064 * sc, 0.0020)
    f = smin(f1, f2, 0.003)
    for j in range(5):
        p = mb + (mt - mb) * (0.18 + 0.16 * j) + np.array([0, 0, -0.0036]) * sc
        tooth = np.linalg.norm(P - p, axis=-1) - (0.0022 - 0.0002 * j) * sc
        f = smin(f, tooth, 0.0015)
    return f


def part_sdfs(P):
    """Distance to every part, keyed by the bone that carries it."""
    D = {"body": smin(smin(d_shell(P), d_under(P), 0.010), d_mouth(P), 0.004)}
    for s, sd in ((1, "l"), (-1, "r")):
        D[f"eye_{sd}"] = d_eye(P, s)
        for k in range(3):
            D[f"claw_{sd}_{k + 1}"] = d_claw_seg(P, s, k)
        D[f"claw_{sd}_finger"] = d_claw_seg(P, s, 3)
        for i in range(4):
            for k in range(4):
                D[f"leg_{sd}{i + 1}_{k + 1}"] = d_leg_seg(P, i, s, k)
    return D


def crab_sdf(P):
    D = part_sdfs(P)
    d = D["body"]
    for nm, v in D.items():
        if nm == "body":
            continue
        k = 0.004 if (nm.endswith("_1") or nm.startswith("eye")) else 0.0015
        d = smin(d, v, k) if k > 0.002 else np.minimum(d, v)
    return d


BONE_ORDER = None


def part_id(P):
    """Chart per part, each limb segment split in two halves along its length (seam), the shell top / bottom."""
    D = part_sdfs(P)
    names = list(D)
    k = np.argmin(np.stack([D[n] for n in names]), 0)
    pid = k * 4
    body = np.array(names)[k] == "body"
    pid = np.where(body, np.where(P[:, 2] > SHELL["c"][2] - 0.004, 0, 1) + (P[:, 1] < 0) * 2, pid)
    joints = bone_list()
    seg = {nm: (np.array(h), np.array(t)) for nm, h, t, _, _ in joints}
    for j, nm in enumerate(names):
        if nm == "body" or nm not in seg:
            continue
        m = k == j
        a, b = seg[nm]
        ax = nrm(b - a)
        ref = np.array([0, 0, 1.0]) if abs(ax[2]) < 0.8 else np.array([1.0, 0, 0])
        n_ = nrm(np.cross(ax, ref))
        pid[m] = j * 4 + 2 + ((P[m] - a) @ n_ > 0)
    return pid


# ---------------------------------------------------------------- paint


def crab_maps(P, N):
    D = part_sdfs(P)
    names = list(D)
    k = np.argmin(np.stack([D[n] for n in names]), 0)
    part = np.array(names)[k]
    n = len(P)
    is_body = part == "body"
    is_eye = np.char.startswith(part, "eye")
    is_claw = np.char.startswith(part, "claw")
    is_fing = np.char.endswith(part, "finger")
    is_leg = np.char.startswith(part, "leg")
    seg = np.array([int(p[-1]) if p[-1].isdigit() else 0 for p in part])
    top = smooth(-0.2, 0.5, N[:, 2])
    noise = fbm(P, 0.018, 3)
    noise2 = fbm(P, 0.006, 7)
    # olive green-brown above, cream-yellow below (values are sRGB)
    olive = np.array([0.27, 0.30, 0.17])
    dark = np.array([0.13, 0.15, 0.08])
    brown = np.array([0.36, 0.28, 0.17])
    cream = np.array([0.82, 0.74, 0.55])
    orange = np.array([0.80, 0.46, 0.20])
    col = olive * (1 + 0.18 * noise)[:, None]
    col = col * (1 - 0.35 * smooth(0.1, 0.6, noise2))[:, None] + dark * 0.35 * smooth(0.1, 0.6, noise2)[:, None]
    col = cl_mix(col, brown, smooth(0.2, 0.8, fbm(P, 0.03, 11)) * 0.35)
    under = smooth(0.1, -0.5, N[:, 2]) * (is_body | is_leg | is_claw)
    col = cl_mix(col, cream * (1 + 0.06 * noise2)[:, None], under * 0.85)
    hgt = np.full(n, 0.5)
    rough = np.full(n, 0.46) - 0.10 * smooth(0.2, 0.8, fbm(P, 0.01, 81))       # damp patches shine
    # shell: fine granules, the H-shaped groove, darker margins, a few barnacle-worn pale spots
    w1, w2, rid = worley(P, 0.0016, 5)
    gran = smooth(0.55, 0.1, w1)
    hgt = hgt + 0.35 * gran * is_body * top
    # broad regions of the shell swell a little (gastric, branchial), pitted between them
    reg = fbm(P, 0.025, 17)
    hgt = hgt + 0.18 * reg * is_body * top
    col = col * (1 + 0.10 * reg * is_body)[:, None]
    c = np.array(SHELL["c"])
    q = P - c
    hx = np.abs(np.abs(q[:, 1]) - 0.018 - 0.10 * np.clip(-q[:, 0], 0, None))
    groove = (smooth(0.0050, 0.0010, hx + 0.0015 * noise2) * smooth(0.035, 0.0, np.abs(q[:, 0] + 0.004)) +
              smooth(0.0050, 0.0010, np.abs(q[:, 0] + 0.012 - 2.2 * q[:, 1] ** 2)) * smooth(0.024, 0.016, np.abs(q[:, 1])))
    groove = np.clip(groove, 0, 1) * is_body * top
    hgt = hgt - 0.5 * groove
    col = col * (1 - 0.18 * groove)[:, None]
    rim = smooth(0.5, 0.9, np.sqrt((q[:, 0] / SHELL["r"][0]) ** 2 + (q[:, 1] / SHELL["r"][1]) ** 2)) * is_body
    col = cl_mix(col, dark, rim * 0.35 * top)
    worn = smooth(0.25, 0.1, worley(P, 0.012, 21)[0]) * smooth(0.6, 0.9, fbm(P, 0.02, 23)) * is_body * top
    col = cl_mix(col, np.array([0.58, 0.58, 0.48]), worn * 0.6)
    tips = smooth(0.005, 0.0, -d_tooth_tip(P)) * is_body
    col = cl_mix(col, np.array([0.55, 0.42, 0.24]), tips * 0.5)
    # legs: mottled, paler joints, red-brown tips, fringes of dark setae on the paddle
    legc = cl_mix(olive * 0.9, brown, smooth(-0.2, 0.6, noise) * 0.6)
    col = np.where(is_leg[:, None], cl_mix(col, legc * (1 + 0.1 * noise2)[:, None], 0.6 * (1 - under)), col)
    dact = is_leg & (seg == 4)
    col = np.where(dact[:, None], cl_mix(col, np.array([0.42, 0.20, 0.10]), 0.55 + 0.3 * smooth(0, 1, noise2)), col)
    # claws: smooth glossy palm, olive above, orange-washed below and inside, black finger tips, pale teeth
    palm = is_claw & ~is_fing
    col = np.where(palm[:, None], cl_mix(col, orange, smooth(0.3, -0.6, N[:, 2]) * 0.55), col)
    rough = np.where(is_claw, 0.32, rough)
    fing = is_fing | (palm & (seg == 3) & finger_mask(P))
    col = np.where(fing[:, None], cl_mix(col, np.array([0.06, 0.05, 0.05]), 0.55 + 0.4 * finger_tip(P)), col)
    teeth = (is_claw & tooth_mask(P))
    col = np.where(teeth[:, None], cl_mix(col, np.array([0.86, 0.78, 0.62]), 0.6), col)
    segs = {nm: (np.array(h), np.array(t)) for nm, h, t, _, _ in bone_list()}
    tseg = np.zeros(n)
    for nm in np.unique(part[is_leg | is_claw]):
        if nm not in segs:
            continue
        m = part == nm
        a, b = segs[nm]
        tseg[m] = np.clip(((P[m] - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1)
    ring = (smooth(0.10, 0.0, tseg) + smooth(0.90, 1.0, tseg)) * (is_leg | (is_claw & ~is_fing))
    col = cl_mix(col, np.array([0.62, 0.52, 0.30]), ring * 0.45)
    hgt = hgt - 0.25 * smooth(0.04, 0.0, tseg) * is_leg
    ridge = 0.5 + 0.5 * np.cos(np.arctan2(N[:, 2], N[:, 0] + 1e-3) * 6)
    hgt = hgt + 0.12 * ridge * is_leg * (seg <= 2)
    spots = smooth(0.35, 0.1, worley(P, 0.006, 61)[0]) * (worley(P, 0.006, 61)[2] < 0.35)
    col = cl_mix(col, dark * 0.8, spots * 0.5 * (is_leg | is_claw) * (1 - under))
    hgt = hgt + 0.10 * noise2 + 0.08 * fbm(P, 0.0015, 71)
    # eyes: glossy black
    col = np.where(is_eye[:, None] & (eye_ball(P) < 0.0008)[:, None], np.array([0.03, 0.03, 0.035]), col)
    rough = np.where(is_eye & (eye_ball(P) < 0.0008), 0.08, rough)
    rough = rough + 0.06 * noise2 + 0.10 * under
    return np.clip(hgt, 0, 1), np.clip(col, 0, 1), np.clip(rough, 0.05, 1)


def cl_mix(a, b, f):
    a, b, f = np.asarray(a, float), np.asarray(b, float), np.asarray(f, float)
    n = max(a.shape[0] if a.ndim == 2 else 1, b.shape[0] if b.ndim == 2 else 1, f.shape[0] if f.ndim == 1 else 1)
    a = np.broadcast_to(a, (n, 3))
    b = np.broadcast_to(b, (n, 3))
    f = np.broadcast_to(f, (n,))
    return a * (1 - f[:, None]) + b * f[:, None]


def d_tooth_tip(P):
    c, r = np.array(SHELL["c"]), np.array(SHELL["r"])
    d = np.full(len(P), 1.0)
    for s in (1, -1):
        for j in range(9):
            a = math.radians(26 + 62 * j / 8)
            out = np.array([math.cos(a) * 0.55 + 0.45, s * math.sin(a), 0.0])
            out = out / np.linalg.norm(out)
            base = np.array([c[0] + r[0] * 0.96 * math.cos(a), s * r[1] * 0.97 * math.sin(a), c[2] - 0.004])
            tip = base + out * (0.009 if j < 8 else 0.014)
            d = np.minimum(d, np.linalg.norm(P - tip, axis=-1) - 0.006)
    return d


def finger_mask(P):
    m = np.zeros(len(P), bool)
    for s in (1, -1):
        J, sc = claw_joints(s)
        pe, ft = J[3], J[4]
        t = ((P - pe) @ (ft - pe)) / ((ft - pe) @ (ft - pe))
        m |= (t > 0.05) & (np.linalg.norm(P - pe, axis=-1) < np.linalg.norm(ft - pe) * 1.2)
    return m


def finger_tip(P):
    out = np.zeros(len(P))
    for s in (1, -1):
        J, sc = claw_joints(s)
        for a, b in ((J[3], J[4]), (J[5], J[6])):
            t = ((P - a) @ (b - a)) / ((b - a) @ (b - a))
            out = np.maximum(out, smooth(0.45, 0.95, t) * (np.linalg.norm(P - b, axis=-1) < 0.05))
    return out


def tooth_mask(P):
    m = np.zeros(len(P), bool)
    for s in (1, -1):
        J, sc = claw_joints(s)
        pe, ft, mb, mt = J[3], J[4], J[5], J[6]
        for j in range(5):
            p = pe + (ft - pe) * (0.12 + 0.17 * j) + np.array([0, 0, 0.0040]) * sc
            m |= np.linalg.norm(P - p, axis=-1) < 0.0032 * sc
            p = mb + (mt - mb) * (0.18 + 0.16 * j) + np.array([0, 0, -0.0036]) * sc
            m |= np.linalg.norm(P - p, axis=-1) < 0.0030 * sc
    return m


def eye_ball(P):
    d = np.full(len(P), 1.0)
    for s in (1, -1):
        b = np.array([0.071, s * 0.040, SHELL["c"][2] + 0.009]) + np.array([0.002, s * 0.001, 0.002])
        d = np.minimum(d, np.linalg.norm(P - b, axis=-1) - 0.0046 + 0.0006 * ((P - b)[:, 0] > -0.001))
    return d


# ---------------------------------------------------------------- rig


def bone_list():
    B = [("root", (0, 0, 0), (0, 0, 0.03), None, False),
         ("body", (0, 0, BODY_Z), (0.05, 0, BODY_Z), "root", False)]
    for s, sd in ((1, "l"), (-1, "r")):
        B.append((f"eye_{sd}", (0.056, s * 0.034, SHELL["c"][2] + 0.002), (0.071, s * 0.040, SHELL["c"][2] + 0.009), "body", False))
        J, _ = claw_joints(s)
        c, m, w, pe, ft, mb, mt = J
        B.append((f"claw_{sd}_1", c, m, "body", False))
        B.append((f"claw_{sd}_2", m, w, f"claw_{sd}_1", True))
        B.append((f"claw_{sd}_3", w, pe, f"claw_{sd}_2", True))
        B.append((f"claw_{sd}_finger", mb, mt, f"claw_{sd}_3", False))
        for i in range(4):
            J = leg_joints(i, s)
            for k in range(4):
                B.append((f"leg_{sd}{i + 1}_{k + 1}", J[k], J[k + 1], "body" if k == 0 else f"leg_{sd}{i + 1}_{k}", k > 0))
    return [(n, np.array(h, float), np.array(t, float), p, c) for n, h, t, p, c in B]


def weights(V):
    D = part_sdfs(V)
    dmin = np.min(np.stack(list(D.values())), 0)
    W = {}
    for nm, d in D.items():
        w = np.exp(-np.clip(d - dmin, 0, None) / 0.0012)
        W[nm] = np.where(w > 0.03, w, 0.0)
    W["root"] = np.zeros(len(V))
    return W


# ---------------------------------------------------------------- animation

Z = (0, 0, 1)


def leg_axes(i, s):
    J = leg_joints(i, s)
    d = J[1] - J[0]
    d[2] = 0
    d = d / np.linalg.norm(d)
    h = np.cross(np.array(Z, float), d)           # horizontal, perpendicular to the leg: + lifts the leg (s=+1)
    return d, h


def leg_pose(i, s, ext, lift, curl=0.0):
    """ext -1 (foot drawn in) .. +1 (reached out), lift 0..1, curl 0..1 (dead / folded)."""
    d, h = leg_axes(i, s)
    hx = tuple(h * s)                              # same visual sense on both sides
    sd = "l" if s > 0 else "r"
    up = 26 * lift + 12 * ext + 40 * curl
    return {f"leg_{sd}{i + 1}_1": [(hx, -up), (Z, s * 7 * ext)],
            f"leg_{sd}{i + 1}_2": [(hx, 20 * ext + 30 * curl)],
            f"leg_{sd}{i + 1}_3": [(hx, 16 * ext + 45 * curl)],
            f"leg_{sd}{i + 1}_4": [(hx, 6 * ext + 30 * curl)]}


def claw_pose(s, raise_, open_, inward=0.0):
    sd = "l" if s > 0 else "r"
    J, _ = claw_joints(s)
    ax_side = (0, 1, 0)
    fin_ax = tuple(nrm(np.cross(J[6] - J[5], np.array([0, 0, 1.0]))) * s)
    return {f"claw_{sd}_1": [(ax_side, -18 * raise_), (Z, s * 12 * inward)],
            f"claw_{sd}_2": [(ax_side, -10 * raise_)],
            f"claw_{sd}_3": [(Z, -s * 6 * inward)],
            f"claw_{sd}_finger": [(fin_ax, -32 * open_)]}


def merge(*ds):
    out = {}
    for d in ds:
        for k, v in d.items():
            out.setdefault(k, []).extend(v)
    return out


GROUP_A = {(0, 1), (2, 1), (1, -1), (3, -1)}       # (leg index, side) moving together (alternating tetrapod)


def walk(t, T, amp):
    R = {}
    ph0 = t / T
    for i in range(4):
        for s in (1, -1):
            ph = (ph0 + (0.0 if (i, s) in GROUP_A else 0.5)) % 1.0
            if i == 3:              # paddles just scull a little
                R = merge(R, leg_pose(i, s, 0.4 * math.sin(ph * math.tau), 0.0))
                continue
            if ph < 0.55:           # stance: the leading side pulls in, the trailing side pushes out
                u = ph / 0.55
                ext = (1 - 2 * u) * (1 if s > 0 else -1)
                lift = 0.0
            else:
                u = (ph - 0.55) / 0.45
                ext = (-1 + 2 * u) * (1 if s > 0 else -1)
                lift = math.sin(u * math.pi)
            R = merge(R, leg_pose(i, s, ext * amp, lift * amp))
    bob = 0.0025 * amp * math.cos(ph0 * 2 * math.tau)
    R = merge(R, {"body": [((1, 0, 0), 2.0 * amp * math.sin(ph0 * math.tau))]},
              claw_pose(1, 0.25 + 0.05 * math.sin(ph0 * math.tau), 0.05), claw_pose(-1, 0.25, 0.05))
    return R, {"body": (0, 0, bob)}


def pose(clip, t, T):
    if clip == "Idle":
        u = t / T
        R = merge({"body": [((0, 1, 0), 1.0 * math.sin(u * math.tau)), ((1, 0, 0), 0.6 * math.sin(u * 2 * math.tau))]},
                  claw_pose(1, 0.15 + 0.1 * math.sin(u * math.tau), 0.15 + 0.15 * max(0.0, math.sin(u * 3 * math.tau))),
                  claw_pose(-1, 0.12 + 0.08 * math.sin(u * math.tau + 1), 0.08),
                  {"eye_l": [((0, 1, 0), -12 * smooth(0.40, 0.45, u) * smooth(0.60, 0.55, u))],
                   "eye_r": [((0, 1, 0), -12 * smooth(0.42, 0.47, u) * smooth(0.62, 0.57, u))]})
        for i in range(4):
            for s in (1, -1):
                R = merge(R, leg_pose(i, s, 0.15 * math.sin(u * math.tau + i + s), 0.0))
        return R, {"body": (0, 0, 0.001 * math.sin(u * math.tau))}
    if clip == "Walk":
        return walk(t, T, 1.0)
    if clip == "Run":
        R, L = walk(t, T, 1.35)
        return R, {"body": (0, 0, L["body"][2] + 0.004)}
    if clip == "Attack":
        # rear up, open both claws (0-0.30 s), snap shut at 0.42-0.48 s, back down
        up = smooth(0.0, 0.25, t) * smooth(0.95, 0.65, t)
        op = smooth(0.05, 0.30, t) * smooth(0.48, 0.42, t)
        lunge = smooth(0.30, 0.42, t) * smooth(0.75, 0.50, t)
        R = merge({"body": [((0, 1, 0), -12 * up)]},
                  claw_pose(1, 1.2 * up - 0.5 * lunge, op, 0.6 * lunge), claw_pose(-1, 1.2 * up - 0.5 * lunge, op, 0.6 * lunge))
        for i in range(4):
            for s in (1, -1):
                R = merge(R, leg_pose(i, s, -0.6 * up if i < 2 else 0.6 * up, 0.0))
        return R, {"body": (0.004 * lunge, 0, 0.012 * up)}
    if clip == "Burrow":
        # the crab works itself backwards into the sand: rocks, legs scrape, body sinks 4.5 cm
        u = t / T
        sink = smooth(0.1, 0.95, u)
        R = merge({"body": [((0, 1, 0), 8 * sink + 3 * math.sin(u * 7 * math.tau) * (1 - sink)),
                            ((1, 0, 0), 4 * math.sin(u * 5 * math.tau) * (1 - sink))]},
                  claw_pose(1, -0.3 * sink, 0.0, 0.8 * sink), claw_pose(-1, -0.3 * sink, 0.0, 0.8 * sink),
                  {"eye_l": [((0, 1, 0), 30 * sink)], "eye_r": [((0, 1, 0), 30 * sink)]})
        for i in range(4):
            for s in (1, -1):
                ph = (u * 6 + (0.5 if (i, s) in GROUP_A else 0.0)) % 1.0
                R = merge(R, leg_pose(i, s, math.sin(ph * math.tau) * (1 - 0.6 * sink), 0.4 * max(0.0, math.sin(ph * math.tau))))
        return R, {"body": (-0.01 * sink, 0, -0.045 * sink)}
    if clip == "Hit":
        j = smooth(0.0, 0.06, t) * math.exp(-max(0.0, t - 0.06) * 7) * math.cos(max(0.0, t - 0.06) * 30)
        R = merge({"body": [((0, 1, 0), 9 * j), ((1, 0, 0), 6 * j)]},
                  claw_pose(1, 0.6 * abs(j), 0.0, 0.8 * abs(j)), claw_pose(-1, 0.6 * abs(j), 0.0, 0.8 * abs(j)))
        return R, {"body": (-0.006 * j, 0, 0.004 * abs(j))}
    if clip == "Death":
        # legs twitch and fold in, the crab rolls onto its back, claws fall open
        curl = smooth(0.1, 0.9, t)
        roll = smooth(0.5, 1.3, t)
        R = merge({"body": [((1, 0, 0), 178 * roll)]},
                  claw_pose(1, -0.4 * curl, 0.5 * curl, 0.8 * curl), claw_pose(-1, -0.4 * curl, 0.5 * curl, 0.8 * curl),
                  {"eye_l": [((0, 1, 0), 40 * curl)], "eye_r": [((0, 1, 0), 40 * curl)]})
        for i in range(4):
            for s in (1, -1):
                tw = 0.3 * math.sin(t * 40 + i * 2 + s) * smooth(0.0, 0.2, t) * smooth(1.0, 0.6, t)
                R = merge(R, leg_pose(i, s, tw, 0.0, curl * (0.8 + 0.1 * i)))
        hop = math.sin(math.pi * smooth(0.5, 1.3, t)) * 0.03
        return R, {"body": (0, 0, hop + 0.004 * roll)}
    raise KeyError(clip)


CLIPS = {"Idle": (3.0, True), "Walk": (0.8, True), "Run": (0.45, True), "Attack": (1.0, False),
         "Burrow": (2.0, False), "Hit": (0.5, False), "Death": (1.6, False)}


def spec():
    lo = np.array([-0.16, -0.20, -0.005])
    hi = np.array([0.23, 0.20, 0.13])
    return dict(
        name=NAME, cat="Fauna", size=0.30, centre=(0.04, 0, 0.05), bounds=(lo, hi), sdf=crab_sdf, part=part_id,
        maps=crab_maps, bones=bone_list, weights=weights, clips=CLIPS, pose=pose, loc_bones=["body"],
        height_m=0.0004, cage=(0.0012, 0.003), ao_size=0.06,
        preview_clips=["Walk", "Attack", "Burrow", "Death"],
        anim_views=[((0.05, -0.9, 0.12), 0.34), ((0.05, 0.0, 0.9), 0.40)],
        info=dict(forward="+X (walks sideways: Walk / Run move toward +Y)", origin="ground under the body",
                  carapace_width_cm=CW * 100, attack_damage_time_s=0.45, burrow_sink_cm=4.5),
        notes=("Мангровый краб T71 (источник `crab_meat`): панцирь 20 см, правая клешня-дробилка больше. Начало — на земле "
               "под серединой тела, X вперёд, ходит боком (Walk/Run к +Y). Клипы без смещения корня: Idle, Walk, Run, "
               "Attack (щипок в 0,45 с), Burrow (зарывается на 4,5 см, держать последний кадр), Hit, Death (на спину)."))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="shape")
    ap.add_argument("--out", default="SourceArt/Models")
    ap.add_argument("--tex", type=int, default=2048)
    ap.add_argument("--tris", type=int, default=30000)
    ap.add_argument("--vox", type=float, default=0.0012)
    ap.add_argument("--reuse-tex", default="")
    ap.add_argument("--preview", default="/tmp/crab_shape.png")
    a = ap.parse_args(argv)
    sp = spec()
    if a.stage == "full":
        cl.build_creature(sp, a.out, a.tex, a.tris, a.vox, reuse_tex=a.reuse_tex)
    else:
        cl.shape_preview(sp, a.vox, a.preview)


if __name__ == "__main__":
    main(sys.argv[1:])
