import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarOff, CheckCircle2, Plus, ShieldCheck, Trash2 } from "lucide-react";
import {
  activateDraftProduct,
  createClosure,
  deleteClosure,
  fetchClosures,
  fetchDataHealthSummary,
  fetchWarehouses,
} from "../../api/client";
import type { DataHealthSkuOut } from "../../types/api";

interface Props {
  canWrite: boolean;
  onError: (msg: string | null) => void;
  onInfo: (msg: string | null) => void;
}

export function DataHealthTab({ canWrite, onError, onInfo }: Props) {
  const queryClient = useQueryClient();
  const [closureDate, setClosureDate] = useState("");
  const [closureReason, setClosureReason] = useState("");
  const [closureWhId, setClosureWhId] = useState<string>("");

  // Draft activation modal
  const [draftModal, setDraftModal] = useState<DataHealthSkuOut | null>(null);
  const [dName, setDName] = useState("");
  const [dCategory, setDCategory] = useState("Electronics");
  const [dCost, setDCost] = useState("10");
  const [dPrice, setDPrice] = useState("20");
  const [dLt, setDLt] = useState("7");
  const [dMoq, setDMoq] = useState("1");
  const [dStock, setDStock] = useState("0");

  const summaryQuery = useQuery({ queryKey: ["data-health-summary"], queryFn: fetchDataHealthSummary });
  const closuresQuery = useQuery({ queryKey: ["data-health-closures"], queryFn: fetchClosures });
  const warehousesQuery = useQuery({ queryKey: ["warehouses"], queryFn: () => fetchWarehouses(true) });

  const handleAddClosure = async () => {
    if (!closureDate || !closureReason.trim()) return;
    onError(null);
    try {
      await createClosure({
        closure_date: closureDate,
        reason: closureReason.trim(),
        warehouse_id: closureWhId ? Number(closureWhId) : null,
      });
      setClosureDate("");
      setClosureReason("");
      onInfo("Store closure date added. Re-run pipeline to mask closed days from demand.");
      queryClient.invalidateQueries({ queryKey: ["data-health-closures"] });
      queryClient.invalidateQueries({ queryKey: ["data-health-summary"] });
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Failed to add closure");
    }
  };

  const openDraftModal = (sku: DataHealthSkuOut) => {
    setDraftModal(sku);
    setDName(sku.product_name.replace(" (Draft)", ""));
    setDCategory(sku.category === "Draft / Unmapped" ? "General" : sku.category);
    setDCost(String(sku.unit_cost || 10));
    setDPrice(String(sku.selling_price || 20));
    setDLt(String(sku.lead_time_days || 7));
    setDMoq(String(sku.min_order_qty || 1));
    setDStock(String(sku.current_stock || 0));
  };

  const handleActivateDraft = async () => {
    if (!draftModal) return;
    onError(null);
    try {
      await activateDraftProduct(draftModal.product_id, {
        product_name: dName,
        category: dCategory,
        unit_cost: Number(dCost),
        selling_price: Number(dPrice),
        lead_time_days: Number(dLt),
        min_order_qty: Number(dMoq),
        current_stock: Number(dStock),
      });
      setDraftModal(null);
      onInfo(`Activated SKU '${draftModal.sku_code}'. Re-run pipeline to include it in forecasts & PRs.`);
      queryClient.invalidateQueries({ queryKey: ["data-health-summary"] });
      queryClient.invalidateQueries({ queryKey: ["master-products"] });
      queryClient.invalidateQueries({ queryKey: ["products-table"] });
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Failed to activate draft SKU");
    }
  };

  const summary = summaryQuery.data;

  return (
    <div className="mt-4 space-y-5 text-xs">
      {/* KPI Strip */}
      {summary && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
            <div className="text-[11px] text-slate-500">Avg Quality Score</div>
            <div className="mt-1 flex items-center gap-1.5 text-lg font-bold text-slate-900 dark:text-slate-100">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              {summary.avg_score}/100
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
            <div className="text-[11px] text-slate-500">HIGH / MEDIUM</div>
            <div className="mt-1 text-lg font-bold text-emerald-600">
              {summary.tiers.HIGH} / {summary.tiers.MEDIUM}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
            <div className="text-[11px] text-slate-500">LOW / INSUFFICIENT</div>
            <div className="mt-1 text-lg font-bold text-amber-600">
              {summary.tiers.LOW} / {summary.tiers.INSUFFICIENT}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
            <div className="text-[11px] text-slate-500">Draft SKUs</div>
            <div className="mt-1 text-lg font-bold text-amber-600">{summary.draft_sku_count}</div>
          </div>
          <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
            <div className="text-[11px] text-slate-500">Open Quarantine / Closures</div>
            <div className="mt-1 text-lg font-bold text-slate-800 dark:text-slate-200">
              {summary.open_quarantine_count} / {summary.closure_count}
            </div>
          </div>
        </div>
      )}

      {/* Flagged SKUs Table */}
      <div className="space-y-2">
        <h3 className="font-semibold text-slate-800 dark:text-slate-100">
          Flagged &amp; Draft SKUs ({summary?.flagged_skus.length ?? 0})
        </h3>
        <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
          <table className="min-w-full divide-y divide-slate-200 text-left dark:divide-slate-800">
            <thead className="bg-slate-50 dark:bg-slate-800/60">
              <tr>
                <th className="px-3 py-2">SKU</th>
                <th className="px-3 py-2">Product</th>
                <th className="px-3 py-2">Status / Tier</th>
                <th className="px-3 py-2 text-right">Score</th>
                <th className="px-3 py-2">Flags</th>
                <th className="px-3 py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(summary?.flagged_skus ?? []).map((s) => (
                <tr key={s.product_id}>
                  <td className="px-3 py-2 font-mono font-semibold">{s.sku_code}</td>
                  <td className="px-3 py-2">{s.product_name}</td>
                  <td className="px-3 py-2">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        s.data_quality_tier === "HIGH"
                          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                          : s.data_quality_tier === "MEDIUM"
                          ? "bg-blue-100 text-blue-800 dark:bg-blue-950/60 dark:text-blue-300"
                          : "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                      }`}
                    >
                      {s.data_status === "DRAFT" ? "DRAFT · " : ""}
                      {s.data_quality_tier}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right font-mono">{s.data_quality_score}</td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-1">
                      {s.data_quality_flags.map((f) => (
                        <span
                          key={f}
                          className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                        >
                          {f}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="px-3 py-2 text-right">
                    {s.data_status === "DRAFT" && canWrite && (
                      <button
                        type="button"
                        onClick={() => openDraftModal(s)}
                        className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2 py-1 text-[11px] font-medium text-white"
                      >
                        <CheckCircle2 className="h-3 w-3" /> Complete &amp; Activate
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {(summary?.flagged_skus ?? []).length === 0 && (
                <tr>
                  <td colSpan={6} className="px-3 py-6 text-center text-slate-400">
                    All active SKUs passed data quality checks cleanly.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Store Closure Calendar */}
      <div className="space-y-3 rounded-xl border border-slate-200 p-4 dark:border-slate-800">
        <div className="flex items-center gap-2 font-semibold text-slate-800 dark:text-slate-100">
          <CalendarOff className="h-4 w-4 text-slate-500" />
          Store &amp; Warehouse Closure Calendar
        </div>
        <p className="text-[11px] text-slate-500">
          Days marked closed are masked during time-series preprocessing so holiday/outage zero-sales do not bias demand forecasts downward.
        </p>

        {canWrite && (
          <div className="flex flex-wrap items-end gap-2">
            <label className="block">
              <span className="block text-[11px] font-medium">Closure Date</span>
              <input
                type="date"
                value={closureDate}
                onChange={(e) => setClosureDate(e.target.value)}
                className="mt-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 dark:border-slate-700 dark:bg-slate-900"
              />
            </label>
            <label className="block flex-1 min-w-[180px]">
              <span className="block text-[11px] font-medium">Reason</span>
              <input
                type="text"
                placeholder="e.g. Stock Opname / Public Holiday"
                value={closureReason}
                onChange={(e) => setClosureReason(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1 dark:border-slate-700 dark:bg-slate-900"
              />
            </label>
            <label className="block">
              <span className="block text-[11px] font-medium">Scope</span>
              <select
                value={closureWhId}
                onChange={(e) => setClosureWhId(e.target.value)}
                className="mt-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 dark:border-slate-700 dark:bg-slate-900"
              >
                <option value="">All Warehouses / Global</option>
                {(warehousesQuery.data ?? []).map((w) => (
                  <option key={w.warehouse_id} value={String(w.warehouse_id)}>
                    {w.code} — {w.name}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              disabled={!closureDate || !closureReason.trim()}
              onClick={handleAddClosure}
              className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white disabled:opacity-40"
            >
              <Plus className="h-3.5 w-3.5" /> Add Closure
            </button>
          </div>
        )}

        <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
          <table className="min-w-full divide-y divide-slate-200 text-left dark:divide-slate-800">
            <thead className="bg-slate-50 dark:bg-slate-800/60">
              <tr>
                <th className="px-3 py-2">Date</th>
                <th className="px-3 py-2">Reason</th>
                <th className="px-3 py-2">Scope</th>
                <th className="px-3 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(closuresQuery.data ?? []).map((c) => (
                <tr key={c.id}>
                  <td className="px-3 py-2 font-mono">{c.closure_date}</td>
                  <td className="px-3 py-2">{c.reason}</td>
                  <td className="px-3 py-2">{c.warehouse_name ?? "All Warehouses"}</td>
                  <td className="px-3 py-2 text-right">
                    {canWrite && (
                      <button
                        type="button"
                        onClick={async () => {
                          await deleteClosure(c.id);
                          queryClient.invalidateQueries({ queryKey: ["data-health-closures"] });
                          queryClient.invalidateQueries({ queryKey: ["data-health-summary"] });
                        }}
                        className="rounded border border-red-300 px-2 py-1 text-red-600 dark:border-red-900"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {(closuresQuery.data ?? []).length === 0 && (
                <tr>
                  <td colSpan={4} className="px-3 py-4 text-center text-slate-400">
                    No store closures recorded.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Draft Activation Modal */}
      {draftModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold">Complete &amp; Activate Draft SKU: {draftModal.sku_code}</h3>
            <div className="mt-3 grid grid-cols-2 gap-2.5">
              <label className="col-span-2 block">
                <span className="block font-medium">Product Name</span>
                <input
                  value={dName}
                  onChange={(e) => setDName(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </label>
              <label className="col-span-2 block">
                <span className="block font-medium">Category</span>
                <input
                  value={dCategory}
                  onChange={(e) => setDCategory(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </label>
              <label className="block">
                <span className="block font-medium">Unit Cost</span>
                <input
                  type="number"
                  step="0.01"
                  value={dCost}
                  onChange={(e) => setDCost(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </label>
              <label className="block">
                <span className="block font-medium">Selling Price</span>
                <input
                  type="number"
                  step="0.01"
                  value={dPrice}
                  onChange={(e) => setDPrice(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </label>
              <label className="block">
                <span className="block font-medium">Lead Time (days)</span>
                <input
                  type="number"
                  min={1}
                  max={45}
                  value={dLt}
                  onChange={(e) => setDLt(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </label>
              <label className="block">
                <span className="block font-medium">Current Stock</span>
                <input
                  type="number"
                  min={0}
                  value={dStock}
                  onChange={(e) => setDStock(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </label>
            </div>
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setDraftModal(null)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleActivateDraft}
                className="rounded-lg bg-emerald-600 px-3 py-1.5 font-medium text-white"
              >
                Activate SKU
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
