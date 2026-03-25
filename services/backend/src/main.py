"""Backend API entry point -- Pod 5 (Backend + Orchestrator + OMS)."""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import httpx
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import make_asgi_app

from chetak_config_common.clock import now_ms
from chetak_events import EventPublisher, OrderFilledEvent, OrderPlacedEvent
from chetak_infra_common import BrokerSession, IdentityService, KafkaProducerManager

from .core import auth as auth_module
from .core import rate_limit as rate_limit_module
from .core.audit import audit_logger
from .core.cache import app_cache
from .core.config import BackendConfig
from .core.database import Database
from .core.middleware import (
    AuditMiddleware,
    CSRFMiddleware,
    IPWhitelistMiddleware,
    RequestLoggingMiddleware,
    SecurityHeadersMiddleware,
    ServiceAuthMiddleware,
)
from .core.redis_client import RedisManager
from .core.redis_keys import K
from .core.tracing import TracingMiddleware, configure_tracing, shutdown_tracing
from .notifications.in_app_notifier import in_app_notifier
from .oms import metrics as _oms_metrics  # noqa: F401 - register Prometheus collectors
from .oms.adapters.redis_order_subscriber import RedisOrderSubscriber
from .oms.adapters.stream_order_subscriber import StreamOrderSubscriber
from .oms.gateway import LocalOMSGateway
from .oms.lifecycle.fill_tracker import FillTracker
from .oms.lifecycle.order_lifecycle import OrderLifecycle
from .oms.lifecycle.order_router import OrderRouter
from .oms.lifecycle.outbox_publisher import OutboxPublisher
from .oms.symbols.mapper import CanonicalSymbolMapper

logger = logging.getLogger(__name__)


async def _periodic_funds_fetch(
    funds_cache,
    order_router,
    interval: float = 900.0,
) -> None:
    """Fetch broker funds periodically and update FundsCache.

    Tries each connected broker adapter until one succeeds.
    Runs immediately on first call, then every ``interval`` seconds.
    """
    while True:
        for broker_name, adapter in order_router._adapters.items():
            try:
                funds = await adapter.get_funds()
                funds_cache.update(
                    funds.available_cash, funds.used_margin, funds.total_balance,
                )
                break  # One broker is enough
            except Exception:
                logger.warning("Funds fetch failed for %s", broker_name, exc_info=True)
        await asyncio.sleep(interval)


async def _periodic_outbox_sweep(
    outbox_publisher,
    interval: float = 10.0,
) -> None:
    """Sweep pending outbox rows and publish to registered channels.

    Runs every ``interval`` seconds. Errors are logged and swallowed
    to prevent a single failed sweep from killing the task.
    """
    while True:
        try:
            published = await outbox_publisher.sweep()
            if published > 0:
                logger.info("Outbox sweep: published %d pending fill events", published)
        except Exception:
            logger.warning("Outbox sweep failed — will retry", exc_info=True)
        await asyncio.sleep(interval)


async def _validate_startup(
    db_pool: object | None,
    redis_manager: object | None,
    *,
    kafka: object | None = None,
) -> dict[str, bool]:
    """Post-init health check — fail-hard on DB/Redis, warn-only on Kafka.

    Called once during lifespan after all ``app.state`` assignments, before
    background tasks start.  A ``RuntimeError`` here prevents the service
    from accepting traffic.

    Args:
        db_pool: asyncpg connection pool (or ``None`` if DB init failed).
        redis_manager: ``RedisManager`` instance (or ``None``).
        kafka: ``KafkaProducerManager`` (optional).

    Returns:
        ``{"database": True, "redis": True, "kafka": bool}``

    Raises:
        RuntimeError: If database or Redis is unreachable.
    """
    result: dict[str, bool] = {"database": False, "redis": False, "kafka": False}

    # ── Database ────────────────────────────────────────────────────────
    if db_pool is None:
        raise RuntimeError("Database pool is None — startup aborted")
    try:
        async with db_pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        result["database"] = True
    except Exception as exc:
        raise RuntimeError(f"Database health check failed: {exc}") from exc

    # ── Redis (DB 2 = sessions, DB 5 = OMS) ─────────────────────────────
    if redis_manager is None:
        raise RuntimeError("Redis manager is None — startup aborted")
    try:
        r2 = await redis_manager.get(2)
        await r2.ping()
        r5 = await redis_manager.get(5)
        await r5.ping()
        result["redis"] = True
    except Exception as exc:
        raise RuntimeError(f"Redis health check failed: {exc}") from exc

    # ── Kafka (warn-only) ───────────────────────────────────────────────
    if kafka is not None:
        result["kafka"] = True
    else:
        logger.warning("Kafka not available — event sourcing disabled")

    logger.info(
        "Startup validation: db=%s redis=%s kafka=%s",
        result["database"],
        result["redis"],
        result["kafka"],
    )
    return result


# Global instances (set during lifespan)
config: BackendConfig | None = None
db: Database | None = None
redis: RedisManager | None = None
session_revoke_listener_task: asyncio.Task[None] | None = None
oms_heartbeat_task: asyncio.Task[None] | None = None
funds_fetch_task: asyncio.Task[None] | None = None
order_subscriber_task: asyncio.Task[None] | None = None
order_subscriber: RedisOrderSubscriber | None = None
token_listener_task: asyncio.Task[None] | None = None
outbox_sweep_task: asyncio.Task[None] | None = None


def ws_envelope(
    event_type: str,
    payload: dict,
    *,
    request_id: str | None = None,
    protocol_version: str = "1.1",
) -> dict:
    return {
        "type": event_type,
        "protocol_version": protocol_version,
        "request_id": request_id or str(uuid.uuid4()),
        "ts_ms": now_ms(),
        "payload": payload,
    }


