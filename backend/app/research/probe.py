"""Hooks the workflow calls to report progress to the open experiment attempt.

Every function is a no-op when no attempt is open and never raises, so the
workflow behaves exactly as before when tracking is off or broken.
"""

from __future__ import annotations

import copy
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from app.research.tracker import current_attempt

if TYPE_CHECKING:
    from app.quantum.simulator import SimulationOutput
    from app.schemas.circuit import CircuitSpec
    from app.services.extraction import Upload
    from app.services.generation import GeneratedCircuit

logger = logging.getLogger(__name__)


def _safely(function: Any) -> Any:
    def wrapper(*args: Any, **kwargs: Any) -> None:
        try:
            function(*args, **kwargs)
        except Exception as exc:
            logger.warning("experiment probe %s failed: %s", function.__name__, type(exc).__name__)

    wrapper.__name__ = function.__name__
    wrapper.__doc__ = function.__doc__
    return wrapper


@contextmanager
def stage(name: str) -> Iterator[None]:
    """Mark the attempt's current stage and time it. Exceptions pass through."""
    attempt = current_attempt()
    if attempt is not None:
        try:
            attempt.begin_stage(name)
        except Exception:
            attempt = None
    try:
        yield
    finally:
        if attempt is not None:
            try:
                attempt.end_stage(name)
            except Exception:
                pass


@_safely
def prompt(text: str) -> None:
    attempt = current_attempt()
    if attempt is not None and attempt.record.prompt is None:
        attempt.record.prompt = text


@_safely
def file_input(upload: Upload, instructions: str | None) -> None:
    """Type and size only. The bytes and the filename are never recorded."""
    attempt = current_attempt()
    if attempt is None:
        return
    attempt.record.input_meta = {
        "media_type": upload.media_type,
        "size_bytes": len(upload.data),
        "instructions": instructions,
    }


@_safely
def extraction(result: dict[str, Any]) -> None:
    attempt = current_attempt()
    if attempt is None:
        return
    record = attempt.record
    record.prompt = result.get("text") or None
    record.input_meta = {
        **(record.input_meta or {}),
        "extraction_method": result.get("method"),
        "extraction_truncated": result.get("truncated"),
        "pages_read": result.get("pages_read"),
        "total_pages": result.get("total_pages"),
    }
    if result.get("method") in {"pdf_vision", "image_vision"}:
        record.llm_vision_model = attempt.vision_model


@_safely
def generated(result: GeneratedCircuit) -> None:
    attempt = current_attempt()
    if attempt is None:
        return
    record = attempt.record
    record.generation_status = "succeeded"
    record.llm_provider = result.provider
    record.llm_model = result.model
    record.llm_attempts = result.attempts
    _validated(attempt, result.spec)


@_safely
def submitted_spec(payload: Any) -> None:
    """A spec sent directly to /simulate (or a benchmark reference spec)."""
    attempt = current_attempt()
    if attempt is None:
        return
    attempt.record.circuit_spec = copy.deepcopy(payload) if isinstance(payload, dict) else payload


@_safely
def validated(spec: CircuitSpec) -> None:
    attempt = current_attempt()
    if attempt is not None:
        _validated(attempt, spec)


def _validated(attempt: Any, spec: CircuitSpec) -> None:
    from app.research.metrics import circuit_stats

    record = attempt.record
    attempt.spec = spec
    public = spec.public_dict()
    record.circuit_spec = public
    record.validation_status = "passed"
    record.validation_errors = []
    for key, value in circuit_stats(spec).items():
        setattr(record, key, value)
    if record.source == "direct_simulate":
        reference = _reference_lookup().get(_spec_key(public))
        if reference is not None:
            record.source = "reference_example"
            record.reference_id = reference


@_safely
def simulated(output: SimulationOutput, seed: int | None) -> None:
    attempt = current_attempt()
    if attempt is None:
        return
    record = attempt.record
    record.simulation_status = "succeeded"
    record.shots = output.shots
    record.seed = seed
    record.counts = dict(output.counts)
    record.probabilities = dict(output.probabilities)


@_safely
def simulation_requested(shots: int, seed: int | None) -> None:
    attempt = current_attempt()
    if attempt is None:
        return
    attempt.record.shots = shots
    attempt.record.seed = seed


def _spec_key(public: dict[str, Any]) -> str:
    import json

    return json.dumps(public, sort_keys=True)


@lru_cache(maxsize=1)
def _reference_lookup() -> dict[str, str]:
    from app.quantum.examples import EXAMPLE_PROMPTS, validated_example_spec

    return {
        _spec_key(validated_example_spec(example.spec).public_dict()): example.id
        for example in EXAMPLE_PROMPTS
        if example.spec is not None
    }
