"""Pipeline execution and accuracy endpoints."""

from __future__ import annotations

import subprocess
import sys

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.audit import record_audit
from backend.auth import Actor, require_role
from backend.database import get_db
from backend.scheduler import get_scheduler_status, send_executive_digest
from backend.schemas import (
    DigestResponse,
    PipelineAccuracyItem,
    PipelineRunListResponse,
    PipelineRunResponse,
    PipelineTriggerResponse,
    SchedulerStatusResponse,
)

router = APIRouter(prefix="/api/pipeline", tags=["pipeline"])


@router.post("/run", status_code=202, response_model=PipelineTriggerResponse)
def trigger_pipeline_run(
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> PipelineTriggerResponse:
    """Trigger the analytics pipeline in a background subprocess; 409 if already running."""
    running = db.execute(
        text("SELECT run_id FROM pipeline_runs WHERE status = 'RUNNING' LIMIT 1")
    ).first()
    if running is not None:
        raise HTTPException(status_code=409, detail="Pipeline is already running")

    run_id = int(
        db.execute(
            text("INSERT INTO pipeline_runs (status) VALUES ('RUNNING') RETURNING run_id")
        ).scalar_one()
    )
    record_audit(db, actor, "PIPELINE_TRIGGER", "PIPELINE_RUN", run_id, None)
    db.commit()

    subprocess.Popen(
        [sys.executable, "-m", "analytics_engine.run_pipeline", "--run-id", str(run_id)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return PipelineTriggerResponse(run_id=run_id, status="RUNNING")


@router.get("/runs", response_model=PipelineRunListResponse)
def list_pipeline_runs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> PipelineRunListResponse:
    """[P3-OPS-01] Return paginated pipeline run history, newest first."""
    total = int(db.execute(text("SELECT COUNT(*) FROM pipeline_runs")).scalar_one())
    offset = (page - 1) * page_size
    rows = db.execute(
        text(
            """
            SELECT run_id, status, COALESCE(trigger_source, 'MANUAL') AS trigger_source,
                   started_at, finished_at, as_of_date,
                   skus_processed, skus_failed, avg_mape, avg_wape,
                   duration_seconds, error_message, feature_flags
            FROM pipeline_runs
            ORDER BY run_id DESC
            LIMIT :limit OFFSET :offset
            """
        ),
        {"limit": page_size, "offset": offset},
    ).mappings().all()
    return PipelineRunListResponse(
        items=[_row_to_run(dict(r)) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/runs/latest", response_model=PipelineRunResponse)
def get_latest_pipeline_run(
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> PipelineRunResponse:
    """Return the most recent pipeline_runs record."""
    row = db.execute(
        text(
            """
            SELECT run_id, status, COALESCE(trigger_source, 'MANUAL') AS trigger_source,
                   started_at, finished_at, as_of_date,
                   skus_processed, skus_failed, avg_mape, avg_wape,
                   duration_seconds, error_message, feature_flags
            FROM pipeline_runs
            ORDER BY run_id DESC
            LIMIT 1
            """
        )
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="No pipeline runs found")
    return _row_to_run(dict(row))


@router.get("/runs/{run_id}", response_model=PipelineRunResponse)
def get_pipeline_run(
    run_id: int,
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> PipelineRunResponse:
    """Return a specific pipeline_runs record by run_id."""
    row = db.execute(
        text(
            """
            SELECT run_id, status, COALESCE(trigger_source, 'MANUAL') AS trigger_source,
                   started_at, finished_at, as_of_date,
                   skus_processed, skus_failed, avg_mape, avg_wape,
                   duration_seconds, error_message, feature_flags
            FROM pipeline_runs
            WHERE run_id = :rid
            """
        ),
        {"rid": run_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Pipeline run {run_id} not found")
    return _row_to_run(dict(row))


@router.get("/accuracy", response_model=list[PipelineAccuracyItem])
def get_pipeline_accuracy(
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> list[PipelineAccuracyItem]:
    """Return per-SKU forecast accuracy metrics."""
    rows = db.execute(
        text(
            """
            SELECT
                p.product_id, p.sku_code, p.product_name,
                ia.abc_class, ia.xyz_class, ia.model_used,
                ia.model_mape, ia.model_wape, ia.baseline_mape,
                COALESCE(ia.low_confidence, FALSE) AS low_confidence
            FROM products p
            LEFT JOIN inventory_analytics ia ON ia.product_id = p.product_id
            WHERE p.is_active = TRUE
            ORDER BY ia.model_mape ASC NULLS LAST, p.sku_code ASC
            """
        )
    ).mappings().all()
    return [
        PipelineAccuracyItem(
            product_id=int(r["product_id"]),
            sku_code=str(r["sku_code"]),
            product_name=str(r["product_name"]),
            abc_class=r["abc_class"],
            xyz_class=r["xyz_class"],
            model_used=r["model_used"],
            model_mape=float(r["model_mape"]) if r["model_mape"] is not None else None,
            model_wape=float(r["model_wape"]) if r["model_wape"] is not None else None,
            baseline_mape=float(r["baseline_mape"]) if r["baseline_mape"] is not None else None,
            low_confidence=bool(r["low_confidence"]),
        )
        for r in rows
    ]


def _row_to_run(r: dict) -> PipelineRunResponse:
    return PipelineRunResponse(
        run_id=int(r["run_id"]),
        status=str(r["status"]),
        trigger_source=str(r.get("trigger_source") or "MANUAL"),
        started_at=r["started_at"],
        finished_at=r["finished_at"],
        as_of_date=r["as_of_date"],
        skus_processed=int(r["skus_processed"]) if r["skus_processed"] is not None else None,
        skus_failed=int(r["skus_failed"]) if r["skus_failed"] is not None else None,
        avg_mape=float(r["avg_mape"]) if r["avg_mape"] is not None else None,
        avg_wape=float(r["avg_wape"]) if r["avg_wape"] is not None else None,
        duration_seconds=float(r["duration_seconds"]) if r["duration_seconds"] is not None else None,
        error_message=r["error_message"],
        feature_flags=r.get("feature_flags"),
    )


@router.get("/scheduler/status", response_model=SchedulerStatusResponse)
def scheduler_status(
    db: Session = Depends(get_db),
    _actor: Actor = Depends(require_role("VIEWER", "BUYER", "ADMIN")),
) -> SchedulerStatusResponse:
    return SchedulerStatusResponse(**get_scheduler_status(db))


@router.post("/scheduler/digest", response_model=DigestResponse)
def trigger_digest(
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_role("BUYER", "ADMIN")),
) -> DigestResponse:
    res = send_executive_digest(db)
    record_audit(db, actor, "DIGEST_SEND", "SCHEDULER", None, res)
    db.commit()
    return DigestResponse(**res)
