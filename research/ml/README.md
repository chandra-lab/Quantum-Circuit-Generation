# research/ml: circuit classification experiment

A small, offline PyTorch experiment that classifies synthetic quantum circuit specs into seven structural categories. It does not generate circuits, it is not wired into the app's generation workflow, and nothing here suggests PyTorch improves circuit generation.

> **Generalisation caveat.** The default dataset is small (700 specs), synthetic and rule-labelled. Results on it say nothing about real-world performance. Meaningful generalisation needs a larger, representative dataset, for example circuits written by people or proposed by language models and labelled independently. The CLI prints this note with every `generate-dataset`, `train` and `evaluate` run, and `metrics.json` stores it.

## Layout

```
research/ml/
  qcg_ml/          Python package (python -m qcg_ml)
    spec.py        gate allowlist, spec checks, circuit depth (no torch, no Qiskit)
    features.py    basic (default) and extended feature sets
    dataset.py     synthetic, rule-labelled dataset generator
    prep.py        stratified train/validation/test split, train-only scaler
    metrics.py     accuracy, macro and per-class precision/recall/F1, confusion matrix (NumPy)
    model.py       MLP and seeding (imports torch)
    train.py       training loop, checkpoints, run directory (imports torch)
    evaluate.py    rescoring a saved checkpoint (imports torch)
    cli.py         generate-dataset, features, train, evaluate
  configs/         default.json (basic features), extended.json, smoke.json
  data/            generated datasets (git-ignored apart from its README)
  runs/            one directory per run (git-ignored apart from its README)
  tests/           pytest
  Dockerfile       python:3.11-slim + CPU torch + numpy
  requirements.txt
```

The package depends only on torch and numpy. It never imports the backend, and `qcg_ml.spec`, `features`, `dataset`, `prep`, `metrics` and `cli` do not import torch. The web app does not import `qcg_ml`.

## Features

The default config uses the `basic` set: exactly these eight features, in this order.

| Feature | Definition |
| --- | --- |
| `num_qubits` | Size of the quantum register (`num_qubits`), whether or not every qubit is used |
| `hadamard_count` | Number of `h` gates |
| `pauli_x_count` | Number of `x` gates |
| `pauli_y_count` | Number of `y` gates |
| `pauli_z_count` | Number of `z` gates |
| `pauli_total` | `pauli_x_count + pauli_y_count + pauli_z_count`. The identity `i` is not counted |
| `cnot_count` | Number of `cx` gates. `cz` and `swap` are not counted |
| `depth` | Circuit depth, measurements and identity gates included (algorithm below) |

**Depth algorithm** (`qcg_ml.spec.circuit_depth`). Every qubit and every classical bit is a wire whose level starts at 0. Walk the gates, then the measurements, in list order. An operation's level is one more than the highest level among the wires it touches, and each of those wires moves to that level. A gate touches its qubits, and a measurement touches its qubit and its classical bit. The depth is the highest final level, or 0 for an empty circuit. This is the value Qiskit's `QuantumCircuit.depth()` gives for the circuit the app builds from the same spec. `tests/test_backend_parity.py` checks that on 420 generated specs plus hand-written edge cases, and it runs whenever `backend/` and its dependencies are importable.

For the app's reference circuits:

| Circuit | `num_qubits` | `hadamard_count` | `pauli_x/y/z_count` | `pauli_total` | `cnot_count` | `depth` |
| --- | --- | --- | --- | --- | --- | --- |
| Bell | 2 | 1 | 0 / 0 / 0 | 0 | 1 | 3 |
| GHZ (3 qubits, star) | 3 | 1 | 0 / 0 / 0 | 0 | 2 | 4 |
| Superposition | 1 | 1 | 0 / 0 / 0 | 0 | 0 | 2 |
| Bit flip | 1 | 0 | 1 / 0 / 0 | 1 | 0 | 2 |

