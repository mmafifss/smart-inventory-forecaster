# Smart Demand & Inventory Forecasting Engine (SDIFE)

An end-to-end, domain-agnostic demand forecasting and inventory optimization system combining time-series forecasting (`Holt-Winters` & `Croston-SBA`) with a FastAPI REST API, PostgreSQL persistence, and an interactive React + TypeScript dashboard.

## Business Value & Problem Statement

- **Prevent Stockouts:** Predict SKU-level demand 60 days ahead of supplier lead times and highlight `CRITICAL` / `WARNING` SKUs before revenue is lost.
- **Free Working Capital:** Identify `OVERSTOCK` and slow-moving SKUs via revenue-based ABC and volatility-based XYZ segmentation.
- **Automate Purchase Requisitions:** Compute Safety Stock, Reorder Point (ROP), and Recommended Order Quantity with an interactive What-If Lead-Time & Service-Level simulator and one-click CSV Purchase Order export.

## Architecture

```text
[Seed / Raw Sales & Inventory Data]
        │
        ▼
[PostgreSQL: products, daily_sales] ──► [analytics_engine (Python)]
                                           1. Preprocess (reindex, non-zero IQR cap)
                                           2. ABC-XYZ segmentation
                                           3. Forecast 60d (HW / Croston-SBA / SMA28) + MAPE/WAPE
                                           4. Safety stock, ROP, order qty, risk status
                                           ▼
[PostgreSQL: inventory_analytics, demand_forecasts, pipeline_runs]
        │
        ▼
[FastAPI backend]  ◄── imports analytics_engine.inventory_math (What-If simulator)
        │  REST/JSON
        ▼
[React dashboard (served by nginx, proxies /api → backend:8000)]
```

## Formulas & Methodology

All inventory formulas live in a single source of truth: `analytics_engine/inventory_math.py`.

### Preprocessing (`[AN-01]`)
- Continuous daily index from `max(first_sale_date, AS_OF_DATE - 364)` to `AS_OF_DATE` (`qty_raw`, missing dates = 0).
- IQR spike capping for model fitting only (`qty_capped`), computed over **non-zero days only**:
  - `cap = Q3 + 1.5 × (Q3 - Q1)`
  - `qty_capped = min(qty_raw, cap)` (skipped if `< 10` non-zero days or SKU in `SEASONAL_SKIP_CAP_SKUS`).

### Forecasting (`[AN-03]`)
- **SMA28:** used when history `< 56` days (`low_confidence = True`) or on Holt-Winters fallback.
- **Croston-SBA:** used when non-zero days in the last 90 days `< 28` ($\alpha = 0.1$):
  $$\text{rate} = \left(1 - \frac{\alpha}{2}\right)\frac{z}{p}$$
- **Holt-Winters:** additive damped-trend, weekly seasonality (`seasonal_periods = 7`) on `qty_capped`.
- **Validation (14-day holdout):**
  $$\text{MAPE} = 100 \times \text{mean}\left(\frac{|A - F|}{A + 1}\right), \quad \text{WAPE} = 100 \times \frac{\sum |A - F|}{\max(\sum A, 1)}$$

### Inventory Optimization (`[AN-04]`)
Let $\text{position} = \text{current\_stock} + \text{on\_order\_qty}$, $D_L = \sum_{t=1}^{L} \hat{y}_t$, $D_{L+14} = \sum_{t=1}^{L+14} \hat{y}_t$, $D_{60} = \sum_{t=1}^{60} \hat{y}_t$:

- **Safety Stock:** $\text{SS} = \lceil Z \cdot \sigma_{\text{daily}} \cdot \sqrt{L} \rceil$
- **Reorder Point:** $\text{ROP} = \lceil D_L + \text{SS} \rceil$
- **Order Cycle & Annual Cost (`[P2-AN-03]`):**
  - $D_{\text{annual}} = (D_{60}/60) \times 365$, $H = \text{holding\_cost\_rate} \times \text{unit\_cost}$, $S = \text{ordering\_cost}$
  - $\text{EOQ} = \lceil \sqrt{2 D_{\text{annual}} S / H} \rceil$ (when `ORDER_POLICY=EOQ`, capped at 60-day cover and rounded up to `order_multiple`)
  - $\text{Annual Cost}(Q) = \frac{D_{\text{annual}}}{Q} S + \left(\frac{Q}{2} + \text{SS}\right) H$
  - `projected_annual_savings` = $\sum \max(0, \text{annual\_cost\_baseline} - \text{annual\_cost\_policy})$ *(model-based estimate, not a guaranteed saving)*.
