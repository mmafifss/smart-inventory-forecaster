-- [P7-DB-01] Multi-Supplier Sourcing, Price Breaks, and PO Approval Workflow

CREATE TABLE IF NOT EXISTS supplier_products (
  sp_id             SERIAL PRIMARY KEY,
  product_id        INTEGER       NOT NULL REFERENCES products(product_id)   ON DELETE CASCADE,
  supplier_id       INTEGER       NOT NULL REFERENCES suppliers(supplier_id) ON DELETE CASCADE,
  unit_cost         NUMERIC(12,2) NOT NULL CHECK (unit_cost >= 0),
  lead_time_days    INTEGER       NOT NULL DEFAULT 7 CHECK (lead_time_days >= 1 AND lead_time_days <= 45),
  min_order_qty     INTEGER       NOT NULL DEFAULT 1 CHECK (min_order_qty >= 1),
  is_primary        BOOLEAN       NOT NULL DEFAULT FALSE,
  price_breaks_json JSONB         NOT NULL DEFAULT '[]'::jsonb,
  is_active         BOOLEAN       NOT NULL DEFAULT TRUE,
  created_at        TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (product_id, supplier_id)
);
CREATE INDEX IF NOT EXISTS idx_sp_product ON supplier_products(product_id) WHERE is_active = TRUE;

-- Backfill primary supplier_products for active products
INSERT INTO supplier_products (
  product_id, supplier_id, unit_cost, lead_time_days, min_order_qty, is_primary, price_breaks_json
)
SELECT
  p.product_id,
  p.supplier_id,
  p.unit_cost,
  p.lead_time_days,
  p.min_order_qty,
  TRUE,
  '[{"min_qty": 100, "discount_pct": 5.0}, {"min_qty": 250, "discount_pct": 10.0}]'::jsonb
FROM products p
WHERE p.is_active = TRUE
  AND p.supplier_id IS NOT NULL
  AND NOT EXISTS (
    SELECT 1 FROM supplier_products sp WHERE sp.product_id = p.product_id AND sp.supplier_id = p.supplier_id
  )
ON CONFLICT (product_id, supplier_id) DO NOTHING;

-- Seed backup secondary supplier offers for up to 10 active products
INSERT INTO supplier_products (
  product_id, supplier_id, unit_cost, lead_time_days, min_order_qty, is_primary, price_breaks_json
)
SELECT
  p.product_id,
  s2.supplier_id,
  ROUND(p.unit_cost * 1.06, 2),
  GREATEST(1, p.lead_time_days - 1),
  p.min_order_qty,
  FALSE,
  '[{"min_qty": 150, "discount_pct": 8.0}]'::jsonb
FROM (
  SELECT product_id, supplier_id, unit_cost, lead_time_days, min_order_qty
  FROM products
  WHERE is_active = TRUE AND supplier_id IS NOT NULL
  ORDER BY product_id ASC
  LIMIT 10
) p
CROSS JOIN LATERAL (
  SELECT supplier_id
  FROM suppliers
  WHERE is_active = TRUE AND supplier_id <> p.supplier_id
  ORDER BY supplier_id ASC
  LIMIT 1
) s2
ON CONFLICT (product_id, supplier_id) DO NOTHING;

DROP VIEW IF EXISTS v_on_order;
ALTER TABLE purchase_orders ALTER COLUMN status TYPE VARCHAR(24);
CREATE OR REPLACE VIEW v_on_order AS
SELECT product_id, COALESCE(SUM(quantity_ordered - quantity_received), 0)::INTEGER AS on_order_qty
FROM purchase_orders
WHERE status = 'OPEN'
GROUP BY product_id;
ALTER TABLE purchase_orders DROP CONSTRAINT IF EXISTS purchase_orders_status_check;
ALTER TABLE purchase_orders ADD CONSTRAINT purchase_orders_status_check
  CHECK (status IN ('PENDING_APPROVAL', 'OPEN', 'RECEIVED', 'CANCELLED', 'REJECTED'));

ALTER TABLE purchase_orders
  ADD COLUMN IF NOT EXISTS approved_by      VARCHAR(64),
  ADD COLUMN IF NOT EXISTS approved_at      TIMESTAMP,
  ADD COLUMN IF NOT EXISTS rejection_reason TEXT;

INSERT INTO app_settings (setting_key, value_json, category, description) VALUES
  ('po_approval_threshold', '0', 'inventory', 'PO value above which ADMIN approval is required (0 = disabled)')
ON CONFLICT (setting_key) DO NOTHING;
