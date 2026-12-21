# Runs

`python -m qcg_ml train` writes one directory per run here, named `<config name>-<UTC timestamp>` unless `--run-dir` is given. Everything in this folder except this file is git-ignored. The `research` Compose service bind-mounts this folder at `/app/runs`.

Each run contains:

- `config.json`: every hyperparameter used, reloadable with `--config`
- `checkpoints/best.pt` (best validation epoch) and `checkpoints/last.pt`
- `scaler.json`: feature names, means and scales, fitted on the training split only
- `label_map.json`, `features.json` (the run's feature set with definitions)
- `history.csv`: per-epoch train/validation loss, validation accuracy and macro F1. `loss_curve.png` is added when matplotlib is installed
- `metrics.json`: validation and test loss, accuracy, macro and per-class precision/recall/F1, confusion matrices, and the generalisation caveat
- `confusion_matrix_{val,test}.csv`, `per_class_{val,test}.csv`
- `evaluation_<checkpoint>.json` and `evaluation_<checkpoint>_confusion_matrix.csv`, written by `python -m qcg_ml evaluate`
