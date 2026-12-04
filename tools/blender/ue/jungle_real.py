"""Salt Horizon — realistic jungle-edge plants for UE5 (T24, replaces the T11 Banana_A).

    python tools/blender/ue/jungle_real.py [--out SourceArt/Models] [--tex 2048] [names...]

Wild banana built from its anatomy:
- pseudostem of overlapping leaf sheaths (spiral sheath edges, blotches, dry fibrous sheaths
  at the foot);
- leaves: petiole, a raised midrib, oblong lamina with a V-fold, fine lateral pleats along the
  veins, and wind tears along the veins that split the blade into drooping strips; browned
  torn edges and margins; the youngest leaf still rolled, the oldest hanging dead;
- a fruit bunch: peduncle arching down, hands of upward-curving angular fingers, and the
  purple male bud.
All parts are numpy meshes joined into one object; colour and roughness live in vertex
attributes and are baked by ue_export.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402

from hero_lib import frames, reset_scene  # noqa: E402
from reef_real import mix, set_colors, set_scalar, smart_uv, smooth, value_noise3, vcol_material  # noqa: E402
from ue_export import export_asset  # noqa: E402

UP = np.array([0.0, 0.0, 1.0])


class Acc:
    """Accumulates vertices, quads, per-vertex colour/roughness and per-face material index."""

    def __init__(self):
        self.v, self.f, self.c, self.r, self.m = [], [], [], [], []
        self.n = 0

    def grid(self, P, C, R, mat, wrap=False, keep=None):
        rows, cols = P.shape[:2]
        idx = np.arange(rows * cols).reshape(rows, cols) + self.n
        if wrap:
            a, b = idx[:-1], np.roll(idx, -1, axis=1)[:-1]
            c, d = np.roll(idx, -1, axis=1)[1:], idx[1:]
        else:
            a, b, c, d = idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]
        q = np.stack([a, b, c, d], -1).reshape(-1, 4)
        if keep is not None:
            q = q[np.asarray(keep).reshape(-1)]
        self.v.append(P.reshape(-1, 3))
        self.c.append(np.asarray(C).reshape(-1, 3))
        self.r.append(np.asarray(R).reshape(-1))
        self.f.append(q)
        self.m.append(np.full(len(q), mat))
        self.n += rows * cols

    def tube(self, pts, radii, colfn, rough, mat, sides=12, radial=None):
        T, N, B = frames(pts)
        ang = np.linspace(0, 2 * math.pi, sides, endpoint=False)
        ca, sa = np.cos(ang), np.sin(ang)
        rr = np.asarray(radii)[:, None] * (radial(ang) if radial is not None else 1.0)
        P = pts[:, None, :] + rr[..., None] * (ca[None, :, None] * N[:, None, :] + sa[None, :, None] * B[:, None, :])
        s = np.linspace(0, 1, len(pts))[:, None].repeat(sides, 1)
        C = colfn(P.reshape(-1, 3), s.ravel())
        self.grid(P, C, np.full(P.shape[:2], rough), mat, wrap=True)
        # cap the far end with a fan collapsed to the tip point
        tip = np.repeat(pts[-1:][None], sides, axis=1) + T[-1] * np.asarray(radii)[-1] * 0.5
        self.grid(np.concatenate([P[-1:], tip], 0), np.asarray(C).reshape(P.shape)[-1:].repeat(2, 0), np.full((2, sides), rough), mat, wrap=True)

    def build(self, name, mats):
        V = np.concatenate(self.v)
        F = np.concatenate(self.f)
        me = bpy.data.meshes.new(name)
        me.from_pydata(V.tolist(), [], F.tolist())
        me.update()
        o = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(o)
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        for m in mats:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", np.concatenate(self.m).astype(np.int32))
        me.polygons.foreach_set("use_smooth", np.ones(len(F), bool))
        set_colors(o, np.concatenate(self.c))
        set_scalar(o, np.concatenate(self.r), "Rough")
        return o


def curve(base, d0, length, droop, n, curl=0.0):
    """Midrib path: starts along d0 and bends down progressively."""
    pts = [np.asarray(base, float)]
    d = np.asarray(d0, float) / np.linalg.norm(d0)
    step = length / (n - 1)
    for i in range(n - 1):
        s = i / (n - 1)
        d = d - UP * droop * step * (0.3 + 1.6 * s) - d * curl * step * s
        d /= np.linalg.norm(d)
        pts.append(pts[-1] + d * step)
    return np.array(pts)


def leaf(acc, rng, base, yaw, pitch, Ll, W, age, mat_leaf, mat_rib, seed):
    """age: 0 fresh, 1 mature, 2 old yellowing, 3 dead hanging."""
    d0 = np.array([math.sin(pitch) * math.cos(yaw), math.sin(pitch) * math.sin(yaw), math.cos(pitch)])
    pet = 0.42 if age < 3 else 0.3
    n = 260
    droop = [0.35, 0.55, 0.8, 2.2][age] * rng.uniform(0.85, 1.2)
    C = curve(base, d0, pet + Ll, droop, n)
    sl = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    T, _, _ = frames(C)
    side = np.cross(T, UP)
    side[np.linalg.norm(side, axis=1) < 1e-4] = [1, 0, 0]
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    nrm = np.cross(side, T)
    i0 = int(np.searchsorted(sl, pet))

    green = {0: (0.30, 0.50, 0.14), 1: (0.19, 0.37, 0.09), 2: (0.45, 0.48, 0.15), 3: (0.36, 0.26, 0.15)}[age]
    rib_c = {0: (0.62, 0.70, 0.36), 1: (0.55, 0.62, 0.30), 2: (0.66, 0.62, 0.30), 3: (0.48, 0.38, 0.22)}[age]

    # petiole + midrib: thick, channelled, pale; protrudes under the blade
    rr = np.interp(sl, [0, pet, pet + Ll], [0.026, 0.016, 0.003])
    acc.tube(C - nrm * rr[:, None] * 0.45, rr, lambda P, s: mix(rib_c, (0.40, 0.42, 0.20), smooth(0.2, 0.0, s) * 0.5),
             0.45, mat_rib, sides=10)

    # lamina: strips between wind tears, per half
    s_lam = (sl[i0:] - pet) / Ll
    Cl, Sl, Nl, Tl = C[i0:], side[i0:], nrm[i0:], T[i0:]
    ntear = {0: 0, 1: rng.integers(5, 11), 2: rng.integers(9, 16), 3: rng.integers(12, 20)}[age]
    for sgn in (-1, 1):
        cuts = np.sort(rng.uniform(0.08, 0.97, ntear)) if ntear else np.array([])
        edges = np.r_[0.0, cuts, 1.0]
        for k in range(len(edges) - 1):
            a, b = edges[k], edges[k + 1]
            gap = 0.0015 / Ll
            ia = int(np.searchsorted(s_lam, a + (gap if k else 0)))
            ib = int(np.searchsorted(s_lam, b - (gap if k < len(edges) - 2 else 0)))
            if ib - ia < 2:
                continue
            rows = np.arange(ia, ib)
            s = s_lam[rows]
            cols = 22
            u = np.linspace(0.025, 1.0, cols)
            w = W * np.sin(np.pi * np.clip(s * 0.98 + 0.02, 0, 1)) ** 0.32 * (1 - s ** 10 * 0.7)
            hw = w[:, None] * u[None, :]
            extra = rng.uniform(0.0, 1.0) * (0.15 + 0.25 * age) if ntear else 0.0
            fold = 0.05 + 0.04 * age
            lift = hw * fold - (u[None, :] ** 2) * w[:, None] * (0.06 + 0.14 * age + extra)
            # lateral veins run out from the midrib, sloping towards the tip
            vein_phase = (s[:, None] * Ll + 0 * hw) / 0.0115
            pleat = np.sin(vein_phase * 2 * np.pi)
            lift = lift + pleat * 0.0018 * smooth(0.0, 0.15, u)[None, :]
            # the strip is sheared so its torn edges follow the sloping lateral veins
            s_eff = np.clip(s[:, None] + hw * 0.28 / Ll, 0, 1)
            fi = np.interp(s_eff, s_lam, np.arange(len(s_lam)))
            i_lo = np.floor(fi).astype(int).clip(0, len(s_lam) - 2)
            ft = (fi - i_lo)[..., None]

            def at(X):
                return X[i_lo] * (1 - ft) + X[i_lo + 1] * ft
            P = at(Cl) + at(Sl) * (sgn * hw)[..., None] + at(Nl) * lift[..., None]
            P += at(Tl) * (u[None, :] ** 2 * extra * 0.05 * sgn)[..., None]
            if age >= 2:                                   # old blades crumple and curl
                cr = value_noise3(P.reshape(-1, 3), 9, seed + 900 + k, 2).reshape(P.shape[:2])
                P += at(Nl) * (cr * 0.014 * (age - 1) * u[None, :])[..., None]
            flat = P.reshape(-1, 3)
            n1 = value_noise3(flat, 6, seed + k, 2).reshape(P.shape[:2])
            n2 = value_noise3(flat, 40, seed + 50 + k, 2).reshape(P.shape[:2])
            col = mix(green, (green[0] * 0.75, green[1] * 0.85, green[2] * 0.7), 0.5 + 0.5 * n1)
            col = mix(col, (0.58, 0.66, 0.26), smooth(0.85, 1.0, 0.5 + 0.5 * pleat) * 0.25)       # light veins
            col = mix(col, rib_c, smooth(0.07, 0.025, u)[None, :] * 0.8)
            # browned margin and browned tear edges
            dist_edge = np.minimum((s[:, None] - a) * Ll, (b - s[:, None]) * Ll)
            tear_edge = smooth(0.012, 0.0, dist_edge) * (ntear > 0)
            margin = smooth(0.96, 1.0, u)[None, :] + tear_edge * smooth(0.3, 0.8, u)[None, :]
            dry = np.clip(margin, 0, 1) * (0.6 + 0.3 * age) + smooth(0.55, 0.8, n2) * 0.25 * age
            col = mix(col, (0.52, 0.40, 0.22), np.clip(dry, 0, 1))
            if age >= 2:
                col = mix(col, (0.62, 0.52, 0.24), smooth(0.4, 1.0, u)[None, :] * 0.4 * (age - 1))
            rough = np.full(P.shape[:2], 0.45 + 0.15 * age) + np.clip(dry, 0, 1) * 0.3
            acc.grid(P, col, rough, mat_leaf)


def rolled_leaf(acc, base, L, mat_leaf):
    """The newest leaf, still rolled into a pale green spike."""
    pts = curve(base, (0.05, 0.02, 1.0), L, 0.02, 60)
    rr = 0.03 * (1 - np.linspace(0, 1, 60) ** 1.5) + 0.002
    acc.tube(pts, rr, lambda P, s: mix((0.44, 0.60, 0.22), (0.58, 0.70, 0.30), s), 0.4, mat_leaf, sides=10,
             radial=lambda a: 1 + 0.08 * np.maximum(0, np.sin(a * 1 + 0.5)) ** 8)


def pseudostem(acc, rng, H, mat):
    rows, cols = 200, 72
    z = np.linspace(0, H, rows)
    a = np.linspace(0, 2 * math.pi, cols, endpoint=False)
    Z, A = np.meshgrid(z, a, indexing="ij")
    r0 = 0.15 * (1 - 0.42 * Z / H) + 0.05 * np.exp(-Z / 0.18)
    # overlapping sheaths: each sheath edge is a step that spirals up the stem
    ph = (A / (2 * math.pi) * 3 + Z * 0.9) % 1.0
    step = 0.010 * ph ** 1.5 - 0.004 * smooth(0.97, 1.0, ph)
    R = r0 + step
    lean = np.stack([0.03 * np.sin(Z * 1.3), 0.02 * np.cos(Z * 0.9)], -1)
    P = np.stack([R * np.cos(A) + lean[..., 0], R * np.sin(A) + lean[..., 1], Z], -1)
    flat = P.reshape(-1, 3)
    n1 = value_noise3(flat, 5, 301, 3).reshape(Z.shape)
    n2 = value_noise3(flat * np.array([1, 1, 0.25]), 18, 302, 2).reshape(Z.shape)
    col = mix((0.36, 0.46, 0.20), (0.28, 0.40, 0.16), 0.5 + 0.5 * n1)
    col = mix(col, (0.30, 0.16, 0.14), smooth(0.35, 0.6, n2) * 0.65)                 # maroon blotches
    col = mix(col, (0.55, 0.60, 0.40), smooth(0.85, 1.0, ph) * 0.4)                  # pale sheath edges
    dryz = smooth(0.9, 0.2, Z) * smooth(-0.2, 0.3, value_noise3(flat, 3, 303).reshape(Z.shape))
    col = mix(col, (0.45, 0.33, 0.20), dryz * 0.9)                                    # dry fibrous sheaths
    fib = value_noise3(flat * np.array([1, 1, 0.08]), 90, 304, 1).reshape(Z.shape)
    P[..., :2] *= (1 + dryz * 0.04 * fib)[..., None]
    rough = 0.55 + 0.35 * dryz
    acc.grid(P, col, rough, mat, wrap=True)


def bunch(acc, rng, top, yaw, mat_fruit, mat_rib):
    d0 = np.array([math.cos(yaw) * 0.8, math.sin(yaw) * 0.8, 0.5])
    ped = curve(top, d0, 1.15, 2.4, 70)
    acc.tube(ped, np.full(len(ped), 0.022), lambda P, s: mix((0.40, 0.48, 0.22), (0.35, 0.30, 0.18), s), 0.5, mat_rib,
             sides=10)
    T, N, B = frames(ped)
    hands = 5
    for h in range(hands):
        i = int(18 + h * 6)
        c = ped[i]
        fingers = 12 - h
        for f in range(fingers):
            ang = (f / fingers - 0.5) * 2.2 + rng.normal(0, 0.05)
            radial = N[i] * math.cos(ang) + B[i] * math.sin(ang)
            fd = radial * 0.65 + UP * 0.75
            fp = curve(c + radial * 0.03, fd, 0.17 - 0.012 * h, -2.0, 14)          # fingers curve upward
            s = np.linspace(0, 1, 14)
            rr = 0.019 * np.sin(np.pi * np.clip(s * 0.9 + 0.08, 0, 1)) ** 0.5 + 0.003
            acc.tube(fp, rr, lambda P, s: mix((0.30, 0.46, 0.14), (0.22, 0.20, 0.12), smooth(0.9, 1.0, s)), 0.35,
                     mat_fruit, sides=10, radial=lambda a: 1 + 0.07 * np.cos(a * 5) ** 2)
    # male bud: tight purple bracts
    i = len(ped) - 1
    bud = ped[-1] + T[-1] * np.linspace(0, 0.24, 24)[:, None]
    s = np.linspace(0, 1, 24)
    rr = 0.07 * np.sin(np.pi * np.clip(s * 0.95 + 0.05, 0, 1)) ** 0.7 * (1 - 0.4 * s) + 0.002
    acc.tube(bud, rr, lambda P, s: mix((0.36, 0.10, 0.14), (0.24, 0.06, 0.10), smooth(0.3, 0.8, s)), 0.3, mat_fruit,
             sides=18, radial=lambda a: 1 + 0.06 * np.abs(np.sin(a * 2.5)))


def build_banana(out, tex):
    reset_scene()
    rng = np.random.default_rng(91)
    mats = [vcol_material("banana_stem", micro=0.0003, micro_scale=600),
            vcol_material("banana_leaf", micro=0.00015, micro_scale=1500),
            vcol_material("banana_rib", micro=0.0002, micro_scale=900),
            vcol_material("banana_fruit", micro=0.0001, micro_scale=1500)]
    acc = Acc()
    H = 2.05
    pseudostem(acc, rng, H, 0)
    top = np.array([0.0, 0.0, H - 0.02])
    n_leaves = 10
    golden = math.radians(137.5)
    for k in range(n_leaves):
        frac = k / (n_leaves - 1)                       # 0 oldest .. 1 youngest
        age = 3 if k < 2 else (2 if k < 4 else (1 if frac < 0.85 else 0))
        yaw = k * golden + rng.normal(0, 0.1)
        pitch = math.radians([150, 135][k] if k < 2 else 82 - 50 * frac + rng.normal(0, 6))
        Ll = rng.uniform(1.6, 2.1) * (0.8 if age == 3 else 1.0)
        W = rng.uniform(0.27, 0.33)
        base = top + np.array([math.cos(yaw), math.sin(yaw), 0]) * 0.05 - UP * (0.12 * (1 - frac))
        leaf(acc, rng, base, yaw, pitch, Ll, W, age, 1, 2, 400 + k * 97)
    rolled_leaf(acc, top, 0.9, 1)
    bunch(acc, rng, top - UP * 0.1, rng.uniform(0, 2 * math.pi), 3, 2)
    o = acc.build("banana", mats)
    smart_uv(o, 60, 0.002)
    return export_asset("Banana_A", "Nature", out_root=out, tex=tex, two_sided=True, foliage=True,
                        collision="bands:banana_stem:2", material="M_Foliage", nanite=True, ao_distance=0.25, uv="keep",
                        notes="Дикий банан ~3 м: ложный стебель из влагалищ листьев с бордовыми пятнами, 10 листьев "
                              "с жилками и рваными ветром полосами, свернутый молодой лист, 2 сухих висячих листа, "
                              "гроздь из 5 кистей и фиолетовый бутон. Коллизия только по стеблю. Двусторонний, "
                              "Two Sided Foliage; ветер — WPO сильнее на листьях.")


# ---------------------------------------------------------------- leaf litter


def build_litter(out, tex):
    """~1 m patch of fallen leaves: broad obovate leaves, round red-veined leaves, dry palm leaflets, twigs."""
    reset_scene()
    rng = np.random.default_rng(93)
    mats = [vcol_material("litter", micro=0.00012, micro_scale=2500)]
    acc = Acc()
    palette = [(0.55, 0.43, 0.30), (0.45, 0.26, 0.16), (0.32, 0.23, 0.16), (0.62, 0.52, 0.32), (0.50, 0.33, 0.20),
               (0.56, 0.54, 0.36), (0.40, 0.36, 0.30)]
    n_leaves = 80
    for i in range(n_leaves):
        kind = rng.choice(["obovate", "round", "palm"], p=[0.5, 0.3, 0.2])
        ra, aa = 0.52 * math.sqrt(rng.random()), rng.uniform(0, 2 * math.pi)
        c = np.array([math.cos(aa), math.sin(aa)]) * ra
        yaw = rng.uniform(0, 2 * math.pi)
        if kind == "obovate":
            L, W = rng.uniform(0.13, 0.26), 0.0
            W = L * rng.uniform(0.28, 0.36)
        elif kind == "round":
            L = rng.uniform(0.09, 0.15)
            W = L * rng.uniform(0.48, 0.56)
        else:
            L = rng.uniform(0.35, 0.65)
            W = rng.uniform(0.012, 0.018)
        rows, cols = (48, 22) if kind != "palm" else (90, 7)
        sv = np.linspace(0, 1, rows)
        uv_ = np.linspace(-1, 1, cols)
        S, U = np.meshgrid(sv, uv_, indexing="ij")
        if kind == "obovate":
            w = W * np.sin(np.pi * np.clip(S, 0, 1) ** 0.75) ** 0.8 * (0.35 + 0.65 * S ** 0.6)
        elif kind == "round":
            w = W * np.sqrt(np.clip(1 - (2 * S - 1) ** 2, 0, 1)) * 1.0
        else:
            w = W * (1 - S ** 6) * np.minimum(1, S * 20)
        x = S * L
        y = U * w
        # dry leaves cup upwards and curl along their length; palm leaflets stay V-folded
        cup = rng.uniform(0.05, 0.35) if kind != "palm" else 0.0
        arch = rng.uniform(-0.03, 0.08) * L
        z = cup * (U ** 2) * w + arch * np.sin(np.pi * S)
        if kind == "palm":
            z += np.abs(U) * W * 0.9
        wav = value_noise3(np.stack([x, y, np.full_like(x, i)], -1).reshape(-1, 3), 25, 900 + i, 2).reshape(S.shape)
        z += wav * 0.004 * (np.abs(U) + 0.2)
        ca, sa = math.cos(yaw), math.sin(yaw)
        X = c[0] + (x - L / 2) * ca - y * sa
        Y = c[1] + (x - L / 2) * sa + y * ca
        Z = z - z.min() + 0.001 + i * 0.00012
        P = np.stack([X, Y, Z], -1)
        base = np.array(palette[rng.integers(len(palette))])
        flat = P.reshape(-1, 3)
        n1 = value_noise3(flat, 30, 1000 + i, 2).reshape(S.shape)
        n2 = value_noise3(flat, 120, 2000 + i, 2).reshape(S.shape)
        col = mix(base, base * 0.7, 0.5 + 0.5 * n1)
        if kind != "palm":
            rib = smooth(0.06, 0.0, np.abs(U)) * (1 - S * 0.5)
            # pinnate secondary veins
            vein = smooth(0.85, 1.0, np.cos((S * L - np.abs(U) * w * 0.9) / 0.012 * np.pi * 2) * 0.5 + 0.5) * (np.abs(U) < 0.92)
            vc = (0.78, 0.62, 0.40) if kind == "obovate" else (0.62, 0.20, 0.12)
            col = mix(col, vc, np.clip(rib * 0.8 + vein * 0.35, 0, 1))
            z_v = rib * 0.0008 + vein * 0.0002
            P[..., 2] += z_v
        else:
            col = mix(col, (0.80, 0.74, 0.58), smooth(0.2, 0.0, np.abs(U)) * 0.4)
        col = mix(col, (0.18, 0.12, 0.08), smooth(0.6, 0.85, n2) * 0.6)                 # decay spots
        col = mix(col, (0.25, 0.17, 0.10), smooth(0.8, 1.0, np.abs(U)) * 0.5)          # darker margins
        # holes eaten out by insects and decay
        hole = value_noise3(flat, 45, 3000 + i, 2).reshape(S.shape)
        q = hole[:-1, :-1]
        keep = q < (0.68 if rng.random() < 0.3 else 2.0)
        acc.grid(P, col, np.full(S.shape, 0.75), 0, keep=keep)
    # twigs
    for k in range(6):
        c = rng.normal(0, 0.25, 2)
        d = rng.normal(0, 1, 2)
        d /= np.linalg.norm(d)
        Lt = rng.uniform(0.15, 0.4)
        sv = np.linspace(-0.5, 0.5, 20)
        pts = np.stack([c[0] + d[0] * sv * Lt, c[1] + d[1] * sv * Lt, 0.012 + rng.normal(0, 0.0015, 20)], 1)
        acc.tube(pts, np.full(20, rng.uniform(0.003, 0.006)), lambda P_, s_: mix((0.35, 0.26, 0.18), (0.26, 0.19, 0.13), s_),
                 0.8, 0, sides=8)
    o = acc.build("litter", mats)
    smart_uv(o, 66, 0.002)
    return export_asset("LeafLitter_A", "Nature", out_root=out, tex=tex, two_sided=True, collision="none",
                        material="M_Prop", nanite=True, ao_distance=0.05, uv="keep",
                        notes="Опавшие листья ~1×1 м: 80 сухих листьев трёх видов (продолговатые, круглые с красными "
                              "жилками, обрывки пальмовых листочков) с изгибом, жилками, дырами и пятнами гнили, "
                              "плюс веточки. Двусторонний, без коллизии, для PCG под пальмами и в джунглях.")


# ---------------------------------------------------------------- fern


def build_fern(out, tex):
    """Ground fern ~0.9 m: arching pinnate fronds with lobed pinnae, fiddleheads, an old brown frond."""
    reset_scene()
    rng = np.random.default_rng(95)
    mats = [vcol_material("fern", micro=0.0001, micro_scale=3000)]
    acc = Acc()
    n_fr = 16
    golden = math.radians(137.5)
    for k in range(n_fr):
        frac = k / (n_fr - 1)
        age = 2 if k < 2 else (0 if frac > 0.85 else 1)
        yaw = k * golden + rng.normal(0, 0.1)
        pitch = math.radians(70 - 45 * frac + rng.normal(0, 5)) if age < 2 else math.radians(78)
        Lf = rng.uniform(0.75, 1.05) * (0.85 if age == 2 else 1.0)
        d0 = np.array([math.sin(pitch) * math.cos(yaw), math.sin(pitch) * math.sin(yaw), math.cos(pitch)])
        C = curve(np.array([math.cos(yaw), math.sin(yaw), 0.0]) * 0.03 + UP * 0.02, d0, Lf, [1.1, 1.4, 1.8][age], 120)
        T, _, _ = frames(C)
        side = np.cross(T, UP)
        side[np.linalg.norm(side, axis=1) < 1e-4] = [1, 0, 0]
        side /= np.linalg.norm(side, axis=1, keepdims=True)
        nrm = np.cross(side, T)
        green = [(0.34, 0.50, 0.18), (0.23, 0.40, 0.13), (0.44, 0.32, 0.17)][age]
        acc.tube(C, np.linspace(0.0045, 0.0012, len(C)), lambda P_, s_: mix((0.30, 0.24, 0.14), (0.26, 0.40, 0.14), smooth(0.0, 0.3, s_)),
                 0.5, 0, sides=6)
        sl = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
        n_p = 48
        for j in range(n_p):
            t = 0.18 + 0.8 * j / (n_p - 1)
            for sgn in (-1, 1):
                tt = t + (0.012 if sgn > 0 else 0.0)                    # sub-opposite pinnae
                i = min(int(np.searchsorted(sl, tt * Lf)), len(C) - 1)
                Lp = 0.10 * math.sin(math.pi * min(1.0, tt * 1.05)) ** 0.7 * rng.uniform(0.9, 1.08) + 0.01
                Wp = 0.012 * (Lp / 0.10) ** 0.5 + 0.002
                rows, cols = 30, 5
                sv = np.linspace(0, 1, rows)
                uv_ = np.linspace(-1, 1, cols)
                S, U = np.meshgrid(sv, uv_, indexing="ij")
                lobes = 0.35 + 0.65 * np.abs(np.sin(S * Lp / 0.0075 * np.pi)) ** 0.6   # deep lobes = pinnules
                w = Wp * np.sin(np.pi * np.clip(S * 0.95 + 0.05, 0, 1)) ** 0.5 * (1 - S ** 4) * lobes
                ang = math.radians(68 - 18 * tt)
                e = T[i] * math.cos(ang) + side[i] * sgn * math.sin(ang)
                e -= UP * (0.25 + 0.3 * age) * 0.4
                e /= np.linalg.norm(e)
                across = np.cross(e, nrm[i])
                across /= np.linalg.norm(across) + 1e-9
                up_l = np.cross(across, e)
                droop = (S ** 2) * Lp * (0.25 + 0.25 * age)
                P = (C[i] + e * (S * Lp)[..., None] + across * (U * w)[..., None]
                     + up_l * ((U ** 2) * w * 0.25 - droop)[..., None] - UP * (droop * 0.3)[..., None])
                flat = P.reshape(-1, 3)
                n1 = value_noise3(flat, 20, 500 + k, 2).reshape(S.shape)
                col = mix(green, (green[0] * 1.25, green[1] * 1.15, green[2] * 1.1), 0.5 + 0.5 * n1)
                col = mix(col, (0.45, 0.55, 0.22), smooth(0.25, 0.0, np.abs(U)) * 0.35)    # pale midvein
                col = mix(col, (0.45, 0.33, 0.18), smooth(0.75, 1.0, S) * (0.25 + 0.4 * (age == 2)))
                acc.grid(P, col, np.full(S.shape, 0.5), 0)
    # fiddleheads: young fronds still coiled
    for k in range(3):
        yaw = rng.uniform(0, 2 * math.pi)
        base = np.array([math.cos(yaw), math.sin(yaw), 0]) * 0.02
        stem = curve(base, (math.cos(yaw) * 0.2, math.sin(yaw) * 0.2, 1.0), 0.25 + 0.08 * k, 0.0, 30)
        tp = np.linspace(0, 3.6 * math.pi, 60)
        rr = 0.035 * np.exp(-tp * 0.18)
        d = np.array([math.cos(yaw), math.sin(yaw), 0])
        coil = stem[-1] + d[None, :] * (rr * np.sin(tp))[:, None] + UP * (rr * (np.cos(tp) - 1) + 0.035)[:, None]
        pts = np.concatenate([stem, coil[1:]], 0)
        rad = np.r_[np.linspace(0.005, 0.006, len(stem)), np.linspace(0.007, 0.003, len(coil) - 1)]
        acc.tube(pts, rad, lambda P_, s_: mix((0.40, 0.50, 0.20), (0.50, 0.42, 0.24), smooth(0.6, 1.0, s_)), 0.55, 0,
                 sides=8, radial=lambda a: 1 + 0.25 * np.abs(np.sin(a * 6)))           # hairy scales
    o = acc.build("fern", mats)
    from reef_real import set_verts as _sv, verts_of as _vo
    vv = _vo(o)
    vv[:, 2] = np.maximum(vv[:, 2], 0.004 + 0.002 * np.sin(vv[:, 0] * 40))          # fronds rest on the ground
    _sv(o, vv)
    smart_uv(o, 66, 0.002)
    return export_asset("Fern_A", "Nature", out_root=out, tex=tex, two_sided=True, foliage=True, collision="none",
                        material="M_Foliage", nanite=True, ao_distance=0.1, uv="keep",
                        notes="Наземный папоротник ~0,9 м: 16 дугообразных вай с лопастными перышками, 3 улитки "
                              "молодых листьев, старые бурые вайи. Двусторонний, без коллизии, ветер — WPO по длине вай.")


# ---------------------------------------------------------------- coastal shrub


def build_bush(out, tex):
    """Coastal shrub ~1.4 m: grey zig-zag branches, round leathery red-veined leaves, berry racemes."""
    from reef_real import grow
    reset_scene()
    rng = np.random.default_rng(97)
    mats = [vcol_material("bush_wood", micro=0.0003, micro_scale=800),
            vcol_material("bush_leaf", micro=0.0001, micro_scale=2500)]
    acc = Acc()
    roots = []
    for k in range(8):
        a = k / 8 * 2 * math.pi + rng.normal(0, 0.3)
        roots.append(((math.cos(a) * 0.04, math.sin(a) * 0.04, 0.0), (math.cos(a) * 0.5, math.sin(a) * 0.5, 0.9),
                      rng.uniform(0.9, 1.4)))

    def rad(depth, s):
        return (0.030 if depth == 0 else 0.016 / depth) * (1 - 0.7 * s) + 0.003

    branches, tips = grow(98, roots, step=0.05, max_len=1.4, branch_p=0.22, branch_ang=42, up_bias=0.05,
                          out_bias=0.08, wobble=0.22, radius_fn=rad, min_z=0.0, max_tips=160)
    for pts, rr in branches:
        acc.tube(pts, rr, lambda P_, s_: mix((0.50, 0.48, 0.44), (0.36, 0.30, 0.24), smooth(0.4, 1.0, s_)) *
                 (0.85 + 0.15 * value_noise3(P_, 30, 99)[:, None]), 0.8, 0, sides=8)
    # leaves on the outer half of every branch
    n_leaf = 0
    for b, (pts, rr) in enumerate(branches):
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        sl = np.r_[0, np.cumsum(seg)]
        Lb = sl[-1]
        for t in np.arange(Lb * 0.35, Lb, 0.045):
            i = min(int(np.searchsorted(sl, t)), len(pts) - 2)
            tg = pts[i + 1] - pts[i]
            tg /= np.linalg.norm(tg)
            ang = n_leaf * 2.4
            perp = np.cross(tg, rng.normal(0, 1, 3))
            perp /= np.linalg.norm(perp)
            out_ = perp * 0.7 + tg * 0.4 + UP * 0.3
            out_ /= np.linalg.norm(out_)
            base = pts[i] + out_ * 0.025                                  # short petiole
            size = rng.uniform(0.07, 0.11) * (0.8 + 0.4 * (t / Lb))
            age = rng.choice([0, 1, 2], p=[0.15, 0.75, 0.10])
            rows, cols = 24, 19
            S, U = np.meshgrid(np.linspace(0, 1, rows), np.linspace(-1, 1, cols), indexing="ij")
            w = size * (np.sqrt(np.clip(1 - (2 * S - 1) ** 2, 0, 1)) * 0.92 + 0.12 * np.exp(-S / 0.08))
            fwd = out_ - UP * 0.3
            fwd /= np.linalg.norm(fwd)
            nr = UP - fwd * np.dot(UP, fwd) + rng.normal(0, 0.25, 3)
            nr -= fwd * np.dot(nr, fwd)
            nr /= np.linalg.norm(nr)
            side = np.cross(nr, fwd)
            x = S * size * 1.9
            y = U * w
            z = (U ** 2) * w * 0.18 - (S ** 2) * size * 0.25
            z += value_noise3(np.stack([x, y, np.full_like(x, n_leaf)], -1).reshape(-1, 3), 40, 600 + n_leaf, 1).reshape(S.shape) * 0.003 * np.abs(U)
            P = base + fwd * x[..., None] + side * y[..., None] + nr * z[..., None]
            th = np.arctan2(y, x - size * 0.95)
            vein = smooth(0.93, 1.0, np.abs(np.cos(th * 4.5))) * smooth(0.2, 0.6, np.hypot(x - size * 0.95, y) / size)
            rib = smooth(0.035, 0.0, np.abs(U))
            g = [(0.34, 0.54, 0.18), (0.21, 0.37, 0.12), (0.55, 0.26, 0.13)][age]
            col = mix(g, (g[0] * 0.8, g[1] * 0.85, g[2] * 0.8), 0.5 + 0.5 * value_noise3(P.reshape(-1, 3), 25, 700 + n_leaf).reshape(S.shape))
            col = mix(col, (0.58, 0.28, 0.20), np.clip(rib * 0.8 + vein * 0.3, 0, 1) * 0.7)
            col = mix(col, (0.45, 0.35, 0.18), smooth(0.9, 1.0, np.abs(U)) * 0.3)
            acc.grid(P, col, np.full(S.shape, 0.28 if age < 2 else 0.45), 1)
            n_leaf += 1
    # berry racemes hanging from a few tips
    for k, (tp, d) in enumerate(tips[:: max(1, len(tips) // 7)]):
        ax = curve(tp, d * 0.3 - UP, 0.14, 0.0, 24)
        acc.tube(ax, np.full(24, 0.0018), lambda P_, s_: np.tile([0.30, 0.36, 0.16], (len(P_), 1)), 0.6, 0, sides=5)
        for j in range(3, 24, 2):
            c = ax[j] + rng.normal(0, 0.004, 3)
            e = np.linspace(-1, 1, 7)
            pts = c + np.outer(e * 0.006, [0.2, 0.1, 1.0])
            r_ = 0.006 * np.sqrt(np.clip(1 - e ** 2, 0.02, 1))
            ripe = j / 24
            acc.tube(pts, r_, lambda P_, s_, ripe=ripe: np.tile(mix((0.45, 0.55, 0.20), (0.35, 0.10, 0.25), ripe), (len(P_), 1)),
                     0.25, 1, sides=8)
    o = acc.build("bush", mats)
    smart_uv(o, 66, 0.002)
    return export_asset("BushBeach_A", "Nature", out_root=out, tex=tex, two_sided=True, foliage=True, collision="none",
                        material="M_Foliage", nanite=True, ao_distance=0.12, uv="keep",
                        notes="Приморский куст ~1,4 м (вымышленный вид): серые извилистые ветви, круглые кожистые листья "
                              "с красными жилками, часть листьев краснеет, кисти ягод от зелёных до лиловых. Без "
                              "коллизии: сквозь него проходят. Двусторонний.")


# ---------------------------------------------------------------- beach grass


def build_grass(out, tex):
    """Tuft of tough coastal grass ~0.6 m: folded tapering blades, dry tips and dead blades, seed spikes."""
    reset_scene()
    rng = np.random.default_rng(99)
    mats = [vcol_material("grass", micro=0.00008, micro_scale=3000)]
    acc = Acc()
    for k in range(110):
        a = rng.uniform(0, 2 * math.pi)
        r0 = 0.045 * math.sqrt(rng.random())
        base = np.array([math.cos(a) * r0, math.sin(a) * r0, 0.0])
        dead = rng.random() < 0.18
        tilt = rng.uniform(0.1, 0.55) + (0.4 if dead else 0)
        d0 = np.array([math.cos(a) * tilt, math.sin(a) * tilt, 1.0])
        L = rng.uniform(0.3, 0.65) * (0.7 if dead else 1)
        C = curve(base, d0, L, rng.uniform(0.6, 2.2) * (1.8 if dead else 1), 28)
        T, _, _ = frames(C)
        side = np.cross(T, UP)
        side[np.linalg.norm(side, axis=1) < 1e-4] = [1, 0, 0]
        side /= np.linalg.norm(side, axis=1, keepdims=True)
        # slight twist along the blade
        tw = np.linspace(0, rng.normal(0, 0.8), len(C))[:, None]
        nrm = np.cross(side, T)
        side, nrm = side * np.cos(tw) + nrm * np.sin(tw), nrm * np.cos(tw) - side * np.sin(tw)
        s = np.linspace(0, 1, len(C))
        w = rng.uniform(0.0035, 0.006) * (1 - s ** 1.6) + 0.0002
        U = np.array([-1.0, -0.5, 0.0, 0.5, 1.0])
        fold = rng.uniform(0.35, 0.7)
        P = C[:, None, :] + side[:, None, :] * (w[:, None] * U[None, :])[..., None] + nrm[:, None, :] * (np.abs(U)[None, :] * w[:, None] * fold)[..., None]
        green = mix((0.42, 0.52, 0.24), (0.32, 0.44, 0.18), rng.random())
        dry_c = (0.70, 0.62, 0.42)
        col = np.broadcast_to(np.asarray(green), P.shape).copy()
        tipdry = smooth(rng.uniform(0.55, 0.85), 1.0, s)[:, None] * np.ones((1, 5))
        col = mix(col, dry_c, 1.0 if dead else tipdry)
        col = mix(col, (0.30, 0.24, 0.16), smooth(0.08, 0.0, s)[:, None] * np.ones((1, 5)) * 0.6)   # dark base
        col = mix(col, (0.58, 0.66, 0.38), (np.abs(U) < 0.1)[None, :] * 0.25)                      # midrib
        acc.grid(P, col, np.full(P.shape[:2], 0.55), 0)
    # flowering culms with spikelets
    for k in range(6):
        a = rng.uniform(0, 2 * math.pi)
        base = np.array([math.cos(a), math.sin(a), 0]) * 0.02
        C = curve(base, (math.cos(a) * 0.2, math.sin(a) * 0.2, 1.0), rng.uniform(0.6, 0.8), 0.4, 30)
        acc.tube(C, np.full(len(C), 0.0012), lambda P_, s_: mix((0.45, 0.50, 0.28), (0.66, 0.58, 0.40), s_), 0.6, 0, sides=5)
        T, N, B = frames(C)
        for j in range(18, 30):
            for side_ in (-1, 1):
                d = T[j] * 0.8 + (N[j] * side_) * 0.6
                sp = C[j] + np.outer(np.linspace(0, 0.014, 6), d / np.linalg.norm(d))
                rr = 0.0022 * np.sin(np.pi * np.linspace(0.05, 0.95, 6))
                acc.tube(sp, rr, lambda P_, s_: np.tile([0.62, 0.55, 0.38], (len(P_), 1)), 0.6, 0, sides=5)
    o = acc.build("grass", mats)
    from reef_real import set_verts as _sv, verts_of as _vo
    vv = _vo(o)
    vv[:, 2] = np.maximum(vv[:, 2], 0.002)                       # drooping dead blades lie on the sand
    _sv(o, vv)
    smart_uv(o, 66, 0.002)
    return export_asset("GrassBeach_A", "Nature", out_root=out, tex=tex, two_sided=True, foliage=True, collision="none",
                        material="M_Foliage", nanite=True, ao_distance=0.05, uv="keep",
                        notes="Пучок жёсткой приморской травы ~0,6 м: 110 сложенных вдоль, сужающихся травинок с сухими "
                              "кончиками, сухие травинки, 6 колосков. Двусторонний, ветер по высоте. Для PCG по краю пляжа.")


BUILDERS = {
    "Banana_A": build_banana,
    "LeafLitter_A": build_litter,
    "Fern_A": build_fern,
    "BushBeach_A": build_bush,
    "GrassBeach_A": build_grass,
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
