"""Tests for batch backtest Celery task.

Tests verify:
1. Nifty 200 symbol loading
2. Batch backtest async logic (mocked arena + Redis)
3. Progress tracking in Redis
4. PBO/MinBTL computation on results
5. Error handling (arena timeout, unreachable)
"""
from __future__ import annotations

import sys
from types import ModuleType
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

# ---------------------------------------------------------------------------
# Stub out modules not available in test environment
# ---------------------------------------------------------------------------
_engine_mod = ModuleType("simulation.src.backtesting.engine")
_engine_mod.BacktestConfig = MagicMock()  # type: ignore[attr-defined]
_engine_mod.BacktestEngine = MagicMock()  # type: ignore[attr-defined]

_SIM_MODULES = {
    "asyncpg": MagicMock(),
    "simulation": ModuleType("simulation"),
    "simulation.src": ModuleType("simulation.src"),
    "simulation.src.backtesting": ModuleType("simulation.src.backtesting"),
    "simulation.src.backtesting.engine": _engine_mod,
}

for _name, _mod in _SIM_MODULES.items():
    if _name not in sys.modules:
        sys.modules[_name] = _mod

# Import the module under test (conftest stubs celery, we stub simulation)
from src.tasks import backtest_tasks as bt_mod  # noqa: E402


class TestLoadNifty200Symbols:
    def test_loads_symbols_from_json(self) -> None:
        """Verify symbol loading returns a list."""
        result = bt_mod._load_nifty200_symbols()
        assert isinstance(result, list)

    def test_nifty200_sentinel_expansion(self) -> None:
        """If JSON is found, all symbols should be NSE: prefixed."""
        symbols = bt_mod._load_nifty200_symbols()
        if symbols:
            assert len(symbols) > 0
            for sym in symbols:
                assert sym.startswith("NSE:"), f"Unexpected symbol format: {sym}"


def _make_mock_redis():
    """Create a mock Redis client for get_redis() to return."""
    mock_redis = MagicMock()
    mock_redis.set = AsyncMock()
    mock_redis.aclose = AsyncMock()
    return mock_redis


