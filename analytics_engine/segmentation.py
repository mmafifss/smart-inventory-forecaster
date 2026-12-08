"""[AN-02] ABC-XYZ segmentation functions."""

from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd

from analytics_engine.config import (
    ABC_A_CUTOFF,
    ABC_B_CUTOFF,
    XYZ_X_MAX,
    XYZ_Y_MAX,
)


def classify_abc(
    revenues: pd.DataFrame,
    *,
    a_cutoff: float = ABC_A_CUTOFF,
    b_cutoff: float = ABC_B_CUTOFF,
) -> pd.DataFrame:
    """Classify SKUs into ABC classes using cumulative revenue share before each SKU.

    Expects columns: ``sku_code``, ``total_revenue_90d`` (plus optional passthrough cols).
    Returns a DataFrame with ``abc_class`` added, preserving input index/order.
    """
    if revenues.empty:
        out = revenues.copy()
        out["abc_class"] = pd.Series(dtype="object")
        return out

    df = revenues.copy()
    df["total_revenue_90d"] = df["total_revenue_90d"].astype(float)
    total_rev = float(df["total_revenue_90d"].sum())

    if total_rev <= 0.0:
        df["abc_class"] = "C"
        return df

    # Sort descending by revenue, ties broken by sku_code ascending
    ordered = df.sort_values(
        by=["total_revenue_90d", "sku_code"],
        ascending=[False, True],
        kind="mergesort",
    ).copy()

    cum_before = (
        ordered["total_revenue_90d"].cumsum().shift(1, fill_value=0.0) / total_rev
    )

    abc = np.where(
        ordered["total_revenue_90d"] <= 0.0,
        "C",
        np.where(
            cum_before < a_cutoff,
            "A",
            np.where(cum_before < b_cutoff, "B", "C"),
        ),
    )
    ordered["abc_class"] = abc

    # Restore original index order
    return ordered.reindex(df.index)


def classify_xyz_single(
    quantities: Sequence[float],
    *,
    x_max: float = XYZ_X_MAX,
    y_max: float = XYZ_Y_MAX,
) -> tuple[float | None, float, float, str]:
    """Compute (cv_score, avg_daily_demand, demand_std_dev, xyz_class) for a 90d raw series.

    Zero days must be included in ``quantities``.
    """
    arr = np.asarray(quantities, dtype=float)
    if arr.size == 0:
        return None, 0.0, 0.0, "Z"

    mu = float(np.mean(arr))
    sigma = float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0

    if mu <= 0.0:
        return None, 0.0, sigma, "Z"

    cv = sigma / mu
    if cv <= x_max:
        xyz = "X"
    elif cv <= y_max:
        xyz = "Y"
    else:
        xyz = "Z"

    return cv, mu, sigma, xyz


def segment_skus(
    sku_stats: pd.DataFrame,
    *,
    a_cutoff: float = ABC_A_CUTOFF,
    b_cutoff: float = ABC_B_CUTOFF,
    x_max: float = XYZ_X_MAX,
    y_max: float = XYZ_Y_MAX,
) -> pd.DataFrame:
    """Run full ABC-XYZ segmentation.

    Expects columns: ``sku_code``, ``total_revenue_90d``, ``quantities_90d`` (sequence of floats).
    Returns DataFrame with ``abc_class``, ``xyz_class``, ``cv_score``,
    ``avg_daily_demand``, ``demand_std_dev`` added.
    """
    df = classify_abc(sku_stats, a_cutoff=a_cutoff, b_cutoff=b_cutoff)
    xyz_rows = [classify_xyz_single(q, x_max=x_max, y_max=y_max) for q in df["quantities_90d"]]
    df["cv_score"] = [r[0] for r in xyz_rows]
    df["avg_daily_demand"] = [r[1] for r in xyz_rows]
    df["demand_std_dev"] = [r[2] for r in xyz_rows]
    df["xyz_class"] = [r[3] for r in xyz_rows]
    return df
