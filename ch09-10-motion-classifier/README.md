# Lab 9–10: Train and Evaluate a Motion Classifier

Two adjacent windows share 128 samples. Shuffle those windows before splitting the data and your test score can reward the model for recognizing samples it already saw. Hold out a whole session. Compare the baselines and the neural network on the other sessions, then export the network and its preprocessing for Lab 11.

![The five labs form one artifact chain; this lab turns features.csv into a trained, exported network](figures/chain.png)

This lab is the hands-on part of two chapters. Steps 1 to 3 apply Chapter 9, Machine Learning Fundamentals: the session split, the preprocessing fitted on training data only, and the cross-validated comparison with transparent baselines. Steps 4 to 6 apply Chapter 10, Building and Evaluating TinyML Models: the check for underfitting and overfitting, the single final test, and the export of the model-and-preprocessing contract.

**No hardware required.** The lab reads `features.csv` from Lab 7–8. Without your own recordings, build it from the published reference dataset (step 1). Every number below comes from that dataset.

| You start from | You hand over to Lab 11 |
| :---- | :---- |
| `results/lab07-08/features.csv` from Lab 7–8, or the published recordings | `artifacts/motion/`: the FP32 model, `preprocessing.json`, `labels.json`, the training-only calibration set and the metrics |

## Architecture

![Session split, cross-validation on training sessions, final evaluation on the held-out session and export](figures/architecture.png)

| Step | Command | Output |
| :---- | :---- | :---- |
| 1 to 6 | `python -m aiot_motion.train_motion --test-session s05` | `artifacts/motion/`: `model.keras`, `model_fp32.tflite`, `preprocessing.json`, `labels.json`, `calibration_train.npy`, `metrics.json`, `history.json`, `test_predictions.csv`, `training_config.json` |
| 7. Look inside | notebook `02_motion_classifier.ipynb` | the same model, one step per cell |

The code lives in the shared workspace [`../tinyml-motion/`](../tinyml-motion/README.md):

| File | Role |
| :---- | :---- |
| `src/aiot_motion/train_motion.py` | Split, preprocessing, models, cross-validation, fit check, test, export |
| `src/aiot_motion/model_plots.py` | Network diagram, loss curves, L2 sweep, scores and confusion matrix |
| `notebooks/02_motion_classifier.ipynb` | The 17 steps of the training, with their outputs |

## Requirements

| Item | Requirement |
| :---- | :---- |
| Input | `results/lab07-08/features.csv` from Lab 7–8, or the published dataset |
| Host OS | macOS, Linux, or Windows with Git Bash |
| Software | The Lab 7–8 workspace setup (`../tinyml-motion/scripts/setup.sh`) |
| Hardware | None |

Estimated time: about 4 hours, including the questions and the notebook.

## Procedure

Run every command from `tinyml-motion`.

### 1. Keep one session apart and train

Read the Lab 7–8 quality report and check that all three gestures are present in the sessions you will use. In the reference run, `s01` to `s04` train the model and `s05` tests it. If you recorded four sessions, put the identifier of your held-out session in place of `s05`.

If you already built the feature table in Lab 7–8, go straight to training. To reproduce the reference run, build it from the published recordings. This command replaces the feature table in the Lab 7–8 results folder. [Published recordings](../tinyml-motion/datasets/motion-nano-v1/README.md)

```sh
uv run python -m aiot_motion.build_features --data datasets/motion-nano-v1
```

![Split by session: the test session is never seen during training](figures/session-split.png)

Two neighbouring windows share 50 % of their samples. Shuffling windows at random between training and test would let the model meet samples it has already seen, and the score would look too good. Keep each session whole, in a single set.

![Why windows are not drawn at random into training and test](figures/window-leakage.png)

```sh
uv run python -m aiot_motion.train_motion --test-session s05
```

![Cross-validation, fit check and test scores, then the confusion matrix of the network](screenshots/step-train.png)

*macOS 15.6, 3 December 2026. (1) The fit check of each cross-validation fold, step 4. (2) The single test of the network. (3) Its confusion matrix on `s05`.*

Check the session identifiers printed for training and test. The program ignores invalid windows. It requires at least two training sessions and one test session, and both sets must hold all three gestures.

### 2. Check the preprocessing

The preprocessing transforms the features before they reach the model. The logarithm compresses the range of the RMS and band-power values, and the small constants avoid taking the logarithm of zero. Check the input order in `artifacts/motion/preprocessing.json`:

1. `log10(rms_g + 10⁻⁶)`
2. `crest_factor`
3. `dominant_hz`
4. `log10(band_power_g2 + 10⁻¹²)`

