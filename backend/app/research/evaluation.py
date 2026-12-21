"""Summary statistics over stored experiment records.

Every rate and average carries its sample size n. Results are grouped so that
benchmark runs and live LLM traffic are never folded into one number.
"""

from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Callable, Iterable
from typing import Any

from app.research.records import SOURCES, ExperimentRecord
from app.research.repository import ExperimentFilter, ExperimentRepository

GROUPS: dict[str, tuple[str, Callable[[ExperimentRecord], bool]]] = {
    "live_llm": (
        "Live LLM traffic (typed and file prompts)",
        lambda record: record.source in {"live_llm", "file_prompt"},
    ),
    "direct_simulation": (
        "Direct simulations (user specs and reference examples, no LLM)",
        lambda record: record.source in {"direct_simulate", "reference_example"},
    ),
    "benchmark_reference": (
        "Benchmark, reference mode (pipeline self-check, not LLM performance)",
        lambda record: record.source == "benchmark" and record.benchmark_mode == "reference",
    ),
    "benchmark_llm": (
        "Benchmark, LLM mode",
        lambda record: record.source == "benchmark" and record.benchmark_mode == "llm",
    ),
}


def _rate(count: int, n: int) -> dict[str, Any]:
    return {"value": (count / n) if n else None, "count": count, "n": n}


def _numeric(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"mean": None, "median": None, "max": None, "n": 0}
    return {
        "mean": statistics.fmean(values),
        "median": statistics.median(values),
        "max": max(values),
        "n": len(values),
    }


def _distribution(values: list[int]) -> dict[str, int]:
    return {str(key): count for key, count in sorted(Counter(values).items())}


def _stage(records: list[ExperimentRecord], field: str, ok: str, bad: str) -> dict[str, int]:
    values = [getattr(record, field) for record in records]
    return {
        "attempted": sum(1 for value in values if value in {ok, bad}),
        "succeeded": sum(1 for value in values if value == ok),
        "failed": sum(1 for value in values if value == bad),
    }


def summarize_records(records: Iterable[ExperimentRecord]) -> dict[str, Any]:
    items = list(records)
    n = len(items)
    generation = _stage(items, "generation_status", "succeeded", "failed")
    validation = _stage(items, "validation_status", "passed", "failed")
    simulation = _stage(items, "simulation_status", "succeeded", "failed")

    generation_latency = [
        record.generation_latency_ms
        for record in items
        if record.generation_status == "succeeded" and record.generation_latency_ms is not None
    ]
    simulation_latency = [
        record.simulation_latency_ms
        for record in items
        if record.simulation_status == "succeeded" and record.simulation_latency_ms is not None
    ]
    circuits = [record for record in items if record.gate_counts is not None]
    gate_frequency: Counter[str] = Counter()
    for record in circuits:
        gate_frequency.update(record.gate_counts or {})
    qubits = [record.num_qubits for record in circuits if record.num_qubits is not None]
    depths = [record.depth for record in circuits if record.depth is not None]

    block: dict[str, Any] = {
        "n": n,
        "succeeded": sum(1 for record in items if record.status == "succeeded"),
        "failed": sum(1 for record in items if record.status == "failed"),
        "stages": {
            "generation": generation,
            "validation": validation,
            "simulation": simulation,
        },
        "failures_by_stage": dict(
            sorted(
                Counter(
                    record.error_stage or "unknown"
                    for record in items
                    if record.status == "failed"
                ).items()
            )
        ),
        "validation_success_rate": _rate(validation["succeeded"], validation["attempted"]),
        "simulation_success_rate": _rate(simulation["succeeded"], simulation["attempted"]),
        "generation_latency_ms": _numeric(generation_latency),
        "simulation_latency_ms": _numeric(simulation_latency),
        "gates": {
            "frequency": dict(sorted(gate_frequency.items())),
            "n_circuits": len(circuits),
        },
        "qubits": {**_numeric([float(v) for v in qubits]), "distribution": _distribution(qubits)},
        "depth": {**_numeric([float(v) for v in depths]), "distribution": _distribution(depths)},
    }
    evaluated = [record.evaluation for record in items if record.evaluation]
    if evaluated:
        m = len(evaluated)
        block["benchmark"] = {
            "n": m,
            "structurally_matching": _rate(
                sum(1 for item in evaluated if item.get("structurally_matching")), m
            ),
            "functionally_verified": _rate(
                sum(1 for item in evaluated if item.get("functionally_verified")), m
            ),
        }
    return block


def build_summary(repository: ExperimentRepository, filters: ExperimentFilter) -> dict[str, Any]:
    records = list(repository.iter_all(filters))
    groups = {}
    for key, (label, predicate) in GROUPS.items():
        groups[key] = {"label": label, **summarize_records(r for r in records if predicate(r))}
    by_source = {
        source: summarize_records(r for r in records if r.source == source) for source in SOURCES
    }
    return {
        "filters": {
            "source": filters.source,
            "since": filters.since.isoformat() if filters.since else None,
            "until": filters.until.isoformat() if filters.until else None,
        },
        "total_records": len(records),
        "groups": groups,
        "by_source": by_source,
    }
