"""[P5-OBS-03] Request-ID, structured logging, and sliding-window rate limiter middleware."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from analytics_engine import config as ae_config
from backend.metrics import record_request

http_logger = logging.getLogger("sdife.http")

# ponytail: single-process in-memory sliding window; upgrade to Redis sorted-set for multi-worker deployments.
_RATE_LOCK = threading.Lock()
_IP_TIMESTAMPS: dict[str, deque[float]] = defaultdict(deque)


def reset_rate_limiter() -> None:
    with _RATE_LOCK:
        _IP_TIMESTAMPS.clear()


def _is_rate_limited(client_ip: str, rpm: int, now: float) -> bool:
    if rpm <= 0:
        return False
    cutoff = now - 60.0
    with _RATE_LOCK:
        dq = _IP_TIMESTAMPS[client_ip]
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= rpm:
            return True
        dq.append(now)
        return False


class ObservabilityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        client_ip = request.client.host if request.client else "unknown"
        path = request.url.path

        if path not in ("/health", "/metrics") and _is_rate_limited(
            client_ip, int(ae_config.RATE_LIMIT_RPM), time.monotonic()
        ):
            record_request(request.method, path, 429, 0.0)
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded"},
                headers={"Retry-After": "60", "X-Request-ID": req_id},
            )

        t0 = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        response.headers["X-Request-ID"] = req_id
        record_request(request.method, path, response.status_code, duration_ms)
        http_logger.info(
            "%s %s -> %d (%.2fms) req_id=%s ip=%s",
            request.method,
            path,
            response.status_code,
            duration_ms,
            req_id,
            client_ip,
            extra={
                "extra_fields": {
                    "request_id": req_id,
                    "method": request.method,
                    "path": path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                    "client_ip": client_ip,
                }
            },
        )
        return response
