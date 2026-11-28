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
