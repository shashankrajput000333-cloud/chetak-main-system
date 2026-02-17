"""Health + Metrics HTTP server for the Feed Processor (Pod 4).

Uses ``create_health_router`` from chetak-config-common for the standard
``/health``, ``/ready``, ``/metrics`` endpoints, then adds a custom
``/status`` endpoint with feed-processor-specific diagnostics.

Exposes on ``FEED_METRICS_PORT`` (default 8001).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from chetak_config_common.health import create_health_router

if TYPE_CHECKING:
    from .processing.processor import OptimizedFeedProcessor

logger = logging.getLogger(__name__)

# Reference to the processor (set at startup via ``configure``)
_processor: OptimizedFeedProcessor | None = None


def _is_ready() -> bool:
    """Readiness check: at least one broker connected + dispatcher running."""
    if _processor is None:
        return False
    broker_mgr = _processor._broker_mgr
    if broker_mgr is None or not broker_mgr.connected_brokers:
        return False
    if _processor._dispatcher is None:
        return False
    return True


# ── FastAPI app (built from chetak-config-common) ─────────────────────────

app = create_health_router(
    service_name="feed-processor",
    pod=4,
    ready_fn=_is_ready,
)


def configure(processor: OptimizedFeedProcessor) -> None:
    """Inject the processor instance so health endpoints can query it."""
    global _processor  # noqa: PLW0603
    _processor = processor


# ── Custom endpoint: /status ──────────────────────────────────────────────


@app.get("/status")
async def status() -> dict:
    """Detailed status for debugging and dashboards."""
    if _processor is None:
        return {"status": "not configured"}

    brokers = {}
    if _processor._broker_mgr is not None:
        for name, health_snap in _processor._broker_mgr.get_health().items():
            brokers[name] = {
                "state": health_snap.state.value,
                "subscribed_symbols": health_snap.subscribed_symbols,
                "ticks_received": health_snap.ticks_received,
                "errors": health_snap.errors,
                "last_tick_at": health_snap.last_tick_at,
            }

    dispatcher_info = {}
    if _processor._dispatcher is not None:
        dispatcher_info = {
            "redis_queue": _processor._dispatcher.redis_queue_size,
            "kafka_queue": _processor._dispatcher.kafka_queue_size,
        }

    grpc_info = {
        "subscribers": _processor._grpc_servicer.subscriber_count,
    }

    return {
        "status": "running",
        "brokers": brokers,
        "dispatcher": dispatcher_info,
        "grpc": grpc_info,
    }
