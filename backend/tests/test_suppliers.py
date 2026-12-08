"""[P4-SUP-01] Tests for Master Supplier CRUD and Supplier Scorecard."""

from __future__ import annotations

import datetime as dt

from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.database import SessionLocal
from backend.main import app

client = TestClient(app)


def test_supplier_crud_and_scorecard_math() -> None:
    # Create supplier
    c = client.post(
        "/api/master/suppliers",
        json={
            "supplier_code": "sup-tmp",
            "supplier_name": "Temp Supplier Ltd.",
            "contact_email": "tmp@sup.example",
            "default_lead_time_days": 8,
        },
    )
    assert c.status_code == 201
    sid = c.json()["supplier_id"]
    assert c.json()["supplier_code"] == "SUP-TMP"

    # Duplicate 409
    dup = client.post(
        "/api/master/suppliers",
        json={"supplier_code": "SUP-TMP", "supplier_name": "Dup"},
    )
    assert dup.status_code == 409

    # Create temp category + SKU linked to supplier
    cat_resp = client.post(
        "/api/master/categories",
        json={"code": "SUPCAT", "name": "Supplier Test Category"},
    )
    assert cat_resp.status_code == 201
    cat_id = cat_resp.json()["category_id"]

    p = client.post(
        "/api/master/products",
        json={
            "sku_code": "SUP-SKU-1",
            "product_name": "Supplier Test Item",
            "category_id": cat_id,
            "supplier_id": sid,
            "unit_cost": 10.0,
            "selling_price": 20.0,
            "current_stock": 10,
            "lead_time_days": 8,
            "min_order_qty": 1,
        },
    )
    if p.status_code != 201:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM suppliers WHERE supplier_id = :sid"), {"sid": sid})
            db.execute(text("DELETE FROM categories WHERE category_id = :cid"), {"cid": cat_id})
            db.commit()
    assert p.status_code == 201
    pid = p.json()["product"]["product_id"]
    assert p.json()["product"]["supplier_id"] == sid

    try:
        # Delete blocked while active SKU references it
        del_blk = client.delete(f"/api/master/suppliers/{sid}")
        assert del_blk.status_code == 409

        # Insert 2 RECEIVED POs for deterministic scorecard math:
        # PO1: on-time & in-full (ordered 10, received 10, delay 0)
        # PO2: late 3 days & partial (ordered 10, received 8, delay 3)
        with SessionLocal() as db:
            db.execute(
                text(
                    """
                    INSERT INTO purchase_orders (
                        product_id, supplier_id, order_date, expected_date, received_date,
                        quantity_ordered, quantity_received, unit_cost, status
                    ) VALUES
                    (:pid, :sid, :od1, :ed1, :rd1, 10, 10, 10.0, 'RECEIVED'),
                    (:pid, :sid, :od2, :ed2, :rd2, 10, 8,  10.0, 'RECEIVED')
                    """
                ),
                {
                    "pid": pid,
                    "sid": sid,
                    "od1": dt.date(2026, 11, 1),
                    "ed1": dt.date(2026, 11, 9),
                    "rd1": dt.date(2026, 11, 8),
                    "od2": dt.date(2026, 11, 10),
                    "ed2": dt.date(2026, 11, 18),
                    "rd2": dt.date(2026, 11, 21),
                },
            )
            db.commit()

        sc = client.get("/api/suppliers/scorecard")
        assert sc.status_code == 200
        row = next(r for r in sc.json() if r["supplier_id"] == sid)
        assert row["total_received_pos"] == 2
        assert row["on_time_rate_pct"] == 50.0
        assert row["in_full_rate_pct"] == 50.0
        assert row["otif_rate_pct"] == 50.0
        assert row["avg_delay_days"] == 1.5
        assert row["total_spend"] == 180.0

        # Deactivate SKU, then soft-deactivate supplier
        client.patch(f"/api/master/products/{pid}/status", json={"is_active": False})
        del_ok = client.delete(f"/api/master/suppliers/{sid}")
        assert del_ok.status_code == 200
        assert del_ok.json()["is_active"] is False
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM products WHERE product_id = :pid"), {"pid": pid})
            db.execute(text("DELETE FROM suppliers WHERE supplier_id = :sid"), {"sid": sid})
            db.execute(text("DELETE FROM categories WHERE category_id = :cid"), {"cid": cat_id})
            db.commit()
