"""Build the lifecycle dataset from two independent, archived Nano capture campaigns."""

import argparse
import json
from pathlib import Path
import shutil
import tempfile

from . import dataset

ROOT = Path(__file__).resolve().parents[2]


def combine(reference, additional, output):
    if output.exists():
        raise ValueError(f"{output} exists; choose a fresh dataset version")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        dest = Path(temp) / "dataset"
        for prefix, root in (("", reference), ("guided-", additional)):
            accepted = [r for r in dataset.read_manifest(root) if r["valid"] == "1"]
            if not accepted:
                raise ValueError(f"{root} has no accepted recordings")
            for row in accepted:
                if row["source"] != "hardware":
                    raise ValueError("the new dataset version requires hardware recordings")
                original = dataset.recording_path(root, row["session_id"], row["recording_id"], True)
                session = prefix + row["session_id"]
                rid = dataset.recording_id(session, row["condition"], int(row["trial"]))
                path = dataset.recording_path(dest, session, rid, True)
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(original, path)
                meta = json.loads(original.with_suffix(".json").read_text(encoding="utf-8"))
                meta.update(session_id=session, recording_id=rid, source_recording_id=row["recording_id"])
                path.with_suffix(".json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8", newline="\n")
                dataset.append_manifest(dest, {**row, "session_id": session, "recording_id": rid})
        dest.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, default=ROOT / "datasets/motion-nano-v1")
    parser.add_argument("--additional", type=Path,
                        default=ROOT.parent / "ch07-08-acceleration-features/reference-run/guided-2026-12-03")
    parser.add_argument("--out", type=Path, default=Path("data/motion-v2"))
    args = parser.parse_args()
    combine(args.reference, args.additional, args.out)
    print(f"Dataset revision written to {args.out}")


if __name__ == "__main__":
    main()
