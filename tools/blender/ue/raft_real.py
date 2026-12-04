"""Salt Horizon — realistic raft pieces for UE5 (T20).

    python tools/blender/ue/raft_real.py [--out SourceArt/Models] [--tex 2048] [names...]

Pivot convention of ASHRaft (Docs/CPP_CORE.md, SHRaft.cpp PieceTransform):
- Floor pieces: origin at the cell centre, deck top at Z=0, 200x200 cm (foundation hangs to -45 cm).
- Edge pieces: origin at the middle of the cell side at the deck level, the piece runs along X
  (200 cm), thickness along Y, rises from Z=0.
- Object pieces: origin on the deck at the object's centre.
Waterline of a floating raft is about Z=-18 cm (DeckAboveWater).
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402

from hero_lib import reset_scene  # noqa: E402
from jungle_real import Acc  # noqa: E402
from reef_real import mix, smart_uv, smooth, value_noise3, vcol_material  # noqa: E402
from tools_real import lashing, stick  # noqa: E402
from ue_export import export_asset  # noqa: E402

WATER_Z = -0.18


def merge(dst, src, R=np.eye(3), t=np.zeros(3)):
    """Append everything built in `src` to `dst`, rotated by R and moved by t."""
    for v, f, c, r, m in zip(src.v, src.f, src.c, src.r, src.m):
        dst.v.append(v @ R.T + t)
        dst.f.append(f - src_base(src, v) + dst.n)
        dst.c.append(c)
        dst.r.append(r)
        dst.m.append(m)
        dst.n += len(v)


def src_base(src, v):
    # vertex index base of the block `v` inside src
    base = 0
    for vv in src.v:
        if vv is v:
            return base
        base += len(vv)
    raise ValueError


def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def weather(acc, start, wet_z=WATER_Z):
    """Darken and green everything below the waterline (only blocks from index `start`)."""
    for i in range(start, len(acc.v)):
        v = acc.v[i]
        z = v[:, 2]
        wet = smooth(wet_z + 0.03, wet_z - 0.02, z)
        slime = wet * smooth(0.0, 0.5, value_noise3(v, 12, 77, 2))
        c = np.asarray(acc.c[i], float).reshape(-1, 3)
        c = c * (1 - 0.45 * wet[:, None])
        c = mix(c, (0.16, 0.22, 0.10), slime * 0.7)
        acc.c[i] = c
        acc.r[i] = np.asarray(acc.r[i], float).reshape(-1) * (1 - 0.35 * wet)


def plank(acc, L, W, T, seed, mat, rows=None, cols=14):
    """Rough split plank along +X from -L/2..L/2, width along Y, top at Z=0."""
    rng = np.random.default_rng(seed)
    rows = rows or max(30, int(L / 0.01))
    x = np.linspace(-L / 2, L / 2, rows)
    y = np.linspace(-W / 2, W / 2, cols)
    X, Y = np.meshgrid(x, y, indexing="ij")
    q = np.stack([X * 3, Y * 40, np.full_like(X, seed)], -1).reshape(-1, 3)
    grain = value_noise3(q * np.array([1, 1, 1]), 1.0, seed, 3).reshape(X.shape)
    groove = (1 - np.abs(value_noise3(np.stack([X * 2, Y * 90, np.full_like(X, seed)], -1).reshape(-1, 3), 1.0, seed + 1, 2))).reshape(X.shape) ** 6
    cup = 0.003 * (2 * Y / W) ** 2
    edge = smooth(0.85, 1.0, np.abs(2 * Y / W))
    endw = smooth(0.97, 1.0, np.abs(2 * X / L))
    top = -cup - groove * 0.0015 - edge * 0.004 - endw * 0.003 + grain * 0.0008
    wobble = 0.004 * np.sin(X * 2 + seed)
    Pt = np.stack([X, Y + wobble, top], -1)
    n1 = value_noise3(Pt.reshape(-1, 3), 4, seed + 2, 2).reshape(X.shape)
    wood = mix((0.56, 0.47, 0.36), (0.44, 0.36, 0.27), 0.5 + 0.5 * n1)
    wood = mix(wood, (0.66, 0.62, 0.55), smooth(0.3, 0.9, value_noise3(Pt.reshape(-1, 3), 2, seed + 3).reshape(X.shape)) * 0.45)
    wood = mix(wood, (0.24, 0.19, 0.14), groove * 0.6)
    wood = mix(wood, (0.30, 0.24, 0.18), edge * 0.4)
    acc.grid(Pt, wood, 0.8 + 0.1 * groove, mat)
    Pb = Pt.copy()
    Pb[..., 2] = -T + 0.002 * grain
    acc.grid(Pb[:, ::-1], wood[:, ::-1] * 0.8, np.full(X.shape, 0.9), mat)
    # sides (long edges and ends), coarse
    for j, sgn in ((0, -1), (-1, 1)):
        S = np.stack([Pt[:, j], Pb[:, j]], 1)
        if sgn > 0:
            S = S[:, ::-1]
        acc.grid(S, np.stack([wood[:, j] * 0.8] * 2, 1), np.full(S.shape[:2], 0.9), mat)
    for i, sgn in ((0, 1), (-1, -1)):
        S = np.stack([Pt[i], Pb[i]], 0)
        if sgn < 0:
            S = S[::-1]
        endc = mix((0.48, 0.38, 0.27), (0.36, 0.27, 0.18), 0.5 + 0.5 * np.sin(np.linspace(0, 20, S.shape[1])))
        acc.grid(S, np.stack([endc] * 2, 0), np.full(S.shape[:2], 0.9), mat)
    return Pt


def log_piece(dst, L, R, seed, mat, R_world, t_world, sides=36):
    sub = Acc()
    stick(sub, L, R * 1.04, R * 0.96, seed, mat, wobble=R * 0.12, sides=sides, rows=max(80, int(L / 0.006)))
    # stick runs 0..L along X: centre it
    merge(dst, sub, R_world, t_world + R_world @ np.array([-L / 2, 0, 0]))


def pegs(acc, pts, mat, r=0.009):
    """Dark wooden pegs driven through the planks (short flush cylinders)."""
    for p in pts:
        sub = Acc()
        a = np.linspace(0, 2 * math.pi, 12, endpoint=False)
        ring = np.stack([np.cos(a) * r, np.sin(a) * r, np.zeros_like(a)], 1)
        P = np.stack([ring * 0.0 + np.array([0, 0, 0.0015]), ring + np.array([0, 0, 0.0015]), ring - np.array([0, 0, 0.01])], 0)
        col = np.array([[0.22, 0.15, 0.09]] * 12 + [[0.30, 0.21, 0.13]] * 12 + [[0.30, 0.21, 0.13]] * 12).reshape(3, 12, 3)
        sub.grid(P, col, np.full((3, 12), 0.7), mat, wrap=True)
        merge(acc, sub, np.eye(3), np.asarray(p))


def build_foundation(out, tex):
    """2x2 m raft section: six bark logs, two lashed cross-beams, a deck of split planks."""
    reset_scene()
    rng = np.random.default_rng(201)
    mats = [vcol_material("raft_wood", micro=0.0003, micro_scale=700),
            vcol_material("raft_cord", micro=0.0001, micro_scale=5000)]
    acc = Acc()
    # logs along X, waterline near the top third
    n_logs = 6
    pitch = 2.0 / n_logs
    for i in range(n_logs):
        R = rng.uniform(0.142, 0.158)
        y = -1.0 + pitch * (i + 0.5) + rng.normal(0, 0.006)
        start = len(acc.v)
        log_piece(acc, 2.0 - rng.uniform(0.0, 0.03), R, 210 + i, 0, rot_z(rng.normal(0, 0.006)),
                  np.array([rng.normal(0, 0.01), y, -0.09 - R]))
        weather(acc, start)
    # two cross-beams on top of the logs, lashed at every crossing
    for xb in (-0.62, 0.62):
        Rb = 0.055
        log_piece(acc, 2.0, Rb, 230 + int(xb > 0), 0, rot_z(math.pi / 2), np.array([xb, 0.0, -0.09 + Rb * 0.6]))
        for i in range(n_logs):
            y = -1.0 + pitch * (i + 0.5)
            sub = Acc()
            lashing(sub, -0.03, 0.03, Rb * 1.02, 6, 240 + i, 1, ply_r=0.0035)
            merge(acc, sub, rot_z(math.pi / 2), np.array([xb, y, -0.09 + Rb * 0.6]))
    # deck: split planks across the beams, top at Z=0, small gaps
    y0 = -1.0
    k = 0
    peg_pts = []
    while y0 < 0.99:
        W = rng.uniform(0.17, 0.24)
        W = min(W, 1.0 - y0)
        if W < 0.06:
            break
        sub = Acc()
        plank(sub, 1.99, W - 0.012, 0.035, 260 + k, 0)
        merge(acc, sub, rot_z(rng.normal(0, 0.004)), np.array([0.0, y0 + W / 2, rng.normal(0, 0.002)]))
        for xb in (-0.62, 0.62):
            for s_ in (-0.25, 0.25):
                peg_pts.append((xb + rng.normal(0, 0.01), y0 + W / 2 + s_ * W, 0.0))
        y0 += W
        k += 1
    pegs(acc, peg_pts, 0)
    o = acc.build("foundation", mats)
    smart_uv(o, 66, 0.002)
    return export_asset("Raft_foundation", "Raft", out_root=out, tex=tex, collision="hull", origin="none",
                        material="M_Prop", nanite=True, ao_distance=0.25, uv="keep",
                        notes="Основание плота 2×2 м (клетка ASHRaft): 6 брёвен с корой Ø30 см, 2 поперечины, "
                              "привязанные двухпрядной верёвкой на каждом пересечении, настил из колотых досок "
                              "с деревянными нагелями. Начало — центр клетки, верх настила Z=0, низ −45 см; ниже "
                              "ватерлинии (−18 см) брёвна мокрые с водорослями. Имя детали: foundation.")


# ---------------------------------------------------------------- shared parts


def ROT_X90():
    return np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0.0]])


def post(acc, x, y, z0, h, R, seed, mat):
    """Vertical bark log from z0 up to z0+h."""
    log_piece(acc, h, R, seed, mat, rot_y(-math.pi / 2), np.array([x, y, z0 + h / 2]))


def rail(acc, x0, x1, y, z, R, seed, mat):
    log_piece(acc, x1 - x0, R, seed, mat, np.eye(3), np.array([(x0 + x1) / 2, y, z]))


def tie(acc, x, y, z, R, seed, mat, axis="x", turns=5, ply=0.0028):
    """Cord lashing around a horizontal member at (x, y, z)."""
    sub = Acc()
    lashing(sub, -0.025, 0.025, R * 1.02, turns, seed, mat, ply_r=ply)
    Rm = np.eye(3) if axis == "x" else rot_z(math.pi / 2)
    merge(acc, sub, Rm, np.array([x, y, z]))


def vplank(acc, x, y, z0, H, W, T, seed, mat):
    """Vertical split plank: width along X, thickness along Y, from z0 up."""
    sub = Acc()
    plank(sub, H, W, T, seed, mat)
    # plank() runs along X with its top at Z=0 facing +Z; stand it up facing -Y (outside)
    Rm = np.array([[0, 1, 0], [0, 0, 1.0], [1, 0, 0]]) @ np.eye(3)
    Rm = np.array([[0.0, 1.0, 0.0], [0.0, 0.0, -1.0], [-1.0, 0.0, 0.0]])
    Rm = np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]]).T @ np.eye(3)
    # columns: local X (length) -> world Z, local Y (width) -> world X, local Z (top) -> world -Y
    Rm = np.array([[0.0, 1.0, 0.0], [0.0, 0.0, -1.0], [1.0, 0.0, 0.0]])
    merge(acc, sub, Rm, np.array([x, y - T / 2, z0 + H / 2]))


def wall_core(acc, rng, seed, opening=None, window=None):
    """Plank wall 2 m x 2.9 m between two corner posts. opening/window: (x0, x1, z0, z1) left open."""
    mat = 0
    for i, xp in enumerate((-0.93, 0.93)):
        post(acc, xp, 0.0, 0.0, 2.98, 0.07, seed + i, mat)
    x = -0.86
    k = 0
    while x < 0.86:
        W = min(rng.uniform(0.17, 0.24), 0.86 - x)
        if W < 0.05:
            break
        xc = x + W / 2
        spans = [(0.02, 2.92)]
        for hole in (opening, window):
            if hole and hole[0] - 0.01 < xc < hole[1] + 0.01:
                new = []
                for a, b in spans:
                    if hole[2] > a:
                        new.append((a, min(b, hole[2])))
                    if hole[3] < b:
                        new.append((max(a, hole[3]), b))
                spans = new
        for a, b in spans:
            if b - a > 0.05:
                vplank(acc, xc, 0.02, a, b - a, W - 0.008, 0.035, seed + 20 + k, mat)
                k += 1
        x += W
    # inside battens, lashed to the posts
    for zb in (0.45, 2.45):
        rail(acc, -0.95, 0.95, 0.055, zb, 0.032, seed + 60 + int(zb), mat)
        for xp in (-0.93, 0.93):
            tie(acc, xp, 0.055, zb, 0.032, seed + 70, 1)
    # a top plate log ties the posts together
    rail(acc, -1.0, 1.0, 0.0, 2.95, 0.05, seed + 80, mat)


def frame(acc, x0, x1, z0, z1, seed, mat):
    """Hewn frame around an opening (two jambs and a lintel, optional sill)."""
    for i, xj in enumerate((x0 - 0.03, x1 + 0.03)):
        post(acc, xj, 0.02, z0, z1 - z0 + 0.04, 0.04, seed + i, mat)
    rail(acc, x0 - 0.1, x1 + 0.1, 0.02, z1 + 0.03, 0.045, seed + 3, mat)
    if z0 > 0.1:
        rail(acc, x0 - 0.1, x1 + 0.1, 0.02, z0 - 0.03, 0.04, seed + 4, mat)


def finish_piece(acc, name, collision, notes, tex, out, mats=None, ao=0.3):
    mats = mats or [vcol_material(f"{name}_wood", micro=0.0003, micro_scale=700),
                    vcol_material(f"{name}_cord", micro=0.0001, micro_scale=5000)]
    o = acc.build(name, mats)
    smart_uv(o, 66, 0.002)
    return export_asset(f"Raft_{name}", "Raft", out_root=out, tex=tex, collision=collision, origin="none",
                        material="M_Prop", nanite=True, ao_distance=ao, uv="keep", notes=notes)


EDGE_NOTE = " Ребро клетки: начало — середина стороны на уровне палубы, деталь идёт вдоль X (200 см), толщина по Y."


def build_wall(out, tex):
    reset_scene()
    acc = Acc()
    wall_core(acc, np.random.default_rng(301), 310)
    return finish_piece(acc, "wall", "boxes:-1,-0.08,0,1,0.08,3",
                        "Стена плота: два угловых столба, колотые доски вертикально, две обвязки на верёвке, "
                        "верхний брус. 200×300 см." + EDGE_NOTE + " Имя детали: wall.", tex, out)


def build_wall_door(out, tex, with_door=False):
    reset_scene()
    rng = np.random.default_rng(321)
    acc = Acc()
    op = (-0.45, 0.45, 0.0, 2.1)
    wall_core(acc, rng, 330, opening=op)
    frame(acc, op[0], op[1], 0.0, op[3], 340, 0)
    name = "door" if with_door else "wall_door"
    if with_door:
        # door leaf: vertical planks, Z-brace, rope hinges on the left jamb
        x = op[0] + 0.01
        k = 0
        while x < op[1] - 0.02:
            W = min(rng.uniform(0.16, 0.2), op[1] - 0.01 - x)
            vplank(acc, x + W / 2, -0.03, 0.03, 2.03, W - 0.006, 0.03, 350 + k, 0)
            x += W
            k += 1
        for zb in (0.35, 1.75):
            rail(acc, op[0] + 0.02, op[1] - 0.02, -0.07, zb, 0.025, 360 + int(zb * 10), 0)
            tie(acc, op[0] - 0.03, -0.04, zb, 0.03, 370, 1, turns=4)
        # diagonal brace
        L = math.hypot(op[1] - op[0] - 0.1, 1.3)
        a = math.atan2(1.3, op[1] - op[0] - 0.1)
        log_piece(acc, L, 0.022, 380, 0, rot_y(-a), np.array([0.0, -0.07, 1.05]))
    boxes = "boxes:-1,-0.08,0,-0.47,0.08,3;0.47,-0.08,0,1,0.08,3;-0.47,-0.08,2.1,0.47,0.08,3"
    if with_door:
        boxes += ";-0.47,-0.1,0,0.47,-0.02,2.1"
    note = ("Стена с дверным проёмом 90×210 см и рамой." if not with_door else
            "Стена с дощатой дверью 90×210 см (раскос, обвязки, петли из верёвки). Открытие — флаг door: "
            "C++ снимает коллизию створки (UCX_03)."
            )
    return finish_piece(acc, name, boxes, note + EDGE_NOTE + f" Имя детали: {name}.", tex, out)


def build_wall_window(out, tex):
    reset_scene()
    acc = Acc()
    win = (-0.35, 0.35, 1.15, 1.85)
    wall_core(acc, np.random.default_rng(391), 392, window=win)
    frame(acc, win[0], win[1], win[2], win[3], 393, 0)
    # two crossed sticks in the window
    log_piece(acc, 0.72, 0.012, 394, 0, np.eye(3), np.array([0.0, 0.03, 1.5]))
    log_piece(acc, 0.72, 0.012, 395, 0, rot_y(-math.pi / 2), np.array([0.0, 0.035, 1.5]))
    return finish_piece(acc, "wall_window", "boxes:-1,-0.08,0,1,0.08,3",
                        "Стена с окном 70×70 см (рама, перекрестье из жердей)." + EDGE_NOTE + " Имя детали: wall_window.",
                        tex, out)


def build_railing(out, tex):
    reset_scene()
    acc = Acc()
    for i, xp in enumerate((-0.94, 0.0, 0.94)):
        post(acc, xp, 0.0, -0.02, 1.12, 0.045, 400 + i, 0)
    for zr, R in ((1.04, 0.04), (0.55, 0.03)):
        rail(acc, -1.0, 1.0, 0.04, zr, R, 410 + int(zr * 10), 0)
        for xp in (-0.94, 0.0, 0.94):
            tie(acc, xp, 0.04, zr, R, 420, 1, turns=4)
    return finish_piece(acc, "railing", "boxes:-1,-0.06,0,1,0.06,1.1",
                        "Перила: три столба, верхний и средний поручни из жердей, привязаны верёвкой. 200×110 см."
                        + EDGE_NOTE + " Имя детали: railing.", tex, out)


def build_floor(out, tex):
    """Upper floor / ceiling: deck planks on three hewn joists, 200x200, -20..0 cm."""
    reset_scene()
    rng = np.random.default_rng(431)
    acc = Acc()
    for i, xb in enumerate((-0.8, 0.0, 0.8)):
        log_piece(acc, 2.0, 0.065, 440 + i, 0, rot_z(math.pi / 2), np.array([xb, 0.0, -0.035 - 0.065]))
    y0, k = -1.0, 0
    while y0 < 0.99:
        W = min(rng.uniform(0.17, 0.24), 1.0 - y0)
        if W < 0.06:
            break
        sub = Acc()
        plank(sub, 1.99, W - 0.01, 0.035, 450 + k, 0)
        merge(acc, sub, rot_z(rng.normal(0, 0.004)), np.array([0.0, y0 + W / 2, 0.0]))
        y0 += W
        k += 1
    return finish_piece(acc, "floor", "boxes:-1,-1,-0.2,1,1,0",
                        "Пол/потолок 2×2 м: колотые доски на трёх лагах-брёвнах, верх Z=0, низ −20 см. Начало — центр "
                        "клетки. Имя детали: floor.", tex, out)


def build_roof(out, tex):
    """Thatched roof panel: pole frame with overlapping rows of palm-leaflet thatch, 200x200, 0..20 cm."""
    reset_scene()
    rng = np.random.default_rng(461)
    acc = Acc()
    for i, yb in enumerate((-0.9, -0.3, 0.3, 0.9)):
        rail(acc, -1.0, 1.0, yb, 0.03, 0.03, 470 + i, 0)
    rows = 12
    for r in range(rows):
        yr = -0.85 + r * (1.7 / (rows - 1))
        n = 420
        for j in range(n):
            lay = j % 2                          # two interleaved layers -> thick bundle seen from the side
            x = -1.04 + 2.08 * (j + rng.random()) / n
            L = rng.uniform(0.32, 0.42)
            W = rng.uniform(0.018, 0.032)
            ss = np.linspace(0, 1, 7)
            uu = np.array([-1.0, 0.0, 1.0])
            S, U = np.meshgrid(ss, uu, indexing="ij")
            yy = yr + S * L * 0.92 - 0.2
            zz = (0.035 + 0.025 * lay + 0.10 * (1 - S) + 0.01 * (r % 2) - (S ** 2) * (0.03 + 0.03 * rng.random())
                  + rng.normal(0, 0.012) + 0.003 * r / rows + 0.006 * np.sin(S * rng.uniform(3, 7) + rng.random() * 6))
            xx = x + U * W * (1 - 0.6 * S) + S * rng.normal(0, 0.02)
            zz = zz + np.abs(U) * W * 0.4
            P = np.stack([xx, yy, zz], -1)
            dry = rng.random()
            base = mix((0.62, 0.54, 0.36), (0.48, 0.40, 0.26), dry)
            col = mix(base, (0.36, 0.30, 0.20), smooth(0.7, 1.0, S) * 0.5)
            col = mix(col, (0.72, 0.66, 0.50), (np.abs(U) < 0.1) * 0.25)
            acc.grid(P, col, np.full(P.shape[:2], 0.85), 0)
        # binding cord along each row
        sub = Acc()
        lashing(sub, -1.0, 1.0, 0.012, 22, 480 + r, 1, ply_r=0.002)
        merge(acc, sub, np.eye(3), np.array([0.0, yr - 0.2, 0.17]))
    return finish_piece(acc, "roof", "boxes:-1,-1,0,1,1,0.2",
                        "Крыша 2×2 м: каркас из жердей и 12 рядов кровли из пальмовых листочков внахлёст, "
                        "перевязанных верёвкой. Низ Z=0, верх ~20 см. Начало — центр клетки. Имя детали: roof.", tex, out)


def build_stairs(out, tex):
    """Ladder-stair from the deck to the next level (2 m run, 3 m rise), built in the ramp frame."""
    reset_scene()
    rng = np.random.default_rng(491)
    acc = Acc()
    th = math.atan2(3.0, 2.0)
    Lr = math.hypot(3.0, 2.0)
    to_local = rot_y(th)                     # world-oriented geometry -> ramp frame (X along the slope)
    for i, ys in enumerate((-0.4, 0.4)):
        log_piece(acc, Lr, 0.06, 500 + i, 0, np.eye(3), np.array([0.0, ys, -0.06]))
    n = 11
    for k in range(n):
        s = -Lr / 2 + (k + 0.6) * Lr / n
        sub = Acc()
        plank(sub, 0.92, 0.2, 0.04, 510 + k, 0)
        # tread horizontal in the world, plank length across the stairs (world Y)
        merge(acc, sub, to_local @ rot_z(math.pi / 2), np.array([s, 0.0, 0.0]))
        for ys in (-0.4, 0.4):
            sub2 = Acc()
            lashing(sub2, -0.02, 0.02, 0.062, 3, 520 + k, 1, ply_r=0.0025)
            merge(acc, sub2, np.eye(3), np.array([s, ys, -0.06]))
    return finish_piece(acc, "stairs", "hull",
                        "Лестница на следующий этаж (2 м вперёд, 3 м вверх): две тетивы-бревна и 11 ступеней-досок, "
                        "привязанных верёвкой. Построена в системе рампы ASHRaft: X вдоль уклона (длина 3,6 м), "
                        "начало — середина рампы. Имя детали: stairs.", tex, out)


BUILDERS = {
    "Raft_foundation": build_foundation,
    "Raft_floor": build_floor,
    "Raft_wall": build_wall,
    "Raft_wall_door": build_wall_door,
    "Raft_door": lambda out, tex: build_wall_door(out, tex, with_door=True),
    "Raft_wall_window": build_wall_window,
    "Raft_railing": build_railing,
    "Raft_roof": build_roof,
    "Raft_stairs": build_stairs,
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
