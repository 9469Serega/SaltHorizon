"""Salt Horizon T75 — coastal plants for the beach and the beach crest (Stranded-Deep-like island edge).

    /opt/bpyenv/bin/python tools/blender/ue/coastal_real.py [--out SourceArt/Models] [--tex 2048] [names...]

  Pandanus_A        screw pine ~5 m: ringed trunk on stilt roots, forked branches, spiral rosettes of long keeled
                    strap leaves with spiny edges, dead skirts, one hanging syncarp fruit
  Scaevola_A        beach naupaka mound ~1.3 x 2.4 m: fleshy spoon leaves in terminal rosettes, white half-flowers,
                    white berries
  BeachCreeper_A    goat's-foot morning glory: runners over the sand (~3.5 m patch), notched two-lobed leaves on
                    upright petioles, pink-purple funnel flowers
  PalmSprout_A      sprouting coconut: weathered husk half sunk in sand, sheath, plicate bifid seedling leaves, roots
  PalmFrond_Fallen_A  dead coconut frond ~3.3 m lying on the ground: boot, flattened rachis, curled broken leaflets

Same numpy mesh accumulator as jungle_real (colour + roughness per vertex, baked by ue_export).
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402,F401
import numpy as np  # noqa: E402

from hero_lib import frames, reset_scene  # noqa: E402
from jungle_real import Acc  # noqa: E402
from reef_real import mix, set_verts, smart_uv, smooth, value_noise3, vcol_material, verts_of  # noqa: E402
from ue_export import export_asset  # noqa: E402

UP = np.array([0.0, 0.0, 1.0])


def nrm(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) + 1e-12)


def path(base, d0, L, n, pull=None, k=0.0, droop=0.0, wob=0.0, rng=None):
    """Polyline from base along d0; bends towards `pull` (k per metre) and down (droop per metre, growing)."""
    pts = [np.asarray(base, float)]
    d = nrm(d0)
    step = L / (n - 1)
    for i in range(n - 1):
        s = i / (n - 1)
        if pull is not None:
            d = d + np.asarray(pull) * k * step
        d = d - UP * droop * step * (0.3 + 1.6 * s)
        if wob and rng is not None:
            d = d + rng.normal(0, wob, 3) * step
        d = nrm(d)
        pts.append(pts[-1] + d * step)
    return np.array(pts)


def side_frame(C):
    """Tangent, a horizontal-ish side vector and the 'upper surface' normal along a midrib."""
    T, N, _ = frames(C)
    side = np.cross(T, UP)
    bad = np.linalg.norm(side, axis=1) < 1e-4
    side[bad] = N[bad]
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    up_ = np.cross(side, T)
    return T, side, up_


def blade(acc, C, half_w, U, prof, col, rough, mat, twist=None):
    """Leaf surface around midrib C: half_w (rows,), U (cols,) in -1..1, prof(rows, cols) height along the
    upper normal (in metres). Returns the vertex grid."""
    T, side, up_ = side_frame(C)
    if twist is not None:
        tw = twist[:, None]
        side, up_ = side * np.cos(tw) + up_ * np.sin(tw), up_ * np.cos(tw) - side * np.sin(tw)
    P = (C[:, None, :] + side[:, None, :] * (half_w[:, None] * U[None, :])[..., None]
         + up_[:, None, :] * prof[..., None])
    acc.grid(P, col, rough, mat)
    return P


# ================================================================== pandanus


def build_pandanus(out, tex):
    reset_scene()
    rng = np.random.default_rng(7501)
    mats = [vcol_material("pandan_trunk", micro=0.0006, micro_scale=500),
            vcol_material("pandan_wood", micro=0.0005, micro_scale=600),
            vcol_material("pandan_leaf", micro=0.00008, micro_scale=2500),
            vcol_material("pandan_fruit", micro=0.0003, micro_scale=900)]
    acc = Acc()

    def bark_col(P, s, base=(0.47, 0.43, 0.37)):
        n1 = value_noise3(P, 6, 11)
        n2 = value_noise3(P, 40, 12)
        c = mix(base, (0.36, 0.32, 0.27), 0.5 + 0.5 * n1)
        c = mix(c, (0.60, 0.58, 0.52), smooth(0.45, 0.9, n2) * 0.5)          # pale lichen-grey flecks
        return c

    def ringed(pts, r0, r1, spacing, amp, seed):
        dist = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        ph = dist / spacing + 0.15 * value_noise3(pts, 3, seed)
        ring = np.exp(-((ph - np.round(ph)) / 0.12) ** 2)
        r = np.interp(dist / dist[-1], [0, 1], [r0, r1])
        return r * (1 + amp * ring), ring

    # ---- trunk (narrows towards the ground: the stilt roots carry it)
    H = 1.9
    lean = nrm([0.25, 0.08, 1.0])
    trunk = path((0, 0, -0.05), lean, H + 0.05, 120, pull=nrm([-0.2, 0.1, 1]), k=0.12)
    rad = np.interp(np.linspace(0, 1, len(trunk)), [0, 0.25, 0.4, 1.0], [0.075, 0.12, 0.135, 0.115])
    rr, ring = ringed(trunk, 1, 1, 0.045, 0.05, 31)
    rr = rad * rr

    def tubercles(ang):
        return 1.0 + 0.018 * np.cos(ang * 7.0) ** 8
    acc.tube(trunk, rr, lambda P, s: bark_col(P, s), 0.85, 0, sides=36, radial=tubercles)

    # ---- stilt roots: from the lower trunk out and down into the sand
    Tt, Nt, Bt = frames(trunk)
    roots = []
    nroot = 11
    for k in range(nroot):
        a = k / nroot * 2 * math.pi + rng.normal(0, 0.25)
        zt = rng.uniform(0.35, 1.25)
        i = int(np.searchsorted(trunk[:, 2], zt))
        dirh = np.array([math.cos(a), math.sin(a), 0.0])
        start = trunk[i] + dirh * rad[i] * 0.8
        reach = 0.35 + 0.65 * zt * rng.uniform(0.8, 1.2)
        aerial = k in (3, 8)                              # two roots still hanging free
        end = trunk[0] * [1, 1, 0] + dirh * reach + np.array([0, 0, -0.06])
        if aerial:
            end = start + dirh * 0.25 + np.array([0, 0, -zt * 0.6])
        ctrl = start + dirh * reach * 0.42 - np.array([0, 0, zt * 0.25])
        t = np.linspace(0, 1, 40)[:, None]
        pts = (1 - t) ** 2 * start + 2 * (1 - t) * t * ctrl + t ** 2 * end
        pts += np.stack([value_noise3(pts, 4, 40 + k), value_noise3(pts, 4, 60 + k), np.zeros(len(pts))], -1) * 0.008
        r0 = rng.uniform(0.028, 0.045)
        rr_ = np.full(len(pts), r0)
        rr_[:4] *= [1.5, 1.3, 1.12, 1.04]                  # flare where it leaves the trunk
        cap = smooth(0.80, 1.0, t[:, 0])
        rr_ *= 1 + 0.25 * cap - (0.45 * smooth(0.95, 1.0, t[:, 0]) if aerial else 0)
        roots.append(pts)

        def rcol(P, s, aerial=aerial):
            c = mix((0.47, 0.42, 0.35), (0.38, 0.33, 0.27), 0.5 + 0.5 * value_noise3(P, 18, 77))
            c = mix(c, (0.66, 0.50, 0.34), smooth(0.80, 0.98, s) * (0.8 if aerial else 0.25))  # pale orange cap
            c = mix(c, (0.30, 0.25, 0.20), smooth(0.08, 0.0, P[:, 2]) * 0.5)                     # wet sand line
            lent = smooth(0.55, 0.8, value_noise3(P, 90, 78))
            return mix(c, (0.62, 0.56, 0.46), lent * 0.5)
        acc.tube(pts, rr_, rcol, 0.8, 1, sides=14)

    # ---- branches: sympodial forks, each ending in a leaf rosette
    tips = []

    def branch(p, d, L, r0, depth):
        pts = path(p, d, L, max(12, int(L / 0.03)), pull=UP, k=1.1 if depth else 0.5, wob=0.6, rng=rng)
        rr_, _ = ringed(pts, r0, r0 * 0.78, 0.035, 0.07, 90 + depth * 7 + len(tips))
        acc.tube(pts, rr_, lambda P, s: bark_col(P, s, (0.44, 0.41, 0.36)), 0.85, 1, sides=18)
        T_ = nrm(pts[-1] - pts[-2])
        if depth < 2 and (depth == 0 or rng.random() < 0.65):
            n_ch = 2 if depth else 3
            base_a = rng.uniform(0, 2 * math.pi)
            for c in range(n_ch):
                a = base_a + c * 2 * math.pi / n_ch + rng.normal(0, 0.3)
                out_ = np.array([math.cos(a), math.sin(a), 0.0])
                nd = nrm(T_ * 0.35 + out_ * 1.0)
                Lc = (1.25 if depth == 0 else 0.75) * rng.uniform(0.8, 1.15)
                branch(pts[-1] - T_ * 0.02, nd, Lc, r0 * 0.78, depth + 1)
        else:
            tips.append((pts[-1], T_, r0 * 0.78))

    top = trunk[-1]
    branch(top - Tt[-1] * 0.02, Tt[-1], 0.35, rad[-1] * 0.98, 0)
    # ---- leaf rosettes
    n_leaf = 0
    for ti, (p, ax, r0) in enumerate(tips):
        ax = nrm(ax + UP * 0.6)
        ref = nrm(np.cross(ax, [0.3, 1, 0]))
        ref2 = np.cross(ax, ref)
        nl = int(rng.integers(36, 46))
        n_dead = int(rng.integers(6, 11))
        stem_len = 0.22
        # stem segment that carries the leaf bases (rings of leaf scars, green-grey)
        sp = path(p - ax * 0.02, ax, stem_len, 12)
        acc.tube(sp, np.linspace(r0, r0 * 0.9, 12), lambda P, s: mix((0.44, 0.41, 0.34), (0.45, 0.50, 0.32), s), 0.7, 1, sides=14)
        for j in range(nl + n_dead):
            dead = j < n_dead
            age = 1 - (j - n_dead) / max(1, nl - 1) if not dead else 1.0     # 1 = oldest living, 0 = youngest
            phi = j * (2 * math.pi / 3 + 0.075) + ti * 1.3                   # three spiral ranks: "screw" pine
            h = stem_len * (j / (nl + n_dead)) ** 0.8
            radial = math.cos(phi) * ref + math.sin(phi) * ref2
            base = p + ax * h + radial * (r0 * 0.85)
            if dead:
                pitch = math.radians(rng.uniform(120, 165))                 # hanging skirt
            else:
                pitch = math.radians(12 + 78 * age ** 1.3 + rng.normal(0, 6))
            d0 = nrm(ax * math.cos(pitch) + radial * math.sin(pitch))
            L = (1.05 + 0.5 * math.sin(math.pi * min(1, 0.25 + 0.85 * (1 - age)))) * rng.uniform(0.85, 1.1)
            if dead:
                L *= rng.uniform(0.6, 0.9)
            if not dead and age < 0.12:
                L *= 0.55 + 4 * age                                           # unfolding centre leaves
            W = rng.uniform(0.032, 0.040)                                     # half width
            rows = max(30, int(L / 0.011))
            C = path(base, d0, L, rows, droop=(0.5 + 1.6 * age) if not dead else 0.2, wob=0.25, rng=rng)
            s = np.linspace(0, 1, rows)
            # width: clasping base, long parallel blade, long acuminate tip
            hw = W * (0.75 + 0.55 * smooth(0.06, 0.0, s)) * (1 - 0.97 * smooth(0.45, 1.0, s) ** 1.3)
            tooth = (np.arange(rows) % 2) * smooth(0.05, 0.12, s)               # spines along the margin
            U = np.array([-1.0, -0.82, -0.55, -0.25, 0.0, 0.25, 0.55, 0.82, 1.0])
            hwm = hw[:, None] * (1 + 0.11 * tooth[:, None] * (np.abs(U)[None, :] > 0.99))
            # keeled M-profile: midrib down, two lateral pleats up, margins slightly down
            fold = hw[:, None] * (0.55 * np.abs(U)[None, :] - 0.38 * smooth(0.6, 1.0, np.abs(U))[None, :])
            if dead:
                fold = fold + hw[:, None] * 0.6 * (U[None, :] ** 2)              # dry leaves roll up
            twist = np.linspace(0, rng.normal(0, 0.5), rows)
            # colour
            g = mix((0.25, 0.40, 0.14), (0.31, 0.44, 0.16), rng.random())
            col = np.broadcast_to(np.asarray(g), (rows, len(U), 3)).copy()
            col = mix(col, (0.55, 0.62, 0.40), (np.abs(U) < 0.05)[None, :] * np.ones((rows, 1)) * 0.45)    # midrib
            col = mix(col, (0.62, 0.68, 0.45), smooth(0.10, 0.0, s)[:, None] * np.ones((1, len(U))) * 0.8)  # pale base
            col = mix(col, (0.48, 0.42, 0.20), (smooth(0.9, 1.0, np.abs(U))[None, :] * 0.35 + tooth[:, None] * 0.0))
            col = mix(col, (0.55, 0.45, 0.25), smooth(0.80 - 0.3 * age, 1.0, s)[:, None] * np.ones((1, len(U))) * (0.3 + 0.6 * age))
            if dead:
                dc = mix((0.52, 0.42, 0.30), (0.62, 0.56, 0.46), rng.random())
                col = mix(col, dc, 0.92)
            Pn = value_noise3(np.c_[s * L * 3, np.full(rows, n_leaf), np.zeros(rows)], 4, 700)
            col = col * (0.92 + 0.08 * Pn[:, None, None])
            rough = np.full((rows, len(U)), 0.62 if dead else 0.32)
            T_, side, up_ = side_frame(C)
            tw = twist[:, None]
            side_t = side * np.cos(tw) + up_ * np.sin(tw)
            up_t = up_ * np.cos(tw) - side * np.sin(tw)
            P = C[:, None, :] + side_t[:, None, :] * (hwm * U[None, :])[..., None] + up_t[:, None, :] * fold[..., None]
            acc.grid(P, col, rough, 2)
            n_leaf += 1

    # ---- syncarp fruit hanging under the biggest rosette
    p, ax, r0 = max(tips, key=lambda t_: t_[0][2])
    stalk = path(p + ax * 0.05, nrm(-ax + np.array([0.3, 0.0, 0.0])), 0.32, 16, pull=-UP, k=2.0)
    acc.tube(stalk, np.full(16, 0.012), lambda P, s: np.tile([0.40, 0.42, 0.25], (len(P), 1)), 0.6, 1, sides=10)
    c0 = stalk[-1] - UP * 0.11
    rows, cols = 40, 48
    th = np.linspace(0, math.pi, rows)[:, None]
    ph = np.linspace(0, 2 * math.pi, cols, endpoint=False)[None, :]
    dirs = np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th) * np.ones_like(ph)], -1)
    # phalanges: nearest of ~60 fibonacci centres -> domed polygonal keys with grooves between
    nk = 62
    ii = np.arange(nk) + 0.5
    fc = np.stack([np.cos(ii * 2.39996) * np.sqrt(1 - (1 - 2 * ii / nk) ** 2),
                   np.sin(ii * 2.39996) * np.sqrt(1 - (1 - 2 * ii / nk) ** 2), 1 - 2 * ii / nk], -1)
    D = dirs.reshape(-1, 3)
    dots = D @ fc.T
    srt = np.sort(dots, axis=1)
    edge = (srt[:, -1] - srt[:, -2])                       # 0 on the groove between two keys
    key = np.argmax(dots, axis=1)
    dome = smooth(0.0, 0.06, edge)
    r = 0.105 * (0.93 + 0.07 * dome)
    ell = np.array([1.0, 1.0, 1.2])
    P = c0 + D * r[:, None] * ell
    krng = np.random.default_rng(55)
    ripe = krng.random(nk) ** 2 * smooth(0.6, -0.8, fc[:, 2])          # lower keys ripen first (orange-red)
    col = mix((0.42, 0.52, 0.20), (0.85, 0.48, 0.15), ripe[key])
    col = mix(col, (0.30, 0.30, 0.16), (1 - dome) * 0.6)
    col = mix(col, (0.32, 0.26, 0.16), smooth(0.85, 1.0, dots.max(1)) * 0.3)   # dark stigma tip of each key
    acc.grid(P.reshape(rows, cols, 3), col.reshape(rows, cols, 3), np.full((rows, cols), 0.45), 3, wrap=True)

    o = acc.build("pandanus", mats)
    smart_uv(o, 66, 0.002)
    print("pandanus leaves", n_leaf, "tips", len(tips))
    return export_asset("Pandanus_A", "Nature", out_root=out, tex=tex, two_sided=True, foliage=True,
                        collision="bands:pandan_trunk:3", material="M_Foliage", nanite=True, ao_distance=0.25, uv="keep",
                        notes="Пандан (винтовая пальма, Pandanus tectorius) ~5 м: кольчатый ствол на 11 ходульных корнях "
                              "(два ещё висят в воздухе), вилки ветвей, розетки длинных килеватых листьев с шипами по краю "
                              "по трём спиралям, сухие «юбки», соплодие-«ананас». Ставить на гребень пляжа и у кромки "
                              "джунглей, по 1–3. Коллизия — 3 UCX по стволу.")


# ================================================================== scaevola


def build_scaevola(out, tex):
    from reef_real import grow
    reset_scene()
    rng = np.random.default_rng(7502)
    mats = [vcol_material("scaevola_stem", micro=0.0003, micro_scale=800),
            vcol_material("scaevola_leaf", micro=0.00006, micro_scale=3000),
            vcol_material("scaevola_flower", micro=0.00005, micro_scale=3000)]
    acc = Acc()
    roots = []
    for k in range(16):
        a = k / 16 * 2 * math.pi + rng.normal(0, 0.2)
        r_ = rng.uniform(0.0, 0.25)
        roots.append(((math.cos(a) * r_, math.sin(a) * r_, 0.0),
                      (math.cos(a) * rng.uniform(0.6, 1.2), math.sin(a) * rng.uniform(0.6, 1.2), 0.7),
                      rng.uniform(1.0, 1.5)))

    def rad(depth, s):
        return (0.022 if depth == 0 else 0.013 / depth) * (1 - 0.5 * s) + 0.006

    branches, tips = grow(7503, roots, step=0.05, max_len=1.5, branch_p=0.2, branch_ang=35, up_bias=0.10,
                          out_bias=0.10, wobble=0.18, radius_fn=rad, min_z=0.02, max_tips=130)
    for pts, rr in branches:
        acc.tube(pts, rr, lambda P, s: mix((0.48, 0.45, 0.38), (0.45, 0.55, 0.30), smooth(0.5, 1.0, s)) *
                 (0.9 + 0.1 * value_noise3(P, 40, 5)[:, None]), 0.7, 0, sides=8)
    n_leaf = 0
    rows, cols = 13, 9
    S, Uc = np.meshgrid(np.linspace(0, 1, rows), np.linspace(-1, 1, cols), indexing="ij")
    for ti, (tp, d) in enumerate(tips):
        ax = nrm(d * 0.5 + UP * 0.8)
        ref = nrm(np.cross(ax, rng.normal(0, 1, 3)))
        ref2 = np.cross(ax, ref)
        nl = int(rng.integers(14, 22))
        for j in range(nl):
            age = 1 - j / (nl - 1)                                 # 1 = outer (old) .. 0 = centre (young)
            phi = j * 2.39996 + ti
            radial = math.cos(phi) * ref + math.sin(phi) * ref2
            base = tp + ax * (0.06 * (1 - age)) + radial * 0.008
            pitch = math.radians(15 + 70 * age ** 1.2 + rng.normal(0, 6))
            d0 = nrm(ax * math.cos(pitch) + radial * math.sin(pitch))
            L = (0.07 + 0.11 * min(1.0, age * 1.6)) * rng.uniform(0.85, 1.15)
            C = path(base, d0, L, rows, droop=0.5 + 2.5 * age)
            s = S[:, 0]
            # spatulate: narrow wedge base, widest at ~75 %, broadly rounded tip
            hw = L * 0.36 * (np.clip(s / 0.75, 0, 1) ** 1.3 * 0.85 + 0.05) * np.sqrt(np.clip(1 - smooth(0.7, 1.0, s) ** 2, 0, 1) + 0.0)
            hw = np.maximum(hw, 0.002)
            cup = hw[:, None] * (0.35 * Uc ** 2) - hw[:, None] * 0.05 * smooth(0.1, 0.0, np.abs(Uc))
            g = mix((0.42, 0.60, 0.20), (0.36, 0.52, 0.18), rng.random())
            col = np.broadcast_to(np.asarray(g), (rows, cols, 3)).copy()
            col = mix(col, (0.74, 0.80, 0.52), smooth(0.08, 0.0, np.abs(Uc)) * 0.6)            # pale fleshy midrib
            col = mix(col, (0.62, 0.66, 0.30), smooth(0.85, 1.0, np.abs(Uc)) * 0.25)           # thin bright edge
            if age > 0.85 and rng.random() < 0.12:
                col = mix(col, (0.80, 0.70, 0.28), 0.75)                                       # yellowing old leaf
            elif age < 0.3:
                col = mix(col, (0.55, 0.70, 0.28), 0.4)                                        # fresh centre
            blade(acc, C, hw, np.linspace(-1, 1, cols), cup, col, np.full((rows, cols), 0.30), 1)
            n_leaf += 1
        # white half-flowers (five petals fanned to one side) and berries in some axils
        if rng.random() < 0.45:
            for f in range(int(rng.integers(2, 5))):
                phi = rng.uniform(0, 2 * math.pi)
                radial = math.cos(phi) * ref + math.sin(phi) * ref2
                fb = tp + ax * 0.02 + radial * 0.03
                fd = nrm(radial + ax * 0.6)
                tube_pts = path(fb, fd, 0.012, 5)
                acc.tube(tube_pts, np.linspace(0.0015, 0.003, 5), lambda P, s: np.tile([0.80, 0.80, 0.70], (len(P), 1)), 0.4, 2, sides=6)
                o_ = tube_pts[-1]
                fside = nrm(np.cross(fd, UP + 1e-3))
                fup = np.cross(fside, fd)
                for pk in range(5):
                    a = math.radians(-80 + pk * 40)
                    pd = nrm(fd * 0.25 + fside * math.sin(a) + fup * math.cos(a) * 0.9)
                    Cp = path(o_, pd, 0.014, 6, droop=3.0)
                    sp = np.linspace(0, 1, 6)
                    hwp = 0.0035 * np.sin(np.pi * np.clip(sp * 0.9 + 0.1, 0, 1)) + 0.0006
                    colp = np.broadcast_to(np.array([0.93, 0.92, 0.88]), (6, 3, 3)).copy()
                    colp = mix(colp, (0.70, 0.50, 0.60), (np.abs(np.linspace(-1, 1, 3)) < 0.1)[None, :] * np.ones((6, 1)) * 0.35)
                    blade(acc, Cp, hwp, np.linspace(-1, 1, 3), np.zeros((6, 3)), colp, np.full((6, 3), 0.4), 2)
        if rng.random() < 0.25:
            for b_ in range(int(rng.integers(2, 6))):
                c = tp + rng.normal(0, 0.025, 3) - UP * 0.01
                e = np.linspace(-1, 1, 8)
                pts = c + np.outer(e * 0.006, [0.1, 0.1, 1.0])
                acc.tube(pts, 0.0055 * np.sqrt(np.clip(1 - e ** 2, 0.03, 1)),
                         lambda P, s: np.tile([0.90, 0.90, 0.84], (len(P), 1)), 0.25, 2, sides=8)
    o = acc.build("scaevola", mats)
    vv = verts_of(o)
    vv[:, 2] = np.maximum(vv[:, 2], 0.004)
    set_verts(o, vv)
    smart_uv(o, 66, 0.002)
    print("scaevola leaves", n_leaf, "tips", len(tips))
    return export_asset("Scaevola_A", "Nature", out_root=out, tex=tex, two_sided=True, foliage=True, collision="none",
                        material="M_Foliage", nanite=True, ao_distance=0.15, uv="keep",
                        notes="Сцевола (пляжная наупака, Scaevola taccada): плотная подушка ~1,3 × 2,4 м, мясистые "
                              "ложковидные светло-зелёные листья розетками на концах веток, белые «полуцветки» и белые "
                              "ягоды. Самый частый куст на гребне тропического пляжа — сажать полосой вдоль линии "
                              "растительности, группами по 3–10. Без коллизии.")


# ================================================================== goat's-foot morning glory


def build_creeper(out, tex):
    reset_scene()
    rng = np.random.default_rng(7504)
    mats = [vcol_material("creeper_stem", micro=0.0002, micro_scale=1200),
            vcol_material("creeper_leaf", micro=0.00005, micro_scale=3000),
            vcol_material("creeper_flower", micro=0.00004, micro_scale=3000)]
    acc = Acc()
    stem_col = lambda P, s: mix((0.45, 0.30, 0.22), (0.40, 0.45, 0.22), 0.5 + 0.5 * value_noise3(P, 6, 3)[:, None])  # noqa: E731
    runners = []
    for k in range(12):
        a = k / 12 * 2 * math.pi + rng.normal(0, 0.25)
        runners.append((np.array([math.cos(a) * 0.05, math.sin(a) * 0.05, 0.0]), a, rng.uniform(1.1, 1.8), 0))
    n_leaf = n_fl = 0
    while runners:
        p0, a, L, depth = runners.pop()
        n = max(8, int(L / 0.02))
        pts = [p0]
        ang = a
        for i in range(n - 1):
            ang += rng.normal(0, 0.16) + 0.03 * math.sin(i * 0.3 + a * 5)
            q = pts[-1] + np.array([math.cos(ang), math.sin(ang), 0.0]) * L / (n - 1)
            pts.append(q)
        pts = np.array(pts)
        pts[:, 2] = 0.004 + 0.006 * np.clip(value_noise3(pts, 3, 17 + k), 0, 1)       # half lying in the sand
        rr = np.linspace(0.0045, 0.0028, n) * (0.8 if depth else 1)
        acc.tube(pts, rr, stem_col, 0.55, 0, sides=7)
        for _b in range(2 if depth == 0 else 0):
            j = int(rng.integers(n // 5, n // 2))
            runners.append((pts[j], ang + rng.choice([-1, 1]) * rng.uniform(0.5, 1.0), L * rng.uniform(0.35, 0.6), 1))
        dist = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        t = rng.uniform(0.04, 0.08)
        while t < dist[-1] - 0.03:
            i = min(int(np.searchsorted(dist, t)), n - 2)
            tg = nrm(pts[i + 1] - pts[i])
            node = pts[i]
            young = t / dist[-1]                                 # leaves get smaller towards the growing tip
            sgn = rng.choice([-1, 1])
            lat = nrm(np.cross(UP, tg)) * sgn
            # petiole rises from the runner, leaf blade held up and tilted
            pd = nrm(UP * 1.0 + lat * 0.7 + tg * 0.3 + rng.normal(0, 0.2, 3))
            pl = rng.uniform(0.05, 0.13) * (1.0 - 0.45 * young)
            pet = path(node, pd, pl, 8, droop=2.5)
            acc.tube(pet, np.linspace(0.0022, 0.0016, 8), lambda P, s: np.tile([0.50, 0.32, 0.22], (len(P), 1)), 0.5, 0, sides=6)
            size = rng.uniform(0.08, 0.125) * (1.0 - 0.45 * young)
            fwd = nrm(nrm(pet[-1] - pet[-2]) * 0.6 + lat * 0.4 + UP * 0.1)
            fwd = nrm(fwd - UP * 0.6)
            # bilobed "goat's foot" blade: polar grid around the blade centre, notch at the tip
            rows, cols = 9, 33
            rad_ = np.linspace(0, 1, rows)[:, None]
            th = np.linspace(-math.pi, math.pi, cols)[None, :]          # 0 = towards the tip
            R = size * 0.5 * (1 - 0.32 * np.exp(-(th / 0.33) ** 2)) * (1 - 0.12 * np.exp(-((np.abs(th) - math.pi) / 0.4) ** 2))
            R = R * (1 + 0.06 * np.cos(th * 2))
            x = size * 0.5 + rad_ * R * np.cos(th)                       # along the midrib, from the petiole
            y = rad_ * R * np.sin(th)
            side = nrm(np.cross(fwd, UP))
            up_ = nrm(np.cross(side, fwd))
            fold = rng.uniform(0.35, 0.9)                                # leaves half fold up along the midrib in sun
            z = np.abs(y) * fold * 0.6 - (x / size) ** 2 * size * 0.12
            P = pet[-1] + fwd * x[..., None] + side * y[..., None] + up_ * z[..., None]
            vein_a = np.abs(np.sin(th * 3.5)) < 0.12
            midrib = np.abs(np.sin(th)) < 0.07
            g = mix((0.20, 0.38, 0.12), (0.26, 0.44, 0.15), rng.random())
            col = np.broadcast_to(np.asarray(g), (rows, cols, 3)).copy()
            col = mix(col, (0.50, 0.60, 0.32), (midrib * 0.6 + vein_a * 0.25) * smooth(0.05, 0.3, rad_))
            col = mix(col, (0.45, 0.42, 0.18), smooth(0.85, 1.0, rad_) * 0.25 * np.ones_like(th))
            if rng.random() < 0.08:
                col = mix(col, (0.72, 0.62, 0.22), 0.7)                                  # an old yellow leaf
            acc.grid(P, col, np.full((rows, cols), 0.28), 1)
            n_leaf += 1
            # funnel flower at some nodes
            if rng.random() < 0.07 and young < 0.85:
                fd = nrm(UP * 1.5 - lat * 0.6 + rng.normal(0, 0.2, 3))
                ped = path(node, fd, 0.05, 6, droop=1.0)
                acc.tube(ped, np.full(6, 0.0018), lambda P_, s_: np.tile([0.40, 0.45, 0.22], (len(P_), 1)), 0.5, 0, sides=6)
                ax_ = nrm(ped[-1] - ped[-2] + UP * 0.6)
                Cf = path(ped[-1], ax_, 0.055, 14)
                sf = np.linspace(0, 1, 14)
                rf = 0.004 + 0.034 * sf ** 2.6

                def pent(an):
                    return 1 + 0.10 * np.cos(an * 5)
                def fcol(P_, s_, rf=rf):  # noqa: E306
                    c = mix((0.40, 0.08, 0.30), (0.78, 0.32, 0.66), smooth(0.35, 0.75, s_))
                    return c
                acc.tube(Cf, rf, fcol, 0.35, 2, sides=30, radial=pent)
                n_fl += 1
            t += rng.uniform(0.06, 0.11)
    o = acc.build("creeper", mats)
    smart_uv(o, 66, 0.002)
    print("creeper leaves", n_leaf, "flowers", n_fl)
    return export_asset("BeachCreeper_A", "Nature", out_root=out, tex=tex, two_sided=True, foliage=True, collision="none",
                        material="M_Foliage", nanite=True, ao_distance=0.05, uv="keep",
                        notes="Пляжный вьюнок «козья нога» (Ipomoea pes-caprae): 9 плетей по песку (~3,5 м пятно), "
                              "двулопастные листья с выемкой на поднятых черешках, розово-лиловые воронки цветов. Сажать "
                              "на верхнем пляже между гребнем и линией прибоя, пятнами; можно поворачивать и "
                              "масштабировать 0,7–1,3. Без коллизии.")


# ================================================================== sprouting coconut


def husk_mesh(acc, c, axis, L, R, rng, mat, sunk=0.0):
    """Weathered three-ridged coconut husk (fibrous, grey-brown) centred at c along axis."""
    rows, cols = 70, 140
    s = np.linspace(0, 1, rows)[:, None]
    an = np.linspace(0, 2 * math.pi, cols, endpoint=False)[None, :]
    prof = np.sin(np.pi * np.clip(s, 0, 1)) ** 0.5 * (1 + 0.16 * (0.5 - s))
    ridge = 1 + 0.15 * np.abs(np.cos(1.5 * an)) ** 2.5 - 0.05
    ax = nrm(axis)
    side = nrm(np.cross(ax, UP + [0.01, 0, 0]))
    up_ = np.cross(side, ax)
    r = R * np.maximum(prof * ridge, 0.03)
    P = (c + ax * ((s - 0.5) * L)[..., None] + side * (r * np.cos(an))[..., None] + up_ * (r * np.sin(an))[..., None])
    Pf = P.reshape(-1, 3)
    # fibres run along the nut: noise stretched along the axis (s), fine across (angle)
    q = np.stack([np.broadcast_to(s * 3.0, (rows, cols)), np.cos(an) * 9 + 0 * s, np.sin(an) * 9 + 0 * s], -1).reshape(-1, 3)
    fib = value_noise3(q, 4.0, 801, octaves=4).reshape(rows, cols)
    coarse = value_noise3(Pf, 25, 803).reshape(rows, cols)
    out_ = (P - c) / (np.linalg.norm(P - c, axis=-1, keepdims=True) + 1e-9)
    P = P + out_ * (fib * 0.0035 + coarse * 0.004)[..., None]
    n1 = value_noise3(Pf, 12, 802).reshape(rows, cols)
    col = mix((0.46, 0.34, 0.22), (0.60, 0.53, 0.44), 0.5 + 0.5 * n1)                 # brown to sun-bleached grey
    col = mix(col, (0.26, 0.18, 0.11), smooth(0.1, 0.7, fib) * 0.65)                    # dark fibre grooves
    col = mix(col, (0.70, 0.64, 0.54), smooth(-0.2, -0.7, fib) * 0.45)                  # bleached fibre tops
    col = mix(col, (0.35, 0.30, 0.22), smooth(0.04, -0.02, P[..., 2] - sunk) * 0.6)    # damp where it touches the sand
    acc.grid(P, col, np.full((rows, cols), 0.92), mat, wrap=True)
    return P


def build_sprout(out, tex):
    reset_scene()
    rng = np.random.default_rng(7505)
    mats = [vcol_material("sprout_husk", micro=0.0008, micro_scale=600),
            vcol_material("sprout_leaf", micro=0.00006, micro_scale=3000)]
    acc = Acc()
    ax = nrm([1.0, 0.15, 0.12])
    L, R = 0.30, 0.11
    c = np.array([0.0, 0.0, R * 0.72])                       # lies on its side, a third sunk in the sand
    husk_mesh(acc, c, ax, L, R, rng, 0, sunk=0.0)
    top = c + ax * L * 0.47 + UP * 0.03
    # roots out of the lower side into the sand
    for k in range(9):
        a = rng.uniform(-1.2, 1.2) + math.pi * 0.5
        d = nrm(np.array([math.cos(a) * 0.4, math.sin(a), -1.2]) + ax * rng.uniform(-0.3, 0.6))
        st = c + ax * rng.uniform(-0.05, 0.1) - UP * R * 0.4 + d * 0.02
        pts = path(st, d, rng.uniform(0.06, 0.16), 10, wob=1.5, rng=rng)
        acc.tube(pts, np.linspace(0.004, 0.002, 10), lambda P, s: mix((0.80, 0.74, 0.62), (0.62, 0.50, 0.36), s), 0.7, 0, sides=6)
    # sheath (spathe-like cone around the shoot base)
    sh = path(top, nrm(UP + ax * 0.2), 0.17, 12)
    acc.tube(sh, np.linspace(0.026, 0.015, 12),
             lambda P, s: mix((0.48, 0.40, 0.24), (0.40, 0.48, 0.22), smooth(0.2, 1.0, s)) *
             (0.9 + 0.1 * value_noise3(P, 60, 4)[:, None]), 0.7, 0, sides=16)
    # plicate bifid seedling leaves
    nleaf = 4
    for j in range(nleaf):
        phi = j * 2.39996 + 0.4
        radial = np.array([math.cos(phi), math.sin(phi), 0.0])
        age = j / (nleaf - 1)                              # 0 = first (oldest, outermost)
        base = sh[-1] - UP * 0.02
        pd = nrm(UP * (2.2 + age) + radial * (0.5 - 0.3 * age))
        pl = 0.09 + 0.06 * (1 - age)
        pet = path(base, pd, pl, 10, droop=0.3)
        acc.tube(pet, np.linspace(0.011, 0.007, 10), lambda P, s: np.tile([0.36, 0.48, 0.20], (len(P), 1)), 0.45, 1, sides=8)
        Lb = (0.55 - 0.12 * age) * rng.uniform(0.9, 1.1)
        rows = 60
        Cb = path(pet[-1], nrm(pet[-1] - pet[-2] + radial * 0.02), Lb, rows, droop=0.95 - 0.5 * age)
        s = np.linspace(0, 1, rows)
        W = 0.11 - 0.02 * age                            # half width of the whole blade
        split = 0.58
        cut = smooth(split, 1.0, s)                       # inner edge of each lobe (0 = joined)
        outer = W * np.sin(np.pi * np.clip(0.08 + s * 0.85, 0, 1)) ** 0.7
        outer = outer * (1 - 0.6 * smooth(0.75, 1.0, s)) + 0.002
        if age > 0.9:
            outer = outer * 0.55                          # newest leaf still half closed
        T_, side, up_ = side_frame(Cb)
        npl = 10                                          # pleats per side
        for sgn in (-1, 1):
            tt = np.linspace(0, 1, 25)[None, :]
            inner = outer[:, None] * 0.9 * cut[:, None]
            span = outer[:, None] - inner
            y = sgn * (inner + span * tt)                                   # across, metres
            u_glob = np.abs(y) / (W + 1e-9)
            tri = np.abs(((u_glob * npl) % 1.0) - 0.5) * 2 - 0.5             # pleats -0.5..0.5
            pleat_amp = 0.010 * (span / W) * (1 - 0.6 * smooth(0.6, 1.0, s))[:, None] * (1 - 0.6 * age)
            z = tri * pleat_amp + (y ** 2) * 2.2 * (0.6 + 0.4 * age)       # pleats + gutter (edges up)
            lob = cut[:, None] * sgn * W * 0.18                              # lobes diverge
            P = Cb[:, None, :] + side[:, None, :] * (y + lob)[..., None] + up_[:, None, :] * z[..., None]
            g = mix((0.26, 0.42, 0.13), (0.34, 0.50, 0.16), age)
            col = np.broadcast_to(np.asarray(g), P.shape).copy()
            col = mix(col, (0.55, 0.66, 0.30), smooth(0.25, 0.5, tri + 0.5) * 0.35)        # pleat ridges catch light
            col = mix(col, (0.62, 0.70, 0.38), smooth(0.04, 0.0, np.abs(y)) * 0.5)          # midrib
            col = mix(col, (0.55, 0.45, 0.20), smooth(0.85, 1.0, s)[:, None] * np.ones_like(tt) * (0.5 - 0.4 * age))
            acc.grid(P, col, np.full(P.shape[:2], 0.32), 1)
    o = acc.build("sprout", mats)
    smart_uv(o, 66, 0.002)
    return export_asset("PalmSprout_A", "Nature", out_root=out, tex=min(tex, 1024), two_sided=True, foliage=True,
                        collision="none", material="M_Foliage", nanite=True, ao_distance=0.06, uv="keep",
                        notes="Проросший кокос: выветренный волокнистый орех на боку, на треть в песке, корни в песок, "
                              "чехол ростка и четыре гофрированных двулопастных листа (~0,8 м). Сажать под пальмами и "
                              "на верхнем пляже по 1–3, рядом с упавшими кокосами. Без коллизии.")


# ================================================================== fallen palm frond


def build_frond(out, tex):
    reset_scene()
    rng = np.random.default_rng(7506)
    mats = [vcol_material("frond_rachis", micro=0.0005, micro_scale=700),
            vcol_material("frond_leaf", micro=0.00008, micro_scale=2500)]
    acc = Acc()
    Ltot = 3.3
    n = 140
    x = np.linspace(-0.30, Ltot, n)
    yb = 0.12 * np.sin(x / Ltot * 2.2) + 0.04 * np.sin(x * 3.1)
    s = np.clip(x / Ltot, 0, 1)
    # rachis rests on the ground: starts inside the boot, thinning towards the tip; slight arch over the leaflets
    rr = np.interp(x / Ltot, [-0.091, -0.07, 0, 0.08, 0.2, 1], [0.004, 0.05, 0.055, 0.045, 0.032, 0.006])
    zb = rr * 0.8 + 0.03 * np.sin(np.pi * np.clip((s - 0.15) / 0.7, 0, 1))
    C = np.stack([x, yb, zb], -1)

    def flat(an):                                          # flattened, D-shaped rachis section
        return 1 - 0.38 * np.clip(np.sin(an), 0, 1) ** 2

    def rcol(P, s_):
        n1 = value_noise3(P, 8, 21)
        c = mix((0.58, 0.50, 0.38), (0.48, 0.40, 0.29), 0.5 + 0.5 * n1)
        c = mix(c, (0.66, 0.63, 0.56), smooth(0.4, 0.9, value_noise3(P, 30, 22)) * 0.4)    # sun-bleached
        return mix(c, (0.33, 0.26, 0.18), smooth(0.03, 0.0, P[:, 2]) * 0.5)
    acc.tube(C, rr, rcol, 0.85, 0, sides=14, radial=flat)
    # boot: the wide clasping base, U-shaped, fibrous edges
    nb = 24
    sb = np.linspace(0, 1, nb)
    bx = -0.42 + 0.48 * sb
    bw = 0.11 * (1 - 0.65 * sb) + 0.02
    U = np.linspace(-1, 1, 15)
    BP = np.zeros((nb, len(U), 3))
    BP[..., 0] = bx[:, None] + 0.02 * np.abs(U)[None, :] * (1 - sb[:, None])
    BP[..., 1] = U[None, :] * bw[:, None] * 1.0
    BP[..., 2] = 0.01 + (U[None, :] ** 2) * bw[:, None] * 0.9
    bcol = mix((0.52, 0.42, 0.30), (0.40, 0.31, 0.21), 0.5 + 0.5 * value_noise3(BP.reshape(-1, 3), 25, 23).reshape(nb, len(U)))
    bcol = mix(bcol, (0.25, 0.18, 0.12), smooth(0.85, 1.0, np.abs(U))[None, :] * 0.6)
    acc.grid(BP, bcol, np.full((nb, len(U)), 0.9), 0)
    # torn fibre strands on the boot edge
    for k in range(40):
        u0 = rng.choice([-1, 1])
        t0 = rng.uniform(0, 1)
        st = np.array([-0.42 + 0.48 * t0, u0 * (0.11 * (1 - 0.65 * t0) + 0.02), 0.01 + 0.1 * (1 - 0.6 * t0)])
        d = nrm([rng.normal(-0.2, 0.3), u0 * 1.0, rng.normal(-0.4, 0.2)])
        pts = path(st, d, rng.uniform(0.03, 0.10), 6, wob=2.0, rng=rng)
        acc.tube(pts, np.full(6, 0.0012), lambda P, s_: np.tile([0.30, 0.22, 0.14], (len(P), 1)), 0.9, 0, sides=4)
    # leaflets
    T, side, up_ = side_frame(C)
    pairs = 104
    n_lf = 0
    for j in range(pairs):
        u = j / (pairs - 1)
        sj = 0.18 + 0.81 * u
        i = int(np.searchsorted(x, sj * Ltot))
        L = (0.35 + 0.65 * math.sin(math.pi * min(1.0, u * 1.08)) ** 0.75) * rng.uniform(0.85, 1.1)
        for sgn in (-1, 1):
            if rng.random() < 0.10:
                continue                                    # missing
            Lj = L * (rng.uniform(0.3, 0.7) if rng.random() < 0.12 else 1.0)   # broken
            ang = math.radians(rng.uniform(50, 80))
            e = nrm(T[i] * math.cos(ang) + side[i] * sgn * math.sin(ang) + rng.normal(0, 0.06, 3))
            segs = 16
            p0 = C[i] + side[i] * sgn * rr[i] * 0.8
            pts = [p0]
            d = e.copy()
            for k in range(segs):
                q = pts[-1] + d * Lj / segs
                q[2] = max(q[2] - 0.035, 0.004 + 0.006 * rng.random())    # falls onto the ground quickly
                pts.append(q)
                d = nrm(d + np.r_[rng.normal(0, 0.08, 2), 0])
            pts = np.array(pts)
            st = np.linspace(0, 1, segs + 1)
            w = (0.017 + 0.010 * math.sin(math.pi * u)) * np.sin(np.pi * np.clip(0.12 + st * 0.95, 0, 1)) ** 0.8 * (1 - 0.8 * st ** 3)
            if Lj < L * 0.7:
                w = w * np.where(st > 0.9, 0.6, 1.0)        # ragged broken end
            curl = rng.uniform(0.12, 0.7)                   # dry leaflets roll into a trough
            cols = 7
            Uc = np.linspace(-1, 1, cols)
            T2, s2, u2 = side_frame(pts)
            th = Uc * curl * math.pi * 0.5
            yy = w[:, None] * np.where(curl > 1e-3, np.sin(th) / (curl * math.pi * 0.5), Uc)
            zz = w[:, None] * np.where(curl > 1e-3, (1 - np.cos(th)) / (curl * math.pi * 0.5), 0)
            flip = 1 if rng.random() < 0.7 else -1          # most leaflets lie upper side up
            P = pts[:, None, :] + s2[:, None, :] * yy[..., None] + u2[:, None, :] * (zz * flip)[..., None]
            dc = mix((0.56, 0.46, 0.32), (0.66, 0.61, 0.52), rng.random())          # brown .. silver-grey
            col = np.broadcast_to(np.asarray(dc), P.shape).copy()
            col = mix(col, (0.40, 0.31, 0.20), smooth(0.05, 0.0, np.abs(Uc))[None, :] * np.ones((segs + 1, 1)) * 0.5)
            col = mix(col, (0.38, 0.29, 0.18), smooth(0.8, 1.0, np.abs(Uc))[None, :] * np.ones((segs + 1, 1)) * 0.4)
            if rng.random() < 0.2:
                col = mix(col, (0.62, 0.55, 0.30), 0.5)                                 # some still yellowish
            col = col * (0.9 + 0.1 * value_noise3(P.reshape(-1, 3), 12, 900 + n_lf).reshape(P.shape[:2]))[..., None]
            acc.grid(P, col, np.full(P.shape[:2], 0.75), 1)
            n_lf += 1
    o = acc.build("frond", mats)
    vv = verts_of(o)
    vv[:, 2] = np.maximum(vv[:, 2], 0.002)
    set_verts(o, vv)
    smart_uv(o, 66, 0.002)
    print("frond leaflets", n_lf)
    return export_asset("PalmFrond_Fallen_A", "Nature", out_root=out, tex=tex, two_sided=True, foliage=False,
                        collision="none", material="M_Foliage", nanite=True, ao_distance=0.08, uv="keep",
                        notes="Упавшая сухая ветвь кокосовой пальмы ~3,3 м: широкое основание-«сапог» с рваными "
                              "волокнами, плоский черешок, скрученные ломаные листочки от бурых до серебристо-серых, лежит "
                              "на земле. Под пальмами по 2–5, поворот по Z любой. Ветер не нужен (WindStrength 0 в MI). "
                              "Без коллизии.")


BUILDERS = {
    "Pandanus_A": build_pandanus,
    "Scaevola_A": build_scaevola,
    "BeachCreeper_A": build_creeper,
    "PalmSprout_A": build_sprout,
    "PalmFrond_Fallen_A": build_frond,
}


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("names", nargs="*")
    p.add_argument("--out", default="SourceArt/Models")
    p.add_argument("--tex", type=int, default=2048)
    a = p.parse_args(argv)
    for nm_ in a.names or list(BUILDERS):
        BUILDERS[nm_](a.out, a.tex)


if __name__ == "__main__":
    main(sys.argv[1:])
