"""[P9-API-01] Smart Ingestion, Saved Mapping Profiles, Quarantine & Idempotent Push API."""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.audit import record_audit
from backend.auth import Actor, require_role
from backend.data_prep import (
    TargetKind,
    clean_and_normalize_rows,
    read_tabular_bytes,
    suggest_column_mapping,
)
from backend.database import get_db
from backend.routers.warehouses import upsert_default_warehouse_stock

router = APIRouter(prefix="/api/data-prep", tags=["data-prep"])
ingest_router = APIRouter(prefix="/api/ingest", tags=["ingest"])

MAX_INGEST_BYTES = 15 * 1024 * 1024


class ProfileCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    target_kind: TargetKind
    column_mapping: dict[str, str] = Field(default_factory=dict)
    cleaning_rules: dict[str, Any] = Field(default_factory=dict)


class QuarantineResolveRequest(BaseModel):
    edited_payload: dict[str, Any]


class JsonIngestRequest(BaseModel):
    source_name: str = "external-api"
    rows: list[dict[str, Any]]
    column_mapping: dict[str, str] = Field(default_factory=dict)
    cleaning_rules: dict[str, Any] = Field(default_factory=dict)
    orphan_policy: Literal["QUARANTINE", "AUTO_CREATE_DRAFT"] = "QUARANTINE"
    conflict_mode: Literal["UPSERT", "REPLACE_DATE_RANGE"] = "UPSERT"
    idempotency_key: str | None = None


def _parse_json_param(raw: str | None, default: Any) -> Any:
    if not raw or not raw.strip():
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid JSON parameter: {exc}") from exc


def _ensure_category(db: Session, category_name: str) -> int:
    code = re.sub(r"[^A-Za-z0-9]", "", category_name).upper()[:6] or "CAT"
    row = db.execute(
        text(
            """
            INSERT INTO categories (code, name)
            VALUES (:code, :name)
            ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
            RETURNING category_id
            """
        ),
        {"code": code, "name": category_name},
    ).first()
    return int(row[0])


def _upsert_products_rows(db: Session, clean_rows: list[dict[str, Any]]) -> int:
    cat_cache: dict[str, int] = {}
    affected = 0
    for r in clean_rows:
        cat_name = r["category"]
        if cat_name not in cat_cache:
            cat_cache[cat_name] = _ensure_category(db, cat_name)
        res = db.execute(
            text(
                """
                INSERT INTO products (
                    sku_code, product_name, category, category_id,
                    unit_cost, selling_price, current_stock, on_order_qty,
                    lead_time_days, min_order_qty, ordering_cost,
                    holding_cost_rate, order_multiple, is_active, data_status
                ) VALUES (
                    :sku_code, :product_name, :category, :category_id,
                    :unit_cost, :selling_price, :current_stock, 0,
                    :lead_time_days, :min_order_qty, :ordering_cost,
                    :holding_cost_rate, :order_multiple, TRUE, 'ACTIVE'
                )
                ON CONFLICT (sku_code) DO UPDATE SET
                    product_name      = EXCLUDED.product_name,
                    category          = EXCLUDED.category,
                    category_id       = EXCLUDED.category_id,
                    unit_cost         = EXCLUDED.unit_cost,
                    selling_price     = EXCLUDED.selling_price,
                    current_stock     = EXCLUDED.current_stock,
                    lead_time_days    = EXCLUDED.lead_time_days,
                    min_order_qty     = EXCLUDED.min_order_qty,
                    ordering_cost     = EXCLUDED.ordering_cost,
                    holding_cost_rate = EXCLUDED.holding_cost_rate,
                    order_multiple    = EXCLUDED.order_multiple,
                    is_active         = TRUE,
                    data_status       = 'ACTIVE'
                RETURNING product_id
                """
            ),
            {**r, "category_id": cat_cache[cat_name]},
        ).first()
        if res:
            upsert_default_warehouse_stock(db, int(res[0]), int(r["current_stock"]))
        affected += 1
    return affected


