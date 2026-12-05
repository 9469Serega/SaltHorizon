"""Salt Horizon — survival stations and build objects for U3 (T58).

    python tools/blender/ue/stations_real.py [--out SourceArt/Models] [--tex 2048] [names...]

Pieces of Data/BuildPieces.json with Slot "Object". ASHRaft / ASHBuildable place the mesh at the
actor origin (cell centre + Offset, floor at Z=0, yaw), so every mesh here has its origin at the
bottom centre on the floor plane, X forward, and stays inside the piece's SizeCm box.

Everything is built the way a castaway would make it, from the island's materials: hand-split
boards and poles lashed with three-strand coir rope, beach stones, fired clay, salvaged sail
cloth and scrap metal. Wood carries real grain (metric UVs for the shader), weathering greys the
up-facing surfaces, soot and char where fire touches.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402,F401
import numpy as np  # noqa: E402

from hero_lib import frames, reset_scene  # noqa: E402
from reef_real import set_scalar, smooth, value_noise3  # noqa: E402
from ue_export import export_asset  # noqa: E402
from wreck_real import WAcc, mix, unit, wrap_faces, wreck_material  # noqa: E402

TAU = 2 * math.pi

# ====================================================================== colour functions
# colfn(V, N, seed, aux) -> (colour (n,3) sRGB, roughness (n,), bare (n,))
# bare = 1: the shader adds wood grain; bare = 0: a fine crusty micro relief instead.

WOOD = np.array([0.50, 0.41, 0.30])
DRIFT = np.array([0.60, 0.57, 0.52])
ROPE = np.array([0.60, 0.48, 0.31])
CLOTH = np.array([0.74, 0.69, 0.58])


def n3(V, s, seed, o=3):
    return value_noise3(np.asarray(V, float).reshape(-1, 3), s, seed, o)


def wood_col(base=WOOD, silver=0.45, rough=0.74, var=0.22):
    base = np.asarray(base, float)

    def f(V, N, seed, aux=None):
        n1 = n3(V, 2.2, seed)
        n2 = n3(V, 11.0, seed + 1, 2)
        col = base[None] * (1 + var * n1)[:, None]
        up = smooth(-0.1, 0.9, N[:, 2])
        col = mix(col, DRIFT, silver * up * smooth(-0.4, 0.4, n2))
        r = rough + 0.08 * n1 + 0.06 * up
        return col, r, np.ones(len(V))
    return f


def stone_col(kind="coral"):
    def f(V, N, seed, aux=None):
        n1 = n3(V, 6.0, seed)
        n2 = n3(V, 22.0, seed + 1, 3)
        if kind == "coral":
            col = mix((0.70, 0.67, 0.59), (0.55, 0.52, 0.45), smooth(-0.5, 0.5, n1))
            col = mix(col, (0.80, 0.78, 0.72), smooth(0.2, 0.6, n2) * 0.6)
            col = mix(col, (0.42, 0.39, 0.33), smooth(-0.2, -0.6, n2) * 0.5)      # pits
        else:                                                                     # basalt beach cobble
            col = mix((0.46, 0.45, 0.42), (0.36, 0.35, 0.33), smooth(-0.5, 0.5, n1))
            col = mix(col, (0.58, 0.56, 0.52), smooth(0.3, 0.7, n2) * 0.5)
        return col, 0.80 + 0.08 * n2, np.zeros(len(V))
    return f


def rope_col(base=ROPE):
    base = np.asarray(base, float)

    def f(V, N, seed, aux=None):
        g = aux["groove"] if aux and "groove" in aux else np.zeros(len(V))
        n1 = n3(V, 30.0, seed, 2)
        col = base[None] * (1 + 0.15 * n1)[:, None]
        col = mix(col, base * 0.45, g)
        return col, 0.9 - 0.05 * n1, np.zeros(len(V))
    return f


def clay_col(base=(0.62, 0.40, 0.27), soot=None):
    base = np.asarray(base, float)

    def f(V, N, seed, aux=None):
        n1 = n3(V, 5.0, seed)
        n2 = n3(V, 30.0, seed + 1, 2)
        col = base[None] * (1 + 0.14 * n1 + 0.05 * n2)[:, None]
        col = mix(col, (0.30, 0.22, 0.16), smooth(0.25, 0.6, n1) * 0.35)        # fire clouds
        if soot is not None:
            col = mix(col, (0.06, 0.055, 0.05), soot(V, N) * smooth(-0.6, 0.3, n2))
        return col, 0.86 + 0.06 * n2, np.zeros(len(V))
    return f


# ====================================================================== accumulator with metalness


class SAcc(WAcc):
    def __init__(self):
        super().__init__()
        self.mt = []

    def add(self, V, F, C, R, B, G, mat=0, UV=None, metal=0.0):
        base = super().add(V, F, C, R, B, G, mat, UV=UV)
        self.mt.append(np.broadcast_to(np.asarray(metal, float), (len(np.asarray(V).reshape(-1, 3)),)).copy())
        return base

    def build(self, name, mats):
        o = super().build(name, mats)
        set_scalar(o, np.concatenate(self.mt), "Metal")
        return o


def _cr(res):
    return (res + (0.0,)) if len(res) == 3 else res


def station_material(name):
    m = wreck_material(name, True)
    nt = m.node_tree
    bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = "Metal"
    nt.links.new(a.outputs["Fac"], bs.inputs["Metallic"])
    bump = next(n for n in nt.nodes if n.type == "BUMP")
    mm = nt.nodes.new("ShaderNodeMath")
    mm.operation = "MULTIPLY_ADD"
    nt.links.new(a.outputs["Fac"], mm.inputs[0])
    mm.inputs[1].default_value = -0.8
    mm.inputs[2].default_value = 0.9
    nt.links.new(mm.outputs[0], bump.inputs["Strength"])
    return m


# ====================================================================== primitives


def _cap(acc_list, V, F, UV, ring_idx, centre_pt, ring_pts, flip):
    c = len(V)
    V.append(centre_pt)
    loc = ring_pts - centre_pt
    ax = unit(loc[0])
    nn = unit(np.cross(loc[0], loc[len(loc) // 4]))
    ay = np.cross(nn, ax)
    uv = np.stack([loc @ ax, loc @ ay], -1)
    K = len(ring_idx)
    for k in range(K):
        a, b = ring_idx[k], ring_idx[(k + 1) % K]
        if flip:
            F.append([c, b, a])
            UV.append(np.array([[0.0, 0.0], uv[(k + 1) % K], uv[k]]))
        else:
            F.append([c, a, b])
            UV.append(np.array([[0.0, 0.0], uv[k], uv[(k + 1) % K]]))


def sweep(acc, C, rad, seed, colfn, K=24, rfn=None, caps=(True, True), mat=0, cap_push=(0.25, 0.25), aux_fn=None):
    """Circular tube along C (n,3) with radius rad (n,) + rfn(S, PHI, P0) (n,K) extra radius.
    Grain UV: (distance along, distance around)."""
    C = np.asarray(C, float)
    n = len(C)
    rad = np.broadcast_to(np.asarray(rad, float), (n,))
    T, Nf, Bf = frames(C)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    phi = np.linspace(0, TAU, K, endpoint=False)
    S, PHI = np.meshgrid(s, phi, indexing="ij")
    D = Nf[:, None, :] * np.cos(PHI)[..., None] + Bf[:, None, :] * np.sin(PHI)[..., None]
    P0 = C[:, None, :] + D * rad[:, None, None]
    R = rad[:, None] + (rfn(S, PHI, P0) if rfn is not None else 0.0)
    P = C[:, None, :] + D * R[..., None]
    rm = float(np.mean(rad))
    vco = np.r_[phi, TAU] * rm
    Fw, UVw = wrap_faces(n, K, s, vco)
    V = list(P.reshape(-1, 3))
    F = [list(f) for f in Fw]
    UV = list(UVw)
    G = np.stack([S.ravel(), (PHI * rm).ravel()], -1)
    Nv = list(D.reshape(-1, 3))
    if caps[0]:
        _cap(acc, V, F, UV, list(range(K)), C[0] - T[0] * rad[0] * cap_push[0], P[0], flip=True)
        Nv.append(-T[0])
        G = np.vstack([G, G[:1]])
    if caps[1]:
        _cap(acc, V, F, UV, list(range((n - 1) * K, n * K)), C[-1] + T[-1] * rad[-1] * cap_push[1], P[-1], flip=False)
        Nv.append(T[-1])
        G = np.vstack([G, G[-1:]])
    V = np.array(V)
    Nv = np.array(Nv)
    aux = {"s": np.r_[S.ravel(), [0.0] * caps[0], [s[-1]] * caps[1]],
           "phi": np.r_[PHI.ravel(), [0.0] * (caps[0] + caps[1])]}
    if aux_fn is not None:
        aux.update(aux_fn(aux, V))
    col, r, b, mt = _cr(colfn(V, Nv, seed, aux))
    acc.add(V, F, col, r, b, G, mat, UV=UV, metal=mt)
    return V


def lathe(acc, prof, seed, colfn, K=48, centre=(0, 0, 0), dfn=None, mat=0):
    """Surface of revolution around Z: prof (m,2) of (r, z) from the bottom centre around the
    outside, over the rim and down the inside. Ends with r > 0 are closed by fans.
    dfn(V, Nrad) -> displacement (along the radial direction) per vertex."""
    prof = np.asarray(prof, float)
    m = len(prof)
    phi = np.linspace(0, TAU, K, endpoint=False)
    r, z = prof[:, 0], prof[:, 1]
    P = np.stack([r[:, None] * np.cos(phi)[None], r[:, None] * np.sin(phi)[None], np.repeat(z[:, None], K, 1)], -1)
    Nr = np.stack([np.cos(phi), np.sin(phi), 0 * phi], -1)[None].repeat(m, 0)
    if dfn is not None:
        P = P + Nr * dfn(P.reshape(-1, 3), Nr.reshape(-1, 3)).reshape(m, K)[..., None]
    P = P + np.asarray(centre, float)
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))]
    rm = max(float(np.max(r)), 1e-3)
    vco = np.r_[phi, TAU] * rm
    Fw, UVw = wrap_faces(m, K, arc, vco)
    V = list(P.reshape(-1, 3))
    F = [list(f) for f in Fw]
    UV = list(UVw)
    G = np.stack([np.repeat(arc, K), np.tile(phi * rm, m)], -1)
    c0 = np.asarray(centre, float)
    for i, flip in ((0, True), (m - 1, False)):
        if r[i] > 1e-6:
            _cap(acc, V, F, UV, list(range(i * K, (i + 1) * K)), c0 + np.array([0, 0, z[i]]), P[i], flip)
            G = np.vstack([G, [[arc[i], 0.0]]])
    V = np.array(V)
    # approximate normals for colouring: from the profile tangent
    t = np.gradient(prof, axis=0)
    nr, nz = t[:, 1], -t[:, 0]
    ln = np.hypot(nr, nz) + 1e-9
    Nv = Nr * (nr / ln)[:, None, None] + np.array([0, 0, 1.0]) * (nz / ln)[:, None, None]
    Nv = np.vstack([Nv.reshape(-1, 3), np.tile([0, 0, 1.0], (len(V) - m * K, 1))])
    col, rr, b, mt = _cr(colfn(V, Nv, seed, {"arc": np.r_[np.repeat(arc, K), [0.0] * (len(V) - m * K)]}))
    acc.add(V, F, col, rr, b, G, mat, UV=UV, metal=mt)
    return V


def blob(acc, centre, radii, seed, colfn, n=20, K=32, amp=0.18, flat=None, R=np.eye(3), mat=0, fscale=1.0, facets=0, sq=None):
    """Lumpy ellipsoid (stones, charcoal, clay lumps). flat: cut the underside at this fraction
    of the Z radius (stones resting on the ground)."""
    rng = np.random.default_rng(seed)
    th = np.linspace(0, math.pi, n + 2)[1:-1]
    ph = np.linspace(0, TAU, K, endpoint=False)
    TH, PH = np.meshgrid(th, ph, indexing="ij")
    D = np.stack([np.sin(TH) * np.cos(PH), np.sin(TH) * np.sin(PH), np.cos(TH)], -1)
    if sq is not None:                                   # superquadric: (sx, sz) < 1 -> boxy
        sx, sz = (sq, sq) if np.isscalar(sq) else sq
        D = np.stack([np.sign(D[..., 0]) * np.abs(np.sin(TH)) ** sz * np.abs(np.cos(PH)) ** sx,
                      np.sign(D[..., 1]) * np.abs(np.sin(TH)) ** sz * np.abs(np.sin(PH)) ** sx,
                      np.sign(D[..., 2]) * np.abs(np.cos(TH)) ** sz], -1)
    off = rng.random(3) * 50
    d = n3(D.reshape(-1, 3) + off, 1.1 * fscale, seed, 4).reshape(n, K)
    d2 = n3(D.reshape(-1, 3) + off, 4.0 * fscale, seed + 1, 3).reshape(n, K)
    rr = 1 + amp * d + amp * 0.25 * d2
    a = np.asarray(radii, float)
    P = D * a * rr[..., None]
    for _ in range(facets):
        nf = unit(rng.normal(size=3) * np.array([1, 1, 0.6]))
        dmax = np.max(P.reshape(-1, 3) @ nf)
        cut = dmax * rng.uniform(0.72, 0.88)
        h = P @ nf
        over = np.maximum(h - cut, 0)
        P = P - nf * (over - 0.012 * np.log1p(over / 0.012))[..., None] * smooth(0.0, 0.004, over)[..., None]
    if flat is not None:
        zc = -a[2] * flat
        P[..., 2] = np.where(P[..., 2] < zc, zc + (P[..., 2] - zc) * 0.08, P[..., 2])
    P = P @ np.asarray(R).T + np.asarray(centre, float)
    Fw, UVw = wrap_faces(n, K, th * float(np.mean(a)), np.r_[ph, TAU] * float(np.mean(a)))
    V = list(P.reshape(-1, 3))
    F = [list(f) for f in Fw]
    UV = list(UVw)
    G = np.stack([(TH * np.mean(a)).ravel(), (PH * np.mean(a)).ravel()], -1)
    top = np.asarray(centre, float) + (np.asarray(R) @ np.array([0, 0, a[2] * rr[0].mean()]))
    bot = np.asarray(centre, float) + (np.asarray(R) @ np.array([0, 0, -a[2] * (flat if flat is not None else rr[-1].mean())]))
    _cap(acc, V, F, UV, list(range(K)), top, P[0], flip=True)
    _cap(acc, V, F, UV, list(range((n - 1) * K, n * K)), bot, P[-1], flip=False)
    V = np.array(V)
    Nv = unit(V - np.asarray(centre, float))
    col, r, b, mt = _cr(colfn(V, Nv, seed, None))
    G = np.vstack([G, G[:1], G[-1:]])
    acc.add(V, F, col, r, b, G, mat, UV=UV, metal=mt)
    return V


def heightdisk(acc, R, zfn, seed, colfn, nr=40, K=96, mat=1, centre=(0.0, 0.0)):
    """Polar heightfield of radius R (sand / ash beds), an open shell facing up whose rim meets Z=0.
    zfn(X, Y, rho) -> top height (>= 0)."""
    rho = np.linspace(0, 1, nr + 1)[1:] * R
    ph = np.linspace(0, TAU, K, endpoint=False)
    RH, PH = np.meshgrid(rho, ph, indexing="ij")
    X, Y = RH * np.cos(PH), RH * np.sin(PH)
    Z = np.maximum(zfn(X, Y, RH), 0.0)
    Z[-1] = 0.0
    top = np.stack([X, Y, Z], -1)
    V = list(top.reshape(-1, 3))
    Fw, UVw = wrap_faces(nr, K, rho, np.r_[ph, TAU] * R * 0.5)
    F = [list(f[::-1]) for f in Fw]
    UV = [u[::-1] for u in UVw]
    G = np.stack([X.ravel(), Y.ravel()], -1)
    c = len(V)
    V.append([0, 0, zfn(np.zeros(1), np.zeros(1), np.zeros(1))[0]])
    for k in range(K):
        F.append([c, (k + 1) % K, k][::-1])
        UV.append(np.array([[0, 0], [X[0, k], Y[0, k]], [X[0, (k + 1) % K], Y[0, (k + 1) % K]]]))
    V = np.array(V) + np.array([centre[0], centre[1], 0.0])
    G = np.vstack([G, [[0, 0]]])
    gx, gy = np.gradient(Z, axis=0), np.gradient(Z, axis=1)
    Nt = unit(np.stack([-gx, -gy, np.full_like(Z, 0.02)], -1)).reshape(-1, 3)
    Nv = np.vstack([Nt, [[0, 0, 1]]])
    col, r, b, mt = _cr(colfn(V, Nv, seed, None))
    acc.add(V, F, col, r, b, G, mat, UV=UV, metal=mt)
    return V


def sheet(acc, P, thick, seed, colfn, mat=0):
    """Thick cloth / leather / paper: mid surface P (rows, cols, 3) offset both ways, edges closed."""
    rows, cols = P.shape[:2]
    du = np.gradient(P, axis=0)
    dv = np.gradient(P, axis=1)
    Nn = unit(np.cross(du, dv))
    top = P + Nn * thick / 2
    bot = P - Nn * thick / 2
    su = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P[:, cols // 2], axis=0), axis=1))]
    sv = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P[rows // 2], axis=0), axis=1))]
    Gu, Gv = np.meshgrid(su, sv, indexing="ij")
    G1 = np.stack([Gu, Gv], -1).reshape(-1, 2)
    idx = np.arange(rows * cols).reshape(rows, cols)
    F = [list(f) for f in WAcc.grid_faces(rows, cols)]
    nb = rows * cols
    F += [list(np.asarray(f)[::-1] + nb) for f in WAcc.grid_faces(rows, cols)]
    # border ring
    ring = np.r_[idx[0, :], idx[1:, -1], idx[-1, -2::-1], idx[-2:0:-1, 0]]
    for i in range(len(ring)):
        a, b = ring[i], ring[(i + 1) % len(ring)]
        F.append([a, b, b + nb, a + nb])
    V = np.vstack([top.reshape(-1, 3), bot.reshape(-1, 3)])
    G = np.vstack([G1, G1])
    UV = [G[np.asarray(f)] for f in F]
    for j in range(len(F) - len(ring), len(F)):
        UV[j] = np.array([[0, 0], [0.01, 0], [0.01, thick], [0, thick]])
    Nv = np.vstack([Nn.reshape(-1, 3), -Nn.reshape(-1, 3)])
    col, r, b, mt = _cr(colfn(V, Nv, seed, {"uv": G}))
    acc.add(V, F, col, r, b, G, mat, UV=UV, metal=mt)
    return V


def rope(acc, C, r, seed, colfn=None, K=12, pitch=None, caps=(True, True), dens=0.35):
    """Three-strand laid rope along C: radius modulated by the twisted strands."""
    C = np.asarray(C, float)
    L = np.sum(np.linalg.norm(np.diff(C, axis=0), axis=1))
    n = max(4, int(L / (r * dens)) + 1)
    t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    tt = np.linspace(0, t[-1], n)
    Ci = np.stack([np.interp(tt, t, C[:, i]) for i in range(3)], -1)
    pitch = pitch or r * 7.0

    def strands(S, PHI):
        return (np.cos(3 * (PHI - TAU * S / pitch)) + 1) / 2

    def rfn(S, PHI, P0):
        return r * (0.16 * strands(S, PHI) - 0.08)

    def auxf(aux, V):
        return {"groove": np.clip(1 - strands(aux["s"], aux["phi"]) * 1.3, 0, 1) ** 2}

    return sweep(acc, Ci, r, seed, colfn or rope_col(), K=K, rfn=rfn, caps=caps, aux_fn=auxf, cap_push=(0.5, 0.5))


def lash(acc, centre, axis, R, width, turns, r, seed, colfn=None, cross=None):
    """Rope wound `turns` times around a round member of radius R (axis direction), optionally
    crossing over a second member (cross = its axis) as a figure-eight square lashing."""
    axis = unit(np.asarray(axis, float))
    e1 = unit(np.cross(axis, [0.3, 0.2, 0.9] if abs(axis[2]) < 0.9 else [1, 0, 0]))
    e2 = np.cross(axis, e1)
    nt = max(8, int(turns * 28))
    a = np.linspace(0, TAU * turns, nt)
    w = np.linspace(-width / 2, width / 2, nt)
    rr = R + r * 1.05
    P = np.asarray(centre, float) + axis * w[:, None] + (e1 * np.cos(a)[:, None] + e2 * np.sin(a)[:, None]) * rr
    if cross is not None:
        cr = unit(np.asarray(cross, float))
        # wrap diagonal: tilt each turn alternately toward the cross member
        P = P + cr * (np.sin(a / 2) ** 2 * 0.6 - 0.3)[:, None] * R * 1.2
    rope(acc, P, r, seed, colfn, K=10, caps=(True, True))


def pole(acc, p0, p1, R, seed, colfn=None, K=28, bark=False, knots=True, taper=0.12, crook=0.015, ends=(0.0, 0.0)):
    """Straight-ish hand-cut pole between p0 and p1, slight crook and taper, knots, axe-cut ends
    (ends = bevel length of the axe cut at each end)."""
    rng = np.random.default_rng(seed)
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    L = np.linalg.norm(p1 - p0)
    n = max(12, int(L / 0.012))
    t = np.linspace(0, 1, n)
    d = unit(p1 - p0)
    side = unit(np.cross(d, [0.17, 0.31, 0.93] if abs(d[2]) < 0.9 else [1.0, 0.2, 0.0]))
    side2 = np.cross(d, side)
    bend = np.sin(t * math.pi) * crook * L * rng.normal()
    bend2 = np.sin(t * math.pi * rng.uniform(1, 2)) * crook * 0.5 * L * rng.normal()
    C = p0 + (p1 - p0) * t[:, None] + side * bend[:, None] + side2 * bend2[:, None]
    rad = R * (1 + taper / 2 - taper * t) * (1 + 0.03 * np.sin(t * L * rng.uniform(3, 7) + rng.random() * 6))
    kn = [(rng.uniform(0.1, 0.9), rng.random() * TAU, rng.uniform(0.6, 1.2)) for _ in range(int(L * 2.5) if knots else 0)]

    def rfn(S, PHI, P0):
        out = np.zeros_like(S)
        u = S / L
        for (k_t, k_a, k_s) in kn:
            dd = ((u - k_t) * L) ** 2 / (R * 0.5 * k_s) ** 2 + (np.angle(np.exp(1j * (PHI - k_a)))) ** 2 / (0.5 * k_s) ** 2
            out += R * 0.16 * np.exp(-dd)
        out += R * 0.025 * n3(P0, 40.0, seed + 7, 2).reshape(S.shape)
        # axe-cut ends: chamfer toward the tip
        for j, bl in enumerate(ends):
            if bl > 0:
                dist = S if j == 0 else (L - S)
                out -= R * 0.55 * smooth(bl, 0.0, dist) * (0.5 + 0.5 * np.cos(PHI - rng.random() * TAU)) ** 1.5
        return out

    cf = colfn or (bark_col() if bark else wood_col())
    return sweep(acc, C, rad, seed, cf, K=K, rfn=rfn, cap_push=(0.12, 0.12))


def bark_col():
    def f(V, N, seed, aux=None):
        n1 = n3(V, 4.0, seed)
        n2 = n3(V * np.array([1, 1, 1]), 35.0, seed + 1, 2)
        col = mix((0.36, 0.29, 0.22), (0.25, 0.20, 0.15), smooth(-0.4, 0.4, n1))
        col = mix(col, (0.52, 0.48, 0.42), smooth(0.3, 0.7, n2) * 0.5)
        return col, 0.88 + 0.05 * n2, np.full(len(V), 0.3)
    return f


def board(acc, p0, p1, up, w, t, seed, colfn=None, edge=0.004, chop=(0.0, 0.0)):
    """Hand-split board from p0 to p1 (centre line of the bottom face), width w along up x dir,
    thickness t along `up`. Edges slightly wavy and rounded; split (not sawn) surface relief."""
    rng = np.random.default_rng(seed)
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    L = np.linalg.norm(p1 - p0)
    d = unit(p1 - p0)
    up = unit(np.asarray(up, float) - d * np.dot(up, d))
    xv = np.cross(up, d)
    nl = max(6, int(L / 0.01))
    K = 28
    s = np.linspace(0, L, nl)
    # rounded rectangle section, superellipse
    th = np.linspace(0, TAU, K, endpoint=False) + math.pi / K
    cx, cy = np.cos(th), np.sin(th)
    e = 10.0
    sx = np.sign(cx) * np.abs(cx) ** (2 / e)
    sy = np.sign(cy) * np.abs(cy) ** (2 / e)
    wv = w * (1 + 0.04 * n3(np.c_[s, s * 0, s * 0 + seed % 97], 3.0, seed, 2))
    tv = t * (1 + 0.08 * n3(np.c_[s, s * 0 + 1, s * 0 + seed % 97], 4.0, seed + 1, 2))
    S = np.repeat(s[:, None], K, 1)
    X = sx[None] * wv[:, None] / 2
    Y = (sy[None] + 1) * tv[:, None] / 2
    # split-face relief on the broad faces, along the grain
    face = (np.abs(sy) > 0.9)[None]
    rel = n3(np.stack([S * 2, X * 60, Y * 0 + seed % 89], -1).reshape(-1, 3), 1.0, seed + 2, 3).reshape(S.shape)
    Y = Y + face * rel * t * 0.06 * np.sign(sy)[None]
    # end shape: square-ish ends with chop bevel
    for j, ch in enumerate(chop):
        if ch > 0:
            dist = s if j == 0 else L - s
            Y = Y - (Y - tv[:, None] / 2) * smooth(ch, 0, dist)[:, None] * 0.0
    P = p0 + S[..., None] * d + X[..., None] * xv + Y[..., None] * up
    Nrm = unit(sx[None, :, None] * xv * 1.0 + sy[None, :, None] * up * 1.0 + 0 * S[..., None])
    ring = np.linalg.norm(np.diff(np.vstack([P[nl // 2], P[nl // 2][:1]]), axis=0), axis=1)
    vco = np.r_[0, np.cumsum(ring)]
    Fw, UVw = wrap_faces(nl, K, s, vco)
    V = list(P.reshape(-1, 3))
    F = [list(f) for f in Fw]
    UV = list(UVw)
    G = np.stack([S.ravel(), np.tile(vco[:-1], nl)], -1)
    cen0 = p0 + up * tv[0] / 2
    cen1 = p1 + up * tv[-1] / 2
    _cap(acc, V, F, UV, list(range(K)), cen0 - d * 0.001, P[0], flip=True)
    _cap(acc, V, F, UV, list(range((nl - 1) * K, nl * K)), cen1 + d * 0.001, P[-1], flip=False)
    V = np.array(V)
    G = np.vstack([G, G[:1], G[-1:]])
    Nv = np.vstack([Nrm.reshape(-1, 3), -d[None], d[None]])
    col, r, b, mt = _cr((colfn or wood_col())(V, Nv, seed, None))
    # end grain darker
    endg = np.r_[smooth(0.012, 0.0, np.minimum(S, L - S).ravel()), 1.0, 1.0]
    col = mix(col, col * 0.62, endg)
    acc.add(V, F, col, r, b, G, 0, UV=UV, metal=mt)
    return V


# ====================================================================== export


def finish(acc, name, notes, tex, out, collision="hull", ao=0.25, piece=None, size_cm=None, prefix="Station",
           cat="Stations", fit_xy=True):
    if size_cm is not None:
        # squeeze the few pieces that overhang their build cell by a few cm (non-uniform, at most ~10 %)
        Vall = np.concatenate(acc.v)
        ext = np.maximum(np.abs(Vall.min(0)), np.abs(Vall.max(0)))[:2] * 200
        k = np.minimum(1.0, (np.asarray(size_cm[:2], float) - 0.6) / ext)
        if not fit_xy:  # sails: the cloth is meant to be wider than the mast's build cell, fit the height only
            k = np.ones(2)
        ktop = min(1.0, (size_cm[2] - 0.6) / (Vall[:, 2].max() * 100))
        if k.min() < 1.0 or ktop < 1.0:
            print(f"[{name}] fit to SizeCm: scale x {k[0]:.3f} y {k[1]:.3f} z {ktop:.3f}")
            for i in range(len(acc.v)):
                acc.v[i] = acc.v[i] * np.array([k[0], k[1], ktop])
    mats = [station_material(f"{name}_mat"), station_material(f"{name}_open")]
    o = acc.build(name, mats)
    acc.pack_uv(o, margin=0.0015)
    V = np.array([v.co[:] for v in o.data.vertices])
    mn, mx = V.min(0), V.max(0)
    print(f"[{name}] bounds cm: X {mn[0]*100:.1f}..{mx[0]*100:.1f}  Y {mn[1]*100:.1f}..{mx[1]*100:.1f}  "
          f"Z {mn[2]*100:.1f}..{mx[2]*100:.1f}")
    if size_cm is not None:
        ext = np.maximum(np.abs(mn), np.abs(mx))[:2] * 200
        if (fit_xy and (ext[0] > size_cm[0] + 1 or ext[1] > size_cm[1] + 1)) or mx[2] * 100 > size_cm[2] + 1:
            print(f"[{name}] WARNING: exceeds SizeCm {size_cm}: half-extents x2 {ext}, top {mx[2]*100:.1f}")
    note = notes + (f" Деталь строительства `{piece}`: начало — центр низа на уровне пола (Z=0), X — вперёд; "
                    f"помещается в SizeCm {size_cm[0]:.0f}×{size_cm[1]:.0f}×{size_cm[2]:.0f}." if piece else "")
    return export_asset(f"{prefix}_{name}", cat, out_root=out, tex=tex, collision=collision, origin="none",
                        material="M_Prop", nanite=True, ao_distance=ao, uv="keep", notes=note)


# ====================================================================== campfire


def charred_log(acc, p0, p1, R, seed, fire_c=(0, 0), burn_r=(0.34, 0.06), bark=1.0):
    """Half-burnt log: the end in the fire is tapered, alligator-cracked char with ash on top."""
    rng = np.random.default_rng(seed)
    fc = np.asarray(fire_c, float)

    def burnf(P):
        rho = np.linalg.norm(P[..., :2] - fc, axis=-1)
        return smooth(burn_r[0], burn_r[1], rho)

    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    L = np.linalg.norm(p1 - p0)
    n = max(30, int(L / 0.004))
    t = np.linspace(0, 1, n)
    C = p0 + (p1 - p0) * t[:, None]
    C[:, 2] += np.sin(t * math.pi) * 0.006 * rng.normal()
    bc = burnf(C)
    rad = R * (1 - 0.5 * bc ** 1.4) * (1 + 0.04 * np.sin(t * 20 + seed))
    kn = [(rng.uniform(0.1, 0.9), rng.random() * TAU) for _ in range(3)]
    cell_u = min(0.024, R * 0.55)
    cell_v = min(0.018, R * 0.42)
    cdepth = min(0.0035, R * 0.07)

    def cracks(S, PHI, P0):
        b = burnf(P0)
        cu = S / cell_u
        row = np.floor(cu)
        cv = PHI * R / cell_v + 0.5 * row + 0.3 * n3(P0, 30, seed + 3, 1).reshape(S.shape)
        du = np.abs(cu - np.round(cu))
        dv = np.abs(cv - np.round(cv))
        crack = np.maximum(smooth(0.13, 0.03, du), smooth(0.11, 0.03, dv))
        return crack, b

    def rfn(S, PHI, P0):
        crack, b = cracks(S, PHI, P0)
        out = -crack * cdepth * smooth(0.25, 0.6, b)
        out += R * 0.03 * n3(P0, 25.0, seed + 1, 2).reshape(S.shape)
        for (k_t, k_a) in kn:
            dd = ((S / L - k_t) * L) ** 2 / (R * 0.4) ** 2 + np.angle(np.exp(1j * (PHI - k_a))) ** 2 / 0.25
            out += R * 0.12 * np.exp(-dd) * (1 - b)
        # bark furrows where the fire has not reached
        fur = np.abs(np.sin(PHI * 11 + 3.0 * n3(P0, 9, seed + 6, 2).reshape(S.shape) + S * 1.5))
        plate = smooth(0.0, 0.25, fur) * (0.7 + 0.3 * n3(P0, 40, seed + 8, 2).reshape(S.shape))
        peel = smooth(0.1, 0.35, n3(P0, 6, seed + 11, 3).reshape(S.shape))
        out += bark * R * 0.10 * (plate - 0.6) * (1 - peel) * smooth(0.35, 0.1, b)
        # end of the log in the fire: ragged, burnt to a stub
        out -= R * 0.35 * smooth(0.85, 1.0, b) * (0.5 + 0.5 * n3(P0, 18 * 0.045 / max(R, 0.01), seed + 5, 2).reshape(S.shape))
        return out

    def auxf(aux, V):
        # recompute crack mask on the actual vertices (approximately, from s/phi)
        S, PHI = aux["s"], aux["phi"]
        b = burnf(V)
        cu = S / cell_u
        cv = PHI * R / cell_v + 0.5 * np.floor(cu) + 0.3 * n3(V, 30, seed + 3, 1)
        crack = np.maximum(smooth(0.13, 0.03, np.abs(cu - np.round(cu))), smooth(0.11, 0.03, np.abs(cv - np.round(cv))))
        return {"burn": b, "crack": crack}

    def colfn(V, N, sd, aux):
        wc, wr, wb = wood_col((0.50, 0.40, 0.28), silver=0.25)(V, N, sd)
        if bark:
            bc_, br_, _ = bark_col()(V, N, sd)
            peel = smooth(0.1, 0.35, n3(V, 6, sd + 11, 3))                      # patches where the bark came off
            wc = mix(bc_, wc, peel)
            wr = br_ * (1 - peel) + wr * peel
        b = aux["burn"]
        cr = aux["crack"] * smooth(0.25, 0.6, b)
        nz = n3(V, 14, sd + 9, 3)
        scorch = mix(wc, (0.20, 0.13, 0.08), smooth(0.05, 0.35, b))
        char = mix((0.075, 0.065, 0.058), (0.035, 0.03, 0.028), cr)
        col = mix(scorch, char, smooth(0.25, 0.55, b))
        ash = smooth(0.55, 0.95, b) * smooth(-0.1, 0.4, nz) * (1 - cr) * smooth(-0.3, 0.6, N[:, 2])
        col = mix(col, (0.62, 0.61, 0.58), ash * 0.85)
        r = mix(wr[:, None], np.full((len(V), 1), 0.93), smooth(0.2, 0.5, b)[:, None])[:, 0]
        bare = 1 - smooth(0.2, 0.55, b)
        return col, r, bare

    return sweep(acc, C, rad, seed, colfn, K=72, rfn=rfn, aux_fn=auxf, cap_push=(0.1, 0.4))


def build_campfire(out, tex):
    """Star fire in a ring of beach stones on a bed of sand and ash (the bed keeps the deck from
    catching). Three half-burnt logs push inward as they burn; char, ash and charcoal in the
    middle. Flames / smoke / glow come from the game (Niagara + light)."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(5801)
    # --- sand bed with an ash pan in the middle
    def bedz(X, Y, rho):
        nz = n3(np.stack([X, Y, 0 * X], -1).reshape(-1, 3), 9.0, 5802, 3).reshape(X.shape)
        rim = 0.034 * smooth(0.56, 0.44, rho)
        dish = -0.010 * smooth(0.30, 0.0, rho)
        heap = 0.012 * smooth(0.2, 0.0, rho)
        return rim + dish + heap + 0.004 * nz * smooth(0.56, 0.4, rho)

    def bedcol(V, N, seed, aux):
        rho = np.hypot(V[:, 0], V[:, 1])
        n1 = n3(V, 8.0, seed)
        n2 = n3(V, 40.0, seed + 1, 2)
        sand = mix((0.78, 0.71, 0.57), (0.66, 0.59, 0.46), smooth(-0.4, 0.4, n1))
        n4 = n3(V, 110.0, seed + 2, 2)
        ash = mix((0.56, 0.55, 0.53), (0.70, 0.69, 0.66), smooth(-0.4, 0.4, n2 * 0.6 + n4 * 0.6))
        ash = mix(ash, (0.14, 0.13, 0.12), smooth(0.2, 0.6, n1 + 0.3 * n4) * 0.65)      # charcoal dust
        f = smooth(0.40, 0.25, rho + 0.05 * n1)
        col = mix(sand, ash, f)
        col = mix(col, (0.36, 0.34, 0.31), smooth(0.47, 0.36, rho) * (1 - f) * 0.55)   # soot / trampled ash
        return col, 0.94 - 0.04 * n2, np.zeros(len(V))

    heightdisk(acc, 0.585, bedz, 5803, bedcol, nr=70, K=180)
    # --- ring of stones (13 places, three left open where the logs pass)
    nslot = 13
    log_slots = (0, 4, 9)
    a0 = rng.random() * TAU

    def soot_stone(kind):
        base = stone_col(kind)

        def f(V, N, seed, aux):
            col, r, b = base(V, N, seed, aux)
            rad = unit(np.c_[V[:, 0], V[:, 1], 0 * V[:, 0]])
            inward = smooth(0.0, 0.8, -(N * rad).sum(1))
            hi = smooth(0.02, 0.12, V[:, 2])
            s = inward * hi * smooth(-0.5, 0.3, n3(V, 12, seed + 4, 3))
            col = mix(col, (0.09, 0.085, 0.08), s * 0.85)
            return col, r, b
        return f

    for i in range(nslot):
        if i in log_slots:
            continue
        a = a0 + TAU * i / nslot + rng.normal(0, 0.04)
        rr = 0.455 + rng.normal(0, 0.015)
        L = rng.uniform(0.15, 0.22)
        W = rng.uniform(0.10, 0.14)
        H = rng.uniform(0.08, 0.13)
        c = np.array([math.cos(a) * rr, math.sin(a) * rr, H * 0.40 + 0.015])
        Rz = np.array([[math.cos(a + math.pi / 2), -math.sin(a + math.pi / 2), 0],
                       [math.sin(a + math.pi / 2), math.cos(a + math.pi / 2), 0], [0, 0, 1]])
        tilt = rng.normal(0, 0.15)
        Rx = np.array([[1, 0, 0], [0, math.cos(tilt), -math.sin(tilt)], [0, math.sin(tilt), math.cos(tilt)]])
        kind = "coral" if rng.random() < 0.5 else "basalt"
        blob(acc, c, (L / 2, W / 2, H / 2), 5810 + i, soot_stone(kind), n=30, K=44, amp=0.15 if kind == "basalt" else 0.22,
             flat=0.5, R=Rz @ Rx, facets=2 if kind == "basalt" else 3, fscale=1.4)
    # --- three half-burnt logs through the gaps, lying on the sand and meeting in the middle
    for j, sl in enumerate(log_slots):
        a = a0 + TAU * sl / nslot + rng.normal(0, 0.02)
        dvec = np.array([math.cos(a), math.sin(a), 0])
        R = rng.uniform(0.040, 0.048)
        p_out = dvec * rng.uniform(0.54, 0.57) + np.array([0, 0, 0.012 + R])
        p_in = dvec * rng.uniform(0.04, 0.08) + np.array([0, 0, 0.030 + R * 0.5])
        side = np.cross([0, 0, 1], dvec) * rng.normal(0, 0.02)
        charred_log(acc, p_out + side, p_in, R, 5830 + j, burn_r=(0.30, 0.05))
    # --- kindling remains and charcoal chunks in the middle
    for j in range(7):
        a = rng.random() * TAU
        r0 = rng.uniform(0.0, 0.16)
        p0 = np.array([math.cos(a) * r0, math.sin(a) * r0, 0.035])
        b = a + rng.normal(math.pi * 0.6, 0.8)
        L = rng.uniform(0.09, 0.2)
        p1 = p0 + np.array([math.cos(b) * L, math.sin(b) * L, rng.uniform(-0.005, 0.03)])
        charred_log(acc, p0, p1, rng.uniform(0.008, 0.014), 5840 + j, burn_r=(0.6, 0.2), bark=0.0)

    def coal(V, N, seed, aux):
        n1 = n3(V, 60, seed, 2)
        col = mix((0.06, 0.055, 0.05), (0.13, 0.12, 0.11), smooth(-0.3, 0.5, n1))
        col = mix(col, (0.58, 0.57, 0.54), smooth(0.35, 0.6, n1) * smooth(0.0, 0.7, N[:, 2]))
        return col, 0.9 + 0 * n1, np.zeros(len(V))

    for j in range(26):
        a = rng.random() * TAU
        r0 = abs(rng.normal(0, 0.14))
        s = rng.uniform(0.012, 0.03)
        c = np.array([math.cos(a) * r0, math.sin(a) * r0, 0.028 + s * 0.3])
        blob(acc, c, (s, s * rng.uniform(0.6, 0.9), s * 0.6), 5860 + j, coal, n=10, K=16, amp=0.35, flat=0.6, fscale=3.0,
             R=np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]]))
    return finish(acc, "campfire", "Костёр «звездой»: кольцо из 10 пляжных камней (кораллового известняка и базальта, "
                  "закопчённых изнутри) на подушке из песка с золой, три полуобгоревших бревна сходятся в центр, внутри "
                  "угли, головешки и зола. Огонь, дым и свет — эффектами в игре (точка огня ~ (0, 0, 8 см)).",
                  tex, out, collision="hull", ao=0.2, piece="campfire", size_cm=(120, 120, 30))


