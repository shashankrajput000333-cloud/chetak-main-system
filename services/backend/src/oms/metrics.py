"""OMS Prometheus metrics (legacy shim).

The comprehensive metric definitions live in ``business_metrics.py``.
This module re-exports the subset that was historically imported via
``from .oms import metrics`` so existing references continue to work.
"""
from __future__ import annotations

from .monitoring.business_metrics import (  # noqa: F401  -- re-export
    orders_submitted as ORDERS_SUBMITTED,
    orders_filled as ORDERS_FILLED,
    orders_rejected as ORDERS_REJECTED,
    order_fill_latency as FILL_LATENCY,
)
from prometheus_client import Gauge, Histogram

ORDERS_RECEIVED = ORDERS_SUBMITTED  # alias for legacy compat

SLIPPAGE_BPS = Histogram(
    "oms_slippage_bps",
    "Fill slippage in basis points",
    buckets=[1, 5, 10, 25, 50, 100, 500],
)
OPEN_ORDERS = Gauge(
    "oms_open_orders",
    "Current open orders",
    ["symbol"],
)
