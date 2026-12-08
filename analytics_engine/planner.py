"""[P2-AN-04] Budget-constrained Purchase Requisition (PR) greedy priority planner."""

from __future__ import annotations

import math
from typing import Any

RISK_PRIORITY = {"CRITICAL": 0, "WARNING": 1, "OVERSTOCK": 2, "HEALTHY": 3}
ABC_PRIORITY = {"A": 0, "B": 1, "C": 2}


def _priority_key(item: dict[str, Any]) -> tuple:
    risk = str(item.get("risk_status") or "HEALTHY")
    abc = str(item.get("abc_class") or "C")
    dos = item.get("days_until_stockout")
    return (
        RISK_PRIORITY.get(risk, 9),
        ABC_PRIORITY.get(abc, 9),
        (dos is None, int(dos) if dos is not None else 0),
        str(item.get("sku_code") or ""),
    )


def _value_per_dollar_key(item: dict[str, Any]) -> tuple:
    qty = max(1, int(item.get("recommended_order_qty") or 1))
    uc = float(item.get("unit_cost") or 0.0)
    sp = float(item.get("selling_price") or 0.0)
    shortfall = float(item.get("shortfall") or 0.0)
    risk = str(item.get("risk_status") or "HEALTHY")
    prevented_val = shortfall * sp if risk == "CRITICAL" else qty * max(0.0, sp - uc) * 0.5
    ratio = prevented_val / max(1e-6, qty * uc)
    return (
        -round(ratio, 6),
        RISK_PRIORITY.get(risk, 9),
        str(item.get("sku_code") or ""),
    )


def plan(candidates: list[dict[str, Any]], budget: float, strategy: str = "GREEDY") -> dict[str, Any]:
    """Allocate a purchase budget across candidate SKUs needing reorder."""
    if budget < 0:
        raise ValueError("budget must be >= 0")

    key_fn = _value_per_dollar_key if str(strategy).upper() == "VALUE_PER_DOLLAR" else _priority_key
    ordered = sorted(
        [c for c in candidates if int(c.get("recommended_order_qty") or 0) > 0],
        key=key_fn,
    )

    remaining = float(budget)
    approved: list[dict[str, Any]] = []
    deferred: list[dict[str, Any]] = []
    critical_deferred_count = 0
    estimated_lost_sales_value = 0.0

    for item in ordered:
        qty = int(item["recommended_order_qty"])
        unit_cost = float(item["unit_cost"])
        moq = max(1, int(item.get("min_order_qty") or 1))
        mult = max(1, int(item.get("order_multiple") or 1))
        selling_price = float(item.get("selling_price") or 0.0)
        shortfall = float(item.get("shortfall") or 0.0)
        is_critical = item.get("risk_status") == "CRITICAL"

        full_cost = qty * unit_cost
        if unit_cost <= 0.0 or full_cost <= remaining + 1e-6:
            spent = min(remaining, full_cost) if unit_cost > 0.0 else 0.0
            remaining = max(0.0, remaining - spent)
            approved.append(
                {
                    **item,
                    "approved_qty": qty,
                    "is_partial": False,
                    "approved_cost": round(full_cost, 2),
                }
            )
            continue

        qty_p = math.floor((remaining / unit_cost) / mult) * mult
        if qty_p >= moq and qty_p > 0:
            part_cost = qty_p * unit_cost
            remaining = max(0.0, remaining - part_cost)
            approved.append(
                {
                    **item,
                    "approved_qty": int(qty_p),
                    "is_partial": True,
                    "approved_cost": round(part_cost, 2),
                }
            )
            if is_critical and shortfall > 0:
                unordered = max(0.0, qty - qty_p)
                uncovered = min(shortfall, unordered)
                estimated_lost_sales_value += uncovered * selling_price
        else:
            deferred.append(dict(item))
            if is_critical:
                critical_deferred_count += 1
                estimated_lost_sales_value += shortfall * selling_price

    budget_used = round(float(budget) - remaining, 2)
    budget_remaining = round(max(0.0, remaining), 2)

    return {
        "approved": approved,
        "deferred": deferred,
        "budget": round(float(budget), 2),
        "budget_used": budget_used,
        "budget_remaining": budget_remaining,
        "residual_risk": {
            "critical_deferred_count": critical_deferred_count,
            "estimated_lost_sales_value": round(estimated_lost_sales_value, 2),
        },
    }
