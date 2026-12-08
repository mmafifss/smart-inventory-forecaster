"""[P4-ALT-02] Alert Center REST endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.auth import Actor, require_role
from backend.database import get_db
from backend.schemas import AlertAckAllResponse, AlertItem, AlertListResponse

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


def _row_to_alert(r: dict) -> AlertItem:
    return AlertItem(
        alert_id=int(r["alert_id"]),
        alert_type=str(r["alert_type"]),
        severity=str(r["severity"]),
        dedupe_key=str(r["dedupe_key"]),
        product_id=int(r["product_id"]) if r.get("product_id") is not None else None,
        po_id=int(r["po_id"]) if r.get("po_id") is not None else None,
        title=str(r["title"]),
        message=str(r["message"]),
        is_read=bool(r["is_read"]),
        acknowledged_by=r.get("acknowledged_by"),
        acknowledged_at=r.get("acknowledged_at"),
        created_at=r.get("created_at"),
    )


@router.get("", response_model=AlertListResponse)
def list_alerts(
    unread_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> AlertListResponse:
    """List alerts ordered by unread first, then newest."""
    where_sql = "WHERE is_read = FALSE" if unread_only else ""
    total = int(db.execute(text(f"SELECT COUNT(*) FROM alerts {where_sql}")).scalar_one())
    unread_count = int(db.execute(text("SELECT COUNT(*) FROM alerts WHERE is_read = FALSE")).scalar_one())

    rows = db.execute(
        text(
            f"""
            SELECT alert_id, alert_type, severity, dedupe_key, product_id, po_id,
                   title, message, is_read, acknowledged_by, acknowledged_at, created_at
            FROM alerts
            {where_sql}
            ORDER BY is_read ASC, created_at DESC, alert_id DESC
            LIMIT :limit OFFSET :offset
            """
        ),
        {"limit": page_size, "offset": (page - 1) * page_size},
    ).mappings().all()

    return AlertListResponse(
        items=[_row_to_alert(dict(r)) for r in rows],
        total=total,
        unread_count=unread_count,
        page=page,
        page_size=page_size,
    )


@router.post("/ack-all", response_model=AlertAckAllResponse)
def acknowledge_all_alerts(
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> AlertAckAllResponse:
    """Mark all unread alerts as read."""
    res = db.execute(
        text(
            """
            UPDATE alerts
            SET is_read = TRUE,
                acknowledged_by = :actor,
                acknowledged_at = CURRENT_TIMESTAMP
            WHERE is_read = FALSE
            """
        ),
        {"actor": actor.username},
    )
    db.commit()
    return AlertAckAllResponse(acknowledged_count=int(res.rowcount or 0))


@router.post("/{alert_id}/ack", response_model=AlertItem)
def acknowledge_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> AlertItem:
    """Acknowledge a single alert."""
    row = db.execute(
        text(
            """
            UPDATE alerts
            SET is_read = TRUE,
                acknowledged_by = :actor,
                acknowledged_at = CURRENT_TIMESTAMP
            WHERE alert_id = :aid
            RETURNING alert_id, alert_type, severity, dedupe_key, product_id, po_id,
                      title, message, is_read, acknowledged_by, acknowledged_at, created_at
            """
        ),
        {"aid": alert_id, "actor": actor.username},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Alert {alert_id} not found")
    db.commit()
    return _row_to_alert(dict(row))
