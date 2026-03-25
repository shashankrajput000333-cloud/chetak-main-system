"""OptimizedFeedProcessor -- main orchestrator for Pod 4.

Wires together:
  * ``BrokerConnectionManager``  -- receives ticks from 4 broker SDKs
  * ``TieredDispatcher``         -- dispatches to gRPC + Redis + Kafka
  * ``TickServicer``             -- gRPC streaming server

Also owns:
  * Sequence gap detection (P0 fix)
  * Dead-letter queue (DLQ) for failed ticks
  * Graceful shutdown with per-component timeouts
"""

from __future__ import annotations

import asyncio
import collections
import logging
import time

from redis.asyncio import Redis

from chetak_config_common.clock import now_ms
from chetak_infra_common import IdentityService, RedisManager

from ..broker_adapters.connection_manager import BrokerConnectionManager
from ..config import FeedConfig
from ..grpc.grpc_service import TickServicer, start_grpc_server
from ..metrics import (
    CRITICAL_ALERTS,
    DLQ_WRITES,
    DUPLICATE_TICKS,
    FEED_INFO,
    GAP_RECOVERY_FAILURES,
    GAP_RECOVERY_REQUESTS,
    GAPS_DETECTED,
    LARGE_GAPS,
    OUT_OF_ORDER_TICKS,
    SHUTDOWN_DATA_LOSS,
    SHUTDOWN_ERRORS,
    TICK_LATENCY,
    TICKS_PROCESSED,
    TICKS_REJECTED,
)
from ..models import NormalizedTick
from ..subscription_manager import SubscriptionManager
from .codec import BinaryTickCodec
from .dispatcher import TieredDispatcher
from .quote_validator import QuoteValidator

logger = logging.getLogger(__name__)

# Fyers index symbols for canonical-to-broker symbol conversion
_FYERS_INDEX_SYMBOLS = frozenset({
    "NIFTY50", "NIFTYBANK", "NIFTY", "BANKNIFTY", "FINNIFTY",
    "MIDCPNIFTY", "NIFTY100", "NIFTYNXT50", "INDIA VIX",
})


def _canonical_to_fyers(canonical: str) -> str:
    """Convert canonical symbol (NSE:RELIANCE) to Fyers format (NSE:RELIANCE-EQ)."""
    if canonical.endswith(("-EQ", "-INDEX")):
        return canonical
    parts = canonical.split(":", 1)
    tradingsymbol = parts[1] if len(parts) == 2 else canonical
    if tradingsymbol in _FYERS_INDEX_SYMBOLS:
        return f"{canonical}-INDEX"
    return f"{canonical}-EQ"

# Regime-to-multiplier mapping: scale deviation thresholds during volatile regimes
_REGIME_MULTIPLIERS: dict[str, float] = {
    "low_vol_range": 1.0,
    "high_vol_range": 1.5,
    "trending_up": 1.2,
    "trending_down": 1.2,
    "crisis": 2.0,
}


