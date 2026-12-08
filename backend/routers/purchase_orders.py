"""[P2-BE-01] Minimal Purchase Order lifecycle endpoints."""

from __future__ import annotations

import datetime as dt
import math

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from analytics_engine.planner import plan as run_pr_plan
from analytics_engine.price_breaks import effective_unit_cost
from analytics_engine.settings_loader import load_runtime_settings
from backend.audit import record_audit
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.routers.warehouses import sync_product_stock
from backend.schemas import (
    PlanRequest,
    PlanResponse,
    PurchaseOrderCreateRequest,
    PurchaseOrderListResponse,
    PurchaseOrderOut,
    PurchaseOrderReceiveRequest,
    PurchaseOrderReceiveResponse,
    PurchaseOrderRejectRequest,
)

router = APIRouter(prefix="/api/purchase-orders", tags=["purchase-orders"])
plan_router = APIRouter(prefix="/api/purchase-requisition", tags=["purchase-requisition"])


def _row_to_po(r: dict) -> PurchaseOrderOut:
    return PurchaseOrderOut(
        po_id=int(r["po_id"]),
        product_id=int(r["product_id"]),
        supplier_id=int(r["supplier_id"]) if r.get("supplier_id") is not None else None,
        supplier_name=r.get("supplier_name"),
        warehouse_id=int(r["warehouse_id"]) if r.get("warehouse_id") is not None else None,
        warehouse_name=r.get("warehouse_name"),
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
        approved_by=r.get("approved_by"),
        approved_at=r.get("approved_at"),
        rejection_reason=r.get("rejection_reason"),
    )


