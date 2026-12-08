"""[AN-03] Demand forecasting: Holt-Winters, Croston-SBA, and SMA28 fallback."""

from __future__ import annotations

from dataclasses import dataclass
import warnings

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from analytics_engine.config import (
    CI_Z_80,
    CROSTON_ALPHA,
    FORECAST_HORIZON_DAYS,
    HOLDOUT_DAYS,
    MIN_HISTORY_DAYS,
    SEASONAL_PERIODS,
    SPARSE_MIN_NONZERO_DAYS,
    STATS_WINDOW_DAYS,
)


@dataclass(frozen=True)
class ForecastResult:
    predicted: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    model_used: str
    mape: float
    wape: float
    baseline_mape: float
    low_confidence: bool


def _calc_mape(actual: np.ndarray, forecast: np.ndarray) -> float:
    actual = np.asarray(actual, dtype=float)
    forecast = np.asarray(forecast, dtype=float)
    return float(100.0 * np.mean(np.abs(actual - forecast) / (actual + 1.0)))


def _calc_wape(actual: np.ndarray, forecast: np.ndarray) -> float:
    actual = np.asarray(actual, dtype=float)
    forecast = np.asarray(forecast, dtype=float)
    denom = max(float(np.sum(actual)), 1.0)
    return float(100.0 * np.sum(np.abs(actual - forecast)) / denom)


def _naive_seasonal_mape(
    qty_actual: np.ndarray,
    holdout: int,
    period: int = SEASONAL_PERIODS,
    uncensored_mask: np.ndarray | None = None,
) -> float:
    actual = qty_actual[-holdout:]
    n = len(qty_actual)
    preds = np.empty(holdout, dtype=float)
    for i in range(holdout):
        target_idx = n - holdout + i
        src_idx = target_idx - period
        preds[i] = qty_actual[src_idx] if src_idx >= 0 else float(np.mean(qty_actual[: max(n - holdout, 1)]))
    if uncensored_mask is not None:
        actual = actual[uncensored_mask]
        preds = preds[uncensored_mask]
    if actual.size == 0:
        return 0.0
    return _calc_mape(actual, preds)


def _croston_sba(series: np.ndarray, horizon: int, alpha: float = CROSTON_ALPHA) -> np.ndarray:
    """Syntetos-Boylan Approximation (SBA) for intermittent demand."""
    arr = np.asarray(series, dtype=float)
    nz_indices = np.flatnonzero(arr > 0)
    if nz_indices.size == 0:
        return np.zeros(horizon, dtype=float)

    first_idx = int(nz_indices[0])
    z = float(arr[first_idx])
    p = float(first_idx + 1)
    q = 1

    for val in arr[first_idx + 1 :]:
        if val > 0:
            z = alpha * float(val) + (1.0 - alpha) * z
            p = alpha * float(q) + (1.0 - alpha) * p
            q = 1
        else:
            q += 1

    rate = (1.0 - alpha / 2.0) * (z / max(p, 1.0))
    return np.full(horizon, max(0.0, rate), dtype=float)


def _sma28(series: np.ndarray, horizon: int) -> np.ndarray:
    arr = np.asarray(series, dtype=float)
    tail = arr[-28:] if arr.size >= 28 else arr
    mean_val = float(np.mean(tail)) if tail.size > 0 else 0.0
    return np.full(horizon, max(0.0, mean_val), dtype=float)


