"""[P2-AN-04] Unit tests for analytics_engine.planner."""

from analytics_engine.planner import plan


def _sample_candidates() -> list[dict]:
    return [
        {
            "product_id": 1,
            "sku_code": "WARN-A",
            "product_name": "Warning A",
            "category": "Electronics",
            "abc_class": "A",
            "xyz_class": "X",
            "risk_status": "WARNING",
            "days_until_stockout": 10,
            "recommended_order_qty": 100,
            "unit_cost": 50.0,
            "selling_price": 80.0,
            "min_order_qty": 10,
            "order_multiple": 10,
            "shortfall": 0.0,
        },
        {
            "product_id": 2,
            "sku_code": "CRIT-B",
            "product_name": "Critical B",
            "category": "FMCG",
            "abc_class": "B",
            "xyz_class": "X",
            "risk_status": "CRITICAL",
            "days_until_stockout": 3,
            "recommended_order_qty": 100,
            "unit_cost": 100.0,
            "selling_price": 150.0,
            "min_order_qty": 20,
            "order_multiple": 10,
            "shortfall": 40.0,
        },
        {
            "product_id": 3,
            "sku_code": "CRIT-A",
            "product_name": "Critical A",
            "category": "Healthcare",
            "abc_class": "A",
            "xyz_class": "Y",
            "risk_status": "CRITICAL",
            "days_until_stockout": 5,
            "recommended_order_qty": 50,
            "unit_cost": 100.0,
            "selling_price": 160.0,
            "min_order_qty": 10,
            "order_multiple": 5,
            "shortfall": 25.0,
        },
    ]


def test_planner_budget_zero_and_unlimited() -> None:
    cands = _sample_candidates()

    res0 = plan(cands, 0.0)
    assert res0["approved"] == []
    assert len(res0["deferred"]) == 3
    assert res0["budget_used"] == 0.0
    assert res0["residual_risk"]["critical_deferred_count"] == 2
    assert res0["residual_risk"]["estimated_lost_sales_value"] == 40.0 * 150.0 + 25.0 * 160.0

    res_inf = plan(cands, 10_000_000.0)
    assert len(res_inf["approved"]) == 3
    assert res_inf["deferred"] == []
    assert [i["sku_code"] for i in res_inf["approved"]] == ["CRIT-A", "CRIT-B", "WARN-A"]


def test_planner_partial_respects_moq_and_multiples() -> None:
    cands = _sample_candidates()
    # CRIT-A costs 5000 -> leaves 3500 -> CRIT-B partial floor(3500/100 / 10)*10 = 30 (>= MOQ 20) -> costs 3000 -> leaves 500 -> WARN-A floor(500/50 / 10)*10 = 10 (>= MOQ 10)
    res = plan(cands, 8500.0)
    assert res["budget_used"] <= res["budget"]
    assert res["approved"][0]["sku_code"] == "CRIT-A"
    assert res["approved"][0]["is_partial"] is False
    assert res["approved"][1]["sku_code"] == "CRIT-B"
    assert res["approved"][1]["is_partial"] is True
    assert res["approved"][1]["approved_qty"] == 30
    assert res["approved"][1]["approved_qty"] % 10 == 0
    assert res["approved"][2]["sku_code"] == "WARN-A"
    assert res["approved"][2]["approved_qty"] == 10
    assert plan(cands, 8500.0) == res  # deterministic
