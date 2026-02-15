"""Tests for backtesting engine accuracy."""
from __future__ import annotations

import pytest

from src.backtesting.data_loader import DataLoader
from src.backtesting.performance import PerformanceCalculator
from src.backtesting.simulated_execution import SimulatedExecution
from src.backtesting.walk_forward import WalkForwardOptimizer
from src.paper_trading.virtual_portfolio import VirtualPortfolio
from src.scanner.technical_screener import TechnicalScreener


class TestPerformanceCalculator:
    def test_empty_trades(self):
        result = PerformanceCalculator.calculate([], [])
        assert result.total_trades == 0
        assert result.sharpe_ratio == 0

    def test_all_winners(self):
        trades = [{"pnl": 100}, {"pnl": 200}, {"pnl": 150}]
        equity = [100_000, 100_100, 100_300, 100_450]
        result = PerformanceCalculator.calculate(trades, equity)
        assert result.win_rate == 100.0
        assert result.total_return == 450
        assert result.max_consecutive_wins == 3

    def test_mixed_trades(self):
        trades = [{"pnl": 100}, {"pnl": -50}, {"pnl": 200}]
        equity = [100_000, 100_100, 100_050, 100_250]
        result = PerformanceCalculator.calculate(trades, equity)
        assert result.winning_trades == 2
        assert result.losing_trades == 1
        assert result.profit_factor > 0


class TestSimulatedExecution:
    def test_buy_fills_with_slippage(self):
        exec = SimulatedExecution(slippage_bps=10.0, seed=42)
        fill = exec.execute("NSE:RELIANCE-EQ", "buy", 10, 2500.0, 1000)
        assert fill.fill_price >= 2500.0
        assert fill.fees > 0

    def test_sell_fills_below_price(self):
        exec = SimulatedExecution(slippage_bps=10.0, seed=42)
        fill = exec.execute("NSE:RELIANCE-EQ", "sell", 10, 2500.0, 1000)
        assert fill.fill_price <= 2500.0


class TestWalkForward:
    def test_create_windows(self):
        opt = WalkForwardOptimizer(
            strategy_name="ema_crossover",
            symbols=["NSE:RELIANCE-EQ"],
            param_grid={"fast_period": [5, 10], "slow_period": [20, 50]},
            train_pct=0.7,
            n_windows=5,
        )
        windows = opt._create_windows(0, 100_000)
        assert len(windows) == 5
        assert windows[0].train_start == 0


class TestVirtualPortfolio:
    def test_buy_and_sell(self):
        portfolio = VirtualPortfolio(initial_capital=100_000)
        portfolio.on_fill("NSE:RELIANCE-EQ", "buy", 10, 2500.0)
        assert "NSE:RELIANCE-EQ" in portfolio.positions
        portfolio.on_fill("NSE:RELIANCE-EQ", "sell", 10, 2600.0)
        assert portfolio.total_pnl == pytest.approx(1000.0, abs=1)


class TestTechnicalScreener:
    def test_screen_with_filter(self):
        screener = TechnicalScreener()
        screener.add_filter("RSI Low", "rsi_14", "lt", 30)
        data = {
            "NSE:A": {"rsi_14": 25.0},
            "NSE:B": {"rsi_14": 50.0},
            "NSE:C": {"rsi_14": 20.0},
        }
        results = screener.screen(data)
        assert len(results) == 2
        assert results[0].symbol in ("NSE:A", "NSE:C")


class TestDataLoader:
    def test_sync_load(self):
        loader = DataLoader()
        candles = loader.load_candles_sync(
            [
                {
                    "symbol": "NSE:RELIANCE-EQ",
                    "timestamp": 1000,
                    "open": 100,
                    "high": 110,
                    "low": 95,
                    "close": 105,
                    "volume": 1000,
                }
            ]
        )
        assert len(candles) == 1
        assert candles[0].close == 105
