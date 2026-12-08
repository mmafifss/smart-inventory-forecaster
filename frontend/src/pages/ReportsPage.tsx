import { useQuery } from "@tanstack/react-query";
import { Download, Printer } from "lucide-react";
import { fetchExecutiveReport, getAuthHeaders } from "../api/client";
import { useI18n } from "../i18n";
import { formatCurrency } from "../lib/format";
import { CardSkeleton, ErrorBanner } from "../components/Skeleton";

export function ReportsPage() {
  const { t, locale } = useI18n();
  const reportQuery = useQuery({
    queryKey: ["executive-report"],
    queryFn: fetchExecutiveReport,
  });

  async function handleExport(format: "csv" | "html") {
    const res = await fetch(`/api/reports/executive/export?format=${format}`, {
      headers: getAuthHeaders(),
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    if (format === "html") {
      window.open(url, "_blank", "noopener");
      window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } else {
      const a = document.createElement("a");
      a.href = url;
      a.download = `sdife_executive_report_${reportQuery.data?.as_of_date ?? "latest"}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    }
  }

  if (reportQuery.isLoading) return <CardSkeleton className="h-96" />;
  if (reportQuery.isError || !reportQuery.data) {
    return (
      <ErrorBanner
        message="Failed to load executive report."
        onRetry={() => reportQuery.refetch()}
      />
    );
  }

  const { kpis, top_critical_skus, supplier_scorecard, currency_code, as_of_date } = reportQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            {t("reports.title")}
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {t("reports.subtitle")} · {as_of_date ?? "—"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => handleExport("csv")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <Download className="h-3.5 w-3.5" />
            {t("reports.exportCsv")}
          </button>
          <button
            type="button"
            onClick={() => handleExport("html")}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
          >
            <Printer className="h-3.5 w-3.5" />
            {t("reports.printPdf")}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <div className="text-xs text-slate-500 dark:text-slate-400">Active SKUs</div>
          <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">{kpis.total_skus}</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <div className="text-xs text-slate-500 dark:text-slate-400">Critical / Warning</div>
          <div className="mt-1 text-2xl font-bold text-red-600 dark:text-red-400">
            {kpis.critical_count} / {kpis.warning_count}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <div className="text-xs text-slate-500 dark:text-slate-400">Lost Sales Risk</div>
          <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
            {formatCurrency(kpis.potential_lost_sales_value, currency_code, locale)}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <div className="text-xs text-slate-500 dark:text-slate-400">Avg Supplier OTIF</div>
          <div className="mt-1 text-2xl font-bold text-emerald-600 dark:text-emerald-400">
            {kpis.avg_otif_pct !== null ? `${kpis.avg_otif_pct.toFixed(1)}%` : "—"}
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          Critical & Warning Restock Priorities
        </h3>
        <div className="mt-3 overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
            <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
              <tr>
                <th className="px-3 py-2">SKU</th>
                <th className="px-3 py-2">Product</th>
                <th className="px-3 py-2">Category</th>
                <th className="px-3 py-2 text-right">Stock</th>
                <th className="px-3 py-2 text-right">Days Left</th>
                <th className="px-3 py-2 text-right">Rec Qty</th>
                <th className="px-3 py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {top_critical_skus.map((s) => (
                <tr key={s.product_id}>
                  <td className="px-3 py-2 font-mono font-semibold">{s.sku_code}</td>
                  <td className="px-3 py-2">{s.product_name}</td>
                  <td className="px-3 py-2">{s.category}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{s.current_stock}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{s.days_until_stockout ?? "—"}</td>
                  <td className="px-3 py-2 text-right tabular-nums font-semibold">{s.recommended_order_qty}</td>
                  <td className="px-3 py-2">{s.risk_status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          {t("suppliers.scorecardTab")}
        </h3>
        <div className="mt-3 overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
            <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
              <tr>
                <th className="px-3 py-2">Supplier</th>
                <th className="px-3 py-2 text-right">SKUs</th>
                <th className="px-3 py-2 text-right">Recv POs</th>
                <th className="px-3 py-2 text-right">{t("suppliers.otif")}</th>
                <th className="px-3 py-2 text-right">{t("suppliers.totalSpend")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {supplier_scorecard.map((sc) => (
                <tr key={sc.supplier_id}>
                  <td className="px-3 py-2 font-medium">
                    <span className="font-mono font-semibold">{sc.supplier_code}</span> {sc.supplier_name}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">{sc.active_sku_count}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{sc.total_received_pos}</td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    {sc.otif_rate_pct !== null ? `${sc.otif_rate_pct.toFixed(1)}%` : "—"}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    {formatCurrency(sc.total_spend, currency_code, locale)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
