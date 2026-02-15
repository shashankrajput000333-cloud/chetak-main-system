"""BaseIndicator ABC and indicator registry.

Indicators compute derived values from candle data.  Each indicator registers
itself via the ``@register_indicator`` decorator so the IndicatorEngine can
discover and compose indicators dynamically.

CRITICAL: This module must NOT import any infrastructure (Redis, gRPC, etc.).
Indicators are pure computation -- stateless functions over candle arrays.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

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
# Registry
# ---------------------------------------------------------------------------

INDICATOR_REGISTRY: dict[str, type[BaseIndicator]] = {}


def register_indicator(name: str):
    """Decorator to register a technical indicator.

    Usage::

        @register_indicator("rsi")
        class RSIIndicator(BaseIndicator):
            min_candles = 15
            def compute(self, candles, **kwargs):
                ...
    """

    def decorator(cls: type[BaseIndicator]) -> type[BaseIndicator]:
        if not issubclass(cls, BaseIndicator):
            raise TypeError(
                f"{cls.__name__} must extend BaseIndicator to be registered"
            )
        if name in INDICATOR_REGISTRY:
            logger.warning(
                "Overwriting indicator '%s' (%s -> %s)",
                name,
                INDICATOR_REGISTRY[name].__name__,
                cls.__name__,
            )
        INDICATOR_REGISTRY[name] = cls
        cls.name = name
        logger.debug("Registered indicator: %s -> %s", name, cls.__name__)
        return cls

    return decorator


def get_indicator(name: str) -> type[BaseIndicator]:
    """Retrieve a registered indicator class by name.

    Raises:
        KeyError: If the indicator is not registered.
    """
    if name not in INDICATOR_REGISTRY:
        available = ", ".join(sorted(INDICATOR_REGISTRY.keys())) or "(none)"
        raise KeyError(
            f"Indicator '{name}' not registered. Available: {available}"
        )
    return INDICATOR_REGISTRY[name]


def list_indicators() -> dict[str, type[BaseIndicator]]:
    """Return a copy of the full indicator registry."""
    return dict(INDICATOR_REGISTRY)
