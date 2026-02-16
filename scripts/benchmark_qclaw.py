"""
QCLAW Benchmark Script.

Simulates high-frequency order placement and measures system latency.
Tests the full pipeline: API -> Kafka -> Consumer -> Redis Projection.

Usage:
    python scripts/benchmark_qclaw.py --orders 1000 --rate 100
"""

import asyncio
import time
import uuid
import random
import logging
import argparse
import statistics
from dataclasses import dataclass

import aiohttp
import redis.asyncio as redis

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("benchmark")

# Configuration
API_URL = "http://localhost:8000/api/v1"
REDIS_URL = "redis://localhost:6379/5"  # Projection Redis
AUTH_TOKEN = "mock_token"  # Replace with valid JWT in real run

@dataclass
class LatencyStats:
    api_latencies: list[float]
    e2e_latencies: list[float]
    errors: int = 0

async def submit_order(session: aiohttp.ClientSession, order_id: str) -> float | None:
    """Submit a single order and return API latency (ms)."""
    start_time = time.perf_counter()
    
    payload = {
        "symbol": "NSE:NIFTY50-TEST",
        "side": "BUY",
        "quantity": 100,
        "price": 100.5,
        "order_type": "LIMIT",
        "algo_id": "LEGACY_MANUAL",  # SEBI Compliance
        "idempotency_key": order_id
    }
    
    try:
        async with session.post(f"{API_URL}/orders/", json=payload) as response:
            if response.status == 200:
                end_time = time.perf_counter()
                return (end_time - start_time) * 1000
            else:
                logger.error(f"Order failed: {response.status}")
                return None
    except Exception as e:
        logger.error(f"Request failed: {e}")
        return None

async def monitor_projections(redis_client: redis.Redis, order_ids: set[str], stats: LatencyStats):
    """Monitor Redis for order updates to calculate E2E latency."""
    logger.info("Starting projection monitor...")
    start_times = {oid: time.perf_counter() for oid in order_ids}
    
    # We poll redis for updates (in production use PubSub)
    while order_ids:
        # Check a batch of orders
        # Real implementation would be smarter, here we essentially poll
        # checking "open_orders:user_id" would be better if we had user_id
        # For benchmark, we assume we know the keys `order_details:{oid}`
        
        pipeline = redis_client.pipeline()
        check_list = list(order_ids)[:100] # Check 100 at a time
        
        for oid in check_list:
            pipeline.exists(f"order_details:{oid}")
            
        results = await pipeline.execute()
        
        now = time.perf_counter()
        
        for oid, exists in zip(check_list, results):
            if exists:
                latency = (now - start_times[oid]) * 1000
                stats.e2e_latencies.append(latency)
                order_ids.remove(oid)
        
        await asyncio.sleep(0.01) # Sleep 10ms

async def run_benchmark(num_orders: int, rate: int):
    """Run the benchmark."""
    logger.info(f"Starting benchmark: {num_orders} orders @ {rate} orders/sec")
    
    stats = LatencyStats([], [])
    redis_client = redis.Redis.from_url(REDIS_URL)
    
    order_ids = {str(uuid.uuid4()) for _ in range(num_orders)}
    
    # Start monitor
    monitor_task = asyncio.create_task(monitor_projections(redis_client, order_ids.copy(), stats))
    
    # Start submission
    async with aiohttp.ClientSession(headers={"Authorization": f"Bearer {AUTH_TOKEN}"}) as session:
        for i, oid in enumerate(order_ids):
            # Throttle
            if i > 0 and i % rate == 0:
                await asyncio.sleep(1.0)
                
            task = asyncio.create_task(submit_order(session, oid))
            # measure API latency individually
            
            # Simple flow: wait for API ack (not ideal for high throughput generator, better to define fire-and-forget or callback)
            # For simplicity, we await here which throttles us.
            # To hit target rate, we should spawn tasks.
            
            # Simplified: just await for accurate individual API latency measurement
            latency = await task
            if latency:
                stats.api_latencies.append(latency)
            else:
                stats.errors += 1
                
    # Wait for monitor to finish (with timeout)
    try:
        await asyncio.wait_for(monitor_task, timeout=10.0)
    except asyncio.TimeoutError:
        logger.warning("Monitor timed out - not all orders reached projection")
        
    await redis_client.close()
    
    # Report
    print_report(stats)

def print_report(stats: LatencyStats):
    print("\n" + "="*50)
    print("BENCHMARK RESULTS")
    print("="*50)
    print(f"Total Requests: {len(stats.api_latencies) + stats.errors}")
    print(f"Errors:         {stats.errors}")
    
    if stats.api_latencies:
        print("\nAPI Latency (Order Ack):")
        print(f"  Mean:   {statistics.mean(stats.api_latencies):.2f} ms")
        print(f"  Median: {statistics.median(stats.api_latencies):.2f} ms")
        print(f"  P99:    {statistics.quantiles(stats.api_latencies, n=100)[-1]:.2f} ms")
        
    if stats.e2e_latencies:
        print("\nEnd-to-End Latency (Projection Update):")
        print(f"  Mean:   {statistics.mean(stats.e2e_latencies):.2f} ms")
        print(f"  Median: {statistics.median(stats.e2e_latencies):.2f} ms")
        print(f"  P99:    {statistics.quantiles(stats.e2e_latencies, n=100)[-1]:.2f} ms")
    
    print("="*50 + "\n")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--orders", type=int, default=100)
    parser.add_argument("--rate", type=int, default=10)
    args = parser.parse_args()
    
    asyncio.run(run_benchmark(args.orders, args.rate))
