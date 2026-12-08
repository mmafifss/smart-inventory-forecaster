import { Suspense, lazy, useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, Bell, LogOut, Monitor, Moon, Sun } from "lucide-react";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { useTheme, type ThemeMode } from "../lib/theme";
import {
  ApiError,
  fetchAlerts,
  fetchCategories,
  fetchDashboardSummary,
  fetchDemandAdjustment,
  fetchFeatureFlags,
  fetchPipelineRun,
  fetchProductForecast,
  fetchProductLeadTime,
  fetchProducts,
  fetchSuppliers,
  triggerPipelineRun,
} from "../api/client";
import { AbcXyzMatrix } from "../components/AbcXyzMatrix";
import AlertsDrawer from "../components/AlertsDrawer";
import { ForecastChart } from "../components/ForecastChart";
import { KpiCards } from "../components/KpiCards";
import { LeadTimePanel } from "../components/LeadTimePanel";
import { PrPlannerDrawer } from "../components/PrPlannerDrawer";
import { RestockTable } from "../components/RestockTable";
import { CardSkeleton } from "../components/Skeleton";
import { WhatIfSimulator } from "../components/WhatIfSimulator";

const InventoryOpsPage = lazy(() =>
  import("./InventoryOpsPage").then((m) => ({ default: m.InventoryOpsPage }))
);
const MasterDataPage = lazy(() =>
  import("./MasterDataPage").then((m) => ({ default: m.MasterDataPage }))
);
const PipelinePage = lazy(() =>
  import("./PipelinePage").then((m) => ({ default: m.PipelinePage }))
);
const PurchaseOrdersPage = lazy(() =>
  import("./PurchaseOrdersPage").then((m) => ({ default: m.PurchaseOrdersPage }))
);
const ReportsPage = lazy(() =>
  import("./ReportsPage").then((m) => ({ default: m.ReportsPage }))
);
const SettingsPage = lazy(() =>
  import("./SettingsPage").then((m) => ({ default: m.SettingsPage }))
);

type ActiveView = "dashboard" | "purchase-orders" | "inventory-ops" | "master-data" | "pipeline" | "reports" | "settings";

