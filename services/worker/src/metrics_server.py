"""Lightweight metrics/health HTTP server for worker process.

Supports Prometheus multiprocess mode for Celery prefork workers:
when ``PROMETHEUS_MULTIPROC_DIR`` is set, metrics are aggregated from
all forked worker processes via shared mmap files.
"""

from __future__ import annotations

import logging
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest

logger = logging.getLogger(__name__)

_server: ThreadingHTTPServer | None = None
_server_thread: Thread | None = None


def _get_registry() -> CollectorRegistry:
    """Get the appropriate Prometheus registry.

    In multiprocess mode (Celery prefork), creates a fresh CollectorRegistry
    with MultiProcessCollector to aggregate metrics from all worker processes.
    In single-process mode (tests, dev), uses the default global registry.
    """
    prom_dir = os.environ.get("PROMETHEUS_MULTIPROC_DIR")
    if prom_dir:
        from prometheus_client.multiprocess import MultiProcessCollector

        registry = CollectorRegistry()
        MultiProcessCollector(registry)
        return registry
    from prometheus_client import REGISTRY

    return REGISTRY


class _MetricsHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path in {"/health", "/ready"}:
            payload = b'{"status":"alive","service":"worker","pod":7}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if self.path == "/metrics":
            registry = _get_registry()
            metrics_payload = generate_latest(registry)
            self.send_response(200)
            self.send_header("Content-Type", CONTENT_TYPE_LATEST)
            self.send_header("Content-Length", str(len(metrics_payload)))
            self.end_headers()
            self.wfile.write(metrics_payload)
            return

        self.send_response(404)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        logger.debug("worker metrics server: " + format, *args)


def start_metrics_server(port: int) -> None:
    """Start background HTTP server exposing /metrics and /health."""
    global _server, _server_thread

    if _server is not None:
        return

    _server = ThreadingHTTPServer(("0.0.0.0", port), _MetricsHandler)
    _server_thread = Thread(
        target=_server.serve_forever,
        name="worker-metrics-server",
        daemon=True,
    )
    _server_thread.start()
    logger.info("Worker metrics server listening on :%d", port)


def stop_metrics_server() -> None:
    """Stop background HTTP server if running."""
    global _server, _server_thread

    if _server is None:
        return

    _server.shutdown()
    _server.server_close()
    _server = None
    _server_thread = None
    logger.info("Worker metrics server stopped")
