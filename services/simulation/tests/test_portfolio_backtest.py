"""Tests for PortfolioBacktestEngine — multi-strategy portfolio backtesting."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from src.backtesting.engine import BacktestConfig, BacktestResult
from src.backtesting.portfolio_engine import (
    PortfolioBacktestConfig,
    PortfolioBacktestEngine,
)

# ---------------------------------------------------------------------------
# Helpers — synthetic BacktestResult factories
# ---------------------------------------------------------------------------

def _make_result(
    name: str,
    capital: float,
    equity: list[float],
    pnl: float,
    sharpe: float = 1.0,
    max_dd: float = 5.0,
    trades: int = 10,
) -> BacktestResult:
    """Create a synthetic BacktestResult for testing."""
    return BacktestResult(
        config=BacktestConfig(
            strategy_name=name,
            strategy_params={},
            symbols=["NSE:RELIANCE-EQ"],
            start_date="2025-01-01",
            end_date="2025-12-31",
            initial_capital=capital,
        ),
        total_pnl=pnl,
        total_trades=trades,
        win_rate=60.0,
        sharpe_ratio=sharpe,
        sortino_ratio=1.2,
        max_drawdown=max_dd,
        profit_factor=1.5,
        equity_curve=equity,
        elapsed_ms=50.0,
    )


# ---------------------------------------------------------------------------
# Test: 2-strategy portfolio runs both strategies
# ---------------------------------------------------------------------------

class TestPortfolioTwoStrategy:
    """Running a portfolio with 2 strategies delegates to BacktestEngine twice."""

    @pytest.mark.asyncio
    async def test_two_strategy_portfolio(self) -> None:
        result_a = _make_result(
            "ema_crossover", 500_000.0,
            [500_000.0, 502_000.0, 504_000.0, 503_000.0, 505_000.0],
            pnl=5_000.0, sharpe=1.2, max_dd=3.0,
        )
        result_b = _make_result(
            "rsi_mean_reversion", 500_000.0,
            [500_000.0, 499_000.0, 501_000.0, 503_000.0, 506_000.0],
            pnl=6_000.0, sharpe=0.9, max_dd=4.0,
        )

        mock_engine = AsyncMock()
        mock_engine.run = AsyncMock(side_effect=[result_a, result_b])

        config = PortfolioBacktestConfig(
            strategies=[
                {"name": "ema_crossover", "params": {"fast": 9}, "symbols": ["NSE:RELIANCE-EQ"]},
                {"name": "rsi_mean_reversion", "params": {}, "symbols": ["NSE:TCS-EQ"]},
            ],
            total_capital=1_000_000.0,
            allocation="equal_weight",
            rebalance_frequency="none",
            start_date="2025-01-01",
            end_date="2025-12-31",
            slippage_bps=5.0,
        )

        engine = PortfolioBacktestEngine(backtest_engine=mock_engine)
        result = await engine.run(config)

        # Both strategies were executed
        assert mock_engine.run.call_count == 2
        assert len(result.per_strategy_results) == 2
        assert result.per_strategy_results[0].config.strategy_name == "ema_crossover"
        assert result.per_strategy_results[1].config.strategy_name == "rsi_mean_reversion"

        # Aggregate equity curve has same length as individual curves
        assert len(result.aggregate_equity_curve) == 5

        # Aggregate PnL is sum of individual PnLs
        assert result.aggregate_pnl == pytest.approx(11_000.0, abs=1.0)


# ---------------------------------------------------------------------------
# Test: equal_weight allocation splits capital evenly
# ---------------------------------------------------------------------------

class TestEqualWeightAllocation:
    """equal_weight allocation gives each strategy total_capital / N."""

    @pytest.mark.asyncio
    async def test_equal_weight_splits_capital(self) -> None:
        captured_configs: list[BacktestConfig] = []

        async def capture_run(config: BacktestConfig) -> BacktestResult:
            captured_configs.append(config)
            return _make_result(
                config.strategy_name,
                config.initial_capital,
                [config.initial_capital, config.initial_capital + 1000],
                pnl=1000.0,
            )

        mock_engine = AsyncMock()
        mock_engine.run = AsyncMock(side_effect=capture_run)

        config = PortfolioBacktestConfig(
            strategies=[
                {"name": "strat_a", "params": {}, "symbols": ["NSE:A-EQ"]},
                {"name": "strat_b", "params": {}, "symbols": ["NSE:B-EQ"]},
                {"name": "strat_c", "params": {}, "symbols": ["NSE:C-EQ"]},
            ],
            total_capital=900_000.0,
            allocation="equal_weight",
            rebalance_frequency="none",
            start_date="2025-01-01",
            end_date="2025-12-31",
        )

        engine = PortfolioBacktestEngine(backtest_engine=mock_engine)
        await engine.run(config)

        # Each strategy gets 300,000 (900,000 / 3)
        assert len(captured_configs) == 3
        for cfg in captured_configs:
            assert cfg.initial_capital == pytest.approx(300_000.0)


# ---------------------------------------------------------------------------
# Test: risk_parity allocation uses inverse-volatility weighting
# ---------------------------------------------------------------------------

class TestRiskParityAllocation:
    """risk_parity weights by inverse volatility of equity curve returns."""

    @pytest.mark.asyncio
    async def test_risk_parity_allocation(self) -> None:
        """Strategy with lower vol gets more capital on second pass."""
        # First pass: equal weight to estimate volatility
        # Low-vol strategy: tiny fluctuations
        low_vol_equity = [500_000.0, 500_100.0, 500_200.0, 500_300.0, 500_400.0]
        # High-vol strategy: large swings
        high_vol_equity = [500_000.0, 520_000.0, 480_000.0, 530_000.0, 510_000.0]

        call_count = 0
        captured_configs: list[BacktestConfig] = []

        async def mock_run(config: BacktestConfig) -> BacktestResult:
            nonlocal call_count
            captured_configs.append(config)
            call_count += 1
            if config.strategy_name == "low_vol":
                return _make_result("low_vol", config.initial_capital, low_vol_equity, pnl=400.0)
            return _make_result("high_vol", config.initial_capital, high_vol_equity, pnl=10_000.0)

        mock_engine = AsyncMock()
        mock_engine.run = AsyncMock(side_effect=mock_run)

        config = PortfolioBacktestConfig(
            strategies=[
                {"name": "low_vol", "params": {}, "symbols": ["NSE:A-EQ"]},
                {"name": "high_vol", "params": {}, "symbols": ["NSE:B-EQ"]},
            ],
            total_capital=1_000_000.0,
            allocation="risk_parity",
            rebalance_frequency="none",
            start_date="2025-01-01",
            end_date="2025-12-31",
        )

        engine = PortfolioBacktestEngine(backtest_engine=mock_engine)
        await engine.run(config)

        # risk_parity runs first pass (equal weight) then second pass (adjusted)
        # First pass: 2 calls (equal weight), second pass: 2 calls (risk-parity weighted)
        assert mock_engine.run.call_count == 4

        # The second-pass configs should give low_vol MORE capital than high_vol
        second_pass_configs = captured_configs[2:]
        low_vol_cfg = next(c for c in second_pass_configs if c.strategy_name == "low_vol")
        high_vol_cfg = next(c for c in second_pass_configs if c.strategy_name == "high_vol")
        assert low_vol_cfg.initial_capital > high_vol_cfg.initial_capital


# ---------------------------------------------------------------------------
# Test: correlation matrix computation
# ---------------------------------------------------------------------------

class TestCorrelationMatrix:
    """Correlation matrix is computed from per-strategy equity curve returns."""

    @pytest.mark.asyncio
    async def test_correlation_matrix_shape_and_values(self) -> None:
        # Perfectly correlated curves (same shape, different scale)
        equity_a = [100_000.0, 101_000.0, 102_000.0, 101_500.0, 103_000.0]
        equity_b = [100_000.0, 102_000.0, 104_000.0, 103_000.0, 106_000.0]

        result_a = _make_result("strat_a", 100_000.0, equity_a, pnl=3_000.0)
        result_b = _make_result("strat_b", 100_000.0, equity_b, pnl=6_000.0)

        mock_engine = AsyncMock()
        mock_engine.run = AsyncMock(side_effect=[result_a, result_b])

        config = PortfolioBacktestConfig(
            strategies=[
                {"name": "strat_a", "params": {}, "symbols": ["NSE:A-EQ"]},
                {"name": "strat_b", "params": {}, "symbols": ["NSE:B-EQ"]},
            ],
            total_capital=200_000.0,
            allocation="equal_weight",
            rebalance_frequency="none",
            start_date="2025-01-01",
            end_date="2025-12-31",
        )

        engine = PortfolioBacktestEngine(backtest_engine=mock_engine)
        result = await engine.run(config)

        # 2x2 correlation matrix
        corr = result.correlation_matrix
        assert len(corr) == 2
        assert len(corr[0]) == 2

        # Diagonal is 1.0
        assert corr[0][0] == pytest.approx(1.0, abs=0.01)
        assert corr[1][1] == pytest.approx(1.0, abs=0.01)

        # These curves move in the same direction -> high positive correlation
        assert corr[0][1] > 0.8
        assert corr[1][0] == pytest.approx(corr[0][1], abs=0.001)


# ---------------------------------------------------------------------------
# Test: rebalancing (monthly frequency triggers capital redistribution)
# ---------------------------------------------------------------------------

class TestRebalancing:
    """Monthly rebalancing redistributes capital based on allocation method."""

    @pytest.mark.asyncio
    async def test_rebalance_monthly_recorded(self) -> None:
        """With monthly rebalance, the result includes rebalance metadata."""
        equity = [500_000.0, 501_000.0, 502_000.0]

        async def mock_run(config: BacktestConfig) -> BacktestResult:
            return _make_result(config.strategy_name, config.initial_capital, equity, pnl=2000.0)

        mock_engine = AsyncMock()
        mock_engine.run = AsyncMock(side_effect=mock_run)

        config = PortfolioBacktestConfig(
            strategies=[
                {"name": "strat_a", "params": {}, "symbols": ["NSE:A-EQ"]},
                {"name": "strat_b", "params": {}, "symbols": ["NSE:B-EQ"]},
            ],
            total_capital=1_000_000.0,
            allocation="equal_weight",
            rebalance_frequency="monthly",
            start_date="2025-01-01",
            end_date="2025-12-31",
        )

        engine = PortfolioBacktestEngine(backtest_engine=mock_engine)
        result = await engine.run(config)

        # Result has rebalance_frequency recorded
        assert result.config.rebalance_frequency == "monthly"

        # Diversification ratio is >= 1.0 for any multi-strategy portfolio
        assert result.diversification_ratio >= 1.0

        # Aggregate sharpe is computed
        assert isinstance(result.aggregate_sharpe, float)

        # Aggregate max drawdown is computed
        assert isinstance(result.aggregate_max_drawdown, float)
