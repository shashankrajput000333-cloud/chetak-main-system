# Data Reconciliation + Documentation Cleanup — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add quant-desk-grade two-layer data reconciliation (live quote correction + tiered DB candle reconciliation) and consolidate ~350 docs down to ~30 active files.

**Architecture:** Scout's QuoteValidator polls broker REST quotes every 30s for position symbols, injects correction ticks into the existing dispatcher pipeline so indicators self-correct. Worker's ReconciliationTask fetches 1m candles every 5/15 min, overwrites DB candles (broker authoritative), logs corrections to `data_quality`. Documentation archived in 3 phases: move stale files, consolidate overlaps, update living docs.

**Tech Stack:** Python 3.12 (asyncio, httpx), Celery Beat, Redis, TimescaleDB, Fyers/Zerodha/Upstox/Shoonya quote APIs, ruff

---

## Task 1: QuoteValidator — Live Correction Ticks (Scout)

**Files:**
- Create: `services/feed-processor/src/processing/quote_validator.py`
- Create: `services/feed-processor/tests/test_quote_validator.py`
- Modify: `services/feed-processor/src/processing/processor.py:185-189`

### Step 1: Write the failing tests

Create `services/feed-processor/tests/test_quote_validator.py`:

```python
"""Tests for QuoteValidator — intra-day quote-based tick correction."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.processing.quote_validator import QuoteValidator


@pytest.fixture
def validator():
    dispatcher = MagicMock()
    dispatcher.broadcast_tick = AsyncMock()
    redis_manager = AsyncMock()
    adapter = MagicMock()
    adapter.get_quote = MagicMock(return_value={
        "NSE:RELIANCE": {
            "ltp": 2850.0, "open": 2830.0, "high": 2855.0,
            "low": 2820.0, "close": 2840.0, "volume": 1_200_000,
            "bid": 2849.5, "ask": 2850.5, "change_pct": 0.35,
        },
    })
    v = QuoteValidator(
        dispatcher=dispatcher,
        redis_manager=redis_manager,
        broker_adapter=adapter,
        ltp_threshold_pct=0.1,
        volume_threshold_pct=5.0,
        poll_interval_s=30.0,
    )
    return v


class TestDivergenceDetection:
    def test_detects_ltp_divergence(self, validator):
        """Quote LTP diverges >0.1% from last price -> should flag."""
        validator._last_prices["NSE:RELIANCE"] = 2845.0  # 0.18% off from 2850
        corrections = validator._detect_divergences(
            {"NSE:RELIANCE": {"ltp": 2850.0, "volume": 1_200_000}},
        )
        assert len(corrections) == 1
        assert corrections[0]["symbol"] == "NSE:RELIANCE"
        assert corrections[0]["field"] == "ltp"

    def test_no_correction_within_threshold(self, validator):
        """Quote LTP within 0.1% -> no correction."""
        validator._last_prices["NSE:RELIANCE"] = 2849.0  # 0.035% off
        corrections = validator._detect_divergences(
            {"NSE:RELIANCE": {"ltp": 2850.0, "volume": 1_200_000}},
        )
        assert len(corrections) == 0

    def test_detects_volume_divergence(self, validator):
        """Quote volume diverges >5% -> should flag."""
        validator._last_prices["NSE:RELIANCE"] = 2850.0  # LTP matches
        validator._last_volumes["NSE:RELIANCE"] = 1_100_000  # 9% off from 1.2M
        corrections = validator._detect_divergences(
            {"NSE:RELIANCE": {"ltp": 2850.0, "volume": 1_200_000}},
        )
        assert len(corrections) == 1
        assert corrections[0]["field"] == "volume"


class TestCorrectionTickInjection:
    @pytest.mark.asyncio
    async def test_injects_correction_tick(self, validator):
        """Correction tick dispatched via broadcaster with source flag."""
        corrections = [{"symbol": "NSE:RELIANCE", "field": "ltp",
                        "old": 2845.0, "new": 2850.0}]
        quotes = {"NSE:RELIANCE": {
            "ltp": 2850.0, "volume": 1_200_000,
            "bid": 2849.5, "ask": 2850.5,
        }}
        await validator._inject_corrections(corrections, quotes)
        validator._dispatcher.broadcast_tick.assert_called_once()
        tick = validator._dispatcher.broadcast_tick.call_args[0][0]
        assert tick.price == 2850.0
        assert tick.symbol == "NSE:RELIANCE"


class TestSkipConditions:
    @pytest.mark.asyncio
    async def test_skip_no_positions(self, validator):
        """No open positions -> no API calls."""
        validator._get_position_symbols = AsyncMock(return_value=[])
        result = await validator.run_cycle()
        assert result["symbols_checked"] == 0
        validator._broker_adapter.get_quote.assert_not_called()

    @pytest.mark.asyncio
    async def test_handles_broker_token_expired(self, validator):
        """Broker adapter raises -> skip gracefully."""
        validator._get_position_symbols = AsyncMock(
            return_value=["NSE:RELIANCE"],
        )
        validator._broker_adapter.get_quote = MagicMock(
            side_effect=Exception("Token expired"),
        )
        result = await validator.run_cycle()
        assert result["errors"] == 1
```

