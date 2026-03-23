"""Tests for /api/v1/autonomous endpoints.

Routes: /training-status, /battle-plan, /report-card, /learning-log, /models, /real-money/toggle
Verifies DI-based Redis + DB reads with mocked dependencies.
"""
from __future__ import annotations

import json
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

# ── Fixtures ────────────────────────────────────────────────────────


class MockRedisReader:
    """Mock RedisReaderAdapter for testing — routes calls by (db, key)."""

    def __init__(self) -> None:
        self.get = AsyncMock(return_value=None)
        self.hgetall = AsyncMock(return_value={})
        self.scan_keys = AsyncMock(return_value=[])
        self.lrange = AsyncMock(return_value=[])
        self.smembers = AsyncMock(return_value=set())


class MockRedisWriter:
    """Mock RedisWriterAdapter for testing."""

    def __init__(self) -> None:
        self.set = AsyncMock()
        self.publish = AsyncMock()
        self.delete = AsyncMock()


@pytest.fixture
def mock_reader():
    return MockRedisReader()


@pytest.fixture
def mock_writer():
    return MockRedisWriter()


@pytest.fixture
def mock_pool():
    """Create mock asyncpg pool with fetch/fetchrow helpers."""
    pool = MagicMock()
    pool.fetch = AsyncMock(return_value=[])
    pool.fetchrow = AsyncMock(return_value=None)
    return pool


@pytest.fixture
def app_with_mocks(mock_reader, mock_writer, mock_pool):
    """Create FastAPI app with DI overrides for Redis + DB + auth."""
    from src.api.deps import get_db_pool_optional, get_redis_reader, get_redis_writer
    from src.core.auth import get_current_user
    from src.main import app

    app.dependency_overrides[get_current_user] = lambda: {
        "username": "admin",
        "role": "admin",
    }
    app.dependency_overrides[get_redis_reader] = lambda: mock_reader
    app.dependency_overrides[get_redis_writer] = lambda: mock_writer
    app.dependency_overrides[get_db_pool_optional] = lambda: mock_pool

    yield app, mock_reader, mock_writer, mock_pool

    app.dependency_overrides.clear()


# ── Training Status ─────────────────────────────────────────────────


class TestTrainingStatus:
    @pytest.mark.asyncio
    async def test_returns_real_data_from_redis_and_db(self, app_with_mocks) -> None:
        app, reader, _, mock_pool = app_with_mocks

        # Setup Redis hgetall responses routed by (db, key)
        async def hgetall_side_effect(db: int, key: str) -> dict:
            data = {
                (3, "autonomous:download:status"): {
                    "total": "202",
                    "completed": "198",
                    "failed": "4",
                    "status": "complete",
                    "last_run": "2026-03-09T17:30:00Z",
                },
                (3, "autonomous:training:status"): {
                    "trained": "15",
                    "skipped": "2",
                    "failed": "1",
                    "status": "complete",
                    "last_run": "2026-03-09T17:35:00Z",
                },
                (3, "autonomous:walkforward:results"): {
                    "NSE:RELIANCE": '{"sharpe": 1.2}',
                    "NSE:TCS": '{"sharpe": 0.8}',
                    "last_run": "2026-03-09T17:40:00Z",
                },
            }
            return data.get((db, key), {})

        reader.hgetall = AsyncMock(side_effect=hgetall_side_effect)

        # Setup DB model count
        mock_pool.fetchrow = AsyncMock(return_value={
            "cnt": 15,
            "last_run": datetime(2026, 3, 9, 17, 35, tzinfo=UTC),
        })

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/training-status")

        assert resp.status_code == 200
        data = resp.json()

        # Downloads section
        assert data["downloads"]["status"] == "complete"
        assert data["downloads"]["symbols_count"] == 198
        assert data["downloads"]["last_run"] == "2026-03-09T17:30:00Z"

        # Training section
        assert data["training"]["models_trained"] == 15
        assert data["training"]["status"] == "complete"

        # Walk-forward section
        assert data["walk_forward"]["folds_complete"] == 2  # 2 symbols, excluding last_run
        assert data["walk_forward"]["status"] == "complete"

        # Features section
        assert data["features"]["status"] == "complete"
        assert data["features"]["feature_count"] == 42

    @pytest.mark.asyncio
    async def test_returns_defaults_when_no_data(self, app_with_mocks) -> None:
        app, reader, _, mock_pool = app_with_mocks
        reader.hgetall = AsyncMock(return_value={})
        mock_pool.fetchrow = AsyncMock(return_value={"cnt": 0, "last_run": None})

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/training-status")

        assert resp.status_code == 200
        data = resp.json()
        assert data["downloads"]["status"] == "idle"
        assert data["training"]["models_trained"] == 0
        assert data["walk_forward"]["folds_complete"] == 0


