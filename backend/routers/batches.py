"""[P6-BAT-01] FEFO Batch/Lot Expiry tracking endpoints."""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from analytics_engine.settings_loader import load_runtime_settings
from backend.audit import record_audit
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.routers.warehouses import sync_product_stock
from backend.schemas import BatchConsumeRequest, BatchCreateRequest, BatchOut, BatchSummaryOut

router = APIRouter(prefix="/api/batches", tags=["batches"])


def _expiry_meta(expiry_date: dt.date, warning_days: int, today: dt.date) -> tuple[int, str]:
    days_left = (expiry_date - today).days
    if days_left < 0:
        return days_left, "EXPIRED"
    if days_left <= warning_days:
        return days_left, "EXPIRING_SOON"
    return days_left, "OK"


def _row_to_batch(r: dict, warning_days: int, today: dt.date) -> BatchOut:
    days_left, status = _expiry_meta(r["expiry_date"], warning_days, today)
    qty = int(r["quantity"])
    return BatchOut(
        batch_id=int(r["batch_id"]),
        product_id=int(r["product_id"]),
        sku_code=str(r["sku_code"]),
        product_name=str(r["product_name"]),
        warehouse_id=int(r["warehouse_id"]),
        warehouse_code=str(r["warehouse_code"]),
        warehouse_name=str(r["warehouse_name"]),
        lot_code=str(r["lot_code"]),
        quantity=qty,
        expiry_date=r["expiry_date"],
        received_date=r["received_date"],
        days_to_expiry=days_left,
        expiry_status=status,
        capital_value=round(qty * float(r["unit_cost"]), 2),
    )


