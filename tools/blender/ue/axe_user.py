"""T76: Serhii's stone axe (his mesh SourceArt/Reference/Serhii/axe_white_mesh.glb, look from axe_photo.jpg)
-> Item_axe, the main axe of the game (replaces the old procedural one in place).

    /opt/bpyenv/bin/python tools/blender/ue/axe_user.py [--out SourceArt/Models] [--tex 2048] [--labels out.png]

The mesh arrives as one watertight shell without UVs or colour (115k tris, normalised units, Y up).
1. load the glb with numpy (only POSITION + indices), Y up -> Z up;
2. label every vertex: flint head / driftwood handle / rope / leather wrap, from the geometry (head = far from the
   handle axis, rope = raised strands over the head faces and coils around the junction, leather = band under the
   head + the hanging strap ends); majority filter; faces take the majority label -> 4 material slots;
3. rope direction field (smallest eigenvector of the normal covariance) -> per-vertex frame used by the rope shader
   to draw twisted three-strand rope;
4. align the handle with +X, blade to +Z, scale to 40 cm (hatchet proportions of the photo), origin mid-grip,
5. procedural materials after the photo (dark knapped flint with conchoidal scars and sandy specks, sun-bleached
   cracked driftwood, hairy tan rope, mottled dark leather) baked by ue_export into BC/N/ORM.
"""
import argparse
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from hero_lib import NodeMat, reset_scene  # noqa: E402
from ue_export import export_asset  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(ROOT, "SourceArt", "Reference", "Serhii", "axe_white_mesh.glb")
LENGTH = 0.40          # m, butt to the top (the photo is a hatchet: at 40 cm the driftwood grip is ~4.7 cm thick)
GRIP = 0.10            # m from the butt to the origin (middle of the grip)
WOOD, STONE, ROPE, LEATHER = range(4)


def load_glb(path):
    b = open(path, "rb").read()
    jl = struct.unpack("<I", b[12:16])[0]
    j = json.loads(b[20:20 + jl])
    off = 20 + jl
    bl = struct.unpack("<I", b[off:off + 4])[0]
    data = b[off + 8:off + 8 + bl]

    def acc(i):
        a = j["accessors"][i]
        bv = j["bufferViews"][a["bufferView"]]
        dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a["componentType"]]
        n = {"SCALAR": 1, "VEC3": 3}[a["type"]]
        st = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        arr = np.frombuffer(data[st:st + a["count"] * n * np.dtype(dt).itemsize], dt)
        return arr.reshape(-1, n) if n > 1 else arr
    pr = j["meshes"][0]["primitives"][0]
    V = acc(pr["attributes"]["POSITION"]).astype(np.float64)
    F = acc(pr["indices"]).reshape(-1, 3).astype(np.int64)
    return np.stack([V[:, 0], -V[:, 2], V[:, 1]], -1), F


def vertex_normals(V, F):
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    vn = np.zeros_like(V)
    for k in range(3):
        np.add.at(vn, F[:, k], fn)
    return vn / (np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12)


def handle_axis(V):
    """Centre line of the handle (below the head): least-squares line through slice centres."""
    zs = np.arange(-0.92, -0.25, 0.04)
    C = []
    for z in zs:
        s = V[np.abs(V[:, 2] - z) < 0.01]
        C.append([(s[:, 0].min() + s[:, 0].max()) / 2, (s[:, 1].min() + s[:, 1].max()) / 2, z])
    C = np.array(C)
    kx = np.polyfit(C[:, 2], C[:, 0], 1)
    ky = np.polyfit(C[:, 2], C[:, 1], 1)
    return kx, ky


