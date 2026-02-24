"""Precision financial math utilities.

Enforces ``Decimal`` discipline across all money calculations to prevent
floating-point drift over millions of ticks. This module is the single
source of truth for financial arithmetic in the Chetak platform.

Usage::

    from chetak_infra_common.precision import to_money, pnl_diff, safe_divide

    entry = to_money(1523.45)
    exit_ = to_money(1530.00)
    pnl = pnl_diff(entry, exit_, qty=100, is_long=True)
"""

from __future__ import annotations

import logging
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

logger = logging.getLogger(__name__)

__all__ = [
    "to_money",
    "to_quantity",
    "safe_divide",
    "pnl_diff",
    "bps",
    "ZERO",
    "ONE",
    "MONEY_QUANT",
]

# Quantization constants
MONEY_QUANT = Decimal("0.01")       # 2 decimal places for INR
QTY_QUANT = Decimal("1")            # Whole units for equity
BPS_QUANT = Decimal("0.0001")       # Basis points precision

ZERO = Decimal("0")
ONE = Decimal("1")


def to_money(val: float | str | int | Decimal) -> Decimal:
    """Convert any numeric value to a properly quantized money Decimal.

    Handles float-to-Decimal conversion safely (via string intermediary
    to avoid floating-point representation issues).

    Examples::

        to_money(1523.45)           # Decimal('1523.45')
        to_money("1523.456789")     # Decimal('1523.46')  (rounded)
        to_money(0)                 # Decimal('0.00')
    """
    try:
        if isinstance(val, Decimal):
            return val.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        if isinstance(val, float):
            # Convert via string to avoid float representation artifacts
            return Decimal(str(val)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        return Decimal(str(val)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        logger.warning("Invalid money value: %s (type=%s), defaulting to 0", val, type(val).__name__)
        return ZERO


def to_quantity(val: float | str | int | Decimal) -> Decimal:
    """Convert to whole-unit quantity (no fractional shares)."""
    try:
        if isinstance(val, float):
            return Decimal(str(val)).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
        return Decimal(str(val)).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        return ZERO


def safe_divide(
    numerator: Decimal | float,
    denominator: Decimal | float,
    default: Decimal | float = ZERO,
    epsilon: float = 1e-10,
) -> Decimal:
    """Division with zero/epsilon guard.

    Returns ``default`` if denominator is within epsilon of zero.
    Both inputs are converted to Decimal for precision.

    Examples::

        safe_divide(100, 50)        # Decimal('2.00')
        safe_divide(100, 0)         # Decimal('0')
        safe_divide(100, 0, -1)     # Decimal('-1.00')
    """
    num = to_money(numerator)
    denom = to_money(denominator)
    default_d = to_money(default)

    if abs(denom) < Decimal(str(epsilon)):
        return default_d
    return (num / denom).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def pnl_diff(
    entry_price: Decimal | float,
    exit_price: Decimal | float,
    qty: int | Decimal,
    is_long: bool = True,
) -> Decimal:
    """Compute PnL using strict Decimal arithmetic.

    Args:
        entry_price: Average entry price
        exit_price: Exit/close price
        qty: Number of units
        is_long: True for BUY side, False for SELL/SHORT side

    Returns:
        PnL as Decimal, positive for profit, negative for loss.

    Examples::

        pnl_diff(100.0, 110.0, 50, is_long=True)   # Decimal('500.00')
        pnl_diff(100.0, 90.0, 50, is_long=True)     # Decimal('-500.00')
        pnl_diff(100.0, 90.0, 50, is_long=False)    # Decimal('500.00')
    """
    entry = to_money(entry_price)
    exit_ = to_money(exit_price)
    q = Decimal(str(qty))

    if is_long:
        raw = (exit_ - entry) * q
    else:
        raw = (entry - exit_) * q

    return raw.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def bps(base_price: Decimal | float, diff: Decimal | float) -> Decimal:
    """Compute basis points of ``diff`` relative to ``base_price``.

    Returns difference in basis points (1 bps = 0.01%).

    Examples::

        bps(100, 0.05)    # Decimal('5.00') bps
        bps(100, -0.10)   # Decimal('-10.00') bps
    """
    base = to_money(base_price)
    d = to_money(diff)
    if abs(base) < Decimal("0.01"):
        return ZERO
    return ((d / base) * Decimal("10000")).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
