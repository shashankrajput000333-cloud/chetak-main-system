"""Strategy registry with decorator-based auto-registration.

Built on ``chetak_config_common.Registry[T]`` -- the generic registry
base class that eliminates boilerplate.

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

from chetak_config_common.registry import Registry

from .base import BaseStrategy

__all__ = [
    "STRATEGY_REGISTRY",
    "register_strategy",
    "get_strategy",
    "list_strategies",
]

_registry: Registry[BaseStrategy] = Registry("strategy", base_class=BaseStrategy)

# Backward-compat aliases
STRATEGY_REGISTRY = _registry.entries
register_strategy = _registry.register
get_strategy = _registry.get
list_strategies = _registry.list_all
