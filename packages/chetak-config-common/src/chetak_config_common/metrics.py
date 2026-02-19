"""Standard histogram bucket constants for Chetak services.

Services define their own Prometheus metrics (domain-specific names and
labels), but should reference these bucket constants for consistency
across the tick pipeline and order lifecycle histograms.

Note: The ``create_*`` factory functions that previously lived here were
removed — they were dead code whose naming scheme (``chetak_{service}_*``)
conflicted with the established per-service conventions (``oms_*``,
``engine_*``, ``feed_*``).  Adopting them would have required a breaking
rename of every Prometheus time-series and Grafana panel.
"""

from __future__ import annotations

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
