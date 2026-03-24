"""Tests for fill persistence pipeline — Redis Stream drain to DB."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_fill_fields(
    order_id: str = "paper-1",
    strategy_id: str = "ema_crossover_01",
    symbol: str = "NSE:RELIANCE",
    side: str = "buy",
    quantity: str = "5",
    fill_price: str = "2456.75",
    fees: str = "0",
    timestamp: str = "1710000000000",
    fill_source: str = "PAPER",
) -> dict:
    return {
        "order_id": order_id,
        "strategy_id": strategy_id,
        "symbol": symbol,
        "side": side,
        "quantity": quantity,
        "fill_price": fill_price,
        "fees": fees,
        "timestamp": timestamp,
        "order_type": "MARKET",
        "product_type": "MIS",
        "algo_id": "",
        "fill_source": fill_source,
        "slippage_bps": "5.0",
    }


def _make_trade_log_fields(
    order_id: str = "paper-1",
    symbol: str = "NSE:RELIANCE",
    side: str = "sell",
    quantity: str = "5",
    entry_price: str = "2456.75",
    exit_price: str = "2470.00",
    strategy_id: str = "ema_crossover_01",
    strategy_name: str = "ema_crossover",
    fees: str = "0",
    pnl: str = "66.25",
    fill_source: str = "PAPER",
) -> dict:
    return {
        "order_id": order_id,
        "timestamp": "1710000000000",
        "symbol": symbol,
        "side": side,
        "quantity": quantity,
        "entry_price": entry_price,
        "exit_price": exit_price,
        "strategy_id": strategy_id,
        "strategy_name": strategy_name,
        "fees": fees,
        "pnl": pnl,
        "fill_source": fill_source,
    }


def _make_async_cm(conn):
    """Create an async context manager that yields conn."""
    cm = AsyncMock()
    cm.__aenter__ = AsyncMock(return_value=conn)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


# ---------------------------------------------------------------------------
# _write_fill_to_db
# ---------------------------------------------------------------------------

class TestWriteFillToDb:
    @pytest.mark.asyncio
    async def test_inserts_order_and_fill(self):
        from src.tasks.fill_persistence import _write_fill_to_db

        conn = AsyncMock()
        conn.transaction = lambda: _make_async_cm(conn)
        pool = MagicMock()
        pool.acquire = lambda: _make_async_cm(conn)

        fields = _make_fill_fields()
        await _write_fill_to_db(pool, fields)

        # Should execute 2 SQL statements: orders upsert + fills insert
        assert conn.execute.call_count == 2

        # First call: orders upsert
        first_sql = conn.execute.call_args_list[0][0][0]
        assert "INSERT INTO orders" in first_sql
        assert "ON CONFLICT (order_id) DO UPDATE" in first_sql

        # Second call: fills insert
        second_sql = conn.execute.call_args_list[1][0][0]
        assert "INSERT INTO fills" in second_sql
        assert "ON CONFLICT (fill_id) DO NOTHING" in second_sql

    @pytest.mark.asyncio
    async def test_fill_price_converted_to_paisa(self):
        from src.tasks.fill_persistence import _write_fill_to_db

        conn = AsyncMock()
        conn.transaction = lambda: _make_async_cm(conn)
        pool = MagicMock()
        pool.acquire = lambda: _make_async_cm(conn)

        fields = _make_fill_fields(fill_price="2456.75")
        await _write_fill_to_db(pool, fields)

        # Orders insert: fill_price_paisa should be $8 parameter = 245675
        args = conn.execute.call_args_list[0][0]
        assert args[8] == 245675  # $8 = fill_price_paisa

    @pytest.mark.asyncio
    async def test_fill_source_passed_through(self):
        from src.tasks.fill_persistence import _write_fill_to_db

        conn = AsyncMock()
        conn.transaction = lambda: _make_async_cm(conn)
        pool = MagicMock()
        pool.acquire = lambda: _make_async_cm(conn)

        fields = _make_fill_fields(fill_source="PAPER")
        await _write_fill_to_db(pool, fields)

        # Orders insert: fill_source is $10 parameter
        args = conn.execute.call_args_list[0][0]
        assert args[10] == "PAPER"

    @pytest.mark.asyncio
    async def test_algo_id_stored_in_metadata_jsonb(self):
        """algo_id is stored in metadata JSONB, not as a separate column."""
        from src.tasks.fill_persistence import _write_fill_to_db

        conn = AsyncMock()
        conn.transaction = lambda: _make_async_cm(conn)
        pool = MagicMock()
        pool.acquire = lambda: _make_async_cm(conn)

        fields = _make_fill_fields()
        fields["algo_id"] = "ALGO-001"
        await _write_fill_to_db(pool, fields)

        # Orders insert: metadata ($11) is a JSON string for asyncpg JSONB
        import orjson

        args = conn.execute.call_args_list[0][0]
        assert isinstance(args[11], str)
        assert orjson.loads(args[11]) == {"algo_id": "ALGO-001"}

    @pytest.mark.asyncio
    async def test_idempotent_fill_insert(self):
        """ON CONFLICT (fill_id) DO NOTHING prevents duplicate fills."""
        from src.tasks.fill_persistence import _write_fill_to_db

        conn = AsyncMock()
        conn.transaction = lambda: _make_async_cm(conn)
        pool = MagicMock()
        pool.acquire = lambda: _make_async_cm(conn)

        fields = _make_fill_fields()
        # First insert
        await _write_fill_to_db(pool, fields)
        # Second insert (same data) — should not raise
        await _write_fill_to_db(pool, fields)

        # Both calls should have ON CONFLICT
        for call in conn.execute.call_args_list:
            sql = call[0][0]
            if "INSERT INTO fills" in sql:
                assert "ON CONFLICT" in sql


# ---------------------------------------------------------------------------
# _write_trade_log_to_db
# ---------------------------------------------------------------------------

class TestWriteTradeLogToDb:
    @pytest.mark.asyncio
    async def test_inserts_trade_log_entry(self):
        from src.tasks.fill_persistence import _write_trade_log_to_db

        conn = AsyncMock()
        pool = MagicMock()
        pool.acquire = lambda: _make_async_cm(conn)

        fields = _make_trade_log_fields()
        await _write_trade_log_to_db(pool, fields)

        assert conn.execute.call_count == 1
        sql = conn.execute.call_args[0][0]
        assert "INSERT INTO trade_log" in sql

    @pytest.mark.asyncio
    async def test_net_value_uses_brain_pnl(self):
        """net_value should use brain's pre-computed realized PnL, not exit proceeds."""
        from src.tasks.fill_persistence import _write_trade_log_to_db

        conn = AsyncMock()
        pool = MagicMock()
        pool.acquire = lambda: _make_async_cm(conn)

        # Brain sends pnl=66.25 for: entry=2456.75, exit=2470.00, qty=5
        fields = _make_trade_log_fields(
            entry_price="2456.75", exit_price="2470.00",
            quantity="5", pnl="66.25", fees="0",
        )
        await _write_trade_log_to_db(pool, fields)

        # net_value ($12) should be 66.25 (realized PnL), NOT 12350.0 (exit proceeds)
        args = conn.execute.call_args[0]
        assert args[12] == 66.25

    @pytest.mark.asyncio
    async def test_net_value_fallback_without_pnl(self):
        """Without pnl field, net_value falls back to (exit - entry) * qty - fees."""
        from src.tasks.fill_persistence import _write_trade_log_to_db

        conn = AsyncMock()
        pool = MagicMock()
        pool.acquire = lambda: _make_async_cm(conn)

        fields = _make_trade_log_fields(
            entry_price="100.0", exit_price="110.0",
            quantity="10", fees="5.0",
        )
        # Remove pnl field to test fallback
        del fields["pnl"]
        await _write_trade_log_to_db(pool, fields)

        # (110 - 100) * 10 - 5 = 95.0
        args = conn.execute.call_args[0]
        assert args[12] == 95.0

    @pytest.mark.asyncio
    async def test_trade_log_fill_source(self):
        from src.tasks.fill_persistence import _write_trade_log_to_db

        conn = AsyncMock()
        pool = MagicMock()
        pool.acquire = lambda: _make_async_cm(conn)

        fields = _make_trade_log_fields(fill_source="PAPER")
        await _write_trade_log_to_db(pool, fields)

        # fill_source is $13 parameter
        args = conn.execute.call_args[0]
        assert args[13] == "PAPER"