class OptimizedFeedProcessor:
    """Top-level orchestrator for the Market Data Feed Processor (Pod 4).

    Lifecycle::

        processor = OptimizedFeedProcessor(config)
        await processor.start()
        await processor.run()        # blocks until shutdown signal
        await processor.shutdown()   # graceful teardown
    """

    def __init__(self, config: FeedConfig) -> None:
        self._config = config
        self._loop = asyncio.get_running_loop()

        # Components (initialised in start())
        self._grpc_servicer = TickServicer()
        self._grpc_server = None
        self._dispatcher: TieredDispatcher | None = None
        self._broker_mgr: BrokerConnectionManager | None = None
        self._redis_manager = RedisManager(base_url=config.redis_url.rsplit("/", 1)[0]
                                           if config.redis_url.count("/") > 2
                                           else config.redis_url)
        self._redis: Redis | None = None

        # Sequence tracking (P0 fix) -- bounded to max_symbols to prevent
        # unbounded growth from symbol churn (e.g. options expiry rotation).
        self._last_sequences: collections.OrderedDict[str, int] = collections.OrderedDict()
        self._max_tracked_symbols: int = config.max_symbols

        # Price tracking for deviation checks (symbol -> last valid price)
        self._last_prices: dict[str, float] = {}
        self._max_price_deviation_pct: float = 20.0  # circuit limit proxy

        # Instrument metadata cache (for tick enrichment) -- initialised in start()
        self._instrument_cache = None
        # Per-symbol regime multipliers (e.g. 2x on budget day)
        self._regime_multipliers: dict[str, float] = {}

        # Background tasks (gap recovery etc.) -- tracked for shutdown cancellation
        self._background_tasks: set[asyncio.Task] = set()

        # Quote validator (initialised in start())
        self._quote_validator: QuoteValidator | None = None

        # Dynamic subscription management
        self._subscription_manager = SubscriptionManager()
        self._pending_symbol_changes: set[str] = set()
        # Track last-tick timestamps per symbol for resubscribe verification
        self._last_tick_at_per_symbol: dict[str, float] = {}

        # Control
        self._shutdown_event = asyncio.Event()
        self._started = False
        self._identity_service = None

    # -- Lifecycle -------------------------------------------------------------

    def reset_price_tracking(self) -> None:
        """Clear last-price cache (call at start-of-day or session restart)."""
        count = len(self._last_prices)
        self._last_prices.clear()
        if count:
            logger.info("Price deviation tracking reset (%d symbols cleared)", count)

    def set_regime_multiplier(self, symbol: str, multiplier: float) -> None:
        """Update deviation threshold multiplier for a symbol during volatile regimes."""
        self._regime_multipliers[symbol] = multiplier

    def clear_regime_multipliers(self) -> None:
        """Reset all regime multipliers to defaults (1.0)."""
        self._regime_multipliers.clear()

    async def start(self) -> None:
        """Initialise and connect all components."""
        # SOD reset — don't carry over yesterday's prices across restarts
        self.reset_price_tracking()

        FEED_INFO.info(
            {
                "version": "2.0.0",
                "pod": "4",
                "mode": "single",
                "environment": self._config.environment,
            }
        )

        # 1. Redis (shared DLQ connection -- Feed DB 1)
        self._redis = await self._redis_manager.get(1, decode_responses=False)

        # 2. gRPC server
        try:
            self._grpc_server = await start_grpc_server(
                self._grpc_servicer,
                port=self._config.grpc_port,
                max_workers=self._config.grpc_max_workers,
            )
        except RuntimeError:
            logger.warning(
                "gRPC stubs not generated -- gRPC streaming disabled.  "
                "Redis + Kafka paths still active."
            )

        # 3. Tiered dispatcher (Redis + Kafka + gRPC)
        self._dispatcher = TieredDispatcher(
            self._config, self._grpc_servicer, redis_manager=self._redis_manager,
        )
        await self._dispatcher.start()

        # 4. Broker connection manager
        self._broker_mgr = BrokerConnectionManager(self._config, self._loop)
        # Wire IdentityService for shared broker token cache (Redis DB 2)
        identity_service = IdentityService(redis_manager=self._redis_manager, db_index=2)
        self._broker_mgr.set_identity_service(identity_service)
        self._identity_service = identity_service
        await self._identity_service.start()
        await self._broker_mgr.start()

        # 5. Wire cross-component references
        self._grpc_servicer._broker_mgr = self._broker_mgr
        if self._redis is not None:
            self._broker_mgr.inject_redis(self._redis)

        # 6. Instrument metadata cache (for tick enrichment)
        from .instrument_metadata_cache import InstrumentMetadataCache

        self._instrument_cache = InstrumentMetadataCache(redis_manager=self._redis_manager)

        # 6b. Background listener for instrument cache refresh
        task = asyncio.create_task(self._listen_instrument_updates())
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

        # 7. Background regime state poller
        regime_task = asyncio.create_task(self._poll_regime_state())
        self._background_tasks.add(regime_task)
        regime_task.add_done_callback(self._background_tasks.discard)

        # 8. QuoteValidator -- correction ticks from broker REST quotes
        if self._broker_mgr is not None and self._dispatcher is not None:
            primary_adapter = self._broker_mgr.get_primary_adapter()
            if primary_adapter is not None:
                self._quote_validator = QuoteValidator(
                    dispatcher=self._dispatcher,
                    redis_manager=self._redis_manager,
                    broker_adapter=primary_adapter,
                )
                qv_task = asyncio.create_task(self._quote_validator.run())
                self._background_tasks.add(qv_task)
                qv_task.add_done_callback(self._background_tasks.discard)

        # 9. Symbol update listener (engine:symbols_updated pub/sub)
        sym_task = asyncio.create_task(self._listen_symbol_updates())
        self._background_tasks.add(sym_task)
        sym_task.add_done_callback(self._background_tasks.discard)

        # 10. Fallback symbol poll (5-min interval)
        poll_task = asyncio.create_task(self._poll_active_symbols())
        self._background_tasks.add(poll_task)
        poll_task.add_done_callback(self._background_tasks.discard)

        self._started = True
        logger.info("Feed Processor started (all components ready)")

    async def run(self) -> None:
        """Main tick processing loop.  Blocks until ``_shutdown_event`` is set.

        Consumes ticks from the unified broker queue, validates sequences,
        and dispatches to all three paths.
        """
        if not self._started or self._broker_mgr is None or self._dispatcher is None:
            raise RuntimeError("Call start() before run()")

        logger.info("Entering main tick loop...")

        while not self._shutdown_event.is_set():
            try:
                # Wait for next tick from any broker (with timeout for shutdown check)
                try:
                    tick = await asyncio.wait_for(
                        self._broker_mgr.get_tick(), timeout=1.0
                    )
                except TimeoutError:
                    continue

                await self._process_tick(tick)

            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Unexpected error in tick loop")

    def _validate_tick(self, tick: NormalizedTick) -> bool:
        """Sanity-check incoming tick data. Returns True if valid."""
        # Price must be positive
        if tick.price <= 0:
            TICKS_REJECTED.labels(reason="negative_price").inc()
            logger.warning("Tick rejected: non-positive price %.4f for %s", tick.price, tick.symbol)
            return False

        # Volume must be non-negative
        if tick.volume < 0:
            TICKS_REJECTED.labels(reason="negative_volume").inc()
            logger.warning("Tick rejected: negative volume %d for %s", tick.volume, tick.symbol)
            return False

        # Timestamp must not be in the future (5s clock skew tolerance)
        ts = now_ms()
        if tick.timestamp > ts + 5000:
            TICKS_REJECTED.labels(reason="future_timestamp").inc()
            logger.warning(
                "Tick rejected: future timestamp %d (now=%d) for %s",
                tick.timestamp, ts, tick.symbol,
            )
            return False

        # Bid <= Ask (if both present and non-zero)
        if tick.bid > 0 and tick.ask > 0 and tick.bid > tick.ask:
            TICKS_REJECTED.labels(reason="bid_gt_ask").inc()
            logger.warning(
                "Tick rejected: bid %.2f > ask %.2f for %s",
                tick.bid, tick.ask, tick.symbol,
            )
            return False

        # Price deviation -- per-asset-class thresholds
        from .deviation_thresholds import (
            AssetClass,
            classify_asset,
            get_deviation_threshold,
        )

        last_price = self._last_prices.get(tick.symbol)
        if last_price is not None and last_price > 0:
            deviation_pct = abs(tick.price - last_price) / last_price * 100

            if tick.instrument_type:
                # Use last_price for option tier classification -- determines
                # the threshold from the *reference* price level, not the
                # incoming (possibly erroneous) price.
                asset_class = classify_asset(
                    tick.symbol,
                    instrument_type=tick.instrument_type,
                    exchange=tick.exchange,
                    price=last_price,
                )
            else:
                # Fallback: old-style detection for un-enriched ticks
                is_option = (
                    tick.symbol.endswith("CE")
                    or tick.symbol.endswith("PE")
                    or "-OPT" in tick.symbol
                )
                asset_class = AssetClass.UNKNOWN if not is_option else AssetClass.INDEX_OPT_MID

            regime_mult = self._regime_multipliers.get(tick.symbol, 1.0)
            max_dev = get_deviation_threshold(asset_class, regime_multiplier=regime_mult)

            if deviation_pct > max_dev:
                TICKS_REJECTED.labels(reason="price_deviation").inc()
                logger.warning(
                    "Tick rejected: price deviation %.1f%% for %s [%s] "
                    "(last=%.2f, current=%.2f, max=%.1f%%)",
                    deviation_pct,
                    tick.symbol,
                    asset_class.value,
                    last_price,
                    tick.price,
                    max_dev,
                )
                return False

        # Dual-anchor: vs prev_close (if enriched)
        if tick.prev_close > 0 and tick.price > 0:
            close_deviation_pct = abs(tick.price - tick.prev_close) / tick.prev_close * 100

            if tick.instrument_type:
                ac = classify_asset(
                    tick.symbol,
                    instrument_type=tick.instrument_type,
                    exchange=tick.exchange,
                    price=tick.price,
                )
            else:
                ac = AssetClass.UNKNOWN
            max_close_dev = get_deviation_threshold(ac) * 2.0
            if close_deviation_pct > max_close_dev:
                TICKS_REJECTED.labels(reason="prev_close_deviation").inc()
                logger.warning(
                    "Tick rejected: %.1f%% from prev_close for %s "
                    "(close=%.2f, price=%.2f, max=%.1f%%)",
                    close_deviation_pct,
                    tick.symbol,
                    tick.prev_close,
                    tick.price,
                    max_close_dev,
                )
                return False

        # Update last valid price
        self._last_prices[tick.symbol] = tick.price
        return True

    async def _enrich_tick(self, tick: NormalizedTick) -> NormalizedTick:
        """Enrich tick with instrument metadata from cache.

        Returns a new NormalizedTick with metadata fields populated.
        If cache is unavailable or misses, returns the original tick.
        """
        if self._instrument_cache is None:
            return tick

        meta = await self._instrument_cache.get(tick.symbol)
        if meta is None:
            return tick

        # NormalizedTick is frozen -- must create a new instance
        from dataclasses import replace

        return replace(
            tick,
            instrument_type=meta.instrument_type or tick.instrument_type,
            exchange=meta.exchange or tick.exchange,
            lot_size=meta.lot_size or tick.lot_size,
            tick_size=meta.tick_size or tick.tick_size,
            prev_close=meta.prev_close if meta.prev_close > 0 else tick.prev_close,
            upper_circuit=meta.upper_circuit if meta.upper_circuit > 0 else tick.upper_circuit,
            lower_circuit=meta.lower_circuit if meta.lower_circuit > 0 else tick.lower_circuit,
        )

    async def _process_tick(self, tick: NormalizedTick) -> None:
        """Process a single tick: validation -> sequence check -> dispatch.

        P0 FIX: Sequence gap detection per symbol.
        """
        start = time.monotonic()
        symbol = tick.symbol
        if not symbol:
            return  # Skip empty ticks (subscription acks, heartbeats)

        # Enrich with instrument metadata (before validation)
        tick = await self._enrich_tick(tick)

        # Sanity validation
        if not self._validate_tick(tick):
            return
        seq = tick.sequence

        # -- Sequence validation (P0 fix) --------------------------------------
        if seq > 0:  # 0 means "no sequence from broker"
            last_seq = self._last_sequences.get(symbol)

            if last_seq is not None:
                expected = last_seq + 1

                if seq > expected:
                    # Forward gap -- missing ticks
                    gap_size = seq - expected
                    logger.warning(
                        "Sequence gap: %s last=%d current=%d gap=%d",
                        symbol,
                        last_seq,
                        seq,
                        gap_size,
                    )
                    GAPS_DETECTED.inc(gap_size)
                    await self._record_gap(symbol, expected, seq - 1)

                elif seq < expected:
                    # Backward -- duplicate or reordered
                    OUT_OF_ORDER_TICKS.inc()
                    if seq <= last_seq:
                        DUPLICATE_TICKS.inc()
                        return  # skip already-processed

            self._last_sequences[symbol] = seq
            self._last_sequences.move_to_end(symbol)
            # Evict oldest symbols if tracking exceeds capacity
            while len(self._last_sequences) > self._max_tracked_symbols:
                self._last_sequences.popitem(last=False)

        # -- Register symbol for binary codec if needed ------------------------
        if not BinaryTickCodec.is_registered(symbol):
            BinaryTickCodec.register_symbol(symbol)

        # -- Dispatch to all three paths ---------------------------------------
        try:
            await self._dispatcher.dispatch(tick)
            TICKS_PROCESSED.labels(broker=tick.broker).inc()
            # Track per-symbol tick arrival for resubscribe watchdog
            self._last_tick_at_per_symbol[symbol] = time.monotonic()
            if self._quote_validator is not None:
                self._quote_validator.update_last_price(tick.symbol, tick.price, tick.volume)
        except Exception as exc:
            logger.error("Dispatch error for %s: %s", symbol, exc)
            await self._send_to_dlq(tick, exc)

        # Latency metric
        elapsed = time.monotonic() - start
        TICK_LATENCY.labels(broker=tick.broker).observe(elapsed)

    # -- Sequence gap handling (P0 fix) ----------------------------------------

    async def _record_gap(
        self, symbol: str, start_seq: int, end_seq: int
    ) -> None:
        """Record a sequence gap in Redis for the gap recovery service."""
        gap_size = end_seq - start_seq + 1
        gap_info = {
            "symbol": symbol,
            "start_seq": str(start_seq),
            "end_seq": str(end_seq),
            "gap_size": str(gap_size),
            "detected_at": str(now_ms()),
        }

        if self._redis is not None:
            try:
                await self._redis.xadd("gaps:detected", gap_info, maxlen=1_000)
            except Exception:
                logger.exception("Failed to record gap for %s", symbol)

        # Large gap -> trigger recovery
        if gap_size > 10:
            logger.error(
                "Large gap: %s missing %d ticks [%d-%d]",
                symbol,
                gap_size,
                start_seq,
                end_seq,
            )
            LARGE_GAPS.inc()
            task = asyncio.create_task(
                self._recover_gap_from_kafka(symbol, start_seq, end_seq)
            )
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)

    async def _recover_gap_from_kafka(
        self, symbol: str, start_seq: int, end_seq: int
    ) -> None:
        """Record a gap recovery request for the Kafka durable log.

        **Current state (2026-02-23)**: This code path is UNREACHABLE because
        all four broker adapters set ``sequence=0`` (no Indian broker SDK
        provides per-tick sequence numbers).  The sequence validation guard
        ``if seq > 0`` in ``_process_tick()`` prevents gap detection entirely.

        **What this does**: Records a gap recovery request in the Redis stream
        ``gaps:recovery_needed``.  It does NOT consume from Kafka directly.
        A future **Gap Recovery Service** would:
          1. Read these requests from the Redis stream
          2. Seek to the relevant offset in ``market-data.ticks`` Kafka topic
          3. Replay the missing ticks into the processing pipeline

        **Why keep it**: The architecture is sound -- when a broker eventually
        provides per-tick sequence numbers (or we add our own via Kafka offsets),
        this gap detection + recovery request pipeline will activate.  The Redis
        stream structure, Prometheus metrics, and large-gap alerting are all
        wired and ready.

        **Kafka's role in gap recovery**: Kafka is the durable log of ALL ticks
        (written by the dispatcher).  It serves as the replay source for missed
        ticks.  Unlike Redis streams (which have bounded retention), Kafka
        retains data per topic retention policy (default 7 days).

        P0 FIX: Prevents strategy execution on incomplete data.
        """
        try:
            logger.info(
                "Gap recovery requested: %s [%d-%d]",
                symbol,
                start_seq,
                end_seq,
            )
            if self._redis is not None:
                await self._redis.xadd(
                    "gaps:recovery_needed",
                    {
                        "symbol": symbol,
                        "start_seq": str(start_seq),
                        "end_seq": str(end_seq),
                        "requested_at": str(now_ms()),
                    },
                    maxlen=100,
                )
            GAP_RECOVERY_REQUESTS.inc()
        except Exception:
            logger.exception("Gap recovery failed for %s", symbol)
            GAP_RECOVERY_FAILURES.inc()

    # -- Instrument metadata refresh -------------------------------------------

    async def _listen_instrument_updates(self) -> None:
        """Subscribe to instruments:updated and refresh metadata cache."""
        try:
            r = await self._redis_manager.get(3)  # Cache DB
            pubsub = r.pubsub()
            await pubsub.subscribe("instruments:updated")
            async for msg in pubsub.listen():
                if self._shutdown_event.is_set():
                    break
                if msg.get("type") == "message":
                    try:
                        self._instrument_cache.refresh()
                        logger.info("Refreshed instrument metadata cache after sync")
                    except Exception:
                        logger.warning("Failed to refresh metadata cache", exc_info=True)
        except asyncio.CancelledError:
            return
        except Exception:
            logger.warning("Instrument update listener died", exc_info=True)

    # -- Dynamic symbol subscription -------------------------------------------

    async def _listen_symbol_updates(self) -> None:
        """Subscribe to ``engine:symbols_updated`` and resubscribe broker WS.

        Time gate: during market hours (09:15-15:30 IST), changes are deferred
        to ``_pending_symbol_changes``.  Applied at next pre-open or outside
        market hours.  Fyers SDK ``subscribe()`` REPLACES entire list -- safe
        only when strategies are not actively generating signals.
        """
        try:
            r = await self._redis_manager.get(2)  # Session/Engine DB
            pubsub = r.pubsub()
            await pubsub.subscribe("engine:symbols_updated")
            async for msg in pubsub.listen():
                if self._shutdown_event.is_set():
                    break
                if msg.get("type") != "message":
                    continue
                try:
                    import orjson

                    symbols: list[str] = orjson.loads(msg["data"])
                    if self._is_market_hours():
                        self._pending_symbol_changes = set(symbols)
                        logger.info(
                            "Symbol update received during market hours "
                            "-- deferred (%d symbols)",
                            len(symbols),
                        )
                    else:
                        await self._apply_symbol_update(symbols)
                except Exception:
                    logger.warning(
                        "Failed to process symbol update", exc_info=True,
                    )
        except asyncio.CancelledError:
            return
        except Exception:
            logger.warning("Symbol update listener failed", exc_info=True)

    async def _poll_active_symbols(self, interval: float = 300.0) -> None:
        """Poll ``engine:active_symbols`` every 5 minutes as pub/sub fallback.

        Catches missed pub/sub messages.  Applies the same time-gate logic:
        during market hours, changes are deferred; outside hours, applied
        immediately.
        """
        try:
            while not self._shutdown_event.is_set():
                await asyncio.sleep(interval)
                if self._shutdown_event.is_set():
                    break
                try:
                    r = await self._redis_manager.get(2)
                    active_raw = await r.get("engine:active_symbols")
                    if not active_raw:
                        continue
                    import orjson

                    canonical_symbols: list[str] = orjson.loads(active_raw)
                    current = self._subscription_manager.current_subscriptions
                    if set(canonical_symbols) == current:
                        continue  # No changes

                    if self._is_market_hours():
                        self._pending_symbol_changes = set(canonical_symbols)
                        logger.info(
                            "Fallback poll: symbol change detected during market "
                            "hours -- deferred (%d symbols)",
                            len(canonical_symbols),
                        )
                    else:
                        await self._apply_symbol_update(canonical_symbols)
                except Exception:
                    logger.warning(
                        "Fallback symbol poll failed", exc_info=True,
                    )
        except asyncio.CancelledError:
            return

    async def _apply_symbol_update(self, canonical_symbols: list[str]) -> None:
        """Apply a symbol subscription update via full broker resubscribe.

        Converts canonical symbols to Fyers format, audits the diff via
        ``SubscriptionManager``, and calls ``resubscribe_all()`` on the
        broker connection manager.
        """
        if self._broker_mgr is None:
            return

        new_set = set(canonical_symbols)

        # Audit diff
        to_add, to_remove = self._subscription_manager.compute_diff(
            new_top20=new_set, open_positions=None,
        )
        self._subscription_manager.apply_diff(to_add, to_remove)

        # Convert to Fyers format for broker subscription
        fyers_symbols = [_canonical_to_fyers(s) for s in canonical_symbols]

        # Snapshot current tick timestamps for watchdog baseline
        resubscribe_time = time.monotonic()
        self._last_tick_at_per_symbol = {}  # Reset for new set

        # Full replace via broker manager
        await self._broker_mgr.resubscribe_all(fyers_symbols)
        logger.info(
            "Applied symbol update: +%d -%d = %d total",
            len(to_add),
            len(to_remove),
            len(canonical_symbols),
        )

        # Start tick verification watchdog (30s delayed check)
        asyncio.get_event_loop().call_later(
            30.0,
            lambda: asyncio.ensure_future(
                self._check_tick_flow(set(canonical_symbols), resubscribe_time),
            ),
        )

    async def _check_tick_flow(
        self, expected_symbols: set[str], since: float,
    ) -> None:
        """Verify all expected symbols have received at least one tick.

        Called 30s after a resubscribe.  Logs WARNING for any silent symbols
        so operators can investigate feed gaps.
        """
        silent: list[str] = []
        for sym in expected_symbols:
            last_ts = self._last_tick_at_per_symbol.get(sym, 0.0)
            if last_ts < since:
                silent.append(sym)
        if silent:
            logger.warning(
                "Tick watchdog: %d/%d symbols silent 30s after resubscribe: %s",
                len(silent),
                len(expected_symbols),
                sorted(silent)[:10],  # Cap log output
            )
        else:
            logger.info(
                "Tick watchdog: all %d symbols receiving ticks after resubscribe",
                len(expected_symbols),
            )

    @staticmethod
    def _is_market_hours() -> bool:
        """Return True if current IST time is within market hours (09:15-15:30)."""
        from datetime import datetime

        from chetak_config_common.clock import IST

        now = datetime.now(IST)
        market_minutes = now.hour * 60 + now.minute
        # 09:15 = 555 minutes, 15:30 = 930 minutes
        return 555 <= market_minutes <= 930

    # -- Regime state polling ---------------------------------------------------

    async def _poll_regime_state(self, interval: float = 30.0) -> None:
        """Poll regime:state:* keys from Redis DB 2, update deviation multipliers."""
        import orjson

        try:
            while not self._shutdown_event.is_set():
                try:
                    r = await self._redis_manager.get(2)  # Session/Engine DB
                    keys = [k async for k in r.scan_iter("regime:state:*")]
                    for key in keys:
                        data = await r.get(key)
                        if data:
                            regime_data = orjson.loads(data)
                            # Key format: "regime:state:NSE:RELIANCE" or b"regime:state:..."
                            key_str = key.decode() if isinstance(key, bytes) else key
                            symbol = key_str.replace("regime:state:", "", 1)
                            regime_name = regime_data.get("regime", "low_vol_range").lower()
                            mult = _REGIME_MULTIPLIERS.get(regime_name, 1.0)
                            self.set_regime_multiplier(symbol, mult)
                except Exception:
                    logger.warning("Failed to poll regime state", exc_info=True)
                await asyncio.sleep(interval)
        except asyncio.CancelledError:
            return

    # -- Dead-letter queue -----------------------------------------------------

    async def _send_to_dlq(
        self, tick: NormalizedTick, error: Exception
    ) -> None:
        """Write a failed tick to the DLQ Redis stream."""
        if self._redis is None:
            return
        try:
            await self._redis.xadd(
                "tick:dlq",
                {
                    "symbol": tick.symbol,
                    "broker": tick.broker,
                    "error": str(error)[:500],
                    "ts": str(tick.timestamp),
                },
                maxlen=10_000,
            )
            DLQ_WRITES.inc()
        except Exception:
            logger.exception("DLQ write failed")

    # -- Graceful shutdown (P0 fix) --------------------------------------------

    def request_shutdown(self) -> None:
        """Signal the processor to begin graceful shutdown."""
        self._shutdown_event.set()

    async def shutdown(self) -> None:
        """Graceful shutdown with per-component timeouts.

        P0 FIX: Each component has a separate timeout to prevent cascading
        failures.  Data-loss events are tracked via Prometheus.
        """
        logger.info("Shutdown initiated")
        self._shutdown_event.set()
        shutdown_start = time.monotonic()
        errors: list[str] = []

        # 0. Cancel background tasks (gap recovery etc.)
        for task in self._background_tasks:
            task.cancel()
        self._background_tasks.clear()

        # 0a. Stop IdentityService refresh loop
        if self._identity_service is not None:
            try:
                await self._identity_service.stop()
                logger.info("  IdentityService stopped")
            except Exception:
                logger.warning("  IdentityService stop failed", exc_info=True)

        # 1. Stop broker WebSockets (5 s)
        logger.info("1/5: Stopping broker connections...")
        if self._broker_mgr is not None:
            try:
                await asyncio.wait_for(self._broker_mgr.stop(), timeout=5)
                logger.info("  Broker connections stopped")
            except TimeoutError:
                errors.append("broker_timeout")
                logger.error("  Broker stop timed out")

        # 2. Drain dispatcher queues (Redis 15 s, Kafka 60 s)
        logger.info("2/5: Draining dispatcher queues...")
        if self._dispatcher is not None:
            try:
                await self._dispatcher.shutdown()
                logger.info("  Dispatcher drained")
            except Exception as exc:
                errors.append(f"dispatcher_error: {exc}")
                logger.exception("  Dispatcher shutdown error")

            # Track potential data loss
            redis_remaining = self._dispatcher.redis_queue_size
            kafka_remaining = self._dispatcher.kafka_queue_size
            if redis_remaining > 0:
                SHUTDOWN_DATA_LOSS.labels(component="redis").inc(redis_remaining)
                errors.append(f"redis_data_loss: {redis_remaining}")
            if kafka_remaining > 0:
                SHUTDOWN_DATA_LOSS.labels(component="kafka").inc(kafka_remaining)
                errors.append(f"kafka_data_loss: {kafka_remaining}")

        # 3. Stop gRPC server (10 s grace)
        logger.info("3/5: Stopping gRPC server...")
        if self._grpc_server is not None:
            try:
                await asyncio.wait_for(
                    self._grpc_server.stop(grace=10), timeout=15
                )
                logger.info("  gRPC server stopped")
            except TimeoutError:
                errors.append("grpc_timeout")
                logger.error("  gRPC stop timed out")

        # 4. Close Redis connections (5 s)
        logger.info("4/5: Closing Redis connections...")
        try:
            await asyncio.wait_for(self._redis_manager.close_all(), timeout=5)
            logger.info("  Redis closed")
        except TimeoutError:
            errors.append("redis_close_timeout")

        # 5. Report
        elapsed = time.monotonic() - shutdown_start
        if errors:
            logger.error(
                "Shutdown completed with %d errors in %.1f s: %s",
                len(errors),
                elapsed,
                errors,
            )
            SHUTDOWN_ERRORS.inc(len(errors))
            if any("data_loss" in e for e in errors):
                CRITICAL_ALERTS.labels(alert_type="shutdown_data_loss").inc()
        else:
            logger.info("Graceful shutdown complete in %.1f s", elapsed)