Each input is then standardized: its mean is subtracted and the result divided by its standard deviation. These parameters are computed on the training data and applied unchanged to the data under evaluation. Check that `fitted_on_sessions` lists only the training sessions. Lab 11 and the board reuse these exact parameters.

![Preprocessing of the four inputs](figures/preprocessing.png)

*The diagram shows the parameters computed on the reference sessions `s01` to `s04`.*

### 3. Compare the models by cross-validation

- The majority class always predicts the most frequent gesture of the training set.
- The logistic regression combines the inputs linearly to estimate class scores.
- The dense network takes four inputs and combines them in eight hidden neurons with a ReLU activation, which keeps the positive part of each value. It then produces three scores that sum to one, through a softmax. It has 67 parameters: 4 × 8 weights + 8 biases, then 8 × 3 + 3. An L2 penalty of 0.03 discourages large weights (step 4).

![The 4-8-3 network and its 67 parameters](figures/network-4-8-3.png)

Training repeats 300 **epochs**: one epoch is one pass over all training windows, in batches of 16. After each batch the Adam optimizer moves the weights to reduce the **loss**, here the cross-entropy, `−log P(true gesture)` averaged over the windows: 0 when the network is sure and right, large when it is sure and wrong.

The models are compared by **cross-validation over sessions**. In each pass, called a fold, one training session serves for validation and the others fit the preprocessing and the model. The test session stays reserved for the final evaluation.

Read the `CV` lines, or the `cv_train` section of `metrics.json`. The macro-F1 is the mean of the F1 of the three classes. For one class, the F1 combines precision, the share of predictions of that class that are correct, with recall, the share of windows of that class that the model finds.

![Window energy per gesture and session](figures/drift-s03.png)

*Reference data. In `s03`, the power of the taps reaches that of some slides.*

![Macro-F1 of the three models per fold, mean, and on the test](figures/scores-cv-test.png)

Find the worst fold. On the reference data, the network gets a macro-F1 of 0.597 on fold `s03`, for a mean of 0.870. Relate this drop to the overlap of the features between gestures in that session.

### 4. Check for underfitting and overfitting

Before the test, check that the network neither **underfits** nor **overfits**:

- **underfitting**: the model cannot even learn its training windows. Its training score stays low.
- **overfitting**: the model learns its training windows too well, including details that do not repeat. Its training score stays near 1 while the **validation loss rises** epoch after epoch: the network becomes more and more sure of answers that are wrong on a new session.

The program prints one `FIT` line per fold, from the training score, the validation score and the validation loss curve (`fit_check` in `metrics.json`). The rules are written in `train_motion.py`: training macro-F1 below 0.90 is underfitting; a final validation loss above twice its minimum is overfitting; a gap above 0.15 without a rising loss is a **session shift**, a held-out session that differs from the others.

![Training and validation loss of each fold, and of the final training](figures/loss-curves.png)

*Reference run. Every validation loss falls during the first epochs, then stays flat. The curves are the cross-entropy alone, measured after each epoch, so training and validation can be compared.*

The L2 strength was chosen by the same cross-validation, without ever looking at `s05`:

![Cross-validated scores and validation loss for seven L2 strengths](figures/l2-sweep.png)

| L2 penalty | 0 | 0.001 | 0.01 | **0.03** | 0.1 | 0.3 | 1 |
| :---- | ----: | ----: | ----: | ----: | ----: | ----: | ----: |
| Training macro-F1 (mean of 4 folds) | 0.989 | 0.990 | 0.982 | **0.980** | 0.969 | 0.569 | 0.167 |
| Validation macro-F1 (mean) | 0.864 | 0.864 | 0.864 | **0.870** | 0.833 | 0.589 | 0.167 |
| Validation loss after 300 epochs (mean) | 1.158 | 0.528 | 0.315 | **0.268** | 0.402 | 0.869 | 1.099 |

*Measured on the reference data ([`reference-run/l2_sweep.csv`](reference-run/l2_sweep.csv)).*

- Without a penalty, the validation loss of folds `s01` and `s03` rises while training goes on: overfitting. Check it with `--l2 0`:

  ```sh
  uv run python -m aiot_motion.train_motion --l2 0 --out results/lab09-10/no-l2
  ```

  ![Without L2, two folds overfit](screenshots/step-train-no-l2.png)

  *(1) Fold `s01`: the validation loss reaches its minimum, 0.298, at epoch 5 and ends at 0.869. (2) Fold `s03`: from 0.687 at epoch 2 to 3.682.*

- With L2 = 0.3 or more, even the training score collapses: underfitting.
- With L2 = 0.03, no fold underfits or overfits. Fold `s03` still shows a gap (training 1.000, validation 0.597) at every strength: regularization does not fix it, recording more varied sessions would.

### 5. Interpret the test

