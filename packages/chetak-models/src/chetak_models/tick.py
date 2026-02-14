"""Tick data models shared across Feed Processor and Strategy Engine."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import NamedTuple


class TickData(NamedTuple):
    """Immutable binary-decoded tick (matches BinaryTickCodec 40-byte layout).

    Field order matches ``struct.Struct('<Q d d Q Q')``:
        timestamp (uint64)  – exchange timestamp in epoch-ms
        price     (float64) – last traded price
        volume    (float64) – cumulative volume
        sequence  (uint64)  – per-symbol monotonic sequence
        symbol_hash (uint64) – xxhash-derived symbol ID
    """

    timestamp: int
    price: float
    volume: float
    sequence: int
    symbol_hash: int


@dataclass(slots=True, frozen=True)
class NormalizedTick:
    """Canonical tick format produced by every broker adapter.

    All downstream consumers (gRPC, Redis, Kafka) consume this structure.
    Immutable -- created once from protobuf/raw, never modified.
    """

    symbol: str
    timestamp: int  # exchange epoch-ms
    price: float  # last traded price (LTP)
    volume: int  # cumulative traded volume
    bid: float = 0.0
    ask: float = 0.0
    broker: str = ""
    sequence: int = 0
    received_at: int = field(default_factory=lambda: int(time.time() * 1_000))
