"""Salt Horizon — realistic first-person arms on the UE5 mannequin skeleton (T18).

    python tools/blender/ue/arms_real.py [--out SourceArt/Models] [--tex 2048] [--stage shape|full]

The arm surface is a signed-distance model built along the bones of SK_Mannequin (from
SourceArt/Reference/FPArms/SKM_Manny_Simple.fbx), polygonised with marching cubes (scikit-image in the
Blender venv), retopologised, detailed and skinned to the same bones, so ABP_FP_Copy and HandGrip_R work
unchanged after import onto /Game/Characters/Mannequins/Meshes/SK_Mannequin.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

REF = "SourceArt/Reference/FPArms/SKM_Manny_Simple.fbx"
FINGERS = ("index", "middle", "ring", "pinky")
RAD = {"index": (0.0108, 0.0101, 0.0093, 0.0089), "middle": (0.0111, 0.0104, 0.0095, 0.0091),
       "ring": (0.0105, 0.0098, 0.0090, 0.0086), "pinky": (0.0094, 0.0088, 0.0081, 0.0077),
       "thumb": (0.0140, 0.0127, 0.0115, 0.0108)}


# ---------------------------------------------------------------- skeleton


def load_reference():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=REF)
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    J = {}
    for b in arm.data.bones:
        J[b.name] = np.array(arm.matrix_world @ b.head_local)
    return arm, J


def nrm(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


class Hand:
    """Joint positions and frames of the right arm (world metres)."""

    def __init__(self, J, side="r"):
        s = "_" + side
        g = lambda n: J[n + s]  # noqa: E731
        self.shoulder, self.elbow, self.wrist = g("upperarm"), g("lowerarm"), g("hand")
        self.clav = g("clavicle")
        self.fing = {}
        for f in FINGERS:
            m, p1, p2, p3 = g(f + "_metacarpal"), g(f + "_01"), g(f + "_02"), g(f + "_03")
            d3 = nrm(p3 - p2)
            tip = p3 + d3 * np.linalg.norm(p3 - p2) * 0.86
            self.fing[f] = [m, p1, p2, p3, tip]
        t1, t2, t3 = g("thumb_01"), g("thumb_02"), g("thumb_03")
        self.fing["thumb"] = [t1, t1, t2, t3, t3 + nrm(t3 - t2) * np.linalg.norm(t3 - t2) * 1.05]
        # palm normal (points out of the palm)
        a = self.fing["index"][1] - self.fing["pinky"][1]
        b = self.fing["middle"][1] - self.wrist
        n = nrm(np.cross(a, b))
        body = np.array([1.0 if side == "r" else -1.0, 0, 0])
        if n @ body < 0:
            n = -n
        self.palm_n = n
        self.fwd = nrm(self.fing["middle"][1] - self.wrist)           # along the hand
        self.lat = nrm(np.cross(self.palm_n, self.fwd))                # across the palm
        self.back = np.array([0, 1.0, 0])                               # character's back (+Y)


# ---------------------------------------------------------------- SDF primitives


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def round_cone(p, a, b, r1, r2):
    """iq's sdRoundCone between points a and b."""
    ba = b - a
    l2 = ba @ ba
    rr = r1 - r2
    a2 = l2 - rr * rr
    il2 = 1.0 / l2
    pa = p - a
    y = pa @ ba
    z = y - l2
    xv = pa * l2 - y[:, None] * ba
    x2 = (xv * xv).sum(1)
    y2 = y * y * l2
    z2 = z * z * l2
    k = np.sign(rr) * rr * rr * x2
    d = np.empty(len(p))
    c1 = np.sign(z) * a2 * z2 > k
    c2 = np.sign(y) * a2 * y2 < k
    d[:] = (np.sqrt(x2 * a2 * il2) + y * rr) * il2 - r1
    d[c1] = (np.sqrt(x2 + z2) * il2 - r2)[c1]
    d[c2] = (np.sqrt(x2 + y2) * il2 - r1)[c2]
    return d


def frame_from(axis, up):
    x = nrm(axis)
    z = nrm(up - (up @ x) * x)
    y = np.cross(z, x)
    return np.stack([x, y, z], 1)          # columns: local axes in world


def ellipsoid(p, c, R, radii):
    q = (p - c) @ R / radii
    k0 = np.linalg.norm(q, axis=1)
    k1 = np.linalg.norm(q / radii, axis=1)
    return k0 * (k0 - 1.0) / (k1 + 1e-12)


def squash(p, c, axis, f):
    """Scale space along `axis` around c by 1/f (f>1 makes the shape thinner along axis)."""
    d = (p - c) @ axis
    return p + np.outer(d * (f - 1.0), axis)


def arm_sdf(p, H):
    """Signed distance (approx.) of the right arm skin at points p (N,3)."""
    S, E, W = H.shoulder, H.elbow, H.wrist
    ua = nrm(E - S)
    fa = nrm(W - E)
    back_u = nrm(H.back - (H.back @ ua) * ua)
    back_f = nrm(H.back - (H.back @ fa) * fa)
    # upper arm
    d = round_cone(p, S - ua * 0.01, E, 0.050, 0.039)
    Rb = frame_from(ua, back_u)
    d = smin(d, ellipsoid(p, S + ua * 0.13 - back_u * 0.012, Rb, np.array([0.085, 0.034, 0.036])), 0.02)   # biceps
    d = smin(d, ellipsoid(p, S + ua * 0.10 + back_u * 0.014, Rb, np.array([0.11, 0.036, 0.038])), 0.02)    # triceps
    out_u = nrm(np.cross(ua, back_u)) * (-1 if H.shoulder[0] < 0 else 1)
    d = smin(d, ellipsoid(p, S + ua * 0.035 + out_u * 0.008, Rb, np.array([0.085, 0.056, 0.052])), 0.025)  # deltoid
    # elbow
    d = smin(d, round_cone(p, E - ua * 0.03, E + fa * 0.02, 0.036, 0.036), 0.015)
    d = smin(d, ellipsoid(p, E + back_f * 0.028 - fa * 0.004, frame_from(fa, back_f), np.array([0.018, 0.013, 0.012])), 0.012)  # olecranon
    # forearm: tapered, wrist flattened across the palm normal
    t = np.clip(((p - E) @ fa) / np.linalg.norm(W - E), 0, 1)
    flat = 1.0 + 0.38 * t ** 1.5
    dq = (p - W) @ H.palm_n
    pw = p + np.outer(dq * (flat - 1.0), H.palm_n)
    dfa = round_cone(pw, E + fa * 0.01, W - fa * 0.012, 0.040, 0.0285)
    d = smin(d, dfa, 0.02)
    Rf = frame_from(fa, -H.palm_n)
    d = smin(d, ellipsoid(p, E + fa * 0.075 - H.palm_n * 0.008 + H.lat * 0.004, Rf, np.array([0.085, 0.041, 0.036])), 0.03)   # extensors / brachioradialis
    d = smin(d, ellipsoid(p, E + fa * 0.085 + H.palm_n * 0.010, Rf, np.array([0.08, 0.034, 0.03])), 0.03)                      # flexors
    # palm: metacarpals merged into a slab, thinner along the palm normal
    dq = (p - W) @ H.palm_n
    pp = p + np.outer(dq * 0.45, H.palm_n)
    dp = None
    for f, (r0, r1) in zip(FINGERS, ((0.0115, 0.0108), (0.0118, 0.011), (0.011, 0.0104), (0.0102, 0.0094))):
        m, p1 = H.fing[f][0], H.fing[f][1]
        start = W + (m - W) * 0.4
        dd = round_cone(pp, start, p1, r0 + 0.002, r1)
        dp = dd if dp is None else smin(dp, dd, 0.012)
    dp = smin(dp, round_cone(pp, W - H.fwd * 0.01, W + H.fwd * 0.03, 0.026, 0.026), 0.018)
    d = smin(d, dp, 0.016)
    Rh = frame_from(H.fwd, H.palm_n)
    # thenar and hypothenar pads on the palm side
    t1, t2 = H.fing["thumb"][0], H.fing["thumb"][2]
    d = smin(d, ellipsoid(p, t1 * 0.55 + t2 * 0.45 + H.palm_n * 0.004 + H.lat * 0.0, frame_from(nrm(t2 - t1), H.palm_n),
                          np.array([0.024, 0.015, 0.0125])), 0.012)
    pm, pk = H.fing["pinky"][0], H.fing["pinky"][1]
    d = smin(d, ellipsoid(p, pm * 0.5 + pk * 0.5 + H.palm_n * 0.007 - H.fwd * 0.012, Rh, np.array([0.03, 0.011, 0.0095])), 0.012)
    # fingers
    rad = RAD
    for f, pts in H.fing.items():
        r = rad[f]
        df = None
        segs = ((pts[1], pts[2], r[0], r[1]), (pts[2], pts[3], r[1], r[2]), (pts[3], pts[4], r[2], r[3]))
        if f == "thumb":
            segs = ((pts[0] + nrm(pts[2] - pts[0]) * 0.004, pts[2], r[0] * 0.92, r[1]),) + segs[1:]
        for a, b, ra, rb in segs:
            ax = nrm(b - a)
            dn = H.palm_n - (H.palm_n @ ax) * ax
            dn = nrm(dn)
            q = p + np.outer(((p - a) @ dn) * 0.16, dn)       # fingers ~15% thinner dorso-palmar
            dd = round_cone(q, a, b, ra, rb)
            df = dd if df is None else smin(df, dd, 0.0015)
        # joint knuckles (slightly wider)
        # finger pad on the palm side of the distal segment
        a, b = pts[3], pts[4]
        df = smin(df, ellipsoid(p, a * 0.45 + b * 0.55 + H.palm_n * 0.0028, frame_from(nrm(b - a), H.palm_n),
                                np.array([r[3] * 1.1, r[3] * 0.85, r[3] * 0.7])), 0.004)
        k = 0.016 if f == "thumb" else 0.0075
        d = smin(d, df, k)
    # metacarpal heads (big knuckles) on the back of the hand
    for f in FINGERS:
        p1 = H.fing[f][1]
        d = smin(d, np.linalg.norm(p - (p1 - H.palm_n * 0.0025 - H.fwd * 0.004), axis=1) - 0.0070, 0.010)
    # cut above the shoulder joint (hidden by the sleeve / camera)
    cut = ((p - (S - ua * 0.035)) @ (-ua))
    d = np.maximum(d, cut)
    return d


