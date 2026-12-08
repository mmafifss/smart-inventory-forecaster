"""[TS-01] Integration tests for SDIFE FastAPI endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text

from analytics_engine.inventory_math import compute_all
from backend.database import SessionLocal
from backend.main import app

client = TestClient(app)


def test_health() -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_dashboard_summary() -> None:
    resp = client.get("/api/dashboard/summary")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_skus"] == 30
    assert len(data["abc_xyz_matrix"]) == 9
    assert 0.0 <= data["forecast_accuracy_pct"] <= 100.0


def test_products_list_filter_sort_categories() -> None:
    cats = client.get("/api/products/categories")
    assert cats.status_code == 200
    assert set(cats.json()) == {"Consumables", "Electronics", "FMCG", "Healthcare"}

    resp = client.get("/api/products?page=1&page_size=5&needs_reorder=true")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) <= 5
    assert all(item["recommended_order_qty"] > 0 for item in body["items"])


def test_product_forecast_200_and_404() -> None:
    resp = client.get("/api/products/1/forecast")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["historical"]) == 60
    assert len(body["forecast"]) == 60
    assert len(body["inventory_projection"]) == 60

    resp_404 = client.get("/api/products/999999/forecast")
    assert resp_404.status_code == 404


def test_simulate_matches_inventory_math_and_does_not_write_db() -> None:
    with SessionLocal() as db:
        before = db.execute(
            text(
                """
                SELECT p.current_stock, p.on_order_qty, p.lead_time_days, p.min_order_qty,
                       p.unit_cost, p.order_multiple, p.ordering_cost, p.holding_cost_rate,
                       ia.abc_class, ia.demand_std_dev, ia.safety_stock, ia.reorder_point
                FROM products p
                JOIN inventory_analytics ia ON ia.product_id = p.product_id
                WHERE p.product_id = 1
                """
            )
        ).mappings().one()
        fc = [
            float(v)
            for v in db.execute(
                text("SELECT predicted_qty FROM demand_forecasts WHERE product_id = 1 ORDER BY forecast_date")
            ).scalars().all()
        ]

    payload = {
        "lead_time_days": 14,
        "service_level_z": 1.65,
        "current_stock_override": 50,
        "lead_time_std_days": 3.0,
        "order_policy": "EOQ",
    }
    resp = client.post("/api/products/1/simulate", json=payload)
    assert resp.status_code == 200
    sim = resp.json()["simulated"]

    expected = compute_all(
        {
            **dict(before),
            "unit_cost": float(before["unit_cost"]),
            "ordering_cost": float(before["ordering_cost"]),
            "holding_cost_rate": float(before["holding_cost_rate"]),
        },
        fc,
        sigma_daily=float(before["demand_std_dev"]),
        abc_class=str(before["abc_class"]),
        lead_time=14,
        z=1.65,
        stock_override=50,
        sigma_l=3.0,
        order_policy="EOQ",
    )
    assert sim["safety_stock"] == expected.safety_stock
    assert sim["reorder_point"] == expected.reorder_point
    assert sim["recommended_order_qty"] == expected.recommended_order_qty
    assert sim["risk_status"] == expected.risk_status
    assert sim["days_until_stockout"] == expected.days_until_stockout
    assert sim["eoq"] == expected.eoq
    assert sim["annual_cost_policy"] == expected.annual_cost_policy

    # Verify DB rows unchanged
    with SessionLocal() as db:
        after = db.execute(
            text(
                """
                SELECT p.current_stock, p.lead_time_days, ia.safety_stock, ia.reorder_point
                FROM products p
                JOIN inventory_analytics ia ON ia.product_id = p.product_id
                WHERE p.product_id = 1
                """
            )
        ).mappings().one()
    assert after["current_stock"] == before["current_stock"]
    assert after["lead_time_days"] == before["lead_time_days"]
    assert after["safety_stock"] == before["safety_stock"]
    assert after["reorder_point"] == before["reorder_point"]


def test_simulate_validation_422_and_404() -> None:
    bad = client.post("/api/products/1/simulate", json={"lead_time_days": 99, "service_level_z": 1.65})
    assert bad.status_code == 422

    not_found = client.post("/api/products/999999/simulate", json={"lead_time_days": 7, "service_level_z": 1.65})
    assert not_found.status_code == 404


def test_pipeline_endpoints_and_409_conflict() -> None:
    latest = client.get("/api/pipeline/runs/latest")
    assert latest.status_code == 200
    rid = latest.json()["run_id"]

    by_id = client.get(f"/api/pipeline/runs/{rid}")
    assert by_id.status_code == 200

    missing = client.get("/api/pipeline/runs/999999")
    assert missing.status_code == 404

    acc = client.get("/api/pipeline/accuracy")
    assert acc.status_code == 200
    assert len(acc.json()) == 30

    # Simulate an active RUNNING row to verify 409 Conflict cleanly without spawning a real subprocess
    with SessionLocal() as db:
        fake_rid = db.execute(
            text("INSERT INTO pipeline_runs (status) VALUES ('RUNNING') RETURNING run_id")
        ).scalar_one()
        db.commit()
    try:
        conflict = client.post("/api/pipeline/run")
        assert conflict.status_code == 409
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM pipeline_runs WHERE run_id = :rid"), {"rid": fake_rid})
            db.commit()
