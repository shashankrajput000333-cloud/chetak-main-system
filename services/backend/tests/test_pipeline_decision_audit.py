"""Tests for BE-2: pipeline-status + decision-audit endpoints.

Covers:
  - GET /api/v1/system/pipeline-status (task execution records from Redis)
  - GET /api/v1/analytics/decision-audit/{order_id} (order decision context)
  - SystemServiceImpl.get_pipeline_status (unit)
  - AnalyticsServiceImpl.get_decision_audit (unit)
"""
from __future__ import annotations

import orjson
import pytest

from src.repositories.base import FillRecord, OrderRecord
from src.services.impl.analytics_service import AnalyticsServiceImpl
from src.services.impl.system_service import SystemServiceImpl

# ---------------------------------------------------------------------------
# Fake infrastructure for unit tests
# ---------------------------------------------------------------------------


class FakeRedisReader:
    """Minimal RedisReader that supports lrange for pipeline status tests."""

    def __init__(self, data: dict[str, list[str]] | None = None) -> None:
        self._list_data: dict[str, list[str]] = data or {}
        self._str_data: dict[str, str] = {}

    async def get(self, db: int, key: str) -> str | None:
        return self._str_data.get(f"{db}:{key}")

    async def hgetall(self, db: int, key: str) -> dict[str, str]:
        return {}

    async def scan_keys(self, db: int, pattern: str) -> list[str]:
        return []

    async def lrange(self, db: int, key: str, start: int, stop: int) -> list[str]:
        full_key = f"{db}:{key}"
        items = self._list_data.get(full_key, [])
        # Redis lrange semantics: -1 means last element
        if stop == -1:
            return items[start:]
        return items[start : stop + 1]

    async def smembers(self, db: int, key: str) -> set[str]:
        return set()


class FakeOrderRepo:
    """In-memory order repository for decision audit tests."""

    def __init__(self, orders: dict[str, OrderRecord] | None = None) -> None:
        self._store = orders or {}

    async def get_by_id(self, order_id: str) -> OrderRecord | None:
        return self._store.get(order_id)

    async def list_orders(self, **kwargs: object) -> list[OrderRecord]:
        return list(self._store.values())

    async def insert(self, order: OrderRecord) -> None:
        self._store[order.order_id] = order

    async def update_status(self, order_id: str, status: str) -> None:
        pass

    async def get_by_ids(self, order_ids: list[str]) -> list[OrderRecord]:
        return [self._store[oid] for oid in order_ids if oid in self._store]

    async def count_active_by_symbol(self, symbol: str) -> int:
        return 0


class FakeFillRepo:
    """In-memory fill repository for decision audit tests."""

    def __init__(self, fills: list[FillRecord] | None = None) -> None:
        self._store = fills or []

    async def get_by_order_id(self, order_id: str) -> list[FillRecord]:
        return [f for f in self._store if f.order_id == order_id]

    async def get_by_order_ids(self, order_ids: list[str]) -> dict[str, list[FillRecord]]:
        result: dict[str, list[FillRecord]] = {oid: [] for oid in order_ids}
        for f in self._store:
            if f.order_id in result:
                result[f.order_id].append(f)
        return result

    async def list_recent(self, limit: int = 50) -> list[FillRecord]:
        return self._store[:limit]

    async def insert(self, dto: FillRecord) -> int:
        self._store.append(dto)
        return len(self._store)


class FakeTradeLogRepo:
    async def list_trades(self, **kwargs: object) -> list:
        return []

    async def aggregate_monthly_pnl(self) -> list:
        return []

    async def aggregate_by_strategy(self) -> list:
        return []


# ---------------------------------------------------------------------------
# Unit tests: SystemServiceImpl.get_pipeline_status
# ---------------------------------------------------------------------------


