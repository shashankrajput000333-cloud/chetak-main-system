from __future__ import annotations

import time

import pytest

from src.protocols import Event, StateStore, Tier


def test_event_creation() -> None:
    """Event TypedDict can be instantiated with all required fields."""
    ev: Event = {
        "type": "signal",
        "tier": Tier.RICH,
        "timestamp": time.time(),
        "data": {"symbol": "NSE:RELIANCE", "side": "BUY"},
    }
    assert ev["type"] == "signal"
    assert ev["tier"] == "RICH"
    assert isinstance(ev["timestamp"], float)
    assert ev["data"]["symbol"] == "NSE:RELIANCE"


def test_tier_values() -> None:
    """StrEnum members match their string values."""
    assert Tier.RICH == "RICH"
    assert Tier.MINIMAL == "MINIMAL"
    assert str(Tier.RICH) == "RICH"


@pytest.mark.asyncio
async def test_state_store_get_set() -> None:
    """In-memory StateStore round-trips string values."""
    store = StateStore.in_memory()
    assert await store.get("missing") is None
    await store.set("foo", "bar")
    assert await store.get("foo") == "bar"


@pytest.mark.asyncio
async def test_state_store_dict_round_trip() -> None:
    """In-memory StateStore round-trips dict values via orjson."""
    store = StateStore.in_memory()
    payload = {"strategy": "ema_crossover", "pnl": 1234.56, "active": True}
    await store.set_dict("snap", payload)
    result = await store.get_dict("snap")
    assert result == payload
    assert await store.get_dict("nonexistent") is None
