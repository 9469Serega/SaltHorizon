"""T31: Generate procedural 48 kHz 16-bit mono weather WAVs (rain loop, storm wind loop, 2 thunder claps)."""
import os
import wave
import math
import numpy as np

SR = 48000
OUT_DIR = r"C:\SaltHorizon\Intermediate\T31_Weather_Audio"
os.makedirs(OUT_DIR, exist_ok=True)


def save_wav(filename: str, samples: np.ndarray, target_peak: float = 0.80):
    s = samples.astype(np.float64)
    s -= np.mean(s)
    peak = np.max(np.abs(s)) + 1e-9
    s = s / peak * target_peak
    pcm = np.clip(s * 32767.0, -32767, 32767).astype(np.int16)
    path = os.path.join(OUT_DIR, filename)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    print(f"Saved {path} ({len(pcm)/SR:.2f}s, peak={np.max(np.abs(pcm))/32767:.2f})")


def one_pole_lp(x: np.ndarray, cutoff_hz: float) -> np.ndarray:
    alpha = 1.0 - math.exp(-2.0 * math.pi * cutoff_hz / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc += alpha * (x[i] - acc)
        y[i] = acc
    return y


def one_pole_hp(x: np.ndarray, cutoff_hz: float) -> np.ndarray:
    return x - one_pole_lp(x, cutoff_hz)


def make_seamless_loop(sig: np.ndarray, xfade_sec: float = 0.5) -> np.ndarray:
    xf = int(xfade_sec * SR)
    n = len(sig) - xf
    out = sig[:n].copy()
    t = np.linspace(0.0, 1.0, xf, dtype=np.float64)
    out[:xf] = out[:xf] * np.sin(t * math.pi * 0.5) + sig[n:n + xf] * np.cos(t * math.pi * 0.5)
    return out


def gen_rain_loop(dur_sec: float = 6.0):
    rng = np.random.default_rng(3110)
    xf = 0.5
    n = int((dur_sec + xf) * SR)

    # Dense steady tropical rain sheet (warm broadband pink-ish hiss 320..8500 Hz)
    w = rng.standard_normal(n)
    sheet = one_pole_hp(one_pole_lp(w, 8500.0), 320.0)
    # Soft rain wash body (low-mid 180..1100 Hz)
    body = one_pole_hp(one_pole_lp(rng.standard_normal(n), 1100.0), 180.0) * 0.55
    # Slow gust swelling across the rain sheet
    swell = 0.82 + 0.18 * np.clip(one_pole_lp(rng.standard_normal(n), 0.7) * 5.0, -1.0, 1.0)

    # Individual fat tropical raindrops pattering on palm leaves
    drops = np.zeros(n, dtype=np.float64)
    for _ in range(int(dur_sec * 110)):
        pos = int(rng.integers(50, n - 500))
        plen = int(rng.uniform(0.003, 0.011) * SR)
        plen = min(plen, n - pos)
        pt = np.arange(plen, dtype=np.float64) / SR
        env = np.exp(-pt / 0.0022)
        freq = float(rng.uniform(1200.0, 4200.0))
        tick = (rng.standard_normal(plen) * 0.65 + np.sin(2.0 * math.pi * freq * pt) * 0.35) * env
        drops[pos:pos + plen] += tick * float(rng.uniform(0.15, 0.65))

    mix = (sheet * 0.60 + body * 0.50) * swell + drops * 0.45
    save_wav("SFX_Rain_Loop.wav", make_seamless_loop(mix, xf), target_peak=0.74)


def gen_storm_wind_loop(dur_sec: float = 7.0):
    rng = np.random.default_rng(3111)
    xf = 0.65
    n = int((dur_sec + xf) * SR)
    t = np.arange(n, dtype=np.float64) / SR

    # Deep howling gale rumble (40..320 Hz)
    gale = one_pole_hp(one_pole_lp(rng.standard_normal(n), 320.0), 40.0)
    # Sweeping mid-frequency tropical palm-frond roar (260..1400 Hz)
    roar = one_pole_hp(one_pole_lp(rng.standard_normal(n), 1400.0), 260.0)

    # Two overlapping gust envelopes
    g1 = 0.55 + 0.45 * np.sin(2.0 * math.pi * t / dur_sec + 0.4) ** 2
    g2 = 0.60 + 0.40 * np.sin(2.0 * math.pi * 2.0 * t / dur_sec + 1.9) ** 2

    # Subtle whistling wind harmonic sweeping 360..540 Hz
    whistle_f = 370.0 + 145.0 * (0.5 + 0.5 * np.sin(2.0 * math.pi * t / dur_sec + 0.8))
    phase = np.cumsum(2.0 * math.pi * whistle_f / SR)
    whistle = np.sin(phase) * (0.045 * g1 * g2) * (0.6 + 0.4 * one_pole_lp(rng.standard_normal(n), 4.0) * 3.0)

    mix = gale * (1.25 * g1) + roar * (0.48 * g2) + whistle
    mix = np.tanh(mix * 1.1)
    save_wav("SFX_Storm_Wind_Loop.wav", make_seamless_loop(mix, xf), target_peak=0.78)


def gen_thunder(filename: str, dur_sec: float, seed: int, close_crack: bool):
    rng = np.random.default_rng(seed)
    n = int(dur_sec * SR)
    t = np.arange(n, dtype=np.float64) / SR

    # Deep sub-bass rolling thunder bed (28..165 Hz)
    raw = rng.standard_normal(n)
    rumble = one_pole_hp(one_pole_lp(raw, 165.0), 28.0)
    mid_roll = one_pole_hp(one_pole_lp(rng.standard_normal(n), 520.0), 110.0)

    # Multi-peak decaying envelope (simulates sound bouncing off clouds & ocean)
    env = np.zeros(n, dtype=np.float64)
    peaks = [(0.08, 1.0, 0.55), (0.65, 0.72, 0.95), (1.45, 0.58, 1.35), (2.60, 0.35, 1.75)] if close_crack else [
        (0.35, 0.82, 1.1), (1.35, 0.95, 1.45), (2.55, 0.62, 1.65), (3.90, 0.34, 1.9)
    ]
    for p_t, p_amp, p_dec in peaks:
        dt = np.maximum(0.0, t - p_t)
        rise = np.clip((t - p_t) / (0.025 if close_crack and p_t < 0.2 else 0.18), 0.0, 1.0)
        env += p_amp * rise * np.exp(-dt / p_dec)

    sig = rumble * env * 2.4 + mid_roll * (env ** 1.35) * 0.75

    # Sharp electrical lightning crack right at t=0 for close strike
    if close_crack:
        crack_env = np.exp(-t / 0.11) * np.clip(t / 0.004, 0.0, 1.0)
        crack = one_pole_hp(one_pole_lp(rng.standard_normal(n), 4200.0), 380.0) * crack_env * 1.4
        sig += crack

    # Smooth fade-out tail so zero click at end
    tail = np.clip((dur_sec - t) / 0.65, 0.0, 1.0)
    sig = np.tanh(sig * 0.95) * tail
    save_wav(filename, sig, target_peak=0.86)


if __name__ == "__main__":
    gen_rain_loop()
    gen_storm_wind_loop()
    gen_thunder("SFX_Thunder_01.wav", dur_sec=6.0, seed=3120, close_crack=True)
    gen_thunder("SFX_Thunder_02.wav", dur_sec=7.0, seed=3121, close_crack=False)
    print("ALL T31 WEATHER AUDIO GENERATED")
