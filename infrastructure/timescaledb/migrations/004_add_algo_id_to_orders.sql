-- Add algo_id column to orders table for SEBI compliance audits
-- Links every order to a specific approved algorithm

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM information_schema.columns
        WHERE table_name = 'orders'
        AND column_name = 'algo_id'
    ) THEN
        ALTER TABLE orders ADD COLUMN algo_id VARCHAR(100);
        
        -- Create index for compliance reports
        CREATE INDEX idx_orders_algo_id ON orders(algo_id);
        
        -- Add foreign key constraint (optional but recommended for data integrity)
        -- We make it deferred to allow flexibility during high-load inserts if needed, 
        -- but strictly enforcing it is better for compliance.
        ALTER TABLE orders 
        ADD CONSTRAINT fk_orders_algo_id 
        FOREIGN KEY (algo_id) 
        REFERENCES algo_registry(algo_id);
    END IF;
END $$;
