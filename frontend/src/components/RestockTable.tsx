import { useState } from "react";
import { AlertTriangle, ArrowUpDown, Calculator, Download, Play, Search } from "lucide-react";
import { fetchProducts } from "../api/client";
import { buildPurchaseOrderCsv, formatNumber } from "../lib/format";
import type { ProductItem, ProductsResponse, RiskStatus } from "../types/api";
import { CardSkeleton, ErrorBanner } from "./Skeleton";

interface Props {
  data?: ProductsResponse;
  categories: string[];
  isLoading: boolean;
  isError: boolean;
  onRetry: () => void;
  category: string;
  onCategoryChange: (val: string) => void;
  riskStatus: string;
  onRiskStatusChange: (val: string) => void;
  search: string;
  onSearchChange: (val: string) => void;
  selectedMatrixCell: string | null;
  page: number;
  onPageChange: (page: number) => void;
  sortBy: string | null;
  sortDir: "asc" | "desc";
  onSortChange: (col: string) => void;
  selectedProductId: number | null;
  onSelectProduct: (productId: number) => void;
  onRunPipeline: () => void;
  isPipelineRunning: boolean;
  onOpenPlanner: () => void;
}

function statusBadge(status: RiskStatus | null) {
  switch (status) {
    case "CRITICAL":
      return "bg-red-100 text-red-800 border-red-200";
    case "WARNING":
      return "bg-orange-100 text-orange-800 border-orange-200";
    case "OVERSTOCK":
      return "bg-amber-100 text-amber-800 border-amber-200";
    default:
      return "bg-emerald-100 text-emerald-800 border-emerald-200";
  }
}

