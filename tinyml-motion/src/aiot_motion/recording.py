"""Raw accelerometer recordings: reading, writing and quality check.

Recording format (docs/DATA_CONTRACT.md): CSV `seq,t_us,ax_g,ay_g,az_g`,
where `t_us` is the sampling instant on the board, relative to the first sample.

The quality check repairs nothing: it measures and reports. A gap is never
interpolated; windowing later rejects the windows that contain it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

COLUMNS = ["seq", "t_us", "ax_g", "ay_g", "az_g"]
GAP_FACTOR = 1.5           # interval > 1.5 × median = gap (data contract)
ACCEL_RANGE_G = 4.0        # full scale set by both IMU libraries (±4 g)
N_WINDOW = 256             # contract window size


@dataclass
class QualityReport:
    n_samples: int
    duration_s: float
    measured_fs_hz: float          # (n-1) / duration, over the whole recording
    median_dt_us: float
    jitter_cv: float               # standard deviation / mean of the intervals
    n_seq_errors: int              # seq not consecutive (jump, duplicate, step back)
    n_time_errors: int             # t_us not strictly increasing
    n_gaps: int                    # intervals > GAP_FACTOR × median
    max_gap_us: int
    n_nan: int
    n_saturated: int               # |a| ≥ full scale on at least one axis
    n_windows_possible: int        # windows of N samples without a gap (hop = N/2)
    valid: bool
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def read_csv(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    return df[COLUMNS]


def write_csv(df: pd.DataFrame, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df[COLUMNS].to_csv(path, index=False, float_format="%.5f")


def parse_lines(lines: list[str]) -> tuple[pd.DataFrame, list[str]]:
    """Converts the data lines received from the firmware into a table.

    Returns (data, rejected lines). A malformed line (cut transmission, stray
    character) is rejected and counted, never repaired.
    """
    rows, rejected = [], []
    for line in lines:
        parts = line.strip().split(",")
        if len(parts) != 5:
            rejected.append(line)
            continue
        try:
            rows.append((int(parts[0]), int(parts[1]), float(parts[2]), float(parts[3]), float(parts[4])))
        except ValueError:
            rejected.append(line)
    df = pd.DataFrame(rows, columns=COLUMNS)
    return df.astype({"seq": "int64", "t_us": "int64"}), rejected


def _windows_without_gap(gap_mask: np.ndarray, n_samples: int, n: int = N_WINDOW) -> int:
    """Number of windows [s, s+n) with a hop of n/2 that contain no gap.

    gap_mask[i] is true when the interval between sample i and i+1 is invalid.
    """
    if n_samples < n:
        return 0
    bad = np.concatenate([[0], np.cumsum(gap_mask.astype(int))])
    return sum(1 for s in range(0, n_samples - n + 1, n // 2) if bad[s + n - 1] - bad[s] == 0)


def quality(df: pd.DataFrame, min_windows: int = 1) -> QualityReport:
    reasons: list[str] = []
    n = len(df)
    if n < 2:
        return QualityReport(n, 0.0, float("nan"), float("nan"), float("nan"), 0, 0, 0, 0, 0, 0, 0, False,
                             ["fewer than 2 samples"])
    seq = df["seq"].to_numpy(np.int64)
    t = df["t_us"].to_numpy(np.int64)
    acc = df[["ax_g", "ay_g", "az_g"]].to_numpy(np.float64)

    dseq = np.diff(seq)
    dt = np.diff(t)
    n_seq_err = int((dseq != 1).sum())
    n_time_err = int((dt <= 0).sum())
    pos = dt[dt > 0]
    med = float(np.median(pos)) if len(pos) else float("nan")
    gap_mask = (dseq != 1) | (dt <= 0) | (dt > GAP_FACTOR * med)
    n_gaps = int((dt > GAP_FACTOR * med).sum())
    duration = (t[-1] - t[0]) * 1e-6
    fs = (n - 1) / duration if duration > 0 else float("nan")
    n_nan = int(np.isnan(acc).any(axis=1).sum())
    n_sat = int((np.abs(acc) >= ACCEL_RANGE_G - 1e-3).any(axis=1).sum())
    n_win = _windows_without_gap(gap_mask, n)

    if n_seq_err:
        reasons.append(f"{n_seq_err} sequence break(s)")
    if n_time_err:
        reasons.append(f"{n_time_err} non-increasing timestamp(s)")
    if n_nan:
        reasons.append(f"{n_nan} NaN sample(s)")
    if n_sat:
        reasons.append(f"{n_sat} sample(s) saturated at ±{ACCEL_RANGE_G:g} g")
    if n_win < min_windows:
        reasons.append(f"{n_win} window(s) of {N_WINDOW} samples without a gap (minimum {min_windows})")
    # Isolated gaps do not invalidate the recording: the windows that contain them
    # are discarded later. They are counted and printed.
    return QualityReport(
        n_samples=n, duration_s=duration, measured_fs_hz=fs, median_dt_us=med,
        jitter_cv=float(dt.std() / dt.mean()) if dt.mean() > 0 else float("nan"),
        n_seq_errors=n_seq_err, n_time_errors=n_time_err, n_gaps=n_gaps,
        max_gap_us=int(dt.max()), n_nan=n_nan, n_saturated=n_sat, n_windows_possible=n_win,
        valid=not reasons, reasons=reasons,
    )


def format_report(r: QualityReport) -> str:
    lines = [
        f"samples           : {r.n_samples} over {r.duration_s:.2f} s",
        f"measured rate     : {r.measured_fs_hz:.2f} Hz (median interval {r.median_dt_us:.0f} µs, CV {r.jitter_cv:.3f})",
        f"sequence / time   : {r.n_seq_errors} break(s), {r.n_time_errors} non-increasing timestamp(s)",
        f"gaps              : {r.n_gaps} (largest {r.max_gap_us} µs)",
        f"NaN / saturated   : {r.n_nan} / {r.n_saturated}",
        f"{N_WINDOW}-sample windows: {r.n_windows_possible} without a gap",
        "VERDICT           : " + ("VALID" if r.valid else "INVALID — " + "; ".join(r.reasons)),
    ]
    return "\n".join(lines)
