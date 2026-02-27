"""RiskPipelineGuard -- adapter wrapping chetak-risk-common RiskPipeline as an OMS guard.

Runs registered RiskChecks (via chetak-risk-common) that are NOT already covered
by RiskLayer3.  By default, excludes ``duplicate_order``, ``max_order_value``,
and ``daily_order_limit`` (already handled by RiskLayer3) and keeps
``position_concentration`` as the unique portfolio-level check.

QCLAW: Q-Logic layer (no infrastructure imports).
"""
from __future__ import annotations

import logging

from chetak_models.order import OrderRequest
from chetak_risk_common import (
    RISK_CHECK_REGISTRY,
    RiskContext,
    RiskPipeline,
)

from ..funds_cache import FundsCache
from ..models import OrderAckFactory

logger = logging.getLogger(__name__)

__all__ = ["RiskPipelineGuard"]

# Checks already handled by RiskLayer3 -- skip in the pipeline to avoid
# double-rejecting on the same rules with subtly different key schemas.
_DEFAULT_EXCLUDED = frozenset({
    "duplicate_order", "max_order_value", "daily_order_limit",
    "lot_size", "circuit_limit",
})


class RiskPipelineGuard:
    """OMS guard adapter for the composable RiskPipeline.

    Returns ``OrderAck`` on rejection, ``None`` when all checks pass.
    Matches the guard-chain signature used in ``LocalOMSGateway.submit_order``.
    """

    def __init__(
        self,
        pipeline: RiskPipeline | None = None,
        context_builder: RiskContextBuilder | None = None,
        excluded_checks: frozenset[str] = _DEFAULT_EXCLUDED,
    ) -> None:
        if pipeline is not None:
            self._pipeline = pipeline
        else:
            # Build pipeline from registry, excluding overlapping checks
            checks = [
                cls()
                for cls in RISK_CHECK_REGISTRY
                if cls.name not in excluded_checks
            ]
            self._pipeline = RiskPipeline(checks=checks)
        self._context_builder = context_builder

    def check(
        self,
        request: OrderRequest,
        context: RiskContext | None = None,
    ):
        """Run pipeline checks. Returns OrderAck on rejection, None on pass."""
        ctx = context if context is not None else RiskContext()
        results = self._pipeline.run(request, ctx)
        for result in results:
            if not result.approved:
                logger.warning(
                    "RiskPipeline rejected: check=%s reason=%s (strategy=%s symbol=%s)",
                    result.check_name, result.reason,
                    request.strategy_id, request.symbol,
                )
                return OrderAckFactory.rejected(
                    request,
                    f"risk_pipeline_{result.check_name}: {result.reason}",
                )
        return None

    @property
    def check_names(self) -> list[str]:
        """Names of checks that will run."""
        return self._pipeline.check_names


class RiskContextBuilder:
    """Builds RiskContext from current OMS state.

    Receives pre-computed values (daily_order_count, capital) from the
    gateway or DI layer.  No infrastructure imports here — the caller is
    responsible for reading from Redis / DB and passing values in.

    If a ``FundsCache`` is provided, live broker capital is used instead
    of the hardcoded default.
    """

    def __init__(
        self,
        capital: float = 2_000_000.0,
        max_capital_per_order_pct: float = 5.0,
        funds_cache: FundsCache | None = None,
    ) -> None:
        self._default_capital = capital
        self._max_pct = max_capital_per_order_pct
        self._funds_cache = funds_cache

    def build(
        self,
        daily_order_count: int = 0,
        daily_pnl: float = 0.0,
        open_positions: dict[str, int] | None = None,
    ) -> RiskContext:
        capital = self._funds_cache.available_capital if self._funds_cache else self._default_capital
        return RiskContext(
            daily_order_count=daily_order_count,
            daily_pnl=daily_pnl,
            capital=capital,
            max_capital_per_order_pct=self._max_pct,
            open_positions=open_positions or {},
        )
