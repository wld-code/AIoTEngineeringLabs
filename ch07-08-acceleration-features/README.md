# Lab 7–8: From Raw Acceleration to Signal Features

## Objective

Record three tabletop gestures, check each trial, and turn the accepted acceleration windows into the feature table Lab 9–10 reads. Use the supplied recordings to run the same analysis without a board.

## Architecture

![Capture and quality checks or reference recordings feed windowing and feature extraction](figures/architecture.png)

## Requirements

- The shared workspace and a terminal. [Install TinyML motion](../tinyml-motion/docs/INSTALLATION.md)
- For capture, a Nano 33 BLE Sense (original or Rev2) and a micro-USB data cable.
- For the workstation path, the 15 recordings already in `datasets/motion-nano-v1/`.

## Procedure

Begin at the book repository root. Step 1 enters `tinyml-motion`; stay there for the remaining commands. Without a board, complete step 1 and continue at step 4 with the supplied dataset.

The screenshots below come from the earlier macOS reference run. The exact timings and resource counts depend on your build and board. [Reference run](reference-run/README.md)

### 1. Prepare the workspace

```sh
cd tinyml-motion
./scripts/setup.sh
uv run pytest -q
```

The setup installs Arduino CLI, the board core, the libraries, Python and Jupyter inside the workspace, at pinned versions. It runs once for all five labs.

![End of setup.sh: Arduino CLI 1.5.1, core arduino:mbed_nano 4.6.0, Arduino_LSM9DS1 1.1.1, Arduino_BMI270_BMM150 1.2.4, Arduino_TensorFlowLite at commit 7948b85e, Python 3.12.7, TensorFlow 2.21.0, NumPy 2.5.5](screenshots/step-setup.png)

![The current workspace test suite passes on macOS](screenshots/current-tests.png)

This capture shows the full suite after model generation. A fresh setup can skip model-dependent checks until the corresponding labs have run.

### 2. Upload the capture firmware

Plug in the board and find its serial port. The tool marks it with `<- Arduino`.

```sh
uv run python -m aiot_motion.capture ports
```

![The Nano serial port appears in the current capture tool](screenshots/current-ports.png)

Compile the capture firmware, then upload it.

```sh
./scripts/compile.sh firmware/imu_capture
./scripts/upload.sh  firmware/imu_capture
```

![imu_capture compiled for the original board, 95,840 bytes of flash and 46,048 bytes of RAM, then written to the nRF52840 in 3.8 s](screenshots/step-flash.png)

These commands target the original board and its LSM9DS1 sensor. For a Rev2 and its BMI270, prefix both with `REV=rev2`. In the Arduino IDE, uncomment `#define NANO_REV2` at the top of `imu_capture.ino` instead.

```sh
uv run python -m aiot_motion.capture info
```

![The firmware answers INFO: imu_capture 0.2.0, original board, LSM9DS1, 119 Hz nominal](screenshots/step-info.png)

**Check:** the answer reads `firmware=imu_capture` and the right revision and sensor. The board announces 119 Hz (original) or 100 Hz (Rev2). Step 5 measures the real rate.

#### Inside the capture firmware

`firmware/imu_capture/imu_capture.ino` is 160 lines long. The board does three things: it answers commands, timestamps each sample, and sends it as one CSV line. The board computes no features; the computer does that in steps 5 to 7. Open the file in the Arduino IDE (*File → Open*) to follow along.

![imu_capture.ino in Arduino IDE 2.3.11, lines 1 to 41: the IMU selection line, the serial protocol and the meaning of seq and t_us](screenshots/arduino-capture-header.png)

1. **The board revision.** On an original Nano, leave this line commented out: the sketch uses the LSM9DS1 library. On a Rev2, uncomment it to switch to the BMI270. `REV=rev2` in the scripts does the same.
2. **The protocol.** The computer sends `INFO`, `START <recording_id>` or `STOP`. The board answers with a header line, then one `seq,t_us,ax_g,ay_g,az_g` line per sample, then `END … n=<samples>`.
3. **The contract of the two first columns.** `seq` counts the samples with no hole. `t_us` is the instant the **board** read the sample, not the instant the computer received it.