export function DashboardPage() {
  const queryClient = useQueryClient();
  const { t, locale, setLocale } = useI18n();
  const { authEnabled, user, role, logout } = useAuth();
  const { mode, setMode } = useTheme();

  const [activeView, setActiveView] = useState<ActiveView>("dashboard");
  const [plannerOpen, setPlannerOpen] = useState(false);
  const [alertsOpen, setAlertsOpen] = useState(false);
  const [unreadAlerts, setUnreadAlerts] = useState(0);

  const alertsBadgeQuery = useQuery({
    queryKey: ["alerts-unread-badge"],
    queryFn: () => fetchAlerts(true, 1, 1),
  });

  useEffect(() => {
    if (alertsBadgeQuery.data) {
      setUnreadAlerts(alertsBadgeQuery.data.unread_count);
    }
  }, [alertsBadgeQuery.data]);

  const [selectedProductId, setSelectedProductId] = useState<number | null>(null);
  const [selectedMatrixCell, setSelectedMatrixCell] = useState<string | null>(null);
  const [category, setCategory] = useState("");
  const [supplierId, setSupplierId] = useState("");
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

  const suppliersQuery = useQuery({
    queryKey: ["master-suppliers-filter"],
    queryFn: () => fetchSuppliers(false),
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
      supplierId,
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
        supplier_id: supplierId ? Number(supplierId) : undefined,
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
  const currencyCode = featuresQuery.data?.currency_code ?? "USD";

  const cycleTheme = () => {
    const order: ThemeMode[] = ["system", "light", "dark"];
    const next = order[(order.indexOf(mode) + 1) % order.length];
    setMode(next);
  };

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950">
      <header className="border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white">
              <BarChart3 className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-slate-900 dark:text-slate-100">
                {t("app.title")}
              </h1>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {t("app.asOf")}: {summaryQuery.data?.as_of_date ?? "—"} ·{" "}
                {summaryQuery.data?.total_skus ?? 0} {t("app.activeSkus")}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <nav className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs dark:border-slate-700 dark:bg-slate-800">
              <button
                type="button"
                onClick={() => setActiveView("dashboard")}
                className={`rounded-md px-3 py-1.5 font-medium ${
                  activeView === "dashboard"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
                }`}
              >
                {t("nav.dashboard")}
              </button>
              <button
                type="button"
                onClick={() => setActiveView("purchase-orders")}
                className={`rounded-md px-3 py-1.5 font-medium ${
                  activeView === "purchase-orders"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
                }`}
              >
                {t("nav.purchaseOrders")} ({summaryQuery.data?.open_po_count ?? 0})
              </button>
              <button
                type="button"
                onClick={() => setActiveView("inventory-ops")}
                className={`rounded-md px-3 py-1.5 font-medium ${
                  activeView === "inventory-ops"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
                }`}
              >
                {t("nav.inventoryOps")}
              </button>
              <button
                type="button"
                onClick={() => setActiveView("master-data")}
                className={`rounded-md px-3 py-1.5 font-medium ${
                  activeView === "master-data"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
                }`}
              >
                {t("nav.masterData")}
              </button>
              <button
                type="button"
                onClick={() => setActiveView("pipeline")}
                className={`rounded-md px-3 py-1.5 font-medium ${
                  activeView === "pipeline"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
                }`}
              >
                {t("nav.pipeline")}
              </button>
              <button
                type="button"
                onClick={() => setActiveView("reports")}
                className={`rounded-md px-3 py-1.5 font-medium ${
                  activeView === "reports"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
                }`}
              >
                {t("nav.reports")}
              </button>
              <button
                type="button"
                onClick={() => setActiveView("settings")}
                className={`rounded-md px-3 py-1.5 font-medium ${
                  activeView === "settings"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
                }`}
              >
                {t("nav.settings")}
              </button>
            </nav>

            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs dark:border-slate-700 dark:bg-slate-800">
              {(["en", "id"] as const).map((loc) => (
                <button
                  key={loc}
                  type="button"
                  onClick={() => setLocale(loc)}
                  className={`rounded-md px-2 py-1 font-semibold uppercase ${
                    locale === loc
                      ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100"
                      : "text-slate-500 hover:text-slate-900 dark:text-slate-400"
                  }`}
                >
                  {loc}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={cycleTheme}
              aria-label="Toggle theme"
              title={`Theme: ${mode}`}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {mode === "dark" ? (
                <Moon className="h-3.5 w-3.5" />
              ) : mode === "light" ? (
                <Sun className="h-3.5 w-3.5" />
              ) : (
                <Monitor className="h-3.5 w-3.5" />
              )}
              <span className="hidden sm:inline">{t(`theme.${mode}`)}</span>
            </button>

            <button
              type="button"
              onClick={() => setAlertsOpen(true)}
              aria-label={t("alerts.title")}
              className="relative inline-flex items-center justify-center rounded-lg border border-slate-200 bg-white p-1.5 text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <Bell className="h-4 w-4" />
              {unreadAlerts > 0 && (
                <span className="absolute -right-1.5 -top-1.5 inline-flex h-4 min-w-[1rem] items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">
                  {unreadAlerts > 99 ? "99+" : unreadAlerts}
                </span>
              )}
            </button>

            {authEnabled && user && (
              <div className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-800">
                <span className="font-medium text-slate-800 dark:text-slate-200">
                  {user.username}
                </span>
                <span className="rounded bg-indigo-100 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300">
                  {role}
                </span>
                <button
                  type="button"
                  onClick={logout}
                  title={t("auth.signOut")}
                  className="ml-1 text-slate-500 hover:text-red-600 dark:text-slate-400"
                >
                  <LogOut className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      <AlertsDrawer
        open={alertsOpen}
        onClose={() => setAlertsOpen(false)}
        onUnreadChange={(cnt) => setUnreadAlerts(cnt)}
      />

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
          <Suspense fallback={<CardSkeleton className="h-64" />}>
            <PurchaseOrdersPage
              currencyCode={currencyCode}
              onRunPipeline={handleRunPipeline}
              isPipelineRunning={activeRunId !== null}
            />
          </Suspense>
        ) : activeView === "inventory-ops" ? (
          <Suspense fallback={<CardSkeleton className="h-64" />}>
            <InventoryOpsPage currencyCode={currencyCode} />
          </Suspense>
        ) : activeView === "master-data" ? (
          <Suspense fallback={<CardSkeleton className="h-64" />}>
            <MasterDataPage currencyCode={currencyCode} />
          </Suspense>
        ) : activeView === "pipeline" ? (
          <Suspense fallback={<CardSkeleton className="h-64" />}>
            <PipelinePage />
          </Suspense>
        ) : activeView === "reports" ? (
          <Suspense fallback={<CardSkeleton className="h-64" />}>
            <ReportsPage />
          </Suspense>
        ) : activeView === "settings" ? (
          <Suspense fallback={<CardSkeleton className="h-64" />}>
            <SettingsPage
              onRunPipeline={handleRunPipeline}
              isPipelineRunning={activeRunId !== null}
            />
          </Suspense>
        ) : (
          <>
            <KpiCards
              summary={summaryQuery.data}
              features={featuresQuery.data}
              currencyCode={currencyCode}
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
                  currencyCode={currencyCode}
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
              suppliers={suppliersQuery.data ?? []}
              supplierId={supplierId}
              onSupplierIdChange={(val) => {
                setSupplierId(val);
                setPage(1);
              }}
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
        currencyCode={currencyCode}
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