- **Stockout-Censored Demand Correction (`[P2-AN-01]`):** on days with `end_stock = 0`, imputes demand using the median of uncensored same-weekday observations in `[t - 56, t - 1]` (with flat and promo-ratio fallbacks) and never reduces observed sales (`max(raw, imputed)`).
- **Lead-Time Variability (`[P2-AN-02]`):** empirical mean $L_{\text{eff}}$ and std $\sigma_L$ shrunk toward configured $L_0$ ($K = 4$, prior $\sigma = 0.15 L_0$); combined safety stock $\text{SS} = \lceil Z \sqrt{L_{\text{eff}} \sigma_d^2 + \bar{d}^2 \sigma_L^2} \rceil$.
- **Budget-Constrained PR Planner (`[P2-AN-04]`):** greedy priority allocation (`CRITICAL` → `WARNING`, ABC `A → B → C`, `days_until_stockout`, `sku_code`) supporting partial quantities aligned to `order_multiple` and `min_order_qty`.

### PO Lifecycle

```text
[PR Planner / Buyer] ──POST /api/purchase-orders──► [OPEN PO]
                                                        │
                     ┌──POST /receive───────────────────┤
                     ▼                                  ▼──POST /cancel──► [CANCELLED]
                [RECEIVED PO]
       (+stock, +snapshot, +actual_lead_time_days)
                     │
                     └──► [Next Pipeline Run] ──► updates L_eff, σ_L, SS, ROP
```

## ABC-XYZ Segmentation (`[AN-02]`)

| Dimension | Class | Rule (Last 90 Days) | Meaning |
|---|---|---|---|
| **ABC** | `A` | `cum_pct_before < 0.80` | Top ~80% revenue drivers |
| **ABC** | `B` | `0.80 <= cum_pct_before < 0.95` | Mid ~15% revenue |
| **ABC** | `C` | `cum_pct_before >= 0.95` or `rev = 0` | Long-tail ~5% revenue |
| **XYZ** | `X` | $\text{CV} = \sigma / \mu \le 0.5$ | Stable, predictable demand |
| **XYZ** | `Y` | $0.5 < \text{CV} \le 1.0$ | Seasonal / moderate volatility |
| **XYZ** | `Z` | $\text{CV} > 1.0$ or $\mu = 0$ | Lumpy / intermittent demand |

## Risk Status Rules & Priority (`[AN-05]`)

Evaluated strictly in this order:
1. **`CRITICAL`:** $D_L > 0$ and $\text{position} \le D_L$
2. **`WARNING`:** $\text{position} \le \text{ROP}$ and $(D_{L+14} + \text{SS}) > 0$
3. **`OVERSTOCK`:** $\text{position} > D_{60}$
4. **`HEALTHY`:** otherwise (includes dead SKUs with 0 stock and 0 demand)

## Quick Start (Docker)

```bash
docker compose up --build
```

- **Dashboard:** http://localhost:5173
- **API Swagger Docs:** http://localhost:8000/docs

## Local Development

1. **Database:** `docker compose up -d db --wait`
2. **Seed & Pipeline:**
   ```bash
   python database/seed.py --reset
   python -m analytics_engine.run_pipeline
   ```
3. **Backend API:**
   ```bash
   uvicorn backend.main:app --reload --port 8000
   ```
4. **Frontend:**
   ```bash
   cd frontend && npm install && npm run dev
   ```

