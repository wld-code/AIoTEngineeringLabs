"""Lab 9-10: plot the network, its training and its scores from the exported artifacts.

  uv run python -m aiot_motion.model_plots [--artifacts artifacts/motion] [--out results/lab09-10/figures] [--show]

Reads only what train_motion wrote (metrics.json, history.json, training_config.json):
the figures never retrain anything, so they always describe the exported model.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from .plots import _finish, _plt

LABELS = ["stationary", "periodic", "impact"]
MODELS = {"dummy": "majority class", "logistic": "logistic regression", "dense": "dense network"}
MODEL_COLORS = {"dummy": "#9ca3af", "logistic": "#2563eb", "dense": "#c2410c"}
OUT = Path("results/lab09-10/figures")


def layer_params(sizes) -> list[dict]:
    """Weights and biases of each Dense layer of a network with the given layer sizes."""
    return [{"from": a, "to": b, "weights": a * b, "biases": b, "params": a * b + b}
            for a, b in zip(sizes[:-1], sizes[1:])]


def plot_network(sizes=(4, 8, 3), out_dir: Path | None = OUT, show: bool = False) -> Path | None:
    """The network drawn neuron by neuron, with the parameter count of each layer."""
    plt = _plt(show)
    inputs = ["log10 rms_g", "crest_factor", "dominant_hz", "log10 band_power"]
    fig, ax = plt.subplots(figsize=(9, 4.4))
    ax.axis("off")
    xs = [0, 3.2, 6.4]
    ys = [np.linspace(-(n - 1) / 2, (n - 1) / 2, n) * (3.4 / max(sizes)) * 1.15 for n in sizes]
    for (x0, y0s), (x1, y1s) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
        for a in y0s:
            for b in y1s:
                ax.plot([x0, x1], [a, b], color="#cbd5e1", lw=0.6, zorder=1)
    colors = ["#e0f2fe", "#fde68a", "#fecaca"]
    for k, (x, yk) in enumerate(zip(xs, ys)):
        for i, y in enumerate(yk):
            ax.add_patch(plt.Circle((x, y), 0.17, fc=colors[k], ec="#334155", zorder=2))
            if k == 0:
                ax.text(x - 0.3, y, inputs[::-1][i] if len(yk) == 4 else f"x{i + 1}", ha="right", va="center", fontsize=8)
            if k == len(sizes) - 1 and len(yk) == 3:
                ax.text(x + 0.3, y, f"P({LABELS[::-1][i]})", ha="left", va="center", fontsize=8)
    lp = layer_params(sizes)
    top = max(max(y) for y in ys) + 0.55
    ax.text(xs[0], top, f"input\n{sizes[0]} features", ha="center", fontsize=9, weight="bold")
    ax.text(xs[1], top, f"Dense {sizes[1]}, ReLU\n{lp[0]['from']}×{lp[0]['to']} weights + {lp[0]['biases']} biases"
            f" = {lp[0]['params']}", ha="center", fontsize=9, weight="bold")
    ax.text(xs[2], top, f"Dense {sizes[2]}, softmax\n{lp[1]['from']}×{lp[1]['to']} + {lp[1]['biases']}"
            f" = {lp[1]['params']}", ha="center", fontsize=9, weight="bold")
    total = sum(p["params"] for p in lp)
    ax.set_title(f"Diagram: the {'-'.join(map(str, sizes))} network, {total} parameters in all", fontsize=10)
    ax.set_xlim(-2.2, 8.0)
    ax.set_ylim(min(min(y) for y in ys) - 0.4, top + 0.6)
    ax.set_aspect("equal")
    return _finish(plt, fig, None if out_dir is None else Path(out_dir) / "network.png", show)


def plot_loss(history: dict, out_dir: Path | None = OUT, show: bool = False) -> Path | None:
    """Left: training and validation loss of each cross-validation fold. Right: the final training."""
    plt = _plt(show)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 3.6), sharey=True, gridspec_kw={"wspace": 0.55})
    for i, (held, h) in enumerate(sorted(history["cv_folds"].items())):
        c = plt.cm.tab10(i)
        a1.plot(h["loss"], color=c, lw=1, alpha=0.6)
        a1.plot(h["val_loss"], color=c, lw=1.6, ls="--", label=f"validation on {held}")
    a1.plot([], [], color="#555", lw=1, label="training (solid)")
    a1.set(title="cross-validation: 4 folds", xlabel="epoch", ylabel="cross-entropy", yscale="log")
    a1.legend(fontsize=7.5, loc="center left", bbox_to_anchor=(1.0, 0.5))
    a2.plot(history["final"]["loss"], color="#c2410c", lw=1.4)
    a2.set(title="final training on all training sessions", xlabel="epoch")
    fig.suptitle("Measured: cross-entropy of the dense network after each epoch, without the L2 penalty (lower is better)", fontsize=10)
    return _finish(plt, fig, None if out_dir is None else Path(out_dir) / "loss.png", show)


def plot_l2_sweep(sweep, chosen: float, out_dir: Path | None = OUT, show: bool = False) -> Path | None:
    """Cross-validated training and validation scores against the L2 strength: the
    underfitting / overfitting trade-off. `sweep` is the table of train_motion.l2_sweep."""
    plt = _plt(show)
    x = np.arange(len(sweep))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.4))
    a1.plot(x, sweep.train_macro_f1, "o-", color="#6b7280", label="training sessions")
    a1.plot(x, sweep.val_macro_f1, "o-", color="#c2410c", label="held-out session (CV mean)")
    a1.set(ylabel="macro-F1", ylim=(0, 1.05), title="scores")
    a2.plot(x, sweep.val_loss, "o-", color="#2563eb")
    a2.set(ylabel="validation cross-entropy", title="validation loss at epoch 300 (CV mean)")
    k = list(sweep.l2).index(chosen)
    for ax in (a1, a2):
        ax.set_xticks(x, [f"{v:g}" for v in sweep.l2])
        ax.set_xlabel("L2 penalty")
        ax.axvline(k, color="#16a34a", ls="--", lw=1)
    a1.text(0.02, 0.06, "overfitting:\nconfident errors", transform=a1.transAxes, fontsize=8, color="#555")
    a1.text(0.98, 0.06, "underfitting:\ntraining score falls", transform=a1.transAxes, fontsize=8, color="#555",
            ha="right")
    a1.legend(fontsize=8, loc="center left")
    fig.suptitle(f"Measured: choosing the L2 penalty by cross-validation (chosen: {chosen:g}, dashed)", fontsize=10)
    return _finish(plt, fig, None if out_dir is None else Path(out_dir) / "l2-sweep.png", show)


def plot_size_sweep(sweep, out_dir: Path | None = OUT, show: bool = False) -> Path | None:
    """File size of FP32 and INT8 against the hidden width (table of quantize_motion.size_sweep)."""
    plt = _plt(show)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.4), gridspec_kw={"width_ratios": [1.4, 1]})
    x = np.arange(len(sweep))
    w = 0.38
    a1.bar(x - w / 2, sweep.fp32_bytes, w, color="#2563eb", label="FP32")
    a1.bar(x + w / 2, sweep.int8_bytes, w, color="#c2410c", label="INT8")
    for xi, d in zip(x, sweep.int8_vs_fp32):
        a1.text(xi + w / 2, sweep.int8_bytes.iloc[xi] + 60, f"{d:+.0%}", ha="center", fontsize=8)
    a1.set_xticks(x, [f"4-{h}-3\n{p} params" for h, p in zip(sweep.hidden, sweep.params)], fontsize=8)
    a1.set(ylabel="file size (bytes)", title="size of the .tflite file")
    a1.legend(fontsize=8)
    a2.plot(x, sweep.cv_macro_f1, "o-", color="#16a34a")
    a2.set_xticks(x, [str(h) for h in sweep.hidden])
    a2.set(xlabel="hidden neurons", ylabel="macro-F1", ylim=(0.5, 1.0), title="cross-validation (s01-s04)")
    fig.suptitle("Measured: INT8 saves space only once the weights outweigh the quantization metadata", fontsize=10)
    return _finish(plt, fig, None if out_dir is None else Path(out_dir) / "size-sweep.png", show)


def plot_fp32_int8(p32, p8, y, out_dir: Path | None = OUT, show: bool = False) -> Path | None:
    """Score of the true class, FP32 against INT8, one point per test window."""
    plt = _plt(show)
    k = np.arange(len(y))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.6))
    for c, lab in enumerate(LABELS):
        m = y == c
        a1.scatter(p32[k[m], y[m]], p8[k[m], y[m]], s=18, label=lab)
    a1.plot([0, 1], [0, 1], color="#999", lw=0.8)
    a1.set(xlabel="FP32 score of the true gesture", ylabel="INT8 score", title="one point per test window")
    a1.legend(fontsize=8)
    d = (p8 - p32).ravel() * 256          # in output steps: one INT8 output code is 1/256
    a2.hist(d, bins=np.arange(-3, 3.01, 0.25), color="#c2410c")
    a2.axvline(1, color="#555", ls=":", lw=1)
    a2.axvline(-1, color="#555", ls=":", lw=1)
    a2.set(xlabel="INT8 − FP32 score, in steps of 1/256 (all 3 outputs)", ylabel="count",
           title=f"largest |difference| {np.abs(d).max():.1f} steps ({np.abs(d).max() / 256:.4f})")
    fig.suptitle("Measured: FP32 and INT8 on the same test windows", fontsize=10)
    return _finish(plt, fig, None if out_dir is None else Path(out_dir) / "fp32-vs-int8.png", show)


def plot_confusion(cm, title: str, out_dir: Path | None = OUT, show: bool = False,
                   name: str = "confusion.png") -> Path | None:
    plt = _plt(show)
    cm = np.asarray(cm)
    fig, ax = plt.subplots(figsize=(4.2, 3.6))
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(3), LABELS, rotation=20)
    ax.set_yticks(range(3), LABELS)
    for i in range(3):
        for j in range(3):
            ax.text(j, i, cm[i, j], ha="center", va="center", fontsize=12,
                    color="white" if cm[i, j] > cm.max() / 2 else "black")
    ax.set(xlabel="predicted", ylabel="true")
    ax.set_title(title, fontsize=10)
    return _finish(plt, fig, None if out_dir is None else Path(out_dir) / name, show)


def plot_scores(metrics: dict, out_dir: Path | None = OUT, show: bool = False) -> Path | None:
    """Macro-F1 of the three models on every validation fold, then on the test session."""
    plt = _plt(show)
    cv, test = metrics["cv_train"], metrics["test"]
    folds = [f["validation_session"] for f in cv["dense"]["folds"]]
    groups = folds + ["mean CV", "TEST"]
    fig, ax = plt.subplots(figsize=(9, 3.4))
    w = 0.26
    for k, kind in enumerate(MODELS):
        vals = [f["macro_f1"] for f in cv[kind]["folds"]] + [cv[kind]["macro_f1_mean"], test[kind]["macro_f1"]]
        x = np.arange(len(groups)) + (k - 1) * w
        ax.bar(x, vals, w, color=MODEL_COLORS[kind], label=MODELS[kind])
        for xi, v in zip(x, vals):
            ax.text(xi, v + 0.01, f"{v:.2f}", ha="center", fontsize=7)
    ax.axvline(len(folds) - 0.5, color="#555", lw=0.8, ls=":")
    ax.axvline(len(folds) + 0.5, color="#555", lw=0.8, ls=":")
    ax.set_xticks(range(len(groups)), [f"fold {g}" if g in folds else g for g in groups])
    ax.set(ylim=(0, 1.3), ylabel="macro-F1")
    ax.legend(fontsize=8, ncol=3, loc="upper left")
    ax.set_title("Measured: macro-F1 per validation session, mean, and the single test", fontsize=10)
    return _finish(plt, fig, None if out_dir is None else Path(out_dir) / "scores.png", show)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m aiot_motion.model_plots", description=__doc__.splitlines()[0])
    ap.add_argument("--artifacts", default="artifacts/motion", type=Path)
    ap.add_argument("--out", default=OUT, type=Path)
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args(argv)
    metrics = json.loads((a.artifacts / "metrics.json").read_text(encoding="utf-8"))
    history = json.loads((a.artifacts / "history.json").read_text(encoding="utf-8"))
    config = json.loads((a.artifacts / "training_config.json").read_text(encoding="utf-8"))
    hidden = int(config["architecture"].split("Dense ")[1].split()[0])
    plot_network((4, hidden, 3), a.out, a.show)
    plot_loss(history, a.out, a.show)
    plot_scores(metrics, a.out, a.show)
    m = metrics["test"]["dense"]
    plot_confusion(m["confusion"], f"Measured: network, test session {config['test_session']}\n"
                   f"accuracy {m['accuracy']:.3f}, macro-F1 {m['macro_f1']:.3f}", a.out, a.show)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
