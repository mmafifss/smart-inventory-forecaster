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
    historical_lost_sales_value_90d: float = 0.0
    skus_with_stockout_90d: int = 0
    projected_annual_savings: float = 0.0
    avg_lead_time_cv: float | None = None
    open_po_count: int = 0
    open_po_value: float = 0.0


class ProductItem(BaseModel):
    product_id: int
    sku_code: str
    product_name: str
    category: str
    category_id: int | None = None
    supplier_id: int | None = None
    supplier_name: str | None = None
    is_active: bool = True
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
    order_multiple: int = 1
    ordering_cost: float = 25.0
    holding_cost_rate: float = 0.20
    lead_time_mean: float | None = None
    lead_time_std: float | None = None
    lead_time_obs: int | None = None
    ss_method: str | None = None
    eoq: int | None = None
    order_policy: str | None = None
    order_cycle_days: float | None = None
    annual_cost_policy: float | None = None
    annual_cost_baseline: float | None = None
    censored_days_90d: int | None = None
    censored_pct_90d: float | None = None
    lost_units_90d: float | None = None
    lost_revenue_90d: float | None = None
    demand_corrected: bool = False
    long_stockout: bool = False
    data_status: str = "ACTIVE"
    data_quality_score: int | None = None
    data_quality_tier: str | None = None
    data_quality_flags: list[str] = Field(default_factory=list)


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
    lead_time_std_days: float | None = Field(default=None, ge=0.0, le=15.0)
    order_policy: Literal["COVERAGE", "EOQ"] | None = None
    promo_uplift_pct: float = Field(default=0.0, ge=-50.0, le=300.0)


class SimulationMetrics(BaseModel):
    safety_stock: int
    reorder_point: int
    recommended_order_qty: int
    risk_status: str
    days_until_stockout: int | None
    demand_lead_time: float
    eoq: int = 0
    order_cycle_days: float | None = None
    annual_cost_policy: float = 0.0


class SimulationDelta(BaseModel):
    safety_stock: int
    reorder_point: int
    recommended_order_qty: int
    risk_status: str
    days_until_stockout: int | None
    demand_lead_time: float
    eoq: int = 0
    order_cycle_days: float | None = None
    annual_cost_policy: float = 0.0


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
    trigger_source: str = "MANUAL"
    started_at: dt.datetime
    finished_at: dt.datetime | None = None
    as_of_date: dt.date | None = None
    skus_processed: int | None = None
    skus_failed: int | None = None
    avg_mape: float | None = None
    avg_wape: float | None = None
    duration_seconds: float | None = None
    error_message: str | None = None
    feature_flags: dict | None = None


class SchedulerStatusResponse(BaseModel):
    enabled: bool
    interval_hours: int
    hour_utc: int
    last_run_at: dt.datetime | None = None
    next_run_eta: dt.datetime | None = None


class DigestResponse(BaseModel):
    sent: bool
    detail: str


class PipelineRunListResponse(BaseModel):
    items: list[PipelineRunResponse]
    total: int
    page: int
    page_size: int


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
    warehouse_id: int | None = None
    supplier_id: int | None = None


class PurchaseOrderCreateRequest(BaseModel):
    items: list[PurchaseOrderItemIn] = Field(min_length=1)


class PurchaseOrderOut(BaseModel):
    po_id: int
    product_id: int
    supplier_id: int | None = None
    supplier_name: str | None = None
    warehouse_id: int | None = None
    warehouse_name: str | None = None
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
    approved_by: str | None = None
    approved_at: dt.datetime | None = None
    rejection_reason: str | None = None


class PurchaseOrderRejectRequest(BaseModel):
    reason: str | None = None


class PurchaseOrderListResponse(BaseModel):
    items: list[PurchaseOrderOut]
    total: int
    page: int
    page_size: int


class PurchaseOrderReceiveRequest(BaseModel):
    quantity_received: int = Field(ge=0)
    received_date: dt.date | None = None
    lot_code: str | None = None
    expiry_date: dt.date | None = None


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


class PlanRequest(BaseModel):
    budget: float = Field(ge=0.0)
    strategy: Literal["GREEDY", "VALUE_PER_DOLLAR"] = "GREEDY"


