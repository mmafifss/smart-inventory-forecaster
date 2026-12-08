-- [P6-DB-01] Multi-Warehouse, Stock Transfers, and FEFO Batch Expiry

CREATE TABLE IF NOT EXISTS warehouses (
  warehouse_id SERIAL PRIMARY KEY,
  code         VARCHAR(20)  UNIQUE NOT NULL,
  name         VARCHAR(120) NOT NULL,
  region       VARCHAR(80),
  is_default   BOOLEAN      NOT NULL DEFAULT FALSE,
  is_active    BOOLEAN      NOT NULL DEFAULT TRUE,
  created_at   TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO warehouses (code, name, region, is_default) VALUES
  ('WH-CTR', 'Central Distribution Center', 'Central', TRUE),
  ('WH-WST', 'West Regional Hub',           'West',    FALSE),
  ('WH-EST', 'East Regional Hub',           'East',    FALSE)
ON CONFLICT (code) DO NOTHING;

CREATE TABLE IF NOT EXISTS warehouse_stock (
  warehouse_id    INTEGER   NOT NULL REFERENCES warehouses(warehouse_id) ON DELETE CASCADE,
  product_id      INTEGER   NOT NULL REFERENCES products(product_id)     ON DELETE CASCADE,
  quantity        INTEGER   NOT NULL DEFAULT 0 CHECK (quantity >= 0),
  local_min_stock INTEGER   NOT NULL DEFAULT 0 CHECK (local_min_stock >= 0),
  updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (warehouse_id, product_id)
);
CREATE INDEX IF NOT EXISTS idx_wh_stock_product ON warehouse_stock(product_id);

-- Backfill warehouse_stock from products.current_stock (55pct CTR, 25pct WST, remainder EST)
INSERT INTO warehouse_stock (warehouse_id, product_id, quantity, local_min_stock)
SELECT
  w.warehouse_id,
  p.product_id,
  CASE w.code
    WHEN 'WH-CTR' THEN FLOOR(p.current_stock * 0.55)::INTEGER
    WHEN 'WH-WST' THEN FLOOR(p.current_stock * 0.25)::INTEGER
    ELSE GREATEST(0, p.current_stock - FLOOR(p.current_stock * 0.55)::INTEGER - FLOOR(p.current_stock * 0.25)::INTEGER)
  END AS quantity,
  0
FROM products p
CROSS JOIN warehouses w
WHERE w.code IN ('WH-CTR', 'WH-WST', 'WH-EST')
  AND NOT EXISTS (
    SELECT 1 FROM warehouse_stock ws WHERE ws.product_id = p.product_id
  )
ON CONFLICT (warehouse_id, product_id) DO NOTHING;

CREATE TABLE IF NOT EXISTS stock_transfers (
  transfer_id       SERIAL PRIMARY KEY,
  product_id        INTEGER     NOT NULL REFERENCES products(product_id)    ON DELETE CASCADE,
  from_warehouse_id INTEGER     NOT NULL REFERENCES warehouses(warehouse_id),
  to_warehouse_id   INTEGER     NOT NULL REFERENCES warehouses(warehouse_id),
  quantity          INTEGER     NOT NULL CHECK (quantity > 0),
  status            VARCHAR(16) NOT NULL DEFAULT 'REQUESTED'
                    CHECK (status IN ('REQUESTED', 'IN_TRANSIT', 'COMPLETED', 'CANCELLED')),
  notes             TEXT,
  requested_by      VARCHAR(64),
  completed_at      TIMESTAMP,
  created_at        TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CHECK (from_warehouse_id <> to_warehouse_id)
);
CREATE INDEX IF NOT EXISTS idx_transfers_status ON stock_transfers(status, created_at DESC);

CREATE TABLE IF NOT EXISTS inventory_batches (
  batch_id      SERIAL PRIMARY KEY,
  product_id    INTEGER     NOT NULL REFERENCES products(product_id)   ON DELETE CASCADE,
  warehouse_id  INTEGER     NOT NULL REFERENCES warehouses(warehouse_id) ON DELETE CASCADE,
  lot_code      VARCHAR(64) NOT NULL,
  quantity      INTEGER     NOT NULL CHECK (quantity >= 0),
  expiry_date   DATE        NOT NULL,
  received_date DATE        NOT NULL DEFAULT CURRENT_DATE,
  created_at    TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (product_id, warehouse_id, lot_code)
);
CREATE INDEX IF NOT EXISTS idx_batches_expiry ON inventory_batches(expiry_date ASC) WHERE quantity > 0;

-- Seed initial FEFO batches for active FMCG SKUs when inventory_batches is empty
INSERT INTO inventory_batches (product_id, warehouse_id, lot_code, quantity, expiry_date, received_date)
SELECT
  p.product_id,
  (SELECT warehouse_id FROM warehouses WHERE code = 'WH-CTR' LIMIT 1),
  'LOT-' || p.sku_code || '-A',
  GREATEST(1, LEAST(20, FLOOR(p.current_stock * 0.2)::INTEGER)),
  CURRENT_DATE + INTERVAL '14 days',
  CURRENT_DATE - INTERVAL '45 days'
FROM products p
WHERE p.is_active = TRUE
  AND LOWER(p.category) = 'fmcg'
  AND p.current_stock > 0
  AND NOT EXISTS (SELECT 1 FROM inventory_batches)
ON CONFLICT (product_id, warehouse_id, lot_code) DO NOTHING;

INSERT INTO inventory_batches (product_id, warehouse_id, lot_code, quantity, expiry_date, received_date)
SELECT
  p.product_id,
  (SELECT warehouse_id FROM warehouses WHERE code = 'WH-CTR' LIMIT 1),
  'LOT-' || p.sku_code || '-B',
  GREATEST(1, FLOOR(p.current_stock * 0.35)::INTEGER),
  CURRENT_DATE + INTERVAL '120 days',
  CURRENT_DATE - INTERVAL '10 days'
FROM products p
WHERE p.is_active = TRUE
  AND LOWER(p.category) = 'fmcg'
  AND p.current_stock > 5
  AND NOT EXISTS (SELECT 1 FROM inventory_batches WHERE lot_code = 'LOT-' || p.sku_code || '-B')
ON CONFLICT (product_id, warehouse_id, lot_code) DO NOTHING;

ALTER TABLE purchase_orders
  ADD COLUMN IF NOT EXISTS warehouse_id INTEGER REFERENCES warehouses(warehouse_id) ON DELETE SET NULL;

UPDATE purchase_orders
SET warehouse_id = (SELECT warehouse_id FROM warehouses WHERE is_default = TRUE LIMIT 1)
WHERE warehouse_id IS NULL;

ALTER TABLE alerts DROP CONSTRAINT IF EXISTS alerts_alert_type_check;
ALTER TABLE alerts ADD CONSTRAINT alerts_alert_type_check
  CHECK (alert_type IN ('CRITICAL_STOCKOUT', 'LONG_STOCKOUT', 'OVERDUE_PO', 'EXPIRING_SOON'));

INSERT INTO app_settings (setting_key, value_json, category, description) VALUES
  ('expiry_warning_days', '30', 'inventory', 'Days before expiry_date to flag batches as EXPIRING_SOON')
ON CONFLICT (setting_key) DO NOTHING;
