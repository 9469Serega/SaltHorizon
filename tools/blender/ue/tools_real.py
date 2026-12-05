"""Salt Horizon — realistic hand tools for UE5 (T24, replaces the T11 Knife_Stone_A and Spear_A).

    python tools/blender/ue/tools_real.py [--out SourceArt/Models] [--tex 2048] [names...]

- obsidian blade knapped by pressure flaking: a lens cross-section eaten by overlapping
  concave flake scars from both edges (alternating faces), conchoidal ripples inside every
  scar, a wavy serrated edge and a narrow tang; glassy black with smoky translucent edges;
- handle from a branch: bark with fissures and stripped patches, a sawn butt with growth
  rings, a split holding the tang;
- lashing of real two-ply cord wound as a helix, sealed with a blob of tree resin.
Origin at the butt, the tool points along +X; sockets as before (Grip, Tip).
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from hero_lib import reset_scene  # noqa: E402
from jungle_real import Acc  # noqa: E402
from reef_real import mix, smart_uv, smooth, value_noise3, vcol_material  # noqa: E402
from ue_export import export_asset  # noqa: E402


def blade(acc, x0, Lb, W, T, seed, mat, tang=0.03):
    """Knapped obsidian blade along +X from x0 (the tang starts at x0)."""
    rng = np.random.default_rng(seed)
    rows, cols = 240, 41
    s = np.linspace(0, 1, rows)
    u = np.linspace(-1, 1, cols)
    S, U = np.meshgrid(s, u, indexing="ij")
    X = x0 + S * Lb
    tl = tang / Lb
    # laurel-leaf outline with a narrow tang, slightly asymmetric
    body = np.sin(np.pi * np.clip((S - tl) / (1 - tl), 0, 1) ** 0.75) ** 0.7
    hw = W * np.where(S < tl, 0.45 + 0.1 * S / tl, np.maximum(body, 0.5 * smooth(tl + 0.08, tl, S)))
    hw *= 1 + 0.06 * np.sign(U) * np.sin(S * 7 + seed)
    # flake scars along both edges, alternating faces; each a concave bowl elongated across the blade
    scars = []
    for side in (-1, 1):
        x = 0.006
        while x < Lb - 0.004:
            face = 1 if (len(scars) + (side > 0)) % 2 else -1
            scars.append((x, side, face, rng.uniform(0.0045, 0.008), rng.uniform(0.35, 0.8)))
            x += rng.uniform(0.004, 0.0075)
    thick = T * (1 - np.abs(U) ** 1.8) ** 0.6 * np.clip(hw / W, 0.3, 1) ** 0.5
    top = thick.copy()
    bot = -thick.copy()
    ripple_t = np.zeros_like(S)
    ripple_b = np.zeros_like(S)
    Y = U * hw
    scar_id_t = np.full(S.shape, -1)
    for k, (sx, side, face, R, depth_frac) in enumerate(scars):
        ex = x0 + sx
        hwx = np.interp(sx / Lb, s, hw[:, 0 if side < 0 else -1]) * abs(1)
        ey = side * hwx
        dx = (X - ex) / R
        dy = (Y - ey) / (R * 2.2)
        d = np.sqrt(dx * dx + dy * dy)
        bowl = np.clip(1 - d * d, 0, 1) * T * 0.55 * depth_frac
        rip = 0.00004 * np.sin(d * 28) * (d < 1)
        if face > 0:
            new = thick - bowl + rip
            upd = new < top
            top = np.where(upd, new, top)
            scar_id_t = np.where(upd, k, scar_id_t)
        else:
            new = -thick + bowl + rip
            bot = np.maximum(bot, new)
    mid = 0.5 * (top + bot)
    top = np.maximum(top, mid + 0.0003)
    bot = np.minimum(bot, mid - 0.0003)
    # edge: thin, slightly serrated where scars meet
    edge = smooth(0.9, 1.0, np.abs(U))
    top = top * (1 - edge) + 0.0002 * edge
    bot = bot * (1 - edge) - 0.0002 * edge
    serr = 1 - 0.05 * (0.5 + 0.5 * np.cos(X * 2 * np.pi / 0.0055 + np.sign(U)))
    Yp = Y * np.where(np.abs(U) > 0.97, serr, 1.0)
    for Zs, flip in ((top, False), (bot, True)):
        P = np.stack([X, Yp, np.maximum(Zs, -T) if not flip else np.minimum(Zs, T)], -1)
        if flip:
            P = P[:, ::-1]
        th = np.abs(top - bot)[:, ::-1] if flip else np.abs(top - bot)
        flat = P.reshape(-1, 3)
        n1 = value_noise3(flat, 300, seed + 1, 2).reshape(S.shape)
        smoky = smooth(0.0035, 0.0006, th)
        col = mix((0.035, 0.035, 0.04), (0.07, 0.065, 0.07), 0.5 + 0.5 * n1)
        col = mix(col, (0.24, 0.21, 0.19), smoky * 0.85)
        acc.grid(P, col, np.full(S.shape, 0.06) + 0.05 * smooth(0.3, 0.9, n1), mat)


def stick(acc, L, R0, R1, seed, mat, bark=True, wobble=0.004, sides=40, rows=None):
    """Branch along +X from the origin. Returns the centreline and radii."""
    rng = np.random.default_rng(seed)
    rows = rows or max(40, int(L / 0.002))
    t = np.linspace(0, 1, rows)
    C = np.stack([t * L, wobble * np.sin(t * 2.2 + seed), wobble * 0.7 * np.sin(t * 3.1 + 1 + seed)], 1)
    rad = R0 + (R1 - R0) * t
    a = np.linspace(0, 2 * math.pi, sides, endpoint=False)
    A, Tt = np.meshgrid(a, t, indexing="xy")
    q = np.stack([Tt * L, np.cos(A), np.sin(A)], -1).reshape(-1, 3)
    fis = (1 - np.abs(value_noise3(q * np.array([5, 9, 9]), 1.0, seed + 2, 2))).reshape(A.shape) ** 5
    knot = np.zeros(A.shape)
    for k in range(int(L / 0.25) + 2):
        kx, ka = rng.uniform(0.05, 0.95), rng.uniform(0, 2 * math.pi)
        d = np.hypot((Tt - kx) * L / 0.012, np.angle(np.exp(1j * (A - ka))) / 0.6)
        knot = np.maximum(knot, np.clip(1 - d, 0, 1))
    stripped = smooth(0.3, 0.55, value_noise3(q * np.array([3, 1.5, 1.5]), 1.0, seed + 3, 2).reshape(A.shape)) if bark else np.ones(A.shape)
    r = rad[:, None] * (1 + 0.04 * value_noise3(q * np.array([4, 1.2, 1.2]), 1.0, seed + 8, 2).reshape(A.shape) + (1 - stripped) * (0.06 - 0.16 * fis) + knot * 0.12 + 0.01 * value_noise3(q * np.array([40, 8, 8]), 1.0, seed + 4, 1).reshape(A.shape))
    P = np.stack([C[:, 0][:, None].repeat(sides, 1), C[:, 1][:, None] + r * np.cos(A), C[:, 2][:, None] + r * np.sin(A)], -1)
    n1 = value_noise3(P.reshape(-1, 3), 60, seed + 5, 2).reshape(A.shape)
    barkc = mix((0.36, 0.31, 0.25), (0.25, 0.20, 0.15), 0.5 + 0.5 * n1)
    barkc = mix(barkc, (0.12, 0.09, 0.07), fis * 0.7)
    barkc = mix(barkc, (0.42, 0.40, 0.33), smooth(0.6, 0.9, value_noise3(P.reshape(-1, 3), 25, seed + 6).reshape(A.shape)) * 0.4)
    grain = value_noise3(q * np.array([6, 30, 30]), 1.0, seed + 7, 2).reshape(A.shape)
    wood = mix((0.66, 0.52, 0.34), (0.55, 0.40, 0.25), 0.5 + 0.5 * grain)
    wood = mix(wood, (0.42, 0.30, 0.18), smooth(0.6, 1.0, grain) * 0.5)
    col = mix(barkc, wood, stripped)
    col = mix(col, (0.30, 0.20, 0.12), knot * 0.8)
    rough = 0.9 - 0.15 * stripped
    acc.grid(P, col, rough, mat, wrap=True)
    # sawn butt with growth rings
    ring_r = np.linspace(0, 1, 12)
    Pb = np.stack([np.zeros((12, sides)) - 0.0004 * (1 - ring_r[:, None] ** 2),
                   C[0, 1] + ring_r[:, None] * r[0][None, :] * np.cos(A[0])[None, :],
                   C[0, 2] + ring_r[:, None] * r[0][None, :] * np.sin(A[0])[None, :]], -1)
    rings = 0.5 + 0.5 * np.sin(ring_r * 40)[:, None] * np.ones((1, sides))
    colb = mix((0.62, 0.48, 0.30), (0.45, 0.32, 0.18), rings * 0.6)
    colb = mix(colb, (0.20, 0.14, 0.10), smooth(0.9, 1.0, ring_r)[:, None] * np.ones((1, sides)))
    acc.grid(Pb[::-1], colb[::-1], np.full((12, sides), 0.8), mat, wrap=True)
    # far end: closed, slightly domed
    Pe = np.stack([np.full((12, sides), C[-1, 0]) + 0.002 * (1 - ring_r[:, None] ** 2),
                   C[-1, 1] + ring_r[:, None] * r[-1][None, :] * np.cos(A[0])[None, :],
                   C[-1, 2] + ring_r[:, None] * r[-1][None, :] * np.sin(A[0])[None, :]], -1)
    acc.grid(Pe, colb, np.full((12, sides), 0.8), mat, wrap=True)
    return C, rad


def lashing(acc, x0, x1, R, turns, seed, mat, ply_r=0.0009):
    """Two-ply cord wound as a helix between x0 and x1 around radius R."""
    n = int(turns * 64)
    t = np.linspace(0, 1, n)
    ang = t * turns * 2 * math.pi
    rr = R + ply_r * 1.6 + 0.0003 * np.sin(ang * 0.5)
    centre = np.stack([x0 + (x1 - x0) * t, rr * np.cos(ang), rr * np.sin(ang)], 1)
    tan = np.gradient(centre, axis=0)
    tan /= np.linalg.norm(tan, axis=1, keepdims=True)
    radial = np.stack([np.zeros(n), np.cos(ang), np.sin(ang)], 1)
    bin_ = np.cross(tan, radial)
    twist = t * turns * 2 * math.pi * 2 * math.pi * R / (ply_r * 9)
    for p in range(2):
        ph = twist + p * math.pi
        off = (radial * np.cos(ph)[:, None] + bin_ * np.sin(ph)[:, None]) * ply_r * 0.85
        pts = centre + off
        acc.tube(pts, np.full(n, ply_r), lambda P_, s_: mix((0.62, 0.52, 0.34), (0.48, 0.38, 0.24),
                 0.5 + 0.5 * value_noise3(P_, 900, seed + p)[:, None]), 0.9, mat, sides=6)


def resin(acc, x, R, L, seed, mat):
    rows, sides = 30, 40
    t = np.linspace(-1, 1, rows)
    a = np.linspace(0, 2 * math.pi, sides, endpoint=False)
    T, A = np.meshgrid(t, a, indexing="ij")
    q = np.stack([T, np.cos(A), np.sin(A)], -1).reshape(-1, 3)
    bump = value_noise3(q, 2.5, seed, 2).reshape(T.shape)
    r = R * (1 + 0.18 * np.sqrt(np.clip(1 - T ** 2, 0, 1)) * (0.7 + 0.3 * bump))
    P = np.stack([x + T * L / 2, r * np.cos(A), r * np.sin(A)], -1)
    col = mix((0.18, 0.09, 0.03), (0.30, 0.16, 0.05), 0.5 + 0.5 * bump)
    acc.grid(P, col, np.full(T.shape, 0.18), mat, wrap=True)


def build_knife(out, tex):
    reset_scene()
    mats = [vcol_material("knife_wood", micro=0.00015, micro_scale=3000),
            vcol_material("knife_obsidian", micro=0.00002, micro_scale=8000),
            vcol_material("knife_cord", micro=0.0001, micro_scale=6000)]
    acc = Acc()
    Lh = 0.135
    C, rad = stick(acc, Lh, 0.0145, 0.0128, 11, 0, wobble=0.002)
    blade(acc, Lh - 0.03, 0.14, 0.0175, 0.0048, 12, 1)
    resin(acc, Lh - 0.004, rad[-1] * 1.02, 0.012, 13, 0)
    lashing(acc, Lh - 0.034, Lh - 0.006, rad[-1] * 1.01, 9, 14, 2)
    o = acc.build("knife", mats)
    smart_uv(o, 66, 0.002)
    return export_asset("Knife_Stone_A", "Items", out_root=out, tex=tex, collision="hull", origin="none",
                        material="M_Prop", nanite=True, ao_distance=0.01, uv="keep", sockets={"Grip": [0.06, 0, 0]},
                        notes="Нож с обсидиановым лезвием ~24 см: отжимная ретушь (вогнутые сколы с волнами), "
                              "зубчатая кромка, дымчатые края; рукоять из ветки с корой и ободранными местами, "
                              "спил с кольцами, обмотка двухпрядной верёвкой и смола. Начало у торца рукояти, "
                              "лезвие вдоль +X. Сокет Grip в 6 см от торца.")


def build_spear(out, tex):
    reset_scene()
    mats = [vcol_material("spear_wood", micro=0.00015, micro_scale=3000),
            vcol_material("spear_obsidian", micro=0.00002, micro_scale=8000),
            vcol_material("spear_cord", micro=0.0001, micro_scale=6000)]
    acc = Acc()
    L = 1.95
    C, rad = stick(acc, L, 0.0165, 0.0125, 21, 0, wobble=0.012, sides=36, rows=700)
    blade(acc, L - 0.04, 0.17, 0.020, 0.0056, 22, 1, tang=0.04)
    resin(acc, L - 0.005, rad[-1] * 1.02, 0.014, 23, 0)
    lashing(acc, L - 0.045, L - 0.008, rad[-1] * 1.01, 11, 24, 2)
    i = int(0.42 * len(C))
    lashing(acc, 0.78, 0.87, rad[i] * 1.0, 18, 25, 2)
    o = acc.build("spear", mats)
    smart_uv(o, 66, 0.002)
    return export_asset("Spear_A", "Items", out_root=out, tex=tex, collision="hull", origin="none",
                        material="M_Prop", nanite=True, ao_distance=0.02, uv="keep",
                        sockets={"Grip": [0.82, 0, 0], "Tip": [2.08, 0, 0]},
                        notes="Копьё ~2,1 м: древко из молодого ствола с корой и сучками, обсидиановый наконечник "
                              "с отжимной ретушью, обмотка двухпрядной верёвкой со смолой у наконечника и под хват. "
                              "Начало у заднего торца, остриё вдоль +X. Сокеты Grip и Tip.")


BUILDERS = {"Knife_Stone_A": build_knife, "Spear_A": build_spear}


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
