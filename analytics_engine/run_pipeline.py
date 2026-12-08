"""[AN-06][AN-07] End-to-end analytics pipeline orchestrator."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from analytics_engine import config as cfg
from analytics_engine.censoring import CensorSummary, correct_censored, summarize_censoring
from analytics_engine.config import (
    DATABASE_URL,
    FORECAST_HORIZON_DAYS,
    HISTORY_DAYS,
    STATS_WINDOW_DAYS,
)
from analytics_engine.forecaster import ForecastResult, forecast_sku
from analytics_engine.inventory_math import compute_all
from analytics_engine.lead_time import lead_time_stats
from analytics_engine.preprocessing import cap_iqr_series, compute_sku_data_quality, preprocess_sku
from analytics_engine.segmentation import segment_skus
from analytics_engine.settings_loader import load_runtime_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("sdife.pipeline")

ADVISORY_LOCK_ID = 727001


class PipelineAlreadyRunningError(RuntimeError):
    """Raised when Postgres advisory lock cannot be acquired."""


def run_pipeline(
    run_id: int | None = None,
    *,
    enable_censored: bool | None = None,
    enable_lt_var: bool | None = None,
    enable_po_table: bool | None = None,
    order_policy: str | None = None,
) -> int:
    """Execute the full forecasting & inventory analytics pipeline."""
    start_ts = time.monotonic()
    engine = create_engine(DATABASE_URL)

    # Dedicated connection for advisory lock held across the entire run
    lock_conn = engine.connect()
    try:
        acquired = lock_conn.execute(
            text("SELECT pg_try_advisory_lock(:lock_id)"),
            {"lock_id": ADVISORY_LOCK_ID},
        ).scalar_one()
        if not acquired:
            raise PipelineAlreadyRunningError("Pipeline is already running (advisory lock busy).")

        runtime_cfg = load_runtime_settings(lock_conn)
        use_censored = (
            bool(runtime_cfg["enable_censored_correction"])
            if enable_censored is None
            else enable_censored
        )
        use_lt_var = (
            bool(runtime_cfg["enable_lt_variability"])
            if enable_lt_var is None
            else enable_lt_var
        )
        use_po_table = (
            bool(runtime_cfg["enable_po_table"])
            if enable_po_table is None
            else enable_po_table
        )
        active_policy = (
            str(runtime_cfg["order_policy"]) if order_policy is None else order_policy
        ).upper()
        abc_a = float(runtime_cfg["abc_a_cutoff"])
        abc_b = float(runtime_cfg["abc_b_cutoff"])
        xyz_x = float(runtime_cfg["xyz_x_max"])
        xyz_y = float(runtime_cfg["xyz_y_max"])
        class_z_map = {
            "A": float(runtime_cfg["class_z_a"]),
            "B": float(runtime_cfg["class_z_b"]),
            "C": float(runtime_cfg["class_z_c"]),
        }
        review_cycle = int(runtime_cfg["review_cycle_days"])

        flags_payload = json.dumps(
            {
                "censored_correction": use_censored,
                "lt_variability": use_lt_var,
                "po_table": use_po_table,
                "order_policy": active_policy,
            }
        )

        with engine.begin() as conn:
            if run_id is None:
                run_id = conn.execute(
                    text(
                        "INSERT INTO pipeline_runs (status, feature_flags) VALUES ('RUNNING', CAST(:ff AS JSONB)) RETURNING run_id"
                    ),
                    {"ff": flags_payload},
                ).scalar_one()
            else:
                conn.execute(
                    text(
                        "UPDATE pipeline_runs SET status = 'RUNNING', started_at = CURRENT_TIMESTAMP, feature_flags = CAST(:ff AS JSONB) WHERE run_id = :rid"
                    ),
                    {"rid": run_id, "ff": flags_payload},
                )

        try:
            with engine.connect() as conn:
                as_of_date = conn.execute(text("SELECT MAX(sale_date) FROM daily_sales")).scalar_one()
                if as_of_date is None:
                    raise RuntimeError("daily_sales table is empty; run database/seed.py first.")

                products_rows = conn.execute(
                    text(
                        """
                        SELECT product_id, sku_code, product_name, category, category_id,
                               unit_cost, selling_price, current_stock, on_order_qty,
                               lead_time_days, min_order_qty,
                               ordering_cost, holding_cost_rate, order_multiple,
                               COALESCE(data_status, 'ACTIVE') AS data_status
                        FROM products
                        WHERE is_active = TRUE
                        ORDER BY product_id
                        """
                    )
                ).mappings().all()

                window_start = as_of_date - dt.timedelta(days=HISTORY_DAYS - 1)
                sales_rows = conn.execute(
                    text(
                        """
                        SELECT product_id, sale_date, quantity_sold, revenue, is_promo
                        FROM daily_sales
                        WHERE sale_date >= :start_date AND sale_date <= :as_of_date
                        ORDER BY product_id, sale_date
                        """
                    ),
                    {"start_date": window_start, "as_of_date": as_of_date},
                ).mappings().all()

                snapshots_rows = conn.execute(
                    text(
                        """
                        SELECT product_id, snapshot_date, end_stock
                        FROM inventory_snapshots
                        WHERE snapshot_date >= :start_date AND snapshot_date <= :as_of_date
                        ORDER BY product_id, snapshot_date
                        """
                    ),
                    {"start_date": window_start, "as_of_date": as_of_date},
                ).mappings().all()

                closure_rows = conn.execute(
                    text(
                        """
                        SELECT closure_date
                        FROM calendar_closures
                        WHERE warehouse_id IS NULL
                          AND closure_date >= :start_date AND closure_date <= :as_of_date
                        """
                    ),
                    {"start_date": window_start, "as_of_date": as_of_date},
                ).all()
                closure_dates = {r[0] for r in closure_rows}

                po_obs_rows = (
                    conn.execute(
                        text(
                            """
                            SELECT product_id, actual_lead_time_days
                            FROM (
                                SELECT product_id, actual_lead_time_days,
                                       ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY received_date DESC, po_id DESC) AS rn
                                FROM purchase_orders
                                WHERE status = 'RECEIVED'
                                  AND received_date >= :start_date
                                  AND actual_lead_time_days IS NOT NULL
                            ) t
                            WHERE rn <= :max_obs
                            """
                        ),
                        {"start_date": window_start, "max_obs": cfg.LT_MAX_OBS},
                    ).mappings().all()
                    if use_lt_var
                    else []
                )

                on_order_rows = (
                    conn.execute(text("SELECT product_id, on_order_qty FROM v_on_order")).mappings().all()
                    if use_po_table
                    else []
                )

            on_order_map = {int(r["product_id"]): int(r["on_order_qty"]) for r in on_order_rows}
            po_obs_by_pid: dict[int, list[int]] = {}
            for r in po_obs_rows:
                po_obs_by_pid.setdefault(int(r["product_id"]), []).append(int(r["actual_lead_time_days"]))

            products_list = [
                {
                    **dict(r),
                    "unit_cost": float(r["unit_cost"]),
                    "selling_price": float(r["selling_price"]),
                    "ordering_cost": float(r["ordering_cost"]),
                    "holding_cost_rate": float(r["holding_cost_rate"]),
                    "order_multiple": int(r["order_multiple"]),
                    "on_order_qty": on_order_map.get(int(r["product_id"]), 0)
                    if use_po_table
                    else int(r["on_order_qty"]),
                }
                for r in products_rows
            ]

            sales_df = pd.DataFrame([dict(r) for r in sales_rows])
            if not sales_df.empty:
                sales_df["quantity_sold"] = sales_df["quantity_sold"].astype(float)
                sales_df["revenue"] = sales_df["revenue"].astype(float)
                sales_df["is_promo"] = sales_df["is_promo"].astype(bool)

            sales_by_pid: dict[int, pd.DataFrame] = (
                {pid: grp for pid, grp in sales_df.groupby("product_id")}
                if not sales_df.empty
                else {}
            )

            snaps_df = pd.DataFrame([dict(r) for r in snapshots_rows])
            snaps_by_pid: dict[int, pd.DataFrame] = (
                {pid: grp for pid, grp in snaps_df.groupby("product_id")}
                if not snaps_df.empty
                else {}
            )

            # Preprocess every SKU -> optional censor correction -> IQR cap
            preprocessed_by_pid: dict[int, pd.DataFrame] = {}
            censor_by_pid: dict[int, CensorSummary] = {}
            dq_by_pid: dict[int, dict] = {}
            seg_input_rows: list[dict] = []
            cutoff_90 = as_of_date - dt.timedelta(days=STATS_WINDOW_DAYS - 1)

            for prod in products_list:
                pid = prod["product_id"]
                sku_sales = sales_by_pid.get(pid, pd.DataFrame())
                prep_df = preprocess_sku(
                    sku_sales,
                    as_of_date=as_of_date,
                    sku_code=prod["sku_code"],
                    closure_dates=closure_dates,
                )

                sku_snaps = snaps_by_pid.get(pid)
                if use_censored:
                    prep_df = correct_censored(prep_df, sku_snaps)
                    prep_df["qty_capped"] = cap_iqr_series(
                        prep_df["qty_adjusted"].to_numpy(dtype=float),
                        sku_code=prod["sku_code"],
                    )
                    csum = summarize_censoring(prep_df, prod["selling_price"], as_of_date)
                else:
                    csum = CensorSummary(0, 0.0, 0.0, 0.0, False, False, False)

                snaps_90 = 0
                if sku_snaps is not None and not sku_snaps.empty:
                    snaps_90 = int((pd.to_datetime(sku_snaps["snapshot_date"]).dt.date >= cutoff_90).sum())
                dq_by_pid[pid] = compute_sku_data_quality(
                    prep_df,
                    unit_cost=float(prod["unit_cost"]),
                    selling_price=float(prod["selling_price"]),
                    data_status=str(prod.get("data_status") or "ACTIVE"),
                    snapshots_count=snaps_90,
                    as_of_date=as_of_date,
                )

                censor_by_pid[pid] = csum
                preprocessed_by_pid[pid] = prep_df

                # 90-day quantities (adjusted if Feature A is on, else raw)
                mask_90 = prep_df["date"] >= cutoff_90
                q_col = "qty_adjusted" if use_censored else "qty_raw"
                qty_90d = prep_df.loc[mask_90, q_col].to_numpy(dtype=float)

                if not sku_sales.empty:
                    rev_90d = float(
                        sku_sales.loc[
                            pd.to_datetime(sku_sales["sale_date"]).dt.date >= cutoff_90,
                            "revenue",
                        ].sum()
                    )
                else:
                    rev_90d = 0.0
                if use_censored:
                    rev_90d += csum.lost_revenue_90d

                seg_input_rows.append(
                    {
                        "product_id": pid,
                        "sku_code": prod["sku_code"],
                        "total_revenue_90d": rev_90d,
                        "quantities_90d": qty_90d,
                    }
                )

            seg_df = segment_skus(
                pd.DataFrame(seg_input_rows),
                a_cutoff=abc_a,
                b_cutoff=abc_b,
                x_max=xyz_x,
                y_max=xyz_y,
            ).set_index("product_id")

            forecast_start = as_of_date + dt.timedelta(days=1)
            forecast_end = as_of_date + dt.timedelta(days=FORECAST_HORIZON_DAYS)
            forecast_dates = [
                forecast_start + dt.timedelta(days=i)
                for i in range(FORECAST_HORIZON_DAYS)
            ]

            from analytics_engine.promo import apply_promo_uplift, load_promo_events

            with engine.connect() as promo_conn:
                promo_events = load_promo_events(promo_conn, forecast_start, forecast_end)

            analytics_upserts: list[dict] = []
            forecast_upserts: list[dict] = []
            skus_processed = 0
            skus_failed = 0
            mapes: list[float] = []
            wapes: list[float] = []

            for prod in products_list:
                pid = prod["product_id"]
                sku_code = prod["sku_code"]
                seg_row = seg_df.loc[pid]
                abc_class = str(seg_row["abc_class"])
                xyz_class = str(seg_row["xyz_class"])
                cv_val = None if pd.isna(seg_row["cv_score"]) else round(float(seg_row["cv_score"]), 4)
                avg_daily = round(float(seg_row["avg_daily_demand"]), 2)
                sigma_daily = float(seg_row["demand_std_dev"])
                rev_90d = round(float(seg_row["total_revenue_90d"]), 2)

                prep_df = preprocessed_by_pid[pid]

                try:
                    fc: ForecastResult = forecast_sku(prep_df)
                    fc = apply_promo_uplift(
                        fc,
                        forecast_dates,
                        product_id=pid,
                        category_id=prod.get("category_id"),
                        events=promo_events,
                    )
                except Exception as exc:
                    logger.exception("Forecast failed for %s; falling back to SMA28: %s", sku_code, exc)
                    try:
                        tail = prep_df["qty_raw"].to_numpy(dtype=float)[-28:]
                        mean_val = max(0.0, float(np.mean(tail))) if tail.size > 0 else 0.0
                        preds = np.full(FORECAST_HORIZON_DAYS, mean_val, dtype=float)
                        half = 1.2816 * sigma_daily
                        fc = ForecastResult(
                            predicted=preds,
                            lower=np.maximum(0.0, preds - half),
                            upper=preds + half,
                            model_used="SMA28",
                            mape=0.0,
                            wape=0.0,
                            baseline_mape=0.0,
                            low_confidence=True,
                        )
                    except Exception as inner_exc:
                        logger.exception("SMA28 fallback also failed for %s: %s", sku_code, inner_exc)
                        skus_failed += 1
                        continue

                if use_lt_var:
                    lt_s = lead_time_stats(po_obs_by_pid.get(pid, []), int(prod["lead_time_days"]))
                    lt_days = lt_s.l_days
                    lt_eff = lt_s.l_eff
                    lt_std = lt_s.sigma_l
                    lt_obs = lt_s.obs
                    ss_method = "LT_VAR"
                else:
                    lt_days = int(prod["lead_time_days"])
                    lt_eff = float(lt_days)
                    lt_std = 0.0
                    lt_obs = 0
                    ss_method = "BASIC"

                inv = compute_all(
                    prod,
                    fc.predicted,
                    sigma_daily=sigma_daily,
                    abc_class=abc_class,
                    lead_time=lt_days,
                    lead_time_eff=lt_eff,
                    sigma_l=lt_std,
                    ss_method=ss_method,
                    order_policy=active_policy,
                    class_z_map=class_z_map,
                    review_cycle_days=review_cycle,
                )
                csum = censor_by_pid[pid]
                final_low_conf = fc.low_confidence or csum.low_confidence

                logger.info(
                    "%s | %s%s | model=%s | MAPE=%.2f%% | cens=%.1f%% | L=%.1f±%.2f | eoq=%d | risk=%s | order=%d",
                    sku_code,
                    abc_class,
                    xyz_class,
                    fc.model_used,
                    fc.mape,
                    csum.censored_pct_90d,
                    lt_eff,
                    lt_std,
                    inv.eoq,
                    inv.risk_status,
                    inv.recommended_order_qty,
                )

                analytics_upserts.append(
                    {
                        "product_id": pid,
                        "abc_class": abc_class,
                        "xyz_class": xyz_class,
                        "total_revenue_90d": rev_90d,
                        "cv_score": cv_val,
                        "avg_daily_demand": avg_daily,
                        "demand_std_dev": round(sigma_daily, 2),
                        "demand_lead_time": inv.demand_lead_time,
                        "demand_60d": inv.demand_60d,
                        "safety_stock": inv.safety_stock,
                        "reorder_point": inv.reorder_point,
                        "recommended_order_qty": inv.recommended_order_qty,
                        "days_until_stockout": inv.days_until_stockout,
                        "risk_status": inv.risk_status,
                        "model_used": fc.model_used,
                        "model_mape": fc.mape,
                        "model_wape": fc.wape,
                        "baseline_mape": fc.baseline_mape,
                        "low_confidence": final_low_conf,
                        "as_of_date": as_of_date,
                        "run_id": run_id,
                        "censored_days_90d": csum.censored_days_90d,
                        "censored_pct_90d": csum.censored_pct_90d,
                        "lost_units_90d": csum.lost_units_90d,
                        "lost_revenue_90d": csum.lost_revenue_90d,
                        "demand_corrected": csum.demand_corrected,
                        "long_stockout": csum.long_stockout,
                        "lead_time_mean": round(lt_eff, 2),
                        "lead_time_std": round(lt_std, 2),
                        "lead_time_obs": lt_obs,
                        "ss_method": inv.ss_method,
                        "eoq": inv.eoq,
                        "order_policy": inv.order_policy,
                        "order_cycle_days": inv.order_cycle_days,
                        "annual_cost_policy": inv.annual_cost_policy,
                        "annual_cost_baseline": inv.annual_cost_baseline,
                        "data_quality_score": dq_by_pid[pid]["score"],
                        "data_quality_tier": dq_by_pid[pid]["tier"],
                        "data_quality_flags": json.dumps(dq_by_pid[pid]["flags"]),
                    }
                )

                for d_idx, f_date in enumerate(forecast_dates):
                    p_val = round(float(fc.predicted[d_idx]), 2)
                    l_val = min(p_val, round(float(fc.lower[d_idx]), 2))
                    u_val = max(p_val, round(float(fc.upper[d_idx]), 2))
                    forecast_upserts.append(
                        {
                            "product_id": pid,
                            "forecast_date": f_date,
                            "predicted_qty": p_val,
                            "lower_bound": l_val,
                            "upper_bound": u_val,
                            "model_used": fc.model_used,
                            "run_id": run_id,
                        }
                    )

                skus_processed += 1
                mapes.append(fc.mape)
                wapes.append(fc.wape)

            duration = round(time.monotonic() - start_ts, 2)
            avg_mape = round(float(np.mean(mapes)), 2) if mapes else None
            avg_wape = round(float(np.mean(wapes)), 2) if wapes else None

            # Persist in one transaction
            with engine.begin() as conn:
                if analytics_upserts:
                    processed_pids = [row["product_id"] for row in analytics_upserts]
                    conn.execute(
                        text(
                            """
                            DELETE FROM demand_forecasts
                            WHERE product_id = ANY(:pids)
                              AND (forecast_date < :f_start OR forecast_date > :f_end)
                            """
                        ),
                        {"pids": processed_pids, "f_start": forecast_start, "f_end": forecast_end},
                    )
                    conn.execute(
                        text(
                            """
                            INSERT INTO demand_forecasts (
                                product_id, forecast_date, predicted_qty, lower_bound,
                                upper_bound, model_used, run_id
                            ) VALUES (
                                :product_id, :forecast_date, :predicted_qty, :lower_bound,
                                :upper_bound, :model_used, :run_id
                            )
                            ON CONFLICT (product_id, forecast_date) DO UPDATE SET
                                predicted_qty = EXCLUDED.predicted_qty,
                                lower_bound   = EXCLUDED.lower_bound,
                                upper_bound   = EXCLUDED.upper_bound,
                                model_used    = EXCLUDED.model_used,
                                generated_at  = CURRENT_TIMESTAMP,
                                run_id        = EXCLUDED.run_id
                            """
                        ),
                        forecast_upserts,
                    )
                    conn.execute(
                        text(
                            """
                            INSERT INTO inventory_analytics (
                                product_id, abc_class, xyz_class, total_revenue_90d, cv_score,
                                avg_daily_demand, demand_std_dev, demand_lead_time, demand_60d,
                                safety_stock, reorder_point, recommended_order_qty,
                                days_until_stockout, risk_status, model_used, model_mape,
                                model_wape, baseline_mape, low_confidence, as_of_date, run_id,
                                censored_days_90d, censored_pct_90d, lost_units_90d,
                                lost_revenue_90d, demand_corrected, long_stockout,
                                lead_time_mean, lead_time_std, lead_time_obs, ss_method,
                                eoq, order_policy, order_cycle_days,
                                annual_cost_policy, annual_cost_baseline,
                                data_quality_score, data_quality_tier, data_quality_flags
                            ) VALUES (
                                :product_id, :abc_class, :xyz_class, :total_revenue_90d, :cv_score,
                                :avg_daily_demand, :demand_std_dev, :demand_lead_time, :demand_60d,
                                :safety_stock, :reorder_point, :recommended_order_qty,
                                :days_until_stockout, :risk_status, :model_used, :model_mape,
                                :model_wape, :baseline_mape, :low_confidence, :as_of_date, :run_id,
                                :censored_days_90d, :censored_pct_90d, :lost_units_90d,
                                :lost_revenue_90d, :demand_corrected, :long_stockout,
                                :lead_time_mean, :lead_time_std, :lead_time_obs, :ss_method,
                                :eoq, :order_policy, :order_cycle_days,
                                :annual_cost_policy, :annual_cost_baseline,
                                :data_quality_score, :data_quality_tier, CAST(:data_quality_flags AS jsonb)
                            )
                            ON CONFLICT (product_id) DO UPDATE SET
                                abc_class             = EXCLUDED.abc_class,
                                xyz_class             = EXCLUDED.xyz_class,
                                total_revenue_90d     = EXCLUDED.total_revenue_90d,
                                cv_score              = EXCLUDED.cv_score,
                                avg_daily_demand      = EXCLUDED.avg_daily_demand,
                                demand_std_dev        = EXCLUDED.demand_std_dev,
                                demand_lead_time      = EXCLUDED.demand_lead_time,
                                demand_60d            = EXCLUDED.demand_60d,
                                safety_stock          = EXCLUDED.safety_stock,
                                reorder_point         = EXCLUDED.reorder_point,
                                recommended_order_qty = EXCLUDED.recommended_order_qty,
                                days_until_stockout   = EXCLUDED.days_until_stockout,
                                risk_status           = EXCLUDED.risk_status,
                                model_used            = EXCLUDED.model_used,
                                model_mape            = EXCLUDED.model_mape,
                                model_wape            = EXCLUDED.model_wape,
                                baseline_mape         = EXCLUDED.baseline_mape,
                                low_confidence        = EXCLUDED.low_confidence,
                                as_of_date            = EXCLUDED.as_of_date,
                                run_id                = EXCLUDED.run_id,
                                censored_days_90d     = EXCLUDED.censored_days_90d,
                                censored_pct_90d      = EXCLUDED.censored_pct_90d,
                                lost_units_90d        = EXCLUDED.lost_units_90d,
                                lost_revenue_90d      = EXCLUDED.lost_revenue_90d,
                                demand_corrected      = EXCLUDED.demand_corrected,
                                long_stockout         = EXCLUDED.long_stockout,
                                lead_time_mean        = EXCLUDED.lead_time_mean,
                                lead_time_std         = EXCLUDED.lead_time_std,
                                lead_time_obs         = EXCLUDED.lead_time_obs,
                                ss_method             = EXCLUDED.ss_method,
                                eoq                   = EXCLUDED.eoq,
                                order_policy          = EXCLUDED.order_policy,
                                order_cycle_days      = EXCLUDED.order_cycle_days,
                                annual_cost_policy    = EXCLUDED.annual_cost_policy,
                                annual_cost_baseline  = EXCLUDED.annual_cost_baseline,
                                data_quality_score    = EXCLUDED.data_quality_score,
                                data_quality_tier     = EXCLUDED.data_quality_tier,
                                data_quality_flags    = EXCLUDED.data_quality_flags,
                                updated_at            = CURRENT_TIMESTAMP
                            """
                        ),
                        analytics_upserts,
                    )

                conn.execute(
                    text(
                        """
                        UPDATE pipeline_runs SET
                            status = 'SUCCESS',
                            finished_at = CURRENT_TIMESTAMP,
                            as_of_date = :as_of_date,
                            skus_processed = :skus_processed,
                            skus_failed = :skus_failed,
                            avg_mape = :avg_mape,
                            avg_wape = :avg_wape,
                            duration_seconds = :duration_seconds
                        WHERE run_id = :run_id
                        """
                    ),
                    {
                        "as_of_date": as_of_date,
                        "skus_processed": skus_processed,
                        "skus_failed": skus_failed,
                        "avg_mape": avg_mape,
                        "avg_wape": avg_wape,
                        "duration_seconds": duration,
                        "run_id": run_id,
                    },
                )

            logger.info(
                "Pipeline run_id=%d SUCCESS: processed=%d, failed=%d, avg_mape=%s, avg_wape=%s, duration=%.2fs",
                run_id,
                skus_processed,
                skus_failed,
                avg_mape,
                avg_wape,
                duration,
            )
            try:
                from analytics_engine.alerts import generate_alerts

                with engine.begin() as alert_conn:
                    created_alerts = generate_alerts(alert_conn, as_of_date)
                logger.info("Generated %d new alerts for as_of_date=%s", created_alerts, as_of_date)
            except Exception as alert_exc:
                logger.warning("Alert generation failed (non-fatal): %s", alert_exc)
            return run_id
        except Exception as exc:
            duration = round(time.monotonic() - start_ts, 2)
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        UPDATE pipeline_runs SET
                            status = 'FAILED',
                            finished_at = CURRENT_TIMESTAMP,
                            duration_seconds = :duration,
                            error_message = :err
                        WHERE run_id = :rid
                        """
                    ),
                    {"duration": duration, "err": str(exc)[:2000], "rid": run_id},
                )
            raise
    finally:
        try:
            lock_conn.execute(
                text("SELECT pg_advisory_unlock(:lock_id)"),
                {"lock_id": ADVISORY_LOCK_ID},
            )
        except Exception:
            pass
        lock_conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SDIFE analytics pipeline.")
    parser.add_argument("--run-id", type=int, default=None, help="Existing pipeline_runs.run_id.")
    args = parser.parse_args()
    try:
        run_pipeline(run_id=args.run_id)
    except PipelineAlreadyRunningError as exc:
        logger.error("%s", exc)
        sys.exit(2)


if __name__ == "__main__":
    main()
