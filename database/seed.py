"""[DB-02] Deterministic seed data generator for SDIFE."""

from __future__ import annotations

import argparse
import datetime as dt
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

# Ensure repo root is on sys.path when invoked as `python database/seed.py`
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from analytics_engine.config import DATABASE_URL, HISTORY_DAYS, SEED, STATS_WINDOW_DAYS
from analytics_engine.segmentation import segment_skus

# 30 realistic SKUs across 4 categories and 9 target ABC-XYZ cells
SKU_CATALOG: list[dict] = [
    # --- AX (4) ---
    {"sku_code": "ELC-001", "product_name": "USB-C Fast Charger 65W", "category": "Electronics", "target": "AX", "mu": 42.0, "rev": 3300.0},
    {"sku_code": "HLC-001", "product_name": "Digital Infrared Thermometer", "category": "Healthcare", "target": "AX", "mu": 35.0, "rev": 3100.0},
    {"sku_code": "FMC-001", "product_name": "Arabica Coffee Beans 1kg", "category": "FMCG", "target": "AX", "mu": 55.0, "rev": 2900.0},
    {"sku_code": "CNS-001", "product_name": "Thermal Receipt Paper Roll 80mm", "category": "Consumables", "target": "AX", "mu": 65.0, "rev": 2750.0},
    # --- AY (3) ---
    {"sku_code": "ELC-002", "product_name": "Wireless Mechanical Keyboard", "category": "Electronics", "target": "AY", "mu": 30.0, "rev": 3200.0},
    {"sku_code": "FMC-002", "product_name": "Organic Oat Milk 1L Pack", "category": "FMCG", "target": "AY", "mu": 48.0, "rev": 2950.0},
    {"sku_code": "HLC-002", "product_name": "N95 Particulate Respirator Box", "category": "Healthcare", "target": "AY", "mu": 38.0, "rev": 2800.0},
    # --- AZ (2) ---
    {"sku_code": "ELC-003", "product_name": "Enterprise 24-Port PoE Switch", "category": "Electronics", "target": "AZ", "mu": 8.0, "rev": 3100.0},
    {"sku_code": "HLC-003", "product_name": "Portable Pulse Oximeter Pro", "category": "Healthcare", "target": "AZ", "mu": 10.0, "rev": 2850.0},
    # --- BX (4) ---
    {"sku_code": "CNS-002", "product_name": "Heavy Duty Packing Tape 48mm", "category": "Consumables", "target": "BX", "mu": 14.0, "rev": 480.0},
    {"sku_code": "FMC-003", "product_name": "Sparkling Mineral Water 24-Case", "category": "FMCG", "target": "BX", "mu": 12.0, "rev": 460.0},
    {"sku_code": "ELC-004", "product_name": "Cat6A Ethernet Patch Cable 3m", "category": "Electronics", "target": "BX", "mu": 11.0, "rev": 440.0},
    {"sku_code": "HLC-004", "product_name": "Nitrile Exam Gloves Box (100ct)", "category": "Healthcare", "target": "BX", "mu": 13.0, "rev": 420.0},
    # --- BY (4) ---
    {"sku_code": "FMC-004", "product_name": "Extra Virgin Olive Oil 750ml", "category": "FMCG", "target": "BY", "mu": 11.0, "rev": 490.0},
    {"sku_code": "CNS-003", "product_name": "A4 Copy Paper 80gsm Ream", "category": "Consumables", "target": "BY", "mu": 15.0, "rev": 450.0},
    {"sku_code": "ELC-005", "product_name": "HDMI 2.1 Braided Cable 2m", "category": "Electronics", "target": "BY", "mu": 10.0, "rev": 430.0},
    {"sku_code": "HLC-005", "product_name": "Alcohol Prep Pads Box (200ct)", "category": "Healthcare", "target": "BY", "mu": 12.0, "rev": 410.0},
    # --- BZ (3) ---
    {"sku_code": "ELC-006", "product_name": "UPS Battery Backup 1500VA", "category": "Electronics", "target": "BZ", "mu": 4.0, "rev": 470.0},
    {"sku_code": "CNS-004", "product_name": "Stretch Pallet Wrap Film Roll", "category": "Consumables", "target": "BZ", "mu": 5.0, "rev": 440.0},
    {"sku_code": "HLC-006", "product_name": "Automated Blood Pressure Cuff", "category": "Healthcare", "target": "BZ", "mu": 4.5, "rev": 420.0},
    # --- CX (4) ---
    {"sku_code": "CNS-005", "product_name": "Shipping Labels 4x6 (500ct)", "category": "Consumables", "target": "CX", "mu": 8.0, "rev": 180.0},
    {"sku_code": "FMC-005", "product_name": "Matcha Green Tea Tin 100g", "category": "FMCG", "target": "CX", "mu": 6.5, "rev": 170.0},
    {"sku_code": "ELC-007", "product_name": "AA Alkaline Batteries 12-Pack", "category": "Electronics", "target": "CX", "mu": 9.0, "rev": 165.0},
    {"sku_code": "HLC-007", "product_name": "Sterile Gauze Swabs 10x10cm", "category": "Healthcare", "target": "CX", "mu": 7.5, "rev": 155.0},
    # --- CY (3) ---
    {"sku_code": "FMC-006", "product_name": "Artisan Dark Chocolate Bar 85%", "category": "FMCG", "target": "CY", "mu": 7.0, "rev": 175.0},
    {"sku_code": "CNS-006", "product_name": "Corrugated Mailer Box Medium", "category": "Consumables", "target": "CY", "mu": 8.5, "rev": 165.0},
    {"sku_code": "ELC-008", "product_name": "MicroSDXC Card 128GB UHS-I", "category": "Electronics", "target": "CY", "mu": 6.0, "rev": 150.0},
    # --- CZ (3) ---
    {"sku_code": "HLC-008", "product_name": "Replacement Nebulizer Tubing Kit", "category": "Healthcare", "target": "CZ", "mu": 2.0, "rev": 180.0},
    {"sku_code": "CNS-007", "product_name": "Industrial Barcode Ribbon 110mm", "category": "Consumables", "target": "CZ", "mu": 2.2, "rev": 165.0},
    {"sku_code": "FMC-007", "product_name": "Truffle Infused Sea Salt Jar", "category": "FMCG", "target": "CZ", "mu": 1.8, "rev": 150.0},
]


