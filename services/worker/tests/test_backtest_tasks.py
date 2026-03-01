"""Tests for auto self-backtesting Celery task."""
from __future__ import annotations

import sys
from types import ModuleType
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Stub out asyncpg and simulation engine modules so lazy imports resolve.
# ---------------------------------------------------------------------------
_mock_asyncpg = MagicMock()
_mock_asyncpg.create_pool = AsyncMock()

# Build the simulation module chain so `from simulation.src.backtesting.engine
# import BacktestConfig, BacktestEngine` works at import time.
_engine_mod = ModuleType("simulation.src.backtesting.engine")
_engine_mod.BacktestConfig = MagicMock()  # type: ignore[attr-defined]
_engine_mod.BacktestEngine = MagicMock()  # type: ignore[attr-defined]

_SIM_MODULES = {
    "asyncpg": _mock_asyncpg,
    "simulation": ModuleType("simulation"),
    "simulation.src": ModuleType("simulation.src"),
    "simulation.src.backtesting": ModuleType("simulation.src.backtesting"),
    "simulation.src.backtesting.engine": _engine_mod,
}

for _name, _mod in _SIM_MODULES.items():
    if _name not in sys.modules:
        sys.modules[_name] = _mod


def _make_async_cm(return_value):
    """Create an async context manager mock."""
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=return_value)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


class TestAutoBacktestTask:
    @pytest.mark.asyncio
    async def test_runs_backtest_for_each_active_strategy(self) -> None:
        from src.tasks.backtest_tasks import _run_auto_backtest_async

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(
            return_value=[
                {
                    "strategy_id": "strat_1",
                    "strategy_type": "ema_crossover",
                    "parameters": '{"symbols": ["NSE:RELIANCE"]}',
                },
                {
                    "strategy_id": "strat_2",
                    "strategy_type": "vwap_reversion",
                    "parameters": '{"symbols": ["NSE:TCS"]}',
                },
            ]
        )

        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)
        mock_pool.close = AsyncMock()

        _mock_asyncpg.create_pool = AsyncMock(return_value=mock_pool)

        mock_engine_inst = AsyncMock()
        mock_engine_inst.run = AsyncMock(
            return_value=MagicMock(
                sharpe_ratio=1.5,
                max_drawdown=0.08,
                total_pnl=50000.0,
                total_trades=100,
                win_rate=0.55,
            )
        )

        _engine_mod.BacktestEngine = MagicMock(return_value=mock_engine_inst)

        with (
            patch(
                "src.tasks.backtest_tasks._store_ranking",
                new_callable=AsyncMock,
            ),
            patch(
                "src.tasks.backtest_tasks._get_previous_ranking",
                new_callable=AsyncMock,
                return_value=None,
            ),
        ):
            result = await _run_auto_backtest_async(
                "postgresql://test", lookback_days=90
            )

        assert result["strategies_tested"] == 2
        assert mock_engine_inst.run.call_count == 2

    @pytest.mark.asyncio
    async def test_skips_strategy_without_symbols(self) -> None:
        from src.tasks.backtest_tasks import _run_auto_backtest_async

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(
            return_value=[
                {
                    "strategy_id": "strat_1",
                    "strategy_type": "ema_crossover",
                    "parameters": "{}",  # no symbols
                },
            ]
        )

        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)
        mock_pool.close = AsyncMock()

        _mock_asyncpg.create_pool = AsyncMock(return_value=mock_pool)

        result = await _run_auto_backtest_async("postgresql://test")

        assert result["strategies_tested"] == 0

    @pytest.mark.asyncio
    async def test_handles_backtest_failure_gracefully(self) -> None:
        from src.tasks.backtest_tasks import _run_auto_backtest_async

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(
            return_value=[
                {
                    "strategy_id": "strat_1",
                    "strategy_type": "ema_crossover",
                    "parameters": '{"symbols": ["NSE:RELIANCE"]}',
                },
            ]
        )

        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)
        mock_pool.close = AsyncMock()

        _mock_asyncpg.create_pool = AsyncMock(return_value=mock_pool)

        mock_engine_inst = AsyncMock()
        mock_engine_inst.run = AsyncMock(
            side_effect=Exception("Backtest exploded")
        )
        _engine_mod.BacktestEngine = MagicMock(return_value=mock_engine_inst)

        result = await _run_auto_backtest_async("postgresql://test")

        assert result["strategies_tested"] == 0
        assert result["errors"] == 1


class TestCheckDegradation:
    @pytest.mark.asyncio
    async def test_no_previous_no_alerts(self) -> None:
        from src.tasks.backtest_tasks import BacktestRanking, _check_degradation

        current = BacktestRanking(
            strategy_id="s1",
            strategy_type="ema",
            sharpe_ratio=1.5,
            max_drawdown=0.08,
            total_pnl=50000.0,
            total_trades=100,
            win_rate=0.55,
            run_date="2026-03-01",
            lookback_days=90,
        )
        alerts = await _check_degradation(current, None)
        assert alerts == []

    @pytest.mark.asyncio
    async def test_sharpe_drop_triggers_alert(self) -> None:
        from src.tasks.backtest_tasks import BacktestRanking, _check_degradation

        previous = BacktestRanking(
            strategy_id="s1",
            strategy_type="ema",
            sharpe_ratio=2.0,
            max_drawdown=0.05,
            total_pnl=80000.0,
            total_trades=120,
            win_rate=0.60,
            run_date="2026-02-28",
            lookback_days=90,
        )
        current = BacktestRanking(
            strategy_id="s1",
            strategy_type="ema",
            sharpe_ratio=1.4,
            max_drawdown=0.05,
            total_pnl=40000.0,
            total_trades=100,
            win_rate=0.50,
            run_date="2026-03-01",
            lookback_days=90,
        )
        alerts = await _check_degradation(current, previous)
        assert len(alerts) == 1
        assert "Sharpe degradation" in alerts[0]

    @pytest.mark.asyncio
    async def test_drawdown_increase_triggers_alert(self) -> None:
        from src.tasks.backtest_tasks import BacktestRanking, _check_degradation

        previous = BacktestRanking(
            strategy_id="s1",
            strategy_type="ema",
            sharpe_ratio=1.5,
            max_drawdown=0.05,
            total_pnl=50000.0,
            total_trades=100,
            win_rate=0.55,
            run_date="2026-02-28",
            lookback_days=90,
        )
        current = BacktestRanking(
            strategy_id="s1",
            strategy_type="ema",
            sharpe_ratio=1.5,
            max_drawdown=0.10,
            total_pnl=50000.0,
            total_trades=100,
            win_rate=0.55,
            run_date="2026-03-01",
            lookback_days=90,
        )
        alerts = await _check_degradation(current, previous)
        assert len(alerts) == 1
        assert "Drawdown increase" in alerts[0]
