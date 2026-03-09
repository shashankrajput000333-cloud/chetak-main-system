"""Triple Barrier Labeling (Lopez de Prado).

Labels each candle with 1 (profit) or 0 (loss) based on which barrier
is hit first: upper (take-profit), lower (stop-loss), or time (max holding).
Barriers are ATR-adaptive.

Q-Logic layer — zero infra imports.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BarrierConfig:
    """Configuration for triple barrier labeling."""

    profit_take_atr: float = 2.0
    stop_loss_atr: float = 1.0
    max_holding_bars: int = 60
    min_samples: int = 50


@dataclass(frozen=True, slots=True)
class Label:
    """Result of triple barrier labeling for a single entry point."""

    index: int
    label: int  # 1 = profit, 0 = loss
    barrier_hit: str  # "upper", "lower", "time"
    return_pct: float
    holding_bars: int
    volatility: float  # ATR at entry


class TripleBarrierLabeler:
    """Lopez de Prado triple barrier labeling.

    For each entry point, checks forward bars to see which barrier is
    hit first: upper (take-profit), lower (stop-loss), or time expiry.
    """

    def __init__(self, config: BarrierConfig | None = None) -> None:
        self.config = config or BarrierConfig()

    def label(
        self,
        closes: list[float],
        highs: list[float],
        lows: list[float],
        atr: list[float],
    ) -> list[Label]:
        """Label each entry point using triple barrier method.

        Args:
            closes: Close prices.
            highs: High prices.
            lows: Low prices.
            atr: ATR values (same length as closes).

        Returns:
            List of Label results for valid entry points.
        """
        n = len(closes)
        cfg = self.config
        labels: list[Label] = []

        for i in range(n):
            # Skip if ATR is invalid
            if math.isnan(atr[i]) or atr[i] <= 0:
                continue

            entry_price = closes[i]
            upper_barrier = entry_price + cfg.profit_take_atr * atr[i]
            lower_barrier = entry_price - cfg.stop_loss_atr * atr[i]

            barrier_hit = "time"
            hit_bar = min(i + cfg.max_holding_bars, n - 1)

            # Scan forward bars
            for j in range(i + 1, min(i + cfg.max_holding_bars + 1, n)):
                if highs[j] >= upper_barrier:
                    barrier_hit = "upper"
                    hit_bar = j
                    break
                if lows[j] <= lower_barrier:
                    barrier_hit = "lower"
                    hit_bar = j
                    break

            # Compute return at exit
            exit_price = closes[min(hit_bar, n - 1)]
            return_pct = (exit_price - entry_price) / entry_price if entry_price != 0 else 0.0

            if barrier_hit == "upper":
                lbl = 1
            elif barrier_hit == "lower":
                lbl = 0
            else:
                # Time barrier: label based on return sign
                lbl = 1 if return_pct > 0 else 0

            labels.append(
                Label(
                    index=i,
                    label=lbl,
                    barrier_hit=barrier_hit,
                    return_pct=return_pct,
                    holding_bars=hit_bar - i,
                    volatility=atr[i],
                )
            )

        return labels
