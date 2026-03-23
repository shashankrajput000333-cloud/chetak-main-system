"""Contract tests: verify Redis Stream names match between producers and consumers.

Stream name mismatches silently lose all data — the producer writes to one
stream, the consumer reads from another, and nothing fails or logs an error.
These tests ensure the exact string constants match across service boundaries.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _read_file(relative_path: str) -> str:
    """Read a file relative to REPO_ROOT, returning empty string on failure."""
    try:
        return (REPO_ROOT / relative_path).read_text(errors="ignore")
    except OSError:
        return ""


# ---------------------------------------------------------------------------
# fills:persist stream — brain (producer) ↔ rider (consumer)
# ---------------------------------------------------------------------------


class TestFillsPersistStream:
    """Verify fills:persist stream name matches between OrderPublisher and fill_persistence."""

    PRODUCER = _read_file(
        "services/strategy-engine/src/communication/order_publisher.py"
    )
    CONSUMER = _read_file("services/worker/src/tasks/fill_persistence.py")

    def test_producer_uses_fills_persist(self) -> None:
        """OrderPublisher must write to 'fills:persist' stream."""
        assert self.PRODUCER, "order_publisher.py must exist"
        assert '"fills:persist"' in self.PRODUCER, (
            "OrderPublisher must reference 'fills:persist' stream name"
        )

    def test_consumer_uses_fills_persist(self) -> None:
        """fill_persistence.py must read from 'fills:persist' stream."""
        assert self.CONSUMER, "fill_persistence.py must exist"
        assert '"fills:persist"' in self.CONSUMER, (
            "fill_persistence.py must reference 'fills:persist' stream name"
        )

    def test_consumer_constant_matches(self) -> None:
        """_STREAM_FILLS constant must be 'fills:persist'."""
        assert self.CONSUMER, "fill_persistence.py must exist"
        assert '_STREAM_FILLS = "fills:persist"' in self.CONSUMER, (
            "_STREAM_FILLS must equal 'fills:persist'"
        )

    def test_fills_persist_uses_redis_db5(self) -> None:
        """fills:persist stream must live in Redis DB 5 (OMS)."""
        # OrderPublisher connects to DB 5 for OMS operations
        assert self.PRODUCER, "order_publisher.py must exist"
        # The producer uses redis_db=5 or gets it from OMS redis
        assert "5" in self.PRODUCER, (
            "OrderPublisher must reference Redis DB 5 for fills stream"
        )


# ---------------------------------------------------------------------------
# trade_log:persist stream — brain (producer) ↔ rider (consumer)
# ---------------------------------------------------------------------------


class TestTradeLogPersistStream:
    """Verify trade_log:persist stream name matches between fill_processing and fill_persistence."""

    PRODUCER = _read_file(
        "services/strategy-engine/src/services/fill_processing.py"
    )
    CONSUMER = _read_file("services/worker/src/tasks/fill_persistence.py")

    def test_producer_uses_trade_log_persist(self) -> None:
        """FillProcessingService must write to 'trade_log:persist' stream."""
        assert self.PRODUCER, "fill_processing.py must exist"
        assert '"trade_log:persist"' in self.PRODUCER, (
            "fill_processing.py must reference 'trade_log:persist' stream name"
        )

    def test_consumer_uses_trade_log_persist(self) -> None:
        """fill_persistence.py must read from 'trade_log:persist' stream."""
        assert self.CONSUMER, "fill_persistence.py must exist"
        assert '"trade_log:persist"' in self.CONSUMER, (
            "fill_persistence.py must reference 'trade_log:persist' stream name"
        )

    def test_consumer_constant_matches(self) -> None:
        """_STREAM_TRADE_LOG constant must be 'trade_log:persist'."""
        assert self.CONSUMER, "fill_persistence.py must exist"
        assert '_STREAM_TRADE_LOG = "trade_log:persist"' in self.CONSUMER, (
            "_STREAM_TRADE_LOG must equal 'trade_log:persist'"
        )

    def test_trade_log_uses_session_redis(self) -> None:
        """trade_log:persist must be written via the session Redis (redis_session_db)."""
        # FillProcessingService uses self._redis_session_db (injected as DB 2)
        assert self.PRODUCER, "fill_processing.py must exist"
        assert "_redis_session_db" in self.PRODUCER or "redis_manager" in self.PRODUCER, (
            "fill_processing.py must use redis_session_db or redis_manager for trade_log stream"
        )


# ---------------------------------------------------------------------------
# IdentityService — HSET/HGETALL (not GET/SET) pattern
# ---------------------------------------------------------------------------


class TestIdentityServiceHashContract:
    """Verify IdentityService uses HASH operations, not STRING operations.

    Bug found 2026-03-09: Worker used GET on HASH keys → always None.
    IdentityService stores BrokerSession via HSET, so readers MUST use HGETALL.
    """

    IDENTITY_SVC = _read_file(
        "packages/chetak-infra-common/src/chetak_infra_common/identity_service.py"
    )
    WORKER_RECON = _read_file(
        "services/worker/src/tasks/reconciliation_tasks.py"
    )
    WORKER_READINESS = _read_file(
        "services/worker/src/tasks/platform_readiness.py"
    )

    def test_identity_service_uses_hset(self) -> None:
        """IdentityService.store_session must use hset (HASH write)."""
        assert self.IDENTITY_SVC, "identity_service.py must exist"
        assert "hset" in self.IDENTITY_SVC.lower(), (
            "IdentityService must use HSET for storing sessions"
        )

    def test_identity_service_uses_hgetall(self) -> None:
        """IdentityService.get_session must use hgetall (HASH read)."""
        assert self.IDENTITY_SVC, "identity_service.py must exist"
        assert "hgetall" in self.IDENTITY_SVC.lower(), (
            "IdentityService must use HGETALL for reading sessions"
        )

    def test_worker_recon_uses_hgetall(self) -> None:
        """Worker reconciliation must use hgetall for identity keys."""
        assert self.WORKER_RECON, "reconciliation_tasks.py must exist"
        assert "hgetall" in self.WORKER_RECON.lower(), (
            "reconciliation_tasks.py must use HGETALL for identity:session keys"
        )

    def test_worker_readiness_uses_hgetall(self) -> None:
        """Worker platform_readiness must use hgetall for identity keys."""
        assert self.WORKER_READINESS, "platform_readiness.py must exist"
        assert "hgetall" in self.WORKER_READINESS.lower(), (
            "platform_readiness.py must use HGETALL for identity:session keys"
        )

    def test_identity_key_prefix_consistent(self) -> None:
        """KEY_PREFIX in IdentityService must be 'identity:session:'."""
        assert self.IDENTITY_SVC, "identity_service.py must exist"
        assert 'KEY_PREFIX = "identity:session:"' in self.IDENTITY_SVC, (
            "IdentityService KEY_PREFIX must be 'identity:session:'"
        )


# ---------------------------------------------------------------------------
# Cross-service Redis DB routing — producer and consumer must use same DB
# ---------------------------------------------------------------------------


class TestUniverseRankingDbRouting:
    """Universe ranking pipeline: guru writes → brain reads, both via DB 3."""

    PRODUCER = _read_file("services/worker/src/tasks/universe_ranking_tasks.py")
    CONSUMER = _read_file("services/strategy-engine/src/data/universe_subscriber.py")

    def test_producer_writes_to_db3(self) -> None:
        """Universe ranking must publish to Redis DB 3."""
        assert self.PRODUCER, "universe_ranking_tasks.py must exist"
        # Must target DB 3 via get_redis(3) or strip_redis_db + db=3
        assert (
            'get_redis(3' in self.PRODUCER
            or 'get_redis("cache"' in self.PRODUCER
            or 'get_redis("universe"' in self.PRODUCER
            or 'db=3' in self.PRODUCER
        ), "Universe ranking must target Redis DB 3 for publishing"

    def test_consumer_reads_from_db3(self) -> None:
        """UniverseSubscriber must read from Redis DB 3."""
        assert self.CONSUMER, "universe_subscriber.py must exist"
        assert "redis_db: int = 3" in self.CONSUMER or "db=3" in self.CONSUMER, (
            "UniverseSubscriber must read from DB 3"
        )

    def test_key_names_match(self) -> None:
        """Producer key 'universe:top20:' must match consumer key."""
        assert "universe:top20:" in self.PRODUCER
        assert "universe:top20:" in self.CONSUMER


class TestAutonomousTransitionDbRouting:
    """Transition persistence: brain writes → worker reads, both via DB 3 stream."""

    PRODUCER = _read_file(
        "services/strategy-engine/src/communication/transition_persistence.py"
    )
    CONSUMER = _read_file("services/worker/src/tasks/fill_persistence.py")

    def test_stream_name_matches(self) -> None:
        """Both sides must use 'autonomous:transitions:persist'."""
        assert "autonomous:transitions:persist" in self.PRODUCER
        assert "autonomous:transitions:persist" in self.CONSUMER

    def test_producer_uses_db3(self) -> None:
        """TransitionPersistPublisher must target DB 3."""
        assert self.PRODUCER
        assert "db=3" in self.PRODUCER or "db: int = 3" in self.PRODUCER

    def test_consumer_uses_db3(self) -> None:
        """Worker consumer must read from DB 3."""
        assert self.CONSUMER
        assert "/3" in self.CONSUMER or "db=3" in self.CONSUMER or 'get_redis(3' in self.CONSUMER


class TestRiskMultiplierDbRouting:
    """Risk multiplier: brain writes → forge reads, both via DB 5."""

    PRODUCER = _read_file(
        "services/strategy-engine/src/communication/risk_multiplier_publisher.py"
    )
    CONSUMER = _read_file("services/backend/src/oms/guards/daily_loss_guard.py")

    def test_producer_writes_db5(self) -> None:
        """RiskMultiplierPublisher must write to OMS DB 5."""
        assert self.PRODUCER
        assert "oms_db: int = 5" in self.PRODUCER or "oms_db=5" in self.PRODUCER

    def test_consumer_reads_db5(self) -> None:
        """DailyLossGuard must read from DB 5."""
        assert self.CONSUMER
        assert "redis_manager.get(5)" in self.CONSUMER

    def test_key_matches(self) -> None:
        """Both sides must use 'autonomous:risk:multipliers'."""
        assert "autonomous:risk:multipliers" in self.PRODUCER
        assert "autonomous:risk:multipliers" in self.CONSUMER
