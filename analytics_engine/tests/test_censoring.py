"""[P2-AN-01][P2-TS-01][P2-CF-02] Unit, truth-accuracy, and regression tests for censoring."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

from analytics_engine.censoring import correct_censored, summarize_censoring
from analytics_engine.config import DATABASE_URL
from analytics_engine.preprocessing import preprocess_sku
from analytics_engine.run_pipeline import run_pipeline


def test_correct_censored_weekday_median_and_never_reduces() -> None:
    # 30 days starting on Monday 2026-10-05; Mondays = 20.0, other days = 10.0
    start = dt.date(2026, 10, 5)
    dates = [start + dt.timedelta(days=i) for i in range(30)]
    qty = [20.0 if d.weekday() == 0 else 10.0 for d in dates]
    # Censor the 4th Monday (index 21): observed raw = 2, snapshot end_stock = 0
    qty[21] = 2.0
    # Censor index 22 with observed raw = 25 > imputed (10): must NOT reduce
    qty[22] = 25.0

    df = pd.DataFrame(
        {
            "date": dates,
            "qty_raw": qty,
            "qty_capped": qty,
            "is_promo": [False] * 30,
        }
    )
    snaps = pd.DataFrame(
        [
            {"snapshot_date": d, "end_stock": 0 if i in (21, 22) else 50}
            for i, d in enumerate(dates)
        ]
    )

    adj = correct_censored(df, snaps)
    assert adj.loc[21, "censored"]
    assert adj.loc[21, "qty_adjusted"] == 20.0
    assert adj.loc[22, "qty_adjusted"] == 25.0


def test_correct_censored_fallback_promo_and_long_run() -> None:
    start = dt.date(2026, 9, 1)
    dates = [start + dt.timedelta(days=i) for i in range(40)]
    qty = [10.0] * 40
    is_promo = [False] * 40
    # 3 uncensored promo days with qty 30 -> promo ratio = 3.0
    for idx in (1, 8, 15):
        qty[idx] = 30.0
        is_promo[idx] = True

    # Long censored run of 16 days (indices 22..37), with day 25 being promo
    for idx in range(22, 38):
        qty[idx] = 0.0
    is_promo[25] = True

    df = pd.DataFrame({"date": dates, "qty_raw": qty, "qty_capped": qty, "is_promo": is_promo})
    snaps = pd.DataFrame(
        [
            {"snapshot_date": d, "end_stock": 0 if 22 <= i <= 37 else 20}
            for i, d in enumerate(dates)
        ]
    )

    adj = correct_censored(df, snaps)
    # Day 25 is promo -> 10 * 3 = 30
    assert adj.loc[25, "qty_adjusted"] == 30.0
    summary = summarize_censoring(adj, selling_price=10.0, as_of_date=dates[-1])
    assert summary.long_stockout is True
    assert summary.demand_corrected is True
    assert summary.censored_days_90d == 16


def test_censoring_mae_improvement_against_seed_truth() -> None:
    """[P2-TS-01] MAE(qty_adjusted, true_demand) must be >= 30% lower than MAE(qty_raw, true_demand)."""
    truth_path = Path(__file__).resolve().parents[2] / "database" / "seed_truth.csv"
    assert truth_path.is_file(), "seed_truth.csv missing; run seed.py --phase2 first"
    truth_df = pd.read_csv(truth_path)
    truth_df["date"] = pd.to_datetime(truth_df["date"]).dt.date

    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        as_of = conn.execute(text("SELECT MAX(sale_date) FROM daily_sales")).scalar_one()
        sales_all = pd.DataFrame(
            conn.execute(text("SELECT product_id, sale_date, quantity_sold, is_promo FROM daily_sales")).mappings().all()
        )
        snaps_all = pd.DataFrame(
            conn.execute(text("SELECT product_id, snapshot_date, end_stock FROM inventory_snapshots")).mappings().all()
        )

    raw_errs: list[float] = []
    adj_errs: list[float] = []
    for pid, grp in sales_all.groupby("product_id"):
        prep = preprocess_sku(grp, as_of_date=as_of)
        adj = correct_censored(prep, snaps_all[snaps_all["product_id"] == pid])
        merged = adj.merge(truth_df[truth_df["product_id"] == pid], on="date", how="inner")
        cens = merged[merged["censored"]]
        if not cens.empty:
            raw_errs.extend(np.abs(cens["qty_raw"] - cens["true_demand"]).tolist())
            adj_errs.extend(np.abs(cens["qty_adjusted"] - cens["true_demand"]).tolist())

    mae_raw = float(np.mean(raw_errs))
    mae_adj = float(np.mean(adj_errs))
    improvement = (mae_raw - mae_adj) / mae_raw
    assert improvement >= 0.30, f"Expected >=30% MAE improvement, got {improvement:.2%}"


def test_flags_off_regression_identity() -> None:
    """[P2-CF-02] With all Phase 2 flags OFF, two consecutive runs produce identical Phase 1 columns."""
    engine = create_engine(DATABASE_URL)
    cols = (
        "product_id, abc_class, xyz_class, total_revenue_90d, cv_score, "
        "avg_daily_demand, demand_std_dev, demand_lead_time, demand_60d, "
        "safety_stock, reorder_point, recommended_order_qty, days_until_stockout, "
        "risk_status, model_used, model_mape, model_wape, baseline_mape, low_confidence"
    )
    run_pipeline(enable_censored=False, enable_lt_var=False, enable_po_table=False, order_policy="COVERAGE")
    with engine.connect() as conn:
        snap1 = conn.execute(text(f"SELECT {cols} FROM inventory_analytics ORDER BY product_id")).mappings().all()

    run_pipeline(enable_censored=False, enable_lt_var=False, enable_po_table=False, order_policy="COVERAGE")
    with engine.connect() as conn:
        snap2 = conn.execute(text(f"SELECT {cols} FROM inventory_analytics ORDER BY product_id")).mappings().all()

    assert [dict(r) for r in snap1] == [dict(r) for r in snap2]
