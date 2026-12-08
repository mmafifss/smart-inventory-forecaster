export type RiskStatus = "CRITICAL" | "WARNING" | "HEALTHY" | "OVERSTOCK";

export interface AbcXyzCell {
  cell: string;
  sku_count: number;
  revenue: number;
  revenue_share_pct: number;
}

export interface LastPipelineRun {
  run_id: number;
  status: string;
  finished_at: string | null;
}

export interface FeatureFlags {
  censored_correction: boolean;
  lt_variability: boolean;
  po_table: boolean;
  order_policy: "COVERAGE" | "EOQ";
  currency_code?: string;
  default_locale?: "en" | "id";
  auth_enabled?: boolean;
}

export interface DashboardSummary {
  as_of_date: string | null;
  total_skus: number;
  critical_stockout_count: number;
  warning_restock_count: number;
  overstock_count: number;
  potential_lost_sales_value: number;
  overstock_capital_tied: number;
  avg_model_mape: number | null;
  avg_model_wape: number | null;
  forecast_accuracy_pct: number | null;
  abc_xyz_matrix: AbcXyzCell[];
  last_pipeline_run: LastPipelineRun | null;
  historical_lost_sales_value_90d: number;
  skus_with_stockout_90d: number;
  projected_annual_savings: number;
  avg_lead_time_cv: number | null;
  open_po_count: number;
  open_po_value: number;
}

export interface ProductItem {
  product_id: number;
  sku_code: string;
  product_name: string;
  category: string;
  category_id?: number | null;
  supplier_id?: number | null;
  supplier_name?: string | null;
  warehouse_id?: number | null;
  warehouse_name?: string | null;
  is_active?: boolean;
  unit_cost: number;
  selling_price: number;
  current_stock: number;
  on_order_qty: number;
  lead_time_days: number;
  min_order_qty: number;
  abc_class: string | null;
  xyz_class: string | null;
  total_revenue_90d: number | null;
  cv_score: number | null;
  avg_daily_demand: number | null;
  demand_std_dev: number | null;
  demand_lead_time: number | null;
  demand_60d: number | null;
  safety_stock: number | null;
  reorder_point: number | null;
  recommended_order_qty: number | null;
  days_until_stockout: number | null;
  risk_status: RiskStatus | null;
  model_used: string | null;
  model_mape: number | null;
  model_wape: number | null;
  baseline_mape: number | null;
  low_confidence: boolean;
  as_of_date: string | null;
  order_multiple: number;
  ordering_cost: number;
  holding_cost_rate: number;
  lead_time_mean: number | null;
  lead_time_std: number | null;
  lead_time_obs: number | null;
  ss_method: string | null;
  eoq: number | null;
  order_policy: string | null;
  order_cycle_days: number | null;
  annual_cost_policy: number | null;
  annual_cost_baseline: number | null;
  censored_days_90d: number | null;
  censored_pct_90d: number | null;
  lost_units_90d: number | null;
  lost_revenue_90d: number | null;
  demand_corrected: boolean;
  long_stockout: boolean;
  data_status?: string;
  data_quality_score?: number | null;
  data_quality_tier?: "HIGH" | "MEDIUM" | "LOW" | "INSUFFICIENT" | null;
  data_quality_flags?: string[];
}

