"""Tests for paper fill persistence via Redis Streams.

Verifies that OrderPublisher._persist_paper_fill() publishes to
``fills:persist`` Redis Stream after simulating a paper fill, and that
FillProcessingService._persist_trade_log() publishes to ``trade_log:persist``.
"""
from __future__ import annotations

import asyncio
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.models import OrderFill, OrderRequest, OrderSide, OrderType


# ---------------------------------------------------------------------------
# OrderPublisher._persist_paper_fill
# ---------------------------------------------------------------------------

class TestPersistPaperFill:
    def _make_publisher(self, redis_mock: AsyncMock):
        from src.communication.order_publisher import OrderPublisher

        pub = OrderPublisher(paper_mode=True, paper_capital=10_000.0)
        pub._redis = redis_mock
        return pub

    def _make_order(self, symbol: str = "NSE:RELIANCE", price: float = 2500.0):
        return OrderRequest(
            strategy_id="ema_crossover_01",
            symbol=symbol,
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=5,
            price=Decimal(str(price)),
        )

    @pytest.mark.asyncio
    async def test_xadd_called_after_paper_fill(self):
        """Paper fill should publish to fills:persist stream."""
        redis_mock = AsyncMock()
        pub = self._make_publisher(redis_mock)
        order = self._make_order()

        fill = OrderFill(
            order_id="paper-1",
            strategy_id="ema_crossover_01",
            symbol="NSE:RELIANCE",
            side=OrderSide.BUY,
            quantity=5,
            fill_price=Decimal("2501.25"),
            timestamp=1710000000000,
            fees=Decimal("0"),
        )

        await pub._persist_paper_fill(order, fill, Decimal("2501.25"))

        redis_mock.xadd.assert_called_once()
        call_args = redis_mock.xadd.call_args
        assert call_args[0][0] == "fills:persist"
        fields = call_args[0][1]
        assert fields["order_id"] == "paper-1"
        assert fields["strategy_id"] == "ema_crossover_01"
        assert fields["symbol"] == "NSE:RELIANCE"
        assert fields["fill_source"] == "PAPER"

    @pytest.mark.asyncio
    async def test_fire_and_forget_on_redis_error(self):
        """Redis failure must NOT raise — fill path continues."""
        redis_mock = AsyncMock()
        redis_mock.xadd.side_effect = Exception("Redis connection lost")
        pub = self._make_publisher(redis_mock)
        order = self._make_order()

        fill = OrderFill(
            order_id="paper-1",
            strategy_id="ema_crossover_01",
            symbol="NSE:RELIANCE",
            side=OrderSide.BUY,
            quantity=5,
            fill_price=Decimal("2501.25"),
            timestamp=1710000000000,
            fees=Decimal("0"),
        )

        # Should not raise
        await pub._persist_paper_fill(order, fill, Decimal("2501.25"))

    @pytest.mark.asyncio
    async def test_no_publish_when_redis_none(self):
        """If Redis is not connected, skip silently."""
        from src.communication.order_publisher import OrderPublisher

        pub = OrderPublisher(paper_mode=True)
        pub._redis = None
        order = self._make_order()

        fill = OrderFill(
            order_id="paper-1",
            strategy_id="ema_crossover_01",
            symbol="NSE:RELIANCE",
            side=OrderSide.BUY,
            quantity=5,
            fill_price=Decimal("2501.25"),
            timestamp=1710000000000,
            fees=Decimal("0"),
        )

        # Should not raise
        await pub._persist_paper_fill(order, fill, Decimal("2501.25"))

    @pytest.mark.asyncio
    async def test_payload_contains_required_fields(self):
        """All fields needed by worker's _write_fill_to_db must be present."""
        redis_mock = AsyncMock()
        pub = self._make_publisher(redis_mock)
        order = self._make_order()

        fill = OrderFill(
            order_id="paper-42",
            strategy_id="ema_crossover_01",
            symbol="NSE:RELIANCE",
            side=OrderSide.BUY,
            quantity=5,
            fill_price=Decimal("2501.25"),
            timestamp=1710000000000,
            fees=Decimal("0"),
        )

        await pub._persist_paper_fill(order, fill, Decimal("2501.25"))

        fields = redis_mock.xadd.call_args[0][1]
        required_keys = {
            "order_id", "strategy_id", "symbol", "side", "quantity",
            "fill_price", "fees", "timestamp", "order_type", "product_type",
            "fill_source", "slippage_bps",
        }
        assert required_keys.issubset(set(fields.keys()))


# ---------------------------------------------------------------------------
# FillProcessingService._persist_trade_log
# ---------------------------------------------------------------------------

class TestPersistTradeLog:
    @pytest.mark.asyncio
    async def test_xadd_called_on_trade_close(self):
        """Trade completion should publish to trade_log:persist stream."""
        from src.services.fill_processing import FillProcessingService

        redis_mock = AsyncMock()
        redis_manager = AsyncMock()
        redis_manager.get = AsyncMock(return_value=redis_mock)

        svc = FillProcessingService(
            strategies={"ema_01": MagicMock(name="ema_crossover")},
            position_managers={},
            performance_tracker=MagicMock(),
            trade_journal=MagicMock(),
            redis_manager=redis_manager,
            redis_session_db=2,
        )

        fill = MagicMock()
        fill.order_id = "paper-1"
        fill.strategy_id = "ema_01"
        fill.symbol = "NSE:RELIANCE"
        fill.side = OrderSide.SELL
        fill.timestamp = 1710000000000
        fill.fees = Decimal("0")

        await svc._persist_trade_log(
            fill=fill,
            entry_price=2456.75,
            exit_price=2470.00,
            quantity=5,
            pnl=66.25,
        )

        redis_mock.xadd.assert_called_once()
        call_args = redis_mock.xadd.call_args
        assert call_args[0][0] == "trade_log:persist"
        fields = call_args[0][1]
        assert fields["fill_source"] == "PAPER"
        assert fields["pnl"] == "66.25"

    @pytest.mark.asyncio
    async def test_fire_and_forget_on_error(self):
        """Redis failure must NOT raise."""
        from src.services.fill_processing import FillProcessingService

        redis_manager = AsyncMock()
        redis_manager.get = AsyncMock(side_effect=Exception("Redis down"))

        svc = FillProcessingService(
            strategies={},
            position_managers={},
            performance_tracker=MagicMock(),
            trade_journal=MagicMock(),
            redis_manager=redis_manager,
            redis_session_db=2,
        )

        fill = MagicMock()
        fill.order_id = "paper-1"
        fill.strategy_id = "ema_01"
        fill.symbol = "NSE:RELIANCE"
        fill.side = OrderSide.SELL
        fill.timestamp = 1710000000000
        fill.fees = Decimal("0")

        # Should not raise
        await svc._persist_trade_log(
            fill=fill, entry_price=100.0, exit_price=110.0,
            quantity=1, pnl=10.0,
        )
