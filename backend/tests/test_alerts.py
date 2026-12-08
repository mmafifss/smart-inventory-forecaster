"""[P4-TEST-03] Alert Center generation, deduplication, and acknowledgement tests."""

from __future__ import annotations

import datetime as dt

from fastapi.testclient import TestClient
from sqlalchemy import text

from analytics_engine.alerts import generate_alerts
from backend.database import engine
from backend.main import app


def test_generate_alerts_idempotent_and_ack() -> None:
    test_date = dt.date(2099, 1, 15)
    with engine.begin() as conn:
        first_count = generate_alerts(conn, test_date)
        second_count = generate_alerts(conn, test_date)
    # Second run for same as_of_date must insert zero duplicates
    assert second_count == 0
    assert first_count >= 0

    with TestClient(app) as client:
        resp = client.get("/api/alerts")
        assert resp.status_code == 200
        body = resp.json()
        assert "items" in body
        assert "unread_count" in body

        unread_items = [a for a in body["items"] if not a["is_read"]]
        if unread_items:
            aid = unread_items[0]["alert_id"]
            ack = client.post(f"/api/alerts/{aid}/ack")
            assert ack.status_code == 200
            assert ack.json()["is_read"] is True
            assert ack.json()["acknowledged_by"] is not None

        ack_all = client.post("/api/alerts/ack-all")
        assert ack_all.status_code == 200
        assert "acknowledged_count" in ack_all.json()

        after = client.get("/api/alerts?unread_only=true")
        assert after.status_code == 200
        assert after.json()["unread_count"] == 0

    # Cleanup synthetic test-date alerts so DB stays tidy
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM alerts WHERE dedupe_key LIKE :pat"),
            {"pat": f"%:{test_date.isoformat()}"},
        )
