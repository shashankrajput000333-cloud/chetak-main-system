"""Fast instrument metadata cache for tick enrichment.

Reads from Redis DB 3 where InstrumentSyncer stores instrument data.
Local dict cache avoids per-tick Redis lookups. Refreshed on
``instruments:updated`` pub/sub or explicit ``refresh()`` call.

QCLAW Q-Adapter layer (reads from Redis).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

__all__ = ["InstrumentMetadata", "InstrumentMetadataCache"]

logger = logging.getLogger(__name__)

_REDIS_DB = 3  # Cache/Sim DB -- matches InstrumentSyncer
_KEY_PREFIX = "instruments:"


@dataclass(frozen=True, slots=True)
class InstrumentMetadata:
    """Instrument-level metadata for a single symbol."""

    symbol: str
    exchange: str = ""
    instrument_type: str = ""  # EQ, FUT, CE, PE
    lot_size: int = 1
    tick_size: float = 0.05
    segment: str = ""
    prev_close: float = 0.0
    upper_circuit: float = 0.0
    lower_circuit: float = 0.0
    market_cap_tier: str = ""  # LARGE, MID, SMALL, MICRO
    is_asm: bool = False


class InstrumentMetadataCache:
    """O(1) instrument metadata lookup backed by Redis DB 3.

    First access per symbol reads from Redis and caches locally.
    Subsequent accesses use the local dict. Call ``refresh()`` to
    invalidate (e.g., after ``instruments:updated`` pub/sub).
    """

    def __init__(self, redis_manager: object = None, db_index: int = _REDIS_DB) -> None:
        self._redis_manager = redis_manager
        self._db_index = db_index
        self._cache: dict[str, InstrumentMetadata | None] = {}

    async def get(self, symbol: str) -> InstrumentMetadata | None:
        """Get instrument metadata. Returns None on miss or error."""
        if symbol in self._cache:
            return self._cache[symbol]

        meta = await self._fetch_from_redis(symbol)
        self._cache[symbol] = meta
        return meta

    async def warmup(self, symbols: list[str]) -> None:
        """Pre-populate cache for a list of symbols."""
        for s in symbols:
            if s not in self._cache:
                await self.get(s)

    def refresh(self) -> None:
        """Clear local cache -- next access re-fetches from Redis."""
        self._cache.clear()

    async def _fetch_from_redis(self, symbol: str) -> InstrumentMetadata | None:
        """Fetch instrument data from Redis DB 3. Fail-open on errors."""
        if self._redis_manager is None:
            return None
        try:
            client = await self._redis_manager.get(self._db_index)
            # InstrumentSyncer key format: instruments:{exchange}:{symbol}
            # We receive "NSE:RELIANCE" -- split to build key
            parts = symbol.split(":", 1)
            if len(parts) == 2:
                exchange, sym = parts
                redis_key = f"{_KEY_PREFIX}{exchange}:{sym}"
            else:
                # Symbol without exchange prefix — can't build valid key
                logger.debug("Symbol missing exchange prefix: %s", symbol)
                return None

            raw = await client.hgetall(redis_key)
            if not raw:
                return None

            def _str(key: str) -> str:
                v = raw.get(key.encode(), raw.get(key, b""))
                return v.decode() if isinstance(v, bytes) else str(v) if v else ""

            def _int(key: str, default: int = 0) -> int:
                v = _str(key)
                return int(v) if v else default

            def _float(key: str, default: float = 0.0) -> float:
                v = _str(key)
                return float(v) if v else default

            return InstrumentMetadata(
                symbol=symbol,
                exchange=_str("exchange") or (parts[0] if len(parts) == 2 else ""),
                instrument_type=_str("instrument_type"),
                lot_size=_int("lot_size", 1),
                tick_size=_float("tick_size", 0.05),
                segment=_str("segment"),
                prev_close=_float("prev_close"),
                upper_circuit=_float("upper_circuit"),
                lower_circuit=_float("lower_circuit"),
                market_cap_tier=_str("market_cap_tier"),
                is_asm=_str("is_asm").lower() in ("true", "1", "yes"),
            )
        except Exception:
            logger.warning("Failed to fetch instrument metadata for %s", symbol, exc_info=True)
            return None
