-- =============================================================================
-- Chetak Trading Platform -- Database Initialization
-- =============================================================================
-- Pod 1: TimescaleDB (PostgreSQL 14 + TimescaleDB extension)
-- Source: SYSTEM_ARCHITECTURE.md Section 4 (Pod 1 spec)
-- =============================================================================

-- Enable extensions
CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

-- =============================================================================
-- Schema: public (strategy configs, users, audit)
-- =============================================================================

-- Users and authentication
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(100) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE,
    hashed_password VARCHAR(255),
    pin_hash VARCHAR(255),
    is_active BOOLEAN DEFAULT TRUE,
    is_admin BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Strategy configurations
CREATE TABLE IF NOT EXISTS strategies (
    id SERIAL PRIMARY KEY,
    strategy_id VARCHAR(100) UNIQUE NOT NULL,
    strategy_type VARCHAR(50) NOT NULL,
    name VARCHAR(255),
    description TEXT,
    parameters JSONB DEFAULT '{}',
    constraints JSONB DEFAULT '{}',
    is_active BOOLEAN DEFAULT FALSE,
    created_by INTEGER REFERENCES users(id),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Strategy sessions (orchestrator tracking)
CREATE TABLE IF NOT EXISTS strategy_sessions (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR(255) UNIQUE NOT NULL,
    strategy_id VARCHAR(100) REFERENCES strategies(strategy_id),
    state VARCHAR(20) NOT NULL DEFAULT 'pending',
    subscribed_symbols TEXT[] DEFAULT '{}',
    broker_mapping JSONB DEFAULT '{}',
    deployed_at TIMESTAMPTZ,
    stopped_at TIMESTAMPTZ,
    error_message TEXT,
    metrics JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Orders (OMS-managed, prices stored as paisa integers -- see OMS_ARCHITECTURE.md Section 5)
CREATE TABLE IF NOT EXISTS orders (
    id SERIAL PRIMARY KEY,
    order_id VARCHAR(100) UNIQUE NOT NULL,
    strategy_id VARCHAR(100) REFERENCES strategies(strategy_id) ON DELETE SET NULL,
    symbol VARCHAR(50) NOT NULL,
    side VARCHAR(10) NOT NULL,            -- 'buy' or 'sell'
    order_type VARCHAR(20) NOT NULL,      -- 'MARKET','LIMIT','SL','SL_M'
    product_type VARCHAR(10) DEFAULT 'MIS', -- 'MIS','CNC','NRML'
    quantity INTEGER NOT NULL,
    price_paisa BIGINT,                   -- integer paisa (₹2456.75 = 245675)
    trigger_price_paisa BIGINT DEFAULT 0,
    stop_loss_paisa BIGINT DEFAULT 0,
    target_paisa BIGINT DEFAULT 0,
    status VARCHAR(20) DEFAULT 'new',     -- new,submitted,accepted,partial,filled,cancelled,rejected,expired,error
    broker VARCHAR(50),
    broker_order_id VARCHAR(100),
    idempotency_key VARCHAR(100),
    parent_order_id VARCHAR(100),         -- for bracket/cover child orders
    tag VARCHAR(100),                     -- user-defined tracking tag
    filled_quantity INTEGER DEFAULT 0,
    avg_fill_price_paisa BIGINT DEFAULT 0,
    fees_paisa BIGINT DEFAULT 0,
    fill_source VARCHAR(10) DEFAULT 'LIVE',  -- PAPER, LIVE, or BACKTEST
    metadata JSONB DEFAULT '{}',             -- Decision context: signal confidence, regime, penalties
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_orders_strategy ON orders (strategy_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_symbol ON orders (symbol, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders (status) WHERE status NOT IN ('filled', 'cancelled', 'rejected');
CREATE INDEX IF NOT EXISTS idx_orders_broker_broker_order_id ON orders(broker, broker_order_id);
CREATE INDEX IF NOT EXISTS idx_orders_fill_source ON orders(fill_source);

-- Fills (immutable fill records from broker -- see OMS_ARCHITECTURE.md Section 10)
CREATE TABLE IF NOT EXISTS fills (
    id SERIAL PRIMARY KEY,
    fill_id VARCHAR(100) UNIQUE NOT NULL,
    order_id VARCHAR(100) NOT NULL REFERENCES orders(order_id) ON DELETE RESTRICT,
    strategy_id VARCHAR(100) REFERENCES strategies(strategy_id) ON DELETE SET NULL,
    symbol VARCHAR(50) NOT NULL,
    side VARCHAR(10) NOT NULL,
    quantity INTEGER NOT NULL,
    fill_price_paisa BIGINT NOT NULL,
    fees_paisa BIGINT DEFAULT 0,
    slippage_paisa BIGINT DEFAULT 0,
    broker VARCHAR(50),
    timestamp TIMESTAMPTZ NOT NULL,
    fill_source VARCHAR(10) DEFAULT 'LIVE',  -- PAPER, LIVE, or BACKTEST
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_fills_order ON fills (order_id);
CREATE INDEX IF NOT EXISTS idx_fills_strategy ON fills (strategy_id, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_fills_fill_source ON fills(fill_source);

-- Outbox for fill events — ensures at-least-once delivery to Redis/Kafka
CREATE TABLE IF NOT EXISTS fills_outbox (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    channel VARCHAR(50) NOT NULL,        -- 'redis', 'kafka', 'event_publisher'
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    published_at TIMESTAMPTZ            -- NULL = pending, set on successful publish
);

CREATE INDEX IF NOT EXISTS idx_outbox_pending
    ON fills_outbox (created_at) WHERE published_at IS NULL;

-- Positions (Engine position snapshots for recovery -- see STRATEGY_ENGINE_ARCHITECTURE.md Section 8)
CREATE TABLE IF NOT EXISTS positions (
    id SERIAL PRIMARY KEY,
    strategy_id VARCHAR(100) NOT NULL REFERENCES strategies(strategy_id) ON DELETE CASCADE,
    symbol VARCHAR(50) NOT NULL,
    side VARCHAR(10) NOT NULL,
    current_qty INTEGER DEFAULT 0,
    avg_entry_price_paisa BIGINT DEFAULT 0,
    realized_pnl DOUBLE PRECISION DEFAULT 0,
    unrealized_pnl DOUBLE PRECISION DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (strategy_id, symbol)
);

-- Corporate actions (Pod 7 fetches from broker APIs -- see STRATEGY_ENGINE_ARCHITECTURE.md Section 8.4)
CREATE TABLE IF NOT EXISTS corporate_actions (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(50) NOT NULL,
    action_type VARCHAR(20) NOT NULL,     -- 'split','dividend','merger','rights'
    ex_date DATE NOT NULL,
    ratio DOUBLE PRECISION NOT NULL,
    ratio_numerator DOUBLE PRECISION DEFAULT 1,
    ratio_denominator DOUBLE PRECISION DEFAULT 1,
    applied BOOLEAN DEFAULT FALSE,
    source VARCHAR(50),                   -- 'fyers_api','zerodha_api','manual','nse_feed'
    verified BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_corp_actions_date ON corporate_actions (ex_date, symbol);

-- Broker credentials (encrypted -- see Security Architecture)
CREATE TABLE IF NOT EXISTS broker_credentials (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    broker_name VARCHAR(50) NOT NULL,
    credentials_encrypted BYTEA NOT NULL, -- AES-256-GCM encrypted JSON
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (user_id, broker_name)
);

-- Risk policies (unified risk config for Pod 5 OMS Layer 3 + Pod 6 Engine Layer 1-2)
-- Both pods load from this table every 60s. See DOMAIN_ANALYSIS.md Recommendation R3.
CREATE TABLE IF NOT EXISTS risk_policies (
    id SERIAL PRIMARY KEY,
    scope VARCHAR(20) NOT NULL DEFAULT 'global',    -- 'global', 'strategy', 'symbol'
    scope_id VARCHAR(100),                          -- strategy_id or symbol (NULL for global)
    -- Layer 1-2 (Pod 6 Engine)
    max_position_size INTEGER DEFAULT 1000,         -- max qty per symbol
    max_drawdown_pct DOUBLE PRECISION DEFAULT 5.0,  -- max drawdown % before kill switch
    max_loss_per_trade DOUBLE PRECISION DEFAULT 5000, -- max loss per trade (INR)
    daily_loss_limit DOUBLE PRECISION DEFAULT 25000, -- daily loss limit (INR) -- conservative
    max_price_deviation_pct DOUBLE PRECISION DEFAULT 5.0,  -- max price deviation from LTP (%)
    max_exposure_inr DOUBLE PRECISION DEFAULT 2000000,     -- max total exposure (INR)
    duplicate_order_window_ms INTEGER DEFAULT 1000,        -- duplicate detection window (ms)
    -- Layer 3 (Pod 5 OMS)
    rate_limit_per_sec INTEGER DEFAULT 10,          -- orders/sec per strategy
    global_rate_limit_per_sec INTEGER DEFAULT 20,   -- orders/sec global
    per_broker_rate_limit_per_sec INTEGER DEFAULT 5, -- orders/sec per broker
    max_order_value_inr DOUBLE PRECISION DEFAULT 500000, -- max single order value (INR)
    max_concurrent_orders INTEGER DEFAULT 100,      -- max pending orders per strategy
    -- Market hours
    enforce_market_hours BOOLEAN DEFAULT TRUE,
    market_open_time TIME DEFAULT '09:15:00',
    market_close_time TIME DEFAULT '15:30:00',
    market_hours_buffer_min INTEGER DEFAULT 5,      -- buffer minutes before/after
    -- Kill switch levels
    kill_switch_enabled BOOLEAN DEFAULT TRUE,
    -- Metadata
    is_active BOOLEAN DEFAULT TRUE,
    updated_by INTEGER REFERENCES users(id),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_risk_policies_scope
    ON risk_policies (scope, scope_id) WHERE is_active = TRUE;

-- Seed default global risk policy
INSERT INTO risk_policies (scope, scope_id)
SELECT 'global', NULL
WHERE NOT EXISTS (SELECT 1 FROM risk_policies WHERE scope = 'global' AND scope_id IS NULL);

-- Strategy parameter versions (immutable history of config changes)
CREATE TABLE IF NOT EXISTS strategy_versions (
    id SERIAL PRIMARY KEY,
    strategy_id VARCHAR(100) NOT NULL REFERENCES strategies(strategy_id) ON DELETE CASCADE,
    version INTEGER NOT NULL DEFAULT 1,
    parameters JSONB NOT NULL DEFAULT '{}',
    constraints JSONB DEFAULT '{}',
    change_reason TEXT,
    created_by INTEGER REFERENCES users(id),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (strategy_id, version)
);

CREATE INDEX IF NOT EXISTS idx_strategy_versions_strategy
    ON strategy_versions (strategy_id, version DESC);

-- Trade journal (trader annotations linked to orders/strategies)
CREATE TABLE IF NOT EXISTS trade_journal (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    order_id VARCHAR(100) REFERENCES orders(order_id) ON DELETE SET NULL,
    strategy_id VARCHAR(100) REFERENCES strategies(strategy_id) ON DELETE SET NULL,
    title VARCHAR(255) NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    tags TEXT[] DEFAULT '{}',
    sentiment VARCHAR(20) DEFAULT 'neutral',  -- 'bullish', 'bearish', 'neutral'
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_trade_journal_user ON trade_journal (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_trade_journal_order ON trade_journal (order_id) WHERE order_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_trade_journal_strategy ON trade_journal (strategy_id) WHERE strategy_id IS NOT NULL;

-- Instrument master (NSE equity + F&O)
CREATE TABLE IF NOT EXISTS instruments (
    instrument_id SERIAL PRIMARY KEY,
    symbol VARCHAR(50) NOT NULL,
    exchange VARCHAR(10) NOT NULL DEFAULT 'NSE',
    segment VARCHAR(20) NOT NULL DEFAULT 'EQ',  -- EQ, FO, CD
    lot_size INTEGER NOT NULL DEFAULT 1,
    tick_size NUMERIC(10,2) NOT NULL DEFAULT 0.05,
    circuit_limit_pct NUMERIC(5,2) DEFAULT 20.0,
    expiry_date DATE,           -- NULL for equity
    strike_price NUMERIC(12,2), -- NULL for equity/futures
    option_type VARCHAR(2),     -- CE/PE, NULL for equity/futures
    sector VARCHAR(50),
    isin VARCHAR(12),
    is_active BOOLEAN DEFAULT TRUE,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (symbol, exchange, segment, expiry_date, strike_price, option_type)
);

CREATE INDEX IF NOT EXISTS idx_instruments_symbol ON instruments (symbol, exchange);
CREATE INDEX IF NOT EXISTS idx_instruments_expiry ON instruments (expiry_date) WHERE expiry_date IS NOT NULL;

-- Fundamental data (company financials for strategy enrichment)
CREATE TABLE IF NOT EXISTS fundamental_data (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(50) UNIQUE NOT NULL,
    pe_ratio NUMERIC(10,2),
    pb_ratio NUMERIC(10,2),
    market_cap NUMERIC(20,2),       -- INR crores
    sector VARCHAR(100) DEFAULT '',
    industry VARCHAR(100) DEFAULT '',
    earnings_date DATE,
    dividend_yield NUMERIC(6,2),
    eps NUMERIC(12,2),
    book_value NUMERIC(12,2),
    face_value NUMERIC(8,2),
    high_52w NUMERIC(12,2),
    low_52w NUMERIC(12,2),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_fundamental_sector ON fundamental_data (sector);

-- Audit log
CREATE TABLE IF NOT EXISTS audit_log (
    id SERIAL PRIMARY KEY,
    action VARCHAR(50) NOT NULL,
    user_id INTEGER REFERENCES users(id),
    username VARCHAR(100) DEFAULT '',
    ip_address VARCHAR(45) DEFAULT '',
    resource_type VARCHAR(50) DEFAULT '',
    resource_id VARCHAR(100) DEFAULT '',
    old_value TEXT,
    new_value TEXT,
    result VARCHAR(20) DEFAULT 'success',
    details TEXT DEFAULT '',
    request_id VARCHAR(100) DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_log_action ON audit_log (action);
CREATE INDEX IF NOT EXISTS idx_audit_log_user ON audit_log (user_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_created ON audit_log (created_at);

-- =============================================================================
-- Schema: market_data (TimescaleDB hypertables)
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS market_data;

-- Historical ticks hypertable
CREATE TABLE IF NOT EXISTS market_data.historical_ticks (
    timestamp TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    price DOUBLE PRECISION NOT NULL,
    volume DOUBLE PRECISION DEFAULT 0,
    bid DOUBLE PRECISION DEFAULT 0,
    ask DOUBLE PRECISION DEFAULT 0,
    broker VARCHAR(50) DEFAULT '',
    sequence BIGINT DEFAULT 0
);

-- Convert to hypertable (chunk by 1 hour)
SELECT create_hypertable(
    'market_data.historical_ticks',
    'timestamp',
    chunk_time_interval => INTERVAL '1 hour',
    if_not_exists => TRUE
);

-- Compression policy: compress chunks older than 4 hours
-- (must exceed the 2-hour aggregation lookback window to avoid decompression latency)
ALTER TABLE market_data.historical_ticks
    SET (timescaledb.compress,
         timescaledb.compress_segmentby = 'symbol',
         timescaledb.compress_orderby = 'timestamp DESC');

SELECT add_compression_policy(
    'market_data.historical_ticks',
    compress_after => INTERVAL '4 hours',
    if_not_exists => TRUE
);

-- Retention policy: keep raw ticks for 2 years (reconstructable from broker).
-- OHLCV tables have NO retention (never delete — compression reduces storage 90%).
-- Quant systems NEVER delete historical data: more data = better ML, better regime detection.
SELECT add_retention_policy(
    'market_data.historical_ticks',
    drop_after => INTERVAL '730 days',
    if_not_exists => TRUE
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_ticks_symbol_time
    ON market_data.historical_ticks (symbol, timestamp DESC);

-- OHLCV 1-minute candles (Pod 7 aggregates from ticks -- used by Pod 6 for indicator warm-up)
CREATE TABLE IF NOT EXISTS market_data.ohlcv_1m (
    ts TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    o DOUBLE PRECISION NOT NULL,       -- open
    h DOUBLE PRECISION NOT NULL,       -- high
    l DOUBLE PRECISION NOT NULL,       -- low
    c DOUBLE PRECISION NOT NULL,       -- close
    v BIGINT DEFAULT 0                 -- volume
);

SELECT create_hypertable(
    'market_data.ohlcv_1m',
    'ts',
    chunk_time_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

-- Indexes must be created BEFORE enabling compression on TimescaleDB hypertables
CREATE INDEX IF NOT EXISTS idx_ohlcv_symbol_time
    ON market_data.ohlcv_1m (symbol, ts DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_ohlcv_1m_ts_symbol
    ON market_data.ohlcv_1m (ts, symbol);

ALTER TABLE market_data.ohlcv_1m
    SET (timescaledb.compress,
         timescaledb.compress_segmentby = 'symbol',
         timescaledb.compress_orderby = 'ts DESC');

SELECT add_compression_policy(
    'market_data.ohlcv_1m',
    compress_after => INTERVAL '7 days',
    if_not_exists => TRUE
);

-- OHLCV 5-minute candles (aggregated from 1m by worker)
CREATE TABLE IF NOT EXISTS market_data.ohlcv_5m (
    ts TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    o DOUBLE PRECISION NOT NULL,
    h DOUBLE PRECISION NOT NULL,
    l DOUBLE PRECISION NOT NULL,
    c DOUBLE PRECISION NOT NULL,
    v BIGINT DEFAULT 0
);

SELECT create_hypertable(
    'market_data.ohlcv_5m',
    'ts',
    chunk_time_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_ohlcv_5m_symbol_time
    ON market_data.ohlcv_5m (symbol, ts DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_ohlcv_5m_ts_symbol
    ON market_data.ohlcv_5m (ts, symbol);

ALTER TABLE market_data.ohlcv_5m
    SET (timescaledb.compress,
         timescaledb.compress_segmentby = 'symbol',
         timescaledb.compress_orderby = 'ts DESC');

SELECT add_compression_policy(
    'market_data.ohlcv_5m',
    compress_after => INTERVAL '7 days',
    if_not_exists => TRUE
);

-- OHLCV 15-minute candles (aggregated from 1m by worker)
CREATE TABLE IF NOT EXISTS market_data.ohlcv_15m (
    ts TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    o DOUBLE PRECISION NOT NULL,
    h DOUBLE PRECISION NOT NULL,
    l DOUBLE PRECISION NOT NULL,
    c DOUBLE PRECISION NOT NULL,
    v BIGINT DEFAULT 0
);

SELECT create_hypertable(
    'market_data.ohlcv_15m',
    'ts',
    chunk_time_interval => INTERVAL '7 days',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_ohlcv_15m_symbol_time
    ON market_data.ohlcv_15m (symbol, ts DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_ohlcv_15m_ts_symbol
    ON market_data.ohlcv_15m (ts, symbol);

ALTER TABLE market_data.ohlcv_15m
    SET (timescaledb.compress,
         timescaledb.compress_segmentby = 'symbol',
         timescaledb.compress_orderby = 'ts DESC');

SELECT add_compression_policy(
    'market_data.ohlcv_15m',
    compress_after => INTERVAL '7 days',
    if_not_exists => TRUE
);

-- OHLCV 1-hour candles (aggregated from 1m by worker)
CREATE TABLE IF NOT EXISTS market_data.ohlcv_1h (
    ts TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    o DOUBLE PRECISION NOT NULL,
    h DOUBLE PRECISION NOT NULL,
    l DOUBLE PRECISION NOT NULL,
    c DOUBLE PRECISION NOT NULL,
    v BIGINT DEFAULT 0
);

SELECT create_hypertable(
    'market_data.ohlcv_1h',
    'ts',
    chunk_time_interval => INTERVAL '7 days',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_ohlcv_1h_symbol_time
    ON market_data.ohlcv_1h (symbol, ts DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_ohlcv_1h_ts_symbol
    ON market_data.ohlcv_1h (ts, symbol);

ALTER TABLE market_data.ohlcv_1h
    SET (timescaledb.compress,
         timescaledb.compress_segmentby = 'symbol',
         timescaledb.compress_orderby = 'ts DESC');

SELECT add_compression_policy(
    'market_data.ohlcv_1h',
    compress_after => INTERVAL '14 days',
    if_not_exists => TRUE
);

-- OHLCV 30-minute candles (aggregated from 1m by worker)
CREATE TABLE IF NOT EXISTS market_data.ohlcv_30m (
    ts TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    o DOUBLE PRECISION NOT NULL,
    h DOUBLE PRECISION NOT NULL,
    l DOUBLE PRECISION NOT NULL,
    c DOUBLE PRECISION NOT NULL,
    v BIGINT DEFAULT 0
);

SELECT create_hypertable(
    'market_data.ohlcv_30m',
    'ts',
    chunk_time_interval => INTERVAL '7 days',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_ohlcv_30m_symbol_time
    ON market_data.ohlcv_30m (symbol, ts DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_ohlcv_30m_ts_symbol
    ON market_data.ohlcv_30m (ts, symbol);

ALTER TABLE market_data.ohlcv_30m
    SET (timescaledb.compress,
         timescaledb.compress_segmentby = 'symbol',
         timescaledb.compress_orderby = 'ts DESC');

SELECT add_compression_policy(
    'market_data.ohlcv_30m',
    compress_after => INTERVAL '14 days',
    if_not_exists => TRUE
);

-- OHLCV daily candles (aggregated from 1m by worker)
CREATE TABLE IF NOT EXISTS market_data.ohlcv_daily (
    ts TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    o DOUBLE PRECISION NOT NULL,
    h DOUBLE PRECISION NOT NULL,
    l DOUBLE PRECISION NOT NULL,
    c DOUBLE PRECISION NOT NULL,
    v BIGINT DEFAULT 0
);

SELECT create_hypertable(
    'market_data.ohlcv_daily',
    'ts',
    chunk_time_interval => INTERVAL '1 month',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_ohlcv_daily_symbol_time
    ON market_data.ohlcv_daily (symbol, ts DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_ohlcv_daily_ts_symbol
    ON market_data.ohlcv_daily (ts, symbol);

ALTER TABLE market_data.ohlcv_daily
    SET (timescaledb.compress,
         timescaledb.compress_segmentby = 'symbol',
         timescaledb.compress_orderby = 'ts DESC');

SELECT add_compression_policy(
    'market_data.ohlcv_daily',
    compress_after => INTERVAL '30 days',
    if_not_exists => TRUE
);

-- ── Data Quality Tracking ────────────────────────────────────────────────
-- Populated nightly by worker reconciliation task
CREATE TABLE IF NOT EXISTS market_data.data_quality (
    ts DATE NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    candle_count_1m INTEGER DEFAULT 0,
    gap_count INTEGER DEFAULT 0,
    max_gap_minutes INTEGER DEFAULT 0,
    volume_total BIGINT DEFAULT 0,
    first_candle_ts TIMESTAMPTZ,
    last_candle_ts TIMESTAMPTZ,
    reconciled BOOLEAN DEFAULT FALSE,
    broker_mismatch_count INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (ts, symbol)
);

-- Bhavcopy (NSE end-of-day data with delivery percentage)
CREATE TABLE IF NOT EXISTS market_data.bhavcopy (
    symbol TEXT NOT NULL,
    trade_date DATE NOT NULL,
    open NUMERIC(15,2),
    high NUMERIC(15,2),
    low NUMERIC(15,2),
    close NUMERIC(15,2),
    total_traded_qty BIGINT,
    delivery_qty BIGINT,
    delivery_pct NUMERIC(5,2) DEFAULT 0.0,
    PRIMARY KEY (symbol, trade_date)
);
SELECT create_hypertable('market_data.bhavcopy', 'trade_date',
    chunk_time_interval => INTERVAL '1 month', if_not_exists => TRUE);

-- ── OHLCV CHECK Constraints (DB-level validation belt-and-suspenders) ──
-- Only h >= l enforced at DB level. Stricter rules (h >= max(o,c)) enforced in Python
-- because Yahoo auto_adjust=True can produce fractional rounding near tick size.
DO $$
BEGIN
    ALTER TABLE market_data.ohlcv_1m ADD CONSTRAINT chk_ohlcv_1m_hl CHECK (h >= l);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    ALTER TABLE market_data.ohlcv_5m ADD CONSTRAINT chk_ohlcv_5m_hl CHECK (h >= l);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    ALTER TABLE market_data.ohlcv_15m ADD CONSTRAINT chk_ohlcv_15m_hl CHECK (h >= l);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    ALTER TABLE market_data.ohlcv_30m ADD CONSTRAINT chk_ohlcv_30m_hl CHECK (h >= l);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    ALTER TABLE market_data.ohlcv_1h ADD CONSTRAINT chk_ohlcv_1h_hl CHECK (h >= l);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    ALTER TABLE market_data.ohlcv_daily ADD CONSTRAINT chk_ohlcv_daily_hl CHECK (h >= l);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- =============================================================================
-- Schema: ml_features (ML training data -- Pod 7 writes, Pod 6 reads)
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS ml_features;

-- Feature vectors for ML training (Pod 7 computes nightly)
CREATE TABLE IF NOT EXISTS ml_features.feature_vectors (
    ts TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    features DOUBLE PRECISION[] NOT NULL, -- feature vector (variable length per version)
    label DOUBLE PRECISION,               -- forward return (training target)
    model_version VARCHAR(50),
    feature_version TEXT DEFAULT ''        -- schema version for this feature vector
);

SELECT create_hypertable(
    'ml_features.feature_vectors',
    'ts',
    chunk_time_interval => INTERVAL '7 days',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_ml_features_symbol ON ml_features.feature_vectors(symbol);

-- Feature vectors: keep 2 years for ML retraining on historical data.
-- Was 180 days — too short for walk-forward validation (needs 1+ year windows).
SELECT add_retention_policy(
    'ml_features.feature_vectors',
    drop_after => INTERVAL '730 days',
    if_not_exists => TRUE
);

-- Feature schema registry (tracks feature vector versions)
CREATE TABLE IF NOT EXISTS ml_features.feature_schema (
    version TEXT PRIMARY KEY,
    feature_names TEXT[] NOT NULL,
    feature_count INTEGER NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Universe model rankings (L1 cross-sectional model output)
CREATE TABLE IF NOT EXISTS ml_features.universe_rankings (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date DATE NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    symbol TEXT NOT NULL,
    alpha_score DOUBLE PRECISION NOT NULL,
    rank INTEGER NOT NULL,
    sector TEXT,
    features_snapshot JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(date, timestamp, symbol)
);

-- SHAP history for feature stability tracking
CREATE TABLE IF NOT EXISTS ml_features.shap_history (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    symbol TEXT NOT NULL,
    retraining_date DATE NOT NULL,
    feature_name TEXT NOT NULL,
    shap_value DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_shap_history_symbol_date
    ON ml_features.shap_history(symbol, retraining_date);

-- FII/DII institutional flow (Phase 3 alt data)
CREATE TABLE IF NOT EXISTS market_data.institutional_flow (
    date DATE NOT NULL,
    category TEXT NOT NULL,
    buy_value NUMERIC(15,2),
    sell_value NUMERIC(15,2),
    net_value NUMERIC(15,2),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (date, category)
);
CREATE INDEX IF NOT EXISTS idx_institutional_flow_date
    ON market_data.institutional_flow(date);

-- India VIX history (Phase 3 alt data)
CREATE TABLE IF NOT EXISTS market_data.india_vix (
    ts TIMESTAMPTZ NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (ts)
);
SELECT create_hypertable('market_data.india_vix', 'ts',
    chunk_time_interval => INTERVAL '1 month', if_not_exists => TRUE);

-- Data sync metadata: tracks what OHLCV data exists per symbol + resolution.
-- Used by safe_bulk_download to skip up-to-date symbols and detect gaps.
CREATE TABLE IF NOT EXISTS market_data.data_sync_metadata (
    symbol VARCHAR(50) NOT NULL,
    resolution VARCHAR(10) NOT NULL,  -- '1m', '5m', '15m', '30m', '1h', '1d'
    first_date DATE,
    last_date DATE,
    row_count INTEGER DEFAULT 0,
    checksum VARCHAR(64),             -- SHA-256 of downloaded data
    source VARCHAR(20) DEFAULT 'yahoo',
    last_synced_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (symbol, resolution)
);

-- Data catalog summary view: one query to see everything in the vault.
-- How quant systems track their data inventory.
-- Query: SELECT * FROM market_data.data_catalog ORDER BY resolution, symbol;
CREATE OR REPLACE VIEW market_data.data_catalog AS
SELECT
    m.symbol,
    m.resolution,
    m.first_date,
    m.last_date,
    m.row_count,
    m.source,
    m.last_synced_at,
    CASE
        WHEN m.last_date IS NOT NULL
        THEN (CURRENT_DATE - m.last_date)
        ELSE NULL
    END AS days_stale,
    CASE
        WHEN m.first_date IS NOT NULL AND m.last_date IS NOT NULL
        THEN (m.last_date - m.first_date)
        ELSE 0
    END AS days_range,
    CASE
        WHEN (CURRENT_DATE - m.last_date) <= 2 THEN 'current'
        WHEN (CURRENT_DATE - m.last_date) <= 7 THEN 'stale'
        ELSE 'outdated'
    END AS freshness
FROM market_data.data_sync_metadata m;

COMMENT ON VIEW market_data.data_catalog IS
    'Data inventory: what the vault contains per symbol and resolution. '
    'Query to check: symbols, date ranges, freshness, row counts. '
    'Updated by bulk_historical_download after each sync.';

-- Vault summary: aggregate stats across all data.
-- Query: SELECT * FROM market_data.vault_summary;
CREATE OR REPLACE VIEW market_data.vault_summary AS
SELECT
    resolution,
    COUNT(DISTINCT symbol) AS symbols,
    MIN(first_date) AS earliest_date,
    MAX(last_date) AS latest_date,
    SUM(row_count) AS total_rows,
    AVG(CASE WHEN last_date IS NOT NULL THEN (CURRENT_DATE - last_date) ELSE NULL END)::int AS avg_days_stale,
    COUNT(CASE WHEN (CURRENT_DATE - last_date) <= 2 THEN 1 END) AS current_count,
    COUNT(CASE WHEN (CURRENT_DATE - last_date) > 7 THEN 1 END) AS outdated_count
FROM market_data.data_sync_metadata
GROUP BY resolution
ORDER BY resolution;

COMMENT ON VIEW market_data.vault_summary IS
    'Aggregate data inventory by resolution. Shows total symbols, date range, '
    'row counts, and freshness distribution across the entire data vault.';

CREATE INDEX IF NOT EXISTS idx_sync_stale
    ON market_data.data_sync_metadata (last_date)
    WHERE last_date IS NOT NULL;

COMMENT ON TABLE market_data.data_sync_metadata IS
    'Versioned metadata for historical data downloads. Tracks per-symbol, per-resolution data completeness for gap-aware incremental sync.';

-- =============================================================================
-- Schema: analytics (strategy performance)
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE IF NOT EXISTS analytics.strategy_performance (
    timestamp TIMESTAMPTZ NOT NULL,
    strategy_id VARCHAR(100) NOT NULL,
    pnl DOUBLE PRECISION DEFAULT 0,
    trades_count INTEGER DEFAULT 0,
    win_rate DOUBLE PRECISION DEFAULT 0,
    sharpe_ratio DOUBLE PRECISION,
    max_drawdown DOUBLE PRECISION
);

SELECT create_hypertable(
    'analytics.strategy_performance',
    'timestamp',
    chunk_time_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

CREATE TABLE IF NOT EXISTS analytics.parity_fills (
    id BIGSERIAL PRIMARY KEY,
    strategy_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    fill_price DECIMAL(18,4) NOT NULL,
    backtest_price DECIMAL(18,4),
    signal_timestamp TIMESTAMPTZ NOT NULL,
    fill_timestamp TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_parity_fills_strategy ON analytics.parity_fills(strategy_id, fill_timestamp);

CREATE TABLE IF NOT EXISTS analytics.factor_attribution (
    trade_date DATE NOT NULL,
    period_days INTEGER NOT NULL,
    portfolio_return NUMERIC(10,6),
    benchmark_return NUMERIC(10,6),
    active_return NUMERIC(10,6),
    allocation_effect NUMERIC(10,6),
    selection_effect NUMERIC(10,6),
    interaction_effect NUMERIC(10,6),
    sector_details JSONB,
    computed_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (trade_date, period_days)
);

CREATE TABLE IF NOT EXISTS analytics.sentiment_scores (
    symbol TEXT NOT NULL,
    trade_date DATE NOT NULL,
    score NUMERIC(6,4),
    confidence NUMERIC(6,4),
    article_count INTEGER DEFAULT 0,
    source_breakdown JSONB,
    computed_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (symbol, trade_date)
);

-- =============================================================================
-- Default admin user (PIN: set via env var)
-- =============================================================================

INSERT INTO users (username, email, is_admin)
VALUES ('admin', 'admin@chetak.local', TRUE)
ON CONFLICT (username) DO NOTHING;

-- =============================================================================
-- SEBI Compliance: Algo Registry (from migration 003)
-- =============================================================================

CREATE TABLE IF NOT EXISTS algo_registry (
    algo_id VARCHAR(100) PRIMARY KEY,
    strategy_name VARCHAR(200) NOT NULL,
    version VARCHAR(50) NOT NULL,
    description TEXT,
    approval_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    exchange_approval_ref VARCHAR(100),
    approved_at TIMESTAMPTZ,
    approved_by VARCHAR(100),
    max_order_value NUMERIC(20, 2),
    max_open_positions INTEGER,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    created_by VARCHAR(100)
);

CREATE INDEX IF NOT EXISTS idx_algo_registry_status ON algo_registry(approval_status);
CREATE INDEX IF NOT EXISTS idx_algo_registry_strategy ON algo_registry(strategy_name);

CREATE OR REPLACE FUNCTION update_algo_registry_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trigger_algo_registry_updated_at') THEN
        CREATE TRIGGER trigger_algo_registry_updated_at
        BEFORE UPDATE ON algo_registry
        FOR EACH ROW
        EXECUTE FUNCTION update_algo_registry_updated_at();
    END IF;
END $$;

INSERT INTO algo_registry (algo_id, strategy_name, version, approval_status, description, created_by)
VALUES ('LEGACY_MANUAL', 'Manual Trading', '1.0', 'APPROVED', 'Manual trading via UI', 'system')
ON CONFLICT (algo_id) DO NOTHING;

-- =============================================================================
-- SEBI Compliance: Add algo_id to orders (from migration 004)
-- =============================================================================

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM information_schema.columns
        WHERE table_name = 'orders'
        AND column_name = 'algo_id'
    ) THEN
        ALTER TABLE orders ADD COLUMN algo_id VARCHAR(100);
        CREATE INDEX idx_orders_algo_id ON orders(algo_id);
        ALTER TABLE orders
        ADD CONSTRAINT fk_orders_algo_id
        FOREIGN KEY (algo_id)
        REFERENCES algo_registry(algo_id);
    END IF;
END $$;

-- =============================================================================
-- Reporting: trade_log + margin_snapshot (from migration 002)
-- =============================================================================

CREATE TABLE IF NOT EXISTS trade_log (
    id              BIGSERIAL PRIMARY KEY,
    order_id        VARCHAR(128) NOT NULL,
    trade_id        VARCHAR(128),
    timestamp       TIMESTAMPTZ NOT NULL,
    fill_timestamp  TIMESTAMPTZ,
    symbol          VARCHAR(32) NOT NULL,
    exchange        VARCHAR(16) DEFAULT 'NSE',
    segment         VARCHAR(8) DEFAULT 'EQ',
    side            VARCHAR(8) NOT NULL,
    quantity        INTEGER NOT NULL,
    order_price     NUMERIC(14,4),
    fill_price      NUMERIC(14,4),
    order_type      VARCHAR(16) DEFAULT 'MARKET',
    product_type    VARCHAR(8) DEFAULT 'MIS',
    status          VARCHAR(32) NOT NULL,
    broker          VARCHAR(32),
    strategy_id     VARCHAR(128),
    strategy_name   VARCHAR(128),
    brokerage       NUMERIC(14,4) DEFAULT 0,
    stt             NUMERIC(14,4) DEFAULT 0,
    exchange_charges NUMERIC(14,4) DEFAULT 0,
    gst             NUMERIC(14,4) DEFAULT 0,
    sebi_fee        NUMERIC(14,4) DEFAULT 0,
    stamp_duty      NUMERIC(14,4) DEFAULT 0,
    total_charges   NUMERIC(14,4) DEFAULT 0,
    net_value       NUMERIC(14,4) DEFAULT 0,
    fill_source     VARCHAR(10) DEFAULT 'LIVE',  -- PAPER, LIVE, or BACKTEST
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_trade_log_symbol ON trade_log(symbol);
CREATE INDEX IF NOT EXISTS idx_trade_log_timestamp ON trade_log(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_trade_log_strategy ON trade_log(strategy_id);
CREATE INDEX IF NOT EXISTS idx_trade_log_status ON trade_log(status);

CREATE TABLE IF NOT EXISTS margin_snapshot (
    id              BIGSERIAL PRIMARY KEY,
    timestamp       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    broker          VARCHAR(32) NOT NULL,
    total_available NUMERIC(14,2) NOT NULL,
    total_used      NUMERIC(14,2) NOT NULL,
    utilization_pct NUMERIC(5,2),
    by_strategy     JSONB,
    by_segment      JSONB
);

CREATE INDEX IF NOT EXISTS idx_margin_snapshot_ts ON margin_snapshot(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_margin_snapshot_broker ON margin_snapshot(broker);

-- =============================================================================
-- Result tables: backtest, walk-forward, paper trading, monte carlo,
-- risk snapshots, performance reports, options cache (from migration 003)
-- =============================================================================

CREATE TABLE IF NOT EXISTS backtest_results (
    id              SERIAL PRIMARY KEY,
    result_uid      VARCHAR(128) NOT NULL UNIQUE,
    strategy_name   VARCHAR(128) NOT NULL DEFAULT '',
    config          JSONB NOT NULL DEFAULT '{}',
    metrics         JSONB NOT NULL DEFAULT '{}',
    equity_curve    JSONB NOT NULL DEFAULT '[]',
    trades          JSONB NOT NULL DEFAULT '[]',
    status          VARCHAR(32) NOT NULL DEFAULT 'pending',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_backtest_results_uid ON backtest_results(result_uid);
CREATE INDEX IF NOT EXISTS idx_backtest_results_created ON backtest_results(created_at DESC);

CREATE TABLE IF NOT EXISTS walk_forward_results (
    id                  SERIAL PRIMARY KEY,
    result_uid          VARCHAR(128) NOT NULL UNIQUE,
    strategy_name       VARCHAR(128) NOT NULL DEFAULT '',
    config              JSONB NOT NULL DEFAULT '{}',
    windows             JSONB NOT NULL DEFAULT '[]',
    aggregated_metrics  JSONB NOT NULL DEFAULT '{}',
    status              VARCHAR(32) NOT NULL DEFAULT 'pending',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_wf_results_uid ON walk_forward_results(result_uid);
CREATE INDEX IF NOT EXISTS idx_wf_results_created ON walk_forward_results(created_at DESC);

CREATE TABLE IF NOT EXISTS paper_trading_sessions (
    id              SERIAL PRIMARY KEY,
    session_uid     VARCHAR(128) NOT NULL UNIQUE,
    strategy_name   VARCHAR(128) NOT NULL DEFAULT '',
    symbols         JSONB NOT NULL DEFAULT '[]',
    status          VARCHAR(32) NOT NULL DEFAULT 'created',
    portfolio       JSONB NOT NULL DEFAULT '{}',
    initial_capital DOUBLE PRECISION NOT NULL DEFAULT 1000000.0,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    stopped_at      TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_paper_session_uid ON paper_trading_sessions(session_uid);
CREATE INDEX IF NOT EXISTS idx_paper_session_status ON paper_trading_sessions(status);

CREATE TABLE IF NOT EXISTS monte_carlo_results (
    id              SERIAL PRIMARY KEY,
    result_uid      VARCHAR(128) NOT NULL UNIQUE,
    backtest_id     INTEGER REFERENCES backtest_results(id) ON DELETE SET NULL,
    config          JSONB NOT NULL DEFAULT '{}',
    result          JSONB NOT NULL DEFAULT '{}',
    status          VARCHAR(32) NOT NULL DEFAULT 'pending',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_mc_results_uid ON monte_carlo_results(result_uid);
CREATE INDEX IF NOT EXISTS idx_mc_results_created ON monte_carlo_results(created_at DESC);

CREATE TABLE IF NOT EXISTS risk_snapshots (
    id              SERIAL PRIMARY KEY,
    snapshot_uid    VARCHAR(128) NOT NULL UNIQUE,
    timestamp       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    var_result      JSONB NOT NULL DEFAULT '{}',
    stress_result   JSONB NOT NULL DEFAULT '{}',
    concentration   JSONB NOT NULL DEFAULT '{}',
    correlations    JSONB NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_risk_snap_ts ON risk_snapshots(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_risk_snap_uid ON risk_snapshots(snapshot_uid);

CREATE TABLE IF NOT EXISTS performance_reports (
    id              SERIAL PRIMARY KEY,
    report_uid      VARCHAR(128) NOT NULL UNIQUE,
    period          VARCHAR(32) NOT NULL DEFAULT '',
    attribution     JSONB NOT NULL DEFAULT '{}',
    monthly         JSONB NOT NULL DEFAULT '{}',
    by_strategy     JSONB NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_perf_report_uid ON performance_reports(report_uid);
CREATE INDEX IF NOT EXISTS idx_perf_report_created ON performance_reports(created_at DESC);

CREATE TABLE IF NOT EXISTS options_chain_cache (
    id              SERIAL PRIMARY KEY,
    symbol          VARCHAR(32) NOT NULL,
    expiry          DATE NOT NULL,
    chain_data      JSONB NOT NULL DEFAULT '{}',
    fetched_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_options_cache_sym_exp ON options_chain_cache(symbol, expiry);
CREATE INDEX IF NOT EXISTS idx_options_cache_fetched ON options_chain_cache(fetched_at DESC);

-- =============================================================================
-- Event Sourcing Projections: order_state_log + historical_pnl (from migration 011)
-- =============================================================================

CREATE TABLE IF NOT EXISTS order_state_log (
    id          BIGSERIAL PRIMARY KEY,
    order_id    VARCHAR(128) NOT NULL,
    from_state  VARCHAR(32) NOT NULL,
    to_state    VARCHAR(32) NOT NULL,
    reason      TEXT DEFAULT '',
    user_id     INTEGER,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_order_state_log_order
    ON order_state_log (order_id, created_at DESC);

CREATE TABLE IF NOT EXISTS historical_pnl (
    time             TIMESTAMPTZ NOT NULL,
    user_id          VARCHAR(100) NOT NULL,
    symbol           VARCHAR(100) NOT NULL,
    realized_pnl     DOUBLE PRECISION NOT NULL DEFAULT 0,
    entry_price      DOUBLE PRECISION NOT NULL DEFAULT 0,
    exit_price       DOUBLE PRECISION NOT NULL DEFAULT 0,
    holding_seconds  DOUBLE PRECISION NOT NULL DEFAULT 0
);

SELECT create_hypertable(
    'historical_pnl',
    'time',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_historical_pnl_user_time
    ON historical_pnl (user_id, time DESC);

CREATE INDEX IF NOT EXISTS idx_historical_pnl_symbol
    ON historical_pnl (symbol, time DESC);

-- =============================================================================
-- Schema: ml_features (autonomous pipeline tables)
-- =============================================================================

CREATE TABLE IF NOT EXISTS ml_features.download_log (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    symbol TEXT NOT NULL,
    source VARCHAR(20) NOT NULL DEFAULT 'unknown',
    interval TEXT NOT NULL DEFAULT '1m',
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    candles_inserted INTEGER DEFAULT 0,
    gaps_detected INTEGER DEFAULT 0,
    validation_errors INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    error_message TEXT,
    started_at TIMESTAMPTZ DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    UNIQUE(symbol, interval, start_date, end_date)
);

CREATE TABLE IF NOT EXISTS ml_features.labels (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    symbol TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    label INTEGER NOT NULL,
    barrier_hit TEXT NOT NULL,
    return_pct DOUBLE PRECISION,
    holding_bars INTEGER,
    volatility DOUBLE PRECISION,
    config_json JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(symbol, timestamp)
);

CREATE TABLE IF NOT EXISTS ml_features.models (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    symbol TEXT NOT NULL,
    model_type TEXT NOT NULL,
    model_version TEXT NOT NULL UNIQUE,
    cv_log_loss DOUBLE PRECISION,
    cv_brier_score DOUBLE PRECISION,
    cv_accuracy DOUBLE PRECISION,
    feature_importance JSONB,
    hyperparams JSONB,
    train_samples INTEGER,
    train_start TIMESTAMPTZ,
    train_end TIMESTAMPTZ,
    training_time_sec DOUBLE PRECISION,
    status TEXT DEFAULT 'active',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ml_features.learning_log (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date DATE NOT NULL UNIQUE,
    accuracy DOUBLE PRECISION,
    profit_factor DOUBLE PRECISION,
    sharpe_estimate DOUBLE PRECISION,
    total_trades INTEGER,
    winning_trades INTEGER,
    model_degraded BOOLEAN DEFAULT FALSE,
    retrain_triggered BOOLEAN DEFAULT FALSE,
    insights JSONB,
    adjustments JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ML prediction audit: persistent record of every prediction vs actual outcome.
-- Enables: accuracy tracking, model drift analysis, regime-specific evaluation,
-- and correct champion/challenger promotion (replaces in-memory AccuracyTracker).
CREATE TABLE IF NOT EXISTS ml_features.prediction_audit (
    ts TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    model_type VARCHAR(50) NOT NULL,
    prediction FLOAT NOT NULL,          -- predicted score/direction
    actual_direction FLOAT,             -- actual price move direction (+/-)
    actual_pnl FLOAT,                   -- realized P&L (from fills, not heuristic)
    confidence FLOAT,                   -- signal confidence at prediction time
    regime VARCHAR(20),                 -- market regime at prediction time
    strategy_id VARCHAR(100),
    correct BOOLEAN,                    -- prediction sign matched actual direction
    PRIMARY KEY (ts, symbol, model_type)
);

SELECT create_hypertable(
    'ml_features.prediction_audit', 'ts',
    chunk_time_interval => INTERVAL '7 days',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_prediction_audit_symbol
    ON ml_features.prediction_audit (symbol, ts DESC);

-- Prediction audit: keep 2 years for ML accuracy analysis across market cycles.
SELECT add_retention_policy(
    'ml_features.prediction_audit',
    INTERVAL '730 days',
    if_not_exists => TRUE
);

-- =============================================================================
-- Sprint 7: Persistence tables for audit trail + portfolio snapshots
-- =============================================================================

-- Signal audit log: every signal generated by strategy engine, with full
-- decision context (confidence, ML score, regime, penalties applied).
-- Enables: SEBI audit trail, forensic debugging, signal→order traceability.
CREATE TABLE IF NOT EXISTS analytics.signals_log (
    ts TIMESTAMPTZ NOT NULL,
    strategy_id VARCHAR(100) NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    signal_type VARCHAR(20),              -- long, short, exit
    confidence FLOAT,
    ml_score FLOAT,
    regime VARCHAR(20),
    combined_penalty FLOAT,
    order_generated BOOLEAN DEFAULT FALSE,
    order_id VARCHAR(100),
    reject_reason VARCHAR(100),           -- ml_safety, cooldown, l1_alpha, etc.
    decision_context JSONB,
    PRIMARY KEY (ts, strategy_id, symbol)
);

SELECT create_hypertable(
    'analytics.signals_log', 'ts',
    chunk_time_interval => INTERVAL '7 days',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_signals_log_strategy
    ON analytics.signals_log (strategy_id, ts DESC);

-- signals_log: NO retention policy — SEBI requires indefinite algo trading audit trail.
-- Compression (configured above) handles storage: ~90% reduction after 7 days.

-- Regime transition log: market regime changes with detection metadata.
-- Enables: attribution analysis, regime-aware performance review.
CREATE TABLE IF NOT EXISTS market_data.regime_log (
    ts TIMESTAMPTZ NOT NULL,
    regime VARCHAR(20) NOT NULL,          -- normal, high_vol, trending_up, etc.
    confidence FLOAT,
    hurst_exponent FLOAT,
    transition_from VARCHAR(20),
    symbol VARCHAR(50) DEFAULT 'NSE:NIFTY50',
    PRIMARY KEY (ts, symbol)
);

SELECT create_hypertable(
    'market_data.regime_log', 'ts',
    chunk_time_interval => INTERVAL '1 month',
    if_not_exists => TRUE
);

-- Daily portfolio snapshots: end-of-day portfolio state for recovery and analysis.
-- Written by worker task at 15:45 IST (after EOD squareoff).
CREATE TABLE IF NOT EXISTS analytics.daily_snapshots (
    date DATE NOT NULL,
    portfolio_value DECIMAL(15, 2),
    realized_pnl DECIMAL(15, 2),
    unrealized_pnl DECIMAL(15, 2),
    total_trades INTEGER DEFAULT 0,
    active_strategies INTEGER DEFAULT 0,
    positions JSONB,                      -- [{symbol, qty, avg_price, ltp, pnl}]
    strategy_metrics JSONB,               -- [{strategy_id, pnl, win_rate, trades}]
    risk_metrics JSONB,                   -- {var, max_dd, otr, margin_used}
    regime VARCHAR(20),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (date)
);

-- Pipeline task execution status: tracks Celery task outcomes for operational dashboards.
-- Written by worker signal handlers; read by /system/pipeline-status endpoint.
CREATE TABLE IF NOT EXISTS public.pipeline_status (
    id BIGINT GENERATED ALWAYS AS IDENTITY,
    task_name VARCHAR(100) NOT NULL,
    task_id VARCHAR(200),
    status VARCHAR(20) NOT NULL,          -- started, completed, failed, revoked
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    duration_ms INTEGER,
    error_message TEXT,
    result_summary JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pipeline_status_date
    ON public.pipeline_status (started_at DESC);

-- =============================================================================

-- Autonomous lifecycle management — immutable audit trail
CREATE TABLE IF NOT EXISTS autonomous_transitions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    manager TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    from_state TEXT NOT NULL,
    to_state TEXT NOT NULL,
    trigger TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    actor TEXT NOT NULL DEFAULT '',
    metrics_snapshot JSONB,
    guards_evaluated TEXT[],
    guards_passed TEXT[],
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_autonomous_transitions_time
    ON autonomous_transitions (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_autonomous_transitions_manager
    ON autonomous_transitions (manager, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_autonomous_transitions_entity
    ON autonomous_transitions (manager, entity_id, timestamp DESC);
