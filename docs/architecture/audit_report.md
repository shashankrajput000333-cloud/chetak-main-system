# Functional Correctness Audit Report

After reviewing the end-to-end tick-to-PnL flow of the Chetak Trading Platform, the test suites across all services pass functional tests, but logical bugs exist in the production calculations that negatively impact position sizing and slippage reporting.

## 1. Position Sizing (Kelly Criterion) Stagnation
**Location**: `services/strategy-engine/src/positions/position_manager.py`
**Issue**: The `record_trade_result` method, which is responsible for updating the `_win_count` and `_loss_count` metrics on the `PositionManager`, is never called.
**Impact**: When a strategy is using Kelly, half-Kelly, or any win-rate dependent position sizing, the engine will permanently use the fallback defaults (`win_rate=0.5`, `avg_win=1.0`, `avg_loss=1.0`). Position sizing will not adapt to the strategy's real-time performance.
**Fix**: Call `self.record_trade_result(float(realized))` inside `on_fill` when `pos.current_qty -= close_qty` is executed and a realized PnL is booked.

## 2. Slippage Sign Inversion for Short/Sell Orders
**Location**: `packages/chetak-analytics-common/src/chetak_analytics_common/fill_math.py` -> `slippage_bps` and `services/backend/src/oms/lifecycle/fill_tracker.py`
**Issue**: The `slippage_bps` function calculates `((avg_fill_price - expected_price) / expected_price) * 10000`. This inherently assumes a BUY order, where a higher execution price means *worse* execution (positive slippage). For SELL orders, a lower execution price means *worse* execution, so the formula should flip the sign. `fill_tracker.py` does not negate the value for sell orders.
**Impact**: Sell orders that experience bad execution (lower price) will report negative slippage, falsely indicating positive price improvement. This corrupts analytics, Grafana `oms_slippage_bps` histograms, and the execution router's broker ranking.
**Fix**: Modify `slippage_bps` to accept `is_buy: bool` and negate the formula result if `is_buy` is False, or have the caller negate it.

## 3. Tick Processing / Feed Correctness
**Location**: `services/feed-processor/src/processing/processor.py`
**Status**: Correct. The checks for negative price, volume, strict timestamp bounds, and 20% deviation are properly bounds-checked. Sequence gap recovery accurately identifies dropped packets.

## 4. Test Suites Assessment
- **Unit Tests**: All 875+ unit tests across `feed-processor`, `backend`, `strategy-engine`, `simulation` and `packages` are successfully passing.
- **Coverage Gap**: The strategy-engine tests (`test_position_manager.py` and `test_position_sizing.py` if present) do not functionally assert that `win_count` increments on simulated fills, leading to the Kelly bug going undetected. Likewise, `test_fill_math.py` tests sell signs by explicitly passing `-1` but does not enforce caller-side validation of the sign.