# ====================================================================== shared props


def bamboo_col(weather=0.4):
    def f(V, N, seed, aux):
        s = aux["s"] if aux else np.zeros(len(V))
        nodes = aux.get("node", np.zeros(len(V))) if aux else np.zeros(len(V))
        n1 = n3(V, 3.0, seed)
        streak = n3(np.c_[aux["phi"] * 8 if aux else V[:, 0], s * 0.3, s * 0 + seed % 71], 1.0, seed + 1, 3)
        col = mix((0.72, 0.62, 0.40), (0.62, 0.58, 0.42), smooth(-0.4, 0.4, n1))
        col = mix(col, DRIFT * 0.95, weather * smooth(-0.2, 0.8, N[:, 2]))
        col = col * (1 + 0.10 * streak)[:, None]
        col = mix(col, (0.40, 0.32, 0.20), nodes * 0.65)
        return col, 0.55 + 0.15 * nodes + 0.05 * n1, np.full(len(V), 0.35)
    return f


def bamboo(acc, p0, p1, R, seed, node_len=0.26, hollow=(True, True), weather=0.4):
    rng = np.random.default_rng(seed)
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    L = np.linalg.norm(p1 - p0)
    n = max(16, int(L / 0.006))
    C = p0 + (p1 - p0) * np.linspace(0, 1, n)[:, None]
    ph0 = rng.uniform(0.05, node_len - 0.05)

    def nodef(S):
        d = np.abs(((S - ph0) / node_len + 0.5) % 1.0 - 0.5) * node_len
        return np.exp(-(d / 0.006) ** 2), d

    def rfn(S, PHI, P0):
        nd, d = nodef(S)
        return R * (0.07 * nd - 0.025 * np.exp(-(d / 0.03) ** 2) + 0.012 * np.cos(PHI * 2 + seed))

    def auxf(aux, V):
        return {"node": nodef(aux["s"])[0]}

    cp = (-1.2 if hollow[0] else 0.1, -1.2 if hollow[1] else 0.1)
    V = sweep(acc, C, R, seed, bamboo_col(weather), K=26, rfn=rfn, aux_fn=auxf, cap_push=cp)
    return V


def cloth_col(base=CLOTH, wet=None, stains=1.0):
    base = np.asarray(base, float)

    def f(V, N, seed, aux):
        n1 = n3(V, 4.0, seed)
        n2 = n3(V, 14.0, seed + 1, 3)
        n3_ = n3(V, 1.6, seed + 2, 2)
        col = base[None] * (1 + 0.08 * n1 + 0.04 * n2)[:, None]
        ring = np.abs(np.sin(n3_ * 9.0))                                      # tide-line water stains
        col = mix(col, base * 0.72, stains * smooth(0.25, 0.05, ring) * smooth(-0.2, 0.3, n1) * 0.6)
        col = mix(col, (0.45, 0.40, 0.32), stains * smooth(0.2, 0.6, n2) * 0.25)  # grime
        r = 0.88 + 0.05 * n2
        if wet is not None:
            w = wet(V)
            col = mix(col, col * 0.62, w)
            r = r - 0.25 * w
        return col, r, np.zeros(len(V))
    return f


def metal_col(base=(0.62, 0.62, 0.60), soot=None, rust=0.0):
    base = np.asarray(base, float)

    def f(V, N, seed, aux):
        n1 = n3(V, 7.0, seed)
        n2 = n3(V, 45.0, seed + 1, 3)
        col = base[None] * (1 + 0.06 * n1 + 0.05 * n2)[:, None]
        mt = np.full(len(V), 1.0)
        r = 0.50 + 0.10 * n1 + 0.04 * n2
        if rust > 0:
            rr = smooth(0.15, 0.45, n1 + 0.3 * n2) * rust
            col = mix(col, (0.42, 0.24, 0.12), rr)
            mt = mt * (1 - rr)
            r = r + 0.4 * rr
        if soot is not None:
            sw = soot(V) * smooth(-0.6, 0.2, n2 + 0.4 * n1)
            col = mix(col, (0.05, 0.045, 0.04), sw)
            mt = mt * (1 - sw)
            r = r + (0.92 - r) * sw
        return col, np.clip(r, 0, 1), np.zeros(len(V)), mt
    return f


def dents(seed, n, R, depth):
    rng = np.random.default_rng(seed)
    pts = []
    for _ in range(n):
        a = rng.random() * TAU
        pts.append((a, rng.uniform(0.2, 0.9), rng.uniform(0.3, 1.0)))

    def dfn(P, Nr):
        a = np.arctan2(P[:, 1], P[:, 0])
        out = np.zeros(len(P))
        for (ad, hz, s) in pts:
            da = np.angle(np.exp(1j * (a - ad)))
            out -= depth * s * np.exp(-(da ** 2) / 0.05 - ((P[:, 2] - hz * R) ** 2) / (0.03 ** 2))
        return out
    return dfn


def clay_jar(acc, centre, h, rb, seed, water=0.6, soot=None):
    """Hand-built fired clay jar (outer wall, rolled lip, inner wall, a water surface)."""
    t = 0.011
    zs = np.array([0.0, 0.02, 0.12, 0.30, 0.55, 0.78, 0.86, 0.92, 0.96, 0.985, 1.0]) * h
    rs = np.array([0.55, 0.72, 0.92, 1.0, 0.95, 0.72, 0.56, 0.52, 0.56, 0.62, 0.60]) * rb
    prof = [(0.002, 0.0)] + list(zip(rs, zs))
    # lip roll and inside
    prof += [(rs[-1] - 0.012, h + 0.004), (rs[-2] - t * 1.2, h - 0.012)]
    zin = zs[::-1][2:-1]
    rin = rs[::-1][2:-1] - t
    prof += list(zip(rin, zin))
    prof += [(rs[1] - t * 1.6, 0.02 + t), (0.002, 0.02 + t)]
    prof = np.array(prof, float)
    rng = np.random.default_rng(seed)
    wob = rng.random(3) * 9

    def dfn(P, Nr):
        a = np.arctan2(P[:, 1], P[:, 0])
        return 0.0025 * np.sin(2 * a + wob[0]) * np.sin(P[:, 2] * 9 + wob[1]) + 0.0012 * n3(P, 30, seed + 3, 2)

    lathe(acc, prof, seed, clay_col(soot=soot), K=64, centre=centre, dfn=dfn)
    if water > 0:
        zw = water * h
        rw = float(np.interp(zw, zin[::-1], rin[::-1])) - 0.002

        def wcol(V, N, sd, aux):
            return np.tile([0.10, 0.13, 0.13], (len(V), 1)), np.full(len(V), 0.04), np.zeros(len(V))
        lathe(acc, [(0.002, zw - 0.006), (rw, zw - 0.006), (rw, zw), (0.002, zw)], seed + 1, wcol, K=64, centre=centre)


# ====================================================================== rain catcher


