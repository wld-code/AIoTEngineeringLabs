"""Lab 12: talk to the infer_nano firmware, keep every run as a log, and summarize it.

  uv run python -m aiot_motion.board replay [--port PORT]
  uv run python -m aiot_motion.board live --gesture periodic [--seconds 20] [--port PORT]
  uv run python -m aiot_motion.board summary results/lab12/live-*.txt

replay  sends R: the board prints its header (firmware, model SHA-256, arena), then replays
        the golden vectors of golden.h. The SHA-256 is compared with the model Lab 11 produced
        (artifacts/motion/release_manifest.json). Exit code 0 only if both checks pass.
live    sends L, keeps the LIVE lines for --seconds, sends L again, and summarizes them:
        classes, scores, timings. --gesture is the gesture you perform, used for the summary.
summary re-reads saved live logs (no board needed) and prints one line per log.

Every run is saved in results/lab12/ with the exact lines the board sent.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .capture import CaptureError, open_port, pick_port
from .train_motion import LABELS

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/lab12"
MANIFEST = ROOT / "artifacts/motion/release_manifest.json"

LIVE_RE = re.compile(
    r"^LIVE (?P<label>\w+)(?P<uncertain> \(uncertain\))?"
    r" stationary=(?P<p_stationary>[\d.]+) periodic=(?P<p_periodic>[\d.]+) impact=(?P<p_impact>[\d.]+)"
    r" \| rms=(?P<rms>[\d.]+) crest=(?P<crest>[\d.]+) dom=(?P<dom>[\d.]+)Hz fs=(?P<fs>[\d.]+)"
    r" feat_us=(?P<feat_us>\d+) invoke_us=(?P<invoke_us>\d+)")


# ------------------------------------------------------------------ parsing (no board needed)

def parse_header(lines: list[str]) -> dict:
    """key=value pairs of the '#' lines, and the ERROR lines."""
    info = {}
    for line in lines:
        if line.startswith("#"):
            info.update(re.findall(r"(\w+)=(.+?)(?= \w+=|$)", line))   # values may hold spaces
        elif line.startswith("ERROR"):
            info.setdefault("errors", []).append(line)
    return info


def parse_replay(lines: list[str]) -> tuple[pd.DataFrame, dict]:
    """The replay table (one row per golden window) and the summary."""
    cols, rows, summary = None, [], {}
    for line in lines:
        if line.startswith("name,"):
            cols = line.split(",")
        elif cols and line.count(",") == len(cols) - 1 and not line.startswith(("#", "REPLAY", "LIVE")):
            rows.append(line.split(","))
        elif line.startswith("REPLAY SUMMARY"):
            summary.update({k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", line)})
        elif line.startswith("REPLAY STATUS"):
            summary["status"] = line.split()[-1]
    table = pd.DataFrame(rows, columns=cols) if cols else pd.DataFrame()
    for c in ("rms", "crest", "dominant_hz", "band_power"):
        if c in table:
            table[c] = table[c].astype(float)
    for c in ("feat_us", "invoke_us"):
        if c in table:
            table[c] = table[c].astype(int)
    for c in ("xq", "yq"):
        if c in table:
            table[c + "_lsb"] = table[c].str.replace("lsb", "").astype(int)
    return table, summary


def parse_live(lines: list[str]) -> pd.DataFrame:
    """One row per LIVE classification."""
    rows = []
    for line in lines:
        m = LIVE_RE.match(line)
        if m:
            d = m.groupdict()
            rows.append({"label": d["label"], "uncertain": bool(d["uncertain"]),
                         **{k: float(d[k]) for k in ("p_stationary", "p_periodic", "p_impact", "rms", "crest", "dom", "fs")},
                         "feat_us": int(d["feat_us"]), "invoke_us": int(d["invoke_us"])})
    return pd.DataFrame(rows)


def live_summary(df: pd.DataFrame, gesture: str | None) -> dict:
    if df.empty:
        return {"n": 0}
    s = {"n": int(len(df)), "counts": {l: int((df.label == l).sum()) for l in LABELS},
         "uncertain": int(df.uncertain.sum()),
         "best_score_mean": float(df[[f"p_{l}" for l in LABELS]].max(axis=1).mean()),
         "feat_us": [int(df.feat_us.min()), int(df.feat_us.max())],
         "invoke_us": [int(df.invoke_us.min()), int(df.invoke_us.max())],
         "fs_hz_mean": float(df.fs.mean())}
    if gesture:
        s["gesture"] = gesture
        s["correct"] = int((df.label == gesture).sum())
    return s


def read_log(path: Path) -> tuple[pd.DataFrame, str | None]:
    """A saved live log: its classifications and the gesture written in its first line."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    m = re.search(r"gesture=(\w+)", lines[0]) if lines else None
    gesture = m.group(1) if m and m.group(1) in LABELS else None
    return parse_live(lines), gesture


