"""[P8-TEST-01] Backend data integrity, warehouse_stock sync, active filters, and report KPIs."""

from __future__ import annotations

import uuid
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.database import SessionLocal
from backend.main import app


def test_master_product_syncs_warehouse_stock_and_primary_sourcing() -> None:
    with TestClient(app) as client:
        cats = client.get("/api/master/categories").json()
        sups = client.get("/api/master/suppliers").json()
        sku = f"P8-{uuid.uuid4().hex[:6].upper()}"

        created = client.post(
            "/api/master/products",
            json={
                "sku_code": sku,
                "product_name": "Phase 8 Sync SKU",
                "category_id": cats[0]["category_id"],
                "supplier_id": sups[0]["supplier_id"],
                "unit_cost": 15.0,
                "selling_price": 30.0,
                "current_stock": 80,
                "lead_time_days": 7,
                "min_order_qty": 10,
            },
        )
        assert created.status_code == 201, created.text
        pid = created.json()["product"]["product_id"]

        try:
            wh_stock = client.get(f"/api/warehouses/stock?product_id={pid}").json()
            assert sum(r["quantity"] for r in wh_stock) == 80

            src = client.get(f"/api/sourcing/products/{pid}").json()
            assert len(src["offers"]) >= 1
            assert src["offers"][0]["supplier_id"] == sups[0]["supplier_id"]

            upd = client.put(f"/api/master/products/{pid}", json={"current_stock": 120})
            assert upd.status_code == 200
            wh_stock_after = client.get(f"/api/warehouses/stock?product_id={pid}").json()
            assert sum(r["quantity"] for r in wh_stock_after) == 120

            # Deactivate -> excluded from pipeline accuracy
            client.patch(f"/api/master/products/{pid}/status", json={"is_active": False})
            acc = client.get("/api/pipeline/accuracy").json()
            assert all(item["product_id"] != pid for item in acc)
        finally:
            with SessionLocal() as db:
                db.execute(text("DELETE FROM products WHERE product_id = :pid"), {"pid": pid})
                db.commit()


def test_executive_report_includes_phase6_7_kpis() -> None:
    with TestClient(app) as client:
        rpt = client.get("/api/reports/executive/summary")
        assert rpt.status_code == 200
        kpis = rpt.json()["kpis"]
        assert "pending_approval_po_count" in kpis
        assert "expiring_soon_batches" in kpis
        assert "capital_at_expiry_risk" in kpis
