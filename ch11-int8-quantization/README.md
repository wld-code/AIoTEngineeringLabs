# Lab 11: Quantize and Inspect the TinyML Model

What does INT8 save on a network with 67 parameters? Convert the Lab 9–10 model and measure both files. Compare their predictions on the same test windows, then run the Nano’s C++ feature code on your workstation before you compile the firmware in Lab 12.

![The five labs form one artifact chain; this lab turns the FP32 network into INT8 firmware headers](figures/chain.png)

This lab is the hands-on part of Chapter 11, TinyML Runtimes and Model Optimization. The target in Lab 12 is the nRF52840, an Arm Cortex-M4F, on the Arduino Nano 33 BLE Sense, running TensorFlow Lite Micro.

**No hardware required.** Every step runs on the workstation, with the LiteRT interpreter and the host C++ compiler. Measuring the tensor arena and the latency on the board belongs to Lab 12.

| You start from | You hand over to Lab 12 |
| :---- | :---- |
| `artifacts/motion/` from Lab 9–10, and the raw recordings used there | `firmware/infer_nano/model_data.h`, `model_params.h`, `golden.h`, and `artifacts/motion/release_manifest.json` |

## Architecture

![Training-only INT8 calibration, held-out FP32 and INT8 comparison, golden vectors, firmware headers and host C++ parity](figures/architecture.png)

| Step | Command | Output |
| :---- | :---- | :---- |
| 1–2. Quantize and compare | `python -m aiot_motion.quantize_motion --data datasets/motion-nano-v1` | `artifacts/motion/model_int8.tflite`, `comparison.json`, `golden_vectors.npz`, `release_manifest.json` |
| 3. C++ parity | `pytest tests/test_features_cpp.py` | `2 passed` |
| 4. Hand over | (same command as step 1) | `firmware/infer_nano/model_data.h`, `model_params.h`, `golden.h` |
| 5. Look inside | notebook `03_int8_quantization.ipynb` | the same conversion, one step per cell, and the size experiment |

The code lives in the shared workspace [`../tinyml-motion/`](../tinyml-motion/README.md):

| File | Role |
| :---- | :---- |
| `src/aiot_motion/quantize_motion.py` | Conversion, comparison, golden vectors, headers, the integer inference by hand, the size experiment |
| `src/aiot_motion/tflite_tools.py` | Inspect, run and check a `.tflite` file; `quantize` and `dequantize` |
| `firmware/infer_nano/features.h` | The four features in C++ float32, compiled on the board and on the workstation |
| `notebooks/03_int8_quantization.ipynb` | The conversion one step per section, with its outputs |

## Requirements

| Item | Requirement |
| :---- | :---- |
| Input | `artifacts/motion/` from Lab 9–10, and the recordings used there (yours in `data/`, or `datasets/motion-nano-v1`) |
| Host OS | macOS, Linux, or Windows with Git Bash |
| C++ compiler | `clang++` or `g++` for step 3 (Xcode Command Line Tools on macOS, `g++` on Linux) |
| Hardware | None |

Estimated time: about 2 hours, including the notebook.

## Procedure

Run every command from `tinyml-motion`, after Lab 9–10.

### 1. Quantize the model

Quantization represents real values with integers. With a scale `s` and an integer offset `z`, the zero point, a value `x` becomes `q = round(x / s) + z`, clamped to [−128, 127]. Dequantize with `(q − z) · s`. Rounding introduces at most half a step of error before clamping. Clamping can introduce a larger error for values outside the range.

The converter measures its ranges by running the network on the standardized training windows in `calibration_train.npy` (204 windows in the reference run). The script turns off per-channel quantization, so each weight tensor has a single scale, as the Arduino TensorFlow Lite Micro library needs. It then checks the integer types (INT8 and INT32), the schema version and the operators of the model.

Pass the recordings Lab 9–10 used. The reference run used the published dataset:

```sh
uv run python -m aiot_motion.quantize_motion --data datasets/motion-nano-v1
```

