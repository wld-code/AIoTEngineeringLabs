"""Generates the Lab 7-8 to 13 figures and GIFs from REAL data and real board logs.

  uv run python tools/make_figures.py            # every figure
  uv run python tools/make_figures.py --only fig_psd fig_quant

Inputs: datasets/motion-nano-v1 (recordings of an original Nano 33 BLE Sense),
results/lab07-08/features.csv, artifacts/motion/, artifacts/motion-v2/,
releases/motion-v1/, and the serial logs kept in each lab's reference-run/.
Outputs: ../ch*/figures/*.png and *.gif, next to the lab that uses them.

Two families of images, never to be confused:
- "Diagram": an explanatory drawing (gestures, windowing, processing chain);
- "Measured": a plot of data actually recorded on the board.
The title of every image names its family.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib import animation, patches  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LABS = ROOT.parent
sys.path.insert(0, str(ROOT / "src"))
from aiot_motion import dataset, features as F, recording  # noqa: E402

DATA = ROOT / "datasets/motion-nano-v1"
OUT = {
    "78": LABS / "ch07-08-acceleration-features/figures",
    "910": LABS / "ch09-10-motion-classifier/figures",
    "11": LABS / "ch11-int8-quantization/figures",
    "12": LABS / "ch12-nano-deployment/figures",
    "13": LABS / "ch13-edge-model-update/figures",
}
COL = {"stationary": "#4c72b0", "periodic": "#dd8452", "impact": "#55a868"}
NAME = {"stationary": "still (stationary)", "periodic": "slide (periodic)", "impact": "tap (impact)"}
ACCENT = "#c2410c"
plt.rcParams.update({"figure.dpi": 110, "font.size": 10, "font.family": "DejaVu Sans",
                     "axes.spines.top": False, "axes.spines.right": False})


def load(session: str, cond: str) -> pd.DataFrame:
    return recording.read_csv(dataset.recording_path(DATA, session, f"{session}_{cond}_t01", True))


def save(fig, lab: str, name: str):
    OUT[lab].mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT[lab] / name, bbox_inches="tight")
    plt.close(fig)
    print("  ", (OUT[lab] / name).relative_to(LABS))


def _box(ax, x, y, w, h, text, fc="#d6e6f2", fs=8.5, weight="normal"):
    ax.add_patch(patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.03", fc=fc, ec="#555"))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, weight=weight)


def _arrow(ax, x0, y0, x1, y1, text="", color="#333"):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="->", color=color, lw=1.4))
    if text:
        ax.text((x0 + x1) / 2, (y0 + y1) / 2 + 0.08, text, ha="center", fontsize=7.5, color=color)


# ------------------------------------------------------------------ Lab 7-8: animated diagrams

def draw_board(ax, x, y, w=1.6, h=0.65):
    board = patches.FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02",
                                   fc="#1f7a8c", ec="#155866", lw=2)
    chip = patches.Rectangle((x - 0.25, y - 0.18), 0.36, 0.36, fc="#1c1f22")
    imu = patches.Rectangle((x + 0.25, y - 0.1), 0.18, 0.18, fc="#1c1f22")
    usb = patches.Rectangle((x - w / 2 - 0.18, y - 0.12), 0.2, 0.24, fc="#a9b2b8", ec="#666")
    for p in (board, chip, imu, usb):
        ax.add_patch(p)
    ax.plot([x - w / 2 - 0.18, x - w / 2 - 1.6], [y, y + 0.05], color="#222", lw=4, solid_capstyle="round")


def gesture_gif(cond: str, name: str):
    fig, ax = plt.subplots(figsize=(4.8, 2.8))
    frames = 48

    def frame(i):
        ax.clear()
        ax.set_xlim(-3, 3)
        ax.set_ylim(-1.4, 1.6)
        ax.axis("off")
        ax.add_patch(patches.Rectangle((-3, -1.4), 6, 0.9, fc="#c9b59a", ec="#a8916f"))
        t = i / frames * 2  # two seconds per loop
        x = 0.0
        if cond == "periodic":
            x = 0.9 * np.sin(2 * np.pi * 1.0 * t)
            ax.annotate("", xy=(2.2, 1.15), xytext=(-2.2, 1.15),
                        arrowprops=dict(arrowstyle="<->", color=ACCENT, lw=2.5))
            ax.text(0, 1.35, "slide along the cable, ~1 round trip per second", ha="center", color=ACCENT)
        jitter = 0.0
        if cond == "impact":
            phase = (t * 1.5) % 1.0
            finger_y = 0.2 + 0.9 * min(1, abs(phase - 0.1) * 4)
            ax.add_patch(patches.FancyBboxPatch((1.85, finger_y - 0.05), 0.3, 0.9, boxstyle="round,pad=0.05",
                                                fc="#f1c27d", ec="#b48a4f"))
            if phase < 0.15:
                jitter = 0.04 * np.sin(phase * 200)
                for r in (0.25, 0.45):
                    ax.add_patch(patches.Arc((2.0, -0.35), r * 2, r, theta1=0, theta2=180, color=ACCENT, lw=2))
            ax.text(-0.6, 1.35, "tap the table ~10 cm away, 1 to 2 times per second", ha="center", color=ACCENT)
        if cond == "stationary":
            ax.text(0, 1.35, "touch nothing: neither the board nor the cable", ha="center", color=ACCENT)
        draw_board(ax, x, -0.25 + jitter)
        ax.text(0, -1.25, "diagram (drawing), not a photo", ha="center", fontsize=7, color="#555")
        return []

    anim = animation.FuncAnimation(fig, frame, frames=frames, interval=1000 * 2 / frames)
    OUT["78"].mkdir(parents=True, exist_ok=True)
    anim.save(OUT["78"] / name, writer=animation.PillowWriter(fps=frames / 2))
    plt.close(fig)
    print("  ", (OUT["78"] / name).relative_to(LABS))


def windowing_gif():
    df = load("s01", "periodic")
    t = df.t_us.to_numpy() * 1e-6
    x = df.ax_g.to_numpy()
    starts = list(range(0, len(df) - F.N + 1, F.HOP))[:8]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7, 4.2), gridspec_kw={"height_ratios": [2, 1]})

    def frame(i):
        a1.clear(); a2.clear()
        s = starts[i]
        a1.plot(t, x, color="#999", lw=0.8)
        a1.plot(t[s:s + F.N], x[s:s + F.N], color=COL["periodic"], lw=1.2)
        a1.axvspan(t[s], t[s + F.N - 1], color=COL["periodic"], alpha=0.12)
        if i > 0:
            p = starts[i - 1]
            a1.axvspan(t[p], t[p + F.N - 1], color="#888", alpha=0.08)
        a1.set_xlim(0, t[starts[-1] + F.N - 1])
        a1.set_ylabel("ax (g)")
        a1.set_title(f"Measured (s01, slide): window {i + 1}, samples {s} to {s + F.N - 1}", fontsize=10)
        ft = F.compute(x[s:s + F.N], F.fs_window(df.t_us.to_numpy()[s:s + F.N]))
        a2.axis("off")
        a2.text(0.0, 0.75, f"N = 256 samples ≈ {t[s + F.N - 1] - t[s]:.2f} s, hop = 128 (50 % overlap)", fontsize=9)
        a2.text(0.0, 0.35, f"rms = {ft.rms_g:.4f} g    crest = {ft.crest_factor:.2f}    "
                           f"dominant = {ft.dominant_hz:.2f} Hz    band power = {ft.band_power_g2:.2e} g²", fontsize=9,
                family="monospace")
        a1.set_xlabel("time (s)")
        return []

    anim = animation.FuncAnimation(fig, frame, frames=len(starts), interval=900)
    anim.save(OUT["78"] / "windowing.gif", writer=animation.PillowWriter(fps=1.1))
    plt.close(fig)
    print("  ", (OUT["78"] / "windowing.gif").relative_to(LABS))


# ------------------------------------------------------------------ Lab 7-8: measured figures

def fig_signals():
    fig, axs = plt.subplots(3, 1, figsize=(8, 6), sharex=True)
    for ax, cond in zip(axs, ("stationary", "periodic", "impact")):
        df = load("s01", cond)
        t = df.t_us * 1e-6
        for a, c in (("ax_g", "#c44e52"), ("ay_g", "#8172b2"), ("az_g", "#64b5cd")):
            ax.plot(t, df[a] - (1.0 if a == "az_g" else 0.0), color=c, lw=0.7, label=a + (" − 1 g" if a == "az_g" else ""))
        ax.set_title(f"Measured: session s01, {NAME[cond]}", fontsize=10, loc="left")
        ax.set_ylabel("g")
        ax.set_xlim(0, 10)
    axs[0].legend(ncol=3, fontsize=8, loc="upper right")
    axs[-1].set_xlabel("time (s), first 10 seconds")
    fig.suptitle("Raw acceleration on the three axes (az shifted by −1 g to remove gravity)", fontsize=11)
    save(fig, "78", "signals-3-conditions.png")


def fig_psd():
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    for cond in ("stationary", "periodic", "impact"):
        df = load("s01", cond)
        s = 1024
        x = df.ax_g.to_numpy()[s:s + F.N]
        fs = F.fs_window(df.t_us.to_numpy()[s:s + F.N])
        f, P = F.psd_one_sided(x - x.mean(), fs)
        ax.semilogy(f[1:], P[1:], color=COL[cond], label=NAME[cond])
        ft = F.compute(x, fs)
        ax.plot(ft.dominant_hz, P[int(round(ft.dominant_hz * F.N / fs))], "o", color=COL[cond])
    ax.axvspan(0.5, 10, color="#e0e0e0", alpha=0.5, label="0.5–10 Hz band")
    ax.set_xlabel("frequency (Hz)")
    ax.set_ylabel("PSD (g²/Hz)")
    ax.set_title("Measured: power spectral density of ax, one 256-sample window per condition (s01); ● = dominant_hz",
                 fontsize=10)
    ax.legend(fontsize=8)
    save(fig, "78", "psd-3-conditions.png")


def fig_spectrogram():
    df = load("s01", "impact")
    fs = df.shape[0] / (df.t_us.iloc[-1] * 1e-6)
    fig, ax = plt.subplots(figsize=(7.5, 3))
    ax.specgram(df.ax_g - df.ax_g.mean(), NFFT=64, Fs=fs, noverlap=48, cmap="viridis")
    ax.set_ylim(0, 40)
    ax.set_xlabel("time (s)")
    ax.set_ylabel("frequency (Hz)")
    ax.set_title("Measured: spectrogram of ax while tapping (s01); every tap is a vertical stripe", fontsize=10)
    save(fig, "78", "spectrogram-impact.png")


# ------------------------------------------------------------------ Lab 9-10

def fig_drift(table: pd.DataFrame):
    v = table[table.valid & (table.condition != "stationary")]
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    sessions = sorted(v.session_id.unique())
    for j, cond in enumerate(("periodic", "impact")):
        data = [np.log10(v[(v.session_id == s) & (v.condition == cond)].rms_g) for s in sessions]
        pos = np.arange(len(sessions)) * 3 + j
        bp = ax.boxplot(data, positions=pos, widths=0.8, patch_artist=True, showfliers=False)
        for b in bp["boxes"]:
            b.set_facecolor(COL[cond])
    ax.set_xticks(np.arange(len(sessions)) * 3 + 0.5, sessions)
    ax.set_ylabel("log10(rms_g)")
    ax.set_title("Measured: energy per session. In s03, tapping (green) reaches the level of sliding (orange)",
                 fontsize=10)
    ax.legend([patches.Patch(color=COL[c]) for c in ("periodic", "impact")], ["slide", "tap"], fontsize=8)
    save(fig, "910", "drift-s03.png")


def fig_split():
    fig, ax = plt.subplots(figsize=(8, 2.6))
    ax.axis("off")
    for i, s in enumerate(["s01", "s02", "s03", "s04", "s05"]):
        test = s == "s05"
        ax.add_patch(patches.FancyBboxPatch((i * 1.6, 0.3), 1.4, 1.0, boxstyle="round,pad=0.03",
                                            fc="#f3d1c8" if test else "#d6e6f2", ec="#555"))
        ax.text(i * 1.6 + 0.7, 0.95, s, ha="center", fontsize=11, weight="bold")
        ax.text(i * 1.6 + 0.7, 0.55, "TEST\n(never seen)" if test else "training", ha="center", fontsize=8)
    ax.text(3.2, 1.6, "cross-validation: one training session is held out at a time (4 folds)",
            ha="center", fontsize=9)
    ax.set_xlim(-0.2, 8); ax.set_ylim(0, 1.9)
    ax.set_title("Diagram: split by session. No window of the test session is seen during training",
                 fontsize=10)
    save(fig, "910", "session-split.png")


def fig_leak():
    fig, ax = plt.subplots(figsize=(8, 2.2))
    ax.axis("off")
    for k in range(6):
        y = 1.2 - (k % 2) * 0.45
        ax.add_patch(patches.Rectangle((k * 1.0, y), 2.0, 0.35, fc="#d6e6f2" if k != 3 else "#f3d1c8", ec="#555"))
        ax.text(k * 1.0 + 1.0, y + 0.12, f"window {k + 1}" + (" (test)" if k == 3 else ""), ha="center", fontsize=8)
    ax.annotate("50 % of the samples of window 4 are also in windows 3 and 5 (training): leakage",
                xy=(3.5, 0.75), xytext=(0.0, 0.15), fontsize=9, arrowprops=dict(arrowstyle="->"))
    ax.set_xlim(-0.2, 7.5); ax.set_ylim(0, 1.7)
    ax.set_title("Diagram: why windows are NOT drawn at random into training and test", fontsize=10)
    save(fig, "910", "window-leakage.png")


def fig_preprocess():
    pre = json.loads((ROOT / "artifacts/motion/preprocessing.json").read_text(encoding="utf-8"))
    mu, sd = pre["standardize"]["mean"], pre["standardize"]["std"]
    names = ["rms_g", "crest_factor", "dominant_hz", "band_power_g2"]
    trans = ["log10(x + 1e-6)", "x", "x", "log10(x + 1e-12)"]
    fig, ax = plt.subplots(figsize=(10, 3.6))
    ax.axis("off"); ax.set_xlim(0, 10); ax.set_ylim(0, 4.3)
    for i in range(4):
        y = 3.3 - i * 0.85
        _box(ax, 0.1, y, 1.7, 0.6, names[i])
        _arrow(ax, 1.85, y + 0.3, 2.45, y + 0.3)
        _box(ax, 2.5, y, 2.0, 0.6, trans[i], fc="#e8f1ec")
        _arrow(ax, 4.55, y + 0.3, 5.15, y + 0.3)
        _box(ax, 5.2, y, 2.6, 0.6, (f"(x + {-mu[i]:.2f}) / {sd[i]:.2f}" if mu[i] < 0 else f"(x − {mu[i]:.2f}) / {sd[i]:.2f}"), fc="#e8f1ec")
        _arrow(ax, 7.85, y + 0.3, 8.45, y + 0.3)
        _box(ax, 8.5, y, 1.3, 0.6, f"input {i + 1}")
    ax.text(3.5, 4.1, "1. compress the large scales", ha="center", fontsize=9, weight="bold")
    ax.text(6.5, 4.1, "2. standardize", ha="center", fontsize=9, weight="bold")
    ax.text(6.5, -0.05, f"mean and standard deviation computed on TRAINING ONLY ({', '.join(pre['fitted_on_sessions'])}), "
            "then applied unchanged to the test session and on the board", ha="center", fontsize=8.5, color=ACCENT)
    ax.set_title("Diagram: preparing the four network inputs (values: artifacts/motion/preprocessing.json)", fontsize=10)
    save(fig, "910", "preprocessing.png")


def fig_artifacts():
    fig, ax = plt.subplots(figsize=(10, 3.4))
    ax.axis("off"); ax.set_xlim(0, 10); ax.set_ylim(0, 3.6)
    _box(ax, 0.1, 1.3, 1.9, 1.0, "train_motion\n(Lab 9-10)", fc="#d6e6f2", weight="bold")
    files = ["model.keras / model_fp32.tflite", "preprocessing.json", "labels.json", "calibration_train.npy",
             "metrics.json, history.json, test_predictions.csv"]
    for i, f in enumerate(files):
        _box(ax, 2.6, 2.9 - i * 0.62, 3.0, 0.48, f, fc="#fff7e6", fs=8)
        _arrow(ax, 2.0, 1.8, 2.55, 3.13 - i * 0.62)
    _box(ax, 6.3, 1.3, 1.6, 1.0, "quantize_motion\n(Lab 11)", fc="#d6e6f2", weight="bold")
    for i in range(4):
        _arrow(ax, 5.62, 3.13 - i * 0.62, 6.28, 1.8)
    outs = ["model_data.h", "model_params.h", "golden.h"]
    for i, f in enumerate(outs):
        _box(ax, 8.4, 2.4 - i * 0.62, 1.5, 0.48, f, fc="#e8f1ec", fs=8)
        _arrow(ax, 7.92, 1.8, 8.38, 2.63 - i * 0.62)
    ax.text(9.15, 3.05, "infer_nano firmware", ha="center", fontsize=8, weight="bold")
    ax.text(4.1, 0.05, "metrics and predictions go into your report, not onto the board", ha="center", fontsize=8,
            color="#555")
    ax.set_title("Diagram: the files produced in Lab 9-10 and what Lab 11 does with them", fontsize=10)
    save(fig, "910", "files-to-lab11.png")


# ------------------------------------------------------------------ Lab 11

def fig_quant():
    man = json.loads((ROOT / "artifacts/motion/release_manifest.json").read_text(encoding="utf-8"))
    s, z = man["int8_input"]["scale"], man["int8_input"]["zero_point"]
    x = np.linspace(-4, 4, 800)
    q = np.clip(np.round(x / s + z), -128, 127)
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    ax.plot(x, q, color="#4c72b0")
    ax.axhline(127, ls=":", color="#c44e52"); ax.axhline(-128, ls=":", color="#c44e52")
    ax.set_xlabel("standardized input x (no unit)")
    ax.set_ylabel("int8 code q")
    ax.set_title(f"Measured (model parameters): q = clamp(round(x / {s:.4f}) + ({z}), −128, 127)", fontsize=10)
    lo, hi = (-128 - z) * s, (127 - z) * s
    ax.text(hi, 100, f" saturation above x = {hi:.2f}", color="#c44e52", fontsize=8, ha="right")
    ax.text(lo, -110, f" and below x = {lo:.2f}", color="#c44e52", fontsize=8)
    save(fig, "11", "input-quantization.png")



def fig_lab11():
    """FP32 against INT8 on s05, and the size experiment (about 90 s), from the current artifacts."""
    from aiot_motion import model_plots as mp, quantize_motion as Q, tflite_tools as tt, train_motion as T
    L = Q.load(ROOT / "artifacts/motion")
    flat8 = (ROOT / "artifacts/motion/model_int8.tflite").read_bytes()
    feats, X, y = Q.test_windows(L["cfg"], L["scaler"])
    _, p32, p8 = Q.compare(L["flat32"], flat8, feats, X, y, L["cfg"]["test_session"])
    mp.plot_fp32_int8(p32, p8, y, OUT["11"])
    train, _, _ = T.split_by_session(T.load_table(ROOT / "results/lab07-08/features.csv"), "s05")
    sweep = Q.size_sweep(train)
    results = ROOT / "results/lab11"
    results.mkdir(parents=True, exist_ok=True)
    sweep.to_csv(results / "size_sweep.csv", index=False, float_format="%.4f")
    mp.plot_size_sweep(sweep, OUT["11"])

# ------------------------------------------------------------------ Lab 12

ARCH_COLORS = {
    "neutral": ("#f0f3f6", "#49586a"),
    "purple": ("#efe5fb", "#8150bc"),
    "blue": ("#e5f2ff", "#2377bf"),
    "orange": ("#fff0df", "#d66c13"),
}


def architecture(lab, filename, nodes, links, *, ylim=(0, 5.6)):
    """Render a horizontal flow with rounded connectors and storage symbols."""
    from matplotlib.path import Path

    fig, ax = plt.subplots(figsize=(13, 3.65 * (ylim[1] - ylim[0]) / 5.6), dpi=220)
    fig.subplots_adjust(left=0, right=1, bottom=0, top=1)
    ax.set(xlim=(0, 20), ylim=ylim, aspect="equal")
    ax.axis("off")
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    pixels_per_unit = ax.transData.transform((1, 0))[0] - ax.transData.transform((0, 0))[0]

    def centered_text(x, y, width, value, size, weight="normal"):
        label = ax.text(x, y, value, ha="center", va="center", fontsize=size,
                        weight=weight, color="#182433", linespacing=1.15)
        available = (width - 0.26) * pixels_per_unit
        measured = label.get_window_extent(renderer=renderer).width
        if measured > available:
            label.set_fontsize(size * available / measured)

    bounds = {}
    for key, x, y, width, color, shape, heading, detail in nodes:
        height = 1.18
        left, bottom = x - width / 2, y - height / 2
        bounds[key] = (left, x + width / 2, bottom, y + height / 2, x, y)
        fill, stroke = ARCH_COLORS[color]
        if shape == "data":
            cap = 0.30
            ax.add_patch(patches.Ellipse((x, bottom + cap / 2), width, cap, fc=fill, ec=stroke, lw=1.5))
            ax.add_patch(patches.Rectangle((left, bottom + cap / 2), width, height - cap,
                                           fc=fill, ec="none"))
            for edge in (left, left + width):
                ax.plot([edge, edge], [bottom + cap / 2, bottom + height - cap / 2],
                        color=stroke, lw=1.5)
            ax.add_patch(patches.Ellipse((x, bottom + height - cap / 2), width, cap,
                                         fc=fill, ec=stroke, lw=1.5))
        else:
            ax.add_patch(patches.FancyBboxPatch(
                (left, bottom), width, height, boxstyle="round,pad=0,rounding_size=0.11",
                fc=fill, ec=stroke, lw=1.5,
            ))
        centered_text(x, y + 0.16, width, heading, 10.7, "bold")
        centered_text(x, y - 0.23, width, detail, 9.2)

    def anchor(key, side):
        left, right, bottom, top, x, y = bounds[key]
        return {"l": (left, y), "r": (right, y), "t": (x, top), "b": (x, bottom)}[side]

    for source, start, target, end, color, bends, label in links:
        points = np.array([anchor(source, start), *bends, anchor(target, end)])
        vertices, codes = [points[0]], [Path.MOVETO]
        for previous, corner, following in zip(points, points[1:], points[2:]):
            incoming, outgoing = previous - corner, following - corner
            a, b = np.linalg.norm(incoming), np.linalg.norm(outgoing)
            radius = min(0.30, a / 2, b / 2)
            vertices.extend([corner + incoming * (radius / a), corner, corner + outgoing * (radius / b)])
            codes.extend([Path.LINETO, Path.CURVE3, Path.CURVE3])
        vertices.append(points[-1])
        codes.append(Path.LINETO)
        ax.add_patch(patches.FancyArrowPatch(
            path=Path(vertices, codes), arrowstyle="-|>", mutation_scale=13,
            lw=1.55, color=ARCH_COLORS[color][1], zorder=1.5,
        ))
        if label:
            x, y, caption = label
            ax.text(x, y, caption, ha="center", va="center", fontsize=9.3, color="#182433")

    path = OUT[lab] / filename
    fig.savefig(path, facecolor="white", bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)
    print("  ", path.relative_to(LABS))


def fig_architecture78():
    architecture("78", "architecture.png", [
        ("board", 1.55, 3.85, 2.75, "neutral", "box", "Nano 33 BLE Sense", "imu_capture firmware"),
        ("capture", 5.15, 3.85, 2.65, "purple", "box", "Guided capture", "Three gestures per session"),
        ("quality", 8.6, 3.85, 2.65, "purple", "box", "Check recordings", "Timing, gaps and quality"),
        ("raw", 12.0, 3.85, 2.65, "orange", "data", "Accepted trials", "CSV files and manifest"),
        ("published", 12.0, 1.55, 2.65, "blue", "data", "Reference recordings", "15 trials in five sessions"),
        ("windows", 15.55, 2.70, 2.55, "blue", "box", "Extract features", "256 samples, hop 128\nFour features from ax_g"),
        ("table", 18.55, 2.70, 2.4, "blue", "data", "Feature table", "features.csv\nquality_report.md"),
    ], [
        ("board", "r", "capture", "l", "neutral", [], (3.40, 4.13, "USB")),
        ("capture", "r", "quality", "l", "purple", [], None),
        ("quality", "r", "raw", "l", "orange", [], None),
        ("raw", "r", "windows", "l", "orange", [(13.76, 3.85), (13.76, 2.70)], None),
        ("published", "r", "windows", "l", "blue", [(13.76, 1.55), (13.76, 2.70)], None),
        ("windows", "r", "table", "l", "blue", [], None),
    ])


def fig_architecture910():
    architecture("910", "architecture.png", [
        ("features", 2.0, 3.25, 3.25, "neutral", "data", "Feature table", "Valid windows by session"),
        ("split", 6.0, 3.25, 3.0, "blue", "box", "Split by session", "Reserve s05"),
        ("folds", 10.1, 3.25, 3.35, "blue", "box", "Compare training folds", "Fit preprocessing per fold\nCompare classical and dense models"),
        ("freeze", 14.15, 3.25, 3.25, "blue", "box", "Freeze the candidate", "Validation macro-F1, agreement\nand serialized size"),
        ("out", 18.1, 3.25, 3.0, "neutral", "data", "Lab 11 inputs", "Model pair and preprocessing\nTraining-only calibration"),
        ("reserved", 6.0, 1.15, 3.0, "neutral", "data", "Reserved session", "Opened after selection"),
    ], [
        ("features", "r", "split", "l", "blue", [], None),
        ("split", "r", "folds", "l", "blue", [], None),
        ("folds", "r", "freeze", "l", "blue", [], None),
        ("freeze", "r", "out", "l", "blue", [], None),
        ("split", "b", "reserved", "t", "neutral", [], None),
    ])


def fig_architecture11():
    architecture("11", "architecture.png", [
        ("frozen", 2.0, 3.45, 3.4, "neutral", "data", "Frozen model pair", "FP32 and INT8 bytes\nPreprocessing and digests"),
        ("inspect", 6.0, 3.45, 3.1, "blue", "box", "Check target format", "INT8 tensors and Nano operators"),
        ("test", 10.0, 3.45, 3.35, "blue", "box", "Evaluate both models", "Reserved session only"),
        ("raw", 10.0, 1.25, 3.35, "neutral", "data", "Raw reserved windows", "Six real windows and two synthetic checks"),
        ("headers", 14.15, 3.45, 3.4, "blue", "box", "Generate headers", "Model, preprocessing and golden vectors"),
        ("parity", 18.2, 3.45, 3.0, "blue", "box", "Verify C++ parity", "Replay the same features"),
    ], [
        ("frozen", "r", "inspect", "l", "blue", [], None),
        ("inspect", "r", "test", "l", "blue", [], None),
        ("test", "r", "headers", "l", "blue", [], None),
        ("raw", "r", "headers", "b", "blue", [(14.15, 1.25)], None),
        ("headers", "r", "parity", "l", "blue", [], None),
    ])


def fig_pipeline():
    architecture("12", "embedded-chain.png", [
        ("imu", 1.45, 3.9, 2.65, "neutral", "box", "Live accelerometer", "ax_g and timestamps"),
        ("buffer", 4.70, 3.9, 2.8, "blue", "box", "Check live window", "256 samples, hop 128"),
        ("gold", 4.70, 1.55, 2.8, "orange", "data", "Replay input", "Eight windows in golden.h"),
        ("features", 8.35, 2.73, 2.8, "purple", "box", "Compute features", "features.h with kissfft"),
        ("prep", 11.55, 2.73, 2.7, "purple", "box", "Prepare INT8 input", "Log transform, scale\nand quantize"),
        ("invoke", 14.85, 2.73, 2.9, "purple", "box", "Run TFLite Micro", "4–8–3 model\n4,096-byte tensor arena"),
        ("serial", 18.45, 2.73, 2.8, "blue", "box", "USB serial and logs", "Class, scores and timings\nReplay verdict and digest"),
    ], [
        ("imu", "r", "buffer", "l", "blue", [], None),
        ("buffer", "r", "features", "l", "blue", [(6.53, 3.9), (6.53, 2.73)], None),
        ("gold", "r", "features", "l", "orange", [(6.53, 1.55), (6.53, 2.73)], None),
        ("features", "r", "prep", "l", "purple", [], None),
        ("prep", "r", "invoke", "l", "purple", [], None),
        ("invoke", "r", "serial", "l", "blue", [], None),
    ])


def fig_architecture13():
    architecture("13", "architecture.png", [
        ("build", 1.6, 3.65, 2.85, "neutral", "data", "Versioned release", "Model, firmware\nand SHA-256 manifest"),
        ("validate", 5.5, 3.65, 3.15, "purple", "box", "Validate before upload", "Digests, schema and target"),
        ("stop", 5.5, 1.35, 3.15, "orange", "box", "Refuse the upload", "Report the validation error"),
        ("flash", 9.45, 3.65, 2.75, "blue", "box", "Approve and upload", "Write firmware over USB"),
        ("verify", 13.15, 3.65, 2.95, "purple", "box", "Verify on the board", "Version, digest and replay"),
        ("confirm", 17.85, 4.35, 3.75, "blue", "data", "Confirm the version", "Record it in device_state.json"),
        ("rollback", 17.85, 1.75, 3.75, "orange", "box", "Roll back the firmware", "Operator flashes the last good release"),
    ], [
        ("build", "r", "validate", "l", "neutral", [], None),
        ("validate", "r", "flash", "l", "blue", [], (7.55, 3.97, "valid")),
        ("validate", "b", "stop", "t", "orange", [], (6.0, 2.50, "refused")),
        ("flash", "r", "verify", "l", "blue", [], None),
        ("verify", "r", "confirm", "l", "blue", [(15.3, 3.65), (15.3, 4.35)], (15.38, 4.83, "all match")),
        ("verify", "r", "rollback", "l", "orange", [(15.3, 3.65), (15.3, 1.75)], (15.08, 1.39, "mismatch")),
    ])


def fig_live(table: pd.DataFrame):
    """Scores and RMS of every live window, from the reference logs of the Lab 12 run."""
    from aiot_motion import board as B
    fig, axs = plt.subplots(2, 3, figsize=(10.5, 4.8), sharex=True, sharey="row",
                            gridspec_kw={"height_ratios": [3, 2]})
    for j, cond in enumerate(("stationary", "periodic", "impact")):
        df, _ = B.read_log(LABS / f"ch12-nano-deployment/reference-run/live-{cond}-2026-12-03.txt")
        t = np.arange(1, len(df) + 1) * 128 / df.fs.mean()
        for c in ("stationary", "periodic", "impact"):
            axs[0, j].plot(t, df[f"p_{c}"], "o-", ms=3, color=COL[c], label=c)
        axs[0, j].axhline(0.6, color="#888", ls="--", lw=0.8)
        wrong = df.label != cond
        axs[0, j].plot(t[wrong], df.loc[wrong, f"p_{cond}"], "x", color="red", ms=9, mew=2)
        axs[0, j].set_title(f"{NAME[cond]}: {int((~wrong).sum())}/{len(df)} correct, "
                            f"{int(df.uncertain.sum())} uncertain", fontsize=9)
        rng = table.loc[table.condition == cond, "rms_g"]
        axs[1, j].axhspan(rng.min(), rng.max(), color=COL[cond], alpha=0.18, lw=0)
        axs[1, j].plot(t, df.rms, "o-", ms=3, color="#333")
        axs[1, j].set_yscale("log")
        axs[1, j].set_xlabel("time since L (s)")
    axs[0, 0].set_ylabel("score")
    axs[0, 0].text(9, 0.63, "0.6: uncertain below", fontsize=7, color="#666")
    axs[0, 0].legend(fontsize=7, loc="center right")
    axs[1, 0].set_ylabel("rms (g)")
    fig.suptitle("Measured on the Nano, 3 December 2026: scores of every live window (top) and its RMS "
                 "against the training range of the gesture (bottom, shaded)", fontsize=9.5)
    save(fig, "12", "live-scores.png")


# ------------------------------------------------------------------ Lab 13

def fig_release():
    architecture("13", "release-contents.png", [
        ("release", 2.3, 2.8, 3.9, "neutral", "box", "releases/motion-v1/", "One versioned bundle"),
        ("firmware", 9.0, 4.82, 6.1, "orange", "box", "firmware/", "Upload .ino.bin, plus .hex, .elf, .map and bootloader outputs\nmodel_data.h, model_params.h, golden.h"),
        ("models", 9.0, 3.47, 6.1, "blue", "box", "Model files", "model_int8.tflite, model_fp32.tflite"),
        ("contract", 9.0, 2.12, 6.1, "purple", "box", "Inference contract", "preprocessing.json, labels.json\ngolden_vectors.npz"),
        ("evaluation", 9.0, 0.77, 6.1, "blue", "box", "Training and evaluation", "training_config.json, metrics.json, comparison.json"),
        ("manifest", 17.0, 2.8, 5.35, "neutral", "box", "release_manifest.json", "Version, target, runtime and model digest\nOne SHA-256 per packaged file"),
    ], [
        ("release", "r", "firmware", "l", "orange", [(5.0, 2.8), (5.0, 4.82)], None),
        ("release", "r", "models", "l", "blue", [(5.0, 2.8), (5.0, 3.47)], None),
        ("release", "r", "contract", "l", "purple", [(5.0, 2.8), (5.0, 2.12)], None),
        ("release", "r", "evaluation", "l", "blue", [(5.0, 2.8), (5.0, 0.77)], None),
        ("firmware", "r", "manifest", "l", "orange", [(13.2, 4.82), (13.2, 2.8)], None),
        ("models", "r", "manifest", "l", "blue", [(13.2, 3.47), (13.2, 2.8)], None),
        ("contract", "r", "manifest", "l", "purple", [(13.2, 2.12), (13.2, 2.8)], None),
        ("evaluation", "r", "manifest", "l", "blue", [(13.2, 0.77), (13.2, 2.8)], None),
    ])


def fig_v1_v2():
    """Workstation metrics and board measurements (flash logs of the reference cycle) of both releases."""
    from aiot_motion import board as B
    R = LABS / "ch13-edge-model-update/reference-run"
    def on_board(version):
        lines = next(R.glob(f"flash-{version}-*.log")).read_text(encoding="utf-8").splitlines()
        table, _ = B.parse_replay(lines)
        return int(B.parse_header(lines)["arena_used"]), int(table.invoke_us.median())
    rel = {v: json.loads((ROOT / f"releases/{v}/{f}").read_text(encoding="utf-8"))
           for v, f in (("motion-v1", "metrics.json"), ("motion-v2", "metrics.json"))}
    cfg = {v: json.loads((ROOT / f"releases/{v}/training_config.json").read_text(encoding="utf-8")) for v in rel}
    size = {v: (ROOT / f"releases/{v}/model_int8.tflite").stat().st_size for v in rel}
    board = {v: on_board(v) for v in rel}
    v1, v2 = "motion-v1", "motion-v2"
    hidden = {v: re.search(r"Dense (\d+)", cfg[v]["architecture"]).group(1) for v in rel}
    names = [f"{v[-2:]}\n4-{hidden[v]}-3" for v in (v1, v2)]
    data = [("cross-validation\nmacro-F1", rel[v1]["cv_train"]["dense"]["macro_f1_mean"], rel[v2]["cv_train"]["dense"]["macro_f1_mean"], "{:.3f}"),
            ("test macro-F1\n(s05)", rel[v1]["test"]["dense"]["macro_f1"], rel[v2]["test"]["dense"]["macro_f1"], "{:.3f}"),
            ("INT8 model\n(bytes)", size[v1], size[v2], "{:.0f}"),
            ("arena used on\nthe board (bytes)", board[v1][0], board[v2][0], "{:.0f}"),
            ("inference on the\nboard (µs, median)", board[v1][1], board[v2][1], "{:.0f}")]
    fig, axs = plt.subplots(1, 5, figsize=(12.5, 3.3))
    for ax, (t_, a, b, fmt) in zip(axs, data):
        ax.bar(names, [a, b], color=["#4c72b0", "#dd8452"])
        for i, v in enumerate((a, b)):
            ax.text(i, v, fmt.format(v), ha="center", va="bottom", fontsize=8)
        ax.set_title(t_, fontsize=8.5)
        ax.set_ylim(0, max(a, b) * 1.2)
    fig.suptitle("Measured: motion-v1 against motion-v2. Same test score; +0.010 in cross-validation = one more window right "
                 "in s01 and in s04;\na larger model that runs twice as slow on the board", fontsize=9.5, y=1.12)
    fig.subplots_adjust(wspace=0.45)
    save(fig, "13", "v1-vs-v2.png")


def fig_mlops_timeline():
    steps = [("flash motion-v1", "motion-v1", "motion-v1", "replay OK", "#55a868"),
             ("flash motion-v2", "motion-v2", "motion-v2", "replay OK", "#55a868"),
             ("flash motion-v2-faulty", "motion-v2-faulty", "none\n(the board runs v2-faulty)", "replay FAIL → refused", "#c44e52"),
             ("flash motion-v1 (restore)", "motion-v1", "motion-v1", "replay OK", "#55a868")]
    fig, ax = plt.subplots(figsize=(10.5, 3.4))
    ax.axis("off"); ax.set_xlim(0, 10.5); ax.set_ylim(0, 3.6)
    ax.text(0.05, 2.35, "desired", fontsize=8.5, weight="bold"); ax.text(0.05, 1.55, "confirmed\nby the board", fontsize=8.5, weight="bold")
    for i, (act, want, conf, rep, col) in enumerate(steps):
        x = 1.3 + i * 2.3
        _box(ax, x, 2.9, 2.0, 0.5, act, fc="#d6e6f2", fs=8)
        _box(ax, x, 2.2, 2.0, 0.45, want, fc="#fff7e6", fs=8)
        _box(ax, x, 1.4, 2.0, 0.55, conf, fc="#e8f1ec" if col == "#55a868" else "#f3d1c8", fs=8)
        ax.text(x + 1.0, 1.05, rep, ha="center", fontsize=8, color=col, weight="bold")
        if i:
            _arrow(ax, x - 0.28, 3.15, x - 0.02, 3.15)
    ax.text(5.25, 0.35, "the faulty release had passed validate (files, SHA-256, labels): only the replay on the board stopped it",
            ha="center", fontsize=8.5, color="#c44e52")
    ax.set_title("Diagram of the real sequence (reference-run/mlops-cycle-2026-12-03.txt): desired state against confirmed state",
                 fontsize=10)
    save(fig, "13", "mlops-sequence.png")


# ------------------------------------------------------------------ the chain shared by Labs 7-8 to 13

def fig_motion_chain(key):
    colors = dict.fromkeys(("78", "910", "11", "12", "13"), "neutral")
    colors.update({"11": "orange", "12": "blue", "13": "blue"})
    colors[key] = "purple"
    architecture(key, "chain.png", [
        ("features", 2.0, 2.8, 3.35, colors["78"], "box", "Capture and extract", "Raw CSV recordings\n→ features.csv"),
        ("train", 6.0, 2.8, 3.35, colors["910"], "box", "Train the classifier", "Features → FP32 model"),
        ("int8", 10.0, 2.8, 3.35, colors["11"], "box", "Quantize to INT8", "Firmware headers\nand golden vectors"),
        ("nano", 14.0, 2.8, 3.35, colors["12"], "box", "Deploy on the Nano", "Replay and live inference"),
        ("release", 18.0, 2.8, 3.35, colors["13"], "box", "Manage releases", "Validate, update and roll back"),
    ], [
        ("features", "r", "train", "l", colors["78"], [], None),
        ("train", "r", "int8", "l", colors["910"], [], None),
        ("int8", "r", "nano", "l", colors["11"], [], None),
        ("nano", "r", "release", "l", colors["12"], [], None),
    ], ylim=(1.86, 3.74))


def fig_chains():
    for key in OUT:
        fig_motion_chain(key)


def fig_chain78():
    fig_motion_chain("78")


def fig_chain910():
    fig_motion_chain("910")


# ------------------------------------------------------------------ Lab 7-8: step-by-step figures (aiot_motion.plots)

def fig_lab78_steps():
    from aiot_motion import plots
    out = OUT["78"]
    rec = lambda name: plots.resolve_recording(name, DATA)  # noqa: E731
    for src, dst in ((plots.plot_intervals(rec("s01_stationary_t01"), out), "intervals-s01-stationary.png"),
                     (plots.plot_window(rec("s01_periodic_t01"), 512, out), "window-steps-periodic.png"),
                     (plots.plot_window(rec("s01_impact_t01"), 1024, out), "window-steps-impact.png"),
                     (plots.plot_signal(rec("s01_impact_t01"), out), "signal-features-impact.png")):
        src.replace(out / dst)
    for src, dst in zip(plots.plot_features(ROOT / "results/lab07-08/features.csv", out),
                        ("features-boxes.png", "features-scatter.png")):
        src.replace(out / dst)


# ------------------------------------------------------------------ Lab 9-10: model figures (aiot_motion.model_plots)

def fig_lab910_model():
    from aiot_motion import model_plots as mp
    art, out = ROOT / "artifacts/motion", OUT["910"]
    metrics = json.loads((art / "metrics.json").read_text(encoding="utf-8"))
    history = json.loads((art / "history.json").read_text(encoding="utf-8"))
    config = json.loads((art / "training_config.json").read_text(encoding="utf-8"))
    m = metrics["test"]["dense"]
    for src, dst in ((mp.plot_network((4, 8, 3), out), "network-4-8-3.png"),
                     (mp.plot_loss(history, out), "loss-curves.png"),
                     (mp.plot_scores(metrics, out), "scores-cv-test.png"),
                     (mp.plot_confusion(m["confusion"], f"Measured: 4-8-3 network, test session {config['test_session']}\n"
                                        f"accuracy {m['accuracy']:.3f}, macro-F1 {m['macro_f1']:.3f}", out),
                      "confusion-test-s05.png")):
        src.replace(out / dst)


def fig_lab910_l2():
    """Cross-validated L2 sweep (about 90 s): figure, plus the table kept in the reference run."""
    from aiot_motion import model_plots as mp, train_motion as T
    train, _, _ = T.split_by_session(T.load_table(ROOT / "results/lab07-08/features.csv"), "s05")
    sweep = T.l2_sweep(train)
    results = ROOT / "results/lab09-10"
    results.mkdir(parents=True, exist_ok=True)
    sweep.to_csv(results / "l2_sweep.csv", index=False, float_format="%.4f")
    mp.plot_l2_sweep(sweep, T.L2, OUT["910"]).replace(OUT["910"] / "l2-sweep.png")


def fig_redesign_study():
    study = ROOT / "artifacts/architecture-study"
    rows = pd.read_csv(study / "architecture_benchmark.csv").set_index("architecture")
    histories = json.loads((study / "validation_curves.json").read_text(encoding="utf-8"))
    fig, ax = plt.subplots(figsize=(7.8, 3.6), dpi=220)
    for name, color in zip(("4-8-3", "4-64-3", "4-32-16-3"), ("#194d77", "#7c8b9b", "#a6353b")):
        ax.plot(histories[name]["s03"]["val_loss"], label=name, color=color, lw=1.5)
    ax.set(xlabel="Epoch", ylabel="Validation cross-entropy", title="Session s03 held out")
    ax.legend(frameon=False)
    fig.tight_layout()
    save(fig, "910", "redesign-validation-curves.png")

    fig, ax = plt.subplots(figsize=(7.8, 3.7), dpi=220)
    rows[["fp32_bytes", "int8_bytes"]].rename(columns={"fp32_bytes": "FP32", "int8_bytes": "INT8"}).plot.bar(
        ax=ax, color=["#b9c5d2", "#2d72a8"], rot=20)
    ax.set(xlabel="Network", ylabel="Serialized model bytes")
    ax.legend(frameon=False)
    fig.tight_layout()
    save(fig, "11", "redesign-model-sizes.png")

    fig, ax = plt.subplots(figsize=(7.8, 2.45), dpi=220)
    rows.loc[["4-8-3", "4-64-3", "4-32-16-3"], ["fp32_bytes", "int8_bytes"]].rename(
        columns={"fp32_bytes": "FP32", "int8_bytes": "INT8"}).plot.bar(
        ax=ax, color=["#b9c5d2", "#2d72a8"], rot=0)
    ax.set(xlabel="Network", ylabel="Model bytes")
    ax.legend(frameon=False)
    fig.tight_layout()
    save(fig, "11", "redesign-model-sizes-print.png")

    fig, axes = plt.subplots(1, 3, figsize=(7.8, 2.3), dpi=220, sharex=True)
    for ax, condition in zip(axes, ("stationary", "periodic", "impact")):
        trace = load("s01", condition)
        visible = trace[trace.t_us <= 6_000_000]
        ax.plot(visible.t_us * 1e-6, visible.ax_g, lw=1.0, color="#286c9e")
        ax.set(title=condition.capitalize(), xlabel="Time (s)")
        ax.ticklabel_format(axis="y", style="plain", useOffset=False)
    axes[0].set_ylabel("x-axis acceleration (g)")
    fig.tight_layout()
    save(fig, "78", "redesign-reference-traces.png")

    architecture("910", "redesign-network-layouts.png", [
        ("input", 2.35, 2.80, 3.8, "neutral", "box", "Inputs", "Four engineered features"),
        ("small", 9.0, 4.30, 4.6, "blue", "box", "4–8–3", "8 hidden units · 67 parameters"),
        ("wide", 9.0, 2.80, 4.6, "blue", "box", "4–64–3", "64 hidden units · 515 parameters"),
        ("deep", 9.0, 1.30, 4.6, "blue", "box", "4–32–16–3", "32 and 16 hidden units · 739 parameters"),
        ("scores", 17.4, 2.80, 4.1, "neutral", "box", "Outputs", "Still, sliding and tapping"),
    ], [
        ("input", "r", "small", "l", "blue", [(5.4, 2.80), (5.4, 4.30)], None),
        ("input", "r", "wide", "l", "blue", [], None),
        ("input", "r", "deep", "l", "blue", [(5.4, 2.80), (5.4, 1.30)], None),
        ("small", "r", "scores", "l", "blue", [(13.4, 4.30), (13.4, 2.80)], None),
        ("wide", "r", "scores", "l", "blue", [], None),
        ("deep", "r", "scores", "l", "blue", [(13.4, 1.30), (13.4, 2.80)], None),
    ])

    from aiot_motion import model_plots as mp
    selected = json.loads((study / "selection.json").read_text(encoding="utf-8"))
    metrics = json.loads((ROOT / selected["artifacts"] / "metrics.json").read_text(encoding="utf-8"))
    mp.plot_confusion(metrics["test"]["int8"]["confusion"], "INT8 predictions on the reserved session s05",
                      OUT["11"]).replace(OUT["11"] / "redesign-int8-confusion.png")


def main():
    table = pd.read_csv(ROOT / "results/lab07-08/features.csv")
    for c in ("stationary", "periodic", "impact"):
        gesture_gif(c, f"gesture-{c}.gif")
    windowing_gif()
    fig_architecture78()
    fig_chains()
    fig_signals(); fig_psd(); fig_spectrogram(); fig_lab78_steps()
    fig_architecture910()
    fig_drift(table); fig_split(); fig_leak(); fig_lab910_model(); fig_lab910_l2(); fig_preprocess(); fig_artifacts()
    fig_architecture11()
    fig_quant(); fig_lab11()
    fig_pipeline(); fig_live(table[table.valid])
    fig_architecture13()
    fig_release(); fig_v1_v2(); fig_mlops_timeline()


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--only":
        for name in sys.argv[2:]:
            globals()[name]()
    else:
        main()
