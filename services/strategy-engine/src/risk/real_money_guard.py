"""RealMoneyGuard — safety layer that must pass ALL checks before real money orders.

Disabled by default. Must be explicitly enabled. Pure Q-Logic, zero infra imports.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GuardResult:
    """Outcome of a real-money guard check."""

    approved: bool
    reason: str


class RealMoneyGuard:
    """Multi-check gate for real-money order approval.

    When *enabled* is False (the default), every call to ``check()`` returns
    ``GuardResult(approved=True, reason="disabled — passthrough")``.
    """

    def __init__(
        self,
        *,
        enabled: bool = False,
        min_profitable_days: int = 20,
        min_walk_forward_sharpe: float = 0.5,
        max_daily_loss_pct: float = 5.0,
        max_positions: int = 2,
        min_expected_return_pct: float = 0.15,
        min_meta_confidence: float = 0.7,
    ) -> None:
        self.enabled = enabled
        self.min_profitable_days = min_profitable_days
        self.min_walk_forward_sharpe = min_walk_forward_sharpe
        self.max_daily_loss_pct = max_daily_loss_pct
        self.max_positions = max_positions
        self.min_expected_return_pct = min_expected_return_pct
        self.min_meta_confidence = min_meta_confidence

    def check(
        self,
        *,
        profitable_days: int,
        walk_forward_sharpe: float,
        daily_loss: float,
        capital: float,
        current_positions: int,
        expected_return_pct: float,
        meta_confidence: float = 1.0,
    ) -> GuardResult:
        """Run all safety checks. Returns first failure or all-pass."""
        if not self.enabled:
            return GuardResult(approved=True, reason="disabled — passthrough")

        # Check 1: track record
        if profitable_days < self.min_profitable_days:
            return GuardResult(
                approved=False,
                reason=(
                    f"Insufficient track record: {profitable_days} profitable days"
                    f" < {self.min_profitable_days} required"
                ),
            )

        # Check 2: walk-forward Sharpe
        if walk_forward_sharpe < self.min_walk_forward_sharpe:
            return GuardResult(
                approved=False,
                reason=(
                    f"Walk-forward Sharpe {walk_forward_sharpe:.2f}"
                    f" < {self.min_walk_forward_sharpe:.2f} minimum"
                ),
            )

        # Check 3: daily loss limit
        if daily_loss < 0 and capital > 0:
            loss_pct = abs(daily_loss) / capital * 100
            if loss_pct > self.max_daily_loss_pct:
                return GuardResult(
                    approved=False,
                    reason=(
                        f"Daily loss {loss_pct:.1f}% exceeds"
                        f" {self.max_daily_loss_pct:.1f}% limit"
                    ),
                )

        # Check 4: position count
        if current_positions >= self.max_positions:
            return GuardResult(
                approved=False,
                reason=(
                    f"Position limit reached: {current_positions}"
                    f" >= {self.max_positions} max"
                ),
            )

        # Check 5: expected return vs cost
        if expected_return_pct < self.min_expected_return_pct:
            return GuardResult(
                approved=False,
                reason=(
                    f"Expected return {expected_return_pct:.2f}% too low"
                    f" — minimum {self.min_expected_return_pct:.2f}% required"
                    " to cover costs"
                ),
            )

        # Check 6: meta-model confidence
        if meta_confidence < self.min_meta_confidence:
            return GuardResult(
                approved=False,
                reason=(
                    f"Meta-confidence {meta_confidence:.2f}"
                    f" < {self.min_meta_confidence:.2f} threshold"
                ),
            )

        return GuardResult(approved=True, reason="All checks passed")
