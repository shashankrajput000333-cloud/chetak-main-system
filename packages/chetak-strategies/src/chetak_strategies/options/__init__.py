"""Options strategy base class and concrete implementations.

Moved from ``options.py`` to ``options/__init__.py`` to support
sub-module strategy files while keeping the public import path
(``from chetak_strategies.options import OptionsStrategy``) unchanged.
"""

from __future__ import annotations

from abc import abstractmethod
from typing import Any

from chetak_models import NormalizedTick, OrderRequest, StrategyConfig

from chetak_strategies.base import BaseStrategy, Signal


class OptionsStrategy(BaseStrategy):
    """Base class for Options trading strategies.

    Implements the UnderlyingMapper pattern:
    1. Analyzes the underlying Index (e.g., NIFTY50) in ``on_tick()``.
    2. Generates a basic Signal on the index.
    3. ``select_options_legs()`` intercepts the raw index signal and translates it
       into a multi-leg or single-leg derivative order (e.g., NIFTY24APR22000CE)
       for execution, achieving Delta-Neutral or directional exposure.
    """

    def __init__(self) -> None:
        super().__init__()
        # Future enhancement: ``_option_selector`` will be injected by the Engine
        # to map 'NSE:NIFTY50' -> nearest ATM strikes dynamically.
        self._option_selector: Any = None

    @abstractmethod
    def on_start(self, config: StrategyConfig) -> None:
        """Called once when strategy is deployed."""
        ...

    @abstractmethod
    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        """Evaluate the underlying index and return a directional signal."""
        ...

    @abstractmethod
    def select_options_legs(
        self, signal: Signal,
    ) -> OrderRequest | list[OrderRequest] | None:
        """Convert an underlying Index signal into specific Option Contract orders.

        Example:
            - Signal: BUY NIFTY50 @ 22000
            - Returning Legs: BUY NIFTY24APR22000CE (Delta +0.5)

        If returning a List of OrderRequest, it acts as a multi-leg combo
        (e.g., Straddle, Strangle, Iron Condor).
        """
        ...

    def on_signal(
        self, signal: Signal,
    ) -> OrderRequest | list[OrderRequest] | None:
        """Intercept the index signal and vector it to the option chain.

        Overrides the BaseStrategy default dispatch to enforce the
        ``UnderlyingMapper`` pattern.
        """
        return self.select_options_legs(signal)

    def on_exit_signal(
        self, signal: Signal,
    ) -> OrderRequest | list[OrderRequest] | None:
        """Intercept the exit signal to close options legs instead of the index.

        Defaults to deferring to ``select_options_legs`` for the exit orders,
        but strategies mapping multiple legs should override this explicitly.
        """
        return self.select_options_legs(signal)

    @abstractmethod
    def on_stop(self) -> None:
        """Called when strategy is stopped."""
        ...


# ---------------------------------------------------------------------------
# Concrete strategy imports -- triggers @register_strategy decorators
# ---------------------------------------------------------------------------
from chetak_strategies.options.bull_call_spread import BullCallSpreadStrategy  # noqa: E402, F401
from chetak_strategies.options.covered_call import CoveredCallStrategy  # noqa: E402, F401
from chetak_strategies.options.iron_condor import IronCondorStrategy  # noqa: E402, F401
from chetak_strategies.options.straddle import StraddleStrategy  # noqa: E402, F401

__all__ = [
    "OptionsStrategy",
    "BullCallSpreadStrategy",
    "CoveredCallStrategy",
    "IronCondorStrategy",
    "StraddleStrategy",
]
