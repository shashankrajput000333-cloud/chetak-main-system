"""Tests for paper capital tracking in OrderPublisher."""
from __future__ import annotations

import asyncio
from decimal import Decimal

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from src.communication.order_publisher import OrderPublisher


class TestPaperCapitalTracking:
    """Verify paper capital tracking: equity, available margin, fill rejection."""

    def test_paper_equity_starts_at_capital(self) -> None:
        pub = OrderPublisher(paper_mode=True, paper_capital=1000.0)
        assert pub.paper_equity == 1000.0
        assert pub.paper_available == 1000.0

    def test_paper_pnl_updates_equity(self) -> None:
        pub = OrderPublisher(paper_mode=True, paper_capital=1000.0)
        pub.record_paper_pnl(200.0)
        assert pub.paper_equity == 1200.0
        assert pub.paper_available == 1200.0

    def test_paper_pnl_negative_reduces_equity(self) -> None:
        pub = OrderPublisher(paper_mode=True, paper_capital=1000.0)
        pub.record_paper_pnl(-300.0)
        assert pub.paper_equity == 700.0

    def test_paper_available_decreases_with_margin(self) -> None:
        pub = OrderPublisher(paper_mode=True, paper_capital=1000.0)
        pub._paper_used_margin = 500.0
        assert pub.paper_available == 500.0

    def test_paper_available_floors_at_zero(self) -> None:
        pub = OrderPublisher(paper_mode=True, paper_capital=100.0)
        pub._paper_used_margin = 200.0
        assert pub.paper_available == 0.0

    @pytest.mark.asyncio
    async def test_paper_fill_rejected_insufficient_capital(self) -> None:
        pub = OrderPublisher(paper_mode=True, paper_capital=100.0)
        pub.fill_queue = asyncio.Queue(maxsize=100)

        order = OrderRequest(
            strategy_id="test",
            symbol="NSE:RELIANCE",
            side=OrderSide.BUY,
            quantity=10,
            price=Decimal("500.0"),  # 10 * 500 = 5000 > 100 capital
            order_type=OrderType.MARKET,
        )
        await pub._simulate_fill(order)
        assert pub.fill_queue.empty()  # Fill was rejected

    @pytest.mark.asyncio
    async def test_paper_fill_accepted_sufficient_capital(self) -> None:
        pub = OrderPublisher(paper_mode=True, paper_capital=10_000.0)
        pub.fill_queue = asyncio.Queue(maxsize=100)

        order = OrderRequest(
            strategy_id="test",
            symbol="NSE:RELIANCE",
            side=OrderSide.BUY,
            quantity=1,
            price=Decimal("500.0"),  # 1 * 500 = 500 < 10000 capital
            order_type=OrderType.MARKET,
        )
        await pub._simulate_fill(order)
        assert not pub.fill_queue.empty()
        # Margin should have increased
        assert pub._paper_used_margin > 0.0

    @pytest.mark.asyncio
    async def test_paper_sell_releases_margin(self) -> None:
        pub = OrderPublisher(paper_mode=True, paper_capital=10_000.0)
        pub.fill_queue = asyncio.Queue(maxsize=100)

        # BUY first
        buy_order = OrderRequest(
            strategy_id="test",
            symbol="NSE:RELIANCE",
            side=OrderSide.BUY,
            quantity=1,
            price=Decimal("500.0"),
            order_type=OrderType.MARKET,
        )
        await pub._simulate_fill(buy_order)
        margin_after_buy = pub._paper_used_margin
        assert margin_after_buy > 0.0

        # SELL should release margin
        sell_order = OrderRequest(
            strategy_id="test",
            symbol="NSE:RELIANCE",
            side=OrderSide.SELL,
            quantity=1,
            price=Decimal("510.0"),
            order_type=OrderType.MARKET,
        )
        await pub._simulate_fill(sell_order)
        assert pub._paper_used_margin < margin_after_buy
