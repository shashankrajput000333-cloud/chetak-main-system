"""Correlation Risk Monitor -- cross-strategy position correlation tracker.

Pure math module. ZERO infrastructure imports (QCLAW Logic layer).

Tracks rolling return correlations between symbols to prevent concentrated
portfolio exposure when multiple strategies go long on correlated assets.

Usage::

    monitor = CorrelationRiskMonitor(lookback=100, max_portfolio_correlation=0.7)
    monitor.update("RELIANCE", Decimal("2500"))
    monitor.update("TCS", Decimal("3200"))
    penalty = monitor.get_penalty("RELIANCE", {"strat_1": ["RELIANCE", "TCS"]})
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from decimal import Decimal

__all__ = ["ConcentrationWarning", "CorrelationRiskMonitor"]


@dataclass(frozen=True, slots=True)
class ConcentrationWarning:
    """Warning when two symbols have high correlation across strategies."""

    symbol_pair: tuple[str, str]
    correlation: float
    strategies_exposed: list[str]
    severity: str  # "warning" or "critical"


class CorrelationRiskMonitor:
    """Tracks cross-strategy position correlation using rolling return correlation.

    Pure math, no infra imports.

    Penalty logic:
        correlation >= max_threshold -> 0.3 (70% reduction)
        correlation >= warning_threshold -> linear scale 0.3 to 1.0
        correlation < warning_threshold -> 1.0 (no penalty)
    """

    def __init__(
        self,
        lookback: int = 100,
        max_portfolio_correlation: float = 0.7,
        warning_threshold: float = 0.5,
        min_samples: int = 20,
    ) -> None:
        self._lookback = lookback
        self._max_corr = max_portfolio_correlation
        self._warn_thresh = warning_threshold
        self._min_samples = min_samples

        # Per-symbol price history and return series
        self._prices: dict[str, deque[float]] = {}
        self._returns: dict[str, deque[float]] = {}

        # Cached correlation matrix (recomputed on demand)
        self._corr_cache: dict[tuple[str, str], float] = {}
        self._cache_dirty = True

    def update(self, symbol: str, price: Decimal | float) -> None:
        """Feed a price update to build return series."""
        p = float(price)

        if symbol not in self._prices:
            self._prices[symbol] = deque(maxlen=self._lookback + 1)
            self._returns[symbol] = deque(maxlen=self._lookback)

        prices = self._prices[symbol]
        returns = self._returns[symbol]

        if prices:
            prev = prices[-1]
            if prev > 0:
                ret = (p - prev) / prev
                returns.append(ret)

        prices.append(p)
        self._cache_dirty = True

    def get_correlation(self, symbol_a: str, symbol_b: str) -> float:
        """Compute Pearson correlation between two symbols' return series."""
        if symbol_a == symbol_b:
            return 1.0

        key = tuple(sorted([symbol_a, symbol_b]))
        if not self._cache_dirty and key in self._corr_cache:
            return self._corr_cache[key]

        returns_a = self._returns.get(symbol_a)
        returns_b = self._returns.get(symbol_b)

        if not returns_a or not returns_b:
            return 0.0

        # Align series to common length
        n = min(len(returns_a), len(returns_b))
        if n < self._min_samples:
            return 0.0

        a = list(returns_a)[-n:]
        b = list(returns_b)[-n:]

        corr = self._pearson(a, b)
        self._corr_cache[key] = corr
        return corr

    @staticmethod
    def _pearson(x: list[float], y: list[float]) -> float:
        """Compute Pearson correlation coefficient."""
        n = len(x)
        if n < 2:
            return 0.0

        mean_x = sum(x) / n
        mean_y = sum(y) / n

        cov = 0.0
        var_x = 0.0
        var_y = 0.0

        for i in range(n):
            dx = x[i] - mean_x
            dy = y[i] - mean_y
            cov += dx * dy
            var_x += dx * dx
            var_y += dy * dy

        denom = math.sqrt(var_x * var_y)
        if denom < 1e-12:
            return 0.0
        return cov / denom

    def check_portfolio_concentration(
        self, positions: dict[str, list[str]],
    ) -> list[ConcentrationWarning]:
        """Check all symbol pairs across strategies for correlation risk.

        Args:
            positions: {strategy_id: [symbols with open positions]}

        Returns:
            List of ConcentrationWarning for correlated pairs.
        """
        warnings: list[ConcentrationWarning] = []
        # Build reverse index: symbol -> [strategy_ids]
        symbol_strategies: dict[str, list[str]] = {}
        for sid, symbols in positions.items():
            for sym in symbols:
                symbol_strategies.setdefault(sym, []).append(sid)

        # Check all pairs of symbols held by multiple strategies
        symbols = list(symbol_strategies.keys())
        checked: set[tuple[str, str]] = set()

        for i in range(len(symbols)):
            for j in range(i + 1, len(symbols)):
                sa, sb = symbols[i], symbols[j]
                pair = (sa, sb)
                if pair in checked:
                    continue
                checked.add(pair)

                corr = self.get_correlation(sa, sb)
                if corr < self._warn_thresh:
                    continue

                # Strategies exposed to both symbols
                strats_a = set(symbol_strategies.get(sa, []))
                strats_b = set(symbol_strategies.get(sb, []))
                all_exposed = sorted(strats_a | strats_b)

                severity = "critical" if corr >= self._max_corr else "warning"
                warnings.append(ConcentrationWarning(
                    symbol_pair=pair,
                    correlation=round(corr, 4),
                    strategies_exposed=all_exposed,
                    severity=severity,
                ))

        return warnings

    def get_penalty(
        self,
        symbol: str,
        existing_positions: dict[str, list[str]],
    ) -> float:
        """Returns 0.0-1.0 penalty multiplier. 1.0 = no penalty, lower = reduce size.

        Computes max correlation of this symbol with any other held symbol.
        """
        all_symbols: set[str] = set()
        for syms in existing_positions.values():
            all_symbols.update(syms)

        if not all_symbols:
            return 1.0

        max_corr = 0.0
        for other in all_symbols:
            if other == symbol:
                continue
            corr = abs(self.get_correlation(symbol, other))
            if corr > max_corr:
                max_corr = corr

        if max_corr >= self._max_corr:
            return 0.3  # 70% reduction
        if max_corr >= self._warn_thresh:
            # Linear scale from 1.0 at warn_thresh to 0.3 at max_corr
            range_span = self._max_corr - self._warn_thresh
            if range_span <= 0:
                return 0.3
            fraction = (max_corr - self._warn_thresh) / range_span
            return max(0.3, 1.0 - 0.7 * fraction)

        return 1.0

    def reset(self) -> None:
        """Clear all state."""
        self._prices.clear()
        self._returns.clear()
        self._corr_cache.clear()
        self._cache_dirty = True
