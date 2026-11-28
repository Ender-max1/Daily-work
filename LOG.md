# Studio run log

## 2026-11-28 — Run 1 (first run: feasibility spike + first videos)

### Feasibility spike (machine: 4 vCPU, 15 GB RAM, no GPU)
| Item | Result |
|---|---|
| Blender official tarball (download.blender.org) | **Blocked** by network allowlist (403 from proxy). |
| Blender via PyPI `bpy` | Works. Only `bpy` 5.x wheels are visible on the package index (no 4.x LTS for this Python), so we use **`bpy==5.3.0` on Python 3.13** in a venv at `/opt/itt`. |
| ffmpeg | Preinstalled 6.1.1 with libass + loudnorm. |
| Piper TTS | `pip install piper-tts==1.8.0` works. Voice models: huggingface is blocked, but the old **rhasspy/piper GitHub release v0.0.2** voice tarballs download fine and load in piper 1.8 (ryan-medium, lessac-medium, amy-low). |
| EEVEE headless | Needs `libegl1` (apt). Then runs on llvmpipe software GL: **23 s/frame** at 720×1280 — too slow. |
| Workbench | 0.49 s/frame at 720×1280, 1.05 s at 1080×1920; flat look, no real lights. |
| Cycles CPU | Spike scene 1.24 s/frame at 540×960, 6 spp + OIDN. Real town scenes: **1.6–2.1 s/frame at 540×960, 5 spp + OIDN** (night scenes with point lights are the slowest). |
| Push of the pipeline commit | OK (first push created the branch). Video push sizes: see below. |

**Choice:** Cycles CPU, 540×960 internal, 5 samples + OpenImageDenoise, 24 fps, lanczos upscale to
1080×1920. Standard view transform (Filmic/AgX washed the toy colors out). ~45 min render per 65 s video.

### Speed lessons
- Emissive decoration (stars, windows, lamp bulbs) was being sampled as lights: setting
  `material.cycles.emission_sampling = "NONE"` on them cut ~25 % render time and noise.
- Cull street-lamp point lights farther than 26 units from the camera path per shot.
- Do **not** run previews while a full render is going: contention roughly doubles both.
- Render cost scales almost linearly with samples; 5 spp + OIDN is the sweet spot for flat toy shading.

### Pipeline lessons (bugs found in previews)
- Camera az is relative to the target's facing; on the street that often put the camera on the house
  side (inside houses/trees). Fixed with an automatic mirror to the road side + clamps for rooms.
  Explicit `pos`/`look` cameras bypass it — use them for tricky shots.
- Wide shots across the road ended inside the far row of houses → far houses moved to y = −21.
- Characters snapped back to yaw 0 after a walk ended → now they keep their walking heading.
- Seated characters need `"z": 0.5` to sit on the couch instead of sinking into it.
- A mailbox needs a dark "mouth" so opening the lid reads; a solid box looks closed.
- Always re-run `--stage plan` after editing a story; the renderer reads `timeline.json`, not the story.
- Preview mode (`render.py ... --preview`) renders one mid-frame per shot in ~2 min — use it for QA
  before every full render.

### Produced this run
| Video | Duration | Size | Render | Post |
|---|---|---|---|---|
| itt001-lamplight (creepy) | 65.8 s | 19.6 MB | 45.7 min (1579 frames, 1.74 s/frame incl. contention from previews) | 80 s |
| itt002-bored (absurd-funny) | 65.5 s | 18.9 MB | 46.4 min (1572 frames) | 82 s |
| itt003-blue-mailbox (mystery → wholesome) | 63.6 s | 15.7 MB | 41.8 min | 82 s |

- A ~20 MB MP4 push took about 4 s; no LFS needed.
- All three passed the QA gate: 1080×1920 H.264 yuv420p 24 fps + AAC, about −14 LUFS, no black frames (blackdetect), no silence over 1.5 s, captions legible at 69% height.
- Total wall time was about 3 h, including about 1 h of first-run setup and debugging. Chaining render → post → next render (`/tmp/work/chain.sh` pattern) kept the CPU busy while QA happened in parallel.

### Next-run improvement plan
1. Faces read only from the front: add a shot-level check that warns when the camera sees the back of the speaking/focused character's head, unless the screenplay allows it.
2. Props held in hands: parent letters, trumpets and drums to the arm pivot (`attach: "me.arm_r"`) instead of floating them.
3. Add falling and tipping prop animation (a tree falling over its base) and simple squash/stretch on jumps.
4. A larger crowd kit: auto-generate N background extras with random colors for crowd scenes.
5. Try 6 spp on close-ups only, and render night scenes at 5 spp with fewer lamps. Aim for 1.3 s/frame.
6. Character voices: check for any other Piper voices on the GitHub releases to give the cast more variety.
