"""[P2-BE-01] Tests for Purchase Order lifecycle and migration idempotency."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.database import SessionLocal
from backend.main import app
from database.migrate import run_migrations

client = TestClient(app)


def test_migrations_idempotent() -> None:
    applied = run_migrations()
    assert applied == []


def test_purchase_orders_lifecycle_create_receive_cancel() -> None:
    with SessionLocal() as db:
        prod = db.execute(
            text(
                """
                SELECT product_id, min_order_qty, order_multiple, current_stock
                FROM products
                ORDER BY product_id
                LIMIT 1
                """
            )
        ).mappings().one()

    pid = int(prod["product_id"])
    moq = int(prod["min_order_qty"])
    mult = int(prod["order_multiple"])
    valid_qty = moq if moq % mult == 0 else ((moq // mult) + 1) * mult

    # 422 on invalid quantity (< MOQ or bad multiple)
    bad = client.post("/api/purchase-orders", json={"items": [{"product_id": pid, "quantity": 1}]})
    if moq > 1 or mult > 1:
        assert bad.status_code == 422

    # Create 2 POs atomically (1 to receive, 1 to cancel)
    created = client.post(
        "/api/purchase-orders",
        json={"items": [{"product_id": pid, "quantity": valid_qty}, {"product_id": pid, "quantity": valid_qty}]},
    )
    assert created.status_code == 201
    pos = created.json()
    assert len(pos) == 2
    po1_id, po2_id = pos[0]["po_id"], pos[1]["po_id"]

    try:
        # List POs
        listed = client.get(f"/api/purchase-orders?product_id={pid}&status=OPEN")
        assert listed.status_code == 200
        assert any(p["po_id"] == po1_id for p in listed.json()["items"])

        # Receive po1
        recv = client.post(
            f"/api/purchase-orders/{po1_id}/receive",
            json={"quantity_received": valid_qty, "received_date": None},
        )
        assert recv.status_code == 200
        recv_body = recv.json()
        assert recv_body["status"] == "RECEIVED"
        assert recv_body["analytics_stale"] is True

        # Receiving again -> 409
        recv_again = client.post(
            f"/api/purchase-orders/{po1_id}/receive",
            json={"quantity_received": valid_qty, "received_date": None},
        )
        assert recv_again.status_code == 409

        # Cancel po2 -> 200, then cancel again -> 409
        cancel = client.post(f"/api/purchase-orders/{po2_id}/cancel")
        assert cancel.status_code == 200
        assert cancel.json()["status"] == "CANCELLED"
        cancel_again = client.post(f"/api/purchase-orders/{po2_id}/cancel")
        assert cancel_again.status_code == 409
    finally:
        # Clean up test POs and restore stock
        with SessionLocal() as db:
            db.execute(
                text("DELETE FROM purchase_orders WHERE po_id = ANY(:ids)"),
                {"ids": [po1_id, po2_id]},
            )
            db.execute(
                text(
                    """
                    UPDATE warehouse_stock
                    SET quantity = GREATEST(0, quantity - :qty)
                    WHERE product_id = :pid
                      AND warehouse_id = (SELECT warehouse_id FROM warehouses WHERE is_default = TRUE LIMIT 1)
                    """
                ),
                {"qty": valid_qty, "pid": pid},
            )
            db.execute(
                text("UPDATE products SET current_stock = :stk WHERE product_id = :pid"),
                {"stk": int(prod["current_stock"]), "pid": pid},
            )
            db.commit()


def test_purchase_requisition_plan_budgets() -> None:
    bad = client.post("/api/purchase-requisition/plan", json={"budget": -100})
    assert bad.status_code == 422

    r0 = client.post("/api/purchase-requisition/plan", json={"budget": 0})
    assert r0.status_code == 200
    assert r0.json()["approved"] == []
    assert len(r0.json()["deferred"]) >= 1

    r20k = client.post("/api/purchase-requisition/plan", json={"budget": 20000})
    assert r20k.status_code == 200
    assert r20k.json()["budget_used"] <= 20000

    r_inf = client.post("/api/purchase-requisition/plan", json={"budget": 10_000_000})
    assert r_inf.status_code == 200
    assert r_inf.json()["deferred"] == []