# ---------------------------------------------------------------- surface detail


def seg_param(P, a, b):
    ab = b - a
    L = np.linalg.norm(ab)
    ax = ab / L
    t = (P - a) @ ax
    foot = a + np.clip(t, 0, L)[:, None] * ax
    return t / L, np.linalg.norm(P - foot, axis=1), ax, foot


def polyline_dist(P, pts, plane_n=None):
    Q = P
    pts = np.asarray(pts)
    if plane_n is not None:
        Q = P - np.outer(P @ plane_n, plane_n)
        pts = pts - np.outer(pts @ plane_n, plane_n)
    best = np.full(len(P), 1e9)
    for a, b in zip(pts[:-1], pts[1:]):
        if np.linalg.norm(b - a) < 1e-9:
            continue
        _, d, _, _ = seg_param(Q, a, b)
        best = np.minimum(best, d)
    return best


def bezier(a, c, b, n=32):
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * a + 2 * (1 - t) * t * c + t ** 2 * b


def wiggle(pts, amp, seed, n=48):
    rng = np.random.default_rng(seed)
    pts = np.asarray(pts, float)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    t = np.linspace(0, s[-1], n)
    q = np.stack([np.interp(t, s, pts[:, k]) for k in range(3)], 1)
    k = np.linspace(0, 1, n)[:, None]
    off = sum(np.sin(np.pi * (h + 1) * k + rng.uniform(0, 6, 3)) * rng.normal(0, 1, 3) / (h + 1) for h in range(4))
    off -= np.outer(1 - k[:, 0], off[0]) + np.outer(k[:, 0], off[-1])
    return q + off / (np.abs(off).max() + 1e-9) * amp


def finger_frames(H):
    """Per finger: segments (a, b, r_a, r_b) and an ownership distance for every vertex later."""
    out = {}
    for f, pts in H.fing.items():
        r = RAD[f]
        segs = [(pts[1], pts[2], r[0], r[1]), (pts[2], pts[3], r[1], r[2]), (pts[3], pts[4], r[2], r[3])]
        out[f] = segs
    return out


