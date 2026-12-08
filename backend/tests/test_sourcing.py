"""[P7-TEST-01] All-Units Discount EOQ and Multi-Supplier Sourcing API tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from analytics_engine.price_breaks import effective_unit_cost, evaluate_price_breaks
from backend.main import app


def test_all_units_price_break_eoq_math() -> None:
    uc, disc = effective_unit_cost(100.0, 250, [{"min_qty": 100, "discount_pct": 5.0}, {"min_qty": 250, "discount_pct": 12.0}])
    assert uc == 88.0
    assert disc == 12.0

    res = evaluate_price_breaks(
        annual_demand=3600.0,
        base_unit_cost=50.0,
        ordering_cost=30.0,
        holding_rate=0.20,
        moq=10,
        order_multiple=10,
        price_breaks=[{"min_qty": 200, "discount_pct": 10.0}],
    )
    assert res["optimal_qty"] == 200
    assert res["applied_discount_pct"] == 10.0
    assert res["annual_savings"] > 0


def test_sourcing_api_comparison_and_upsert() -> None:
    with TestClient(app) as client:
        prod = client.get("/api/products?page=1&page_size=1").json()["items"][0]
        pid = prod["product_id"]

        resp = client.get(f"/api/sourcing/products/{pid}")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["product_id"] == pid
        assert len(data["offers"]) >= 1
        assert data["recommended_supplier_id"] is not None

        sups = client.get("/api/master/suppliers").json()
        last_sup = sups[-1]
        up = client.post(
            "/api/sourcing/supplier-products",
            json={
                "product_id": pid,
                "supplier_id": last_sup["supplier_id"],
                "unit_cost": 12.34,
                "lead_time_days": 5,
                "min_order_qty": 10,
                "is_primary": False,
                "price_breaks": [{"min_qty": 50, "discount_pct": 7.5}],
            },
        )
        assert up.status_code == 201, up.text
        offer = next(o for o in up.json()["offers"] if o["supplier_id"] == last_sup["supplier_id"])
        assert offer["unit_cost"] == 12.34
