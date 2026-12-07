# Data and model contract

**Version 0.3.** This document defines exactly what Python and the board must compute. Python (`src/aiot_motion/features.py`) and the firmware (`firmware/infer_nano/features.h`) both implement it. Changing any definition means redoing the features, the training, the quantization and the board replay.

## 1. Raw recording

One CSV file per recording:

```csv
seq,t_us,ax_g,ay_g,az_g
```

*(Format only; the real values are in `datasets/motion-nano-v1/raw/`.)*

| Column | Meaning |
| :---- | :---- |
| `seq` | sample number, increasing, without duplicates |
| `t_us` | instant of the sample on the board (µs) |
| `ax_g`, `ay_g`, `az_g` | acceleration (g) |

The sample rate is **measured** from `seq` and `t_us`, never assumed. A lost sample is never interpolated: the recording or the window is marked invalid.

`manifest.csv`: `recording_id,session_id,condition,trial,board_revision,board_id,source,requested_fs_hz,measured_fs_hz,valid,notes`. `source` is `hardware` or `simulated`. No personal data (name, voice, durable identifier) is recorded.

## 2. Classes and protocol

Three classes, in this order: `stationary`, `periodic`, `impact`. Every session contains all three. Between two sessions, the board is moved and the gestures vary a little.

- `stationary`: the board lies on the table, nobody touches it.
- `periodic`: slide the board along the cable, about one round trip per second.
- `impact`: tap the table next to the board, once or twice per second, **for the whole recording**; never hit the board.

## 3. Windows

- Native sensor rate, with no register tuning: 119 Hz announced on the original board (≈ 116 Hz measured), 100 Hz announced on the Rev2 (not measured).
- Window of **N = 256** samples, hop of **128** (50 % overlap).
- Sample rate of each window, computed the same way in Python and in C++:
  `fs_win = (N − 1) / ((t_us[N−1] − t_us[0]) · 10⁻⁶)` Hz.
- A window is **valid** if `seq` is consecutive, `t_us` strictly increasing, and no interval exceeds 1.5 times the median interval of the window.
- A model is trained for one board revision. Moving to the other revision must be measured.

## 4. The four features

On the `ax_g` axis of a valid window, x[n] in g, n = 0 … 255, fs = fs_win.

1. Centring: `c[n] = x[n] − mean(x)`.
2. `rms_g = √(mean(c²))` (g).
3. `crest_factor = max|c| / rms_g`. **If `rms_g < 10⁻⁶ g`**, then `crest_factor = dominant_hz = band_power_g2 = 0` (no NaN).
4. Power spectral density, one segment, periodic Hann window `w[n] = 0.5 − 0.5·cos(2πn/N)`:
   `X[k] = Σ c[n]·w[n]·e^(−2iπkn/N)`, then `P[k] = a_k·|X[k]|² / (fs·Σw²)` in g²/Hz, with `a_k = 1` for k = 0 and k = N/2, `a_k = 2` otherwise. Frequencies: `f[k] = k·fs/N`.
   This is equivalent to `scipy.signal.welch(c, fs, window="hann", nperseg=N, scaling="density")`; a test checks it to 10⁻¹².
5. Band `B = {k : 0.5 Hz ≤ f[k] ≤ 10 Hz}`.
6. `dominant_hz = f[argmax P[k]]` over B; on a tie, the smallest index.
7. `band_power_g2 = Σ P[k] · fs/N` over B (g²).

**Why 10⁻⁶ g (v0.3)?** The v0.2 threshold (10⁻⁹ g) was below the float32 rounding residue: on a constant window, C++ found 7·10⁻⁹ g and Python 0. 10⁻⁶ g stays 100 times below the resolution of the LSM9DS1.

On the board, the FFT is the **kissfft** shipped with the official `Arduino_TensorFlowLite` library, compiled in float32.

## 5. Network inputs

Fitted **on the training set only** and stored in `preprocessing.json`:

1. `log10(rms_g + 10⁻⁶)`, `crest_factor`, `dominant_hz`, `log10(band_power_g2 + 10⁻¹²)`;
2. then standardization: (value − mean) / standard deviation of the training set.

## 6. Training and evaluation

- Split **by session**, before any normalization, calibration or model selection. The windows of one session stay together.
- Model choice by leave-one-session-out cross-validation on the training sessions.
- One test session, looked at **once**, at the end. Reference run: s01 to s04 for training, s05 for the test.
- Mandatory comparison with the majority class and a logistic regression.

## 7. Exported files

| File | Content |
| :---- | :---- |
| `features.csv` | one row per window |
| `metrics.json`, `test_predictions.csv` | scores and predictions |
| `model_fp32.tflite`, `model_int8.tflite` | the model |
| `preprocessing.json`, `labels.json` | inputs and class order |
| `calibration_train.npy` | INT8 calibration data, from the training set only |
| `golden_vectors.npz` | raw windows, features, int8 codes and expected scores |
| `release_manifest.json` | versions, targets and SHA-256 digests |

## 8. Board / Python tolerances

Set before the board test (Lab 12):

| Quantity | Tolerance |
| :---- | :---- |
| `rms_g`, `crest_factor`, `band_power_g2` | 10⁻⁴ relative |
| `dominant_hz` | 1 frequency bin |
| int8 input codes | 1 step |
| int8 output codes | 2 steps |
| predicted class | identical |

The INT8 outputs of LiteRT (workstation) and TFLM (board) can differ by a few steps, hence the output tolerance. The replay on the board has the last word.
