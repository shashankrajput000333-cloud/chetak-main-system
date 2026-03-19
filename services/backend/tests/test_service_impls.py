"""Tests for service layer implementations — AnalyticsService, MLService, etc."""
from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from src.services.impl.analytics_service import (
    AnalyticsServiceImpl,
    sharpe,
    sortino,
)
from src.services.impl.intelligence_service import IntelligenceServiceImpl
from src.services.impl.risk_service import RiskServiceImpl
from src.services.impl.trading_service import TradingServiceImpl


# ── Mock infrastructure ──────────────────────────────────────────

class FakeRedisReader:
    def __init__(self, data: dict[str, str] | None = None):
        self._data = data or {}

    async def get(self, db: int, key: str) -> str | None:
        return self._data.get(f"{db}:{key}")

    async def hgetall(self, db: int, key: str) -> dict[str, str]:
        return {}

    async def scan_keys(self, db: int, pattern: str) -> list[str]:
        prefix = f"{db}:"
        return [k.removeprefix(prefix) for k in self._data if k.startswith(prefix)]

    async def lrange(self, db: int, key: str, start: int, stop: int) -> list[str]:
        return []


class FakeTradeLogRepo:
    def __init__(self, trades=None):
        self._trades = trades or []

    async def list_trades(self, **kwargs):
        return self._trades

    async def aggregate_monthly_pnl(self):
        return []

    async def aggregate_by_strategy(self):
        return []


class FakeOrderRepo:
    async def list_orders(self, **kwargs):
        return []

    async def get_by_id(self, order_id):
        return None


class FakeFillRepo:
    async def list_recent(self, **kwargs):
        return []


# ── Analytics Service Tests ──────────────────────────────────────


class TestAnalyticsServiceImpl:
    @pytest.fixture
    def svc(self):
        return AnalyticsServiceImpl(
            trade_log_repo=FakeTradeLogRepo(),
            redis_reader=FakeRedisReader(),
        )

    @pytest.mark.asyncio
    async def test_get_drawdown_empty(self, svc):
        result = await svc.get_drawdown()
        assert result.max_drawdown_pct == 0.0

    @pytest.mark.asyncio
    async def test_get_rolling_metrics_empty(self, svc):
        result = await svc.get_rolling_metrics()
        assert result == []

    @pytest.mark.asyncio
    async def test_get_sentiment_no_redis(self):
        svc = AnalyticsServiceImpl(trade_log_repo=FakeTradeLogRepo())
        result = await svc.get_sentiment()
        assert result["market_direction"] == "neutral"

    @pytest.mark.asyncio
    async def test_get_correlation_risk_no_redis(self):
        svc = AnalyticsServiceImpl(trade_log_repo=FakeTradeLogRepo())
        result = await svc.get_correlation_risk()
        assert result["max_penalty"] == 1.0

    @pytest.mark.asyncio
    async def test_get_time_of_day_empty(self, svc):
        result = await svc.get_time_of_day()
        assert len(result) == 7  # hours 9-15

    @pytest.mark.asyncio
    async def test_get_returns_histogram_empty(self, svc):
        result = await svc.get_returns_histogram()
        assert result["bins"] == []


# ── Intelligence Service Tests ───────────────────────────────────


class TestIntelligenceServiceImpl:
    @pytest.fixture
    def svc(self):
        return IntelligenceServiceImpl(redis_reader=FakeRedisReader())

    @pytest.mark.asyncio
    async def test_get_leaderboard_empty(self, svc):
        result = await svc.get_leaderboard()
        assert result == []

    @pytest.mark.asyncio
    async def test_get_allocation_defaults(self, svc):
        result = await svc.get_allocation()
        assert result.total_budget == 500_000
        assert result.cash == 500_000

    @pytest.mark.asyncio
    async def test_get_ml_comparison_empty(self, svc):
        result = await svc.get_ml_comparison()
        assert result == []

    @pytest.mark.asyncio
    async def test_get_config_defaults(self, svc):
        result = await svc.get_config()
        assert result["risk_budget"] == 500_000

    @pytest.mark.asyncio
    async def test_get_autopilot_log_empty(self, svc):
        result = await svc.get_autopilot_log()
        assert result == []


# ── Risk Service Tests ───────────────────────────────────────────


class TestRiskServiceImpl:
    @pytest.fixture
    def svc(self):
        return RiskServiceImpl(redis_reader=FakeRedisReader())

    @pytest.mark.asyncio
    async def test_get_regime_no_data(self, svc):
        result = await svc.get_regime()
        assert result.regime == "unknown"

    @pytest.mark.asyncio
    async def test_get_otr_no_data(self, svc):
        result = await svc.get_otr()
        assert result.status == "ok"
        assert result.ratio == 0.0

    @pytest.mark.asyncio
    async def test_compute_var_no_gateway(self, svc):
        result = await svc.compute_var()
        assert result["positions"] == 0

    @pytest.mark.asyncio
    async def test_get_concentration_no_gateway(self, svc):
        result = await svc.get_concentration()
        assert result["total_positions"] == 0


# ── Trading Service Tests ────────────────────────────────────────


class TestTradingServiceImpl:
    @pytest.fixture
    def svc(self):
        return TradingServiceImpl(
            order_repo=FakeOrderRepo(),
            fill_repo=FakeFillRepo(),
        )

    @pytest.mark.asyncio
    async def test_list_positions_empty(self, svc):
        result = await svc.list_positions()
        assert result == []

    @pytest.mark.asyncio
    async def test_get_live_pnl_no_gateway(self, svc):
        result = await svc.get_live_pnl()
        assert result["total_orders"] == 0

    @pytest.mark.asyncio
    async def test_get_order_decision_not_found(self, svc):
        from src.core.error_handling import NotFoundError
        with pytest.raises(NotFoundError):
            await svc.get_order_decision("nonexistent")


class TestBacktestServiceImpl:
    def test_default_arena_url(self):
        from src.services.impl.backtest_service import BacktestServiceImpl
        svc = BacktestServiceImpl()
        assert "arena:8003" in svc._base_url

    def test_custom_url(self):
        from src.services.impl.backtest_service import BacktestServiceImpl
        svc = BacktestServiceImpl(arena_base_url="http://localhost:9999")
        assert svc._base_url == "http://localhost:9999"
