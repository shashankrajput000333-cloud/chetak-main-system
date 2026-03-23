"""Custom Gymnasium environment for NSE intraday equity trading.

Models a single trading session (375 bars = 09:15 to 15:30 IST, 1-min bars).
Agent observes 8 scale-invariant features and chooses from 22 discrete actions:
  0      : HOLD
  1-10   : BUY with stop-loss multiplier 0.5-5.0x ATR (step 0.5)
  11-20  : SELL with stop-loss multiplier 0.5-5.0x ATR (step 0.5)
  21     : CLOSE position

Reward includes realized PnL after friction, hold bonus for profitable positions,
flat penalty for inactivity, and time cost for long holds.

Indian market parameters:
  - Spread: 0.02% (typical NSE large-cap)
  - Commission: 0.03% (Fyers-style, including STT/GST)
  - Slippage: 0.01% (conservative)
  - Force close at step 360 (15:15 IST, MIS squareoff)

QCLAW: Q-Logic layer (numpy + gymnasium only, zero infra imports).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_SESSION_BARS: int = 375  # 09:15 -> 15:30 IST at 1-min resolution
_FORCE_CLOSE_STEP: int = 360  # 15:15 IST -- MIS squareoff
_N_FEATURES: int = 8
_N_ACTIONS: int = 22  # 0=HOLD, 1-10=BUY, 11-20=SELL, 21=CLOSE
_OBS_CLIP: float = 3.0
_SL_MULTIPLIERS: tuple[float, ...] = tuple(0.5 + 0.5 * i for i in range(10))


# ---------------------------------------------------------------------------
# Internal state
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class _PositionState:
    """Mutable state for the agent's current position."""

    qty: int = 0  # +ve = long, -ve = short, 0 = flat
    entry_price: float = 0.0
    unrealized_pnl: float = 0.0
    steps_held: int = 0
    stop_loss: float = 0.0  # absolute price level


# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------


