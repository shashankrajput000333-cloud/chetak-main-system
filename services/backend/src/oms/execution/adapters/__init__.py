"""Broker execution adapters -- auto-registration via decorators.

Import all adapter modules here so the ``@register_execution_adapter``
decorators fire on application startup.
"""
from __future__ import annotations

from oms.execution.adapters import fyers_adapter  # noqa: F401
from oms.execution.adapters import zerodha_adapter  # noqa: F401
from oms.execution.adapters import upstox_adapter  # noqa: F401
from oms.execution.adapters import shoonya_adapter  # noqa: F401
