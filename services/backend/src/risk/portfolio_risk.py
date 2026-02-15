"""Portfolio risk engine -- VaR, stress testing, concentration, correlation.

Provides portfolio-level risk analytics:
  - Historical VaR (1-day, 5-day at 95% and 99% confidence)
  - Stress testing (scenario-based)
  - Sector/instrument concentration limits
  - Correlation matrix monitoring
  - Max drawdown with confidence intervals
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class PortfolioPosition:
    """Position in the portfolio for risk calculation."""

    symbol: str
    sector: str = ""
    quantity: int = 0
    avg_price: Decimal = Decimal("0")
    current_price: Decimal = Decimal("0")
    weight: float = 0.0  # portfolio weight (0-1), float for numpy compat

    @property
    def market_value(self) -> Decimal:
        return self.current_price * Decimal(str(abs(self.quantity)))

    @property
    def pnl(self) -> Decimal:
        return (self.current_price - self.avg_price) * Decimal(str(self.quantity))


@dataclass
class VaRResult:
    """Value at Risk calculation result."""

    var_95_1d: float = 0.0  # 95% 1-day VaR (₹)
    var_99_1d: float = 0.0  # 99% 1-day VaR
    var_95_5d: float = 0.0  # 95% 5-day VaR
    var_99_5d: float = 0.0  # 99% 5-day VaR
    expected_shortfall_95: float = 0.0  # CVaR / Expected Shortfall
    method: str = "historical"
    portfolio_value: float = 0.0
    confidence_intervals: dict = field(default_factory=dict)


@dataclass
class StressTestResult:
    """Result from a single stress test scenario."""

    scenario_name: str
    description: str
    portfolio_pnl: float
    portfolio_pnl_pct: float
    worst_position: str = ""
    worst_position_pnl: float = 0.0


@dataclass
class ConcentrationReport:
    """Sector/instrument concentration analysis."""

    sector_weights: dict[str, float] = field(default_factory=dict)  # sector -> weight
    top_positions: list[tuple[str, float]] = field(default_factory=list)  # (symbol, weight)
    hhi_index: float = 0.0  # Herfindahl-Hirschman Index (0-10000)
    max_single_position_pct: float = 0.0
    breaches: list[str] = field(default_factory=list)


@dataclass
class CorrelationResult:
    """Correlation matrix analysis."""

    matrix: dict[str, dict[str, float]] = field(default_factory=dict)
    high_correlations: list[tuple[str, str, float]] = field(default_factory=list)  # pairs > 0.7
    portfolio_diversification_ratio: float = 0.0


# ---------------------------------------------------------------------------
# Portfolio Risk Engine
# ---------------------------------------------------------------------------

class PortfolioRiskEngine:
    """Compute portfolio-level risk metrics.

    Usage::

        engine = PortfolioRiskEngine()
        engine.update_positions(positions)
        engine.update_returns(historical_returns)

        var = engine.compute_var()
        stress = engine.run_stress_tests()
        conc = engine.check_concentration()
        corr = engine.compute_correlations()
    """

    def __init__(
        self,
        max_single_position_pct: float = 20.0,
        max_sector_pct: float = 40.0,
        correlation_threshold: float = 0.7,
    ) -> None:
        self._max_single_pct = max_single_position_pct
        self._max_sector_pct = max_sector_pct
        self._corr_threshold = correlation_threshold
        self._positions: list[PortfolioPosition] = []
        self._returns: dict[str, np.ndarray] = {}  # symbol -> daily return array

    def update_positions(self, positions: list[PortfolioPosition]) -> None:
        """Update current portfolio positions."""
        self._positions = positions
        total_value = sum(p.market_value for p in positions)
        for p in self._positions:
            p.weight = float(p.market_value / total_value) if total_value > 0 else 0.0

    def update_returns(self, returns: dict[str, list[float]]) -> None:
        """Update historical daily returns per symbol."""
        self._returns = {sym: np.array(rets) for sym, rets in returns.items()}

    @property
    def portfolio_value(self) -> float:
        return float(sum(p.market_value for p in self._positions))

    # ── VaR ───────────────────────────────────────────────────────────

    def compute_var(self, lookback_days: int = 252) -> VaRResult:
        """Compute historical VaR using portfolio return distribution."""
        port_returns = self._portfolio_returns(lookback_days)
        if len(port_returns) < 30:
            return VaRResult(method="historical", portfolio_value=self.portfolio_value)

        pv = self.portfolio_value
        sorted_rets = np.sort(port_returns)

        # VaR at percentiles
        var_95_pct = float(np.percentile(sorted_rets, 5))
        var_99_pct = float(np.percentile(sorted_rets, 1))

        var_95_1d = abs(var_95_pct * pv)
        var_99_1d = abs(var_99_pct * pv)
        var_95_5d = var_95_1d * math.sqrt(5)
        var_99_5d = var_99_1d * math.sqrt(5)

        # Expected Shortfall (CVaR): average of returns below VaR
        tail = sorted_rets[sorted_rets <= var_95_pct]
        es_95 = abs(float(np.mean(tail)) * pv) if len(tail) > 0 else var_95_1d

        return VaRResult(
            var_95_1d=round(var_95_1d, 2),
            var_99_1d=round(var_99_1d, 2),
            var_95_5d=round(var_95_5d, 2),
            var_99_5d=round(var_99_5d, 2),
            expected_shortfall_95=round(es_95, 2),
            method="historical",
            portfolio_value=round(pv, 2),
        )

    # ── Stress Testing ────────────────────────────────────────────────

    # Sector-specific beta multipliers for Indian equity market.
    # Beta > 1.0 = more volatile than Nifty 50 in that scenario.
    SECTOR_BETAS: dict[str, float] = {
        "IT": 1.2,
        "Banking": 1.5,
        "Finance": 1.4,
        "NBFC": 1.3,
        "Pharma": 0.8,
        "FMCG": 0.6,
        "Auto": 1.1,
        "Metal": 1.4,
        "Energy": 1.0,
        "Infra": 1.2,
        "Realty": 1.6,
        "Telecom": 0.9,
        "Media": 1.1,
        "Cement": 1.0,
        "Chemical": 1.0,
        "Unknown": 1.0,
    }

    def run_stress_tests(
        self,
        sector_betas: dict[str, float] | None = None,
    ) -> list[StressTestResult]:
        """Run predefined stress test scenarios with sector-specific betas.

        Each position's shock is scaled by its sector beta multiplier:
        ``effective_shock = base_shock * sector_beta``.
        """
        betas = sector_betas or self.SECTOR_BETAS
        pv = self.portfolio_value
        scenarios = [
            ("Market Crash -10%", "Broad market falls 10%", -0.10),
            ("Market Crash -20%", "Severe market crash", -0.20),
            ("Flash Crash -5%", "Intraday flash crash", -0.05),
            ("Volatility Spike 2x", "VIX doubles, ~3% adverse move", -0.03),
            ("Sector Rotation -15%", "Sector falls 15%, others flat", -0.15),
            ("Bull Run +10%", "Strong rally", 0.10),
            ("Rate Hike Shock", "RBI emergency rate hike, -5% equity", -0.05),
        ]
        results = []
        for name, desc, shock in scenarios:
            total_pnl = Decimal("0")
            worst_sym = ""
            worst_pnl = Decimal("0")
            for pos in self._positions:
                sector = pos.sector or "Unknown"
                beta = Decimal(str(betas.get(sector, 1.0)))
                effective_shock = Decimal(str(shock)) * beta
                pos_pnl = pos.market_value * effective_shock
                total_pnl += pos_pnl
                if pos_pnl < worst_pnl:
                    worst_pnl = pos_pnl
                    worst_sym = pos.symbol

            results.append(StressTestResult(
                scenario_name=name,
                description=desc,
                portfolio_pnl=float(round(total_pnl, 2)),
                portfolio_pnl_pct=round(float(total_pnl) / pv * 100 if pv > 0 else 0, 2),
                worst_position=worst_sym,
                worst_position_pnl=float(round(worst_pnl, 2)),
            ))
        return results

    # ── Concentration ─────────────────────────────────────────────────

    def check_concentration(self) -> ConcentrationReport:
        """Check sector and position concentration limits."""
        sector_values: dict[str, Decimal] = {}
        for p in self._positions:
            sector = p.sector or "Unknown"
            sector_values[sector] = sector_values.get(sector, Decimal("0")) + p.market_value

        pv = self.portfolio_value
        sector_weights = {s: round(float(v) / pv * 100, 2) if pv > 0 else 0 for s, v in sector_values.items()}

        position_weights = sorted(
            [(p.symbol, round(p.weight * 100, 2)) for p in self._positions],
            key=lambda x: x[1], reverse=True,
        )

        # HHI Index (sum of squared weights * 10000)
        hhi = sum(p.weight ** 2 for p in self._positions) * 10_000

        max_single = max((p.weight * 100 for p in self._positions), default=0)

        breaches = []
        for sym, wt in position_weights:
            if wt > self._max_single_pct:
                breaches.append(f"Position {sym} at {wt:.1f}% exceeds {self._max_single_pct}% limit")
        for sector, wt in sector_weights.items():
            if wt > self._max_sector_pct:
                breaches.append(f"Sector {sector} at {wt:.1f}% exceeds {self._max_sector_pct}% limit")

        return ConcentrationReport(
            sector_weights=sector_weights,
            top_positions=position_weights[:10],
            hhi_index=round(hhi, 1),
            max_single_position_pct=round(max_single, 2),
            breaches=breaches,
        )

    # ── Correlation ───────────────────────────────────────────────────

    def compute_correlations(self) -> CorrelationResult:
        """Compute return correlation matrix between portfolio positions."""
        symbols = [p.symbol for p in self._positions if p.symbol in self._returns]
        if len(symbols) < 2:
            return CorrelationResult()

        # Build return matrix
        min_len = min(len(self._returns[s]) for s in symbols)
        matrix_data = np.array([self._returns[s][-min_len:] for s in symbols])
        corr_matrix = np.corrcoef(matrix_data)

        # Convert to dict format
        corr_dict: dict[str, dict[str, float]] = {}
        high_corrs: list[tuple[str, str, float]] = []
        for i, si in enumerate(symbols):
            corr_dict[si] = {}
            for j, sj in enumerate(symbols):
                val = round(float(corr_matrix[i, j]), 3)
                corr_dict[si][sj] = val
                if i < j and abs(val) >= self._corr_threshold:
                    high_corrs.append((si, sj, val))

        # Diversification ratio
        weights = np.array([p.weight for p in self._positions if p.symbol in self._returns])
        if len(weights) > 0 and weights.sum() > 0:
            weighted_vol = sum(weights[i] * float(np.std(self._returns[symbols[i]])) for i in range(len(symbols)))
            port_vol = float(np.std(matrix_data @ weights[:len(symbols)]))
            div_ratio = weighted_vol / port_vol if port_vol > 0 else 1.0
        else:
            div_ratio = 1.0

        return CorrelationResult(
            matrix=corr_dict,
            high_correlations=high_corrs,
            portfolio_diversification_ratio=round(div_ratio, 3),
        )

    # ── Correlation Alerts ──────────────────────────────────────────

    def check_correlation_spikes(
        self,
        lookback_short: int = 20,
        lookback_long: int = 120,
        spike_threshold: float = 0.3,
    ) -> list[dict[str, Any]]:
        """Detect correlation spikes between strategy/symbol returns.

        Compares short-window correlations vs long-window correlations.
        A spike is when short-window correlation exceeds long-window by
        ``spike_threshold`` (strategies converging during drawdowns).

        Returns list of alert dicts with pair, short/long corr, and delta.
        """
        symbols = [p.symbol for p in self._positions if p.symbol in self._returns]
        if len(symbols) < 2:
            return []

        alerts: list[dict[str, Any]] = []
        for i in range(len(symbols)):
            for j in range(i + 1, len(symbols)):
                si, sj = symbols[i], symbols[j]
                ri, rj = self._returns[si], self._returns[sj]
                min_len = min(len(ri), len(rj))
                if min_len < lookback_long:
                    continue

                short_i = ri[-lookback_short:]
                short_j = rj[-lookback_short:]
                long_i = ri[-lookback_long:]
                long_j = rj[-lookback_long:]

                short_corr = float(np.corrcoef(short_i, short_j)[0, 1])
                long_corr = float(np.corrcoef(long_i, long_j)[0, 1])
                delta = short_corr - long_corr

                if delta >= spike_threshold:
                    alerts.append({
                        "pair": (si, sj),
                        "short_corr": round(short_corr, 3),
                        "long_corr": round(long_corr, 3),
                        "delta": round(delta, 3),
                        "severity": "critical" if delta > 0.5 else "warning",
                        "message": f"{si}/{sj} correlation spiked from {long_corr:.2f} to {short_corr:.2f} "
                                   f"(+{delta:.2f}) -- strategies may be converging",
                    })

        return alerts

    # ── Internal helpers ──────────────────────────────────────────────

    def _portfolio_returns(self, lookback: int = 252) -> np.ndarray:
        """Compute weighted portfolio daily returns."""
        symbols = [p.symbol for p in self._positions if p.symbol in self._returns]
        if not symbols:
            return np.array([])

        min_len = min(len(self._returns[s]) for s in symbols)
        min_len = min(min_len, lookback)

        port_returns = np.zeros(min_len)
        for pos in self._positions:
            if pos.symbol in self._returns:
                rets = self._returns[pos.symbol][-min_len:]
                port_returns += pos.weight * rets

        return port_returns
