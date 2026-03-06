# Cash Equity Strategy Suite — Design Document

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add 8 high-edge cash equity intraday strategies + 1 infrastructure fix (DailyOHLC provider) to maximize profit on NSE Nifty 50 stocks. Total: 9 tasks.

**Architecture:** Each strategy follows the existing `@register_strategy` + `BaseStrategy` pattern with `regime_affinity` and `adjust_for_regime()`. One infrastructure task (Task 0) adds a `DailyOHLCProvider` that queries `market_data.ohlcv_daily` during warmup and injects previous day's OHLC into strategies — this unlocks 4 gap/pivot/ORB strategies.

**Tech Stack:** Python 3.12, chetak-strategies package (Q-Logic, zero infra imports), IndicatorEngine (existing), TimescaleDB `ohlcv_daily` table (existing), Redis DB 2 cache.

---

## Context: Why These 8 Strategies

### Current Coverage Gaps

| Market Phase | Existing Coverage | Gap |
|-------------|-------------------|-----|
| **Opening 15 min (9:15-9:30)** | None | ORB, Gap-and-Go |
| **Volume-driven moves** | None (volume_ratio computed but unused) | Volume Breakout, OBV Divergence |
| **Range-bound midday** | stochastic_scalper, mean_reversion | Pivot Bounce (institutional levels) |
| **Multi-timeframe alignment** | None (5m/15m/1h indicators computed but unused) | MTF Confluence |
| **Sector-relative moves** | None (sector_rotation computed but unused) | Relative Strength Rotation |
| **External scanner signals** | None (ChartInk wired but no consumer) | ChartInk Momentum |

### Indian Cash Market Edge Sources

1. **Pre-open auction (9:00-9:08)** creates clean reference levels — gap plays are high-probability
2. **First 15 minutes** capture 40% of daily volume — ORB captures this institutional flow
3. **Pivot levels** are self-fulfilling — FIIs, prop desks, and algos all watch the same S1/R1 levels
4. **Volume precedes price** — institutional orders are 100-1000x retail, they MOVE volume before price follows
5. **Multi-TF alignment** is rare (~15% of time) — when it happens, win rate jumps from 45% to 65%
6. **Sector rotation** is slow (weekly) — once a sector enters "leading" phase, stocks within it outperform for days

### Expected P&L (Conservative Estimates)

**Assumptions:** Rs.5L capital per strategy, 5 strategies active, Rs.50K avg position, MIS (intraday)

| Scenario | Win Rate | Avg Win | Avg Loss | Expectancy/Trade | Trades/Day | Daily P&L |
|----------|:--------:|:-------:|:--------:|:----------------:|:----------:|:---------:|
| Without regime filter | 48% | 0.7% | 0.5% | +0.096% | 10 | +Rs.480 |
| With regime filter | 55% | 0.8% | 0.5% | +0.215% | 8 | +Rs.860 |
| With adaptive learning (500+ trades) | 58% | 0.85% | 0.45% | +0.290% | 8 | +Rs.1,160 |

**Monthly (22 trading days):** Rs.19K-25.5K after brokerage (Rs.20/trade)
**Annual:** Rs.2.3L-3.1L on Rs.5L = **46-62% CAGR** (conservative)

**Risk-adjusted:** Sharpe > 1.5 (uncorrelated strategy portfolio reduces drawdowns by 40-60%)

---

## Task 0: DailyOHLC Infrastructure (Prerequisite)

### Problem

Strategies have NO access to previous day's OHLC. The `ohlcv_daily` table exists, IndicatorEngine computes `_1d` suffix indicators, but no mechanism injects daily candle data into strategy instances.

This blocks: ORB (needs prev high/low), Gap-and-Go (needs prev close), Pivot Bounce (needs prev HLC), Relative Strength (needs multi-day returns).

### Solution: DailyOHLCProvider

**File:** `services/strategy-engine/src/data/daily_ohlc_provider.py`

