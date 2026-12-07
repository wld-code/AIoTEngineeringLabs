# Lab 9–10 reference run

Output of `train_motion --test-session s05` on the features of the reference dataset, macOS 15.6, Python 3.12.7, TensorFlow 2.21.0, seed 2027, L2 0.03, 3 December 2026.

| File | Content |
| :---- | :---- |
| `metrics.json` | Cross-validation per fold (training and validation scores), the fit check, and test scores of the three models, with the confusion matrices |
| `history.json` | Training and validation cross-entropy of every epoch, per fold and for the final training |
| `l2_sweep.csv` | Cross-validated scores for seven L2 strengths (`tools/make_figures.py`) |
| `labels.json` | Class order of the three outputs |
| `test_predictions.csv` | The 51 test windows of s05 with the network scores |
| `preprocessing.json` | Input order, log constants, mean and standard deviation fitted on s01 to s04 |
| `training_config.json` | Architecture, seed, epochs, sessions, versions |
