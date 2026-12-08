import { AlertTriangle, Boxes, DollarSign, TrendingUp } from "lucide-react";
import type { DashboardSummary } from "../types/api";
import { formatCurrency, formatNumber } from "../lib/format";
import { CardSkeleton, ErrorBanner } from "./Skeleton";

interface Props {
  summary?: DashboardSummary;
  isLoading: boolean;
  isError: boolean;
  onRetry: () => void;
}

export function KpiCards({ summary, isLoading, isError, onRetry }: Props) {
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

  let accBadge = { label: "N/A", cls: "bg-slate-100 text-slate-700" };
  if (accuracy !== null) {
    if (accuracy >= 85) {
      accBadge = { label: "High", cls: "bg-emerald-100 text-emerald-800" };
    } else if (accuracy >= 70) {
      accBadge = { label: "Medium", cls: "bg-amber-100 text-amber-800" };
    } else {
      accBadge = { label: "Low", cls: "bg-red-100 text-red-800" };
    }
  }

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <div
        className={`rounded-xl border p-4 shadow-sm ${
          lostSales > 0 ? "border-red-200 bg-red-50/60" : "border-slate-200 bg-white"
        }`}
      >
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Potential Lost Sales
          </span>
          <AlertTriangle
            className={`h-4 w-4 ${lostSales > 0 ? "text-red-600" : "text-slate-400"}`}
          />
        </div>
        <div
          className={`mt-2 text-2xl font-bold ${
            lostSales > 0 ? "text-red-700" : "text-slate-900"
          }`}
        >
          {formatCurrency(lostSales)}
        </div>
        <p className="mt-1 text-xs text-slate-500">Σ shortfall within lead time</p>
      </div>

      <div
        className={`rounded-xl border p-4 shadow-sm ${
          overstockCapital > 0
            ? "border-amber-200 bg-amber-50/60"
            : "border-slate-200 bg-white"
        }`}
      >
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Capital Tied in Overstock
          </span>
          <DollarSign
            className={`h-4 w-4 ${
              overstockCapital > 0 ? "text-amber-600" : "text-slate-400"
            }`}
          />
        </div>
        <div
          className={`mt-2 text-2xl font-bold ${
            overstockCapital > 0 ? "text-amber-700" : "text-slate-900"
          }`}
        >
          {formatCurrency(overstockCapital)}
        </div>
        <p className="mt-1 text-xs text-slate-500">
          {summary.overstock_count} overstocked SKU{summary.overstock_count === 1 ? "" : "s"}
        </p>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
            SKUs Needing Reorder
          </span>
          <Boxes className="h-4 w-4 text-slate-400" />
        </div>
        <div className="mt-2 text-2xl font-bold text-slate-900">
          {formatNumber(reorderCount)}
        </div>
        <p className="mt-1 text-xs text-slate-500">
          {summary.critical_stockout_count} Critical · {summary.warning_restock_count} Warning
        </p>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Forecast Accuracy
          </span>
          <TrendingUp className="h-4 w-4 text-slate-400" />
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-2xl font-bold text-slate-900">
            {accuracy !== null ? `${accuracy.toFixed(1)}%` : "—"}
          </span>
          <span
            className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold ${accBadge.cls}`}
          >
            {accBadge.label}
          </span>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Avg WAPE:{" "}
          {summary.avg_model_wape !== null ? `${summary.avg_model_wape.toFixed(1)}%` : "—"}
        </p>
      </div>
    </div>
  );
}
