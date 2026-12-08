-- [P2-DB-01] Phase 2 idempotent schema migration

ALTER TABLE products
  ADD COLUMN IF NOT EXISTS ordering_cost     NUMERIC(12,2) NOT NULL DEFAULT 25   CHECK (ordering_cost >= 0),
  ADD COLUMN IF NOT EXISTS holding_cost_rate NUMERIC(5,4)  NOT NULL DEFAULT 0.20 CHECK (holding_cost_rate BETWEEN 0 AND 1),
  ADD COLUMN IF NOT EXISTS order_multiple    INTEGER       NOT NULL DEFAULT 1    CHECK (order_multiple >= 1);

CREATE TABLE IF NOT EXISTS inventory_snapshots (
  product_id    INTEGER NOT NULL REFERENCES products(product_id) ON DELETE CASCADE,
  snapshot_date DATE    NOT NULL,
  end_stock     INTEGER NOT NULL CHECK (end_stock >= 0),
  PRIMARY KEY (product_id, snapshot_date)
);

CREATE TABLE IF NOT EXISTS purchase_orders (
  po_id                 SERIAL PRIMARY KEY,
  product_id            INTEGER NOT NULL REFERENCES products(product_id) ON DELETE CASCADE,
  order_date            DATE    NOT NULL,
  expected_date         DATE    NOT NULL,
  received_date         DATE,
  quantity_ordered      INTEGER NOT NULL CHECK (quantity_ordered > 0),
  quantity_received     INTEGER NOT NULL DEFAULT 0 CHECK (quantity_received >= 0),
  unit_cost             NUMERIC(12,2) NOT NULL CHECK (unit_cost >= 0),
  status                VARCHAR(12) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','RECEIVED','CANCELLED')),
  actual_lead_time_days INTEGER GENERATED ALWAYS AS (received_date - order_date) STORED,
  created_at            TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CHECK (received_date IS NULL OR received_date >= order_date),
  CHECK ((status = 'RECEIVED') = (received_date IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS idx_po_product_status ON purchase_orders(product_id, status);

-- Open on-order quantity per SKU (used when ENABLE_PO_TABLE=true)
CREATE OR REPLACE VIEW v_on_order AS
  SELECT product_id, SUM(quantity_ordered - quantity_received)::INTEGER AS on_order_qty
  FROM purchase_orders WHERE status = 'OPEN' GROUP BY product_id;

ALTER TABLE inventory_analytics
  ADD COLUMN IF NOT EXISTS lead_time_mean        NUMERIC(8,2),
  ADD COLUMN IF NOT EXISTS lead_time_std         NUMERIC(8,2),
  ADD COLUMN IF NOT EXISTS lead_time_obs         INTEGER,
  ADD COLUMN IF NOT EXISTS ss_method             VARCHAR(10),
  ADD COLUMN IF NOT EXISTS eoq                   INTEGER,
  ADD COLUMN IF NOT EXISTS order_policy          VARCHAR(10),
  ADD COLUMN IF NOT EXISTS order_cycle_days      NUMERIC(8,1),
  ADD COLUMN IF NOT EXISTS annual_cost_policy    NUMERIC(14,2),
  ADD COLUMN IF NOT EXISTS annual_cost_baseline  NUMERIC(14,2),
  ADD COLUMN IF NOT EXISTS censored_days_90d     INTEGER,
  ADD COLUMN IF NOT EXISTS censored_pct_90d      NUMERIC(5,2),
  ADD COLUMN IF NOT EXISTS lost_units_90d        NUMERIC(12,2),
  ADD COLUMN IF NOT EXISTS lost_revenue_90d      NUMERIC(14,2),
  ADD COLUMN IF NOT EXISTS demand_corrected      BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS long_stockout         BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS feature_flags JSONB;
