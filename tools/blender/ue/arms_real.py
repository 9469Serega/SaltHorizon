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
# finger half-widths (m) at the knuckle, PIP, DIP and tip; T68: slimmer than T18, natural adult male hand
RAD = {"index": (0.0103, 0.0097, 0.0089, 0.0083), "middle": (0.0106, 0.0100, 0.0092, 0.0085),
       "ring": (0.0100, 0.0094, 0.0087, 0.0080), "pinky": (0.0089, 0.0083, 0.0077, 0.0071),
       "thumb": (0.0132, 0.0116, 0.0106, 0.0096)}
TIP_LEN = {"index": 0.86, "middle": 0.86, "ring": 0.88, "pinky": 0.88, "thumb": 0.80}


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
            tip = p3 + d3 * np.linalg.norm(p3 - p2) * TIP_LEN[f]
            self.fing[f] = [m, p1, p2, p3, tip]
        t1, t2, t3 = g("thumb_01"), g("thumb_02"), g("thumb_03")
        self.fing["thumb"] = [t1, t1, t2, t3, t3 + nrm(t3 - t2) * np.linalg.norm(t3 - t2) * TIP_LEN["thumb"]]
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



def ell_capsule(p, a, b, rw, rd, rp, dn, rend=None):
    """Finger phalanx a->b with an elliptical cross-section: half-width rw(t) across, rd(t) towards the
    back of the hand (dn), rp(t) towards the palm; rounded ends of radius rend. Returns a lower bound of the
    distance (safe for marching cubes), negative inside."""
    ab = b - a
    L = np.linalg.norm(ab)
    ax = ab / L
    dv = nrm(dn - (dn @ ax) * ax)
    lt = np.cross(ax, dv)
    q = p - a
    s = q @ ax
    t = np.clip(s / L, 0, 1)
    over = np.where(s < 0, s, np.where(s > L, s - L, 0.0))
    xd = q @ dv
    xl = q @ lt
    w = rw(t)
    side = np.where(xd > 0, rd(t), rp(t))
    re = w if rend is None else rend
    e = np.sqrt((xl / w) ** 2 + (xd / side) ** 2 + (over / re) ** 2)
    return (e - 1.0) * np.minimum(np.minimum(w, side), re)


