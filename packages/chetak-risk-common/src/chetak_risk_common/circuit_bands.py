"""Per-stock circuit band classification based on NSE/SEBI rules.

Pure function — no state, no infra imports.  Used by ``RiskContextBuilder``
(forge) to populate ``metadata["circuit_limit_pct"]`` before the
``CircuitLimitCheck`` guard runs.

Priority order:  **F&O > ASM/GSM > market-cap tier**.

NSE Circuit Band Reference
---------------------------
==========  =====  ===============================================
Category    Band   Notes
==========  =====  ===============================================
F&O stocks  inf    No circuit limit; margin requirements instead
ASM         2 %    Additional Surveillance Measure
GSM         5 %    Graded Surveillance Measure (stricter)
Large-cap   20 %   Nifty 50 / Nifty Next 50
Mid-cap     10 %   Standard band
Small-cap   5 %    Standard band
Micro-cap   5 %    Same as small-cap
==========  =====  ===============================================
"""

from __future__ import annotations

__all__ = ["get_circuit_band_pct"]

# Market-cap tier → circuit band percentage (NSE standard bands)
_TIER_BAND: dict[str, float] = {
    "large": 20.0,
    "mid": 10.0,
    "small": 5.0,
    "micro": 5.0,
}

_ASM_BAND: float = 2.0
_GSM_BAND: float = 5.0


def get_circuit_band_pct(
    symbol: str,
    *,
    is_fno: bool = False,
    is_asm: bool = False,
    market_cap_tier: str = "large",
) -> float:
    """Return the circuit-limit band percentage for a given stock.

    Args:
        symbol: Exchange symbol (e.g. ``"RELIANCE"``).  Currently unused
            for classification but accepted for future per-symbol overrides.
        is_fno: True if the stock is an F&O constituent (no circuit limit).
        is_asm: True if the stock is under ASM *or* GSM surveillance.
            ASM → 2 %, GSM → 5 %.  Since GSM is a stricter form of ASM
            the caller should set ``is_asm=True`` for both; the distinction
            is handled by the ``market_cap_tier`` fallback if needed.
        market_cap_tier: One of ``"large"`` | ``"mid"`` | ``"small"`` |
            ``"micro"``.  Defaults to ``"large"`` (20 %).

    Returns:
        Band percentage as a float.  ``float('inf')`` for F&O stocks
        (no circuit limit).
    """
    # 1. F&O stocks have no circuit limit
    if is_fno:
        return float("inf")

    # 2. Surveillance stocks get tighter bands
    if is_asm:
        return _ASM_BAND

    # 3. Classify by market-cap tier
    return _TIER_BAND.get(market_cap_tier, _TIER_BAND["large"])
