"""Risk check result DTOs."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class RiskCheckResult:
    """Outcome of a single pre-trade risk check. Immutable."""

    approved: bool
    check_name: str = ""
    reason: str | None = None


@dataclass(slots=True, frozen=True)
class RiskRejection:
    """Detailed rejection with context for audit trail."""

    check_name: str
    reason: str
    order_details: dict | None = None
    risk_level: str = "warning"     # 'warning', 'critical', 'halted'
