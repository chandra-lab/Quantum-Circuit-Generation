"""Read and run endpoints under /api/research."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse

from app.core.errors import AppError
from app.research.benchmarks.definitions import load_suite
from app.research.benchmarks.runner import MODE_LABELS, run_benchmarks
from app.research.evaluation import build_summary
from app.research.repository import ExperimentFilter
from app.research.schemas import (
    BenchmarkCatalog,
    BenchmarkRunRequest,
    BenchmarkRunResult,
    ExperimentOut,
    ExperimentPage,
    SourceName,
    StatusName,
)
from app.research.tracker import ExperimentTracker

router = APIRouter(prefix="/research", tags=["research"])

MAX_PAGE = 200
RECENT_RUNS = 10


def _tracker(request: Request) -> ExperimentTracker:
    return request.app.state.research


def _enabled_tracker(request: Request) -> ExperimentTracker:
    tracker = _tracker(request)
    if not tracker.enabled:
        raise AppError(
            503,
            "research_tracking_disabled",
            "Research tracking is disabled or its database could not be opened. "
            "Set RESEARCH_TRACKING_ENABLED=true and check RESEARCH_DB_PATH.",
        )
    return tracker


def _filters(
    source: str | None,
    status: str | None,
    run_id: str | None,
    since: datetime | None,
    until: datetime | None,
) -> ExperimentFilter:
    if since and until and since > until:
        raise AppError(400, "invalid_time_range", "since must not be later than until.")
    return ExperimentFilter(source=source, status=status, run_id=run_id, since=since, until=until)


@router.get("/experiments", response_model=ExperimentPage)
def list_experiments(
    request: Request,
    source: SourceName | None = None,
    status: StatusName | None = None,
    run_id: str | None = Query(default=None, max_length=36),
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=MAX_PAGE),
    offset: int = Query(default=0, ge=0),
) -> dict[str, object]:
    tracker = _enabled_tracker(request)
    items, total = tracker.repository.list(
        _filters(source, status, run_id, since, until), limit=limit, offset=offset
    )
    return {
        "items": [item.to_dict() for item in items],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/experiments/{experiment_id}", response_model=ExperimentOut)
def get_experiment(experiment_id: str, request: Request) -> dict[str, object]:
    record = _enabled_tracker(request).repository.get(experiment_id)
    if record is None:
        raise AppError(404, "experiment_not_found", "No experiment has this id.")
    return record.to_dict()


@router.get("/summary")
def summary(
    request: Request,
    source: SourceName | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> dict[str, object]:
    tracker = _enabled_tracker(request)
    return build_summary(tracker.repository, _filters(source, None, None, since, until))


@router.get("/benchmarks", response_model=BenchmarkCatalog)
def benchmarks(request: Request) -> dict[str, object]:
    tracker = _tracker(request)
    suite = load_suite()
    runs = tracker.repository.list_runs(limit=RECENT_RUNS) if tracker.enabled else []
    return {
        "tracking_enabled": tracker.enabled,
        "version": suite.version,
        "tolerance": suite.tolerance,
        "validation_criteria": suite.validation_criteria,
        "modes": MODE_LABELS,
        "cases": [case.public_dict() for case in suite.cases],
        "recent_runs": [run.to_dict() for run in runs],
    }


@router.post("/benchmarks/run", response_model=BenchmarkRunResult)
async def run_benchmark(body: BenchmarkRunRequest, request: Request) -> dict[str, object]:
    return await run_benchmarks(
        tracker=_tracker(request),
        provider=request.app.state.llm,
        settings=request.app.state.settings,
        mode=body.mode,
        benchmark_ids=body.benchmark_ids,
        shots=body.shots,
        seed=body.seed,
        repeats=body.repeats,
    )


@router.get("/export/jsonl")
def export_jsonl(
    request: Request,
    source: SourceName | None = None,
    status: StatusName | None = None,
    run_id: str | None = Query(default=None, max_length=36),
    since: datetime | None = None,
    until: datetime | None = None,
) -> StreamingResponse:
    tracker = _enabled_tracker(request)
    filters = _filters(source, status, run_id, since, until)

    def lines() -> Iterator[str]:
        for record in tracker.repository.iter_all(filters):
            yield json.dumps(record.to_dict(), separators=(",", ":"), sort_keys=True) + "\n"

    return StreamingResponse(
        lines(),
        media_type="application/x-ndjson",
        headers={"Content-Disposition": 'attachment; filename="experiments.jsonl"'},
    )
