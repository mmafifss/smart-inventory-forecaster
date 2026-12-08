"""[P3-CFG-01] Dynamic application & engine settings endpoints."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from analytics_engine.settings_loader import DEFAULT_SETTINGS
from backend.audit import record_audit
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.schemas import SettingItemOut, SettingsUpdateRequest, SettingsUpdateResponse

router = APIRouter(prefix="/api/settings", tags=["settings"])

ALLOWED_CURRENCIES = {"USD", "IDR", "EUR", "GBP", "SGD", "JPY"}
ALLOWED_LOCALES = {"en", "id"}
ALLOWED_POLICIES = {"COVERAGE", "EOQ"}


def _fetch_all_settings(db: Session) -> list[SettingItemOut]:
    rows = db.execute(
        text(
            """
            SELECT setting_key, value_json, category, description, updated_at
            FROM app_settings
            ORDER BY category, setting_key
            """
        )
    ).mappings().all()
    return [
        SettingItemOut(
            setting_key=str(r["setting_key"]),
            value=r["value_json"],
            category=str(r["category"]),
            description=r["description"],
            updated_at=r["updated_at"],
        )
        for r in rows
    ]


@router.get("", response_model=list[SettingItemOut])
def get_settings(
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[SettingItemOut]:
    return _fetch_all_settings(db)


@router.put("", response_model=SettingsUpdateResponse)
def update_settings(
    payload: SettingsUpdateRequest,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("ADMIN")),
) -> SettingsUpdateResponse:
    incoming = payload.settings
    if not incoming:
        raise HTTPException(status_code=422, detail="settings payload cannot be empty")

    unknown = [k for k in incoming if k not in DEFAULT_SETTINGS]
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown setting key(s): {', '.join(unknown)}")

    current_rows = _fetch_all_settings(db)
    merged: dict[str, Any] = {item.setting_key: item.value for item in current_rows}
    for k, meta in DEFAULT_SETTINGS.items():
        merged.setdefault(k, meta["value"])

    normalized: dict[str, Any] = {}
    for k, raw_val in incoming.items():
        if k == "currency_code":
            val = str(raw_val).strip().upper()
            if val not in ALLOWED_CURRENCIES:
                raise HTTPException(status_code=422, detail=f"Invalid currency_code: {val}")
            normalized[k] = val
        elif k == "default_locale":
            val = str(raw_val).strip().lower()
            if val not in ALLOWED_LOCALES:
                raise HTTPException(status_code=422, detail=f"Invalid default_locale: {val}")
            normalized[k] = val
        elif k == "order_policy":
            val = str(raw_val).strip().upper()
            if val not in ALLOWED_POLICIES:
                raise HTTPException(status_code=422, detail=f"Invalid order_policy: {val}")
            normalized[k] = val
        elif k == "alert_webhook_url":
            val = str(raw_val or "").strip()
            if val and not (val.startswith("http://") or val.startswith("https://")):
                raise HTTPException(status_code=422, detail="alert_webhook_url must start with http:// or https://")
            normalized[k] = val
        elif k in ("enable_censored_correction", "enable_lt_variability", "enable_po_table", "scheduler_enabled"):
            if not isinstance(raw_val, bool):
                raise HTTPException(status_code=422, detail=f"{k} must be a boolean")
            normalized[k] = raw_val
        elif k == "scheduler_interval_hours":
            if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)) or int(raw_val) != float(raw_val):
                raise HTTPException(status_code=422, detail="scheduler_interval_hours must be an integer")
            iv = int(raw_val)
            if not (1 <= iv <= 168):
                raise HTTPException(status_code=422, detail="scheduler_interval_hours must be between 1 and 168")
            normalized[k] = iv
        elif k == "scheduler_hour_utc":
            if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)) or int(raw_val) != float(raw_val):
                raise HTTPException(status_code=422, detail="scheduler_hour_utc must be an integer")
            iv = int(raw_val)
            if not (0 <= iv <= 23):
                raise HTTPException(status_code=422, detail="scheduler_hour_utc must be between 0 and 23")
            normalized[k] = iv
        elif k == "expiry_warning_days":
            if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)) or int(raw_val) != float(raw_val):
                raise HTTPException(status_code=422, detail="expiry_warning_days must be an integer")
            iv = int(raw_val)
            if not (1 <= iv <= 365):
                raise HTTPException(status_code=422, detail="expiry_warning_days must be between 1 and 365")
            normalized[k] = iv
        elif k == "po_approval_threshold":
            if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
                raise HTTPException(status_code=422, detail="po_approval_threshold must be numeric")
            fv = float(raw_val)
            if fv < 0.0:
                raise HTTPException(status_code=422, detail="po_approval_threshold must be >= 0")
            normalized[k] = round(fv, 2)
        elif k == "review_cycle_days":
            if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)) or int(raw_val) != float(raw_val):
                raise HTTPException(status_code=422, detail="review_cycle_days must be an integer")
            iv = int(raw_val)
            if not (1 <= iv <= 30):
                raise HTTPException(status_code=422, detail="review_cycle_days must be between 1 and 30")
            normalized[k] = iv
        elif k in ("class_z_a", "class_z_b", "class_z_c"):
            if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
                raise HTTPException(status_code=422, detail=f"{k} must be numeric")
            fv = float(raw_val)
            if not (0.0 <= fv <= 3.5):
                raise HTTPException(status_code=422, detail=f"{k} must be between 0.0 and 3.5")
            normalized[k] = round(fv, 4)
        elif k in ("abc_a_cutoff", "abc_b_cutoff", "xyz_x_max", "xyz_y_max"):
            if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
                raise HTTPException(status_code=422, detail=f"{k} must be numeric")
            normalized[k] = round(float(raw_val), 4)

    merged.update(normalized)

    abc_a = float(merged["abc_a_cutoff"])
    abc_b = float(merged["abc_b_cutoff"])
    if not (0.0 < abc_a < abc_b < 1.0):
        raise HTTPException(status_code=422, detail="Must satisfy 0 < abc_a_cutoff < abc_b_cutoff < 1")

    xyz_x = float(merged["xyz_x_max"])
    xyz_y = float(merged["xyz_y_max"])
    if not (0.0 < xyz_x < xyz_y):
        raise HTTPException(status_code=422, detail="Must satisfy 0 < xyz_x_max < xyz_y_max")

    stale = any(
        DEFAULT_SETTINGS[k]["category"] in ("segmentation", "inventory", "features")
        for k in normalized
    )

    for k, val in normalized.items():
        meta = DEFAULT_SETTINGS[k]
        db.execute(
            text(
                """
                INSERT INTO app_settings (setting_key, value_json, category, description, updated_at)
                VALUES (:k, CAST(:v AS JSONB), :cat, :desc, CURRENT_TIMESTAMP)
                ON CONFLICT (setting_key) DO UPDATE SET
                    value_json = EXCLUDED.value_json,
                    updated_at = CURRENT_TIMESTAMP
                """
            ),
            {
                "k": k,
                "v": json.dumps(val),
                "cat": meta["category"],
                "desc": meta["description"],
            },
        )
    record_audit(db, actor, "SETTINGS_UPDATE", "SETTINGS", "app_settings", {"keys": list(incoming.keys())})
    db.commit()

    return SettingsUpdateResponse(settings=_fetch_all_settings(db), analytics_stale=stale)


@router.post("/reset", response_model=SettingsUpdateResponse)
def reset_settings(
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("ADMIN")),
) -> SettingsUpdateResponse:
    for k, meta in DEFAULT_SETTINGS.items():
        db.execute(
            text(
                """
                INSERT INTO app_settings (setting_key, value_json, category, description, updated_at)
                VALUES (:k, CAST(:v AS JSONB), :cat, :desc, CURRENT_TIMESTAMP)
                ON CONFLICT (setting_key) DO UPDATE SET
                    value_json = EXCLUDED.value_json,
                    updated_at = CURRENT_TIMESTAMP
                """
            ),
            {
                "k": k,
                "v": json.dumps(meta["value"]),
                "cat": meta["category"],
                "desc": meta["description"],
            },
        )
    record_audit(db, actor, "SETTINGS_RESET", "SETTINGS", "app_settings", None)
    db.commit()
    return SettingsUpdateResponse(settings=_fetch_all_settings(db), analytics_stale=True)
