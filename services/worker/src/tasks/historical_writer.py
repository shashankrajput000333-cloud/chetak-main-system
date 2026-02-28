"""HistoricalWriter -- Kafka consumer for market-data.ticks -> TimescaleDB.

Consumes from market-data.ticks topic, batches ticks, and bulk inserts
into market_data.historical_ticks table using asyncpg COPY.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from datetime import UTC, datetime

import asyncpg
import orjson

logger = logging.getLogger(__name__)

try:
    from prometheus_client import Counter

    TICKS_FLUSHED = Counter("data_pipeline_ticks_flushed_total", "Ticks flushed to TimescaleDB")
    FLUSH_ERRORS = Counter("data_pipeline_flush_errors_total", "Tick flush permanent failures")
    TICKS_DEDUPED = Counter("data_pipeline_ticks_deduped_total", "Duplicate ticks removed in dedup")
except ImportError:
    # prometheus_client not available in dev — use no-op stubs
    class _NoOp:
        def inc(self, amount=1): pass
    TICKS_FLUSHED = _NoOp()
    FLUSH_ERRORS = _NoOp()
    TICKS_DEDUPED = _NoOp()

_DLQ_DIR = "/tmp"
_MAX_FLUSH_RETRIES = 3


def _epoch_ms_to_dt(epoch_ms: int | float) -> datetime:
    """Convert epoch-milliseconds to timezone-aware datetime (UTC)."""
    return datetime.fromtimestamp(epoch_ms / 1_000, tz=UTC)


def _normalize_symbol(raw: str) -> str:
    """Strip Fyers segment suffixes to canonical format.

    ``NSE:RELIANCE-EQ`` -> ``NSE:RELIANCE``
    ``NSE:NIFTY50-INDEX`` -> ``NSE:NIFTY50``
    """
    if raw.endswith("-EQ"):
        return raw[:-3]
    if raw.endswith("-INDEX"):
        return raw[:-6]
    return raw


class HistoricalWriter:
    def __init__(
        self,
        dsn: str,
        bootstrap_servers: str,
        topic: str = "market-data.ticks",
        group_id: str = "chetak-writer",
        batch_size: int = 5000,
        batch_timeout: float = 5.0,
    ):
        self._dsn = dsn
        self._bootstrap = bootstrap_servers
        self._topic = topic
        self._group_id = group_id
        self._batch_size = batch_size
        self._batch_timeout = batch_timeout
        self._pool: asyncpg.Pool | None = None
        self._consumer = None
        self._running = False
        self._total_written = 0

    async def start(self) -> None:
        from aiokafka import AIOKafkaConsumer

        self._pool = await asyncpg.create_pool(
            dsn=self._dsn,
            min_size=2,
            max_size=5,
            max_inactive_connection_lifetime=300.0,
            command_timeout=30.0,
        )
        self._consumer = AIOKafkaConsumer(
            self._topic,
            bootstrap_servers=self._bootstrap,
            group_id=self._group_id,
            value_deserializer=lambda v: orjson.loads(v),
            auto_offset_reset="earliest",
            enable_auto_commit=False,
        )
        await self._consumer.start()
        self._running = True
        logger.info("HistoricalWriter started: %s -> TimescaleDB", self._topic)

    async def run(self) -> None:
        batch: list[tuple] = []
        last_flush = time.monotonic()

        while self._running:
            try:
                result = await asyncio.wait_for(
                    self._consumer.getmany(timeout_ms=1000, max_records=self._batch_size),
                    timeout=self._batch_timeout + 1,
                )
            except TimeoutError:
                result = {}

            for _tp, messages in result.items():
                for msg in messages:
                    data = msg.value
                    raw_ts = data.get("t", 0)
                    ts = _epoch_ms_to_dt(raw_ts) if isinstance(raw_ts, int | float) else raw_ts
                    batch.append(
                        (
                            _normalize_symbol(data.get("s", "")),  # symbol
                            ts,  # timestamp (datetime)
                            data.get("p", 0.0),  # price
                            data.get("v", 0),  # volume
                            data.get("bid", 0.0),
                            data.get("ask", 0.0),
                            data.get("b", ""),  # broker
                            data.get("q", 0),  # sequence
                        )
                    )

            now = time.monotonic()
            if len(batch) >= self._batch_size or (
                batch and now - last_flush > self._batch_timeout
            ):
                deduped = self._dedup_batch(batch)
                if len(deduped) < len(batch):
                    logger.info("Deduped %d/%d ticks", len(batch) - len(deduped), len(batch))
                    TICKS_DEDUPED.inc(len(batch) - len(deduped))
                success = await self._flush_with_retry(deduped)
                if success:
                    TICKS_FLUSHED.inc(len(deduped))
                else:
                    FLUSH_ERRORS.inc()
                if success and self._consumer:
                    await self._consumer.commit()
                batch = []
                last_flush = now

    def _dedup_batch(self, batch: list[tuple]) -> list[tuple]:
        """Remove exact duplicate ticks (same symbol+timestamp). Last-write-wins."""
        if not batch:
            return []
        seen: dict[tuple[str, int], tuple] = {}
        for row in batch:
            ts = row[1]
            ts_ms = int(ts.timestamp() * 1000) if hasattr(ts, "timestamp") else int(ts)
            key = (row[0], ts_ms)
            seen[key] = row  # last-write-wins
        return list(seen.values())

    async def _flush(self, batch: list[tuple]) -> None:
        if not batch or not self._pool:
            return
        async with self._pool.acquire() as conn:
            await conn.copy_records_to_table(
                "historical_ticks",
                schema_name="market_data",
                records=batch,
                columns=[
                    "symbol",
                    "timestamp",
                    "price",
                    "volume",
                    "bid",
                    "ask",
                    "broker",
                    "sequence",
                ],
            )
        self._total_written += len(batch)
        logger.info(
            "Flushed %d ticks to TimescaleDB (total: %d)",
            len(batch),
            self._total_written,
        )

    async def _flush_with_retry(self, batch: list[tuple]) -> bool:
        """Retry ``_flush`` up to ``_MAX_FLUSH_RETRIES`` times with backoff.

        Returns True on success. On final failure, writes batch to DLQ
        and returns False.
        """
        for attempt in range(1, _MAX_FLUSH_RETRIES + 1):
            try:
                await self._flush(batch)
                return True
            except Exception:
                if attempt < _MAX_FLUSH_RETRIES:
                    delay = min(2 ** (attempt - 1), 4)
                    logger.warning(
                        "Flush attempt %d/%d failed, retrying in %ds...",
                        attempt,
                        _MAX_FLUSH_RETRIES,
                        delay,
                    )
                    await asyncio.sleep(delay)
                else:
                    logger.critical(
                        "Flush failed after %d attempts (%d rows). Writing to DLQ.",
                        _MAX_FLUSH_RETRIES,
                        len(batch),
                    )
                    self._write_dlq(batch)
        return False

    def _write_dlq(self, batch: list[tuple]) -> None:
        """Write failed batch to a dead-letter-queue JSONL file."""
        filename = f"dlq_ticks_{int(time.time())}.jsonl"
        filepath = os.path.join(_DLQ_DIR, filename)
        try:
            with open(filepath, "w") as f:
                for row in batch:
                    ts_val = row[1]
                    ts_str = ts_val.isoformat() if hasattr(ts_val, "isoformat") else str(ts_val)
                    record = {
                        "symbol": row[0],
                        "timestamp": ts_str,
                        "price": row[2],
                        "volume": row[3],
                        "bid": row[4],
                        "ask": row[5],
                        "broker": row[6],
                        "sequence": row[7],
                    }
                    f.write(json.dumps(record) + "\n")
            logger.info("DLQ written: %s (%d records)", filepath, len(batch))
        except Exception:
            logger.exception("Failed to write DLQ file: %s", filepath)

    async def stop(self) -> None:
        self._running = False
        if self._consumer:
            await self._consumer.stop()
        if self._pool:
            await self._pool.close()

    @property
    def total_written(self) -> int:
        return self._total_written
