"""Tiny numpy-only stand-in for the few scipy.signal calls tools/make_sounds.py uses
(lfilter, sosfilt, butter, fftconvolve), so the sound library builds without scipy."""
import numpy as np


def lfilter(b, a, x, zi=None):
    b = np.asarray(b, np.float64); a = np.asarray(a, np.float64)
    b = b / a[0]; a = a / a[0]
    m = max(len(a), len(b))
    b = np.pad(b, (0, m - len(b))); a = np.pad(a, (0, m - len(a)))
    x = np.asarray(x, np.float64); y = np.empty_like(x)
    z = np.zeros(m - 1) if zi is None else np.array(zi, np.float64)
    bl = b.tolist(); al = a.tolist(); zl = z.tolist(); k = m - 1
    for i, xi in enumerate(x.tolist()):
        yi = bl[0] * xi + (zl[0] if k else 0.0)
        for j in range(k - 1):
            zl[j] = bl[j + 1] * xi - al[j + 1] * yi + zl[j + 1]
        if k:
            zl[k - 1] = bl[k] * xi - al[k] * yi
        y[i] = yi
    return (y, np.array(zl)) if zi is not None else y


def sosfilt(sos, x):
    for b, a in sos:
        x = lfilter(b, a, x)
    return x


def _bilinear_zpk(z, p, k, fs):
    fs2 = 2.0 * fs
    zd = [(fs2 + zz) / (fs2 - zz) for zz in z]
    pd = [(fs2 + pp) / (fs2 - pp) for pp in p]
    zd += [-1.0] * (len(p) - len(z))
    kd = k * np.real(np.prod([fs2 - zz for zz in z]) / np.prod([fs2 - pp for pp in p]))
    return zd, pd, kd


def _pairs(roots):
    roots = list(roots); out = []
    cplx = [r for r in roots if np.imag(r) > 1e-9]
    real = sorted([r for r in roots if abs(np.imag(r)) <= 1e-9], key=lambda r: np.real(r))
    for r in cplx:
        out.append([r, np.conj(r)])
    while real:
        out.append(real[:2]); real = real[2:]
    return out


def butter(order, f, kind='lowpass', fs=2.0, output='sos'):
    p0 = [np.exp(1j * np.pi * (2 * k + order - 1) / (2 * order)) for k in range(1, order + 1)]
    warp = lambda ff: 2.0 * fs * np.tan(np.pi * ff / fs)
    if kind == 'lowpass':
        wc = warp(f); z = []; p = [wc * pp for pp in p0]; k = wc ** order
    elif kind == 'highpass':
        wc = warp(f); z = [0.0] * order; p = [wc / pp for pp in p0]; k = 1.0
    else:  # bandpass
        lo, hi = warp(f[0]), warp(f[1]); bw = hi - lo; w0 = np.sqrt(lo * hi)
        p = []
        for pp in p0:
            s = pp * bw / 2.0; d = np.sqrt(s * s - w0 * w0 + 0j)
            p += [s + d, s - d]
        z = [0.0] * order; k = bw ** order
    zd, pd, kd = _bilinear_zpk(z, p, k, fs)
    zp, pp = _pairs(zd), _pairs(pd)
    while len(zp) < len(pp):
        zp.append([])
    sos = []
    for i, (zz, ppp) in enumerate(zip(zp, pp)):
        b = np.real(np.poly(zz)) if zz else np.array([1.0])
        a = np.real(np.poly(ppp))
        sos.append((b * (kd if i == 0 else 1.0), a))
    return sos


def fftconvolve(x, h):
    n = len(x) + len(h) - 1
    m = 1 << (n - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(x, m) * np.fft.rfft(h, m), m)[:n]
