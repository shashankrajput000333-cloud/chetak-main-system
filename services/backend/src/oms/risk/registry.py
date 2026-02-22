"""RiskCheck ABC and composable RiskPipeline (re-export from chetak-risk-common).

The canonical implementation lives in ``chetak_risk_common.registry``.
This module re-exports for backward compatibility.
"""

from __future__ import annotations

from chetak_risk_common.registry import (  # noqa: F401 -- re-export
    RISK_CHECK_REGISTRY,
    RiskCheck,
    RiskContext,
    RiskPipeline,
    register_risk_check,
)

__all__ = [
    "RiskCheck",
    "RiskContext",
    "RiskPipeline",
    "RISK_CHECK_REGISTRY",
    "register_risk_check",
]
