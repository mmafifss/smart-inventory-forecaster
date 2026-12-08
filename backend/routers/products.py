"""Product listing, forecast detail, and What-If simulation endpoints."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from analytics_engine import config as ae_config
from analytics_engine.censoring import correct_censored
from analytics_engine.inventory_math import compute_all
from analytics_engine.preprocessing import preprocess_sku
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.schemas import (
    DemandAdjustmentPoint,
    ForecastPoint,
    HistoricalPoint,
    InventoryProjectionPoint,
    LeadTimeHistogramBin,
    LeadTimeHistoryItem,
    ProductForecastResponse,
    ProductItem,
    ProductLeadTimeResponse,
    ProductsResponse,
    SimulateRequest,
    SimulateResponse,
    SimulationDelta,
    SimulationMetrics,
)

router = APIRouter(prefix="/api/products", tags=["products"])

SORT_COLUMNS = {
    "sku_code": "p.sku_code",
    "risk_status": "CASE ia.risk_status WHEN 'CRITICAL' THEN 1 WHEN 'WARNING' THEN 2 WHEN 'OVERSTOCK' THEN 3 WHEN 'HEALTHY' THEN 4 ELSE 5 END",
    "days_until_stockout": "ia.days_until_stockout",
    "recommended_order_qty": "ia.recommended_order_qty",
    "total_revenue_90d": "ia.total_revenue_90d",
}


def _row_to_product_item(row: dict) -> ProductItem:
    return ProductItem(
        product_id=int(row["product_id"]),
        sku_code=str(row["sku_code"]),
        product_name=str(row["product_name"]),
        category=str(row["category"]),
        category_id=int(row["category_id"]) if row.get("category_id") is not None else None,
        supplier_id=int(row["supplier_id"]) if row.get("supplier_id") is not None else None,
        supplier_name=row.get("supplier_name"),
        is_active=bool(row.get("is_active") if row.get("is_active") is not None else True),
        unit_cost=float(row["unit_cost"]),
        selling_price=float(row["selling_price"]),
        current_stock=int(row["current_stock"]),
        on_order_qty=int(row["on_order_qty"]),
        lead_time_days=int(row["lead_time_days"]),
        min_order_qty=int(row["min_order_qty"]),
        abc_class=row.get("abc_class"),
        xyz_class=row.get("xyz_class"),
        total_revenue_90d=float(row["total_revenue_90d"]) if row.get("total_revenue_90d") is not None else None,
        cv_score=float(row["cv_score"]) if row.get("cv_score") is not None else None,
        avg_daily_demand=float(row["avg_daily_demand"]) if row.get("avg_daily_demand") is not None else None,
        demand_std_dev=float(row["demand_std_dev"]) if row.get("demand_std_dev") is not None else None,
        demand_lead_time=float(row["demand_lead_time"]) if row.get("demand_lead_time") is not None else None,
        demand_60d=float(row["demand_60d"]) if row.get("demand_60d") is not None else None,
        safety_stock=int(row["safety_stock"]) if row.get("safety_stock") is not None else None,
        reorder_point=int(row["reorder_point"]) if row.get("reorder_point") is not None else None,
        recommended_order_qty=int(row["recommended_order_qty"]) if row.get("recommended_order_qty") is not None else None,
        days_until_stockout=int(row["days_until_stockout"]) if row.get("days_until_stockout") is not None else None,
        risk_status=row.get("risk_status"),
        model_used=row.get("model_used"),
        model_mape=float(row["model_mape"]) if row.get("model_mape") is not None else None,
        model_wape=float(row["model_wape"]) if row.get("model_wape") is not None else None,
        baseline_mape=float(row["baseline_mape"]) if row.get("baseline_mape") is not None else None,
        low_confidence=bool(row.get("low_confidence") or False),
        as_of_date=row.get("as_of_date"),
        order_multiple=int(row.get("order_multiple") or 1),
        ordering_cost=float(row.get("ordering_cost") if row.get("ordering_cost") is not None else 25.0),
        holding_cost_rate=float(row.get("holding_cost_rate") if row.get("holding_cost_rate") is not None else 0.20),
        lead_time_mean=float(row["lead_time_mean"]) if row.get("lead_time_mean") is not None else None,
        lead_time_std=float(row["lead_time_std"]) if row.get("lead_time_std") is not None else None,
        lead_time_obs=int(row["lead_time_obs"]) if row.get("lead_time_obs") is not None else None,
        ss_method=row.get("ss_method"),
        eoq=int(row["eoq"]) if row.get("eoq") is not None else None,
        order_policy=row.get("order_policy"),
        order_cycle_days=float(row["order_cycle_days"]) if row.get("order_cycle_days") is not None else None,
        annual_cost_policy=float(row["annual_cost_policy"]) if row.get("annual_cost_policy") is not None else None,
        annual_cost_baseline=float(row["annual_cost_baseline"]) if row.get("annual_cost_baseline") is not None else None,
        censored_days_90d=int(row["censored_days_90d"]) if row.get("censored_days_90d") is not None else None,
        censored_pct_90d=float(row["censored_pct_90d"]) if row.get("censored_pct_90d") is not None else None,
        lost_units_90d=float(row["lost_units_90d"]) if row.get("lost_units_90d") is not None else None,
        lost_revenue_90d=float(row["lost_revenue_90d"]) if row.get("lost_revenue_90d") is not None else None,
        demand_corrected=bool(row.get("demand_corrected") or False),
        long_stockout=bool(row.get("long_stockout") or False),
        data_status=str(row.get("data_status") or "ACTIVE"),
        data_quality_score=int(row["data_quality_score"]) if row.get("data_quality_score") is not None else None,
        data_quality_tier=row.get("data_quality_tier"),
        data_quality_flags=list(row.get("data_quality_flags") or []),
    )


@router.get("", response_model=ProductsResponse)
def list_products(
    category: str | None = None,
    supplier_id: int | None = None,
    risk_status: str | None = None,
    abc_class: str | None = None,
    xyz_class: str | None = None,
    search: str | None = None,
    needs_reorder: bool | None = None,
    stockout_history: bool | None = None,
    include_inactive: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    sort_by: Literal[
        "sku_code",
        "risk_status",
        "days_until_stockout",
        "recommended_order_qty",
        "total_revenue_90d",
    ] | None = None,
    sort_dir: Literal["asc", "desc"] = "asc",
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> ProductsResponse:
    """List products joined with inventory analytics, with filtering, sorting, and pagination."""
    clauses: list[str] = []
    params: dict = {}

    if category:
        clauses.append("p.category = :category")
        params["category"] = category
    if supplier_id is not None:
        clauses.append("p.supplier_id = :supplier_id")
        params["supplier_id"] = supplier_id
    if risk_status:
        clauses.append("ia.risk_status = :risk_status")
        params["risk_status"] = risk_status
    if abc_class:
        clauses.append("ia.abc_class = :abc_class")
        params["abc_class"] = abc_class
    if xyz_class:
        clauses.append("ia.xyz_class = :xyz_class")
        params["xyz_class"] = xyz_class
    if search:
        clauses.append("(p.sku_code ILIKE :search OR p.product_name ILIKE :search)")
        params["search"] = f"%{search}%"
    if needs_reorder is True:
        clauses.append("COALESCE(ia.recommended_order_qty, 0) > 0")
    elif needs_reorder is False:
        clauses.append("COALESCE(ia.recommended_order_qty, 0) = 0")
    if stockout_history is True:
        clauses.append("COALESCE(ia.censored_days_90d, 0) > 0")
    if not include_inactive:
        clauses.append("p.is_active = TRUE")

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""

    total = int(
        db.execute(
            text(
                f"""
                SELECT COUNT(*)
                FROM products p
                LEFT JOIN inventory_analytics ia ON ia.product_id = p.product_id
                {where_sql}
                """
            ),
            params,
        ).scalar_one()
    )

    if sort_by is None:
        order_sql = (
            "CASE ia.risk_status WHEN 'CRITICAL' THEN 1 WHEN 'WARNING' THEN 2 "
            "WHEN 'OVERSTOCK' THEN 3 WHEN 'HEALTHY' THEN 4 ELSE 5 END ASC, "
            "ia.days_until_stockout ASC NULLS LAST, p.product_id ASC"
        )
    else:
        col_expr = SORT_COLUMNS[sort_by]
        direction = "DESC" if sort_dir == "desc" else "ASC"
        order_sql = f"{col_expr} {direction} NULLS LAST, p.product_id ASC"

    offset = (page - 1) * page_size
    params["limit"] = page_size
    params["offset"] = offset

    rows = db.execute(
        text(
            f"""
            SELECT
                p.product_id, p.sku_code, p.product_name, p.category, p.category_id,
                p.supplier_id, s.supplier_name, p.is_active,
                p.unit_cost, p.selling_price, p.current_stock,
                COALESCE(vo.on_order_qty, p.on_order_qty) AS on_order_qty,
                p.lead_time_days, p.min_order_qty,
                p.order_multiple, p.ordering_cost, p.holding_cost_rate,
                ia.abc_class, ia.xyz_class, ia.total_revenue_90d, ia.cv_score,
                ia.avg_daily_demand, ia.demand_std_dev, ia.demand_lead_time,
                ia.demand_60d, ia.safety_stock, ia.reorder_point,
                ia.recommended_order_qty, ia.days_until_stockout, ia.risk_status,
                ia.model_used, ia.model_mape, ia.model_wape, ia.baseline_mape,
                ia.low_confidence, ia.as_of_date,
                ia.lead_time_mean, ia.lead_time_std, ia.lead_time_obs, ia.ss_method,
                ia.eoq, ia.order_policy, ia.order_cycle_days,
                ia.annual_cost_policy, ia.annual_cost_baseline,
                ia.censored_days_90d, ia.censored_pct_90d, ia.lost_units_90d,
                ia.lost_revenue_90d, ia.demand_corrected, ia.long_stockout,
                COALESCE(p.data_status, 'ACTIVE') AS data_status,
                ia.data_quality_score, ia.data_quality_tier, ia.data_quality_flags
            FROM products p
            LEFT JOIN inventory_analytics ia ON ia.product_id = p.product_id
            LEFT JOIN v_on_order vo ON vo.product_id = p.product_id
            LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
            {where_sql}
            ORDER BY {order_sql}
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings().all()

    return ProductsResponse(
        items=[_row_to_product_item(dict(r)) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/categories", response_model=list[str])
def list_categories(
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[str]:
    """Return sorted distinct active product categories."""
    rows = db.execute(
        text("SELECT DISTINCT category FROM products WHERE is_active = TRUE ORDER BY category ASC")
    ).scalars().all()
    return [str(c) for c in rows]


@router.get("/{product_id}/forecast", response_model=ProductForecastResponse)
def get_product_forecast(
    product_id: int,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> ProductForecastResponse:
    """Return product metadata/analytics, 60-day historical sales, 60-day forecast, and stock projection."""
    row = db.execute(
        text(
            """
            SELECT
                p.product_id, p.sku_code, p.product_name, p.category, p.category_id,
                p.supplier_id, s.supplier_name, p.is_active,
                p.unit_cost, p.selling_price, p.current_stock,
                COALESCE(vo.on_order_qty, p.on_order_qty) AS on_order_qty,
                p.lead_time_days, p.min_order_qty,
                p.order_multiple, p.ordering_cost, p.holding_cost_rate,
                ia.abc_class, ia.xyz_class, ia.total_revenue_90d, ia.cv_score,
                ia.avg_daily_demand, ia.demand_std_dev, ia.demand_lead_time,
                ia.demand_60d, ia.safety_stock, ia.reorder_point,
                ia.recommended_order_qty, ia.days_until_stockout, ia.risk_status,
                ia.model_used, ia.model_mape, ia.model_wape, ia.baseline_mape,
                ia.low_confidence, ia.as_of_date,
                ia.lead_time_mean, ia.lead_time_std, ia.lead_time_obs, ia.ss_method,
                ia.eoq, ia.order_policy, ia.order_cycle_days,
                ia.annual_cost_policy, ia.annual_cost_baseline,
                ia.censored_days_90d, ia.censored_pct_90d, ia.lost_units_90d,
                ia.lost_revenue_90d, ia.demand_corrected, ia.long_stockout,
                COALESCE(p.data_status, 'ACTIVE') AS data_status,
                ia.data_quality_score, ia.data_quality_tier, ia.data_quality_flags
            FROM products p
            LEFT JOIN inventory_analytics ia ON ia.product_id = p.product_id
            LEFT JOIN v_on_order vo ON vo.product_id = p.product_id
            LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE p.product_id = :pid
            """
        ),
        {"pid": product_id},
    ).mappings().first()

    if row is None:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")

    product = _row_to_product_item(dict(row))

    as_of_date = product.as_of_date or db.execute(text("SELECT MAX(sale_date) FROM daily_sales")).scalar_one()
    historical: list[HistoricalPoint] = []
    if as_of_date is not None:
        hist_start = as_of_date - dt.timedelta(days=59)
        sales_rows = db.execute(
            text(
                """
                SELECT sale_date, quantity_sold, is_promo
                FROM daily_sales
                WHERE product_id = :pid AND sale_date >= :start_date AND sale_date <= :end_date
                ORDER BY sale_date ASC
                """
            ),
            {"pid": product_id, "start_date": hist_start, "end_date": as_of_date},
        ).mappings().all()
        by_date = {r["sale_date"]: (int(r["quantity_sold"]), bool(r["is_promo"])) for r in sales_rows}
        for i in range(60):
            d = hist_start + dt.timedelta(days=i)
            qty, promo = by_date.get(d, (0, False))
            historical.append(HistoricalPoint(date=d, quantity_sold=qty, is_promo=promo))

    fc_rows = db.execute(
        text(
            """
            SELECT forecast_date, predicted_qty, lower_bound, upper_bound
            FROM demand_forecasts
            WHERE product_id = :pid
            ORDER BY forecast_date ASC
            """
        ),
        {"pid": product_id},
    ).mappings().all()

    forecast: list[ForecastPoint] = []
    projection: list[InventoryProjectionPoint] = []
    cum_pred = 0.0
    position = float(product.current_stock + product.on_order_qty)

    for r in fc_rows:
        pred = float(r["predicted_qty"])
        cum_pred += pred
        forecast.append(
            ForecastPoint(
                date=r["forecast_date"],
                predicted_qty=pred,
                lower_bound=float(r["lower_bound"]),
                upper_bound=float(r["upper_bound"]),
            )
        )
        projection.append(
            InventoryProjectionPoint(
                date=r["forecast_date"],
                projected_stock=round(max(0.0, position - cum_pred), 2),
            )
        )

    return ProductForecastResponse(
        product=product,
        historical=historical,
        forecast=forecast,
        inventory_projection=projection,
    )


@router.post("/{product_id}/simulate", response_model=SimulateResponse)
def simulate_product_inventory(
    product_id: int,
    payload: SimulateRequest,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> SimulateResponse:
    """Run What-If inventory simulation using analytics_engine.inventory_math (read-only)."""
    row = db.execute(
        text(
            """
            SELECT
                p.product_id, p.current_stock,
                COALESCE(vo.on_order_qty, p.on_order_qty) AS on_order_qty,
                p.lead_time_days, p.min_order_qty,
                p.unit_cost, p.order_multiple, p.ordering_cost, p.holding_cost_rate,
                ia.abc_class, ia.demand_std_dev,
                ia.lead_time_mean, ia.lead_time_std, ia.order_policy
            FROM products p
            INNER JOIN inventory_analytics ia ON ia.product_id = p.product_id
            LEFT JOIN v_on_order vo ON vo.product_id = p.product_id
            WHERE p.product_id = :pid
            """
        ),
        {"pid": product_id},
    ).mappings().first()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"Product {product_id} or its analytics not found",
        )

    fc_vals = db.execute(
        text(
            """
            SELECT predicted_qty
            FROM demand_forecasts
            WHERE product_id = :pid
            ORDER BY forecast_date ASC
            """
        ),
        {"pid": product_id},
    ).scalars().all()

    forecast = [float(v) for v in fc_vals]
    sigma_daily = float(row["demand_std_dev"] or 0.0)
    abc_class = str(row["abc_class"] or "C")
    prod_dict = {
        **dict(row),
        "unit_cost": float(row["unit_cost"]),
        "ordering_cost": float(row["ordering_cost"]),
        "holding_cost_rate": float(row["holding_cost_rate"]),
        "order_multiple": int(row["order_multiple"]),
    }

    base_l_eff = float(row["lead_time_mean"]) if row["lead_time_mean"] is not None else float(row["lead_time_days"])
    base_sigma_l = float(row["lead_time_std"]) if row["lead_time_std"] is not None else 0.0
    base_policy = str(row["order_policy"] or ae_config.ORDER_POLICY)

    sim_sigma_l = payload.lead_time_std_days if payload.lead_time_std_days is not None else base_sigma_l
    sim_policy = payload.order_policy if payload.order_policy is not None else base_policy
    uplift_mult = max(0.0, 1.0 + payload.promo_uplift_pct / 100.0)
    sim_forecast = [max(0.0, v * uplift_mult) for v in forecast]
    sim_sigma_daily = sigma_daily * max(1.0, uplift_mult)

    base_res = compute_all(
        prod_dict,
        forecast,
        sigma_daily=sigma_daily,
        abc_class=abc_class,
        lead_time_eff=base_l_eff,
        sigma_l=base_sigma_l,
        order_policy=base_policy,
    )
    sim_res = compute_all(
        prod_dict,
        sim_forecast,
        sigma_daily=sim_sigma_daily,
        abc_class=abc_class,
        lead_time=payload.lead_time_days,
        z=payload.service_level_z,
        stock_override=payload.current_stock_override,
        sigma_l=sim_sigma_l,
        order_policy=sim_policy,
    )

    baseline = SimulationMetrics(
        safety_stock=base_res.safety_stock,
        reorder_point=base_res.reorder_point,
        recommended_order_qty=base_res.recommended_order_qty,
        risk_status=base_res.risk_status,
        days_until_stockout=base_res.days_until_stockout,
        demand_lead_time=base_res.demand_lead_time,
        eoq=base_res.eoq,
        order_cycle_days=base_res.order_cycle_days,
        annual_cost_policy=base_res.annual_cost_policy,
    )
    simulated = SimulationMetrics(
        safety_stock=sim_res.safety_stock,
        reorder_point=sim_res.reorder_point,
        recommended_order_qty=sim_res.recommended_order_qty,
        risk_status=sim_res.risk_status,
        days_until_stockout=sim_res.days_until_stockout,
        demand_lead_time=sim_res.demand_lead_time,
        eoq=sim_res.eoq,
        order_cycle_days=sim_res.order_cycle_days,
        annual_cost_policy=sim_res.annual_cost_policy,
    )

    if base_res.days_until_stockout is not None and sim_res.days_until_stockout is not None:
        stockout_delta: int | None = sim_res.days_until_stockout - base_res.days_until_stockout
    else:
        stockout_delta = None

    if base_res.order_cycle_days is not None and sim_res.order_cycle_days is not None:
        cycle_delta: float | None = round(sim_res.order_cycle_days - base_res.order_cycle_days, 1)
    else:
        cycle_delta = None

    risk_delta = (
        f"{base_res.risk_status} -> {sim_res.risk_status}"
        if base_res.risk_status != sim_res.risk_status
        else sim_res.risk_status
    )

    delta = SimulationDelta(
        safety_stock=sim_res.safety_stock - base_res.safety_stock,
        reorder_point=sim_res.reorder_point - base_res.reorder_point,
        recommended_order_qty=sim_res.recommended_order_qty - base_res.recommended_order_qty,
        risk_status=risk_delta,
        days_until_stockout=stockout_delta,
        demand_lead_time=round(sim_res.demand_lead_time - base_res.demand_lead_time, 2),
        eoq=sim_res.eoq - base_res.eoq,
        order_cycle_days=cycle_delta,
        annual_cost_policy=round(sim_res.annual_cost_policy - base_res.annual_cost_policy, 2),
    )

    return SimulateResponse(baseline=baseline, simulated=simulated, delta=delta)


@router.get("/{product_id}/demand-adjustment", response_model=list[DemandAdjustmentPoint])
def get_demand_adjustment(
    product_id: int,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[DemandAdjustmentPoint]:
    """[P2] Return last 90 days of raw vs stockout-adjusted daily demand."""
    import pandas as pd

    prod = db.execute(
        text("SELECT product_id, sku_code FROM products WHERE product_id = :pid"),
        {"pid": product_id},
    ).mappings().first()
    if prod is None:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")

    as_of = db.execute(text("SELECT MAX(sale_date) FROM daily_sales")).scalar_one()
    if as_of is None:
        return []

    win_start = as_of - dt.timedelta(days=364)
    sales_rows = db.execute(
        text(
            """
            SELECT sale_date, quantity_sold, is_promo
            FROM daily_sales
            WHERE product_id = :pid AND sale_date >= :s AND sale_date <= :e
            ORDER BY sale_date
            """
        ),
        {"pid": product_id, "s": win_start, "e": as_of},
    ).mappings().all()
    snaps_rows = db.execute(
        text(
            """
            SELECT snapshot_date, end_stock
            FROM inventory_snapshots
            WHERE product_id = :pid AND snapshot_date >= :s AND snapshot_date <= :e
            ORDER BY snapshot_date
            """
        ),
        {"pid": product_id, "s": win_start, "e": as_of},
    ).mappings().all()

    prep = preprocess_sku(pd.DataFrame([dict(r) for r in sales_rows]), as_of_date=as_of, sku_code=prod["sku_code"])
    adj = correct_censored(prep, pd.DataFrame([dict(r) for r in snaps_rows]))

    cutoff_90 = as_of - dt.timedelta(days=89)
    recent = adj[adj["date"] >= cutoff_90]
    return [
        DemandAdjustmentPoint(
            date=row["date"],
            qty_raw=float(row["qty_raw"]),
            qty_adjusted=float(row["qty_adjusted"]),
            censored=bool(row["censored"]),
            end_stock=None if pd.isna(row["end_stock"]) else int(row["end_stock"]),
        )
        for _, row in recent.iterrows()
    ]


@router.get("/{product_id}/lead-time", response_model=ProductLeadTimeResponse)
def get_product_lead_time(
    product_id: int,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> ProductLeadTimeResponse:
    """[P2] Return configured vs empirical lead-time stats, PO history, and histogram."""
    row = db.execute(
        text(
            """
            SELECT p.lead_time_days, ia.lead_time_mean, ia.lead_time_std, ia.lead_time_obs
            FROM products p
            LEFT JOIN inventory_analytics ia ON ia.product_id = p.product_id
            WHERE p.product_id = :pid
            """
        ),
        {"pid": product_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")

    po_rows = db.execute(
        text(
            """
            SELECT po_id, order_date, received_date, actual_lead_time_days
            FROM purchase_orders
            WHERE product_id = :pid
              AND status = 'RECEIVED'
              AND actual_lead_time_days IS NOT NULL
            ORDER BY received_date DESC, po_id DESC
            LIMIT 12
            """
        ),
        {"pid": product_id},
    ).mappings().all()

    hist_counts: dict[int, int] = {}
    history: list[LeadTimeHistoryItem] = []
    for r in po_rows:
        lt_d = int(r["actual_lead_time_days"])
        hist_counts[lt_d] = hist_counts.get(lt_d, 0) + 1
        history.append(
            LeadTimeHistoryItem(
                po_id=int(r["po_id"]),
                order_date=r["order_date"],
                received_date=r["received_date"],
                actual_lead_time_days=lt_d,
            )
        )

    histogram = [
        LeadTimeHistogramBin(days=d, count=hist_counts[d])
        for d in sorted(hist_counts.keys())
    ]

    l_conf = int(row["lead_time_days"])
    return ProductLeadTimeResponse(
        configured_lead_time=l_conf,
        lead_time_mean=float(row["lead_time_mean"]) if row["lead_time_mean"] is not None else float(l_conf),
        lead_time_std=float(row["lead_time_std"]) if row["lead_time_std"] is not None else 0.0,
        observations=int(row["lead_time_obs"]) if row["lead_time_obs"] is not None else len(history),
        history=history,
        histogram=histogram,
    )
