"""[P6-WH-01] Multi-Warehouse CRUD, location stock queries, and stock sync helpers."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.audit import record_audit
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.schemas import (
    WarehouseCreateRequest,
    WarehouseOut,
    WarehouseStockItem,
    WarehouseUpdateRequest,
)

router = APIRouter(prefix="/api/master/warehouses", tags=["warehouses"])
stock_router = APIRouter(prefix="/api/warehouses", tags=["warehouses"])


def sync_product_stock(db: Session, product_id: int) -> int:
    """Keep products.current_stock equal to SUM(warehouse_stock.quantity)."""
    total = int(
        db.execute(
            text("SELECT COALESCE(SUM(quantity), 0) FROM warehouse_stock WHERE product_id = :pid"),
            {"pid": product_id},
        ).scalar_one()
    )
    db.execute(
        text("UPDATE products SET current_stock = :qty WHERE product_id = :pid"),
        {"qty": total, "pid": product_id},
    )
    return total


def upsert_default_warehouse_stock(db: Session, product_id: int, target_total_stock: int) -> None:
    """Adjust the default warehouse's stock so SUM(warehouse_stock) matches target_total_stock."""
    default_wid = db.execute(
        text(
            "SELECT warehouse_id FROM warehouses WHERE is_active = TRUE ORDER BY is_default DESC, warehouse_id ASC LIMIT 1"
        )
    ).scalar_one_or_none()
    if default_wid is None:
        return
    other_qty = int(
        db.execute(
            text(
                "SELECT COALESCE(SUM(quantity), 0) FROM warehouse_stock WHERE product_id = :pid AND warehouse_id <> :wid"
            ),
            {"pid": product_id, "wid": int(default_wid)},
        ).scalar_one()
    )
    default_qty = max(0, int(target_total_stock) - other_qty)
    db.execute(
        text(
            """
            INSERT INTO warehouse_stock (warehouse_id, product_id, quantity, local_min_stock)
            VALUES (:wid, :pid, :qty, 0)
            ON CONFLICT (warehouse_id, product_id) DO UPDATE SET
                quantity = EXCLUDED.quantity,
                updated_at = CURRENT_TIMESTAMP
            """
        ),
        {"wid": int(default_wid), "pid": product_id, "qty": default_qty},
    )


