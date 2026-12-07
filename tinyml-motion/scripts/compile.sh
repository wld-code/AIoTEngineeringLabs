#!/usr/bin/env bash
# Compiles a sketch for the Nano 33 BLE Sense with the pinned environment of this folder.
#
#   ./scripts/compile.sh <sketch_folder> [extra arduino-cli options]
#   REV=rev2 ./scripts/compile.sh <sketch_folder>    # Nano 33 BLE Sense Rev2 (BMI270)
#
# REV is `original` (default, LSM9DS1) or `rev2` (BMI270). For rev2 the NANO_REV2
# macro is defined, exactly as if `#define NANO_REV2` were uncommented at the top
# of the sketch.
# The binary goes to build/<name>[-rev2]/ and the full output to build/<name>[-rev2].log
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKETCH="${1:?usage: compile.sh <sketch_folder> [options]}"; shift
REV="${REV:-original}"
NAME="$(basename "$SKETCH")"
EXTRA=()
case "$REV" in
  original) ;;
  rev2) NAME="$NAME-rev2"; EXTRA=(--build-property "compiler.cpp.extra_flags=-DNANO_REV2") ;;
  *) echo "REV must be original or rev2 (got: $REV)" >&2; exit 2 ;;
esac
FQBN="$(grep -E '^ARDUINO_FQBN=' "$ROOT/config/versions.lock" | cut -d= -f2 | tr -d '\r')"
mkdir -p "$ROOT/build"
echo "# compile.sh REV=$REV sketch=$SKETCH" > "$ROOT/build/$NAME.log"
"$ROOT/scripts/arduino.sh" compile --fqbn "$FQBN" --build-path "$ROOT/build/$NAME" \
  ${EXTRA[@]+"${EXTRA[@]}"} "$@" "$SKETCH" 2>&1 \
  | tee -a "$ROOT/build/$NAME.log"
exit "${PIPESTATUS[0]}"
