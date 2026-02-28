# Nifty 50 Data Collection + Backtesting + Strategy Creation

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a complete pipeline to download Nifty 50 historical data (3+ years), store in TimescaleDB, create 3 new strategies (Bollinger breakout, RSI-ADX trend, VWAP momentum), and run batch backtests across all 50 symbols.

**Architecture:** Standalone Python scripts for data collection (no Docker dependency for download, only for storage). yfinance for daily data (3+ years, free), Fyers API for intraday data (100-day rolling window). Strategies are pure Q-Logic (chetak-strategies package). Batch backtester orchestrates BacktestEngine across multiple symbols x strategies.

**Tech Stack:** Python 3.12, yfinance, httpx (Fyers API), psycopg2 (direct DB), asyncpg (async), chetak-strategies (IndicatorEngine, BaseStrategy), BacktestEngine (simulation service)

---

## Pre-Flight: Docker + Dependencies

Before any data tasks, ensure TimescaleDB is running and yfinance is available.

### Step 1: Start Docker stack (if not running)

Only need vault (TimescaleDB) and pulse (Redis) for data collection:

    docker compose -f infrastructure/docker/docker-compose.yml up -d vault pulse

### Step 2: Verify DB is accessible

    docker exec chetak-vault psql -U chetak -d trading_db -c "SELECT count(*) FROM market_data.ohlcv_1m;"

### Step 3: Install yfinance

    pip install yfinance

---

## Task 1: Nifty 50 Symbol List

**Files:**
- Create: `scripts/data/nifty50_symbols.csv`

**Context:** No Nifty 50 list exists in the codebase. Existing seed script (`scripts/seed_market_data.py`) only has 5 symbols. We need all 50 constituents with both NSE equity format (`NSE:RELIANCE-EQ`) for backtesting and yfinance format (`RELIANCE.NS`) for downloads.

### Step 1: Create the data directory and CSV

The CSV maps between three formats: NSE equity (for our DB/backtester), yfinance ticker, Fyers symbol, sector, and approximate index weight.

50 rows covering: RELIANCE, TCS, HDFCBANK, INFY, ICICIBANK, HINDUNILVR, ITC, SBIN, BHARTIARTL, KOTAKBANK, LT, AXISBANK, BAJFINANCE, MARUTI, HCLTECH, TITAN, ASIANPAINT, SUNPHARMA, BAJAJFINSV, WIPRO, ULTRACEMCO, NESTLEIND, TATAMOTORS, NTPC, POWERGRID, ONGC, M&M, TATASTEEL, ADANIENT, ADANIPORTS, JSWSTEEL, TECHM, COALINDIA, BRITANNIA, INDUSINDBK, HINDALCO, CIPLA, DRREDDY, APOLLOHOSP, SBILIFE, GRASIM, DIVISLAB, BPCL, EICHERMOT, TATACONSUM, HEROMOTOCO, BAJAJ-AUTO, HDFCLIFE, SHRIRAMFIN, BEL.

### Step 2: Commit

    git add scripts/data/
    git commit -m "data: add Nifty 50 symbol list with yfinance/Fyers mappings"

---

## Task 2: yfinance Daily Data Downloader

**Files:**
- Create: `scripts/download_daily_data.py`

**Context:** yfinance provides free daily OHLCV data going back 3+ years for `.NS` (NSE) tickers. Store into `market_data.ohlcv_daily` table. Schema: `(ts TIMESTAMPTZ, symbol VARCHAR(50), o, h, l, c DOUBLE PRECISION, v BIGINT)`. Idempotent via ON CONFLICT upsert.

### Step 1: Write the download script

Key design:
- Reads symbols from `scripts/data/nifty50_symbols.csv` via csv.DictReader
- Uses `yf.Ticker(ticker).history(start=..., end=...)` for each symbol
- Stores into `market_data.ohlcv_daily` via psycopg2 `execute_values` with page_size=5000
- 0.5s sleep between symbols (yfinance rate limit courtesy)
- ON CONFLICT upsert on (ts, symbol)
- CLI args: `--years`, `--symbols` (comma-separated or "all"), `--host/--port/--db/--user/--password`
- Progress: prints `[N/50] SYMBOL (ticker) ... NNN rows`
- Summary: total rows stored, list of failures

Pattern reference: `scripts/seed_market_data.py` for DB connection + execute_values pattern.

### Step 2: Test with 2 symbols

Run: `python scripts/download_daily_data.py --symbols "RELIANCE,TCS" --years 3`
Expected: ~750 rows per symbol (252 trading days x 3 years)

### Step 3: Run full Nifty 50 download

Run: `python scripts/download_daily_data.py --years 3`
Expected: ~37,500 total rows. Takes ~2-3 minutes.