def build_rain_catcher(out, tex):
    """A square of four poles lashed to a bottom frame; an old sail cloth tied by its corners to
    the pole tops sags into a funnel gathered round a bamboo spout that drips into a clay jar."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(5901)
    a = 0.36
    top = 1.045
    legs = [(-a, -a), (a, -a), (a, a), (-a, a)]
    for i, (x, y) in enumerate(legs):
        pole(acc, (x, y, 0.0), (x + rng.normal(0, 0.006), y + rng.normal(0, 0.006), top + 0.035), 0.026, 5910 + i,
             ends=(0.0, 0.05), taper=0.18, crook=0.012)
    # bottom frame: rails at two heights so they cross the legs, lashed
    for i in range(4):
        (x0, y0), (x1, y1) = legs[i], legs[(i + 1) % 4]
        z = 0.10 if i % 2 == 0 else 0.145
        d = np.array([x1 - x0, y1 - y0, 0.0])
        d /= np.linalg.norm(d)
        o = np.array([-d[1], d[0], 0]) * 0.045
        pole(acc, np.array([x0, y0, z]) - d * 0.07 + o * 0, np.array([x1, y1, z]) + d * 0.07, 0.019, 5920 + i, taper=0.1,
             crook=0.01, ends=(0.03, 0.03))
        for (x, y) in ((x0, y0), (x1, y1)):
            lash(acc, (x, y, z), (0, 0, 1), 0.027, 0.045, 4, 0.0035, 5930 + i * 3 + int(x > 0))
    # the cloth
    nu = 140
    u = np.linspace(-1, 1, nu)
    U, Vv = np.meshgrid(u, u, indexing="ij")
    zc = 0.735
    rs = 0.040
    g = 1 - (1 - np.abs(U) ** 1.7) * (1 - np.abs(Vv) ** 1.7)
    Z = zc + (top - 0.02 - zc) * g ** 0.75
    Z -= 0.065 * ((1 - Vv ** 2) * np.abs(U) ** 8 + (1 - U ** 2) * np.abs(Vv) ** 8)        # edges sag between corners
    X = U * (a - 0.012) * (1 - 0.05 * (1 - Vv ** 2) * np.abs(U) ** 3)
    Y = Vv * (a - 0.012) * (1 - 0.05 * (1 - U ** 2) * np.abs(Vv) ** 3)
    rho = np.hypot(X, Y)
    rc = math.hypot(a, a)
    sc = (rs + rho * (1 - rs / rc)) / np.maximum(rho, 1e-6)
    X, Y = X * sc, Y * sc
    rho2 = np.hypot(X, Y)
    ang = np.arctan2(Y, X)
    Z += 0.010 * np.sin(14 * ang + 1.3) * smooth(0.16, rs, rho2)                       # gathered folds
    Z -= 0.035 * smooth(0.10, rs, rho2)                                                # collar down the spout
    # tension wrinkles running from each corner toward the middle
    for cx, cy in legs:
        dvec = np.array([-cx, -cy]) / rc
        along = (X - cx) * dvec[0] + (Y - cy) * dvec[1]
        across = -(X - cx) * dvec[1] + (Y - cy) * dvec[0]
        env = smooth(0.0, 0.08, along) * smooth(0.40, 0.10, along) * smooth(0.18, 0.0, np.abs(across))
        Z += 0.006 * np.sin(across * 70) * env
    Z += 0.002 * n3(np.stack([X, Y, 0 * X], -1).reshape(-1, 3), 12, 5940, 3).reshape(X.shape)
    P = np.stack([X, Y, Z], -1)
    seam = np.abs(X * 0.2 + Y - 0.11)                                                  # sewn seam of the old sail

    def ccol(V, N, sd, aux):
        col, r, b = cloth_col(wet=lambda V: smooth(0.16, 0.05, np.hypot(V[:, 0], V[:, 1])) * 0.8)(V, N, sd, aux)
        sm = smooth(0.006, 0.002, np.abs(V[:, 0] * 0.2 + V[:, 1] - 0.11))
        col = mix(col, col * 0.7, sm)
        return col, r, b

    sheet(acc, P + np.array([0, 0, 0.0]) + (smooth(0.008, 0.0, seam) * 0.0015)[..., None] * np.array([0, 0, 1.0]),
          0.0028, 5941, ccol)
    # bolt rope sewn along the hem of the old sail
    Pt = P + unit(np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1))) * 0.003
    edge = np.vstack([Pt[0, :], Pt[1:, -1], Pt[-1, -2::-1], Pt[-2:0:-1, 0], Pt[:1, 0]])
    rope(acc, edge, 0.0045, 5945, colfn=rope_col(np.array([0.52, 0.44, 0.32])), caps=(False, False))
    # corner ties: rope wound round the pole top and through the cloth corner
    for i, (x, y) in enumerate(legs):
        lash(acc, (x, y, top - 0.02), (0, 0, 1), 0.024, 0.04, 5, 0.0038, 5950 + i)
        cpt = np.array([x * (1 - 0.012 / a), y * (1 - 0.012 / a), top - 0.02])
        mid = (cpt + np.array([x, y, top - 0.03])) / 2 + np.array([0, 0, -0.012])
        rope(acc, np.array([np.array([x, y, top - 0.035]), mid, cpt + np.array([-x, -y, 0]) * 0.06]), 0.004, 5955 + i)
    # spout and jar
    bamboo(acc, (0, 0, zc + 0.03), (0.004, 0.003, 0.33), rs - 0.004, 5960)
    lash(acc, (0, 0, zc - 0.03), (0, 0, 1), rs + 0.001, 0.03, 5, 0.0035, 5961)
    clay_jar(acc, (0.0, 0.0, 0.0), 0.43, 0.165, 5962, water=0.7)
    return finish(acc, "rain_catcher", "Дождесборник: четыре стойки из жердей, связанные нижней рамой, старая парусина "
                  "привязана углами к верхушкам стоек и провисает воронкой, собранной вокруг бамбукового носика; вода "
                  "стекает в глиняный кувшин (уровень воды — отдельная плоскость внутри, ~30 см).",
                  tex, out, collision="hull", ao=0.25, piece="rain_catcher", size_cm=(90, 90, 110))


# ====================================================================== desalinator


def small_hearth(acc, cx, cy, rad, seed, n_st=6, logs=3):
    """Sand/ash pad, a ring of stones and a few burnt sticks (a cooking fire)."""
    rng = np.random.default_rng(seed)

    def bedz(X, Y, rho):
        nz = n3(np.stack([X, Y, 0 * X], -1).reshape(-1, 3), 12.0, seed, 3).reshape(X.shape)
        return 0.022 * smooth(rad + 0.06, rad - 0.04, rho) + 0.003 * nz * smooth(rad + 0.06, rad, rho)

    def bedcol(V, N, sd, aux):
        rho = np.hypot(V[:, 0] - cx, V[:, 1] - cy)
        n1 = n3(V, 10.0, sd)
        n2 = n3(V, 45.0, sd + 1, 2)
        sand = mix((0.76, 0.69, 0.55), (0.64, 0.57, 0.45), smooth(-0.4, 0.4, n1))
        ash = mix((0.42, 0.41, 0.39), (0.70, 0.69, 0.66), smooth(-0.3, 0.5, n2))
        ash = mix(ash, (0.10, 0.09, 0.085), smooth(0.2, 0.6, n1) * 0.7)
        col = mix(sand, ash, smooth(rad * 0.85, rad * 0.4, rho + 0.03 * n1))
        return col, 0.94 - 0.04 * n2, np.zeros(len(V))

    heightdisk(acc, rad + 0.07, bedz, seed + 1, bedcol, nr=40, K=120, centre=(cx, cy))
    a0 = rng.random() * TAU
    tops = []
    for i in range(n_st):
        a = a0 + TAU * i / n_st + rng.normal(0, 0.08)
        L, W, H = rng.uniform(0.10, 0.14), rng.uniform(0.08, 0.11), rng.uniform(0.10, 0.13)
        c = np.array([cx + math.cos(a) * rad, cy + math.sin(a) * rad, H * 0.45 + 0.01])
        Rz = np.array([[math.cos(a + math.pi / 2), -math.sin(a + math.pi / 2), 0],
                       [math.sin(a + math.pi / 2), math.cos(a + math.pi / 2), 0], [0, 0, 1]])
        kind = "basalt" if rng.random() < 0.6 else "coral"
        base = stone_col(kind)

        def sc(V, N, sd, aux, base=base):
            col, r, b = base(V, N, sd, aux)
            rr = np.hypot(V[:, 0] - cx, V[:, 1] - cy)
            s_ = smooth(rad + 0.02, rad - 0.05, rr) * smooth(-0.5, 0.3, n3(V, 14, sd + 4, 3))
            return mix(col, (0.06, 0.055, 0.05), s_ * 0.9), r, b
        blob(acc, c, (L / 2, W / 2, H / 2), seed + 10 + i, sc, n=22, K=34, amp=0.16, flat=0.55, R=Rz)
        tops.append(c[2] + H * 0.5)
    for j in range(logs):
        a = rng.random() * TAU
        d = np.array([math.cos(a), math.sin(a), 0])
        p_out = np.array([cx, cy, 0]) + d * (rad + 0.12) + np.array([0, 0, 0.06])
        p_in = np.array([cx, cy, 0]) + d * 0.02 + np.array([0, 0, 0.035])
        charred_log(acc, p_out, p_in, rng.uniform(0.016, 0.024), seed + 30 + j, fire_c=(cx, cy), burn_r=(rad * 0.9, 0.03))
    return float(np.median(tops))


def build_desalinator(out, tex):
    """Boiling still: a dented aluminium pot of sea water on a stone hearth; steam leaves through a
    bamboo pipe in the lid, condenses in the cloth-wrapped length that slopes down over a forked
    stick, and fresh water drips into a clay jar."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(6001)
    hx, hy = -0.20, 0.0
    ztop = small_hearth(acc, hx, hy, 0.165, 6010)
    # pot
    pr, ph = 0.150, 0.205
    z0 = ztop - 0.012
    prof = [(0.002, 0.0), (pr - 0.02, 0.0), (pr - 0.004, 0.006), (pr, 0.02), (pr, ph - 0.01), (pr + 0.006, ph - 0.003),
            (pr + 0.006, ph), (pr - 0.002, ph), (pr - 0.002, 0.03), (pr - 0.02, 0.004), (0.002, 0.004)]

    def potsoot(V):
        return smooth(z0 + 0.17, z0 + 0.03, V[:, 2] + 0.03 * n3(V, 8, 6025, 2))

    lathe(acc, prof, 6020, metal_col(soot=potsoot), K=72, centre=(hx, hy, z0), dfn=dents(6021, 9, ph, 0.007))
    # lid with a bamboo pipe through it and a stick handle
    lprof = [(0.002, ph + 0.028), (0.045, ph + 0.026), (pr - 0.01, ph + 0.008), (pr + 0.008, ph + 0.002), (pr + 0.010, ph - 0.002),
             (pr + 0.004, ph - 0.004), (pr - 0.012, ph + 0.004), (0.045, ph + 0.022), (0.002, ph + 0.024)]
    lathe(acc, lprof, 6022, metal_col(base=(0.56, 0.56, 0.55), soot=lambda V: np.full(len(V), 0.25)), K=72,
          centre=(hx, hy, z0), dfn=dents(6023, 3, ph, 0.002))
    # clay seal round the pipe
    lathe(acc, [(0.022, ph + 0.026), (0.040, ph + 0.026), (0.036, ph + 0.045), (0.024, ph + 0.05)], 6024,
          clay_col((0.55, 0.45, 0.36)), K=48, centre=(hx, hy, z0))
    # pipe: up out of the lid, a bend joint, then a long slope down to the jar
    jx = 0.305
    p_a = np.array([hx, hy, z0 + ph + 0.02])
    p_b = np.array([hx + 0.01, hy, z0 + ph + 0.13])
    p_c = np.array([jx - 0.01, hy + 0.0, 0.33])
    Rb = 0.019
    bamboo(acc, p_a, p_b, Rb, 6030, hollow=(False, False))
    bamboo(acc, p_b + (p_c - p_b) / np.linalg.norm(p_c - p_b) * (-0.02), p_c, Rb * 0.92, 6031, hollow=(False, True))
    # joint wrapped in clay and cord
    blob(acc, p_b, (0.032, 0.03, 0.03), 6032, clay_col((0.56, 0.46, 0.37)), n=16, K=24, amp=0.15)
    lash(acc, p_b + np.array([0.0, 0, -0.025]), (0, 0, 1), 0.023, 0.02, 3, 0.003, 6033)
    # condenser: wet cloth wrapped round the slope, tied at both ends
    d = unit(p_c - p_b)
    q0 = p_b + d * 0.10
    q1 = p_b + d * 0.36
    n = 80
    Cw = q0 + (q1 - q0) * np.linspace(0, 1, n)[:, None]

    def wrap_r(S, PHI, P0):
        return 0.003 * np.sin(PHI * 3 + S * 40) + 0.0025 * np.sin(S * 95 + PHI) + 0.002 * n3(P0, 60, 6035, 2).reshape(S.shape)

    sweep(acc, Cw, Rb + 0.007, 6034, cloth_col(base=(0.70, 0.66, 0.56), wet=lambda V: np.full(len(V), 0.85)), K=36,
          rfn=wrap_r, cap_push=(-0.6, -0.6))
    for qq in (q0, q1):
        lash(acc, qq, d, Rb + 0.010, 0.02, 3, 0.0032, 6036 + int(qq[0] * 100))
    # forked stick holding the pipe
    fx = (q1 + p_c) / 2
    fk = np.array([fx[0], fx[1], fx[2] - Rb - 0.012])
    pole(acc, (fk[0] + 0.01, fk[1] + 0.13, 0.0), fk, 0.014, 6040, ends=(0.02, 0.0), taper=0.15, knots=False)
    for sgn in (-1, 1):
        pole(acc, fk, fk + np.array([0.0, sgn * 0.035, 0.065]) + np.array([0.0, 0.006, 0]), 0.009, 6041 + sgn, taper=0.3,
             knots=False)
    # fresh water jar under the pipe
    clay_jar(acc, (jx, 0.0, 0.0), 0.30, 0.125, 6050, water=0.55)
    # a sea-water bucket / coconut-shell dipper next to the hearth
    lathe(acc, [(0.002, 0.0), (0.04, 0.002), (0.065, 0.025), (0.072, 0.05), (0.068, 0.052), (0.06, 0.028), (0.035, 0.01),
                (0.002, 0.008)], 6060, lambda V, N, sd, aux: (mix((0.50, 0.36, 0.22), (0.36, 0.25, 0.15),
                                                                  smooth(-0.4, 0.4, n3(V, 30, sd, 3))),
                                                              np.full(len(V), 0.7), np.full(len(V), 0.2)),
          K=40, centre=(0.14, 0.21, 0.0))
    return finish(acc, "desalinator", "Опреснитель-перегонка: мятая алюминиевая кастрюля с морской водой на каменном "
                  "очаге (угли, зола); пар уходит по бамбуковой трубке через крышку (стык обмазан глиной), "
                  "конденсируется под мокрой тканью на наклонном участке, трубка лежит на рогатине, пресная вода капает "
                  "в глиняный кувшин. Рядом черпак из скорлупы кокоса. Огонь/пар — эффектами: очаг ~(−20, 0, 8 см), "
                  "капля ~(30, 0, 33 см).",
                  tex, out, collision="hull", ao=0.2, piece="desalinator", size_cm=(90, 60, 80))


# ====================================================================== research table


def page_col(seed, kind="text"):
    """Weathered paper with handwritten lines in charcoal / ink, or a sketch."""
    rng = np.random.default_rng(seed)
    words = rng.random((40, 30))

    def f(V, N, sd, aux):
        uv = aux["uv"]
        u, v = uv[:, 0], uv[:, 1]
        n1 = n3(V, 20, sd, 3)
        col = mix((0.86, 0.81, 0.68), (0.78, 0.71, 0.56), smooth(-0.3, 0.5, n1))
        col = mix(col, (0.62, 0.52, 0.36), smooth(0.35, 0.7, n3(V, 6, sd + 1, 2)) * 0.5)      # water-stained
        ink = np.zeros(len(V))
        if kind == "text":
            row = np.floor((u - 0.018) / 0.0075)
            fr = (u - 0.018) / 0.0075 - row
            line = smooth(0.32, 0.12, np.abs(fr - 0.5)) * (row >= 0) * (row < 24) * (u < 0.20)
            wi = np.clip(((v - 0.012) / 0.011).astype(int), 0, 29)
            ri = np.clip(row.astype(int), 0, 39)
            gap = words[ri, wi] > 0.18
            wig = np.sin(v * 900 + row * 3) * 0.5 + 0.5
            inside = (v > 0.012) & (v < 0.012 + 0.011 * (8 + 3 * words[ri, 0]))
            ink = line * gap * inside * (0.55 + 0.45 * wig)
        else:
            # sketch of a fish with a few labels
            cu, cv = u - 0.10, v - 0.075
            body = np.abs((cu / 0.07) ** 2 + (cv / 0.028) ** 2 - 1)
            ink = smooth(0.09, 0.03, body) * (cu > -0.065)
            tail = np.abs(np.abs(cv) - (cu + 0.07) * -0.9) * (cu < -0.06) * (cu > -0.095)
            ink = np.maximum(ink, smooth(0.003, 0.001, tail) * (cu < -0.06) * (cu > -0.095))
            eye = np.hypot(cu - 0.045, cv - 0.006)
            ink = np.maximum(ink, smooth(0.004, 0.002, np.abs(eye - 0.004)))
            for k in range(6):
                fx = -0.04 + k * 0.015
                ink = np.maximum(ink, smooth(0.0012, 0.0004, np.abs(cu - fx - 0.2 * cv)) * (np.abs(cv) < 0.022))
            row = np.floor((u - 0.17) / 0.0075)
            fr = (u - 0.17) / 0.0075 - row
            ink = np.maximum(ink, smooth(0.32, 0.12, np.abs(fr - 0.5)) * (row >= 0) * (row < 4) * (v > 0.015) * (v < 0.11)
                             * (np.sin(v * 700) > -0.6))
        col = mix(col, (0.12, 0.11, 0.10), ink * 0.85)
        return col, 0.9 - 0.1 * ink, np.zeros(len(V))
    return f


def journal(acc, centre, yaw, seed):
    """Open notebook: leather cover, two curved page blocks, a page with a sketch."""
    c = np.asarray(centre, float)
    ca, sa = math.cos(yaw), math.sin(yaw)
    Rz = np.array([[ca, -sa, 0], [sa, ca, 0], [0, 0, 1]])
    W, H = 0.150, 0.215
    # cover: flat leather sheet slightly larger
    nu, nv = 30, 40
    U, Vv = np.meshgrid(np.linspace(-W - 0.012, W + 0.012, nu), np.linspace(-H / 2 - 0.008, H / 2 + 0.008, nv), indexing="ij")
    Pc = np.stack([U, Vv, 0.002 + 0.0015 * np.abs(U) / W], -1) @ Rz.T + c

    def leather(V, N, sd, aux):
        n1 = n3(V, 25, sd, 3)
        col = mix((0.33, 0.20, 0.11), (0.22, 0.13, 0.07), smooth(-0.4, 0.5, n1))
        return col, 0.62 + 0.1 * n1, np.zeros(len(V))
    sheet(acc, Pc, 0.003, seed, leather)
    for side in (-1, 1):
        nu, nv = 70, 100
        s_ = np.linspace(0, 1, nu)
        X = side * (0.004 + s_ * W)
        lift = 0.012 * np.sin(np.minimum(s_ * 3.0, 1.0) * math.pi / 2) * (1 - 0.25 * s_) + 0.004
        Z = 0.004 + lift
        U, Vv = np.meshgrid(X, np.linspace(-H / 2, H / 2, nv), indexing="ij")
        Zg = np.repeat(Z[:, None], nv, 1) + 0.0015 * np.sin(Vv * 25 + side)
        P = np.stack([U, Vv, Zg], -1)
        if side < 0:
            P = P[::-1]
        P = P @ Rz.T + c
        # page block thickness shown by a thicker sheet; top page carries the writing
        sheet(acc, P - np.array([0, 0, 0.003]), 0.005, seed + 2 + side, lambda V, N, sd, aux: (
            np.tile([0.80, 0.75, 0.62], (len(V), 1)), np.full(len(V), 0.9), np.zeros(len(V))))
        sheet(acc, P + np.array([0, 0, 0.0004]), 0.0006, seed + 4 + side, page_col(seed + 6 + side, "text" if side < 0 else "sketch"))


def coil(acc, centre, Rc, r, turns, seed):
    t = np.linspace(0, TAU * turns, int(turns * 90))
    rr = Rc - (t / TAU) * r * 2.1 * 0.5
    z = r + (np.sin(t * 0.5) ** 2) * r * 0.6 + (t / TAU) * r * 0.4
    P = np.stack([np.cos(t) * rr, np.sin(t) * rr, z], -1) + np.asarray(centre, float)
    tail = P[-1] + np.array([0.02, 0.06, -0.002]) * np.linspace(0, 1, 8)[:, None] + np.array([0, 0, 0]) * 0
    P = np.vstack([P, tail[1:] + np.c_[np.zeros(7), np.linspace(0, 0.08, 7), -np.linspace(0, P[-1][2] - np.asarray(centre)[2] - r, 7)]])
    rope(acc, P, r, seed)


def build_research_table(out, tex):
    """Sturdy workbench: four pole legs, lashed rails, top of hand-split boards, a slatted shelf
    below. On top an open journal with notes and a fish sketch, a charcoal stick, a clay bowl of
    seeds, specimen stones and shells, a coil of rope and a mallet."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(6101)
    lx, ly = 0.60, 0.30
    ztop = 0.80
    tb = 0.034
    zb = ztop - tb
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        pole(acc, (sx * lx, sy * ly, 0.0), (sx * lx + rng.normal(0, 0.004), sy * ly + rng.normal(0, 0.004), zb - 0.002), 0.036,
             6110 + i, taper=0.08, crook=0.008, ends=(0.0, 0.0))
    # battens across under the top (Y), beside the legs, and long rails (X)
    Rb = 0.026
    for i, sx in enumerate((-1, 1)):
        x = sx * (lx - 0.062)
        pole(acc, (x, -ly - 0.07, zb - Rb), (x, ly + 0.07, zb - Rb), Rb, 6120 + i, taper=0.05, crook=0.004, ends=(0.02, 0.02))
        for sy in (-1, 1):
            lash(acc, (sx * lx, sy * ly, zb - Rb), (0, 0, 1), 0.037, 0.06, 5, 0.0038, 6125 + i * 2 + int(sy > 0),
                 cross=(0, 1, 0))
    for i, sy in enumerate((-1, 1)):
        y = sy * (ly + 0.060)
        pole(acc, (-lx - 0.09, y, 0.64), (lx + 0.09, y, 0.64), 0.024, 6130 + i, taper=0.06, crook=0.005, ends=(0.03, 0.03))
        y2 = sy * (ly - 0.058)
        pole(acc, (-lx - 0.07, y2, 0.20), (lx + 0.07, y2, 0.20), 0.026, 6132 + i, taper=0.06, crook=0.005, ends=(0.03, 0.03))
        for sx in (-1, 1):
            lash(acc, (sx * lx, sy * ly, 0.64), (0, 0, 1), 0.037, 0.05, 4, 0.0036, 6135 + i * 2 + int(sx > 0), cross=(1, 0, 0))
            lash(acc, (sx * lx, sy * ly, 0.20), (0, 0, 1), 0.037, 0.05, 4, 0.0036, 6140 + i * 2 + int(sx > 0), cross=(1, 0, 0))
    # top boards along X
    y0 = -0.375
    k = 0
    while y0 < 0.37:
        w = min(rng.uniform(0.13, 0.17), 0.375 - y0)
        if w < 0.06:
            break
        board(acc, (-0.69 + rng.normal(0, 0.006), y0 + w / 2, zb + rng.normal(0, 0.0008)),
              (0.69 + rng.normal(0, 0.006), y0 + w / 2, zb + rng.normal(0, 0.0008)), (0, 0, 1), w - 0.006, tb, 6150 + k)
        y0 += w
        k += 1
    # shelf slats across the low rails
    for j, x in enumerate(np.linspace(-0.50, 0.50, 7)):
        board(acc, (x + rng.normal(0, 0.01), -ly + 0.01, 0.226), (x + rng.normal(0, 0.01), ly - 0.01, 0.226), (0, 0, 1), 0.11,
              0.022, 6160 + j)
    # on the shelf: a few split boards and a clay jar
    for j in range(3):
        board(acc, (-0.48, -0.15 + j * 0.095, 0.248 + 0.0 * j), (0.10, -0.15 + j * 0.095 + rng.normal(0, 0.01), 0.248), (0, 0, 1),
              0.09, 0.024, 6170 + j)
    board(acc, (-0.44, -0.10, 0.272), (0.05, -0.04, 0.272), (0, 0, 1), 0.085, 0.022, 6173)
    clay_jar(acc, (0.36, 0.05, 0.248), 0.26, 0.10, 6175, water=0.0)
    # --- items on the table top
    zt = ztop
    journal(acc, (-0.12, -0.02, zt), 0.08, 6180)
    pole(acc, (0.06, -0.15, zt + 0.006), (0.18, -0.12, zt + 0.006), 0.0055, 6181, colfn=lambda V, N, sd, aux: (
        np.tile([0.07, 0.065, 0.06], (len(V), 1)), np.full(len(V), 0.85), np.zeros(len(V))), knots=False, taper=0.3)
    # clay bowl with seeds
    bc = np.array([0.36, 0.14, zt])
    lathe(acc, [(0.002, 0.0), (0.05, 0.0), (0.085, 0.025), (0.105, 0.058), (0.102, 0.062), (0.094, 0.058), (0.076, 0.026),
                (0.045, 0.010), (0.002, 0.010)], 6182, clay_col((0.58, 0.38, 0.26)), K=56, centre=bc)

    def seedcol(V, N, sd, aux):
        n1 = n3(V, 200, sd, 2)
        return mix((0.42, 0.30, 0.16), (0.25, 0.17, 0.09), smooth(-0.5, 0.5, n1)), np.full(len(V), 0.5), np.zeros(len(V))
    for j in range(34):
        a = rng.random() * TAU
        r0 = math.sqrt(rng.random()) * 0.06
        zz = 0.014 + 0.012 * (1 - r0 / 0.06) + rng.random() * 0.012
        blob(acc, bc + np.array([math.cos(a) * r0, math.sin(a) * r0, zz]), (0.009, 0.006, 0.005), 6200 + j, seedcol,
             n=8, K=12, amp=0.1, R=np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]]))
    # specimen stones and a cowrie-like shell
    for j, (x, y) in enumerate(((0.20, 0.22), (0.27, 0.27), (0.13, 0.28))):
        sz = rng.uniform(0.022, 0.036)
        blob(acc, (x, y, zt + sz * 0.45), (sz, sz * 0.8, sz * 0.55), 6240 + j, stone_col("coral" if j != 1 else "basalt"),
             n=18, K=26, amp=0.2, flat=0.6, facets=2)

    def shellcol(V, N, sd, aux):
        n1 = n3(V, 80, sd, 3)
        col = mix((0.90, 0.86, 0.76), (0.62, 0.45, 0.30), smooth(0.0, 0.5, n1))
        return col, np.full(len(V), 0.28), np.zeros(len(V))
    blob(acc, (0.05, 0.25, zt + 0.012), (0.034, 0.022, 0.016), 6250, shellcol, n=24, K=36, amp=0.04, flat=0.7)
    # coil of rope and a mallet
    coil(acc, (0.47, -0.17, zt), 0.085, 0.0075, 4.2, 6260)
    hp0 = np.array([-0.50, 0.20, zt + 0.022])
    hp1 = np.array([-0.30, 0.10, zt + 0.018])
    pole(acc, hp0, hp1, 0.016, 6270, taper=0.1, knots=False, crook=0.004)
    d = unit(hp1 - hp0)
    head_c = hp1 + d * 0.06
    pole(acc, head_c - np.array([-d[1], d[0], 0]) * 0.0 + np.array([0, 0, -0.016]) + np.cross(d, [0, 0, 1]) * 0.06,
         head_c + np.array([0, 0, -0.016]) - np.cross(d, [0, 0, 1]) * 0.06, 0.045, 6271, bark=True, taper=0.02, crook=0.0,
         ends=(0.0, 0.0))
    return finish(acc, "research_table", "Исследовательский стол-верстак: ножки из жердей, обвязки на верёвке, столешница "
                  "из колотых досок, полка из реек внизу (на ней доски и кувшин). На столе — открытый дневник с записями "
                  "и рисунком рыбы, угольный карандаш, глиняная миска с семенами, образцы камней и ракушка, моток "
                  "верёвки, деревянная колотушка. Верх столешницы — 80 см.",
                  tex, out, collision="hull", ao=0.25, piece="research_table", size_cm=(140, 80, 90))


# ====================================================================== chest


def leather_col(base=(0.36, 0.22, 0.12)):
    base = np.asarray(base, float)

    def f(V, N, sd, aux):
        n1 = n3(V, 25, sd, 3)
        n2 = n3(V, 4, sd + 1, 2)
        col = base[None] * (1 + 0.15 * n1 + 0.12 * n2)[:, None]
        return col, 0.6 + 0.12 * n1, np.zeros(len(V))
    return f


def band(acc, C, side, w, t, seed, colfn):
    """Flat band along C (n,3); `side` (n,3) the width direction."""
    C = np.asarray(C, float)
    side = unit(np.asarray(side, float))
    n = len(C)
    Tg = unit(np.gradient(C, axis=0))
    nrm = unit(np.cross(Tg, side))
    u = np.linspace(-0.5, 0.5, 6)
    P = C[:, None, :] + side[:, None, :] * (u[None, :, None] * w)
    sheet(acc, P + nrm[:, None, :] * t / 2, t, seed, colfn)


def build_chest(out, tex):
    """Plank chest: four corner posts, side and end boards, a bottom on two skids, a lid of boards
    with three battens on leather-strap hinges, rope handles at the ends and a peg-and-loop latch."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(6201)
    hx, hy, hz = 0.44, 0.245, 0.53
    bt = 0.022
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        x, y = sx * (hx - bt - 0.024), sy * (hy - bt - 0.024)
        board(acc, (x, y - 0.0, 0.035), (x, y, hz), (sx, 0, 0), 0.046, 0.044, 6210 + i)
    for i, sx in enumerate((-1, 1)):
        board(acc, (sx * (hx - 0.09), -hy, 0.0), (sx * (hx - 0.09), hy, 0.0), (0, 0, 1), 0.07, 0.035, 6215 + i)
    for j, x in enumerate(np.linspace(-hx + 0.08, hx - 0.08, 6)):
        board(acc, (x, -hy + 0.005, 0.035), (x, hy - 0.005, 0.035), (0, 0, 1), 0.15, 0.02, 6218 + j)
    rows = 4
    hb = (hz - 0.035) / rows
    for r in range(rows):
        z = 0.035 + hb * (r + 0.5)
        for sy in (-1, 1):
            board(acc, (-hx, sy * (hy - bt), z), (hx, sy * (hy - bt), z), (0, sy, 0), hb - 0.004, bt, 6230 + r * 2 + int(sy > 0))
        for sx in (-1, 1):
            board(acc, (sx * (hx - bt), -hy + bt + 0.001, z), (sx * (hx - bt), hy - bt - 0.001, z), (sx, 0, 0), hb - 0.004, bt,
                  6240 + r * 2 + int(sx > 0))
    # lid: boards along X, slightly bowed, three battens across
    zl = hz + 0.004
    nl = 4
    wl = (2 * hy + 0.03) / nl
    for j in range(nl):
        y = -hy - 0.015 + wl * (j + 0.5)
        board(acc, (-hx - 0.015, y, zl), (hx + 0.015, y, zl), (0, 0, 1), wl - 0.005, 0.024, 6250 + j)
    for j, x in enumerate((-hx + 0.09, 0.0, hx - 0.09)):
        board(acc, (x, -hy - 0.012, zl + 0.024), (x, hy + 0.012, zl + 0.024), (0, 0, 1), 0.07, 0.022, 6255 + j)
    # leather hinges over the back edge
    for j, x in enumerate((-hx + 0.2, hx - 0.2)):
        C = np.array([[x, hy - 0.11, zl + 0.025], [x, hy - 0.05, zl + 0.025], [x, hy - 0.005, zl + 0.025],
                      [x, hy + 0.005, zl + 0.018], [x, hy + 0.007, zl + 0.004], [x, hy + 0.004, zl - 0.02],
                      [x, hy + 0.002, zl - 0.07], [x, hy + 0.002, zl - 0.11]])
        band(acc, C, np.tile([1.0, 0, 0], (len(C), 1)), 0.05, 0.004, 6260 + j, leather_col())
    # rope handles on the ends: loop out through two holes
    for j, sx in enumerate((-1, 1)):
        xs = sx * (hx + 0.004)
        a = np.linspace(0, math.pi, 24)
        C = np.stack([xs + sx * 0.035 * np.sin(a), -0.08 * np.cos(a), 0.40 - 0.035 * np.sin(a)], -1)
        C = np.vstack([[xs - sx * 0.03, -0.08, 0.40], C, [xs - sx * 0.03, 0.08, 0.40]])
        rope(acc, C, 0.008, 6270 + j)
        for yy in (-0.08, 0.08):
            blob(acc, (xs - sx * 0.006, yy, 0.40), (0.006, 0.016, 0.016), 6275 + j * 2 + int(yy > 0), rope_col(), n=10, K=14,
                 amp=0.2)
    # latch: wooden peg on the front, rope loop from the lid
    board(acc, (-0.03, -hy - 0.001, hz - 0.08), (0.03, -hy - 0.001, hz - 0.08), (0, -1, 0), 0.03, 0.02, 6280)
    pole(acc, (0.0, -hy - 0.02, hz - 0.08), (0.0, -hy - 0.055, hz - 0.08), 0.008, 6281, knots=False, taper=0.1)
    a = np.linspace(-0.3, math.pi + 0.3, 30)
    C = np.stack([0.022 * np.cos(a), -hy - 0.03 + 0 * a, zl + 0.005 - 0.07 - 0.03 * np.sin(a)], -1)
    C = np.vstack([[[-0.022, -hy - 0.012, zl + 0.03], [-0.024, -hy - 0.02, zl + 0.0]], C[::-1],
                   [[0.024, -hy - 0.02, zl + 0.0], [0.022, -hy - 0.012, zl + 0.03]]])
    rope(acc, C, 0.004, 6282)
    return finish(acc, "chest", "Сундук из досок: угловые стойки, доски бортов и торцов, дно на двух полозьях, крышка "
                  "из досок с тремя планками на кожаных петлях, верёвочные ручки по торцам, застёжка — колышек и петля. "
                  "Крышка закрыта; ось петель — задняя кромка, Y = +24,5 см, Z = 53 см.",
                  tex, out, collision="hull", ao=0.2, piece="chest", size_cm=(100, 60, 70))


