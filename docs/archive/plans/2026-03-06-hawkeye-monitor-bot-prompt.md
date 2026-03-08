# Hawkeye Monitor Bot - Implementation Prompt

> Copy this entire document and paste it into a Claude web session to build the monitoring service.

---

## Task

Build a **real-time trading decision monitor and dashboard** service called `hawkeye` (container: `chetak-monitor`) for the Chetak algorithmic trading platform. This is a single-container async Python service that subscribes to all system decision channels, polls platform APIs, and reports every trading decision via:

1. **Structured stdout** (for `docker logs chetak-monitor`) — full dashboard with 60s portfolio poll
2. **Telegram messages** (to a configured chat) — real-time alerts + composite 15-min dashboard digest

## Architecture

```
                     chetak-monitor (hawkeye)
  ┌──────────────────────────────────────────────────────────┐
  │                                                          │
  │  ┌───────────────┐  ┌──────────────────────┐             │
  │  │ Redis Sub     │  │ API Reporter         │             │
  │  │ (10 channels) │  │ (15 endpoints / var) │             │
  │  └──────┬────────┘  └──────────┬───────────┘             │
  │         │                      │                         │
  │  ┌──────┴────────┐  ┌─────────┴──────────┐              │
  │  │ Redis Key     │  │ Metrics Scraper    │              │
  │  │ Watcher       │  │ (brain /metrics)   │              │
  │  │ (regime, ML,  │  └─────────┬──────────┘              │
  │  │  positions,   │            │                         │
  │  │  perf, sector)│            │                         │
  │  └──────┬────────┘            │                         │
  │         │                     │                         │
  │         ▼                     ▼                         │
  │  ┌──────────────────────────────────────┐               │
  │  │       Event Router                   │               │
  │  │  (tier classify + format + digest)   │               │
  │  └──────┬──────────────┬────────────────┘               │
  │         │              │                                │
  │         ▼              ▼                                │
  │  ┌──────────┐   ┌──────────────┐                        │
  │  │ CLI Sink │   │ Telegram     │                        │
  │  │ (stdout) │   │ Sink         │                        │
  │  └──────────┘   └──────────────┘                        │
  └──────────────────────────────────────────────────────────┘
```

### Four Input Subsystems

| Subsystem | Events | Method |
|-----------|--------|--------|
| **Redis Subscriber** | orders, fills, acks, cancels, kill switch, config updates, token refresh, instrument updates | `redis.asyncio` pub/sub on 10 channels across 2 Redis DBs |
| **Redis Key Watcher** | regime changes, ML pipeline status, ML drift alerts, ML inference records, model swaps, penalty crossings, sector phase changes, position snapshots, performance data | Poll Redis DB 2 + DB 5 keys every 5s, detect changes |
| **API Reporter** | portfolio, strategy leaderboard, risk summary, simulation status, broker health, data pipeline, health summary | `httpx` GET on forge APIs with JWT auth, variable intervals |
| **Metrics Scraper** | signal rejections, signal pipeline summary | Poll brain `/metrics` for Prometheus counters every 5s |

### Two Output Sinks

| Sink | Format |
|------|--------|
| **CLI (stdout)** | Colored timestamped lines — one-liner for minimal, multi-line block for rich |
| **Telegram** | Markdown messages to configured chat. Rate-limited: max 20 msgs/min. Composite dashboard digest every 15 min |

## AI/ML Decision Chain

The signal pipeline has a **multiplicative penalty cascade** that determines final order sizing. Every signal passes through this chain:

```
base_quantity × ml_penalty × regime_penalty × correlation_penalty → final_quantity
```

Where:
- `ml_penalty` = `min(drift_penalty, anomaly_penalty)` — a single value from the ML safety layer
- `regime_penalty` = `static_affinity × adaptive_factor` — regime-strategy fit score
- `correlation_penalty` — portfolio concentration penalty from CorrelationRiskMonitor

**Important**: `anomaly_penalty` and `drift_penalty` fields in inference records are logged separately for clarity, but at computation time they are merged into a single `ml_penalty = min(drift, anomaly)`. Source: `signal_service.py:137-138`.

**Kill thresholds**: Any single combined penalty below 0.5 causes signal rejection (quantity reduced to 0). Between 0.5-1.0, quantity is scaled proportionally: `max(1, int(qty * combined_penalty))`.

**Adaptive regime factor** (source: `signal_service.py:140-156`): The `regime_penalty` adjusts automatically based on a rolling 50-trade win-rate per regime:
- Win-rate < 30% → tightened (`adaptive_factor = max(0.1, win_rate)`)
- Win-rate > 70% → loosened (`adaptive_factor = min(1.3, 0.7 + win_rate)`)
- Otherwise → neutral (`adaptive_factor = 1.0`)

Hawkeye must make this invisible chain **fully visible** — showing every penalty, every affinity lookup, and every rejection reason.

---

## Event Catalog (27 Events)

### Event 1: Signal Generated (RICH)
- **Source:** Redis pub/sub channel `orders:new` on Redis DB 5
- **Message format (orjson bytes):**
```json
{
  "strategy_id": "ema-crossover-1",
  "symbol": "NSE:RELIANCE",
  "side": "BUY",
  "quantity": 10,
  "price": "2847.50",
  "order_type": "LIMIT",
  "stop_loss": "2830.00",
  "target": "2880.00",
  "tag": "signal",
  "algo_id": "ALGO-001",
  "broker_id": "fyers",
  "idempotency_key": "ema-crossover-1-NSE:RELIANCE-1709712000",
  "trailing_stop_pct": null,
  "product_type": "MIS"
}
```
- **Display (CLI):**
```
[09:32:15] SIGNAL BUY NSE:RELIANCE qty=10 @ 2847.50 | strategy=ema-crossover-1 | SL=2830.00 TGT=2880.00
```
- **Display (Telegram):**
```
NEW SIGNAL

Strategy: ema-crossover-1
Action: BUY NSE:RELIANCE
Qty: 10 @ Rs.2,847.50
Stop Loss: Rs.2,830.00
Target: Rs.2,880.00
Type: LIMIT / MIS
```

