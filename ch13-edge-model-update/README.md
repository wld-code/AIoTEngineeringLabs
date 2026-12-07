# Lab 13: Deploy, Verify and Roll Back a Model Update

## Objective

Package the working model, retrain a candidate with a second recorded dataset, and run a supervised USB update. Test both a modified package and a faulty preprocessing build, then restore the last confirmed binary.

## Architecture

![Validate before upload, confirm after board replay, and restore the last confirmed release after failure](figures/architecture.png)

## Requirements

- The Nano, compiled firmware and selected Lab 11 artifact directory from Lab 12.
- The published recording set and the separately archived guided captures.
- A fresh release directory for each version name.

## Procedure

Run commands from `tinyml-motion`. For Rev2, export `REV=rev2` and add `--build-dir build/infer_nano-rev2` to each `release build` command.

The command images show the current macOS USB run on the original Nano. [Earlier reference run](reference-run/README.md)

### 1. Register and confirm the reference release

Use the model directory from Lab 12. The reference commands below use the candidate selected on the supplied recordings.

```sh
REF=artifacts/architecture-study/candidates/4-8-3
uv run python -m aiot_motion.release build --version motion-r1 --artifacts "$REF"
uv run python -m aiot_motion.release validate releases/motion-r1
uv run python -m aiot_motion.release flash releases/motion-r1
```

Check that the version, digest, board revision and replay pass. Keep the confirmed binary in the registry.

![Release package and manifest contents](figures/release-contents.png)

![The current motion-r1 package passes offline validation](screenshots/current-validate.png)

![The original Nano confirms motion-r1 after USB upload and replay](screenshots/current-reference.png)

![Desired and confirmed versions both read motion-r1](screenshots/current-status.png)

Run `uv run python -m aiot_motion.release status`. Before moving on, verify that desired and confirmed are both `motion-r1`. The board should announce the reference digest and replay `OK`.

### 2. Build the new dataset and train the candidate

```sh
uv run python -m aiot_motion.dataset_revision
uv run python -m aiot_motion.build_features --data data/motion-v2 --out results/lab13/candidate-features
uv run python -m aiot_motion.benchmark \
  --features results/lab13/candidate-features/features.csv \
  --test-session guided-s05 --out artifacts/lifecycle-study --architecture 4-64-3
uv run python -m aiot_motion.quantize_motion \
  --selection artifacts/lifecycle-study/selection.json --data data/motion-v2 --model-version motion-r2
```

The dataset revision preserves the original recordings and prefixes the archived sessions with `guided-`. The candidate trains on nine sessions. Both models leave `guided-s05` out of fitting. Expect 510 valid windows in the expanded dataset. Check the candidate directory named in `artifacts/lifecycle-study/selection.json` before compiling.

### 3. Compare the candidate and check the package

```sh
CAND=artifacts/lifecycle-study/candidates/4-64-3
uv run python -m aiot_motion.compare_releases --reference "$REF" --candidate "$CAND" \
  --features results/lab13/candidate-features/features.csv
```

![The candidate qualifies for a USB trial on the archived guided-s05 session](screenshots/current-candidate.png)

The trial requires a macro-F1 drop of at most 0.02 on the same session and an INT8 file no larger than 4,096 bytes. Continue only if the report says `USB trial eligible: True`.

Compile and package the candidate. Validate a copy after deliberately changing `labels.json`.

```sh
./scripts/compile.sh firmware/infer_nano
uv run python -m aiot_motion.release build --version motion-r2 --artifacts "$CAND"
cp -R releases/motion-r2 releases/motion-r2-tampered
printf ' ' >> releases/motion-r2-tampered/labels.json
uv run python -m aiot_motion.release validate releases/motion-r2-tampered
```

![Validation refuses the modified labels.json before upload](screenshots/current-tamper.png)

Check that the refusal names `labels.json`. This digest check assumes a trusted manifest. Keep the intact `motion-r2` directory for the next command.

### 4. Upload and check the valid candidate

```sh
uv run python -m aiot_motion.release flash releases/motion-r2
uv run python -m aiot_motion.release status
```

![The Nano confirms motion-r2 after upload and replay](screenshots/current-flash.png)

Confirm `motion-r2` before continuing. Save its replay log so you can compare it against the faulty build.

