"""BaseIndicator ABC and indicator registry.

Indicators compute derived values from candle data.  Each indicator registers
itself via the ``@register_indicator`` decorator so the IndicatorEngine can
discover and compose indicators dynamically.

CRITICAL: This module must NOT import any infrastructure (Redis, gRPC, etc.).
Indicators are pure computation -- stateless functions over candle arrays.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

__all__ = [
    "BaseIndicator",
    "Candle",
    "INDICATOR_REGISTRY",
    "register_indicator",
    "get_indicator",
    "list_indicators",
]


# ---------------------------------------------------------------------------
# Candle DTO (duplicated here for zero-dependency indicator definitions)
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class Candle:
    """Single OHLCV candle passed to indicators."""

    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: int


# ---------------------------------------------------------------------------
# Abstract Base Class
# ---------------------------------------------------------------------------


class BaseIndicator(ABC):
    """Abstract base for all technical indicators.

    Subclasses must implement ``compute()`` which receives a list of candles
    and returns a dict of named indicator values.

    Attributes:
        name: Unique indicator identifier (set by ``@register_indicator``).
        min_candles: Minimum candle history required to compute (default 1).
    """

    name: str = "base_indicator"
    min_candles: int = 1

    @abstractmethod
    def compute(self, candles: list[Candle], **kwargs: Any) -> dict[str, float]:
        """Compute indicator values from candle history.

        Args:
            candles: List of OHLCV candles (oldest first).
            **kwargs: Additional parameters (e.g. current price for real-time).

        Returns:
            Dict mapping indicator names to float values.
            Example: {"rsi_14": 65.2, "rsi_oversold": 0.0}
        """
        ...

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name={self.name!r}>"


# ---------------------------------------------------------------------------
# Registry (backed by chetak_config_common.Registry[T])
# ---------------------------------------------------------------------------

from chetak_config_common.registry import Registry as _Registry

_registry: _Registry[BaseIndicator] = _Registry("indicator", base_class=BaseIndicator)

# Backward-compat aliases
INDICATOR_REGISTRY = _registry.entries
register_indicator = _registry.register
get_indicator = _registry.get
list_indicators = _registry.list_all
