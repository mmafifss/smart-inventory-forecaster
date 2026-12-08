"""[P5-TEST-01] Promo & Holiday Calendar CRUD, forecaster uplift, and simulation tests."""

from __future__ import annotations

import datetime as dt
import numpy as np
from fastapi.testclient import TestClient

from analytics_engine.forecaster import ForecastResult
from analytics_engine.promo import apply_promo_uplift
from backend.main import app


def test_apply_promo_uplift_unit() -> None:
    dates = [dt.date(2026, 12, 10), dt.date(2026, 12, 11), dt.date(2026, 12, 12)]
    base = ForecastResult(
        predicted=np.array([10.0, 10.0, 10.0]),
        lower=np.array([5.0, 5.0, 5.0]),
        upper=np.array([15.0, 15.0, 15.0]),
        model_used="HoltWinters",
        mape=5.0,
        wape=5.0,
        baseline_mape=8.0,
        low_confidence=False,
    )
    events = [
        {
            "scope_type": "CATEGORY",
            "category_id": 2,
            "product_id": None,
            "start_date": dt.date(2026, 12, 11),
            "end_date": dt.date(2026, 12, 11),
            "uplift_pct": 50.0,
        }
    ]
    res = apply_promo_uplift(base, dates, product_id=1, category_id=2, events=events)
    assert list(res.predicted) == [10.0, 15.0, 10.0]
    assert list(res.upper) == [15.0, 22.5, 15.0]


def test_promo_events_crud_and_simulate_uplift() -> None:
    with TestClient(app) as client:
        # List seeded events
        lst = client.get("/api/promo-events")
        assert lst.status_code == 200

        # Invalid date order -> 422
        bad = client.post(
            "/api/promo-events",
            json={
                "name": "Bad Dates",
                "event_type": "PROMO",
                "scope_type": "ALL",
                "start_date": "2026-12-20",
                "end_date": "2026-12-10",
                "uplift_pct": 10.0,
            },
        )
        assert bad.status_code == 422

        # Create -> Update -> Soft Delete
        created = client.post(
            "/api/promo-events",
            json={
                "name": "Test Promo Event",
                "event_type": "PROMO",
                "scope_type": "ALL",
                "start_date": "2027-02-01",
                "end_date": "2027-02-05",
                "uplift_pct": 30.0,
            },
        )
        assert created.status_code == 201, created.text
        eid = created.json()["event_id"]

        updated = client.put(
            f"/api/promo-events/{eid}",
            json={"uplift_pct": 45.0},
        )
        assert updated.status_code == 200
        assert updated.json()["uplift_pct"] == 45.0

        deleted = client.delete(f"/api/promo-events/{eid}")
        assert deleted.status_code == 200
        assert deleted.json()["is_active"] is False

        # What-If Simulation with promo_uplift_pct
        prods = client.get("/api/products?page=1&page_size=1").json()["items"]
        pid = prods[0]["product_id"]
        sim_base = client.post(
            f"/api/products/{pid}/simulate",
            json={"lead_time_days": 7, "service_level_z": 1.65, "promo_uplift_pct": 0.0},
        )
        sim_promo = client.post(
            f"/api/products/{pid}/simulate",
            json={"lead_time_days": 7, "service_level_z": 1.65, "promo_uplift_pct": 50.0},
        )
        assert sim_base.status_code == 200
        assert sim_promo.status_code == 200
        assert sim_promo.json()["simulated"]["demand_lead_time"] > sim_base.json()["simulated"]["demand_lead_time"]