def _fit_holt_winters(
    series: np.ndarray, horizon: int
) -> tuple[np.ndarray, np.ndarray, float]:
    """Fit additive damped-trend Holt-Winters and return (forecast, residuals, alpha)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = ExponentialSmoothing(
            series,
            trend="add",
            damped_trend=True,
            seasonal="add",
            seasonal_periods=SEASONAL_PERIODS,
            initialization_method="estimated",
        )
        fit_res = model.fit(optimized=True)
        preds = np.asarray(fit_res.forecast(horizon), dtype=float)
        resid = np.asarray(fit_res.resid, dtype=float)
        alpha = float(fit_res.params.get("smoothing_level", 0.2))

    if not np.all(np.isfinite(preds)):
        raise ValueError("Non-finite Holt-Winters forecast")
    return preds, resid, alpha


def _select_model_name(qty_raw: np.ndarray) -> tuple[str, bool]:
    if len(qty_raw) < MIN_HISTORY_DAYS:
        return "SMA28", True
    recent = qty_raw[-STATS_WINDOW_DAYS:]
    nonzero_days = int(np.sum(recent > 0))
    if nonzero_days < SPARSE_MIN_NONZERO_DAYS:
        return "CrostonSBA", False
    return "HoltWinters", False


def _predict_with_model(
    qty_raw: np.ndarray, qty_capped: np.ndarray, model_name: str, horizon: int
) -> tuple[np.ndarray, str, bool, np.ndarray | None, float]:
    """Run selected model; fall back to SMA28 on Holt-Winters failure."""
    if model_name == "SMA28":
        return _sma28(qty_raw, horizon), "SMA28", True, None, 0.0
    if model_name == "CrostonSBA":
        return _croston_sba(qty_raw, horizon), "CrostonSBA", False, None, 0.0

    try:
        preds, resid, alpha = _fit_holt_winters(qty_capped, horizon)
        return preds, "HoltWinters", False, resid, alpha
    except Exception:
        return _sma28(qty_raw, horizon), "SMA28", True, None, 0.0


def forecast_sku(
    df: pd.DataFrame,
    horizon: int = FORECAST_HORIZON_DAYS,
    holdout: int = HOLDOUT_DAYS,
) -> ForecastResult:
    """Forecast SKU demand for ``horizon`` days with 14-day holdout validation."""
    qty_col = "qty_adjusted" if "qty_adjusted" in df.columns else "qty_raw"
    qty_raw = df[qty_col].to_numpy(dtype=float)
    qty_capped = df["qty_capped"].to_numpy(dtype=float)
    censored_arr = (
        df["censored"].to_numpy(dtype=bool)
        if "censored" in df.columns
        else np.zeros(len(qty_raw), dtype=bool)
    )

    chosen_model, low_conf = _select_model_name(qty_raw)

    # Holdout validation (exclude censored days from MAPE/WAPE/baseline_mape)
    if len(qty_raw) > holdout + 7:
        train_raw = qty_raw[:-holdout]
        train_capped = qty_capped[:-holdout]
        val_actual = qty_raw[-holdout:]
        val_uncens = ~censored_arr[-holdout:]
        val_preds, _, _, _, _ = _predict_with_model(
            train_raw, train_capped, chosen_model, holdout
        )
        val_preds = np.maximum(0.0, val_preds)
        if np.any(val_uncens):
            mape = _calc_mape(val_actual[val_uncens], val_preds[val_uncens])
            wape = _calc_wape(val_actual[val_uncens], val_preds[val_uncens])
            baseline_mape = _naive_seasonal_mape(qty_raw, holdout, uncensored_mask=val_uncens)
        else:
            mape = 0.0
            wape = 0.0
            baseline_mape = 0.0
    else:
        mape = 0.0
        wape = 0.0
        baseline_mape = 0.0

    # Final refit on full series
    preds, final_model, fallback_low_conf, resid, alpha = _predict_with_model(
        qty_raw, qty_capped, chosen_model, horizon
    )
    low_conf = low_conf or fallback_low_conf
    preds = np.maximum(0.0, preds)

    # 80% prediction interval
    if final_model == "HoltWinters" and resid is not None and resid.size > 1:
        sigma_res = float(np.std(resid, ddof=1))
        h_idx = np.arange(1, horizon + 1, dtype=float)
        half = CI_Z_80 * sigma_res * np.sqrt(1.0 + (h_idx - 1.0) * (alpha ** 2))
    else:
        recent_90 = qty_raw[-STATS_WINDOW_DAYS:]
        sigma_daily = float(np.std(recent_90, ddof=1)) if recent_90.size > 1 else 0.0
        half = np.full(horizon, CI_Z_80 * sigma_daily, dtype=float)

    lower = np.maximum(0.0, preds - half)
    upper = np.maximum(preds, preds + half)

    return ForecastResult(
        predicted=preds,
        lower=lower,
        upper=upper,
        model_used=final_model,
        mape=round(min(9999.99, mape), 2),
        wape=round(min(9999.99, wape), 2),
        baseline_mape=round(min(9999.99, baseline_mape), 2),
        low_confidence=low_conf,
    )
