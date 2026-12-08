import { useMemo, useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useI18n } from "../i18n";
import { useTheme } from "../lib/theme";
import type {
  DemandAdjustmentPoint,
  ProductForecastResponse,
  ProductItem,
} from "../types/api";
import { CardSkeleton, ErrorBanner } from "./Skeleton";

interface Props {
  products: ProductItem[];
  selectedProductId: number | null;
  onSelectProduct: (productId: number) => void;
  forecastData?: ProductForecastResponse;
  adjustmentData?: DemandAdjustmentPoint[];
  showAdjustmentTab: boolean;
  isLoading: boolean;
  isError: boolean;
  onRetry: () => void;
}

type ChartTab = "demand" | "stock" | "adjustment";

export function ForecastChart({
  products,
  selectedProductId,
  onSelectProduct,
  forecastData,
  adjustmentData,
  showAdjustmentTab,
  isLoading,
  isError,
  onRetry,
}: Props) {
  const { t } = useI18n();
  const { resolvedTheme } = useTheme();
  const isDark = resolvedTheme === "dark";
  const gridColor = isDark ? "#334155" : "#e2e8f0";
  const tickColor = isDark ? "#94a3b8" : "#475569";
  const tooltipStyle = {
    backgroundColor: isDark ? "#0f172a" : "#ffffff",
    borderColor: isDark ? "#334155" : "#e2e8f0",
    color: isDark ? "#f1f5f9" : "#0f172a",
  };
  const [tab, setTab] = useState<ChartTab>("demand");
  const [skuSearch, setSkuSearch] = useState("");

  const filteredProducts = useMemo(() => {
    const q = skuSearch.trim().toLowerCase();
    if (!q) return products;
    return products.filter(
      (p) =>
        p.sku_code.toLowerCase().includes(q) ||
        p.product_name.toLowerCase().includes(q)
    );
  }, [products, skuSearch]);

  const demandSeries = useMemo(() => {
    if (!forecastData) return [];
    const hist = forecastData.historical.map((h) => ({
      date: h.date.slice(5),
      actual: h.quantity_sold,
      promoDot: h.is_promo ? h.quantity_sold : null,
      predicted: null as number | null,
      bandRange: null as [number, number] | null,
    }));
    // UI slices first 30 of 60 forecast days for Demand tab [FE-02]
    const fc30 = forecastData.forecast.slice(0, 30).map((f) => ({
      date: f.date.slice(5),
      actual: null as number | null,
      promoDot: null as number | null,
      predicted: f.predicted_qty,
      bandRange: [f.lower_bound, f.upper_bound] as [number, number],
    }));
    return [...hist, ...fc30];
  }, [forecastData]);

  const stockSeries = useMemo(() => {
    if (!forecastData) return [];
    return forecastData.inventory_projection.map((pt, idx) => ({
      day: idx + 1,
      date: pt.date.slice(5),
      projected_stock: pt.projected_stock,
    }));
  }, [forecastData]);

  const adjustmentSeries = useMemo(() => {
    if (!adjustmentData) return [];
    return adjustmentData.map((pt) => ({
      date: pt.date.slice(5),
      qty_raw: pt.qty_raw,
      qty_adjusted: pt.qty_adjusted,
      censored: pt.censored,
      end_stock: pt.end_stock,
    }));
  }, [adjustmentData]);

  const censoredDates = useMemo(
    () => adjustmentSeries.filter((d) => d.censored).map((d) => d.date),
    [adjustmentSeries]
  );

  if (isLoading) {
    return <CardSkeleton className="h-[420px]" />;
  }

  if (isError) {
    return <ErrorBanner message="Failed to load forecast chart." onRetry={onRetry} />;
  }

  const prod = forecastData?.product;
  const leadTimeIdx = prod ? Math.min(prod.lead_time_days - 1, Math.max(0, stockSeries.length - 1)) : 0;
  const leadTimeDate = stockSeries[leadTimeIdx]?.date;

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            {t("chart.title")}
          </h2>
          {prod && (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {prod.sku_code} · {prod.product_name} · Model:{" "}
              <span className="font-medium text-slate-700 dark:text-slate-200">
                {prod.model_used ?? "N/A"}
              </span>
              {prod.model_mape !== null && ` (MAPE ${prod.model_mape.toFixed(1)}%)`}
              {prod.low_confidence && " · Low confidence"}
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            value={skuSearch}
            onChange={(e) => setSkuSearch(e.target.value)}
            placeholder={t("chart.filterSku")}
            aria-label="Filter SKU list"
            className="w-32 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
          />
          <select
            aria-label="Select SKU"
            value={selectedProductId ?? ""}
            onChange={(e) => onSelectProduct(Number(e.target.value))}
            className="max-w-[220px] rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
          >
            {filteredProducts.map((p) => (
              <option key={p.product_id} value={p.product_id}>
                {p.sku_code} — {p.product_name}
              </option>
            ))}
          </select>

          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs dark:border-slate-700 dark:bg-slate-800">
            <button
              type="button"
              onClick={() => setTab("demand")}
              className={`rounded-md px-2.5 py-1 font-medium ${
                tab === "demand"
                  ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100"
                  : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
              }`}
            >
              {t("chart.tabDemand")}
            </button>
            <button
              type="button"
              onClick={() => setTab("stock")}
              className={`rounded-md px-2.5 py-1 font-medium ${
                tab === "stock"
                  ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100"
                  : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
              }`}
            >
              {t("chart.tabStock")}
            </button>
            {showAdjustmentTab && (
              <button
                type="button"
                onClick={() => setTab("adjustment")}
                className={`rounded-md px-2.5 py-1 font-medium ${
                  tab === "adjustment"
                    ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
                }`}
              >
                {t("chart.tabAdjustment")}
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="mt-4 h-72 w-full">
        {!forecastData ? (
          <div className="flex h-full items-center justify-center text-sm text-slate-400">
            {t("chart.selectSku")}
          </div>
        ) : tab === "demand" ? (
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={demandSeries} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: tickColor }} minTickGap={20} />
              <YAxis tick={{ fontSize: 11, fill: tickColor }} />
              <Tooltip contentStyle={tooltipStyle} />
              <Area
                type="monotone"
                dataKey="bandRange"
                name="80% Interval"
                stroke="none"
                fill="#93c5fd"
                fillOpacity={0.35}
                connectNulls={false}
              />
              <Line
                type="monotone"
                dataKey="actual"
                name="Actual (60d)"
                stroke={isDark ? "#e2e8f0" : "#0f172a"}
                strokeWidth={2}
                dot={false}
                connectNulls={false}
              />
              <Line
                type="monotone"
                dataKey="promoDot"
                name="Promo Day"
                stroke="none"
                dot={{ r: 4, fill: "#f59e0b", stroke: "#b45309", strokeWidth: 1 }}
                activeDot={{ r: 5 }}
                connectNulls={false}
              />
              <Line
                type="monotone"
                dataKey="predicted"
                name="Forecast (30d)"
                stroke="#3b82f6"
                strokeWidth={2}
                strokeDasharray="5 5"
                dot={false}
                connectNulls={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        ) : tab === "stock" ? (
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={stockSeries} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: tickColor }} minTickGap={20} />
              <YAxis tick={{ fontSize: 11, fill: tickColor }} />
              <Tooltip contentStyle={tooltipStyle} />
              <Line
                type="monotone"
                dataKey="projected_stock"
                name="Projected Stock"
                stroke="#0284c7"
                strokeWidth={2}
                dot={false}
              />
              {prod?.reorder_point !== null && prod?.reorder_point !== undefined && (
                <ReferenceLine
                  y={prod.reorder_point}
                  stroke="#f97316"
                  strokeDasharray="4 4"
                  label={{ value: `ROP (${prod.reorder_point})`, position: "insideTopRight", fontSize: 11, fill: "#ea580c" }}
                />
              )}
              {prod?.safety_stock !== null && prod?.safety_stock !== undefined && (
                <ReferenceLine
                  y={prod.safety_stock}
                  stroke="#dc2626"
                  strokeDasharray="3 3"
                  label={{ value: `SS (${prod.safety_stock})`, position: "insideBottomRight", fontSize: 11, fill: "#ef4444" }}
                />
              )}
              {leadTimeDate && prod && (
                <ReferenceLine
                  x={leadTimeDate}
                  stroke="#64748b"
                  strokeDasharray="2 2"
                  label={{ value: `L=${prod.lead_time_days}d`, position: "top", fontSize: 11, fill: tickColor }}
                />
              )}
            </ComposedChart>
          </ResponsiveContainer>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={adjustmentSeries} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: tickColor }} minTickGap={20} />
              <YAxis tick={{ fontSize: 11, fill: tickColor }} />
              <Tooltip
                contentStyle={tooltipStyle}
                formatter={(val, name) => [val, name]}
                labelFormatter={(label) => {
                  const pt = adjustmentSeries.find((p) => p.date === label);
                  return pt
                    ? `${label} · End Stock: ${pt.end_stock ?? "N/A"}${pt.censored ? " (Stockout)" : ""}`
                    : String(label);
                }}
              />
              {censoredDates.map((d) => (
                <ReferenceArea
                  key={d}
                  x1={d}
                  x2={d}
                  fill="#ef4444"
                  fillOpacity={0.18}
                  strokeOpacity={0}
                />
              ))}
              <Line
                type="monotone"
                dataKey="qty_raw"
                name="Observed Sales (Raw)"
                stroke="#64748b"
                strokeWidth={1.5}
                dot={false}
              />
              <Line
                type="monotone"
                dataKey="qty_adjusted"
                name="Corrected Demand"
                stroke="#dc2626"
                strokeWidth={2}
                dot={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}
