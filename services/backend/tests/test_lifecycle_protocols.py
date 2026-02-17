"""Verify OrderLifecycle uses Protocol types, not Any."""
from __future__ import annotations

import types
from typing import Any, Union, get_type_hints

from src.oms.lifecycle.order_lifecycle import OrderLifecycle


def _unwrap_optional(hint: Any) -> Any:
    """Extract the non-None type from X | None or Optional[X]."""
    # Python 3.10+ union syntax (types.UnionType)
    if isinstance(hint, types.UnionType):
        args = hint.__args__
        non_none = [a for a in args if a is not type(None)]
        return non_none[0] if len(non_none) == 1 else hint
    # typing.Union
    origin = getattr(hint, "__origin__", None)
    if origin is Union:
        args = hint.__args__
        non_none = [a for a in args if a is not type(None)]
        return non_none[0] if len(non_none) == 1 else hint
    return hint


def test_configure_uses_protocol_types():
    """configure() parameter types must NOT be Any."""
    hints = get_type_hints(OrderLifecycle.configure)
    for param_name in ("db_pool", "kafka_client", "redis_client"):
        hint = hints.get(param_name)
        assert hint is not None, f"{param_name} has no type hint"
        inner = _unwrap_optional(hint)
        name = getattr(inner, "__name__", str(inner))
        assert name != "Any", f"{param_name} is typed as Any, should be a Protocol"
