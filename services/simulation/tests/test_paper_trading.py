"""Tests for paper trading modules."""
from __future__ import annotations

import pytest

from src.paper_trading.virtual_portfolio import VirtualPortfolio


class TestVirtualPortfolioExtended:
    """Extended tests for VirtualPortfolio beyond basic buy/sell."""

    def test_initial_state(self):
        portfolio = VirtualPortfolio(initial_capital=200_000)
        assert portfolio.cash == pytest.approx(200_000)
        assert len(portfolio.positions) == 0
        assert portfolio.total_pnl == pytest.approx(0)

    def test_multiple_buys_same_symbol(self):
        portfolio = VirtualPortfolio(initial_capital=100_000)
        portfolio.on_fill("NSE:RELIANCE-EQ", "buy", 10, 2500.0)
        portfolio.on_fill("NSE:RELIANCE-EQ", "buy", 5, 2600.0)
        assert "NSE:RELIANCE-EQ" in portfolio.positions

    def test_partial_sell(self):
        portfolio = VirtualPortfolio(initial_capital=100_000)
        portfolio.on_fill("NSE:RELIANCE-EQ", "buy", 20, 2500.0)
        portfolio.on_fill("NSE:RELIANCE-EQ", "sell", 10, 2600.0)
        # Should still have position
        assert "NSE:RELIANCE-EQ" in portfolio.positions

    def test_full_close_with_profit(self):
        portfolio = VirtualPortfolio(initial_capital=100_000)
        portfolio.on_fill("NSE:RELIANCE-EQ", "buy", 10, 2500.0)
        portfolio.on_fill("NSE:RELIANCE-EQ", "sell", 10, 2700.0)
        expected_pnl = 10 * (2700.0 - 2500.0)
        assert portfolio.total_pnl == pytest.approx(expected_pnl, abs=1)

    def test_full_close_with_loss(self):
        portfolio = VirtualPortfolio(initial_capital=100_000)
        portfolio.on_fill("NSE:TCS-EQ", "buy", 5, 4000.0)
        portfolio.on_fill("NSE:TCS-EQ", "sell", 5, 3800.0)
        expected_pnl = 5 * (3800.0 - 4000.0)
        assert portfolio.total_pnl == pytest.approx(expected_pnl, abs=1)

    def test_multiple_symbols(self):
        portfolio = VirtualPortfolio(initial_capital=500_000)
        portfolio.on_fill("NSE:RELIANCE-EQ", "buy", 10, 2500.0)
        portfolio.on_fill("NSE:TCS-EQ", "buy", 5, 4000.0)
        assert len(portfolio.positions) == 2
