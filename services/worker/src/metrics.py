"""Worker Prometheus metrics.

Celery uses prefork pool — each worker process has its own metric state.
Gauge metrics must specify ``multiprocess_mode`` so the metrics HTTP server
(running in the main process) can aggregate across all forked workers.
Counter and Histogram aggregate automatically via shared mmap files.
"""

from prometheus_client import Counter, Gauge, Histogram

TICKS_WRITTEN = Counter("worker_ticks_written_total", "Ticks written to TimescaleDB")
BATCH_SIZE = Histogram(
    "worker_batch_size",
    "Batch size per flush",
    buckets=[100, 500, 1000, 2500, 5000],
)
TASKS_COMPLETED = Counter(
    "worker_tasks_completed_total",
    "Celery tasks completed",
    ["task_name"],
)
TASKS_FAILED = Counter(
    "worker_tasks_failed_total",
    "Celery tasks failed",
    ["task_name"],
)
ML_TRAINING_DURATION = Histogram(
    "worker_ml_training_seconds",
    "ML model training duration",
    ["symbol"],
)
ML_MODELS_PUBLISHED = Counter(
    "worker_ml_models_published_total",
    "Models published to Redis",
    ["symbol", "model_type"],
)
ACTIVE_TASKS = Gauge(
    "worker_active_tasks",
    "Currently running tasks",
    multiprocess_mode="livesum",
)
