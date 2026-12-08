"""[P3-IMP-01] CSV Data Import endpoints (products & daily_sales) with atomic validation."""

from __future__ import annotations

import csv
import datetime as dt
import io
import re
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.audit import record_audit
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.routers.warehouses import upsert_default_warehouse_stock
from backend.schemas import ImportErrorItem, ImportSummaryResponse

router = APIRouter(prefix="/api/imports", tags=["imports"])

MAX_PRODUCTS_BYTES = 5 * 1024 * 1024
MAX_SALES_BYTES = 10 * 1024 * 1024

PRODUCTS_TEMPLATE = (
    "sku_code,product_name,category,unit_cost,selling_price,current_stock,lead_time_days,min_order_qty,ordering_cost,holding_cost_rate,order_multiple\n"
    "ELC-901,USB-C Hub 7-in-1,Electronics,18.50,34.99,120,10,10,25.00,0.20,5\n"
    "FMC-901,Matcha Latte Mix 500g,FMCG,6.20,12.50,240,5,12,20.00,0.22,6\n"
)

SALES_TEMPLATE = (
    "sku_code,sale_date,quantity_sold,revenue,is_promo,end_stock\n"
    "ELC-901,2026-12-01,15,,false,105\n"
    "ELC-901,2026-12-02,28,881.75,true,77\n"
)


def _decode_csv(raw_bytes: bytes, max_bytes: int) -> list[dict[str, str]]:
    if len(raw_bytes) > max_bytes:
        raise HTTPException(status_code=422, detail=f"File exceeds {max_bytes // (1024 * 1024)} MB limit")
    text_data = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text_data))
    if not reader.fieldnames:
        raise HTTPException(status_code=422, detail="CSV file is empty or missing header row")
    return [dict(row) for row in reader]


def _parse_bool(raw: str | None) -> bool:
    if raw is None or raw.strip() == "":
        return False
    val = raw.strip().lower()
    if val in ("true", "1", "yes"):
        return True
    if val in ("false", "0", "no"):
        return False
    raise ValueError(f"Invalid boolean '{raw}'")


@router.get("/templates/{kind}")
def download_template(
    kind: Literal["products", "daily_sales"],
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> Response:
    content = PRODUCTS_TEMPLATE if kind == "products" else SALES_TEMPLATE
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{kind}_template.csv"'},
    )


