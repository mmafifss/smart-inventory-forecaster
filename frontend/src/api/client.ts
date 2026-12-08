import type {
  DashboardSummary,
  PipelineRunResponse,
  PipelineTriggerResponse,
  ProductForecastResponse,
  ProductsResponse,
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
