"""[DB-02] Deterministic seed data generator for SDIFE."""

from __future__ import annotations

import argparse
import csv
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


def seed_database(if_empty: bool = False, reset: bool = False, phase2: bool = False) -> None:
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
            if phase2:
                conn.execute(
                    text(
                        "TRUNCATE TABLE purchase_orders, inventory_snapshots, demand_forecasts, inventory_analytics, pipeline_runs, daily_sales, products RESTART IDENTITY CASCADE"
                    )
                )
            else:
                conn.execute(
                    text(
                        "TRUNCATE TABLE demand_forecasts, inventory_analytics, pipeline_runs, daily_sales, products RESTART IDENTITY CASCADE"
                    )
                )

    as_of_date = dt.date.today() - dt.timedelta(days=1)
    products, sales = generate_seed_data(as_of_date=as_of_date, seed=SEED)

    if not phase2:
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
        return

    # [P2-DB-02] Phase 2 stock-constrained simulation, snapshots, POs, and seed_truth.csv
    rng = np.random.default_rng(SEED + 2)
    start_date = as_of_date - dt.timedelta(days=HISTORY_DAYS - 1)
    dates = [start_date + dt.timedelta(days=i) for i in range(HISTORY_DAYS)]

    # Group true demand by sku_code
    sales_by_sku: dict[str, list[dict]] = {}
    for s in sales:
        sales_by_sku.setdefault(s["sku_code"], []).append(s)

    # Assign sigma_L classes (~10 SKUs each) and supplier bias (6 late suppliers)
    lt_classes = ["low"] * 10 + ["med"] * 10 + ["high"] * 10
    rng.shuffle(lt_classes)
    late_indices = set(rng.choice(len(products), size=6, replace=False).tolist())

    # 12 SKUs with stockout episodes in last 90 days (2 with >14d run); 18 SKUs with none
    stockout_sku_indices = set(rng.choice(len(products), size=12, replace=False).tolist())
    long_stockout_indices = set(sorted(stockout_sku_indices)[:2])

    # Open POs for 5 SKUs
    open_po_indices = set(rng.choice(len(products), size=5, replace=False).tolist())
    multiples_pool = [1, 6, 12, 24, 50]

    snapshots_rows: list[dict] = []
    po_rows: list[dict] = []
    truth_rows: list[dict] = []
    final_sales_rows: list[dict] = []

    with engine.begin() as conn:
        sku_to_id: dict[str, int] = {}
        for idx, p in enumerate(products):
            sku = p["sku_code"]
            sku_sales = sales_by_sku[sku]
            true_demands = [int(s["quantity_sold"]) for s in sku_sales]
            mu_est = max(1.0, float(np.mean(true_demands)))
            l0 = int(p["lead_time_days"])
            sigma_mult = {"low": 0.10, "med": 0.25, "high": 0.50}[lt_classes[idx]]
            sigma_l = max(0.5, sigma_mult * l0)
            bias = float(rng.uniform(1.2, 1.4)) if idx in late_indices else 1.0

            ordering_cost = round(float(rng.uniform(10.0, 80.0)), 2)
            holding_rate = round(float(rng.uniform(0.15, 0.30)), 4)
            order_multiple = int(multiples_pool[idx % len(multiples_pool)])
            moq = max(int(p["min_order_qty"]), order_multiple)
            if moq % order_multiple != 0:
                moq = int(math.ceil(moq / order_multiple) * order_multiple)

            # Build stockout episode day sets in the last 90 days [HISTORY_DAYS-90 .. HISTORY_DAYS-1]
            forced_zero_days: set[int] = set()
            win_start = HISTORY_DAYS - 90
            if idx in stockout_sku_indices:
                if idx in long_stockout_indices:
                    # 1 long run (16 days) + 1 short run (4 days)
                    for d in range(win_start + 15, win_start + 31):
                        forced_zero_days.add(d)
                    for d in range(win_start + 55, win_start + 59):
                        forced_zero_days.add(d)
                else:
                    # 2-3 episodes of 3-8 days
                    ep_starts = [win_start + 10, win_start + 40, win_start + 68]
                    n_eps = int(rng.integers(2, 4))
                    for ep_s in ep_starts[:n_eps]:
                        ep_len = int(rng.integers(3, 8))
                        for d in range(ep_s, min(HISTORY_DAYS - 2, ep_s + ep_len)):
                            forced_zero_days.add(d)

            # Simulate day-by-day inventory & POs
            stock = int(round(mu_est * (l0 + 15)))
            open_deliveries: dict[int, int] = {}
            sku_pos: list[dict] = []
            # Schedule >= 8 received POs evenly over first 270 days + normal replenishments
            po_order_days = set(range(5, 265, 28))  # 10 scheduled POs in first 270 days

            for day_i, d in enumerate(dates):
                if day_i in open_deliveries:
                    stock += open_deliveries.pop(day_i)

                # Place received POs on schedule (skipping if inside/right before forced stockout)
                if day_i in po_order_days and day_i < HISTORY_DAYS - l0 - 5:
                    lt_actual = max(1, int(round(rng.normal(l0 * bias, sigma_l))))
                    recv_i = min(HISTORY_DAYS - 2, day_i + lt_actual)
                    qty_ord = max(moq, int(math.ceil((mu_est * 28) / order_multiple) * order_multiple))
                    open_deliveries[recv_i] = open_deliveries.get(recv_i, 0) + qty_ord
                    sku_pos.append(
                        {
                            "order_date": d,
                            "expected_date": d + dt.timedelta(days=l0),
                            "received_date": dates[recv_i],
                            "quantity_ordered": qty_ord,
                            "quantity_received": qty_ord,
                            "unit_cost": p["unit_cost"],
                            "status": "RECEIVED",
                        }
                    )

                if day_i in forced_zero_days:
                    stock = 0
                elif day_i >= win_start and stock <= max(2, true_demands[day_i]):
                    # Keep stock > 0 outside forced stockout episodes
                    stock += int(round(mu_est * 14))

                td = true_demands[day_i]
                sold = min(td, stock)
                end_stk = stock - sold
                stock = end_stk

                # Last-day adjustment so final snapshot == products.current_stock & status mix preserved
                if day_i == HISTORY_DAYS - 1:
                    end_stk = int(p["current_stock"])

                is_promo = bool(sku_sales[day_i]["is_promo"])
                rev = round(sold * float(p["selling_price"]) * (0.9 if is_promo else 1.0), 2)

                sku_sales[day_i]["_sim_qty"] = sold
                sku_sales[day_i]["_sim_rev"] = rev
                sku_sales[day_i]["_end_stock"] = end_stk

            # Open POs for ~5 SKUs
            on_order_total = 0
            if idx in open_po_indices:
                n_open = int(rng.integers(1, 3))
                for k in range(n_open):
                    qty_open = max(moq, int(math.ceil((mu_est * 10) / order_multiple) * order_multiple))
                    ord_date = as_of_date - dt.timedelta(days=int(rng.integers(1, 5)))
                    exp_date = ord_date + dt.timedelta(days=l0)
                    on_order_total += qty_open
                    sku_pos.append(
                        {
                            "order_date": ord_date,
                            "expected_date": exp_date,
                            "received_date": None,
                            "quantity_ordered": qty_open,
                            "quantity_received": 0,
                            "unit_cost": p["unit_cost"],
                            "status": "OPEN",
                        }
                    )

            pid = conn.execute(
                text(
                    """
                    INSERT INTO products (
                        sku_code, product_name, category, unit_cost, selling_price,
                        current_stock, on_order_qty, lead_time_days, min_order_qty,
                        ordering_cost, holding_cost_rate, order_multiple
                    ) VALUES (
                        :sku_code, :product_name, :category, :unit_cost, :selling_price,
                        :current_stock, :on_order_qty, :lead_time_days, :min_order_qty,
                        :ordering_cost, :holding_cost_rate, :order_multiple
                    )
                    RETURNING product_id
                    """
                ),
                {
                    "sku_code": sku,
                    "product_name": p["product_name"],
                    "category": p["category"],
                    "unit_cost": p["unit_cost"],
                    "selling_price": p["selling_price"],
                    "current_stock": int(p["current_stock"]),
                    "on_order_qty": on_order_total,
                    "lead_time_days": l0,
                    "min_order_qty": moq,
                    "ordering_cost": ordering_cost,
                    "holding_cost_rate": holding_rate,
                    "order_multiple": order_multiple,
                },
            ).scalar_one()
            sku_to_id[sku] = pid

            for day_i, s in enumerate(sku_sales):
                final_sales_rows.append(
                    {
                        "product_id": pid,
                        "sale_date": s["sale_date"],
                        "quantity_sold": s["_sim_qty"],
                        "revenue": s["_sim_rev"],
                        "is_promo": s["is_promo"],
                    }
                )
                snapshots_rows.append(
                    {
                        "product_id": pid,
                        "snapshot_date": s["sale_date"],
                        "end_stock": s["_end_stock"],
                    }
                )
                truth_rows.append(
                    {
                        "product_id": pid,
                        "date": s["sale_date"].isoformat(),
                        "true_demand": s["quantity_sold"],
                    }
                )

            for po in sku_pos:
                po_rows.append({"product_id": pid, **po})

        conn.execute(
            text(
                """
                INSERT INTO daily_sales (product_id, sale_date, quantity_sold, revenue, is_promo)
                VALUES (:product_id, :sale_date, :quantity_sold, :revenue, :is_promo)
                """
            ),
            final_sales_rows,
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_snapshots (product_id, snapshot_date, end_stock)
                VALUES (:product_id, :snapshot_date, :end_stock)
                """
            ),
            snapshots_rows,
        )
        conn.execute(
            text(
                """
                INSERT INTO purchase_orders (
                    product_id, order_date, expected_date, received_date,
                    quantity_ordered, quantity_received, unit_cost, status
                ) VALUES (
                    :product_id, :order_date, :expected_date, :received_date,
                    :quantity_ordered, :quantity_received, :unit_cost, :status
                )
                """
            ),
            po_rows,
        )

        # Backfill Phase 3/4 foreign keys if those tables already exist
        if conn.execute(text("SELECT to_regclass('public.categories')")).scalar_one() is not None:
            conn.execute(
                text(
                    """
                    INSERT INTO categories (code, name)
                    SELECT DISTINCT UPPER(LEFT(REGEXP_REPLACE(category, '[^A-Za-z0-9]', '', 'g'), 10)), category
                    FROM products
                    ON CONFLICT (name) DO NOTHING
                    """
                )
            )
            conn.execute(
                text(
                    """
                    UPDATE products p
                    SET category_id = c.category_id
                    FROM categories c
                    WHERE p.category = c.name AND p.category_id IS NULL
                    """
                )
            )
        if conn.execute(text("SELECT to_regclass('public.suppliers')")).scalar_one() is not None:
            conn.execute(
                text(
                    """
                    UPDATE products p
                    SET supplier_id = s.supplier_id
                    FROM suppliers s
                    WHERE p.supplier_id IS NULL
                      AND (
                        (p.sku_code LIKE 'ELC-%' AND s.supplier_code = 'SUP-ELC') OR
                        (p.sku_code LIKE 'FSH-%' AND s.supplier_code = 'SUP-FSH') OR
                        (p.sku_code LIKE 'FMC-%' AND s.supplier_code = 'SUP-FMC') OR
                        (p.sku_code LIKE 'HME-%' AND s.supplier_code = 'SUP-HME')
                      )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    UPDATE purchase_orders po
                    SET supplier_id = p.supplier_id
                    FROM products p
                    WHERE po.product_id = p.product_id AND po.supplier_id IS NULL
                    """
                )
            )
        if conn.execute(text("SELECT to_regclass('public.warehouse_stock')")).scalar_one() is not None:
            conn.execute(
                text(
                    """
                    INSERT INTO warehouse_stock (warehouse_id, product_id, quantity, local_min_stock)
                    SELECT
                      w.warehouse_id,
                      p.product_id,
                      CASE w.code
                        WHEN 'WH-CTR' THEN FLOOR(p.current_stock * 0.55)::INTEGER
                        WHEN 'WH-WST' THEN FLOOR(p.current_stock * 0.25)::INTEGER
                        ELSE GREATEST(0, p.current_stock - FLOOR(p.current_stock * 0.55)::INTEGER - FLOOR(p.current_stock * 0.25)::INTEGER)
                      END,
                      0
                    FROM products p
                    CROSS JOIN warehouses w
                    WHERE w.code IN ('WH-CTR', 'WH-WST', 'WH-EST')
                      AND NOT EXISTS (SELECT 1 FROM warehouse_stock ws WHERE ws.product_id = p.product_id)
                    ON CONFLICT (warehouse_id, product_id) DO NOTHING
                    """
                )
            )
            conn.execute(
                text(
                    """
                    UPDATE purchase_orders
                    SET warehouse_id = (SELECT warehouse_id FROM warehouses WHERE is_default = TRUE LIMIT 1)
                    WHERE warehouse_id IS NULL
                    """
                )
            )
        if conn.execute(text("SELECT to_regclass('public.inventory_batches')")).scalar_one() is not None:
            conn.execute(
                text(
                    """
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
                      AND NOT EXISTS (SELECT 1 FROM inventory_batches WHERE lot_code = 'LOT-' || p.sku_code || '-A')
                    ON CONFLICT (product_id, warehouse_id, lot_code) DO NOTHING
                    """
                )
            )
        if conn.execute(text("SELECT to_regclass('public.supplier_products')")).scalar_one() is not None:
            conn.execute(
                text(
                    """
                    INSERT INTO supplier_products (
                      product_id, supplier_id, unit_cost, lead_time_days, min_order_qty, is_primary, price_breaks_json
                    )
                    SELECT
                      p.product_id, p.supplier_id, p.unit_cost, p.lead_time_days, p.min_order_qty, TRUE,
                      '[{"min_qty": 100, "discount_pct": 5.0}, {"min_qty": 250, "discount_pct": 10.0}]'::jsonb
                    FROM products p
                    WHERE p.is_active = TRUE AND p.supplier_id IS NOT NULL
                    ON CONFLICT (product_id, supplier_id) DO NOTHING
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO supplier_products (
                      product_id, supplier_id, unit_cost, lead_time_days, min_order_qty, is_primary, price_breaks_json
                    )
                    SELECT
                      p.product_id, s2.supplier_id, ROUND(p.unit_cost * 1.06, 2),
                      GREATEST(1, p.lead_time_days - 1), p.min_order_qty, FALSE,
                      '[{"min_qty": 150, "discount_pct": 8.0}]'::jsonb
                    FROM (
                      SELECT product_id, supplier_id, unit_cost, lead_time_days, min_order_qty
                      FROM products WHERE is_active = TRUE AND supplier_id IS NOT NULL
                      ORDER BY product_id ASC LIMIT 10
                    ) p
                    CROSS JOIN LATERAL (
                      SELECT supplier_id FROM suppliers
                      WHERE is_active = TRUE AND supplier_id <> p.supplier_id
                      ORDER BY supplier_id ASC LIMIT 1
                    ) s2
                    ON CONFLICT (product_id, supplier_id) DO NOTHING
                    """
                )
            )

    truth_path = Path(__file__).resolve().parent / "seed_truth.csv"
    with truth_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["product_id", "date", "true_demand"])
        writer.writeheader()
        writer.writerows(truth_rows)

    recv_cnt = sum(1 for po in po_rows if po["status"] == "RECEIVED")
    open_cnt = sum(1 for po in po_rows if po["status"] == "OPEN")
    print(
        f"Phase 2 seeded {len(products)} products, {len(final_sales_rows)} daily_sales, "
        f"{len(snapshots_rows)} snapshots, {recv_cnt} RECEIVED POs, {open_cnt} OPEN POs."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed SDIFE PostgreSQL database.")
    parser.add_argument("--if-empty", action="store_true", help="Seed only if products table is empty.")
    parser.add_argument("--reset", action="store_true", help="Truncate all tables and reseed.")
    parser.add_argument("--phase2", action="store_true", help="Seed Phase 2 snapshots, POs, and stock-constrained sales.")
    args = parser.parse_args()
    seed_database(if_empty=args.if_empty, reset=args.reset, phase2=args.phase2)


if __name__ == "__main__":
    main()
