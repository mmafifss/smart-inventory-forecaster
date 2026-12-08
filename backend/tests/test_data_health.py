"""[P9-TEST-03] Tests for Data Health summary, Store Closure Calendar, and Draft SKU activation."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.database import SessionLocal
from backend.main import app

client = TestClient(app)


def test_closures_and_data_health_summary_and_activate_draft() -> None:
    # 1. Closure CRUD
    c_date = "2026-12-25"
    c_res = client.post("/api/data-health/closures", json={"closure_date": c_date, "reason": "Christmas Holiday"})
    assert c_res.status_code in (200, 409)
    closure_id = c_res.json()["id"] if c_res.status_code == 200 else None

    c_list = client.get("/api/data-health/closures")
    assert c_list.status_code == 200
    assert any(r["closure_date"] == c_date for r in c_list.json())

    # 2. Draft SKU via ingest -> appears in summary -> activate
    sku = f"DRFT-{uuid.uuid4().hex[:5].upper()}"
    ing = client.post(
        "/api/ingest/sales",
        json={
            "source_name": "test-health",
            "rows": [{"sku_code": sku, "sale_date": "2026-12-06", "quantity_sold": "5"}],
            "orphan_policy": "AUTO_CREATE_DRAFT",
        },
    )
    assert ing.status_code == 200
    batch_id = ing.json()["batch_id"]

    summary = client.get("/api/data-health/summary")
    assert summary.status_code == 200
    sdata = summary.json()
    assert sdata["draft_sku_count"] >= 1
    draft_item = next(x for x in sdata["flagged_skus"] if x["sku_code"] == sku)
    assert draft_item["data_status"] == "DRAFT"

    act = client.post(
        f"/api/data-health/products/{draft_item['product_id']}/activate-draft",
        json={
            "product_name": "Activated Draft Item",
            "category": "Electronics",
            "unit_cost": 12.0,
            "selling_price": 25.0,
            "lead_time_days": 5,
            "min_order_qty": 4,
            "current_stock": 20,
        },
    )
    assert act.status_code == 200
    assert act.json()["data_status"] == "ACTIVE"

    if closure_id is not None:
        assert client.delete(f"/api/data-health/closures/{closure_id}").status_code == 200

    with SessionLocal() as db:
        db.execute(text("DELETE FROM products WHERE sku_code = :sku"), {"sku": sku})
        db.execute(text("DELETE FROM import_batches WHERE id = :id"), {"id": batch_id})
        db.commit()
