# In This Town, You Never Walk Between the Lamps

**Logline:** A kid misses the last bus and has to walk six streetlights home after nine. Every lamp behind him goes dark. The thing in the dark wasn't hunting him.

| | |
|---|---|
| Tone | creepy (soft twist) |
| Duration | 65.8 s |
| Size | 19.6 MB |
| Loudness | -14.0 LUFS integrated |
| Words / beats / shots | 201 / 22 / 23 |
| Render | Blender 5.3 (bpy) Cycles CPU, 540×960, 5 spp + OIDN, 24 fps, lanczos → 1080×1920 |
| Frames | 1579 |
| Render time | 45.7 min (1.74 s/frame incl. scene builds) |
| TTS + timeline | 13 s · Audio/captions/encode: 80 s |
| Voices | narrator en-us-ryan-medium (length_scale 1.12); mom: en-us-lessac-medium |
| Music | procedural "creepy" bed, ducked under narration, drops out before the twist |

## Characters (fixed specs, reused across shots)
- **me**: the narrator, a 12-year-old: teal hoodie, navy pants, brown flat hair, freckles
- **mom**: mom: plum sweater, dark grey pants, long black hair
- **shadow**: the lamp-walker: tall, pure black block figure with glowing white eyes
- **neighbor**: Mr. Okafor-style neighbor (original): mustard cardigan, brown pants, grey bald-ring hair, glasses, mustache

## Creative choices
- Night palette with warm lamp pools; the rule is visualized literally: each lamp that goes dark behind the kid is a real light cue (flicker, clunk SFX).
- The twist reframes the chase: the shadow kept pace to escort him, then waves and switches off the last lamp.
- Mom's line uses a second Piper voice (lessac) and pink captions.
- Hook card with the rule for the first line; captions in 2–3 word chunks, active word highlighted, centered at 69% height (clear of faces and the bottom 15%).
- Shots cut on narration beats; camera language escalates from slow dollies to push-ins, handheld shake and low angles on the scary/funny beats.

## Known flaws
- Two shots (front-door knock, 'what it was for') show the kid from behind; the faces of block avatars only read from the front.
- Mouth animation is a simple open/closed swap; no true lip-sync.
- The shadow figure reads as a black block man; a subtle edge glow would separate it better from the night.
- Narrator is a stock Piper voice (ryan-medium) and sounds synthetic on some words.

## Per-shot render log
```
shot 0 frames 97 150.9s (1.56s/frame)
shot 1 frames 85 150.6s (1.77s/frame)
shot 2 frames 117 249.5s (2.13s/frame)
shot 3 frames 97 173.0s (1.78s/frame)
shot 4 frames 79 125.0s (1.58s/frame)
shot 5 frames 28 38.4s (1.37s/frame)
shot 6 frames 29 51.7s (1.78s/frame)
shot 7 frames 73 142.9s (1.96s/frame)
shot 8 frames 39 76.2s (1.95s/frame)
shot 9 frames 51 74.7s (1.47s/frame)
shot 10 frames 43 55.8s (1.30s/frame)
shot 11 frames 38 38.5s (1.01s/frame)
shot 12 frames 45 73.2s (1.63s/frame)
shot 13 frames 111 140.9s (1.27s/frame)
shot 14 frames 68 114.9s (1.69s/frame)
shot 15 frames 82 199.6s (2.43s/frame)
shot 16 frames 41 105.5s (2.57s/frame)
shot 17 frames 67 161.7s (2.41s/frame)
shot 18 frames 114 145.7s (1.28s/frame)
shot 19 frames 81 192.8s (2.38s/frame)
shot 20 frames 35 83.8s (2.39s/frame)
shot 21 frames 38 55.9s (1.47s/frame)
shot 22 frames 121 141.9s (1.17s/frame)
```
