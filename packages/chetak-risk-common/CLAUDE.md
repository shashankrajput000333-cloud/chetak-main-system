# Chetak Risk Common Package - Claude Code Context

> Auto-loaded when working in `packages/chetak-risk-common/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
pytest tests/ -v                     # 34 tests expected
ruff check src/ tests/
```

## Purpose

Shared risk checks used by BOTH the strategy engine (PreTradeValidator) and the backend OMS (RiskLayer3, RiskPipelineGuard). **Q-Logic layer** — pure Python, zero infra imports.

## Risk Checks (6 Total)

| Check | What It Does | Key Params | Used By |
|-------|-------------|------------|---------|
| `DuplicateOrderCheck` | Same order within TTL window | `ttl_seconds=1`, key = strategy_id+symbol+side+qty | Engine + OMS |
| `MaxOrderValueCheck` | Single order value cap | `max_value=Decimal("500000")` (₹5L) | OMS RiskLayer3 |
| `DailyOrderLimitCheck` | Max orders per day | `max_orders=1000` | OMS RiskLayer3 |
| `PositionConcentrationCheck` | % of capital per order | `max_concentration_pct=10.0` | OMS RiskPipeline |
| `LotSizeCheck` | F&O lot size validation | `context.metadata["lot_size"]` | Engine + OMS |
| `CircuitLimitCheck` | Price vs prev_close circuit | `max_deviation_pct=20.0` | Engine + OMS |

## DuplicateOrderCheck Internals

```python
# Key composition (configurable):
key = f"{context.strategy_id}:{context.symbol}:{context.side}:{context.quantity}"
# TTL: 1 second window. If same key seen within 1s → rejected.
# Storage: in-memory dict with timestamp. Cleanup on each check().
```

**Test trap**: Submitting identical orders within 1 second will be rejected as duplicates. Use distinct strategy_id, symbol, or quantity in tests.

## LotSizeCheck (Indian F&O)

Validates that F&O orders are in lot-size multiples. Lot size comes from `RiskContext.metadata["lot_size"]`.

Common lot sizes:
- NIFTY: 25, BANKNIFTY: 15
- Stock F&O: varies widely (100-10000 depending on notional value)

Detection: `symbol.endswith("CE")` or `symbol.endswith("PE")` for options, NOT `"CE" in symbol` (matches equities like "ICEMEN").

## CircuitLimitCheck

Validates that order price is within circuit limit bands of previous close. Default: 20% max deviation.

NSE circuit limit bands: ±2%, ±5%, ±10%, ±20% — assigned per stock based on volatility. This check uses the widest band (20%) as default; per-stock bands would require instrument metadata.

## SEBI Compliance Context

These checks exist because of SEBI (Securities and Exchange Board of India) mandates for algorithmic trading:

- **OTR (Order-to-Trade Ratio)**: Must be < 50. Monitored by sentinel worker. `DailyOrderLimitCheck` is a complementary guard.
- **algo_id mandatory**: Every algorithmic order must carry an `algo_id` registered with the exchange. Validated in OMS `submit_order` guard chain, not in this package.
- **Kill switch**: Must halt all algo orders within 1 second. Implemented in `chetak_models/kill_switch.py` + OMS + engine sync.
- **Audit trail**: All order rejections must be logged. Each check returns `RiskCheckResult` with `reason` field for audit.

## RiskContext + RiskCheckResult

```python
@dataclass(frozen=True, slots=True)
class RiskContext:
    strategy_id: str
    symbol: str
    side: str           # "BUY" or "SELL"
    quantity: int
    price: Decimal
    order_value: Decimal  # price * quantity
    capital: Decimal      # total portfolio capital
    daily_order_count: int  # from OMS counter
    metadata: dict        # lot_size, prev_close, etc.

@dataclass(frozen=True, slots=True)
class RiskCheckResult:
    passed: bool
    reason: str           # empty if passed, descriptive if failed
    check_name: str       # e.g. "duplicate_order"
```

## RiskPipeline

```python
pipeline = RiskPipeline()
pipeline.add(DuplicateOrderCheck())
pipeline.add(LotSizeCheck())
result = pipeline.evaluate(context)  # runs all checks, first failure stops
```

Checks run in order added. First failure short-circuits (remaining checks skipped).

## Check Deployment Matrix

| Check | PreTradeValidator (brain) | RiskLayer3 (forge) | RiskPipelineGuard (forge) |
|-------|:------------------------:|:------------------:|:------------------------:|
| `DuplicateOrderCheck` | Yes | Yes | — |
| `MaxOrderValueCheck` | — | Yes | — |
| `DailyOrderLimitCheck` | — | Yes | — |
| `PositionConcentrationCheck` | — | — | Yes |
| `LotSizeCheck` | Yes | Yes | — |
| `CircuitLimitCheck` | Yes | Yes | — |

## Gotchas

- **Decimal throughout**: `MaxOrderValueCheck` uses `Decimal` comparison. Pass `Decimal(str(value))` not `Decimal(float_value)` (floating point).
- **`daily_order_count` source**: Comes from OMS gateway counter, NOT from this package. The check only reads `context.daily_order_count`.
- **Engine vs OMS wiring**: Engine uses `PreTradeValidator` which wraps `DuplicateOrderCheck` + `LotSizeCheck` + `CircuitLimitCheck`. OMS uses `RiskLayer3` (daily limit, max value, duplicates, lots, circuits) + `RiskPipelineGuard` (position concentration). The shared checks are identical implementations — not copies.
- **PreTradeValidator attribute path** (engine): Duplicate tracker is at `_pre_trade._dup_check._recent_keys`, NOT `_pre_trade._recent_orders` (never existed).
- **RiskLayer3 `daily_count` increment**: Happens in `gateway.submit_order()` AFTER all guards pass, not inside `RiskLayer3.check()`. Prevents inflating count when downstream guards reject.
