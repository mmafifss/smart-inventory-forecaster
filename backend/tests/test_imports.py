"""[P3-IMP-01][P3-OPS-01] Tests for CSV data imports and pipeline runs list endpoint."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.database import SessionLocal
from backend.main import app

client = TestClient(app)


def test_import_templates_and_pipeline_runs_list() -> None:
    t1 = client.get("/api/imports/templates/products")
    assert t1.status_code == 200
    assert "sku_code,product_name,category" in t1.text

    t2 = client.get("/api/imports/templates/daily_sales")
    assert t2.status_code == 200
    assert "sku_code,sale_date,quantity_sold" in t2.text

    runs = client.get("/api/pipeline/runs?page=1&page_size=5")
    assert runs.status_code == 200
    assert runs.json()["total"] >= 1


def test_products_csv_dry_run_rollback_and_import() -> None:
    csv_ok = (
        "sku_code,product_name,category,unit_cost,selling_price,current_stock,lead_time_days,min_order_qty\n"
        "IMP-001,Imported Gadget,NewImpCat,10.0,20.0,50,7,5\n"
    )
    # Dry run does not persist
    dry = client.post(
        "/api/imports/products?dry_run=true",
        files={"file": ("products.csv", csv_ok.encode("utf-8"), "text/csv")},
    )
    assert dry.status_code == 200
    assert dry.json()["dry_run"] is True
    assert dry.json()["rows_inserted_or_updated"] == 1

    with SessionLocal() as db:
        cnt_dry = db.execute(text("SELECT COUNT(*) FROM products WHERE sku_code = 'IMP-001'")).scalar_one()
    assert cnt_dry == 0

    # Invalid CSV row -> 422 and zero partial writes
    csv_bad = (
        "sku_code,product_name,category,unit_cost,selling_price,current_stock,lead_time_days,min_order_qty\n"
        "IMP-001,Imported Gadget,NewImpCat,10.0,20.0,50,7,5\n"
        "IMP-002,Bad LT,NewImpCat,10.0,20.0,50,99,5\n"
    )
    bad = client.post(
        "/api/imports/products",
        files={"file": ("products.csv", csv_bad.encode("utf-8"), "text/csv")},
    )
    assert bad.status_code == 422
    assert bad.json()["rows_failed"] == 1
    with SessionLocal() as db:
        cnt_bad = db.execute(text("SELECT COUNT(*) FROM products WHERE sku_code = 'IMP-001'")).scalar_one()
    assert cnt_bad == 0

    # Real import + sales import with missing revenue & end_stock
    try:
        real = client.post(
            "/api/imports/products",
            files={"file": ("products.csv", csv_ok.encode("utf-8"), "text/csv")},
        )
        assert real.status_code == 200
        assert real.json()["rows_inserted_or_updated"] == 1

        sales_csv = (
            "sku_code,sale_date,quantity_sold,revenue,is_promo,end_stock\n"
            "IMP-001,2026-12-01,5,,false,45\n"
        )
        s_resp = client.post(
            "/api/imports/daily-sales",
            files={"file": ("sales.csv", sales_csv.encode("utf-8"), "text/csv")},
        )
        assert s_resp.status_code == 200
        assert s_resp.json()["rows_inserted_or_updated"] == 1

        with SessionLocal() as db:
            rev = db.execute(
                text(
                    "SELECT ds.revenue FROM daily_sales ds JOIN products p ON p.product_id=ds.product_id "
                    "WHERE p.sku_code='IMP-001' AND ds.sale_date='2026-12-01'"
                )
            ).scalar_one()
            assert float(rev) == 100.0
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM products WHERE sku_code = 'IMP-001'"))
            db.execute(text("DELETE FROM categories WHERE name = 'NewImpCat'"))
            db.commit()
