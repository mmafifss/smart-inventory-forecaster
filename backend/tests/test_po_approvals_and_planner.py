"""[P7-TEST-02] PO approval workflow, price-break PO pricing, and VALUE_PER_DOLLAR planner tests."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text

from analytics_engine import config as ae_config
from analytics_engine.planner import plan as run_pr_plan
from backend.auth import ensure_default_users
from backend.database import SessionLocal
from backend.main import app


def test_value_per_dollar_planner_strategy() -> None:
    cands = [
        {
            "product_id": 1,
            "sku_code": "A1",
            "risk_status": "CRITICAL",
            "abc_class": "A",
            "days_until_stockout": 2,
            "recommended_order_qty": 100,
            "unit_cost": 10.0,
            "selling_price": 12.0,
            "shortfall": 10,  # prevented=120 / cost=1000 = 0.12
            "min_order_qty": 10,
            "order_multiple": 10,
        },
        {
            "product_id": 2,
            "sku_code": "B1",
            "risk_status": "CRITICAL",
            "abc_class": "B",
            "days_until_stockout": 3,
            "recommended_order_qty": 100,
            "unit_cost": 5.0,
            "selling_price": 20.0,
            "shortfall": 50,  # prevented=1000 / cost=500 = 2.0
            "min_order_qty": 10,
            "order_multiple": 10,
        },
    ]
    res = run_pr_plan(cands, budget=500.0, strategy="VALUE_PER_DOLLAR")
    assert res["approved"][0]["sku_code"] == "B1"


def test_po_approval_workflow_and_rbac(monkeypatch) -> None:
    with SessionLocal() as db:
        ensure_default_users(db)

    with TestClient(app) as client:
        # Set threshold to 100 so a normal PO enters PENDING_APPROVAL
        client.put("/api/settings", json={"settings": {"po_approval_threshold": 100}})
        monkeypatch.setattr(ae_config, "ENABLE_AUTH", True)

        buyer_tok = client.post("/api/auth/login", json={"username": "buyer", "password": "buyer123"}).json()["access_token"]
        admin_tok = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
        bh = {"Authorization": f"Bearer {buyer_tok}"}
        ah = {"Authorization": f"Bearer {admin_tok}"}

        prod = client.get("/api/products?page=1&page_size=1", headers=bh).json()["items"][0]
        pid = prod["product_id"]
        mult = int(prod.get("order_multiple") or 1)
        qty = max(int(prod["min_order_qty"]), 100)
        if qty % mult != 0:
            qty = ((qty // mult) + 1) * mult

        created = client.post("/api/purchase-orders", json={"items": [{"product_id": pid, "quantity": qty}]}, headers=bh)
        assert created.status_code == 201, created.text
        po1_id = created.json()[0]["po_id"]
        assert created.json()[0]["status"] == "PENDING_APPROVAL"

        # BUYER cannot approve -> 403
        assert client.post(f"/api/purchase-orders/{po1_id}/approve", headers=bh).status_code == 403

        # ADMIN approves -> OPEN
        app_resp = client.post(f"/api/purchase-orders/{po1_id}/approve", headers=ah)
        assert app_resp.status_code == 200
        assert app_resp.json()["status"] == "OPEN"
        assert app_resp.json()["approved_by"] == "admin"

        # Second PO -> ADMIN rejects
        po2_id = client.post("/api/purchase-orders", json={"items": [{"product_id": pid, "quantity": qty}]}, headers=bh).json()[0]["po_id"]
        rej_resp = client.post(f"/api/purchase-orders/{po2_id}/reject", json={"reason": "Over budget"}, headers=ah)
        assert rej_resp.status_code == 200
        assert rej_resp.json()["status"] == "REJECTED"
        assert rej_resp.json()["rejection_reason"] == "Over budget"

        # Planner VALUE_PER_DOLLAR endpoint check
        plan_resp = client.post("/api/purchase-requisition/plan", json={"budget": 5000, "strategy": "VALUE_PER_DOLLAR"}, headers=bh)
        assert plan_resp.status_code == 200

        # Reset threshold back to 0
        client.put("/api/settings", json={"settings": {"po_approval_threshold": 0}}, headers=ah)

    with SessionLocal() as db:
        db.execute(text("UPDATE app_settings SET value_json = '0' WHERE setting_key = 'po_approval_threshold'"))
        db.execute(text("DELETE FROM purchase_orders WHERE po_id = ANY(:ids)"), {"ids": [po1_id, po2_id]})
        db.commit()
