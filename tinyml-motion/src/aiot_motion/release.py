"""Lab 13, Edge MLOps: build, validate, upload and verify a release of the motion model.

  uv run python -m aiot_motion.release build    --version motion-v1 [--artifacts artifacts/motion]
  uv run python -m aiot_motion.release validate releases/motion-v1
  uv run python -m aiot_motion.release flash    releases/motion-v1 [--port PORT] [--yes]
  uv run python -m aiot_motion.release status   [--port PORT]

A release is an IMMUTABLE folder: releases/<version>/ holds the compiled firmware,
the model, the preprocessing, the labels, the golden vectors, the metrics and a
release_manifest.json that lists the SHA-256 of every file.

`validate` refuses a release BEFORE any upload when: a file is missing or has
changed (SHA-256), the manifest is incomplete, the labels or the feature schema
differ from the expected contract, or the target board/core is not the one pinned here.

`flash` = validate, then print the plan, ask for confirmation, upload over a supervised
USB link (this is NOT a remote update), then check what the board actually announces
(version, model SHA-256) and the replay of the golden vectors. The "desired" state
(what we meant to install) becomes "confirmed" only after these checks.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKETCH = ROOT / "firmware/infer_nano"
EXPECTED_LABELS = ["stationary", "periodic", "impact"]
EXPECTED_SCHEMA = ["log10(rms_g + 1e-6)", "crest_factor", "dominant_hz", "log10(band_power_g2 + 1e-12)"]
REQUIRED = ["model_version", "firmware_version", "model_int8_sha256", "files", "board", "board_core",
            "board_revision", "runtime", "feature_schema", "labels", "tested_os", "acceptance_status"]
STATE = ROOT / "releases/device_state.json"


class ReleaseError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def arduino_cli(*args: str) -> subprocess.CompletedProcess:
    """arduino-cli isolated in this folder, like scripts/arduino.sh, but without bash.

    Windows cannot run a .sh file through subprocess (WinError 193), and the "bash"
    on its PATH may be the WSL one: the executable is therefore called directly.
    """
    import os
    exe = ROOT / ".arduino/bin" / ("arduino-cli.exe" if os.name == "nt" else "arduino-cli")
    if not exe.exists():
        raise ReleaseError(f"{exe} not found: run ./scripts/setup.sh")
    env = dict(os.environ,
               ARDUINO_DIRECTORIES_DATA=str(ROOT / ".arduino/data"),
               ARDUINO_DIRECTORIES_DOWNLOADS=str(ROOT / ".arduino/staging"),
               ARDUINO_DIRECTORIES_USER=str(ROOT / ".arduino/user"))
    return subprocess.run([str(exe), "--config-file", str(ROOT / "arduino-cli.yaml"), *args],
                          capture_output=True, text=True, env=env)


def versions_lock() -> dict:
    out = {}
    for line in (ROOT / "config/versions.lock").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            out[k] = v
    return out


def firmware_version() -> str:
    m = re.search(r'kFirmware\[\] = "([^"]+)"', (SKETCH / "infer_nano.ino").read_text(encoding="utf-8"))
    return m.group(1) if m else "unknown"


# ------------------------------------------------------------------ build

def build(version: str, artifacts: Path, build_dir: Path, sketch: Path, out_root: Path) -> Path:
    params = (sketch / "model_params.h").read_text(encoding="utf-8")
    m = re.search(r'kModelVersion\[\] = "([^"]+)"', params)
    if not m or m.group(1) != version:
        raise ReleaseError(f"model_params.h announces {m.group(1) if m else '?'}, not {version}: "
                           f"run quantize_motion --model-version {version} again, then compile")
    model_h = (sketch / "model_data.h").read_text(encoding="utf-8")
    sha_h = re.search(r'g_model_sha256\[\] = "([0-9a-f]{64})"', model_h).group(1)
    if sha_h != sha256(artifacts / "model_int8.tflite"):
        raise ReleaseError("model_data.h does not match model_int8.tflite: regenerate the headers")
    bins = sorted(build_dir.glob("*.ino.bin"))
    if not bins:
        raise ReleaseError(f"no compiled firmware in {build_dir}: run scripts/compile.sh")
    headers = ("model_data.h", "model_params.h", "golden.h")
    newest_header = max((sketch / name).stat().st_mtime for name in headers)
    if bins[0].stat().st_mtime < newest_header:
        raise ReleaseError("the compiled firmware is older than the model headers: compile again")

    artifact_names = ("model_int8.tflite", "model_fp32.tflite", "preprocessing.json", "labels.json",
                      "metrics.json", "golden_vectors.npz", "training_config.json", "comparison.json")
    for name in artifact_names:
        if not (artifacts / name).is_file():
            raise ReleaseError(f"missing release artifact: {artifacts / name}")

    dest = out_root / version
    if dest.exists():
        raise ReleaseError(f"{dest} already exists: a release is immutable, choose another version")
    (dest / "firmware").mkdir(parents=True)
    for name in artifact_names:
        shutil.copy2(artifacts / name, dest / name)
    for f in build_dir.iterdir():
        if f.suffix in (".bin", ".hex", ".elf", ".map") or f.name.endswith(".with_bootloader.hex"):
            shutil.copy2(f, dest / "firmware" / f.name)
    for f in headers:
        shutil.copy2(sketch / f, dest / "firmware" / f)

    lock = versions_lock()
    prep = json.loads((artifacts / "preprocessing.json").read_text(encoding="utf-8"))
    metrics = json.loads((artifacts / "metrics.json").read_text(encoding="utf-8"))
    files = {p.relative_to(dest).as_posix(): sha256(p) for p in sorted(dest.rglob("*")) if p.is_file()}
    manifest = {
        "model_version": version,
        "firmware_version": firmware_version(),
        "model_int8_sha256": sha256(dest / "model_int8.tflite"),
        "firmware_bin": bins[0].name,
        "files": files,
        "board": lock["ARDUINO_FQBN"],
        "board_core": lock["ARDUINO_CORE"],
        "board_revision": "rev2" if build_dir.name.endswith("-rev2") else "original",
        "runtime": f"Arduino_TensorFlowLite@{lock['TFLM_ARDUINO_COMMIT'][:8]}",
        "feature_schema": prep["inputs"],
        "labels": json.loads((artifacts / "labels.json").read_text(encoding="utf-8")),
        "test_metrics": {"session": json.loads((artifacts / "training_config.json").read_text(encoding="utf-8"))["test_session"],
                         "macro_f1": metrics["test"]["dense"]["macro_f1"]},
        "tested_os": [],
        "acceptance_status": "candidate",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    (dest / "release_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return dest


# ------------------------------------------------------------------ validate

def validate(release: Path) -> dict:
    """Returns the manifest if the release is acceptable; raises ReleaseError otherwise."""
    mpath = release / "release_manifest.json"
    if not mpath.exists():
        raise ReleaseError(f"{mpath} not found")
    try:
        man = json.loads(mpath.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ReleaseError(f"unreadable manifest (invalid JSON): {e}") from e
    missing = [k for k in REQUIRED if k not in man]
    if missing:
        raise ReleaseError(f"fields missing from the manifest: {missing}")
    for rel, digest in man["files"].items():
        p = release / rel
        if not p.exists():
            raise ReleaseError(f"missing file: {rel}")
        if sha256(p) != digest:
            raise ReleaseError(f"file modified since the release was built (SHA-256 differs): {rel}")
    for path in sorted(release.rglob("*")):
        if path.is_file() and path != mpath:
            rel = path.relative_to(release).as_posix()
            if rel not in man["files"]:
                raise ReleaseError(f"file missing from the manifest: {rel}")
    if man["model_int8_sha256"] != sha256(release / "model_int8.tflite"):
        raise ReleaseError("model_int8_sha256 does not match the model")
    if man["labels"] != EXPECTED_LABELS:
        raise ReleaseError(f"labels {man['labels']} differ from the contract {EXPECTED_LABELS}")
    if man["feature_schema"] != EXPECTED_SCHEMA:
        raise ReleaseError(f"feature schema differs from the contract: {man['feature_schema']}")
    lock = versions_lock()
    if man["board"] != lock["ARDUINO_FQBN"] or man["board_core"] != lock["ARDUINO_CORE"]:
        raise ReleaseError(f"board/core {man['board']} {man['board_core']} differ from the pinned ones")
    if not (release / "firmware" / man["firmware_bin"]).exists():
        raise ReleaseError("firmware binary missing")
    if "golden_vectors.npz" not in man["files"]:
        raise ReleaseError("golden vectors missing: the board cannot be checked after the update")
    return man


# ------------------------------------------------------------------ device

def read_device(port: str, timeout_s: float = 10.0) -> dict:
    """Asks for a replay (R) and returns what the board announces: version, SHA-256, replay status."""
    import serial

    info, lines = {}, []
    with serial.Serial(port, 115200, timeout=0.3) as ser:
        time.sleep(0.5)
        ser.reset_input_buffer()
        ser.write(b"R")
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout_s:
            raw = ser.readline()
            if not raw:
                continue
            line = raw.decode("utf-8", "replace").rstrip()
            lines.append(line)
            info.update(re.findall(r"(\w+)=(\S+)", line) if line.startswith("#") else [])
            if line.startswith("ERROR"):
                info["error"] = line
            if line.startswith("REPLAY STATUS"):
                info["replay"] = line.split()[-1]
                break
    info["log"] = lines
    return info


def pick_port(port: str | None) -> str:
    from .capture import pick_port as pp
    return pp(port)[0]


def flash(release: Path, port: str | None, yes: bool) -> int:
    man = validate(release)
    port = pick_port(port)
    print(f"Release {man['model_version']} VALID (files, SHA-256, labels, schema, board).")
    print("Plan:")
    print(f"  1. upload {release / 'firmware' / man['firmware_bin']} to {port} (USB, supervised)")
    print(f"  2. read what the board announces and require model_version={man['model_version']}, "
          f"model_sha256={man['model_int8_sha256'][:16]}...")
    print("  3. require REPLAY STATUS OK on the golden vectors")
    if not yes and input("Continue? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Cancelled: nothing was uploaded.")
        return 1
    previous = load_state()
    last_confirmed = previous.get("last_confirmed") or previous.get("confirmed")
    state = {"desired": man["model_version"], "confirmed": None, "port": port,
             "last_confirmed": last_confirmed}
    _write_state(state)
    r = arduino_cli("upload", "-p", port, "--fqbn", man["board"],
                    "--input-file", str(release / "firmware" / man["firmware_bin"]))
    if r.returncode != 0:
        print(r.stdout[-500:], r.stderr[-500:])
        print("UPLOAD FAILED. The board may still run the previous image or have no program: "
              "double-press RESET, then run flash again with the previous release.")
        return 2
    time.sleep(2.0)
    dev = read_device(port)
    print(f"The board announces: model_version={dev.get('model_version')} "
          f"model_sha256={str(dev.get('model_sha256'))[:16]}... replay={dev.get('replay')}")
    checks = {
        "version": dev.get("model_version") == man["model_version"],
        "sha256": dev.get("model_sha256") == man["model_int8_sha256"],
        "replay": dev.get("replay") == "OK",
        "revision": dev.get("board_revision") == man["board_revision"],
    }
    ok = all(checks.values())
    log = release.parent / f"flash-{man['model_version']}-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.log"
    log.write_text("\n".join(dev["log"]) + f"\n# checks {checks}\n", encoding="utf-8", newline="\n")
    if ok:
        _write_state({**state, "confirmed": man["model_version"], "last_confirmed": man["model_version"]})
        print(f"CONFIRMED: the board runs {man['model_version']} and replays its golden vectors. Log: {log.name}")
        return 0
    _write_state({**state, "failed_checks": [k for k, v in checks.items() if not v]})
    print(f"ACCEPTANCE REFUSED {[k for k, v in checks.items() if not v]}. Log: {log.name}")
    print("Restore the last confirmed release with: python -m aiot_motion.release rollback")
    return 3


def load_state() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def _write_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    state["updated_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    temporary = STATE.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8", newline="\n")
    temporary.replace(STATE)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m aiot_motion.release", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--version", required=True)
    b.add_argument("--artifacts", type=Path, default=ROOT / "artifacts/motion")
    b.add_argument("--build-dir", type=Path, default=ROOT / "build/infer_nano")
    b.add_argument("--sketch", type=Path, default=SKETCH)
    b.add_argument("--out", type=Path, default=ROOT / "releases")
    v = sub.add_parser("validate")
    v.add_argument("release", type=Path)
    f = sub.add_parser("flash")
    f.add_argument("release", type=Path)
    f.add_argument("--port")
    f.add_argument("--yes", action="store_true")
    rollback = sub.add_parser("rollback", help="upload the last confirmed release again")
    rollback.add_argument("--registry", type=Path, default=ROOT / "releases")
    rollback.add_argument("--port")
    rollback.add_argument("--yes", action="store_true")
    s = sub.add_parser("status")
    s.add_argument("--port")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "build":
            dest = build(args.version, args.artifacts, args.build_dir, args.sketch, args.out)
            try:
                shown = dest.resolve().relative_to(Path.cwd().resolve())
            except ValueError:
                shown = dest
            print(f"release written: {shown}")
            validate(dest)
            print("validation: OK")
            return 0
        if args.cmd == "validate":
            man = validate(args.release)
            print(f"VALID: {man['model_version']} (firmware {man['firmware_version']}, "
                  f"model {man['model_int8_sha256'][:16]}..., {len(man['files'])} files checked)")
            return 0
        if args.cmd == "flash":
            return flash(args.release, args.port, args.yes)
        state = load_state()
        if args.cmd == "rollback":
            version = state.get("last_confirmed") or state.get("confirmed")
            if not version or Path(version).name != version:
                raise ReleaseError("no previously confirmed release in this workspace")
            return flash(args.registry / version, args.port, args.yes)
        dev = read_device(pick_port(args.port))
        print(f"desired state    : {state.get('desired')}")
        print(f"confirmed state  : {state.get('confirmed')}")
        print(f"rollback target  : {state.get('last_confirmed')}")
        print(f"board announces  : {dev.get('model_version')} / {str(dev.get('model_sha256'))[:16]}... / replay {dev.get('replay')}")
        return 0
    except ReleaseError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