def catmull_path(ctrl, n):
    """Dense centreline through the control points (centripetal-free uniform Catmull-Rom)."""
    P = np.asarray(ctrl, float)
    P = np.concatenate([P[:1] * 2 - P[1:2], P, P[-1:] * 2 - P[-2:-1]])
    out = []
    per = max(2, n // (len(ctrl) - 1))
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for t in np.linspace(0, 1, per, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(P[-2])
    return np.array(out)


def finger_sdf(p, H, f):
    """One finger as a continuous tube along a smooth centreline: elliptical cross-section, slight waist on
    every phalanx, low bony bumps on the back of the joints, fleshy pads and creases on the palm side, a
    flat nail bed and a rounded pulp at the tip."""
    pts = H.fing[f]
    r = RAD[f]
    dn = -H.palm_n
    thumb = f == "thumb"
    if thumb:
        ctrl = [pts[0] + nrm(pts[2] - pts[0]) * 0.004, pts[2], pts[3], pts[4]]
        jr = [r[0] * 0.98, r[1], r[2], r[3]]
    else:
        ctrl = [pts[1] - nrm(pts[1] - pts[0]) * 0.010, pts[1], pts[2], pts[3], pts[4]]
        jr = [r[0] * 1.02, r[0], r[1], r[2], r[3]]
    C = catmull_path(ctrl, 48)
    seg = np.linalg.norm(np.diff(C, axis=0), axis=1)
    S = np.r_[0, np.cumsum(seg)]
    js = [S[np.argmin(np.linalg.norm(C - c, axis=1))] for c in ctrl]   # arc length at every joint
    Ltot = S[-1]
    s_tipj = js[-2]                                                      # DIP joint (IP for the thumb)
    rw = np.interp(S, js, jr)
    # waist on each phalanx shaft
    for a, b in zip(js[-4 if not thumb else -3:-1], js[-3 if not thumb else -2:]):
        u = np.clip((S - a) / (b - a), 0, 1)
        rw = rw * (1 - 0.03 * np.sin(np.pi * u) ** 1.5)
    rd = rw * 0.80
    rp = rw * 0.88
    joints = js[1:-1] if not thumb else js[1:-1]
    for k, sj in enumerate(joints):
        rd = rd + rw * (0.05 if k < len(joints) - 1 else 0.035) * np.exp(-((S - sj) / 0.0055) ** 2)   # knuckle
        rp = rp - rw * 0.07 * np.exp(-((S - sj) / 0.0028) ** 2)                                        # crease
    # pads between creases
    for a, b in zip(joints[:-1] + [joints[-1]], joints[1:] + [Ltot]):
        u = np.clip((S - a) / (b - a), 0, 1)
        rp = rp + rw * 0.06 * np.sin(np.pi * u) * ((S > a) & (S < b))
    # distal phalanx: flatter nail bed, fuller pulp, rounded tip
    u = np.clip((S - s_tipj) / (Ltot - s_tipj), 0, 1)
    rd = rd * (1 - 0.06 * u ** 1.5)
    rp = rp * (1 + 0.06 * np.sin(np.pi * np.clip(u * 0.9 + 0.1, 0, 1)))
    lo, hi = C.min(0) - 0.045, C.max(0) + 0.045
    near = np.all((p > lo) & (p < hi), axis=1)
    out = np.full(len(p), 0.03)
    if not near.any():
        return out
    q0 = p[near]
    best = np.full(len(q0), 1e9)
    n = len(C) - 1
    for i in range(n):
        a, b = C[i], C[i + 1]
        L = seg[i]
        ax = (b - a) / L
        dv = nrm(dn - (dn @ ax) * ax)
        lt = np.cross(ax, dv)
        q = q0 - a
        sx = q @ ax
        t = np.clip(sx / L, 0, 1)
        over = np.where(sx < 0, sx, np.where(sx > L, sx - L, 0.0))
        w = rw[i] + (rw[i + 1] - rw[i]) * t
        sd = rd[i] + (rd[i + 1] - rd[i]) * t
        sp = rp[i] + (rp[i + 1] - rp[i]) * t
        xd = q @ dv
        side = np.where(xd > 0, sd, sp)
        re = w * (0.95 if i == n - 1 else 1.0)
        e = np.sqrt(((q @ lt) / w) ** 2 + (xd / side) ** 2 + (over / re) ** 2)
        best = np.minimum(best, (e - 1.0) * np.minimum(np.minimum(w, side), re))
    out[near] = best
    return out


def palm_sdf(p, H):
    """The palm as one lofted, slightly arched slab from the wrist to the knuckle line: narrow and
    thick at the wrist, wide and thinner at the knuckles, flatter on the back than on the palm side."""
    W, fwd, lat, pn = H.wrist, H.fwd, H.lat, H.palm_n
    k1 = [H.fing[f][1] for f in FINGERS]
    L = np.mean([(k - W) @ fwd for k in k1]) - 0.006
    lat_i, lat_k = (k1[0] - W) @ lat, (k1[3] - W) @ lat
    q = p - W
    s = q @ fwd
    t = np.clip(s / L, 0, 1)
    over = np.where(s < 0, s, np.where(s > L, s - L, 0.0))
    c_lat = (0.0 + ((lat_i + lat_k) / 2 - 0.0) * t) - 0.002
    half_w = 0.030 + (abs(lat_k - lat_i) / 2 + 0.0085 - 0.030) * t ** 0.8
    xl = q @ lat - c_lat
    # back of the hand arches over the metacarpals: centre line sits higher than the edges
    arch = 0.0035 * (1 - (xl / np.maximum(half_w, 1e-4)) ** 2).clip(0, 1) * np.sin(np.pi * np.clip(t * 0.9 + 0.1, 0, 1))
    xn = q @ pn - (0.0015 - 0.0015 * t)          # + toward the palm
    tb = 0.0150 - 0.0040 * t + arch              # back (dorsal) half-thickness
    tp = 0.0160 - 0.0030 * t                     # palm half-thickness (thenar/hypothenar added separately)
    side = np.where(xn < 0, tb, tp)
    # superellipse cross-section (flat back and palm, rounded edges)
    e = ((np.abs(xl) / half_w) ** 2.6 + (np.abs(xn) / side) ** 2.6) ** (1 / 2.6)
    e = np.sqrt(e ** 2 + (over / 0.014) ** 2)
    return (e - 1.0) * np.minimum(np.minimum(half_w, side), 0.014)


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
    # palm: lofted slab, then the thenar (thumb) and hypothenar (little finger) pads
    d = smin(d, palm_sdf(p, H), 0.014)
    Rh = frame_from(H.fwd, H.palm_n)
    t1, t2 = H.fing["thumb"][0], H.fing["thumb"][2]
    d = smin(d, ellipsoid(p, t1 * 0.52 + t2 * 0.48 + H.palm_n * 0.003, frame_from(nrm(t2 - t1), H.palm_n),
                          np.array([0.026, 0.0145, 0.0120])), 0.012)
    pm, pk = H.fing["pinky"][0], H.fing["pinky"][1]
    d = smin(d, ellipsoid(p, pm * 0.55 + pk * 0.45 + H.palm_n * 0.006 - H.fwd * 0.010 + H.lat * 0.004, Rh,
                          np.array([0.030, 0.0105, 0.0095])), 0.012)
    # thumb web (first dorsal interosseous) between the thumb metacarpal and the index knuckle
    ti, t2_, im = H.fing["thumb"][0], H.fing["thumb"][2], H.fing["index"][1]
    wc = t2_ * 0.45 + im * 0.25 + ti * 0.30 - H.palm_n * 0.002
    d = smin(d, ellipsoid(p, wc, frame_from(nrm(t2_ - H.fing["index"][0]), H.palm_n), np.array([0.024, 0.013, 0.0075])), 0.012)
    # fingers
    for f in H.fing:
        k = 0.014 if f == "thumb" else 0.0065
        d = smin(d, finger_sdf(p, H, f), k)
    # metacarpal heads: low, bony knuckles on the back of the hand
    for f, rr in zip(FINGERS, (0.0062, 0.0066, 0.0060, 0.0054)):
        if os.environ.get("T68_NOKN"):
            break
        p1 = H.fing[f][1]
        d = smin(d, np.linalg.norm(p - (p1 + H.palm_n * 0.0010 - H.fwd * 0.0045), axis=1) - rr, 0.0065)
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


# ---------------------------------------------------------------- T68: per-texel skin


def sdf_ao(P, N, H, steps=(0.0015, 0.004, 0.008, 0.015, 0.026), k=0.55):
    """Ambient occlusion from the arm's own distance field (no bake rays, so no blotches)."""
    occ = np.zeros(len(P))
    for i, hgt in enumerate(steps):
        d = arm_sdf(P + N * hgt, H)
        occ += np.clip(hgt - d, 0, None) / hgt * 0.5 ** i
    return np.clip(1.0 - k * occ, 0.25, 1.0)


def fingerprint(s, a, c, period=0.00048):
    """Ridges of a loop-and-whorl print around centre c in (along, around) metres."""
    ds, da = s - c[0], a - c[1]
    r = np.sqrt((ds / 1.25) ** 2 + da ** 2)
    ang = np.arctan2(ds, da)
    return np.sin(2 * np.pi * (r + 0.0003 * np.sin(2 * ang)) / period)



def _hash3(c, seed, k):
    """k uniform floats in [0, 1) per integer cell (vectorised integer hash)."""
    h = (c[:, 0].astype(np.uint64) * np.uint64(73856093)) ^ (c[:, 1].astype(np.uint64) * np.uint64(19349663)) ^ \
        (c[:, 2].astype(np.uint64) * np.uint64(83492791)) ^ np.uint64(seed * 2654435761 % (1 << 32))
    out = []
    for i in range(k):
        h = h ^ (h >> np.uint64(15))
        h = (h * np.uint64(0x2C1B3C6D)) & np.uint64(0xFFFFFFFF)
        h = h ^ (h >> np.uint64(12))
        h = (h * np.uint64(0x297A2D39)) & np.uint64(0xFFFFFFFF)
        h = h ^ (h >> np.uint64(15)) ^ np.uint64(i * 0x9E3779B9 % (1 << 32))
        out.append((h & np.uint64(0xFFFFFF)).astype(np.float64) / float(1 << 24))
    return out


def worley3(P, cell, seed, keep=1.0):
    """Distance (m) to the nearest jittered feature point (one per grid cell, each kept with probability
    `keep`) and that point's own random value: round freckles, pores and spots instead of blocky noise."""
    q = P / cell
    base = np.floor(q).astype(np.int64)
    best = np.full(len(P), 9.0)
    val = np.zeros(len(P))
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                c = base + np.array([dx, dy, dz])
                jx, jy, jz, kp, v = _hash3(c + 1000000, seed, 5)
                fp = c + np.stack([jx, jy, jz], 1)
                d = np.linalg.norm(q - fp, axis=1)
                d = np.where(kp < keep, d, 9.0)
                upd = d < best
                best[upd] = d[upd]
                val[upd] = v[upd]
    return best * cell, val


def skin_maps(P, N, H, seed=1):
    """Height (m, + outwards), sRGB colour and roughness of the skin at surface points P with normals N.
    Every random feature is drawn from `seed` alone, so any subset of texels gives the same answer."""
    from scipy.spatial import cKDTree as KD
    from reef_real import mix, smooth, value_noise3
    rng = np.random.default_rng(seed)
    n = len(P)
    h = np.zeros(n)
    crease = np.zeros(n)
    pn, fwd, lat = H.palm_n, H.fwd, H.lat
    W, E, S = H.wrist, H.elbow, H.shoulder
    fa = nrm(W - E)
    Lf = np.linalg.norm(W - E)
    dors = smooth(-0.15, 0.45, N @ (-pn))
    palm = smooth(-0.15, 0.45, N @ pn)
    t_fore = ((P - E) @ fa) / Lf
    hand = smooth(-0.02, 0.01, (P - W) @ fwd)
    FF = finger_frames(H)
    names = list(FF)
    owner = np.full(n, -1)
    best = np.full(n, 1e9)
    for i, f in enumerate(names):
        for a, b, ra, rb in FF[f]:
            t, d, ax, _ = seg_param(P, a, b)
            dd = d - (ra + (rb - ra) * np.clip(t, 0, 1))
            ok = (dd < best) & (dd < 0.005) & (t > -0.15)
            best[ok] = dd[ok]
            owner[ok] = i
    nail = np.zeros(n)
    nail_t = np.zeros(n)
    tip_pad = np.zeros(n)
    joint_red = np.zeros(n)
    fold = np.zeros(n)
    for i, f in enumerate(names):
        own = owner == i
        if not own.any():
            continue
        Po = P[own]
        a, b, ra, rb = FF[f][2]
        t, d, ax, foot = seg_param(Po, a, b)
        L = np.linalg.norm(b - a)
        dv = nrm(-pn - (-pn @ ax) * ax)
        lt = np.cross(ax, dv)
        q = Po - foot
        th = np.arctan2(q @ lt, q @ dv)                      # 0 = back of the finger, +-pi = pad
        wide = 0.92 if f == "thumb" else 0.80
        m = smooth(0.36, 0.42, t) * smooth(1.10, 1.03, t) * smooth(wide + 0.12, wide - 0.06, np.abs(th))
        plate = 0.00026 * m + 0.000012 * np.cos(th * 34) * m   # plate + faint lengthwise ridges
        h[own] += plate
        h[own] -= 0.00030 * np.exp(-((t - 0.375) / 0.022) ** 2) * smooth(wide + 0.25, wide - 0.1, np.abs(th))   # cuticle
        lat_g = np.exp(-((np.abs(th) - wide - 0.03) / 0.06) ** 2) * smooth(0.36, 0.45, t) * smooth(1.06, 0.98, t)
        h[own] -= 0.00022 * lat_g                                # lateral nail folds
        nail[own] = np.maximum(nail[own], m)
        nail_t[own] = np.where(m > 0.01, t, nail_t[own])
        fold[own] = np.maximum(fold[own], lat_g + np.exp(-((t - 0.375) / 0.02) ** 2) * (np.abs(th) < wide + 0.2))
        # fingerprint on the pad
        pad = smooth(2.0, 2.5, np.abs(th)) * smooth(0.05, 0.3, t) * smooth(1.08, 0.95, t)
        sx = t * L
        arc = th * (ra + rb) / 2
        fp = fingerprint(sx, np.sign(arc) * (np.pi * (ra + rb) / 2 - np.abs(arc)), (L * 0.62, 0.0))
        h[own] += 0.000014 * fp * pad
        tip_pad[own] = np.maximum(tip_pad[own], smooth(1.6, 2.6, np.abs(th)) * smooth(0.2, 0.7, t))
        # joints: dorsal wrinkle rings, palmar flexion creases
        pts = H.fing[f]
        jl = [(1, 2, 1.0, 2), (2, 3, 0.75, 1), (0, 1, 0.5, 2)] if f != "thumb" else [(2, 3, 1.0, 2), (1, 2, 0.6, 1)]
        for j0, j1, strength, ncr in jl:
            j = pts[j1]
            axj = nrm(pts[min(4, j1 + 1)] - j)
            sj = (Po - j) @ axj
            qj = Po - j - np.outer(sj, axj)
            dvj = nrm(-pn - (-pn @ axj) * axj)
            thj = np.arctan2(qj @ np.cross(axj, dvj), qj @ dvj)
            dorsal_j = smooth(1.35, 0.5, np.abs(thj))
            palm_j = smooth(1.9, 2.5, np.abs(thj))
            env = np.exp(-(sj / 0.0050) ** 2)
            curved = sj + 0.0040 * (thj / 1.2) ** 2 * 0.5
            wr = (0.5 + 0.5 * np.cos(2 * np.pi * curved / 0.00105)) ** 5
            wr2 = (0.5 + 0.5 * np.cos(2 * np.pi * (curved * 1.7 + 0.0002 * np.sin(thj * 7)) / 0.0011)) ** 8
            h[own] -= (0.00006 * wr + 0.00003 * wr2) * strength * env * dorsal_j
            crease[own] += 0.45 * strength * wr * env * dorsal_j
            joint_red[own] += strength * np.exp(-(sj / 0.0065) ** 2) * dorsal_j
            for c in range(ncr):
                off = (c - (ncr - 1) / 2) * 0.0022
                line = np.exp(-((sj - off) / 0.00045) ** 2) * palm_j
                h[own] -= 0.00022 * line
                crease[own] += line
    # palm: main lines, fine lines, finger-base pads
    palm_reg = palm * hand * (owner < 0)
    I1, M1, R1, K1 = (H.fing[f][1] for f in FINGERS)
    T1 = H.fing["thumb"][0]
    toward_thumb = nrm((T1 - W) - ((T1 - W) @ pn) * pn - ((T1 - W) @ fwd) * fwd)
    A = W + (I1 - W) * 0.66 + toward_thumb * 0.009
    life = bezier(A, W + (T1 - W) * 0.55 + (I1 - W) * 0.25, W + fwd * 0.012 + toward_thumb * 0.004)
    head = bezier(A, W + (M1 - W) * 0.58, W + (K1 - W) * 0.52 - toward_thumb * 0.012)
    heart = bezier(W + (K1 - W) * 0.80 - toward_thumb * 0.012, W + (R1 - W) * 0.80, W + (I1 - W) * 0.84 - toward_thumb * 0.006)
    curves = [(wiggle(c, 0.0012, s_, 120), w_, dep) for c, w_, dep, s_ in
              ((life, 0.00055, 0.00035, 500), (head, 0.0005, 0.0003, 450), (heart, 0.0005, 0.0003, 450))]
    fine = []
    for k in range(14):
        a = W + fwd * rng.uniform(0.01, 0.075) + toward_thumb * rng.uniform(-0.03, 0.03)
        b = a + nrm(rng.normal(0, 1, 3) - (rng.normal(0, 1, 3) @ pn) * pn) * rng.uniform(0.006, 0.02)
        fine.append(wiggle(np.stack([a, b]), 0.001, 50 + k, 16))
    sel = palm_reg > 0.01
    if sel.any():
        Ps = P[sel]
        hs = np.zeros(len(Ps))
        cs = np.zeros(len(Ps))
        for pl, w_, dep in curves:
            line = np.exp(-(polyline_dist(Ps, pl, pn) / w_) ** 2)
            hs -= dep * line
            cs += line
        for pl in fine:
            line = np.exp(-(polyline_dist(Ps, pl, pn) / 0.00028) ** 2)
            hs -= 0.00008 * line
            cs += 0.35 * line
        h[sel] += hs * palm_reg[sel]
        crease[sel] += cs * palm_reg[sel]
    # palm dermal ridges (very fine)
    h += 0.000006 * np.sin(value_noise3(P, 90, seed + 21, 2) * 60 + (P @ lat) * 2 * np.pi / 0.0005) * palm * hand
    # back of the hand: extensor tendons, veins
    tend = np.zeros(n)
    veins = np.zeros(n)
    selh = (hand > 0.01) & (dors > 0.01) & (owner < 0)
    if selh.any():
        Ph = P[selh]
        for f in FINGERS:
            p1 = H.fing[f][1]
            base = W + fwd * 0.004 + ((p1 - W) - ((p1 - W) @ fwd) * fwd - ((p1 - W) @ pn) * pn) * 0.35
            t, _, _, _ = seg_param(Ph, base, p1 - fwd * 0.006)
            d2 = polyline_dist(Ph, np.stack([base, p1 - fwd * 0.006]), pn)
            tend[selh] += np.exp(-(d2 / 0.0022) ** 2) * smooth(0.0, 0.3, t) * smooth(1.05, 0.8, t)
    for k, (fa_, fb_) in enumerate(((I1, M1), (M1, R1), (R1, K1))):
        st = W + ((fa_ + fb_) / 2 - W) * 0.78 - pn * 0.004
        en = W + fwd * 0.002 + lat * rng.uniform(-0.012, 0.012) - pn * 0.01
        mid = (st + en) / 2 + lat * rng.uniform(-0.01, 0.01)
        pl = wiggle(bezier(st, mid, en, 24), 0.002, 70 + k, 60)
        if selh.any():
            veins[selh] = np.maximum(veins[selh], np.exp(-(polyline_dist(P[selh], pl, pn) / 0.0016) ** 2))
    back_f = nrm(-pn - (-pn @ fa) * fa)
    side_f = np.cross(fa, back_f)
    q = P - E - np.outer(t_fore * Lf, fa)
    ang = np.arctan2(q @ side_f, q @ back_f)
    fore = smooth(0.02, 0.1, t_fore) * smooth(1.02, 0.95, t_fore) * (1 - hand)
    Y = np.stack([t_fore * Lf, ang * 0.033], 1)
    for k in range(4):
        a0 = rng.uniform(-1.4, 1.4)
        aa = a0 + np.cumsum(rng.normal(0, 0.035, 40))
        ts = np.linspace(0.08, 1.0, 600)
        aa = np.interp(ts, np.linspace(0.08, 1.0, 40), aa)
        dd, _ = KD(np.stack([ts * Lf, aa * 0.033], 1)).query(Y)
        veins = np.maximum(veins, np.exp(-(dd / 0.0019) ** 2) * fore * rng.uniform(0.35, 0.7))
    h += 0.00030 * tend * dors + 0.00018 * veins
    # micro relief: pores, criss-cross lines on the back, soft lumps
    dpore, _ = worley3(P, 0.00048, seed + 3, 0.8)
    pores = smooth(0.00013, 0.00004, dpore)
    h -= 0.000016 * pores * (1 - 0.6 * palm)
    hatch = (1 - np.abs(value_noise3(P * np.array([1.0, 3.2, 1.0]), 650, seed + 4, 2))) ** 7 + \
            (1 - np.abs(value_noise3(P * np.array([3.2, 1.0, 1.0]), 650, seed + 5, 2))) ** 7
    h -= 0.000022 * hatch * (0.3 + 0.7 * dors) * (1 - tip_pad)
    h += 0.00005 * value_noise3(P, 160, seed + 6, 2)
    # ---------------- colour (sRGB): tanned castaway, not orange
    c_back = np.array([0.64, 0.45, 0.34])
    c_side = np.array([0.72, 0.53, 0.43])
    c_palm = np.array([0.79, 0.60, 0.52])
    col = mix(c_side, c_back, dors)
    col = mix(col, c_palm, palm * (0.6 + 0.4 * hand))
    up = ((P - S) @ nrm(E - S)) / np.linalg.norm(E - S)
    col = mix(col, np.array([0.78, 0.60, 0.50]), smooth(0.75, 0.45, up) * (up < 1.2) * 0.8)   # paler under the sleeve
    mel = value_noise3(P, 14, seed + 7, 3)
    col = col * (1 + 0.07 * mel[:, None])
    red = smooth(0.0, 0.6, value_noise3(P, 32, seed + 8, 3))
    col = mix(col, np.array([0.70, 0.42, 0.36]), red * 0.16)
    col = col * (1 + 0.035 * value_noise3(P, 420, seed + 9, 2)[:, None])
    col = mix(col, np.array([0.66, 0.38, 0.33]), np.clip(joint_red, 0, 1) * 0.40)
    col = mix(col, np.array([0.80, 0.52, 0.47]), tip_pad * 0.45)
    col = mix(col, np.array([0.52, 0.50, 0.55]), veins * 0.10)
    warp = np.stack([value_noise3(P, 900, seed + 30 + k, 1) for k in range(3)], 1) * 0.00018
    dfr, vfr = worley3(P + warp, 0.0026, seed + 10, 0.45)
    rfr = 0.00018 + 0.00042 * vfr
    frk = smooth(rfr, rfr * 0.45, dfr) * smooth(-0.2, 0.45, value_noise3(P, 22, seed + 11, 2)) * (0.45 + 0.55 * vfr)
    col = mix(col, np.array([0.50, 0.33, 0.24]), frk * dors * (1 - nail) * 0.38)
    dsp, vsp = worley3(P + warp * 3, 0.009, seed + 12, 0.18)
    rsp = 0.0008 + 0.0012 * vsp
    spots = smooth(rsp, rsp * 0.3, dsp)
    col = mix(col, np.array([0.55, 0.38, 0.29]), spots * dors * 0.18)
    col = col * (1 - 0.05 * pores[:, None] * (1 - palm[:, None]))
    grime = smooth(0.0, 0.7, value_noise3(P, 25, seed + 14, 3))
    col = mix(col, np.array([0.45, 0.35, 0.27]), np.clip(crease, 0, 1) * 0.22)
    col = mix(col, np.array([0.52, 0.43, 0.35]), grime * palm * hand * 0.22)
    col = mix(col, np.array([0.42, 0.32, 0.24]), np.clip(fold, 0, 1) * 0.25)
    # healed scratches and a small scab on the forearm
    for k in range(4):
        a0, t0 = rng.uniform(-0.8, 0.8), rng.uniform(0.25, 0.85)
        L = rng.uniform(0.012, 0.035)
        ts = np.linspace(t0 * Lf, t0 * Lf + L, 40)
        aa = (a0 + np.linspace(0, rng.normal(0, 0.4), 40)) * 0.033
        dd, _ = KD(np.stack([ts, aa], 1)).query(Y)
        sc = np.exp(-(dd / 0.00028) ** 2) * fore
        col = mix(col, np.array([0.68, 0.40, 0.34]), sc * 0.45)
        h -= 0.00002 * sc
    # nails: pink bed, small pale lunula, short off-white free edge with dirt under it
    nc = np.array([0.78, 0.58, 0.54])
    nc = mix(nc, np.array([0.86, 0.74, 0.70]), smooth(0.47, 0.40, nail_t) * 0.7)
    nc = mix(nc, np.array([0.82, 0.76, 0.66]), smooth(0.975, 1.0, nail_t))
    nc = mix(nc, np.array([0.33, 0.26, 0.20]), np.exp(-((nail_t - 0.97) / 0.007) ** 2) * 0.55)
    col = mix(col, nc, nail)
    rough = 0.56 + 0.05 * value_noise3(P, 60, seed + 15, 2) + 0.05 * palm * hand + 0.06 * dors * hand
    rough = rough + 0.10 * np.clip(crease, 0, 1) + 0.04 * pores + 0.05 * np.clip(joint_red, 0, 1)
    rough = rough * (1 - nail) + 0.34 * nail
    return h, skin_tone(col), np.clip(rough, 0.25, 0.92)


# Tone measured in game (T68, PC thread): the skin read dark brown under the island light; MI_FPArms needed a
# linear tint of (1.22, 1.13, 1.07). It is baked into the albedo here so the material Tint stays 1.
SKIN_TINT = np.array([1.22, 1.13, 1.07])


def skin_tone(col_srgb):
    c = np.clip(col_srgb, 0, 1)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4) * SKIN_TINT
    lin = np.clip(lin, 0, 1)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)


