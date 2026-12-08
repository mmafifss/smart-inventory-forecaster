"""[P5-RPT-01] Executive Summary & CSV/HTML Export endpoints."""

from __future__ import annotations

import csv
import datetime as dt
import html
import io
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from analytics_engine.settings_loader import load_runtime_settings
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.routers.batches import get_batches_summary
from backend.routers.suppliers import get_supplier_scorecard
from backend.schemas import (
    ExecutiveKpisOut,
    ExecutiveReportResponse,
    ExecutiveSkuItem,
)

router = APIRouter(prefix="/api/reports/executive", tags=["reports"])


def _build_executive_report(db: Session) -> ExecutiveReportResponse:
    s = load_runtime_settings(db)
    currency_code = str(s.get("currency_code") or "USD")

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
                    CASE WHEN ia.risk_status IN ('CRITICAL', 'WARNING')
                         THEN GREATEST(0, COALESCE(ia.demand_lead_time, 0) - p.current_stock) * p.selling_price
                         ELSE 0 END
                ), 0) AS lost_sales_val,
                COALESCE(SUM(
                    CASE WHEN ia.risk_status = 'OVERSTOCK'
                         THEN p.current_stock * p.unit_cost
                         ELSE 0 END
                ), 0) AS overstock_val
            FROM inventory_analytics ia
            JOIN products p ON p.product_id = ia.product_id
            WHERE p.is_active = TRUE
            """
        )
    ).mappings().one()

    po_agg = db.execute(
        text(
            """
            SELECT COUNT(*) FILTER (WHERE status = 'OPEN') AS open_cnt,
                   COALESCE(SUM(quantity_ordered * unit_cost) FILTER (WHERE status = 'OPEN'), 0) AS open_val,
                   COUNT(*) FILTER (WHERE status = 'PENDING_APPROVAL') AS pending_cnt
            FROM purchase_orders
            """
        )
    ).mappings().one()

    unread_alerts = int(db.execute(text("SELECT COUNT(*) FROM alerts WHERE is_read = FALSE")).scalar_one())
    batch_sum = get_batches_summary(db=db)
    scorecard = get_supplier_scorecard(db=db)
    otif_vals = [sc.otif_rate_pct for sc in scorecard if sc.otif_rate_pct is not None]
    avg_otif = round(sum(otif_vals) / len(otif_vals), 2) if otif_vals else None

    crit_rows = db.execute(
        text(
            """
            SELECT p.product_id, p.sku_code, p.product_name, p.category,
                   p.current_stock, COALESCE(vo.on_order_qty, p.on_order_qty) AS on_order_qty,
                   ia.days_until_stockout, COALESCE(ia.recommended_order_qty, 0) AS recommended_order_qty,
                   ia.risk_status, p.unit_cost,
                   (p.current_stock * p.unit_cost) AS tied_capital
            FROM products p
            JOIN inventory_analytics ia ON ia.product_id = p.product_id
            LEFT JOIN v_on_order vo ON vo.product_id = p.product_id
            WHERE p.is_active = TRUE AND ia.risk_status IN ('CRITICAL', 'WARNING')
            ORDER BY CASE ia.risk_status WHEN 'CRITICAL' THEN 1 ELSE 2 END,
                     ia.days_until_stockout ASC NULLS LAST
            LIMIT 15
            """
        )
    ).mappings().all()

    over_rows = db.execute(
        text(
            """
            SELECT p.product_id, p.sku_code, p.product_name, p.category,
                   p.current_stock, COALESCE(vo.on_order_qty, p.on_order_qty) AS on_order_qty,
                   ia.days_until_stockout, COALESCE(ia.recommended_order_qty, 0) AS recommended_order_qty,
                   ia.risk_status, p.unit_cost,
                   (p.current_stock * p.unit_cost) AS tied_capital
            FROM products p
            JOIN inventory_analytics ia ON ia.product_id = p.product_id
            LEFT JOIN v_on_order vo ON vo.product_id = p.product_id
            WHERE p.is_active = TRUE AND ia.risk_status = 'OVERSTOCK'
            ORDER BY (p.current_stock * p.unit_cost) DESC
            LIMIT 10
            """
        )
    ).mappings().all()

    def _to_sku(r: dict) -> ExecutiveSkuItem:
        return ExecutiveSkuItem(
            product_id=int(r["product_id"]),
            sku_code=str(r["sku_code"]),
            product_name=str(r["product_name"]),
            category=str(r["category"]),
            current_stock=int(r["current_stock"]),
            on_order_qty=int(r["on_order_qty"] or 0),
            days_until_stockout=int(r["days_until_stockout"]) if r["days_until_stockout"] is not None else None,
            recommended_order_qty=int(r["recommended_order_qty"] or 0),
            risk_status=r["risk_status"],
            unit_cost=float(r["unit_cost"]),
            tied_capital=round(float(r["tied_capital"] or 0.0), 2),
        )

    return ExecutiveReportResponse(
        generated_at=dt.datetime.now(dt.timezone.utc),
        as_of_date=agg["as_of_date"],
        currency_code=currency_code,
        kpis=ExecutiveKpisOut(
            total_skus=total_skus,
            critical_count=int(agg["critical_cnt"] or 0),
            warning_count=int(agg["warning_cnt"] or 0),
            overstock_count=int(agg["overstock_cnt"] or 0),
            potential_lost_sales_value=round(float(agg["lost_sales_val"] or 0.0), 2),
            overstock_capital_tied=round(float(agg["overstock_val"] or 0.0), 2),
            open_po_count=int(po_agg["open_cnt"] or 0),
            open_po_value=round(float(po_agg["open_val"] or 0.0), 2),
            unread_alerts_count=unread_alerts,
            avg_otif_pct=avg_otif,
            pending_approval_po_count=int(po_agg["pending_cnt"] or 0),
            expiring_soon_batches=batch_sum.expiring_soon_batches + batch_sum.expired_batches,
            capital_at_expiry_risk=batch_sum.capital_at_expiry_risk,
        ),
        top_critical_skus=[_to_sku(dict(r)) for r in crit_rows],
        top_overstock_skus=[_to_sku(dict(r)) for r in over_rows],
        supplier_scorecard=scorecard,
    )


@router.get("/summary", response_model=ExecutiveReportResponse)
def get_executive_summary(
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> ExecutiveReportResponse:
    return _build_executive_report(db)


@router.get("/export")
def export_executive_report(
    format: Literal["csv", "html"] = Query(default="csv"),
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> Response:
    rpt = _build_executive_report(db)
    date_tag = (rpt.as_of_date or dt.date.today()).isoformat()

    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["SDIFE Executive Report", f"As Of: {date_tag}", f"Currency: {rpt.currency_code}"])
        w.writerow([])
        w.writerow(["SECTION", "METRIC", "VALUE"])
        w.writerow(["KPI", "Total Active SKUs", rpt.kpis.total_skus])
        w.writerow(["KPI", "Critical SKUs", rpt.kpis.critical_count])
        w.writerow(["KPI", "Warning SKUs", rpt.kpis.warning_count])
        w.writerow(["KPI", "Overstock SKUs", rpt.kpis.overstock_count])
        w.writerow(["KPI", "Potential Lost Sales Value", rpt.kpis.potential_lost_sales_value])
        w.writerow(["KPI", "Overstock Capital Tied", rpt.kpis.overstock_capital_tied])
        w.writerow(["KPI", "Open POs", rpt.kpis.open_po_count])
        w.writerow(["KPI", "Pending Approval POs", rpt.kpis.pending_approval_po_count])
        w.writerow(["KPI", "Open PO Value", rpt.kpis.open_po_value])
        w.writerow(["KPI", "Unread Alerts", rpt.kpis.unread_alerts_count])
        w.writerow(["KPI", "Expiring/Expired Batches", rpt.kpis.expiring_soon_batches])
        w.writerow(["KPI", "Capital at Expiry Risk", rpt.kpis.capital_at_expiry_risk])
        w.writerow(["KPI", "Avg Supplier OTIF %", rpt.kpis.avg_otif_pct if rpt.kpis.avg_otif_pct is not None else ""])
        w.writerow([])
        w.writerow(["CRITICAL_RESTOCK", "SKU", "Product Name", "Category", "Stock", "On Order", "Days Left", "Recommended Qty", "Status"])
        for sku in rpt.top_critical_skus:
            w.writerow([
                "CRITICAL_RESTOCK",
                sku.sku_code,
                sku.product_name,
                sku.category,
                sku.current_stock,
                sku.on_order_qty,
                sku.days_until_stockout if sku.days_until_stockout is not None else "",
                sku.recommended_order_qty,
                sku.risk_status or "",
            ])
        w.writerow([])
        w.writerow(["SUPPLIER_SCORECARD", "Code", "Supplier", "SKUs", "Received POs", "OTIF %", "On-Time %", "In-Full %", "Total Spend"])
        for sc in rpt.supplier_scorecard:
            w.writerow([
                "SUPPLIER_SCORECARD",
                sc.supplier_code,
                sc.supplier_name,
                sc.active_sku_count,
                sc.total_received_pos,
                sc.otif_rate_pct if sc.otif_rate_pct is not None else "",
                sc.on_time_rate_pct if sc.on_time_rate_pct is not None else "",
                sc.in_full_rate_pct if sc.in_full_rate_pct is not None else "",
                sc.total_spend,
            ])
        csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="sdife_executive_report_{date_tag}.csv"'},
        )

    crit_trs = "".join(
        f"<tr><td>{html.escape(s.sku_code)}</td><td>{html.escape(s.product_name)}</td>"
        f"<td>{html.escape(s.category)}</td><td class='num'>{s.current_stock}</td>"
        f"<td class='num'>{s.days_until_stockout if s.days_until_stockout is not None else '-'}</td>"
        f"<td class='num'>{s.recommended_order_qty}</td><td>{html.escape(s.risk_status or '')}</td></tr>"
        for s in rpt.top_critical_skus
    )
    sup_trs = "".join(
        f"<tr><td>{html.escape(sc.supplier_code)}</td><td>{html.escape(sc.supplier_name)}</td>"
        f"<td class='num'>{sc.active_sku_count}</td><td class='num'>{sc.total_received_pos}</td>"
        f"<td class='num'>{f'{sc.otif_rate_pct:.1f}%' if sc.otif_rate_pct is not None else '-'}</td>"
        f"<td class='num'>{sc.total_spend:,.2f} {html.escape(rpt.currency_code)}</td></tr>"
        for sc in rpt.supplier_scorecard
    )
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>SDIFE Executive Report ({date_tag})</title>
<style>
body{{font-family:system-ui,-apple-system,sans-serif;margin:28px;color:#0f172a;font-size:13px}}
h1{{margin:0 0 4px;font-size:20px}} .meta{{color:#475569;margin-bottom:18px}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:20px}}
.card{{border:1px solid #cbd5e1;border-radius:8px;padding:10px}}
.card .lbl{{font-size:11px;color:#64748b}} .card .val{{font-size:17px;font-weight:700;margin-top:2px}}
table{{width:100%;border-collapse:collapse;margin-bottom:20px}}
th,td{{border-bottom:1px solid #e2e8f0;padding:6px 8px;text-align:left}}
th{{background:#f8fafc;font-size:11px;text-transform:uppercase;color:#475569}}
td.num{{text-align:right;font-variant-numeric:tabular-nums}}
@media print{{.no-print{{display:none}}}}
</style></head><body>
<div class="no-print" style="float:right"><button onclick="window.print()" style="padding:6px 12px;cursor:pointer">Print / Save PDF</button></div>
<h1>SDIFE Executive Inventory &amp; Supplier Report</h1>
<div class="meta">As of {html.escape(date_tag)} &middot; Currency: {html.escape(rpt.currency_code)}</div>
<div class="kpis">
  <div class="card"><div class="lbl">Active SKUs</div><div class="val">{rpt.kpis.total_skus}</div></div>
  <div class="card"><div class="lbl">Critical / Warning</div><div class="val">{rpt.kpis.critical_count} / {rpt.kpis.warning_count}</div></div>
  <div class="card"><div class="lbl">Lost Sales Risk</div><div class="val">{rpt.kpis.potential_lost_sales_value:,.2f}</div></div>
  <div class="card"><div class="lbl">Avg Supplier OTIF</div><div class="val">{f'{rpt.kpis.avg_otif_pct:.1f}%' if rpt.kpis.avg_otif_pct is not None else '-'}</div></div>
</div>
<h2>Critical &amp; Warning Restock Priority</h2>
<table><thead><tr><th>SKU</th><th>Product</th><th>Category</th><th>Stock</th><th>Days Left</th><th>Rec Qty</th><th>Status</th></tr></thead><tbody>{crit_trs}</tbody></table>
<h2>Supplier OTIF Scorecard</h2>
<table><thead><tr><th>Code</th><th>Supplier</th><th>SKUs</th><th>Recv POs</th><th>OTIF %</th><th>Total Spend</th></tr></thead><tbody>{sup_trs}</tbody></table>
</body></html>"""
    return Response(content=doc, media_type="text/html; charset=utf-8")
