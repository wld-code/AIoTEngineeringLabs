"""Lab 11: INT8 quantization, FP32/INT8 comparison, golden vectors and firmware headers.

  uv run python -m aiot_motion.quantize_motion [--artifacts artifacts/motion] [--data data]
                                               [--firmware firmware/infer_nano | --no-headers]

Inputs: the Lab 9-10 artifacts (model.keras, calibration_train.npy, preprocessing.json,
labels.json, training_config.json) and the raw recordings (for the golden vectors).

Outputs:
  artifacts/motion/model_int8.tflite, comparison.json, golden_vectors.npz, release_manifest.json
  firmware/infer_nano/{model_data.h, model_params.h, golden.h}   (another folder with --firmware,
                                                                  none with --no-headers)

Golden vectors = RAW windows (ax_g, t_us) of the test session, plus two synthetic
edge cases (constant window, pure sine). For each one: Python features
(float64), standardized inputs, int8 input codes, int8 output codes and the
scores expected from desktop LiteRT. The firmware replays them BEFORE live mode.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from . import dataset, features as F, recording, tflite_tools as tt
from .train_motion import LABELS, Scaler, metrics, transform

ROOT = Path(__file__).resolve().parents[2]
FIRMWARE = ROOT / "firmware/infer_nano"

# Python (float64) / Nano (float32) parity tolerances, declared BEFORE the board measurement.
TOL = {"rel_feature": 1e-4, "dominant_bins": 1, "input_lsb": 1, "output_lsb": 2}


def _cf(v: float) -> str:
    t = f"{float(v):.9g}"
    if not any(c in t for c in ".en"):
        t += ".0"
    return t + "f"


def golden_windows(data_root: Path, test_session: str, per_class: int = 2) -> list[dict]:
    rows = [r for r in dataset.read_manifest(data_root) if r["session_id"] == test_session and r["valid"] == "1"]
    missing = sorted(set(LABELS) - {r["condition"] for r in rows})
    if missing:
        # Without this stop, golden.h would hold only the 2 synthetic vectors (replay "2/2" instead of 8/8).
        raise SystemExit(f"no valid recording of session {test_session} for {', '.join(missing)} "
                         f"in {data_root}: pass the dataset used in Labs 7-8 and 9-10, for example "
                         f"--data datasets/motion-nano-v1")
    out = []
    for condition in LABELS:
        windows = []
        for r in rows:
            if r["condition"] != condition:
                continue
            df = recording.read_csv(dataset.recording_path(data_root, r["session_id"], r["recording_id"], True))
            windows.extend((r["recording_id"], df, s, e) for s, e, ok, _ in F.windows(df) if ok)
        if len(windows) < per_class:
            raise SystemExit(f"session {test_session} needs {per_class} valid {condition} windows for replay")
        for i in range(per_class):
            rid, df, s, e = windows[i * len(windows) // per_class]
            w = df.iloc[s:e]
            out.append({"name": f"{rid}@{s}", "label": condition,
                        "ax": w.ax_g.to_numpy(np.float64), "t_us": (w.t_us - w.t_us.iloc[0]).to_numpy(np.int64)})
    t = (np.arange(F.N) * 8600).astype(np.int64)
    out.append({"name": "synthetic_constant", "label": "stationary", "ax": np.full(F.N, 0.01), "t_us": t})
    fs = (F.N - 1) / (t[-1] * 1e-6)
    out.append({"name": "synthetic_sine_2hz", "label": "periodic",
                "ax": 0.1 * np.sin(2 * np.pi * 2.0 * np.arange(F.N) / fs), "t_us": t})
    return out


def load(A: Path) -> dict:
    """The Lab 9-10 artifacts Lab 11 starts from."""
    import keras
    prep = json.loads((A / "preprocessing.json").read_text(encoding="utf-8"))
    return {
        "model": keras.models.load_model(A / "model.keras"),
        "prep": prep,
        "cfg": json.loads((A / "training_config.json").read_text(encoding="utf-8")),
        "scaler": Scaler(np.array(prep["standardize"]["mean"]), np.array(prep["standardize"]["std"])),
        "calib": np.load(A / "calibration_train.npy"),
        "flat32": (A / "model_fp32.tflite").read_bytes(),
    }


def convert(model, calib) -> tuple[bytes, tt.ModelReport]:
    """Step 1: full INT8, calibrated on the training inputs, then checked against the firmware."""
    flat8 = tt.convert_int8(model, calib)
    rep8 = tt.inspect(flat8)
    tt.check_tflm_compatible(rep8)
    tt.check_int8(rep8)
    return flat8, rep8


def test_windows(cfg: dict, scaler) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """The test windows of Lab 9-10: (table, standardized inputs X, classes y)."""
    path = Path(cfg["features_file"])
    feats = pd.read_csv(path if path.is_absolute() else ROOT / path)
    feats = feats[feats.valid & (feats.session_id == cfg["test_session"])]
    return feats, scaler(transform(feats)).astype(np.float32), feats.condition.map(LABELS.index).to_numpy()


def compare(flat32: bytes, flat8: bytes, feats: pd.DataFrame, X, y, test_session: str):
    """Step 2: FP32 and INT8 on the SAME test windows. Returns (comparison, p32, p8)."""
    qi = tt.inspect(flat8).inputs[0]
    p32 = tt.run(flat32, X)["y"]
    p8 = tt.run(flat8, X)["y"]
    xq = tt.quantize(X, qi.scale, qi.zero_point)
    comp = {
        "n_windows": int(len(X)), "test_session": test_session,
        "size_bytes": {"fp32": len(flat32), "int8": len(flat8)},
        "accuracy": {"fp32": float((p32.argmax(1) == y).mean()), "int8": float((p8.argmax(1) == y).mean())},
        "agreement_fp32_int8": float((p32.argmax(1) == p8.argmax(1)).mean()),
        "max_abs_score_diff": float(np.abs(p32 - p8).max()),
        "disagreements": [
            {"window": f"{r.recording_id}@{r.start}", "fp32": p32[i].round(4).tolist(), "int8": p8[i].round(4).tolist()}
            for i, r in enumerate(feats.itertuples()) if p32[i].argmax() != p8[i].argmax()],
        "input_saturation": int(((xq == 127) | (xq == -128)).sum()),
    }
    return comp, p32, p8


def golden_vectors(gold: list[dict], scaler, flat8: bytes) -> dict:
    """Step 3: for each raw window, the values the board must reproduce."""
    qi = tt.inspect(flat8).inputs[0]
    G = {k: [] for k in ("feat", "x", "xq", "yq", "scores")}
    for g in gold:
        ft = F.compute(g["ax"], F.fs_window(g["t_us"]))
        x = scaler(transform(pd.DataFrame([dict(zip(F.FEATURES, ft.vector()))])))[0].astype(np.float32)
        r = tt.run(flat8, x[None])
        G["feat"].append(ft.vector())
        G["x"].append(x)
        G["xq"].append(tt.quantize(x, qi.scale, qi.zero_point))
        G["yq"].append(r["q"][0])
        G["scores"].append(r["y"][0])
    return {k: np.array(v) for k, v in G.items()}


def check_same_recordings(gold: list[dict], G: dict, feats: pd.DataFrame) -> int:
    """The golden windows must be the windows Lab 9-10 tested: their features, recomputed
    from the raw files of --data, must equal the rows of features.csv. Returns the number checked."""
    rows = {f"{r.recording_id}@{r.start}": r for r in feats.itertuples()}
    n = 0
    for g, f in zip(gold, G["feat"]):
        if g["name"].startswith("synthetic"):
            continue
        r = rows.get(g["name"])
        if r is None or not np.allclose(f, [getattr(r, c) for c in F.FEATURES], rtol=1e-6, atol=1e-9):
            raise SystemExit(f"{g['name']}: the recordings in --data are not those of the features used in "
                             f"Lab 9-10. Pass the same data, for example --data datasets/motion-nano-v1")
        n += 1
    return n


def cpp_features() -> pd.DataFrame:
    """Compiles the firmware feature code (firmware/infer_nano/features.h + kissfft) for the
    workstation and runs it on the golden windows of firmware/infer_nano/golden.h. Needs clang++ or g++ and the Arduino libraries of setup.sh."""
    import shutil
    import subprocess
    import tempfile

    cxx = shutil.which("clang++") or shutil.which("g++")
    tflm = ROOT / ".arduino/user/libraries/Arduino_TensorFlowLite/src"   # official kissfft
    if not cxx:
        raise RuntimeError("no C++ compiler (clang++ or g++)")
    if not tflm.exists():
        raise RuntimeError("Arduino_TensorFlowLite not installed (./scripts/setup.sh)")
    with tempfile.TemporaryDirectory() as d:
        exe = Path(d) / "features_host"
        subprocess.run([cxx, "-std=c++14", "-O2", "-ffp-contract=off", f"-I{tflm}",
                        str(ROOT / "tests/cpp/features_host.cpp"), str(FIRMWARE / "kissfft_float.cpp"),
                        "-o", str(exe)], check=True)
        out = subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout
    rows = [line.split() for line in out.splitlines() if line]
    return pd.DataFrame([[n, *map(float, v)] for n, *v in rows], columns=["window", *F.FEATURES, "fs_hz"])


def verify_cpp_features(artifacts: Path) -> pd.DataFrame:
    """Compare host-compiled features with the Python values from the same package."""
    measured = cpp_features()
    with np.load(artifacts / "golden_vectors.npz") as golden:
        names = golden["names"].tolist()
        reference = golden["feat"]
    if measured.window.tolist() != names:
        raise ValueError("the firmware headers and selected golden vectors have different window names")
    relative = ("rms_g", "crest_factor", "band_power_g2")
    for row, expected in zip(measured.itertuples(), reference, strict=True):
        if expected[0] < F.RMS_EPS_G:
            if row.rms_g >= F.RMS_EPS_G or any((row.crest_factor, row.dominant_hz, row.band_power_g2)):
                raise ValueError(f"{row.window}: C++ constant-window mismatch")
            continue
        if not np.allclose([getattr(row, key) for key in relative], expected[[0, 1, 3]],
                           rtol=TOL["rel_feature"], atol=1e-12):
            raise ValueError(f"{row.window}: C++ feature mismatch")
        if abs(row.dominant_hz - expected[2]) > TOL["dominant_bins"] * (row.fs_hz / F.N) * 1.0001:
            raise ValueError(f"{row.window}: C++ peak frequency mismatch")
    return measured


def write_headers(firmware: Path, flat8: bytes, prep: dict, gold: list[dict], G: dict, model_version: str) -> list[Path]:
    """Step 4: the three headers the Nano firmware compiles (Lab 12)."""
    firmware = Path(firmware)
    firmware.mkdir(parents=True, exist_ok=True)
    (firmware / "model_data.h").write_text(tt.c_array(flat8, "g_model", "artifacts/motion/model_int8.tflite "
                                                                         "(python -m aiot_motion.quantize_motion)"), encoding="utf-8", newline="\n")
    mean, std = prep["standardize"]["mean"], prep["standardize"]["std"]
    (firmware / "model_params.h").write_text("\n".join([
        "// Generated by python -m aiot_motion.quantize_motion: do not edit by hand.",
        "// Preprocessing fitted on sessions " + ", ".join(prep["fitted_on_sessions"]) + " (artifacts/motion/preprocessing.json).",
        "#pragma once",
        f'constexpr char kModelVersion[] = "{model_version}";',
        'constexpr char kFeatureSchema[] = "' + ";".join(prep["inputs"]) + '";',
        "constexpr int kNumClasses = 3;",
        'const char* const kLabels[kNumClasses] = {' + ", ".join(f'"{l}"' for l in LABELS) + "};",
        f"constexpr float kLogEpsRms = {_cf(prep['log_eps']['rms_g'])};",
        f"constexpr float kLogEpsBand = {_cf(prep['log_eps']['band_power_g2'])};",
        "const float kMean[4] = {" + ", ".join(_cf(v) for v in mean) + "};",
        "const float kStd[4] = {" + ", ".join(_cf(v) for v in std) + "};",
        "",
    ]), encoding="utf-8", newline="\n")
    lines = [
        "// Generated by python -m aiot_motion.quantize_motion: do not edit by hand.",
        "// Golden vectors: raw windows of the test session and synthetic cases,",
        "// with the expected values computed in Python (float64) and by desktop LiteRT.",
        "#pragma once",
        f"constexpr int kNumGolden = {len(gold)};",
        f"constexpr float kTolRelFeature = {_cf(TOL['rel_feature'])};",
        f"constexpr int kTolDominantBins = {TOL['dominant_bins']};",
        f"constexpr int kTolInputLsb = {TOL['input_lsb']};",
        f"constexpr int kTolOutputLsb = {TOL['output_lsb']};",
        "const char* const kGoldenName[kNumGolden] = {" + ", ".join(f'"{g["name"]}"' for g in gold) + "};",
        "const int kGoldenLabel[kNumGolden] = {" + ", ".join(str(LABELS.index(g["label"])) for g in gold) + "};",
        "const float kGoldenAx[kNumGolden][256] = {",
        *["  {" + ", ".join(_cf(v) for v in g["ax"]) + "}," for g in gold], "};",
        "const unsigned long kGoldenT[kNumGolden][256] = {",
        *["  {" + ", ".join(str(int(v)) for v in g["t_us"]) + "}," for g in gold], "};",
        "const float kGoldenFeat[kNumGolden][4] = {",
        *["  {" + ", ".join(_cf(v) for v in f) + "}," for f in G["feat"]], "};",
        "const signed char kGoldenXq[kNumGolden][4] = {",
        *["  {" + ", ".join(str(int(v)) for v in q) + "}," for q in G["xq"]], "};",
        "const signed char kGoldenYq[kNumGolden][3] = {",
        *["  {" + ", ".join(str(int(v)) for v in q) + "}," for q in G["yq"]], "};",
        "",
    ]
    (firmware / "golden.h").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return [firmware / n for n in ("model_data.h", "model_params.h", "golden.h")]


def int8_layers(flat8: bytes) -> list[dict]:
    """The integer parameters of the two FULLY_CONNECTED layers, read from the .tflite file:
    int8 weights W (out x in), int32 biases b, and the scale / zero point of input, weights, output."""
    it = tt._interpreter(flat8)
    T = {t["index"]: t for t in it.get_tensor_details()}
    qp = lambda i: (float(T[i]["quantization_parameters"]["scales"][0]),  # noqa: E731
                    int(T[i]["quantization_parameters"]["zero_points"][0]))
    layers = []
    for op in it._get_ops_details():
        if op["op_name"] != "FULLY_CONNECTED":
            continue
        i, w, b = (int(v) for v in op["inputs"])
        o = int(op["outputs"][0])
        layers.append({"W": it.get_tensor(w).astype(np.int32), "b": it.get_tensor(b).astype(np.int64),
                       "in": qp(i), "w": qp(w), "out": qp(o)})
    return layers


def int8_by_hand(flat8: bytes, xq) -> dict:
    """What the microcontroller computes, written out with integers.

    For each layer: acc = sum((xq - zx) * Wq) + bq in int32, then rescale by
    M = sx * sw / sy, add zy, round and clamp to [-128, 127] (ReLU clamps at zy too).
    The last step dequantizes the 3 output codes, applies softmax and quantizes with
    scale 1/256 and zero point -128. Returns the codes of each stage."""
    L = int8_layers(flat8)
    q = np.asarray(xq, np.int64)
    out = {"xq": q.copy()}
    for k, l in enumerate(L):
        (sx, zx), (sw, _), (sy, zy) = l["in"], l["w"], l["out"]
        acc = (q - zx) @ l["W"].T.astype(np.int64) + l["b"]
        q = np.round(acc * (sx * sw / sy)) + zy
        q = np.clip(q, zy if k == 0 else -128, 127).astype(np.int64)   # layer 1 has the fused ReLU
        out[f"acc{k + 1}"], out[f"q{k + 1}"] = acc, q.copy()
    sy, zy = L[-1]["out"]
    z = (q - zy) * sy
    p = np.exp(z - z.max(axis=-1, keepdims=True))
    p /= p.sum(axis=-1, keepdims=True)
    out["yq"] = np.clip(np.round(p * 256) - 128, -128, 127).astype(np.int64)
    return out


def size_sweep(train: pd.DataFrame, hiddens=(4, 8, 16, 32, 64)) -> pd.DataFrame:
    """Experiment: file size of FP32 and INT8 against the hidden-layer width, with the
    cross-validated macro-F1 of each width. Uses the training sessions only."""
    from . import train_motion as T
    keep, rows = T.HIDDEN, []
    try:
        for h in hiddens:
            T.HIDDEN = h
            cv, _ = T.cross_validate(train, "dense")
            sc = Scaler().fit(transform(train))
            Xtr = sc(transform(train))
            m, _ = T.train_dense(Xtr, train.y.to_numpy())
            fp32 = _fp32(m)
            int8, _ = convert(m, Xtr.astype(np.float32))
            rows.append({"hidden": h, "params": int(m.count_params()), "cv_macro_f1": cv["macro_f1_mean"],
                         "fp32_bytes": len(fp32), "int8_bytes": len(int8),
                         "int8_vs_fp32": len(int8) / len(fp32) - 1})
    finally:
        T.HIDDEN = keep
    return pd.DataFrame(rows)


def _fp32(model) -> bytes:
    import tensorflow as tf
    with tt.quiet():
        return tf.lite.TFLiteConverter.from_keras_model(model).convert()


def write_manifest(A: Path, flat8: bytes, flat32: bytes, prep: dict, cfg: dict, rep8, model_version: str) -> None:
    sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
    (A / "release_manifest.json").write_text(json.dumps({
        "model_version": model_version,
        "model_int8_sha256": sha(flat8), "model_fp32_sha256": sha(flat32),
        "labels": LABELS, "feature_schema": prep["inputs"], "contract": prep["contract"],
        "train_sessions": cfg["train_sessions"], "test_session": cfg["test_session"],
        "runtime": "Arduino_TensorFlowLite @7948b85e (per-tensor INT8)",
        "board": "arduino:mbed_nano:nano33ble@4.6.0", "supported_board_revisions": ["original", "rev2"],
        "tolerances": TOL, "int8_input": asdict(rep8.inputs[0]), "int8_output": asdict(rep8.outputs[0]),
        "acceptance_status": "not tested on the board",
    }, indent=2) + "\n", encoding="utf-8", newline="\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--verify-cpp", action="store_true", help="compile and compare the selected vectors")
    ap.add_argument("--selection", type=Path, help="frozen architecture-study selection.json")
    ap.add_argument("--artifacts", default=ROOT / "artifacts/motion", type=Path)
    ap.add_argument("--data", default=ROOT / "data", type=Path)
    ap.add_argument("--model-version", default="motion-v1", help="version name announced by the board")
    ap.add_argument("--firmware", default=FIRMWARE, type=Path, help="folder that receives the three headers")
    ap.add_argument("--no-headers", action="store_true", help="do not write any firmware header")
    args = ap.parse_args(argv)
    selection = json.loads(args.selection.read_text(encoding="utf-8")) if args.selection else None
    A = Path(selection["artifacts"]) if selection else args.artifacts
    L = load(A)

    if selection:
        feature_path = ROOT / L["cfg"]["features_file"]
        expected = {
            "fp32_sha256": L["flat32"],
            "int8_sha256": (A / "validation_model_int8.tflite").read_bytes(),
            "features_sha256": feature_path.read_bytes(),
        }
        for field, content in expected.items():
            if hashlib.sha256(content).hexdigest() != selection[field]:
                ap.error(f"frozen input changed: {field}; rerun the architecture study")
        if selection["reserved_session"] != L["cfg"]["test_session"]:
            ap.error("reserved session differs from the frozen selection")
        flat8 = expected["int8_sha256"]
        rep8 = tt.inspect(flat8)
        tt.check_tflm_compatible(rep8)
        tt.check_int8(rep8)
    else:
        flat8, rep8 = convert(L["model"], L["calib"])
    print(f"FP32 {len(L['flat32'])} bytes, INT8 {len(flat8)} bytes; operators {rep8.ops}")
    qi, qo = rep8.inputs[0], rep8.outputs[0]
    print(f"int8 input scale={qi.scale:.6g} zp={qi.zero_point}; int8 output scale={qo.scale:.6g} zp={qo.zero_point}")

    feats, X, y = test_windows(L["cfg"], L["scaler"])
    gold = golden_windows(args.data, L["cfg"]["test_session"])
    G = golden_vectors(gold, L["scaler"], flat8)
    check_same_recordings(gold, G, feats)

    comp, p32, p8 = compare(L["flat32"], flat8, feats, X, y, L["cfg"]["test_session"])
    print(f"test {comp['test_session']}: accuracy FP32 {comp['accuracy']['fp32']:.3f}, INT8 {comp['accuracy']['int8']:.3f}, "
          f"agreement {comp['agreement_fp32_int8']:.3f}, max score difference {comp['max_abs_score_diff']:.4f}, "
          f"saturated inputs {comp['input_saturation']}")
    (A / "model_int8.tflite").write_bytes(flat8)
    (A / "comparison.json").write_text(json.dumps(comp, indent=2) + "\n", encoding="utf-8", newline="\n")
    if selection:
        result_path = A / "metrics.json"
        report = json.loads(result_path.read_text(encoding="utf-8"))
        report["test"] = {"dense": metrics(y, p32), "int8": metrics(y, p8)}
        result_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
        predictions = feats[["recording_id", "start", "condition"]].copy()
        predictions["fp32"] = np.asarray(LABELS)[p32.argmax(axis=1)]
        predictions["int8"] = np.asarray(LABELS)[p8.argmax(axis=1)]
        predictions.to_csv(A / "test_predictions.csv", index=False)
    np.savez(A / "golden_vectors.npz", names=[g["name"] for g in gold], labels=[g["label"] for g in gold],
             ax=np.array([g["ax"] for g in gold]), t_us=np.array([g["t_us"] for g in gold]), **G)
    write_manifest(A, flat8, L["flat32"], L["prep"], L["cfg"], rep8, args.model_version)

    if args.no_headers:
        print(f"{len(gold)} golden vectors; no firmware header written (--no-headers)")
    else:
        out = write_headers(args.firmware, flat8, L["prep"], gold, G, args.model_version)
        where = out[0].parent
        try:
            where = where.resolve().relative_to(ROOT)
        except ValueError:
            pass
        print(f"{len(gold)} golden vectors; headers written to {where}")
    if args.verify_cpp:
        print(verify_cpp_features(A).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
