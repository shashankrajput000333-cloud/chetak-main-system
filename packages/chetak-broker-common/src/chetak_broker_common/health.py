"""Broker health monitoring shared across pods."""

from __future__ import annotations

from dataclasses import dataclass

from chetak_config_common.clock import now_ms

from chetak_broker_common.enums import ConnectionState


@dataclass(slots=True)
class BrokerHealth:
    """Per-broker health snapshot exposed via /health and Prometheus."""

    broker: str
    state: ConnectionState = ConnectionState.DISCONNECTED
    subscribed_symbols: int = 0
    ticks_received: int = 0
    errors: int = 0
    last_tick_at: int = 0       # epoch-ms
    latency_ms: float = 0.0     # avg processing latency


class BrokerHealthScorer:
    """Scores broker health for routing decisions.

    Higher score = healthier broker (preferred for order routing).
    """

    def __init__(
        self,
        max_latency_ms: float = 500.0,
        stale_threshold_ms: int = 30_000,
    ) -> None:
        self._max_latency_ms = max_latency_ms
        self._stale_threshold_ms = stale_threshold_ms

    def score(self, health: BrokerHealth) -> float:
        """Return 0.0-1.0 health score."""
        if health.state != ConnectionState.CONNECTED:
            return 0.0

        ts = now_ms()
        if health.last_tick_at > 0 and (ts - health.last_tick_at) > self._stale_threshold_ms:
            return 0.1  # stale but connected

        # Latency component (0-0.5)
        latency_score = max(0.0, 1.0 - health.latency_ms / self._max_latency_ms) * 0.5

        # Error rate component (0-0.5)
        total = health.ticks_received + health.errors
        error_rate = health.errors / total if total > 0 else 0.0
        error_score = max(0.0, 1.0 - error_rate * 10) * 0.5

        return latency_score + error_score
