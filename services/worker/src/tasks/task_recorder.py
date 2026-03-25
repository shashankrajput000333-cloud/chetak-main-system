"""Pipeline task execution recorder.

Records every Celery task's execution (completed/failed/revoked + result
summary) to a queryable Redis list for the Pipeline Observatory UI.

Signal handlers are auto-registered when this module is imported (via
``tasks/__init__.py``).  Each task run appends a JSON record to::

    pipeline:tasks:{YYYY-MM-DD}   (Redis DB 3, 7-day TTL)

The backend ``GET /api/v1/system/pipeline-status`` reads these lists.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import orjson
from celery.signals import task_failure, task_postrun, task_revoked

from chetak_config_common.clock import now_ms

logger = logging.getLogger(__name__)

REDIS_KEY_PREFIX = "pipeline:tasks"
TTL_SECONDS = 7 * 86_400  # 7 days


def _build_record(
    task_name: str,
    task_id: str,
    status: str,
    *,
    duration_ms: float = 0.0,
    result_summary: dict[str, Any] | None = None,
    error: str | None = None,
    skip_reason: str | None = None,
) -> bytes:
    """Build a JSON-serialised task execution record."""
    record = {
        "task_name": task_name,
        "task_id": task_id,
        "status": status,
        "timestamp_ms": now_ms(),
        "duration_ms": round(duration_ms, 1),
        "result_summary": result_summary or {},
        "error": error,
        "skip_reason": skip_reason,
    }
    return orjson.dumps(record)


def _write_record(record_bytes: bytes) -> None:
    """Persist a task record to Redis DB 3 (best-effort, non-blocking)."""
    import asyncio

    from ..db import get_redis

    date_str = datetime.now(UTC).strftime("%Y-%m-%d")
    key = f"{REDIS_KEY_PREFIX}:{date_str}"

    async def _push() -> None:
        r = await get_redis("cache")
        try:
            await r.rpush(key, record_bytes)
            await r.expire(key, TTL_SECONDS)
        finally:
            await r.aclose()

    try:
        asyncio.run(_push())
    except Exception:
        logger.debug("Failed to write task record to Redis", exc_info=True)


# ---------------------------------------------------------------------------
# Celery signal handlers
# ---------------------------------------------------------------------------


@task_postrun.connect
def on_task_postrun(
    sender: Any = None,
    task_id: str | None = None,
    retval: Any = None,
    state: str | None = None,
    **_kwargs: Any,
) -> None:
    """Record successful (or retried) task completion."""
    if sender is None or task_id is None:
        return
    task_name = getattr(sender, "name", None) or str(sender)

    # Extract a summary dict from the return value
    if isinstance(retval, dict):
        summary = {k: v for k, v in retval.items() if isinstance(v, (str, int, float, bool, type(None)))}
        # Truncate large summaries
        if len(summary) > 20:
            summary = dict(list(summary.items())[:20])
    else:
        text = str(retval)[:200] if retval is not None else ""
        summary = {"result": text} if text else {}

    status = "completed" if state == "SUCCESS" else (state or "completed").lower()
    record = _build_record(task_name, task_id, status=status, result_summary=summary)
    _write_record(record)


@task_failure.connect
def on_task_failure(
    sender: Any = None,
    task_id: str | None = None,
    exception: BaseException | None = None,
    **_kwargs: Any,
) -> None:
    """Record a failed task execution."""
    if sender is None:
        return
    task_name = getattr(sender, "name", None) or str(sender)
    tid = task_id or "unknown"
    error_text = str(exception)[:500] if exception else "unknown error"
    record = _build_record(task_name, tid, status="failed", error=error_text)
    _write_record(record)


@task_revoked.connect
def on_task_revoked(
    sender: Any = None,
    request: Any = None,
    terminated: bool = False,
    **_kwargs: Any,
) -> None:
    """Record a revoked/cancelled task."""
    task_name = getattr(sender, "name", None) or str(sender) if sender else "unknown"
    task_id = getattr(request, "id", None) or "unknown"
    record = _build_record(task_name, task_id, status="revoked")
    _write_record(record)
