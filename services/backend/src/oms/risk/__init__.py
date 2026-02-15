"""Composable risk check pipeline -- Open/Closed extension point.

Register new risk checks using the ``@register_risk_check`` decorator.
Checks are run in **cost order** (cheapest first) so fast checks reject
early and expensive checks only run when necessary.

Example::

    from .registry import RiskCheck, register_risk_check

    @register_risk_check
    class MaxOrderValueCheck(RiskCheck):
        name = "max_order_value"
        cost = 10
        ...
"""

from .registry import (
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
