# Validation: what was tested, and where

A result is reported only if it was actually obtained. Every row carries one of these statuses:

| Status | Meaning |
| :---- | :---- |
| **validated on hardware** | run on a real board, result observed and logged |
| **run** | run on the workstation, without a board |
| **compiled** | the firmware compiles, but has not run on a board |
| **not tested** | nothing was run |

## Reference configuration

The current reference run used macOS 15.6 on Apple Silicon and an original Nano 33 BLE Sense on 3 December 2026. Firmware 0.2.0 captured the guided sessions and ran the embedded classifier. The INT8 model used in Labs 11–13 is 2,136 bytes, SHA-256 `458f18b5…c8c2b0`.

The published dataset comes from an earlier capture with firmware 0.1.0. Use the dataset card for that provenance and the lab reference logs for the current firmware results. [Dataset card](../datasets/motion-nano-v1/README.md)

| Target | Current reference evidence |
| :---- | :---- |
| macOS 15.6, Apple Silicon | Workstation pipeline and notebooks passed |
| Original Nano 33 BLE Sense | Guided capture, board replay, live inference, USB updates and rollback |
| Nano 33 BLE Sense Rev2 | Firmware compiled for capture and inference |
| Linux and Windows | Earlier toolchain checks only. The December reference sequence used macOS |

## Details, macOS 15.6 + original board

| Item | Status | Evidence |
| :---- | :---- | :---- |
| Lab 7–8 rework (3 Dec 2026): 49 automated tests, `plots` module, notebook `01_acceleration_features` top to bottom, figures regenerated | run | `uv run pytest -q`, `uv run pytest -q --nbmake notebooks/01_acceleration_features.ipynb` |
| Lab 7–8: guided sessions s01 to s05 with sliding and tapping (firmware 0.2.0, session plan and summary), 3 Dec 2026 | validated on hardware | [Lab 7–8 guided run](../../ch07-08-acceleration-features/reference-run/guided-2026-12-03/) |
| Lab 9–10: training and test on s05 | run (real data) | [Lab 9–10 reference run](../../ch09-10-motion-classifier/reference-run/) |
| Lab 9–10 rework (3 Dec 2026): L2 0.03 chosen by CV, fit check per fold (no underfitting, no overfitting; s03 session shift), notebook `02_motion_classifier` top to bottom, FP32 model 2012 B | run, macOS 15.6 | `uv run pytest -q tests/test_train_motion.py`, `uv run pytest -q --nbmake notebooks/02_motion_classifier.ipynb` |
| Lab 11 rework (3 Dec 2026): INT8 2136 B (FP32 2012 B), accuracy 0.980 both, max score diff 0.0090, INT8 by hand = LiteRT (0 LSB), C++ features rel. error 6.1e-7, recordings guard, `--no-headers`/`--firmware`, size sweep (crossover 8-16 hidden), notebook `03_int8_quantization` | run, macOS 15.6 | `uv run pytest -q tests/test_quantize_motion.py tests/test_features_cpp.py`, `uv run pytest -q --nbmake notebooks/03_int8_quantization.ipynb` |
| Lab 11: INT8, FP32/INT8 comparison, C++ feature parity | run | [Lab 11 reference run](../../ch11-int8-quantization/reference-run/) |
| Lab 12 rework (3 Dec 2026), firmware 0.2.0, model `458f18b5…`: replay 8/8 0 LSB, SHA-256 = Lab 11, arena 788/4096, live stationary 16/17, periodic 17/17, impact 17/17 (4 uncertain), arena 512 B gives `ERROR init=AllocateTensors`; `aiot_motion.board` replay/live/summary | validated on hardware, macOS 15.6 | [Lab 12 reference run](../../ch12-nano-deployment/reference-run/), `uv run pytest -q tests/test_board.py` |
| Lab 13 rework (3 Dec 2026): v1 `458f18b5…` (4-8-3), candidate v2 `58a26ac0…` (4-64-3, CV 0.880, test 0.980, arena 836, inference 196–224 µs), tamper refused, v1 → v2 → faulty (replay 2/8, refused) → v1; restored headers and binary byte-identical to the release | validated on hardware, macOS 15.6 | [Lab 13 reference run](../../ch13-edge-model-update/reference-run/) |
| Rev2 firmwares (`REV=rev2`) | compiled | sizes in the Lab 12 README |

## Earlier compatibility checks (firmware 0.1.0)

- **Linux**: every no-board step passed. The training gave the same test score as macOS (0.961). The INT8 model had the same size but a different SHA-256: training is not bit-identical from one machine to another.
- **Windows 10**: original Nano on COM12. Capture 3/3 valid (116 Hz), replay 8/8, live on the three gestures, full MLOps cycle then back to `motion-v1`. Defects found and fixed during that campaign: CRLF line endings, file encodings (UTF-8 now enforced everywhere, see `tests/test_tooling.py`), `release flash` launching a `.sh` script (impossible on Windows), a Windows path in `training_config.json`, and a reduced golden-vector set produced silently in a fresh clone (the tool now stops with a clear message). The C++ feature test was skipped there for lack of a C++ compiler.

## Rule for adding a row

Mark a combination as tested only with: system and version, exact board, commands run, date, results obtained, and logs or screenshots. Tests without a board do not prove that USB, uploading or the sensor work.
