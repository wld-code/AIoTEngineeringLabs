#!/usr/bin/env bash
# Smoke test: Lab 13, release build, validation and tamper refusal
# Runs the no-board part of the lab in the shared workspace ../tinyml-motion.
#   default : skips if the workspace is not installed yet
#   FULL=1  : runs ../tinyml-motion/scripts/setup.sh first (downloads ~3 GB once)
set -euo pipefail
W="$(cd "$(dirname "$0")/../../tinyml-motion" && pwd)"
cd "$W"
if [[ "${FULL:-0}" == "1" ]]; then ./scripts/setup.sh >/dev/null; fi
if [[ ! -d .venv ]]; then echo "SKIP: workspace not installed (run tinyml-motion/scripts/setup.sh or FULL=1)"; exit 0; fi
uv run pytest -q tests/test_release.py
grep -q "kModelVersion\[\] = \"motion-v1\"" firmware/infer_nano/model_params.h
./scripts/compile.sh firmware/infer_nano >/dev/null
OUT="$(mktemp -d)"; trap 'rm -rf "$OUT"' EXIT
uv run python -m aiot_motion.release build --version motion-v1 --out "$OUT" | grep "validation: OK" >/dev/null
cp -R "$OUT/motion-v1" "$OUT/tampered"
printf ' ' >> "$OUT/tampered/labels.json"
if output=$(uv run python -m aiot_motion.release validate "$OUT/tampered" 2>&1); then
  echo "ERROR: validation accepted the modified release" >&2
  exit 1
fi
printf '%s\n' "$output" | grep -F 'file modified since the release was built (SHA-256 differs): labels.json' >/dev/null
echo "OK"
