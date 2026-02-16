"""FastAPI dependency injection for repository instances.

Endpoints use ``Depends(get_order_repo)`` etc. to obtain repository
objects backed by the application's asyncpg pool.  When the pool is
unavailable (tests, degraded mode) the dependencies raise HTTP 503.
"""
from __future__ import annotations

from fastapi import HTTPException, Request, status

from ..repositories.postgres import (
    PgBacktestResultRepository,
    PgFillRepository,
    PgMarginSnapshotRepository,
    PgMonteCarloResultRepository,
    PgOrderRepository,
    PgPaperTradingSessionRepository,
    PgPerformanceReportRepository,
    PgRiskSnapshotRepository,
    PgStrategyRepository,
    PgTradeLogRepository,
    PgUserRepository,
    PgWalkForwardResultRepository,
)

_SERVICE_UNAVAILABLE = HTTPException(
    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    detail="Database not available",
)


def _pool(request: Request):
    """Resolve the asyncpg pool from the application-level Database singleton."""
    # Import here to avoid circular references at module import time.
    from .. import main as main_module
    pool_db = getattr(main_module, "db", None)
    if pool_db is None or pool_db._pool is None:
        raise _SERVICE_UNAVAILABLE
    return pool_db.pool


# ── Repository factories (one per domain) ────────────────────────────

def get_order_repo(request: Request) -> PgOrderRepository:
    return PgOrderRepository(_pool(request))


def get_strategy_repo(request: Request) -> PgStrategyRepository:
    return PgStrategyRepository(_pool(request))


def get_user_repo(request: Request) -> PgUserRepository:
    return PgUserRepository(_pool(request))


def get_backtest_repo(request: Request) -> PgBacktestResultRepository:
    return PgBacktestResultRepository(_pool(request))


def get_walk_forward_repo(request: Request) -> PgWalkForwardResultRepository:
    return PgWalkForwardResultRepository(_pool(request))


def get_paper_trading_repo(request: Request) -> PgPaperTradingSessionRepository:
    return PgPaperTradingSessionRepository(_pool(request))


def get_monte_carlo_repo(request: Request) -> PgMonteCarloResultRepository:
    return PgMonteCarloResultRepository(_pool(request))


def get_risk_snapshot_repo(request: Request) -> PgRiskSnapshotRepository:
    return PgRiskSnapshotRepository(_pool(request))


def get_performance_report_repo(request: Request) -> PgPerformanceReportRepository:
    return PgPerformanceReportRepository(_pool(request))


def get_trade_log_repo(request: Request) -> PgTradeLogRepository:
    return PgTradeLogRepository(_pool(request))


def get_margin_snapshot_repo(request: Request) -> PgMarginSnapshotRepository:
    return PgMarginSnapshotRepository(_pool(request))


def get_fill_repo(request: Request) -> PgFillRepository:
    return PgFillRepository(_pool(request))


def get_db_pool(request: Request):
    """Return the raw asyncpg pool for direct queries (e.g. journal)."""
    return _pool(request)


def get_redis(request: Request):
    """Return the Redis client from app state (for CQRS read models)."""
    redis_client = getattr(request.app.state, "redis_client", None)
    if redis_client is None:
        raise _SERVICE_UNAVAILABLE
    return redis_client


def get_db_engine(request: Request):
    """Return the SQLAlchemy AsyncEngine from app state (for CQRS queries)."""
    engine = getattr(request.app.state, "db_engine", None)
    if engine is None:
        raise _SERVICE_UNAVAILABLE
    return engine
