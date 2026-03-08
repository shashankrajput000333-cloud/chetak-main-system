"""Tests for StrategyAllocator — capital-weighted allocation with safety rails."""
from __future__ import annotations

from src.analytics.strategy_allocator import (
    StrategyAllocator,
    StrategyScore,
)


def _score(
    strategy_type: str = "ema_crossover",
    symbol: str = "NSE:RELIANCE",
    sharpe_20d: float = 1.5,
    sharpe_backtest: float = 1.2,
    pnl_20d: float = 5000.0,
    win_rate_20d: float = 0.55,
    consecutive_losses: int = 0,
    correlation_penalty: float = 1.0,
    regime_affinity: float = 1.0,
) -> StrategyScore:
    return StrategyScore(
        strategy_type=strategy_type,
        symbol=symbol,
        sharpe_20d=sharpe_20d,
        sharpe_backtest=sharpe_backtest,
        pnl_20d=pnl_20d,
        win_rate_20d=win_rate_20d,
        consecutive_losses=consecutive_losses,
        correlation_penalty=correlation_penalty,
        regime_affinity=regime_affinity,
    )


class TestEmergencyFilter:
    def test_three_consecutive_losses_disables(self) -> None:
        scores = [_score(consecutive_losses=3)]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert results[0].active is False
        assert results[0].reason == "emergency_disable"
        assert results[0].allocation == 0.0

    def test_two_consecutive_losses_ok(self) -> None:
        scores = [_score(consecutive_losses=2)]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert results[0].active is True


class TestSharpeFilter:
    def test_below_minimum_sharpe_benched(self) -> None:
        scores = [_score(sharpe_20d=0.1, sharpe_backtest=0.2)]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert results[0].active is False
        assert results[0].reason == "low_sharpe"

    def test_above_minimum_sharpe_active(self) -> None:
        scores = [_score(sharpe_20d=0.5, sharpe_backtest=0.4)]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert results[0].active is True

    def test_blended_sharpe_is_60_40(self) -> None:
        scores = [_score(sharpe_20d=1.0, sharpe_backtest=0.5)]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        # 0.6 * 1.0 + 0.4 * 0.5 = 0.8
        assert abs(results[0].blended_sharpe - 0.8) < 0.01


class TestAllocation:
    def test_higher_sharpe_gets_more_capital(self) -> None:
        scores = [
            _score(strategy_type="ema_crossover", symbol="NSE:RELIANCE", sharpe_20d=2.0, sharpe_backtest=1.8),
            _score(strategy_type="macd_momentum", symbol="NSE:TCS", sharpe_20d=1.0, sharpe_backtest=0.8),
        ]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        active = [r for r in results if r.active]
        assert active[0].allocation > active[1].allocation

    def test_total_allocation_equals_budget(self) -> None:
        scores = [
            _score(strategy_type="a", symbol="NSE:A", sharpe_20d=1.5),
            _score(strategy_type="b", symbol="NSE:B", sharpe_20d=1.0),
            _score(strategy_type="c", symbol="NSE:C", sharpe_20d=0.8),
        ]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        total = sum(r.allocation for r in results if r.active)
        assert abs(total - 500_000) < 1.0  # float tolerance

    def test_single_strategy_cap_30_pct(self) -> None:
        scores = [
            _score(strategy_type="a", symbol="NSE:A", sharpe_20d=5.0, sharpe_backtest=5.0),
            _score(strategy_type="b", symbol="NSE:B", sharpe_20d=0.5, sharpe_backtest=0.5),
        ]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        for r in results:
            assert r.allocation <= 500_000 * 0.30 + 1.0  # 30% cap

    def test_empty_scores_returns_empty(self) -> None:
        results = StrategyAllocator.allocate([], risk_budget=500_000)
        assert results == []


class TestSpecialCases:
    def test_pair_trading_never_allocated(self) -> None:
        scores = [_score(strategy_type="pair_trading", sharpe_20d=3.0)]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert results[0].active is False
        assert results[0].reason == "manual_only"

    def test_ml_signal_without_model_not_allocated(self) -> None:
        scores = [_score(strategy_type="ml_signal")]
        results = StrategyAllocator.allocate(
            scores, risk_budget=500_000, active_ml_symbols=set(),
        )
        assert results[0].active is False
        assert results[0].reason == "no_ml_model"

    def test_ml_signal_with_model_allocated(self) -> None:
        scores = [_score(strategy_type="ml_signal", symbol="NSE:RELIANCE")]
        results = StrategyAllocator.allocate(
            scores, risk_budget=500_000, active_ml_symbols={"NSE:RELIANCE"},
        )
        assert results[0].active is True

    def test_insufficient_data_skipped(self) -> None:
        scores = [_score(sharpe_20d=float("nan"))]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert results[0].active is False
        assert results[0].reason == "insufficient_data"


class TestCorrelationPenalty:
    def test_correlated_strategies_share_allocation(self) -> None:
        scores = [
            _score(strategy_type="ema_crossover", symbol="NSE:HDFCBANK",
                   sharpe_20d=1.5, correlation_penalty=0.5),
            _score(strategy_type="macd_momentum", symbol="NSE:ICICIBANK",
                   sharpe_20d=1.5, correlation_penalty=0.5),
        ]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        active = [r for r in results if r.active]
        # Both active but each gets less than they would uncorrelated
        for r in active:
            assert r.allocation < 250_000


class TestConfigOverrides:
    def test_custom_min_sharpe(self) -> None:
        scores = [_score(sharpe_20d=0.4, sharpe_backtest=0.4)]
        # Default min=0.3 → active
        r1 = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert r1[0].active is True
        # Custom min=0.5 → benched
        r2 = StrategyAllocator.allocate(scores, risk_budget=500_000, min_sharpe=0.5)
        assert r2[0].active is False

    def test_custom_max_single_pct(self) -> None:
        scores = [_score(sharpe_20d=3.0, sharpe_backtest=3.0)]
        results = StrategyAllocator.allocate(
            scores, risk_budget=500_000, max_single_pct=0.20,
        )
        assert results[0].allocation <= 500_000 * 0.20 + 1.0
