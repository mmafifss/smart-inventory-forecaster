import { AlertTriangle, Boxes, ClipboardList, DollarSign, PiggyBank, ShieldAlert, TrendingUp } from "lucide-react";
import { useI18n } from "../i18n";
import type { DashboardSummary, FeatureFlags } from "../types/api";
import { formatCurrency, formatNumber } from "../lib/format";
import { CardSkeleton, ErrorBanner } from "./Skeleton";

interface Props {
  summary?: DashboardSummary;
  features?: FeatureFlags;
  currencyCode?: string;
  isLoading: boolean;
  isError: boolean;
  onRetry: () => void;
}

export function KpiCards({ summary, features, currencyCode = "USD", isLoading, isError, onRetry }: Props) {
  const { t, locale } = useI18n();
  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <CardSkeleton />
        <CardSkeleton />
        <CardSkeleton />
        <CardSkeleton />
      </div>
    );
  }

  if (isError || !summary) {
    return <ErrorBanner message="Failed to load dashboard KPIs." onRetry={onRetry} />;
  }

  const lostSales = summary.potential_lost_sales_value;
  const overstockCapital = summary.overstock_capital_tied;
  const reorderCount = summary.critical_stockout_count + summary.warning_restock_count;
  const accuracy = summary.forecast_accuracy_pct;

  let accBadge = { label: "N/A", cls: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300" };
  if (accuracy !== null) {
    if (accuracy >= 85) {
      accBadge = { label: "High", cls: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300" };
    } else if (accuracy >= 70) {
      accBadge = { label: "Medium", cls: "bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300" };
    } else {
      accBadge = { label: "Low", cls: "bg-red-100 text-red-800 dark:bg-red-950/70 dark:text-red-300" };
    }
  }

  return (
    <>
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <div
        className={`rounded-xl border p-4 shadow-sm ${
          lostSales > 0
            ? "border-red-200 bg-red-50/60 dark:border-red-900 dark:bg-red-950/30"
            : "border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"
        }`}
      >
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {t("kpi.lostSales")}
          </span>
          <AlertTriangle
            className={`h-4 w-4 ${lostSales > 0 ? "text-red-600 dark:text-red-400" : "text-slate-400"}`}
          />
        </div>
        <div
          className={`mt-2 text-2xl font-bold ${
            lostSales > 0 ? "text-red-700 dark:text-red-300" : "text-slate-900 dark:text-slate-100"
          }`}
        >
          {formatCurrency(lostSales, currencyCode, locale)}
        </div>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{t("kpi.lostSalesSub")}</p>
      </div>

      <div
        className={`rounded-xl border p-4 shadow-sm ${
          overstockCapital > 0
            ? "border-amber-200 bg-amber-50/60 dark:border-amber-900 dark:bg-amber-950/30"
            : "border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"
        }`}
      >
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {t("kpi.overstock")}
          </span>
          <DollarSign
            className={`h-4 w-4 ${
              overstockCapital > 0 ? "text-amber-600 dark:text-amber-400" : "text-slate-400"
            }`}
          />
        </div>
        <div
          className={`mt-2 text-2xl font-bold ${
            overstockCapital > 0 ? "text-amber-700 dark:text-amber-300" : "text-slate-900 dark:text-slate-100"
          }`}
        >
          {formatCurrency(overstockCapital, currencyCode, locale)}
        </div>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          {summary.overstock_count} {t("kpi.overstockSub")}
        </p>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {t("kpi.reorder")}
          </span>
          <Boxes className="h-4 w-4 text-slate-400" />
        </div>
        <div className="mt-2 text-2xl font-bold text-slate-900 dark:text-slate-100">
          {formatNumber(reorderCount, locale)}
        </div>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          {summary.critical_stockout_count} Critical · {summary.warning_restock_count} Warning
        </p>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {t("kpi.accuracy")}
          </span>
          <TrendingUp className="h-4 w-4 text-slate-400" />
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-2xl font-bold text-slate-900 dark:text-slate-100">
            {accuracy !== null ? `${accuracy.toFixed(1)}%` : "—"}
          </span>
          <span
            className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold ${accBadge.cls}`}
          >
            {accBadge.label}
          </span>
        </div>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          {t("kpi.avgWape")}:{" "}
          {summary.avg_model_wape !== null ? `${summary.avg_model_wape.toFixed(1)}%` : "—"}
        </p>
      </div>
    </div>

    {/* [P2-FE-01] Secondary Phase 2 KPI Row + Methods active strip */}
    <div className="mt-4 space-y-3">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div
          className={`rounded-xl border p-4 shadow-sm ${
            summary.historical_lost_sales_value_90d > 0
              ? "border-red-200 bg-red-50/40 dark:border-red-900 dark:bg-red-950/25"
              : "border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
              {t("kpi.histLostSales")}
            </span>
            <ShieldAlert
              className={`h-4 w-4 ${
                summary.historical_lost_sales_value_90d > 0 ? "text-red-600 dark:text-red-400" : "text-slate-400"
              }`}
            />
          </div>
          <div
            className={`mt-2 text-xl font-bold ${
              summary.historical_lost_sales_value_90d > 0 ? "text-red-700 dark:text-red-300" : "text-slate-900 dark:text-slate-100"
            }`}
          >
            {formatCurrency(summary.historical_lost_sales_value_90d, currencyCode, locale)}
          </div>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {summary.skus_with_stockout_90d} {t("kpi.histLostSalesSub")}
          </p>
        </div>

        <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 shadow-sm dark:border-emerald-900 dark:bg-emerald-950/25">
          <div className="flex items-center justify-between">
            <span
              title="Model-based estimate comparing active order policy against COVERAGE baseline"
              className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-300"
            >
              {t("kpi.projSavings")}
            </span>
            <PiggyBank className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
          </div>
          <div className="mt-2 text-xl font-bold text-emerald-700 dark:text-emerald-300">
            {formatCurrency(summary.projected_annual_savings, currencyCode, locale)}
          </div>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {t("kpi.projSavingsSub")}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
              {t("kpi.openPos")}
            </span>
            <ClipboardList className="h-4 w-4 text-slate-400" />
          </div>
          <div className="mt-2 text-xl font-bold text-slate-900 dark:text-slate-100">
            {formatNumber(summary.open_po_count, locale)} PO{summary.open_po_count === 1 ? "" : "s"}
          </div>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {formatCurrency(summary.open_po_value, currencyCode, locale)}
          </p>
        </div>
      </div>

      {features && (
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
          <span className="font-medium text-slate-500 dark:text-slate-400">{t("kpi.methodsActive")}</span>
          {features.censored_correction && (
            <span className="rounded-full bg-blue-50 px-2.5 py-0.5 font-medium text-blue-700 dark:bg-blue-950/60 dark:text-blue-300">
              {t("kpi.demandCorrection")}
            </span>
          )}
          {features.lt_variability && (
            <span className="rounded-full bg-blue-50 px-2.5 py-0.5 font-medium text-blue-700 dark:bg-blue-950/60 dark:text-blue-300">
              {t("kpi.ltVariability")}
            </span>
          )}
          <span className="rounded-full bg-blue-50 px-2.5 py-0.5 font-medium text-blue-700 dark:bg-blue-950/60 dark:text-blue-300">
            {features.order_policy} {t("kpi.policySuffix")}
          </span>
        </div>
      )}
    </div>
    </>
  );
}
