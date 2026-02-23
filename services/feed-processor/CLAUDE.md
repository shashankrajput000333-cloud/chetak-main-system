# Feed Processor / Scout - Claude Code Context

> Auto-loaded when working in `services/feed-processor/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
python -m src.main                  # Start feed processor
pytest tests/ -v                    # 42 tests expected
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
| `src/broker_adapters/connection_manager.py` | Broker lifecycle: start, credentials, subscribe/unsubscribe, reconnect |
| `src/processor.py` | Tick normalization, validation, dispatch |
| `src/dispatcher.py` | Fan-out to gRPC subscribers + Kafka |
| `src/grpc/grpc_service.py` | TickService gRPC server (StreamTicks, Subscribe, Unsubscribe) |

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

**Token refresh**: On WebSocket disconnect, `base.py:_do_reconnect()` calls `credential_refresher` callback which re-runs auto-login. No proactive refresh -- only on reconnection.

**Required env vars** (in `.env`):
- `FYERS_CLIENT_ID` -- App ID (e.g., XXXXXXXXXX-100)
- `FYERS_SECRET_KEY` -- App secret (for appIdHash)
- `FYERS_FY_ID` -- Your Fyers user ID
- `FYERS_TOTP_KEY` -- TOTP secret (Base32, from Fyers 2FA setup)
- `FYERS_PIN` -- 4-digit trading PIN
- `FYERS_ACCESS_TOKEN` -- leave EMPTY to trigger auto-login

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

## Gotchas

- **Kafka message keys**: Dispatcher sends compact keys `"t"` (timestamp), `"q"` (sequence), `"b"` (broker). Consumers must use these, NOT `"ts"`, `"seq"`, `"broker"`.
- **gRPC broadcast short-circuit**: `broadcast_tick()` returns immediately when no subscribers (avoids protobuf allocation).
- **Tick validation**: `_validate_tick()` runs 5 sanity checks (price>0, volume>=0, timestamp freshness, bid<=ask, deviation<20%). Invalid ticks are logged and dropped.
- **Fyers credential refresher**: Reconnections re-run auto-login for fresh tokens via `_credential_refresher` callback.
- **Subscription deduplication**: Duplicate symbol subscriptions are filtered to prevent redundant WebSocket messages. Unsubscribe removes from both adapter and manager tracking.
- **Cross-component wiring**: `processor.start()` wires `broker_mgr` into `TickServicer` and injects Redis into adapters. gRPC Subscribe/Unsubscribe RPCs route through to `BrokerConnectionManager`.
- **Order update forwarding**: Zerodha and Shoonya adapters publish order updates to Redis `orders:updates` channel. Redis client is injected via `connection_manager.inject_redis()` during startup.
- **Fyers SymbolUpdate vs DepthUpdate**: Adapter always subscribes as `SymbolUpdate` regardless of requested mode. Do NOT switch back to `DepthUpdate` without adding separate depth handling -- DepthUpdate has no ltp/volume.
- **Fyers field names in normalize()**: Fyers sends `bid_price`/`ask_price` (NOT `bid`/`ask`), `vol_traded_today` (NOT `volume`), `exch_feed_time` (epoch seconds). Index ticks (`type="if"`) have fewer fields (no volume, no bid/ask).
- **Fyers timestamp normalization**: Timestamps are normalized to epoch milliseconds (Fyers sends epoch seconds).
- **Fyers reconnect limit**: SDK silently gives up after 50 reconnect attempts. Our `base.py` reconnect loop must also handle this -- check `_state` after SDK reconnect timeout.
- **Fyers no sequence numbers**: `SymbolUpdate` has no sequence field. Adapter sets `sequence=0`. Cannot detect dropped ticks from Fyers feed.
- **gRPC codegen**: `generate_protos.py` post-processes `_pb2_grpc.py` for relative imports. Use `grpcio-tools>=1.68.0,<1.69`. Codegen deps are in `scripts/requirements-codegen.txt`, NOT runtime requirements.
- **IndicatorEngine location**: `services/strategy-engine/src/signal_pipeline/indicator_engine.py` is a re-export. Actual implementation is `packages/chetak-strategies/src/chetak_strategies/indicators/engine.py` -- edit the package, not the re-export.
