-- [P4-DB-01] Phase 4 Suppliers, Users/RBAC, Audit Logs & Alerts

CREATE TABLE IF NOT EXISTS suppliers (
  supplier_id   SERIAL PRIMARY KEY,
  supplier_code VARCHAR(30)  UNIQUE NOT NULL,
  supplier_name VARCHAR(150) NOT NULL,
  contact_email VARCHAR(150),
  contact_phone VARCHAR(50),
  default_lead_time_days INTEGER NOT NULL DEFAULT 7 CHECK (default_lead_time_days BETWEEN 1 AND 45),
  is_active     BOOLEAN NOT NULL DEFAULT TRUE,
  created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO suppliers (supplier_code, supplier_name, contact_email, default_lead_time_days) VALUES
  ('SUP-ELC', 'Apex Electronics Supply Co.',   'orders@apex-elc.example',   12),
  ('SUP-FMC', 'FreshLine FMCG Distributors',   'supply@freshline.example',   7),
  ('SUP-CNS', 'MetroPack Consumables Ltd.',    'sales@metropack.example',    9),
  ('SUP-HLC', 'MedCore Healthcare Logistics',  'fulfillment@medcore.example', 10)
ON CONFLICT (supplier_code) DO NOTHING;

ALTER TABLE products
  ADD COLUMN IF NOT EXISTS supplier_id INTEGER REFERENCES suppliers(supplier_id) ON DELETE SET NULL;

UPDATE products p
SET supplier_id = s.supplier_id
FROM suppliers s
WHERE p.supplier_id IS NULL
  AND (
    (p.category = 'Electronics'  AND s.supplier_code = 'SUP-ELC') OR
    (p.category = 'FMCG'         AND s.supplier_code = 'SUP-FMC') OR
    (p.category = 'Consumables'  AND s.supplier_code = 'SUP-CNS') OR
    (p.category = 'Healthcare'   AND s.supplier_code = 'SUP-HLC')
  );

ALTER TABLE purchase_orders
  ADD COLUMN IF NOT EXISTS supplier_id INTEGER REFERENCES suppliers(supplier_id) ON DELETE SET NULL;

UPDATE purchase_orders po
SET supplier_id = p.supplier_id
FROM products p
WHERE po.product_id = p.product_id AND po.supplier_id IS NULL;

CREATE INDEX IF NOT EXISTS idx_products_supplier ON products(supplier_id);
CREATE INDEX IF NOT EXISTS idx_po_supplier ON purchase_orders(supplier_id);

CREATE TABLE IF NOT EXISTS users (
  user_id       SERIAL PRIMARY KEY,
  username      VARCHAR(64)  UNIQUE NOT NULL,
  full_name     VARCHAR(120) NOT NULL,
  password_hash TEXT         NOT NULL,
  role          VARCHAR(16)  NOT NULL CHECK (role IN ('ADMIN','BUYER','VIEWER')),
  is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
  created_at    TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_logs (
  audit_id       SERIAL PRIMARY KEY,
  actor_username VARCHAR(64)  NOT NULL,
  actor_role     VARCHAR(16)  NOT NULL,
  action         VARCHAR(64)  NOT NULL,
  entity_type    VARCHAR(64)  NOT NULL,
  entity_id      VARCHAR(64),
  payload_json   JSONB,
  created_at     TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_entity  ON audit_logs(entity_type, action);

CREATE TABLE IF NOT EXISTS alerts (
  alert_id        SERIAL PRIMARY KEY,
  alert_type      VARCHAR(32)  NOT NULL CHECK (alert_type IN ('CRITICAL_STOCKOUT','LONG_STOCKOUT','OVERDUE_PO')),
  severity        VARCHAR(16)  NOT NULL CHECK (severity IN ('HIGH','MEDIUM')),
  dedupe_key      VARCHAR(128) UNIQUE NOT NULL,
  product_id      INTEGER REFERENCES products(product_id) ON DELETE CASCADE,
  po_id           INTEGER REFERENCES purchase_orders(po_id) ON DELETE CASCADE,
  title           VARCHAR(200) NOT NULL,
  message         TEXT         NOT NULL,
  is_read         BOOLEAN      NOT NULL DEFAULT FALSE,
  acknowledged_by VARCHAR(64),
  acknowledged_at TIMESTAMP,
  created_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_alerts_unread ON alerts(is_read, created_at DESC);

INSERT INTO app_settings (setting_key, value_json, category, description) VALUES
  ('alert_webhook_url', '""', 'general', 'Optional HTTP webhook URL for new CRITICAL/OVERDUE alerts')
ON CONFLICT (setting_key) DO NOTHING;
