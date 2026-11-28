"""Write videos/<id>/report.md from story + timeline + timings + QA probes. Usage: report.py story.json work_dir "known flaws" """
import json, sys, os, subprocess, re
story, work, flaws = sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else ""
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = json.load(open(story)); TL = json.load(open(os.path.join(work, "timeline.json")))
mp4 = os.path.join(ROOT, "videos", S["id"], "final.mp4")
dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4]))
lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", subprocess.run(["ffmpeg", "-hide_banner", "-i", mp4, "-af", "ebur128=framelog=quiet", "-f", "null", "-"], capture_output=True, text=True).stderr)
T = {}
for st in ("plan", "render", "post"):
    p = os.path.join(work, f"timings_{st}.json")
    if os.path.exists(p): T.update(json.load(open(p)))
rl = open(os.path.join(work, "render_log.txt")).read().strip().splitlines() if os.path.exists(os.path.join(work, "render_log.txt")) else []
words = sum(len(b["text"].split()) for b in S["beats"])
chars = "\n".join(f"- **{k}**: {v.get('desc','')}" for k, v in S["characters"].items())
md = f"""# {S['title']}

**Logline:** {S['logline']}

| | |
|---|---|
| Tone | {S.get('tone','')} |
| Duration | {dur:.1f} s |
| Size | {os.path.getsize(mp4)/1e6:.1f} MB |
| Loudness | {lufs[-1] if lufs else '?'} LUFS integrated |
| Words / beats / shots | {words} / {len(S['beats'])} / {len(TL['shots'])} |
| Render | Blender 5.3 (bpy) Cycles CPU, {TL['render']['w']}×{TL['render']['h']}, {TL['render']['samples']} spp + OIDN, {TL['fps']} fps, lanczos → 1080×1920 |
| Frames | {TL['total_frames']} |
| Render time | {T.get('render',0)/60:.1f} min ({T.get('render',0)/max(1,TL['total_frames']):.2f} s/frame incl. scene builds) |
| TTS + timeline | {T.get('plan',0):.0f} s · Audio/captions/encode: {T.get('post',0):.0f} s |
| Voices | narrator {S['narrator']['voice']} (length_scale {S['narrator'].get('length_scale')}); {', '.join(f"{k}: {v['voice']}" for k,v in S.get('voices',{}).items()) or 'no character voices'} |
| Music | procedural "{S.get('music')}" bed, ducked under narration, drops out before the twist |

## Characters (fixed specs, reused across shots)
{chars}

## Creative choices
{S.get('notes', '')}
- Hook card with the rule for the first line; captions in 2–3 word chunks, active word highlighted, centered at 69% height (clear of faces and the bottom 15%).
- Shots cut on narration beats; camera language escalates from slow dollies to push-ins, handheld shake and low angles on the scary/funny beats.

## Known flaws
{flaws}

## Per-shot render log
```
{chr(10).join(rl[-40:])}
```
"""
open(os.path.join(ROOT, "videos", S["id"], "report.md"), "w").write(md)
print("report ok")