![quantize_motion on the reference model](screenshots/step-quantize.png)

*macOS 15.6, 3 December 2026. (1) FP32 2,012 bytes, INT8 2,136 bytes, three operators. (2) The single comparison on `s05`, step 2. (3) Eight golden vectors and the firmware headers, step 4.*

The golden vectors are cut from the raw recordings of `--data`. The script recomputes their features and stops if they differ from the `features.csv` Lab 9–10 trained and tested on. Without `--data`, it reads `data/`, your own recordings; if Lab 9–10 used the published dataset, it stops:

![quantize_motion stops when the recordings are not those of Lab 9-10](screenshots/step-quantize-wrong-data.png)

*Here `data/` holds other recordings of a session also named `s05`. Without this check, `golden.h` would describe windows the model was never tested on, and the board replay of Lab 12 would compare against the wrong numbers.*

`--no-headers` runs every check without touching the firmware; `--firmware <folder>` writes the headers elsewhere.

### 2. Compare FP32 and INT8 on the same windows

```sh
cat artifacts/motion/comparison.json
```

![FP32 and INT8 on the 51 windows of s05](screenshots/step-compare.png)

Compare the sizes, the accuracies and the predicted classes on the same test windows. This is a measurement, not a new choice of model: nothing is changed after it.

![FP32 against INT8 score, one point per test window, and the differences in steps of 1/256](figures/fp32-vs-int8.png)

*Reference run. FP32 and INT8 both reach 0.980 accuracy and predict the same class for all 51 windows. The largest score difference is 0.009, 2.3 steps of the output scale 1/256.*

![Quantization of the INT8 input](figures/input-quantization.png)

*Parameters of the reference model. Two input values of the test reach a bound: two very quiet still windows whose `log10(rms_g)` input sits at the bottom of the calibrated range. Both stay `stationary`.*

**The INT8 file is larger than the FP32 one: 2,136 bytes against 2,012.** The int8 weights and int32 biases take 100 bytes instead of 268, while the FlatBuffer stores scales and zero points for the quantized tensors, including the input and output. For a 67-parameter network that overhead outweighs the saving. The notebook (section 8) measures when INT8 starts to save space:

![File size of FP32 and INT8 against the hidden width](figures/size-sweep.png)

| Network | Parameters | FP32 bytes | INT8 bytes | INT8 vs FP32 | CV macro-F1 |
| :---- | ----: | ----: | ----: | ----: | ----: |
| 4-4-3 | 35 | 1,884 | 2,088 | +10.8 % | 0.870 |
| **4-8-3** (this lab) | 67 | 2,012 | 2,136 | +6.2 % | 0.870 |
| 4-16-3 | 131 | 2,268 | 2,224 | −1.9 % | 0.875 |
| 4-32-3 | 259 | 2,780 | 2,400 | −13.7 % | 0.875 |
| 4-64-3 | 515 | 3,804 | 2,752 | −27.7 % | 0.880 |

*Measured on the training sessions only ([`reference-run/size_sweep.csv`](reference-run/size_sweep.csv)). INT8 becomes smaller between 8 and 16 hidden neurons. Lab 13 deploys the 4-64-3 network as version 2.*

INT8 does not guarantee a smaller file for a very small model. The network runs with integer arithmetic. The firmware still computes the features and preprocessing in float32.

### 3. Check the C++ features on the workstation

The firmware computes the four features in C++ float32, with the kissfft FFT shipped with Arduino_TensorFlowLite. The next test compiles that code for the workstation, runs it on the golden windows of `golden.h`, and compares the result with Python. A second test recomputes the INT8 inference with integers, step by step, and compares it with LiteRT.

```sh
uv run pytest -v tests/test_features_cpp.py tests/test_quantize_motion.py
```

![The C++ parity test and the quantization tests pass](screenshots/step-cpp-parity.png)

Expect `7 passed`. If the C++ test is skipped, check that step 1 produced `golden_vectors.npz` and that a C++ compiler is installed. This replay runs **before** any board: a mismatch found here is a C++ bug, not a sensor problem.

