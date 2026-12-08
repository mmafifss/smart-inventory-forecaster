-- [P9-DB-01] Defensive Data Ingestion, Quarantine, Closures & Data Health Guardrails

CREATE TABLE IF NOT EXISTS import_profiles (
  id              SERIAL PRIMARY KEY,
  name            VARCHAR(120) NOT NULL UNIQUE,
  target_kind     VARCHAR(32)  NOT NULL CHECK (target_kind IN ('products', 'daily_sales')),
  column_mapping  JSONB        NOT NULL DEFAULT '{}'::jsonb,
  cleaning_rules  JSONB        NOT NULL DEFAULT '{}'::jsonb,
  created_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS import_batches (
  id                SERIAL PRIMARY KEY,
  source_name       VARCHAR(255) NOT NULL,
  target_kind       VARCHAR(32)  NOT NULL CHECK (target_kind IN ('products', 'daily_sales')),
  idempotency_key   VARCHAR(128) UNIQUE,
  profile_id        INTEGER      REFERENCES import_profiles(id) ON DELETE SET NULL,
  status            VARCHAR(32)  NOT NULL DEFAULT 'COMPLETED' CHECK (status IN ('COMPLETED', 'PARTIAL', 'FAILED')),
  total_rows        INTEGER      NOT NULL DEFAULT 0,
  clean_rows        INTEGER      NOT NULL DEFAULT 0,
  auto_fixed_rows   INTEGER      NOT NULL DEFAULT 0,
  quarantined_rows  INTEGER      NOT NULL DEFAULT 0,
  cleaning_summary  JSONB        NOT NULL DEFAULT '{}'::jsonb,
  actor_name        VARCHAR(64),
  created_at        TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS import_quarantine_rows (
  id             SERIAL PRIMARY KEY,
  batch_id       INTEGER     NOT NULL REFERENCES import_batches(id) ON DELETE CASCADE,
  row_number     INTEGER     NOT NULL,
  raw_payload    JSONB       NOT NULL,
  error_code     VARCHAR(64) NOT NULL,
  error_message  TEXT        NOT NULL,
  status         VARCHAR(16) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'RESOLVED', 'DISMISSED')),
  resolved_at    TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_quarantine_batch_status ON import_quarantine_rows(batch_id, status);

CREATE TABLE IF NOT EXISTS calendar_closures (
  id            SERIAL PRIMARY KEY,
  closure_date  DATE         NOT NULL,
  reason        VARCHAR(255) NOT NULL,
  warehouse_id  INTEGER      REFERENCES warehouses(warehouse_id) ON DELETE CASCADE,
  created_at    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_calendar_closure_date_wh
  ON calendar_closures (closure_date, COALESCE(warehouse_id, 0));

ALTER TABLE products
  ADD COLUMN IF NOT EXISTS data_status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE';
ALTER TABLE products DROP CONSTRAINT IF EXISTS products_data_status_check;
ALTER TABLE products ADD CONSTRAINT products_data_status_check
  CHECK (data_status IN ('ACTIVE', 'DRAFT'));

ALTER TABLE inventory_analytics
  ADD COLUMN IF NOT EXISTS data_quality_score INTEGER     NOT NULL DEFAULT 100,
  ADD COLUMN IF NOT EXISTS data_quality_tier  VARCHAR(16) NOT NULL DEFAULT 'HIGH',
  ADD COLUMN IF NOT EXISTS data_quality_flags JSONB       NOT NULL DEFAULT '[]'::jsonb;
