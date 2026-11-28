# In This Town Studio

An automated one-agent studio that writes, animates, voices, scores and edits original
**"In This Town…"** vertical shorts (1080×1920, 60–90 s) starring blocky 3D avatars.
Everything is generated in this repo, offline: no paid APIs, no stock footage, no copyrighted assets.

Open **[index.html](index.html)** (download the branch and open it locally) for a playable dashboard.

## Library (3 finished)

| Video | Tone | Length | Size | Logline | Notes |
|---|---|---|---|---|---|
| [In This Town, You Never Walk Between the Lamps](videos/itt001-lamplight/final.mp4) | creepy (soft twist) | 65.8 s | 19.64 MB | A kid misses the last bus and has to walk six streetlights home after nine. Every lamp behind him goes dark. The thing in the dark wasn't hunting him. | [report](videos/itt001-lamplight/report.md) |
| [In This Town, You Never Say "I'm Bored"](videos/itt002-bored/final.mp4) | absurd-funny | 65.5 s | 18.92 MB | One kid breaks the town's oldest rule out of pure boredom, and the entire town shows up to entertain him. For three days. | [report](videos/itt002-bored/report.md) |
| [In This Town, You Never Open the Blue Mailbox](videos/itt003-blue-mailbox/final.mp4) | mystery → wholesome twist | 63.6 s | 15.66 MB | A nervous new kid opens the mailbox nobody touches and finds daily letters that are always right. Then he recognizes the handwriting. | [report](videos/itt003-blue-mailbox/report.md) |

## How it works

1. **Screenplay** – `stories/<id>.json`: title, hook card, characters with fixed appearance specs
   (colors, hair/hat style, face extras), sets (street / park / room variants + mood), and a list of
   *beats*. Each beat = one narration line + 1–2 shots (actors, actions, expressions, props, light cues,
   camera move) + SFX cues.
2. **Voice** – `pipeline/plan.py` runs Piper TTS per line (narrator `en-us-ryan-medium`, slowed for a
   deadpan read; other voices for character lines), measures every line, and turns the durations
   into a frame-accurate shot timeline (`timeline.json`). Cuts land on narration beats.
3. **Animation** – `pipeline/render.py` runs Blender 5.3 as a Python module (`bpy`) headless. Per shot it
   builds a procedural low-poly town, rigs block avatars (root › hip › torso/head/arms/legs pivots,
   procedural face textures with expression swaps and blinks), bakes keyframes for actions (walk, run,
   sneak, jump, flip, wave, point, talk, juggle, drum, dance, read, write, fall, sit…), animates props and
   street lamps, keys the camera move (dolly, push-in, pan, orbit, OTS, low/high angle, handheld shake),
   and renders with **Cycles CPU** (5 spp + OpenImageDenoise) at 540×960, 24 fps.
4. **Sound** – `pipeline/audio.py` synthesizes a music bed per mood (creepy / comedic / mystery /
   wholesome) and every SFX (footsteps, knocks, lamp clunks, drums, trumpet, stingers…) with numpy/scipy,
   ducks music under narration, drops it before the twist.
5. **Edit** – `pipeline/make_video.py` burns big word-by-word ASS captions (Inter Display Black, OFL),
   lanczos-upscales to 1080×1920, grades, loudness-normalizes to −14 LUFS and encodes H.264/AAC
   (+faststart, < 25 MB). It also writes a contact sheet and thumbnail for QA.

Run one video: `bash pipeline/setup.sh && /opt/itt/bin/python pipeline/make_video.py stories/<id>.json`
Preview one frame per shot: `/opt/itt/bin/python pipeline/render.py /tmp/work/<id>/timeline.json /tmp/prev --preview`

## Steering production

Edit **`queue.json`**. Each entry: `{id, title, logline, status, notes}`.
- Add an idea with `"status": "idea"` and a one-line logline; the next run scripts and renders the
  first `idea`/`scripted` entries in order.
- Put the ones you want first at the top. Set `"status": "skip"` to park one.
- Write notes like `"tone: wholesome, set at a school"` and they will be followed.

## Queue

| ID | Title | Status |
|---|---|---|
| itt001-lamplight | In This Town, You Never Walk Between the Lamps | done |
| itt002-bored | In This Town, You Never Say "I'm Bored" | done |
| itt003-blue-mailbox | In This Town, You Never Open the Blue Mailbox | done |
| itt004-library-whistle | In This Town, You Never Whistle in the Library | idea |
| itt005-last-cookie | In This Town, You Never Take the Last Cookie | idea |
| itt006-333 | In This Town, You Never Look Up at 3:33 | idea |
| itt007-checkers | In This Town, You Never Beat the Mayor at Checkers | idea |
| itt008-scarecrow | In This Town, You Never Laugh at the Scarecrow | idea |
| itt009-ice-cream | In This Town, You Never Line Up First for the Ice Cream Truck | idea |

## Current limitations

- Rendering is CPU-only (~1.4 s/frame), so about 3 videos fit in a run.
- Characters are rigid block rigs (no squash/stretch, no fingers); lip-sync is a simple open/closed mouth swap.
- Voices are Piper's stock English voices; character voices reuse the same few models.
- Sets come from a small procedural kit (street, park, bedroom, living room, classroom).
- See `LOG.md` for per-run notes and `videos/<id>/report.md` for each video's known flaws.
