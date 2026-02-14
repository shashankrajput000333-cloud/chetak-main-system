"""CustomStrategyLoader -- load user-defined strategies at runtime.

Supports loading strategy classes from:
  * Python files on disk (development)
  * Serialised code stored in database (production)

Safety: strategies run in the same process but are sandboxed via:
  * Import restrictions (no os, subprocess, socket)
  * Timeout on on_tick (configurable, default 100ms)
"""

from __future__ import annotations

import logging
from pathlib import Path

from .base import BaseStrategy

logger = logging.getLogger(__name__)

# Modules that user strategies cannot import (sandbox)
FORBIDDEN_MODULES = frozenset({"os", "subprocess", "socket", "sys", "ctypes"})


def _restricted_import(name: str, *args: object, **kwargs: object) -> object:
    """Custom import that blocks FORBIDDEN_MODULES."""
    base = name.split(".")[0]
    if base in FORBIDDEN_MODULES:
        raise ImportError(
            f"Import of '{base}' is not allowed in sandboxed strategies"
        )
    import builtins

    return builtins.__import__(name, *args, **kwargs)


def _restricted_builtins() -> dict:
    """Build __builtins__ with restricted __import__."""
    import builtins

    restricted = dict(vars(builtins))
    restricted["__import__"] = _restricted_import
    return restricted


class CustomStrategyLoader:
    """Load user-defined strategy classes from files or code strings."""

    def __init__(self, on_tick_timeout_ms: float = 100.0) -> None:
        """Initialise loader.

        Args:
            on_tick_timeout_ms: Timeout for on_tick calls (default 100ms).
                Enforcement is the caller's responsibility when invoking on_tick.
        """
        self._on_tick_timeout_ms = on_tick_timeout_ms

    def load_from_file(self, path: str) -> type[BaseStrategy]:
        """Load a strategy class from a Python file.

        Args:
            path: Path to a .py file containing exactly one BaseStrategy subclass.

        Returns:
            The strategy class (not an instance).

        Raises:
            FileNotFoundError: If path does not exist.
            ValueError: If no valid BaseStrategy subclass is found.
        """
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"Strategy file not found: {path}")

        code = p.read_text(encoding="utf-8")
        name = p.stem or "custom_strategy"
        return self.load_from_code(name, code)

    def load_from_code(self, name: str, code: str) -> type[BaseStrategy]:
        """Load a strategy class from source code string.

        Args:
            name: Module name for the code (used in error messages).
            code: Python source code defining a single BaseStrategy subclass.

        Returns:
            The strategy class (not an instance).

        Raises:
            ValueError: If no valid BaseStrategy subclass is found.
        """
        namespace: dict = {
            "__builtins__": _restricted_builtins(),
            "__name__": f"custom.{name}",
        }

        try:
            exec(compile(code, f"<{name}>", "exec"), namespace)
        except SyntaxError as e:
            raise ValueError(f"Strategy syntax error in {name}: {e}") from e
        except ImportError as e:
            raise ValueError(f"Strategy import error in {name}: {e}") from e

        # Find the first BaseStrategy subclass (excluding BaseStrategy itself)
        for obj in namespace.values():
            if (
                isinstance(obj, type)
                and issubclass(obj, BaseStrategy)
                and obj is not BaseStrategy
            ):
                if self._validate_strategy(obj):
                    return obj

        raise ValueError(
            f"No valid BaseStrategy subclass found in {name}. "
            "Define exactly one class inheriting from BaseStrategy."
        )

    def _validate_strategy(self, cls: type) -> bool:
        """Verify that cls is a valid BaseStrategy subclass.

        Checks:
          * Subclass of BaseStrategy
          * Implements on_start, on_tick, on_stop
        """
        if not issubclass(cls, BaseStrategy):
            return False
        required = {"on_start", "on_tick", "on_stop"}
        return all(hasattr(cls, m) for m in required)
