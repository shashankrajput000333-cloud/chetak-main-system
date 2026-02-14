"""TechnicalScreener -- indicator-based stock screening."""
from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ScreenResult:
    symbol: str
    score: float
    indicators: dict
    passed_filters: list[str]


class TechnicalScreener:
    """Screen stocks based on technical indicator criteria."""

    def __init__(self):
        self._filters: list[dict] = []

    def add_filter(self, name: str, indicator: str, op: str, value: float) -> None:
        """Add a screening filter.

        Args:
            name: Filter name (e.g. "RSI Oversold")
            indicator: Indicator key (e.g. "rsi_14")
            op: Operator ("gt", "lt", "eq", "gte", "lte")
            value: Threshold value
        """
        self._filters.append({"name": name, "indicator": indicator, "op": op, "value": value})

    def screen(self, symbols_data: dict[str, dict[str, float]]) -> list[ScreenResult]:
        """Screen symbols against all filters.

        Args:
            symbols_data: {symbol: {indicator: value, ...}}
        """
        results = []
        for symbol, indicators in symbols_data.items():
            passed = []
            for f in self._filters:
                ind_val = indicators.get(f["indicator"])
                if ind_val is None:
                    continue
                if _check_op(ind_val, f["op"], f["value"]):
                    passed.append(f["name"])

            if passed:
                score = len(passed) / len(self._filters) * 100 if self._filters else 0
                results.append(
                    ScreenResult(
                        symbol=symbol,
                        score=score,
                        indicators=indicators,
                        passed_filters=passed,
                    )
                )

        results.sort(key=lambda r: r.score, reverse=True)
        return results


def _check_op(val: float, op: str, threshold: float) -> bool:
    ops = {
        "gt": val > threshold,
        "lt": val < threshold,
        "eq": val == threshold,
        "gte": val >= threshold,
        "lte": val <= threshold,
    }
    return ops.get(op, False)
