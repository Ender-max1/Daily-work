"""Procedural music + SFX (numpy/scipy) and the final mix with narration ducking.
All audio is synthesized here, so it is original and license-free."""
import numpy as np, wave, json, sys, os
from scipy import signal

SR = 44100
rng = np.random.default_rng(7)


def t_(d):
    return np.arange(int(d * SR)) / SR


def env_adsr(n, a=0.01, d=0.1, s=0.6, r=0.2):
    e = np.ones(n) * s
    A, Dd, R = int(a * SR), int(d * SR), int(r * SR)
    A = min(A, n)
    e[:A] = np.linspace(0, 1, A)
    e[A:A + Dd] = np.linspace(1, s, len(e[A:A + Dd]))
    if R < n:
        e[-R:] *= np.linspace(1, 0, R)
    return e


def lp(x, fc, order=2):
    b, a = signal.butter(order, min(fc / (SR / 2), 0.99), "low")
    return signal.lfilter(b, a, x)


def hp(x, fc, order=2):
    b, a = signal.butter(order, min(fc / (SR / 2), 0.99), "high")
    return signal.lfilter(b, a, x)


def bp(x, f1, f2, order=2):
    b, a = signal.butter(order, [f1 / (SR / 2), min(f2 / (SR / 2), 0.99)], "band")
    return signal.lfilter(b, a, x)


def reverb(x, dur=2.0, mix=0.3, damp=3000):
    n = int(dur * SR)
    ir = rng.standard_normal(n) * np.exp(-np.linspace(0, 7, n))
    ir = lp(ir, damp)
    ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
    wet = signal.fftconvolve(x, ir)[:len(x)]
    return x * (1 - mix) + wet * mix * 0.8


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def pluck(f, d=0.5, bright=0.5):
    t = t_(d)
    x = np.zeros_like(t)
    for h in range(1, 6):
        x += (bright ** (h - 1)) * np.sin(2 * np.pi * f * h * t) / h
    return x * np.exp(-t * (6 + 4 * (1 - bright)))


def bell(f, d=2.0):
    t = t_(d)
    x = np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 3) + 0.2 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 6)
    return x * np.exp(-t * 2.2)


def pad(freqs, d, det=0.004, cutoff=1200):
    t = t_(d)
    x = np.zeros_like(t)
    for f in freqs:
        for dd in (-det, 0, det):
            ph = rng.uniform(0, 2 * np.pi)
            x += signal.sawtooth(2 * np.pi * f * (1 + dd) * t + ph) * 0.3
    x = lp(x, cutoff)
    return x / (len(freqs) * 1.0)


def place(buf, x, at, gain=1.0):
    i = int(at * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(x))
    buf[i:j] += x[:j - i] * gain


