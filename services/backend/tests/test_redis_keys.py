"""Tests for centralized Redis key constants."""
from __future__ import annotations

import pytest

from src.core.redis_keys import K, RedisKeys


class TestRedisKeyConstants:
    """Verify key constants and factory methods produce correct strings."""

    def test_oms_heartbeat(self):
        assert K.OMS.HEARTBEAT == "oms:heartbeat"

    def test_oms_book_factory(self):
        assert K.OMS.book("NSE:RELIANCE") == "oms:book:NSE:RELIANCE"

    def test_session_refresh_revoked(self):
        assert K.Session.refresh_revoked("abc-123") == "auth:refresh:revoked:abc-123"

    def test_session_identity(self):
        assert K.Session.identity_session("fyers") == "identity:session:fyers"

    def test_ws_session(self):
        assert K.Session.ws_session("ws-1") == "ws:session:ws-1"

    def test_ws_user_sessions(self):
        assert K.Session.ws_user_sessions("admin") == "ws:user_sessions:admin"

    def test_cache_key_factory(self):
        assert K.Cache.cache_key("strategies:all") == "cache:strategies:all"

    def test_autopilot_snapshot(self):
        assert K.Cache.autopilot_snapshot("2026-03-20") == "autopilot:snapshot:2026-03-20"

    def test_autopilot_override(self):
        assert K.Cache.autopilot_override("ema_crossover", "NSE:RELIANCE") == "autopilot:override:ema_crossover:NSE:RELIANCE"

    def test_bhavcopy(self):
        assert K.Cache.bhavcopy("2026-03-20") == "bhavcopy:2026-03-20"

    def test_scanner_premarket(self):
        assert K.Cache.scanner_premarket("2026-03-20") == "scanner:premarket:2026-03-20"

    def test_sentiment(self):
        assert K.Cache.sentiment("NSE:RELIANCE") == "sentiment:NSE:RELIANCE"

    def test_ratelimit(self):
        assert K.Cache.ratelimit("orders", "127.0.0.1") == "ratelimit:orders:127.0.0.1"

    def test_ml_model_meta(self):
        assert K.ML.model_meta("xgboost_v1") == "ml:model:xgboost_v1:meta"

    def test_ml_constants(self):
        assert K.ML.ANOMALY_STATE == "ml:anomaly:state"
        assert K.ML.CALIBRATION == "ml:calibration"
        assert K.ML.CORRELATION_PENALTIES == "ml:correlation_penalties"

    def test_engine_daily_pnl(self):
        assert K.Session.ENGINE_DAILY_PNL == "engine:daily_pnl"

    def test_alias(self):
        assert K is RedisKeys

    def test_channel_constants(self):
        assert K.OMS.ORDERS_NEW_CHANNEL == "orders:new"
        assert K.OMS.ORDERS_ACK_CHANNEL == "orders:ack"
        assert K.OMS.ORDERS_FILL_CHANNEL == "orders:fill"
        assert K.OMS.ORDERS_CANCEL_CHANNEL == "orders:cancel"
        assert K.OMS.CONFIG_STRATEGY_UPDATED_CHANNEL == "config:strategy_updated"
        assert K.Session.KILLSWITCH_STATE_CHANNEL == "killswitch:state"