def surface_detail(P, N, H, seed=1):
    """Displacement (m), colour (sRGB) and roughness for the high-res right arm."""
    from scipy.spatial import cKDTree
    from reef_real import mix, smooth, value_noise3
    rng = np.random.default_rng(seed)
    n = len(P)
    disp = np.zeros(n)
    crease = np.zeros(n)
    pn, fwd, lat = H.palm_n, H.fwd, H.lat
    W, E, S = H.wrist, H.elbow, H.shoulder
    fa = nrm(W - E)
    Lf = np.linalg.norm(W - E)
    dors = smooth(-0.15, 0.45, N @ (-pn))
    palm = smooth(-0.15, 0.45, N @ pn)
    t_fore = ((P - E) @ fa) / Lf
    hand = smooth(-0.02, 0.01, (P - W) @ fwd)                    # 1 on the hand, 0 on the forearm
    FF = finger_frames(H)
    # ownership: nearest finger (beyond its knuckle)
    owner = np.full(n, -1)
    best = np.full(n, 1e9)
    names = list(FF)
    for i, f in enumerate(names):
        for a, b, ra, rb in FF[f]:
            t, d, ax, _ = seg_param(P, a, b)
            r = ra + (rb - ra) * np.clip(t, 0, 1)
            dd = d - r
            ok = (dd < best) & (dd < 0.004) & (t > -0.15)
            best[ok] = dd[ok]
            owner[ok] = i
    nail = np.zeros(n)
    nail_t = np.zeros(n)
    tipmask = np.zeros(n)
    joint_red = np.zeros(n)
    for i, f in enumerate(names):
        own = owner == i
        if not own.any():
            continue
        Po = P[own]
        a, b, ra, rb = FF[f][2]
        t, d, ax, foot = seg_param(Po, a, b)
        dv = nrm(-pn - (-pn @ ax) * ax)
        lt = np.cross(ax, dv)
        q = Po - foot
        th = np.arctan2(q @ lt, q @ dv)
        # nail plate, cuticle fold, lateral grooves, slight lengthwise ridges
        m = smooth(0.34, 0.40, t) * smooth(1.06, 0.99, t) * smooth(1.0, 0.82, np.abs(th))
        ridges = 0.00002 * np.cos(th * 38)
        disp[own] += (0.00032 + ridges) * m
        disp[own] -= 0.00035 * np.exp(-((t - 0.345) / 0.025) ** 2) * smooth(1.15, 0.85, np.abs(th))
        disp[own] -= 0.00025 * np.exp(-((np.abs(th) - 1.03) / 0.07) ** 2) * (t > 0.36) * (t < 1.0)
        nail[own] = np.maximum(nail[own], m)
        nail_t[own] = np.where(m > 0.01, t, nail_t[own])
        tipmask[own] = np.maximum(tipmask[own], smooth(0.55, 0.95, t))
        # joints: dorsal wrinkles, palmar flexion creases
        pts = H.fing[f]
        jl = [(pts[2], 1.0, 2), (pts[3], 0.7, 1), (pts[1], 0.5, 2)] if f != "thumb" else [(pts[3], 1.0, 2), (pts[2], 0.6, 1)]
        for j, strength, ncr in jl:
            axj = nrm(pts[min(4, [k for k in range(5) if np.allclose(pts[k], j)][-1] + 1)] - j)
            sj = (Po - j) @ axj
            qj = Po - j - np.outer(sj, axj)
            dvj = nrm(-pn - (-pn @ axj) * axj)
            ltj = np.cross(axj, dvj)
            thj = np.arctan2(qj @ ltj, qj @ dvj)
            dorsal_j = smooth(1.3, 0.6, np.abs(thj))
            palm_j = smooth(2.0, 2.6, np.abs(thj))
            env = np.exp(-(sj / 0.0042) ** 2)
            curved = sj + 0.0035 * (thj / 1.2) ** 2 * np.sign(sj + 1e-9) * 0.5
            wr = (0.5 + 0.5 * np.cos(2 * np.pi * curved / 0.0012)) ** 6
            disp[own] -= 0.00016 * strength * wr * env * dorsal_j
            crease[own] += 0.5 * strength * wr * env * dorsal_j
            joint_red[own] += strength * np.exp(-(sj / 0.006) ** 2) * dorsal_j
            for c in range(ncr):
                off = (c - (ncr - 1) / 2) * 0.0022
                line = np.exp(-((sj - off) / 0.0007) ** 2) * palm_j
                disp[own] -= 0.0003 * line
                crease[own] += line
    # palm creases (heart, head, life) and the hand's dorsal tendons
    I1, M1, R1, K1 = (H.fing[f][1] for f in FINGERS)
    T1 = H.fing["thumb"][0]
    toward_thumb = nrm((T1 - W) - ((T1 - W) @ pn) * pn - ((T1 - W) @ fwd) * fwd)
    A = W + (I1 - W) * 0.66 + toward_thumb * 0.009
    life = bezier(A, W + (T1 - W) * 0.55 + (I1 - W) * 0.25, W + fwd * 0.012 + toward_thumb * 0.004)
    head = bezier(A, W + (M1 - W) * 0.58, W + (K1 - W) * 0.52 - toward_thumb * 0.012)
    heart = bezier(W + (K1 - W) * 0.80 - toward_thumb * 0.012, W + (R1 - W) * 0.80, W + (I1 - W) * 0.84 - toward_thumb * 0.006)
    palm_reg = palm * hand * (owner < 0)
    for curve, w_, depth in ((life, 0.0008, 0.0005), (head, 0.0007, 0.00045), (heart, 0.0007, 0.00045)):
        dl = polyline_dist(P, wiggle(curve, 0.0012, int(depth * 1e6)), pn)
        line = np.exp(-(dl / (w_ * 1.5)) ** 2) * palm_reg
        disp -= depth * line
        crease += line
    # fine palm lines
    for k in range(10):
        a = W + fwd * rng.uniform(0.01, 0.07) + toward_thumb * rng.uniform(-0.03, 0.03)
        b = a + nrm(rng.normal(0, 1, 3) - (rng.normal(0, 1, 3) @ pn) * pn) * rng.uniform(0.008, 0.02)
        dl = polyline_dist(P, wiggle(np.stack([a, b]), 0.001, 50 + k, 12), pn)
        line = np.exp(-(dl / 0.0004) ** 2) * palm_reg
        disp -= 0.00012 * line
        crease += 0.4 * line
    for i, f in enumerate(FINGERS):
        p1 = H.fing[f][1]
        base = W + fwd * 0.004 + ((p1 - W) - ((p1 - W) @ fwd) * fwd - ((p1 - W) @ pn) * pn) * 0.35
        t, _, ax, _ = seg_param(P, base, p1 - fwd * 0.006)
        d2 = polyline_dist(P, np.stack([base, p1 - fwd * 0.006]), pn)
        env = smooth(0.0, 0.25, t) * smooth(1.05, 0.85, t)
        disp += 0.00045 * np.exp(-(d2 / 0.0024) ** 2) * env * dors * hand * (owner < 0)
    # veins: dorsal hand network and the forearm
    veins = np.zeros(n)
    for k, (fa_, fb_) in enumerate(((I1, M1), (M1, R1), (R1, K1))):
        st = W + ((fa_ + fb_) / 2 - W) * 0.78 - pn * 0.004
        en = W + fwd * 0.002 + lat * rng.uniform(-0.012, 0.012) - pn * 0.01
        mid = (st + en) / 2 + lat * rng.uniform(-0.01, 0.01)
        dl = polyline_dist(P, wiggle(bezier(st, mid, en, 24), 0.002, 70 + k, 120), pn)
        veins = np.maximum(veins, np.exp(-(dl / 0.0021) ** 2) * dors * hand * (owner < 0))
    # forearm: cylindrical coordinates around the forearm axis
    back_f = nrm(-pn - (-pn @ fa) * fa)
    side_f = np.cross(fa, back_f)
    q = P - E - np.outer(t_fore * Lf, fa)
    ang = np.arctan2(q @ side_f, q @ back_f)
    fore = smooth(0.02, 0.1, t_fore) * smooth(1.02, 0.95, t_fore) * (1 - hand)
    for k in range(3):
        a0 = rng.uniform(-1.2, 1.2)
        ts = np.linspace(0.08, 1.0, 40)
        aa = a0 + np.cumsum(rng.normal(0, 0.03, 40))
        ts = np.linspace(0.08, 1.0, 600)
        aa = np.interp(ts, np.linspace(0.08, 1.0, 40), aa)
        X = np.stack([ts * Lf, aa * 0.033], 1)
        Y = np.stack([t_fore * Lf, ang * 0.033], 1)
        from scipy.spatial import cKDTree as KD
        dd, _ = KD(np.repeat(X, 1, 0)).query(Y)
        veins = np.maximum(veins, np.exp(-(dd / 0.0026) ** 2) * fore * 0.6)
    disp += 0.00055 * veins
    # skin micro relief: pores, cross-hatched lines on the back, softer on the palm
    pores = value_noise3(P, 1400, seed + 3, 2)
    hatch = (1 - np.abs(value_noise3(P * np.array([1.0, 3.0, 1.0]), 500, seed + 4, 2))) ** 6 + \
            (1 - np.abs(value_noise3(P * np.array([3.0, 1.0, 1.0]), 500, seed + 5, 2))) ** 6
    disp += 0.00004 * pores - 0.00005 * hatch * (0.4 + 0.6 * dors)
    disp += 0.00012 * value_noise3(P, 120, seed + 6, 2)
    # ---------------- colour
    tan_back = np.array([0.73, 0.50, 0.36])
    tan_side = np.array([0.80, 0.60, 0.47])
    palm_c = np.array([0.86, 0.66, 0.56])
    col = mix(tan_side, tan_back, dors)
    col = mix(col, palm_c, palm * hand)
    sun = smooth(1.0, 0.6, ((P - S) @ nrm(E - S)) / np.linalg.norm(E - S))   # paler under the sleeve
    col = mix(col, np.array([0.84, 0.66, 0.55]), sun * 0.7)
    blot = value_noise3(P, 35, seed + 7, 3)
    col = col * (1 + 0.06 * blot[:, None])
    col = mix(col, np.array([0.76, 0.46, 0.38]), smooth(0.1, 0.7, value_noise3(P, 18, seed + 8, 2)) * 0.25)
    col = mix(col, np.array([0.72, 0.42, 0.36]), np.clip(joint_red, 0, 1) * 0.45)
    col = mix(col, np.array([0.84, 0.56, 0.50]), tipmask * palm * 0.5)
    col = mix(col, np.array([0.55, 0.52, 0.58]), veins * 0.18)
    # freckles and sun spots on the back of the hand and forearm
    fr_pts = P[(dors > 0.5) & (rng.random(n) < 0.0015)]
    if len(fr_pts):
        d, idx = cKDTree(fr_pts).query(P)
        rr = 0.0005 + 0.0009 * np.random.default_rng(seed + 9).random(len(fr_pts))[idx]
        col = mix(col, np.array([0.52, 0.32, 0.22]), np.exp(-(d / rr) ** 2) * 0.45 * dors)
    # grime in creases, under/around nails, on the palm
    grime = smooth(0.0, 0.7, value_noise3(P, 25, seed + 10, 3))
    col = mix(col, np.array([0.50, 0.36, 0.28]), np.clip(crease, 0, 1) * 0.25)
    col = mix(col, np.array([0.55, 0.45, 0.36]), grime * palm * 0.25)
    # healed scratches on the forearm
    for k in range(4):
        a0, t0 = rng.uniform(-0.8, 0.8), rng.uniform(0.25, 0.85)
        L = rng.uniform(0.015, 0.04)
        ts = np.linspace(t0 * Lf, t0 * Lf + L, 30)
        aa = (a0 + np.linspace(0, rng.normal(0, 0.4), 30)) * 0.033
        from scipy.spatial import cKDTree as KD
        dd, _ = KD(np.stack([ts, aa], 1)).query(np.stack([t_fore * Lf, ang * 0.033], 1))
        sc = np.exp(-(dd / 0.00035) ** 2) * fore
        col = mix(col, np.array([0.70, 0.36, 0.30]), sc * 0.6)
        disp -= 0.00004 * sc
    # nails
    nc = mix(np.array([0.84, 0.62, 0.58]), np.array([0.92, 0.82, 0.78]), smooth(0.43, 0.37, nail_t) * 0.8)
    nc = mix(nc, np.array([0.90, 0.86, 0.76]), smooth(0.955, 0.985, nail_t))
    nc = mix(nc, np.array([0.30, 0.24, 0.18]), np.exp(-((nail_t - 0.955) / 0.008) ** 2) * 0.5)
    col = mix(col, nc, nail)
    col = mix(col, np.array([0.45, 0.33, 0.25]), np.exp(-((nail_t - 0.35) / 0.02) ** 2) * (nail_t > 0) * 0.35)
    rough = 0.50 + 0.06 * value_noise3(P, 60, seed + 11, 2) + 0.08 * palm * hand + 0.1 * np.clip(crease, 0, 1)
    rough = rough - 0.06 * np.clip(joint_red, 0, 1)
    rough = rough * (1 - nail) + 0.26 * nail
    return disp, col, np.clip(rough, 0.2, 0.9)


# ---------------------------------------------------------------- bake high -> low


def emit_material(name, attr, color=True):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = attr
    e = nt.nodes.new("ShaderNodeEmission")
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(a.outputs["Color"] if color else a.outputs["Fac"], e.inputs["Color"])
    nt.links.new(e.outputs[0], o.inputs[0])
    return m


def bake_selected(pairs, name, size, ext=0.0025, dist=0.006):
    """pairs: [(low, [highs])] sharing one UV atlas; each low only sees its own highs."""
    from ue_export import _new_image, _pixels, fill_empty
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.render.bake.margin = 12
    sc.render.bake.margin_type = "EXTEND"
    tm = bpy.data.materials.new("bake_target")
    tm.use_nodes = True
    tn = tm.node_tree.nodes.new("ShaderNodeTexImage")
    tm.node_tree.nodes.active = tn
    for low, _ in pairs:
        low.data.materials.clear()
        low.data.materials.append(tm)
    mats = {"col": emit_material("hi_col", "Col"), "rough": emit_material("hi_rough", "Rough", False)}
    diffuse = bpy.data.materials.new("hi_diff")

    def setmat(m):
        for _, highs in pairs:
            for h in highs:
                h.data.materials.clear()
                h.data.materials.append(m)

    def run(img, kind, samples=1, **kw):
        tn.image = img
        sc.cycles.samples = samples
        for i, (low, highs) in enumerate(pairs):
            bpy.ops.object.select_all(action="DESELECT")
            for h in highs:
                h.select_set(True)
            low.select_set(True)
            bpy.context.view_layer.objects.active = low
            bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=ext, max_ray_distance=dist,
                                margin=0, use_clear=(i == 0), **kw)

    imgs = {}
    cover = _new_image(f"{name}_cover", size, noncolor=True)
    setmat(mats["col"])
    imgs["bc"] = _new_image(f"T_{name}_BC", size)
    run(imgs["bc"], "EMIT")
    rough = _new_image(f"{name}_rough", size, noncolor=True)
    setmat(mats["rough"])
    run(rough, "EMIT")
    setmat(diffuse)
    ao = _new_image(f"{name}_ao", size, noncolor=True)
    sc.world = sc.world or bpy.data.worlds.new("bake_world")
    sc.world.light_settings.distance = 0.03
    run(ao, "AO", samples=48)
    imgs["n"] = _new_image(f"T_{name}_N", size, noncolor=True)
    run(imgs["n"], "NORMAL", normal_space="TANGENT", normal_r="POS_X", normal_g="NEG_Y", normal_b="POS_Z")
    em = bpy.data.materials.new("cover_m")
    em.use_nodes = True
    em.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1, 1, 1, 1)
    em.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 1.0
    ct = em.node_tree.nodes.new("ShaderNodeTexImage")
    ct.image = cover
    em.node_tree.nodes.active = ct
    sc.cycles.samples = 1
    for i, (low, _) in enumerate(pairs):
        low.data.materials.clear()
        low.data.materials.append(em)
        bpy.ops.object.select_all(action="DESELECT")
        low.select_set(True)
        bpy.context.view_layer.objects.active = low
        bpy.ops.object.bake(type="EMIT", use_selected_to_active=False, margin=0, use_clear=(i == 0))
    mask = _pixels(cover)[..., 0]
    orm = np.zeros((size * size, 4), np.float32)
    orm[:, 0] = np.array(ao.pixels[:], np.float32).reshape(-1, 4)[:, 0] * 0.6 + 0.4
    orm[:, 1] = np.array(rough.pixels[:], np.float32).reshape(-1, 4)[:, 0]
    orm[:, 3] = 1
    imgs["orm"] = _new_image(f"T_{name}_ORM", size, noncolor=True)
    imgs["orm"].pixels.foreach_set(fill_empty(orm.reshape(size, size, 4), mask).ravel())
    for k in ("bc", "n"):
        imgs[k].pixels.foreach_set(fill_empty(_pixels(imgs[k]), mask).ravel())
    for low, _ in pairs:
        low.data.materials.clear()
    return imgs


# ---------------------------------------------------------------- gear: sleeve, bracelet, bandage


def surface_at(H, origins, dirs, smax=0.12):
    """Distance along each ray from origins (inside the arm) to the skin."""
    lo = np.zeros(len(origins))
    hi = np.full(len(origins), smax)
    for _ in range(28):
        mid = (lo + hi) / 2
        inside = arm_sdf(origins + dirs * mid[:, None], H) < 0
        lo = np.where(inside, mid, lo)
        hi = np.where(inside, hi, mid)
    return (lo + hi) / 2


def ring_frame(axis, ref):
    b = nrm(ref - (ref @ axis) * axis)
    c = np.cross(axis, b)
    return b, c


def build_sleeve(acc, H, seed=11):
    """Rolled-up linen shirt sleeve on the upper arm, from the cut down to mid-biceps."""
    from reef_real import mix, smooth, value_noise3
    S, E = H.shoulder, H.elbow
    ua = nrm(E - S)
    L = np.linalg.norm(E - S)
    b, c = ring_frame(ua, H.back)
    rows, cols = 60, 96
    t = np.linspace(-0.15, 0.50, rows)          # fraction of the upper arm (starts above the skin cut)
    a = np.linspace(0, 2 * np.pi, cols, endpoint=False)
    T, A = np.meshgrid(t, a, indexing="ij")
    D = np.cos(A)[..., None] * b + np.sin(A)[..., None] * c
    O = S + (T * L)[..., None] * ua
    Oc = S + (np.maximum(T, -0.10) * L)[..., None] * ua
    r = surface_at(H, Oc.reshape(-1, 3), D.reshape(-1, 3)).reshape(T.shape)
    cuff = smooth(0.36, 0.42, T) * smooth(0.51, 0.47, T)
    folds = 0.0022 * np.sin(A * 7 + 2.0 * np.sin(T * 9)) * smooth(0.0, 0.25, T) * (1 - cuff)
    wr = 0.0012 * value_noise3(np.stack([T * 8, np.cos(A) * 3, np.sin(A) * 3], -1).reshape(-1, 3), 1.0, seed, 3).reshape(T.shape)
    roll = 0.0075 * np.sin(np.clip((T - 0.36) / 0.15, 0, 1) * np.pi) ** 0.7
    off = 0.003 + folds * 0.8 + wr + roll * 0.8 + 0.0008 * np.sin(A * 3 + 1)
    off = off * smooth(0.505, 0.49, T) + 0.0012
    P = O + D * (r + off)[..., None]
    q = P.reshape(-1, 3)
    weave = (np.sin(q @ ua * 2600) * np.sin((q @ np.cross(ua, b)) * 2600)).reshape(T.shape)
    dirt = smooth(-0.2, 0.7, value_noise3(q, 20, seed + 1, 3)).reshape(T.shape)
    col = mix(np.array([0.80, 0.75, 0.64]), np.array([0.70, 0.64, 0.52]), 0.5 + 0.5 * value_noise3(q, 60, seed + 2, 2).reshape(T.shape))
    col = col * (1 + 0.04 * weave[..., None])
    col = mix(col, np.array([0.56, 0.48, 0.38]), dirt * 0.35)
    col = mix(col, np.array([0.62, 0.55, 0.44]), cuff * 0.25)
    acc.grid(P, col, np.full(T.shape, 0.88), 0, wrap=True)
    # dark cap closing the top (inside of the shirt) and the inner face of the hem
    top = np.stack([P[0], np.repeat(O[0, :1] - ua * 0.004, cols, 0)], 0)
    acc.grid(top, np.full((2, cols, 3), 0.22), np.full((2, cols), 0.95), 0, wrap=True)
    Pin = O[-1:] + D[-1:] * (r[-1:] + 0.0006)[..., None]
    acc.grid(np.concatenate([P[-1:], Pin], 0), np.concatenate([col[-1:], col[-1:] * 0.8], 0), np.full((2, cols), 0.9), 0, wrap=True)


def build_bracelet(acc, H, seed=21):
    """Braided three-strand cord with a cowrie-like shell, just above the wrist bone."""
    from reef_real import mix, value_noise3
    W, E = H.wrist, H.elbow
    fa = nrm(W - E)
    centre = W - fa * 0.03
    b, c = ring_frame(fa, -H.palm_n)
    n = 400
    a = np.linspace(0, 2 * np.pi, n)
    D = np.cos(a)[:, None] * b + np.sin(a)[:, None] * c
    r = surface_at(H, np.repeat(centre[None], n, 0), D)
    ring = centre + D * (r + 0.0034)[:, None]
    for k in range(3):
        ph = a * 18 + k * 2 * np.pi / 3
        pts = ring + D * (0.0017 * np.cos(ph))[:, None] + fa * (0.0022 * np.sin(ph))[:, None]
        colk = [(0.52, 0.16, 0.10), (0.44, 0.30, 0.16), (0.50, 0.18, 0.12)][k]
        acc.tube(pts, np.full(n, 0.0016), lambda P, s_, ck=colk: mix(np.array(ck), np.array(ck) * 0.7,
                 0.5 + 0.5 * value_noise3(P, 900, seed + k)), 0.8, 0, sides=8)
    # shell on the back of the wrist
    i = int(np.argmax(D @ (-H.palm_n)))
    p0 = ring[i] + D[i] * 0.0035
    ax = fa
    side = np.cross(D[i], ax)
    u = np.linspace(0, np.pi, 24)
    v = np.linspace(0, 2 * np.pi, 32, endpoint=False)
    U, V = np.meshgrid(u, v, indexing="ij")
    R = np.stack([np.cos(U) * 0.008, np.sin(U) * np.cos(V) * 0.0055, np.sin(U) * np.sin(V) * 0.0045], -1)
    R[..., 2] = np.maximum(R[..., 2], -0.0012)
    slit = np.exp(-((np.sin(V) + 1) / 0.08) ** 2)
    P = p0 + R[..., 0, None] * ax + R[..., 1, None] * side + R[..., 2, None] * D[i]
    teeth = (np.cos(U * 22) > 0.2) * (np.abs(np.sin(V) + 1) < 0.25)
    col = mix(np.array([0.93, 0.89, 0.80]), np.array([0.82, 0.70, 0.52]), 0.5 + 0.5 * value_noise3(P.reshape(-1, 3), 400, seed + 5).reshape(U.shape))
    col = mix(col, np.array([0.45, 0.35, 0.25]), teeth * 0.6)
    acc.grid(P, col, np.full(U.shape, 0.35), 0, wrap=True)


