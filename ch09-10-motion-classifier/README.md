# Lab 9–10: Train and Evaluate a Motion Classifier

## Objective

Compare classifiers across acquisition sessions, inspect how each model generalizes, and freeze one FP32 and INT8 pair for Lab 11. Keep the final session reserved during the comparison.

## Architecture

![Whole sessions feed fold-local preprocessing and model comparison before deployment selection](figures/architecture.png)

## Requirements

- The installed `tinyml-motion` workspace and `results/lab07-08/features.csv`.
- At least two training sessions and one reserved session. Each training fold must contain all three gestures.

## Procedure

Run commands from `tinyml-motion`. Use the feature table produced in Lab 7–8. If you have not built a table yet, use the supplied dataset:

```sh
uv run python -m aiot_motion.build_features --data datasets/motion-nano-v1
```

The notebook images show executed cells from the current workflow. [Earlier reference run](reference-run/README.md)

### 1. Open the notebook and check the feature table

```sh
uv run jupyter lab notebooks/02_motion_classifier.ipynb
```

Open the file in JupyterLab, choose the Python kernel from the workspace and run the first code cell. Check the three class columns and the count per session. With the published data, each of the five sessions has 17 windows per class. Set `FEATURES` to the table you intend to use before running the rest.

### 2. Reserve a whole session

Keep `RESERVED = "s05"` for the supplied data. With your own captures choose one complete session. Check that the other sessions remain available for validation. The overlap figure shows which samples two adjacent windows share.

![Adjacent windows share half their samples](figures/window-leakage.png)

![The notebook lists training windows by session and class](screenshots/current-sessions.png)

The table lists training sessions only. If you see the reserved session in it, check `RESERVED` before training.

### 3. Inspect the training-fold scaler

In **Hold out one training session**, run the cell that defines `held`, `fold_train` and `fold_val`. Read the four means and standard deviations. Change the held session and run the cell again. Confirm the scaler is fitted only on `fold_train`.

![The executed cell shows the mean and standard deviation fitted on the training fold](screenshots/current-scaler.png)

### 4. Run the seven-model benchmark

Run **Run the architecture benchmark**. Expect one result per architecture after the leave-one-session-out fits finish. The CSV has parameter count, FP32 and INT8 sizes, both validation scores and prediction agreement. Use the two printed classical baselines as a cross-check.

```sh
uv run python -m aiot_motion.benchmark
```

Use the command as the unattended equivalent of the notebook cell. With custom sessions, pass `--test-session` and `--features` if they differ from the defaults.

![The executed notebook displays classical baselines and all seven dense architectures](screenshots/current-benchmark.png)

Leave the final session reserved. The 4–8–3 row is the baseline for the dense model comparison.

### 5. Find the difficult session

Run **Inspect session variation**. Compare the rows of the fold table before comparing averages. Plot the loss curves. For the published captures, start with the column for `s03` and compare it with `s01`.

![Validation loss at each epoch with s03 held out](figures/redesign-validation-curves.png)

![The current notebook shows INT8 macro-F1 by validation session](screenshots/current-folds.png)

Use the per-session table to locate the difficult folds. The benchmark uses the same fixed regularization setting for all seven architectures.

### 6. Check and freeze the export

Run **Read the frozen selection**. Check the architecture, its `artifacts` path and the reserved session. The selection rule chooses the smallest INT8 file within 0.02 mean validation macro-F1 of the best model that reaches 98% FP32/INT8 agreement. Confirm that the chosen directory contains `model_fp32.tflite`, `validation_model_int8.tflite` and `calibration_train.npy`.

![The frozen selection shows the chosen artifact directory and reserved session](screenshots/current-selection.png)

Follow the artifact path in `selection.json` for Lab 11. It points directly to the chosen directory.

### 7. Recognize the evaluation outputs you will use next

Check that the reserved session and the selection record are present before closing the notebook. In [Lab 11](../ch11-int8-quantization/README.md#3-evaluate-the-reserved-session), use the confusion matrix and incorrect-prediction table to find the misclassified window.

## Results

![Three representative network layouts](figures/redesign-network-layouts.png)

| Network | Parameters | FP32 validation macro-F1 | INT8 validation macro-F1 |
| :--- | ---: | ---: | ---: |
| 4–8–3 | 67 | 0.870 | 0.870 |
| 4–64–3 | 515 | 0.880 | 0.869 |
| 4–32–16–3 | 739 | 0.874 | 0.874 |

The reference study selected **4–8–3**. The lowest-scoring session was generally `s03`; widening the network did little to resolve it. Logistic regression scored 0.898 on these folds and remains a useful comparison. The deployment study uses the dense networks supported by the Nano runtime. [All seven architectures and per-fold results](redesign-run/)

## Next Lab

Lab 11 uses the frozen selection, FP32 export, calibrated INT8 bytes and preprocessing. Leave the feature table and its raw recordings in place. [Continue to Lab 11](../ch11-int8-quantization/README.md)

## Troubleshooting

| Symptom | Check |
| :--- | :--- |
| `features.csv` is missing | Run Lab 7–8 step 9. Use the same input directory in Labs 7–8 and 11. |
| A session is missing a gesture | Read the quality report and complete that session before choosing it for a fold. |
| The notebook reuses an older run | Check the feature-table path and reserved session. Set a new `STUDY` directory to keep the previous experiment. |
| The benchmark finds no candidate | Open `architecture_benchmark.csv` and inspect the agreement column before changing the recorded selection rule. |

## Companion Repository

See the [complete Lab 9–10 implementation](https://github.com/wld-code/AIoTEngineeringLabs/tree/main/ch09-10-motion-classifier) and the [earlier reference run](reference-run/README.md).

## Earlier reference captures

<details>
<summary>Open the original screenshots</summary>

These captures document the earlier reference procedure. Compare current output against the images in the numbered steps.

![Section 4: a random split versus unseen sessions](screenshots/jupyter-04-random-split.png)

![Section 8: the network and its parameters](screenshots/jupyter-08-model.png)

![Section 11: the network against two baselines](screenshots/jupyter-11-cv.png)

![Cross-validation, fit check and test scores, then the confusion matrix of the network](screenshots/step-train.png)

![Section 10: loss curves](screenshots/jupyter-10-loss.png)

![Section 12: underfitting or overfitting?](screenshots/jupyter-12-fit-check.png)

![Section 12: the L2 sweep](screenshots/jupyter-12-l2-sweep.png)

![Without L2, two folds overfit](screenshots/step-train-no-l2.png)

![The exported artifacts and the class order](screenshots/step-artifacts.png)

![Section 17: artifacts handed to Lab 11](screenshots/jupyter-17-artifacts.png)

![Section 14: confusion matrix on s05](screenshots/jupyter-14-confusion.png)

![Section 15: the network computed by hand](screenshots/jupyter-15-by-hand.png)

</details>
