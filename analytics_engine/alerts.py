"""[P4-ALT-01] Idempotent alert generation and best-effort webhook notification."""

from __future__ import annotations

import datetime as dt
import json
import logging
import urllib.request

from sqlalchemy import text
from sqlalchemy.engine import Connection

logger = logging.getLogger(__name__)


def _send_webhook_best_effort(webhook_url: str, inserted_alerts: list[dict], as_of_date: dt.date) -> None:
    if not webhook_url or not (webhook_url.startswith("http://") or webhook_url.startswith("https://")):
        return
    try:
        payload = json.dumps(
            {
                "event": "sdife.alerts.created",
                "as_of_date": as_of_date.isoformat(),
                "count": len(inserted_alerts),
                "alerts": inserted_alerts[:20],
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            webhook_url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=3):
            pass
    except Exception as exc:
        logger.warning("Alert webhook POST failed (ignored): %s", exc)


def generate_alerts(conn: Connection, as_of_date: dt.date) -> int:
    """Generate deduplicated alerts for CRITICAL stockout, LONG_STOCKOUT, and OVERDUE_PO.

    Returns the number of newly inserted alerts.
    """
    candidates: list[dict] = []

    crit_rows = conn.execute(
        text(
            """
            SELECT p.product_id, p.sku_code, p.product_name,
                   p.current_stock, ia.days_until_stockout
            FROM inventory_analytics ia
            JOIN products p ON p.product_id = ia.product_id
            WHERE p.is_active = TRUE
              AND ia.risk_status = 'CRITICAL'
            """
        )
    ).mappings().all()
    for r in crit_rows:
        pid = int(r["product_id"])
        dus = r["days_until_stockout"]
        dus_str = f"{float(dus):.1f}d" if dus is not None else "unknown"
        candidates.append(
            {
                "alert_type": "CRITICAL_STOCKOUT",
                "severity": "HIGH",
                "dedupe_key": f"CRITICAL:{pid}:{as_of_date.isoformat()}",
                "product_id": pid,
                "po_id": None,
                "title": f"Critical stockout risk: {r['sku_code']}",
                "message": (
                    f"{r['product_name']} ({r['sku_code']}) has {int(r['current_stock'])} units "
                    f"on hand (~{dus_str} until stockout)."
                ),
            }
        )

    long_rows = conn.execute(
        text(
            """
            SELECT p.product_id, p.sku_code, p.product_name, ia.censored_days_90d
            FROM inventory_analytics ia
            JOIN products p ON p.product_id = ia.product_id
            WHERE p.is_active = TRUE
              AND ia.long_stockout = TRUE
            """
        )
    ).mappings().all()
    for r in long_rows:
        pid = int(r["product_id"])
        candidates.append(
            {
                "alert_type": "LONG_STOCKOUT",
                "severity": "MEDIUM",
                "dedupe_key": f"LONG_STOCKOUT:{pid}:{as_of_date.isoformat()}",
                "product_id": pid,
                "po_id": None,
                "title": f"Extended stockout detected: {r['sku_code']}",
                "message": (
                    f"{r['product_name']} ({r['sku_code']}) experienced "
                    f"{int(r['censored_days_90d'] or 0)} censored stockout days in the last 90d."
                ),
            }
        )

    overdue_rows = conn.execute(
        text(
            """
            SELECT po.po_id, po.product_id, p.sku_code, p.product_name,
                   po.expected_date, po.quantity_ordered
            FROM purchase_orders po
            JOIN products p ON p.product_id = po.product_id
            WHERE po.status = 'OPEN'
              AND po.expected_date < :as_of_date
            """
        ),
        {"as_of_date": as_of_date},
    ).mappings().all()
    for r in overdue_rows:
        po_id = int(r["po_id"])
        pid = int(r["product_id"])
        candidates.append(
            {
                "alert_type": "OVERDUE_PO",
                "severity": "HIGH",
                "dedupe_key": f"OVERDUE_PO:{po_id}:{as_of_date.isoformat()}",
                "product_id": pid,
                "po_id": po_id,
                "title": f"Overdue PO #{po_id}: {r['sku_code']}",
                "message": (
                    f"PO #{po_id} for {r['product_name']} ({int(r['quantity_ordered'])} units) "
                    f"was expected on {r['expected_date']}."
                ),
            }
        )

    if conn.execute(text("SELECT to_regclass('public.inventory_batches')")).scalar_one() is not None:
        warn_row = conn.execute(
            text("SELECT value_json FROM app_settings WHERE setting_key = 'expiry_warning_days'")
        ).scalar_one_or_none()
        warn_days = int(warn_row) if warn_row is not None else 30
        exp_cutoff = as_of_date + dt.timedelta(days=warn_days)
        exp_rows = conn.execute(
            text(
                """
                SELECT b.batch_id, b.product_id, b.lot_code, b.quantity, b.expiry_date,
                       p.sku_code, p.product_name
                FROM inventory_batches b
                JOIN products p ON p.product_id = b.product_id
                WHERE p.is_active = TRUE
                  AND b.quantity > 0
                  AND b.expiry_date <= :cutoff
                """
            ),
            {"cutoff": exp_cutoff},
        ).mappings().all()
        for r in exp_rows:
            bid = int(r["batch_id"])
            days_left = (r["expiry_date"] - as_of_date).days
            sev = "HIGH" if days_left <= 7 else "MEDIUM"
            candidates.append(
                {
                    "alert_type": "EXPIRING_SOON",
                    "severity": sev,
                    "dedupe_key": f"EXPIRING:{bid}:{as_of_date.isoformat()}",
                    "product_id": int(r["product_id"]),
                    "po_id": None,
                    "title": f"Batch {r['lot_code']} expiring ({r['sku_code']})",
                    "message": (
                        f"{int(r['quantity'])} units of {r['product_name']} (lot {r['lot_code']}) "
                        f"expire on {r['expiry_date']} ({days_left}d)."
                    ),
                }
            )

    inserted: list[dict] = []
    for item in candidates:
        res = conn.execute(
            text(
                """
                INSERT INTO alerts (
                    alert_type, severity, dedupe_key, product_id, po_id, title, message
                ) VALUES (
                    :alert_type, :severity, :dedupe_key, :product_id, :po_id, :title, :message
                )
                ON CONFLICT (dedupe_key) DO NOTHING
                RETURNING alert_id, alert_type, severity, title, message
                """
            ),
            item,
        ).mappings().first()
        if res is not None:
            inserted.append(
                {
                    "alert_id": int(res["alert_id"]),
                    "alert_type": str(res["alert_type"]),
                    "severity": str(res["severity"]),
                    "title": str(res["title"]),
                    "message": str(res["message"]),
                }
            )

    if inserted:
        webhook_row = conn.execute(
            text("SELECT value_json FROM app_settings WHERE setting_key = 'alert_webhook_url'")
        ).scalar_one_or_none()
        webhook_url = str(webhook_row).strip() if webhook_row else ""
        _send_webhook_best_effort(webhook_url, inserted, as_of_date)

    return len(inserted)
