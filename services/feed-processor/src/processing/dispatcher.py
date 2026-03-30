"""TieredDispatcher -- three-path tick distribution engine.

For every incoming ``NormalizedTick`` the dispatcher writes to all three
data paths **concurrently**:

    +------------------------------------------------------+
    |  Path        | Target          | Latency  | Purpose  |
    +--------------+-----------------+----------+----------+
    | Critical     | gRPC stream     | <200 us  | Strategy |
    | Fast         | Redis Streams   | <500 us  | Consumers|
    | Durable      | Kafka topic     | <10 ms   | History  |
    +------------------------------------------------------+

The Redis writer uses a **batched pipeline** (5 ms window, up to 50 items)
with the 40-byte ``BinaryTickCodec`` encoding.

The Kafka producer uses **LZ4 compression** and batched sends.
"""

from __future__ import annotations

import asyncio
import logging
import time
from enum import Enum

import orjson
from redis.asyncio import Redis

from chetak_infra_common import KafkaProducerManager, RedisManager

from ..config import FeedConfig
from ..grpc.grpc_service import TickServicer
from ..metrics import (
    KAFKA_BACKPRESSURE,
    KAFKA_QUEUE_SIZE,
    KAFKA_SEND_ERRORS,
    KAFKA_SENDS,
    REDIS_BACKPRESSURE,
    REDIS_BATCH_SIZE,
    REDIS_QUEUE_SIZE,
    REDIS_WRITE_ERRORS,
    REDIS_WRITES,
    TICKS_DROPPED,
)
from ..models import NormalizedTick
from .codec import BinaryTickCodec

logger = logging.getLogger(__name__)


class _CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """Simple circuit breaker for downstream writers (Redis, Kafka).

    Opens after ``failure_threshold`` consecutive failures.
    After ``recovery_timeout`` seconds, transitions to half-open and allows
    a single probe request. If it succeeds, circuit closes.
    """

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
    ) -> None:
        self.name = name
        self._failure_threshold = failure_threshold
        self._recovery_timeout = recovery_timeout
        self._state = _CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time = 0.0

    @property
    def is_open(self) -> bool:
        if self._state == _CircuitState.CLOSED:
            return False
        if self._state == _CircuitState.OPEN:
            if time.monotonic() - self._last_failure_time > self._recovery_timeout:
                self._state = _CircuitState.HALF_OPEN
                logger.info("CircuitBreaker[%s] -> HALF_OPEN (probing)", self.name)
                return False
            return True
        # HALF_OPEN: allow one request
        return False

    def record_success(self) -> None:
        if self._state == _CircuitState.HALF_OPEN:
            logger.info("CircuitBreaker[%s] -> CLOSED (recovered)", self.name)
        self._state = _CircuitState.CLOSED
        self._failure_count = 0

    def record_failure(self) -> None:
        self._failure_count += 1
        self._last_failure_time = time.monotonic()
        if self._failure_count >= self._failure_threshold:
            if self._state != _CircuitState.OPEN:
                logger.warning(
                    "CircuitBreaker[%s] -> OPEN after %d failures",
                    self.name, self._failure_count,
                )
            self._state = _CircuitState.OPEN


