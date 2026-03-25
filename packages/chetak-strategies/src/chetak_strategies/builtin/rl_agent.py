"""RL Agent Strategy -- PPO-based trading agent for live inference.

Loads a trained PPO model via the model_server DI injection and translates
model actions to trading signals. The strategy constructs the same 8-feature
observation vector used during training from shared indicators.

Action mapping:
  0      : HOLD (no signal)
  1-10   : BUY with SL metadata (multiplier 0.5-5.0x ATR)
  11-20  : SELL with SL metadata (multiplier 0.5-5.0x ATR)
  21     : CLOSE/EXIT position

QCLAW: Q-Logic layer (zero infra imports). Does NOT import torch or
stable-baselines3. The model wrapper handles all framework dependencies
via the model_server Protocol.
"""
from __future__ import annotations

import logging
from typing import Any, Protocol

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Protocol for model server (DI injection from engine)
# ---------------------------------------------------------------------------


class RLModelServer(Protocol):
    """Protocol for RL model inference.

    The engine's model_server provides a ``predict_rl()`` method that
    accepts a feature vector and returns (action, value_estimate).
    Falls back to ``predict()`` if ``predict_rl`` is unavailable.
    """

    def predict(self, features: Any) -> tuple[float, float]:
        """Standard model prediction -- (prediction, confidence)."""
        ...


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_SL_MULTIPLIERS: tuple[float, ...] = tuple(0.5 + 0.5 * i for i in range(10))
_COOLDOWN_MS: int = 60_000  # 1-minute cooldown between actions
_N_FEATURES: int = 8


# ---------------------------------------------------------------------------
# Strategy
# ---------------------------------------------------------------------------


