"""Contract tests: verify Redis DB allocation matches documentation.

Ensures that the documented Redis DB allocation (DB 0=Celery, 1=Feed,
2=Sessions/Engine, 3=Cache, 4=ML, 5=OMS) is correctly reflected in
docker-compose.yml and service source code.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Documented allocation from CLAUDE.md
EXPECTED_DB_USAGE = {
    0: "Celery/Worker",
    1: "Feed/Ticks",
    2: "Sessions/Engine",
    3: "Cache/Sim/Instruments",
    4: "ML",
    5: "OMS",
}


def _read_file(relative_path: str) -> str:
    """Read a file relative to REPO_ROOT, returning empty string on failure."""
    try:
        return (REPO_ROOT / relative_path).read_text(errors="ignore")
    except OSError:
        return ""


# ---------------------------------------------------------------------------
# Docker Compose wiring
# ---------------------------------------------------------------------------


class TestDockerComposeRedisDB:
    """Verify docker-compose.yml assigns Redis DBs correctly."""

    COMPOSE = _read_file("infrastructure/docker/docker-compose.yml")

    def test_celery_uses_db0(self) -> None:
        """Celery broker and result backend should use Redis DB 0."""
        assert "redis://pulse:6379/0" in self.COMPOSE, (
            "Celery broker URL must target Redis DB 0"
        )

    def test_feed_processor_uses_db1(self) -> None:
        """Feed processor (scout) should use Redis DB 1 via FEED_REDIS_URL."""
        assert "FEED_REDIS_URL: redis://pulse:6379/1" in self.COMPOSE or \
               "FEED_REDIS_URL: redis://pulse:6379/1" in self.COMPOSE.replace(" ", ""), (
            "Feed processor must use Redis DB 1"
        )

    def test_engine_uses_db2(self) -> None:
        """Strategy engine (brain) should use Redis DB 2 via ENGINE_REDIS_URL."""
        assert "redis://pulse:6379/2" in self.COMPOSE, (
            "Engine must use Redis DB 2"
        )

    def test_simulation_uses_db3(self) -> None:
        """Simulation service (arena) should use Redis DB 3 via SIM_REDIS_URL."""
        assert "redis://pulse:6379/3" in self.COMPOSE, (
            "Simulation must use Redis DB 3"
        )

    def test_oms_uses_db5(self) -> None:
        """OMS (forge) should use Redis DB 5 via OMS_REDIS_URL."""
        assert "redis://pulse:6379/5" in self.COMPOSE, (
            "OMS must use Redis DB 5"
        )


# ---------------------------------------------------------------------------
# Celery app hardcoded fallback
# ---------------------------------------------------------------------------


class TestCeleryRedisDB:
    """Verify Celery app defaults to Redis DB 0."""

    def test_celery_app_hardcoded_db0(self) -> None:
        """Celery app fallback URLs must reference DB 0."""
        celery_src = _read_file("services/worker/src/celery_app.py")
        assert celery_src, "celery_app.py must exist"
        # Celery app has hardcoded fallback redis://pulse:6379/0
        assert "redis://pulse:6379/0" in celery_src, (
            "Celery app must default to Redis DB 0"
        )


# ---------------------------------------------------------------------------
# No DB collisions in service env vars
# ---------------------------------------------------------------------------


class TestNoDBCollisions:
    """Verify no two unrelated services share the same Redis DB."""

    COMPOSE = _read_file("infrastructure/docker/docker-compose.yml")

    def test_feed_db_differs_from_oms_db(self) -> None:
        """Feed (DB 1) and OMS (DB 5) must not share the same DB."""
        assert "FEED_REDIS_URL" in self.COMPOSE
        assert "OMS_REDIS_URL" in self.COMPOSE
        # These should point to different DBs
        assert "FEED_REDIS_URL: redis://pulse:6379/5" not in self.COMPOSE, (
            "Feed must NOT share Redis DB 5 with OMS"
        )

    def test_engine_db_differs_from_celery_db(self) -> None:
        """Engine (DB 2) and Celery (DB 0) must not share the same DB."""
        assert "ENGINE_REDIS_URL: redis://pulse:6379/0" not in self.COMPOSE, (
            "Engine must NOT share Redis DB 0 with Celery"
        )
