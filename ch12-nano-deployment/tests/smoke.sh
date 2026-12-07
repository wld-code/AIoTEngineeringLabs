#!/usr/bin/env bash
# Smoke test: Lab 12, log parsing and inference firmware for both board revisions (no board needed)
# Runs the no-board part of the lab in the shared workspace ../tinyml-motion.
#   default : skips if the workspace is not installed yet
#   FULL=1  : runs ../tinyml-motion/scripts/setup.sh first (downloads ~3 GB once)
set -euo pipefail
W="$(cd "$(dirname "$0")/../../tinyml-motion" && pwd)"
cd "$W"
if [[ "${FULL:-0}" == "1" ]]; then ./scripts/setup.sh >/dev/null; fi
if [[ ! -d .venv ]]; then echo "SKIP: workspace not installed (run tinyml-motion/scripts/setup.sh or FULL=1)"; exit 0; fi
grep -q "kNumGolden = 8" firmware/infer_nano/golden.h
uv run pytest -q tests/test_board.py >/dev/null
uv run python -m aiot_motion.board summary ../ch12-nano-deployment/reference-run/live-*.txt | grep -q "17/17 periodic"
REV=original ./scripts/compile.sh firmware/infer_nano | grep "Sketch uses" >/dev/null
REV=rev2     ./scripts/compile.sh firmware/infer_nano | grep "Sketch uses" >/dev/null
REV=original ./scripts/compile.sh firmware/imu_capture | grep "Sketch uses" >/dev/null
REV=rev2     ./scripts/compile.sh firmware/imu_capture | grep "Sketch uses" >/dev/null
echo "OK"
