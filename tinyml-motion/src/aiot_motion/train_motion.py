"""Lab 9-10: train and evaluate the motion classifier, with no leakage between sessions.

  uv run python -m aiot_motion.train_motion [--features results/lab07-08/features.csv]
                                            [--test-session s05] [--out artifacts/motion]

Procedure (docs/DATA_CONTRACT.md):
1. Split BY SESSION: the test session is set aside before any other step;
   all other sessions form the training set.
2. Preprocessing fitted on the training set only: log10 of rms_g and
   band_power_g2 (values spread over several orders of magnitude), then
   standardization (mean and standard deviation of the training set).
3. Model choice by leave-one-session-out cross-validation on the training
   sessions. The test session plays no part in it.
4. Retraining on all training sessions, then ONE evaluation on the test session.
5. Export of the contract for Lab 11.

Each step is a function (load_table, split_by_session, transform, Scaler,
cross_validate, train_dense, metrics, export) that notebooks/02_motion_classifier
calls one by one: the notebook and this command run the same code.
"""

from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path

import numpy as np
import pandas as pd

from . import features as F

LABELS = ["stationary", "periodic", "impact"]
SEED = 2027
EPOCHS = 300
# L2 weight penalty, chosen by cross-validation over sessions (Lab 9-10, "underfitting or
# overfitting?"): 0 lets the network become overconfident on unseen sessions, 0.3 and above
# underfit. 0.03 gives the lowest validation loss and the best mean macro-F1.
L2 = 0.03
LOG_EPS = {"rms_g": 1e-6, "band_power_g2": 1e-12}


# ---------- preprocessing (must be reproduced exactly in C++) ----------

def transform(df: pd.DataFrame) -> np.ndarray:
    """The four network inputs, before standardization, in contract order."""
    return np.column_stack([
        np.log10(df["rms_g"].to_numpy() + LOG_EPS["rms_g"]),
        df["crest_factor"].to_numpy(),
        df["dominant_hz"].to_numpy(),
        np.log10(df["band_power_g2"].to_numpy() + LOG_EPS["band_power_g2"]),
    ]).astype(np.float64)


class Scaler:
    def __init__(self, mean=None, std=None):
        self.mean, self.std = mean, std

    def fit(self, X):
        self.mean, self.std = X.mean(axis=0), X.std(axis=0)
        self.std[self.std < 1e-12] = 1.0
        return self

    def __call__(self, X):
        return (X - self.mean) / self.std


# ---------- models ----------

HIDDEN = 8


def make_dense(hidden=None):
    import tensorflow as tf

    widths = (HIDDEN,) if hidden is None else tuple(hidden)
    reg = tf.keras.regularizers.l2(L2) if L2 else None
    layers = [tf.keras.Input(shape=(4,), name="features")]
    for i, width in enumerate(widths):
        name = "dense" if i == 0 else f"dense_{i}"
        layers.append(tf.keras.layers.Dense(width, activation="relu", kernel_regularizer=reg, name=name))
    layers.append(tf.keras.layers.Dense(3, activation="softmax", kernel_regularizer=reg, name="scores"))
    return tf.keras.Sequential(layers, name="sequential")


def cross_entropy(model, X, y) -> float:
    """Mean of −log P(true class): the loss without the L2 penalty."""
    p = model(X, training=False).numpy()[np.arange(len(y)), y]
    return float(-np.log(np.clip(p, 1e-7, 1.0)).mean())


def train_dense(Xtr, ytr, validation=None, *, hidden=None, epochs=None):
    """Trains the 4-HIDDEN-3 network on standardized inputs. Returns (model, history).

    `history` holds, for every epoch, the cross-entropy on the training windows ("loss")
    and, when `validation` = (Xva, yva) is given, on the validation windows ("val_loss").
    Both are measured after the epoch, without the L2 penalty, so they can be compared.
    Validation is only measured: it never changes the weights.
    """
    import tensorflow as tf
    tf.get_logger().setLevel("ERROR")   # harmless "retracing" warnings
    tf.keras.utils.set_random_seed(SEED)
    m = make_dense(hidden)
    m.compile(optimizer=tf.keras.optimizers.Adam(0.01), loss="sparse_categorical_crossentropy")
    hist = {"loss": []} | ({"val_loss": []} if validation is not None else {})

    class Record(tf.keras.callbacks.Callback):
        def on_epoch_end(self, epoch, logs=None):
            hist["loss"].append(cross_entropy(m, Xtr, ytr))
            if validation is not None:
                hist["val_loss"].append(cross_entropy(m, *validation))

    m.fit(Xtr, ytr, epochs=EPOCHS if epochs is None else epochs, batch_size=16, verbose=0, callbacks=[Record()])
    return m, hist


