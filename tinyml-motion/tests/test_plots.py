"""Lab 7-8 plotting tool: produces the expected images, without a screen or a board."""

from pathlib import Path

import numpy as np
import pytest

from aiot_motion import build_features, features as F, plots, recording, simulate

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "datasets/motion-nano-v1"


def test_signal_from_published_dataset(tmp_path):
    out = plots.plot_signal(plots.resolve_recording("s01_periodic_t01", DATASET), tmp_path)
    assert out.name == "signal_s01_periodic_t01.png" and out.stat().st_size > 10_000
    assert plots.source_tag(DATASET / "raw/s01/s01_periodic_t01.csv") == "MEASURED"


def test_intervals_and_window(tmp_path):
    path = plots.resolve_recording("s01_periodic_t01", DATASET)
    assert plots.plot_intervals(path, tmp_path).stat().st_size > 10_000
    assert plots.plot_window(path, 1024, tmp_path).name == "window_s01_periodic_t01_1024.png"


def test_window_details_use_the_reference_features():
    df = recording.read_csv(DATASET / "raw/s01/s01_periodic_t01.csv")
    d = plots.window_details(df, 128)
    ref = F.compute(df.ax_g.to_numpy()[128:384], F.fs_window(df.t_us.to_numpy()[128:384]))
    assert np.allclose(d["features"].vector(), ref.vector())
    assert abs(d["c"].mean()) < 1e-12


def test_signal_with_gaps_is_not_labelled_as_measured(tmp_path):
    df = simulate.inject_faults(simulate.recording("impact", seed=1), np.random.default_rng(0), n_drop=3)
    csv = tmp_path / "fake.csv"
    recording.write_csv(df, csv)
    assert plots.plot_signal(csv, tmp_path).exists()
    assert plots.source_tag(csv).startswith("UNKNOWN SOURCE")


def test_features_figures(tmp_path):
    table, _ = build_features.build(DATASET)
    table.to_csv(tmp_path / "features.csv", index=False)
    outs = plots.plot_features(tmp_path / "features.csv", tmp_path)
    assert [o.name for o in outs] == ["features_boxes.png", "features_scatter.png"]
    assert all(o.stat().st_size > 10_000 for o in outs)


def test_unknown_recording_fails_clearly():
    with pytest.raises(SystemExit, match="not found"):
        plots.resolve_recording("s09_impact_t01", DATASET)
