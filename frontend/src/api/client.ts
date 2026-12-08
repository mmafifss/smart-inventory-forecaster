import type {
  AlertAckAllResponse,
  AlertItem,
  AlertListResponse,
  AuditLogListResponse,
  BatchOut,
  BatchSummaryOut,
  CategoryOut,
  ClosureOut,
  DashboardSummary,
  DataHealthSummaryOut,
  DataPrepCommitResponse,
  DataPrepInspectResponse,
  DataPrepPreviewResponse,
  DemandAdjustmentPoint,
  DigestResponse,
  ExecutiveReportResponse,
  FeatureFlags,
  ImportBatchOut,
  ImportProfileOut,
  ImportSummaryResponse,
  LoginResponse,
  PipelineAccuracyItem,
  PipelineRunListResponse,
  PipelineRunResponse,
  PipelineTriggerResponse,
  PlanResponse,
  ProductForecastResponse,
  ProductLeadTimeResponse,
  ProductSourcingResponse,
  ProductsResponse,
  PromoEventOut,
  PurchaseOrderListResponse,
  PurchaseOrderOut,
  PurchaseOrderReceiveResponse,
  QuarantineRowOut,
  SchedulerStatusResponse,
  SettingItemOut,
  SettingsUpdateResponse,
  SimulateRequest,
  SimulateResponse,
  SupplierOut,
  SupplierScorecardItem,
  TransferListResponse,
  TransferOut,
  TransferRecommendationOut,
  UserOut,
  UserRole,
  WarehouseOut,
  WarehouseStockItem,
} from "../types/api";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export const TOKEN_STORAGE_KEY = "sdife_token";

export function getAuthHeaders(): Record<string, string> {
  const token = typeof window !== "undefined" ? window.localStorage.getItem(TOKEN_STORAGE_KEY) : null;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  const auth = getAuthHeaders();
  if (auth.Authorization && !headers.has("Authorization")) {
    headers.set("Authorization", auth.Authorization);
  }
  const res = await fetch(url, { ...init, headers });
  if (!res.ok) {
    if (res.status === 401 && !url.includes("/api/auth/login") && typeof window !== "undefined") {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
      window.dispatchEvent(new Event("sdife:unauthorized"));
    }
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
  supplier_id?: number;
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

export function planPurchaseRequisition(
  budget: number,
  strategy: "GREEDY" | "VALUE_PER_DOLLAR" = "GREEDY"
): Promise<PlanResponse> {
  return requestJson<PlanResponse>("/api/purchase-requisition/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ budget, strategy }),
  });
}

export function fetchPurchaseOrders(params: {
  status?: string;
  product_id?: number;
  supplier_id?: number;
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
  items: { product_id: number; quantity: number; warehouse_id?: number | null; supplier_id?: number | null }[]
): Promise<PurchaseOrderOut[]> {
  return requestJson<PurchaseOrderOut[]>("/api/purchase-orders", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ items }),
  });
}

export function receivePurchaseOrder(
  poId: number,
  body: {
    quantity_received: number;
    received_date: string | null;
    lot_code?: string | null;
    expiry_date?: string | null;
  }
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
    headers: getAuthHeaders(),
    body: form,
  });
  const body = (await res.json()) as ImportSummaryResponse | { detail?: string };
  if (!res.ok) {
    if (res.status === 401 && typeof window !== "undefined") {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
      window.dispatchEvent(new Event("sdife:unauthorized"));
    }
    if ("errors" in body && Array.isArray(body.errors)) {
      return body as ImportSummaryResponse;
    }
    throw new ApiError(res.status, (body as { detail?: string })?.detail || `HTTP ${res.status}`);
  }
  return body as ImportSummaryResponse;
}

