"""Built-in strategy implementations.

All strategies extend ``BaseStrategy`` and implement the lifecycle hooks:
  * ``on_start(config)``
  * ``on_tick(tick) -> Signal | None``
  * ``on_stop()``

Strategy registration uses the ``@register_strategy`` decorator from
``chetak_strategies.registry``.  Importing a strategy module auto-registers it.
The ``STRATEGY_REGISTRY`` is the single source of truth for available strategies.
"""

from chetak_strategies.registry import STRATEGY_REGISTRY, get_strategy, register_strategy

from .base import BaseStrategy

# Import built-in strategies to trigger auto-registration via decorators.
# Strategies in chetak-strategies/builtin/ register on import from the package.
# ChartInk 920 is engine-local and uses engine-local imports, so we register
# it manually here.
from .chartink_920 import ChartInk920Strategy
from .ema_crossover import EMACrossoverStrategy
from .mean_reversion import MeanReversionStrategy
from .ml_signal import MLSignalStrategy
from .momentum_intraday import MomentumIntradayStrategy

# Also import the chetak-strategies builtins to ensure they are registered
import chetak_strategies.builtin  # noqa: F401 (side-effect import)

# Register engine-local strategies that don't use the decorator
# (because they import from engine-local modules, not chetak-strategies)
if "chartink_920" not in STRATEGY_REGISTRY:
    STRATEGY_REGISTRY["chartink_920"] = ChartInk920Strategy

__all__ = [
    "BaseStrategy",
    "EMACrossoverStrategy",
    "MomentumIntradayStrategy",
    "ChartInk920Strategy",
    "MeanReversionStrategy",
    "MLSignalStrategy",
    "STRATEGY_REGISTRY",
    "get_strategy",
    "register_strategy",
]