def _weekly_factor(category: str, weekday: int, strength: float, *, strong_y: bool = False) -> float:
    """Return weekly multiplier: weekday uplift for Electronics/Healthcare, weekend for FMCG/Consumables."""
    is_weekend = weekday >= 5
    if strong_y:
        # Predictable strong weekly pattern (drives CV into 0.6-0.95 while staying forecastable by Holt-Winters)
        if category in ("FMCG", "Consumables"):
            return 2.4 if is_weekend else (0.55 if weekday in (0, 1) else 0.75)
        return 1.65 if weekday in (1, 2, 3) else (0.25 if is_weekend else 0.9)
    if category in ("FMCG", "Consumables"):
        return 1.0 + strength if is_weekend else 1.0 - (strength * 0.4)
    return 1.0 + (strength * 0.4) if not is_weekend else 1.0 - strength


def generate_seed_data(as_of_date: dt.date, seed: int = SEED) -> tuple[list[dict], list[dict]]:
    """Generate 30 products and 365 days of daily_sales per §10."""
    rng = np.random.default_rng(seed)
    start_date = as_of_date - dt.timedelta(days=HISTORY_DAYS - 1)
    dates = [start_date + dt.timedelta(days=i) for i in range(HISTORY_DAYS)]

    # Linear trends: 8 SKUs up, 6 SKUs down, 16 flat
    trend_slopes = [0.0008] * 8 + [-0.0007] * 6 + [0.0] * 16
    rng.shuffle(trend_slopes)

    # Coverage days cycling to guarantee >=3 CRITICAL, >=3 WARNING, >=3 OVERSTOCK, and HEALTHY
    coverage_pool = [
        2, 2, 2, 5, 5,        # low coverage -> CRITICAL / WARNING
        10, 10, 10, 10, 25,   # WARNING / HEALTHY
        25, 25, 45, 45, 45,   # HEALTHY
        90, 90, 90, 150, 150, # OVERSTOCK
        5, 10, 25, 45, 90,
        2, 10, 25, 45, 150,
    ]
    rng.shuffle(coverage_pool)

    # Select 3 SKUs for on_order_qty > 0
    on_order_indices = set(rng.choice(len(SKU_CATALOG), size=3, replace=False).tolist())

    # Select >= 14 SKUs for promo windows (including all AY/BY)
    promo_indices = {
        idx for idx, item in enumerate(SKU_CATALOG) if item["target"] in ("AY", "BY")
    }
    extra_promo = rng.choice(
        [i for i in range(len(SKU_CATALOG)) if i not in promo_indices],
        size=8,
        replace=False,
    )
    promo_indices.update(extra_promo.tolist())

    products: list[dict] = []
    sales: list[dict] = []

    for idx, spec in enumerate(SKU_CATALOG):
        target = spec["target"]
        xyz_target = target[1]
        base_mu = float(spec["mu"])
        selling_price = round(float(spec["rev"]) / max(base_mu, 1.0), 2)
        unit_cost = round(selling_price * float(rng.uniform(0.55, 0.75)), 2)
        lead_time = int(rng.integers(3, 31))
        moq = int(rng.choice([1, 5, 10, 20, 50, 100, 150, 200]))

        # Promo schedule: 1-3 windows of 2-5 days (placed before holdout window)
        promo_days: set[int] = set()
        if idx in promo_indices:
            n_windows = int(rng.integers(2, 4)) if xyz_target == "Y" else int(rng.integers(1, 3))
            for _ in range(n_windows):
                p_start = int(rng.integers(10, HISTORY_DAYS - 25))
                p_len = int(rng.integers(2, 6))
                for d in range(p_start, min(HISTORY_DAYS - 20, p_start + p_len)):
                    promo_days.add(d)

        slope = trend_slopes[idx]
        qty_series = np.zeros(HISTORY_DAYS, dtype=int)

        for day_i, d in enumerate(dates):
            trend_mult = max(0.5, 1.0 + slope * (day_i - HISTORY_DAYS / 2))
            is_promo = day_i in promo_days
            promo_mult = float(rng.uniform(1.8, 3.0)) if is_promo else 1.0

            if xyz_target == "X":
                w_mult = _weekly_factor(spec["category"], d.weekday(), strength=0.14)
                lam = max(1.0, base_mu * trend_mult * w_mult * promo_mult)
                qty = max(1, int(round(rng.normal(lam, 0.14 * lam))))
            elif xyz_target == "Y":
                w_mult = _weekly_factor(spec["category"], d.weekday(), strength=0.25, strong_y=True)
                mean_q = max(1.0, base_mu * trend_mult * w_mult * promo_mult)
                qty = max(1, int(round(rng.normal(mean_q, 0.16 * mean_q))))
            else:
                # Z: Lumpy (AZ/BZ) or Intermittent >= 60% zeros (CZ)
                if target == "CZ":
                    order_prob = 0.25  # ~75% zero days
                    if rng.random() < order_prob:
                        mean_nonzero = base_mu / order_prob
                        qty = max(1, int(round(rng.lognormal(math.log(max(mean_nonzero, 1.0)), 0.5))))
                    else:
                        qty = 0
                else:
                    order_prob = 0.25
                    if rng.random() < order_prob:
                        mean_nonzero = (base_mu / order_prob) * trend_mult * promo_mult
                        qty = max(1, int(round(rng.lognormal(math.log(max(mean_nonzero, 1.0)), 0.55))))
                    else:
                        qty = 0

            qty_series[day_i] = qty

        # Adjust selling_price slightly if needed so actual 90d avg daily revenue stays near target
        avg_90d_qty = float(np.mean(qty_series[-STATS_WINDOW_DAYS:]))
        if avg_90d_qty > 0:
            selling_price = round(float(spec["rev"]) / avg_90d_qty, 2)
            unit_cost = round(selling_price * float(rng.uniform(0.55, 0.75)), 2)

        cov_days = coverage_pool[idx]
        mu_for_stock = max(avg_90d_qty, 0.5)
        # Ensure at least 4 SKUs land in WARNING (D_L < position <= ROP) by placing stock slightly above lead_time
        if idx in (1, 10, 14, 21):
            cov_days = lead_time + 2
        current_stock = max(0, int(round(cov_days * mu_for_stock)))
        on_order = int(round(mu_for_stock * float(rng.uniform(3, 8)))) if idx in on_order_indices else 0

        products.append(
            {
                "sku_code": spec["sku_code"],
                "product_name": spec["product_name"],
                "category": spec["category"],
                "unit_cost": unit_cost,
                "selling_price": selling_price,
                "current_stock": current_stock,
                "on_order_qty": on_order,
                "lead_time_days": lead_time,
                "min_order_qty": moq,
                "_target": target,
                "_qty_90d": qty_series[-STATS_WINDOW_DAYS:].astype(float).tolist(),
            }
        )

        for day_i, d in enumerate(dates):
            q = int(qty_series[day_i])
            is_promo = day_i in promo_days
            rev = round(q * selling_price * (0.9 if is_promo else 1.0), 2)
            sales.append(
                {
                    "sku_code": spec["sku_code"],
                    "sale_date": d,
                    "quantity_sold": q,
                    "revenue": rev,
                    "is_promo": is_promo,
                }
            )

    return products, sales


