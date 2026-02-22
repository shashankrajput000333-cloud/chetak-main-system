"""RiskCheck ABC and composable RiskPipeline.

Shared across Pod 5 (Backend OMS) and Pod 6 (Strategy Engine).

The pipeline runs registered checks in **cost order** (ascending) so that
cheap checks (e.g. duplicate detection) reject before expensive checks
(e.g. position concentration queries).

Each check receives a ``RiskContext`` with portfolio/account state and must
return a ``RiskCheckResult``.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from chetak_models.order import OrderRequest

from .result import RiskCheckResult

logger = logging.getLogger(__name__)

__all__ = [
    "RiskCheck",
    "RiskContext",
    "RiskPipeline",
    "RISK_CHECK_REGISTRY",
    "register_risk_check",
]


# ---------------------------------------------------------------------------
# Context passed to every risk check
# ---------------------------------------------------------------------------


@dataclass
class RiskContext:
    """Snapshot of portfolio and account state for risk evaluation.

    Populated by the OMS gateway before invoking the pipeline.
    """

    account_id: str = ""
    open_positions: dict[str, int] = field(default_factory=dict)  # symbol -> qty
    daily_order_count: int = 0
    daily_pnl: float = 0.0
    capital: float = 0.0
    max_capital_per_order_pct: float = 5.0  # %
    metadata: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Abstract Base Class
# ---------------------------------------------------------------------------


class RiskCheck(ABC):
    """Abstract base for a single composable risk check.

    Subclasses must set ``name`` (unique identifier) and ``cost`` (int, lower
    values run first) and implement ``check()``.
    """

    name: str = "base_check"
    cost: int = 100  # lower = run first (cheapest-first ordering)

    @abstractmethod
    def check(self, order: OrderRequest, context: RiskContext) -> RiskCheckResult:
        """Evaluate one risk rule against the order.

        Args:
            order: The order to validate.
            context: Current portfolio/account snapshot.

        Returns:
            RiskCheckResult with approved=True/False and optional reason.
        """
        ...

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name={self.name!r} cost={self.cost}>"


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

RISK_CHECK_REGISTRY: list[type[RiskCheck]] = []


def register_risk_check(cls: type[RiskCheck]) -> type[RiskCheck]:
    """Decorator to register a risk check.

    Usage::

        @register_risk_check
        class MyCheck(RiskCheck):
            name = "my_check"
            cost = 10
            def check(self, order, context) -> RiskCheckResult: ...
    """
    if not issubclass(cls, RiskCheck):
        raise TypeError(f"{cls.__name__} must extend RiskCheck to be registered")

    # Prevent duplicate registration
    existing_names = {c.name for c in RISK_CHECK_REGISTRY}
    if cls.name in existing_names:
        logger.warning("Overwriting risk check '%s' with %s", cls.name, cls.__name__)
        RISK_CHECK_REGISTRY[:] = [c for c in RISK_CHECK_REGISTRY if c.name != cls.name]

    RISK_CHECK_REGISTRY.append(cls)
    # Keep sorted by cost for cheapest-first execution
    RISK_CHECK_REGISTRY.sort(key=lambda c: c.cost)
    logger.debug("Registered risk check: %s (cost=%d)", cls.name, cls.cost)
    return cls


# ---------------------------------------------------------------------------
# Composable Pipeline
# ---------------------------------------------------------------------------


class RiskPipeline:
    """Runs all registered risk checks in cost order.

    The pipeline short-circuits on the first rejection for maximum efficiency.
    """

    def __init__(self, checks: list[RiskCheck] | None = None) -> None:
        if checks is not None:
            self._checks = sorted(checks, key=lambda c: c.cost)
        else:
            # Instantiate all registered checks
            self._checks = sorted(
                [cls() for cls in RISK_CHECK_REGISTRY], key=lambda c: c.cost
            )

    def run(
        self,
        order: OrderRequest,
        context: RiskContext,
        *,
        fail_fast: bool = True,
    ) -> list[RiskCheckResult]:
        """Execute all checks against the order.

        Args:
            order: The order to validate.
            context: Current portfolio/account snapshot.
            fail_fast: If True, stop on first rejection. If False, run all.

        Returns:
            List of RiskCheckResult (one per check that ran).
        """
        results: list[RiskCheckResult] = []
        for check in self._checks:
            try:
                result = check.check(order, context)
            except Exception:
                logger.exception("Risk check '%s' raised an exception", check.name)
                result = RiskCheckResult(
                    approved=False,
                    check_name=check.name,
                    reason="Internal error in risk check",
                )
            results.append(result)
            if fail_fast and not result.approved:
                logger.info(
                    "Risk pipeline rejected by '%s': %s",
                    check.name,
                    result.reason,
                )
                break
        return results

    @property
    def check_names(self) -> list[str]:
        """Names of all checks in execution order."""
        return [c.name for c in self._checks]

    def is_approved(self, results: list[RiskCheckResult]) -> bool:
        """Convenience: True if all results are approved."""
        return all(r.approved for r in results)
