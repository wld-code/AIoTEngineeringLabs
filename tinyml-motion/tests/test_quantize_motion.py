"""Lab 11: the quantization steps the notebook calls one by one."""

import shutil
from pathlib import Path

import numpy as np
import pytest

from aiot_motion import model_plots, quantize_motion as Q, tflite_tools as tt

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "artifacts/motion"
DATA = ROOT / "datasets/motion-nano-v1"
need = pytest.mark.skipif(not (A / "model.keras").exists(), reason="run Lab 9-10 first (train_motion)")


@pytest.fixture(scope="module")
def art(tmp_path_factory):
    d = tmp_path_factory.mktemp("a")
    for f in ("model.keras", "model_fp32.tflite", "preprocessing.json", "training_config.json",
              "calibration_train.npy", "labels.json"):
        shutil.copy(A / f, d / f)
    return d


@need
def test_int8_model_is_integer_only_and_per_tensor(art):
    L = Q.load(art)
    flat8, rep = Q.convert(L["model"], L["calib"])
    assert rep.ops == ["FULLY_CONNECTED", "FULLY_CONNECTED", "SOFTMAX"]
    assert set(rep.tensor_dtypes.values()) <= {"int8", "int32"} and not rep.per_channel_tensors


@need
def test_no_headers_leaves_the_firmware_untouched(art, tmp_path):
    before = {p.name: p.read_bytes() for p in Q.FIRMWARE.glob("*.h")}
    assert Q.main(["--artifacts", str(art), "--data", str(DATA), "--no-headers"]) == 0
    assert {p.name: p.read_bytes() for p in Q.FIRMWARE.glob("*.h")} == before
    assert Q.main(["--artifacts", str(art), "--data", str(DATA), "--firmware", str(tmp_path)]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["golden.h", "model_data.h", "model_params.h"]
    assert {p.name: p.read_bytes() for p in Q.FIRMWARE.glob("*.h")} == before


@need
def test_golden_windows_must_come_from_the_tested_recordings(art):
    L = Q.load(art)
    flat8, _ = Q.convert(L["model"], L["calib"])
    feats, _, _ = Q.test_windows(L["cfg"], L["scaler"])
    gold = Q.golden_windows(DATA, L["cfg"]["test_session"])
    G = Q.golden_vectors(gold, L["scaler"], flat8)
    assert Q.check_same_recordings(gold, G, feats) == 6
    gold[0]["ax"] = gold[0]["ax"] * 1.01        # another recording of the same name
    with pytest.raises(SystemExit, match="not those of the features"):
        Q.check_same_recordings(gold, Q.golden_vectors(gold, L["scaler"], flat8), feats)


def test_quantization_error_is_at_most_half_a_step():
    s, z = 0.0187017, -57
    x = np.linspace((-128 - z) * s, (127 - z) * s, 1001)      # the representable range
    err = np.abs(tt.dequantize(tt.quantize(x, s, z), s, z) - x)
    assert err.max() <= s / 2 + 1e-6
    assert tt.quantize(np.array([-5.0, 5.0]), s, z).tolist() == [-128, 127]   # beyond it: saturation


def test_lab11_figures(tmp_path):
    import pandas as pd
    sweep = pd.DataFrame({"hidden": [4, 8, 64], "params": [35, 67, 515], "cv_macro_f1": [0.87, 0.87, 0.88],
                          "fp32_bytes": [1884, 2012, 3804], "int8_bytes": [2088, 2136, 2752],
                          "int8_vs_fp32": [0.11, 0.06, -0.28]})
    p = np.array([[0.9, 0.05, 0.05], [0.1, 0.8, 0.1]])
    outs = [model_plots.plot_size_sweep(sweep, tmp_path), model_plots.plot_fp32_int8(p, p + 0.002, np.array([0, 1]), tmp_path)]
    assert all(o.stat().st_size > 10_000 for o in outs)


@need
def test_cli_rejects_mismatched_recordings_before_evaluation(art, monkeypatch):
    other_data = ROOT.parent / "ch07-08-acceleration-features/reference-run/guided-2026-12-03"

    def unexpected_evaluation(*args, **kwargs):
        pytest.fail("the CLI evaluated test windows before checking the raw recordings")

    monkeypatch.setattr(Q, "compare", unexpected_evaluation)
    with pytest.raises(SystemExit, match="not those of the features"):
        Q.main(["--artifacts", str(art), "--data", str(other_data), "--no-headers"])
