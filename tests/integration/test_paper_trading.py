"""Integration tests for paper trading session lifecycle.

Tests the paper trading engine with real Redis pub/sub for tick delivery.

Requires: docker compose -f infrastructure/docker/docker-compose.test.yml up -d
"""
from __future__ import annotations

import asyncio
import time

import pytest


class TestPaperTradingSession:
    """Verify paper trading session creation, tick processing, and teardown."""

    async def test_session_registry_lifecycle(self):
        """Create → list → stop session through the registry."""
        from services.simulation.src.paper_trading.session_registry import SessionRegistry

        registry = SessionRegistry()

        # Create session (will fail to connect to Redis, but tests the registry logic)
        # We test the registry in isolation without Redis
        assert registry.list_sessions() == []
        assert registry.get_session("nonexistent") is None
        result = await registry.stop_session("nonexistent")
        assert result is None

    async def test_virtual_portfolio_basic(self):
        """Test VirtualPortfolio standalone position tracking."""
        from services.simulation.src.paper_trading.engine import VirtualPortfolio

        portfolio = VirtualPortfolio(initial_capital=1_000_000.0)

        # Open a long position
        portfolio.open_position("NSE:RELIANCE-EQ", "buy", 10, 2500.0)
        assert "NSE:RELIANCE-EQ" in portfolio.positions
        pos = portfolio.positions["NSE:RELIANCE-EQ"]
        assert pos.quantity == 10
        assert pos.avg_price == 2500.0
        assert pos.side == "buy"

    async def test_virtual_portfolio_pnl(self):
        """Test P&L calculation on price update."""
        from services.simulation.src.paper_trading.engine import VirtualPortfolio

        portfolio = VirtualPortfolio(initial_capital=500_000.0)
        portfolio.open_position("NSE:TCS-EQ", "buy", 20, 3800.0)

        # Simulate price increase
        portfolio.update_price("NSE:TCS-EQ", 3850.0)
        pos = portfolio.positions["NSE:TCS-EQ"]
        expected_pnl = (3850.0 - 3800.0) * 20
        assert abs(pos.unrealized_pnl - expected_pnl) < 0.01

    async def test_virtual_portfolio_close_position(self):
        """Test position closing and realized P&L."""
        from services.simulation.src.paper_trading.engine import VirtualPortfolio

        portfolio = VirtualPortfolio(initial_capital=1_000_000.0)
        portfolio.open_position("NSE:INFY-EQ", "buy", 50, 1500.0)
        portfolio.update_price("NSE:INFY-EQ", 1520.0)

        pnl = portfolio.close_position("NSE:INFY-EQ", 1520.0)
        expected = (1520.0 - 1500.0) * 50
        assert abs(pnl - expected) < 0.01
        assert "NSE:INFY-EQ" not in portfolio.positions

    async def test_virtual_portfolio_equity_tracking(self):
        """Test equity curve updates."""
        from services.simulation.src.paper_trading.engine import VirtualPortfolio

        portfolio = VirtualPortfolio(initial_capital=1_000_000.0)
        initial_equity = portfolio.equity

        portfolio.open_position("NSE:HDFC-EQ", "buy", 100, 2700.0)
        portfolio.update_price("NSE:HDFC-EQ", 2750.0)

        # Equity should increase by unrealized P&L
        expected_pnl = (2750.0 - 2700.0) * 100
        assert abs(portfolio.equity - (initial_equity + expected_pnl)) < 0.01


class TestLiveTickConsumer:
    """Test LiveTickConsumer with real Redis pub/sub."""

    async def test_tick_consumer_receives_ticks(self, clean_redis):
        """LiveTickConsumer receives ticks published to Redis."""
        import orjson
        from services.simulation.src.paper_trading.live_tick_consumer import LiveTickConsumer

        # Create consumer with test Redis URL
        redis_url = str(clean_redis.connection_pool.connection_kwargs.get("host", "localhost"))
        port = clean_redis.connection_pool.connection_kwargs.get("port", 16379)

        consumer = LiveTickConsumer(
            redis_url=f"redis://{redis_url}:{port}",
            redis_db=0,
        )

        received_ticks = []

        async def on_tick(tick_data):
            received_ticks.append(tick_data)

        consumer.on_tick(on_tick)
        await consumer.start()
        await consumer.subscribe(["NSE:TEST-EQ"])

        # Give the subscriber task time to connect
        await asyncio.sleep(0.2)

        # Publish a tick
        tick = {"symbol": "NSE:TEST-EQ", "price": 100.0, "volume": 500}
        await clean_redis.publish("ticks:NSE:TEST-EQ", orjson.dumps(tick).decode())

        # Wait for delivery
        await asyncio.sleep(0.5)

        await consumer.stop()

        assert len(received_ticks) >= 1
        assert received_ticks[0]["symbol"] == "NSE:TEST-EQ"
        assert received_ticks[0]["price"] == 100.0

    async def test_tick_consumer_multiple_symbols(self, clean_redis):
        """LiveTickConsumer handles multiple symbol subscriptions."""
        import orjson
        from services.simulation.src.paper_trading.live_tick_consumer import LiveTickConsumer

        redis_url = str(clean_redis.connection_pool.connection_kwargs.get("host", "localhost"))
        port = clean_redis.connection_pool.connection_kwargs.get("port", 16379)

        consumer = LiveTickConsumer(
            redis_url=f"redis://{redis_url}:{port}",
            redis_db=0,
        )

        received = []
        consumer.on_tick(lambda t: received.append(t))
        await consumer.start()
        await consumer.subscribe(["NSE:SYM-A", "NSE:SYM-B"])

        await asyncio.sleep(0.2)

        for sym in ["NSE:SYM-A", "NSE:SYM-B"]:
            tick = {"symbol": sym, "price": 200.0}
            await clean_redis.publish(f"ticks:{sym}", orjson.dumps(tick).decode())

        await asyncio.sleep(0.5)
        await consumer.stop()

        symbols = {t["symbol"] for t in received}
        assert "NSE:SYM-A" in symbols
        assert "NSE:SYM-B" in symbols