def label_vertices(V, F, vn):
    x, y, z = V.T
    kx, ky = handle_axis(V)
    cx, cy = np.polyval(kx, z), np.polyval(ky, z)
    # above the lashing the handle visibly bends back (top knob): follow the measured centres there
    dx, dy = x - cx, y - cy
    r = np.hypot(dx, dy)
    lab = np.full(len(V), WOOD)
    head = (z > 0.33) & (z < 0.87)
    stone = head & (np.abs(dx) > 0.19)
    lab[stone] = STONE
    inner = head & ~stone
    lab[inner] = STONE
    # rope strands over the head faces: raised above the local base surface (narrow, so a low percentile of the
    # neighbourhood is the stone under them)
    idx = np.where(head & (np.abs(dx) < 0.32))[0]
    face = idx[np.abs(vn[idx, 1]) > 0.6]                 # only the flat faces define the base (not the rims)
    P2 = np.c_[x[idx], z[idx], np.sign(dy[idx]) * 10]
    Pf = np.c_[x[face], z[face], np.sign(dy[face]) * 10]
    tf = cKDTree(Pf)
    base = np.full(len(V), 9.0)
    for k, nbr in zip(idx, tf.query_ball_point(P2, 0.07)):
        if len(nbr) > 8:
            base[k] = np.percentile(np.abs(dy[face[nbr]]), 25)
    raised = np.abs(dy) - base
    rope = inner & (raised > 0.02) & (np.abs(dy) > 0.06)
    lab[rope] = ROPE
    coil_z = (z > 0.78) | (z < 0.45)                    # turns above and below the head, not over its middle
    lab[inner & coil_z & (np.abs(dy) < 0.09) & (r > 0.135) & (np.abs(dx) < 0.17) & ~rope] = ROPE   # coils at the sides
    # leather: wrap band under the head (ragged lower edge = where the wrap stands proud of the wood) + strap ends
    lab[(z > 0.20) & (z <= 0.37) & (r < 0.2)] = LEATHER
    lab[(z > 0.04) & (z <= 0.20) & (r > 0.122)] = LEATHER
    lab[(z <= 0.12) & (z > -0.3) & (r > 0.135) & (dx < 0.06)] = LEATHER
    # rope must be a long strand: drop small rope islands (stone bumps that only look raised)
    adj = [[] for _ in range(len(V))]
    for i0, i1 in np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]):
        adj[i0].append(i1)
        adj[i1].append(i0)
    seen = np.zeros(len(V), bool)
    for s0 in np.where(lab == ROPE)[0]:
        if seen[s0]:
            continue
        comp, st = [], [s0]
        seen[s0] = True
        while st:
            q = st.pop()
            comp.append(q)
            for w in adj[q]:
                if lab[w] == ROPE and not seen[w]:
                    seen[w] = True
                    st.append(w)
        if len(comp) < 400:
            lab[comp] = STONE
    # majority filter (removes speckle at the borders)
    tree = cKDTree(V)
    nb = tree.query_ball_point(V, 0.014)
    for _ in range(2):
        new = lab.copy()
        for i, ids in enumerate(nb):
            new[i] = np.bincount(lab[ids], minlength=4).argmax()
        lab = new
    return lab


def rope_frame(V, vn, lab):
    """Unit rope axis per vertex (normal covariance), signs made consistent, smoothed; plus b1, b2."""
    tree = cKDTree(V)
    nb = tree.query_ball_point(V, 0.022)
    ax = np.zeros_like(V)
    ax[:, 0] = 1.0
    sel = np.where(lab == ROPE)[0]
    # rope direction = longest axis of the nearby rope vertices (the strand is a thin elongated cloud)
    rt = cKDTree(V[sel])
    for i, nbr in zip(sel, rt.query_ball_point(V[sel], 0.07)):
        Q = V[sel[nbr]] - V[i]
        w, e = np.linalg.eigh(Q.T @ Q)
        ax[i] = e[:, 2]
    ref = np.array([0.31, 0.47, 0.83])
    ax[sel] *= np.sign(ax[sel] @ ref + 1e-9)[:, None]
    for _ in range(4):                                  # smooth, aligning each neighbour's sign first
        new = ax.copy()
        for i in sel:
            A = ax[nb[i]]
            s = np.sign(A @ ax[i] + 1e-9)[:, None]
            m = (A * s).sum(0)
            new[i] = m / (np.linalg.norm(m) + 1e-12)
        ax = new
    R = np.where(np.abs(ax @ np.array([0, 0, 1.0]))[:, None] < 0.9, np.array([0, 0, 1.0]), np.array([1.0, 0, 0]))
    b1 = np.cross(ax, R)
    b1 /= np.linalg.norm(b1, axis=1, keepdims=True) + 1e-12
    b2 = np.cross(ax, b1)
    sn = vn.copy()                                      # smoothed normals: the rope surface itself is lumpy
    for _ in range(3):
        new = sn.copy()
        for i in sel:
            m = sn[nb[i]].mean(0)
            new[i] = m / (np.linalg.norm(m) + 1e-12)
        sn = new
    return ax, b1, b2, sn