### Event 2: Order Accepted/Rejected (RICH)
- **Source:** Redis pub/sub channel `orders:ack` on Redis DB 5
- **Message format:**
```json
{
  "order_id": "ORD-12345",
  "strategy_id": "ema-crossover-1",
  "status": "accepted",
  "reason": ""
}
```
- Status is `"accepted"` or `"rejected"`. If rejected, `reason` explains why (e.g., "kill_switch_active", "margin_insufficient", "duplicate_order").
- **Display (CLI):**
```
[09:32:15] ACK ACCEPTED ORD-12345 | strategy=ema-crossover-1
[09:32:15] ACK REJECTED ORD-12345 | strategy=ema-crossover-1 | reason=margin_insufficient
```

### Event 3: Fill Received (RICH)
- **Source:** Redis pub/sub channel `orders:fill` on Redis DB 5
- **Message format (enriched payload from outbox):**
```json
{
  "event": "order_fill",
  "order_id": "ORD-12345",
  "strategy_id": "ema-crossover-1",
  "symbol": "NSE:RELIANCE",
  "side": "BUY",
  "fill_qty": 10,
  "fill_price": "2848.00",
  "fees": "0",
  "broker_fill_id": "FY-123456",
  "timestamp": 1709712135000
}
```
- **Note:** `strategy_id`, `symbol`, `side` are included in enriched outbox payloads. `fill_price` and `fees` are strings (Decimal serialized via `str()`). `broker_fill_id` identifies the broker-side fill.
- For slippage calculation, compare `fill_price` to the `price` from the corresponding Event 1 signal: `slippage_bps = abs(fill_price - signal_price) / signal_price * 10000`.
- **Display (CLI):**
```
[09:32:15] FILL BUY NSE:RELIANCE qty=10 @ 2848.00 | order=ORD-12345 | strategy=ema-crossover-1 | slippage=1.8bps | broker_fill=FY-123456
```
- **Display (Telegram):**
```
ORDER FILLED

Order: ORD-12345
Strategy: ema-crossover-1
Filled: BUY 10 x NSE:RELIANCE @ Rs.2,848.00
Slippage: 1.8 bps
Fees: Rs.0.00
Broker Fill: FY-123456
```

### Event 4: Kill Switch Trigger/Reset (RICH)
- **Source:** Redis pub/sub channel `killswitch:state` on Redis DB 5
- **Message format (orjson bytes):**
```json
{
  "triggered": true,
  "source": "oms",
  "reason": "daily_loss_exceeded",
  "timestamp": 1709712135.0
}
```
- `triggered: true` = kill switch activated (all trading halted). `triggered: false` = kill switch reset (trading resumed).
- `source` is `"oms"` (from forge) or `"engine"` (from brain). These are lowercase enum values from `KillSwitchSource` in `chetak_models/kill_switch.py`.
- **Display (CLI):**
```
[09:32:15] KILL SWITCH TRIGGERED | source=oms | reason=daily_loss_exceeded
[09:32:15] KILL SWITCH RESET | source=engine
```

### Event 5: Strategy Halt/Resume (RICH)
- **Source:** Redis pub/sub channel `killswitch:strategy` on Redis DB 2
- **Message format:**
```json
{
  "strategy_id": "ema-crossover-1",
  "action": "halt",
  "source": "sentinel",
  "reason": "OTR breach: 52.3 > 50"
}
```
- `action` is `"halt"` or `"resume"`.
- **Display (CLI):**
```
[09:32:15] STRATEGY HALTED ema-crossover-1 | source=sentinel | reason=OTR breach: 52.3 > 50
[09:32:15] STRATEGY RESUMED ema-crossover-1 | source=admin
```

### Event 6: Regime Change (RICH)
- **Source:** Redis DB 2, keys `regime:state:{symbol}` (poll every 5s, detect changes)
- **Key value format:**
```json
{
  "regime": "trending_up",
  "confidence": 0.85,
  "hurst": 0.62,
  "timestamp": 1709712135.0
}
```
- Regime values: `trending_up`, `trending_down`, `ranging`, `high_vol_range`, `crisis`
- Only emit event when `regime` value changes for a symbol.
- Hurst interpretation: < 0.45 = mean-reverting, 0.45-0.55 = random walk, > 0.55 = trending
- **Display (CLI):**
```
[09:32:15] REGIME CHANGE NSE:RELIANCE trending_up → crisis | confidence=0.85 hurst=0.62 (mean-reverting)
```
- **Display (Telegram):**
```
REGIME CHANGE

Symbol: NSE:RELIANCE
Previous: trending_up
Current: crisis (confidence: 0.85)
Hurst: 0.62 (mean-reverting)
```

### Event 7: Strategy Config Update (MINIMAL)
- **Source:** Redis pub/sub channel `config:strategy_updated` on Redis DB 2
- **Display (CLI):**
```
[09:32:15] CONFIG UPDATED strategy params changed
```

### Event 8: Broker Token Refresh (MINIMAL)
- **Source:** Redis pub/sub channel `identity:token_refreshed` on Redis DB 2
- **Display (CLI):**
```
[09:32:15] TOKEN REFRESHED broker token updated
```

