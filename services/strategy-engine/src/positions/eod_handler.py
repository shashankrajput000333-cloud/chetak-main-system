"""EOD (End of Day) square-off handler.

At 15:15 IST:
1. Cancel all pending orders via Redis cancel channel
2. Close all open MIS positions at market
3. Clean up session state (reset daily counters)
4. Publish summary to Kafka and Redis

This runs as an asyncio task inside the Strategy Execution Engine.
Consolidates the former ``EODManager`` and ``EODHandler`` into a single class.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from datetime import time as dt_time

from ..models import OrderRequest, OrderSide, OrderType

logger = logging.getLogger(__name__)

# IST = UTC + 5:30
IST = timezone(timedelta(hours=5, minutes=30))

# EOD square-off time: 15:15 IST (15 minutes before market close)
EOD_TIME = dt_time(15, 15, 0)

# Pre-market start
MARKET_OPEN = dt_time(9, 15, 0)


def _ist_now() -> datetime:
    """Current time in IST."""
    return datetime.now(IST)


def _time_until_eod() -> float:
    """Seconds until 15:15 IST today. Negative if already past."""
    now = _ist_now()
    eod_today = now.replace(hour=EOD_TIME.hour, minute=EOD_TIME.minute, second=0, microsecond=0)
    return (eod_today - now).total_seconds()


class EODHandler:
    """Manages end-of-day position square-off and session cleanup.

    Usage::

        eod = EODHandler()
        # In engine run loop:
        asyncio.create_task(eod.schedule(engine))
    """

    def __init__(self) -> None:
        self._squared_off_today: bool = False
        self._cancel_event = asyncio.Event()

    async def schedule(self, engine) -> None:
        """Wait until 15:15 IST and trigger square-off.

        Re-runs daily. Call as ``asyncio.create_task(eod.schedule(engine))``.
        """
        while not self._cancel_event.is_set():
            wait = _time_until_eod()

            if wait < 0:
                # Already past 15:15 today -- wait until next day
                wait += 86400  # 24 hours
                self._squared_off_today = False

            if wait > 0:
                logger.info("EOD square-off scheduled in %.0f seconds", wait)
                try:
                    await asyncio.wait_for(self._cancel_event.wait(), timeout=wait)
                    break  # cancelled
                except TimeoutError:
                    pass  # timer expired -- proceed

            if not self._squared_off_today:
                await self.execute_squareoff(engine)
                self._squared_off_today = True

            # Sleep 1 minute then re-check (handles clock drift)
            await asyncio.sleep(60)

    async def execute_squareoff(self, engine) -> dict:
        """Execute the EOD square-off: cancel pending, close all positions, cleanup.

        Returns summary dict with counts of cancelled/closed.
        """
        now = _ist_now()
        logger.warning(
            "===== EOD SQUARE-OFF TRIGGERED at %s IST =====",
            now.strftime("%H:%M:%S"),
        )

        cancelled_count = 0
        published_count = 0
        errors = 0

        # Step 0: Cancel pending (unfilled) orders via OMS cancel channel
        cancelled_count = await self._cancel_pending_orders(engine)

        # Step 1: Close all open positions
        # NOTE: published_count tracks orders SUBMITTED to OMS, not confirmed fills.
        # Actual fill confirmation arrives asynchronously via fill_processing.
        # Positions may remain open if OMS rejects or partially fills.
        for sid, pm in list(engine._position_managers.items()):
            for pos in pm.open_positions:
                if pos.current_qty == 0:
                    continue

                exit_side = OrderSide.SELL if pos.side == OrderSide.BUY else OrderSide.BUY
                price = pos.last_price if pos.last_price > 0 else pos.avg_entry_price
                order = OrderRequest(
                    strategy_id=sid,
                    symbol=pos.symbol,
                    side=exit_side,
                    quantity=abs(pos.current_qty),
                    price=price,
                    order_type=OrderType.MARKET,
                    tag="eod_squareoff",
                )
                try:
                    published = await engine.publish_order(order)
                    if published:
                        published_count += 1
                        logger.info(
                            "EOD close published: %s %s qty=%d @ %.2f (strategy=%s)",
                            pos.symbol, exit_side.value, abs(pos.current_qty), price, sid,
                        )
                    else:
                        errors += 1
                        logger.warning("EOD close rejected by risk: %s", pos.symbol)
                except Exception:
                    errors += 1
                    logger.exception("EOD close error: %s", pos.symbol)

        # Step 2: Session cleanup -- reset daily counters
        self._cleanup_session(engine)

        # Check for remaining open positions after publishing close orders
        remaining_open = sum(
            1 for _, pm in engine._position_managers.items()
            for pos in pm.open_positions if pos.current_qty != 0
        )
        if remaining_open > 0 and published_count > 0:
            logger.warning(
                "EOD: %d close orders published but %d positions still open "
                "(fills arrive asynchronously — monitor fill_processing for confirmation)",
                published_count, remaining_open,
            )

        summary = {
            "event": "eod_squareoff",
            "timestamp": int(now.timestamp() * 1000),
            "cancelled_orders": cancelled_count,
            "close_orders_published": published_count,
            "errors": errors,
            "positions_still_open": remaining_open,
        }
        logger.warning(
            "EOD square-off complete: cancelled=%d close_published=%d errors=%d remaining_open=%d",
            cancelled_count, published_count, errors, remaining_open,
        )
        return summary

    async def _cancel_pending_orders(self, engine) -> int:
        """Cancel all pending orders via Redis cancel channel.

        Publishes a ``cancel_all`` message to the ``orders:cancel`` Redis
        channel.  The OMS (Pod 5) listens on this channel and cancels all
        pending orders for each strategy.

        Returns count of cancel requests sent.
        """
        import orjson

        publisher = engine._order_publisher
        if publisher is None or publisher._redis is None:
            logger.warning("EOD: cannot cancel pending orders -- publisher not connected")
            return 0

        cancelled = 0
        cancel_channel = "orders:cancel"

        for sid in list(engine._strategy_configs.keys()):
            try:
                payload = orjson.dumps({
                    "action": "cancel_all",
                    "strategy_id": sid,
                    "reason": "eod_squareoff",
                    "timestamp": int(_ist_now().timestamp() * 1000),
                })
                await publisher._redis.publish(cancel_channel, payload)
                cancelled += 1
                logger.info("EOD cancel request sent for %s", sid)
            except Exception:
                logger.exception("EOD: failed to cancel orders for %s", sid)

        if cancelled > 0:
            logger.info("EOD: sent cancel_all for %d strategies — waiting for ack", cancelled)
            # Listen for cancel acks from OMS (best-effort, 5s timeout)
            try:
                await self._wait_for_cancel_acks(publisher._redis, cancelled)
            except Exception:
                logger.warning("EOD: cancel ack listener failed — cancels may still be processing")
        return cancelled

    @staticmethod
    async def _wait_for_cancel_acks(redis_client, expected_count: int) -> None:
        """Wait for cancel ack messages from OMS on orders:cancel_ack channel.

        Overall 10-second timeout. Best-effort — does not block EOD if OMS is slow.
        """
        pubsub = redis_client.pubsub()
        await pubsub.subscribe("orders:cancel_ack")
        received = 0
        total_cancelled = 0
        total_failed = 0

        async def _listen() -> None:
            nonlocal received, total_cancelled, total_failed
            import orjson as _orjson
            async for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                data = _orjson.loads(message["data"])
                if data.get("action") == "cancel_ack":
                    received += 1
                    total_cancelled += data.get("cancelled", 0)
                    total_failed += data.get("failed", 0)
                    logger.info(
                        "EOD cancel ack: strategy=%s cancelled=%d failed=%d",
                        data.get("strategy_id", "?"),
                        data.get("cancelled", 0),
                        data.get("failed", 0),
                    )
                    if received >= expected_count:
                        break

        try:
            await asyncio.wait_for(_listen(), timeout=10.0)
            logger.info(
                "EOD cancel acks complete: %d/%d received (cancelled=%d failed=%d)",
                received, expected_count, total_cancelled, total_failed,
            )
        except TimeoutError:
            logger.warning(
                "EOD cancel ack timeout (10s): received %d/%d acks (cancelled=%d failed=%d)",
                received, expected_count, total_cancelled, total_failed,
            )
        finally:
            await pubsub.unsubscribe("orders:cancel_ack")
            await pubsub.aclose()

    @staticmethod
    def _cleanup_session(engine) -> None:
        """Archive positions, reset daily counters."""
        engine.portfolio.reset_daily()
        logger.info("EOD session cleanup complete: daily counters reset")

    def cancel(self) -> None:
        """Cancel the EOD schedule (called on engine shutdown)."""
        self._cancel_event.set()

    def reset_daily(self) -> None:
        """Reset for next trading day.

        Without this, _squared_off_today stays True and no squareoff will fire
        on subsequent trading days.
        """
        self._squared_off_today = False
        logger.info("EODHandler reset for new trading day")

    @staticmethod
    def is_market_hours() -> bool:
        """Check if current time is within Indian market hours."""
        now = _ist_now().time()
        return MARKET_OPEN <= now <= EOD_TIME

    @staticmethod
    def is_past_eod() -> bool:
        """Check if current time is past 15:15 IST."""
        return _ist_now().time() >= EOD_TIME