def rope_u(V, F, lab, ax):
    """Arc length along each rope (least squares over the rope edges), so the twist pitch stays even."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import lsqr
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    E = E[(lab[E[:, 0]] == ROPE) & (lab[E[:, 1]] == ROPE)]
    E = np.unique(np.sort(E, 1), axis=0)
    a = ax[E[:, 0]] + ax[E[:, 1]] * np.sign(np.einsum("ij,ij->i", ax[E[:, 0]], ax[E[:, 1]]) + 1e-9)[:, None]
    a /= np.linalg.norm(a, axis=1, keepdims=True) + 1e-12
    rhs = np.einsum("ij,ij->i", V[E[:, 1]] - V[E[:, 0]], a)
    n = len(E)
    A = coo_matrix((np.r_[np.ones(n), -np.ones(n)], (np.r_[np.arange(n), np.arange(n)], np.r_[E[:, 1], E[:, 0]])),
                   shape=(n, len(V))).tocsr()
    u = lsqr(A, rhs, atol=1e-12, btol=1e-12, iter_lim=40000)[0]
    u[lab != ROPE] = 0.0
    return u


def knap(V, F, lab, seed=7601):
    """Knapped flint: cut overlapping shallow flake scars (spherical bowls) into the stone surface, as a knapper
    removes flakes; the ridges (arrises) appear where neighbouring scars meet. Big scars over the faces, small
    retouch scars everywhere, strongest on the blade."""
    rng = np.random.default_rng(seed)
    vn = vertex_normals(V, F)
    for _ in range(4):                                   # the scan has sliver triangles: displace along calm normals
        acc_ = vn.copy()
        for a_, b_ in ((0, 1), (1, 2), (2, 0)):
            np.add.at(acc_, F[:, a_], vn[F[:, b_]])
        vn = acc_ / (np.linalg.norm(acc_, axis=1, keepdims=True) + 1e-12)
    st = np.where(lab == STONE)[0]
    other = cKDTree(V[lab != STONE])
    dist_o = other.query(V[st])[0]
    w = np.clip((dist_o - 0.003) / 0.012, 0, 1)                    # keep the rope / leather contact untouched
    blade = np.clip((V[st, 2] - 0.02) / 0.10, 0, 1)                 # +Z = towards the cutting edge
    cut = np.zeros(len(st))
    for n_seeds, r0, r1, dep in ((150, 0.016, 0.042, (0.07, 0.12)), (360, 0.009, 0.018, (0.035, 0.06))):
        seeds = rng.choice(len(st), n_seeds, replace=False)
        C = V[st[seeds]]
        Rk = rng.uniform(r0, r1, n_seeds)
        Dk = Rk * rng.uniform(*dep, n_seeds)
        tree = cKDTree(C)
        for j, nbr in enumerate(tree.query_ball_point(V[st], r1)):
            if not nbr:
                continue
            d = np.linalg.norm(C[nbr] - V[st[j]], axis=1)
            b = Dk[nbr] * np.clip(1 - (d / Rk[nbr]) ** 2, 0, None)
            cut[j] = max(cut[j], b.max())
    cut *= w * (0.7 + 0.5 * blade)
    # one smoothing pass over the mesh neighbours: no single-vertex pits, scar rims stay crisp enough
    for _ in range(2):
        full = np.zeros(len(V))
        full[st] = cut
        acc_, cnt = np.zeros(len(V)), np.zeros(len(V))
        for a_, b_ in ((0, 1), (1, 2), (2, 0)):
            np.add.at(acc_, F[:, a_], full[F[:, b_]])
            np.add.at(cnt, F[:, a_], 1)
        cut = 0.5 * cut + 0.5 * acc_[st] / np.maximum(cnt[st], 1)
    cut = np.minimum(cut, 0.0035)
    V = V.copy()
    V[st] -= vn[st] * cut[:, None]
    print("knap: mean cut mm", round(cut.mean() * 1000, 2), "max", round(cut.max() * 1000, 2))
    return V


def to_game(V, rope_vecs):
    """Handle axis -> +X (head at +X), blade (old -X) -> +Z, LENGTH long, origin mid-grip."""
    kx, ky = handle_axis(V)
    d = Vector((kx[0], ky[0], 1.0)).normalized()
    A = d.rotation_difference(Vector((0, 0, 1))).to_matrix()         # straighten the handle
    M = Matrix(((0, 0, 1), (0, 1, 0), (-1, 0, 0))) @ A                # (x, y, z) -> (z, y, -x)
    Mn = np.array(M)
    W = V @ Mn.T
    s = LENGTH / (W[:, 0].max() - W[:, 0].min())
    W *= s
    x0 = W[:, 0].min() + GRIP
    zb = (W[:, 0] < x0 + 0.04) & (W[:, 0] > x0 - 0.04)
    c = np.array([x0, (W[zb, 1].min() + W[zb, 1].max()) / 2, (W[zb, 2].min() + W[zb, 2].max()) / 2])
    W -= c
    return W, [v @ Mn.T for v in rope_vecs]


# ---------------------------------------------------------------- materials (look of axe_photo.jpg)


def geo(nm, out):
    n = nm.nt.nodes.new("ShaderNodeNewGeometry")
    return n.outputs[out]


def attr(nm, name):
    n = nm.nt.nodes.new("ShaderNodeAttribute")
    n.attribute_name = name
    return n.outputs["Vector"]


def vmath(nm, op, a, b=None):
    n = nm.nt.nodes.new("ShaderNodeVectorMath")
    n.operation = op
    nm._in(n.inputs[0], a)
    if b is not None:
        nm._in(n.inputs[1], b)
    return n.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH") else "Vector"]


def mat_flint():
    """Colour and micro relief of the flint; the flake scars themselves are geometry (knap())."""
    nm = NodeMat("axe_flint")
    P = nm.obj
    pt = geo(nm, "Pointiness")
    ridge = nm.sstep(pt, 0.52, 0.60)                       # arrises between scars catch light, worn paler
    hollow = nm.sstep(pt, 0.49, 0.44)
    tone = nm.noise(P, 6.0, detail=4)
    c = nm.ramp(tone, [(0.30, (0.20, 0.19, 0.18)), (0.55, (0.255, 0.24, 0.225)), (0.80, (0.32, 0.295, 0.265))])
    c = nm.mix(c, (0.22, 0.21, 0.20), nm.mul(nm.sstep(nm.noise(P, 14.0, detail=5), 0.5, 0.7), 0.4))   # banding
    c = nm.mix(c, (0.40, 0.375, 0.34), nm.mul(ridge, 0.5))
    c = nm.mix(c, (0.22, 0.21, 0.20), nm.mul(hollow, 0.08))
    # sandy specks (the tan dots of the photo)
    sp = nm.sstep(nm.noise(P, 700.0, detail=1, rough=0.3), 0.72, 0.77)
    sp2 = nm.sstep(nm.noise(nm.vec(P, (1, 1, 1), (5, 5, 5)), 450.0, detail=1, rough=0.3), 0.75, 0.80)
    speck = nm.math("MAXIMUM", sp, nm.mul(sp2, 0.7))
    c = nm.mix(c, (0.50, 0.43, 0.34), nm.mul(speck, 0.8))
    c = nm.mix(c, (0.42, 0.36, 0.28), nm.mul(hollow, 0.2))                                 # dust in the hollows
    # faint percussion ripples and a fine grain
    rip = nm.math("SINE", nm.mul(nm.add(nm.noise(P, 8.0, detail=2), nm.mul(nm.noise(P, 30.0), 0.2)), 260.0))
    h = nm.add(nm.mul(rip, 0.04), nm.add(nm.mul(nm.noise(P, 160.0, detail=6), 0.25), nm.mul(speck, 0.3)))
    rough = nm.math("ADD", nm.math("ADD", 0.60, nm.mul(speck, 0.3)), nm.mul(ridge, -0.12))
    return nm.out(c, rough, height=h, bump=0.6, bump_dist=0.0015)


def mat_driftwood():
    nm = NodeMat("axe_wood")
    P = nm.obj
    S = nm.vec(P, (2.0, 30.0, 30.0))                    # grain runs along the handle (X)
    grain = nm.noise(S, 4.0, detail=8, rough=0.65)
    fine = nm.noise(nm.vec(P, (6.0, 160.0, 160.0)), 4.0, detail=6, rough=0.6)
    # checks / cracks: thin long dark lines along the grain
    cr = nm.noise(nm.vec(P, (1.2, 22.0, 22.0)), 3.0, detail=3, distortion=0.4)
    crack = nm.sstep(nm.math("ABSOLUTE", nm.math("SUBTRACT", cr, 0.5)), 0.018, 0.0)
    crack = nm.mul(crack, nm.sstep(nm.noise(nm.vec(P, (3, 6, 6)), 2.0), 0.40, 0.55))
    streak = nm.sstep(nm.noise(nm.vec(P, (1.5, 70.0, 70.0)), 3.0, detail=4), 0.58, 0.70)         # dark grain lines
    c = nm.ramp(grain, [(0.25, (0.38, 0.35, 0.31)), (0.50, (0.52, 0.49, 0.44)), (0.75, (0.62, 0.59, 0.53))])
    c = nm.mix(c, (0.58, 0.47, 0.35), nm.mul(nm.sstep(nm.noise(P, 5.0, detail=3), 0.55, 0.75), 0.6))   # warm stains
    c = nm.mix(c, (0.40, 0.37, 0.33), nm.mul(fine, 0.35))
    c = nm.mix(c, (0.30, 0.28, 0.25), nm.mul(streak, 0.55))
    c = nm.mix(c, (0.15, 0.13, 0.11), crack)
    grit = nm.sstep(nm.noise(P, 300.0, detail=2), 0.66, 0.74)                                      # sand in the grain
    c = nm.mix(c, (0.40, 0.36, 0.30), nm.mul(grit, 0.5))
    cav = nm.sstep(geo(nm, "Pointiness"), 0.50, 0.40)
    c = nm.mix(c, (0.35, 0.31, 0.26), nm.mul(cav, 0.5))
    h = nm.add(nm.add(nm.mul(grain, 0.6), nm.mul(fine, 0.3)), nm.add(nm.mul(crack, -1.4), nm.mul(streak, -0.3)))
    return nm.out(c, nm.math("ADD", 0.82, nm.mul(crack, 0.1)), height=h, bump=0.6, bump_dist=0.0025)


def mat_rope():
    """Three-strand twisted rope: phase = arc length (RopeU) / lay + 3 x angle of the smoothed normal (RopeN) around
    the rope (frame RopeB1/RopeB2)."""
    nm = NodeMat("axe_rope")
    P = nm.obj
    un = nm.nt.nodes.new("ShaderNodeAttribute")
    un.attribute_name = "RopeU"
    u = un.outputs["Fac"]
    N, b1, b2 = attr(nm, "RopeN"), attr(nm, "RopeB1"), attr(nm, "RopeB2")
    th = nm.math("ARCTAN2", vmath(nm, "DOT_PRODUCT", N, b2), vmath(nm, "DOT_PRODUCT", N, b1))
    phase = nm.add(nm.mul(u, 2 * math.pi / 0.030), nm.mul(th, 3.0))
    strand = nm.mul(nm.add(nm.math("COSINE", phase), 1.0), 0.5)
    shape = nm.math("POWER", strand, 0.4)                        # rounded strands, narrow dark grooves
    # yarns twisted the other way inside each strand
    yphase = nm.add(nm.mul(u, 2 * math.pi / 0.006), nm.mul(th, -9.0))
    yarn = nm.mul(nm.add(nm.math("COSINE", yphase), 1.0), 0.5)
    hair = nm.noise(P, 700.0, detail=3)
    c = nm.ramp(nm.noise(P, 25.0, detail=3), [(0.3, (0.47, 0.41, 0.30)), (0.7, (0.60, 0.53, 0.40))])
    c = nm.mix(c, (0.74, 0.68, 0.56), nm.mul(yarn, 0.18))
    c = nm.mix(c, (0.78, 0.73, 0.62), nm.mul(nm.sstep(hair, 0.66, 0.74), 0.30))                  # loose fibres
    c = nm.mix(c, (0.30, 0.25, 0.18), nm.mul(nm.math("SUBTRACT", 1.0, strand), 0.55))           # strand sides
    c = nm.mix(c, (0.18, 0.14, 0.10), nm.sstep(shape, 0.45, 0.0))
    h = nm.add(nm.mul(shape, 1.0), nm.add(nm.mul(yarn, 0.12), nm.mul(hair, 0.03)))
    return nm.out(c, 0.92, height=h, bump=1.0, bump_dist=0.005)


def mat_leather():
    nm = NodeMat("axe_leather")
    P = nm.obj
    m1 = nm.noise(P, 18.0, detail=5)
    m2 = nm.noise(nm.vec(P, (1, 1, 1), (7, 3, 1)), 40.0, detail=4)
    c = nm.ramp(m1, [(0.30, (0.22, 0.18, 0.15)), (0.50, (0.29, 0.23, 0.19)), (0.62, (0.34, 0.24, 0.19)),
                     (0.78, (0.29, 0.28, 0.29))])                   # brown, rust-red and grey-blue mottling
    c = nm.mix(c, (0.20, 0.15, 0.12), nm.mul(nm.sstep(m2, 0.55, 0.75), 0.5))
    pebble = nm.voronoi(P, 900.0, "F1")
    crease = nm.sstep(nm.math("ABSOLUTE", nm.math("SUBTRACT", nm.noise(nm.vec(P, (8, 1, 1)), 30.0, detail=2), 0.5)), 0.03, 0.0)
    edge = nm.sstep(geo(nm, "Pointiness"), 0.53, 0.62)                                           # worn pale edges
    c = nm.mix(c, (0.55, 0.45, 0.36), nm.mul(edge, 0.6))
    cav = nm.sstep(geo(nm, "Pointiness"), 0.48, 0.40)
    c = nm.mix(c, (0.13, 0.10, 0.08), nm.mul(cav, 0.6))
    c = nm.mix(c, (0.18, 0.13, 0.10), nm.mul(crease, 0.5))
    X, Y, Z = nm.sep(P)
    band = nm.math("FRACT", nm.add(nm.mul(X, 1 / 0.017), nm.mul(nm.noise(P, 20.0), 1.2)))
    bedge = nm.sstep(nm.math("ABSOLUTE", nm.math("SUBTRACT", band, 0.5)), 0.38, 0.5)          # edge of each turn
    c = nm.mix(c, (0.12, 0.09, 0.07), nm.mul(bedge, 0.55))
    h = nm.add(nm.add(nm.mul(pebble, 0.3), nm.mul(crease, -0.6)), nm.mul(bedge, -1.0))
    return nm.out(c, nm.math("ADD", 0.58, nm.mul(edge, 0.15)), height=h, bump=0.35, bump_dist=0.0015)


def build(out, tex, shot=None):
    V0, F = load_glb(SRC)
    vn0 = vertex_normals(V0, F)
    lab = label_vertices(V0, F, vn0)
    ax, b1, b2, sn = rope_frame(V0, vn0, lab)
    V, (ax, b1, b2, sn) = to_game(V0, [ax, b1, b2, sn])
    u = rope_u(V, F, lab, ax)
    V = knap(V, F, lab)
    print("labels wood/stone/rope/leather", np.bincount(lab, minlength=4).tolist())

    reset_scene()
    me = bpy.data.meshes.new("axe")
    me.from_pydata(V.tolist(), [], F.tolist())
    me.update()
    o = bpy.data.objects.new("axe", me)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    for m in (mat_driftwood(), mat_flint(), mat_rope(), mat_leather()):
        me.materials.append(m)
    fl = lab[F]
    face_lab = np.array([np.bincount(r, minlength=4).argmax() for r in fl], np.int32)
    me.polygons.foreach_set("material_index", face_lab)
    me.polygons.foreach_set("use_smooth", np.ones(len(F), bool))
    for nm_, arr in (("RopeN", sn), ("RopeB1", b1), ("RopeB2", b2)):
        a = me.attributes.new(nm_, "FLOAT_VECTOR", "POINT")
        a.data.foreach_set("vector", arr.astype(np.float32).ravel())
    a = me.attributes.new("RopeU", "FLOAT", "POINT")
    a.data.foreach_set("value", u.astype(np.float32))
    mn, mx = V.min(0), V.max(0)
    print("size cm", np.round((mx - mn) * 100, 1).tolist(), "x range", round(mn[0], 3), round(mx[0], 3))
    meta = export_asset("Item_axe", "Items", out_root=out, tex=tex, collision="hull", origin="none", material="M_Prop",
                        nanite=True, ao_distance=0.04, uv="smart", source="Serhii: white_mesh.glb + axe_photo.jpg (T76)",
                        notes="Каменный топор Серхия (его меш, текстура по его фото): тёмный оббитый кремень с "
                              "раковистыми сколами и песчаными крапинами, выбеленная солнцем треснувшая коряга-рукоять, "
                              "крест-накрест верёвка, обмотка из пятнистой кожи с висящими концами. Инструмент: начало "
                              "координат — середина хвата, X — вперёд к рабочей части, лезвие/боёк смотрит в +Z.")
    if shot:
        shots(bpy.data.objects["SM_Item_axe"], shot)
    return meta


def shots(o, path, res=1400):
    """Studio renders like the reference photo: whole axe (head up-left, handle down-right) + two close-ups."""
    from PIL import Image
    sc = bpy.context.scene
    for ob in list(sc.objects):
        if ob.type in ("LIGHT", "CAMERA"):
            bpy.data.objects.remove(ob)
        elif ob.type == "MESH":
            ob.hide_render = ob != o
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 64
    sc.render.resolution_x = sc.render.resolution_y = res
    sc.render.film_transparent = False
    w = bpy.data.worlds.new("studio")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.78, 0.79, 0.80, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.55
    for e, r in ((3.0, (50, 10, -30)), (1.2, (70, 0, 140)), (1.6, (110, 0, 200))):
        ld = bpy.data.lights.new("k", "SUN")
        ld.energy = e
        ld.angle = math.radians(8)
        lo = bpy.data.objects.new("k", ld)
        sc.collection.objects.link(lo)
        lo.rotation_euler = [math.radians(v) for v in r]
    o.rotation_euler = (0, math.radians(-123), 0)                  # like the photo: head top-left, blade left
    bpy.context.view_layer.update()
    V = np.array([o.matrix_world @ v.co for v in o.data.vertices])
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.lens = 85
    views = []
    head = V[np.argmax(V[:, 2])]
    for name, target, dist in (("full", (V.min(0) + V.max(0)) / 2, 1.9), ("lash", None, 0.75), ("butt", None, 0.6)):
        if name == "lash":
            target = o.matrix_world @ Vector((0.25, 0, 0.0))
        if name == "butt":
            target = o.matrix_world @ Vector((-0.05, 0, 0.0))
        d = Vector((0.25, -1.0, 0.15)).normalized()
        cam.location = Vector(target) + d * dist
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = path + f"_{name}.png"
        bpy.ops.render.render(write_still=True)
        views.append(Image.open(sc.render.filepath).convert("RGB"))
    sheet = Image.new("RGB", (res * 3, res))
    for i, im in enumerate(views):
        sheet.paste(im, (i * res, 0))
    sheet.save(path + ".png")
    o.rotation_euler = (0, 0, 0)


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="SourceArt/Models")
    p.add_argument("--tex", type=int, default=4096)
    p.add_argument("--shot", default=None, help="write studio renders <shot>_full/_lash/_butt.png and <shot>.png")
    a = p.parse_args(argv)
    build(a.out, a.tex, a.shot)


if __name__ == "__main__":
    main(sys.argv[1:])