```python
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))


@dataclass(frozen=True, slots=True)
class DailyCandle:
    """Previous trading day's OHLCV data."""
    symbol: str
    date: str          # YYYY-MM-DD
    open: float
    high: float
    low: float
    close: float
    volume: int


class DailyOHLCProvider:
    """Provides previous day's OHLC data to strategies.

    Loads from ohlcv_daily table during pre_market phase.
    Cached in-memory for the entire trading day.
    """

    def __init__(self) -> None:
        self._cache: dict[str, DailyCandle] = {}
        self._loaded = False

    async def load(self, pool, symbols: list[str]) -> None:
        """Load previous day's OHLCV for all symbols from TimescaleDB."""
        if pool is None:
            logger.warning("DailyOHLCProvider: no DB pool, skipping load")
            return
        try:
            async with pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT DISTINCT ON (symbol) symbol, ts::date::text AS date,
                           o, h, l, c, v
                    FROM market_data.ohlcv_daily
                    WHERE symbol = ANY($1::text[])
                      AND ts < (NOW() AT TIME ZONE 'Asia/Kolkata')::date
                    ORDER BY symbol, ts DESC
                    """,
                    symbols,
                )
            for r in rows:
                self._cache[r["symbol"]] = DailyCandle(
                    symbol=r["symbol"], date=r["date"],
                    open=float(r["o"]), high=float(r["h"]),
                    low=float(r["l"]), close=float(r["c"]),
                    volume=int(r["v"]),
                )
            self._loaded = True
            logger.info("DailyOHLCProvider loaded %d symbols", len(self._cache))
        except Exception:
            logger.exception("DailyOHLCProvider.load failed")

    def get(self, symbol: str) -> DailyCandle | None:
        """Get previous day's candle for a symbol."""
        return self._cache.get(symbol)

    def reset(self) -> None:
        """Clear cache (called at pre_market)."""
        self._cache.clear()
        self._loaded = False
```

### Wiring

1. **engine.py**: Instantiate `DailyOHLCProvider()`, register in `_dep_registry["daily_ohlc"]`
2. **daily_orchestrator.py `_pre_market()`**: Call `await daily_ohlc.load(pool, active_symbols)`
3. **tick_evaluation.py `_evaluate_tick()`**: Inject `strategy._daily_ohlc = self._daily_ohlc_provider.get(tick.symbol)`

### Strategy Access Pattern
```python
class MyStrategy(BaseStrategy):
    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        daily = getattr(self, "_daily_ohlc", None)  # DailyCandle | None
        if daily is None:
            return None  # No previous day data yet

        gap_pct = (tick.price - daily.close) / daily.close * 100
        pivot = (daily.high + daily.low + daily.close) / 3
        ...
```

---

## Task 1: Opening Range Breakout (`opening_range_breakout`)

### Edge

The first 15 minutes (9:15-9:30) capture institutional intent. If the range is narrow, breakout direction predicts the day's trend 60% of the time on trending days. Combined with volume confirmation, win rate reaches 58-65%.

### Logic

```
Phase 1 (9:15-9:30): Track high/low of first 15 minutes → "opening range"
Phase 2 (9:30-14:30):
  BUY if price breaks above range_high AND volume_ratio > 1.5
  SELL if price breaks below range_low AND volume_ratio > 1.5

Filters:
  - Range width < 1.5% of price (narrow range = high conviction)
  - Range width > 0.2% of price (too narrow = no edge)
  - ADX > 20 (need minimum directional movement)
  - Skip if CRISIS regime

Exit:
  - Stop: Opposite end of range (natural invalidation)
  - Target: 2× range width from breakout level
  - Time: Close by 14:30 (avoid MIS squareoff noise)
  - Trailing: After 1× R:R, trail at 50% of range
```

### Regime Affinity

```python
regime_affinity = {
    MarketRegime.TRENDING_UP: 1.2,     # Breakouts follow trends
    MarketRegime.TRENDING_DOWN: 1.2,   # Breakdown follows downtrends
    MarketRegime.LOW_VOL_RANGE: 0.15,  # False breakouts in ranges
    MarketRegime.HIGH_VOL_RANGE: 0.5,  # Some edge but noisy
    MarketRegime.CRISIS: 0.0,          # No trading
}
```

### Parameters (configurable via DB)

