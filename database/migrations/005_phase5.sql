-- [P5-DB-01] Phase 5: Promo & Holiday Calendar, Scheduler Settings, and Trigger Source

CREATE TABLE IF NOT EXISTS promo_events (
  event_id    SERIAL PRIMARY KEY,
  name        VARCHAR(150) NOT NULL,
  event_type  VARCHAR(16)  NOT NULL CHECK (event_type IN ('PROMO', 'HOLIDAY')),
  scope_type  VARCHAR(16)  NOT NULL CHECK (scope_type IN ('ALL', 'CATEGORY', 'PRODUCT')),
  category_id INTEGER REFERENCES categories(category_id) ON DELETE CASCADE,
  product_id  INTEGER REFERENCES products(product_id) ON DELETE CASCADE,
  start_date  DATE         NOT NULL,
  end_date    DATE         NOT NULL,
  uplift_pct  NUMERIC(6,2) NOT NULL DEFAULT 0.0 CHECK (uplift_pct >= -50.0 AND uplift_pct <= 300.0),
  is_active   BOOLEAN      NOT NULL DEFAULT TRUE,
  created_at  TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CHECK (end_date >= start_date)
);
CREATE INDEX IF NOT EXISTS idx_promo_events_dates ON promo_events(start_date, end_date) WHERE is_active = TRUE;

ALTER TABLE pipeline_runs
  ADD COLUMN IF NOT EXISTS trigger_source VARCHAR(16) NOT NULL DEFAULT 'MANUAL';

INSERT INTO app_settings (setting_key, value_json, category, description) VALUES
  ('scheduler_enabled',        'false', 'features', 'Enable automated scheduled pipeline execution'),
  ('scheduler_interval_hours', '24',    'general',  'Hours between automated pipeline runs (1-168)'),
  ('scheduler_hour_utc',       '2',     'general',  'Preferred UTC hour (0-23) for daily runs')
ON CONFLICT (setting_key) DO NOTHING;

-- Seed 4 initial promo/holiday events idempotently
INSERT INTO promo_events (name, event_type, scope_type, category_id, product_id, start_date, end_date, uplift_pct)
SELECT 'Year-End Mega Sale', 'PROMO', 'ALL', NULL, NULL, DATE '2026-12-20', DATE '2026-12-31', 25.00
WHERE NOT EXISTS (SELECT 1 FROM promo_events WHERE name = 'Year-End Mega Sale');

INSERT INTO promo_events (name, event_type, scope_type, category_id, product_id, start_date, end_date, uplift_pct)
SELECT 'New Year National Holiday', 'HOLIDAY', 'ALL', NULL, NULL, DATE '2027-01-01', DATE '2027-01-02', -10.00
WHERE NOT EXISTS (SELECT 1 FROM promo_events WHERE name = 'New Year National Holiday');

INSERT INTO promo_events (name, event_type, scope_type, category_id, product_id, start_date, end_date, uplift_pct)
SELECT 'Electronics Flash Promo', 'PROMO', 'CATEGORY',
       (SELECT category_id FROM categories WHERE LOWER(name) = 'electronics' LIMIT 1),
       NULL, DATE '2026-12-12', DATE '2026-12-15', 35.00
WHERE NOT EXISTS (SELECT 1 FROM promo_events WHERE name = 'Electronics Flash Promo')
  AND EXISTS (SELECT 1 FROM categories WHERE LOWER(name) = 'electronics');

INSERT INTO promo_events (name, event_type, scope_type, category_id, product_id, start_date, end_date, uplift_pct)
SELECT 'FMCG Holiday Bundle', 'PROMO', 'CATEGORY',
       (SELECT category_id FROM categories WHERE LOWER(name) = 'fmcg' LIMIT 1),
       NULL, DATE '2026-12-24', DATE '2027-01-05', 20.00
WHERE NOT EXISTS (SELECT 1 FROM promo_events WHERE name = 'FMCG Holiday Bundle')
  AND EXISTS (SELECT 1 FROM categories WHERE LOWER(name) = 'fmcg');
