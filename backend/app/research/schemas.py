"""Pydantic schemas for the /api/research endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SourceName = Literal["live_llm", "file_prompt", "direct_simulate", "reference_example", "benchmark"]
StatusName = Literal["succeeded", "failed"]
ModeName = Literal["reference", "llm"]


class ExperimentSummaryOut(BaseModel):
    id: str
    created_at: datetime
    source: str
    status: str
    endpoint: str | None
    http_status: int | None
    run_id: str | None
    benchmark_id: str | None
    benchmark_mode: str | None
    reference_id: str | None
    prompt: str | None
    llm_provider: str | None
    llm_model: str | None
    generation_status: str
    validation_status: str
    simulation_status: str
    num_qubits: int | None
    gate_count: int | None
    depth: int | None
    shots: int | None
    generation_latency_ms: float | None
    simulation_latency_ms: float | None
    error_stage: str | None
    error_code: str | None


class ExperimentOut(ExperimentSummaryOut):
    input_meta: dict[str, Any] | None
    llm_vision_model: str | None
    llm_attempts: int | None
    circuit_spec: Any | None
    validation_errors: list[str]
    num_clbits: int | None
    gate_counts: dict[str, int] | None
    seed: int | None
    counts: dict[str, int] | None
    probabilities: dict[str, float] | None
    error_message: str | None
    evaluation: dict[str, Any] | None
    app_version: str | None
    git_sha: str | None


class ExperimentPage(BaseModel):
    items: list[ExperimentSummaryOut]
    total: int
    limit: int
    offset: int


class BenchmarkRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    benchmark_ids: list[str] | None = Field(default=None, max_length=20)
    mode: ModeName = "reference"
    shots: int | None = None
    seed: int | None = Field(default=None, ge=0, le=2**31 - 16)
    repeats: int = Field(default=1, ge=1, le=10)


class BenchmarkRunOut(BaseModel):
    run_id: str
    created_at: datetime
    mode: str
    status: str
    benchmark_ids: list[str]
    shots: int
    seed: int | None
    repeats: int
    llm_provider: str | None
    llm_model: str | None
    summary: dict[str, Any] | None
    error_code: str | None
    error_message: str | None
    app_version: str | None


class BenchmarkRunResult(BenchmarkRunOut):
    label: str
    tolerance: float
    stored: bool
    cases: list[dict[str, Any]]


class BenchmarkCatalog(BaseModel):
    tracking_enabled: bool
    version: int
    tolerance: float
    validation_criteria: dict[str, Any]
    modes: dict[str, str]
    cases: list[dict[str, Any]]
    recent_runs: list[BenchmarkRunOut]
