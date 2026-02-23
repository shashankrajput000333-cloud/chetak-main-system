# chetak-stubs — Claude Code Context

> Auto-loaded when working in `packages/chetak-stubs/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
# Regenerate stubs from proto files
python scripts/generate_protos.py

# No unit tests — stubs are auto-generated
ruff check src/
```

## Purpose

Auto-generated gRPC/Protobuf service stubs. Shared across services for inter-pod RPC communication. Pure code generation — NO hand-written logic.

## Service Definitions

### TickService (marketdata.v1)

**Used by**: scout (server) ↔ brain/forge (clients)

| RPC Method | Request → Response | Description |
|-----------|-------------------|-------------|
| `StreamTicks` | `StreamTicksRequest` → `stream Tick` | Stream ticks for subscribed symbols |
| `Subscribe` | `SubscribeRequest` → `SubscribeResponse` | Subscribe to symbols |
| `Unsubscribe` | `UnsubscribeRequest` → `UnsubscribeResponse` | Unsubscribe |
| `GetHealth` | `Empty` → `HealthResponse` | Health check |

**Tick message**: `symbol_hash` (u64), `symbol` (str), `ltp` (f64), `bid` (f64), `ask` (f64), `volume` (i64), `exchange_ts` (timestamp), `sequence` (u64)

### OrchestratorService (orchestrator.v1)

**Used by**: forge (server) ↔ brain (client)

| RPC Method | Request → Response | Description |
|-----------|-------------------|-------------|
| `StartStrategy` | `StartStrategyRequest` → `StrategyResponse` | Start a strategy |
| `StopStrategy` | `StopStrategyRequest` → `StrategyResponse` | Stop a running strategy |
| `ListStrategies` | `ListStrategiesRequest` → `ListStrategiesResponse` | List strategies |

## File Structure

```
src/chetak_stubs/
├── marketdata/v1/
│   ├── tick_service_pb2.py        # Compiled message classes
│   └── tick_service_pb2_grpc.py   # Stub (client) + Servicer (server base)
└── orchestrator/v1/
    ├── orchestrator_service_pb2.py
    └── orchestrator_service_pb2_grpc.py
```

## Gotchas

- **Version pinning**: `grpcio>=1.68.0,<1.69` and `protobuf>=5.29.0,<6`. Mismatched versions cause runtime errors.
- **Servicer methods**: Base classes raise `NotImplementedError` — must be overridden by service implementations.
- **Codegen deps**: Use `grpcio-tools>=1.68.0,<1.69` from `scripts/requirements-codegen.txt`, NOT runtime requirements.
- **Never hand-edit**: All files are auto-generated. Edit `.proto` source and regenerate.
- **GrpcOMSGateway stubs**: `NotImplementedError` stubs — crashes if `OMS_MODE=remote`.
