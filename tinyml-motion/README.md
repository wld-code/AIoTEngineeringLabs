# TinyML motion workspace (Labs 7–8 to 13)

Five labs share one workspace. Start with raw accelerometer samples and end with a Nano that can replay a known input after a model update. Open the lab READMEs for the steps and run their commands here, in `tinyml-motion`.

Start with either your own captures in `data/` or the published recordings in `datasets/motion-nano-v1/`. Keep the feature table, the trained model and the raw data from the same run. Lab 11 checks that the raw windows reproduce the features used in Lab 9–10.

| Lab | Chapter | Main command | Output for the next lab | Hardware |
| :---- | :---- | :---- | :---- | :---- |
| [7–8](../ch07-08-acceleration-features/README.md) | 7, 8 | `python -m aiot_motion.capture`, `python -m aiot_motion.build_features`, notebook `01_acceleration_features` | `results/lab07-08/features.csv` and its source recordings | Optional (published recordings) |
| [9–10](../ch09-10-motion-classifier/README.md) | 9, 10 | Notebook `02_motion_classifier` or `python -m aiot_motion.benchmark` | `artifacts/architecture-study/selection.json` and frozen candidate package | None |
| [11](../ch11-int8-quantization/README.md) | 11 | Notebook `03_int8_quantization` or `python -m aiot_motion.quantize_motion --selection …` | Comparison, manifest and golden vectors in the selected directory; headers in `firmware/infer_nano/` | None |
| [12](../ch12-nano-deployment/README.md) | 12 | `./scripts/compile.sh firmware/infer_nano`, `python -m aiot_motion.board` | Compiled firmware and board logs in `results/lab12/` | Nano 33 BLE Sense |
| [13](../ch13-edge-model-update/README.md) | 13 | `python -m aiot_motion.dataset_revision`, `python -m aiot_motion.release` | Versioned bundles and board state in `releases/` | Nano 33 BLE Sense |

## Install once

You need `git`, [uv](https://docs.astral.sh/uv/) and about 3 GB of free disk. On Windows, run every command in Git Bash. The [installation guide](docs/INSTALLATION.md) gives the per-system details.

```sh
cd tinyml-motion
./scripts/setup.sh          # Arduino CLI, core, libraries and Python, all inside this folder
uv run pytest -q            # checks the installation
```

The workspace keeps its virtual environment in `.venv/` and the Arduino toolchain in `.arduino/`. uv can cache downloads outside the workspace. The lock files pin the dependencies. Once set up, you can run the labs offline. [Python lock file](uv.lock) · [Arduino version lock](config/versions.lock)

To run all three notebooks on the reference data, use a fresh workspace and run `uv run pytest -q --nbmake --nbmake-timeout=900 notebooks`. The notebooks and CLI share the feature, model and firmware paths. A fresh architecture study takes several minutes. Use a fresh clone or a dedicated working copy for the reference run so it does not overwrite your experiments.

## What is where

| Path | Content |
| :---- | :---- |
| `src/aiot_motion/` | Capture, quality check, features, plots, training, quantization, board logs, releases |
| `notebooks/` | Step-by-step views of the labs, built on `aiot_motion` (`uv run jupyter lab notebooks`) |
| `firmware/imu_capture/` | Lab 7–8 capture firmware (serial protocol `INFO`, `START`, `STOP`) |
| `firmware/infer_nano/` | Lab 12 inference firmware: features in C++, TensorFlow Lite Micro, replay and live modes |
| `datasets/motion-nano-v1/` | 15 real recordings from an original Nano 33 BLE Sense ([dataset card](datasets/motion-nano-v1/README.md)) |
| `docs/DATA_CONTRACT.md` | The exact definitions Python and the board must both compute |
| `docs/VALIDATION.md` | What was run, where, and with which board |
| `scripts/` | `setup.sh`, `compile.sh`, `upload.sh`, `arduino.sh` |
| `tests/` | Automated tests, no board needed |
| `tools/make_figures.py` | Regenerates lab figures. Use `--only fig_redesign_study` after Labs 9–11 for the benchmark plots |

Generated files stay out of Git: `data/` (your recordings), `results/`, `artifacts/`, `build/`, `releases/`.

## Board revisions

Both the original Nano 33 BLE Sense (ABX00031, LSM9DS1 IMU) and the Rev2 (ABX00069, BMI270 IMU) are supported. The scripts target the original board by default. For a Rev2, prefix the compile and upload commands with `REV=rev2`. The reference runs used an original board. The Rev2 builds compile but have not been run on a board (see [validation](docs/VALIDATION.md)).

## Origin

The code, firmware, dataset and procedures come from the author's TinyML2027 course, translated into English for this book.