// --- Auth & Users (Phase 4) ---
export function loginUser(username: string, password: string): Promise<LoginResponse> {
  return requestJson<LoginResponse>("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
}

export function fetchCurrentUser(): Promise<UserOut> {
  return requestJson<UserOut>("/api/auth/me");
}

export function fetchUsers(): Promise<UserOut[]> {
  return requestJson<UserOut[]>("/api/admin/users");
}

export function createUser(body: {
  username: string;
  full_name: string;
  password: string;
  role: UserRole;
}): Promise<UserOut> {
  return requestJson<UserOut>("/api/admin/users", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function updateUser(
  userId: number,
  body: { full_name?: string; role?: UserRole; is_active?: boolean; password?: string }
): Promise<UserOut> {
  return requestJson<UserOut>(`/api/admin/users/${userId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// --- Alerts & Audit Logs (Phase 4) ---
export function fetchAlerts(unreadOnly = false, page = 1, pageSize = 25): Promise<AlertListResponse> {
  return requestJson<AlertListResponse>(
    `/api/alerts?unread_only=${unreadOnly}&page=${page}&page_size=${pageSize}`
  );
}

export function acknowledgeAlert(alertId: number): Promise<AlertItem> {
  return requestJson<AlertItem>(`/api/alerts/${alertId}/ack`, { method: "POST" });
}

export function acknowledgeAllAlerts(): Promise<AlertAckAllResponse> {
  return requestJson<AlertAckAllResponse>("/api/alerts/ack-all", { method: "POST" });
}

export function fetchAuditLogs(params: {
  actor?: string;
  action?: string;
  entity_type?: string;
  page?: number;
  page_size?: number;
} = {}): Promise<AuditLogListResponse> {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  });
  return requestJson<AuditLogListResponse>(`/api/audit-logs?${qs.toString()}`);
}

// --- Suppliers & Scorecard (Phase 4) ---
export function fetchSuppliers(includeInactive = false): Promise<SupplierOut[]> {
  return requestJson<SupplierOut[]>(`/api/master/suppliers?include_inactive=${includeInactive}`);
}

export function createSupplier(body: {
  supplier_code: string;
  supplier_name: string;
  contact_email?: string | null;
  contact_phone?: string | null;
  default_lead_time_days: number;
}): Promise<SupplierOut> {
  return requestJson<SupplierOut>("/api/master/suppliers", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function updateSupplier(
  supplierId: number,
  body: {
    supplier_code?: string;
    supplier_name?: string;
    contact_email?: string | null;
    contact_phone?: string | null;
    default_lead_time_days?: number;
    is_active?: boolean;
  }
): Promise<SupplierOut> {
  return requestJson<SupplierOut>(`/api/master/suppliers/${supplierId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function deleteSupplier(supplierId: number): Promise<SupplierOut> {
  return requestJson<SupplierOut>(`/api/master/suppliers/${supplierId}`, { method: "DELETE" });
}

export function fetchSupplierScorecard(): Promise<SupplierScorecardItem[]> {
  return requestJson<SupplierScorecardItem[]>("/api/suppliers/scorecard");
}

// --- Phase 5: Promo Events, Scheduler & Executive Reports ---
export function fetchPromoEvents(includeInactive = false): Promise<PromoEventOut[]> {
  return requestJson<PromoEventOut[]>(`/api/promo-events?include_inactive=${includeInactive}`);
}

export function createPromoEvent(body: {
  name: string;
  event_type: "PROMO" | "HOLIDAY";
  scope_type: "ALL" | "CATEGORY" | "PRODUCT";
  category_id?: number | null;
  product_id?: number | null;
  start_date: string;
  end_date: string;
  uplift_pct: number;
}): Promise<PromoEventOut> {
  return requestJson<PromoEventOut>("/api/promo-events", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function updatePromoEvent(
  eventId: number,
  body: Partial<{
    name: string;
    event_type: "PROMO" | "HOLIDAY";
    scope_type: "ALL" | "CATEGORY" | "PRODUCT";
    category_id: number | null;
    product_id: number | null;
    start_date: string;
    end_date: string;
    uplift_pct: number;
    is_active: boolean;
  }>
): Promise<PromoEventOut> {
  return requestJson<PromoEventOut>(`/api/promo-events/${eventId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function deletePromoEvent(eventId: number): Promise<PromoEventOut> {
  return requestJson<PromoEventOut>(`/api/promo-events/${eventId}`, { method: "DELETE" });
}

export function fetchSchedulerStatus(): Promise<SchedulerStatusResponse> {
  return requestJson<SchedulerStatusResponse>("/api/pipeline/scheduler/status");
}

export function triggerSchedulerDigest(): Promise<DigestResponse> {
  return requestJson<DigestResponse>("/api/pipeline/scheduler/digest", { method: "POST" });
}

export function fetchExecutiveReport(): Promise<ExecutiveReportResponse> {
  return requestJson<ExecutiveReportResponse>("/api/reports/executive/summary");
}

// --- Phase 6: Multi-Warehouse, Transfers & FEFO Batches ---
export function fetchWarehouses(includeInactive = false): Promise<WarehouseOut[]> {
  return requestJson<WarehouseOut[]>(`/api/master/warehouses?include_inactive=${includeInactive}`);
}

export function createWarehouse(body: {
  code: string;
  name: string;
  region?: string | null;
  is_default?: boolean;
}): Promise<WarehouseOut> {
  return requestJson<WarehouseOut>("/api/master/warehouses", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function updateWarehouse(
  warehouseId: number,
  body: Partial<{
    code: string;
    name: string;
    region: string | null;
    is_default: boolean;
    is_active: boolean;
  }>
): Promise<WarehouseOut> {
  return requestJson<WarehouseOut>(`/api/master/warehouses/${warehouseId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function deleteWarehouse(warehouseId: number): Promise<WarehouseOut> {
  return requestJson<WarehouseOut>(`/api/master/warehouses/${warehouseId}`, { method: "DELETE" });
}

export function fetchWarehouseStock(warehouseId?: number): Promise<WarehouseStockItem[]> {
  const qs = warehouseId ? `?warehouse_id=${warehouseId}` : "";
  return requestJson<WarehouseStockItem[]>(`/api/warehouses/stock${qs}`);
}

export function fetchTransferRecommendations(): Promise<TransferRecommendationOut[]> {
  return requestJson<TransferRecommendationOut[]>("/api/transfers/recommendations");
}

export function fetchTransfers(status?: string): Promise<TransferListResponse> {
  const qs = status ? `?status=${status}` : "";
  return requestJson<TransferListResponse>(`/api/transfers${qs}`);
}

export function createTransfer(body: {
  product_id: number;
  from_warehouse_id: number;
  to_warehouse_id: number;
  quantity: number;
  notes?: string | null;
}): Promise<TransferOut> {
  return requestJson<TransferOut>("/api/transfers", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function dispatchTransfer(transferId: number): Promise<TransferOut> {
  return requestJson<TransferOut>(`/api/transfers/${transferId}/dispatch`, { method: "POST" });
}

export function completeTransfer(transferId: number): Promise<TransferOut> {
  return requestJson<TransferOut>(`/api/transfers/${transferId}/complete`, { method: "POST" });
}

export function cancelTransfer(transferId: number): Promise<TransferOut> {
  return requestJson<TransferOut>(`/api/transfers/${transferId}/cancel`, { method: "POST" });
}

export function fetchBatches(warehouseId?: number): Promise<BatchOut[]> {
  const qs = warehouseId ? `?warehouse_id=${warehouseId}` : "";
  return requestJson<BatchOut[]>(`/api/batches${qs}`);
}

export function fetchBatchesSummary(): Promise<BatchSummaryOut> {
  return requestJson<BatchSummaryOut>("/api/batches/summary");
}

export function createBatch(body: {
  product_id: number;
  warehouse_id: number;
  lot_code: string;
  quantity: number;
  expiry_date: string;
}): Promise<BatchOut> {
  return requestJson<BatchOut>("/api/batches", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function consumeBatch(batchId: number, quantity: number): Promise<BatchOut> {
  return requestJson<BatchOut>(`/api/batches/${batchId}/consume`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ quantity }),
  });
}

// --- Phase 7: Multi-Supplier Sourcing & PO Approvals ---
export function fetchProductSourcing(productId: number): Promise<ProductSourcingResponse> {
  return requestJson<ProductSourcingResponse>(`/api/sourcing/products/${productId}`);
}

export function upsertSupplierProduct(body: {
  product_id: number;
  supplier_id: number;
  unit_cost: number;
  lead_time_days: number;
  min_order_qty: number;
  is_primary: boolean;
  price_breaks: { min_qty: number; discount_pct: number }[];
}): Promise<ProductSourcingResponse> {
  return requestJson<ProductSourcingResponse>("/api/sourcing/supplier-products", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function deleteSupplierProduct(spId: number): Promise<{ sp_id: number; is_active: boolean }> {
  return requestJson<{ sp_id: number; is_active: boolean }>(`/api/sourcing/supplier-products/${spId}`, {
    method: "DELETE",
  });
}

export function approvePurchaseOrder(poId: number): Promise<PurchaseOrderOut> {
  return requestJson<PurchaseOrderOut>(`/api/purchase-orders/${poId}/approve`, { method: "POST" });
}

export function rejectPurchaseOrder(poId: number, reason?: string): Promise<PurchaseOrderOut> {
  return requestJson<PurchaseOrderOut>(`/api/purchase-orders/${poId}/reject`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reason: reason ?? null }),
  });
}

// --- Phase 9: Defensive Data Ingestion, Quarantine & Data Health ---
export async function inspectDataPrepFile(
  file: File,
  targetKind: "products" | "daily_sales",
  opts?: { sheet_name?: string; header_row?: number },
): Promise<DataPrepInspectResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("target_kind", targetKind);
  if (opts?.sheet_name) form.append("sheet_name", opts.sheet_name);
  if (opts?.header_row !== undefined) form.append("header_row", String(opts.header_row));
  const res = await fetch("/api/data-prep/inspect", { method: "POST", body: form, headers: getAuthHeaders() });
  if (!res.ok) throw new ApiError(res.status, await res.text());
  return (await res.json()) as DataPrepInspectResponse;
}

export async function previewDataPrepFile(
  file: File,
  targetKind: "products" | "daily_sales",
  columnMapping: Record<string, string>,
  cleaningRules: Record<string, unknown>,
  opts?: { sheet_name?: string; header_row?: number },
): Promise<DataPrepPreviewResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("target_kind", targetKind);
  form.append("column_mapping", JSON.stringify(columnMapping));
  form.append("cleaning_rules", JSON.stringify(cleaningRules));
  if (opts?.sheet_name) form.append("sheet_name", opts.sheet_name);
  if (opts?.header_row !== undefined) form.append("header_row", String(opts.header_row));
  const res = await fetch("/api/data-prep/preview", { method: "POST", body: form, headers: getAuthHeaders() });
  if (!res.ok) throw new ApiError(res.status, await res.text());
  return (await res.json()) as DataPrepPreviewResponse;
}

export async function commitDataPrepFile(
  file: File,
  targetKind: "products" | "daily_sales",
  columnMapping: Record<string, string>,
  cleaningRules: Record<string, unknown>,
  opts?: {
    orphan_policy?: "QUARANTINE" | "AUTO_CREATE_DRAFT";
    conflict_mode?: "UPSERT" | "REPLACE_DATE_RANGE";
    profile_id?: number | null;
    sheet_name?: string;
    header_row?: number;
  },
): Promise<DataPrepCommitResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("target_kind", targetKind);
  form.append("column_mapping", JSON.stringify(columnMapping));
  form.append("cleaning_rules", JSON.stringify(cleaningRules));
  if (opts?.orphan_policy) form.append("orphan_policy", opts.orphan_policy);
  if (opts?.conflict_mode) form.append("conflict_mode", opts.conflict_mode);
  if (opts?.profile_id) form.append("profile_id", String(opts.profile_id));
  if (opts?.sheet_name) form.append("sheet_name", opts.sheet_name);
  if (opts?.header_row !== undefined) form.append("header_row", String(opts.header_row));
  const res = await fetch("/api/data-prep/commit", { method: "POST", body: form, headers: getAuthHeaders() });
  if (!res.ok) throw new ApiError(res.status, await res.text());
  return (await res.json()) as DataPrepCommitResponse;
}

export function fetchImportProfiles(): Promise<ImportProfileOut[]> {
  return requestJson<ImportProfileOut[]>("/api/data-prep/profiles");
}

export function saveImportProfile(body: {
  name: string;
  target_kind: "products" | "daily_sales";
  column_mapping: Record<string, string>;
  cleaning_rules: Record<string, unknown>;
}): Promise<ImportProfileOut> {
  return requestJson<ImportProfileOut>("/api/data-prep/profiles", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function deleteImportProfile(id: number): Promise<{ deleted: boolean }> {
  return requestJson<{ deleted: boolean }>(`/api/data-prep/profiles/${id}`, { method: "DELETE" });
}

export function fetchImportBatches(): Promise<ImportBatchOut[]> {
  return requestJson<ImportBatchOut[]>("/api/data-prep/batches");
}

export function fetchQuarantineRows(status = "OPEN"): Promise<QuarantineRowOut[]> {
  return requestJson<QuarantineRowOut[]>(`/api/data-prep/quarantine?status=${encodeURIComponent(status)}`);
}

export function resolveQuarantineRow(
  rowId: number,
  editedPayload: Record<string, unknown>,
  orphanPolicy: "QUARANTINE" | "AUTO_CREATE_DRAFT" = "QUARANTINE",
): Promise<{ resolved: boolean }> {
  return requestJson<{ resolved: boolean }>(
    `/api/data-prep/quarantine/${rowId}/resolve?orphan_policy=${orphanPolicy}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ edited_payload: editedPayload }),
    },
  );
}

export function dismissQuarantineRow(rowId: number): Promise<{ dismissed: boolean }> {
  return requestJson<{ dismissed: boolean }>(`/api/data-prep/quarantine/${rowId}/dismiss`, { method: "POST" });
}

export function fetchDataHealthSummary(): Promise<DataHealthSummaryOut> {
  return requestJson<DataHealthSummaryOut>("/api/data-health/summary");
}

export function fetchClosures(): Promise<ClosureOut[]> {
  return requestJson<ClosureOut[]>("/api/data-health/closures");
}

export function createClosure(body: {
  closure_date: string;
  reason: string;
  warehouse_id?: number | null;
}): Promise<ClosureOut> {
  return requestJson<ClosureOut>("/api/data-health/closures", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function deleteClosure(id: number): Promise<{ deleted: boolean }> {
  return requestJson<{ deleted: boolean }>(`/api/data-health/closures/${id}`, { method: "DELETE" });
}

export function activateDraftProduct(
  productId: number,
  body: {
    product_name: string;
    category: string;
    unit_cost: number;
    selling_price: number;
    lead_time_days: number;
    min_order_qty: number;
    current_stock: number;
  },
): Promise<{ product_id: number; sku_code: string; data_status: string }> {
  return requestJson<{ product_id: number; sku_code: string; data_status: string }>(
    `/api/data-health/products/${productId}/activate-draft`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
  );
}
