# Phase 1: Foundation — Feed Deviation Redesign + Auto Self-Backtesting

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Replace the feed processor's flat 20%/200% deviation threshold with per-asset-class thresholds using enriched tick metadata, and add nightly auto-backtesting with degradation alerts.

**Architecture:** NormalizedTick gets 8 new fields (with defaults for backward compat). A pure-function DEVIATION_MATRIX replaces hardcoded thresholds. InstrumentMetadataCache reads instrument data from Redis DB 3 (where InstrumentSyncer stores it). Processor enriches ticks before validation. Auto-backtesting runs via Celery Beat at 16:30 IST, iterating active strategies, storing rankings in Redis DB 3, and alerting on Sharpe/DD degradation via Telegram.

**Tech Stack:** Python 3.12, dataclasses (frozen/slots), pytest, asyncio, Redis (aioredis), Celery Beat

**Source Design:** `docs/plans/2026-03-01-solid-quant-indian-market-design.md` — Phase 1

---

## Context

### Current State

**Feed processor validation** (`services/feed-processor/src/processing/processor.py:183-235`):
- 5 checks: price>0, volume>=0, timestamp freshness, bid<=ask, price deviation
- Price deviation: flat 20% for equities, 200% for options (CE/PE/`-OPT` suffix)
- No per-asset-class thresholds, no regime awareness, no prev_close anchor
- **ZERO direct unit tests** for `_validate_tick()` — only exercised implicitly with valid ticks

**NormalizedTick** (`packages/chetak-models/src/chetak_models/tick.py`):
- 9 fields: symbol, timestamp, price, volume, bid, ask, broker, sequence, received_at
- No instrument metadata (segment, lot_size, prev_close, circuit limits)

**InstrumentSyncer** (`packages/chetak-infra-common/src/chetak_infra_common/instrument_sync.py`):
- Already stores `Instrument` records in Redis DB 3 with 48h TTL
- Keys: `instruments:{exchange}:{symbol}`, fields: symbol, exchange, instrument_type, lot_size, tick_size, segment, etc.
- Feed processor does NOT read from it yet

**BacktestEngine** (`services/simulation/src/backtesting/engine.py`):
- Fully functional async engine with `run(config) -> BacktestResult`
- Stores results in Redis DB 3 only (`backtest:result:{uuid}`), NOT in DB table
- 11 registered strategies in `STRATEGY_REGISTRY`
- No auto-run, no ranking, no degradation detection

**RegimeDetector** (`packages/chetak-strategies/src/chetak_strategies/regime/detector.py`):
- Pure math Q-Logic: ATR ratio + ADX + MA → 5 regimes
- `on_tick(symbol, price, volume)` → `MarketRegime` enum
- Not connected to feed processor or Redis pub/sub

### Pre-Existing Code to Reuse

- `detect_segment()` in `services/backend/src/oms/risk/margin_rates.py` — regex-based EQ/FO/OPT detection. **Cannot import from feed-processor** (different service). We'll create a standalone pure function.
- `InstrumentSyncer` + `Instrument` dataclass in `chetak-infra-common` — already stores metadata in Redis DB 3
- `RegimeDetector` + `MarketRegime` enum in `chetak-strategies` — pure math, importable from any service
- `BacktestEngine` + `BacktestConfig` + `BacktestResult` in `services/simulation/src/backtesting/engine.py`
- `STRATEGY_REGISTRY` in `packages/chetak-strategies` — lists all 11 active strategies
- `nse_holidays.py` in `services/worker/src/tasks/` — `is_market_window()` for trading day checks

---

## Task 1: Extend NormalizedTick with 8 Metadata Fields

**Files:**
- Modify: `packages/chetak-models/src/chetak_models/tick.py:28-44`
- Modify: `packages/chetak-models/tests/test_serialization.py`

**Why:** All downstream enrichment depends on these fields existing with safe defaults. Adding with defaults = zero breakage for existing 20+ call sites.

### Step 1: Write the failing test

In `packages/chetak-models/tests/test_serialization.py`, add a new test class:

```python
class TestNormalizedTickMetadataFields:
    """Verify 8 new metadata fields exist with correct defaults."""

    def test_default_values(self) -> None:
        tick = NormalizedTick(
            symbol="NSE:RELIANCE",
            timestamp=1707580800000,
            price=2456.75,
            volume=1234567,
        )
        assert tick.oi == 0
        assert tick.prev_close == 0.0
        assert tick.instrument_type == ""
        assert tick.lot_size == 1
        assert tick.tick_size == 0.05
        assert tick.upper_circuit == 0.0
        assert tick.lower_circuit == 0.0
        assert tick.exchange == ""

    def test_explicit_values_roundtrip(self) -> None:
        tick = NormalizedTick(
            symbol="NFO:NIFTY25MAR25000CE",
            timestamp=1707580800000,
            price=200.0,
            volume=500000,
            oi=12500000,
            prev_close=185.0,
            instrument_type="CE",
            lot_size=50,
            tick_size=0.05,
            upper_circuit=0.0,
            lower_circuit=0.0,
            exchange="NFO",
        )
        assert tick.oi == 12500000
        assert tick.prev_close == 185.0
        assert tick.instrument_type == "CE"
        assert tick.lot_size == 50
        assert tick.exchange == "NFO"

    def test_frozen_immutability(self) -> None:
        tick = NormalizedTick(
            symbol="NSE:TCS", timestamp=1707580800000,
            price=3500.0, volume=100000,
        )
        import pytest
        with pytest.raises(AttributeError):
            tick.oi = 999  # type: ignore[misc]
```

### Step 2: Run test to verify it fails

Run: `cd packages/chetak-models && python -m pytest tests/test_serialization.py::TestNormalizedTickMetadataFields -v`
Expected: FAIL — `TypeError: __init__() got an unexpected keyword argument 'oi'`

### Step 3: Add the 8 fields to NormalizedTick

In `packages/chetak-models/src/chetak_models/tick.py`, after `received_at` (line 44), add:

```python
    # ── Metadata fields (enriched by feed processor from InstrumentMetadataCache) ──
    oi: int = 0                    # open interest (derivatives only)
    prev_close: float = 0.0       # previous day close price
    instrument_type: str = ""     # EQ, FUT, CE, PE (from instrument cache)
    lot_size: int = 1             # contract/lot size
    tick_size: float = 0.05       # minimum price increment
    upper_circuit: float = 0.0    # upper circuit limit price (0 = no limit)
    lower_circuit: float = 0.0    # lower circuit limit price (0 = no limit)
    exchange: str = ""            # exchange segment: NSE, BSE, NFO, CDS, MCX
```

### Step 4: Run tests to verify they pass

Run: `cd packages/chetak-models && python -m pytest tests/ -v`
Expected: 8 passed (5 existing + 3 new)

### Step 5: Run full feed-processor tests to verify backward compat

Run: `cd services/feed-processor && python -m pytest tests/ -v`
Expected: 46 passed (all existing fixtures use defaults — new fields are optional)

### Step 6: Lint

Run: `ruff check --config pyproject.toml packages/chetak-models/src/ packages/chetak-models/tests/`

### Step 7: Commit

```
feat(models): add 8 metadata fields to NormalizedTick

Adds oi, prev_close, instrument_type, lot_size, tick_size,
upper_circuit, lower_circuit, exchange — all with defaults.
Zero breakage for existing 20+ call sites. 3 new tests.
```

---

## Task 2: Create `deviation_thresholds.py` — Per-Asset-Class Threshold Matrix

**Files:**
- Create: `services/feed-processor/src/processing/deviation_thresholds.py`
- Create: `services/feed-processor/tests/test_deviation_thresholds.py`

**Why:** Pure-function module (SRP, QCLAW Q-Logic) that replaces the hardcoded 20%/200% deviation logic with a 22-row matrix keyed by asset class. Dict-based for OCP (overrides parameter).

### Step 1: Write the failing tests

