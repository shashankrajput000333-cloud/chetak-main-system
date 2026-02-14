"""Core data models for the Strategy Engine (Pod 6).

Re-exports canonical types from shared packages (chetak-models, chetak-strategies,
chetak-risk-common) so that all sub-modules import from here.
"""

# ---------------------------------------------------------------------------
# Enums -- from chetak-models
# ---------------------------------------------------------------------------
from chetak_models.enums import OrderSide, OrderType, SignalType
from chetak_models.strategy import StrategyState

# ---------------------------------------------------------------------------
# Market data -- from chetak-models
# ---------------------------------------------------------------------------
from chetak_models.tick import NormalizedTick

# ---------------------------------------------------------------------------
# Strategy configuration -- from chetak-models
# ---------------------------------------------------------------------------
from chetak_models.strategy import StrategyConfig

# ---------------------------------------------------------------------------
# Signals -- from chetak-strategies (no-IO package)
# ---------------------------------------------------------------------------
from chetak_strategies.base import Signal

# ---------------------------------------------------------------------------
# Orders -- from chetak-models
# ---------------------------------------------------------------------------
from chetak_models.order import OrderFill, OrderRequest

# ---------------------------------------------------------------------------
# Positions -- from chetak-models
# ---------------------------------------------------------------------------
from chetak_models.position import Entry, Position

# ---------------------------------------------------------------------------
# Risk -- from chetak-risk-common
# ---------------------------------------------------------------------------
from chetak_risk_common.result import RiskCheckResult

__all__ = [
    "SignalType",
    "OrderSide",
    "OrderType",
    "StrategyState",
    "NormalizedTick",
    "StrategyConfig",
    "Signal",
    "OrderRequest",
    "OrderFill",
    "Entry",
    "Position",
    "RiskCheckResult",
]
