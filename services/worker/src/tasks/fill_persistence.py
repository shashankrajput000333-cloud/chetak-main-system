"""Fill persistence tasks — drain Redis Streams into orders/fills/trade_log tables.

Paper fills arrive via ``fills:persist`` Redis Stream (published by brain's
OrderPublisher). Trade completions arrive via ``trade_log:persist`` (published
by brain's FillProcessingService). Both streams use consumer groups with XACK
for at-least-once delivery.

Live fills are persisted directly by forge's FillTracker (db_pool wired).
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime

from ..celery_app import app
from ..config import WorkerConfig
from ..db import get_shared_pool

logger = logging.getLogger(__name__)

_STREAM_FILLS = "fills:persist"
_STREAM_TRADE_LOG = "trade_log:persist"
_GROUP_FILLS = "fill-writer-cg"
_GROUP_TRADE_LOG = "tradelog-writer-cg"
_CONSUMER_NAME = "worker-1"
_BATCH_SIZE = 100


async def _ensure_consumer_group(redis, stream: str, group: str) -> None:
    """Create consumer group if it doesn't exist (idempotent)."""
    try:
        await redis.xgroup_create(stream, group, id="0", mkstream=True)
    except Exception as e:
        # BUSYGROUP = group already exists — safe to ignore
        if "BUSYGROUP" not in str(e):
            raise


async def _read_pending_and_new(redis, group: str, consumer: str, stream: str) -> list:
    """Two-phase read: pending messages first (id=0), then new (id=>).

    Redis Streams XREADGROUP with '>' only returns never-delivered messages.
    Messages that were delivered but not ACKed (pending) require id='0'.
    Without this, a failed batch permanently stalls the consumer.
    """
    all_entries: list[tuple[str, dict]] = []

    # Phase 1: claim pending messages (delivered but not ACKed)
    pending = await redis.xreadgroup(
        group, consumer, {stream: "0"}, count=_BATCH_SIZE,
    )
    if pending:
        for _stream_name, entries in pending:
            all_entries.extend(entries)

    # Phase 2: read new messages (never delivered)
    remaining = _BATCH_SIZE - len(all_entries)
    if remaining > 0:
        new = await redis.xreadgroup(
            group, consumer, {stream: ">"}, count=remaining, block=1000,
        )
        if new:
            for _stream_name, entries in new:
                all_entries.extend(entries)

    return all_entries


async def _drain_fills() -> int:
    """Read from fills:persist stream and write to orders + fills tables."""
    import redis.asyncio as aioredis

    config = WorkerConfig()
    # Paper fills published to Redis DB 5 (OMS db) by brain's OrderPublisher
    base_url = config.redis_url.rstrip("/")
    redis_url = f"{base_url}/5"
    r = aioredis.from_url(redis_url, decode_responses=True)

    try:
        await _ensure_consumer_group(r, _STREAM_FILLS, _GROUP_FILLS)

        entries = await _read_pending_and_new(
            r, _GROUP_FILLS, _CONSUMER_NAME, _STREAM_FILLS,
        )

        if not entries:
            return 0

        pool = await get_shared_pool()
        processed = 0

        for msg_id, fields in entries:
            try:
                await _write_fill_to_db(pool, fields)
                await r.xack(_STREAM_FILLS, _GROUP_FILLS, msg_id)
                processed += 1
            except Exception:
                logger.exception(
                    "Failed to persist fill: order=%s — will retry next cycle",
                    fields.get("order_id", "?"),
                )

        if processed > 0:
            logger.info("Persisted %d paper fills to DB", processed)
        return processed
    finally:
        await r.aclose()