class TestPipelineStatusService:
    @pytest.mark.asyncio
    async def test_empty_date_returns_empty(self) -> None:
        """No records for a date returns empty tasks list."""
        svc = SystemServiceImpl(redis_reader=FakeRedisReader())
        result = await svc.get_pipeline_status("2026-03-24")

        assert result["date"] == "2026-03-24"
        assert result["tasks"] == []
        assert result["summary"]["total"] == 0

    @pytest.mark.asyncio
    async def test_returns_task_records(self) -> None:
        """Task records are deserialized from Redis list."""
        records = [
            orjson.dumps({
                "task_name": "worker.sync_instruments",
                "task_id": "abc-123",
                "status": "completed",
                "timestamp_ms": 1711252200000,
                "duration_ms": 3400,
                "result_summary": {"symbols": 52341},
                "error": None,
                "skip_reason": None,
            }).decode(),
            orjson.dumps({
                "task_name": "worker.health_check",
                "task_id": "def-456",
                "status": "failed",
                "timestamp_ms": 1711253000000,
                "duration_ms": 100,
                "result_summary": {},
                "error": "Connection refused",
                "skip_reason": None,
            }).decode(),
        ]

        reader = FakeRedisReader({"3:pipeline:tasks:2026-03-24": records})
        svc = SystemServiceImpl(redis_reader=reader)
        result = await svc.get_pipeline_status("2026-03-24")

        assert result["date"] == "2026-03-24"
        assert len(result["tasks"]) == 2
        assert result["tasks"][0]["task_name"] == "worker.sync_instruments"
        assert result["tasks"][0]["status"] == "completed"
        assert result["tasks"][1]["status"] == "failed"
        assert result["tasks"][1]["error"] == "Connection refused"

    @pytest.mark.asyncio
    async def test_summary_counts(self) -> None:
        """Summary correctly aggregates by status."""

        def _rec(name: str, tid: str, status: str, **kw: object) -> str:
            d = {
                "task_name": name, "task_id": tid, "status": status,
                "timestamp_ms": 0, "duration_ms": 0,
                "result_summary": {}, "error": None, "skip_reason": None,
            }
            d.update(kw)
            return orjson.dumps(d).decode()

        records = [
            _rec("a", "1", "completed"),
            _rec("b", "2", "completed"),
            _rec("c", "3", "failed", error="err"),
            _rec("d", "4", "skipped", skip_reason="holiday"),
            _rec("e", "5", "revoked"),
        ]

        reader = FakeRedisReader({"3:pipeline:tasks:2026-03-24": records})
        svc = SystemServiceImpl(redis_reader=reader)
        result = await svc.get_pipeline_status("2026-03-24")

        assert result["summary"]["total"] == 5
        assert result["summary"]["completed"] == 2
        assert result["summary"]["failed"] == 1
        assert result["summary"]["skipped"] == 1
        assert result["summary"]["revoked"] == 1

    @pytest.mark.asyncio
    async def test_no_redis_returns_empty(self) -> None:
        """When Redis is unavailable, returns empty result."""
        svc = SystemServiceImpl(redis_reader=None)
        result = await svc.get_pipeline_status("2026-03-24")

        assert result["tasks"] == []
        assert result["summary"]["total"] == 0

    @pytest.mark.asyncio
    async def test_malformed_record_skipped(self) -> None:
        """Unparseable JSON records are skipped gracefully."""
        ok_record = orjson.dumps({
            "task_name": "ok", "task_id": "1", "status": "completed",
            "timestamp_ms": 0, "duration_ms": 0,
            "result_summary": {}, "error": None, "skip_reason": None,
        }).decode()
        records = ["not valid json", ok_record]

        reader = FakeRedisReader({"3:pipeline:tasks:2026-03-24": records})
        svc = SystemServiceImpl(redis_reader=reader)
        result = await svc.get_pipeline_status("2026-03-24")

        assert len(result["tasks"]) == 1
        assert result["tasks"][0]["task_name"] == "ok"


# ---------------------------------------------------------------------------
# Unit tests: AnalyticsServiceImpl.get_decision_audit
# ---------------------------------------------------------------------------


class TestDecisionAuditService:
    @pytest.mark.asyncio
    async def test_order_not_found_raises(self) -> None:
        """Missing order raises NotFoundError."""
        from src.core.error_handling import NotFoundError

        svc = AnalyticsServiceImpl(
            trade_log_repo=FakeTradeLogRepo(),
            order_repo=FakeOrderRepo(),
            fill_repo=FakeFillRepo(),
        )
        with pytest.raises(NotFoundError):
            await svc.get_decision_audit("nonexistent-order")

    @pytest.mark.asyncio
    async def test_no_order_repo_raises(self) -> None:
        """When order_repo is None, raises NotFoundError."""
        from src.core.error_handling import NotFoundError

        svc = AnalyticsServiceImpl(
            trade_log_repo=FakeTradeLogRepo(),
            order_repo=None,
        )
        with pytest.raises(NotFoundError):
            await svc.get_decision_audit("any-order")

    @pytest.mark.asyncio
    async def test_returns_basic_order_context(self) -> None:
        """Returns order fields even without metadata."""
        order = OrderRecord(
            order_id="ord-001",
            symbol="NSE:RELIANCE",
            side="buy",
            quantity=10,
            price_paisa=250000,
            strategy_id="fibonacci_retracement",
            created_at=1711252200000,
        )
        svc = AnalyticsServiceImpl(
            trade_log_repo=FakeTradeLogRepo(),
            order_repo=FakeOrderRepo({"ord-001": order}),
            fill_repo=FakeFillRepo(),
        )

        result = await svc.get_decision_audit("ord-001")

        assert result["order_id"] == "ord-001"
        assert result["symbol"] == "NSE:RELIANCE"
        assert result["action"] == "BUY"
        assert result["strategy_id"] == "fibonacci_retracement"
        assert result["timestamp_ms"] == 1711252200000

    @pytest.mark.asyncio
    async def test_enriched_with_fills(self) -> None:
        """Decision audit includes fill data when available."""
        order = OrderRecord(
            order_id="ord-002",
            symbol="NSE:TCS",
            side="sell",
            quantity=5,
            price_paisa=380000,
            strategy_id="ema_crossover",
        )
        fills = [
            FillRecord(
                fill_id="fill-001",
                order_id="ord-002",
                symbol="NSE:TCS",
                side="sell",
                quantity=3,
                price_paisa=380100,
            ),
            FillRecord(
                fill_id="fill-002",
                order_id="ord-002",
                symbol="NSE:TCS",
                side="sell",
                quantity=2,
                price_paisa=379900,
            ),
        ]
        svc = AnalyticsServiceImpl(
            trade_log_repo=FakeTradeLogRepo(),
            order_repo=FakeOrderRepo({"ord-002": order}),
            fill_repo=FakeFillRepo(fills),
        )

        result = await svc.get_decision_audit("ord-002")

        assert len(result["fills"]) == 2
        assert result["fills"][0]["fill_id"] == "fill-001"
        assert result["fills"][0]["quantity"] == 3
        assert result["fills"][1]["fill_id"] == "fill-002"

    @pytest.mark.asyncio
    async def test_no_fill_repo_returns_empty_fills(self) -> None:
        """When fill_repo is None, fills list is empty."""
        order = OrderRecord(
            order_id="ord-003",
            symbol="NSE:INFY",
            side="buy",
            quantity=1,
            price_paisa=150000,
        )
        svc = AnalyticsServiceImpl(
            trade_log_repo=FakeTradeLogRepo(),
            order_repo=FakeOrderRepo({"ord-003": order}),
            fill_repo=None,
        )

        result = await svc.get_decision_audit("ord-003")

        assert result["fills"] == []
        assert result["order_id"] == "ord-003"


