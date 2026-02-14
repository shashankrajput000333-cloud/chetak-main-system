"""Built-in strategy implementations.

All strategies extend ``BaseStrategy`` and implement the lifecycle hooks:
  * ``on_start(config)``
  * ``on_tick(tick) -> Signal | None``
  * ``on_stop()``
"""

from .base import BaseStrategy
from .chartink_920 import ChartInk920Strategy
from .ema_crossover import EMACrossoverStrategy
from .mean_reversion import MeanReversionStrategy
from .ml_signal import MLSignalStrategy
from .momentum_intraday import MomentumIntradayStrategy

# Registry: strategy_type -> class
STRATEGY_REGISTRY: dict[str, type[BaseStrategy]] = {
    "ema_crossover": EMACrossoverStrategy,
    "momentum_intraday": MomentumIntradayStrategy,
    "chartink_920": ChartInk920Strategy,
    "mean_reversion": MeanReversionStrategy,
    "ml_signal": MLSignalStrategy,
}

__all__ = [
    "BaseStrategy",
    "EMACrossoverStrategy",
    "MomentumIntradayStrategy",
    "ChartInk920Strategy",
    "MeanReversionStrategy",
    "MLSignalStrategy",
    "STRATEGY_REGISTRY",
]
