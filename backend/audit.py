"""[P4-AUD-01] Automatic audit logging helper and admin query endpoint."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.auth import Actor, require_role
from backend.database import get_db
from backend.schemas import AuditLogItem, AuditLogListResponse

router = APIRouter(prefix="/api/audit-logs", tags=["audit-logs"])


def record_audit(
    db: Session,
    actor: Actor,
    action: str,
    entity_type: str,
    entity_id: str | int | None = None,
    payload: Any = None,
) -> None:
    """Insert an audit_logs row in the active DB session before commit."""
    payload_str = json.dumps(payload, default=str) if payload is not None else None
    db.execute(
        text(
            """
            INSERT INTO audit_logs (
                actor_username, actor_role, action, entity_type, entity_id, payload_json
            ) VALUES (
                :actor_username, :actor_role, :action, :entity_type, :entity_id,
                CAST(:payload_json AS jsonb)
            )
            """
        ),
        {
            "actor_username": actor.username,
            "actor_role": actor.role,
            "action": action,
            "entity_type": entity_type,
            "entity_id": str(entity_id) if entity_id is not None else None,
            "payload_json": payload_str,
        },
    )


@router.get("", response_model=AuditLogListResponse)
def list_audit_logs(
    actor: str | None = None,
    action: str | None = None,
    entity_type: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    _admin: Actor = Depends(require_role("ADMIN")),
) -> AuditLogListResponse:
    """Return paginated audit log entries (ADMIN only)."""
    clauses: list[str] = []
    params: dict[str, Any] = {}
    if actor:
        clauses.append("actor_username = :actor")
        params["actor"] = actor.strip()
    if action:
        clauses.append("action = :action")
        params["action"] = action.strip()
    if entity_type:
        clauses.append("entity_type = :entity_type")
        params["entity_type"] = entity_type.strip()

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    total = int(
        db.execute(text(f"SELECT COUNT(*) FROM audit_logs {where_sql}"), params).scalar_one()
    )

    params["limit"] = page_size
    params["offset"] = (page - 1) * page_size
    rows = db.execute(
        text(
            f"""
            SELECT audit_id, actor_username, actor_role, action,
                   entity_type, entity_id, payload_json, created_at
            FROM audit_logs
            {where_sql}
            ORDER BY created_at DESC, audit_id DESC
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings().all()

    return AuditLogListResponse(
        items=[
            AuditLogItem(
                audit_id=int(r["audit_id"]),
                actor_username=str(r["actor_username"]),
                actor_role=str(r["actor_role"]),
                action=str(r["action"]),
                entity_type=str(r["entity_type"]),
                entity_id=str(r["entity_id"]) if r["entity_id"] is not None else None,
                payload_json=r["payload_json"],
                created_at=r["created_at"],
            )
            for r in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )
