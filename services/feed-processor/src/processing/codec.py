"""BinaryTickCodec -- 40-byte fixed-size binary tick encoding for Redis.

P0 critical fix: uses xxhash (stable, collision-resistant) instead of
Python's ``hash()`` which is NOT collision-free and varies between processes.

Layout (little-endian, 40 bytes total):
    timestamp   : uint64  (8 B) -- exchange epoch-ms
    price       : float64 (8 B) -- LTP
    volume      : float64 (8 B) -- cumulative volume
    sequence    : uint64  (8 B) -- per-symbol monotonic sequence
    symbol_hash : uint64  (8 B) -- xxhash-derived stable ID
"""

from __future__ import annotations

import logging
import struct
import threading

import xxhash

from ..models import TickData

logger = logging.getLogger(__name__)

# -- Binary format -------------------------------------------------------------
#  <  = little-endian
#  Q  = uint64  (timestamp, sequence, symbol_hash)
#  d  = float64 (price, volume)
_TICK_STRUCT = struct.Struct("<QddQQ")
TICK_BYTES = _TICK_STRUCT.size  # 40

assert TICK_BYTES == 40, f"Tick struct size must be 40 bytes, got {TICK_BYTES}"


class BinaryTickCodec:
    """Encode/decode ticks to a fixed 40-byte binary representation.

    **Thread-safety**: The class-level symbol maps are populated at startup
    (before any concurrent access) and are thereafter read-only.  No lock
    is required for the hot-path ``encode`` / ``decode`` calls.

    Usage::

        # At startup -- register all tradeable symbols
        BinaryTickCodec.register_symbol("NSE:RELIANCE-EQ")
        BinaryTickCodec.register_symbol("NSE:NIFTY50-INDEX")

        # Hot path -- encode for Redis XADD
        raw = BinaryTickCodec.encode("NSE:RELIANCE-EQ", ts, price, vol, seq)

        # Consumer side -- decode from Redis XREAD
        tick = BinaryTickCodec.decode(raw)
        tick, symbol = BinaryTickCodec.decode_with_symbol(raw)
    """

    # Populated once at startup via ``register_symbol``
    _symbol_to_id: dict[str, int] = {}
    _id_to_symbol: dict[int, str] = {}
    _lock = threading.Lock()

    # -- Symbol registration ---------------------------------------------------

    @classmethod
    def _stable_hash(cls, symbol: str) -> int:
        """Generate a stable, collision-resistant 64-bit hash using xxhash.

        P0 FIX: replaces Python's ``hash()`` which is NOT safe for production.
        """
        return xxhash.xxh64(symbol.encode()).intdigest()

    @classmethod
    def register_symbol(
        cls,
        symbol: str,
        symbol_id: int | None = None,
    ) -> int:
        """Register a symbol with a stable numeric ID.

        Args:
            symbol: Trading symbol (e.g. ``"NSE:RELIANCE-EQ"``).
            symbol_id: Optional broker-provided numeric ID.  If *None*,
                a stable xxhash digest is used.

        Returns:
            The numeric ID assigned to *symbol*.

        Raises:
            ValueError: If *symbol_id* collides with a different symbol.
        """
        if symbol_id is None:
            symbol_id = cls._stable_hash(symbol)

        with cls._lock:
            # Collision check
            existing = cls._id_to_symbol.get(symbol_id)
            if existing is not None and existing != symbol:
                raise ValueError(
                    f"Symbol ID collision: '{symbol}' and '{existing}' "
                    f"both map to ID {symbol_id}"
                )

            cls._symbol_to_id[symbol] = symbol_id
            cls._id_to_symbol[symbol_id] = symbol
        return symbol_id

    @classmethod
    def register_symbols(cls, symbols: list[str]) -> None:
        """Convenience: register a batch of symbols."""
        for s in symbols:
            cls.register_symbol(s)

    @classmethod
    def is_registered(cls, symbol: str) -> bool:
        return symbol in cls._symbol_to_id

    @classmethod
    def symbol_count(cls) -> int:
        return len(cls._symbol_to_id)

    @classmethod
    def clear(cls) -> None:
        """Reset registrations (useful for tests)."""
        cls._symbol_to_id.clear()
        cls._id_to_symbol.clear()

    # -- Encode / Decode -------------------------------------------------------

    @classmethod
    def encode(
        cls,
        symbol: str,
        timestamp: int,
        price: float,
        volume: float,
        sequence: int,
    ) -> bytes:
        """Encode a tick to 40 bytes.

        Raises:
            ValueError: If *symbol* has not been registered.
        """
        symbol_id = cls._symbol_to_id.get(symbol)
        if symbol_id is None:
            raise ValueError(
                f"Symbol '{symbol}' not registered. "
                "Call register_symbol() at startup."
            )
        return _TICK_STRUCT.pack(timestamp, price, volume, sequence, symbol_id)

    @classmethod
    def decode(cls, data: bytes) -> TickData:
        """Decode 40 bytes into a ``TickData`` named-tuple.

        Raises:
            ValueError: If *data* is not exactly 40 bytes.
        """
        if len(data) != TICK_BYTES:
            raise ValueError(f"Expected {TICK_BYTES} bytes, got {len(data)}")
        return TickData(*_TICK_STRUCT.unpack(data))

    @classmethod
    def decode_with_symbol(cls, data: bytes) -> tuple[TickData, str]:
        """Decode and resolve the human-readable symbol name.

        Raises:
            ValueError: If the symbol hash is unknown.
        """
        tick = cls.decode(data)
        symbol = cls._id_to_symbol.get(tick.symbol_hash)
        if symbol is None:
            raise ValueError(f"Unknown symbol ID: {tick.symbol_hash}")
        return tick, symbol