def _fetch_warehouse(db: Session, warehouse_id: int) -> WarehouseOut:
    row = db.execute(
        text(
            """
            SELECT w.warehouse_id, w.code, w.name, w.region, w.is_default, w.is_active, w.created_at,
                   COUNT(ws.product_id) FILTER (WHERE ws.quantity > 0) AS sku_count,
                   COALESCE(SUM(ws.quantity), 0) AS total_units
            FROM warehouses w
            LEFT JOIN warehouse_stock ws ON ws.warehouse_id = w.warehouse_id
            WHERE w.warehouse_id = :wid
            GROUP BY w.warehouse_id
            """
        ),
        {"wid": warehouse_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Warehouse {warehouse_id} not found")
    return WarehouseOut(
        warehouse_id=int(row["warehouse_id"]),
        code=str(row["code"]),
        name=str(row["name"]),
        region=row["region"],
        is_default=bool(row["is_default"]),
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
        sku_count=int(row["sku_count"] or 0),
        total_units=int(row["total_units"] or 0),
    )


@router.get("", response_model=list[WarehouseOut])
def list_warehouses(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[WarehouseOut]:
    where_sql = "" if include_inactive else "WHERE w.is_active = TRUE"
    rows = db.execute(
        text(
            f"""
            SELECT w.warehouse_id, w.code, w.name, w.region, w.is_default, w.is_active, w.created_at,
                   COUNT(ws.product_id) FILTER (WHERE ws.quantity > 0) AS sku_count,
                   COALESCE(SUM(ws.quantity), 0) AS total_units
            FROM warehouses w
            LEFT JOIN warehouse_stock ws ON ws.warehouse_id = w.warehouse_id
            {where_sql}
            GROUP BY w.warehouse_id
            ORDER BY w.is_default DESC, w.name ASC
            """
        )
    ).mappings().all()
    return [
        WarehouseOut(
            warehouse_id=int(r["warehouse_id"]),
            code=str(r["code"]),
            name=str(r["name"]),
            region=r["region"],
            is_default=bool(r["is_default"]),
            is_active=bool(r["is_active"]),
            created_at=r["created_at"],
            sku_count=int(r["sku_count"] or 0),
            total_units=int(r["total_units"] or 0),
        )
        for r in rows
    ]


@router.post("", status_code=201, response_model=WarehouseOut)
def create_warehouse(
    payload: WarehouseCreateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> WarehouseOut:
    code = payload.code.strip().upper()
    name = payload.name.strip()
    if not code or not name:
        raise HTTPException(status_code=422, detail="code and name must be non-empty")

    try:
        if payload.is_default:
            db.execute(text("UPDATE warehouses SET is_default = FALSE WHERE is_default = TRUE"))
        wid = int(
            db.execute(
                text(
                    """
                    INSERT INTO warehouses (code, name, region, is_default)
                    VALUES (:code, :name, :region, :is_def)
                    RETURNING warehouse_id
                    """
                ),
                {"code": code, "name": name, "region": payload.region, "is_def": payload.is_default},
            ).scalar_one()
        )
        record_audit(db, actor, "WAREHOUSE_CREATE", "WAREHOUSE", wid, {"code": code, "name": name})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Warehouse code '{code}' already exists")

    return _fetch_warehouse(db, wid)


@router.put("/{warehouse_id}", response_model=WarehouseOut)
def update_warehouse(
    warehouse_id: int,
    payload: WarehouseUpdateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> WarehouseOut:
    existing = db.execute(
        text("SELECT * FROM warehouses WHERE warehouse_id = :wid FOR UPDATE"),
        {"wid": warehouse_id},
    ).mappings().first()
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Warehouse {warehouse_id} not found")

    new_code = payload.code.strip().upper() if payload.code is not None else str(existing["code"])
    new_name = payload.name.strip() if payload.name is not None else str(existing["name"])
    new_reg = payload.region if payload.region is not None else existing["region"]
    new_def = payload.is_default if payload.is_default is not None else bool(existing["is_default"])
    new_act = payload.is_active if payload.is_active is not None else bool(existing["is_active"])

    try:
        if new_def and not bool(existing["is_default"]):
            db.execute(text("UPDATE warehouses SET is_default = FALSE WHERE warehouse_id <> :wid"), {"wid": warehouse_id})
        db.execute(
            text(
                """
                UPDATE warehouses
                SET code = :code, name = :name, region = :reg, is_default = :is_def, is_active = :act
                WHERE warehouse_id = :wid
                """
            ),
            {"code": new_code, "name": new_name, "reg": new_reg, "is_def": new_def, "act": new_act, "wid": warehouse_id},
        )
        record_audit(db, actor, "WAREHOUSE_UPDATE", "WAREHOUSE", warehouse_id, {"code": new_code, "is_active": new_act})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Warehouse code '{new_code}' already exists")

    return _fetch_warehouse(db, warehouse_id)


@router.delete("/{warehouse_id}", response_model=WarehouseOut)
def delete_warehouse(
    warehouse_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> WarehouseOut:
    existing = db.execute(
        text("SELECT * FROM warehouses WHERE warehouse_id = :wid FOR UPDATE"),
        {"wid": warehouse_id},
    ).mappings().first()
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Warehouse {warehouse_id} not found")
    if bool(existing["is_default"]):
        raise HTTPException(status_code=409, detail="Cannot deactivate the default warehouse")

    units = int(
        db.execute(
            text("SELECT COALESCE(SUM(quantity), 0) FROM warehouse_stock WHERE warehouse_id = :wid"),
            {"wid": warehouse_id},
        ).scalar_one()
    )
    if units > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot deactivate warehouse: {units} unit(s) still in stock",
        )

    db.execute(text("UPDATE warehouses SET is_active = FALSE WHERE warehouse_id = :wid"), {"wid": warehouse_id})
    record_audit(db, actor, "WAREHOUSE_DELETE", "WAREHOUSE", warehouse_id, {"code": existing["code"]})
    db.commit()
    return _fetch_warehouse(db, warehouse_id)


@stock_router.get("/stock", response_model=list[WarehouseStockItem])
def list_warehouse_stock(
    warehouse_id: int | None = None,
    product_id: int | None = None,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[WarehouseStockItem]:
    clauses = ["w.is_active = TRUE", "p.is_active = TRUE"]
    params: dict = {}
    if warehouse_id is not None:
        clauses.append("ws.warehouse_id = :wid")
        params["wid"] = warehouse_id
    if product_id is not None:
        clauses.append("ws.product_id = :pid")
        params["pid"] = product_id

    where_sql = "WHERE " + " AND ".join(clauses)
    rows = db.execute(
        text(
            f"""
            SELECT ws.warehouse_id, w.code AS warehouse_code, w.name AS warehouse_name,
                   ws.product_id, p.sku_code, p.product_name, p.category,
                   ws.quantity, ws.local_min_stock, p.unit_cost,
                   (ws.quantity * p.unit_cost) AS stock_value
            FROM warehouse_stock ws
            JOIN warehouses w ON w.warehouse_id = ws.warehouse_id
            JOIN products p ON p.product_id = ws.product_id
            {where_sql}
            ORDER BY w.is_default DESC, w.name ASC, p.sku_code ASC
            """
        ),
        params,
    ).mappings().all()
    return [
        WarehouseStockItem(
            warehouse_id=int(r["warehouse_id"]),
            warehouse_code=str(r["warehouse_code"]),
            warehouse_name=str(r["warehouse_name"]),
            product_id=int(r["product_id"]),
            sku_code=str(r["sku_code"]),
            product_name=str(r["product_name"]),
            category=str(r["category"]),
            quantity=int(r["quantity"]),
            local_min_stock=int(r["local_min_stock"]),
            unit_cost=float(r["unit_cost"]),
            stock_value=round(float(r["stock_value"] or 0.0), 2),
        )
        for r in rows
    ]
