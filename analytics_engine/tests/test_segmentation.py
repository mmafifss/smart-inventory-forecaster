"""[TS-01] Unit tests for analytics_engine.segmentation."""

import numpy as np
import pandas as pd

from analytics_engine.segmentation import classify_abc, classify_xyz_single


def test_abc_boundary_crossing_80_is_still_a() -> None:
    df = pd.DataFrame(
        [
            {"sku_code": "S1", "total_revenue_90d": 50.0},
            {"sku_code": "S2", "total_revenue_90d": 35.0},  # cum_before=0.50 (<0.80), cum_after=0.85 -> still A
            {"sku_code": "S3", "total_revenue_90d": 12.0},  # cum_before=0.85 -> B
            {"sku_code": "S4", "total_revenue_90d": 3.0},   # cum_before=0.97 -> C
            {"sku_code": "S5", "total_revenue_90d": 0.0},   # zero revenue -> C
        ]
    )
    out = classify_abc(df).set_index("sku_code")
    assert out.loc["S1", "abc_class"] == "A"
    assert out.loc["S2", "abc_class"] == "A"
    assert out.loc["S3", "abc_class"] == "B"
    assert out.loc["S4", "abc_class"] == "C"
    assert out.loc["S5", "abc_class"] == "C"


def test_abc_all_zero_revenue() -> None:
    df = pd.DataFrame(
        [
            {"sku_code": "S1", "total_revenue_90d": 0.0},
            {"sku_code": "S2", "total_revenue_90d": 0.0},
        ]
    )
    out = classify_abc(df)
    assert list(out["abc_class"]) == ["C", "C"]


def test_xyz_boundaries_and_zero_mean() -> None:
    cv0, mu0, _, cls0 = classify_xyz_single([0.0] * 90)
    assert cv0 is None
    assert mu0 == 0.0
    assert cls0 == "Z"

    # Construct exact CV = 0.5 (std(ddof=1) / mean == 0.5)
    # Two values [a, b]: mean = (a+b)/2, std(ddof=1) = |a-b|/sqrt(2)
    # Wait: for 2 elements, std(ddof=1) = |b-a|/sqrt(2). If mean=10, we need std=5 -> |b-a|=5*sqrt(2)
    a = 10.0 - 2.5 * np.sqrt(2)
    b = 10.0 + 2.5 * np.sqrt(2)
    cv_x, _, _, cls_x = classify_xyz_single([a, b])
    assert abs(cv_x - 0.5) < 1e-9
    assert cls_x == "X"

    # Exact CV = 1.0 -> Y
    a2 = 10.0 - 5.0 * np.sqrt(2)
    b2 = 10.0 + 5.0 * np.sqrt(2)
    cv_y, _, _, cls_y = classify_xyz_single([a2, b2])
    assert abs(cv_y - 1.0) < 1e-9
    assert cls_y == "Y"

    # CV > 1.0 -> Z
    cv_z, _, _, cls_z = classify_xyz_single([0.0] * 8 + [10.0, 20.0])
    assert cv_z > 1.0
    assert cls_z == "Z"
