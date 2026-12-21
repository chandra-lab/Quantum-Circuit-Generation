"""Run benchmark cases through the same workflow the API uses.

reference mode: predefined reference specs go through validation and Aer. This
is a pipeline self-check and says nothing about LLM accuracy.
llm mode: each prompt goes to the configured model, then validation and Aer.
"""

from __future__ import annotations

import logging
import secrets
import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.config import Settings
from app.core.errors import AppError, ConfigurationError
from app.research import probe
from app.research.benchmarks.definitions import BenchmarkCase, load_suite
from app.research.benchmarks.evaluate import evaluate_case
from app.research.records import BenchmarkRunRecord
from app.research.tracker import APP_VERSION, ExperimentAttempt, ExperimentTracker
from app.services.history import NullRunHistory
from app.services.llm.base import CircuitLLM
from app.services.workflow import run_generation_and_simulation, run_simulation
from app.utils.shots import resolve_shots

logger = logging.getLogger(__name__)

MODES = ("reference", "llm")
MAX_REPEATS = 10
MODE_LABELS = {
    "reference": (
        "Pipeline self-check: predefined reference specs run through validation and "
        "Qiskit Aer. This does not measure LLM performance."
    ),
    "llm": "Live LLM benchmark: each prompt is sent to the configured language model.",
}


def _select_cases(benchmark_ids: list[str] | None) -> list[BenchmarkCase]:
    suite = load_suite()
    by_id = suite.by_id()
    if not benchmark_ids:
        return list(suite.cases)
    unknown = [item for item in benchmark_ids if item not in by_id]
    if unknown:
        raise AppError(
            404,
            "benchmark_not_found",
            f"Unknown benchmark id: {unknown[0]}.",
            details=[f"unknown benchmark id '{item}'" for item in unknown],
        )
    return [by_id[item] for item in dict.fromkeys(benchmark_ids)]


def _rate(count: int, n: int) -> dict[str, Any]:
    return {"count": count, "n": n, "rate": (count / n) if n else None}


def summarize_cases(cases: list[dict[str, Any]]) -> dict[str, Any]:
    def block(items: list[dict[str, Any]]) -> dict[str, Any]:
        n = len(items)
        sampled = [item["sampled_tvd"] for item in items if item.get("sampled_tvd") is not None]
        return {
            "n": n,
            "generated": _rate(sum(1 for item in items if item.get("generated")), n),
            "validated": _rate(sum(1 for item in items if item.get("validated")), n),
            "structurally_matching": _rate(
                sum(1 for item in items if item.get("structurally_matching")), n
            ),
            "functionally_verified": _rate(
                sum(1 for item in items if item.get("functionally_verified")), n
            ),
            "mean_sampled_tvd": {
                "value": (sum(sampled) / len(sampled)) if sampled else None,
                "n": len(sampled),
            },
        }

    per_benchmark: dict[str, list[dict[str, Any]]] = {}
    for item in cases:
        per_benchmark.setdefault(item["benchmark_id"], []).append(item)
    return {
        "totals": block(cases),
        "per_benchmark": {key: block(items) for key, items in per_benchmark.items()},
    }


