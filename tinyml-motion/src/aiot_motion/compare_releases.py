"""Compare two frozen INT8 releases on the same independent lifecycle session."""

import argparse
import json
from pathlib import Path

from . import quantize_motion as Q, tflite_tools as TT, train_motion as T

MAX_F1_LOSS = 0.02
MAX_MODEL_BYTES = 4096


def compare(reference, candidate, features, session):
    reports = {}
    for key, path in (("reference", reference), ("candidate", candidate)):
        loaded = Q.load(path)
        if session in loaded["cfg"]["train_sessions"]:
            raise ValueError(f"{session} overlaps the {key} training sessions")
        _, X, y = Q.test_windows({"features_file": str(features.resolve()), "test_session": session}, loaded["scaler"])
        if set(y) != set(range(len(T.LABELS))):
            raise ValueError("the lifecycle evaluation session must contain all three classes")
        model = (path / "model_int8.tflite").read_bytes()
        scores = TT.run(model, X)["y"]
        reports[key] = {"model_bytes": len(model), **T.metrics(y, scores)}
    delta = reports["candidate"]["macro_f1"] - reports["reference"]["macro_f1"]
    return {
        "session": session, **reports, "macro_f1_delta": delta,
        "max_macro_f1_loss": MAX_F1_LOSS, "max_model_bytes": MAX_MODEL_BYTES,
        "eligible_for_usb_trial": delta >= -MAX_F1_LOSS and reports["candidate"]["model_bytes"] <= MAX_MODEL_BYTES,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--features", type=Path, required=True)
    parser.add_argument("--session", default="guided-s05")
    parser.add_argument("--out", type=Path, default=Path("results/lab13/candidate-comparison.json"))
    args = parser.parse_args()
    report = compare(args.reference, args.candidate, args.features, args.session)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"{args.session}: reference {report['reference']['macro_f1']:.3f}, "
          f"candidate {report['candidate']['macro_f1']:.3f}, USB trial eligible: {report['eligible_for_usb_trial']}")


if __name__ == "__main__":
    main()