# ====================================================================== bed


def build_bed(out, tex):
    """Log bed: four corner posts, side and end rails lashed, rope webbing laced between the side
    rails, a stuffed sailcloth mattress, a pillow and a folded woollen blanket at the foot."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(6301)
    hx, hy = 0.44, 0.94
    zr = 0.27
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        top = 0.52 if sy > 0 else 0.40
        pole(acc, (sx * hx, sy * hy, 0.0), (sx * hx, sy * hy, top), 0.045, 6310 + i, ends=(0.0, 0.04), taper=0.08, crook=0.006)
    for i, sx in enumerate((-1, 1)):
        pole(acc, (sx * (hx - 0.005), -hy - 0.05, zr), (sx * (hx - 0.005), hy + 0.05, zr), 0.038, 6320 + i, crook=0.006,
             taper=0.06, ends=(0.03, 0.03))
    for i, sy in enumerate((-1, 1)):
        y = sy * (hy - 0.07)
        pole(acc, (-hx - 0.04, y, zr - 0.045), (hx + 0.04, y, zr - 0.045), 0.032, 6324 + i, crook=0.005, taper=0.05,
             ends=(0.03, 0.03))
        if sy > 0:
            pole(acc, (-hx - 0.04, sy * hy, 0.46), (hx + 0.04, sy * hy, 0.46), 0.03, 6326, crook=0.004, taper=0.05,
                 ends=(0.03, 0.03))
        for sx in (-1, 1):
            lash(acc, (sx * hx, sy * hy, zr), (0, 0, 1), 0.046, 0.07, 5, 0.004, 6330 + i * 2 + int(sx > 0), cross=(0, 1, 0))
    lash(acc, (-hx, hy, 0.46), (0, 0, 1), 0.046, 0.05, 4, 0.004, 6336, cross=(1, 0, 0))
    lash(acc, (hx, hy, 0.46), (0, 0, 1), 0.046, 0.05, 4, 0.004, 6337, cross=(1, 0, 0))
    # rope webbing: zig-zag lacing round the side rails
    ys = np.linspace(-hy + 0.12, hy - 0.12, 17)
    pts = []
    Rw = 0.044
    for k, y in enumerate(ys):
        sx = -1 if k % 2 == 0 else 1
        for aa in np.linspace(math.pi / 2, -1.5 * math.pi, 14):
            pts.append((sx * (hx - 0.005) + sx * Rw * math.cos(aa), y + 0.02 * (math.pi / 2 - aa) / (2 * math.pi), zr + Rw * math.sin(aa)))
    rope(acc, np.array(pts), 0.0055, 6340, caps=(True, True))
    # mattress: stuffed canvas, tufted
    def mat_col(V, N, sd, aux):
        col, r, b = cloth_col(base=(0.70, 0.66, 0.56))(V, N, sd, aux)
        stripe = (np.sin(V[:, 0] * 2 * math.pi / 0.09) > 0.55) * (np.abs(V[:, 2] - (zr + 0.09)) < 0.2)
        col = mix(col, (0.38, 0.36, 0.40), stripe * 0.55)
        return col, r, b
    cm = np.array([0.0, -0.02, zr + 0.105])
    blob(acc, cm, (0.43, 0.90, 0.075), 6350, mat_col, n=60, K=160, amp=0.03, sq=(0.18, 0.35), fscale=2.5)
    # pillow
    blob(acc, (0.0, hy - 0.22, zr + 0.21), (0.27, 0.15, 0.055), 6351, cloth_col(base=(0.80, 0.76, 0.66)), n=30, K=60,
         amp=0.06, sq=(0.35, 0.5), fscale=2.0)
    # folded blanket at the foot
    def wool(V, N, sd, aux):
        n1 = n3(V, 120, sd, 2)
        n2 = n3(V, 5, sd + 1, 2)
        col = mix((0.48, 0.18, 0.12), (0.36, 0.13, 0.09), smooth(-0.4, 0.4, n2))
        chk = (np.sin(V[:, 0] * 2 * math.pi / 0.14) > 0.8) | (np.sin(V[:, 1] * 2 * math.pi / 0.14) > 0.8)
        col = mix(col, (0.18, 0.12, 0.09), chk * 0.6)
        return col * (1 + 0.08 * n1)[:, None], np.full(len(V), 0.95), np.zeros(len(V))
    blob(acc, (0.0, -hy + 0.30, zr + 0.21), (0.41, 0.16, 0.034), 6352, wool, n=30, K=80, amp=0.04, sq=(0.22, 0.45), fscale=2.0)
    return finish(acc, "bed", "Кровать из брёвен: четыре стойки (изголовье выше, с перекладиной), продольные и "
                  "поперечные брусья на верёвочных обвязках, верёвочная сетка, набитый матрас из парусины в полоску, "
                  "подушка и сложенное шерстяное одеяло в ногах. Изголовье — +Y.",
                  tex, out, collision="hull", ao=0.25, piece="bed", size_cm=(100, 200, 55))


# ====================================================================== drying rack / spit / smoker


def fish_fillet_col(facing):
    facing = np.asarray(facing, float)

    def f(V, N, sd, aux):
        n1 = n3(V, 40, sd, 3)
        n2 = n3(V, 8, sd + 1, 2)
        skin = (N @ facing) < 0
        flesh = mix((0.56, 0.33, 0.19), (0.38, 0.20, 0.11), smooth(-0.4, 0.5, n2))
        flesh = mix(flesh, (0.70, 0.52, 0.34), smooth(0.35, 0.75, n1) * 0.35)            # salt crust / fat
        sk = mix((0.46, 0.46, 0.44), (0.24, 0.25, 0.25), smooth(-0.3, 0.4, n2))
        col = np.where(skin[:, None], sk, flesh)
        r = np.where(skin, 0.5, 0.6) + 0.05 * n1
        return col, r, np.zeros(len(V))
    return f


def hang_fillet(acc, top, L, W, seed, yaw=0.0):
    """Split, dried fish hanging head-up from a cord: a shaped, cupped sheet."""
    rng = np.random.default_rng(seed)
    nu, nv = 40, 18
    u = np.linspace(0, 1, nu)
    v = np.linspace(-1, 1, nv)
    U, Vv = np.meshgrid(u, v, indexing="ij")
    # hung by the tail: forked tail fin at the top, narrow wrist, body widening to the split head
    body = np.sin(np.clip((U - 0.14) / 0.86, 0, 1) * math.pi * 0.62) ** 0.8
    head = 1 - 0.35 * smooth(0.82, 1.0, U)
    wprof = W * (0.13 + 0.87 * body * head)
    tailw = W * 0.55 * smooth(0.10, 0.0, U)
    wprof = np.maximum(wprof, tailw)
    fork = smooth(0.06, 0.0, U) * smooth(0.25, 0.0, np.abs(Vv))
    X = Vv * wprof / 2
    Z = -U * L - fork * L * 0.06
    Y = 0.012 * (Vv ** 2) - 0.008 + 0.004 * np.sin(U * 9 + seed) + 0.002 * n3(np.stack([X, Z, 0 * X], -1).reshape(-1, 3), 30,
                                                                              seed, 2).reshape(X.shape)
    P = np.stack([X, Y, Z], -1)
    ca, sa = math.cos(yaw), math.sin(yaw)
    Rz = np.array([[ca, -sa, 0], [sa, ca, 0], [0, 0, 1]])
    P = P @ Rz.T + np.asarray(top, float) + np.array([0, 0, -0.04])
    sheet(acc, P, 0.006, seed, fish_fillet_col(Rz @ np.array([0, -1.0, 0])))
    rope(acc, np.array([np.asarray(top, float) + np.array([0, 0, 0.015]), np.asarray(top, float) + np.array([0, 0, -0.042])]),
         0.0025, seed + 1, K=8)


def drape(acc, centre, axis, R, hang, w, seed, colfn, thick=0.003):
    """Strip hung over a horizontal round bar (axis direction), both ends hanging down."""
    axis = unit(np.asarray(axis, float))
    side = unit(np.cross([0, 0, 1.0], axis))
    rng = np.random.default_rng(seed)
    ha, hb = hang * rng.uniform(0.7, 1.0), hang * rng.uniform(0.8, 1.1)
    a = np.linspace(0, math.pi, 16)
    arc = [np.asarray(centre, float) + side * math.cos(t) * (R + thick) + np.array([0, 0, 1.0]) * math.sin(t) * (R + thick)
           for t in a]
    downA = [arc[0] + np.array([0, 0, -ha * k / 14]) + side * 0.01 * math.sin(k / 3) for k in range(1, 15)]
    downB = [arc[-1] + np.array([0, 0, -hb * k / 14]) - side * 0.01 * math.sin(k / 3.5) for k in range(1, 15)]
    C = np.array(downA[::-1] + arc + downB)
    nv = 7
    vv = np.linspace(-0.5, 0.5, nv)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    wv = w * (1 + 0.15 * np.sin(s * 23 + seed))
    P = C[:, None, :] + axis[None, None, :] * (vv[None, :, None] * wv[:, None, None])
    P += np.array([0, 0, 1.0]) * 0 + side * (0.004 * np.sin(vv * 6 + s[:, None] * 30))[..., None]
    sheet(acc, P, thick, seed, colfn)


def kelp_col(V, N, sd, aux):
    n1 = n3(V, 20, sd, 3)
    col = mix((0.25, 0.22, 0.11), (0.16, 0.14, 0.07), smooth(-0.4, 0.4, n1))
    col = mix(col, (0.62, 0.60, 0.52), smooth(0.45, 0.8, n3(V, 60, sd + 1, 2)) * 0.5)        # salt bloom
    return col, 0.45 + 0.1 * n1, np.zeros(len(V))


def meat_col(V, N, sd, aux):
    n1 = n3(V, 30, sd, 3)
    col = mix((0.42, 0.16, 0.10), (0.26, 0.09, 0.06), smooth(-0.4, 0.5, n1))
    return col, 0.5 + 0.1 * n1, np.zeros(len(V))


def build_drying_rack(out, tex):
    """Two A-frames of poles lashed at the crossing, a ridge pole in the crotches and two lower
    bars; split fish hang from the ridge, kelp and strips of meat are draped over the bars."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(6401)
    xa = 0.80
    apex = 1.38
    for i, x in enumerate((-xa, xa)):
        for j, sy in enumerate((-1, 1)):
            pole(acc, (x + rng.normal(0, 0.01), sy * 0.27, 0.0), (x, -sy * 0.03, apex + 0.10), 0.03, 6410 + i * 2 + j,
                 ends=(0.0, 0.05), taper=0.2, crook=0.012)
        lash(acc, (x, 0.0, apex - 0.005), (1, 0, 0), 0.032, 0.05, 5, 0.004, 6415 + i)
    Rr = 0.028
    pole(acc, (-0.90, 0.0, apex + 0.035), (0.90, 0.0, apex + 0.035), Rr, 6420, taper=0.12, crook=0.006, ends=(0.03, 0.03))
    zl = 0.92
    for j, sy in enumerate((-1, 1)):
        y = sy * (0.27 - 0.30 * zl / (apex + 0.10)) + sy * 0.04
        pole(acc, (-0.90, y, zl), (0.90, y, zl), 0.02, 6425 + j, taper=0.1, crook=0.006, ends=(0.03, 0.03))
        for x in (-xa, xa):
            lash(acc, (x, y - sy * 0.03, zl), (1, 0, 0), 0.022, 0.04, 4, 0.0035, 6428 + j * 2 + int(x > 0), cross=(0, 0, 1))
    for k, x in enumerate(np.linspace(-0.6, 0.6, 5)):
        hang_fillet(acc, (x + rng.normal(0, 0.02), 0.0, apex + 0.035 - Rr), rng.uniform(0.32, 0.40), rng.uniform(0.13, 0.16),
                    6440 + k * 3, yaw=rng.normal(0, 0.25))
    for j, sy in enumerate((-1, 1)):
        y = sy * (0.27 - 0.30 * zl / (apex + 0.10)) + sy * 0.04
        for k, x in enumerate(np.linspace(-0.62, 0.62, 7)):
            colf = kelp_col if (k + j) % 3 != 1 else meat_col
            drape(acc, (x + rng.normal(0, 0.03), y, zl), (1, 0, 0), 0.02, rng.uniform(0.22, 0.34),
                  rng.uniform(0.05, 0.08) if colf is kelp_col else 0.04, 6460 + j * 10 + k, colf, thick=0.004)
    return finish(acc, "drying_rack", "Сушилка: две А-образные рамы из жердей, связанные в перекрестье, конёк в развилках "
                  "и две нижние перекладины. На коньке висят распластанные вяленые рыбы на шнурках, на перекладинах — "
                  "сушёные водоросли и полоски мяса.",
                  tex, out, collision="hull", ao=0.25, piece="drying_rack", size_cm=(180, 60, 150))


def forked(acc, base, fork_z, seed, R=0.028, prong=0.10, spread=0.06, axis=(0, 1, 0)):
    """Forked upright: a pole to fork_z, two short prongs opening along `axis`."""
    base = np.asarray(base, float)
    ax = unit(np.asarray(axis, float))
    fk = base + np.array([0, 0, fork_z])
    pole(acc, base, fk + np.array([0, 0, 0.01]), R, seed, taper=0.15, crook=0.01, ends=(0.0, 0.0))
    for k, sg in enumerate((-1, 1)):
        pole(acc, fk - np.array([0, 0, 0.015]), fk + ax * sg * spread + np.array([0, 0, prong]), R * 0.62, seed + 1 + k, taper=0.35,
             knots=False, ends=(0.0, 0.025))
    return fk


def build_spit_roast(out, tex):
    """Cooking spit: a stone-ringed cooking fire between two forked uprights; a green-wood spit
    with a cranked handle rests in the forks. Food on the spit and the flames come from the game."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(6501)
    small_hearth(acc, 0.0, 0.0, 0.21, 6510, n_st=8, logs=4)
    zs = 0.50
    for i, x in enumerate((-0.58, 0.58)):
        forked(acc, (x, 0.0, 0.0), zs - 0.02, 6520 + i * 5, axis=(0, 1, 0))
    Rs = 0.016
    zsp = zs + Rs + 0.005
    pole(acc, (-0.66, 0.0, zsp), (0.60, 0.0, zsp), Rs, 6530, taper=0.08, crook=0.003, knots=True, ends=(0.05, 0.0),
         colfn=wood_col((0.56, 0.47, 0.34), silver=0.1))
    # crank: a short arm and handle lashed to the end
    pole(acc, (0.60, 0.0, zsp), (0.66, 0.0, zsp - 0.11), 0.012, 6531, knots=False, taper=0.1)
    pole(acc, (0.66, -0.02, zsp - 0.11), (0.66, 0.09, zsp - 0.11), 0.011, 6532, knots=False, taper=0.05)
    lash(acc, (0.60, 0.0, zsp), (1, 0, 0), Rs, 0.03, 4, 0.0028, 6533)
    # soot on the uprights near the fire is done by the hearth; a spare skewer and a flat stone
    pole(acc, (-0.30, 0.30, 0.012), (0.10, 0.36, 0.012), 0.007, 6540, knots=False, taper=0.4, ends=(0.0, 0.03))
    blob(acc, (0.36, -0.27, 0.02), (0.11, 0.08, 0.025), 6541, stone_col("basalt"), n=18, K=30, amp=0.1, flat=0.6, facets=2)
    return finish(acc, "spit_roast", "Вертел: очаг в кольце камней между двумя рогатинами, вертел из сырой жерди с "
                  "ручкой-воротом. Ось вертела: X, Z = 52 см (сюда игра вешает еду); огонь — эффектом, точка ~(0, 0, 8 см).",
                  tex, out, collision="hull", ao=0.25, piece="spit_roast", size_cm=(140, 90, 85))


def palm_leaflet(acc, base, down, side, L, W, seed, colfn):
    """One drooping palm leaflet as a thin folded blade."""
    down, side = unit(np.asarray(down, float)), unit(np.asarray(side, float))
    nrm = unit(np.cross(side, down))
    t = np.linspace(0, 1, 9)
    v = np.linspace(-1, 1, 5)
    T, Vv = np.meshgrid(t, v, indexing="ij")
    w = W * np.sin(np.clip(T * 1.25 + 0.05, 0, 1) * math.pi) ** 0.7 * (1 - 0.6 * T) + 0.002
    P = (np.asarray(base, float) + down * (T * L)[..., None] + side * (Vv * w / 2)[..., None]
         + nrm * (-0.004 * np.abs(Vv) + 0.03 * T ** 2)[..., None])
    sheet(acc, P, 0.0018, seed, colfn)


def frond_col(dry):
    def f(V, N, sd, aux):
        n1 = n3(V, 14, sd, 3)
        green = mix((0.40, 0.42, 0.20), (0.30, 0.33, 0.14), smooth(-0.4, 0.4, n1))
        tan = mix((0.66, 0.58, 0.40), (0.52, 0.44, 0.28), smooth(-0.4, 0.4, n1))
        col = mix(green, tan, dry)
        return col, 0.62 + 0.1 * n1, np.zeros(len(V))
    return f


def build_smoker(out, tex):
    """Smoke tent: four poles leaned together and lashed at the top, the back and sides thatched
    with palm leaflets, two lattice racks of fish inside, a smouldering fire with green leaves."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(6601)
    hx, hy, zt = 0.50, 0.45, 1.66
    corners = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    top = np.array([0.0, 0.03, zt - 0.08])
    for i, (x, y) in enumerate(corners):
        d = unit(top - np.array([x, y, 0]))
        pole(acc, (x, y, 0.0), top + d * 0.10, 0.03, 6610 + i, taper=0.25, crook=0.01, ends=(0.0, 0.04))
    lash(acc, top, (0, 0, 1), 0.05, 0.08, 6, 0.0045, 6615)

    def on_side(c0, c1, z):
        f = z / (zt - 0.08)
        p0 = np.array([c0[0], c0[1], 0]) * (1 - f) + top * f
        p1 = np.array([c1[0], c1[1], 0]) * (1 - f) + top * f
        return p0, p1
    # racks: two levels of cross sticks lashed to the poles
    for lev, z in enumerate((0.78, 1.08)):
        f = z / (zt - 0.08)
        q = [np.array([x, y, 0]) * (1 - f) + top * f for (x, y) in corners]
        for k in range(4):
            a, b = q[k], q[(k + 1) % 4]
            dd = unit(b - a)
            pole(acc, a - dd * 0.05, b + dd * 0.05, 0.016, 6620 + lev * 10 + k, knots=False, taper=0.1, ends=(0.02, 0.02))
        for j, t in enumerate(np.linspace(0.18, 0.82, 5)):
            a = q[0] * (1 - t) + q[3] * t
            b = q[1] * (1 - t) + q[2] * t
            pole(acc, a + np.array([0, 0, 0.026]), b + np.array([0, 0, 0.026]), 0.010, 6630 + lev * 10 + j, knots=False,
                 taper=0.1)
        # fillets lying across the sticks
        span_y = (q[3][1] - q[0][1])
        for j in range(3):
            cx = (q[0][0] + q[1][0]) / 2 + (j - 1) * (q[1][0] - q[0][0]) * 0.28
            nu, nv = 26, 12
            U, Vv = np.meshgrid(np.linspace(-0.5, 0.5, nu), np.linspace(-1, 1, nv), indexing="ij")
            L = span_y * 0.62
            W = 0.12
            w = W * np.cos(U * math.pi * 0.9) ** 0.5
            P = np.stack([cx + Vv * w / 2, (q[0][1] + q[3][1]) / 2 + U * L,
                          z + 0.045 + 0.008 * np.cos(Vv * 1.5) + 0.004 * np.sin(U * 12 + j)], -1)
            sheet(acc, P, 0.007, 6650 + lev * 10 + j, fish_fillet_col(np.array([0, 0, 1.0])))
    # thatch on the back (+Y) and the two sides; front (-Y) left open
    fcol = [frond_col(d) for d in (0.15, 0.45, 0.8)]
    k = 0
    for side_i in (1, 2, 3):
        c0, c1 = corners[side_i], corners[(side_i + 1) % 4]
        for z in np.arange(0.12, zt - 0.22, 0.075):
            p0, p1 = on_side(c0, c1, z + 0.06)
            # horizontal batten (rib of the frond) carrying the leaflets
            pole(acc, p0, p1, 0.006, 6700 + k, knots=False, taper=0.3, colfn=frond_col(0.6))
            outward = unit(np.cross(p1 - p0, top - (p0 + p1) / 2))
            n = int(np.linalg.norm(p1 - p0) / 0.019)
            for j in range(n):
                t = (j + rng.random() * 0.6) / n
                b = p0 * (1 - t) + p1 * t + outward * 0.012
                dn = unit(np.array([0, 0, -1.0]) + outward * 0.25 + unit(p1 - p0) * rng.normal(0.25, 0.12) + rng.normal(0, 0.06, 3))
                sd = unit(np.cross(outward, dn))
                palm_leaflet(acc, b, dn, sd, rng.uniform(0.17, 0.22), rng.uniform(0.032, 0.044), 6800 + k * 50 + j,
                             fcol[int(rng.integers(3))])
            k += 1
    # smouldering fire with a heap of green leaves on top
    small_hearth(acc, 0.0, 0.0, 0.15, 6900, n_st=6, logs=3)
    for j in range(9):
        a = rng.random() * TAU
        b = np.array([math.cos(a) * 0.05, math.sin(a) * 0.05, 0.06])
        palm_leaflet(acc, b, unit([math.cos(a), math.sin(a), -0.2]), unit([-math.sin(a), math.cos(a), 0]), 0.12, 0.03,
                     6950 + j, frond_col(0.05))
    return finish(acc, "smoker", "Коптильня-шалаш: четыре жерди сведены и связаны вверху, задняя и боковые стороны "
                  "покрыты пальмовыми листьями, спереди вход. Внутри две решётки из прутьев с рыбой, внизу тлеющий "
                  "очаг, прикрытый зелёными листьями. Дым — эффектом, точка ~(0, 0, 10 см).",
                  tex, out, collision="hull", ao=0.3, piece="smoker", size_cm=(110, 100, 170))


# ====================================================================== smelter


def furnace_clay(z0, z1):
    def f(V, N, sd, aux):
        n1 = n3(V, 4.0, sd)
        n2 = n3(V, 22.0, sd + 1, 3)
        h = np.clip((V[:, 2] - z0) / (z1 - z0), 0, 1)
        col = mix((0.66, 0.50, 0.36), (0.55, 0.40, 0.28), smooth(-0.4, 0.4, n1))
        col = mix(col, (0.74, 0.62, 0.48), smooth(0.3, 0.7, n2) * 0.4)
        # heat: red-orange fired band, then soot and black glassy vitrified rim at the top
        col = mix(col, (0.62, 0.30, 0.17), smooth(0.35, 0.75, h) * smooth(-0.2, 0.4, n1) * 0.6)
        soot = smooth(0.55, 0.95, h + 0.12 * n1)
        col = mix(col, (0.08, 0.07, 0.065), soot * 0.85)
        glaze = smooth(0.93, 1.0, h) * smooth(-0.2, 0.3, n2)
        col = mix(col, (0.10, 0.12, 0.10), glaze)
        # drying cracks
        cr = smooth(0.035, 0.0, np.abs(n3(V, 7.0, sd + 5, 2))) * smooth(0.2, 0.5, n3(V, 2.0, sd + 6, 1) + 0.3)
        col = mix(col, col * 0.35, cr * 0.8)
        r = 0.88 - 0.55 * glaze
        return col, r, np.zeros(len(V))
    return f