def fit_predict(kind: str, Xtr, ytr, Xev, yev=None):
    """Trains a model on standardized (Xtr, ytr) and returns (probabilities on Xev, model, history).

    `history` is the loss per epoch for the network (with the loss on Xev when `yev` is
    given), None for the two baselines.
    """
    if kind == "dummy":
        from sklearn.dummy import DummyClassifier
        m = DummyClassifier(strategy="most_frequent").fit(Xtr, ytr)
        return m.predict_proba(Xev), m, None
    if kind == "logistic":
        from sklearn.linear_model import LogisticRegression
        m = LogisticRegression(max_iter=2000).fit(Xtr, ytr)
        return m.predict_proba(Xev), m, None
    m, hist = train_dense(Xtr, ytr, None if yev is None else (Xev, yev))
    return m.predict(Xev, verbose=0), m, hist


def metrics(y, proba) -> dict:
    from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support

    pred = proba.argmax(axis=1)
    p, r, f, _ = precision_recall_fscore_support(y, pred, labels=range(3), zero_division=0)
    return {
        "accuracy": float(accuracy_score(y, pred)),
        "macro_f1": float(f1_score(y, pred, labels=range(3), average="macro", zero_division=0)),
        "per_class": {LABELS[i]: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f[i])} for i in range(3)},
        "confusion": confusion_matrix(y, pred, labels=range(3)).tolist(),
        "n": int(len(y)),
    }


def load_table(path) -> pd.DataFrame:
    """The valid windows of features.csv, with the class index in column `y`."""
    table = pd.read_csv(path)
    table = table[table.valid].copy()
    table["y"] = table.condition.map({c: i for i, c in enumerate(LABELS)})
    if table.y.isna().any():
        raise SystemExit(f"unknown condition in {path}")
    table["y"] = table.y.astype(int)
    return table


def split_by_session(table: pd.DataFrame, test_session: str):
    """Step 1: the test session is set aside whole. Returns (train, test, train_sessions)."""
    test = table[table.session_id == test_session]
    train = table[table.session_id != test_session]
    if test.empty or train.session_id.nunique() < 2:
        raise SystemExit("one test session and at least 2 training sessions are required")
    for part, d in (("train", train), ("test", test)):
        missing = set(LABELS) - set(d.condition)
        if missing:
            raise SystemExit(f"{part}: no window for {missing}")
    assert not set(train.session_id) & set(test.session_id), "leakage: shared session"
    return train, test, sorted(train.session_id.unique())


def cross_validate(train: pd.DataFrame, kind: str) -> tuple[dict, dict]:
    """Step 3: leave one training session out. Returns (scores, loss histories per fold)."""
    folds, histories = [], {}
    for held in sorted(train.session_id.unique()):
        tr, va = train[train.session_id != held], train[train.session_id == held]
        sc = Scaler().fit(transform(tr))            # standardization fitted on the training fold
        Xtr, Xva = sc(transform(tr)), sc(transform(va))
        proba, model, hist = fit_predict(kind, Xtr, tr.y.to_numpy(), Xva, va.y.to_numpy())
        m = metrics(va.y.to_numpy(), proba)
        mt = metrics(tr.y.to_numpy(), model.predict(Xtr, verbose=0) if kind == "dense" else model.predict_proba(Xtr))
        folds.append({"validation_session": held, **{k: m[k] for k in ("accuracy", "macro_f1")},
                      "train_accuracy": mt["accuracy"], "train_macro_f1": mt["macro_f1"]})
        if hist:
            histories[held] = hist
    return {"folds": folds, "macro_f1_mean": float(np.mean([f["macro_f1"] for f in folds]))}, histories