def build_bandage(acc, H, seed=31):
    """Off-white cloth strip wound four times around the forearm, frayed, with an old stain."""
    from reef_real import mix, smooth, value_noise3
    W, E = H.wrist, H.elbow
    fa = nrm(W - E)
    Lf = np.linalg.norm(W - E)
    b, c = ring_frame(fa, -H.palm_n)
    turns, width = 4.2, 0.042
    n, m = 620, 12
    s = np.linspace(0, 1, n)
    ang = s * turns * 2 * np.pi
    t0 = 0.40 + s * 0.30                      # along the forearm
    D = np.cos(ang)[:, None] * b + np.sin(ang)[:, None] * c
    w = np.linspace(-0.5, 0.5, m)
    S_, Wd = np.meshgrid(s, w, indexing="ij")
    tilt = 0.30 / turns / (2 * np.pi) * Lf     # helix pitch per radian
    O = E + ((0.40 + S_ * 0.30) * Lf)[..., None] * fa + (Wd * width)[..., None] * fa
    DD = np.repeat(D[:, None], m, 1)
    r = surface_at(H, O.reshape(-1, 3), DD.reshape(-1, 3)).reshape(S_.shape)
    layer = 0.0010 + 0.0012 * np.clip(S_ * turns - 0.5, 0, 3) / 3
    pucker = 0.0006 * np.sin(S_ * 300 + Wd * 3) * smooth(0.3, 0.5, np.abs(Wd))
    edge_fray = (np.abs(Wd) > 0.47) & (value_noise3(np.stack([S_ * 200, Wd, S_ * 0], -1).reshape(-1, 3), 1.0, seed, 2).reshape(S_.shape) > 0.2)
    P = O + DD * (r + layer + pucker - 0.0005 * smooth(0.42, 0.5, np.abs(Wd)))[..., None]
    keep = ~(edge_fray[:-1, :-1] | edge_fray[1:, 1:])
    q = P.reshape(-1, 3)
    weave = (np.sin(S_ * n * 1.7) * np.sin(Wd * 260)).reshape(S_.shape)
    col = mix(np.array([0.86, 0.83, 0.74]), np.array([0.74, 0.70, 0.60]), 0.5 + 0.5 * value_noise3(q, 80, seed + 1, 2).reshape(S_.shape))
    col = col * (1 + 0.05 * weave[..., None])
    stain = smooth(0.25, 0.6, value_noise3(q, 25, seed + 2, 3).reshape(S_.shape))
    col = mix(col, np.array([0.55, 0.34, 0.24]), stain * 0.45)
    col = mix(col, np.array([0.60, 0.52, 0.40]), smooth(0.35, 0.5, np.abs(Wd)) * 0.3)
    col = mix(col, np.array([0.66, 0.60, 0.50]), edge_fray * 0.6)
    acc.grid(P[:, ::-1], col[:, ::-1], np.full(S_.shape, 0.9), 0)
    # tucked loose end
    e = P[-1]
    return e


# ---------------------------------------------------------------- skinning


def bone_segments(H, side="r"):
    s = "_" + side
    S, E, W = H.shoulder, H.elbow, H.wrist
    u = E - S
    f = W - E
    segs = [("clavicle", H.clav * 0.3 + S * 0.7, S - nrm(u) * 0.02),
            ("upperarm", S, S + 0.25 * u), ("upperarm_twist_01", S + 0.25 * u, S + 0.55 * u),
            ("upperarm_twist_02", S + 0.55 * u, S + 0.85 * u), ("lowerarm", S + 0.85 * u, E + 0.3 * f),
            ("lowerarm_twist_02", E + 0.3 * f, E + 0.65 * f), ("lowerarm_twist_01", E + 0.65 * f, W - nrm(f) * 0.006),
            ("hand", W - nrm(f) * 0.004, W + H.fwd * 0.03)]
    for fn in FINGERS:
        m, p1, p2, p3, tip = H.fing[fn]
        segs += [(fn + "_metacarpal", W + (m - W) * 0.4, p1), (fn + "_01", p1, p2), (fn + "_02", p2, p3), (fn + "_03", p3, tip)]
    t1, _, t2, t3, tip = H.fing["thumb"]
    segs += [("thumb_01", t1, t2), ("thumb_02", t2, t3), ("thumb_03", t3, tip)]
    return [(n + s, a, b) for n, a, b in segs]


def skin_weights(P, segs, power=8, top=4, rigid=None):
    D = np.stack([seg_param(P, a, b)[1] for _, a, b in segs], 1)
    Wt = 1.0 / (D + 2e-4) ** power
    idx = np.argsort(-Wt, axis=1)[:, :top]
    w = np.take_along_axis(Wt, idx, 1)
    w /= w.sum(1, keepdims=True)
    return idx, w


# ---------------------------------------------------------------- polygonise


def polygonise(fn, lo, hi, vox, block=40):
    from skimage.measure import marching_cubes
    lo = np.asarray(lo, float)
    n = np.ceil((np.asarray(hi) - lo) / vox).astype(int)
    V, F = [], []
    base = 0
    half_diag = vox * block * math.sqrt(3) / 2
    for i in range(0, n[0], block):
        for j in range(0, n[1], block):
            for k in range(0, n[2], block):
                c = lo + (np.array([i, j, k]) + block / 2) * vox
                if abs(fn(c[None])[0]) > half_diag * 1.4 + 0.01:
                    continue
                xs = lo[0] + np.arange(i, min(i + block, n[0]) + 1) * vox
                ys = lo[1] + np.arange(j, min(j + block, n[1]) + 1) * vox
                zs = lo[2] + np.arange(k, min(k + block, n[2]) + 1) * vox
                X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")
                vals = fn(np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)).reshape(X.shape)
                if vals.min() > 0 or vals.max() < 0 or min(vals.shape) < 2:
                    continue
                v, f, _, _ = marching_cubes(vals, 0.0, spacing=(vox, vox, vox))
                V.append(v + np.array([xs[0], ys[0], zs[0]]))
                F.append(f + base)
                base += len(v)
    V = np.concatenate(V)
    F = np.concatenate(F)
    key = np.round(V / (vox * 1e-3)).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inv = inv.reshape(-1)
    V = V[first]
    F = inv[F]
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
    return V, F


def mesh_obj(name, V, F):
    me = bpy.data.meshes.new(name)
    me.from_pydata(V.tolist(), [], F.tolist())
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def build_shape(H, vox=0.0015):
    pts = np.concatenate([np.stack([H.shoulder, H.elbow, H.wrist])] + [np.stack(v) for v in H.fing.values()])
    lo, hi = pts.min(0) - 0.075, pts.max(0) + 0.075
    V, F = polygonise(lambda p: arm_sdf(p, H), lo, hi, vox)
    # skimage winds the faces outward for an SDF (negative inside)
    return V, F


def preview(objs, path, H, res=700):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 32
    sc.render.resolution_x = res
    sc.render.resolution_y = res
    sc.view_settings.view_transform = "AgX"
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.5, 0.58, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.4
    sc.world = w
    for e, r in ((3.5, (0.9, 0, 0.5)), (1.2, (1.2, 0, 3.6))):
        ld = bpy.data.lights.new("l", "SUN")
        ld.energy = e
        lo = bpy.data.objects.new("l", ld)
        sc.collection.objects.link(lo)
        lo.rotation_euler = r
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    sc.collection.objects.link(cam)
    cam.data.lens = 50
    cam.data.clip_start = 0.005
    sc.camera = cam
    tiles = []
    hc = (H.wrist + H.fing["middle"][2]) / 2
    views = ((hc, -H.palm_n, 0.32), (hc, H.palm_n, 0.32), (hc, nrm(-H.palm_n + H.lat * 0.8 + H.fwd * 0.5), 0.2),
             ((H.shoulder + H.wrist) / 2, np.array([-0.3, -1.0, 0.2]), 1.0))
    for c, d, dist in views:
        t = Vector(c)
        cam.location = t + Vector(nrm(d)) * dist
        cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = path + ".tmp.png"
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(sc.render.filepath)
        tiles.append(np.array(im.pixels[:], np.float32).reshape(res, res, 4))
        bpy.data.images.remove(im)
        os.remove(sc.render.filepath)
    out = bpy.data.images.new("prev", res * len(tiles), res, alpha=False)
    out.pixels.foreach_set(np.concatenate(tiles, 1).ravel())
    out.filepath_raw = path
    out.file_format = "PNG"
    out.save()


