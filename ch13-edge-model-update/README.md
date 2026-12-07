# Lab 13: Version and Update an Edge Model Safely

What if the right model reaches the board with the wrong preprocessing? Save the working Lab 12 build as `motion-v1`, then build and check a candidate over USB. Deliberately change one scaling constant, watch the replay catch it, and restore the working binary.

![The five labs form one artifact chain; this lab versions, deploys, verifies and rolls back the whole chain](figures/chain.png)

This lab is the hands-on part of Chapter 13, Edge MLOps: Managing Models in Production.

You approve each USB upload. The release tool records the requested version as the desired state. It records a confirmed state after the board reports the expected version and model digest and passes its replay.

| You start from | You end with |
| :---- | :---- |
| Lab 12: `artifacts/motion/`, the three headers in `firmware/infer_nano/`, and `build/infer_nano/` compiled after them | `releases/motion-v1/`, `motion-v2/`, `motion-v2-faulty/`, one `flash-*.log` per upload, and a board confirmed on `motion-v1` |

## Architecture

![Validate the release before USB upload, then confirm the version after board replay or restore the last good release](figures/architecture.png)

| Command (`python -m aiot_motion.release ...`) | What it does |
| :---- | :---- |
| `build --version V` | Copies the model, preprocessing, labels, golden vectors, metrics and compiled firmware into `releases/V/` and writes `release_manifest.json` |
| `validate releases/V` | Checks every file against its SHA-256, the required manifest fields, the label order, the feature schema and the pinned board and core |
| `flash releases/V` | Validates, prints the plan, asks for confirmation, uploads over USB, then reads what the board announces and runs its replay |
| `status` | Prints the desired and confirmed states (`releases/device_state.json`) and what the board announces now |

The code is `src/aiot_motion/release.py` in the shared workspace [`../tinyml-motion/`](../tinyml-motion/README.md).

## Requirements

| Item | Requirement |
| :---- | :---- |
| Board | The Nano 33 BLE Sense of Lab 12 and its USB data cable. The reference run used an original board |
| Input | Lab 12 done, firmware compiled after the Lab 11 headers |
| Host OS | macOS, Linux, or Windows with Git Bash |
| Software | The workspace setup (`../tinyml-motion/scripts/setup.sh`) |

Estimated time: about 2 hours. Without a board, run `build` and `validate` in step 1, then steps 2 and 3. Finish with the last two commands in step 4 to restore the `motion-v1` headers and local build.

## Procedure

Run every command from `tinyml-motion`. Close the serial monitor so `flash` and `status` can open the port.

The commands use the original Nano build directory. On Rev2, run `export REV=rev2` in this shell before compiling and add `--build-dir build/infer_nano-rev2` to every `release build` command. Use the same board revision for all three releases.

### 1. Build and confirm the reference release

A *release* is the set of files that make one version: compiled firmware, model, preprocessing, classes, golden vectors, and a manifest describing the target and the files. A SHA-256 is a digest computed from the bytes of a file. Validation checks the file inventory and recomputes each listed digest. This check assumes you trust the manifest itself.

![Content of the motion-v1 release](figures/release-contents.png)

Build `motion-v1` from the Lab 12 files before building anything else. The program refuses to build if `model_params.h` does not announce `motion-v1`, if the digest in `model_data.h` differs from the INT8 model file, or if the compiled binary is older than any of the three generated headers. Compile again whenever you change a header.

```sh
uv run python -m aiot_motion.release build    --version motion-v1
uv run python -m aiot_motion.release validate releases/motion-v1
```

![motion-v1 written and validated: firmware infer_nano 0.2.0, model 458f18b5..., 17 files checked](screenshots/step-build-v1.png)

```sh
uv run python -m aiot_motion.release flash    releases/motion-v1
uv run python -m aiot_motion.release status
```

![The plan, the typed confirmation, then the board announces motion-v1 with the expected digest and replay OK: CONFIRMED](screenshots/step-flash-v1.png)

Read the plan, then type `y`. The board must announce the expected version and model SHA-256, then pass its replay.

![Desired state motion-v1, confirmed state motion-v1, and the board announces motion-v1 with replay OK](screenshots/step-status.png)

### 2. Build a candidate

The candidate changes one thing: 64 hidden neurons instead of 8, the largest network of the Lab 11 size experiment. Keep the same sessions so the two models stay comparable. If your test session has another identifier, use it instead of `s05`. With your own recordings, drop `--data datasets/motion-nano-v1`, as in Lab 11.

```sh
uv run python -m aiot_motion.train_motion --test-session s05 --hidden 64 --out artifacts/motion-v2
uv run python -m aiot_motion.quantize_motion --artifacts artifacts/motion-v2 --model-version motion-v2 --data datasets/motion-nano-v1
./scripts/compile.sh firmware/infer_nano
uv run python -m aiot_motion.release build --version motion-v2 --artifacts artifacts/motion-v2
```

