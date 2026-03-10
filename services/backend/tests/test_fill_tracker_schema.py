"""Tests for FillTracker DB persistence — schema correctness.

Verifies that _persist_fill() generates SQL matching the actual DB schema
(orders table columns, fills table columns, no uuid casts on varchar).
"""
from __future__ import annotations

import asyncio
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.oms.lifecycle.fill_tracker import FillTracker
from src.oms.models import FillRecord, ManagedOrder, OrderStatus


def _make_async_cm(conn):
    """Create an async context manager that yields conn."""
    cm = AsyncMock()
    cm.__aenter__ = AsyncMock(return_value=conn)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


class TestFillTrackerSchema:
    def _make_tracker_with_pool(self):
        """Create a FillTracker configured with a mock DB pool."""
        tracker = FillTracker()
        conn = AsyncMock()
        conn.transaction = lambda: _make_async_cm(conn)
        pool = MagicMock()
        pool.acquire = lambda: _make_async_cm(conn)
        tracker.configure(db_pool=pool)
        return tracker, conn

    @pytest.mark.asyncio
    async def test_persist_fill_no_uuid_cast(self):
        """SQL must NOT use ::uuid casts — order_id is VARCHAR."""
        tracker, conn = self._make_tracker_with_pool()

        record = FillRecord(
            order_id="paper-1",
            fill_price=Decimal("2500.50"),
            fill_qty=5,
            timestamp=1710000000000,
            broker_fill_id="bfid-1",
            fees=Decimal("0"),
        )
        event_data = {
            "strategy_id": "ema_01",
            "symbol": "NSE:RELIANCE",
            "side": "buy",
        }

        await tracker._persist_fill(
            record, avg_price=Decimal("2500.50"),
            total_qty=5, slippage_bps=Decimal("5.0"),
            event_data=event_data,
        )

        for call in conn.execute.call_args_list:
            sql = call[0][0]
            assert "::uuid" not in sql, f"Found ::uuid cast in: {sql}"

        # Also check SELECT FOR UPDATE
        for call in conn.fetchrow.call_args_list:
            sql = call[0][0]
            assert "::uuid" not in sql, f"Found ::uuid cast in: {sql}"

    @pytest.mark.asyncio
    async def test_persist_fill_uses_correct_column_names(self):
        """Verify filled_quantity (not filled_qty), and no slippage_bps column."""
        tracker, conn = self._make_tracker_with_pool()

        record = FillRecord(
            order_id="paper-1",
            fill_price=Decimal("2500.50"),
            fill_qty=5,
            timestamp=1710000000000,
        )

        await tracker._persist_fill(
            record, avg_price=Decimal("2500.50"),
            total_qty=5, slippage_bps=Decimal("5.0"),
        )

        # Find the UPDATE statement
        update_calls = [
            c for c in conn.execute.call_args_list
            if "UPDATE orders" in c[0][0]
        ]
        assert len(update_calls) == 1
        update_sql = update_calls[0][0][0]

        # Must use filled_quantity, not filled_qty
        assert "filled_quantity" in update_sql
        assert "filled_qty" not in update_sql

        # Must NOT reference slippage_bps column (doesn't exist on orders table)
        assert "slippage_bps" not in update_sql

    @pytest.mark.asyncio
    async def test_persist_fill_uses_order_id_not_id(self):
        """WHERE clause must use order_id = $N, not id = $N::uuid."""
        tracker, conn = self._make_tracker_with_pool()

        record = FillRecord(
            order_id="test-order-123",
            fill_price=Decimal("100.00"),
            fill_qty=1,
            timestamp=1710000000000,
        )

        await tracker._persist_fill(
            record, avg_price=Decimal("100.00"),
            total_qty=1, slippage_bps=Decimal("0"),
        )

        # SELECT FOR UPDATE should use order_id
        select_sql = conn.fetchrow.call_args[0][0]
        assert "WHERE order_id = $1" in select_sql

        # UPDATE should use WHERE order_id
        update_calls = [
            c for c in conn.execute.call_args_list
            if "UPDATE orders" in c[0][0]
        ]
        update_sql = update_calls[0][0][0]
        assert "WHERE order_id" in update_sql

    @pytest.mark.asyncio
    async def test_fills_insert_has_correct_columns(self):
        """fills INSERT must include fill_id, strategy_id, symbol, side, timestamp, fill_source."""
        tracker, conn = self._make_tracker_with_pool()

        record = FillRecord(
            order_id="test-order-456",
            fill_price=Decimal("500.00"),
            fill_qty=10,
            timestamp=1710000000000,
            broker_fill_id="broker-fill-1",
        )
        event_data = {
            "strategy_id": "rsi_01",
            "symbol": "NSE:TCS",
            "side": "sell",
        }

        await tracker._persist_fill(
            record, avg_price=Decimal("500.00"),
            total_qty=10, slippage_bps=Decimal("2.5"),
            event_data=event_data,
        )

        # Find the INSERT INTO fills statement (exclude fills_outbox)
        fill_inserts = [
            c for c in conn.execute.call_args_list
            if "INSERT INTO fills" in c[0][0] and "outbox" not in c[0][0]
        ]
        assert len(fill_inserts) == 1
        fill_sql = fill_inserts[0][0][0]

        # Required columns from actual schema
        for col in ("fill_id", "strategy_id", "symbol", "side", "timestamp", "fill_source"):
            assert col in fill_sql, f"Missing column {col} in fills INSERT"

        # Should NOT have these non-existent columns
        assert "broker_fill_id" not in fill_sql
        assert "executed_at" not in fill_sql

    @pytest.mark.asyncio
    async def test_persist_fill_skipped_when_no_db_pool(self):
        """_persist_fill returns immediately when db_pool is None."""
        tracker = FillTracker()
        # No configure() call — db_pool remains None

        record = FillRecord(
            order_id="test",
            fill_price=Decimal("100"),
            fill_qty=1,
            timestamp=1710000000000,
        )

        # Should not raise
        await tracker._persist_fill(
            record, avg_price=Decimal("100"),
            total_qty=1, slippage_bps=Decimal("0"),
        )

    @pytest.mark.asyncio
    async def test_db_pool_wired_enables_persistence(self):
        """When db_pool is provided, _persist_fill writes to DB."""
        tracker, conn = self._make_tracker_with_pool()

        record = FillRecord(
            order_id="test-wired",
            fill_price=Decimal("100"),
            fill_qty=1,
            timestamp=1710000000000,
        )

        await tracker._persist_fill(
            record, avg_price=Decimal("100"),
            total_qty=1, slippage_bps=Decimal("0"),
        )

        # Should have made DB calls (SELECT + INSERT fills + UPDATE orders + 3 outbox)
        assert conn.execute.call_count > 0
        assert conn.fetchrow.call_count > 0