### 5. Introduce a controlled preprocessing fault

```sh
uv run python -m aiot_motion.quantize_motion \
  --selection artifacts/lifecycle-study/selection.json --data data/motion-v2 \
  --model-version motion-r2-faulty
```

Change the second value of `kStd` in `firmware/infer_nano/model_params.h` to `1.0f`. Compile and package that controlled fault.

```sh
./scripts/compile.sh firmware/infer_nano
uv run python -m aiot_motion.release build --version motion-r2-faulty --artifacts "$CAND"
uv run python -m aiot_motion.release flash releases/motion-r2-faulty
```

The package passes the offline integrity check. Expect the board replay to fail and the flash command to return 3. The last confirmed release remains in the registry. Run `release status` and look for the empty confirmed state and the `motion-r2` rollback target.

![The faulty package passes file checks, but the board replay refuses acceptance](screenshots/current-fault.png)

### 6. Restore the last confirmed release

```sh
uv run python -m aiot_motion.release rollback
uv run python -m aiot_motion.release status
```

Check that `motion-r2` is confirmed again and its replay passes.

![Rollback restores motion-r2 and confirms replay OK](screenshots/current-rollback.png)

![Desired and confirmed states during the earlier USB update cycle](figures/mlops-sequence.png)

Compare the rejected and restored upload logs in `releases/`. To restore the smaller reference instead, flash `releases/motion-r1` explicitly. Regenerate its headers with the Lab 11 command before further reference builds.

## Results

Both versions scored 1.000 macro-F1 on the archived `guided-s05` session. The candidate used 836 bytes of arena and 196–224 µs per live inference. The reference used 788 bytes and 108–126 µs. The candidate qualified for the USB trial. The reference remains the lower-cost choice at the observed score. [macOS and board validation](../tinyml-motion/docs/VALIDATION.md)

## Next Lab

The lifecycle ends with a confirmed release, the comparison report in `results/lab13/`, and the flash logs in `releases/`. Keep the packaged binary for recovery.

## Troubleshooting

| Symptom | Check |
| :--- | :--- |
| `release build` reports stale headers | Compile after the most recent quantization or header edit, using the target revision. |
| The release folder already exists | Use a clean workspace for the full exercise. Retain the immutable copy if you need it for rollback. |
| The USB port is busy | Close the serial monitor, then run `capture ports` and use the correct `--port`. |
| Upload fails after reset | Recheck the port. If needed, double-press RESET to enter the bootloader, then upload the last confirmed binary. |
| Replay fails after the deliberate edit | Expect exit code 3. Use `release rollback`, then confirm the restored version and replay in `release status`. |

## Companion Repository

See the [complete Lab 13 implementation](https://github.com/wld-code/AIoTEngineeringLabs/tree/main/ch13-edge-model-update) and the [earlier lifecycle run](reference-run/README.md).

## Earlier reference captures

<details>
<summary>Open the original screenshots</summary>

These captures document the earlier reference procedure. Compare current output against the images in the numbered steps.

![motion-v1 written and validated: firmware infer_nano 0.2.0, model 458f18b5..., 17 files checked](screenshots/step-build-v1.png)

![The plan, the typed confirmation, then the board announces motion-v1 with the expected digest and replay OK: CONFIRMED](screenshots/step-flash-v1.png)

![Desired state motion-v1, confirmed state motion-v1, and the board announces motion-v1 with replay OK](screenshots/step-status.png)

![The 64-neuron candidate: cross-validation macro-F1 0.880, test 0.980, INT8 2,752 bytes and identical to FP32 on s05, firmware compiled, motion-v2 written and validated](screenshots/step-candidate.png)

![The modified copy is refused: file modified since the release was built (SHA-256 differs): labels.json](screenshots/step-tamper.png)

![motion-v2 uploaded, announced by the board with its own digest 58a26ac0..., replay OK: CONFIRMED, desired and confirmed motion-v2](screenshots/step-flash-v2.png)

![The faulty release is valid offline, uploaded, announces its version and digest, but replay FAIL: ACCEPTANCE REFUSED, confirmed state None](screenshots/step-faulty.png)

![motion-v1 uploaded again and confirmed; status shows motion-v1 desired and confirmed, replay OK](screenshots/step-restore.png)

</details>