The program retrains the models on all training sessions, then evaluates them on the held-out session. Compare the `TEST` lines. Accuracy is the share of windows classified correctly. Then read the confusion matrix, with the true classes in rows and the predicted classes in columns.

![Confusion matrix of the network on s05](figures/confusion-test-s05.png)

*Reference result on the 51 windows of `s05`. The network and the logistic regression both reach 0.980 accuracy; the network takes one still window for a tap.*

These scores describe a single session. The model also assigns one of its three gestures to a window from a movement it has never seen. Keep the test scores for your conclusion. If you use them to change the model, reserve a new session for the next final evaluation. The dense network is exported to study its quantization and deployment in Lab 11 and Lab 12.

### 6. Check the exports

Check the content of `artifacts/motion/`:

- `model.keras` and `model_fp32.tflite` hold the trained network.
- `preprocessing.json` and `labels.json` give the preprocessing and the class order (`stationary`, `periodic`, `impact`).
- `calibration_train.npy` holds the standardized training inputs that will set the INT8 scale.
- `metrics.json` records the scores and the fit check, `history.json` the loss of every epoch, `test_predictions.csv` the predictions and `training_config.json` the configuration (seed, epochs, L2, sessions, versions).

![The exported artifacts and the class order](screenshots/step-artifacts.png)

`model_fp32.tflite` is 2012 bytes. Its size does not depend on where you train: the layer names, which are stored in the file, are fixed (`dense`, `scores`).

![The files produced here and what Lab 11 does with them](figures/files-to-lab11.png)

### 7. Look inside with the notebook

`notebooks/02_motion_classifier.ipynb` runs the same training one step per cell, with the functions of `train_motion.py`, then runs the command itself and checks that it exports the same model. Start JupyterLab from `tinyml-motion`:

```sh
uv run jupyter lab notebooks/02_motion_classifier.ipynb
```

Run it top to bottom (*Run → Run All Cells*, about 2 minutes with the L2 sweep). The screenshots below are JupyterLab 4.6.6 in Chrome, macOS 15.6.

![Section 4: a random split versus unseen sessions](screenshots/jupyter-04-random-split.png)

*(1) 92 % of the test windows of a random split overlap a training window. (2) The same logistic regression on random windows: 0.980; on an unseen session: from 0.725 (`s03`) to 1.000.*

![Section 8: the network and its parameters](screenshots/jupyter-08-model.png)

*(1) 40 + 27 = 67 parameters. (2) The L2 penalty of each layer.*

![Section 10: loss curves](screenshots/jupyter-10-loss.png)

*(1) The validation loss of `s03`, the highest, is flat after a few epochs.*

![Section 11: the network against two baselines](screenshots/jupyter-11-cv.png)

*(1) The network per fold. The logistic regression is at least as good on every fold.*

![Section 12: underfitting or overfitting?](screenshots/jupyter-12-fit-check.png)

*(1) No underfitting, no overfitting. (2) `s03`: a session shift, not a training fault.*

![Section 12: the L2 sweep](screenshots/jupyter-12-l2-sweep.png)

*(1) The strength kept, 0.03. (2) The lowest validation loss.*

![Section 14: confusion matrix on s05](screenshots/jupyter-14-confusion.png)

*(1) The only error: one still window predicted as a tap.*

![Section 15: the network computed by hand](screenshots/jupyter-15-by-hand.png)

*(1) Two matrix products, a ReLU and a softmax by hand give the Keras probabilities. This is all the board computes in Lab 12.*

![Section 17: artifacts handed to Lab 11](screenshots/jupyter-17-artifacts.png)

*(1) The FP32 model Lab 11 quantizes: 2012 bytes.*

## Expected output

| Model | Cross-validation macro-F1 (mean) | Test accuracy, s05 | Test macro-F1, s05 |
| :---- | :---- | :---- | :---- |
| Majority class | 0.167 | 0.333 | 0.167 |
| Logistic regression | 0.898 | 0.980 | 0.980 |
| Dense 4-8-3 network (67 parameters, L2 0.03) | 0.870 (fold s03: 0.597) | 0.980 | 0.980 |

| Fit check of the network, per fold | s01 | s02 | s03 | s04 |
| :---- | ----: | ----: | ----: | ----: |
| Training macro-F1 | 1.000 | 0.961 | 1.000 | 0.961 |
| Validation macro-F1 | 0.920 | 1.000 | 0.597 | 0.961 |
| Validation loss: minimum (epoch) → epoch 300 | 0.316 (295) → 0.316 | 0.040 (150) → 0.041 | 0.435 (8) → 0.461 | 0.255 (297) → 0.255 |
| Verdict | ok | ok | session shift | ok |

