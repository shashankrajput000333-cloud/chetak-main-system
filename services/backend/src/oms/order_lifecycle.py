"""Order lifecycle state machine.

States: new -> submitted -> partial -> filled -> cancelled -> rejected
Tracks order state transitions and publishes events to Kafka.
"""

from __future__ import annotations

import logging
from enum import Enum

logger = logging.getLogger(__name__)


class OrderState(Enum):
    NEW = "new"
    SUBMITTED = "submitted"
    PARTIAL = "partial"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class OrderLifecycle:
    """Manages order state transitions."""

    VALID_TRANSITIONS = {
        OrderState.NEW: {OrderState.SUBMITTED, OrderState.REJECTED},
        OrderState.SUBMITTED: {OrderState.PARTIAL, OrderState.FILLED, OrderState.CANCELLED, OrderState.REJECTED},
        OrderState.PARTIAL: {OrderState.FILLED, OrderState.CANCELLED},
    }

    async def transition(self, order_id: str, from_state: OrderState, to_state: OrderState) -> bool:
        """Transition order to new state. Returns True if valid transition."""
        valid = self.VALID_TRANSITIONS.get(from_state, set())
        if to_state not in valid:
            logger.warning("Invalid transition: %s -> %s for order %s", from_state, to_state, order_id)
            return False
        # TODO: Phase 4 -- update DB, publish to Kafka order.events
        logger.info("Order %s: %s -> %s", order_id, from_state.value, to_state.value)
        return True
