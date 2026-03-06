"""Built-in strategy implementations."""

from chetak_strategies.builtin.bollinger_breakout import BollingerBreakoutStrategy
from chetak_strategies.builtin.ema_crossover import EMACrossoverStrategy
from chetak_strategies.builtin.macd_momentum import MACDMomentumStrategy
from chetak_strategies.builtin.mean_reversion import MeanReversionStrategy
from chetak_strategies.builtin.ml_signal import MLSignalStrategy
from chetak_strategies.builtin.momentum_intraday import MomentumIntradayStrategy
from chetak_strategies.builtin.opening_range_breakout import (
    OpeningRangeBreakoutStrategy,
)
from chetak_strategies.builtin.rsi_adx_trend import RSIADXTrendStrategy
from chetak_strategies.builtin.stochastic_scalper import StochasticScalperStrategy
from chetak_strategies.builtin.supertrend_follow import SupertrendFollowStrategy
from chetak_strategies.builtin.volume_breakout import VolumeBreakoutStrategy
from chetak_strategies.builtin.vwap_momentum import VWAPMomentumStrategy
from chetak_strategies.builtin.vwap_reversion import VWAPReversionStrategy

__all__ = [
    "BollingerBreakoutStrategy",
    "EMACrossoverStrategy",
    "MACDMomentumStrategy",
    "MeanReversionStrategy",
    "MLSignalStrategy",
    "MomentumIntradayStrategy",
    "OpeningRangeBreakoutStrategy",
    "RSIADXTrendStrategy",
    "StochasticScalperStrategy",
    "SupertrendFollowStrategy",
    "VolumeBreakoutStrategy",
    "VWAPMomentumStrategy",
    "VWAPReversionStrategy",
]
