"""CHETAK Feed Processor -- Pod 4.

Market data ingestion from 4 broker WebSocket feeds with tiered dispatch:
  * Critical Path: gRPC streaming to Strategy Engine (<200 us)
  * Fast Path: Redis Streams with 40-byte binary encoding (<500 us)
  * Durable Path: Kafka with LZ4 compression (<10 ms)
"""

__version__ = "2.0.0"