![The 64-neuron candidate: cross-validation macro-F1 0.880, test 0.980, INT8 2,752 bytes and identical to FP32 on s05, firmware compiled, motion-v2 written and validated](screenshots/step-candidate.png)

`quantize_motion` writes the candidate's headers into `firmware/infer_nano/`, so the compiled firmware now carries `motion-v2`. Step 4 puts `motion-v1` back.

![motion-v1 against motion-v2](figures/v1-vs-v2.png)

| | `motion-v1` | `motion-v2` |
| :---- | :---- | :---- |
| Network | 4-8-3, 67 parameters | 4-64-3, 515 parameters |
| Cross-validation macro-F1 | 0.870 | 0.880 |
| Test macro-F1 on s05 | 0.980 | 0.980 |
| INT8 model | 2,136 bytes | 2,752 bytes |
| Arena used on the board | 788 bytes | 836 bytes |
| Inference on the board | 108–136 µs | 196–224 µs |

The 0.010 gain in cross-validation is one more window classified correctly in the s01 fold and one in the s04 fold, out of 51 each. Both models get the same score on s05. The candidate is valid, but nothing here justifies replacing `motion-v1` with a model twice as slow.

The board figures come from the replays in the [flash logs](reference-run/). This comparison is part of the demonstration. To choose or tune a model, use the cross-validation results and keep an independent session for the final evaluation.

### 3. Check integrity before uploading

Copy `releases/motion-v2/` to `releases/tampered-copy/` and add one space to the `labels.json` of the copy. The JSON stays readable, but its digest changes.

```sh
cp -R releases/motion-v2 releases/tampered-copy
printf ' ' >> releases/tampered-copy/labels.json
uv run python -m aiot_motion.release validate releases/tampered-copy
```

![The modified copy is refused: file modified since the release was built (SHA-256 differs): labels.json](screenshots/step-tamper.png)

The command refuses the copy, names the file whose SHA-256 differs, and exits with code 1. Then delete only the copy (`rm -rf releases/tampered-copy`). `flash` runs the same check before offering any upload. Validation also checks the expected files, the target, and the order of the classes and inputs:

```sh
uv run pytest -q tests/test_release.py
```

### 4. Upload the candidate, a faulty release, then roll back

```sh
uv run python -m aiot_motion.release flash releases/motion-v2
uv run python -m aiot_motion.release status
```

![motion-v2 uploaded, announced by the board with its own digest 58a26ac0..., replay OK: CONFIRMED, desired and confirmed motion-v2](screenshots/step-flash-v2.png)

In `releases/device_state.json`, the desired state is the version you asked for. The confirmed state is the one the board announced and whose replay passed.

**Integrity is not correctness.** Now build `motion-v2-faulty`: the same candidate, whose firmware header carries a wrong standard deviation for `crest_factor`, 1.0 instead of 2.06. That is the kind of error a hand edit or a wrong preprocessing file produces.

```sh
uv run python -m aiot_motion.quantize_motion --artifacts artifacts/motion-v2 --model-version motion-v2-faulty --data datasets/motion-nano-v1
```

In `firmware/infer_nano/model_params.h`, change the second value of `kStd` to `1.0f`. The original value is `2.05859123f` in the reference run. Then compile and build the faulty release.

```sh
./scripts/compile.sh firmware/infer_nano
uv run python -m aiot_motion.release build --version motion-v2-faulty --artifacts artifacts/motion-v2
uv run python -m aiot_motion.release flash releases/motion-v2-faulty
uv run python -m aiot_motion.release status
```

![The faulty release is valid offline, uploaded, announces its version and digest, but replay FAIL: ACCEPTANCE REFUSED, confirmed state None](screenshots/step-faulty.png)

The model and its digest match the manifest, so this release passes `validate`. On the board, the replay finds the gap: 6 of the 8 windows show `MISMATCH`, with INT8 input codes off by 17 to 91 steps and output codes off by up to 23, **although every predicted class stays right**. The two synthetic windows pass because their crest input saturates at −128 with either standard deviation. The flash command exits with code 3 and clears the confirmed state. The faulty firmware stays on the board until you upload the last good release ([log](reference-run/flash-motion-v2-faulty-20261203T162528Z.log)).

Roll back by uploading the binary kept in the last good release you want, here the reference:

```sh
uv run python -m aiot_motion.release flash releases/motion-v1
uv run python -m aiot_motion.release status
```

![motion-v1 uploaded again and confirmed; status shows motion-v1 desired and confirmed, replay OK](screenshots/step-restore.png)

![The real sequence: desired state against confirmed state](figures/mlops-sequence.png)

Finally, put the `motion-v1` headers back in the workspace, so that Lab 12 and the next builds start from the reference:

```sh
uv run python -m aiot_motion.quantize_motion --data datasets/motion-nano-v1
./scripts/compile.sh firmware/infer_nano
```