class TradingEnvironment:
    """Custom Gymnasium environment for NSE intraday equity trading.

    Gymnasium is lazily imported -- use direct instantiation or gymnasium.make()
    registration pattern.

    Parameters
    ----------
    ohlcv_data:
        (n_bars, 5) array -- open, high, low, close, volume per bar.
    features:
        (n_bars, 8) array -- pre-computed scale-invariant features.
    initial_capital:
        Starting capital in INR. Default 10,000 (small account).
    spread_pct:
        Bid-ask spread cost as fraction. Default 0.02%.
    commission_pct:
        Total commission (brokerage + STT + GST) as fraction. Default 0.03%.
    slippage_pct:
        Market impact slippage as fraction. Default 0.01%.
    hold_bonus:
        Per-step reward bonus when holding a profitable position.
    flat_penalty:
        Per-step reward penalty when flat (encourages trading).
    time_cost:
        Per-step penalty proportional to steps held (encourages shorter holds).
    """

    # Gymnasium metadata -- populated lazily
    metadata: dict[str, Any] = {"render_modes": []}

    def __init__(
        self,
        ohlcv_data: np.ndarray,
        features: np.ndarray,
        initial_capital: float = 10_000.0,
        spread_pct: float = 0.0002,
        commission_pct: float = 0.0003,
        slippage_pct: float = 0.0001,
        hold_bonus: float = 0.001,
        flat_penalty: float = 0.0005,
        time_cost: float = 0.0001,
    ) -> None:
        # Validate inputs
        if ohlcv_data.ndim != 2 or ohlcv_data.shape[1] != 5:
            raise ValueError(
                f"ohlcv_data must be (n_bars, 5), got {ohlcv_data.shape}"
            )
        if features.ndim != 2 or features.shape[1] != _N_FEATURES:
            raise ValueError(
                f"features must be (n_bars, {_N_FEATURES}), got {features.shape}"
            )
        if ohlcv_data.shape[0] != features.shape[0]:
            raise ValueError(
                f"ohlcv_data rows ({ohlcv_data.shape[0]}) != "
                f"features rows ({features.shape[0]})"
            )

        self._ohlcv = ohlcv_data.astype(np.float64)
        self._features = features.astype(np.float64)
        self._n_bars = ohlcv_data.shape[0]
        self._initial_capital = initial_capital

        # Friction parameters
        self._spread_pct = spread_pct
        self._commission_pct = commission_pct
        self._slippage_pct = slippage_pct

        # Reward shaping
        self._hold_bonus = hold_bonus
        self._flat_penalty = flat_penalty
        self._time_cost = time_cost

        # Gymnasium spaces -- lazily created to avoid import at module level
        self._observation_space: Any = None
        self._action_space: Any = None

        # Runtime state (set on reset)
        self._step: int = 0
        self._pos = _PositionState()
        self._capital: float = initial_capital
        self._total_pnl: float = 0.0
        self._done: bool = False

    # ------------------------------------------------------------------
    # Gymnasium space properties (lazy)
    # ------------------------------------------------------------------

    @property
    def observation_space(self) -> Any:
        """gymnasium.spaces.Box for the 8-feature observation."""
        if self._observation_space is None:
            try:
                import gymnasium as gym
            except ImportError:
                raise ImportError(
                    "gymnasium is required for TradingEnvironment. "
                    "Install with: pip install gymnasium"
                )
            self._observation_space = gym.spaces.Box(
                low=-_OBS_CLIP,
                high=_OBS_CLIP,
                shape=(_N_FEATURES,),
                dtype=np.float64,
            )
        return self._observation_space

    @property
    def action_space(self) -> Any:
        """gymnasium.spaces.Discrete(22)."""
        if self._action_space is None:
            try:
                import gymnasium as gym
            except ImportError:
                raise ImportError(
                    "gymnasium is required for TradingEnvironment. "
                    "Install with: pip install gymnasium"
                )
            self._action_space = gym.spaces.Discrete(_N_ACTIONS)
        return self._action_space

    # ------------------------------------------------------------------
    # Gymnasium API
    # ------------------------------------------------------------------

    def reset(
        self,
        *,
        seed: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> tuple[np.ndarray, dict[str, Any]]:
        """Reset the environment to step 0.

        Returns
        -------
        observation:
            Feature vector at step 0, shape (8,), clipped to [-3, 3].
        info:
            Empty dict (Gymnasium convention).
        """
        if seed is not None:
            np.random.seed(seed)

        self._step = 0
        self._pos = _PositionState()
        self._capital = self._initial_capital
        self._total_pnl = 0.0
        self._done = False

        return self._get_obs(), {}

    def step(
        self,
        action: int,
    ) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        """Execute one step in the environment.

        Parameters
        ----------
        action:
            Integer in [0, 21]. See module docstring for action semantics.

        Returns
        -------
        observation:
            Next feature vector, shape (8,).
        reward:
            Scalar reward (see _compute_reward).
        terminated:
            True when episode ends naturally (data exhausted or force close).
        truncated:
            Always False (no external truncation).
        info:
            Dict with diagnostic fields (position, capital, pnl, step).
        """
        if self._done:
            return self._get_obs(), 0.0, True, False, self._info()

        # Force close at step 360 (15:15 IST MIS squareoff)
        if self._step >= _FORCE_CLOSE_STEP and self._pos.qty != 0:
            action = 21  # Force CLOSE

        reward = self._execute_action(action)

        # Advance step
        self._step += 1

        # Check termination
        terminated = self._step >= self._n_bars or self._step >= _SESSION_BARS
        if terminated:
            # Close any remaining position at final bar
            if self._pos.qty != 0:
                reward += self._close_position()
            self._done = True

        obs = self._get_obs()
        return obs, reward, terminated, False, self._info()

    # ------------------------------------------------------------------
    # Internal: action execution
    # ------------------------------------------------------------------

    def _execute_action(self, action: int) -> float:
        """Execute an action and return the immediate reward component."""
        if action == 0:
            # HOLD -- update unrealized PnL, return shaped reward
            return self._compute_hold_reward()

        if action == 21:
            # CLOSE position
            if self._pos.qty == 0:
                return self._compute_hold_reward()  # Already flat
            return self._close_position()

        # BUY (1-10) or SELL (11-20)
        if 1 <= action <= 10:
            sl_idx = action - 1
            return self._open_or_flip(qty_sign=1, sl_idx=sl_idx)
        elif 11 <= action <= 20:
            sl_idx = action - 11
            return self._open_or_flip(qty_sign=-1, sl_idx=sl_idx)

        # Unknown action -- treat as HOLD
        return self._compute_hold_reward()

    def _open_or_flip(self, qty_sign: int, sl_idx: int) -> float:
        """Open a new position or flip an existing one.

        Parameters
        ----------
        qty_sign:
            +1 for long, -1 for short.
        sl_idx:
            Index into _SL_MULTIPLIERS for stop-loss distance.
        """
        reward = 0.0

        # If already holding in the same direction, treat as HOLD
        if (qty_sign == 1 and self._pos.qty > 0) or (
            qty_sign == -1 and self._pos.qty < 0
        ):
            return self._compute_hold_reward()

        # If holding opposite direction, close first
        if self._pos.qty != 0:
            reward += self._close_position()

        # Open new position
        close_price = self._current_close()
        atr = self._current_atr()
        friction = self._total_friction_pct()
        entry_cost = close_price * friction

        self._pos.qty = qty_sign
        self._pos.entry_price = close_price + (qty_sign * close_price * self._slippage_pct)
        self._pos.unrealized_pnl = -entry_cost  # Immediate friction cost
        self._pos.steps_held = 0

        # Set stop-loss
        sl_distance = _SL_MULTIPLIERS[sl_idx] * atr
        if qty_sign == 1:
            self._pos.stop_loss = self._pos.entry_price - sl_distance
        else:
            self._pos.stop_loss = self._pos.entry_price + sl_distance

        reward -= entry_cost  # Cost of entry
        return reward

    def _close_position(self) -> float:
        """Close the current position and return realized PnL after friction."""
        if self._pos.qty == 0:
            return 0.0

        close_price = self._current_close()
        friction = self._total_friction_pct()

        if self._pos.qty > 0:
            # Long: profit = close - entry
            raw_pnl = close_price - self._pos.entry_price
        else:
            # Short: profit = entry - close
            raw_pnl = self._pos.entry_price - close_price

        exit_cost = close_price * friction
        realized_pnl = raw_pnl - exit_cost

        self._total_pnl += realized_pnl
        self._capital += realized_pnl

        # Reset position
        self._pos = _PositionState()

        return realized_pnl

    def _check_stop_loss(self) -> float:
        """Check if stop-loss was hit during the current bar.

        Returns realized PnL if stopped out, 0.0 otherwise.
        """
        if self._pos.qty == 0:
            return 0.0

        bar = self._ohlcv[min(self._step, self._n_bars - 1)]
        low = bar[2]
        high = bar[1]

        if self._pos.qty > 0 and low <= self._pos.stop_loss:
            # Long stopped out -- fill at stop level
            friction = self._total_friction_pct()
            raw_pnl = self._pos.stop_loss - self._pos.entry_price
            exit_cost = self._pos.stop_loss * friction
            realized_pnl = raw_pnl - exit_cost
            self._total_pnl += realized_pnl
            self._capital += realized_pnl
            self._pos = _PositionState()
            return realized_pnl

        if self._pos.qty < 0 and high >= self._pos.stop_loss:
            # Short stopped out -- fill at stop level
            friction = self._total_friction_pct()
            raw_pnl = self._pos.entry_price - self._pos.stop_loss
            exit_cost = self._pos.stop_loss * friction
            realized_pnl = raw_pnl - exit_cost
            self._total_pnl += realized_pnl
            self._capital += realized_pnl
            self._pos = _PositionState()
            return realized_pnl

        return 0.0

    # ------------------------------------------------------------------
    # Reward computation
    # ------------------------------------------------------------------

    def _compute_hold_reward(self) -> float:
        """Compute reward for holding or being flat."""
        # Check stop-loss first
        sl_pnl = self._check_stop_loss()
        if sl_pnl != 0.0:
            return sl_pnl

        if self._pos.qty != 0:
            # Update unrealized PnL
            close_price = self._current_close()
            if self._pos.qty > 0:
                self._pos.unrealized_pnl = close_price - self._pos.entry_price
            else:
                self._pos.unrealized_pnl = self._pos.entry_price - close_price

            self._pos.steps_held += 1

            reward = 0.0
            # Hold bonus when profitable
            if self._pos.unrealized_pnl > 0:
                reward += self._hold_bonus
            # Time cost
            reward -= self._time_cost * self._pos.steps_held
            return reward
        else:
            # Flat penalty
            return -self._flat_penalty

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _get_obs(self) -> np.ndarray:
        """Return the observation at the current step, clipped to [-3, 3]."""
        idx = min(self._step, self._n_bars - 1)
        obs = self._features[idx].copy()
        np.clip(obs, -_OBS_CLIP, _OBS_CLIP, out=obs)
        return obs

    def _current_close(self) -> float:
        """Return the close price of the current bar."""
        idx = min(self._step, self._n_bars - 1)
        return float(self._ohlcv[idx, 3])

    def _current_atr(self) -> float:
        """Estimate ATR from the current bar's high-low range.

        Uses a simple proxy: (high - low) as single-bar ATR estimate.
        For multi-bar ATR, the features array already contains ATR/price ratio.
        """
        idx = min(self._step, self._n_bars - 1)
        high = float(self._ohlcv[idx, 1])
        low = float(self._ohlcv[idx, 2])
        atr = high - low
        # Floor to prevent zero-width stops
        return max(atr, self._current_close() * 0.001)

    def _total_friction_pct(self) -> float:
        """Total round-trip friction as fraction of trade value."""
        return self._spread_pct + self._commission_pct + self._slippage_pct

    def _info(self) -> dict[str, Any]:
        """Return diagnostic info dict."""
        return {
            "step": self._step,
            "position": self._pos.qty,
            "entry_price": self._pos.entry_price,
            "unrealized_pnl": self._pos.unrealized_pnl,
            "total_pnl": self._total_pnl,
            "capital": self._capital,
            "stop_loss": self._pos.stop_loss,
        }