### Step 2: Run tests to verify they fail

Run: `cd services/feed-processor && python -m pytest tests/test_quote_validator.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.processing.quote_validator'`

### Step 3: Write the implementation

Create `services/feed-processor/src/processing/quote_validator.py`:

```python
"""Quote Validator — intra-day tick correction via broker REST quotes.

Polls broker quote API every 30s for symbols with open positions.
Compares quote LTP/volume against last dispatched tick. If divergence
exceeds threshold, injects a synthetic correction NormalizedTick into
the dispatcher pipeline so indicators and strategies self-correct.

Quant desk pattern: "golden tick" from secondary source.
QCLAW Q-Adapter layer (reads Redis, calls broker REST, dispatches ticks).
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone

from ..models import NormalizedTick

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))

# Market hours: 09:15-15:30 IST
_MARKET_OPEN_H, _MARKET_OPEN_M = 9, 15
_MARKET_CLOSE_H, _MARKET_CLOSE_M = 15, 30


def _is_market_hours() -> bool:
    """Check if current time is within NSE market hours."""
    now = datetime.now(IST)
    if now.weekday() >= 5:  # Sat/Sun
        return False
    market_open = now.replace(hour=_MARKET_OPEN_H, minute=_MARKET_OPEN_M, second=0)
    market_close = now.replace(hour=_MARKET_CLOSE_H, minute=_MARKET_CLOSE_M, second=0)
    return market_open <= now <= market_close


class QuoteValidator:
    """Validates live tick stream against broker REST quotes.

    Runs as a background task in the feed processor. Detects divergence
    between tick-derived state and broker-confirmed quotes, injecting
    correction ticks when thresholds are exceeded.
    """

    def __init__(
        self,
        dispatcher,
        redis_manager,
        broker_adapter,
        *,
        ltp_threshold_pct: float = 0.1,
        volume_threshold_pct: float = 5.0,
        poll_interval_s: float = 30.0,
    ) -> None:
        self._dispatcher = dispatcher
        self._redis_manager = redis_manager
        self._broker_adapter = broker_adapter
        self._ltp_threshold_pct = ltp_threshold_pct
        self._volume_threshold_pct = volume_threshold_pct
        self._poll_interval_s = poll_interval_s

        # Tracking state (updated by processor on each tick dispatch)
        self._last_prices: dict[str, float] = {}
        self._last_volumes: dict[str, int] = {}

        self._shutdown = False
        self._cycle_count = 0

    def update_last_price(self, symbol: str, price: float, volume: int = 0) -> None:
        """Called by processor after dispatching each tick."""
        self._last_prices[symbol] = price
        if volume > 0:
            self._last_volumes[symbol] = volume

    async def _get_position_symbols(self) -> list[str]:
        """Read symbols with open positions from Redis DB 2."""
        try:
            redis = await self._redis_manager.get(2)
            data = await redis.get("engine:positions")
            if not data:
                return []
            import orjson
            positions = orjson.loads(data)
            if isinstance(positions, dict):
                return [s for s, p in positions.items()
                        if isinstance(p, dict) and p.get("quantity", 0) != 0]
            return []
        except Exception:
            logger.warning("QuoteValidator: failed to read positions from Redis")
            return []

    def _detect_divergences(
        self, quotes: dict[str, dict],
    ) -> list[dict]:
        """Compare quotes against last known tick state."""
        corrections: list[dict] = []
        for symbol, quote in quotes.items():
            ltp = quote.get("ltp", 0.0)
            volume = quote.get("volume", 0)

            # LTP divergence
            last_price = self._last_prices.get(symbol)
            if last_price and last_price > 0 and ltp > 0:
                dev_pct = abs(ltp - last_price) / last_price * 100
                if dev_pct > self._ltp_threshold_pct:
                    corrections.append({
                        "symbol": symbol, "field": "ltp",
                        "old": last_price, "new": ltp,
                        "deviation_pct": dev_pct,
                    })
                    continue  # Don't double-flag same symbol

            # Volume divergence
            last_vol = self._last_volumes.get(symbol, 0)
            if last_vol > 0 and volume > 0:
                vol_dev = abs(volume - last_vol) / last_vol * 100
                if vol_dev > self._volume_threshold_pct:
                    corrections.append({
                        "symbol": symbol, "field": "volume",
                        "old": last_vol, "new": volume,
                        "deviation_pct": vol_dev,
                    })
        return corrections

    async def _inject_corrections(
        self,
        corrections: list[dict],
        quotes: dict[str, dict],
    ) -> int:
        """Inject correction ticks into the dispatcher pipeline."""
        injected = 0
        for corr in corrections:
            symbol = corr["symbol"]
            quote = quotes.get(symbol, {})
            ltp = quote.get("ltp", 0.0)
            if ltp <= 0:
                continue

            tick = NormalizedTick(
                symbol=symbol,
                timestamp=int(time.time() * 1000),
                price=ltp,
                volume=quote.get("volume", 0),
                bid=quote.get("bid", ltp),
                ask=quote.get("ask", ltp),
                sequence=0,
            )
            try:
                await self._dispatcher.broadcast_tick(tick)
                self._last_prices[symbol] = ltp
                if quote.get("volume", 0) > 0:
                    self._last_volumes[symbol] = quote["volume"]
                injected += 1
                logger.info(
                    "QuoteValidator: correction tick injected for %s "
                    "(%s: %.2f -> %.2f, dev=%.2f%%)",
                    symbol, corr["field"], corr["old"], corr["new"],
                    corr["deviation_pct"],
                )
            except Exception:
                logger.exception("QuoteValidator: failed to inject tick for %s", symbol)
        return injected

    async def run_cycle(self) -> dict:
        """Execute one validation cycle."""
        self._cycle_count += 1
        result = {"symbols_checked": 0, "corrections": 0, "errors": 0}

        symbols = await self._get_position_symbols()
        if not symbols:
            return result

        try:
            quotes = self._broker_adapter.get_quote(symbols)
            result["symbols_checked"] = len(quotes)
        except Exception:
            logger.warning("QuoteValidator: broker quote API failed")
            result["errors"] = 1
            return result

        corrections = self._detect_divergences(quotes)
        if corrections:
            injected = await self._inject_corrections(corrections, quotes)
            result["corrections"] = injected

        return result

    async def run(self) -> None:
        """Main loop — polls every poll_interval_s during market hours."""
        logger.info(
            "QuoteValidator started (interval=%.0fs, ltp_threshold=%.1f%%, vol_threshold=%.1f%%)",
            self._poll_interval_s, self._ltp_threshold_pct, self._volume_threshold_pct,
        )
        while not self._shutdown:
            try:
                if _is_market_hours():
                    await self.run_cycle()
                await asyncio.sleep(self._poll_interval_s)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("QuoteValidator: unexpected error in run loop")
                await asyncio.sleep(self._poll_interval_s)
        logger.info("QuoteValidator stopped after %d cycles", self._cycle_count)

    def stop(self) -> None:
        """Signal the run loop to stop."""
        self._shutdown = True
```

