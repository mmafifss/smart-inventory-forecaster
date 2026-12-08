"""[AN-01] Time-series preprocessing: daily reindexing and non-zero IQR spike capping."""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from analytics_engine.config import (
    HISTORY_DAYS,
    IQR_MULTIPLIER,
    SEASONAL_SKIP_CAP_SKUS,
)


def preprocess_sku(
    sales_df: pd.DataFrame,
    as_of_date: dt.date,
    sku_code: str = "",
    *,
    history_days: int = HISTORY_DAYS,
    iqr_multiplier: float = IQR_MULTIPLIER,
    skip_cap_skus: set[str] | None = None,
) -> pd.DataFrame:
    """Reindex SKU sales to a continuous daily grid and compute qty_capped for model fitting.

    Parameters
    ----------
    sales_df : pd.DataFrame
        Columns: ``sale_date``, ``quantity_sold``, ``is_promo``. May be empty.
    as_of_date : dt.date
        Global MAX(sale_date) across daily_sales.
    sku_code : str
        Used to check ``SEASONAL_SKIP_CAP_SKUS`` exemption.

    Returns
    -------
    pd.DataFrame with columns: ``date, qty_raw, qty_capped, is_promo``.
    """
    skip_set = SEASONAL_SKIP_CAP_SKUS if skip_cap_skus is None else skip_cap_skus
    window_start = as_of_date - dt.timedelta(days=history_days - 1)

    if sales_df is None or sales_df.empty:
        dates = pd.date_range(start=as_of_date, end=as_of_date, freq="D").date
        return pd.DataFrame(
            {
                "date": dates,
                "qty_raw": np.zeros(len(dates), dtype=float),
                "qty_capped": np.zeros(len(dates), dtype=float),
                "is_promo": np.zeros(len(dates), dtype=bool),
            }
        )

    df = sales_df.copy()
    df["sale_date"] = pd.to_datetime(df["sale_date"]).dt.date
    df = df[(df["sale_date"] >= window_start) & (df["sale_date"] <= as_of_date)]

    if df.empty:
        dates = pd.date_range(start=as_of_date, end=as_of_date, freq="D").date
        return pd.DataFrame(
            {
                "date": dates,
                "qty_raw": np.zeros(len(dates), dtype=float),
                "qty_capped": np.zeros(len(dates), dtype=float),
                "is_promo": np.zeros(len(dates), dtype=bool),
            }
        )

    first_sale = min(df["sale_date"])
    start_date = max(first_sale, window_start)

    full_idx = pd.date_range(start=start_date, end=as_of_date, freq="D")
    daily = (
        df.groupby("sale_date", as_index=True)
        .agg({"quantity_sold": "sum", "is_promo": "max"})
    )
    daily.index = pd.to_datetime(daily.index)
    reindexed = daily.reindex(full_idx)
    reindexed["quantity_sold"] = reindexed["quantity_sold"].fillna(0).astype(float)
    reindexed["is_promo"] = reindexed["is_promo"].map(lambda v: bool(v) if pd.notna(v) else False).astype(bool)

    qty_raw = reindexed["quantity_sold"].to_numpy(dtype=float)
    qty_capped = cap_iqr_series(
        qty_raw,
        sku_code=sku_code,
        iqr_multiplier=iqr_multiplier,
        skip_cap_skus=skip_set,
    )

    return pd.DataFrame(
        {
            "date": full_idx.date,
            "qty_raw": qty_raw,
            "qty_capped": qty_capped,
            "is_promo": reindexed["is_promo"].to_numpy(dtype=bool),
        }
    )


def cap_iqr_series(
    values: np.ndarray,
    sku_code: str = "",
    *,
    iqr_multiplier: float = IQR_MULTIPLIER,
    skip_cap_skus: set[str] | None = None,
) -> np.ndarray:
    """Apply non-zero IQR spike capping to a 1D array of quantities."""
    skip_set = SEASONAL_SKIP_CAP_SKUS if skip_cap_skus is None else skip_cap_skus
    arr = np.asarray(values, dtype=float)
    nonzero = arr[arr > 0]
    if sku_code in skip_set or nonzero.size < 10:
        return arr.copy()
    q1 = float(np.percentile(nonzero, 25))
    q3 = float(np.percentile(nonzero, 75))
    cap = q3 + iqr_multiplier * (q3 - q1)
    return np.minimum(arr, cap)
