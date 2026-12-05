"""T57: tileable ocean textures for the Water-plugin ocean (T53).

Everything is computed from an ocean wave spectrum (Phillips with a directional
spread), so every texture tiles seamlessly by construction (periodic FFT).

Outputs into SourceArt/Textures/Water/:
  T_Ocean_Normal_Swell_N.png  2048, DirectX normal, patch 48 m   (long waves)
  T_Ocean_Normal_Chop_N.png   2048, DirectX normal, patch 7 m    (wind ripples)
  T_Ocean_Foam_M.png          2048, R = whitecap crests (Jacobian of choppy waves),
                                    G = lacy shore foam (cellular), B = fine bubbles
  T_Ocean_Caustics_FB.png     2048 flipbook 4x4 (16 frames, 512 each, loops in time)
  preview.png

Usage: python3 -I make_ocean_textures.py <out_dir>
"""
import os
import sys
import numpy as np
from PIL import Image

G = 9.81
RNG = np.random.default_rng(57)


def spectrum(n, patch_m, wind_ms, wind_dir_deg, small_cut_m, spread_pow=2.0):
    k1 = 2 * np.pi * np.fft.fftfreq(n, d=patch_m / n)
    kx, ky = np.meshgrid(k1, k1, indexing="xy")
    k = np.sqrt(kx ** 2 + ky ** 2)
    k[0, 0] = 1e-6
    L = wind_ms ** 2 / G
    wd = np.radians(wind_dir_deg)
    cos_t = (kx * np.cos(wd) + ky * np.sin(wd)) / k
    directional = np.abs(cos_t) ** spread_pow
    directional = np.where(cos_t < 0, directional * 0.35, directional)  # few waves against the wind
    ph = np.exp(-1.0 / (k * L) ** 2) / k ** 4 * directional * np.exp(-(k * small_cut_m) ** 2)
    ph[0, 0] = 0
    return kx, ky, k, ph


def height_field(n, patch_m, wind_ms, wind_dir, small_cut, t=0.0, seed=0):
    kx, ky, k, ph = spectrum(n, patch_m, wind_ms, wind_dir, small_cut)
    rng = np.random.default_rng(seed)
    xi = (rng.normal(size=(n, n)) + 1j * rng.normal(size=(n, n))) / np.sqrt(2)
    h0 = xi * np.sqrt(ph / 2)
    # Hermitian partner for a real field; time-periodic dispersion so loops repeat
    h0m = np.conj(np.roll(np.flip(h0), 1, axis=(0, 1)))
    w = np.sqrt(G * k)
    return kx, ky, k, h0, h0m, w


def normalise_slope(field, target_rms):
    """Scale the spectrum so the RMS surface slope equals target_rms (spectrum is unitless)."""
    kx, ky, k, h0, h0m, w = field
    _, dx, dy, _, _ = eval_fields(kx, ky, k, h0, h0m, w, 0.0)
    f = target_rms / np.sqrt((dx ** 2 + dy ** 2).mean())
    return kx, ky, k, h0 * f, h0m * f, w


def eval_fields(kx, ky, k, h0, h0m, w, t):
    ht = h0 * np.exp(1j * w * t) + h0m * np.exp(-1j * w * t)
    h = np.real(np.fft.ifft2(ht))
    dhdx = np.real(np.fft.ifft2(1j * kx * ht))
    dhdy = np.real(np.fft.ifft2(1j * ky * ht))
    # choppy horizontal displacement (Tessendorf) for the Jacobian
    Dx = np.real(np.fft.ifft2(-1j * kx / k * ht))
    Dy = np.real(np.fft.ifft2(-1j * ky / k * ht))
    return h, dhdx, dhdy, Dx, Dy