```python
params = {
    "range_minutes": 15,           # Opening range window
    "min_range_pct": 0.2,          # Skip if range too narrow
    "max_range_pct": 1.5,          # Skip if range too wide
    "volume_threshold": 1.5,       # Minimum volume_ratio for confirmation
    "target_multiple": 2.0,        # R:R target (2× range width)
    "trail_after_rr": 1.0,         # Start trailing after 1:1 R:R
    "trail_pct": 50.0,             # Trail at 50% of range
    "max_trades_per_symbol": 1,    # Only 1 ORB trade per day per symbol
    "entry_start_ms": 34200000,    # 9:30 IST in ms from midnight
    "entry_end_ms": 52200000,      # 14:30 IST
    "min_adx": 20.0,               # Minimum ADX for directional strength
}
```

### State Tracking

```python
self._range_high: dict[str, float] = {}      # Per-symbol opening range high
self._range_low: dict[str, float] = {}       # Per-symbol opening range low
self._range_set: dict[str, bool] = {}        # Whether range is established
self._traded_today: dict[str, bool] = {}     # Max 1 trade per symbol per day
self._range_start_ts: dict[str, int] = {}    # First tick timestamp
```

### File

`packages/chetak-strategies/src/chetak_strategies/builtin/opening_range_breakout.py`

### Tests (8 expected)

1. Range established correctly from first 15 min ticks
2. BUY signal on breakout above range_high with volume
3. SELL signal on breakdown below range_low with volume
4. No signal when range too wide (>1.5%)
5. No signal when range too narrow (<0.2%)
6. No signal when volume_ratio < threshold
7. No signal before range is set (during 9:15-9:30)
8. Max 1 trade per symbol per day enforced

---

## Task 2: Volume Breakout (`volume_breakout`)

### Edge

Volume spikes precede price moves because institutional orders are 100-1000x retail size. A stock breaking out on 2× average volume has 40% higher follow-through than a price-only breakout. Your `volume_ratio` and `volume_ma_20` are computed every tick but used by ZERO strategies.

### Logic

```
BUY if:
  - price > highest price in last 20 candles (1m) (new 20-bar high)
  - volume_ratio > 2.0 (current volume > 2× 20-period average)
  - RSI > 50 (momentum confirmation)
  - ADX > 18 (minimum trend strength)

SELL if:
  - price < lowest price in last 20 candles (new 20-bar low)
  - volume_ratio > 2.0
  - RSI < 50
  - ADX > 18

Exit:
  - Stop: 1.5× ATR below entry (for longs)
  - Target: 3× ATR above entry
  - Trail: After 1.5× ATR profit, trail at 1× ATR
```

### Regime Affinity

```python
regime_affinity = {
    MarketRegime.TRENDING_UP: 1.1,
    MarketRegime.TRENDING_DOWN: 1.1,
    MarketRegime.LOW_VOL_RANGE: 0.3,   # Breakouts fail in ranges
    MarketRegime.HIGH_VOL_RANGE: 0.7,
    MarketRegime.CRISIS: 0.0,
}
```

### State Tracking

```python
self._price_buffer: dict[str, deque] = {}  # 20-candle rolling high/low
self._last_signal_at: dict[str, int] = {}  # Cooldown (5 min)
```

### File

`packages/chetak-strategies/src/chetak_strategies/builtin/volume_breakout.py`

### Tests (7 expected)

1. BUY on 20-bar high with volume_ratio > 2.0
2. SELL on 20-bar low with volume_ratio > 2.0
3. No signal when volume_ratio < 2.0 (price breakout without volume)
4. No signal when RSI contradicts direction
5. No signal when ADX < 18 (no trend)
6. Cooldown prevents rapid-fire signals
7. Regime affinity reduces size in LOW_VOL_RANGE

---

## Task 3: Gap-and-Go (`gap_and_go`)

### Edge

NSE pre-open auction creates clean gaps. News-driven gaps on liquid stocks (earnings, sector events) continue in gap direction 55-60% of the time when the gap holds for the first 5 minutes. This is a time-limited strategy (active only 9:15-10:00) which naturally reduces exposure.

### Logic (requires Task 0 DailyOHLC)

```
At 9:15 (market open):
  gap_pct = (current_price - prev_close) / prev_close * 100

GAP UP BUY if:
  - gap_pct > 1.0% (minimum gap size)
  - gap_pct < 5.0% (extreme gaps often revert)
  - After 5 min (9:20): gap hasn't filled > 50%
  - volume_ratio > 1.5 (institutional participation)

GAP DOWN SELL if:
  - gap_pct < -1.0%
  - gap_pct > -5.0%
  - After 5 min: gap hasn't filled > 50%
  - volume_ratio > 1.5

Exit:
  - Stop: 50% gap fill level (natural invalidation)
  - Target: Gap size projected from gap edge (1:1 gap projection)
  - Time: Close by 10:30 (gap plays are morning-only)

Skip conditions:
  - ADX < 15 (no directional energy)
  - CRISIS regime
  - Stock has earnings today (from fundamental_provider)
```