```python
# services/feed-processor/tests/test_deviation_thresholds.py
"""Tests for per-asset-class deviation threshold lookup."""
from __future__ import annotations

import pytest

from src.processing.deviation_thresholds import (
    AssetClass,
    classify_asset,
    get_deviation_threshold,
    classify_option_tier,
    OptionPriceTier,
)


class TestClassifyAsset:
    """Classify a symbol + instrument_type into an asset class."""

    def test_equity_default(self) -> None:
        assert classify_asset("NSE:RELIANCE", instrument_type="EQ") == AssetClass.EQ_LARGE

    def test_equity_with_market_cap(self) -> None:
        assert classify_asset("NSE:RELIANCE", instrument_type="EQ", market_cap_tier="MID") == AssetClass.EQ_MID

    def test_equity_small_cap(self) -> None:
        assert classify_asset("NSE:SOME_STOCK", instrument_type="EQ", market_cap_tier="SMALL") == AssetClass.EQ_SMALL

    def test_equity_micro_cap(self) -> None:
        assert classify_asset("NSE:MICRO_CO", instrument_type="EQ", market_cap_tier="MICRO") == AssetClass.EQ_MICRO

    def test_index_symbol(self) -> None:
        assert classify_asset("NSE:NIFTY 50", instrument_type="EQ", exchange="NSE") == AssetClass.INDEX

    def test_index_futures(self) -> None:
        assert classify_asset("NFO:NIFTY25MARFUT", instrument_type="FUT", exchange="NFO") == AssetClass.INDEX_FUT

    def test_stock_futures(self) -> None:
        assert classify_asset("NFO:RELIANCE25MARFUT", instrument_type="FUT", exchange="NFO") == AssetClass.STOCK_FUT

    def test_call_option(self) -> None:
        result = classify_asset("NFO:NIFTY25MAR25000CE", instrument_type="CE", exchange="NFO")
        assert result in (AssetClass.INDEX_OPT_ATM, AssetClass.INDEX_OPT_PENNY,
                          AssetClass.INDEX_OPT_LOW, AssetClass.INDEX_OPT_MID,
                          AssetClass.INDEX_OPT_HIGH)

    def test_put_option(self) -> None:
        result = classify_asset("NFO:BANKNIFTY25MAR50000PE", instrument_type="PE", exchange="NFO")
        assert result in (AssetClass.INDEX_OPT_ATM, AssetClass.INDEX_OPT_PENNY,
                          AssetClass.INDEX_OPT_LOW, AssetClass.INDEX_OPT_MID,
                          AssetClass.INDEX_OPT_HIGH)

    def test_stock_option(self) -> None:
        result = classify_asset("NFO:RELIANCE25MAR2500CE", instrument_type="CE",
                                exchange="NFO", is_index_underlying=False)
        assert result in (AssetClass.STOCK_OPT_PENNY, AssetClass.STOCK_OPT_LOW,
                          AssetClass.STOCK_OPT_MID, AssetClass.STOCK_OPT_HIGH)

    def test_currency(self) -> None:
        assert classify_asset("CDS:USDINR25MARFUT", instrument_type="FUT", exchange="CDS") == AssetClass.CURRENCY

    def test_commodity(self) -> None:
        assert classify_asset("MCX:GOLD25MARFUT", instrument_type="FUT", exchange="MCX") == AssetClass.COMMODITY

    def test_unknown_fallback(self) -> None:
        assert classify_asset("XXX:UNKNOWN", instrument_type="") == AssetClass.UNKNOWN

    def test_asm_stock(self) -> None:
        assert classify_asset("NSE:ASM_STOCK", instrument_type="EQ", is_asm=True) == AssetClass.EQ_ASM

    def test_icemen_not_option(self) -> None:
        """Symbols containing CE/PE but not matching option pattern."""
        assert classify_asset("NSE:ICEMEN", instrument_type="EQ") == AssetClass.EQ_LARGE


class TestClassifyOptionTier:
    """Classify options by premium level (price tier)."""

    def test_penny_option(self) -> None:
        assert classify_option_tier(2.50) == OptionPriceTier.PENNY

    def test_low_premium(self) -> None:
        assert classify_option_tier(25.0) == OptionPriceTier.LOW

    def test_mid_premium(self) -> None:
        assert classify_option_tier(120.0) == OptionPriceTier.MID

    def test_high_premium(self) -> None:
        assert classify_option_tier(500.0) == OptionPriceTier.HIGH

    def test_zero_price_penny(self) -> None:
        assert classify_option_tier(0.05) == OptionPriceTier.PENNY


class TestGetDeviationThreshold:
    """Threshold lookup by asset class."""

    def test_equity_large_cap(self) -> None:
        assert get_deviation_threshold(AssetClass.EQ_LARGE) == 10.0

    def test_equity_small_cap(self) -> None:
        assert get_deviation_threshold(AssetClass.EQ_SMALL) == 20.0

    def test_index(self) -> None:
        assert get_deviation_threshold(AssetClass.INDEX) == 5.0

    def test_penny_option_very_wide(self) -> None:
        assert get_deviation_threshold(AssetClass.INDEX_OPT_PENNY) == 500.0

    def test_stock_fut(self) -> None:
        assert get_deviation_threshold(AssetClass.STOCK_FUT) == 15.0

    def test_asm_tight(self) -> None:
        assert get_deviation_threshold(AssetClass.EQ_ASM) == 5.0

    def test_currency_tight(self) -> None:
        assert get_deviation_threshold(AssetClass.CURRENCY) == 3.0

    def test_unknown_fallback(self) -> None:
        assert get_deviation_threshold(AssetClass.UNKNOWN) == 20.0

    def test_override_takes_precedence(self) -> None:
        custom = {AssetClass.EQ_LARGE: 50.0}
        assert get_deviation_threshold(AssetClass.EQ_LARGE, overrides=custom) == 50.0

    def test_regime_multiplier(self) -> None:
        # Crisis regime doubles the threshold
        assert get_deviation_threshold(AssetClass.EQ_LARGE, regime_multiplier=2.0) == 20.0
```

### Step 2: Run test to verify it fails

Run: `cd services/feed-processor && python -m pytest tests/test_deviation_thresholds.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.processing.deviation_thresholds'`

### Step 3: Write the implementation