def normal_png(dhdx, dhdy, strength, path):
    nx, ny, nz = -dhdx * strength, -dhdy * strength, np.ones_like(dhdx)
    inv = 1 / np.sqrt(nx ** 2 + ny ** 2 + nz ** 2)
    nx, ny, nz = nx * inv, ny * inv, nz * inv
    # image row 0 is the top (+V down); field y grows with row index -> DirectX G = +ny here
    rgb = np.stack([nx, ny, nz], -1) * 0.5 + 0.5
    Image.fromarray(np.clip(rgb * 255 + 0.5, 0, 255).astype(np.uint8)).save(path, optimize=True)
    return rgb


def periodic_blur(a, sigma_px):
    n = a.shape[0]
    f = np.fft.fftfreq(n)
    fx, fy = np.meshgrid(f, f)
    return np.real(np.fft.ifft2(np.fft.fft2(a) * np.exp(-2 * (np.pi * sigma_px) ** 2 * (fx ** 2 + fy ** 2))))


def cellular(n, cells, seed):
    """Tileable Worley F2-F1 (lacy foam cell borders)."""
    rng = np.random.default_rng(seed)
    pts = rng.random((cells, cells, 2))
    yy, xx = np.mgrid[0:n, 0:n] / n * cells
    cx, cy = np.floor(xx).astype(int), np.floor(yy).astype(int)
    f1 = np.full((n, n), 9.0)
    f2 = np.full((n, n), 9.0)
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            gx, gy = cx + ox, cy + oy
            p = pts[gy % cells, gx % cells]
            d = np.sqrt((gx + p[..., 0] - xx) ** 2 + (gy + p[..., 1] - yy) ** 2)
            f2 = np.where(d < f1, f1, np.minimum(f2, d))
            f1 = np.minimum(f1, d)
    return f2 - f1


