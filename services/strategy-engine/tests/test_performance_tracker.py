"""Tests for PerformanceTracker and related analytics classes."""
from __future__ import annotations

import math

import pytest

from src.analytics.performance_tracker import (
    PerformanceTracker,
    StrategyPerformance,
    TradeRecord,
)


# ── TradeRecord ─────────────────────────────────────────────────────


class TestTradeRecord:
    def test_holding_time_sec(self) -> None:
        trade = TradeRecord(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            entry_price=100, exit_price=110, quantity=10,
            entry_time=1_000_000, exit_time=1_060_000,
            pnl=100,
        )
        assert trade.holding_time_sec == 60.0

    def test_return_pct_buy(self) -> None:
        trade = TradeRecord(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            entry_price=100, exit_price=110, quantity=10,
            entry_time=0, exit_time=0, pnl=100,
        )
        assert trade.return_pct == pytest.approx(10.0)

    def test_return_pct_sell(self) -> None:
        trade = TradeRecord(
            strategy_id="s1", symbol="NSE:REL", side="SELL",
            entry_price=100, exit_price=90, quantity=10,
            entry_time=0, exit_time=0, pnl=100,
        )
        assert trade.return_pct == pytest.approx(10.0)

    def test_return_pct_zero_entry(self) -> None:
        trade = TradeRecord(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            entry_price=0, exit_price=100, quantity=10,
            entry_time=0, exit_time=0, pnl=0,
        )
        assert trade.return_pct == 0.0

    def test_is_winner(self) -> None:
        winner = TradeRecord(
            strategy_id="s1", symbol="X", side="BUY",
            entry_price=100, exit_price=110, quantity=1,
            entry_time=0, exit_time=0, pnl=10,
        )
        loser = TradeRecord(
            strategy_id="s1", symbol="X", side="BUY",
            entry_price=100, exit_price=90, quantity=1,
            entry_time=0, exit_time=0, pnl=-10,
        )
        assert winner.is_winner is True
        assert loser.is_winner is False


# ── StrategyPerformance ─────────────────────────────────────────────


class TestStrategyPerformance:
    def test_win_rate_empty(self) -> None:
        perf = StrategyPerformance(strategy_id="s1")
        assert perf.win_rate == 0.0

    def test_win_rate(self) -> None:
        perf = StrategyPerformance(
            strategy_id="s1", total_trades=10, winning_trades=7,
        )
        assert perf.win_rate == pytest.approx(0.7)

    def test_profit_factor_no_losses(self) -> None:
        perf = StrategyPerformance(
            strategy_id="s1", gross_profit=1000, gross_loss=0,
        )
        assert perf.profit_factor == float("inf")

    def test_profit_factor(self) -> None:
        perf = StrategyPerformance(
            strategy_id="s1", gross_profit=1000, gross_loss=500,
        )
        assert perf.profit_factor == pytest.approx(2.0)

    def test_expectancy(self) -> None:
        perf = StrategyPerformance(
            strategy_id="s1", total_trades=10, total_pnl=500,
        )
        assert perf.expectancy == pytest.approx(50.0)

    def test_sharpe_ratio_needs_minimum_data(self) -> None:
        perf = StrategyPerformance(strategy_id="s1")
        perf.daily_returns.append(0.01)
        assert perf.sharpe_ratio == 0.0

    def test_sharpe_ratio_calculation(self) -> None:
        perf = StrategyPerformance(strategy_id="s1")
        # Constant positive returns -> high Sharpe
        for _ in range(20):
            perf.daily_returns.append(100.0)
        # Std = 0 for constant returns -> Sharpe = 0
        assert perf.sharpe_ratio == 0.0

        # Variable returns
        perf2 = StrategyPerformance(strategy_id="s2")
        for i in range(20):
            perf2.daily_returns.append(100 + (i % 3) * 50)
        assert perf2.sharpe_ratio > 0

    def test_signal_accuracy(self) -> None:
        perf = StrategyPerformance(
            strategy_id="s1", total_signals=10, profitable_signals=6,
        )
        assert perf.signal_accuracy == pytest.approx(0.6)

    def test_max_drawdown_pct(self) -> None:
        perf = StrategyPerformance(
            strategy_id="s1", peak_pnl=10_000, max_drawdown=2_000,
        )
        assert perf.max_drawdown_pct == pytest.approx(20.0)

    def test_to_dict_keys(self) -> None:
        perf = StrategyPerformance(strategy_id="s1")
        d = perf.to_dict()
        expected_keys = {
            "strategy_id", "total_trades", "winning_trades", "losing_trades",
            "win_rate", "avg_win", "avg_loss", "profit_factor", "expectancy",
            "total_pnl", "max_drawdown", "max_drawdown_pct", "sharpe_ratio",
            "signal_accuracy", "total_signals",
        }
        assert set(d.keys()) == expected_keys


