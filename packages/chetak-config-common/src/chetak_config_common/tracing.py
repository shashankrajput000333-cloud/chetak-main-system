"""Shared OpenTelemetry tracing setup for all Chetak services.

Usage::

    from chetak_config_common.tracing import configure_tracing, trace_span

    # At service startup:
    configure_tracing(service_name="chetak-strategy-engine", otlp_endpoint="http://tracer:4317")

    # In business logic:
    with trace_span("process_signal", {"symbol": "NIFTY"}):
        ...

All OTel imports are lazy -- services without OTel packages installed
degrade gracefully (tracing is silently disabled).
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any

logger = logging.getLogger(__name__)

_tracer = None
_provider = None
_configured = False


def configure_tracing(
    service_name: str,
    otlp_endpoint: str = "",
    environment: str = "development",
) -> bool:
    """Initialize OpenTelemetry with OTLP gRPC exporter to Tempo.

    Returns True if tracing was successfully configured.
    Pass empty string (default) to disable tracing.
    """
    global _tracer, _provider, _configured  # noqa: PLW0603

    if not otlp_endpoint:
        return False

    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        resource = Resource.create({
            "service.name": service_name,
            "deployment.environment": environment,
            "service.version": "2.0.0",
        })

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
        _configured = True
        logger.info("OTel tracing configured: %s -> %s", service_name, otlp_endpoint)
        return True

    except ImportError:
        logger.info("OTel packages not installed -- tracing disabled for %s", service_name)
        return False
    except Exception:
        logger.exception("Failed to configure OTel tracing for %s", service_name)
        return False


def is_configured() -> bool:
    """Return True if tracing has been successfully configured."""
    return _configured


def get_tracer():
    """Get the configured tracer, or None if not configured."""
    return _tracer


@contextmanager
def trace_span(name: str, attributes: dict[str, Any] | None = None):
    """Context manager for creating a traced span.

    Yields the span if tracing is configured, None otherwise.
    Safe to use even when OTel is not installed.
    """
    if _tracer is not None:
        with _tracer.start_as_current_span(name, attributes=attributes or {}) as span:
            try:
                yield span
            except Exception as exc:
                span.set_attribute("error", True)
                span.record_exception(exc)
                raise
    else:
        yield None


def instrument_fastapi(app: Any) -> None:
    """Auto-instrument a FastAPI app if OTel FastAPI instrumentation is available."""
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app)
        logger.info("FastAPI auto-instrumented with OTel")
    except ImportError:
        logger.debug("opentelemetry-instrumentation-fastapi not installed -- skipping")
    except Exception:
        logger.exception("Failed to instrument FastAPI")


def instrument_redis() -> None:
    """Auto-instrument redis-py if OTel Redis instrumentation is available."""
    try:
        from opentelemetry.instrumentation.redis import RedisInstrumentor

        RedisInstrumentor().instrument()
        logger.info("Redis auto-instrumented with OTel")
    except ImportError:
        logger.debug("opentelemetry-instrumentation-redis not installed -- skipping")
    except Exception:
        logger.exception("Failed to instrument Redis")


def instrument_asyncpg() -> None:
    """Auto-instrument asyncpg if OTel asyncpg instrumentation is available."""
    try:
        from opentelemetry.instrumentation.asyncpg import AsyncPGInstrumentor

        AsyncPGInstrumentor().instrument()
        logger.info("asyncpg auto-instrumented with OTel")
    except ImportError:
        logger.debug("opentelemetry-instrumentation-asyncpg not installed -- skipping")
    except Exception:
        logger.exception("Failed to instrument asyncpg")


def shutdown_tracing() -> None:
    """Flush remaining spans and shut down the tracer provider.

    Call during application teardown to ensure spans created near
    exit are exported before the process terminates.
    """
    global _provider  # noqa: PLW0603

    if _provider is not None:
        try:
            _provider.shutdown()
        except Exception:
            logger.exception("Failed to shut down tracer provider")
        _provider = None
