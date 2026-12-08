"""[P5-TEST-03] Production hardening tests: X-Request-ID, rate limiting, and /metrics."""

from __future__ import annotations

from fastapi.testclient import TestClient

from analytics_engine import config as ae_config
from backend.main import app
from backend.middleware import reset_rate_limiter


def test_request_id_and_prometheus_metrics() -> None:
    with TestClient(app) as client:
        resp = client.get("/health", headers={"X-Request-ID": "trace-abc-123"})
        assert resp.status_code == 200
        assert resp.headers.get("X-Request-ID") == "trace-abc-123"

        auto = client.get("/api/config/features")
        assert auto.status_code == 200
        assert auto.headers.get("X-Request-ID")

        m = client.get("/metrics")
        assert m.status_code == 200
        assert "sdife_http_requests_total" in m.text
        assert "sdife_active_skus" in m.text


def test_rate_limiter_returns_429_and_bypasses_health(monkeypatch) -> None:
    reset_rate_limiter()
    monkeypatch.setattr(ae_config, "RATE_LIMIT_RPM", 2)

    with TestClient(app) as client:
        assert client.get("/api/config/features").status_code == 200
        assert client.get("/api/config/features").status_code == 200
        blocked = client.get("/api/config/features")
        assert blocked.status_code == 429
        assert blocked.headers.get("Retry-After") == "60"

        # /health and /metrics must bypass rate limiter
        assert client.get("/health").status_code == 200
        assert client.get("/metrics").status_code == 200

    reset_rate_limiter()