def _build_broker_creds(broker_name: str, session: BrokerSession) -> dict[str, str]:
    """Build credentials dict from BrokerSession for adapter initialization."""
    creds: dict[str, str] = {"access_token": session.access_token}
    meta = session.metadata
    if broker_name == "fyers":
        creds["app_id"] = meta.get("app_id", "")
    elif broker_name in ("zerodha", "upstox"):
        creds["api_key"] = meta.get("api_key", "")
        creds["api_secret"] = meta.get("api_secret", "")
    elif broker_name == "shoonya":
        creds["susertoken"] = session.access_token
        creds["user_id"] = meta.get("user_id", "")
    return creds


async def _kafka_connect(
    bootstrap_servers: str,
    max_retries: int = 8,
    initial_delay: float = 5.0,
) -> tuple[KafkaProducerManager, EventPublisher] | None:
    """Connect to Kafka with retries. Returns (manager, publisher) or None.

    Waits ``initial_delay`` seconds before first attempt (gives herald
    time to stabilize after docker restart). Retries with linear
    backoff: 2s, 4s, 6s, ... Total window ~73s with defaults.
    """
    if initial_delay > 0:
        await asyncio.sleep(initial_delay)
    for attempt in range(1, max_retries + 1):
        try:
            manager = KafkaProducerManager(bootstrap_servers=bootstrap_servers)
            await manager.start()
            publisher = EventPublisher(kafka_manager=manager)
            await publisher.start()
            return manager, publisher
        except Exception:
            if attempt < max_retries:
                delay = attempt * 2
                logger.warning(
                    "Kafka connect attempt %d/%d failed, retrying in %ds...",
                    attempt, max_retries, delay,
                )
                await asyncio.sleep(delay)
            else:
                logger.error(
                    "Kafka unavailable after %d attempts -- event sourcing DISABLED",
                    max_retries,
                )
    return None


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Application startup/shutdown lifecycle."""
    global config, db, redis  # noqa: PLW0603
    global session_revoke_listener_task, oms_heartbeat_task, funds_fetch_task  # noqa: PLW0603
    global order_subscriber_task, order_subscriber, token_listener_task  # noqa: PLW0603
    global outbox_sweep_task  # noqa: PLW0603

    config = BackendConfig()
    logger.info("Backend API starting (env=%s)...", config.environment)

    # 1. Database connection pool (asyncpg) with exponential backoff
    db = Database(
        dsn=config.database_url,
        min_size=config.db_pool_min,
        max_size=config.db_pool_max,
        command_timeout=config.db_command_timeout,
        statement_cache_size=config.db_statement_cache_size,
    )
    _db_max_retries = 5
    for _db_attempt in range(1, _db_max_retries + 1):
        try:
            await db.connect()
            logger.info("Database connected (attempt %d/%d)", _db_attempt, _db_max_retries)
            break
        except Exception:
            if _db_attempt < _db_max_retries:
                _db_delay = min(2 ** _db_attempt, 16)
                logger.warning(
                    "Database connect attempt %d/%d failed, retrying in %ds...",
                    _db_attempt, _db_max_retries, _db_delay,
                )
                await asyncio.sleep(_db_delay)
            else:
                logger.error(
                    "Database unavailable after %d attempts -- running in degraded mode",
                    _db_max_retries,
                )
                db = None

    # 2. Redis connections with exponential backoff
    redis = RedisManager(base_url=config.redis_url)
    _redis_max_retries = 5
    for _redis_attempt in range(1, _redis_max_retries + 1):
        try:
            await redis.get(0)   # Celery
            await redis.get(2)   # Sessions
            await redis.get(5)   # OMS
            await redis.get(3)   # Cache
            logger.info("Redis connected (attempt %d/%d)", _redis_attempt, _redis_max_retries)
            break
        except Exception:
            if _redis_attempt < _redis_max_retries:
                _redis_delay = min(2 ** _redis_attempt, 16)
                logger.warning(
                    "Redis connect attempt %d/%d failed, retrying in %ds...",
                    _redis_attempt, _redis_max_retries, _redis_delay,
                )
                await asyncio.sleep(_redis_delay)
            else:
                logger.error(
                    "Redis unavailable after %d attempts -- running in degraded mode",
                    _redis_max_retries,
                )
                redis = None

    # 3. JWT auth configuration
    async def refresh_is_revoked(jti: str) -> bool:
        if redis is None:
            return False
        sessions_redis = await redis.get(2)
        return bool(await sessions_redis.get(f"auth:refresh:revoked:{jti}"))

    async def revoke_refresh(jti: str, ttl_seconds: int) -> None:
        if redis is None:
            return
        sessions_redis = await redis.get(2)
        await sessions_redis.setex(f"auth:refresh:revoked:{jti}", ttl_seconds, "1")

    async def increment_rate_limit(redis_key: str, window_seconds: int) -> int:
        if redis is None:
            return 0
        cache_redis = await redis.get(3)
        count = await cache_redis.incr(redis_key)
        if count == 1:
            await cache_redis.expire(redis_key, window_seconds)
        return int(count)

    async def listen_for_session_revocations() -> None:
        if redis is None or config is None:
            return
        sessions_redis = await redis.get(2)
        pubsub = sessions_redis.pubsub()
        await pubsub.subscribe(config.session_revoke_channel)
        logger.info("Subscribed to session revoke channel: %s", config.session_revoke_channel)
        try:
            while True:
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if message is None:
                    await asyncio.sleep(0.05)
                    continue
                data_raw = message.get("data")
                if not isinstance(data_raw, str):
                    continue
                try:
                    payload = json.loads(data_raw)
                except json.JSONDecodeError:
                    logger.warning("Ignoring malformed session revoke payload")
                    continue

                if payload.get("event") != "session_revoked":
                    continue

                username = str(payload.get("username", "")).strip()
                request_id = str(payload.get("request_id", "")).strip()
                if not username:
                    continue

                await in_app_notifier.broadcast_user(
                    username,
                    {
                        "type": "session_revoked",
                        "schema_version": "1.1",
                        "request_id": request_id or str(uuid.uuid4()),
                        "message": "Logged out. Please sign in again.",
                    },
                )
                await in_app_notifier.disconnect_user(username, code=4001, reason="session_revoked")
                logger.info("Processed session revocation for user=%s request_id=%s", username, request_id or "unknown")
        except asyncio.CancelledError:
            raise
        finally:
            await pubsub.unsubscribe(config.session_revoke_channel)
            await pubsub.aclose()
            logger.info("Session revoke listener stopped")

    auth_module.configure(
        secret=config.jwt_secret,
        algorithm=config.jwt_algorithm,
        expire_minutes=config.jwt_expire_minutes,
        refresh_days=config.jwt_refresh_days,
        trading_pin=config.trading_pin,
        admin_users_csv=config.auth_admin_users,
        viewer_users_csv=config.auth_viewer_users,
        refresh_is_revoked_cb=refresh_is_revoked,
        refresh_revoke_cb=revoke_refresh,
        previous_secret=config.jwt_previous_secret,
    )
    rate_limit_module.configure(redis_increment_cb=increment_rate_limit)

    # 4. Audit logger -- wire DB pool for async persistence
    if db is not None:
        audit_logger.configure(db_pool=db.pool)

    # 4b. Application cache (Redis DB 3)
    if redis is not None:
        await app_cache.configure(redis)

    # 5. Distributed tracing (conditional on config)
    if getattr(config, "otlp_endpoint", None):
        configure_tracing(
            service_name="chetak-backend",
            otlp_endpoint=config.otlp_endpoint,
        )
        # Activate asyncpg auto-instrumentation for DB query tracing
        try:
            from chetak_config_common.tracing import instrument_asyncpg

            instrument_asyncpg()
        except ImportError:
            logger.warning("asyncpg instrumentation unavailable — tracing degraded")

    # 6. OMS Gateway + Broker wiring (in-process)
    oms_gateway = LocalOMSGateway()
    application.state.oms_gateway = oms_gateway
    application.state.broker_tokens = {}  # broker_name -> BrokerTokenSet

    # 6a. Wire OMS components: symbol mapper, router, lifecycle, fill tracker
    symbol_mapper = None
    if redis is not None:
        symbol_mapper = CanonicalSymbolMapper(redis_manager=redis)
        await symbol_mapper.start()

    order_router = OrderRouter(symbol_mapper=symbol_mapper)
    order_lifecycle = OrderLifecycle()
    fill_tracker = FillTracker()

    # OMS Redis for lifecycle pub/sub + fill tracker (DB 5)
    oms_redis = (await redis.get(5)) if redis is not None else None

    # 6a-i. Event sourcing: KafkaProducerManager -> EventPublisher
    event_publisher: EventPublisher | None = None
    kafka_manager: KafkaProducerManager | None = None
    if config.event_publishing_enabled:
        result = await _kafka_connect(config.kafka_bootstrap_servers)
        if result is not None:
            kafka_manager, event_publisher = result
            fill_tracker.configure(
                event_publisher=event_publisher,
                redis_client=oms_redis,
                db_pool=db.pool if db else None,
            )
            order_lifecycle.configure(event_publisher=event_publisher, redis_client=oms_redis)
            logger.info("Event sourcing enabled (Kafka: %s)", config.kafka_bootstrap_servers)

    # Wire Redis for lifecycle/fill pub/sub even if Kafka is disabled
    if event_publisher is None and oms_redis is not None:
        order_lifecycle.configure(redis_client=oms_redis)
        fill_tracker.configure(redis_client=oms_redis, db_pool=db.pool if db else None)

    # Wire AlgoRegistryValidator for SEBI algo_id compliance
    algo_validator = None
    if db:
        try:
            from .oms.guards.algo_registry_validator import AlgoRegistryValidator
            algo_validator = AlgoRegistryValidator(db=db)
        except Exception:
            logger.warning("AlgoRegistryValidator unavailable -- algo_id validation disabled")

    oms_gateway.configure(
        router=order_router,
        lifecycle=order_lifecycle,
        fill_tracker=fill_tracker,
        event_publisher=event_publisher,
        algo_validator=algo_validator,
    )
    if redis is not None:
        oms_gateway.set_redis_manager(redis)
    application.state.order_router = order_router
    application.state.kafka_manager = kafka_manager
    application.state.event_publisher = event_publisher

    # 6b. Load broker credentials from config.json and initialize adapters
    # Import execution adapters so @register_execution_adapter decorators fire
    try:
        from .oms.execution import adapters as _adapters  # noqa: F401
    except Exception:
        logger.warning("Execution adapters not loaded -- broker routing disabled")

    # 6b-pre. Load broker tokens from scout's shared IdentityService cache (Redis DB 2)
    identity_service: IdentityService | None = None
    if redis is not None:
        try:
            identity_service = IdentityService(redis_manager=redis, db_index=2)
            application.state.identity_service = identity_service
            sessions = await identity_service.get_active_sessions()
            from .core.broker_auth import BrokerTokenSet
            for broker_name, session in sessions.items():
                if not session.access_token:
                    continue
                token_set = BrokerTokenSet.from_broker_session(session)
                application.state.broker_tokens[broker_name] = token_set
                creds_from_identity = _build_broker_creds(broker_name, session)
                try:
                    await order_router.initialize_broker(broker_name, creds_from_identity)
                    logger.info("Broker initialized from IdentityService: %s", broker_name)
                except KeyError:
                    logger.debug("No execution adapter for '%s'", broker_name)
                except Exception:
                    logger.warning(
                        "Failed to init broker from IdentityService: %s",
                        broker_name, exc_info=True,
                    )
            if sessions:
                logger.info(
                    "Loaded %d broker token(s) from IdentityService: %s",
                    len(sessions), list(sessions.keys()),
                )
        except Exception:
            logger.warning("Could not load shared broker tokens from IdentityService", exc_info=True)

    # 6b. Load broker credentials from config.json (fallback if IdentityService has no tokens)
    config_path = Path(config.config_path)
    if config_path.exists():
        try:
            broker_cfg = json.loads(config_path.read_text()).get("brokers", {})
            for broker_name, broker_creds in broker_cfg.items():
                if not broker_creds.get("enabled", False):
                    continue
                # Map config.json keys to adapter credential format
                creds: dict[str, str] = {
                    k: str(v) for k, v in broker_creds.items()
                    if k not in ("enabled", "_comment") and v
                }
                # Fyers uses app_id internally (client_id in config)
                if broker_name == "fyers" and "client_id" in creds:
                    creds["app_id"] = creds.pop("client_id")
                try:
                    await order_router.initialize_broker(broker_name, creds)
                    logger.info("Broker adapter initialized: %s", broker_name)
                except KeyError:
                    logger.warning(
                        "No execution adapter registered for '%s' -- skipped",
                        broker_name,
                    )
                except Exception:
                    logger.warning(
                        "Failed to initialize broker '%s' -- skipped",
                        broker_name,
                        exc_info=True,
                    )
        except Exception:
            logger.warning("Could not load broker config from %s", config_path)
    else:
        logger.info("No config.json found at %s -- broker init skipped", config_path)

    logger.info(
        "OMS gateway ready (kill switch armed, brokers=%s)",
        order_router.connected_brokers or ["none"],
    )

    application.state.redis_manager = redis
    application.state.session_revoke_channel = config.session_revoke_channel
    application.state.csrf_enforce = config.csrf_enforce
    application.state.csrf_cookie_name = config.csrf_cookie_name
    application.state.csrf_header_name = config.csrf_header_name
    application.state.csrf_exempt_paths = {
        "/api/v1/auth/login",
        "/api/v1/auth/register",
        "/api/v1/auth/refresh",
        "/api/v1/auth/csrf",
    }

    # ── Post-init startup validation (fail-hard on DB/Redis) ────────────
    await _validate_startup(
        db.pool if db else None,
        redis,
        kafka=application.state.kafka_manager,
    )

    if redis is not None:
        session_revoke_listener_task = asyncio.create_task(
            listen_for_session_revocations(),
            name="session-revoke-listener",
        )
        if oms_gateway is not None:
            await oms_gateway.start_update_listener(redis)

        # OMS heartbeat: strategy engine checks oms:heartbeat on Redis DB 5
        # every 3s. If missing for 8s, engine sets _oms_available=False and
        # blocks ALL order submissions. This task keeps it alive.
        # Tighter intervals (3s write, 8s TTL) reduce the blind spot from
        # 5-15s to 3-8s during transient Redis hangs (H-06 audit fix).
        async def _write_oms_heartbeat() -> None:
            assert redis is not None
            oms_redis = await redis.get(5)
            while True:
                try:
                    await oms_redis.setex(
                        K.OMS.HEARTBEAT, 8, str(now_ms()),
                    )
                except Exception:
                    logger.warning("OMS heartbeat write failed", exc_info=True)
                await asyncio.sleep(3)

        oms_heartbeat_task = asyncio.create_task(
            _write_oms_heartbeat(), name="oms-heartbeat-writer",
        )

        # Periodic funds fetch: update FundsCache with real broker data every 15 min
        funds_fetch_task = asyncio.create_task(
            _periodic_funds_fetch(oms_gateway._funds_cache, order_router),
            name="periodic-funds-fetch",
        )

        # 6c. Outbox sweep: publish pending fill events from fills_outbox table
        # Channel handlers replicate what fill_tracker does directly — the outbox
        # catches cases where the primary publish path failed (Redis/Kafka down).
        outbox_publisher = OutboxPublisher()
        oms_gateway.set_outbox_publisher(outbox_publisher)
        if db is not None:
            outbox_publisher.set_db_pool(db.pool)

            # Redis channel: re-publish to orders:fill for engine fill processing
            async def _outbox_redis_handler(payload: str) -> None:
                assert oms_redis is not None
                await oms_redis.publish(K.OMS.ORDERS_FILL_CHANNEL, payload.encode())

            outbox_publisher.register_channel("redis", _outbox_redis_handler)

            # Kafka channel: re-publish to order-events topic
            if kafka_manager is not None:
                _km = kafka_manager

                async def _outbox_kafka_handler(payload: str) -> None:
                    import orjson as _orjson
                    data = _orjson.loads(payload)
                    await _km.publish("order-events", data, key=data.get("order_id", ""))

                outbox_publisher.register_channel("kafka", _outbox_kafka_handler)

            # EventPublisher channel: re-publish OrderFilledEvent or OrderPlacedEvent
            if event_publisher is not None:
                _ep = event_publisher

                async def _outbox_event_handler(payload: str) -> None:
                    import orjson as _orjson
                    data = _orjson.loads(payload)
                    event_type = data.get("event", "")

                    if event_type == "order_placed":
                        placed_event = OrderPlacedEvent(
                            event_id="",
                            timestamp=0,
                            order_id=data.get("order_id", ""),
                            symbol=data.get("symbol", ""),
                            user_id="",
                            algo_id=data.get("algo_id", ""),
                            side=data.get("side", ""),
                            quantity=float(data.get("quantity", 0)),
                            price=float(data.get("price", 0)),
                            order_type=data.get("order_type", "MARKET"),
                            strategy_id=data.get("strategy_id"),
                        )
                        await _ep.publish(placed_event)
                    else:
                        fill_event = OrderFilledEvent(
                            event_id="",
                            timestamp=0,
                            order_id=data.get("order_id", ""),
                            symbol=data.get("symbol", ""),
                            user_id="",
                            side=data.get("side", ""),
                            fill_quantity=float(data.get("fill_qty", 0)),
                            fill_price=float(data.get("fill_price", 0)),
                            fill_id=data.get("broker_fill_id", ""),
                            is_partial=False,
                            remaining_quantity=0.0,
                        )
                        await _ep.publish(fill_event)

                outbox_publisher.register_channel("event_publisher", _outbox_event_handler)

            outbox_sweep_task = asyncio.create_task(
                _periodic_outbox_sweep(outbox_publisher),
                name="outbox-sweep",
            )
            logger.info("Outbox sweep task started (10s interval)")

        # 7. Order subscriber: listen on orders:new (or orders:stream), submit to OMS, publish ack
        # Engine publishes orders and waits for acks on orders:ack.
        # Transport selected via BACKEND_ORDER_TRANSPORT env var (default: pubsub).
        assert oms_redis is not None
        if config.order_transport == "stream":
            order_subscriber = StreamOrderSubscriber(oms_redis, stream_key="orders:stream")
            logger.info("Order subscriber: Redis Streams (at-least-once)")
        else:
            order_subscriber = RedisOrderSubscriber(oms_redis, channel=K.OMS.ORDERS_NEW_CHANNEL)
            logger.info("Order subscriber: Redis pub/sub (default)")

        async def _order_callback(order_request) -> None:
            """Submit order to OMS gateway and publish ack to engine."""
            ack = await oms_gateway.submit_order(order_request)
            try:
                import orjson
                ack_payload = orjson.dumps({
                    "order_id": ack.order_id,
                    "strategy_id": order_request.strategy_id,
                    "status": ack.status,
                    "reason": ack.reason or "",
                })
                await oms_redis.publish(K.OMS.ORDERS_ACK_CHANNEL, ack_payload)
            except Exception:
                logger.warning("Failed to publish order ack for %s", ack.order_id)

        order_subscriber_task = asyncio.create_task(
            order_subscriber.start(_order_callback),
            name="redis-order-subscriber",
        )

        # 8. Token refresh listener: IdentityService publishes to
        # identity:token_refreshed when scout stores/refreshes a broker token.
        # React immediately instead of polling.
        if identity_service is not None:
            async def _listen_token_refreshes(app_ref: FastAPI) -> None:
                rm = getattr(app_ref.state, "redis_manager", None)
                if rm is None:
                    return
                r = await rm.get(2)
                pubsub = r.pubsub()
                await pubsub.subscribe(K.Session.TOKEN_REFRESHED_CHANNEL)
                logger.info("Subscribed to identity:token_refreshed channel")
                try:
                    while True:
                        msg = await pubsub.get_message(
                            ignore_subscribe_messages=True, timeout=1.0,
                        )
                        if msg is None:
                            await asyncio.sleep(0.1)
                            continue
                        data_raw = msg.get("data")
                        if not isinstance(data_raw, (str, bytes)):
                            continue
                        try:
                            payload = json.loads(data_raw)
                        except (json.JSONDecodeError, TypeError):
                            logger.debug("Malformed token refresh payload — skipped")
                            continue
                        bname = payload.get("broker", "")
                        if not bname:
                            continue
                        id_svc = getattr(app_ref.state, "identity_service", None)
                        if id_svc is None:
                            continue
                        sess = await id_svc.get_session(bname)
                        if sess is None or not sess.access_token:
                            continue
                        from .core.broker_auth import BrokerTokenSet as _BTS
                        existing = app_ref.state.broker_tokens.get(bname)
                        if existing and existing.access_token == sess.access_token:
                            continue  # No change
                        token_set = _BTS.from_broker_session(sess)
                        app_ref.state.broker_tokens[bname] = token_set
                        new_creds = _build_broker_creds(bname, sess)
                        try:
                            router = app_ref.state.order_router
                            await router.initialize_broker(bname, new_creds)
                            logger.info("Re-initialized broker from IdentityService: %s", bname)
                        except Exception:
                            logger.warning(
                                "Failed to re-init %s from IdentityService",
                                bname, exc_info=True,
                            )
                except asyncio.CancelledError:
                    logger.debug("Token refresh listener cancelled")
                finally:
                    await pubsub.unsubscribe(K.Session.TOKEN_REFRESHED_CHANNEL)
                    await pubsub.aclose()

            token_listener_task = asyncio.create_task(
                _listen_token_refreshes(application),
                name="broker-token-listener",
            )

    # 9. Tick relay: read tick data from Redis DB 1 pub/sub and broadcast to
    # WebSocket clients subscribed to ticks/symbols. This enables real-time
    # price updates on the frontend without polling.
    tick_relay_task: asyncio.Task[None] | None = None
    if redis is not None:
        async def _relay_ticks_to_ws() -> None:
            assert redis is not None
            tick_redis = await redis.get(1)
            pubsub = tick_redis.pubsub()
            await pubsub.psubscribe("ticks:*")
            logger.info("Tick relay: subscribed to ticks:* on Redis DB 1")
            try:
                while True:
                    msg = await pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=1.0,
                    )
                    if msg is None:
                        await asyncio.sleep(0.05)
                        continue
                    data_raw = msg.get("data")
                    if not isinstance(data_raw, (str, bytes)):
                        continue
                    try:
                        import orjson
                        tick = orjson.loads(data_raw)
                    except Exception:
                        logger.debug("Malformed tick payload — skipped")
                        continue
                    symbol = tick.get("symbol", "")
                    if not symbol:
                        continue
                    # Broadcast to symbol subscribers
                    ws_tick = {
                        "type": "tick",
                        "symbol": symbol,
                        "ltp": tick.get("price", tick.get("ltp")),
                        "volume": tick.get("volume"),
                        "timestamp": tick.get("timestamp"),
                    }
                    await in_app_notifier.broadcast_symbol(symbol, ws_tick)
            except asyncio.CancelledError:
                logger.debug("Tick relay cancelled")
            finally:
                await pubsub.punsubscribe("ticks:*")
                await pubsub.aclose()
                logger.info("Tick relay stopped")

        tick_relay_task = asyncio.create_task(
            _relay_ticks_to_ws(), name="tick-relay-to-ws",
        )

    # 10. Fill → position broadcast: when OMS publishes fills on orders:fill,
    # broadcast updated position to frontend via 'positions' WS channel.
    fill_relay_task: asyncio.Task[None] | None = None
    if redis is not None and oms_redis is not None:
        async def _relay_fills_to_positions() -> None:
            assert oms_redis is not None
            pubsub = oms_redis.pubsub()
            await pubsub.subscribe(K.OMS.ORDERS_FILL_CHANNEL)
            logger.info("Fill relay: subscribed to orders:fill for position broadcast")
            try:
                while True:
                    msg = await pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=1.0,
                    )
                    if msg is None:
                        await asyncio.sleep(0.1)
                        continue
                    data_raw = msg.get("data")
                    if not isinstance(data_raw, (str, bytes)):
                        continue
                    try:
                        fill_data = json.loads(data_raw)
                    except (json.JSONDecodeError, TypeError):
                        logger.debug("Malformed fill relay payload — skipped")
                        continue
                    # Broadcast position update to frontend
                    pos_event = {
                        "type": "position_update",
                        "symbol": fill_data.get("symbol", ""),
                        "side": fill_data.get("side", ""),
                        "fill_qty": fill_data.get("fill_qty", 0),
                        "fill_price": fill_data.get("fill_price"),
                        "strategy_id": fill_data.get("strategy_id", ""),
                        "order_id": fill_data.get("order_id", ""),
                    }
                    await in_app_notifier.broadcast_channel("positions", pos_event)
            except asyncio.CancelledError:
                logger.debug("Fill relay cancelled")
            finally:
                await pubsub.unsubscribe(K.OMS.ORDERS_FILL_CHANNEL)
                await pubsub.aclose()
                logger.info("Fill relay stopped")

        fill_relay_task = asyncio.create_task(
            _relay_fills_to_positions(), name="fill-relay-to-positions",
        )

    # 10b. Decisions feed → WebSocket: relay signal/regime events to frontend
    decisions_relay_task: asyncio.Task[None] | None = None
    if redis is not None:
        async def _relay_decisions_to_ws() -> None:
            assert redis is not None
            engine_redis = await redis.get(2, decode_responses=False)
            pubsub = engine_redis.pubsub()
            await pubsub.subscribe("decisions:feed")
            logger.info("Decisions relay: subscribed to decisions:feed (Redis DB 2)")
            _last_broadcast = 0.0
            _MIN_INTERVAL = 0.2  # 5 events/sec rate limit
            try:
                while True:
                    msg = await pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=1.0,
                    )
                    if msg is None:
                        await asyncio.sleep(0.1)
                        continue
                    data_raw = msg.get("data")
                    if not isinstance(data_raw, (str, bytes)):
                        continue
                    now = time.monotonic()
                    if now - _last_broadcast < _MIN_INTERVAL:
                        continue
                    _last_broadcast = now
                    try:
                        event = json.loads(data_raw)
                    except (json.JSONDecodeError, TypeError):
                        logger.debug("Malformed decisions payload — skipped")
                        continue
                    await in_app_notifier.broadcast_channel("decisions", event)
            except asyncio.CancelledError:
                logger.debug("Decisions relay cancelled")
            finally:
                await pubsub.unsubscribe("decisions:feed")
                await pubsub.aclose()
                logger.info("Decisions relay stopped")

        decisions_relay_task = asyncio.create_task(
            _relay_decisions_to_ws(), name="decisions-relay",
        )

    # 10c. Orders state → WebSocket: relay order lifecycle changes to frontend
    orders_state_relay_task: asyncio.Task[None] | None = None
    if redis is not None and oms_redis is not None:
        async def _relay_orders_state_to_ws() -> None:
            """Subscribe to orders:state (Redis DB 5) and broadcast to WS 'orders' channel."""
            assert oms_redis is not None
            pubsub = oms_redis.pubsub()
            await pubsub.subscribe(K.OMS.ORDERS_STATE_CHANNEL)
            logger.info("Orders-state relay: subscribed to orders:state for WS broadcast")
            try:
                while True:
                    msg = await pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=1.0,
                    )
                    if msg is None:
                        await asyncio.sleep(0.05)
                        continue
                    data_raw = msg.get("data")
                    if not isinstance(data_raw, (str, bytes)):
                        continue
                    try:
                        data = json.loads(data_raw)
                    except (json.JSONDecodeError, TypeError):
                        logger.debug("Malformed orders:state payload — skipped")
                        continue
                    event = {
                        "type": "order_state_change",
                        "order_id": data.get("order_id", ""),
                        "status": data.get("status", ""),
                        "prev_status": data.get("prev_status", ""),
                        "symbol": data.get("symbol", ""),
                        "strategy_id": data.get("strategy_id", ""),
                        "ts_ms": data.get("timestamp_ms", 0),
                    }
                    await in_app_notifier.broadcast_channel("orders", event)
            except asyncio.CancelledError:
                logger.debug("Orders-state relay cancelled")
            finally:
                await pubsub.unsubscribe(K.OMS.ORDERS_STATE_CHANNEL)
                await pubsub.aclose()
                logger.info("Orders-state relay stopped")

        orders_state_relay_task = asyncio.create_task(
            _relay_orders_state_to_ws(), name="orders-state-relay",
        )

    # 11. Arena HTTP client for paper trading proxy (forge → arena:8003)
    arena_client = httpx.AsyncClient(
        base_url=config.arena_url,
        timeout=httpx.Timeout(30.0, connect=5.0),
    )
    application.state.arena_client = arena_client

    logger.info("Backend API ready on :%d", config.api_port)
    yield

    # ── Graceful shutdown ──────────────────────────────────────────────
    # Order matters: stop accepting new work -> drain in-flight -> close connections
    logger.info("Backend API shutting down gracefully...")

    # 1. Activate kill switch to reject new orders during shutdown
    if oms_gateway is not None:
        try:
            await oms_gateway.activate_kill_switch(
                triggered_by="system:shutdown", reason="Service shutting down"
            )
        except Exception:
            logger.warning("Kill switch activation during shutdown failed")

    # 2. Shutdown broker adapters
    if order_router is not None:
        try:
            await order_router.shutdown()
        except Exception:
            logger.warning("Order router shutdown failed")

    # 3. Stop reconciliation periodic task + update listener
    if oms_gateway is not None:
        try:
            await oms_gateway.reconciliation.stop_periodic()
            await oms_gateway.stop_update_listener()
        except Exception:
            logger.warning("Reconciliation stop failed")

    # 4. Cancel session revoke listener + OMS heartbeat
    if session_revoke_listener_task is not None:
        session_revoke_listener_task.cancel()
        with suppress(asyncio.CancelledError):
            await session_revoke_listener_task
        session_revoke_listener_task = None
    if oms_heartbeat_task is not None:
        oms_heartbeat_task.cancel()
        with suppress(asyncio.CancelledError):
            await oms_heartbeat_task
        oms_heartbeat_task = None
    if funds_fetch_task is not None:
        funds_fetch_task.cancel()
        with suppress(asyncio.CancelledError):
            await funds_fetch_task
        funds_fetch_task = None
    if order_subscriber is not None:
        await order_subscriber.stop()
    if order_subscriber_task is not None:
        order_subscriber_task.cancel()
        with suppress(asyncio.CancelledError):
            await order_subscriber_task
        order_subscriber_task = None
    if token_listener_task is not None:
        token_listener_task.cancel()
        with suppress(asyncio.CancelledError):
            await token_listener_task
        token_listener_task = None
    if outbox_sweep_task is not None:
        outbox_sweep_task.cancel()
        with suppress(asyncio.CancelledError):
            await outbox_sweep_task
        outbox_sweep_task = None
    if tick_relay_task is not None:
        tick_relay_task.cancel()
        with suppress(asyncio.CancelledError):
            await tick_relay_task
    if fill_relay_task is not None:
        fill_relay_task.cancel()
        with suppress(asyncio.CancelledError):
            await fill_relay_task
    if decisions_relay_task is not None:
        decisions_relay_task.cancel()
        with suppress(asyncio.CancelledError):
            await decisions_relay_task
    if orders_state_relay_task is not None:
        orders_state_relay_task.cancel()
        with suppress(asyncio.CancelledError):
            await orders_state_relay_task

    # 5. Disconnect all WebSocket clients
    await in_app_notifier.disconnect_all()

    # 6. Stop event publisher + Kafka producer
    if event_publisher is not None:
        await event_publisher.stop()
    if kafka_manager is not None:
        await kafka_manager.stop()

    # 7. Close arena HTTP client
    if arena_client is not None:
        await arena_client.aclose()

    # 8. Close Redis connections
    if redis is not None:
        await redis.close_all()

    # 9. Close database pool (after Redis so any pending DB-backed ops complete)
    if db is not None:
        await db.close()

    # 10. Flush remaining OTel spans
    shutdown_tracing()

    logger.info("Backend API stopped")


# Module-level config for app construction (before lifespan runs)
_startup_config = BackendConfig()

# Disable OpenAPI docs in production (OWASP FASTAPI-OPENAPI-001)
_is_dev = _startup_config.environment.lower() in ("development", "dev", "local", "test")
app = FastAPI(
    title="Chetak Trading Platform",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/api/docs" if _is_dev else None,
    redoc_url="/api/redoc" if _is_dev else None,
    openapi_url="/api/openapi.json" if _is_dev else None,
)
app.mount("/metrics", make_asgi_app())

# CORS — origins from BackendConfig (comma-separated)
_cors_origins = [o.strip() for o in _startup_config.cors_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Trading-PIN", "X-CSRF-Token", "traceparent", "X-Request-ID"],
)

# Middleware ordering (outermost first):
# SecurityHeaders -> IPWhitelist -> ServiceAuth -> Tracing -> Audit -> CSRF -> RequestLogging
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(IPWhitelistMiddleware)
app.add_middleware(ServiceAuthMiddleware)
app.add_middleware(TracingMiddleware)
app.add_middleware(AuditMiddleware)
app.add_middleware(CSRFMiddleware)
app.add_middleware(RequestLoggingMiddleware)

# ── Structured Exception Handlers ─────────────────────────────────────────────
# Context7 recommendation: capture validation errors with request body for debugging


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return structured 422 with error details for API consumers."""
    logger.warning(
        "Validation error on %s %s: %s",
        request.method,
        request.url.path,
        exc.errors(),
    )
    errors = []
    for err in exc.errors():
        clean = {k: (str(v) if not isinstance(v, (str, int, float, bool, list, dict, type(None))) else v) for k, v in err.items()}
        if "ctx" in err and isinstance(err["ctx"], dict):
            clean["ctx"] = {k: str(v) for k, v in err["ctx"].items()}
        errors.append(clean)
    return JSONResponse(
        status_code=422,
        content={
            "error": "validation_error",
            "detail": errors,
            "path": request.url.path,
        },
    )


