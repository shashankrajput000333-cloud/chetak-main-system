"""FastAPI dependency injection for repository and service instances.

Endpoints use ``Depends(get_strategy_service)`` etc. to obtain service
objects with all dependencies pre-wired.  When the pool is unavailable
(tests, degraded mode) the dependencies raise HTTP 503.

Architecture:
    Endpoint → Depends(get_*_service) → ServiceImpl(repos, redis_adapter)
    Endpoint → Depends(get_*_repo) → PgRepository(pool)   [legacy, OMS internals]
"""
from __future__ import annotations

from fastapi import HTTPException, Request, status

from ..repositories.base import (
    BacktestResultRepository,
    BulkRepository,
    FillRepository,
    MarginSnapshotRepository,
    MonteCarloResultRepository,
    OrderRepository,
    PaperTradingSessionRepository,
    PerformanceReportRepository,
    RiskSnapshotRepository,
    StrategyRepository,
    TradeLogRepository,
    UserRepository,
    WalkForwardResultRepository,
)
from ..services.base import (
    AlphaReadService,
    AnalyticsService,
    BacktestService,
    FeatureStoreReadService,
    InstrumentService,
    IntelligenceService,
    JournalService,
    MarketDataService,
    MLService,
    ReconciliationReadService,
    RiskService,
    StrategyService,
    SystemService,
    TradingService,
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


def _redis_adapters(request: Request):
    """Create RedisReader/RedisWriter adapters from app.state.redis_manager."""
    from ..services.impl.redis_adapter import RedisReaderAdapter, RedisWriterAdapter
    rm = getattr(request.app.state, "redis_manager", None)
    if rm is None:
        return None, None
    return RedisReaderAdapter(rm), RedisWriterAdapter(rm)


# ── Repository factories (one per domain) ────────────────────────────

def get_order_repo(request: Request) -> OrderRepository:
    from ..repositories.postgres import PgOrderRepository
    return PgOrderRepository(_pool(request))


def get_strategy_repo(request: Request) -> StrategyRepository:
    from ..repositories.postgres import PgStrategyRepository
    return PgStrategyRepository(_pool(request))


def get_user_repo(request: Request) -> UserRepository:
    from ..repositories.postgres import PgUserRepository
    return PgUserRepository(_pool(request))


def get_backtest_repo(request: Request) -> BacktestResultRepository:
    from ..repositories.postgres import PgBacktestResultRepository
    return PgBacktestResultRepository(_pool(request))


def get_walk_forward_repo(request: Request) -> WalkForwardResultRepository:
    from ..repositories.postgres import PgWalkForwardResultRepository
    return PgWalkForwardResultRepository(_pool(request))


def get_paper_trading_repo(request: Request) -> PaperTradingSessionRepository:
    from ..repositories.postgres import PgPaperTradingSessionRepository
    return PgPaperTradingSessionRepository(_pool(request))


def get_monte_carlo_repo(request: Request) -> MonteCarloResultRepository:
    from ..repositories.postgres import PgMonteCarloResultRepository
    return PgMonteCarloResultRepository(_pool(request))


def get_risk_snapshot_repo(request: Request) -> RiskSnapshotRepository:
    from ..repositories.postgres import PgRiskSnapshotRepository
    return PgRiskSnapshotRepository(_pool(request))


def get_performance_report_repo(request: Request) -> PerformanceReportRepository:
    from ..repositories.postgres import PgPerformanceReportRepository
    return PgPerformanceReportRepository(_pool(request))


def get_trade_log_repo(request: Request) -> TradeLogRepository:
    from ..repositories.postgres import PgTradeLogRepository
    return PgTradeLogRepository(_pool(request))


def get_margin_snapshot_repo(request: Request) -> MarginSnapshotRepository:
    from ..repositories.postgres import PgMarginSnapshotRepository
    return PgMarginSnapshotRepository(_pool(request))


def get_fill_repo(request: Request) -> FillRepository:
    from ..repositories.postgres import PgFillRepository
    return PgFillRepository(_pool(request))


def get_bulk_repo(request: Request) -> BulkRepository:
    from ..repositories.postgres import PgBulkRepository
    return PgBulkRepository(_pool(request))


def get_db_pool(request: Request):
    """Return the raw asyncpg pool for direct queries (e.g. journal)."""
    return _pool(request)


def get_db_pool_optional(request: Request):
    """Return the raw asyncpg pool, or None if unavailable (graceful degradation)."""
    try:
        return _pool(request)
    except HTTPException:
        return None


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


# ── Service factories (Tier 2 — service DI) ─────────────────────────


def get_strategy_service(request: Request) -> StrategyService:
    from ..repositories.postgres import PgStrategyRepository, PgTradeLogRepository
    from ..services.impl.strategy_service import StrategyServiceImpl

    pool = _pool(request)
    reader, writer = _redis_adapters(request)
    return StrategyServiceImpl(
        strategy_repo=PgStrategyRepository(pool),
        trade_log_repo=PgTradeLogRepository(pool),
        redis_reader=reader,
        redis_writer=writer,
    )


def get_trading_service(request: Request) -> TradingService:
    from ..repositories.postgres import PgFillRepository, PgOrderRepository
    from ..services.impl.trading_service import TradingServiceImpl

    pool = _pool(request)
    reader, _ = _redis_adapters(request)
    gateway = getattr(request.app.state, "oms_gateway", None)
    return TradingServiceImpl(
        order_repo=PgOrderRepository(pool),
        fill_repo=PgFillRepository(pool),
        oms_gateway=gateway,
        redis_reader=reader,
    )


def get_risk_service(request: Request) -> RiskService:
    from ..services.impl.risk_service import RiskServiceImpl

    reader, _ = _redis_adapters(request)
    gateway = getattr(request.app.state, "oms_gateway", None)
    return RiskServiceImpl(oms_gateway=gateway, redis_reader=reader)


def get_analytics_service(request: Request) -> AnalyticsService:
    from ..repositories.postgres import PgFillRepository, PgOrderRepository, PgTradeLogRepository
    from ..services.impl.analytics_service import AnalyticsServiceImpl

    pool = _pool(request)
    reader, _ = _redis_adapters(request)
    return AnalyticsServiceImpl(
        trade_log_repo=PgTradeLogRepository(pool),
        redis_reader=reader,
        order_repo=PgOrderRepository(pool),
        fill_repo=PgFillRepository(pool),
    )


def get_market_data_service(request: Request) -> MarketDataService:
    from ..services.impl.market_data_service import MarketDataServiceImpl

    pool = _pool(request)
    reader, _ = _redis_adapters(request)
    return MarketDataServiceImpl(db_pool=pool, redis_reader=reader)


def get_instrument_service(request: Request) -> InstrumentService:
    from ..services.impl.instrument_service import InstrumentServiceImpl

    return InstrumentServiceImpl(db_pool=_pool(request))


def get_journal_service(request: Request) -> JournalService:
    from ..services.impl.journal_service import JournalServiceImpl

    return JournalServiceImpl(db_pool=_pool(request))


def get_ml_service(request: Request) -> MLService:
    from ..services.impl.ml_service import MLServiceImpl

    reader, _ = _redis_adapters(request)
    return MLServiceImpl(redis_reader=reader)


def get_intelligence_service(request: Request) -> IntelligenceService:
    from ..services.impl.intelligence_service import IntelligenceServiceImpl

    reader, writer = _redis_adapters(request)
    return IntelligenceServiceImpl(redis_reader=reader, redis_writer=writer)


def get_system_service(request: Request) -> SystemService:
    from ..repositories.postgres import PgFillRepository, PgOrderRepository, PgStrategyRepository
    from ..services.impl.system_service import SystemServiceImpl

    pool = _pool(request)
    reader, _ = _redis_adapters(request)
    gateway = getattr(request.app.state, "oms_gateway", None)
    kafka_producer = getattr(request.app.state, "kafka_producer", None)
    return SystemServiceImpl(
        db_pool=pool,
        redis_reader=reader,
        oms_gateway=gateway,
        strategy_repo=PgStrategyRepository(pool),
        order_repo=PgOrderRepository(pool),
        fill_repo=PgFillRepository(pool),
        kafka_producer=kafka_producer,
    )


def get_backtest_service(request: Request) -> BacktestService:
    from ..services.impl.backtest_service import BacktestServiceImpl

    return BacktestServiceImpl()


# ── Component DI providers (Tier 1.5 — app.state extraction) ────


def get_oms_gateway(request: Request):
    """Resolve OMS gateway from app state. Returns None if unavailable."""
    return getattr(request.app.state, "oms_gateway", None)


def get_redis_reader(request: Request):
    """Resolve RedisReader adapter from app state. Returns None if unavailable."""
    reader, _ = _redis_adapters(request)
    return reader


def get_redis_writer(request: Request):
    """Resolve RedisWriter adapter from app state. Returns None if unavailable."""
    _, writer = _redis_adapters(request)
    return writer


def get_broker_token_store(request: Request) -> dict:
    """Resolve broker token dict from app state."""
    return getattr(request.app.state, "broker_tokens", {})


def get_arena_client(request: Request):
    """Resolve httpx arena client. Raises 503 if not configured."""
    client = getattr(request.app.state, "arena_client", None)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Simulation service not configured",
        )
    return client


