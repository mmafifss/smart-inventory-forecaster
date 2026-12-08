"""[P5-OBS-02] Lightweight Prometheus text-format metrics endpoint."""

from __future__ import annotations

import re
import threading
from collections import defaultdict

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import get_db

router = APIRouter(tags=["observability"])

_LOCK = threading.Lock()
_REQ_COUNTS: dict[tuple[str, str, int], int] = defaultdict(int)
_DUR_SUM_MS: float = 0.0
_DUR_COUNT: int = 0
_NUM_SEG_RE = re.compile(r"/\d+(?=/|$)")


def _normalize_path(path: str) -> str:
    return _NUM_SEG_RE.sub("/{id}", path)


def record_request(method: str, path: str, status_code: int, duration_ms: float) -> None:
    global _DUR_SUM_MS, _DUR_COUNT
    norm = _normalize_path(path)
    with _LOCK:
        _REQ_COUNTS[(method.upper(), norm, int(status_code))] += 1
        _DUR_SUM_MS += float(duration_ms)
        _DUR_COUNT += 1


@router.get("/metrics")
def prometheus_metrics(db: Session = Depends(get_db)) -> Response:
    lines: list[str] = [
        "# HELP sdife_http_requests_total Total HTTP requests processed.",
        "# TYPE sdife_http_requests_total counter",
    ]
    with _LOCK:
        for (method, path, status), cnt in sorted(_REQ_COUNTS.items()):
            lines.append(
                f'sdife_http_requests_total{{method="{method}",path="{path}",status="{status}"}} {cnt}'
            )
        dur_sum = _DUR_SUM_MS
        dur_cnt = _DUR_COUNT

    lines.extend(
        [
            "# HELP sdife_http_request_duration_ms_sum Sum of HTTP request durations in ms.",
            "# TYPE sdife_http_request_duration_ms_sum counter",
            f"sdife_http_request_duration_ms_sum {dur_sum:.2f}",
            "# HELP sdife_http_request_duration_ms_count Total count of timed HTTP requests.",
            "# TYPE sdife_http_request_duration_ms_count counter",
            f"sdife_http_request_duration_ms_count {dur_cnt}",
        ]
    )

    try:
        gauges = db.execute(
            text(
                """
                SELECT
                    (SELECT COUNT(*) FROM products WHERE is_active = TRUE) AS active_skus,
                    (SELECT COUNT(*) FROM inventory_analytics ia JOIN products p ON p.product_id = ia.product_id WHERE p.is_active = TRUE AND ia.risk_status = 'CRITICAL') AS critical_skus,
                    (SELECT COUNT(*) FROM alerts WHERE is_read = FALSE) AS unread_alerts,
                    (SELECT COUNT(*) FROM purchase_orders WHERE status = 'OPEN') AS open_pos
                """
            )
        ).mappings().one()
        lines.extend(
            [
                "# HELP sdife_active_skus Number of active SKUs.",
                "# TYPE sdife_active_skus gauge",
                f"sdife_active_skus {int(gauges['active_skus'])}",
                "# HELP sdife_critical_skus Number of active SKUs in CRITICAL risk.",
                "# TYPE sdife_critical_skus gauge",
                f"sdife_critical_skus {int(gauges['critical_skus'])}",
                "# HELP sdife_unread_alerts Number of unread alerts.",
                "# TYPE sdife_unread_alerts gauge",
                f"sdife_unread_alerts {int(gauges['unread_alerts'])}",
                "# HELP sdife_open_pos Number of OPEN purchase orders.",
                "# TYPE sdife_open_pos gauge",
                f"sdife_open_pos {int(gauges['open_pos'])}",
            ]
        )
    except Exception:
        pass

    return Response(content="\n".join(lines) + "\n", media_type="text/plain; version=0.0.4; charset=utf-8")