def ring_course(acc, R, z, n, seed, gap=None, size=(0.17, 0.12, 0.12), kind_p=0.5, colwrap=None, phase=0.0):
    rng = np.random.default_rng(seed)
    tops = []
    for i in range(n):
        a = phase + TAU * i / n + rng.normal(0, 0.03)
        if gap is not None and abs(np.angle(np.exp(1j * (a - gap[0])))) < gap[1]:
            continue
        L, W, H = size[0] * rng.uniform(0.85, 1.15), size[1] * rng.uniform(0.85, 1.15), size[2] * rng.uniform(0.85, 1.1)
        c = np.array([math.cos(a) * R, math.sin(a) * R, z + H * 0.45])
        Rz = np.array([[math.cos(a + math.pi / 2), -math.sin(a + math.pi / 2), 0],
                       [math.sin(a + math.pi / 2), math.cos(a + math.pi / 2), 0], [0, 0, 1]])
        kind = "coral" if rng.random() < kind_p else "basalt"
        cf = stone_col(kind) if colwrap is None else colwrap(stone_col(kind))
        blob(acc, c, (L / 2, W / 2, H / 2), seed + 1 + i, cf, n=22, K=34, amp=0.14, flat=0.5, R=Rz, facets=3, fscale=1.3)
        tops.append(z + H * 0.9)
    return float(np.median(tops))


def build_smelter(out, tex):
    """Bloomery furnace: a clay shaft on a dry-stone plinth with an arched tapping opening at the
    front (+X), a clay tuyere fed by two pot bellows, charcoal, ore and a lump of slag."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(7001)
    gap = (0.0, 0.42)

    def mortar(base):
        def f(V, N, sd, aux):
            col, r, b = base(V, N, sd, aux)
            col = mix(col, (0.62, 0.50, 0.38), smooth(0.2, 0.6, n3(V, 18, sd + 9, 2)) * 0.35)      # clay daub
            return col, r, b
        return f
    z1 = ring_course(acc, 0.37, 0.0, 15, 7010, gap=gap, size=(0.19, 0.14, 0.13), colwrap=mortar)
    z2 = ring_course(acc, 0.36, z1 - 0.015, 14, 7040, gap=(0.0, 0.36), size=(0.18, 0.13, 0.12), colwrap=mortar,
                     phase=TAU / 28)
    zb = z2 - 0.01
    # lintel stone across the opening
    blob(acc, (0.36, 0.0, zb - 0.02), (0.10, 0.25, 0.05), 7070, stone_col("basalt"), n=20, K=40, amp=0.08, sq=(0.5, 0.6),
         facets=2)
    # clay shaft
    zt = 1.30
    zs = np.linspace(zb, zt, 22)
    hfrac = (zs - zb) / (zt - zb)
    ro = 0.40 - 0.19 * hfrac ** 0.9
    ri = np.maximum(ro - 0.075 - 0.02 * (1 - hfrac), 0.08)
    prof = [(0.002, zb)] + list(zip(ro, zs)) + [(ro[-1] - 0.01, zt + 0.025), (ri[-1] + 0.01, zt + 0.02)] + \
        list(zip(ri[::-1], zs[::-1]))[:-1] + [(ri[0] * 0.7, zb + 0.06), (0.002, zb + 0.06)]
    prof = np.array(prof)

    def dfn(P, Nr):
        a = np.arctan2(P[:, 1], P[:, 0])
        bulge = 0.010 * n3(P, 3.0, 7081, 3) + 0.004 * n3(P, 12.0, 7082, 2)
        hands = 0.003 * np.sin(P[:, 2] * 60 + 2 * np.sin(a * 5))                       # hand-smoothed coils
        return bulge + hands
    lathe(acc, prof, 7080, furnace_clay(zb, zt), K=96, dfn=dfn)
    # inside the plinth: slag and charcoal bed, visible through the arch
    def slagbed(V, N, sd, aux):
        n1 = n3(V, 30, sd, 3)
        col = mix((0.09, 0.085, 0.08), (0.20, 0.17, 0.15), smooth(-0.3, 0.5, n1))
        col = mix(col, (0.36, 0.18, 0.10), smooth(0.45, 0.8, n1) * 0.5)
        return col, 0.8 - 0.3 * smooth(0.3, 0.7, n1), np.zeros(len(V))
    heightdisk(acc, 0.30, lambda X, Y, rho: 0.03 + 0.012 * n3(np.stack([X, Y, 0 * X], -1).reshape(-1, 3), 15, 7090,
                                                                  2).reshape(X.shape) * 1 - 0.03 * smooth(0.2, 0.30, rho),
               7091, slagbed, nr=24, K=72)
    # tuyere on the -Y side and two pot bellows
    tz = 0.50
    a_in = np.array([0.0, -0.33, tz])
    a_out = np.array([0.0, -0.52, tz - 0.12])
    sweep(acc, np.linspace(a_out, a_in, 20), 0.035, 7100, furnace_clay(0.0, 1.6), K=32, cap_push=(-0.8, -0.8),
          rfn=lambda S, PHI, P0: 0.003 * n3(P0, 20, 7101, 2).reshape(S.shape))
    for j, x in enumerate((-0.20, 0.20)):
        c = np.array([x, -0.47, 0.0])
        lathe(acc, [(0.002, 0.0), (0.09, 0.0), (0.13, 0.05), (0.135, 0.11), (0.14, 0.125), (0.13, 0.125), (0.002, 0.12)],
              7110 + j, clay_col((0.56, 0.40, 0.28)), K=56, centre=c)
        # leather diaphragm tied over the pot, a stick handle in the middle
        blob(acc, c + np.array([0, 0, 0.13]), (0.145, 0.145, 0.035), 7115 + j, leather_col((0.44, 0.30, 0.18)), n=20, K=48,
             amp=0.05, flat=0.1)
        lash(acc, c + np.array([0, 0, 0.115]), (0, 0, 1), 0.137, 0.02, 3, 0.004, 7118 + j)
        pole(acc, c + np.array([0, 0, 0.15]), c + np.array([rng.normal(0, 0.02), 0.02, 0.55]), 0.014, 7120 + j, knots=False,
             taper=0.15)
        # bamboo pipe from the pot to the tuyere mouth
        bamboo(acc, c + np.array([-np.sign(x) * 0.0, 0.11, 0.06]), a_out + np.array([x * 0.15, -0.02, -0.03]), 0.016,
               7125 + j, hollow=(False, False))
    # charcoal pile and ore at the back, a slag lump at the opening
    def coal(V, N, sd, aux):
        n1 = n3(V, 60, sd, 2)
        return mix((0.05, 0.048, 0.045), (0.14, 0.13, 0.12), smooth(-0.3, 0.6, n1)), np.full(len(V), 0.85), np.zeros(len(V))

    def ore(V, N, sd, aux):
        n1 = n3(V, 25, sd, 3)
        col = mix((0.38, 0.20, 0.12), (0.22, 0.12, 0.08), smooth(-0.4, 0.4, n1))
        return col, np.full(len(V), 0.85), np.zeros(len(V))
    for j in range(40):
        a = rng.uniform(0.9, 2.3)
        r0 = rng.uniform(0.48, 0.58)
        s = rng.uniform(0.025, 0.045)
        h = 0.04 * (1 - abs(a - 1.6) / 0.8)
        blob(acc, (math.cos(a) * r0, math.sin(a) * r0, s * 0.4 + rng.random() * h), (s, s * 0.7, s * 0.55), 7200 + j,
             coal if j % 3 else ore, n=10, K=16, amp=0.3, flat=0.6, facets=2, fscale=2.0)

    def slag(V, N, sd, aux):
        n1 = n3(V, 40, sd, 3)
        col = mix((0.13, 0.13, 0.13), (0.30, 0.26, 0.22), smooth(0.0, 0.6, n1))
        return col, 0.35 + 0.4 * smooth(0.0, 0.6, n1), np.zeros(len(V))
    blob(acc, (0.50, 0.05, 0.05), (0.09, 0.07, 0.05), 7300, slag, n=24, K=36, amp=0.35, flat=0.5, fscale=2.5)
    return finish(acc, "smelter", "Плавильня (сыродутный горн): глиняная шахта на сухой каменной кладке с аркой "
                  "выпуска спереди (+X), сверху остеклованный закопчённый край, сопло-фурма сзади (−Y) от двух "
                  "горшковых мехов с кожаными мембранами, кучка древесного угля и руды, кусок шлака у арки. Огонь — "
                  "эффектом: в арке ~(30, 0, 12 см) и над шахтой ~(0, 0, 130 см).",
                  tex, out, collision="hull", ao=0.3, piece="smelter", size_cm=(130, 130, 140))


# ====================================================================== torch, lantern, wall lamp


def cross_foot(acc, seed, L=0.28, z0=0.0):
    """Two notched boards crossed under a post (keeps it standing on a deck)."""
    board(acc, (-L / 2, 0, z0), (L / 2, 0, z0), (0, 0, 1), 0.06, 0.03, seed)
    board(acc, (0, -L / 2, z0 + 0.03), (0, L / 2, z0 + 0.03), (0, 0, 1), 0.06, 0.03, seed + 1)
    for k, (dx, dy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        d = unit(np.array([dx, dy, 0.0]))
        pole(acc, d * 0.11 + np.array([0, 0, 0.06]), np.array([0, 0, 0.28]) + d * 0.025, 0.010, seed + 2 + k, knots=False,
             taper=0.2)


def build_torch(out, tex):
    """Standing torch: a pole on a crossed foot with four struts, the head wrapped in resin-soaked
    coir and cloth, bound with cord, charred at the top."""
    reset_scene()
    acc = SAcc()
    cross_foot(acc, 7401)
    pole(acc, (0, 0, 0.03), (0.004, 0.003, 1.22), 0.024, 7410, taper=0.25, crook=0.006, ends=(0.0, 0.0))
    for k, z in enumerate((0.28,)):
        lash(acc, (0, 0, z), (0, 0, 1), 0.025, 0.03, 4, 0.003, 7420 + k)

    def head(V, N, sd, aux):
        n1 = n3(V, 60, sd, 3)
        n2 = n3(V, 9, sd + 1, 2)
        burn = smooth(1.20, 1.36, V[:, 2] + 0.03 * n2)
        col = mix((0.45, 0.33, 0.18), (0.30, 0.20, 0.10), smooth(-0.4, 0.5, n1))      # resin-soaked fibre
        col = mix(col, (0.07, 0.06, 0.05), burn)
        return col, 0.75 - 0.35 * (1 - burn) * smooth(0.0, 0.6, n2), np.zeros(len(V))
    zs = np.linspace(1.10, 1.37, 40)
    C = np.stack([0 * zs + 0.004, 0 * zs + 0.003, zs], -1)
    rad = 0.036 + 0.012 * np.sin(np.clip((zs - 1.10) / 0.27, 0, 1) * math.pi) ** 0.6 - 0.016 * smooth(1.30, 1.37, zs)

    def rr(S, PHI, P0):
        return 0.004 * np.sin(PHI * 9 + S * 80) + 0.003 * n3(P0, 70, 7431, 2).reshape(S.shape)
    sweep(acc, C, rad, 7430, head, K=48, rfn=rr, cap_push=(0.1, 0.5))
    for z in (1.12, 1.20, 1.28):
        lash(acc, (0.004, 0.003, z), (0, 0, 1), 0.044 + 0.008 * (z > 1.15), 0.02, 3, 0.0028, 7440 + int(z * 100))
    return finish(acc, "torch", "Факел на подставке: шест на крестовине из досок с четырьмя подкосами, головка из "
                  "просмолённой кокосовой мочалы и ткани, обмотанная шнуром, верх обуглен. Огонь — эффектом в точке "
                  "~(0, 0, 135 см).", tex, out, collision="hull", ao=0.2, piece="torch", size_cm=(30, 30, 140))


def tin_lantern(acc, c, seed):
    """Punched-tin lantern made from a salvaged can: cylinder with a punched pattern, cone roof,
    wire bail."""
    c = np.asarray(c, float)
    r, h = 0.065, 0.16

    def punched(V, N, sd, aux):
        col, rr, b, mt = metal_col(base=(0.52, 0.50, 0.46), rust=0.55)(V, N, sd, aux)
        a = np.arctan2(V[:, 1] - c[1], V[:, 0] - c[0])
        z = V[:, 2] - c[2]
        row = np.round(z / 0.016)
        ph = a * r / 0.016 + 0.5 * (row % 2)
        dd = np.hypot((ph - np.round(ph)) * 0.016, z - row * 0.016)
        hole = smooth(0.0032, 0.002, dd) * (z > 0.02) * (z < h - 0.02) * (np.abs(N[:, 2]) < 0.5)
        col = mix(col, (0.02, 0.02, 0.02), hole)
        return col, rr, b, mt * (1 - hole)
    lathe(acc, [(0.002, 0.0), (r - 0.004, 0.0), (r, 0.004), (r, h), (r + 0.004, h + 0.004), (0.03, h + 0.07),
                (0.012, h + 0.075), (0.012, h + 0.085), (0.002, h + 0.088)], seed, punched, K=72, centre=c,
          dfn=dents(seed + 1, 3, h, 0.003))
    a = np.linspace(0, math.pi, 30)
    bail = np.stack([np.cos(a) * 0.05, 0 * a, h + 0.08 + np.sin(a) * 0.07], -1) + c
    sweep(acc, bail, 0.0022, seed + 2, metal_col(base=(0.40, 0.38, 0.35), rust=0.8), K=8)
    return c + np.array([0, 0, h + 0.15])


def build_lantern(out, tex):
    """Lantern post: a pole on a crossed foot with a crook arm at the top, a punched-tin lantern
    hanging from it on a cord."""
    reset_scene()
    acc = SAcc()
    cross_foot(acc, 7501)
    pole(acc, (0, 0, 0.03), (0.0, 0.0, 1.55), 0.026, 7510, taper=0.2, crook=0.006, ends=(0.0, 0.03))
    lash(acc, (0, 0, 0.28), (0, 0, 1), 0.027, 0.03, 4, 0.003, 7511)
    arm0 = np.array([0.0, 0.0, 1.42])
    arm1 = np.array([0.0, 0.0, 1.42]) + np.array([0.0, 0.0, 0.0]) + np.array([0.085, 0.0, 0.05])
    pole(acc, arm0 - np.array([0.03, 0, 0.0]), arm1, 0.012, 7512, knots=False, taper=0.25, ends=(0.0, 0.02))
    lash(acc, arm0, (0, 0, 1), 0.027, 0.05, 5, 0.003, 7513, cross=(1, 0, 0))
    hook = arm1 + np.array([-0.012, 0, -0.012])
    top = tin_lantern(acc, hook - np.array([0, 0, 0.42]), 7520)
    rope(acc, np.array([hook + np.array([0, 0, 0.006]), hook + np.array([0, 0, -0.03]), top - np.array([0, 0, 0.03])]), 0.003,
         7525)
    return finish(acc, "lantern", "Фонарный столб: шест на крестовине, вверху кронштейн-сук, на шнуре висит фонарь из "
                  "жестяной банки с пробитым узором и конусной крышкой. Свет — точечным источником в центре фонаря "
                  "~(8, 0, 113 см).", tex, out, collision="hull", ao=0.2, piece="lantern", size_cm=(30, 30, 160))


def build_wall_lamp(out, tex):
    """Oil lamp stand: a post on a crossed foot with a small shelf bracket holding a clay oil
    lamp (open bowl with a pinched spout and a wick) and a spare shell lamp."""
    reset_scene()
    acc = SAcc()
    cross_foot(acc, 7601, L=0.40)
    pole(acc, (0, 0, 0.03), (0.0, 0.0, 1.30), 0.026, 7610, taper=0.2, crook=0.006, ends=(0.0, 0.03))
    lash(acc, (0, 0, 0.28), (0, 0, 1), 0.027, 0.03, 4, 0.003, 7611)
    zs = 1.16
    board(acc, (0.0, -0.10, zs), (0.0, 0.10, zs), (0, 0, 1), 0.20, 0.022, 7612)
    pole(acc, (0.0, 0.0, zs - 0.16), (0.09, 0.0, zs - 0.004), 0.011, 7613, knots=False, taper=0.1)
    lash(acc, (0, 0, zs - 0.01), (0, 0, 1), 0.027, 0.04, 4, 0.003, 7614, cross=(1, 0, 0))
    c = np.array([0.03, 0.0, zs + 0.022])
    lathe(acc, [(0.002, 0.0), (0.035, 0.0), (0.06, 0.02), (0.065, 0.035), (0.06, 0.038), (0.052, 0.022), (0.03, 0.01),
                (0.002, 0.009)], 7620, clay_col((0.58, 0.40, 0.27), soot=lambda V, N: smooth(0.0, 0.5, (V[:, 0] - 0.07) * 20)),
          K=48, centre=c)
    lathe(acc, [(0.002, 0.024), (0.05, 0.024), (0.05, 0.027), (0.002, 0.027)], 7621,
          lambda V, N, sd, aux: (np.tile([0.30, 0.22, 0.08], (len(V), 1)), np.full(len(V), 0.1), np.zeros(len(V))), K=40,
          centre=c)
    pole(acc, c + np.array([0.03, 0, 0.026]), c + np.array([0.075, 0.0, 0.05]), 0.004, 7622, knots=False, taper=0.0,
         colfn=lambda V, N, sd, aux: (mix((0.8, 0.76, 0.66), (0.08, 0.07, 0.06), smooth(0.06, 0.075, V[:, 0] - c[0])),
                                      np.full(len(V), 0.9), np.zeros(len(V))))
    return finish(acc, "wall_lamp", "Масляная лампа на стойке: шест на крестовине, полочка с подкосом, глиняная лампа с "
                  "маслом и фитилём (носик к +X, закопчён). Огонёк — эффектом на конце фитиля ~(10, 0, 123 см).",
                  tex, out, collision="hull", ao=0.2, piece="wall_lamp", size_cm=(45, 45, 135))


# ====================================================================== furniture


def build_wood_chair(out, tex):
    """Rustic chair: pole legs (the back pair runs up into the backrest), lashed stretchers, a seat of
    split boards and two curved back slats."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(7701)
    hx, hy, zs = 0.22, 0.19, 0.45
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        top = 0.92 if sy > 0 else zs - 0.02
        lean = 0.04 if sy > 0 else 0.0
        pole(acc, (sx * hx, sy * hy - lean * 0.2, 0.0), (sx * hx, sy * hy + lean, top), 0.024, 7710 + i, taper=0.1, crook=0.005,
             ends=(0.0, 0.02))
    for i, (z, axis) in enumerate(((0.16, 0), (0.22, 1), (zs - 0.04, 0), (zs - 0.06, 1))):
        for j, s in enumerate((-1, 1)):
            if axis == 0:
                pole(acc, (-hx - 0.03, s * hy, z), (hx + 0.03, s * hy, z), 0.014, 7720 + i * 2 + j, knots=False, taper=0.05,
                     ends=(0.015, 0.015))
            else:
                pole(acc, (s * hx, -hy - 0.03, z), (s * hx, hy + 0.03, z), 0.014, 7730 + i * 2 + j, knots=False, taper=0.05,
                     ends=(0.015, 0.015))
    for (sx, sy) in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        lash(acc, (sx * hx, sy * hy, zs - 0.05), (0, 0, 1), 0.025, 0.04, 4, 0.0028, 7740 + int(sx > 0) + 2 * int(sy > 0),
             cross=(1, 0, 0))
    for k, x in enumerate(np.linspace(-hx + 0.03, hx - 0.03, 4)):
        board(acc, (x, -hy - 0.02, zs - 0.025), (x, hy + 0.03, zs - 0.025), (0, 0, 1), 0.105, 0.022, 7750 + k)
    for k, z in enumerate((0.66, 0.84)):
        y = hy + 0.04 * (z - zs) / (0.92 - zs) + 0.004
        xs = np.linspace(-hx - 0.02, hx + 0.02, 20)
        C = np.stack([xs, y + 0.018 * (1 - (xs / (hx + 0.02)) ** 2), np.full_like(xs, z)], -1)
        sweep(acc, C, 0.018, 7760 + k, wood_col(), K=20, rfn=lambda S, PHI, P0: -0.006 * np.abs(np.sin(PHI)) ** 3)
        for sx in (-1, 1):
            lash(acc, (sx * hx, y - 0.01, z), (0, 0, 1), 0.025, 0.04, 4, 0.0028, 7765 + k * 2 + int(sx > 0), cross=(1, 0, 0))
    return finish(acc, "wood_chair", "Стул из жердей: задние ножки переходят в спинку, связи на верёвке, сиденье из "
                  "колотых досок, две выгнутые планки спинки (спинка — +Y). Сиденье на высоте 45 см.",
                  tex, out, collision="hull", ao=0.2, piece="wood_chair", size_cm=(54, 54, 94))


def build_wood_table(out, tex):
    """Trestle table: two X-shaped leg pairs lashed at the crossing, a stretcher between them and a
    top of hand-split boards on two cleats."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(7801)
    zt = 0.78
    tb = 0.034
    for i, x in enumerate((-0.44, 0.44)):
        for j, s in enumerate((-1, 1)):
            pole(acc, (x, s * 0.30, 0.0), (x + rng.normal(0, 0.005), -s * 0.30, zt - tb - 0.03), 0.03, 7810 + i * 2 + j,
                 taper=0.1, crook=0.006, ends=(0.03, 0.03))
        lash(acc, (x, 0.0, (zt - tb) / 2 - 0.01), (1, 0, 0), 0.032, 0.06, 5, 0.0035, 7815 + i, cross=(0, 0, 1))
        pole(acc, (x - 0.035, -0.36, zt - tb - 0.024), (x - 0.035, 0.36, zt - tb - 0.024), 0.024, 7817 + i, taper=0.05,
             crook=0.004, ends=(0.02, 0.02))
    pole(acc, (-0.55, 0.0, (zt - tb) / 2 - 0.01), (0.55, 0.0, (zt - tb) / 2 - 0.01), 0.022, 7820, taper=0.08, crook=0.005,
         ends=(0.02, 0.02))
    y0 = -0.375
    k = 0
    while y0 < 0.37:
        w = min(rng.uniform(0.14, 0.18), 0.375 - y0)
        if w < 0.06:
            break
        board(acc, (-0.60, y0 + w / 2, zt - tb), (0.60, y0 + w / 2, zt - tb), (0, 0, 1), w - 0.005, tb, 7830 + k)
        y0 += w
        k += 1
    return finish(acc, "wood_table", "Стол на козлах: две пары скрещённых ножек, связанных верёвкой, продольная связь, "
                  "столешница из колотых досок на двух поперечинах. Верх — 78 см.",
                  tex, out, collision="hull", ao=0.2, piece="wood_table", size_cm=(122, 76, 78))


def basket(acc, c, R, H, seed, n_st=20, dome=False, funnel=False, base_col=(0.58, 0.47, 0.30)):
    """Wicker: n_st vertical stakes and weavers going in and out round them (rings of rope-like
    withies). dome: stakes bend over the top to a ring; funnel: a woven cone entrance going in."""
    c = np.asarray(c, float)
    rng = np.random.default_rng(seed)
    wcol = wood_col(base_col, silver=0.2, var=0.15)
    ang = np.linspace(0, TAU, n_st, endpoint=False)
    rs = 0.006

    def stake_path(a):
        if not dome:
            zz = np.linspace(0, H, 20)
            return np.stack([np.cos(a) * R + 0 * zz, np.sin(a) * R + 0 * zz, zz], -1) + c
        t = np.linspace(0, 1, 30)
        rr = np.where(t < 0.6, R, R * (0.35 + 0.65 * np.cos((t - 0.6) / 0.4 * math.pi / 2)))
        zz = np.where(t < 0.6, t / 0.6 * H * 0.75, H * 0.75 + H * 0.25 * np.sin((t - 0.6) / 0.4 * math.pi / 2))
        return np.stack([np.cos(a) * rr, np.sin(a) * rr, zz], -1) + c
    for i, a in enumerate(ang):
        sweep(acc, stake_path(a), rs, seed + i, wcol, K=8)
    nrow = int((H * (0.75 if dome else 1.0)) / 0.016)
    for r in range(nrow):
        z = 0.012 + r * 0.016
        th = np.linspace(0, TAU, n_st * 8 + 1)
        inout = np.cos(th * n_st / 2 + (r % 2) * math.pi) * rs * 1.3
        P = np.stack([np.cos(th) * (R + inout), np.sin(th) * (R + inout), np.full_like(th, z)], -1) + c
        sweep(acc, P, 0.0055, seed + 100 + r, wood_col((0.62, 0.52, 0.34), silver=0.2, var=0.12), K=8, caps=(False, False))
    if dome:
        top = c + np.array([0, 0, H])
        sweep(acc, np.stack([np.cos(np.linspace(0, TAU, 60)) * R * 0.35, np.sin(np.linspace(0, TAU, 60)) * R * 0.35,
                             np.full(60, H)], -1) + c, 0.008, seed + 300, wcol, K=10, caps=(False, False))
        if funnel:
            for i, a in enumerate(ang[::2]):
                p0 = c + np.array([math.cos(a) * R * 0.35, math.sin(a) * R * 0.35, H])
                p1 = c + np.array([math.cos(a) * R * 0.12, math.sin(a) * R * 0.12, H * 0.45])
                sweep(acc, np.linspace(p0, p1, 10), 0.004, seed + 400 + i, wcol, K=6)


def build_crab_trap(out, tex):
    """Wicker crab pot: a domed basket of bent withies with a funnel entrance in the top, a flat
    stone inside as weight and a coir rope with a coconut-husk float."""
    reset_scene()
    acc = SAcc()
    basket(acc, (0, 0, 0), 0.25, 0.36, 7901, n_st=22, dome=True, funnel=True)
    blob(acc, (0.05, -0.04, 0.03), (0.09, 0.07, 0.025), 7902, stone_col("basalt"), n=16, K=28, amp=0.1, flat=0.6, facets=2)
    rope(acc, np.array([[0.08, 0.0, 0.36], [0.18, 0.05, 0.38], [0.24, 0.12, 0.02], [0.18, 0.22, 0.012], [0.05, 0.27, 0.012]]),
         0.005, 7903)

    def husk(V, N, sd, aux):
        n1 = n3(V, 80, sd, 2)
        return mix((0.46, 0.32, 0.18), (0.30, 0.20, 0.11), smooth(-0.4, 0.4, n1)), np.full(len(V), 0.9), np.zeros(len(V))
    blob(acc, (-0.02, 0.27, 0.05), (0.075, 0.06, 0.05), 7904, husk, n=20, K=30, amp=0.12, flat=0.6, fscale=2.0)
    return finish(acc, "crab_trap", "Плетёная крабовая ловушка: купол из гнутых прутьев с воронкой-входом сверху, "
                  "внутри плоский камень-груз, кокосовая верёвка и поплавок из кокосовой шелухи.",
                  tex, out, collision="hull", ao=0.25, piece="crab_trap", size_cm=(60, 60, 40))


def build_storage_shelf(out, tex):
    """Open shelving: four posts, three board shelves on lashed rails, a diagonal brace on the back;
    jars, a basket, coconuts and a coil of rope on the shelves."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(8001)
    hx, hy, H = 0.66, 0.22, 1.54
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        pole(acc, (sx * hx, sy * hy, 0.0), (sx * hx, sy * hy, H), 0.032, 8010 + i, taper=0.1, crook=0.005, ends=(0.0, 0.03))
    levels = (0.10, 0.62, 1.12)
    for li, z in enumerate(levels):
        for sy in (-1, 1):
            pole(acc, (-hx - 0.05, sy * (hy - 0.03), z - 0.02), (hx + 0.05, sy * (hy - 0.03), z - 0.02), 0.020,
                 8020 + li * 2 + int(sy > 0), taper=0.05, crook=0.004, ends=(0.02, 0.02))
            for sx in (-1, 1):
                lash(acc, (sx * hx, sy * hy, z - 0.02), (0, 0, 1), 0.033, 0.04, 4, 0.003, 8030 + li * 4 + int(sx > 0) * 2 +
                     int(sy > 0), cross=(1, 0, 0))
        y0, k = -hy - 0.005, 0
        while y0 < hy:
            w = min(rng.uniform(0.13, 0.16), hy + 0.005 - y0)
            if w < 0.05:
                break
            board(acc, (-hx + 0.04, y0 + w / 2, z), (hx - 0.04, y0 + w / 2, z), (0, 0, 1), w - 0.004, 0.022, 8050 + li * 10 + k)
            y0 += w
            k += 1
    pole(acc, (-hx, hy + 0.035, 0.12), (hx, hy + 0.035, 1.10), 0.016, 8080, knots=False, taper=0.05)
    # contents
    clay_jar(acc, (-0.48, 0.02, 0.122), 0.34, 0.12, 8090, water=0.0)
    clay_jar(acc, (-0.24, -0.02, 0.122), 0.26, 0.095, 8091, water=0.0)
    basket(acc, (0.30, 0.0, 0.122), 0.16, 0.20, 8092, n_st=16)

    def husk(V, N, sd, aux):
        n1 = n3(V, 70, sd, 2)
        return mix((0.42, 0.30, 0.17), (0.28, 0.19, 0.11), smooth(-0.4, 0.4, n1)), np.full(len(V), 0.9), np.zeros(len(V))
    for j, (x, y) in enumerate(((-0.45, -0.05), (-0.32, 0.06), (-0.38, -0.10))):
        blob(acc, (x, y, 0.642 + 0.06), (0.085, 0.07, 0.065), 8100 + j, husk, n=18, K=28, amp=0.1, fscale=1.5)
    coil(acc, (0.25, 0.0, 0.642), 0.11, 0.009, 4.5, 8110)
    for j in range(3):
        board(acc, (-0.55, -0.12 + j * 0.09, 1.142), (0.0 + 0.1 * j, -0.12 + j * 0.09, 1.142), (0, 0, 1), 0.08, 0.02, 8120 + j)
    clay_jar(acc, (0.40, 0.0, 1.142), 0.28, 0.10, 8125, water=0.0)
    return finish(acc, "storage_shelf", "Стеллаж-склад: четыре стойки, три полки из досок на обвязанных верёвкой брусьях, "
                  "раскос сзади (+Y). На полках глиняные кувшины, плетёная корзина, кокосы, моток верёвки, доски.",
                  tex, out, collision="hull", ao=0.25, piece="storage_shelf", size_cm=(145, 56, 156))


