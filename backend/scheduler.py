"""[P5-SCH-01] Lightweight asyncio pipeline scheduler and executive digest helper."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import subprocess
import sys
import urllib.request

from sqlalchemy import text
from sqlalchemy.orm import Session

from analytics_engine.settings_loader import load_runtime_settings
from backend.audit import record_audit
from backend.auth import Actor
from backend.database import SessionLocal

logger = logging.getLogger(__name__)
SCHEDULER_ACTOR = Actor(user_id=None, username="scheduler", full_name="Automated Scheduler", role="ADMIN")


def is_run_due(
    enabled: bool,
    interval_hours: int,
    hour_utc: int,
    last_run_at: dt.datetime | None,
    now_utc: dt.datetime | None = None,
) -> bool:
    """Return True when a scheduled pipeline run should be triggered."""
    if not enabled:
        return False
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=dt.timezone.utc)

    if last_run_at is None:
        return True

    last = last_run_at
    if last.tzinfo is None:
        last = last.replace(tzinfo=dt.timezone.utc)

    elapsed_hours = (now - last).total_seconds() / 3600.0
    if elapsed_hours < float(interval_hours):
        return False

    if interval_hours >= 24 and elapsed_hours < float(interval_hours) + 1.0:
        return now.hour == int(hour_utc)
    return True


def _next_run_eta(
    enabled: bool,
    interval_hours: int,
    hour_utc: int,
    last_run_at: dt.datetime | None,
) -> dt.datetime | None:
    if not enabled:
        return None
    now = dt.datetime.now(dt.timezone.utc)
    if last_run_at is None:
        return now
    last = last_run_at.replace(tzinfo=dt.timezone.utc) if last_run_at.tzinfo is None else last_run_at
    eta = last + dt.timedelta(hours=interval_hours)
    if interval_hours >= 24:
        eta = eta.replace(hour=hour_utc, minute=0, second=0, microsecond=0)
        if eta <= last:
            eta += dt.timedelta(days=1)
    return eta


def get_scheduler_status(db: Session) -> dict:
    s = load_runtime_settings(db)
    enabled = bool(s.get("scheduler_enabled", False))
    interval_hours = int(s.get("scheduler_interval_hours", 24))
    hour_utc = int(s.get("scheduler_hour_utc", 2))
    last_run_at = db.execute(
        text("SELECT MAX(started_at) FROM pipeline_runs")
    ).scalar_one_or_none()
    return {
        "enabled": enabled,
        "interval_hours": interval_hours,
        "hour_utc": hour_utc,
        "last_run_at": last_run_at,
        "next_run_eta": _next_run_eta(enabled, interval_hours, hour_utc, last_run_at),
    }


def check_and_trigger_scheduled_run(db: Session) -> int | None:
    """Check schedule & active runs; spawn pipeline if due. Returns run_id or None."""
    s = load_runtime_settings(db)
    enabled = bool(s.get("scheduler_enabled", False))
    interval_hours = int(s.get("scheduler_interval_hours", 24))
    hour_utc = int(s.get("scheduler_hour_utc", 2))

    running = db.execute(
        text("SELECT run_id FROM pipeline_runs WHERE status = 'RUNNING' LIMIT 1")
    ).first()
    if running is not None:
        return None

    last_run_at = db.execute(text("SELECT MAX(started_at) FROM pipeline_runs")).scalar_one_or_none()
    if not is_run_due(enabled, interval_hours, hour_utc, last_run_at):
        return None

    run_id = int(
        db.execute(
            text(
                "INSERT INTO pipeline_runs (status, trigger_source) VALUES ('RUNNING', 'SCHEDULED') RETURNING run_id"
            )
        ).scalar_one()
    )
    record_audit(db, SCHEDULER_ACTOR, "PIPELINE_SCHEDULED", "PIPELINE_RUN", run_id, None)
    db.commit()

    subprocess.Popen(
        [sys.executable, "-m", "analytics_engine.run_pipeline", "--run-id", str(run_id)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    logger.info("Triggered scheduled pipeline run_id=%d", run_id)
    return run_id


def send_executive_digest(db: Session) -> dict:
    """Send a best-effort executive digest to alert_webhook_url."""
    s = load_runtime_settings(db)
    webhook_url = str(s.get("alert_webhook_url") or "").strip()

    counts = db.execute(
        text(
            """
            SELECT
                (SELECT COUNT(*) FROM inventory_analytics ia JOIN products p ON p.product_id = ia.product_id WHERE p.is_active = TRUE AND ia.risk_status = 'CRITICAL') AS critical_skus,
                (SELECT COUNT(*) FROM purchase_orders WHERE status = 'OPEN' AND expected_date < CURRENT_DATE) AS overdue_pos,
                (SELECT COUNT(*) FROM alerts WHERE is_read = FALSE) AS unread_alerts
            """
        )
    ).mappings().one()

    payload_obj = {
        "event": "sdife.executive.digest",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "critical_skus": int(counts["critical_skus"]),
        "overdue_pos": int(counts["overdue_pos"]),
        "unread_alerts": int(counts["unread_alerts"]),
    }

    if not webhook_url or not (webhook_url.startswith("http://") or webhook_url.startswith("https://")):
        return {
            "sent": False,
            "detail": f"No alert_webhook_url configured (critical={payload_obj['critical_skus']}, overdue_pos={payload_obj['overdue_pos']}, unread_alerts={payload_obj['unread_alerts']})",
        }

    try:
        req = urllib.request.Request(
            webhook_url,
            data=json.dumps(payload_obj).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=3):
            pass
        return {"sent": True, "detail": f"Digest posted to {webhook_url}"}
    except Exception as exc:
        return {"sent": False, "detail": f"Webhook POST failed: {exc}"}


async def scheduler_loop(poll_seconds: int = 60) -> None:
    """Background asyncio task polling scheduler settings."""
    while True:
        try:
            await asyncio.sleep(poll_seconds)
            with SessionLocal() as db:
                check_and_trigger_scheduled_run(db)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("Scheduler poll error (ignored): %s", exc)