### Step 4: Wire into processor.py

In `services/feed-processor/src/processing/processor.py`, add after the regime poller task (after line 187):

```python
# Quote validator -- intra-day correction ticks from broker REST quotes
from .quote_validator import QuoteValidator
self._quote_validator = QuoteValidator(
    dispatcher=self._dispatcher,
    redis_manager=self._redis_manager,
    broker_adapter=self._broker_mgr.active_adapter if self._broker_mgr else None,
    poll_interval_s=30.0,
)
quote_task = asyncio.create_task(self._quote_validator.run())
self._background_tasks.add(quote_task)
quote_task.add_done_callback(self._background_tasks.discard)
```

Also, in `_process_tick()` after dispatching (around line 415), add:

```python
# Update quote validator tracking
if hasattr(self, '_quote_validator') and self._quote_validator:
    self._quote_validator.update_last_price(tick.symbol, tick.price, tick.volume)
```

### Step 5: Run tests to verify they pass

Run: `cd services/feed-processor && python -m pytest tests/test_quote_validator.py -v`
Expected: 6 passed

Run: `cd services/feed-processor && python -m pytest tests/ -v`
Expected: 131 passed (125 existing + 6 new)

### Step 6: Commit

```bash
git add services/feed-processor/src/processing/quote_validator.py \
       services/feed-processor/tests/test_quote_validator.py \
       services/feed-processor/src/processing/processor.py
git commit -m "feat(scout): QuoteValidator — intra-day correction ticks from broker quotes (6 tests)"
```

---

## Task 2: Intra-Day DB Reconciliation (Worker)

**Files:**
- Create: `services/worker/src/tasks/reconciliation_tasks.py`
- Create: `services/worker/tests/test_reconciliation_tasks.py`
- Modify: `services/worker/src/tasks/__init__.py:17`
- Modify: `services/worker/src/celery_app.py:241`

### Step 1: Write the failing tests

Create `services/worker/tests/test_reconciliation_tasks.py`:

