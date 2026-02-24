"""Base strategy interface for all strategies running in Pod 6.

Re-exports ``BaseStrategy`` and ``Signal`` from the shared ``chetak-strategies``
package.  All strategy implementations import from here.
"""

# Also re-export commonly needed types so strategies can import from base
from chetak_models import NormalizedTick, OrderFill, OrderRequest, StrategyConfig
from chetak_models.enums import OrderSide, OrderType, SignalType
from chetak_strategies.base import BaseStrategy, Signal

__all__ = [
    "BaseStrategy",
    "Signal",
    "NormalizedTick",
    "OrderFill",
    "OrderRequest",
    "StrategyConfig",
    "OrderSide",
    "OrderType",
    "SignalType",
]