class PlannedItemOut(BaseModel):
    product_id: int
    sku_code: str
    product_name: str
    category: str
    abc_class: str | None = None
    xyz_class: str | None = None
    current_stock: int
    on_order_qty: int
    reorder_point: int
    recommended_order_qty: int
    unit_cost: float
    min_order_qty: int
    order_multiple: int
    lead_time_days: int
    risk_status: str
    days_until_stockout: int | None = None
    approved_qty: int | None = None
    is_partial: bool | None = None
    approved_cost: float | None = None


class ResidualRiskOut(BaseModel):
    critical_deferred_count: int
    estimated_lost_sales_value: float


class PlanResponse(BaseModel):
    approved: list[PlannedItemOut]
    deferred: list[PlannedItemOut]
    budget: float
    budget_used: float
    budget_remaining: float
    residual_risk: ResidualRiskOut


class CategoryOut(BaseModel):
    category_id: int
    code: str
    name: str
    description: str | None = None
    is_active: bool
    created_at: dt.datetime | None = None
    sku_count: int = 0


class CategoryCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None


class CategoryUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=20)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None
    is_active: bool | None = None


class MasterProductCreateRequest(BaseModel):
    sku_code: str = Field(min_length=1, max_length=50)
    product_name: str = Field(min_length=1, max_length=255)
    category_id: int
    supplier_id: int | None = None
    unit_cost: float = Field(ge=0.0)
    selling_price: float = Field(ge=0.0)
    current_stock: int = Field(default=0, ge=0)
    lead_time_days: int = Field(default=7, ge=1, le=45)
    min_order_qty: int = Field(default=1, ge=1)
    ordering_cost: float = Field(default=25.0, ge=0.0)
    holding_cost_rate: float = Field(default=0.20, ge=0.0, le=1.0)
    order_multiple: int = Field(default=1, ge=1)


class MasterProductUpdateRequest(BaseModel):
    sku_code: str | None = Field(default=None, min_length=1, max_length=50)
    product_name: str | None = Field(default=None, min_length=1, max_length=255)
    category_id: int | None = None
    supplier_id: int | None = None
    unit_cost: float | None = Field(default=None, ge=0.0)
    selling_price: float | None = Field(default=None, ge=0.0)
    current_stock: int | None = Field(default=None, ge=0)
    lead_time_days: int | None = Field(default=None, ge=1, le=45)
    min_order_qty: int | None = Field(default=None, ge=1)
    ordering_cost: float | None = Field(default=None, ge=0.0)
    holding_cost_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    order_multiple: int | None = Field(default=None, ge=1)
    is_active: bool | None = None


class MasterProductStatusRequest(BaseModel):
    is_active: bool


class MasterProductResponse(BaseModel):
    product: ProductItem
    analytics_stale: bool = True


class SettingItemOut(BaseModel):
    setting_key: str
    value: object
    category: str
    description: str | None = None
    updated_at: dt.datetime | None = None


class SettingsUpdateRequest(BaseModel):
    settings: dict[str, object]


class SettingsUpdateResponse(BaseModel):
    settings: list[SettingItemOut]
    analytics_stale: bool = False


class ImportErrorItem(BaseModel):
    row: int
    field: str
    message: str


class ImportSummaryResponse(BaseModel):
    dry_run: bool
    rows_total: int
    rows_inserted_or_updated: int
    rows_failed: int
    errors: list[ImportErrorItem]
    analytics_stale: bool = True


class SupplierOut(BaseModel):
    supplier_id: int
    supplier_code: str
    supplier_name: str
    contact_email: str | None = None
    contact_phone: str | None = None
    default_lead_time_days: int
    is_active: bool
    created_at: dt.datetime | None = None
    sku_count: int = 0


class SupplierCreateRequest(BaseModel):
    supplier_code: str = Field(min_length=1, max_length=30)
    supplier_name: str = Field(min_length=1, max_length=150)
    contact_email: str | None = None
    contact_phone: str | None = None
    default_lead_time_days: int = Field(default=7, ge=1, le=45)


class SupplierUpdateRequest(BaseModel):
    supplier_code: str | None = Field(default=None, min_length=1, max_length=30)
    supplier_name: str | None = Field(default=None, min_length=1, max_length=150)
    contact_email: str | None = None
    contact_phone: str | None = None
    default_lead_time_days: int | None = Field(default=None, ge=1, le=45)
    is_active: bool | None = None


