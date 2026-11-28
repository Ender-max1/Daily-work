# In This Town, You Never Say "I'm Bored"

**Logline:** One kid breaks the town's oldest rule out of pure boredom, and the entire town shows up to entertain him. For three days.

| | |
|---|---|
| Tone | absurd-funny |
| Duration | 65.5 s |
| Size | 18.9 MB |
| Loudness | -13.9 LUFS integrated |
| Words / beats / shots | 195 / 21 / 25 |
| Render | Blender 5.3 (bpy) Cycles CPU, 540×960, 5 spp + OIDN, 24 fps, lanczos → 1080×1920 |
| Frames | 1573 |
| Render time | 46.4 min (1.77 s/frame incl. scene builds) |
| TTS + timeline | 18 s · Audio/captions/encode: 81 s |
| Voices | narrator en-us-ryan-medium (length_scale 1.08); me: en-us-ryan-medium, mayor: en-us-ryan-medium, sister: en-us-amy-low |
| Music | procedural "comedic" bed, ducked under narration, drops out before the twist |

## Characters (fixed specs, reused across shots)
- **me**: narrator, 11: sunflower-yellow tee, green shorts-pants, black spiky hair
- **dad**: dad: denim-blue shirt, khaki pants, red cap
- **pell**: Mrs. Pell, neighbor: lavender cardigan, plum skirt, white bun, glasses
- **mailman**: the mailman: sky-blue shirt, navy pants and cap, grey mustache
- **mayor**: the mayor: black suit with red chest square, top hat with red band, big brown mustache
- **sister**: little sister, 6: pink tee, white pants, brown pigtails
- **drummer**: marching band: red jacket, white pants, white cap
- **drummer2**: marching band (variant skin)
- **towny1**: townsperson: green hoodie, curly orange hair
- **towny2**: townsperson: orange tee, blue beanie

## Creative choices
- Bright toy-town daylight and a bouncy synthesized marimba/pizzicato bed for comedy; escalation is visual (one drummer → a band → whole lawn → mayor out of a cake with confetti).
- Deadpan narration against absurd images is the joke; the button is the sister starting the phrase and a trumpet warming up (wah-wah stinger).
- Character lines get their own voices: the kid (slowed ryan), the mayor (fast, wobbly ryan), the sister (amy-low).
- Hook card with the rule for the first line; captions in 2–3 word chunks, active word highlighted, centered at 69% height (clear of faces and the bottom 15%).
- Shots cut on narration beats; camera language escalates from slow dollies to push-ins, handheld shake and low angles on the scary/funny beats.

## Known flaws
- The 'trumpet answered' shot shows the kid from behind as he turns to the window.
- The 'and then, the mayor came out of a cake' shot spends its first half on the cake before the mayor pops up; the pop is late in the line.
- The kid lying on the lawn ('perfect boredom') is shot from above at a tilted angle that reads a little awkwardly.
- Crowd is only ~6 characters; '40 drums' is sold by sound more than picture.
- Character voices reuse two Piper models, so the kid and the mayor sound related.

## Per-shot render log
```
shot 19 frames 53 2.2s (0.04s/frame)
shot 20 frames 75 2.4s (0.03s/frame)
shot 21 frames 92 2.6s (0.03s/frame)
shot 22 frames 31 2.6s (0.09s/frame)
shot 23 frames 60 2.2s (0.04s/frame)
shot 24 frames 114 2.7s (0.02s/frame)
shot 0 frames 77 3.2s (0.04s/frame)
shot 5 frames 65 3.1s (0.05s/frame)
shot 9 frames 86 2.5s (0.03s/frame)
shot 0 frames 74 3.2s (0.04s/frame)
shot 5 frames 64 3.3s (0.05s/frame)
shot 10 frames 82 1.7s (0.02s/frame)
shot 18 frames 52 2.6s (0.05s/frame)
shot 10 frames 80 1.7s (0.02s/frame)
shot 18 frames 53 2.5s (0.05s/frame)
shot 0 frames 78 183.9s (2.36s/frame)
shot 1 frames 100 233.9s (2.34s/frame)
shot 2 frames 50 119.1s (2.38s/frame)
shot 3 frames 49 116.0s (2.37s/frame)
shot 4 frames 31 73.5s (2.37s/frame)
shot 5 frames 60 141.5s (2.36s/frame)
shot 6 frames 58 75.6s (1.30s/frame)
shot 7 frames 47 63.3s (1.35s/frame)
shot 8 frames 76 132.9s (1.75s/frame)
shot 9 frames 84 138.8s (1.65s/frame)
shot 10 frames 80 79.0s (0.99s/frame)
shot 11 frames 55 76.2s (1.39s/frame)
shot 12 frames 49 64.0s (1.31s/frame)
shot 13 frames 46 94.8s (2.06s/frame)
shot 14 frames 46 91.1s (1.98s/frame)
shot 15 frames 56 111.2s (1.99s/frame)
shot 16 frames 55 95.3s (1.73s/frame)
shot 17 frames 81 138.6s (1.71s/frame)
shot 18 frames 52 88.2s (1.70s/frame)
shot 19 frames 53 71.3s (1.34s/frame)
shot 20 frames 76 113.7s (1.50s/frame)
shot 21 frames 89 149.2s (1.68s/frame)
shot 22 frames 31 55.4s (1.79s/frame)
shot 23 frames 57 86.0s (1.51s/frame)
shot 24 frames 114 191.0s (1.68s/frame)
```
