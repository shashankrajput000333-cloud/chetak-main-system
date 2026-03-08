from __future__ import annotations

import asyncio
import logging
from typing import Any

from src.protocols import Event, Tier

logger = logging.getLogger(__name__)

# -- Tier classification ---------------------------------------------------

_TIER_MAP: dict[str, str] = {
    # RICH — high-value trading events (from redis_subscriber)
    "signal": Tier.RICH,
    "fill": Tier.RICH,
    "ack_rejected": Tier.RICH,
    "kill_switch": Tier.RICH,
    "strategy_halt": Tier.RICH,
    "strategy_resume": Tier.RICH,
    # RICH — from redis_watcher
    "regime_change": Tier.RICH,
    "ml_decision": Tier.RICH,
    "ml_model_swap": Tier.RICH,
    "ml_penalty_crossing": Tier.RICH,
    "ml_drift": Tier.RICH,
    "regime_affinity": Tier.RICH,
    # RICH — from api_reporter
    "portfolio": Tier.RICH,
    "strategy_board": Tier.RICH,
    "risk_summary": Tier.RICH,
    "broker_health": Tier.RICH,
    # RICH — from metrics_scraper
    "signal_rejected": Tier.RICH,
    # MINIMAL — low-value / housekeeping
    "ack_accepted": Tier.MINIMAL,
    "eod_cancel": Tier.MINIMAL,
    "eod_cancel_ack": Tier.MINIMAL,
    "token_refresh": Tier.MINIMAL,
    "instruments_updated": Tier.MINIMAL,
    "config_update": Tier.MINIMAL,
    "ml_penalty_recovery": Tier.MINIMAL,
    "ml_pipeline": Tier.MINIMAL,
    "sector_phase": Tier.MINIMAL,
    "position_snapshot": Tier.MINIMAL,
    "health": Tier.MINIMAL,
    "sim_status": Tier.MINIMAL,
    "data_pipeline": Tier.MINIMAL,
    "signal_pipeline": Tier.MINIMAL,
}

# -- Telegram dispatch classification -------------------------------------

TELEGRAM_DISPATCH: dict[str, str] = {
    # immediate — high-urgency alerts
    "kill_switch": "immediate",
    "strategy_halt": "immediate",
    "strategy_resume": "immediate",
    "ml_penalty_crossing": "immediate",
    "signal_rejected": "immediate",
    "ack_rejected": "immediate",
    # digest — included in periodic dashboard
    "portfolio": "digest",
    "strategy_board": "digest",
    "risk_summary": "digest",
    "health": "digest",
    "broker_health": "digest",
    "ml_decision": "digest",
    # batched — grouped on digest cycle
    "signal": "batched",
    "fill": "batched",
    "regime_change": "batched",
    "regime_affinity": "batched",
    "sector_phase": "batched",
    "ml_model_swap": "batched",
    "ml_drift": "batched",
    "ml_penalty_recovery": "batched",
    "ml_pipeline": "batched",
    "ack_accepted": "batched",
    "eod_cancel": "batched",
    "eod_cancel_ack": "batched",
    "token_refresh": "batched",
    "instruments_updated": "batched",
    "config_update": "batched",
    "sim_status": "batched",
    "data_pipeline": "batched",
    "signal_pipeline": "batched",
    "position_snapshot": "batched",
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
