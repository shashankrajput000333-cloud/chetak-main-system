"""Self-Healing Health Monitor -- graduated response and auto-recovery.

Enhances the existing KillSwitch with recovery capabilities:
  * Graduated response: warn -> throttle -> pause -> halt
  * Auto-restart: undeploy -> wait -> redeploy with fresh state
  * Connection recovery: centralized circuit breaker pattern
  * Strategy-level heartbeats

Runs as a background task, checking strategy health every second.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from enum import IntEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..engine import StrategyExecutionEngine

logger = logging.getLogger(__name__)


class HealthLevel(IntEnum):
    """Graduated health levels for strategies."""
    HEALTHY = 0
    WARNING = 1
    THROTTLED = 2
    PAUSED = 3
    HALTED = 4


@dataclass
class StrategyHealth:
    """Tracks health state for a single strategy."""
    strategy_id: str
    level: HealthLevel = HealthLevel.HEALTHY
    error_count: int = 0
    error_window_start: float = 0.0
    last_heartbeat: float = field(default_factory=time.monotonic)
    restart_count: int = 0
    max_restarts: int = 3
    cooldown_until: float = 0.0
    received_first_heartbeat: bool = False

    def record_error(self) -> None:
        now = time.monotonic()
        # Reset window every 60 seconds
        if now - self.error_window_start > 60.0:
            self.error_count = 0
            self.error_window_start = now
        self.error_count += 1

    def heartbeat(self) -> None:
        self.last_heartbeat = time.monotonic()

    @property
    def seconds_since_heartbeat(self) -> float:
        return time.monotonic() - self.last_heartbeat

    @property
    def is_in_cooldown(self) -> bool:
        return time.monotonic() < self.cooldown_until


@dataclass
class HealthConfig:
    """Thresholds for graduated response."""
    # Error count thresholds (per 60s window)
    warn_errors: int = 3
    throttle_errors: int = 5
    pause_errors: int = 10
    halt_errors: int = 20

    # Heartbeat timeout (seconds)
    heartbeat_timeout: float = 30.0

    # Auto-restart
    auto_restart_enabled: bool = True
    max_restarts_per_day: int = 3
    restart_cooldown_sec: float = 30.0

    # Check interval
    check_interval_sec: float = 1.0


class HealthMonitor:
    """Monitors strategy health with graduated response and auto-recovery.

    Usage::

        monitor = HealthMonitor(engine, config)
        asyncio.create_task(monitor.run())
        # Record events:
        monitor.record_error("strategy_1")
        monitor.heartbeat("strategy_1")
    """

    def __init__(
        self,
        engine: StrategyExecutionEngine,
        config: HealthConfig | None = None,
    ) -> None:
        self._engine = engine
        self._config = config or HealthConfig()
        self._strategies: dict[str, StrategyHealth] = {}
        self._cancel_event = asyncio.Event()

    def register(self, strategy_id: str) -> None:
        """Register a strategy for health monitoring."""
        self._strategies[strategy_id] = StrategyHealth(strategy_id=strategy_id)

    def unregister(self, strategy_id: str) -> None:
        self._strategies.pop(strategy_id, None)

    def record_error(self, strategy_id: str) -> None:
        """Record a strategy error and evaluate health level."""
        health = self._strategies.get(strategy_id)
        if health is None:
            return
        health.record_error()
        self._evaluate(health)

    def heartbeat(self, strategy_id: str) -> None:
        """Record a strategy heartbeat."""
        health = self._strategies.get(strategy_id)
        if health:
            health.received_first_heartbeat = True
            health.heartbeat()

    def get_health(self, strategy_id: str) -> StrategyHealth | None:
        return self._strategies.get(strategy_id)

    def get_all_health(self) -> dict[str, StrategyHealth]:
        return dict(self._strategies)

    async def run(self) -> None:
        """Background health check loop."""
        logger.info("Health monitor started")
        while not self._cancel_event.is_set():
            try:
                self._check_all()
            except Exception:
                logger.exception("Health monitor check error")

            try:
                await asyncio.wait_for(
                    self._cancel_event.wait(),
                    timeout=self._config.check_interval_sec,
                )
                break
            except TimeoutError:
                pass
        logger.info("Health monitor stopped")

    def _check_all(self) -> None:
        """Check health of all registered strategies."""
        for health in self._strategies.values():
            # Check heartbeat timeout — only after the strategy has received
            # at least one tick-driven heartbeat.  Before that, there are no
            # ticks flowing (pre-market / no broker connected) and the timeout
            # would fire immediately after the 30s registration grace period.
            if (
                health.received_first_heartbeat
                and health.seconds_since_heartbeat > self._config.heartbeat_timeout
            ):
                if health.level < HealthLevel.PAUSED:
                    health.level = HealthLevel.PAUSED
                    logger.warning(
                        "Strategy %s heartbeat timeout (%.0fs) -> PAUSED",
                        health.strategy_id,
                        health.seconds_since_heartbeat,
                    )

            self._evaluate(health)

    def _evaluate(self, health: StrategyHealth) -> None:
        """Evaluate and update health level based on error count."""
        cfg = self._config
        errors = health.error_count
        old_level = health.level

        if errors >= cfg.halt_errors:
            health.level = HealthLevel.HALTED
        elif errors >= cfg.pause_errors:
            health.level = HealthLevel.PAUSED
        elif errors >= cfg.throttle_errors:
            health.level = HealthLevel.THROTTLED
        elif errors >= cfg.warn_errors:
            health.level = HealthLevel.WARNING
        elif health.seconds_since_heartbeat <= cfg.heartbeat_timeout:
            # Only recover to HEALTHY if heartbeat is active
            health.level = HealthLevel.HEALTHY

        if health.level != old_level:
            logger.info(
                "Strategy %s health: %s -> %s (errors=%d/60s)",
                health.strategy_id,
                old_level.name,
                health.level.name,
                errors,
            )

        # Trigger actions based on level
        if health.level == HealthLevel.HALTED:
            self._on_halt(health)
        elif health.level == HealthLevel.PAUSED:
            self._on_pause(health)
        elif health.level == HealthLevel.HEALTHY and old_level >= HealthLevel.PAUSED:
            self._on_recovery(health, old_level)

    def _on_pause(self, health: StrategyHealth) -> None:
        """Handle PAUSED level: halt strategy via kill switch."""
        ks = self._engine.kill_switch
        if not ks.is_strategy_halted(health.strategy_id):
            ks.halt_strategy(
                health.strategy_id,
                f"Health monitor: PAUSED (errors={health.error_count}/60s)",
            )

    def _on_halt(self, health: StrategyHealth) -> None:
        """Handle HALTED level: halt + schedule auto-restart if enabled."""
        ks = self._engine.kill_switch
        if not ks.is_strategy_halted(health.strategy_id):
            ks.halt_strategy(
                health.strategy_id,
                f"Health monitor: HALTED (errors={health.error_count}/60s)",
            )

        if (
            self._config.auto_restart_enabled
            and health.restart_count < self._config.max_restarts_per_day
            and not health.is_in_cooldown
        ):
            health.cooldown_until = time.monotonic() + self._config.restart_cooldown_sec
            health.restart_count += 1
            logger.info(
                "Scheduling auto-restart for %s (attempt %d/%d) in %.0fs",
                health.strategy_id,
                health.restart_count,
                self._config.max_restarts_per_day,
                self._config.restart_cooldown_sec,
            )
            asyncio.create_task(
                self._auto_restart(health.strategy_id),
                name=f"auto-restart-{health.strategy_id}",
            )

    def _on_recovery(self, health: StrategyHealth, old_level: HealthLevel) -> None:
        """Handle recovery from PAUSED/HALTED -> HEALTHY: resume kill switch."""
        ks = self._engine.kill_switch
        if ks.is_strategy_halted(health.strategy_id):
            reason = ks.strategy_halt_reason(health.strategy_id)
            if reason.startswith("Health monitor:"):
                ks.resume_strategy(health.strategy_id)
                logger.info(
                    "Strategy %s auto-resumed (%s -> HEALTHY)",
                    health.strategy_id,
                    old_level.name,
                )

    async def _auto_restart(self, strategy_id: str) -> None:
        """Undeploy, wait, and redeploy a strategy with fresh state."""
        cfg = self._config
        await asyncio.sleep(cfg.restart_cooldown_sec)

        health = self._strategies.get(strategy_id)
        if health is None:
            return

        strat_config = self._engine._strategy_configs.get(strategy_id)
        if strat_config is None:
            logger.warning("Cannot auto-restart %s: config not found", strategy_id)
            return

        try:
            logger.info("Auto-restarting strategy: %s", strategy_id)
            await self._engine.undeploy_strategy(strategy_id)
            # Reset health state
            health.error_count = 0
            health.error_window_start = 0.0
            health.level = HealthLevel.HEALTHY
            # Resume kill switch
            self._engine.kill_switch.resume_strategy(strategy_id)
            # Redeploy
            await self._engine.deploy_strategy(strat_config)
            logger.info("Auto-restart complete: %s", strategy_id)
        except Exception:
            logger.exception("Auto-restart failed: %s", strategy_id)

    def reset_daily(self) -> None:
        """Reset daily restart counts for all strategies."""
        for health in self._strategies.values():
            health.restart_count = 0
            health.level = HealthLevel.HEALTHY
            health.error_count = 0
            health.cooldown_until = 0.0

    def cancel(self) -> None:
        """Cancel the health monitor loop."""
        self._cancel_event.set()
