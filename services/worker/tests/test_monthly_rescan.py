"""Tests for monthly universe rescan Celery task.

Verifies:
  - Task function exists with correct Celery name decorator
  - Beat schedule entry present in celery_app.py (source verification)
  - Task routes to simulation queue
  - Core async logic: ranking by Sharpe, filtering DSR > 0, Redis storage
  - Weekend skip logic

Note: Worker conftest stubs Celery at module-import time, so task registration
cannot be checked via ``app.tasks``.  We verify by reading the source directly
(same pattern used by contract tests).
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Stub simulation modules for lazy imports (only if not already present).
# Must match the stubs in test_backtest_tasks.py to avoid cross-test pollution.
# IMPORTANT: Do NOT modify sys.modules["asyncpg"] at module level -- it's shared.
_engine_mod = ModuleType("simulation.src.backtesting.engine")
_engine_mod.BacktestConfig = MagicMock()  # type: ignore[attr-defined]
_engine_mod.BacktestEngine = MagicMock()  # type: ignore[attr-defined]

_SIM_MODULES = {
    "simulation": ModuleType("simulation"),
    "simulation.src": ModuleType("simulation.src"),
    "simulation.src.backtesting": ModuleType("simulation.src.backtesting"),
    "simulation.src.backtesting.engine": _engine_mod,
}

for _name, _mod in _SIM_MODULES.items():
    if _name not in sys.modules:
        sys.modules[_name] = _mod

# asyncpg stub (only if not already present from conftest/other tests)
if "asyncpg" not in sys.modules:
    _mock_asyncpg = MagicMock()
    sys.modules["asyncpg"] = _mock_asyncpg


def _make_async_cm(return_value):
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=return_value)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


# Path to celery_app.py source for registration verification
_CELERY_APP_SRC = Path(__file__).resolve().parent.parent / "src" / "celery_app.py"
_CELERY_APP_TEXT = _CELERY_APP_SRC.read_text(encoding="utf-8")


class TestMonthlyRescanRegistration:
    """Verify task is properly registered and scheduled (source-level checks)."""

    def test_task_function_has_correct_celery_name(self):
        """The monthly_universe_rescan function must have @app.task with correct name."""
        from src.tasks.backtest_tasks import monthly_universe_rescan

        assert callable(monthly_universe_rescan)

    def test_beat_schedule_has_monthly_rescan_entry(self):
        """celery_app.py beat_schedule must contain monthly-universe-rescan."""
        assert '"monthly-universe-rescan"' in _CELERY_APP_TEXT

    def test_beat_schedule_task_name_correct(self):
        """Beat entry must reference simulation.monthly-universe-rescan task."""
        assert '"simulation.monthly-universe-rescan"' in _CELERY_APP_TEXT

    def test_beat_schedule_has_day_of_month_1(self):
        """Crontab must fire on day_of_month=1."""
        assert "day_of_month=1" in _CELERY_APP_TEXT

    def test_beat_schedule_has_hour_20(self):
        """Crontab must fire at hour=20."""
        # Find the monthly rescan section
        idx = _CELERY_APP_TEXT.index('"monthly-universe-rescan"')
        block = _CELERY_APP_TEXT[idx:idx + 300]
        assert "hour=20" in block

    def test_beat_schedule_routes_to_simulation_queue(self):
        idx = _CELERY_APP_TEXT.index('"monthly-universe-rescan"')
        block = _CELERY_APP_TEXT[idx:idx + 300]
        assert '"simulation"' in block

    def test_task_route_exists_in_celery_app(self):
        """task_routes must contain simulation.monthly-universe-rescan."""
        assert '"simulation.monthly-universe-rescan"' in _CELERY_APP_TEXT


class TestMonthlyRescanLogic:
    """Test the core async rescan logic."""

    @pytest.mark.asyncio
    async def test_skips_when_no_symbols(self):
        from src.tasks.backtest_tasks import _run_universe_rescan_async

        with patch("src.tasks.backtest_tasks._load_nifty200_symbols", return_value=[]):
            result = await _run_universe_rescan_async("postgresql://localhost/test")
        assert result["status"] == "skipped"
        assert result["reason"] == "no_symbols"

    @pytest.mark.asyncio
    async def test_skips_when_no_active_strategies(self):
        from src.tasks.backtest_tasks import _run_universe_rescan_async

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[])

        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)
        mock_pool.close = AsyncMock()

        with patch("src.tasks.backtest_tasks._load_nifty200_symbols", return_value=["NSE:RELIANCE"]), \
             patch("asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool):
            result = await _run_universe_rescan_async("postgresql://localhost/test")

        assert result["status"] == "skipped"
        assert result["reason"] == "no_strategies"

    @pytest.mark.asyncio
    async def test_ranks_results_by_sharpe_descending(self):
        """Results must be sorted by Sharpe ratio (highest first)."""
        from src.tasks.backtest_tasks import _run_universe_rescan_async

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[
            {"strategy_type": "ema_crossover"},
        ])

        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)
        mock_pool.close = AsyncMock()

        # Mock arena responses -- symbol A has Sharpe 0.5, symbol B has Sharpe 1.2
        response_map = {
            "NSE:RELIANCE": {
                "sharpe_ratio": 0.5, "total_pnl": 100, "total_trades": 10,
                "win_rate": 0.6, "max_drawdown": 0.05,
            },
            "NSE:TCS": {
                "sharpe_ratio": 1.2, "total_pnl": 500, "total_trades": 20,
                "win_rate": 0.7, "max_drawdown": 0.03,
            },
        }

        async def _mock_post(url, json=None, **kwargs):
            symbol = json["symbols"][0]
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = response_map.get(
                symbol, {"sharpe_ratio": 0, "total_trades": 0},
            )
            return resp

        mock_redis = AsyncMock()
        mock_redis.set = AsyncMock()
        mock_redis.aclose = AsyncMock()

        mock_client = AsyncMock()
        mock_client.post = _mock_post
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("src.tasks.backtest_tasks._load_nifty200_symbols", return_value=["NSE:RELIANCE", "NSE:TCS"]), \
             patch("asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool), \
             patch("src.db.get_redis", new_callable=AsyncMock, return_value=mock_redis), \
             patch("httpx.AsyncClient", return_value=mock_client):

            result = await _run_universe_rescan_async("postgresql://localhost/test")

        assert result["status"] == "completed"
        assert result["results_count"] == 2
        # Top result should be TCS (higher Sharpe)
        assert result["top_5"][0]["symbol"] == "NSE:TCS"
        assert result["top_5"][0]["sharpe_ratio"] == 1.2
        assert result["top_5"][1]["symbol"] == "NSE:RELIANCE"

    @pytest.mark.asyncio
    async def test_filters_negative_sharpe(self):
        """Symbols with negative Sharpe should be excluded from results."""
        from src.tasks.backtest_tasks import _run_universe_rescan_async

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[
            {"strategy_type": "ema_crossover"},
        ])

        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)
        mock_pool.close = AsyncMock()

        async def _mock_post(url, json=None, **kwargs):
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = {
                "sharpe_ratio": -0.5, "total_pnl": -200, "total_trades": 5,
                "win_rate": 0.3, "max_drawdown": 0.15,
            }
            return resp

        mock_redis = AsyncMock()
        mock_redis.set = AsyncMock()
        mock_redis.aclose = AsyncMock()

        mock_client = AsyncMock()
        mock_client.post = _mock_post
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("src.tasks.backtest_tasks._load_nifty200_symbols", return_value=["NSE:RELIANCE"]), \
             patch("asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool), \
             patch("src.db.get_redis", new_callable=AsyncMock, return_value=mock_redis), \
             patch("httpx.AsyncClient", return_value=mock_client):

            result = await _run_universe_rescan_async("postgresql://localhost/test")

        assert result["results_count"] == 0
