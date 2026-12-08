import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Download, ShoppingCart, X } from "lucide-react";
import { createPurchaseOrders, fetchWarehouses, planPurchaseRequisition } from "../api/client";
import { useI18n } from "../i18n";
import { buildApprovedPlanCsv, formatCurrency } from "../lib/format";
import type { PlanResponse } from "../types/api";
import { ErrorBanner } from "./Skeleton";

interface Props {
  open: boolean;
  currencyCode?: string;
  onClose: () => void;
  onCreatedPos: (count: number) => void;
}

export function PrPlannerDrawer({ open, currencyCode = "USD", onClose, onCreatedPos }: Props) {
  const { t, locale } = useI18n();
  const [budgetStr, setBudgetStr] = useState("50000");
  const [strategy, setStrategy] = useState<"GREEDY" | "VALUE_PER_DOLLAR">("GREEDY");
  const [targetWhId, setTargetWhId] = useState<string>("");
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [creating, setCreating] = useState(false);

  const whQuery = useQuery({
    queryKey: ["master-warehouses-planner"],
    queryFn: () => fetchWarehouses(false),
    enabled: open,
  });

  if (!open) return null;

  const handlePlan = async () => {
    const budget = Math.max(0, Number(budgetStr) || 0);
    setLoading(true);
    setError(null);
    try {
      const res = await planPurchaseRequisition(budget, strategy);
      setPlan(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to compute plan");
    } finally {
      setLoading(false);
    }
  };

  const handleExportCsv = () => {
    if (!plan) return;
    const csv = buildApprovedPlanCsv(plan.approved);
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const today = new Date().toISOString().slice(0, 10);
    const link = document.createElement("a");
    link.href = url;
    link.download = `approved_purchase_order_${today}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const handleCreatePos = async () => {
    if (!plan || plan.approved.length === 0) return;
    setCreating(true);
    setError(null);
    try {
      const items = plan.approved.map((a) => ({
        product_id: a.product_id,
        quantity: a.approved_qty ?? a.recommended_order_qty,
        warehouse_id: targetWhId ? Number(targetWhId) : null,
      }));
      const created = await createPurchaseOrders(items);
      setConfirmOpen(false);
      onCreatedPos(created.length);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create POs");
      setConfirmOpen(false);
    } finally {
      setCreating(false);
    }
  };

  const pctUsed =
    plan && plan.budget > 0 ? Math.min(100, (plan.budget_used / plan.budget) * 100) : 0;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/50">
      <div className="flex h-full w-full max-w-2xl flex-col bg-white shadow-2xl dark:bg-slate-900 dark:text-slate-100">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4 dark:border-slate-800">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
              {t("planner.title")}
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {t("planner.subtitle")}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close PR planner"
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          <div className="flex items-end gap-3">
            <div className="flex-1">
              <label
                htmlFor="pr-budget-input"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                {t("planner.budgetLabel")} ({currencyCode})
              </label>
              <input
                id="pr-budget-input"
                type="number"
                min={0}
                step={500}
                value={budgetStr}
                onChange={(e) => setBudgetStr(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>
            <div>
              <label
                htmlFor="pr-strategy-select"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                {t("planner.strategy")}
              </label>
              <select
                id="pr-strategy-select"
                value={strategy}
                onChange={(e) => setStrategy(e.target.value as "GREEDY" | "VALUE_PER_DOLLAR")}
                className="mt-1 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              >
                <option value="GREEDY">{t("planner.greedy")}</option>
                <option value="VALUE_PER_DOLLAR">{t("planner.valuePerDollar")}</option>
              </select>
            </div>
            <div>
              <label
                htmlFor="pr-wh-select"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                {t("po.targetWarehouse")}
              </label>
              <select
                id="pr-wh-select"
                value={targetWhId}
                onChange={(e) => setTargetWhId(e.target.value)}
                className="mt-1 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              >
                <option value="">Default</option>
                {(whQuery.data ?? []).map((w) => (
                  <option key={w.warehouse_id} value={String(w.warehouse_id)}>
                    {w.name}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              onClick={handlePlan}
              disabled={loading}
              className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {loading ? t("planner.planning") : t("planner.runPlan")}
            </button>
          </div>

          {error && <ErrorBanner message={error} />}

          {plan && (
            <>
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-800/60">
                <div className="flex justify-between text-xs font-medium text-slate-700 dark:text-slate-300">
                  <span>Budget Used: {formatCurrency(plan.budget_used, currencyCode, locale)}</span>
                  <span>Remaining: {formatCurrency(plan.budget_remaining, currencyCode, locale)}</span>
                </div>
                <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                  <div
                    className="h-full bg-blue-600 transition-all"
                    style={{ width: `${pctUsed}%` }}
                  />
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-4 text-xs">
                  <span className="inline-flex items-center gap-1 text-emerald-700 dark:text-emerald-400">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    {plan.approved.length} {t("planner.approved")}
                  </span>
                  <span className="inline-flex items-center gap-1 text-amber-700 dark:text-amber-400">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    {plan.deferred.length} {t("planner.deferred")} ({plan.residual_risk.critical_deferred_count}{" "}
                    Critical)
                  </span>
                  <span className="font-medium text-red-700 dark:text-red-400">
                    Residual Lost Sales Risk:{" "}
                    {formatCurrency(plan.residual_risk.estimated_lost_sales_value, currencyCode, locale)}
                  </span>
                </div>
              </div>

              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  {t("planner.approved")} ({plan.approved.length})
                </h3>
                {plan.approved.length === 0 ? (
                  <p className="text-xs text-slate-400">No items fit in budget.</p>
                ) : (
                  <div className="divide-y divide-slate-100 rounded-lg border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
                    {plan.approved.map((a) => (
                      <div
                        key={a.product_id}
                        className="flex items-center justify-between px-3 py-2 text-xs"
                      >
                        <div>
                          <span className="font-mono font-semibold">{a.sku_code}</span>{" "}
                          <span className="text-slate-600 dark:text-slate-400">{a.product_name}</span>
                          {a.is_partial && (
                            <span className="ml-2 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800 dark:bg-amber-950/70 dark:text-amber-300">
                              Partial ({a.approved_qty}/{a.recommended_order_qty})
                            </span>
                          )}
                        </div>
                        <div className="text-right font-semibold">
                          {a.approved_qty} u · {formatCurrency(a.approved_cost, currencyCode, locale)}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {plan.deferred.length > 0 && (
                <div>
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                    {t("planner.deferred")} ({plan.deferred.length})
                  </h3>
                  <div className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-slate-50/60 dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-800/40">
                    {plan.deferred.map((d) => (
                      <div
                        key={d.product_id}
                        className="flex items-center justify-between px-3 py-2 text-xs text-slate-600 dark:text-slate-300"
                      >
                        <div>
                          <span className="font-mono font-semibold text-slate-800 dark:text-slate-100">
                            {d.sku_code}
                          </span>{" "}
                          <span>{d.product_name}</span>
                          <span className="ml-2 rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-semibold dark:bg-slate-700">
                            {d.risk_status}
                          </span>
                        </div>
                        <div className="text-right">
                          {d.recommended_order_qty} u ·{" "}
                          {formatCurrency(d.recommended_order_qty * d.unit_cost, currencyCode, locale)}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-slate-200 px-5 py-3 dark:border-slate-800">
          <button
            type="button"
            disabled={!plan || plan.approved.length === 0}
            onClick={handleExportCsv}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5" />
            {t("planner.exportApproved")}
          </button>

          <button
            type="button"
            disabled={!plan || plan.approved.length === 0}
            onClick={() => setConfirmOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-40"
          >
            <ShoppingCart className="h-3.5 w-3.5" />
            {t("planner.createPos")}
          </button>
        </div>

        {confirmOpen && plan && (
          <div className="fixed inset-0 z-60 flex items-center justify-center bg-slate-900/50 p-4">
            <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                Confirm Purchase Order Creation
              </h3>
              <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
                Create {plan.approved.length} OPEN purchase order(s) totaling{" "}
                <strong>{formatCurrency(plan.budget_used, currencyCode, locale)}</strong>?
              </p>
              <div className="mt-4 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setConfirmOpen(false)}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 dark:border-slate-700 dark:text-slate-200"
                >
                  {t("common.cancel")}
                </button>
                <button
                  type="button"
                  disabled={creating}
                  onClick={handleCreatePos}
                  className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                >
                  {creating ? "Creating..." : "Confirm & Create"}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
