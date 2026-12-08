"""[AN-04][AN-05] Pure inventory optimization formulas (single source of truth)."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Sequence

from scipy.stats import norm

from analytics_engine.config import (
    CLASS_Z,
    DEFAULT_HOLDING_RATE,
    DEFAULT_ORDERING_COST,
    REVIEW_CYCLE_DAYS,
)
from analytics_engine.lead_time import LeadTimeStats, lead_time_stats  # noqa: F401


@dataclass(frozen=True)
class InventoryResult:
    demand_lead_time: float
    demand_60d: float
    safety_stock: int
    reorder_point: int
    recommended_order_qty: int
    days_until_stockout: int | None
    risk_status: str
    ss_method: str = "BASIC"
    eoq: int = 0
    order_policy: str = "COVERAGE"
    order_cycle_days: float | None = None
    annual_cost_policy: float = 0.0
    annual_cost_baseline: float = 0.0


def z_from_service_level(sl: float) -> float:
    """Convert service level (0 < sl < 1) to Z-score using standard normal PPF."""
    if not (0.0 < sl < 1.0):
        raise ValueError(f"Service level must be in (0, 1), got {sl}")
    return float(norm.ppf(sl))


def default_z(abc_class: str, class_z_map: dict[str, float] | None = None) -> float:
    """Return default Z-score for ABC class."""
    lookup = CLASS_Z if class_z_map is None else class_z_map
    return float(lookup.get(abc_class, lookup.get("C", CLASS_Z["C"])))


def safety_stock(
    z: float,
    sigma_daily: float,
    lead_time: float,
    d_bar: float = 0.0,
    sigma_l: float = 0.0,
) -> int:
    """SS = ceil(Z * sqrt(L_eff * sigma_d^2 + d_bar^2 * sigma_L^2))."""
    var_demand = max(0.0, float(lead_time)) * (max(0.0, float(sigma_daily)) ** 2)
    var_lt = (max(0.0, float(d_bar)) ** 2) * (max(0.0, float(sigma_l)) ** 2)
    return math.ceil(max(0.0, float(z)) * math.sqrt(var_demand + var_lt))


def demand_over(forecast: Sequence[float], days: int) -> float:
    """Sum of predicted_qty for the first ``days`` days (capped at len(forecast))."""
    if days <= 0:
        return 0.0
    return float(sum(float(x) for x in forecast[:days]))


def reorder_point(d_lead: float, ss: int) -> int:
    """ROP = ceil(D_L + SS)."""
    return math.ceil(max(0.0, float(d_lead)) + max(0, int(ss)))


def calc_eoq(
    d_annual: float,
    ordering_cost: float,
    holding_cost_rate: float,
    unit_cost: float,
) -> int:
    """[P2-AN-03] Economic Order Quantity rounded up to integer."""
    h = max(0.0, float(holding_cost_rate)) * max(0.0, float(unit_cost))
    if h <= 0.0 or d_annual <= 0.0 or ordering_cost <= 0.0:
        return 0
    return math.ceil(math.sqrt((2.0 * float(d_annual) * float(ordering_cost)) / h))


def calc_annual_cost(
    q: float,
    d_annual: float,
    ordering_cost: float,
    holding_cost_rate: float,
    unit_cost: float,
    ss: int,
) -> float:
    """[P2-AN-03] Annual ordering + holding cost for a given order quantity Q."""
    if q <= 0.0:
        return 0.0
    h = max(0.0, float(holding_cost_rate)) * max(0.0, float(unit_cost))
    cost = (float(d_annual) / float(q)) * float(ordering_cost) + (float(q) / 2.0 + float(ss)) * h
    return round(cost, 2)


def _policy_qty(
    needed: int,
    moq: int,
    *,
    d_60: float,
    ss: int,
    position: int,
    eoq_val: int,
    order_multiple: int,
    order_policy: str,
) -> int:
    if order_policy.upper() == "EOQ" and eoq_val > 0:
        q_target = max(needed, eoq_val)
        q_cap = max(needed, math.ceil(d_60 + ss - position))
        q = min(q_target, q_cap)
        q = max(moq, q)
    else:
        q = max(moq, needed)
    mult = max(1, int(order_multiple))
    if mult > 1:
        q = math.ceil(q / mult) * mult
    return int(q)


def order_qty(
    position: int,
    rop: int,
    d_cover: float,
    ss: int,
    moq: int,
    *,
    d_60: float = 0.0,
    eoq_val: int = 0,
    order_multiple: int = 1,
    order_policy: str = "COVERAGE",
) -> int:
    """Recommended order quantity when inventory position <= ROP and target cover > 0."""
    if position <= rop and (d_cover + ss) > 0:
        needed = math.ceil(d_cover + ss - position)
        return _policy_qty(
            needed,
            moq,
            d_60=d_60,
            ss=ss,
            position=position,
            eoq_val=eoq_val,
            order_multiple=order_multiple,
            order_policy=order_policy,
        )
    return 0


def days_until_stockout(position: int, forecast: Sequence[float]) -> int | None:
    """First day d (1-indexed) where cumulative forecast >= position; 0 if position <= 0; None if never."""
    if position <= 0:
        return 0
    cum = 0.0
    for day_idx, qty in enumerate(forecast, start=1):
        cum += max(0.0, float(qty))
        if cum >= position:
            return day_idx
    return None


def risk_status(
    position: int,
    d_lead: float,
    rop: int,
    d_60: float,
    *,
    d_cover: float | None = None,
    ss: int = 0,
) -> str:
    """[AN-05] Evaluate risk status in strict priority order."""
    cover_total = (d_60 if d_cover is None else d_cover) + ss
    if d_lead > 0 and position <= d_lead:
        return "CRITICAL"
    if position <= rop and cover_total > 0:
        return "WARNING"
    if position > d_60:
        return "OVERSTOCK"
    return "HEALTHY"


def _attr(product: Any, name: str, default: Any = 0) -> Any:
    if isinstance(product, dict):
        return product.get(name, default)
    return getattr(product, name, default)


def compute_all(
    product: Any,
    forecast: Sequence[float],
    sigma_daily: float,
    abc_class: str,
    *,
    lead_time: int | None = None,
    z: float | None = None,
    stock_override: int | None = None,
    lead_time_eff: float | None = None,
    sigma_l: float = 0.0,
    ss_method: str | None = None,
    order_policy: str = "COVERAGE",
    class_z_map: dict[str, float] | None = None,
    review_cycle_days: int = REVIEW_CYCLE_DAYS,
) -> InventoryResult:
    """Compute all inventory metrics for a SKU from forecast & product attributes."""
    l_days = int(lead_time if lead_time is not None else _attr(product, "lead_time_days", 7))
    l_eff = float(lead_time_eff if lead_time_eff is not None else l_days)
    if lead_time is None and lead_time_eff is not None:
        l_days = max(1, min(45, math.ceil(l_eff)))

    z_val = float(z if z is not None else default_z(abc_class, class_z_map))
    curr_stock = int(stock_override if stock_override is not None else _attr(product, "current_stock", 0))
    on_order = int(_attr(product, "on_order_qty", 0))
    moq = int(_attr(product, "min_order_qty", 1))
    order_multiple = int(_attr(product, "order_multiple", 1))
    ordering_cost = float(_attr(product, "ordering_cost", DEFAULT_ORDERING_COST))
    holding_rate = float(_attr(product, "holding_cost_rate", DEFAULT_HOLDING_RATE))
    unit_cost = float(_attr(product, "unit_cost", 0.0))
    position = curr_stock + on_order

    d_lead = demand_over(forecast, l_days)
    d_cover = demand_over(forecast, l_days + int(review_cycle_days))
    d_60 = demand_over(forecast, 60)

    d_bar = (d_lead / l_days) if l_days > 0 else 0.0
    d_annual = (d_60 / 60.0) * 365.0
    ss = safety_stock(z_val, sigma_daily, l_eff, d_bar=d_bar, sigma_l=sigma_l)
    method = ss_method if ss_method is not None else ("LT_VAR" if sigma_l > 0.0 else "BASIC")
    rop = reorder_point(d_lead, ss)

    eoq_val = calc_eoq(d_annual, ordering_cost, holding_rate, unit_cost)
    active_policy = order_policy.upper()
    qty = order_qty(
        position,
        rop,
        d_cover,
        ss,
        moq,
        d_60=d_60,
        eoq_val=eoq_val,
        order_multiple=order_multiple,
        order_policy=active_policy,
    )
    stockout_days = days_until_stockout(position, forecast)
    status = risk_status(position, d_lead, rop, d_60, d_cover=d_cover, ss=ss)

    cycle_days = round(qty / d_bar, 1) if (qty > 0 and d_bar > 0.0) else None

    # Reference order quantities for cost comparison (§6.3)
    needed_ref = math.ceil(d_cover + ss)
    q_ref_policy = (
        qty
        if qty > 0
        else _policy_qty(
            needed_ref,
            moq,
            d_60=d_60,
            ss=ss,
            position=0,
            eoq_val=eoq_val,
            order_multiple=order_multiple,
            order_policy=active_policy,
        )
    )
    q_baseline = order_qty(
        position,
        rop,
        d_cover,
        ss,
        moq,
        d_60=d_60,
        eoq_val=eoq_val,
        order_multiple=order_multiple,
        order_policy="COVERAGE",
    )
    q_ref_baseline = (
        q_baseline
        if q_baseline > 0
        else _policy_qty(
            needed_ref,
            moq,
            d_60=d_60,
            ss=ss,
            position=0,
            eoq_val=eoq_val,
            order_multiple=order_multiple,
            order_policy="COVERAGE",
        )
    )

    cost_policy = calc_annual_cost(q_ref_policy, d_annual, ordering_cost, holding_rate, unit_cost, ss)
    cost_baseline = calc_annual_cost(q_ref_baseline, d_annual, ordering_cost, holding_rate, unit_cost, ss)

    return InventoryResult(
        demand_lead_time=round(d_lead, 2),
        demand_60d=round(d_60, 2),
        safety_stock=ss,
        reorder_point=rop,
        recommended_order_qty=qty,
        days_until_stockout=stockout_days,
        risk_status=status,
        ss_method=method,
        eoq=eoq_val,
        order_policy=active_policy,
        order_cycle_days=cycle_days,
        annual_cost_policy=cost_policy,
        annual_cost_baseline=cost_baseline,
    )