## API Overview

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service healthcheck |
| `GET` | `/api/dashboard/summary` | KPIs, 9-cell ABC-XYZ matrix, latest run |
| `GET` | `/api/products` | Filtered, sorted, paginated SKU list |
| `GET` | `/api/products/categories` | Distinct product categories |
| `GET` | `/api/products/{id}/forecast` | 60d history, 60d forecast, stock projection |
| `POST` | `/api/products/{id}/simulate` | Read-only What-If lead-time & Z simulation |
| `POST` | `/api/pipeline/run` | Trigger async pipeline (`202` / `409`) |
| `GET` | `/api/pipeline/runs/latest` | Latest pipeline run status |
| `GET` | `/api/pipeline/runs/{run_id}` | Specific pipeline run status |
| `GET` | `/api/pipeline/accuracy` | Per-SKU model MAPE/WAPE vs naive baseline |
| `GET` | `/api/config/features` | Active Phase 2 feature flags & order policy |
| `GET` | `/api/products/{id}/demand-adjustment` | 90d raw vs stockout-corrected demand |
| `GET` | `/api/products/{id}/lead-time` | Empirical lead-time stats, PO history & histogram |
| `POST` | `/api/purchase-requisition/plan` | Greedy budget-constrained PR planner |
| `POST` / `GET` | `/api/purchase-orders` | Create & list Purchase Orders |
| `POST` | `/api/purchase-orders/{id}/receive` | Receive PO, update stock & snapshot |
| `POST` | `/api/purchase-orders/{id}/cancel` | Cancel an OPEN PO |
| `GET` / `POST` / `PUT` / `DELETE` | `/api/master/categories` | Categories Master Data CRUD (soft-deactivate) |
| `POST` / `PUT` / `PATCH` | `/api/master/products` | Products / SKUs Master Data CRUD & status toggle |
| `GET` / `PUT` / `POST` | `/api/settings` | Runtime `app_settings` (`reset` restores defaults) |
| `POST` / `GET` | `/api/imports/{products\|daily-sales}` | Atomic CSV import (`dry_run`), plus `/templates/{kind}` |
| `GET` | `/api/pipeline/runs` | Paginated pipeline execution history |

## Phase 3 Operational Features

- **Master Data (`MasterDataPage`):** Manage categories and active/inactive SKUs without touching SQL.
- **Dynamic Settings (`SettingsPage`):** Update ABC/XYZ cutoffs, service-level Z-scores, review cycle, feature flags, `currency_code`, and `default_locale` at runtime in PostgreSQL (`app_settings`).
- **CSV Import:** Upload `products.csv` (`sku_code, product_name, category, unit_cost, selling_price, current_stock, lead_time_days, min_order_qty`) or `daily_sales.csv` (`sku_code, sale_date, quantity_sold`, optional `revenue, is_promo, end_stock`) with `dry_run` preview and atomic row-level validation.
- **Dark Theme & i18n:** `light` / `dark` / `system` theme toggle (Tailwind `class` mode + Recharts theming) and live `EN | ID` language switcher with runtime `Intl.NumberFormat` currency formatting.

## Phase 4 Features (Multi-User Governance, Suppliers & Alerts)

- **Master Suppliers & OTIF Scorecard:** Manage suppliers (`suppliers`), link SKUs/POs via `supplier_id`, filter `RestockTable` and `PurchaseOrdersPage` by supplier, and inspect On-Time, In-Full, OTIF %, average delay, and total spend on `MasterDataPage → Supplier Scorecard`.
- **JWT Auth & RBAC (`ENABLE_AUTH`):** Set `ENABLE_AUTH=true` in `.env` to require Bearer JWT authentication (`POST /api/auth/login`, `GET /api/auth/me`). Default `ENABLE_AUTH=false` preserves zero-friction open local access.
  - **Roles:** `VIEWER` (read-only + What-If/PR simulation), `BUYER` (PO lifecycle, pipeline run, master data & CSV imports, alert ack), `ADMIN` (full access + `/api/settings*`, `/api/audit-logs`, `/api/admin/users*`).
  - **Demo Accounts:** `admin / admin123` (`ADMIN`), `buyer / buyer123` (`BUYER`), `viewer / viewer123` (`VIEWER`).
- **Audit Logs & Alert Center:** Every mutating API writes an `audit_logs` record (`PipelinePage → Audit Log` for `ADMIN`). Pipeline runs emit deduplicated `CRITICAL_STOCKOUT`, `LONG_STOCKOUT`, and `OVERDUE_PO` alerts (`AlertsDrawer` in the header + optional best-effort `alert_webhook_url` POST).

## Phase 5 Features (Forecast Intelligence, Automation, Reporting & Production Hardening)

