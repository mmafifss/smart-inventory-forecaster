"""Pydantic v2 schemas for SDIFE REST API."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str


class AbcXyzCell(BaseModel):
    cell: str
    sku_count: int
    revenue: float
    revenue_share_pct: float


class LastPipelineRun(BaseModel):
    run_id: int
    status: str
    finished_at: dt.datetime | None = None


class DashboardSummary(BaseModel):
    as_of_date: dt.date | None = None
    total_skus: int
    critical_stockout_count: int
    warning_restock_count: int
    overstock_count: int
    potential_lost_sales_value: float
    overstock_capital_tied: float
    avg_model_mape: float | None = None
    avg_model_wape: float | None = None
    forecast_accuracy_pct: float | None = None
    abc_xyz_matrix: list[AbcXyzCell]
    last_pipeline_run: LastPipelineRun | None = None


class ProductItem(BaseModel):
    product_id: int
    sku_code: str
    product_name: str
    category: str
    unit_cost: float
    selling_price: float
    current_stock: int
    on_order_qty: int
    lead_time_days: int
    min_order_qty: int
    abc_class: str | None = None
    xyz_class: str | None = None
    total_revenue_90d: float | None = None
    cv_score: float | None = None
    avg_daily_demand: float | None = None
    demand_std_dev: float | None = None
    demand_lead_time: float | None = None
    demand_60d: float | None = None
    safety_stock: int | None = None
    reorder_point: int | None = None
    recommended_order_qty: int | None = None
    days_until_stockout: int | None = None
    risk_status: str | None = None
    model_used: str | None = None
    model_mape: float | None = None
    model_wape: float | None = None
    baseline_mape: float | None = None
    low_confidence: bool = False
    as_of_date: dt.date | None = None


class ProductsResponse(BaseModel):
    items: list[ProductItem]
    total: int
    page: int
    page_size: int


class HistoricalPoint(BaseModel):
    date: dt.date
    quantity_sold: int
    is_promo: bool


class ForecastPoint(BaseModel):
    date: dt.date
    predicted_qty: float
    lower_bound: float
    upper_bound: float


class InventoryProjectionPoint(BaseModel):
    date: dt.date
    projected_stock: float


class ProductForecastResponse(BaseModel):
    product: ProductItem
    historical: list[HistoricalPoint]
    forecast: list[ForecastPoint]
    inventory_projection: list[InventoryProjectionPoint]


class SimulateRequest(BaseModel):
    lead_time_days: int = Field(ge=1, le=45)
    service_level_z: float = Field(ge=0.0, le=3.5)
    current_stock_override: int | None = Field(default=None, ge=0)


class SimulationMetrics(BaseModel):
    safety_stock: int
    reorder_point: int
    recommended_order_qty: int
    risk_status: str
    days_until_stockout: int | None
    demand_lead_time: float


class SimulationDelta(BaseModel):
    safety_stock: int
    reorder_point: int
    recommended_order_qty: int
    risk_status: str
    days_until_stockout: int | None
    demand_lead_time: float


class SimulateResponse(BaseModel):
    baseline: SimulationMetrics
    simulated: SimulationMetrics
    delta: SimulationDelta


class PipelineTriggerResponse(BaseModel):
    run_id: int
    status: Literal["RUNNING"]


class PipelineRunResponse(BaseModel):
    run_id: int
    status: str
    started_at: dt.datetime
    finished_at: dt.datetime | None = None
    as_of_date: dt.date | None = None
    skus_processed: int | None = None
    skus_failed: int | None = None
    avg_mape: float | None = None
    avg_wape: float | None = None
    duration_seconds: float | None = None
    error_message: str | None = None


class PipelineAccuracyItem(BaseModel):
    product_id: int
    sku_code: str
    product_name: str
    abc_class: str | None = None
    xyz_class: str | None = None
    model_used: str | None = None
    model_mape: float | None = None
    model_wape: float | None = None
    baseline_mape: float | None = None
    low_confidence: bool = False


class PurchaseOrderItemIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)


class PurchaseOrderCreateRequest(BaseModel):
    items: list[PurchaseOrderItemIn] = Field(min_length=1)


class PurchaseOrderOut(BaseModel):
    po_id: int
    product_id: int
    sku_code: str | None = None
    product_name: str | None = None
    order_date: dt.date
    expected_date: dt.date
    received_date: dt.date | None = None
    quantity_ordered: int
    quantity_received: int
    unit_cost: float
    status: str
    actual_lead_time_days: int | None = None


class PurchaseOrderListResponse(BaseModel):
    items: list[PurchaseOrderOut]
    total: int
    page: int
    page_size: int


class PurchaseOrderReceiveRequest(BaseModel):
    quantity_received: int = Field(ge=0)
    received_date: dt.date | None = None


class PurchaseOrderReceiveResponse(PurchaseOrderOut):
    analytics_stale: bool = True


class DemandAdjustmentPoint(BaseModel):
    date: dt.date
    qty_raw: float
    qty_adjusted: float
    censored: bool
    end_stock: int | None = None


class LeadTimeHistoryItem(BaseModel):
    po_id: int
    order_date: dt.date
    received_date: dt.date
    actual_lead_time_days: int


class LeadTimeHistogramBin(BaseModel):
    days: int
    count: int


class ProductLeadTimeResponse(BaseModel):
    configured_lead_time: int
    lead_time_mean: float
    lead_time_std: float
    observations: int
    history: list[LeadTimeHistoryItem]
    histogram: list[LeadTimeHistogramBin]
