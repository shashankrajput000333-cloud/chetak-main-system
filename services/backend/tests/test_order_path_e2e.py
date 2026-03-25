"""End-to-end order path verification: submit -> guards -> fill -> dedup -> overfill.

Tests the complete in-process OMS path without HTTP, DB, or Redis.
Exercises: kill switch, algo validation, daily loss guard, fill recording,
fill dedup, and overfill rejection.
"""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest
from src.oms.gateway import LocalOMSGateway
from src.oms.lifecycle.fill_tracker import FillTracker

D = Decimal


def _buy_request(
    symbol: str = "NSE:RELIANCE-EQ",
    qty: int = 10,
    price: Decimal = D("2500.00"),
    strategy_id: str = "momentum_1",
    algo_id: str = "LEGACY_MANUAL",
    idempotency_key: str = "",
) -> OrderRequest:
    return OrderRequest(
        strategy_id=strategy_id,
        symbol=symbol,
        side=OrderSide.BUY,
        quantity=qty,
        price=price,
        order_type=OrderType.MARKET,
        algo_id=algo_id,
        idempotency_key=idempotency_key,
    )


class TestOrderPathE2E:
    """Verify the complete guard chain fires and order lifecycle works end-to-end."""

    @pytest.fixture()
    def gateway(self) -> LocalOMSGateway:
        gw = LocalOMSGateway()
        # Wire a real FillTracker (no DB/Redis/Kafka -- works in-memory)
        ft = FillTracker()
        gw._fill_tracker = ft
        return gw

    @pytest.mark.asyncio
    async def test_valid_order_accepted_and_tracked(self, gateway: LocalOMSGateway) -> None:
        """A valid order passes all 11 guards and gets accepted with an ID."""
        request = _buy_request()
        ack = await gateway.submit_order(request)

        assert ack.status == "accepted"
        assert ack.order_id != ""
        # Order is tracked in the internal cache
        assert ack.order_id in gateway._orders
        managed = gateway._orders[ack.order_id]
        assert managed.request.symbol == "NSE:RELIANCE-EQ"
        assert managed.request.quantity == 10

    @pytest.mark.asyncio
    async def test_kill_switch_blocks_before_any_other_guard(self, gateway: LocalOMSGateway) -> None:
        """Kill switch is the FIRST guard -- blocks even valid orders."""
        gateway._kill_switch.trigger(triggered_by="test", reason="test halt")

        request = _buy_request()
        ack = await gateway.submit_order(request)

        assert ack.status == "rejected"
        assert "kill" in ack.reason.lower() or "halt" in ack.reason.lower()

    @pytest.mark.asyncio
    async def test_kill_switch_reset_allows_orders(self, gateway: LocalOMSGateway) -> None:
        """After reset, kill switch no longer blocks orders."""
        gateway._kill_switch.trigger(triggered_by="test", reason="halt")
        gateway._kill_switch.reset(reset_by="test", reason="resume")

        request = _buy_request()
        ack = await gateway.submit_order(request)
        assert ack.status == "accepted"

    @pytest.mark.asyncio
    async def test_algo_id_validation_with_wired_validator(self, gateway: LocalOMSGateway) -> None:
        """When AlgoRegistryValidator is wired, unknown algo_ids are rejected."""
        mock_validator = AsyncMock()
        mock_validator.validate = AsyncMock(
            return_value=(False, "algo_id not approved: UNKNOWN"),
        )
        gateway._algo_validator = mock_validator

        request = _buy_request(algo_id="UNKNOWN")
        ack = await gateway.submit_order(request)

        assert ack.status == "rejected"
        assert "algo" in ack.reason.lower()

    @pytest.mark.asyncio
    async def test_daily_loss_guard_blocks_after_breach(self, gateway: LocalOMSGateway) -> None:
        """Daily loss guard blocks when engine reports loss exceeding limit."""
        # Mock RedisManager: redis_manager.get(2) returns a Redis client
        # whose .get("engine:daily_pnl") returns a large negative number.
        mock_redis_client = AsyncMock()
        mock_redis_client.get = AsyncMock(return_value="-60000")  # -60K loss

        mock_manager = AsyncMock()
        mock_manager.get = AsyncMock(return_value=mock_redis_client)
        gateway.set_redis_manager(mock_manager)

        request = _buy_request(
            symbol="NSE:SBIN-EQ",
            strategy_id="daily_loss_test",
        )
        ack = await gateway.submit_order(request)

        assert ack.status == "rejected"
        assert "loss" in ack.reason.lower() or "daily" in ack.reason.lower()

    @pytest.mark.asyncio
    async def test_fill_records_correctly(self, gateway: LocalOMSGateway) -> None:
        """Fill recording creates FillRecord with correct qty and price."""
        request = _buy_request(
            qty=10,
            symbol="NSE:TCS-EQ",
            strategy_id="fill_test",
        )
        ack = await gateway.submit_order(request)
        assert ack.status == "accepted"

        managed = gateway._orders[ack.order_id]
        record = await gateway._fill_tracker.record_fill(
            order_id=ack.order_id,
            fill_qty=10,
            fill_price=D("2500.50"),
            broker_fill_id="FILL_001",
            managed_order=managed,
        )

        assert record.fill_qty == 10
        assert record.fill_price == D("2500.50")
        # Fill is stored in tracker
        fills = gateway._fill_tracker.get_fills(ack.order_id)
        assert len(fills) == 1

    @pytest.mark.asyncio
    async def test_duplicate_fill_rejected(self, gateway: LocalOMSGateway) -> None:
        """Same broker_fill_id cannot record twice (dedup guard)."""
        request = _buy_request(
            qty=10,
            symbol="NSE:HDFC-EQ",
            strategy_id="dedup_test",
        )
        ack = await gateway.submit_order(request)
        managed = gateway._orders[ack.order_id]

        # First fill succeeds
        r1 = await gateway._fill_tracker.record_fill(
            ack.order_id, 5, D("2500.00"), "FILL_A", managed_order=managed,
        )
        assert r1.fill_qty == 5

        # Duplicate fill (same broker_fill_id) returns zero-qty sentinel
        dup = await gateway._fill_tracker.record_fill(
            ack.order_id, 5, D("2501.00"), "FILL_A", managed_order=managed,
        )
        assert dup.fill_qty == 0

    @pytest.mark.asyncio
    async def test_overfill_rejected(self, gateway: LocalOMSGateway) -> None:
        """Fill exceeding ordered quantity is rejected with zero-qty sentinel."""
        request = _buy_request(
            qty=10,
            symbol="NSE:INFY-EQ",
            strategy_id="overfill_test",
        )
        ack = await gateway.submit_order(request)
        managed = gateway._orders[ack.order_id]

        # Fill 8 of 10
        r1 = await gateway._fill_tracker.record_fill(
            ack.order_id, 8, D("2500.00"), "FILL_1", managed_order=managed,
        )
        assert r1.fill_qty == 8

        # Try to fill 5 more (8 + 5 = 13 > 10) -- overfill rejected
        overfill = await gateway._fill_tracker.record_fill(
            ack.order_id, 5, D("2501.00"), "FILL_2", managed_order=managed,
        )
        assert overfill.fill_qty == 0  # Rejected: 8 + 5 > 10

        # Total fills remain at 8
        fills = gateway._fill_tracker.get_fills(ack.order_id)
        total = sum(f.fill_qty for f in fills)
        assert total == 8