async def _write_fill_to_db(pool, fields: dict) -> None:
    """Write a single fill record to orders + fills tables."""
    order_id = fields["order_id"]
    strategy_id = fields.get("strategy_id", "")
    symbol = fields.get("symbol", "")
    side = fields.get("side", "buy")
    quantity = int(fields.get("quantity", "0"))
    fill_price = float(fields.get("fill_price", "0"))
    fees = float(fields.get("fees", "0"))
    timestamp_ms = int(fields.get("timestamp", "0"))
    order_type = fields.get("order_type", "MARKET")
    product_type = fields.get("product_type", "MIS")
    algo_id = fields.get("algo_id", "") or None
    fill_source = fields.get("fill_source", "PAPER")

    # Convert epoch ms to datetime
    ts = datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC) if timestamp_ms else datetime.now(UTC)

    # Price in paisa (integer)
    fill_price_paisa = int(round(fill_price * 100))
    fees_paisa = int(round(fees * 100))

    fill_id = f"{order_id}-{timestamp_ms}"

    # Build metadata JSONB with algo_id (orders table has no algo_id column).
    # asyncpg requires a JSON string for JSONB columns, not a Python dict.
    import orjson

    metadata_dict: dict = {}
    if algo_id:
        metadata_dict["algo_id"] = algo_id
    metadata = orjson.dumps(metadata_dict).decode()

    async with pool.acquire() as conn:
        async with conn.transaction():
            # Upsert order record (first fill creates, subsequent update)
            await conn.execute(
                """
                INSERT INTO orders (
                    order_id, strategy_id, symbol, side, order_type, product_type,
                    quantity, price_paisa, status, filled_quantity,
                    avg_fill_price_paisa, fees_paisa, fill_source, metadata,
                    created_at, updated_at
                ) VALUES (
                    $1, $2, $3, $4, $5, $6,
                    $7, $8, 'filled', $7,
                    $8, $9, $10, $11,
                    $12, $12
                )
                ON CONFLICT (order_id) DO UPDATE SET
                    filled_quantity = EXCLUDED.filled_quantity,
                    avg_fill_price_paisa = EXCLUDED.avg_fill_price_paisa,
                    fees_paisa = EXCLUDED.fees_paisa,
                    status = 'filled',
                    updated_at = NOW()
                """,
                order_id,         # $1
                strategy_id,      # $2
                symbol,           # $3
                side,             # $4
                order_type,       # $5
                product_type,     # $6
                quantity,         # $7
                fill_price_paisa, # $8
                fees_paisa,       # $9
                fill_source,      # $10
                metadata,         # $11  (JSONB — stores algo_id)
                ts,               # $12
            )

            # Insert fill record (idempotent via fill_id unique constraint)
            await conn.execute(
                """
                INSERT INTO fills (
                    fill_id, order_id, strategy_id, symbol, side,
                    quantity, fill_price_paisa, fees_paisa, broker,
                    timestamp, fill_source
                ) VALUES (
                    $1, $2, $3, $4, $5,
                    $6, $7, $8, 'paper',
                    $9, $10
                )
                ON CONFLICT (fill_id) DO NOTHING
                """,
                fill_id,          # $1
                order_id,         # $2
                strategy_id,      # $3
                symbol,           # $4
                side,             # $5
                quantity,         # $6
                fill_price_paisa, # $7
                fees_paisa,       # $8
                ts,               # $9
                fill_source,      # $10
            )


async def _drain_trade_log() -> int:
    """Read from trade_log:persist stream and write to trade_log table."""
    import redis.asyncio as aioredis

    config = WorkerConfig()
    # Trade log published to Redis DB 2 (session db) by brain's FillProcessingService
    base_url = config.redis_url.rstrip("/")
    redis_url = f"{base_url}/2"
    r = aioredis.from_url(redis_url, decode_responses=True)

    try:
        await _ensure_consumer_group(r, _STREAM_TRADE_LOG, _GROUP_TRADE_LOG)

        entries = await _read_pending_and_new(
            r, _GROUP_TRADE_LOG, _CONSUMER_NAME, _STREAM_TRADE_LOG,
        )

        if not entries:
            return 0

        pool = await get_shared_pool()
        processed = 0

        for msg_id, fields in entries:
            try:
                await _write_trade_log_to_db(pool, fields)
                await r.xack(_STREAM_TRADE_LOG, _GROUP_TRADE_LOG, msg_id)
                processed += 1
            except Exception:
                logger.exception(
                    "Failed to persist trade_log: order=%s — will retry next cycle",
                    fields.get("order_id", "?"),
                )

        if processed > 0:
            logger.info("Persisted %d trade_log entries to DB", processed)
        return processed
    finally:
        await r.aclose()


