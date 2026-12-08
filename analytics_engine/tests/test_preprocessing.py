"""[TS-01] Unit tests for analytics_engine.preprocessing."""

import datetime as dt

import pandas as pd

from analytics_engine.preprocessing import compute_sku_data_quality, preprocess_sku


def test_continuous_dates_and_missing_zeros() -> None:
    as_of = dt.date(2026, 12, 7)
    df = pd.DataFrame(
        [
            {"sale_date": dt.date(2026, 12, 1), "quantity_sold": 10, "is_promo": False},
            {"sale_date": dt.date(2026, 12, 4), "quantity_sold": 12, "is_promo": True},
            {"sale_date": dt.date(2026, 12, 7), "quantity_sold": 8, "is_promo": False},
        ]
    )
    out = preprocess_sku(df, as_of_date=as_of, sku_code="TEST-1")
    assert len(out) == 7
    assert list(out["qty_raw"]) == [10.0, 0.0, 0.0, 12.0, 0.0, 0.0, 8.0]
    assert list(out["is_promo"]) == [False, False, False, True, False, False, False]


def test_iqr_on_nonzero_days_only_does_not_flatten_intermittent() -> None:
    as_of = dt.date(2026, 12, 7)
    # 80 zero days + 15 non-zero days (14 around 10, 1 extreme spike at 500)
    rows = []
    for i in range(15):
        val = 500 if i == 14 else 10 + (i % 3)
        rows.append({"sale_date": as_of - dt.timedelta(days=i * 5), "quantity_sold": val, "is_promo": False})
    df = pd.DataFrame(rows)
    out = preprocess_sku(df, as_of_date=as_of, sku_code="INT-1")
    # Non-zero days are NOT flattened to 0, and the 500 spike IS capped
    assert (out["qty_capped"] > 0).sum() == 15
    assert out["qty_capped"].max() < 500.0
    assert out["qty_raw"].max() == 500.0


def test_skip_cap_rules() -> None:
    as_of = dt.date(2026, 12, 7)
    # Fewer than 10 non-zero days -> skip capping
    rows_few = [
        {"sale_date": as_of - dt.timedelta(days=i), "quantity_sold": 100 if i == 0 else 5, "is_promo": False}
        for i in range(9)
    ]
    out_few = preprocess_sku(pd.DataFrame(rows_few), as_of_date=as_of, sku_code="FEW-1")
    assert list(out_few["qty_capped"]) == list(out_few["qty_raw"])

    # Exempt SKU -> skip capping even with >= 10 non-zero days
    rows_many = [
        {"sale_date": as_of - dt.timedelta(days=i), "quantity_sold": 500 if i == 0 else 10, "is_promo": False}
        for i in range(20)
    ]
    out_exempt = preprocess_sku(
        pd.DataFrame(rows_many),
        as_of_date=as_of,
        sku_code="EXEMPT-1",
        skip_cap_skus={"EXEMPT-1"},
    )
    assert list(out_exempt["qty_capped"]) == list(out_exempt["qty_raw"])


def test_closure_dates_masking_and_data_quality() -> None:
    as_of = dt.date(2026, 12, 7)
    df = pd.DataFrame(
        [
            {"sale_date": dt.date(2026, 12, 1), "quantity_sold": 10, "is_promo": False},
            {"sale_date": dt.date(2026, 12, 2), "quantity_sold": 12, "is_promo": False},
            {"sale_date": dt.date(2026, 12, 7), "quantity_sold": 14, "is_promo": False},
        ]
    )
    closed = {dt.date(2026, 12, 4)}
    out = preprocess_sku(df, as_of_date=as_of, sku_code="CLS-1", closure_dates=closed)
    row_closed = out[out["date"] == dt.date(2026, 12, 4)].iloc[0]
    assert bool(row_closed["is_closure"]) is True
    assert float(row_closed["qty_raw"]) == 0.0
    assert float(row_closed["qty_capped"]) == 12.0  # median of [10, 12, 14]

    dq = compute_sku_data_quality(
        out,
        unit_cost=0.0,
        selling_price=10.0,
        data_status="DRAFT",
        snapshots_count=0,
        as_of_date=as_of,
    )
    assert dq["tier"] == "INSUFFICIENT"
    assert "DRAFT_SKU" in dq["flags"]
    assert "SHORT_HISTORY" in dq["flags"]
    assert "PRICE_MARGIN_ANOMALY" in dq["flags"]