@router.get("/summary", response_model=BatchSummaryOut)
def get_batches_summary(
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> BatchSummaryOut:
    s = load_runtime_settings(db)
    warn_days = int(s.get("expiry_warning_days", 30))
    today = dt.date.today()

    rows = db.execute(
        text(
            """
            SELECT b.quantity, b.expiry_date, p.unit_cost
            FROM inventory_batches b
            JOIN products p ON p.product_id = b.product_id
            WHERE b.quantity > 0
            """
        )
    ).mappings().all()

    expired_batches = 0
    expiring_soon_batches = 0
    expired_units = 0
    expiring_soon_units = 0
    risk_capital = 0.0

    for r in rows:
        qty = int(r["quantity"])
        val = qty * float(r["unit_cost"])
        _, st = _expiry_meta(r["expiry_date"], warn_days, today)
        if st == "EXPIRED":
            expired_batches += 1
            expired_units += qty
            risk_capital += val
        elif st == "EXPIRING_SOON":
            expiring_soon_batches += 1
            expiring_soon_units += qty
            risk_capital += val

    return BatchSummaryOut(
        total_active_batches=len(rows),
        expired_batches=expired_batches,
        expiring_soon_batches=expiring_soon_batches,
        expired_units=expired_units,
        expiring_soon_units=expiring_soon_units,
        capital_at_expiry_risk=round(risk_capital, 2),
    )


@router.get("", response_model=list[BatchOut])
def list_batches(
    warehouse_id: int | None = None,
    product_id: int | None = None,
    expiring_within_days: int | None = None,
    include_empty: bool = False,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[BatchOut]:
    s = load_runtime_settings(db)
    warn_days = int(s.get("expiry_warning_days", 30))
    today = dt.date.today()

    clauses: list[str] = []
    params: dict = {}
    if not include_empty:
        clauses.append("b.quantity > 0")
    if warehouse_id is not None:
        clauses.append("b.warehouse_id = :wid")
        params["wid"] = warehouse_id
    if product_id is not None:
        clauses.append("b.product_id = :pid")
        params["pid"] = product_id
    if expiring_within_days is not None:
        clauses.append("b.expiry_date <= :cutoff")
        params["cutoff"] = today + dt.timedelta(days=expiring_within_days)

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = db.execute(
        text(
            f"""
            SELECT b.batch_id, b.product_id, p.sku_code, p.product_name, p.unit_cost,
                   b.warehouse_id, w.code AS warehouse_code, w.name AS warehouse_name,
                   b.lot_code, b.quantity, b.expiry_date, b.received_date
            FROM inventory_batches b
            JOIN products p ON p.product_id = b.product_id
            JOIN warehouses w ON w.warehouse_id = b.warehouse_id
            {where_sql}
            ORDER BY b.expiry_date ASC, b.batch_id ASC
            """
        ),
        params,
    ).mappings().all()

    return [_row_to_batch(dict(r), warn_days, today) for r in rows]


@router.post("", status_code=201, response_model=BatchOut)
def create_batch(
    payload: BatchCreateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> BatchOut:
    lot = payload.lot_code.strip()
    if not lot:
        raise HTTPException(status_code=422, detail="lot_code must be non-empty")

    recv = payload.received_date or dt.date.today()
    bid = int(
        db.execute(
            text(
                """
                INSERT INTO inventory_batches (
                    product_id, warehouse_id, lot_code, quantity, expiry_date, received_date
                ) VALUES (
                    :pid, :wid, :lot, :qty, :exp, :recv
                )
                ON CONFLICT (product_id, warehouse_id, lot_code) DO UPDATE SET
                    quantity = inventory_batches.quantity + EXCLUDED.quantity,
                    expiry_date = EXCLUDED.expiry_date
                RETURNING batch_id
                """
            ),
            {
                "pid": payload.product_id,
                "wid": payload.warehouse_id,
                "lot": lot,
                "qty": payload.quantity,
                "exp": payload.expiry_date,
                "recv": recv,
            },
        ).scalar_one()
    )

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
        {"wid": payload.warehouse_id, "pid": payload.product_id, "qty": payload.quantity},
    )
    sync_product_stock(db, payload.product_id)
    record_audit(db, actor, "BATCH_CREATE", "INVENTORY_BATCH", bid, {"lot_code": lot, "qty": payload.quantity})
    db.commit()

    s = load_runtime_settings(db)
    warn_days = int(s.get("expiry_warning_days", 30))
    row = db.execute(
        text(
            """
            SELECT b.batch_id, b.product_id, p.sku_code, p.product_name, p.unit_cost,
                   b.warehouse_id, w.code AS warehouse_code, w.name AS warehouse_name,
                   b.lot_code, b.quantity, b.expiry_date, b.received_date
            FROM inventory_batches b
            JOIN products p ON p.product_id = b.product_id
            JOIN warehouses w ON w.warehouse_id = b.warehouse_id
            WHERE b.batch_id = :bid
            """
        ),
        {"bid": bid},
    ).mappings().one()
    return _row_to_batch(dict(row), warn_days, dt.date.today())


@router.post("/{batch_id}/consume", response_model=BatchOut)
def consume_batch(
    batch_id: int,
    payload: BatchConsumeRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> BatchOut:
    b = db.execute(
        text("SELECT * FROM inventory_batches WHERE batch_id = :bid FOR UPDATE"),
        {"bid": batch_id},
    ).mappings().first()
    if b is None:
        raise HTTPException(status_code=404, detail=f"Batch {batch_id} not found")
    if int(b["quantity"]) < payload.quantity:
        raise HTTPException(
            status_code=409,
            detail=f"Insufficient batch quantity (available={b['quantity']}, requested={payload.quantity})",
        )

    db.execute(
        text("UPDATE inventory_batches SET quantity = quantity - :qty WHERE batch_id = :bid"),
        {"qty": payload.quantity, "bid": batch_id},
    )
    db.execute(
        text(
            """
            UPDATE warehouse_stock
            SET quantity = GREATEST(0, quantity - :qty),
                updated_at = CURRENT_TIMESTAMP
            WHERE warehouse_id = :wid AND product_id = :pid
            """
        ),
        {"qty": payload.quantity, "wid": int(b["warehouse_id"]), "pid": int(b["product_id"])},
    )
    sync_product_stock(db, int(b["product_id"]))
    record_audit(db, actor, "BATCH_CONSUME", "INVENTORY_BATCH", batch_id, {"quantity": payload.quantity})
    db.commit()

    s = load_runtime_settings(db)
    warn_days = int(s.get("expiry_warning_days", 30))
    row = db.execute(
        text(
            """
            SELECT b.batch_id, b.product_id, p.sku_code, p.product_name, p.unit_cost,
                   b.warehouse_id, w.code AS warehouse_code, w.name AS warehouse_name,
                   b.lot_code, b.quantity, b.expiry_date, b.received_date
            FROM inventory_batches b
            JOIN products p ON p.product_id = b.product_id
            JOIN warehouses w ON w.warehouse_id = b.warehouse_id
            WHERE b.batch_id = :bid
            """
        ),
        {"bid": batch_id},
    ).mappings().one()
    return _row_to_batch(dict(row), warn_days, dt.date.today())
