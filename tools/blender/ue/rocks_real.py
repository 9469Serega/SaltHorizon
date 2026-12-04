"""Salt Horizon — realistic coastal rocks for UE5 (T24, replaces the T11 RockCoastal_A..D).

    python tools/blender/ue/rocks_real.py [--out SourceArt/Models] [--tex 2048] [names...]

Two rock types of a young tropical volcanic island:
- basalt (A, C): a jointed block (intersection of fracture planes with softened edges),
  joint cracks, vesicles, chipped faces, rounded by the surf at the foot;
- reef limestone (B, D): uplifted coral rock eaten by rain and spray into sharp pits and
  ridges, with an undercut wave notch above the sand line.
Both carry a dark wet/algae band at the foot, barnacles in the splash zone, salt crust,
lichen and bird lime on top. Colour and roughness live in vertex attributes and are baked
with AO into BC / N / ORM by ue_export.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from hero_lib import reset_scene  # noqa: E402
from reef_real import (laplacian_smooth, mix, normals_of, poisson_on_surface, set_verts, smart_uv,  # noqa: E402
                       smooth, value_noise3, verts_of)
from beach_real import finish, ico  # noqa: E402
from ue_export import export_asset  # noqa: E402


def softmin(a, k):
    """Smooth minimum along axis 1 (rounded edges between fracture planes)."""
    m = a.min(1, keepdims=True)
    return (m - k * np.log(np.exp(-(a - m) / k).sum(1, keepdims=True))).ravel()


def fracture_block(u, size, n_planes, rng, k, flat_bottom=True):
    """Radial function of a convex block cut by random planes; u are unit directions."""
    # evenly spread fracture normals (jittered Fibonacci sphere) keep the block chunky, not a sliver
    i = np.arange(n_planes) + 0.5
    zf = 1 - 2 * i / n_planes
    a = i * math.pi * (3 - math.sqrt(5)) + rng.uniform(0, 2 * math.pi)
    nrm = np.stack([np.sqrt(1 - zf ** 2) * np.cos(a), np.sqrt(1 - zf ** 2) * np.sin(a), zf], 1)
    nrm += rng.normal(0, 0.22, nrm.shape)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    d = rng.uniform(0.82, 1.0, n_planes)
    if flat_bottom:
        nrm = np.vstack([nrm, [0, 0, -1], rng.normal([0, 0, 1], 0.15)])
        nrm[-1] /= np.linalg.norm(nrm[-1])
        d = np.r_[d, 0.55, rng.uniform(0.7, 0.8)]
    # distance to plane i along u: d_i / (u . n_i) where positive
    dots = u @ nrm.T
    t = np.where(dots > 1e-3, d[None, :] / np.maximum(dots, 1e-3), 50.0)
    r = softmin(t, k)
    return u * r[:, None] * size


def voronoi_f12(p, seeds):
    tree = cKDTree(seeds)
    d, _ = tree.query(p, k=2)
    return d[:, 0], d[:, 1]


def ground(o):
    v = verts_of(o)
    v[:, 2] -= v[:, 2].min()
    set_verts(o, v)
    return v


def rock_colours(v, nrm, H, kind, seed):
    """Shared weathering: wet foot, barnacle zone, salt, lichen, bird lime."""
    z = v[:, 2]
    up = np.clip(nrm[:, 2], -1, 1)
    n1 = value_noise3(v, 1.6, seed)
    n2 = value_noise3(v, 7.0, seed + 1)
    n3 = value_noise3(v, 30.0, seed + 2)
    if kind == "basalt":
        col = mix((0.30, 0.30, 0.30), (0.42, 0.41, 0.39), 0.5 + 0.5 * n1)
        col = mix(col, (0.40, 0.33, 0.27), smooth(0.3, 0.8, n2) * 0.35)        # iron staining
        col = mix(col, (0.20, 0.20, 0.21), smooth(0.2, 0.8, n3) * 0.4)
        rough = 0.82
    else:
        col = mix((0.62, 0.60, 0.55), (0.48, 0.46, 0.42), 0.5 + 0.5 * n1)
        col = mix(col, (0.27, 0.26, 0.25), smooth(0.0, 0.7, n2) * 0.65)      # grey-black weathering crust
        col = mix(col, (0.72, 0.68, 0.60), smooth(0.4, 0.9, n3) * 0.3)
        rough = 0.88
    wet_top = 0.22 + 0.10 * n2
    wet = smooth(wet_top + 0.08, wet_top - 0.05, z)
    col = mix(col, mix((0.10, 0.11, 0.09), (0.16, 0.20, 0.10), smooth(0.0, 0.6, n3)), wet * 0.85)   # wet + algae
    salt = smooth(wet_top + 0.05, wet_top + 0.25, z) * smooth(wet_top + 0.7, wet_top + 0.35, z) * smooth(0.2, 0.7, n3)
    col = mix(col, (0.80, 0.78, 0.72), salt * 0.35)
    top = smooth(0.35, 0.8, up) * smooth(H * 0.45, H * 0.8, z)
    lichen_w = top * smooth(0.35, 0.65, value_noise3(v, 12, seed + 3, 2))
    col = mix(col, (0.80, 0.80, 0.74), lichen_w * 0.75)                        # crustose white lichen
    lichen_o = top * smooth(0.55, 0.75, value_noise3(v, 9, seed + 4, 2))
    col = mix(col, (0.80, 0.48, 0.16), lichen_o * 0.8)                         # orange lichen
    lichen_b = smooth(0.0, 0.5, up) * smooth(0.6, 0.8, value_noise3(v, 18, seed + 5, 2)) * (1 - wet)
    col = mix(col, (0.06, 0.06, 0.06), lichen_b * 0.55)                        # black tar lichen
    guano = smooth(0.85, 1.0, up) * smooth(0.72, 0.85, value_noise3(v, 5, seed + 6, 2))
    col = mix(col, (0.90, 0.89, 0.84), guano * 0.8)
    r = np.full(len(v), rough)
    r = r - wet * 0.55 - guano * 0.1
    return col, np.clip(r, 0.15, 1.0), wet


def barnacles(v, nrm, wet, seed, spacing=0.018, h=0.006):
    """Conical barnacles with an open top in the splash zone; returns displacement and mask."""
    zone = (wet > 0.15) & (wet < 0.95) & (nrm[:, 2] > -0.4)
    if zone.sum() < 50:
        return np.zeros(len(v)), np.zeros(len(v))
    pts = poisson_on_surface(v[zone], spacing, seed)
    tree = cKDTree(pts)
    d, _ = tree.query(v)
    rng = np.random.default_rng(seed)
    R = spacing * 0.42
    x = d / R
    cone = np.clip(1 - x, 0, 1) ** 0.9
    crater = np.clip(1 - x / 0.35, 0, 1) ** 1.5
    disp = (cone - crater * 0.8) * h * (zone | (d < R))
    return disp, np.clip(cone * 2, 0, 1)


# ---------------------------------------------------------------- basalt


def build_basalt(name, seed, size, out, tex, sub=8):
    reset_scene()
    rng = np.random.default_rng(seed)
    o = ico(sub, "rock")
    u = verts_of(o)
    u = u / np.linalg.norm(u, axis=1, keepdims=True)
    p = fracture_block(u, 1.0, 14, rng, 0.05)
    # large scale lumps, then the target proportions
    p *= (1 + 0.05 * value_noise3(u, 1.5, seed + 1, 2))[:, None]
    p *= np.array(size) / (np.ptp(p, axis=0) + 1e-9)
    set_verts(o, p)
    laplacian_smooth(o, 3, 0.5)
    v = ground(o)
    smart_uv(o, 55, 0.002)
    nrm = normals_of(o)
    H = v[:, 2].max()
    # joint cracks: thin grooves where a few planes cut through the block
    crack = np.zeros(len(v))
    for i in range(5):
        n_ = rng.normal(0, 1, 3)
        n_ /= np.linalg.norm(n_)
        off = rng.uniform(-0.3, 0.3) * np.array(size).min()
        dist = np.abs(v @ n_ - off - 0.03 * value_noise3(v, 3, seed + 10 + i))
        crack = np.maximum(crack, np.clip(1 - dist / 0.012, 0, 1) ** 2 * smooth(0.0, 0.4, value_noise3(v, 1.2, seed + 20 + i) + 0.3))
    # vesicles (gas bubbles) and chipped conchoidal scars
    s1 = poisson_on_surface(v, 0.035, seed + 2)
    d1, _ = cKDTree(s1).query(v)
    ves_r = 0.006 + 0.004 * (0.5 + 0.5 * value_noise3(v, 40, seed + 3))
    ves = np.clip(1 - (d1 / ves_r) ** 2, 0, 1) * smooth(0.0, 0.5, value_noise3(v, 4, seed + 4) + 0.2)
    s2 = poisson_on_surface(v, 0.22, seed + 5)
    f1, f2 = voronoi_f12(v, s2)
    chips = smooth(0.0, 0.08, f2 - f1)                                  # facets with sharp edges
    fbm = value_noise3(v, 6, seed + 6, 4)
    fine = value_noise3(v, 60, seed + 7, 2)
    surf = smooth(0.25, 0.0, v[:, 2])                                    # surf-rounded foot
    disp = (fbm * 0.06 + value_noise3(v, 2.2, seed + 8, 2) * 0.05 + chips * 0.012 + fine * 0.0025 - crack * 0.03 - ves * 0.006) * (1 - 0.6 * surf)
    col, rough, wet = rock_colours(v, nrm, H, "basalt", seed + 30)
    bdisp, bmask = barnacles(v, nrm, wet, seed + 40)
    disp += bdisp
    v = v + nrm * disp[:, None]
    set_verts(o, v)
    col = mix(col, (0.08, 0.08, 0.08), crack * 0.7)
    col = mix(col, (0.10, 0.10, 0.10), ves * 0.6)
    col = mix(col, mix((0.72, 0.70, 0.64), (0.45, 0.42, 0.38), smooth(0.4, 0.9, bmask)), bmask * 0.9)
    rough = np.clip(rough + bmask * 0.4, 0, 1)
    finish(o, name, col, rough, micro=0.0012, micro_scale=180)
    return export_asset(name, "Nature", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        nanite=True, ao_distance=0.4, uv="keep",
                        notes="Прибрежный базальт: блок по трещинам отдельности, раковистые сколы, пузырьки, "
                              "окатанное прибоем основание, мокрая полоса с водорослями, усоногие, соль, лишайники, "
                              "птичий помёт сверху. Утопить в песок на 10–20 см. Nanite.")


# ---------------------------------------------------------------- limestone


def build_limestone(name, seed, size, out, tex, sub=8):
    reset_scene()
    rng = np.random.default_rng(seed)
    o = ico(sub, "rock")
    u = verts_of(o)
    u = u / np.linalg.norm(u, axis=1, keepdims=True)
    p = fracture_block(u, 1.0, 11, rng, 0.10)
    p *= (1 + 0.14 * value_noise3(u, 1.2, seed + 1, 3))[:, None]
    p *= np.array(size) / (np.ptp(p, axis=0) + 1e-9)
    set_verts(o, p)
    laplacian_smooth(o, 3, 0.5)
    v = ground(o)
    # wave notch: the foot is undercut just above the sand
    H = v[:, 2].max()
    c = v[:, :2].mean(0)
    rxy = v[:, :2] - c
    notch = np.exp(-((v[:, 2] - 0.36) / 0.14) ** 2) * 0.10 * min(size[0], size[1])
    v[:, :2] = c + rxy * (1 - notch[:, None] / (np.linalg.norm(rxy, axis=1, keepdims=True) + 0.3))
    set_verts(o, v)
    smart_uv(o, 55, 0.002)
    nrm = normals_of(o)
    # phytokarst: ridged multifractal gives sharp crests and irregular hollows, plus small solution pits
    disp = np.zeros(len(v))
    amp, fr = 0.12, 1.8
    for o_ in range(4):
        n_ = value_noise3(v, fr, seed + 50 + o_, 1)
        ridge = (1 - np.abs(n_)) ** 3
        disp += amp * (ridge - 0.3)
        amp *= 0.42
        fr *= 2.3
    seeds = poisson_on_surface(v, 0.03, seed + 60)
    seeds = seeds[np.random.default_rng(seed).random(len(seeds)) < 0.45]
    f1, f2 = voronoi_f12(v, seeds)
    pitr = 0.008 + 0.006 * (0.5 + 0.5 * value_noise3(v, 20, seed + 61))
    disp -= np.clip(1 - (f1 / pitr) ** 2, 0, 1) * 0.008
    up = np.clip(nrm[:, 2], 0, 1)
    # rain runnels down the steep sides
    runnel = smooth(0.35, 0.8, value_noise3(v * np.array([1.0, 1.0, 0.12]), 14, seed + 5, 2))
    disp -= runnel * 0.008 * (1 - up) * smooth(0.6, 1.2, v[:, 2])
    disp += value_noise3(v, 80, seed + 6, 2) * 0.002
    col, rough, wet = rock_colours(v, nrm, H, "limestone", seed + 30)
    bdisp, bmask = barnacles(v, nrm, wet, seed + 40, spacing=0.02)
    disp += bdisp
    v = v + nrm * disp[:, None]
    set_verts(o, v)
    pit = smooth(0.0, -0.035, disp)
    col = mix(col, (0.22, 0.21, 0.20), pit * 0.55)                        # dark pit floors
    col = mix(col, mix((0.72, 0.70, 0.64), (0.45, 0.42, 0.38), smooth(0.4, 0.9, bmask)), bmask * 0.9)
    rough = np.clip(rough + bmask * 0.4, 0, 1)
    finish(o, name, col, rough, micro=0.001, micro_scale=220)
    return export_asset(name, "Nature", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        nanite=True, ao_distance=0.4, uv="keep",
                        notes="Поднятый рифовый известняк: острые карровые ямы и гребни, борозды от дождя, волноприбойная "
                              "ниша у основания, мокрая полоса с водорослями, усоногие, лишайники. Утопить в песок "
                              "на 10–20 см. Nanite.")


BUILDERS = {
    "RockCoastal_A": lambda out, tex: build_basalt("RockCoastal_A", 101, (3.1, 2.4, 1.35), out, tex),
    "RockCoastal_B": lambda out, tex: build_limestone("RockCoastal_B", 202, (2.1, 1.8, 1.7), out, tex),
    "RockCoastal_C": lambda out, tex: build_basalt("RockCoastal_C", 303, (4.4, 2.5, 1.1), out, tex),
    "RockCoastal_D": lambda out, tex: build_limestone("RockCoastal_D", 404, (1.5, 1.15, 0.95), out, tex),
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
