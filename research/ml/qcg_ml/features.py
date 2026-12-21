"""Fixed-length numeric features computed from a circuit spec.

Two feature sets exist. ``basic`` (the default) is the eight requested features.
``extended`` is ``basic`` followed by structural features kept from the first
version of this classifier. Order within a set never depends on the data, and
every feature is described in ``FEATURE_DESCRIPTIONS``.
"""

from __future__ import annotations

from typing import Any

from qcg_ml.spec import PARAMETRIC_GATES, PAULI_GATES, SUPPORTED_GATES, TWO_QUBIT_GATES, circuit_depth, validate_spec

GATE_ORDER: tuple[str, ...] = tuple(sorted(SUPPORTED_GATES))
ENTANGLING_GATES = frozenset({"cx", "cz"})

BASIC_DESCRIPTIONS: dict[str, str] = {
    "num_qubits": "Size of the quantum register (`num_qubits`), whether or not every qubit is used.",
    "hadamard_count": "Number of `h` gates.",
    "pauli_x_count": "Number of `x` gates.",
    "pauli_y_count": "Number of `y` gates.",
    "pauli_z_count": "Number of `z` gates.",
    "pauli_total": "pauli_x_count + pauli_y_count + pauli_z_count. The identity `i` is not counted.",
    "cnot_count": "Number of `cx` (CNOT) gates. `cz` and `swap` are not counted.",
    "depth": "Circuit depth with measurements and identity gates included (see qcg_ml.spec.circuit_depth); equal to Qiskit's QuantumCircuit.depth() of the app-built circuit.",
}

EXTENDED_ONLY_DESCRIPTIONS: dict[str, str] = {
    "num_clbits": "Size of the classical register.",
    "total_gates": "Number of entries in `gates`, identity gates included. Measurements are not gates.",
    **{f"count_{name}": f"Number of `{name}` gates." for name in GATE_ORDER if name not in ("h", "x", "y", "z", "cx")},
    "single_qubit_gates": "Gates acting on one qubit (i, x, y, z, h, s, t, rx, ry, rz).",
    "two_qubit_gates": "Gates acting on two qubits (cx, cz, swap).",
    "parametric_gates": "Rotation gates rx, ry, rz.",
    "num_measurements": "Entries in `measurements`.",
    "entangling_gates": "cx plus cz gates. SWAP is excluded because it does not create entanglement.",
    "entangling_pairs": "Distinct unordered qubit pairs joined by a cx or cz.",
    "largest_entangling_component": "Qubits in the largest connected component of the graph whose edges are cx/cz pairs. An isolated qubit is a component of size 1.",
    "interaction_pairs": "Distinct unordered qubit pairs joined by any two-qubit gate (cx, cz, swap).",
    "largest_interaction_component": "Qubits in the largest connected component of the cx/cz/swap interaction graph.",
    "active_qubits": "Qubits touched by at least one non-identity gate.",
    "h_before_cx_control": "1 if some cx has its control qubit acted on by an h earlier in the gate list, else 0.",
}

FEATURE_DESCRIPTIONS: dict[str, str] = {**BASIC_DESCRIPTIONS, **EXTENDED_ONLY_DESCRIPTIONS}

FEATURE_SETS: dict[str, tuple[str, ...]] = {
    "basic": tuple(BASIC_DESCRIPTIONS),
    "extended": tuple(BASIC_DESCRIPTIONS) + tuple(EXTENDED_ONLY_DESCRIPTIONS),
}


def feature_names(feature_set: str) -> tuple[str, ...]:
    if feature_set not in FEATURE_SETS:
        raise ValueError(f"unknown feature set {feature_set!r}; choose one of {sorted(FEATURE_SETS)}")
    return FEATURE_SETS[feature_set]


def _largest_component(num_qubits: int, pairs: set[tuple[int, int]]) -> int:
    parent = list(range(num_qubits))

    def find(node: int) -> int:
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for a, b in pairs:
        parent[find(a)] = find(b)
    sizes: dict[int, int] = {}
    for qubit in range(num_qubits):
        root = find(qubit)
        sizes[root] = sizes.get(root, 0) + 1
    return max(sizes.values(), default=0)


def extract_features(spec: dict[str, Any], feature_set: str = "basic") -> dict[str, float]:
    names = feature_names(feature_set)
    gates = spec.get("gates", [])
    counts = {name: 0 for name in GATE_ORDER}
    for gate in gates:
        counts[gate["gate"]] += 1

    values: dict[str, float] = {
        "num_qubits": spec["num_qubits"],
        "hadamard_count": counts["h"],
        "pauli_x_count": counts["x"],
        "pauli_y_count": counts["y"],
        "pauli_z_count": counts["z"],
        "pauli_total": sum(counts[name] for name in PAULI_GATES),
        "cnot_count": counts["cx"],
        "depth": circuit_depth(spec),
    }
    if feature_set == "extended":
        values.update(_extended_values(spec, counts))
    return {name: float(values[name]) for name in names}


def _extended_values(spec: dict[str, Any], counts: dict[str, int]) -> dict[str, float]:
    gates = spec.get("gates", [])
    entangling: set[tuple[int, int]] = set()
    interaction: set[tuple[int, int]] = set()
    active: set[int] = set()
    hadamard_seen: set[int] = set()
    h_before_cx = 0
    for gate in gates:
        name, qubits = gate["gate"], gate["qubits"]
        if name != "i":
            active.update(qubits)
        if name == "h":
            hadamard_seen.add(qubits[0])
        if name == "cx" and qubits[0] in hadamard_seen:
            h_before_cx = 1
        if name in TWO_QUBIT_GATES:
            pair = (min(qubits), max(qubits))
            interaction.add(pair)
            if name in ENTANGLING_GATES:
                entangling.add(pair)

    two_qubit = sum(counts[name] for name in TWO_QUBIT_GATES)
    num_qubits = spec["num_qubits"]
    return {
        "num_clbits": spec["num_clbits"],
        "total_gates": len(gates),
        **{f"count_{name}": counts[name] for name in GATE_ORDER},
        "single_qubit_gates": len(gates) - two_qubit,
        "two_qubit_gates": two_qubit,
        "parametric_gates": sum(counts[name] for name in PARAMETRIC_GATES),
        "num_measurements": len(spec.get("measurements", [])),
        "entangling_gates": sum(counts[name] for name in ENTANGLING_GATES),
        "entangling_pairs": len(entangling),
        "largest_entangling_component": _largest_component(num_qubits, entangling),
        "interaction_pairs": len(interaction),
        "largest_interaction_component": _largest_component(num_qubits, interaction),
        "active_qubits": len(active),
        "h_before_cx_control": h_before_cx,
    }


def feature_vector(spec: dict[str, Any], feature_set: str = "basic") -> list[float]:
    features = extract_features(spec, feature_set)
    return [features[name] for name in feature_names(feature_set)]


def feature_matrix(
    specs: list[dict[str, Any]], *, feature_set: str = "basic", max_qubits: int, max_gates: int
) -> list[list[float]]:
    return [feature_vector(validate_spec(spec, max_qubits=max_qubits, max_gates=max_gates), feature_set) for spec in specs]
