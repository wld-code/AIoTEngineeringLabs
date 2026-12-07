# Architecture study on macOS

The benchmark uses the published feature table and reserves `s05`. Each validation row holds out one of `s01` to `s04`. The table averages those four folds and reports model sizes after refitting on all four. The largest score delta is the maximum over validation windows in any fold.

Run `uv run python -m aiot_motion.benchmark` from the workspace. The selection record refers to the generated candidate directory. The binary models and training calibration arrays are regenerated locally.