def build_clay_pot(out, tex):
    """Cooking pot station: a tripod of three poles lashed at the top, a big fired-clay pot hung by
    a rope over a small stone-ringed fire, a wooden ladle leaning on the rim."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(8201)
    small_hearth(acc, 0.0, 0.0, 0.20, 8210, n_st=7, logs=4)
    top = np.array([0.0, 0.0, 0.72])
    for i in range(3):
        a = TAU * i / 3 + 0.3
        foot = np.array([math.cos(a) * 0.37, math.sin(a) * 0.37, 0.0])
        d = unit(top - foot)
        pole(acc, foot, top + d * 0.03, 0.022, 8220 + i, taper=0.2, crook=0.01, ends=(0.0, 0.03))
    lash(acc, top - np.array([0, 0, 0.01]), (0, 0, 1), 0.03, 0.05, 5, 0.0035, 8225)
    pc = np.array([0.0, 0.0, 0.16])
    ph, prr = 0.24, 0.17
    zs = np.linspace(0, 1, 9)
    ro = prr * np.array([0.45, 0.80, 0.97, 1.0, 0.97, 0.88, 0.80, 0.80, 0.84])
    prof = [(0.002, 0.0)] + list(zip(ro, zs * ph)) + [(ro[-1] - 0.01, ph + 0.008), (ro[-2] - 0.012, ph - 0.01),
                                                      (ro[4] - 0.012, ph * 0.5), (ro[1] - 0.012, 0.02), (0.002, 0.012)]
    lathe(acc, prof, 8230, clay_col((0.50, 0.34, 0.23), soot=lambda V, N: smooth(pc[2] + 0.14, pc[2] + 0.01, V[:, 2])),
          K=72, centre=pc, dfn=lambda P, Nr: 0.002 * n3(P, 20, 8231, 2))

    def stew(V, N, sd, aux):
        n1 = n3(V, 40, sd, 3)
        return mix((0.42, 0.30, 0.16), (0.30, 0.20, 0.10), smooth(-0.3, 0.4, n1)), np.full(len(V), 0.15), np.zeros(len(V))
    zw = pc[2] + ph * 0.78
    lathe(acc, [(0.002, zw - 0.006), (prr * 0.80 - 0.013, zw - 0.006), (prr * 0.80 - 0.013, zw), (0.002, zw)], 8232, stew,
          K=64)
    # rope cradle: three cords from the lashing down round the pot neck
    neck = pc[2] + ph * 0.86
    sweep(acc, np.stack([np.cos(np.linspace(0, TAU, 80)) * (prr * 0.80 + 0.005), np.sin(np.linspace(0, TAU, 80)) *
                         (prr * 0.80 + 0.005), np.full(80, neck)], -1), 0.004, 8233, rope_col(), K=8, caps=(False, False))
    for i in range(3):
        a = TAU * i / 3 + 1.2
        p = np.array([math.cos(a) * (prr * 0.80 + 0.005), math.sin(a) * (prr * 0.80 + 0.005), neck])
        rope(acc, np.array([p, top - np.array([0, 0, 0.04])]), 0.0035, 8234 + i)
    # ladle
    lp0 = np.array([0.06, 0.05, zw + 0.01])
    lp1 = np.array([0.24, 0.20, zw + 0.17])
    pole(acc, lp0, lp1, 0.008, 8240, knots=False, taper=0.0, colfn=wood_col((0.56, 0.44, 0.30)))
    lathe(acc, [(0.002, -0.02), (0.03, -0.015), (0.038, 0.0), (0.034, 0.002), (0.026, -0.011), (0.002, -0.014)], 8241,
          wood_col((0.56, 0.44, 0.30)), K=32, centre=lp0)
    return finish(acc, "clay_pot", "Глиняный котелок: тренога из жердей, связанная вверху, большой обожжённый горшок с "
                  "похлёбкой подвешен в верёвочной обвязке над очагом в кольце камней, черпак опирается на край. "
                  "Огонь/пар — эффектами: очаг ~(0, 0, 8 см), над горшком ~(0, 0, 38 см).",
                  tex, out, collision="hull", ao=0.25, piece="clay_pot", size_cm=(80, 80, 75))


def build_crop_plot(out, tex):
    """Raised garden bed: a frame of four half-logs pegged at the corners, filled with dark compost
    soil hoed into three ridges. Crops are spawned by the game on top."""
    reset_scene()
    acc = SAcc()
    hx, hy = 0.56, 0.36
    for i, (a, b, R) in enumerate((((-hx, -hy, 0.07), (hx, -hy, 0.07), 0.07), ((-hx, hy, 0.07), (hx, hy, 0.07), 0.07),
                                   ((-hx, -hy + 0.06, 0.07), (-hx, hy - 0.06, 0.07), 0.065),
                                   ((hx, -hy + 0.06, 0.07), (hx, hy - 0.06, 0.07), 0.065))):
        a, b = np.array(a), np.array(b)
        d = unit(b - a)
        pole(acc, a - d * 0.03, b + d * 0.03, R, 8310 + i, bark=True, taper=0.06, crook=0.004, ends=(0.0, 0.0))
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        pole(acc, (sx * (hx - 0.09), sy * (hy - 0.09), 0.0), (sx * (hx - 0.09), sy * (hy - 0.09), 0.17), 0.018, 8320 + i,
             knots=False, ends=(0.0, 0.02))
    nu, nv = 120, 80
    U, Vv = np.meshgrid(np.linspace(-hx + 0.05, hx - 0.05, nu), np.linspace(-hy + 0.05, hy - 0.05, nv), indexing="ij")
    ridge = 0.5 + 0.5 * np.cos(Vv / (2 * (hy - 0.05) / 3) * TAU / 1.0 * 0.5 * 2)
    Z = 0.10 + 0.035 * ridge + 0.006 * n3(np.stack([U, Vv, 0 * U], -1).reshape(-1, 3), 25, 8330, 3).reshape(U.shape)
    Z = Z - 0.03 * (smooth(hx - 0.12, hx - 0.05, np.abs(U)) + smooth(hy - 0.12, hy - 0.05, np.abs(Vv))).clip(0, 1)
    P = np.stack([U, Vv, Z], -1)

    def soil(V, N, sd, aux):
        n1 = n3(V, 30, sd, 3)
        n2 = n3(V, 120, sd + 1, 2)
        col = mix((0.24, 0.18, 0.12), (0.15, 0.11, 0.08), smooth(-0.4, 0.4, n1))
        col = mix(col, (0.40, 0.33, 0.24), smooth(0.45, 0.8, n2) * 0.5)
        return col, 0.95 + 0 * n1, np.zeros(len(V))
    sheet(acc, P, 0.02, 8331, soil)
    return finish(acc, "crop_plot", "Грядка: рама из четырёх брёвен с корой на кольях, внутри тёмная компостная земля, "
                  "взрыхлённая в три гряды вдоль X (гребни на Y ≈ −20, 0, +20 см, Z ≈ 14 см). Растения ставит игра.",
                  tex, out, collision="hull", ao=0.25, piece="crop_plot", size_cm=(120, 80, 30))


def build_trophy_mount(out, tex):
    """Trophy board: three vertical planks on two battens, standing on short feet, with wooden pegs
    to hang trophies on; the face is +Y... front is -Y."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(8401)
    for k, x in enumerate((-0.25, 0.0, 0.25)):
        board(acc, (x, -0.01, 0.04), (x, -0.01, 0.62), (0, -1, 0), 0.245, 0.024, 8410 + k)
    for k, z in enumerate((0.14, 0.52)):
        board(acc, (-0.37, 0.014, z), (0.37, 0.014, z), (0, 1, 0), 0.06, 0.02, 8420 + k)
    for k, sx in enumerate((-1, 1)):
        board(acc, (sx * 0.30, -0.065, 0.0), (sx * 0.30, 0.065, 0.0), (0, 0, 1), 0.05, 0.035, 8425 + k)
        pole(acc, (sx * 0.30, 0.05, 0.035), (sx * 0.30, 0.02, 0.15), 0.012, 8427 + k, knots=False)
    for k, (x, z) in enumerate(((-0.25, 0.44), (0.0, 0.47), (0.25, 0.44), (-0.12, 0.26), (0.12, 0.26))):
        pole(acc, (x, -0.035, z), (x, -0.075, z + 0.012), 0.008, 8430 + k, knots=False, taper=0.15)
    return finish(acc, "trophy_mount", "Трофейная доска: три вертикальные доски на двух планках, на коротких ножках; "
                  "пять деревянных колышков спереди (−Y) для трофеев. Трофеи вешает игра.",
                  tex, out, collision="hull", ao=0.2, piece="trophy_mount", size_cm=(80, 14, 64))


# ====================================================================== raft & edge pieces


def xform(acc, start, R=np.eye(3), t=(0, 0, 0)):
    """Rotate / move every vertex block added since block index `start`."""
    R = np.asarray(R, float)
    for i in range(start, len(acc.v)):
        acc.v[i] = acc.v[i] @ R.T + np.asarray(t, float)


def rot(axis, a):
    axis = unit(np.asarray(axis, float))
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


def build_fish_trap(out, tex):
    """Fish trap (верша): a long wicker cylinder on hoops with a funnel throat at the mouth (-Y)
    and a tied-off tail, lying on the deck edge on two chocks; a line to the raft."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(9001)
    s0 = len(acc.v)
    L, R = 0.92, 0.22
    n_st = 22
    ang = np.linspace(0, TAU, n_st, endpoint=False)
    wcol = wood_col((0.58, 0.47, 0.30), silver=0.2, var=0.15)
    zz = np.linspace(0, L, 40)
    taper = np.where(zz > L * 0.75, 1 - 0.75 * smooth(L * 0.75, L, zz), 1.0)
    for i, a in enumerate(ang):
        P = np.stack([np.cos(a) * R * taper, np.sin(a) * R * taper, zz], -1)
        sweep(acc, P, 0.0055, 9010 + i, wcol, K=8)
    for r, z in enumerate(np.arange(0.02, L * 0.98, 0.02)):
        tp = float(np.interp(z, zz, taper))
        th = np.linspace(0, TAU, n_st * 8 + 1)
        io = np.cos(th * n_st / 2 + (r % 2) * math.pi) * 0.007
        P = np.stack([np.cos(th) * (R * tp + io), np.sin(th) * (R * tp + io), np.full_like(th, z)], -1)
        sweep(acc, P, 0.005, 9100 + r, wood_col((0.62, 0.52, 0.34), silver=0.2, var=0.12), K=6, caps=(False, False))
    for k, z in enumerate((0.03, 0.35, 0.65)):
        tp = float(np.interp(z, zz, taper))
        th = np.linspace(0, TAU, 90)
        sweep(acc, np.stack([np.cos(th) * (R * tp + 0.012), np.sin(th) * (R * tp + 0.012), np.full_like(th, z)], -1), 0.010,
              9150 + k, wcol, K=10, caps=(False, False))
    # funnel throat
    for i, a in enumerate(ang[::2]):
        p0 = np.array([math.cos(a) * R, math.sin(a) * R, 0.02])
        p1 = np.array([math.cos(a) * R * 0.25, math.sin(a) * R * 0.25, 0.30])
        sweep(acc, np.linspace(p0, p1, 14), 0.0045, 9200 + i, wcol, K=6)
    for r in range(8):
        t = 0.1 + r * 0.11
        p = 0.02 + t * 0.28
        rr = R * (1 - t * 0.75)
        th = np.linspace(0, TAU, 80)
        sweep(acc, np.stack([np.cos(th) * rr, np.sin(th) * rr, np.full_like(th, p)], -1), 0.004, 9220 + r,
              wood_col((0.62, 0.52, 0.34), silver=0.2), K=6, caps=(False, False))
    rope(acc, np.array([[0, 0, L - 0.02], [0, 0, L + 0.04], [0.02, 0.01, L + 0.05]]), 0.008, 9240)
    # lay it along +Y (mouth at -Y) at deck level
    xform(acc, s0, rot((1, 0, 0), -math.pi / 2), (0, -L / 2, R + 0.06))
    for k, y in enumerate((-0.25, 0.25)):
        board(acc, (-0.18, y, 0.0), (0.18, y, 0.0), (0, 0, 1), 0.07, 0.05, 9250 + k)
    rope(acc, np.array([[0.0, L / 2 + 0.05, R + 0.06], [0.05, 0.50, 0.08], [0.20, 0.45, 0.012], [0.28, 0.20, 0.012]]), 0.006,
         9260)
    return finish(acc, "fish_trap", "Верша: длинный плетёный цилиндр на обручах с воронкой-горлом у входа (−Y) и "
                  "завязанным хвостом (+Y), лежит на двух подкладках у края, верёвка к плоту." + EDGE_NOTE,
                  tex, out, collision="hull", ao=0.25, piece="fish_trap", size_cm=(60, 100, 60))


EDGE_NOTE = (" Ребро клетки: начало — середина стороны на уровне палубы, деталь вдоль X, наружу — по Y "
             "(как стены плота T20).")


def net_panel(acc, x0, x1, z0, z1, mesh, cord, seed, y=0.0, sag=0.03, knot=1.6):
    """Diamond-mesh net hung between x0..x1, z0..z1 (two families of diagonal cords with knots)."""
    rng = np.random.default_rng(seed)
    W, H = x1 - x0, z1 - z0
    k = 0
    ncol = rope_col(np.array([0.50, 0.44, 0.33]))
    pts = []
    for fam in (1, -1):
        for c0 in np.arange(-H, W + H, mesh):
            t = np.linspace(0, 1, 60)
            xs = x0 + c0 + fam * t * H * 1.0
            zs = z1 - t * H
            m = (xs >= x0) & (xs <= x1)
            if m.sum() < 3:
                continue
            xs, zs = xs[m], zs[m]
            u = (xs - x0) / W
            ys = y + sag * np.sin(u * math.pi) * (1 - (zs - z0) / H * 0.3) + 0.004 * np.sin(zs * 40 + c0 * 9)
            P = np.stack([xs, ys, zs - 0.02 * np.sin(u * math.pi) * (zs - z0) / H], -1)
            sweep(acc, P, cord, seed + k, ncol, K=5, caps=(False, False))
            k += 1
    # knots where the cords cross
    for c0 in np.arange(-H, W + H, mesh):
        for c1 in np.arange(-H, W + H, mesh):
            # crossing of x = x0 + c0 + t H and x = x0 + c1 - t H  ->  t = (c1 - c0) / 2H
            t = (c1 - c0) / (2 * H)
            if not (0 < t < 1):
                continue
            x = x0 + c0 + t * H
            if not (x0 + 0.01 < x < x1 - 0.01):
                continue
            z = z1 - t * H
            u = (x - x0) / W
            yy = y + sag * np.sin(u * math.pi) * (1 - (z - z0) / H * 0.3) + 0.004 * np.sin(z * 40 + c0 * 9)
            zz = z - 0.02 * np.sin(u * math.pi) * (z - z0) / H
            blob(acc, (x, yy, zz), (cord * knot, cord * knot, cord * knot * 1.2), seed + 5000 + k, ncol, n=5, K=8, amp=0.2)
            k += 1


def build_net(out, tex, shark=False):
    """Catch net along the raft edge: two posts, head and foot ropes, a diamond net between them
    (shark net: thicker posts with sharpened tops, heavy rope with a coarse mesh and husk floats)."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(9301 + 50 * shark)
    H = 1.36
    Rp = 0.045 if shark else 0.035
    for i, x in enumerate((-0.95, 0.95)):
        pole(acc, (x, 0.0, 0.0), (x, 0.0, H + 0.03), Rp, 9310 + i + 50 * shark, taper=0.12, crook=0.006,
             ends=(0.0, 0.09 if shark else 0.03))
    cord = 0.0042 if shark else 0.0018
    mesh = 0.15 if shark else 0.065
    for k, z in enumerate((H - 0.04, 0.10)):
        rope(acc, np.array([[-0.95 - Rp, 0.0, z], [0.0, 0.025, z - 0.035], [0.95 + Rp, 0.0, z]]), 0.009 if shark else 0.006,
             9320 + k + 50 * shark)
        for x in (-0.95, 0.95):
            lash(acc, (x, 0.0, z), (0, 0, 1), Rp, 0.04, 4, 0.0045 if shark else 0.0035, 9325 + k * 2 + int(x > 0) + 50 * shark)
    net_panel(acc, -0.93, 0.93, 0.11, H - 0.05, mesh, cord, 9400 + 50 * shark, y=0.0, sag=0.03)
    if shark:
        def husk(V, N, sd, aux):
            n1 = n3(V, 70, sd, 2)
            return mix((0.44, 0.31, 0.17), (0.30, 0.20, 0.11), smooth(-0.4, 0.4, n1)), np.full(len(V), 0.9), np.zeros(len(V))
        for j, x in enumerate(np.linspace(-0.6, 0.6, 4)):
            blob(acc, (x, 0.045, H - 0.09), (0.07, 0.055, 0.055), 9450 + j, husk, n=16, K=24, amp=0.12, fscale=1.5)
    name = "shark_net" if shark else "net"
    note = ("Сетка от акул: толстые заострённые столбы, тяжёлая верёвочная сеть с крупной ячейкой 15 см, "
            "поплавки из кокосовой шелухи по верхней верёвке." if shark else
            "Сеть-ловушка для мусора: два столба, верхняя и нижняя верёвки, сеть с ячейкой 6,5 см между ними.")
    return finish(acc, name, note + EDGE_NOTE, tex, out, collision="none", ao=0.2, piece=name,
                  size_cm=(200, 16 if shark else 10, 140))


def build_outrigger(out, tex):
    """Outrigger: a pointed float log (ama) held out by two booms lashed to it through short
    stanchions; the boom ends rest on the raft edge."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(9501)
    L = 2.30
    xs = np.linspace(-L / 2, L / 2, 140)
    u = xs / (L / 2)
    rad = 0.13 * np.sqrt(np.clip(1 - np.abs(u) ** 6, 0.02, 1))
    zc = -0.27 + 0.10 * np.abs(u) ** 4
    C = np.stack([xs, np.full_like(xs, 0.10), zc], -1)

    def ama(V, N, sd, aux):
        col, r, b = wood_col((0.46, 0.38, 0.28), silver=0.5)(V, N, sd, aux)
        wet = smooth(-0.17, -0.22, V[:, 2])
        col = mix(col, col * 0.55, wet)
        col = mix(col, (0.18, 0.24, 0.12), wet * smooth(0.0, 0.5, n3(V, 12, sd + 3, 2)) * 0.7)
        return col, r * (1 - 0.3 * wet), b
    sweep(acc, C, rad, 9510, ama, K=40, rfn=lambda S, PHI, P0: 0.006 * n3(P0, 8, 9511, 3).reshape(S.shape)
          - 0.004 * np.abs(np.sin(S * 22)) ** 8, cap_push=(0.9, 0.9))
    for k, x in enumerate((-0.7, 0.7)):
        pole(acc, (x, -0.25, -0.03), (x + rng.normal(0, 0.01), 0.24, -0.06), 0.038, 9520 + k, taper=0.1, crook=0.006,
             ends=(0.02, 0.03))
        for j, sx in enumerate((-1, 1)):
            pole(acc, (x + sx * 0.05, 0.10, -0.16), (x + sx * 0.03, 0.10, -0.03), 0.016, 9525 + k * 2 + j, knots=False)
        lash(acc, (x, 0.10, -0.05), (0, 1, 0), 0.04, 0.05, 5, 0.004, 9530 + k, cross=(0, 0, 1))
        lash(acc, (x, 0.10, -0.16), (1, 0, 0), 0.13, 0.06, 3, 0.004, 9532 + k)
        lash(acc, (x, -0.22, -0.03), (0, 1, 0), 0.04, 0.04, 4, 0.004, 9534 + k)
    return finish(acc, "outrigger", "Аутригер: заострённое бревно-поплавок (нижняя часть мокрая, с водорослями), две "
                  "поперечные балки, привязанные к нему через короткие стойки; концы балок у края плота (−Y), "
                  "поплавок снаружи (+Y), низ ≈ −40 см." + EDGE_NOTE,
                  tex, out, collision="none", ao=0.25, piece="outrigger", size_cm=(240, 50, 40))


def build_anchor(out, tex):
    """Killick anchor: a long stone held in a cage of four sticks lashed to two crossed flukes,
    standing on the deck, with its rope coiled beside it."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(9601)
    c = np.array([-0.10, 0.0, 0.0])
    # crossed flukes at the bottom, slightly upturned ends
    for k, a in enumerate((0.0, math.pi / 2)):
        d = np.array([math.cos(a), math.sin(a), 0])
        P = np.array([c - d * 0.22 + np.array([0, 0, 0.08]), c - d * 0.16 + np.array([0, 0, 0.035]), c + np.array([0, 0, 0.03 + k * 0.03]),
                      c + d * 0.16 + np.array([0, 0, 0.035]), c + d * 0.22 + np.array([0, 0, 0.08])])
        t = np.linspace(0, 1, 40)
        Pi = np.stack([np.interp(t, np.linspace(0, 1, 5), P[:, i]) for i in range(3)], -1)
        sweep(acc, Pi, 0.022, 9610 + k, wood_col(silver=0.4), K=20, rfn=lambda S, PHI, P0: -0.006 * np.abs(np.sin(PHI)) ** 2,
              cap_push=(0.05, 0.05))
    blob(acc, c + np.array([0, 0, 0.30]), (0.08, 0.075, 0.20), 9620, stone_col("basalt"), n=28, K=36, amp=0.12, facets=3)
    for k in range(4):
        a = TAU * k / 4 + math.pi / 4
        d = np.array([math.cos(a), math.sin(a), 0])
        pole(acc, c + d * 0.10 + np.array([0, 0, 0.04]), c + d * 0.03 + np.array([0, 0, 0.62]), 0.013, 9630 + k, knots=False,
             taper=0.15, ends=(0.0, 0.01))
    for k, z in enumerate((0.12, 0.47, 0.60)):
        lash(acc, c + np.array([0, 0, z]), (0, 0, 1), 0.08 if z < 0.5 else 0.045, 0.03, 3, 0.004, 9640 + k)
    coil(acc, (0.16, 0.0, 0.0), 0.15, 0.010, 6.0, 9650)
    rope(acc, np.array([c + np.array([0, 0, 0.62]), c + np.array([0.08, 0.0, 0.66]), [0.16, -0.08, 0.13], [0.20, -0.12, 0.07]]),
         0.010, 9655)
    return finish(acc, "anchor", "Якорь-кошка (киллик): продолговатый камень в клетке из четырёх прутьев, привязанных к "
                  "двум скрещённым лапам; стоит на палубе, рядом бухта якорного каната.",
                  tex, out, collision="hull", ao=0.25, piece="anchor", size_cm=(70, 50, 70))


