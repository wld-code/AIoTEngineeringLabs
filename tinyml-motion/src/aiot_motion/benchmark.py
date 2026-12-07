"""Measure dense architectures with held-out training sessions, then freeze one model."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform

import numpy as np
import pandas as pd

from . import quantize_motion as Q, train_motion as T

ARCHITECTURES = ((8,), (16,), (32,), (64,), (32, 16), (64, 32), (128, 64))
MAX_F1_LOSS = 0.02
MIN_AGREEMENT = 0.98


def architecture_name(hidden):
    return "-".join(map(str, (4, *hidden, 3)))


def evaluate_fold(train, validation, hidden, epochs):
    scaler = T.Scaler().fit(T.transform(train))
    X = scaler(T.transform(train)).astype(np.float32)
    Xv = scaler(T.transform(validation)).astype(np.float32)
    model, history = T.train_dense(X, train.y.to_numpy(), (Xv, validation.y.to_numpy()),
                                  hidden=hidden, epochs=epochs)
    fp32 = Q._fp32(model)
    int8, _ = Q.convert(model, X)
    comparison, p32, p8 = Q.compare(fp32, int8, validation, Xv, validation.y.to_numpy(),
                                   validation.session_id.iloc[0])
    return {
        "fp32_macro_f1": T.metrics(validation.y, p32)["macro_f1"],
        "int8_macro_f1": T.metrics(validation.y, p8)["macro_f1"],
        "agreement": comparison["agreement_fp32_int8"],
        "max_score_delta": comparison["max_abs_score_diff"],
    }, history


def select_candidate(table):
    qualified = table[table.agreement >= MIN_AGREEMENT]
    if qualified.empty:
        raise ValueError(f"No candidate reaches {MIN_AGREEMENT:.0%} validation agreement.")
    best = qualified.int8_macro_f1.max()
    eligible = qualified[qualified.int8_macro_f1 >= best - MAX_F1_LOSS]
    return eligible.sort_values(["int8_bytes", "int8_macro_f1", "architecture"],
                                ascending=[True, False, True]).iloc[0]


def save_json(path, content):
    path.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8", newline="\n")


def freeze(path, row, train, features, test_session, epochs, model, scaler, X, fp32):
    import tensorflow as tf

    path.mkdir(parents=True, exist_ok=True)
    model.save(path / "model.keras")
    (path / "model_fp32.tflite").write_bytes(fp32)
    np.save(path / "calibration_train.npy", X)
    sessions = sorted(train.session_id.unique())
    save_json(path / "labels.json", T.LABELS)
    save_json(path / "preprocessing.json", T.preprocessing_config(scaler, sessions))
    save_json(path / "training_config.json", {
        "architecture": row["architecture"], "params": int(model.count_params()),
        "seed": T.SEED, "epochs": epochs, "l2": T.L2,
        "features_file": features.as_posix(), "features_sha256": hashlib.sha256(features.read_bytes()).hexdigest(),
        "train_sessions": sessions, "test_session": test_session,
        "versions": {"python": platform.python_version(), "tensorflow": tf.__version__, "numpy": np.__version__},
        "selection_rule": {"max_macro_f1_loss": MAX_F1_LOSS, "min_agreement": MIN_AGREEMENT},
    })
    save_json(path / "metrics.json", {"validation": row})


def run(features, test_session, out, *, epochs=T.EPOCHS, architectures=ARCHITECTURES):
    """Run the same leave-one-session-out split for every model, excluding the final session."""
    import tensorflow as tf

    table = T.load_table(features)
    train, _, sessions = T.split_by_session(table, test_session)
    for held in sessions:
        if set(train.loc[train.session_id != held, "condition"]) != set(T.LABELS):
            raise ValueError(f"Training fold without {held} must contain all three classes.")
    out.mkdir(parents=True, exist_ok=True)
    baseline = {kind: T.cross_validate(train, kind)[0] for kind in ("dummy", "logistic")}
    save_json(out / "baselines.json", baseline)
    scaler = T.Scaler().fit(T.transform(train))
    X = scaler(T.transform(train)).astype(np.float32)

    rows, folds, histories = [], [], {}
    for hidden in architectures:
        name = architecture_name(hidden)
        histories[name] = {}
        scores = []
        for held in sessions:
            tf.keras.backend.clear_session()
            tr, va = train[train.session_id != held], train[train.session_id == held]
            result, history = evaluate_fold(tr, va, hidden, epochs)
            scores.append(result)
            folds.append({"architecture": name, "session": held, **result})
            histories[name][held] = history
        tf.keras.backend.clear_session()
        model, _ = T.train_dense(X, train.y.to_numpy(), hidden=hidden, epochs=epochs)
        fp32 = Q._fp32(model)
        int8, _ = Q.convert(model, X)
        stats = pd.DataFrame(scores)
        row = {
            "architecture": name, "params": model.count_params(),
            "fp32_bytes": len(fp32), "int8_bytes": len(int8),
            "int8_saving_percent": 100 * (1 - len(int8) / len(fp32)),
            **{metric: float(stats[metric].mean()) for metric in ("fp32_macro_f1", "int8_macro_f1", "agreement")},
            "max_score_delta": float(stats.max_score_delta.max()),
        }
        rows.append(row)
        candidate = out / "candidates" / name
        freeze(candidate, row, train, features, test_session, epochs, model, scaler, X, fp32)
        (candidate / "validation_model_int8.tflite").write_bytes(int8)
        print(f"{name}: INT8 validation macro-F1 {row['int8_macro_f1']:.3f}, {len(int8)} bytes", flush=True)

    scores = pd.DataFrame(rows)
    scores.to_csv(out / "architecture_benchmark.csv", index=False)
    pd.DataFrame(folds).to_csv(out / "validation_folds.csv", index=False)
    save_json(out / "validation_curves.json", histories)
    selected = select_candidate(scores)
    candidate = out / "candidates" / selected.architecture
    save_json(out / "selection.json", {
        "architecture": selected.architecture, "artifacts": candidate.as_posix(),
        "features_sha256": hashlib.sha256(features.read_bytes()).hexdigest(),
        "fp32_sha256": hashlib.sha256((candidate / "model_fp32.tflite").read_bytes()).hexdigest(),
        "int8_sha256": hashlib.sha256((candidate / "validation_model_int8.tflite").read_bytes()).hexdigest(),
        "reserved_session": test_session,
        "max_macro_f1_loss": MAX_F1_LOSS, "min_agreement": MIN_AGREEMENT,
    })
    print(f"Frozen deployment candidate: {selected.architecture}. Reserved session: {test_session}.")
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, default=Path("results/lab07-08/features.csv"))
    parser.add_argument("--test-session", default="s05")
    parser.add_argument("--out", type=Path, default=Path("artifacts/architecture-study"))
    parser.add_argument("--architecture", choices=[architecture_name(a) for a in ARCHITECTURES],
                        help="train one predefined candidate for the lifecycle experiment")
    args = parser.parse_args()
    architectures = tuple(a for a in ARCHITECTURES if args.architecture in (None, architecture_name(a)))
    run(args.features, args.test_session, args.out, architectures=architectures)


if __name__ == "__main__":
    main()