The optional `extended` set (`configs/extended.json`, or `train --features extended`) is the basic set followed by the structural features from the first version of this classifier: `num_clbits`, `total_gates`, a count for each other gate (`count_cz count_i count_rx count_ry count_rz count_s count_swap count_t`), `single_qubit_gates`, `two_qubit_gates`, `parametric_gates`, `num_measurements`, `entangling_gates` (cx + cz), `entangling_pairs`, `largest_entangling_component`, `interaction_pairs`, `largest_interaction_component` (the same two over a graph that includes SWAP), `active_qubits` and `h_before_cx_control`. `python -m qcg_ml features --set extended` prints every definition, and each run saves its own feature set to `features.json`.

## Dataset

`generate-dataset` writes `data/circuits.jsonl` and `data/circuits.meta.json` (class counts, generator config, SHA-256). The default is 100 specs for each of seven categories, 700 in total, with seed 1234 (SHA-256 `29dc916d1a020376f41fcd91afbb43c606cdf76d531286f9295664821008f8bd`).

| Category | Construction |
| --- | --- |
| `superposition` | H on a random non-empty subset of qubits, sometimes followed by one z, s or t on one of those qubits |
| `bell` | H on a control and one CX to a target, with optional X on the target first and Z on the control after |
| `ghz` | H on a root, then CX gates in a star or a chain over 3 or more qubits |
| `basis_state` | X on a random non-empty subset, sometimes one Z |
| `rotation` | 3 to 12 rx/ry/rz gates with \|angle\| ≥ 0.1, at most one extra h/s/t, no two-qubit gates |
| `swap_permutation` | X on a non-empty subset, then 1 to 4 SWAPs |
| `random_mixed` | 6 to 16 gates from the full allowlist, always including a CX or CZ, a rotation, and one of h/y/s/t |

Qubit counts go up to 8 (at least 2 for two-qubit categories, 3 for GHZ). Up to 4 padding operations that leave the prepared state unchanged are inserted: an identity gate, or an adjacent `x x` or `z z` pair. Every qubit is measured. The label is the recipe that built the spec. Every spec passes `qcg_ml.spec.validate_spec`, and the parity test checks that the backend's `normalize_spec` accepts each one unchanged.

## Model, split and training

An MLP (8 → 64 → 64 → 7, ReLU, dropout 0.1) trained with cross-entropy and Adam (learning rate 1e-3, weight decay 1e-4, batch size 64). The split is stratified 70/15/15 by class, from a seeded permutation, so each split holds the same share of every class (70/15/15 specs per class by default). A standard scaler is fitted on the training split only. Validation runs after every epoch. The best checkpoint is chosen by validation macro F1, ties going to the lower validation loss, with early stopping after 10 epochs without improvement and at most 60 epochs. The test split is scored once, with the best checkpoint.

## Commands

With Docker (Windows Docker Desktop, Codespaces, Linux or macOS), from the repository root:

```bash
docker compose --profile research build research
docker compose --profile research run --rm research generate-dataset
docker compose --profile research run --rm research train
docker compose --profile research run --rm research train --config configs/extended.json
docker compose --profile research run --rm research evaluate --run-dir runs/<run-name>
docker compose --profile research run --rm research features --set extended
docker compose --profile research run --rm --entrypoint pytest research
```

`docker compose up --build` neither builds nor starts this service. The service mounts `research/ml/runs` and `research/ml/data` read-write and `research/ml/configs` read-only. It writes as uid:gid `1000:1000`. On Linux with another id, set `RESEARCH_UID=$(id -u) RESEARCH_GID=$(id -g)`. Rebuild after changing code under `research/ml/`.

