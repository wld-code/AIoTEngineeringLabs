#!/usr/bin/env bash
# Smoke test: Lab 9-10, session split, training and export
# Runs the no-board part of the lab in the shared workspace ../tinyml-motion.
#   default : skips if the workspace is not installed yet
#   FULL=1  : runs ../tinyml-motion/scripts/setup.sh first (downloads ~3 GB once)
set -euo pipefail
W="$(cd "$(dirname "$0")/../../tinyml-motion" && pwd)"
cd "$W"
if [[ "${FULL:-0}" == "1" ]]; then ./scripts/setup.sh >/dev/null; fi
if [[ ! -d .venv ]]; then echo "SKIP: workspace not installed (run tinyml-motion/scripts/setup.sh or FULL=1)"; exit 0; fi
uv run python -m aiot_motion.build_features --data datasets/motion-nano-v1 >/dev/null
uv run python -m aiot_motion.train_motion --test-session s05 | grep "TEST dense    : accuracy 0.980" >/dev/null
uv run pytest -q tests/test_train_motion.py >/dev/null
uv run pytest -q --nbmake notebooks/02_motion_classifier.ipynb >/dev/null
test -f artifacts/motion/model_fp32.tflite -a -f artifacts/motion/calibration_train.npy
echo "OK"
