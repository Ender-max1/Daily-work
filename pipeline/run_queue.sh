#!/bin/bash
# Render several stories back-to-back (plan -> render -> post), keeping the CPU busy.
# Usage: bash pipeline/run_queue.sh itt004-x itt005-y   (story ids under stories/)
cd "$(dirname "$0")/.."
for s in "$@"; do
  /opt/itt/bin/python pipeline/make_video.py stories/$s.json --stage plan > /tmp/work/plan_$s.log 2>&1
  echo "== render $s $(date +%T)"
  /opt/itt/bin/python pipeline/make_video.py stories/$s.json --stage render > /tmp/work/r_$s.log 2>&1; echo "render $s rc=$? $(date +%T)"
  /opt/itt/bin/python pipeline/make_video.py stories/$s.json --stage post > /tmp/work/p_$s.log 2>&1; echo "post $s rc=$? $(date +%T)"
done
echo CHAIN_DONE