def build_helm(out, tex):
    """Steering wheel: an eight-spoke wooden wheel with turned handles on an axle through a plank
    pedestal braced to a deck foot; the tiller line runs down from the drum."""
    reset_scene()
    acc = SAcc()
    zc = 0.86
    yw = -0.12
    Rr = 0.20
    th = np.linspace(0, TAU, 161)
    for k, (rr, w) in enumerate(((Rr, 0.022), (Rr - 0.035, 0.012))):
        sweep(acc, np.stack([np.cos(th) * rr, np.full_like(th, yw), zc + np.sin(th) * rr], -1), w, 9710 + k,
              wood_col((0.44, 0.30, 0.18), silver=0.15), K=16, caps=(False, False))
    for i in range(8):
        a = TAU * i / 8 + math.pi / 8
        d = np.array([math.cos(a), 0, math.sin(a)])
        p0 = np.array([0, yw, zc]) + d * 0.04
        p1 = np.array([0, yw, zc]) + d * (Rr + 0.03)
        pole(acc, p0, p1, 0.011, 9720 + i, knots=False, taper=-0.2, crook=0.0, colfn=wood_col((0.44, 0.30, 0.18), silver=0.15))
        hs = np.linspace(0, 1, 24)
        Ch = np.array([0, yw, zc]) + d[None] * (Rr + 0.03 + hs[:, None] * 0.075)
        sweep(acc, Ch, 0.013 + 0.005 * np.sin(hs * math.pi * 2.5) ** 2 - 0.005 * hs, 9730 + i,
              wood_col((0.40, 0.27, 0.16), silver=0.1), K=16, cap_push=(0.3, 0.6))
    lathe(acc, [(0.002, -0.05), (0.045, -0.05), (0.05, -0.03), (0.05, 0.03), (0.045, 0.05), (0.002, 0.05)], 9740,
          wood_col((0.40, 0.28, 0.17)), K=40)
    xform(acc, len(acc.v) - 1, rot((1, 0, 0), math.pi / 2), (0, yw, zc))
    pole(acc, (0, yw - 0.06, zc), (0, 0.10, zc), 0.022, 9741, knots=False, taper=0.0)
    # pedestal: two thick planks either side of the axle on a foot
    for k, x in enumerate((-0.06, 0.06)):
        board(acc, (x, 0.0, 0.04), (x, 0.0, zc + 0.08), (np.sign(x), 0, 0), 0.20, 0.035, 9750 + k)
    board(acc, (-0.26, 0.0, 0.0), (0.26, 0.0, 0.0), (0, 0, 1), 0.36, 0.04, 9755)
    for k, sx in enumerate((-1, 1)):
        pole(acc, (sx * 0.22, 0.0, 0.04), (sx * 0.08, 0.0, 0.42), 0.018, 9756 + k, knots=False, taper=0.1, ends=(0.02, 0.02))
    # rope drum behind the pedestal and the steering lines going down
    lathe(acc, [(0.002, 0.0), (0.04, 0.0), (0.04, 0.10), (0.002, 0.10)], 9760, wood_col(), K=32)
    xform(acc, len(acc.v) - 1, rot((1, 0, 0), -math.pi / 2), (0, 0.10, zc))
    for k in range(5):
        th2 = np.linspace(0, TAU, 40)
        sweep(acc, np.stack([np.cos(th2) * 0.046, np.full_like(th2, 0.12 + k * 0.016), zc + np.sin(th2) * 0.046], -1), 0.007,
              9765 + k, rope_col(), K=8, caps=(False, False))
    for k, sx in enumerate((-1, 1)):
        rope(acc, np.array([[sx * 0.046, 0.15, zc], [sx * 0.05, 0.17, 0.4], [sx * 0.05, 0.20, 0.02]]), 0.007, 9770 + k)
    return finish(acc, "helm", "Штурвал: восьмиспицевое колесо с точёными рукоятками на оси сквозь стойку из двух "
                  "толстых досок на основании с подкосами; сзади барабан с намотанным штуртросом, концы уходят вниз к "
                  "палубе. Колесо смотрит на −Y (рулевой стоит с −Y), ось на Z = 86 см.",
                  tex, out, collision="hull", ao=0.25, piece="helm", size_cm=(60, 50, 120))


def build_canoe(out, tex):
    """Dugout canoe carved from one log along Y: thin hollowed hull with adze marks, raised
    ends, a thwart, a carved paddle lying inside."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(9801)
    L, B, D = 3.86, 0.68, 0.40
    ns, nk = 160, 64
    s = np.linspace(-1, 1, ns)
    ph = np.linspace(0, TAU, nk, endpoint=False)
    half = B / 2 * np.clip(1 - np.abs(s) ** 2.4, 0.02, 1) ** 0.65
    depth = D * (0.80 + 0.20 * np.abs(s) ** 3)
    sheer = 0.06 * np.abs(s) ** 3
    zbot = 0.0 + 0.10 * np.abs(s) ** 3

    # build as a closed solid: outer surface for a in (0, pi) both sides + inner surface, joined at the gunwale
    na = 48
    a = np.linspace(-math.pi * 0.98, math.pi * 0.98, na)
    wt = 0.030
    rows_o, rows_i = [], []
    for i in range(ns):
        hw = half[i]
        top = depth[i] + sheer[i]
        zb = zbot[i]
        xo = np.sin(a / 2 * 1.0) * hw * 1.0
        prof = np.abs(np.sin(a / 2)) ** 0.9
        xo = np.sign(a) * prof * hw
        zo = zb + (1 - np.cos(a / 2 * 1.0)) / (1 - math.cos(math.pi * 0.49)) * (top - zb) * 0.0 + (top - zb) * (np.abs(a) / math.pi) ** 1.6
        rows_o.append(np.stack([xo, np.full(na, L / 2 * s[i]), zo], -1))
        hi = max(hw - wt, 0.003)
        xi = np.sign(a) * prof * hi
        zi = zb + wt * (1 - np.abs(s[i]) ** 6) * 1.2 + (top - zb - wt) * (np.abs(a) / math.pi) ** 1.6
        rows_i.append(np.stack([xi, np.full(na, L / 2 * s[i]), zi], -1))
    O = np.array(rows_o)
    I = np.array(rows_i)
    # ends are solid: blend the inner surface up to the gunwale near the tips
    endfill = smooth(0.86, 0.94, np.abs(s))[:, None, None]
    I = I * (1 - endfill) + np.concatenate([I[..., :2], np.repeat((O[..., 2:].max(1, keepdims=True)), na, 1)], -1) * endfill
    adze = 0.003 * np.sin(I[..., 1] * 60 + np.sin(I[..., 0] * 30) * 2) * (1 - endfill[..., 0])
    I[..., 2] += adze
    O[..., 2] += 0.002 * n3(O.reshape(-1, 3), 10, 9802, 3).reshape(O.shape[:2])
    # one closed grid: outer rows a = -pi..pi, then across the gunwale back along inner rows
    G = np.concatenate([O, I[:, ::-1]], 1)
    nn = G.shape[1]
    V = G.reshape(-1, 3)
    Fw, UVw = wrap_faces(ns, nn, L / 2 * s, np.r_[np.linspace(0, 2.0, nn), 2.0 + 2.0 / nn])
    F = [list(f) for f in Fw]
    UV = list(UVw)
    Vl = list(V)
    _cap(acc, Vl, F, UV, list(range(nn)), G[0].mean(0) - np.array([0, 0.01, 0]), G[0], flip=True)
    _cap(acc, Vl, F, UV, list(range((ns - 1) * nn, ns * nn)), G[-1].mean(0) + np.array([0, 0.01, 0]), G[-1], flip=False)
    V = np.array(Vl)
    Nv = unit(V - np.array([0, 0, 0.25]))
    col, r, b = wood_col((0.47, 0.36, 0.24), silver=0.35)(V, Nv, 9803)
    inside = np.r_[np.repeat(np.r_[np.zeros(na), np.ones(na)][None], ns, 0).ravel(), [0, 0]]
    col = mix(col, col * 0.85, inside)
    wet = smooth(0.08, 0.02, V[:, 2]) * (1 - inside)
    col = mix(col, col * 0.6, wet)
    acc.add(V, F, col, r, b, np.zeros((len(V), 2)), 0, UV=UV, metal=0.0)
    # thwart and paddle
    for k, y in enumerate((-0.9, 0.9)):
        hw = float(np.interp(y / (L / 2), s, half)) - 0.02
        board(acc, (-hw, y, D * 0.72), (hw, y, D * 0.72), (0, 0, 1), 0.10, 0.03, 9810 + k)
    p0 = np.array([0.05, -0.80, 0.08])
    p1 = np.array([-0.06, 0.55, 0.12])
    pole(acc, p0, p1, 0.016, 9820, knots=False, taper=0.0)
    blade_c = p0 + (p0 - p1) / np.linalg.norm(p0 - p1) * 0.0
    nb = 30
    tt = np.linspace(0, 1, nb)
    d = unit(p0 - p1)
    Cb = p0 + d * (tt[:, None] * 0.55)
    wb = 0.08 * np.sin(np.clip(tt * 1.2 + 0.1, 0, 1) * math.pi) ** 0.5 + 0.02
    sheet(acc, Cb[:, None, :] + np.array([1.0, 0.0, 0.0])[None, None, :] * (np.linspace(-1, 1, 7)[None, :, None] * wb[:, None, None])
          + np.array([0, 0, 1.0])[None, None, :] * (0.004 * (1 - np.linspace(-1, 1, 7) ** 2))[None, :, None],
          0.014, 9821, wood_col((0.52, 0.40, 0.26)))
    return finish(acc, "canoe", "Каноэ-долблёнка вдоль Y (3,9 м): корпус выдолблен из одного бревна, стенки ~3 см со "
                  "следами тесла, сплошные приподнятые оконечности, две банки, внутри лежит весло. Низ днища — Z=0, "
                  "борт ~40 см. Начало — центр низа.",
                  tex, out, collision="hull", ao=0.3, piece="canoe", size_cm=(72, 390, 42))


def paint_col(base, rust=0.5, chip=0.5, under=(0.55, 0.55, 0.53)):
    """Faded marine paint over metal: chipped to bare metal, rust bleeding from the chips."""
    base = np.asarray(base, float)

    def f(V, N, sd, aux):
        n1 = n3(V, 9, sd, 3)
        n2 = n3(V, 40, sd + 1, 3)
        n4 = n3(V, 3, sd + 2, 2)
        col = base[None] * (1 + 0.06 * n1)[:, None]
        col = mix(col, col * 0.8 + 0.15, smooth(-0.2, 0.8, N[:, 2]) * 0.4)               # sun-faded on top
        ch = smooth(0.25, 0.45, n2 + 0.4 * n1) * chip
        col = mix(col, under, ch)
        rs = smooth(0.15, 0.5, n1 + 0.5 * n4) * rust * (0.4 + 0.6 * ch)
        col = mix(col, (0.40, 0.22, 0.11), rs)
        mt = ch * (1 - rs)
        r = 0.55 + 0.25 * rs - 0.15 * ch
        return col, r, np.zeros(len(V)), mt
    return f


def build_motor(out, tex):
    """Salvaged small outboard motor clamped to a plank transom mount: rounded cowling with faded,
    chipped paint, leg and gear case with skeg, anti-cavitation plate, three-blade propeller,
    tiller with a rubber grip, starter-cord handle. No brand markings."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(9901)
    # mount: transom board on a base frame with braces
    for k, y in enumerate((-0.18, 0.18)):
        board(acc, (-0.05, y, 0.0), (0.42, y, 0.0), (0, 0, 1), 0.09, 0.04, 9903 + k)
        pole(acc, (0.36, y, 0.04), (0.09, y, 0.44), 0.02, 9905 + k, knots=False, ends=(0.02, 0.02))
    for k, z in enumerate(np.arange(0.04, 0.50, 0.115)):
        board(acc, (0.06, -0.24, z + 0.0575), (0.06, 0.24, z + 0.0575), (1, 0, 0), 0.11, 0.035, 9910 + k)
    mx = -0.10
    paint = paint_col((0.72, 0.70, 0.64), rust=0.6, chip=0.5)
    dark = paint_col((0.20, 0.21, 0.22), rust=0.5, chip=0.3)
    # clamp bracket over the transom top
    blob(acc, (0.04, 0.0, 0.47), (0.07, 0.11, 0.06), 9920, dark, n=16, K=32, amp=0.02, sq=(0.3, 0.3))
    for k, y in enumerate((-0.07, 0.07)):
        pole(acc, (0.13, y, 0.43), (0.18, y, 0.43), 0.008, 9921 + k, knots=False, taper=0.0,
             colfn=metal_col((0.45, 0.43, 0.40), rust=0.7))
        pole(acc, (0.18, y - 0.04, 0.43), (0.18, y + 0.04, 0.43), 0.007, 9923 + k, knots=False, taper=0.0,
             colfn=metal_col((0.45, 0.43, 0.40), rust=0.7))
    # leg (elliptic section, streamlined)
    zs = np.linspace(0.13, 0.50, 30)
    C = np.stack([np.full_like(zs, mx + 0.03), np.zeros_like(zs), zs], -1)
    sweep(acc, C, 0.042, 9930, dark, K=32, rfn=lambda S, PHI, P0: 0.042 * (0.6 * np.cos(PHI) ** 2 - 0.35), cap_push=(0.1, 0.1))
    # gear case torpedo + skeg + plate
    blob(acc, (mx + 0.01, 0.0, 0.11), (0.13, 0.042, 0.045), 9931, dark, n=20, K=36, amp=0.01, sq=(0.9, 0.9))
    u = np.linspace(0, 1, 12)
    v = np.linspace(0, 1, 6)
    U, Vv = np.meshgrid(u, v, indexing="ij")
    sk = np.stack([mx + 0.08 - U * 0.16, np.zeros_like(U), 0.075 - Vv * (0.07 - 0.03 * U)], -1)
    sheet(acc, sk, 0.008, 9932, dark)
    pl = np.stack([mx + 0.09 - U * 0.24, (Vv - 0.5) * 0.16 * (1 - 0.3 * U), 0.20 + 0 * U], -1)
    sheet(acc, pl, 0.006, 9933, dark)
    # propeller: hub and three twisted blades
    hub = np.array([mx - 0.135, 0.0, 0.11])
    blob(acc, hub, (0.035, 0.025, 0.025), 9934, metal_col((0.30, 0.30, 0.30), rust=0.3), n=12, K=20, amp=0.02)
    for b in range(3):
        a0 = TAU * b / 3 + 0.4
        rr = np.linspace(0.02, 0.10, 10)
        cc = np.linspace(-1, 1, 7)
        R_, Cc = np.meshgrid(rr, cc, indexing="ij")
        chord = 0.05 * np.sin(np.clip((R_ - 0.02) / 0.08, 0, 1) * math.pi * 0.85 + 0.25)
        pitch = 0.55 - 1.6 * R_
        ang = a0 + Cc * chord / np.maximum(R_, 0.03)
        P = np.stack([hub[0] + Cc * chord * np.sin(pitch) * 0.6, np.cos(ang) * R_, hub[2] + np.sin(ang) * R_], -1)
        sheet(acc, P, 0.004, 9935 + b, metal_col((0.32, 0.31, 0.30), rust=0.4))
    # cowling (powerhead) and lower cowl
    blob(acc, (mx, 0.0, 0.60), (0.20, 0.145, 0.10), 9940, dark, n=24, K=48, amp=0.01, sq=(0.35, 0.55))
    blob(acc, (mx - 0.01, 0.0, 0.715), (0.21, 0.15, 0.085), 9941, paint, n=28, K=56, amp=0.012, sq=(0.42, 0.55))
    # starter handle on a cord, tiller arm with a grip
    pole(acc, (mx - 0.02, 0.0, 0.80), (mx + 0.02, 0.0, 0.80), 0.011, 9942, knots=False, taper=0.0,
         colfn=metal_col((0.12, 0.12, 0.12)))
    tp0 = np.array([mx + 0.17, 0.0, 0.60])
    tp1 = np.array([0.40, 0.03, 0.66])
    pole(acc, tp0, tp1, 0.017, 9943, knots=False, taper=0.0, colfn=dark)
    d = unit(tp1 - tp0)
    sweep(acc, np.linspace(tp1 - d * 0.11, tp1 + d * 0.005, 20), 0.021, 9944,
          lambda V, N, sd, aux: (np.tile([0.07, 0.07, 0.07], (len(V), 1)), np.full(len(V), 0.75), np.zeros(len(V))), K=24,
          rfn=lambda S, PHI, P0: 0.0015 * np.sin(S * 260), cap_push=(0.2, 0.4))
    return finish(acc, "motor", "Мотор: подобранный маленький лодочный мотор на струбцине на дощатом транце с подкосами. "
                  "Колпак с выцветшей облезлой краской и ржавчиной, нога, редуктор с плавником, антикавитационная пластина, "
                  "трёхлопастной винт (сзади, −X, ось ~(−24, 0, 11 см) — для вращения в игре), румпель с резиновой "
                  "ручкой вперёд (+X). Без марок и логотипов.",
                  tex, out, collision="hull", ao=0.25, piece="motor", size_cm=(90, 75, 80))


def sail_col(seed):
    rng = np.random.default_rng(seed)
    patches = [(rng.uniform(0.1, 0.9), rng.uniform(0.1, 0.9), rng.uniform(0.08, 0.18), rng.uniform(0.06, 0.15),
                rng.integers(3)) for _ in range(5)]
    tints = [(0.62, 0.56, 0.45), (0.70, 0.62, 0.50), (0.58, 0.50, 0.40)]

    def f(V, N, sd, aux):
        uv = aux["uv"]
        u = uv[:, 0] / max(uv[:, 0].max(), 1e-3)
        v = uv[:, 1] / max(uv[:, 1].max(), 1e-3)
        col, r, b = cloth_col(base=(0.80, 0.75, 0.64))(V, N, sd, aux)
        seams = smooth(0.008, 0.002, np.abs((uv[:, 1] / 0.45) % 1.0 - 0.5) * 0.45 - 0.215)
        col = mix(col, col * 0.75, seams)
        for (pu, pv, pw, ph, ti) in patches:
            inside = (np.abs(u - pu) < pw / 2) & (np.abs(v - pv) < ph / 2)
            edge = inside & ((np.abs(u - pu) > pw / 2 - 0.006) | (np.abs(v - pv) > ph / 2 - 0.006))
            col = np.where(inside[:, None], mix(col, tints[ti], 0.75), col)
            col = np.where(edge[:, None], col * 0.6, col)
        return col, r, b
    return f


def build_sail(out, tex, big=False):
    """Mast stepped in a box of planks with wedges, a lug-style square sail of old patched canvas
    on a yard and a boom, bellied forward (+X); halyard to the masthead, sheets to deck cleats."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(10001 + big)
    H = 7.40 if big else 4.95
    Rm = 0.085 if big else 0.07
    pole(acc, (0, 0, 0.0), (0, 0, H), Rm, 10010 + big, taper=0.35, crook=0.004, ends=(0.0, 0.03))
    # mast step: four planks in a box with wedges
    for k, a in enumerate((0, math.pi / 2, math.pi, 1.5 * math.pi)):
        d = np.array([math.cos(a), math.sin(a), 0])
        sd = np.array([-d[1], d[0], 0])
        c = d * (Rm + 0.03)
        board(acc, c, c + np.array([0, 0, 0.32]), d, 0.30, 0.035, 10020 + k)
        blob(acc, d * (Rm + 0.012) + np.array([0, 0, 0.30]), (0.012, 0.03, 0.04), 10025 + k, wood_col(), n=8, K=12, amp=0.05,
             sq=(0.4, 0.5), R=rot((0, 0, 1), a))
    lash(acc, (0, 0, 0.25), (0, 0, 1), Rm + 0.06, 0.05, 4, 0.006, 10030)
    zb = 1.20 if big else 1.10
    zt = H - (0.45 if big else 0.35)
    wb, wt = (3.4, 2.8) if big else (2.5, 2.0)
    yard_x = Rm + 0.05
    pole(acc, (yard_x, -wt / 2 - 0.12, zt + 0.04), (yard_x, wt / 2 + 0.12, zt + 0.04), 0.035 if big else 0.03, 10040, taper=0.2,
         ends=(0.04, 0.04), crook=0.004)
    pole(acc, (yard_x, -wb / 2 - 0.10, zb - 0.04), (yard_x, wb / 2 + 0.10, zb - 0.04), 0.035 if big else 0.03, 10041,
         taper=0.2, ends=(0.04, 0.04), crook=0.004)
    lash(acc, (yard_x, 0, zt + 0.04), (0, 1, 0), 0.035, 0.05, 4, 0.004, 10042, cross=(0, 0, 1))
    lash(acc, (yard_x, 0, zb - 0.04), (0, 1, 0), 0.035, 0.05, 4, 0.004, 10043, cross=(0, 0, 1))
    nu, nv = 70, 90
    U, Vv = np.meshgrid(np.linspace(0, 1, nu), np.linspace(-1, 1, nv), indexing="ij")
    hw = (wb / 2) * (1 - U) + (wt / 2) * U
    Z = zb + U * (zt - zb)
    belly = (0.32 if big else 0.24) * np.sin(U * math.pi) ** 0.8 * (1 - Vv ** 2) ** 0.9
    belly += 0.012 * np.sin(Vv * 9 + U * 4) * (1 - Vv ** 2)
    leech = 0.04 * (np.abs(Vv) ** 6) * np.sin(U * 40)
    P = np.stack([yard_x + 0.035 + belly + leech, Vv * hw, Z], -1)
    sheet(acc, P, 0.003, 10050 + big, sail_col(10051 + big))
    # bolt rope round the sail, reef points across
    Pt = P
    edge = np.vstack([Pt[0, :], Pt[1:, -1], Pt[-1, -2::-1], Pt[-2:0:-1, 0], Pt[:1, 0]])
    rope(acc, edge, 0.006, 10060 + big, caps=(False, False))
    zr = int(nu * 0.18)
    for k, j in enumerate(range(6, nv - 4, 8)):
        p = P[zr, j]
        rope(acc, np.array([p + np.array([-0.03, 0, 0.0]), p + np.array([0.045, 0, -0.01]), p + np.array([0.05, 0.004, -0.10])]),
             0.0035, 10070 + k)
    # halyard and sheets
    rope(acc, np.array([[yard_x, 0.0, zt + 0.06], [Rm * 0.6, 0.0, H - 0.08]]), 0.007, 10080)
    rope(acc, np.array([[Rm * 0.6, 0.02, H - 0.08], [Rm + 0.01, 0.03, 0.5], [Rm + 0.03, 0.03, 0.34]]), 0.006, 10081)
    for k, sy in enumerate((-1, 1)):
        a = np.array([yard_x, sy * wb / 2, zb - 0.06])
        b = np.array([0.30, sy * 0.36, 0.06])
        rope(acc, np.array([a, (a + b) / 2 + np.array([0.04, 0, -0.05]), b]), 0.0065, 10085 + k)
        board(acc, (0.24, sy * 0.36, 0.0), (0.36, sy * 0.36, 0.0), (0, 0, 1), 0.05, 0.04, 10087 + k)
    name = "big_sail" if big else "sail"
    return finish(acc, name, ("Большой парус" if big else "Парус") + ": мачта в гнезде из досок с клиньями, рейковый "
                  "прямой парус из старой залатанной парусины (швы полотнищ, заплаты, ликтрос, риф-сезни) на рее и "
                  "гике, пузом вперёд (+X); фал к топу мачты, шкоты к палубным планкам. Парус поперёк, по Y "
                  f"(ширина {wb:.1f} м) — шире коллизии, это нормально. Высота мачты {H:.2f} м.",
                  tex, out, collision="none", ao=0.3, piece=name, size_cm=(80, 80, 750 if big else 500),
                  fit_xy=False)


def build_canopy(out, tex):
    """Canvas awning: four poles (front higher), a sloping sailcloth roof tied at the corners with
    the edges hanging in scalloped flaps, guy lines to pegs, one rolled side curtain."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(10101)
    a = 0.88
    zf, zb_ = 2.30, 2.05
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        top = zf if sx > 0 else zb_
        pole(acc, (sx * a, sy * a, 0.0), (sx * a, sy * a, top + 0.06), 0.035, 10110 + i, taper=0.2, crook=0.008, ends=(0.0, 0.04))
        lash(acc, (sx * a, sy * a, top - 0.02), (0, 0, 1), 0.033, 0.05, 5, 0.004, 10115 + i)
    nu = 90
    U, Vv = np.meshgrid(np.linspace(-1, 1, nu), np.linspace(-1, 1, nu), indexing="ij")
    X = U * (a + 0.02)
    Y = Vv * (a + 0.02)
    Z = zb_ + (zf - zb_) * (U + 1) / 2 - 0.08 * (1 - U ** 2) * (1 - Vv ** 2) - 0.035 * ((1 - Vv ** 2) * np.abs(U) ** 6 +
                                                                                     (1 - U ** 2) * np.abs(Vv) ** 6)
    Z += 0.008 * np.sin(Vv * 14 + U * 3) * (1 - U ** 2)
    P = np.stack([X, Y, Z], -1)
    sheet(acc, P, 0.003, 10120, cloth_col(base=(0.76, 0.70, 0.58)))
    # scalloped valance hanging from the front and back edges
    for k, sx in enumerate((-1, 1)):
        top = zf if sx > 0 else zb_
        yy = np.linspace(-a, a, 80)
        hh = 0.16 + 0.04 * np.abs(np.sin(yy * math.pi / 0.44))
        zz0 = top - 0.035 * (1 - yy ** 2 / a ** 2) * 0
        t = np.linspace(0, 1, 8)
        Pv = np.stack([np.full((80, 8), sx * (a + 0.025)) + 0.01 * np.sin(yy * 9)[:, None] * t[None],
                       np.repeat(yy[:, None], 8, 1),
                       (top - 0.04 * (1 - (yy / a) ** 6))[:, None] - hh[:, None] * t[None]], -1)
        sheet(acc, Pv, 0.003, 10125 + k, cloth_col(base=(0.70, 0.62, 0.48)))
    # rolled side curtain on the -Y side
    yy = -a - 0.04
    xs = np.linspace(-a, a, 60)
    zr = zb_ + (zf - zb_) * (xs / a + 1) / 2 - 0.10
    sweep(acc, np.stack([xs, np.full_like(xs, yy), zr], -1), 0.05, 10130, cloth_col(base=(0.72, 0.66, 0.54)), K=40,
          rfn=lambda S, PHI, P0: 0.006 * np.sin(PHI * 3 + S * 2) + 0.004 * np.sin(PHI * 7), cap_push=(-0.3, -0.3))
    for k, x in enumerate((-0.5, 0.0, 0.5)):
        z = zb_ + (zf - zb_) * (x / a + 1) / 2 - 0.10
        lash(acc, (x, yy, z), (1, 0, 0), 0.052, 0.02, 2, 0.004, 10135 + k)
    # guy lines from the front corners down to the deck
    for k, sy in enumerate((-1, 1)):
        rope(acc, np.array([[a, sy * a, zf + 0.02], [0.93, sy * 0.93, 0.02]]), 0.004, 10140 + k)
    return finish(acc, "canopy", "Парусиновый навес: четыре жерди (перед +X выше — скат назад), полотно привязано по "
                  "углам и провисает, спереди и сзади фестоны, сбоку (−Y) скатанная шторка на завязках. Проходимый "
                  "(no_collide).", tex, out, collision="none", ao=0.3, piece="canopy", size_cm=(190, 190, 240))