UNDERFIT_F1 = 0.90      # training macro-F1 below this: the model does not even fit its training data
RISING_LOSS = 2.0       # final validation loss above 2x its minimum: confidence overfitting
SHIFT_GAP = 0.15        # training minus validation macro-F1 above this, without overfitting: session shift


def fit_check(cv_dense: dict, histories: dict) -> dict:
    """Underfitting or overfitting? One verdict per validation fold, from training scores,
    validation scores and the validation loss curve."""
    folds = []
    for f in cv_dense["folds"]:
        vl = np.array(histories[f["validation_session"]]["val_loss"])
        gap = f["train_macro_f1"] - f["macro_f1"]
        if f["train_macro_f1"] < UNDERFIT_F1:
            verdict = "underfitting"
        elif vl[-1] > RISING_LOSS * vl.min():
            verdict = "overfitting (validation loss rises)"
        elif gap > SHIFT_GAP:
            verdict = "session shift (gap without rising loss)"
        else:
            verdict = "ok"
        folds.append({"validation_session": f["validation_session"], "train_macro_f1": f["train_macro_f1"],
                      "val_macro_f1": f["macro_f1"], "gap": float(gap), "val_loss_min": float(vl.min()),
                      "val_loss_min_epoch": int(vl.argmin()) + 1, "val_loss_final": float(vl[-1]), "verdict": verdict})
    return {"l2": L2, "epochs": EPOCHS, "folds": folds,
            "underfitting": any(f["verdict"] == "underfitting" for f in folds),
            "overfitting": any(f["verdict"].startswith("overfitting") for f in folds)}


def l2_sweep(train: pd.DataFrame, values=(0, 0.001, 0.01, 0.03, 0.1, 0.3, 1.0)) -> pd.DataFrame:
    """Cross-validation of the network for several L2 strengths: mean training and
    validation macro-F1, mean final validation loss. Never uses the test session."""
    global L2
    keep, rows = L2, []
    try:
        for L2 in values:
            cv, hist = cross_validate(train, "dense")
            rows.append({"l2": L2, "train_macro_f1": float(np.mean([f["train_macro_f1"] for f in cv["folds"]])),
                         "val_macro_f1": cv["macro_f1_mean"],
                         "val_loss": float(np.mean([h["val_loss"][-1] for h in hist.values()]))})
    finally:
        L2 = keep
    return pd.DataFrame(rows)


def preprocessing_config(scaler: Scaler, train_sessions) -> dict:
    return {
        "contract": "docs/DATA_CONTRACT.md v0.3",
        "window": {"n": F.N, "hop": F.HOP, "axis": "ax_g", "band_hz": list(F.BAND_HZ)},
        "inputs": ["log10(rms_g + 1e-6)", "crest_factor", "dominant_hz", "log10(band_power_g2 + 1e-12)"],
        "log_eps": LOG_EPS,
        "standardize": {"mean": scaler.mean.tolist(), "std": scaler.std.tolist()},
        "fitted_on_sessions": train_sessions,
    }


