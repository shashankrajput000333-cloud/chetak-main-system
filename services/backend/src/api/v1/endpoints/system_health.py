"""System health + pipeline observability endpoints for v3.0 dashboard.

Refactored to use SystemService for health checks and pipeline status.
"""
from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....services.base import SystemService
from ...deps import get_system_service

router = APIRouter()
system_limiter = rate_limiter.dependency("system_health", max_requests=30, window_seconds=60)


class ContainerStatus(BaseModel):
    name: str
    codename: str
    status: str = "unknown"
    port: int | None = None


class CeleryStatus(BaseModel):
    workers: int = 0
    active_tasks: int = 0
    queued_tasks: int = 0


class KafkaStatus(BaseModel):
    connected: bool = False
    consumer_lag: int = 0


class DatabaseStatus(BaseModel):
    connected: bool = False
    pool_size: int = 0
    pool_free: int = 0


class RedisStatus(BaseModel):
    connected: bool = False
    used_memory_mb: float = 0.0


class SystemHealthResponse(BaseModel):
    containers: list[ContainerStatus] = []
    celery: CeleryStatus = CeleryStatus()
    kafka: KafkaStatus = KafkaStatus()
    database: DatabaseStatus = DatabaseStatus()
    redis: RedisStatus = RedisStatus()
    overall: str = "unknown"


_SERVICES = [
    ("vault", "vault", 5432),
    ("pulse", "pulse", 6379),
    ("herald", "herald", 9092),
    ("scout", "scout", 8001),
    ("forge", "forge", 8000),
    ("brain", "brain", 8002),
    ("rider", "rider", 9100),
    ("arena", "arena", 8003),
    ("visor", "visor", 3000),
]


@router.get("/health", response_model=SystemHealthResponse)
async def get_system_health(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(system_limiter),
    svc: SystemService = Depends(get_system_service),
):
    """Aggregate system health from Redis, DB pool, and OMS heartbeat."""
    health = await svc.get_health()

    containers = [
        ContainerStatus(name=name, codename=codename, status="healthy", port=port)
        for name, codename, port in _SERVICES
    ]

    db_details = health.details.get("database", {})
    db_status = DatabaseStatus(
        connected=health.database,
        pool_size=db_details.get("pool_size", 0),
        pool_free=db_details.get("pool_free", 0),
    )

    return SystemHealthResponse(
        containers=containers,
        database=db_status,
        redis=RedisStatus(connected=health.redis),
        kafka=KafkaStatus(connected=health.kafka),
        overall=health.overall,
    )


# ── Pipeline Status ──────────────────────────────────────────


class PipelineTaskRecord(BaseModel):
    task_name: str = ""
    task_id: str = ""
    status: str = ""
    timestamp_ms: int = 0
    duration_ms: float = 0.0
    result_summary: dict = {}
    error: str | None = None
    skip_reason: str | None = None


class PipelineSummary(BaseModel):
    total: int = 0
    completed: int = 0
    failed: int = 0
    skipped: int = 0
    revoked: int = 0


class PipelineStatusResponse(BaseModel):
    date: str = ""
    tasks: list[PipelineTaskRecord] = []
    summary: PipelineSummary = PipelineSummary()


@router.get("/pipeline-status", response_model=PipelineStatusResponse)
async def get_pipeline_status(
    date: str | None = Query(
        None,
        description="Date in YYYY-MM-DD format. Defaults to today (UTC).",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    ),
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(system_limiter),
    svc: SystemService = Depends(get_system_service),
) -> PipelineStatusResponse:
    """Get all Celery task execution records for a given date.

    Records are written by worker signal handlers to Redis DB 3
    and retained for 7 days.
    """
    if date is None:
        date = datetime.now(UTC).strftime("%Y-%m-%d")

    result = await svc.get_pipeline_status(date)

    tasks = [PipelineTaskRecord(**t) for t in result.get("tasks", [])]
    summary_data = result.get("summary", {})

    return PipelineStatusResponse(
        date=result.get("date", date),
        tasks=tasks,
        summary=PipelineSummary(**summary_data),
    )


# ---------------------------------------------------------------------------
# Market session phase
# ---------------------------------------------------------------------------


class MarketSessionResponse(BaseModel):
    """Current NSE market session phase + metadata."""

    phase: str  # pre_market | open | post_market | closed
    trading_mode: str  # paper | live
    next_refresh_ms: int  # Client polling hint
    is_holiday: bool = False
    timestamp_ms: int = 0


@router.get("/market-session", response_model=MarketSessionResponse)
async def get_market_session() -> MarketSessionResponse:
    """Return current market phase, trading mode, and polling hint.

    No auth required — lightweight status check for frontend polling logic.
    """
    from chetak_config_common.clock import now_ms as _now_ms

    from ...schemas.common import (
        _REFRESH_MS,
        get_market_phase,
        get_trading_mode,
    )

    phase = get_market_phase()
    is_holiday = False
    try:
        from exchange_calendars import get_calendar

        cal = get_calendar("XNSE")
        import pandas as pd

        today = pd.Timestamp.now(tz="Asia/Kolkata").normalize()
        is_holiday = not cal.is_session(today)
    except Exception:
        pass  # exchange_calendars optional

    return MarketSessionResponse(
        phase=phase,
        trading_mode=get_trading_mode(),
        next_refresh_ms=_REFRESH_MS.get(phase, 300_000),
        is_holiday=is_holiday,
        timestamp_ms=_now_ms(),
    )
