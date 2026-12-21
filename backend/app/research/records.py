"""Plain record types shared by the tracker, repository, and API."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Literal

Source = Literal["live_llm", "file_prompt", "direct_simulate", "reference_example", "benchmark"]
SOURCES: tuple[str, ...] = (
    "live_llm",
    "file_prompt",
    "direct_simulate",
    "reference_example",
    "benchmark",
)
LLM_SOURCES = frozenset({"live_llm", "file_prompt"})

# Stage outcome values. "not_applicable" means the attempt never needed the
# stage (a direct simulation has no generation); "not_reached" means an earlier
# stage failed first.
GENERATION_STATUSES = ("succeeded", "failed", "not_applicable", "not_reached")
VALIDATION_STATUSES = ("passed", "failed", "not_reached")
SIMULATION_STATUSES = ("succeeded", "failed", "not_requested", "not_reached")


@dataclass
class ExperimentRecord:
    id: str
    created_at: datetime
    source: str
    status: str = "failed"
    endpoint: str | None = None
    http_status: int | None = None

    run_id: str | None = None
    benchmark_id: str | None = None
    benchmark_mode: str | None = None
    reference_id: str | None = None

    prompt: str | None = None
    input_meta: dict[str, Any] | None = None

    llm_provider: str | None = None
    llm_model: str | None = None
    llm_vision_model: str | None = None
    llm_attempts: int | None = None
    generation_status: str = "not_applicable"
    generation_latency_ms: float | None = None

    circuit_spec: Any | None = None
    validation_status: str = "not_reached"
    validation_errors: list[str] = field(default_factory=list)
    num_qubits: int | None = None
    num_clbits: int | None = None
    gate_count: int | None = None
    gate_counts: dict[str, int] | None = None
    depth: int | None = None

    simulation_status: str = "not_requested"
    shots: int | None = None
    seed: int | None = None
    counts: dict[str, int] | None = None
    probabilities: dict[str, float] | None = None
    simulation_latency_ms: float | None = None

    error_stage: str | None = None
    error_code: str | None = None
    error_message: str | None = None

    evaluation: dict[str, Any] | None = None
    app_version: str | None = None
    git_sha: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["created_at"] = self.created_at.isoformat()
        return data


@dataclass
class BenchmarkRunRecord:
    run_id: str
    created_at: datetime
    mode: str
    status: str
    benchmark_ids: list[str]
    shots: int
    seed: int | None
    repeats: int
    llm_provider: str | None = None
    llm_model: str | None = None
    summary: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    app_version: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["created_at"] = self.created_at.isoformat()
        return data