async def _write_trade_log_to_db(pool, fields: dict) -> None:
    """Write a single trade log entry to the trade_log table."""
    order_id = fields.get("order_id", "")
    trade_id = str(uuid.uuid4())[:16]
    timestamp_ms = int(fields.get("timestamp", "0"))
    symbol = fields.get("symbol", "")
    side = fields.get("side", "")
    quantity = int(fields.get("quantity", "0"))
    entry_price = float(fields.get("entry_price", "0"))
    exit_price = float(fields.get("exit_price", "0"))
    strategy_id = fields.get("strategy_id", "")
    strategy_name = fields.get("strategy_name", "")
    fees = float(fields.get("fees", "0"))
    fill_source = fields.get("fill_source", "PAPER")

    ts = datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC) if timestamp_ms else datetime.now(UTC)

    # Use brain's pre-computed realized PnL (accounts for long/short + fees).
    # Fallback to gross-proceeds only if pnl field is missing (legacy messages).
    pnl_str = fields.get("pnl")
    if pnl_str is not None:
        net_value = float(pnl_str)
    else:
        net_value = (exit_price - entry_price) * quantity - fees

    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO trade_log (
                order_id, trade_id, timestamp, symbol, side,
                quantity, order_price, fill_price, order_type, product_type,
                status, strategy_id, strategy_name,
                total_charges, net_value, fill_source
            ) VALUES (
                $1, $2, $3, $4, $5,
                $6, $7, $8, 'MARKET', 'MIS',
                'filled', $9, $10,
                $11, $12, $13
            )
            """,
            order_id,       # $1
            trade_id,       # $2
            ts,             # $3
            symbol,         # $4
            side,           # $5
            quantity,       # $6
            entry_price,    # $7 (order_price = entry_price)
            exit_price,     # $8 (fill_price = exit_price)
            strategy_id,    # $9
            strategy_name,  # $10
            fees,           # $11
            net_value,      # $12
            fill_source,    # $13
        )


@app.task(name="worker.persist_fills", bind=True, max_retries=2)
def persist_fills(self) -> dict:
    """Drain fills:persist Redis Stream and write to orders + fills tables."""
    try:
        count = asyncio.run(_drain_fills())
        return {"status": "ok", "persisted": count}
    except Exception as exc:
        logger.exception("persist_fills task failed")
        raise self.retry(exc=exc, countdown=10)


@app.task(name="worker.persist_trade_log", bind=True, max_retries=2)
def persist_trade_log(self) -> dict:
    """Drain trade_log:persist Redis Stream and write to trade_log table."""
    try:
        count = asyncio.run(_drain_trade_log())
        return {"status": "ok", "persisted": count}
    except Exception as exc:
        logger.exception("persist_trade_log task failed")
        raise self.retry(exc=exc, countdown=10)


# ── Autonomous Transition Persistence ──────────────────────────────

_STREAM_TRANSITIONS = "autonomous:transitions:persist"
_GROUP_TRANSITIONS = "autonomous-transitions-cg"


async def _drain_autonomous_transitions() -> int:
    """Read from autonomous:transitions:persist stream and write to DB."""
    import redis.asyncio as aioredis

    config = WorkerConfig()
    # Transitions published to Redis DB 3 (cache/state db) by brain's managers
    base_url = config.redis_url.rstrip("/")
    redis_url = f"{base_url}/3"
    r = aioredis.from_url(redis_url, decode_responses=True)

    try:
        await _ensure_consumer_group(r, _STREAM_TRANSITIONS, _GROUP_TRANSITIONS)

        entries = await _read_pending_and_new(
            r, _GROUP_TRANSITIONS, _CONSUMER_NAME, _STREAM_TRANSITIONS,
        )

        if not entries:
            return 0

        pool = await get_shared_pool()
        processed = 0

        for msg_id, fields in entries:
            try:
                await _write_transition_to_db(pool, fields)
                await r.xack(_STREAM_TRANSITIONS, _GROUP_TRANSITIONS, msg_id)
                processed += 1
            except Exception:
                logger.exception(
                    "Failed to persist transition: manager=%s — will retry next cycle",
                    fields.get("manager", "?"),
                )

        if processed > 0:
            logger.info("Persisted %d autonomous transitions to DB", processed)
        return processed
    finally:
        await r.aclose()


async def _write_transition_to_db(pool, fields: dict) -> None:
    """Write a single autonomous transition record to the DB."""
    import orjson

    manager = fields.get("manager", "")
    entity_id = fields.get("entity_id", "global")
    from_state = fields.get("from_state", "")
    to_state = fields.get("to_state", "")
    trigger = fields.get("trigger", "")
    reason = fields.get("reason", "")
    actor = fields.get("actor", "")
    timestamp_ms = int(fields.get("timestamp_ms", "0"))

    # Parse JSON-encoded fields (stored as strings in Redis Streams)
    try:
        metrics_snapshot = orjson.loads(fields.get("metrics_snapshot", "{}"))
    except Exception:
        metrics_snapshot = {}
    try:
        guards_evaluated = orjson.loads(fields.get("guards_evaluated", "[]"))
    except Exception:
        guards_evaluated = []
    try:
        guards_passed = orjson.loads(fields.get("guards_passed", "[]"))
    except Exception:
        guards_passed = []

    # Convert epoch ms to datetime for TIMESTAMPTZ column
    ts = (
        datetime.fromtimestamp(timestamp_ms / 1000, tz=UTC)
        if timestamp_ms
        else datetime.now(UTC)
    )

    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO autonomous_transitions (
                manager, entity_id, from_state, to_state,
                trigger, reason, actor,
                metrics_snapshot, guards_evaluated, guards_passed,
                timestamp
            ) VALUES (
                $1, $2, $3, $4,
                $5, $6, $7,
                $8, $9, $10,
                $11
            )
            """,
            manager,           # $1
            entity_id,         # $2
            from_state,        # $3
            to_state,          # $4
            trigger,           # $5
            reason,            # $6
            actor,             # $7
            orjson.dumps(metrics_snapshot).decode(),  # $8 JSONB
            guards_evaluated,  # $9 TEXT[]
            guards_passed,     # $10 TEXT[]
            ts,                # $11 TIMESTAMPTZ
        )


@app.task(name="worker.persist_autonomous_transitions", bind=True, max_retries=2)
def persist_autonomous_transitions(self) -> dict:
    """Drain autonomous:transitions:persist Redis Stream and write to DB."""
    try:
        count = asyncio.run(_drain_autonomous_transitions())
        return {"status": "ok", "persisted": count}
    except Exception as exc:
        logger.exception("persist_autonomous_transitions task failed")
        raise self.retry(exc=exc, countdown=10)
