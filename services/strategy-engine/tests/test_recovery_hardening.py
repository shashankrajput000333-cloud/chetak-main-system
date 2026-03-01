"""Hardening tests for position recovery edge cases.

Covers:
  - Stale snapshot (from a previous trading day) is skipped
  - Missing daily_realized_pnl in v2 snapshot logs warning but does not crash
  - No snapshot in Redis returns cleanly with 0 positions restored
"""
from __future__ import annotations

import datetime as _dt
import time
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.positions.position_manager import PositionManager
from src.services.position_recovery import PositionRecoveryService

D = Decimal


def _make_redis_manager(raw_value: bytes | None = None):
    """Build a mock RedisManager returning raw_value from engine:positions:snapshot."""
    mock_redis = AsyncMock()
    mock_redis.get = AsyncMock(return_value=raw_value)
    mock_mgr = AsyncMock()
    mock_mgr.get = AsyncMock(return_value=mock_redis)
    return mock_mgr


def _make_pm(strategy_id: str = "strat_1") -> PositionManager:
    """Create a PositionManager for test use."""
    return PositionManager(
        strategy_id=strategy_id, max_position_size=100, risk_budget=50_000.0
    )


def _v2_snapshot(
    strategy_id: str = "strat_1",
    timestamp_ms: int | None = None,
    include_daily_rpnl: bool = True,
) -> bytes:
    """Build a v2 position snapshot as raw bytes (orjson format)."""
    import orjson

    if timestamp_ms is None:
        timestamp_ms = int(time.time() * 1000)

    strategy_data: dict = {
        "strategy_id": strategy_id,
        "positions": [
            {
                "symbol": "NSE:RELIANCE-EQ",
                "side": "buy",
                "quantity": 10,
                "avg_entry_price": "2500.00",
                "realized_pnl": "0",
                "unrealized_pnl": "150.00",
                "last_price": 2515.0,
                "entries": [
                    {
                        "fill_price": "2500.00",
                        "quantity": 10,
                        "timestamp": timestamp_ms - 60_000,
                        "order_id": "ord-001",
                    },
                ],
            },
        ],
    }
    if include_daily_rpnl:
        strategy_data["daily_realized_pnl"] = 500.0

    snapshot = {
        "version": 2,
        "timestamp": timestamp_ms,
        "strategies": [strategy_data],
    }
    return orjson.dumps(snapshot)


class TestPositionRecoveryHardening:
    """Edge-case tests for PositionRecoveryService.recover()."""

    async def test_stale_snapshot_is_skipped(self) -> None:
        """A snapshot from a previous trading day is rejected (stale check)."""
        pm = _make_pm()
        # Build a snapshot timestamped 2 days ago
        two_days_ago_ms = int((time.time() - 2 * 86_400) * 1000)
        raw = _v2_snapshot(timestamp_ms=two_days_ago_ms)

        svc = PositionRecoveryService(
            position_managers={"strat_1": pm},
            redis_manager=_make_redis_manager(raw),
        )

        await svc.recover()

        # No positions should have been restored
        assert len(pm.open_positions) == 0

    async def test_missing_daily_rpnl_does_not_crash(self) -> None:
        """A v2 snapshot WITHOUT daily_realized_pnl logs warning but restores
        positions without crashing."""
        pm = _make_pm()
        # Build a fresh snapshot without daily_realized_pnl
        raw = _v2_snapshot(include_daily_rpnl=False)

        svc = PositionRecoveryService(
            position_managers={"strat_1": pm},
            redis_manager=_make_redis_manager(raw),
        )

        await svc.recover()

        # Positions should be restored despite missing daily_realized_pnl
        assert len(pm.open_positions) == 1
        pos = pm.get_position("NSE:RELIANCE-EQ")
        assert pos is not None
        assert pos.current_qty == 10
        # daily_realized_pnl defaults to 0
        assert pm._daily_realized_pnl == D("0")

    async def test_no_snapshot_in_redis_returns_cleanly(self) -> None:
        """When Redis has no snapshot, recover() returns with 0 positions."""
        pm = _make_pm()
        svc = PositionRecoveryService(
            position_managers={"strat_1": pm},
            redis_manager=_make_redis_manager(None),
        )

        await svc.recover()

        # No crash, no positions
        assert len(pm.open_positions) == 0
        assert pm._daily_realized_pnl == D("0")
