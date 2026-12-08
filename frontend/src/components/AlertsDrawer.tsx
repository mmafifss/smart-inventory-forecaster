import { useCallback, useEffect, useState } from "react";
import { CheckCheck, X } from "lucide-react";
import {
  acknowledgeAlert,
  acknowledgeAllAlerts,
  fetchAlerts,
} from "../api/client";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import type { AlertItem } from "../types/api";

interface AlertsDrawerProps {
  open: boolean;
  onClose: () => void;
  onUnreadChange: (count: number) => void;
}

export default function AlertsDrawer({
  open,
  onClose,
  onUnreadChange,
}: AlertsDrawerProps) {
  const { t } = useI18n();
  const { canWrite } = useAuth();
  const [items, setItems] = useState<AlertItem[]>([]);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchAlerts(unreadOnly, 1, 50);
      setItems(res.items);
      onUnreadChange(res.unread_count);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load alerts");
    } finally {
      setLoading(false);
    }
  }, [unreadOnly, onUnreadChange]);

  useEffect(() => {
    if (open) {
      load();
    }
  }, [open, load]);

  async function handleAck(alertId: number) {
    try {
      await acknowledgeAlert(alertId);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ack failed");
    }
  }

  async function handleAckAll() {
    try {
      await acknowledgeAllAlerts();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ack all failed");
    }
  }

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/40">
      <div className="w-full max-w-md bg-white dark:bg-slate-900 h-full shadow-xl border-l border-slate-200 dark:border-slate-800 flex flex-col">
        <div className="flex items-center justify-between px-4 py-3 border-b border-slate-200 dark:border-slate-800">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            {t("alerts.title")}
          </h2>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex items-center justify-between px-4 py-2.5 border-b border-slate-100 dark:border-slate-800 text-xs">
          <label className="inline-flex items-center gap-2 text-slate-700 dark:text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={unreadOnly}
              onChange={(e) => setUnreadOnly(e.target.checked)}
              className="rounded border-slate-300 dark:border-slate-700"
            />
            {t("alerts.unreadOnly")}
          </label>
          {canWrite && (
            <button
              onClick={handleAckAll}
              className="inline-flex items-center gap-1 rounded-md bg-indigo-50 dark:bg-indigo-950/60 px-2.5 py-1 text-xs font-medium text-indigo-700 dark:text-indigo-300 hover:bg-indigo-100 dark:hover:bg-indigo-900/60"
            >
              <CheckCheck className="w-3.5 h-3.5" />
              {t("alerts.ackAll")}
            </button>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {error && (
            <div className="rounded-lg bg-red-50 dark:bg-red-950/40 p-2.5 text-xs text-red-700 dark:text-red-300">
              {error}
            </div>
          )}
          {loading ? (
            <div className="text-xs text-slate-500 dark:text-slate-400 py-8 text-center">
              Loading...
            </div>
          ) : items.length === 0 ? (
            <div className="text-xs text-slate-500 dark:text-slate-400 py-8 text-center">
              {t("alerts.empty")}
            </div>
          ) : (
            items.map((a) => (
              <div
                key={a.alert_id}
                className={`rounded-lg border p-3 text-xs ${
                  a.is_read
                    ? "border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 opacity-75"
                    : "border-amber-200 dark:border-amber-900/60 bg-white dark:bg-slate-800/70"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <span
                    className={`inline-flex rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                      a.severity === "HIGH"
                        ? "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300"
                        : "bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300"
                    }`}
                  >
                    {a.alert_type}
                  </span>
                  {!a.is_read && canWrite && (
                    <button
                      onClick={() => handleAck(a.alert_id)}
                      className="text-[11px] font-medium text-indigo-600 dark:text-indigo-400 hover:underline"
                    >
                      {t("alerts.ack")}
                    </button>
                  )}
                </div>
                <div className="mt-1.5 font-semibold text-slate-900 dark:text-slate-100">
                  {a.title}
                </div>
                <p className="mt-1 text-slate-600 dark:text-slate-400">{a.message}</p>
                {a.is_read && a.acknowledged_by && (
                  <div className="mt-1.5 text-[10px] text-slate-400 dark:text-slate-500">
                    {t("alerts.acknowledgedBy")} {a.acknowledged_by}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
