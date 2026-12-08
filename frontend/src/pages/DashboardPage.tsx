import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3 } from "lucide-react";
import {
  ApiError,
  fetchCategories,
  fetchDashboardSummary,
  fetchDemandAdjustment,
  fetchFeatureFlags,
  fetchPipelineRun,
  fetchProductForecast,
  fetchProductLeadTime,
  fetchProducts,
  triggerPipelineRun,
} from "../api/client";
import { AbcXyzMatrix } from "../components/AbcXyzMatrix";
import { ForecastChart } from "../components/ForecastChart";
import { KpiCards } from "../components/KpiCards";
import { LeadTimePanel } from "../components/LeadTimePanel";
import { PrPlannerDrawer } from "../components/PrPlannerDrawer";
import { RestockTable } from "../components/RestockTable";
import { WhatIfSimulator } from "../components/WhatIfSimulator";
import { PurchaseOrdersPage } from "./PurchaseOrdersPage";

export function DashboardPage() {
  const queryClient = useQueryClient();

  const [activeView, setActiveView] = useState<"dashboard" | "purchase-orders">("dashboard");
  const [plannerOpen, setPlannerOpen] = useState(false);

  const [selectedProductId, setSelectedProductId] = useState<number | null>(null);
  const [selectedMatrixCell, setSelectedMatrixCell] = useState<string | null>(null);
  const [category, setCategory] = useState("");
  const [riskStatus, setRiskStatus] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [sortBy, setSortBy] = useState<string | null>(null);
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  const [activeRunId, setActiveRunId] = useState<number | null>(null);
  const [toast, setToast] = useState<{ kind: "info" | "success" | "error"; text: string } | null>(
    null
  );

  const summaryQuery = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: fetchDashboardSummary,
  });

  const featuresQuery = useQuery({
    queryKey: ["feature-flags"],
    queryFn: fetchFeatureFlags,
  });

  const categoriesQuery = useQuery({
    queryKey: ["product-categories"],
    queryFn: fetchCategories,
  });

  // Unfiltered list for SKU selector dropdown
  const allProductsQuery = useQuery({
    queryKey: ["all-products-selector"],
    queryFn: () => fetchProducts({ page: 1, page_size: 200 }),
  });

  const abcFilter = selectedMatrixCell ? selectedMatrixCell[0] : undefined;
  const xyzFilter = selectedMatrixCell ? selectedMatrixCell[1] : undefined;

  const tableQuery = useQuery({
    queryKey: [
      "products-table",
      category,
      riskStatus,
      abcFilter,
      xyzFilter,
      search,
      page,
      sortBy,
      sortDir,
    ],
    queryFn: () =>
      fetchProducts({
        category: category || undefined,
        risk_status: riskStatus || undefined,
        abc_class: abcFilter,
        xyz_class: xyzFilter,
        search: search || undefined,
        page,
        page_size: 10,
        sort_by: sortBy ?? undefined,
        sort_dir: sortDir,
      }),
  });

  // Default selected SKU to the first item once loaded
  useEffect(() => {
    if (selectedProductId === null && allProductsQuery.data?.items.length) {
      setSelectedProductId(allProductsQuery.data.items[0].product_id);
    }
  }, [selectedProductId, allProductsQuery.data]);

  const forecastQuery = useQuery({
    queryKey: ["product-forecast", selectedProductId],
    queryFn: () => fetchProductForecast(selectedProductId!),
    enabled: selectedProductId !== null,
  });

  const adjustmentQuery = useQuery({
    queryKey: ["product-adjustment", selectedProductId],
    queryFn: () => fetchDemandAdjustment(selectedProductId!),
    enabled: selectedProductId !== null && Boolean(featuresQuery.data?.censored_correction),
  });

  const leadTimeQuery = useQuery({
    queryKey: ["product-lead-time", selectedProductId],
    queryFn: () => fetchProductLeadTime(selectedProductId!),
    enabled: selectedProductId !== null,
  });

  // Poll pipeline run every 2s while RUNNING [FE-05]
  useEffect(() => {
    if (activeRunId === null) return;
    const interval = window.setInterval(async () => {
      try {
        const run = await fetchPipelineRun(activeRunId);
        if (run.status === "SUCCESS") {
          window.clearInterval(interval);
          setActiveRunId(null);
          setToast({
            kind: "success",
            text: `Pipeline complete: ${run.skus_processed ?? 0} SKUs processed, avg MAPE ${
              run.avg_mape?.toFixed(1) ?? "—"
            }%, ${run.duration_seconds?.toFixed(1) ?? "—"}s`,
          });
          queryClient.invalidateQueries();
        } else if (run.status === "FAILED") {
          window.clearInterval(interval);
          setActiveRunId(null);
          setToast({
            kind: "error",
            text: `Pipeline failed: ${run.error_message ?? "Unknown error"}`,
          });
        }
      } catch {
        // transient polling error; keep polling
      }
    }, 2000);

    return () => window.clearInterval(interval);
  }, [activeRunId, queryClient]);

  const handleRunPipeline = async () => {
    try {
      const res = await triggerPipelineRun();
      setActiveRunId(res.run_id);
      setToast({ kind: "info", text: `Pipeline run #${res.run_id} started...` });
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 409) {
        setToast({ kind: "info", text: "Pipeline is already running." });
      } else {
        setToast({
          kind: "error",
          text: err instanceof Error ? err.message : "Failed to start pipeline.",
        });
      }
    }
  };

  const handleSortChange = (col: string) => {
    if (sortBy === col) {
      setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(col);
      setSortDir("asc");
    }
    setPage(1);
  };

  const selectedProduct = allProductsQuery.data?.items.find(
    (p) => p.product_id === selectedProductId
  );

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white">
              <BarChart3 className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-slate-900">
                Smart Demand &amp; Inventory Forecasting Engine
              </h1>
              <p className="text-xs text-slate-500">
                As-of Date: {summaryQuery.data?.as_of_date ?? "—"} ·{" "}
                {summaryQuery.data?.total_skus ?? 0} Active SKUs
              </p>
            </div>
          </div>

          <nav className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setActiveView("dashboard")}
              className={`rounded-md px-3 py-1.5 font-medium ${
                activeView === "dashboard"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Forecast &amp; Restock
            </button>
            <button
              type="button"
              onClick={() => setActiveView("purchase-orders")}
              className={`rounded-md px-3 py-1.5 font-medium ${
                activeView === "purchase-orders"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Purchase Orders ({summaryQuery.data?.open_po_count ?? 0})
            </button>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
        {toast && (
          <div
            role="status"
            className={`flex items-center justify-between rounded-xl border px-4 py-2.5 text-xs font-medium ${
              toast.kind === "success"
                ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                : toast.kind === "error"
                ? "border-red-200 bg-red-50 text-red-800"
                : "border-blue-200 bg-blue-50 text-blue-800"
            }`}
          >
            <span>{toast.text}</span>
            <button
              type="button"
              onClick={() => setToast(null)}
              className="ml-4 underline"
            >
              Dismiss
            </button>
          </div>
        )}

        {activeView === "purchase-orders" ? (
          <PurchaseOrdersPage
            onRunPipeline={handleRunPipeline}
            isPipelineRunning={activeRunId !== null}
          />
        ) : (
          <>
            <KpiCards
              summary={summaryQuery.data}
              features={featuresQuery.data}
              isLoading={summaryQuery.isLoading}
              isError={summaryQuery.isError}
              onRetry={() => summaryQuery.refetch()}
            />

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              <div className="space-y-6 lg:col-span-2">
                <ForecastChart
                  products={allProductsQuery.data?.items ?? []}
                  selectedProductId={selectedProductId}
                  onSelectProduct={setSelectedProductId}
                  forecastData={forecastQuery.data}
                  adjustmentData={adjustmentQuery.data}
                  showAdjustmentTab={Boolean(featuresQuery.data?.censored_correction)}
                  isLoading={forecastQuery.isLoading || allProductsQuery.isLoading}
                  isError={forecastQuery.isError}
                  onRetry={() => forecastQuery.refetch()}
                />
                <LeadTimePanel
                  data={leadTimeQuery.data}
                  skuCode={selectedProduct?.sku_code}
                  isLoading={leadTimeQuery.isLoading}
                  isError={leadTimeQuery.isError}
                  onRetry={() => leadTimeQuery.refetch()}
                />
              </div>

              <div className="space-y-6">
                <WhatIfSimulator
                  product={selectedProduct}
                  isLoading={allProductsQuery.isLoading}
                />
                <AbcXyzMatrix
                  matrix={summaryQuery.data?.abc_xyz_matrix}
                  selectedCell={selectedMatrixCell}
                  onSelectCell={(cell) => {
                    setSelectedMatrixCell(cell);
                    setPage(1);
                  }}
                  isLoading={summaryQuery.isLoading}
                />
              </div>
            </div>

            <RestockTable
              data={tableQuery.data}
              categories={categoriesQuery.data ?? []}
              isLoading={tableQuery.isLoading}
              isError={tableQuery.isError}
              onRetry={() => tableQuery.refetch()}
              category={category}
              onCategoryChange={(v) => {
                setCategory(v);
                setPage(1);
              }}
              riskStatus={riskStatus}
              onRiskStatusChange={(v) => {
                setRiskStatus(v);
                setPage(1);
              }}
              search={search}
              onSearchChange={(v) => {
                setSearch(v);
                setPage(1);
              }}
              selectedMatrixCell={selectedMatrixCell}
              page={page}
              onPageChange={setPage}
              sortBy={sortBy}
              sortDir={sortDir}
              onSortChange={handleSortChange}
              selectedProductId={selectedProductId}
              onSelectProduct={setSelectedProductId}
              onRunPipeline={handleRunPipeline}
              isPipelineRunning={activeRunId !== null}
              onOpenPlanner={() => setPlannerOpen(true)}
            />
          </>
        )}
      </main>

      <PrPlannerDrawer
        open={plannerOpen}
        onClose={() => setPlannerOpen(false)}
        onCreatedPos={(cnt) => {
          setToast({
            kind: "success",
            text: `Created ${cnt} OPEN purchase order(s).`,
          });
          queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
          queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
          setActiveView("purchase-orders");
        }}
      />
    </div>
  );
}