class SupplierScorecardItem(BaseModel):
    supplier_id: int
    supplier_code: str
    supplier_name: str
    default_lead_time_days: int
    active_sku_count: int
    total_received_pos: int
    open_pos: int
    on_time_rate_pct: float | None = None
    in_full_rate_pct: float | None = None
    otif_rate_pct: float | None = None
    avg_delay_days: float | None = None
    avg_actual_lead_time: float | None = None
    total_spend: float = 0.0


class LoginRequest(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class UserOut(BaseModel):
    user_id: int | None = None
    username: str
    full_name: str
    role: str
    is_active: bool = True
    created_at: dt.datetime | None = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    role: Literal["ADMIN", "BUYER", "VIEWER"]


class UserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    role: Literal["ADMIN", "BUYER", "VIEWER"] | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=6, max_length=128)


class AuditLogItem(BaseModel):
    audit_id: int
    actor_username: str
    actor_role: str
    action: str
    entity_type: str
    entity_id: str | None = None
    payload_json: dict | list | None = None
    created_at: dt.datetime | None = None


class AuditLogListResponse(BaseModel):
    items: list[AuditLogItem]
    total: int
    page: int
    page_size: int


class AlertItem(BaseModel):
    alert_id: int
    alert_type: str
    severity: str
    dedupe_key: str
    product_id: int | None = None
    po_id: int | None = None
    title: str
    message: str
    is_read: bool
    acknowledged_by: str | None = None
    acknowledged_at: dt.datetime | None = None
    created_at: dt.datetime | None = None


class AlertListResponse(BaseModel):
    items: list[AlertItem]
    total: int
    unread_count: int
    page: int
    page_size: int


class AlertAckAllResponse(BaseModel):
    acknowledged_count: int


class PromoEventOut(BaseModel):
    event_id: int
    name: str
    event_type: Literal["PROMO", "HOLIDAY"]
    scope_type: Literal["ALL", "CATEGORY", "PRODUCT"]
    category_id: int | None = None
    category_name: str | None = None
    product_id: int | None = None
    sku_code: str | None = None
    start_date: dt.date
    end_date: dt.date
    uplift_pct: float
    is_active: bool
    created_at: dt.datetime | None = None


class PromoEventCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    event_type: Literal["PROMO", "HOLIDAY"]
    scope_type: Literal["ALL", "CATEGORY", "PRODUCT"]
    category_id: int | None = None
    product_id: int | None = None
    start_date: dt.date
    end_date: dt.date
    uplift_pct: float = Field(default=0.0, ge=-50.0, le=300.0)


class PromoEventUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    event_type: Literal["PROMO", "HOLIDAY"] | None = None
    scope_type: Literal["ALL", "CATEGORY", "PRODUCT"] | None = None
    category_id: int | None = None
    product_id: int | None = None
    start_date: dt.date | None = None
    end_date: dt.date | None = None
    uplift_pct: float | None = Field(default=None, ge=-50.0, le=300.0)
    is_active: bool | None = None


class ExecutiveKpisOut(BaseModel):
    total_skus: int
    critical_count: int
    warning_count: int
    overstock_count: int
    potential_lost_sales_value: float
    overstock_capital_tied: float
    open_po_count: int
    open_po_value: float
    unread_alerts_count: int
    avg_otif_pct: float | None = None
    pending_approval_po_count: int = 0
    expiring_soon_batches: int = 0
    capital_at_expiry_risk: float = 0.0


class ExecutiveSkuItem(BaseModel):
    product_id: int
    sku_code: str
    product_name: str
    category: str
    current_stock: int
    on_order_qty: int
    days_until_stockout: int | None = None
    recommended_order_qty: int
    risk_status: str | None = None
    unit_cost: float
    tied_capital: float = 0.0


class ExecutiveReportResponse(BaseModel):
    generated_at: dt.datetime
    as_of_date: dt.date | None = None
    currency_code: str
    kpis: ExecutiveKpisOut
    top_critical_skus: list[ExecutiveSkuItem]
    top_overstock_skus: list[ExecutiveSkuItem]
    supplier_scorecard: list[SupplierScorecardItem]