def main(out):
    os.makedirs(out, exist_ok=True)
    N = 2048

    # 1. Swell normal: 48 m patch, 7 m/s wind
    sw = normalise_slope(height_field(N, 48.0, 7.0, 35.0, 0.02, seed=1), 0.09)
    h, dx, dy, Dx, Dy = eval_fields(*sw, t=0.0)
    print("swell rms height m", h.std(), "slope rms", np.sqrt((dx ** 2 + dy ** 2).mean()))
    swell_rgb = normal_png(dx, dy, 1.0, os.path.join(out, "T_Ocean_Normal_Swell_N.png"))

    # 2. Chop normal: 7 m patch, 4 m/s wind, broader spread
    ch = normalise_slope(height_field(N, 7.0, 4.0, 60.0, 0.004, seed=2), 0.13)
    h2, dx2, dy2, Dx2, Dy2 = eval_fields(*ch, t=0.0)
    print("chop slope rms", np.sqrt((dx2 ** 2 + dy2 ** 2).mean()))
    chop_rgb = normal_png(dx2, dy2, 1.0, os.path.join(out, "T_Ocean_Normal_Chop_N.png"))

    # 3. Foam mask
    # Jacobian of the choppy displacement; folding (J small) = breaking crests
    kx, ky, k, h0, h0m, w = sw
    ht = h0 + h0m
    dxx = np.real(np.fft.ifft2(kx * kx / k * ht))
    dyy = np.real(np.fft.ifft2(ky * ky / k * ht))
    dxy = np.real(np.fft.ifft2(kx * ky / k * ht))
    choppy = 1.0 / (np.abs(dxx).std() * 3.2)
    J = (1 + choppy * dxx) * (1 + choppy * dyy) - (choppy * dxy) ** 2
    crest = np.clip((0.55 - J) / 0.55, 0, 1)
    crest = periodic_blur(crest, 2.0)
    crest = np.clip(crest / max(np.percentile(crest, 99.7), 1e-6), 0, 1) ** 0.8
    lace = cellular(N, 22, 3)
    lace = np.clip(1 - lace / 0.12, 0, 1) ** 1.6
    holes = periodic_blur(RNG.random((N, N)), 6.0)
    holes = np.clip((holes - holes.mean()) / holes.std() * 0.5 + 0.6, 0, 1)
    lace = np.clip(periodic_blur(lace, 1.5) * 1.2 * holes, 0, 1)
    bub = periodic_blur(RNG.random((N, N)), 1.2)
    bub = np.clip((bub - bub.mean()) / bub.std() * 0.35 + 0.5, 0, 1)
    foam = np.stack([crest, lace, bub], -1)
    Image.fromarray((foam * 255 + 0.5).astype(np.uint8)).save(os.path.join(out, "T_Ocean_Foam_M.png"), optimize=True)

    # 4. Caustics flipbook: refract parallel sunlight through a small animated patch,
    #    splat onto a floor 1.5 m below (periodic), 16 frames over one loop period.
    S = 512
    cn = 512
    cw = normalise_slope(height_field(cn, 3.0, 2.5, 20.0, 0.05, seed=5), 0.10)
    kx, ky, k, h0, h0m, w = cw
    # quantise angular frequencies so the animation loops exactly over T
    T = 4.0
    w_q = np.round(w * T / (2 * np.pi)) * 2 * np.pi / T
    frames = []
    depth = 1.5
    eta = 1.0 / 1.333
    SS = 3  # rays per pixel per axis
    ry, rx = np.mgrid[0:cn * SS, 0:cn * SS].astype(np.float64) / SS
    for f in range(16):
        t = T * f / 16
        _, gx, gy, _, _ = eval_fields(kx, ky, k, h0, h0m, w_q, t)
        # refraction offset ~ (1 - eta) * slope * depth, in pixels
        gxs = np.kron(gx, np.ones((SS, SS)))
        gys = np.kron(gy, np.ones((SS, SS)))
        gxs = periodic_blur(gxs, SS * 0.5)
        gys = periodic_blur(gys, SS * 0.5)
        scale = (1 - eta) * depth / (3.0 / cn) * 1.0
        tx = np.mod(np.floor(rx + gxs * scale).astype(int), cn)
        ty = np.mod(np.floor(ry + gys * scale).astype(int), cn)
        acc = np.bincount((ty * cn + tx).ravel(), minlength=cn * cn).reshape(cn, cn).astype(np.float64)
        acc = periodic_blur(acc, 1.0)
        frames.append(acc)
    allv = np.concatenate([a.ravel() for a in frames])
    lo, hi = np.percentile(allv, 3), np.percentile(allv, 99.8)
    atlas = np.zeros((S * 4, S * 4), np.uint8)
    for i, a in enumerate(frames):
        v = np.clip((a - lo) / (hi - lo), 0, 1) ** 1.35
        r, c = divmod(i, 4)
        atlas[r * S:(r + 1) * S, c * S:(c + 1) * S] = (v * 255 + 0.5).astype(np.uint8)
    Image.fromarray(atlas, "L").save(os.path.join(out, "T_Ocean_Caustics_FB.png"), optimize=True)

    # 5. Preview: shaded swell+chop under a low sun, foam, caustics frame 0
    def shade(rgb):
        n = rgb * 2 - 1
        L = np.array([0.4, -0.3, 0.86]); L /= np.linalg.norm(L)
        d = np.clip((n * L).sum(-1), 0, 1)
        return d
    pv = np.zeros((1024, 2048, 3), np.uint8)
    a = shade(swell_rgb[:1024, :1024] * 0.5 + chop_rgb[:1024, :1024] * 0.5)
    pv[:, :1024] = (np.stack([a * 0.15, a * 0.55 + 0.1, a * 0.65 + 0.2], -1).clip(0, 1) * 255).astype(np.uint8)
    pv[:512, 1024:1536] = (foam[:512, :512] * 255).astype(np.uint8)
    pv[512:, 1024:1536] = np.repeat(atlas[:512, :512, None], 3, -1)
    tile = np.tile(swell_rgb[::4, ::4], (2, 2, 1))[:1024, :512]
    pv[:, 1536:] = (tile * 255).astype(np.uint8)
    Image.fromarray(pv).save(os.path.join(out, "preview.png"), optimize=True)
    print("done", out)


if __name__ == "__main__":
    main(sys.argv[1])