```python
# services/feed-processor/src/processing/deviation_thresholds.py
"""Per-asset-class price deviation thresholds.

Pure functions — no infra imports, no state. QCLAW Q-Logic layer.

Replaces the hardcoded 20%/200% deviation logic in processor.py with
a 22-row matrix keyed by asset class. Supports overrides (OCP) and
regime-based multipliers.

Indian market context:
- NSE equities: ±20% circuit limit (10% for ASM/GSM)
- Nifty 50 / large-cap: highly liquid, tick-to-tick >10% is suspicious
- Penny options (₹<5): routinely move 500%+ intraday
- Index: MWCB at -10%/-15%/-20% from prev close
"""
from __future__ import annotations

from enum import Enum

__all__ = [
    "AssetClass",
    "OptionPriceTier",
    "classify_asset",
    "classify_option_tier",
    "get_deviation_threshold",
]

# Well-known index symbols (NSE). Used to distinguish index vs stock derivatives.
_INDEX_SYMBOLS = frozenset({
    "NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX", "BANKEX",
    "NIFTY 50", "NIFTY BANK", "NIFTY FIN SERVICE", "NIFTY MID SELECT",
})


class AssetClass(str, Enum):
    """22-row asset classification for deviation thresholds."""

    # Equity tiers by market cap
    EQ_LARGE = "eq_large"       # Nifty 50 / top 100
    EQ_MID = "eq_mid"           # Nifty Midcap 150
    EQ_SMALL = "eq_small"       # Nifty Smallcap 250
    EQ_MICRO = "eq_micro"       # Below smallcap
    EQ_ASM = "eq_asm"           # Additional Surveillance Measure
    # Index
    INDEX = "index"             # Nifty 50, Sensex, etc.
    # Futures
    INDEX_FUT = "index_fut"
    STOCK_FUT = "stock_fut"
    # Index options by premium tier
    INDEX_OPT_PENNY = "index_opt_penny"   # Premium ≤ ₹5
    INDEX_OPT_LOW = "index_opt_low"       # ₹5 < Premium ≤ ₹50
    INDEX_OPT_MID = "index_opt_mid"       # ₹50 < Premium ≤ ₹200
    INDEX_OPT_HIGH = "index_opt_high"     # Premium > ₹200
    INDEX_OPT_ATM = "index_opt_atm"       # Placeholder (resolved to tier)
    # Stock options by premium tier
    STOCK_OPT_PENNY = "stock_opt_penny"
    STOCK_OPT_LOW = "stock_opt_low"
    STOCK_OPT_MID = "stock_opt_mid"
    STOCK_OPT_HIGH = "stock_opt_high"
    # Other segments
    CURRENCY = "currency"       # CDS segment
    COMMODITY = "commodity"     # MCX segment
    UNKNOWN = "unknown"


class OptionPriceTier(str, Enum):
    """Option premium tier classification."""

    PENNY = "penny"     # ≤ ₹5
    LOW = "low"         # ₹5 - ₹50
    MID = "mid"         # ₹50 - ₹200
    HIGH = "high"       # > ₹200


# ── Deviation Matrix ────────────────────────────────────────────────
# Max allowed tick-to-tick price deviation (%).
# Values are conservative — real circuit limits may be tighter.
_DEVIATION_MATRIX: dict[AssetClass, float] = {
    AssetClass.EQ_LARGE: 10.0,
    AssetClass.EQ_MID: 15.0,
    AssetClass.EQ_SMALL: 20.0,
    AssetClass.EQ_MICRO: 20.0,
    AssetClass.EQ_ASM: 5.0,
    AssetClass.INDEX: 5.0,
    AssetClass.INDEX_FUT: 8.0,
    AssetClass.STOCK_FUT: 15.0,
    AssetClass.INDEX_OPT_PENNY: 500.0,
    AssetClass.INDEX_OPT_LOW: 200.0,
    AssetClass.INDEX_OPT_MID: 100.0,
    AssetClass.INDEX_OPT_HIGH: 50.0,
    AssetClass.INDEX_OPT_ATM: 150.0,
    AssetClass.STOCK_OPT_PENNY: 500.0,
    AssetClass.STOCK_OPT_LOW: 200.0,
    AssetClass.STOCK_OPT_MID: 100.0,
    AssetClass.STOCK_OPT_HIGH: 50.0,
    AssetClass.CURRENCY: 3.0,
    AssetClass.COMMODITY: 10.0,
    AssetClass.UNKNOWN: 20.0,
}

_FALLBACK_THRESHOLD = 20.0


def classify_option_tier(price: float) -> OptionPriceTier:
    """Classify option by current premium (price level). Pure function.

    Indian market context:
    - Penny options (₹0.05 - ₹5): routinely jump 300-500%
    - ATM options (₹50-₹200): typical 20-50% intraday range
    - Deep ITM (₹200+): tracks underlying, tighter deviation
    """
    if price <= 5.0:
        return OptionPriceTier.PENNY
    if price <= 50.0:
        return OptionPriceTier.LOW
    if price <= 200.0:
        return OptionPriceTier.MID
    return OptionPriceTier.HIGH


def _is_index_symbol(symbol: str) -> bool:
    """Check if the base symbol is a well-known index."""
    # Strip exchange prefix (NSE:NIFTY → NIFTY)
    base = symbol.split(":", 1)[-1] if ":" in symbol else symbol
    # Strip suffix for derivatives (NIFTY25MAR25000CE → NIFTY)
    for idx_name in _INDEX_SYMBOLS:
        if base.startswith(idx_name) or base == idx_name:
            return True
    return False


def classify_asset(
    symbol: str,
    instrument_type: str = "",
    exchange: str = "",
    market_cap_tier: str = "",
    is_asm: bool = False,
    is_index_underlying: bool | None = None,
    price: float = 0.0,
) -> AssetClass:
    """Classify a symbol into one of 22 asset classes. Pure function.

    Args:
        symbol: Full symbol string (e.g., "NSE:RELIANCE", "NFO:NIFTY25MAR25000CE")
        instrument_type: EQ, FUT, CE, PE (from instrument cache or tick metadata)
        exchange: NSE, BSE, NFO, CDS, MCX
        market_cap_tier: LARGE, MID, SMALL, MICRO (equity only)
        is_asm: Whether stock is under Additional Surveillance Measure
        is_index_underlying: Override for index detection. None = auto-detect.
        price: Current premium (for option tier classification)
    """
    itype = instrument_type.upper()
    exch = exchange.upper()

    # Currency / Commodity — by exchange
    if exch == "CDS":
        return AssetClass.CURRENCY
    if exch == "MCX":
        return AssetClass.COMMODITY

    # Options — CE or PE
    if itype in ("CE", "PE"):
        is_index = is_index_underlying if is_index_underlying is not None else _is_index_symbol(symbol)
        tier = classify_option_tier(price) if price > 0 else OptionPriceTier.MID
        if is_index:
            return {
                OptionPriceTier.PENNY: AssetClass.INDEX_OPT_PENNY,
                OptionPriceTier.LOW: AssetClass.INDEX_OPT_LOW,
                OptionPriceTier.MID: AssetClass.INDEX_OPT_MID,
                OptionPriceTier.HIGH: AssetClass.INDEX_OPT_HIGH,
            }[tier]
        return {
            OptionPriceTier.PENNY: AssetClass.STOCK_OPT_PENNY,
            OptionPriceTier.LOW: AssetClass.STOCK_OPT_LOW,
            OptionPriceTier.MID: AssetClass.STOCK_OPT_MID,
            OptionPriceTier.HIGH: AssetClass.STOCK_OPT_HIGH,
        }[tier]

    # Futures
    if itype == "FUT":
        if _is_index_symbol(symbol):
            return AssetClass.INDEX_FUT
        return AssetClass.STOCK_FUT

    # Index (equity-like but for index tickers)
    base = symbol.split(":", 1)[-1] if ":" in symbol else symbol
    if base in _INDEX_SYMBOLS:
        return AssetClass.INDEX

    # Equity
    if is_asm:
        return AssetClass.EQ_ASM

    tier_map = {
        "LARGE": AssetClass.EQ_LARGE,
        "MID": AssetClass.EQ_MID,
        "SMALL": AssetClass.EQ_SMALL,
        "MICRO": AssetClass.EQ_MICRO,
    }
    return tier_map.get(market_cap_tier.upper(), AssetClass.EQ_LARGE)


def get_deviation_threshold(
    asset_class: AssetClass,
    overrides: dict[AssetClass, float] | None = None,
    regime_multiplier: float = 1.0,
) -> float:
    """Look up max allowed tick-to-tick deviation (%). Pure function.

    Args:
        asset_class: From ``classify_asset()``
        overrides: Optional override dict (OCP)
        regime_multiplier: Scale factor from RegimeDetector (e.g., 2.0 in CRISIS)
    """
    if overrides and asset_class in overrides:
        base = overrides[asset_class]
    else:
        base = _DEVIATION_MATRIX.get(asset_class, _FALLBACK_THRESHOLD)
    return base * regime_multiplier
```

### Step 4: Run tests to verify they pass

Run: `cd services/feed-processor && python -m pytest tests/test_deviation_thresholds.py -v`
Expected: 27 passed

### Step 5: Lint

Run: `ruff check --config pyproject.toml services/feed-processor/src/processing/deviation_thresholds.py services/feed-processor/tests/test_deviation_thresholds.py`

### Step 6: Commit

```
feat(scout): add deviation_thresholds.py — 22-row asset class matrix

Pure-function module with classify_asset(), classify_option_tier(),
and get_deviation_threshold(). Replaces hardcoded 20%/200% deviation
logic. Supports overrides (OCP) and regime multipliers. 27 tests.
```

---

## Task 3: Create `instrument_metadata_cache.py`

**Files:**
- Create: `services/feed-processor/src/processing/instrument_metadata_cache.py`
- Create: `services/feed-processor/tests/test_instrument_metadata_cache.py`

**Why:** The processor needs fast O(1) lookups for instrument metadata (instrument_type, lot_size, prev_close, circuit limits) to enrich ticks before validation. Reads from Redis DB 3 where InstrumentSyncer stores data.

### Step 1: Write the failing tests

