import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, RotateCcw, Save, UserPlus } from "lucide-react";
import { createUser, fetchSettings, fetchUsers, resetSettings, updateSettings, updateUser } from "../api/client";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import type { UserRole } from "../types/api";
import { CardSkeleton, ErrorBanner } from "../components/Skeleton";

interface Props {
  onRunPipeline: () => void;
  isPipelineRunning: boolean;
}

export function SettingsPage({ onRunPipeline, isPipelineRunning }: Props) {
  const queryClient = useQueryClient();
  const { t } = useI18n();
  const { isAdmin } = useAuth();
  const [draft, setDraft] = useState<Record<string, unknown>>({});
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [staleHint, setStaleHint] = useState(false);

  const [newUsername, setNewUsername] = useState("");
  const [newFullName, setNewFullName] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState<UserRole>("VIEWER");
  const [userError, setUserError] = useState<string | null>(null);

  const usersQuery = useQuery({
    queryKey: ["admin-users"],
    queryFn: fetchUsers,
    enabled: isAdmin,
  });

  async function handleAddUser(e: React.FormEvent) {
    e.preventDefault();
    setUserError(null);
    try {
      await createUser({
        username: newUsername.trim(),
        full_name: newFullName.trim(),
        password: newPassword,
        role: newRole,
      });
      setNewUsername("");
      setNewFullName("");
      setNewPassword("");
      setNewRole("VIEWER");
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    } catch (err) {
      setUserError(err instanceof Error ? err.message : "Failed to create user");
    }
  }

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
              disabled={saving || !isAdmin}
              onClick={handleReset}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              {t("settings.reset")}
            </button>
            <button
              type="button"
              disabled={saving || !isAdmin}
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
                        ) : key === "alert_webhook_url" ? (
                          <input
                            type="url"
                            placeholder="https://hooks.example.com/..."
                            value={String(val ?? "")}
                            disabled={!isAdmin}
                            onChange={(e) =>
                              setDraft((prev) => ({ ...prev, [key]: e.target.value }))
                            }
                            className="w-64 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800"
                          />
                        ) : (
                          <input
                            type="number"
                            step="0.01"
                            value={Number(val ?? 0)}
                            disabled={!isAdmin}
                            onChange={(e) =>
                              setDraft((prev) => ({ ...prev, [key]: Number(e.target.value) }))
                            }
                            className="w-24 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-right disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800"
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

        {isAdmin && (
          <div className="mt-6 border-t border-slate-200 pt-5 dark:border-slate-800">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {t("users.tabTitle")}
            </h3>
            {userError && (
              <div className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700 dark:bg-red-950/40 dark:text-red-300">
                {userError}
              </div>
            )}
            <form onSubmit={handleAddUser} className="mt-3 flex flex-wrap items-end gap-2 text-xs">
              <input
                type="text"
                required
                placeholder={t("auth.username")}
                value={newUsername}
                onChange={(e) => setNewUsername(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
              />
              <input
                type="text"
                required
                placeholder={t("users.fullName")}
                value={newFullName}
                onChange={(e) => setNewFullName(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
              />
              <input
                type="password"
                required
                minLength={6}
                placeholder={t("auth.password")}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
              />
              <select
                value={newRole}
                onChange={(e) => setNewRole(e.target.value as UserRole)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
              >
                <option value="VIEWER">VIEWER</option>
                <option value="BUYER">BUYER</option>
                <option value="ADMIN">ADMIN</option>
              </select>
              <button
                type="submit"
                className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 font-medium text-white hover:bg-indigo-700"
              >
                <UserPlus className="h-3.5 w-3.5" />
                {t("users.addUser")}
              </button>
            </form>

            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
                <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                  <tr>
                    <th className="px-3 py-2">{t("auth.username")}</th>
                    <th className="px-3 py-2">{t("users.fullName")}</th>
                    <th className="px-3 py-2">{t("users.role")}</th>
                    <th className="px-3 py-2">{t("users.status")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {(usersQuery.data ?? []).map((u) => (
                    <tr key={u.user_id ?? u.username}>
                      <td className="px-3 py-2 font-mono font-semibold">{u.username}</td>
                      <td className="px-3 py-2">{u.full_name}</td>
                      <td className="px-3 py-2">
                        <select
                          value={u.role}
                          disabled={u.user_id === null}
                          onChange={async (e) => {
                            if (u.user_id === null) return;
                            await updateUser(u.user_id, { role: e.target.value as UserRole });
                            queryClient.invalidateQueries({ queryKey: ["admin-users"] });
                          }}
                          className="rounded border border-slate-300 bg-white px-2 py-0.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                        >
                          <option value="VIEWER">VIEWER</option>
                          <option value="BUYER">BUYER</option>
                          <option value="ADMIN">ADMIN</option>
                        </select>
                      </td>
                      <td className="px-3 py-2">
                        <button
                          type="button"
                          disabled={u.user_id === null}
                          onClick={async () => {
                            if (u.user_id === null) return;
                            await updateUser(u.user_id, { is_active: !u.is_active });
                            queryClient.invalidateQueries({ queryKey: ["admin-users"] });
                          }}
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                            u.is_active
                              ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                              : "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                          }`}
                        >
                          {u.is_active ? "Active" : "Inactive"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