def summary_line(s: dict) -> str:
    return (f"{s['n']} windows: " + ", ".join(f"{k} {v}" for k, v in s["counts"].items())
            + (f"; {s['correct']}/{s['n']} {s['gesture']}" if "gesture" in s else "")
            + f"; uncertain {s['uncertain']}; mean best score {s['best_score_mean']:.2f}")


def check_model(header: dict, manifest: Path = MANIFEST) -> dict:
    """Does the board run the model Lab 11 produced?"""
    expected = json.loads(manifest.read_text(encoding="utf-8"))["model_int8_sha256"] if manifest.exists() else None
    return {"board_sha256": header.get("model_sha256"), "expected_sha256": expected,
            "same_model": expected is not None and header.get("model_sha256") == expected}


# ------------------------------------------------------------------ board

def _read_until(ser, stop, timeout_s: float) -> list[str]:
    lines, t0 = [], time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        raw = ser.readline()
        if not raw:
            continue
        line = raw.decode("utf-8", "replace").rstrip("\r\n")
        lines.append(line)
        if stop(line):
            break
    return lines


def _save(kind: str, lines: list[str], out: Path, extra: str = "") -> Path:
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{kind}-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.txt"
    head = f"# host_utc={datetime.now(timezone.utc).isoformat(timespec='seconds')} {extra}".rstrip()
    path.write_text("\n".join([head, *lines]) + "\n", encoding="utf-8", newline="\n")
    return path


def replay(port: str, out: Path = OUT, timeout_s: float = 15.0) -> tuple[list[str], Path]:
    ser = open_port(port)
    try:
        ser.write(b"R")
        lines = _read_until(ser, lambda l: l.startswith("REPLAY STATUS") or l.startswith("ERROR init"), timeout_s)
    finally:
        ser.close()
    return lines, _save("replay", lines, out)


def live(port: str, seconds: float, gesture: str | None, out: Path = OUT, manifest: Path = MANIFEST) -> tuple[list[str], Path]:
    ser = open_port(port)
    try:
        ser.write(b"R")
        probe = _read_until(ser, lambda l: l.startswith(("REPLAY STATUS", "ERROR init")), 15)
        _, summary = parse_replay(probe)
        if summary.get("status") != "OK" or not check_model(parse_header(probe), manifest)["same_model"]:
            path = _save("replay", probe, out)
            raise CaptureError(f"live requires a passing replay and matching model digest; see {path}")
        ser.write(b"L")
        begin = _read_until(ser, lambda l: l.startswith(("LIVE begin", "ERROR")), 3.0)
        if not any(l.startswith("LIVE begin") for l in begin):
            raise CaptureError("the board did not start live mode: " + " | ".join(begin[-3:]))
        header = [line for line in probe if line.startswith("#")]
        lines = header + begin + _read_until(ser, lambda l: False, seconds)
        ser.write(b"L")
        lines += _read_until(ser, lambda l: l.startswith("LIVE end"), 3.0)
    finally:
        ser.close()
    return lines, _save(f"live-{gesture or 'unlabeled'}", lines, out, f"gesture={gesture} seconds={seconds:g}")


