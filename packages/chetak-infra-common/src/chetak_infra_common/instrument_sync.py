"""Master Data & Instrument Orchestrator (MDaaS).

Daily pipeline that synchronizes instrument metadata from broker APIs,
normalizes symbols to canonical format, and publishes to Redis for O(1) lookup.

Usage::

    syncer = InstrumentSyncer(redis_manager)
    syncer.register_source("zerodha", zerodha_fetcher)
    await syncer.sync_all()
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

__all__ = ["InstrumentSyncer", "Instrument"]


@dataclass
class Instrument:
    """Normalized instrument record."""

    symbol: str                   # Canonical symbol (e.g. "NSE:NIFTY")
    exchange: str = ""            # Exchange identifier (NSE, BSE, NFO, etc.)
    instrument_type: str = ""     # EQ, FUT, CE, PE
    name: str = ""                # Human-readable name
    isin: str = ""                # ISIN code
    lot_size: int = 1             # Lot size for derivatives
    tick_size: float = 0.05       # Minimum price increment
    segment: str = ""             # Trading segment
    expiry: str = ""              # Expiry date for derivatives (YYYY-MM-DD)
    strike: float = 0.0           # Strike price for options
    broker_tokens: dict[str, str] = field(default_factory=dict)  # broker -> token mapping

    @property
    def redis_key(self) -> str:
        return f"instruments:{self.exchange}:{self.symbol}"


# Type alias for broker-specific instrument fetchers
InstrumentFetcher = Callable[[], Coroutine[Any, Any, list[dict[str, Any]]]]


class InstrumentSyncer:
    """Instrument master data synchronizer.

    Aggregates instrument data from multiple broker sources, normalizes
    to a canonical format, and persists to Redis for O(1) lookup by
    all pods. Publishes update notifications via Pub/Sub.

    Args:
        redis_manager: Shared RedisManager instance
        db_index: Redis database index (default 3)
    """

    KEY_PREFIX = "instruments:"
    UPDATE_CHANNEL = "instruments:updated"
    META_KEY = "instruments:_meta"

    def __init__(self, redis_manager, db_index: int = 3) -> None:
        self._redis_manager = redis_manager
        self._db_index = db_index
        self._sources: dict[str, InstrumentFetcher] = {}

    def register_source(self, broker: str, fetcher: InstrumentFetcher) -> None:
        """Register a broker-specific instrument source."""
        self._sources[broker] = fetcher
        logger.info("Registered instrument source: %s", broker)

    async def sync_all(self) -> dict[str, int]:
        """Run full sync from all registered sources.

        Returns dict of {source: count_synced}.
        """
        results: dict[str, int] = {}
        all_instruments: dict[str, Instrument] = {}

        for broker, fetcher in self._sources.items():
            try:
                raw_list = await fetcher()
                count = 0
                for raw in raw_list:
                    inst = self._normalize(raw, broker)
                    if inst:
                        # Merge broker tokens if instrument already exists
                        key = f"{inst.exchange}:{inst.symbol}"
                        if key in all_instruments:
                            all_instruments[key].broker_tokens.update(inst.broker_tokens)
                        else:
                            all_instruments[key] = inst
                        count += 1
                results[broker] = count
                logger.info("Synced %d instruments from %s", count, broker)
            except Exception:
                logger.exception("Failed to sync instruments from %s", broker)
                results[broker] = 0

        # Persist to Redis
        r = await self._redis_manager.get(self._db_index)
        pipe = r.pipeline(transaction=False)

        for key, inst in all_instruments.items():
            redis_key = f"{self.KEY_PREFIX}{key}"
            pipe.hset(redis_key, mapping={
                "symbol": inst.symbol,
                "exchange": inst.exchange,
                "instrument_type": inst.instrument_type,
                "name": inst.name,
                "isin": inst.isin,
                "lot_size": str(inst.lot_size),
                "tick_size": str(inst.tick_size),
                "segment": inst.segment,
                "expiry": inst.expiry,
                "strike": str(inst.strike),
                "broker_tokens": json.dumps(inst.broker_tokens),
            })
            pipe.expire(redis_key, 86400 * 2)  # 2-day TTL

        # Store sync metadata
        pipe.hset(self.META_KEY, mapping={
            "last_sync": str(time.time()),
            "total_instruments": str(len(all_instruments)),
            "sources": json.dumps(results),
        })

        await pipe.execute()

        # Notify all pods
        await r.publish(self.UPDATE_CHANNEL, json.dumps({
            "synced_at": time.time(),
            "total": len(all_instruments),
            "sources": results,
        }))

        logger.info(
            "Instrument sync complete: %d total instruments from %d sources",
            len(all_instruments), len(results),
        )
        return results

    async def get_instrument(self, exchange: str, symbol: str) -> Instrument | None:
        """Lookup a single instrument by exchange and symbol."""
        r = await self._redis_manager.get(self._db_index)
        raw = await r.hgetall(f"{self.KEY_PREFIX}{exchange}:{symbol}")
        if not raw:
            return None
        decoded = {
            k.decode() if isinstance(k, bytes) else k:
            v.decode() if isinstance(v, bytes) else v
            for k, v in raw.items()
        }
        return Instrument(
            symbol=decoded.get("symbol", ""),
            exchange=decoded.get("exchange", ""),
            instrument_type=decoded.get("instrument_type", ""),
            name=decoded.get("name", ""),
            isin=decoded.get("isin", ""),
            lot_size=int(decoded.get("lot_size", 1)),
            tick_size=float(decoded.get("tick_size", 0.05)),
            segment=decoded.get("segment", ""),
            expiry=decoded.get("expiry", ""),
            strike=float(decoded.get("strike", 0)),
            broker_tokens=json.loads(decoded.get("broker_tokens", "{}")),
        )

    async def get_lot_size(self, exchange: str, symbol: str) -> int:
        """Quick O(1) lot size lookup."""
        r = await self._redis_manager.get(self._db_index)
        val = await r.hget(f"{self.KEY_PREFIX}{exchange}:{symbol}", "lot_size")
        if val is None:
            return 1
        return int(val.decode() if isinstance(val, bytes) else val)

    async def get_tick_size(self, exchange: str, symbol: str) -> float:
        """Quick O(1) tick size lookup."""
        r = await self._redis_manager.get(self._db_index)
        val = await r.hget(f"{self.KEY_PREFIX}{exchange}:{symbol}", "tick_size")
        if val is None:
            return 0.05
        return float(val.decode() if isinstance(val, bytes) else val)

    def _normalize(self, raw: dict[str, Any], broker: str) -> Instrument | None:
        """Normalize broker-specific instrument data to canonical format."""
        try:
            symbol = raw.get("tradingsymbol", raw.get("symbol", ""))
            exchange = raw.get("exchange", raw.get("segment", "NSE"))
            if not symbol:
                return None

            token = str(raw.get("instrument_token", raw.get("token", "")))
            return Instrument(
                symbol=symbol,
                exchange=exchange.upper(),
                instrument_type=raw.get("instrument_type", raw.get("type", "EQ")),
                name=raw.get("name", raw.get("company", "")),
                isin=raw.get("isin", ""),
                lot_size=int(raw.get("lot_size", raw.get("lotSize", 1))),
                tick_size=float(raw.get("tick_size", raw.get("tickSize", 0.05))),
                segment=raw.get("segment", ""),
                expiry=str(raw.get("expiry", "")),
                strike=float(raw.get("strike", raw.get("strikePrice", 0))),
                broker_tokens={broker: token} if token else {},
            )
        except Exception:
            logger.warning("Failed to normalize instrument: %s", raw.get("symbol", "?"))
            return None
