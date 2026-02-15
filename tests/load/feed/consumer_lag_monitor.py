"""
Consumer Lag Monitor - Track Kafka consumer lag during stress tests.

Monitors:
- Consumer group lag per partition
- End-to-end latency (producer timestamp to consumer)
- Throughput (messages/sec)

Usage:
    python consumer_lag_monitor.py --group feed-processor
    python consumer_lag_monitor.py --group feed-processor --interval 5
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from dataclasses import dataclass
from datetime import datetime

try:
    from aiokafka import AIOKafkaConsumer
    from aiokafka.admin import AIOKafkaAdminClient
    from aiokafka.errors import KafkaError
    KAFKA_AVAILABLE = True
except ImportError:
    KAFKA_AVAILABLE = False


@dataclass
class LagStats:
    """Consumer lag statistics."""
    topic: str
    partition: int
    current_offset: int
    end_offset: int
    lag: int
    timestamp: float


async def get_consumer_lag(
    admin_client: "AIOKafkaAdminClient",
    consumer_group: str,
    topic: str,
) -> list[LagStats]:
    """Get consumer lag for all partitions."""
    stats = []

    try:
        # Get consumer group offsets
        group_offsets = await admin_client.list_consumer_group_offsets(consumer_group)

        # Get topic partitions
        topic_partitions = await admin_client.describe_topics([topic])
        if not topic_partitions:
            return stats

        # Get end offsets for each partition
        for tp, offset_metadata in group_offsets.items():
            if tp.topic != topic:
                continue

            # Get end offset
            consumer = AIOKafkaConsumer(
                bootstrap_servers=admin_client.cluster.brokers()[0].host + ":9092",
            )
            await consumer.start()
            end_offsets = await consumer.end_offsets([tp])
            await consumer.stop()

            end_offset = end_offsets.get(tp, 0)
            current_offset = offset_metadata.offset

            stats.append(LagStats(
                topic=tp.topic,
                partition=tp.partition,
                current_offset=current_offset,
                end_offset=end_offset,
                lag=end_offset - current_offset,
                timestamp=time.time(),
            ))

    except KafkaError as e:
        print(f"Error getting lag: {e}")

    return stats


async def monitor_lag(
    bootstrap_servers: str,
    consumer_group: str,
    topic: str,
    interval: float = 1.0,
    duration: int = 300,
) -> None:
    """Monitor consumer lag continuously."""
    if not KAFKA_AVAILABLE:
        print("aiokafka not installed. Install with: pip install aiokafka")
        return

    print(f"Monitoring consumer lag:")
    print(f"  Bootstrap: {bootstrap_servers}")
    print(f"  Group: {consumer_group}")
    print(f"  Topic: {topic}")
    print(f"  Interval: {interval}s")
    print()

    end_time = time.time() + duration
    previous_offsets: dict[int, int] = {}

    while time.time() < end_time:
        try:
            admin_client = AIOKafkaAdminClient(bootstrap_servers=bootstrap_servers)
            await admin_client.start()

            stats = await get_consumer_lag(admin_client, consumer_group, topic)

            await admin_client.close()

            if not stats:
                print("No partition data available")
                await asyncio.sleep(interval)
                continue

            # Calculate totals
            total_lag = sum(s.lag for s in stats)
            total_throughput = 0

            for s in stats:
                prev_offset = previous_offsets.get(s.partition, s.current_offset)
                throughput = (s.current_offset - prev_offset) / interval
                total_throughput += throughput
                previous_offsets[s.partition] = s.current_offset

            # Print status
            now = datetime.now().strftime("%H:%M:%S")
            print(f"[{now}] Total Lag: {total_lag:,} | Throughput: {total_throughput:,.0f} msg/s")

            for s in stats:
                status = "OK" if s.lag < 1000 else "HIGH" if s.lag < 10000 else "CRITICAL"
                print(f"  P{s.partition}: offset={s.current_offset:,} end={s.end_offset:,} lag={s.lag:,} [{status}]")

            print()

        except Exception as e:
            print(f"Error: {e}")

        await asyncio.sleep(interval)


async def run_simulation() -> None:
    """Run a simulated lag monitor for testing."""
    print("Running in simulation mode (no Kafka connection)")
    print()

    for i in range(10):
        now = datetime.now().strftime("%H:%M:%S")
        lag = max(0, 1000 - i * 100 + int((time.time() % 10) * 50))
        throughput = 8000 + int(time.time() % 5) * 200

        print(f"[{now}] Total Lag: {lag:,} | Throughput: {throughput:,} msg/s")
        for p in range(3):
            p_lag = lag // 3 + p * 10
            status = "OK" if p_lag < 500 else "HIGH"
            print(f"  P{p}: lag={p_lag:,} [{status}]")
        print()

        await asyncio.sleep(1)


def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Monitor Kafka consumer lag during stress tests"
    )
    parser.add_argument(
        "--kafka", default="localhost:9092",
        help="Kafka bootstrap servers"
    )
    parser.add_argument(
        "--group", default="feed-processor",
        help="Consumer group to monitor"
    )
    parser.add_argument(
        "--topic", default="market-data.ticks",
        help="Kafka topic"
    )
    parser.add_argument(
        "--interval", type=float, default=1.0,
        help="Polling interval in seconds"
    )
    parser.add_argument(
        "--duration", type=int, default=300,
        help="Monitoring duration in seconds"
    )
    parser.add_argument(
        "--simulate", action="store_true",
        help="Run in simulation mode"
    )

    args = parser.parse_args()

    if args.simulate:
        asyncio.run(run_simulation())
    else:
        asyncio.run(monitor_lag(
            bootstrap_servers=args.kafka,
            consumer_group=args.group,
            topic=args.topic,
            interval=args.interval,
            duration=args.duration,
        ))


if __name__ == "__main__":
    main()
