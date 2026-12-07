# Lab 11 reference run

Output of `quantize_motion --data datasets/motion-nano-v1` on the Lab 9–10 reference model (4-8-3, L2 0.03), macOS 15.6, Python 3.12.7, TensorFlow 2.21.0, 3 December 2026.

| File | Content |
| :---- | :---- |
| `comparison.json` | FP32 against INT8 on the 51 windows of s05: sizes, accuracies, agreement, maximum score difference, saturated inputs |
| `release_manifest.json` | SHA-256 of both models, INT8 input and output parameters, tolerances, target board and runtime |
| `size_sweep.csv` | FP32 and INT8 file sizes and cross-validated macro-F1 for 4 to 64 hidden neurons (`tools/make_figures.py`) |

The INT8 model SHA-256, `458f18b5d557253d9706be1cba0fa1bd954f7a0f6e3dd798a70e57a298c8c2b0`, is the one the board must announce in Lab 12.
