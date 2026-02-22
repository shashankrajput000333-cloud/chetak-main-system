"""CustomStrategyLoader -- load user-defined strategies at runtime.

Supports loading strategy classes from:
  * Python files on disk (development)
  * Serialised code stored in database (production)

Safety: strategies run in the same process but are sandboxed via:
  * Import restrictions (expanded forbidden module list)
  * Dangerous builtin removal (exec, eval, compile, open, __import__)
  * AST-level code analysis to detect sandbox escape attempts
  * Max code size limit (default 50KB)
  * Timeout on on_tick (configurable, default 100ms)
"""

from __future__ import annotations

import ast
import logging
import re
from pathlib import Path

from .base import BaseStrategy

logger = logging.getLogger(__name__)

# Modules that user strategies cannot import (sandbox)
FORBIDDEN_MODULES = frozenset({
    "os", "subprocess", "socket", "sys", "ctypes", "signal",
    "shutil", "pathlib", "io", "multiprocessing", "threading",
    "importlib", "code", "codeop", "compileall", "py_compile",
    "pickle", "shelve", "marshal", "tempfile", "glob",
    "webbrowser", "http", "urllib", "ftplib", "smtplib",
    "xmlrpc", "sqlite3", "resource", "pty", "fcntl",
})

# Builtins that are removed from sandboxed namespace
FORBIDDEN_BUILTINS = frozenset({
    "exec", "eval", "compile", "open", "__import__",
    "breakpoint", "exit", "quit", "input",
    "globals", "locals", "vars",
    "memoryview",
})

# AST patterns that indicate sandbox escape attempts
_ESCAPE_PATTERNS = [
    re.compile(r"__class__"),
    re.compile(r"__base__"),
    re.compile(r"__bases__"),
    re.compile(r"__subclasses__"),
    re.compile(r"__mro__"),
    re.compile(r"__globals__"),
    re.compile(r"__builtins__"),
    re.compile(r"__code__"),
    re.compile(r"__import__"),
    re.compile(r"__loader__"),
    re.compile(r"__spec__"),
]

# Maximum code size in bytes (50 KB)
MAX_CODE_SIZE = 50_000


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
    """Build __builtins__ with restricted __import__ and removed dangerous builtins."""
    import builtins

    restricted = dict(vars(builtins))
    # Remove dangerous builtins first
    for name in FORBIDDEN_BUILTINS:
        restricted.pop(name, None)
    # Then replace __import__ with our restricted version (after removal loop)
    restricted["__import__"] = _restricted_import
    return restricted


def _check_code_safety(code: str, name: str) -> list[str]:
    """Static analysis to detect sandbox escape attempts.

    Returns list of violation descriptions. Empty list means safe.
    """
    violations: list[str] = []

    # Check code size
    if len(code.encode("utf-8")) > MAX_CODE_SIZE:
        violations.append(
            f"Code exceeds maximum size ({len(code.encode('utf-8'))} > {MAX_CODE_SIZE} bytes)"
        )
        return violations  # Don't parse oversized code

    # Check for escape patterns in source text
    for pattern in _ESCAPE_PATTERNS:
        if pattern.search(code):
            violations.append(
                f"Forbidden pattern '{pattern.pattern}' detected in {name}"
            )

    # AST-level checks
    try:
        tree = ast.parse(code, filename=f"<{name}>")
    except SyntaxError:
        return violations  # Syntax errors caught later by compile()

    for node in ast.walk(tree):
        # Block direct calls to dangerous functions
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in FORBIDDEN_BUILTINS:
                violations.append(
                    f"Call to forbidden builtin '{func.id}' at line {node.lineno}"
                )
        # Block attribute access to dunder escape hatches
        if isinstance(node, ast.Attribute):
            attr = node.attr
            if attr.startswith("__") and attr.endswith("__"):
                # Allow __init__, __str__, __repr__, __len__, __eq__, etc.
                allowed_dunders = {
                    "__init__", "__str__", "__repr__", "__len__",
                    "__eq__", "__ne__", "__lt__", "__gt__", "__le__", "__ge__",
                    "__hash__", "__bool__", "__iter__", "__next__",
                    "__enter__", "__exit__", "__getitem__", "__setitem__",
                    "__contains__", "__add__", "__sub__", "__mul__",
                    "__truediv__", "__floordiv__", "__mod__", "__pow__",
                    "__abs__", "__neg__", "__pos__", "__round__",
                    "__name__", "__doc__",
                }
                if attr not in allowed_dunders:
                    violations.append(
                        f"Access to '{attr}' at line {node.lineno} "
                        f"is not allowed (potential sandbox escape)"
                    )

    return violations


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
            ValueError: If code fails safety checks or no valid subclass found.
        """
        # Static analysis before execution
        violations = _check_code_safety(code, name)
        if violations:
            raise ValueError(
                f"Strategy '{name}' failed safety checks:\n"
                + "\n".join(f"  - {v}" for v in violations)
            )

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
