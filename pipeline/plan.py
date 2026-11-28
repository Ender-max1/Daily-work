"""Story JSON -> per-line Piper TTS -> timeline.json (shot frame ranges driven by line durations)."""
import json, os, subprocess, sys, wave, re
import numpy as np

VOICES = "/opt/voices"
PIPER = "/opt/itt/bin/piper"


def wav_dur(p):
    with wave.open(p) as w:
        return w.getnframes() / w.getframerate()


def trim_wav(p, thresh=0.01, pad=0.04):
    with wave.open(p) as w:
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    idx = np.where(np.abs(a) > thresh)[0]
    if len(idx):
        s = max(0, idx[0] - int(pad * sr))
        e = min(len(a), idx[-1] + int(pad * sr))
        a = a[s:e]
    with wave.open(p, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())


def tts(text, voice, out, length_scale=1.0, noise=0.5, noise_w=0.6):
    model = os.path.join(VOICES, voice + ".onnx")
    spoken = text.replace("—", ", ").replace("…", "... ")
    r = subprocess.run([PIPER, "-m", model, "-f", out, "--length-scale", str(length_scale),
                        "--noise-scale", str(noise), "--noise-w-scale", str(noise_w), "--sentence-silence", "0.12"],
                       input=spoken.encode(), capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode()[-2000:])
    trim_wav(out)
    return wav_dur(out)


def plan(story_path, workdir, fps=24, w=540, h=960, samples=8):
    S = json.load(open(story_path))
    os.makedirs(os.path.join(workdir, "vo"), exist_ok=True)
    nar = S.get("narrator", {"voice": "en-us-ryan-medium", "length_scale": 1.05})
    voices = S.get("voices", {})
    t = S.get("lead_in", 0.35)
    lines, shots = [], []
    frame = 0
    for i, b in enumerate(S["beats"]):
        spk = b.get("speaker", "narrator")
        V = nar if spk == "narrator" else voices.get(spk, nar)
        wavp = os.path.join(workdir, "vo", f"l{i:02d}.wav")
        d = tts(b["text"], V["voice"], wavp, V.get("length_scale", 1.0), V.get("noise", 0.5), V.get("noise_w", 0.6))
        pause = b.get("pause", S.get("pause", 0.22))
        start = t if i else t
        beat_len = d + pause + (S.get("lead_in", 0.35) if i == 0 else 0)
        if i == len(S["beats"]) - 1:
            beat_len += S.get("tail", 1.6)
        lines.append({"i": i, "text": b["text"], "speaker": spk, "wav": wavp,
                      "start": (S.get("lead_in", 0.35) if i == 0 else t), "dur": d,
                      "beat_start": t - (0 if i else 0) if i else 0.0, "caption": b.get("caption", True),
                      "emph": b.get("emph", [])})
        if i == 0:
            lines[-1]["start"] = S.get("lead_in", 0.35)
        bshots = b["shots"]
        wts = [s.get("weight", 1.0) for s in bshots]
        beat_start_t = 0.0 if i == 0 else t
        if i == 0:
            beat_end_t = beat_len
        else:
            beat_end_t = t + beat_len
        acc = beat_start_t
        for j, s in enumerate(bshots):
            seg = (beat_end_t - beat_start_t) * wts[j] / sum(wts)
            s_end = acc + seg
            f_end = int(round(s_end * fps))
            sh = dict(s)
            sh["index"] = len(shots)
            sh["beat"] = i
            sh["start_frame"] = frame
            sh["n_frames"] = max(1, f_end - frame)
            frame = f_end
            acc = s_end
            shots.append(sh)
        for sfx in b.get("sfx", []):
            pass
        b["_t0"] = beat_start_t
        b["_t1"] = beat_end_t
        if i > 0 and lines[-1]["start"] is not None:
            lines[-1]["start"] = beat_start_t + b.get("pre", 0.0)
        t = beat_end_t
    sfx = []
    for i, b in enumerate(S["beats"]):
        for e in b.get("sfx", []):
            at = e.get("at", 0.0)
            T = b["_t0"] + at * (b["_t1"] - b["_t0"]) if at <= 1.0 else b["_t0"] + at
            sfx.append({"name": e["name"], "t": T, "gain": e.get("gain", 1.0)})
    total = frame / fps
    TL = {"id": S["id"], "fps": fps, "total_frames": frame, "duration": total,
          "render": {"w": w, "h": h, "samples": samples},
          "sets": S["sets"], "characters": S["characters"], "shots": shots, "lines": lines, "sfx": sfx,
          "music": S.get("music", "creepy"), "hook_text": S.get("hook_text", ""), "title": S["title"],
          "stingers": [b["_t0"] for b in S["beats"] if b.get("stinger")]}
    json.dump(TL, open(os.path.join(workdir, "timeline.json"), "w"), indent=1)
    return TL


if __name__ == "__main__":
    TL = plan(sys.argv[1], sys.argv[2])
    print("duration", TL["duration"], "frames", TL["total_frames"], "shots", len(TL["shots"]))
    for s in TL["shots"]:
        print(s["index"], s["beat"], s["n_frames"] / TL["fps"])
