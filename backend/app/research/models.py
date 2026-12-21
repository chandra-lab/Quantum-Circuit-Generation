"""SQLAlchemy models for experiment records and benchmark runs.

Only portable column types are used (JSON, DateTime, Text), so the same models
work on SQLite and on Postgres.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, DateTime, Float, Integer, String, Text
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    """Store UTC. SQLite has no time zone type, so it gets naive UTC values."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        value = value.astimezone(timezone.utc)
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class Base(DeclarativeBase):
    pass


class ExperimentRow(Base):
    __tablename__ = "experiments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)
    source: Mapped[str] = mapped_column(String(32), index=True)
    endpoint: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16), index=True)
    http_status: Mapped[int | None] = mapped_column(Integer)

    run_id: Mapped[str | None] = mapped_column(String(36), index=True)
    benchmark_id: Mapped[str | None] = mapped_column(String(64))
    benchmark_mode: Mapped[str | None] = mapped_column(String(16))
    reference_id: Mapped[str | None] = mapped_column(String(64))

    prompt: Mapped[str | None] = mapped_column(Text)
    input_meta: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    llm_provider: Mapped[str | None] = mapped_column(String(64))
    llm_model: Mapped[str | None] = mapped_column(String(128))
    llm_vision_model: Mapped[str | None] = mapped_column(String(128))
    llm_attempts: Mapped[int | None] = mapped_column(Integer)
    generation_status: Mapped[str] = mapped_column(String(16))
    generation_latency_ms: Mapped[float | None] = mapped_column(Float)

    circuit_spec: Mapped[Any | None] = mapped_column(JSON)
    validation_status: Mapped[str] = mapped_column(String(16))
    validation_errors: Mapped[list[str] | None] = mapped_column(JSON)
    num_qubits: Mapped[int | None] = mapped_column(Integer)
    num_clbits: Mapped[int | None] = mapped_column(Integer)
    gate_count: Mapped[int | None] = mapped_column(Integer)
    gate_counts: Mapped[dict[str, int] | None] = mapped_column(JSON)
    depth: Mapped[int | None] = mapped_column(Integer)

    simulation_status: Mapped[str] = mapped_column(String(16))
    shots: Mapped[int | None] = mapped_column(Integer)
    seed: Mapped[int | None] = mapped_column(Integer)
    counts: Mapped[dict[str, int] | None] = mapped_column(JSON)
    probabilities: Mapped[dict[str, float] | None] = mapped_column(JSON)
    simulation_latency_ms: Mapped[float | None] = mapped_column(Float)

    error_stage: Mapped[str | None] = mapped_column(String(32))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)

    evaluation: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    app_version: Mapped[str | None] = mapped_column(String(32))
    git_sha: Mapped[str | None] = mapped_column(String(64))


class BenchmarkRunRow(Base):
    __tablename__ = "benchmark_runs"

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)
    mode: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    benchmark_ids: Mapped[list[str]] = mapped_column(JSON)
    shots: Mapped[int] = mapped_column(Integer)
    seed: Mapped[int | None] = mapped_column(Integer)
    repeats: Mapped[int] = mapped_column(Integer)
    llm_provider: Mapped[str | None] = mapped_column(String(64))
    llm_model: Mapped[str | None] = mapped_column(String(128))
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)
    app_version: Mapped[str | None] = mapped_column(String(32))