**Result: no underfitting and no overfitting.** Training scores are 0.96 to 1.00, so the network learns its data. No validation loss rises: the largest increase after its minimum is 0.435 → 0.461 on `s03`. Without L2, the same check flags overfitting on `s01` and `s03`; with L2 ≥ 0.3 the network underfits. The gap on `s03` comes from the data, not from the training.

Training uses a fixed seed (2027). On another machine, the scores are the same but the model bytes may differ slightly: training is not bit-identical across platforms.

## Reference run status

| Part | Status |
| :---- | :---- |
| `train_motion` on the reference data, fit check, export | run on macOS 15.6, 3 December 2026 |
| L2 sweep by cross-validation | run on macOS 15.6, 3 December 2026 |
| Notebook `02_motion_classifier.ipynb`, top to bottom | run on macOS 15.6 (nbconvert and JupyterLab 4.6.6) |
| Windows | not yet run |

## Troubleshooting

| Symptom | Fix |
| :---- | :---- |
| `No such file ... features.csv` | Run Lab 7–8 step 7, or `build_features --data datasets/motion-nano-v1` |
| `one test session and at least 2 training sessions are required` | The `--test-session` identifier does not exist, or fewer than three sessions are valid |
| `train: no window for {'impact'}` | A gesture is missing from the training sessions: record it again in Lab 7–8 |
| TensorFlow messages flood the output | They are hidden by default; `AIOT_VERBOSE=1` shows them for debugging |
| A `FIT` line says `underfitting` or `overfitting` | You changed `--l2`, `--hidden` or the data: compare by cross-validation (step 4), never on the test session |

## Going further

- Hold out `s03` instead of `s05` (`--test-session s03`) and explain why the test score falls.
- Retrain with `--hidden 4` and `--hidden 16`; compare the cross-validation scores and the `FIT` lines rather than the test score.
- Run `--l2 0.3` and read the `FIT` lines: which rule fires, and why?
- Add a fifth feature in a copy of the pipeline and measure whether cross-validation improves. Any new feature must also be computed on the board.

## Questions

1. What information from the test could end up in training if the windows were split at random?
2. The logistic regression matches the network on `s05` and beats it in cross-validation. Which arguments justify choosing the network for Lab 11? What would you compare to pick a model to deploy?
3. What do the 51 windows of a single session allow you to conclude about performance with another person, another table or a Rev2?
4. Fold `s03` keeps a gap of 0.40 between training and validation, whatever the L2 strength. Why is that not overfitting, and what would reduce it?
5. In `preprocessing.json`, read the mean used for `crest_factor`. For one row of `test_predictions.csv`, compare the standardized value computed with this mean and with an assumed mean of zero. Explain the effect of such an error on the network input.

<details>
<summary>Answers</summary>

1. Two neighbouring windows overlap by 128 samples, so a test window can contain samples already used to train the model. Distant windows of the same session also share the setup and the way the gesture was made. The split by session reduces both sources of leakage.
2. The network lets you study the FP32 to INT8 conversion, the embedded preprocessing and the replay with TensorFlow Lite Micro. To choose a model to deploy, compare the errors per class and the stability over several independent sessions, then the flash, RAM and latency on the target. The 51 windows of `s05` give a reference result; the model choice can rest on cross-validation, with a separate session for the final check.
3. The 51 windows describe performance on `s05`, under the conditions of that collection. Because they overlap and come from a single session, they are not 51 independent trials. Other sessions, with other people, tables or boards, are needed to measure the effect of those changes.
4. Overfitting shows in the loss curve: with L2 = 0.03 the validation loss of `s03` stays flat, at 0.46, instead of rising. The gap comes from the session itself: in `s03` the power of the taps reaches that of some slides (figure of step 3), so the boundary learned on the other sessions misplaces some `s03` windows. More sessions recorded in varied ways, or a feature that separates those gestures, would reduce it; a stronger penalty only lowers the training score.
5. For the first reference window (`s05_stationary_t01`, `start=0`), `crest_factor` is 3.54686. The training mean is about 4.43068 and the standard deviation 2.05859.

   - With the learned mean, `(3.54686 − 4.43068) / 2.05859 ≈ −0.429`.
   - With an assumed mean of zero, `3.54686 / 2.05859 ≈ 1.723`.

   The error shifts this input by about +2.152 for every window. It can change the scores and sometimes the predicted class. Redo the computation with your own files if you used your own captures.

</details>

## Key takeaways

- The split is made by session, before any normalization or model choice, because overlapping windows from one recording share samples.
- The preprocessing is part of the model: its parameters are fitted on training data only and travel with the network to the board.
- Use the training scores and validation curves to compare regularization strengths. The final score describes the held-out session.