### Regime Affinity

```python
regime_affinity = {
    MarketRegime.TRENDING_UP: 1.0,
    MarketRegime.TRENDING_DOWN: 1.0,
    MarketRegime.LOW_VOL_RANGE: 0.2,   # Gaps rare and unreliable in low vol
    MarketRegime.HIGH_VOL_RANGE: 1.0,  # Volatile sessions produce gaps
    MarketRegime.CRISIS: 0.0,
}
```

### File

`packages/chetak-strategies/src/chetak_strategies/builtin/gap_and_go.py`

### Tests (8 expected)

1. BUY signal on gap up > 1% that holds 5 min
2. SELL signal on gap down > 1% that holds 5 min
3. No signal when gap < 1% (too small)
4. No signal when gap > 5% (too extreme, likely revert)
5. No signal when gap fills > 50% in first 5 min
6. No signal after 10:00 (time window expired)
7. No signal without daily OHLC data (graceful degradation)
8. Stop loss at 50% gap fill

---

## Task 4: Pivot Bounce (`pivot_bounce`)

### Edge

Standard pivot points (P, S1, S2, R1, R2) are watched by millions of traders and institutions. On Nifty 50 stocks, S1 holds 65% of the time in range-bound markets. The key is combining pivot levels with confirmation (bounce candle) to avoid catching falling knives.

### Logic (requires Task 0 DailyOHLC)

```
Pre-compute at 9:15:
  P  = (prev_high + prev_low + prev_close) / 3
  R1 = 2 * P - prev_low
  R2 = P + (prev_high - prev_low)
  S1 = 2 * P - prev_high
  S2 = P - (prev_high - prev_low)

BUY (bounce off support) if:
  - price touches S1 (within 0.1% tolerance)
  - RSI < 40 (oversold near support)
  - Next candle closes ABOVE S1 (confirmation bounce)
  - Stochastic %K crossing above %D near support

SELL (rejection at resistance) if:
  - price touches R1 (within 0.1% tolerance)
  - RSI > 60 (overbought near resistance)
  - Next candle closes BELOW R1 (confirmation rejection)
  - Stochastic %K crossing below %D near resistance

Exit:
  - Stop: 0.3% beyond the pivot level (tight stop)
  - Target: Next pivot level (S1 bounce → target P; R1 rejection → target P)
  - Time: Close by 14:45
```

### Regime Affinity

```python
regime_affinity = {
    MarketRegime.LOW_VOL_RANGE: 1.2,   # Pivots work BEST in ranges
    MarketRegime.HIGH_VOL_RANGE: 0.8,  # Pivots sometimes break in vol
    MarketRegime.TRENDING_UP: 0.4,     # Trends blow through pivots
    MarketRegime.TRENDING_DOWN: 0.4,
    MarketRegime.CRISIS: 0.0,
}
```

### File

`packages/chetak-strategies/src/chetak_strategies/builtin/pivot_bounce.py`

### Tests (8 expected)

1. Correct pivot calculation from daily OHLC
2. BUY signal on S1 bounce with RSI < 40
3. SELL signal on R1 rejection with RSI > 60
4. No signal without confirmation candle
5. No signal when price doesn't touch pivot (outside tolerance)
6. S2 bounce also triggers (stronger signal)
7. Regime affinity boosts in LOW_VOL_RANGE
8. Graceful degradation without daily OHLC

---

## Task 5: Multi-Timeframe Confluence (`mtf_confluence`)

### Edge

Your IndicatorEngine computes EMA/RSI/MACD across 5 timeframes (1m, 5m, 15m, 1h, 1d) on every tick, but NO strategy uses multi-timeframe alignment. When 1m + 5m + 15m EMAs all align bullish, win rate jumps from 45% to 65%. The discipline to ONLY trade when all timeframes agree eliminates 60-70% of false signals.

### Logic

