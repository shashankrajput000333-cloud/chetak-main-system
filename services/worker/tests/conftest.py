"""Shared fixtures for worker tests."""

import pytest


@pytest.fixture
def celery_config():
    return {"broker_url": "memory://", "result_backend": "cache+memory://"}
