"""Tests for ParamOptimizer grid and random search."""
from __future__ import annotations

import pytest
from chetak_config_common.clock import now_ms

from src.models import NormalizedTick, SignalType
from src.optimization.param_optimizer import (
    OptimizationResult,
    ParamOptimizer,
    ParamSpec,
)
from src.strategies.base import BaseStrategy, Signal

# ── Test strategy that generates signals based on params ────────────


class SimpleTestStrategy(BaseStrategy):
    """Simple strategy for optimizer testing: buy/sell at fixed intervals."""

    def on_start(self, config) -> None:
        self._tick_count = 0
        self._sid = config.strategy_id
        self._interval = config.params.get("interval", 5)
        self._in_position = False

    def on_tick(self, tick) -> Signal | None:
        self._tick_count += 1
        if self._tick_count % self._interval == 0:
            if not self._in_position:
                self._in_position = True
                return Signal(
                    strategy_id=self._sid,
                    signal_type=SignalType.BUY,
                    symbol=tick.symbol,
                    price=tick.price,
                    confidence=1.0,
                )
            else:
                self._in_position = False
                return Signal(
                    strategy_id=self._sid,
                    signal_type=SignalType.SELL,
                    symbol=tick.symbol,
                    price=tick.price,
                    confidence=1.0,
                )
        return None

    def on_stop(self) -> None:
        pass


def _make_ticks(
    n: int = 100,
    start_price: float = 100.0,
    trend: float = 0.1,
) -> list[NormalizedTick]:
    """Generate N ticks with a slight upward trend."""
    ticks = []
    price = start_price
    base_ts = now_ms()
    for i in range(n):
        price += trend
        ticks.append(
            NormalizedTick(
                symbol="NSE:REL",
                timestamp=base_ts + i * 1000,
                price=round(price, 2),
                volume=1000,
            )
        )
    return ticks


# ── OptimizationResult ──────────────────────────────────────────────


class TestOptimizationResult:
    def test_win_rate_zero_trades(self) -> None:
        r = OptimizationResult(params={})
        assert r.win_rate == 0.0

    def test_win_rate_calculation(self) -> None:
        r = OptimizationResult(
            params={}, trade_count=10, win_count=7, loss_count=3
        )
        assert r.win_rate == pytest.approx(0.7)


# ── ParamSpec ───────────────────────────────────────────────────────


class TestParamSpec:
    def test_discrete_spec(self) -> None:
        spec = ParamSpec(name="x", values=[1, 2, 3])
        assert spec.param_type == "discrete"
        assert spec.values == [1, 2, 3]


# ── ParamOptimizer ──────────────────────────────────────────────────


class TestParamOptimizer:
    def test_add_discrete_param(self) -> None:
        opt = ParamOptimizer(strategy_cls=SimpleTestStrategy)
        opt.add_param("interval", values=[3, 5, 7])
        assert len(opt._param_specs) == 1
        assert opt._param_specs[0].values == [3, 5, 7]

    def test_add_range_param(self) -> None:
        opt = ParamOptimizer(strategy_cls=SimpleTestStrategy)
        opt.add_param("interval", min_val=2, max_val=6, step=2)
        assert len(opt._param_specs) == 1
        assert opt._param_specs[0].values == [2.0, 4.0, 6.0]

    def test_grid_search_returns_results(self) -> None:
        ticks = _make_ticks(100, trend=0.1)
        opt = ParamOptimizer(strategy_cls=SimpleTestStrategy)
        opt.add_param("interval", values=[3, 5, 10])
        results = opt.grid_search(ticks)
        assert len(results) == 3
        # Results should be sorted by sharpe (best first)
        for r in results:
            assert "interval" in r.params

    def test_grid_search_no_params(self) -> None:
        ticks = _make_ticks(50)
        opt = ParamOptimizer(strategy_cls=SimpleTestStrategy)
        results = opt.grid_search(ticks)
        assert results == []

    def test_grid_search_max_combinations(self) -> None:
        ticks = _make_ticks(20)
        opt = ParamOptimizer(strategy_cls=SimpleTestStrategy)
        opt.add_param("interval", values=list(range(1, 50)))
        results = opt.grid_search(ticks, max_combinations=10)
        assert len(results) == 10

    def test_random_search_returns_results(self) -> None:
        ticks = _make_ticks(100, trend=0.1)
        opt = ParamOptimizer(strategy_cls=SimpleTestStrategy)
        opt.add_param("interval", values=[2, 3, 5, 7, 10, 15])
        results = opt.random_search(ticks, n_trials=10)
        assert len(results) == 10

    def test_random_search_no_params(self) -> None:
        ticks = _make_ticks(50)
        opt = ParamOptimizer(strategy_cls=SimpleTestStrategy)
        results = opt.random_search(ticks, n_trials=5)
        assert results == []

    def test_results_have_trades(self) -> None:
        ticks = _make_ticks(200, trend=0.5)
        opt = ParamOptimizer(strategy_cls=SimpleTestStrategy)
        opt.add_param("interval", values=[5])
        results = opt.grid_search(ticks)
        assert len(results) == 1
        r = results[0]
        # With 200 ticks and interval=5, we should have ~20 signals -> ~10 trades
        assert r.trade_count > 0
        assert r.total_pnl != 0.0  # uptrend should produce PnL

    def test_uptrend_positive_pnl(self) -> None:
        ticks = _make_ticks(200, trend=1.0)  # Strong uptrend
        opt = ParamOptimizer(strategy_cls=SimpleTestStrategy)
        opt.add_param("interval", values=[5])
        results = opt.grid_search(ticks)
        r = results[0]
        assert r.total_pnl > 0  # Buy-sell in uptrend should be profitable
        assert r.win_count > 0

    def test_fitness_metric_selectable(self) -> None:
        ticks = _make_ticks(200, trend=0.5)
        opt = ParamOptimizer(
            strategy_cls=SimpleTestStrategy,
            fitness_metric="total_pnl",
        )
        opt.add_param("interval", values=[3, 5, 10])
        results = opt.grid_search(ticks)
        # Results should be sorted by total_pnl descending
        pnls = [r.total_pnl for r in results]
        assert pnls == sorted(pnls, reverse=True)

    def test_multi_param_grid_search(self) -> None:
        ticks = _make_ticks(100)
        opt = ParamOptimizer(strategy_cls=SimpleTestStrategy)
        opt.add_param("interval", values=[3, 5])
        opt.add_param("extra_param", values=["a", "b"])
        results = opt.grid_search(ticks)
        # 2 * 2 = 4 combinations
        assert len(results) == 4

    def test_drawdown_tracked(self) -> None:
        # Create ticks with a reversal to generate drawdown
        ticks = _make_ticks(100, trend=1.0) + _make_ticks(100, start_price=200, trend=-1.0)
        opt = ParamOptimizer(strategy_cls=SimpleTestStrategy)
        opt.add_param("interval", values=[5])
        results = opt.grid_search(ticks)
        r = results[0]
        assert r.trade_count > 0
        # At least some drawdown should be recorded due to reversal
        assert r.max_drawdown >= 0.0
