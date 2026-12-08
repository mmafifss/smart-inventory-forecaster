"""[P4-SUP-01] Master Supplier CRUD & Supplier Scorecard endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.audit import record_audit
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.schemas import (
    SupplierCreateRequest,
    SupplierOut,
    SupplierScorecardItem,
    SupplierUpdateRequest,
)

router = APIRouter(prefix="/api/master/suppliers", tags=["suppliers"])
scorecard_router = APIRouter(prefix="/api/suppliers", tags=["suppliers"])


@router.get("", response_model=list[SupplierOut])
def list_suppliers(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[SupplierOut]:
    where_sql = "" if include_inactive else "WHERE s.is_active = TRUE"
    rows = db.execute(
        text(
            f"""
            SELECT s.supplier_id, s.supplier_code, s.supplier_name,
                   s.contact_email, s.contact_phone, s.default_lead_time_days,
                   s.is_active, s.created_at,
                   COUNT(p.product_id) FILTER (WHERE p.is_active = TRUE) AS sku_count
            FROM suppliers s
            LEFT JOIN products p ON p.supplier_id = s.supplier_id
            {where_sql}
            GROUP BY s.supplier_id
            ORDER BY s.supplier_name ASC
            """
        )
    ).mappings().all()
    return [
        SupplierOut(
            supplier_id=int(r["supplier_id"]),
            supplier_code=str(r["supplier_code"]),
            supplier_name=str(r["supplier_name"]),
            contact_email=r["contact_email"],
            contact_phone=r["contact_phone"],
            default_lead_time_days=int(r["default_lead_time_days"]),
            is_active=bool(r["is_active"]),
            created_at=r["created_at"],
            sku_count=int(r["sku_count"] or 0),
        )
        for r in rows
    ]


@router.post("", status_code=201, response_model=SupplierOut)
def create_supplier(
    payload: SupplierCreateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> SupplierOut:
    code = payload.supplier_code.strip().upper()
    name = payload.supplier_name.strip()
    if not code or not name:
        raise HTTPException(status_code=422, detail="supplier_code and supplier_name are required")
    try:
        row = db.execute(
            text(
                """
                INSERT INTO suppliers (
                    supplier_code, supplier_name, contact_email, contact_phone, default_lead_time_days
                ) VALUES (:code, :name, :email, :phone, :lt)
                RETURNING supplier_id, supplier_code, supplier_name, contact_email,
                          contact_phone, default_lead_time_days, is_active, created_at
                """
            ),
            {
                "code": code,
                "name": name,
                "email": payload.contact_email,
                "phone": payload.contact_phone,
                "lt": payload.default_lead_time_days,
            },
        ).mappings().one()
        record_audit(
            db,
            actor,
            "SUPPLIER_CREATE",
            "SUPPLIER",
            row["supplier_id"],
            {"supplier_code": code, "supplier_name": name},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Supplier code {code} already exists")

    return SupplierOut(
        supplier_id=int(row["supplier_id"]),
        supplier_code=str(row["supplier_code"]),
        supplier_name=str(row["supplier_name"]),
        contact_email=row["contact_email"],
        contact_phone=row["contact_phone"],
        default_lead_time_days=int(row["default_lead_time_days"]),
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
        sku_count=0,
    )


@router.put("/{supplier_id}", response_model=SupplierOut)
def update_supplier(
    supplier_id: int,
    payload: SupplierUpdateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> SupplierOut:
    existing = db.execute(
        text("SELECT * FROM suppliers WHERE supplier_id = :sid FOR UPDATE"),
        {"sid": supplier_id},
    ).mappings().first()
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Supplier {supplier_id} not found")

    try:
        row = db.execute(
            text(
                """
                UPDATE suppliers SET
                    supplier_code = :code,
                    supplier_name = :name,
                    contact_email = :email,
                    contact_phone = :phone,
                    default_lead_time_days = :lt,
                    is_active = :active
                WHERE supplier_id = :sid
                RETURNING supplier_id, supplier_code, supplier_name, contact_email,
                          contact_phone, default_lead_time_days, is_active, created_at
                """
            ),
            {
                "code": payload.supplier_code.strip().upper() if payload.supplier_code is not None else existing["supplier_code"],
                "name": payload.supplier_name.strip() if payload.supplier_name is not None else existing["supplier_name"],
                "email": payload.contact_email if payload.contact_email is not None else existing["contact_email"],
                "phone": payload.contact_phone if payload.contact_phone is not None else existing["contact_phone"],
                "lt": payload.default_lead_time_days if payload.default_lead_time_days is not None else int(existing["default_lead_time_days"]),
                "active": payload.is_active if payload.is_active is not None else bool(existing["is_active"]),
                "sid": supplier_id,
            },
        ).mappings().one()
        record_audit(
            db,
            actor,
            "SUPPLIER_UPDATE",
            "SUPPLIER",
            supplier_id,
            {"supplier_code": row["supplier_code"], "is_active": bool(row["is_active"])},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate supplier_code")

    sku_cnt = int(
        db.execute(
            text("SELECT COUNT(*) FROM products WHERE supplier_id = :sid AND is_active = TRUE"),
            {"sid": supplier_id},
        ).scalar_one()
    )
    return SupplierOut(
        supplier_id=int(row["supplier_id"]),
        supplier_code=str(row["supplier_code"]),
        supplier_name=str(row["supplier_name"]),
        contact_email=row["contact_email"],
        contact_phone=row["contact_phone"],
        default_lead_time_days=int(row["default_lead_time_days"]),
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
        sku_count=sku_cnt,
    )


@router.delete("/{supplier_id}", response_model=SupplierOut)
def delete_supplier(
    supplier_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> SupplierOut:
    existing = db.execute(
        text("SELECT * FROM suppliers WHERE supplier_id = :sid FOR UPDATE"),
        {"sid": supplier_id},
    ).mappings().first()
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Supplier {supplier_id} not found")

    active_refs = int(
        db.execute(
            text("SELECT COUNT(*) FROM products WHERE supplier_id = :sid AND is_active = TRUE"),
            {"sid": supplier_id},
        ).scalar_one()
    )
    if active_refs > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot deactivate supplier: {active_refs} active product(s) still reference it",
        )

    row = db.execute(
        text(
            """
            UPDATE suppliers SET is_active = FALSE WHERE supplier_id = :sid
            RETURNING supplier_id, supplier_code, supplier_name, contact_email,
                      contact_phone, default_lead_time_days, is_active, created_at
            """
        ),
        {"sid": supplier_id},
    ).mappings().one()
    record_audit(db, actor, "SUPPLIER_DELETE", "SUPPLIER", supplier_id, {"supplier_code": row["supplier_code"]})
    db.commit()
    return SupplierOut(
        supplier_id=int(row["supplier_id"]),
        supplier_code=str(row["supplier_code"]),
        supplier_name=str(row["supplier_name"]),
        contact_email=row["contact_email"],
        contact_phone=row["contact_phone"],
        default_lead_time_days=int(row["default_lead_time_days"]),
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
        sku_count=0,
    )


@scorecard_router.get("/scorecard", response_model=list[SupplierScorecardItem])
def get_supplier_scorecard(
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[SupplierScorecardItem]:
    """[P4-SUP-01] Compute empirical OTIF, on-time, in-full, delay, and spend per supplier."""
    rows = db.execute(
        text(
            """
            SELECT
                s.supplier_id,
                s.supplier_code,
                s.supplier_name,
                s.default_lead_time_days,
                (SELECT COUNT(*) FROM products p WHERE p.supplier_id = s.supplier_id AND p.is_active = TRUE) AS active_sku_count,
                COUNT(po.po_id) FILTER (WHERE po.status = 'RECEIVED') AS total_received_pos,
                COUNT(po.po_id) FILTER (WHERE po.status = 'OPEN') AS open_pos,
                AVG(CASE WHEN po.received_date <= po.expected_date THEN 100.0 ELSE 0.0 END)
                    FILTER (WHERE po.status = 'RECEIVED') AS on_time_rate_pct,
                AVG(CASE WHEN po.quantity_received >= po.quantity_ordered THEN 100.0 ELSE 0.0 END)
                    FILTER (WHERE po.status = 'RECEIVED') AS in_full_rate_pct,
                AVG(CASE WHEN po.received_date <= po.expected_date AND po.quantity_received >= po.quantity_ordered THEN 100.0 ELSE 0.0 END)
                    FILTER (WHERE po.status = 'RECEIVED') AS otif_rate_pct,
                AVG(GREATEST(0, po.received_date - po.expected_date)::FLOAT)
                    FILTER (WHERE po.status = 'RECEIVED') AS avg_delay_days,
                AVG(po.actual_lead_time_days::FLOAT)
                    FILTER (WHERE po.status = 'RECEIVED') AS avg_actual_lead_time,
                COALESCE(SUM(po.quantity_received * po.unit_cost) FILTER (WHERE po.status = 'RECEIVED'), 0) AS total_spend
            FROM suppliers s
            LEFT JOIN purchase_orders po ON po.supplier_id = s.supplier_id
            WHERE s.is_active = TRUE
            GROUP BY s.supplier_id
            ORDER BY otif_rate_pct ASC NULLS LAST, s.supplier_name ASC
            """
        )
    ).mappings().all()

    return [
        SupplierScorecardItem(
            supplier_id=int(r["supplier_id"]),
            supplier_code=str(r["supplier_code"]),
            supplier_name=str(r["supplier_name"]),
            default_lead_time_days=int(r["default_lead_time_days"]),
            active_sku_count=int(r["active_sku_count"] or 0),
            total_received_pos=int(r["total_received_pos"] or 0),
            open_pos=int(r["open_pos"] or 0),
            on_time_rate_pct=round(float(r["on_time_rate_pct"]), 2) if r["on_time_rate_pct"] is not None else None,
            in_full_rate_pct=round(float(r["in_full_rate_pct"]), 2) if r["in_full_rate_pct"] is not None else None,
            otif_rate_pct=round(float(r["otif_rate_pct"]), 2) if r["otif_rate_pct"] is not None else None,
            avg_delay_days=round(float(r["avg_delay_days"]), 2) if r["avg_delay_days"] is not None else None,
            avg_actual_lead_time=round(float(r["avg_actual_lead_time"]), 2) if r["avg_actual_lead_time"] is not None else None,
            total_spend=round(float(r["total_spend"] or 0.0), 2),
        )
        for r in rows
    ]
