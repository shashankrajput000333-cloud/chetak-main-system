from __future__ import annotations

import asyncio
import logging
from typing import Any

from src.protocols import Event, Tier

logger = logging.getLogger(__name__)

# -- Tier classification ---------------------------------------------------

_TIER_MAP: dict[str, str] = {
    # RICH — high-value trading events
    "signal": Tier.RICH,
    "fill": Tier.RICH,
    "rejection": Tier.RICH,
    "kill_switch": Tier.RICH,
    "strategy_halt": Tier.RICH,
    "strategy_resume": Tier.RICH,
    "regime_change": Tier.RICH,
    "ml_decision": Tier.RICH,
    "ml_retrain": Tier.RICH,
    "anomaly": Tier.RICH,
    "drift": Tier.RICH,
    "pnl_update": Tier.RICH,
    "portfolio": Tier.RICH,
    "strategy_board": Tier.RICH,
    "risk_summary": Tier.RICH,
    "otr_alert": Tier.RICH,
    "margin_alert": Tier.RICH,
    "daily_loss_alert": Tier.RICH,
    "correlation_alert": Tier.RICH,
    "heartbeat_lost": Tier.RICH,
    "error": Tier.RICH,
    # MINIMAL — low-value / housekeeping
    "heartbeat": Tier.MINIMAL,
    "connection_status": Tier.MINIMAL,
    "token_refresh": Tier.MINIMAL,
    "instruments_updated": Tier.MINIMAL,
    "config_update": Tier.MINIMAL,
    "system_health": Tier.MINIMAL,
}

# -- Telegram dispatch classification -------------------------------------

TELEGRAM_DISPATCH: dict[str, str] = {
    "kill_switch": "immediate",
    "error": "immediate",
    "heartbeat_lost": "immediate",
    "daily_loss_alert": "immediate",
    "otr_alert": "immediate",
    "margin_alert": "immediate",
    "strategy_halt": "immediate",
    "strategy_resume": "immediate",
    # digest
    "portfolio": "digest",
    "strategy_board": "digest",
    "risk_summary": "digest",
    "system_health": "digest",
    "ml_retrain": "digest",
    "pnl_update": "digest",
    # batched (everything else)
    "signal": "batched",
    "fill": "batched",
    "rejection": "batched",
    "regime_change": "batched",
    "ml_decision": "batched",
    "anomaly": "batched",
    "drift": "batched",
    "correlation_alert": "batched",
    "heartbeat": "batched",
    "connection_status": "batched",
    "token_refresh": "batched",
    "instruments_updated": "batched",
    "config_update": "batched",
}


def classify_tier(event_type: str) -> str:
    """Return the tier for a given event type, defaulting to MINIMAL."""
    return _TIER_MAP.get(event_type, Tier.MINIMAL)


class EventRouter:
    """Reads events from an async queue and dispatches to all registered sinks."""

    def __init__(self, sinks: list[Any]) -> None:
        self._sinks = sinks

    async def run(self, queue: asyncio.Queue[Event]) -> None:
        """Main loop — blocks until the queue yields ``None`` sentinel."""
        while True:
            event = await queue.get()
            if event is None:  # type: ignore[comparison-overlap]
                break
            # Stamp tier from classification map
            event["tier"] = classify_tier(event["type"])
            for sink in self._sinks:
                try:
                    await sink.emit(event)
                except Exception:
                    logger.exception("Sink %s failed on event %s", sink, event["type"])
            queue.task_done()