```python
# services/feed-processor/tests/test_instrument_metadata_cache.py
"""Tests for InstrumentMetadataCache — fast instrument lookup for tick enrichment."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.processing.instrument_metadata_cache import InstrumentMetadata, InstrumentMetadataCache


@pytest.fixture
def mock_redis_manager():
    """Mock RedisManager that returns a mock client for DB 3."""
    manager = MagicMock()
    client = AsyncMock()
    manager.get = AsyncMock(return_value=client)
    return manager, client


class TestInstrumentMetadataCache:
    @pytest.mark.asyncio
    async def test_get_from_redis_hit(self, mock_redis_manager) -> None:
        manager, client = mock_redis_manager
        client.hgetall = AsyncMock(return_value={
            b"symbol": b"RELIANCE",
            b"exchange": b"NSE",
            b"instrument_type": b"EQ",
            b"lot_size": b"1",
            b"tick_size": b"0.05",
            b"segment": b"equity",
        })
        cache = InstrumentMetadataCache(redis_manager=manager)
        meta = await cache.get("NSE:RELIANCE")
        assert meta is not None
        assert meta.instrument_type == "EQ"
        assert meta.lot_size == 1
        assert meta.exchange == "NSE"

    @pytest.mark.asyncio
    async def test_get_from_local_cache(self, mock_redis_manager) -> None:
        """Second call should use local dict, not Redis."""
        manager, client = mock_redis_manager
        client.hgetall = AsyncMock(return_value={
            b"symbol": b"TCS",
            b"exchange": b"NSE",
            b"instrument_type": b"EQ",
            b"lot_size": b"1",
            b"tick_size": b"0.05",
        })
        cache = InstrumentMetadataCache(redis_manager=manager)
        await cache.get("NSE:TCS")
        await cache.get("NSE:TCS")
        # Only one Redis call
        assert client.hgetall.call_count == 1

    @pytest.mark.asyncio
    async def test_get_miss_returns_none(self, mock_redis_manager) -> None:
        manager, client = mock_redis_manager
        client.hgetall = AsyncMock(return_value={})
        cache = InstrumentMetadataCache(redis_manager=manager)
        meta = await cache.get("NSE:UNKNOWN_SYMBOL")
        assert meta is None

    @pytest.mark.asyncio
    async def test_get_graceful_on_redis_error(self, mock_redis_manager) -> None:
        manager, client = mock_redis_manager
        client.hgetall = AsyncMock(side_effect=ConnectionError("Redis down"))
        cache = InstrumentMetadataCache(redis_manager=manager)
        meta = await cache.get("NSE:RELIANCE")
        assert meta is None  # fail-open: don't crash

    @pytest.mark.asyncio
    async def test_refresh_clears_local_cache(self, mock_redis_manager) -> None:
        manager, client = mock_redis_manager
        client.hgetall = AsyncMock(return_value={
            b"symbol": b"RELIANCE", b"exchange": b"NSE",
            b"instrument_type": b"EQ", b"lot_size": b"1", b"tick_size": b"0.05",
        })
        cache = InstrumentMetadataCache(redis_manager=manager)
        await cache.get("NSE:RELIANCE")
        cache.refresh()
        await cache.get("NSE:RELIANCE")
        assert client.hgetall.call_count == 2

    def test_metadata_dataclass_defaults(self) -> None:
        meta = InstrumentMetadata(symbol="NSE:X", exchange="NSE", instrument_type="EQ")
        assert meta.lot_size == 1
        assert meta.tick_size == 0.05
        assert meta.prev_close == 0.0
        assert meta.upper_circuit == 0.0
        assert meta.lower_circuit == 0.0
        assert meta.market_cap_tier == ""
        assert meta.is_asm is False

    @pytest.mark.asyncio
    async def test_bulk_warmup(self, mock_redis_manager) -> None:
        """Warmup preloads cache for a list of symbols."""
        manager, client = mock_redis_manager
        client.hgetall = AsyncMock(return_value={
            b"symbol": b"RELIANCE", b"exchange": b"NSE",
            b"instrument_type": b"EQ", b"lot_size": b"1", b"tick_size": b"0.05",
        })
        cache = InstrumentMetadataCache(redis_manager=manager)
        await cache.warmup(["NSE:RELIANCE", "NSE:TCS"])
        assert client.hgetall.call_count == 2
```

### Step 2: Run test to verify it fails

Run: `cd services/feed-processor && python -m pytest tests/test_instrument_metadata_cache.py -v`
Expected: FAIL — `ModuleNotFoundError`

### Step 3: Write the implementation

```python
# services/feed-processor/src/processing/instrument_metadata_cache.py
"""Fast instrument metadata cache for tick enrichment.

Reads from Redis DB 3 where InstrumentSyncer stores instrument data.
Local dict cache avoids per-tick Redis lookups. Refreshed on
``instruments:updated`` pub/sub or explicit ``refresh()`` call.

QCLAW Q-Adapter layer (reads from Redis).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

__all__ = ["InstrumentMetadata", "InstrumentMetadataCache"]

logger = logging.getLogger(__name__)

_REDIS_DB = 3  # Cache/Sim DB — matches InstrumentSyncer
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

    def __init__(self, redis_manager=None, db_index: int = _REDIS_DB) -> None:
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
        """Clear local cache — next access re-fetches from Redis."""
        self._cache.clear()

    async def _fetch_from_redis(self, symbol: str) -> InstrumentMetadata | None:
        """Fetch instrument data from Redis DB 3. Fail-open on errors."""
        if self._redis_manager is None:
            return None
        try:
            client = await self._redis_manager.get(self._db_index)
            # InstrumentSyncer key format: instruments:{exchange}:{symbol}
            # But we receive "NSE:RELIANCE" — split to build key
            parts = symbol.split(":", 1)
            if len(parts) == 2:
                exchange, sym = parts
                redis_key = f"{_KEY_PREFIX}{exchange}:{sym}"
            else:
                redis_key = f"{_KEY_PREFIX}:{symbol}"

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
```

### Step 4: Run tests

Run: `cd services/feed-processor && python -m pytest tests/test_instrument_metadata_cache.py -v`
Expected: 8 passed

### Step 5: Lint

Run: `ruff check --config pyproject.toml services/feed-processor/src/processing/instrument_metadata_cache.py services/feed-processor/tests/test_instrument_metadata_cache.py`

### Step 6: Commit

```
feat(scout): add InstrumentMetadataCache for tick enrichment

O(1) instrument metadata lookup backed by Redis DB 3. Local dict
cache avoids per-tick Redis hits. Fail-open on errors. 8 tests.
```

---

## Task 4: Wire Tick Enrichment + New Validation into Processor

**Files:**
- Modify: `services/feed-processor/src/processing/processor.py:62-91` (constructor), `:183-235` (validation)
- Create: `services/feed-processor/tests/test_tick_validation.py`

**Why:** Replace the hardcoded 20%/200% deviation logic with the new per-asset-class thresholds. Enrich ticks with metadata before validation. Add direct unit tests for `_validate_tick()` (currently zero).

### Step 1: Write comprehensive validation tests