```python
"""Tests for intra-day OHLCV reconciliation task."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

IST = timezone(timedelta(hours=5, minutes=30))


def _make_async_cm(obj):
    """Create async context manager mock for pool.acquire()."""
    cm = AsyncMock()
    cm.__aenter__ = AsyncMock(return_value=obj)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


class TestTierSelection:
    def test_tier1_every_cycle(self):
        """Tier 1 symbols (positions) fetched every cycle."""
        from src.tasks.reconciliation_tasks import _select_tier_symbols
        result = _select_tier_symbols(
            cycle=0,
            position_symbols=["NSE:RELIANCE", "NSE:TCS"],
            strategy_symbols=["NSE:HDFCBANK", "NSE:INFY"],
        )
        assert set(result) == {"NSE:RELIANCE", "NSE:TCS"}

    def test_tier2_every_3rd_cycle(self):
        """Tier 2 symbols added every 3rd cycle (0-indexed: cycle 2, 5, 8...)."""
        from src.tasks.reconciliation_tasks import _select_tier_symbols
        result = _select_tier_symbols(
            cycle=2,
            position_symbols=["NSE:RELIANCE"],
            strategy_symbols=["NSE:HDFCBANK", "NSE:INFY"],
        )
        assert set(result) == {"NSE:RELIANCE", "NSE:HDFCBANK", "NSE:INFY"}

    def test_tier2_deduplicates(self):
        """Symbols in both tiers appear only once."""
        from src.tasks.reconciliation_tasks import _select_tier_symbols
        result = _select_tier_symbols(
            cycle=2,
            position_symbols=["NSE:RELIANCE"],
            strategy_symbols=["NSE:RELIANCE", "NSE:INFY"],
        )
        assert len(result) == 2
        assert set(result) == {"NSE:RELIANCE", "NSE:INFY"}


class TestCandleComparison:
    def test_broker_overwrite_corrects_candle(self):
        """Discrepant candle fully overwritten (not GREATEST/LEAST)."""
        from src.tasks.reconciliation_tasks import _compare_candles
        live = {"o": 100, "h": 104, "l": 100, "c": 103, "v": 48000}
        broker = {"o": 100, "h": 105, "l": 99, "c": 103, "v": 50000}
        corrections = _compare_candles("NSE:RELIANCE", live, broker, threshold_pct=0.1)
        fields = {c["field"] for c in corrections}
        assert "h" in fields  # 104 vs 105
        assert "l" in fields  # 100 vs 99
        assert "v" in fields  # 48000 vs 50000

    def test_no_correction_within_threshold(self):
        """Candles within threshold -> no correction."""
        from src.tasks.reconciliation_tasks import _compare_candles
        live = {"o": 100.0, "h": 105.0, "l": 99.0, "c": 103.0, "v": 50000}
        broker = {"o": 100.0, "h": 105.05, "l": 99.0, "c": 103.0, "v": 50100}
        corrections = _compare_candles("NSE:RELIANCE", live, broker, threshold_pct=0.1)
        assert len(corrections) == 0


class TestCorrectionLogging:
    @pytest.mark.asyncio
    async def test_correction_logged_to_data_quality(self):
        """Correction record written to data_quality table."""
        from src.tasks.reconciliation_tasks import _log_correction
        conn = AsyncMock()
        correction = {
            "symbol": "NSE:RELIANCE", "field": "h",
            "old": 104.0, "new": 105.0, "deviation_pct": 0.96,
            "candle_ts": datetime.now(IST),
        }
        await _log_correction(conn, correction)
        conn.execute.assert_called_once()
        sql = conn.execute.call_args[0][0]
        assert "data_quality" in sql


class TestPublish:
    @pytest.mark.asyncio
    async def test_publishes_recon_corrections(self):
        """Correction published to recon:corrections Redis channel."""
        from src.tasks.reconciliation_tasks import _publish_correction
        redis = AsyncMock()
        correction = {
            "symbol": "NSE:RELIANCE", "field": "h",
            "old": 104.0, "new": 105.0, "candle_ts": "2026-03-09T10:15:00+05:30",
        }
        await _publish_correction(redis, correction)
        redis.publish.assert_called_once()
        channel = redis.publish.call_args[0][0]
        assert channel == "recon:corrections"


class TestSkipConditions:
    @pytest.mark.asyncio
    async def test_skip_weekend(self):
        """Task returns early on weekends."""
        from src.tasks.reconciliation_tasks import _reconcile_intraday_async
        with patch("src.tasks.reconciliation_tasks._is_trading_time", return_value=False):
            result = await _reconcile_intraday_async(
                dsn="postgresql://test", redis_url="redis://test", cycle=0,
            )
        assert result["skipped"] is True
```

### Step 2: Run tests to verify they fail

Run: `cd services/worker && python -m pytest tests/test_reconciliation_tasks.py -v`
Expected: FAIL — `ModuleNotFoundError`

### Step 3: Write the implementation

Create `services/worker/src/tasks/reconciliation_tasks.py`:

```python
"""Intra-day OHLCV reconciliation — tiered broker candle fetch + DB overwrite.

Fetches today's 1m candles from broker REST API for tiered symbol sets.
Compares against DB ohlcv_1m. Overwrites discrepant candles (broker
authoritative). Logs corrections to data_quality table. Publishes
corrections to recon:corrections Redis channel.

Tier 1 (every 5 min): symbols with open positions
Tier 2 (every 15 min): all active strategy symbols

QCLAW Q-Worker layer.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from datetime import datetime, timedelta, timezone

import orjson

from ..celery_app import app

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))

TIER2_EVERY_N_CYCLES = 3  # Every 3rd cycle = every 15 min at 5-min intervals
RATE_LIMIT_GAP_S = 0.15  # Min gap between broker API calls
PRICE_THRESHOLD_PCT = 0.1
VOLUME_THRESHOLD_PCT = 5.0


def _is_trading_time() -> bool:
    """Check if current time is within NSE market hours (weekday, 09:20-15:35)."""
    now = datetime.now(IST)
    if now.weekday() >= 5:
        return False
    market_start = now.replace(hour=9, minute=20, second=0, microsecond=0)
    market_end = now.replace(hour=15, minute=35, second=0, microsecond=0)
    return market_start <= now <= market_end


def _select_tier_symbols(
    cycle: int,
    position_symbols: list[str],
    strategy_symbols: list[str],
) -> list[str]:
    """Select symbols for this cycle based on tier rules."""
    symbols = set(position_symbols)  # Tier 1: always
    if cycle % TIER2_EVERY_N_CYCLES == (TIER2_EVERY_N_CYCLES - 1):
        symbols.update(strategy_symbols)  # Tier 2: every Nth cycle
    return list(symbols)


def _compare_candles(
    symbol: str,
    live: dict,
    broker: dict,
    threshold_pct: float = PRICE_THRESHOLD_PCT,
) -> list[dict]:
    """Compare live-aggregated vs broker candle. Return list of corrections."""
    corrections: list[dict] = []
    for field in ("o", "h", "l", "c"):
        live_val = float(live.get(field, 0))
        broker_val = float(broker.get(field, 0))
        if live_val > 0 and broker_val > 0:
            dev = abs(broker_val - live_val) / live_val * 100
            if dev > threshold_pct:
                corrections.append({
                    "symbol": symbol, "field": field,
                    "old": live_val, "new": broker_val,
                    "deviation_pct": round(dev, 4),
                })
    # Volume check
    live_vol = int(live.get("v", 0))
    broker_vol = int(broker.get("v", 0))
    if live_vol > 0 and broker_vol > 0:
        vol_dev = abs(broker_vol - live_vol) / live_vol * 100
        if vol_dev > VOLUME_THRESHOLD_PCT:
            corrections.append({
                "symbol": symbol, "field": "v",
                "old": live_vol, "new": broker_vol,
                "deviation_pct": round(vol_dev, 4),
            })
    return corrections


async def _log_correction(conn, correction: dict) -> None:
    """Write correction record to data_quality table."""
    await conn.execute(
        """
        INSERT INTO market_data.data_quality (ts, symbol, metric_name, metric_value, metadata)
        VALUES (NOW(), $1, 'recon_correction', $2, $3)
        """,
        correction["symbol"],
        correction["deviation_pct"],
        orjson.dumps({
            "field": correction["field"],
            "old": correction["old"],
            "new": correction["new"],
            "candle_ts": str(correction.get("candle_ts", "")),
        }).decode(),
    )


async def _publish_correction(redis, correction: dict) -> None:
    """Publish correction to recon:corrections channel."""
    payload = {
        "symbol": correction["symbol"],
        "field": correction["field"],
        "old": correction["old"],
        "new": correction["new"],
        "candle_ts": str(correction.get("candle_ts", "")),
    }
    await redis.publish("recon:corrections", orjson.dumps(payload))


async def _get_position_symbols(redis_url: str) -> list[str]:
    """Read symbols with open positions from Redis DB 2."""
    try:
        import redis.asyncio as aioredis
    except ImportError:
        return []
    client = aioredis.from_url(f"{redis_url}/2", decode_responses=False)
    try:
        data = await client.get("engine:positions")
        if not data:
            return []
        positions = orjson.loads(data)
        if isinstance(positions, dict):
            return [s for s, p in positions.items()
                    if isinstance(p, dict) and p.get("quantity", 0) != 0]
        return []
    except Exception:
        logger.warning("Reconciliation: failed to read positions")
        return []
    finally:
        await client.aclose()


async def _get_strategy_symbols(dsn: str) -> list[str]:
    """Get all unique symbols from active strategies."""
    import asyncpg
    pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=2, command_timeout=10)
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT parameters FROM strategies WHERE is_active = true",
            )
        symbols: set[str] = set()
        for row in rows:
            params = orjson.loads(row["parameters"]) if row["parameters"] else {}
            for s in params.get("symbols", []):
                symbols.add(s)
        return list(symbols)
    finally:
        await pool.close()


async def _fetch_broker_candles(
    symbol: str, broker: str, credentials: dict,
) -> list[dict]:
    """Fetch today's 1m candles from broker REST API."""
    now = datetime.now(IST)
    today_open = now.replace(hour=9, minute=15, second=0, microsecond=0)

    if broker == "fyers":
        from .historical_data import _fetch_fyers_candles
        return await _fetch_fyers_candles(
            symbol, today_open, now, resolution="1",
            app_id=credentials.get("app_id", ""),
            access_token=credentials.get("access_token", ""),
        )
    elif broker == "zerodha":
        from .historical_data import _fetch_zerodha_candles
        return await _fetch_zerodha_candles(
            credentials.get("instrument_token", ""),
            today_open, now, interval="minute",
            api_key=credentials.get("api_key", ""),
            access_token=credentials.get("access_token", ""),
        )
    else:
        logger.warning("Reconciliation: unsupported broker %s", broker)
        return []


async def _get_broker_credentials(redis_url: str) -> tuple[str, dict]:
    """Read active broker session from IdentityService (Redis DB 2)."""
    try:
        import redis.asyncio as aioredis
    except ImportError:
        return "", {}
    client = aioredis.from_url(f"{redis_url}/2", decode_responses=True)
    try:
        for broker in ("fyers", "zerodha", "upstox", "shoonya"):
            data = await client.get(f"identity:session:{broker}")
            if data:
                session = orjson.loads(data)
                return broker, session.get("metadata", {})
        return "", {}
    except Exception:
        logger.warning("Reconciliation: failed to read broker credentials")
        return "", {}
    finally:
        await client.aclose()


async def _reconcile_intraday_async(
    dsn: str,
    redis_url: str,
    cycle: int,
) -> dict:
    """Core async logic for intra-day reconciliation."""
    if not _is_trading_time():
        return {"skipped": True, "reason": "outside_market_hours"}

    result = {"skipped": False, "symbols": 0, "corrections": 0, "errors": 0}

    # Get broker credentials
    broker, credentials = await _get_broker_credentials(redis_url)
    if not broker:
        logger.warning("Reconciliation: no active broker session")
        return {**result, "skipped": True, "reason": "no_broker_token"}

    # Get tier symbols
    position_syms = await _get_position_symbols(redis_url)
    strategy_syms = []
    if cycle % TIER2_EVERY_N_CYCLES == (TIER2_EVERY_N_CYCLES - 1):
        strategy_syms = await _get_strategy_symbols(dsn)

    symbols = _select_tier_symbols(cycle, position_syms, strategy_syms)
    if not symbols:
        return result

    result["symbols"] = len(symbols)

    # Connect to DB
    import asyncpg
    pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=2, command_timeout=15)

    # Connect to Redis for pub/sub
    try:
        import redis.asyncio as aioredis
    except ImportError:
        aioredis = None
    redis_client = None
    if aioredis:
        redis_client = aioredis.from_url(f"{redis_url}/2", decode_responses=False)

    try:
        from .historical_data import _normalize_symbol
        now = datetime.now(IST)
        today_open = now.replace(hour=9, minute=15, second=0, microsecond=0)

        for symbol in symbols:
            try:
                # Fetch broker candles
                candles = await _fetch_broker_candles(symbol, broker, credentials)
                if not candles:
                    continue

                norm_symbol = _normalize_symbol(symbol)

                async with pool.acquire() as conn:
                    for candle in candles:
                        candle_ts = datetime.fromtimestamp(candle["timestamp"], tz=IST)

                        # Get existing candle from DB
                        row = await conn.fetchrow(
                            """
                            SELECT o, h, l, c, v FROM market_data.ohlcv_1m
                            WHERE symbol = $1 AND ts = $2
                            """,
                            norm_symbol, candle_ts,
                        )

                        if row is None:
                            # Missing candle — insert
                            await conn.execute(
                                """
                                INSERT INTO market_data.ohlcv_1m (ts, symbol, o, h, l, c, v)
                                VALUES ($1, $2, $3, $4, $5, $6, $7)
                                ON CONFLICT (ts, symbol) DO NOTHING
                                """,
                                candle_ts, norm_symbol,
                                candle["open"], candle["high"],
                                candle["low"], candle["close"],
                                candle["volume"],
                            )
                            result["corrections"] += 1
                            continue

                        # Compare
                        live = dict(row)
                        broker_candle = {
                            "o": candle["open"], "h": candle["high"],
                            "l": candle["low"], "c": candle["close"],
                            "v": candle["volume"],
                        }
                        corrections = _compare_candles(
                            norm_symbol, live, broker_candle,
                        )

                        if corrections:
                            # Full broker overwrite
                            await conn.execute(
                                """
                                UPDATE market_data.ohlcv_1m
                                SET o = $3, h = $4, l = $5, c = $6, v = $7
                                WHERE symbol = $1 AND ts = $2
                                """,
                                norm_symbol, candle_ts,
                                candle["open"], candle["high"],
                                candle["low"], candle["close"],
                                candle["volume"],
                            )

                            for corr in corrections:
                                corr["candle_ts"] = candle_ts
                                await _log_correction(conn, corr)
                                if redis_client:
                                    await _publish_correction(redis_client, corr)

                            result["corrections"] += len(corrections)

                # Rate limit between symbols
                await asyncio.sleep(RATE_LIMIT_GAP_S)

            except Exception:
                logger.exception("Reconciliation: error for %s", symbol)
                result["errors"] += 1

    finally:
        await pool.close()
        if redis_client:
            await redis_client.aclose()

    logger.info(
        "Reconciliation cycle %d: %d symbols, %d corrections, %d errors",
        cycle, result["symbols"], result["corrections"], result["errors"],
    )
    return result


# Module-level cycle counter (persists across task invocations in same worker)
_cycle_counter = 0


@app.task(name="worker.reconcile_intraday", bind=True, max_retries=1)
def reconcile_intraday(self) -> dict:
    """Celery task: intra-day tiered OHLCV reconciliation."""
    global _cycle_counter
    dsn = os.getenv(
        "DATABASE_URL",
        "postgresql://chetak:change-me-local@vault:5432/trading_db",
    )
    redis_url = os.getenv("REDIS_URL", "redis://pulse:6379")

    result = asyncio.run(
        _reconcile_intraday_async(dsn, redis_url, _cycle_counter),
    )
    _cycle_counter += 1
    return result
```