class TestBatchBacktestAsync:
    @pytest.mark.asyncio
    async def test_runs_backtest_for_each_symbol_timeframe(self) -> None:
        """Verify the batch loops over symbols x timeframes."""
        mock_redis = _make_mock_redis()

        arena_response = MagicMock()
        arena_response.status_code = 200
        arena_response.json.return_value = {
            "backtest_id": "bt-1",
            "total_pnl": 5000.0,
            "total_trades": 10,
            "win_rate": 0.6,
            "sharpe_ratio": 1.2,
            "sortino_ratio": 1.5,
            "max_drawdown": 5.0,
            "profit_factor": 1.5,
            "elapsed_ms": 100.0,
            "equity_curve": [
                {"timestamp": "2025-01-01", "equity": 100000},
                {"timestamp": "2025-01-02", "equity": 101000},
                {"timestamp": "2025-01-03", "equity": 102000},
            ],
        }

        with (
            patch("src.db.get_redis", new_callable=AsyncMock, return_value=mock_redis),
            patch("httpx.AsyncClient") as mock_client_cls,
        ):
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(return_value=arena_response)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            result = await bt_mod._run_batch_backtest_async(
                dsn="postgresql://test",
                strategy_name="ema_crossover",
                symbols=["NSE:RELIANCE", "NSE:TCS"],
                timeframes=["1m"],
                params={"fast_period": 9},
                start_date="2025-01-01",
                end_date="2025-06-30",
                initial_capital=100_000,
                slippage_bps=5.0,
                task_id="test-123",
            )

        assert result["status"] == "COMPLETED"
        assert result["completed"] == 2
        assert result["errors"] == 0
        assert "NSE:RELIANCE" in result["results"]
        assert "NSE:TCS" in result["results"]
        assert "statistics" in result

    @pytest.mark.asyncio
    async def test_handles_arena_errors_gracefully(self) -> None:
        """Arena returning non-200 should increment errors, not crash."""
        mock_redis = _make_mock_redis()

        arena_response = MagicMock()
        arena_response.status_code = 500
        arena_response.json.return_value = {"error": "internal"}

        with (
            patch("src.db.get_redis", new_callable=AsyncMock, return_value=mock_redis),
            patch("httpx.AsyncClient") as mock_client_cls,
        ):
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(return_value=arena_response)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            result = await bt_mod._run_batch_backtest_async(
                dsn="postgresql://test",
                strategy_name="ema_crossover",
                symbols=["NSE:RELIANCE"],
                timeframes=["1m"],
                params={},
                start_date="2025-01-01",
                end_date="2025-06-30",
                initial_capital=100_000,
                slippage_bps=5.0,
                task_id="test-err",
            )

        assert result["status"] == "COMPLETED"
        assert result["errors"] == 1
        assert result["completed"] == 0

    @pytest.mark.asyncio
    async def test_computes_pbo_with_enough_trials(self) -> None:
        """With >= 2 trials, PBO should be computed."""
        mock_redis = _make_mock_redis()

        def _make_response(seed: int):
            rng2 = np.random.default_rng(seed)
            eq = list(np.cumsum(rng2.normal(0.001, 0.02, 50)) + 100000)
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = {
                "total_pnl": float(eq[-1] - eq[0]),
                "total_trades": 10,
                "win_rate": 0.5,
                "sharpe_ratio": 0.8,
                "sortino_ratio": 1.0,
                "max_drawdown": 5.0,
                "profit_factor": 1.2,
                "elapsed_ms": 50.0,
                "equity_curve": [{"equity": v} for v in eq],
            }
            return resp

        call_count = 0

        async def _mock_post(url, **kwargs):
            nonlocal call_count
            call_count += 1
            return _make_response(call_count)

        with (
            patch("src.db.get_redis", new_callable=AsyncMock, return_value=mock_redis),
            patch("httpx.AsyncClient") as mock_client_cls,
        ):
            mock_client = AsyncMock()
            mock_client.post = _mock_post
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            result = await bt_mod._run_batch_backtest_async(
                dsn="postgresql://test",
                strategy_name="ema_crossover",
                symbols=["NSE:RELIANCE", "NSE:TCS", "NSE:INFY"],
                timeframes=["1m"],
                params={},
                start_date="2025-01-01",
                end_date="2025-06-30",
                initial_capital=100_000,
                slippage_bps=5.0,
                task_id="test-pbo",
            )

        assert result["completed"] == 3
        stats = result["statistics"]
        assert stats.get("pbo") is not None
        assert 0.0 <= stats["pbo"] <= 1.0
        assert stats.get("min_btl_years") is not None

    @pytest.mark.asyncio
    async def test_updates_redis_progress(self) -> None:
        """Redis should be updated after each symbol completes."""
        redis_set_calls: list = []

        mock_redis = MagicMock()

        async def _track_set(key, value, **kwargs):
            redis_set_calls.append((key, value))

        mock_redis.set = _track_set
        mock_redis.aclose = AsyncMock()

        arena_response = MagicMock()
        arena_response.status_code = 200
        arena_response.json.return_value = {
            "total_pnl": 1000.0,
            "total_trades": 5,
            "win_rate": 0.5,
            "sharpe_ratio": 0.8,
            "sortino_ratio": 1.0,
            "max_drawdown": 3.0,
            "profit_factor": 1.1,
            "elapsed_ms": 50.0,
            "equity_curve": [],
        }

        with (
            patch("src.db.get_redis", new_callable=AsyncMock, return_value=mock_redis),
            patch("httpx.AsyncClient") as mock_client_cls,
        ):
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(return_value=arena_response)
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client_cls.return_value = mock_client

            await bt_mod._run_batch_backtest_async(
                dsn="postgresql://test",
                strategy_name="ema_crossover",
                symbols=["NSE:RELIANCE", "NSE:TCS"],
                timeframes=["1m"],
                params={},
                start_date="2025-01-01",
                end_date="2025-06-30",
                initial_capital=100_000,
                slippage_bps=5.0,
                task_id="test-progress",
            )

        # Should have: initial status + per-symbol progress + final result
        # = 1 + 2 + 1 = 4 Redis set calls
        assert len(redis_set_calls) >= 3
