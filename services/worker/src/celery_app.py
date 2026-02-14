"""Celery application configuration -- Pod 7."""

from celery import Celery
from celery.signals import worker_ready, worker_shutdown

from . import metrics as _metrics  # noqa: F401 - register Prometheus collectors
from .config import WorkerConfig
from .metrics_server import start_metrics_server, stop_metrics_server

app = Celery(
    "chetak-worker",
    broker="redis://redis:6379/0",
    backend="redis://redis:6379/0",
)

app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)

app.autodiscover_tasks(["src.tasks"])


@worker_ready.connect
def _on_worker_ready(**_kwargs) -> None:
    config = WorkerConfig()
    start_metrics_server(config.metrics_port)


@worker_shutdown.connect
def _on_worker_shutdown(**_kwargs) -> None:
    stop_metrics_server()
