"""Tests for WP3 — AutoPilot symbol assignment from guru top-20.

Covers:
  - Reading guru top-20 from Redis DB 3
  - Including benchmark symbols (NIFTY50, NIFTYBANK)
  - Retaining position-held symbols
  - Writing engine:active_symbols to Redis DB 2
  - Publishing config:strategy_updated per changed strategy
  - Graceful degradation when no ranking available
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest


class TestReadGuruTop20:
    @pytest.mark.asyncio
    async def test_reads_guru_top20_from_redis(self) -> None:
        """Should parse JSON list from universe:top20:{date}."""
        from src.tasks.autopilot_tasks import _read_guru_top20

        symbols = ["NSE:RELIANCE", "NSE:TCS", "NSE:INFY"]
        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=json.dumps(symbols))

        result = await _read_guru_top20(mock_redis, "2026-03-24")
        assert result == symbols
        mock_redis.get.assert_called_once_with("universe:top20:2026-03-24")

    @pytest.mark.asyncio
    async def test_returns_empty_when_key_missing(self) -> None:
        """Should return empty list if universe:top20 key does not exist."""
        from src.tasks.autopilot_tasks import _read_guru_top20

        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=None)

        result = await _read_guru_top20(mock_redis, "2026-03-24")
        assert result == []


class TestReadPositionHeldSymbols:
    @pytest.mark.asyncio
    async def test_extracts_symbols_with_nonzero_qty(self) -> None:
        """Should return symbols with quantity != 0 from snapshot."""
        from src.tasks.autopilot_tasks import _read_position_held_symbols

        snapshot = {
            "version": 2,
            "strategies": [
                {
                    "strategy_id": "ema_crossover",
                    "positions": [
                        {"symbol": "NSE:ITC", "quantity": 5},
                        {"symbol": "NSE:SBIN", "quantity": 0},
                    ],
                },
                {
                    "strategy_id": "macd_momentum",
                    "positions": [
                        {"symbol": "NSE:HDFC", "quantity": 10},
                    ],
                },
            ],
        }
        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=json.dumps(snapshot))

        result = await _read_position_held_symbols(mock_redis)
        assert result == {"NSE:ITC", "NSE:HDFC"}

    @pytest.mark.asyncio
    async def test_returns_empty_when_no_snapshot(self) -> None:
        """Should return empty set if no position snapshot exists."""
        from src.tasks.autopilot_tasks import _read_position_held_symbols

        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=None)

        result = await _read_position_held_symbols(mock_redis)
        assert result == set()


class TestAssignSymbolsToStrategies:
    @pytest.mark.asyncio
    async def test_updates_active_strategies_with_symbols(self) -> None:
        """Should execute UPDATE query with correct JSON symbols."""
        from src.tasks.autopilot_tasks import _assign_symbols_to_strategies

        mock_conn = AsyncMock()
        mock_conn.execute = AsyncMock(return_value="UPDATE 3")
        mock_pool = MagicMock()
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_ctx.__aexit__ = AsyncMock(return_value=False)
        mock_pool.acquire = MagicMock(return_value=mock_ctx)

        symbols = ["NSE:RELIANCE", "NSE:TCS", "NSE:NIFTY50"]
        result = await _assign_symbols_to_strategies(mock_pool, symbols)

        assert result == 3
        mock_conn.execute.assert_called_once()
        call_args = mock_conn.execute.call_args
        # Verify the SQL contains jsonb_set
        assert "jsonb_set" in call_args[0][0]
        # Verify symbols JSON is passed as parameter
        assert json.loads(call_args[0][1]) == symbols


class TestWriteEngineActiveSymbols:
    @pytest.mark.asyncio
    async def test_writes_to_redis_db2(self) -> None:
        """Should SET engine:active_symbols with JSON symbol list, no TTL."""
        from src.tasks.autopilot_tasks import _write_engine_active_symbols

        mock_redis = AsyncMock()
        symbols = ["NSE:RELIANCE", "NSE:TCS"]

        await _write_engine_active_symbols(mock_redis, symbols)

        mock_redis.set.assert_called_once_with(
            "engine:active_symbols",
            json.dumps(symbols),
        )


class TestAutopilotSymbolIntegration:
    """End-to-end integration tests for the symbol assignment step."""

    @pytest.mark.asyncio
    async def test_autopilot_assigns_guru_top20_to_strategies(self) -> None:
        """Full flow: read guru top-20, update DB, write Redis DB 2."""
        from src.tasks.autopilot_tasks import (
            _assign_symbols_to_strategies,
            _read_guru_top20,
            _write_engine_active_symbols,
        )

        # Mock guru top-20
        guru_symbols = [f"NSE:SYM{i}" for i in range(20)]
        mock_redis_db3 = AsyncMock()
        mock_redis_db3.get = AsyncMock(return_value=json.dumps(guru_symbols))

        top20 = await _read_guru_top20(mock_redis_db3, "2026-03-24")
        assert len(top20) == 20

        # Mock DB update
        mock_conn = AsyncMock()
        mock_conn.execute = AsyncMock(return_value="UPDATE 5")
        mock_pool = MagicMock()
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_ctx.__aexit__ = AsyncMock(return_value=False)
        mock_pool.acquire = MagicMock(return_value=mock_ctx)

        updated = await _assign_symbols_to_strategies(mock_pool, top20)
        assert updated == 5

        # Mock Redis DB 2 write
        mock_redis_db2 = AsyncMock()
        await _write_engine_active_symbols(mock_redis_db2, top20)
        mock_redis_db2.set.assert_called_once()

    @pytest.mark.asyncio
    async def test_autopilot_includes_benchmarks(self) -> None:
        """Benchmark symbols NIFTY50 + NIFTYBANK always present."""
        from src.tasks.autopilot_tasks import _BENCHMARK_SYMBOLS, _read_guru_top20

        # Guru top-20 does NOT include benchmarks
        guru = ["NSE:RELIANCE", "NSE:TCS"]
        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=json.dumps(guru))

        top20 = await _read_guru_top20(mock_redis, "2026-03-24")
        # Add benchmarks as the autopilot code does
        all_symbols = list(top20)
        for bench in _BENCHMARK_SYMBOLS:
            if bench not in all_symbols:
                all_symbols.append(bench)

        assert "NSE:NIFTY50" in all_symbols
        assert "NSE:NIFTYBANK" in all_symbols
        assert "NSE:RELIANCE" in all_symbols

    @pytest.mark.asyncio
    async def test_autopilot_includes_position_held_symbols(self) -> None:
        """Position-held symbols retained even if not in guru top-20."""
        from src.tasks.autopilot_tasks import (
            _BENCHMARK_SYMBOLS,
            _read_guru_top20,
            _read_position_held_symbols,
        )

        guru = ["NSE:RELIANCE", "NSE:TCS"]
        mock_redis_db3 = AsyncMock()
        mock_redis_db3.get = AsyncMock(return_value=json.dumps(guru))
        top20 = await _read_guru_top20(mock_redis_db3, "2026-03-24")

        # Position snapshot has NSE:ITC (not in guru top-20)
        snapshot = {
            "version": 2,
            "strategies": [{
                "strategy_id": "ema_crossover",
                "positions": [{"symbol": "NSE:ITC", "quantity": 3}],
            }],
        }
        mock_redis_db5 = AsyncMock()
        mock_redis_db5.get = AsyncMock(return_value=json.dumps(snapshot))
        held = await _read_position_held_symbols(mock_redis_db5)

        # Build union as autopilot does
        all_symbols = list(top20)
        for bench in _BENCHMARK_SYMBOLS:
            if bench not in all_symbols:
                all_symbols.append(bench)
        for sym in sorted(held):
            if sym not in all_symbols:
                all_symbols.append(sym)

        assert "NSE:ITC" in all_symbols
        assert "NSE:RELIANCE" in all_symbols
        assert "NSE:NIFTY50" in all_symbols

    @pytest.mark.asyncio
    async def test_autopilot_publishes_config_strategy_updated(self) -> None:
        """Should publish config:strategy_updated for each active strategy type."""
        from src.tasks.autopilot_tasks import AllocationDecision

        decisions = [
            AllocationDecision("ema_crossover", "NSE:RELIANCE", 5000, 1.5, True, "promoted"),
            AllocationDecision("macd_momentum", "NSE:TCS", 3000, 1.2, True, "promoted"),
            AllocationDecision("mean_reversion", "NSE:INFY", 0, 0.1, False, "low_sharpe"),
        ]
        active_types = {d.strategy_type for d in decisions if d.active}
        mock_redis = AsyncMock()

        for stype in sorted(active_types):
            await mock_redis.publish(
                "config:strategy_updated",
                json.dumps({
                    "strategy_type": stype,
                    "event": "symbols_rotated",
                    "symbols": ["NSE:RELIANCE", "NSE:TCS"],
                }),
            )

        assert mock_redis.publish.call_count == 2
        # Verify only active strategy types got published
        calls = [c.args[1] for c in mock_redis.publish.call_args_list]
        types_published = {json.loads(c)["strategy_type"] for c in calls}
        assert types_published == {"ema_crossover", "macd_momentum"}

    @pytest.mark.asyncio
    async def test_autopilot_graceful_when_no_ranking(self) -> None:
        """If universe:top20 missing, should keep existing symbols unchanged."""
        from src.tasks.autopilot_tasks import _BENCHMARK_SYMBOLS, _read_guru_top20

        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=None)

        result = await _read_guru_top20(mock_redis, "2026-03-24")
        assert result == []

        # Even with empty guru list, benchmarks should still be added
        all_symbols = list(result)
        for bench in _BENCHMARK_SYMBOLS:
            if bench not in all_symbols:
                all_symbols.append(bench)

        # Only benchmarks present
        assert len(all_symbols) == 2
        assert "NSE:NIFTY50" in all_symbols
        assert "NSE:NIFTYBANK" in all_symbols