### Step 4: Wire into Celery Beat + task registry

In `services/worker/src/tasks/__init__.py`, add `reconciliation_tasks` to the import tuple (before the closing paren on line 18):

```python
    reconciliation_tasks,
```

In `services/worker/src/celery_app.py`, add before line 242 (inside `beat_schedule`):

```python
    "reconcile-intraday": {
        "task": "worker.reconcile_intraday",
        "schedule": 300.0,  # Every 5 minutes
        "options": {"queue": "data"},
    },
```

Add task route before line 272 (inside `task_routes`):

```python
    "worker.reconcile_intraday": {"queue": "data"},
```

### Step 5: Run tests to verify they pass

Run: `cd services/worker && python -m pytest tests/test_reconciliation_tasks.py -v`
Expected: 8 passed

Run: `cd services/worker && python -m pytest tests/ -v`
Expected: 158 passed (150 existing + 8 new)

### Step 6: Commit

```bash
git add services/worker/src/tasks/reconciliation_tasks.py \
       services/worker/tests/test_reconciliation_tasks.py \
       services/worker/src/tasks/__init__.py \
       services/worker/src/celery_app.py
git commit -m "feat(worker): intra-day tiered OHLCV reconciliation — broker overwrite + data_quality audit (8 tests)"
```

---

