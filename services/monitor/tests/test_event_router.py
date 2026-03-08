from __future__ import annotations

import asyncio
import time

import pytest

from src.event_router import (
    EventRouter,
    TELEGRAM_DISPATCH,
    classify_tier,
)
from src.protocols import Event, Tier


# -- classify_tier ---------------------------------------------------------

def test_classify_tier_signal_is_rich() -> None:
    assert classify_tier("signal") == Tier.RICH


def test_classify_tier_config_is_minimal() -> None:
    assert classify_tier("config_update") == Tier.MINIMAL


def test_classify_tier_signal_rejected_is_rich() -> None:
    assert classify_tier("signal_rejected") == Tier.RICH


def test_classify_tier_portfolio_is_rich() -> None:
    assert classify_tier("portfolio") == Tier.RICH


def test_classify_tier_unknown_defaults_minimal() -> None:
    assert classify_tier("some_unknown_event") == Tier.MINIMAL


# -- TELEGRAM_DISPATCH -----------------------------------------------------

def test_telegram_dispatch_kill_switch_is_immediate() -> None:
    assert TELEGRAM_DISPATCH["kill_switch"] == "immediate"


def test_telegram_dispatch_portfolio_is_digest() -> None:
    assert TELEGRAM_DISPATCH["portfolio"] == "digest"


def test_telegram_dispatch_config_is_batched() -> None:
    assert TELEGRAM_DISPATCH["config_update"] == "batched"


def test_telegram_dispatch_signal_rejected_is_immediate() -> None:
    assert TELEGRAM_DISPATCH["signal_rejected"] == "immediate"


# -- EventRouter -----------------------------------------------------------

class FakeSink:
    """Test sink that captures emitted events."""

    def __init__(self) -> None:
        self.events: list[Event] = []

    async def emit(self, event: Event) -> None:
        self.events.append(event)

    async def close(self) -> None:
        pass


@pytest.mark.asyncio
async def test_router_dispatches_to_sink() -> None:
    sink = FakeSink()
    router = EventRouter(sinks=[sink])
    queue: asyncio.Queue[Event] = asyncio.Queue()

    ev: Event = {
        "type": "signal",
        "tier": "",
        "timestamp": time.time(),
        "data": {"symbol": "NSE:TCS"},
    }
    await queue.put(ev)
    await queue.put(None)  # type: ignore[arg-type]

    await router.run(queue)

    assert len(sink.events) == 1
    assert sink.events[0]["type"] == "signal"
    assert sink.events[0]["tier"] == Tier.RICH