def _upsert_daily_sales_rows(
    db: Session,
    clean_rows: list[dict[str, Any]],
    *,
    orphan_policy: Literal["QUARANTINE", "AUTO_CREATE_DRAFT"],
    conflict_mode: Literal["UPSERT", "REPLACE_DATE_RANGE"],
    quarantine_rows: list[dict[str, Any]],
) -> tuple[int, int]:
    prod_map = {
        str(r["sku_code"]).upper(): {"product_id": int(r["product_id"]), "selling_price": float(r["selling_price"] or 0)}
        for r in db.execute(text("SELECT product_id, sku_code, selling_price FROM products")).mappings().all()
    }

    draft_skus_created = 0
    ready_rows: list[dict[str, Any]] = []
    for idx, r in enumerate(clean_rows, start=1):
        sku = r["sku_code"].upper()
        pinfo = prod_map.get(sku)
        if pinfo is None:
            if orphan_policy == "AUTO_CREATE_DRAFT":
                cat_id = _ensure_category(db, "Draft / Unmapped")
                ins = db.execute(
                    text(
                        """
                        INSERT INTO products (
                            sku_code, product_name, category, category_id,
                            unit_cost, selling_price, current_stock, on_order_qty,
                            lead_time_days, min_order_qty, ordering_cost,
                            holding_cost_rate, order_multiple, is_active, data_status
                        ) VALUES (
                            :sku_code, :product_name, 'Draft / Unmapped', :cat_id,
                            0, 0, 0, 0, 7, 1, 25, 0.20, 1, TRUE, 'DRAFT'
                        )
                        ON CONFLICT (sku_code) DO UPDATE SET sku_code = EXCLUDED.sku_code
                        RETURNING product_id
                        """
                    ),
                    {"sku_code": sku, "product_name": f"{sku} (Draft)", "cat_id": cat_id},
                ).first()
                pinfo = {"product_id": int(ins[0]), "selling_price": 0.0}
                prod_map[sku] = pinfo
                draft_skus_created += 1
            else:
                quarantine_rows.append(
                    {
                        "row_number": idx,
                        "raw_payload": r,
                        "error_code": "UNKNOWN_SKU",
                        "error_message": f"SKU '{sku}' does not exist in products master",
                    }
                )
                continue
        rev_val = r["revenue"] if r["revenue"] is not None else round(r["quantity_sold"] * pinfo["selling_price"], 2)
        ready_rows.append({**r, "product_id": pinfo["product_id"], "revenue": rev_val})

    if conflict_mode == "REPLACE_DATE_RANGE" and ready_rows:
        dates = [dt.date.fromisoformat(r["sale_date"]) for r in ready_rows]
        pids = sorted({r["product_id"] for r in ready_rows})
        db.execute(
            text(
                """
                DELETE FROM daily_sales
                WHERE product_id = ANY(:pids)
                  AND sale_date BETWEEN :d_min AND :d_max
                """
            ),
            {"pids": pids, "d_min": min(dates), "d_max": max(dates)},
        )

    affected = 0
    for r in ready_rows:
        sdate = dt.date.fromisoformat(r["sale_date"])
        db.execute(
            text(
                """
                INSERT INTO daily_sales (product_id, sale_date, quantity_sold, revenue, is_promo)
                VALUES (:product_id, :sale_date, :quantity_sold, :revenue, :is_promo)
                ON CONFLICT (product_id, sale_date) DO UPDATE SET
                    quantity_sold = EXCLUDED.quantity_sold,
                    revenue       = COALESCE(EXCLUDED.revenue, daily_sales.revenue),
                    is_promo      = EXCLUDED.is_promo
                """
            ),
            {
                "product_id": r["product_id"],
                "sale_date": sdate,
                "quantity_sold": r["quantity_sold"],
                "revenue": r["revenue"],
                "is_promo": r["is_promo"],
            },
        )
        if r["end_stock"] is not None:
            db.execute(
                text(
                    """
                    INSERT INTO inventory_snapshots (product_id, snapshot_date, end_stock)
                    VALUES (:product_id, :snapshot_date, :end_stock)
                    ON CONFLICT (product_id, snapshot_date) DO UPDATE SET end_stock = EXCLUDED.end_stock
                    """
                ),
                {"product_id": r["product_id"], "snapshot_date": sdate, "end_stock": r["end_stock"]},
            )
        affected += 1

    return affected, draft_skus_created


