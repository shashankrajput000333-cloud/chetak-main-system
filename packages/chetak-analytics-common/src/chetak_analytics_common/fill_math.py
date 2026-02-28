"""Fill accounting math shared across OMS (Pod 5) and Engine (Pod 6).

Pure functions — no infrastructure dependencies.  All monetary arithmetic
uses ``Decimal`` to prevent float accumulation errors.

Functions:
    weighted_avg_price  — batch VWAP over a list of (price, qty) pairs
    update_avg_price    — incremental running-average on each new fill
    slippage_bps        — signed slippage in basis points
    realized_pnl        — P&L on closing qty units of a position
    unrealized_pnl      — mark-to-market unrealized P&L
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

__all__ = [
    "weighted_avg_price",
    "update_avg_price",
    "slippage_bps",
    "realized_pnl",
    "unrealized_pnl",
]

_ZERO = Decimal("0")
_BPS = Decimal("10000")


def weighted_avg_price(fills: Sequence[tuple[Decimal, int]]) -> Decimal:
    """VWAP-style average: ``sum(price * qty) / sum(qty)``.

    Args:
        fills: Sequence of ``(fill_price, fill_quantity)`` tuples.

    Returns:
        Weighted average price, or ``Decimal('0')`` if *fills* is empty or
        total quantity is zero.
    """
    total_qty = sum(qty for _, qty in fills)
    if total_qty == 0:
        return _ZERO
    total_cost = sum(price * qty for price, qty in fills)
    return total_cost / total_qty


def update_avg_price(
    current_avg: Decimal,
    current_qty: int,
    new_price: Decimal,
    new_qty: int,
) -> Decimal:
    """Incrementally update a running VWAP with a new fill.

    Algebraically equivalent to :func:`weighted_avg_price` when the caller
    carries ``current_avg`` and ``current_qty`` forward between fills.

    Returns:
        Updated average price, or ``Decimal('0')`` if the resulting total
        quantity is zero.
    """
    total_qty = current_qty + new_qty
    if total_qty == 0:
        return _ZERO
    return (current_avg * current_qty + new_price * new_qty) / total_qty


def slippage_bps(avg_fill_price: Decimal, expected_price: Decimal, is_buy: bool = True) -> Decimal:
    """Signed slippage in basis points.

    Positive means the execution was *worse* than expected (for buys, higher
    than expected; for sells, lower than expected).

    Args:
        avg_fill_price: Actual average execution price.
        expected_price: Intended limit / signal price.
        is_buy: True if this is a BUY order, False if SELL.

    Returns:
        Slippage in basis points, or ``Decimal('0')`` if *expected_price*
        is non-positive.
    """
    if expected_price <= 0:
        return _ZERO
    base_slip = ((avg_fill_price - expected_price) / expected_price) * _BPS
    return base_slip if is_buy else -base_slip


def realized_pnl(
    avg_entry_price: Decimal,
    close_price: Decimal,
    qty: int,
    is_long: bool,
    fees: Decimal = _ZERO,
) -> Decimal:
    """Realized P&L when closing *qty* units of a position.

    Args:
        avg_entry_price: Weighted average entry price.
        close_price: Fill price of the closing trade.
        qty: Number of units being closed (positive).
        is_long: ``True`` for long positions, ``False`` for short.
        fees: Total transaction costs (STT, brokerage, etc.). Default zero
              for backward compatibility.

    Returns:
        Realized profit (positive) or loss (negative), net of fees.
    """
    qty_d = Decimal(qty)
    if is_long:
        return (close_price - avg_entry_price) * qty_d - fees
    return (avg_entry_price - close_price) * qty_d - fees


def unrealized_pnl(
    avg_entry_price: Decimal,
    current_price: Decimal,
    qty: int,
    is_long: bool,
) -> Decimal:
    """Mark-to-market unrealized P&L.

    Args:
        avg_entry_price: Weighted average entry price.
        current_price: Latest market price.
        qty: Current position quantity (positive).
        is_long: ``True`` for long positions, ``False`` for short.

    Returns:
        Unrealized profit (positive) or loss (negative).
    """
    qty_d = Decimal(qty)
    if is_long:
        return (current_price - avg_entry_price) * qty_d
    return (avg_entry_price - current_price) * qty_d