def run_self_check(products: list[dict], sales: list[dict], as_of_date: dt.date) -> None:
    """Run ABC-XYZ segmentation on generated data and assert all 9 cells are populated."""
    cutoff_90 = as_of_date - dt.timedelta(days=STATS_WINDOW_DAYS - 1)
    sales_df = pd.DataFrame(sales)
    rev_90 = (
        sales_df[sales_df["sale_date"] >= cutoff_90]
        .groupby("sku_code", as_index=False)["revenue"]
        .sum()
        .rename(columns={"revenue": "total_revenue_90d"})
    )

    prod_df = pd.DataFrame(
        [{"sku_code": p["sku_code"], "quantities_90d": p["_qty_90d"]} for p in products]
    ).merge(rev_90, on="sku_code", how="left")
    prod_df["total_revenue_90d"] = prod_df["total_revenue_90d"].fillna(0.0)

    seg = segment_skus(prod_df)
    seg["cell"] = seg["abc_class"] + seg["xyz_class"]

    all_cells = [a + x for a in ("A", "B", "C") for x in ("X", "Y", "Z")]
    counts = {c: int((seg["cell"] == c).sum()) for c in all_cells}

    print("\n=== Seed Self-Check: ABC-XYZ Quadrant Counts ===")
    print("      X   Y   Z")
    for a in ("A", "B", "C"):
        print(f"  {a}  {counts[a+'X']:2d}  {counts[a+'Y']:2d}  {counts[a+'Z']:2d}")
    print(f"Total SKUs: {len(seg)}")

    empty_cells = [c for c, cnt in counts.items() if cnt < 1]
    if empty_cells:
        print(f"ERROR: Empty ABC-XYZ cells: {empty_cells}", file=sys.stderr)
        sys.exit(1)


