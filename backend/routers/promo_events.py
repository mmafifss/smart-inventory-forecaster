"""[P5-PRO-01] Promo & Holiday Calendar CRUD endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.audit import record_audit
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.schemas import PromoEventCreateRequest, PromoEventOut, PromoEventUpdateRequest

router = APIRouter(prefix="/api/promo-events", tags=["promo-events"])


def _validate_scope(
    db: Session,
    scope_type: str,
    category_id: int | None,
    product_id: int | None,
) -> tuple[int | None, int | None]:
    if scope_type == "ALL":
        return None, None
    if scope_type == "CATEGORY":
        if category_id is None:
            raise HTTPException(status_code=422, detail="category_id is required when scope_type='CATEGORY'")
        cat = db.execute(
            text("SELECT category_id FROM categories WHERE category_id = :cid"),
            {"cid": category_id},
        ).first()
        if cat is None:
            raise HTTPException(status_code=422, detail=f"Invalid category_id {category_id}")
        return category_id, None
    if scope_type == "PRODUCT":
        if product_id is None:
            raise HTTPException(status_code=422, detail="product_id is required when scope_type='PRODUCT'")
        prod = db.execute(
            text("SELECT product_id FROM products WHERE product_id = :pid"),
            {"pid": product_id},
        ).first()
        if prod is None:
            raise HTTPException(status_code=422, detail=f"Invalid product_id {product_id}")
        return None, product_id
    raise HTTPException(status_code=422, detail=f"Invalid scope_type '{scope_type}'")


def _fetch_event(db: Session, event_id: int) -> PromoEventOut:
    row = db.execute(
        text(
            """
            SELECT e.event_id, e.name, e.event_type, e.scope_type,
                   e.category_id, c.name AS category_name,
                   e.product_id, p.sku_code,
                   e.start_date, e.end_date, e.uplift_pct, e.is_active, e.created_at
            FROM promo_events e
            LEFT JOIN categories c ON c.category_id = e.category_id
            LEFT JOIN products p ON p.product_id = e.product_id
            WHERE e.event_id = :eid
            """
        ),
        {"eid": event_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Promo event {event_id} not found")
    return PromoEventOut(
        event_id=int(row["event_id"]),
        name=str(row["name"]),
        event_type=str(row["event_type"]),
        scope_type=str(row["scope_type"]),
        category_id=int(row["category_id"]) if row["category_id"] is not None else None,
        category_name=row["category_name"],
        product_id=int(row["product_id"]) if row["product_id"] is not None else None,
        sku_code=row["sku_code"],
        start_date=row["start_date"],
        end_date=row["end_date"],
        uplift_pct=float(row["uplift_pct"]),
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
    )


@router.get("", response_model=list[PromoEventOut])
def list_promo_events(
    include_inactive: bool = False,
    event_type: str | None = None,
    scope_type: str | None = None,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[PromoEventOut]:
    clauses: list[str] = []
    params: dict = {}
    if not include_inactive:
        clauses.append("e.is_active = TRUE")
    if event_type:
        clauses.append("e.event_type = :etype")
        params["etype"] = event_type.upper()
    if scope_type:
        clauses.append("e.scope_type = :stype")
        params["stype"] = scope_type.upper()

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = db.execute(
        text(
            f"""
            SELECT e.event_id, e.name, e.event_type, e.scope_type,
                   e.category_id, c.name AS category_name,
                   e.product_id, p.sku_code,
                   e.start_date, e.end_date, e.uplift_pct, e.is_active, e.created_at
            FROM promo_events e
            LEFT JOIN categories c ON c.category_id = e.category_id
            LEFT JOIN products p ON p.product_id = e.product_id
            {where_sql}
            ORDER BY e.start_date ASC, e.event_id DESC
            """
        ),
        params,
    ).mappings().all()
    return [
        PromoEventOut(
            event_id=int(r["event_id"]),
            name=str(r["name"]),
            event_type=str(r["event_type"]),
            scope_type=str(r["scope_type"]),
            category_id=int(r["category_id"]) if r["category_id"] is not None else None,
            category_name=r["category_name"],
            product_id=int(r["product_id"]) if r["product_id"] is not None else None,
            sku_code=r["sku_code"],
            start_date=r["start_date"],
            end_date=r["end_date"],
            uplift_pct=float(r["uplift_pct"]),
            is_active=bool(r["is_active"]),
            created_at=r["created_at"],
        )
        for r in rows
    ]


@router.post("", status_code=201, response_model=PromoEventOut)
def create_promo_event(
    payload: PromoEventCreateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> PromoEventOut:
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=422, detail="end_date must be >= start_date")
    cat_id, prod_id = _validate_scope(db, payload.scope_type, payload.category_id, payload.product_id)

    eid = int(
        db.execute(
            text(
                """
                INSERT INTO promo_events (
                    name, event_type, scope_type, category_id, product_id,
                    start_date, end_date, uplift_pct
                ) VALUES (
                    :name, :etype, :stype, :cid, :pid, :sdate, :edate, :uplift
                )
                RETURNING event_id
                """
            ),
            {
                "name": payload.name.strip(),
                "etype": payload.event_type,
                "stype": payload.scope_type,
                "cid": cat_id,
                "pid": prod_id,
                "sdate": payload.start_date,
                "edate": payload.end_date,
                "uplift": payload.uplift_pct,
            },
        ).scalar_one()
    )
    record_audit(db, actor, "PROMO_CREATE", "PROMO_EVENT", eid, {"name": payload.name.strip()})
    db.commit()
    return _fetch_event(db, eid)


@router.put("/{event_id}", response_model=PromoEventOut)
def update_promo_event(
    event_id: int,
    payload: PromoEventUpdateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> PromoEventOut:
    existing = db.execute(
        text("SELECT * FROM promo_events WHERE event_id = :eid FOR UPDATE"),
        {"eid": event_id},
    ).mappings().first()
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Promo event {event_id} not found")

    sdate = payload.start_date if payload.start_date is not None else existing["start_date"]
    edate = payload.end_date if payload.end_date is not None else existing["end_date"]
    if edate < sdate:
        raise HTTPException(status_code=422, detail="end_date must be >= start_date")

    stype = payload.scope_type if payload.scope_type is not None else str(existing["scope_type"])
    cat_in = payload.category_id if payload.category_id is not None else existing["category_id"]
    prod_in = payload.product_id if payload.product_id is not None else existing["product_id"]
    cat_id, prod_id = _validate_scope(db, stype, cat_in, prod_in)

    db.execute(
        text(
            """
            UPDATE promo_events SET
                name = :name,
                event_type = :etype,
                scope_type = :stype,
                category_id = :cid,
                product_id = :pid,
                start_date = :sdate,
                end_date = :edate,
                uplift_pct = :uplift,
                is_active = :active
            WHERE event_id = :eid
            """
        ),
        {
            "name": payload.name.strip() if payload.name is not None else existing["name"],
            "etype": payload.event_type if payload.event_type is not None else existing["event_type"],
            "stype": stype,
            "cid": cat_id,
            "pid": prod_id,
            "sdate": sdate,
            "edate": edate,
            "uplift": payload.uplift_pct if payload.uplift_pct is not None else float(existing["uplift_pct"]),
            "active": payload.is_active if payload.is_active is not None else bool(existing["is_active"]),
            "eid": event_id,
        },
    )
    record_audit(db, actor, "PROMO_UPDATE", "PROMO_EVENT", event_id, {"scope_type": stype})
    db.commit()
    return _fetch_event(db, event_id)


@router.delete("/{event_id}", response_model=PromoEventOut)
def delete_promo_event(
    event_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> PromoEventOut:
    res = db.execute(
        text("UPDATE promo_events SET is_active = FALSE WHERE event_id = :eid RETURNING event_id"),
        {"eid": event_id},
    ).first()
    if res is None:
        raise HTTPException(status_code=404, detail=f"Promo event {event_id} not found")
    record_audit(db, actor, "PROMO_DELETE", "PROMO_EVENT", event_id, None)
    db.commit()
    return _fetch_event(db, event_id)
