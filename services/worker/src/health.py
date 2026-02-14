"""Worker health endpoints using chetak-config-common."""

from __future__ import annotations

from chetak_config_common.health import create_health_router

_writer_running = False


def _is_ready() -> bool:
    return _writer_running


app = create_health_router(service_name="worker", pod=7, ready_fn=_is_ready)


def set_writer_running(running: bool) -> None:
    global _writer_running
    _writer_running = running
