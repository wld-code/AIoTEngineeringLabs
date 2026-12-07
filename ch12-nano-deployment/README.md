# Lab 12: Deploy and Run TinyML on the Nano

## Objective

Flash the model generated in Lab 11, verify the on-device results against the golden vectors, then run live classification and measure what the firmware uses.

## Architecture

![Live and golden windows share the feature extraction, preprocessing and INT8 inference path](figures/embedded-chain.png)

## Requirements

- Nano 33 BLE Sense, original or Rev2, with a micro-USB data cable.
- The Lab 11 firmware headers and selected candidate’s manifest.
- The pinned Arduino toolchain. [Installation](../tinyml-motion/docs/INSTALLATION.md)

## Procedure

Run every command from `tinyml-motion`, after Lab 11. The replay capture uses the current macOS run. The Arduino IDE, flash and labelled gesture screenshots come from the earlier reference run. The exact timings and resource counts depend on your build and board. [Reference run](reference-run/README.md)

 Close any serial monitor before running `aiot_motion.board`: the port can be open only once.

### 1. Read the firmware

Open `firmware/infer_nano/infer_nano.ino` in the Arduino IDE. Start with the arena, the operator resolver and the call that allocates the tensors.

![Arduino IDE: (1) the 4,096-byte tensor arena, (2) the buffer reserved for it, (3) a resolver with only the two operators of the model, (4) AllocateTensors, which fails if the arena is too small](screenshots/arduino-arena.png)

1. `kArenaSize`: the memory TensorFlow Lite Micro may use for the tensors of the network.
2. `tensor_arena`: that memory, reserved at compile time, so it counts in the static RAM the compiler prints.
3. The resolver registers `FullyConnected` and `Softmax`. If the model needs an unregistered operator, the runtime reports the failure during tensor allocation.
4. `AllocateTensors()` places every tensor in the arena. If the arena is too small, the board prints `ERROR init=AllocateTensors` and never classifies.

![Arduino IDE: (1) float to int8 with the input scale and zero point, (2) the four features and their log10, (3) standardization and quantization of each input, (4) the network, (5) int8 scores back to probabilities](screenshots/arduino-classify.png)

`classify()` is the whole chain of the previous labs in 25 lines: the Lab 7–8 features (2), the Lab 9–10 preprocessing (3), the Lab 11 quantization (1, 3), the network (4) and the output dequantization (5). `feat_us` times steps 2–3; `invoke_us` times step 4.

![Arduino IDE: (1) each new sample goes into a 256-sample ring buffer, (2) a decision every 128 samples, (3) a window with a gap or a non-increasing time is skipped, (4) classification, (5) the printed line, with "(uncertain)" below 0.6](screenshots/arduino-live.png)

### 2. Compile and upload

```sh
./scripts/compile.sh firmware/infer_nano
./scripts/upload.sh  firmware/infer_nano
```

![infer_nano compiled for the original board, 184,136 bytes of flash and 61,792 bytes of static RAM, then uploaded](screenshots/step-flash.png)

For a Rev2, prefix both commands with `REV=rev2`. In the Arduino IDE, uncomment `#define NANO_REV2` at the top of `infer_nano.ino` instead. The original board uses `Arduino_LSM9DS1` and the Rev2 `Arduino_BMI270_BMM150`.

| Sketch | Board | Flash | Static RAM |
| :---- | :---- | :---- | :---- |
| `infer_nano` | original | 184,136 bytes (18 %) | 61,792 bytes (23 %) |
| `infer_nano` | Rev2 | 205,096 bytes (20 %) | 62,448 bytes (23 %) |

These figures come from the reference build. The runtime embeds some source paths in diagnostic strings, so the flash total can vary with the workspace path.

Static RAM includes the 4,096-byte arena. The model itself, 2,136 bytes, sits in flash. The Rev2 build is about 21 KB larger because of the BMI270 library.

### 3. Replay the golden vectors on the board

Set `MODEL` to the artifact directory listed in Lab 11’s `selection.json`. The command below uses the selected model for the published dataset.

```sh
MODEL=artifacts/architecture-study/candidates/4-8-3
uv run python -m aiot_motion.board replay --manifest "$MODEL/release_manifest.json"
```

![The original Nano passes all eight vectors for motion-r1 and reports the matching digest](screenshots/current-replay.png)

The command sends `R`. The board prints its header, then runs the embedded chain on six windows of the held-out session (`s05` in the reference run) and two synthetic windows, a constant one and a 2 Hz sine. For each window, compare:

