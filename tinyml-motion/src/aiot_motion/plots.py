"""Lab 7-8: plot a recording, one window, or the feature table.

  uv run python -m aiot_motion.plots signal    s01_periodic_t01 [--data data] [--show]
  uv run python -m aiot_motion.plots intervals s01_periodic_t01 [--data data] [--show]
  uv run python -m aiot_motion.plots window    s01_periodic_t01 [--start 1024] [--data data] [--show]
  uv run python -m aiot_motion.plots features  [--table results/lab07-08/features.csv] [--show]

A recording is named by its identifier (session_gesture_tNN) or by the path of its CSV.
Images go to results/lab07-08/figures/. --show also opens them in a window.

Every value comes from aiot_motion.features, the same code that builds features.csv:
the plots never recompute a feature their own way. Nothing is repaired or
interpolated: a gap stays visible.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

from . import dataset, features as F, recording

CONDITIONS = ["stationary", "periodic", "impact"]
COLORS = {"stationary": "#4c72b0", "periodic": "#dd8452", "impact": "#55a868"}
UNITS = {"rms_g": "g", "crest_factor": "no unit", "dominant_hz": "Hz", "band_power_g2": "g²"}
OUT = Path("results/lab07-08/figures")


def _plt(show: bool):
    # Outside Jupyter and without --show: a backend without a window (works without a screen).
    if not show and "ipykernel" not in sys.modules:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"figure.dpi": 110, "font.size": 9,
                         "axes.spines.top": False, "axes.spines.right": False})
    return plt


def _finish(plt, fig, out: Path | None, show: bool) -> Path | None:
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out, bbox_inches="tight")
        print(f"-> {out}")
    if show:
        plt.show()
    plt.close(fig)
    return out


def resolve_recording(name: str, data_root: Path) -> Path:
    """Accepts the path of a CSV or a recording identifier (e.g. s01_periodic_t01)."""
    p = Path(name)
    if p.suffix == ".csv":
        if not p.exists():
            raise SystemExit(f"file not found: {p}")
        return p
    session = name.split("_")[0]
    for accepted in (True, False):
        path = dataset.recording_path(data_root, session, name, accepted)
        if path.exists():
            return path
    raise SystemExit(f"recording {name} not found in {data_root}/raw or {data_root}/rejected. "
                     f"Without a board, add --data datasets/motion-nano-v1.")


def source_tag(csv_path: Path) -> str:
    """Origin of the data, read from the .json written next to the CSV at capture time."""
    meta = Path(csv_path).with_suffix(".json")
    if not meta.exists():
        return "UNKNOWN SOURCE (no .json)"
    src = json.loads(meta.read_text(encoding="utf-8")).get("source", "")
    return {"hardware": "MEASURED", "simulated": "SIMULATED"}.get(src, f"SOURCE {src or 'UNKNOWN'}")


# ------------------------------------------------------------------ one recording

def plot_signal(path: Path, out_dir: Path | None = OUT, show: bool = False) -> Path | None:
    """Three axes against time, the 256-sample windows (green valid, red invalid) and the
    four features of each window, plotted at the window centre."""
    plt = _plt(show)
    path = Path(path)
    df = recording.read_csv(path)
    qc = recording.quality(df)
    f = F.extract(df)
    t_s = df["t_us"].to_numpy(np.float64) * 1e-6
    t0 = t_s[0]

    fig, axes = plt.subplots(8, 1, figsize=(10, 12), sharex=True,
                             gridspec_kw={"height_ratios": [1.3, 1.3, 1.3, 0.6, 1, 1, 1, 1]})
    # One panel per axis: gravity (~1 g on z) would otherwise flatten the small x variations.
    for ax, col, c in zip(axes[:3], ("ax_g", "ay_g", "az_g"), ("#c2410c", "#2563eb", "#6b7280")):
        ax.plot(t_s - t0, df[col], lw=0.8, color=c)
        ax.set_ylabel(f"{col}\n(g)", fontsize=8)
    axes[0].text(0.01, 0.9, "axis used for the features", transform=axes[0].transAxes,
                 fontsize=8, color="#c2410c", va="top")
    verdict = "VALID" if qc.valid else "INVALID: " + ", ".join(qc.reasons)
    axes[0].set_title(f"{source_tag(path)}: {path.name}, {qc.n_samples} samples, {qc.measured_fs_hz:.1f} Hz, "
                      f"{qc.n_gaps} gap(s), {verdict}")

    # Window strip: one bar per window, on two alternating rows to show the overlap.
    ax = axes[3]
    for i, r in f.iterrows():
        a, b = t_s[r.start] - t0, t_s[r.end - 1] - t0
        ax.barh(i % 2, b - a, left=a, height=0.8, color="#16a34a" if r.valid else "#dc2626", alpha=0.6)
    ax.set_yticks([])
    ax.set_ylabel("windows", rotation=0, ha="right", va="center")

    # Invalid windows are NaN: the line breaks instead of bridging the defect.
    v = f[f.valid]
    centres = np.array([(t_s[s] + t_s[e - 1]) / 2 - t0 for s, e in zip(f.start, f.end)])
    for ax, name in zip(axes[4:], F.FEATURES):
        if len(v):
            ax.plot(centres, f[name], "o-", ms=3, lw=1, color="#111827")
        ax.set_ylabel(f"{name}\n({UNITS[name]})", fontsize=8)
    axes[-1].set_xlabel("time since the first sample (s)")
    if not len(v):
        axes[4].text(0.5, 0.5, "no valid window", transform=axes[4].transAxes, ha="center")
    fig.tight_layout()
    print(f"{len(f)} windows, {len(v)} valid")
    return _finish(plt, fig, out_dir / f"signal_{path.stem}.png" if out_dir else None, show)


def plot_intervals(path: Path, out_dir: Path | None = OUT, show: bool = False) -> Path | None:
    """Histogram of the intervals between consecutive timestamps: the measured rate and its jitter."""
    plt = _plt(show)
    path = Path(path)
    df = recording.read_csv(path)
    qc = recording.quality(df)
    dt = np.diff(df["t_us"].to_numpy(np.int64))
    fig, ax = plt.subplots(figsize=(7, 3))
    ax.hist(dt, bins=60, color="#6b7280")
    ax.axvline(qc.median_dt_us, color="#c2410c", lw=1.5, label=f"median {qc.median_dt_us:.0f} µs")
    ax.axvline(recording.GAP_FACTOR * qc.median_dt_us, color="#dc2626", ls="--", lw=1,
               label=f"gap threshold {recording.GAP_FACTOR} × median")
    ax.set_xlabel("interval between two samples, t_us[n+1] − t_us[n] (µs)")
    ax.set_ylabel("count")
    ax.set_title(f"{source_tag(path)}: {path.name}, {len(dt)} intervals, measured rate "
                 f"{qc.measured_fs_hz:.2f} Hz, {qc.n_gaps} gap(s)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    return _finish(plt, fig, out_dir / f"intervals_{path.stem}.png" if out_dir else None, show)


def window_details(df: pd.DataFrame, start: int) -> dict:
    """Every intermediate value of one window, computed by aiot_motion.features."""
    seq = df["seq"].to_numpy(np.int64)[start:start + F.N]
    t = df["t_us"].to_numpy(np.int64)[start:start + F.N]
    if len(t) < F.N:
        raise SystemExit(f"window [{start}, {start + F.N}) goes past the end of the recording ({len(df)} samples)")
    ok, why = F.window_is_valid(seq, t)
    if not ok:
        raise SystemExit(f"window starting at {start} is invalid ({why}): choose another --start")
    x = df["ax_g"].to_numpy(np.float64)[start:start + F.N]
    fs = F.fs_window(t)
    c = x - x.mean()
    f, P = F.psd_one_sided(c, fs)
    return {"start": start, "t_s": (t - t[0]) * 1e-6, "x": x, "c": c, "w": F.hann_periodic(F.N),
            "fs": fs, "f": f, "P": P, "features": F.compute(x, fs)}


def plot_window(path: Path, start: int = 0, out_dir: Path | None = OUT, show: bool = False) -> Path | None:
    """One window: raw ax, centred and Hann-weighted signal, spectrum with the band and dominant peak."""
    plt = _plt(show)
    path = Path(path)
    d = window_details(recording.read_csv(path), start)
    ft = d["features"]
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.4))
    axes[0].plot(d["t_s"], d["x"], lw=0.9, color="#c2410c")
    axes[0].axhline(d["x"].mean(), color="#111827", ls="--", lw=1, label=f"mean {d['x'].mean():+.4f} g")
    axes[0].set(xlabel="time in the window (s)", ylabel="ax_g (g)", title="1. raw window (256 samples)")
    axes[0].legend(fontsize=8)
    axes[1].plot(d["t_s"], d["c"], lw=0.9, color="#c2410c", label="centred c[n]")
    axes[1].plot(d["t_s"], d["c"] * d["w"], lw=0.9, color="#2563eb", label="c[n] · Hann w[n]")
    axes[1].axhline(ft.rms_g, color="#16a34a", lw=1, label=f"rms {ft.rms_g:.4g} g")
    axes[1].axhline(-ft.rms_g, color="#16a34a", lw=1)
    axes[1].set(xlabel="time in the window (s)", ylabel="g", title="2. centred, then weighted for the FFT")
    axes[1].legend(fontsize=8)
    band = (d["f"] >= F.BAND_HZ[0]) & (d["f"] <= F.BAND_HZ[1])
    axes[2].semilogy(d["f"][1:], d["P"][1:], lw=0.9, color="#111827")
    axes[2].axvspan(*F.BAND_HZ, color="#e5e7eb", label=f"band {F.BAND_HZ[0]}–{F.BAND_HZ[1]:g} Hz")
    if not ft.rms_zero:
        k = int(np.flatnonzero(band)[np.argmax(d["P"][band])])
        axes[2].plot(d["f"][k], d["P"][k], "o", color="#c2410c", label=f"dominant {ft.dominant_hz:.2f} Hz")
    axes[2].set(xlabel="frequency (Hz)", ylabel="PSD (g²/Hz)", title="3. power spectral density")
    axes[2].legend(fontsize=8)
    fig.suptitle(f"{source_tag(path)}: {path.stem} @ sample {start}, fs_win {d['fs']:.2f} Hz   |   "
                 f"rms_g {ft.rms_g:.4g}  crest_factor {ft.crest_factor:.3f}  dominant_hz {ft.dominant_hz:.3f}  "
                 f"band_power_g2 {ft.band_power_g2:.4g}", fontsize=9)
    fig.tight_layout()
    return _finish(plt, fig, out_dir / f"window_{path.stem}_{start}.png" if out_dir else None, show)


# ------------------------------------------------------------------ the feature table

def plot_features(table_path: Path, out_dir: Path | None = OUT, show: bool = False) -> list[Path]:
    """Box plots of each feature per gesture, and two scatter plots (colour = gesture, marker = session)."""
    plt = _plt(show)
    table_path = Path(table_path)
    if not table_path.exists():
        raise SystemExit(f"{table_path} not found: run `python -m aiot_motion.build_features` first.")
    table = pd.read_csv(table_path)
    v = table[table["valid"].astype(str) == "True"]
    if v.empty:
        raise SystemExit(f"no valid window in {table_path}")
    conds = [c for c in CONDITIONS if c in set(v.condition)] + sorted(set(v.condition) - set(CONDITIONS))
    simulated = (table["source"] == "simulated").any()
    tag = "SIMULATED" if simulated else "MEASURED"
    outs = []

    fig, axes = plt.subplots(1, 4, figsize=(13, 3.6))
    for ax, name in zip(axes, F.FEATURES):
        data = [v.loc[v.condition == c, name].to_numpy() for c in conds]
        bp = ax.boxplot(data, patch_artist=True, showfliers=True, flierprops={"markersize": 2})
        for patch, c in zip(bp["boxes"], conds):
            patch.set_facecolor(COLORS.get(c, "#9ca3af"))
            patch.set_alpha(0.7)
        ax.set_xticks(range(1, len(conds) + 1), conds, rotation=20)
        ax.set_title(f"{name} ({UNITS[name]})")
        if name in ("rms_g", "band_power_g2"):
            ax.set_yscale("log")
    fig.suptitle(f"{tag}: distribution of each feature per gesture ({len(v)} valid windows)")
    fig.tight_layout()
    outs.append(_finish(plt, fig, out_dir / "features_boxes.png" if out_dir else None, show))

    fig2, axes = plt.subplots(1, 2, figsize=(11, 4.4))
    markers = "osD^vP*X"
    sessions = sorted(v.session_id.unique())
    for ax, (fx, fy) in zip(axes, (("rms_g", "crest_factor"), ("dominant_hz", "band_power_g2"))):
        for c in conds:
            for k, s in enumerate(sessions):
                d = v[(v.condition == c) & (v.session_id == s)]
                ax.scatter(d[fx], d[fy], s=14, alpha=0.75, color=COLORS.get(c, "#9ca3af"),
                           marker=markers[k % len(markers)], edgecolors="none")
        ax.set_xlabel(f"{fx} ({UNITS[fx]})")
        ax.set_ylabel(f"{fy} ({UNITS[fy]})")
        if fx == "rms_g":
            ax.set_xscale("log")
        if fy == "band_power_g2":
            ax.set_yscale("log")
    handles = [plt.Line2D([], [], ls="", marker="o", color=COLORS.get(c, "#9ca3af"), label=c) for c in conds]
    handles += [plt.Line2D([], [], ls="", marker=markers[k % len(markers)], color="#374151", label=s)
                for k, s in enumerate(sessions)]
    axes[1].legend(handles=handles, fontsize=7, loc="best")
    fig2.suptitle(f"{tag}: colour = gesture, marker = session")
    fig2.tight_layout()
    outs.append(_finish(plt, fig2, out_dir / "features_scatter.png" if out_dir else None, show))
    if simulated:
        print("Warning: the table contains SIMULATED data.")
    return outs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m aiot_motion.plots", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    rec = []
    for name, helptext in (("signal", "a recording, its windows and features"),
                           ("intervals", "the timestamp intervals of a recording"),
                           ("window", "one 256-sample window, step by step")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("recording", help="identifier (e.g. s01_periodic_t01) or path of a CSV")
        p.add_argument("--data", default="data", type=Path, help="dataset root (default: data)")
        rec.append(p)
    rec[2].add_argument("--start", type=int, default=0, help="first sample of the window (multiple of 128)")
    ft = sub.add_parser("features", help="the feature table")
    ft.add_argument("--table", default="results/lab07-08/features.csv", type=Path)
    for p in (*rec, ft):
        p.add_argument("--out", default=OUT, type=Path)
        p.add_argument("--show", action="store_true", help="also open the figures in a window")
    args = ap.parse_args(argv)
    if args.cmd == "features":
        plot_features(args.table, args.out, args.show)
        return 0
    path = resolve_recording(args.recording, args.data)
    if args.cmd == "signal":
        plot_signal(path, args.out, args.show)
    elif args.cmd == "intervals":
        plot_intervals(path, args.out, args.show)
    else:
        plot_window(path, args.start, args.out, args.show)
    return 0


if __name__ == "__main__":
    sys.exit(main())
