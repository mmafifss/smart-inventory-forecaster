"""SDIFE FastAPI application entrypoint."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from analytics_engine import config as ae_config
from analytics_engine.settings_loader import load_runtime_settings
from backend import audit, metrics
from backend.auth import ensure_default_users
from backend.database import SessionLocal, get_db
from backend.logging_config import configure_logging
from backend.middleware import ObservabilityMiddleware
from backend.routers import alerts, auth, batches, dashboard, data_health, data_prep, imports, master, pipeline, products, promo_events, purchase_orders, reports, settings, sourcing, suppliers, transfers, warehouses
from backend.scheduler import scheduler_loop
from backend.schemas import HealthResponse

configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        with SessionLocal() as db:
            ensure_default_users(db)
    except Exception:
        pass
    sched_task = asyncio.create_task(scheduler_loop())
    try:
        yield
    finally:
        sched_task.cancel()
        try:
            await sched_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="Smart Demand & Inventory Forecasting Engine (SDIFE) API",
    version="2.0.0",
    docs_url="/docs",
    lifespan=lifespan,
)

_cors_raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000")
_origins = [o.strip() for o in _cors_raw.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(ObservabilityMiddleware)


@app.get("/health", response_model=HealthResponse, tags=["health"])
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/api/config/features", tags=["config"])
def get_feature_flags(db: Session = Depends(get_db)) -> dict:
    s = load_runtime_settings(db)
    return {
        "censored_correction": bool(s["enable_censored_correction"]),
        "lt_variability": bool(s["enable_lt_variability"]),
        "po_table": bool(s["enable_po_table"]),
        "order_policy": str(s["order_policy"]),
        "currency_code": str(s["currency_code"]),
        "default_locale": str(s["default_locale"]),
        "auth_enabled": bool(ae_config.ENABLE_AUTH),
    }


app.include_router(auth.router)
app.include_router(auth.admin_router)
app.include_router(dashboard.router)
app.include_router(products.router)
app.include_router(pipeline.router)
app.include_router(purchase_orders.router)
app.include_router(purchase_orders.plan_router)
app.include_router(master.router)
app.include_router(settings.router)
app.include_router(imports.router)
app.include_router(suppliers.router)
app.include_router(suppliers.scorecard_router)
app.include_router(audit.router)
app.include_router(alerts.router)
app.include_router(promo_events.router)
app.include_router(reports.router)
app.include_router(warehouses.router)
app.include_router(warehouses.stock_router)
app.include_router(transfers.router)
app.include_router(batches.router)
app.include_router(sourcing.router)
app.include_router(data_prep.router)
app.include_router(data_prep.ingest_router)
app.include_router(data_health.router)
app.include_router(metrics.router)
