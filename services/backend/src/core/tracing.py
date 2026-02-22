"""OpenTelemetry distributed tracing for Chetak Trading Platform.

Provides:
  - OTLP exporter to Grafana Tempo (or any OTLP collector)
  - FastAPI middleware for automatic span creation
  - Database query tracing helpers
  - Custom span helpers for business operations
"""
from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from typing import Any

logger = logging.getLogger(__name__)

# Lazy imports -- only when tracing is configured
_tracer = None
_meter = None
_provider = None
_configured = False


def configure_tracing(
    service_name: str = "chetak-backend",
    otlp_endpoint: str = "http://tracer:4317",
    environment: str = "development",
) -> None:
    """Initialize OpenTelemetry tracing with OTLP exporter."""
    global _tracer, _meter, _provider, _configured

    try:
        from opentelemetry import trace, metrics
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader

        resource = Resource.create({
            "service.name": service_name,
            "deployment.environment": environment,
            "service.version": "1.0.0",
        })

        # Tracing
        exporter = OTLPSpanExporter(endpoint=otlp_endpoint, insecure=True)
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(BatchSpanProcessor(
            exporter,
            max_queue_size=2048,
            schedule_delay_millis=5000,
            max_export_batch_size=512,
        ))
        trace.set_tracer_provider(provider)
        _provider = provider
        _tracer = trace.get_tracer(service_name)

        # Metrics
        metric_exporter = OTLPMetricExporter(endpoint=otlp_endpoint, insecure=True)
        reader = PeriodicExportingMetricReader(metric_exporter, export_interval_millis=15000)
        meter_provider = MeterProvider(resource=resource, metric_readers=[reader])
        metrics.set_meter_provider(meter_provider)
        _meter = metrics.get_meter(service_name)

        _configured = True
        logger.info("OpenTelemetry tracing configured: %s -> %s", service_name, otlp_endpoint)

    except ImportError:
        logger.warning("OpenTelemetry packages not installed; tracing disabled")
    except Exception:
        logger.exception("Failed to configure OpenTelemetry tracing")


def get_tracer():
    """Get the configured tracer, or None."""
    return _tracer


def get_meter():
    """Get the configured meter, or None."""
    return _meter


@contextmanager
def trace_span(name: str, attributes: dict[str, Any] | None = None):
    """Context manager for creating a traced span.

    Usage::

        with trace_span("process_order", {"order_id": "123", "symbol": "RELIANCE"}):
            # do work
            pass
    """
    if _tracer:
        with _tracer.start_as_current_span(name, attributes=attributes or {}) as span:
            try:
                yield span
            except Exception as exc:
                span.set_attribute("error", True)
                span.record_exception(exc)
                raise
    else:
        yield None


@contextmanager
def trace_db_query(query_type: str, table: str = "", operation: str = ""):
    """Trace a database query."""
    attrs = {"db.system": "postgresql", "db.statement_type": query_type}
    if table:
        attrs["db.table"] = table
    if operation:
        attrs["db.operation"] = operation
    with trace_span(f"db.{query_type}", attrs) as span:
        yield span


class APILatencyMetrics:
    """Track API endpoint latency as histogram metrics.

    Creates p50, p95, p99 histograms per endpoint.

    Usage (as FastAPI middleware)::

        metrics = APILatencyMetrics()

        @app.middleware("http")
        async def track_latency(request, call_next):
            start = time.monotonic()
            response = await call_next(request)
            metrics.record(request.method, request.url.path, response.status_code, time.monotonic() - start)
            return response
    """

    def __init__(self) -> None:
        self._histogram = None
        self._counter = None
        if _meter:
            self._histogram = _meter.create_histogram(
                name="http_server_duration",
                description="HTTP server request duration in seconds",
                unit="s",
            )
            self._counter = _meter.create_counter(
                name="http_server_requests_total",
                description="Total HTTP requests",
            )

    def record(self, method: str, path: str, status_code: int, duration_seconds: float) -> None:
        """Record a request latency observation."""
        labels = {
            "http.method": method,
            "http.route": self._normalize_path(path),
            "http.status_code": str(status_code),
        }
        if self._histogram:
            self._histogram.record(duration_seconds, labels)
        if self._counter:
            self._counter.add(1, labels)

    @staticmethod
    def _normalize_path(path: str) -> str:
        """Collapse IDs in paths to reduce cardinality.

        /api/v1/orders/abc-123 -> /api/v1/orders/{id}
        """
        parts = path.strip("/").split("/")
        normalized = []
        for p in parts:
            # If part looks like a UUID or numeric ID, collapse it
            if len(p) > 8 and "-" in p:
                normalized.append("{id}")
            elif p.isdigit():
                normalized.append("{id}")
            else:
                normalized.append(p)
        return "/" + "/".join(normalized)


def inject_trace_headers(headers: dict[str, str] | None = None) -> dict[str, str]:
    """Inject W3C traceparent header into outgoing request headers.

    Usage with httpx::

        async with httpx.AsyncClient() as client:
            resp = await client.get(url, headers=inject_trace_headers())
    """
    headers = dict(headers or {})
    if not _configured:
        return headers
    try:
        from opentelemetry import trace, context
        from opentelemetry.trace.propagation import TraceContextTextMapPropagator

        propagator = TraceContextTextMapPropagator()
        propagator.inject(headers)
    except (ImportError, Exception):
        pass
    return headers


def shutdown_tracing() -> None:
    """Flush remaining spans and shut down the tracer provider."""
    global _provider  # noqa: PLW0603

    if _provider is not None:
        try:
            _provider.shutdown()
        except Exception:
            logger.exception("Failed to shut down tracer provider")
        _provider = None


class TracingMiddleware:
    """ASGI middleware for automatic HTTP span creation.

    Adds to middleware stack as raw ASGI middleware (not BaseHTTPMiddleware)
    for better performance.
    """

    def __init__(self, app) -> None:
        self.app = app
        self._latency = APILatencyMetrics()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET")
        path = scope.get("path", "/")
        start = time.monotonic()
        status_code = 500

        attrs = {
            "http.method": method,
            "http.url": path,
            "http.scheme": scope.get("scheme", "http"),
        }

        async def send_wrapper(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message.get("status", 500)
            await send(message)

        with trace_span(f"HTTP {method} {path}", attrs) as span:
            try:
                await self.app(scope, receive, send_wrapper)
            finally:
                duration = time.monotonic() - start
                if span:
                    span.set_attribute("http.status_code", status_code)
                    span.set_attribute("http.response_time_ms", round(duration * 1000, 2))
                self._latency.record(method, path, status_code, duration)