@router.post("/products", response_model=ImportSummaryResponse)
async def import_products_csv(
    file: UploadFile = File(...),
    dry_run: bool = False,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
):
    raw_bytes = await file.read()
    rows = _decode_csv(raw_bytes, MAX_PRODUCTS_BYTES)

    required_cols = {
        "sku_code",
        "product_name",
        "category",
        "unit_cost",
        "selling_price",
        "current_stock",
        "lead_time_days",
        "min_order_qty",
    }
    header_cols = {c.strip() for c in rows[0].keys()} if rows else set()
    missing = sorted(required_cols - header_cols)
    if missing:
        raise HTTPException(status_code=422, detail=f"Missing required column(s): {', '.join(missing)}")

    errors: list[ImportErrorItem] = []
    parsed_rows: list[dict] = []

    for idx, raw in enumerate(rows, start=2):
        sku = (raw.get("sku_code") or "").strip()
        name = (raw.get("product_name") or "").strip()
        cat = (raw.get("category") or "").strip()
        if not sku:
            errors.append(ImportErrorItem(row=idx, field="sku_code", message="sku_code is required"))
            continue
        if not name:
            errors.append(ImportErrorItem(row=idx, field="product_name", message="product_name is required"))
            continue
        if not cat:
            errors.append(ImportErrorItem(row=idx, field="category", message="category is required"))
            continue

        try:
            unit_cost = float(raw["unit_cost"])
            if unit_cost < 0:
                raise ValueError("must be >= 0")
        except Exception as exc:
            errors.append(ImportErrorItem(row=idx, field="unit_cost", message=str(exc)))
            continue

        try:
            selling_price = float(raw["selling_price"])
            if selling_price < 0:
                raise ValueError("must be >= 0")
        except Exception as exc:
            errors.append(ImportErrorItem(row=idx, field="selling_price", message=str(exc)))
            continue

        try:
            current_stock = int(raw["current_stock"])
            if current_stock < 0:
                raise ValueError("must be >= 0")
        except Exception as exc:
            errors.append(ImportErrorItem(row=idx, field="current_stock", message=str(exc)))
            continue

        try:
            lead_time_days = int(raw["lead_time_days"])
            if not (1 <= lead_time_days <= 45):
                raise ValueError("Must be between 1 and 45")
        except Exception as exc:
            errors.append(ImportErrorItem(row=idx, field="lead_time_days", message=str(exc)))
            continue

        try:
            min_order_qty = int(raw["min_order_qty"])
            if min_order_qty < 1:
                raise ValueError("must be >= 1")
        except Exception as exc:
            errors.append(ImportErrorItem(row=idx, field="min_order_qty", message=str(exc)))
            continue

        try:
            on_order_qty = int(raw["on_order_qty"]) if (raw.get("on_order_qty") or "").strip() else 0
            ordering_cost = float(raw["ordering_cost"]) if (raw.get("ordering_cost") or "").strip() else 25.0
            holding_cost_rate = float(raw["holding_cost_rate"]) if (raw.get("holding_cost_rate") or "").strip() else 0.20
            order_multiple = int(raw["order_multiple"]) if (raw.get("order_multiple") or "").strip() else 1
            if on_order_qty < 0 or ordering_cost < 0 or not (0.0 <= holding_cost_rate <= 1.0) or order_multiple < 1:
                raise ValueError("Invalid optional numeric bounds")
        except Exception as exc:
            errors.append(ImportErrorItem(row=idx, field="optional", message=str(exc)))
            continue

        parsed_rows.append(
            {
                "sku_code": sku,
                "product_name": name,
                "category": cat,
                "unit_cost": unit_cost,
                "selling_price": selling_price,
                "current_stock": current_stock,
                "on_order_qty": on_order_qty,
                "lead_time_days": lead_time_days,
                "min_order_qty": min_order_qty,
                "ordering_cost": ordering_cost,
                "holding_cost_rate": holding_cost_rate,
                "order_multiple": order_multiple,
            }
        )

    if errors:
        return JSONResponse(
            status_code=422,
            content=ImportSummaryResponse(
                dry_run=dry_run,
                rows_total=len(rows),
                rows_inserted_or_updated=0,
                rows_failed=len(errors),
                errors=errors,
                analytics_stale=False,
            ).model_dump(),
        )

    try:
        for cat_name in {r["category"] for r in parsed_rows}:
            code = re.sub(r"[^A-Za-z0-9]", "", cat_name).upper()[:6] or "CAT"
            db.execute(
                text(
                    """
                    INSERT INTO categories (code, name)
                    VALUES (:code, :name)
                    ON CONFLICT (name) DO NOTHING
                    """
                ),
                {"code": code, "name": cat_name},
            )

        cat_map = {
            str(r["name"]): int(r["category_id"])
            for r in db.execute(text("SELECT category_id, name FROM categories")).mappings().all()
        }

        for r in parsed_rows:
            res_row = db.execute(
                text(
                    """
                    INSERT INTO products (
                        sku_code, product_name, category, category_id,
                        unit_cost, selling_price, current_stock, on_order_qty,
                        lead_time_days, min_order_qty, ordering_cost,
                        holding_cost_rate, order_multiple, is_active
                    ) VALUES (
                        :sku_code, :product_name, :category, :category_id,
                        :unit_cost, :selling_price, :current_stock, :on_order_qty,
                        :lead_time_days, :min_order_qty, :ordering_cost,
                        :holding_cost_rate, :order_multiple, TRUE
                    )
                    ON CONFLICT (sku_code) DO UPDATE SET
                        product_name      = EXCLUDED.product_name,
                        category          = EXCLUDED.category,
                        category_id       = EXCLUDED.category_id,
                        unit_cost         = EXCLUDED.unit_cost,
                        selling_price     = EXCLUDED.selling_price,
                        current_stock     = EXCLUDED.current_stock,
                        on_order_qty      = EXCLUDED.on_order_qty,
                        lead_time_days    = EXCLUDED.lead_time_days,
                        min_order_qty     = EXCLUDED.min_order_qty,
                        ordering_cost     = EXCLUDED.ordering_cost,
                        holding_cost_rate = EXCLUDED.holding_cost_rate,
                        order_multiple    = EXCLUDED.order_multiple,
                        is_active         = TRUE
                    RETURNING product_id, current_stock
                    """
                ),
                {**r, "category_id": cat_map[r["category"]]},
            ).mappings().one()
            upsert_default_warehouse_stock(db, int(res_row["product_id"]), int(res_row["current_stock"]))

        if dry_run:
            db.rollback()
        else:
            record_audit(
                db,
                actor,
                "CSV_IMPORT_PRODUCTS",
                "IMPORT",
                file.filename,
                {"rows_total": len(rows), "rows_inserted_or_updated": len(parsed_rows)},
            )
            db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc))

    return ImportSummaryResponse(
        dry_run=dry_run,
        rows_total=len(rows),
        rows_inserted_or_updated=len(parsed_rows),
        rows_failed=0,
        errors=[],
        analytics_stale=not dry_run,
    )


