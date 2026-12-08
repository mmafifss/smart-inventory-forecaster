import type {
  CategoryOut,
  DashboardSummary,
  DemandAdjustmentPoint,
  FeatureFlags,
  ImportSummaryResponse,
  PipelineAccuracyItem,
  PipelineRunListResponse,
  PipelineRunResponse,
  PipelineTriggerResponse,
  PlanResponse,
  ProductForecastResponse,
  ProductLeadTimeResponse,
  ProductsResponse,
  PurchaseOrderListResponse,
  PurchaseOrderOut,
  PurchaseOrderReceiveResponse,
  SettingItemOut,
  SettingsUpdateResponse,
  SimulateRequest,
  SimulateResponse,
} from "../types/api";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export interface ProductQueryParams {
  category?: string;
  risk_status?: string;
  abc_class?: string;
  xyz_class?: string;
  search?: string;
  needs_reorder?: boolean;
  include_inactive?: boolean;
  page?: number;
  page_size?: number;
  sort_by?: string;
  sort_dir?: "asc" | "desc";
}

export function fetchDashboardSummary(): Promise<DashboardSummary> {
  return requestJson<DashboardSummary>("/api/dashboard/summary");
}

export function fetchCategories(): Promise<string[]> {
  return requestJson<string[]>("/api/products/categories");
}

export function fetchProducts(params: ProductQueryParams): Promise<ProductsResponse> {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") {
      qs.set(k, String(v));
    }
  });
  return requestJson<ProductsResponse>(`/api/products?${qs.toString()}`);
}

export function fetchProductForecast(productId: number): Promise<ProductForecastResponse> {
  return requestJson<ProductForecastResponse>(`/api/products/${productId}/forecast`);
}

export function simulateProduct(
  productId: number,
  payload: SimulateRequest,
  signal?: AbortSignal
): Promise<SimulateResponse> {
  return requestJson<SimulateResponse>(`/api/products/${productId}/simulate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
}

export function triggerPipelineRun(): Promise<PipelineTriggerResponse> {
  return requestJson<PipelineTriggerResponse>("/api/pipeline/run", {
    method: "POST",
  });
}

export function fetchPipelineRun(runId: number): Promise<PipelineRunResponse> {
  return requestJson<PipelineRunResponse>(`/api/pipeline/runs/${runId}`);
}

export function fetchFeatureFlags(): Promise<FeatureFlags> {
  return requestJson<FeatureFlags>("/api/config/features");
}

export function fetchDemandAdjustment(productId: number): Promise<DemandAdjustmentPoint[]> {
  return requestJson<DemandAdjustmentPoint[]>(`/api/products/${productId}/demand-adjustment`);
}

export function fetchProductLeadTime(productId: number): Promise<ProductLeadTimeResponse> {
  return requestJson<ProductLeadTimeResponse>(`/api/products/${productId}/lead-time`);
}

export function planPurchaseRequisition(budget: number): Promise<PlanResponse> {
  return requestJson<PlanResponse>("/api/purchase-requisition/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ budget }),
  });
}

export function fetchPurchaseOrders(params: {
  status?: string;
  product_id?: number;
  page?: number;
  page_size?: number;
}): Promise<PurchaseOrderListResponse> {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  });
  return requestJson<PurchaseOrderListResponse>(`/api/purchase-orders?${qs.toString()}`);
}

export function createPurchaseOrders(
  items: { product_id: number; quantity: number }[]
): Promise<PurchaseOrderOut[]> {
  return requestJson<PurchaseOrderOut[]>("/api/purchase-orders", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ items }),
  });
}

export function receivePurchaseOrder(
  poId: number,
  body: { quantity_received: number; received_date: string | null }
): Promise<PurchaseOrderReceiveResponse> {
  return requestJson<PurchaseOrderReceiveResponse>(`/api/purchase-orders/${poId}/receive`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function cancelPurchaseOrder(poId: number): Promise<PurchaseOrderOut> {
  return requestJson<PurchaseOrderOut>(`/api/purchase-orders/${poId}/cancel`, {
    method: "POST",
  });
}

export function fetchMasterCategories(includeInactive = false): Promise<CategoryOut[]> {
  return requestJson<CategoryOut[]>(`/api/master/categories?include_inactive=${includeInactive}`);
}

export function createMasterCategory(body: {
  code: string;
  name: string;
  description?: string | null;
}): Promise<CategoryOut> {
  return requestJson<CategoryOut>("/api/master/categories", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function updateMasterCategory(
  categoryId: number,
  body: { code?: string; name?: string; description?: string | null; is_active?: boolean }
): Promise<CategoryOut> {
  return requestJson<CategoryOut>(`/api/master/categories/${categoryId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function deleteMasterCategory(categoryId: number): Promise<CategoryOut> {
  return requestJson<CategoryOut>(`/api/master/categories/${categoryId}`, {
    method: "DELETE",
  });
}

export function createMasterProduct(body: Record<string, unknown>): Promise<unknown> {
  return requestJson("/api/master/products", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function updateMasterProduct(
  productId: number,
  body: Record<string, unknown>
): Promise<unknown> {
  return requestJson(`/api/master/products/${productId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function toggleMasterProductStatus(
  productId: number,
  is_active: boolean
): Promise<unknown> {
  return requestJson(`/api/master/products/${productId}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ is_active }),
  });
}

export function fetchSettings(): Promise<SettingItemOut[]> {
  return requestJson<SettingItemOut[]>("/api/settings");
}

export function updateSettings(
  settings: Record<string, unknown>
): Promise<SettingsUpdateResponse> {
  return requestJson<SettingsUpdateResponse>("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ settings }),
  });
}

export function resetSettings(): Promise<SettingsUpdateResponse> {
  return requestJson<SettingsUpdateResponse>("/api/settings/reset", { method: "POST" });
}

export function fetchPipelineRuns(page = 1, pageSize = 20): Promise<PipelineRunListResponse> {
  return requestJson<PipelineRunListResponse>(`/api/pipeline/runs?page=${page}&page_size=${pageSize}`);
}

export function fetchPipelineAccuracy(): Promise<PipelineAccuracyItem[]> {
  return requestJson<PipelineAccuracyItem[]>("/api/pipeline/accuracy");
}

export async function uploadImportCsv(
  kind: "products" | "daily-sales",
  file: File,
  dryRun: boolean
): Promise<ImportSummaryResponse> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`/api/imports/${kind}?dry_run=${dryRun}`, {
    method: "POST",
    body: form,
  });
  const body = (await res.json()) as ImportSummaryResponse | { detail?: string };
  if (!res.ok) {
    if ("errors" in body && Array.isArray(body.errors)) {
      return body as ImportSummaryResponse;
    }
    throw new ApiError(res.status, (body as { detail?: string })?.detail || `HTTP ${res.status}`);
  }
  return body as ImportSummaryResponse;
}