def build_right(H, vox, tex, name="FPArms"):
    from reef_real import laplacian_smooth, normals_of, set_colors, set_scalar, set_verts, smart_uv, verts_of
    V, F = build_shape(H, vox)
    base = mesh_obj("arm_hi", V, F)
    laplacian_smooth(base, 3, 0.5)
    # low: uniform quads, snapped back onto the smooth base
    low = base.copy()
    low.data = base.data.copy()
    low.name = "arm_lo"
    bpy.context.scene.collection.objects.link(low)
    m = low.modifiers.new("rm", "REMESH")
    m.mode = "VOXEL"
    m.voxel_size = 0.003
    m.adaptivity = 0.0
    sw = low.modifiers.new("sw", "SHRINKWRAP")
    sw.target = base
    sw.wrap_method = "NEAREST_SURFACEPOINT"
    bpy.context.view_layer.objects.active = low
    for mm in list(low.modifiers):
        bpy.ops.object.modifier_apply(modifier=mm.name)
    # high: one simple subdivision, then the detail
    sub = base.modifiers.new("sub", "SUBSURF")
    sub.subdivision_type = "SIMPLE"
    sub.levels = 1
    bpy.context.view_layer.objects.active = base
    bpy.ops.object.modifier_apply(modifier="sub")
    P = verts_of(base)
    N = normals_of(base)
    disp, col, rough = surface_detail(P, N, H)
    set_verts(base, P + N * disp[:, None])
    set_colors(base, col)
    set_scalar(base, rough, "Rough")
    for o in (base, low):
        for p in o.data.polygons:
            p.use_smooth = True
    print("HIGH", len(base.data.vertices), "LOW", len(low.data.vertices), "verts")
    return base, low


def obj_arrays(o):
    """verts, face index lists, per-loop UV, per-vertex 'part'."""
    me = o.data
    V = np.array([v.co for v in me.vertices])
    faces = [list(p.vertices) for p in me.polygons]
    uv = me.uv_layers["UVMap"].data
    loops = [[uv[li].uv[:] for li in p.loop_indices] for p in me.polygons]
    # part of every vertex from its face material: skin / g1 sleeve / g2 bracelet / g3 bandage
    names = [m.name.split(".")[0] for m in me.materials]
    code = {"skin": 0, "g1": 1, "g2": 2, "g3": 3}
    part = np.zeros(len(V), np.int32)
    for pg in me.polygons:
        part[list(pg.vertices)] = code.get(names[pg.material_index], 0)
    print("PARTS", np.bincount(part, minlength=4))
    return V, faces, loops, part


def assemble(V, faces, loops, keep_parts, part, mirror=False):
    keepv = np.isin(part, keep_parts)
    remap = -np.ones(len(V), np.int64)
    remap[keepv] = np.arange(keepv.sum())
    F, L = [], []
    for f, l in zip(faces, loops):
        if keepv[f].all():
            ff = [int(remap[i]) for i in f]
            if mirror:
                ff, l = ff[::-1], l[::-1]
            F.append(ff)
            L.append(l)
    Vk = V[keepv].copy()
    if mirror:
        Vk[:, 0] *= -1
    return Vk, F, L, part[keepv]


def build_final_mesh(name, parts):
    V = np.concatenate([p[0] for p in parts])
    F, L, base = [], [], 0
    for p in parts:
        F += [[i + base for i in f] for f in p[1]]
        L += p[2]
        base += len(p[0])
    me = bpy.data.meshes.new(name)
    me.from_pydata(V.tolist(), [], F)
    uvl = me.uv_layers.new(name="UVMap")
    flat = [uv for l in L for uv in l]
    uvl.data.foreach_set("uv", np.array(flat, np.float32).ravel())
    for pg in me.polygons:
        pg.use_smooth = True
    me.update()
    return me, V


def tag_part(o, k):
    from reef_real import set_scalar  # noqa: F401
    a = o.data.attributes.new("part", "INT", "POINT")
    a.data.foreach_set("value", np.full(len(o.data.vertices), k, np.int32))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="SourceArt/Models")
    ap.add_argument("--tex", type=int, default=2048)
    ap.add_argument("--stage", default="shape")
    ap.add_argument("--vox", type=float, default=0.0015)
    ap.add_argument("--preview", default="/tmp/arms_shape.png")
    a = ap.parse_args(argv)
    if a.stage == "anim":
        run_anims(os.path.join(a.out, "Characters", "FPArms"), a.preview)
        return
    arm, J = load_reference()
    lod0 = bpy.data.objects["SKM_Manny_Simple_LOD0"]
    for o in [o for o in bpy.data.objects if o.type == "MESH" and o is not lod0]:
        bpy.data.objects.remove(o)
    H = Hand(J, "r")
    if a.stage == "shape":
        lod0.hide_render = True
        V, F = build_shape(H, a.vox)
        o = mesh_obj("arm_r", V, F)
        for p in o.data.polygons:
            p.use_smooth = True
        preview([o], a.preview, H)
        return
    from jungle_real import Acc
    from reef_real import smart_uv, vcol_material
    from ue_export import _save_png, final_material
    lod0.hide_render = True
    hi, lo = build_right(H, a.vox, a.tex)
    tag_part(lo, 0)
    lo.data.materials.append(vcol_material("skin"))
    gear = []
    for k, fn in ((1, build_sleeve), (2, build_bracelet), (3, build_bandage)):
        acc = Acc()
        fn(acc, H)
        g = acc.build(f"gear{k}", [vcol_material(f"g{k}")])
        tag_part(g, k)
        gear.append(g)
    highs = [hi]
    for g in gear:
        gh = g.copy()
        gh.data = g.data.copy()
        bpy.context.scene.collection.objects.link(gh)
        gh.hide_render = True
        highs.append(gh)
    bpy.ops.object.select_all(action="DESELECT")
    for g in gear:
        g.select_set(True)
    lo.select_set(True)
    bpy.context.view_layer.objects.active = lo
    bpy.ops.object.join()
    smart_uv(lo, 80, 0.002)
    V, faces, loops, part = obj_arrays(lo)
    import bmesh
    lows = []
    for keep_gear in (False, True):
        o = lo.copy()
        o.data = lo.data.copy()
        bpy.context.scene.collection.objects.link(o)
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.verts.ensure_lookup_table()
        kill = [bm.verts[i] for i in range(len(V)) if (part[i] == 0) == keep_gear]
        bmesh.ops.delete(bm, geom=kill, context="VERTS")
        bm.to_mesh(o.data)
        bm.free()
        lows.append(o)
    imgs = bake_selected([(lows[0], highs[:1]), (lows[1], highs[1:])], "FPArms", a.tex)
    for o in lows:
        o.hide_render = True
    right = assemble(V, faces, loops, [0, 1, 2], part)
    left = assemble(V, faces, loops, [0, 1, 3], part, mirror=True)
    me, Vw = build_final_mesh("SK_FPArms", [right, left])
    parts_all = np.concatenate([right[3], left[3]])
    side = np.r_[np.zeros(len(right[0]), int), np.ones(len(left[0]), int)]
    # skin weights (computed on the right side, mirrored by name for the left)
    segs = bone_segments(H, "r")
    Pr = np.where(side[:, None] == 1, Vw * np.array([-1, 1, 1]), Vw)
    idx, w = skin_weights(Pr, segs)
    names_r = [n for n, _, _ in segs]
    br = names_r.index("lowerarm_twist_01_r")
    rigid = parts_all == 2
    idx[rigid] = br
    w[rigid] = 0
    w[rigid, 0] = 1
    # replace the mannequin LOD0 mesh, keep its parent/armature modifier
    for h in highs:
        h.hide_render = True
    lo.hide_render = True
    inv = np.array(lod0.matrix_world.inverted())
    Vl = Vw @ inv[:3, :3].T + inv[:3, 3]
    me.vertices.foreach_set("co", Vl.astype(np.float32).ravel())
    old = lod0.data
    lod0.data = me
    bpy.data.meshes.remove(old)
    lod0.name = "SK_FPArms"
    lod0.vertex_groups.clear()
    groups = {}
    for i in range(len(Vw)):
        nm_side = "_l" if side[i] else "_r"
        for j in range(idx.shape[1]):
            if w[i, j] < 1e-3:
                continue
            bn = names_r[idx[i, j]][:-2] + nm_side
            g = groups.get(bn) or lod0.vertex_groups.new(name=bn)
            groups[bn] = g
            g.add([i], float(w[i, j]), "REPLACE")
    final_material(lod0, "FPArms", imgs)
    lod0.hide_render = False
    out_dir = os.path.join(a.out, "Characters", "FPArms")
    os.makedirs(out_dir, exist_ok=True)
    for k, suffix in (("bc", "BC"), ("n", "N"), ("orm", "ORM")):
        _save_png(imgs[k], os.path.join(out_dir, f"T_FPArms_{suffix}.png"))
    print("FINAL", len(Vw), "verts", sum(len(p.vertices) - 2 for p in me.polygons), "tris", len(groups), "bones")
    export_skeletal(arm, lod0, os.path.join(out_dir, "SK_FPArms.fbx"))
    check_skeleton(os.path.join(out_dir, "SK_FPArms.fbx"), J)
    posed_preview(arm, lod0, a.preview, H)