- **Promo & Holiday Calendar (`promo_events`):** Schedule future `PROMO` or `HOLIDAY` events (global `ALL`, `CATEGORY`, or `PRODUCT` scope) in `MasterDataPage → Promo Calendar`. Pipeline forecasts apply bounded uplift multipliers (`analytics_engine/promo.py`), and `WhatIfSimulator` includes a live Promo Uplift slider (`-20%` to `+100%`).
- **Automated Pipeline Scheduler & Digest (`backend/scheduler.py`):** Built-in `asyncio` scheduler controlled via `app_settings` (`scheduler_enabled`, `scheduler_interval_hours`, `scheduler_hour_utc`), with status & manual webhook digest trigger in `PipelinePage`.
- **Executive Reporting (`ReportsPage`):** Management KPIs, Critical Restock Priorities, and Supplier OTIF Scorecard with one-click **CSV (Excel)** and **Print / Save PDF** exports (`/api/reports/executive/export?format=csv|html`).
- **Production Hardening & CI/E2E:** Structured JSON logging (`LOG_FORMAT=json`) with `X-Request-ID`, sliding-window IP rate limiter (`RATE_LIMIT_RPM`), Prometheus `/metrics` endpoint, GitHub Actions CI (`.github/workflows/ci.yml`), and Playwright E2E smoke tests (`frontend/e2e/smoke.spec.ts`).

## Phase 6 Features (Multi-Warehouse & FEFO Batch Expiry)

- **Multi-Warehouse & Stock Sync (`warehouses`, `warehouse_stock`):** Manage multiple warehouses (`WH-CTR`, `WH-WST`, `WH-EST` seeded by default) in `MasterDataPage → Warehouses`, target Purchase Orders to a specific `warehouse_id`, and keep `products.current_stock` synchronized as the aggregate sum.
- **Inter-Warehouse Transfer Rebalancing (`stock_transfers`):** Automatically detects surplus vs. deficit warehouses (`analytics_engine/rebalancing.py`) and supports 1-click transfer requests with atomic `REQUESTED → IN_TRANSIT → COMPLETED / CANCELLED` lifecycle in `InventoryOpsPage` (`Transfers & Expiry`).
- **FEFO Batch / Lot Expiry (`inventory_batches`):** Track lot codes and expiration dates per warehouse in **FEFO** (*First Expired, First Out*) order, monitor *Capital at Expiry Risk*, consume/write-off units, and receive deduplicated `EXPIRING_SOON` alerts (`expiry_warning_days` setting).

## Phase 7 Features (Multi-Supplier Sourcing, Price Breaks & PO Approvals)

- **Multi-Supplier Sourcing & Quantity Price Breaks (`supplier_products`):** Assign multiple suppliers per SKU with quantity discount tiers (`price_breaks_json`). `analytics_engine/price_breaks.py` evaluates **All-Units Discount EOQ** across suppliers and highlights the lowest total annual cost (`BEST`) in `MasterDataPage → Sourcing`.
- **PO Approval Workflow (`PENDING_APPROVAL → OPEN | REJECTED`):** Configure `po_approval_threshold` in `SettingsPage`. POs exceeding the threshold require `ADMIN` approval (`PurchaseOrdersPage → Approve / Reject`).
- **Optimal Budget Planner (`VALUE_PER_DOLLAR`):** Choose between `Priority (Greedy)` and `Value / Dollar (Optimal)` in `PrPlannerDrawer` to maximize prevented lost sales per dollar of budget.

## Testing

```bash
pytest analytics_engine
pytest backend
cd frontend && npm run lint && npm run build
bash scripts/smoke_phase7.sh http://localhost:5173/api
cd frontend && npm run test:e2e
```

## Known Limitations

- Censored-demand imputation uses medians of recent uncensored days; it is an estimate, and long stockouts (`> 14` days) reduce its reliability (flagged).
- Stockout detection uses end-of-day stock = 0; partial-day stockouts are invisible.
- Lead-time statistics use at most 12 recent receipts, shrunk toward the configured value; SKUs with few receipts rely on the prior.
- The model assumes normally distributed demand and lead time; actual cost savings will differ from the estimate.
- Budget optimization uses heuristic priority (`GREEDY`) and revenue-protection-per-dollar (`VALUE_PER_DOLLAR`) rankings rather than an exact mixed-integer solver.
- Rate limiting uses a single-process sliding window (`RATE_LIMIT_RPM`); multi-worker deployments should swap in a Redis-backed limiter.

## Screenshots

- `docs/screenshots/dashboard-overview.png` *(placeholder)*
- `docs/screenshots/what-if-simulator.png` *(placeholder)*
