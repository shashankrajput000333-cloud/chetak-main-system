"""Simulation health endpoints using chetak-config-common."""
from __future__ import annotations

from chetak_config_common.health import create_health_router

app = create_health_router(service_name="simulation", pod=8, ready_fn=lambda: True)