@router.post("/daily-sales", response_model=ImportSummaryResponse)
async def import_daily_sales_csv(
    file: UploadFile = File(...),
    dry_run: bool = False,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
):
    raw_bytes = await file.read()
    rows = _decode_csv(raw_bytes, MAX_SALES_BYTES)

    required_cols = {"sku_code", "sale_date", "quantity_sold"}
    header_cols = {c.strip() for c in rows[0].keys()} if rows else set()
    missing = sorted(required_cols - header_cols)
    if missing:
        raise HTTPException(status_code=422, detail=f"Missing required column(s): {', '.join(missing)}")

    prod_map = {
        str(r["sku_code"]): (int(r["product_id"]), float(r["selling_price"]))
        for r in db.execute(text("SELECT product_id, sku_code, selling_price FROM products")).mappings().all()
    }

    errors: list[ImportErrorItem] = []
    sales_upserts: list[dict] = []
    snap_upserts: list[dict] = []

    for idx, raw in enumerate(rows, start=2):
        sku = (raw.get("sku_code") or "").strip()
        if sku not in prod_map:
            errors.append(ImportErrorItem(row=idx, field="sku_code", message=f"Unknown sku_code '{sku}'"))
            continue
        pid, price = prod_map[sku]

        try:
            sale_date = dt.date.fromisoformat((raw.get("sale_date") or "").strip())
        except Exception:
            errors.append(ImportErrorItem(row=idx, field="sale_date", message="Invalid ISO date (YYYY-MM-DD)"))
            continue

        try:
            qty = int((raw.get("quantity_sold") or "").strip())
            if qty < 0:
                raise ValueError("must be >= 0")
        except Exception as exc:
            errors.append(ImportErrorItem(row=idx, field="quantity_sold", message=str(exc)))
            continue

        try:
            is_promo = _parse_bool(raw.get("is_promo"))
        except Exception as exc:
            errors.append(ImportErrorItem(row=idx, field="is_promo", message=str(exc)))
            continue

        rev_raw = (raw.get("revenue") or "").strip()
        try:
            revenue = (
                float(rev_raw)
                if rev_raw != ""
                else round(qty * price * (0.9 if is_promo else 1.0), 2)
            )
            if revenue < 0:
                raise ValueError("must be >= 0")
        except Exception as exc:
            errors.append(ImportErrorItem(row=idx, field="revenue", message=str(exc)))
            continue

        sales_upserts.append(
            {
                "product_id": pid,
                "sale_date": sale_date,
                "quantity_sold": qty,
                "revenue": revenue,
                "is_promo": is_promo,
            }
        )

        stk_raw = (raw.get("end_stock") or "").strip()
        if stk_raw != "":
            try:
                end_stock = int(stk_raw)
                if end_stock < 0:
                    raise ValueError("must be >= 0")
                snap_upserts.append(
                    {
                        "product_id": pid,
                        "snapshot_date": sale_date,
                        "end_stock": end_stock,
                    }
                )
            except Exception as exc:
                errors.append(ImportErrorItem(row=idx, field="end_stock", message=str(exc)))
                continue

    if errors:
        return JSONResponse(
            status_code=422,
            content=ImportSummaryResponse(
                dry_run=dry_run,
                rows_total=len(rows),
                rows_inserted_or_updated=0,
                rows_failed=len(errors),
                errors=errors,
                analytics_stale=False,
            ).model_dump(),
        )

    try:
        db.execute(
            text(
                """
                INSERT INTO daily_sales (product_id, sale_date, quantity_sold, revenue, is_promo)
                VALUES (:product_id, :sale_date, :quantity_sold, :revenue, :is_promo)
                ON CONFLICT (product_id, sale_date) DO UPDATE SET
                    quantity_sold = EXCLUDED.quantity_sold,
                    revenue       = EXCLUDED.revenue,
                    is_promo      = EXCLUDED.is_promo
                """
            ),
            sales_upserts,
        )
        if snap_upserts:
            db.execute(
                text(
                    """
                    INSERT INTO inventory_snapshots (product_id, snapshot_date, end_stock)
                    VALUES (:product_id, :snapshot_date, :end_stock)
                    ON CONFLICT (product_id, snapshot_date) DO UPDATE SET
                        end_stock = EXCLUDED.end_stock
                    """
                ),
                snap_upserts,
            )
        if dry_run:
            db.rollback()
        else:
            record_audit(
                db,
                actor,
                "CSV_IMPORT_SALES",
                "IMPORT",
                file.filename,
                {"rows_total": len(rows), "rows_inserted_or_updated": len(sales_upserts)},
            )
            db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc))

    return ImportSummaryResponse(
        dry_run=dry_run,
        rows_total=len(rows),
        rows_inserted_or_updated=len(sales_upserts),
        rows_failed=0,
        errors=[],
        analytics_stale=not dry_run,
    )