def dashboard(log: Path, output: Path) -> None:
    """Render a saved serial session as a local, dependency-free HTML report."""
    from html import escape

    lines = log.read_text(encoding="utf-8").splitlines()
    table = parse_live(lines)
    if table.empty:
        raise CaptureError("the log contains no live classifications")
    version = escape(str(parse_header(lines).get("model_version", "unavailable in this log")))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        '<!doctype html><meta charset="utf-8"><title>Nano motion predictions</title>'
        '<style>body{font:16px system-ui;margin:2rem;color:#172638}'
        'table{border-collapse:collapse}th,td{padding:.35rem .65rem;border-bottom:1px solid #ccd3db}'
        'th{background:#e8f0fa;text-align:left}td{text-align:right}</style>'
        f'<h1>Nano motion predictions</h1><p>Model {version}</p>{table.to_html(index=False, border=0)}',
        encoding="utf-8", newline="\n",
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m aiot_motion.board", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay", help="replay the golden vectors on the board")
    l = sub.add_parser("live", help="classify live for a few seconds")
    l.add_argument("--gesture", choices=LABELS, help="the gesture you perform during the run")
    l.add_argument("--seconds", type=float, default=20.0)
    sm = sub.add_parser("summary", help="summarize saved live logs (no board needed)")
    sm.add_argument("logs", nargs="+", type=Path)
    dash = sub.add_parser("dashboard", help="render a local report from a saved live log")
    dash.add_argument("log", type=Path)
    dash.add_argument("--out", type=Path, default=OUT / "dashboard.html")
    for p in (r, l):
        p.add_argument("--port", help="serial port (default: the only Arduino board connected)")
        p.add_argument("--out", type=Path, default=OUT)
        p.add_argument("--manifest", type=Path, default=MANIFEST)
    a = ap.parse_args(argv)
    if a.cmd == "summary":
        for log in a.logs:
            df, gesture = read_log(log)
            s = live_summary(df, gesture)
            print(f"{log.name}: " + (summary_line(s) if s["n"] else "no LIVE classification"))
        return 0
    try:
        if a.cmd == "dashboard":
            dashboard(a.log, a.out)
            print(a.out)
            return 0
        port = pick_port(a.port)[0]
        if a.cmd == "replay":
            lines, path = replay(port, a.out)
            header, (table, summary) = parse_header(lines), parse_replay(lines)
            model = check_model(header, a.manifest)
            print(f"board: {header.get('firmware')} {header.get('board_revision')} {header.get('imu')}, "
                  f"model {header.get('model_version')} {header.get('model_bytes')} bytes, "
                  f"arena {header.get('arena_used')}/{header.get('arena_size')} bytes")
            for e in header.get("errors", []):
                print(e)
            if not table.empty:
                print(table[["name", "features", "xq", "yq", "class", "expected", "feat_us", "invoke_us", "status"]]
                      .to_string(index=False))
            print(f"replay: {summary.get('ok', 0)}/{summary.get('n', 0)} OK, status {summary.get('status', 'none')}")
            print(f"model SHA-256 on the board {str(model['board_sha256'])[:16]}..., Lab 11 "
                  f"{str(model['expected_sha256'])[:16]}...: {'same model' if model['same_model'] else 'DIFFERENT MODEL'}")
            print(f"log: {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
            return 0 if summary.get("status") == "OK" and model["same_model"] else 1
        lines, path = live(port, a.seconds, a.gesture, a.out, a.manifest)
        s = live_summary(parse_live(lines), a.gesture)
        if not s["n"]:
            print("no LIVE classification received")
            return 1
        print(summary_line(s))
        print(f"features {s['feat_us'][0]}-{s['feat_us'][1]} us, inference {s['invoke_us'][0]}-{s['invoke_us'][1]} us, "
              f"fs {s['fs_hz_mean']:.1f} Hz")
        print(f"log: {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
        return 0
    except CaptureError as e:
        print(f"ERROR: {e}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