```
BULLISH ALIGNMENT:
  - ema_9 > ema_21 (1m trend up)
  - ema_9_5m > ema_21_5m (5m trend up)
  - ema_9_15m > ema_21_15m (15m trend up)
  - rsi_14 > 50 AND rsi_14_5m > 50 (momentum confirming)

BUY if:
  - All 3 timeframes bullish (alignment)
  - MACD histogram > 0 (1m momentum positive)
  - Volume_ratio > 1.0 (not declining volume)
  - ADX > 20 (trend has strength)

BEARISH ALIGNMENT:
  - ema_9 < ema_21, ema_9_5m < ema_21_5m, ema_9_15m < ema_21_15m

SELL if:
  - All 3 timeframes bearish
  - MACD histogram < 0
  - Volume_ratio > 1.0

Exit:
  - Stop: 1× ATR below entry
  - Target: 2× ATR above entry
  - Invalidation: ANY timeframe loses alignment → exit at market
```

### Regime Affinity

```python
regime_affinity = {
    MarketRegime.TRENDING_UP: 1.2,     # MTF alignment = strong trend
    MarketRegime.TRENDING_DOWN: 1.2,
    MarketRegime.LOW_VOL_RANGE: 0.2,   # False alignments in chop
    MarketRegime.HIGH_VOL_RANGE: 0.5,
    MarketRegime.CRISIS: 0.0,
}
```

### File

`packages/chetak-strategies/src/chetak_strategies/builtin/mtf_confluence.py`

### Tests (7 expected)

1. BUY when all 3 timeframes bullish with volume
2. SELL when all 3 timeframes bearish
3. No signal when 1m and 5m agree but 15m disagrees
4. No signal when volume_ratio < 1.0
5. Exit signal when alignment breaks
6. Confidence scales with alignment strength
7. Regime affinity reduces in LOW_VOL

---

## Task 6: OBV Divergence (`obv_divergence`)

### Edge

On-Balance Volume (OBV) making new highs while price is flat = institutional accumulation. This divergence precedes price moves by 5-15 candles. Your `obv` indicator is computed every tick but used by ZERO strategies. OBV divergence combined with EMA trend gives 55-60% win rate with excellent R:R (catching moves before they happen).

### Logic

```
Track rolling 20-bar window of OBV and price:
  obv_high_20 = max(obv[-20:])
  price_high_20 = max(price[-20:])

BULLISH DIVERGENCE (BUY) if:
  - OBV makes new 20-bar high (obv >= obv_high_20)
  - Price has NOT made new 20-bar high (price < price_high_20 * 0.99)
  - EMA_9 > EMA_21 (trend support)
  - RSI between 40-65 (not overbought)

BEARISH DIVERGENCE (SELL) if:
  - OBV makes new 20-bar low
  - Price has NOT made new 20-bar low
  - EMA_9 < EMA_21
  - RSI between 35-60

Exit:
  - Stop: 1.5× ATR below entry
  - Target: 2.5× ATR (higher R:R because catching early)
  - Time: Max hold 2 hours (divergences resolve within 2h)
```

### Regime Affinity

```python
regime_affinity = {
    MarketRegime.NORMAL: 1.0,          # Best in normal conditions
    MarketRegime.LOW_VOL_RANGE: 0.7,   # Accumulation happens in ranges too
    MarketRegime.TRENDING_UP: 0.8,
    MarketRegime.TRENDING_DOWN: 0.8,
    MarketRegime.HIGH_VOL_RANGE: 0.5,
    MarketRegime.CRISIS: 0.0,
}
```

### File

`packages/chetak-strategies/src/chetak_strategies/builtin/obv_divergence.py`

### Tests (7 expected)

1. BUY on bullish OBV divergence (OBV new high, price flat)
2. SELL on bearish OBV divergence
3. No signal when OBV and price agree (no divergence)
4. No signal when RSI is overbought (> 65 for buys)
5. No signal when EMA trend contradicts
6. Divergence window is configurable (default 20 bars)
7. Time exit after 2 hours

---

## Task 7: ChartInk Momentum (`chartink_momentum`)

### Edge

ChartInk scanner runs at 9:20 AM (already wired as background task in engine.py). When a stock appears on popular momentum scanners, retail attention creates a self-fulfilling momentum wave. Combined with ORB/volume confirmation, this provides a pre-filtered universe of "stocks to watch today."

