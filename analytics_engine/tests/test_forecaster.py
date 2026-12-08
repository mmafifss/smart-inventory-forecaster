"""[TS-01] Unit tests for analytics_engine.forecaster."""

import datetime as dt

import numpy as np
import pandas as pd

from analytics_engine.forecaster import _calc_mape, forecast_sku


def _make_df(values: list[float]) -> pd.DataFrame:
    start = dt.date(2026, 1, 1)
    dates = [start + dt.timedelta(days=i) for i in range(len(values))]
    arr = np.asarray(values, dtype=float)
    return pd.DataFrame(
        {
            "date": dates,
            "qty_raw": arr,
            "qty_capped": arr,
            "is_promo": np.zeros(len(values), dtype=bool),
        }
    )


def test_mape_formula_toy_input() -> None:
    # |10 - 8|/(10+1) = 2/11 ; |0 - 1|/(0+1) = 1/1 -> mean = (2/11 + 1)/2 * 100
    actual = np.array([10.0, 0.0])
    pred = np.array([8.0, 1.0])
    expected = 100.0 * ((2.0 / 11.0 + 1.0) / 2.0)
    assert abs(_calc_mape(actual, pred) - expected) < 1e-9


def test_short_history_triggers_sma28_fallback() -> None:
    df = _make_df([12.0] * 40)
    res = forecast_sku(df)
    assert res.model_used == "SMA28"
    assert res.low_confidence is True
    assert len(res.predicted) == 60
    assert np.all(res.predicted >= 0)
    assert np.all(res.lower <= res.predicted)
    assert np.all(res.predicted <= res.upper)


def test_sparse_series_triggers_croston_sba() -> None:
    # 120 days, only 15 non-zero days in last 90 -> CrostonSBA
    vals = [0.0] * 120
    for i in range(0, 120, 7):
        vals[i] = 10.0
    df = _make_df(vals)
    res = forecast_sku(df)
    assert res.model_used == "CrostonSBA"
    assert res.low_confidence is False
    assert len(res.predicted) == 60
    assert np.all(res.predicted > 0)
    assert np.all(res.lower <= res.predicted)
    assert np.all(res.predicted <= res.upper)


def test_holt_winters_output_shape_and_bounds() -> None:
    rng = np.random.default_rng(42)
    vals = [max(1.0, 20.0 + 5.0 * np.sin(2 * np.pi * i / 7) + rng.normal(0, 1.5)) for i in range(180)]
    df = _make_df(vals)
    res = forecast_sku(df)
    assert res.model_used == "HoltWinters"
    assert len(res.predicted) == 60
    assert np.all(res.predicted >= 0)
    assert np.all(res.lower <= res.predicted)
    assert np.all(res.predicted <= res.upper)
