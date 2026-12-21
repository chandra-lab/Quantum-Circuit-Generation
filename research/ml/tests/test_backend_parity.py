"""Cross-checks against the backend's spec schema and Qiskit builder.

qcg_ml has its own spec checks and depth algorithm so it runs with torch and numpy
alone. These tests import ``backend/app`` and are skipped when its dependencies
(pydantic, qiskit) are not installed, as in the ML image.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1].parent.parent / "backend"
if not (BACKEND_DIR / "app").is_dir():
    pytest.skip("backend/ is not next to research/ml", allow_module_level=True)
pytest.importorskip("pydantic")
pytest.importorskip("qiskit")
sys.path.insert(0, str(BACKEND_DIR))

from app.quantum import examples, gates  # noqa: E402
from app.quantum.builder import build_circuit  # noqa: E402
from app.schemas.circuit import normalize_spec  # noqa: E402

from qcg_ml import spec as ml_spec  # noqa: E402
from qcg_ml.config import DatasetConfig  # noqa: E402
from qcg_ml.dataset import generate_dataset  # noqa: E402
from qcg_ml.features import extract_features  # noqa: E402
from reference_specs import REFERENCE_SPECS  # noqa: E402


def test_gate_tables_match_the_backend():
    assert ml_spec.SUPPORTED_GATES == gates.SUPPORTED_GATES
    assert ml_spec.TWO_QUBIT_GATES == gates.TWO_QUBIT_GATES
    assert ml_spec.PARAMETRIC_GATES == gates.PARAMETRIC_GATES


def test_reference_specs_match_the_backend_examples():
    for name, spec in REFERENCE_SPECS.items():
        assert spec == getattr(examples, name), name


def test_generated_specs_pass_the_backend_schema_unchanged_and_depth_matches_qiskit():
    records = generate_dataset(DatasetConfig(seed=99, samples_per_class=60))
    crossed = {
        "circuit_name": "crossed measurements",
        "num_qubits": 3,
        "num_clbits": 3,
        "gates": [
            {"gate": "h", "qubits": [2]},
            {"gate": "i", "qubits": [0]},
            {"gate": "cz", "qubits": [2, 1]},
            {"gate": "rx", "qubits": [1], "parameter": 0.5},
        ],
        "measurements": [{"qubit": 1, "clbit": 0}, {"qubit": 0, "clbit": 2}, {"qubit": 2, "clbit": 1}],
        "description": "",
    }
    unmeasured = {**crossed, "circuit_name": "unmeasured", "measurements": []}
    specs = [r["spec"] for r in records] + list(REFERENCE_SPECS.values()) + [crossed, unmeasured]
    for record in ({"spec": spec} for spec in specs):
        validated = normalize_spec(record["spec"], max_qubits=8, max_gates=128)
        assert validated.public_dict() == record["spec"]
        assert extract_features(record["spec"])["depth"] == build_circuit(validated).depth()
