import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Clock, Send } from "lucide-react";
import {
  fetchAuditLogs,
  fetchPipelineAccuracy,
  fetchPipelineRuns,
  fetchSchedulerStatus,
  triggerSchedulerDigest,
} from "../api/client";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { CardSkeleton, ErrorBanner } from "../components/Skeleton";

export function PipelinePage() {
  const { t } = useI18n();
  const { isAdmin, canWrite } = useAuth();
  const [modelFilter, setModelFilter] = useState("");
  const [abcFilter, setAbcFilter] = useState("");
  const [auditActionFilter, setAuditActionFilter] = useState("");
  const [auditPage, setAuditPage] = useState(1);
  const [digestMsg, setDigestMsg] = useState<string | null>(null);

  const schedQuery = useQuery({
    queryKey: ["scheduler-status"],
    queryFn: fetchSchedulerStatus,
  });

  async function handleDigest() {
    setDigestMsg(null);
    try {
      const res = await triggerSchedulerDigest();
      setDigestMsg(res.detail);
    } catch (err) {
      setDigestMsg(err instanceof Error ? err.message : "Failed to send digest");
    }
  }

  const auditQuery = useQuery({
    queryKey: ["audit-logs", auditActionFilter, auditPage],
    queryFn: () =>
      fetchAuditLogs({
        action: auditActionFilter || undefined,
        page: auditPage,
        page_size: 15,
      }),
    enabled: isAdmin,
  });

  const runsQuery = useQuery({
    queryKey: ["pipeline-runs-list"],
    queryFn: () => fetchPipelineRuns(1, 20),
  });

  const accQuery = useQuery({
    queryKey: ["pipeline-accuracy"],
    queryFn: fetchPipelineAccuracy,
  });

  const filteredAccuracy = useMemo(() => {
    return (accQuery.data ?? []).filter((item) => {
      if (modelFilter && item.model_used !== modelFilter) return false;
      if (abcFilter && item.abc_class !== abcFilter) return false;
      return true;
    });
  }, [accQuery.data, modelFilter, abcFilter]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center gap-3">
          <Clock className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
          <div>
            <div className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {t("scheduler.title")}:{" "}
              <span className={schedQuery.data?.enabled ? "text-emerald-600 dark:text-emerald-400" : "text-slate-500"}>
                {schedQuery.data?.enabled ? "ENABLED" : "DISABLED"}
              </span>
            </div>
            <div className="text-xs text-slate-500 dark:text-slate-400">
              Every {schedQuery.data?.interval_hours ?? 24}h · UTC {schedQuery.data?.hour_utc ?? 2}:00 · Next ETA:{" "}
              {schedQuery.data?.next_run_eta ? new Date(schedQuery.data.next_run_eta).toLocaleString() : "—"}
            </div>
            {digestMsg && <div className="mt-1 text-xs text-indigo-600 dark:text-indigo-400">{digestMsg}</div>}
          </div>
        </div>
        {canWrite && (
          <button
            type="button"
            onClick={handleDigest}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <Send className="h-3.5 w-3.5" />
            {t("scheduler.sendDigest")}
          </button>
        )}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          {t("pipeline.runsHistory")}
        </h2>
        <p className="text-xs text-slate-500 dark:text-slate-400">{t("pipeline.subtitle")}</p>

        {runsQuery.isLoading ? (
          <div className="mt-4">
            <CardSkeleton className="h-48" />
          </div>
        ) : runsQuery.isError ? (
          <div className="mt-4">
            <ErrorBanner message="Failed to load pipeline runs." onRetry={() => runsQuery.refetch()} />
          </div>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
              <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                <tr>
                  <th className="px-3 py-2">Run #</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">As-of Date</th>
                  <th className="px-3 py-2 text-right">Processed</th>
                  <th className="px-3 py-2 text-right">Avg MAPE</th>
                  <th className="px-3 py-2 text-right">Avg WAPE</th>
                  <th className="px-3 py-2 text-right">Duration</th>
                  <th className="px-3 py-2">Flags</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(runsQuery.data?.items ?? []).map((r) => (
                  <tr key={r.run_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                    <td className="px-3 py-2 font-mono font-semibold">#{r.run_id}</td>
                    <td className="px-3 py-2">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          r.status === "SUCCESS"
                            ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                            : r.status === "RUNNING"
                            ? "bg-blue-100 text-blue-800 dark:bg-blue-950/60 dark:text-blue-300"
                            : "bg-red-100 text-red-800 dark:bg-red-950/60 dark:text-red-300"
                        }`}
                      >
                        {r.status}
                      </span>
                    </td>
                    <td className="px-3 py-2">{r.as_of_date ?? "—"}</td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {r.skus_processed ?? "—"}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {r.avg_mape !== null ? `${r.avg_mape.toFixed(1)}%` : "—"}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {r.avg_wape !== null ? `${r.avg_wape.toFixed(1)}%` : "—"}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {r.duration_seconds !== null ? `${r.duration_seconds.toFixed(2)}s` : "—"}
                    </td>
                    <td className="px-3 py-2">
                      {r.feature_flags ? (
                        <span className="font-mono text-[10px] text-slate-500 dark:text-slate-400">
                          {String(r.feature_flags.order_policy ?? "")}
                          {r.feature_flags.censored_correction ? " · CENS" : ""}
                          {r.feature_flags.lt_variability ? " · LT_VAR" : ""}
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            {t("pipeline.modelAccuracy")}
          </h2>
          <div className="flex items-center gap-2 text-xs">
            <select
              aria-label="Filter by model"
              value={modelFilter}
              onChange={(e) => setModelFilter(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
            >
              <option value="">All Models</option>
              <option value="HoltWinters">HoltWinters</option>
              <option value="CrostonSBA">CrostonSBA</option>
              <option value="SMA28">SMA28</option>
            </select>
            <select
              aria-label="Filter by ABC class"
              value={abcFilter}
              onChange={(e) => setAbcFilter(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
            >
              <option value="">All ABC</option>
              <option value="A">Class A</option>
              <option value="B">Class B</option>
              <option value="C">Class C</option>
            </select>
          </div>
        </div>

        {accQuery.isLoading ? (
          <div className="mt-4">
            <CardSkeleton className="h-64" />
          </div>
        ) : accQuery.isError ? (
          <div className="mt-4">
            <ErrorBanner message="Failed to load model accuracy." onRetry={() => accQuery.refetch()} />
          </div>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
              <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                <tr>
                  <th className="px-3 py-2">SKU</th>
                  <th className="px-3 py-2">Name</th>
                  <th className="px-3 py-2">Class</th>
                  <th className="px-3 py-2">Model</th>
                  <th className="px-3 py-2 text-right">MAPE</th>
                  <th className="px-3 py-2 text-right">WAPE</th>
                  <th className="px-3 py-2 text-right">Baseline MAPE</th>
                  <th className="px-3 py-2">Confidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {filteredAccuracy.map((a) => {
                  const beatsBaseline =
                    a.model_mape !== null &&
                    a.baseline_mape !== null &&
                    a.model_mape <= a.baseline_mape;
                  return (
                    <tr key={a.product_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                      <td className="px-3 py-2 font-mono font-semibold">{a.sku_code}</td>
                      <td className="max-w-[200px] truncate px-3 py-2">{a.product_name}</td>
                      <td className="px-3 py-2 font-medium">
                        {a.abc_class ?? "-"}
                        {a.xyz_class ?? "-"}
                      </td>
                      <td className="px-3 py-2">{a.model_used ?? "—"}</td>
                      <td className="px-3 py-2 text-right tabular-nums">
                        {a.model_mape !== null ? `${a.model_mape.toFixed(2)}%` : "—"}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums">
                        {a.model_wape !== null ? `${a.model_wape.toFixed(2)}%` : "—"}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums">
                        {a.baseline_mape !== null ? `${a.baseline_mape.toFixed(2)}%` : "—"}
                        {beatsBaseline && (
                          <span className="ml-1.5 rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
                            ≤ base
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-2">
                        {a.low_confidence ? (
                          <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                            Low
                          </span>
                        ) : (
                          <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
                            Normal
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            {t("audit.title")}
          </h2>
          {isAdmin && (
            <input
              type="text"
              placeholder={`${t("audit.action")} (e.g. PO_CREATE)`}
              value={auditActionFilter}
              onChange={(e) => {
                setAuditActionFilter(e.target.value.toUpperCase());
                setAuditPage(1);
              }}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
            />
          )}
        </div>

        {!isAdmin ? (
          <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">{t("audit.adminOnly")}</p>
        ) : auditQuery.isLoading ? (
          <div className="mt-3">
            <CardSkeleton className="h-32" />
          </div>
        ) : auditQuery.isError ? (
          <div className="mt-3">
            <ErrorBanner message="Failed to load audit logs." onRetry={() => auditQuery.refetch()} />
          </div>
        ) : (
          <>
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
                <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                  <tr>
                    <th className="px-3 py-2">{t("audit.timestamp")}</th>
                    <th className="px-3 py-2">{t("audit.actor")}</th>
                    <th className="px-3 py-2">{t("audit.action")}</th>
                    <th className="px-3 py-2">{t("audit.entity")}</th>
                    <th className="px-3 py-2">{t("audit.details")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {(auditQuery.data?.items ?? []).map((log) => (
                    <tr key={log.audit_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                      <td className="px-3 py-2 font-mono text-[11px] text-slate-500 dark:text-slate-400">
                        {log.created_at ? new Date(log.created_at).toLocaleString() : "—"}
                      </td>
                      <td className="px-3 py-2">
                        <span className="font-medium">{log.actor_username}</span>{" "}
                        <span className="rounded bg-slate-100 px-1 py-0.5 text-[10px] dark:bg-slate-800">
                          {log.actor_role}
                        </span>
                      </td>
                      <td className="px-3 py-2 font-mono font-semibold">{log.action}</td>
                      <td className="px-3 py-2">
                        {log.entity_type}
                        {log.entity_id ? ` #${log.entity_id}` : ""}
                      </td>
                      <td className="max-w-xs truncate px-3 py-2 font-mono text-[11px] text-slate-500 dark:text-slate-400">
                        {log.payload_json ? JSON.stringify(log.payload_json) : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-3 flex items-center justify-end gap-2 text-xs">
              <button
                type="button"
                disabled={auditPage <= 1}
                onClick={() => setAuditPage((p) => Math.max(1, p - 1))}
                className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
              >
                Prev
              </button>
              <span className="text-slate-500 dark:text-slate-400">Page {auditPage}</span>
              <button
                type="button"
                disabled={(auditQuery.data?.items.length ?? 0) < 15}
                onClick={() => setAuditPage((p) => p + 1)}
                className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
              >
                Next
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
