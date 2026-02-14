"""OMS Prometheus metrics."""
from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

ORDERS_RECEIVED = Counter(
    "oms_orders_received_total",
    "Orders received from strategies",
    ["strategy_id"],
)
ORDERS_SUBMITTED = Counter(
    "oms_orders_submitted_total",
    "Orders submitted to broker",
    ["broker"],
)
ORDERS_FILLED = Counter(
    "oms_orders_filled_total",
    "Orders fully filled",
    ["strategy_id"],
)
ORDERS_REJECTED = Counter(
    "oms_orders_rejected_total",
    "Orders rejected by risk checks",
    ["reason"],
)
FILL_LATENCY = Histogram(
    "oms_fill_latency_seconds",
    "Time from submission to fill",
)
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
