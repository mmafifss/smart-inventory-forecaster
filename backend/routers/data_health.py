"""[P9-API-02] Data Health Audit, Store Closure Calendar, and Draft SKU Activation API."""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.audit import record_audit
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.routers.warehouses import upsert_default_warehouse_stock

router = APIRouter(prefix="/api/data-health", tags=["data-health"])


class ClosureCreate(BaseModel):
    closure_date: dt.date
    reason: str = Field(..., min_length=2, max_length=255)
    warehouse_id: int | None = None


class ActivateDraftRequest(BaseModel):
    product_name: str = Field(..., min_length=1, max_length=200)
    category: str = Field(..., min_length=1, max_length=100)
    unit_cost: float = Field(..., ge=0)
    selling_price: float = Field(..., ge=0)
    lead_time_days: int = Field(default=7, ge=1, le=45)
    min_order_qty: int = Field(default=1, ge=1)
    current_stock: int = Field(default=0, ge=0)


@router.get("/summary")
def get_data_health_summary(
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> dict[str, Any]:
    tier_rows = db.execute(
        text(
            """
            SELECT
                COALESCE(ia.data_quality_tier, CASE WHEN p.data_status = 'DRAFT' THEN 'INSUFFICIENT' ELSE 'HIGH' END) AS tier,
                COUNT(*) AS cnt
            FROM products p
            LEFT JOIN inventory_analytics ia ON ia.product_id = p.product_id
            WHERE p.is_active = TRUE
            GROUP BY 1
            """
        )
    ).mappings().all()
    tiers = {"HIGH": 0, "MEDIUM": 0, "LOW": 0, "INSUFFICIENT": 0}
    for r in tier_rows:
        t = str(r["tier"]).upper()
        if t in tiers:
            tiers[t] += int(r["cnt"])

    avg_score_row = db.execute(
        text(
            """
            SELECT ROUND(AVG(COALESCE(ia.data_quality_score, 100)), 1) AS avg_score
            FROM products p
            LEFT JOIN inventory_analytics ia ON ia.product_id = p.product_id
            WHERE p.is_active = TRUE
            """
        )
    ).first()
    avg_score = float(avg_score_row[0] or 100.0) if avg_score_row else 100.0

    draft_count = int(
        db.execute(text("SELECT COUNT(*) FROM products WHERE is_active = TRUE AND data_status = 'DRAFT'")).scalar_one()
    )
    open_quarantine_count = int(
        db.execute(text("SELECT COUNT(*) FROM import_quarantine_rows WHERE status = 'OPEN'")).scalar_one()
    )
    closure_count = int(db.execute(text("SELECT COUNT(*) FROM calendar_closures")).scalar_one())

    flagged = db.execute(
        text(
            """
            SELECT
                p.product_id, p.sku_code, p.product_name, p.category,
                p.unit_cost, p.selling_price, p.current_stock, p.lead_time_days, p.min_order_qty,
                COALESCE(p.data_status, 'ACTIVE') AS data_status,
                COALESCE(ia.data_quality_score, CASE WHEN p.data_status = 'DRAFT' THEN 20 ELSE 100 END) AS data_quality_score,
                COALESCE(ia.data_quality_tier, CASE WHEN p.data_status = 'DRAFT' THEN 'INSUFFICIENT' ELSE 'HIGH' END) AS data_quality_tier,
                COALESCE(ia.data_quality_flags, CASE WHEN p.data_status = 'DRAFT' THEN '["DRAFT_SKU"]'::jsonb ELSE '[]'::jsonb END) AS data_quality_flags
            FROM products p
            LEFT JOIN inventory_analytics ia ON ia.product_id = p.product_id
            WHERE p.is_active = TRUE
              AND (
                p.data_status = 'DRAFT'
                OR COALESCE(ia.data_quality_score, 100) < 100
                OR jsonb_array_length(COALESCE(ia.data_quality_flags, '[]'::jsonb)) > 0
              )
            ORDER BY data_quality_score ASC, p.product_id ASC
            LIMIT 100
            """
        )
    ).mappings().all()

    return {
        "avg_score": avg_score,
        "tiers": tiers,
        "draft_sku_count": draft_count,
        "open_quarantine_count": open_quarantine_count,
        "closure_count": closure_count,
        "flagged_skus": [dict(r) for r in flagged],
    }


@router.get("/closures")
def list_closures(
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[dict[str, Any]]:
    rows = db.execute(
        text(
            """
            SELECT c.id, c.closure_date, c.reason, c.warehouse_id, w.name AS warehouse_name, c.created_at
            FROM calendar_closures c
            LEFT JOIN warehouses w ON w.warehouse_id = c.warehouse_id
            ORDER BY c.closure_date DESC, c.id DESC
            """
        )
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/closures")
def create_closure(
    body: ClosureCreate,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> dict[str, Any]:
    existing = db.execute(
        text(
            """
            SELECT id FROM calendar_closures
            WHERE closure_date = :cdate AND COALESCE(warehouse_id, 0) = COALESCE(:wh, 0)
            """
        ),
        {"cdate": body.closure_date, "wh": body.warehouse_id},
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Closure already exists for this date and warehouse")

    row = db.execute(
        text(
            """
            INSERT INTO calendar_closures (closure_date, reason, warehouse_id)
            VALUES (:cdate, :reason, :wh)
            RETURNING id, closure_date, reason, warehouse_id, created_at
            """
        ),
        {"cdate": body.closure_date, "reason": body.reason.strip(), "wh": body.warehouse_id},
    ).mappings().first()
    record_audit(db, actor, "CREATE_CLOSURE", "calendar_closures", str(row["id"]), {"date": body.closure_date.isoformat()})
    db.commit()
    return dict(row)


@router.delete("/closures/{closure_id}")
def delete_closure(
    closure_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> dict[str, Any]:
    res = db.execute(text("DELETE FROM calendar_closures WHERE id = :id"), {"id": closure_id})
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Closure not found")
    record_audit(db, actor, "DELETE_CLOSURE", "calendar_closures", str(closure_id))
    db.commit()
    return {"deleted": True, "id": closure_id}


@router.post("/products/{product_id}/activate-draft")
def activate_draft_product(
    product_id: int,
    body: ActivateDraftRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> dict[str, Any]:
    cat_code = re.sub(r"[^A-Za-z0-9]", "", body.category).upper()[:6] or "CAT"
    cat_row = db.execute(
        text(
            """
            INSERT INTO categories (code, name)
            VALUES (:code, :name)
            ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
            RETURNING category_id
            """
        ),
        {"code": cat_code, "name": body.category.strip()},
    ).first()

    res = db.execute(
        text(
            """
            UPDATE products
            SET product_name   = :product_name,
                category       = :category,
                category_id    = :category_id,
                unit_cost      = :unit_cost,
                selling_price  = :selling_price,
                lead_time_days = :lead_time_days,
                min_order_qty  = :min_order_qty,
                current_stock  = :current_stock,
                data_status    = 'ACTIVE',
                is_active      = TRUE
            WHERE product_id = :pid
            RETURNING product_id, sku_code, product_name, data_status
            """
        ),
        {
            "pid": product_id,
            "product_name": body.product_name.strip(),
            "category": body.category.strip(),
            "category_id": int(cat_row[0]),
            "unit_cost": round(body.unit_cost, 2),
            "selling_price": round(body.selling_price, 2),
            "lead_time_days": body.lead_time_days,
            "min_order_qty": body.min_order_qty,
            "current_stock": body.current_stock,
        },
    ).mappings().first()
    if not res:
        raise HTTPException(status_code=404, detail="Product not found")

    upsert_default_warehouse_stock(db, product_id, body.current_stock)
    record_audit(db, actor, "ACTIVATE_DRAFT_SKU", "products", str(product_id), {"sku": res["sku_code"]})
    db.commit()
    return dict(res)