export function RestockTable({
  data,
  categories,
  isLoading,
  isError,
  onRetry,
  category,
  onCategoryChange,
  riskStatus,
  onRiskStatusChange,
  search,
  onSearchChange,
  selectedMatrixCell,
  page,
  onPageChange,
  sortBy,
  sortDir,
  onSortChange,
  selectedProductId,
  onSelectProduct,
  onRunPipeline,
  isPipelineRunning,
  onOpenPlanner,
}: Props) {
  const [exporting, setExporting] = useState(false);
  const [checkedIds, setCheckedIds] = useState<Set<number>>(new Set());

  const toggleChecked = (pid: number) => {
    setCheckedIds((prev) => {
      const next = new Set(prev);
      if (next.has(pid)) next.delete(pid);
      else next.add(pid);
      return next;
    });
  };

  const handleExportCsv = async () => {
    setExporting(true);
    try {
      const allItems: ProductItem[] = [];
      let curPage = 1;
      let total = Infinity;
      while (allItems.length < total) {
        const res = await fetchProducts({
          needs_reorder: true,
          page: curPage,
          page_size: 200,
        });
        total = res.total;
        allItems.push(...res.items);
        if (res.items.length === 0) break;
        curPage += 1;
      }

      const csv = buildPurchaseOrderCsv(allItems);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const today = new Date().toISOString().slice(0, 10);
      const link = document.createElement("a");
      link.href = url;
      link.download = `purchase_order_${today}.csv`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    } finally {
      setExporting(false);
    }
  };

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  const renderSortHeader = (label: string, col: string) => (
    <button
      type="button"
      onClick={() => onSortChange(col)}
      className="inline-flex items-center gap-1 font-semibold hover:text-slate-900"
    >
      <span>{label}</span>
      <ArrowUpDown
        className={`h-3 w-3 ${sortBy === col ? "text-blue-600" : "text-slate-400"}`}
      />
      {sortBy === col && (
        <span className="text-[10px] uppercase text-blue-600">{sortDir}</span>
      )}
    </button>
  );

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Inventory &amp; Restock Recommendations
          </h2>
          <p className="text-xs text-slate-500">
            Click a row to inspect its forecast and run What-If simulations
            {selectedMatrixCell ? ` · Filtered by ${selectedMatrixCell}` : ""}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onOpenPlanner}
            className="inline-flex items-center gap-1.5 rounded-lg border border-blue-300 bg-blue-50 px-3 py-1.5 text-xs font-medium text-blue-700 hover:bg-blue-100"
          >
            <Calculator className="h-3.5 w-3.5" />
            Plan with budget
          </button>

          <button
            type="button"
            onClick={handleExportCsv}
            disabled={exporting}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            {exporting ? "Exporting..." : "Export Purchase Order (CSV)"}
          </button>

          <button
            type="button"
            onClick={onRunPipeline}
            disabled={isPipelineRunning}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {isPipelineRunning ? "Pipeline Running..." : "Re-run Forecast Pipeline"}
          </button>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search SKU or name..."
            aria-label="Search SKU or name"
            className="rounded-lg border border-slate-300 py-1.5 pl-8 pr-3 text-xs focus:border-blue-500 focus:outline-none"
          />
        </div>

        <select
          aria-label="Filter by category"
          value={category}
          onChange={(e) => onCategoryChange(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
        >
          <option value="">All Categories</option>
          {categories.map((cat) => (
            <option key={cat} value={cat}>
              {cat}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by risk status"
          value={riskStatus}
          onChange={(e) => onRiskStatusChange(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
        >
          <option value="">All Statuses</option>
          <option value="CRITICAL">CRITICAL</option>
          <option value="WARNING">WARNING</option>
          <option value="OVERSTOCK">OVERSTOCK</option>
          <option value="HEALTHY">HEALTHY</option>
        </select>
      </div>

      {isLoading ? (
        <div className="mt-4">
          <CardSkeleton className="h-64" />
        </div>
      ) : isError || !data ? (
        <div className="mt-4">
          <ErrorBanner message="Failed to load products table." onRetry={onRetry} />
        </div>
      ) : data.items.length === 0 ? (
        <div className="mt-6 rounded-lg border border-dashed border-slate-200 py-10 text-center text-sm text-slate-500">
          No SKUs match the current filters.
        </div>
      ) : (
        <>
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-2 py-2.5">
                    <span className="sr-only">Select</span>
                  </th>
                  <th className="px-3 py-2.5">{renderSortHeader("SKU", "sku_code")}</th>
                  <th className="px-3 py-2.5 font-semibold">Name</th>
                  <th className="px-3 py-2.5">{renderSortHeader("Status", "risk_status")}</th>
                  <th className="px-3 py-2.5 font-semibold">ABC-XYZ</th>
                  <th className="px-3 py-2.5 font-semibold text-right">Stock</th>
                  <th className="px-3 py-2.5 font-semibold text-right">On Order</th>
                  <th className="px-3 py-2.5 font-semibold text-right">ROP</th>
                  <th className="px-3 py-2.5 font-semibold text-right">EOQ</th>
                  <th className="px-3 py-2.5 font-semibold text-right">Pack</th>
                  <th className="px-3 py-2.5 font-semibold text-right">LT (μ±σ)</th>
                  <th className="px-3 py-2.5 text-right">
                    {renderSortHeader("Days to Stockout", "days_until_stockout")}
                  </th>
                  <th className="px-3 py-2.5 text-right">
                    {renderSortHeader("Order Qty", "recommended_order_qty")}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((item) => {
                  const isSelected = item.product_id === selectedProductId;
                  const flags: string[] = [];
                  if (item.demand_corrected) flags.push("Demand corrected");
                  if (item.long_stockout) flags.push("Long stockout (>14d)");
                  if (item.low_confidence) flags.push("Low confidence");
                  return (
                    <tr
                      key={item.product_id}
                      onClick={() => onSelectProduct(item.product_id)}
                      className={`cursor-pointer transition ${
                        isSelected ? "bg-blue-50/70" : "hover:bg-slate-50"
                      }`}
                    >
                      <td
                        className="px-2 py-2.5"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <input
                          type="checkbox"
                          aria-label={`Select ${item.sku_code}`}
                          checked={checkedIds.has(item.product_id)}
                          onChange={() => toggleChecked(item.product_id)}
                          className="rounded border-slate-300 accent-blue-600"
                        />
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 font-mono font-semibold text-slate-900">
                        <div className="flex items-center gap-1.5">
                          <span>{item.sku_code}</span>
                          {flags.length > 0 && (
                            <span title={flags.join(" · ")}>
                              <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="max-w-[180px] truncate px-3 py-2.5 text-slate-700">
                        {item.product_name}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5">
                        <span
                          className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-semibold ${statusBadge(
                            item.risk_status
                          )}`}
                        >
                          {item.risk_status ?? "PENDING"}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 font-medium text-slate-700">
                        {item.abc_class ?? "-"}
                        {item.xyz_class ?? "-"}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums">
                        {formatNumber(item.current_stock)}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums text-slate-600">
                        {formatNumber(item.on_order_qty)}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums">
                        {formatNumber(item.reorder_point)}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums text-slate-600">
                        {formatNumber(item.eoq)}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums text-slate-600">
                        {item.order_multiple}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums text-slate-600">
                        {item.lead_time_mean !== null
                          ? `${item.lead_time_mean.toFixed(1)}±${(item.lead_time_std ?? 0).toFixed(1)}`
                          : `${item.lead_time_days}d`}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums">
                        {item.days_until_stockout === null ? "60+" : item.days_until_stockout}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-right font-semibold tabular-nums text-slate-900">
                        {formatNumber(item.recommended_order_qty)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3 text-xs text-slate-600">
            <span>
              Showing {(data.page - 1) * data.page_size + 1}–
              {Math.min(data.page * data.page_size, data.total)} of {data.total} SKUs
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => onPageChange(page - 1)}
                className="rounded-md border border-slate-300 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
              >
                Previous
              </button>
              <span>
                Page {data.page} of {totalPages}
              </span>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => onPageChange(page + 1)}
                className="rounded-md border border-slate-300 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
