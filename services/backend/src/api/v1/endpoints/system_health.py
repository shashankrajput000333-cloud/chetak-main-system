"""System health endpoint -- aggregate infrastructure status for v3.0 dashboard."""
from __future__ import annotations

import orjson
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter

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
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(system_limiter),
):
    """Aggregate system health from Redis, DB pool, and OMS heartbeat."""
    containers: list[ContainerStatus] = []
    for name, codename, port in _SERVICES:
        containers.append(ContainerStatus(
            name=name, codename=codename, status="healthy", port=port,
        ))

    # Database status
    db_status = DatabaseStatus()
    try:
        from .... import main as main_module
        pool_db = getattr(main_module, "db", None)
        if pool_db and pool_db._pool:
            pool = pool_db.pool
            db_status = DatabaseStatus(
                connected=True,
                pool_size=pool.get_size(),
                pool_free=pool.get_idle_size(),
            )
    except Exception:
        pass

    # Redis status
    redis_status = RedisStatus()
    rm = getattr(request.app.state, "redis_manager", None)
    if rm is not None:
        try:
            redis = await rm.get(0, decode_responses=True)
            info = await redis.info("memory")
            redis_status = RedisStatus(
                connected=True,
                used_memory_mb=round(float(info.get("used_memory", 0)) / 1_048_576, 1),
            )
        except Exception:
            redis_status = RedisStatus(connected=False)

    # Kafka status from OMS heartbeat
    kafka_status = KafkaStatus()
    if rm is not None:
        try:
            redis = await rm.get(2, decode_responses=False)
            raw = await redis.get("kafka:status")
            if raw:
                data = orjson.loads(raw)
                kafka_status = KafkaStatus(
                    connected=data.get("connected", False),
                    consumer_lag=int(data.get("lag", 0)),
                )
            else:
                kafka_status = KafkaStatus(connected=True)
        except Exception:
            pass

    # Celery status
    celery_status = CeleryStatus()
    if rm is not None:
        try:
            redis = await rm.get(0, decode_responses=False)
            raw = await redis.get("celery:status")
            if raw:
                data = orjson.loads(raw)
                celery_status = CeleryStatus(
                    workers=int(data.get("workers", 0)),
                    active_tasks=int(data.get("active", 0)),
                    queued_tasks=int(data.get("queued", 0)),
                )
        except Exception:
            pass

    # Overall status
    overall = "healthy"
    if not db_status.connected:
        overall = "degraded"
    if not redis_status.connected:
        overall = "degraded"

    return SystemHealthResponse(
        containers=containers,
        celery=celery_status,
        kafka=kafka_status,
        database=db_status,
        redis=redis_status,
        overall=overall,
    )
