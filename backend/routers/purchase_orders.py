"""[P2-BE-01] Minimal Purchase Order lifecycle endpoints."""

from __future__ import annotations

import datetime as dt
import math

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.schemas import (
    PurchaseOrderCreateRequest,
    PurchaseOrderListResponse,
    PurchaseOrderOut,
    PurchaseOrderReceiveRequest,
    PurchaseOrderReceiveResponse,
)

router = APIRouter(prefix="/api/purchase-orders", tags=["purchase-orders"])


def _row_to_po(r: dict) -> PurchaseOrderOut:
    return PurchaseOrderOut(
        po_id=int(r["po_id"]),
        product_id=int(r["product_id"]),
        sku_code=r.get("sku_code"),
        product_name=r.get("product_name"),
        order_date=r["order_date"],
        expected_date=r["expected_date"],
        received_date=r.get("received_date"),
        quantity_ordered=int(r["quantity_ordered"]),
        quantity_received=int(r["quantity_received"]),
        unit_cost=float(r["unit_cost"]),
        status=str(r["status"]),
        actual_lead_time_days=int(r["actual_lead_time_days"])
        if r.get("actual_lead_time_days") is not None
        else None,
    )


@router.post("", status_code=201, response_model=list[PurchaseOrderOut])
def create_purchase_orders(
    payload: PurchaseOrderCreateRequest,
    db: Session = Depends(get_db),
) -> list[PurchaseOrderOut]:
    """Create OPEN purchase orders atomically after validating MOQ and order_multiple."""
    as_of = db.execute(text("SELECT MAX(sale_date) FROM daily_sales")).scalar_one()
    order_date = (as_of + dt.timedelta(days=1)) if as_of is not None else dt.date.today()

    pids = [item.product_id for item in payload.items]
    prod_rows = db.execute(
        text(
            """
            SELECT p.product_id, p.sku_code, p.product_name, p.unit_cost,
                   p.lead_time_days, p.min_order_qty, p.order_multiple,
                   ia.lead_time_mean
            FROM products p
            LEFT JOIN inventory_analytics ia ON ia.product_id = p.product_id
            WHERE p.product_id = ANY(:pids)
            """
        ),
        {"pids": pids},
    ).mappings().all()
    by_pid = {int(r["product_id"]): dict(r) for r in prod_rows}

    errors: list[str] = []
    for item in payload.items:
        prod = by_pid.get(item.product_id)
        if prod is None:
            errors.append(f"Unknown product_id {item.product_id}")
            continue
        moq = int(prod["min_order_qty"])
        mult = int(prod["order_multiple"])
        if item.quantity < moq:
            errors.append(
                f"{prod['sku_code']}: quantity {item.quantity} < min_order_qty {moq}"
            )
        if item.quantity % mult != 0:
            errors.append(
                f"{prod['sku_code']}: quantity {item.quantity} is not a multiple of {mult}"
            )

    if errors:
        raise HTTPException(status_code=422, detail="; ".join(errors))

    created: list[PurchaseOrderOut] = []
    for item in payload.items:
        prod = by_pid[item.product_id]
        l_eff = prod.get("lead_time_mean")
        l_days = max(1, min(45, math.ceil(float(l_eff)))) if l_eff is not None else int(prod["lead_time_days"])
        expected_date = order_date + dt.timedelta(days=l_days)

        inserted = db.execute(
            text(
                """
                INSERT INTO purchase_orders (
                    product_id, order_date, expected_date, quantity_ordered, unit_cost, status
                ) VALUES (
                    :pid, :order_date, :expected_date, :qty, :unit_cost, 'OPEN'
                )
                RETURNING po_id, product_id, order_date, expected_date, received_date,
                          quantity_ordered, quantity_received, unit_cost, status, actual_lead_time_days
                """
            ),
            {
                "pid": item.product_id,
                "order_date": order_date,
                "expected_date": expected_date,
                "qty": item.quantity,
                "unit_cost": float(prod["unit_cost"]),
            },
        ).mappings().one()

        created.append(
            _row_to_po(
                {
                    **dict(inserted),
                    "sku_code": prod["sku_code"],
                    "product_name": prod["product_name"],
                }
            )
        )

    db.commit()
    return created


