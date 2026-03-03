"""Sector Rotation Detector -- RRG-style relative strength phase classification.

Pure math module. ZERO infrastructure imports (QCLAW Logic layer).

Classifies each sector index into one of four RRG quadrants based on
relative strength (RS) versus a benchmark index and RS momentum:

    LEADING:    RS > 1 AND momentum > 1  (outperforming & accelerating)
    WEAKENING:  RS > 1 AND momentum <= 1 (outperforming & decelerating)
    LAGGING:    RS <= 1 AND momentum <= 1 (underperforming & decelerating)
    IMPROVING:  RS <= 1 AND momentum > 1 (underperforming & accelerating)

Algorithm:
    - Track rolling prices for each sector and the benchmark (Nifty 50).
    - RS = sector_return_Nd / benchmark_return_Nd  (N = rs_period).
    - Momentum = RS_current / RS_Md_ago  (M = momentum_period).
    - Phase = quadrant from (RS, momentum) coordinates.

NSE sector indices:
    NIFTY BANK, NIFTY IT, NIFTY PHARMA, NIFTY AUTO,
    NIFTY METAL, NIFTY ENERGY, NIFTY FMCG, NIFTY REALTY
"""
from __future__ import annotations

from collections import deque
from enum import Enum

__all__ = ["SectorPhase", "SectorRotationDetector"]


class SectorPhase(str, Enum):
    """RRG quadrant for a sector index."""

    LEADING = "leading"
    WEAKENING = "weakening"
    LAGGING = "lagging"
    IMPROVING = "improving"


class _SectorState:
    """Internal per-symbol rolling price buffer."""

    __slots__ = ("prices", "rs_values")

    def __init__(self, max_prices: int, max_rs: int) -> None:
        self.prices: deque[float] = deque(maxlen=max_prices)
        self.rs_values: deque[float] = deque(maxlen=max_rs)


class SectorRotationDetector:
    """Classifies NSE sector indices into RRG rotation phases.

    Pure math, no infra imports. Updates on each ``on_tick`` call.

    Usage::

        detector = SectorRotationDetector()
        detector.on_tick("NIFTY 50", 22500.0)
        phase = detector.on_tick("NIFTY BANK", 48200.0)
        if phase == SectorPhase.LEADING:
            # overweight banking sector
            ...

    Parameters
    ----------
    rs_period:
        Number of price observations for the rolling return window
        used to compute relative strength.  Default 20.
    momentum_period:
        Number of RS observations to look back for momentum
        (RS_now / RS_N_ago).  Default 10.
    benchmark:
        Symbol name of the benchmark index.  Default ``"NIFTY 50"``.
    """

    def __init__(
        self,
        rs_period: int = 20,
        momentum_period: int = 10,
        benchmark: str = "NIFTY 50",
    ) -> None:
        self._rs_period = rs_period
        self._momentum_period = momentum_period
        self._benchmark = benchmark
        # Need rs_period + 1 prices to compute an rs_period return,
        # plus momentum_period extra RS values for momentum lookback.
        self._max_prices = rs_period + momentum_period + 2
        self._max_rs = momentum_period + 2
        self._states: dict[str, _SectorState] = {}
        self._phases: dict[str, SectorPhase] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def on_tick(self, sector_symbol: str, price: float) -> SectorPhase | None:
        """Ingest a new price observation and return the sector phase.

        Must be called for the *benchmark* symbol as well as sector symbols.
        Returns ``None`` until enough data has accumulated for both the
        sector and the benchmark to compute RS and momentum.
        """
        state = self._get_state(sector_symbol)
        state.prices.append(price)

        # Benchmark ticks update its buffer but never get a phase.
        if sector_symbol == self._benchmark:
            return None

        return self._classify_sector(sector_symbol)

    def get_phase(self, sector: str) -> SectorPhase | None:
        """Return the last-computed phase for *sector*, or ``None``."""
        return self._phases.get(sector)

    def get_leading_sectors(self) -> list[str]:
        """Return all sectors currently in the LEADING quadrant."""
        return [
            s for s, p in self._phases.items()
            if p == SectorPhase.LEADING and s != self._benchmark
        ]

    def reset(self) -> None:
        """Clear all per-sector state and phase history."""
        self._states.clear()
        self._phases.clear()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_state(self, symbol: str) -> _SectorState:
        if symbol not in self._states:
            self._states[symbol] = _SectorState(
                max_prices=self._max_prices,
                max_rs=self._max_rs,
            )
        return self._states[symbol]

    def _compute_return(self, prices: deque[float], period: int) -> float | None:
        """Rolling return over *period* observations.

        Returns ``None`` if fewer than ``period + 1`` observations exist.
        """
        if len(prices) < period + 1:
            return None
        old = prices[-(period + 1)]
        if old == 0.0:
            return None
        return (prices[-1] - old) / old

    def _classify_sector(self, sector: str) -> SectorPhase | None:
        """Compute RS, momentum, and assign the RRG quadrant."""
        bench_state = self._states.get(self._benchmark)
        if bench_state is None:
            return None

        sector_state = self._states[sector]

        # 1. Compute rolling returns.
        sector_ret = self._compute_return(sector_state.prices, self._rs_period)
        bench_ret = self._compute_return(bench_state.prices, self._rs_period)

        if sector_ret is None or bench_ret is None:
            return None

        # 2. Relative Strength.
        # RS = (1 + sector_return) / (1 + bench_return)
        # Using (1+r) ratio avoids division-by-zero when bench_ret == 0.
        rs = (1.0 + sector_ret) / (1.0 + bench_ret)
        sector_state.rs_values.append(rs)

        # 3. Momentum = RS_now / RS_{momentum_period ago}.
        if len(sector_state.rs_values) < self._momentum_period + 1:
            return None

        old_rs = sector_state.rs_values[-(self._momentum_period + 1)]
        if old_rs == 0.0:
            return None
        momentum = rs / old_rs

        # 4. Quadrant classification.
        if rs > 1.0 and momentum > 1.0:
            phase = SectorPhase.LEADING
        elif rs > 1.0:
            phase = SectorPhase.WEAKENING
        elif momentum > 1.0:
            phase = SectorPhase.IMPROVING
        else:
            phase = SectorPhase.LAGGING

        self._phases[sector] = phase
        return phase