def get_advanced_order_engine(request: Request):
    """Build AdvancedOrderEngine with real OrderRouter when available."""
    from ..oms.advanced_orders import AdvancedOrderEngine

    gateway = getattr(request.app.state, "oms_gateway", None)
    order_router = getattr(gateway, "order_router", None) if gateway else None
    return AdvancedOrderEngine(order_router=order_router)


# ── Alpha Pyramid service factories ──────────────────────────────


def get_alpha_read_service(request: Request) -> AlphaReadService:
    from ..services.impl.alpha_read_service import AlphaReadServiceImpl

    pool = _pool(request)
    reader, _ = _redis_adapters(request)
    return AlphaReadServiceImpl(db_pool=pool, redis_reader=reader)


def get_feature_store_service(request: Request) -> FeatureStoreReadService:
    from ..services.impl.feature_store_service import FeatureStoreReadServiceImpl

    pool = _pool(request)
    reader, _ = _redis_adapters(request)
    return FeatureStoreReadServiceImpl(db_pool=pool, redis_reader=reader)


def get_reconciliation_service(request: Request) -> ReconciliationReadService:
    from ..services.impl.reconciliation_service import ReconciliationReadServiceImpl

    pool = _pool(request)
    reader, _ = _redis_adapters(request)
    return ReconciliationReadServiceImpl(db_pool=pool, redis_reader=reader)
