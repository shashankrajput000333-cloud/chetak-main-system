"""Per-asset-class deviation thresholds for Indian market tick validation.

Indian equities trade on NSE/BSE (09:15-15:30 IST) with circuit limits
ranging from 5% (large-caps) to 20% (SME/micro).  Options on NIFTY and
BANKNIFTY can swing >500% intra-day for deep-OTM/penny contracts while
ATM options rarely exceed 100-150%.  Index spot itself is constrained
by constituent circuit limits so a 5% move is exceptional.

This module provides a pure-function lookup that maps every asset class
to its maximum *reasonable* tick-over-tick percentage deviation.  Ticks
that exceed the threshold are flagged as suspect (stale/erroneous quote)
by the feed processor validation layer.

**Design**:
- ``classify_asset()`` determines ``AssetClass`` from symbol metadata.
- ``get_deviation_threshold()`` returns the percentage ceiling from a
  22-row matrix, supporting per-symbol overrides and a regime multiplier
  (e.g. 2x during budget day / RBI announcements).

Q-Logic layer: ZERO infra imports (no asyncpg, redis, kafka, httpx).
"""

from __future__ import annotations

from enum import Enum, unique


@unique
class AssetClass(str, Enum):
    """Asset classification for Indian markets (NSE/BSE/MCX/CDS)."""

    # Equity tiers by market-cap
    EQ_LARGE = "EQ_LARGE"
    EQ_MID = "EQ_MID"
    EQ_SMALL = "EQ_SMALL"
    EQ_MICRO = "EQ_MICRO"
    EQ_ASM = "EQ_ASM"  # Additional Surveillance Measure -- tight limits

    # Index
    INDEX = "INDEX"

    # Futures
    INDEX_FUT = "INDEX_FUT"
    STOCK_FUT = "STOCK_FUT"

    # Index options by premium tier
    INDEX_OPT_PENNY = "INDEX_OPT_PENNY"
    INDEX_OPT_LOW = "INDEX_OPT_LOW"
    INDEX_OPT_MID = "INDEX_OPT_MID"
    INDEX_OPT_HIGH = "INDEX_OPT_HIGH"
    INDEX_OPT_ATM = "INDEX_OPT_ATM"

    # Stock options by premium tier
    STOCK_OPT_PENNY = "STOCK_OPT_PENNY"
    STOCK_OPT_LOW = "STOCK_OPT_LOW"
    STOCK_OPT_MID = "STOCK_OPT_MID"
    STOCK_OPT_HIGH = "STOCK_OPT_HIGH"

    # Other asset classes
    CURRENCY = "CURRENCY"
    COMMODITY = "COMMODITY"
    UNKNOWN = "UNKNOWN"


@unique
class OptionPriceTier(str, Enum):
    """Option premium tier based on last traded price.

    Thresholds calibrated for Indian F&O markets where NIFTY ATM options
    trade at ~150-300 and deep OTM pennies can be as low as 0.05.
    """

    PENNY = "PENNY"  # <= 5
    LOW = "LOW"  # 5 < price <= 50
    MID = "MID"  # 50 < price <= 200
    HIGH = "HIGH"  # > 200


# ── Well-known index base symbols ───────────────────────────────────

_INDEX_SYMBOLS: frozenset[str] = frozenset({
    "NIFTY",
    "BANKNIFTY",
    "FINNIFTY",
    "MIDCPNIFTY",
    "SENSEX",
    "BANKEX",
    "NIFTY 50",
    "NIFTY BANK",
    "NIFTY FIN SERVICE",
    "NIFTY MID SELECT",
})


# ── Deviation matrix (percentage) ───────────────────────────────────

_DEVIATION_MATRIX: dict[AssetClass, float] = {
    # Equity tiers -- large caps rarely gap >5%, small caps can gap 10-20%
    AssetClass.EQ_LARGE: 10.0,
    AssetClass.EQ_MID: 15.0,
    AssetClass.EQ_SMALL: 20.0,
    AssetClass.EQ_MICRO: 20.0,
    AssetClass.EQ_ASM: 5.0,  # ASM stocks have exchange-imposed circuit limits

    # Index -- constituent diversification dampens moves
    AssetClass.INDEX: 5.0,

    # Futures -- slightly wider than spot due to basis / rollover
    AssetClass.INDEX_FUT: 8.0,
    AssetClass.STOCK_FUT: 15.0,

    # Index options -- wide range by premium tier
    AssetClass.INDEX_OPT_PENNY: 500.0,
    AssetClass.INDEX_OPT_LOW: 200.0,
    AssetClass.INDEX_OPT_MID: 100.0,
    AssetClass.INDEX_OPT_HIGH: 50.0,
    AssetClass.INDEX_OPT_ATM: 150.0,

    # Stock options -- similar tiers, no ATM bucket
    AssetClass.STOCK_OPT_PENNY: 500.0,
    AssetClass.STOCK_OPT_LOW: 200.0,
    AssetClass.STOCK_OPT_MID: 100.0,
    AssetClass.STOCK_OPT_HIGH: 50.0,

    # Other asset classes
    AssetClass.CURRENCY: 3.0,  # INR pairs rarely move >1% intra-day
    AssetClass.COMMODITY: 10.0,
    AssetClass.UNKNOWN: 20.0,  # conservative fallback
}

_FALLBACK_THRESHOLD: float = 20.0


# ── Public functions ─────────────────────────────────────────────────


