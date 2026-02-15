"""Position sizing methods -- pure math, no infrastructure imports.

Provides multiple position sizing algorithms for strategy use:
  - Kelly Criterion (full and half-Kelly)
  - Risk Parity (equal risk allocation)
  - Volatility-adjusted sizing (ATR-based)
  - Fixed fractional (basic % risk)

All functions use Decimal for financial precision.

Usage::

    from chetak_strategies.position_sizing import kelly_criterion, fixed_fractional

    fraction = kelly_criterion(win_rate=0.55, avg_win=2.0, avg_loss=1.0)
    qty = fixed_fractional(capital=1_000_000, risk_pct=1.0, stop_distance=50.0)
"""
from __future__ import annotations

import math
from decimal import Decimal

__all__ = [
    "kelly_criterion",
    "half_kelly",
    "risk_parity",
    "volatility_adjusted",
    "fixed_fractional",
]


def kelly_criterion(
    win_rate: float, avg_win: float, avg_loss: float,
) -> Decimal:
    """Optimal Kelly fraction: f* = (p*b - q) / b.

    Where p = win_rate, q = 1-p, b = avg_win/avg_loss.

    Args:
        win_rate: Probability of winning (0-1).
        avg_win: Average winning trade return.
        avg_loss: Average losing trade return (positive number).

    Returns:
        Optimal fraction of capital to risk (clamped to [0, 1]).
    """
    if avg_loss <= 0 or avg_win <= 0 or not (0 < win_rate < 1):
        return Decimal("0")

    b = avg_win / avg_loss
    p = win_rate
    q = 1.0 - p
    f = (p * b - q) / b

    # Clamp to [0, 1]
    f = max(0.0, min(1.0, f))
    return Decimal(str(round(f, 6)))


def half_kelly(
    win_rate: float, avg_win: float, avg_loss: float,
) -> Decimal:
    """Conservative half-Kelly: f*/2.

    Reduces variance by 75% while retaining ~75% of expected growth rate.
    """
    full = kelly_criterion(win_rate, avg_win, avg_loss)
    return (full / Decimal("2")).quantize(Decimal("0.000001"))


def risk_parity(
    volatilities: list[float], target_vol: float,
) -> list[Decimal]:
    """Equal-risk allocation across assets.

    Each asset gets weight inversely proportional to its volatility,
    scaled so portfolio volatility targets ``target_vol``.

    Args:
        volatilities: Annualized volatility for each asset.
        target_vol: Target portfolio volatility.

    Returns:
        List of Decimal weights (summing to ~1.0 or less).
    """
    n = len(volatilities)
    if n == 0 or target_vol <= 0:
        return []

    # Inverse-vol weights
    inv_vols = []
    for v in volatilities:
        inv_vols.append(1.0 / v if v > 0 else 0.0)

    total_inv = sum(inv_vols)
    if total_inv == 0:
        return [Decimal("0")] * n

    # Normalized weights
    raw_weights = [iv / total_inv for iv in inv_vols]

    # Scale to target volatility
    # Portfolio vol ≈ target_vol * sum(w_i * vol_i) / target_vol
    # For risk parity: w_i = (target_vol / vol_i) / sum(target_vol / vol_j)
    scaled = []
    for i, w in enumerate(raw_weights):
        vol = volatilities[i] if volatilities[i] > 0 else 1.0
        s = w * (target_vol / vol)
        s = min(s, 1.0)
        scaled.append(Decimal(str(round(s, 6))))

    return scaled


def volatility_adjusted(
    atr: float, risk_per_trade: float, tick_size: float = 0.05,
) -> int:
    """Calculate quantity from ATR-based stop distance.

    Args:
        atr: Average True Range (price units).
        risk_per_trade: Max risk in currency (e.g. INR).
        tick_size: Minimum price increment for rounding.

    Returns:
        Integer quantity (rounded down to nearest lot).
    """
    if atr <= 0 or risk_per_trade <= 0:
        return 0

    # Stop distance = 2x ATR (standard practice)
    stop_distance = atr * 2
    # Round stop to tick size
    if tick_size > 0:
        stop_distance = math.ceil(stop_distance / tick_size) * tick_size

    qty = int(risk_per_trade / stop_distance)
    return max(0, qty)


def fixed_fractional(
    capital: float, risk_pct: float, stop_distance: float,
) -> int:
    """Basic position sizing: risk fixed % of capital.

    Args:
        capital: Current account capital.
        risk_pct: Percentage of capital to risk (e.g. 1.0 for 1%).
        stop_distance: Distance to stop-loss in price units.

    Returns:
        Integer quantity.
    """
    if capital <= 0 or risk_pct <= 0 or stop_distance <= 0:
        return 0

    risk_amount = capital * (risk_pct / 100.0)
    qty = int(risk_amount / stop_distance)
    return max(0, qty)
