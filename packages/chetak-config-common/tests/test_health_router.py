"""Tests for create_health_router."""

from fastapi.testclient import TestClient

from chetak_config_common.health import create_health_router


def test_health_always_ok() -> None:
    """GET /health returns 200."""
    app = create_health_router("test-service", 4)
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "alive"
    assert r.json()["service"] == "test-service"
    assert r.json()["pod"] == 4


def test_ready_no_fn_always_ok() -> None:
    """GET /ready returns 200 when ready_fn is None."""
    app = create_health_router("test-service", 4)
    client = TestClient(app)
    r = client.get("/ready")
    assert r.status_code == 200
    assert r.text == "ready"


def test_ready_with_fn() -> None:
    """GET /ready delegates to ready_fn."""
    app = create_health_router("test-service", 4, ready_fn=lambda: True)
    client = TestClient(app)
    r = client.get("/ready")
    assert r.status_code == 200

    app_not_ready = create_health_router("test-service", 4, ready_fn=lambda: False)
    client_not = TestClient(app_not_ready)
    r_not = client_not.get("/ready")
    assert r_not.status_code == 503
    assert r_not.text == "not ready"


def test_metrics_returns_prometheus() -> None:
    """GET /metrics returns Prometheus format."""
    app = create_health_router("test-service", 4)
    client = TestClient(app)
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "text/plain" in r.headers.get("content-type", "")