def _commit_cleaned_batch(
    db: Session,
    *,
    source_name: str,
    target_kind: TargetKind,
    raw_rows: list[dict[str, Any]],
    column_mapping: dict[str, str],
    cleaning_rules: dict[str, Any],
    orphan_policy: Literal["QUARANTINE", "AUTO_CREATE_DRAFT"],
    conflict_mode: Literal["UPSERT", "REPLACE_DATE_RANGE"],
    profile_id: int | None,
    idempotency_key: str | None,
    actor: Actor,
) -> dict[str, Any]:
    if idempotency_key:
        existing = db.execute(
            text(
                """
                SELECT id, status, total_rows, clean_rows, auto_fixed_rows, quarantined_rows, cleaning_summary
                FROM import_batches
                WHERE idempotency_key = :ikey
                """
            ),
            {"ikey": idempotency_key},
        ).mappings().first()
        if existing:
            return {
                "batch_id": int(existing["id"]),
                "replay": True,
                "status": existing["status"],
                "summary": {
                    **(existing["cleaning_summary"] or {}),
                    "total_rows": existing["total_rows"],
                    "clean_rows": existing["clean_rows"],
                    "auto_fixed_rows": existing["auto_fixed_rows"],
                    "quarantined_rows": existing["quarantined_rows"],
                },
                "quarantine_count": int(existing["quarantined_rows"]),
                "analytics_stale": False,
            }

    cleaned = clean_and_normalize_rows(raw_rows, target_kind, column_mapping, cleaning_rules)
    clean_rows = cleaned["clean_rows"]
    quarantine_rows = list(cleaned["quarantine_rows"])
    summary = dict(cleaned["summary"])

    draft_skus_created = 0
    if target_kind == "products":
        committed = _upsert_products_rows(db, clean_rows)
    else:
        committed, draft_skus_created = _upsert_daily_sales_rows(
            db,
            clean_rows,
            orphan_policy=orphan_policy,
            conflict_mode=conflict_mode,
            quarantine_rows=quarantine_rows,
        )

    summary["clean_rows"] = committed
    summary["quarantined_rows"] = len(quarantine_rows)
    summary["draft_skus_created"] = draft_skus_created

    batch_status = "COMPLETED"
    if quarantine_rows and committed > 0:
        batch_status = "PARTIAL"
    elif quarantine_rows and committed == 0:
        batch_status = "FAILED"

    batch_row = db.execute(
        text(
            """
            INSERT INTO import_batches (
                source_name, target_kind, idempotency_key, profile_id, status,
                total_rows, clean_rows, auto_fixed_rows, quarantined_rows, cleaning_summary, actor_name
            ) VALUES (
                :source_name, :target_kind, :idempotency_key, :profile_id, :status,
                :total_rows, :clean_rows, :auto_fixed_rows, :quarantined_rows, CAST(:summary AS jsonb), :actor_name
            )
            RETURNING id
            """
        ),
        {
            "source_name": source_name[:255],
            "target_kind": target_kind,
            "idempotency_key": idempotency_key,
            "profile_id": profile_id,
            "status": batch_status,
            "total_rows": summary["total_rows"],
            "clean_rows": committed,
            "auto_fixed_rows": summary["auto_fixed_rows"],
            "quarantined_rows": len(quarantine_rows),
            "summary": json.dumps(summary),
            "actor_name": actor.username,
        },
    ).first()
    batch_id = int(batch_row[0])

    for q in quarantine_rows:
        db.execute(
            text(
                """
                INSERT INTO import_quarantine_rows (batch_id, row_number, raw_payload, error_code, error_message)
                VALUES (:batch_id, :row_number, CAST(:raw_payload AS jsonb), :error_code, :error_message)
                """
            ),
            {
                "batch_id": batch_id,
                "row_number": q["row_number"],
                "raw_payload": json.dumps(q["raw_payload"], default=str),
                "error_code": q["error_code"],
                "error_message": q["error_message"],
            },
        )

    record_audit(
        db,
        actor,
        f"DATA_PREP_COMMIT_{target_kind.upper()}",
        "import_batches",
        str(batch_id),
        {"committed": committed, "quarantined": len(quarantine_rows), "draft_skus": draft_skus_created},
    )
    db.commit()

    return {
        "batch_id": batch_id,
        "replay": False,
        "status": batch_status,
        "summary": summary,
        "quarantine_count": len(quarantine_rows),
        "analytics_stale": committed > 0,
    }


