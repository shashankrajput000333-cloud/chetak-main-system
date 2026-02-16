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

from src.main import app

# ── Import all real DI factory functions ──────────────────────────────
from src.api.deps import (
    get_backtest_repo,
    get_fill_repo,
    get_margin_snapshot_repo,
    get_monte_carlo_repo,
    get_order_repo,
    get_paper_trading_repo,
    get_performance_report_repo,
    get_risk_snapshot_repo,
    get_strategy_repo,
    get_trade_log_repo,
    get_user_repo,
    get_walk_forward_repo,
)

# ── Auth / security stubs ────────────────────────────────────────────
from src.core.auth import get_current_user, verify_trading_pin
from src.core.rate_limit import set_bypass as _set_rate_limit_bypass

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
