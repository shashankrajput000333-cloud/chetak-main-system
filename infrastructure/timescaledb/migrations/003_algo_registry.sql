-- Algo Registry Table for SEBI Compliance
-- Tracks all algorithms and their exchange approval status

CREATE TABLE IF NOT EXISTS algo_registry (
    algo_id VARCHAR(100) PRIMARY KEY,
    strategy_name VARCHAR(200) NOT NULL,
    version VARCHAR(50) NOT NULL,
    description TEXT,
    
    -- Approval Status
    approval_status VARCHAR(20) NOT NULL DEFAULT 'PENDING', -- PENDING, APPROVED, REJECTED, SUSPENDED
    exchange_approval_ref VARCHAR(100), -- Exchange approval reference number
    approved_at TIMESTAMPTZ,
    approved_by VARCHAR(100), -- User who recorded the approval
    
    -- Risk Limits (Specific to this algo)
    max_order_value NUMERIC(20, 2),
    max_open_positions INTEGER,
    
    -- Audit
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    created_by VARCHAR(100)
);

-- Index for fast lookups during order validation
CREATE INDEX idx_algo_registry_status ON algo_registry(approval_status);
CREATE INDEX idx_algo_registry_strategy ON algo_registry(strategy_name);

-- Trigger to update updated_at
CREATE OR REPLACE FUNCTION update_algo_registry_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_algo_registry_updated_at
BEFORE UPDATE ON algo_registry
FOR EACH ROW
EXECUTE FUNCTION update_algo_registry_updated_at();

-- Add default LEGACY algo for backward compatibility (optional, but good for transition)
INSERT INTO algo_registry (algo_id, strategy_name, version, approval_status, description, created_by)
VALUES ('LEGACY_MANUAL', 'Manual Trading', '1.0', 'APPROVED', 'Manual trading via UI', 'system')
ON CONFLICT (algo_id) DO NOTHING;