# ---------------------------------------------------------------------------
# _ensure_consumer_group
# ---------------------------------------------------------------------------

class TestEnsureConsumerGroup:
    @pytest.mark.asyncio
    async def test_creates_group(self):
        from src.tasks.fill_persistence import _ensure_consumer_group

        redis = AsyncMock()
        await _ensure_consumer_group(redis, "test:stream", "test-cg")
        redis.xgroup_create.assert_called_once_with(
            "test:stream", "test-cg", id="0", mkstream=True,
        )

    @pytest.mark.asyncio
    async def test_ignores_busygroup_error(self):
        from src.tasks.fill_persistence import _ensure_consumer_group

        redis = AsyncMock()
        redis.xgroup_create.side_effect = Exception("BUSYGROUP Consumer Group name already exists")
        # Should not raise
        await _ensure_consumer_group(redis, "test:stream", "test-cg")

    @pytest.mark.asyncio
    async def test_raises_non_busygroup_error(self):
        from src.tasks.fill_persistence import _ensure_consumer_group

        redis = AsyncMock()
        redis.xgroup_create.side_effect = Exception("WRONGTYPE Operation")
        with pytest.raises(Exception, match="WRONGTYPE"):
            await _ensure_consumer_group(redis, "test:stream", "test-cg")


# ---------------------------------------------------------------------------
# _drain_fills (integration-level with mocked Redis + DB)
# ---------------------------------------------------------------------------

