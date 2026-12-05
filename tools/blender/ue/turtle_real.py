"""Salt Horizon — green sea turtle (Chelonia mydas) for UE5 (T71, the living source of `turtle_shell`).

    python tools/blender/ue/turtle_real.py [--stage shape|full] [--out SourceArt/Models] [--tex 4096]

A big adult: straight carapace length 95 cm. Smooth oval carapace with 5 vertebral, 4 + 4 costal and 11 + 11
marginal scutes (painted seams with relief, radiating amber streaks, a little algae and a few barnacles), flat
pale plastron, short rounded head with one pair of prefrontal scales and a serrated horny beak, long front
flippers with a single claw, small rounded hind flippers, short tail. Skin scales: dark brown centres with
pale yellow borders (head and flipper tops), cream below.

Signed-distance model (creature_lib), forward +X, origin at the centre of the shell (it swims; on the beach the
plastron rests at Z = -0.13 m). Skeleton: root -> body -> neck -> head -> jaw, flipper_{l,r}_1..4 (shoulder,
forearm, hand, blade tip), hind_{l,r}_1..2, tail. l = +Y.
Clips (30 fps, in place): Swim, SwimFast, Glide, TurnL, TurnR, Breathe, Crawl, Hit, Death.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402

import creature_lib as cl  # noqa: E402
from creature_lib import capsule, ellipsoid, fbm, nrm, smin, smooth, worley  # noqa: E402
from shark_real import poly_sdf2, spline_outline  # noqa: E402

NAME = "Turtle_Green"
SCL = 0.95
HX = SCL / 2


# ---------------------------------------------------------------- shell

def shell_w(x):
    """Half width of the carapace at x: widest a little ahead of the middle, the rear narrower."""
    u = np.clip(np.asarray(x, float) / HX, -1, 1)
    base = np.sqrt(np.clip(1 - u ** 2, 0, 1)) ** 0.9
    return 0.385 * base * (1 - 0.16 * smooth(0.0, -1.0, u) - 0.05 * smooth(0.3, 1.0, u))


def shell_top(x, y):
    u = np.clip(np.asarray(x, float) / HX, -1, 1)
    w = np.maximum(shell_w(x), 1e-4)
    v = np.clip(np.abs(y) / w, 0, 1)
    h = 0.150 * (1 - u ** 2) ** 0.55 * (1 + 0.10 * u)
    return 0.012 + (h - 0.012) * (1 - v ** 2) ** 0.65 - 0.010 * smooth(0.7, 1.0, v)


def shell_bot(x, y):
    u = np.clip(np.asarray(x, float) / HX, -1, 1)
    w = np.maximum(shell_w(x), 1e-4)
    v = np.clip(np.abs(y) / w, 0, 1)
    return -0.095 * (1 - u ** 2) ** 0.4 * (1 - v ** 4) ** 0.5 - 0.004


def d_shell(P):
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    w = shell_w(x)
    # serrated rear margin (marginal scutes end in small points)
    ang = np.arctan2(y, -x)
    serr = 0.006 * np.abs(np.sin(ang * 11)) * smooth(-0.1, -0.35, x / HX)
    dy = np.abs(y) - w - serr
    dx = np.abs(x) - HX * np.where(x > 0, 0.96, 1.0)
    top = z - shell_top(x, y)
    bot = shell_bot(x, y) - z
    d = np.maximum(np.maximum(dy, dx), np.maximum(top, bot))
    # rounded rim: thin edge of the marginals
    return d * 0.8


def d_neck(P):
    d, _ = capsule(P, (0.36, 0, -0.010), (0.53, 0, 0.005), 0.070, 0.060)
    return d


HEAD_C = np.array([0.585, 0.0, 0.018])


def d_head(P):
    q = P - HEAD_C
    rx = np.where(q[:, 0] > 0, 0.090, 0.070)
    rz = np.where(q[:, 2] > 0, 0.058, 0.050)
    ry = 0.062 * (1 - 0.30 * smooth(0.0, 0.09, q[:, 0]))
    k0 = np.sqrt((q[:, 0] / rx) ** 2 + (q[:, 1] / ry) ** 2 + (q[:, 2] / rz) ** 2)
    d = (k0 - 1) * 0.05
    # beak: blunt rounded snout, nostrils
    for s in (1, -1):
        n_ = np.linalg.norm(P - (HEAD_C + np.array([0.083, s * 0.012, 0.022])), axis=-1) - 0.004
        d = np.maximum(d, -n_)
    # eye sockets and eyes
    for s in (1, -1):
        e = HEAD_C + np.array([0.040, s * 0.041, 0.016])
        d = np.maximum(d, -(np.linalg.norm(P - e, axis=-1) - 0.0150))
        d = np.minimum(d, np.linalg.norm(P - e, axis=-1) - 0.0125)
    # mouth slit (the lower jaw is its own part)
    m = (P[:, 2] - (HEAD_C[2] - 0.020 + 0.18 * np.clip(P[:, 0] - HEAD_C[0], 0, None)))
    d = np.maximum(d, (0.0025 - np.abs(m)) * smooth(0.0, 0.02, P[:, 0] - HEAD_C[0] + 0.01))
    return d


def d_jaw(P):
    q = P - (HEAD_C + np.array([0.020, 0, -0.034]))
    k0 = np.sqrt((q[:, 0] / 0.068) ** 2 + (q[:, 1] / (0.050 * (1 - 0.35 * smooth(0, 0.07, q[:, 0])))) ** 2 + (q[:, 2] / 0.022) ** 2)
    return (k0 - 1) * 0.02


# ---------------------------------------------------------------- flippers


class Blade:
    """A flat limb blade: outline (u along the span, v along the chord) in metres, thickness t(u) at the
    leading edge falling toward the trailing edge."""

    def __init__(self, o, U, Vc, outline, t_root, t_tip, lead=0.35):
        self.o = np.asarray(o, float)
        self.U = nrm(np.asarray(U, float))
        Vc = np.asarray(Vc, float)
        self.V = nrm(Vc - (Vc @ self.U) * self.U)
        self.W = np.cross(self.U, self.V)
        self.poly = spline_outline(outline, 120)
        self.span = float(self.poly[:, 0].max())
        self.t_root, self.t_tip, self.lead = t_root, t_tip, lead
        C = np.array([self.o + self.U * u + self.V * v for u, v in self.poly])
        self.lo, self.hi = C.min(0) - 0.05, C.max(0) + 0.05

    def local(self, P):
        q = P - self.o
        return q @ self.U, q @ self.V, q @ self.W

    def sdf(self, P):
        out = np.full(len(P), 0.3)
        near = np.all((P > self.lo) & (P < self.hi), axis=1)
        if not near.any():
            return out
        u, v, w = self.local(P[near])
        dplan = poly_sdf2(np.stack([u, v], 1), self.poly)
        uu = np.clip(u / self.span, 0, 1)
        t = self.t_tip + (self.t_root - self.t_tip) * (1 - uu) ** 1.2
        # thickest along the leading edge (v small), thin trailing edge
        vmin = np.interp(u, *self._edge(min))
        vmax = np.interp(u, *self._edge(max))
        cv = np.clip((v - vmin) / np.maximum(vmax - vmin, 1e-3), 0, 1)
        prof = np.where(cv < self.lead, np.sqrt(np.clip(cv / self.lead, 0, 1)) * 0.6 + 0.4,
                        1 - (cv - self.lead) / (1 - self.lead) * 0.85)
        t = t * np.clip(prof, 0.12, 1)
        dz = np.abs(w) - t / 2
        out[near] = np.sqrt(np.maximum(dplan, 0) ** 2 + np.maximum(dz, 0) ** 2) + np.minimum(np.maximum(dplan, dz), 0)
        return out

    def _edge(self, f):
        if not hasattr(self, "_cache"):
            self._cache = {}
        if f in self._cache:
            return self._cache[f]
        us = np.linspace(self.poly[:, 0].min(), self.poly[:, 0].max(), 60)
        vs = []
        for u in us:
            m = np.abs(self.poly[:, 0] - u) < (us[1] - us[0]) * 1.5
            vs.append(f(self.poly[m, 1]) if m.any() else 0.0)
        self._cache[f] = (us, np.array(vs))
        return self._cache[f]


def front_joints(s):
    """Shoulder, elbow, wrist, blade tip of the front flipper on side s (+1 = +Y), rest = glide, swept back."""
    sh = np.array([0.24, s * 0.20, -0.025])
    el = np.array([0.27, s * 0.33, -0.030])
    wr = np.array([0.22, s * 0.45, -0.032])
    tip = np.array([-0.08, s * 0.80, -0.040])
    return sh, el, wr, tip


def front_blade(s):
    sh, el, wr, tip = front_joints(s)
    U = tip - wr
    L = np.linalg.norm(U)
    # chord direction: backwards (trailing edge toward -X), roughly in the horizontal plane
    Vc = np.array([-1.0, 0, 0]) - nrm(U) * (nrm(U) @ np.array([-1.0, 0, 0]))
    Vc = Vc * 1.0
    out = [(-0.02, 0.0), (0.10 * L, -0.012), (0.45 * L, -0.008), (0.80 * L, 0.004), (1.0 * L, 0.012),
           (0.93 * L, 0.040), (0.70 * L, 0.070), (0.40 * L, 0.115), (0.12 * L, 0.140), (-0.02, 0.120)]
    return Blade(wr, U, Vc, out, 0.040, 0.010)


def hind_joints(s):
    hip = np.array([-0.36, s * 0.15, -0.040])
    kn = np.array([-0.44, s * 0.22, -0.048])
    tip = np.array([-0.60, s * 0.31, -0.050])
    return hip, kn, tip


def hind_blade(s):
    hip, kn, tip = hind_joints(s)
    U = tip - kn
    L = np.linalg.norm(U)
    Vc = np.array([0, 0, 0.0]) + np.array([s * 0.0, 0, 0]) + np.cross(np.array([0, 0, 1.0]), nrm(U)) * s
    out = [(-0.01, -0.035), (0.5 * L, -0.055), (0.95 * L, -0.030), (1.05 * L, 0.0), (0.95 * L, 0.035),
           (0.5 * L, 0.060), (-0.01, 0.040)]
    return Blade(kn, U, Vc, out, 0.030, 0.008, lead=0.5)


_BL = {}


def blades():
    if not _BL:
        for s, sd in ((1, "l"), (-1, "r")):
            _BL[f"front_{sd}"] = front_blade(s)
            _BL[f"hind_{sd}"] = hind_blade(s)
    return _BL


def part_sdfs(P):
    D = {"body": d_shell(P), "neck": d_neck(P), "head": d_head(P), "jaw": d_jaw(P)}
    t, _ = capsule(P, (-0.42, 0, -0.035), (-0.58, 0, -0.055), 0.035, 0.010)
    D["tail"] = t
    B = blades()
    for s, sd in ((1, "l"), (-1, "r")):
        sh, el, wr, tip = front_joints(s)
        D[f"flipper_{sd}_1"], _ = capsule(P, sh, el, 0.050, 0.042)
        D[f"flipper_{sd}_2"], _ = capsule(P, el, wr, 0.042, 0.034)
        bl = B[f"front_{sd}"]
        db = bl.sdf(P)
        u, _, _ = bl.local(P)
        half = u > bl.span * 0.5
        D[f"flipper_{sd}_3"] = np.where(half, db + 0.004, db)
        D[f"flipper_{sd}_4"] = np.where(half, db, db + 0.004)
        # the one claw on the leading edge
        cpos = bl.o + bl.U * bl.span * 0.30 + bl.V * (-0.010)
        c, _ = capsule(P, cpos, cpos + bl.U * 0.030 - bl.V * 0.006, 0.0055, 0.0012)
        D[f"flipper_{sd}_3"] = np.minimum(D[f"flipper_{sd}_3"], c)
        hip, kn, htip = hind_joints(s)
        D[f"hind_{sd}_1"], _ = capsule(P, hip, kn, 0.042, 0.032)
        D[f"hind_{sd}_2"] = B[f"hind_{sd}"].sdf(P)
    return D


def turtle_sdf(P):
    D = part_sdfs(P)
    d = D["body"]
    for nm in ("neck", "head", "jaw", "tail"):
        d = smin(d, D[nm], 0.025 if nm == "neck" else (0.004 if nm == "jaw" else 0.012))
    for sd in "lr":
        limb = smin(smin(D[f"flipper_{sd}_1"], D[f"flipper_{sd}_2"], 0.02), np.minimum(D[f"flipper_{sd}_3"], D[f"flipper_{sd}_4"]), 0.02)
        d = smin(d, limb, 0.03)
        d = smin(d, smin(D[f"hind_{sd}_1"], D[f"hind_{sd}_2"], 0.015), 0.025)
    return d


# ---------------------------------------------------------------- UV charts


def bone_list():
    B = [("root", (0, 0, 0), (0, 0, 0.1), None, False),
         ("body", (0, 0, 0), (0.30, 0, 0), "root", False),
         ("neck", (0.36, 0, -0.010), (0.53, 0, 0.005), "body", False),
         ("head", (0.53, 0, 0.005), tuple(HEAD_C + np.array([0.09, 0, 0.01])), "neck", True),
         ("jaw", tuple(HEAD_C + np.array([-0.030, 0, -0.025])), tuple(HEAD_C + np.array([0.07, 0, -0.040])), "head", False),
         ("tail", (-0.42, 0, -0.035), (-0.58, 0, -0.055), "body", False)]
    bl = blades()
    for s, sd in ((1, "l"), (-1, "r")):
        sh, el, wr, tip = front_joints(s)
        mid = wr + (tip - wr) * 0.5
        B += [(f"flipper_{sd}_1", sh, el, "body", False), (f"flipper_{sd}_2", el, wr, f"flipper_{sd}_1", True),
              (f"flipper_{sd}_3", wr, mid, f"flipper_{sd}_2", True), (f"flipper_{sd}_4", mid, tip, f"flipper_{sd}_3", True)]
        hip, kn, htip = hind_joints(s)
        B += [(f"hind_{sd}_1", hip, kn, "body", False), (f"hind_{sd}_2", kn, htip, f"hind_{sd}_1", True)]
    return [(n, np.array(h, float), np.array(t, float), p, c) for n, h, t, p, c in B]


def part_id(P):
    D = part_sdfs(P)
    names = list(D)
    k = np.argmin(np.stack([D[n] for n in names]), 0)
    nm = np.array(names)[k]
    pid = k * 4
    up = P[:, 2] > 0.0
    # shell: carapace (split left / right along the spine) and plastron
    body = nm == "body"
    pid = np.where(body, np.where(P[:, 2] > shell_bot(P[:, 0], P[:, 1]) + 0.02, 0 + (P[:, 1] < 0), 2), pid)
    seg = {n: (np.array(h), np.array(t)) for n, h, t, _, _ in bone_list()}
    for j, n in enumerate(names):
        if n == "body":
            continue
        m = k == j
        a, b = seg[n]
        if n.startswith(("flipper", "hind")) and n[-1] in "234" or n in ("hind_l_2", "hind_r_2"):
            pid[m] = j * 4 + 2 + (P[m, 2] > (a[2] + b[2]) / 2 + 0.0)            # blades: top / bottom
            continue
        ax = nrm(b - a)
        ref = np.array([0, 0, 1.0]) if abs(ax[2]) < 0.8 else np.array([1.0, 0, 0])
        n_ = nrm(np.cross(ax, ref))
        pid[m] = j * 4 + 2 + ((P[m] - a) @ n_ > 0)
    return np.where(nm == "head", k * 4 + (P[:, 1] > 0) + 2 * (P[:, 2] > HEAD_C[2] - 0.02), pid)


# ---------------------------------------------------------------- paint


def mixc(a, b, f):
    a, b, f = np.asarray(a, float), np.asarray(b, float), np.asarray(f, float)
    n = max(a.shape[0] if a.ndim == 2 else 1, b.shape[0] if b.ndim == 2 else 1, f.shape[0] if f.ndim == 1 else 1)
    a, b, f = np.broadcast_to(a, (n, 3)), np.broadcast_to(b, (n, 3)), np.broadcast_to(f, (n,))
    return a * (1 - f[:, None]) + b * f[:, None]


def scute_centres():
    C = []
    for x in (0.33, 0.165, 0.0, -0.165, -0.32):                 # vertebrals
        C.append((x, 0.0, 0))
    for s in (1, -1):
        for x in (0.25, 0.08, -0.09, -0.26):                    # costals
            C.append((x, s * 0.21 * float(shell_w(np.array([x]))[0]) / 0.36, 1))
        for j in range(11):                                     # marginals around the rim
            a = math.radians(14 + 160 * j / 10)
            x = HX * 0.93 * math.cos(a)
            C.append((x, s * float(shell_w(np.array([x]))[0]) * 0.92, 2))
    C.append((HX * 0.97, 0.0, 2))                               # nuchal
    return np.array([(c[0], c[1]) for c in C]), np.array([c[2] for c in C])


SC_XY, SC_KIND = scute_centres()


def turtle_maps(P, N):
    D = part_sdfs(P)
    names = list(D)
    k = np.argmin(np.stack([D[n] for n in names]), 0)
    part = np.array(names)[k]
    n = len(P)
    body = part == "body"
    carap = body & (P[:, 2] > shell_bot(P[:, 0], P[:, 1]) + 0.012)
    plast = body & ~carap
    skin = ~body
    top = smooth(-0.3, 0.4, N[:, 2])
    nz1 = fbm(P, 0.05, 3)
    nz2 = fbm(P, 0.012, 5)
    nz3 = fbm(P, 0.003, 9)
    hgt = np.full(n, 0.5)
    rough = np.full(n, 0.45)
    col = np.zeros((n, 3))
    # --- carapace scutes: nearest centre in plan (marginals weighted to stay at the rim)
    q = P[:, :2]
    dd = np.linalg.norm(q[:, None, :] - SC_XY[None], axis=-1)
    w = np.maximum(shell_w(P[:, 0]), 1e-3)
    rimv = np.abs(P[:, 1]) / w
    bias = np.where(SC_KIND[None] == 2, -0.06 * smooth(0.75, 0.95, rimv)[:, None] + 0.03, 0.0)
    bias = bias + np.where(SC_KIND[None] == 0, -0.012, 0.0)
    dd = dd + bias
    o = np.argsort(dd, 1)
    d1 = np.take_along_axis(dd, o[:, :1], 1)[:, 0]
    d2 = np.take_along_axis(dd, o[:, 1:2], 1)[:, 0]
    sid = o[:, 0]
    seam = smooth(0.006, 0.0015, (d2 - d1) + 0.002 * nz2)
    c0 = SC_XY[sid]
    rel = q - c0
    ang = np.arctan2(rel[:, 1], rel[:, 0])
    rad = np.linalg.norm(rel, axis=-1)
    # growth centre toward the rear of each scute: radiating amber streaks and growth rings
    streak = 0.5 + 0.5 * np.sin(ang * 9 + 3.0 * nz1 + sid * 1.7)
    streak = smooth(0.55, 0.95, streak) * smooth(0.0, 0.05, rad)
    rings = 0.5 + 0.5 * np.sin(rad * 260 + nz2 * 3)
    olive = np.array([0.30, 0.25, 0.15])
    darkb = np.array([0.16, 0.12, 0.07])
    amber = np.array([0.55, 0.40, 0.18])
    cc = mixc(olive * (1 + 0.15 * nz1)[:, None], darkb, smooth(0.1, 0.7, nz2) * 0.5)
    cc = mixc(cc, amber * (1 + 0.1 * nz3)[:, None], streak * 0.55)
    cc = cc * (1 - 0.06 * rings)[:, None]
    cc = mixc(cc, darkb * 0.8, seam * 0.75)
    # algae film toward the rear and in the seams, barnacles on the rear marginals
    alg = smooth(0.0, 0.6, fbm(P, 0.07, 31)) * smooth(0.1, -0.35, P[:, 0])
    cc = mixc(cc, np.array([0.22, 0.30, 0.12]), alg * 0.55 + seam * 0.15)
    bw1, bw2, bid = worley(P, 0.022, 41)
    barn = (bid < 0.16) * smooth(0.36, 0.20, bw1) * smooth(-0.05, -0.30, P[:, 0])
    crater = smooth(0.16, 0.10, bw1) * (bid < 0.16) * smooth(-0.05, -0.30, P[:, 0])
    cc = mixc(cc, np.array([0.78, 0.76, 0.68]) * (0.9 + 0.1 * nz3)[:, None], barn * 0.9)
    cc = mixc(cc, np.array([0.25, 0.22, 0.18]), crater * 0.8)
    col = np.where(carap[:, None], cc, col)
    hgt = np.where(carap, 0.5 - 0.55 * seam + 0.04 * rings + 0.06 * nz3 + 0.45 * barn - 0.35 * crater, hgt)
    rough = np.where(carap, 0.38 + 0.15 * alg + 0.2 * barn - 0.06 * smooth(0.3, 0.8, nz2), rough)
    # --- plastron: cream-yellow plates with seams along X and across
    pl_seam = np.maximum(smooth(0.005, 0.0015, np.abs(P[:, 1])) * 0.8,
                         smooth(0.005, 0.0015, np.abs(((P[:, 0] + 0.02) % 0.17) - 0.085) - 0.08))
    pc = mixc(np.array([0.86, 0.80, 0.58]) * (1 + 0.05 * nz1)[:, None], np.array([0.62, 0.55, 0.38]), pl_seam * 0.7)
    pc = mixc(pc, np.array([0.70, 0.60, 0.42]), smooth(0.2, 0.8, nz2) * 0.25)
    col = np.where(plast[:, None], pc, col)
    hgt = np.where(plast, 0.5 - 0.45 * pl_seam + 0.05 * nz3, hgt)
    rough = np.where(plast, 0.55, rough)
    # --- skin: polygonal scales, size by region
    head = (part == "head") | (part == "jaw")
    limb = np.char.startswith(part, "flipper") | np.char.startswith(part, "hind")
    cell = np.where(head, 0.011, np.where(limb, 0.016, 0.0055))
    sc_d1 = np.zeros(n)
    sc_d2 = np.zeros(n)
    sc_id = np.zeros(n)
    for cs in (0.011, 0.016, 0.0055):
        m = skin & (cell == cs)
        if m.any():
            a1, a2, ii = worley(P[m], cs, 51 + int(cs * 1e4))
            sc_d1[m], sc_d2[m], sc_id[m] = a1, a2, ii
    border = smooth(0.10, 0.02, sc_d2 - sc_d1)
    brown = np.array([0.22, 0.15, 0.08]) * (0.85 + 0.3 * sc_id)[:, None]
    yell = np.array([0.80, 0.68, 0.40])
    belly = smooth(0.1, -0.4, N[:, 2])
    sk = mixc(brown, yell, border * 0.85)
    sk = mixc(sk, np.array([0.84, 0.78, 0.60]) * (1 + 0.05 * nz2)[:, None], belly * 0.85)
    neck = (part == "neck") | (part == "tail")
    sk = np.where(neck[:, None], mixc(mixc(np.array([0.36, 0.30, 0.20]), np.array([0.70, 0.62, 0.44]), border * 0.5),
                                      np.array([0.80, 0.74, 0.58]), belly * 0.8 + 0.2 * smooth(0, 1, nz2)), sk)
    # beak: dark horn with a serrated pale cutting edge; eyes dark, glossy
    beak = head & (P[:, 0] > HEAD_C[0] + 0.055) & (np.abs(P[:, 2] - (HEAD_C[2] - 0.020)) < 0.03)
    sk = np.where(beak[:, None], np.array([0.20, 0.17, 0.12]) * (1 + 0.2 * nz2)[:, None], sk)
    eye = np.zeros(n, bool)
    for s in (1, -1):
        e = HEAD_C + np.array([0.040, s * 0.041, 0.016])
        de = np.linalg.norm(P - e, axis=-1)
        eye |= de < 0.0135
    sk = np.where(eye[:, None], np.array([0.05, 0.035, 0.025]), sk)
    claw = limb & (np.char.endswith(part, "_3")) & (D["flipper_l_3"] < -0.0 + 1) & False
    col = np.where(skin[:, None], sk, col)
    hgt = np.where(skin & ~eye, 0.5 + 0.30 * (1 - border) * smooth(0.0, 0.4, sc_d2 - sc_d1) - 0.3 * border + 0.05 * nz3, hgt)
    rough = np.where(skin, 0.42 - 0.1 * belly, rough)
    rough = np.where(eye, 0.05, rough)
    rough = np.where(beak, 0.30, rough)
    del claw, top
    return np.clip(hgt, 0, 1), np.clip(col, 0, 1), np.clip(rough, 0.04, 1)


def weights(V):
    D = part_sdfs(V)
    dmin = np.min(np.stack(list(D.values())), 0)
    W = {}
    for nm, d in D.items():
        kk = 0.010 if nm in ("neck", "head", "body") else 0.006
        w = np.exp(-np.clip(d - dmin, 0, None) / kk)
        W[nm] = np.where(w > 0.03, w, 0.0)
    W["root"] = np.zeros(len(V))
    return W


# ---------------------------------------------------------------- animation

X, Y, Zax = (1, 0, 0), (0, 1, 0), (0, 0, 1)


def span_axis(s):
    sh, el, wr, tip = front_joints(s)
    return tuple(nrm(tip - sh))


def flipper(s, elev, feather, sweep, bend=0.0):
    """Front flipper on side s: elev + raises the flipper (deg), feather + turns the leading edge up,
    sweep + brings it forward."""
    sd = "l" if s > 0 else "r"
    ax = span_axis(s)
    return {f"flipper_{sd}_1": [(X, s * elev), (Zax, s * sweep)],
            f"flipper_{sd}_2": [(ax, s * feather * 0.5)],
            f"flipper_{sd}_3": [(ax, s * feather * 0.5), (X, s * bend)],
            f"flipper_{sd}_4": [(X, s * bend * 1.4)]}


def hind(s, steer, fold=0.0):
    sd = "l" if s > 0 else "r"
    return {f"hind_{sd}_1": [(Zax, s * steer * 0.5), (X, s * fold)], f"hind_{sd}_2": [(X, s * steer)]}


def merge(*ds):
    out = {}
    for d in ds:
        for k, v in d.items():
            out.setdefault(k, []).extend(v)
    return out


def stroke(u, amp):
    """Underwater flight: downstroke (u 0..0.45) then upstroke; feathering leads elevation by a quarter."""
    elev = amp * 38 * math.cos(u * math.tau)
    feather = amp * 32 * math.sin(u * math.tau)
    sweep = amp * 14 * math.sin(u * math.tau + 0.6)
    bend = amp * 10 * math.cos(u * math.tau - 0.9)
    return elev, feather, sweep, bend


def pose(clip, t, T):
    u = t / T
    if clip in ("Swim", "SwimFast", "TurnL", "TurnR"):
        amp = 1.25 if clip == "SwimFast" else 1.0
        turn = {"TurnL": 1, "TurnR": -1}.get(clip, 0)
        e, f, sw, b = stroke(u, amp)
        R = merge(flipper(1, e * (1 - 0.35 * max(0, turn)), f, sw, b), flipper(-1, e * (1 - 0.35 * max(0, -turn)), f, sw, b),
                  hind(1, 8 * math.sin(u * math.tau) + 18 * turn), hind(-1, 8 * math.sin(u * math.tau) - 18 * turn),
                  {"body": [(Y, -2.5 * amp * math.sin(u * math.tau)), (X, -10 * turn), (Zax, 4 * turn)],
                   "neck": [(Y, 2.0 * math.sin(u * math.tau + 0.8)), (Zax, 8 * turn)],
                   "head": [(Y, 1.5 * math.sin(u * math.tau + 1.2)), (Zax, 6 * turn)],
                   "tail": [(Zax, 5 * math.sin(u * math.tau)), (Zax, -10 * turn)]})
        return R, {"body": (0, 0, 0.012 * amp * math.sin(u * math.tau + 0.4))}
    if clip == "Glide":
        R = merge(flipper(1, -4 + 3 * math.sin(u * math.tau), 4 * math.sin(u * math.tau * 2), -6, 0),
                  flipper(-1, -4 + 3 * math.sin(u * math.tau + 0.5), 4 * math.sin(u * math.tau * 2 + 0.5), -6, 0),
                  hind(1, 5 * math.sin(u * math.tau)), hind(-1, 5 * math.sin(u * math.tau + 1)),
                  {"neck": [(Zax, 10 * math.sin(u * math.tau)), (Y, -3)], "head": [(Zax, 8 * math.sin(u * math.tau + 0.4))],
                   "body": [(X, 2 * math.sin(u * math.tau))]})
        return R, {}
    if clip == "Breathe":
        # rises to the surface: body pitches up, head out, the beak opens for a breath at 1.2-1.6 s
        up = smooth(0.0, 0.35, u) * smooth(1.0, 0.7, u)
        bre = smooth(0.38, 0.45, u) * smooth(0.55, 0.48, u)
        e, f, sw, b = stroke((u * 1.2) % 1.0, 0.45)
        R = merge(flipper(1, e, f, sw, b), flipper(-1, e, f, sw, b), hind(1, 6), hind(-1, 6),
                  {"body": [(Y, -22 * up)], "neck": [(Y, -18 * up)], "head": [(Y, -10 * up)], "jaw": [(Y, 16 * bre)]})
        return R, {"body": (0, 0, 0.05 * up)}
    if clip == "Crawl":
        # on the beach: both front flippers pull together, the body is heaved forward and drops
        ph = u
        pull = math.sin(ph * math.tau)
        lift = max(0.0, math.sin(ph * math.tau))
        R = merge(flipper(1, -18 + 18 * lift, 10 * pull, -30 * pull, 8 * pull), flipper(-1, -18 + 18 * lift, 10 * pull, -30 * pull, 8 * pull),
                  hind(1, -10 * pull, 10), hind(-1, -10 * pull, 10),
                  {"body": [(Y, -4 * lift)], "neck": [(Y, -6 * lift + 4)], "head": [(Y, 3 * lift)]})
        return R, {"body": (0, 0, 0.025 * lift)}
    if clip == "Hit":
        j = smooth(0.0, 0.05, t) * math.exp(-max(0.0, t - 0.05) * 6) * math.cos(max(0.0, t - 0.05) * 22)
        R = merge(flipper(1, 20 * j, 0, -15 * abs(j), 0), flipper(-1, 20 * j, 0, -15 * abs(j), 0),
                  {"body": [(X, 10 * j), (Y, 6 * j)], "neck": [(Y, 25 * abs(j))], "head": [(Y, 10 * abs(j))]})
        return R, {"body": (-0.02 * j, 0, 0)}
    if clip == "Death":
        limp = smooth(0.0, 1.0, t)
        roll = smooth(0.8, 3.6, t)
        R = merge(flipper(1, -25 * limp, 15 * limp, -20 * limp, 15 * limp), flipper(-1, -25 * limp, 15 * limp, -20 * limp, 15 * limp),
                  hind(1, 15 * limp, 15 * limp), hind(-1, 15 * limp, 15 * limp),
                  {"body": [(X, 175 * roll), (Y, 6 * math.sin(t * 3) * (1 - roll))], "neck": [(Y, 30 * limp)],
                   "head": [(Y, 20 * limp)], "jaw": [(Y, 10 * limp)]})
        return R, {}
    raise KeyError(clip)


CLIPS = {"Swim": (2.4, True), "SwimFast": (1.4, True), "Glide": (4.0, True), "TurnL": (2.4, True), "TurnR": (2.4, True),
         "Breathe": (3.0, False), "Crawl": (2.2, True), "Hit": (0.8, False), "Death": (4.0, False)}


def spec():
    lo = np.array([-0.70, -0.86, -0.17])
    hi = np.array([0.72, 0.86, 0.19])
    return dict(
        name=NAME, cat="Fauna", size=1.25, centre=(0.0, 0, 0.0), bounds=(lo, hi), sdf=turtle_sdf, part=part_id,
        maps=turtle_maps, bones=bone_list, weights=weights, clips=CLIPS, pose=pose, loc_bones=["body"],
        height_m=0.0012, cage=(0.004, 0.010), ao_size=0.35,
        preview_clips=["Swim", "Breathe", "Crawl", "Death"],
        anim_views=[((0.0, -3.5, 0.6), 1.8), ((0.0, 0.0, 3.5), 1.9)],
        info=dict(forward="+X", origin="centre of the shell; plastron bottom at Z -13 cm (lay it on the sand there)",
                  carapace_length_cm=SCL * 100, flipper_span_cm=160, breathe_time_s=1.2),
        notes=("Зелёная черепаха T71 (источник `turtle_shell`): панцирь 95 см, щитки, водоросли и балянусы на корме. "
               "Начало — центр панциря, X вперёд. Клипы без смещения корня: Swim, SwimFast, Glide, TurnL/R, Breathe "
               "(всплывает за воздухом), Crawl (по пляжу), Hit, Death (переворачивается брюхом вверх)."))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="shape")
    ap.add_argument("--out", default="SourceArt/Models")
    ap.add_argument("--tex", type=int, default=4096)
    ap.add_argument("--tris", type=int, default=40000)
    ap.add_argument("--vox", type=float, default=0.004)
    ap.add_argument("--reuse-tex", default="")
    ap.add_argument("--preview", default="/tmp/turtle_shape.png")
    a = ap.parse_args(argv)
    sp = spec()
    if a.stage == "full":
        cl.build_creature(sp, a.out, a.tex, a.tris, a.vox, reuse_tex=a.reuse_tex)
    else:
        cl.shape_preview(sp, a.vox, a.preview)


if __name__ == "__main__":
    main(sys.argv[1:])
