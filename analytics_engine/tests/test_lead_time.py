"""[P2-AN-02] Golden & acceptance tests for lead-time variability."""

from __future__ import annotations

from sqlalchemy import create_engine, text

from analytics_engine.config import DATABASE_URL
from analytics_engine.inventory_math import lead_time_stats, safety_stock
from analytics_engine.run_pipeline import run_pipeline


def test_safety_stock_lt_var_golden() -> None:
    # Z=1.65, L=10, sigma_d=4, d_bar=20, sigma_L=2 -> sqrt(10*16 + 400*4) = 41.95 -> SS = 70
    assert safety_stock(1.65, 4.0, 10, d_bar=20.0, sigma_l=2.0) == 70
    # sigma_l=0 reduces identically to Phase 1
    assert safety_stock(1.96, 5.0, 9, d_bar=20.0, sigma_l=0.0) == 30


def test_lead_time_shrinkage_golden() -> None:
    # n=4, K=4 -> w=0.5; L_emp=12, L0=10 -> L_eff=11; s_L=3, L0=10 -> sigma_L = 0.5*3 + 0.5*1.5 = 2.25
    # Values [9, 9, 15, 15] have mean=12, sample std(ddof=1)=sqrt((9+9+9+9)/3)=sqrt(12)?
    # Better: [9, 11, 13, 15] -> mean=12; [9, 10, 14, 15] -> std=sqrt((9+4+4+9)/3)=2.9439
    # Exact sample std = 3.0 with mean = 12: [9, 12, 12, 15] -> sum((x-12)^2) = 9+0+0+9=18 -> 18/3=6 -> sqrt(6)
    # Exact: [12 - 3*sqrt(2)/?, ...] or [9, 9, 15, 15] -> std = sqrt(36/3) = sqrt(12);
    # [12-s, 12-s, 12+s, 12+s] has var = 4*s^2/3 -> s = 3*sqrt(3)/2 -> for integer obs: [9, 11, 13, 15]?
    # With [8, 12, 12, 16]: (16+0+0+16)/3 = 32/3. With [9, 12, 15]: (9+0+9)/2 = 9 -> std=3! (n=3).
    # For n=4 exact std=3: use [9, 10, 14, 15] or test with exact obs [12-2.598...].
    # Let's test exact formula on integer [9, 9, 15, 15] and also check n=4 with exact floats [9, 9, 15, 15] vs [12-3*sqrt(3)/2 ...]:
    obs = [12.0 - 1.5 * (3 ** 0.5), 12.0 - 1.5 * (3 ** 0.5), 12.0 + 1.5 * (3 ** 0.5), 12.0 + 1.5 * (3 ** 0.5)]
    st = lead_time_stats(obs, l0=10, k=4, cv_prior=0.15)
    assert abs(st.l_eff - 11.0) < 1e-3
    assert abs(st.sigma_l - 2.25) < 1e-3
    assert st.l_days == 11
    assert st.obs == 4


def test_lead_time_variability_acceptance_in_db() -> None:
    """After pipeline run, LT_VAR >= BASIC for all SKUs and high-sigma_L SKUs have strictly higher SS."""
    run_pipeline(enable_lt_var=True)
    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT p.sku_code, p.lead_time_days, ia.abc_class, ia.demand_std_dev,
                       ia.demand_lead_time, ia.lead_time_mean, ia.lead_time_std,
                       ia.safety_stock, ia.ss_method
                FROM products p
                JOIN inventory_analytics ia ON ia.product_id = p.product_id
                WHERE p.is_active = TRUE
                """
            )
        ).mappings().all()

    assert len(rows) == 30
    assert all(r["ss_method"] == "LT_VAR" for r in rows)

    high_var_strict = 0
    late_higher_mean = 0
    z_map = {"A": 1.96, "B": 1.65, "C": 1.28}
    for r in rows:
        z = z_map[r["abc_class"]]
        l_eff = float(r["lead_time_mean"])
        l_days = max(1, min(45, int(-(-l_eff // 1))))  # ceil
        d_bar = float(r["demand_lead_time"]) / l_days
        ss_basic = safety_stock(z, float(r["demand_std_dev"]), l_eff, d_bar=d_bar, sigma_l=0.0)
        assert int(r["safety_stock"]) >= ss_basic
        if float(r["lead_time_std"]) >= 0.4 * int(r["lead_time_days"]):
            assert int(r["safety_stock"]) > ss_basic
            high_var_strict += 1
        if float(r["lead_time_mean"]) > int(r["lead_time_days"]) * 1.1:
            late_higher_mean += 1

    assert high_var_strict >= 1
    assert late_higher_mean >= 1