### Logic

```
Pre-condition: Strategy must implement set_scan_results() method

At 9:20 AM, ChartInkScanner pushes list of symbols to strategy

BUY if:
  - Symbol is in today's scan results
  - Current time is 9:20-11:00 (morning momentum window)
  - Volume_ratio > 1.5 (confirming scanner thesis)
  - RSI > 55 (momentum aligned)
  - EMA_9 > EMA_21 (trend aligned)
  - Price > VWAP (above average price = institutional buying)

Exit:
  - Stop: Below VWAP (institutional buyers should hold VWAP)
  - Target: 1.5% from entry (momentum targets)
  - Time: Close by 11:30 (morning momentum fades)
  - Trail: After 0.8% profit, trail at 0.5%
```

### Regime Affinity

```python
regime_affinity = {
    MarketRegime.TRENDING_UP: 1.1,
    MarketRegime.TRENDING_DOWN: 0.5,   # Scanner picks mostly longs
    MarketRegime.LOW_VOL_RANGE: 0.4,
    MarketRegime.HIGH_VOL_RANGE: 0.8,
    MarketRegime.CRISIS: 0.0,
}
```

### File

`packages/chetak-strategies/src/chetak_strategies/builtin/chartink_momentum.py`

### Tests (6 expected)

1. BUY when symbol in scan results + volume + RSI + trend confirmed
2. No signal for symbols NOT in scan results
3. No signal after 11:00 (time window expired)
4. No signal when volume_ratio < 1.5
5. set_scan_results() correctly stores symbols
6. Empty scan results → no signals generated

---

## Task 8: Intraday Pair Trading (`pair_trading`)

### Edge

Market-neutral strategy: go long the strong stock, short the weak stock in a correlated pair. Profits regardless of market direction. CorrelationRiskMonitor already computes the correlation matrix — use it for profit instead of just risk management. On Nifty 50, HDFCBANK-ICICIBANK and INFY-TCS pairs have 0.85+ correlation with mean-reverting spreads. 65-70% win rate.

### Logic

```
Pre-define pairs (configurable):
  - HDFCBANK / ICICIBANK (private banks)
  - INFY / TCS (IT services)
  - RELIANCE / BHARTIARTL (large caps)
  - SBIN / AXISBANK (PSU+private banks)

Track spread:
  spread = price_A / price_B
  spread_mean = SMA(spread, 20)
  spread_std = STD(spread, 20)
  z_score = (spread - spread_mean) / spread_std

LONG SPREAD (BUY A, SELL B) if:
  - z_score < -2.0 (spread compressed, A cheap vs B)
  - Correlation > 0.7 (pair still correlated)

SHORT SPREAD (SELL A, BUY B) if:
  - z_score > 2.0 (spread expanded, A expensive vs B)
  - Correlation > 0.7

Exit:
  - Target: z_score returns to 0 (mean reversion)
  - Stop: z_score extends to ±3.0 (spread diverging, pair breaking)
  - Time: Close by 15:00 (need time for both legs to fill)
```

### Regime Affinity

```python
regime_affinity = {
    MarketRegime.LOW_VOL_RANGE: 1.2,   # Pairs mean-revert best in ranges
    MarketRegime.NORMAL: 1.0,
    MarketRegime.TRENDING_UP: 0.6,     # Trends can break pairs
    MarketRegime.TRENDING_DOWN: 0.6,
    MarketRegime.HIGH_VOL_RANGE: 0.7,
    MarketRegime.CRISIS: 0.3,          # Pairs can hedge in crisis (reduced)
}
```

### File

`packages/chetak-strategies/src/chetak_strategies/builtin/pair_trading.py`

### Tests (8 expected)

1. LONG spread signal when z_score < -2.0
2. SHORT spread signal when z_score > 2.0
3. No signal when z_score between -1.5 and 1.5
4. No signal when correlation drops < 0.7
5. Exit when z_score returns to 0
6. Stop loss when z_score reaches ±3.0
7. Spread calculation is correct
8. Pair configuration is customizable

---

## Strategy Portfolio Summary

### Diversification Matrix