### Event 9: EOD Squareoff / Post-Market (RICH)
- **Source:** Redis pub/sub channel `orders:cancel` on Redis DB 5 (EOD cancel-all)
- Also: Redis pub/sub channel `orders:cancel_ack` on Redis DB 5 (cancel results)
- **cancel_ack format:**
```json
{
  "cancelled": 5,
  "failed": 0
}
```
- **Display (CLI):**
```
[15:15:01] EOD CANCEL ALL sent
[15:15:02] EOD CANCEL RESULT cancelled=5 failed=0
```

### Event 10: ML Pipeline Status Change (RICH)
- **Source:** Redis DB 2, key `ml:pipeline:status` (poll every 5s, detect changes)
- **Key value format (orjson bytes):**
```json
{
  "anomaly_detector": {
    "active": true,
    "warmup_current": 250,
    "warmup_required": 200,
    "threshold": 4.5
  },
  "drift_monitor": {
    "active": true,
    "reference_set": true,
    "reference_samples": 2000
  },
  "model_server": {
    "champion": {
      "name": "xgboost",
      "version": "v1.0",
      "accuracy": 0.62,
      "predictions": 1500
    },
    "challenger": {
      "name": "lightgbm",
      "version": "v0.1",
      "accuracy": 0.58,
      "predictions": 200
    }
  },
  "adaptive_sizer": {
    "active": true,
    "current_penalty": 0.85
  },
  "timestamp_ms": 1709712135000
}
```
- TTL: 120s. If key is missing, ML pipeline is offline.
- Emit on: champion model change, anomaly detector activation/deactivation, drift monitor activation, penalty crossing thresholds (0.5, 0.75).
- **Display (CLI):**
```
[09:32:15] ML PIPELINE champion=xgboost(v1.0) acc=62% | challenger=lightgbm(v0.1) acc=58% | anomaly=active(250/200) | drift=active(2000 ref) | penalty=0.85
```
- **Display (Telegram):**
```
ML PIPELINE STATUS

Champion: xgboost v1.0 (62% accuracy, 1500 predictions)
Challenger: lightgbm v0.1 (58% accuracy, 200 predictions)
Anomaly Detector: Active (250/200 warmup)
Drift Monitor: Active (2000 reference samples)
Adaptive Sizer Penalty: 0.85
```

### Event 11: ML Drift Alert (RICH)
- **Source:** Redis DB 2, key `ml:drift:__global__` (poll every 5s, detect changes)
- **Key value format:**
```json
{
  "features": [
    {"feature": "rsi_14", "psi": 0.08, "severity": "ok"},
    {"feature": "macd_hist", "psi": 0.15, "severity": "warn"},
    {"feature": "atr_pct", "psi": 0.32, "severity": "high"}
  ],
  "overall_penalty": 0.7
}
```
- PSI severity: `ok` (<0.10), `warn` (0.10-0.25), `high` (>0.25)
- Emit on: any feature severity changes, or overall_penalty crosses 0.5/0.75 thresholds
- **Display (CLI):**
```
[09:32:15] ML DRIFT penalty=0.70 | high: atr_pct(PSI=0.32) | warn: macd_hist(PSI=0.15)
```
- **Display (Telegram):**
```
ML DRIFT ALERT

Overall Penalty: 0.70
High Drift: atr_pct (PSI=0.32)
Warning: macd_hist (PSI=0.15)
OK: rsi_14 (PSI=0.08)
```

### Event 12: ML Inference Record — FLAGSHIP EVENT (RICH)
- **Source:** Redis DB 2, key `ml:inferences:{strategy_id}` — capped list (LPUSH), max 100 entries
- **Poll method:** For each known strategy_id, LINDEX key 0 to get latest entry. Compare timestamp to last seen — if new, emit event.
- **Entry format:**
```json
{
  "timestamp": "2026-03-06T09:32:15",
  "symbol": "NSE:RELIANCE",
  "model_score": 0.72,
  "anomaly_penalty": 0.95,
  "drift_penalty": 0.85,
  "regime_penalty": 0.75,
  "correlation_penalty": 0.90,
  "final_confidence": 0.65,
  "quantity": 10,
  "signal": "BUY"
}
```
- This is the **full AI decision breakdown** for every signal. Shows how ML, regime, correlation, and anomaly detection combined to produce the final sizing. This is the single most important event for understanding why the system trades what it trades.
- **Note:** `anomaly_penalty` and `drift_penalty` are logged separately for clarity, but at computation time they are merged: `ml_penalty = min(drift_penalty, anomaly_penalty)`. The `regime_penalty` shown here is the final value after `static_affinity × adaptive_factor`. Source: `signal_service.py:137-156`.
- **Display (CLI)** — color-coded: GREEN if `final_confidence > 0.75`, YELLOW if `0.5-0.75`, RED if `< 0.5`:
```
[09:32:15] ML DECISION BUY NSE:RELIANCE
  model=0.72 ████████░░ | anomaly=0.95 █████████░ | drift=0.85 ████████░░
  regime=0.75 ███████░░░ | corr=0.90 █████████░ → confidence=0.41 ████░░░░░░ qty=4
```
- Penalty bar: 10 chars, filled proportionally (`█` for filled, `░` for empty). `round(value * 10)` filled chars.
- **Display (Telegram):**
```
ML DECISION BREAKDOWN

Signal: BUY NSE:RELIANCE
Model Score: 0.72
Anomaly Penalty: 0.95
Drift Penalty: 0.85
Regime Penalty: 0.75 (high_vol_range)
Correlation Penalty: 0.90
Final Confidence: 0.65
Quantity: 10
```

### Event 13: ML Model Swap (RICH)
- **Derived from Event 10**: When the champion model name or version changes between polls, emit a dedicated model swap event.
- **Display (CLI):**
```
[09:32:15] MODEL SWAP champion changed: lightgbm(v0.9) → xgboost(v1.0) | acc 58% → 62%
```
- **Display (Telegram):**
```
MODEL SWAP

Previous: lightgbm v0.9 (58% accuracy)
New Champion: xgboost v1.0 (62% accuracy)
```

