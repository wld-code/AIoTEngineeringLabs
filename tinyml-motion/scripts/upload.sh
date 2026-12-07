#!/usr/bin/env bash
# Uploads a sketch already compiled by scripts/compile.sh.
#
#   ./scripts/upload.sh firmware/infer_nano                        # port detected automatically
#   ./scripts/upload.sh firmware/infer_nano /dev/cu.usbmodem1101
#   REV=rev2 ./scripts/upload.sh firmware/imu_capture              # Rev2 build
#
# Without a port, the script looks for ONE arduino:mbed_nano:nano33ble board. If it finds
# none or several, it stops and prints the list: no port is ever assumed.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SKETCH="${1:?usage: upload.sh <sketch_folder> [port]}"
NAME="$(basename "$SKETCH")"
[ "${REV:-original}" = "rev2" ] && NAME="$NAME-rev2"
FQBN="$(grep -E '^ARDUINO_FQBN=' "$ROOT/config/versions.lock" | cut -d= -f2 | tr -d '\r')"
BUILD="$ROOT/build/$NAME"
[ -d "$BUILD" ] || { echo "No build for $NAME: run ./scripts/compile.sh $SKETCH first" >&2; exit 1; }

PORT="${2:-}"
if [ -z "$PORT" ]; then
  PORTS="$("$ROOT/scripts/arduino.sh" board list | awk -v f="$FQBN" '$0 ~ f {print $1}')"
  COUNT="$(printf '%s\n' "$PORTS" | grep -c . || true)"
  if [ "$COUNT" != "1" ]; then
    echo "Cannot choose a port automatically ($COUNT $FQBN board(s) found):" >&2
    "$ROOT/scripts/arduino.sh" board list >&2
    echo "Run again with the port as the second argument." >&2
    exit 1
  fi
  PORT="$PORTS"
fi
echo "Uploading $NAME to $PORT"
"$ROOT/scripts/arduino.sh" upload -p "$PORT" --fqbn "$FQBN" --input-dir "$BUILD"
echo "PORT=$PORT"
