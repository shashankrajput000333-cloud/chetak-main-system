# Feed Processor / Scout - Claude Code Context

> Auto-loaded when working in `services/feed-processor/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
python -m src.main                  # Start feed processor
pytest tests/ -v                    # 42 tests expected
ruff check src/ tests/
```

## Architecture

```
Broker WebSocket -> broker_adapters/ -> processor.py -> dispatcher.py -> grpc_service.py -> Strategy Engine
                                                     -> kafka_producer (market-data.ticks)
```

## Key Modules

| Module | Purpose |
|--------|---------|
| `src/broker_adapters/base.py` | ABC for broker feed adapters (Fyers, Zerodha, etc.) |
| `src/broker_adapters/fyers/` | Fyers WebSocket adapter with auto-login |
| `src/processor.py` | Tick normalization, validation, dispatch |
| `src/dispatcher.py` | Fan-out to gRPC subscribers + Kafka |
| `src/grpc/grpc_service.py` | TickService gRPC server (StreamTicks, Subscribe, Unsubscribe) |

## Gotchas

- **Kafka message keys**: Dispatcher sends compact keys `"t"` (timestamp), `"q"` (sequence), `"b"` (broker). Consumers must use these, NOT `"ts"`, `"seq"`, `"broker"`.
- **gRPC broadcast short-circuit**: `broadcast_tick()` returns immediately when no subscribers (avoids protobuf allocation).
- **Tick validation**: `_validate_tick()` runs 5 sanity checks (price>0, volume>=0, timestamp freshness, bid<=ask, deviation<20%). Invalid ticks are logged and dropped.
- **Fyers credential refresher**: Reconnections re-run auto-login for fresh tokens via `_credential_refresher` callback.
- **Subscription deduplication**: Duplicate symbol subscriptions are filtered to prevent redundant WebSocket messages.
- **Fyers timestamp normalization**: Timestamps are normalized to epoch milliseconds (Fyers sends epoch seconds).
- **gRPC codegen**: `generate_protos.py` post-processes `_pb2_grpc.py` for relative imports. Use `grpcio-tools>=1.68.0,<1.69`. Codegen deps are in `scripts/requirements-codegen.txt`, NOT runtime requirements.
- **IndicatorEngine location**: `services/strategy-engine/src/signal_pipeline/indicator_engine.py` is a re-export. Actual implementation is `packages/chetak-strategies/src/chetak_strategies/indicators/engine.py` -- edit the package, not the re-export.
