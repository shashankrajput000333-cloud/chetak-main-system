"""Shared fixtures for backend tests.

Provides:
  - In-memory mock repository instances (scoped per test function)
  - FastAPI dependency overrides so no real DB/Redis is needed
  - Authenticated HTTPX client that bypasses JWT verification
  - Auth / rate-limiter / trading-PIN stubs
"""
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

# ── Import all real DI factory functions ──────────────────────────────
from src.api.deps import (
    get_advanced_order_engine,
    get_alpha_read_service,
    get_analytics_service,
    get_backtest_repo,
    get_broker_token_store,
    get_feature_store_service,
    get_fill_repo,
    get_instrument_service,
    get_intelligence_service,
    get_journal_service,
    get_margin_snapshot_repo,
    get_market_data_service,
    get_ml_service,
    get_monte_carlo_repo,
    get_oms_gateway,
    get_order_repo,
    get_paper_trading_repo,
    get_performance_report_repo,
    get_reconciliation_service,
    get_redis_writer,
    get_risk_service,
    get_risk_snapshot_repo,
    get_strategy_repo,
    get_strategy_service,
    get_system_service,
    get_trade_log_repo,
    get_trading_service,
    get_user_repo,
    get_walk_forward_repo,
)

# ── Auth / security stubs ────────────────────────────────────────────
from src.core.auth import get_current_user, verify_trading_pin
from src.core.rate_limit import set_bypass as _set_rate_limit_bypass
from src.main import app

# ── In-memory mocks ──────────────────────────────────────────────────
from .mock_repos import (
    InMemoryBacktestResultRepository,
    InMemoryFillRepository,
    InMemoryMarginSnapshotRepository,
    InMemoryMonteCarloResultRepository,
    InMemoryOrderRepository,
    InMemoryPaperTradingSessionRepository,
    InMemoryPerformanceReportRepository,
    InMemoryRiskSnapshotRepository,
    InMemoryStrategyRepository,
    InMemoryTradeLogRepository,
    InMemoryUserRepository,
    InMemoryWalkForwardResultRepository,
)

# ── Fake auth helpers ─────────────────────────────────────────────────

_FAKE_USER = {"sub": "test-user-1", "role": "admin", "username": "admin"}


async def _fake_get_current_user() -> dict:
    """Always return a fake admin user -- bypasses JWT entirely."""
    return _FAKE_USER


async def _fake_verify_trading_pin() -> None:
    """No-op PIN verification."""
    return None


# ── Mock repository instances (created once per test function) ────────

@pytest.fixture()
def order_repo():
    return InMemoryOrderRepository()


@pytest.fixture()
def strategy_repo():
    return InMemoryStrategyRepository()


@pytest.fixture()
def user_repo():
    from src.core.security import hash_password
    from src.repositories.base import UserRecord

    repo = InMemoryUserRepository()
    # Seed a default admin user so login tests can authenticate.
    import asyncio
    asyncio.get_event_loop().run_until_complete(
        repo.insert(
            UserRecord(
                user_id="test-user-1",
                username="admin",
                email="admin@chetak.local",
                role="admin",
                hashed_password=hash_password("secret"),
            )
        )
    )
    return repo


@pytest.fixture()
def backtest_repo():
    return InMemoryBacktestResultRepository()


@pytest.fixture()
def walk_forward_repo():
    return InMemoryWalkForwardResultRepository()


@pytest.fixture()
def monte_carlo_repo():
    return InMemoryMonteCarloResultRepository()


@pytest.fixture()
def trade_log_repo():
    return InMemoryTradeLogRepository()


@pytest.fixture()
def margin_snapshot_repo():
    return InMemoryMarginSnapshotRepository()


@pytest.fixture()
def fill_repo():
    return InMemoryFillRepository()


@pytest.fixture()
def paper_trading_repo():
    return InMemoryPaperTradingSessionRepository()


@pytest.fixture()
def risk_snapshot_repo():
    return InMemoryRiskSnapshotRepository()


@pytest.fixture()
def performance_report_repo():
    return InMemoryPerformanceReportRepository()


