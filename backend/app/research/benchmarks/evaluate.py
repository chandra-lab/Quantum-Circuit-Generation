"""Structural and functional checks of one generated circuit against a case.

Passing schema validation is not correctness. Structural matching compares the
circuit's shape with the reference; functional verification compares exact
outcome probabilities. They are independent: a circuit can use other gates and
still be functionally verified, or match structurally and be wrong.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.research.benchmarks.definitions import BenchmarkCase
from app.research.metrics import ideal_distribution, sampled_distribution, total_variation_distance
from app.schemas.circuit import CircuitSpec

STATES = ("generated", "validated", "structurally_matching", "functionally_verified")


def structural_checks(case: BenchmarkCase, spec: CircuitSpec) -> dict[str, bool]:
    gates = dict(Counter(gate.gate for gate in spec.gates))
    measured = tuple(sorted({measurement.qubit for measurement in spec.measurements}))
    return {
        "num_qubits": spec.num_qubits == case.num_qubits,
        "num_clbits": spec.num_clbits == case.num_clbits,
        "gate_multiset": any(gates == allowed for allowed in case.gate_multisets),
        "measured_qubits": measured == case.measured_qubits,
    }


def evaluate_case(
    case: BenchmarkCase,
    *,
    spec: CircuitSpec | None,
    circuit_json: Any,
    counts: dict[str, int] | None,
    tolerance: float,
) -> dict[str, Any]:
    generated = circuit_json is not None
    validated = spec is not None
    checks: dict[str, bool] | None = None
    structurally_matching = False
    functionally_verified = False
    exact_tvd: float | None = None
    exact_distribution: dict[str, float] | None = None
    if spec is not None:
        checks = structural_checks(case, spec)
        structurally_matching = all(checks.values())
        exact_distribution = ideal_distribution(spec)
        exact_tvd = total_variation_distance(exact_distribution, case.ideal_distribution)
        functionally_verified = exact_tvd <= tolerance

    sampled_tvd: float | None = None
    sampled_n: int | None = None
    if counts:
        sampled_n = sum(counts.values())
        sampled_tvd = total_variation_distance(
            sampled_distribution(counts), case.ideal_distribution
        )

    reached = {
        "generated": generated,
        "validated": validated,
        "structurally_matching": structurally_matching,
        "functionally_verified": functionally_verified,
    }
    state = None
    for name in STATES:
        if reached[name]:
            state = name

    return {
        "benchmark_id": case.id,
        "state": state,
        "generated": generated,
        "validated": validated,
        "structurally_matching": structurally_matching,
        "structural_checks": checks,
        "functionally_verified": functionally_verified,
        "exact_tvd": exact_tvd,
        "tolerance": tolerance,
        "exact_distribution": exact_distribution,
        "ideal_distribution": dict(case.ideal_distribution),
        "sampled_tvd": sampled_tvd,
        "sampled_n": sampled_n,
    }
