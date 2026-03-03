# chetak-models — Claude Code Context

> Auto-loaded when working in `packages/chetak-models/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
cd packages/chetak-models && pytest tests/ -v   # 8 tests expected
ruff check src/ tests/
```

## Purpose

Immutable DTO layer shared by all 7 services. Zero external dependencies. Defines canonical schemas for ticks, orders, positions, strategies, kill switch, fundamentals, and market calendars.

## Module Map

| Module | Key Exports | Notes |
|--------|------------|-------|
| `tick.py` | `TickData` (NamedTuple, 40-byte binary), `NormalizedTick` (frozen dataclass) | Field is `price`, NOT `ltp` |
| `order.py` | `OrderRequest`, `OrderAck`, `OrderFill` (all frozen) | `price`, `fill_price`, `fees` are `Decimal` |
| `position.py` | `Position` (mutable), `Entry` (mutable), `PositionSnapshot` (frozen) | Snapshot uses `float`, Position uses `Decimal` |
| `strategy.py` | `StrategyConfig`, `StrategyState` (enum) | State machine: pending→deploying→active→paused→stopping→stopped→error |
| `kill_switch.py` | `GlobalHaltProtocol` (Protocol), `KillSwitchSource`, `KillSwitchSyncMessage` | Protocol enables duck-typing for OMS + Engine |
| `fundamental.py` | `FundamentalData` (frozen) | P/E, P/B, market cap, sector, 52-week ranges |
| `market_calendar.py` | `MarketCalendar` (ABC), `IndianMarketCalendar`, `USMarketCalendar`, `CryptoCalendar` | NSE holidays hardcoded through 2026; add 2027+ holidays before Jan 1 |
| `enums.py` | `SignalType`, `OrderSide`, `OrderType`, `ProductType` | All `(str, Enum)` — serialize directly to JSON |

## Gotchas

- **Module names are SINGULAR**: `from chetak_models.order import ...` NOT `.orders`
- **Decimal precision**: All price fields are `Decimal`. Use `Decimal(str(value))` when converting from float. Tests verify `isinstance(fill.fill_price, Decimal)`.
- **NormalizedTick.price**: Field renamed from `ltp` during consolidation. `tick.ltp` raises `AttributeError`.
- **Position vs PositionSnapshot**: `Position.avg_entry_price` is `Decimal`, `PositionSnapshot.avg_entry_price` is `float` (DB storage DTO).
- **Enum values are lowercase**: `OrderSide.BUY.value == "buy"`. Compare with enum member, not string: `side == OrderSide.SELL`.
- **orjson + Decimal**: orjson converts `Decimal` to string. After `orjson.loads()`, must manually convert: `Decimal(loaded["price"])`.
- **algo_id default**: Both `OrderRequest` and `StrategyConfig` default to `"LEGACY_MANUAL"`. OMS validates this exists in algo registry.
- **Market calendar holidays**: `IndianMarketCalendar` has 48 NSE holidays hardcoded (2024-2026). Must add new year's holidays manually.
- **Signal.confidence**: Clamped to [0,1] in `chetak-strategies`, not here. But referenced often in context of models.

## Design Principles

- **Frozen for wire formats**: `OrderRequest`, `OrderFill`, `NormalizedTick`, `PositionSnapshot` — cross service boundaries
- **Mutable for tracking**: `Position`, `Entry` — in-memory only, mutated on each fill
- **Zero dependencies**: No external packages. Pre-installed in Docker `deps-base`.
- **Pre-installed**: NOT in service `requirements.txt` — installed via `deps-base` image `/install` prefix
