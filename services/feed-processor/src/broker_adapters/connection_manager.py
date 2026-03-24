"""BrokerConnectionManager -- orchestrates all broker WebSocket connections.

Responsibilities:
  * Start / stop broker adapters based on ``FEED_*_ENABLED`` flags
  * Inject a **single** asyncio.Queue so all adapters funnel ticks into
    one unified stream (consumed by the TieredDispatcher)
  * Track per-broker health for the /health endpoint and Prometheus
  * Symbol-to-broker routing via a configurable mapping
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import TYPE_CHECKING

from chetak_infra_common import BrokerSession, IdentityService

from ..config import (
    FeedConfig,
    FyersCredentials,
    ShoonyaCredentials,
    UpstoxCredentials,
    ZerodhaCredentials,
)
from ..models import BrokerHealth, NormalizedTick
from .base import BrokerAdapterBase

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


class BrokerConnectionManager:
    """Manage lifecycle of all enabled broker adapters in a single pod.

    Usage::

        mgr = BrokerConnectionManager(config, loop)
        await mgr.start()
        # ...
        tick = await mgr.get_tick()   # blocks until a tick arrives
        # ...
        await mgr.stop()
    """

    def __init__(
        self,
        config: FeedConfig,
        loop: asyncio.AbstractEventLoop,
    ) -> None:
        self._config = config
        self._loop = loop
        self._adapters: dict[str, BrokerAdapterBase] = {}
        self._tick_queue: asyncio.Queue[NormalizedTick] = asyncio.Queue(
            maxsize=config.tick_buffer_size,
        )
        # symbol -> broker name  (populated by subscribe)
        self._symbol_broker_map: dict[str, str] = {}
        # Dedup: track already-subscribed symbols to avoid duplicate broker calls
        self._subscribed_symbols: set[str] = set()
        # Shared broker token cache (IdentityService) -- set via set_identity_service()
        self._identity: IdentityService | None = None

    def set_identity_service(self, identity: IdentityService) -> None:
        """Inject IdentityService for cross-service broker token sharing."""
        self._identity = identity

    # ── Lifecycle ──────────────────────────────────────────────────────

    async def start(self) -> None:
        """Instantiate and connect every enabled broker adapter."""
        if self._config.fyers_enabled:
            await self._start_broker("fyers")
        if self._config.zerodha_enabled:
            await self._start_broker("zerodha")
        if self._config.upstox_enabled:
            await self._start_broker("upstox")
        if self._config.shoonya_enabled:
            await self._start_broker("shoonya")

        if not self._adapters:
            logger.warning(
                "No broker adapters enabled.  Set FEED_*_ENABLED=true "
                "for at least one broker."
            )

    async def _start_broker(self, name: str) -> None:
        """Create adapter, inject queue, connect.

        Errors are caught per-broker so one failure doesn't block the rest.
        """
        try:
            adapter = self._create_adapter(name)
            adapter.set_tick_queue(self._tick_queue)
            creds = self._load_credentials(name)
            adapter.store_credentials(creds)

            # Credential refresher that also updates IdentityService on reconnect
            def _refresher_with_identity(n: str = name) -> dict:
                fresh_creds = self._load_credentials(n)
                if self._identity is not None and fresh_creds.get("access_token"):
                    meta = self._build_broker_metadata(n, fresh_creds)
                    session = BrokerSession(
                        broker=n,
                        access_token=fresh_creds["access_token"],
                        expires_at=time.time() + 86400,
                        leased_by="scout",
                        metadata=meta,
                    )
                    asyncio.run_coroutine_threadsafe(
                        self._identity.store_session(session), self._loop,
                    )
                return fresh_creds

            adapter.set_credential_refresher(_refresher_with_identity)

            # Register async refresher for proactive IdentityService refresh loop
            if self._identity is not None:
                async def _async_refresher(broker_name: str = name) -> dict[str, str]:
                    fresh = await self._loop.run_in_executor(
                        None, self._load_credentials, broker_name,
                    )
                    token = fresh.get("access_token", "")
                    if token and self._identity is not None:
                        meta = self._build_broker_metadata(broker_name, fresh)
                        session = BrokerSession(
                            broker=broker_name,
                            access_token=token,
                            expires_at=time.time() + 86400,
                            leased_by="scout",
                            metadata=meta,
                        )
                        await self._identity.store_session(session)
                    return {"access_token": token, "expires_at": str(time.time() + 86400)}

                self._identity.register_refresher(name, _async_refresher)

            logger.info("Starting %s adapter...", name)
            # SDK connect() is blocking -- run in thread pool
            await self._loop.run_in_executor(None, adapter.connect, creds)
            self._adapters[name] = adapter
            logger.info("%s adapter connected", name)

            # Store token in IdentityService for cross-service sharing (forge)
            await self._store_broker_session(name, creds, adapter)
        except Exception:
            logger.exception("Failed to start %s adapter -- skipping", name)

    async def stop(self) -> None:
        """Disconnect all broker adapters (graceful shutdown)."""
        for name, adapter in self._adapters.items():
            logger.info("Disconnecting %s...", name)
            try:
                await self._loop.run_in_executor(None, adapter.disconnect)
                logger.info("%s disconnected", name)
            except Exception:
                logger.exception("Error disconnecting %s", name)

    # ── Subscription ───────────────────────────────────────────────────

    async def subscribe(
        self,
        symbols: list[str],
        broker_map: dict[str, str] | None = None,
        mode: str = "MODE_L2_FULL",
    ) -> None:
        """Subscribe to symbols, routing each to its assigned broker.

        Args:
            symbols: List of canonical symbols (e.g. ``["NSE:RELIANCE-EQ"]``).
            broker_map: Optional ``{symbol: broker_name}`` override.
                If *None*, symbols are distributed round-robin across
                connected adapters.
            mode: Subscription mode (e.g., "MODE_L1_QUOTE" or "MODE_L2_FULL").
        """
        # Filter out already-subscribed symbols
        new_symbols = [s for s in symbols if s not in self._subscribed_symbols]
        if not new_symbols:
            logger.debug("All %d symbols already subscribed, skipping", len(symbols))
            return

        if broker_map:
            self._symbol_broker_map.update(broker_map)
        else:
            # Round-robin distribution
            adapter_names = list(self._adapters.keys())
            if not adapter_names:
                logger.error("No adapters connected; cannot subscribe")
                return
            for i, sym in enumerate(new_symbols):
                self._symbol_broker_map[sym] = adapter_names[
                    i % len(adapter_names)
                ]

        # Group symbols per broker then subscribe
        per_broker: dict[str, list[str]] = {}
        for sym in new_symbols:
            broker = self._symbol_broker_map.get(sym)
            if broker and broker in self._adapters:
                per_broker.setdefault(broker, []).append(sym)

        for broker_name, syms in per_broker.items():
            adapter = self._adapters[broker_name]
            await self._loop.run_in_executor(None, adapter.subscribe, syms, mode)
            self._subscribed_symbols.update(syms)
            logger.info("[%s] Subscribed to %d symbols in %s mode", broker_name, len(syms), mode)

    async def resubscribe_all(
        self,
        symbols: list[str],
        mode: str = "MODE_L2_FULL",
    ) -> None:
        """Replace ALL subscriptions with the given symbol list.

        Unlike ``subscribe()`` which filters already-subscribed symbols,
        this passes the FULL list to each broker adapter.  Fyers SDK
        ``subscribe()`` REPLACES the entire subscription set on each call,
        so this method must always send the complete list.

        Resets ``_subscribed_symbols`` to exactly the new set.
        """
        if not symbols:
            return

        adapter_names = list(self._adapters.keys())
        if not adapter_names:
            logger.error("No adapters connected; cannot resubscribe")
            return

        # Rebuild broker map: round-robin distribution
        new_broker_map: dict[str, str] = {}
        per_broker: dict[str, list[str]] = {}
        for i, sym in enumerate(symbols):
            broker = adapter_names[i % len(adapter_names)]
            new_broker_map[sym] = broker
            per_broker.setdefault(broker, []).append(sym)

        # Subscribe via each adapter (full replace -- no dedup filtering)
        for broker_name, syms in per_broker.items():
            adapter = self._adapters[broker_name]
            try:
                await self._loop.run_in_executor(None, adapter.subscribe, syms, mode)
            except Exception:
                logger.warning(
                    "resubscribe_all failed for %s", broker_name, exc_info=True,
                )

        # RESET tracker to exactly the new set (not additive)
        self._subscribed_symbols = set(symbols)
        self._symbol_broker_map = new_broker_map
        logger.info(
            "Resubscribed ALL: %d symbols across %d brokers",
            len(symbols),
            len(self._adapters),
        )

    async def unsubscribe(self, symbols: list[str]) -> None:
        """Unsubscribe from symbols, routing to the correct broker adapters."""
        per_broker: dict[str, list[str]] = {}
        for sym in symbols:
            broker = self._symbol_broker_map.get(sym)
            if broker and broker in self._adapters:
                per_broker.setdefault(broker, []).append(sym)

        for broker_name, syms in per_broker.items():
            adapter = self._adapters[broker_name]
            await self._loop.run_in_executor(None, adapter.unsubscribe, syms)
            logger.info("[%s] Unsubscribed from %d symbols", broker_name, len(syms))

        self._subscribed_symbols -= set(symbols)
        for sym in symbols:
            self._symbol_broker_map.pop(sym, None)

    def inject_redis(self, redis_client) -> None:
        """Inject Redis client into all adapters for order update forwarding."""
        for adapter in self._adapters.values():
            adapter.set_redis(redis_client)

    # ── Tick consumption ───────────────────────────────────────────────

    async def get_tick(self) -> NormalizedTick:
        """Block until the next tick is available from any broker."""
        return await self._tick_queue.get()

    @property
    def tick_queue(self) -> asyncio.Queue[NormalizedTick]:
        """Direct access to the shared tick queue (used by dispatcher)."""
        return self._tick_queue

    # ── Health ─────────────────────────────────────────────────────────

    def get_health(self) -> dict[str, BrokerHealth]:
        return {
            name: adapter.get_health()
            for name, adapter in self._adapters.items()
        }

    @property
    def connected_brokers(self) -> list[str]:
        return [
            name
            for name, adapter in self._adapters.items()
            if adapter.is_connected()
        ]

    def get_primary_adapter(self) -> BrokerAdapterBase | None:
        """Return the first connected adapter, or first adapter if none connected."""
        for adapter in self._adapters.values():
            if adapter.is_connected():
                return adapter
        # Fallback: return first adapter even if not yet connected
        return next(iter(self._adapters.values()), None)

    # ── IdentityService helpers ──────────────────────────────────────────

    @staticmethod
    def _build_broker_metadata(name: str, creds: dict) -> dict[str, str]:
        """Extract broker-specific metadata forge needs for adapter init."""
        meta: dict[str, str] = {}
        if name == "fyers":
            meta["app_id"] = creds.get("client_id", "")
        elif name in ("zerodha", "upstox"):
            meta["api_key"] = creds.get("api_key", "")
            meta["api_secret"] = creds.get("api_secret", "")
        elif name == "shoonya":
            meta["user_id"] = creds.get("user_id", "")
        return meta

    async def _store_broker_session(
        self, name: str, creds: dict, adapter: BrokerAdapterBase,
    ) -> None:
        """Store broker session in IdentityService for cross-service sharing."""
        if self._identity is None:
            return
        token = creds.get("access_token", "")
        if name == "shoonya":
            token = getattr(adapter, "_session_token", "")
        if not token:
            return
        meta = self._build_broker_metadata(name, creds)
        session = BrokerSession(
            broker=name,
            access_token=token,
            expires_at=time.time() + 86400,  # 24h default
            leased_by="scout",
            metadata=meta,
        )
        await self._identity.store_session(session)
        logger.info("[%s] Token stored in IdentityService for forge", name)

    # ── Internal helpers ───────────────────────────────────────────────

    def _create_adapter(self, name: str) -> BrokerAdapterBase:
        """Factory: instantiate the correct adapter class."""
        # Deferred imports to avoid loading unused SDK libraries
        if name == "fyers":
            from .fyers_adapter import FyersAdapter

            return FyersAdapter(self._loop)
        if name == "zerodha":
            from .zerodha_adapter import ZerodhaAdapter

            return ZerodhaAdapter(self._loop)
        if name == "upstox":
            from .upstox_adapter import UpstoxAdapter

            return UpstoxAdapter(self._loop)
        if name == "shoonya":
            from .shoonya_adapter import ShoonyaAdapter

            return ShoonyaAdapter(self._loop)
        raise ValueError(f"Unknown broker: {name}")

    @staticmethod
    def _load_credentials(name: str) -> dict:
        """Load broker credentials from environment variables.

        For Fyers: if ``access_token`` is empty but auto-login credentials
        (``fy_id``, ``totp_key``, ``pin``) are set, runs the 6-step TOTP
        auto-login to generate a fresh token.
        """
        if name == "fyers":
            creds = FyersCredentials()
            access_token = creds.access_token

            # Auto-login if no pre-configured token
            if not access_token and creds.fy_id and creds.totp_key and creds.pin:
                logger.info("[fyers] No access_token -- running auto-login...")
                from .fyers_auth import generate_fyers_token

                access_token = generate_fyers_token(
                    client_id=creds.client_id,
                    secret_key=creds.secret_key,
                    fy_id=creds.fy_id,
                    totp_key=creds.totp_key,
                    pin=creds.pin,
                    redirect_uri=creds.redirect_uri,
                    app_type=creds.app_type,
                )
                logger.info("[fyers] Auto-login successful -- token obtained")

            return {
                "access_token": access_token,
                "client_id": creds.client_id,
            }
        if name == "zerodha":
            creds = ZerodhaCredentials()
            if not creds.access_token:
                logger.warning(
                    "[zerodha] No ZERODHA_ACCESS_TOKEN set. "
                    "Generate via backend OAuth: "
                    "GET /api/v1/brokers/zerodha/auth-url -> browser login -> "
                    "POST /api/v1/brokers/zerodha/exchange-token"
                )
            return {
                "api_key": creds.api_key,
                "access_token": creds.access_token,
                "api_secret": creds.api_secret,
            }
        if name == "upstox":
            creds = UpstoxCredentials()
            access_token = creds.access_token

            # Auto-login if no pre-configured token and TOTP credentials are set
            if (
                not access_token
                and creds.mobile_number
                and creds.totp_secret
                and creds.pin
                and creds.api_key
            ):
                logger.info("[upstox] No access_token -- running auto-login...")
                try:
                    from .upstox_auth import generate_upstox_token

                    access_token = generate_upstox_token(
                        api_key=creds.api_key,
                        api_secret=creds.api_secret,
                        mobile_number=creds.mobile_number,
                        password=creds.password,
                        pin=creds.pin,
                        totp_secret=creds.totp_secret,
                        redirect_uri=creds.redirect_uri,
                    )
                    logger.info("[upstox] Auto-login successful -- token obtained")
                except ImportError:
                    logger.warning(
                        "[upstox] curl_cffi not installed -- auto-login unavailable. "
                        "Install via: pip install curl_cffi"
                    )
                except Exception:
                    logger.exception("[upstox] Auto-login failed")
            elif not access_token:
                logger.warning(
                    "[upstox] No UPSTOX_ACCESS_TOKEN set and auto-login "
                    "credentials incomplete. Either set the token manually or "
                    "provide UPSTOX_MOBILE_NUMBER, UPSTOX_PASSWORD, UPSTOX_PIN, "
                    "UPSTOX_TOTP_SECRET, UPSTOX_API_KEY, UPSTOX_API_SECRET. "
                    "Alternatively: GET /api/v1/brokers/upstox/auth-url -> "
                    "browser -> POST /api/v1/brokers/upstox/exchange-token"
                )

            return {
                "access_token": access_token,
                "api_key": creds.api_key,
                "api_secret": creds.api_secret,
                "api_version": creds.api_version,
            }
        if name == "shoonya":
            creds = ShoonyaCredentials()
            if not creds.user_id or not creds.totp_secret:
                logger.warning(
                    "[shoonya] Missing SHOONYA_USER_ID or SHOONYA_TOTP_SECRET. "
                    "Shoonya uses headless TOTP auto-login (like Fyers) -- "
                    "all credential fields must be set in .env"
                )
            return {
                "user_id": creds.user_id,
                "password": creds.password,
                "vendor_code": creds.vendor_code,
                "api_secret": creds.api_secret,
                "totp_secret": creds.totp_secret,
                "imei": creds.imei,
            }
        raise ValueError(f"Unknown broker: {name}")
