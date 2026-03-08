"""Tests for AutoPilotTask — daily strategy rotation."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest


class TestAutoPilotTask:
    @pytest.mark.asyncio
    async def test_computes_allocations_from_backtest_results(self) -> None:
        """AutoPilot reads backtest results + live perf, produces allocations."""
        from src.tasks.autopilot_tasks import _compute_autopilot_allocations

        backtest_results = {
            ("ema_crossover", "NSE:RELIANCE"): {
                "sharpe_ratio": 1.5,
                "total_pnl": 5000,
                "win_rate": 0.55,
                "total_trades": 40,
            },
            ("macd_momentum", "NSE:TCS"): {
                "sharpe_ratio": 0.8,
                "total_pnl": 2000,
                "win_rate": 0.50,
                "total_trades": 30,
            },
        }
        live_perf = {
            ("ema_crossover", "NSE:RELIANCE"): {
                "sharpe": 1.8,
                "pnl": 8000,
                "win_rate": 0.60,
                "consecutive_losses": 0,
            },
        }
        decisions = _compute_autopilot_allocations(
            backtest_results=backtest_results,
            live_perf=live_perf,
            risk_budget=500_000,
        )
        assert len(decisions) == 2
        active = [d for d in decisions if d.active]
        assert len(active) >= 1

    @pytest.mark.asyncio
    async def test_stores_snapshot_to_redis(self) -> None:
        """AutoPilot stores allocation snapshot in Redis."""
        from src.tasks.autopilot_tasks import AllocationDecision, _store_autopilot_snapshot

        mock_redis = AsyncMock()
        decisions = [
            AllocationDecision(
                strategy_type="ema_crossover",
                symbol="NSE:RELIANCE",
                allocation=100_000,
                blended_sharpe=1.5,
                active=True,
                reason="promoted",
            ),
        ]
        await _store_autopilot_snapshot(mock_redis, decisions, date_str="2026-03-08")
        mock_redis.set.assert_called_once()

    @pytest.mark.asyncio
    async def test_applies_allocation_to_db(self) -> None:
        """AutoPilot updates strategy is_active and risk_budget in DB."""
        from src.tasks.autopilot_tasks import AllocationDecision, _apply_allocations

        mock_conn = AsyncMock()
        mock_pool = MagicMock()
        # asyncpg pool.acquire() returns async context manager
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_ctx.__aexit__ = AsyncMock(return_value=False)
        mock_pool.acquire = MagicMock(return_value=mock_ctx)

        decisions = [
            AllocationDecision(
                strategy_type="ema_crossover",
                symbol="NSE:RELIANCE",
                allocation=100_000,
                blended_sharpe=1.5,
                active=True,
                reason="promoted",
            ),
        ]
        await _apply_allocations(mock_pool, decisions)
        mock_conn.execute.assert_called()

    def test_zero_survivors_keeps_current(self) -> None:
        """If no strategy passes filters, return empty active list."""
        from src.tasks.autopilot_tasks import _compute_autopilot_allocations

        backtest_results = {
            ("ema_crossover", "NSE:RELIANCE"): {
                "sharpe_ratio": 0.1,
                "total_pnl": -5000,
                "win_rate": 0.30,
                "total_trades": 10,
            },
        }
        decisions = _compute_autopilot_allocations(
            backtest_results=backtest_results,
            live_perf={},
            risk_budget=500_000,
        )
        active = [d for d in decisions if d.active]
        assert len(active) == 0

    @pytest.mark.asyncio
    async def test_publishes_config_update_for_changed_strategies(self) -> None:
        """Changed allocations trigger Redis config:strategy_updated publish."""
        from src.tasks.autopilot_tasks import AllocationDecision, _publish_allocation_changes

        mock_redis = AsyncMock()
        decisions = [
            AllocationDecision(
                strategy_type="ema_crossover",
                symbol="NSE:RELIANCE",
                allocation=100_000,
                blended_sharpe=1.5,
                active=True,
                reason="promoted",
            ),
        ]
        current_state = {}  # Nothing was active before
        await _publish_allocation_changes(mock_redis, decisions, current_state)
        mock_redis.publish.assert_called()