```python
# services/feed-processor/tests/test_tick_validation.py
"""Direct tests for processor._validate_tick() — previously zero coverage."""
from __future__ import annotations

import time
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.models import NormalizedTick
from src.processing.processor import OptimizedFeedProcessor


def _make_tick(
    symbol: str = "NSE:RELIANCE",
    price: float = 2500.0,
    volume: int = 100000,
    timestamp: int | None = None,
    bid: float = 0.0,
    ask: float = 0.0,
    instrument_type: str = "",
    exchange: str = "",
    prev_close: float = 0.0,
) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=timestamp or int(time.time() * 1000),
        price=price,
        volume=volume,
        bid=bid,
        ask=ask,
        broker="test",
        instrument_type=instrument_type,
        exchange=exchange,
        prev_close=prev_close,
    )


@pytest.fixture
def processor():
    """Minimal processor for validation testing."""
    p = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
    p._last_prices = {}
    p._max_price_deviation_pct = 20.0
    p._instrument_cache = None
    return p


class TestBasicValidation:
    """Existing checks: price, volume, timestamp, bid/ask."""

    def test_valid_tick_passes(self, processor) -> None:
        tick = _make_tick()
        assert processor._validate_tick(tick) is True

    def test_negative_price_rejected(self, processor) -> None:
        tick = _make_tick(price=-100.0)
        assert processor._validate_tick(tick) is False

    def test_zero_price_rejected(self, processor) -> None:
        tick = _make_tick(price=0.0)
        assert processor._validate_tick(tick) is False

    def test_negative_volume_rejected(self, processor) -> None:
        tick = _make_tick(volume=-1)
        assert processor._validate_tick(tick) is False

    def test_future_timestamp_rejected(self, processor) -> None:
        future_ms = int(time.time() * 1000) + 60_000  # 1 min ahead
        tick = _make_tick(timestamp=future_ms)
        assert processor._validate_tick(tick) is False

    def test_clock_skew_tolerance_5s(self, processor) -> None:
        """Ticks 4s in the future should pass (5s tolerance)."""
        near_future_ms = int(time.time() * 1000) + 4_000
        tick = _make_tick(timestamp=near_future_ms)
        assert processor._validate_tick(tick) is True

    def test_bid_gt_ask_rejected(self, processor) -> None:
        tick = _make_tick(bid=2500.0, ask=2499.0)
        assert processor._validate_tick(tick) is False

    def test_bid_eq_ask_passes(self, processor) -> None:
        tick = _make_tick(bid=2500.0, ask=2500.0)
        assert processor._validate_tick(tick) is True


class TestAssetClassDeviation:
    """Per-asset-class deviation thresholds (new behavior)."""

    def test_equity_large_cap_10pct_threshold(self, processor) -> None:
        """First tick sets baseline, second tick >10% is rejected."""
        processor._last_prices["NSE:RELIANCE"] = 2500.0
        tick = _make_tick(symbol="NSE:RELIANCE", price=2800.0,
                          instrument_type="EQ", exchange="NSE")  # 12% deviation
        assert processor._validate_tick(tick) is False

    def test_equity_large_cap_within_threshold(self, processor) -> None:
        processor._last_prices["NSE:RELIANCE"] = 2500.0
        tick = _make_tick(symbol="NSE:RELIANCE", price=2700.0,
                          instrument_type="EQ", exchange="NSE")  # 8% deviation
        assert processor._validate_tick(tick) is True

    def test_penny_option_500pct_threshold(self, processor) -> None:
        """Penny options (price ≤₹5) allow up to 500% deviation."""
        processor._last_prices["NFO:NIFTY25MAR25000CE"] = 2.0
        tick = _make_tick(symbol="NFO:NIFTY25MAR25000CE", price=10.0,
                          instrument_type="CE", exchange="NFO")  # 400% deviation
        assert processor._validate_tick(tick) is True

    def test_index_5pct_threshold(self, processor) -> None:
        processor._last_prices["NSE:NIFTY 50"] = 25000.0
        tick = _make_tick(symbol="NSE:NIFTY 50", price=26500.0,
                          instrument_type="EQ", exchange="NSE")  # 6% deviation
        assert processor._validate_tick(tick) is False

    def test_no_instrument_type_falls_back_to_default(self, processor) -> None:
        """When instrument_type is empty, use old-style detection."""
        processor._last_prices["NSE:UNKNOWN"] = 100.0
        tick = _make_tick(symbol="NSE:UNKNOWN", price=125.0)  # 25% deviation
        assert processor._validate_tick(tick) is False

    def test_first_tick_always_passes(self, processor) -> None:
        """No prior price → no deviation check."""
        tick = _make_tick(symbol="NSE:NEW_SYMBOL", price=9999.0)
        assert processor._validate_tick(tick) is True

    def test_currency_3pct_threshold(self, processor) -> None:
        processor._last_prices["CDS:USDINR25MARFUT"] = 83.50
        tick = _make_tick(symbol="CDS:USDINR25MARFUT", price=86.50,
                          instrument_type="FUT", exchange="CDS")  # ~3.6%
        assert processor._validate_tick(tick) is False


class TestDualAnchorValidation:
    """Validate vs both prev_close AND prev_tick (dual-anchor)."""

    def test_vs_prev_close_large_gap_rejected(self, processor) -> None:
        """If tick deviates >20% from prev_close, reject even if close to prev_tick."""
        processor._last_prices["NSE:RELIANCE"] = 3000.0  # prev tick
        tick = _make_tick(
            symbol="NSE:RELIANCE", price=3050.0,
            prev_close=2500.0,  # 22% above prev_close
            instrument_type="EQ", exchange="NSE",
        )
        # 1.6% from prev_tick (OK) but 22% from prev_close (suspicious)
        assert processor._validate_tick(tick) is False

    def test_vs_prev_close_within_range_passes(self, processor) -> None:
        processor._last_prices["NSE:RELIANCE"] = 2550.0
        tick = _make_tick(
            symbol="NSE:RELIANCE", price=2600.0,
            prev_close=2500.0,
            instrument_type="EQ", exchange="NSE",
        )
        # 4% from prev_close, 2% from prev_tick → both OK
        assert processor._validate_tick(tick) is True

    def test_prev_close_zero_skips_check(self, processor) -> None:
        """If prev_close is 0 (not enriched), only check vs prev_tick."""
        processor._last_prices["NSE:RELIANCE"] = 2500.0
        tick = _make_tick(symbol="NSE:RELIANCE", price=2520.0,
                          prev_close=0.0, instrument_type="EQ", exchange="NSE")
        assert processor._validate_tick(tick) is True
```

### Step 2: Run test to verify it fails

Run: `cd services/feed-processor && python -m pytest tests/test_tick_validation.py -v`
Expected: FAIL — missing `_instrument_cache` attribute or deviation threshold mismatch

### Step 3: Update processor.py `_validate_tick()` method

Replace the price deviation section in `processor.py:216-234` with:

```python
        # Price deviation — per-asset-class thresholds
        last_price = self._last_prices.get(tick.symbol)
        if last_price is not None and last_price > 0:
            deviation_pct = abs(tick.price - last_price) / last_price * 100

            # Classify asset and get threshold
            from src.processing.deviation_thresholds import (
                AssetClass,
                classify_asset,
                get_deviation_threshold,
            )

            if tick.instrument_type:
                asset_class = classify_asset(
                    tick.symbol,
                    instrument_type=tick.instrument_type,
                    exchange=tick.exchange,
                    price=tick.price,
                )
            else:
                # Fallback: old-style detection for un-enriched ticks
                is_option = (
                    tick.symbol.endswith("CE")
                    or tick.symbol.endswith("PE")
                    or "-OPT" in tick.symbol
                )
                asset_class = AssetClass.UNKNOWN if not is_option else AssetClass.INDEX_OPT_MID

            max_dev = get_deviation_threshold(asset_class)

            if deviation_pct > max_dev:
                TICKS_REJECTED.labels(reason="price_deviation").inc()
                logger.warning(
                    "Tick rejected: price deviation %.1f%% for %s [%s] "
                    "(last=%.2f, current=%.2f, max=%.1f%%)",
                    deviation_pct, tick.symbol, asset_class.value,
                    last_price, tick.price, max_dev,
                )
                return False

        # Dual-anchor: vs prev_close (if enriched)
        if tick.prev_close > 0 and tick.price > 0:
            close_deviation_pct = abs(tick.price - tick.prev_close) / tick.prev_close * 100
            # prev_close anchor uses 2x the asset-class threshold (gaps are wider)
            from src.processing.deviation_thresholds import classify_asset, get_deviation_threshold
            if tick.instrument_type:
                ac = classify_asset(tick.symbol, instrument_type=tick.instrument_type,
                                    exchange=tick.exchange, price=tick.price)
            else:
                ac = AssetClass.UNKNOWN
            max_close_dev = get_deviation_threshold(ac) * 2.0
            if close_deviation_pct > max_close_dev:
                TICKS_REJECTED.labels(reason="prev_close_deviation").inc()
                logger.warning(
                    "Tick rejected: %.1f%% from prev_close for %s (close=%.2f, price=%.2f, max=%.1f%%)",
                    close_deviation_pct, tick.symbol, tick.prev_close, tick.price, max_close_dev,
                )
                return False

        # Update last valid price
        self._last_prices[tick.symbol] = tick.price
        return True
```

Also add `self._instrument_cache = None` in `__init__` (after `_last_prices`).

### Step 4: Run tests

Run: `cd services/feed-processor && python -m pytest tests/test_tick_validation.py tests/test_deviation_thresholds.py -v`
Expected: All pass

### Step 5: Run ALL feed-processor tests

Run: `cd services/feed-processor && python -m pytest tests/ -v`
Expected: ~60+ passed (46 existing + ~14 new validation tests)

### Step 6: Lint

Run: `ruff check --config pyproject.toml services/feed-processor/src/processing/processor.py`

### Step 7: Commit

```
feat(scout): per-asset-class deviation thresholds + dual-anchor validation

Replaces hardcoded 20%/200% with 22-row DEVIATION_MATRIX. Equity
large-cap uses 10%, penny options 500%, index 5%. Dual-anchor check
validates vs both prev_tick and prev_close. 14 new validation tests.
```

---

## Task 5: Wire Tick Enrichment from InstrumentMetadataCache

**Files:**
- Modify: `services/feed-processor/src/processing/processor.py:237-299` (`_process_tick`)
- Modify: `services/feed-processor/src/processing/processor.py:102-153` (`start`)
- Create: `services/feed-processor/tests/test_tick_enrichment.py`

**Why:** Before validating, the processor must enrich each tick with instrument metadata so the new deviation thresholds can classify it correctly.

### Step 1: Write enrichment tests