### Step 4: Verify in DB

    docker exec chetak-vault psql -U chetak -d trading_db -c "
    SELECT symbol, count(*), min(ts)::date, max(ts)::date
    FROM market_data.ohlcv_daily
    GROUP BY symbol ORDER BY symbol LIMIT 10;"

### Step 5: Commit

    git add scripts/download_daily_data.py
    git commit -m "feat(scripts): add yfinance daily data downloader for Nifty 50"

---

## Task 3: Multi-Timeframe Aggregation Script

**Files:**
- Create: `scripts/aggregate_timeframes.py`

**Context:** Once we have 1m data, we need to fill 5m/15m/1h tables. Worker Celery beat handles incremental, but for bulk historical data we need a standalone script. TimescaleDB time_bucket does the heavy lifting.

### Step 1: Write the aggregation script

Key SQL pattern for each target timeframe:

    INSERT INTO market_data.ohlcv_5m (ts, symbol, o, h, l, c, v)
    SELECT time_bucket('5 minutes', ts), symbol,
           (array_agg(o ORDER BY ts))[1], max(h), min(l),
           (array_agg(c ORDER BY ts DESC))[1], sum(v)
    FROM market_data.ohlcv_1m
    GROUP BY 1, 2
    ON CONFLICT (ts, symbol) DO UPDATE SET ...

Aggregation targets: 1m -> 5m, 15m, 1h, daily.
CLI args: `--symbol` (optional filter), `--host/--port/--db/--user/--password`.
Reports row counts per table at end.

### Step 2: Run and verify

Run: `python scripts/aggregate_timeframes.py`

### Step 3: Commit

    git add scripts/aggregate_timeframes.py
    git commit -m "feat(scripts): add multi-timeframe OHLCV aggregation script"

---

## Task 4: Bollinger Breakout Strategy

**Files:**
- Create: `packages/chetak-strategies/src/chetak_strategies/builtin/bollinger_breakout.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/__init__.py` (add import + __all__)
- Create: `packages/chetak-strategies/tests/test_bollinger_breakout.py`

**Context:** Existing `mean_reversion.py` buys at lower BB, sells at upper (fades extremes). This does the OPPOSITE -- buys breakouts ABOVE upper band with volume confirmation, sells breakdowns BELOW lower band. Captures trending moves when volatility expands.

**Indicator keys used:** `bb_upper`, `bb_lower`, `bb_middle`, `volume_ratio`, `atr_14` from IndicatorEngine.

### Step 1: Write the failing test

7 test cases:
1. `test_no_signal_without_indicators` -- on_tick returns None when indicators not warmed up
2. `test_buy_on_upper_breakout` -- price > bb_upper + volume > threshold = BUY
3. `test_sell_on_lower_breakdown` -- price < bb_lower + volume > threshold = SELL
4. `test_no_signal_inside_bands` -- price between bands = None
5. `test_no_signal_low_volume` -- breakout without volume = None
6. `test_cooldown_prevents_rapid_signals` -- second signal within 5min = None
7. `test_registered_in_registry` -- "bollinger_breakout" in STRATEGY_REGISTRY

### Step 2: Run test to verify it fails

Run: `cd packages/chetak-strategies && python -m pytest tests/test_bollinger_breakout.py -v`
Expected: FAIL -- ModuleNotFoundError

### Step 3: Write the strategy

    @register_strategy("bollinger_breakout")
    class BollingerBreakoutStrategy(BaseStrategy):

Key logic:
- Volume filter: `vol_ratio < self._volume_mult` -> return None
- Cooldown: `now - last < self._min_interval_ms` -> return None
- BUY: `tick.price > bb_upper` with confidence = 0.5 + excess/band_width
- SELL: `tick.price < bb_lower` with confidence = 0.5 + excess/band_width
- Default params: `volume_multiplier=1.2`, `min_signal_interval_ms=300_000`

### Step 4: Register in `__init__.py`

Add import line and __all__ entry. Same pattern as existing 8 strategies.

### Step 5: Run tests

Run: `cd packages/chetak-strategies && python -m pytest tests/test_bollinger_breakout.py -v`
Expected: 7 passed

### Step 6: Run full strategy suite

Run: `cd packages/chetak-strategies && python -m pytest tests/ -v`
Expected: 99 passed (92 + 7)

### Step 7: Commit

    git add packages/chetak-strategies/
    git commit -m "feat(strategies): add Bollinger Breakout strategy"

---

## Task 5: RSI-ADX Trend Strategy

**Files:**
- Create: `packages/chetak-strategies/src/chetak_strategies/builtin/rsi_adx_trend.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/__init__.py`
- Create: `packages/chetak-strategies/tests/test_rsi_adx_trend.py`

