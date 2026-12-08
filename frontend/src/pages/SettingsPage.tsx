import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, RotateCcw, Save } from "lucide-react";
import { fetchSettings, resetSettings, updateSettings } from "../api/client";
import { useI18n } from "../i18n";
import { CardSkeleton, ErrorBanner } from "../components/Skeleton";

interface Props {
  onRunPipeline: () => void;
  isPipelineRunning: boolean;
}

export function SettingsPage({ onRunPipeline, isPipelineRunning }: Props) {
  const queryClient = useQueryClient();
  const { t } = useI18n();
  const [draft, setDraft] = useState<Record<string, unknown>>({});
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [staleHint, setStaleHint] = useState(false);

  const settingsQuery = useQuery({
    queryKey: ["app-settings"],
    queryFn: fetchSettings,
  });

  useEffect(() => {
    if (!settingsQuery.data) return;
    const map: Record<string, unknown> = {};
    settingsQuery.data.forEach((s) => {
      map[s.setting_key] = s.value;
    });
    setDraft(map);
  }, [settingsQuery.data]);

  const handleSave = async () => {
    setSaving(true);
    setErrorMsg(null);
    try {
      const res = await updateSettings(draft);
      setStaleHint(res.analytics_stale);
      queryClient.invalidateQueries({ queryKey: ["app-settings"] });
      queryClient.invalidateQueries({ queryKey: ["feature-flags"] });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save settings");
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    setSaving(true);
    setErrorMsg(null);
    try {
      const res = await resetSettings();
      setStaleHint(res.analytics_stale);
      queryClient.invalidateQueries({ queryKey: ["app-settings"] });
      queryClient.invalidateQueries({ queryKey: ["feature-flags"] });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to reset settings");
    } finally {
      setSaving(false);
    }
  };

  if (settingsQuery.isLoading) return <CardSkeleton className="h-80" />;
  if (settingsQuery.isError) {
    return <ErrorBanner message="Failed to load settings." onRetry={() => settingsQuery.refetch()} />;
  }

  const groups = ["general", "segmentation", "inventory", "features"] as const;

  return (
    <div className="space-y-4">
      {staleHint && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          <span>{t("settings.staleHint")}</span>
          <button
            type="button"
            disabled={isPipelineRunning}
            onClick={() => {
              onRunPipeline();
              setStaleHint(false);
            }}
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 font-medium text-white hover:bg-amber-700 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {isPipelineRunning ? t("table.pipelineRunning") : t("table.rerunPipeline")}
          </button>
        </div>
      )}

      {errorMsg && <ErrorBanner message={errorMsg} />}

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {t("settings.title")}
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">{t("settings.subtitle")}</p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={saving}
              onClick={handleReset}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              {t("settings.reset")}
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={handleSave}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {t("settings.save")}
            </button>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-6 md:grid-cols-2">
          {groups.map((grp) => {
            const items = (settingsQuery.data ?? []).filter((s) => s.category === grp);
            return (
              <div
                key={grp}
                className="rounded-xl border border-slate-200 p-4 dark:border-slate-800"
              >
                <h3 className="mb-3 text-xs font-bold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  {grp}
                </h3>
                <div className="space-y-3">
                  {items.map((item) => {
                    const key = item.setting_key;
                    const val = draft[key];
                    return (
                      <div key={key} className="flex items-center justify-between gap-3 text-xs">
                        <div>
                          <div className="font-mono font-semibold text-slate-800 dark:text-slate-200">
                            {key}
                          </div>
                          {item.description && (
                            <div className="text-[11px] text-slate-500 dark:text-slate-400">
                              {item.description}
                            </div>
                          )}
                        </div>
                        {typeof val === "boolean" ? (
                          <input
                            type="checkbox"
                            checked={val}
                            onChange={(e) =>
                              setDraft((prev) => ({ ...prev, [key]: e.target.checked }))
                            }
                            className="h-4 w-4 accent-blue-600"
                          />
                        ) : key === "currency_code" ? (
                          <select
                            value={String(val ?? "USD")}
                            onChange={(e) =>
                              setDraft((prev) => ({ ...prev, [key]: e.target.value }))
                            }
                            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 dark:border-slate-700 dark:bg-slate-800"
                          >
                            {["USD", "IDR", "EUR", "GBP", "SGD", "JPY"].map((c) => (
                              <option key={c} value={c}>
                                {c}
                              </option>
                            ))}
                          </select>
                        ) : key === "default_locale" ? (
                          <select
                            value={String(val ?? "en")}
                            onChange={(e) =>
                              setDraft((prev) => ({ ...prev, [key]: e.target.value }))
                            }
                            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 dark:border-slate-700 dark:bg-slate-800"
                          >
                            <option value="en">en</option>
                            <option value="id">id</option>
                          </select>
                        ) : key === "order_policy" ? (
                          <select
                            value={String(val ?? "EOQ")}
                            onChange={(e) =>
                              setDraft((prev) => ({ ...prev, [key]: e.target.value }))
                            }
                            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 dark:border-slate-700 dark:bg-slate-800"
                          >
                            <option value="EOQ">EOQ</option>
                            <option value="COVERAGE">COVERAGE</option>
                          </select>
                        ) : (
                          <input
                            type="number"
                            step="0.01"
                            value={Number(val ?? 0)}
                            onChange={(e) =>
                              setDraft((prev) => ({ ...prev, [key]: Number(e.target.value) }))
                            }
                            className="w-24 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-right dark:border-slate-700 dark:bg-slate-800"
                          />
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
