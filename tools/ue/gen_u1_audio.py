"""Generate procedural 48kHz 16-bit WAV audio assets for Salt Horizon U1 (T14):
- SFX_Ocean_Surf_Loop.wav (12s seamless tropical surf & gentle wave roll)
- SFX_Island_Wind_Loop.wav (10s seamless warm trade-wind through palm fronds)
- SFX_Step_Sand_01..03.wav (soft dry coral sand footsteps)
- SFX_Step_Water_01..03.wav (shallow lagoon water splash footsteps)
- SFX_Item_Consume.wav (clean eat/drink sound for OnItemUsed)

Run: py -3 tools/ue/gen_u1_audio.py
"""

import math
import os
import random
import struct
import wave

OUT_DIR = "C:/SaltHorizon/logs/audio_gen"
os.makedirs(OUT_DIR, exist_ok=True)
SR = 48000


def write_wav_mono(path: str, samples: list):
    # Normalize softly with headroom
    peak = max((abs(s) for s in samples), default=1.0)
    scale = 0.88 / max(peak, 1e-6) if peak > 0.88 else 1.0
    pcm = bytearray(len(samples) * 2)
    for i, s in enumerate(samples):
        v = int(max(-32767, min(32767, s * scale * 32767.0)))
        struct.pack_into("<h", pcm, i * 2, v)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm)
    print(f"Wrote {os.path.basename(path)} ({len(samples)/SR:.2f}s)")


def lowpass_noise(n: int, alpha: float, rng: random.Random) -> list:
    out = [0.0] * n
    y = 0.0
    for i in range(n):
        x = rng.uniform(-1.0, 1.0)
        y += alpha * (x - y)
        out[i] = y
    return out


def make_seamless_loop(samples: list, fade_samples: int = 24000) -> list:
    """Overlap-add crossfade tail into head so loop click is 0."""
    n = len(samples)
    fade = min(fade_samples, n // 4)
    out = list(samples[: n - fade])
    for i in range(fade):
        t = i / float(fade)
        w = 0.5 - 0.5 * math.cos(math.pi * t)
        out[i] = out[i] * w + samples[n - fade + i] * (1.0 - w)
    return out


def gen_ocean_surf_loop():
    rng = random.Random(101)
    dur = 12.5
    n = int(SR * dur)
    rumble = lowpass_noise(n, 0.008, rng)
    foam = lowpass_noise(n, 0.085, rng)
    hiss = lowpass_noise(n, 0.22, rng)
    out = [0.0] * n
    # Two slow tropical wave cycles over 12s (~6s wave period)
    for i in range(n):
        t = i / float(SR)
        wave1 = 0.5 + 0.5 * math.sin(2.0 * math.pi * t / 6.0)
        wave2 = 0.5 + 0.5 * math.sin(2.0 * math.pi * t / 4.0 + 1.3)
        swell = 0.35 + 0.65 * (wave1 ** 1.8)
        wash = 0.15 + 0.85 * ((wave1 * 0.7 + wave2 * 0.3) ** 2.6)
        out[i] = rumble[i] * 2.2 * swell + foam[i] * 0.95 * wash + hiss[i] * 0.22 * (wash ** 1.5)
    looped = make_seamless_loop(out, int(SR * 0.5))
    write_wav_mono(os.path.join(OUT_DIR, "SFX_Ocean_Surf_Loop.wav"), looped)


def gen_island_wind_loop():
    rng = random.Random(202)
    dur = 10.5
    n = int(SR * dur)
    base = lowpass_noise(n, 0.025, rng)
    fronds = lowpass_noise(n, 0.16, rng)
    out = [0.0] * n
    for i in range(n):
        t = i / float(SR)
        gust = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t / 5.0))
        rustle = 0.30 + 0.70 * (0.5 + 0.5 * math.sin(2.0 * math.pi * t / 2.5 + 0.7))
        out[i] = base[i] * 1.1 * gust + fronds[i] * 0.42 * gust * rustle
    looped = make_seamless_loop(out, int(SR * 0.5))
    write_wav_mono(os.path.join(OUT_DIR, "SFX_Island_Wind_Loop.wav"), looped)


def gen_footsteps_sand():
    for idx in range(1, 4):
        rng = random.Random(300 + idx)
        n = int(SR * 0.24)
        grit = lowpass_noise(n, 0.18 + idx * 0.02, rng)
        thump = lowpass_noise(n, 0.015, rng)
        out = [0.0] * n
        for i in range(n):
            t = i / float(SR)
            env_thump = math.exp(-t * 32.0) * min(1.0, t / 0.008)
            env_grit = math.exp(-((t - 0.045) / 0.055) ** 2)
            out[i] = thump[i] * 2.5 * env_thump + grit[i] * 0.9 * env_grit
        write_wav_mono(os.path.join(OUT_DIR, f"SFX_Step_Sand_0{idx}.wav"), out)


def gen_footsteps_water():
    for idx in range(1, 4):
        rng = random.Random(400 + idx)
        n = int(SR * 0.36)
        splash = lowpass_noise(n, 0.26 + idx * 0.03, rng)
        body = lowpass_noise(n, 0.04, rng)
        out = [0.0] * n
        f0 = 260.0 + idx * 35.0
        for i in range(n):
            t = i / float(SR)
            env_sp = math.exp(-t * 11.5) * min(1.0, t / 0.012)
            bubble = math.sin(2.0 * math.pi * (f0 + t * 520.0) * t) * math.exp(-t * 24.0) * 0.18
            out[i] = splash[i] * 1.15 * env_sp + body[i] * 1.5 * env_sp + bubble
        write_wav_mono(os.path.join(OUT_DIR, f"SFX_Step_Water_0{idx}.wav"), out)


def gen_consume_sfx():
    rng = random.Random(505)
    n = int(SR * 0.35)
    crisp = lowpass_noise(n, 0.24, rng)
    out = [0.0] * n
    for i in range(n):
        t = i / float(SR)
        # Two crisp bites/gulps
        e1 = math.exp(-((t - 0.06) / 0.035) ** 2)
        e2 = math.exp(-((t - 0.19) / 0.045) ** 2) * 0.8
        tone = math.sin(2.0 * math.pi * (380.0 + 180.0 * t) * t) * 0.15 * (e1 + e2)
        out[i] = crisp[i] * (e1 + e2) * 0.9 + tone
    write_wav_mono(os.path.join(OUT_DIR, "SFX_Item_Consume.wav"), out)


if __name__ == "__main__":
    gen_ocean_surf_loop()
    gen_island_wind_loop()
    gen_footsteps_sand()
    gen_footsteps_water()
    gen_consume_sfx()
