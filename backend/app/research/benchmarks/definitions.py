"""Load the benchmark cases in cases.json and attach their reference specs."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.quantum.examples import EXAMPLE_PROMPTS, validated_example_spec

CASES_PATH = Path(__file__).with_name("cases.json")


@dataclass(frozen=True)
class BenchmarkCase:
    id: str
    title: str
    prompt: str
    reference_example_id: str
    reference_spec: dict[str, Any]
    num_qubits: int
    num_clbits: int
    gate_multisets: tuple[dict[str, int], ...]
    measured_qubits: tuple[int, ...]
    ideal_distribution: dict[str, float]

    def public_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "prompt": self.prompt,
            "reference_example_id": self.reference_example_id,
            "reference_spec": self.reference_spec,
            "expected": {
                "num_qubits": self.num_qubits,
                "num_clbits": self.num_clbits,
                "gate_multisets": [dict(item) for item in self.gate_multisets],
                "measured_qubits": list(self.measured_qubits),
            },
            "ideal_distribution": dict(self.ideal_distribution),
        }


@dataclass(frozen=True)
class BenchmarkSuite:
    version: int
    tolerance: float
    validation_criteria: dict[str, Any]
    cases: tuple[BenchmarkCase, ...]

    def by_id(self) -> dict[str, BenchmarkCase]:
        return {case.id: case for case in self.cases}


def _reference_specs() -> dict[str, dict[str, Any]]:
    return {
        example.id: validated_example_spec(example.spec).public_dict()
        for example in EXAMPLE_PROMPTS
        if example.spec is not None
    }


@lru_cache(maxsize=1)
def load_suite() -> BenchmarkSuite:
    raw = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    references = _reference_specs()
    cases = []
    for item in raw["cases"]:
        expected = item["expected"]
        cases.append(
            BenchmarkCase(
                id=item["id"],
                title=item["title"],
                prompt=item["prompt"],
                reference_example_id=item["reference_example_id"],
                reference_spec=references[item["reference_example_id"]],
                num_qubits=int(expected["num_qubits"]),
                num_clbits=int(expected["num_clbits"]),
                gate_multisets=tuple(
                    {str(k): int(v) for k, v in multiset.items()}
                    for multiset in expected["gate_multisets"]
                ),
                measured_qubits=tuple(sorted(int(q) for q in expected["measured_qubits"])),
                ideal_distribution={
                    str(k): float(v) for k, v in item["ideal_distribution"].items()
                },
            )
        )
    return BenchmarkSuite(
        version=int(raw["version"]),
        tolerance=float(raw["functional_tolerance_tvd"]),
        validation_criteria=raw["validation_criteria"],
        cases=tuple(cases),
    )