export interface ProductsResponse {
  items: ProductItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface HistoricalPoint {
  date: string;
  quantity_sold: number;
  is_promo: boolean;
}

export interface ForecastPoint {
  date: string;
  predicted_qty: number;
  lower_bound: number;
  upper_bound: number;
}

export interface InventoryProjectionPoint {
  date: string;
  projected_stock: number;
}

export interface ProductForecastResponse {
  product: ProductItem;
  historical: HistoricalPoint[];
  forecast: ForecastPoint[];
  inventory_projection: InventoryProjectionPoint[];
}

export interface SimulateRequest {
  lead_time_days: number;
  service_level_z: number;
  current_stock_override: number | null;
  lead_time_std_days?: number | null;
  order_policy?: "COVERAGE" | "EOQ" | null;
  promo_uplift_pct?: number;
}

export interface SimulationMetrics {
  safety_stock: number;
  reorder_point: number;
  recommended_order_qty: number;
  risk_status: RiskStatus;
  days_until_stockout: number | null;
  demand_lead_time: number;
  eoq: number;
  order_cycle_days: number | null;
  annual_cost_policy: number;
}

export interface SimulateResponse {
  baseline: SimulationMetrics;
  simulated: SimulationMetrics;
  delta: {
    safety_stock: number;
    reorder_point: number;
    recommended_order_qty: number;
    risk_status: string;
    days_until_stockout: number | null;
    demand_lead_time: number;
    eoq: number;
    order_cycle_days: number | null;
    annual_cost_policy: number;
  };
}

export interface DemandAdjustmentPoint {
  date: string;
  qty_raw: number;
  qty_adjusted: number;
  censored: boolean;
  end_stock: number | null;
}

export interface LeadTimeHistoryItem {
  po_id: number;
  order_date: string;
  received_date: string;
  actual_lead_time_days: number;
}

export interface LeadTimeHistogramBin {
  days: number;
  count: number;
}

export interface ProductLeadTimeResponse {
  configured_lead_time: number;
  lead_time_mean: number;
  lead_time_std: number;
  observations: number;
  history: LeadTimeHistoryItem[];
  histogram: LeadTimeHistogramBin[];
}

export interface PlannedItemOut {
  product_id: number;
  sku_code: string;
  product_name: string;
  category: string;
  abc_class: string | null;
  xyz_class: string | null;
  current_stock: number;
  on_order_qty: number;
  reorder_point: number;
  recommended_order_qty: number;
  unit_cost: number;
  min_order_qty: number;
  order_multiple: number;
  lead_time_days: number;
  risk_status: RiskStatus;
  days_until_stockout: number | null;
  approved_qty: number | null;
  is_partial: boolean | null;
  approved_cost: number | null;
}

export interface PlanResponse {
  approved: PlannedItemOut[];
  deferred: PlannedItemOut[];
  budget: number;
  budget_used: number;
  budget_remaining: number;
  residual_risk: {
    critical_deferred_count: number;
    estimated_lost_sales_value: number;
  };
}

export interface PurchaseOrderOut {
  po_id: number;
  product_id: number;
  sku_code: string | null;
  product_name: string | null;
  supplier_id?: number | null;
  supplier_name?: string | null;
  warehouse_id?: number | null;
  warehouse_name?: string | null;
  order_date: string;
  expected_date: string;
  received_date: string | null;
  quantity_ordered: number;
  quantity_received: number;
  unit_cost: number;
  status: "PENDING_APPROVAL" | "OPEN" | "RECEIVED" | "CANCELLED" | "REJECTED";
  actual_lead_time_days: number | null;
  approved_by?: string | null;
  approved_at?: string | null;
  rejection_reason?: string | null;
}

export interface PurchaseOrderListResponse {
  items: PurchaseOrderOut[];
  total: number;
  page: number;
  page_size: number;
}

export interface PurchaseOrderReceiveResponse extends PurchaseOrderOut {
  analytics_stale: boolean;
}

export interface PipelineTriggerResponse {
  run_id: number;
  status: "RUNNING";
}

export interface PipelineRunResponse {
  run_id: number;
  status: "RUNNING" | "SUCCESS" | "FAILED";
  trigger_source?: string;
  started_at: string;
  finished_at: string | null;
  as_of_date: string | null;
  skus_processed: number | null;
  skus_failed: number | null;
  avg_mape: number | null;
  avg_wape: number | null;
  duration_seconds: number | null;
  error_message: string | null;
  feature_flags?: Record<string, unknown> | null;
}

export interface PipelineRunListResponse {
  items: PipelineRunResponse[];
  total: number;
  page: number;
  page_size: number;
}

export interface PipelineAccuracyItem {
  product_id: number;
  sku_code: string;
  product_name: string;
  abc_class: string | null;
  xyz_class: string | null;
  model_used: string | null;
  model_mape: number | null;
  model_wape: number | null;
  baseline_mape: number | null;
  low_confidence: boolean;
}

export interface CategoryOut {
  category_id: number;
  code: string;
  name: string;
  description: string | null;
  is_active: boolean;
  created_at: string | null;
  sku_count: number;
}

export interface SettingItemOut {
  setting_key: string;
  value: unknown;
  category: string;
  description: string | null;
  updated_at: string | null;
}

export interface SettingsUpdateResponse {
  settings: SettingItemOut[];
  analytics_stale: boolean;
}

export interface ImportErrorItem {
  row: number;
  field: string;
  message: string;
}

export interface ImportSummaryResponse {
  dry_run: boolean;
  rows_total: number;
  rows_inserted_or_updated: number;
  rows_failed: number;
  errors: ImportErrorItem[];
  analytics_stale: boolean;
}

export type UserRole = "ADMIN" | "BUYER" | "VIEWER";

export interface UserOut {
  user_id: number | null;
  username: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string | null;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: UserOut;
}

export interface AlertItem {
  alert_id: number;
  alert_type: "CRITICAL_STOCKOUT" | "LONG_STOCKOUT" | "OVERDUE_PO";
  severity: "HIGH" | "MEDIUM";
  dedupe_key: string;
  product_id: number | null;
  po_id: number | null;
  title: string;
  message: string;
  is_read: boolean;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
  created_at: string | null;
}

export interface AlertListResponse {
  items: AlertItem[];
  total: number;
  unread_count: number;
  page: number;
  page_size: number;
}

export interface AlertAckAllResponse {
  acknowledged_count: number;
}

export interface AuditLogItem {
  audit_id: number;
  actor_username: string;
  actor_role: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  payload_json: Record<string, unknown> | unknown[] | null;
  created_at: string | null;
}

export interface AuditLogListResponse {
  items: AuditLogItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface SupplierOut {
  supplier_id: number;
  supplier_code: string;
  supplier_name: string;
  contact_email: string | null;
  contact_phone: string | null;
  default_lead_time_days: number;
  is_active: boolean;
  created_at: string | null;
  sku_count: number;
}

export interface SupplierScorecardItem {
  supplier_id: number;
  supplier_code: string;
  supplier_name: string;
  default_lead_time_days: number;
  active_sku_count: number;
  total_received_pos: number;
  open_pos: number;
  on_time_rate_pct: number | null;
  in_full_rate_pct: number | null;
  otif_rate_pct: number | null;
  avg_delay_days: number | null;
  avg_actual_lead_time: number | null;
  total_spend: number;
}

export interface PromoEventOut {
  event_id: number;
  name: string;
  event_type: "PROMO" | "HOLIDAY";
  scope_type: "ALL" | "CATEGORY" | "PRODUCT";
  category_id: number | null;
  category_name: string | null;
  product_id: number | null;
  sku_code: string | null;
  start_date: string;
  end_date: string;
  uplift_pct: number;
  is_active: boolean;
  created_at: string | null;
}

export interface SchedulerStatusResponse {
  enabled: boolean;
  interval_hours: number;
  hour_utc: number;
  last_run_at: string | null;
  next_run_eta: string | null;
}

export interface DigestResponse {
  sent: boolean;
  detail: string;
}

export interface ExecutiveKpisOut {
  total_skus: number;
  critical_count: number;
  warning_count: number;
  overstock_count: number;
  potential_lost_sales_value: number;
  overstock_capital_tied: number;
  open_po_count: number;
  open_po_value: number;
  unread_alerts_count: number;
  avg_otif_pct: number | null;
}

export interface ExecutiveSkuItem {
  product_id: number;
  sku_code: string;
  product_name: string;
  category: string;
  current_stock: number;
  on_order_qty: number;
  days_until_stockout: number | null;
  recommended_order_qty: number;
  risk_status: string | null;
  unit_cost: number;
  tied_capital: number;
}

export interface ExecutiveReportResponse {
  generated_at: string;
  as_of_date: string | null;
  currency_code: string;
  kpis: ExecutiveKpisOut;
  top_critical_skus: ExecutiveSkuItem[];
  top_overstock_skus: ExecutiveSkuItem[];
  supplier_scorecard: SupplierScorecardItem[];
}

export interface WarehouseOut {
  warehouse_id: number;
  code: string;
  name: string;
  region: string | null;
  is_default: boolean;
  is_active: boolean;
  created_at: string | null;
  sku_count: number;
  total_units: number;
}

export interface WarehouseStockItem {
  warehouse_id: number;
  warehouse_code: string;
  warehouse_name: string;
  product_id: number;
  sku_code: string;
  product_name: string;
  category: string;
  quantity: number;
  local_min_stock: number;
  unit_cost: number;
  stock_value: number;
}

export interface TransferRecommendationOut {
  product_id: number;
  sku_code: string;
  product_name: string;
  from_warehouse_id: number;
  from_warehouse_name: string;
  to_warehouse_id: number;
  to_warehouse_name: string;
  donor_stock: number;
  receiver_stock: number;
  recommended_qty: number;
  estimated_po_savings: number;
}

export interface TransferOut {
  transfer_id: number;
  product_id: number;
  sku_code: string | null;
  product_name: string | null;
  from_warehouse_id: number;
  from_warehouse_name: string | null;
  to_warehouse_id: number;
  to_warehouse_name: string | null;
  quantity: number;
  status: "REQUESTED" | "IN_TRANSIT" | "COMPLETED" | "CANCELLED";
  notes: string | null;
  requested_by: string | null;
  completed_at: string | null;
  created_at: string | null;
}

export interface TransferListResponse {
  items: TransferOut[];
  total: number;
  page: number;
  page_size: number;
}

export interface BatchOut {
  batch_id: number;
  product_id: number;
  sku_code: string;
  product_name: string;
  warehouse_id: number;
  warehouse_code: string;
  warehouse_name: string;
  lot_code: string;
  quantity: number;
  expiry_date: string;
  received_date: string;
  days_to_expiry: number;
  expiry_status: "EXPIRED" | "EXPIRING_SOON" | "OK";
  capital_value: number;
}

export interface BatchSummaryOut {
  total_active_batches: number;
  expired_batches: number;
  expiring_soon_batches: number;
  expired_units: number;
  expiring_soon_units: number;
  capital_at_expiry_risk: number;
}

export interface PriceBreakTier {
  min_qty: number;
  discount_pct: number;
}

export interface PriceBreakEvalOut {
  optimal_qty: number;
  optimal_unit_cost: number;
  applied_discount_pct: number;
  total_annual_cost: number;
  base_qty: number;
  base_total_annual_cost: number;
  annual_savings: number;
}

export interface SupplierProductOut {
  sp_id: number;
  product_id: number;
  supplier_id: number;
  supplier_code: string;
  supplier_name: string;
  unit_cost: number;
  lead_time_days: number;
  min_order_qty: number;
  is_primary: boolean;
  price_breaks: PriceBreakTier[];
  is_active: boolean;
  eval: PriceBreakEvalOut;
}

export interface ProductSourcingResponse {
  product_id: number;
  sku_code: string;
  product_name: string;
  annual_demand: number;
  recommended_supplier_id: number | null;
  offers: SupplierProductOut[];
}

// --- Phase 9: Defensive Ingestion, Quarantine & Data Health ---
export interface DataPrepInspectResponse {
  filename: string;
  file_type: "csv" | "tsv" | "xlsx";
  encoding: string;
  delimiter: string | null;
  sheets: string[];
  selected_sheet: string | null;
  detected_header_row: number;
  headers: string[];
  total_raw_rows: number;
  stripped_footer_rows: number;
  sample_rows: Record<string, string>[];
  suggested_mapping: Record<string, string>;
}

export interface DataPrepSummary {
  total_rows: number;
  clean_rows: number;
  skipped_status_rows: number;
  auto_fixed_rows: number;
  aggregated_from_rows: number;
  negative_adjusted_rows: number;
  quarantined_rows: number;
  draft_skus_created?: number;
}

export interface DataPrepPreviewResponse {
  summary: DataPrepSummary;
  sample_clean_rows: Record<string, unknown>[];
  sample_quarantine_rows: {
    row_number: number;
    raw_payload: Record<string, unknown>;
    error_code: string;
    error_message: string;
  }[];
  column_mapping: Record<string, string>;
}

export interface DataPrepCommitResponse {
  batch_id: number;
  replay: boolean;
  status: "COMPLETED" | "PARTIAL" | "FAILED";
  summary: DataPrepSummary;
  quarantine_count: number;
  analytics_stale: boolean;
}

export interface ImportProfileOut {
  id: number;
  name: string;
  target_kind: "products" | "daily_sales";
  column_mapping: Record<string, string>;
  cleaning_rules: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface ImportBatchOut {
  id: number;
  source_name: string;
  target_kind: "products" | "daily_sales";
  status: string;
  total_rows: number;
  clean_rows: number;
  auto_fixed_rows: number;
  quarantined_rows: number;
  actor_name: string | null;
  created_at: string;
}

export interface QuarantineRowOut {
  id: number;
  batch_id: number;
  source_name: string;
  target_kind: "products" | "daily_sales";
  row_number: number;
  raw_payload: Record<string, unknown>;
  error_code: string;
  error_message: string;
  status: string;
}

export interface DataHealthSkuOut {
  product_id: number;
  sku_code: string;
  product_name: string;
  category: string;
  unit_cost: number;
  selling_price: number;
  current_stock: number;
  lead_time_days: number;
  min_order_qty: number;
  data_status: string;
  data_quality_score: number;
  data_quality_tier: "HIGH" | "MEDIUM" | "LOW" | "INSUFFICIENT";
  data_quality_flags: string[];
}

export interface DataHealthSummaryOut {
  avg_score: number;
  tiers: Record<"HIGH" | "MEDIUM" | "LOW" | "INSUFFICIENT", number>;
  draft_sku_count: number;
  open_quarantine_count: number;
  closure_count: number;
  flagged_skus: DataHealthSkuOut[];
}

export interface ClosureOut {
  id: number;
  closure_date: string;
  reason: string;
  warehouse_id: number | null;
  warehouse_name: string | null;
  created_at: string;
}