class TestDrainFills:
    @pytest.mark.asyncio
    async def test_drains_and_acks_messages(self):
        from src.tasks.fill_persistence import _drain_fills

        fields = _make_fill_fields()
        mock_redis = AsyncMock()
        # Two-phase read: pending (id="0") returns entries, new (id=">") returns empty
        mock_redis.xreadgroup = AsyncMock(side_effect=[
            [("fills:persist", [("1-0", fields)])],  # pending phase
            [],                                       # new phase
        ])

        conn = AsyncMock()
        conn.transaction = lambda: _make_async_cm(conn)
        pool = MagicMock()
        pool.acquire = lambda: _make_async_cm(conn)

        with patch("src.tasks.fill_persistence.WorkerConfig") as mock_config, \
             patch("redis.asyncio.from_url", return_value=mock_redis), \
             patch("src.tasks.fill_persistence.get_shared_pool", new_callable=AsyncMock, return_value=pool):
            mock_config.return_value.redis_url = "redis://localhost:6379"
            count = await _drain_fills()

        assert count == 1
        mock_redis.xack.assert_called_once()

    @pytest.mark.asyncio
    async def test_returns_zero_on_no_messages(self):
        from src.tasks.fill_persistence import _drain_fills

        mock_redis = AsyncMock()
        # Two-phase read: both return empty
        mock_redis.xreadgroup = AsyncMock(side_effect=[[], []])

        with patch("src.tasks.fill_persistence.WorkerConfig") as mock_config, \
             patch("redis.asyncio.from_url", return_value=mock_redis):
            mock_config.return_value.redis_url = "redis://localhost:6379"
            count = await _drain_fills()

        assert count == 0

    @pytest.mark.asyncio
    async def test_continues_on_single_message_failure(self):
        """If one message fails, the rest should still be processed."""
        from src.tasks.fill_persistence import _drain_fills

        fields_good = _make_fill_fields(order_id="paper-1")
        fields_bad = _make_fill_fields(order_id="paper-2")

        mock_redis = AsyncMock()
        # Two-phase read: pending returns both entries, new returns empty
        mock_redis.xreadgroup = AsyncMock(side_effect=[
            [("fills:persist", [("1-0", fields_bad), ("2-0", fields_good)])],
            [],
        ])

        conn = AsyncMock()
        conn.transaction = lambda: _make_async_cm(conn)
        call_count = 0

        async def _exec_side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            # Fail only on the first execute call (first message's first SQL)
            # — the exception exits the transaction, so only 1 call per failure
            if call_count == 1:
                raise Exception("DB error")

        conn.execute = AsyncMock(side_effect=_exec_side_effect)
        pool = MagicMock()
        pool.acquire = lambda: _make_async_cm(conn)

        with patch("src.tasks.fill_persistence.WorkerConfig") as mock_config, \
             patch("redis.asyncio.from_url", return_value=mock_redis), \
             patch("src.tasks.fill_persistence.get_shared_pool", new_callable=AsyncMock, return_value=pool):
            mock_config.return_value.redis_url = "redis://localhost:6379"
            await _drain_fills()

        # Only the second message should succeed (1 ack)
        assert mock_redis.xack.call_count == 1


