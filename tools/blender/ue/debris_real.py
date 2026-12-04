"""Salt Horizon — realistic floating debris for UE5 (T20).

    python tools/blender/ue/debris_real.py [--out SourceArt/Models] [--tex 2048] [names...]

ASHDebrisActor puts the actor origin FloatOffset (-4 cm) below the water surface, so in mesh space
the waterline is Z=+4 cm. Everything below it is wet, slimy and fouled (algae film, gooseneck barnacles).
Meshes are named SM_Debris_<ModelName> (Data/Debris.json: barrel, bottle, crate, driftlog, leaves, plank, scrap).
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402

from hero_lib import frames, reset_scene  # noqa: E402
from jungle_real import Acc  # noqa: E402
from raft_real import merge, plank, rot_y, rot_z  # noqa: E402
from reef_real import mix as _mix, smart_uv, smooth, value_noise3, vcol_material  # noqa: E402
from tools_real import lashing, stick  # noqa: E402
from ue_export import export_asset  # noqa: E402

WL = 0.04


def mix(a, b, f):
    f = np.asarray(f, np.float64)
    while f.ndim and f.shape[-1] == 1:
        f = f[..., 0]
    return _mix(a, b, f)


# ---------------------------------------------------------------- shared


def add_mesh(acc, V, F, C, R, mat):
    acc.v.append(np.asarray(V, float))
    acc.f.append(np.asarray(F) + acc.n)
    acc.c.append(np.asarray(C, float).reshape(-1, 3))
    acc.r.append(np.asarray(R, float).reshape(-1))
    acc.m.append(np.full(len(F), mat))
    acc.n += len(V)


def foul(acc, start=0, wl=WL, seed=0, strength=1.0):
    """Waterline scum, wet darkening and an algae film on every block from `start`."""
    for i in range(start, len(acc.v)):
        v = acc.v[i]
        z = v[:, 2]
        wet = smooth(wl + 0.012, wl - 0.01, z) * strength
        film = wet * smooth(-0.1, 0.5, value_noise3(v, 14, seed + 77, 3))
        scum = np.exp(-((z - wl - 0.003) / 0.006) ** 2) * strength
        c = np.asarray(acc.c[i], float).reshape(-1, 3)
        c = c * (1 - 0.35 * wet[:, None])
        c = mix(c, mix((0.20, 0.27, 0.10), (0.30, 0.25, 0.12), smooth(-0.4, 0.4, value_noise3(v, 5, seed + 3))[:, None]),
                film * 0.75)
        c = mix(c, (0.34, 0.27, 0.16), scum * 0.55)
        acc.c[i] = c
        acc.r[i] = np.asarray(acc.r[i], float).reshape(-1) * (1 - 0.45 * wet)


def goosenecks(acc, pts, nrms, seed, mat, scale=1.0):
    """Gooseneck barnacles (stalk + white plated capitulum) hanging into the water."""
    rng = np.random.default_rng(seed)
    down = np.array([0.0, 0.0, -1.0])
    for p, n in zip(pts, nrms):
        n = n / (np.linalg.norm(n) + 1e-9)
        d = n * 0.45 + down * 0.55 + rng.normal(0, 0.25, 3)
        d /= np.linalg.norm(d)
        ls = rng.uniform(0.012, 0.04) * scale
        rs = rng.uniform(0.0022, 0.0036) * scale
        k = 9
        t = np.linspace(0, 1, k)
        bend = rng.normal(0, 0.3, 3)
        C = p[None] - n[None] * 0.001 + (d[None] * t[:, None] + bend[None] * (t ** 2)[:, None] * 0.3) * ls
        acc.tube(C, rs * (1.1 - 0.25 * t), lambda P, s: mix((0.18, 0.10, 0.11), (0.42, 0.24, 0.16), s[:, None] ** 2),
                 0.35, mat, sides=8)
        # capitulum: flattened almond along the stalk direction
        T, N_, B = frames(C)
        tdir, side, nn = T[-1], N_[-1], B[-1]
        Lc = rng.uniform(0.016, 0.028) * scale
        u = np.linspace(0, math.pi, 14)
        a = np.linspace(0, 2 * math.pi, 16, endpoint=False)
        U, A = np.meshgrid(u, a, indexing="ij")
        prof = np.sin(U) ** 0.8
        ax = (1 - np.cos(U)) / 2 * Lc
        w = Lc * 0.36 * prof
        th = Lc * 0.22 * prof
        P = (C[-1][None, None] + ax[..., None] * tdir + (w * np.cos(A))[..., None] * side + (th * np.sin(A))[..., None] * nn)
        plates = 0.5 + 0.5 * np.cos(A * 2.5) * np.sin(U * 3)
        col = mix((0.86, 0.85, 0.80), (0.66, 0.66, 0.62), plates * 0.4)
        col = mix(col, (0.92, 0.55, 0.30), smooth(0.92, 1.0, np.abs(np.sin(A)))[..., None] * smooth(0.6, 1.0, U / math.pi)[..., None] * 0.6)
        col = mix(col, (0.10, 0.08, 0.08), (np.abs(np.sin(A)) > 0.97)[..., None] * (U > 1.6)[..., None] * 0.8)
        acc.grid(P, col, np.full(U.shape, 0.3), mat, wrap=True)


def cluster_points(P, Nrm, mask, n_clusters, per, spread, seed):
    rng = np.random.default_rng(seed)
    idx = np.nonzero(mask)[0]
    if len(idx) == 0:
        return np.zeros((0, 3)), np.zeros((0, 3))
    out_p, out_n = [], []
    for c in rng.choice(idx, size=min(n_clusters, len(idx)), replace=False):
        d = np.linalg.norm(P[idx] - P[c], axis=1)
        near = idx[d < spread]
        for j in rng.choice(near, size=min(len(near), rng.integers(*per)), replace=False):
            out_p.append(P[j])
            out_n.append(Nrm[j])
    return np.array(out_p), np.array(out_n)


def grid_normals(P, wrap=False):
    if wrap:
        dv = np.roll(P, -1, axis=1) - np.roll(P, 1, axis=1)
    else:
        dv = np.gradient(P, axis=1)
    du = np.gradient(P, axis=0)
    n = np.cross(du, dv)
    return n / (np.linalg.norm(n, axis=-1, keepdims=True) + 1e-12)


def resample(poly, n):
    poly = np.asarray(poly, float)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(poly, axis=0), axis=1))]
    t = np.linspace(0, s[-1], n)
    return np.stack([np.interp(t, s, poly[:, k]) for k in range(poly.shape[1])], 1)


def revolve(prof, sides, radial=None):
    """prof: (n,2) of (r, z) from bottom pole to top pole. Returns P (n, sides, 3), angle grid."""
    a = np.linspace(0, 2 * math.pi, sides, endpoint=False)
    r = prof[:, 0][:, None] * (radial(a)[None] if radial is not None else 1.0)
    P = np.stack([r * np.cos(a)[None], r * np.sin(a)[None], np.repeat(prof[:, 1][:, None], sides, 1)], -1)
    return P, np.repeat(a[None], len(prof), 0)


def rbox(acc, half, r, n, colfn, roughfn, mat, dispfn=None):
    """Rounded box centred at the origin (welded cube-sphere), with optional displacement along normals."""
    half = np.asarray(half, float)
    axes_c = []
    for k in range(3):
        h = half[k]
        nk = max(4, int(n * h / half.max()))
        axes_c.append(np.r_[np.linspace(-h, -h + r, 6)[:-1], np.linspace(-h + r, h - r, nk), np.linspace(h - r, h, 6)[1:]])
    V, F = [], []
    base = 0
    for k in range(3):
        i, j = [a for a in range(3) if a != k]
        for s in (-1, 1):
            ri, rj = (j, i) if s > 0 else (i, j)
            A, B = np.meshgrid(axes_c[ri], axes_c[rj], indexing="ij")
            P = np.zeros(A.shape + (3,))
            P[..., ri], P[..., rj], P[..., k] = A, B, s * half[k]
            if k == 1:
                P = P[:, ::-1]
            rows, cols = A.shape
            idx = np.arange(rows * cols).reshape(rows, cols) + base
            q = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
            V.append(P.reshape(-1, 3))
            F.append(q)
            base += rows * cols
    V = np.concatenate(V)
    F = np.concatenate(F)
    key = np.round(V * 1e5).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inv = inv.reshape(-1)
    V = V[first]
    F = inv[F]
    core = np.clip(V, -(half - r), half - r)
    off = V - core
    nrm = off / (np.linalg.norm(off, axis=1, keepdims=True) + 1e-12)
    V = core + nrm * r
    if dispfn is not None:
        V = V + nrm * dispfn(V, nrm)[:, None]
    # fix winding: each face should point away from the centre
    fc = V[F].mean(1)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 3]] - V[F[:, 0]])
    flip = (fn * fc).sum(1) < 0
    F[flip] = F[flip][:, ::-1]
    add_mesh(acc, V, F, colfn(V, nrm), roughfn(V, nrm), mat)
    return V, nrm


def finish(acc, name, notes, tex, out, collision="hull", mats=None, ao=0.12, two_sided=False, micro=0.0003):
    mats = mats or [vcol_material(f"{name}_a", micro=micro, micro_scale=800),
                    vcol_material(f"{name}_b", micro=0.0001, micro_scale=4000)]
    o = acc.build(name, mats)
    smart_uv(o, 66, 0.002)
    return export_asset(f"Debris_{name}", "Debris", out_root=out, tex=tex, collision=collision, origin="none",
                        material="M_Prop", nanite=True, ao_distance=ao, uv="keep", two_sided=two_sided,
                        notes=notes + " Начало координат — точка актора ASHDebrisActor: ватерлиния на Z=+4 см "
                                      "(FloatOffset -4). Всё ниже — мокрое, в водорослях и морских уточках.")


# ---------------------------------------------------------------- barrel


def build_barrel(out, tex):
    """Closed-head HDPE drum (~60 l) floating on its side, sun-faded on top, fouled below."""
    reset_scene()
    rng = np.random.default_rng(701)
    acc = Acc()
    H, R = 0.60, 0.200
    poly = [(0.0, 0.016), (0.168, 0.016), (0.176, 0.010), (0.182, 0.0), (0.194, 0.0), (0.200, 0.006),
            (0.201, 0.020)]
    zz = np.linspace(0.03, H - 0.03, 140)
    rr = R + 0.0085 * (np.exp(-((zz - 0.21) / 0.011) ** 2) + np.exp(-((zz - H + 0.21) / 0.011) ** 2)) \
        - 0.0025 * (np.exp(-((zz - 0.235) / 0.006) ** 2) + np.exp(-((zz - 0.185) / 0.006) ** 2)
                    + np.exp(-((zz - H + 0.235) / 0.006) ** 2) + np.exp(-((zz - H + 0.185) / 0.006) ** 2))
    poly += list(zip(rr, zz))
    poly += [(0.201, H - 0.020), (0.200, H - 0.006), (0.194, H), (0.182, H), (0.176, H - 0.010), (0.168, H - 0.016),
             (0.0, H - 0.013)]
    prof = resample(poly, 420)
    sides = 192
    P, A = revolve(prof, sides)
    Z = P[..., 2]
    q = np.stack([np.cos(A) * 3, np.sin(A) * 3, Z * 3], -1).reshape(-1, 3)
    dent = value_noise3(q, 1.0, 702, 3).reshape(Z.shape)
    big = -0.012 * np.exp(-(((A - 2.2 + math.pi) % (2 * math.pi) - math.pi) / 0.35) ** 2 - ((Z - 0.42) / 0.07) ** 2)
    side_m = (prof[:, 0] > 0.19)[:, None]
    rad = 1 + (0.006 * dent + big / R) * side_m
    P[..., 0] *= rad
    P[..., 1] *= rad
    # lies on its side: local Z (axis) -> world X, centred; axis 8 cm above the waterline
    M = rot_y(math.pi / 2)
    Pw = (P - np.array([0, 0, H / 2])) @ M.T + np.array([0, 0, WL + 0.08])
    Nw = grid_normals(Pw, wrap=True)
    cen = np.array([0, 0, WL + 0.08])
    outward = ((Nw * (Pw - cen)).sum(-1) > 0)
    Nw = np.where(outward[..., None], Nw, -Nw)
    sun = smooth(-0.1, 0.8, Nw[..., 2])
    scr = (1 - np.abs(value_noise3((Pw * np.array([6, 60, 60])).reshape(-1, 3), 1.0, 703, 2))).reshape(Z.shape) ** 14
    blue = mix((0.035, 0.14, 0.40), (0.05, 0.19, 0.47), 0.5 + 0.5 * value_noise3(Pw.reshape(-1, 3), 3, 704).reshape(Z.shape))
    col = mix(blue, (0.30, 0.45, 0.60), sun * 0.75)
    scr = scr * smooth(0.5, 0.9, np.abs(Nw[..., 2]) + np.abs(Nw[..., 1]))
    col = mix(col, (0.45, 0.55, 0.64), scr * 0.3)
    chalk = sun * smooth(-0.2, 0.6, value_noise3(Pw.reshape(-1, 3), 9, 705, 2).reshape(Z.shape))
    col = mix(col, (0.62, 0.70, 0.76), chalk * 0.35)
    rough = 0.42 + 0.3 * sun + 0.2 * scr
    acc.grid(Pw, col, rough, 0, wrap=True)
    # bungs on the top head: 2" and 3/4", with ribbed caps
    for (rb, ang, size, seed) in ((0.125, 0.3, 0.032, 710), (0.13, 0.3 + math.pi, 0.019, 711)):
        bp = [(0.0, 0.0), (size, 0.0), (size, 0.012), (size * 0.97, 0.014), (size * 0.6, 0.016), (0.0, 0.0165)]
        bpr = resample(bp, 60)
        Pb, Ab = revolve(bpr, 48, radial=lambda a: 1 + 0.03 * (np.cos(a * 12) > 0.3))
        Pb[..., 2] += H - 0.016
        Pb[..., 0] += rb * math.cos(ang)
        Pb[..., 1] += rb * math.sin(ang)
        Pbw = (Pb - np.array([0, 0, H / 2])) @ M.T + np.array([0, 0, WL + 0.08])
        cb = np.broadcast_to(np.array([0.05, 0.17, 0.44]), Pbw.shape).copy()
        cb = mix(cb, (0.30, 0.44, 0.58), smooth(-0.2, 0.6, grid_normals(Pbw, True)[..., 2]) * 0.5)
        acc.grid(Pbw, cb, np.full(Pbw.shape[:2], 0.5), 0, wrap=True)
    foul(acc, 0, seed=706)
    # gooseneck clusters on the submerged belly
    flatP, flatN = Pw.reshape(-1, 3), Nw.reshape(-1, 3)
    mask = (flatP[:, 2] < WL - 0.05) & (flatN[:, 2] < -0.3)
    gp, gn = cluster_points(flatP, flatN, mask, 9, (4, 12), 0.05, 707)
    goosenecks(acc, gp, gn, 708, 1)
    return finish(acc, "barrel", "Пластиковая бочка ~60 л (синий ПНД), плавает на боку: два обруча жёсткости, "
                  "закатанные бортики, две пробки на крышке, вмятины и царапины, выгоревший верх.", tex, out, micro=0.00004)


# ---------------------------------------------------------------- bottle


def build_bottle(out, tex):
    """Flat HDPE bottle (1 l) with a screw cap, sun-yellowed, scuffed and slightly crushed."""
    reset_scene()
    rng = np.random.default_rng(721)
    acc = Acc()
    H = 0.27
    # (z, half-width a, half-depth b, superellipse exponent)
    keys = np.array([
        [0.000, 0.000, 0.000, 3.6], [0.002, 0.040, 0.024, 3.6], [0.006, 0.050, 0.031, 3.6], [0.016, 0.055, 0.035, 3.6],
        [0.170, 0.055, 0.035, 3.6], [0.195, 0.050, 0.033, 3.2], [0.218, 0.034, 0.026, 2.6], [0.232, 0.018, 0.017, 2.1],
        [0.236, 0.0145, 0.0145, 2.0], [0.240, 0.0145, 0.0145, 2.0], [0.2405, 0.0172, 0.0172, 2.0],
        [0.2440, 0.0172, 0.0172, 2.0], [0.2445, 0.0150, 0.0150, 2.0], [0.2450, 0.0172, 0.0172, 2.0],
        [0.2700, 0.0172, 0.0172, 2.0], [0.2712, 0.0160, 0.0160, 2.0], [0.2716, 0.000, 0.000, 2.0]])
    s = np.r_[0, np.cumsum(np.abs(np.diff(keys[:, 0])) + np.abs(np.diff(keys[:, 1])))]
    t = np.linspace(0, s[-1], 360)
    z, a, b, p = (np.interp(t, s, keys[:, k]) for k in range(4))
    sides = 160
    th = np.linspace(0, 2 * math.pi, sides, endpoint=False)
    c, sn = np.cos(th), np.sin(th)
    ex = 2.0 / p[:, None]
    X = a[:, None] * np.sign(c) * np.abs(c) ** ex
    Y = b[:, None] * np.sign(sn) * np.abs(sn) ** ex
    cap = (z > 0.2405)[:, None] & (z < 0.2711)[:, None]
    ribs = cap * 0.0006 * (np.cos(th * 40)[None] > 0)
    rr = np.hypot(X, Y) + 1e-9
    X = X * (1 + ribs / rr)
    Y = Y * (1 + ribs / rr)
    Z = np.repeat(z[:, None], sides, 1)
    P = np.stack([X, Y, Z], -1)
    body = (z < 0.236)[:, None]
    q = np.stack([X * 8, Y * 8, Z * 8], -1).reshape(-1, 3)
    nrm = grid_normals(P, wrap=True)
    nrm = np.where(((nrm[..., 0] * X + nrm[..., 1] * Y) < 0)[..., None], -nrm, nrm)
    dent = (0.0018 * value_noise3(q, 1.0, 722, 3).reshape(Z.shape)
            - 0.007 * np.exp(-((X - 0.02) / 0.025) ** 2 - ((Z - 0.11) / 0.035) ** 2) * (Y > 0)
            - 0.004 * np.exp(-((X + 0.03) / 0.02) ** 2 - ((Z - 0.06) / 0.03) ** 2) * (Y < 0)) * body * smooth(0.0, 0.02, Z)
    P = P + nrm * dent[..., None]
    # colours: yellowed white body, ghost of a peeled label, faded red cap
    label = (Z > 0.04) & (Z < 0.15) & (Y > 0.0)
    nz = value_noise3(P.reshape(-1, 3), 7, 723, 3).reshape(Z.shape)
    col = mix((0.80, 0.77, 0.66), (0.70, 0.66, 0.53), 0.5 + 0.5 * nz)
    glue = label & (value_noise3(P.reshape(-1, 3), 14, 724, 2).reshape(Z.shape) > -0.1)
    col = np.where(glue[..., None], mix(col, (0.62, 0.58, 0.48), 0.6), col)
    col = mix(col, (0.86, 0.84, 0.76), smooth(0.4, 1.0, nz)[..., None] * 0.3)
    scr = (1 - np.abs(value_noise3((P * np.array([40, 40, 4])).reshape(-1, 3), 1.0, 725, 2))).reshape(Z.shape) ** 12
    col = mix(col, (0.90, 0.88, 0.82), scr * 0.2)
    col = np.where(cap[..., None], mix((0.62, 0.14, 0.10), (0.78, 0.40, 0.32), 0.4 + 0.3 * nz[..., None]), col)
    rough = np.where(glue, 0.85, 0.5) + 0.2 * scr
    rough = np.where(cap, 0.6, rough)
    # lies on its broad side: local Z -> X, local X -> Y, local Y -> Z
    M = np.array([[0, 0, 1.0], [1, 0, 0], [0, 1, 0]])
    Pw = (P - np.array([0, 0, H / 2])) @ M.T + np.array([0, 0, WL + 0.018])
    acc.grid(Pw, col, rough, 0, wrap=True)
    foul(acc, 0, seed=726, strength=0.8)
    return finish(acc, "bottle", "Плоская пластиковая бутылка ~1 л (ПНД) с красной винтовой крышкой: пожелтевшая, "
                  "с остатками клея от этикетки, царапинами и двумя вмятинами; плавает на широкой стороне.", tex, out,
                  ao=0.04, micro=0.00003)


# ---------------------------------------------------------------- crate


def build_crate(out, tex):
    """Slatted wooden crate 60x40x36 cm, nailed, grey-weathered, one lid slat broken, rope handle."""
    reset_scene()
    rng = np.random.default_rng(741)
    acc = Acc()
    Lx, Ly, Hz = 0.60, 0.40, 0.36
    zb = WL - 0.22            # floats low: about 22 cm under, 14 cm out
    T = 0.016
    sub_list = []

    def slat(L, W, seed, R, t):
        s = Acc()
        plank(s, L, W, T, seed, 0, cols=10)
        sub_list.append((s, R, t))

    Rx = np.eye(3)
    Rv = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0.0]])      # plank top normal -> -Y (long sides)
    # long sides: 3 slats each with gaps
    for side, sgn in ((0, -1), (1, 1)):
        Rs = Rv if sgn < 0 else np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0.0]])
        for k in range(3):
            zc = zb + 0.055 + k * 0.125
            slat(Lx - 0.002, 0.095, 742 + side * 3 + k, Rs, np.array([0, sgn * Ly / 2, zc]))
    # ends: 3 slats along Y
    for side, sgn in ((0, -1), (1, 1)):
        Rs = np.array([[0, 0, sgn], [1, 0, 0], [0, sgn, 0.0]])
        for k in range(3):
            zc = zb + 0.055 + k * 0.125
            slat(Ly - 2 * T - 0.002, 0.095, 750 + side * 3 + k, Rs, np.array([sgn * Lx / 2, 0, zc]))
    # bottom (top normal -Z) and lid: 4 slats along X
    for k in range(4):
        y = -Ly / 2 + 0.05 + k * (Ly - 0.1) / 3
        slat(Lx - 0.004, 0.085, 760 + k, np.diag([1.0, -1.0, -1.0]), np.array([0, y, zb]))
    for k in range(4):
        y = -Ly / 2 + 0.05 + k * (Ly - 0.1) / 3
        if k == 2:
            # broken lid slat: two short pieces, one lifted
            slat(0.22, 0.085, 770, np.eye(3), np.array([-Lx / 2 + 0.11, y, zb + Hz + T]))
            slat(0.17, 0.085, 771, rot_y(-0.18), np.array([Lx / 2 - 0.10, y, zb + Hz + T + 0.018]))
            continue
        slat(Lx - 0.004, 0.085, 772 + k, rot_z(rng.normal(0, 0.01)), np.array([0, y, zb + Hz + T]))
    for s, R, t in sub_list:
        merge(acc, s, R, t)
    # corner posts 4x4 cm inside the box
    for sx in (-1, 1):
        for sy in (-1, 1):
            s = Acc()
            plank(s, Hz - 0.01, 0.04, 0.04, 780 + sx + 2 * sy, 0, cols=8)
            merge(acc, s, np.array([[0, 0, 1.0], [0, 1, 0], [-1, 0, 0]]) @ np.eye(3),
                  np.array([sx * (Lx / 2 - T) + (0.04 if sx < 0 else 0.0), sy * (Ly / 2 - T - 0.02), zb + Hz / 2]))
    # grey weathering and rust streaks under nail heads
    for i in range(len(acc.v)):
        v = acc.v[i]
        g = smooth(-0.3, 0.7, value_noise3(v, 4, 790, 2))
        c = np.asarray(acc.c[i]).reshape(-1, 3)
        c = mix(c, (0.56, 0.54, 0.50), (0.45 + 0.35 * g)[:, None])
        acc.c[i] = c
    # nail heads: four per slat end, dark iron with rust halo baked in colour
    nails = []
    for k in range(3):
        zc = zb + 0.055 + k * 0.125
        for sx in (-1, 1):
            for sy in (-1, 1):
                for dz in (-0.025, 0.025):
                    nails.append((np.array([sx * (Lx / 2 - T - 0.02), sy * (Ly / 2 + 0.0005), zc + dz]), np.array([0, sy, 0.0])))
    for sx in (-1, 1):
        for k in range(4):
            y = -Ly / 2 + 0.05 + k * (Ly - 0.1) / 3
            if k == 2:
                continue
            for dy in (-0.022, 0.022):
                nails.append((np.array([sx * (Lx / 2 - T - 0.02), y + dy, zb + Hz + T + 0.0005]), np.array([0, 0, 1.0])))
    for p, n in nails:
        s = Acc()
        a = np.linspace(0, 2 * math.pi, 10, endpoint=False)
        ring = np.stack([np.cos(a), np.sin(a), np.zeros_like(a)], 1)
        Pn = np.stack([ring * 0.0 + [0, 0, 0.0016], ring * 0.0036 + [0, 0, 0.0012], ring * 0.0042 + [0, 0, 0.0], ring * 0.0042 - [0, 0, 0.002]], 0)
        cn = np.array([0.20, 0.13, 0.08])[None, None] * np.ones((4, 10, 1))
        cn[0] = (0.30, 0.16, 0.08)
        s.grid(Pn[::-1], cn[::-1], np.full((4, 10), 0.8), 0, wrap=True)
        z_ = n / np.linalg.norm(n)
        x_ = np.cross([0, 0, 1.0] if abs(z_[2]) < 0.9 else [1.0, 0, 0], z_)
        x_ /= np.linalg.norm(x_)
        y_ = np.cross(z_, x_)
        merge(acc, s, np.stack([x_, y_, z_], 1), p)
    # rust halos around nails on the wood colour
    npos = np.array([p for p, _ in nails])
    from scipy.spatial import cKDTree
    tree = cKDTree(npos)
    for i in range(len(acc.v)):
        d, _ = tree.query(acc.v[i])
        acc.c[i] = mix(acc.c[i], (0.36, 0.20, 0.10), (np.exp(-(d / 0.007) ** 2) * 0.6)[:, None])
        streak = np.zeros(len(d))
        acc.c[i] = mix(acc.c[i], (0.40, 0.24, 0.13), streak[:, None])
    start = 0
    foul(acc, start, seed=792)
    # rope handle on one end: a loop through two drilled holes
    t = np.linspace(0, 1, 200)
    loop = np.stack([np.full_like(t, Lx / 2 + 0.012 + 0.03 * np.sin(math.pi * t)),
                     -0.07 + 0.14 * t, zb + 0.30 - 0.06 * np.sin(math.pi * t) ** 1.5], 1)
    sub = Acc()
    for ply in range(3):
        ph = t * 34 + ply * 2 * math.pi / 3
        T_, N_, B_ = frames(loop)
        pts = loop + (N_ * np.cos(ph)[:, None] + B_ * np.sin(ph)[:, None]) * 0.0035
        sub.tube(pts, np.full(len(t), 0.0034), lambda P, s: mix((0.52, 0.45, 0.32), (0.40, 0.34, 0.23),
                 0.5 + 0.5 * value_noise3(P, 700, 793 + ply)[:, None]), 0.85, 1, sides=7)
    merge(acc, sub)
    # fouling clusters under the bottom
    allv = np.concatenate(acc.v)
    mask = allv[:, 2] < zb + 0.002
    gp, gn = cluster_points(allv, np.tile([0, 0, -1.0], (len(allv), 1)), mask, 6, (3, 9), 0.04, 794)
    goosenecks(acc, gp, gn, 795, 1)
    return finish(acc, "crate", "Деревянный решётчатый ящик 60×40×36 см: рейки с зазорами, угловые бруски, "
                  "гвозди с ржавыми ореолами, сломанная рейка крышки, верёвочная ручка; посеревшее дерево, "
                  "сидит в воде глубоко.", tex, out, ao=0.1)


# ---------------------------------------------------------------- plank


def build_plank(out, tex):
    """Ship plank 1.4 m with a splintered break at one end and bent rusty nails at the other."""
    reset_scene()
    rng = np.random.default_rng(811)
    acc = Acc()
    L, W, T = 1.4, 0.19, 0.035
    sub = Acc()
    plank(sub, L, W, T, 812, 0, rows=420, cols=40)
    # splintered end at +X: jagged, per-Y break length
    knots = np.r_[-W / 2, np.sort(rng.uniform(-W / 2, W / 2, 7)), W / 2]
    teeth = rng.uniform(0.0, 0.16, len(knots))
    teeth[::2] *= 0.35
    for i, v in enumerate(sub.v):
        y = v[:, 1]
        cut = np.interp(y, knots, teeth)
        x = v[:, 0]
        f = (x + L / 2) / L
        v = v.copy()
        v[:, 0] = -L / 2 + f * (L - cut)
        # splinters taper in thickness near the break
        tip = smooth(0.85, 1.0, f) * (cut > 0.03)
        v[:, 2] = v[:, 2] * (1 - 0.5 * tip) - 0.004 * tip
        sub.v[i] = v
        c = np.asarray(sub.c[i]).reshape(-1, 3)
        sub.c[i] = mix(c, (0.70, 0.58, 0.42), smooth(0.97, 1.0, f)[:, None] * 0.7)
    merge(acc, sub, rot_z(0.0), np.array([0, 0, WL + 0.014]))
    for i in range(len(acc.v)):
        g = smooth(-0.3, 0.7, value_noise3(acc.v[i], 3, 813, 2))
        acc.c[i] = mix(acc.c[i], (0.55, 0.53, 0.49), (0.4 + 0.4 * g)[:, None])
    foul(acc, 0, seed=814)
    # bent rusty nails sticking out of the intact end
    for k, (x, y) in enumerate(((-L / 2 + 0.03, -0.05), (-L / 2 + 0.035, 0.055))):
        n = 40
        t = np.linspace(0, 1, n)
        h = rng.uniform(0.04, 0.06)
        bendp = rng.uniform(0.4, 0.7)
        dirb = rng.normal(0, 1, 2)
        dirb /= np.linalg.norm(dirb)
        up = np.clip(t, 0, bendp) * h
        over = np.clip(t - bendp, 0, None) * h
        pts = np.stack([x + over * dirb[0], y + over * dirb[1], WL + 0.014 - 0.01 + up], 1)
        col = lambda P, s: mix((0.30, 0.15, 0.07), (0.45, 0.24, 0.10),  # noqa: E731
                               0.5 + 0.5 * value_noise3(P, 400, 815 + k)[:, None])
        acc.tube(pts, np.full(n, 0.0019), col, 0.85, 0, sides=10)
        a = np.linspace(0, 2 * math.pi, 12, endpoint=False)
        ring = np.stack([np.cos(a), np.sin(a), np.zeros_like(a)], 1)
        base = pts[0] + [0, 0, 0.01]
        Ph = np.stack([base + ring * 0.0 + [0, 0, 0.0], base + ring * 0.0045, base + ring * 0.0045 + [0, 0, 0.001],
                       base + ring * 0.0 + [0, 0, 0.0014]], 0)
        acc.grid(Ph[::-1], np.full((4, 12, 3), (0.28, 0.15, 0.08)), np.full((4, 12), 0.85), 0, wrap=True)
    allv = np.concatenate(acc.v)
    mask = (allv[:, 2] < WL + 0.014 - T + 0.002)
    gp, gn = cluster_points(allv, np.tile([0, 0, -1.0], (len(allv), 1)), mask, 5, (2, 7), 0.05, 816)
    goosenecks(acc, gp, gn, 817, 1, scale=0.9)
    return finish(acc, "plank", "Корабельная доска 1,4 м: расщеплённый излом с щепой на одном конце, два гнутых "
                  "ржавых гвоздя на другом, посеревшее дерево, снизу водоросли и уточки.", tex, out, ao=0.06)


# ---------------------------------------------------------------- driftlog


def build_driftlog(out, tex):
    """Sea-worn log 1.7 m: silver-grey bleached wood, bark scraps, broken branch stubs, fouled underside."""
    reset_scene()
    rng = np.random.default_rng(831)
    acc = Acc()
    L = 1.7
    sub = Acc()
    C, rad = stick(sub, L, 0.125, 0.085, 832, 0, wobble=0.03, sides=56, rows=500)
    stubs = []
    for k, (s, ang, ln) in enumerate(((0.35, 1.2, 0.16), (0.62, -2.0, 0.10), (0.82, 0.4, 0.22))):
        st = Acc()
        r0 = np.interp(s * L, C[:, 0], rad) * 0.42
        stick(st, ln, r0, r0 * 0.75, 840 + k, 0, wobble=0.005, sides=24, rows=80)
        d = np.array([0.55, math.cos(ang), math.sin(ang)])
        d /= np.linalg.norm(d)
        x_ = d
        y_ = np.cross([0, 0, 1.0], x_)
        y_ /= np.linalg.norm(y_)
        z_ = np.cross(x_, y_)
        base = C[int(s * (len(C) - 1))] + np.array([0, math.cos(ang), math.sin(ang)]) * np.interp(s * L, C[:, 0], rad) * 0.6
        merge(sub, st, np.stack([x_, y_, z_], 1), base)
    # bleach: sun-silvered wood, keep scraps of dark bark, worn smooth
    for i in range(len(sub.v)):
        v = sub.v[i]
        c = np.asarray(sub.c[i]).reshape(-1, 3)
        lum = c.mean(1)
        bark = lum < 0.30
        va = v * np.array([1.0, 14.0, 14.0])
        grain = value_noise3(va, 4, 833, 3)
        grey = mix((0.66, 0.64, 0.59), (0.47, 0.45, 0.41), smooth(-0.6, 0.6, grain))
        crack = (1 - np.abs(value_noise3(v * np.array([1.0, 9.0, 9.0]), 3, 838, 2))) ** 18
        grey = mix(grey, (0.20, 0.18, 0.16), crack * 0.8)
        keep = bark & (value_noise3(v, 9, 834, 2) > 0.42)
        c = np.where(keep[:, None], c * 0.8, mix(grey, c, 0.12))
        sub.c[i] = c
    # centre the log, axis on the waterline (half sunk)
    merge(acc, sub, rot_z(0.05), np.array([-L / 2, 0, WL]))
    foul(acc, 0, seed=835)
    allv = np.concatenate(acc.v)
    cen = np.array([0, 0, WL])
    nrm = allv - cen
    nrm[:, 0] = 0
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
    mask = (allv[:, 2] < WL - 0.06) & (np.abs(allv[:, 0]) < L / 2 - 0.05)
    gp, gn = cluster_points(allv, nrm, mask, 12, (4, 14), 0.06, 836)
    goosenecks(acc, gp, gn, 837, 1)
    return finish(acc, "driftlog", "Плавник-бревно 1,7 м: выбеленная солнцем серебристая древесина, клочья тёмной "
                  "коры, три обломанных сучка, полузатоплено; снизу водоросли и гроздья морских уточек.", tex, out)


# ---------------------------------------------------------------- leaves


def frond(acc, rng, base, yaw, L, dry, mat_leaf, mat_rib, seed):
    """Fallen coconut frond fragment floating flat: rachis + V-folded leaflets."""
    n = 120
    t = np.linspace(0, 1, n)
    d = np.array([math.cos(yaw), math.sin(yaw), 0.0])
    sdir = np.array([-d[1], d[0], 0.0])
    curve_ = rng.normal(0, 0.12)
    C = base[None] + d[None] * (t * L)[:, None] + sdir[None] * (curve_ * (t * L) ** 2)[:, None]
    C[:, 2] = WL + 0.006 + 0.008 * np.sin(t * 7 + seed)
    rr = (0.022 * (1 - t) ** 0.8 + 0.004) * np.sqrt(np.clip(t * 60, 0, 1))
    acc.tube(C, rr, lambda P, s: mix(mix((0.62, 0.58, 0.30), (0.52, 0.40, 0.24), dry), (0.42, 0.30, 0.18), s[:, None] * 0.4),
             0.6, mat_rib, sides=10, radial=lambda a: 1 + 0.25 * np.cos(a) ** 2)
    T, _, _ = frames(C)
    k = 0
    for s0 in np.arange(0.06, 0.98, 0.028):
        i = int(s0 * (n - 1))
        for sgn in (-1, 1):
            k += 1
            if rng.random() < 0.18:
                continue
            tang = T[i]
            side = np.cross([0, 0, 1.0], tang)
            side /= np.linalg.norm(side)
            ang = math.radians(rng.uniform(48, 64))
            ld = tang * math.cos(ang) + sgn * side * math.sin(ang)
            ll = (0.62 - 0.4 * s0) * rng.uniform(0.85, 1.1)
            if rng.random() < 0.15:
                ll *= rng.uniform(0.3, 0.6)       # torn leaflet
            W = 0.034 * (1 - 0.4 * s0)
            S, U = np.meshgrid(np.linspace(0, 1, 18), np.linspace(-1, 1, 5), indexing="ij")
            w = W * np.sin(np.clip(S * 4, 0, 1) * math.pi / 2) * (1 - S) ** 0.5
            perp = np.cross([0, 0, 1.0], ld)
            perp /= np.linalg.norm(perp)
            bow = rng.normal(0, 0.05) * (S * ll) ** 2
            P = (C[i][None, None] + ld[None, None] * (S * ll)[..., None] + perp[None, None] * (U * w + bow)[..., None])
            P[..., 2] = WL + 0.004 + np.abs(U) * w * 0.45 + 0.006 * np.sin(S * 5 + k) - 0.012 * S ** 3 + rng.normal(0, 0.002)
            ageing = np.clip(dry + rng.normal(0, 0.15), 0, 1)
            col = mix(mix((0.38, 0.46, 0.14), (0.62, 0.56, 0.26), ageing), (0.50, 0.36, 0.20), smooth(0.6, 1.0, S)[..., None] * (0.4 + 0.6 * ageing))
            col = mix(col, (0.70, 0.66, 0.36), (np.abs(U) < 0.1)[..., None] * 0.3)
            acc.grid(P, col, np.full(S.shape, 0.55), mat_leaf)


def build_leaves(out, tex):
    """Floating mat of fallen coconut frond pieces and loose leaflets."""
    reset_scene()
    rng = np.random.default_rng(851)
    acc = Acc()
    frond(acc, rng, np.array([-0.55, -0.12, 0]), 0.12, 1.15, 0.25, 0, 1, 852)
    frond(acc, rng, np.array([-0.35, 0.30, 0]), -0.45, 0.85, 0.75, 0, 1, 853)
    frond(acc, rng, np.array([0.25, -0.35, 0]), 1.9, 0.55, 0.5, 0, 1, 854)
    foul(acc, 0, seed=855, strength=0.6)
    return finish(acc, "leaves", "Плавучий ворох пальмовых листьев ~1,4 м: три обломка вайи кокосовой пальмы "
                  "с V-сложенными листочками, часть порвана, от зелёных до сухих бурых. Двусторонний.", tex, out,
                  two_sided=True, ao=0.05)


# ---------------------------------------------------------------- scrap


def build_scrap(out, tex):
    """Junk raft: eroded polystyrene float with a rusty corrugated sheet and tangled rope on it."""
    reset_scene()
    rng = np.random.default_rng(871)
    acc = Acc()
    half = np.array([0.27, 0.19, 0.08])
    zc = WL + 0.08 - 0.03          # polystyrene floats very high: only ~3 cm under
    def eps_col(V, N):
        n1 = value_noise3(V, 9, 872, 3)
        c = mix((0.86, 0.84, 0.76), (0.74, 0.70, 0.58), smooth(-0.4, 0.6, n1))
        beads = (np.abs(value_noise3(V, 400, 873, 1)) < 0.08)
        c = mix(c, (0.92, 0.91, 0.86), beads[:, None] * 0.4)
        return c

    def eps_disp(V, N):
        bite = np.clip(value_noise3(V, 4, 874, 3) - 0.05, 0, None)
        edge = smooth(0.6, 1.0, np.abs(N).max(1) * 0 + (np.abs(V) / half).max(1) * 0 + 1 - np.abs(N).max(1) + 0.6)
        chunk = np.clip(value_noise3(V, 11, 886, 2) - 0.1, 0, None)
        return -0.05 * bite - 0.02 * chunk * edge - 0.0015 * (np.abs(value_noise3(V, 300, 875, 1)) < 0.25) + 0.002 * value_noise3(V, 40, 876, 2)

    rbox(acc, half, 0.025, 90, eps_col, lambda V, N: np.full(len(V), 0.88), 0, dispfn=eps_disp)
    for v in acc.v:
        v += np.array([0, 0, zc])
    # corrugated sheet lying over the float, bent and torn
    nx, ny = 160, 120
    x = np.linspace(-0.26, 0.26, nx)
    y = np.linspace(-0.2, 0.2, ny)
    X, Y = np.meshgrid(x, y, indexing="ij")
    pitch = 0.076
    Zs = 0.009 * np.sin(Y * 2 * math.pi / pitch) + 0.06 * (X / 0.26) ** 2 * (X > 0) - 0.02 * np.abs(Y / 0.2) ** 2
    Zs += 0.004 * value_noise3(np.stack([X, Y, Zs], -1).reshape(-1, 3), 6, 877, 2).reshape(X.shape)
    edge = np.minimum(np.minimum(X + 0.26, 0.26 - X), np.minimum(Y + 0.2, 0.2 - Y))
    jag = 0.03 * (0.5 + 0.5 * value_noise3(np.stack([X, Y, X * 0], -1).reshape(-1, 3), 25, 878, 2).reshape(X.shape))
    holes = value_noise3(np.stack([X, Y, X * 0 + 1], -1).reshape(-1, 3), 9, 879, 3).reshape(X.shape) > 0.42
    keep = (edge > jag) & ~holes
    keepq = keep[:-1, :-1] & keep[1:, :-1] & keep[:-1, 1:] & keep[1:, 1:]
    rot = np.array([[math.cos(0.3), -math.sin(0.3), 0], [math.sin(0.3), math.cos(0.3), 0], [0, 0, 1]])
    Ptop = np.stack([X, Y, Zs], -1) @ rot.T + np.array([0.03, 0.02, zc + half[2] + 0.012])
    rust_n = value_noise3(Ptop.reshape(-1, 3), 12, 880, 3).reshape(X.shape)
    galv = smooth(0.1, 0.5, rust_n)
    rim = smooth(0.06, 0.0, edge - jag) + smooth(0.6, 0.35, rust_n) * 0.0
    col = mix((0.42, 0.20, 0.09), (0.26, 0.12, 0.06), smooth(-0.6, 0.6, value_noise3(Ptop.reshape(-1, 3), 60, 881, 2).reshape(X.shape)))
    col = mix(col, (0.55, 0.55, 0.52), galv[..., None] * 0.8)
    col = mix(col, (0.55, 0.30, 0.12), rim[..., None] * 0.6)
    rough = 0.85 - 0.35 * galv
    acc.grid(Ptop, col, rough, 0, keep=keepq.reshape(-1))
    Pbot = Ptop - np.array([0, 0, 0.0012])
    acc.grid(Pbot[:, ::-1], col[:, ::-1] * 0.8, rough[:, ::-1], 0, keep=keepq[:, ::-1].reshape(-1))
    # tangled rope: a few loops lying across
    t = np.linspace(0, 1, 600)
    path = np.stack([-0.3 + 0.55 * t + 0.06 * np.sin(t * 19), -0.12 + 0.1 * np.sin(t * 7) + 0.05 * np.cos(t * 23),
                     np.zeros_like(t)], 1)
    top_z = zc + half[2]
    sheet_h = np.interp(path[:, 0], [-0.3, -0.2, 0.25, 0.3], [0.0, 0.03, 0.04, 0.0])
    path[:, 2] = np.where(np.abs(path[:, 0]) < 0.27, top_z + 0.006 + sheet_h, WL + 0.002) + 0.006 * np.sin(t * 31)
    tail = np.stack([np.linspace(-0.3, -0.62, 120), np.linspace(path[0, 1], path[0, 1] - 0.15, 120) + 0.03 * np.sin(np.linspace(0, 9, 120)),
                     WL - 0.004 + 0.003 * np.sin(np.linspace(0, 13, 120))], 1)[::-1]
    path = np.concatenate([tail, path], 0)
    for ply in range(3):
        tt = np.linspace(0, 1, len(path))
        ph = tt * 260 + ply * 2 * math.pi / 3
        T_, N_, B_ = frames(path)
        pts = path + (N_ * np.cos(ph)[:, None] + B_ * np.sin(ph)[:, None]) * 0.0042
        acc.tube(pts, np.full(len(path), 0.0042), lambda P, s: mix((0.10, 0.36, 0.30), (0.08, 0.26, 0.22),
                 0.5 + 0.5 * value_noise3(P, 600, 882 + ply)[:, None]), 0.7, 1, sides=7)
    foul(acc, 0, seed=883)
    allv = np.concatenate(acc.v[:1])
    mask = allv[:, 2] < zc - half[2] + 0.004
    gp, gn = cluster_points(allv, np.tile([0, 0, -1.0], (len(allv), 1)), mask, 5, (3, 9), 0.05, 884)
    goosenecks(acc, gp, gn, 885, 1, scale=0.9)
    return finish(acc, "scrap", "Плавучий мусор ~60 см: изъеденный морем блок пенопласта, на нём рваный ржавый лист "
                  "профнастила с дырами и остатками цинка, спутанная зелёная капроновая верёвка свисает в воду.",
                  tex, out, ao=0.08)


# ---------------------------------------------------------------- hook


def build_hook(out, tex):
    """Improvised three-prong grapple: wooden shaft, bent rusty rebar prongs lashed on, rope eye on top."""
    reset_scene()
    rng = np.random.default_rng(901)
    acc = Acc()
    top = -0.12                     # rope end is the origin; the shaft top sits 12 cm below it
    Mz = np.array([[0, 0, 1.0], [0, 1, 0], [-1, 0, 0]])   # stick +X -> world -Z
    sub = Acc()
    stick(sub, 0.34, 0.017, 0.019, 902, 0, wobble=0.002, sides=36, rows=220)
    merge(acc, sub, Mz, np.array([0, 0, top]))
    for k in range(3):
        ph = 2 * math.pi * k / 3 + rng.normal(0, 0.05)
        e = np.array([math.cos(ph), math.sin(ph), 0.0])
        zs = np.linspace(top - 0.18, top - 0.34, 40)[:-1]
        straight = np.stack([0.0215 + 0 * zs, zs], 1)
        th = np.linspace(math.pi, 2 * math.pi + rng.uniform(0.5, 0.75), 120)
        Rb = rng.uniform(0.064, 0.074)
        arc = np.stack([0.0215 + Rb + Rb * np.cos(th), top - 0.34 + Rb * np.sin(th)], 1)
        rz = np.concatenate([straight, arc], 0)
        pts = rz[:, 0][:, None] * e[None] + np.array([0, 0, 1.0])[None] * rz[:, 1][:, None]
        pts += np.cross([0, 0, 1.0], e)[None] * 0.0008 * np.sin(np.linspace(0, 9, len(pts)))[:, None]
        n = len(pts)
        s = np.linspace(0, 1, n)
        rr = 0.0058 * np.where(s > 0.86, np.clip((1 - s) / 0.14, 0.06, 1) ** 0.8, 1.0)
        def rust(P, s_, seed=903 + k):
            n1 = value_noise3(P, 120, seed, 3)
            c = mix((0.36, 0.17, 0.07), (0.22, 0.10, 0.05), smooth(-0.5, 0.5, n1))
            paint = smooth(0.25, 0.45, value_noise3(P, 40, seed + 10, 2))
            c = mix(c, (0.07, 0.07, 0.07), paint * 0.85)
            tipc = smooth(0.9, 1.0, s_)
            return mix(c, (0.48, 0.45, 0.42), tipc * 0.6)
        ridge = lambda a: 1 + 0.06 * (np.cos(a * 2) > 0.6)  # noqa: E731  rebar ribs
        acc.tube(pts, rr, rust, 0.75, 0, sides=14, radial=ridge)
    # lashings: prongs to the shaft, two bands
    for z0, z1, seed in ((top - 0.30, top - 0.235, 920), (top - 0.215, top - 0.19, 921)):
        sub = Acc()
        lashing(sub, 0.0, z0 - z1 if False else (z1 - z0), 0.0275, 9 if z1 - z0 > 0.04 else 5, seed, 1, ply_r=0.0026)
        merge(acc, sub, np.array([[0, 0, -1.0], [0, 1, 0], [1, 0, 0]]), np.array([0, 0, z0]))
    sub = Acc()
    lashing(sub, 0.0, 0.035, 0.0185, 6, 922, 1, ply_r=0.0026)
    merge(acc, sub, np.array([[0, 0, -1.0], [0, 1, 0], [1, 0, 0]]), np.array([0, 0, top - 0.045]))
    # rope: from the top lashing up to the origin, three-strand twist
    t = np.linspace(0, 1, 160)
    path = np.stack([0.021 * np.cos(t * 2.4) * (1 - t) + 0.004 * t, 0.021 * np.sin(t * 2.4) * (1 - t),
                     top - 0.03 + (0.03 - top) * t ** 0.9 - 0.0 * t], 1)
    path[-1] = [0, 0, 0.0]
    T_, N_, B_ = frames(path)
    for ply in range(3):
        ph = t * 70 + ply * 2 * math.pi / 3
        pp = path + (N_ * np.cos(ph)[:, None] + B_ * np.sin(ph)[:, None]) * 0.0038
        acc.tube(pp, np.full(len(t), 0.0036), lambda P, s_, pl=ply: mix((0.60, 0.52, 0.36), (0.46, 0.38, 0.25),
                 0.5 + 0.5 * value_noise3(P, 700, 930 + pl)), 0.85, 1, sides=7)
    o = acc.build("hook", [vcol_material("hook_a", micro=0.0002, micro_scale=900),
                           vcol_material("hook_b", micro=0.0001, micro_scale=4000)])
    smart_uv(o, 66, 0.002)
    return export_asset("Hook_A", "Items", out_root=out, tex=tex, collision="none", origin="none",
                        material="M_Prop", nanite=True, ao_distance=0.05, uv="keep",
                        sockets={"Rope": [0, 0, 0], "Grip": [0, 0, -0.14]},
                        notes="Самодельный крюк-кошка ~55 см: деревянное древко, три загнутых ржавых прута арматуры "
                              "с остатками чёрной краски, примотаны верёвкой. Начало координат — конец верёвки "
                              "(сюда крепится CableComponent, сокет Rope), крюк висит вниз по -Z. Сокет Grip — хват в руке.")


BUILDERS = {
    "Debris_barrel": build_barrel,
    "Debris_bottle": build_bottle,
    "Debris_crate": build_crate,
    "Debris_plank": build_plank,
    "Debris_driftlog": build_driftlog,
    "Debris_leaves": build_leaves,
    "Debris_scrap": build_scrap,
    "Hook_A": build_hook,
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
