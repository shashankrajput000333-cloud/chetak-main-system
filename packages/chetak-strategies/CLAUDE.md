# Chetak Strategies Package - Claude Code Context

> Auto-loaded when working in `packages/chetak-strategies/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
pytest tests/ -v                     # 381 tests expected
ruff check src/ tests/
```

## Architecture

This is a **Q-Logic** package — pure Python, ZERO infra imports. No asyncpg, redis, kafka, grpc, or httpx allowed.

```
src/chetak_strategies/
├── base.py              # BaseStrategy ABC + Signal dataclass
├── registry.py          # @register_strategy decorator + STRATEGY_REGISTRY
├── options/             # Options strategies package
│   ├── __init__.py      # OptionsStrategy base class
│   ├── covered_call.py  # CoveredCallStrategy (sell OTM call)
│   ├── bull_call_spread.py  # BullCallSpreadStrategy (2-leg)
│   ├── iron_condor.py   # IronCondorStrategy (4-leg)
│   └── straddle.py      # StraddleStrategy (ATM call+put)
├── indicators/
│   └── engine.py        # IndicatorEngine (multi-timeframe, numpy, optional numba)
├── builtin/             # 19 registered equity strategies
│   ├── bollinger_breakout.py
│   ├── chartink_momentum.py
│   ├── ema_crossover.py
│   ├── gap_and_go.py
│   ├── macd_momentum.py
│   ├── mean_reversion.py
│   ├── ml_signal.py
│   ├── momentum_intraday.py
│   ├── mtf_confluence.py
│   ├── obv_divergence.py
│   ├── opening_range_breakout.py
│   ├── pair_trading.py
│   ├── pivot_bounce.py
│   ├── rsi_adx_trend.py
│   ├── stochastic_scalper.py
│   ├── supertrend_follow.py
│   ├── volume_breakout.py
│   ├── vwap_momentum.py
│   └── vwap_reversion.py
├── regime/
│   ├── __init__.py
│   ├── detector.py      # RegimeDetector (pure math)
│   ├── hurst.py         # HurstExponent (R/S analysis)
│   └── sector_rotation.py  # SectorRotationDetector
└── risk/
    └── correlation_monitor.py  # CorrelationRiskMonitor (pure math)
```

## BaseStrategy Interface

```python
class BaseStrategy(ABC):
    # Abstract (must implement):
    async def on_start(self) -> None: ...
    async def on_tick(self, tick: NormalizedTick) -> Signal | None: ...
    async def on_stop(self) -> None: ...

    # Optional (override if needed):
    def on_signal(self, signal: Signal) -> OrderRequest | None: ...  # Default: OrderRequest(quantity=0) for adaptive sizing
    async def on_fill(self, fill) -> None: ...
    async def on_exit_signal(self, symbol: str) -> Signal | None: ...
    async def on_eod(self) -> None: ...  # Called at 15:15 IST
```

**Instance variables set by engine**:
- `self._indicator_state: dict[str, Any]` — shared indicators injected per tick
- `self._current_regime` — regime detector result
- `self.config: dict` — strategy parameters from DB

## Signal Confidence Clamping

```python
class Signal:
    def __init__(self, ..., confidence: float = 1.0):
        self.confidence = max(0.0, min(1.0, confidence))
```
Strategies CANNOT set confidence > 1.0 or < 0.0. The constructor silently clamps.

## Registration Pattern

```python
from chetak_strategies import register_strategy

@register_strategy("my_strategy")
class MyStrategy(BaseStrategy):
    required_deps = ("model_server",)  # DI dependencies
    ...
```

- `STRATEGY_REGISTRY` dict: `{"ema_crossover": EmaCrossover, ...}`
- `register_strategy("name")` is a decorator from `Registry[BaseStrategy]`
- New strategy files MUST be imported in `builtin/__init__.py` for auto-registration

## Indicator Engine

