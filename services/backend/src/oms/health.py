"""OMS health and metrics endpoints."""
from __future__ import annotations

from chetak_config_common.health import create_health_router

_gateway = None


def _is_ready() -> bool:
    return _gateway is not None


app = create_health_router(service_name="oms", pod=5, ready_fn=_is_ready)


def configure(gateway) -> None:
    global _gateway
    _gateway = gateway
