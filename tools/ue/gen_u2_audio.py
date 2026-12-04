"""Generate clean 48kHz 16-bit mono procedural U2 action & raft audio (zero DC offset, smooth fade envelopes)."""
import math
import os
import random
import struct
import wave

OUT_DIR = "C:/SaltHorizon/logs/audio_u2"
os.makedirs(OUT_DIR, exist_ok=True)
SR = 48000


def save_wav(name: str, samples: list):
    # Remove any residual DC offset and apply 4ms fade-in/fade-out to prevent pops
    n = len(samples)
    if n == 0:
        return
    mean = sum(samples) / n
    clean = [s - mean for s in samples]
    fade = min(int(SR * 0.004), n // 4)
    for i in range(fade):
        w = i / max(1, fade)
        clean[i] *= w
        clean[n - 1 - i] *= w
    peak = max(1e-6, max(abs(s) for s in clean))
    scale = 0.88 / peak
    pcm = bytearray()
    for s in clean:
        v = int(max(-32767, min(32767, s * scale * 32767.0)))
        pcm += struct.pack("<h", v)
    path = os.path.join(OUT_DIR, f"{name}.wav")
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(bytes(pcm))
    print(f"Wrote {name}.wav ({n / SR:.2f}s)")


def lowpass(buf: list, alpha: float) -> list:
    out = [0.0] * len(buf)
    y = 0.0
    for i, x in enumerate(buf):
        y += alpha * (x - y)
        out[i] = y
    return out


def gen_hook_throw():
    rng = random.Random(2701)
    n = int(SR * 0.48)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    whoosh = lowpass(raw, 0.14)
    out = []
    for i in range(n):
        t = i / SR
        env = math.sin(min(1.0, t / 0.48) * math.pi) ** 1.4
        # Rising rope whistle + snap
        whistle = math.sin(math.tau * (420.0 + 520.0 * (t / 0.48)) * t) * 0.18 * math.exp(-t * 5.0)
        rope_zip = (raw[i] - whoosh[i]) * 0.25 * math.exp(-abs(t - 0.14) * 14.0)
        out.append((whoosh[i] * 0.85 + whistle + rope_zip) * env)
    save_wav("SFX_Hook_Throw", out)


def gen_water_splash(idx: int):
    rng = random.Random(2710 + idx)
    dur = 0.72 + idx * 0.06
    n = int(SR * dur)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    low = lowpass(raw, 0.06)
    mid = lowpass(raw, 0.24)
    out = []
    # Bubble droplets
    bubbles = [(rng.uniform(0.06, 0.45), rng.uniform(520.0, 1250.0), rng.uniform(0.025, 0.06)) for _ in range(14)]
    for i in range(n):
        t = i / SR
        # Deep water plunge thump at t=0..0.12s
        thump = math.sin(math.tau * (145.0 * math.exp(-t * 9.0) + 45.0) * t) * math.exp(-t * 18.0) * 0.65
        # Spray hiss peaking at 0.06s and decaying softly
        spray_env = (1.0 - math.exp(-t * 45.0)) * math.exp(-t * 4.2)
        spray = (mid[i] - low[i] * 0.5) * spray_env * 1.15
        bub = 0.0
        for bt, bf, bd in bubbles:
            dt = t - bt
            if 0.0 <= dt < bd:
                f = bf * (1.0 + 0.65 * (dt / bd))
                bub += math.sin(math.tau * f * dt) * math.sin((dt / bd) * math.pi) * 0.12
        out.append(thump + spray + bub)
    save_wav(f"SFX_Water_Splash_0{idx}", out)


def gen_raft_build(idx: int):
    rng = random.Random(2720 + idx)
    n = int(SR * 0.44)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    wood_n = lowpass(raw, 0.16)
    out = []
    f0 = 115.0 + idx * 14.0
    for i in range(n):
        t = i / SR
        # Heavy wooden beam seat thud + secondary hammer tap at 0.15s
        thud1 = (math.sin(math.tau * f0 * t) + 0.45 * math.sin(math.tau * f0 * 2.3 * t)) * math.exp(-t * 24.0)
        t2 = t - 0.14
        thud2 = 0.0
        if t2 >= 0.0:
            thud2 = (math.sin(math.tau * (f0 * 1.35) * t2) + 0.4 * wood_n[i]) * math.exp(-t2 * 28.0) * 0.72
        # Rope tighten creak at 0.22..0.38s
        creak = wood_n[i] * math.exp(-abs(t - 0.28) * 18.0) * 0.35
        out.append(thud1 * 0.9 + thud2 + creak + wood_n[i] * math.exp(-t * 30.0) * 0.5)
    save_wav(f"SFX_Raft_Build_0{idx}", out)


def gen_raft_break():
    rng = random.Random(2730)
    n = int(SR * 0.50)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    lp = lowpass(raw, 0.22)
    out = []
    cracks = [0.02, 0.08, 0.14, 0.23]
    for i in range(n):
        t = i / SR
        s = 0.0
        for ct in cracks:
            dt = t - ct
            if 0.0 <= dt < 0.09:
                s += (raw[i] * 0.6 + math.sin(math.tau * 310.0 * dt) * 0.4) * math.exp(-dt * 42.0)
        s += lp[i] * math.exp(-t * 7.0) * 0.45
        out.append(s)
    save_wav("SFX_Raft_Break", out)


def gen_raft_creak_loop():
    rng = random.Random(2740)
    dur = 8.0
    n = int(SR * dur)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    water_lap = lowpass(raw, 0.045)
    out = [0.0] * n
    # Gentle seamless ocean swell lapping under logs + occasional soft timber creaks
    creak_times = [1.1, 3.6, 5.9]
    for i in range(n):
        t = i / SR
        # Seamless periodic swell (2 cycles in 8s)
        swell = 0.55 + 0.45 * math.sin(math.tau * (t / dur) * 2.0)
        val = water_lap[i] * 0.45 * swell
        for ct in creak_times:
            dt = t - ct
            if 0.0 <= dt < 0.55:
                env = math.sin((dt / 0.55) * math.pi) ** 2
                # Warm low wooden groan
                freq = 78.0 + 26.0 * math.sin(dt * 9.0)
                groan = (math.sin(math.tau * freq * dt) + 0.5 * math.sin(math.tau * freq * 2.02 * dt)) * 0.22
                val += groan * env
        out[i] = val
    # Crossfade last 0.25s into start for 100% seamless loop
    xf = int(SR * 0.25)
    for i in range(xf):
        w = i / xf
        out[i] = out[i] * w + out[n - xf + i] * (1.0 - w)
    save_wav("SFX_Raft_Creak_Loop", out[: n - xf])


def gen_tool_swing(idx: int):
    rng = random.Random(2750 + idx)
    n = int(SR * 0.26)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    lp = lowpass(raw, 0.16 + idx * 0.04)
    out = []
    for i in range(n):
        t = i / SR
        env = math.sin(min(1.0, t / 0.26) * math.pi) ** 1.6
        tone = math.sin(math.tau * (260.0 - 110.0 * (t / 0.26)) * t) * 0.14
        out.append((lp[i] * 0.9 + tone) * env)
    save_wav(f"SFX_Tool_Swing_0{idx}", out)


def gen_coconut_crack():
    rng = random.Random(2760)
    n = int(SR * 0.42)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    lp = lowpass(raw, 0.20)
    out = []
    for i in range(n):
        t = i / SR
        # Sharp woody shell crack at t=0 + hollow knock + brief water slosh
        crack = (math.sin(math.tau * 340.0 * t) + 0.6 * math.sin(math.tau * 690.0 * t) + raw[i] * 0.5) * math.exp(-t * 34.0)
        slosh = lp[i] * max(0.0, math.sin(min(1.0, max(0.0, (t - 0.07) / 0.30)) * math.pi)) * 0.35
        out.append(crack * 0.95 + slosh)
    save_wav("SFX_Coconut_Crack", out)


def gen_fish_catch():
    rng = random.Random(2770)
    n = int(SR * 0.54)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    mid = lowpass(raw, 0.22)
    out = []
    for i in range(n):
        t = i / SR
        # Crisp spear strike + twin tail splash flops
        hit = math.sin(math.tau * 210.0 * t) * math.exp(-t * 32.0) * 0.55
        flop1 = mid[i] * math.exp(-abs(t - 0.12) * 18.0) * 0.95
        flop2 = mid[i] * math.exp(-abs(t - 0.28) * 14.0) * 0.72
        out.append(hit + flop1 + flop2)
    save_wav("SFX_Fish_Catch", out)


def gen_debris_pickup():
    rng = random.Random(2780)
    n = int(SR * 0.36)
    raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    lp = lowpass(raw, 0.14)
    out = []
    for i in range(n):
        t = i / SR
        scoop = lp[i] * math.sin(min(1.0, t / 0.36) * math.pi) * 0.75
        knock = math.sin(math.tau * 260.0 * t) * math.exp(-t * 25.0) * 0.45
        out.append(scoop + knock)
    save_wav("SFX_Debris_Pickup", out)


if __name__ == "__main__":
    gen_hook_throw()
    for k in (1, 2, 3):
        gen_water_splash(k)
    for k in (1, 2):
        gen_raft_build(k)
    gen_raft_break()
    gen_raft_creak_loop()
    for k in (1, 2):
        gen_tool_swing(k)
    gen_coconut_crack()
    gen_fish_catch()
    gen_debris_pickup()
    print("Generated all 13 U2 procedural audio WAVs OK.")
