"""Prometheus metrics for the Feed Processor (Pod 4).

All metrics follow the naming convention ``feed_<component>_<metric>``.
Labels are kept minimal to avoid cardinality explosion.

Metric groups:
    feed_ticks_*        – per-broker tick counters & latency
    feed_grpc_*         – gRPC streaming stats
    feed_redis_*        – Redis writer stats
    feed_kafka_*        – Kafka producer stats
    feed_sequence_*     – Sequence gap detection
    feed_shutdown_*     – Graceful shutdown tracking
    feed_broker_*       – Per-broker connection health
"""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram, Info

# ── Application info ───────────────────────────────────────────────────────

FEED_INFO = Info("feed_processor", "Feed processor build information")

# ── Tick processing ────────────────────────────────────────────────────────

TICKS_RECEIVED = Counter(
    "feed_ticks_received_total",
    "Total ticks received from broker WebSocket",
    ["broker"],
)

TICKS_PROCESSED = Counter(
    "feed_ticks_processed_total",
    "Total ticks successfully dispatched to all 3 paths",
    ["broker"],
)

TICKS_DROPPED = Counter(
    "feed_ticks_dropped_total",
    "Ticks dropped due to backpressure or errors",
    ["broker", "reason"],
)

TICK_LATENCY = Histogram(
    "feed_tick_processing_seconds",
    "End-to-end tick processing latency (receive -> all dispatches done)",
    ["broker"],
    buckets=(0.0001, 0.0002, 0.0005, 0.001, 0.002, 0.005, 0.01, 0.05),
)

# ── gRPC streaming ─────────────────────────────────────────────────────────

GRPC_SUBSCRIBERS = Gauge(
    "feed_grpc_subscribers",
    "Currently connected gRPC StreamTicks clients",
)

GRPC_TICKS_SENT = Counter(
    "feed_grpc_ticks_sent_total",
    "Ticks broadcast via gRPC to Strategy Engine",
)

GRPC_BACKPRESSURE = Counter(
    "feed_grpc_backpressure_total",
    "gRPC subscriber queues that were full (tick dropped for that subscriber)",
)

# ── Redis writer ───────────────────────────────────────────────────────────

REDIS_QUEUE_SIZE = Gauge(
    "feed_redis_queue_size",
    "Items waiting in Redis write queue",
)

REDIS_WRITES = Counter(
    "feed_redis_writes_total",
    "Successful Redis XADD pipeline executions",
)

REDIS_WRITE_ERRORS = Counter(
    "feed_redis_write_errors_total",
    "Redis pipeline execution failures",
)

REDIS_BACKPRESSURE = Counter(
    "feed_redis_backpressure_total",
    "Ticks dropped because Redis queue was full",
)

REDIS_BATCH_SIZE = Histogram(
    "feed_redis_batch_size",
    "Items per Redis pipeline batch",
    buckets=(1, 5, 10, 20, 50, 100),
)

# ── Kafka producer ─────────────────────────────────────────────────────────

KAFKA_QUEUE_SIZE = Gauge(
    "feed_kafka_queue_size",
    "Items waiting in Kafka send buffer",
)

KAFKA_SENDS = Counter(
    "feed_kafka_sends_total",
    "Ticks sent to Kafka topic",
)

KAFKA_SEND_ERRORS = Counter(
    "feed_kafka_send_errors_total",
    "Kafka send failures",
)

KAFKA_BACKPRESSURE = Counter(
    "feed_kafka_backpressure_total",
    "Ticks dropped because Kafka buffer was full",
)

# ── Sequence gap detection (P0 fix) ───────────────────────────────────────

GAPS_DETECTED = Counter(
    "feed_sequence_gaps_detected_total",
    "Forward sequence gaps (missing ticks)",
)

LARGE_GAPS = Counter(
    "feed_sequence_large_gaps_total",
    "Gaps larger than 10 ticks (triggers Kafka recovery)",
)

OUT_OF_ORDER_TICKS = Counter(
    "feed_sequence_out_of_order_total",
    "Backward sequence numbers (duplicate/reordered)",
)

DUPLICATE_TICKS = Counter(
    "feed_sequence_duplicate_total",
    "Ticks skipped because seq <= last processed seq",
)

GAP_RECOVERY_REQUESTS = Counter(
    "feed_gap_recovery_requests_total",
    "Gap recovery tasks started",
)

GAP_RECOVERY_FAILURES = Counter(
    "feed_gap_recovery_failures_total",
    "Gap recovery tasks that failed",
)

# ── Tick validation ────────────────────────────────────────────────────────

TICKS_REJECTED = Counter(
    "feed_ticks_rejected_total",
    "Ticks rejected by sanity validation",
    ["reason"],
)

# ── DLQ ────────────────────────────────────────────────────────────────────

DLQ_WRITES = Counter(
    "feed_dlq_writes_total",
    "Ticks written to dead-letter queue",
)

UNKNOWN_SYMBOL_ERRORS = Counter(
    "feed_unknown_symbol_errors_total",
    "Decode failures due to unregistered symbol ID",
)

# ── Broker connection health ───────────────────────────────────────────────

BROKER_CONNECTED = Gauge(
    "feed_broker_connected",
    "1 if broker WebSocket is connected, 0 otherwise",
    ["broker"],
)

BROKER_RECONNECTS = Counter(
    "feed_broker_reconnects_total",
    "Number of WebSocket reconnection attempts",
    ["broker"],
)

BROKER_ERRORS = Counter(
    "feed_broker_errors_total",
    "Errors from broker SDK callbacks",
    ["broker", "error_type"],
)

BROKER_STALENESS_RECONNECTS = Counter(
    "feed_broker_staleness_reconnects_total",
    "Forced reconnections triggered by tick staleness watchdog",
    ["broker"],
)

# ── Graceful shutdown ──────────────────────────────────────────────────────

SHUTDOWN_DATA_LOSS = Counter(
    "feed_shutdown_data_loss_total",
    "Items potentially lost during shutdown drain timeout",
    ["component"],
)

SHUTDOWN_ERRORS = Counter(
    "feed_shutdown_errors_total",
    "Errors encountered during graceful shutdown",
)

CRITICAL_ALERTS = Counter(
    "feed_critical_alerts_total",
    "Critical alerts sent to on-call team",
    ["alert_type"],
)
