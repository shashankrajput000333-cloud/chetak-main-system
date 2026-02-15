"""Strategy registry with decorator-based auto-registration.

Replaces the static ``STRATEGY_REGISTRY`` dict with a ``@register_strategy``
decorator.  Strategies register themselves at import time, so simply importing
the module is enough to populate the registry.

Usage::

    from chetak_strategies.registry import register_strategy
    from chetak_strategies.base import BaseStrategy

    @register_strategy("my_strategy")
    class MyStrategy(BaseStrategy):
        ...

Discovery::

    from chetak_strategies.registry import STRATEGY_REGISTRY, get_strategy

    cls = get_strategy("my_strategy")
    instance = cls()
"""

from __future__ import annotations

import logging

from .base import BaseStrategy

logger = logging.getLogger(__name__)

__all__ = [
    "STRATEGY_REGISTRY",
    "register_strategy",
    "get_strategy",
    "list_strategies",
]


STRATEGY_REGISTRY: dict[str, type[BaseStrategy]] = {}


def register_strategy(name: str):
    """Decorator to register a strategy class in the global registry.

    Args:
        name: Unique strategy type identifier (e.g. "ema_crossover").

    Usage::

        @register_strategy("ema_crossover")
        class EMACrossoverStrategy(BaseStrategy):
            ...
    """

    def decorator(cls: type[BaseStrategy]) -> type[BaseStrategy]:
        if not issubclass(cls, BaseStrategy):
            raise TypeError(
                f"{cls.__name__} must extend BaseStrategy to be registered"
            )
        if name in STRATEGY_REGISTRY:
            logger.warning(
                "Overwriting strategy '%s' (%s -> %s)",
                name,
                STRATEGY_REGISTRY[name].__name__,
                cls.__name__,
            )
        STRATEGY_REGISTRY[name] = cls
        cls.name = name
        logger.debug("Registered strategy: %s -> %s", name, cls.__name__)
        return cls

    return decorator


def get_strategy(name: str) -> type[BaseStrategy]:
    """Retrieve a registered strategy class by name.

    Raises:
        KeyError: If the strategy is not registered.
    """
    if name not in STRATEGY_REGISTRY:
        available = ", ".join(sorted(STRATEGY_REGISTRY.keys())) or "(none)"
        raise KeyError(
            f"Strategy '{name}' not registered. Available: {available}"
        )
    return STRATEGY_REGISTRY[name]


def list_strategies() -> dict[str, type[BaseStrategy]]:
    """Return a copy of the full strategy registry."""
    return dict(STRATEGY_REGISTRY)
