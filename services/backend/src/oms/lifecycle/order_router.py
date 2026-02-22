"""Smart order routing to broker APIs.

Routes orders to the best broker based on:
1. Strategy preference (broker_id hint from OrderRequest)
2. Broker health (connection status, recent error rate)
3. Latency (rolling average fill latency)
4. Cost (brokerage charges)
5. Capacity (rate limit headroom)

Uses the EXECUTION_REGISTRY to look up broker adapters at runtime -- no
hardcoded broker logic in this module (Open/Closed principle).
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field

from ..execution.base import (
    BrokerExecutionBase,
    BrokerOrderAck,
    EXECUTION_REGISTRY,
    get_execution_adapter,
)
from ..models import ManagedOrder, OrderStatus
from ..symbols.mapper import CanonicalSymbolMapper

logger = logging.getLogger(__name__)

__all__ = ["OrderRouter", "BrokerHealth"]


# ---------------------------------------------------------------------------
# Broker health tracking
# ---------------------------------------------------------------------------

@dataclass
class BrokerHealth:
    """Tracks per-broker health metrics for smart routing."""

    broker_name: str
    is_connected: bool = False
    total_orders: int = 0
    successful_orders: int = 0
    failed_orders: int = 0
    total_latency_ms: float = 0.0
    last_error: str = ""
    last_error_time: float = 0.0
    rate_limit_remaining: int = 100
    brokerage_bps: float = 20.0  # basis points cost

    @property
    def error_rate(self) -> float:
        if self.total_orders == 0:
            return 0.0
        return self.failed_orders / self.total_orders

    @property
    def avg_latency_ms(self) -> float:
        if self.successful_orders == 0:
            return float("inf")
        return self.total_latency_ms / self.successful_orders

    @property
    def score(self) -> float:
        """Higher is better. Combines health, latency, cost, capacity."""
        if not self.is_connected:
            return -1.0
        # Penalise high error rate (0-1 range, lower is better)
        error_penalty = 1.0 - min(self.error_rate * 5, 1.0)
        # Penalise high latency (normalise to 0-1, lower latency is better)
        latency_score = max(0.0, 1.0 - (self.avg_latency_ms / 2000.0))
        # Penalise high cost
        cost_score = max(0.0, 1.0 - (self.brokerage_bps / 100.0))
        # Reward rate limit headroom
        capacity_score = min(self.rate_limit_remaining / 100.0, 1.0)
        return (
            error_penalty * 0.40
            + latency_score * 0.30
            + cost_score * 0.15
            + capacity_score * 0.15
        )


# ---------------------------------------------------------------------------
# Order Router
# ---------------------------------------------------------------------------

_MAX_RETRIES = 3
_RETRY_BASE_DELAY = 0.5  # seconds


class OrderRouter:
    """Routes orders to the optimal broker API with retry and fallback."""

    def __init__(self, symbol_mapper: CanonicalSymbolMapper | None = None) -> None:
        self._adapters: dict[str, BrokerExecutionBase] = {}
        self._health: dict[str, BrokerHealth] = {}
        self._symbol_mapper = symbol_mapper

    # -- Lifecycle -----------------------------------------------------------

    async def initialize_broker(
        self, broker_name: str, credentials: dict[str, str], brokerage_bps: float = 20.0
    ) -> None:
        """Initialize and register a broker adapter instance."""
        cls = get_execution_adapter(broker_name)
        adapter = cls()
        await adapter.initialize(credentials)
        self._adapters[broker_name] = adapter
        self._health[broker_name] = BrokerHealth(
            broker_name=broker_name,
            is_connected=True,
            brokerage_bps=brokerage_bps,
        )
        logger.info("Broker adapter ready: %s", broker_name)

    async def shutdown(self) -> None:
        """Shutdown all broker adapters."""
        for name, adapter in self._adapters.items():
            try:
                await adapter.shutdown()
            except Exception:
                logger.exception("Error shutting down adapter: %s", name)
        self._adapters.clear()
        self._health.clear()

    # -- Routing -------------------------------------------------------------

    def _select_broker(self, preferred: str = "") -> str | None:
        """Select the best broker based on preference + health score."""
        # If a preferred broker is given and healthy, use it
        if preferred and preferred in self._health:
            h = self._health[preferred]
            if h.is_connected and h.error_rate < 0.5:
                return preferred

        # Rank by score
        candidates = [
            (name, h.score)
            for name, h in self._health.items()
            if h.is_connected and h.score > 0
        ]
        if not candidates:
            return None
        candidates.sort(key=lambda x: x[1], reverse=True)
        return candidates[0][0]

    async def route_order(self, order: ManagedOrder) -> BrokerOrderAck:
        """Select best broker and submit order with retry + fallback.

        Args:
            order: ManagedOrder with request data.

        Returns:
            BrokerOrderAck from the broker.
        """
        preferred = order.request.broker_id if order.request.broker_id else ""
        tried_brokers: set[str] = set()
        last_ack = BrokerOrderAck(broker_order_id="", status="rejected", message="no brokers available")

        for attempt in range(1, _MAX_RETRIES + 1):
            broker_name = self._select_broker(preferred if attempt == 1 else "")

            # Skip already-failed brokers on fallback
            if broker_name in tried_brokers:
                # Find next best that hasn't been tried
                candidates = [
                    (n, h.score) for n, h in self._health.items()
                    if h.is_connected and n not in tried_brokers
                ]
                candidates.sort(key=lambda x: x[1], reverse=True)
                broker_name = candidates[0][0] if candidates else None

            if broker_name is None:
                logger.error("No healthy brokers available (attempt %d/%d)", attempt, _MAX_RETRIES)
                break

            tried_brokers.add(broker_name)
            adapter = self._adapters[broker_name]
            health = self._health[broker_name]
            start = time.monotonic()
            
            # Map symbol to broker token via zero-latency L1 Cache
            if self._symbol_mapper:
                order.broker_symbol = self._symbol_mapper.get_broker_symbol(
                    order.request.symbol, broker_name
                )
            else:
                order.broker_symbol = order.request.symbol

            try:
                ack = await adapter.place_order(order)
                elapsed_ms = (time.monotonic() - start) * 1000
                health.total_orders += 1

                if ack.status == "accepted":
                    health.successful_orders += 1
                    health.total_latency_ms += elapsed_ms
                    order.broker_order_id = ack.broker_order_id
                    order.status = OrderStatus.SUBMITTED
                    order.submitted_at = int(time.time() * 1000)
                    logger.info(
                        "Order routed: %s -> %s (broker_id=%s, %.0fms)",
                        order.order_id,
                        broker_name,
                        ack.broker_order_id,
                        elapsed_ms,
                    )
                    return ack

                # Rejected by broker
                health.failed_orders += 1
                health.last_error = ack.message
                health.last_error_time = time.time()
                last_ack = ack
                logger.warning(
                    "Broker %s rejected order %s: %s (attempt %d)",
                    broker_name, order.order_id, ack.message, attempt,
                )

            except Exception as exc:
                elapsed_ms = (time.monotonic() - start) * 1000
                health.total_orders += 1
                health.failed_orders += 1
                health.last_error = str(exc)
                health.last_error_time = time.time()
                logger.exception("Broker %s error (attempt %d)", broker_name, attempt)
                last_ack = BrokerOrderAck(broker_order_id="", status="rejected", message=str(exc))

            # Exponential backoff before retry
            if attempt < _MAX_RETRIES:
                delay = _RETRY_BASE_DELAY * (2 ** (attempt - 1))
                await asyncio.sleep(delay)

        # All retries exhausted
        order.status = OrderStatus.REJECTED
        order.rejection_reason = last_ack.message
        logger.error("Order %s REJECTED after %d attempts: %s", order.order_id, _MAX_RETRIES, last_ack.message)
        return last_ack

    async def cancel_broker_order(self, broker_name: str, broker_order_id: str) -> bool:
        """Cancel an order on a specific broker."""
        adapter = self._adapters.get(broker_name)
        if not adapter:
            logger.error("Cannot cancel: adapter '%s' not found", broker_name)
            return False
        try:
            return await adapter.cancel_order(broker_order_id)
        except Exception:
            logger.exception("Cancel error on %s for %s", broker_name, broker_order_id)
            return False

    # -- Queries -------------------------------------------------------------

    def get_health(self, broker_name: str) -> BrokerHealth | None:
        return self._health.get(broker_name)

    def all_health(self) -> dict[str, BrokerHealth]:
        return dict(self._health)

    @property
    def connected_brokers(self) -> list[str]:
        return [n for n, h in self._health.items() if h.is_connected]

    async def get_broker_positions(self, broker_name: str) -> list:
        """Fetch positions from a specific broker adapter."""
        adapter = self._adapters.get(broker_name)
        if not adapter:
            return []
        try:
            return await adapter.get_positions()
        except Exception:
            logger.exception("Failed to fetch positions from %s", broker_name)
            return []

    async def get_broker_order_status(self, broker_name: str, broker_order_id: str) -> str | None:
        """Fetch order status from a specific broker adapter."""
        adapter = self._adapters.get(broker_name)
        if not adapter:
            return None
        try:
            return await adapter.get_order_status(broker_order_id)
        except Exception:
            logger.exception("Failed to fetch order status from %s", broker_name)
            return None
