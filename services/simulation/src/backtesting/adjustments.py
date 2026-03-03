"""Corporate action adjustments for historical price data.

Adjusts OHLCV candles for stock splits, bonus issues, and dividends so that
backtests use properly adjusted historical prices.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal


@dataclass(frozen=True, slots=True)
class CorporateAction:
    """A single corporate action event.

    Attributes:
        action_type: One of "split", "bonus", or "dividend".
        date: ISO-format date string (e.g. "2025-06-15"). Candles *before*
              this date are adjusted; candles on or after are left unchanged.
        ratio: Adjustment ratio for splits and bonuses. For a 1:2 split use
               2.0; for a 1:1 bonus use 1.0.
        amount: Absolute amount for dividend adjustments (e.g. 10.0 for ₹10).
    """

    action_type: Literal["split", "bonus", "dividend"]
    date: str  # ISO format "YYYY-MM-DD"
    ratio: float
    amount: float


_OHLC_FIELDS = ("open", "high", "low", "close")


def _date_str_to_epoch_ms(date_str: str) -> int:
    """Convert an ISO date string to epoch milliseconds (UTC midnight)."""
    dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=UTC)
    return int(dt.timestamp() * 1000)


def _apply_split(candle: dict, ratio: float) -> dict:
    """Adjust a single pre-split candle: divide OHLC, multiply volume."""
    adjusted = dict(candle)
    for field in _OHLC_FIELDS:
        adjusted[field] = candle[field] / ratio
    adjusted["volume"] = int(candle["volume"] * ratio)
    return adjusted


def _apply_bonus(candle: dict, bonus_ratio: float) -> dict:
    """Adjust a single pre-bonus candle: divide OHLC by (1 + ratio), multiply volume."""
    divisor = 1.0 + bonus_ratio
    adjusted = dict(candle)
    for field in _OHLC_FIELDS:
        adjusted[field] = candle[field] / divisor
    adjusted["volume"] = int(candle["volume"] * divisor)
    return adjusted


def _apply_dividend(candle: dict, amount: float) -> dict:
    """Adjust a single pre-ex-date candle: subtract dividend from OHLC."""
    adjusted = dict(candle)
    for field in _OHLC_FIELDS:
        adjusted[field] = candle[field] - amount
    return adjusted


def adjust_prices(
    candles: list[dict],
    actions: list[CorporateAction],
) -> list[dict]:
    """Apply corporate action adjustments to historical candles.

    Candles with ``timestamp`` strictly before the action ``date`` are
    adjusted.  Candles on or after the action date are left untouched.

    Multiple actions are applied sequentially (earliest date first) so that
    compound adjustments (e.g. a split followed by a bonus) accumulate
    correctly.

    Args:
        candles: List of OHLCV candle dicts. Each must contain ``timestamp``
                 (epoch-ms), ``open``, ``high``, ``low``, ``close``, and
                 ``volume`` keys.
        actions: List of :class:`CorporateAction` instances to apply.

    Returns:
        A new list of candle dicts with adjusted values.  The original list
        and its dicts are not mutated.
    """
    # Sort actions by date (earliest first) so adjustments compose correctly.
    sorted_actions = sorted(actions, key=lambda a: a.date)

    # Start with shallow copies so we never mutate the caller's data.
    result: list[dict] = [dict(c) for c in candles]

    for action in sorted_actions:
        action_epoch_ms = _date_str_to_epoch_ms(action.date)
        adjusted: list[dict] = []

        for candle in result:
            if candle["timestamp"] < action_epoch_ms:
                if action.action_type == "split":
                    adjusted.append(_apply_split(candle, action.ratio))
                elif action.action_type == "bonus":
                    adjusted.append(_apply_bonus(candle, action.ratio))
                elif action.action_type == "dividend":
                    adjusted.append(_apply_dividend(candle, action.amount))
                else:
                    adjusted.append(dict(candle))
            else:
                adjusted.append(dict(candle))

        result = adjusted

    return result
