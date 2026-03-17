"""Tests for /api/v1/autonomous endpoints.

Routes: /training-status, /battle-plan, /report-card, /learning-log, /models, /real-money/toggle
Verifies real Redis + DB reads with mocked backends.
"""
from __future__ import annotations

import json
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

# ── Fixtures ────────────────────────────────────────────────────────


@pytest.fixture
def mock_redis_manager():
    """Create mock RedisManager returning per-DB mock Redis connections."""
    redis2 = AsyncMock()  # DB 2 - perf keys
    redis3 = AsyncMock()  # DB 3 - autonomous / autopilot
    redis4 = AsyncMock()  # DB 4 - ML models

    async def get_db(db: int, decode_responses: bool = True):
        if db == 2:
            return redis2
        if db == 3:
            return redis3
        if db == 4:
            return redis4
        return AsyncMock()

    manager = MagicMock()
    manager.get = AsyncMock(side_effect=get_db)
    return manager, redis2, redis3, redis4


@pytest.fixture
def mock_pool():
    """Create mock asyncpg pool with fetch/fetchrow helpers."""
    pool = MagicMock()
    pool.fetch = AsyncMock(return_value=[])
    pool.fetchrow = AsyncMock(return_value=None)
    return pool


@pytest.fixture
def app_with_mocks(mock_redis_manager, mock_pool):
    """Create FastAPI app with mocked Redis + DB + auth."""
    manager, redis2, redis3, redis4 = mock_redis_manager

    from src.main import app

    app.state.redis_manager = manager

    # Override auth dependency
    from src.core.auth import get_current_user

    app.dependency_overrides[get_current_user] = lambda: {
        "username": "admin",
        "role": "admin",
    }

    # Patch the DB singleton
    with patch(
        "src.api.v1.endpoints.autonomous._get_pool", return_value=mock_pool
    ):
        yield app, redis2, redis3, redis4, mock_pool

    app.dependency_overrides.clear()


# ── Training Status ─────────────────────────────────────────────────


class TestTrainingStatus:
    @pytest.mark.asyncio
    async def test_returns_real_data_from_redis_and_db(self, app_with_mocks) -> None:
        app, _, redis3, _, mock_pool = app_with_mocks

        # Setup Redis download status
        redis3.hgetall = AsyncMock(side_effect=lambda key: {
            "autonomous:download:status": {
                "total": "202",
                "completed": "198",
                "failed": "4",
                "status": "complete",
                "last_run": "2026-03-09T17:30:00Z",
            },
            "autonomous:training:status": {
                "trained": "15",
                "skipped": "2",
                "failed": "1",
                "status": "complete",
                "last_run": "2026-03-09T17:35:00Z",
            },
            "autonomous:walkforward:results": {
                "NSE:RELIANCE": '{"sharpe": 1.2}',
                "NSE:TCS": '{"sharpe": 0.8}',
                "last_run": "2026-03-09T17:40:00Z",
            },
        }.get(key, {}))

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
        app, _, redis3, _, mock_pool = app_with_mocks
        redis3.hgetall = AsyncMock(return_value={})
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
        app, _, redis3, redis4, _ = app_with_mocks

        # Setup regime state in Redis DB 4
        redis4.get = AsyncMock(return_value=json.dumps({
            "label": "bull_low_vol",
            "probability": 0.87,
            "state_id": 2,
            "updated_at": "2026-03-09T10:00:00Z",
        }))

        # Setup autopilot snapshot in Redis DB 3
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
        redis3.get = AsyncMock(return_value=json.dumps(snapshot))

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
        app, _, redis3, redis4, _ = app_with_mocks
        redis4.get = AsyncMock(return_value=None)
        redis3.get = AsyncMock(return_value=None)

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
        app, redis2, redis3, _, mock_pool = app_with_mocks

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

        # Mock Redis perf keys (scan + get pattern)
        redis2.scan = AsyncMock(return_value=(
            b"0",
            ["perf:ema_crossover_RELIANCE:daily_returns"],
        ))
        redis2.get = AsyncMock(return_value=json.dumps([50.0, -20.0, 30.0]))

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
        app, _, _, _, mock_pool = app_with_mocks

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
        app, _, _, redis4, mock_pool = app_with_mocks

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

        # Mock Redis live meta
        redis4.keys = AsyncMock(return_value=["ml:model:RELIANCE:meta"])
        redis4.get = AsyncMock(return_value=json.dumps({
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
        app, _, _, redis4, mock_pool = app_with_mocks
        mock_pool.fetch = AsyncMock(return_value=[])
        redis4.keys = AsyncMock(return_value=[])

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
        import json as _json

        app, _, redis3, _, _ = app_with_mocks
        # Now uses GET/SET (STRING), not HSET/HGETALL (HASH)
        existing_config = _json.dumps({"risk_budget": 500_000})
        redis3.get = AsyncMock(return_value=existing_config)
        redis3.set = AsyncMock()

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

        # Verify Redis SET was called (single write with merged config)
        assert redis3.set.call_count == 1
        written_val = _json.loads(redis3.set.call_args[0][1])
        assert written_val["real_money_enabled"] is True
        assert "real_money_toggled_at" in written_val

    @pytest.mark.asyncio
    async def test_toggle_disable(self, app_with_mocks) -> None:
        import json as _json

        app, _, redis3, _, _ = app_with_mocks
        redis3.get = AsyncMock(return_value=_json.dumps({"real_money_enabled": True}))
        redis3.set = AsyncMock()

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