# Register domain-specific exception handlers (ChetakError hierarchy)
from .core.error_handling import register_exception_handlers

register_exception_handlers(app)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all for unhandled exceptions -- log and return 500."""
    logger.exception(
        "Unhandled exception on %s %s",
        request.method,
        request.url.path,
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_server_error",
            "detail": "An unexpected error occurred. Please try again later.",
            "path": request.url.path,
        },
    )


# API v1 routes
from .api.v1.router import api_router

app.include_router(api_router)


@app.get("/healthz", tags=["infra"])
async def healthz():
    """Kubernetes / load-balancer health probe."""
    db_ok = False
    if db is not None:
        db_ok = await db.health_check()
    redis_ok = redis is not None
    healthy = db_ok and redis_ok
    return {
        "status": "ok" if healthy else "degraded",
        "db": "ok" if db_ok else "unavailable",
        "redis": "ok" if redis_ok else "unavailable",
    }


@app.get("/api/v1/debug/pool-stats", tags=["infra"])
async def pool_stats():
    """Connection pool utilization (admin monitoring only)."""
    return db.pool_stats() if db is not None else {"status": "disconnected"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Frontend WebSocket bridge endpoint.

    Expected first message:
      {"type":"auth","token":"<jwt>","protocol_version":"1.1"}
    """
    await websocket.accept()
    authed_username = ""
    ws_session_id = str(uuid.uuid4())
    protocol_version = "1.1"
    try:
        init_message = await websocket.receive_json()
        init_request_id = str(init_message.get("request_id") or str(uuid.uuid4()))
        if init_message.get("type") != "auth" or not init_message.get("token"):
            await websocket.send_json(ws_envelope("error", {"message": "auth_required"}, request_id=init_request_id))
            await websocket.close(code=1008)
            return

        try:
            payload = auth_module.verify_token(str(init_message["token"]))
        except Exception:
            await websocket.send_json(
                ws_envelope("error", {"message": "invalid_or_expired_token"}, request_id=init_request_id),
            )
            await websocket.close(code=1008)
            return
        authed_username = str(payload.get("sub", ""))
        protocol_version = str(init_message.get("protocol_version", "1.1"))
        try:
            await in_app_notifier.connect(websocket, authed_username)
        except ConnectionRefusedError as e:
            await websocket.send_json(ws_envelope("error", {"message": str(e)}, request_id=init_request_id))
            await websocket.close(code=1013)  # Try Again Later
            return
        if redis is not None:
            sessions_redis = await redis.get(2)
            exp_raw = payload.get("exp")
            ttl_seconds = 15 * 60
            if isinstance(exp_raw, (int, float)):
                ttl_seconds = max(60, int(exp_raw - time.time()))
            await sessions_redis.setex(
                f"ws:session:{ws_session_id}",
                ttl_seconds,
                authed_username or "anonymous",
            )
            await sessions_redis.sadd(f"ws:user_sessions:{authed_username}", ws_session_id)
            await sessions_redis.expire(f"ws:user_sessions:{authed_username}", ttl_seconds)
        auth_ack = ws_envelope(
            "auth_ok",
            {"session_id": ws_session_id, "username": authed_username},
            request_id=init_request_id,
            protocol_version=protocol_version,
        )
        # Backward-compatible top-level field for existing clients/doc examples.
        auth_ack["session_id"] = ws_session_id
        await websocket.send_json(auth_ack)

        while True:
            message = await websocket.receive_json()
            msg_type = message.get("type")
            request_id = str(message.get("request_id") or str(uuid.uuid4()))
            if msg_type == "ping":
                await websocket.send_json(
                    ws_envelope("pong", {"status": "ok"}, request_id=request_id, protocol_version=protocol_version)
                )
                continue

            if msg_type == "subscribe":
                channel = str(message.get("channel", "")).strip()
                if channel:
                    await in_app_notifier.subscribe_channel(websocket, channel)
                symbols = message.get("symbols") or []
                if isinstance(symbols, list):
                    await in_app_notifier.subscribe_symbols(websocket, [str(s) for s in symbols])
                await websocket.send_json(
                    ws_envelope(
                        "subscribed",
                        {"channel": channel, "symbols": symbols},
                        request_id=request_id,
                        protocol_version=protocol_version,
                    )
                )
                continue

            if msg_type == "unsubscribe":
                channel = str(message.get("channel", "")).strip()
                if channel:
                    await in_app_notifier.unsubscribe_channel(websocket, channel)
                symbols = message.get("symbols") or []
                if isinstance(symbols, list):
                    await in_app_notifier.unsubscribe_symbols(websocket, [str(s) for s in symbols])
                await websocket.send_json(
                    ws_envelope(
                        "unsubscribed",
                        {"channel": channel, "symbols": symbols},
                        request_id=request_id,
                        protocol_version=protocol_version,
                    )
                )
                continue

            await websocket.send_json(
                ws_envelope(
                    "error",
                    {"message": "unsupported_message"},
                    request_id=request_id,
                    protocol_version=protocol_version,
                )
            )
    except WebSocketDisconnect:
        logger.debug("WebSocket client disconnected: user=%s session=%s", authed_username, ws_session_id)
    except Exception:
        logger.exception("WebSocket session error", extra={"user": authed_username})
    finally:
        if redis is not None and authed_username:
            sessions_redis = await redis.get(2)
            await sessions_redis.delete(f"ws:session:{ws_session_id}")
            await sessions_redis.srem(f"ws:user_sessions:{authed_username}", ws_session_id)
        await in_app_notifier.disconnect(websocket)

# Health endpoint
@app.get("/health")
async def health() -> dict:
    """Liveness probe."""
    return {"status": "alive", "service": "backend", "pod": 5}


@app.get("/ready")
async def readiness() -> dict:
    """Readiness probe."""
    ready = db is not None and redis is not None
    status_code = 200 if ready else 503
    return JSONResponse(
        content={"ready": ready, "db": db is not None, "redis": redis is not None},
        status_code=status_code,
    )
