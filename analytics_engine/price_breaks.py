"""[P7-AE-01] All-Units Quantity Discount EOQ math for multi-supplier sourcing."""

from __future__ import annotations

import math


def effective_unit_cost(base_cost: float, qty: int, price_breaks: list[dict] | None) -> tuple[float, float]:
    """Return (discounted_unit_cost, applied_discount_pct) for an order quantity."""
    best_disc = 0.0
    for tier in price_breaks or []:
        min_q = int(tier.get("min_qty", 0))
        disc = float(tier.get("discount_pct", 0.0))
        if qty >= min_q and disc > best_disc:
            best_disc = disc
    unit_cost = round(max(0.0, float(base_cost) * (1.0 - best_disc / 100.0)), 4)
    return unit_cost, round(best_disc, 2)


def _round_order_qty(raw_qty: float, moq: int, order_multiple: int) -> int:
    mult = max(1, int(order_multiple))
    q = max(int(moq), int(math.ceil(raw_qty)))
    if q % mult != 0:
        q = int(math.ceil(q / mult) * mult)
    return max(1, q)


def _total_annual_cost(
    annual_demand: float,
    qty: int,
    unit_cost: float,
    ordering_cost: float,
    holding_rate: float,
) -> float:
    if annual_demand <= 0 or qty <= 0:
        return 0.0
    purchase_cost = annual_demand * unit_cost
    order_cost = (annual_demand / qty) * ordering_cost
    hold_cost = (qty / 2.0) * unit_cost * holding_rate
    return round(purchase_cost + order_cost + hold_cost, 2)


def evaluate_price_breaks(
    annual_demand: float,
    base_unit_cost: float,
    ordering_cost: float,
    holding_rate: float,
    moq: int,
    order_multiple: int,
    price_breaks: list[dict] | None,
) -> dict:
    """Evaluate All-Units Discount EOQ across base EOQ and all quantity break tiers."""
    safe_hold = max(1e-6, float(base_unit_cost) * max(1e-6, float(holding_rate)))
    raw_eoq = math.sqrt((2.0 * max(0.0, float(annual_demand)) * max(0.0, float(ordering_cost))) / safe_hold) if annual_demand > 0 else float(moq)
    base_qty = _round_order_qty(raw_eoq, moq, order_multiple)

    base_uc, base_disc = effective_unit_cost(base_unit_cost, base_qty, price_breaks)
    base_total = _total_annual_cost(annual_demand, base_qty, base_uc, ordering_cost, holding_rate)

    candidate_qtys = [base_qty]
    for tier in price_breaks or []:
        mq = int(tier.get("min_qty", 0))
        if mq > 0:
            candidate_qtys.append(_round_order_qty(float(mq), moq, order_multiple))

    seen: set[int] = set()
    evaluated: list[dict] = []
    for q in sorted(candidate_qtys):
        if q in seen:
            continue
        seen.add(q)
        uc, disc = effective_unit_cost(base_unit_cost, q, price_breaks)
        tot = _total_annual_cost(annual_demand, q, uc, ordering_cost, holding_rate)
        evaluated.append(
            {
                "qty": q,
                "unit_cost": round(uc, 2),
                "discount_pct": disc,
                "total_annual_cost": tot,
            }
        )

    best = min(evaluated, key=lambda x: (x["total_annual_cost"], x["qty"]))
    return {
        "optimal_qty": best["qty"],
        "optimal_unit_cost": best["unit_cost"],
        "applied_discount_pct": best["discount_pct"],
        "total_annual_cost": best["total_annual_cost"],
        "base_qty": base_qty,
        "base_total_annual_cost": base_total,
        "annual_savings": round(max(0.0, base_total - best["total_annual_cost"]), 2),
        "candidates": evaluated,
    }
