from abc import abstractmethod
from typing import Any, List, Union

from chetak_models import NormalizedTick, OrderRequest, StrategyConfig
from chetak_models.enums import OrderSide, OrderType, SignalType

from chetak_strategies.base import BaseStrategy, Signal


class OptionsStrategy(BaseStrategy):
    """Base class for Options trading strategies.
    
    Implements the UnderlyingMapper pattern: 
    1. Analyzes the underlying Index (e.g., NIFTY50) in `on_tick()`.
    2. Generates a basic Signal on the index.
    3. `select_options_legs()` intercepts the raw index signal and translates it 
       into a multi-leg or single-leg derivative order (e.g., NIFTY24APR22000CE)
       for execution, achieving Delta-Neutral or directional exposure.
    """

    def __init__(self) -> None:
        super().__init__()
        # Future enhancement: `_option_selector` will be injected by the Engine 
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
    def select_options_legs(self, signal: Signal) -> Union[OrderRequest, List[OrderRequest], None]:
        """Convert an underlying Index signal into specific Option Contract orders.
        
        Example:
            - Signal: BUY NIFTY50 @ 22000
            - Returning Legs: BUY NIFTY24APR22000CE (Delta +0.5)
        
        If returning a List of OrderRequest, it acts as a multi-leg combo 
        (e.g., Straddle, Strangle, Iron Condor).
        """
        ...

    def on_signal(self, signal: Signal) -> Union[OrderRequest, List[OrderRequest], None]:
        """Intercepts the index signal and vectors it to the option chain.
        
        Overrides the BaseStrategy default dispatch to enforce the `UnderlyingMapper` pattern.
        """
        return self.select_options_legs(signal)

    def on_exit_signal(self, signal: Signal) -> Union[OrderRequest, List[OrderRequest], None]:
        """Intercept the exit signal to close options legs instead of the index.
        
        Defaults to deferring to `select_options_legs` for the exit orders, 
        but strategies mapping multiple legs should override this explicitly.
        """
        # A simple reversal mapped through the options selector.
        return self.select_options_legs(signal)

    @abstractmethod
    def on_stop(self) -> None:
        """Called when strategy is stopped."""
        ...
