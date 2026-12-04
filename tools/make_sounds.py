# Procedural sound effects for Salt Horizon (numpy synthesis -> 16-bit WAV).
import numpy as np, wave, os
SR = 22050
OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "sounds")
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(7)

def save(name, x, sr=SR, gain=0.9, rms_db=None):
    """Write a mono 16-bit WAV. Default: peak-normalize to `gain` (0.9).
    With rms_db: scale to that RMS level (dBFS) but never above peak `gain`
    (used for ambience/music loops so their loudness is comparable)."""
    x = np.asarray(x, np.float64)
    assert np.all(np.isfinite(x)), name
    peak = np.max(np.abs(x)) + 1e-9
    if rms_db is None:
        x = x / peak * gain
    else:
        r = np.sqrt(np.mean(x * x)) + 1e-12
        x = x * min(10.0 ** (rms_db / 20.0) / r, gain / peak)
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((x * 32767).astype(np.int16).tobytes())

def t(d): return np.arange(int(SR * d)) / SR
def noise(d): return rng.standard_normal(int(SR * d))
def lowpass(x, a):  # one-pole, a may vary per sample
    y = np.empty_like(x); acc = 0.0
    a = np.broadcast_to(a, x.shape)
    for i in range(len(x)):
        acc += a[i] * (x[i] - acc); y[i] = acc
    return y
def lp_fast(x, a, passes=1):
    from scipy.signal import lfilter
    if np.ndim(a) > 0:
        return lowpass(x, a) if passes == 1 else lp_fast(lowpass(x, a), a, passes - 1)
    for _ in range(passes):
        x = lfilter([a], [1, -(1 - a)], x)
    return x
def hp(x, a): return x - lp_fast(x, a)
def env(n, att, rel):
    e = np.ones(n); a = int(att * SR); r = int(rel * SR)
    if a: e[:a] = np.linspace(0, 1, a)
    if r: e[-r:] *= np.linspace(1, 0, r) ** 2
    return e
def loopify(x, fade=1.0):
    f = int(fade * SR); y = x[:-f].copy()
    w = np.linspace(0, 1, f)
    y[:f] = x[:f] * w + x[-f:] * (1 - w)
    return y

# ambient loops
d = 12.0; tt = t(d)
swell = 0.55 + 0.45 * (np.sin(2 * np.pi * tt / 6.0) * 0.6 + np.sin(2 * np.pi * tt / 4.0 + 1) * 0.4)
ocean = lp_fast(noise(d), 0.03, 2) * swell + hp(lp_fast(noise(d), 0.25), 0.05) * 0.15 * swell ** 3
save("ocean_loop", loopify(ocean))
wind = lp_fast(noise(d), 0.01, 2) * (0.6 + 0.4 * np.sin(2 * np.pi * tt / 5.0)) + lp_fast(hp(noise(d), 0.3), 0.4) * 0.05
save("wind_loop", loopify(wind))
rain = hp(noise(d), 0.2) * 0.6
drops = np.zeros(len(tt)); idx = rng.integers(0, len(tt) - 200, 900)
for i in idx: drops[i:i + 120] += rng.uniform(0.2, 1) * np.exp(-np.arange(120) / 15) * np.sin(np.arange(120) * rng.uniform(0.6, 1.4))
save("rain_loop", loopify(lp_fast(rain, 0.5) + drops * 0.5))

# one-shots
def burst(d, a, att=0.002, rel=None):
    n = noise(d); return lp_fast(n, a) * env(len(n), att, rel or d * 0.9)
save("splash", burst(0.6, 0.15, 0.005) * np.exp(-t(0.6) * 5) + lp_fast(noise(0.6), 0.05) * np.exp(-t(0.6) * 3) * 0.6)
tc = t(0.25)
save("chop", np.sin(2 * np.pi * 180 * tc * np.exp(-tc * 6)) * np.exp(-tc * 25) + burst(0.25, 0.4) * np.exp(-tc * 40) * 0.8)
save("place", np.sin(2 * np.pi * 120 * tc) * np.exp(-tc * 30) + np.sin(2 * np.pi * 240 * tc) * np.exp(-tc * 40) * 0.5 + burst(0.25, 0.3) * np.exp(-tc * 60) * 0.5)
tp = t(0.18)
save("pickup", np.sin(2 * np.pi * (500 + 900 * tp) * tp) * env(len(tp), 0.005, 0.12))
save("craft", np.concatenate([np.sin(2 * np.pi * 660 * t(0.08)) * env(int(0.08 * SR), 0.003, 0.06), np.sin(2 * np.pi * 880 * t(0.12)) * env(int(0.12 * SR), 0.003, 0.1)]))
tw = t(0.35)
save("throw", lp_fast(noise(0.35), 0.08 + 0.3 * np.sin(np.pi * tw / 0.35)) * np.sin(np.pi * tw / 0.35))
tb = t(0.4)
save("bite", burst(0.4, 0.5) * (np.sin(2 * np.pi * 14 * tb) > 0) * np.exp(-tb * 6) + np.sin(2 * np.pi * 70 * tb) * np.exp(-tb * 10))
save("hit", np.sin(2 * np.pi * 90 * tc) * np.exp(-tc * 20) + burst(0.25, 0.15) * np.exp(-tc * 25))
th = t(0.3)
save("hurt", np.sin(2 * np.pi * (220 - 120 * th) * th) * env(len(th), 0.01, 0.2) + burst(0.3, 0.1) * 0.3)
te = t(0.5)
save("eat", sum(burst(0.5, 0.3) * np.exp(-((te - c) ** 2) / 0.0008) for c in (0.05, 0.2, 0.35)))
td = t(0.6)
save("drink", sum(np.sin(2 * np.pi * (300 + 200 * np.exp(-(td - c) * 30)) * td) * np.exp(-((td - c) ** 2) / 0.001) for c in (0.08, 0.3, 0.5)))
thn = t(4.0)
thunder = lp_fast(noise(4.0), 0.01, 2) * np.exp(-thn * 0.9) * (1 + 2 * np.exp(-thn * 6)) + lp_fast(noise(4.0), 0.06) * np.exp(-thn * 8) * 0.6
save("thunder", thunder)
tf = t(0.3)
save("plop", np.sin(2 * np.pi * (900 - 2000 * tf) * tf) * np.exp(-tf * 20))
save("click", np.sin(2 * np.pi * 1200 * t(0.04)) * np.exp(-t(0.04) * 120))
tsw = t(0.25)
save("swing", lp_fast(noise(0.25), 0.05 + 0.25 * np.sin(np.pi * tsw / 0.25)) * np.sin(np.pi * tsw / 0.25))
print("ok", sorted(os.listdir(OUT)))
te2 = t(4.0)
base = np.sign(np.sin(2 * np.pi * 38 * te2)) * 0.5 + np.sin(2 * np.pi * 76 * te2) * 0.3
put = (np.sin(2 * np.pi * 9.5 * te2) > 0.2) * 1.0
engine = lp_fast(base * (0.6 + 0.4 * put) + noise(4.0) * 0.15 * put, 0.12, 2)
save("engine_loop", loopify(engine, 0.5))


# =============================================================================
# v15 sound library: footsteps, ambience beds, actions, animals, calm music.
# Every sound uses its own seeded RNG, so it does not depend on generation order.
# Loops are built *circularly*: FFT-shaped noise, wrap-around event placement,
# steady-state (pre-rolled) filtering and circular reverb, so the last sample
# flows into the first one exactly like any other pair of samples - no
# crossfade dip, no doubled events, no click at the seam.
# =============================================================================
from scipy.signal import lfilter, sosfilt, butter, fftconvolve

NYQ = SR / 2.0
LIB = []  # names written by the v15 section (summary printout)


