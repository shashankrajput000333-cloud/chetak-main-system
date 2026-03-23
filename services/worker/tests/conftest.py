"""Shared fixtures for worker tests.

Stubs out celery at module-import time so task modules can be imported
without a running broker. This runs before any test collection.
"""
from __future__ import annotations

import sys
from types import ModuleType
from unittest.mock import MagicMock

import pytest

# ---------------------------------------------------------------------------
# Celery stubs — must happen before any `from src.tasks.*` import
# ---------------------------------------------------------------------------
_CELERY_MODULES = [
    "celery",
    "celery.schedules",
    "celery.signals",
    "celery.app.task",
    "celery.utils.log",
]

for _mod_name in _CELERY_MODULES:
    if _mod_name not in sys.modules:
        _fake = ModuleType(_mod_name)
        if _mod_name == "celery":

            class _FakeTask:
                """Minimal Task stub so BaseTaskWithRetry can inherit."""
                abstract = True
                autoretry_for = ()
                retry_backoff = False
                max_retries = 3

                def __init_subclass__(cls, **kw):
                    super().__init_subclass__(**kw)

            def _passthrough_task(*args, **kwargs):
                """Decorator that preserves the original function."""
                def decorator(fn):
                    fn.delay = MagicMock()
                    fn.apply_async = MagicMock()
                    fn.s = MagicMock()
                    return fn
                if args and callable(args[0]):
                    return decorator(args[0])
                return decorator

            _celery_instance = MagicMock()
            _celery_instance.task = _passthrough_task

            _fake.Celery = MagicMock(return_value=_celery_instance)
            _fake.Task = _FakeTask
            _fake.group = MagicMock()  # used by ml_tasks.py
        elif _mod_name == "celery.schedules":
            _fake.crontab = MagicMock()
        elif _mod_name == "celery.signals":
            def _passthrough_connect(fn=None, **_kw):
                """Signal.connect() passthrough — preserves the original function."""
                if fn is not None:
                    return fn
                return lambda f: f

            _fake.worker_ready = MagicMock()
            _fake.worker_shutdown = MagicMock()
            _fake.worker_process_shutdown = MagicMock()
            # Task lifecycle signals — passthrough so decorated handlers
            # remain callable in tests (e.g. test_task_recorder.py).
            _fake.task_failure = MagicMock()
            _fake.task_failure.connect = _passthrough_connect
            _fake.task_postrun = MagicMock()
            _fake.task_postrun.connect = _passthrough_connect
            _fake.task_revoked = MagicMock()
            _fake.task_revoked.connect = _passthrough_connect
        sys.modules[_mod_name] = _fake


@pytest.fixture
def celery_config():
    return {"broker_url": "memory://", "result_backend": "cache+memory://"}
