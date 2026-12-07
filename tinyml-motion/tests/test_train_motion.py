"""Lab 9-10: the training steps the notebook calls one by one, and their figures."""

from pathlib import Path

import numpy as np
import pytest

from aiot_motion import build_features, model_plots, train_motion as T

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def table(tmp_path_factory):
    t, _ = build_features.build(ROOT / "datasets/motion-nano-v1")
    path = tmp_path_factory.mktemp("f") / "features.csv"
    t.to_csv(path, index=False)
    return T.load_table(path)


def test_split_keeps_the_test_session_whole(table):
    train, test, sessions = T.split_by_session(table, "s05")
    assert sessions == ["s01", "s02", "s03", "s04"]
    assert set(test.session_id) == {"s05"} and len(test) == 51 and len(train) == 204
    assert table.y.dtype.kind == "i"


def test_split_refuses_a_missing_gesture(table):
    with pytest.raises(SystemExit, match="no window"):
        T.split_by_session(table[~((table.session_id == "s05") & (table.condition == "impact"))], "s05")
    with pytest.raises(SystemExit, match="required"):
        T.split_by_session(table, "s09")


def test_standardization_is_fitted_on_training_only(table):
    train, test, _ = T.split_by_session(table, "s05")
    sc = T.Scaler().fit(T.transform(train))
    Xtr, Xte = sc(T.transform(train)), sc(T.transform(test))
    assert np.allclose(Xtr.mean(axis=0), 0) and np.allclose(Xtr.std(axis=0), 1)
    assert not np.allclose(Xte.mean(axis=0), 0, atol=1e-3)   # the test set is not re-centred


def test_parameter_count_matches_keras():
    assert sum(p["params"] for p in model_plots.layer_params((4, 8, 3))) == 67
    assert T.make_dense().count_params() == 67


def test_validation_does_not_change_the_weights(table):
    train, _, _ = T.split_by_session(table, "s05")
    tr, va = train[train.session_id != "s03"], train[train.session_id == "s03"]
    sc = T.Scaler().fit(T.transform(tr))
    Xtr, Xva = sc(T.transform(tr)), sc(T.transform(va))
    old = T.EPOCHS
    T.EPOCHS = 20
    try:
        m1, h1 = T.train_dense(Xtr, tr.y.to_numpy())
        m2, h2 = T.train_dense(Xtr, tr.y.to_numpy(), (Xva, va.y.to_numpy()))
    finally:
        T.EPOCHS = old
    assert all(np.array_equal(a, b) for a, b in zip(m1.get_weights(), m2.get_weights()))
    assert set(h1) == {"loss"} and set(h2) == {"loss", "val_loss"} and len(h2["val_loss"]) == 20
    assert h1["loss"] == h2["loss"]


def test_model_figures(tmp_path):
    cm = [[15, 0, 2], [0, 17, 0], [0, 0, 17]]
    folds = [{"validation_session": s, "accuracy": 0.9, "macro_f1": 0.9} for s in ("s01", "s02")]
    metrics = {"cv_train": {k: {"folds": folds, "macro_f1_mean": 0.9} for k in model_plots.MODELS},
               "test": {k: {"macro_f1": 0.9, "accuracy": 0.9, "confusion": cm} for k in model_plots.MODELS}}
    curve = list(np.linspace(1, 0.1, 30))
    history = {"cv_folds": {"s01": {"loss": curve, "val_loss": curve}}, "final": {"loss": curve}}
    outs = [model_plots.plot_network((4, 8, 3), tmp_path), model_plots.plot_loss(history, tmp_path),
            model_plots.plot_scores(metrics, tmp_path), model_plots.plot_confusion(cm, "t", tmp_path)]
    assert [o.name for o in outs] == ["network.png", "loss.png", "scores.png", "confusion.png"]
    assert all(o.stat().st_size > 10_000 for o in outs)


def test_exported_names_do_not_depend_on_earlier_models():
    """Layer names are stored in the .tflite file: they must not be dense_1, dense_2..."""
    for _ in range(3):
        m = T.make_dense()
    assert m.name == "sequential" and [layer.name for layer in m.layers] == ["dense", "scores"]


def _cv(train_f1, val_f1):
    return {"folds": [{"validation_session": "s01", "train_macro_f1": train_f1, "macro_f1": val_f1}]}


def test_fit_check_verdicts():
    falling, rising = {"s01": {"val_loss": [1.0, 0.5, 0.3]}}, {"s01": {"val_loss": [1.0, 0.3, 0.9]}}
    assert T.fit_check(_cv(0.99, 0.97), falling)["folds"][0]["verdict"] == "ok"
    assert T.fit_check(_cv(0.70, 0.65), falling)["underfitting"]
    assert T.fit_check(_cv(1.00, 0.95), rising)["overfitting"]
    assert T.fit_check(_cv(1.00, 0.60), falling)["folds"][0]["verdict"].startswith("session shift")


def test_l2_sweep_figure(tmp_path):
    import pandas as pd
    sweep = pd.DataFrame({"l2": [0, 0.03, 1.0], "train_macro_f1": [1, 0.98, 0.33],
                          "val_macro_f1": [0.86, 0.87, 0.17], "val_loss": [1.2, 0.27, 1.1]})
    assert model_plots.plot_l2_sweep(sweep, 0.03, tmp_path).stat().st_size > 10_000
