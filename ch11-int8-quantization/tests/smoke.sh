#!/usr/bin/env bash
# Smoke test: Lab 11, INT8 conversion, comparison and C++ feature parity
# Runs the no-board part of the lab in the shared workspace ../tinyml-motion.
#   default : skips if the workspace is not installed yet
#   FULL=1  : runs ../tinyml-motion/scripts/setup.sh first (downloads ~3 GB once)
set -euo pipefail
W="$(cd "$(dirname "$0")/../../tinyml-motion" && pwd)"
cd "$W"
if [[ "${FULL:-0}" == "1" ]]; then ./scripts/setup.sh >/dev/null; fi
if [[ ! -d .venv ]]; then echo "SKIP: workspace not installed (run tinyml-motion/scripts/setup.sh or FULL=1)"; exit 0; fi
[[ -f artifacts/motion/model.keras ]] || { uv run python -m aiot_motion.build_features --data datasets/motion-nano-v1 >/dev/null; uv run python -m aiot_motion.train_motion --test-session s05 >/dev/null; }
uv run python -m aiot_motion.quantize_motion --data datasets/motion-nano-v1 | grep "8 golden vectors" >/dev/null
uv run pytest -q tests/test_features_cpp.py tests/test_quantize_motion.py tests/test_tooling.py
uv run pytest -q --nbmake notebooks/03_int8_quantization.ipynb >/dev/null
echo "OK"
