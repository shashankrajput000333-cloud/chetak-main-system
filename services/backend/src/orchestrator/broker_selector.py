"""BrokerSelector -- intelligent broker selection for smart order routing.

Scores brokers across multiple dimensions:
  * Latency (p50, p99)
  * Fill rate (% of orders fully filled)
  * Slippage history (average BPS)
  * Error rate (rejection %)
  * Cost factor (per-broker fee multiplier)
  * Available margin
  * Instrument-specific affinity (some brokers are better for F&O, etc.)

Supports:
  - Weighted scoring with configurable weights
  - Per-strategy broker preferences
  - Instrument-based routing (e.g. Fyers for equity, Zerodha for F&O)
  - Fallback routing: if primary fails, next-best automatically selected
  - Cool-down periods for brokers with high error rates
"""
from __future__ import annotations

import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class BrokerMetrics:
    """Real-time performance metrics for a broker."""

    broker: str
    # Latency (exponential moving average in ms)
    latency_p50: float = 100.0
    latency_p99: float = 500.0
    # Fill quality
    fill_rate: float = 1.0  # 0.0 to 1.0 (fraction of orders fully filled)
    avg_slippage_bps: float = 0.0  # average slippage in basis points
    # Reliability
    error_rate: float = 0.0  # 0.0 to 1.0 (fraction of orders rejected/failed)
    consecutive_errors: int = 0
    # Cost
    cost_factor: float = 1.0  # relative cost multiplier (1.0 = baseline)
    # Margin
    available_margin: float = float("inf")
    # Scoring
    composite_score: float = 50.0  # 0-100 score
    # State
    cooldown_until: float = 0.0  # epoch time when broker becomes available again
    last_success: float = 0.0
    total_orders: int = 0
    total_fills: int = 0


@dataclass
class ScoringWeights:
    """Configurable weights for broker scoring."""

    latency: float = 0.25
    fill_rate: float = 0.20
    slippage: float = 0.20
    error_rate: float = 0.20
    cost: float = 0.10
    margin: float = 0.05

    def __post_init__(self) -> None:
        total = self.latency + self.fill_rate + self.slippage + self.error_rate + self.cost + self.margin
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"Scoring weights must sum to 1.0, got {total}")


@dataclass(slots=True)
class BrokerScore:
    """Computed score for a broker."""

    broker: str
    score: float
    latency_score: float = 0.0
    fill_rate_score: float = 0.0
    slippage_score: float = 0.0
    error_rate_score: float = 0.0
    cost_score: float = 0.0
    margin_score: float = 0.0
    is_available: bool = True
    reason: str = ""


# ---------------------------------------------------------------------------
# Smart order routing broker selector
# ---------------------------------------------------------------------------

# Cooldown escalation: 30s, 1m, 2m, 5m for consecutive errors
_COOLDOWN_SCHEDULE = [30.0, 60.0, 120.0, 300.0]


