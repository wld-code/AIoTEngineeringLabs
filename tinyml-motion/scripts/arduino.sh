#!/usr/bin/env bash
# Runs arduino-cli in the isolated environment of this folder (macOS, Linux, Windows via Git Bash).
# Example: ./scripts/arduino.sh board list
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Git Bash: arduino-cli.exe expects Windows paths (C:/...)
EXE=""
if command -v cygpath >/dev/null 2>&1; then ROOT="$(cygpath -m "$ROOT")"; EXE=".exe"; fi
export ARDUINO_DIRECTORIES_DATA="$ROOT/.arduino/data"
export ARDUINO_DIRECTORIES_DOWNLOADS="$ROOT/.arduino/staging"
export ARDUINO_DIRECTORIES_USER="$ROOT/.arduino/user"
CLI="$ROOT/.arduino/bin/arduino-cli$EXE"
[ -x "$CLI" ] || { echo "ERROR: $CLI not found. Run ./scripts/setup.sh" >&2; exit 1; }
exec "$CLI" --config-file "$ROOT/arduino-cli.yaml" "$@"
