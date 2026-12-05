"""Salt Horizon — great hammerhead shark (Sphyrna mokarran) for UE5 (T69).

    python tools/blender/ue/shark_real.py [--out SourceArt/Models] [--tex 4096] [--stage shape|full]

Reference: Serhii's photo (great hammerhead over sand: dark grey back, white belly, very tall sickle-shaped
first dorsal fin, wide straight-fronted hammer with the eyes at its tips, sickle pelvic fins).

Shape: a signed-distance model in metres, nose (front edge of the hammer) at +X, back up +Z, total length TL.
- body: lofted elliptical sections from measured proportions (% of TL), tail axis rising into the caudal fin;
- cephalofoil: a thin hydrofoil wing with a nearly straight front edge, a shallow median notch, rounded tips with
  the eye bulges, swept-back rear edges;
- fins: planforms (falcate first dorsal, pectorals and pelvics, small second dorsal with a long free rear tip,
  notched anal fin, heterocercal caudal with a terminal lobe and subterminal notch), thick at the root, thin at
  the trailing edge, blended into the body with smooth unions;
- mouth: a crescent slot under the head (opens with the jaw bone), gill slits, nostril grooves.
Polygonised with marching cubes (scikit-image), remeshed to a clean low mesh; colour, roughness and the micro
height are computed per texel from baked position and normal maps (see arms_real.bake_skin).
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from scipy.interpolate import PchipInterpolator  # noqa: E402

TL = 3.6                       # total length (m): a big adult female
X0 = TL / 2                    # nose at +X0, tail tip at -X0


def nrm(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def S(x):
    """Body station (0 = nose, 1 = tail tip) of world x."""
    return (X0 - x) / TL


def X(s):
    return X0 - np.asarray(s) * TL


# ---------------------------------------------------------------- body profiles (fractions of TL)

PROF_S = [0.055, 0.075, 0.10, 0.14, 0.20, 0.27, 0.34, 0.42, 0.50, 0.58, 0.65, 0.71, 0.745, 0.77]
TOP = [0.012, 0.022, 0.033, 0.049, 0.064, 0.073, 0.072, 0.063, 0.050, 0.036, 0.025, 0.016, 0.0125, 0.010]
BOT = [0.012, 0.020, 0.031, 0.048, 0.063, 0.070, 0.068, 0.060, 0.047, 0.032, 0.021, 0.014, 0.011, 0.009]
WID = [0.020, 0.030, 0.037, 0.046, 0.053, 0.056, 0.054, 0.048, 0.039, 0.029, 0.020, 0.0135, 0.011, 0.010]
# the body axis: level along the trunk, rising slightly toward the tail (heterocercal tail)
AXZ_S = [0.0, 0.10, 0.40, 0.62, 0.72, 0.80]
AXZ = [0.004, 0.0, 0.0, 0.002, 0.006, 0.012]
_top = PchipInterpolator(PROF_S, np.array(TOP) * TL, extrapolate=True)
_bot = PchipInterpolator(PROF_S, np.array(BOT) * TL, extrapolate=True)
_wid = PchipInterpolator(PROF_S, np.array(WID) * TL, extrapolate=True)
_axz = PchipInterpolator(AXZ_S, np.array(AXZ) * TL, extrapolate=True)


def body_radii(s):
    sc = np.clip(s, PROF_S[0], PROF_S[-1])
    return _wid(sc), _top(sc), _bot(sc), _axz(np.clip(s, 0, 0.8))


def body_sdf(p):
    s = S(p[:, 0])
    w, t, b, zc = body_radii(s)
    y = p[:, 1]
    z = p[:, 2] - zc
    h = np.where(z > 0, t, b)
    # slightly flattened belly and a rounder back: superellipse exponent
    nexp = np.where(z > 0, 2.15, 2.4)
    e = (np.abs(y / w) ** nexp + np.abs(z / h) ** nexp) ** (1 / nexp)
    # caps at the snout and at the end of the peduncle (the caudal fin continues it)
    over = np.where(s < PROF_S[0], (PROF_S[0] - s) * TL, np.where(s > PROF_S[-1], (s - PROF_S[-1]) * TL, 0.0))
    rmin = np.minimum(np.minimum(w, h), 1.0)
    e = np.sqrt(e ** 2 + (over / np.maximum(rmin, 0.02)) ** 2)
    return (e - 1.0) * rmin


# ---------------------------------------------------------------- cephalofoil (hammer)

HAMMER = dict(span=0.255,           # tip to tip, fraction of TL
              chord_mid=0.075,      # front to back at the midline
              chord_tip=0.052,
              thick_mid=0.026,      # top to bottom at the midline (fraction of TL)
              thick_tip=0.015,
              notch=0.004,          # median indentation of the front edge
              sweep=0.012,          # the tips sit slightly behind the midline front edge
              z=0.006)              # height of the hammer's mid-plane above the body axis


def hammer_frame(y):
    """Front-edge station, chord and thickness of the hammer at span position y (m)."""
    H = HAMMER
    half = H["span"] * TL / 2
    u = np.clip(np.abs(y) / half, 0, 1.2)
    front = H["sweep"] * TL * u ** 2 + H["notch"] * TL * np.exp(-(y / (0.03 * TL)) ** 2)
    chord = (H["chord_mid"] + (H["chord_tip"] - H["chord_mid"]) * u ** 1.3) * TL
    thick = (H["thick_mid"] + (H["thick_tip"] - H["thick_mid"]) * u ** 1.1) * TL
    return u, front, chord, thick


def hammer_sdf(p):
    """Thin hydrofoil wing: plan-form distance combined with a thickness envelope."""
    H = HAMMER
    half = H["span"] * TL / 2
    y = p[:, 1]
    u, front, chord, thick = hammer_frame(y)
    sx = (X0 - p[:, 0]) - front                    # distance behind the local front edge
    # rounded tips: the planform ends in a semicircle of the local chord
    tip_r = chord / 2
    yc = np.clip(np.abs(y), 0, half - tip_r)
    dy = np.abs(y) - yc
    cx = np.clip(sx, tip_r * 0, chord)
    in_x = np.clip(sx, 0, chord)
    # 2D distance to the planform (a rectangle in (sx, |y|) with a round end)
    qx = sx - chord / 2
    dplan = np.where(np.abs(y) <= half - tip_r,
                     np.maximum(np.abs(qx) - chord / 2, np.abs(y) - (half - tip_r) - tip_r),
                     np.sqrt(qx ** 2 + dy ** 2) - tip_r)
    # airfoil thickness: full at 30 % chord, round leading edge, thin trailing edge
    f = np.clip(in_x / chord, 0, 1)
    prof = np.where(f < 0.3, np.sqrt(np.clip(f / 0.3, 0, 1)) * 0.92 + 0.08, 1.0 - 0.78 * (np.clip(f - 0.3, 0, None) / 0.7) ** 1.4)
    tip_fall = np.where(np.abs(y) > half - tip_r, np.sqrt(np.clip(1 - (dy / tip_r) ** 2, 0, 1)) * 0.5 + 0.5, 1.0)
    ht = thick / 2 * prof * tip_fall
    zc = _axz(0.03) + H["z"] * TL - 0.12 * (thick / 2) * (1 - f)   # slight droop at the front
    dz = np.abs(p[:, 2] - zc) - ht
    out = np.sqrt(np.maximum(dplan, 0) ** 2 + np.maximum(dz, 0) ** 2) + np.minimum(np.maximum(dplan, dz), 0)
    return out


def eye_centres():
    H = HAMMER
    half = H["span"] * TL / 2
    u, front, chord, thick = hammer_frame(np.array([half]))
    x = X0 - front[0] - chord[0] * 0.42
    z = _axz(0.03) + H["z"] * TL + 0.05 * thick[0]
    return [np.array([x, s * (half - 0.004), z]) for s in (1, -1)], 0.024


# ---------------------------------------------------------------- fins


def spline_outline(pts, n=160):
    """Closed smooth outline through control points (centripetal Catmull-Rom), (n, 2)."""
    P = np.asarray(pts, float)
    m = len(P)
    out = []
    for i in range(m):
        p0, p1, p2, p3 = P[(i - 1) % m], P[i], P[(i + 1) % m], P[(i + 2) % m]
        k = max(2, n // m)
        for t in np.linspace(0, 1, k, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    return np.array(out)


def poly_sdf2(q, poly):
    """Signed distance from 2D points q (N,2) to a closed polygon (negative inside)."""
    d = np.full(len(q), 1e9)
    sgn = np.ones(len(q))
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        e = b - a
        w = q - a
        t = np.clip((w @ e) / (e @ e), 0, 1)
        dd = np.linalg.norm(w - t[:, None] * e, axis=1)
        d = np.minimum(d, dd)
        c1 = q[:, 1] >= a[1]
        c2 = q[:, 1] < b[1]
        c3 = e[0] * w[:, 1] > e[1] * w[:, 0]
        flip = (c1 & c2 & c3) | (~c1 & ~c2 & ~c3)
        sgn = np.where(flip, -sgn, sgn)
    return sgn * d


class Fin:
    """A fin: planform outline in its own plane (u back along the body, v away from the body), thickness that
    falls from the root to the tip and toward the edges. origin/U/V in world space (metres)."""

    def __init__(self, name, origin, U, V, outline, t_root, t_tip=0.004, soft=0.05, mirror=False):
        self.name = name
        self.o = np.asarray(origin, float)
        self.U = nrm(np.asarray(U, float))
        V = np.asarray(V, float)
        self.V = nrm(V - (V @ self.U) * self.U)
        self.W = np.cross(self.U, self.V)
        self.poly = spline_outline(np.asarray(outline) * TL)
        self.span = float(self.poly[:, 1].max())
        self.t_root, self.t_tip, self.soft = t_root, t_tip, soft
        lo = self.o + 0.0
        corners = [self.o + self.U * u + self.V * v for u, v in self.poly]
        C = np.array(corners)
        self.lo = C.min(0) - 0.08
        self.hi = C.max(0) + 0.08

    def local(self, p):
        q = p - self.o
        return q @ self.U, q @ self.V, q @ self.W

    def sdf(self, p):
        out = np.full(len(p), 0.5)
        near = np.all((p > self.lo) & (p < self.hi), axis=1)
        if not near.any():
            return out
        u, v, w = self.local(p[near])
        dplan = poly_sdf2(np.stack([u, v], 1), self.poly)
        inside = np.clip(-dplan, 0, None)
        vv = np.clip(v / self.span, 0, 1)
        t = self.t_tip + (self.t_root - self.t_tip) * (1 - vv) ** 1.3
        t = t * np.clip(inside / self.soft, 0, 1) ** 0.55 + 0.005
        dz = np.abs(w) - t / 2
        out[near] = np.sqrt(np.maximum(dplan, 0) ** 2 + np.maximum(dz, 0) ** 2) + np.minimum(np.maximum(dplan, dz), 0)
        return out


def body_surface_z(s, side):
    w, t, b, zc = body_radii(np.array([s]))
    return float(zc[0] + (t[0] if side > 0 else -b[0]))


def make_fins():
    F = []
    up = np.array([0, 0, 1.0])
    back = np.array([-1.0, 0, 0])
    # first dorsal: very tall, sickle-shaped, origin over the pectoral insertion
    s0 = 0.265
    F.append(Fin("dorsal1", [X(s0), 0, body_surface_z(s0, 1) - 0.035], back, up,
                 [(0.000, -0.012), (0.010, 0.040), (0.035, 0.105), (0.070, 0.158), (0.092, 0.178), (0.098, 0.172),
                  (0.088, 0.120), (0.090, 0.070), (0.102, 0.030), (0.118, 0.012), (0.110, 0.006), (0.090, -0.012)],
                 t_root=0.060, t_tip=0.006, soft=0.06))
    # second dorsal: small, long free rear tip
    s0 = 0.585
    F.append(Fin("dorsal2", [X(s0), 0, body_surface_z(s0, 1) - 0.012], back, up,
                 [(0.000, -0.005), (0.010, 0.022), (0.026, 0.044), (0.034, 0.048), (0.036, 0.040), (0.040, 0.020),
                  (0.060, 0.010), (0.088, 0.004), (0.084, 0.001), (0.040, -0.005)],
                 t_root=0.028, t_tip=0.004, soft=0.03))
    # anal fin: under the second dorsal, deeply notched trailing edge
    s0 = 0.565
    F.append(Fin("anal", [X(s0), 0, body_surface_z(s0, -1) + 0.012], back, -up,
                 [(0.000, -0.005), (0.012, 0.026), (0.030, 0.054), (0.040, 0.060), (0.044, 0.052), (0.040, 0.030),
                  (0.050, 0.014), (0.074, 0.006), (0.078, 0.002), (0.045, -0.005)],
                 t_root=0.028, t_tip=0.004, soft=0.03))
    # caudal: heterocercal, long upper lobe with a terminal lobe and subterminal notch
    s0 = 0.735
    w, t, b, zc = body_radii(np.array([s0]))
    ang = math.radians(4)
    F.append(Fin("caudal", [X(s0), 0, float(zc[0])], [-math.cos(ang), 0, math.sin(ang)], up,
                 [(0.000, 0.010), (0.060, 0.040), (0.140, 0.082), (0.215, 0.112), (0.262, 0.128), (0.272, 0.124),
                  (0.270, 0.112), (0.256, 0.104), (0.244, 0.098), (0.238, 0.090), (0.222, 0.080), (0.180, 0.052),
                  (0.140, 0.024), (0.122, 0.004), (0.128, -0.022), (0.140, -0.062), (0.142, -0.080), (0.132, -0.082),
                  (0.100, -0.058), (0.060, -0.032), (0.020, -0.012), (0.000, -0.008)],
                 t_root=0.070, t_tip=0.006, soft=0.07))
    for side in (1, -1):
        y = np.array([0, side, 0])
        # pectoral: falcate, swept back and angled down ~25 deg
        s0 = 0.215
        wv, tv, bv, zv = (float(a[0]) for a in body_radii(np.array([s0])))
        o = np.array([X(s0), side * wv * 0.70, zv - bv * 0.55])
        V = y * math.cos(math.radians(24)) - up * math.sin(math.radians(24))
        F.append(Fin(f"pect_{'l' if side < 0 else 'r'}", o, back + 0.08 * up, V,
                     [(0.000, -0.010), (0.006, 0.030), (0.030, 0.085), (0.062, 0.128), (0.084, 0.142), (0.088, 0.134),
                      (0.072, 0.090), (0.070, 0.050), (0.078, 0.020), (0.088, 0.008), (0.078, 0.002), (0.060, -0.010)],
                     t_root=0.050, t_tip=0.005, soft=0.05))
        # pelvic: large, sickle-shaped (a great hammerhead trait), angled down ~40 deg
        s0 = 0.485
        wv, tv, bv, zv = (float(a[0]) for a in body_radii(np.array([s0])))
        o = np.array([X(s0), side * wv * 0.45, zv - bv * 0.80])
        V = y * math.cos(math.radians(40)) - up * math.sin(math.radians(40))
        F.append(Fin(f"pelv_{'l' if side < 0 else 'r'}", o, back, V,
                     [(0.000, -0.006), (0.006, 0.020), (0.022, 0.052), (0.040, 0.072), (0.048, 0.074), (0.050, 0.066),
                      (0.044, 0.040), (0.050, 0.018), (0.064, 0.008), (0.058, 0.002), (0.040, -0.006)],
                     t_root=0.034, t_tip=0.004, soft=0.035))
    return F


FINS = None


def fins():
    global FINS
    if FINS is None:
        FINS = make_fins()
    return FINS


# ---------------------------------------------------------------- mouth, gills


MOUTH = dict(s=0.098, half=0.040, depth=0.010, gap=0.0035)     # fractions of TL


def mouth_sdf(p):
    """Crescent slot under the head: the lips meet at rest; the jaw bone opens it."""
    M = MOUTH
    y = p[:, 1]
    yy = np.clip(np.abs(y) / (M["half"] * TL), 0, 1.5)
    s_line = M["s"] - 0.022 * (1 - yy ** 2)                    # crescent: the middle is further forward
    x_line = X(s_line)
    w, t, b, zc = body_radii(S(p[:, 0]))
    z_line = zc - b * 0.82 + 0.01 * yy
    dx = p[:, 0] - x_line
    dz = p[:, 2] - z_line
    # a thin wedge going up-back into the head
    a = math.radians(30)
    along = -dx * math.cos(a) + dz * math.sin(a)
    across = dx * math.sin(a) + dz * math.cos(a)
    d_across = np.abs(across) - M["gap"] * TL * (1 - np.clip(along / (M["depth"] * TL * 6), 0, 1))
    d_along = np.maximum(-along, along - M["depth"] * TL * 6)
    d_side = np.abs(y) - M["half"] * TL
    return np.maximum(np.maximum(d_across, d_along), d_side)


def gill_sdf(p):
    """Five gill slits per side (shallow grooves), the last one over the pectoral origin."""
    out = np.full(len(p), 1.0)
    for k in range(5):
        s0 = 0.150 + k * 0.0135
        x0 = X(s0)
        w, t, b, zc = body_radii(np.array([s0]))
        h = (0.050 + 0.004 * k) * TL / 2
        zc0 = float(zc[0]) - 0.15 * float(b[0])
        for side in (1, -1):
            c = np.array([x0, side * float(w[0]), zc0])
            q = p - c
            d = np.sqrt((q[:, 0] / 0.006) ** 2 + (q[:, 1] / 0.018) ** 2 + (q[:, 2] / h) ** 2) - 1.0
            out = np.minimum(out, d * 0.006)
    return out


def shark_sdf(p, detail=True):
    d = body_sdf(p)
    d = smin(d, hammer_sdf(p), 0.05)
    for f in fins():
        k = 0.06 if f.name in ("dorsal1", "caudal") else 0.045 if f.name.startswith("pect") else 0.03
        d = smin(d, f.sdf(p), k)
    eyes, er = eye_centres()
    for c in eyes:
        d = smin(d, np.linalg.norm(p - c, axis=1) - er, 0.012)
    if detail:
        d = smax(d, -mouth_sdf(p), 0.004)
        d = smax(d, -gill_sdf(p), 0.003)
    return d


# ---------------------------------------------------------------- polygonise + preview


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
                if abs(fn(c[None])[0]) > half_diag * 1.4 + 0.02:
                    continue
                xs = lo[0] + np.arange(i, min(i + block, n[0]) + 1) * vox
                ys = lo[1] + np.arange(j, min(j + block, n[1]) + 1) * vox
                zs = lo[2] + np.arange(k, min(k + block, n[2]) + 1) * vox
                Xg, Yg, Zg = np.meshgrid(xs, ys, zs, indexing="ij")
                vals = fn(np.stack([Xg.ravel(), Yg.ravel(), Zg.ravel()], 1)).reshape(Xg.shape)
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
    V = V[first]
    F = inv.reshape(-1)[F]
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
    return V, F


def bounds():
    lo = np.array([-X0 - 0.05, -HAMMER["span"] * TL / 2 - 0.06, -0.45])
    hi = np.array([X0 + 0.05, HAMMER["span"] * TL / 2 + 0.06, 0.82])
    return lo, hi


def mesh_obj(name, V, F):
    me = bpy.data.meshes.new(name)
    me.from_pydata(V.tolist(), [], F.tolist())
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    for p in me.polygons:
        p.use_smooth = True
    return o


def render_views(objs, path, res=900):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 24
    sc.render.resolution_x = res
    sc.render.resolution_y = res // 2
    sc.view_settings.view_transform = "AgX"
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.35, 0.5, 0.6, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    sc.world = w
    ld = bpy.data.lights.new("sun", "SUN")
    ld.energy = 3.0
    lo_ = bpy.data.objects.new("sun", ld)
    sc.collection.objects.link(lo_)
    lo_.rotation_euler = (0.5, 0.3, 0.6)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    sc.camera = cam
    from mathutils import Vector
    tiles = []
    views = [((0, -6, 0.2), 4.0), ((0, 0, 6), 4.0), ((3.2, -3.0, 1.0), None), ((-1.0, -2.0, -1.6), None)]
    for loc, ortho in views:
        cam.data.type = "ORTHO" if ortho else "PERSP"
        if ortho:
            cam.data.ortho_scale = ortho
        else:
            cam.data.lens = 35
        cam.location = Vector(loc)
        tgt = Vector((0.6, 0, 0.1)) if not ortho else Vector((0, 0, 0.1))
        cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Z" if loc[2] < 5 else "Y").to_euler()
        sc.render.filepath = path + ".tmp.png"
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(sc.render.filepath)
        tiles.append(np.array(im.pixels[:], np.float32).reshape(res // 2, res, 4))
        bpy.data.images.remove(im)
        os.remove(sc.render.filepath)
    grid = np.concatenate([np.concatenate(tiles[2:], 1), np.concatenate(tiles[:2], 1)], 0)
    out = bpy.data.images.new("prev", res * 2, res, alpha=False)
    out.pixels.foreach_set(grid.ravel())
    out.filepath_raw = path
    out.file_format = "PNG"
    out.save()


# ---------------------------------------------------------------- per-texel skin


def _hash3(c, seed, k):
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
    q = P / cell
    base = np.floor(q).astype(np.int64)
    best = np.full(len(P), 9.0)
    val = np.zeros(len(P))
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                c = base + np.array([dx, dy, dz])
                jx, jy, jz, kp, v = _hash3(c + 1000000, seed, 5)
                d = np.linalg.norm(q - (c + np.stack([jx, jy, jz], 1)), axis=1)
                d = np.where(kp < keep, d, 9.0)
                upd = d < best
                best[upd] = d[upd]
                val[upd] = v[upd]
    return best * cell, val


def scar_set(seed, n=46):
    """Healed scratches in body coordinates (s, angle around the axis): hammerheads are always scarred."""
    rng = np.random.default_rng(seed)
    out = []
    for k in range(n):
        s0 = rng.uniform(0.06, 0.62)
        a0 = rng.uniform(-1.6, 1.6) + (math.pi if rng.random() < 0.15 else 0.0)
        L = rng.uniform(0.04, 0.26)
        ang = rng.normal(0.0, 0.9)
        ts = np.linspace(0, 1, 40)
        ss = s0 * TL + np.cos(ang) * L * ts
        aa = a0 * 0.2 + np.sin(ang) * L * ts + 0.01 * np.sin(ts * rng.uniform(3, 9))
        out.append((np.stack([ss, aa], 1), rng.uniform(0.0012, 0.004), rng.uniform(0.3, 1.0)))
    return out


SCARS = None


def shark_maps(P, N, seed=7):
    """Height (m), sRGB colour and roughness of the shark skin at surface points P with normals N."""
    from scipy.spatial import cKDTree as KD
    from reef_real import mix, value_noise3
    global SCARS
    if SCARS is None:
        SCARS = scar_set(seed)
    n = len(P)
    s = S(P[:, 0])
    w, t, b, zc = body_radii(s)
    zrel = np.where(P[:, 2] > zc, (P[:, 2] - zc) / t, (P[:, 2] - zc) / b)
    h = np.zeros(n)
    # which part: body, hammer or a fin (nearest surface)
    d_body = body_sdf(P)
    d_ham = hammer_sdf(P)
    best = np.minimum(d_body, d_ham)
    part = np.where(d_ham < d_body, 1, 0)
    fin_in = {}
    for k, f in enumerate(fins()):
        df = f.sdf(P)
        m = df < best - 0.004
        part = np.where(m, 10 + k, part)
        best = np.minimum(best, df)
        fin_in[f.name] = (k, f)
    # ---- dark back, white belly
    dark = np.array([0.285, 0.305, 0.315])
    bronze = np.array([0.33, 0.315, 0.28])
    white = np.array([0.86, 0.87, 0.86])
    wave = 0.06 * np.sin(s * 31 + 1.0) + 0.05 * value_noise3(P, 6, seed + 1, 2) + 0.03 * value_noise3(P, 40, seed + 2, 2)
    line = -0.18 + 0.10 * smooth(0.25, 0.05, s) - 0.08 * smooth(0.55, 0.75, s) + wave
    darkness = smooth(line - 0.07, line + 0.09, zrel)
    # hammer: top dark, underside white; the front edge of the hammer pale below
    darkness = np.where(part == 1, smooth(-0.25, 0.35, N[:, 2]), darkness)
    finmask = part >= 10
    fin_edge = np.zeros(n)
    for name, (k, f) in fin_in.items():
        m = part == 10 + k
        if not m.any():
            continue
        u, v, wloc = f.local(P[m])
        dpl = -poly_sdf2(np.stack([u, v], 1), f.poly)
        edge = smooth(0.05, 0.0, dpl)
        tipd = smooth(0.55, 1.0, v / f.span)
        if name.startswith(("pect", "pelv")):
            top = smooth(-0.2, 0.3, N[m, 2])
            darkness[m] = top * (1 - 0.15 * edge) + (1 - top) * 0.55 * tipd     # underside white, dusky tip
        elif name == "anal":
            darkness[m] = 0.55 + 0.35 * tipd
        else:
            darkness[m] = 1.0
        fin_edge[m] = edge * (0.6 + 0.4 * tipd)
    tone = mix(dark, bronze, 0.5 + 0.5 * value_noise3(P, 3, seed + 3, 2))
    tone = tone * (1 + 0.06 * value_noise3(P, 14, seed + 4, 3)[:, None])
    col = mix(white, tone, darkness)
    col = mix(col, tone * 0.72, fin_edge * 0.55)                                   # dusky fin margins
    col = col * (1 - 0.05 * value_noise3(P, 90, seed + 5, 2)[:, None] * darkness[:, None])
    # faint lateral line
    ll = np.exp(-((zrel - 0.32 + 0.04 * np.sin(s * 40)) / 0.012) ** 2) * smooth(0.12, 0.2, s) * smooth(0.75, 0.65, s) * (part == 0)
    col = mix(col, col * 1.12, ll * 0.5)
    h -= 0.0002 * ll
    # scars (lighter, slightly raised, in body coordinates s x angle)
    ang = np.arctan2(P[:, 1], P[:, 2] - zc) * 0.2
    Y = np.stack([s * TL, ang], 1)
    scar = np.zeros(n)
    for pts, wd, st in SCARS:
        dd, _ = KD(pts).query(Y)
        scar = np.maximum(scar, np.exp(-(dd / wd) ** 2) * st)
    scar *= (part == 0) * smooth(-0.3, 0.2, zrel)
    col = mix(col, np.array([0.58, 0.60, 0.60]), scar * 0.38)
    h += 0.0004 * scar
    # ampullae of Lorenzini: dark pores under the hammer and on the snout
    dpo, vpo = worley3(P, 0.009, seed + 6, 0.7)
    amp = smooth(0.0011, 0.0004, dpo) * ((part == 1) | (s < 0.07)) * (1 - 0.6 * smooth(0.0, 0.5, N[:, 2]))
    col = mix(col, np.array([0.18, 0.18, 0.19]), amp * 0.7)
    h -= 0.0004 * amp
    # eyes
    eyes, er = eye_centres()
    eye = np.zeros(n)
    for c in eyes:
        q = P - c
        de = np.linalg.norm(q, axis=1)
        side = np.sign(c[1])
        e_out = q[:, 1] * side / np.maximum(de, 1e-6)
        m = smooth(er * 1.02, er * 0.85, de) * smooth(0.1, 0.5, e_out)
        r2 = np.sqrt((q[:, 0] / (er * 0.75)) ** 2 + (q[:, 2] / (er * 0.75)) ** 2)
        iris = mix(np.array([0.32, 0.28, 0.12]), np.array([0.13, 0.12, 0.08]), smooth(0.2, 0.9, r2))
        pupil = smooth(0.28, 0.18, np.sqrt((q[:, 0] / (er * 0.22)) ** 2 + (q[:, 2] / (er * 0.55)) ** 2) * 0.3)
        ec = mix(iris, np.array([0.02, 0.02, 0.02]), pupil)
        col = mix(col, ec, m)
        eye = np.maximum(eye, m)
    # gill slits and mouth: dark insides
    g = gill_sdf(P)
    gill_in = smooth(0.004, -0.001, g)
    col = mix(col, col * np.array([0.45, 0.36, 0.36]), gill_in * 0.75)
    col = mix(col, col * 0.92, smooth(0.012, 0.004, g) * (1 - gill_in))
    mo = mouth_sdf(P)
    mouth_in = smooth(0.004, -0.002, mo)
    col = mix(col, np.array([0.42, 0.26, 0.25]), mouth_in)
    # nostril grooves along the front edge of the hammer, near the eyes
    half = HAMMER["span"] * TL / 2
    u_, front, chord, thick = hammer_frame(P[:, 1])
    sx = (X0 - P[:, 0]) - front
    nost = np.exp(-((sx - 0.004) / 0.003) ** 2) * smooth(0.55, 0.65, np.abs(P[:, 1]) / half) * smooth(0.97, 0.88, np.abs(P[:, 1]) / half) * (part == 1)
    col = mix(col, np.array([0.12, 0.12, 0.13]), nost * 0.8)
    h -= 0.0015 * nost
    # micro relief: dermal denticle grain running nose to tail, skin folds behind the gills and at fin roots
    grain = value_noise3(P * np.array([0.25, 1.0, 1.0]), 1500, seed + 8, 2)
    h += 0.00003 * grain
    h += 0.00008 * value_noise3(P, 120, seed + 9, 2)
    folds = (0.5 + 0.5 * np.sin(P[:, 0] * 2 * np.pi / 0.012 + 3 * value_noise3(P, 20, seed + 10, 1))) ** 6
    folds *= smooth(0.13, 0.20, s) * smooth(0.30, 0.22, s) * smooth(-0.6, 0.0, zrel) * smooth(0.8, 0.3, zrel) * (part == 0)
    h -= 0.0003 * folds
    rough = 0.40 + 0.05 * value_noise3(P, 30, seed + 11, 2) + 0.06 * scar + 0.04 * (1 - darkness)
    rough = rough * (1 - eye) + 0.06 * eye
    rough = rough * (1 - mouth_in) + 0.30 * mouth_in
    return h, np.clip(col, 0, 1), np.clip(rough, 0.04, 0.95), part


def sdf_ao(P, N, steps=(0.01, 0.025, 0.05, 0.09), k=0.5):
    occ = np.zeros(len(P))
    for i, hgt in enumerate(steps):
        d = shark_sdf(P + N * hgt, detail=False)
        occ += np.clip(hgt - d, 0, None) / hgt * 0.5 ** i
    return np.clip(1.0 - k * occ, 0.3, 1.0)


# ---------------------------------------------------------------- low mesh, UVs, teeth


TEETH_UV = (0.0, 0.988, 0.03, 1.0)       # enamel patch: the packed islands are scaled into v < 0.985


def uv_regions(C):
    """Chart of every face centre: body and the median fins split into left and right halves (seams along the
    back and belly midlines and around the fin edges), the hammer and every paired fin into top and bottom."""
    d_body = body_sdf(C)
    d_ham = hammer_sdf(C)
    best = np.minimum(d_body, d_ham)
    sC = S(C[:, 0])
    seg = np.digitize(sC, [0.30, 0.56])                 # body halves in three lengths: they pack far better
    reg = np.where(C[:, 1] >= 0, 0, 1) + 40 * seg
    ham = d_ham < d_body
    zc = _axz(0.03) + HAMMER["z"] * TL
    reg = np.where(ham, 2 + (C[:, 2] < zc) + 2 * (C[:, 1] < 0), reg)
    for k, f in enumerate(fins()):
        if not f.name.startswith(("pect", "pelv")):
            continue
        df = f.sdf(C)
        m = (df < best - 0.002) & (np.abs(C[:, 1]) > 0.05)
        _, _, wl = f.local(C[m])
        reg[m] = 6 + 2 * k + (wl < 0)
        best = np.minimum(best, df)
    return reg


def unwrap(o, margin=0.002):
    import bmesh
    me = o.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name="UVMap")
    C = np.array([p.center for p in me.polygons])
    reg = uv_regions(C)
    bm = bmesh.new()
    bm.from_mesh(me)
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
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="ANY", shape_method="CONCAVE", margin_method="FRACTION", margin=margin)
    bpy.ops.object.mode_set(mode="OBJECT")
    uv = np.zeros(len(me.loops) * 2, np.float32)
    me.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2) * 0.985                      # leave the top strip for the teeth
    me.uv_layers.active.data.foreach_set("uv", uv.ravel())
    area = 0.0
    for p in me.polygons:
        q = uv[p.loop_start:p.loop_start + p.loop_total]
        area += 0.5 * abs(np.dot(q[:, 0], np.roll(q[:, 1], 1)) - np.dot(q[:, 1], np.roll(q[:, 0], 1)))
    print("UV charts", len(np.unique(reg)), "cover", round(area * 100, 1), "%")


def mouth_rim(n, upper):
    """Points along the upper or lower lip of the mouth slot (left to right) and the inward direction."""
    M = MOUTH
    ys = np.linspace(-0.92, 0.92, n) * M["half"] * TL
    yy = np.abs(ys) / (M["half"] * TL)
    s_line = M["s"] - 0.022 * (1 - yy ** 2)
    x = X(s_line)
    w, t, b, zc = body_radii(s_line)
    z = zc - b * 0.82 + 0.01 * yy
    a = math.radians(30)
    inward = np.array([-math.cos(a), 0, math.sin(a)])         # up-back into the head along the slot
    across = np.array([math.sin(a), 0, math.cos(a)])           # from the lower lip to the upper lip
    gap = M["gap"] * TL
    P = np.stack([x, ys, z], 1) + inward * 0.012 + across * (gap * (0.9 if upper else -0.9))
    return P, inward, across


def build_teeth(mb_verts, mb_faces, mb_uvs, upper, n=26):
    """Rows of flat, serrated-looking triangular teeth on a lip, pointing across the mouth."""
    P, inward, across = mouth_rim(n, upper)
    point = -across if upper else across
    for i, c in enumerate(P):
        yy = abs(c[1]) / (MOUTH["half"] * TL)
        hgt = (0.016 - 0.006 * yy) * (TL / 3.6)
        wid = hgt * 0.75
        side = np.array([0, 1.0, 0])
        slant = -side * np.sign(c[1]) * 0.25 * yy           # teeth lean toward the mouth corners
        tip = c + (point + slant) * hgt
        thick = inward * 0.0025
        base0 = c - side * wid / 2
        base1 = c + side * wid / 2
        k = len(mb_verts)
        mb_verts += [base0 - thick, base1 - thick, tip, base0 + thick, base1 + thick]
        for f in ((0, 1, 2), (4, 3, 2), (0, 2, 3), (1, 4, 2), (0, 3, 4), (0, 4, 1)):
            mb_faces.append(tuple(k + j for j in f))
            u0, v0, u1, v1 = TEETH_UV
            mb_uvs.append(((u0 + 0.002, v0 + 0.002), (u1 - 0.002, v0 + 0.002), ((u0 + u1) / 2, v1 - 0.002)))


def add_teeth(o):
    V, F, U = [], [], []
    build_teeth(V, F, U, True)
    build_teeth(V, F, U, False)
    me = bpy.data.meshes.new("teeth")
    me.from_pydata([tuple(v) for v in V], [], F)
    uvl = me.uv_layers.new(name="UVMap")
    flat = [uv for f in U for uv in f]
    uvl.data.foreach_set("uv", np.array(flat, np.float32).ravel())
    me.update()
    t = bpy.data.objects.new("teeth", me)
    bpy.context.scene.collection.objects.link(t)
    t["is_teeth"] = 1
    bpy.ops.object.select_all(action="DESELECT")
    t.select_set(True)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.join()
    return len(V)


# ---------------------------------------------------------------- bake


def _float_image(name, size):
    img = bpy.data.images.new(name, size, size, alpha=False, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    return img


def _emit_attr(name, attr):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = attr
    e = nt.nodes.new("ShaderNodeEmission")
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(a.outputs["Fac"], e.inputs["Color"])
    nt.links.new(e.outputs[0], o.inputs[0])
    return m


def _geo_material(name, what, lo, scale):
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


def bake_maps(low, high, size, chunk=500000, ext=0.012, dist=0.03):
    """Position / normal / AO / tangent normal of the high surface onto the low UVs, then the skin per texel."""
    from reef_real import set_scalar
    from ue_export import _new_image, _pixels, fill_empty
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 1
    sc.render.bake.margin = 0
    Vh = np.array([v.co for v in high.data.vertices])
    Nh = np.array([v.normal for v in high.data.vertices])
    set_scalar(high, sdf_ao(Vh, Nh), "AO")
    lo3, hi3 = Vh.min(0) - 0.05, Vh.max(0) + 0.05
    scale = 1.0 / float((hi3 - lo3).max())
    tm = bpy.data.materials.new("target")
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

    pos = _float_image("pos", size)
    run(pos, "EMIT", _geo_material("g_pos", "pos", lo3, scale))
    nor = _float_image("nor", size)
    run(nor, "EMIT", _geo_material("g_nor", "nor", lo3, scale))
    ao = _float_image("ao", size)
    run(ao, "EMIT", _emit_attr("hi_ao", "AO"))
    tsn = _float_image("tsn", size)
    run(tsn, "NORMAL", None, normal_space="TANGENT", normal_r="POS_X", normal_g="POS_Y", normal_b="POS_Z")
    Pimg = _pixels(pos)[..., :3] / scale + lo3
    Nraw = _pixels(nor)[..., :3]
    valid = np.abs(Nraw).sum(-1) > 0.5
    Nimg = Nraw * 2 - 1
    print("texels", int(valid.sum()), "of", size * size)
    ii = np.flatnonzero(valid.ravel())
    Pf = Pimg.reshape(-1, 3)[ii]
    Nf = nrm(Nimg.reshape(-1, 3)[ii])
    hgt = np.zeros(size * size, np.float32)
    col = np.zeros((size * size, 3), np.float32)
    rou = np.zeros(size * size, np.float32)
    for c0 in range(0, len(ii), chunk):
        sl = slice(c0, c0 + chunk)
        hh, cc, rr, _ = shark_maps(Pf[sl], Nf[sl])
        hgt[ii[sl]] = hh
        col[ii[sl]] = cc
        rou[ii[sl]] = rr
        print("  chunk", c0 // chunk + 1, "/", (len(ii) + chunk - 1) // chunk, flush=True)
    hgt = hgt.reshape(size, size)

    def dd(img, axis):
        f = np.roll(img, -1, axis)
        b = np.roll(img, 1, axis)
        vf = np.roll(valid, -1, axis)
        vb = np.roll(valid, 1, axis)
        ex = (lambda m: m[..., None]) if img.ndim == 3 else (lambda m: m)
        out = np.where(ex(vf & vb), (f - b) / 2, 0)
        out = np.where(ex(vf & ~vb), f - img, out)
        return np.where(ex(vb & ~vf), img - b, out)
    du_m = np.linalg.norm(dd(Pimg, 1), axis=-1)
    dv_m = np.linalg.norm(dd(Pimg, 0), axis=-1)
    med = np.median(du_m[valid])
    du_m = np.where(du_m > med * 0.05, du_m, med)
    dv_m = np.where(dv_m > med * 0.05, dv_m, med)
    gx = np.clip(dd(hgt, 1) / du_m, -1.5, 1.5)
    gy = np.clip(dd(hgt, 0) / dv_m, -1.5, 1.5)
    nb = _pixels(tsn)[..., :3] * 2 - 1
    nx, ny, nz = nb[..., 0] - gx, nb[..., 1] - gy, nb[..., 2]
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-9
    nmap = np.stack([nx / ln * 0.5 + 0.5, 1.0 - (ny / ln * 0.5 + 0.5), nz / ln * 0.5 + 0.5, np.ones_like(nx)], -1)
    aoi = _pixels(ao)[..., 0]
    orm = np.stack([np.where(valid, aoi, 1.0), rou.reshape(size, size), np.zeros_like(aoi), np.ones_like(aoi)], -1)
    bc = np.concatenate([col.reshape(size, size, 3), np.ones((size, size, 1), np.float32)], -1)
    # enamel patch for the teeth
    u0, v0, u1, v1 = TEETH_UV
    r0, r1, c0_, c1_ = int(v0 * size), size, int(u0 * size), int(u1 * size) + 1
    bc[r0:r1, c0_:c1_, :3] = (0.93, 0.91, 0.84)
    orm[r0:r1, c0_:c1_, 1] = 0.25
    orm[r0:r1, c0_:c1_, 0] = 0.85
    nmap[r0:r1, c0_:c1_] = (0.5, 0.5, 1.0, 1.0)
    valid[r0:r1, c0_:c1_] = True
    imgs = {}
    for k, px, nc in (("bc", bc, False), ("n", nmap, True), ("orm", orm, True)):
        im = _new_image(f"T_Shark_Hammerhead_{k.upper()}", size, noncolor=nc)
        im.pixels.foreach_set(fill_empty(px.astype(np.float32), valid.astype(np.float32)).ravel())
        imgs[k] = im
    low.data.materials.clear()
    return imgs


# ---------------------------------------------------------------- skeleton, weights, animations

FPS = 30
SPINE_S = [0.20, 0.29, 0.38, 0.47, 0.56, 0.645, 0.735]       # spine_01..06 pivots, then the caudal pivot
SPINE = [f"spine_0{i}" for i in range(1, 7)]


def caudal_tip():
    f = next(f for f in fins() if f.name == "caudal")
    k = int(np.argmax(f.poly[:, 0]))
    return f.o + f.U * f.poly[k, 0] + f.V * f.poly[k, 1]


def build_rig(o):
    from mathutils import Vector  # noqa: F401
    V = np.array([v.co[:] for v in o.data.vertices])
    arm_d = bpy.data.armatures.new("Armature")
    arm = bpy.data.objects.new("Armature", arm_d)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_d.edit_bones

    def zc(s_):
        return float(_axz(np.clip(s_, 0, 0.8)))
    root = eb.new("root")
    root.head, root.tail = (0, 0, 0), (0, 0, 0.3)
    head = eb.new("head")
    head.head, head.tail = (X(SPINE_S[0]), 0, zc(SPINE_S[0])), (X(0.02), 0, zc(0.02))
    head.parent = root
    jaw = eb.new("jaw")
    mz = zc(0.115) - float(body_radii(np.array([0.115]))[2][0]) * 0.55
    jaw.head, jaw.tail = (X(0.125), 0, mz), (X(0.085), 0, mz - 0.03)
    jaw.parent = head
    prev = root
    for k, nm in enumerate(SPINE):
        b = eb.new(nm)
        b.head = (X(SPINE_S[k]), 0, zc(SPINE_S[k]))
        b.tail = (X(SPINE_S[k + 1]), 0, zc(SPINE_S[k + 1]))
        b.parent = prev
        b.use_connect = k > 0
        prev = b
    ct = caudal_tip()
    c0 = np.array([X(SPINE_S[-1]), 0, zc(SPINE_S[-1])])
    mid = c0 + (ct - c0) * 0.45
    b1 = eb.new("caudal_01")
    b1.head, b1.tail = tuple(c0), tuple(mid)
    b1.parent = prev
    b1.use_connect = True
    b2 = eb.new("caudal_02")
    b2.head, b2.tail = tuple(mid), tuple(ct)
    b2.parent = b1
    b2.use_connect = True
    pec = {}
    for f in fins():
        if not f.name.startswith("pect"):
            continue
        k = int(np.argmax(f.poly[:, 1]))
        tip = f.o + f.U * f.poly[k, 0] + f.V * f.poly[k, 1]
        side = f.name[-1]
        b = eb.new(f"pec_{side}")
        b.head, b.tail = tuple(f.o), tuple(tip)
        b.parent = eb["spine_01"]
        pec[side] = f
    bpy.ops.object.mode_set(mode="OBJECT")
    # ---- weights
    s = S(V[:, 0])
    W = {}
    w_head = smooth(SPINE_S[0] + 0.035, SPINE_S[0] - 0.035, s)
    rest = 1 - w_head
    knots = SPINE_S
    mids = [(knots[k] + knots[k + 1]) / 2 for k in range(6)]
    # tail: distance along the caudal axis decides caudal_01 / caudal_02
    cdir = nrm(ct - c0)
    tc = ((V - c0) @ cdir) / np.linalg.norm(ct - c0)
    names = SPINE + ["caudal_01", "caudal_02"]
    cen = mids + [None, None]
    sc_ = np.clip(s, mids[0], mids[-1])
    for k, nm in enumerate(SPINE):
        w = np.zeros(len(V))
        if k > 0:
            a, b = mids[k - 1], mids[k]
            w = np.where((sc_ >= a) & (sc_ <= b), (sc_ - a) / (b - a), w)
        if k < 5:
            a, b = mids[k], mids[k + 1]
            w = np.where((sc_ >= a) & (sc_ <= b), np.maximum(w, (b - sc_) / (b - a)), w)
        W[nm] = w
    tailw = smooth(mids[-1], SPINE_S[-1] + 0.02, s)
    w_c2 = smooth(0.35, 0.6, tc)
    W["caudal_01"] = tailw * (1 - w_c2)
    W["caudal_02"] = tailw * w_c2
    for nm in SPINE:
        W[nm] = W[nm] * (1 - tailw)
    for nm in names:
        W[nm] = W[nm] * rest
    W["head"] = w_head
    # lower jaw: under the mouth slot, from the corners forward
    M = MOUTH
    yy = np.clip(np.abs(V[:, 1]) / (M["half"] * TL), 0, 1.5)
    s_line = M["s"] - 0.022 * (1 - yy ** 2)
    w_, t_, b_, z_ = body_radii(s)
    z_line = z_ - b_ * 0.82 + 0.01 * yy + (S(V[:, 0]) - s_line) * TL * math.tan(math.radians(30)) * 0
    below = smooth(0.006, -0.006, V[:, 2] - (z_line + np.clip((s - s_line) * TL, 0, None) * math.tan(math.radians(30))))
    wj = below * smooth(0.165, 0.13, s) * smooth(0.055, 0.07, s) * smooth(1.35, 1.1, yy)
    W["head"] = W["head"] * (1 - wj)
    for nm in names:
        W[nm] = W[nm] * (1 - wj)
    W["jaw"] = wj
    for side, f in pec.items():
        u, v, wl = f.local(V)
        on = (f.sdf(V) < 0.01) & (np.abs(V[:, 1]) > 0.06) & (np.sign(V[:, 1]) == (1 if side == "r" else -1))
        wp = smooth(0.02, 0.10, v) * on
        for k in W:
            W[k] = W[k] * (1 - wp)
        W[f"pec_{side}"] = wp
    tot = sum(W.values())
    for k in W:
        W[k] = W[k] / np.maximum(tot, 1e-6)
        g = o.vertex_groups.new(name=k)
        idx = np.nonzero(W[k] > 1e-4)[0]
        for i_ in idx:
            g.add([int(i_)], float(W[k][i_]), "REPLACE")
    o.parent = arm
    md = o.modifiers.new("Armature", "ARMATURE")
    md.object = arm
    return arm


def axis_in_bone(arm, bname, world_axis):
    from mathutils import Vector
    b = arm.data.bones[bname]
    return (b.matrix_local.to_3x3().inverted() @ Vector(world_axis)).normalized()


SWIM_AMP = [1.4, 2.2, 3.4, 5.0, 7.0, 9.0, 12.0, 8.5]     # spine_01..06, caudal_01, caudal_02 (deg, per bone)


def pose_at(clip, t, T):
    """Rotations for every bone at time t (s) of a clip of length T: {bone: [(world_axis, deg), ...]}."""
    Z, Y, Xa = (0, 0, 1), (0, 1, 0), (1, 0, 0)
    R = {}
    chain = SPINE + ["caudal_01", "caudal_02"]

    def add(b, ax, a):
        R.setdefault(b, []).append((ax, a))

    def wave(amp_scale, freq, phase0=0.0, lag=0.75):
        ph = 2 * math.pi * freq * t + phase0
        for k, nm in enumerate(chain):
            add(nm, Z, -SWIM_AMP[k] * amp_scale * math.sin(ph - lag * k))
        add("head", Z, 1.4 * amp_scale * math.sin(ph + 0.4))
        for side, sg in (("l", 1), ("r", -1)):
            add(f"pec_{side}", Xa, sg * 2.0 * amp_scale * math.sin(ph + 1.0))
    if clip in ("Swim", "TurnL", "TurnR"):
        wave(1.0, 1.0 / T)
        if clip != "Swim":
            bend = 1.0 if clip == "TurnL" else -1.0
            add("head", Z, 6.0 * bend)
            for k, nm in enumerate(chain):
                add(nm, Z, -bend * (2.0 + 0.8 * k))
            add("pec_l" if bend > 0 else "pec_r", Xa, 8.0 * (1 if bend > 0 else -1))
    elif clip == "SwimFast":
        wave(1.7, 1.0 / T)
    elif clip == "Bite":
        up = smooth(0.0, 0.30, t) * smooth(0.48, 0.34, t)
        snap = smooth(0.30, 0.42, t) * smooth(1.25, 0.95, t)
        shake = math.sin(2 * math.pi * 2.6 * (t - 0.45)) * smooth(0.42, 0.55, t) * smooth(1.2, 0.8, t)
        add("head", Y, -14.0 * up + 4.0 * snap)
        add("spine_01", Y, 4.0 * up)
        add("jaw", Y, 32.0 * up + 6.0 * shake * 0.3 * snap)
        add("head", Z, 12.0 * shake)
        add("spine_01", Z, -4.0 * shake)
        add("spine_02", Z, -3.0 * shake)
        wave(0.6, 1.0 / T)
        for side, sg in (("l", 1), ("r", -1)):
            add(f"pec_{side}", Xa, -sg * 10.0 * up)
    elif clip == "Hit":
        e = math.exp(-t / 0.16) * math.sin(2 * math.pi * t / 0.26)
        for k, nm in enumerate(chain):
            add(nm, Z, 9.0 * e * (1 - 0.08 * k))
        add("head", Z, -10.0 * e)
        add("jaw", Y, 12.0 * math.exp(-t / 0.25) * smooth(0.0, 0.06, t))
        add("root", Xa, 8.0 * e)
    elif clip == "Death":
        thr = smooth(1.5, 0.3, t)
        ph = 2 * math.pi * 2.6 * t
        for k, nm in enumerate(chain):
            add(nm, Z, -SWIM_AMP[k] * 2.6 * thr * math.sin(ph - 0.8 * k) + 2.5 * smooth(1.2, 3.0, t))
        add("head", Z, 8.0 * thr * math.sin(ph + 0.5))
        add("jaw", Y, 18.0 * smooth(0.2, 0.8, t))
        roll = smooth(0.8, T, t)
        add("root", Xa, 180.0 * roll)
        add("root", Y, 8.0 * roll)
        for side, sg in (("l", 1), ("r", -1)):
            add(f"pec_{side}", Xa, sg * 14.0 * smooth(1.0, 2.5, t))
    return R


CLIPS = {"Swim": (2.0, True), "SwimFast": (1.0, True), "TurnL": (2.0, True), "TurnR": (2.0, True),
         "Bite": (1.4, False), "Hit": (0.7, False), "Death": (3.2, False)}


def make_action(arm, clip):
    from mathutils import Quaternion
    T, loop = CLIPS[clip]
    n = int(round(T * FPS))
    act = bpy.data.actions.new(f"A_Shark_Hammerhead_{clip}")
    arm.animation_data_create()
    arm.animation_data.action = act
    pbs = arm.pose.bones
    for pb in pbs:
        pb.rotation_mode = "QUATERNION"
    axes = {}
    for f in range(n + 1):
        t = f / n * T
        R = pose_at(clip, t, T)
        for pb in pbs:
            q = Quaternion((1, 0, 0, 0))
            for ax, a in R.get(pb.name, []):
                key = (pb.name, ax)
                if key not in axes:
                    axes[key] = axis_in_bone(arm, pb.name, ax)
                q = q @ Quaternion(axes[key], math.radians(a))
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f + 1)
    act["frames"] = n
    return act


def to_scene_cm(arm, o, k):
    """Scale the rig and mesh DATA by k (object transforms stay identity) and set the scene unit so that one
    Blender unit is 1/k m. With k = 100 the FBX carries centimetres with scale 1 on the Armature node: Unreal
    folds the Armature node into the root bone, so any scale left there ends up on the mesh's root bone while
    the clips key the root at scale 1 (the shark collapsed in game, T69)."""
    from mathutils import Matrix
    o.data.transform(Matrix.Scale(k, 4))
    o.data.update()
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    # read every head / tail first: with connected bones, moving a parent's tail drags the child's head, so a
    # one-pass in-place scale multiplies the chain twice (5089cc0: spine_02.. offsets x100 too long)
    rest = {eb.name: (eb.head.copy(), eb.tail.copy(), eb.use_connect) for eb in arm.data.edit_bones}
    for eb in arm.data.edit_bones:
        eb.use_connect = False
    for eb in arm.data.edit_bones:
        h, t, _ = rest[eb.name]
        eb.head = h * k
        eb.tail = t * k
    for eb in arm.data.edit_bones:
        eb.use_connect = rest[eb.name][2]
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.scene.unit_settings.scale_length = bpy.context.scene.unit_settings.scale_length / k


def check_fbx_rig(path, expect_cm, offsets=None):
    """Fail loudly unless the FBX is in centimetres with no scale on the Armature / mesh nodes and, given
    offsets {bone: cm from the parent's head}, every bone's local offset has that length (1 %)."""
    from io_scene_fbx import parse_fbx
    root, _ = parse_fbx.parse(path)

    def kids(e, name):
        return [c for c in e.elems if c.id == name]
    gs = kids(kids(root, b"GlobalSettings")[0], b"Properties70")[0]
    unit = [p.props[-1] for p in kids(gs, b"P") if p.props[0] == b"UnitScaleFactor"][0]
    bad = []
    for m in kids(kids(root, b"Objects")[0], b"Model"):
        nm = m.props[1].split(b"\x00")[0].decode()
        for p in kids(kids(m, b"Properties70")[0], b"P"):
            if p.props[0] == b"Lcl Scaling" and max(abs(float(v) - 1.0) for v in p.props[-3:]) > 1e-3:
                bad.append((nm, p.props[-3:]))
    if offsets:
        for m in kids(kids(root, b"Objects")[0], b"Model"):
            nm = m.props[1].split(b"\x00")[0].decode()
            if nm not in offsets:
                continue
            tr = [p.props[-3:] for p in kids(kids(m, b"Properties70")[0], b"P") if p.props[0] == b"Lcl Translation"]
            got = float(np.linalg.norm(np.array(tr[0], float))) if tr else 0.0
            if abs(got - offsets[nm]) > 0.01 * max(offsets[nm], 1.0):
                bad.append((nm, f"offset {got:.2f} cm, expected {offsets[nm]:.2f}"))
    if abs(unit - 1.0) > 1e-6 or bad:
        raise RuntimeError(f"{path}: UnitScaleFactor {unit}, scaled nodes {bad}")
    print(f"FBX OK {os.path.basename(path)}: cm, no node scale (spine_01 offset {expect_cm} cm)")


def export_sk(arm, o, path):
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"},
                             global_scale=1.0, apply_unit_scale=True, apply_scale_options="FBX_SCALE_NONE",
                             axis_forward="-Z", axis_up="Y", add_leaf_bones=False, primary_bone_axis="Y",
                             secondary_bone_axis="X", use_armature_deform_only=False, bake_anim=False,
                             mesh_smooth_type="FACE", use_tspace=True, path_mode="STRIP", embed_textures=False)


def export_anim(arm, act, path):
    arm.animation_data.action = act
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, act["frames"] + 1
    sc.render.fps = FPS
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE"},
                             global_scale=1.0, apply_unit_scale=True, apply_scale_options="FBX_SCALE_NONE",
                             axis_forward="-Z", axis_up="Y", add_leaf_bones=False, primary_bone_axis="Y",
                             secondary_bone_axis="X", bake_anim=True, bake_anim_use_all_actions=False,
                             bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True,
                             bake_anim_simplify_factor=0.0)


def shark_material(o, imgs):
    m = bpy.data.materials.new("MI_Shark_Hammerhead")
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = imgs["bc"]
    nt.links.new(t.outputs["Color"], bs.inputs["Base Color"])
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = imgs["n"]
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    comb = nt.nodes.new("ShaderNodeCombineColor")
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(tn.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Red"], comb.inputs["Red"])
    nt.links.new(sep.outputs["Green"], inv.inputs[1])
    nt.links.new(inv.outputs[0], comb.inputs["Green"])
    nt.links.new(sep.outputs["Blue"], comb.inputs["Blue"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(comb.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bs.inputs["Normal"])
    to = nt.nodes.new("ShaderNodeTexImage")
    to.image = imgs["orm"]
    so = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(to.outputs["Color"], so.inputs["Color"])
    nt.links.new(so.outputs["Green"], bs.inputs["Roughness"])
    o.data.materials.clear()
    o.data.materials.append(m)


def anim_preview(arm, o, path, clips=("Swim", "Bite", "Hit", "Death"), res=420):
    """Rows of frames per clip, side view (top) and top view (bottom), to check the motion."""
    from mathutils import Vector
    sc = bpy.context.scene
    cam = sc.camera
    rows = []
    for clip in clips:
        act = make_action(arm, clip)
        n = act["frames"]
        tiles = []
        for view in ("side", "top"):
            row = []
            for fr in np.linspace(1, n + 1, 6).astype(int):
                sc.frame_set(int(fr))
                cam.data.type = "ORTHO"
                cam.data.ortho_scale = 4.2
                if view == "side":
                    cam.location = Vector((0, -6, 0.15))
                    cam.rotation_euler = (math.radians(90), 0, 0)
                else:
                    cam.location = Vector((0, 0, 6))
                    cam.rotation_euler = (0, 0, 0)
                sc.render.resolution_x, sc.render.resolution_y = res, res // 2
                sc.render.filepath = path + ".tmp.png"
                bpy.ops.render.render(write_still=True)
                im = bpy.data.images.load(sc.render.filepath)
                row.append(np.array(im.pixels[:], np.float32).reshape(res // 2, res, 4))
                bpy.data.images.remove(im)
            tiles.append(np.concatenate(row, 1))
        rows.append(np.concatenate(tiles[::-1], 0))
    grid = np.concatenate(rows[::-1], 0)
    out = bpy.data.images.new("anim", grid.shape[1], grid.shape[0], alpha=False)
    out.pixels.foreach_set(grid.ravel())
    out.filepath_raw = path
    out.file_format = "PNG"
    out.save()


def run_full(a):
    import json
    from reef_real import laplacian_smooth
    from ue_export import _save_png
    lo, hi = bounds()
    V, F = polygonise(shark_sdf, lo, hi, a.vox)
    high = mesh_obj("shark_hi", V, F)
    laplacian_smooth(high, 2, 0.5)
    print("HIGH", len(high.data.vertices), "verts", len(high.data.polygons), "tris", flush=True)
    low = high.copy()
    low.data = high.data.copy()
    low.name = "SK_Shark_Hammerhead"
    bpy.context.scene.collection.objects.link(low)
    dec = low.modifiers.new("dec", "DECIMATE")
    dec.ratio = a.tris / len(high.data.polygons)
    bpy.context.view_layer.objects.active = low
    bpy.ops.object.modifier_apply(modifier="dec")
    print("LOW", len(low.data.vertices), "verts", len(low.data.polygons), "tris", flush=True)
    unwrap(low)
    nt = add_teeth(low)
    for p in low.data.polygons:
        p.use_smooth = True
    print("teeth verts", nt)
    if a.reuse_tex:                       # the mesh, UVs and bake are deterministic: reuse earlier maps
        imgs = {k: bpy.data.images.load(os.path.join(a.reuse_tex, f"T_Shark_Hammerhead_{s_}.png"))
                for k, s_ in (("bc", "BC"), ("n", "N"), ("orm", "ORM"))}
        for k in ("n", "orm"):
            imgs[k].colorspace_settings.name = "Non-Color"
    else:
        imgs = bake_maps(low, high, a.tex)
    high.hide_render = True
    out_dir = os.path.join(a.out, "Fauna", "Shark_Hammerhead")
    os.makedirs(out_dir, exist_ok=True)
    for k, suffix in (("bc", "BC"), ("n", "N"), ("orm", "ORM")):
        dst = os.path.join(out_dir, f"T_Shark_Hammerhead_{suffix}.png")
        if a.reuse_tex:
            import shutil
            if os.path.abspath(os.path.join(a.reuse_tex, os.path.basename(dst))) != os.path.abspath(dst):
                shutil.copyfile(os.path.join(a.reuse_tex, os.path.basename(dst)), dst)
        else:
            _save_png(imgs[k], dst)
    shark_material(low, imgs)
    arm = build_rig(low)
    to_scene_cm(arm, low, 100.0)
    sp = round((arm.data.bones["spine_01"].head_local - arm.data.bones["root"].head_local).length, 1)
    offs = {b.name: (b.head_local - b.parent.head_local).length for b in arm.data.bones if b.parent}
    print("bone offsets cm", {k: round(v, 1) for k, v in offs.items()})
    if max(offs.values()) > TL * 100:
        raise RuntimeError(f"bone offsets longer than the shark: {offs}")
    export_sk(arm, low, os.path.join(out_dir, "SK_Shark_Hammerhead.fbx"))
    check_fbx_rig(os.path.join(out_dir, "SK_Shark_Hammerhead.fbx"), sp, offs)
    for clip in CLIPS:
        act = make_action(arm, clip)
        export_anim(arm, act, os.path.join(out_dir, f"A_Shark_Hammerhead_{clip}.fbx"))
        check_fbx_rig(os.path.join(out_dir, f"A_Shark_Hammerhead_{clip}.fbx"), sp, offs)
    to_scene_cm(arm, low, 0.01)                                # back to metres for the previews
    info = dict(length_cm=round(TL * 100, 1), hammer_span_cm=round(HAMMER["span"] * TL * 100, 1),
                tris=len(low.data.polygons), clips={k: dict(seconds=v[0], loop=v[1]) for k, v in CLIPS.items()},
                bones=[b.name for b in arm.data.bones], forward="+X", origin="centre of the body")
    with open(os.path.join(out_dir, "rig.json"), "w") as fh:
        json.dump(info, fh, indent=1)
    print("RIG", json.dumps(info))
    bpy.data.objects.remove(high)
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
    render_views([low], a.preview)
    anim_preview(arm, low, a.preview.replace(".png", "_anim.png"))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="SourceArt/Models")
    ap.add_argument("--tex", type=int, default=4096)
    ap.add_argument("--stage", default="shape")
    ap.add_argument("--vox", type=float, default=0.005)
    ap.add_argument("--reuse-tex", default="", help="folder with T_Shark_Hammerhead_BC/N/ORM.png to skip the bake")
    ap.add_argument("--tris", type=int, default=42000, help="LOD0 triangles (UE builds LOD1-3 from it)")
    ap.add_argument("--preview", default="/tmp/shark_shape.png")
    a = ap.parse_args(argv)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if a.stage == "full":
        run_full(a)
        return
    lo, hi = bounds()
    V, F = polygonise(shark_sdf, lo, hi, a.vox)
    o = mesh_obj("shark", V, F)
    print("SHAPE", len(V), "verts", len(F), "tris")
    m = bpy.data.materials.new("grey")
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.35, 0.36, 0.37, 1)
    o.data.materials.append(m)
    render_views([o], a.preview)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
