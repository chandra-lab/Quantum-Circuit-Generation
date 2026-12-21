"""Synthetic dataset: validity, balance, determinism, split stratification, and label construction rules."""

from __future__ import annotations

from collections import Counter

import numpy as np
import pytest

from qcg_ml.config import DatasetConfig, SplitConfig
from qcg_ml.dataset import CATEGORIES, dataset_digest, generate_dataset, read_dataset, write_dataset
from qcg_ml.features import extract_features
from qcg_ml.prep import StandardScaler, stratified_split
from qcg_ml.spec import validate_spec

DEFAULT_DATASET_SHA256 = "29dc916d1a020376f41fcd91afbb43c606cdf76d531286f9295664821008f8bd"


@pytest.fixture(scope="module")
def records():
    return generate_dataset(DatasetConfig(seed=11, samples_per_class=40))


def test_every_spec_validates_under_app_limits(records):
    for record in records:
        validate_spec(record["spec"], max_qubits=8, max_gates=128)
        assert 1 <= record["spec"]["num_qubits"] <= 8


def test_classes_are_balanced(records):
    counts = Counter(record["category"] for record in records)
    assert set(counts) == set(CATEGORIES)
    assert set(counts.values()) == {40}


def test_same_seed_same_dataset_and_different_seed_differs():
    first = generate_dataset(DatasetConfig(seed=5, samples_per_class=20))
    second = generate_dataset(DatasetConfig(seed=5, samples_per_class=20))
    other = generate_dataset(DatasetConfig(seed=6, samples_per_class=20))
    assert first == second
    assert dataset_digest(first) == dataset_digest(second)
    assert dataset_digest(first) != dataset_digest(other)


def test_default_dataset_digest_is_pinned():
    # Changing the generator changes this digest; update the README's value with it.
    records = generate_dataset(DatasetConfig())
    assert len(records) == 7 * 100
    assert dataset_digest(records) == DEFAULT_DATASET_SHA256


def test_write_and_read_round_trip(tmp_path, records):
    path = tmp_path / "data.jsonl"
    meta = write_dataset(records, path, DatasetConfig(seed=11, samples_per_class=40))
    assert read_dataset(path) == records
    assert meta["sha256"] == dataset_digest(records)
    assert path.with_suffix(".meta.json").exists()


def test_labels_follow_construction_rules(records):
    for record in records:
        f = extract_features(record["spec"], "extended")
        category = record["category"]
        if category == "bell":
            assert f["entangling_gates"] == 1 and f["largest_entangling_component"] == 2
            assert f["h_before_cx_control"] == 1 and f["parametric_gates"] == 0
        elif category == "ghz":
            assert f["entangling_gates"] >= 2 and f["largest_entangling_component"] >= 3
            assert f["parametric_gates"] == 0
        elif category in ("superposition", "basis_state", "rotation"):
            assert f["two_qubit_gates"] == 0
        if category == "superposition":
            assert f["hadamard_count"] >= 1 and f["parametric_gates"] == 0
        if category == "basis_state":
            assert f["hadamard_count"] == 0 and f["parametric_gates"] == 0 and f["pauli_x_count"] >= 1
        if category == "rotation":
            assert f["parametric_gates"] >= 3
        if category == "swap_permutation":
            assert f["count_swap"] >= 1 and f["entangling_gates"] == 0
        if category == "random_mixed":
            assert f["entangling_gates"] >= 1 and f["parametric_gates"] >= 1


def test_split_is_a_stratified_partition_and_deterministic():
    labels = np.repeat(np.arange(7), 20)
    config = SplitConfig(seed=3, train=0.7, val=0.15, test=0.15)
    splits = stratified_split(labels, config)
    all_indices = np.concatenate(list(splits.values()))
    assert sorted(all_indices.tolist()) == list(range(len(labels)))
    expected = {"train": 14, "val": 3, "test": 3}
    for name, indices in splits.items():
        assert Counter(labels[indices].tolist()) == {label: expected[name] for label in range(7)}

    again = stratified_split(labels, config)
    other = stratified_split(labels, SplitConfig(seed=4, train=0.7, val=0.15, test=0.15))
    assert all(np.array_equal(splits[name], again[name]) for name in splits)
    assert not all(np.array_equal(splits[name], other[name]) for name in splits)


def test_split_of_the_generated_dataset_keeps_every_class_in_every_split(records):
    label_map = {name: index for index, name in enumerate(CATEGORIES)}
    labels = np.asarray([label_map[r["category"]] for r in records])
    splits = stratified_split(labels, SplitConfig(seed=11))
    for name, size in {"train": 28, "val": 6, "test": 6}.items():
        assert Counter(labels[splits[name]].tolist()) == {label: size for label in range(7)}


def test_scaler_is_fitted_on_train_only():
    labels = np.repeat(np.arange(7), 20)
    splits = stratified_split(labels, SplitConfig(seed=3, train=0.7, val=0.15, test=0.15))
    features = np.arange(len(labels) * 2, dtype=np.float64).reshape(-1, 2)
    features[:, 1] = 4.0
    scaler = StandardScaler.fit(features[splits["train"]])
    assert np.allclose(scaler.mean, features[splits["train"]].mean(axis=0))
    assert scaler.scale[1] == 1.0
    assert np.allclose(scaler.transform(features[splits["train"]]).mean(axis=0), 0, atol=1e-6)
