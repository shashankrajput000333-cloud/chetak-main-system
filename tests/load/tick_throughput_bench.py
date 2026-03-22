"""Strategy engine tick processing throughput benchmark.

Measures how many ticks/sec the engine can process with deployed strategies.
Runs entirely in-process (no Redis/gRPC needed).

Usage:
    python tests/load/tick_throughput_bench.py
    python tests/load/tick_throughput_bench.py --strategies 5 --ticks 50000 --symbols 20
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
import time

from chetak_config_common.clock import now_ms

# Add strategy-engine to path
sys.path.insert(0, "services/strategy-engine")

from src.config import EngineConfig  # noqa: E402
from src.engine import StrategyExecutionEngine  # noqa: E402
from src.models import NormalizedTick, StrategyConfig  # noqa: E402

SYMBOLS = [
    "NSE:RELIANCE", "NSE:TCS", "NSE:INFY", "NSE:HDFC", "NSE:ICICIBANK",
    "NSE:SBIN", "NSE:AXISBANK", "NSE:HDFCBANK", "NSE:KOTAKBANK", "NSE:LT",
    "NSE:BAJFINANCE", "NSE:BHARTIARTL", "NSE:ITC", "NSE:ASIANPAINT", "NSE:MARUTI",
    "NSE:HCLTECH", "NSE:WIPRO", "NSE:TITAN", "NSE:SUNPHARMA", "NSE:ULTRACEMCO",
]


def make_config() -> EngineConfig:
    """Create engine config for benchmarking (paper mode, no external deps)."""
    return EngineConfig(
        redis_url="redis://localhost:6379/15",
        paper_mode=True,
        ml_inference_enabled=False,
    )


def make_ticks(n: int, symbols: list[str]) -> list[NormalizedTick]:
    """Pre-generate N ticks spread across symbols."""
    ticks = []
    base_ts = now_ms()
    for i in range(n):
        sym = symbols[i % len(symbols)]
        ticks.append(NormalizedTick(
            symbol=sym,
            timestamp=base_ts + i,
            price=100.0 + (i % 100) * 0.1,
            volume=1000 + (i % 50) * 10,
            sequence=i,
        ))
    return ticks


async def run_benchmark(
    num_strategies: int,
    num_ticks: int,
    num_symbols: int,
) -> dict:
    """Run the benchmark and return metrics."""
    config = make_config()
    engine = StrategyExecutionEngine(config)

    # Mock order publisher to avoid Redis
    from unittest.mock import AsyncMock

    engine._order_publisher = AsyncMock()
    engine._order_publisher.fill_queue = asyncio.Queue()
    engine._order_publisher.publish_order = AsyncMock()

    symbols = SYMBOLS[:num_symbols]

    # Deploy strategies
    for i in range(num_strategies):
        await engine.deploy_strategy(StrategyConfig(
            strategy_id=f"bench_ema_{i}",
            name=f"Bench EMA {i}",
            strategy_type="ema_crossover",
            symbols=symbols,
        ))

    # Pre-generate ticks
    ticks = make_ticks(num_ticks, symbols)

    # Warm-up: process a few ticks to populate indicator state
    warmup_count = min(200, num_ticks // 10)
    for tick in ticks[:warmup_count]:
        await engine._evaluate_tick(tick)

    # Benchmark: measure tick processing speed
    latencies = []
    start_wall = time.perf_counter()

    for tick in ticks[warmup_count:]:
        t0 = time.perf_counter()
        await engine._evaluate_tick(tick)
        latencies.append((time.perf_counter() - t0) * 1_000_000)  # microseconds

    elapsed = time.perf_counter() - start_wall
    processed = len(latencies)

    # Cleanup
    for sid in list(engine._strategies.keys()):
        await engine.undeploy_strategy(sid)

    return {
        "strategies": num_strategies,
        "symbols": num_symbols,
        "ticks_processed": processed,
        "warmup_ticks": warmup_count,
        "total_time_sec": round(elapsed, 3),
        "throughput_tps": round(processed / elapsed, 1),
        "latency_avg_us": round(statistics.mean(latencies), 1),
        "latency_p50_us": round(statistics.median(latencies), 1),
        "latency_p95_us": round(sorted(latencies)[int(0.95 * len(latencies))], 1),
        "latency_p99_us": round(sorted(latencies)[int(0.99 * len(latencies))], 1),
        "latency_max_us": round(max(latencies), 1),
    }


def print_results(results: dict) -> None:
    """Print benchmark results in a nice table."""
    print("\n" + "=" * 60)
    print("  Strategy Engine Tick Throughput Benchmark")
    print("=" * 60)
    print(f"  Strategies deployed:  {results['strategies']}")
    print(f"  Symbols:              {results['symbols']}")
    print(f"  Ticks processed:      {results['ticks_processed']:,}")
    print(f"  Warm-up ticks:        {results['warmup_ticks']:,}")
    print(f"  Total time:           {results['total_time_sec']}s")
    print(f"  Throughput:           {results['throughput_tps']:,.0f} ticks/sec")
    print()
    print("  Latency (microseconds):")
    print(f"    avg:  {results['latency_avg_us']:>10,.1f} us")
    print(f"    p50:  {results['latency_p50_us']:>10,.1f} us")
    print(f"    p95:  {results['latency_p95_us']:>10,.1f} us")
    print(f"    p99:  {results['latency_p99_us']:>10,.1f} us")
    print(f"    max:  {results['latency_max_us']:>10,.1f} us")
    print("=" * 60 + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Strategy engine tick throughput benchmark")
    parser.add_argument("--strategies", type=int, default=3, help="Number of strategies to deploy")
    parser.add_argument("--ticks", type=int, default=10000, help="Number of ticks to process")
    parser.add_argument("--symbols", type=int, default=10, help="Number of symbols")
    args = parser.parse_args()

    results = asyncio.run(run_benchmark(
        num_strategies=args.strategies,
        num_ticks=args.ticks,
        num_symbols=args.symbols,
    ))

    print_results(results)

    # Return 1 if throughput is below minimum threshold
    if results["throughput_tps"] < 1000:
        print("WARN: Throughput below 1000 ticks/sec threshold")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