## Task 3: Documentation Phase 1 — Archive Stale Files

**Files:**
- Move: 70+ files from `docs/design/`, `docs/progress/`, `docs/plans/`, `docs/learnings/`, `docs/enhancements/`, `docs/security/`, `docs/tdd/` → `docs/archive/`

### Step 1: Archive mega design docs

```bash
cd /c/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system

# Create archive subdirs
mkdir -p docs/archive/design docs/archive/progress docs/archive/plans docs/archive/learnings docs/archive/enhancements docs/archive/security docs/archive/tdd

# Move 8 mega design docs (932K combined)
git mv docs/design/SYSTEM_ARCHITECTURE.md docs/archive/design/
git mv docs/design/STRATEGY_ENGINE_ARCHITECTURE.md docs/archive/design/
git mv docs/design/OMS_ARCHITECTURE.md docs/archive/design/
git mv docs/design/MARKET_DATA_FEED_ARCHITECTURE.md docs/archive/design/
git mv docs/design/FRONTEND_ARCHITECTURE.md docs/archive/design/
git mv docs/design/WORKER_ARCHITECTURE.md docs/archive/design/
git mv docs/design/ML_MODULE_ARCHITECTURE.md docs/archive/design/
git mv docs/design/AI_ML_ARCHITECTURE.md docs/archive/design/

# Move 3 stale analysis docs (136K)
git mv docs/design/CODE_PATTERN_ANALYSIS.md docs/archive/design/
git mv docs/design/DOMAIN_ANALYSIS.md docs/archive/design/
git mv docs/design/DOMAIN_GROUPING.md docs/archive/design/

# Move duplicate architecture diagrams
git mv docs/design/ARCHITECTURE_DIAGRAMS.md docs/archive/design/

# Move TDD doc
git mv docs/tdd/ docs/archive/tdd/

# Move all progress logs
git mv docs/progress/* docs/archive/progress/

# Move completed plans (keep only active/recent ones)
# Keep: 2026-03-09 plans (current), anything with "design" in name
# Move the rest

# Move learnings, enhancements, security
git mv docs/learnings/* docs/archive/learnings/
git mv docs/enhancements/* docs/archive/enhancements/
git mv docs/security/* docs/archive/security/
```

**Note**: The implementer should check which plan files are still active before moving. Keep the 2026-03-09 plans and the intelligence-center plan. Move everything dated before 2026-03-06.

### Step 2: Verify no broken references

```bash
grep -r "docs/design/SYSTEM_ARCHITECTURE" CLAUDE.md docs/ services/ --include="*.md" | grep -v archive
grep -r "docs/progress/" CLAUDE.md docs/ services/ --include="*.md" | grep -v archive
grep -r "docs/learnings/" CLAUDE.md docs/ services/ --include="*.md" | grep -v archive
```

Fix any references found to point to `docs/archive/` or remove them.

### Step 3: Commit

```bash
git add -A docs/
git commit -m "docs: Phase 1 — archive 70+ stale files (mega-docs, progress logs, completed plans)"
```

---

## Task 4: Documentation Phase 2 — Consolidate

**Files:**
- Delete: `.specs/` (9 files)
- Delete: `docs/architecture/` (18 files) — after merging into DATA_FLOWS.md
- Delete: `docs/broker-documentation/` (26 files) — after extracting to BROKER_REFERENCE.md
- Delete: `docs/README.md`, `OTEL_AUDIT.md`
- Create: `docs/BROKER_REFERENCE.md`
- Modify: `docs/DATA_FLOWS.md`
- Modify: `CLAUDE.md`

### Step 1: Extract unique content from .specs/ into CLAUDE.md

Read each `.specs/` file. Extract any content not already in root CLAUDE.md. The key unique items are typically:
- `.specs/project/STATE.md` — recent decisions, lessons learned (add as "Project Status" section in CLAUDE.md)
- `.specs/project/ROADMAP.md` — milestone status (merge into IMPLEMENTATION_STATUS.md)

### Step 2: Merge architecture flows into DATA_FLOWS.md

Read each `docs/architecture/*.md` file. Extract the Mermaid diagrams and essential flow descriptions. Add as new sections in `docs/DATA_FLOWS.md`.

