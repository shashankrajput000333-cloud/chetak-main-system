"""Utilities for mapping asyncpg rows to domain records."""
from __future__ import annotations

import json
from typing import Any

__all__ = ["json_col"]


def json_col(row: Any, key: str, default: Any = None) -> Any:
    """Safely deserialize a JSON column value from an asyncpg row.

    Handles: str (parses), dict/list (pass-through), None (returns default).
    """
    val = row.get(key) if hasattr(row, "get") else None
    if val is None:
        return default if default is not None else {}
    if isinstance(val, str):
        return json.loads(val)
    return val