**Context:** Uses ADX to confirm trend strength + RSI for entry timing. ADX > 25 = trending. RSI pulling back to 35-50 in uptrend (price > EMA) = buy the dip. RSI bouncing to 50-65 in downtrend (price < EMA) = sell the bounce. Combines momentum confirmation with optimal entry timing.

**Indicator keys used:** `adx_14`, `rsi_14`, `ema_21`, `atr_14` from IndicatorEngine.

### Step 1: Write the failing test

7 test cases:
1. `test_no_signal_without_indicators`
2. `test_buy_in_uptrend_pullback` -- ADX>25 + price>EMA + RSI in 35-50 = BUY
3. `test_sell_in_downtrend_bounce` -- ADX>25 + price<EMA + RSI in 50-65 = SELL
4. `test_no_signal_weak_trend` -- ADX<25 = no signal
5. `test_no_signal_rsi_too_extreme` -- RSI outside pullback zone = no signal
6. `test_cooldown`
7. `test_registered_in_registry`

### Step 2: Run test to verify it fails

Run: `cd packages/chetak-strategies && python -m pytest tests/test_rsi_adx_trend.py -v`
Expected: FAIL -- ModuleNotFoundError

### Step 3: Write the strategy

    @register_strategy("rsi_adx_trend")
    class RSIADXTrendStrategy(BaseStrategy):

Key logic:
- ADX filter: `adx < self._adx_threshold` -> return None
- Uptrend entry: `tick.price > ema` AND `rsi_buy_low <= rsi <= rsi_buy_high`
- Downtrend entry: `tick.price < ema` AND `rsi_sell_low <= rsi <= rsi_sell_high`
- Confidence: 0.4 + 0.3*adx_score + 0.3*rsi_score
- Default params: `adx_threshold=25`, `rsi_buy_low=35`, `rsi_buy_high=50`, `rsi_sell_low=50`, `rsi_sell_high=65`, `ema_period=21`

### Step 4-6: Same TDD pattern as Task 4

### Step 7: Commit

    git add packages/chetak-strategies/
    git commit -m "feat(strategies): add RSI-ADX Trend strategy"

---

## Task 6: VWAP Momentum Strategy

**Files:**
- Create: `packages/chetak-strategies/src/chetak_strategies/builtin/vwap_momentum.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/__init__.py`
- Create: `packages/chetak-strategies/tests/test_vwap_momentum.py`

**Context:** Existing `vwap_reversion.py` fades moves away from VWAP. This FOLLOWS VWAP crossovers. Buy when price crosses above VWAP with rising EMA (institutional buying flow), sell when price crosses below VWAP with falling EMA. Crossover detection via prev_above_vwap state.

**Indicator keys used:** `vwap`, `ema_9`, `volume_ratio`, `atr_14` from IndicatorEngine.

### Step 1: Write the failing test

5 test cases:
1. `test_no_signal_without_indicators`
2. `test_buy_above_vwap_with_momentum` -- cross above VWAP + EMA rising = BUY
3. `test_sell_below_vwap_with_momentum` -- cross below VWAP + EMA falling = SELL
4. `test_no_signal_without_crossover` -- already above (no cross) = None
5. `test_registered_in_registry`

### Step 2: Run test to verify it fails

Run: `cd packages/chetak-strategies && python -m pytest tests/test_vwap_momentum.py -v`
Expected: FAIL -- ModuleNotFoundError

### Step 3: Write the strategy

    @register_strategy("vwap_momentum")
    class VWAPMomentumStrategy(BaseStrategy):

Key logic:
- Track `_prev_above_vwap` and `_prev_ema` per symbol for crossover detection
- Cross above VWAP + `ema > prev_ema` (rising) -> BUY
- Cross below VWAP + `ema <= prev_ema` (falling) -> SELL
- Confidence: 0.6 + distance_from_vwap_pct * 0.1
- Default params: `ema_period=9`, `min_signal_interval_ms=300_000`

### Step 4-6: Same TDD pattern

### Step 7: Commit

    git add packages/chetak-strategies/
    git commit -m "feat(strategies): add VWAP Momentum strategy"

---

## Task 7: Batch Backtest Runner

**Files:**
- Create: `scripts/batch_backtest.py`

**Context:** BacktestEngine runs one strategy x one symbol set at a time. We need to run ALL strategies across ALL Nifty 50 symbols and compare results. The script reads the symbol CSV, iterates over strategies from STRATEGY_REGISTRY, runs backtests, and writes a summary CSV + JSON report.

**Requires:** Docker TimescaleDB running with historical data loaded (from Tasks 2-3).

### Step 1: Write the batch runner

