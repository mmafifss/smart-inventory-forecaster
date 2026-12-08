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
}

export interface ProductItem {
  product_id: number;
  sku_code: string;
  product_name: string;
  category: string;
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
}

export interface SimulationMetrics {
  safety_stock: number;
  reorder_point: number;
  recommended_order_qty: number;
  risk_status: RiskStatus;
  days_until_stockout: number | null;
  demand_lead_time: number;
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
  };
}

export interface PipelineTriggerResponse {
  run_id: number;
  status: "RUNNING";
}

export interface PipelineRunResponse {
  run_id: number;
  status: "RUNNING" | "SUCCESS" | "FAILED";
  started_at: string;
  finished_at: string | null;
  as_of_date: string | null;
  skus_processed: number | null;
  skus_failed: number | null;
  avg_mape: number | null;
  avg_wape: number | null;
  duration_seconds: number | null;
  error_message: string | null;
}