# ── Application client with full DI overrides ─────────────────────────

@pytest.fixture()
def client(
    order_repo,
    strategy_repo,
    user_repo,
    backtest_repo,
    walk_forward_repo,
    monte_carlo_repo,
    trade_log_repo,
    margin_snapshot_repo,
    fill_repo,
    paper_trading_repo,
    risk_snapshot_repo,
    performance_report_repo,
):
    """Yield the FastAPI ``app`` backed by in-memory mock repos.

    All auth / rate-limit / trading-PIN dependencies are also stubbed
    so tests can focus on endpoint logic.
    """
    # Repository DI overrides -- each factory is replaced by a lambda
    # that returns the *same* mock instance (shared with the test).
    app.dependency_overrides[get_order_repo] = lambda: order_repo
    app.dependency_overrides[get_strategy_repo] = lambda: strategy_repo
    # Strategy service override — backed by the same mock repos
    from src.services.impl.strategy_service import StrategyServiceImpl
    _strategy_svc = StrategyServiceImpl(
        strategy_repo=strategy_repo,
        trade_log_repo=trade_log_repo,
    )
    app.dependency_overrides[get_strategy_service] = lambda: _strategy_svc
    # Intelligence service override — no Redis in tests, returns empty defaults
    from src.services.impl.intelligence_service import IntelligenceServiceImpl
    _intel_svc = IntelligenceServiceImpl()
    app.dependency_overrides[get_intelligence_service] = lambda: _intel_svc
    # ML service override — no Redis in tests, returns empty defaults
    from src.services.impl.ml_service import MLServiceImpl
    _ml_svc = MLServiceImpl(redis_reader=None)
    app.dependency_overrides[get_ml_service] = lambda: _ml_svc
    # Analytics service override — with order_repo + fill_repo for decision audit
    from src.services.impl.analytics_service import AnalyticsServiceImpl
    _analytics_svc = AnalyticsServiceImpl(
        trade_log_repo=trade_log_repo,
        order_repo=order_repo,
        fill_repo=fill_repo,
    )
    app.dependency_overrides[get_analytics_service] = lambda: _analytics_svc
    # System/dashboard service override
    from src.services.impl.system_service import SystemServiceImpl
    _system_svc = SystemServiceImpl(
        strategy_repo=strategy_repo, order_repo=order_repo, fill_repo=fill_repo,
    )
    app.dependency_overrides[get_system_service] = lambda: _system_svc
    # Journal service override — needs a mock pool (journal uses raw SQL)
    from unittest.mock import AsyncMock, MagicMock
    _mock_journal_pool = MagicMock()
    _mock_journal_pool.fetch = AsyncMock(return_value=[])
    _mock_journal_pool.fetchrow = AsyncMock(return_value=None)
    _mock_journal_pool.execute = AsyncMock(return_value="DELETE 0")
    from src.services.impl.journal_service import JournalServiceImpl
    _journal_svc = JournalServiceImpl(db_pool=_mock_journal_pool)
    app.dependency_overrides[get_journal_service] = lambda: _journal_svc
    # Risk service override
    from src.services.impl.risk_service import RiskServiceImpl
    _risk_svc = RiskServiceImpl()
    app.dependency_overrides[get_risk_service] = lambda: _risk_svc
    # Trading service override — with mock OMS gateway so manual orders are accepted
    from uuid import uuid4 as _uuid4

    from src.services.impl.trading_service import TradingServiceImpl
    _mock_oms_ack = MagicMock(status="accepted", order_id="", reason=None)
    # Generate unique order_id per call
    _mock_oms_gw = MagicMock()
    _mock_oms_gw.submit_order = AsyncMock(
        side_effect=lambda req: MagicMock(
            status="accepted", order_id=str(_uuid4()), reason=None,
        )
    )
    _trading_svc = TradingServiceImpl(
        order_repo=order_repo, fill_repo=fill_repo, oms_gateway=_mock_oms_gw,
    )
    app.dependency_overrides[get_trading_service] = lambda: _trading_svc
    # MarketData service override — needs mock pool
    from src.services.impl.market_data_service import MarketDataServiceImpl
    _market_data_svc = MarketDataServiceImpl(db_pool=_mock_journal_pool)
    app.dependency_overrides[get_market_data_service] = lambda: _market_data_svc
    # Alpha Pyramid service overrides
    from src.services.impl.alpha_read_service import AlphaReadServiceImpl
    from src.services.impl.feature_store_service import FeatureStoreReadServiceImpl
    from src.services.impl.reconciliation_service import ReconciliationReadServiceImpl
    app.dependency_overrides[get_alpha_read_service] = lambda: AlphaReadServiceImpl()
    app.dependency_overrides[get_feature_store_service] = lambda: FeatureStoreReadServiceImpl()
    app.dependency_overrides[get_reconciliation_service] = lambda: ReconciliationReadServiceImpl()
    # Instrument service override
    from src.services.impl.instrument_service import InstrumentServiceImpl
    app.dependency_overrides[get_instrument_service] = lambda: InstrumentServiceImpl(db_pool=_mock_journal_pool)
    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_backtest_repo] = lambda: backtest_repo
    app.dependency_overrides[get_walk_forward_repo] = lambda: walk_forward_repo
    app.dependency_overrides[get_monte_carlo_repo] = lambda: monte_carlo_repo
    app.dependency_overrides[get_trade_log_repo] = lambda: trade_log_repo
    app.dependency_overrides[get_margin_snapshot_repo] = lambda: margin_snapshot_repo
    app.dependency_overrides[get_fill_repo] = lambda: fill_repo
    app.dependency_overrides[get_paper_trading_repo] = lambda: paper_trading_repo
    app.dependency_overrides[get_risk_snapshot_repo] = lambda: risk_snapshot_repo
    app.dependency_overrides[get_performance_report_repo] = lambda: performance_report_repo
    # Redis writer override — mock for webhook endpoint
    _mock_redis_writer = AsyncMock()
    app.dependency_overrides[get_redis_writer] = lambda: _mock_redis_writer
    # OMS gateway override — None by default (kill switch endpoints return 503)
    app.dependency_overrides[get_oms_gateway] = lambda: None
    # Advanced order engine override — uses AdvancedOrderEngine with no real router
    from src.oms.advanced_orders import AdvancedOrderEngine
    app.dependency_overrides[get_advanced_order_engine] = lambda: AdvancedOrderEngine(order_router=None)
    # Broker token store override — empty dict (no broker tokens in test env)
    app.dependency_overrides[get_broker_token_store] = lambda: {}

    # ── Security overrides ────────────────────────────────────────────
    # Override the ROOT auth dependency so every require_roles() variant
    # resolves to our fake admin user.  ``require_roles(...)`` returns a
    # closure that calls ``Depends(get_current_user)`` internally --
    # overriding *that* function means all role-combo closures succeed.
    app.dependency_overrides[get_current_user] = _fake_get_current_user
    app.dependency_overrides[verify_trading_pin] = _fake_verify_trading_pin

    # ── Rate limiter bypass ───────────────────────────────────────────
    # The rate-limiter closures are created at module-import time so we
    # cannot replace them via dependency_overrides.  Instead we flip the
    # global _bypass flag so the ``limit`` inner functions return early.
    _set_rate_limit_bypass(True)

    yield app

    # Teardown: remove all overrides and restore rate limiter
    app.dependency_overrides.clear()
    _set_rate_limit_bypass(False)


@pytest.fixture()
async def http_client(client):
    """Provide an ``httpx.AsyncClient`` connected to the overridden app."""
    transport = ASGITransport(app=client)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture()
async def auth_client(client):
    """Provide an authenticated ``httpx.AsyncClient``.

    Uses the same DI-overridden app as ``http_client`` -- no need to
    actually log in because ``get_current_user`` is already stubbed.
    This fixture exists for backward compat with test files that
    reference ``auth_client``.
    """
    transport = ASGITransport(app=client)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