| Column | Meaning | Tolerance ([data contract](../tinyml-motion/docs/DATA_CONTRACT.md#8-board--python-tolerances)) |
| :---- | :---- | :---- |
| `features` | the four features against Python | relative error |
| `xq` | the four INT8 input codes against Python | 1 LSB |
| `yq` | the three INT8 output codes against LiteRT | 2 LSB |
| `class` | the predicted class against the expected one | identical |

Expect `replay: 8/8 OK, status OK` and `same model`. The command exits with code 0 only then. The board also replays at startup.

The last line compares the `model_sha256` the board prints with `model_int8_sha256` in `$MODEL/release_manifest.json`. `DIFFERENT MODEL` means the firmware was compiled before the last Lab 11 run: compile and upload again.

If the input codes differ, look at the features and the preprocessing. If only the output codes differ, look at the model or the TensorFlow Lite Micro version.

### 4. Classify the three gestures live

Run one command per gesture after replay passes. Each command checks replay and the model digest again. Start the gesture when live mode begins. Each run lasts 20 s. The original board gave 17 decisions in the reference run, about one every 1.1 s. The count depends on the sample rate and the number of valid windows.

```sh
uv run python -m aiot_motion.board live --manifest "$MODEL/release_manifest.json" --gesture stationary --seconds 20
uv run python -m aiot_motion.board live --manifest "$MODEL/release_manifest.json" --gesture periodic   --seconds 20
uv run python -m aiot_motion.board live --manifest "$MODEL/release_manifest.json" --gesture impact     --seconds 20
```

Repeat the [Lab 7–8 gestures](../ch07-08-acceleration-features/README.md#3-record-the-sessions): leave the board flat and untouched, slide it along the cable, or tap the table beside it with the strength used during capture. **Never hit the board.** `--gesture` only labels the log and the summary; the board does not know it.

Each run is saved in `results/lab12/`. Read the saved logs again at any time, without the board:

```sh
uv run python -m aiot_motion.board summary results/lab12/live-*.txt
```

![Current 12-second Nano live probe showing live predictions and timing, with no gesture label](screenshots/current-live-probe.png)

The probe above verifies the current live path and timings. Read the labelled reference run below to compare the three gestures.

![Summary of the three reference runs (stationary 16/17, periodic 17/17, impact 17/17 with 4 uncertain) and the first lines of the impact log](screenshots/step-live.png)

![Measured live scores and RMS of every window for the three gestures](figures/live-scores.png)

| Gesture | Correct | Uncertain | Mean best score | What the log shows |
| :---- | :---- | :---- | :---- | :---- |
| stationary | 16/17 | 1 | 0.87 | The miss is the **first** window, rms 0.0028 g, which then decays to 0.0005 g. It covers the 2.2 s after Enter: most likely the desk still shaking from the keyboard. Training still windows never exceed 0.0013 g. |
| periodic | 17/17 | 0 | 0.98 | dom = 1.35 Hz in every window. The slides were stronger than in training (rms 0.20–0.27 g against at most 0.13 g), and the model still holds. |
| impact | 17/17 | 4 | 0.66 | The class is right, but the scores are low: crest 3.6–5.5 against a training mean of 6.5. Two windows show dom = 2.70 Hz, the tapping rhythm, which pushes the periodic score up to 0.36. |

The bottom row of the figure explains the low scores. The model is sure when a window falls inside the RMS range of its training class, and hesitates at the edge between two classes. Still and tap overlap between 0.0013 and 0.0016 g: a light vibration on the desk is already halfway to a tap.

### 5. Measure the resources and check the version

| Resource | Measured | Budget |
| :---- | :---- | :---- |
| Features (`feat_us`) | 613–667 µs per window (173 µs for the constant window, whose FFT is skipped) | one decision every 128 / 115.3 Hz = 1.11 s |
| Inference (`invoke_us`) | 107–153 µs per window | same |
| Arena (`arena_used`) | 788 of 4,096 bytes | static RAM |

Features and inference together take under 0.1 % of the time between two decisions. The FFT costs five times more than the network.

To see what happens when the arena is too small, copy `firmware/infer_nano/` to a separate directory, keeping the folder name `infer_nano`. Set `kArenaSize` to 512 in the copy, then pass the copied folder to the compile and upload commands in step 2. On the reference board, the static RAM drops by 3,584 bytes and the board prints `ERROR init=AllocateTensors`. Before Lab 13, compile and upload the original `firmware/infer_nano` again and rerun the replay. Both compilations write to the same build directory for the chosen revision. [Arena failure log](reference-run/arena-512-2026-12-03.txt)

If an upload fails, close any serial monitor and double-press RESET quickly. The orange LED pulses while the board waits for a program. Run `./scripts/upload.sh firmware/infer_nano` again, with `REV=rev2` in front if needed.

## Results

The redesigned `motion-r1` build used 184,176 bytes of flash and 61,808 bytes of static RAM on the original Nano. Its replay passed 8/8. The detailed table below uses the earlier three-gesture reference run. [Redesign logs](redesign-run/)

| Check | Reference value |
| :---- | :---- |
| Replay | `8/8 OK`, 0 LSB on inputs and outputs, `status OK` |
| Model in the December 3 captures | `motion-v1`, 2,136 bytes, SHA-256 `458f18b5…c8c2b0`, `same model` |
| Arena | 788 of 4,096 bytes |
| Feature time | 613–667 µs per window |
| Inference time | 107–153 µs per window |
| Live, 20 s per gesture | stationary 16/17, periodic 17/17, impact 17/17 (4 uncertain) |
| Arena of 512 bytes | `ERROR init=AllocateTensors` |

Require a passing replay within the tolerances in step 3 and an exact SHA-256 match with your Lab 11 artifact.

## Reference runs

| Part | Status |
| :---- | :---- |
| Compile, original board and Rev2 | run on macOS 15.6, 3 December 2026 |
| Upload, replay 8/8, SHA-256 check | run on an original Nano 33 BLE Sense ([log](reference-run/replay-2026-12-03.txt)) |
| Live, three gestures | run on the same board, gestures by a person, 3 December 2026 ([stationary](reference-run/live-stationary-2026-12-03.txt), [periodic](reference-run/live-periodic-2026-12-03.txt), [impact](reference-run/live-impact-2026-12-03.txt)) |
| Arena of 512 bytes | run on the same board ([log](reference-run/arena-512-2026-12-03.txt)) |
| Rev2 board | compiled only; no Rev2 board was run |
| Windows | not yet run |

## Troubleshooting

| Symptom | Fix |
| :---- | :---- |
| `status FAIL` | Recompile after Lab 11, so the firmware matches its headers; if it persists, look at which column says `MISMATCH` |
| `DIFFERENT MODEL` | The board runs an older model: compile and upload again |
| `replay: 2/2` | `golden.h` holds only the synthetic windows: run Lab 11 step 1 again with the right `--data` |
| `ERROR init=AllocateTensors` | The arena is too small for the model: raise `kArenaSize` |
| `ERROR imu_begin: LSM9DS1 not found` | The board is a Rev2: compile and upload with `REV=rev2` |
| `cannot open /dev/...` | A serial monitor or the IDE holds the port: close it |
| `LIVE invalid_window (gap or non-increasing time)` | The sensor loop was blocked; frequent occurrences mean the serial output is too slow |
| Upload fails or the port disappears | Close the monitor, double-press RESET, upload again |

## Going further

- Lower `kMinConfidence` to 0.4 and make a gesture absent from training, such as shaking the board in the air. How often does the board claim a class it has never learned?
- Run the stationary command while typing on the same desk. How many windows does the board call `impact`?
- Find the smallest `kArenaSize` that still works, knowing the model needs 788 bytes.

## Next Lab

Keep the compiled binary, the Lab 11 artifacts and the board logs. Lab 13 bundles these as the confirmed reference release. [Continue to Lab 13](../ch13-edge-model-update/README.md)

## Companion Repository

See the [complete Lab 12 implementation](https://github.com/wld-code/AIoTEngineeringLabs/tree/main/ch12-nano-deployment) and the [three-gesture logs](reference-run/README.md).

For an optional local dashboard from a saved live run:

```sh
uv run python -m aiot_motion.board dashboard "$(ls -t results/lab12/live-*.txt | head -n 1)"
```

Open `results/lab12/dashboard.html` to inspect predictions, scores, logged features and timings.

## Earlier reference captures

<details>
<summary>Open the original screenshots</summary>

These captures document the earlier reference procedure. Compare current output against the images in the numbered steps.

![The board header (firmware, model, arena 788 of 4,096 bytes) and the replay of the 8 golden windows: features OK, 0 LSB on the INT8 inputs and outputs, 8/8 OK, and the model SHA-256 on the board equal to the Lab 11 one](screenshots/step-replay.png)

</details>