@register_strategy("rl_agent")
class RLAgentStrategy(BaseStrategy):
    """PPO reinforcement learning agent for intraday equity trading.

    Constructs an 8-feature observation vector from shared indicators
    (identical to the training environment) and calls the model_server
    for action selection.

    DI Dependencies
    ----------------
    model_server : RLModelServer
        Injected by the engine from ``_dep_registry["model_server"]``.
        Must support ``predict(features)`` returning (action, confidence).
    """

    name = "rl_agent"
    version = "1.0.0"
    required_deps: tuple[str, ...] = ("model_server",)

    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 0.8,
        MarketRegime.HIGH_VOL_RANGE: 0.8,
        MarketRegime.TRENDING_UP: 0.8,
        MarketRegime.TRENDING_DOWN: 0.8,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self, model_server: Any = None) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._model_server: Any = model_server
        self._confidence_threshold: float = 0.5
        self._last_signal_at: dict[str, int] = {}
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._confidence_threshold = config.params.get(
            "confidence_threshold", 0.5
        )

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        """Construct observation and query PPO model for action."""
        if self._disabled:
            return None
        if self._model_server is None:
            return None

        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        # Build 8-feature observation vector (same as training env)
        obs = self._build_observation(tick, indicators)
        if obs is None:
            return None

        # Cooldown check
        now = tick.timestamp
        last = self._last_signal_at.get(tick.symbol, 0)
        if now - last < _COOLDOWN_MS:
            return None

        # Get action from model server
        try:
            action_raw, confidence = self._model_server.predict(obs)
            action = int(action_raw)
        except Exception:
            logger.debug("RL model prediction failed for %s", tick.symbol)
            return None

        # Confidence gate
        if confidence < self._confidence_threshold:
            return None

        # Map action to signal
        return self._action_to_signal(
            action=action,
            tick=tick,
            confidence=confidence,
            indicators=indicators,
        )

    def _build_observation(
        self,
        tick: NormalizedTick,
        indicators: dict[str, Any],
    ) -> list[float] | None:
        """Build the 8-feature observation vector from shared indicators.

        Features (same as training environment):
          0: RSI_14 / 100  (normalized to [0, 1])
          1: ATR_14 / price  (volatility ratio)
          2: SMA_20 slope  (ATR-normalized)
          3: EMA_9 slope  (ATR-normalized)
          4: (EMA_9 - SMA_20) / ATR
          5: (close - SMA_50) / ATR
          6: volume_ratio / 2.0  (normalized to ~[0, 1])
          7: (close - VWAP) / ATR
        """
        rsi = indicators.get("rsi_14")
        atr = indicators.get("atr_14")
        sma_20 = indicators.get("sma_20")
        sma_50 = indicators.get("sma_50")
        ema_9 = indicators.get("ema_9")
        vwap = indicators.get("vwap")
        volume_ratio = indicators.get("volume_ratio")
        sma_slope = indicators.get("sma_20_slope_5")
        ema_slope = indicators.get("ema_9_slope_5")

        # Need all core indicators to compute observation
        if any(v is None for v in (rsi, atr, sma_20, ema_9)):
            return None
        if atr <= 0:
            return None

        price = tick.price

        # Feature 0: RSI normalized
        f0 = rsi / 100.0

        # Feature 1: ATR / price (volatility ratio)
        f1 = atr / price if price > 0 else 0.0

        # Feature 2: SMA_20 slope (already ATR-normalized from indicator engine)
        f2 = sma_slope if sma_slope is not None else 0.0

        # Feature 3: EMA_9 slope (already ATR-normalized)
        f3 = ema_slope if ema_slope is not None else 0.0

        # Feature 4: (EMA_9 - SMA_20) / ATR
        f4 = (ema_9 - sma_20) / atr

        # Feature 5: (close - SMA_50) / ATR
        f5 = (price - sma_50) / atr if sma_50 is not None else 0.0

        # Feature 6: volume_ratio / 2.0
        f6 = (volume_ratio / 2.0) if volume_ratio is not None else 0.5

        # Feature 7: (close - VWAP) / ATR
        f7 = (price - vwap) / atr if vwap is not None else 0.0

        return [f0, f1, f2, f3, f4, f5, f6, f7]

    def _action_to_signal(
        self,
        action: int,
        tick: NormalizedTick,
        confidence: float,
        indicators: dict[str, Any],
    ) -> Signal | None:
        """Convert RL action integer to a trading Signal."""
        sid = self.config.strategy_id if self.config else ""
        atr = indicators.get("atr_14", 0.0)

        if action == 0:
            # HOLD -- no signal
            return None

        if action == 21:
            # CLOSE / EXIT
            self._last_signal_at[tick.symbol] = tick.timestamp
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,  # Exit signal
                price=tick.price,
                confidence=confidence,
                metadata={
                    "rl_action": "CLOSE",
                    "rl_action_id": action,
                    "atr": atr,
                },
            )

        if 1 <= action <= 10:
            # BUY with stop-loss
            sl_idx = action - 1
            sl_multiplier = _SL_MULTIPLIERS[sl_idx]
            sl_price = tick.price - sl_multiplier * atr

            self._last_signal_at[tick.symbol] = tick.timestamp
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "rl_action": "BUY",
                    "rl_action_id": action,
                    "sl_multiplier": sl_multiplier,
                    "sl_price": sl_price,
                    "atr": atr,
                },
            )

        if 11 <= action <= 20:
            # SELL with stop-loss
            sl_idx = action - 11
            sl_multiplier = _SL_MULTIPLIERS[sl_idx]
            sl_price = tick.price + sl_multiplier * atr

            self._last_signal_at[tick.symbol] = tick.timestamp
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "rl_action": "SELL",
                    "rl_action_id": action,
                    "sl_multiplier": sl_multiplier,
                    "sl_price": sl_price,
                    "atr": atr,
                },
            )

        # Unknown action
        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Adjust RL agent for market regime.

        CRISIS: Disable entirely (RL may not generalize to black swan events).
        Other regimes: RL should have learned regime adaptation during training,
        so only adjust confidence threshold slightly.
        """
        self._disabled = regime == MarketRegime.CRISIS
        if self._disabled:
            return

        cfg = self.config.params if self.config else {}
        default_thresh = cfg.get("confidence_threshold", 0.5)

        if regime == MarketRegime.HIGH_VOL_RANGE:
            # Slightly stricter in high volatility
            self._confidence_threshold = min(0.9, default_thresh + 0.1)
        else:
            self._confidence_threshold = default_thresh

    def on_stop(self) -> None:
        self._model_server = None
        self._last_signal_at.clear()