def seed_database(if_empty: bool = False, reset: bool = False) -> None:
    engine = create_engine(DATABASE_URL)

    with engine.begin() as conn:
        existing_count = conn.execute(text("SELECT COUNT(*) FROM products")).scalar_one()
        if existing_count > 0:
            if if_empty and not reset:
                print(f"Database already has {existing_count} products (--if-empty: skipping).")
                return
            if not reset:
                print(
                    f"Database already has {existing_count} products. Use --reset to truncate and reseed."
                )
                return
            conn.execute(
                text(
                    "TRUNCATE TABLE demand_forecasts, inventory_analytics, pipeline_runs, daily_sales, products RESTART IDENTITY CASCADE"
                )
            )

    as_of_date = dt.date.today() - dt.timedelta(days=1)
    products, sales = generate_seed_data(as_of_date=as_of_date, seed=SEED)
    run_self_check(products, sales, as_of_date)

    with engine.begin() as conn:
        sku_to_id: dict[str, int] = {}
        for p in products:
            pid = conn.execute(
                text(
                    """
                    INSERT INTO products (
                        sku_code, product_name, category, unit_cost, selling_price,
                        current_stock, on_order_qty, lead_time_days, min_order_qty
                    ) VALUES (
                        :sku_code, :product_name, :category, :unit_cost, :selling_price,
                        :current_stock, :on_order_qty, :lead_time_days, :min_order_qty
                    )
                    RETURNING product_id
                    """
                ),
                {
                    "sku_code": p["sku_code"],
                    "product_name": p["product_name"],
                    "category": p["category"],
                    "unit_cost": p["unit_cost"],
                    "selling_price": p["selling_price"],
                    "current_stock": p["current_stock"],
                    "on_order_qty": p["on_order_qty"],
                    "lead_time_days": p["lead_time_days"],
                    "min_order_qty": p["min_order_qty"],
                },
            ).scalar_one()
            sku_to_id[p["sku_code"]] = pid

        sales_rows = [
            {
                "product_id": sku_to_id[s["sku_code"]],
                "sale_date": s["sale_date"],
                "quantity_sold": s["quantity_sold"],
                "revenue": s["revenue"],
                "is_promo": s["is_promo"],
            }
            for s in sales
        ]
        conn.execute(
            text(
                """
                INSERT INTO daily_sales (product_id, sale_date, quantity_sold, revenue, is_promo)
                VALUES (:product_id, :sale_date, :quantity_sold, :revenue, :is_promo)
                """
            ),
            sales_rows,
        )

    print(f"Seeded {len(products)} products and {len(sales)} daily_sales rows (as_of_date={as_of_date}).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed SDIFE PostgreSQL database.")
    parser.add_argument("--if-empty", action="store_true", help="Seed only if products table is empty.")
    parser.add_argument("--reset", action="store_true", help="Truncate all tables and reseed.")
    args = parser.parse_args()
    seed_database(if_empty=args.if_empty, reset=args.reset)


if __name__ == "__main__":
    main()