class BrokerSelector:
    """Intelligent broker selector for smart order routing.

    Usage::

        selector = BrokerSelector()
        selector.register("fyers")
        selector.register("zerodha")
        # After each order, record outcome
        selector.record_fill("fyers", latency_ms=45, slippage_bps=3.2)
        selector.record_error("zerodha", "timeout")
        # Select best broker
        result = selector.select(symbol="NSE:RELIANCE-EQ")
    """

    def __init__(self, weights: ScoringWeights | None = None) -> None:
        self._weights = weights or ScoringWeights()
        self._metrics: dict[str, BrokerMetrics] = {}
        self._preferences: dict[str, str] = {}  # strategy_id -> preferred broker
        self._instrument_affinity: dict[str, list[str]] = {}  # segment -> brokers
        self._alpha = 0.1  # EMA smoothing factor

    # ── Registration ──────────────────────────────────────────────────

    def register(self, broker: str) -> None:
        """Register a broker for routing."""
        if broker not in self._metrics:
            self._metrics[broker] = BrokerMetrics(broker=broker)
            logger.info("Registered broker for smart routing: %s", broker)

    @property
    def brokers(self) -> list[str]:
        return list(self._metrics.keys())

    # ── Preferences & Affinity ────────────────────────────────────────

    def set_preference(self, strategy_id: str, broker: str) -> None:
        """Set a broker preference for a strategy."""
        self._preferences[strategy_id] = broker

    def set_instrument_affinity(self, segment: str, brokers: list[str]) -> None:
        """Set preferred brokers for an instrument segment.

        Example: set_instrument_affinity("FNO", ["zerodha", "fyers"])
        """
        self._instrument_affinity[segment] = brokers

    # ── Outcome recording ─────────────────────────────────────────────

    def record_fill(
        self,
        broker: str,
        latency_ms: float,
        slippage_bps: float = 0.0,
        partial: bool = False,
    ) -> None:
        """Record a successful fill outcome."""
        m = self._metrics.get(broker)
        if m is None:
            return
        m.total_orders += 1
        m.total_fills += 1
        m.consecutive_errors = 0
        m.last_success = time.time()

        # EMA updates
        m.latency_p50 = m.latency_p50 * (1 - self._alpha) + latency_ms * self._alpha
        m.avg_slippage_bps = m.avg_slippage_bps * (1 - self._alpha) + slippage_bps * self._alpha
        m.fill_rate = m.total_fills / m.total_orders if m.total_orders > 0 else 1.0
        m.error_rate = max(0, m.error_rate * (1 - self._alpha))

        if not partial:
            m.fill_rate = min(1.0, m.fill_rate * (1 - self._alpha) + 1.0 * self._alpha)

        self._recompute_score(broker)

    def record_error(self, broker: str, reason: str = "") -> None:
        """Record a failed order attempt."""
        m = self._metrics.get(broker)
        if m is None:
            return
        m.total_orders += 1
        m.consecutive_errors += 1
        m.error_rate = m.error_rate * (1 - self._alpha) + 1.0 * self._alpha
        m.fill_rate = m.total_fills / m.total_orders if m.total_orders > 0 else 0.0

        # Apply cooldown if multiple consecutive errors
        if m.consecutive_errors >= 2:
            idx = min(m.consecutive_errors - 2, len(_COOLDOWN_SCHEDULE) - 1)
            cooldown = _COOLDOWN_SCHEDULE[idx]
            m.cooldown_until = time.time() + cooldown
            logger.warning(
                "Broker %s in cooldown for %.0fs after %d consecutive errors: %s",
                broker, cooldown, m.consecutive_errors, reason,
            )

        self._recompute_score(broker)

    def update_margin(self, broker: str, available_margin: float) -> None:
        """Update available margin for a broker."""
        m = self._metrics.get(broker)
        if m is not None:
            m.available_margin = available_margin
            self._recompute_score(broker)

    # ── Selection ─────────────────────────────────────────────────────

    def select(
        self,
        strategy_id: str | None = None,
        symbol: str | None = None,
        required_margin: float = 0.0,
        exclude: set[str] | None = None,
    ) -> str | None:
        """Select the best available broker.

        Args:
            strategy_id: Optional strategy preference.
            symbol: Optional symbol for instrument affinity.
            required_margin: Minimum margin required for the order.
            exclude: Set of brokers to exclude (already tried).

        Returns:
            Broker name or None if no broker available.
        """
        exclude = exclude or set()
        now = time.time()

        # ── Check strategy preference first ───────────────────────────
        if strategy_id and strategy_id in self._preferences:
            pref = self._preferences[strategy_id]
            m = self._metrics.get(pref)
            if m and pref not in exclude and m.cooldown_until < now:
                if m.available_margin >= required_margin:
                    return pref

        # ── Instrument affinity ───────────────────────────────────────
        affinity_brokers: list[str] = []
        if symbol:
            segment = self._detect_segment(symbol)
            if segment in self._instrument_affinity:
                affinity_brokers = self._instrument_affinity[segment]

        # ── Score all available brokers ────────────────────────────────
        candidates: list[BrokerScore] = []
        for broker, m in self._metrics.items():
            if broker in exclude:
                continue
            if m.cooldown_until >= now:
                continue
            if m.available_margin < required_margin:
                continue

            score = m.composite_score
            # Affinity bonus (+10 if broker is in affinity list)
            if affinity_brokers and broker in affinity_brokers:
                score += 10

            candidates.append(BrokerScore(
                broker=broker,
                score=score,
                is_available=True,
            ))

        if not candidates:
            logger.warning("No available brokers (all excluded, in cooldown, or insufficient margin)")
            return None

        candidates.sort(key=lambda c: c.score, reverse=True)
        selected = candidates[0].broker
        logger.debug("Selected broker %s (score=%.1f) from %d candidates", selected, candidates[0].score, len(candidates))
        return selected

    def select_fallback(self, failed_broker: str, **kwargs) -> str | None:
        """Select a fallback broker after the primary failed."""
        exclude = kwargs.pop("exclude", set())
        exclude.add(failed_broker)
        return self.select(exclude=exclude, **kwargs)

    # ── Scoring ───────────────────────────────────────────────────────

    def _recompute_score(self, broker: str) -> None:
        """Recompute the composite score for a broker."""
        m = self._metrics.get(broker)
        if m is None:
            return

        w = self._weights

        # Latency score: 100 at 0ms, 0 at 1000ms
        latency_s = max(0, 100 - m.latency_p50 / 10)

        # Fill rate score: direct percentage
        fill_s = m.fill_rate * 100

        # Slippage score: 100 at 0 BPS, 0 at 50 BPS
        slippage_s = max(0, 100 - m.avg_slippage_bps * 2)

        # Error rate score: 100 at 0%, 0 at 10%
        error_s = max(0, 100 - m.error_rate * 1000)

        # Cost score: 100 at factor 1.0, 0 at factor 2.0
        cost_s = max(0, 100 - (m.cost_factor - 1.0) * 100)

        # Margin score: 100 if > 1Cr, scales down
        margin_s = min(100, m.available_margin / 100_000) if m.available_margin < float("inf") else 100

        m.composite_score = (
            w.latency * latency_s +
            w.fill_rate * fill_s +
            w.slippage * slippage_s +
            w.error_rate * error_s +
            w.cost * cost_s +
            w.margin * margin_s
        )

    def get_scores(self) -> list[BrokerScore]:
        """Get current scores for all brokers (for monitoring/dashboard)."""
        now = time.time()
        results = []
        for broker, m in self._metrics.items():
            w = self._weights
            latency_s = max(0, 100 - m.latency_p50 / 10)
            fill_s = m.fill_rate * 100
            slippage_s = max(0, 100 - m.avg_slippage_bps * 2)
            error_s = max(0, 100 - m.error_rate * 1000)
            cost_s = max(0, 100 - (m.cost_factor - 1.0) * 100)
            margin_s = min(100, m.available_margin / 100_000) if m.available_margin < float("inf") else 100

            results.append(BrokerScore(
                broker=broker,
                score=m.composite_score,
                latency_score=round(latency_s, 1),
                fill_rate_score=round(fill_s, 1),
                slippage_score=round(slippage_s, 1),
                error_rate_score=round(error_s, 1),
                cost_score=round(cost_s, 1),
                margin_score=round(margin_s, 1),
                is_available=m.cooldown_until < now,
                reason="cooldown" if m.cooldown_until >= now else "",
            ))
        return results

    # ── Helpers ────────────────────────────────────────────────────────

    @staticmethod
    def _detect_segment(symbol: str) -> str:
        """Detect instrument segment from symbol name."""
        sym_upper = symbol.upper()
        if "FUT" in sym_upper or "OPT" in sym_upper or "CE" in sym_upper or "PE" in sym_upper:
            return "FNO"
        if "CDS" in sym_upper or "USD" in sym_upper:
            return "CDS"
        if "MCX" in sym_upper or "CRUDE" in sym_upper or "GOLD" in sym_upper:
            return "MCX"
        return "EQ"

    def update_score(self, broker: str, latency_ms: float, error_rate: float, cost_factor: float = 1.0) -> None:
        """Legacy API: update broker metrics directly."""
        self.register(broker)
        m = self._metrics[broker]
        m.latency_p50 = latency_ms
        m.error_rate = error_rate
        m.cost_factor = cost_factor
        self._recompute_score(broker)
