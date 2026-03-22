"""
Feed Stress Test - High-frequency Tick Producer.

Generates synthetic market data at high rates (10k+ ticks/sec) to stress test
the feed processor and downstream consumers.

Usage:
    python tick_producer.py --rate 10000 --duration 60
    python tick_producer.py --rate 5000 --duration 300 --symbols 50
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import time
from collections.abc import AsyncGenerator
from dataclasses import dataclass

from chetak_config_common.clock import now_ms

try:
    from aiokafka import AIOKafkaProducer
except ImportError:
    print("aiokafka not installed. Install with: pip install aiokafka")
    AIOKafkaProducer = None  # type: ignore


# Default symbols
DEFAULT_SYMBOLS = [
    "RELIANCE", "TCS", "INFY", "HDFC", "ICICIBANK",
    "SBIN", "AXISBANK", "HDFCBANK", "KOTAKBANK", "LT",
    "MARUTI", "BAJFINANCE", "BHARTIARTL", "ASIANPAINT", "HINDUNILVR",
    "ITC", "WIPRO", "TECHM", "ULTRACEMCO", "NESTLEIND",
]


@dataclass
class TickConfig:
    """Tick generation configuration."""
    kafka_bootstrap: str = "localhost:9092"
    kafka_topic: str = "market-data.ticks"
    rate: int = 10000  # ticks per second
    duration: int = 60  # seconds
    symbols: int = 20
    batch_size: int = 100


def generate_tick(symbol: str, base_price: int) -> dict:
    """Generate a synthetic tick."""
    # Simulate price movement: +/- 0.5%
    price_delta = random.uniform(-0.005, 0.005)
    ltp = int(base_price * (1 + price_delta))

    # Bid/ask spread: 0.01% to 0.1%
    spread = random.uniform(0.0001, 0.001)
    bid = int(ltp * (1 - spread / 2))
    ask = int(ltp * (1 + spread / 2))

    return {
        "symbol": symbol,
        "ltp_paisa": ltp,
        "bid_paisa": bid,
        "ask_paisa": ask,
        "volume": random.randint(100, 10000),
        "timestamp": now_ms(),
        "exchange": "NSE",
    }


async def tick_generator(
    symbols: list[str],
    base_prices: dict[str, int],
    rate: int,
    duration: int,
) -> AsyncGenerator[list[dict], None]:
    """Generate ticks at the specified rate."""
    interval = 1.0 / rate if rate > 0 else 0.001
    end_time = time.time() + duration
    tick_count = 0

    while time.time() < end_time:
        batch_start = time.time()
        batch = []

        # Generate batch of ticks
        for _ in range(min(100, rate)):
            symbol = random.choice(symbols)
            tick = generate_tick(symbol, base_prices[symbol])

            # Update base price for next tick (random walk)
            base_prices[symbol] = tick["ltp_paisa"]

            batch.append(tick)
            tick_count += 1

        yield batch

        # Sleep to maintain rate
        elapsed = time.time() - batch_start
        sleep_time = (len(batch) * interval) - elapsed
        if sleep_time > 0:
            await asyncio.sleep(sleep_time)

    print(f"\nGenerated {tick_count:,} ticks in {duration} seconds")
    print(f"Actual rate: {tick_count / duration:,.0f} ticks/sec")


async def run_producer(config: TickConfig) -> None:
    """Run the tick producer."""
    if AIOKafkaProducer is None:
        print("Running in simulation mode (no Kafka)")
        await run_simulation(config)
        return

    # Initialize symbols and base prices
    symbols = DEFAULT_SYMBOLS[:config.symbols]
    base_prices = {s: random.randint(100000, 500000) for s in symbols}  # Rs 1000-5000

    print("Starting tick producer:")
    print(f"  Kafka: {config.kafka_bootstrap}")
    print(f"  Topic: {config.kafka_topic}")
    print(f"  Rate: {config.rate:,} ticks/sec")
    print(f"  Duration: {config.duration}s")
    print(f"  Symbols: {config.symbols}")
    print()

    producer = AIOKafkaProducer(
        bootstrap_servers=config.kafka_bootstrap,
        compression_type="lz4",
        linger_ms=5,
        batch_size=16384,
    )

    try:
        await producer.start()
        print("Connected to Kafka")

        produced = 0
        start_time = time.time()

        async for batch in tick_generator(
            symbols, base_prices, config.rate, config.duration
        ):
            for tick in batch:
                await producer.send(
                    config.kafka_topic,
                    key=tick["symbol"].encode(),
                    value=json.dumps(tick).encode(),
                )
                produced += 1

            # Progress update every second
            if produced % config.rate == 0:
                elapsed = time.time() - start_time
                print(f"Produced: {produced:,} | Rate: {produced/elapsed:,.0f}/s")

        await producer.flush()

    finally:
        await producer.stop()
        print("\nProducer stopped")


async def run_simulation(config: TickConfig) -> None:
    """Run in simulation mode without Kafka."""
    symbols = DEFAULT_SYMBOLS[:config.symbols]
    base_prices = {s: random.randint(100000, 500000) for s in symbols}

    print(f"Simulating tick generation at {config.rate:,} ticks/sec")
    print(f"Duration: {config.duration}s")
    print()

    produced = 0
    start_time = time.time()

    async for batch in tick_generator(
        symbols, base_prices, config.rate, config.duration
    ):
        produced += len(batch)

        # Progress update every second
        if produced % config.rate < 100:
            elapsed = time.time() - start_time
            print(f"Generated: {produced:,} | Rate: {produced/elapsed:,.0f}/s")

    elapsed = time.time() - start_time
    print("\nSimulation complete:")
    print(f"  Total ticks: {produced:,}")
    print(f"  Duration: {elapsed:.1f}s")
    print(f"  Actual rate: {produced/elapsed:,.0f} ticks/sec")


def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Feed stress test - high-frequency tick producer"
    )
    parser.add_argument(
        "--kafka", default="localhost:9092",
        help="Kafka bootstrap servers"
    )
    parser.add_argument(
        "--topic", default="market-data.ticks",
        help="Kafka topic"
    )
    parser.add_argument(
        "--rate", type=int, default=10000,
        help="Ticks per second"
    )
    parser.add_argument(
        "--duration", type=int, default=60,
        help="Test duration in seconds"
    )
    parser.add_argument(
        "--symbols", type=int, default=20,
        help="Number of symbols to generate"
    )
    parser.add_argument(
        "--simulate", action="store_true",
        help="Run in simulation mode without Kafka"
    )

    args = parser.parse_args()

    config = TickConfig(
        kafka_bootstrap=args.kafka,
        kafka_topic=args.topic,
        rate=args.rate,
        duration=args.duration,
        symbols=args.symbols,
    )

    if args.simulate:
        asyncio.run(run_simulation(config))
    else:
        asyncio.run(run_producer(config))


if __name__ == "__main__":
    main()