def R(seed): return np.random.default_rng(seed)
def N(d): return int(round(d * SR))
def T(d): return np.arange(N(d)) / SR
def pk(x): return x / (np.max(np.abs(x)) + 1e-12)
def mtof(m): return 440.0 * 2.0 ** ((m - 69) / 12.0)
def smooth(u):
    u = np.clip(u, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


# ---------------------------------------------------------------- filters
def _sos(kind, f, order): return butter(order, f, kind, fs=SR, output='sos')
def _run(x, s, circ):
    if not circ:
        return sosfilt(s, x)
    n = len(x)  # periodic steady state: pre-roll two periods
    return sosfilt(s, np.concatenate([x, x, x]))[2 * n:]
def LP(x, f, order=2, circ=False): return _run(x, _sos('lowpass', min(f, NYQ * 0.95), order), circ)
def HP(x, f, order=2, circ=False): return _run(x, _sos('highpass', f, order), circ)
def BP(x, lo, hi, order=2, circ=False): return _run(x, _sos('bandpass', [lo, min(hi, NYQ * 0.95)], order), circ)

def biquad(kind, f, q):  # RBJ cookbook; 'bp' has 0 dB peak gain
    w = 2.0 * np.pi * min(max(f, 10.0), NYQ * 0.95) / SR
    c = np.cos(w); al = np.sin(w) / (2.0 * q)
    if kind == 'lp': b = np.array([(1 - c) / 2, 1 - c, (1 - c) / 2])
    elif kind == 'hp': b = np.array([(1 + c) / 2, -(1 + c), (1 + c) / 2])
    else: b = np.array([al, 0.0, -al])
    a = np.array([1 + al, -2 * c, 1 - al])
    return b / a[0], a / a[0]

def tvf(x, kind, f, q=0.707, block=64, circ=False):
    """Time-varying biquad (cutoff per sample, updated every `block` samples)."""
    n = len(x); f = np.broadcast_to(np.asarray(f, np.float64), (n,))
    if circ:
        return tvf(np.concatenate([x, x]), kind, np.concatenate([f, f]), q, block)[n:]
    y = np.empty(n); z = np.zeros(2)
    for i in range(0, n, block):
        b, a = biquad(kind, float(f[min(i + block // 2, n - 1)]), q)
        y[i:i + block], z = lfilter(b, a, x[i:i + block], zi=z)
    return y

def reson(x, f, q, circ=False):
    b, a = biquad('bp', f, q)
    if circ:
        n = len(x); return lfilter(b, a, np.concatenate([x, x, x]))[2 * n:]
    return lfilter(b, a, x)

def bank(x, fm, circ=False):  # parallel resonators [(f, q, amp)]
    return sum(a * reson(x, f, q, circ) for f, q, a in fm)


# ---------------------------------------------------------------- sources
def cnoise(n, rng, lo=None, hi=None, tilt=0.0, order=2):
    """Periodic noise (unit RMS) shaped in the frequency domain:
    Butterworth-like band edges and a spectral tilt in dB/octave."""
    f = np.fft.rfftfreq(n, 1.0 / SR); f[0] = 1e-3
    g = (np.maximum(f, 20.0) / 1000.0) ** (tilt / 6.02)
    if lo: g = g / np.sqrt(1.0 + (lo / f) ** (2 * order))
    if hi: g = g / np.sqrt(1.0 + (f / hi) ** (2 * order))
    g[0] = 0.0
    y = np.fft.irfft(np.fft.rfft(rng.standard_normal(n)) * g, n)
    return y / (np.std(y) + 1e-12)

def clfo(n, rng, rate, lo=0.0, hi=1.0):  # smooth periodic random modulation
    y = cnoise(n, rng, hi=rate, order=3)
    y = (y - y.min()) / (y.max() - y.min() + 1e-12)
    return lo + (hi - lo) * y

def grains(n, rng, rate, power=1.0):
    """Sparse random impulses, `rate` events/s (scalar or per-sample array)."""
    p = np.broadcast_to(np.asarray(rate, np.float64), (n,)) / SR
    hit = rng.random(n) < p
    x = np.zeros(n); k = int(hit.sum())
    x[hit] = rng.exponential(1.0, k) ** power * rng.choice([-1.0, 1.0], k)
    return x

def gran_am(n, rng, rate, smooth_hz, floor=0.35):  # crunchy/granular amplitude
    g = LP(np.abs(grains(n, rng, rate)), smooth_hz)
    return floor + (1.0 - floor) * pk(g)

def ev(n, t0, att, dec, hold=0.0):
    """Envelope starting at t0: exponential attack, optional hold, exp. decay."""
    tm = np.arange(n) / SR - t0
    tp = np.maximum(tm, 0.0)
    e = (1.0 - np.exp(-tp / max(att, 1e-5))) * np.exp(-np.maximum(tp - hold, 0.0) / dec)
    e[tm < 0] = 0.0
    return e

def place(buf, x, pos, circ=True):
    n = len(buf); pos = int(round(pos))
    if circ:
        m = min(len(x), n)
        buf[(pos + np.arange(m)) % n] += x[:m]
        return
    if pos < 0:
        x = x[-pos:]; pos = 0
    m = min(len(x), n - pos)
    if m > 0:
        buf[pos:pos + m] += x[:m]

def tone(f, amp, harm=(1.0,), ph0=0.0):
    f = np.asarray(f, np.float64)
    ph = 2.0 * np.pi * np.cumsum(f) / SR + ph0
    y = np.zeros(len(f))
    for k, h in enumerate(harm):
        if h:
            y += h * np.sin((k + 1) * ph) * (((k + 1) * f) < NYQ * 0.95)
    return y * amp

def glide(n, f0, f1, curve=1.0):  # exponential pitch glide
    u = np.linspace(0.0, 1.0, n) ** curve
    return f0 * (f1 / f0) ** u

def bubble(f0, rng, rise=None, delta=None):
    """Minnaert bubble: damped sine whose pitch rises while it decays."""
    delta = delta if delta is not None else rng.uniform(0.014, 0.03)
    tau = 1.0 / (np.pi * f0 * delta)
    tb = np.arange(N(min(5.0 * tau, 0.6))) / SR
    r = rise if rise is not None else rng.uniform(0.05, 0.25)
    f = f0 * (1.0 + r * tb / tau)
    return np.sin(2.0 * np.pi * np.cumsum(f) / SR) * np.exp(-tb / tau) * (1.0 - np.exp(-tb / 0.0008))

def modal(modes, dur):  # impulse response: sum of damped sines [(f, tau, amp)]
    tm = T(dur); ir = np.zeros(len(tm))
    for f, tau, a in modes:
        if f < NYQ * 0.95:
            ir += a * np.sin(2.0 * np.pi * f * tm) * np.exp(-tm / tau)
    return ir

def strike(n, hits, modes, dur, rng, hard=3000.0, blen=0.004):
    """Excite a modal body with short noise bursts at [(time, amp)]."""
    exc = np.zeros(n)
    bl = max(N(blen), 2)
    for t0, a in hits:
        b = LP(rng.standard_normal(bl), hard) * np.linspace(1.0, 0.0, bl) ** 2
        place(exc, b * a, t0 * SR, False)
    return fftconvolve(exc, modal(modes, dur))[:n]

def thump(n, t0, f, dec, rng):  # soft low body impact
    tm = np.maximum(np.arange(n) / SR - t0, 0.0)
    s = np.sin(2.0 * np.pi * f * tm * (1.0 - 0.2 * np.minimum(tm / dec, 1.0))) * ev(n, t0, 0.002, dec)
    q = LP(rng.standard_normal(n), f * 2.5) * ev(n, t0, 0.001, dec * 0.7)
    return pk(s) + 0.5 * pk(q)

def pulse_train(f0, rng, jitter=0.0, shimmer=0.0):
    """Glottal-like impulse train with period jitter / amplitude shimmer
    (fractional positions spread over two samples)."""
    n = len(f0); out = np.zeros(n + 2); pos = 0.0
    while pos < n:
        i = int(pos); fr = pos - i
        a = max(0.0, 1.0 + shimmer * rng.standard_normal())
        out[i] += a * (1.0 - fr); out[i + 1] += a * fr
        pos += SR / max(float(f0[i]), 1.0) * max(0.3, 1.0 + jitter * rng.standard_normal())
    return out[:n]

def voice(f0, fmts, tilt=1.0, floor=0.02, rng=None, sub=0.0):
    """Additive harmonic voice: harmonic k of f0(t) weighted by a (possibly
    time-varying) formant envelope [(F, bandwidth, amp)]. `sub` adds
    period-doubling roughness (raspy calls)."""
    f0 = np.asarray(f0, np.float64); n = len(f0)
    ph = 2.0 * np.pi * np.cumsum(f0) / SR
    y = np.zeros(n)
    kmax = int(NYQ * 0.92 / max(float(f0.min()), 30.0))
    for k in range(1, kmax + 1):
        fk = k * f0
        g = np.full(n, floor)
        for F, B, A in fmts:
            g = g + A / (1.0 + ((fk - F) / (0.5 * B)) ** 2)
        g = g * k ** -tilt * (fk < NYQ * 0.92)
        y += g * np.sin(k * ph + (rng.uniform(0, 2 * np.pi) if rng is not None else 0.0))
    if sub:
        y *= 1.0 + sub * np.sin(ph * 0.5)
    return y


# ---------------------------------------------------------------- space
def room_ir(rt, rng, lp=5000.0, pre=0.01):
    n = N(rt * 1.2); tm = np.arange(n) / SR
    bright = LP(rng.standard_normal(n), lp); dark = LP(rng.standard_normal(n), lp * 0.3)
    w = np.exp(-tm / (rt * 0.25))
    ir = (bright * w + dark * (1.0 - w)) * np.exp(-6.9 * tm / rt)
    ir[:N(pre)] = 0.0
    return ir / np.sqrt(np.sum(ir * ir))

def creverb(x, ir):  # circular convolution -> tail wraps into the loop start
    n = len(x); h = np.zeros(n); m = min(len(ir), n); h[:m] = ir[:m]
    return np.fft.irfft(np.fft.rfft(x) * np.fft.rfft(h), n)

def verb(x, ir, mix, tail=0.0):  # one-shot reverb (optionally extended)
    x = np.concatenate([x, np.zeros(N(tail))])
    return x + mix * fftconvolve(x, ir)[:len(x)]


# ---------------------------------------------------------------- finishing
def fades(x, fi=0.002, fo=0.02):
    x = x.copy(); a = min(N(fi), len(x)); b = min(N(fo), len(x))
    if a: x[:a] *= np.linspace(0.0, 1.0, a)
    if b: x[-b:] *= np.cos(np.linspace(0.0, np.pi / 2, b)) ** 2
    return x

def oneshot(x, hp=35.0, fi=0.001, fo=0.03):
    return fades(HP(x, hp), fi, fo)

def loopfinish(x, hp=30.0):
    x = HP(x, hp, circ=True)
    return x - np.mean(x)

def out(name, x, **kw):
    save(name, x, **kw); LIB.append(name)


# =============================================================== FOOTSTEPS
def step_sand(seed):
    rng = R(seed); n = N(rng.uniform(0.27, 0.33))
    h = rng.uniform(0.003, 0.012); toe = h + rng.uniform(0.075, 0.115)
    e = ev(n, h, 0.004, 0.05) + rng.uniform(0.5, 0.75) * ev(n, toe, 0.014, 0.06)
    e = e / e.max()
    g = grains(n, rng, 5000.0 * e)
    body = BP(rng.standard_normal(n), 250, 2600) * e * (0.35 + 0.65 * pk(LP(np.abs(g), 140)))
    crunch = BP(g, 1200, 6000) * e
    slide = BP(rng.standard_normal(n), 1800, 6500) * ev(n, toe + 0.015, 0.03, 0.05)
    x = pk(body) + 0.45 * pk(crunch) + 0.5 * thump(n, h, rng.uniform(65, 85), 0.03, rng) + 0.18 * pk(slide)
    return oneshot(LP(x, 6500), hp=40, fo=0.04)

def step_grass(seed):
    rng = R(seed); n = N(rng.uniform(0.28, 0.34))
    h = rng.uniform(0.003, 0.012); toe = h + rng.uniform(0.07, 0.1)
    e = ev(n, h, 0.005, 0.04) * 0.8 + ev(n, toe, 0.015, 0.055)
    e = e / e.max()
    swish = BP(rng.standard_normal(n), 1800, 9500) * e * gran_am(n, rng, 1500, 200, 0.2)
    crackle = BP(grains(n, rng, 2600.0 * e, 1.5), 2500, 9500)
    x = pk(swish) + 0.6 * pk(crackle) + 0.3 * thump(n, h, rng.uniform(80, 100), 0.025, rng)
    return oneshot(LP(x, 9000), hp=60, fo=0.05)

def step_rock(seed):
    rng = R(seed); n = N(rng.uniform(0.2, 0.24))
    h = rng.uniform(0.002, 0.008); toe = h + rng.uniform(0.055, 0.085); s = rng.uniform(0.9, 1.12)
    modes = [(300 * s, 0.012, 1.0), (690 * s, 0.008, 0.6), (1230 * s, 0.006, 0.4),
             (2050 * s, 0.004, 0.25), (3300 * s, 0.003, 0.15)]
    knock = strike(n, [(h, 1.0), (toe, rng.uniform(0.35, 0.55))], modes, 0.08, rng, 3500, 0.003)
    grit = BP(grains(n, rng, 5000.0 * ev(n, toe, 0.004, 0.03)), 2000, 8000) \
        + 0.4 * pk(BP(rng.standard_normal(n), 1500, 6000) * ev(n, toe, 0.008, 0.035))
    x = pk(knock) + 0.35 * pk(grit) + 0.55 * thump(n, h, rng.uniform(95, 120), 0.02, rng)
    return oneshot(LP(x, 8000), hp=50, fo=0.03)

def step_wood(seed):
    rng = R(seed); n = N(rng.uniform(0.3, 0.34))
    h = rng.uniform(0.002, 0.008); toe = h + rng.uniform(0.08, 0.11); s = rng.uniform(0.92, 1.1)
    fr = [105, 172, 287, 455, 740, 1210, 1980]
    taus = [0.07, 0.055, 0.042, 0.032, 0.022, 0.013, 0.007]
    amps = [1.0, 0.85, 0.6, 0.45, 0.3, 0.18, 0.1]
    modes = [(f * s * rng.uniform(0.97, 1.03), ta, a) for f, ta, a in zip(fr, taus, amps)]
    body = strike(n, [(h, 1.0), (toe, rng.uniform(0.4, 0.6))], modes, 0.3, rng, 2200, 0.006)
    tap = HP(rng.standard_normal(n), 1500) * (ev(n, h, 0.0003, 0.004) + 0.5 * ev(n, toe, 0.0003, 0.004))
    x = pk(body) + 0.25 * pk(tap) + 0.4 * thump(n, h, rng.uniform(60, 75), 0.04, rng)
    return oneshot(x, hp=45, fo=0.05)

def step_water(seed):
    rng = R(seed); n = N(rng.uniform(0.32, 0.36)); tm = np.arange(n) / SR
    fc = 450 + 1900 * np.exp(-((tm - 0.06) / 0.05) ** 2) + 400 * np.exp(-tm / 0.2)
    slosh = tvf(rng.standard_normal(n), 'lp', fc, 0.9) * ev(n, 0.0, 0.025, 0.11)
    splash = HP(rng.standard_normal(n), 2500) * ev(n, 0.012, 0.006, 0.06) * gran_am(n, rng, 2500, 500, 0.3)
    bub = np.zeros(n)
    for _ in range(int(rng.integers(5, 9))):
        on = rng.uniform(0.02, 0.24)
        place(bub, bubble(rng.uniform(350, 1400), rng) * rng.uniform(0.2, 0.6) * np.exp(-on / 0.15), on * SR, False)
    low = LP(rng.standard_normal(n), 250) * ev(n, 0.0, 0.02, 0.08)
    x = pk(slosh) + 0.45 * pk(splash) + 0.35 * pk(bub) + 0.35 * pk(low)
    return oneshot(LP(x, 8500), hp=50, fo=0.06)

for i in range(1, 4):
    out("step_sand%d" % i, step_sand(1100 + i))
    out("step_grass%d" % i, step_grass(1200 + i))
    out("step_rock%d" % i, step_rock(1300 + i))
    out("step_wood%d" % i, step_wood(1400 + i))
    out("step_water%d" % i, step_water(1500 + i))


# =============================================================== AMBIENCE
def amb_shore():
    """Small waves lapping and breaking on a sand beach (16 s)."""
    rng = R(301); L = 16.0; n = N(L); tm = np.arange(n) / SR
    o = np.zeros(n)
    # (start, size): irregular spacing, big and small laps
    waves = [(0.2, 1.0), (3.3, 0.45), (5.1, 0.85), (8.5, 0.6), (10.6, 1.0), (13.7, 0.5)]
    for t0, s in waves:
        t0 += rng.uniform(-0.15, 0.15); wl = N(4.2); w = np.arange(wl) / SR
        tb = rng.uniform(0.45, 0.6)  # moment the lip breaks
        vr = rng.uniform(0.8, 1.2)  # per-wave length variation
        low = LP(rng.standard_normal(wl), 280) * np.exp(-0.5 * ((w - tb + 0.05) / 0.35) ** 2)
        brk = BP(rng.standard_normal(wl), 250, 2500) * ev(wl, tb, 0.09, (0.3 + 0.15 * s) * vr)
        thud = LP(rng.standard_normal(wl), 140) * ev(wl, tb + 0.02, 0.04, 0.12)
        fc = 1800 + 4200 * smooth((w - tb) / 0.45) * np.exp(-np.maximum(w - tb - 0.45, 0) / (1.3 * vr))
        wash = HP(tvf(rng.standard_normal(wl), 'lp', fc, 0.7), 400) * ev(wl, tb + 0.1, 0.3, (0.8 + 0.5 * s) * vr) \
            * gran_am(wl, rng, 1500, 60, 0.55)
        fe = ev(wl, tb + 0.6, 0.4, 0.9 + 0.4 * s)
        fizz = HP(grains(wl, rng, 6000.0 * fe / fe.max()), 2500)
        bub = np.zeros(wl)
        for _ in range(int(30 * s) + 8):
            on = tb + 0.5 + rng.exponential(0.6)
            if on < 4.0:
                place(bub, bubble(rng.uniform(1500, 4500), rng) * rng.uniform(0.2, 1.0) * np.exp(-(on - tb) / 1.2), on * SR, False)
        wave_ = 0.5 * pk(low) + 0.5 * pk(brk) + 0.2 * pk(thud) + 0.6 * pk(wash) + 0.12 * pk(fizz) + 0.06 * pk(bub)
        place(o, wave_ * s * np.minimum(1.0, (wl - np.arange(wl)) / N(0.3)), t0 * SR)
    swell = 0.75 + 0.25 * np.sin(2 * np.pi * 4 * tm / L + 0.4)
    bed = cnoise(n, rng, lo=60, hi=450, tilt=-3) * 0.08 * swell + cnoise(n, rng, lo=500, hi=2500, tilt=-3) * 0.025 * swell
    return loopfinish(LP(o + bed, 9000, circ=True))

def amb_underwater():
    """Muffled low rumble, distant surface wash, reef crackle, bubbles (15 s)."""
    rng = R(401); L = 15.0; n = N(L); tm = np.arange(n) / SR
    swell = 0.72 + 0.2 * np.sin(2 * np.pi * 2 * tm / L + 0.3) + 0.08 * np.sin(2 * np.pi * 5 * tm / L + 1.1)
    rumble = cnoise(n, rng, lo=22, hi=160, tilt=-4) * swell
    murmur = cnoise(n, rng, lo=150, hi=650, tilt=-3) * clfo(n, rng, 0.4, 0.35, 1.0)
    # snapping-shrimp crackle of a tropical reef (very soft, sparse)
    sh = grains(n, rng, 28.0, power=2.0)
    shrimp = HP(fftconvolve(sh, np.exp(-np.arange(40) / 6.0))[:n], 2500, circ=True)
    hiss = cnoise(n, rng, lo=1200, hi=4000)
    bub = np.zeros(n)
    for c in range(6):
        tc = (c + rng.uniform(0.1, 0.9)) * L / 6
        for _ in range(int(rng.integers(3, 8))):
            tc += rng.uniform(0.02, 0.11)
            place(bub, bubble(rng.uniform(380, 1500), rng, delta=rng.uniform(0.02, 0.04)) * rng.uniform(0.3, 1.0), tc * SR)
    big = bubble(170.0, rng, rise=0.6, delta=0.05)
    place(bub, big * 0.8, rng.uniform(4, 11) * SR)
    x = pk(rumble) + 0.3 * pk(murmur) + 0.15 * pk(shrimp) + 0.003 * hiss + 0.35 * pk(bub)
    return loopfinish(LP(x, 4500, circ=True), hp=22)

def creak_src(rate, rng, res, jitter=0.15, shimmer=0.45):
    p = pulse_train(rate, rng, jitter, shimmer)
    return bank(p, res)

def raft_creak_loop():
    """Wooden raft rocking at sea: soft lapping, slaps against logs, lashing creaks (16 s)."""
    rng = R(501); L = 16.0; n = N(L); tm = np.arange(n) / SR
    rock = np.sin(2 * np.pi * 4 * tm / L) + 0.3 * np.sin(2 * np.pi * 7 * tm / L + 1.0)
    lap = cnoise(n, rng, lo=70, hi=650, tilt=-3) * (0.55 + 0.25 * rock) * clfo(n, rng, 0.8, 0.6, 1.0)
    o = np.zeros(n)
    for ts in [1.1, 2.6, 5.2, 6.4, 9.3, 11.0, 13.1, 14.6]:
        ts += rng.uniform(-0.2, 0.2); sl = N(0.4); a = rng.uniform(0.35, 1.0)
        wsl = np.arange(sl) / SR
        slap = 0.7 * pk(BP(rng.standard_normal(sl), 200, 1500) * ev(sl, 0.0, 0.008, 0.05)) \
            + 0.6 * pk(tvf(rng.standard_normal(sl), 'lp', 300 + 900 * np.exp(-wsl / 0.06), 0.8) * ev(sl, 0.0, 0.01, 0.12)) \
            + 0.08 * pk(HP(grains(sl, rng, 3000.0 * ev(sl, 0.01, 0.01, 0.06)), 3000))
        b = bubble(rng.uniform(170, 340), rng, delta=0.035) * 0.4
        place(slap, b, N(rng.uniform(0.01, 0.04)), False)
        place(o, slap * a, ts * SR)
    wood = [(410, 6, 1.0), (760, 8, 0.7), (1330, 10, 0.4), (2250, 12, 0.18)]
    cr = np.zeros(n)
    for tc, dur, amp, r0, r1 in [(1.9, 0.9, 0.8, 22, 48), (6.0, 0.6, 0.5, 30, 60), (9.9, 1.1, 0.9, 18, 40), (14.1, 0.7, 0.55, 26, 52)]:
        m = N(dur); u = np.linspace(0, 1, m)
        rate = r0 + (r1 - r0) * np.sin(np.pi * u) ** 0.8
        res = [(f * rng.uniform(0.92, 1.08), q, a) for f, q, a in wood]
        c = creak_src(rate, rng, res) * np.sin(np.pi * u) ** 0.7
        place(cr, pk(c) * amp, (tc + rng.uniform(-0.25, 0.25)) * SR)
    # one higher rope/lashing creak
    m = N(0.5); u = np.linspace(0, 1, m)
    rope = creak_src(45 + 30 * np.sin(np.pi * u), rng, [(1150, 9, 1.0), (2100, 10, 0.5), (3300, 12, 0.2)], 0.08, 0.3)
    place(cr, pk(rope * np.sin(np.pi * u) ** 1.2) * 0.15, 11.9 * SR)
    x = 0.35 * pk(lap) + 0.4 * pk(o) + 0.35 * pk(cr)
    return loopfinish(LP(x, 8000, circ=True), hp=40)

def fire_crackle_loop():
    """Campfire: soft flame roar, crackle clusters, a few pops, ember hiss (12 s)."""
    rng = R(601); L = 12.0; n = N(L)
    flick = clfo(n, rng, 1.5, 0.5, 1.0)
    roar = cnoise(n, rng, lo=60, hi=550, tilt=-3) * flick
    hiss = cnoise(n, rng, lo=2500, hi=7000) * clfo(n, rng, 3.0, 0.2, 1.0)
    imp = np.zeros(n)
    t0 = 0.0
    while True:
        t0 += rng.exponential(1.0 / 9.0)
        if t0 >= L: break
        tc = t0
        for _ in range(int(rng.geometric(0.35))):  # cluster of micro clicks
            imp[int(tc * SR) % n] += rng.uniform(0.05, 1.0) ** 2.5 * rng.choice([-1.0, 1.0])
            tc += rng.uniform(0.002, 0.018)
    crack = np.zeros(n)
    for dec, lo in [(0.0004, 2500), (0.0012, 1500), (0.003, 800)]:  # three click timbres
        part = imp * (rng.random(n) < 0.34)
        ker = rng.standard_normal(N(dec * 6)) * np.exp(-np.arange(N(dec * 6)) / (dec * SR))
        crack += HP(creverb(part, ker), lo, circ=True)
    pops = np.zeros(n)
    for tp in [1.7, 5.4, 9.6]:
        pl = N(0.3); p = bank(np.r_[1.0, np.zeros(pl - 1)], [(rng.uniform(800, 1500), 4, 1.0), (rng.uniform(2200, 3500), 5, 0.5)])
        p = pk(p) + 0.25 * HP(rng.standard_normal(pl), 3000) * ev(pl, 0.01, 0.01, 0.12)
        place(pops, p * rng.uniform(0.6, 1.0), (tp + rng.uniform(-0.3, 0.3)) * SR)
    sl = N(0.6)  # ember settles
    settle = 0.5 * pk(LP(rng.standard_normal(sl), 250) * ev(sl, 0.0, 0.01, 0.08)) + 0.4 * pk(BP(grains(sl, rng, 400.0 * ev(sl, 0.02, 0.02, 0.15)), 1500, 6000))
    place(pops, settle, 7.8 * SR)
    x = 0.3 * pk(roar) + 0.02 * hiss + 0.75 * pk(crack) + 0.6 * pk(pops)
    return loopfinish(LP(x, 9000, circ=True), hp=45)


# ---- tropical birds -------------------------------------------------------
def whistle_phrase(tmpl, rng):
    parts = []
    s = rng.uniform(0.97, 1.03)
    for dur, f0, f1, gap, wb in tmpl:
        d = dur * rng.uniform(0.92, 1.08); m = N(d); u = np.linspace(0, 1, m)
        f = glide(m, f0 * s, f1 * s)
        if wb:
            f = f * (1.0 + wb * np.sin(2 * np.pi * rng.uniform(28, 45) * u * d))
        a = smooth(u / 0.15) * smooth((1 - u) / 0.3)
        parts.append(tone(f, a, (1.0, 0.07, 0.02)))
        parts.append(np.zeros(N(gap * rng.uniform(0.85, 1.15))))
    return np.concatenate(parts)

def dove_coo(rng, base):
    parts = []
    for dur, gap, bend in [(0.3, 0.24, 0.0), (0.16, 0.07, 0.03), (0.55, 0.0, -0.1)]:
        m = N(dur * rng.uniform(0.95, 1.05)); u = np.linspace(0, 1, m)
        f = base * rng.uniform(0.98, 1.02) * (1.0 + 0.05 * np.sin(np.pi * u) + bend * u)
        a = smooth(u / 0.25) * smooth((1 - u) / 0.45) * (1.0 - 0.25 * np.exp(-u * 5) * (0.5 + 0.5 * np.sin(2 * np.pi * 22 * u * dur)))
        parts.append(tone(f, a, (1.0, 0.18, 0.06)))
        parts.append(np.zeros(N(gap)))
    return LP(np.concatenate(parts), 2500)

def trill(rng):
    k = int(rng.integers(12, 20)); el = N(0.032); sp = 1.0 / rng.uniform(14, 19)
    o = np.zeros(N(k * sp + 0.1)); fb = rng.uniform(3300, 4000)
    for i in range(k):
        u = i / (k - 1)
        f = glide(el, fb * 1.25 * (1 - 0.08 * u), fb * (1 - 0.08 * u))
        a = np.sin(np.pi * np.linspace(0, 1, el)) ** 1.5 * (np.sin(np.pi * (0.1 + 0.9 * u)) ** 0.7)
        place(o, tone(f, a, (1.0, 0.05)), N(i * sp), False)
    return o

def chips(rng):
    k = int(rng.integers(2, 5)); el = N(0.035); o = np.zeros(N(k * 0.3 + 0.1)); p = 0.0
    for _ in range(k):
        f = glide(el, rng.uniform(5000, 5600), rng.uniform(3400, 3800))
        place(o, tone(f, np.sin(np.pi * np.linspace(0, 1, el)) ** 2, (1.0, 0.04)), N(p), False)
        p += rng.uniform(0.14, 0.28)
    return o

def parrot(rng):
    m = N(0.24); u = np.linspace(0, 1, m)
    f0 = 620 * (1 + 0.25 * np.sin(np.pi * u ** 0.7)) * (1 + 0.02 * rng.standard_normal(m).cumsum() / np.sqrt(m))
    y = voice(f0, [(1500, 700, 1.0), (3000, 900, 0.6)], tilt=0.5, rng=rng, sub=0.5)
    return LP(y * smooth(u / 0.1) * smooth((1 - u) / 0.25), 3500)

def amb_birds_day():
    """Tropical island daytime: leaf rustle bed + sparse bird calls (20 s)."""
    rng = R(701); L = 20.0; n = N(L)
    gust = 0.3 + 0.7 * clfo(n, rng, 0.12) ** 2
    leaves = cnoise(n, rng, lo=700, hi=7000, tilt=-2) * gust * (0.5 + 0.5 * pk(LP(np.abs(grains(n, rng, 500.0 * gust)), 40, circ=True)))
    low = cnoise(n, rng, lo=40, hi=300, tilt=-3) * gust
    bed = 0.07 * leaves + 0.04 * low
    spA = [(0.14, 2600, 3150, 0.06, 0), (0.11, 3300, 2900, 0.05, 0), (0.24, 2450, 2050, 0.0, 0.015)]
    spB = [(0.32, 1750, 2600, 0.09, 0), (0.17, 2750, 2550, 0.0, 0)]
    dist = {'near': (0.8, 9000, 0.12), 'mid': (0.42, 6000, 0.3), 'far': (0.2, 3500, 0.5)}
    sched = [(0.5, 'A', 'near'), (2.4, 'dove', 'mid'), (4.5, 'chips', 'far'), (5.9, 'B', 'mid'),
             (8.0, 'trill', 'far'), (9.4, 'A', 'mid'), (11.0, 'parrot', 'far'), (12.5, 'dove', 'far'),
             (15.1, 'B', 'near'), (17.4, 'trill', 'mid')]
    dry = np.zeros(n); wet = np.zeros(n)
    for t0, kind, dname in sched:
        if kind == 'A': c = whistle_phrase(spA, rng)
        elif kind == 'B': c = whistle_phrase(spB, rng)
        elif kind == 'dove': c = dove_coo(rng, 470)
        elif kind == 'trill': c = trill(rng)
        elif kind == 'chips': c = chips(rng)
        else:
            c = np.concatenate([parrot(rng), np.zeros(N(0.25)), parrot(rng) * 0.7])
        g, lp, wm = dist[dname]
        c = LP(pk(c), lp) * g
        pos = (t0 + rng.uniform(-0.3, 0.3)) * SR
        place(dry, c, pos); place(wet, c * wm, pos)
    birds = dry + creverb(wet, room_ir(0.9, rng, 4000, 0.02))
    return loopfinish(LP(bed, 9000, circ=True) + 0.55 * birds, hp=40)

def cricket_chirp(fc, npulse, prate, rng):
    pd = 0.55 / prate; m = N(pd); u = np.linspace(0, 1, m)
    o = np.zeros(N(npulse / prate + 0.03))
    for i in range(npulse):
        f = fc * (1.0 - 0.03 * u) * rng.uniform(0.996, 1.004)
        a = np.sin(np.pi * u) ** 1.5 * rng.uniform(0.8, 1.0) * (0.8 if i == 0 else 1.0)
        place(o, tone(f, a, (1.0, 0.04)), N(i / prate), False)
    return o

def coqui(rng, s):
    m1 = N(0.085); m2 = N(0.14); g = np.zeros(N(0.035))
    u1 = np.linspace(0, 1, m1); u2 = np.linspace(0, 1, m2)
    ko = tone(np.full(m1, 1150 * s) * (1 + 0.03 * u1), smooth(u1 / 0.15) * smooth((1 - u1) / 0.3), (1.0, 0.1))
    kee = tone(glide(m2, 1850 * s, 2250 * s, 0.7), smooth(u2 / 0.1) * smooth((1 - u2) / 0.35), (1.0, 0.08))
    return np.concatenate([ko, g, kee * 0.9])

def croak(rng):
    m = N(0.38); u = np.linspace(0, 1, m)
    p = pulse_train(26 + 10 * u, rng, 0.05, 0.2)
    y = bank(LP(p, 1500), [(430 * (1 + 0.15 * 0), 5, 1.0), (980, 6, 0.4), (1800, 7, 0.15)])
    return y * smooth(u / 0.1) * smooth((1 - u) / 0.2)

def amb_jungle_night():
    """Tropical night: cricket chorus, mellow tree cricket, soft insect hiss, frogs (18 s)."""
    rng = R(801); L = 18.0; n = N(L); tm = np.arange(n) / SR
    o = np.zeros(n)
    for fc, npl, pr, iv, amp in [(4300, 3, 30, 0.55, 0.5), (4650, 4, 28, 0.75, 0.3), (3900, 3, 32, 0.5, 0.22),
                                 (5000, 5, 35, 1.1, 0.15), (4100, 3, 26, 0.62, 0.12)]:
        K = int(round(L / iv)); per = L / K; ph = rng.uniform(0, per)
        rest = rng.uniform(0, L)  # each cricket pauses for a moment somewhere
        for k in range(K):
            tc = ph + k * per + rng.uniform(-0.05, 0.05) * per
            if abs(((tc - rest + L / 2) % L) - L / 2) < 1.2:
                continue
            place(o, cricket_chirp(fc, npl, pr, rng) * amp * rng.uniform(0.85, 1.0), tc * SR)
    # mellow continuous tree-cricket trill (frequencies have whole cycles per loop)
    tree = np.sin(2 * np.pi * 2600 * tm) * (0.5 + 0.5 * np.cos(2 * np.pi * 45 * tm)) ** 3 * smooth((clfo(n, rng, 0.25) - 0.4) / 0.25)
    insects = cnoise(n, rng, lo=5500, hi=7800, order=4) * (0.6 + 0.4 * np.cos(2 * np.pi * 70 * tm) ** 2) * clfo(n, rng, 0.15, 0.4, 1.0)
    frogs = np.zeros(n)
    for tf in [1.2, 5.9, 10.4, 15.8]:
        place(frogs, coqui(rng, 1.0) * 0.35, (tf + rng.uniform(-0.2, 0.2)) * SR)
    for tf in [3.4, 8.1, 13.0]:
        place(frogs, LP(coqui(rng, 0.93), 3000) * 0.17, (tf + rng.uniform(-0.2, 0.2)) * SR)
    for tf in [6.9, 16.6]:
        place(frogs, pk(croak(rng)) * 0.22, tf * SR)
    leaves = cnoise(n, rng, lo=200, hi=2000, tilt=-4) * clfo(n, rng, 0.1, 0.2, 1.0)
    x = pk(o) * 0.5 + 0.045 * tree + 0.02 * insects + frogs + 0.03 * leaves
    return loopfinish(LP(x, 8000, circ=True), hp=60)

out("amb_shore", amb_shore(), rms_db=-20.0)
out("amb_underwater", amb_underwater(), rms_db=-20.0)
out("raft_creak_loop", raft_creak_loop(), rms_db=-22.0)
out("fire_crackle_loop", fire_crackle_loop(), rms_db=-22.0)
out("amb_birds_day", amb_birds_day(), rms_db=-24.0)
out("amb_jungle_night", amb_jungle_night(), rms_db=-24.0)


# =============================================================== MUSIC
def pluck(f, dur, rng, bright=1.0, decay=1.6, p=0.2):
    """Nylon-guitar-like pluck (additive, harmonic decay grows with k)."""
    tm = T(dur); y = np.zeros(len(tm))
    for k in range(1, 30):
        fk = k * f * np.sqrt(1.0 + 0.00008 * k * k)
        if fk > 7000: break
        a = abs(np.sin(np.pi * k * p)) / k ** (1.35 - 0.3 * bright)
        tk = decay / (1.0 + 0.45 * (k - 1) ** 1.2)
        y += a * np.sin(2 * np.pi * fk * tm + rng.uniform(0, 2 * np.pi)) * np.exp(-tm / tk)
    y *= 1.0 - np.exp(-tm / 0.003)
    pick = LP(rng.standard_normal(len(tm)), 2500) * np.exp(-tm / 0.006) * 0.08
    return fades(y + pick, 0.0005, 0.25)

def music_calm():
    """Original calm piece in D major pentatonic: soft pad + nylon plucks (51.2 s loop)."""
    rng = R(901); beat = 0.8; CH = 8 * beat  # 75 bpm, 2 bars per chord
    prog = [(38, [50, 54, 57, 64]), (35, [47, 50, 54, 57]), (31, [43, 47, 50, 54]), (33, [45, 52, 57, 59]),
            (38, [50, 54, 57, 62]), (42, [54, 57, 61, 64]), (31, [47, 50, 54, 57]), (33, [45, 50, 52, 57])]
    L = len(prog) * CH; n = N(L)
    pad = np.zeros(n); mel = np.zeros(n); bass = np.zeros(n)
    # composed melody (D major pentatonic), per chord: [(eighth-note slot, midi)]
    # phrase A (chords 1-4) asks, phrase B (5-8) answers and leads back to the top
    melody = [[(0, 69), (2, 71), (3, 74), (4, 76), (8, 74), (11, 71), (12, 69)],
              [(2, 66), (4, 69), (6, 71), (8, 74), (12, 71)],
              [(0, 71), (3, 74), (6, 78), (8, 76), (10, 74), (12, 71)],
              [(4, 69), (6, 71), (8, 76)],
              [(0, 78), (2, 76), (3, 74), (4, 76), (8, 69), (12, 74)],
              [(2, 76), (4, 78), (6, 76), (8, 69), (12, 66)],
              [(0, 71), (2, 74), (4, 78), (6, 81), (8, 78), (12, 74)],
              [(2, 76), (4, 74), (6, 71), (8, 69)]]
    for ci, (root, notes) in enumerate(prog):
        s0 = ci * CH
        # pad: three slightly detuned voices per chord tone, slow swell + release
        pl = N(CH + 2.8); tt_ = np.arange(pl) / SR
        env = smooth(tt_ / 2.0) * np.where(tt_ < CH, 1.0, np.cos(np.clip((tt_ - CH) / 2.8, 0, 1) * np.pi / 2) ** 2)
        for m in notes:
            for dc in (-6.0, 0.0, 5.0):
                f = mtof(m) * 2 ** (dc / 1200.0)
                trem = 1.0 + 0.15 * np.sin(2 * np.pi * rng.uniform(0.1, 0.25) * tt_ + rng.uniform(0, 6.3))
                ph = rng.uniform(0, 2 * np.pi)
                v = np.sin(2 * np.pi * f * tt_ + ph) + 0.25 * np.sin(4 * np.pi * f * tt_ + ph) + 0.08 * np.sin(6 * np.pi * f * tt_ + ph)
                place(pad, v * trem * env * 0.1, s0 * SR)
        # bass pluck on the root (beat 1, softer echo on beat 5)
        place(bass, pluck(mtof(root + 12), 4.0, rng, 0.2, 2.5, 0.25), (s0 + 0.01) * SR)
        place(bass, pluck(mtof(root + 12), 3.0, rng, 0.1, 2.0, 0.25) * 0.5, (s0 + 4 * beat) * SR)
        # melody plucks, lightly humanized
        for e8, note in melody[ci]:
            vel = (0.85 if e8 % 4 == 0 else 0.62) * rng.uniform(0.85, 1.0)
            ts = s0 + e8 * beat / 2 + rng.uniform(-0.012, 0.012)
            place(mel, pluck(mtof(note), 3.4, rng, 0.6, 1.6) * vel, ts * SR)
    pad = LP(pad, 1800, circ=True)
    dry = 0.55 * pad / np.max(np.abs(pad)) + 0.75 * mel / np.max(np.abs(mel)) + 0.45 * bass / np.max(np.abs(bass))
    wet = creverb(dry, room_ir(3.2, rng, 3500, 0.03))
    return loopfinish(LP(dry + 0.45 * wet, 7000, circ=True), hp=35)

out("music_calm", music_calm(), rms_db=-22.0)


# =============================================================== ACTIONS
def chop_wood(seed):
    rng = R(seed); n = N(0.45); s = rng.uniform(0.9, 1.12); tm = np.arange(n) / SR
    fr = [190, 330, 560, 910, 1480, 2350]; taus = [0.085, 0.06, 0.045, 0.03, 0.018, 0.01]; amps = [1.0, 0.7, 0.55, 0.4, 0.3, 0.2]
    modes = [(f * s * rng.uniform(0.96, 1.04), ta, a) for f, ta, a in zip(fr, taus, amps)]
    body = strike(n, [(0.0, 1.0)], modes, 0.4, rng, 6000, 0.003)
    click = HP(rng.standard_normal(n), 2000) * ev(n, 0.0, 0.0003, 0.004)
    splinter = BP(grains(n, rng, 5000.0 * ev(n, 0.003, 0.002, 0.03)), 2000, 8000)
    ring = np.sin(2 * np.pi * rng.uniform(2900, 3300) * tm) * ev(n, 0.0, 0.001, 0.05)
    x = pk(body) + 0.5 * pk(click) + 0.6 * thump(n, 0.0, rng.uniform(80, 95), 0.035, rng) + 0.35 * pk(splinter) + 0.04 * ring
    return oneshot(x, hp=50, fo=0.08)

def hit_stone(seed):
    rng = R(seed); n = N(0.35); s = rng.uniform(0.9, 1.1)
    fr = [780, 1350, 2150, 3100, 4300, 5900]; taus = [0.03, 0.025, 0.018, 0.012, 0.008, 0.005]; amps = [0.6, 1.0, 0.8, 0.6, 0.4, 0.25]
    modes = [(f * s * rng.uniform(0.95, 1.05), ta, a) for f, ta, a in zip(fr, taus, amps)]
    body = strike(n, [(0.0, 1.0)], modes, 0.2, rng, 9000, 0.0015)
    grit = BP(rng.standard_normal(n), 1500, 7000) * ev(n, 0.0, 0.001, 0.025)
    deb = np.zeros(n)
    for _ in range(int(rng.integers(2, 5))):
        tb = rng.uniform(0.06, 0.25); bl = N(0.003)
        place(deb, BP(rng.standard_normal(bl + 64), 3000, 7000)[64:] * np.linspace(1, 0, bl) * rng.uniform(0.3, 1.0), tb * SR, False)
    x = pk(body) + 0.4 * pk(grit) + 0.5 * thump(n, 0.0, rng.uniform(130, 160), 0.02, rng) + 0.12 * pk(deb)
    return oneshot(x, hp=60, fo=0.06)

def harvest_leaves():
    rng = R(1601); n = N(0.7)
    e = ev(n, 0.0, 0.05, 0.12) * 0.7 + ev(n, 0.22, 0.08, 0.15)
    e = e / e.max()
    leaves = BP(rng.standard_normal(n), 1200, 8000) * e * gran_am(n, rng, 500, 150, 0.08)
    crinkle = BP(grains(n, rng, 1800.0 * e, 1.5), 2500, 9000)
    snap = bank(np.r_[np.zeros(N(0.31)), 1.0, np.zeros(n - N(0.31) - 1)], [(1300, 8, 1.0), (2700, 9, 0.5)])
    swish = LP(rng.standard_normal(n), 900) * ev(n, 0.2, 0.06, 0.12)
    x = 0.7 * pk(leaves) + 0.7 * pk(crinkle) + 0.3 * pk(snap) + 0.3 * pk(swish)
    return oneshot(LP(x, 9000), hp=80, fo=0.08)

def dig():
    rng = R(1602); n = N(0.65)
    e1 = ev(n, 0.0, 0.015, 0.09)
    crunch = BP(rng.standard_normal(n), 300, 3500) * e1 * gran_am(n, rng, 2500, 150, 0.4)
    gr = BP(grains(n, rng, 6000.0 * e1 / e1.max()), 1000, 6000)
    ep = ev(n, 0.18, 0.05, 0.18)
    pour = BP(grains(n, rng, 4000.0 * ep / ep.max()), 1500, 7000) + 0.3 * pk(BP(rng.standard_normal(n), 800, 5000) * ep)
    land = thump(n, 0.42, 70, 0.04, rng) * 0.3
    x = pk(crunch) + 0.5 * pk(gr) + 0.55 * thump(n, 0.0, 70, 0.04, rng) + 0.4 * pk(pour) + land
    return oneshot(LP(x, 7000), hp=45, fo=0.08)

def eat_crunch():
    rng = R(1603); n = N(0.55)
    x = np.zeros(n)
    for tb, a in [(0.02, 1.0), (0.24 + rng.uniform(-0.02, 0.02), 0.8), (0.41 + rng.uniform(-0.02, 0.02), 0.45)]:
        e = ev(n, tb, 0.004, 0.05) + 0.5 * ev(n, tb + 0.03, 0.01, 0.04)
        e = e / e.max()
        cr = BP(grains(n, rng, 7000.0 * e), 1200, 6500)
        body = BP(rng.standard_normal(n), 800, 4000) * e * gran_am(n, rng, 2000, 200, 0.3)
        jaw = LP(rng.standard_normal(n), 200) * ev(n, tb, 0.003, 0.025)
        x += a * (pk(cr) + 0.6 * pk(body) + 0.4 * pk(jaw))
    return oneshot(LP(x, 6000), hp=60, fo=0.05)

def drink_gulp():
    rng = R(1604); n = N(0.85); x = np.zeros(n)
    for tg, a in [(0.06, 1.0), (0.46 + rng.uniform(-0.03, 0.03), 0.85)]:
        m = N(0.16); w = np.arange(m) / SR
        f = 170 * 2.6 ** np.clip(w / 0.07, 0, 1) * rng.uniform(0.95, 1.05)
        g = np.sin(2 * np.pi * np.cumsum(f) / SR) * ev(m, 0.0, 0.004, 0.04)
        k = BP(rng.standard_normal(m), 1000, 4000) * ev(m, 0.0, 0.0005, 0.006) * 0.2
        th = LP(rng.standard_normal(m), 400) * ev(m, 0.0, 0.01, 0.05)
        gl = pk(g) + k + 0.3 * pk(th)
        place(gl, bubble(rng.uniform(500, 900), rng) * 0.3, N(rng.uniform(0.02, 0.05)), False)
        place(gl, bubble(rng.uniform(600, 1000), rng) * 0.2, N(rng.uniform(0.06, 0.1)), False)
        place(x, gl * a, tg * SR, False)
    return oneshot(LP(x, 6000), hp=50, fo=0.08)

def swim_stroke(seed):
    rng = R(seed); n = N(0.75); tm = np.arange(n) / SR
    t0 = rng.uniform(0.0, 0.03)
    entry = HP(rng.standard_normal(n), 2000) * ev(n, t0, 0.004, 0.05) * gran_am(n, rng, 3000, 400, 0.3)
    pk_t = rng.uniform(0.13, 0.18)
    fc = 300 + 1300 * np.exp(-((tm - pk_t) / 0.09) ** 2) + 250 * np.exp(-tm / 0.4)
    pull = tvf(rng.standard_normal(n), 'lp', fc, 0.9) * ev(n, t0 + 0.03, 0.12, 0.2)
    bub = np.zeros(n)
    for _ in range(int(rng.integers(8, 13))):
        on = rng.uniform(0.04, 0.45)
        place(bub, bubble(rng.uniform(300, 1300), rng) * rng.uniform(0.3, 1.0) * np.exp(-on / 0.3), on * SR, False)
    slosh = LP(rng.standard_normal(n), 220) * ev(n, t0 + 0.05, 0.06, 0.15)
    drips = np.zeros(n)
    for _ in range(3):
        place(drips, bubble(rng.uniform(1500, 2800), rng, delta=0.02) * rng.uniform(0.3, 1.0), rng.uniform(0.4, 0.68) * SR, False)
    x = 0.4 * pk(entry) + pk(pull) + 0.35 * pk(bub) + 0.45 * pk(slosh) + 0.12 * pk(drips)
    return oneshot(LP(x, 8500), hp=45, fo=0.1)

def dive_splash():
    rng = R(1605); n = N(1.6); tm = np.arange(n) / SR
    impact = BP(rng.standard_normal(n), 200, 9000) * ev(n, 0.0, 0.002, 0.07)
    spray = HP(rng.standard_normal(n), 2500) * ev(n, 0.01, 0.01, 0.35) * gran_am(n, rng, 2500, 300, 0.3)
    f = 140 * (55 / 140) ** np.clip(tm / 0.25, 0, 1)
    plunge = np.sin(2 * np.pi * np.cumsum(f) / SR) * ev(n, 0.02, 0.01, 0.15)
    roar = LP(rng.standard_normal(n), 300) * ev(n, 0.03, 0.03, 0.25) + 0.5 * LP(rng.standard_normal(n), 700) * ev(n, 0.05, 0.05, 0.5)
    bub = np.zeros(n)
    for _ in range(40):
        on = 0.04 + min(rng.exponential(0.25), 1.25)
        place(bub, bubble(rng.uniform(250, 1800), rng) * rng.uniform(0.3, 1.0) * np.exp(-on / 0.4), on * SR, False)
    drops = np.zeros(n)
    for _ in range(9):
        place(drops, bubble(rng.uniform(1200, 3000), rng, delta=0.02) * rng.uniform(0.3, 1.0), rng.uniform(0.35, 1.2) * SR, False)
    x = pk(impact) + 0.45 * pk(spray) + 0.7 * pk(plunge) + 0.55 * pk(roar) + 0.5 * pk(bub) + 0.12 * pk(drops)
    return oneshot(x, hp=35, fo=0.25)

def breath(n, rng, t0, att, hold, dec, fm):
    e = ev(n, t0, att, dec, hold)
    return bank(rng.standard_normal(n), fm) * e + 0.15 * BP(rng.standard_normal(n), 3000, 6000) * e

def surface_gasp():
    rng = R(1606); n = N(1.0)
    emerge = BP(rng.standard_normal(n), 400, 8000) * ev(n, 0.0, 0.01, 0.08) * gran_am(n, rng, 2500, 400, 0.3)
    drips = np.zeros(n)
    for _ in range(6):
        place(drips, bubble(rng.uniform(1200, 2600), rng, delta=0.02) * rng.uniform(0.3, 1.0), rng.uniform(0.05, 0.75) * SR, False)
    inh = breath(n, rng, 0.07, 0.035, 0.16, 0.07, [(760, 5, 1.0), (1250, 6, 0.6), (2600, 8, 0.3)])
    m = N(0.3); u = np.linspace(0, 1, m)
    vo = voice(210 - 25 * u, [(760, 150, 1.0), (1250, 200, 0.5), (2600, 300, 0.2)], tilt=1.2, rng=rng) * ev(m, 0.0, 0.01, 0.06) * 0.25
    place(inh, vo * np.std(inh) / (np.std(vo) + 1e-9) * 0.5, N(0.07), False)
    exh = breath(n, rng, 0.55, 0.03, 0.05, 0.16, [(600, 5, 1.0), (1100, 6, 0.5), (2400, 8, 0.2)])
    x = 0.45 * pk(emerge) + 0.15 * pk(drips) + pk(inh) + 0.45 * pk(exh)
    return oneshot(LP(x, 8000), hp=60, fo=0.1)

def bow_draw():
    rng = R(1607); n = N(0.9); tm = np.arange(n) / SR
    u = np.clip(tm / 0.78, 0, 1)
    rate = 18 + 55 * u ** 1.5
    cr = creak_src(rate, rng, [(950, 7, 1.0), (1700, 9, 0.6), (2900, 10, 0.3), (520, 5, 0.4)], 0.2, 0.5)
    env = smooth(tm / 0.15) * (1 - smooth((tm - 0.76) / 0.08)) * (0.5 + 0.5 * u)
    rub = BP(rng.standard_normal(n), 1500, 5000) * env
    hand = LP(rng.standard_normal(n), 700) * ev(n, 0.0, 0.05, 0.3)
    x = pk(cr * env) + 0.07 * pk(rub) + 0.15 * pk(hand)
    return oneshot(x, hp=80, fo=0.1)

def bow_release():
    rng = R(1608); n = N(0.45); tm = np.arange(n) / SR
    f0 = 98 - 6 * (1 - np.exp(-tm / 0.05))
    ph = 2 * np.pi * np.cumsum(f0) / SR
    tw = sum(np.sin(k * ph) / k ** 1.2 * np.exp(-tm / (0.12 / (1 + 0.4 * (k - 1)))) for k in range(1, 13))
    slap = BP(rng.standard_normal(n), 400, 3000) * ev(n, 0.0, 0.001, 0.02)
    fc = 2500 * (700 / 2500) ** np.clip(tm / 0.15, 0, 1)
    whoosh = tvf(rng.standard_normal(n), 'bp', fc, 1.2) * ev(n, 0.01, 0.02, 0.08)
    x = pk(tw) * ev(n, 0.0, 0.001, 0.3) + 0.6 * pk(slap) + 0.5 * thump(n, 0.0, 72, 0.03, rng) + 0.3 * pk(whoosh)
    return oneshot(x, hp=45, fo=0.08)

def arrow_hit():
    rng = R(1609); n = N(0.4); tm = np.arange(n) / SR
    click = HP(rng.standard_normal(n), 1500) * ev(n, 0.0, 0.0003, 0.005)
    thunk = strike(n, [(0.0, 1.0)], [(140, 0.03, 1.0), (380, 0.02, 0.6), (820, 0.012, 0.4), (1500, 0.007, 0.25)], 0.2, rng, 4000, 0.003)
    fw = 44.0
    buzz = BP(rng.standard_normal(n), 300, 1500) * (0.5 + 0.5 * np.sin(2 * np.pi * fw * tm)) ** 2
    buzz += 0.5 * pk(sum(np.sin(2 * np.pi * fw * k * tm) / k for k in range(1, 15)))
    buzz = buzz * ev(n, 0.012, 0.004, 0.09)
    x = 0.6 * pk(click) + pk(thunk) + 0.5 * thump(n, 0.0, 110, 0.03, rng) + 0.25 * pk(buzz)
    return oneshot(x, hp=50, fo=0.08)

def hammer_build(seed, double):
    rng = R(seed); n = N(0.38); s = rng.uniform(0.92, 1.08)
    fr = [230, 410, 690, 1100, 1750, 2600]; taus = [0.06, 0.045, 0.035, 0.025, 0.015, 0.008]; amps = [0.9, 1.0, 0.7, 0.5, 0.35, 0.2]
    modes = [(f * s * rng.uniform(0.96, 1.04), ta, a) for f, ta, a in zip(fr, taus, amps)]
    hits = [(0.0, 1.0)] + ([(rng.uniform(0.1, 0.13), 0.3)] if double else [])
    body = strike(n, hits, modes, 0.3, rng, 5000, 0.002)
    click = HP(rng.standard_normal(n), 2500) * ev(n, 0.0, 0.0002, 0.003)
    x = pk(body) + 0.3 * pk(click) + 0.45 * thump(n, 0.0, rng.uniform(85, 100), 0.03, rng)
    return oneshot(x, hp=50, fo=0.06)

def menu_open():
    rng = R(1610); n = N(0.3); tm = np.arange(n) / SR
    fc = 1200 * (3500 / 1200) ** np.clip(tm / 0.08, 0, 1)
    swish = tvf(rng.standard_normal(n), 'bp', fc, 1.5) * ev(n, 0.0, 0.03, 0.05)
    t1 = np.maximum(tm - 0.03, 0)
    tok = (np.sin(2 * np.pi * 293.7 * t1) * np.exp(-t1 / 0.09) + 0.3 * np.sin(2 * np.pi * 293.7 * 3.93 * t1) * np.exp(-t1 / 0.025)) * (tm > 0.03) * (1 - np.exp(-t1 / 0.002))
    x = 0.35 * pk(swish) + pk(tok)
    return oneshot(x, hp=60, fo=0.05)

def kalimba(f, dur, rng):
    tm = T(dur)
    y = np.sin(2 * np.pi * f * tm) * np.exp(-tm / 0.35) + 0.12 * np.sin(2 * np.pi * f * 3.01 * tm) * np.exp(-tm / 0.08) \
        + 0.05 * np.sin(2 * np.pi * f * 5.4 * tm) * np.exp(-tm / 0.03)
    return y * (1 - np.exp(-tm / 0.003))

def notify():
    rng = R(1611); n = N(0.9); x = np.zeros(n)
    place(x, kalimba(440.0, 0.9, rng) * 0.8, 0, False)
    place(x, kalimba(587.33, 0.78, rng), N(0.12), False)
    x = verb(x, room_ir(0.8, rng, 4000, 0.01), 0.2)
    return oneshot(x, hp=80, fo=0.2)

for i in range(1, 4):
    out("chop_wood%d" % i, chop_wood(1700 + i))
for i in range(1, 3):
    out("hit_stone%d" % i, hit_stone(1710 + i))
    out("swim_stroke%d" % i, swim_stroke(1720 + i))
    out("hammer_build%d" % i, hammer_build(1730 + i, i == 2))
out("harvest_leaves", harvest_leaves())
out("dig", dig())
out("eat_crunch", eat_crunch())
out("drink_gulp", drink_gulp())
out("dive_splash", dive_splash())
out("surface_gasp", surface_gasp())
out("bow_draw", bow_draw())
out("bow_release", bow_release())
out("arrow_hit", arrow_hit())
out("menu_open", menu_open())
out("notify", notify())


# =============================================================== ANIMALS
def grunt(dur, f0b, rng, s=1.0):
    m = N(dur); u = np.linspace(0, 1, m)
    f0 = f0b * (1.0 + 0.15 * np.sin(np.pi * u) - 0.1 * u)
    p = pulse_train(f0, rng, 0.12, 0.35)
    src = LP(p, 1200, 1)
    v = bank(src, [(320 * s, 3.5, 1.0), (850 * s, 5, 0.55), (1900 * s, 6, 0.25), (2900 * s, 7, 0.1), (180, 2, 0.4)])
    nasal = BP(rng.standard_normal(m), 300, 2500) * pk(LP(np.abs(p), 80))
    env = ev(m, 0.0, 0.015, dur * 0.35, dur * 0.35)
    return (pk(v) + 0.25 * pk(nasal)) * env

def boar_grunt(seed, double):
    rng = R(seed); x = np.zeros(N(0.6))
    if double:
        place(x, grunt(0.17, rng.uniform(60, 75), rng, 1.05), 0, False)
        place(x, grunt(0.2, rng.uniform(55, 68), rng, 0.98) * 0.85, N(0.25), False)
    else:
        place(x, grunt(0.4, rng.uniform(55, 68), rng), 0, False)
    return oneshot(LP(x, 5000), hp=45, fo=0.05)

def boar_squeal():
    rng = R(1801); n = N(0.8); tm = np.arange(n) / SR; u = tm / tm[-1]
    f0 = (620 + 360 * np.sin(np.pi * np.clip(u / 0.6, 0, 1) * 0.5 + 0.0) - 220 * smooth((u - 0.4) / 0.6)) * (1 + 0.03 * np.sin(2 * np.pi * 7 * tm))
    p = pulse_train(f0, rng, 0.04, 0.2)
    v = bank(LP(p, 4000, 1), [(1100, 4, 1.0), (2300, 5, 0.8), (3500, 6, 0.5), (5200, 7, 0.2)])
    rough = 1.0 + 0.25 * (clfo(n, rng, 45.0) - 0.5)
    env = smooth(tm / 0.03) * smooth((tm[-1] - tm) / 0.15)
    x = (pk(v) * rough + 0.2 * pk(BP(rng.standard_normal(n), 1500, 6000))) * env
    return oneshot(LP(x, 7000), hp=150, fo=0.05)

def goat_bleat(seed, base, dur):
    rng = R(seed); n = N(dur); tm = np.arange(n) / SR; u = tm / tm[-1]
    vib = np.sin(2 * np.pi * rng.uniform(8.5, 10.5) * tm)
    f0 = base * (0.92 + 0.12 * np.sin(np.pi * u) ** 0.5 - 0.06 * u) * (1 + 0.065 * vib)
    f0 = f0 * (1 + 0.01 * LP(rng.standard_normal(n), 30) / 0.05)
    tr = smooth(tm / 0.08); late = smooth((u - 0.7) / 0.3)
    F1 = 300 + 350 * tr - 80 * late; F2 = 1100 + 650 * tr - 150 * late
    y = voice(f0, [(F1, 150, 0.8), (F2, 200, 1.0), (2650, 300, 0.6), (3600, 400, 0.25)], tilt=0.5, rng=rng, sub=0.15)
    am = 1.0 - 0.45 * (0.5 + 0.5 * vib)
    env = smooth(tm / 0.04) * smooth((tm[-1] - tm) / 0.15) * (0.35 + 0.65 * tr)
    breath_ = BP(rng.standard_normal(n), 1000, 4000) * env
    x = pk(y * am * env) + 0.05 * pk(breath_)
    return oneshot(LP(x, 7000), hp=100, fo=0.04)

def gull_note(dur, fa, fb, fc, rng, peak=0.2):
    m = N(dur); u = np.linspace(0, 1, m)
    f0 = np.where(u < peak, fa + (fb - fa) * smooth(u / peak), fb + (fc - fb) * smooth((u - peak) / (1 - peak)))
    f0 = f0 * (1 + 0.006 * rng.standard_normal(m).cumsum() / np.sqrt(m))
    y = voice(f0, [(1200, 600, 0.5), (2100, 900, 1.0), (3600, 1200, 0.6)], tilt=0.6, rng=rng, sub=0.35)
    y = pk(y) + 0.08 * pk(BP(rng.standard_normal(m), 1500, 6000))
    return y * smooth(u / 0.08) * smooth((1 - u) / 0.25)

def gull_cry(seed, laugh):
    rng = R(seed); x = np.zeros(N(1.1))
    if laugh:
        p = 0.0; f = rng.uniform(900, 1000)
        for i in range(5):
            place(x, gull_note(0.11, f * 0.95, f, f * 0.82, rng) * 0.9 ** i, N(p), False)
            p += 0.17 + rng.uniform(-0.01, 0.02); f *= 0.96
    else:
        place(x, gull_note(0.45, 900, 1200, 680, rng, 0.18), 0, False)
        place(x, gull_note(0.22, 1000, 1050, 760, rng, 0.25) * 0.7, N(0.56), False)
    x = verb(x, room_ir(0.6, rng, 5000, 0.015), 0.12)
    return oneshot(LP(x, 7500), hp=300, fo=0.08)

def crab_click():
    rng = R(1802); n = N(0.3); imp = np.zeros(n); p = 0.01
    for _ in range(int(rng.integers(3, 6))):
        imp[N(p)] = rng.uniform(0.5, 1.0) * rng.choice([-1.0, 1.0]); p += rng.uniform(0.02, 0.06)
        if p > 0.26: break
    clk = bank(imp, [(2800, 6, 1.0), (4600, 8, 0.8), (6800, 6, 0.5)]) + 0.3 * HP(imp, 4000)
    scuttle = BP(grains(n, rng, 300.0), 3000, 9000) * ev(n, 0.0, 0.02, 0.2)
    return oneshot(pk(clk) + 0.2 * pk(scuttle), hp=500, fo=0.03)

def shark_bite():
    rng = R(1803); n = N(0.8); tm = np.arange(n) / SR
    f = 75 * (50 / 75) ** np.clip(tm / 0.15, 0, 1)
    th = pk(np.sin(2 * np.pi * np.cumsum(f) / SR) * ev(n, 0.0, 0.004, 0.12)) + 0.6 * pk(LP(rng.standard_normal(n), 160) * ev(n, 0.0, 0.003, 0.08))
    ce = sum(a * ev(n, tc, 0.004, 0.06) for tc, a in [(0.0, 1.0), (0.16, 0.7), (0.32, 0.45)])
    crunch = BP(grains(n, rng, 9000.0 * ce / ce.max()), 300, 2200) + 0.5 * pk(BP(rng.standard_normal(n), 200, 1500) * ce * gran_am(n, rng, 1500, 150, 0.3))
    fc = 900 * (300 / 900) ** np.clip(tm / 0.4, 0, 1)
    wh = tvf(rng.standard_normal(n), 'lp', fc, 0.8) * ev(n, 0.0, 0.05, 0.3)
    bub = np.zeros(n)
    for _ in range(12):
        place(bub, bubble(rng.uniform(200, 900), rng) * rng.uniform(0.3, 1.0), rng.uniform(0.05, 0.5) * SR, False)
    x = th + 0.8 * pk(crunch) + 0.4 * pk(wh) + 0.3 * pk(bub)
    return oneshot(LP(x, 2500), hp=35, fo=0.1)

out("boar_grunt1", boar_grunt(1811, False))
out("boar_grunt2", boar_grunt(1812, True))
out("boar_squeal", boar_squeal())
out("goat_bleat1", goat_bleat(1821, 330.0, 0.75))
out("goat_bleat2", goat_bleat(1822, 255.0, 0.9))
out("gull_cry1", gull_cry(1831, False))
out("gull_cry2", gull_cry(1832, True))
out("crab_click", crab_click())
out("shark_bite", shark_bite())

print("v15 library: %d sounds" % len(LIB))
