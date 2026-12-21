"""One experiment record per attempt, saved even when the attempt fails.

`ExperimentTracker.track()` opens an attempt and makes it the current one for
the running request (a ContextVar). Workflow code reports what happened through
the functions in `app.research.probe`, which do nothing when no attempt is open.
Saving can fail; that is logged and never reaches the caller.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

from app.core.config import Settings
from app.core.errors import AppError, CircuitValidationError, ConfigurationError
from app.research.records import ExperimentRecord
from app.research.repository import ExperimentRepository, NullExperimentRepository
from app.schemas.circuit import CircuitSpec

logger = logging.getLogger(__name__)

APP_VERSION = "0.1.0"
REDACTED = "[REDACTED]"

_current: ContextVar[ExperimentAttempt | None] = ContextVar("research_attempt", default=None)


def current_attempt() -> ExperimentAttempt | None:
    return _current.get()


class ExperimentAttempt:
    def __init__(self, record: ExperimentRecord, *, vision_model: str | None) -> None:
        self.record = record
        self.stage = "request"
        self.spec: CircuitSpec | None = None
        self.vision_model = vision_model
        self._started: dict[str, float] = {}

    def begin_stage(self, name: str) -> None:
        self.stage = name
        self._started[name] = time.perf_counter()

    def end_stage(self, name: str) -> float | None:
        started = self._started.pop(name, None)
        if started is None:
            return None
        elapsed = round((time.perf_counter() - started) * 1000.0, 3)
        if name == "generation":
            self.record.generation_latency_ms = elapsed
        elif name == "simulation":
            self.record.simulation_latency_ms = elapsed
        return elapsed

    def succeed(self) -> None:
        self.record.status = "succeeded"
        self.record.http_status = 200
        self.record.error_stage = None

    def fail(self, exc: BaseException) -> None:
        record = self.record
        record.status = "failed"
        stage = self.stage
        if isinstance(exc, ConfigurationError):
            stage = "configuration"
        elif isinstance(exc, CircuitValidationError):
            stage = "validation"

        if isinstance(exc, AppError):
            record.error_code = exc.code
            record.error_message = exc.message
            record.http_status = exc.status_code
        elif isinstance(exc, Exception):
            record.error_code = "internal_error"
            record.error_message = type(exc).__name__
            record.http_status = 500
        else:
            record.error_code = "cancelled"
            record.error_message = type(exc).__name__
        record.error_stage = stage

        if isinstance(exc, CircuitValidationError):
            if record.circuit_spec is None and isinstance(exc.extra.get("spec"), dict):
                record.circuit_spec = exc.extra["spec"]
            record.validation_status = "failed"
            record.validation_errors = list(exc.details)
            if record.generation_status == "not_reached" and self.stage == "generation":
                # The model answered with JSON that failed validation after all retries.
                record.generation_status = "succeeded"
        elif stage == "generation":
            record.generation_status = "failed"
        elif stage == "simulation":
            record.simulation_status = "failed"


class ExperimentTracker:
    def __init__(self, repository: ExperimentRepository, settings: Settings) -> None:
        self.repository = repository
        self.settings = settings

    @property
    def enabled(self) -> bool:
        return not isinstance(self.repository, NullExperimentRepository)

    def new_attempt(
        self,
        *,
        source: str,
        endpoint: str | None,
        simulate: bool,
        llm_provider: str | None = None,
        **fields: Any,
    ) -> ExperimentAttempt:
        uses_llm = llm_provider is not None
        record = ExperimentRecord(
            id=str(uuid.uuid4()),
            created_at=datetime.now(timezone.utc),
            source=source,
            endpoint=endpoint,
            llm_provider=llm_provider,
            llm_model=self.settings.groq_model if uses_llm else None,
            generation_status="not_reached" if uses_llm else "not_applicable",
            simulation_status="not_reached" if simulate else "not_requested",
            app_version=APP_VERSION,
            git_sha=self.settings.git_sha or None,
            **fields,
        )
        return ExperimentAttempt(
            record,
            vision_model=self.settings.groq_vision_model if uses_llm else None,
        )

    @contextmanager
    def track(
        self,
        *,
        source: str,
        endpoint: str | None = None,
        simulate: bool = True,
        llm_provider: str | None = None,
        on_finish: Callable[[ExperimentAttempt], None] | None = None,
        **fields: Any,
    ) -> Iterator[ExperimentAttempt]:
        attempt = self.new_attempt(
            source=source,
            endpoint=endpoint,
            simulate=simulate,
            llm_provider=llm_provider,
            **fields,
        )
        token = _current.set(attempt)
        try:
            yield attempt
        except Exception as exc:
            _guard(attempt.fail, exc)
            raise
        except BaseException as exc:
            _guard(attempt.fail, exc)
            raise
        else:
            _guard(attempt.succeed)
        finally:
            try:
                _current.reset(token)
            except ValueError:
                _current.set(None)
            if on_finish is not None:
                _guard(on_finish, attempt)
            self.save(attempt.record)

    def save(self, record: ExperimentRecord) -> None:
        if not self.enabled:
            return
        try:
            scrub_secrets(record, self._secrets())
            self.repository.add(record)
        except Exception as exc:
            logger.warning("experiment record write failed: %s", type(exc).__name__)

    def _secrets(self) -> list[str]:
        return [value for value in (self.settings.groq_api_key,) if value]


def _guard(function: Callable[..., None], *args: Any) -> None:
    try:
        function(*args)
    except Exception as exc:
        logger.warning("experiment tracking step failed: %s", type(exc).__name__)


def _scrub(value: Any, secrets: list[str]) -> Any:
    if isinstance(value, str):
        for secret in secrets:
            value = value.replace(secret, REDACTED)
        return value
    if isinstance(value, dict):
        return {_scrub(key, secrets): _scrub(item, secrets) for key, item in value.items()}
    if isinstance(value, list):
        return [_scrub(item, secrets) for item in value]
    return value


def scrub_secrets(record: ExperimentRecord, secrets: list[str]) -> None:
    """Defense in depth: nothing recorded should hold a key, but strip it if it does."""
    if not secrets:
        return
    for name, value in vars(record).items():
        if isinstance(value, (str, dict, list)):
            setattr(record, name, _scrub(value, secrets))
