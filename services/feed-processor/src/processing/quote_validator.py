"""QuoteValidator -- polls broker REST quotes to detect and correct stale ticks.

Every 30 s during market hours, fetches point-in-time quotes for symbols with
open positions.  If the broker quote diverges from the last dispatched tick
beyond configurable thresholds, a correction ``NormalizedTick`` is injected
into the dispatch pipeline so downstream consumers (strategy engine, OMS)
operate on fresh prices.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import date as _date_type
from datetime import datetime, timedelta, timezone
from typing import Any

import orjson
from prometheus_client import Counter

from chetak_infra_common import RedisManager

from ..broker_adapters.base import BrokerAdapterBase
from ..models import NormalizedTick
from .dispatcher import TieredDispatcher

QUOTE_CORRECTIONS_TOTAL = Counter(
    "feed_quote_corrections_total",
    "Correction ticks injected by QuoteValidator",
    ["symbol", "reason"],
)
QUOTE_CYCLES_TOTAL = Counter(
    "feed_quote_cycles_total",
    "QuoteValidator polling cycles executed",
)
QUOTE_ERRORS_TOTAL = Counter(
    "feed_quote_errors_total",
    "QuoteValidator cycle errors",
    ["error_type"],
)

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))

# NSE holidays 2026 — update from circular in Dec 2025
_NSE_HOLIDAYS_2026: frozenset[_date_type] = frozenset({
    _date_type(2026, 1, 26),   # Republic Day
    _date_type(2026, 2, 17),   # Mahashivratri
    _date_type(2026, 3, 10),   # Holi
    _date_type(2026, 3, 30),   # Id-ul-Fitr
    _date_type(2026, 4, 2),    # Ram Navami
    _date_type(2026, 4, 3),    # Good Friday
    _date_type(2026, 4, 14),   # Dr. Ambedkar Jayanti
    _date_type(2026, 5, 1),    # Maharashtra Day
    _date_type(2026, 6, 5),    # Id-ul-Zuha
    _date_type(2026, 7, 6),    # Muharram
    _date_type(2026, 8, 15),   # Independence Day
    _date_type(2026, 9, 4),    # Milad-un-Nabi
    _date_type(2026, 10, 2),   # Mahatma Gandhi Jayanti
    _date_type(2026, 10, 20),  # Dussehra
    _date_type(2026, 11, 9),   # Diwali (Laxmi Pujan)
    _date_type(2026, 11, 10),  # Diwali (Balipratipada)
    _date_type(2026, 11, 30),  # Guru Nanak Jayanti
    _date_type(2026, 12, 25),  # Christmas
})

# Default thresholds
DEFAULT_LTP_THRESHOLD_PCT: float = 0.1   # 0.1 % price divergence
DEFAULT_VOLUME_THRESHOLD_PCT: float = 5.0  # 5 % volume divergence
DEFAULT_POLL_INTERVAL: float = 30.0        # seconds


def _is_market_hours() -> bool:
    """Return True if current IST time is within NSE trading hours (weekday 09:15-15:30)."""
    now = datetime.now(IST)
    if now.weekday() >= 5:  # Saturday=5, Sunday=6
        return False
    if now.date() in _NSE_HOLIDAYS_2026:
        return False
    market_open = now.replace(hour=9, minute=15, second=0, microsecond=0)
    market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)
    return market_open <= now <= market_close


class QuoteValidator:
    """Detects stale/divergent ticks by comparing against broker REST quotes.

    Lifecycle::

        validator = QuoteValidator(dispatcher, redis_manager, adapter)
        # Wire update_last_price() from processor._process_tick()
        await validator.run()   # blocks until stop()
        validator.stop()
    """

    def __init__(
        self,
        dispatcher: TieredDispatcher,
        redis_manager: RedisManager,
        broker_adapter: BrokerAdapterBase,
        ltp_threshold_pct: float = DEFAULT_LTP_THRESHOLD_PCT,
        volume_threshold_pct: float = DEFAULT_VOLUME_THRESHOLD_PCT,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
    ) -> None:
        self._dispatcher = dispatcher
        self._redis_manager = redis_manager
        self._broker_adapter = broker_adapter
        self._ltp_threshold_pct = ltp_threshold_pct
        self._volume_threshold_pct = volume_threshold_pct
        self._poll_interval = poll_interval

        self._last_prices: dict[str, float] = {}
        self._last_volumes: dict[str, int] = {}
        self._shutdown = False

    # -- Public API -----------------------------------------------------------

    def update_last_price(self, symbol: str, price: float, volume: int) -> None:
        """Track the most-recently dispatched price/volume for a symbol."""
        self._last_prices[symbol] = price
        self._last_volumes[symbol] = volume

    def stop(self) -> None:
        """Signal the validator to exit its polling loop."""
        self._shutdown = True

    # -- Core logic -----------------------------------------------------------

    async def _get_position_symbols(self) -> list[str]:
        """Read ``engine:positions`` from Redis DB 2, return symbols with qty != 0."""
        try:
            r = await self._redis_manager.get(2)
            raw = await r.get("engine:positions")
            if not raw:
                return []
            positions = orjson.loads(raw)
            if isinstance(positions, dict):
                return [
                    sym
                    for sym, pos in positions.items()
                    if pos.get("quantity", 0) != 0
                ]
            return []
        except Exception:
            logger.warning("Failed to read engine:positions from Redis", exc_info=True)
            return []

    def _detect_divergences(
        self, quotes: dict[str, dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Compare quote LTP/volume vs last dispatched values.

        Returns a list of correction dicts for symbols that exceed thresholds.
        """
        corrections: list[dict[str, Any]] = []
        for symbol, quote in quotes.items():
            quote_ltp = quote.get("ltp", 0.0)
            quote_volume = quote.get("volume", 0)

            last_price = self._last_prices.get(symbol)
            if last_price is not None and last_price > 0 and quote_ltp > 0:
                deviation_pct = abs(quote_ltp - last_price) / last_price * 100
                if deviation_pct > self._ltp_threshold_pct:
                    corrections.append({
                        "symbol": symbol,
                        "reason": "ltp_divergence",
                        "deviation_pct": deviation_pct,
                        "last_price": last_price,
                        "quote_ltp": quote_ltp,
                    })
                    continue  # already flagged, skip volume check

            last_volume = self._last_volumes.get(symbol)
            if last_volume is not None and last_volume > 0 and quote_volume > 0:
                vol_deviation_pct = abs(quote_volume - last_volume) / last_volume * 100
                if vol_deviation_pct > self._volume_threshold_pct:
                    corrections.append({
                        "symbol": symbol,
                        "reason": "volume_divergence",
                        "deviation_pct": vol_deviation_pct,
                        "last_volume": last_volume,
                        "quote_volume": quote_volume,
                    })

        return corrections

    async def _inject_corrections(
        self,
        corrections: list[dict[str, Any]],
        quotes: dict[str, dict[str, Any]],
    ) -> None:
        """Create NormalizedTick from quote data and dispatch as correction."""
        for correction in corrections:
            symbol = correction["symbol"]
            quote = quotes.get(symbol, {})
            tick = NormalizedTick(
                symbol=symbol,
                timestamp=int(time.time() * 1_000),
                price=quote.get("ltp", 0.0),
                volume=quote.get("volume", 0),
                bid=quote.get("bid", 0.0),
                ask=quote.get("ask", 0.0),
                broker=self._broker_adapter.broker_name,
            )
            try:
                await self._dispatcher.dispatch(tick)
                # NOTE: update_last_price is called by processor._process_tick()
                # after dispatch — no need to call it here (avoids double update).
                QUOTE_CORRECTIONS_TOTAL.labels(
                    symbol=symbol, reason=correction["reason"],
                ).inc()
                logger.info(
                    "Correction tick injected for %s (%s, deviation=%.2f%%)",
                    symbol,
                    correction["reason"],
                    correction["deviation_pct"],
                )
            except Exception:
                logger.warning(
                    "Failed to inject correction tick for %s", symbol, exc_info=True,
                )

    async def run_cycle(self) -> None:
        """Execute one validation cycle: positions -> quotes -> detect -> inject."""
        symbols = await self._get_position_symbols()
        if not symbols:
            return

        try:
            loop = asyncio.get_running_loop()
            quotes = await loop.run_in_executor(
                None, self._broker_adapter.get_quote, symbols,
            )
        except Exception:
            logger.warning("Broker get_quote failed (token expired?)", exc_info=True)
            QUOTE_ERRORS_TOTAL.labels(error_type="broker_quote_failed").inc()
            return

        if not quotes:
            return

        QUOTE_CYCLES_TOTAL.inc()
        corrections = self._detect_divergences(quotes)
        if corrections:
            await self._inject_corrections(corrections, quotes)

    async def run(self) -> None:
        """Main polling loop — runs every ``poll_interval`` during market hours."""
        logger.info(
            "QuoteValidator started (interval=%.0fs, ltp_threshold=%.2f%%, vol_threshold=%.1f%%)",
            self._poll_interval,
            self._ltp_threshold_pct,
            self._volume_threshold_pct,
        )
        try:
            while not self._shutdown:
                if _is_market_hours():
                    try:
                        await self.run_cycle()
                    except Exception:
                        logger.warning("QuoteValidator cycle failed", exc_info=True)
                await asyncio.sleep(self._poll_interval)
        except asyncio.CancelledError:
            return
        finally:
            logger.info("QuoteValidator stopped")
