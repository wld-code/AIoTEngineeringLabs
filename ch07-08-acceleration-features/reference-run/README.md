# Lab 7–8 reference run

| File | Content |
| :---- | :---- |
| `quality_report.md` | Output of `build_features --data datasets/motion-nano-v1`: 15 recordings, 255 valid windows, median features per gesture |
| `guided-2026-12-03/` | Five guided sessions (s01 to s05, 15 trials, all VALID) recorded on 3 December 2026 with `imu_capture 0.2.0` on an original Nano 33 BLE Sense (macOS 15.6): `manifest.csv`, `raw/` (CSV + metadata per trial) and `quality_report.md` (255 valid windows) |

The five sessions of the reference dataset themselves are in [`../../tinyml-motion/datasets/motion-nano-v1/`](../../tinyml-motion/datasets/motion-nano-v1/README.md). They were recorded on 23 November 2026 with `imu_capture 0.1.0`.
