"""[P2-AN-01] Stockout-censored demand correction."""

from __future__ import annotations

from dataclasses import dataclass
import datetime as dt

import numpy as np
import pandas as pd

from analytics_engine.config import (
    CENSOR_LONG_RUN_DAYS,
    CENSOR_LOW_CONF_PCT,
    CENSOR_MIN_ANY_OBS,
    CENSOR_MIN_WEEKDAY_OBS,
    CENSOR_REF_WINDOW_DAYS,
    PROMO_UPLIFT_MIN_OBS,
    STATS_WINDOW_DAYS,
)


@dataclass(frozen=True)
class CensorSummary:
    censored_days_90d: int
    censored_pct_90d: float
    lost_units_90d: float
    lost_revenue_90d: float
    demand_corrected: bool
    long_stockout: bool
    low_confidence: bool


def correct_censored(
    df: pd.DataFrame,
    snapshots: pd.DataFrame | None,
) -> pd.DataFrame:
    """Impute stockout-censored days (end_stock == 0) using uncensored weekday medians.

    Parameters
    ----------
    df : pd.DataFrame
        Output of ``preprocess_sku`` with columns ``date, qty_raw, qty_capped, is_promo``.
    snapshots : pd.DataFrame | None
        Columns ``snapshot_date, end_stock``. Days without a snapshot are treated as uncensored.

    Returns
    -------
    pd.DataFrame copy with ``qty_adjusted``, ``censored``, and ``end_stock`` columns.
    """
    out = df.copy()
    if out.empty:
        out["qty_adjusted"] = pd.Series(dtype=float)
        out["censored"] = pd.Series(dtype=bool)
        out["end_stock"] = pd.Series(dtype=float)
        return out

    if snapshots is None or snapshots.empty:
        out["qty_adjusted"] = out["qty_raw"].astype(float)
        out["censored"] = False
        out["end_stock"] = np.nan
        return out

    snap = snapshots.copy()
    snap["snapshot_date"] = pd.to_datetime(snap["snapshot_date"]).dt.date
    snap_map = dict(zip(snap["snapshot_date"], snap["end_stock"]))

    dates = list(out["date"])
    qty_raw = out["qty_raw"].to_numpy(dtype=float)
    is_promo = out["is_promo"].to_numpy(dtype=bool)
    end_stock = np.array(
        [float(snap_map[d]) if d in snap_map else np.nan for d in dates],
        dtype=float,
    )
    censored = np.array([not np.isnan(s) and s == 0.0 for s in end_stock], dtype=bool)
    weekdays = np.array([d.weekday() for d in dates], dtype=int)

    uncensored_mask = ~censored
    all_uncensored_vals = qty_raw[uncensored_mask]

    # Promo uplift ratio across uncensored days
    promo_uncens = qty_raw[uncensored_mask & is_promo]
    nonpromo_uncens = qty_raw[uncensored_mask & (~is_promo)]
    if promo_uncens.size >= PROMO_UPLIFT_MIN_OBS and nonpromo_uncens.size > 0:
        med_non = float(np.median(nonpromo_uncens))
        promo_ratio = max(1.0, float(np.median(promo_uncens)) / med_non) if med_non > 0 else 1.0
    else:
        promo_ratio = 1.0

    qty_adjusted = qty_raw.copy()
    n = len(dates)
    for i in range(n):
        if not censored[i]:
            continue
        win_start = max(0, i - CENSOR_REF_WINDOW_DAYS)
        ref_slice = slice(win_start, i)
        ref_uncens = uncensored_mask[ref_slice]
        ref_vals = qty_raw[ref_slice][ref_uncens]
        ref_wd = weekdays[ref_slice][ref_uncens]

        same_wd_vals = ref_vals[ref_wd == weekdays[i]]
        if same_wd_vals.size >= CENSOR_MIN_WEEKDAY_OBS:
            imputed = float(np.median(same_wd_vals))
        elif ref_vals.size >= CENSOR_MIN_ANY_OBS:
            imputed = float(np.median(ref_vals))
        elif all_uncensored_vals.size >= CENSOR_MIN_ANY_OBS:
            imputed = float(np.median(all_uncensored_vals))
        else:
            imputed = qty_raw[i]

        if is_promo[i] and promo_ratio > 1.0:
            imputed *= promo_ratio

        qty_adjusted[i] = max(qty_raw[i], round(imputed, 2))

    out["qty_adjusted"] = qty_adjusted
    out["censored"] = censored
    out["end_stock"] = end_stock
    return out


def summarize_censoring(
    df_adj: pd.DataFrame,
    selling_price: float,
    as_of_date: dt.date,
) -> CensorSummary:
    """Compute 90-day censoring metrics and long_stockout / low_confidence flags."""
    if df_adj.empty:
        return CensorSummary(0, 0.0, 0.0, 0.0, False, False, False)

    # Check longest consecutive censored run across the series
    max_run = 0
    cur_run = 0
    for c in df_adj["censored"].to_numpy(dtype=bool):
        if c:
            cur_run += 1
            if cur_run > max_run:
                max_run = cur_run
        else:
            cur_run = 0

    cutoff_90 = as_of_date - dt.timedelta(days=STATS_WINDOW_DAYS - 1)
    recent = df_adj[df_adj["date"] >= cutoff_90]
    n_90 = max(1, len(recent))
    censored_days = int(recent["censored"].sum()) if not recent.empty else 0
    censored_pct = round((censored_days / n_90) * 100.0, 2)
    lost_units = round(
        float((recent["qty_adjusted"] - recent["qty_raw"]).sum()) if not recent.empty else 0.0,
        2,
    )
    lost_rev = round(lost_units * float(selling_price), 2)

    return CensorSummary(
        censored_days_90d=censored_days,
        censored_pct_90d=censored_pct,
        lost_units_90d=lost_units,
        lost_revenue_90d=lost_rev,
        demand_corrected=lost_units > 0.0,
        long_stockout=max_run > CENSOR_LONG_RUN_DAYS,
        low_confidence=censored_pct > CENSOR_LOW_CONF_PCT,
    )