def _geo_material(name, what, lo, scale):
    """Emission = (Position - lo) * scale  or  Normal * 0.5 + 0.5, for float bakes of the high surface."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    g = nt.nodes.new("ShaderNodeNewGeometry")
    vm = nt.nodes.new("ShaderNodeVectorMath")
    vm.operation = "MULTIPLY_ADD"
    if what == "pos":
        nt.links.new(g.outputs["Position"], vm.inputs[0])
        vm.inputs[1].default_value = (scale, scale, scale)
        vm.inputs[2].default_value = tuple(-np.asarray(lo) * scale)
    else:
        nt.links.new(g.outputs["Normal"], vm.inputs[0])
        vm.inputs[1].default_value = (0.5, 0.5, 0.5)
        vm.inputs[2].default_value = (0.5, 0.5, 0.5)
    e = nt.nodes.new("ShaderNodeEmission")
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(vm.outputs[0], e.inputs["Color"])
    nt.links.new(e.outputs[0], o.inputs[0])
    return m


def _float_image(name, size):
    img = bpy.data.images.new(name, size, size, alpha=False, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    return img


def bake_skin(low, high, H, size, chunk=600000, ext=0.003, dist=0.008):
    """Skin textures of the arm evaluated per texel: the high (smooth) surface is baked into position and
    normal maps, then colour, roughness and the micro height are computed at every texel's true 3D point,
    so pores, wrinkles and nails are as sharp as the texture allows. AO comes from the distance field."""
    from ue_export import _new_image, _pixels, fill_empty
    from reef_real import set_scalar
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 1
    sc.render.bake.margin = 0
    # per-vertex AO on the high surface (cheap, smooth), baked like a colour
    Vh = np.array([v.co for v in high.data.vertices])
    Nh = np.array([v.normal for v in high.data.vertices])
    set_scalar(high, sdf_ao(Vh, Nh, H), "AO")
    lo3, hi3 = Vh.min(0) - 0.01, Vh.max(0) + 0.01
    scale = 1.0 / float((hi3 - lo3).max())
    tm = bpy.data.materials.new("skin_target")
    tm.use_nodes = True
    tn = tm.node_tree.nodes.new("ShaderNodeTexImage")
    tm.node_tree.nodes.active = tn
    low.data.materials.clear()
    low.data.materials.append(tm)

    def run(img, kind, mat=None, **kw):
        tn.image = img
        if mat is not None:
            high.data.materials.clear()
            high.data.materials.append(mat)
        bpy.ops.object.select_all(action="DESELECT")
        high.select_set(True)
        low.select_set(True)
        bpy.context.view_layer.objects.active = low
        bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=ext, max_ray_distance=dist,
                            margin=0, use_clear=True, **kw)

    pos = _float_image("skin_pos", size)
    run(pos, "EMIT", _geo_material("g_pos", "pos", lo3, scale))
    nor = _float_image("skin_nor", size)
    run(nor, "EMIT", _geo_material("g_nor", "nor", lo3, scale))
    ao = _float_image("skin_ao", size)
    run(ao, "EMIT", emit_material("hi_ao", "AO", False))
    tsn = _float_image("skin_tsn", size)
    run(tsn, "NORMAL", None, normal_space="TANGENT", normal_r="POS_X", normal_g="POS_Y", normal_b="POS_Z")
    # coverage
    cover = _float_image("skin_cover", size)
    em = bpy.data.materials.new("cover_m")
    em.use_nodes = True
    em.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1, 1, 1, 1)
    em.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 1.0
    ct = em.node_tree.nodes.new("ShaderNodeTexImage")
    ct.image = cover
    em.node_tree.nodes.active = ct
    low.data.materials.clear()
    low.data.materials.append(em)
    bpy.ops.object.select_all(action="DESELECT")
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    bpy.ops.object.bake(type="EMIT", use_selected_to_active=False, margin=0, use_clear=True)
    mask = _pixels(cover)[..., 0] > 0.5
    Pimg = _pixels(pos)[..., :3] / scale + lo3
    Nimg = _pixels(nor)[..., :3] * 2 - 1
    valid = mask & (np.abs(Nimg).sum(-1) > 0.5)
    print("SKIN texels", int(valid.sum()), "covered", int(mask.sum()), "of", size * size)
    ii = np.flatnonzero(valid.ravel())
    Pf = Pimg.reshape(-1, 3)[ii]
    Nf = nrm(Nimg.reshape(-1, 3)[ii])
    hgt = np.zeros(size * size, np.float32)
    col = np.zeros((size * size, 3), np.float32)
    rou = np.zeros(size * size, np.float32)
    for c0 in range(0, len(ii), chunk):
        sl = slice(c0, c0 + chunk)
        hh, cc, rr = skin_maps(Pf[sl], Nf[sl], H)
        hgt[ii[sl]] = hh
        col[ii[sl]] = cc
        rou[ii[sl]] = rr
        print("  skin chunk", c0 // chunk + 1, "/", (len(ii) + chunk - 1) // chunk, flush=True)
    hgt = hgt.reshape(size, size)
    # height -> tangent-space detail normal (metric slopes from the position map)
    def dd(img, axis):
        f = np.roll(img, -1, axis)
        b = np.roll(img, 1, axis)
        vf = np.roll(valid, -1, axis)
        vb = np.roll(valid, 1, axis)
        both = vf & vb
        out = np.where(both[..., None] if img.ndim == 3 else both, (f - b) / 2, 0)
        one_f = vf & ~vb
        one_b = vb & ~vf
        c = img
        out = np.where(one_f[..., None] if img.ndim == 3 else one_f, f - c, out)
        out = np.where(one_b[..., None] if img.ndim == 3 else one_b, c - b, out)
        return out
    du_m = np.linalg.norm(dd(Pimg, 1), axis=-1)
    dv_m = np.linalg.norm(dd(Pimg, 0), axis=-1)
    med = np.median(du_m[valid])
    du_m = np.where(du_m > med * 0.05, du_m, med)
    dv_m = np.where(dv_m > med * 0.05, dv_m, med)
    gx = dd(hgt, 1) / du_m
    gy = dd(hgt, 0) / dv_m
    gx = np.clip(gx, -1.5, 1.5)
    gy = np.clip(gy, -1.5, 1.5)
    nb = _pixels(tsn)[..., :3] * 2 - 1
    nx = nb[..., 0] - gx
    ny = nb[..., 1] - gy
    nz = nb[..., 2]
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-9
    nmap = np.stack([nx / ln * 0.5 + 0.5, 1.0 - (ny / ln * 0.5 + 0.5), nz / ln * 0.5 + 0.5, np.ones_like(nx)], -1)   # DirectX
    aoi = _pixels(ao)[..., 0]
    orm = np.stack([np.where(valid, aoi, 1.0), rou.reshape(size, size), np.zeros_like(aoi), np.ones_like(aoi)], -1)
    bc = np.concatenate([col.reshape(size, size, 3), np.ones((size, size, 1), np.float32)], -1)   # byte sRGB image: raw values
    imgs = {}
    for k, px, nc in (("bc", bc, False), ("n", nmap, True), ("orm", orm, True)):
        im = _new_image(f"T_FPArms_{k.upper()}", size, noncolor=nc)
        im.pixels.foreach_set(fill_empty(px.astype(np.float32), valid.astype(np.float32)).ravel())
        imgs[k] = im
    low.data.materials.clear()
    return imgs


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


def bake_selected(pairs, name, size, ext=0.0025, dist=0.006, ao_bake=True):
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
    if ao_bake:
        sc.world = sc.world or bpy.data.worlds.new("bake_world")
        sc.world.light_settings.distance = 0.03
        run(ao, "AO", samples=48)
    else:
        ao.pixels.foreach_set(np.ones(size * size * 4, np.float32))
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
    orm[:, 0] = np.array(ao.pixels[:], np.float32).reshape(-1, 4)[:, 0] * (0.6 if ao_bake else 0.0) + (0.4 if ao_bake else 1.0)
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
    hc = (H.wrist + H.fing["middle"][4]) / 2
    kn = H.fing["middle"][1]
    views = ((hc, -H.palm_n, 0.30), (hc, H.palm_n, 0.30), (kn, nrm(-H.palm_n - H.lat * 0.9 + H.fwd * 0.6), 0.20),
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
    # T68: the high stays smooth; pores, wrinkles, nails and colour are evaluated per texel (bake_skin)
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
    """parts: (V, faces, loops, part); faces of part 0 (skin) use slot 0, gear uses slot 1."""
    V = np.concatenate([p[0] for p in parts])
    F, L, base, slot = [], [], 0, []
    for p in parts:
        F += [[i + base for i in f] for f in p[1]]
        L += p[2]
        slot += [0 if p[3][f[0]] == 0 else 1 for f in p[1]]
        base += len(p[0])
    me = bpy.data.meshes.new(name)
    me.from_pydata(V.tolist(), [], F)
    uvl = me.uv_layers.new(name="UVMap")
    flat = [uv for l in L for uv in l]
    uvl.data.foreach_set("uv", np.array(flat, np.float32).ravel())
    for pg in me.polygons:
        pg.use_smooth = True
    me["slots"] = slot          # material indices; set again once the slots exist (see main)
    me.update()
    return me, V


def tag_part(o, k):
    from reef_real import set_scalar  # noqa: F401
    a = o.data.attributes.new("part", "INT", "POINT")
    a.data.foreach_set("value", np.full(len(o.data.vertices), k, np.int32))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="SourceArt/Models")
    ap.add_argument("--tex", type=int, default=4096, help="skin texture size (T68: 4K)")
    ap.add_argument("--gear-tex", type=int, default=2048, help="sleeve/bracelet/bandage texture size")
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
    from reef_real import vcol_material
    from ue_export import _save_png, final_material
    lod0.hide_render = True
    hi, lo = build_right(H, a.vox, a.tex)
    tag_part(lo, 0)
    lo.data.materials.append(vcol_material("skin"))
    arm_uv(lo, H)
    gear, highs = [], []
    for k, fn in ((1, build_sleeve), (2, build_bracelet), (3, build_bandage)):
        acc = Acc()
        fn(acc, H)
        g = acc.build(f"gear{k}", [vcol_material(f"g{k}")])
        tag_part(g, k)
        gear.append(g)
        gh = g.copy()
        gh.data = g.data.copy()
        bpy.context.scene.collection.objects.link(gh)
        gh.hide_render = True
        highs.append(gh)
    bpy.ops.object.select_all(action="DESELECT")
    for g in gear:
        g.select_set(True)
    bpy.context.view_layer.objects.active = gear[0]
    bpy.ops.object.join()
    gobj = gear[0]
    uv_pack(gobj, 66, 0.004)
    # bake copies (the originals are joined below and keep their material names for the part codes)
    lo_b = lo.copy()
    lo_b.data = lo.data.copy()
    g_b = gobj.copy()
    g_b.data = gobj.data.copy()
    for o in (lo_b, g_b):
        bpy.context.scene.collection.objects.link(o)
    imgs = bake_skin(lo_b, hi, H, a.tex)
    gimgs = bake_selected([(g_b, highs)], "FPArmsGear", a.gear_tex, ao_bake=False)
    for o in (lo_b, g_b, hi, *highs):
        o.hide_render = True
    bpy.ops.object.select_all(action="DESELECT")
    gobj.select_set(True)
    lo.select_set(True)
    bpy.context.view_layer.objects.active = lo
    bpy.ops.object.join()
    V, faces, loops, part = obj_arrays(lo)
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
    # slot 0 skin (MI_FPArms), slot 1 sleeve / bracelet / bandage (MI_FPArmsGear)
    mg = final_material(lod0, "FPArmsGear", gimgs)
    final_material(lod0, "FPArms", imgs)
    lod0.data.materials.append(mg)
    lod0.data.polygons.foreach_set("material_index", np.array(lod0.data["slots"], np.int32))
    lod0.data.update()
    print("SLOTS", np.bincount(np.array(lod0.data["slots"])))
    lod0.hide_render = False
    out_dir = os.path.join(a.out, "Characters", "FPArms")
    os.makedirs(out_dir, exist_ok=True)
    for k, suffix in (("bc", "BC"), ("n", "N"), ("orm", "ORM")):
        _save_png(imgs[k], os.path.join(out_dir, f"T_FPArms_{suffix}.png"))
        _save_png(gimgs[k], os.path.join(out_dir, f"T_FPArmsGear_{suffix}.png"))
    print("FINAL", len(Vw), "verts", sum(len(p.vertices) - 2 for p in me.polygons), "tris", len(groups), "bones")
    export_skeletal(arm, lod0, os.path.join(out_dir, "SK_FPArms.fbx"))
    check_skeleton(os.path.join(out_dir, "SK_FPArms.fbx"), J)
    posed_preview(arm, lod0, a.preview, H)



def arm_uv_regions(C, H):
    """UV chart of every face centre C: the arm in a back and a front half (the part under the sleeve in two
    small halves of its own), the hand in a back and a palm sheet, every finger in a back and a front strip.
    Seams run along the sides of the arm and fingers, where the first-person view rarely looks."""
    W, E, S = H.wrist, H.elbow, H.shoulder
    fa, ua = nrm(W - E), nrm(E - S)
    back = -H.palm_n
    reg = np.zeros(len(C), np.int32)
    on_hand = (C - W) @ H.fwd > -0.012
    # arm halves
    t_up = (C - S) @ ua / np.linalg.norm(E - S)
    lower = (C - E) @ fa >= 0
    bf = nrm(back - (back @ fa) * fa)
    bu = nrm(back - (back @ ua) * ua)
    axis_pt = np.where(lower[:, None], E + np.outer((C - E) @ fa, fa), S + np.outer((C - S) @ ua, ua))
    bdir = np.where(lower[:, None], bf, bu)
    dors = ((C - axis_pt) * bdir).sum(1) > 0
    reg[:] = np.where(dors, 0, 1)
    hidden = (~lower) & (t_up < 0.42)
    reg[hidden] = np.where(dors[hidden], 4, 5)
    # hand sheets
    reg[on_hand] = np.where(((C[on_hand] - W) @ H.palm_n) > 0, 3, 2)
    # finger strips (ownership by distance to the finger's bones, beyond its knuckle)
    FF = finger_frames(H)
    best = np.full(len(C), 1e9)
    for i, f in enumerate(FF):
        segs = FF[f] if f != "thumb" else FF[f][1:]
        dv0 = back if f != "thumb" else nrm(back * 0.45 - H.lat)
        for k, (a, b, ra, rb) in enumerate(segs):
            t, d, ax, foot = seg_param(C, a, b)
            dd = d - (ra + (rb - ra) * np.clip(t, 0, 1))
            lo_t = -0.05 if k == 0 else -0.3
            ok = on_hand & (dd < 0.004) & (t > lo_t) & (dd < best)
            if not ok.any():
                continue
            dv = nrm(dv0 - (dv0 @ ax) * ax)
            front = ((C[ok] - foot[ok]) @ dv) < 0
            best[ok] = dd[ok]
            reg[ok] = 10 + 2 * i + front.astype(np.int32)
    return reg


def arm_uv(o, H, margin=0.003, hidden_scale=0.25):
    """Seams from arm_uv_regions, angle-based unwrap, equal texel density (the skin under the sleeve gets a
    quarter), tight packing with rotation."""
    import bmesh
    me = o.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name="UVMap")
    C = np.array([p.center for p in me.polygons])
    reg = arm_uv_regions(C, H)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    for e in bm.edges:
        fs = e.link_faces
        e.seam = bool(len(fs) == 2 and reg[fs[0].index] != reg[fs[1].index])
    bm.to_mesh(me)
    bm.free()
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.0)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")
    uv = np.zeros(len(me.loops) * 2, np.float32)
    me.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    li = np.zeros(len(me.loops), np.int32)
    for p in me.polygons:
        li[p.loop_start:p.loop_start + p.loop_total] = reg[p.index]
    for r in (4, 5):
        m = li == r
        if m.any():
            c = uv[m].mean(0)
            uv[m] = c + (uv[m] - c) * hidden_scale
    me.uv_layers.active.data.foreach_set("uv", uv.ravel())
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="ANY", shape_method="CONCAVE", margin_method="FRACTION", margin=margin)
    bpy.ops.object.mode_set(mode="OBJECT")
    uv = np.zeros(len(me.loops) * 2, np.float32)
    me.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    area = 0.0
    for p in me.polygons:
        q = uv[p.loop_start:p.loop_start + p.loop_total]
        area += 0.5 * abs(np.dot(q[:, 0], np.roll(q[:, 1], 1)) - np.dot(q[:, 1], np.roll(q[:, 0], 1)))
    print("UV", o.name, "charts", len(np.unique(reg)), "cover", round(area * 100, 1), "% of the atlas")
    return reg

def uv_pack(o, angle, margin):
    """Smart-project, then pack the islands tightly with rotation (smart_project alone wastes half the atlas)."""
    from reef_real import smart_uv
    smart_uv(o, angle, margin)
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, margin=margin)
    bpy.ops.object.mode_set(mode="OBJECT")
    uv = np.zeros(len(o.data.loops) * 2, np.float32)
    o.data.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    area = 0.0
    for p in o.data.polygons:
        q = uv[p.loop_start:p.loop_start + p.loop_total]
        area += 0.5 * abs(np.dot(q[:, 0], np.roll(q[:, 1], 1)) - np.dot(q[:, 1], np.roll(q[:, 0], 1)))
    print("UV", o.name, "islands cover", round(area * 100, 1), "% of the atlas")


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
