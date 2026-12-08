"""Dashboard summary endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.auth import Actor, require_role
from backend.database import get_db
from backend.schemas import AbcXyzCell, DashboardSummary, LastPipelineRun

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

ALL_CELLS = [f"{a}{x}" for a in ("A", "B", "C") for x in ("X", "Y", "Z")]


@router.get("/summary", response_model=DashboardSummary)
def get_dashboard_summary(
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> DashboardSummary:
    """Return top-level KPIs, 9-cell ABC-XYZ matrix, and latest pipeline run."""
    total_skus = int(db.execute(text("SELECT COUNT(*) FROM products WHERE is_active = TRUE")).scalar_one())

    agg = db.execute(
        text(
            """
            SELECT
                MAX(ia.as_of_date) AS as_of_date,
                COUNT(*) FILTER (WHERE ia.risk_status = 'CRITICAL') AS critical_cnt,
                COUNT(*) FILTER (WHERE ia.risk_status = 'WARNING') AS warning_cnt,
                COUNT(*) FILTER (WHERE ia.risk_status = 'OVERSTOCK') AS overstock_cnt,
                COALESCE(SUM(
                    CASE WHEN ia.risk_status = 'CRITICAL'
                    THEN p.selling_price * GREATEST(0, COALESCE(ia.demand_lead_time, 0) - (p.current_stock + p.on_order_qty))
                    ELSE 0 END
                ), 0) AS lost_sales_val,
                COALESCE(SUM(
                    CASE WHEN ia.risk_status = 'OVERSTOCK'
                    THEN p.unit_cost * GREATEST(0, (p.current_stock + p.on_order_qty) - COALESCE(ia.demand_60d, 0))
                    ELSE 0 END
                ), 0) AS overstock_val,
                AVG(ia.model_mape) AS avg_mape,
                AVG(ia.model_wape) AS avg_wape,
                COALESCE(SUM(ia.lost_revenue_90d), 0) AS hist_lost_sales_90d,
                COUNT(*) FILTER (WHERE COALESCE(ia.censored_days_90d, 0) > 0) AS stockout_skus_90d,
                COALESCE(SUM(GREATEST(0, COALESCE(ia.annual_cost_baseline, 0) - COALESCE(ia.annual_cost_policy, 0))), 0) AS proj_savings,
                AVG(
                    CASE WHEN ia.lead_time_mean > 0 AND ia.lead_time_std IS NOT NULL
                    THEN ia.lead_time_std / ia.lead_time_mean
                    ELSE NULL END
                ) AS avg_lt_cv
            FROM products p
            LEFT JOIN inventory_analytics ia ON ia.product_id = p.product_id
            WHERE p.is_active = TRUE
            """
        )
    ).mappings().one()

    po_agg = db.execute(
        text(
            """
            SELECT
                COUNT(*) AS open_po_count,
                COALESCE(SUM((quantity_ordered - quantity_received) * unit_cost), 0) AS open_po_value
            FROM purchase_orders
            WHERE status = 'OPEN'
            """
        )
    ).mappings().one()

    avg_mape = float(agg["avg_mape"]) if agg["avg_mape"] is not None else None
    avg_wape = float(agg["avg_wape"]) if agg["avg_wape"] is not None else None
    accuracy_pct = (
        round(max(0.0, min(100.0, 100.0 - avg_mape)), 2)
        if avg_mape is not None
        else None
    )

    matrix_rows = db.execute(
        text(
            """
            SELECT
                ia.abc_class || ia.xyz_class AS cell,
                COUNT(*) AS sku_count,
                COALESCE(SUM(ia.total_revenue_90d), 0) AS revenue
            FROM inventory_analytics ia
            JOIN products p ON p.product_id = ia.product_id
            WHERE p.is_active = TRUE
              AND ia.abc_class IS NOT NULL
              AND ia.xyz_class IS NOT NULL
            GROUP BY ia.abc_class, ia.xyz_class
            """
        )
    ).mappings().all()

    by_cell = {r["cell"]: (int(r["sku_count"]), float(r["revenue"])) for r in matrix_rows}
    total_rev = sum(rev for _, rev in by_cell.values())

    matrix: list[AbcXyzCell] = []
    for cell in ALL_CELLS:
        cnt, rev = by_cell.get(cell, (0, 0.0))
        share = round((rev / total_rev) * 100.0, 2) if total_rev > 0 else 0.0
        matrix.append(
            AbcXyzCell(
                cell=cell,
                sku_count=cnt,
                revenue=round(rev, 2),
                revenue_share_pct=share,
            )
        )

    last_run_row = db.execute(
        text(
            """
            SELECT run_id, status, finished_at
            FROM pipeline_runs
            ORDER BY run_id DESC
            LIMIT 1
            """
        )
    ).mappings().first()

    last_run = (
        LastPipelineRun(
            run_id=int(last_run_row["run_id"]),
            status=str(last_run_row["status"]),
            finished_at=last_run_row["finished_at"],
        )
        if last_run_row is not None
        else None
    )

    return DashboardSummary(
        as_of_date=agg["as_of_date"],
        total_skus=total_skus,
        critical_stockout_count=int(agg["critical_cnt"] or 0),
        warning_restock_count=int(agg["warning_cnt"] or 0),
        overstock_count=int(agg["overstock_cnt"] or 0),
        potential_lost_sales_value=round(float(agg["lost_sales_val"] or 0.0), 2),
        overstock_capital_tied=round(float(agg["overstock_val"] or 0.0), 2),
        avg_model_mape=round(avg_mape, 2) if avg_mape is not None else None,
        avg_model_wape=round(avg_wape, 2) if avg_wape is not None else None,
        forecast_accuracy_pct=accuracy_pct,
        abc_xyz_matrix=matrix,
        last_pipeline_run=last_run,
        historical_lost_sales_value_90d=round(float(agg["hist_lost_sales_90d"] or 0.0), 2),
        skus_with_stockout_90d=int(agg["stockout_skus_90d"] or 0),
        projected_annual_savings=round(float(agg["proj_savings"] or 0.0), 2),
        avg_lead_time_cv=round(float(agg["avg_lt_cv"]), 4) if agg["avg_lt_cv"] is not None else None,
        open_po_count=int(po_agg["open_po_count"] or 0),
        open_po_value=round(float(po_agg["open_po_value"] or 0.0), 2),
    )
