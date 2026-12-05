"""Salt Horizon — day octopus (Octopus cyanea) for UE5 (T71, the living source of `octopus_ink`).

    python tools/blender/ue/octopus_real.py [--stage shape|full] [--out SourceArt/Models] [--tex 2048]

A big adult on the reef: mantle 16 cm, arms 50-68 cm, about 1.3 m across with the arms spread. Bulbous mantle
held up and back, eye turrets with papillae "horns", a web between the arm bases, eight tapering arms resting on
the bottom with curled tips, the funnel (siphon) on the right side. Skin: mottled brown with pale spots and dark
reticulation, papillae (relief), a dark ocellus near each eye; pale underside of the arms with two rows of
suckers (painted relief: rim, cup, centre), golden eyes with a horizontal bar pupil.

Signed-distance model (creature_lib), front +X (between arms L1 and R1), origin on the ground under the head.
Skeleton: root -> body -> head, mantle_01 -> mantle_02, funnel, arm_{l,r}{1..4}_01..08 (l = +Y side, 1 = front).
Clips (30 fps, in place): Idle, Crawl, Swim (jet, mantle first toward -X), Ink (ink jet at 0.35 s), Grab (arms
strike at 0.6 s), Hit, Death.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402

import creature_lib as cl  # noqa: E402
from creature_lib import ellipsoid, fbm, nrm, rot, smin, smooth, worley  # noqa: E402

NAME = "Octopus_Day"
CROWN = np.array([0.0, 0.0, 0.040])            # where the arms meet (mouth underneath)
HEAD_C = np.array([0.012, 0.0, 0.072])
MANTLE_C = np.array([-0.085, 0.0, 0.118])
MANTLE_R = (0.092, 0.066, 0.064)
MANTLE_TILT = math.radians(-32)                # the sac points up and back
NSEG = 8
NPTS = 64


def arm_angles():
    out = {}
    for j in range(4):
        a = math.radians(20 + 44 * j)
        out[f"l{j + 1}"] = a
        out[f"r{j + 1}"] = -a
    return out


ARM_LEN = {"1": 0.50, "2": 0.62, "3": 0.68, "4": 0.60}


def arm_curve(key):
    """Centre line (NPTS, 3) and radius per point of an arm at rest: up from the crown, down onto the bottom,
    along it, the last fifth curling up and inward."""
    a = arm_angles()[key]
    d = np.array([math.cos(a), math.sin(a), 0.0])
    side = np.cross(np.array([0, 0, 1.0]), d)
    L = ARM_LEN[key[1]]
    t = np.linspace(0, 1, NPTS)
    rad = 0.0255 * (1 - t) ** 1.05 + 0.0040
    s = t * L
    # radial distance and height
    r = 0.040 + s * (0.92 - 0.10 * smooth(0.75, 1.0, t))
    z = rad + 0.002 + 0.022 * smooth(0.14, 0.0, t)
    # tip curl: an upward spiral over the last 22 %
    c = smooth(0.74, 1.0, t)
    ang = c * math.radians(250)
    R0 = 0.032
    # the tip coils sideways, flat on the bottom (a resting octopus), lifting just a little
    sgn = 1.0 if math.sin(a * 2 + 0.5) >= 0 else -1.0
    rr = r - (R0 * np.sin(ang)) * c
    zz = z + 0.010 * c
    # a gentle sideways wave so the arms are not ruler-straight
    wav = 0.055 * np.sin(t * 4.0 + a * 3) * smooth(0.08, 0.5, t) + sgn * R0 * (1 - np.cos(ang)) * c
    P = CROWN[None] * np.array([1, 1, 0]) + rr[:, None] * d[None] + wav[:, None] * side[None]
    P[:, 2] = zz
    return P, rad


_ARMS = {}


def arms():
    if not _ARMS:
        for k in arm_angles():
            _ARMS[k] = arm_curve(k)
    return _ARMS


def tube_sdf(P, C, R, want_t=False):
    """Distance to a tapered tube along the polyline C with radii R; also the arc parameter 0..1."""
    lo = C.min(0) - R.max() - 0.01
    hi = C.max(0) + R.max() + 0.01
    out = np.full(len(P), 0.5)
    tt = np.zeros(len(P))
    near = np.all((P > lo) & (P < hi), axis=1)
    if not near.any():
        return (out, tt) if want_t else out
    Q = P[near]
    A, B = C[:-1], C[1:]
    AB = B - A
    best = np.full(len(Q), 1e9)
    bt = np.zeros(len(Q))
    n = len(A)
    for i in range(n):
        w = Q - A[i]
        u = np.clip((w @ AB[i]) / (AB[i] @ AB[i]), 0, 1)
        r = R[i] + (R[i + 1] - R[i]) * u
        d = np.linalg.norm(w - u[:, None] * AB[i], axis=-1) - r
        better = d < best
        best = np.where(better, d, best)
        bt = np.where(better, (i + u) / n, bt)
    out[near] = best
    tt[near] = bt
    return (out, tt) if want_t else out


def d_mantle(P):
    R = rot((0, 1, 0), MANTLE_TILT)
    q = P - MANTLE_C
    ql = q @ R
    # slightly pointed rear, wrinkled skin
    rx = np.where(ql[:, 0] < 0, MANTLE_R[0] * 1.05, MANTLE_R[0])
    k0 = np.sqrt((ql[:, 0] / rx) ** 2 + (ql[:, 1] / MANTLE_R[1]) ** 2 + (ql[:, 2] / MANTLE_R[2]) ** 2)
    d = (k0 - 1) * 0.058
    return d - 0.0015 * fbm(P, 0.02, 3, 2)


def d_head(P):
    d = ellipsoid(P, HEAD_C, (0.052, 0.058, 0.040))
    for s in (1, -1):
        e = HEAD_C + np.array([0.010, s * 0.044, 0.024])
        tur = ellipsoid(P, e, (0.022, 0.018, 0.020))           # eye turret
        d = smin(d, tur, 0.012)
        horn = np.linalg.norm(P - (e + np.array([-0.004, s * 0.004, 0.022])), axis=-1) - 0.005
        d = smin(d, horn, 0.006)
    return d


def d_eye(P):
    d = np.full(len(P), 1.0)
    for s in (1, -1):
        e = HEAD_C + np.array([0.016, s * 0.058, 0.026])
        d = np.minimum(d, np.linalg.norm(P - e, axis=-1) - 0.0105)
    return d


def d_funnel(P):
    a = HEAD_C + np.array([-0.020, -0.050, -0.012])
    b = a + np.array([0.030, -0.018, -0.010])
    d, _ = cl.capsule(P, a, b, 0.012, 0.008)
    hole = np.linalg.norm(P - b, axis=-1) - 0.006
    return np.maximum(d, -hole)


def d_web(P):
    return ellipsoid(P, CROWN + np.array([0, 0, -0.010]), (0.110, 0.110, 0.020))


def part_sdfs(P):
    D = {"body": smin(d_web(P), d_head(P), 0.02), "mantle": d_mantle(P), "funnel": d_funnel(P), "eye": d_eye(P)}
    for k, (C, R) in arms().items():
        D[f"arm_{k}"] = tube_sdf(P, C, R)
    return D


def octo_sdf(P):
    D = part_sdfs(P)
    d = smin(D["body"], D["mantle"], 0.030)
    d = smin(d, D["funnel"], 0.006)
    d = np.minimum(d, D["eye"])
    for k in arms():
        d = smin(d, D[f"arm_{k}"], 0.030)              # web between the arm bases
    return d


def arm_param(P):
    """For every point: the nearest arm key index (or -1), its arc parameter and distance."""
    keys = list(arms())
    best = np.full(len(P), 1e9)
    which = np.full(len(P), -1)
    tt = np.zeros(len(P))
    for i, k in enumerate(keys):
        C, R = arms()[k]
        d, t = tube_sdf(P, C, R, want_t=True)
        b = d < best
        best = np.where(b, d, best)
        which = np.where(b, i, which)
        tt = np.where(b, t, tt)
    return which, tt, best, keys


# ---------------------------------------------------------------- rig

def bone_list():
    B = [("root", (0, 0, 0), (0, 0, 0.03), None, False),
         ("body", tuple(CROWN), tuple(CROWN + np.array([0.04, 0, 0])), "root", False),
         ("head", tuple(HEAD_C - np.array([0.02, 0, 0])), tuple(HEAD_C + np.array([0.04, 0, 0.02])), "body", False)]
    R = rot((0, 1, 0), MANTLE_TILT)
    ax = R @ np.array([-1.0, 0, 0])
    m0 = MANTLE_C - ax * MANTLE_R[0] * 0.75
    m1 = MANTLE_C
    m2 = MANTLE_C + ax * MANTLE_R[0] * 0.9
    B += [("mantle_01", tuple(m0), tuple(m1), "head", False), ("mantle_02", tuple(m1), tuple(m2), "mantle_01", True)]
    fa = HEAD_C + np.array([-0.020, -0.050, -0.012])
    B += [("funnel", tuple(fa), tuple(fa + np.array([0.030, -0.018, -0.010])), "head", False)]
    for k, (C, R_) in arms().items():
        idx = np.linspace(0, NPTS - 1, NSEG + 1).round().astype(int)
        for j in range(NSEG):
            B.append((f"arm_{k}_{j + 1:02d}", tuple(C[idx[j]]), tuple(C[idx[j + 1]]),
                      "body" if j == 0 else f"arm_{k}_{j:02d}", j > 0))
    return [(n, np.array(h, float), np.array(t, float), p, c) for n, h, t, p, c in B]


def weights(V):
    D = part_sdfs(V)
    which, tt, darm, keys = arm_param(V)
    dbody = np.minimum(np.minimum(D["body"], D["eye"]), D["funnel"] + 0.004)
    W = {"root": np.zeros(len(V))}
    # arm share: by distance to the arm vs. the body, and fading in over the first part of the arm
    arm_w = np.exp(-np.clip(darm - np.minimum(dbody, D["mantle"]), 0, None) / 0.006)
    body_w = np.exp(-np.clip(dbody - np.minimum(darm, D["mantle"]), 0, None) / 0.006)
    mant_w = np.exp(-np.clip(D["mantle"] - np.minimum(darm, dbody), 0, None) / 0.008)
    tot = arm_w + body_w + mant_w
    arm_w, body_w, mant_w = arm_w / tot, body_w / tot, mant_w / tot
    # head vs body: the eyes, turrets and funnel ride on the head, the web and arm bases on the body
    head_share = smooth(CROWN[2] + 0.010, CROWN[2] + 0.030, V[:, 2])
    W["head"] = body_w * head_share
    W["body"] = body_w * (1 - head_share)
    fun = (D["funnel"] < 0.004)
    W["funnel"] = np.where(fun, W["head"], 0.0)
    W["head"] = np.where(fun, 0.0, W["head"])
    # mantle: split along its axis
    R = rot((0, 1, 0), MANTLE_TILT)
    ax = R @ np.array([-1.0, 0, 0])
    u = (V - MANTLE_C) @ ax / MANTLE_R[0]
    w2 = smooth(-0.3, 0.3, u)
    W["mantle_01"] = mant_w * (1 - w2)
    W["mantle_02"] = mant_w * w2
    for i, k in enumerate(keys):
        m = which == i
        x = np.clip(tt * NSEG - 0.5, 0, NSEG - 1)        # tent weights between neighbouring bones
        for j in range(NSEG):
            w = np.clip(1 - np.abs(x - j), 0, 1)
            W[f"arm_{k}_{j + 1:02d}"] = np.where(m, w * arm_w, 0.0)
    return W


# ---------------------------------------------------------------- UV charts and paint

def part_id(P):
    D = part_sdfs(P)
    names = list(D)
    k = np.argmin(np.stack([D[n] for n in names]), 0)
    nm = np.array(names)[k]
    which, tt, _, keys = arm_param(P)
    pid = k * 64
    # arms: top / underside halves, in four lengths
    isarm = np.char.startswith(nm, "arm")
    under = np.zeros(len(P), bool)
    for i, key in enumerate(keys):
        m = isarm & (which == i)
        if not m.any():
            continue
        C, R = arms()[key]
        j = np.clip((tt[m] * (NPTS - 1)).astype(int), 0, NPTS - 2)
        tang = nrm(C[j + 1] - C[j])
        side = nrm(np.cross(np.array([0, 0, 1.0]), tang))
        upv = np.cross(tang, side)
        under[m] = ((P[m] - C[j]) * upv).sum(-1) < 0
        pid[m] = 1000 + i * 16 + np.minimum((tt[m] * 4).astype(int), 3) * 2 + under[m]
    mant = nm == "mantle"
    pid = np.where(mant, 2000 + (P[:, 1] > 0), pid)
    body = nm == "body"
    pid = np.where(body, 3000 + (P[:, 2] > CROWN[2] + 0.015) * 2 + (P[:, 1] > 0), pid)
    return pid


def mixc(a, b, f):
    a, b, f = np.asarray(a, float), np.asarray(b, float), np.asarray(f, float)
    n = max(a.shape[0] if a.ndim == 2 else 1, b.shape[0] if b.ndim == 2 else 1, f.shape[0] if f.ndim == 1 else 1)
    a, b, f = np.broadcast_to(a, (n, 3)), np.broadcast_to(b, (n, 3)), np.broadcast_to(f, (n,))
    return a * (1 - f[:, None]) + b * f[:, None]


def octo_maps(P, N):
    D = part_sdfs(P)
    names = list(D)
    k = np.argmin(np.stack([D[n] for n in names]), 0)
    nm = np.array(names)[k]
    n = len(P)
    which, tt, darm, keys = arm_param(P)
    isarm = np.char.startswith(nm, "arm")
    eye = nm == "eye"
    nz1 = fbm(P, 0.04, 3)
    nz2 = fbm(P, 0.012, 5)
    nz3 = fbm(P, 0.004, 7)
    # base: warm brown, mottled, a dark reticulated net with pale blotches (sRGB)
    brown = np.array([0.42, 0.28, 0.17])
    dark = np.array([0.18, 0.11, 0.07])
    pale = np.array([0.80, 0.70, 0.56])
    col = brown * (1 + 0.20 * nz1)[:, None]
    w1, w2, rid = worley(P, 0.014, 11)
    net = smooth(0.12, 0.03, w2 - w1)
    col = mixc(col, dark, net * 0.65)
    blot = smooth(0.40, 0.15, w1) * (rid < 0.30)
    col = mixc(col, pale * (0.95 + 0.1 * nz3)[:, None], blot * 0.75)
    col = mixc(col, np.array([0.55, 0.32, 0.20]), smooth(0.2, 0.8, nz2) * 0.25)
    hgt = np.full(n, 0.5) - 0.25 * net + 0.10 * nz3
    rough = np.full(n, 0.32) + 0.08 * nz2            # wet, slimy skin
    # papillae on mantle and head
    pw1, _, pid_ = worley(P, 0.006, 21)
    pap = smooth(0.45, 0.05, pw1) * (pid_ < 0.55) * (~isarm | (tt < 0.2))
    hgt = hgt + 0.45 * pap
    col = mixc(col, pale * 0.9, pap * 0.25)
    # ocellus (false eye) below each eye: dark ring
    for s in (1, -1):
        c = HEAD_C + np.array([0.018, s * 0.060, -0.010])
        dd = np.linalg.norm(P - c, axis=-1)
        col = mixc(col, np.array([0.08, 0.06, 0.06]), smooth(0.012, 0.009, dd) * 0.85)
        col = mixc(col, np.array([0.30, 0.40, 0.45]), smooth(0.0045, 0.002, np.abs(dd - 0.006)) * 0.6)
    # arms: underside pale with two rows of suckers, top banded mottling
    under = np.zeros(n)
    sucker_h = np.zeros(n)
    sucker_c = np.zeros(n)
    for i, key in enumerate(keys):
        m = isarm & (which == i)
        if not m.any():
            continue
        C, R = arms()[key]
        j = np.clip((tt[m] * (NPTS - 1)).astype(int), 0, NPTS - 2)
        tang = nrm(C[j + 1] - C[j])
        side = nrm(np.cross(np.array([0, 0, 1.0]), tang))
        upv = np.cross(tang, side)
        q = P[m] - C[j]
        ang = np.arctan2((q * side).sum(-1), -(q * upv).sum(-1))                  # 0 straight down
        ud = smooth(1.2, 0.6, np.abs(ang))
        under[m] = ud
        rad = R[j]
        L = ARM_LEN[key[1]]
        s_ = tt[m] * L
        pitch = np.maximum(rad * 1.25, 0.0025)
        row = np.where(ang > 0, 0.5, 0.0)
        phase = s_ / pitch + row
        fr = np.abs((phase % 1.0) - 0.5) * pitch
        across = np.abs(np.abs(ang) - 0.42) * rad
        dd = np.sqrt(fr ** 2 + across ** 2) / (pitch * 0.42)
        cup = smooth(1.0, 0.75, dd) * ud
        sucker_h[m] = cup * (0.7 - 0.9 * smooth(0.55, 0.25, dd))
        sucker_c[m] = cup
        band = 0.5 + 0.5 * np.sin(s_ / 0.018 + nz2[m])
        col[m] = mixc(col[m], dark, smooth(0.6, 0.9, band) * 0.35 * (1 - ud))
    col = mixc(col, np.array([0.86, 0.76, 0.66]) * (1 + 0.05 * nz2)[:, None], under * 0.85)
    col = mixc(col, np.array([0.93, 0.86, 0.80]), sucker_c * 0.7)
    col = mixc(col, np.array([0.60, 0.42, 0.36]), smooth(0.4, 0.8, sucker_h) * 0.3)
    hgt = np.where(isarm, hgt + 0.55 * sucker_h, hgt)
    # eyes: golden iris, horizontal bar pupil, glossy
    for s in (1, -1):
        e = HEAD_C + np.array([0.016, s * 0.058, 0.026])
        q = P - e
        m = eye & (np.sign(q[:, 1]) == s) | (eye & (np.abs(P[:, 1] - e[1]) < 0.02))
        r2 = np.sqrt(q[:, 0] ** 2 + (q[:, 2] * 1.0) ** 2)
        iris = np.array([0.78, 0.62, 0.26]) * (0.8 + 0.3 * nz3)[:, None]
        pupil = (np.abs(q[:, 2]) < 0.0022) & (np.abs(q[:, 0]) < 0.0062)
        ec = np.where(pupil[:, None], np.array([0.02, 0.02, 0.02]), iris)
        ec = mixc(ec, np.array([0.25, 0.15, 0.08]), smooth(0.0085, 0.010, r2))
        col = np.where((eye & m)[:, None], ec, col)
    rough = np.where(eye, 0.05, rough)
    hgt = np.where(eye, 0.5, hgt)
    return np.clip(hgt, 0, 1), np.clip(col, 0, 1), np.clip(rough, 0.04, 1)


# ---------------------------------------------------------------- animation

Zax = (0, 0, 1)


def arm_frame(key):
    a = arm_angles()[key]
    d = np.array([math.cos(a), math.sin(a), 0.0])
    h = np.cross(np.array([0, 0, 1.0]), d)       # rotation about h by + bends the arm DOWN
    return d, h


def arm_pose(key, lift=0.0, curl=0.0, wave=0.0, phase=0.0, sweep=0.0, k_wave=1.0):
    """lift: deg the base raises the arm; curl: deg of total curl toward the tip (rolls up and over);
    wave: deg amplitude of a travelling wave along the arm; sweep: deg sideways at the base."""
    d, h = arm_frame(key)
    hx = tuple(-h)                                 # + lifts
    R = {}
    for j in range(NSEG):
        f = (j + 1) / NSEG
        a = (lift if j == 0 else 0.0) + curl * f ** 2 / NSEG * 2.2 + wave * math.sin(phase - j * 0.8 * k_wave) * (0.4 + f)
        R[f"arm_{key}_{j + 1:02d}"] = [(hx, a)] + ([(Zax, sweep)] if j == 0 else [])
    return R


def merge(*ds):
    out = {}
    for d in ds:
        for k, v in d.items():
            out.setdefault(k, []).extend(v)
    return out


def pose(clip, t, T):
    u = t / T
    keys = list(arm_angles())
    if clip == "Idle":
        R = {"mantle_01": [((0, 1, 0), 3 * math.sin(u * 3 * math.tau))], "mantle_02": [((0, 1, 0), 4 * math.sin(u * 3 * math.tau - 0.6))],
             "head": [(Zax, 4 * math.sin(u * math.tau))], "funnel": [(Zax, 8 * math.sin(u * 3 * math.tau))]}
        for i, k in enumerate(keys):
            R = merge(R, arm_pose(k, lift=3 * math.sin(u * math.tau + i), curl=10 * math.sin(u * math.tau * 2 + i * 0.7),
                                  wave=3.0, phase=u * math.tau * 2 + i * 1.3))
        return R, {"body": (0, 0, 0.002 * math.sin(u * 3 * math.tau))}
    if clip == "Crawl":
        R = {"mantle_01": [((0, 1, 0), 4 * math.sin(u * 2 * math.tau))], "mantle_02": [((0, 1, 0), 5 * math.sin(u * 2 * math.tau - 0.5))]}
        for i, k in enumerate(keys):
            ph = u * math.tau + (0 if (int(k[1]) % 2) == (k[0] == "l") else math.pi)
            front = k[1] in "12"
            R = merge(R, arm_pose(k, lift=12 * max(0.0, math.sin(ph)), curl=25 * math.sin(ph) * (1 if front else -1),
                                  wave=6, phase=ph, sweep=(14 if front else -10) * math.cos(ph) * (1 if k[0] == "l" else -1)))
        return R, {"body": (0, 0, 0.012 + 0.008 * abs(math.sin(u * 2 * math.tau)))}
    if clip in ("Swim", "Ink"):
        # jet: arms gathered back into a streamer (toward +X, the mantle leads toward -X), mantle pulses;
        # Ink: one hard contraction at 0.30-0.38 s with the ink cloud from the funnel at 0.35 s
        if clip == "Swim":
            pulse = 0.5 + 0.5 * math.sin(u * math.tau)
            gather = 1.0
        else:
            pulse = smooth(0.0, 0.28, t) * smooth(0.40, 0.30, t) + 0.5 * smooth(0.6, 1.2, t)
            gather = smooth(0.2, 0.5, t)
        R = {"body": [((0, 1, 0), -55 * gather)], "head": [((0, 1, 0), -10 * gather)],
             "mantle_01": [((0, 1, 0), 10 * pulse * gather)], "mantle_02": [((0, 1, 0), 10 * pulse * gather)],
             "funnel": [(Zax, 25 * pulse)]}
        for i, k in enumerate(keys):
            a = arm_angles()[k]
            R = merge(R, arm_pose(k, lift=(55 - 10 * pulse) * gather, curl=-30 * gather, wave=8 * gather,
                                  phase=u * math.tau * (2 if clip == "Swim" else 3) + i,
                                  sweep=-(a / abs(a)) * (25 + 20 * abs(math.sin(a))) * gather * (0.8 + 0.2 * pulse)))
        return R, {"body": (0, 0, 0.10 * gather)}
    if clip == "Grab":
        # front arms rear up, then strike forward and wrap at 0.55-0.65 s
        up = smooth(0.0, 0.35, t) * smooth(0.62, 0.48, t)
        strike = smooth(0.45, 0.62, t) * smooth(1.2, 0.85, t)
        R = {"head": [((0, 1, 0), -8 * up + 6 * strike)], "mantle_01": [((0, 1, 0), 6 * up)]}
        for i, k in enumerate(keys):
            if k[1] in "12":
                R = merge(R, arm_pose(k, lift=45 * up - 10 * strike, curl=-40 * up + 160 * strike, wave=4, phase=t * 9,
                                      sweep=(-12 if k[0] == "l" else 12) * strike))
            else:
                R = merge(R, arm_pose(k, lift=6 * up, curl=10 * up, wave=3, phase=t * 6 + i))
        return R, {"body": (0.02 * strike, 0, 0.02 * up)}
    if clip == "Hit":
        j = smooth(0.0, 0.05, t) * math.exp(-max(0.0, t - 0.05) * 6)
        R = {"mantle_01": [((0, 1, 0), 12 * j)], "mantle_02": [((0, 1, 0), 10 * j)], "head": [((1, 0, 0), 8 * j)]}
        for i, k in enumerate(keys):
            R = merge(R, arm_pose(k, lift=25 * j, curl=60 * j, wave=4 * j, phase=t * 12 + i))
        return R, {"body": (0, 0, 0.01 * j)}
    if clip == "Death":
        limp = smooth(0.0, 1.6, t)
        R = {"mantle_01": [((0, 1, 0), 25 * limp)], "mantle_02": [((0, 1, 0), 20 * limp)], "head": [((0, 1, 0), 8 * limp)]}
        for i, k in enumerate(keys):
            tw = 10 * math.sin(t * 14 + i) * smooth(0.0, 0.2, t) * smooth(1.4, 0.7, t)
            R = merge(R, arm_pose(k, lift=-3 * limp + tw * 0.3, curl=90 * limp * (0.6 + 0.1 * i % 4), wave=tw, phase=t * 8))
        return R, {"body": (0, 0, -0.012 * limp)}
    raise KeyError(clip)


CLIPS = {"Idle": (4.0, True), "Crawl": (2.0, True), "Swim": (1.2, True), "Ink": (1.5, False), "Grab": (1.2, False),
         "Hit": (0.6, False), "Death": (2.5, False)}


def spec():
    lo = np.array([-0.62, -0.66, -0.01])
    hi = np.array([0.60, 0.66, 0.24])
    return dict(
        name=NAME, cat="Fauna", size=1.10, centre=(0.0, 0, 0.05), bounds=(lo, hi), sdf=octo_sdf, part=part_id,
        maps=octo_maps, bones=bone_list, weights=weights, clips=CLIPS, pose=pose, loc_bones=["body"],
        height_m=0.0006, cage=(0.0015, 0.004), ao_size=0.12,
        preview_clips=["Crawl", "Swim", "Grab", "Death"],
        anim_views=[((0.0, -3.2, 0.9), 1.5), ((0.0, 0.0, 3.0), 1.5)],
        info=dict(forward="+X (between arms L1 and R1); Swim / Ink move mantle first toward -X", origin="ground under the head",
                  span_cm=130, ink_time_s=0.35, grab_hit_time_s=0.6),
        notes=("Дневной осьминог T71 (источник `octopus_ink`): мантия 16 см, руки до 68 см. Начало — на дне под головой, "
               "X вперёд. Клипы без смещения корня: Idle, Crawl, Swim (реактивно, мантией вперёд к −X), Ink (облако чернил "
               "из воронки в 0,35 с), Grab (удар рук в 0,6 с), Hit, Death."))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="shape")
    ap.add_argument("--out", default="SourceArt/Models")
    ap.add_argument("--tex", type=int, default=2048)
    ap.add_argument("--tris", type=int, default=36000)
    ap.add_argument("--vox", type=float, default=0.0018)
    ap.add_argument("--reuse-tex", default="")
    ap.add_argument("--preview", default="/tmp/octopus_shape.png")
    a = ap.parse_args(argv)
    sp = spec()
    if a.stage == "full":
        cl.build_creature(sp, a.out, a.tex, a.tris, a.vox, reuse_tex=a.reuse_tex)
    else:
        cl.shape_preview(sp, a.vox, a.preview)


if __name__ == "__main__":
    main(sys.argv[1:])
