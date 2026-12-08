"""[P3-MD-01] Master Data Management (Categories & Products CRUD)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.audit import record_audit
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.routers.products import _row_to_product_item
from backend.routers.warehouses import upsert_default_warehouse_stock
from backend.schemas import (
    CategoryCreateRequest,
    CategoryOut,
    CategoryUpdateRequest,
    MasterProductCreateRequest,
    MasterProductResponse,
    MasterProductStatusRequest,
    MasterProductUpdateRequest,
    ProductItem,
)

router = APIRouter(prefix="/api/master", tags=["master-data"])


@router.get("/categories", response_model=list[CategoryOut])
def list_master_categories(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[CategoryOut]:
    where_sql = "" if include_inactive else "WHERE c.is_active = TRUE"
    rows = db.execute(
        text(
            f"""
            SELECT c.category_id, c.code, c.name, c.description, c.is_active, c.created_at,
                   COUNT(p.product_id) FILTER (WHERE p.is_active = TRUE) AS sku_count
            FROM categories c
            LEFT JOIN products p ON p.category_id = c.category_id
            {where_sql}
            GROUP BY c.category_id
            ORDER BY c.name ASC
            """
        )
    ).mappings().all()
    return [
        CategoryOut(
            category_id=int(r["category_id"]),
            code=str(r["code"]),
            name=str(r["name"]),
            description=r["description"],
            is_active=bool(r["is_active"]),
            created_at=r["created_at"],
            sku_count=int(r["sku_count"] or 0),
        )
        for r in rows
    ]


@router.post("/categories", status_code=201, response_model=CategoryOut)
def create_category(
    payload: CategoryCreateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> CategoryOut:
    code = payload.code.strip().upper()
    name = payload.name.strip()
    if not code or not name:
        raise HTTPException(status_code=422, detail="code and name must be non-empty")
    try:
        row = db.execute(
            text(
                """
                INSERT INTO categories (code, name, description)
                VALUES (:code, :name, :desc)
                RETURNING category_id, code, name, description, is_active, created_at
                """
            ),
            {"code": code, "name": name, "desc": payload.description},
        ).mappings().one()
        record_audit(db, actor, "CATEGORY_CREATE", "CATEGORY", row["category_id"], {"code": code, "name": name})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Category code or name already exists")

    return CategoryOut(
        category_id=int(row["category_id"]),
        code=str(row["code"]),
        name=str(row["name"]),
        description=row["description"],
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
        sku_count=0,
    )


@router.put("/categories/{category_id}", response_model=CategoryOut)
def update_category(
    category_id: int,
    payload: CategoryUpdateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> CategoryOut:
    existing = db.execute(
        text("SELECT * FROM categories WHERE category_id = :cid FOR UPDATE"),
        {"cid": category_id},
    ).mappings().first()
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Category {category_id} not found")

    new_code = payload.code.strip().upper() if payload.code is not None else existing["code"]
    new_name = payload.name.strip() if payload.name is not None else existing["name"]
    new_desc = payload.description if payload.description is not None else existing["description"]
    new_active = payload.is_active if payload.is_active is not None else bool(existing["is_active"])

    try:
        row = db.execute(
            text(
                """
                UPDATE categories
                SET code = :code, name = :name, description = :desc, is_active = :active
                WHERE category_id = :cid
                RETURNING category_id, code, name, description, is_active, created_at
                """
            ),
            {"code": new_code, "name": new_name, "desc": new_desc, "active": new_active, "cid": category_id},
        ).mappings().one()

        if new_name != existing["name"]:
            db.execute(
                text("UPDATE products SET category = :name WHERE category_id = :cid"),
                {"name": new_name, "cid": category_id},
            )
        record_audit(db, actor, "CATEGORY_UPDATE", "CATEGORY", category_id, {"code": new_code, "name": new_name})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Category code or name already exists")

    sku_count = int(
        db.execute(
            text("SELECT COUNT(*) FROM products WHERE category_id = :cid AND is_active = TRUE"),
            {"cid": category_id},
        ).scalar_one()
    )
    return CategoryOut(
        category_id=int(row["category_id"]),
        code=str(row["code"]),
        name=str(row["name"]),
        description=row["description"],
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
        sku_count=sku_count,
    )


@router.delete("/categories/{category_id}", response_model=CategoryOut)
def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> CategoryOut:
    existing = db.execute(
        text("SELECT * FROM categories WHERE category_id = :cid FOR UPDATE"),
        {"cid": category_id},
    ).mappings().first()
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Category {category_id} not found")

    active_refs = int(
        db.execute(
            text("SELECT COUNT(*) FROM products WHERE category_id = :cid AND is_active = TRUE"),
            {"cid": category_id},
        ).scalar_one()
    )
    if active_refs > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot deactivate category: {active_refs} active product(s) still reference it",
        )

    row = db.execute(
        text(
            """
            UPDATE categories SET is_active = FALSE WHERE category_id = :cid
            RETURNING category_id, code, name, description, is_active, created_at
            """
        ),
        {"cid": category_id},
    ).mappings().one()
    record_audit(db, actor, "CATEGORY_DELETE", "CATEGORY", category_id, {"code": row["code"]})
    db.commit()

    return CategoryOut(
        category_id=int(row["category_id"]),
        code=str(row["code"]),
        name=str(row["name"]),
        description=row["description"],
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
        sku_count=0,
    )


def _fetch_product_item(db: Session, product_id: int) -> ProductItem:
    row = db.execute(
        text(
            """
            SELECT
                p.product_id, p.sku_code, p.product_name, p.category, p.category_id,
                p.supplier_id, s.supplier_name, p.is_active,
                p.unit_cost, p.selling_price, p.current_stock,
                COALESCE(vo.on_order_qty, p.on_order_qty) AS on_order_qty,
                p.lead_time_days, p.min_order_qty,
                p.order_multiple, p.ordering_cost, p.holding_cost_rate,
                ia.abc_class, ia.xyz_class, ia.total_revenue_90d, ia.cv_score,
                ia.avg_daily_demand, ia.demand_std_dev, ia.demand_lead_time,
                ia.demand_60d, ia.safety_stock, ia.reorder_point,
                ia.recommended_order_qty, ia.days_until_stockout, ia.risk_status,
                ia.model_used, ia.model_mape, ia.model_wape, ia.baseline_mape,
                ia.low_confidence, ia.as_of_date,
                ia.lead_time_mean, ia.lead_time_std, ia.lead_time_obs, ia.ss_method,
                ia.eoq, ia.order_policy, ia.order_cycle_days,
                ia.annual_cost_policy, ia.annual_cost_baseline,
                ia.censored_days_90d, ia.censored_pct_90d, ia.lost_units_90d,
                ia.lost_revenue_90d, ia.demand_corrected, ia.long_stockout
            FROM products p
            LEFT JOIN inventory_analytics ia ON ia.product_id = p.product_id
            LEFT JOIN v_on_order vo ON vo.product_id = p.product_id
            LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE p.product_id = :pid
            """
        ),
        {"pid": product_id},
    ).mappings().one()
    return _row_to_product_item(dict(row))


@router.post("/products", status_code=201, response_model=MasterProductResponse)
def create_master_product(
    payload: MasterProductCreateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> MasterProductResponse:
    cat = db.execute(
        text("SELECT category_id, name FROM categories WHERE category_id = :cid AND is_active = TRUE"),
        {"cid": payload.category_id},
    ).mappings().first()
    if cat is None:
        raise HTTPException(status_code=422, detail=f"Invalid or inactive category_id {payload.category_id}")

    if payload.supplier_id is not None:
        sup = db.execute(
            text("SELECT supplier_id FROM suppliers WHERE supplier_id = :sid AND is_active = TRUE"),
            {"sid": payload.supplier_id},
        ).first()
        if sup is None:
            raise HTTPException(status_code=422, detail=f"Invalid or inactive supplier_id {payload.supplier_id}")

    sku = payload.sku_code.strip()
    try:
        pid = int(
            db.execute(
                text(
                    """
                    INSERT INTO products (
                        sku_code, product_name, category, category_id, supplier_id,
                        unit_cost, selling_price, current_stock,
                        lead_time_days, min_order_qty, ordering_cost,
                        holding_cost_rate, order_multiple
                    ) VALUES (
                        :sku, :name, :cat_name, :cat_id, :sup_id,
                        :cost, :price, :stock,
                        :lt, :moq, :ord_cost,
                        :hold_rate, :mult
                    )
                    RETURNING product_id
                    """
                ),
                {
                    "sku": sku,
                    "name": payload.product_name.strip(),
                    "cat_name": cat["name"],
                    "cat_id": int(cat["category_id"]),
                    "sup_id": payload.supplier_id,
                    "cost": payload.unit_cost,
                    "price": payload.selling_price,
                    "stock": payload.current_stock,
                    "lt": payload.lead_time_days,
                    "moq": payload.min_order_qty,
                    "ord_cost": payload.ordering_cost,
                    "hold_rate": payload.holding_cost_rate,
                    "mult": payload.order_multiple,
                },
            ).scalar_one()
        )
        upsert_default_warehouse_stock(db, pid, payload.current_stock)
        if payload.supplier_id is not None:
            db.execute(
                text(
                    """
                    INSERT INTO supplier_products (
                        product_id, supplier_id, unit_cost, lead_time_days, min_order_qty, is_primary
                    ) VALUES (:pid, :sid, :uc, :lt, :moq, TRUE)
                    ON CONFLICT (product_id, supplier_id) DO NOTHING
                    """
                ),
                {
                    "pid": pid,
                    "sid": payload.supplier_id,
                    "uc": payload.unit_cost,
                    "lt": payload.lead_time_days,
                    "moq": payload.min_order_qty,
                },
            )
        record_audit(db, actor, "PRODUCT_CREATE", "PRODUCT", pid, {"sku_code": sku})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"SKU {sku} already exists")

    return MasterProductResponse(product=_fetch_product_item(db, pid), analytics_stale=True)


@router.put("/products/{product_id}", response_model=MasterProductResponse)
def update_master_product(
    product_id: int,
    payload: MasterProductUpdateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> MasterProductResponse:
    existing = db.execute(
        text("SELECT * FROM products WHERE product_id = :pid FOR UPDATE"),
        {"pid": product_id},
    ).mappings().first()
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")

    cat_id = payload.category_id if payload.category_id is not None else existing["category_id"]
    cat_name = existing["category"]
    if payload.category_id is not None:
        cat = db.execute(
            text("SELECT category_id, name FROM categories WHERE category_id = :cid"),
            {"cid": payload.category_id},
        ).mappings().first()
        if cat is None:
            raise HTTPException(status_code=422, detail=f"Invalid category_id {payload.category_id}")
        cat_name = str(cat["name"])

    sup_id = payload.supplier_id if payload.supplier_id is not None else existing["supplier_id"]
    try:
        db.execute(
            text(
                """
                UPDATE products SET
                    sku_code = :sku,
                    product_name = :name,
                    category = :cat_name,
                    category_id = :cat_id,
                    supplier_id = :sup_id,
                    unit_cost = :cost,
                    selling_price = :price,
                    current_stock = :stock,
                    lead_time_days = :lt,
                    min_order_qty = :moq,
                    ordering_cost = :ord_cost,
                    holding_cost_rate = :hold_rate,
                    order_multiple = :mult,
                    is_active = :active
                WHERE product_id = :pid
                """
            ),
            {
                "sku": payload.sku_code.strip() if payload.sku_code is not None else existing["sku_code"],
                "name": payload.product_name.strip() if payload.product_name is not None else existing["product_name"],
                "cat_name": cat_name,
                "cat_id": cat_id,
                "sup_id": sup_id,
                "cost": payload.unit_cost if payload.unit_cost is not None else float(existing["unit_cost"]),
                "price": payload.selling_price if payload.selling_price is not None else float(existing["selling_price"]),
                "stock": payload.current_stock if payload.current_stock is not None else int(existing["current_stock"]),
                "lt": payload.lead_time_days if payload.lead_time_days is not None else int(existing["lead_time_days"]),
                "moq": payload.min_order_qty if payload.min_order_qty is not None else int(existing["min_order_qty"]),
                "ord_cost": payload.ordering_cost if payload.ordering_cost is not None else float(existing["ordering_cost"]),
                "hold_rate": payload.holding_cost_rate if payload.holding_cost_rate is not None else float(existing["holding_cost_rate"]),
                "mult": payload.order_multiple if payload.order_multiple is not None else int(existing["order_multiple"]),
                "active": payload.is_active if payload.is_active is not None else bool(existing["is_active"]),
                "pid": product_id,
            },
        )
        if payload.current_stock is not None:
            upsert_default_warehouse_stock(db, product_id, payload.current_stock)
        if payload.supplier_id is not None:
            db.execute(
                text(
                    """
                    INSERT INTO supplier_products (
                        product_id, supplier_id, unit_cost, lead_time_days, min_order_qty, is_primary
                    ) VALUES (:pid, :sid, :uc, :lt, :moq, TRUE)
                    ON CONFLICT (product_id, supplier_id) DO NOTHING
                    """
                ),
                {
                    "pid": product_id,
                    "sid": payload.supplier_id,
                    "uc": payload.unit_cost if payload.unit_cost is not None else float(existing["unit_cost"]),
                    "lt": payload.lead_time_days if payload.lead_time_days is not None else int(existing["lead_time_days"]),
                    "moq": payload.min_order_qty if payload.min_order_qty is not None else int(existing["min_order_qty"]),
                },
            )
        record_audit(db, actor, "PRODUCT_UPDATE", "PRODUCT", product_id, {"sku_code": payload.sku_code or existing["sku_code"]})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate sku_code")

    return MasterProductResponse(product=_fetch_product_item(db, product_id), analytics_stale=True)


@router.patch("/products/{product_id}/status", response_model=MasterProductResponse)
def toggle_product_status(
    product_id: int,
    payload: MasterProductStatusRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> MasterProductResponse:
    res = db.execute(
        text("UPDATE products SET is_active = :active WHERE product_id = :pid RETURNING product_id"),
        {"active": payload.is_active, "pid": product_id},
    ).first()
    if res is None:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")
    record_audit(db, actor, "PRODUCT_STATUS", "PRODUCT", product_id, {"is_active": payload.is_active})
    db.commit()
    return MasterProductResponse(product=_fetch_product_item(db, product_id), analytics_stale=True)