def export(out: Path, dense, scaler: Scaler, Xtr, train_sessions, test_session, features_file,
           cv: dict, results: dict, test: pd.DataFrame, dense_test_proba, history: dict,
           fit: dict | None = None) -> list[Path]:
    """Step 5: writes the contract handed to Lab 11. Returns the files written."""
    import tensorflow as tf
    from .tflite_tools import quiet
    out.mkdir(parents=True, exist_ok=True)
    dense.save(out / "model.keras")
    conv = tf.lite.TFLiteConverter.from_keras_model(dense)
    with quiet():
        flat32 = conv.convert()
    (out / "model_fp32.tflite").write_bytes(flat32)
    np.save(out / "calibration_train.npy", Xtr.astype(np.float32))

    def dump(name, obj, indent=2):
        (out / name).write_text(json.dumps(obj, indent=indent) + "\n", encoding="utf-8", newline="\n")

    dump("labels.json", LABELS, indent=None)
    dump("preprocessing.json", preprocessing_config(scaler, train_sessions))
    dump("training_config.json", {
        "seed": SEED, "epochs": EPOCHS, "optimizer": "adam lr=0.01", "batch_size": 16,
        "architecture": f"4 -> Dense {HIDDEN} ReLU -> Dense 3 softmax", "params": int(dense.count_params()),
        "l2": L2,
        "train_sessions": train_sessions, "test_session": test_session,
        "features_file": Path(features_file).as_posix(),  # same text on all three operating systems
        "versions": {"python": platform.python_version(), "tensorflow": tf.__version__, "numpy": np.__version__},
    })
    dump("metrics.json", {"cv_train": cv, "fit_check": fit, "test": results})
    dump("history.json", history)
    test_out = test[["recording_id", "session_id", "condition", "start", "end", *F.FEATURES]].copy()
    test_out["pred"] = [LABELS[i] for i in dense_test_proba.argmax(axis=1)]
    for i, lab in enumerate(LABELS):
        test_out[f"p_{lab}"] = dense_test_proba[:, i]
    test_out.to_csv(out / "test_predictions.csv", index=False, float_format="%.6g")
    return [out / n for n in ARTIFACTS]


ARTIFACTS = ["model.keras", "model_fp32.tflite", "preprocessing.json", "labels.json", "calibration_train.npy",
             "metrics.json", "history.json", "test_predictions.csv", "training_config.json"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--features", default="results/lab07-08/features.csv", type=Path)
    ap.add_argument("--test-session", default="s05")
    ap.add_argument("--out", default="artifacts/motion", type=Path)
    ap.add_argument("--hidden", type=int, default=8, help="neurons in the hidden layer (default 8)")
    ap.add_argument("--l2", type=float, default=0.03, help="L2 weight penalty (default 0.03, 0 = none)")
    args = ap.parse_args(argv)
    global HIDDEN, L2
    HIDDEN, L2 = args.hidden, args.l2

    # 1. split by session
    train, test, train_sessions = split_by_session(load_table(args.features), args.test_session)
    print(f"train: sessions {train_sessions}, {len(train)} windows; test: {args.test_session}, {len(test)} windows")

    # 3. cross-validation by session, on the training set only
    cv, history = {}, {}
    for kind in ("dummy", "logistic", "dense"):
        cv[kind], hists = cross_validate(train, kind)
        if hists:
            history["cv_folds"] = hists
        print(f"  CV {kind:8s} : macro-F1 per fold {[round(f['macro_f1'], 3) for f in cv[kind]['folds']]}, "
              f"mean {cv[kind]['macro_f1_mean']:.3f}")

    fit = fit_check(cv["dense"], history["cv_folds"])
    for f in fit["folds"]:
        print(f"  FIT {f['validation_session']}     : train macro-F1 {f['train_macro_f1']:.3f}, validation "
              f"{f['val_macro_f1']:.3f}, validation loss min {f['val_loss_min']:.3f} (epoch "
              f"{f['val_loss_min_epoch']}) -> {f['val_loss_final']:.3f}: {f['verdict']}")

    # 2 and 4. preprocessing fitted on the whole training set, a single evaluation on the test session
    scaler = Scaler().fit(transform(train))
    Xtr, ytr = scaler(transform(train)), train.y.to_numpy()
    Xte, yte = scaler(transform(test)), test.y.to_numpy()
    results = {}
    for kind in ("dummy", "logistic", "dense"):
        proba, model, hist = fit_predict(kind, Xtr, ytr, Xte)
        results[kind] = metrics(yte, proba)
        if kind == "dense":
            dense, dense_test_proba, history["final"] = model, proba, hist
        print(f"  TEST {kind:8s} : accuracy {results[kind]['accuracy']:.3f}, macro-F1 {results[kind]['macro_f1']:.3f}")

    # 5. export
    export(args.out, dense, scaler, Xtr, train_sessions, args.test_session, args.features,
           cv, results, test, dense_test_proba, history, fit)
    print(f"confusion matrix of the network on the test session (rows = true, columns = predicted, order {LABELS}):")
    for lab, row in zip(LABELS, results["dense"]["confusion"]):
        print(f"  {lab:10s} {row}")
    print(f"artifacts: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
