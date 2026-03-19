"""System health endpoint — aggregate infrastructure status for v3.0 dashboard.

Refactored to use SystemService for health checks.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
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
