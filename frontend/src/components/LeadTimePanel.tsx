import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Clock } from "lucide-react";
import { useI18n } from "../i18n";
import { useTheme } from "../lib/theme";
import type { ProductLeadTimeResponse } from "../types/api";
import { CardSkeleton, ErrorBanner } from "./Skeleton";

interface Props {
  data?: ProductLeadTimeResponse;
  skuCode?: string;
  isLoading: boolean;
  isError: boolean;
  onRetry: () => void;
}

export function LeadTimePanel({ data, skuCode, isLoading, isError, onRetry }: Props) {
  const { t } = useI18n();
  const { resolvedTheme } = useTheme();
  const isDark = resolvedTheme === "dark";

  if (isLoading) return <CardSkeleton className="h-56" />;
  if (isError) return <ErrorBanner message="Failed to load lead-time analytics." onRetry={onRetry} />;
  if (!data) return null;

  const isLowData = data.observations < 4;

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Clock className="h-4 w-4 text-blue-600 dark:text-blue-400" />
          <div>
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {t("lt.title")} {skuCode ? `· ${skuCode}` : ""}
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {t("lt.configured")}: {data.configured_lead_time}d · {t("lt.observed")}:{" "}
              <span className="font-semibold text-slate-800 dark:text-slate-200">
                {data.lead_time_mean.toFixed(1)} ± {data.lead_time_std.toFixed(2)}d
              </span>
            </p>
          </div>
        </div>
        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
            isLowData
              ? "bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300"
              : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
          }`}
        >
          {data.observations} PO obs{isLowData ? ` ${t("lt.lowData")}` : ""}
        </span>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="h-40">
          {data.histogram.length === 0 ? (
            <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-400 dark:border-slate-700">
              {t("lt.noHistory")}
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.histogram} margin={{ top: 4, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={isDark ? "#334155" : "#e2e8f0"} />
                <XAxis dataKey="days" tick={{ fontSize: 11, fill: isDark ? "#94a3b8" : "#475569" }} unit="d" />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: isDark ? "#94a3b8" : "#475569" }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: isDark ? "#0f172a" : "#ffffff",
                    borderColor: isDark ? "#334155" : "#e2e8f0",
                    color: isDark ? "#f1f5f9" : "#0f172a",
                  }}
                />
                <Bar dataKey="count" name="POs" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        <div className="overflow-x-auto">
          <p className="mb-1.5 text-xs font-medium text-slate-600 dark:text-slate-300">{t("lt.last5")}</p>
          {data.history.length === 0 ? (
            <p className="text-xs text-slate-400">{t("lt.noHistory")}</p>
          ) : (
            <table className="min-w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <tr>
                  <th className="py-1 pr-2">PO</th>
                  <th className="py-1 pr-2">Ordered</th>
                  <th className="py-1 pr-2">Received</th>
                  <th className="py-1 text-right">LT</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.history.slice(0, 5).map((h) => (
                  <tr key={h.po_id}>
                    <td className="py-1 pr-2 font-mono">#{h.po_id}</td>
                    <td className="py-1 pr-2 text-slate-600 dark:text-slate-400">{h.order_date}</td>
                    <td className="py-1 pr-2 text-slate-600 dark:text-slate-400">{h.received_date}</td>
                    <td className="py-1 text-right font-semibold">{h.actual_lead_time_days}d</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
