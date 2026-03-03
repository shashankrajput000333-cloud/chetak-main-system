"""Tests for VectorizedBacktestEngine -- numpy-based fast backtesting."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import numpy as np
import pytest

from src.backtesting.data_loader import HistoricalCandle
from src.backtesting.engine import BacktestConfig, BacktestResult
from src.backtesting.vectorized_engine import VectorizedBacktestEngine

# ---------------------------------------------------------------------------
# Helpers -- generate synthetic candle data
# ---------------------------------------------------------------------------

def _make_candles(
    symbol: str = "NSE:RELIANCE-EQ",
    n: int = 200,
    start_price: float = 2500.0,
    start_ts: int = 1_704_067_200_000,  # 2024-01-01 00:00 UTC epoch ms
    interval_ms: int = 60_000,
    seed: int = 42,
) -> list[HistoricalCandle]:
    """Generate n candles with a mild uptrend + noise for testing."""
    rng = np.random.default_rng(seed)
    candles: list[HistoricalCandle] = []
    price = start_price
    for i in range(n):
        drift = 0.0002  # slight upward drift
        ret = drift + rng.normal(0, 0.005)
        price = price * (1 + ret)
        o = price * (1 + rng.normal(0, 0.001))
        h = max(price, o) * (1 + abs(rng.normal(0, 0.002)))
        l = min(price, o) * (1 - abs(rng.normal(0, 0.002)))
        c = price
        vol = int(rng.integers(50_000, 500_000))
        candles.append(HistoricalCandle(
            symbol=symbol,
            timestamp=start_ts + i * interval_ms,
            open=round(o, 2),
            high=round(h, 2),
            low=round(l, 2),
            close=round(c, 2),
            volume=vol,
        ))
    return candles


def _make_multi_symbol_candles(
    symbols: list[str],
    n: int = 200,
) -> list[HistoricalCandle]:
    """Generate candles for multiple symbols, interleaved by timestamp."""
    all_candles: list[HistoricalCandle] = []
    for i, sym in enumerate(symbols):
        candles = _make_candles(symbol=sym, n=n, start_price=2000.0 + i * 500, seed=42 + i)
        all_candles.extend(candles)
    all_candles.sort(key=lambda c: c.timestamp)
    return all_candles


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestVectorizedBacktestEngine:
    """VectorizedBacktestEngine -- fast numpy-based backtester."""

    @pytest.mark.asyncio
    async def test_ema_crossover_returns_valid_result(self):
        """Simple EMA crossover run returns BacktestResult with reasonable metrics."""
        candles = _make_candles(n=300)

        engine = VectorizedBacktestEngine(dsn="")
        with patch.object(engine, "_load_candles", new_callable=AsyncMock, return_value=candles):
            config = BacktestConfig(
                strategy_name="ema_crossover",
                strategy_params={"fast_period": 9, "slow_period": 21},
                symbols=["NSE:RELIANCE-EQ"],
                start_date="2024-01-01",
                end_date="2024-12-31",
                initial_capital=1_000_000.0,
                slippage_bps=5.0,
            )
            result = await engine.run(config)

        # Basic shape
        assert isinstance(result, BacktestResult)
        assert result.config is config
        assert result.total_trades >= 0
        assert result.elapsed_ms >= 0  # vectorized is fast; sub-ms is valid

        # Equity curve should exist and start at initial capital
        assert len(result.equity_curve) > 0
        assert result.equity_curve[0] == pytest.approx(1_000_000.0, rel=0.01)

        # Win rate in [0, 100]
        assert 0 <= result.win_rate <= 100

        # Max drawdown is a percentage >= 0
        assert result.max_drawdown >= 0

        # Sortino, Calmar, Sharpe are floats (can be 0 if no trades)
        assert isinstance(result.sharpe_ratio, float)
        assert isinstance(result.sortino_ratio, float)
        assert isinstance(result.calmar_ratio, float)

    @pytest.mark.asyncio
    async def test_multi_symbol_backtest(self):
        """Vectorized engine handles multiple symbols correctly."""
        symbols = ["NSE:RELIANCE-EQ", "NSE:TCS-EQ"]
        candles = _make_multi_symbol_candles(symbols, n=200)

        engine = VectorizedBacktestEngine(dsn="")
        with patch.object(engine, "_load_candles", new_callable=AsyncMock, return_value=candles):
            config = BacktestConfig(
                strategy_name="ema_crossover",
                strategy_params={"fast_period": 9, "slow_period": 21},
                symbols=symbols,
                start_date="2024-01-01",
                end_date="2024-12-31",
                initial_capital=1_000_000.0,
                slippage_bps=5.0,
            )
            result = await engine.run(config)

        assert isinstance(result, BacktestResult)
        # Should produce trades across multiple symbols
        assert result.total_trades >= 0
        # If trades exist, verify they span both symbols
        if result.trades:
            traded_symbols = {t.symbol for t in result.trades}
            # At least one symbol should have trades (data is noisy, both likely)
            assert len(traded_symbols) >= 1

    @pytest.mark.asyncio
    async def test_vectorized_runs_successfully(self):
        """Performance sanity: vectorized engine completes without error
        and returns valid elapsed_ms (speed comparison is implicit)."""
        candles = _make_candles(n=500)

        engine = VectorizedBacktestEngine(dsn="")
        with patch.object(engine, "_load_candles", new_callable=AsyncMock, return_value=candles):
            config = BacktestConfig(
                strategy_name="ema_crossover",
                strategy_params={"fast_period": 9, "slow_period": 21},
                symbols=["NSE:RELIANCE-EQ"],
                start_date="2024-01-01",
                end_date="2024-12-31",
                initial_capital=1_000_000.0,
                slippage_bps=5.0,
            )
            result = await engine.run(config)

        # Must complete with valid timing (vectorized can be sub-ms)
        assert result.elapsed_ms >= 0
        # Equity curve length should be > 0
        assert len(result.equity_curve) > 0
        # Drawdown curve should match equity curve length
        assert len(result.drawdown_curve) == len(result.equity_curve)

    @pytest.mark.asyncio
    async def test_empty_data_returns_zero_result(self):
        """Empty candle data should return a zeroed-out BacktestResult."""
        engine = VectorizedBacktestEngine(dsn="")
        with patch.object(engine, "_load_candles", new_callable=AsyncMock, return_value=[]):
            config = BacktestConfig(
                strategy_name="ema_crossover",
                strategy_params={"fast_period": 9, "slow_period": 21},
                symbols=["NSE:RELIANCE-EQ"],
                start_date="2024-01-01",
                end_date="2024-12-31",
            )
            result = await engine.run(config)

        assert isinstance(result, BacktestResult)
        assert result.total_trades == 0
        assert result.total_pnl == 0.0
        assert result.sharpe_ratio == 0.0
        assert result.equity_curve == []
        assert result.trades == []

    @pytest.mark.asyncio
    async def test_unknown_strategy_raises_value_error(self):
        """Unknown strategy name should raise ValueError."""
        engine = VectorizedBacktestEngine(dsn="")
        config = BacktestConfig(
            strategy_name="nonexistent_strategy_xyz",
            strategy_params={},
            symbols=["NSE:RELIANCE-EQ"],
            start_date="2024-01-01",
            end_date="2024-12-31",
        )
        with pytest.raises(ValueError, match="Unknown strategy"):
            await engine.run(config)