# ------------------------------------------------------------------ music beds
def music(mood, dur):
    n = int(dur * SR) + SR
    out = np.zeros(n)
    if mood == "creepy":
        t = np.arange(n) / SR
        drone = 0.5 * np.sin(2 * np.pi * 55 * t) + 0.3 * np.sin(2 * np.pi * 55.4 * t) + 0.25 * np.sin(2 * np.pi * 82.6 * t + np.sin(t * 0.3))
        drone += 0.15 * lp(rng.standard_normal(n), 300)
        drone *= 0.6 + 0.4 * np.sin(2 * np.pi * 0.07 * t) ** 2
        out += drone * 0.5
        # music box in minor, sparse
        scale = [69, 72, 76, 75, 71, 74, 68, 64]
        k = 0
        tt = 1.0
        while tt < dur:
            out_note = bell(mtof(scale[k % len(scale)] + 12), 2.5) * 0.18
            place(out, out_note, tt)
            k += 1
            tt += 1.25 if k % 4 else 2.5
        # high eerie glide
        for g0 in np.arange(6, dur, 14):
            gd = 4.0
            tg = t_(gd)
            f = np.linspace(1400, 1150, len(tg))
            g = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * tg / gd) ** 2 * 0.05
            place(out, g, g0)
        out = reverb(out, 3.0, 0.45)
    elif mood == "comedic":
        bpm = 116
        beat = 60 / bpm
        prog = [(60, [64, 67, 72]), (65, [69, 72, 77]), (67, [71, 74, 79]), (60, [64, 67, 72])]
        melody = [72, 74, 76, 79, 76, 74, 72, 67, 69, 72, 74, 72, 76, 74, 72, None]
        i = 0
        tt = 0.0
        while tt < dur:
            bar = (i // 4) % 4
            root, chord = prog[bar]
            # bass: root on 1 & 3, fifth on 2 & 4 (staccato pluck)
            bn = root - 24 if i % 2 == 0 else root - 17
            place(out, pluck(mtof(bn), 0.3, 0.3) * 0.5, tt)
            # marimba melody on 8ths
            for h in range(2):
                m = melody[(i * 2 + h) % len(melody)]
                if m is not None and (i * 2 + h) % 3 != 2:
                    place(out, pluck(mtof(m), 0.25, 0.7) * 0.22, tt + h * beat / 2 + (0.02 if h else 0))
            # offbeat chord stab
            if i % 2 == 1:
                st = sum(pluck(mtof(c), 0.18, 0.5) for c in chord) * 0.08
                place(out, st, tt)
            # tick
            place(out, hp(rng.standard_normal(int(0.03 * SR)), 6000) * np.exp(-np.arange(int(0.03 * SR)) / 300) * 0.05, tt + beat / 2)
            i += 1
            tt += beat
        out = reverb(out, 1.0, 0.15)
    elif mood == "mystery":
        bpm = 92
        beat = 60 / bpm
        arp = [57, 60, 64, 67, 64, 60]
        chords = [[45, 57, 60, 64], [41, 53, 57, 60], [43, 55, 59, 62], [40, 52, 56, 59]]
        tt = 0.0
        i = 0
        while tt < dur:
            ch = chords[(i // 12) % 4]
            if i % 12 == 0:
                place(out, pad([mtof(c) for c in ch], beat * 6 + 1, cutoff=900) * env_adsr(int((beat * 6 + 1) * SR), 0.8, 0.5, 0.8, 1.0) * 0.35, tt)
            m = ch[1] + [0, 3, 7, 12, 7, 3][i % 6]
            place(out, pluck(mtof(m + 12), 0.4, 0.6) * 0.14, tt)
            if i % 2 == 0:
                place(out, hp(rng.standard_normal(int(0.02 * SR)), 3000) * np.exp(-np.arange(int(0.02 * SR)) / 200) * 0.06, tt)
            i += 1
            tt += beat / 2
        out = reverb(out, 2.0, 0.35)
    else:  # wholesome
        bpm = 80
        beat = 60 / bpm
        chords = [[60, 64, 67], [67, 71, 74], [69, 72, 76], [65, 69, 72]]
        tt = 0.0
        i = 0
        while tt < dur:
            ch = chords[(i // 8) % 4]
            if i % 8 == 0:
                L = beat * 4 + 1.5
                place(out, pad([mtof(c - 12) for c in ch], L, det=0.003, cutoff=1500) * env_adsr(int(L * SR), 0.6, 0.3, 0.8, 1.2) * 0.3, tt)
                place(out, pluck(mtof(ch[0] - 24), 1.2, 0.3) * 0.35, tt)
            m = ch[[0, 1, 2, 1][i % 4]] + 12
            place(out, (pluck(mtof(m), 0.9, 0.55) * 0.16), tt)
            if i % 8 == 6:
                place(out, bell(mtof(ch[2] + 24), 1.5) * 0.05, tt)
            i += 1
            tt += beat / 2
        out = reverb(out, 2.2, 0.35)
    out = out[:int(dur * SR)]
    # fade in/out
    fi = int(0.5 * SR)
    out[:fi] *= np.linspace(0, 1, fi)
    fo = int(2.0 * SR)
    out[-fo:] *= np.linspace(1, 0, fo)
    return out / (np.max(np.abs(out)) + 1e-9) * 0.5


# ------------------------------------------------------------------ sfx
def noise(d):
    return rng.standard_normal(int(d * SR))


def step(heavy=False):
    d = 0.12 if not heavy else 0.2
    x = lp(noise(d), 900 if not heavy else 350) * np.exp(-np.linspace(0, 9, int(d * SR)))
    th = np.sin(2 * np.pi * (90 if not heavy else 55) * t_(d)) * np.exp(-np.linspace(0, 12, int(d * SR)))
    return (x * 0.7 + th * 0.8) * (1.0 if not heavy else 1.4)


def sfx(name):
    if name == "footsteps_walk":
        out = np.zeros(int(3.2 * SR))
        for k in range(6):
            place(out, step() * rng.uniform(0.6, 0.9), k * 0.52)
        return out * 0.6
    if name == "footsteps_run":
        out = np.zeros(int(3.0 * SR))
        for k in range(11):
            place(out, step() * rng.uniform(0.7, 1.0), k * 0.27)
        return out * 0.7
    if name == "footsteps_heavy":
        out = np.zeros(int(2.4 * SR))
        for k in range(3):
            place(out, step(True), k * 0.62)
        return reverb(out, 1.2, 0.4) * 0.9
    if name == "knock":
        out = np.zeros(int(1.2 * SR))
        for k in range(3):
            d = 0.09
            x = lp(noise(d), 1400) * np.exp(-np.linspace(0, 10, int(d * SR))) + np.sin(2 * np.pi * 180 * t_(d)) * np.exp(-np.linspace(0, 14, int(d * SR)))
            place(out, x, k * 0.21)
        return out
    if name == "door_slam":
        d = 0.6
        x = lp(noise(d), 500) * np.exp(-np.linspace(0, 10, int(d * SR))) + 1.2 * np.sin(2 * np.pi * 70 * t_(d)) * np.exp(-np.linspace(0, 9, int(d * SR)))
        return reverb(x, 1.0, 0.3)
    if name == "door_creak":
        d = 1.2
        f = 300 + 120 * np.sin(np.linspace(0, 9, int(d * SR))) + np.linspace(0, 200, int(d * SR))
        x = signal.sawtooth(2 * np.pi * np.cumsum(f) / SR) * (0.5 + 0.5 * np.sin(np.linspace(0, 80, int(d * SR))) ** 2)
        return bp(x, 400, 2500) * np.sin(np.linspace(0, np.pi, int(d * SR))) * 0.4
    if name == "lock":
        d = 0.08
        return hp(noise(d), 2000) * np.exp(-np.linspace(0, 12, int(d * SR))) * 0.8
    if name == "lamp_off":
        d = 0.5
        x = np.sin(2 * np.pi * 120 * t_(d)) * 0.4 * (np.sin(2 * np.pi * 11 * t_(d)) > 0)
        x[-int(0.25 * SR):] = 0
        clunk = lp(noise(0.15), 600) * np.exp(-np.linspace(0, 8, int(0.15 * SR)))
        out = np.zeros(int(d * SR))
        out += x
        place(out, clunk * 1.2, 0.25)
        return out
    if name == "buzz":
        d = 0.8
        return (signal.sawtooth(2 * np.pi * 120 * t_(d)) * 0.25 * np.exp(-np.linspace(0, 3, int(d * SR))))
    if name == "whoosh":
        d = 0.7
        x = noise(d)
        f = np.linspace(400, 3000, int(d * SR))
        y = np.zeros_like(x)
        for k in range(0, len(x), 2048):
            seg = x[k:k + 2048]
            y[k:k + 2048] = bp(seg, f[k] * 0.7, f[k] * 1.3)
        return y * np.sin(np.linspace(0, np.pi, len(y))) ** 2 * 1.2
    if name == "drone_hit":
        d = 3.0
        t = t_(d)
        x = (np.sin(2 * np.pi * 41 * t) + 0.5 * np.sin(2 * np.pi * 61.7 * t) + 0.3 * lp(noise(d), 200)) * np.exp(-t * 1.2)
        return reverb(x, 2.5, 0.4) * 0.9
    if name == "stinger_soft":
        d = 3.5
        t = t_(d)
        x = sum(bell(mtof(m), d) for m in (57, 60, 64, 71)) * 0.25
        x += np.sin(2 * np.pi * 55 * t) * np.exp(-t * 0.8) * 0.5
        return reverb(x, 3.0, 0.5)
    if name == "stinger_comedy":  # trombone-ish wah wah
        out = np.zeros(int(2.2 * SR))
        for k, m in enumerate([58, 57, 56, 55]):
            d = 0.45 if k < 3 else 0.9
            t = t_(d)
            vib = 1 + (0.01 * np.sin(2 * np.pi * 6 * t) if k == 3 else 0)
            x = signal.sawtooth(2 * np.pi * mtof(m - 12) * vib * t) * env_adsr(len(t), 0.03, 0.1, 0.8, 0.1)
            place(out, lp(x, 1200) * 0.5, k * 0.45)
        return out
    if name == "stinger_reveal":
        d = 3.0
        t = t_(d)
        x = sum(bell(mtof(m), d) for m in (72, 76, 79, 84)) * 0.2
        x += pad([mtof(60), mtof(64), mtof(67)], d, cutoff=2000) * np.exp(-t * 0.7) * 0.5
        return reverb(x, 2.5, 0.4)
    if name == "trumpet":
        out = np.zeros(int(1.6 * SR))
        for k, (m, d) in enumerate([(67, 0.18), (67, 0.18), (72, 0.9)]):
            t = t_(d)
            x = sum(signal.sawtooth(2 * np.pi * mtof(m) * h * t) / h for h in (1, 2)) * env_adsr(len(t), 0.02, 0.05, 0.8, 0.08)
            place(out, bp(x, 300, 3500) * 0.4, [0, 0.2, 0.4][k])
        return reverb(out, 1.5, 0.3)
    if name == "trumpet_warmup":
        d = 1.8
        f = mtof(60) * (1 + 0.06 * np.sin(np.linspace(0, 12, int(d * SR))))
        x = signal.sawtooth(2 * np.pi * np.cumsum(f) / SR) * env_adsr(int(d * SR), 0.2, 0.2, 0.7, 0.4)
        return bp(x, 300, 2500) * 0.35
    if name == "drums":
        out = np.zeros(int(3.0 * SR))
        for k in range(16):
            d = 0.15
            x = lp(noise(d), 1200) * np.exp(-np.linspace(0, 9, int(d * SR))) + np.sin(2 * np.pi * 110 * t_(d)) * np.exp(-np.linspace(0, 10, int(d * SR)))
            place(out, x * (1.0 if k % 4 == 0 else 0.6), k * 0.18)
        return reverb(out, 1.0, 0.2) * 0.8
    if name == "boing":
        d = 0.6
        f = 200 + 400 * np.exp(-np.linspace(0, 5, int(d * SR))) * (1 + 0.3 * np.sin(np.linspace(0, 60, int(d * SR))))
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-np.linspace(0, 4, int(d * SR))) * 0.6
    if name == "pop":
        d = 0.12
        f = np.linspace(900, 300, int(d * SR))
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-np.linspace(0, 8, int(d * SR))) * 0.7
    if name == "crowd_cheer":
        d = 2.5
        x = bp(noise(d), 500, 3000) * (0.6 + 0.4 * np.sin(np.linspace(0, 20, int(d * SR))) ** 2)
        return x * np.sin(np.linspace(0, np.pi, int(d * SR))) * 0.5
    if name == "ding":
        return bell(mtof(84), 1.5) * 0.5
    if name == "paper":
        d = 0.5
        x = hp(noise(d), 2500) * (np.abs(np.sin(np.linspace(0, 30, int(d * SR)))) ** 4)
        return x * 0.5
    if name == "heartbeat":
        out = np.zeros(int(4.0 * SR))
        for k in range(5):
            for o, g in ((0, 1.0), (0.18, 0.7)):
                d = 0.15
                x = np.sin(2 * np.pi * 50 * t_(d)) * np.exp(-np.linspace(0, 8, int(d * SR)))
                place(out, x * g, k * 0.8 + o)
        return out * 1.2
    if name == "engine_away":
        d = 3.0
        t = t_(d)
        x = signal.sawtooth(2 * np.pi * (48 + 6 * t) * t) * 0.5 + lp(noise(d), 300) * 0.5
        return lp(x, 700) * np.exp(-t * 0.9) * 0.6
    if name == "wind":
        d = 4.0
        return bp(noise(d), 300, 1200) * (0.5 + 0.5 * np.sin(np.linspace(0, 3, int(d * SR)))) * 0.3
    if name == "birds":
        out = np.zeros(int(3.0 * SR))
        for k in range(6):
            d = 0.15
            f = np.linspace(3000, 4200, int(d * SR)) + 300 * np.sin(np.linspace(0, 30, int(d * SR)))
            place(out, np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.linspace(0, np.pi, int(d * SR))) * 0.15, rng.uniform(0, 2.6))
        return out
    if name == "clock":
        out = np.zeros(int(3.0 * SR))
        for k in range(6):
            place(out, hp(noise(0.02), 3000) * 0.4, k * 0.5)
        return out
    raise KeyError(name)


def read_wav(p):
    with wave.open(p) as w:
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    if sr != SR:
        a = signal.resample_poly(a, SR, sr)
    return a


def write_wav(p, a):
    a = np.clip(a, -1, 1)
    if a.ndim == 1:
        a = np.stack([a, a], 1)
    with wave.open(p, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((a * 32767).astype(np.int16).tobytes())


def mix(TL, out_path):
    dur = TL["total_frames"] / TL["fps"]
    n = int(dur * SR)
    vo = np.zeros(n)
    voice_mask = np.zeros(n)
    for L in TL["lines"]:
        a = read_wav(L["wav"])
        a = a / (np.max(np.abs(a)) + 1e-9) * 0.85
        # light warmth: tiny room reverb for narrator presence
        a = reverb(a, 0.4, 0.08)
        place(vo, a, L["start"])
        i, j = int(L["start"] * SR), int((L["start"] + L["dur"]) * SR)
        voice_mask[i:j] = 1
    # duck envelope (smoothed)
    duck = 1.0 - 0.72 * voice_mask
    k = int(0.25 * SR)
    duck = np.convolve(duck, np.ones(k) / k, mode="same")
    mus = music(TL["music"], dur) * 0.55
    for st in TL.get("stingers", []):  # drop the music out right before the twist
        i = int((st - 0.5) * SR)
        j = int((st + 1.8) * SR)
        g = np.ones(n)
        if 0 < i < n:
            g[i:min(n, j)] = 0.15
            g = np.convolve(g, np.ones(int(0.2 * SR)) / int(0.2 * SR), mode="same")
            mus = mus * g[:len(mus)]
    mus = mus[:n] * duck[:len(mus[:n])]
    fx = np.zeros(n)
    for e in TL["sfx"]:
        try:
            x = sfx(e["name"])
        except KeyError:
            print("unknown sfx", e["name"])
            continue
        x = x / (np.max(np.abs(x)) + 1e-9) * 0.55 * e.get("gain", 1.0)
        place(fx, x, e["t"])
    full = vo * 1.0 + mus + fx * 0.8
    full = full / (np.max(np.abs(full)) + 1e-9) * 0.9
    write_wav(out_path, full)
    return out_path


if __name__ == "__main__":
    TL = json.load(open(sys.argv[1]))
    mix(TL, sys.argv[2])
