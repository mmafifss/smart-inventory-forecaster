"""[P6-XFR-01] Inter-warehouse stock transfer rebalancing & lifecycle endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from analytics_engine.rebalancing import get_transfer_recommendations
from backend.audit import record_audit
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.routers.warehouses import sync_product_stock
from backend.schemas import (
    TransferCreateRequest,
    TransferListResponse,
    TransferOut,
    TransferRecommendationOut,
)

router = APIRouter(prefix="/api/transfers", tags=["transfers"])


def _fetch_transfer(db: Session, transfer_id: int) -> TransferOut:
    row = db.execute(
        text(
            """
            SELECT t.transfer_id, t.product_id, p.sku_code, p.product_name,
                   t.from_warehouse_id, wf.name AS from_warehouse_name,
                   t.to_warehouse_id, wt.name AS to_warehouse_name,
                   t.quantity, t.status, t.notes, t.requested_by,
                   t.completed_at, t.created_at
            FROM stock_transfers t
            JOIN products p ON p.product_id = t.product_id
            JOIN warehouses wf ON wf.warehouse_id = t.from_warehouse_id
            JOIN warehouses wt ON wt.warehouse_id = t.to_warehouse_id
            WHERE t.transfer_id = :tid
            """
        ),
        {"tid": transfer_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Transfer {transfer_id} not found")
    return TransferOut(
        transfer_id=int(row["transfer_id"]),
        product_id=int(row["product_id"]),
        sku_code=row["sku_code"],
        product_name=row["product_name"],
        from_warehouse_id=int(row["from_warehouse_id"]),
        from_warehouse_name=row["from_warehouse_name"],
        to_warehouse_id=int(row["to_warehouse_id"]),
        to_warehouse_name=row["to_warehouse_name"],
        quantity=int(row["quantity"]),
        status=str(row["status"]),
        notes=row["notes"],
        requested_by=row["requested_by"],
        completed_at=row["completed_at"],
        created_at=row["created_at"],
    )


@router.get("/recommendations", response_model=list[TransferRecommendationOut])
def list_transfer_recommendations(
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[TransferRecommendationOut]:
    return [TransferRecommendationOut(**item) for item in get_transfer_recommendations(db)]


@router.get("", response_model=TransferListResponse)
def list_transfers(
    status: str | None = None,
    warehouse_id: int | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> TransferListResponse:
    clauses: list[str] = []
    params: dict = {}
    if status:
        clauses.append("t.status = :status")
        params["status"] = status.upper()
    if warehouse_id is not None:
        clauses.append("(t.from_warehouse_id = :wid OR t.to_warehouse_id = :wid)")
        params["wid"] = warehouse_id

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    total = int(
        db.execute(text(f"SELECT COUNT(*) FROM stock_transfers t {where_sql}"), params).scalar_one()
    )

    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size
    rows = db.execute(
        text(
            f"""
            SELECT t.transfer_id, t.product_id, p.sku_code, p.product_name,
                   t.from_warehouse_id, wf.name AS from_warehouse_name,
                   t.to_warehouse_id, wt.name AS to_warehouse_name,
                   t.quantity, t.status, t.notes, t.requested_by,
                   t.completed_at, t.created_at
            FROM stock_transfers t
            JOIN products p ON p.product_id = t.product_id
            JOIN warehouses wf ON wf.warehouse_id = t.from_warehouse_id
            JOIN warehouses wt ON wt.warehouse_id = t.to_warehouse_id
            {where_sql}
            ORDER BY CASE t.status WHEN 'REQUESTED' THEN 1 WHEN 'IN_TRANSIT' THEN 2 WHEN 'COMPLETED' THEN 3 ELSE 4 END,
                     t.transfer_id DESC
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings().all()

    return TransferListResponse(
        items=[
            TransferOut(
                transfer_id=int(r["transfer_id"]),
                product_id=int(r["product_id"]),
                sku_code=r["sku_code"],
                product_name=r["product_name"],
                from_warehouse_id=int(r["from_warehouse_id"]),
                from_warehouse_name=r["from_warehouse_name"],
                to_warehouse_id=int(r["to_warehouse_id"]),
                to_warehouse_name=r["to_warehouse_name"],
                quantity=int(r["quantity"]),
                status=str(r["status"]),
                notes=r["notes"],
                requested_by=r["requested_by"],
                completed_at=r["completed_at"],
                created_at=r["created_at"],
            )
            for r in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", status_code=201, response_model=TransferOut)
def create_transfer(
    payload: TransferCreateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> TransferOut:
    if payload.from_warehouse_id == payload.to_warehouse_id:
        raise HTTPException(status_code=422, detail="Source and destination warehouses must differ")

    donor_qty = db.execute(
        text(
            "SELECT quantity FROM warehouse_stock WHERE warehouse_id = :wid AND product_id = :pid"
        ),
        {"wid": payload.from_warehouse_id, "pid": payload.product_id},
    ).scalar_one_or_none()
    if donor_qty is None or int(donor_qty) < payload.quantity:
        raise HTTPException(
            status_code=409,
            detail=f"Insufficient stock at source warehouse (available={donor_qty or 0}, requested={payload.quantity})",
        )

    tid = int(
        db.execute(
            text(
                """
                INSERT INTO stock_transfers (
                    product_id, from_warehouse_id, to_warehouse_id, quantity, status, notes, requested_by
                ) VALUES (
                    :pid, :fwh, :twh, :qty, 'REQUESTED', :notes, :req_by
                )
                RETURNING transfer_id
                """
            ),
            {
                "pid": payload.product_id,
                "fwh": payload.from_warehouse_id,
                "twh": payload.to_warehouse_id,
                "qty": payload.quantity,
                "notes": payload.notes,
                "req_by": actor.username,
            },
        ).scalar_one()
    )
    record_audit(db, actor, "TRANSFER_CREATE", "STOCK_TRANSFER", tid, {"quantity": payload.quantity})
    db.commit()
    return _fetch_transfer(db, tid)


@router.post("/{transfer_id}/dispatch", response_model=TransferOut)
def dispatch_transfer(
    transfer_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> TransferOut:
    t = db.execute(
        text("SELECT * FROM stock_transfers WHERE transfer_id = :tid FOR UPDATE"),
        {"tid": transfer_id},
    ).mappings().first()
    if t is None:
        raise HTTPException(status_code=404, detail=f"Transfer {transfer_id} not found")
    if t["status"] != "REQUESTED":
        raise HTTPException(status_code=409, detail=f"Transfer {transfer_id} is {t['status']}, not REQUESTED")

    donor = db.execute(
        text(
            "SELECT quantity FROM warehouse_stock WHERE warehouse_id = :wid AND product_id = :pid FOR UPDATE"
        ),
        {"wid": int(t["from_warehouse_id"]), "pid": int(t["product_id"])},
    ).mappings().first()
    if donor is None or int(donor["quantity"]) < int(t["quantity"]):
        raise HTTPException(status_code=409, detail="Insufficient donor warehouse stock to dispatch")

    db.execute(
        text(
            "UPDATE warehouse_stock SET quantity = quantity - :qty, updated_at = CURRENT_TIMESTAMP WHERE warehouse_id = :wid AND product_id = :pid"
        ),
        {"qty": int(t["quantity"]), "wid": int(t["from_warehouse_id"]), "pid": int(t["product_id"])},
    )
    db.execute(
        text("UPDATE stock_transfers SET status = 'IN_TRANSIT' WHERE transfer_id = :tid"),
        {"tid": transfer_id},
    )
    sync_product_stock(db, int(t["product_id"]))
    record_audit(db, actor, "TRANSFER_DISPATCH", "STOCK_TRANSFER", transfer_id, {"quantity": int(t["quantity"])})
    db.commit()
    return _fetch_transfer(db, transfer_id)


@router.post("/{transfer_id}/complete", response_model=TransferOut)
def complete_transfer(
    transfer_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> TransferOut:
    t = db.execute(
        text("SELECT * FROM stock_transfers WHERE transfer_id = :tid FOR UPDATE"),
        {"tid": transfer_id},
    ).mappings().first()
    if t is None:
        raise HTTPException(status_code=404, detail=f"Transfer {transfer_id} not found")
    if t["status"] not in ("REQUESTED", "IN_TRANSIT"):
        raise HTTPException(status_code=409, detail=f"Transfer {transfer_id} is {t['status']}")

    pid = int(t["product_id"])
    qty = int(t["quantity"])
    if t["status"] == "REQUESTED":
        donor = db.execute(
            text("SELECT quantity FROM warehouse_stock WHERE warehouse_id = :wid AND product_id = :pid FOR UPDATE"),
            {"wid": int(t["from_warehouse_id"]), "pid": pid},
        ).mappings().first()
        if donor is None or int(donor["quantity"]) < qty:
            raise HTTPException(status_code=409, detail="Insufficient donor warehouse stock")
        db.execute(
            text("UPDATE warehouse_stock SET quantity = quantity - :qty, updated_at = CURRENT_TIMESTAMP WHERE warehouse_id = :wid AND product_id = :pid"),
            {"qty": qty, "wid": int(t["from_warehouse_id"]), "pid": pid},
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
        {"wid": int(t["to_warehouse_id"]), "pid": pid, "qty": qty},
    )
    db.execute(
        text("UPDATE stock_transfers SET status = 'COMPLETED', completed_at = CURRENT_TIMESTAMP WHERE transfer_id = :tid"),
        {"tid": transfer_id},
    )
    sync_product_stock(db, pid)
    record_audit(db, actor, "TRANSFER_COMPLETE", "STOCK_TRANSFER", transfer_id, {"quantity": qty})
    db.commit()
    return _fetch_transfer(db, transfer_id)


@router.post("/{transfer_id}/cancel", response_model=TransferOut)
def cancel_transfer(
    transfer_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> TransferOut:
    t = db.execute(
        text("SELECT * FROM stock_transfers WHERE transfer_id = :tid FOR UPDATE"),
        {"tid": transfer_id},
    ).mappings().first()
    if t is None:
        raise HTTPException(status_code=404, detail=f"Transfer {transfer_id} not found")
    if t["status"] not in ("REQUESTED", "IN_TRANSIT"):
        raise HTTPException(status_code=409, detail=f"Transfer {transfer_id} is {t['status']}")

    pid = int(t["product_id"])
    if t["status"] == "IN_TRANSIT":
        db.execute(
            text(
                "UPDATE warehouse_stock SET quantity = quantity + :qty, updated_at = CURRENT_TIMESTAMP WHERE warehouse_id = :wid AND product_id = :pid"
            ),
            {"qty": int(t["quantity"]), "wid": int(t["from_warehouse_id"]), "pid": pid},
        )
        sync_product_stock(db, pid)

    db.execute(
        text("UPDATE stock_transfers SET status = 'CANCELLED' WHERE transfer_id = :tid"),
        {"tid": transfer_id},
    )
    record_audit(db, actor, "TRANSFER_CANCEL", "STOCK_TRANSFER", transfer_id, None)
    db.commit()
    return _fetch_transfer(db, transfer_id)
