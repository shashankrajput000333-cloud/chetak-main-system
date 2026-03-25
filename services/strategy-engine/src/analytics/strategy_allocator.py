"""StrategyAllocator — capital-weighted allocation with safety rails.

Pure functions (QCLAW Logic layer). No I/O imports.

Algorithm:
  1. Emergency filter: 3+ consecutive losses → disable
  2. Special cases: pair_trading (manual), ml_signal (needs model), NaN (skip)
  3. Sharpe filter: blended_sharpe < min_sharpe → disable
  4. Half-Kelly fractions adjusted by correlation penalty
  5. Proportional allocation capped at max_single_pct
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StrategyScore:
    """Input: per strategy×symbol performance data."""

    strategy_type: str
    symbol: str
    sharpe_20d: float
    sharpe_backtest: float
    pnl_20d: float
    win_rate_20d: float
    consecutive_losses: int
    correlation_penalty: float  # 0.3-1.0 from CorrelationRiskMonitor
    regime_affinity: float  # 0-1.3 from regime matrix


@dataclass(frozen=True, slots=True)
class AllocationDecision:
    """Output: allocation decision per strategy×symbol."""

    strategy_type: str
    symbol: str
    allocation: float
    blended_sharpe: float
    active: bool
    reason: str


_MANUAL_ONLY = frozenset({"pair_trading"})


class StrategyAllocator:
    """Stateless allocator. All methods are classmethods / pure functions."""

    @classmethod
    def allocate(
        cls,
        scores: list[StrategyScore],
        *,
        risk_budget: float,
        min_sharpe: float = 0.3,
        max_single_pct: float = 0.30,
        max_type_pct: float = 0.50,
        active_ml_symbols: set[str] | None = None,
    ) -> list[AllocationDecision]:
        if not scores:
            return []

        ml_symbols = active_ml_symbols or set()
        candidates: list[tuple[StrategyScore, float, str]] = []

        for s in scores:
            if s.consecutive_losses >= 3:
                candidates.append((s, 0.0, "emergency_disable"))
                continue
            if s.strategy_type in _MANUAL_ONLY:
                candidates.append((s, 0.0, "manual_only"))
                continue
            if s.strategy_type == "ml_signal" and s.symbol not in ml_symbols:
                candidates.append((s, 0.0, "no_ml_model"))
                continue
            if math.isnan(s.sharpe_20d) or math.isnan(s.sharpe_backtest):
                candidates.append((s, 0.0, "insufficient_data"))
                continue

            blended = 0.6 * s.sharpe_20d + 0.4 * s.sharpe_backtest
            if blended < min_sharpe:
                candidates.append((s, blended, "low_sharpe"))
                continue
            candidates.append((s, blended, "active"))

        active = [(s, b) for s, b, r in candidates if r == "active"]
        inactive = [(s, b, r) for s, b, r in candidates if r != "active"]

        if not active:
            return [
                AllocationDecision(
                    strategy_type=s.strategy_type,
                    symbol=s.symbol,
                    allocation=0.0,
                    blended_sharpe=b,
                    active=False,
                    reason=r,
                )
                for s, b, r in candidates
            ]

        # Half-Kelly fractions with correlation penalty
        max_blended = max(b for _, b in active)
        fractions: list[float] = []
        for s, b in active:
            frac = 0.5 * (b / max_blended) if max_blended > 0 else 0.0
            frac *= s.correlation_penalty
            fractions.append(frac)

        max_alloc = risk_budget * max_single_pct
        _ = max_type_pct  # reserved for future type-level cap

        # Allocation: Half-Kelly fractions scaled by budget.
        # When total Kelly < 1.0 (conservative), use raw fractions with cap.
        # When total Kelly >= 1.0 (aggressive), normalize to budget (full deploy).
        total_frac = sum(fractions)
        max_alloc = risk_budget * max_single_pct

        if total_frac <= 0:
            allocs = [0.0] * len(fractions)
        elif total_frac < 1.0:
            # Conservative: use raw fractions (total < budget = cash reserve)
            allocs = [risk_budget * f for f in fractions]
            # Apply per-strategy cap
            for i in range(len(allocs)):
                if allocs[i] > max_alloc:
                    allocs[i] = max_alloc
        else:
            # Aggressive: normalize so total = budget (fully invested)
            allocs = [risk_budget * f / total_frac for f in fractions]

        final_allocs = allocs

        results: list[AllocationDecision] = []
        for (s, b), alloc in zip(active, final_allocs, strict=False):
            results.append(
                AllocationDecision(
                    strategy_type=s.strategy_type,
                    symbol=s.symbol,
                    allocation=round(alloc, 2),
                    blended_sharpe=round(b, 4),
                    active=True,
                    reason="promoted",
                )
            )

        for s, b, reason in inactive:
            results.append(
                AllocationDecision(
                    strategy_type=s.strategy_type,
                    symbol=s.symbol,
                    allocation=0.0,
                    blended_sharpe=round(b, 4),
                    active=False,
                    reason=reason,
                )
            )

        results.sort(key=lambda r: (-r.allocation, r.strategy_type, r.symbol))
        return results
