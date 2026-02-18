# ADR-005: Store Prices as BIGINT (Paisa)

## Status

Accepted

## Date

2026-02-14

## Context

Financial calculations in the Chetak trading platform involve prices, quantities, P&L, margin, and slippage. These values are used in:

- **Position sizing**: Calculating lot sizes based on risk percentage and ATR
- **P&L tracking**: Unrealized and realized profit/loss across positions
- **Slippage monitoring**: Comparing expected vs. actual execution prices
- **Risk calculations**: Stop-loss distances, position-level risk, portfolio VaR
- **SEBI reporting**: Regulatory submissions require exact figures, not approximations

Floating-point arithmetic (`float`/`double`) is fundamentally unsuitable for money:

```python
>>> 0.1 + 0.2
0.30000000000000004
>>> 10.05 * 100
1004.9999999999999
```

These rounding errors accumulate across thousands of trades per day, leading to:
- P&L discrepancies between platform and broker statements
- Incorrect position sizing (especially for high-frequency intraday strategies)
- Compliance reporting errors
- Reconciliation failures

Indian equity markets price instruments in rupees and paisa (2 decimal places). Options may have finer granularity but are still quoted to 2 decimal places on NSE/BSE.

## Decision

Adopt a two-layer approach for price representation:

### Database Layer: BIGINT in Paisa

Store all monetary values as `BIGINT` in the database, representing paisa (1 INR = 100 paisa):

```sql
-- Example: Rs. 2,450.75 is stored as 245075
CREATE TABLE orders (
    id UUID PRIMARY KEY,
    price_paisa BIGINT NOT NULL,
    stop_loss_paisa BIGINT,
    target_paisa BIGINT,
    ...
);
```

### Application Layer: Python `Decimal`

Use Python's `decimal.Decimal` for all money arithmetic in application code:

```python
from decimal import Decimal

avg_entry = Decimal("2450.75")
exit_price = Decimal("2465.50")
pnl = (exit_price - avg_entry) * quantity  # Exact arithmetic
```

### Conversion Rules

- **DB to App**: `Decimal(price_paisa) / Decimal(100)`
- **App to DB**: `int(price_decimal * 100)`
- **Never**: `float(price)` for any intermediate calculation

## Consequences

### Positive

- **Exact arithmetic**: No rounding errors in P&L, position sizing, or slippage calculations
- **Fast database operations**: BIGINT comparisons, joins, and indexes are faster than NUMERIC operations
- **Compact storage**: BIGINT uses 8 bytes vs. NUMERIC's variable-length encoding
- **Standard library**: `Decimal` is part of Python stdlib, no external dependency
- **Deterministic**: Same inputs always produce same outputs, critical for backtesting reproducibility
- **Compliance-safe**: SEBI reporting gets exact figures, not floating-point approximations

### Negative

- **Conversion overhead**: Every DB read/write requires paisa-to-decimal conversion
- **Developer discipline**: Team must remember to use `Decimal`, not `float`. Easy to accidentally write `price = 2450.75` instead of `price = Decimal("2450.75")`
- **String construction**: `Decimal` must be constructed from strings (`Decimal("2450.75")`), not floats (`Decimal(2450.75)` introduces float error)
- **Serialization**: JSON serialization requires custom handling (orjson handles Decimal natively, but other serializers may not)

### Neutral

- API responses still return prices as decimal numbers (e.g., `2450.75`), not paisa integers; the conversion is transparent to API consumers
- Existing `float`-based code in indicator calculations (EMA, RSI, etc.) is acceptable because indicators are approximations, not money; only money flows use `Decimal`

## Alternatives Considered

### Alternative 1: PostgreSQL NUMERIC(12,2)

Use `NUMERIC(12,2)` column type for exact decimal storage in the database.

**Why rejected**: While NUMERIC provides exact storage, it is slower than BIGINT for arithmetic, comparisons, and index lookups. For a trading platform processing thousands of orders per day, the performance difference matters on hot paths (order matching, position updates). NUMERIC is an acceptable alternative for lower-throughput systems, but BIGINT is the better fit for latency-sensitive trading operations.

### Alternative 2: IEEE 754 Float/Double

Use standard `float` (64-bit double) for all price representation.

**Why rejected**: Rounding errors accumulate across trades. A single day of 500 trades with 0.01 paisa rounding errors can produce a 5 INR discrepancy. Over weeks, this compounds to material differences between platform and broker P&L statements. Not acceptable for a financial system.

### Alternative 3: Fixed-Point Libraries (e.g., `money`, `py-moneyed`)

Use a third-party fixed-point money library with currency awareness.

**Why rejected**: Adds an external dependency for functionality that Python's `Decimal` already provides. Third-party money libraries add currency-conversion features that are unnecessary for an India-only equity platform. `Decimal` with explicit paisa conversion is simpler and sufficient.

## Implementation Notes

- `PositionManager` (`services/strategy-engine/src/positions/position_manager.py`) uses `Decimal` for `avg_entry_price`, `unrealized_pnl`, `realized_pnl`
- `position_sizing.py` calculations are entirely `Decimal`-based
- `orders.price_paisa BIGINT` column in the orders table
- `chetak-risk-common` risk checks operate on `Decimal` values
- `SlippageMonitor` compares expected vs. actual prices using `Decimal` arithmetic
- `orjson` is used for JSON serialization throughout the platform and handles `Decimal` natively
- Indicator calculations (EMA, RSI, MACD, etc.) continue to use `float` because they are mathematical approximations, not money values

## Related

- ADR-004: TimescaleDB time-series (column types in hypertables use BIGINT for price columns)
- ADR-001: QCLAW architecture (Logic layer owns Decimal arithmetic; Adapter layer handles DB conversion)
- `packages/chetak-models/`: Pydantic models with Decimal fields
- `services/strategy-engine/src/positions/position_manager.py`: Primary Decimal usage
