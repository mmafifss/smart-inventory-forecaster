"""[P7-SRC-01] Multi-Supplier Sourcing & Quantity Price Breaks API."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from analytics_engine.price_breaks import evaluate_price_breaks
from backend.audit import record_audit
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.schemas import (
    PriceBreakEvalOut,
    PriceBreakTier,
    ProductSourcingResponse,
    SupplierProductOut,
    SupplierProductUpsertRequest,
)

router = APIRouter(prefix="/api/sourcing", tags=["sourcing"])


@router.get("/products/{product_id}", response_model=ProductSourcingResponse)
def get_product_sourcing(
    product_id: int,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> ProductSourcingResponse:
    prod = db.execute(
        text(
            """
            SELECT p.product_id, p.sku_code, p.product_name,
                   p.ordering_cost, p.holding_cost_rate, p.order_multiple,
                   COALESCE(ia.avg_daily_demand, 1.0) AS avg_daily_demand
            FROM products p
            LEFT JOIN inventory_analytics ia ON ia.product_id = p.product_id
            WHERE p.product_id = :pid
            """
        ),
        {"pid": product_id},
    ).mappings().first()
    if prod is None:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")

    annual_demand = round(max(0.0, float(prod["avg_daily_demand"])) * 365.0, 2)
    ord_cost = float(prod["ordering_cost"])
    hold_rate = float(prod["holding_cost_rate"])
    mult = int(prod["order_multiple"])

    rows = db.execute(
        text(
            """
            SELECT sp.sp_id, sp.product_id, sp.supplier_id,
                   s.supplier_code, s.supplier_name,
                   sp.unit_cost, sp.lead_time_days, sp.min_order_qty,
                   sp.is_primary, sp.price_breaks_json, sp.is_active
            FROM supplier_products sp
            JOIN suppliers s ON s.supplier_id = sp.supplier_id
            WHERE sp.product_id = :pid AND sp.is_active = TRUE AND s.is_active = TRUE
            ORDER BY sp.is_primary DESC, sp.unit_cost ASC
            """
        ),
        {"pid": product_id},
    ).mappings().all()

    offers: list[SupplierProductOut] = []
    best_sup_id: int | None = None
    best_cost = float("inf")

    for r in rows:
        raw_tiers = r["price_breaks_json"] or []
        tiers = [PriceBreakTier(min_qty=int(t["min_qty"]), discount_pct=float(t["discount_pct"])) for t in raw_tiers]
        ev = evaluate_price_breaks(
            annual_demand=annual_demand,
            base_unit_cost=float(r["unit_cost"]),
            ordering_cost=ord_cost,
            holding_rate=hold_rate,
            moq=int(r["min_order_qty"]),
            order_multiple=mult,
            price_breaks=raw_tiers,
        )
        if ev["total_annual_cost"] < best_cost:
            best_cost = ev["total_annual_cost"]
            best_sup_id = int(r["supplier_id"])

        offers.append(
            SupplierProductOut(
                sp_id=int(r["sp_id"]),
                product_id=int(r["product_id"]),
                supplier_id=int(r["supplier_id"]),
                supplier_code=str(r["supplier_code"]),
                supplier_name=str(r["supplier_name"]),
                unit_cost=float(r["unit_cost"]),
                lead_time_days=int(r["lead_time_days"]),
                min_order_qty=int(r["min_order_qty"]),
                is_primary=bool(r["is_primary"]),
                price_breaks=tiers,
                is_active=bool(r["is_active"]),
                eval=PriceBreakEvalOut(**ev),
            )
        )

    return ProductSourcingResponse(
        product_id=int(prod["product_id"]),
        sku_code=str(prod["sku_code"]),
        product_name=str(prod["product_name"]),
        annual_demand=annual_demand,
        recommended_supplier_id=best_sup_id,
        offers=offers,
    )


@router.post("/supplier-products", status_code=201, response_model=ProductSourcingResponse)
def upsert_supplier_product(
    payload: SupplierProductUpsertRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> ProductSourcingResponse:
    if payload.is_primary:
        db.execute(
            text("UPDATE supplier_products SET is_primary = FALSE WHERE product_id = :pid"),
            {"pid": payload.product_id},
        )
    pb_json = json.dumps([t.model_dump() for t in payload.price_breaks])
    db.execute(
        text(
            """
            INSERT INTO supplier_products (
                product_id, supplier_id, unit_cost, lead_time_days,
                min_order_qty, is_primary, price_breaks_json, is_active
            ) VALUES (
                :pid, :sid, :uc, :lt, :moq, :prim, CAST(:pb AS jsonb), TRUE
            )
            ON CONFLICT (product_id, supplier_id) DO UPDATE SET
                unit_cost         = EXCLUDED.unit_cost,
                lead_time_days    = EXCLUDED.lead_time_days,
                min_order_qty     = EXCLUDED.min_order_qty,
                is_primary        = EXCLUDED.is_primary,
                price_breaks_json = EXCLUDED.price_breaks_json,
                is_active         = TRUE
            """
        ),
        {
            "pid": payload.product_id,
            "sid": payload.supplier_id,
            "uc": payload.unit_cost,
            "lt": payload.lead_time_days,
            "moq": payload.min_order_qty,
            "prim": payload.is_primary,
            "pb": pb_json,
        },
    )
    record_audit(
        db,
        actor,
        "SOURCING_UPSERT",
        "SUPPLIER_PRODUCT",
        f"{payload.product_id}:{payload.supplier_id}",
        {"unit_cost": payload.unit_cost, "tiers": len(payload.price_breaks)},
    )
    db.commit()
    return get_product_sourcing(payload.product_id, db=db)


@router.delete("/supplier-products/{sp_id}")
def delete_supplier_product(
    sp_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> dict:
    res = db.execute(
        text("UPDATE supplier_products SET is_active = FALSE WHERE sp_id = :sp_id RETURNING sp_id"),
        {"sp_id": sp_id},
    ).first()
    if res is None:
        raise HTTPException(status_code=404, detail=f"Supplier offer {sp_id} not found")
    record_audit(db, actor, "SOURCING_DELETE", "SUPPLIER_PRODUCT", sp_id, None)
    db.commit()
    return {"sp_id": sp_id, "is_active": False}