def classify_option_tier(price: float) -> OptionPriceTier:
    """Classify an option contract by its last traded premium.

    Thresholds (INR):
      - PENNY:  <= 5
      - LOW:    (5, 50]
      - MID:    (50, 200]
      - HIGH:   > 200
    """
    if price <= 5.0:
        return OptionPriceTier.PENNY
    if price <= 50.0:
        return OptionPriceTier.LOW
    if price <= 200.0:
        return OptionPriceTier.MID
    return OptionPriceTier.HIGH


def _is_index_symbol(symbol: str) -> bool:
    """Check whether *symbol* is a well-known index (after stripping exchange)."""
    # Strip exchange prefix (e.g. "NSE:" or "NFO:")
    base = symbol.split(":", 1)[-1].upper()
    return any(base.startswith(idx) for idx in _INDEX_SYMBOLS)


def classify_asset(
    symbol: str,
    *,
    instrument_type: str = "EQ",
    exchange: str = "NSE",
    market_cap_tier: str | None = None,
    is_asm: bool = False,
    is_index_underlying: bool = False,
    price: float = 0.0,
) -> AssetClass:
    """Determine the :class:`AssetClass` for a given instrument.

    Parameters
    ----------
    symbol:
        Canonical symbol (e.g. ``"NSE:RELIANCE-EQ"``, ``"NFO:NIFTY25MAR25000CE"``).
    instrument_type:
        Instrument type code -- ``"EQ"``, ``"FUT"``, ``"CE"``, ``"PE"``, etc.
    exchange:
        Exchange segment -- ``"NSE"``, ``"BSE"``, ``"NFO"``, ``"CDS"``, ``"MCX"``.
    market_cap_tier:
        Equity market-cap tier -- ``"LARGE"``, ``"MID"``, ``"SMALL"``, ``"MICRO"``.
    is_asm:
        Whether the stock is under SEBI Additional Surveillance Measure.
    is_index_underlying:
        Whether the underlying is an index (for F&O classification).
    price:
        Last traded price (used for option premium tier classification).
    """
    exch = exchange.upper()
    itype = instrument_type.upper()

    # ── Currency / Commodity (exchange-based) ────────────────────────
    if exch == "CDS":
        return AssetClass.CURRENCY
    if exch == "MCX":
        return AssetClass.COMMODITY

    # ── Options (CE/PE) ──────────────────────────────────────────────
    if itype in {"CE", "PE"}:
        tier = classify_option_tier(price)
        is_idx = is_index_underlying or _is_index_symbol(symbol)
        if is_idx:
            tier_map: dict[OptionPriceTier, AssetClass] = {
                OptionPriceTier.PENNY: AssetClass.INDEX_OPT_PENNY,
                OptionPriceTier.LOW: AssetClass.INDEX_OPT_LOW,
                OptionPriceTier.MID: AssetClass.INDEX_OPT_MID,
                OptionPriceTier.HIGH: AssetClass.INDEX_OPT_HIGH,
            }
        else:
            tier_map = {
                OptionPriceTier.PENNY: AssetClass.STOCK_OPT_PENNY,
                OptionPriceTier.LOW: AssetClass.STOCK_OPT_LOW,
                OptionPriceTier.MID: AssetClass.STOCK_OPT_MID,
                OptionPriceTier.HIGH: AssetClass.STOCK_OPT_HIGH,
            }
        return tier_map[tier]

    # ── Futures ──────────────────────────────────────────────────────
    if itype == "FUT":
        if is_index_underlying or _is_index_symbol(symbol):
            return AssetClass.INDEX_FUT
        return AssetClass.STOCK_FUT

    # ── Index spot ───────────────────────────────────────────────────
    base = symbol.split(":", 1)[-1].upper()
    if base in _INDEX_SYMBOLS or any(base.startswith(idx) for idx in _INDEX_SYMBOLS):
        return AssetClass.INDEX

    # ── ASM stocks ───────────────────────────────────────────────────
    if is_asm:
        return AssetClass.EQ_ASM

    # ── Equity by market-cap tier ────────────────────────────────────
    cap = (market_cap_tier or "").upper()
    cap_map: dict[str, AssetClass] = {
        "LARGE": AssetClass.EQ_LARGE,
        "MID": AssetClass.EQ_MID,
        "SMALL": AssetClass.EQ_SMALL,
        "MICRO": AssetClass.EQ_MICRO,
    }
    return cap_map.get(cap, AssetClass.EQ_LARGE)


def get_deviation_threshold(
    asset_class: AssetClass,
    *,
    overrides: dict[AssetClass, float] | None = None,
    regime_multiplier: float = 1.0,
) -> float:
    """Return the maximum allowed tick-over-tick deviation percentage.

    Parameters
    ----------
    asset_class:
        The classified asset class.
    overrides:
        Optional per-asset-class overrides (takes precedence over matrix).
    regime_multiplier:
        Scaling factor for volatile regimes (e.g. 2.0 on budget day).
        Applied *after* override lookup.

    Returns
    -------
    float
        Maximum allowed percentage deviation (e.g. 10.0 means 10%).
    """
    if overrides and asset_class in overrides:
        base = overrides[asset_class]
    else:
        base = _DEVIATION_MATRIX.get(asset_class, _FALLBACK_THRESHOLD)
    return base * regime_multiplier


__all__ = [
    "AssetClass",
    "OptionPriceTier",
    "classify_asset",
    "classify_option_tier",
    "get_deviation_threshold",
]