class WarehouseOut(BaseModel):
    warehouse_id: int
    code: str
    name: str
    region: str | None = None
    is_default: bool
    is_active: bool
    created_at: dt.datetime | None = None
    sku_count: int = 0
    total_units: int = 0


class WarehouseCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=120)
    region: str | None = Field(default=None, max_length=80)
    is_default: bool = False


class WarehouseUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=20)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    region: str | None = Field(default=None, max_length=80)
    is_default: bool | None = None
    is_active: bool | None = None


class WarehouseStockItem(BaseModel):
    warehouse_id: int
    warehouse_code: str
    warehouse_name: str
    product_id: int
    sku_code: str
    product_name: str
    category: str
    quantity: int
    local_min_stock: int
    unit_cost: float
    stock_value: float


class TransferRecommendationOut(BaseModel):
    product_id: int
    sku_code: str
    product_name: str
    from_warehouse_id: int
    from_warehouse_name: str
    to_warehouse_id: int
    to_warehouse_name: str
    donor_stock: int
    receiver_stock: int
    recommended_qty: int
    estimated_po_savings: float


class TransferCreateRequest(BaseModel):
    product_id: int
    from_warehouse_id: int
    to_warehouse_id: int
    quantity: int = Field(gt=0)
    notes: str | None = None


class TransferOut(BaseModel):
    transfer_id: int
    product_id: int
    sku_code: str | None = None
    product_name: str | None = None
    from_warehouse_id: int
    from_warehouse_name: str | None = None
    to_warehouse_id: int
    to_warehouse_name: str | None = None
    quantity: int
    status: str
    notes: str | None = None
    requested_by: str | None = None
    completed_at: dt.datetime | None = None
    created_at: dt.datetime | None = None


class TransferListResponse(BaseModel):
    items: list[TransferOut]
    total: int
    page: int
    page_size: int


class BatchOut(BaseModel):
    batch_id: int
    product_id: int
    sku_code: str
    product_name: str
    warehouse_id: int
    warehouse_code: str
    warehouse_name: str
    lot_code: str
    quantity: int
    expiry_date: dt.date
    received_date: dt.date
    days_to_expiry: int
    expiry_status: Literal["EXPIRED", "EXPIRING_SOON", "OK"]
    capital_value: float


class BatchSummaryOut(BaseModel):
    total_active_batches: int
    expired_batches: int
    expiring_soon_batches: int
    expired_units: int
    expiring_soon_units: int
    capital_at_expiry_risk: float


class BatchCreateRequest(BaseModel):
    product_id: int
    warehouse_id: int
    lot_code: str = Field(min_length=1, max_length=64)
    quantity: int = Field(gt=0)
    expiry_date: dt.date
    received_date: dt.date | None = None


class BatchConsumeRequest(BaseModel):
    quantity: int = Field(gt=0)


class PriceBreakTier(BaseModel):
    min_qty: int = Field(gt=0)
    discount_pct: float = Field(ge=0.0, le=50.0)


class PriceBreakCandidateOut(BaseModel):
    qty: int
    unit_cost: float
    discount_pct: float
    total_annual_cost: float


class PriceBreakEvalOut(BaseModel):
    optimal_qty: int
    optimal_unit_cost: float
    applied_discount_pct: float
    total_annual_cost: float
    base_qty: int
    base_total_annual_cost: float
    annual_savings: float
    candidates: list[PriceBreakCandidateOut]


class SupplierProductOut(BaseModel):
    sp_id: int
    product_id: int
    supplier_id: int
    supplier_code: str
    supplier_name: str
    unit_cost: float
    lead_time_days: int
    min_order_qty: int
    is_primary: bool
    price_breaks: list[PriceBreakTier]
    is_active: bool
    eval: PriceBreakEvalOut


class ProductSourcingResponse(BaseModel):
    product_id: int
    sku_code: str
    product_name: str
    annual_demand: float
    recommended_supplier_id: int | None = None
    offers: list[SupplierProductOut]


class SupplierProductUpsertRequest(BaseModel):
    product_id: int
    supplier_id: int
    unit_cost: float = Field(ge=0.0)
    lead_time_days: int = Field(default=7, ge=1, le=45)
    min_order_qty: int = Field(default=1, ge=1)
    is_primary: bool = False
    price_breaks: list[PriceBreakTier] = Field(default_factory=list)