def export_skeletal(arm, mesh, path):
    """FBX with the armature object named 'root' (becomes the root bone) and the skinned mesh."""
    top = arm.parent
    mw = arm.matrix_world.copy()
    arm.parent = None
    arm.matrix_world = mw
    for o in list(bpy.data.objects):
        if o.type == "EMPTY":
            bpy.data.objects.remove(o)
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    mesh.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"},
                             global_scale=1.0, apply_unit_scale=True, apply_scale_options="FBX_SCALE_NONE",
                             axis_forward="-Z", axis_up="Y", add_leaf_bones=False, primary_bone_axis="Y",
                             secondary_bone_axis="X", use_armature_deform_only=False, bake_anim=False,
                             mesh_smooth_type="FACE", use_tspace=True, path_mode="STRIP", embed_textures=False)


def check_skeleton(path, J):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    arm = [o for o in new if o.type == "ARMATURE"][0]
    err = max(np.linalg.norm(np.array(arm.matrix_world @ b.head_local) - J[b.name]) for b in arm.data.bones if b.name in J)
    msh = [o for o in new if o.type == "MESH"][0]
    print("SKELETON CHECK: bones", len(arm.data.bones), "max joint error", round(err * 1000, 3), "mm; mesh groups",
          len(msh.vertex_groups), "dims", tuple(round(x, 3) for x in msh.dimensions))
    for o in new:
        bpy.data.objects.remove(o)