![Lines 81 to 121: handle_command, the START branch that resets seq and prints the CSV header, and the STOP branch](screenshots/arduino-capture-commands.png)

1. **`START`** is accepted only if the IMU started, no recording is running and the name is valid. Otherwise the board answers a line starting with `ERROR`.
2. **A new recording** stores its name, resets `seq` to 0 and sets `recording = true`.
3. **The header**: `BEGIN` with the same fields as `INFO`, then the column names. The computer copies these fields into the `.json` next to the CSV.
4. **`STOP`** prints `END recording_id=… n=…`. The computer checks that `n` equals the number of rows it received.

![Lines 121 to 161: setup starts the serial port and the IMU; loop reads a sample, timestamps it with micros() and prints one CSV line](screenshots/arduino-capture-loop.png)

1. **`setup()`** opens the serial port at 115,200 baud and starts the IMU. `imu_ok` remembers whether the sensor answered.
2. **One sample.** `loop()` returns at once if the sensor has no new sample. Otherwise `micros()` timestamps it on the board, and the first sample sets the time origin `t0_us`.
3. **One CSV line**: `seq`, `t_us = now − t0_us`, then the three axes in g with 5 decimals.
4. **`++seq`** advances after each row. A missing CSV row leaves a hole in `seq`. If the firmware misses an IMU reading before it can create a row, `seq` can stay consecutive while `t_us` shows a gap. Step 5 checks the timing.

### 3. Record the sessions

**What a session is.** A session is one independent acquisition context: one place on the table, one board orientation, one way of making the gestures. It holds one 20-second recording of each of the three gestures. Between two sessions, you move the board, turn it a quarter turn, and vary the sliding speed or the tapping strength a little.

**Why several sessions.** Windows cut from the same recording look alike and even share samples. To know whether a model recognizes a gesture or just the setup, Lab 9–10 tests it on a **complete session it never saw**:

| Sessions | Used for |
| :---- | :---- |
| `s01`, `s02`, `s03`, `s04` | training and validation (Lab 9–10) |
| `s05` | final test, looked at once (Lab 9–10), golden vectors (Lab 11) |

No window of `s05` ever enters training. Record five sessions to follow this split, or at least four and keep the last one for the test.

| Gesture | Label | Instruction |
| :---- | :---- | :---- |
| ![Board left still](figures/gesture-stationary.gif) | `stationary` | Lay the board flat and leave it still. |
| ![Board slid along the cable](figures/gesture-periodic.gif) | `periodic` | Slide the board along the cable, about one round trip per second. |
| ![Taps on the table](figures/gesture-impact.gif) | `impact` | Tap the table 10 cm from the board, once or twice per second. **Never hit the board.** |

```sh
uv run python -m aiot_motion.capture guided --session s01
```

Follow the prompts for one trial of each gesture.

1. It prints the plan: the three gestures in order, the duration, the folder where the files go, and the sessions already in your dataset with the gestures they still miss.
2. For each gesture, it shows `GESTURE 1/3`, `2/3`, `3/3`, the recording name (`s01_periodic_t01`) and the instruction. You press Enter, a countdown runs, and for a moving gesture it prints `START THE MOVEMENT NOW` two seconds before recording, so the movement is already established.
3. After 20 s it prints the quality verdict. Accept or reject a valid trial. The tool automatically rejects a trial that fails the quality check and offers the next trial number.
4. It ends with a summary: each gesture, accepted or rejected, its file path, the complete sessions so far, and the next command to run.

![Start of guided session s05: the plan lists s01 to s04 as complete, then GESTURE 1/3 stationary is recorded: 2,320 samples in 20.15 s, 115.09 Hz measured, no break, no gap, 17 gap-free windows, VALID, accepted](screenshots/step-guided-start.png)

*Start of the fifth session on the reference board (firmware 0.2.0, 3 December 2026): the plan, then the first gesture and its verdict.*

![End of guided session s05: periodic and impact VALID and accepted, then the summary: three gestures accepted, complete sessions s01 to s05](screenshots/step-guided-summary.png)

*End of the same session: gestures 2/3 and 3/3, then the summary. The five sessions are archived in [`reference-run/guided-2026-12-03/`](reference-run/guided-2026-12-03/).*

**Check before accepting a trial:**

