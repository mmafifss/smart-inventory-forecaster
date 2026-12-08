"""[P5-TEST-02] Automated pipeline scheduler and executive reporting tests."""

from __future__ import annotations

import datetime as dt
from fastapi.testclient import TestClient

from backend.main import app
from backend.scheduler import is_run_due


def test_is_run_due_logic() -> None:
    now = dt.datetime(2026, 12, 8, 2, 15, tzinfo=dt.timezone.utc)
    assert is_run_due(False, 24, 2, None, now) is False
    assert is_run_due(True, 24, 2, None, now) is True

    recent = dt.datetime(2026, 12, 8, 0, 0, tzinfo=dt.timezone.utc)
    assert is_run_due(True, 24, 2, recent, now) is False

    due_daily = dt.datetime(2026, 12, 7, 2, 0, tzinfo=dt.timezone.utc)
    assert is_run_due(True, 24, 2, due_daily, now) is True
    assert is_run_due(True, 24, 5, due_daily, now) is False


def test_scheduler_status_and_digest_endpoints() -> None:
    with TestClient(app) as client:
        st = client.get("/api/pipeline/scheduler/status")
        assert st.status_code == 200, st.text
        body = st.json()
        assert "enabled" in body
        assert "interval_hours" in body
        assert "hour_utc" in body

        dig = client.post("/api/pipeline/scheduler/digest")
        assert dig.status_code == 200, dig.text
        assert "sent" in dig.json()
        assert "detail" in dig.json()


def test_executive_reports_summary_and_exports() -> None:
    with TestClient(app) as client:
        summary = client.get("/api/reports/executive/summary")
        assert summary.status_code == 200, summary.text
        data = summary.json()
        assert "kpis" in data
        assert data["kpis"]["total_skus"] >= 1
        assert "supplier_scorecard" in data

        csv_resp = client.get("/api/reports/executive/export?format=csv")
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
        assert "CRITICAL_RESTOCK" in csv_resp.text

        html_resp = client.get("/api/reports/executive/export?format=html")
        assert html_resp.status_code == 200
        assert "text/html" in html_resp.headers["content-type"]
        assert "SDIFE Executive Inventory" in html_resp.text