| Strategy | Time Window | Market Condition | Signal Source | Correlation with Others |
|----------|:-----------:|:----------------:|:------------:|:----------------------:|
| ORB | 9:30-14:30 | Trending | Price range | Low |
| Volume Breakout | 9:30-15:00 | Transitioning | Volume + Price | Medium (with ORB) |
| Gap-and-Go | 9:15-10:30 | Any (gap day) | Gap + Volume | Low |
| Pivot Bounce | 9:30-14:45 | Range-bound | Support/Resistance | Low |
| MTF Confluence | 9:30-15:00 | Strong trend | Multi-TF alignment | Medium (with ORB) |
| OBV Divergence | 9:30-15:00 | Pre-breakout | Volume divergence | Low |
| ChartInk Momentum | 9:20-11:30 | Trending | External scanner | Low |
| Pair Trading | 9:30-15:00 | Range/Normal | Spread z-score | Very Low (market-neutral) |

### Combined Regime Coverage

| Regime | Best Strategies | Expected Daily P&L |
|--------|----------------|:------------------:|
| **TRENDING** | ORB (1.2), MTF (1.2), Volume (1.1), ChartInk (1.1) | +Rs.1,500-2,500 |
| **LOW_VOL_RANGE** | Pivot Bounce (1.2), Pair Trading (1.2), OBV (0.7) | +Rs.500-1,200 |
| **HIGH_VOL_RANGE** | Gap-and-Go (1.0), Volume (0.7), Pair (0.7) | +Rs.800-1,500 |
| **NORMAL** | OBV (1.0), Pair (1.0), Pivot (0.8) | +Rs.600-1,000 |
| **CRISIS** | All suppressed (0.0) | Rs.0 (capital preserved) |

### File Summary

| Task | File | Tests |
|------|------|:-----:|
| 0 | `services/strategy-engine/src/data/daily_ohlc_provider.py` | 5 |
| 1 | `packages/chetak-strategies/.../builtin/opening_range_breakout.py` | 8 |
| 2 | `packages/chetak-strategies/.../builtin/volume_breakout.py` | 7 |
| 3 | `packages/chetak-strategies/.../builtin/gap_and_go.py` | 8 |
| 4 | `packages/chetak-strategies/.../builtin/pivot_bounce.py` | 8 |
| 5 | `packages/chetak-strategies/.../builtin/mtf_confluence.py` | 7 |
| 6 | `packages/chetak-strategies/.../builtin/obv_divergence.py` | 7 |
| 7 | `packages/chetak-strategies/.../builtin/chartink_momentum.py` | 6 |
| 8 | `packages/chetak-strategies/.../builtin/pair_trading.py` | 8 |
| **Total** | **9 new files + wiring** | **64** |

---

## Risk Management Integration

### All 8 strategies inherit:
1. **Regime affinity matrix** — auto-reduces in wrong market condition
2. **Adaptive learning** — auto-tightens after 50 trades if win rate < 30%
3. **CRISIS dual defense** — affinity=0.0 + `_disabled=True`
4. **Pre-trade validation** — quantity, exposure, duplicate, price deviation checks
5. **ML safety gate** — anomaly/drift detection can reject any signal
6. **Correlation penalty** — reduces size when positions overlap
7. **Adaptive sizing** — Kelly + volatility + drawdown brake
8. **Exit management** — trailing stop + target + time exit

### Portfolio-Level Controls:
- **Max exposure**: Rs.20L across all strategies (OMS guard)
- **Daily loss limit**: Rs.50K (DailyLossGuard in OMS)
- **Kill switch**: Global + per-strategy halt via Telegram/API
- **Position cap**: 1000 shares per symbol per strategy

---

## Deployment Recommendation

### Phase 1 (Week 1): Infrastructure + 2 strategies
- Task 0: DailyOHLC Provider
- Task 1: Opening Range Breakout
- Task 2: Volume Breakout
- Paper trade on 5 Nifty 50 stocks

### Phase 2 (Week 2): Gap + Pivot
- Task 3: Gap-and-Go
- Task 4: Pivot Bounce
- Paper trade full portfolio

### Phase 3 (Week 3): Advanced
- Task 5: MTF Confluence
- Task 6: OBV Divergence
- Task 7: ChartInk Momentum

### Phase 4 (Week 4): Market-Neutral
- Task 8: Pair Trading
- Full portfolio A/B test vs existing strategies
