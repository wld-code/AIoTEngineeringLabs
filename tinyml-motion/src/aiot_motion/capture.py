"""Lab 7-8 capture tool (command line).

  uv run python -m aiot_motion.capture ports
  uv run python -m aiot_motion.capture info    [--port PORT]
  uv run python -m aiot_motion.capture record  --session s01 --condition stationary --trial 1 [--port PORT]
  uv run python -m aiot_motion.capture guided  --session s01 [--port PORT]

Without --port, the tool picks the Arduino board (VID 0x2341) only if it is the ONLY one;
otherwise it stops and lists the ports. No port name is ever assumed.

After each recording, the quality check is printed and you accept (y) or reject (n)
the trial. Rejected trials are kept in data/rejected/ and recorded in the manifest
with valid=0: they are set aside, never deleted.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import dataset, recording

ARDUINO_VID = 0x2341
INSTRUCTIONS = {
    "stationary": "Lay the board flat on the table and DO NOT TOUCH IT any more (leave the cable still too).",
    "periodic": "Slide the board back and forth ALONG THE CABLE (x axis), steadily "
                "(about one round trip per second), without turning it.",
    "impact": "Board lying flat. Tap the table gently next to the board, once or twice per second, "
              "for the WHOLE recording. Never hit the board.",
}


TEST_SESSION_HINT = "s05"   # the session Lab 9-10 keeps apart for the final test
VARY_HINT = ("move the board to another spot, turn it a quarter turn, and vary the sliding speed "
             "or the tapping strength a little")


class CaptureError(RuntimeError):
    pass


def session_overview(root: Path) -> dict[str, set[str]]:
    """Accepted gestures per session, read from the manifest."""
    out: dict[str, set[str]] = {}
    for r in dataset.read_manifest(root):
        out.setdefault(r["session_id"], set())
        if r["valid"] == "1":
            out[r["session_id"]].add(r["condition"])
    return out


def print_session_plan(args) -> None:
    """What guided mode is about to do, and what is already in the dataset."""
    root = Path(args.data)
    sessions = session_overview(root)
    print(f"\nGUIDED SESSION {args.session}")
    print(f"  {len(dataset.CONDITIONS)} gestures, one {args.duration:.0f}-second recording each: "
          + " -> ".join(f"{i}. {c}" for i, c in enumerate(dataset.CONDITIONS, 1)))
    print(f"  files go to {root / 'raw' / args.session}/ (accepted) or {root / 'rejected' / args.session}/")
    if sessions:
        print("  already in the dataset:")
        for sid in sorted(sessions):
            done = [c for c in dataset.CONDITIONS if c in sessions[sid]]
            missing = [c for c in dataset.CONDITIONS if c not in sessions[sid]]
            state = "complete" if not missing else "missing " + ", ".join(missing)
            print(f"    {sid}: {', '.join(done) or 'nothing accepted'} ({state})")
    else:
        print("  the dataset is empty: this is your first session")
    if args.session in sessions:
        print(f"  NOTE: {args.session} already has recordings; gestures already accepted get a new trial number")
    print(f"  A session is one setup. Before each new session, {VARY_HINT}.")
    print(f"  Record at least four sessions; Lab 9-10 keeps {TEST_SESSION_HINT} apart for the final test.")


def list_ports():
    from serial.tools import list_ports as lp

    return list(lp.comports())


def pick_port(port: str | None):
    """Returns (device, USB serial number)."""
    ports = list_ports()
    if port:
        for p in ports:
            if p.device == port:
                return p.device, p.serial_number
        return port, None
    arduinos = [p for p in ports if p.vid == ARDUINO_VID]
    if len(arduinos) != 1:
        listing = "\n".join(f"  {p.device}  {p.description}  VID:PID={p.vid}:{p.pid}" for p in ports) or "  (none)"
        raise CaptureError(f"{len(arduinos)} Arduino board(s) found; pass --port.\nPorts:\n{listing}")
    return arduinos[0].device, arduinos[0].serial_number


def open_port(device: str):
    import serial

    try:
        ser = serial.Serial(device, 115200, timeout=0.2)
    except serial.SerialException as e:
        raise CaptureError(f"cannot open {device}: {e}\n"
                           "Is the port already open (serial monitor, IDE, notebook)?") from e
    time.sleep(0.3)
    ser.reset_input_buffer()
    return ser


def _readline(ser) -> str | None:
    raw = ser.readline()
    if not raw:
        return None
    return raw.decode("utf-8", "replace").rstrip("\r\n")


def command(ser, cmd: str, expect: str, timeout_s: float = 3.0) -> str:
    ser.write((cmd + "\n").encode())
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        line = _readline(ser)
        if line is None:
            continue
        if line.startswith("ERROR"):
            raise CaptureError(f"the board answers: {line}")
        if line.startswith(expect):
            return line
    raise CaptureError(f"no '{expect}' answer to '{cmd}' within {timeout_s} s. "
                       "Is the imu_capture firmware uploaded?")


def parse_fields(line: str) -> dict:
    return dict(item.split("=", 1) for item in line.split()[1:] if "=" in item)


def acquire(ser, rid: str, duration_s: float):
    """Sends START, reads for duration_s, sends STOP and waits for END. Returns (info, lines, n_announced)."""
    begin = command(ser, f"START {rid}", "BEGIN")
    info = parse_fields(begin)
    lines: list[str] = []
    t0 = time.monotonic()
    last_print = 0.0
    while time.monotonic() - t0 < duration_s:
        line = _readline(ser)
        if line is None:
            continue
        if line.startswith("ERROR"):
            raise CaptureError(f"the board answers: {line}")
        if line and line[0].isdigit():
            lines.append(line)
        el = time.monotonic() - t0
        if el - last_print >= 1.0:
            last_print = el
            print(f"\r  recording... {el:4.0f} / {duration_s:.0f} s   ({len(lines)} samples)", end="", flush=True)
    print()
    ser.write(b"STOP\n")
    t1 = time.monotonic()
    n_announced = None
    while time.monotonic() - t1 < 5.0:
        line = _readline(ser)
        if line is None:
            continue
        if line.startswith("END"):
            n_announced = int(parse_fields(line)["n"])
            break
        if line and line[0].isdigit():
            lines.append(line)
    if n_announced is None:
        raise CaptureError("the board did not confirm the end (END): disconnected?")
    return info, lines, n_announced


def ask(prompt: str, default_yes: bool) -> bool:
    try:
        ans = input(prompt).strip().lower()
    except EOFError:
        return default_yes
    if not ans:
        return default_yes
    return ans in ("y", "yes")


def next_free_trial(root: Path, session: str, condition: str, trial: int) -> int:
    taken = {r["recording_id"] for r in dataset.read_manifest(root)}
    while dataset.recording_id(session, condition, trial) in taken:
        trial += 1
    return trial


def record_one(ser, usb_serial, args, condition: str, trial: int, step: str = "") -> bool:
    rid = dataset.recording_id(args.session, condition, trial)
    root = Path(args.data)
    if any(r["recording_id"] == rid for r in dataset.read_manifest(root)):
        raise CaptureError(f"{rid} already exists in {root / 'manifest.csv'}: use --trial {trial + 1}")
    head = f"GESTURE {step}: {condition}" if step else condition
    print(f"\n=== {head}  ({rid}, {args.duration:.0f} s) ===\n{INSTRUCTIONS[condition]}")
    if not args.yes:
        input("Press Enter to start the countdown... ")
    for i in range(args.countdown, 0, -1):
        print(f"  starting in {i}...", flush=True)
        time.sleep(1)
    if condition != "stationary":
        # The movement must already be running when the recording starts; otherwise the
        # first windows, labelled "periodic" or "impact", would be still.
        print("  START THE MOVEMENT NOW. Recording begins in 2 s, keep going until the end")
        time.sleep(2)
    print("  RECORDING")
    info, lines, n_announced = acquire(ser, rid, args.duration)
    df, rejected = recording.parse_lines(lines)
    qc = recording.quality(df, min_windows=args.min_windows)
    notes = []
    if rejected:
        notes.append(f"{len(rejected)} unreadable line(s)")
    if n_announced != len(df):
        notes.append(f"board: {n_announced} samples sent, computer: {len(df)} received")
        qc.valid = False
        qc.reasons.append("samples lost between the board and the computer")
    print(recording.format_report(qc))
    for n in notes:
        print("  note:", n)

    if args.yes:
        accepted = qc.valid
    else:
        accepted = ask(f"Accept this trial? [{'Y/n' if qc.valid else 'y/N'}] ", qc.valid)
    if accepted and not qc.valid:
        notes.append("accepted despite an invalid quality check (operator decision)")
    if not accepted:
        notes.append("rejected by the operator" if qc.valid else "rejected (invalid quality check)")

    path = dataset.recording_path(root, args.session, rid, accepted)
    recording.write_csv(df, path)
    meta = {
        "recording_id": rid, "session_id": args.session, "condition": condition, "trial": trial,
        "source": "hardware", "firmware": info.get("firmware"), "board_revision": info.get("board_revision"),
        "imu": info.get("imu"), "odr_nominal_hz": float(info.get("odr_nominal_hz", "nan")),
        "board_id": dataset.board_id(usb_serial), "requested_duration_s": args.duration,
        "captured_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "os": f"{platform.system()} {platform.release()}", "python": platform.python_version(),
        "protocol": INSTRUCTIONS[condition], "quality": qc.to_dict(), "notes": notes, "accepted": accepted,
    }
    path.with_suffix(".json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    dataset.append_manifest(root, {
        "recording_id": rid, "session_id": args.session, "condition": condition, "trial": trial,
        "board_revision": info.get("board_revision"), "board_id": meta["board_id"], "source": "hardware",
        "requested_fs_hz": info.get("odr_nominal_hz"), "measured_fs_hz": f"{qc.measured_fs_hz:.3f}",
        "valid": int(accepted), "notes": "; ".join(notes),
    })
    print(f"  -> {'ACCEPTED' if accepted else 'REJECTED'}: {path}")
    return accepted


def print_session_summary(args, results: dict) -> None:
    root = Path(args.data)
    print(f"\nSESSION {args.session} SUMMARY")
    for cond, (ok, rid) in results.items():
        path = dataset.recording_path(root, args.session, rid, ok)
        print(f"  {cond:10s} {'ACCEPTED' if ok else 'REJECTED':8s} {path}")
    sessions = session_overview(root)
    complete = sorted(s for s, c in sessions.items() if set(dataset.CONDITIONS) <= c)
    print(f"  complete sessions in {root}: {', '.join(complete) or 'none'} ({len(complete)})")
    if not all(ok for ok, _ in results.values()):
        missing = [c for c, (ok, _) in results.items() if not ok]
        print(f"  next: record the missing gesture(s) with "
              f"`capture record --session {args.session} --condition {missing[0]} --trial <next number>`")
    elif len(complete) < 4:
        nxt = next(f"s{i:02d}" for i in range(1, 100) if f"s{i:02d}" not in sessions)
        print(f"  next: {VARY_HINT}, then run `capture guided --session {nxt}`")
    else:
        print("  next: build the feature table with `python -m aiot_motion.build_features`")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m aiot_motion.capture", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ports", help="list the serial ports")
    p_info = sub.add_parser("info", help="query the firmware")
    p_info.add_argument("--port")
    for name in ("record", "guided"):
        p = sub.add_parser(name)
        p.add_argument("--port")
        p.add_argument("--session", required=True, help="session identifier, e.g. s01")
        p.add_argument("--duration", type=float, default=20.0, help="duration in seconds (default 20)")
        p.add_argument("--countdown", type=int, default=3)
        p.add_argument("--min-windows", type=int, default=3, help="gap-free 256-sample windows required")
        p.add_argument("--data", default="data", help="dataset folder (default data/)")
        p.add_argument("--yes", action="store_true", help="no questions: accept when the quality check is valid")
        if name == "record":
            p.add_argument("--condition", required=True, choices=dataset.CONDITIONS)
            p.add_argument("--trial", type=int, default=1)
        else:
            p.add_argument("--trial", type=int, default=1, help="trial number for the three conditions")
    args = ap.parse_args(argv)

    try:
        if args.cmd == "ports":
            for p in list_ports():
                tag = "  <- Arduino" if p.vid == ARDUINO_VID else ""
                print(f"{p.device}  {p.description}  VID:PID={p.vid}:{p.pid}{tag}")
            return 0
        device, usb_serial = pick_port(args.port)
        with open_port(device) as ser:
            info = command(ser, "INFO", "INFO")
            print(f"{device}: {info}")
            if args.cmd == "info":
                return 0
            if args.cmd == "record":
                ok = record_one(ser, usb_serial, args, args.condition, args.trial)
                return 0 if ok else 1
            print_session_plan(args)
            results = {}
            n = len(dataset.CONDITIONS)
            for i, cond in enumerate(dataset.CONDITIONS, 1):
                trial = next_free_trial(Path(args.data), args.session, cond, args.trial)
                while True:
                    ok = record_one(ser, usb_serial, args, cond, trial, step=f"{i}/{n}")
                    results[cond] = (ok, dataset.recording_id(args.session, cond, trial))
                    if ok or args.yes or not ask("Record this gesture again? [Y/n] ", True):
                        break
                    trial += 1
            print_session_summary(args, results)
            return 0 if all(ok for ok, _ in results.values()) else 1
    except CaptureError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
