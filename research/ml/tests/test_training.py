"""Tiny training runs: artifacts are written, evaluation reloads them, reruns are identical."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("torch")

import torch  # noqa: E402

from qcg_ml import GENERALISATION_CAVEAT  # noqa: E402
from qcg_ml.cli import main as cli_main  # noqa: E402
from qcg_ml.config import config_from_dict  # noqa: E402
from qcg_ml.evaluate import evaluate_run  # noqa: E402
from qcg_ml.features import feature_names  # noqa: E402
from qcg_ml.train import run_training  # noqa: E402


def _tiny_config(tmp_path, feature_set="basic"):
    return config_from_dict(
        {
            "name": "test",
            "runs_dir": str(tmp_path / "runs"),
            "dataset": {"seed": 21, "samples_per_class": 15, "path": str(tmp_path / "data" / "tiny.jsonl")},
            "features": {"set": feature_set},
            "split": {"seed": 21, "train": 0.6, "val": 0.2, "test": 0.2},
            "model": {"hidden_sizes": [16], "dropout": 0.1},
            "train": {"seed": 21, "epochs": 4, "batch_size": 16, "learning_rate": 0.01, "early_stopping_patience": 0},
        }
    )


def test_tiny_training_run_writes_checkpoint_and_metrics(tmp_path):
    run_dir = tmp_path / "run"
    result = run_training(_tiny_config(tmp_path), run_dir=run_dir, verbose=False)

    assert result["epochs_run"] == 4
    for name in (
        "checkpoints/best.pt",
        "checkpoints/last.pt",
        "config.json",
        "label_map.json",
        "scaler.json",
        "features.json",
        "metrics.json",
        "history.csv",
        "confusion_matrix_val.csv",
        "confusion_matrix_test.csv",
        "per_class_test.csv",
    ):
        assert (run_dir / name).exists(), name

    checkpoint = torch.load(run_dir / "checkpoints" / "best.pt", weights_only=True)
    assert checkpoint["input_dim"] == 8 and checkpoint["feature_set"] == "basic"
    assert 1 <= checkpoint["epoch"] <= 4

    metrics = json.loads((run_dir / "metrics.json").read_text())
    assert metrics["caveat"] == GENERALISATION_CAVEAT
    assert metrics["features"] == list(feature_names("basic"))
    assert list(json.loads((run_dir / "features.json").read_text())) == list(feature_names("basic"))
    for split in ("val", "test"):
        report = metrics[split]
        for key in ("accuracy", "macro_precision", "macro_recall", "macro_f1"):
            assert 0.0 <= report[key] <= 1.0
        assert report["loss"] > 0
        assert len(report["per_class"]) == 7
        assert all({"precision", "recall", "f1", "support"} <= set(row) for row in report["per_class"].values())
        assert sum(map(sum, report["confusion_matrix"])) == report["num_samples"]
    assert metrics["split_sizes"] == {"train": 63, "val": 21, "test": 21}
    assert len((run_dir / "history.csv").read_text().strip().splitlines()) == 5


def test_evaluating_a_saved_checkpoint_reproduces_the_test_metrics(tmp_path):
    run_dir = tmp_path / "run"
    run_training(_tiny_config(tmp_path), run_dir=run_dir, verbose=False)
    metrics = json.loads((run_dir / "metrics.json").read_text())

    evaluation = evaluate_run(run_dir, verbose=False)
    for key in ("accuracy", "macro_precision", "macro_recall", "macro_f1", "per_class", "confusion_matrix"):
        assert evaluation[key] == metrics["test"][key], key
    assert evaluation["loss"] == pytest.approx(metrics["test"]["loss"], rel=1e-6)
    assert (run_dir / "evaluation_best.json").exists()
    assert (run_dir / "evaluation_best_confusion_matrix.csv").exists()

    last = evaluate_run(run_dir, checkpoint="last", dataset_path=tmp_path / "data" / "tiny.jsonl", verbose=False)
    assert last["num_samples"] == 105


def test_same_seed_gives_identical_metrics(tmp_path):
    config = _tiny_config(tmp_path)
    first = run_training(config, run_dir=tmp_path / "a", verbose=False)
    second = run_training(config, run_dir=tmp_path / "b", verbose=False)
    assert first["history"] == second["history"]
    assert first["val"] == second["val"]
    assert first["test"] == second["test"]
    assert (tmp_path / "a" / "metrics.json").read_text() == (tmp_path / "b" / "metrics.json").read_text()


def test_extended_feature_set_trains(tmp_path):
    result = run_training(_tiny_config(tmp_path, "extended"), run_dir=tmp_path / "ext", verbose=False)
    assert result["features"] == list(feature_names("extended"))
    assert evaluate_run(tmp_path / "ext", verbose=False)["accuracy"] == result["test"]["accuracy"]


def test_cli_train_and_evaluate_print_the_generalisation_caveat(tmp_path, capsys):
    config_path = tmp_path / "tiny.json"
    config_path.write_text(json.dumps(_tiny_config(tmp_path).to_dict()))
    run_dir = tmp_path / "cli-run"
    assert cli_main(["train", "--config", str(config_path), "--epochs", "2", "--run-dir", str(run_dir)]) == 0
    assert cli_main(["evaluate", "--run-dir", str(run_dir)]) == 0
    out = capsys.readouterr().out
    assert out.count(GENERALISATION_CAVEAT) == 3
    assert json.loads((run_dir / "metrics.json").read_text())["epochs_run"] == 2
