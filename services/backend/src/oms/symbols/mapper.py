import asyncio
import json
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)

class CanonicalSymbolMapper:
    """Zero-Latency Distributed Lock-Free L1 Cache for symbol resolution.
    
    Loads broker tokens from Redis into standard Python dicts on boot.
    Subscribes to 'instruments:updated' Pub/Sub to hot-swap the internal dict 
    during market hours without blocking the hot path.
    """

    def __init__(self, redis_manager) -> None:
        self._redis_manager = redis_manager
        
        # Local L1 Cache: canonical_symbol -> {broker: broker_token}
        # Example: "NSE:NIFTY50" -> {"zerodha": "738561", "upstox": "NSE_EQ|INE002A01018"}
        self._local_map: Dict[str, Dict[str, str]] = {}
        
        self._pubsub_task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        """Hydrate L1 cache and start listening for updates."""
        await self._hydrate_cache()
        
        self._pubsub_task = asyncio.create_task(
            self._listen_for_updates(),
            name="symbol-mapper-pubsub"
        )
        logger.info("CanonicalSymbolMapper started. Running zero-latency L1 cache.")

    async def _hydrate_cache(self) -> None:
        """Perform a mass fetch from Redis to populate the dictionary."""
        r = await self._redis_manager.get(3)  # Use DB 3 as per InstrumentSyncer
        
        new_map: Dict[str, Dict[str, str]] = {}
        # Fetch all instrument keys using SCAN (non-blocking, O(1) per call)
        keys: list = []
        async for k in r.scan_iter(match="instruments:*", count=200):
            keys.append(k)
        
        if not keys:
            logger.warning("No instruments found in Redis. Cache is empty.")
            self._local_map = new_map
            return

        # Fetch broker_tokens for all keys using pipeline
        pipe = r.pipeline(transaction=False)
        for k in keys:
            pipe.hget(k, "broker_tokens")
        
        results = await pipe.execute()
        
        for k, tokens_json in zip(keys, results):
            # Key format: instruments:EXCHANGE:SYMBOL -> "NSE:NIFTY50"
            # RedisManager.get() returns decoded strings by default (decode_responses=True)
            key_str = k if isinstance(k, str) else k.decode("utf-8")
            parts = key_str.split(":", 1)
            if len(parts) == 2 and tokens_json:
                canonical_symbol = parts[1]
                try:
                    token_str = tokens_json if isinstance(tokens_json, str) else tokens_json.decode("utf-8")
                    new_map[canonical_symbol] = json.loads(token_str)
                except json.JSONDecodeError:
                    logger.error(f"Failed to decode broker_tokens for {canonical_symbol}")

        # Atomic pointer swap due to Python GIL
        self._local_map = new_map
        logger.info(f"Hydrated L1 Cache with {len(self._local_map)} symbols.")

    async def _listen_for_updates(self) -> None:
        """Background daemon to hot-swap dictionary upon receiving updates."""
        r = await self._redis_manager.get(3)
        pubsub = r.pubsub()
        await pubsub.subscribe("instruments:updated")
        
        try:
            async for message in pubsub.listen():
                if message["type"] == "message":
                    logger.info("Received instruments:updated signal. Hot-swapping L1 cache...")
                    await self._hydrate_cache()
        except asyncio.CancelledError:
            logger.info("CanonicalSymbolMapper Pub/Sub listener cancelled.")
        finally:
            await pubsub.unsubscribe("instruments:updated")

    async def stop(self) -> None:
        if self._pubsub_task and not self._pubsub_task.done():
            self._pubsub_task.cancel()
            try:
                await self._pubsub_task
            except asyncio.CancelledError:
                pass
        self._local_map.clear()
        
    def get_broker_symbol(self, canonical_symbol: str, target_broker: str) -> str:
        """Perform O(1) in-memory lookup to map symbol to broker target.
        
        Returns the original symbol if mapping is not found, ensuring 
        fallback compatibility for direct broker orders.
        """
        mapping = self._local_map.get(canonical_symbol)
        if mapping and target_broker in mapping:
            return mapping[target_broker]
        
        return canonical_symbol
