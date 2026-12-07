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
SELECTION=artifacts/architecture-study/selection.json
[[ -f "$SELECTION" ]] || { echo "Run the Lab 9–10 architecture study first" >&2; exit 1; }
A="$(uv run python -c 'import json,sys; print(json.load(open(sys.argv[1]))["artifacts"])' "$SELECTION")"
OUT="$(mktemp -d)"; trap 'rm -rf "$OUT"' EXIT
cp -R firmware/infer_nano "$OUT/infer_nano"
uv run python -m aiot_motion.quantize_motion --selection "$SELECTION" \
    --data datasets/motion-nano-v1 --model-version motion-r1 --firmware "$OUT/infer_nano" >/dev/null
./scripts/compile.sh "$OUT/infer_nano" >/dev/null
uv run python -m aiot_motion.release build --version motion-r1 --artifacts "$A" \
    --sketch "$OUT/infer_nano" --out "$OUT" | grep "validation: OK" >/dev/null
cp -R "$OUT/motion-r1" "$OUT/tampered"
printf ' ' >> "$OUT/tampered/labels.json"
if output=$(uv run python -m aiot_motion.release validate "$OUT/tampered" 2>&1); then
  echo "ERROR: validation accepted the modified release" >&2
  exit 1
fi
printf '%s\n' "$output" | grep -F 'file modified since the release was built (SHA-256 differs): labels.json' >/dev/null
echo "OK"
