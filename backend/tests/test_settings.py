"""[P3-CFG-01] Tests for dynamic app_settings API and engine integration."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text

from analytics_engine.run_pipeline import run_pipeline
from backend.database import SessionLocal
from backend.main import app

client = TestClient(app)


def test_settings_get_update_validation_and_reset() -> None:
    try:
        r_get = client.get("/api/settings")
        assert r_get.status_code == 200
        keys = {item["setting_key"] for item in r_get.json()}
        assert {"currency_code", "abc_a_cutoff", "class_z_a", "order_policy"}.issubset(keys)

        # Invalid ABC cutoffs (a >= b) -> 422
        r_bad_abc = client.put("/api/settings", json={"settings": {"abc_a_cutoff": 0.96, "abc_b_cutoff": 0.90}})
        assert r_bad_abc.status_code == 422

        # Invalid order_policy -> 422
        r_bad_pol = client.put("/api/settings", json={"settings": {"order_policy": "INVALID"}})
        assert r_bad_pol.status_code == 422

        # Unknown key -> 422
        r_unk = client.put("/api/settings", json={"settings": {"nonexistent_key": 123}})
        assert r_unk.status_code == 422

        # Valid update -> reflected in /api/config/features and pipeline output
        r_upd = client.put(
            "/api/settings",
            json={"settings": {"currency_code": "IDR", "default_locale": "id", "order_policy": "COVERAGE"}},
        )
        assert r_upd.status_code == 200
        assert r_upd.json()["analytics_stale"] is True

        feats = client.get("/api/config/features").json()
        assert feats["currency_code"] == "IDR"
        assert feats["default_locale"] == "id"
        assert feats["order_policy"] == "COVERAGE"

        run_pipeline()
        with SessionLocal() as db:
            policies = set(
                db.execute(text("SELECT DISTINCT order_policy FROM inventory_analytics")).scalars().all()
            )
        assert policies == {"COVERAGE"}
    finally:
        client.post("/api/settings/reset")
        run_pipeline()
