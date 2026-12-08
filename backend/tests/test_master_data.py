"""[P3-MD-01] Tests for Master Data Management (Categories & Products CRUD)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.database import SessionLocal
from backend.main import app

client = TestClient(app)


def test_categories_crud_and_cascade() -> None:
    # Create category
    c_resp = client.post(
        "/api/master/categories",
        json={"code": "tmpcat", "name": "Temp Category", "description": "Test"},
    )
    assert c_resp.status_code == 201
    cid = c_resp.json()["category_id"]
    assert c_resp.json()["code"] == "TMPCAT"

    # Duplicate 409
    dup = client.post("/api/master/categories", json={"code": "TMPCAT", "name": "Other"})
    assert dup.status_code == 409

    # Create SKU referencing category
    p_resp = client.post(
        "/api/master/products",
        json={
            "sku_code": "TMP-SKU-001",
            "product_name": "Temp Item",
            "category_id": cid,
            "unit_cost": 10.0,
            "selling_price": 15.0,
            "current_stock": 20,
            "lead_time_days": 5,
            "min_order_qty": 1,
        },
    )
    assert p_resp.status_code == 201
    pid = p_resp.json()["product"]["product_id"]
    assert p_resp.json()["analytics_stale"] is True

    try:
        # Delete category blocked (409) while active SKU references it
        del_blocked = client.delete(f"/api/master/categories/{cid}")
        assert del_blocked.status_code == 409

        # Rename category cascades to products.category
        upd = client.put(f"/api/master/categories/{cid}", json={"name": "Temp Renamed"})
        assert upd.status_code == 200
        with SessionLocal() as db:
            cat_str = db.execute(
                text("SELECT category FROM products WHERE product_id = :pid"),
                {"pid": pid},
            ).scalar_one()
        assert cat_str == "Temp Renamed"

        # Deactivate SKU -> excluded from default /api/products
        deact = client.patch(f"/api/master/products/{pid}/status", json={"is_active": False})
        assert deact.status_code == 200
        assert deact.json()["product"]["is_active"] is False

        listed = client.get("/api/products?search=TMP-SKU-001")
        assert listed.status_code == 200
        assert listed.json()["total"] == 0

        listed_inc = client.get("/api/products?search=TMP-SKU-001&include_inactive=true")
        assert listed_inc.json()["total"] == 1

        # Now category delete (soft-deactivate) succeeds
        del_ok = client.delete(f"/api/master/categories/{cid}")
        assert del_ok.status_code == 200
        assert del_ok.json()["is_active"] is False
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM products WHERE product_id = :pid"), {"pid": pid})
            db.execute(text("DELETE FROM categories WHERE category_id = :cid"), {"cid": cid})
            db.commit()


def test_master_product_validation_and_update() -> None:
    bad = client.post(
        "/api/master/products",
        json={
            "sku_code": "BAD-001",
            "product_name": "Bad",
            "category_id": 999999,
            "unit_cost": 10,
            "selling_price": 20,
        },
    )
    assert bad.status_code == 422

    bad_lt = client.post(
        "/api/master/products",
        json={
            "sku_code": "BAD-002",
            "product_name": "Bad LT",
            "category_id": 1,
            "unit_cost": 10,
            "selling_price": 20,
            "lead_time_days": 99,
        },
    )
    assert bad_lt.status_code == 422
