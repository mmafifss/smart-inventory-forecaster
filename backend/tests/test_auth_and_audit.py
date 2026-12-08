"""[P4-TEST-02] Authentication, RBAC enforcement, and Admin Users CRUD tests."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from analytics_engine import config as ae_config
from backend.auth import ensure_default_users
from backend.database import SessionLocal
from backend.main import app


def _ensure_seeded() -> None:
    with SessionLocal() as db:
        ensure_default_users(db)


def test_login_valid_and_invalid_credentials() -> None:
    _ensure_seeded()
    with TestClient(app) as client:
        ok = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "admin123"},
        )
        assert ok.status_code == 200, ok.text
        body = ok.json()
        assert body["access_token"]
        assert body["token_type"] == "bearer"
        assert body["user"]["username"] == "admin"
        assert body["user"]["role"] == "ADMIN"

        bad = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "wrong-password"},
        )
        assert bad.status_code == 401


def test_rbac_matrix_when_auth_enabled(monkeypatch) -> None:
    _ensure_seeded()
    monkeypatch.setattr(ae_config, "ENABLE_AUTH", True)

    with TestClient(app) as client:
        # 1. Anonymous request rejected with 401
        assert client.get("/api/dashboard/summary").status_code == 401
        assert client.get("/api/auth/me").status_code == 401

        # Feature flag reflects auth_enabled=True
        feats = client.get("/api/config/features")
        assert feats.status_code == 200
        assert feats.json()["auth_enabled"] is True

        # Login as VIEWER, BUYER, ADMIN
        tokens: dict[str, str] = {}
        for role, username, pwd in [
            ("VIEWER", "viewer", "viewer123"),
            ("BUYER", "buyer", "buyer123"),
            ("ADMIN", "admin", "admin123"),
        ]:
            resp = client.post(
                "/api/auth/login",
                json={"username": username, "password": pwd},
            )
            assert resp.status_code == 200, resp.text
            tokens[role] = resp.json()["access_token"]

        vh = {"Authorization": f"Bearer {tokens['VIEWER']}"}
        bh = {"Authorization": f"Bearer {tokens['BUYER']}"}
        ah = {"Authorization": f"Bearer {tokens['ADMIN']}"}

        # /api/auth/me returns the signed-in user
        me = client.get("/api/auth/me", headers=vh)
        assert me.status_code == 200
        assert me.json()["role"] == "VIEWER"

        # VIEWER: can read dashboard & products, cannot mutate PO/suppliers/settings/users
        assert client.get("/api/dashboard/summary", headers=vh).status_code == 200
        assert client.get("/api/products", headers=vh).status_code == 200
        assert client.post("/api/purchase-orders", json={"items": []}, headers=vh).status_code == 403
        assert (
            client.post(
                "/api/master/suppliers",
                json={"supplier_code": "TST", "supplier_name": "Test"},
                headers=vh,
            ).status_code
            == 403
        )
        assert client.put("/api/settings", json={"settings": {"default_currency": "USD"}}, headers=vh).status_code == 403
        assert client.get("/api/admin/users", headers=vh).status_code == 403

        # BUYER: can access supplier/PO mutations (not 403), cannot access ADMIN settings/users
        sup_code = f"RBAC-{uuid.uuid4().hex[:6].upper()}"
        sup_resp = client.post(
            "/api/master/suppliers",
            json={"supplier_code": sup_code, "supplier_name": "RBAC Supplier"},
            headers=bh,
        )
        assert sup_resp.status_code == 201, sup_resp.text
        sup_id = sup_resp.json()["supplier_id"]
        assert client.delete(f"/api/master/suppliers/{sup_id}", headers=bh).status_code == 200

        assert client.put("/api/settings", json={"settings": {"default_currency": "USD"}}, headers=bh).status_code == 403
        assert client.get("/api/admin/users", headers=bh).status_code == 403

        # ADMIN: can list users and create/update a user
        users_resp = client.get("/api/admin/users", headers=ah)
        assert users_resp.status_code == 200
        assert len(users_resp.json()) >= 3

        new_username = f"temp_{uuid.uuid4().hex[:6]}"
        created = client.post(
            "/api/admin/users",
            json={
                "username": new_username,
                "full_name": "Temp User",
                "password": "TempPassword1!",
                "role": "VIEWER",
            },
            headers=ah,
        )
        assert created.status_code == 201, created.text
        uid = created.json()["user_id"]

        patched = client.patch(
            f"/api/admin/users/{uid}",
            json={"role": "BUYER", "is_active": False},
            headers=ah,
        )
        assert patched.status_code == 200
        assert patched.json()["role"] == "BUYER"
        assert patched.json()["is_active"] is False

        # Audit logs: VIEWER and BUYER get 403, ADMIN sees recorded mutations
        assert client.get("/api/audit-logs", headers=vh).status_code == 403
        assert client.get("/api/audit-logs", headers=bh).status_code == 403
        audit_resp = client.get("/api/audit-logs?action=SUPPLIER_CREATE", headers=ah)
        assert audit_resp.status_code == 200, audit_resp.text
        items = audit_resp.json()["items"]
        assert any(
            row["actor_username"] == "buyer" and row["entity_id"] == str(sup_id)
            for row in items
        )