### Event 14: ML Penalty Threshold Crossing (RICH)
- **Derived from Events 10 and 11**: When the adaptive sizer penalty or drift penalty crosses critical thresholds.
- Thresholds: 0.5 (signals start getting rejected), 0.75 (quantity reduced by 25%+), 1.0 (full pass)
- **Display (CLI):**
```
[09:32:15] ML PENALTY CROSSED 0.50 (was 0.65) → signals may be REJECTED
[09:32:15] ML PENALTY RECOVERED 0.80 (was 0.45) → signal sizing restored
```

### Event 15: Periodic Health Summary (MINIMAL, every 5 minutes)
- **Source:** HTTP GET to 3 API endpoints
  - Scout status: `http://scout:8001/status`
  - Brain status: `http://brain:8002/status` (returns active strategies, kill switch state, portfolio snapshot)
  - Forge dashboard: `http://forge:8000/api/v1/dashboard/summary` (requires JWT auth)
- **Auth for forge:** POST `http://forge:8000/api/v1/auth/login` with `{"username": "<MONITOR_API_USER>", "password": "<MONITOR_API_PASSWORD>"}`, extract `access_token` from response, use as `Authorization: Bearer <token>`.
- **Display (CLI):**
```
[09:35:00] HEALTH scout: 103K ticks | brain: 11 strategies active, kill_switch=inactive | forge: 7 orders today
```
- **Display (Telegram):**
```
HEALTH CHECK (09:35 IST)

Scout: 103,323 ticks received
Brain: 11 strategies active, kill switch inactive
Forge: 7 orders today, net P&L: +Rs.1,250
```

### Event 16: Instruments Updated (MINIMAL)
- **Source:** Redis pub/sub channel `instruments:updated` on Redis DB 2
- **Purpose:** Hot-swap instrument cache after daily sync. Published by `InstrumentSyncer` (chetak-infra-common), consumed by `SymbolMapper` (forge) and `InstrumentMetadataCache` (scout).
- **Display (CLI):**
```
[09:15:30] INSTRUMENTS UPDATED instrument cache refreshed
```
- **Display (Telegram):** Batched with other MINIMAL events

### Event 17: Portfolio Snapshot (RICH, every 60s)
- **Source:** `GET /api/v1/trading/live-pnl` + `GET /api/v1/trading/positions` (forge, JWT auth)
- **Display (CLI):**
```
[09:35:00] PORTFOLIO net=+Rs.1,250 realized=+800 unrealized=+450 | 3 positions
  RELIANCE  BUY 10 @ 2848  ltp=2855  pnl=+70 (+0.25%)
  TCS       BUY  5 @ 3420  ltp=3445  pnl=+125 (+0.73%)
  INFY      SELL 8 @ 1580  ltp=1575  pnl=+40 (+0.25%)
```
- **Display (Telegram):** Included in 15-min digest (Event 27)

### Event 18: Strategy Leaderboard (RICH, every 5 min)
- **Source:** `GET /api/v1/analytics/by-strategy` (forge, JWT auth)
- **Display (CLI):**
```
[09:35:00] STRATEGY BOARD (top 5 by PnL)
  1. ema-crossover-1     +Rs.850  win=67%  sharpe=1.8  trades=12
  2. rsi-mean-revert-1   +Rs.420  win=55%  sharpe=1.2  trades=8
  3. volume-breakout-1   +Rs.180  win=50%  sharpe=0.9  trades=6
```
- **Display (Telegram):** Included in 15-min digest (Event 27)

### Event 19: Risk Summary (RICH, every 5 min)
- **Source:** `GET /api/v1/risk/var` + `GET /api/v1/risk/concentration` + `GET /api/v1/reporting/margin` (forge, JWT auth)
- **Display (CLI):**
```
[09:35:00] RISK VaR95=-12,500 VaR99=-18,200 | HHI=0.15 (diversified) | margin=35%
```
- **Display (Telegram):** Included in 15-min digest (Event 27)

### Event 20: Simulation Status (MINIMAL, every 5 min)
- **Source:** `GET /api/v1/paper-trading/sessions` + `GET /api/v1/backtest/list` (forge, JWT auth)
- **Display (CLI):**
```
[09:35:00] SIM 2 paper sessions active | 1 backtest done (ema-crossover sharpe=1.4)
```
- **Display (Telegram):** Included in 15-min digest (Event 27)

### Event 21: Broker Health (RICH, every 5 min)
- **Source:** `GET /api/v1/brokers/` (forge, JWT auth)
- **Display (CLI):**
```
[09:35:00] BROKERS fyers: connected score=85 lat=45ms | zerodha: disconnected
```
- **Display (Telegram):** Included in 15-min digest (Event 27)

### Event 22: Data Pipeline Status (MINIMAL, every 5 min)
- **Source:** `GET /api/v1/market-data/status` (forge, JWT auth)
- **Display (CLI):**
```
[09:35:00] DATA ticks=103K | ohlcv_1m: 2 gaps | last_candle=09:34:00
```
- **Display (Telegram):** Included in 15-min digest (Event 27)

### Event 23: Signal Rejected (RICH, RED)
- **Source:** Poll brain's `/metrics` endpoint every 5s via Metrics Scraper. Track the `SIGNALS_REJECTED` Prometheus counter — emit event on each increment.
- **Note:** Signal rejections are currently only observable via Prometheus metrics, not Redis pub/sub. The Metrics Scraper watches counter changes and correlates with recent Event 12 inference records to determine the rejection reason.
- **Rejection reasons** (from signal_service.py):
  - `ml_safety` — combined penalty < 0.5
  - `duplicate_order` — DuplicateOrderCheck in risk-common
  - `kill_switch` — global or per-strategy halt active
  - `zero_quantity` — adaptive sizer reduced quantity to 0