# ---------------------------------------------------------------------------
# _read_pending_and_new
# ---------------------------------------------------------------------------

class TestReadPendingAndNew:
    @pytest.mark.asyncio
    async def test_reads_pending_then_new(self):
        """Phase 1 reads pending (id=0), Phase 2 reads new (id=>)."""
        from src.tasks.fill_persistence import _read_pending_and_new

        mock_redis = AsyncMock()
        pending_entry = ("p1-0", {"key": "pending"})
        new_entry = ("n1-0", {"key": "new"})
        mock_redis.xreadgroup = AsyncMock(side_effect=[
            [("stream", [pending_entry])],  # pending phase
            [("stream", [new_entry])],       # new phase
        ])

        result = await _read_pending_and_new(
            mock_redis, "group", "consumer", "stream",
        )

        assert len(result) == 2
        assert result[0] == pending_entry
        assert result[1] == new_entry

    @pytest.mark.asyncio
    async def test_pending_only_when_batch_full(self):
        """If pending fills the batch, new phase is skipped."""
        from src.tasks.fill_persistence import _BATCH_SIZE, _read_pending_and_new

        mock_redis = AsyncMock()
        entries = [("id-{i}", {"key": str(i)}) for i in range(_BATCH_SIZE)]
        mock_redis.xreadgroup = AsyncMock(return_value=[("stream", entries)])

        result = await _read_pending_and_new(
            mock_redis, "group", "consumer", "stream",
        )

        assert len(result) == _BATCH_SIZE
        # Only one call (pending phase), new phase skipped
        assert mock_redis.xreadgroup.call_count == 1

    @pytest.mark.asyncio
    async def test_empty_pending_reads_new(self):
        """When no pending messages, only new messages are returned."""
        from src.tasks.fill_persistence import _read_pending_and_new

        mock_redis = AsyncMock()
        new_entry = ("n1-0", {"key": "new"})
        mock_redis.xreadgroup = AsyncMock(side_effect=[
            [],                              # no pending
            [("stream", [new_entry])],       # new phase
        ])

        result = await _read_pending_and_new(
            mock_redis, "group", "consumer", "stream",
        )

        assert len(result) == 1
        assert result[0] == new_entry


# ---------------------------------------------------------------------------
# Celery task wrappers
# ---------------------------------------------------------------------------

class TestCeleryTasks:
    def test_persist_fills_calls_drain(self):
        from src.tasks.fill_persistence import persist_fills

        mock_self = MagicMock()
        with patch("src.tasks.fill_persistence.asyncio") as mock_asyncio:
            mock_asyncio.run.return_value = 3
            result = persist_fills(mock_self)

        assert result == {"status": "ok", "persisted": 3}
        mock_asyncio.run.assert_called_once()

    def test_persist_trade_log_calls_drain(self):
        from src.tasks.fill_persistence import persist_trade_log

        mock_self = MagicMock()
        with patch("src.tasks.fill_persistence.asyncio") as mock_asyncio:
            mock_asyncio.run.return_value = 2
            result = persist_trade_log(mock_self)

        assert result == {"status": "ok", "persisted": 2}
        mock_asyncio.run.assert_called_once()
