"""[AN-04][AN-05] Pure inventory optimization formulas (single source of truth)."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Sequence

from scipy.stats import norm

from analytics_engine.config import CLASS_Z, REVIEW_CYCLE_DAYS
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


def z_from_service_level(sl: float) -> float:
    """Convert service level (0 < sl < 1) to Z-score using standard normal PPF."""
    if not (0.0 < sl < 1.0):
        raise ValueError(f"Service level must be in (0, 1), got {sl}")
    return float(norm.ppf(sl))


def default_z(abc_class: str) -> float:
    """Return default Z-score for ABC class."""
    return float(CLASS_Z.get(abc_class, CLASS_Z["C"]))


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


def order_qty(position: int, rop: int, d_cover: float, ss: int, moq: int) -> int:
    """Recommended order quantity when inventory position <= ROP and target cover > 0."""
    if position <= rop and (d_cover + ss) > 0:
        return max(int(moq), math.ceil(d_cover + ss - position))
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
) -> InventoryResult:
    """Compute all inventory metrics for a SKU from forecast & product attributes."""
    l_days = int(lead_time if lead_time is not None else _attr(product, "lead_time_days", 7))
    l_eff = float(lead_time_eff if lead_time_eff is not None else l_days)
    if lead_time is None and lead_time_eff is not None:
        l_days = max(1, min(45, math.ceil(l_eff)))

    z_val = float(z if z is not None else default_z(abc_class))
    curr_stock = int(stock_override if stock_override is not None else _attr(product, "current_stock", 0))
    on_order = int(_attr(product, "on_order_qty", 0))
    moq = int(_attr(product, "min_order_qty", 1))
    position = curr_stock + on_order

    d_lead = demand_over(forecast, l_days)
    d_cover = demand_over(forecast, l_days + REVIEW_CYCLE_DAYS)
    d_60 = demand_over(forecast, 60)

    d_bar = (d_lead / l_days) if l_days > 0 else 0.0
    ss = safety_stock(z_val, sigma_daily, l_eff, d_bar=d_bar, sigma_l=sigma_l)
    method = ss_method if ss_method is not None else ("LT_VAR" if sigma_l > 0.0 else "BASIC")
    rop = reorder_point(d_lead, ss)
    qty = order_qty(position, rop, d_cover, ss, moq)
    stockout_days = days_until_stockout(position, forecast)
    status = risk_status(position, d_lead, rop, d_60, d_cover=d_cover, ss=ss)

    return InventoryResult(
        demand_lead_time=round(d_lead, 2),
        demand_60d=round(d_60, 2),
        safety_stock=ss,
        reorder_point=rop,
        recommended_order_qty=qty,
        days_until_stockout=stockout_days,
        risk_status=status,
        ss_method=method,
    )