- the verdict is `VALID`;
- you held the gesture for the whole recording;
- at least three 256-sample windows are free of gaps.

An accepted trial goes to `data/raw/<session>/`. A rejected trial is kept in `data/rejected/` and recorded with `valid=0` in `data/manifest.csv`, the register of all recordings. Nothing is deleted.

Repeat for the next sessions:

```sh
uv run python -m aiot_motion.capture guided --session s02
# ... up to s05
```

To redo a single gesture, use `record` with a trial number not yet used:

```sh
uv run python -m aiot_motion.capture record --session s02 --condition impact --trial 2
```

### 4. Read what was recorded

Each recording is a CSV file. The first rows of `s01_periodic_t01` in the reference dataset:

```csv
seq,t_us,ax_g,ay_g,az_g
0,0,-0.00061,0.00159,0.96570
1,8863,0.00110,-0.00208,0.96631
2,17174,0.02478,-0.02246,0.96545
3,26090,0.02380,-0.02063,0.96423
```

| Column | Meaning |
| :---- | :---- |
| `seq` | sample counter on the board, 0, 1, 2… A missing number means a lost sample |
| `t_us` | time the board read the sample, in µs since the first one. Taken on the board, not on the computer |
| `ax_g`, `ay_g`, `az_g` | acceleration on the three axes, in g (1 g ≈ 9.81 m/s²) |

Next to each CSV, a `.json` file keeps the firmware version, the board revision, the capture date and the full quality check.

![Acceleration measured for the three gestures](figures/signals-3-conditions.png)

*Session s01 of the reference dataset. The z axis is shifted by −1 g.*

**Observe.** Lying flat and still, the board reads about +1 g on z: gravity. Sliding makes the x axis oscillate, since x runs along the length of the board. Taps produce short spikes, mostly on z.

Set the dataset once in your shell. Use `data` for your captures or `datasets/motion-nano-v1` for the published recordings. If you accepted a retake, substitute its recording ID in the plot commands.

```sh
MOTION_DATA=data
# MOTION_DATA=datasets/motion-nano-v1
uv run python -m aiot_motion.plots signal s01_impact_t01 --data "$MOTION_DATA"
```

![One tapping recording: three axes, the 17 valid windows in green, and the four features of each window](figures/signal-features-impact.png)

### 5. Measure the sample rate

The rate is measured from the board's timestamps, never assumed.

```sh
uv run python -m aiot_motion.plots intervals s01_stationary_t01 --data "$MOTION_DATA"
```

![Histogram of the intervals between samples: median 8,436 µs, measured rate 116.24 Hz, no gap](figures/intervals-s01-stationary.png)

**Observe.** The board announces 119 Hz and delivers 116.2 Hz. The intervals form two clusters, near 8.4 and 8.9 ms: the firmware loop polls the sensor and does not land exactly on its clock. A *gap* is an interval longer than 1.5 times the median (dashed line). There is none here.

### 6. Cut the signal into windows

The windows hold **256 samples** and start every **128 samples**, so two neighbouring windows share half their samples. At 116 Hz a window lasts about 2.2 s and a new one starts every 1.1 s. A 20-second recording gives 17 windows.

![Sliding window over a sliding recording](figures/windowing.gif)

*Reference recording s01, `periodic`. The window moves by 128 samples at each frame.*

Each window gets its own rate from its own timestamps: `fs_win = (N − 1) / ((t_us[N−1] − t_us[0]) · 10⁻⁶)` Hz, with `N = 256`. A window is **invalid** if `seq` breaks, if `t_us` stops increasing, or if an interval exceeds 1.5 times the median of the window. Missing samples stay missing: nothing is interpolated.

The rate also sets the highest frequency the window can show without aliasing: half the rate, about 58 Hz. No filter applied after acquisition can undo aliasing.

### 7. Summarize each window with four features

The features use the x axis. The window is first **centred**: `c[n] = x[n] − mean(x)`, which removes gravity and the sensor offset.