class TieredDispatcher:
    """Dispatch ticks to gRPC, Redis Streams, and Kafka in parallel.

    Usage::

        dispatcher = TieredDispatcher(config, grpc_servicer)
        await dispatcher.start()
        await dispatcher.dispatch(tick)      # hot path -- called per tick
        await dispatcher.shutdown()
    """

    def __init__(
        self,
        config: FeedConfig,
        grpc_servicer: TickServicer,
        redis_manager: RedisManager | None = None,
    ) -> None:
        self._config = config
        self._grpc = grpc_servicer
        self._redis_manager = redis_manager

        # Redis
        self._redis: Redis | None = None
        self._redis_queue: asyncio.Queue[dict] = asyncio.Queue(
            maxsize=config.tick_buffer_size,
        )
        self._redis_writer_task: asyncio.Task | None = None

        # Kafka
        self._kafka_producer = None  # aiokafka.AIOKafkaProducer
        self._kafka_queue: asyncio.Queue[tuple[bytes, bytes]] = asyncio.Queue(
            maxsize=config.tick_buffer_size,
        )
        self._kafka_writer_task: asyncio.Task | None = None

        # Circuit breakers
        self._redis_breaker = CircuitBreaker("redis", failure_threshold=5, recovery_timeout=30.0)
        self._kafka_breaker = CircuitBreaker("kafka", failure_threshold=10, recovery_timeout=60.0)

        # Control
        self._shutdown_event = asyncio.Event()

    # -- Lifecycle -------------------------------------------------------------

    async def start(self) -> None:
        """Connect to Redis + Kafka and start background writer loops.

        Retries each connection up to 5 times with exponential backoff so that
        transient startup-ordering issues (e.g. Redis not ready yet) don't kill
        the entire feed processor.
        """
        # Redis (retry up to 5 times)
        for attempt in range(5):
            try:
                if self._redis_manager:
                    self._redis = await self._redis_manager.get(1, decode_responses=False)
                else:
                    self._redis = Redis.from_url(
                        self._config.redis_url,
                        decode_responses=False,
                        socket_keepalive=True,
                    )
                    await self._redis.ping()
                logger.info("Redis connected: %s", self._config.redis_url)
                break
            except Exception:
                if attempt == 4:
                    raise
                delay = 2 ** attempt
                logger.warning(
                    "Redis connect attempt %d/5 failed, retrying in %ds...",
                    attempt + 1, delay,
                )
                await asyncio.sleep(delay)

        # Kafka (retry up to 5 times)
        self._kafka_mgr = KafkaProducerManager(
            bootstrap_servers=self._config.kafka_bootstrap_servers,
            compression_type=self._config.kafka_compression,
            linger_ms=self._config.kafka_linger_ms,
            max_batch_size=self._config.kafka_batch_size,
            enable_idempotence=True,
        )
        for attempt in range(5):
            try:
                await self._kafka_mgr.start()
                self._kafka_producer = self._kafka_mgr._producer
                logger.info("Kafka producer started: %s", self._config.kafka_bootstrap_servers)
                break
            except Exception:
                if attempt == 4:
                    raise
                delay = 2 ** attempt
                logger.warning(
                    "Kafka connect attempt %d/5 failed, retrying in %ds...",
                    attempt + 1, delay,
                )
                await asyncio.sleep(delay)

        # Background writers
        self._redis_writer_task = asyncio.create_task(
            self._redis_writer_loop(), name="redis-writer"
        )
        self._kafka_writer_task = asyncio.create_task(
            self._kafka_writer_loop(), name="kafka-writer"
        )

    async def shutdown(self) -> None:
        """Drain queues and close connections (called during graceful shutdown)."""
        self._shutdown_event.set()

        # Wait for writer tasks to finish draining
        for task in (self._redis_writer_task, self._kafka_writer_task):
            if task is not None:
                try:
                    await asyncio.wait_for(task, timeout=20)
                except (TimeoutError, asyncio.CancelledError):
                    task.cancel()

        # Flush Kafka
        if hasattr(self, "_kafka_mgr"):
            try:
                await asyncio.wait_for(self._kafka_mgr.stop(), timeout=60)
                logger.info("Kafka producer stopped")
            except TimeoutError:
                logger.error("Kafka stop timed out")
        elif self._kafka_producer is not None:
            try:
                await asyncio.wait_for(self._kafka_producer.stop(), timeout=60)
                logger.info("Kafka producer stopped")
            except TimeoutError:
                logger.error("Kafka stop timed out")

        # Close Redis (owned by RedisManager in processor.py -- skip if managed)
        if self._redis is not None and not self._redis_manager:
            await self._redis.aclose()
            logger.info("Redis connection closed")

    # -- Hot path (called per tick) --------------------------------------------

    async def dispatch(self, tick: NormalizedTick) -> None:
        """Dispatch a single tick to all three paths.

        This is the **hottest** code path in the feed processor.
        gRPC is done inline (async broadcast); Redis and Kafka are queued
        for batched background writes.
        """
        # -- Path 1: gRPC (Critical Path, <200 us) ----------------------------
        await self._grpc.broadcast_tick(tick)

        # -- Path 2: Redis (Fast Path, queued for batched write) ---------------
        try:
            self._redis_queue.put_nowait(
                {
                    "symbol": tick.symbol,
                    "timestamp": tick.timestamp,
                    "price": tick.price,
                    "volume": tick.volume,
                    "sequence": tick.sequence,
                }
            )
        except asyncio.QueueFull:
            REDIS_BACKPRESSURE.inc()

        # -- Path 3: Kafka (Durable Path, queued for batched send) -------------
        kafka_msg = orjson.dumps(
            {
                "s": tick.symbol,
                "t": tick.timestamp,
                "p": tick.price,
                "v": tick.volume,
                "q": tick.sequence,
                "b": tick.broker,
                "bid": tick.bid,
                "ask": tick.ask,
                "_v": 1,  # schema version
            }
        )
        try:
            # Queue (key, value) tuple; key = symbol bytes for deterministic partitioning
            self._kafka_queue.put_nowait((tick.symbol.encode(), kafka_msg))
        except asyncio.QueueFull:
            KAFKA_BACKPRESSURE.inc()

        REDIS_QUEUE_SIZE.set(self._redis_queue.qsize())
        KAFKA_QUEUE_SIZE.set(self._kafka_queue.qsize())

    # -- Redis batched writer --------------------------------------------------

    async def _redis_writer_loop(self) -> None:
        """Drain ``_redis_queue`` in micro-batches (5 ms window, max 50 items).

        Uses ``BinaryTickCodec.encode`` -> 40-byte binary payloads for Redis
        Streams via ``XADD``.
        """
        batch_size = self._config.redis_batch_size
        window_sec = self._config.redis_batch_window_ms / 1_000

        while not self._shutdown_event.is_set() or not self._redis_queue.empty():
            batch: list[dict] = []
            deadline = time.monotonic() + window_sec

            # Collect items up to batch_size or window expiry
            while len(batch) < batch_size and time.monotonic() < deadline:
                try:
                    item = await asyncio.wait_for(
                        self._redis_queue.get(),
                        timeout=max(0.001, deadline - time.monotonic()),
                    )
                    batch.append(item)
                except TimeoutError:
                    break

            if not batch:
                continue

            if self._redis_breaker.is_open:
                REDIS_BACKPRESSURE.inc()
                # Re-enqueue batch items to avoid data loss
                dropped = 0
                for item in batch:
                    try:
                        self._redis_queue.put_nowait(item)
                    except asyncio.QueueFull:
                        dropped = len(batch) - batch.index(item)
                        break
                if dropped > 0:
                    TICKS_DROPPED.labels(broker="unknown", reason="redis_circuit_requeue_full").inc(dropped)
                    logger.warning(
                        "Redis circuit breaker re-enqueue: %d/%d items dropped (queue full)",
                        dropped, len(batch),
                    )
                await asyncio.sleep(1.0)  # back off before retrying
                continue

            try:
                assert self._redis is not None
                pipe = self._redis.pipeline(transaction=False)
                for item in batch:
                    tick_bytes = BinaryTickCodec.encode(
                        symbol=item["symbol"],
                        timestamp=item["timestamp"],
                        price=item["price"],
                        volume=item["volume"],
                        sequence=item["sequence"],
                    )
                    pipe.xadd(
                        f"tick:{item['symbol']}",
                        {"d": tick_bytes},
                        maxlen=10_000,
                        approximate=True,
                    )
                    # Dual-write: JSON SET for LTP cache (read by positions endpoint).
                    # Stream (XADD) stores binary for replay; SET stores JSON for API GET.
                    # Positions endpoint does orjson.loads() — must be JSON, not binary.
                    import orjson as _orjson

                    pipe.set(
                        f"ticks:{item['symbol']}",
                        _orjson.dumps({
                            "price": item["price"],
                            "volume": item["volume"],
                            "timestamp": item["timestamp"],
                        }),
                        ex=120,  # 2-min TTL (stale after market close)
                    )
                await asyncio.wait_for(pipe.execute(), timeout=5.0)
                REDIS_WRITES.inc()
                REDIS_BATCH_SIZE.observe(len(batch))
                self._redis_breaker.record_success()
            except TimeoutError:
                logger.error("Redis pipeline timeout (batch=%d, timeout=5s)", len(batch))
                REDIS_WRITE_ERRORS.inc()
                self._redis_breaker.record_failure()
            except Exception:
                logger.exception("Redis pipeline error (batch=%d)", len(batch))
                REDIS_WRITE_ERRORS.inc()
                self._redis_breaker.record_failure()

            REDIS_QUEUE_SIZE.set(self._redis_queue.qsize())

    # -- Kafka writer ----------------------------------------------------------

    async def _kafka_writer_loop(self) -> None:
        """Drain ``_kafka_queue`` and send to Kafka.

        ``aiokafka`` handles batching internally (``linger_ms`` + ``batch_size``),
        so we simply feed it individual messages as fast as possible.
        """
        topic = self._config.kafka_topic_ticks

        while not self._shutdown_event.is_set() or not self._kafka_queue.empty():
            try:
                key, value = await asyncio.wait_for(
                    self._kafka_queue.get(), timeout=0.1
                )
            except TimeoutError:
                continue

            if self._kafka_breaker.is_open:
                KAFKA_BACKPRESSURE.inc()
                # Re-enqueue to avoid data loss
                try:
                    self._kafka_queue.put_nowait((key, value))
                except asyncio.QueueFull:
                    TICKS_DROPPED.labels(broker="unknown", reason="kafka_circuit_requeue_full").inc()
                    logger.warning("Kafka circuit breaker re-enqueue failed (queue full)")
                await asyncio.sleep(1.0)  # back off before retrying
                continue

            try:
                assert self._kafka_producer is not None
                await asyncio.wait_for(
                    self._kafka_producer.send(topic, value=value, key=key),
                    timeout=10.0,
                )
                KAFKA_SENDS.inc()
                self._kafka_breaker.record_success()
            except TimeoutError:
                logger.error("Kafka send timeout (timeout=10s)")
                KAFKA_SEND_ERRORS.inc()
                self._kafka_breaker.record_failure()
            except Exception:
                logger.exception("Kafka send error")
                KAFKA_SEND_ERRORS.inc()
                self._kafka_breaker.record_failure()

            KAFKA_QUEUE_SIZE.set(self._kafka_queue.qsize())

    # -- Properties for health checks ------------------------------------------

    @property
    def redis_queue_size(self) -> int:
        return self._redis_queue.qsize()

    @property
    def kafka_queue_size(self) -> int:
        return self._kafka_queue.qsize()
