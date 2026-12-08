"""[P6-AE-01] Inter-warehouse transfer rebalancing recommendation engine."""

from __future__ import annotations

import math
from sqlalchemy import text
from sqlalchemy.orm import Session


def compute_transfer_recommendations(
    stock_rows: list[dict],
    active_warehouses: list[dict],
) -> list[dict]:
    """Pair surplus donor warehouses with deficit receiver warehouses per SKU."""
    if len(active_warehouses) < 2:
        return []

    n_other = max(1, len(active_warehouses) - 1)
    weights = {
        int(w["warehouse_id"]): (0.50 if bool(w.get("is_default")) else 0.50 / n_other)
        for w in active_warehouses
    }
    wh_names = {int(w["warehouse_id"]): str(w["name"]) for w in active_warehouses}

    by_pid: dict[int, list[dict]] = {}
    for row in stock_rows:
        by_pid.setdefault(int(row["product_id"]), []).append(row)

    recommendations: list[dict] = []
    for pid, rows in by_pid.items():
        rop = float(rows[0].get("reorder_point") or 0)
        if rop <= 0:
            continue
        unit_cost = float(rows[0].get("unit_cost") or 0.0)
        sku_code = str(rows[0]["sku_code"])
        product_name = str(rows[0]["product_name"])

        donors: list[dict] = []
        receivers: list[dict] = []

        for r in rows:
            wid = int(r["warehouse_id"])
            qty = int(r["quantity"])
            local_min = int(r.get("local_min_stock") or 0)
            local_rop = local_min if local_min > 0 else max(1, round(rop * weights.get(wid, 1.0 / len(active_warehouses))))

            if qty < local_rop:
                receivers.append(
                    {"warehouse_id": wid, "qty": qty, "needed": max(1, math.ceil(local_rop - qty))}
                )
            elif qty > math.ceil(local_rop * 1.4):
                excess = max(0, math.floor(qty - local_rop * 1.2))
                if excess > 0:
                    donors.append({"warehouse_id": wid, "qty": qty, "excess": excess})

        donors.sort(key=lambda d: d["excess"], reverse=True)
        receivers.sort(key=lambda rc: rc["needed"], reverse=True)

        for rc in receivers:
            need = rc["needed"]
            for dn in donors:
                if need <= 0:
                    break
                if dn["excess"] <= 0 or dn["warehouse_id"] == rc["warehouse_id"]:
                    continue
                xfer_qty = min(need, dn["excess"])
                dn["excess"] -= xfer_qty
                need -= xfer_qty
                recommendations.append(
                    {
                        "product_id": pid,
                        "sku_code": sku_code,
                        "product_name": product_name,
                        "from_warehouse_id": dn["warehouse_id"],
                        "from_warehouse_name": wh_names.get(dn["warehouse_id"], ""),
                        "to_warehouse_id": rc["warehouse_id"],
                        "to_warehouse_name": wh_names.get(rc["warehouse_id"], ""),
                        "donor_stock": dn["qty"],
                        "receiver_stock": rc["qty"],
                        "recommended_qty": int(xfer_qty),
                        "estimated_po_savings": round(float(xfer_qty) * unit_cost, 2),
                    }
                )

    recommendations.sort(key=lambda x: x["estimated_po_savings"], reverse=True)
    return recommendations


def get_transfer_recommendations(db: Session) -> list[dict]:
    whs = db.execute(
        text("SELECT warehouse_id, name, is_default FROM warehouses WHERE is_active = TRUE")
    ).mappings().all()
    rows = db.execute(
        text(
            """
            SELECT ws.warehouse_id, ws.product_id, ws.quantity, ws.local_min_stock,
                   p.sku_code, p.product_name, p.unit_cost,
                   COALESCE(ia.reorder_point, 0) AS reorder_point
            FROM warehouse_stock ws
            JOIN warehouses w ON w.warehouse_id = ws.warehouse_id AND w.is_active = TRUE
            JOIN products p ON p.product_id = ws.product_id AND p.is_active = TRUE
            LEFT JOIN inventory_analytics ia ON ia.product_id = p.product_id
            """
        )
    ).mappings().all()
    return compute_transfer_recommendations([dict(r) for r in rows], [dict(w) for w in whs])
