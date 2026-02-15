"""010 -- Extend historical data tables for full pipeline operation.

Fixes schema mismatches between application code and database:
1. Adds bid, ask, broker columns to historical_ticks (needed by historical_writer.py)
2. Adds ratio_numerator, ratio_denominator, applied columns to corporate_actions
   (needed by historical_data.py corporate action adjustment)
3. Adds UNIQUE index on ohlcv_1m (ts, symbol) to support ON CONFLICT upserts

Revision ID: 010
"""

revision = "010"
down_revision = "009"


UPGRADE_SQL = """
-- ---------------------------------------------------------------------------
-- 1. Extend historical_ticks with bid/ask/broker columns
-- ---------------------------------------------------------------------------
ALTER TABLE market_data.historical_ticks
    ADD COLUMN IF NOT EXISTS bid DOUBLE PRECISION DEFAULT 0,
    ADD COLUMN IF NOT EXISTS ask DOUBLE PRECISION DEFAULT 0,
    ADD COLUMN IF NOT EXISTS broker VARCHAR(50) DEFAULT '';

-- ---------------------------------------------------------------------------
-- 2. Extend corporate_actions with split ratio components + applied flag
-- ---------------------------------------------------------------------------
ALTER TABLE corporate_actions
    ADD COLUMN IF NOT EXISTS ratio_numerator DOUBLE PRECISION DEFAULT 1,
    ADD COLUMN IF NOT EXISTS ratio_denominator DOUBLE PRECISION DEFAULT 1,
    ADD COLUMN IF NOT EXISTS applied BOOLEAN DEFAULT FALSE;

-- Backfill: set ratio_numerator = ratio for existing rows so both representations agree
UPDATE corporate_actions
SET ratio_numerator = ratio,
    ratio_denominator = 1
WHERE ratio_numerator = 1 AND ratio != 1;

-- ---------------------------------------------------------------------------
-- 3. Add UNIQUE index on ohlcv_1m (ts, symbol) for UPSERT support
-- ---------------------------------------------------------------------------
CREATE UNIQUE INDEX IF NOT EXISTS idx_ohlcv_1m_ts_symbol
    ON market_data.ohlcv_1m (ts, symbol);
"""


DOWNGRADE_SQL = """
DROP INDEX IF EXISTS market_data.idx_ohlcv_1m_ts_symbol;
ALTER TABLE corporate_actions
    DROP COLUMN IF EXISTS ratio_numerator,
    DROP COLUMN IF EXISTS ratio_denominator,
    DROP COLUMN IF EXISTS applied;
ALTER TABLE market_data.historical_ticks
    DROP COLUMN IF EXISTS bid,
    DROP COLUMN IF EXISTS ask,
    DROP COLUMN IF EXISTS broker;
"""


def upgrade(conn) -> None:
    conn.execute(UPGRADE_SQL)


def downgrade(conn) -> None:
    conn.execute(DOWNGRADE_SQL)
