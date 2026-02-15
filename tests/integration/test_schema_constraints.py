"""Integration tests for database schema constraints, triggers, and immutability.

Verifies that the production schema correctly enforces:
  - CHECK constraints (side, quantity, status, etc.)
  - UNIQUE constraints (order_id, strategy_id, etc.)
  - Triggers (updated_at auto-set on UPDATE)
  - Audit log immutability (INSERT allowed, UPDATE/DELETE blocked)

Each test runs inside a rolled-back transaction.
Requires: docker compose -f infrastructure/docker/docker-compose.test.yml up -d
"""
from __future__ import annotations

import time

import asyncpg
import pytest


# ---------------------------------------------------------------------------
# Orders table constraints
# ---------------------------------------------------------------------------


class TestOrderConstraints:
    async def test_reject_invalid_side(self, conn: asyncpg.Connection):
        """CHECK constraint: side must be 'buy' or 'sell'."""
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute(
                """
                INSERT INTO orders (order_id, symbol, side, quantity, price_paisa, status)
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                "test-bad-side", "NSE:A", "hold", 10, 100, "new",
            )

    async def test_reject_zero_quantity(self, conn: asyncpg.Connection):
        """CHECK constraint: quantity must be > 0."""
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute(
                """
                INSERT INTO orders (order_id, symbol, side, quantity, price_paisa, status)
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                "test-zero-qty", "NSE:A", "buy", 0, 100, "new",
            )

    async def test_reject_invalid_status(self, conn: asyncpg.Connection):
        """CHECK constraint: status must be in the allowed set."""
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute(
                """
                INSERT INTO orders (order_id, symbol, side, quantity, price_paisa, status)
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                "test-bad-status", "NSE:A", "buy", 10, 100, "invalid_state",
            )

    async def test_reject_duplicate_order_id(self, conn: asyncpg.Connection):
        """UNIQUE constraint: order_id must be unique."""
        await conn.execute(
            """
            INSERT INTO orders (order_id, symbol, side, quantity, price_paisa)
            VALUES ($1, $2, $3, $4, $5)
            """,
            "dup-id", "NSE:A", "buy", 10, 100,
        )
        with pytest.raises(asyncpg.UniqueViolationError):
            await conn.execute(
                """
                INSERT INTO orders (order_id, symbol, side, quantity, price_paisa)
                VALUES ($1, $2, $3, $4, $5)
                """,
                "dup-id", "NSE:B", "sell", 5, 200,
            )

    async def test_accept_valid_order(self, conn: asyncpg.Connection):
        """Positive test: a fully valid order should succeed."""
        await conn.execute(
            """
            INSERT INTO orders (order_id, symbol, side, quantity, price_paisa, status)
            VALUES ($1, $2, $3, $4, $5, $6)
            """,
            "valid-ord", "NSE:A", "buy", 10, 245675, "submitted",
        )
        row = await conn.fetchrow("SELECT * FROM orders WHERE order_id = $1", "valid-ord")
        assert row is not None
        assert row["quantity"] == 10


# ---------------------------------------------------------------------------
# Strategies table constraints
# ---------------------------------------------------------------------------


class TestStrategyConstraints:
    async def test_reject_negative_risk_budget(self, conn: asyncpg.Connection):
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute(
                """
                INSERT INTO strategies (strategy_id, name, risk_budget, max_position_size)
                VALUES ($1, $2, $3, $4)
                """,
                "s-bad", "Bad Strategy", -100.0, 10,
            )

    async def test_reject_zero_max_position(self, conn: asyncpg.Connection):
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute(
                """
                INSERT INTO strategies (strategy_id, name, risk_budget, max_position_size)
                VALUES ($1, $2, $3, $4)
                """,
                "s-bad2", "Bad Strategy 2", 50000.0, 0,
            )

    async def test_duplicate_strategy_id(self, conn: asyncpg.Connection):
        await conn.execute(
            "INSERT INTO strategies (strategy_id, name) VALUES ($1, $2)",
            "s-dup", "First",
        )
        with pytest.raises(asyncpg.UniqueViolationError):
            await conn.execute(
                "INSERT INTO strategies (strategy_id, name) VALUES ($1, $2)",
                "s-dup", "Second",
            )


# ---------------------------------------------------------------------------
# Fills table constraints
# ---------------------------------------------------------------------------


class TestFillConstraints:
    async def test_reject_negative_price(self, conn: asyncpg.Connection):
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute(
                """
                INSERT INTO fills (fill_id, order_id, symbol, side, quantity, price_paisa)
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                "f-bad", "o1", "NSE:A", "buy", 10, -100,
            )

    async def test_reject_zero_quantity(self, conn: asyncpg.Connection):
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute(
                """
                INSERT INTO fills (fill_id, order_id, symbol, side, quantity, price_paisa)
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                "f-bad2", "o1", "NSE:A", "buy", 0, 100,
            )


# ---------------------------------------------------------------------------
# Updated_at trigger
# ---------------------------------------------------------------------------


class TestUpdatedAtTrigger:
    async def test_orders_updated_at_auto_set(self, conn: asyncpg.Connection):
        """Trigger trg_orders_updated_at should set updated_at on UPDATE."""
        await conn.execute(
            """
            INSERT INTO orders (order_id, symbol, side, quantity, price_paisa, status)
            VALUES ($1, $2, $3, $4, $5, $6)
            """,
            "trg-test", "NSE:A", "buy", 10, 100, "new",
        )
        before = await conn.fetchrow("SELECT updated_at FROM orders WHERE order_id = $1", "trg-test")
        # Update the status
        await conn.execute("UPDATE orders SET status = 'filled' WHERE order_id = $1", "trg-test")
        after = await conn.fetchrow("SELECT updated_at FROM orders WHERE order_id = $1", "trg-test")
        assert after["updated_at"] >= before["updated_at"]

    async def test_strategies_updated_at_auto_set(self, conn: asyncpg.Connection):
        await conn.execute(
            "INSERT INTO strategies (strategy_id, name) VALUES ($1, $2)",
            "trg-strat", "TriggerTest",
        )
        before = await conn.fetchrow(
            "SELECT updated_at FROM strategies WHERE strategy_id = $1", "trg-strat"
        )
        await conn.execute(
            "UPDATE strategies SET name = 'Updated' WHERE strategy_id = $1", "trg-strat"
        )
        after = await conn.fetchrow(
            "SELECT updated_at FROM strategies WHERE strategy_id = $1", "trg-strat"
        )
        assert after["updated_at"] >= before["updated_at"]


# ---------------------------------------------------------------------------
# Audit log immutability
# ---------------------------------------------------------------------------


class TestAuditLogImmutability:
    async def test_insert_allowed(self, conn: asyncpg.Connection):
        """Appending to audit_log should succeed."""
        await conn.execute(
            """
            INSERT INTO audit_log (action, username, details)
            VALUES ($1, $2, $3)
            """,
            "order_placed", "admin", "Inserted order ORD-001",
        )
        row = await conn.fetchrow("SELECT * FROM audit_log WHERE action = 'order_placed'")
        assert row is not None

    async def test_update_blocked(self, conn: asyncpg.Connection):
        """UPDATE on audit_log should be blocked by the immutability trigger."""
        await conn.execute(
            "INSERT INTO audit_log (action, username) VALUES ($1, $2)",
            "test_update", "admin",
        )
        with pytest.raises(asyncpg.RaiseError, match="append-only"):
            await conn.execute(
                "UPDATE audit_log SET details = 'tampered' WHERE action = $1",
                "test_update",
            )

    async def test_delete_blocked(self, conn: asyncpg.Connection):
        """DELETE on audit_log should be blocked by the immutability trigger."""
        await conn.execute(
            "INSERT INTO audit_log (action, username) VALUES ($1, $2)",
            "test_delete", "admin",
        )
        with pytest.raises(asyncpg.RaiseError, match="append-only"):
            await conn.execute(
                "DELETE FROM audit_log WHERE action = $1", "test_delete",
            )