- **Display (CLI):**
```
[09:32:15] SIGNAL REJECTED ema-crossover-1 NSE:RELIANCE | reason=ml_safety | penalty=0.42
[09:32:15] SIGNAL REJECTED volume-breakout-1 NSE:TCS | reason=duplicate_order
```
- **Display (Telegram):** Immediate alert (rejection = something notable happened)

### Event 24: Regime Affinity Decision (RICH, YELLOW)
- **Source:** Derived from Event 12 inference records — when `regime_penalty < 0.75`, emit a dedicated event showing the affinity calculation breakdown.
- **Display (CLI):**
```
[09:32:15] REGIME PENALTY ema-crossover-1 NSE:RELIANCE
  regime=trending_down | static_affinity=0.50 × adaptive_factor=0.30 = 0.15
  (win_rate in this regime: 28% over 50 trades → tightened)
```
- **Note:** Adaptive factor computed from rolling 50-trade regime win-rate. Source: `signal_service.py:140-156`. When win-rate < 30%, `adaptive_factor = max(0.1, win_rate)`. When > 70%, `adaptive_factor = min(1.3, 0.7 + win_rate)`.
- **Display (Telegram):** Combined with Event 12 ML Decision

### Event 25: Sector Phase Change (MINIMAL, YELLOW)
- **Source:** Redis DB 2, key `regime:sector:{sector}` (poll every 5s, detect changes)
- **Value format:** `{"phase": "accumulation", "rs": 0.5, "momentum": 0.3, "timestamp": 1709712135.0}`
- Phase values: `accumulation`, `markup`, `distribution`, `markdown`
- Only emit event when phase changes for a symbol.
- **Display (CLI):**
```
[09:32:15] SECTOR PHASE NSE:RELIANCE accumulation → markup
```
- **Display (Telegram):** Batched with regime changes

### Event 26: Signal Pipeline Summary (MINIMAL, every 60s)
- **Source:** Brain `/metrics` endpoint — extract Prometheus counters via Metrics Scraper
- **Counters to track:** `engine_signals_generated_total`, `engine_signals_rejected_total`. Both have `strategy_id` and `reason`/`signal_type` labels. Accepted = generated - rejected.
- **Display (CLI):**
```
[09:35:00] SIGNAL PIPELINE generated=12 published=9 rejected=3 (ml_safety=2, duplicate=1) | fill_rate=78%
```
- Shows the gap between signals generated and orders published — makes invisible rejections visible.
- **Display (Telegram):** Included in 15-min digest (Event 27)

### Event 27: Telegram Dashboard Digest (Telegram only, every 15 min)
- **Source:** Composite of Events 17-22, 26 data + recent Events 3, 6, 12, 23
- **Purpose:** Full system dashboard as a single Telegram message, replacing the need for UI access.
- **Display (Telegram):**
```
CHETAK DASHBOARD (09:45 IST)

PORTFOLIO
Net P&L: +Rs.1,250 (Realized: +800, Unrealized: +450)
Positions: 3 open
- RELIANCE BUY 10 @ 2848 → 2855 (+Rs.70)
- TCS BUY 5 @ 3420 → 3445 (+Rs.125)
- INFY SELL 8 @ 1580 → 1575 (+Rs.40)

STRATEGIES (Top 3)
1. ema-crossover-1: +Rs.850 (67% win, 1.8 Sharpe)
2. rsi-mean-revert-1: +Rs.420 (55% win)
3. volume-breakout-1: +Rs.180 (50% win)

AI/ML STATUS
Champion: xgboost v1.0 (62% accuracy)
Drift: penalty=0.85 (warn: macd_hist PSI=0.15)
Signals: 12 generated, 9 published, 3 rejected
Last Decision: BUY RELIANCE conf=0.65 (regime=0.75, corr=0.90)

RISK
VaR 95%: -Rs.12,500 | Margin: 35% used
Concentration: HHI=0.15 (diversified)

SYSTEM
Scout: 103K ticks | Brain: 11 strategies
Forge: 7 orders | Kill Switch: inactive
Brokers: fyers=connected, zerodha=disconnected

RECENT (last 15 min)
- 09:32 FILL BUY RELIANCE 10 @ 2848 (slippage=2.1bps)
- 09:38 SIGNAL SELL TCS 5 @ 3450
- 09:40 SIGNAL REJECTED gap-and-go ml_safety penalty=0.38
- 09:42 REGIME INFY trending → ranging (hurst=0.48)
```
- **Note:** Truncate to 4000 chars if needed (Telegram limit is 4096). Prioritize portfolio → strategies → AI/ML → risk → system → recent.

---

## File Structure

```
services/monitor/
├── Dockerfile
├── requirements.txt
├── src/
│   ├── __init__.py
│   ├── main.py              # Entry point: config, asyncio.run()
│   ├── config.py             # Pydantic settings (env vars)
│   ├── event_router.py       # Event classification + formatting + digest accumulator
│   ├── sinks/
│   │   ├── __init__.py
│   │   ├── cli_sink.py       # Colored stdout output
│   │   └── telegram_sink.py  # Telegram message sender (rate-limited + digest)
│   └── sources/
│       ├── __init__.py
│       ├── redis_subscriber.py   # Redis pub/sub listener (10 channels)
│       ├── redis_watcher.py      # Redis key polling (regime, ML, positions, perf, sector)
│       ├── api_reporter.py       # HTTP API polling (portfolio, strategies, risk, etc.)
│       └── metrics_scraper.py    # Prometheus counter polling from brain /metrics
```

## Configuration (Environment Variables)

