"""[P6-TEST-02] Inter-warehouse transfer rebalancing and lifecycle tests."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text

from analytics_engine.rebalancing import compute_transfer_recommendations
from backend.database import SessionLocal
from backend.main import app


def test_rebalancing_recommendations_unit() -> None:
    whs = [
        {"warehouse_id": 1, "name": "Central", "is_default": True},
        {"warehouse_id": 2, "name": "West", "is_default": False},
    ]
    rows = [
        {
            "warehouse_id": 1,
            "product_id": 10,
            "quantity": 100,
            "local_min_stock": 20,
            "sku_code": "ELC-001",
            "product_name": "Test Item",
            "unit_cost": 15.0,
            "reorder_point": 40,
        },
        {
            "warehouse_id": 2,
            "product_id": 10,
            "quantity": 2,
            "local_min_stock": 20,
            "sku_code": "ELC-001",
            "product_name": "Test Item",
            "unit_cost": 15.0,
            "reorder_point": 40,
        },
    ]
    recs = compute_transfer_recommendations(rows, whs)
    assert len(recs) == 1
    assert recs[0]["from_warehouse_id"] == 1
    assert recs[0]["to_warehouse_id"] == 2
    assert recs[0]["recommended_qty"] == 18


def test_transfer_lifecycle_and_cancel_rollback() -> None:
    with TestClient(app) as client:
        recs = client.get("/api/transfers/recommendations")
        assert recs.status_code == 200

        stock = client.get("/api/warehouses/stock").json()
        donor = next(s for s in stock if s["quantity"] >= 10)
        whs = client.get("/api/master/warehouses").json()
        dest = next(w for w in whs if w["warehouse_id"] != donor["warehouse_id"])

        pid = donor["product_id"]
        from_wid = donor["warehouse_id"]
        to_wid = dest["warehouse_id"]
        orig_donor_qty = donor["quantity"]

        # 1. Create -> Dispatch -> Complete preserves aggregate product stock
        t1 = client.post(
            "/api/transfers",
            json={
                "product_id": pid,
                "from_warehouse_id": from_wid,
                "to_warehouse_id": to_wid,
                "quantity": 5,
                "notes": "Rebalance test",
            },
        )
        assert t1.status_code == 201, t1.text
        t1_id = t1.json()["transfer_id"]

        disp = client.post(f"/api/transfers/{t1_id}/dispatch")
        assert disp.status_code == 200
        assert disp.json()["status"] == "IN_TRANSIT"

        comp = client.post(f"/api/transfers/{t1_id}/complete")
        assert comp.status_code == 200
        assert comp.json()["status"] == "COMPLETED"

        # 2. Create -> Dispatch -> Cancel refunds donor
        t2 = client.post(
            "/api/transfers",
            json={
                "product_id": pid,
                "from_warehouse_id": from_wid,
                "to_warehouse_id": to_wid,
                "quantity": 3,
            },
        )
        assert t2.status_code == 201
        t2_id = t2.json()["transfer_id"]
        assert client.post(f"/api/transfers/{t2_id}/dispatch").status_code == 200
        canc = client.post(f"/api/transfers/{t2_id}/cancel")
        assert canc.status_code == 200
        assert canc.json()["status"] == "CANCELLED"

        after_stock = client.get(f"/api/warehouses/stock?warehouse_id={from_wid}&product_id={pid}").json()
        assert after_stock[0]["quantity"] == orig_donor_qty - 5

    # Restore stock & cleanup test transfers
    with SessionLocal() as db:
        db.execute(text("DELETE FROM stock_transfers WHERE transfer_id = ANY(:ids)"), {"ids": [t1_id, t2_id]})
        db.execute(
            text("UPDATE warehouse_stock SET quantity = quantity + 5 WHERE warehouse_id = :wid AND product_id = :pid"),
            {"wid": from_wid, "pid": pid},
        )
        db.execute(
            text("UPDATE warehouse_stock SET quantity = GREATEST(0, quantity - 5) WHERE warehouse_id = :wid AND product_id = :pid"),
            {"wid": to_wid, "pid": pid},
        )
        db.commit()