def build_boat_dock(out, tex):
    """Mooring post pair for the canoe: two stout posts on cross feet, a mooring rail with a cleat,
    coconut-husk fenders hanging on the water side (-Y) and a coiled mooring line."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(10201)
    for k, x in enumerate((-0.68, 0.68)):
        pole(acc, (x, 0.18, 0.0), (x, 0.18, 0.98), 0.06, 10210 + k, bark=True, taper=0.1, crook=0.004, ends=(0.0, 0.04))
        board(acc, (x - 0.12, 0.18, 0.0), (x + 0.12, 0.18, 0.0), (0, 0, 1), 0.10, 0.04, 10212 + k)
        board(acc, (x, -0.02, 0.04), (x, 0.40, 0.04), (0, 0, 1), 0.10, 0.04, 10214 + k)
        for j, sy in enumerate((-1, 1)):
            pole(acc, (x, 0.18 + sy * 0.20, 0.08), (x, 0.18 + sy * 0.05, 0.42), 0.022, 10216 + k * 2 + j, knots=False,
                 ends=(0.02, 0.02))
    pole(acc, (-0.80, 0.11, 0.62), (0.80, 0.11, 0.62), 0.045, 10220, taper=0.06, crook=0.004, ends=(0.03, 0.03))
    for k, x in enumerate((-0.68, 0.68)):
        lash(acc, (x, 0.15, 0.62), (0, 0, 1), 0.062, 0.07, 5, 0.0045, 10222 + k, cross=(1, 0, 0))
    # cleat
    board(acc, (-0.10, 0.11, 0.665), (0.10, 0.11, 0.665), (0, 0, 1), 0.04, 0.03, 10225)
    # fenders on the -Y side
    def husk(V, N, sd, aux):
        n1 = n3(V, 70, sd, 2)
        return mix((0.44, 0.31, 0.17), (0.30, 0.20, 0.11), smooth(-0.4, 0.4, n1)), np.full(len(V), 0.9), np.zeros(len(V))
    for k, x in enumerate((-0.4, 0.0, 0.4)):
        c = np.array([x, 0.0, 0.36])
        blob(acc, c, (0.08, 0.07, 0.10), 10230 + k, husk, n=18, K=28, amp=0.12, fscale=1.5)
        rope(acc, np.array([c + np.array([0, 0, 0.09]), [x, 0.06, 0.62], [x + 0.02, 0.11, 0.67]]), 0.005, 10235 + k)
        lash(acc, c, (0, 0, 1), 0.075, 0.08, 3, 0.004, 10238 + k)
    coil(acc, (0.30, 0.32, 0.0), 0.12, 0.009, 4.5, 10240)
    rope(acc, np.array([[0.0, 0.11, 0.69], [0.12, 0.25, 0.30], [0.18, 0.30, 0.02]]), 0.009, 10245)
    return finish(acc, "boat_dock", "Причал для лодок: две толстые сваи с корой на крестовинах с подкосами, швартовый "
                  "брус с утками, кранцы из кокосовой шелухи на воду (−Y), бухта швартова. Лодка встаёт вдоль X со "
                  "стороны −Y.", tex, out, collision="hull", ao=0.25, piece="boat_dock", size_cm=(165, 100, 100))


# ====================================================================== stone pieces


def slab(acc, Ptop, Pbot, seed, colfn):
    """Closed solid between a top grid and a bottom grid of the same (rows, cols) shape."""
    rows, cols = Ptop.shape[:2]
    idx = np.arange(rows * cols).reshape(rows, cols)
    nb = rows * cols
    F = [list(f) for f in WAcc.grid_faces(rows, cols)]
    F += [list(np.asarray(f)[::-1] + nb) for f in WAcc.grid_faces(rows, cols)]
    ring = np.r_[idx[0, :], idx[1:, -1], idx[-1, -2::-1], idx[-2:0:-1, 0]]
    for i in range(len(ring)):
        a, b = ring[i], ring[(i + 1) % len(ring)]
        F.append([a, b, b + nb, a + nb])
    V = np.vstack([Ptop.reshape(-1, 3), Pbot.reshape(-1, 3)])
    G = np.vstack([Ptop[..., :2].reshape(-1, 2), Pbot[..., :2].reshape(-1, 2)])
    UV = [G[np.asarray(f)] for f in F]
    for j in range(len(F) - len(ring), len(F)):
        q = V[np.asarray(F[j])]
        e = q[1] - q[0]
        L = np.linalg.norm(e)
        UV[j] = np.array([[0, q[0][2]], [L, q[1][2]], [L, q[2][2]], [0, q[3][2]]])
    gx = np.gradient(Ptop[..., 2], axis=0)
    gy = np.gradient(Ptop[..., 2], axis=1)
    Nt = unit(np.stack([-gx, -gy, np.full_like(gx, 0.01)], -1)).reshape(-1, 3)
    Nv = np.vstack([Nt, np.tile([0, 0, -1.0], (nb, 1))])
    col, r, b, mt = _cr(colfn(V, Nv, seed, None))
    acc.add(V, F, col, r, b, G, 0, UV=UV, metal=mt)


def build_stone_floor(out, tex):
    """Flagstone floor 2x2 m: irregular limestone and basalt flags bedded in lime mortar, worn
    smooth on top, joints recessed; top at Z=0, 20 cm deep."""
    from scipy.spatial import cKDTree
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(11001)
    pts = []
    while len(pts) < 34:
        p = rng.uniform(-1.05, 1.05, 2)
        if all(np.hypot(*(p - q)) > 0.26 for q in pts):
            pts.append(p)
    pts = np.array(pts)
    tree = cKDTree(pts)
    n = 401
    g = np.linspace(-1.0, 1.0, n)
    X, Y = np.meshgrid(g, g, indexing="ij")
    XY = np.stack([X, Y], -1).reshape(-1, 2)
    d, i = tree.query(XY + 0.025 * np.stack([n3(np.c_[XY, XY[:, :1] * 0], 6, 11002, 2), n3(np.c_[XY, XY[:, :1] * 0 + 3], 6, 11003, 2)], -1), k=2)
    edge = (d[:, 1] - d[:, 0])
    cell = i[:, 0]
    tilt = rng.normal(0, 0.006, (len(pts), 2))
    off = rng.normal(0, 0.003, len(pts))
    loc = XY - pts[cell]
    Z = off[cell] + (tilt[cell] * loc).sum(1)
    Z += 0.0012 * n3(np.c_[XY, XY[:, :1] * 0], 25, 11004, 3)
    bev = smooth(0.035, 0.004, edge)
    Z -= 0.010 * bev ** 1.5 + 0.006 * smooth(0.012, 0.0, edge)
    Z = Z - Z.max() * 0 - 0.004
    Z = np.minimum(Z, 0.0)
    kind = rng.random(len(pts))
    shade = rng.uniform(0.85, 1.1, len(pts))

    def col(V, N, sd, aux):
        m = len(V) // 2
        c = np.zeros((len(V), 3))
        k = kind[cell]
        n1 = n3(V[:m], 8, sd, 3)
        n2 = n3(V[:m], 35, sd + 1, 3)
        lime = mix((0.74, 0.70, 0.61), (0.62, 0.57, 0.48), smooth(-0.4, 0.4, n1))
        bas = mix((0.44, 0.43, 0.41), (0.34, 0.33, 0.31), smooth(-0.4, 0.4, n1))
        sand = mix((0.66, 0.56, 0.44), (0.56, 0.46, 0.36), smooth(-0.4, 0.4, n1))
        top = np.where((k < 0.55)[:, None], lime, np.where((k < 0.8)[:, None], sand, bas)) * shade[cell][:, None]
        top = mix(top, top * 1.12, smooth(0.2, 0.6, n2) * 0.4)
        mortar = mix((0.70, 0.67, 0.60), (0.55, 0.52, 0.46), smooth(-0.4, 0.4, n2))
        jf = smooth(0.006, 0.002, edge)
        top = mix(top, mortar, jf)
        top = mix(top, top * 0.7, smooth(0.02, 0.005, edge) * (1 - jf) * 0.5)              # dirt in the edges
        c[:m] = top
        c[m:] = (0.55, 0.52, 0.46)
        r = np.r_[0.62 + 0.15 * jf + 0.05 * n2, np.full(len(V) - m, 0.9)]
        return c, r, np.zeros(len(V))
    Pt = np.stack([X, Y, Z.reshape(n, n)], -1)
    Pb = np.stack([X, Y, np.full_like(X, -0.20)], -1)
    slab(acc, Pt, Pb, 11005, col)
    return finish(acc, "stone_floor", "Каменный пол 2×2 м: неровные плиты известняка, песчаника и базальта на известковом "
                  "растворе, сверху затёрты, швы утоплены. Верх Z=0, низ −20 см. Начало — центр клетки. Имя детали: "
                  "stone_floor.", tex, out, collision="boxes:-1,-1,-0.2,1,1,0", ao=0.2, prefix="Build", cat="Build")


def build_stone_wall(out, tex, opening=None, window=None, name="stone_wall"):
    """Coursed rubble wall 2 x 3 m x 30 cm: roughly squared stones in courses, through-stones,
    lime mortar in deep joints, long lintel stones over openings."""
    reset_scene()
    acc = SAcc()
    rng = np.random.default_rng(11101 + (opening is not None) * 7 + (window is not None) * 13)
    T = 0.28
    holes = [h for h in (opening, window) if h]

    def free(x0, x1, z0, z1):
        return not any(x1 > h[0] and x0 < h[1] and z1 > h[2] and z0 < h[3] for h in holes)
    z = 0.0
    k = 0
    lintels = []
    for h in holes:
        lintels.append((h[0] - 0.18, h[1] + 0.18, h[3], h[3] + 0.22))
    while z < 2.98:
        ch = min(rng.uniform(0.17, 0.29), 3.0 - z)
        if ch < 0.08:
            break
        x = -1.0
        while x < 0.999:
            L = min(rng.uniform(0.24, 0.52), 1.0 - x)
            if L < 0.08:
                break
            segs = [(x, x + L)]
            for (lx0, lx1, lz0, lz1) in lintels:
                if z < lz1 and z + ch > lz0:
                    segs = [(a, min(b, lx0)) for a, b in segs if a < lx0] + [(max(a, lx1), b) for a, b in segs if b > lx1]
            for h in holes:
                if z < h[3] and z + ch > h[2]:
                    segs = [(a, min(b, h[0])) for a, b in segs if a < h[0]] + [(max(a, h[1]), b) for a, b in segs if b > h[1]]
            for (a, b) in segs:
                if b - a < 0.06:
                    continue
                c = np.array([(a + b) / 2, rng.normal(0, 0.004), z + ch / 2])
                kind = "coral" if rng.random() < 0.6 else "basalt"
                blob(acc, c, ((b - a) / 2 - 0.006, T / 2, ch / 2 - 0.006), 11200 + k, stone_col(kind), n=16, K=28,
                     amp=0.05, sq=(0.22, 0.28), facets=2, fscale=2.5, R=rot((0, 0, 1), rng.normal(0, 0.02)))
                k += 1
            x += L
        z += ch
    for (lx0, lx1, lz0, lz1) in lintels:
        blob(acc, ((lx0 + lx1) / 2, 0.0, (lz0 + lz1) / 2), ((lx1 - lx0) / 2, T / 2 + 0.005, (lz1 - lz0) / 2 - 0.004),
             11190 + int(lz0 * 10), stone_col("basalt"), n=18, K=36, amp=0.03, sq=(0.15, 0.25), facets=2, fscale=2.0)
    # mortar core (recessed), split around the openings
    def mortar(V, N, sd, aux):
        n1 = n3(V, 30, sd, 3)
        return mix((0.68, 0.65, 0.58), (0.52, 0.49, 0.43), smooth(-0.4, 0.4, n1)), np.full(len(V), 0.92), np.zeros(len(V))
    xs = sorted({-1.0, 1.0} | {h[0] for h in holes} | {h[1] for h in holes})
    for i in range(len(xs) - 1):
        a, b = xs[i], xs[i + 1]
        zs_ = [(0.0, 3.0)]
        for h in holes:
            if a >= h[0] - 1e-6 and b <= h[1] + 1e-6:
                zs_ = [(z0, min(z1, h[2])) for z0, z1 in zs_ if z0 < h[2]] + [(max(z0, h[3]), z1) for z0, z1 in zs_ if z1 > h[3]]
        for (z0, z1) in zs_:
            if z1 - z0 < 0.02:
                continue
            gx = np.linspace(a + 0.005, b - 0.005, max(3, int((b - a) / 0.05)))
            gz = np.linspace(z0 + 0.003, z1 - 0.003, max(3, int((z1 - z0) / 0.05)))
            GX, GZ = np.meshgrid(gx, gz, indexing="ij")
            Pt = np.stack([GX, np.full_like(GX, -T / 2 + 0.02), GZ], -1)
            Pb = np.stack([GX, np.full_like(GX, T / 2 - 0.02), GZ], -1)
            slab(acc, Pt, Pb, 11150 + i, mortar)
    return finish(acc, name, {"stone_wall": "Каменная стена", "stone_wall_door": "Каменная стена с дверным проёмом 90×210 см",
                              "stone_wall_window": "Каменная стена с окном 70×70 см"}[name] +
                  ": грубо отёсанные камни (известняк, базальт) рядами на известковом растворе, длинные перемычки над "
                  "проёмами. 200×300 см, толщина 28 см." + EDGE_NOTE + f" Имя детали: {name}.",
                  tex, out, collision=stone_boxes(holes), ao=0.3, prefix="Build", cat="Build")


def stone_boxes(holes):
    if not holes:
        return "boxes:-1,-0.15,0,1,0.15,3"
    h = holes[0]
    b = [f"-1,-0.15,0,{h[0]},0.15,3", f"{h[1]},-0.15,0,1,0.15,3", f"{h[0]},-0.15,{h[3]},{h[1]},0.15,3"]
    if h[2] > 0.01:
        b.append(f"{h[0]},-0.15,0,{h[1]},0.15,{h[2]}")
    return "boxes:" + ";".join(b)


# ====================================================================== raft hull pieces (T20 family)


RAFT_WL = -0.18


def wet_below(acc, start, wl=RAFT_WL):
    """Darken, green and slime everything below the waterline in the blocks added since `start`."""
    for i in range(start, len(acc.v)):
        v = acc.v[i]
        z = v[:, 2]
        wet = smooth(wl + 0.03, wl - 0.03, z)
        slime = wet * smooth(-0.1, 0.5, n3(v, 10, 12000 + i, 3))
        c = acc.c[i]
        c = c * (1 - 0.42 * wet[:, None])
        c = mix(c, (0.15, 0.21, 0.10), slime * 0.7)
        band = smooth(0.05, 0.0, np.abs(z - wl)) * 0.5
        c = mix(c, (0.30, 0.28, 0.22), band)
        acc.c[i] = c
        acc.r[i] = acc.r[i] * (1 - 0.3 * wet)
        acc.b[i] = acc.b[i] * (1 - 0.6 * slime)


def tar_col(V, N, sd, aux):
    n1 = n3(V, 20, sd, 3)
    return mix((0.08, 0.065, 0.05), (0.14, 0.11, 0.08), smooth(-0.4, 0.4, n1)), np.full(len(V), 0.5), np.zeros(len(V))


def hull_shell(acc, hw, zb, x0, x1, seed, nst=5, flare=0.06, transom=False):
    """Planked hull between x0..x1 with plan half-width hw(x) and bottom zb(x): strakes on both
    sides (bands of a ruled surface, small caulked gaps), a bottom of planks along X, a tarred
    inner skin closing the seams, deck boards on top (Z=0)."""
    xs = np.linspace(x0, x1, 120)
    H = hw(xs)
    ZB = zb(xs)
    start = len(acc.v)
    T = 0.030
    for side in (-1, 1):
        for k in range(nst):
            t0, t1 = k / nst + 0.004, (k + 1) / nst - 0.004
            tt = np.linspace(t0, t1, 8)
            Z = -0.035 + (ZB[:, None] + 0.035) * tt[None]
            Y = side * (H[:, None] * (1 - flare * tt[None]) + T / 2)
            P = np.stack([np.repeat(xs[:, None], 8, 1), Y, Z], -1)
            m = H > 0.02
            if m.sum() < 3:
                continue
            P = P[m]
            if side < 0:
                P = P[:, ::-1]
            sheet(acc, P, T, seed + side * 10 + k, wood_col((0.46, 0.37, 0.27), silver=0.3))
    # bottom planks along X
    nb = 9
    for k in range(nb):
        v0, v1 = -1 + 2 * k / nb + 0.004, -1 + 2 * (k + 1) / nb - 0.004
        vv = np.linspace(v0, v1, 6)
        Y = H[:, None] * (1 - flare) * vv[None]
        Z = np.repeat(ZB[:, None], 6, 1) - 0.015
        P = np.stack([np.repeat(xs[:, None], 6, 1), Y, Z], -1)
        m = H > 0.02
        sheet(acc, P[m], T, seed + 40 + k, wood_col((0.42, 0.34, 0.25), silver=0.1))
    # tarred inner skin (closes the seams so no light leaks through)
    tt = np.linspace(0, 1, 10)
    for side in (-1, 1):
        Y = side * (H[:, None] * (1 - flare * tt[None]) - 0.002)
        Z = -0.03 + (ZB[:, None] + 0.03) * tt[None]
        P = np.stack([np.repeat(xs[:, None], 10, 1), Y, Z], -1)[H > 0.02]
        sheet(acc, P if side > 0 else P[:, ::-1], 0.004, seed + 60 + side, tar_col)
    vv = np.linspace(-1, 1, 10)
    P = np.stack([np.repeat(xs[:, None], 10, 1), H[:, None] * (1 - flare) * vv[None] * 0.995,
                  np.repeat(ZB[:, None], 10, 1) + 0.002], -1)[H > 0.02]
    sheet(acc, P, 0.004, seed + 63, tar_col)
    # deck boards along X clipped to the plan
    rng = np.random.default_rng(seed + 70)
    hmax = float(H.max())
    y0, k = -hmax, 0  # start at the hull side, or the outermost board overhangs and is dropped (a 20 cm gap)
    while y0 < hmax - 0.01:
        w = min(rng.uniform(0.17, 0.23), hmax - y0)
        if w < 0.05:
            break
        yc = y0 + w / 2
        inside = xs[H > abs(yc) + w / 2 - 0.005]
        if np.all(H[H > 0.02] > abs(yc) + w / 2 - 0.005):  # fits along the whole length
            if len(inside) > 2 and inside[-1] - inside[0] > 0.1:
                board(acc, (inside[0] + 0.004, yc, -0.035), (inside[-1] - 0.004, yc, -0.035), (0, 0, 1), w - 0.008,
                      0.035, seed + 80 + k)
        else:
            # the plan narrows under this board (bow / stern): cut it to the curve of the hull side
            ya, yb = y0 + 0.004, y0 + w - 0.004
            yin = min(abs(ya), abs(yb)) if ya * yb > 0 else 0.0
            m = H > yin + 0.03
            if m.sum() > 2:
                xm, Hm = xs[m], H[m] - 0.006
                lo = np.maximum(ya, -Hm)
                hi = np.minimum(yb, Hm)
                vv = np.linspace(0, 1, 6)
                Y = lo[:, None] + (hi - lo)[:, None] * vv[None]
                P = np.stack([np.repeat(xm[:, None], 6, 1), Y, np.full_like(Y, -0.0175)], -1)
                sheet(acc, P, 0.035, seed + 80 + k, wood_col(silver=0.25))
        y0 += w
        k += 1
    wet_below(acc, start)


def build_plank_hull(out, tex):
    reset_scene()
    acc = SAcc()
    hull_shell(acc, lambda x: np.full_like(x, 0.985), lambda x: np.full_like(x, -0.58), -0.995, 0.995, 12100)
    return export_raft(acc, "plank_hull", "Дощатый корпус 2×2 м: обшивка из пяти поясов досок вгладь с просмолёнными "
                       "пазами, днище из досок вдоль X, сверху палубный настил (Z=0), низ −60 см. Ниже ватерлинии (−18 см) "
                       "доски мокрые с тиной. Начало — центр клетки. Имя детали: plank_hull.", tex, out)


def build_hull_bow(out, tex):
    reset_scene()
    acc = SAcc()
    hw = lambda x: 0.985 * np.clip(1 - ((x + 1) / 2) ** 2.3, 0, 1) ** 0.55
    zb = lambda x: -0.58 + 0.40 * ((x + 1) / 2) ** 2.6
    hull_shell(acc, hw, zb, -0.995, 0.985, 12200)
    # stem post following the bow
    # stem post: up the bow, then along under the keel (stays above the bottom line, no hook below)
    zbow = float(zb(np.array([0.97]))[0])
    t = np.linspace(0, 1, 14)
    up_ = np.stack([1.012 - 0.03 * t ** 2, np.zeros_like(t), 0.06 + (zbow - 0.02 - 0.06) * t], -1)
    xk = np.linspace(0.95, 0.45, 16)
    keel = np.stack([xk, np.zeros_like(xk), zb(xk) - 0.022], -1)
    C = np.vstack([up_, keel])
    start = len(acc.v)
    sweep(acc, C, 0.05, 12230, wood_col((0.44, 0.35, 0.25)), K=20, rfn=lambda S, PHI, P0: -0.02 * np.abs(np.sin(PHI)) ** 2)
    wet_below(acc, start)
    return export_raft(acc, "hull_bow", "Нос лодки 2×2 м: обшивка поясами сходится к форштевню на +X, днище поднимается "
                       "к носу, палуба по форме носа (Z=0), низ −60 см у кормового края. Ставится носом по ходу (+X). "
                       "Имя детали: hull_bow.", tex, out)


def build_hull_stern(out, tex):
    reset_scene()
    acc = SAcc()
    hw = lambda x: 0.985 - 0.17 * smooth(-0.2, -0.88, x) ** 1.5
    zb = lambda x: -0.58 + 0.22 * smooth(0.2, -0.88, x) ** 1.6
    hull_shell(acc, hw, zb, -0.88, 0.995, 12300)
    start = len(acc.v)
    # transom: vertical planks across Y, slightly raked
    for k, y in enumerate(np.linspace(-0.72, 0.72, 7)):
        board(acc, (-0.885, y, -0.36), (-0.905, y, 0.02), (-1, 0, 0.05), 0.20, 0.035, 12310 + k)
    # rudder hung on rope gudgeons, tiller over the deck
    for k, z in enumerate((-0.30, -0.05)):
        lash(acc, (-0.96, 0.0, z), (0, 0, 1), 0.03, 0.04, 4, 0.0045, 12320 + k)
    pole(acc, (-0.96, 0.0, -0.40), (-0.96, 0.0, 0.32), 0.03, 12325, ends=(0.0, 0.02), knots=False)
    nu, nv = 30, 10
    U, Vv = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing="ij")
    P = np.stack([-0.99 - Vv * (0.30 - 0.12 * U), np.zeros_like(U), -0.55 + U * 0.55], -1)
    sheet(acc, P, 0.035, 12327, wood_col((0.44, 0.35, 0.25)))
    pole(acc, (-0.96, 0.0, 0.30), (-0.25, 0.0, 0.36), 0.022, 12328, knots=False, taper=0.15, ends=(0.0, 0.02))
    lash(acc, (-0.96, 0.0, 0.28), (0, 0, 1), 0.031, 0.05, 5, 0.004, 12329, cross=(1, 0, 0))
    wet_below(acc, start)
    return export_raft(acc, "hull_stern", "Корма с рулём 2×2 м: обшивка поясами к наклонному транцу на −X (днище "
                       "поднимается к корме), перо руля на верёвочных петлях за транцем, румпель над палубой вперёд. Руль "
                       "выступает за клетку на ~40 см по −X. Ось руля ~(−96, 0) — для поворота в игре. Имя детали: hull_stern.",
                       tex, out)


def export_raft(acc, name, notes, tex, out):
    return finish(acc, name, notes, tex, out, collision="boxes:-1,-1,-0.6,1,1,0", ao=0.3, prefix="Raft", cat="Raft")


BUILDERS = {
    "campfire": build_campfire,
    "rain_catcher": build_rain_catcher,
    "desalinator": build_desalinator,
    "research_table": build_research_table,
    "chest": build_chest,
    "bed": build_bed,
    "drying_rack": build_drying_rack,
    "spit_roast": build_spit_roast,
    "smoker": build_smoker,
    "smelter": build_smelter,
    "torch": build_torch,
    "lantern": build_lantern,
    "wall_lamp": build_wall_lamp,
    "wood_chair": build_wood_chair,
    "wood_table": build_wood_table,
    "crab_trap": build_crab_trap,
    "storage_shelf": build_storage_shelf,
    "clay_pot": build_clay_pot,
    "crop_plot": build_crop_plot,
    "trophy_mount": build_trophy_mount,
    "fish_trap": build_fish_trap,
    "net": build_net,
    "shark_net": lambda out, tex: build_net(out, tex, shark=True),
    "outrigger": build_outrigger,
    "anchor": build_anchor,
    "helm": build_helm,
    "canoe": build_canoe,
    "motor": build_motor,
    "sail": build_sail,
    "big_sail": lambda out, tex: build_sail(out, tex, big=True),
    "canopy": build_canopy,
    "boat_dock": build_boat_dock,
    "plank_hull": build_plank_hull,
    "hull_bow": build_hull_bow,
    "hull_stern": build_hull_stern,
    "stone_floor": build_stone_floor,
    "stone_wall": build_stone_wall,
    "stone_wall_door": lambda out, tex: build_stone_wall(out, tex, opening=(-0.45, 0.45, 0.0, 2.1), name="stone_wall_door"),
    "stone_wall_window": lambda out, tex: build_stone_wall(out, tex, window=(-0.35, 0.35, 1.15, 1.85), name="stone_wall_window"),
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