# ── PerformanceTracker ──────────────────────────────────────────────


class TestPerformanceTracker:
    def test_record_winning_trade(self) -> None:
        tracker = PerformanceTracker()
        trade = TradeRecord(
            strategy_id="s1", symbol="X", side="BUY",
            entry_price=100, exit_price=110, quantity=10,
            entry_time=0, exit_time=1000, pnl=100,
        )
        tracker.record_trade(trade)
        perf = tracker.get_performance("s1")
        assert perf is not None
        assert perf.total_trades == 1
        assert perf.winning_trades == 1
        assert perf.gross_profit == 100
        assert perf.max_win == 100
        assert perf.total_pnl == 100

    def test_record_losing_trade(self) -> None:
        tracker = PerformanceTracker()
        trade = TradeRecord(
            strategy_id="s1", symbol="X", side="BUY",
            entry_price=100, exit_price=90, quantity=10,
            entry_time=0, exit_time=1000, pnl=-100,
        )
        tracker.record_trade(trade)
        perf = tracker.get_performance("s1")
        assert perf is not None
        assert perf.losing_trades == 1
        assert perf.gross_loss == 100
        assert perf.max_loss == 100

    def test_drawdown_tracking(self) -> None:
        tracker = PerformanceTracker()
        # Win 200, then lose 150 -> drawdown = 150
        for pnl in [200, -150]:
            tracker.record_trade(TradeRecord(
                strategy_id="s1", symbol="X", side="BUY",
                entry_price=100, exit_price=100, quantity=1,
                entry_time=0, exit_time=0, pnl=pnl,
            ))
        perf = tracker.get_performance("s1")
        assert perf.peak_pnl == 200
        assert perf.max_drawdown == 150

    def test_record_signal(self) -> None:
        tracker = PerformanceTracker()
        tracker.record_signal("s1", profitable=True)
        tracker.record_signal("s1", profitable=False)
        tracker.record_signal("s1", profitable=True)
        perf = tracker.get_performance("s1")
        assert perf.total_signals == 3
        assert perf.profitable_signals == 2
        assert perf.signal_accuracy == pytest.approx(2 / 3)

    def test_end_of_day(self) -> None:
        tracker = PerformanceTracker()
        tracker.end_of_day("s1", 500.0)
        tracker.end_of_day("s1", -200.0)
        perf = tracker.get_performance("s1")
        assert len(perf.daily_returns) == 2
        assert list(perf.daily_returns) == [500.0, -200.0]

    def test_get_trades(self) -> None:
        tracker = PerformanceTracker()
        trade = TradeRecord(
            strategy_id="s1", symbol="X", side="BUY",
            entry_price=100, exit_price=110, quantity=1,
            entry_time=0, exit_time=0, pnl=10,
        )
        tracker.record_trade(trade)
        assert len(tracker.get_trades("s1")) == 1
        assert len(tracker.get_trades("s2")) == 0

    def test_snapshot_all(self) -> None:
        tracker = PerformanceTracker()
        tracker.record_trade(TradeRecord(
            strategy_id="s1", symbol="X", side="BUY",
            entry_price=100, exit_price=110, quantity=1,
            entry_time=0, exit_time=0, pnl=10,
        ))
        tracker.record_trade(TradeRecord(
            strategy_id="s2", symbol="Y", side="SELL",
            entry_price=100, exit_price=90, quantity=1,
            entry_time=0, exit_time=0, pnl=10,
        ))
        snapshots = tracker.snapshot_all()
        assert len(snapshots) == 2
        assert all(isinstance(s, dict) for s in snapshots)

    def test_multiple_strategies_isolated(self) -> None:
        tracker = PerformanceTracker()
        tracker.record_trade(TradeRecord(
            strategy_id="s1", symbol="X", side="BUY",
            entry_price=100, exit_price=110, quantity=1,
            entry_time=0, exit_time=0, pnl=10,
        ))
        tracker.record_trade(TradeRecord(
            strategy_id="s2", symbol="Y", side="SELL",
            entry_price=100, exit_price=90, quantity=1,
            entry_time=0, exit_time=0, pnl=-10,
        ))
        p1 = tracker.get_performance("s1")
        p2 = tracker.get_performance("s2")
        assert p1.winning_trades == 1
        assert p2.losing_trades == 1
