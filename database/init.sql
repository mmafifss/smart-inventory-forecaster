-- [DB-01] SDIFE PostgreSQL Schema

CREATE TABLE products (
  product_id      SERIAL PRIMARY KEY,
  sku_code        VARCHAR(50)  UNIQUE NOT NULL,
  product_name    VARCHAR(255) NOT NULL,
  category        VARCHAR(100) NOT NULL,
  unit_cost       NUMERIC(12,2) NOT NULL CHECK (unit_cost >= 0),
  selling_price   NUMERIC(12,2) NOT NULL CHECK (selling_price >= 0),
  current_stock   INTEGER NOT NULL DEFAULT 0 CHECK (current_stock >= 0),
  on_order_qty    INTEGER NOT NULL DEFAULT 0 CHECK (on_order_qty >= 0),
  lead_time_days  INTEGER NOT NULL DEFAULT 7 CHECK (lead_time_days BETWEEN 1 AND 45),
  min_order_qty   INTEGER NOT NULL DEFAULT 1 CHECK (min_order_qty >= 1),
  created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_products_category ON products(category);

CREATE TABLE daily_sales (
  sale_id        SERIAL PRIMARY KEY,
  product_id     INTEGER NOT NULL REFERENCES products(product_id) ON DELETE CASCADE,
  sale_date      DATE NOT NULL,
  quantity_sold  INTEGER NOT NULL CHECK (quantity_sold >= 0),
  revenue        NUMERIC(14,2) NOT NULL CHECK (revenue >= 0),
  is_promo       BOOLEAN NOT NULL DEFAULT FALSE,
  UNIQUE (product_id, sale_date)
);
CREATE INDEX idx_daily_sales_product_date ON daily_sales(product_id, sale_date);

CREATE TABLE pipeline_runs (
  run_id           SERIAL PRIMARY KEY,
  status           VARCHAR(20) NOT NULL CHECK (status IN ('RUNNING','SUCCESS','FAILED')),
  started_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  finished_at      TIMESTAMP,
  as_of_date       DATE,
  skus_processed   INTEGER,
  skus_failed      INTEGER,
  avg_mape         NUMERIC(6,2),
  avg_wape         NUMERIC(6,2),
  duration_seconds NUMERIC(8,2),
  error_message    TEXT
);

CREATE TABLE inventory_analytics (
  product_id            INTEGER PRIMARY KEY REFERENCES products(product_id) ON DELETE CASCADE,
  abc_class             CHAR(1) CHECK (abc_class IN ('A','B','C')),
  xyz_class             CHAR(1) CHECK (xyz_class IN ('X','Y','Z')),
  total_revenue_90d     NUMERIC(14,2),
  cv_score              NUMERIC(8,4),            -- NULL if mu = 0 (class Z assigned)
  avg_daily_demand      NUMERIC(10,2),
  demand_std_dev        NUMERIC(10,2),
  demand_lead_time      NUMERIC(12,2),           -- D_L
  demand_60d            NUMERIC(12,2),           -- D_60
  safety_stock          INTEGER,
  reorder_point         INTEGER,
  recommended_order_qty INTEGER,
  days_until_stockout   INTEGER,                 -- NULL = no stockout within horizon
  risk_status           VARCHAR(20) CHECK (risk_status IN ('CRITICAL','WARNING','HEALTHY','OVERSTOCK')),
  model_used            VARCHAR(50),
  model_mape            NUMERIC(6,2),            -- holdout MAPE %
  model_wape            NUMERIC(6,2),            -- holdout WAPE %
  baseline_mape         NUMERIC(6,2),            -- naive seasonal (t-7) MAPE %
  low_confidence        BOOLEAN NOT NULL DEFAULT FALSE,
  as_of_date            DATE,
  run_id                INTEGER REFERENCES pipeline_runs(run_id),
  updated_at            TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_inv_risk ON inventory_analytics(risk_status);
CREATE INDEX idx_inv_abcxyz ON inventory_analytics(abc_class, xyz_class);

CREATE TABLE demand_forecasts (
  forecast_id   SERIAL PRIMARY KEY,
  product_id    INTEGER NOT NULL REFERENCES products(product_id) ON DELETE CASCADE,
  forecast_date DATE NOT NULL,
  predicted_qty NUMERIC(10,2) NOT NULL,
  lower_bound   NUMERIC(10,2) NOT NULL,
  upper_bound   NUMERIC(10,2) NOT NULL,
  model_used    VARCHAR(50),
  generated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  run_id        INTEGER REFERENCES pipeline_runs(run_id),
  UNIQUE (product_id, forecast_date),
  CHECK (lower_bound <= predicted_qty AND predicted_qty <= upper_bound)
);