```env
# Required
REDIS_URL=redis://pulse:6379          # Redis connection URL
TELEGRAM_BOT_TOKEN=<token>            # Telegram bot token
TELEGRAM_CHAT_ID=<chat_id>            # Target chat ID for messages

# Optional
MONITOR_API_USER=admin                # Forge API username (default: admin)
MONITOR_API_PASSWORD=admin123         # Forge API password (default: admin123)
MONITOR_POLL_INTERVAL=300             # Health poll interval in seconds (default: 300)
MONITOR_REGIME_POLL_INTERVAL=5        # Regime/ML key poll interval (default: 5)
MONITOR_TELEGRAM_RATE_LIMIT=20        # Max Telegram messages per minute (default: 20)
MONITOR_TELEGRAM_ENABLED=true         # Enable/disable Telegram sink (default: true)
MONITOR_PORTFOLIO_INTERVAL=60         # Portfolio snapshot poll interval in seconds (default: 60)
MONITOR_DASHBOARD_INTERVAL=300        # Strategy/risk/broker dashboard poll interval (default: 300)
MONITOR_TELEGRAM_DIGEST_INTERVAL=900  # Telegram composite digest interval (default: 900 = 15 min)
MONITOR_TOP_STRATEGIES=5              # Number of strategies to show in leaderboard (default: 5)
MONITOR_SHOW_POSITIONS=true           # Show individual position lines (default: true)
MONITOR_METRICS_POLL_INTERVAL=5       # Brain /metrics Prometheus scraping interval (default: 5)

# Service URLs (Docker defaults)
SCOUT_URL=http://scout:8001
BRAIN_URL=http://brain:8002
FORGE_URL=http://forge:8000
```

## Dockerfile

```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/

CMD ["python", "-m", "src.main"]
```

## requirements.txt

```
redis>=5.0,<6.0
httpx>=0.25,<1.0
orjson>=3.9,<4.0
python-telegram-bot>=20.7,<21.0
pydantic>=2.0,<3.0
pydantic-settings>=2.0,<3.0
```

## Docker Compose Addition

Add this to `infrastructure/docker/docker-compose.yml` under `services:`:

```yaml
  monitor:
    image: chetak/monitor:dev
    container_name: chetak-monitor
    build:
      context: ../../services/monitor
      dockerfile: Dockerfile
    environment:
      REDIS_URL: redis://pulse:6379
      TELEGRAM_BOT_TOKEN: ${TELEGRAM_BOT_TOKEN:-}
      TELEGRAM_CHAT_ID: ${TELEGRAM_CHAT_ID:-}
      MONITOR_API_USER: ${ADMIN_USER:-admin}
      MONITOR_API_PASSWORD: ${ADMIN_PASSWORD:-admin123}
      SCOUT_URL: http://scout:8001
      BRAIN_URL: http://brain:8002
      FORGE_URL: http://forge:8000
      MONITOR_PORTFOLIO_INTERVAL: ${MONITOR_PORTFOLIO_INTERVAL:-60}
      MONITOR_DASHBOARD_INTERVAL: ${MONITOR_DASHBOARD_INTERVAL:-300}
      MONITOR_TELEGRAM_DIGEST_INTERVAL: ${MONITOR_TELEGRAM_DIGEST_INTERVAL:-900}
      MONITOR_TOP_STRATEGIES: ${MONITOR_TOP_STRATEGIES:-5}
      MONITOR_SHOW_POSITIONS: ${MONITOR_SHOW_POSITIONS:-true}
      MONITOR_METRICS_POLL_INTERVAL: ${MONITOR_METRICS_POLL_INTERVAL:-5}
      TZ: Asia/Kolkata
    depends_on:
      pulse:
        condition: service_healthy
      forge:
        condition: service_healthy
      brain:
        condition: service_healthy
    networks:
      - chetak-infra
      - chetak-app
    restart: unless-stopped
    deploy:
      resources:
        limits:
          cpus: "0.5"
          memory: 256M
    profiles:
      - monitor
    healthcheck:
      test: ["CMD", "python", "-c", "import redis; r=redis.from_url('redis://pulse:6379/0'); r.ping()"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 10s
```

**Networks explained:**
- `chetak-infra` — access to Redis (`pulse`) for pub/sub and key polling
- `chetak-app` — access to `forge`, `brain`, `scout` for HTTP API calls

Start with: `docker compose --profile monitor up -d monitor`

## Implementation Details

### main.py
- Load config via pydantic-settings
- Create all sources and sinks
- Start all sources as asyncio tasks
- Sources push events to an `asyncio.Queue`
- Event router reads from queue, classifies tier, formats, dispatches to all sinks
- Digest accumulator collects API Reporter data for Telegram digest
- Graceful shutdown via signal handlers (SIGTERM/SIGINT)

### redis_subscriber.py
- Connect to Redis DB 5 for: `orders:new`, `orders:fill`, `orders:ack`, `orders:cancel`, `orders:cancel_ack`, `killswitch:state`
- Connect to Redis DB 2 for: `killswitch:strategy`, `config:strategy_updated`, `identity:token_refreshed`, `instruments:updated`
- Use `redis.asyncio` with two separate pub/sub connections (one per DB)
- Parse messages with `orjson.loads()`
- Push structured event dicts to the shared queue
- **Redis Streams awareness**: If `ENGINE_ORDER_TRANSPORT=stream` is configured, orders flow via Redis Streams instead of pub/sub. In this case, the `orders:new` and `orders:ack` pub/sub channels will be silent — orders are written to streams `orders:stream:new` and `orders:stream:ack` instead. The subscriber should support both transports: check `ENGINE_ORDER_TRANSPORT` env var and use `XREAD` with `BLOCK` for stream mode, falling back to pub/sub for default mode.

