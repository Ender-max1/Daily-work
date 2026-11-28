#!/usr/bin/env bash
# Idempotent tool installer for the ITT studio. Safe to re-run.
# Installs: system libs (EGL/mesa for Blender, ffmpeg, libass via ffmpeg),
# Python 3.13 venv at /opt/itt with bpy (Blender as a module), numpy/scipy/pillow, piper-tts,
# and Piper voice models from the rhasspy/piper GitHub release v0.0.2 (huggingface is blocked here).
set -euo pipefail
VENV=/opt/itt
VOICES=/opt/voices
need_apt=""
for p in ffmpeg libegl1 libgl1-mesa-dri libglx-mesa0 libgbm1 libxi6 libxkbcommon0 libsm6 libxrender1 libxxf86vm1; do
  dpkg -s "$p" >/dev/null 2>&1 || need_apt="$need_apt $p"
done
if [ -n "$need_apt" ]; then
  apt-get update -qq || true
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $need_apt
fi
PY=$(command -v python3.13 || true)
if [ -z "$PY" ]; then
  if command -v uv >/dev/null; then uv python install 3.13; PY=$(uv python find 3.13); else echo "need python3.13"; exit 1; fi
fi
if [ ! -x $VENV/bin/python ]; then "$PY" -m venv $VENV; fi
$VENV/bin/python -c "import bpy, numpy, scipy, PIL, piper" 2>/dev/null || \
  $VENV/bin/pip install -q "bpy==5.3.0" numpy scipy pillow "piper-tts==1.8.0"
mkdir -p $VOICES
for v in en-us-ryan-medium en-us-lessac-medium en-us-amy-low; do
  if [ ! -f $VOICES/$v.onnx ]; then
    curl -sSL -o /tmp/voice-$v.tar.gz https://github.com/rhasspy/piper/releases/download/v0.0.2/voice-$v.tar.gz
    tar -xzf /tmp/voice-$v.tar.gz -C $VOICES && rm -f /tmp/voice-$v.tar.gz
  fi
done
$VENV/bin/python -c "import bpy; print('bpy', bpy.app.version_string)"
echo "setup ok"
