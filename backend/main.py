"""SDIFE FastAPI application entrypoint."""

from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from analytics_engine import config as ae_config
from backend.routers import dashboard, master, pipeline, products, purchase_orders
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
def get_feature_flags() -> dict:
    return {
        "censored_correction": ae_config.ENABLE_CENSORED_CORRECTION,
        "lt_variability": ae_config.ENABLE_LT_VARIABILITY,
        "po_table": ae_config.ENABLE_PO_TABLE,
        "order_policy": ae_config.ORDER_POLICY,
    }


app.include_router(dashboard.router)
app.include_router(products.router)
app.include_router(pipeline.router)
app.include_router(purchase_orders.router)
app.include_router(purchase_orders.plan_router)
app.include_router(master.router)
