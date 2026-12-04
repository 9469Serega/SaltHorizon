"""T30: Generate procedural 48 kHz 16-bit mono WAV loops for campfire & cooking sizzle (zero DC offset)."""
import os
import wave
import math
import numpy as np

SR = 48000
OUT_DIR = r"C:\SaltHorizon\Intermediate\T30_Audio"
os.makedirs(OUT_DIR, exist_ok=True)


def save_wav(filename: str, samples: np.ndarray):
    # Remove DC offset & normalize cleanly to -2 dBFS peak
    s = samples.astype(np.float64)
    s -= np.mean(s)
    peak = np.max(np.abs(s)) + 1e-9
    s = s / peak * 0.78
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


def make_seamless_loop(sig: np.ndarray, xfade_sec: float = 0.45) -> np.ndarray:
    """Overlap-add crossfade tail onto head for click-free seamless loop."""
    xf = int(xfade_sec * SR)
    n = len(sig) - xf
    out = sig[:n].copy()
    t = np.linspace(0.0, 1.0, xf, dtype=np.float64)
    w_in = np.sin(t * math.pi * 0.5)
    w_out = np.cos(t * math.pi * 0.5)
    out[:xf] = out[:xf] * w_in + sig[n:n + xf] * w_out
    return out


def gen_campfire_loop(dur_sec: float = 6.0):
    rng = np.random.default_rng(3001)
    xf = 0.5
    n = int((dur_sec + xf) * SR)
    t = np.arange(n, dtype=np.float64) / SR

    # 1) Warm low-frequency flame rumble (bandpass 45..260 Hz, gently breathing)
    raw1 = rng.standard_normal(n)
    rumble = one_pole_hp(one_pole_lp(raw1, 260.0), 45.0)
    mod1 = 0.65 + 0.35 * one_pole_lp(rng.standard_normal(n), 2.8) * 3.5
    mod1 = np.clip(mod1, 0.35, 1.45)
    rumble *= mod1 * 2.2

    # 2) Mid-high flame whoosh/hiss (bandpass 350..2200 Hz, flickering)
    raw2 = rng.standard_normal(n)
    whoosh = one_pole_hp(one_pole_lp(raw2, 2200.0), 350.0)
    mod2 = 0.55 + 0.45 * one_pole_lp(rng.standard_normal(n), 5.5) * 4.0
    whoosh *= np.clip(mod2, 0.2, 1.5) * 0.42

    # 3) Organic dry-wood crackles & sharp resin pops
    crackles = np.zeros(n, dtype=np.float64)
    num_pops = int(dur_sec * 16)
    for _ in range(num_pops):
        pos = int(rng.integers(200, n - 1800))
        amp = float(rng.uniform(0.18, 0.95)) ** 1.4
        decay_ms = float(rng.uniform(3.5, 16.0))
        plen = int(decay_ms * 0.001 * SR * 4.0)
        plen = min(plen, n - pos)
        pt = np.arange(plen, dtype=np.float64) / SR
        env = np.exp(-pt / (decay_ms * 0.001))
        # Sharp woody snap + short high-freq resin tick
        freq = float(rng.uniform(1400.0, 4800.0))
        burst = (rng.standard_normal(plen) * 0.7 + np.sin(2.0 * math.pi * freq * pt) * 0.3) * env
        burst = one_pole_hp(burst, 700.0)
        crackles[pos:pos + plen] += burst * amp

    # Soft resonant ember crackle cluster
    mix = rumble * 0.75 + whoosh * 0.45 + crackles * 0.85
    # Gentle saturation for warm analog fire body
    mix = np.tanh(mix * 1.15)
    loop = make_seamless_loop(mix, xfade_sec=xf)
    save_wav("SFX_Campfire_Loop.wav", loop)


def gen_cook_sizzle_loop(dur_sec: float = 4.0):
    rng = np.random.default_rng(3002)
    xf = 0.35
    n = int((dur_sec + xf) * SR)

    # Steady fine grease/meat sizzle (high-passed 2200..9500 Hz)
    raw = rng.standard_normal(n)
    sizzle = one_pole_hp(one_pole_lp(raw, 9500.0), 2200.0)
    # Rapid sizzling micro-modulation
    env = 0.72 + 0.28 * np.clip(one_pole_lp(rng.standard_normal(n), 14.0) * 6.0, -1.0, 1.0)
    sizzle *= env * 0.55

    # Dense fat-droplet micro-pops
    pops = np.zeros(n, dtype=np.float64)
    num_drops = int(dur_sec * 42)
    for _ in range(num_drops):
        pos = int(rng.integers(100, n - 600))
        amp = float(rng.uniform(0.10, 0.55))
        plen = int(rng.uniform(0.004, 0.015) * SR)
        plen = min(plen, n - pos)
        pt = np.arange(plen, dtype=np.float64) / SR
        penv = np.exp(-pt / 0.0025)
        burst = one_pole_hp(rng.standard_normal(plen), 3200.0) * penv
        pops[pos:pos + plen] += burst * amp

    # Subtle warm pan resonance around 800..1800 Hz
    mid = one_pole_hp(one_pole_lp(rng.standard_normal(n), 1800.0), 750.0) * 0.14
    mix = np.tanh((sizzle + pops * 0.7 + mid) * 1.1)
    loop = make_seamless_loop(mix, xfade_sec=xf)
    save_wav("SFX_Cook_Sizzle_Loop.wav", loop)


if __name__ == "__main__":
    gen_campfire_loop()
    gen_cook_sizzle_loop()
    print("ALL T30 AUDIO GENERATED")
