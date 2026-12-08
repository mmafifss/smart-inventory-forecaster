"""[P3-CFG-01] Runtime settings loader (DB app_settings with config/env fallback)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from analytics_engine import config as cfg

DEFAULT_SETTINGS: dict[str, dict[str, Any]] = {
    "currency_code": {
        "value": cfg.CURRENCY_CODE,
        "category": "general",
        "description": "Display currency code (e.g. USD, IDR, EUR)",
    },
    "default_locale": {
        "value": "en",
        "category": "general",
        "description": "Default UI language (en | id)",
    },
    "abc_a_cutoff": {
        "value": cfg.ABC_A_CUTOFF,
        "category": "segmentation",
        "description": "Cumulative revenue share cutoff for Class A",
    },
    "abc_b_cutoff": {
        "value": cfg.ABC_B_CUTOFF,
        "category": "segmentation",
        "description": "Cumulative revenue share cutoff for Class B",
    },
    "xyz_x_max": {
        "value": cfg.XYZ_X_MAX,
        "category": "segmentation",
        "description": "Max CV for Class X (stable demand)",
    },
    "xyz_y_max": {
        "value": cfg.XYZ_Y_MAX,
        "category": "segmentation",
        "description": "Max CV for Class Y (seasonal/variable demand)",
    },
    "class_z_a": {
        "value": cfg.CLASS_Z["A"],
        "category": "inventory",
        "description": "Default service-level Z-score for Class A",
    },
    "class_z_b": {
        "value": cfg.CLASS_Z["B"],
        "category": "inventory",
        "description": "Default service-level Z-score for Class B",
    },
    "class_z_c": {
        "value": cfg.CLASS_Z["C"],
        "category": "inventory",
        "description": "Default service-level Z-score for Class C",
    },
    "review_cycle_days": {
        "value": cfg.REVIEW_CYCLE_DAYS,
        "category": "inventory",
        "description": "Replenishment review cycle in days",
    },
    "enable_censored_correction": {
        "value": cfg.ENABLE_CENSORED_CORRECTION,
        "category": "features",
        "description": "Impute stockout-censored demand days",
    },
    "enable_lt_variability": {
        "value": cfg.ENABLE_LT_VARIABILITY,
        "category": "features",
        "description": "Include supplier lead-time variability in SS",
    },
    "enable_po_table": {
        "value": cfg.ENABLE_PO_TABLE,
        "category": "features",
        "description": "Derive on-order quantity from OPEN POs",
    },
    "order_policy": {
        "value": cfg.ORDER_POLICY,
        "category": "features",
        "description": "Active order sizing policy (COVERAGE | EOQ)",
    },
    "alert_webhook_url": {
        "value": "",
        "category": "general",
        "description": "Optional HTTP webhook URL for new CRITICAL/OVERDUE alerts",
    },
    "scheduler_enabled": {
        "value": False,
        "category": "features",
        "description": "Enable automated scheduled pipeline execution",
    },
    "scheduler_interval_hours": {
        "value": 24,
        "category": "general",
        "description": "Hours between automated pipeline runs (1-168)",
    },
    "scheduler_hour_utc": {
        "value": 2,
        "category": "general",
        "description": "Preferred UTC hour (0-23) for daily runs",
    },
    "expiry_warning_days": {
        "value": 30,
        "category": "inventory",
        "description": "Days before expiry_date to flag batches as EXPIRING_SOON",
    },
    "po_approval_threshold": {
        "value": 0.0,
        "category": "inventory",
        "description": "PO value above which ADMIN approval is required (0 = disabled)",
    },
}


def load_runtime_settings(conn: Connection | Session) -> dict[str, Any]:
    """Return effective settings dict by overlaying app_settings rows onto defaults."""
    resolved: dict[str, Any] = {k: meta["value"] for k, meta in DEFAULT_SETTINGS.items()}
    try:
        rows = conn.execute(text("SELECT setting_key, value_json FROM app_settings")).all()
        for key, val in rows:
            if key in resolved:
                resolved[key] = val
    except Exception:
        # Fallback cleanly if app_settings table does not exist yet
        pass
    return resolved