### redis_watcher.py
- Poll Redis DB 2 every 5 seconds
- **Regime keys:** SCAN for `regime:state:*`. Parse values with `orjson.loads()`. Track last-seen regime per symbol — only emit event on change.
- **ML pipeline key:** GET `ml:pipeline:status`. Track last-seen champion model name+version — emit Event 10 on any change, emit Event 13 on model swap, emit Event 14 when `adaptive_sizer.current_penalty` crosses 0.5 or 0.75 thresholds.
- **ML drift key:** GET `ml:drift:__global__`. Track last-seen feature severities — emit Event 11 when any feature severity changes or `overall_penalty` crosses thresholds. Emit Event 14 when drift penalty crosses 0.5.
- **ML inference keys:** SCAN for `ml:inferences:*`. For each key, LINDEX 0 to get latest entry. Compare timestamp to last seen — emit Event 12 for new inferences. When `regime_penalty < 0.75`, also emit Event 24 (Regime Affinity Decision). This captures every AI/ML decision with full penalty breakdown.
- **Strategy ID discovery for inference keys:** On startup, GET all `ml:inferences:*` keys via SCAN. Also update the list whenever a new signal (Event 1) arrives with a previously unseen strategy_id.
- **Sector phase keys:** SCAN for `regime:sector:*` on Redis DB 2. Track last-seen phase per symbol — emit Event 25 on change.
- **Position snapshots (DB 5):** GET `engine:positions:snapshot` (300s TTL). Track for portfolio data — supplement API Reporter data.
- **Performance keys (DB 2):** GET `perf:{strategy_id}:YYYY-MM-DD` (90d TTL). Track daily performance snapshots per strategy for leaderboard enrichment.

### api_reporter.py
- Poll forge APIs with JWT auth at variable intervals:
  - **Every 60s**: `GET /api/v1/trading/live-pnl`, `GET /api/v1/trading/positions` → Event 17
  - **Every 5 min**: `GET /api/v1/analytics/by-strategy` → Event 18
  - **Every 5 min**: `GET /api/v1/risk/var` + `GET /api/v1/risk/concentration` + `GET /api/v1/reporting/margin` → Event 19
  - **Every 5 min**: `GET /api/v1/paper-trading/sessions` + `GET /api/v1/backtest/list` → Event 20
  - **Every 5 min**: `GET /api/v1/brokers/` → Event 21
  - **Every 5 min**: `GET /api/v1/market-data/status` → Event 22
  - **Every 5 min**: Scout status + Brain status + Forge dashboard → Event 15
- Use `httpx.AsyncClient` with 10s timeout
- Authenticate to forge via JWT (login once, cache token, retry on 401)
- Handle connection errors gracefully (log warning, skip this poll cycle)
- Feed latest data to digest accumulator for Event 27

### metrics_scraper.py
- Poll `http://brain:8002/metrics` every `MONITOR_METRICS_POLL_INTERVAL` seconds (default: 5)
- Parse Prometheus text format for counters:
  - `SIGNALS_REJECTED` — track counter changes, emit Event 23 on increment
  - `engine_signals_generated_total` — for Event 26
  - `engine_signals_published_total` — for Event 26
- Every 60s, compute pipeline summary and emit Event 26
- Handle connection errors gracefully (brain may be restarting)

### event_router.py
- Read events from queue
- Classify as RICH or MINIMAL based on event type
- Format for each sink (CLI gets colored text with penalty bars, Telegram gets Markdown)
- Dispatch to all enabled sinks
- Accumulate data for digest: store latest portfolio, strategy, risk, ML data
- Every `MONITOR_TELEGRAM_DIGEST_INTERVAL` seconds, compose and emit Event 27

### cli_sink.py
- Write to stdout with IST timestamps
- Use ANSI colors:
  - **Green**: fills, accepted acks, health OK, ML penalty recovery, portfolio positive
  - **Red**: kill switch, rejected acks, errors, ML penalty below 0.5, signal rejected, portfolio negative
  - **Yellow**: regime changes, drift alerts, strategy halts, regime affinity decisions, sector phase changes
  - **Cyan**: signals (new orders)
  - **Magenta**: ML pipeline status, inference records, model swaps
  - **White (bold)**: portfolio snapshot, strategy leaderboard
  - **Gray/dim**: minimal events (config, token, health, instruments, simulation, data pipeline)
- Rich events get multi-line blocks, minimal events get one-liners
- ML Decision (Event 12) gets penalty bar visualization with `█` / `░` chars

### telegram_sink.py
- Use `python-telegram-bot` to send messages
- Rate limit: token bucket, max 20 messages per minute
- If rate limited, batch/merge events into a single message
- Telegram disabled if `TELEGRAM_BOT_TOKEN` is empty
- Use Markdown formatting for rich events
- Truncate to 4000 chars (Telegram limit is 4096)
- Digest timer: compose Event 27 every `MONITOR_TELEGRAM_DIGEST_INTERVAL` seconds

## Event Tier Classification

