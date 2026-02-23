"""Prometheus metrics for the Strategy Engine (Pod 6).

Naming: ``engine_<component>_<metric>``
"""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram, Info

# ── Application info ───────────────────────────────────────────────────────

ENGINE_INFO = Info("strategy_engine", "Strategy engine build information")

# ── Tick processing ────────────────────────────────────────────────────────

TICKS_RECEIVED = Counter(
    "engine_ticks_received_total", "Ticks consumed from gRPC stream"
)

TICK_EVAL_LATENCY = Histogram(
    "engine_tick_eval_seconds",
    "Time to evaluate all strategies for one tick",
    buckets=(0.00005, 0.0001, 0.0002, 0.0005, 0.001, 0.005, 0.01),
)

STRATEGY_EVAL_LATENCY = Histogram(
    "engine_strategy_eval_seconds",
    "Per-strategy evaluation latency for a single tick",
    ["strategy_id"],
    buckets=(0.00005, 0.0001, 0.0002, 0.0005, 0.001, 0.005, 0.01),
)

# ── Strategies ─────────────────────────────────────────────────────────────

ACTIVE_STRATEGIES = Gauge(
    "engine_active_strategies", "Currently active strategy instances"
)

STRATEGY_STATE = Gauge(
    "engine_strategy_state",
    "Strategy state (0=stopped,1=active,2=paused,3=error)",
    ["strategy_id"],
)

# ── Signals ────────────────────────────────────────────────────────────────

SIGNALS_GENERATED = Counter(
    "engine_signals_generated_total",
    "Signals produced by strategies",
    ["strategy_id", "signal_type"],
)

SIGNALS_REJECTED = Counter(
    "engine_signals_rejected_total",
    "Signals rejected by risk manager",
    ["strategy_id", "reason"],
)

# ── Orders ─────────────────────────────────────────────────────────────────

ORDERS_PUBLISHED = Counter(
    "engine_orders_published_total",
    "Orders sent to OMS (Pod 5)",
    ["strategy_id", "side"],
)

FILLS_RECEIVED = Counter(
    "engine_fills_received_total",
    "Fills received from OMS (Pod 5)",
    ["strategy_id"],
)

# ── Risk ───────────────────────────────────────────────────────────────────

RISK_CHECKS = Counter(
    "engine_risk_checks_total",
    "Pre-trade risk checks performed",
    ["check_name", "result"],
)

RISK_REJECTIONS = Counter(
    "engine_risk_rejections_total",
    "Orders rejected by pre-trade risk",
    ["strategy_id", "reason"],
)

DAILY_PNL = Gauge(
    "engine_daily_pnl",
    "Realised + unrealised P&L for today",
    ["strategy_id"],
)

DRAWDOWN = Gauge(
    "engine_drawdown_current",
    "Current drawdown from peak",
    ["strategy_id"],
)

EXPOSURE = Gauge(
    "engine_exposure_total",
    "Total market exposure (sum of abs position values)",
    ["strategy_id"],
)

KILL_SWITCH = Counter(
    "engine_kill_switch_activations_total",
    "Kill switch triggered",
    ["level"],
)

CIRCUIT_BREAKER = Gauge(
    "engine_circuit_breaker_state",
    "0=ok, 1=warning, 2=halted",
    ["strategy_id"],
)

# ── ML Inference ───────────────────────────────────────────────────────────

ML_INFERENCES = Counter(
    "engine_ml_inferences_total", "ML model predictions made"
)

ML_INFERENCE_LATENCY = Histogram(
    "engine_ml_inference_seconds",
    "ML model inference latency",
    buckets=(0.00005, 0.0001, 0.0005, 0.001, 0.005),
)

ML_MODEL_LOADED = Gauge(
    "engine_ml_model_loaded",
    "1 if ML model is loaded, 0 otherwise",
    ["model_name"],
)

ML_FEATURE_DRIFT = Gauge(
    "engine_ml_feature_drift_psi",
    "PSI drift score per feature (0=stable, >0.25=critical)",
    ["feature"],
)

ANOMALIES_DETECTED = Counter(
    "engine_anomalies_detected_total",
    "Feature vectors flagged as anomalous (Mahalanobis > threshold)",
)

# ── Positions ──────────────────────────────────────────────────────────────

OPEN_POSITIONS = Gauge(
    "engine_open_positions",
    "Number of open positions",
    ["strategy_id"],
)

# ── Queue backpressure ────────────────────────────────────────────────────

TICKS_DROPPED = Counter(
    "engine_ticks_dropped_total",
    "Ticks dropped due to full tick queue (backpressure)",
)

FILLS_DROPPED = Counter(
    "engine_fills_dropped_total",
    "Fills dropped due to full fill queue (backpressure)",
)

ACKS_DROPPED = Counter(
    "engine_acks_dropped_total",
    "Order acks dropped due to full ack queue (backpressure)",
)

FILLS_BACKPRESSURE = Counter(
    "engine_fills_backpressure_total",
    "Fill queue near capacity (backpressure events)",
)

ORDER_PUBLISH_FAILURES = Counter(
    "engine_order_publish_failures_total",
    "Orders that failed to publish (Redis down, etc.)",
    ["strategy_id", "reason"],
)

ORDER_RATE_LIMITED = Counter(
    "engine_orders_rate_limited_total",
    "Orders rejected by rate limiter",
    ["strategy_id"],
)

TICK_QUEUE_SIZE = Gauge(
    "engine_tick_queue_size",
    "Current tick queue depth",
)

FILL_QUEUE_SIZE = Gauge(
    "engine_fill_queue_size",
    "Current fill queue depth",
)
