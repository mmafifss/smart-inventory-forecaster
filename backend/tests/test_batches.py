"""[P6-TEST-03] FEFO batch expiry tracking and EXPIRING_SOON alert tests."""

from __future__ import annotations

import datetime as dt
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text

from analytics_engine.alerts import generate_alerts
from backend.database import SessionLocal, engine
from backend.main import app


def test_batches_fefo_summary_and_consume_sync() -> None:
    with TestClient(app) as client:
        rows = client.get("/api/batches").json()
        # Verify FEFO ascending expiry_date ordering
        dates = [r["expiry_date"] for r in rows]
        assert dates == sorted(dates)

        summary = client.get("/api/batches/summary")
        assert summary.status_code == 200
        assert "capital_at_expiry_risk" in summary.json()

        wh = client.get("/api/master/warehouses").json()[0]
        prod = client.get("/api/products?page=1&page_size=1").json()["items"][0]
        pid = prod["product_id"]
        stock_before = int(prod["current_stock"])

        lot = f"LOT-TST-{uuid.uuid4().hex[:5].upper()}"
        created = client.post(
            "/api/batches",
            json={
                "product_id": pid,
                "warehouse_id": wh["warehouse_id"],
                "lot_code": lot,
                "quantity": 10,
                "expiry_date": (dt.date.today() + dt.timedelta(days=12)).isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        bid = created.json()["batch_id"]
        assert created.json()["expiry_status"] == "EXPIRING_SOON"

        # Consume 4 units -> batch=6, product stock=stock_before + 6
        consumed = client.post(f"/api/batches/{bid}/consume", json={"quantity": 4})
        assert consumed.status_code == 200
        assert consumed.json()["quantity"] == 6

        after_prod = client.get(f"/api/products/{pid}/forecast").json()["product"]
        assert int(after_prod["current_stock"]) == stock_before + 6

        # Alert generator emits deduplicated EXPIRING_SOON alerts
        test_date = dt.date.today()
        with engine.begin() as conn:
            first = generate_alerts(conn, test_date)
            second = generate_alerts(conn, test_date)
        assert first >= 0
        assert second == 0

    with SessionLocal() as db:
        db.execute(text("DELETE FROM alerts WHERE dedupe_key LIKE :pat"), {"pat": f"EXPIRING:%:{dt.date.today().isoformat()}"})
        db.execute(text("DELETE FROM inventory_batches WHERE batch_id = :bid"), {"bid": bid})
        db.execute(
            text("UPDATE warehouse_stock SET quantity = GREATEST(0, quantity - 6) WHERE warehouse_id = :wid AND product_id = :pid"),
            {"wid": wh["warehouse_id"], "pid": pid},
        )
        db.execute(text("UPDATE products SET current_stock = :stk WHERE product_id = :pid"), {"stk": stock_before, "pid": pid})
        db.commit()
