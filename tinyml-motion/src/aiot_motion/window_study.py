"""Count accepted windows and estimate decision spacing at different window sizes."""

import argparse
from pathlib import Path

import pandas as pd

from . import features, recording


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    args = parser.parse_args()
    data = recording.read_csv(args.recording)
    fs = features.fs_window(data.t_us.to_numpy())
    rows = []
    for n in (128, 256, 512):
        hop = n // 2
        windows = list(features.windows(data, n=n, hop=hop))
        rows.append({"samples": n, "hop": hop, "window_seconds": (n - 1) / fs,
                     "decision_seconds": hop / fs, "valid_windows": sum(ok for _, _, ok, _ in windows)})
    print(pd.DataFrame(rows).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
