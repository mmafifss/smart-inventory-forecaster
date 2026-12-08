-- [P3-DB-01] Phase 3 Master Data & Dynamic Settings

CREATE TABLE IF NOT EXISTS categories (
  category_id  SERIAL PRIMARY KEY,
  code         VARCHAR(20)  UNIQUE NOT NULL,
  name         VARCHAR(100) UNIQUE NOT NULL,
  description  TEXT,
  is_active    BOOLEAN NOT NULL DEFAULT TRUE,
  created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Backfill categories from existing products so existing data remains valid
INSERT INTO categories (code, name)
SELECT DISTINCT
  UPPER(SUBSTRING(REGEXP_REPLACE(category, '[^A-Za-z0-9]', '', 'g') FROM 1 FOR 6)),
  category
FROM products
ON CONFLICT (name) DO NOTHING;

ALTER TABLE products
  ADD COLUMN IF NOT EXISTS category_id INTEGER REFERENCES categories(category_id) ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS is_active   BOOLEAN NOT NULL DEFAULT TRUE;

UPDATE products p
SET category_id = c.category_id
FROM categories c
WHERE p.category = c.name AND p.category_id IS NULL;

CREATE INDEX IF NOT EXISTS idx_products_active ON products(is_active);

CREATE TABLE IF NOT EXISTS app_settings (
  setting_key  VARCHAR(100) PRIMARY KEY,
  value_json   JSONB NOT NULL,
  category     VARCHAR(50) NOT NULL,
  description  TEXT,
  updated_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Seed default settings (idempotent; env vars remain the fallback if a key is absent)
INSERT INTO app_settings (setting_key, value_json, category, description) VALUES
  ('currency_code',              '"USD"',    'general',      'Display currency code (e.g. USD, IDR, EUR)'),
  ('default_locale',             '"en"',     'general',      'Default UI language (en | id)'),
  ('abc_a_cutoff',               '0.80',     'segmentation', 'Cumulative revenue share cutoff for Class A'),
  ('abc_b_cutoff',               '0.95',     'segmentation', 'Cumulative revenue share cutoff for Class B'),
  ('xyz_x_max',                  '0.50',     'segmentation', 'Max CV for Class X (stable demand)'),
  ('xyz_y_max',                  '1.00',     'segmentation', 'Max CV for Class Y (seasonal/variable demand)'),
  ('class_z_a',                  '1.96',     'inventory',    'Default service-level Z-score for Class A'),
  ('class_z_b',                  '1.65',     'inventory',    'Default service-level Z-score for Class B'),
  ('class_z_c',                  '1.28',     'inventory',    'Default service-level Z-score for Class C'),
  ('review_cycle_days',          '14',       'inventory',    'Replenishment review cycle in days'),
  ('enable_censored_correction', 'true',     'features',     'Impute stockout-censored demand days'),
  ('enable_lt_variability',      'true',     'features',     'Include supplier lead-time variability in SS'),
  ('enable_po_table',            'true',     'features',     'Derive on-order quantity from OPEN POs'),
  ('order_policy',               '"EOQ"',    'features',     'Active order sizing policy (COVERAGE | EOQ)')
ON CONFLICT (setting_key) DO NOTHING;
