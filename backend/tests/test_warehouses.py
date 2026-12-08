"""[P6-TEST-01] Multi-Warehouse CRUD, stock sum invariant, and PO warehouse receive tests."""

from __future__ import annotations

import datetime as dt
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.database import SessionLocal
from backend.main import app


def test_warehouse_crud_and_stock_invariant() -> None:
    with TestClient(app) as client:
        whs = client.get("/api/master/warehouses")
        assert whs.status_code == 200
        assert len(whs.json()) >= 3

        code = f"WH-{uuid.uuid4().hex[:5].upper()}"
        created = client.post(
            "/api/master/warehouses",
            json={"code": code, "name": "Temp Hub", "region": "North", "is_default": False},
        )
        assert created.status_code == 201, created.text
        wid = created.json()["warehouse_id"]

        updated = client.put(f"/api/master/warehouses/{wid}", json={"name": "Temp Hub Updated"})
        assert updated.status_code == 200
        assert updated.json()["name"] == "Temp Hub Updated"

        deleted = client.delete(f"/api/master/warehouses/{wid}")
        assert deleted.status_code == 200
        assert deleted.json()["is_active"] is False

        stock_resp = client.get("/api/warehouses/stock")
        assert stock_resp.status_code == 200
        assert len(stock_resp.json()) >= 3

    with SessionLocal() as db:
        mismatch = db.execute(
            text(
                """
                SELECT COUNT(*) FROM products p
                WHERE p.is_active = TRUE
                  AND EXISTS (SELECT 1 FROM warehouse_stock ws WHERE ws.product_id = p.product_id)
                  AND p.current_stock <> COALESCE((SELECT SUM(ws.quantity) FROM warehouse_stock ws WHERE ws.product_id = p.product_id), 0)
                """
            )
        ).scalar_one()
        assert int(mismatch) == 0


def test_po_receive_increments_target_warehouse_and_optional_batch() -> None:
    with TestClient(app) as client:
        whs = client.get("/api/master/warehouses").json()
        target_wh = next(w for w in whs if w["code"] == "WH-WST")
        prod = client.get("/api/products?page=1&page_size=1").json()["items"][0]
        pid = prod["product_id"]
        qty = max(int(prod["min_order_qty"]), int(prod.get("order_multiple") or 1))
        stock_before = int(prod["current_stock"])

        po_resp = client.post(
            "/api/purchase-orders",
            json={"items": [{"product_id": pid, "quantity": qty, "warehouse_id": target_wh["warehouse_id"]}]},
        )
        assert po_resp.status_code == 201, po_resp.text
        po_id = po_resp.json()[0]["po_id"]
        assert po_resp.json()[0]["warehouse_id"] == target_wh["warehouse_id"]

        lot_code = f"LOT-PO-{po_id}"
        try:
            recv = client.post(
                f"/api/purchase-orders/{po_id}/receive",
                json={
                    "quantity_received": qty,
                    "lot_code": lot_code,
                    "expiry_date": (dt.date.today() + dt.timedelta(days=90)).isoformat(),
                },
            )
            assert recv.status_code == 200, recv.text

            after_prod = client.get(f"/api/products/{pid}/forecast").json()["product"]
            assert int(after_prod["current_stock"]) == stock_before + qty
        finally:
            with SessionLocal() as db:
                db.execute(text("DELETE FROM inventory_batches WHERE lot_code = :lot"), {"lot": lot_code})
                db.execute(text("DELETE FROM purchase_orders WHERE po_id = :po_id"), {"po_id": po_id})
                db.execute(
                    text("UPDATE warehouse_stock SET quantity = GREATEST(0, quantity - :q) WHERE warehouse_id = :wid AND product_id = :pid"),
                    {"q": qty, "wid": target_wh["warehouse_id"], "pid": pid},
                )
                db.execute(text("UPDATE products SET current_stock = :stk WHERE product_id = :pid"), {"stk": stock_before, "pid": pid})
                db.commit()
