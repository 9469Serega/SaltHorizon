"""T50: Generate 48 kHz 16-bit PCM underwater & predator audio WAVs (zero DC offset, seamless loops)."""
import os
import wave
import numpy as np

OUT_DIR = r"C:\SaltHorizon\Intermediate\T50_Audio"
os.makedirs(OUT_DIR, exist_ok=True)
SR = 48000


def write_wav(path: str, samples: np.ndarray):
    s = samples.astype(np.float64)
    s -= np.mean(s)
    peak = np.max(np.abs(s))
    if peak > 0.92:
        s *= 0.92 / peak
    pcm = np.clip(s * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def lowpass(x: np.ndarray, cutoff_hz: float) -> np.ndarray:
    freqs = np.fft.rfftfreq(len(x), 1.0 / SR)
    spec = np.fft.rfft(x)
    h = 1.0 / np.sqrt(1.0 + (freqs / max(1.0, cutoff_hz)) ** 4)
    return np.fft.irfft(spec * h, n=len(x))


def bandpass(x: np.ndarray, lo_hz: float, hi_hz: float) -> np.ndarray:
    freqs = np.fft.rfftfreq(len(x), 1.0 / SR)
    spec = np.fft.rfft(x)
    h_hi = 1.0 / np.sqrt(1.0 + (freqs / max(1.0, hi_hz)) ** 4)
    h_lo = 1.0 - 1.0 / np.sqrt(1.0 + (freqs / max(1.0, lo_hz)) ** 4)
    return np.fft.irfft(spec * h_hi * h_lo, n=len(x))


def make_loop_seamless(x: np.ndarray, xf_sec: float = 0.6) -> np.ndarray:
    n_xf = int(xf_sec * SR)
    body = x[:-n_xf].copy()
    tail = x[-n_xf:]
    w = np.linspace(0.0, 1.0, n_xf, dtype=np.float64)
    fade_in = np.sin(w * np.pi * 0.5) ** 2
    fade_out = np.cos(w * np.pi * 0.5) ** 2
    body[:n_xf] = body[:n_xf] * fade_in + tail * fade_out
    return body


# 1. SFX_Underwater_Ambience_Loop (10s seamless: deep muffled ocean swell + distant reef crackle + soft bubbles)
rng = np.random.default_rng(5001)
dur = 10.6
n_tot = int(dur * SR)
t = np.arange(n_tot) / SR
white = rng.standard_normal(n_tot)
deep_rumble = lowpass(white, 155.0) * (0.42 + 0.14 * np.sin(2.0 * np.pi * t * 0.22))
mid_current = bandpass(rng.standard_normal(n_tot), 140.0, 480.0) * 0.16

# Subtle tropical snapping-shrimp reef crackle (very iconic Stranded Deep underwater detail!)
crackle = np.zeros(n_tot, dtype=np.float64)
for _ in range(140):
    pos = int(rng.integers(200, n_tot - 400))
    clen = int(rng.integers(35, 95))
    ct = np.arange(clen) / SR
    f0 = float(rng.uniform(1600.0, 3400.0))
    crackle[pos:pos + clen] += np.sin(2.0 * np.pi * f0 * ct) * np.exp(-ct * 110.0) * float(rng.uniform(0.025, 0.065))

# Gentle rising bubbles
bubbles = np.zeros(n_tot, dtype=np.float64)
for _ in range(28):
    pos = int(rng.integers(400, n_tot - 3600))
    blen = int(rng.integers(900, 2600))
    bt = np.arange(blen) / SR
    f_start = float(rng.uniform(280.0, 520.0))
    f_end = f_start * float(rng.uniform(1.35, 1.75))
    phase = 2.0 * np.pi * (f_start * bt + 0.5 * (f_end - f_start) * bt * bt / (blen / SR))
    env = np.sin(np.pi * bt / (blen / SR)) ** 1.6
    bubbles[pos:pos + blen] += np.sin(phase) * env * float(rng.uniform(0.04, 0.09))

amb = make_loop_seamless(deep_rumble + mid_current + crackle + bubbles, xf_sec=0.6)
write_wav(os.path.join(OUT_DIR, "SFX_Underwater_Ambience_Loop.wav"), amb)


# 2. SFX_Barracuda_Bite (0.65s: swift water lunge + sharp jaw snap + turbulent burst)
rng = np.random.default_rng(5002)
n_bite = int(0.65 * SR)
tb = np.arange(n_bite) / SR
lunge = bandpass(rng.standard_normal(n_bite), 120.0, 620.0) * np.exp(-((tb - 0.10) / 0.09) ** 2) * 0.55
snap_t = np.maximum(0.0, tb - 0.14)
snap_mask = (tb >= 0.14).astype(np.float64)
snap = (
    np.sin(2.0 * np.pi * 240.0 * snap_t * np.exp(-snap_t * 14.0)) * np.exp(-snap_t * 42.0) * 0.72
    + bandpass(rng.standard_normal(n_bite), 700.0, 2800.0) * np.exp(-snap_t * 36.0) * 0.65
) * snap_mask
churn = lowpass(rng.standard_normal(n_bite), 340.0) * np.exp(-((tb - 0.28) / 0.18) ** 2) * 0.42
bite = (lunge + snap + churn) * np.clip(1.0 - np.maximum(0.0, tb - 0.52) / 0.13, 0.0, 1.0)
write_wav(os.path.join(OUT_DIR, "SFX_Barracuda_Bite.wav"), bite)


# 3. SFX_Swim_Stroke_01..03 (3 natural breaststroke water-sweep variations)
for idx in range(1, 4):
    rng = np.random.default_rng(5010 + idx)
    n_sw = int(0.75 * SR)
    ts = np.arange(n_sw) / SR
    peak_t = 0.20 + 0.03 * (idx - 2)
    env = np.exp(-((ts - peak_t) / 0.15) ** 2) * np.clip(ts / 0.04, 0.0, 1.0)
    lo_sweep = lowpass(rng.standard_normal(n_sw), 320.0 + idx * 35.0) * env * 0.62
    hi_foam = bandpass(rng.standard_normal(n_sw), 500.0, 1900.0) * np.exp(-((ts - (peak_t + 0.06)) / 0.12) ** 2) * 0.34
    stroke = (lo_sweep + hi_foam) * np.clip(1.0 - np.maximum(0.0, ts - 0.62) / 0.13, 0.0, 1.0)
    write_wav(os.path.join(OUT_DIR, f"SFX_Swim_Stroke_0{idx}.wav"), stroke)

print("T50: GENERATED 5 UNDERWATER AUDIO WAVS OK ->", OUT_DIR)