def posed_preview(arm, mesh, path, H):
    """Rest pose views plus two frames of the mannequin attack animation."""
    preview([mesh], path, H)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath="SourceArt/Reference/FPArms/Anim_Attack_01.fbx")
    new = [o for o in bpy.data.objects if o not in before]
    src = [o for o in new if o.type == "ARMATURE"][0]
    act = src.animation_data.action if src.animation_data else None
    for o in new:
        if o is not src:
            bpy.data.objects.remove(o)
    src.hide_render = True
    if act is None:
        return
    arm.animation_data_create()
    arm.animation_data.action = act
    if hasattr(arm.animation_data, "action_slot") and act.slots:
        arm.animation_data.action_slot = act.slots[0]
    f0, f1 = act.frame_range
    sc = bpy.context.scene
    tiles = []
    res = 700
    cam = sc.camera
    for fr in (f0 + (f1 - f0) * 0.0, f0 + (f1 - f0) * 0.35, f0 + (f1 - f0) * 0.55):
        sc.frame_set(int(fr))
        dg = bpy.context.evaluated_depsgraph_get()
        ev = mesh.evaluated_get(dg)
        vs = np.array([ev.matrix_world @ v.co for v in ev.data.vertices])
        right = vs[vs[:, 0] < 0]
        c = right[np.argsort(right[:, 2])[:len(right) // 3]].mean(0) if len(right) else vs.mean(0)
        c = vs.mean(0)
        size = np.linalg.norm(vs.max(0) - vs.min(0))
        cam.location = Vector(c + np.array([0.15, -1.0, 0.35]) / 1.06 * size * 1.1)
        cam.rotation_euler = (Vector(c) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = path + ".tmp.png"
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(sc.render.filepath)
        tiles.append(np.array(im.pixels[:], np.float32).reshape(res, res, 4))
        bpy.data.images.remove(im)
        os.remove(sc.render.filepath)
    out = bpy.data.images.new("posed", res * len(tiles), res, alpha=False)
    out.pixels.foreach_set(np.concatenate(tiles, 1).ravel())
    out.filepath_raw = path.replace(".png", "_posed.png")
    out.file_format = "PNG"
    out.save()




# ---------------------------------------------------------------- first-person animations (swim, strike)

ANIM_FPS = 30


def quat_from_frames(f0, n0, f1, n1):
    """Rotation taking the orthonormal frame (f0, n0) onto (f1, n1)."""
    def basis(f, n):
        f = nrm(f)
        n = nrm(n - (n @ f) * f)
        return np.stack([f, n, np.cross(f, n)], 1)
    return basis(f1, n1) @ basis(f0, n0).T


def rot_between(a, b):
    a, b = nrm(a), nrm(b)
    v = np.cross(a, b)
    c = a @ b
    if np.linalg.norm(v) < 1e-9:
        return np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * (1 / (1 + c))


def axis_angle(axis, ang):
    axis = nrm(axis)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K


class Poser:
    """Sets pose bones from world-space rotations (metres), keeping each bone head where its parent puts it."""

    def __init__(self, arm):
        self.arm = arm
        self.W = np.array(arm.matrix_world)
        self.Winv = np.linalg.inv(self.W)
        self.rest = {b.name: np.array(arm.matrix_world @ b.matrix_local) for b in arm.data.bones}

    def rest_rot(self, name):
        R = self.rest[name][:3, :3]
        return R / np.linalg.norm(R[:, 0])

    def world(self, name):
        pb = self.arm.pose.bones[name]
        M = self.W @ np.array(pb.matrix)
        return M

    def set_world_rot(self, name, R):
        pb = self.arm.pose.bones[name]
        bpy.context.view_layer.update()
        cur = self.world(name)
        sc = np.linalg.norm(cur[:3, 0])
        M = np.eye(4)
        M[:3, :3] = R * sc
        M[:3, 3] = cur[:3, 3]
        pb.matrix = Matrix((self.Winv @ M).tolist())
        bpy.context.view_layer.update()

    def head(self, name):
        bpy.context.view_layer.update()
        return self.world(name)[:3, 3]


def pose_arm(P, side, T, fdir, pn, pole, twist_share=(0.5, 0.35)):
    s = "_" + side
    S = P.head("upperarm" + s)
    E0 = P.rest["lowerarm" + s][:3, 3]
    W0 = P.rest["hand" + s][:3, 3]
    S0 = P.rest["upperarm" + s][:3, 3]
    l1, l2 = np.linalg.norm(E0 - S0), np.linalg.norm(W0 - E0)
    d = np.linalg.norm(T - S)
    d = min(d, (l1 + l2) * 0.999)
    u = nrm(T - S)
    T = S + u * d
    a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    h = math.sqrt(max(l1 * l1 - a * a, 0))
    v = nrm((pole - S) - ((pole - S) @ u) * u)
    E = S + a * u + h * v
    # upper arm: swing the rest direction onto S->E, keep the bend plane facing the pole
    Ru = rot_between(E0 - S0, E - S)
    P.set_world_rot("upperarm" + s, Ru @ P.rest_rot("upperarm" + s))
    # forearm swing
    cur_f = P.world("lowerarm" + s)[:3, :3]
    cur_f = cur_f / np.linalg.norm(cur_f[:, 0])
    cur_dir = P.head("hand" + s) - P.head("lowerarm" + s)
    Rf = rot_between(cur_dir, T - E)
    P.set_world_rot("lowerarm" + s, Rf @ cur_f)
    # hand target orientation from (finger direction, palm normal)
    hand_rest = P.rest_rot("hand" + s)
    H0 = REST_HAND[side]
    Rh = quat_from_frames(H0[0], H0[1], fdir, pn) @ hand_rest
    # distribute the forearm roll: lowerarm, twist_01, hand
    fa = nrm(T - E)
    cur_h = P.world("hand" + s)[:3, :3]
    cur_h = cur_h / np.linalg.norm(cur_h[:, 0])
    Rd = Rh @ cur_h.T
    # twist component of Rd about the forearm axis
    q = Matrix(Rd.tolist()).to_quaternion()
    tw = np.array([q.x, q.y, q.z]) @ fa
    phi = 2 * math.atan2(tw, q.w)
    Rl = P.world("lowerarm" + s)[:3, :3]
    Rl = Rl / np.linalg.norm(Rl[:, 0])
    P.set_world_rot("lowerarm" + s, axis_angle(fa, phi * twist_share[0]) @ Rl)
    Rt = P.world("lowerarm_twist_01" + s)[:3, :3]
    Rt = Rt / np.linalg.norm(Rt[:, 0])
    P.set_world_rot("lowerarm_twist_01" + s, axis_angle(fa, phi * twist_share[1]) @ Rt)
    P.set_world_rot("hand" + s, Rh)


def curl_fingers(P, side, curls, thumb=(0.0, 0.0, 0.0), spread=0.0):
    """curls: (mcp, pip, dip) radians for the four fingers; rotation about the hand's across-palm axis."""
    s = "_" + side
    Hh = HANDS[side]
    for k, f in enumerate(FINGERS):
        for j, ang in zip(("_01", "_02", "_03"), curls):
            nm = f + j + s
            R = P.world(nm)[:3, :3]
            R = R / np.linalg.norm(R[:, 0])
            Rh = P.world("hand" + s)[:3, :3]
            Rh = Rh / np.linalg.norm(Rh[:, 0])
            lat = Rh @ (P.rest_rot("hand" + s).T @ Hh.lat)
            if j == "_01" and spread:
                pn = Rh @ (P.rest_rot("hand" + s).T @ Hh.palm_n)
                R = axis_angle(pn, spread * (k - 1.5) * (1 if side == "r" else -1)) @ R
            P.set_world_rot(nm, axis_angle(lat, -ang if side == "r" else ang) @ R)
    for j, ang in zip(("_01", "_02", "_03"), thumb):
        nm = "thumb" + j + s
        R = P.world(nm)[:3, :3]
        R = R / np.linalg.norm(R[:, 0])
        Rh = P.world("hand" + s)[:3, :3]
        Rh = Rh / np.linalg.norm(Rh[:, 0])
        fw = Rh @ (P.rest_rot("hand" + s).T @ Hh.fwd)
        pn = Rh @ (P.rest_rot("hand" + s).T @ Hh.palm_n)
        ax = fw if j == "_01" else np.cross(fw, pn)
        P.set_world_rot(nm, axis_angle(ax, (-ang if side == "r" else ang)) @ R)


REST_HAND = {}
HANDS = {}


def catmull(keys, t, loop):
    """keys: list of (time, value array). Smooth interpolation."""
    ts = np.array([k[0] for k in keys])
    vs = [np.asarray(k[1], float) for k in keys]
    n = len(keys)
    i = int(np.searchsorted(ts, t, side="right") - 1)
    i = min(max(i, 0), n - 2)
    t0, t1 = ts[i], ts[i + 1]
    u = 0 if t1 == t0 else (t - t0) / (t1 - t0)
    p1, p2 = vs[i], vs[i + 1]
    p0 = vs[i - 1] if i > 0 else (vs[n - 2] if loop else p1)
    p3 = vs[i + 2] if i + 2 < n else (vs[1] if loop else p2)
    return 0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3)


def anim_specs():
    """Hand keyframes in character space (metres, forward = -Y, up = +Z)."""
    swim = {"length": 1.6, "loop": True, "sides": {}}
    for side, sx in (("r", 1), ("l", -1)):
        out = np.array([sx * -1.0, 0, 0])            # outward for this side
        swim["sides"][side] = {
            "pos": [(0.0, (sx * -0.10, -0.44, 1.30)), (0.30, (sx * -0.11, -0.72, 1.36)), (0.55, (sx * -0.45, -0.56, 1.32)),
                    (0.78, (sx * -0.22, -0.40, 1.21)), (1.0, (sx * -0.10, -0.44, 1.30))],
            "fdir": [(0.0, (0, -1, 0.1)), (0.30, (0, -1, 0.05)), (0.55, (sx * -0.5, -1, 0)), (0.78, (sx * 0.4, -1, -0.3)), (1.0, (0, -1, 0.1))],
            "pn": [(0.0, (sx * 0.3, 0, -1)), (0.30, (sx * 0.2, 0, -1)), (0.55, tuple(out * 0.9 + np.array([0, 0.3, -0.4]))),
                   (0.78, (sx * 0.4, 1, -0.3)), (1.0, (sx * 0.3, 0, -1))],
            "pole": (sx * -0.7, 0.25, 0.95),
            "curl": [(0.0, (0.06, 0.08, 0.05)), (0.55, (0.10, 0.12, 0.06)), (1.0, (0.06, 0.08, 0.05))],
            "thumb": (0.25, 0.1, 0.1), "spread": 0.0}
    strike = {"length": 0.8, "loop": False, "sides": {
        "r": {"pos": [(0.0, (-0.20, -0.36, 1.30)), (0.30, (-0.27, -0.18, 1.42)), (0.48, (-0.11, -0.70, 1.40)),
                      (0.65, (-0.12, -0.66, 1.38)), (1.0, (-0.20, -0.36, 1.30))],
              "fdir": [(0.0, (0.15, -1, 0.35)), (0.30, (0.1, -0.6, 0.9)), (0.48, (0.1, -1, 0.1)), (0.65, (0.1, -1, 0.1)), (1.0, (0.15, -1, 0.35))],
              "pn": [(0.0, (1, 0, 0)), (1.0, (1, 0, 0))],
              "pole": (-0.6, 0.2, 0.9),
              "curl": [(0.0, (1.25, 1.45, 0.9)), (1.0, (1.25, 1.45, 0.9))],
              "thumb": (0.5, 0.6, 0.5), "spread": 0.0},
        "l": {"pos": [(0.0, (0.27, -0.36, 1.10)), (0.48, (0.29, -0.32, 1.08)), (1.0, (0.27, -0.36, 1.10))],
              "fdir": [(0.0, (-0.2, -1, 0.1)), (1.0, (-0.2, -1, 0.1))],
              "pn": [(0.0, (-0.6, 0, -1)), (1.0, (-0.6, 0, -1))],
              "pole": (0.6, 0.2, 0.9),
              "curl": [(0.0, (0.45, 0.6, 0.35)), (1.0, (0.45, 0.6, 0.35))],
              "thumb": (0.25, 0.25, 0.15), "spread": 0.0}}}
    return {"A_FP_Swim": swim, "A_FP_Strike": strike}


def make_action(arm, name, spec):
    P = Poser(arm)
    act = bpy.data.actions.new(name)
    arm.animation_data_create()
    arm.animation_data.action = act
    nfr = int(round(spec["length"] * ANIM_FPS))
    sc = bpy.context.scene
    sc.render.fps = ANIM_FPS
    sc.frame_start, sc.frame_end = 0, nfr
    bones = [b.name for b in arm.pose.bones]
    for fr in range(nfr + 1):
        t = fr / nfr
        for pb in arm.pose.bones:
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.location = (0, 0, 0)
        bpy.context.view_layer.update()
        for side, sp in spec["sides"].items():
            T = catmull(sp["pos"], t, spec["loop"])
            fd = catmull(sp["fdir"], t, spec["loop"])
            pn = catmull(sp["pn"], t, spec["loop"])
            pose_arm(P, side, np.asarray(T), nrm(fd), nrm(pn), np.asarray(sp["pole"]))
            curl_fingers(P, side, catmull(sp["curl"], t, spec["loop"]), sp["thumb"], sp["spread"])
        for nm in bones:
            pb = arm.pose.bones[nm]
            pb.keyframe_insert("rotation_quaternion", frame=fr)
            pb.keyframe_insert("location", frame=fr)
    return act


def fp_camera_frames(arm, mesh, act, path, nshots=4):
    sc = bpy.context.scene
    cam = sc.camera
    cam.data.lens = 18          # ~90 deg horizontal on a 1:1 frame
    cam.location = (0.0, -0.10, 1.64)
    cam.rotation_euler = (math.radians(78), 0, math.radians(180))
    arm.animation_data.action = act
    if hasattr(arm.animation_data, "action_slot") and act.slots:
        arm.animation_data.action_slot = act.slots[0]
    tiles = []
    res = 600
    sc.render.resolution_x = res
    sc.render.resolution_y = res
    for k in range(nshots):
        sc.frame_set(int(sc.frame_end * k / nshots))
        sc.render.filepath = path + ".tmp.png"
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(sc.render.filepath)
        tiles.append(np.array(im.pixels[:], np.float32).reshape(res, res, 4))
        bpy.data.images.remove(im)
        os.remove(sc.render.filepath)
    out = bpy.data.images.new("fp", res * len(tiles), res, alpha=False)
    out.pixels.foreach_set(np.concatenate(tiles, 1).ravel())
    out.filepath_raw = path
    out.file_format = "PNG"
    out.save()


def export_action(arm, act, path):
    arm.animation_data.action = act
    if hasattr(arm.animation_data, "action_slot") and act.slots:
        arm.animation_data.action_slot = act.slots[0]
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE"},
                             global_scale=1.0, apply_unit_scale=True, apply_scale_options="FBX_SCALE_NONE",
                             axis_forward="-Z", axis_up="Y", add_leaf_bones=False, primary_bone_axis="Y",
                             secondary_bone_axis="X", bake_anim=True, bake_anim_use_all_actions=False,
                             bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True,
                             bake_anim_simplify_factor=0.0)


def run_anims(out_dir, preview_path):
    """Load the exported SK_FPArms, author the actions, render first-person frames, export the FBX."""
    from ue_export import final_material
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _, J = load_reference()
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.ops.import_scene.fbx(filepath=os.path.join(out_dir, "SK_FPArms.fbx"))
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = [o for o in bpy.data.objects if o.type == "MESH"][0]
    imgs = {k: bpy.data.images.load(os.path.join(out_dir, f"T_FPArms_{s}.png")) for k, s in (("bc", "BC"), ("n", "N"), ("orm", "ORM"))}
    for k in ("n", "orm"):
        imgs[k].colorspace_settings.name = "Non-Color"
    final_material(mesh, "FPArms", imgs)
    for side in ("r", "l"):
        HANDS[side] = Hand(J, side)
        REST_HAND[side] = (HANDS[side].fwd, HANDS[side].palm_n)
    preview([mesh], preview_path + ".tmp_rest.png", HANDS["r"], res=300)
    for name, spec in anim_specs().items():
        act = make_action(arm, name, spec)
        fp_camera_frames(arm, mesh, act, preview_path.replace(".png", f"_{name}.png"))
        export_action(arm, act, os.path.join(out_dir, f"{name}.fbx"))
        print("ANIM", name, int(round(spec["length"] * ANIM_FPS)) + 1, "frames")


if __name__ == "__main__":
    main(sys.argv[1:])