### 4. Read what Lab 12 receives

Step 1 wrote three headers into `firmware/infer_nano/`. Open `infer_nano.ino` in the Arduino IDE: they appear as tabs of the sketch.

![model_params.h in Arduino IDE 2.3.11](screenshots/arduino-model-params.png)

*`model_params.h`: (1) the preprocessing is fitted on `s01` to `s04` only. (2) The mean and standard deviation of the four inputs, from `preprocessing.json`: the board standardizes exactly as Lab 9–10 did.*

![model_data.h: the INT8 model as a C array](screenshots/arduino-model-data.png)

*`model_data.h`: (1) the size and SHA-256 of `model_int8.tflite`. The board prints this SHA-256 at startup, so a log always names the model that produced it.*

![golden.h: the golden vectors and their tolerances](screenshots/arduino-golden.png)

*`golden.h`: (1) eight vectors and the tolerances of the [data contract](../tinyml-motion/docs/DATA_CONTRACT.md#8-board--python-tolerances). (2) The features Python expects for each raw window. The file also holds the raw windows, their timestamps and the expected INT8 input and output codes.*

`artifacts/motion/release_manifest.json` records the model SHA-256, the tolerances and the INT8 parameters, and states `"acceptance_status": "not tested on the board"`. Lab 12 reads the digest from this file and saves the replay verdict in `results/lab12/`.

### 5. Look inside with the notebook

`notebooks/03_int8_quantization.ipynb` runs the same conversion one step per cell, with the functions of `quantize_motion.py`, then runs the command itself and checks that `model_data.h` holds the model converted in the notebook. Start JupyterLab from `tinyml-motion`:

```sh
uv run jupyter lab notebooks/03_int8_quantization.ipynb
```

If you trained on your own captures, set `DATA = "data"` in the first cell before running the notebook. Run it top to bottom (*Run → Run All Cells*, about 2 minutes with the size experiment). The screenshots below are JupyterLab 4.6.6 in Chrome, macOS 15.6.

![Section 3: the input scale computed by hand from the calibration range](screenshots/jupyter-03-calibration.png)

*(1) `(max − min) / 255` over the calibration inputs gives the scale the converter chose, 0.0187017, and its zero point, −57.*

![Section 5: the integer parameters inside the INT8 file](screenshots/jupyter-05-inside.png)

![Section 6: the INT8 inference computed with integers](screenshots/jupyter-06-int8-by-hand.png)

*What the Cortex-M4 computes. (1) The hidden layer: int32 accumulators, then rescaled codes; the clamp at the zero point is the ReLU. (2) The softmax codes by hand equal those of LiteRT. (3) The same on all 51 test windows: 0 LSB of difference.*

![Section 8: the size experiment](screenshots/jupyter-08-size-sweep.png)

![Section 9: FP32 and INT8 on the same test windows](screenshots/jupyter-09-fp32-int8.png)

![Section 10: the two saturated inputs](screenshots/jupyter-10-saturation.png)

*(1) Two quiet still windows: their input saturates at −128, the class stays right.*

![Section 11: the golden vectors](screenshots/jupyter-11-golden.png)

![Section 12: the firmware feature code on the workstation](screenshots/jupyter-12-cpp.png)

*(1) The largest relative error between C++ float32 and Python float64, 6.1 × 10⁻⁷, against a tolerance of 10⁻⁴. (2) The constant window has no energy: both sides recognize it and return zero features.*

## Expected output

| Quantity | Reference value |
| :---- | :---- |
| Operators | `FULLY_CONNECTED`, `FULLY_CONNECTED`, `SOFTMAX` |
| Size FP32 / INT8 | 2,012 / 2,136 bytes |
| Input INT8 | scale 0.0187017, zero point −57 |
| Output INT8 | scale 0.00390625 (1/256), zero point −128 |
| Accuracy on s05, FP32 / INT8 | 0.980 / 0.980, agreement 1.000 |
| Maximum score difference | 0.0090 (2.3 steps of 1/256) |
| Saturated input values | 2 |
| INT8 inference by hand vs LiteRT | 0 LSB on the 51 test windows |
| C++ features vs Python | largest relative error 6.1 × 10⁻⁷ (tolerance 10⁻⁴) |
| Golden vectors | 8 (6 test windows, a constant window, a 2 Hz sine) |
| INT8 model SHA-256 | `458f18b5d557253d9706be1cba0fa1bd954f7a0f6e3dd798a70e57a298c8c2b0` |

Conversion is deterministic: running the command twice gives byte-identical headers.

## Reference run status

| Part | Status |
| :---- | :---- |
| Conversion, comparison, golden vectors, headers | run on macOS 15.6, 3 December 2026 |
| C++ parity and integer inference by hand | run on macOS 15.6 (Apple clang) |
| Size experiment | run on macOS 15.6 |
| Notebook `03_int8_quantization.ipynb`, top to bottom | run on macOS 15.6 (nbconvert and JupyterLab 4.6.6) |
| The headers on the board | Lab 12 |
| Windows | not yet run |

## Troubleshooting

| Symptom | Fix |
| :---- | :---- |
| `the recordings in --data are not those of the features used in Lab 9-10` | Pass the recordings Lab 9–10 used, for example `--data datasets/motion-nano-v1` |
| `no valid recording of session s05 ... pass the dataset used` | Same fix: the folder of `--data` has no recording of the test session |
| `operators not registered in the firmware` | The model changed architecture: register the operator in `infer_nano.ino` and in `SUPPORTED_OPS` |
| `per-channel quantization is not supported` | Keep `_experimental_disable_per_channel_quantization_for_dense_layers` in `convert_int8` |
| The C++ test is skipped | Install a C++ compiler, and run step 1 first |
| You want to try a conversion without changing the firmware | Add `--no-headers`, or `--firmware <folder>` |

## Going further

- Calibrate on a quarter of `calibration_train.npy` and watch the input scale and the score difference change.
- In the notebook, change the window of section 6 and follow its codes layer by layer. Which hidden neurons does the ReLU switch off?
- Read the INT8 input codes of the two saturated test values in `golden_vectors.npz` or in section 10, and explain why the class did not change.

## Questions

1. Why does the calibration data come from training? What happens to an input beyond the INT8 bound?
2. Why check the INT8 input and output codes when the predicted class is already compared?
3. Why is the INT8 file larger than the FP32 one here, and when does it become smaller?
4. Why does `quantize_motion` recompute the features of the golden windows and compare them with `features.csv`?

<details>
<summary>Answers</summary>

1. The calibration sets the quantization ranges from the training data. Setting them with the test data would put information from the test into the quantized model before its evaluation. An input beyond the range is moved to the nearest bound, −128 or 127, so different values can end up with the same code. In the reference run, two very quiet still windows get −128 on their RMS input and stay `stationary`.
2. A centring, scaling or rounding error can change the INT8 codes while the winning class stays the same. Comparing the input and output codes separately helps locate a gap between the preprocessing and the inference. Lab 13 shows a release that keeps every class right but fails on these codes.
3. The FlatBuffer stores quantization parameters for the integer tensors. With 67 parameters, the added metadata costs more than the 168 bytes saved on weights and biases. The size experiment measures the crossover between 8 and 16 hidden neurons; at 64, INT8 is 28 % smaller.
4. The golden vectors are cut from raw recordings, the features from `features.csv`. Two recordings can carry the same name, `s05_stationary_t01`, and be different files: yours and the published one. If they differ, the board would be checked against windows the model was never tested on. Recomputing the features and comparing them closes that gap before any header is written.

</details>

## Key takeaways

- Full-integer INT8 is a contract with the runtime: integer tensors only, per-tensor scales for this library, and only the operators the firmware registers.
- FP32 and INT8 are compared on the same untouched test windows; the test data never repair a quantization result.
- Report file size separately from tensor arena use. The golden vectors check the numerical results before and after deployment.