# ---------------------------------------------------------------------------
# HTTP endpoint tests (via ASGI test client)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_pipeline_status_endpoint_default_date(http_client) -> None:
    """GET /system/pipeline-status without date param returns today."""
    resp = await http_client.get("/api/v1/system/pipeline-status")
    assert resp.status_code == 200
    data = resp.json()
    assert "date" in data
    assert "tasks" in data
    assert "summary" in data
    assert data["summary"]["total"] == 0


@pytest.mark.asyncio
async def test_pipeline_status_endpoint_specific_date(http_client) -> None:
    """GET /system/pipeline-status?date=2026-03-24 returns empty for test env."""
    resp = await http_client.get("/api/v1/system/pipeline-status?date=2026-03-24")
    assert resp.status_code == 200
    data = resp.json()
    assert data["date"] == "2026-03-24"
    assert data["tasks"] == []


@pytest.mark.asyncio
async def test_pipeline_status_invalid_date(http_client) -> None:
    """GET /system/pipeline-status?date=bad returns 422."""
    resp = await http_client.get("/api/v1/system/pipeline-status?date=not-a-date")
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_decision_audit_not_found(http_client) -> None:
    """GET /analytics/decision-audit/missing returns 404."""
    resp = await http_client.get("/api/v1/analytics/decision-audit/nonexistent")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_decision_audit_found(http_client, order_repo) -> None:
    """GET /analytics/decision-audit/{id} returns order context."""
    from src.repositories.base import OrderRecord

    await order_repo.insert(OrderRecord(
        order_id="test-ord-1",
        symbol="NSE:RELIANCE",
        side="buy",
        quantity=10,
        price_paisa=250000,
        strategy_id="ema_crossover",
        created_at=1711252200000,
    ))

    resp = await http_client.get("/api/v1/analytics/decision-audit/test-ord-1")
    assert resp.status_code == 200
    data = resp.json()
    assert data["order_id"] == "test-ord-1"
    assert data["symbol"] == "NSE:RELIANCE"
    assert data["action"] == "BUY"
    assert data["strategy_id"] == "ema_crossover"


@pytest.mark.asyncio
async def test_decision_audit_with_fills(http_client, order_repo, fill_repo) -> None:
    """Decision audit endpoint includes fill data."""
    from src.repositories.base import FillRecord, OrderRecord

    await order_repo.insert(OrderRecord(
        order_id="test-ord-2",
        symbol="NSE:TCS",
        side="sell",
        quantity=5,
        price_paisa=380000,
        strategy_id="fibonacci_retracement",
    ))
    await fill_repo.insert(FillRecord(
        fill_id="test-fill-1",
        order_id="test-ord-2",
        symbol="NSE:TCS",
        side="sell",
        quantity=5,
        price_paisa=380100,
    ))

    resp = await http_client.get("/api/v1/analytics/decision-audit/test-ord-2")
    assert resp.status_code == 200
    data = resp.json()
    assert data["order_id"] == "test-ord-2"
    assert len(data["fills"]) == 1
    assert data["fills"][0]["fill_id"] == "test-fill-1"
