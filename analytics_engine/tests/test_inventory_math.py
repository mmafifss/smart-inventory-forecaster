"""[TS-01] Unit tests for analytics_engine.inventory_math."""

from analytics_engine.inventory_math import (
    calc_annual_cost,
    calc_eoq,
    compute_all,
    days_until_stockout,
    demand_over,
    order_qty,
    reorder_point,
    risk_status,
    safety_stock,
    z_from_service_level,
)


def test_safety_stock_golden() -> None:
    # z=1.96, sigma=5, L=9 -> ceil(1.96 * 5 * 3) = ceil(29.4) = 30
    assert safety_stock(1.96, 5.0, 9) == 30


def test_z_from_service_level() -> None:
    assert abs(z_from_service_level(0.975) - 1.96) < 0.01
    assert abs(z_from_service_level(0.95) - 1.645) < 0.01


def test_order_qty_boundaries() -> None:
    # ROP = 100, d_cover = 150, ss = 30, moq = 10 -> target = 180
    assert order_qty(position=100, rop=100, d_cover=150.0, ss=30, moq=10) == 80
    assert order_qty(position=99, rop=100, d_cover=150.0, ss=30, moq=10) == 81
    assert order_qty(position=101, rop=100, d_cover=150.0, ss=30, moq=10) == 0
    # MOQ floor
    assert order_qty(position=175, rop=180, d_cover=150.0, ss=30, moq=25) == 25


def test_days_until_stockout() -> None:
    fc = [10.0] * 60
    assert days_until_stockout(0, fc) == 0
    assert days_until_stockout(-5, fc) == 0
    assert days_until_stockout(25, fc) == 3  # 10, 20, 30 >= 25
    assert days_until_stockout(1000, fc) is None


def test_risk_priority_and_dead_sku_guard() -> None:
    # CRITICAL beats WARNING even when position <= ROP
    assert risk_status(position=40, d_lead=50.0, rop=80, d_60=300.0, d_cover=100.0, ss=30) == "CRITICAL"
    # WARNING when position > d_lead but <= rop
    assert risk_status(position=60, d_lead=50.0, rop=80, d_60=300.0, d_cover=100.0, ss=30) == "WARNING"
    # OVERSTOCK when position > d_60
    assert risk_status(position=400, d_lead=50.0, rop=80, d_60=300.0, d_cover=100.0, ss=30) == "OVERSTOCK"
    # Dead SKU with stock > 0 -> OVERSTOCK
    assert risk_status(position=5, d_lead=0.0, rop=0, d_60=0.0, d_cover=0.0, ss=0) == "OVERSTOCK"
    # Dead SKU guard: stock 0, demand 0 -> HEALTHY, qty 0
    prod = {"current_stock": 0, "on_order_qty": 0, "lead_time_days": 7, "min_order_qty": 10}
    res = compute_all(prod, [0.0] * 60, sigma_daily=0.0, abc_class="C")
    assert res.risk_status == "HEALTHY"
    assert res.recommended_order_qty == 0
    assert reorder_point(0.0, 0) == 0
    assert demand_over([1.0, 2.0, 3.0], 2) == 3.0


def test_eoq_golden_and_caps() -> None:
    import math

    # D_annual=3650, S=50, H=2 (holding_rate=0.2, unit_cost=10) -> sqrt(2*3650*50/2) = sqrt(182500) = 427.2 -> 428
    eoq_val = calc_eoq(3650.0, 50.0, 0.2, 10.0)
    assert eoq_val == 428
    # Rounded up to order_multiple=12 -> 432
    assert math.ceil(eoq_val / 12) * 12 == 432
    # H = 0 -> EOQ = 0
    assert calc_eoq(3650.0, 50.0, 0.0, 10.0) == 0

    # q_cap prevents EOQ > 60-day cover on a slow SKU
    prod_slow = {
        "current_stock": 0,
        "on_order_qty": 0,
        "lead_time_days": 5,
        "min_order_qty": 1,
        "order_multiple": 1,
        "ordering_cost": 500.0,
        "holding_cost_rate": 0.2,
        "unit_cost": 1.0,
    }
    res_slow = compute_all(prod_slow, [1.0] * 60, sigma_daily=0.2, abc_class="C", order_policy="EOQ")
    # D_60 = 60, SS = 1 -> q_cap = 61 even though EOQ is much larger
    assert res_slow.recommended_order_qty <= 62

    # MOQ larger than EOQ wins
    prod_moq = {**prod_slow, "min_order_qty": 100, "ordering_cost": 10.0, "unit_cost": 10.0}
    res_moq = compute_all(prod_moq, [1.0] * 60, sigma_daily=0.2, abc_class="C", order_policy="EOQ")
    assert res_moq.recommended_order_qty == 100

    # position > ROP -> order_qty = 0
    prod_rich = {**prod_slow, "current_stock": 500}
    res_rich = compute_all(prod_rich, [1.0] * 60, sigma_daily=0.2, abc_class="C", order_policy="EOQ")
    assert res_rich.recommended_order_qty == 0


def test_eoq_minimizes_annual_cost_property() -> None:
    import math
    import random

    rng = random.Random(42)
    for _ in range(30):
        d_ann = rng.uniform(200.0, 10000.0)
        s = rng.uniform(10.0, 100.0)
        rate = rng.uniform(0.15, 0.30)
        cost = rng.uniform(5.0, 200.0)
        ss = rng.randint(0, 50)
        h = rate * cost
        q_star = math.sqrt(2.0 * d_ann * s / h)
        c_star = (d_ann / q_star) * s + (q_star / 2.0 + ss) * h
        for mult in (0.5, 0.8, 1.25, 2.0):
            q_other = max(1.0, q_star * mult)
            c_other = calc_annual_cost(q_other, d_ann, s, rate, cost, ss)
            assert c_star <= c_other + 1e-2