```python
# services/feed-processor/tests/test_tick_enrichment.py
"""Tests for tick enrichment in the processing pipeline."""
from __future__ import annotations

import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.models import NormalizedTick
from src.processing.instrument_metadata_cache import InstrumentMetadata


def _make_tick(symbol: str = "NSE:RELIANCE", price: float = 2500.0) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=int(time.time() * 1000),
        price=price,
        volume=100000,
        broker="test",
    )


class TestTickEnrichment:
    @pytest.mark.asyncio
    async def test_enriches_instrument_type(self) -> None:
        """Tick gets instrument_type from cache before validation."""
        from src.processing.processor import OptimizedFeedProcessor

        p = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        p._last_prices = {}
        p._max_price_deviation_pct = 20.0
        p._instrument_cache = MagicMock()
        p._instrument_cache.get = AsyncMock(return_value=InstrumentMetadata(
            symbol="NSE:RELIANCE", exchange="NSE", instrument_type="EQ",
            lot_size=1, prev_close=2450.0,
        ))

        tick = _make_tick()
        enriched = await p._enrich_tick(tick)
        assert enriched.instrument_type == "EQ"
        assert enriched.exchange == "NSE"
        assert enriched.prev_close == 2450.0

    @pytest.mark.asyncio
    async def test_enrichment_preserves_original_fields(self) -> None:
        from src.processing.processor import OptimizedFeedProcessor

        p = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        p._instrument_cache = MagicMock()
        p._instrument_cache.get = AsyncMock(return_value=InstrumentMetadata(
            symbol="NSE:TCS", exchange="NSE", instrument_type="EQ",
        ))

        tick = _make_tick(symbol="NSE:TCS", price=3500.0)
        enriched = await p._enrich_tick(tick)
        assert enriched.symbol == "NSE:TCS"
        assert enriched.price == 3500.0
        assert enriched.volume == 100000

    @pytest.mark.asyncio
    async def test_enrichment_cache_miss_returns_unenriched(self) -> None:
        from src.processing.processor import OptimizedFeedProcessor

        p = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        p._instrument_cache = MagicMock()
        p._instrument_cache.get = AsyncMock(return_value=None)

        tick = _make_tick()
        enriched = await p._enrich_tick(tick)
        assert enriched.instrument_type == ""  # default

    @pytest.mark.asyncio
    async def test_enrichment_no_cache_returns_original(self) -> None:
        from src.processing.processor import OptimizedFeedProcessor

        p = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        p._instrument_cache = None

        tick = _make_tick()
        enriched = await p._enrich_tick(tick)
        assert enriched is tick  # same object, no enrichment
```

### Step 2: Run test to verify it fails

Run: `cd services/feed-processor && python -m pytest tests/test_tick_enrichment.py -v`
Expected: FAIL — `AttributeError: 'OptimizedFeedProcessor' object has no attribute '_enrich_tick'`

### Step 3: Add `_enrich_tick()` to processor.py

Add this method after `_validate_tick()`:

```python
    async def _enrich_tick(self, tick: NormalizedTick) -> NormalizedTick:
        """Enrich tick with instrument metadata from cache. Pure enrichment.

        Returns a new NormalizedTick with metadata fields populated.
        If cache is unavailable or misses, returns the original tick.
        """
        if self._instrument_cache is None:
            return tick

        meta = await self._instrument_cache.get(tick.symbol)
        if meta is None:
            return tick

        # NormalizedTick is frozen — must create a new instance
        from dataclasses import replace
        return replace(
            tick,
            instrument_type=meta.instrument_type or tick.instrument_type,
            exchange=meta.exchange or tick.exchange,
            lot_size=meta.lot_size or tick.lot_size,
            tick_size=meta.tick_size or tick.tick_size,
            prev_close=meta.prev_close if meta.prev_close > 0 else tick.prev_close,
            upper_circuit=meta.upper_circuit if meta.upper_circuit > 0 else tick.upper_circuit,
            lower_circuit=meta.lower_circuit if meta.lower_circuit > 0 else tick.lower_circuit,
        )
```

Then update `_process_tick()` to call enrichment before validation:

```python
    async def _process_tick(self, tick: NormalizedTick) -> None:
        start = time.monotonic()
        if not tick.symbol:
            return

        # Enrich with instrument metadata (before validation)
        tick = await self._enrich_tick(tick)

        # Validate
        if not self._validate_tick(tick):
            return
        # ... rest of method unchanged ...
```

And in `start()`, initialize the cache:

```python
        from src.processing.instrument_metadata_cache import InstrumentMetadataCache
        self._instrument_cache = InstrumentMetadataCache(redis_manager=self._redis_manager)
```

### Step 4: Run tests

Run: `cd services/feed-processor && python -m pytest tests/test_tick_enrichment.py -v`
Expected: 4 passed

### Step 5: Run ALL feed-processor tests

Run: `cd services/feed-processor && python -m pytest tests/ -v`
Expected: ~64+ passed

### Step 6: Lint

Run: `ruff check --config pyproject.toml services/feed-processor/src/processing/processor.py`

### Step 7: Commit

```
feat(scout): wire tick enrichment from InstrumentMetadataCache

Processor enriches ticks with instrument_type, exchange, prev_close,
circuit limits before validation. Uses dataclasses.replace() on
frozen NormalizedTick. Fail-open when cache unavailable. 4 new tests.
```

---

## Task 6: Regime Multiplier Integration

**Files:**
- Modify: `services/feed-processor/src/processing/processor.py` (constructor + validation)
- Create: `services/feed-processor/tests/test_regime_integration.py`

**Why:** During CRISIS regime (ATR ratio ≥3×), legitimate price movements are wider. The deviation threshold should scale up. RegimeDetector already exists as pure math — we just need to feed it ticks and use its output.

### Step 1: Write regime integration tests

```python
# services/feed-processor/tests/test_regime_integration.py
"""Tests for regime-aware deviation thresholds in the processor."""
from __future__ import annotations

import time

import pytest

from chetak_strategies.regime.detector import MarketRegime
from src.models import NormalizedTick
from src.processing.processor import OptimizedFeedProcessor


def _make_tick(symbol: str = "NSE:RELIANCE", price: float = 2500.0) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=int(time.time() * 1000),
        price=price,
        volume=100000,
        broker="test",
        instrument_type="EQ",
        exchange="NSE",
    )


@pytest.fixture
def processor_with_regime():
    p = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
    p._last_prices = {}
    p._max_price_deviation_pct = 20.0
    p._instrument_cache = None
    p._regime_multipliers = {}
    return p


class TestRegimeMultiplier:
    def test_normal_regime_no_multiplier(self, processor_with_regime) -> None:
        p = processor_with_regime
        p._last_prices["NSE:RELIANCE"] = 2500.0
        tick = _make_tick(price=2800.0)  # 12% — exceeds 10% EQ_LARGE threshold
        assert p._validate_tick(tick) is False

    def test_crisis_regime_doubles_threshold(self, processor_with_regime) -> None:
        p = processor_with_regime
        p._regime_multipliers["NSE:RELIANCE"] = 2.0  # CRISIS
        p._last_prices["NSE:RELIANCE"] = 2500.0
        tick = _make_tick(price=2800.0)  # 12% — under 20% (10% × 2.0)
        assert p._validate_tick(tick) is True

    def test_high_vol_regime_1_5x_threshold(self, processor_with_regime) -> None:
        p = processor_with_regime
        p._regime_multipliers["NSE:RELIANCE"] = 1.5  # HIGH_VOL
        p._last_prices["NSE:RELIANCE"] = 2500.0
        tick = _make_tick(price=2850.0)  # 14% — under 15% (10% × 1.5)
        assert p._validate_tick(tick) is True

    def test_regime_multiplier_per_symbol(self, processor_with_regime) -> None:
        p = processor_with_regime
        p._regime_multipliers["NSE:RELIANCE"] = 2.0
        # NSE:TCS has no multiplier → default 1.0
        p._last_prices["NSE:TCS"] = 3500.0
        tick = _make_tick(symbol="NSE:TCS", price=3900.0)  # ~11.4%
        assert p._validate_tick(tick) is False
```

### Step 2: Run test to verify it fails

Run: `cd services/feed-processor && python -m pytest tests/test_regime_integration.py -v`
Expected: FAIL — `_regime_multipliers` not used in validation

### Step 3: Update processor.py validation to use regime multiplier

In `_validate_tick()`, update the deviation check to pass the regime multiplier:

```python
            regime_mult = getattr(self, '_regime_multipliers', {}).get(tick.symbol, 1.0)
            max_dev = get_deviation_threshold(asset_class, regime_multiplier=regime_mult)
```

And add `self._regime_multipliers: dict[str, float] = {}` to `__init__`.

Also define the regime-to-multiplier mapping:

```python
# Module-level constant in processor.py
_REGIME_MULTIPLIERS: dict[str, float] = {
    "low_vol_range": 1.0,
    "high_vol_range": 1.5,
    "trending_up": 1.2,
    "trending_down": 1.2,
    "crisis": 2.0,
}
```

### Step 4: Run tests

Run: `cd services/feed-processor && python -m pytest tests/test_regime_integration.py -v`
Expected: 4 passed

### Step 5: Run ALL feed-processor tests

Run: `cd services/feed-processor && python -m pytest tests/ -v`
Expected: All pass

### Step 6: Lint

Run: `ruff check --config pyproject.toml services/feed-processor/src/processing/processor.py`

### Step 7: Commit

```
feat(scout): regime-aware deviation thresholds

Deviation thresholds scale by regime: CRISIS=2x, HIGH_VOL=1.5x,
TRENDING=1.2x, NORMAL=1.0x. Per-symbol _regime_multipliers dict
updated from RegimeDetector output. 4 new tests.
```

---

## Task 7: Create `backtest_tasks.py` — Auto Self-Backtesting Celery Task

**Files:**
- Create: `services/worker/src/tasks/backtest_tasks.py`
- Modify: `services/worker/src/tasks/__init__.py` (add import)
- Modify: `services/worker/src/celery_app.py` (add Beat schedule)
- Create: `services/worker/tests/test_backtest_tasks.py`

**Why:** Nightly strategy health check: iterate active strategies, run 90-day backtest, store rankings, detect Sharpe/DD degradation.

### Step 1: Write the failing tests

```python
# services/worker/tests/test_backtest_tasks.py
"""Tests for auto self-backtesting Celery task."""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestAutoBacktestTask:
    @pytest.mark.asyncio
    async def test_runs_backtest_for_each_active_strategy(self) -> None:
        from src.tasks.backtest_tasks import _run_auto_backtest_async

        mock_pool = MagicMock()
        mock_conn = AsyncMock()
        mock_pool.acquire.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)

        # 2 active strategies
        mock_conn.fetch = AsyncMock(return_value=[
            {"strategy_id": "strat_1", "strategy_type": "ema_crossover",
             "parameters": '{"symbols": ["NSE:RELIANCE"]}'},
            {"strategy_id": "strat_2", "strategy_type": "vwap_reversion",
             "parameters": '{"symbols": ["NSE:TCS"]}'},
        ])

        with patch("src.tasks.backtest_tasks.BacktestEngine") as MockEngine:
            mock_engine = AsyncMock()
            MockEngine.return_value = mock_engine
            mock_engine.run = AsyncMock(return_value=MagicMock(
                sharpe_ratio=1.5, max_drawdown=0.08, total_pnl=50000.0,
                total_trades=100, win_rate=0.55,
            ))

            with patch("src.tasks.backtest_tasks._store_ranking") as mock_store:
                mock_store.return_value = None
                result = await _run_auto_backtest_async("postgresql://test", lookback_days=90)

        assert result["strategies_tested"] == 2
        assert mock_engine.run.call_count == 2

    @pytest.mark.asyncio
    async def test_skips_strategy_without_symbols(self) -> None:
        from src.tasks.backtest_tasks import _run_auto_backtest_async

        mock_pool = MagicMock()
        mock_conn = AsyncMock()
        mock_pool.acquire.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)

        mock_conn.fetch = AsyncMock(return_value=[
            {"strategy_id": "strat_1", "strategy_type": "ema_crossover",
             "parameters": "{}"},  # no symbols
        ])

        with patch("src.tasks.backtest_tasks.BacktestEngine"):
            with patch("src.tasks.backtest_tasks.asyncpg") as mock_asyncpg:
                mock_asyncpg.create_pool = AsyncMock(return_value=mock_pool)
                result = await _run_auto_backtest_async("postgresql://test")

        assert result["strategies_tested"] == 0

    @pytest.mark.asyncio
    async def test_handles_backtest_failure_gracefully(self) -> None:
        from src.tasks.backtest_tasks import _run_auto_backtest_async

        mock_pool = MagicMock()
        mock_conn = AsyncMock()
        mock_pool.acquire.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)

        mock_conn.fetch = AsyncMock(return_value=[
            {"strategy_id": "strat_1", "strategy_type": "ema_crossover",
             "parameters": '{"symbols": ["NSE:RELIANCE"]}'},
        ])

        with patch("src.tasks.backtest_tasks.BacktestEngine") as MockEngine:
            mock_engine = AsyncMock()
            MockEngine.return_value = mock_engine
            mock_engine.run = AsyncMock(side_effect=Exception("Backtest exploded"))

            with patch("src.tasks.backtest_tasks.asyncpg") as mock_asyncpg:
                mock_asyncpg.create_pool = AsyncMock(return_value=mock_pool)
                result = await _run_auto_backtest_async("postgresql://test")

        assert result["strategies_tested"] == 0
        assert result["errors"] == 1
```

### Step 2: Run test to verify it fails

Run: `cd services/worker && python -m pytest tests/test_backtest_tasks.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.tasks.backtest_tasks'`

### Step 3: Write the implementation

