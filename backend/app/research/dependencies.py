"""FastAPI dependency that wraps one circuit request in one experiment attempt.

Attach with `dependencies=[Depends(track_experiment(...))]`. Exceptions from the
handler pass through unchanged, so status codes and bodies are not affected.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable
from typing import Any

from fastapi import Request, Response

from app.research.records import LLM_SOURCES
from app.research.tracker import ExperimentTracker

logger = logging.getLogger(__name__)

EXPERIMENT_ID_HEADER = "X-Experiment-Id"


def track_experiment(source: str, *, simulate: bool) -> Callable[..., Any]:
    async def dependency(request: Request, response: Response) -> AsyncIterator[None]:
        tracker: ExperimentTracker | None = getattr(request.app.state, "research", None)
        if tracker is None:
            yield
            return
        provider_name = None
        if source in LLM_SOURCES:
            provider_name = getattr(request.app.state.llm, "provider_name", None) or "unknown"
        with tracker.track(
            source=source,
            endpoint=request.url.path,
            simulate=simulate,
            llm_provider=provider_name,
        ) as attempt:
            if tracker.enabled:
                try:
                    response.headers[EXPERIMENT_ID_HEADER] = attempt.record.id
                except Exception:
                    logger.warning("could not set the experiment id header")
            yield

    return dependency