If you trained on your own captures, omit `--data datasets/motion-nano-v1` here too.

In the reference run, the regenerated headers and the recompiled binary were byte-identical to those in `releases/motion-v1/`.

If an upload was interrupted, use the bootloader mode described in [Lab 12](../ch12-nano-deployment/README.md#5-measure-the-resources-and-check-the-version): double-press RESET, then flash again.

## Expected output

| Release | `validate` | Board announces | Replay | Confirmed |
| :---- | :---- | :---- | :---- | :---- |
| `motion-v1` | VALID, 17 files | `motion-v1`, `458f18b5…` | OK, 8/8 | yes |
| `motion-v2` | VALID, 17 files | `motion-v2`, `58a26ac0…` | OK, 8/8 | yes |
| `tampered-copy` | REFUSED: `labels.json` modified | (never uploaded) | — | — |
| `motion-v2-faulty` | VALID, 17 files | `motion-v2-faulty`, `58a26ac0…` | FAIL, 2/8 | no |
| `motion-v1` again | VALID | `motion-v1`, `458f18b5…` | OK, 8/8 | yes |

## Reference run status

| Part | Status |
| :---- | :---- |
| Build, validate, tamper refusal, `test_release.py` | run on macOS 15.6, 3 December 2026 |
| Flash and status, v1 → v2 → faulty → v1 | run on an original Nano 33 BLE Sense with firmware `infer_nano 0.2.0`, 3 December 2026: [console](reference-run/mlops-cycle-2026-12-03.txt), one `flash-*.log` per upload, final `device_state.json` |
| Restored headers and binary identical to `releases/motion-v1/` | checked with `cmp` on macOS 15.6 |
| Rev2 | Firmware compiles. The USB update and rollback sequence has only run on the original board. |
| Windows | not yet run |

## Troubleshooting

| Symptom | Fix |
| :---- | :---- |
| `model_params.h announces motion-v2, not motion-v1` | Regenerate the headers for the version you build (`quantize_motion --model-version ...`), then compile |
| `the compiled firmware is older than the model headers` | Run `./scripts/compile.sh firmware/infer_nano` again |
| `releases/V already exists` | A release is immutable: choose a new version name |
| `0 Arduino board(s) found; pass --port` | Plug the board in, close the monitor, or pass `--port` |
| `UPLOAD FAILED` | Double-press RESET, then flash the previous release |
| `ACCEPTANCE REFUSED ['sha256']` | The board runs another model than the release: the upload did not take; flash again |
| `ACCEPTANCE REFUSED ['replay']` | The firmware computes something else than its golden vectors: flash the last confirmed release |

## Going further

- Read the `MISMATCH` lines in the faulty `flash-*.log`. Which input moves the most, and why does the class not change?
- In a copy of a release, swap two labels in `release_manifest.json` and run `validate`. Then notice that the manifest itself is not in its own list of digests: what could someone change without being detected, and how would a signature close that gap?
- Build `motion-v2` for the Rev2 (`REV=rev2 ./scripts/compile.sh ...`, then `release build ... --build-dir build/infer_nano-rev2`). Which field of the manifest and which line printed by the board would you compare to refuse it on an original board?

## Questions

1. Why can a release pass `validate` while a computation in its firmware is wrong?
2. The faulty release predicted every golden window correctly. Why refuse it anyway?
3. Why keep the binary of every confirmed release, when the reference run rebuilt a byte-identical one?
4. Which state does the board announce after going back to `motion-v1`, and which checks confirm it?

<details>
<summary>Answers</summary>

1. `validate` checks the integrity of the files and the information in the manifest. An error made at build time can sit inside a binary whose digest is correct. The replay checks that the computations run on the board give the expected values.
2. The class is the last and coarsest output. The INT8 inputs were off by up to 91 steps: the model received other numbers than in training, and only the wide margins of these eight windows kept the classes right. Windows closer to a class boundary, like the live taps of Lab 12, could be misclassified. The replay detects the error before it shows in the predictions.
3. The rebuild was identical only because the toolchain is pinned and the headers are deterministic. A new compiler, library or core version, or a changed file in the workspace, would give another binary. The kept binary restores exactly the version that was verified, without rebuilding anything during an incident.
4. `status` must show `motion-v1` as both the desired and the confirmed state. Check the version and the SHA-256 announced by the board (`458f18b5…`), and the replay: 8/8 OK.

</details>

## Key takeaways

- A release is an immutable folder whose manifest lists a SHA-256 for each packaged file; a modified file is refused before any upload.
- The desired state is what you asked for; only the board's own announcement and a passing replay make it the confirmed state.
- Integrity checks and on-device checks are complementary: the faulty release passed every file check, predicted every class right, and was stopped only by the replay.
- A candidate that is valid is not automatically better: `motion-v2` matched `motion-v1` on the test session and ran twice as slow on the board.
