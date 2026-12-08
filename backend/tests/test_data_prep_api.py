"""[P9-TEST-02] API integration tests for smart ingestion, profiles, quarantine, and idempotent push."""

from __future__ import annotations

import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.database import SessionLocal
from backend.main import app

client = TestClient(app)


def test_smart_upload_partial_import_quarantine_and_resolve() -> None:
    sku_ok = "ELC-001"
    dirty_csv = (
        "LAPORAN POS\n"
        "Kode;Tgl;Jml;Omzet;Status\n"
        f"{sku_ok};05/12/2026;4 pcs;Rp 100.000;PAID\n"
        f"{sku_ok};05/12/2026;99;Rp 999.000;CANCELLED\n"
        f"{sku_ok};05/12/2099;2;Rp 50.000;PAID\n"
        "TOTAL;;105;Rp 1.149.000;\n"
    ).encode("utf-8")

    # 1. Inspect
    ins = client.post(
        "/api/data-prep/inspect",
        files={"file": ("pos.csv", dirty_csv, "text/csv")},
        data={"target_kind": "daily_sales"},
    )
    assert ins.status_code == 200
    ins_data = ins.json()
    assert ins_data["delimiter"] == ";"
    assert ins_data["stripped_footer_rows"] == 1
    mapping = ins_data["suggested_mapping"]

    # 2. Preview
    prev = client.post(
        "/api/data-prep/preview",
        files={"file": ("pos.csv", dirty_csv, "text/csv")},
        data={"target_kind": "daily_sales", "column_mapping": json.dumps(mapping)},
    )
    assert prev.status_code == 200
    assert prev.json()["summary"]["clean_rows"] == 1
    assert prev.json()["summary"]["quarantined_rows"] == 1

    # 3. Commit partial batch
    com = client.post(
        "/api/data-prep/commit",
        files={"file": ("pos.csv", dirty_csv, "text/csv")},
        data={"target_kind": "daily_sales", "column_mapping": json.dumps(mapping)},
    )
    assert com.status_code == 200
    cdata = com.json()
    assert cdata["status"] == "PARTIAL"
    assert cdata["summary"]["clean_rows"] == 1
    assert cdata["quarantine_count"] == 1
    batch_id = cdata["batch_id"]

    # 4. Quarantine list & CSV export
    q_list = client.get(f"/api/data-prep/quarantine?batch_id={batch_id}&status=OPEN")
    assert q_list.status_code == 200
    q_rows = q_list.json()
    assert len(q_rows) == 1
    qid = q_rows[0]["id"]

    q_csv = client.get(f"/api/data-prep/quarantine/export?batch_id={batch_id}")
    assert q_csv.status_code == 200
    assert "INVALID_DATE" in q_csv.text

    # 5. Resolve quarantine row inline (fix date 2099 -> 2026)
    res = client.post(
        f"/api/data-prep/quarantine/{qid}/resolve",
        json={
            "edited_payload": {
                "sku_code": sku_ok,
                "sale_date": "2026-12-06",
                "quantity_sold": "2",
                "revenue": "50000",
            }
        },
    )
    assert res.status_code == 200
    assert res.json()["resolved"] is True

    with SessionLocal() as db:
        db.execute(text("DELETE FROM import_batches WHERE id = :id"), {"id": batch_id})
        db.commit()


def test_profiles_and_idempotent_json_push_with_draft_orphan() -> None:
    prof_name = f"POS-Profile-{uuid.uuid4().hex[:6]}"
    p_res = client.post(
        "/api/data-prep/profiles",
        json={
            "name": prof_name,
            "target_kind": "daily_sales",
            "column_mapping": {"sku_code": "item", "sale_date": "dt", "quantity_sold": "qty"},
            "cleaning_rules": {"date_order": "DMY"},
        },
    )
    assert p_res.status_code == 200
    prof_id = p_res.json()["id"]

    ikey = f"push-{uuid.uuid4().hex[:8]}"
    orphan_sku = f"ORPH-{uuid.uuid4().hex[:5].upper()}"
    payload = {
        "source_name": "pos-webhook",
        "rows": [{"item": orphan_sku, "dt": "04/12/2026", "qty": "3 pcs"}],
        "column_mapping": {"sku_code": "item", "sale_date": "dt", "quantity_sold": "qty"},
        "orphan_policy": "AUTO_CREATE_DRAFT",
    }

    r1 = client.post("/api/ingest/sales", json=payload, headers={"Idempotency-Key": ikey})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["replay"] is False
    assert d1["summary"]["clean_rows"] == 1
    assert d1["summary"]["draft_skus_created"] == 1

    # Replay with same Idempotency-Key
    r2 = client.post("/api/ingest/sales", json=payload, headers={"Idempotency-Key": ikey})
    assert r2.status_code == 200
    assert r2.json()["replay"] is True
    assert r2.json()["batch_id"] == d1["batch_id"]

    # Cleanup
    assert client.delete(f"/api/data-prep/profiles/{prof_id}").status_code == 200
    with SessionLocal() as db:
        db.execute(text("DELETE FROM products WHERE sku_code = :sku"), {"sku": orphan_sku})
        db.execute(text("DELETE FROM import_batches WHERE id = :id"), {"id": d1["batch_id"]})
        db.commit()
