"""Centralized Redis key constants.

Every Redis key used by the backend service is defined here.  Import
``RedisKeys`` (or the ``K`` alias) instead of sprinkling string literals
across endpoints and services.

Organisation mirrors the Redis DB allocation:
  DB 0 — Celery/Worker
  DB 1 — Feed/Ticks
  DB 2 — Sessions/Engine
  DB 3 — Cache/AutoPilot/Instruments/Sentiment
  DB 4 — ML
  DB 5 — OMS
"""
from __future__ import annotations


class _Ticks:
    """Redis DB 1 — Feed / Tick keys."""

    PATTERN = "ticks:*"


class _Session:
    """Redis DB 2 — Sessions / Engine keys."""

    REFRESH_REVOKED = "auth:refresh:revoked:{jti}"
    SESSION_REVOKED_CHANNEL = "auth:session_revoked"
    TOKEN_REFRESHED_CHANNEL = "identity:token_refreshed"
    WS_SESSION = "ws:session:{ws_session_id}"
    WS_USER_SESSIONS = "ws:user_sessions:{username}"
    ENGINE_DAILY_PNL = "engine:daily_pnl"
    ENGINE_POSITIONS_SNAPSHOT = "engine:positions:snapshot"
    ENGINE_REGIME = "engine:regime"
    ENGINE_ACTIVE_SYMBOLS = "engine:active_symbols"
    ENGINE_SYMBOLS_UPDATED = "engine:symbols_updated"
    ML_PIPELINE_STATUS = "ml:pipeline:status"
    KILLSWITCH_STATE_CHANNEL = "killswitch:state"
    DECISIONS_FEED_CHANNEL = "decisions:feed"

    @staticmethod
    def refresh_revoked(jti: str) -> str:
        return f"auth:refresh:revoked:{jti}"

    @staticmethod
    def identity_session(broker: str) -> str:
        return f"identity:session:{broker}"

    @staticmethod
    def ws_session(ws_session_id: str) -> str:
        return f"ws:session:{ws_session_id}"

    @staticmethod
    def ws_user_sessions(username: str) -> str:
        return f"ws:user_sessions:{username}"


class _Cache:
    """Redis DB 3 — Cache / AutoPilot / Instruments / Sentiment keys."""

    STRATEGIES_ALL = "strategies:all"
    AUTOPILOT_CONFIG = "autopilot:config"
    PLATFORM_READINESS = "platform:readiness:status"

    @staticmethod
    def cache_key(key: str) -> str:
        return f"cache:{key}"

    @staticmethod
    def autopilot_snapshot(date: str) -> str:
        return f"autopilot:snapshot:{date}"

    @staticmethod
    def autopilot_log(entry_id: str) -> str:
        return f"autopilot:log:{entry_id}"

    @staticmethod
    def autopilot_override(strategy_type: str, symbol: str) -> str:
        return f"autopilot:override:{strategy_type}:{symbol}"

    @staticmethod
    def bhavcopy(date: str) -> str:
        return f"bhavcopy:{date}"

    @staticmethod
    def scanner_premarket(date: str) -> str:
        return f"scanner:premarket:{date}"

    @staticmethod
    def sentiment(symbol: str) -> str:
        return f"sentiment:{symbol}"

    @staticmethod
    def attribution(date: str) -> str:
        return f"attribution:{date}"

    @staticmethod
    def universe_audit(date: str) -> str:
        return f"universe:audit:{date}"

    @staticmethod
    def autonomous_download_status() -> str:
        return "autonomous:download:status"

    @staticmethod
    def autonomous_training_status() -> str:
        return "autonomous:training:status"

    @staticmethod
    def autonomous_walkforward_results() -> str:
        return "autonomous:walkforward:results"

    @staticmethod
    def pipeline_tasks(date: str) -> str:
        return f"pipeline:tasks:{date}"

    @staticmethod
    def ratelimit(route_key: str, client_ip: str) -> str:
        return f"ratelimit:{route_key}:{client_ip}"


class _ML:
    """Redis DB 4 — ML keys."""

    CORRELATION_PENALTIES = "ml:correlation_penalties"
    ANOMALY_STATE = "ml:anomaly:state"
    CALIBRATION = "ml:calibration"
    HMM_REGIME_STATE = "ml:hmm:regime:state"

    @staticmethod
    def model_meta(model_name: str) -> str:
        return f"ml:model:{model_name}:meta"


class _Autonomous:
    """Redis DB 3 + DB 5 — Autonomous lifecycle keys."""

    RISK_MULTIPLIERS = "autonomous:risk:multipliers"  # DB 5, 120s TTL

    @staticmethod
    def state(manager: str, entity_id: str) -> str:
        return f"autonomous:state:{manager}:{entity_id}"

    @staticmethod
    def lockout(strategy_id: str) -> str:
        return f"autonomous:lockout:{strategy_id}"

    UNIVERSE_PENDING = "autonomous:universe:pending"
    UNIVERSE_CURRENT = "autonomous:universe:current"
    RECOVERY_RAMP = "autonomous:recovery:ramp"


class _OMS:
    """Redis DB 5 — Order Management System keys."""

    HEARTBEAT = "oms:heartbeat"
    ORDERS_NEW_CHANNEL = "orders:new"
    ORDERS_STREAM = "orders:stream"
    ORDERS_ACK_CHANNEL = "orders:ack"
    ORDERS_FILL_CHANNEL = "orders:fill"
    ORDERS_CANCEL_CHANNEL = "orders:cancel"
    ORDERS_CANCEL_ACK_CHANNEL = "orders:cancel_ack"
    ORDERS_STATE_CHANNEL = "orders:state"
    ORDERS_UPDATES_CHANNEL = "orders:updates"
    CONFIG_STRATEGY_UPDATED_CHANNEL = "config:strategy_updated"
    KILLSWITCH_STRATEGY_CHANNEL = "killswitch:strategy"

    @staticmethod
    def book(symbol: str) -> str:
        return f"oms:book:{symbol}"


class RedisKeys:
    """Namespace for all Redis key constants used by the backend.

    Usage::

        from src.core.redis_keys import RedisKeys as K

        key = K.OMS.HEARTBEAT              # "oms:heartbeat"
        key = K.OMS.book("NSE:RELIANCE")   # "oms:book:NSE:RELIANCE"
        key = K.Session.refresh_revoked(jti)
    """

    Ticks = _Ticks
    Session = _Session
    Cache = _Cache
    ML = _ML
    autonomous = _Autonomous()
    OMS = _OMS


# Convenience alias
K = RedisKeys
