"""Shared fixtures for strategy-engine tests."""

from __future__ import annotations

import pytest

from src.config import EngineConfig
from src.models import NormalizedTick, OrderFill, OrderRequest, OrderSide, StrategyConfig


@pytest.fixture
def engine_config() -> EngineConfig:
    return EngineConfig(
        feed_grpc_host="localhost",
        feed_grpc_port=50051,
        redis_url="redis://localhost:6379/15",
        max_position_size=100,
        max_order_value=100_000.0,
        daily_loss_limit=10_000.0,
        max_drawdown_pct=10.0,
        max_exposure=500_000.0,
        ml_inference_enabled=False,
    )


@pytest.fixture
def sample_tick() -> NormalizedTick:
    return NormalizedTick(
        symbol="NSE:RELIANCE-EQ",
        timestamp=1707580800000,
        price=2456.75,
        volume=1234567,
        bid=2456.50,
        ask=2457.00,
        broker="fyers",
        sequence=1,
    )


@pytest.fixture
def ema_config() -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_ema",
        name="Test EMA",
        strategy_type="ema_crossover",
        symbols=["NSE:RELIANCE-EQ"],
        params={"fast_period": 9, "slow_period": 21},
        max_position_size=100,
        risk_budget=50_000.0,
    )


@pytest.fixture
def sample_order() -> OrderRequest:
    return OrderRequest(
        strategy_id="test_ema",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=10,
        price=2456.75,
    )


@pytest.fixture
def sample_fill() -> OrderFill:
    return OrderFill(
        order_id="ORD001",
        strategy_id="test_ema",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=10,
        fill_price=2456.75,
        timestamp=1707580800000,
    )
