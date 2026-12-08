"""[P5-AE-01] Promo & Holiday Calendar uplift helper for demand forecasting."""

from __future__ import annotations

import datetime as dt
from dataclasses import replace

import numpy as np
from sqlalchemy import text
from sqlalchemy.engine import Connection

from analytics_engine.forecaster import ForecastResult


def load_promo_events(conn: Connection, start_date: dt.date, end_date: dt.date) -> list[dict]:
    """Load active promo/holiday events overlapping [start_date, end_date]."""
    if conn.execute(text("SELECT to_regclass('public.promo_events')")).scalar_one() is None:
        return []
    rows = conn.execute(
        text(
            """
            SELECT event_id, event_type, scope_type, category_id, product_id,
                   start_date, end_date, uplift_pct
            FROM promo_events
            WHERE is_active = TRUE
              AND end_date >= :start_date
              AND start_date <= :end_date
            """
        ),
        {"start_date": start_date, "end_date": end_date},
    ).mappings().all()
    return [dict(r) for r in rows]


def apply_promo_uplift(
    fc: ForecastResult,
    forecast_dates: list[dt.date],
    product_id: int,
    category_id: int | None,
    events: list[dict],
) -> ForecastResult:
    """Apply bounded promo/holiday multipliers per date to predicted/lower/upper arrays."""
    if not events or not forecast_dates:
        return fc

    matching = [
        ev
        for ev in events
        if ev["scope_type"] == "ALL"
        or (ev["scope_type"] == "CATEGORY" and category_id is not None and ev["category_id"] == category_id)
        or (ev["scope_type"] == "PRODUCT" and ev["product_id"] == product_id)
    ]
    if not matching:
        return fc

    mults = np.ones(len(forecast_dates), dtype=float)
    changed = False
    for idx, fdate in enumerate(forecast_dates):
        day_uplifts = [
            float(ev["uplift_pct"])
            for ev in matching
            if ev["start_date"] <= fdate <= ev["end_date"]
        ]
        if day_uplifts:
            # Pick strongest magnitude uplift/reduction on overlapping events
            best = max(day_uplifts, key=lambda x: abs(x))
            mults[idx] = max(0.0, 1.0 + best / 100.0)
            changed = True

    if not changed:
        return fc

    return replace(
        fc,
        predicted=np.maximum(0.0, fc.predicted * mults),
        lower=np.maximum(0.0, fc.lower * mults),
        upper=np.maximum(0.0, fc.upper * mults),
    )