@router.post("", status_code=201, response_model=list[PurchaseOrderOut])
def create_purchase_orders(
    payload: PurchaseOrderCreateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> list[PurchaseOrderOut]:
    """Create OPEN purchase orders atomically after validating MOQ and order_multiple."""
    as_of = db.execute(text("SELECT MAX(sale_date) FROM daily_sales")).scalar_one()
    order_date = (as_of + dt.timedelta(days=1)) if as_of is not None else dt.date.today()

    pids = [item.product_id for item in payload.items]
    prod_rows = db.execute(
        text(
            """
            SELECT p.product_id, p.sku_code, p.product_name, p.unit_cost,
                   p.lead_time_days, p.min_order_qty, p.order_multiple, p.supplier_id,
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

    default_wh = db.execute(
        text("SELECT warehouse_id, name FROM warehouses WHERE is_active = TRUE ORDER BY is_default DESC, warehouse_id ASC LIMIT 1")
    ).mappings().first()
    wh_rows = db.execute(
        text("SELECT warehouse_id, name FROM warehouses WHERE is_active = TRUE")
    ).mappings().all()
    wh_map = {int(w["warehouse_id"]): str(w["name"]) for w in wh_rows}
    threshold = float(load_runtime_settings(db).get("po_approval_threshold") or 0.0)

    created: list[PurchaseOrderOut] = []
    for item in payload.items:
        prod = by_pid[item.product_id]
        sup_id = item.supplier_id if item.supplier_id is not None else prod["supplier_id"]

        sp_row = (
            db.execute(
                text(
                    """
                    SELECT unit_cost, lead_time_days, price_breaks_json
                    FROM supplier_products
                    WHERE product_id = :pid AND supplier_id = :sid AND is_active = TRUE
                    """
                ),
                {"pid": item.product_id, "sid": sup_id},
            ).mappings().first()
            if sup_id is not None
            else None
        )

        if sp_row is not None:
            resolved_cost, _ = effective_unit_cost(
                float(sp_row["unit_cost"]), item.quantity, sp_row["price_breaks_json"]
            )
            l_days = int(sp_row["lead_time_days"])
        else:
            resolved_cost = float(prod["unit_cost"])
            l_eff = prod.get("lead_time_mean")
            l_days = max(1, min(45, math.ceil(float(l_eff)))) if l_eff is not None else int(prod["lead_time_days"])

        expected_date = order_date + dt.timedelta(days=l_days)
        po_status = "PENDING_APPROVAL" if (threshold > 0.0 and item.quantity * resolved_cost > threshold) else "OPEN"

        target_wh_id = item.warehouse_id if item.warehouse_id is not None else (int(default_wh["warehouse_id"]) if default_wh else None)
        if item.warehouse_id is not None and item.warehouse_id not in wh_map:
            raise HTTPException(status_code=422, detail=f"Invalid or inactive warehouse_id {item.warehouse_id}")

        inserted = db.execute(
            text(
                """
                INSERT INTO purchase_orders (
                    product_id, supplier_id, warehouse_id, order_date, expected_date, quantity_ordered, unit_cost, status
                ) VALUES (
                    :pid, :sup_id, :wh_id, :order_date, :expected_date, :qty, :unit_cost, :status
                )
                RETURNING po_id, product_id, supplier_id, warehouse_id, order_date, expected_date, received_date,
                          quantity_ordered, quantity_received, unit_cost, status, actual_lead_time_days,
                          approved_by, approved_at, rejection_reason
                """
            ),
            {
                "pid": item.product_id,
                "sup_id": sup_id,
                "wh_id": target_wh_id,
                "order_date": order_date,
                "expected_date": expected_date,
                "qty": item.quantity,
                "unit_cost": resolved_cost,
                "status": po_status,
            },
        ).mappings().one()

        created.append(
            _row_to_po(
                {
                    **dict(inserted),
                    "warehouse_name": wh_map.get(target_wh_id) if target_wh_id else None,
                    "sku_code": prod["sku_code"],
                    "product_name": prod["product_name"],
                }
            )
        )

    record_audit(
        db,
        actor,
        "PO_CREATE",
        "PURCHASE_ORDER",
        ",".join(str(x.po_id) for x in created),
        {"count": len(created), "po_ids": [x.po_id for x in created]},
    )
    db.commit()
    return created


@router.get("", response_model=PurchaseOrderListResponse)
def list_purchase_orders(
    status: str | None = None,
    product_id: int | None = None,
    supplier_id: int | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> PurchaseOrderListResponse:
    """List purchase orders with optional status/product/supplier filters and pagination."""
    clauses: list[str] = []
    params: dict = {}
    if status:
        clauses.append("po.status = :status")
        params["status"] = status.upper()
    if product_id is not None:
        clauses.append("po.product_id = :pid")
        params["pid"] = product_id
    if supplier_id is not None:
        clauses.append("po.supplier_id = :sid")
        params["sid"] = supplier_id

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
            SELECT po.po_id, po.product_id, po.supplier_id, s.supplier_name,
                   po.warehouse_id, w.name AS warehouse_name, p.sku_code, p.product_name,
                   po.order_date, po.expected_date, po.received_date,
                   po.quantity_ordered, po.quantity_received, po.unit_cost,
                   po.status, po.actual_lead_time_days,
                   po.approved_by, po.approved_at, po.rejection_reason
            FROM purchase_orders po
            JOIN products p ON p.product_id = po.product_id
            LEFT JOIN suppliers s ON s.supplier_id = po.supplier_id
            LEFT JOIN warehouses w ON w.warehouse_id = po.warehouse_id
            {where_sql}
            ORDER BY CASE po.status WHEN 'PENDING_APPROVAL' THEN 0 WHEN 'OPEN' THEN 1 WHEN 'RECEIVED' THEN 2 ELSE 3 END,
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
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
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

    target_wh_id = po.get("warehouse_id")
    if target_wh_id is None:
        target_wh_id = db.execute(
            text("SELECT warehouse_id FROM warehouses WHERE is_active = TRUE ORDER BY is_default DESC, warehouse_id ASC LIMIT 1")
        ).scalar_one_or_none()

    pid = int(po["product_id"])
    if target_wh_id is not None and payload.quantity_received > 0:
        db.execute(
            text(
                """
                INSERT INTO warehouse_stock (warehouse_id, product_id, quantity, local_min_stock)
                VALUES (:wid, :pid, :qty, 0)
                ON CONFLICT (warehouse_id, product_id) DO UPDATE SET
                    quantity = warehouse_stock.quantity + EXCLUDED.quantity,
                    updated_at = CURRENT_TIMESTAMP
                """
            ),
            {"wid": int(target_wh_id), "pid": pid, "qty": payload.quantity_received},
        )
        new_stock = sync_product_stock(db, pid)
    else:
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
                {"qty_recv": payload.quantity_received, "pid": pid},
            ).scalar_one()
        )

    if payload.lot_code and payload.expiry_date and target_wh_id is not None and payload.quantity_received > 0:
        db.execute(
            text(
                """
                INSERT INTO inventory_batches (product_id, warehouse_id, lot_code, quantity, expiry_date, received_date)
                VALUES (:pid, :wid, :lot, :qty, :exp, :rdate)
                ON CONFLICT (product_id, warehouse_id, lot_code) DO UPDATE SET
                    quantity = inventory_batches.quantity + EXCLUDED.quantity,
                    expiry_date = EXCLUDED.expiry_date
                """
            ),
            {
                "pid": pid,
                "wid": int(target_wh_id),
                "lot": payload.lot_code.strip(),
                "qty": payload.quantity_received,
                "exp": payload.expiry_date,
                "rdate": recv_date,
            },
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

    record_audit(
        db,
        actor,
        "PO_RECEIVE",
        "PURCHASE_ORDER",
        po_id,
        {"quantity_received": payload.quantity_received, "new_stock": new_stock},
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
def cancel_purchase_order(
    po_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> PurchaseOrderOut:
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
    record_audit(db, actor, "PO_CANCEL", "PURCHASE_ORDER", po_id, {"sku_code": po["sku_code"]})
    db.commit()

    return _row_to_po(
        {
            **dict(updated),
            "sku_code": po["sku_code"],
            "product_name": po["product_name"],
        }
    )


@router.post("/{po_id}/approve", response_model=PurchaseOrderOut)
def approve_purchase_order(
    po_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("ADMIN")),
) -> PurchaseOrderOut:
    """Approve a PENDING_APPROVAL purchase order -> OPEN (ADMIN only)."""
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
    if po["status"] != "PENDING_APPROVAL":
        raise HTTPException(status_code=409, detail=f"Purchase order {po_id} is {po['status']}, not PENDING_APPROVAL")

    updated = db.execute(
        text(
            """
            UPDATE purchase_orders
            SET status = 'OPEN',
                approved_by = :actor,
                approved_at = CURRENT_TIMESTAMP
            WHERE po_id = :po_id
            RETURNING po_id, product_id, supplier_id, warehouse_id, order_date, expected_date, received_date,
                      quantity_ordered, quantity_received, unit_cost, status, actual_lead_time_days,
                      approved_by, approved_at, rejection_reason
            """
        ),
        {"po_id": po_id, "actor": actor.username},
    ).mappings().one()
    record_audit(db, actor, "PO_APPROVE", "PURCHASE_ORDER", po_id, {"approved_by": actor.username})
    db.commit()
    return _row_to_po({**dict(updated), "sku_code": po["sku_code"], "product_name": po["product_name"]})


@router.post("/{po_id}/reject", response_model=PurchaseOrderOut)
def reject_purchase_order(
    po_id: int,
    payload: PurchaseOrderRejectRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("ADMIN")),
) -> PurchaseOrderOut:
    """Reject a PENDING_APPROVAL purchase order -> REJECTED (ADMIN only)."""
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
    if po["status"] != "PENDING_APPROVAL":
        raise HTTPException(status_code=409, detail=f"Purchase order {po_id} is {po['status']}, not PENDING_APPROVAL")

    updated = db.execute(
        text(
            """
            UPDATE purchase_orders
            SET status = 'REJECTED',
                approved_by = :actor,
                approved_at = CURRENT_TIMESTAMP,
                rejection_reason = :reason
            WHERE po_id = :po_id
            RETURNING po_id, product_id, supplier_id, warehouse_id, order_date, expected_date, received_date,
                      quantity_ordered, quantity_received, unit_cost, status, actual_lead_time_days,
                      approved_by, approved_at, rejection_reason
            """
        ),
        {"po_id": po_id, "actor": actor.username, "reason": payload.reason},
    ).mappings().one()
    record_audit(db, actor, "PO_REJECT", "PURCHASE_ORDER", po_id, {"reason": payload.reason})
    db.commit()
    return _row_to_po({**dict(updated), "sku_code": po["sku_code"], "product_name": po["product_name"]})


@plan_router.post("/plan", response_model=PlanResponse)
def plan_purchase_requisition(
    payload: PlanRequest,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> PlanResponse:
    """[P2-AN-04] Budget-constrained PR planner (read-only)."""
    rows = db.execute(
        text(
            """
            SELECT
                p.product_id, p.sku_code, p.product_name, p.category,
                p.unit_cost, p.selling_price, p.current_stock,
                COALESCE(vo.on_order_qty, p.on_order_qty) AS on_order_qty,
                p.lead_time_days, p.min_order_qty, p.order_multiple,
                ia.abc_class, ia.xyz_class, ia.reorder_point,
                ia.recommended_order_qty, ia.risk_status, ia.days_until_stockout,
                ia.demand_lead_time
            FROM products p
            INNER JOIN inventory_analytics ia ON ia.product_id = p.product_id
            LEFT JOIN v_on_order vo ON vo.product_id = p.product_id
            WHERE p.is_active = TRUE
              AND COALESCE(p.data_status, 'ACTIVE') = 'ACTIVE'
              AND COALESCE(ia.recommended_order_qty, 0) > 0
            """
        )
    ).mappings().all()

    candidates = []
    for r in rows:
        pos = int(r["current_stock"]) + int(r["on_order_qty"])
        d_l = float(r["demand_lead_time"] or 0.0)
        shortfall = max(0.0, d_l - pos) if r["risk_status"] == "CRITICAL" else 0.0
        candidates.append(
            {
                "product_id": int(r["product_id"]),
                "sku_code": str(r["sku_code"]),
                "product_name": str(r["product_name"]),
                "category": str(r["category"]),
                "abc_class": r["abc_class"],
                "xyz_class": r["xyz_class"],
                "current_stock": int(r["current_stock"]),
                "on_order_qty": int(r["on_order_qty"]),
                "reorder_point": int(r["reorder_point"] or 0),
                "recommended_order_qty": int(r["recommended_order_qty"]),
                "unit_cost": float(r["unit_cost"]),
                "selling_price": float(r["selling_price"]),
                "min_order_qty": int(r["min_order_qty"]),
                "order_multiple": int(r["order_multiple"]),
                "lead_time_days": int(r["lead_time_days"]),
                "risk_status": str(r["risk_status"]),
                "days_until_stockout": int(r["days_until_stockout"])
                if r["days_until_stockout"] is not None
                else None,
                "shortfall": shortfall,
            }
        )

    result = run_pr_plan(candidates, payload.budget, strategy=payload.strategy)
    return PlanResponse(**result)
