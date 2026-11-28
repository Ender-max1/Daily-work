"""Orchestrator: story -> TTS/timeline -> Blender render -> audio mix -> ASS captions -> MP4 + QA assets.

Usage: /opt/itt/bin/python pipeline/make_video.py stories/<id>.json [--stage plan|render|post|all] [--work /tmp/work/<id>]
"""
import json, os, subprocess, sys, time, re, shutil, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import plan as planmod
import audio as audiomod

PY = "/opt/itt/bin/python"


def ass_time(t):
    t = max(0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def esc(s):
    return s.replace("{", "(").replace("}", ")")


def make_ass(TL, path):
    W, H = 1080, 1920
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Inter Display Black,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,7,4,5,60,60,0,1
Style: Speak,Inter Display Black,92,&H00C8B4FF,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,7,4,5,60,60,0,1
Style: Hook,Inter Display Black,74,&H00FFFFFF,&H00FFFFFF,&H00000000,&HB4000000,-1,0,0,0,100,100,0,0,3,16,0,8,70,70,170,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    cy = 1330  # caption centre (69% height): below faces, above the bottom 15% UI zone
    if TL.get("hook_text"):
        L0 = TL["lines"][0]
        hk = esc(TL["hook_text"]).replace("\n", "\\N")
        ev.append(f"Dialogue: 2,{ass_time(0)},{ass_time(L0['start'] + L0['dur'] + 0.4)},Hook,,0,0,0,,{{\\fad(120,200)\\t(0,160,\\fscx104\\fscy104)\\t(160,320,\\fscx100\\fscy100)}}{hk}")
    for L in TL["lines"]:
        if not L.get("caption", True):
            continue
        words = L["text"].split()
        if not words:
            continue
        wl = [max(2, len(re.sub(r"[^\w]", "", w))) + 1.5 for w in words]
        tot = sum(wl)
        t = L["start"]
        times = []
        for w, l in zip(words, wl):
            d = L["dur"] * l / tot
            times.append((t, t + d))
            t += d
        # chunk into groups of up to 3 words, break on punctuation
        chunks, cur = [], []
        for i, w in enumerate(words):
            if cur and sum(len(words[j]) + 1 for j in cur) + len(w) > 15:
                chunks.append(cur)
                cur = []
            cur.append(i)
            if len(cur) == 3 or re.search(r"[.,!?;:—]$", w):
                chunks.append(cur)
                cur = []
        if cur:
            chunks.append(cur)
        style = "Cap" if L["speaker"] == "narrator" else "Speak"
        emph = set(x.lower() for x in L.get("emph", []))
        for ci, ch in enumerate(chunks):
            c_end = times[ch[-1]][1]
            if ci == len(chunks) - 1:
                c_end += 0.25
            for k, wi in enumerate(ch):
                s, e = times[wi]
                if k == len(ch) - 1:
                    e = c_end
                else:
                    e = times[ch[k + 1]][0]
                parts = []
                for wj in ch:
                    wtxt = esc(words[wj]).upper()
                    if wj == wi:
                        col = "&H0000E5FF&" if style == "Cap" else "&H00FFFFFF&"
                        if re.sub(r"[^\w']", "", words[wj]).lower() in emph:
                            col = "&H003030FF&"
                        parts.append(f"{{\\c{col}}}{wtxt}{{\\r}}")
                    else:
                        parts.append(wtxt)
                pop = "\\fscx112\\fscy112\\t(0,90,\\fscx100\\fscy100)" if k == 0 else ""
                txt = " ".join(parts)
                ev.append(f"Dialogue: 1,{ass_time(s)},{ass_time(e)},{style},,0,0,0,,{{\\an5\\pos(540,{cy}){pop}}}{txt}")
    open(path, "w").write(hdr + "\n".join(ev) + "\n")


def run(cmd, **kw):
    print("+", " ".join(cmd) if isinstance(cmd, list) else cmd, flush=True)
    return subprocess.run(cmd, check=True, **kw)


def probe_dur(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]))


def post(story, work, outdir):
    TL = json.load(open(os.path.join(work, "timeline.json")))
    os.makedirs(outdir, exist_ok=True)
    t0 = time.time()
    mixp = os.path.join(work, "mix.wav")
    audiomod.mix(TL, mixp)
    assp = os.path.join(outdir, "subtitles.ass")
    make_ass(TL, assp)
    S = json.load(open(story))
    grade = {"creepy": "vignette=PI/4.5,eq=contrast=1.06:saturation=0.95",
             "comedic": "eq=saturation=1.12:contrast=1.03,vignette=PI/7",
             "mystery": "eq=saturation=1.0:contrast=1.05,vignette=PI/5.5",
             "wholesome": "eq=saturation=1.08:gamma=1.02,vignette=PI/6"}.get(TL["music"], "null")
    fontsdir = os.path.join(HERE, "fonts")
    vf = f"scale=1080:1920:flags=lanczos,{grade},ass={assp}:fontsdir={fontsdir}"
    final = os.path.join(outdir, "final.mp4")
    dur = TL["total_frames"] / TL["fps"]
    # bitrate cap keeps file < 25 MB
    vbr = min(2600, int((23.0 * 8 * 1024) / dur) - 170)
    run(["ffmpeg", "-v", "error", "-y", "-framerate", str(TL["fps"]), "-start_number", "1",
         "-i", os.path.join(work, "frames", "f_%05d.png"), "-i", mixp,
         "-vf", vf, "-r", str(TL["fps"]),
         "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-maxrate", f"{vbr}k", "-bufsize", f"{vbr * 2}k",
         "-pix_fmt", "yuv420p", "-profile:v", "high",
         "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "44100",
         "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", final])
    # QA assets
    run([PY, os.path.join(HERE, "sheet.py"), os.path.join(outdir, "contact_sheet.jpg"), "4", "--video", final, "12"])
    # thumbnail: frame at the twist (first stinger) or 70%
    tt = TL["stingers"][0] + 0.8 if TL.get("stingers") else dur * 0.7
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{tt:.2f}", "-i", os.path.join(work, "frames", "f_%05d.png") if False else final,
         "-frames:v", "1", "-q:v", "3", os.path.join(outdir, "thumb.jpg")])
    print("post done in", time.time() - t0)
    return final


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("story")
    ap.add_argument("--stage", default="all")
    ap.add_argument("--work")
    ap.add_argument("--samples", type=int, default=5)
    a = ap.parse_args()
    S = json.load(open(a.story))
    sid = S["id"]
    work = a.work or f"/tmp/work/{sid}"
    outdir = os.path.join(ROOT, "videos", sid)
    os.makedirs(work, exist_ok=True)
    T = {}
    if a.stage in ("plan", "all"):
        t = time.time()
        TL = planmod.plan(a.story, work, samples=a.samples)
        T["plan"] = time.time() - t
        print("timeline", TL["duration"], "s", len(TL["shots"]), "shots")
    if a.stage in ("render", "all"):
        t = time.time()
        run([PY, os.path.join(HERE, "render.py"), os.path.join(work, "timeline.json"), os.path.join(work, "frames")],
            stdout=open(os.path.join(work, "render_stdout.txt"), "a"), stderr=subprocess.STDOUT)
        T["render"] = time.time() - t
    if a.stage in ("post", "all"):
        t = time.time()
        post(a.story, work, outdir)
        T["post"] = time.time() - t
    json.dump(T, open(os.path.join(work, f"timings_{a.stage}.json"), "w"))
    print("TIMINGS", T)


if __name__ == "__main__":
    main()