# ── Battle Plan ─────────────────────────────────────────────────────


class TestBattlePlan:
    @pytest.mark.asyncio
    async def test_with_regime_data(self, app_with_mocks) -> None:
        app, reader, _, _ = app_with_mocks

        # Setup reader.get responses routed by (db, key)
        regime_json = json.dumps({
            "label": "bull_low_vol",
            "probability": 0.87,
            "state_id": 2,
            "updated_at": "2026-03-09T10:00:00Z",
        })
        snapshot = [
            {
                "strategy_type": "ema_crossover",
                "symbol": "NSE:RELIANCE",
                "allocation": 200.0,
                "active": True,
            },
            {
                "strategy_type": "macd_momentum",
                "symbol": "NSE:TCS",
                "allocation": 150.0,
                "active": True,
            },
        ]

        async def get_side_effect(db: int, key: str) -> str | None:
            if db == 4 and key == "ml:hmm:regime:state":
                return regime_json
            if db == 3 and key.startswith("autopilot:snapshot:"):
                return json.dumps(snapshot)
            return None

        reader.get = AsyncMock(side_effect=get_side_effect)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/battle-plan")

        assert resp.status_code == 200
        data = resp.json()

        # Regime section
        assert data["regime"]["current"] == "bull_low_vol"
        assert data["regime"]["confidence"] == 0.87
        assert data["regime"]["updated_at"] == "2026-03-09T10:00:00Z"

        # Allocations
        assert len(data["allocations"]) == 2
        assert data["allocations"][0]["strategy_type"] == "ema_crossover"
        assert data["allocations"][0]["allocation"] == 200.0

        # Static defaults
        assert data["meta_labeler"]["accuracy"] == 0.0
        assert data["position_sizing"]["method"] == "micro"

    @pytest.mark.asyncio
    async def test_with_no_data_returns_defaults(self, app_with_mocks) -> None:
        app, reader, _, _ = app_with_mocks
        reader.get = AsyncMock(return_value=None)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/battle-plan")

        assert resp.status_code == 200
        data = resp.json()
        assert data["regime"]["current"] == "unknown"
        assert data["regime"]["confidence"] == 0.0
        assert data["allocations"] == []


# ── Report Card ─────────────────────────────────────────────────────


class TestReportCard:
    @pytest.mark.asyncio
    async def test_with_learning_log_and_perf_data(self, app_with_mocks) -> None:
        app, reader, _, mock_pool = app_with_mocks

        # Mock DB learning_log rows
        mock_row = {
            "date": date(2026, 3, 9),
            "accuracy": 0.65,
            "total_trades": 20,
            "winning_trades": 13,
            "model_degraded": False,
            "sharpe_estimate": 1.2,
        }
        mock_pool.fetch = AsyncMock(return_value=[mock_row])

        # Mock Redis scan_keys + get for perf keys
        reader.scan_keys = AsyncMock(return_value=[
            "perf:ema_crossover_RELIANCE:daily_returns",
        ])

        async def get_side_effect(db: int, key: str) -> str | None:
            if db == 2 and key == "perf:ema_crossover_RELIANCE:daily_returns":
                return json.dumps([50.0, -20.0, 30.0])
            return None

        reader.get = AsyncMock(side_effect=get_side_effect)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/report-card")

        assert resp.status_code == 200
        data = resp.json()

        # Accuracy timeline
        assert len(data["accuracy_timeline"]) == 1
        assert data["accuracy_timeline"][0]["accuracy"] == 0.65
        assert data["accuracy_timeline"][0]["total_trades"] == 20

        # Strategy performance
        assert len(data["strategy_performance"]) == 1
        assert data["strategy_performance"][0]["strategy_id"] == "ema_crossover_RELIANCE"
        assert data["strategy_performance"][0]["total_pnl"] == 60.0
        assert data["strategy_performance"][0]["days_traded"] == 3


# ── Learning Log ────────────────────────────────────────────────────


