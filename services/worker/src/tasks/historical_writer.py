"""HistoricalWriter -- Kafka consumer for market-data.ticks -> TimescaleDB.

Consumes from market-data.ticks topic, batches ticks, and bulk inserts
into market_data.historical_ticks table using asyncpg COPY.
"""
from __future__ import annotations
import asyncio
from datetime import datetime, timezone
import logging
import time
import orjson
import asyncpg

logger = logging.getLogger(__name__)


def _epoch_ms_to_dt(epoch_ms: int | float) -> datetime:
    """Convert epoch-milliseconds to timezone-aware datetime (UTC)."""
    return datetime.fromtimestamp(epoch_ms / 1_000, tz=timezone.utc)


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
            except asyncio.TimeoutError:
                result = {}

            for _tp, messages in result.items():
                for msg in messages:
                    data = msg.value
                    raw_ts = data.get("t", 0)
                    ts = _epoch_ms_to_dt(raw_ts) if isinstance(raw_ts, (int, float)) else raw_ts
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
                try:
                    await self._flush(batch)
                except Exception:
                    logger.exception("Flush failed (%d rows dropped)", len(batch))
                batch = []
                last_flush = now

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

    async def stop(self) -> None:
        self._running = False
        if self._consumer:
            await self._consumer.stop()
        if self._pool:
            await self._pool.close()

    @property
    def total_written(self) -> int:
        return self._total_written