async def run_benchmarks(
    *,
    tracker: ExperimentTracker,
    provider: CircuitLLM,
    settings: Settings,
    mode: str,
    benchmark_ids: list[str] | None = None,
    shots: int | None = None,
    seed: int | None = None,
    repeats: int = 1,
    endpoint: str | None = "/api/research/benchmarks/run",
) -> dict[str, Any]:
    if mode not in MODES:
        raise AppError(400, "invalid_mode", "mode must be 'reference' or 'llm'.")
    if not 1 <= repeats <= MAX_REPEATS:
        raise AppError(400, "invalid_repeats", f"repeats must be between 1 and {MAX_REPEATS}.")
    cases = _select_cases(benchmark_ids)
    resolved_shots = resolve_shots(shots, settings)
    if seed is None:
        seed = secrets.randbelow(2**31 - MAX_REPEATS)
    suite = load_suite()
    uses_llm = mode == "llm"

    run = BenchmarkRunRecord(
        run_id=str(uuid.uuid4()),
        created_at=datetime.now(timezone.utc),
        mode=mode,
        status="running",
        benchmark_ids=[case.id for case in cases],
        shots=resolved_shots,
        seed=seed,
        repeats=repeats,
        llm_provider=provider.provider_name if uses_llm else None,
        llm_model=settings.groq_model if uses_llm else None,
        app_version=APP_VERSION,
    )

    if uses_llm:
        try:
            provider.ensure_configured()
        except ConfigurationError as exc:
            run.status = "failed"
            run.error_code = exc.code
            run.error_message = exc.message
            _save_run(tracker, run)
            raise

    history = NullRunHistory()
    results: list[dict[str, Any]] = []
    for repeat in range(repeats):
        case_seed = seed + repeat
        for case in cases:
            evaluation: dict[str, Any] = {}

            def finish(attempt: ExperimentAttempt, case: BenchmarkCase = case) -> None:
                record = attempt.record
                evaluation.update(
                    evaluate_case(
                        case,
                        spec=attempt.spec,
                        circuit_json=record.circuit_spec,
                        counts=record.counts,
                        tolerance=suite.tolerance,
                    )
                )
                evaluation["repeat"] = repeat
                record.evaluation = dict(evaluation)

            try:
                with tracker.track(
                    source="benchmark",
                    endpoint=endpoint,
                    simulate=True,
                    llm_provider=provider.provider_name if uses_llm else None,
                    run_id=run.run_id,
                    benchmark_id=case.id,
                    benchmark_mode=mode,
                    on_finish=finish,
                ) as attempt:
                    if uses_llm:
                        await run_generation_and_simulation(
                            prompt=case.prompt,
                            shots=resolved_shots,
                            provider=provider,
                            settings=settings,
                            history=history,
                            seed=case_seed,
                        )
                    else:
                        probe.prompt(case.prompt)
                        run_simulation(
                            case.reference_spec,
                            shots=resolved_shots,
                            settings=settings,
                            history=history,
                            source="benchmark",
                            seed=case_seed,
                        )
            except Exception:
                # Already recorded on the experiment; the run continues with the next case.
                pass
            record = attempt.record
            results.append(
                {
                    "benchmark_id": case.id,
                    "repeat": repeat,
                    "seed": case_seed,
                    "experiment_id": record.id,
                    "status": record.status,
                    "error_stage": record.error_stage,
                    "error_code": record.error_code,
                    "error_message": record.error_message,
                    "generation_latency_ms": record.generation_latency_ms,
                    "simulation_latency_ms": record.simulation_latency_ms,
                    "circuit_spec": record.circuit_spec,
                    "counts": record.counts,
                    **{
                        key: evaluation.get(key)
                        for key in (
                            "state",
                            "generated",
                            "validated",
                            "structurally_matching",
                            "structural_checks",
                            "functionally_verified",
                            "exact_tvd",
                            "tolerance",
                            "exact_distribution",
                            "ideal_distribution",
                            "sampled_tvd",
                            "sampled_n",
                        )
                    },
                }
            )

    summary = summarize_cases(results)
    run.status = "completed"
    run.summary = {"label": MODE_LABELS[mode], **summary}
    _save_run(tracker, run)
    return {
        **run.to_dict(),
        "label": MODE_LABELS[mode],
        "tolerance": suite.tolerance,
        "stored": tracker.enabled,
        "cases": results,
    }


def _save_run(tracker: ExperimentTracker, run: BenchmarkRunRecord) -> None:
    if not tracker.enabled:
        return
    try:
        tracker.repository.add_run(run)
    except Exception as exc:
        logger.warning("benchmark run write failed: %s", type(exc).__name__)
