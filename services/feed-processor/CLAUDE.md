# Feed Processor / Scout - Claude Code Context

> Auto-loaded when working in `services/feed-processor/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
python -m src.main                  # Start feed processor
pytest tests/ -v                    # 168 tests expected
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
| `src/broker_adapters/base.py` | ABC for broker feed adapters (reconnect, credential refresh) |
| `src/broker_adapters/fyers_adapter.py` | Fyers WebSocket adapter (FyersDataSocket SDK) |
| `src/broker_adapters/fyers_auth.py` | 6-step TOTP auto-login (pyotp) -- generates access token |
| `src/broker_adapters/upstox_auth.py` | 5-step TOTP auto-login (curl_cffi + pyotp) -- headless Upstox token |
| `src/broker_adapters/connection_manager.py` | Broker lifecycle: start, credentials, subscribe/unsubscribe, reconnect |
| `src/processor.py` | Tick normalization, validation, dispatch |
| `src/dispatcher.py` | Fan-out to gRPC subscribers + Kafka |
| `src/grpc/grpc_service.py` | TickService gRPC server (StreamTicks, Subscribe, Unsubscribe) |
| `src/processing/deviation_thresholds.py` | 22-row asset class matrix, pure functions: `classify_asset()`, `get_deviation_threshold()` |
| `src/processing/instrument_metadata_cache.py` | O(1) instrument metadata lookup from Redis DB 3 (backed by InstrumentSyncer) |

## Fyers TOTP Auto-Login

**Location**: `src/broker_adapters/fyers_auth.py:generate_fyers_token()`

6-step flow (all automated, no manual browser login needed):
1. `send_login_otp(fy_id)` -- POST vagator/v2/send_login_otp -> request_key
2. `pyotp.TOTP(secret).now()` -- generate TOTP code (waits if <3s remaining)
3. `verify_otp(request_key, otp)` -- POST vagator/v2/verify_otp -> request_key_2
4. `verify_pin(request_key_2, pin)` -- POST vagator/v2/verify_pin -> temp_access_token
5. `get_auth_code(temp_token)` -- POST api/v3/token -> auth_code from redirect
6. `validate_auth_code(hash, auth_code)` -- POST api/v3/validate-authcode -> access_token

**Trigger**: `connection_manager.py:_load_credentials()` auto-runs if `FYERS_ACCESS_TOKEN` is empty but `FYERS_FY_ID` + `FYERS_TOTP_KEY` + `FYERS_PIN` are set.

**Token refresh**: On WebSocket disconnect, `base.py:_do_reconnect()` calls `credential_refresher` callback which re-runs auto-login. Additionally, `IdentityService.start()` runs a proactive 5-min refresh loop that calls registered async refreshers 60 min before token expiry (wired in `processor.py` and `connection_manager.py`).

**Required env vars** (in `.env`):
- `FYERS_CLIENT_ID` -- App ID (e.g., XXXXXXXXXX-100)
- `FYERS_SECRET_KEY` -- App secret (for appIdHash)
- `FYERS_FY_ID` -- Your Fyers user ID
- `FYERS_TOTP_KEY` -- TOTP secret (Base32, from Fyers 2FA setup)
- `FYERS_PIN` -- 4-digit trading PIN
- `FYERS_ACCESS_TOKEN` -- leave EMPTY to trigger auto-login

## Upstox TOTP Auto-Login

**Location**: `src/broker_adapters/upstox_auth.py:generate_upstox_token()`

5-step flow (all automated, uses reverse-engineered internal Upstox endpoints):
0. GET OAuth dialog → extract `user_id` from redirect
1. POST `service.upstox.com/login/open/v6/auth/1fa/otp/generate` → `validateOTPToken`
2. POST `service.upstox.com/login/open/v4/auth/1fa/otp-totp/verify` → TOTP verified
3. POST `service.upstox.com/login/open/v3/auth/2fa` → PIN verified (base64-encoded)
4. POST `service.upstox.com/login/v2/oauth/authorize` → auth code from redirect
5. POST `api.upstox.com/v2/login/authorization/token` → access_token

**Cloudflare bypass**: Upstox uses Cloudflare TLS fingerprinting. Standard `requests`/`httpx` get 403. Uses `curl_cffi` with Chrome impersonation.

**Trigger**: `connection_manager.py:_load_credentials()` auto-runs if `UPSTOX_ACCESS_TOKEN` is empty but `UPSTOX_MOBILE_NUMBER` + `UPSTOX_TOTP_SECRET` + `UPSTOX_PIN` + `UPSTOX_API_KEY` are set.

**Token validity**: Until 3:30 AM IST next day. No refresh tokens — must re-run daily.

**Required env vars** (in `.env`):
- `UPSTOX_API_KEY` -- App client ID (from developer.upstox.com)
- `UPSTOX_API_SECRET` -- App client secret
- `UPSTOX_MOBILE_NUMBER` -- Registered mobile (10 digits)
- `UPSTOX_PASSWORD` -- Account password
- `UPSTOX_PIN` -- Trading PIN (4-6 digits)
- `UPSTOX_TOTP_SECRET` -- TOTP secret (Base32, from Upstox 2FA setup)
- `UPSTOX_ACCESS_TOKEN` -- leave EMPTY to trigger auto-login

## Zerodha Instrument Token Cache

**Location**: `src/broker_adapters/zerodha_adapter.py:_fetch_instruments()`

On `connect()`, fetches instrument tokens from Kite REST API for both **NSE** (~2000 equities) and **NFO** (~50,000+ F&O instruments). Populates `_instrument_cache` so `_resolve_tokens()` can convert canonical symbols to numeric tokens.

Canonical symbol format:
- NSE equities: `NSE:RELIANCE-EQ` → token `738561`
- NFO derivatives: `NFO:NIFTY24FEB18000CE` → token `12345678`

Without this, `subscribe()` would fail silently (no tokens to subscribe).

## REST API Methods (Added 2026-02-23)

All adapters extend `BrokerAdapterBase` with optional REST methods:

| Method | Fyers | Zerodha | Upstox | Shoonya |
|--------|-------|---------|--------|---------|
| `get_quote(symbols)` | `FyersModel.quotes()` | `kite.quote()` | `/market-quote/quotes` | NotImplementedError |
| `get_historical(symbol, interval, from_date, to_date)` | `FyersModel.history()` | `kite.historical_data()` | `/historical-candle/` | `get_time_price_series()` |

- **Fyers REST client**: `_fyers_model` (FyersModel) initialized in `connect()`. Import failure degrades gracefully (WS still works).
- **Upstox REST client**: `_rest_client` (httpx.Client) initialized in `connect()`. Also used for instrument sync.
- **Zerodha REST client**: `_kite` (KiteConnect) already existed for instrument fetch. Now also used for quotes/history.
- **Fyers litemode**: `FYERS_LITEMODE` env var → `FyersCredentials.litemode` → passed to `FyersDataSocket(litemode=...)`. LTP-only mode (~50% less bandwidth).

### Instrument Sync

| Broker | Method | Timing |
|--------|--------|--------|
| Zerodha | `_fetch_instruments()` → `kite.instruments(NSE/NFO)` | On `connect()` |
| Upstox | `_fetch_instruments()` → `GET /instruments?exchange=NSE_EQ` | On `connect()` |
| Fyers | Uses symbol strings directly (no token resolution) | N/A |
| Shoonya | Uses `exchange\|token` format directly | N/A |

### Shoonya Reconnection (Fixed 2026-02-23)

Previously `start_websocket()` blocked in the connect thread — when the WS died, the thread exited permanently. Now:
- `connect()` starts `_run_ws()` in a daemon thread
- `_run_ws()` runs a `while _auto_reconnect` retry loop with exponential backoff
- On disconnect, `_login()` re-authenticates with stored TOTP credentials
- After re-login, all previously subscribed symbols are re-subscribed
- Backoff resets to 0 on successful reconnection

## Broker Auth Summary

| Broker | Auth Type | Auto-Login | Token Validity | OAuth Backend Endpoints |
|--------|-----------|------------|----------------|------------------------|
| **Fyers** | TOTP (headless API) | `fyers_auth.py` | ~24h | Yes (fallback) |
| **Upstox** | TOTP (headless, curl_cffi) | `upstox_auth.py` | Until 3:30 AM IST | Yes (fallback) |
| **Zerodha** | Browser OAuth only | No | ~24h | Yes (required) |
| **Shoonya** | TOTP (headless API) | Built into adapter | Session-based | No |

## Fyers SDK Internals (fyers-apiv3 v3.1.10)

**Confirmed from source inspection, 2026-02-23:**

- **Singleton**: `FyersDataSocket` is a singleton -- only ONE instance per process. Multiple constructor calls return the SAME object. State leaks between calls.
- **Data types**: `SymbolUpdate` (21 fields: ltp, vol, bid_price, ask_price, ohlc, etc.) vs `DepthUpdate` (10 fields: bid_price1..5, ask_price1..5, sizes only -- NO ltp/volume).
- **Cannot mix data types**: Calling `subscribe(SymbolUpdate)` then `subscribe(DepthUpdate)` REPLACES, doesn't add. Need two WebSocket instances or separate channels (1-30) for both.
- **Max 5000 symbols per channel**, auto-chunked into 500-symbol batches by SDK.
- **Reconnect**: Exponential backoff (5s increment every 5 attempts), max 50 retries, then **silently abandons** with NO exception.
- **Heartbeat**: Ping frame every 10 seconds, handled by `keep_running()` thread.
- **Ack-based backpressure**: SDK must acknowledge ticks periodically or broker throttles. SDK handles automatically.
- **Index restriction**: Cannot subscribe to `DepthUpdate` for INDEX symbols -- returns error code -300.
- **Token format**: `access_token` must be `"CLIENT_ID:ACCESS_TOKEN"`. SDK auto-parses via JWT decode.

## Broker SDK Field Reference (All Adapters Fixed 2026-02-23)

| Adapter | SDK Field Names | Notes |
|---------|----------------|-------|
| **Fyers** | `ltp`, `vol_traded_today`, `bid_price`, `ask_price`, `exch_feed_time` (epoch s) | SymbolUpdate only (no DepthUpdate); no sequence field |
| **Zerodha** | `last_price`, `volume`, `last_trade_time`, `depth.buy[].price`, `depth.sell[].price` | MODE_FULL has depth; MODE_QUOTE/LTP do not; no sequence field |
| **Upstox** | `ff.ltpc.ltp`, `ff.v` (volume), `ff.bp` (bid), `ff.ap` (ask), `exchange_timestamp` | Protobuf feed; `instrument_key` = exchange\|isin format; no sequence field |
| **Shoonya** | `lp` (last price), `v` (volume), `bp1` (bid), `sp1` (ask), `ft` (feed time, epoch s) | Touchline only; no L1/L2 mode param; no sequence field |

## QuoteValidator (`src/processing/quote_validator.py`)

Live broker quote polling for position symbols, with correction tick injection.

- **Polling interval**: Every 30s for symbols with open positions
- **Execution model**: Uses `run_in_executor` for sync broker `get_quote()` HTTP calls (avoids blocking asyncio loop)
- **Correction mechanism**: When quote price deviates from last tick beyond threshold, injects a correction tick via `dispatcher.broadcast_tick()`
- **Wiring**: Background task in `processor.start()` following `_background_tasks` pattern
- **Prometheus metrics**:
  - `feed_quote_corrections_total` — number of correction ticks injected
  - `feed_quote_cycles_total` — number of polling cycles completed
  - `feed_quote_errors_total` — number of polling errors (broker timeout, etc.)
- **6 new tests** covering polling logic, correction injection, error handling, and metrics.

## Gotchas

- **Deviation thresholds by asset class**: Replaces hardcoded 20%/200%. EQ_LARGE=10%, INDEX=5%, PENNY_OPT=500%. See `deviation_thresholds.py` for full 22-row matrix. Override via `get_deviation_threshold(ac, overrides=...)`.
- **Regime multiplier on deviation**: `_regime_multipliers` dict (per-symbol) scales thresholds during high-vol/crisis regimes. CRISIS=2x, HIGH_VOL=1.5x, TRENDING=1.2x.
- **Tick enrichment order**: Enrichment (`_enrich_tick`) runs BEFORE validation (`_validate_tick`). Enrichment reads from InstrumentMetadataCache. If cache is unavailable, tick passes through un-enriched and uses fallback thresholds.
- **Dual-anchor validation**: Ticks are checked vs both prev_tick (standard) AND prev_close (gap anchor). prev_close anchor uses 2x the asset-class threshold to account for gap-opens.
- **NormalizedTick 8 new fields**: oi, prev_close, instrument_type, lot_size, tick_size, upper_circuit, lower_circuit, exchange. All optional with defaults. Populated by `_enrich_tick()` from InstrumentMetadataCache.
- **Dispatcher timeouts**: Redis pipeline `execute()` has 5s timeout, Kafka `send()` has 10s timeout. Timeouts trigger circuit breaker failure recording. Never remove these — without them, a network partition hangs the writer loop indefinitely.
- **Circuit breaker re-enqueue metrics**: When circuit breaker opens and re-enqueue fails (queue full), dropped items are counted via `TICKS_DROPPED` with reason `redis_circuit_requeue_full` or `kafka_circuit_requeue_full`. Monitor these for data loss.
- **Kafka message keys**: Dispatcher sends compact keys `"t"` (timestamp), `"q"` (sequence), `"b"` (broker). Consumers must use these, NOT `"ts"`, `"seq"`, `"broker"`.
- **gRPC broadcast short-circuit**: `broadcast_tick()` returns immediately when no subscribers (avoids protobuf allocation).
- **Tick validation**: `_validate_tick()` runs 5 sanity checks (price>0, volume>=0, timestamp freshness, bid<=ask, deviation<20%). Invalid ticks are logged and dropped.
- **Fyers credential refresher**: Reconnections re-run auto-login for fresh tokens via `_credential_refresher` callback.
- **Subscription deduplication**: Duplicate symbol subscriptions are filtered to prevent redundant WebSocket messages. Unsubscribe removes from both adapter and manager tracking.
- **Cross-component wiring**: `processor.start()` wires `broker_mgr` into `TickServicer` and injects Redis into adapters. gRPC Subscribe/Unsubscribe RPCs route through to `BrokerConnectionManager`.
- **Order update forwarding**: All 4 adapters publish order updates to Redis `orders:updates` channel. Fyers uses `FyersOrderSocket` (separate WS at `wss://socket.fyers.in/trade/v3`) with `on_orders`, `on_trades`, `on_positions` callbacks. Upstox uses `WebsocketApi.get_order_update_feed_authorize()` for a separate order update WS. Zerodha uses `KiteTicker.on_order_update`. Shoonya uses `NorenApi.start_websocket(order_update_callback=...)`. Redis client is injected via `connection_manager.inject_redis()` during startup.
- **Fyers SymbolUpdate vs DepthUpdate**: Adapter always subscribes as `SymbolUpdate` regardless of requested mode. Do NOT switch back to `DepthUpdate` without adding separate depth handling -- DepthUpdate has no ltp/volume.
- **Fyers field names in normalize()**: Fyers sends `bid_price`/`ask_price` (NOT `bid`/`ask`), `vol_traded_today` (NOT `volume`), `exch_feed_time` (epoch seconds). Index ticks (`type="if"`) have fewer fields (no volume, no bid/ask).
- **Fyers timestamp normalization**: Timestamps are normalized to epoch milliseconds (Fyers sends epoch seconds).
- **Fyers reconnect limit**: SDK silently gives up after 50 reconnect attempts. Our `base.py` reconnect loop must also handle this -- check `_state` after SDK reconnect timeout.
- **Tick staleness watchdog** (`base.py`): Background async task checks `_last_tick_mono` every 15s during market hours (09:15–15:30 IST). If 60s elapse without ticks while state=CONNECTED and symbols subscribed, calls `_force_reconnect()` which runs `disconnect()` → `_teardown_sdk()` → `connect()` → re-subscribe. Fyers adapter overrides `_teardown_sdk()` to null out the SDK singleton (`self._ws = None`). Started by `_on_connect()`. Metric: `feed_broker_staleness_reconnects_total`.
- **Fyers no sequence numbers**: `SymbolUpdate` has no sequence field. Adapter sets `sequence=0`. Cannot detect dropped ticks from Fyers feed.
- **Fyers REST API triple-bug** (fixed 2026-03-09): (1) FyersModel token double-prefix — SDK does `f"{client_id}:{token}"` internally, so pass raw token without `CLIENT_ID:` prefix. WebSocket still gets full `CLIENT_ID:ACCESS_TOKEN`. (2) REST API needs suffixed symbols (`-EQ`/`-INDEX`) — use `_to_fyers_symbol()`. (3) `date_format=1` means YYYY-MM-DD strings (not epoch), `cont_flag` must be `int` not `str`, daily resolution is `"1D"` not `"D"`. All three must be correct or API returns "Invalid input".
- **Fyers `_to_fyers_symbol` + `_normalize_fyers_symbol` roundtrip**: `_to_fyers_symbol("NSE:RELIANCE")` → `"NSE:RELIANCE-EQ"`, `_normalize_fyers_symbol("NSE:RELIANCE-EQ")` → `"NSE:RELIANCE"`. `_INDEX_SYMBOLS` frozenset covers NIFTY50, NIFTYBANK, FINNIFTY, etc.
- **Upstox protobuf fallback**: If SDK stubs (`upstox_client.feeder.MarketDataFeed`) are unavailable, a raw wire-format decoder (`_decode_protobuf_raw`) extracts LTP and timestamps from the binary protobuf. Less accurate than SDK stubs but prevents tick drops.
- **Upstox Cloudflare bypass**: `upstox_auth.py` requires `curl_cffi` for TLS fingerprint impersonation. Standard `requests` gets 403 from `service.upstox.com`. Import error is handled gracefully -- falls back to manual OAuth.
- **Zerodha instrument cache**: `_fetch_instruments()` fetches NSE + NFO from KiteConnect REST API during `connect()`. NFO returns ~50K instruments -- takes ~2-3s. Cache is populated BEFORE WebSocket starts.
- **Zerodha access_token guard**: `connect()` raises `ConnectionError` with OAuth instructions if token is empty. Same pattern in Upstox adapter.
- **Gap recovery is unreachable**: `_recover_gap_from_kafka()` is never called because all 4 brokers set `sequence=0`. The `if seq > 0` guard in `_process_tick` skips gap detection. Code is kept for forward compatibility.
- **SHOONYA_USER vs SHOONYA_USER_ID**: The `ShoonyaCredentials` field is `user_id` with prefix `SHOONYA_`, so the env var MUST be `SHOONYA_USER_ID` (not `SHOONYA_USER`).
- **gRPC codegen**: `generate_protos.py` post-processes `_pb2_grpc.py` for relative imports. Use `grpcio-tools>=1.68.0,<1.69`. Codegen deps are in `scripts/requirements-codegen.txt`, NOT runtime requirements.
- **IndicatorEngine location**: `services/strategy-engine/src/signal_pipeline/indicator_engine.py` is a re-export. Actual implementation is `packages/chetak-strategies/src/chetak_strategies/indicators/engine.py` -- edit the package, not the re-export.
- **Background tasks in processor.start()**: Use `_background_tasks: set[asyncio.Task]` pattern (line 100). Wire new tasks in `start()` using `asyncio.create_task()` + `_background_tasks.add()` + `done_callback(discard)`. Do NOT add background coroutines in `main.py` (SRP).
- **Metadata cache refresh wired**: `_listen_instrument_updates()` subscribes to `instruments:updated` (Redis DB 3) and calls `_instrument_cache.refresh()`. Runs as background task.
- **Regime multiplier feedback wired**: `_poll_regime_state()` polls `regime:state:*` (Redis DB 2) every 30s, maps regime names to multipliers via `_REGIME_MULTIPLIERS` dict. `set_regime_multiplier()` and `clear_regime_multipliers()` are public methods.
