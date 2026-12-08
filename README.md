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
- **Recommended Order Qty:** if $\text{position} \le \text{ROP}$ and $(D_{L+14} + \text{SS}) > 0$, then $\max(\text{MOQ}, \lceil D_{L+14} + \text{SS} - \text{position} \rceil)$, else $0$.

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

## Testing

```bash
pytest analytics_engine
pytest backend
cd frontend && npm run lint && npm run build
```

## Known Limitations

- Historical sales equal demand only when stock was available; stockout days understate demand (no censored-demand correction).
- Lead-time variability is not modeled (Safety Stock uses demand variability only).
- No expiry or lot-level tracking (relevant for healthcare/F&B).

## Screenshots

- `docs/screenshots/dashboard-overview.png` *(placeholder)*
- `docs/screenshots/what-if-simulator.png` *(placeholder)*
