"""Health router factory for /health, /ready, /metrics endpoints."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest


def create_health_router(
    service_name: str,
    pod: int,
    *,
    ready_fn: Callable[[], bool] | None = None,
) -> FastAPI:
    """Create a minimal FastAPI app with /health, /ready, /metrics.

    All services expose these three endpoints for K8s probes and Prometheus.

    Args:
        service_name: e.g. "feed-processor", "strategy-engine"
        pod: Pod number (1-10) from architecture
        ready_fn: Optional callable returning True when ready. If None, /ready
                  always returns 200.

    Returns:
        FastAPI app (mount via router or use as standalone)
    """
    app = FastAPI(
        title=f"{service_name} Health",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.get("/health")
    async def health() -> dict[str, Any]:
        """Liveness probe. Always 200 if server is up."""
        return {"status": "alive", "service": service_name, "pod": pod}

    @app.get("/ready")
    async def ready() -> Response:
        """Readiness probe. 200 only when ready_fn() returns True."""
        if ready_fn is None:
            return PlainTextResponse("ready", status_code=200)
        if ready_fn():
            return PlainTextResponse("ready", status_code=200)
        return PlainTextResponse("not ready", status_code=503)

    @app.get("/metrics")
    async def metrics() -> Response:
        """Prometheus scrape endpoint."""
        return Response(
            content=generate_latest(),
            media_type=CONTENT_TYPE_LATEST,
        )

    return app