class TestLearningLog:
    @pytest.mark.asyncio
    async def test_with_entries_and_models(self, app_with_mocks) -> None:
        app, _, _, mock_pool = app_with_mocks

        # Mock learning_log rows
        log_row = {
            "date": date(2026, 3, 9),
            "accuracy": 0.72,
            "profit_factor": 1.8,
            "sharpe_estimate": 1.5,
            "total_trades": 30,
            "winning_trades": 22,
            "model_degraded": False,
            "retrain_triggered": True,
            "insights": ["RSI divergence detected", "Volume spike anomaly"],
            "adjustments": None,
            "created_at": datetime(2026, 3, 9, 18, 0, tzinfo=UTC),
        }

        # Mock model rows
        model_row = {
            "symbol": "NSE:RELIANCE",
            "model_type": "xgboost",
            "model_version": "xgb_RELIANCE_v1",
            "cv_accuracy": 0.68,
            "cv_log_loss": 0.55,
            "cv_brier_score": 0.22,
            "train_samples": 500,
            "training_time_sec": 12.5,
            "status": "active",
            "created_at": datetime(2026, 3, 9, 17, 35, tzinfo=UTC),
        }

        # fetch called twice: first for learning_log, then for models
        mock_pool.fetch = AsyncMock(side_effect=[[log_row], [model_row]])

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/learning-log")

        assert resp.status_code == 200
        data = resp.json()

        # Entries
        assert len(data["entries"]) == 1
        assert data["entries"][0]["accuracy"] == 0.72
        assert data["entries"][0]["retrain_triggered"] is True

        # Insights extracted from JSONB
        assert len(data["insights"]) == 2
        assert data["insights"][0]["insight"] == "RSI divergence detected"

        # Model history
        assert len(data["model_history"]) == 1
        assert data["model_history"][0]["model_type"] == "xgboost"
        assert data["model_history"][0]["cv_accuracy"] == 0.68


# ── Models List ─────────────────────────────────────────────────────


class TestModelsList:
    @pytest.mark.asyncio
    async def test_returns_models_with_live_enrichment(self, app_with_mocks) -> None:
        app, reader, _, mock_pool = app_with_mocks

        # Mock DB models
        model_row = {
            "symbol": "NSE:RELIANCE",
            "model_type": "xgboost",
            "model_version": "xgb_RELIANCE_v1",
            "cv_accuracy": 0.68,
            "cv_log_loss": 0.55,
            "cv_brier_score": 0.22,
            "feature_importance": {"rsi_14": 0.15, "macd_hist": 0.12},
            "hyperparams": {"n_estimators": 100, "max_depth": 6},
            "train_samples": 500,
            "training_time_sec": 12.5,
            "status": "active",
            "created_at": datetime(2026, 3, 9, 17, 35, tzinfo=UTC),
        }
        mock_pool.fetch = AsyncMock(return_value=[model_row])

        # Mock Redis scan_keys + get for live meta
        reader.scan_keys = AsyncMock(return_value=["ml:model:RELIANCE:meta"])
        reader.get = AsyncMock(return_value=json.dumps({
            "symbol": "NSE:RELIANCE",
            "champion_model": "xgboost",
            "accuracy_pct": 71.5,
            "prediction_count": 250,
        }))

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/models")

        assert resp.status_code == 200
        data = resp.json()

        assert len(data["models"]) == 1
        m = data["models"][0]
        assert m["symbol"] == "NSE:RELIANCE"
        assert m["model_type"] == "xgboost"
        assert m["cv_accuracy"] == 0.68
        assert m["feature_importance"] == {"rsi_14": 0.15, "macd_hist": 0.12}

        # Live enrichment from Redis
        assert m["live_accuracy"] == 71.5
        assert m["prediction_count"] == 250
        assert m["champion_model"] == "xgboost"

    @pytest.mark.asyncio
    async def test_returns_empty_when_no_models(self, app_with_mocks) -> None:
        app, reader, _, mock_pool = app_with_mocks
        mock_pool.fetch = AsyncMock(return_value=[])
        reader.scan_keys = AsyncMock(return_value=[])

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/models")

        assert resp.status_code == 200
        assert resp.json()["models"] == []


# ── Real Money Toggle ───────────────────────────────────────────────


class TestRealMoneyToggle:
    @pytest.mark.asyncio
    async def test_toggle_writes_to_redis(self, app_with_mocks) -> None:
        app, reader, writer, _ = app_with_mocks
        existing_config = json.dumps({"risk_budget": 500_000})
        reader.get = AsyncMock(return_value=existing_config)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post(
                "/api/v1/autonomous/real-money/toggle",
                json={"enabled": True},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["enabled"] is True
        assert data["status"] == "updated"
        assert "config" in data

        # Verify Redis writer.set was called (single write with merged config)
        assert writer.set.call_count == 1
        call_args = writer.set.call_args
        assert call_args[0][0] == 3  # db
        assert call_args[0][1] == "autopilot:config"  # key
        written_val = json.loads(call_args[0][2])
        assert written_val["real_money_enabled"] is True
        assert "real_money_toggled_at" in written_val

    @pytest.mark.asyncio
    async def test_toggle_disable(self, app_with_mocks) -> None:
        app, reader, writer, _ = app_with_mocks
        reader.get = AsyncMock(return_value=json.dumps({"real_money_enabled": True}))

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post(
                "/api/v1/autonomous/real-money/toggle",
                json={"enabled": False},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["enabled"] is False
