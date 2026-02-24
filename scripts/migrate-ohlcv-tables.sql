-- Migration: Add OHLCV higher-timeframe tables to existing DB
-- Run this against chetak-vault if the DB was created before this commit.
-- For new Docker volumes, init.sql handles this automatically.
--
-- Usage:
--   docker exec -i chetak-vault psql -U chetak -d chetak < scripts/migrate-ohlcv-tables.sql

-- OHLCV 5-minute candles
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

-- OHLCV 15-minute candles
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

-- OHLCV 1-hour candles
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

-- OHLCV daily candles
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

\echo 'Migration complete: ohlcv_5m, ohlcv_15m, ohlcv_1h, ohlcv_daily created'
