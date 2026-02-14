"""Metric factory helpers for Chetak services.

Provides standard Prometheus metric definitions used across pods:
histogram buckets, counter factories, and naming conventions.
"""

from __future__ import annotations

from prometheus_client import Counter, Histogram, Summary

# ---------------------------------------------------------------------------
# Standard histogram buckets (seconds)
# ---------------------------------------------------------------------------

#: Latency buckets for tick processing (<1ms is common path)
TICK_LATENCY_BUCKETS = (
    0.0001, 0.0002, 0.0005,
    0.001, 0.002, 0.005,
    0.01, 0.05, 0.1,
    0.5, 1.0, 5.0,
)

#: Latency buckets for order lifecycle events
ORDER_LATENCY_BUCKETS = (
    0.001, 0.005, 0.01,
    0.05, 0.1, 0.5,
    1.0, 5.0, 10.0,
    30.0,
)

#: Latency buckets for API requests
API_LATENCY_BUCKETS = (
    0.01, 0.05, 0.1,
    0.25, 0.5, 1.0,
    2.5, 5.0, 10.0,
)


# ---------------------------------------------------------------------------
# Metric factories
# ---------------------------------------------------------------------------


def create_tick_counter(service: str) -> Counter:
    """Standard tick counter for a service."""
    return Counter(
        f"chetak_{service}_ticks_total",
        f"Total ticks processed by {service}",
        ["symbol", "broker"],
    )


def create_tick_latency(service: str) -> Histogram:
    """Standard tick processing latency histogram."""
    return Histogram(
        f"chetak_{service}_tick_latency_seconds",
        f"Tick processing latency for {service}",
        ["symbol"],
        buckets=TICK_LATENCY_BUCKETS,
    )


def create_order_counter(service: str) -> Counter:
    """Standard order counter for a service."""
    return Counter(
        f"chetak_{service}_orders_total",
        f"Total orders processed by {service}",
        ["strategy_id", "side", "status"],
    )


def create_order_latency(service: str) -> Histogram:
    """Standard order processing latency histogram."""
    return Histogram(
        f"chetak_{service}_order_latency_seconds",
        f"Order processing latency for {service}",
        ["strategy_id"],
        buckets=ORDER_LATENCY_BUCKETS,
    )


def create_api_latency(service: str) -> Histogram:
    """Standard API request latency histogram."""
    return Histogram(
        f"chetak_{service}_api_latency_seconds",
        f"API request latency for {service}",
        ["method", "endpoint"],
        buckets=API_LATENCY_BUCKETS,
    )


def create_error_counter(service: str) -> Counter:
    """Standard error counter for a service."""
    return Counter(
        f"chetak_{service}_errors_total",
        f"Total errors in {service}",
        ["error_type"],
    )
