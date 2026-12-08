"""SDIFE FastAPI application entrypoint."""

from __future__ import annotations

import os

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from analytics_engine.settings_loader import load_runtime_settings
from backend.database import get_db
from backend.routers import dashboard, imports, master, pipeline, products, purchase_orders, settings, suppliers
from backend.schemas import HealthResponse

app = FastAPI(
    title="Smart Demand & Inventory Forecasting Engine (SDIFE) API",
    version="2.0.0",
    docs_url="/docs",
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
    }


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
