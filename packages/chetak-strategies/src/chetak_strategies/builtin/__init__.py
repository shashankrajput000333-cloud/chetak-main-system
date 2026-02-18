"""Built-in strategy implementations."""

from chetak_strategies.builtin.ema_crossover import EMACrossoverStrategy
from chetak_strategies.builtin.macd_momentum import MACDMomentumStrategy
from chetak_strategies.builtin.mean_reversion import MeanReversionStrategy
from chetak_strategies.builtin.ml_signal import MLSignalStrategy
from chetak_strategies.builtin.momentum_intraday import MomentumIntradayStrategy
from chetak_strategies.builtin.stochastic_scalper import StochasticScalperStrategy
from chetak_strategies.builtin.supertrend_follow import SupertrendFollowStrategy
from chetak_strategies.builtin.vwap_reversion import VWAPReversionStrategy

__all__ = [
    "EMACrossoverStrategy",
    "MACDMomentumStrategy",
    "MeanReversionStrategy",
    "MLSignalStrategy",
    "MomentumIntradayStrategy",
    "StochasticScalperStrategy",
    "SupertrendFollowStrategy",
    "VWAPReversionStrategy",
]
