"""Generic type registry for Chetak services.

Replaces 5+ identical dict-based registry implementations (strategy,
indicator, execution adapter, order type, notification channel) with a
single generic base class.

Usage::

    from chetak_config_common.registry import Registry

    # Create a typed registry
    strategy_registry = Registry[BaseStrategy]("strategy", base_class=BaseStrategy)

    # Register via decorator
    @strategy_registry.register("ema_crossover")
    class EMACrossover(BaseStrategy):
        ...

    # Lookup
    cls = strategy_registry.get("ema_crossover")
    all_strategies = strategy_registry.list_all()
"""
from __future__ import annotations

import logging
from typing import Generic, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

__all__ = ["Registry"]


class Registry(Generic[T]):
    """Generic, decorator-based type registry.

    Provides the canonical pattern used across the codebase:
    - ``register(name)`` decorator for auto-registration at import time
    - ``get(name)`` lookup with informative KeyError
    - ``list_all()`` snapshot of all registered entries
    - Optional base-class validation on register
    - Overwrite warning on duplicate names

    Type Parameters:
        T: The base type that registered classes must extend.
    """

    def __init__(
        self,
        kind: str,
        *,
        base_class: type[T] | None = None,
    ) -> None:
        """Initialize a registry.

        Args:
            kind: Human-readable name for this registry (e.g. "strategy",
                  "indicator"). Used in log messages and error strings.
            base_class: If provided, ``register()`` validates that the
                        decorated class is a subclass of this type.
        """
        self._kind = kind
        self._base_class = base_class
        self._entries: dict[str, type[T]] = {}

    def register(self, name: str):
        """Decorator to register a class under ``name``.

        Args:
            name: Unique identifier for this entry.

        Returns:
            A decorator that registers the class and returns it unchanged.

        Raises:
            TypeError: If ``base_class`` was set and the class is not a subclass.
        """

        def decorator(cls: type[T]) -> type[T]:
            if self._base_class is not None and not issubclass(cls, self._base_class):
                raise TypeError(
                    f"{cls.__name__} must extend {self._base_class.__name__} "
                    f"to be registered as a {self._kind}"
                )
            if name in self._entries:
                logger.warning(
                    "Overwriting %s '%s' (%s -> %s)",
                    self._kind,
                    name,
                    self._entries[name].__name__,
                    cls.__name__,
                )
            self._entries[name] = cls
            cls.name = name  # type: ignore[attr-defined]
            logger.debug("Registered %s: %s -> %s", self._kind, name, cls.__name__)
            return cls

        return decorator

    def get(self, name: str) -> type[T]:
        """Retrieve a registered class by name.

        Args:
            name: The registered identifier.

        Returns:
            The registered class.

        Raises:
            KeyError: If ``name`` is not registered.
        """
        if name not in self._entries:
            available = ", ".join(sorted(self._entries.keys())) or "(none)"
            raise KeyError(
                f"{self._kind.capitalize()} '{name}' not registered. "
                f"Available: {available}"
            )
        return self._entries[name]

    @property
    def entries(self) -> dict[str, type[T]]:
        """Direct access to the internal dict (for backward-compat aliases)."""
        return self._entries

    def list_all(self) -> dict[str, type[T]]:
        """Return a copy of all registered entries."""
        return dict(self._entries)

    def __contains__(self, name: str) -> bool:
        return name in self._entries

    def __len__(self) -> int:
        return len(self._entries)

    def __repr__(self) -> str:
        return (
            f"<Registry[{self._kind}] entries={len(self._entries)} "
            f"names={sorted(self._entries.keys())}>"
        )
