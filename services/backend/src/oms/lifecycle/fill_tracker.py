"""Track order fills, compute average price, measure slippage.

Publishes fill events to:
- Redis pub/sub ``orders:fill`` for Strategy Engine (Pod 6) real-time updates
- Kafka ``order-events`` topic for audit trail / analytics
- DB ``fills`` table for persistence
"""
from __future__ import annotations

import logging
import time
from decimal import Decimal
from typing import Any

import orjson

from chetak_analytics_common.fill_math import slippage_bps, weighted_avg_price
from chetak_events import EventPublisher, OrderFilledEvent

from ..models import FillRecord, ManagedOrder
from ..monitoring.fill_quality import FillQualityScorer

logger = logging.getLogger(__name__)


class FillTracker:
    """Records fills, computes execution metrics, and publishes events.

    Dependencies (db_pool, kafka, redis) are injected via ``configure()``.
    Works without infrastructure for unit tests and paper mode.
    """

    def __init__(self) -> None:
        self._db_pool: Any | None = None  # asyncpg pool
        self._kafka: Any | None = None  # KafkaClient
        self._redis: Any | None = None  # Redis (async, DB 5 = OMS)
        self._event_publisher: EventPublisher | None = None

        # In-memory fill storage (keyed by order_id)
        self._fills: dict[str, list[FillRecord]] = {}

        # Broker fill ID dedup (prevents processing duplicate fill messages)
        self._seen_broker_fill_ids: set[str] = set()

        # Fill quality scoring (E2)
        self._fill_quality_scorer = FillQualityScorer()

    def configure(
        self,
        db_pool: Any | None = None,
        kafka_client: Any | None = None,
        redis_client: Any | None = None,
        event_publisher: EventPublisher | None = None,
    ) -> None:
        """Inject infrastructure dependencies."""
        self._db_pool = db_pool
        self._kafka = kafka_client
        self._redis = redis_client
        self._event_publisher = event_publisher

    def reset_daily(self) -> None:
        """Clear daily in-memory fill state to prevent unbounded growth.

        Called by pre_market phase or at the start of each trading day.
        DB-persisted fills are unaffected.
        """
        prev_fills = len(self._fills)
        prev_dedup = len(self._seen_broker_fill_ids)
        self._fills.clear()
        self._seen_broker_fill_ids.clear()
        self._fill_quality_scorer = FillQualityScorer()
        logger.info(
            "FillTracker daily reset: cleared %d orders, %d broker_fill_ids",
            prev_fills, prev_dedup,
        )

    # ── Core fill recording ───────────────────────────────────────────

    async def record_fill(
        self,
        order_id: str,
        fill_qty: int,
        fill_price: float | Decimal,
        broker_fill_id: str = "",
        fees: float | Decimal = 0.0,
        managed_order: ManagedOrder | None = None,
    ) -> FillRecord:
        """Record a fill event for an order.

        1. Create FillRecord
        2. Update order state (partial → filled)
        3. Compute avg fill price + slippage
        4. Persist to DB
        5. Publish to Redis ``orders:fill``
        6. Publish to Kafka ``order-events``
        """
        # Validate fill quantity
        if fill_qty <= 0:
            logger.error(
                "Fill rejected: non-positive qty=%d for order=%s",
                fill_qty, order_id,
            )
            return FillRecord(
                order_id=order_id, fill_price=Decimal("0"),
                fill_qty=0, timestamp=int(time.time() * 1000),
            )

        # Broker fill ID dedup — reject duplicate fill messages
        if broker_fill_id and broker_fill_id in self._seen_broker_fill_ids:
            logger.warning(
                "Duplicate broker_fill_id=%s for order=%s — ignoring",
                broker_fill_id, order_id,
            )
            return FillRecord(
                order_id=order_id, fill_price=Decimal("0"),
                fill_qty=0, timestamp=int(time.time() * 1000),
            )
        if broker_fill_id:
            self._seen_broker_fill_ids.add(broker_fill_id)

        # Overfill guard — reject if total fills would exceed ordered quantity (M-05)
        if managed_order:
            existing_filled = sum(f.fill_qty for f in self._fills.get(order_id, []))
            if existing_filled + fill_qty > managed_order.request.quantity:
                logger.error(
                    "OVERFILL REJECTED: order=%s existing=%d + new=%d > ordered=%d",
                    order_id, existing_filled, fill_qty,
                    managed_order.request.quantity,
                )
                return FillRecord(
                    order_id=order_id, fill_price=Decimal("0"),
                    fill_qty=0, timestamp=int(time.time() * 1000),
                )

        # Ensure Decimal at system boundary (accepts both float and Decimal)
        d_fill_price = fill_price if isinstance(fill_price, Decimal) else Decimal(str(fill_price))
        d_fees = fees if isinstance(fees, Decimal) else Decimal(str(fees))

        ts = int(time.time() * 1000)
        record = FillRecord(
            order_id=order_id,
            fill_price=d_fill_price,
            fill_qty=fill_qty,
            timestamp=ts,
            broker_fill_id=broker_fill_id,
            fees=d_fees,
        )

        # Store in memory
        self._fills.setdefault(order_id, []).append(record)

        # Compute aggregates using shared fill math (Decimal arithmetic)
        fills = self._fills[order_id]
        avg_price = weighted_avg_price(
            [(f.fill_price, f.fill_qty) for f in fills]
        )
        total_qty = sum(f.fill_qty for f in fills)
        total_fees = sum(f.fees for f in fills)

        # Compute slippage if we have the managed order (request.price is already Decimal)
        expected_price = managed_order.request.price if managed_order else Decimal("0")
        is_buy = True
        if managed_order and hasattr(managed_order.request, "side"):
            side_val = getattr(managed_order.request.side, "value", str(managed_order.request.side))
            is_buy = str(side_val).lower() == "buy"

        slip_bps = slippage_bps(avg_price, expected_price, is_buy=is_buy)

        logger.info(
            "Fill recorded: order=%s qty=%d price=%s avg=%s total_qty=%d slippage=%sbps fees=%s",
            order_id,
            fill_qty,
            d_fill_price,
            avg_price,
            total_qty,
            slip_bps,
            total_fees,
        )

        # Record fill quality (E2: Fill Quality Scorer)
        broker_id = getattr(managed_order, "broker_id", "") if managed_order else ""
        if not broker_id and managed_order:
            broker_id = getattr(managed_order.request, "broker_id", "") or ""
        symbol = managed_order.request.symbol if managed_order else ""
        fill_latency_ms = 0.0
        if managed_order and managed_order.latency_waterfall:
            t_submit = managed_order.latency_waterfall.get("oms_received", 0)
            if t_submit > 0:
                fill_latency_ms = float(ts - t_submit)
        self._fill_quality_scorer.record_fill(
            broker_id=broker_id,
            symbol=symbol,
            slippage_bps=slip_bps,
            latency_ms=fill_latency_ms,
            was_filled=True,
        )

        # ── Event payload (Decimal→str for exact precision at SEBI audit boundary) ──
        # Built BEFORE _persist_fill so the outbox rows contain full context
        # for channel handlers (strategy_id, symbol, side needed by engine).
        event = {
            "event": "order_fill",
            "order_id": order_id,
            "fill_qty": fill_qty,
            "fill_price": str(d_fill_price),
            "avg_fill_price": str(round(avg_price, 4)),
            "total_filled_qty": total_qty,
            "slippage_bps": float(round(slip_bps, 2)),
            "fees": str(d_fees),
            "broker_fill_id": broker_fill_id,
            "timestamp": ts,
        }

        # Strategy ID for routing (if we have the order)
        if managed_order:
            event["strategy_id"] = managed_order.request.strategy_id
            event["symbol"] = managed_order.request.symbol
            event["side"] = managed_order.request.side.value
            event["requested_quantity"] = managed_order.request.quantity

        # ── DB persistence (includes outbox rows in same transaction) ──
        await self._persist_fill(record, avg_price, total_qty, slip_bps, event)

        # ── Redis pub/sub ─────────────────────────────────────────────
        await self._publish_redis(event)

        # ── Kafka ─────────────────────────────────────────────────────
        await self._publish_kafka(event, order_id)

        # ── Event Sourcing (fire-and-forget) ─────────────────────────
        await self._publish_fill_event(event, order_id)

        return record

    # ── DB persistence ────────────────────────────────────────────────

    async def _persist_fill(
        self,
        record: FillRecord,
        avg_price: Decimal,
        total_qty: int,
        slippage_bps: Decimal,
        event_data: dict | None = None,
    ) -> None:
        if self._db_pool is None:
            return
        try:
            # Extract context from event_data for fill record
            strategy_id = (event_data or {}).get("strategy_id", "")
            symbol = (event_data or {}).get("symbol", "")
            side = (event_data or {}).get("side", "")
            broker = ""  # Live fills come from broker adapter

            async with self._db_pool.acquire() as conn:
                # Wrap both operations in a single transaction to guarantee
                # atomicity -- either the fill AND the order update succeed
                # together, or neither is committed.
                async with conn.transaction():
                    # Lock the order row to prevent concurrent fill races
                    await conn.fetchrow(
                        "SELECT id FROM orders WHERE order_id = $1 FOR UPDATE",
                        record.order_id,
                    )

                    # Generate fill_id from broker_fill_id or order_id + timestamp
                    fill_id = record.broker_fill_id or f"{record.order_id}-{record.timestamp}"

                    # Insert fill record (ON CONFLICT for idempotency)
                    await conn.execute(
                        """
                        INSERT INTO fills (
                            fill_id, order_id, strategy_id, symbol, side,
                            quantity, fill_price_paisa, fees_paisa, broker,
                            timestamp, fill_source
                        ) VALUES (
                            $1, $2, $3, $4, $5, $6, $7, $8, $9,
                            NOW(), 'LIVE'
                        )
                        ON CONFLICT (fill_id) DO NOTHING
                        """,
                        fill_id,
                        record.order_id,
                        strategy_id,
                        symbol,
                        side,
                        record.fill_qty,
                        int(record.fill_price * Decimal("100")),  # convert to paisa
                        int(record.fees * Decimal("100")),
                        broker,
                    )

                    # Update order: avg_fill_price, filled_quantity
                    await conn.execute(
                        """
                        UPDATE orders
                        SET filled_quantity = $1,
                            avg_fill_price_paisa = $2,
                            updated_at = NOW()
                        WHERE order_id = $3
                        """,
                        total_qty,
                        int(avg_price * Decimal("100")),
                        record.order_id,
                    )

                    # Insert outbox rows for at-least-once delivery (P0-2)
                    # Uses full event_data so channel handlers have strategy_id,
                    # symbol, side for routing (falls back to minimal record data).
                    outbox_payload = orjson.dumps(event_data if event_data else {
                        "event": "order_fill",
                        "order_id": record.order_id,
                        "fill_qty": record.fill_qty,
                        "fill_price": str(record.fill_price),
                        "fees": str(record.fees),
                        "broker_fill_id": record.broker_fill_id,
                        "timestamp": record.timestamp,
                    }).decode()
                    for channel in ("redis", "kafka", "event_publisher"):
                        await conn.execute(
                            """
                            INSERT INTO fills_outbox (channel, payload)
                            VALUES ($1, $2)
                            """,
                            channel,
                            outbox_payload,
                        )
        except Exception:
            logger.exception("DB error persisting fill for order %s", record.order_id)

    # ── Redis publishing ──────────────────────────────────────────────

    async def _publish_redis(self, event: dict) -> None:
        if self._redis is None:
            return
        try:
            await self._redis.publish("orders:fill", orjson.dumps(event))
        except Exception:
            logger.exception("Redis publish error for fill")

    # ── Kafka publishing ──────────────────────────────────────────────

    async def _publish_kafka(self, event: dict, key: str) -> None:
        if self._kafka is None:
            return
        try:
            await self._kafka.publish("order-events", event, key=key)
        except Exception:
            logger.exception("Kafka publish error for fill")

    # ── Event Sourcing ─────────────────────────────────────────────────

    async def _publish_fill_event(self, event_data: dict, order_id: str) -> None:
        """Fire-and-forget OrderFilledEvent to Kafka. Never blocks the fill path."""
        if self._event_publisher is None:
            return
        try:
            total_filled = event_data.get("total_filled_qty", 0)
            requested_qty = event_data.get("requested_quantity", total_filled)
            fill_event = OrderFilledEvent(
                event_id="",
                timestamp=0,
                order_id=order_id,
                symbol=event_data.get("symbol", ""),
                user_id="",
                side=event_data.get("side", ""),
                fill_quantity=float(event_data.get("fill_qty", 0)),
                fill_price=float(event_data.get("fill_price", 0)),
                fill_id=event_data.get("broker_fill_id", ""),
                is_partial=total_filled < requested_qty,
                remaining_quantity=float(max(0, requested_qty - total_filled)),
            )
            await self._event_publisher.publish(fill_event)
        except Exception:
            logger.warning("Fill event publish failed (graceful degradation)", exc_info=True)

    # ── Queries ───────────────────────────────────────────────────────

    @property
    def fill_quality_scorer(self) -> FillQualityScorer:
        """Access the fill quality scorer for degradation checks."""
        return self._fill_quality_scorer

    def get_fills(self, order_id: str) -> list[FillRecord]:
        return self._fills.get(order_id, [])

    def total_fill_count(self) -> int:
        return sum(len(f) for f in self._fills.values())