@router.post("/inspect")
async def inspect_file(
    file: UploadFile = File(...),
    target_kind: TargetKind = Form("daily_sales"),
    sheet_name: str | None = Form(None),
    header_row: int | None = Form(None),
    _actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> dict[str, Any]:
    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_INGEST_BYTES:
        raise HTTPException(status_code=422, detail="File exceeds 15 MB limit")
    try:
        parsed = read_tabular_bytes(
            raw_bytes,
            file.filename or "upload.csv",
            sheet_name=sheet_name,
            header_row=header_row,
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Failed to parse file: {exc}") from exc

    suggested = suggest_column_mapping(parsed["headers"], target_kind)
    return {
        "filename": file.filename,
        "file_type": parsed["file_type"],
        "encoding": parsed["encoding"],
        "delimiter": parsed["delimiter"],
        "sheets": parsed["sheets"],
        "selected_sheet": parsed["selected_sheet"],
        "detected_header_row": parsed["detected_header_row"],
        "headers": parsed["headers"],
        "total_raw_rows": parsed["total_raw_rows"],
        "stripped_footer_rows": parsed["stripped_footer_rows"],
        "sample_rows": parsed["rows"][:10],
        "suggested_mapping": suggested,
    }


@router.post("/preview")
async def preview_cleaning(
    file: UploadFile = File(...),
    target_kind: TargetKind = Form("daily_sales"),
    column_mapping: str = Form("{}"),
    cleaning_rules: str = Form("{}"),
    sheet_name: str | None = Form(None),
    header_row: int | None = Form(None),
    _actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> dict[str, Any]:
    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_INGEST_BYTES:
        raise HTTPException(status_code=422, detail="File exceeds 15 MB limit")
    mapping = _parse_json_param(column_mapping, {})
    rules = _parse_json_param(cleaning_rules, {})
    parsed = read_tabular_bytes(raw_bytes, file.filename or "upload.csv", sheet_name=sheet_name, header_row=header_row)
    if not mapping:
        mapping = suggest_column_mapping(parsed["headers"], target_kind)
    res = clean_and_normalize_rows(parsed["rows"], target_kind, mapping, rules)
    return {
        "summary": res["summary"],
        "sample_clean_rows": res["clean_rows"][:25],
        "sample_quarantine_rows": res["quarantine_rows"][:25],
        "column_mapping": mapping,
    }


@router.post("/commit")
async def commit_cleaned_upload(
    file: UploadFile = File(...),
    target_kind: TargetKind = Form("daily_sales"),
    column_mapping: str = Form("{}"),
    cleaning_rules: str = Form("{}"),
    orphan_policy: Literal["QUARANTINE", "AUTO_CREATE_DRAFT"] = Form("QUARANTINE"),
    conflict_mode: Literal["UPSERT", "REPLACE_DATE_RANGE"] = Form("UPSERT"),
    profile_id: int | None = Form(None),
    idempotency_key: str | None = Form(None),
    sheet_name: str | None = Form(None),
    header_row: int | None = Form(None),
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> dict[str, Any]:
    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_INGEST_BYTES:
        raise HTTPException(status_code=422, detail="File exceeds 15 MB limit")
    mapping = _parse_json_param(column_mapping, {})
    rules = _parse_json_param(cleaning_rules, {})
    parsed = read_tabular_bytes(raw_bytes, file.filename or "upload.csv", sheet_name=sheet_name, header_row=header_row)
    if not mapping:
        mapping = suggest_column_mapping(parsed["headers"], target_kind)
    return _commit_cleaned_batch(
        db,
        source_name=file.filename or "upload.csv",
        target_kind=target_kind,
        raw_rows=parsed["rows"],
        column_mapping=mapping,
        cleaning_rules=rules,
        orphan_policy=orphan_policy,
        conflict_mode=conflict_mode,
        profile_id=profile_id,
        idempotency_key=idempotency_key.strip() if idempotency_key else None,
        actor=actor,
    )


@router.get("/profiles")
def list_profiles(
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[dict[str, Any]]:
    rows = db.execute(
        text(
            """
            SELECT id, name, target_kind, column_mapping, cleaning_rules, created_at, updated_at
            FROM import_profiles
            ORDER BY name ASC
            """
        )
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/profiles")
def upsert_profile(
    body: ProfileCreate,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> dict[str, Any]:
    row = db.execute(
        text(
            """
            INSERT INTO import_profiles (name, target_kind, column_mapping, cleaning_rules)
            VALUES (:name, :target_kind, CAST(:mapping AS jsonb), CAST(:rules AS jsonb))
            ON CONFLICT (name) DO UPDATE SET
                target_kind    = EXCLUDED.target_kind,
                column_mapping = EXCLUDED.column_mapping,
                cleaning_rules = EXCLUDED.cleaning_rules,
                updated_at     = CURRENT_TIMESTAMP
            RETURNING id, name, target_kind, column_mapping, cleaning_rules, created_at, updated_at
            """
        ),
        {
            "name": body.name.strip(),
            "target_kind": body.target_kind,
            "mapping": json.dumps(body.column_mapping),
            "rules": json.dumps(body.cleaning_rules),
        },
    ).mappings().first()
    record_audit(db, actor, "UPSERT_IMPORT_PROFILE", "import_profiles", str(row["id"]), {"name": body.name})
    db.commit()
    return dict(row)


@router.delete("/profiles/{profile_id}")
def delete_profile(
    profile_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> dict[str, Any]:
    res = db.execute(text("DELETE FROM import_profiles WHERE id = :id"), {"id": profile_id})
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Profile not found")
    record_audit(db, actor, "DELETE_IMPORT_PROFILE", "import_profiles", str(profile_id))
    db.commit()
    return {"deleted": True, "id": profile_id}


@router.get("/batches")
def list_batches(
    limit: int = 30,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[dict[str, Any]]:
    rows = db.execute(
        text(
            """
            SELECT id, source_name, target_kind, idempotency_key, profile_id, status,
                   total_rows, clean_rows, auto_fixed_rows, quarantined_rows, cleaning_summary,
                   actor_name, created_at
            FROM import_batches
            ORDER BY id DESC
            LIMIT :lim
            """
        ),
        {"lim": min(100, max(1, limit))},
    ).mappings().all()
    return [dict(r) for r in rows]


@router.get("/quarantine")
def list_quarantine_rows(
    batch_id: int | None = None,
    status: str = "OPEN",
    limit: int = 100,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[dict[str, Any]]:
    clauses = ["q.status = :status"]
    params: dict[str, Any] = {"status": status.upper(), "lim": min(250, max(1, limit))}
    if batch_id is not None:
        clauses.append("q.batch_id = :batch_id")
        params["batch_id"] = batch_id
    rows = db.execute(
        text(
            f"""
            SELECT q.id, q.batch_id, b.source_name, b.target_kind, q.row_number,
                   q.raw_payload, q.error_code, q.error_message, q.status, q.resolved_at
            FROM import_quarantine_rows q
            JOIN import_batches b ON b.id = q.batch_id
            WHERE {' AND '.join(clauses)}
            ORDER BY q.id DESC
            LIMIT :lim
            """
        ),
        params,
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/quarantine/{row_id}/resolve")
def resolve_quarantine_row(
    row_id: int,
    body: QuarantineResolveRequest,
    orphan_policy: Literal["QUARANTINE", "AUTO_CREATE_DRAFT"] = "QUARANTINE",
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> dict[str, Any]:
    qrow = db.execute(
        text(
            """
            SELECT q.id, q.batch_id, q.status, b.target_kind
            FROM import_quarantine_rows q
            JOIN import_batches b ON b.id = q.batch_id
            WHERE q.id = :id
            """
        ),
        {"id": row_id},
    ).mappings().first()
    if not qrow:
        raise HTTPException(status_code=404, detail="Quarantine row not found")
    if qrow["status"] != "OPEN":
        raise HTTPException(status_code=409, detail=f"Row already {qrow['status']}")

    target_kind: TargetKind = qrow["target_kind"]
    identity_mapping = {k: k for k in body.edited_payload.keys()}
    cleaned = clean_and_normalize_rows([body.edited_payload], target_kind, identity_mapping)
    if cleaned["quarantine_rows"] or not cleaned["clean_rows"]:
        err = cleaned["quarantine_rows"][0] if cleaned["quarantine_rows"] else {"error_message": "Validation failed"}
        raise HTTPException(status_code=422, detail=err["error_message"])

    extra_q: list[dict[str, Any]] = []
    if target_kind == "products":
        _upsert_products_rows(db, cleaned["clean_rows"])
    else:
        _upsert_daily_sales_rows(
            db,
            cleaned["clean_rows"],
            orphan_policy=orphan_policy,
            conflict_mode="UPSERT",
            quarantine_rows=extra_q,
        )
        if extra_q:
            raise HTTPException(status_code=422, detail=extra_q[0]["error_message"])

    db.execute(
        text(
            """
            UPDATE import_quarantine_rows
            SET status = 'RESOLVED', raw_payload = CAST(:payload AS jsonb), resolved_at = CURRENT_TIMESTAMP
            WHERE id = :id
            """
        ),
        {"id": row_id, "payload": json.dumps(body.edited_payload)},
    )
    record_audit(db, actor, "RESOLVE_QUARANTINE_ROW", "import_quarantine_rows", str(row_id))
    db.commit()
    return {"resolved": True, "id": row_id}


@router.post("/quarantine/{row_id}/dismiss")
def dismiss_quarantine_row(
    row_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> dict[str, Any]:
    res = db.execute(
        text(
            """
            UPDATE import_quarantine_rows
            SET status = 'DISMISSED', resolved_at = CURRENT_TIMESTAMP
            WHERE id = :id AND status = 'OPEN'
            """
        ),
        {"id": row_id},
    )
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Open quarantine row not found")
    record_audit(db, actor, "DISMISS_QUARANTINE_ROW", "import_quarantine_rows", str(row_id))
    db.commit()
    return {"dismissed": True, "id": row_id}


@router.get("/quarantine/export")
def export_quarantine_csv(
    batch_id: int | None = None,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> Response:
    clauses = ["q.status = 'OPEN'"]
    params: dict[str, Any] = {}
    if batch_id is not None:
        clauses.append("q.batch_id = :batch_id")
        params["batch_id"] = batch_id
    rows = db.execute(
        text(
            f"""
            SELECT q.id, q.batch_id, b.target_kind, q.row_number, q.error_code, q.error_message, q.raw_payload
            FROM import_quarantine_rows q
            JOIN import_batches b ON b.id = q.batch_id
            WHERE {' AND '.join(clauses)}
            ORDER BY q.id ASC
            """
        ),
        params,
    ).mappings().all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["quarantine_id", "batch_id", "target_kind", "row_number", "error_code", "error_message", "raw_payload_json"])
    for r in rows:
        writer.writerow(
            [
                r["id"],
                r["batch_id"],
                r["target_kind"],
                r["row_number"],
                r["error_code"],
                r["error_message"],
                json.dumps(r["raw_payload"]),
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="quarantine_rows.csv"'},
    )


@ingest_router.post("/sales")
def ingest_sales_json(
    body: JsonIngestRequest,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> dict[str, Any]:
    ikey = (idempotency_key_header or body.idempotency_key or "").strip() or None
    return _commit_cleaned_batch(
        db,
        source_name=body.source_name,
        target_kind="daily_sales",
        raw_rows=body.rows,
        column_mapping=body.column_mapping,
        cleaning_rules=body.cleaning_rules,
        orphan_policy=body.orphan_policy,
        conflict_mode=body.conflict_mode,
        profile_id=None,
        idempotency_key=ikey,
        actor=actor,
    )


@ingest_router.post("/products")
def ingest_products_json(
    body: JsonIngestRequest,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> dict[str, Any]:
    ikey = (idempotency_key_header or body.idempotency_key or "").strip() or None
    return _commit_cleaned_batch(
        db,
        source_name=body.source_name,
        target_kind="products",
        raw_rows=body.rows,
        column_mapping=body.column_mapping,
        cleaning_rules=body.cleaning_rules,
        orphan_policy=body.orphan_policy,
        conflict_mode=body.conflict_mode,
        profile_id=None,
        idempotency_key=ikey,
        actor=actor,
    )
