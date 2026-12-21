"""Repository boundary for experiment records.

The SQLAlchemy implementation targets SQLite by default. RESEARCH_DB_PATH may
also be a full SQLAlchemy URL (for example postgresql+psycopg://...), so moving
to Postgres needs a driver and a URL, not new code.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass, fields
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from sqlalchemy import Select, and_, create_engine, func, or_, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.research.models import Base, BenchmarkRunRow, ExperimentRow
from app.research.records import BenchmarkRunRecord, ExperimentRecord

logger = logging.getLogger(__name__)

_EXPERIMENT_FIELDS = tuple(item.name for item in fields(ExperimentRecord))
_RUN_FIELDS = tuple(item.name for item in fields(BenchmarkRunRecord))


@dataclass(frozen=True)
class ExperimentFilter:
    source: str | None = None
    status: str | None = None
    run_id: str | None = None
    since: datetime | None = None
    until: datetime | None = None


class ExperimentRepository(Protocol):
    def add(self, record: ExperimentRecord) -> None: ...

    def get(self, experiment_id: str) -> ExperimentRecord | None: ...

    def list(
        self, filters: ExperimentFilter, *, limit: int, offset: int
    ) -> tuple[list[ExperimentRecord], int]: ...

    def iter_all(
        self, filters: ExperimentFilter, *, batch_size: int = 500
    ) -> Iterator[ExperimentRecord]: ...

    def add_run(self, run: BenchmarkRunRecord) -> None: ...

    def get_run(self, run_id: str) -> BenchmarkRunRecord | None: ...

    def list_runs(self, *, limit: int) -> list[BenchmarkRunRecord]: ...


class NullExperimentRepository:
    """Used when tracking is disabled or the database cannot be opened."""

    def add(self, record: ExperimentRecord) -> None:
        return None

    def get(self, experiment_id: str) -> ExperimentRecord | None:
        return None

    def list(
        self, filters: ExperimentFilter, *, limit: int, offset: int
    ) -> tuple[list[ExperimentRecord], int]:
        return [], 0

    def iter_all(
        self, filters: ExperimentFilter, *, batch_size: int = 500
    ) -> Iterator[ExperimentRecord]:
        return iter(())

    def add_run(self, run: BenchmarkRunRecord) -> None:
        return None

    def get_run(self, run_id: str) -> BenchmarkRunRecord | None:
        return None

    def list_runs(self, *, limit: int) -> list[BenchmarkRunRecord]:
        return []


def database_url(path_or_url: str) -> str:
    if "://" in path_or_url:
        return path_or_url
    if path_or_url == ":memory:":
        return "sqlite://"
    path = Path(path_or_url).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{path.as_posix()}"


def _apply_filters(statement: Select[Any], filters: ExperimentFilter) -> Select[Any]:
    if filters.source:
        statement = statement.where(ExperimentRow.source == filters.source)
    if filters.status:
        statement = statement.where(ExperimentRow.status == filters.status)
    if filters.run_id:
        statement = statement.where(ExperimentRow.run_id == filters.run_id)
    if filters.since:
        statement = statement.where(ExperimentRow.created_at >= filters.since)
    if filters.until:
        statement = statement.where(ExperimentRow.created_at <= filters.until)
    return statement


def _to_experiment(row: ExperimentRow) -> ExperimentRecord:
    values = {name: getattr(row, name) for name in _EXPERIMENT_FIELDS}
    values["validation_errors"] = list(values["validation_errors"] or [])
    return ExperimentRecord(**values)


def _to_run(row: BenchmarkRunRow) -> BenchmarkRunRecord:
    return BenchmarkRunRecord(**{name: getattr(row, name) for name in _RUN_FIELDS})


class SqlAlchemyExperimentRepository:
    def __init__(self, path_or_url: str) -> None:
        url = database_url(path_or_url)
        connect_args: dict[str, Any] = {}
        if url.startswith("sqlite"):
            connect_args = {"check_same_thread": False, "timeout": 15}
        self.engine: Engine = create_engine(url, connect_args=connect_args, future=True)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)
        self.create_schema()

    def create_schema(self) -> None:
        Base.metadata.create_all(self.engine)

    def _session(self) -> Session:
        return self._sessions()

    def add(self, record: ExperimentRecord) -> None:
        values = {name: getattr(record, name) for name in _EXPERIMENT_FIELDS}
        with self._session() as session, session.begin():
            session.add(ExperimentRow(**values))

    def get(self, experiment_id: str) -> ExperimentRecord | None:
        with self._session() as session:
            row = session.get(ExperimentRow, experiment_id)
            return _to_experiment(row) if row is not None else None

    def list(
        self, filters: ExperimentFilter, *, limit: int, offset: int
    ) -> tuple[list[ExperimentRecord], int]:
        with self._session() as session:
            total = session.scalar(
                _apply_filters(select(func.count()).select_from(ExperimentRow), filters)
            )
            statement = (
                _apply_filters(select(ExperimentRow), filters)
                .order_by(ExperimentRow.created_at.desc(), ExperimentRow.id.desc())
                .limit(limit)
                .offset(offset)
            )
            rows = session.scalars(statement).all()
            return [_to_experiment(row) for row in rows], int(total or 0)

    def iter_all(
        self, filters: ExperimentFilter, *, batch_size: int = 500
    ) -> Iterator[ExperimentRecord]:
        """Oldest first, in keyset-paginated batches so exports never load everything."""
        last: tuple[datetime, str] | None = None
        while True:
            statement = _apply_filters(select(ExperimentRow), filters)
            if last is not None:
                created_at, row_id = last
                statement = statement.where(
                    or_(
                        ExperimentRow.created_at > created_at,
                        and_(ExperimentRow.created_at == created_at, ExperimentRow.id > row_id),
                    )
                )
            statement = statement.order_by(
                ExperimentRow.created_at.asc(), ExperimentRow.id.asc()
            ).limit(batch_size)
            with self._session() as session:
                batch = [_to_experiment(row) for row in session.scalars(statement).all()]
            if not batch:
                return
            yield from batch
            last = (batch[-1].created_at, batch[-1].id)
            if len(batch) < batch_size:
                return

    def add_run(self, run: BenchmarkRunRecord) -> None:
        values = {name: getattr(run, name) for name in _RUN_FIELDS}
        with self._session() as session, session.begin():
            session.merge(BenchmarkRunRow(**values))

    def get_run(self, run_id: str) -> BenchmarkRunRecord | None:
        with self._session() as session:
            row = session.get(BenchmarkRunRow, run_id)
            return _to_run(row) if row is not None else None

    def list_runs(self, *, limit: int) -> list[BenchmarkRunRecord]:
        with self._session() as session:
            statement = (
                select(BenchmarkRunRow)
                .order_by(BenchmarkRunRow.created_at.desc())
                .limit(limit)
            )
            return [_to_run(row) for row in session.scalars(statement).all()]


def build_repository(enabled: bool, path_or_url: str) -> ExperimentRepository:
    if not enabled:
        return NullExperimentRepository()
    try:
        return SqlAlchemyExperimentRepository(path_or_url)
    except Exception as exc:
        logger.warning(
            "research tracking disabled because the database could not be opened: %s",
            type(exc).__name__,
        )
        return NullExperimentRepository()