| Event | Tier | CLI Format | Telegram |
|-------|------|------------|----------|
| 1: Signal generated | RICH | Multi-line with SL/TGT | Full block |
| 2: Order accepted | RICH | One-line with status | Combined with signal |
| 3: Order rejected | RICH | One-line RED with reason | Immediate alert |
| 3: Fill received | RICH | Multi-line with price + slippage | Full block |
| 4: Kill switch | RICH | RED banner | Immediate alert |
| 5: Strategy halt/resume | RICH | YELLOW with reason | Immediate alert |
| 6: Regime change | RICH | YELLOW with before→after + hurst | Summarized |
| 7: Config update | MINIMAL | One-liner dim | Batched |
| 8: Token refresh | MINIMAL | One-liner dim | Batched |
| 9: EOD squareoff | RICH | Multi-line | Summary block |
| 10: ML pipeline status | RICH | MAGENTA with model info | Full block |
| 11: ML drift alert | RICH | YELLOW with PSI details | Summarized |
| 12: ML inference record | RICH | MAGENTA multi-line with penalty bars | Full block |
| 13: ML model swap | RICH | MAGENTA banner | Immediate alert |
| 14: ML penalty crossing | RICH | RED/GREEN depending on direction | Immediate alert |
| 15: Health summary | MINIMAL | One-liner with key metrics | Every 5 min block |
| 16: Instruments updated | MINIMAL | One-liner dim | Batched |
| 17: Portfolio snapshot | RICH | Multi-line table (60s) | In digest |
| 18: Strategy leaderboard | RICH | Ranked list (5min) | In digest |
| 19: Risk summary | RICH | One-liner (5min) | In digest |
| 20: Simulation status | MINIMAL | One-liner (5min) | In digest |
| 21: Broker health | RICH | Per-broker line (5min) | In digest |
| 22: Data pipeline | MINIMAL | One-liner (5min) | In digest |
| 23: Signal rejected | RICH | RED one-liner with reason | Immediate alert |
| 24: Regime affinity decision | RICH | YELLOW multi-line | Combined with Event 12 |
| 25: Sector phase change | MINIMAL | YELLOW one-liner | Batched |
| 26: Signal pipeline summary | MINIMAL | One-liner (60s) | In digest |
| 27: Telegram digest | N/A | — | Full dashboard (15min) |

## Redis Connection Details

The platform uses a single Redis instance (`pulse`) on port 6379 with multiple logical databases:

| DB | Purpose | Channels/Keys Used by Monitor |
|----|---------|-------------------------------|
| 2 | Sessions/Engine | `killswitch:strategy`, `config:strategy_updated`, `identity:token_refreshed`, `instruments:updated` channels; `regime:state:*`, `ml:pipeline:status`, `ml:drift:__global__`, `ml:inferences:*`, `regime:sector:*`, `perf:*:YYYY-MM-DD` keys |
| 5 | OMS | `orders:new`, `orders:fill`, `orders:ack`, `orders:cancel`, `orders:cancel_ack`, `killswitch:state` channels; `engine:positions:snapshot` key |

**Important:** Redis pub/sub is cross-DB (subscribing on any DB receives messages published on any DB for the same channel name). But key operations (GET/SET/SCAN) are DB-scoped. So:
- For pub/sub channels: connect to any DB, subscribe by channel name
- For key polling (regime, ML, sector, perf): MUST connect to DB 2 specifically
- For key polling (positions): MUST connect to DB 5 specifically

However, to be safe and explicit, use two connections:
1. Connection to DB 5 for order-related pub/sub channels + position key polling
2. Connection to DB 2 for engine state pub/sub + key polling (regime, ML, sector, perf)

## Relationship with chetak-messenger

Hawkeye (`chetak-monitor`) and the Telegram bot (`chetak-messenger`) are **complementary, not overlapping**:

| Aspect | chetak-messenger | chetak-monitor (hawkeye) |
|--------|-----------------|--------------------------|
| Direction | Interactive (user → system) | Passive (system → user) |
| Commands | `/pnl`, `/positions`, `/kill`, `/status` | — |
| Alerts | — | All 27 event types |
| Dashboard | On-demand via commands | Automatic 15-min digest |
| Chat | Same Telegram chat | Same Telegram chat |
| Port | — | — |

They share the same `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. The messenger responds to user commands; hawkeye pushes unsolicited alerts and digests. Both can run simultaneously without conflict — hawkeye uses `send_message()` only (no command handlers).

## Error Handling

- **Redis disconnection:** Reconnect with exponential backoff (1s, 2s, 4s, 8s, max 30s). Log each retry.
- **Telegram API error:** Log warning, skip message. Don't crash the service.
- **API endpoint down:** Log warning, skip this poll cycle. Continue polling.
- **Malformed message:** Log warning with raw bytes, skip event. Don't crash.
- **Brain /metrics unavailable:** Log warning, skip metrics scrape. Signal pipeline summary will show "N/A" until brain responds.
- **All exceptions in source tasks:** Catch at top level, log, restart the task after 1s delay. Never let a source die permanently.

## Startup Sequence

1. Load config
2. Validate Redis connectivity (ping)
3. Validate Telegram token (optional — skip if empty)
4. Start Redis subscriber tasks (2 connections, 10 channels)
5. Start Redis key watcher task
6. Start API reporter task
7. Start Metrics scraper task
8. Start event router (reads from queue, dispatches to sinks)
9. Log: `"Hawkeye monitor started — watching 10 channels, 12 Redis keys, polling 15 APIs (27 event types)"`
10. Send Telegram: `"Hawkeye monitor online"`

## Shutdown Sequence

1. Cancel all source tasks
2. Drain remaining events from queue
3. Send Telegram: `"Hawkeye monitor offline"`
4. Close Redis connections
5. Exit

## Testing Notes

- No unit tests required for initial version (matches the Telegram bot pattern)
- Test manually by:
  1. Starting the Docker stack
  2. Starting the monitor: `docker compose --profile monitor up -d monitor`
  3. Watching logs: `docker logs -f chetak-monitor`
  4. Triggering events (deploy a strategy, wait for signals)

## Key Constraints

- **Python 3.12+** with `from __future__ import annotations` in every file
- **Type hints** on all function signatures
- **Async-first**: all I/O must be `async def`
- **Max 300 lines per file**
- **IST timestamps** everywhere (Asia/Kolkata timezone)
- **orjson** for JSON parsing (not stdlib json)
- **No shared packages** — this is a standalone service, don't import `chetak-*` packages
- All Redis messages are `orjson`-encoded bytes
- Prices in Redis messages are strings (Decimal serialized via `str()`)
- Timestamps are either Unix epoch seconds (float) or epoch milliseconds (int)