Locally, from `research/ml/` (Python 3.11 or newer):

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt    # CPU torch from the official CPU index, numpy, pytest
python -m qcg_ml generate-dataset
python -m qcg_ml train                       # configs/default.json, basic features
python -m qcg_ml evaluate --run-dir runs/<run-name> [--checkpoint last] [--dataset data/other.jsonl]
pytest
```

Flags: `--seed` (sets the dataset, split and training seeds together), `--samples-per-class`, `--features`, `--epochs`, `--name`, `--run-dir`, `--runs-dir`, `--dataset`. Relative paths resolve against `research/ml/` (`/app` in the image).

## Outputs

Each run writes `runs/<name>-<UTC timestamp>/` (or `--run-dir`): `checkpoints/best.pt` and `last.pt`, `config.json`, `label_map.json`, `scaler.json`, `features.json`, `history.csv` (per-epoch train and validation loss, validation accuracy and macro F1), `metrics.json` (validation and test loss, accuracy, macro and per-class precision/recall/F1, confusion matrices), `confusion_matrix_{val,test}.csv` and `per_class_{val,test}.csv`. `evaluate` adds `evaluation_<checkpoint>.json` and its confusion matrix CSV. `loss_curve.png` is written only if matplotlib is installed; it is not in `requirements.txt`.

## Reproducibility

Python, NumPy and torch are seeded from the config, `torch.use_deterministic_algorithms(True)` is on, training uses one CPU thread, batches come from a seeded generator, and only the CPU device is accepted. A dataset file is reused only when its metadata matches the dataset config; otherwise it is regenerated. The tests pin the default dataset's digest and require two runs with one seed to give identical history and metrics. With torch 2.6.0+cpu in both, the default run below produced byte-identical `metrics.json` and `history.csv` in the Docker image (Python 3.11) and in a local venv (Python 3.12), and a rerun in the venv matched as well. Other torch versions or CPUs may differ in the last digits.

## Measured results

**A single run on a small synthetic dataset**: `configs/default.json` (basic features, seed 1234, torch 2.6.0+cpu), 490 training, 105 validation and 105 test specs (15 per class in each evaluation split). Early stopping ended training after 54 epochs; the best checkpoint is epoch 44.

| Split | n | Accuracy | Macro precision | Macro recall | Macro F1 | Loss |
| --- | --- | --- | --- | --- | --- | --- |
| Validation | 105 | 0.9143 | 0.9207 | 0.9143 | 0.9131 | 0.3943 |
| Test | 105 | 0.7714 | 0.7661 | 0.7714 | 0.7658 | 0.4966 |

Test per class (15 specs each):

| Class | Precision | Recall | F1 |
| --- | --- | --- | --- |
| superposition | 0.9375 | 1.0000 | 0.9677 |
| bell | 1.0000 | 0.9333 | 0.9655 |
| ghz | 0.9375 | 1.0000 | 0.9677 |
| basis_state | 0.6000 | 0.6000 | 0.6000 |
| rotation | 0.6316 | 0.8000 | 0.7059 |
| swap_permutation | 0.3333 | 0.2667 | 0.2963 |
| random_mixed | 0.9231 | 0.8000 | 0.8571 |

Most test errors are between `basis_state`, `swap_permutation` and `rotation`. The basic features cannot see SWAP, rotation, S or T gates except through `depth`, so a few X gates followed by SWAPs look like a basis state, and rotations look like an almost empty circuit. The 14-point gap between validation and test accuracy on 105 specs each shows how noisy a split this small is.

For comparison, also single runs: `configs/extended.json` (same data and seed, 29 features) scored 1.0000 test accuracy and macro F1 (n = 105) at epoch 60, because those features expose the generating rules almost directly. `configs/smoke.json` (30 specs per class, 5 epochs, seed 7) scored 0.5238 test accuracy and 0.4754 macro F1 (n = 42).

## Limitations

- The data is synthetic and the labels come from the generating rules. Nothing here measures performance on real circuits, language-model output, hardware or noise. Meaningful generalisation needs a larger, representative dataset.
- Each number above is one run with one seed. No variance across seeds, hyperparameter search or baseline model is reported.
- The basic features ignore gate order (apart from `depth`), angles, and every gate other than h, x, y, z and cx.
- With the extended features the categories are separable by hand-written rules, so a perfect score is the expected ceiling, not a finding.
- The classifier is not used by the app and is not a circuit generator.
- CPU only. No GPU dependencies.