**Location gotcha**: `strategy-engine/src/signal_pipeline/indicator_engine.py` is a RE-EXPORT. Edit `packages/chetak-strategies/src/chetak_strategies/indicators/engine.py` instead.

### Supported Indicators (all timeframes: 1m, 5m, 15m, 1h, 1d)

| Indicator | Key Pattern | Min Bars |
|-----------|-------------|----------|
| SMA | `sma_20`, `sma_50_5m` | period |
| EMA | `ema_9`, `ema_21_15m` | period |
| RSI (Wilder's) | `rsi_14`, `rsi_14_5m` | 15 |
| MACD (12/26/9) | `macd`, `macd_signal`, `macd_histogram` | 26 |
| Bollinger Bands | `bb_upper`, `bb_middle`, `bb_lower` | 20 |
| ATR | `atr_14` | 15 |
| ADX | `adx_14` | 28 |
| Stochastic | `stoch_k`, `stoch_d` | 14 |
| CCI | `cci_20` | 20 |
| Ichimoku Cloud | `ichimoku_tenkan`, `ichimoku_kijun`, `ichimoku_spanA`, `ichimoku_spanB` | 52 |
| TRIX | `trix_14` | 42 |
| Ultimate Oscillator | `ultosc` | 29 |
| Mass Index | `mass_index` | 34 |
| Keltner Squeeze | `kc_squeeze` (1.0=squeeze, 0.0=no squeeze) | 21 |
| VWAP | `vwap` | 1 (resets daily) |
| OBV | `obv` | 1 |
| Volume MA/Ratio | `volume_ma_20`, `volume_ratio` | 20 |

### Key naming: `<indicator>_<period>[_<timeframe>]` — 1m timeframe has NO suffix.

### New Indicator Details (2026-03-23)
- **Ichimoku Cloud**: Tenkan-sen (9-period midpoint), Kijun-sen (26-period midpoint), Senkou Span A/B. Classic trend-following overlay.
- **TRIX**: Rate of change of triple-smoothed EMA(14). Filters noise; positive = bullish, negative = bearish.
- **Ultimate Oscillator**: Multi-timeframe momentum (7/14/28 weighted 4:2:1). Range [0,100], >70 overbought, <30 oversold.
- **Mass Index**: Sum of 25 EMA9(H-L)/EMA9(EMA9(H-L)) ratios. Baseline ~25.0. >27 = reversal bulge (volatility expansion).
- **Keltner Squeeze**: Binary (1.0/0.0). Detects Bollinger Bands inside Keltner Channel = low volatility compression, breakout imminent.

### Performance
- Optional numba JIT (`_HAS_NUMBA` flag) for ~5-10x speedup on EMA
- Rolling `deque(maxlen=500)` candles per symbol per timeframe
- `sliding_window_view` for O(n) Stochastic instead of O(n*k) loop

## Regime Affinity System

Every strategy declares a `regime_affinity` dict mapping `MarketRegime → float` multiplier (0.0-1.2):

```python
class MyStrategy(BaseStrategy):
    regime_affinity = {
        MarketRegime.TRENDING: 1.0,
        MarketRegime.HIGH_VOL: 0.6,
        MarketRegime.LOW_VOL_RANGE: 0.2,  # suppress in choppy markets
        MarketRegime.CRISIS: 0.0,          # dual defense: affinity + _disabled
        MarketRegime.NORMAL: 0.8,
    }

    def adjust_for_regime(self, regime: MarketRegime) -> None:
        """Adjust internal parameters for current regime. Called per tick."""
        if regime == MarketRegime.CRISIS:
            self._disabled = True  # on_tick() checks this and returns None
            return
        self._disabled = False
        # Optionally tighten/loosen thresholds per regime
```

**Gotchas:**
- `regime_affinity` defaults on BaseStrategy: 0.5 for all regimes, 0.0 for CRISIS
- CRISIS affinity=0.0 does NOT fully suppress signals — `max(1, int(qty * penalty))` floor gives qty=1. Must also set `self._disabled = True` in `adjust_for_regime()` + guard in `on_tick()`
- Affinity > 1.0 (e.g., 1.2) boosts position size for strategies that thrive in that regime
- `signal_service.py` combines: `combined_penalty *= static_affinity * adaptive_factor`
- Adaptive factor auto-adjusts after 50 trades per (strategy, regime) pair based on win-rate

## Gotchas

### Strategy Development
- **`on_signal()` returns OrderRequest**: Default returns `OrderRequest(quantity=0)` which tells the adaptive sizer to compute quantity. Override to set explicit quantity. Returning `None` silently drops the signal (was a 9-day bug pre-bf2e03b). All 19 builtin strategies rely on the default.
- **`_indicator_state` pattern**: All 19 builtin strategies MUST use `self._indicator_state or self._indicator_engine.on_tick(tick)`. Engine injects shared indicators per tick. If you skip this check, backtesting breaks (backtester doesn't inject shared state).
- **Indicator key contract test**: `test_indicator_key_contracts.py` verifies every strategy's `indicators.get()` keys match IndicatorEngine output. Runs in CI. Historical bugs: `ema_9_ratio` (never produced), `bb_position` (never produced). New strategies MUST pass this test.
- **ATR uses Wilder's smoothing (not SMA)**: `_atr()` uses SMA seed + exponential loop. Do NOT simplify to `np.mean()`. Test: `test_atr_wilders.py`.
- **`get_param()` helper**: Use `self.get_param("fast_period", 9)` for safe config access with defaults. Never raw `self.config["key"]` which throws on missing keys.
- **`required_deps` tuple**: Strategies declare DI dependencies. Engine injects from `_dep_registry`. Available: `model_server` (ML inference), `fundamental_provider` (company financials). Missing deps log warning, not crash.
- **Cooldown pattern**: All builtin strategies use `_last_signal_time` with a cooldown window to prevent signal spam. Typical: 5-minute cooldown. New strategies should follow this pattern.
- **`on_eod()` timing**: Called at 15:15 IST (before MIS squareoff at 15:15-15:20). Use for end-of-day cleanup, NOT for placing final orders.

### Indian Market Context
- **NSE sessions**: Pre-open 09:00-09:08, continuous trading 09:15-15:30, closing auction 15:30-15:40, post-market 15:40-16:00.
- **MIS squareoff**: Brokers force-close MIS/intraday positions 15:15-15:20 IST. Strategies generating signals after 15:10 risk partial execution.
- **Circuit limits**: Equities have ±2%, ±5%, ±10%, ±20% circuit limits based on volatility band. `CircuitLimitCheck` in `chetak-risk-common` validates before order submission.
- **Lot sizes (F&O)**: NIFTY=25, BANKNIFTY=15, stock F&O varies (100-10000). Strategies trading derivatives MUST size in lot multiples.
- **Symbol format**: `NSE:RELIANCE-EQ` (exchange:symbol-series). Derivatives use suffix: `NSE:NIFTY25MARCE` (no hyphen).

### Indicator Math
- **RSI uses Wilder's smoothing**: NOT Cutler's variant. Initial period uses SMA, subsequent values use exponential: `avg_gain = (prev * (period-1) + current) / period`.
- **VWAP resets daily**: `vwap_day = tick.timestamp // 86_400_000`. Cumulative price*volume resets on new day.
- **ADX needs 28 bars minimum**: ADX computation requires 14-period smoothed TR/DM, then 14-period smoothed DX. Total: 28 candles minimum.
- **Regime detection thresholds**: ADX > 25 = trending, ADX < 20 = ranging, 20-25 with ATR% > 1.5 = volatile.
- **Bollinger width uses population std**: `np.std(closes[-20:])` (ddof=0, population). Not sample std.
