"""Feature extraction on the app's reference specs. Expected values are worked out by hand."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from qcg_ml.features import (
    BASIC_DESCRIPTIONS,
    FEATURE_DESCRIPTIONS,
    FEATURE_SETS,
    extract_features,
    feature_names,
    feature_vector,
)
from qcg_ml.spec import SUPPORTED_GATES, SpecError, circuit_depth, validate_spec
from reference_specs import BELL_SPEC, BIT_FLIP_SPEC, GHZ_SPEC, SUPERPOSITION_SPEC

ML_DIR = Path(__file__).resolve().parents[1]

BASIC_ORDER = ("num_qubits", "hadamard_count", "pauli_x_count", "pauli_y_count", "pauli_z_count", "pauli_total", "cnot_count", "depth")


def _basic(*values):
    return dict(zip(BASIC_ORDER, map(float, values)))


def test_default_feature_set_is_exactly_the_requested_eight():
    assert feature_names("basic") == BASIC_ORDER
    assert tuple(BASIC_DESCRIPTIONS) == BASIC_ORDER


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        # H then CX: depth 2, then both measurements fit in one more layer.
        (BELL_SPEC, _basic(2, 1, 0, 0, 0, 0, 1, 3)),
        # H, CX(0,1), CX(0,2) all share qubit 0, so 3 layers, plus the measurement of qubit 0.
        (GHZ_SPEC, _basic(3, 1, 0, 0, 0, 0, 2, 4)),
        (SUPERPOSITION_SPEC, _basic(1, 1, 0, 0, 0, 0, 0, 2)),
        (BIT_FLIP_SPEC, _basic(1, 0, 1, 0, 0, 1, 0, 2)),
    ],
    ids=["bell", "ghz", "superposition", "bit_flip"],
)
def test_basic_features_of_reference_circuits(spec, expected):
    assert extract_features(spec) == expected
    assert feature_vector(spec) == list(expected.values())


def _extended(basic, **nonzero):
    values = {name: 0.0 for name in feature_names("extended")}
    values.update(basic)
    for name, value in nonzero.items():
        assert name in values, name
        values[name] = float(value)
    return values


def test_extended_features_of_reference_circuits():
    assert extract_features(BELL_SPEC, "extended") == _extended(
        _basic(2, 1, 0, 0, 0, 0, 1, 3),
        num_clbits=2, total_gates=2, single_qubit_gates=1, two_qubit_gates=1, num_measurements=2,
        entangling_gates=1, entangling_pairs=1, largest_entangling_component=2,
        interaction_pairs=1, largest_interaction_component=2, active_qubits=2, h_before_cx_control=1,
    )
    assert extract_features(GHZ_SPEC, "extended") == _extended(
        _basic(3, 1, 0, 0, 0, 0, 2, 4),
        num_clbits=3, total_gates=3, single_qubit_gates=1, two_qubit_gates=2, num_measurements=3,
        entangling_gates=2, entangling_pairs=2, largest_entangling_component=3,
        interaction_pairs=2, largest_interaction_component=3, active_qubits=3, h_before_cx_control=1,
    )
    assert extract_features(BIT_FLIP_SPEC, "extended") == _extended(
        _basic(1, 0, 1, 0, 0, 1, 0, 2),
        num_clbits=1, total_gates=1, single_qubit_gates=1, num_measurements=1,
        largest_entangling_component=1, largest_interaction_component=1, active_qubits=1,
    )


def test_pauli_counts_are_separate_and_identity_is_not_a_pauli():
    spec = {
        "circuit_name": "paulis",
        "num_qubits": 2,
        "num_clbits": 0,
        "gates": [
            {"gate": "x", "qubits": [0]},
            {"gate": "y", "qubits": [1]},
            {"gate": "y", "qubits": [0]},
            {"gate": "z", "qubits": [1]},
            {"gate": "i", "qubits": [0]},
            {"gate": "cz", "qubits": [0, 1]},
            {"gate": "swap", "qubits": [0, 1]},
        ],
    }
    features = extract_features(spec)
    assert (features["pauli_x_count"], features["pauli_y_count"], features["pauli_z_count"]) == (1, 2, 1)
    assert features["pauli_total"] == 4
    assert features["cnot_count"] == 0
    # q0: x, y, i -> 3; cz -> 4; swap -> 5. No measurements, so no classical wires.
    assert features["depth"] == 5


def test_depth_counts_the_measurement_layer_and_clbit_wires():
    spec = {
        "circuit_name": "depth",
        "num_qubits": 3,
        "num_clbits": 1,
        "gates": [{"gate": "h", "qubits": [0]}, {"gate": "h", "qubits": [1]}, {"gate": "x", "qubits": [1]}],
        "measurements": [{"qubit": 0, "clbit": 0}],
    }
    # q0 reaches level 1, so its measurement sits at level 2, level with x on q1.
    assert circuit_depth(spec) == 2
    assert circuit_depth({**spec, "measurements": []}) == 2
    assert circuit_depth({**spec, "gates": [], "measurements": []}) == 0
    two_clbits = {**spec, "num_clbits": 2, "measurements": [{"qubit": 1, "clbit": 0}, {"qubit": 0, "clbit": 1}]}
    assert circuit_depth(two_clbits) == 3


def test_every_feature_is_documented_and_extended_is_a_superset():
    for names in FEATURE_SETS.values():
        assert all(FEATURE_DESCRIPTIONS[name] for name in names)
        assert len(set(names)) == len(names)
    assert feature_names("extended")[: len(BASIC_ORDER)] == BASIC_ORDER
    extended = set(feature_names("extended"))
    for gate in SUPPORTED_GATES - {"h", "x", "y", "z", "cx"}:
        assert f"count_{gate}" in extended
    with pytest.raises(ValueError):
        feature_names("everything")


@pytest.mark.parametrize(
    "gates",
    [
        [{"gate": "ccx", "qubits": [0]}],
        [{"gate": "cx", "qubits": [0, 0]}],
        [{"gate": "rx", "qubits": [0]}],
        [{"gate": "h", "qubits": [0], "parameter": 1.0}],
        [{"gate": "h", "qubits": [5]}],
    ],
)
def test_invalid_specs_are_rejected(gates):
    with pytest.raises(SpecError):
        validate_spec({**BELL_SPEC, "gates": gates}, max_qubits=8, max_gates=128)


def test_feature_and_dataset_code_do_not_import_torch():
    code = (
        "import sys, qcg_ml.cli, qcg_ml.features, qcg_ml.dataset, qcg_ml.prep, qcg_ml.metrics; "
        "assert 'torch' not in sys.modules, 'torch imported'"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=ML_DIR, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
