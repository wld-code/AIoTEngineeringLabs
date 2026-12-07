#!/usr/bin/env bash
# Smoke test: Lab 7-8, quality check, plots, notebook and feature table
# Runs the no-board part of the lab in the shared workspace ../tinyml-motion.
#   default : skips if the workspace is not installed yet
#   FULL=1  : runs ../tinyml-motion/scripts/setup.sh first (downloads ~3 GB once)
set -euo pipefail
W="$(cd "$(dirname "$0")/../../tinyml-motion" && pwd)"
cd "$W"
if [[ "${FULL:-0}" == "1" ]]; then ./scripts/setup.sh >/dev/null; fi
if [[ ! -d .venv ]]; then echo "SKIP: workspace not installed (run tinyml-motion/scripts/setup.sh or FULL=1)"; exit 0; fi
uv run pytest -q tests/test_recording.py tests/test_capture_protocol.py tests/test_features.py tests/test_plots.py
uv run pytest -q --nbmake notebooks/01_acceleration_features.ipynb
uv run python -m aiot_motion.build_features --data datasets/motion-nano-v1 | grep "255 windows, 255 valid" >/dev/null
echo "OK"