| Feature | Formula | Unit | Physical meaning | What it shows here |
| :---- | :---- | :---- | :---- | :---- |
| `rms_g` | √(mean c²) | g | How much the signal varies around its mean | Sliding varies most, a still board least |
| `crest_factor` | max\|c\| / `rms_g` | none | How much the peaks stand out: impulsiveness | Taps: short peaks over a quiet background |
| `dominant_hz` | frequency of the highest PSD value between 0.5 and 10 Hz | Hz | The main repetition rate | Sliding: about 0.9 Hz, one round trip per second |
| `band_power_g2` | sum of the PSD between 0.5 and 10 Hz, times fs/N | g² | Signal energy inside that band | Sliding puts most of its energy there |

For the two frequency features, the centred window is weighted by a Hann window to soften its edges, then transformed with an FFT into a power spectral density (PSD) in g²/Hz. When `rms_g < 10⁻⁶ g`, the other three features are set to zero. The [data contract](../tinyml-motion/docs/DATA_CONTRACT.md#4-the-four-features) gives the exact definitions that Python and the board both compute.

Look at one window step by step:

```sh
uv run python -m aiot_motion.plots window s01_periodic_t01 --start 512 --data "$MOTION_DATA"
```

![One sliding window: raw ax, centred and Hann-weighted signal, and its spectrum with the dominant peak at 0.91 Hz](figures/window-steps-periodic.png)

![One tapping window: low RMS but a crest factor of 9.45](figures/window-steps-impact.png)

The values on three real windows of session s01:

| Window | `rms_g` | `crest_factor` | `dominant_hz` | `band_power_g2` |
| :---- | ----: | ----: | ----: | ----: |
| `s01_stationary_t01` @0 | 0.000763 | 3.05 | 9.54 | 1.25e-07 |
| `s01_periodic_t01` @512 | 0.0283 | 2.96 | 0.908 | 4.08e-04 |
| `s01_impact_t01` @1024 | 0.00436 | 9.45 | 7.72 | 5.97e-06 |

**Observe.**

- **Frequency steps.** The spectrum has one value every fs/N ≈ 0.454 Hz, so `dominant_hz` only takes the values 0.908, 1.362, 1.816 Hz and so on.
- **Still board.** The spectrum is flat noise, so its "dominant" frequency (9.54 Hz) is just the highest noise bin and means nothing on its own. Read it together with the RMS.

![Power spectral densities of the three gestures](figures/psd-3-conditions.png)

*Reference recordings. The grey band runs from 0.5 to 10 Hz; the dot marks the dominant frequency.*

The [spectrogram of the taps](figures/spectrogram-impact.png) shows each tap as a vertical stripe.

### 8. Explore the same steps in Jupyter

The notebook `01_acceleration_features.ipynb` replays steps 4 to 9 cell by cell, on the published recordings or on yours. It calls the same `aiot_motion` functions as the commands. Its feature cell recomputes the four features from the formulas above and checks they equal the reference implementation.

```sh
uv run jupyter lab notebooks/01_acceleration_features.ipynb
```

Run the cells in order with **Shift + Enter**. Set `DATA = "data"` in the first cell to use your own recordings. The last cells build `features.csv` by running the `build_features` command itself.

| Section | What you see |
| :---- | :---- |
| 1–2 | The first CSV rows and the three axes |
| 3 | The measured rate against the announced one, the interval histogram |
| 4 | The 17 windows of a recording, two neighbours and their 128 shared samples |
| 5 | Centring and the four features computed by hand, checked against `aiot_motion.features` |
| 6–7 | The spectrum of a window, then one window per gesture side by side |
| 8–10 | The full feature table, its distributions, and what Lab 9–10 receives |

![The executed notebook shows the selected recording and its first sample rows](screenshots/current-load.png)

*Section 1.* **1** The file read and the metadata saved by the capture tool. **2** The first rows: `t_us` grows by about 8,300 to 8,900 µs, `az_g` holds gravity, about 0.97 g.

![The feature values computed in the notebook match the shared implementation](screenshots/current-features.png)

*Section 5.* Compare the two columns. The notebook checks that the calculation matches the shared implementation.

![JupyterLab, section 6: raw window, centred and Hann-weighted window, and its PSD with the 0.5 to 10 Hz band and the dominant frequency at 0.91 Hz](screenshots/jupyter-06-spectrum.png)

*Section 6.* **1** The PSD is searched only in the grey 0.5–10 Hz band. Its highest bin, the red dot at 0.91 Hz, is `dominant_hz`: about one round trip per second.

![JupyterLab, section 9: box plots of the four features per gesture over the 255 valid windows, then the scatter plot coloured by gesture](screenshots/jupyter-09-distributions.png)

*Section 9.* The distributions of the whole dataset. `rms_g` and `band_power_g2` separate the three gestures. `dominant_hz` only means something for `periodic`.

*Screenshots: JupyterLab 4.6.6 in Chrome, macOS 15.6, notebook executed top to bottom on the published dataset `motion-nano-v1`.*

![The executed notebook shows the completed session-by-class counts](screenshots/current-export.png)

### 9. Build and check the feature table

```sh
uv run python -m aiot_motion.build_features --data "$MOTION_DATA"
```

![255 windows, all valid: 17 per session and gesture](screenshots/step-build-features.png)

**Check:** every session holds all three gestures. The window count depends on the measured rate, the real duration and the quality of each capture.

Plot the table:

```sh
uv run python -m aiot_motion.plots features
```

![Distribution of each feature per gesture, 255 valid windows](figures/features-boxes.png)

![The windows in two planes; colour is the gesture, marker shape the session](figures/features-scatter.png)

**Observe.** No single feature separates everything:

- `rms_g` separates the three gestures best, but some strong taps reach the sliding range.
- `crest_factor` sets taps apart from the two other gestures.
- `dominant_hz` sets sliding apart.

This overlap is why Lab 9–10 uses all four features together.

### 10. Exercise the quality checks

```sh
uv run pytest -q tests/test_recording.py tests/test_capture_protocol.py
```

![The quality-check and protocol tests: 17 passed](screenshots/step-quality-tests.png)

These tests inject faults that are hard to see on a plot:

- dropped and duplicated samples;
- swapped timestamps;
- NaN values and saturation;
- lines lost between the board and the computer;
- a missing `END`;
- a firmware error.

One test runs a complete guided session against a simulated board. With the board, also query the firmware while the serial monitor holds the port. Then close the monitor and check that `capture info` answers again.

## Results

| Output | Reference value |
| :---- | :---- |
| Windows in `features.csv` | 255, all valid (5 sessions × 3 gestures × 17) |
| Measured rate | 116.2 Hz on the original board (119 Hz announced) |
| Median `rms_g`: stationary / impact / periodic | 0.000645 / 0.004083 / 0.06284 g |
| Median `crest_factor`: periodic / stationary / impact | 2.918 / 3.217 / 6.037 |
| Median `dominant_hz`, periodic | 0.908 Hz |

The full table is in [`reference-run/quality_report.md`](reference-run/quality_report.md).

### Handed to Lab 9–10: the data contract

| Artifact | Content | Used by |
| :---- | :---- | :---- |
| `results/lab07-08/features.csv` | one row per window, valid and invalid | Lab 9–10 (training and test), Lab 11 (FP32/INT8 comparison) |
| `results/lab07-08/quality_report.md` | rate, gaps and windows per recording; median features | you, before training |
| `data/manifest.csv` + `data/raw/` (or `datasets/motion-nano-v1/`) | the raw recordings | Lab 11 (golden vectors from session `s05`) |
| [`DATA_CONTRACT.md`](../tinyml-motion/docs/DATA_CONTRACT.md) | window, axis, band and feature definitions | Lab 12 (same features in C++ on the Nano) |

The columns of `features.csv`:

| Columns | Meaning |
| :---- | :---- |
| `recording_id`, `session_id`, `condition` | where the window comes from; `condition` is the label |
| `source`, `board_revision` | `hardware` or `simulated`; `original` or `rev2` |
| `start`, `end`, `t_start_us` | position of the window in its recording |
| `valid`, `reason` | validity flag, and the reason when invalid (`gap`, `seq_not_consecutive`, ...) |
| `fs_win_hz` | rate measured on this window |
| `rms_g`, `crest_factor`, `dominant_hz`, `band_power_g2` | the four features, empty when the window is invalid |
| `rms_zero`, `ambiguous_peak` | flags: zero RMS, or two spectral peaks of almost equal height |

Three real rows (the windows of step 7):

```csv
recording_id,session_id,condition,source,board_revision,start,end,t_start_us,valid,reason,fs_win_hz,rms_g,crest_factor,dominant_hz,band_power_g2,rms_zero,ambiguous_peak
s01_stationary_t01,s01,stationary,hardware,original,0,256,0,True,,116.299805,0.000762696552,3.05105778,9.54021841,1.25473727e-07,False,False
s01_periodic_t01,s01,periodic,hardware,original,512,768,4403987,True,,116.257599,0.0282804555,2.96343269,0.908262496,0.000408134721,False,False
s01_impact_t01,s01,impact,hardware,original,1024,1280,8810354,True,,116.222787,0.0043632407,9.45032954,7.71791943,5.97181868e-06,False,False
```

Changing any definition (window, axis, band, feature) means redoing the features, the training, the quantization and the board replay.

## Reference runs

| Step | Run for this README |
| :---- | :---- |
| 1, 4 to 10 | On the workstation, macOS 15.6, 3 December 2026: 49 automated tests, notebook run top to bottom, every figure regenerated from the reference dataset |
| 2 | On an original Nano 33 BLE Sense, firmware `imu_capture 0.2.0` compiled, uploaded and queried with `INFO`, 3 December 2026 |
| 3 | Five complete guided sessions, s01 to s05, on an original Nano 33 BLE Sense with firmware 0.2.0, 3 December 2026: 15 trials, all VALID, 115.09 to 115.30 Hz, 255 gap-free windows ([recordings and quality report](reference-run/guided-2026-12-03/)). The published dataset `motion-nano-v1`, used for the numbers in this README, was recorded on 23 November 2026 with firmware 0.1.0 |
| Windows | Not yet run for this version of the lab |

## Troubleshooting

| Symptom | Fix |
| :---- | :---- |
| No port marked `<- Arduino` | Use a data cable, not a charge-only one; try another USB port |
| `cannot open ... Is the port already open` | Close the serial monitor, the IDE, Jupyter or any program holding the port |
| `no 'INFO' answer` | The capture firmware is not on the board: upload it again (step 2) |
| `ERROR imu_begin: LSM9DS1 not found` | The board is a Rev2: compile and upload with `REV=rev2` |
| Verdict `INVALID` with lost samples | The computer read too slowly: close heavy programs, record again |
| `already exists in data/manifest.csv` | That trial number is taken: pass `--trial` with the next number |
| A session misses a gesture in the table | A trial was rejected: record it again with `capture record` |
| `recording ... not found in data/raw` | No board: add `--data datasets/motion-nano-v1` |
| The notebook stops in its first cell | Start Jupyter from `tinyml-motion` with `uv run jupyter lab` |

## Going further

- Record a sixth session on another table, or have someone else make the gestures, and check how the feature medians move.
- Compute the four features on `ay_g` instead of `ax_g` (`F.extract(df, axis="ay_g")` in the notebook) and see which gesture becomes harder to recognize.
- Lower the band to 0.5–5 Hz in a copy of `features.py` and compare `dominant_hz` for the taps. Any change of contract must then be carried to the firmware.

## Next Lab

Keep `results/lab07-08/features.csv` and the raw dataset together. [Continue to Lab 9–10](../ch09-10-motion-classifier/README.md).

## Companion Repository

[Capture firmware, recordings, notebook and full procedure](https://github.com/wld-code/AIoTEngineeringLabs/tree/main/ch07-08-acceleration-features)

The redesign validation adds a 12-second bench capture on the original Nano. It stays outside the dataset used for training. [Bench evidence](redesign-run/)

## Earlier reference captures

<details>
<summary>Open the original screenshots</summary>

These captures document the earlier reference procedure. Compare current output against the images in the numbered steps.

![uv run pytest -q: 49 passed](screenshots/step-tests.png)

![The Nano appears as /dev/cu.usbmodem31101 on macOS, marked as an Arduino board](screenshots/step-ports.png)

![JupyterLab, section 1: the path of the recording, its metadata (hardware, imu_capture, original, LSM9DS1, 119 Hz) and its first eight rows](screenshots/jupyter-01-load.png)

![JupyterLab, section 5: the four features computed from the contract formulas, the assert against F.compute, and the two identical columns](screenshots/jupyter-05-features.png)

</details>
