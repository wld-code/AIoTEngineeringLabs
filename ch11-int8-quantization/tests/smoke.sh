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
if [[ ! -f artifacts/architecture-study/selection.json ]]; then
    uv run python -m aiot_motion.build_features --data datasets/motion-nano-v1 >/dev/null
    uv run python -m aiot_motion.benchmark
fi
uv run pytest -q tests/test_tooling.py
uv run pytest -q --nbmake --nbmake-timeout=900 notebooks/03_int8_quantization.ipynb
echo "OK"