### Step 3: Consolidate broker docs

Read `docs/broker-documentation/*/SUMMARY.md` files. Create a single `docs/BROKER_REFERENCE.md` with:
- Rate limits per broker
- Auth flows (1 paragraph each)
- Key API endpoints table
- SDK gotchas

### Step 4: Remove consolidated sources

```bash
git rm -r .specs/
git rm -r docs/architecture/
git rm -r docs/broker-documentation/
git rm docs/README.md
git mv OTEL_AUDIT.md docs/archive/
```

### Step 5: Verify and commit

```bash
# Count active docs
find docs/ -name "*.md" -not -path "*/archive/*" | wc -l
# Expected: ~25-30

git add -A
git commit -m "docs: Phase 2 — consolidate .specs/, architecture flows, broker docs into living references"
```

---

## Task 5: Documentation Phase 3 — Update Living Docs

**Files:**
- Modify: `docs/TECHNICAL_SPEC.md`
- Modify: `docs/DATA_FLOWS.md`
- Modify: `docs/design/IMPLEMENTATION_STATUS.md`
- Modify: `docs/SYSTEM_PRINCIPLES.md`
- Modify: `CLAUDE.md`
- Modify: `services/worker/CLAUDE.md`
- Modify: `services/feed-processor/CLAUDE.md`

### Step 1: Update TECHNICAL_SPEC.md

Add module entries for:
- `StrategyAllocator` (strategy-engine analytics/)
- `AutoPilotTask` (worker tasks/)
- `ReconciliationTask` (worker tasks/)
- `QuoteValidator` (feed-processor processing/)
- `Intelligence Center API` (backend endpoints/)
- `DailyOHLCProvider` (strategy-engine data/)
- 8 cash equity strategies

### Step 2: Update DATA_FLOWS.md

Add sections for:
- AutoPilot Redis keys (`autopilot:snapshot:{date}`, `autopilot:log:{date}`, `autopilot:config` in DB 3)
- Intelligence API data flow
- Reconciliation data flow (quote validator → dispatcher, worker → ohlcv_1m → data_quality)
- `recon:corrections` pub/sub channel

### Step 3: Update IMPLEMENTATION_STATUS.md

Mark complete:
- Intelligence Center + AutoPilot
- Cash Equity Strategies (8)
- DailyOHLC Wiring
- Intra-Day Reconciliation + Quote Validator

### Step 4: Update root CLAUDE.md

- Add `reconcile-intraday` to Beat schedule table
- Add `recon:corrections` to Redis Pub/Sub Channels table
- Add QuoteValidator to Common Workflow Quick Reference
- Update test counts (after all tests pass)

### Step 5: Update service CLAUDE.md files

- `services/worker/CLAUDE.md`: Add reconciliation task docs, update test count
- `services/feed-processor/CLAUDE.md`: Add QuoteValidator docs, update test count

### Step 6: Run doc verification

```bash
bash scripts/sync-doc-values.sh --check
bash scripts/doc-lint.sh
```

### Step 7: Commit

```bash
git add CLAUDE.md docs/TECHNICAL_SPEC.md docs/DATA_FLOWS.md \
       docs/design/IMPLEMENTATION_STATUS.md docs/SYSTEM_PRINCIPLES.md \
       services/worker/CLAUDE.md services/feed-processor/CLAUDE.md
git commit -m "docs: Phase 3 — update living docs for Intelligence Center, reconciliation, cash equity strategies"
```

---

## Task 6: Final Verification

### Step 1: Run all test suites

```bash
cd services/feed-processor && python -m pytest tests/ -v  # Expected: 131
cd services/worker && python -m pytest tests/ -v           # Expected: 158
cd services/backend && python -m pytest tests/ -v          # Expected: 436
cd services/strategy-engine && python -m pytest tests/ -v  # Expected: 434
cd services/frontend && npm test                            # Expected: 496
```

### Step 2: Run lint

```bash
ruff check --config pyproject.toml services/ packages/
```

### Step 3: Count active docs

```bash
find docs/ -name "*.md" -not -path "*/archive/*" | wc -l
# Expected: ~25-30
```

### Step 4: Update MEMORY.md with final state

---

## Summary

| Task | Files | Tests | Commit |
|------|-------|-------|--------|
| 1. QuoteValidator (Scout) | 3 (1 new, 1 new test, 1 modify) | +6 | `feat(scout): QuoteValidator` |
| 2. DB Reconciliation (Worker) | 4 (1 new, 1 new test, 2 modify) | +8 | `feat(worker): intra-day reconciliation` |
| 3. Doc Phase 1: Archive | ~70 files moved | 0 | `docs: Phase 1 — archive stale` |
| 4. Doc Phase 2: Consolidate | ~55 files deleted, 2 created/modified | 0 | `docs: Phase 2 — consolidate` |
| 5. Doc Phase 3: Update | 7 files modified | 0 | `docs: Phase 3 — update living docs` |
| 6. Final Verification | 0 | 0 | — |

**Expected test totals**: 2,225 + 6 + 8 = **2,239**
**Expected active docs**: ~30 (down from ~350)
