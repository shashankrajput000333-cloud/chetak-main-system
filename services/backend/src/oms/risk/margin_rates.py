"""Margin rate lookup by segment and product type.

Pure functions — no infra imports, no state. QCLAW Q-Logic layer.

Rates are conservative approximations of NSE SPAN margins.
Future: broker-specific rates via API or SPAN file parsing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

__all__ = ["MarginRate", "detect_segment", "get_margin_rate"]


@dataclass(frozen=True, slots=True)
class MarginRate:
    """Margin requirement for a (segment, product_type) combination."""

    initial_pct: Decimal  # Required upfront margin percentage
    exposure_pct: Decimal  # Additional exposure margin percentage


# Default NSE margin rates — conservative approximations.
_DEFAULT_RATES: dict[tuple[str, str], MarginRate] = {
    # Equity
    ("EQ", "CNC"): MarginRate(Decimal("1.00"), Decimal("0")),     # Full delivery
    ("EQ", "MIS"): MarginRate(Decimal("0.20"), Decimal("0")),     # ~5x intraday leverage
    ("EQ", "NRML"): MarginRate(Decimal("1.00"), Decimal("0")),    # Same as CNC for equity
    # Futures
    ("FO", "MIS"): MarginRate(Decimal("0.10"), Decimal("0.03")),  # Reduced intraday
    ("FO", "NRML"): MarginRate(Decimal("0.15"), Decimal("0.05")), # Standard SPAN
    ("FO", "CNC"): MarginRate(Decimal("0.15"), Decimal("0.05")),  # F&O has no delivery
    # Options
    ("OPT", "MIS"): MarginRate(Decimal("0.15"), Decimal("0")),    # Option writing
    ("OPT", "NRML"): MarginRate(Decimal("0.15"), Decimal("0")),   # Overnight
    ("OPT", "CNC"): MarginRate(Decimal("0.15"), Decimal("0")),    # Options have no delivery
}

_FALLBACK = MarginRate(Decimal("0.20"), Decimal("0"))

# Options symbols end with <digits>CE or <digits>PE (strike + option type).
# Plain endswith("CE") falsely matches equities like RELIANCE.
_OPT_RE = re.compile(r"\d+(?:CE|PE)$")


def detect_segment(symbol: str) -> str:
    """Detect instrument segment from symbol suffix. Pure function.

    Uses regex requiring digit(s) before CE/PE to avoid false matches
    on equity symbols like RELIANCE or ICEMEN.

    Returns: ``"EQ"`` | ``"FO"`` | ``"OPT"``
    """
    if _OPT_RE.search(symbol):
        return "OPT"
    if symbol.endswith("FUT"):
        return "FO"
    return "EQ"


def get_margin_rate(
    segment: str,
    product_type: str,
    overrides: dict[tuple[str, str], MarginRate] | None = None,
) -> MarginRate:
    """Look up margin rate for (segment, product_type). Pure function.

    Args:
        segment: ``"EQ"`` | ``"FO"`` | ``"OPT"``
        product_type: ``"MIS"`` | ``"CNC"`` | ``"NRML"``
        overrides: Optional dict to override default rates (OCP).
    """
    key = (segment.upper(), product_type.upper())
    if overrides and key in overrides:
        return overrides[key]
    return _DEFAULT_RATES.get(key, _FALLBACK)