@router.get("", response_model=PurchaseOrderListResponse)
def list_purchase_orders(
    status: str | None = None,
    product_id: int | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
) -> PurchaseOrderListResponse:
    """List purchase orders with optional status/product filters and pagination."""
    clauses: list[str] = []
    params: dict = {}
    if status:
        clauses.append("po.status = :status")
        params["status"] = status.upper()
    if product_id is not None:
        clauses.append("po.product_id = :pid")
        params["pid"] = product_id

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    total = int(
        db.execute(
            text(f"SELECT COUNT(*) FROM purchase_orders po {where_sql}"),
            params,
        ).scalar_one()
    )

    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size
    rows = db.execute(
        text(
            f"""
            SELECT po.po_id, po.product_id, p.sku_code, p.product_name,
                   po.order_date, po.expected_date, po.received_date,
                   po.quantity_ordered, po.quantity_received, po.unit_cost,
                   po.status, po.actual_lead_time_days
            FROM purchase_orders po
            JOIN products p ON p.product_id = po.product_id
            {where_sql}
            ORDER BY CASE po.status WHEN 'OPEN' THEN 1 WHEN 'RECEIVED' THEN 2 ELSE 3 END,
                     po.po_id DESC
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings().all()

    return PurchaseOrderListResponse(
        items=[_row_to_po(dict(r)) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/{po_id}/receive", response_model=PurchaseOrderReceiveResponse)
def receive_purchase_order(
    po_id: int,
    payload: PurchaseOrderReceiveRequest,
    db: Session = Depends(get_db),
) -> PurchaseOrderReceiveResponse:
    """Mark an OPEN PO as RECEIVED, increment stock, and upsert snapshot atomically."""
    po = db.execute(
        text(
            """
            SELECT po.*, p.sku_code, p.product_name
            FROM purchase_orders po
            JOIN products p ON p.product_id = po.product_id
            WHERE po.po_id = :po_id
            FOR UPDATE
            """
        ),
        {"po_id": po_id},
    ).mappings().first()

    if po is None:
        raise HTTPException(status_code=404, detail=f"Purchase order {po_id} not found")
    if po["status"] != "OPEN":
        raise HTTPException(status_code=409, detail=f"Purchase order {po_id} is {po['status']}, not OPEN")

    recv_date = payload.received_date
    if recv_date is None:
        as_of = db.execute(text("SELECT MAX(sale_date) FROM daily_sales")).scalar_one()
        recv_date = (as_of + dt.timedelta(days=1)) if as_of is not None else dt.date.today()

    if recv_date < po["order_date"]:
        raise HTTPException(status_code=422, detail="received_date cannot be before order_date")

    updated = db.execute(
        text(
            """
            UPDATE purchase_orders
            SET status = 'RECEIVED',
                received_date = :recv_date,
                quantity_received = :qty_recv
            WHERE po_id = :po_id
            RETURNING po_id, product_id, order_date, expected_date, received_date,
                      quantity_ordered, quantity_received, unit_cost, status, actual_lead_time_days
            """
        ),
        {
            "recv_date": recv_date,
            "qty_recv": payload.quantity_received,
            "po_id": po_id,
        },
    ).mappings().one()

    new_stock = int(
        db.execute(
            text(
                """
                UPDATE products
                SET current_stock = current_stock + :qty_recv
                WHERE product_id = :pid
                RETURNING current_stock
                """
            ),
            {"qty_recv": payload.quantity_received, "pid": int(po["product_id"])},
        ).scalar_one()
    )

    db.execute(
        text(
            """
            INSERT INTO inventory_snapshots (product_id, snapshot_date, end_stock)
            VALUES (:pid, :sdate, :stock)
            ON CONFLICT (product_id, snapshot_date) DO UPDATE SET
                end_stock = EXCLUDED.end_stock
            """
        ),
        {"pid": int(po["product_id"]), "sdate": recv_date, "stock": new_stock},
    )

    db.commit()
    base = _row_to_po(
        {
            **dict(updated),
            "sku_code": po["sku_code"],
            "product_name": po["product_name"],
        }
    )
    return PurchaseOrderReceiveResponse(**base.model_dump(), analytics_stale=True)


@router.post("/{po_id}/cancel", response_model=PurchaseOrderOut)
def cancel_purchase_order(po_id: int, db: Session = Depends(get_db)) -> PurchaseOrderOut:
    """Cancel an OPEN purchase order (409 if not OPEN)."""
    po = db.execute(
        text(
            """
            SELECT po.*, p.sku_code, p.product_name
            FROM purchase_orders po
            JOIN products p ON p.product_id = po.product_id
            WHERE po.po_id = :po_id
            FOR UPDATE
            """
        ),
        {"po_id": po_id},
    ).mappings().first()

    if po is None:
        raise HTTPException(status_code=404, detail=f"Purchase order {po_id} not found")
    if po["status"] != "OPEN":
        raise HTTPException(status_code=409, detail=f"Purchase order {po_id} is {po['status']}, not OPEN")

    updated = db.execute(
        text(
            """
            UPDATE purchase_orders
            SET status = 'CANCELLED'
            WHERE po_id = :po_id
            RETURNING po_id, product_id, order_date, expected_date, received_date,
                      quantity_ordered, quantity_received, unit_cost, status, actual_lead_time_days
            """
        ),
        {"po_id": po_id},
    ).mappings().one()
    db.commit()

    return _row_to_po(
        {
            **dict(updated),
            "sku_code": po["sku_code"],
            "product_name": po["product_name"],
        }
    )
