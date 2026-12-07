# Lab 11: Quantize and Optimize the Motion Classifier

## Objective

Read the actual model sizes, evaluate the frozen FP32 and INT8 models on the reserved session, and produce the headers and expected values that the Nano will replay.

## Architecture

![Training-only calibration and the frozen model lead to comparison, golden vectors, headers and C++ parity](figures/architecture.png)

## Requirements

- The Lab 9–10 architecture study and its `selection.json`.
- The same raw recordings used in Lab 7–8 and a host C++ compiler. [Installation](../tinyml-motion/docs/INSTALLATION.md)

## Procedure

Run commands from `tinyml-motion` after Lab 9–10. Keep the feature table and the raw recordings from the same run.

The notebook outputs and CLI refusals below were reproduced on macOS. The Arduino IDE images show the layout of the generated headers. [Earlier reference run](reference-run/README.md)

### 1. Open the notebook and locate the selected pair

```sh
uv run jupyter lab notebooks/03_int8_quantization.ipynb
```

Run the first cells to display the representative architectures and the selected artifact directory. Keep `DATA = "datasets/motion-nano-v1"` for the supplied captures, or point it to your own recordings.

### 2. Check calibration and size

Run **Inspect the deployment trade-off**. Read the number of training-only calibration windows, the INT8 tensor scale and zero point, and the operator list. The Nano resolver supports `FULLY_CONNECTED` and `SOFTMAX`. Compare the bars in bytes; a positive savings percentage means the INT8 file is smaller.

![Measured FP32 and INT8 file sizes](figures/redesign-model-sizes.png)

![The executed notebook shows the training-only calibration count, operators and INT8 input tensor](screenshots/current-calibration.png)

### 3. Evaluate the reserved session

Run **Open the reserved session and generate headers**. The first evaluation uses the frozen model pair. Check the 51-window count on the supplied data, the FP32/INT8 agreement and the maximum score difference. Then inspect the confusion matrix and the incorrect predictions table.

![INT8 confusion matrix on s05](figures/redesign-int8-confusion.png)

![The frozen pair agrees on all 51 reserved windows](screenshots/current-compare.png)

![The current notebook displays the confusion matrix and identifies the mistaken window](screenshots/current-predictions.png)

Compare `input_saturation` with the incorrect-prediction table. A value near an INT8 bound can still yield the correct classification.

### 4. Generate the same outputs from the CLI

The notebook runs this command for you. Use the CLI for automation or to reproduce the artifacts without opening JupyterLab.

```sh
uv run python -m aiot_motion.quantize_motion \
  --selection artifacts/architecture-study/selection.json \
  --data datasets/motion-nano-v1 --model-version motion-r1
```

If the command reports mismatched windows, check that `--data` points to the recordings that produced your feature table. A changed feature-table digest requires a new architecture study.

![Lab 11 rejects a different recording campaign with the same session IDs](screenshots/current-wrong-data.png)

### 5. Inspect the three headers

Open `firmware/infer_nano/model_params.h`, `model_data.h` and `golden.h` in the Arduino IDE or a text editor. Check the class order, model version and the eight replay windows. The expected classes are the INT8 runtime’s predictions. Two windows are synthetic checks.

![model_params.h in Arduino IDE 2.3.11](screenshots/arduino-model-params.png)

![model_data.h: the INT8 model as a C array](screenshots/arduino-model-data.png)

![golden.h: the golden vectors and their tolerances](screenshots/arduino-golden.png)

![The generated headers record the model digest, version, preprocessing values and replay count](screenshots/current-headers.png)

### 6. Run the host C++ replay

Run the final notebook cell, or add `--verify-cpp` to the CLI command in step 4. Match the window names and check the feature tolerances before compiling the board sketch. If the check reports a missing compiler or missing KissFFT sources, return to the [installation guide](../tinyml-motion/docs/INSTALLATION.md).

![The executed notebook reports all eight host C++ replay windows](screenshots/current-cpp.png)

Expect all eight window names to match. A feature outside tolerance stops the host check before deployment.

## Results

| Network | FP32 | INT8 | Size reduction | Validation agreement |
| :--- | ---: | ---: | ---: | ---: |
| 4–8–3 | 2,012 B | 2,136 B | −6.2% | 100% |
| 4–64–3 | 3,804 B | 2,752 B | 27.7% | 99.5% |
| 4–32–16–3 | 5,136 B | 3,464 B | 32.6% | 100% |

On the 51 reserved windows, the frozen models agreed on every class. Both classified one still window as a tap. The largest difference between their scores was 0.0090. This test session has historical reference results.

## Next Lab

Lab 12 builds `firmware/infer_nano/` with the generated headers. Its host tool reads the digest in the selected candidate’s `release_manifest.json`. [Continue to Lab 12](../ch12-nano-deployment/README.md)

## Troubleshooting

| Symptom | Check |
| :--- | :--- |
| `selection.json` is missing | Finish Lab 9–10 and check the `STUDY` directory used there. |
| A frozen input changed | Restore the table and model from the same run, or rerun the architecture study. |
| The golden windows differ from the table | Set `DATA` to the raw recordings that produced that table. |
| The C++ replay cannot compile | Install the host compiler and rerun the pinned workspace setup. |
| The converter reports an unsupported operator | Check the target operator list before editing or expanding the model. |

## Companion Repository

See the [complete Lab 11 implementation](https://github.com/wld-code/AIoTEngineeringLabs/tree/main/ch11-int8-quantization) and the [earlier reference run](reference-run/README.md).

## Earlier reference captures

<details>
<summary>Open the original screenshots</summary>

These captures document the earlier reference procedure. Compare current output against the images in the numbered steps.

![Section 3: the input scale computed by hand from the calibration range](screenshots/jupyter-03-calibration.png)

![Section 5: the integer parameters inside the INT8 file](screenshots/jupyter-05-inside.png)

![Section 8: the size experiment](screenshots/jupyter-08-size-sweep.png)

![FP32 and INT8 on the 51 windows of s05](screenshots/step-compare.png)

![Section 9: FP32 and INT8 on the same test windows](screenshots/jupyter-09-fp32-int8.png)

![Section 10: the two saturated inputs](screenshots/jupyter-10-saturation.png)

![quantize_motion on the reference model](screenshots/step-quantize.png)

![quantize_motion stops when the recordings are not those of Lab 9-10](screenshots/step-quantize-wrong-data.png)

![Section 11: the golden vectors](screenshots/jupyter-11-golden.png)

![The C++ parity test and the quantization tests pass](screenshots/step-cpp-parity.png)

![Section 12: the firmware feature code on the workstation](screenshots/jupyter-12-cpp.png)

![Section 6: the INT8 inference computed with integers](screenshots/jupyter-06-int8-by-hand.png)

</details>