Key design:
- Adds package/service paths to sys.path for imports
- Reads STRATEGY_REGISTRY for available strategies
- Reads symbols from CSV
- For each strategy: calls `BacktestEngine(dsn).run(config)` with all symbols
- CLI args: `--strategies` (comma-separated or "all"), `--symbols`, `--start`, `--end`, `--capital`, `--output`
- Output: `reports/backtests/backtest_YYYYMMDD_HHMMSS.csv` + `.json`
- Console summary table sorted by Sharpe ratio:

        =========================================================================
        Strategy                     PnL    Sharpe   MaxDD    Win%   Trades
        -------------------------------------------------------------------------
        rsi_adx_trend            +42,500    1.234   -8.50%   54.3%      127
        bollinger_breakout       +31,200    0.987  -12.10%   48.7%      203
        ...
        =========================================================================

### Step 2: Test with limited scope

Run: `python scripts/batch_backtest.py --strategies "ema_crossover,bollinger_breakout" --symbols "RELIANCE,TCS"`

### Step 3: Run full batch (after data loaded)

Run: `python scripts/batch_backtest.py --start 2023-01-01`

### Step 4: Commit

    git add scripts/batch_backtest.py
    git commit -m "feat(scripts): add batch backtest runner for Nifty 50"

---

## Task 8: Seed Script Expansion

**Files:**
- Modify: `scripts/seed_market_data.py`

**Context:** Current seeder only generates 5 symbols x 30 days. Expand to top 10 Nifty 50 symbols for better offline testing. Add `--aggregate` flag that auto-populates 5m/15m/1h/daily after seeding 1m data.

### Step 1: Add 5 more symbols

Add to SYMBOLS dict: INFY (3950, 0.014), ICICIBANK (1050, 0.016), BHARTIARTL (1650, 0.018), SBIN (780, 0.017), ITC (470, 0.012). All with realistic base prices and volatility.

### Step 2: Add --aggregate flag

After seeding ohlcv_1m, if `--aggregate` is passed, run the same SQL as aggregate_timeframes.py to populate higher timeframes.

### Step 3: Run and verify

Run: `python scripts/seed_market_data.py --days 60 --aggregate`
Expected: 10 symbols x 60 days x 375 min = 225K rows in ohlcv_1m, plus aggregated rows.

### Step 4: Commit

    git add scripts/seed_market_data.py
    git commit -m "feat(scripts): expand seed script to 10 symbols + multi-timeframe"

---

## Final Verification

### Step 1: Run all strategy tests

    cd packages/chetak-strategies && python -m pytest tests/ -v

Expected: ~111 passed (92 original + 7 bollinger + 7 rsi_adx + 5 vwap_momentum)

### Step 2: Run lint

    ruff check scripts/ packages/chetak-strategies/src packages/chetak-strategies/tests

### Step 3: Verify strategy count

    python -c "
    import sys; sys.path.insert(0, 'packages/chetak-strategies/src')
    from chetak_strategies import STRATEGY_REGISTRY
    print(f'{len(STRATEGY_REGISTRY)} strategies: {sorted(STRATEGY_REGISTRY.keys())}')
    "

Expected: 11 strategies (8 original + bollinger_breakout + rsi_adx_trend + vwap_momentum)

### Step 4: End-to-end (with Docker)

    # 1. Start DB
    docker compose -f infrastructure/docker/docker-compose.yml up -d vault pulse

    # 2. Seed synthetic data
    python scripts/seed_market_data.py --days 60 --aggregate

    # 3. Run batch backtest on synthetic data
    python scripts/batch_backtest.py --start 2026-01-01

    # 4. Download real daily data
    python scripts/download_daily_data.py --years 3

    # 5. Run batch backtest on real data
    python scripts/batch_backtest.py --start 2023-01-01

---

## Summary

| Task | What | Files | New Tests |
|------|------|-------|-----------|
| 1 | Nifty 50 symbol CSV | 1 | 0 |
| 2 | yfinance daily downloader | 1 | manual |
| 3 | Multi-timeframe aggregation | 1 | manual |
| 4 | Bollinger Breakout strategy | 3 | 7 |
| 5 | RSI-ADX Trend strategy | 3 | 7 |
| 6 | VWAP Momentum strategy | 3 | 5 |
| 7 | Batch backtest runner | 1 | manual |
| 8 | Seed script expansion | 1 | manual |
| **Total** | | **14** | **19** |

**Deferred to Nifty 500 scale-up:**
- Fyers intraday bulk downloader (needs live auth token, 100-day limit per call)
- ML signal scorer integration (XGBoost on strategy features)
- Sector rotation strategy (needs fundamental data)
- Walk-forward optimization + parameter grid search
- Real-time paper trading integration