```python
# services/worker/src/tasks/backtest_tasks.py
"""Auto self-backtesting — nightly strategy health check.

Runs 90-day backtests for all active strategies at 16:30 IST (after
market close + historical data download). Stores rankings in Redis DB 3.
Detects degradation (Sharpe drop >20%, max DD increase >50%) and alerts
via Telegram.

QCLAW Q-Worker layer.
"""
from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import orjson

from src.celery_app import app

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")

__all__ = ["auto_backtest"]


@dataclass(frozen=True, slots=True)
class BacktestRanking:
    """Ranking record for a single strategy backtest run."""

    strategy_id: str
    strategy_type: str
    sharpe_ratio: float
    max_drawdown: float
    total_pnl: float
    total_trades: int
    win_rate: float
    run_date: str  # ISO format
    lookback_days: int


async def _store_ranking(ranking: BacktestRanking, redis_url: str = "") -> None:
    """Store ranking in Redis DB 3 with 30-day TTL."""
    try:
        import redis.asyncio as aioredis
    except ImportError:
        logger.warning("redis[asyncio] not installed — skipping ranking storage")
        return

    url = redis_url or os.getenv("REDIS_URL", "redis://pulse:6379")
    client = aioredis.from_url(f"{url}/3", decode_responses=False)
    try:
        key = f"backtest:ranking:{ranking.strategy_id}:{ranking.run_date}"
        data = orjson.dumps(asdict(ranking))
        await client.set(key, data, ex=86400 * 30)  # 30-day TTL

        # Update latest ranking index
        index_key = f"backtest:ranking:latest:{ranking.strategy_id}"
        await client.set(index_key, data, ex=86400 * 30)
    finally:
        await client.aclose()


async def _get_previous_ranking(strategy_id: str, redis_url: str = "") -> BacktestRanking | None:
    """Fetch previous ranking for degradation comparison."""
    try:
        import redis.asyncio as aioredis
    except ImportError:
        return None

    url = redis_url or os.getenv("REDIS_URL", "redis://pulse:6379")
    client = aioredis.from_url(f"{url}/3", decode_responses=False)
    try:
        key = f"backtest:ranking:latest:{strategy_id}"
        data = await client.get(key)
        if data:
            d = orjson.loads(data)
            return BacktestRanking(**d)
        return None
    except Exception:
        return None
    finally:
        await client.aclose()


async def _check_degradation(
    current: BacktestRanking,
    previous: BacktestRanking | None,
) -> list[str]:
    """Compare current vs previous ranking. Returns list of alert messages."""
    if previous is None:
        return []

    alerts: list[str] = []

    # Sharpe ratio degradation > 20%
    if previous.sharpe_ratio > 0 and current.sharpe_ratio > 0:
        sharpe_drop = (previous.sharpe_ratio - current.sharpe_ratio) / previous.sharpe_ratio
        if sharpe_drop > 0.20:
            alerts.append(
                f"Sharpe degradation: {current.strategy_id} "
                f"({previous.sharpe_ratio:.2f} → {current.sharpe_ratio:.2f}, "
                f"-{sharpe_drop:.0%})"
            )

    # Max drawdown increase > 50%
    if previous.max_drawdown > 0:
        dd_increase = (current.max_drawdown - previous.max_drawdown) / previous.max_drawdown
        if dd_increase > 0.50:
            alerts.append(
                f"Drawdown increase: {current.strategy_id} "
                f"({previous.max_drawdown:.2%} → {current.max_drawdown:.2%}, "
                f"+{dd_increase:.0%})"
            )

    return alerts


async def _run_auto_backtest_async(
    dsn: str,
    lookback_days: int = 90,
    redis_url: str = "",
) -> dict:
    """Core async logic for auto-backtesting all active strategies."""
    import asyncpg

    from services.simulation.src.backtesting.engine import BacktestConfig, BacktestEngine

    now = datetime.now(tz=IST)
    end_date = now.strftime("%Y-%m-%d")
    start_date = (now - timedelta(days=lookback_days)).strftime("%Y-%m-%d")

    result = {"strategies_tested": 0, "errors": 0, "alerts": []}

    pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=3)
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT strategy_id, strategy_type, parameters "
                "FROM strategies WHERE is_active = true"
            )

        engine = BacktestEngine(dsn=dsn)

        for row in rows:
            strategy_id = row["strategy_id"]
            strategy_type = row["strategy_type"]
            params = orjson.loads(row["parameters"]) if row["parameters"] else {}
            symbols = params.pop("symbols", [])

            if not symbols:
                logger.info("Skipping %s — no symbols configured", strategy_id)
                continue

            try:
                config = BacktestConfig(
                    strategy_name=strategy_type,
                    strategy_params=params,
                    symbols=symbols,
                    start_date=start_date,
                    end_date=end_date,
                )
                bt_result = await engine.run(config)

                ranking = BacktestRanking(
                    strategy_id=strategy_id,
                    strategy_type=strategy_type,
                    sharpe_ratio=bt_result.sharpe_ratio,
                    max_drawdown=bt_result.max_drawdown,
                    total_pnl=bt_result.total_pnl,
                    total_trades=bt_result.total_trades,
                    win_rate=bt_result.win_rate,
                    run_date=end_date,
                    lookback_days=lookback_days,
                )

                # Get previous for degradation check
                previous = await _get_previous_ranking(strategy_id, redis_url)

                # Store current
                await _store_ranking(ranking, redis_url)

                # Check degradation
                alerts = await _check_degradation(ranking, previous)
                result["alerts"].extend(alerts)

                result["strategies_tested"] += 1
                logger.info(
                    "Auto-backtest %s: Sharpe=%.2f DD=%.2f%% PnL=%.0f",
                    strategy_id, ranking.sharpe_ratio,
                    ranking.max_drawdown * 100, ranking.total_pnl,
                )

            except Exception:
                result["errors"] += 1
                logger.exception("Auto-backtest failed for %s", strategy_id)

    finally:
        await pool.close()

    # Send alerts via Telegram
    if result["alerts"]:
        for alert in result["alerts"]:
            logger.warning("DEGRADATION ALERT: %s", alert)
            try:
                app.send_task(
                    "worker.send_telegram",
                    kwargs={"message": f"⚠️ Strategy Degradation\n{alert}"},
                    queue="notifications",
                )
            except Exception:
                logger.exception("Failed to send degradation alert")

    return result


@app.task(name="worker.auto_backtest", bind=True, max_retries=1)
def auto_backtest(self, lookback_days: int = 90) -> dict:
    """Celery task: run auto-backtest for all active strategies.

    Scheduled via Beat at 16:30 IST (after historical data download at 16:30).
    """
    from src.tasks.nse_holidays import is_market_window

    # Skip on weekends/holidays
    now = datetime.now(tz=IST)
    if now.weekday() >= 5:  # Sat/Sun
        logger.info("Auto-backtest skipped: weekend")
        return {"skipped": "weekend"}

    dsn = os.getenv("DATABASE_URL", "postgresql://chetak:change-me-local@vault:5432/trading_db")
    redis_url = os.getenv("REDIS_URL", "redis://pulse:6379")

    return asyncio.run(_run_auto_backtest_async(dsn, lookback_days, redis_url))
```

### Step 4: Add import to `__init__.py`

In `services/worker/src/tasks/__init__.py`, add:

```python
from src.tasks import backtest_tasks  # noqa: F401
```

### Step 5: Add Beat schedule entry

In `services/worker/src/celery_app.py`, add after the last beat_schedule entry:

```python
        # Auto-backtest: daily at 17:00 IST (after historical data download at 16:30)
        "auto-backtest-daily": {
            "task": "worker.auto_backtest",
            "schedule": crontab(hour=17, minute=0),
            "kwargs": {"lookback_days": 90},
            "options": {"queue": "simulation"},
        },
```

### Step 6: Run tests

Run: `cd services/worker && python -m pytest tests/test_backtest_tasks.py -v`
Expected: 3 passed

### Step 7: Run ALL worker tests

Run: `cd services/worker && python -m pytest tests/ -v`
Expected: 92 passed (89 existing + 3 new)

### Step 8: Lint

Run: `ruff check --config pyproject.toml services/worker/src/tasks/backtest_tasks.py services/worker/tests/test_backtest_tasks.py`

### Step 9: Commit

```
feat(rider): add auto self-backtesting Celery task

Nightly auto-backtest at 17:00 IST: iterates active strategies,
runs 90-day backtest, stores BacktestRanking in Redis DB 3.
Detects Sharpe drop >20% and DD increase >50%, alerts via Telegram.
3 new tests.
```

---

## Task 8: Update Documentation

**Files:**
- Modify: `services/feed-processor/CLAUDE.md`
- Modify: root `CLAUDE.md` (Test Count Baseline table)

### Step 1: Update feed-processor CLAUDE.md

Add to Key Modules table:

```markdown
| `src/processing/deviation_thresholds.py` | 22-row asset class matrix, pure functions: `classify_asset()`, `get_deviation_threshold()` |
| `src/processing/instrument_metadata_cache.py` | O(1) instrument metadata lookup from Redis DB 3 (backed by InstrumentSyncer) |
```

Add to Gotchas:

```markdown
- **Deviation thresholds by asset class**: Replaces hardcoded 20%/200%. EQ_LARGE=10%, INDEX=5%, PENNY_OPT=500%. See `deviation_thresholds.py` for full 22-row matrix. Override via `get_deviation_threshold(ac, overrides=...)`.
- **Regime multiplier on deviation**: `_regime_multipliers` dict (per-symbol) scales thresholds during high-vol/crisis regimes. CRISIS=2x, HIGH_VOL=1.5x, TRENDING=1.2x.
- **Tick enrichment order**: Enrichment (`_enrich_tick`) runs BEFORE validation (`_validate_tick`). Enrichment reads from InstrumentMetadataCache. If cache is unavailable, tick passes through un-enriched and uses fallback thresholds.
- **Dual-anchor validation**: Ticks are checked vs both prev_tick (standard) AND prev_close (gap anchor). prev_close anchor uses 2x the asset-class threshold to account for gap-opens.
- **NormalizedTick 8 new fields**: oi, prev_close, instrument_type, lot_size, tick_size, upper_circuit, lower_circuit, exchange. All optional with defaults. Populated by `_enrich_tick()` from InstrumentMetadataCache.
```

### Step 2: Update root CLAUDE.md Test Count Baseline

Update the Feed Processor row from `46` to the new count (expected ~64+). Update Worker row similarly.

### Step 3: Commit

```
docs: update CLAUDE.md for Phase 1 feed deviation + auto-backtest

Feed processor: new modules (deviation_thresholds, instrument_metadata_cache),
NormalizedTick 8-field extension, regime multiplier, dual-anchor validation.
Worker: auto-backtest task, BacktestRanking, degradation detection.
```

---

## Summary

| Metric | Value |
|--------|-------|
| Tasks | 8 |
| New files | 6 (deviation_thresholds.py, test_deviation_thresholds.py, instrument_metadata_cache.py, test_instrument_metadata_cache.py, test_tick_validation.py, backtest_tasks.py) |
| Modified files | 5 (tick.py, test_serialization.py, processor.py, celery_app.py, tasks/__init__.py) |
| New tests | ~60 (27 threshold + 8 cache + 14 validation + 4 enrichment + 4 regime + 3 backtest) |
| Packages affected | chetak-models (tick.py), feed-processor (processor, 3 new modules), worker (backtest task) |

**What's NOT in this plan** (deferred to Phase 2+):
- RegimeStatePublisher to Redis (Phase 3, Area 5)
- Redis pub/sub subscriber for `regime:state:{symbol}` in processor (requires publisher first)
- InstrumentSyncer broker source registration (requires live broker tokens)
- Per-stock circuit band classification (Phase 4, Area 6)
- MWCB detection (Phase 4, Area 6)
- Walk-forward backtest optimization (existing `simulation_tasks.py` has a latent bug — `optimizer.optimize()` should be `optimizer.run()`)
