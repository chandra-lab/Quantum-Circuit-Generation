"""Circuit statistics and distribution metrics computed from a validated spec."""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.quantum.builder import build_circuit
from app.schemas.circuit import CircuitSpec


def circuit_stats(spec: CircuitSpec) -> dict[str, Any]:
    """Qubits, gates, and depth. Depth is Qiskit's depth of the built circuit,
    measurements included."""
    gate_counts = Counter(gate.gate for gate in spec.gates)
    stats: dict[str, Any] = {
        "num_qubits": spec.num_qubits,
        "num_clbits": spec.num_clbits,
        "gate_count": len(spec.gates),
        "gate_counts": dict(sorted(gate_counts.items())),
        "depth": None,
    }
    try:
        stats["depth"] = int(build_circuit(spec).depth())
    except Exception:
        stats["depth"] = None
    return stats


def ideal_distribution(spec: CircuitSpec) -> dict[str, float]:
    """Exact outcome probabilities over classical bitstrings, from the Statevector.

    Bitstrings use Qiskit's order (clbit n-1 on the left). Classical bits that no
    measurement writes read as 0, as they do on Aer. Every measurement in a spec
    comes after every gate, so measuring the final state is exact.
    """
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Statevector

    from app.quantum.builder import apply_gate

    unitary_part = QuantumCircuit(spec.num_qubits)
    for gate in spec.gates:
        apply_gate(unitary_part, gate)
    amplitudes = Statevector.from_instruction(unitary_part).probabilities()

    distribution: dict[str, float] = {}
    width = spec.num_clbits
    for index, probability in enumerate(amplitudes):
        if probability <= 0.0:
            continue
        bits = ["0"] * width
        for measurement in spec.measurements:
            if (index >> measurement.qubit) & 1:
                bits[width - 1 - measurement.clbit] = "1"
        key = "".join(bits)
        distribution[key] = distribution.get(key, 0.0) + float(probability)
    return {key: value for key, value in sorted(distribution.items()) if value > 1e-15}


def total_variation_distance(left: dict[str, float], right: dict[str, float]) -> float:
    keys = set(left) | set(right)
    return 0.5 * sum(abs(left.get(key, 0.0) - right.get(key, 0.0)) for key in keys)


def sampled_distribution(counts: dict[str, int]) -> dict[str, float]:
    shots = sum(counts.values())
    if shots <= 0:
        return {}
    return {key: value / shots for key, value in counts.items()}
