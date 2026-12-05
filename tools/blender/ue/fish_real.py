"""Salt Horizon — realistic reef fish for UE5 (T24, replaces the T11 fish).

    python tools/blender/ue/fish_real.py [--out SourceArt/Models] [--tex 2048] [names...]

Built from measured species proportions (side and top profiles as splines, standard length
SL), not from primitives:
- body: lofted superellipse sections, 220 x 144 grid; eye dome, gill-cover step and mouth
  groove are real geometry;
- fins: membranes with real rays (pleated like a fan), notched between spines, thickness,
  forked / lunate tails per species, mackerel finlets;
- textures are painted pixel by pixel in the model's own UV layout (no generic noise
  material): overlapping scales with circuli and per-scale tint, lateral line pores,
  countershading, species patterns (snapper rows, parrotfish salmon scale edges and face
  stripes, mackerel wavy bars and silver flank), iris / pupil / cornea, fin rays with
  joints and branching;
- baked by ue_export into BC / N (DirectX) / ORM with AO.

Fish are static meshes, nose along +X, origin at the centre: Antigravity sways them with
World Position Offset in the material.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import bmesh  # noqa: E402
import numpy as np  # noqa: E402
from scipy.interpolate import PchipInterpolator  # noqa: E402
from scipy.ndimage import gaussian_filter  # noqa: E402

from hero_lib import MeshBuilder, reset_scene, weld  # noqa: E402
from ue_export import export_asset  # noqa: E402

# Atlas layout (u0, v0, u1, v1). Body gets the top 58 %.
R_BODY = (0.0, 0.42, 1.0, 1.0)
R_CAUDAL = (0.005, 0.005, 0.235, 0.41)
R_DORSAL = (0.245, 0.215, 0.62, 0.41)
R_ANAL = (0.245, 0.005, 0.47, 0.205)
R_PECT = (0.63, 0.215, 0.995, 0.41)
R_PELV = (0.48, 0.005, 0.70, 0.205)
R_DORSAL2 = (0.71, 0.005, 0.995, 0.205)
R_TEETH = (0.30, 0.4115, 0.60, 0.4185)     # enamel strip in the gutter between fins and body


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def mix(a, b, f):
    f = np.asarray(f)[..., None] if np.ndim(f) else f
    return np.asarray(a) * (1 - f) + np.asarray(b) * f


def fbm(shape, sigmas, seed, wrap=False):
    """Smooth random field, roughly zero mean, unit-ish amplitude (sum of blurred noise)."""
    rng = np.random.default_rng(seed)
    out = np.zeros(shape, np.float32)
    amp = 1.0
    for s in sigmas:
        f = gaussian_filter(rng.standard_normal(shape).astype(np.float32), s, mode="wrap" if wrap else "reflect")
        f /= f.std() + 1e-8
        out += f * amp
        amp *= 0.55
    return out / max(1e-6, sum(0.55 ** i for i in range(len(sigmas))))


def hash2(i, j, seed):
    h = (i.astype(np.int64) * 73856093) ^ (j.astype(np.int64) * 19349663) ^ (seed * 83492791)
    h = (h ^ (h >> 13)) * 1274126177
    return ((h ^ (h >> 16)) & 0xFFFF).astype(np.float32) / 65535.0


# ====================================================================== species

SPECIES = {
    # Red snapper type: deep body, steep sloping head, pointed snout, emarginate tail.
    "Fish_Snapper_A": dict(
        vol=1.35, SL=0.36, n=2.3, seed=11,
        prof_t=[0, 0.03, 0.08, 0.15, 0.25, 0.38, 0.5, 0.62, 0.74, 0.85, 0.93, 1.0],
        top=[0, 0.034, 0.083, 0.138, 0.188, 0.205, 0.196, 0.166, 0.121, 0.081, 0.063, 0.058],
        bot=[0, -0.026, -0.055, -0.092, -0.133, -0.155, -0.151, -0.131, -0.096, -0.066, -0.053, -0.050],
        wid_t=[0, 0.03, 0.08, 0.15, 0.3, 0.45, 0.6, 0.75, 0.88, 1.0],
        wid=[0, 0.022, 0.040, 0.057, 0.069, 0.066, 0.053, 0.036, 0.023, 0.018],
        eye=(0.105, 0.50, 0.037), op_t=0.30, mouth=((0.0, -0.004), (0.088, -0.050)), beak=0.0,
        scale=1 / 55, scale_h=1.0, lateral=(0.62, 0.30),
        fins=dict(
            dorsal=dict(t=(0.31, 0.80), spines=10, soft=14, h=[(0, 0.06), (0.16, 0.135), (0.45, 0.075), (0.5, 0.09), (0.7, 0.095), (1, 0.05)],
                        rake=(12, 52), notch_sp=0.30, notch_soft=0.025),
            anal=dict(t=(0.62, 0.80), spines=3, soft=8, h=[(0, 0.05), (0.3, 0.105), (1, 0.05)], rake=(35, 55), notch_sp=0.22, notch_soft=0.02),
            caudal=dict(len=0.27, spread=31, fork_min=0.70, q=1.4, rays=19),
            pect=dict(t=0.315, z=(-0.05, -0.40), len=0.31, rays=16, peak=0.15, down=12),
            pelv=dict(t=0.335, len=0.17, rays=6),
        ),
    ),
    # Parrotfish (terminal-phase colours): oblong, blunt rounded head, beak, big scales.
    "Fish_Parrot_A": dict(
        vol=1.25, SL=0.36, n=2.1, seed=23,
        prof_t=[0, 0.03, 0.08, 0.15, 0.25, 0.38, 0.5, 0.62, 0.74, 0.85, 0.93, 1.0],
        top=[0, 0.058, 0.112, 0.158, 0.188, 0.197, 0.190, 0.165, 0.130, 0.096, 0.081, 0.076],
        bot=[0, -0.034, -0.068, -0.103, -0.138, -0.154, -0.151, -0.134, -0.105, -0.081, -0.071, -0.068],
        wid_t=[0, 0.03, 0.08, 0.15, 0.3, 0.45, 0.6, 0.75, 0.88, 1.0],
        wid=[0, 0.034, 0.055, 0.071, 0.086, 0.083, 0.070, 0.050, 0.033, 0.026],
        eye=(0.125, 0.44, 0.030), op_t=0.29, mouth=((0.0, -0.002), (0.05, -0.022)), beak=0.034,
        scale=1 / 24, scale_h=1.0, lateral=(0.68, 0.36),
        fins=dict(
            dorsal=dict(t=(0.30, 0.86), spines=9, soft=10, h=[(0, 0.06), (0.1, 0.078), (0.9, 0.078), (1, 0.06)],
                        rake=(25, 45), notch_sp=0.14, notch_soft=0.02),
            anal=dict(t=(0.65, 0.86), spines=3, soft=9, h=[(0, 0.055), (0.2, 0.075), (1, 0.062)], rake=(35, 45), notch_sp=0.12, notch_soft=0.02),
            caudal=dict(len=0.25, spread=30, fork_min=0.80, q=2.2, rays=15),
            pect=dict(t=0.30, z=(0.05, -0.30), len=0.21, rays=14, peak=0.25, down=8),
            pelv=dict(t=0.34, len=0.13, rays=6),
        ),
    ),
    # Atlantic mackerel type: fusiform, pointed snout, thin keeled peduncle, deep fork, finlets.
    "Fish_Mackerel_A": dict(
        vol=1.3, SL=0.31, n=2.0, seed=37,
        prof_t=[0, 0.03, 0.08, 0.15, 0.25, 0.38, 0.5, 0.62, 0.74, 0.85, 0.93, 1.0],
        top=[0, 0.022, 0.045, 0.070, 0.093, 0.105, 0.101, 0.086, 0.062, 0.040, 0.026, 0.022],
        bot=[0, -0.017, -0.037, -0.060, -0.082, -0.094, -0.090, -0.076, -0.055, -0.035, -0.024, -0.020],
        wid_t=[0, 0.03, 0.08, 0.15, 0.3, 0.45, 0.6, 0.75, 0.88, 0.95, 1.0],
        wid=[0, 0.020, 0.035, 0.050, 0.062, 0.062, 0.055, 0.042, 0.028, 0.016, 0.013],
        eye=(0.10, 0.36, 0.029), op_t=0.255, mouth=((0.0, -0.003), (0.085, -0.028)), beak=0.0,
        scale=1 / 150, scale_h=0.25, lateral=(0.50, 0.32),
        fins=dict(
            dorsal=dict(t=(0.33, 0.48), spines=11, soft=0, h=[(0, 0.045), (0.15, 0.085), (1, 0.02)], rake=(28, 55), notch_sp=0.22, notch_soft=0.0),
            dorsal2=dict(t=(0.60, 0.67), spines=0, soft=10, h=[(0, 0.05), (0.2, 0.052), (1, 0.025)], rake=(40, 55), notch_sp=0.0, notch_soft=0.02),
            anal=dict(t=(0.62, 0.69), spines=1, soft=10, h=[(0, 0.04), (0.2, 0.045), (1, 0.022)], rake=(40, 55), notch_sp=0.08, notch_soft=0.02),
            finlets=dict(t=(0.71, 0.93), n=5, h=0.022),
            caudal=dict(len=0.30, spread=36, fork_min=0.22, q=1.15, rays=19),
            pect=dict(t=0.265, z=(0.12, -0.12), len=0.15, rays=18, peak=0.2, down=6),
            pelv=dict(t=0.33, len=0.09, rays=6),
        ),
    ),
    # Great barracuda (T48): long torpedo body, nearly round section, long flat head,
    # jutting lower jaw with fangs, two widely spaced dorsals, small low pectorals,
    # abdominal pelvics under the first dorsal, forked tail with pale lobe tips.
    "Fish_Barracuda_A": dict(
        vol=1.3, SL=1.08, n=2.15, seed=53, jaw=0.022, feat=3.0,
        prof_t=[0, 0.02, 0.05, 0.10, 0.17, 0.26, 0.38, 0.5, 0.62, 0.74, 0.85, 0.93, 1.0],
        top=[0, 0.008, 0.017, 0.029, 0.043, 0.057, 0.067, 0.069, 0.064, 0.052, 0.038, 0.030, 0.029],
        bot=[0, -0.006, -0.015, -0.027, -0.040, -0.053, -0.062, -0.063, -0.057, -0.045, -0.033, -0.027, -0.026],
        wid_t=[0, 0.02, 0.05, 0.10, 0.2, 0.35, 0.5, 0.65, 0.8, 0.92, 1.0],
        wid=[0, 0.008, 0.017, 0.028, 0.043, 0.054, 0.054, 0.047, 0.034, 0.022, 0.018],
        eye=(0.150, 0.46, 0.022), op_t=0.300, mouth=((0.0, 0.001), (0.128, -0.016)), beak=0.0,
        scale=1 / 130, scale_h=0.30, lateral=(0.30, 0.02), iris_noise=0.10,
        teeth=dict(n=13, t=(0.034, 0.118), fang=(0.021, 0.0042), small=(0.0095, 0.0024)),
        note="Барракуда T48: выступающая нижняя челюсть, клыки — отдельная геометрия в слоте Body. ",
        fins=dict(
            dorsal=dict(t=(0.385, 0.445), spines=5, soft=0, h=[(0, 0.070), (0.2, 0.074), (1, 0.030)], rake=(30, 58), notch_sp=0.18, notch_soft=0.0),
            dorsal2=dict(t=(0.680, 0.765), spines=1, soft=9, h=[(0, 0.068), (0.12, 0.072), (0.5, 0.040), (1, 0.034)], rake=(32, 58), notch_sp=0.05, notch_soft=0.03),
            anal=dict(t=(0.695, 0.780), spines=2, soft=8, h=[(0, 0.060), (0.12, 0.064), (0.5, 0.036), (1, 0.030)], rake=(32, 58), notch_sp=0.05, notch_soft=0.03),
            caudal=dict(len=0.235, spread=34, fork_min=0.42, q=1.25, rays=17),
            pect=dict(t=0.292, z=(-0.12, -0.42), len=0.125, rays=13, peak=0.25, down=12),
            pelv=dict(t=0.395, len=0.085, rays=6),
        ),
    ),
    # Brown-marbled grouper type (T71, source of grouper_scale): heavy robust body, big head with a wide
    # mouth and jutting lower jaw, one long continuous dorsal, rounded tail, pectoral and soft fins;
    # small scales, marbled with dark blotches and peppered with small dark spots.
    "Fish_Grouper_A": dict(
        vol=1.3, SL=0.75, n=2.2, seed=71, jaw=0.010, feat=2.0,
        prof_t=[0, 0.03, 0.08, 0.15, 0.25, 0.38, 0.5, 0.62, 0.74, 0.85, 0.93, 1.0],
        top=[0, 0.036, 0.078, 0.122, 0.163, 0.186, 0.190, 0.176, 0.146, 0.110, 0.091, 0.086],
        bot=[0, -0.042, -0.082, -0.116, -0.144, -0.158, -0.155, -0.138, -0.108, -0.080, -0.069, -0.065],
        wid_t=[0, 0.03, 0.08, 0.15, 0.3, 0.45, 0.6, 0.75, 0.88, 1.0],
        wid=[0, 0.030, 0.055, 0.075, 0.090, 0.088, 0.075, 0.055, 0.037, 0.030],
        eye=(0.125, 0.47, 0.026), op_t=0.33, mouth=((0.0, -0.012), (0.135, -0.048)), beak=0.0,
        scale=1 / 95, scale_h=0.6, lateral=(0.64, 0.34), iris_noise=0.25,
        note="Каменный окунь T71 (источник `grouper_scale`): массивный, большая пасть, мраморные пятна. ",
        fins=dict(
            dorsal=dict(t=(0.31, 0.87), spines=11, soft=15, h=[(0, 0.05), (0.14, 0.085), (0.40, 0.070), (0.46, 0.085), (0.78, 0.100), (1, 0.05)],
                        rake=(15, 52), notch_sp=0.24, notch_soft=0.02),
            anal=dict(t=(0.67, 0.85), spines=3, soft=8, h=[(0, 0.05), (0.4, 0.115), (1, 0.05)], rake=(30, 52), notch_sp=0.18, notch_soft=0.02),
            caudal=dict(len=0.24, spread=30, fork_min=1.18, q=1.6, rays=17),
            pect=dict(t=0.315, z=(-0.04, -0.44), len=0.26, rays=17, peak=0.45, down=10, w=0.55),
            pelv=dict(t=0.345, len=0.17, rays=6),
        ),
    ),
    # Red lionfish (Pterois volitans, T71): banded maroon and cream, 13 long venomous dorsal spines standing
    # free of the membrane, huge fan-like pectorals with banded rays, spotted clear soft fins, rounded tail.
    "Fish_Lionfish_A": dict(
        vol=1.2, SL=0.28, n=2.2, seed=83, feat=1.0,
        prof_t=[0, 0.03, 0.08, 0.15, 0.25, 0.38, 0.5, 0.62, 0.74, 0.85, 0.93, 1.0],
        top=[0, 0.042, 0.088, 0.132, 0.170, 0.190, 0.184, 0.160, 0.124, 0.090, 0.072, 0.066],
        bot=[0, -0.032, -0.072, -0.106, -0.130, -0.140, -0.135, -0.116, -0.090, -0.066, -0.056, -0.052],
        wid_t=[0, 0.03, 0.08, 0.15, 0.3, 0.45, 0.6, 0.75, 0.88, 1.0],
        wid=[0, 0.026, 0.046, 0.062, 0.072, 0.068, 0.056, 0.040, 0.028, 0.022],
        eye=(0.150, 0.52, 0.036), op_t=0.32, mouth=((0.0, 0.002), (0.090, -0.030)), beak=0.0,
        scale=1 / 75, scale_h=0.35, lateral=(0.60, 0.40), iris_noise=0.3,
        note="Крылатка T71 (источник `lionfish`): ядовитые колючки спинного плавника, веерные грудные плавники. ",
        fins=dict(
            dorsal=dict(t=(0.27, 0.86), spines=13, soft=11, h=[(0, 0.33), (0.18, 0.47), (0.44, 0.38), (0.53, 0.22), (0.57, 0.16), (0.80, 0.18), (1, 0.08)],
                        rake=(18, 52), notch_sp=0.88, notch_soft=0.03),
            anal=dict(t=(0.66, 0.84), spines=3, soft=7, h=[(0, 0.08), (0.35, 0.17), (1, 0.07)], rake=(35, 55), notch_sp=0.35, notch_soft=0.03),
            caudal=dict(len=0.30, spread=28, fork_min=1.12, q=1.6, rays=13),
            pect=dict(t=0.31, z=(0.20, -0.50), len=0.62, rays=14, peak=0.50, down=0, w=0.70, a0=-55, fan=135, out=38, notch=0.42),
            pelv=dict(t=0.35, len=0.30, rays=6),
        ),
    ),
}


# ====================================================================== body


class Body:
    def __init__(self, sp):
        self.sp = sp
        self.SL = sp["SL"]
        self.n = sp["n"]
        SL = self.SL
        self._top = PchipInterpolator(sp["prof_t"], np.array(sp["top"]) * SL)
        self._bot = PchipInterpolator(sp["prof_t"], np.array(sp["bot"]) * SL)
        # vol: fuller body than the measured half-widths (Serhii: the fish read flat in game);
        # full on the trunk, half of it on the tail stalk so the peduncle stays slim
        wt = np.asarray(sp["wid_t"], float)
        vol = 1.0 + (sp.get("vol", 1.0) - 1.0) * np.interp(wt, [0.0, 0.7, 1.0], [1.0, 1.0, 0.5])
        self._wid = PchipInterpolator(wt, np.array(sp["wid"]) * vol * SL)

    def nose_round(self, t):
        # Elliptic closure over the first 4 % so the snout is rounded, not a cone.
        f = np.clip(np.asarray(t) / 0.04, 0, 1)
        return np.sqrt(1 - (1 - f) ** 2) * 0.35 + 0.65 * f

    def top(self, t):
        return self._top(t)

    def bot(self, t):
        return self._bot(t)

    def wid(self, t):
        return np.maximum(self._wid(t), 0.0)

    def point(self, t, th):
        t = np.asarray(t, np.float64)
        th = np.asarray(th, np.float64)
        c, s = np.cos(th), np.sin(th)
        e = 2.0 / self.n
        yc = np.sign(c) * np.abs(c) ** e
        zs = np.sign(s) * np.abs(s) ** e
        x = self.SL * (0.5 - t)
        jaw = self.sp.get("jaw", 0.0)
        if jaw:
            # lower jaw juts past the upper: shear the lower half of the snout forward
            x = x + jaw * self.SL * (1 - smooth(0.0, 0.10, t)) ** 1.6 * smooth(0.25, -0.65, zs)
        y = self.wid(t) * yc
        z = np.where(s >= 0, self.top(t) * zs, -self.bot(t) * zs)
        return np.stack(np.broadcast_arrays(x, y, z), -1)

    def theta_for(self, t, zfrac, side=1):
        """Angle on the right (+Y, side=1) or left (side=-1) flank at a height fraction."""
        zf = np.clip(zfrac, -0.999, 0.999)
        s = np.sign(zf) * np.abs(zf) ** (self.n / 2.0)
        th = np.arcsin(np.clip(s, -1, 1))
        return th if side > 0 else math.pi - th

    def perimeter(self, t):
        a = self.wid(t)
        b = (self.top(t) - self.bot(t)) * 0.5
        h = ((a - b) / np.maximum(a + b, 1e-6)) ** 2
        return math.pi * (a + b) * (1 + 3 * h / (10 + np.sqrt(4 - 3 * h)))

    # --- features shared by geometry and paint -------------------------------------
    def eye_centres(self):
        t, zf, r = self.sp["eye"]
        out = []
        for side in (1, -1):
            th = self.theta_for(t, zf, side)
            out.append(self.point(t, th))
        return out, r * self.SL

    def gill_t(self, zfrac):
        # Gill-cover edge: arcs backwards in the middle of the flank.
        return self.sp["op_t"] - 0.055 * np.asarray(zfrac) ** 2

    def zfrac(self, t, z):
        return np.where(z >= 0, z / np.maximum(self.top(t), 1e-5), -z / np.minimum(self.bot(t), -1e-5))


def body_grid(body, rows=220, cols=144):
    tt = np.linspace(0, 1, rows) ** 1.35            # denser at the head
    th = -math.pi / 2 + np.linspace(0, 1, cols + 1) * math.tau
    T, TH = np.meshgrid(tt, th, indexing="ij")
    P = body.point(T, TH)
    # Displacement along the surface normal.
    dT = np.gradient(P, axis=0)
    dH = np.gradient(P, axis=1)
    N = np.cross(dH, dT)
    N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-12
    out = P - np.array([P[..., 0].mean(), 0, 0])
    out[..., 0] = 0
    flip = np.sign(np.sum(N * out, -1, keepdims=True))
    N *= np.where(flip == 0, 1, flip)
    SL = body.SL
    disp = np.zeros(T.shape)
    # eyes: domed cornea
    eyes, er = body.eye_centres()
    for c in eyes:
        d = np.linalg.norm(P - c, axis=-1) / er
        disp += er * 0.20 * np.sqrt(np.clip(1 - d ** 2, 0, 1))
        disp -= er * 0.05 * smooth(1.0, 1.15, d) * smooth(1.45, 1.15, d)        # orbit rim groove
    # gill cover: the head side stands 0.8 mm proud of the body behind the edge
    zf = body.zfrac(T, P[..., 2])
    g = T - body.gill_t(zf)
    fs = body.sp.get("feat", 1.0)
    disp += 0.0008 * min(fs, 1.8) * smooth(0.004, -0.003, g) * smooth(0.98, 0.85, np.abs(zf))
    # mouth groove (side view distance to the mouth line)
    (t0, z0), (t1, z1) = body.sp["mouth"]
    a = np.array([t0 * SL, z0 * SL])
    b = np.array([t1 * SL, z1 * SL])
    q = np.stack([T * SL, P[..., 2]], -1)
    ab = b - a
    h = np.clip(((q - a) @ ab) / (ab @ ab), 0, 1)
    dist = np.linalg.norm(q - (a + h[..., None] * ab), axis=-1)
    disp -= 0.0016 * fs * smooth(0.0016 * fs, 0.0, dist) * (T < t1 + 0.01)
    # mackerel-like keels on the peduncle
    if body.sp["fins"].get("finlets"):
        disp += 0.0018 * smooth(0.85, 0.97, T) * smooth(0.25, 0.0, np.abs(zf)) * (np.abs(np.cos(TH)) > 0.5)
    P = P + N * disp[..., None]
    return tt, th, P


def build_body(mb, body):
    tt, th, P = body_grid(body)
    rows, cols1 = P.shape[:2]
    u0, v0, u1, v1 = R_BODY
    U = u0 + (u1 - u0) * np.repeat(tt[:, None], cols1, 1)
    V = v0 + (v1 - v0) * np.repeat(np.linspace(0, 1, cols1)[None, :], rows, 0)
    base = mb.grid(P, np.stack([U, V], -1), 0, flip=False)
    # tail cap
    ring = base + (rows - 1) * cols1
    c = mb.add_verts([P[-1].mean(0) + np.array([-0.0015, 0, 0])])
    for k in range(cols1 - 1):
        mb.face((ring + k, ring + k + 1, c), ((u1, V[-1, k]), (u1, V[-1, k + 1]), (u1, V[-1, k])), 0)
    return P


# ====================================================================== fins


def fin_mesh(mb, base, rays, nrm, rect, nrays, notch, pleat, th_root, th_tip, cols=16):
    """base (n,3) root points, rays (n,3) full-length ray vectors, nrm (n,3) membrane normals.
    Builds a thin closed membrane with pleats; UV: s along the base, r along the rays."""
    n = len(base)
    s = np.linspace(0, 1, n)
    ph = s * nrays
    dr = np.abs(ph - np.floor(ph) - 0.5) * 2          # 0 on a ray, 1 midway between rays
    lenmul = 1 - notch * dr ** 1.6
    r = np.linspace(0, 1, cols)
    L = np.linalg.norm(rays, axis=-1)
    mid = base[:, None, :] + rays[:, None, :] * (lenmul[:, None, None] * r[None, :, None])
    corr = (pleat * np.cos(2 * math.pi * ph))[:, None] * (r[None, :] ** 0.8) * L[:, None]
    mid = mid + nrm[:, None, :] * corr[..., None]
    th = (th_root + (th_tip - th_root) * r)[None, :, None]
    front = mid + nrm[:, None, :] * th * 0.5
    back = mid - nrm[:, None, :] * th * 0.5
    u0, v0, u1, v1 = rect
    S, R = np.meshgrid(s, r * 0.985, indexing="ij")
    R = R * lenmul[:, None] + (1 - lenmul[:, None]) * 0.0
    uv = np.stack([u0 + (u1 - u0) * S, v0 + (v1 - v0) * R], -1)
    fb = mb.grid(front, uv, 1, flip=False)
    bb = mb.grid(back, uv, 1, flip=True)
    C = cols
    # rim along the tip and the two side edges
    def strip(ia, ib, uva, uvb):
        mb.face((ia, ib, bb + (ib - fb), bb + (ia - fb)), (uva, uvb, uvb, uva), 1)
    for i in range(n - 1):
        a, b = fb + i * C + C - 1, fb + (i + 1) * C + C - 1
        strip(b, a, tuple(uv[i + 1, -1]), tuple(uv[i, -1]))
    for j in range(C - 1):
        a, b = fb + j, fb + j + 1
        strip(a, b, tuple(uv[0, j]), tuple(uv[0, j + 1]))
        a, b = fb + (n - 1) * C + j, fb + (n - 1) * C + j + 1
        strip(b, a, tuple(uv[-1, j + 1]), tuple(uv[-1, j]))


def prof(points, s):
    xs, ys = zip(*points)
    return np.interp(s, xs, ys)


def build_fins(mb, body, sp):
    SL = body.SL
    F = sp["fins"]
    Y = np.array([0, 1.0, 0])
    tk = math.sqrt(sp.get("feat", 1.0))

    def median_fin(f, rect, up, rows_per_ray=4):
        nrays = f["spines"] + f["soft"]
        n = nrays * rows_per_ray + 1
        s = np.linspace(0, 1, n)
        t = f["t"][0] + (f["t"][1] - f["t"][0]) * s
        th = math.pi / 2 if up else -math.pi / 2
        base = body.point(t, np.full(n, th)) - np.array([0, 0, 0.0012 if up else -0.0012])
        h = prof(f["h"], s) * SL
        rake = np.radians(f["rake"][0] + (f["rake"][1] - f["rake"][0]) * s)
        dirs = np.stack([-np.sin(rake), np.zeros(n), np.cos(rake) * (1 if up else -1)], -1)
        sp_frac = f["spines"] / max(nrays, 1)
        notch = np.where(s < sp_frac, f["notch_sp"], f["notch_soft"])
        # notch varies per segment: build in two calls would split UV; use the larger, scaled per row
        nrm = np.repeat(Y[None], n, 0)
        fin_mesh_var(mb, base, dirs * h[:, None], nrm, rect, nrays, notch, 0.05, 0.0024 * tk, 0.0005 * tk)

    median_fin(F["dorsal"], R_DORSAL, True)
    median_fin(F["anal"], R_ANAL, False)
    if "dorsal2" in F:
        # second dorsal on the left half of the shared rect, finlets on the right
        u0, v0, u1, v1 = R_DORSAL2
        fl = F.get("finlets")
        median_fin(F["dorsal2"], (u0, v0, u0 + (u1 - u0) * (0.45 if fl else 1.0), v1), True)
        k = fl["n"] if fl else 0
        for i in range(k):
            ta = fl["t"][0] + (fl["t"][1] - fl["t"][0]) * i / k
            tb = ta + (fl["t"][1] - fl["t"][0]) / k * 0.8
            for up in (True, False):
                w0 = u0 + (u1 - u0) * (0.47 + 0.53 * i / k)
                w1 = u0 + (u1 - u0) * (0.47 + 0.53 * (i + 0.9) / k)
                rect = (w0, v0, w1, v0 + (v1 - v0) * 0.48) if up else (w0, v0 + (v1 - v0) * 0.52, w1, v1)
                f = dict(t=(ta, tb), spines=0, soft=3, h=[(0, fl["h"]), (1, fl["h"] * 0.3)], rake=(50, 70), notch_sp=0, notch_soft=0.15)
                median_fin(f, rect, up, rows_per_ray=2)

    # caudal fin: rays fan back from the end of the peduncle
    c = F["caudal"]
    nr = c["rays"]
    n = nr * 4 + 1
    s = np.linspace(0, 1, n)
    t_end = 0.985
    zt, zb = float(body.top(t_end)) * 0.85, float(body.bot(t_end)) * 0.85
    base = np.stack([np.full(n, SL * (0.5 - t_end)), np.zeros(n), zb + (zt - zb) * s], -1)
    phi = np.radians(-c["spread"] + 2 * c["spread"] * s)
    m = np.abs(2 * s - 1)
    L = c["len"] * SL * (c["fork_min"] + (1 - c["fork_min"]) * m ** c["q"])
    L *= 1 - 0.35 * smooth(0.93, 1.0, m)               # pointed lobes, not square
    dirs = np.stack([-np.cos(phi), np.zeros(n), np.sin(phi)], -1)
    fin_mesh_var(mb, base, dirs * L[:, None], np.repeat(Y[None], n, 0), R_CAUDAL, nr, np.full(n, 0.012), 0.035, 0.003 * tk, 0.0005 * tk)

    # pectoral and pelvic pairs (mirrored, shared UV)
    p = F["pect"]
    nr = p["rays"]
    n = nr * 3 + 1
    s = np.linspace(0, 1, n)
    for side in (1, -1):
        zf = p["z"][0] + (p["z"][1] - p["z"][0]) * s
        th = body.theta_for(p["t"], zf, side)
        base = body.point(np.full(n, p["t"]), th)
        base[:, 1] -= side * 0.0015
        a = np.radians(p["down"] + (p.get("a0", -18) + p.get("fan", 70) * s))   # rays fan from up-back to down-back
        out = math.radians(p.get("out", 16))
        L = p["len"] * SL * (0.30 + 0.70 * np.exp(-((s - p["peak"]) / p.get("w", 0.38)) ** 2))
        d = np.stack([-np.cos(a) * math.cos(out), np.full(n, side * math.sin(out)), -np.sin(a)], -1)
        rays = d * L[:, None]
        bdir = np.gradient(base, axis=0)
        nrm = np.cross(bdir, rays)
        nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True) + 1e-12
        fin_mesh_var(mb, base, rays, nrm, R_PECT, nr, np.full(n, p.get("notch", 0.025)), 0.010, 0.0022 * tk, 0.0004 * tk)
    v = F["pelv"]
    nr = v["rays"]
    n = nr * 3 + 1
    s = np.linspace(0, 1, n)
    for side in (1, -1):
        th = -math.pi / 2 + side * (0.10 + 0.30 * s)
        base = body.point(np.full(n, v["t"]) + 0.02 * s, th)
        base[:, 2] += 0.0015
        a = np.radians(28 + 30 * s)
        d = np.stack([-np.cos(a), np.full(n, side * 0.35), -np.sin(a)], -1)
        d /= np.linalg.norm(d, axis=-1, keepdims=True)
        L = v["len"] * SL * (1.0 - 0.55 * s ** 1.3)
        rays = d * L[:, None]
        bdir = np.gradient(base, axis=0)
        nrm = np.cross(bdir, rays)
        nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True) + 1e-12
        fin_mesh_var(mb, base, rays, nrm, R_PELV, nr, np.full(n, 0.03), 0.012, 0.002 * tk, 0.0004 * tk)


def build_teeth(mb, body, sp):
    """Barracuda dentition seen with the mouth shut: an uneven row of blade-like teeth along
    each lip, the front canines of both jaws much longer. Opaque, body slot."""
    td = sp.get("teeth")
    if not td:
        return
    SL = body.SL
    fs = sp.get("feat", 1.0)
    (t0, z0), (t1, z1) = sp["mouth"]
    rng = np.random.default_rng(sp["seed"] + 77)
    u0, v0, u1, v1 = R_TEETH
    K, RINGS = 7, 5
    for side in (1, -1):
        for jaw in (1, -1):                               # 1 upper row points down, -1 lower row points up
            n = td["n"] if jaw > 0 else td["n"] - 4
            ts = np.linspace(td["t"][0] + (0.0 if jaw < 0 else 0.012), td["t"][1] * (1.0 if jaw > 0 else 0.85), n)
            ts = ts + rng.uniform(-0.0025, 0.0025, n)
            tf = 0.036 if jaw < 0 else 0.046                # where the canines stand
            for t in ts:
                f = np.clip((t - t0) / (t1 - t0), 0, 1)
                z = (z0 + (z1 - z0) * f) * SL + jaw * (0.0010 if jaw > 0 else 0.0007) * fs
                th = body.theta_for(np.array([t]), body.zfrac(np.array([t]), np.array([z])), side)
                P = body.point(np.array([t]), th)[0]
                big = math.exp(-((t - tf) / 0.012) ** 2)
                L = (td["small"][0] + (td["fang"][0] - td["small"][0]) * big) * rng.uniform(0.7, 1.15)
                r = (td["small"][1] + (td["fang"][1] - td["small"][1]) * big) * rng.uniform(0.85, 1.1)
                if rng.random() < 0.12 and big < 0.3:
                    L *= 0.45                               # broken / replacement tooth
                out = 0.30 if jaw > 0 else 0.22
                d = np.array([-0.18 * jaw + rng.normal(0, 0.06), side * out, -jaw * 1.0])
                d /= np.linalg.norm(d)
                bend = np.array([-1.0, 0, 0])                # tips hook backwards (into the throat)
                bend -= d * (bend @ d)
                bend /= np.linalg.norm(bend) + 1e-9
                w = np.cross(d, bend)
                w /= np.linalg.norm(w) + 1e-9
                root = P - d * L * (0.45 if jaw > 0 else 0.25) - np.array([0, side, 0]) * r * (0.6 if jaw > 0 else 1.2)
                verts, uvs = [], []
                for k in range(RINGS):
                    a = k / (RINGS - 1)
                    c = root + d * L * a + bend * L * 0.18 * a * a
                    rad = r * (1 - a) ** 0.85
                    for j in range(K):
                        phi = math.tau * j / K
                        verts.append(c + bend * rad * math.cos(phi) + w * rad * 0.55 * math.sin(phi))
                tip = root + d * L * 1.04 + bend * L * 0.19
                base = mb.add_verts(verts + [tip, root])
                it, ir = base + RINGS * K, base + RINGS * K + 1
                for k in range(RINGS - 1):
                    for j in range(K):
                        a_, b_ = base + k * K + j, base + k * K + (j + 1) % K
                        c_, d_ = base + (k + 1) * K + (j + 1) % K, base + (k + 1) * K + j
                        ua, ub = u0 + (u1 - u0) * j / K, u0 + (u1 - u0) * (j + 1) / K
                        va, vb = v0 + (v1 - v0) * k / RINGS, v0 + (v1 - v0) * (k + 1) / RINGS
                        mb.face((a_, b_, c_, d_), ((ua, va), (ub, va), (ub, vb), (ua, vb)), 0)
                for j in range(K):
                    a_, b_ = base + (RINGS - 1) * K + j, base + (RINGS - 1) * K + (j + 1) % K
                    ua, ub = u0 + (u1 - u0) * j / K, u0 + (u1 - u0) * (j + 1) / K
                    mb.face((a_, b_, it), ((ua, v1 - 0.001), (ub, v1 - 0.001), ((ua + ub) / 2, v1 - 0.0005)), 0)
                    a_, b_ = base + j, base + (j + 1) % K
                    mb.face((b_, a_, ir), ((ub, v0 + 0.0005), (ua, v0 + 0.0005), ((ua + ub) / 2, v0 + 0.0005)), 0)


def fin_mesh_var(mb, base, rays, nrm, rect, nrays, notch_arr, pleat, th_root, th_tip):
    """fin_mesh with a notch depth per base row."""
    n = len(base)
    s = np.linspace(0, 1, n)
    ph = s * nrays
    dr = np.abs(ph - np.floor(ph) - 0.5) * 2
    k = np.floor(ph).astype(int)
    jitter = 0.75 + 0.5 * ((k * 7919 + 13) % 97) / 96.0       # each gap a bit different
    scale = 1 - notch_arr * jitter * dr ** 2.2
    fin_mesh(mb, base, rays * scale[:, None], nrm, rect, nrays, 0.0, pleat, th_root, th_tip)


# ====================================================================== painting

PALETTES = {
    "Fish_Snapper_A": dict(
        stops=[(-1.0, (0.93, 0.86, 0.84)), (-0.55, (0.92, 0.74, 0.70)), (-0.1, (0.86, 0.50, 0.46)),
               (0.35, (0.78, 0.34, 0.31)), (0.8, (0.66, 0.22, 0.21)), (1.0, (0.58, 0.18, 0.18))],
        head=(0.74, 0.30, 0.28), iris=(0.78, 0.14, 0.08), fin=(0.86, 0.40, 0.34), fin_ray=(0.70, 0.24, 0.20),
        fin_margin=(0.40, 0.12, 0.11), pect=(0.94, 0.66, 0.58), metal=0.30, rough=0.28, sheen=0.35,
    ),
    "Fish_Parrot_A": dict(
        stops=[(-1.0, (0.50, 0.72, 0.66)), (-0.4, (0.26, 0.60, 0.52)), (0.3, (0.16, 0.50, 0.44)),
               (1.0, (0.10, 0.38, 0.36))],
        head=(0.16, 0.52, 0.47), iris=(0.88, 0.55, 0.15), fin=(0.24, 0.52, 0.54), fin_ray=(0.16, 0.40, 0.48),
        fin_margin=(0.22, 0.38, 0.70), pect=(0.86, 0.58, 0.44), metal=0.03, rough=0.32, sheen=0.08,
        scale_edge=(0.86, 0.52, 0.40), stripe=(0.88, 0.56, 0.42), beak=(0.74, 0.84, 0.80),
    ),
    "Fish_Mackerel_A": dict(
        stops=[(-1.0, (0.95, 0.95, 0.94)), (-0.3, (0.86, 0.88, 0.89)), (0.15, (0.70, 0.76, 0.78)),
               (0.32, (0.16, 0.42, 0.45)), (1.0, (0.08, 0.28, 0.34))],
        head=(0.30, 0.45, 0.48), iris=(0.45, 0.42, 0.30), fin=(0.62, 0.64, 0.60), fin_ray=(0.40, 0.42, 0.40),
        fin_margin=(0.30, 0.32, 0.30), pect=(0.55, 0.60, 0.62), metal=0.0, rough=0.22, sheen=0.3,
        bar=(0.02, 0.04, 0.06), finlet=(0.80, 0.76, 0.48),
    ),
    "Fish_Barracuda_A": dict(
        stops=[(-1.0, (0.96, 0.96, 0.95)), (-0.45, (0.90, 0.91, 0.91)), (0.0, (0.76, 0.79, 0.80)),
               (0.32, (0.50, 0.56, 0.58)), (0.62, (0.27, 0.33, 0.35)), (1.0, (0.17, 0.22, 0.24))],
        head=(0.42, 0.47, 0.48), iris=(0.82, 0.78, 0.58), fin=(0.36, 0.37, 0.41), fin_ray=(0.22, 0.23, 0.27),
        fin_margin=(0.14, 0.14, 0.17), pect=(0.50, 0.53, 0.54), metal=0.05, rough=0.22, sheen=0.10,
        bar=(0.11, 0.14, 0.17), spot=(0.025, 0.028, 0.035), tip=(0.93, 0.93, 0.91),
    ),
    "Fish_Grouper_A": dict(
        stops=[(-1.0, (0.80, 0.75, 0.62)), (-0.45, (0.66, 0.59, 0.45)), (0.1, (0.50, 0.42, 0.31)),
               (0.6, (0.38, 0.31, 0.22)), (1.0, (0.30, 0.24, 0.17))],
        head=(0.44, 0.37, 0.27), iris=(0.62, 0.50, 0.26), fin=(0.42, 0.35, 0.25), fin_ray=(0.30, 0.24, 0.17),
        fin_margin=(0.18, 0.14, 0.10), pect=(0.52, 0.43, 0.30), metal=0.02, rough=0.42, sheen=0.04,
        blotch=(0.21, 0.16, 0.11), spot=(0.11, 0.085, 0.065), pale=(0.86, 0.82, 0.70),
    ),
    "Fish_Lionfish_A": dict(
        stops=[(-1.0, (0.96, 0.92, 0.87)), (0.0, (0.93, 0.86, 0.80)), (1.0, (0.86, 0.74, 0.68))],
        head=(0.90, 0.80, 0.74), iris=(0.72, 0.24, 0.12), fin=(0.94, 0.91, 0.87), fin_ray=(0.56, 0.14, 0.10),
        fin_margin=(0.60, 0.22, 0.16), pect=(0.86, 0.70, 0.62), metal=0.0, rough=0.36, sheen=0.03,
        band=(0.46, 0.11, 0.07), thin=(0.30, 0.07, 0.05), spot=(0.20, 0.06, 0.05), memb_a=0.30,
    ),
}


def ramp(x, stops):
    xs = np.array([s[0] for s in stops])
    out = np.zeros(x.shape + (3,), np.float32)
    for ch in range(3):
        out[..., ch] = np.interp(x, xs, [s[1][ch] for s in stops])
    return out


def scale_field(X, Y, sx, seed):
    """Overlapping fish scales in surface coordinates (metres): X back along the body,
    Y around it. Returns height (0..1), edge mask, per-scale random value."""
    sy = sx * 0.86
    R = sx * 0.80
    best = np.full(X.shape, np.inf, np.float32)
    h = np.zeros(X.shape, np.float32)
    edge = np.zeros(X.shape, np.float32)
    rid = np.zeros(X.shape, np.float32)
    j0 = np.floor(Y / sy).astype(np.int64)
    for dj in (-1, 0, 1):
        j = j0 + dj
        off = (j % 2) * 0.5 * sx
        cy = (j + 0.5) * sy
        i0 = np.floor((X - off) / sx).astype(np.int64)
        for di in (-1, 0, 1, 2):
            i = i0 + di
            cx = i * sx + off + (hash2(i, j, seed + 5) - 0.5) * sx * 0.22
            cyj = cy + (hash2(i, j, seed + 9) - 0.5) * sy * 0.22
            ux = (X - cx) / R
            uy = (Y - cyj) / (R * 0.97)
            d = np.sqrt(ux * ux + uy * uy)
            take = (d < 1.0) & (cx < best)
            if not take.any():
                continue
            best = np.where(take, cx, best)
            exposed = np.clip((ux + 0.25) / 1.25, 0, 1)
            hh = (0.30 + 0.70 * exposed) * smooth(1.0, 0.90, d)
            ang = np.arctan2(uy, ux + 1.0)
            circ = 0.05 * np.sin(d * 46.0) * (ux > -0.3) + 0.04 * np.sin(ang * 22.0) * smooth(0.3, 0.9, d) * (ux > 0.2)
            h = np.where(take, hh + circ, h)
            edge = np.where(take, smooth(0.72, 0.97, d) * (ux > -0.1), edge)
            rid = np.where(take, hash2(i, j, seed), rid)
    return np.clip(h, 0, 1.2), edge, rid


def paint_body(body, sp, pal, size):
    u0, v0, u1, v1 = R_BODY
    W = int(size * (u1 - u0))
    H = int(size * (v1 - v0))
    t = (np.arange(W) + 0.5) / W
    v = (np.arange(H) + 0.5) / H
    T, V = np.meshgrid(t, v, indexing="xy")          # (H, W)
    TH = -math.pi / 2 + V * math.tau
    P = body.point(T, TH)
    SL = body.SL
    zf = body.zfrac(T, P[..., 2])
    zn = np.clip(zf, -1, 1)
    seed = sp["seed"]
    noise_l = fbm((H, W), [60, 25], seed, wrap=False)
    noise_m = fbm((H, W), [10, 4], seed + 1)
    noise_f = fbm((H, W), [1.5], seed + 2)

    col = ramp(zn + 0.06 * noise_l, pal["stops"])
    rough = np.full((H, W), pal["rough"], np.float32)
    metal = np.full((H, W), pal["metal"], np.float32)
    height = np.full((H, W), 0.5, np.float32)

    # scales (none on the head in front of the gill cover)
    X = T * SL
    Yc = V * body.perimeter(T)
    sh, sedge, srid = scale_field(X, Yc, SL * sp["scale"], seed)
    gill = body.gill_t(zn)
    on_body = smooth(-0.004, 0.012, T - gill) * smooth(1.0, 0.975, T)
    k = sp["scale_h"]
    height = height + (sh - 0.5) * 0.9 * k * on_body
    col = col * (1 + ((srid - 0.5) * 0.10 * on_body)[..., None])                 # per-scale tint
    col = col * (1 - (sedge * 0.10 * k * on_body)[..., None])
    col = col * (1 + 0.05 * noise_m[..., None])
    rough = rough + 0.06 * sedge * on_body - 0.04 * noise_m - 0.10 * srid * on_body          # scales glint one by one
    metal = metal + pal.get("sheen", 0.12) * smooth(0.5, 1.0, srid) * on_body * smooth(0.9, 0.0, zn)

    # lateral line: follows the back, a row of pored scales
    lz0, lz1 = sp["lateral"]
    lz = lz0 + (lz1 - lz0) * np.clip((T - gill) / (1 - gill), 0, 1)
    lmask = smooth(0.035, 0.012, np.abs(zn - lz)) * smooth(-0.002, 0.02, T - gill) * smooth(0.99, 0.95, T)
    pores = smooth(0.35, 0.15, np.abs(((X / (SL * sp["scale"])) % 1.0) - 0.5))
    col = mix(col, col * 0.72, lmask * 0.55)
    height = height - lmask * pores * 0.35

    # head: smooth skin, gill-cover crease, pre-opercle line
    head = smooth(0.01, -0.01, T - gill)
    col = mix(col, mix(col, np.array(pal["head"]), 0.35), head * smooth(-0.6, -0.2, zn))
    crease = smooth(0.0035, 0.0, np.abs(T - gill)) * smooth(0.95, 0.75, np.abs(zn))
    col = col * (1 - 0.45 * crease[..., None])
    height = height - crease * 0.5
    pre = smooth(0.003, 0.0, np.abs(T - (gill - 0.06 - 0.02 * zn))) * smooth(0.3, -0.2, zn) * smooth(-0.95, -0.7, zn)
    col = col * (1 - 0.15 * pre[..., None])
    height = height - pre * 0.25
    rough = rough - head * 0.06                                                                  # slimy head
    eye_t0, eye_z0, eye_r0 = sp["eye"]
    for side in (1, -1):
        for k, dt in enumerate((0.42, 0.58)):
            nc = body.point(eye_t0 * dt, body.theta_for(eye_t0 * dt, eye_z0 * 0.92, side))
            dn = np.linalg.norm(P - nc, axis=-1) / (eye_r0 * SL * 0.16)
            nost = smooth(1.0, 0.4, dn)
            col = col * (1 - 0.55 * nost[..., None])
            height = height - nost * 0.35
    pores = smooth(0.55, 0.85, noise_f) * head
    height = height - pores * 0.12
    col = mix(col, col * 0.8, smooth(0.2, 0.9, zn) * head * 0.35)

    # mouth
    (t0, z0), (t1, z1) = sp["mouth"]
    a = np.array([t0 * SL, z0 * SL])
    b = np.array([t1 * SL, z1 * SL])
    q = np.stack([T * SL, P[..., 2]], -1)
    ab = b - a
    hh = np.clip(((q - a) @ ab) / (ab @ ab), 0, 1)
    md = np.linalg.norm(q - (a + hh[..., None] * ab), axis=-1)
    fs = sp.get("feat", 1.0)
    lips = smooth(0.006 * fs, 0.0015 * fs, md) * (T < t1 + 0.02)
    col = mix(col, col * 0.85 + 0.08, lips * 0.35)
    col = col * (1 - 0.75 * smooth(0.0014 * fs, 0.0, md)[..., None] * (T < t1 + 0.012)[..., None])
    if sp["beak"] > 0:
        beak = smooth(sp["beak"] + 0.006, sp["beak"], T)
        col = mix(col, np.array(pal["beak"]) * (0.92 + 0.08 * noise_m[..., None]), beak)
        rough = np.where(beak > 0.5, 0.45, rough)
        col = col * (1 - 0.6 * smooth(0.0016, 0.0, md)[..., None])

    # species patterns
    name = sp["_name"]
    if name == "Fish_Snapper_A":
        # faint darker spots along oblique scale rows above the lateral line
        rows = np.sin((X / (SL * sp["scale"]) * 0.5 + Yc / (SL * sp["scale"]) * 0.9) * math.pi)
        spot = smooth(0.6, 0.95, rows) * smooth(0.2, 0.5, zn) * on_body
        col = col * (1 - 0.10 * spot[..., None])
        col = mix(col, np.array([0.98, 0.70, 0.62]), smooth(0.1, -0.5, zn) * 0.25 * (0.5 + 0.5 * noise_l))
    elif name == "Fish_Parrot_A":
        pe = smooth(0.86, 0.97, sedge) * (0.35 + 0.4 * srid)
        col = mix(col, np.array(pal["scale_edge"]) * (0.85 + 0.15 * noise_m[..., None]), pe * on_body)
        # face: orange stripe from the mouth over the eye and one below the eye
        eye_t, eye_z, _ = sp["eye"]
        for dz, w in ((0.30, 0.10), (-0.32, 0.09)):
            line_z = (eye_z + dz) + (T - eye_t) * (-1.2 if dz > 0 else 1.6)
            stripe = smooth(w, w * 0.4, np.abs(zn - line_z)) * smooth(0.30, 0.20, T) * smooth(0.01, 0.04, T)
            col = mix(col, np.array(pal["stripe"]), stripe * 0.7)
        col = mix(col, np.array([0.30, 0.78, 0.72]), smooth(-0.5, -1.0, zn) * 0.4)
    elif name == "Fish_Mackerel_A":
        period = SL * 0.034
        f = X / period + 0.9 * noise_l + 0.35 * np.sin(zn * 9.0 + noise_m)
        d = np.abs((f % 1.0) - 0.5)
        lzl = lz0 + (lz1 - lz0) * np.clip((T - gill) / (1 - gill), 0, 1)
        back = smooth(lzl - 0.02, lzl + 0.06, zn) * smooth(0.15, 0.25, T) * smooth(0.97, 0.9, T)
        bar = smooth(0.20, 0.13, d) * back
        col = mix(col, np.array(pal["bar"]), bar * 0.92)
        # silver flank with pearly hue shifts
        flank = smooth(lzl + 0.02, lzl - 0.15, zn)
        irid = 0.5 + 0.5 * np.sin(noise_l * 3.0 + zn * 4.0)
        tint = mix(np.array([0.95, 0.88, 0.92]), np.array([0.85, 0.95, 0.96]), irid)
        col = mix(col, col * tint, flank * 0.6)
        metal = metal + flank * 0.75 + back * 0.25 * (1 - bar)
        rough = rough - flank * 0.06
        col = mix(col, col * np.array([1.0, 0.92, 0.80]), smooth(-0.2, -0.55, zn) * smooth(-0.9, -0.6, zn) * 0.35)
    elif name == "Fish_Barracuda_A":
        # 18-23 dark oblique bars on the upper flank, uneven, soft-edged, fading toward the tail
        period = SL * 0.031
        lzl = lz0 + (lz1 - lz0) * np.clip((T - gill) / (1 - gill), 0, 1)
        f = (X + 0.30 * (zn - lzl) * SL * 0.07) / period + 0.18 * noise_l + 0.04 * noise_m
        k = np.floor(f)
        d = np.abs((f % 1.0) - 0.5)
        wbar = 0.24 + 0.08 * hash2(k.astype(np.int64), np.zeros_like(k, np.int64), seed)
        strength = 0.55 + 0.45 * hash2(k.astype(np.int64), np.ones_like(k, np.int64), seed + 3)
        back = smooth(lzl - 0.10, lzl + 0.12, zn) * smooth(0.95, 0.55, zn)
        back = back * smooth(0.30, 0.36, T) * smooth(0.90, 0.78, T)
        bar = smooth(wbar, wbar * 0.30, d) * back * strength
        col = mix(col, np.array(pal["bar"]), bar * 0.62)
        # silver flank: brushed-steel sheen with faint pearl hue shifts
        flank = smooth(lzl + 0.12, lzl - 0.25, zn) * smooth(-0.95, -0.55, zn)
        irid = 0.5 + 0.5 * np.sin(noise_l * 2.5 + zn * 3.0 + X * 9.0)
        tint = mix(np.array([0.97, 0.93, 0.97]), np.array([0.90, 0.97, 0.98]), irid)
        col = mix(col, col * tint, flank * 0.5)
        metal = metal + flank * 0.70 + (1 - flank) * 0.18 * smooth(-0.3, 0.6, zn) * (1 - bar)
        rough = rough - flank * 0.05
        # a few inky blotches scattered on the lower rear flank
        cell = SL * 0.055
        ci = np.floor(X / cell).astype(np.int64)
        cj = np.floor(Yc / cell).astype(np.int64)
        spots = np.zeros_like(X, np.float32)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                ii, jj = ci + di, cj + dj
                keep = hash2(ii, jj, seed + 11) < 0.33
                cx = (ii + hash2(ii, jj, seed + 12)) * cell
                cy = (jj + hash2(ii, jj, seed + 13)) * cell
                rr = cell * (0.10 + 0.14 * hash2(ii, jj, seed + 14))
                dd = np.sqrt(((X - cx) / 1.4) ** 2 + (Yc - cy) ** 2) / rr
                spots = np.maximum(spots, keep * smooth(1.0, 0.6, dd + 0.25 * noise_f))
        zone = smooth(0.48, 0.60, T) * smooth(0.95, 0.88, T) * smooth(-0.85, -0.6, zn) * smooth(0.05, -0.15, zn)
        col = mix(col, np.array(pal["spot"]), spots * zone * 0.9)
        metal = metal * (1 - spots * zone)
        # dusky snout and lower-jaw tip
        col = mix(col, col * 0.7, smooth(0.06, 0.0, T) * 0.6)
    elif name == "Fish_Grouper_A":
        # marbling: large irregular dark blotches in loose vertical rows, pale net between them
        bl = fbm((H, W), [26, 11], seed + 21)
        rows = np.sin(X / (SL * 0.11) * math.tau + 1.2 * noise_l) * 0.5 + 0.5
        blot = smooth(0.15, 0.75, bl + 0.55 * rows - 0.35) * smooth(-0.9, -0.4, zn) * smooth(0.02, 0.10, T)
        col = mix(col, np.array(pal["blotch"]) * (0.9 + 0.2 * noise_m[..., None]), blot * 0.75)
        net = smooth(0.08, 0.0, np.abs(bl + 0.55 * rows - 0.42)) * smooth(-0.9, -0.3, zn)
        col = mix(col, mix(col, np.array(pal["pale"]), 0.5), net * 0.35)
        # small dark spots everywhere on the body and head, a few pale ones on the back
        cell = SL * 0.022
        ci = np.floor(X / cell).astype(np.int64)
        cj = np.floor(Yc / cell).astype(np.int64)
        spots = np.zeros_like(X, np.float32)
        pales = np.zeros_like(X, np.float32)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                ii, jj = ci + di, cj + dj
                cx = (ii + hash2(ii, jj, seed + 12)) * cell
                cy = (jj + hash2(ii, jj, seed + 13)) * cell
                rr = cell * (0.16 + 0.12 * hash2(ii, jj, seed + 14))
                dd = np.sqrt((X - cx) ** 2 + (Yc - cy) ** 2) / rr
                kind = hash2(ii, jj, seed + 11)
                spots = np.maximum(spots, (kind < 0.62) * smooth(1.0, 0.55, dd + 0.2 * noise_f))
                pales = np.maximum(pales, (kind > 0.92) * smooth(1.0, 0.55, dd + 0.2 * noise_f))
        on = smooth(-0.85, -0.55, zn)
        col = mix(col, np.array(pal["spot"]), spots * on * 0.70)
        col = mix(col, np.array(pal["pale"]), pales * smooth(-0.1, 0.4, zn) * 0.45)
        # dark moustache streak from the eye back over the cheek, pale lower lip
        eye_t, eye_z, _ = sp["eye"]
        streak = smooth(0.10, 0.03, np.abs(zn - (eye_z - 0.18) + (T - eye_t) * 0.9)) * smooth(0.10, 0.16, T) * smooth(0.32, 0.26, T)
        col = mix(col, np.array(pal["blotch"]), streak * 0.6)
        col = mix(col, np.array(pal["pale"]) * 0.95, smooth(-0.55, -0.85, zn) * smooth(0.14, 0.04, T) * 0.4)
        rough = rough + 0.05 * spots * on
    elif name == "Fish_Lionfish_A":
        # vertical maroon bands, wide and thin alternating, leaning slightly back, wavy at the edges;
        # on the head they turn around the eye (radiating bars)
        period = SL * 0.085
        lean = (zn + 1) * 0.35 * period
        f = (X + lean) / period + 0.10 * noise_l + 0.06 * noise_m
        d = (f % 1.0)
        wide = smooth(0.06, 0.0, np.abs(d - 0.22) - 0.17)
        thin = smooth(0.035, 0.0, np.abs(d - 0.70) - 0.03)
        hair = smooth(0.02, 0.0, np.abs(d - 0.52) - 0.008) * 0.6 + smooth(0.02, 0.0, np.abs(d - 0.88) - 0.008) * 0.6
        bod = smooth(0.18, 0.24, T) * smooth(-0.98, -0.85, zn)
        col = mix(col, np.array(pal["band"]) * (0.9 + 0.15 * noise_m[..., None]), wide * bod * 0.92)
        col = mix(col, np.array(pal["thin"]), np.maximum(thin, hair) * bod * 0.85)
        eye_t, eye_z, _ = sp["eye"]
        for ec in body.eye_centres()[0]:
            rad = np.linalg.norm(P - ec, axis=-1)
            near = smooth(SL * 0.20, SL * 0.12, rad)
            ang = np.arctan2(P[..., 2] - ec[2], P[..., 0] - ec[0])
            ray = np.abs(np.sin(ang * 4.0 + 0.3 * noise_l))
            headbars = smooth(0.35, 0.15, ray) * smooth(0.25, 0.20, T) * smooth(SL * 0.03, SL * 0.05, rad) * near
            col = mix(col, np.array(pal["band"]), headbars * 0.85)
            col = mix(col, np.array(pal["band"]) * 0.8, smooth(0.06 * SL, 0.02 * SL, np.abs(rad - SL * 0.042)) * 0.7)
        col = mix(col, np.array([0.98, 0.95, 0.92]), smooth(-0.6, -0.95, zn) * 0.35)

    # eyes: cornea, iris, pupil; dark orbit ring
    eyes, er = body.eye_centres()
    for c in eyes:
        d = np.linalg.norm(P - c, axis=-1) / er
        iris = smooth(1.0, 0.92, d)
        pupil = smooth(0.50, 0.44, d)
        ring = smooth(1.25, 1.0, d) * (1 - iris)
        icol = np.array(pal["iris"]) * (0.75 + sp.get("iris_noise", 0.35) * noise_f[..., None]) * (0.65 + 0.35 * smooth(0.95, 0.6, d))[..., None]
        icol = icol * (1 - 0.4 * smooth(0.55, 0.62, d) * smooth(0.75, 0.62, d))[..., None]
        col = mix(col, col * 0.55, ring * 0.6)
        col = mix(col, icol, iris)
        gold = smooth(0.06, 0.0, np.abs(d - 0.56)) * 0.6
        col = mix(col, np.array([0.95, 0.80, 0.45]), gold)
        col = mix(col, np.array([0.01, 0.012, 0.015]), pupil)
        rough = np.where(iris > 0.01, 0.03 + 0.25 * (1 - iris), rough)
        metal = np.where(iris > 0.01, metal * (1 - iris), metal)
        height = np.where(d < 1.2, 0.5 + 0.05 * noise_f * (d > 1.0), height)

    height = height + 0.04 * noise_f
    rough = np.clip(rough + 0.03 * noise_f, 0.02, 1)
    return (u0, v0, W, H), np.clip(col, 0, 1), np.clip(height, 0, 1), rough, np.clip(metal, 0, 1), np.ones((H, W), np.float32)


def paint_fin(rect, size, pal, nrays, spines_frac, kind, seed):
    u0, v0, u1, v1 = rect
    W = max(2, int(round(size * (u1 - u0))))
    H = max(2, int(round(size * (v1 - v0))))
    s = (np.arange(W) + 0.5) / W
    r = (np.arange(H) + 0.5) / H
    S, R = np.meshgrid(s, r, indexing="xy")
    ph = S * nrays
    dr = np.abs(ph - np.floor(ph) - 0.5)                 # 0 on a ray
    spiny = S < spines_frac
    wdt = 0.14 - 0.07 * R
    branch = np.where(spiny, 0.0, 0.20 * smooth(0.45, 1.0, R))
    ray = np.maximum(smooth(wdt, wdt * 0.35, dr) * (branch < 0.02),
                     smooth(wdt * 0.8, wdt * 0.3, np.abs(dr - branch)))
    ray = np.where(spiny, smooth(wdt * 1.3, wdt * 0.4, dr), ray)
    joints = np.where(spiny, 0.0, smooth(0.15, 0.05, (R / 0.045) % 1.0) * smooth(0.15, 0.3, R)) * ray
    noise = fbm((H, W), [6, 2], seed)
    memb = np.array(pal["fin"]) * (1.05 + 0.06 * noise[..., None])
    rc = np.array(pal["fin_ray"])
    if kind == "pect":
        memb = np.array(pal["pect"]) * (1.0 + 0.05 * noise[..., None])
        rc = np.array(pal["pect"]) * 0.8
    if kind == "finlet" and "finlet" in pal:
        memb = np.array(pal["finlet"]) * np.ones((H, W, 1))
    col = mix(memb, rc, ray * 0.8)
    col = col * (1 - 0.35 * joints[..., None])
    margin = smooth(0.80, 0.97, R)
    col = mix(col, np.array(pal["fin_margin"]), margin * (0.55 if kind != "pect" else 0.15))
    col = mix(col, col * 0.85, smooth(0.12, 0.0, R) * 0.6)
    name = pal.get("_name", "")
    if name == "Fish_Parrot_A" and kind in ("dorsal", "anal"):
        band = smooth(0.10, 0.03, np.abs(R - 0.45 - 0.04 * noise))
        col = mix(col, np.array(pal["scale_edge"]), band * 0.6)
    if name == "Fish_Parrot_A" and kind == "caudal":
        lobe = smooth(0.15, 0.05, np.abs(R - (0.55 + 0.25 * np.abs(2 * S - 1))))
        col = mix(col, np.array(pal["scale_edge"]), lobe * 0.55)
    if name == "Fish_Barracuda_A" and kind == "caudal":
        lobe = smooth(0.70, 0.92, R) * smooth(0.55, 0.85, np.abs(2 * S - 1))
        col = mix(col, np.array(pal["tip"]), lobe * 0.85)
        col = mix(col, col * 0.6, smooth(0.5, 0.95, R) * smooth(0.6, 0.2, np.abs(2 * S - 1)) * 0.5)
    if name == "Fish_Barracuda_A" and kind in ("dorsal2", "anal"):
        lobe = smooth(0.62, 0.90, R) * smooth(0.40, 0.08, S)
        col = mix(col, np.array(pal["tip"]), lobe * 0.8)
    if name == "Fish_Grouper_A":
        sp_ = smooth(0.35, 0.15, np.abs(((S * nrays * 1.0) % 1.0) - 0.5) + 0.25 * np.abs(((R * 9 + 0.5 * noise) % 1.0) - 0.5))
        col = mix(col, np.array(pal["spot"]), sp_ * smooth(0.05, 0.2, R) * 0.55)
        if kind in ("caudal", "dorsal", "anal"):
            col = mix(col, np.array(pal["pale"]), smooth(0.90, 0.99, R) * (1 - spiny) * 0.55)
    if name == "Fish_Lionfish_A":
        if kind == "pect":
            bands = smooth(0.25, 0.10, np.abs(((R * 7.5 + 0.3 * noise) % 1.0) - 0.5))
            memb = mix(np.array(pal["pect"]), np.array(pal["band"]), bands * 0.85)
            col = mix(memb, mix(np.array([0.95, 0.92, 0.88]), np.array(pal["band"]), bands), ray)
        else:
            bands = smooth(0.24, 0.12, np.abs(((R * 6.0 + 0.2 * noise) % 1.0) - 0.5))
            raycol = mix(np.array([0.97, 0.94, 0.90]), np.array(pal["fin_ray"]), bands)
            col = mix(col, raycol, np.maximum(ray, spiny * 0.0) * 0.95)
            spots = smooth(0.30, 0.12, np.abs(((R * 8.0 + 0.5 * S * nrays) % 1.0) - 0.5)) * (1 - spiny) * smooth(0.25, 0.08, dr)
            col = mix(col, np.array(pal["spot"]), spots * 0.75)
    if name == "Fish_Snapper_A" and kind == "caudal":
        col = mix(col, np.array([0.30, 0.09, 0.09]), smooth(0.80, 0.99, R) * 0.45)
    height = 0.35 + 0.55 * ray - 0.25 * joints + 0.03 * noise
    rough = 0.38 - 0.08 * ray + 0.03 * noise
    metal = np.zeros((H, W), np.float32)
    memb_a = {"finlet": 0.85, "pect": 0.80, "pelv": 0.75}.get(kind, pal.get("memb_a", 0.62))
    alpha = memb_a + (1 - memb_a) * np.maximum(ray * 0.9, smooth(0.10, 0.0, R))
    alpha = alpha * (0.92 + 0.08 * noise)
    alpha = np.where(spiny, np.maximum(alpha, ray), alpha)
    return (u0, v0, W, H), np.clip(col, 0, 1), np.clip(height, 0, 1), rough, metal, np.clip(alpha, 0.05, 1)


def paint_atlas(body, sp, size):
    pal = dict(PALETTES[sp["_name"]])
    pal["_name"] = sp["_name"]
    bc = np.zeros((size, size, 3), np.float32) + 0.5
    hgt = np.full((size, size), 0.5, np.float32)
    rgh = np.full((size, size), 0.4, np.float32)
    met = np.zeros((size, size), np.float32)
    alp = np.ones((size, size), np.float32)
    F = sp["fins"]
    parts = [paint_body(body, sp, pal, size)]
    d = F["dorsal"]
    parts.append(paint_fin(R_DORSAL, size, pal, d["spines"] + d["soft"], d["spines"] / (d["spines"] + d["soft"]), "dorsal", 1))
    a = F["anal"]
    parts.append(paint_fin(R_ANAL, size, pal, a["spines"] + a["soft"], a["spines"] / (a["spines"] + a["soft"]), "anal", 2))
    parts.append(paint_fin(R_CAUDAL, size, pal, F["caudal"]["rays"], 0.0, "caudal", 3))
    parts.append(paint_fin(R_PECT, size, pal, F["pect"]["rays"], 0.0, "pect", 4))
    parts.append(paint_fin(R_PELV, size, pal, F["pelv"]["rays"], 0.12, "pelv", 5))
    if "dorsal2" in F:
        u0, v0, u1, v1 = R_DORSAL2
        d2 = F["dorsal2"]
        if "finlets" in F:
            parts.append(paint_fin((u0, v0, u0 + (u1 - u0) * 0.45, v1), size, pal, d2["soft"], 0.0, "dorsal", 6))
            parts.append(paint_fin((u0 + (u1 - u0) * 0.46, v0, u1, v1), size, pal, 15, 0.0, "finlet", 7))
        else:
            n2 = d2["spines"] + d2["soft"]
            parts.append(paint_fin(R_DORSAL2, size, pal, n2, d2["spines"] / n2, "dorsal2", 6))
    if "teeth" in sp:
        u0, v0, u1, v1 = R_TEETH
        W, H = int(size * (u1 - u0)), max(2, int(round(size * (v1 - v0))))
        r = np.linspace(0, 1, H)[:, None] * np.ones((1, W))
        tc = mix(np.array([0.70, 0.66, 0.56]), np.array([0.95, 0.94, 0.90]), smooth(0.0, 0.6, r))
        parts.append(((u0, v0, W, H), tc, np.full((H, W), 0.5, np.float32), np.full((H, W), 0.22, np.float32),
                      np.zeros((H, W), np.float32), np.ones((H, W), np.float32)))
    for (u0, v0, W, H), c, h, r, m, al in parts:
        x0, y0 = int(round(u0 * size)), int(round(v0 * size))
        x1, y1 = min(size, x0 + W), min(size, y0 + H)
        bc[y0:y1, x0:x1] = c[: y1 - y0, : x1 - x0]
        hgt[y0:y1, x0:x1] = h[: y1 - y0, : x1 - x0]
        rgh[y0:y1, x0:x1] = r[: y1 - y0, : x1 - x0]
        met[y0:y1, x0:x1] = m[: y1 - y0, : x1 - x0]
        alp[y0:y1, x0:x1] = al[: y1 - y0, : x1 - x0]
    return bc, hgt, rgh, met, alp


def to_image(name, arr, noncolor, alpha=None):
    size = arr.shape[0]
    img = bpy.data.images.new(name, size, size, alpha=alpha is not None, float_buffer=noncolor)
    img.colorspace_settings.name = "Non-Color" if noncolor else "sRGB"
    px = np.ones((size, size, 4), np.float32)
    if arr.ndim == 2:
        px[..., :3] = arr[..., None]
    else:
        px[..., :3] = arr
    if alpha is not None:
        px[..., 3] = alpha
        img.alpha_mode = "CHANNEL_PACKED"   # colour must not be multiplied by the fin opacity
    img.pixels.foreach_set(px.ravel())
    img.pack()
    return img


def atlas_material(name, bc, hgt, rgh, met, bump_dist):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")

    def tex(img):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = img
        t.interpolation = "Cubic"
        return t
    tb = tex(bc)
    nt.links.new(tb.outputs["Color"], bs.inputs["Base Color"])
    nt.links.new(tb.outputs["Alpha"], bs.inputs["Alpha"])
    nt.links.new(tex(rgh).outputs["Color"], bs.inputs["Roughness"])
    nt.links.new(tex(met).outputs["Color"], bs.inputs["Metallic"])
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Distance"].default_value = bump_dist
    b.inputs["Strength"].default_value = 1.0
    nt.links.new(tex(hgt).outputs["Color"], b.inputs["Height"])
    nt.links.new(b.outputs["Normal"], bs.inputs["Normal"])
    return m


def build(name, out, tex):
    reset_scene()
    sp = dict(SPECIES[name])
    sp["_name"] = name
    body = Body(sp)
    mb = MeshBuilder()
    build_body(mb, body)
    build_fins(mb, body, sp)
    build_teeth(mb, body, sp)
    bc, hgt, rgh, met, alp = paint_atlas(body, sp, tex)
    imgs = [to_image(name + "_bc", bc, False, alp), to_image(name + "_h", hgt, True),
            to_image(name + "_r", rgh, True), to_image(name + "_m", met, True)]
    mat = atlas_material(name + "_body", *imgs, 0.0006)
    fin = atlas_material(name + "_fins", *imgs, 0.0)  # flat: mirrored fin faces share UVs, rays are geometry
    o = mb.build(name.lower(), [mat, fin])
    weld(o, 1e-6)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    SL = sp["SL"]
    total = SL * (1 + sp["fins"]["caudal"]["len"])
    return export_asset(name, "Fauna", out_root=out, tex=tex, collision="hull", origin="centre",
                        material="M_Fish", nanite=False, uv="keep", ao_distance=0.03, alpha=True, two_sided=True, preview_style="underwater",
                        slots=["Body", "Fins"],
                        notes=f"Рыба {total * 100:.0f} см (без хвоста {SL * 100:.0f} см), нос вдоль +X, центр — середина. "
                              + sp.get("note", "") +
                              "Реалистичная версия T24: чешуя, лучи плавников, глаз с роговицей — в нормалях и геометрии. "
                              "Два слота материала: 0 Body — M_Fish (непрозрачный, слабое подповерхностное рассеяние, альфа BC = 1); "
                              "1 Fins — M_FishFin: двусторонний, полупрозрачный по альфе BC (лучи плотные, перепонка ~40 %), "
                              "лучше Masked + Dither или Translucent с подповерхностным рассеянием. "
                              "Плавание — синус-изгиб в WPO по X, амплитуда растёт к хвосту.")


BUILDERS = {n: (lambda out, tex, n=n: build(n, out, tex)) for n in SPECIES}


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
