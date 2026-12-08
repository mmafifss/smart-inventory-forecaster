import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Edit2, Plus, Trash2 } from "lucide-react";
import {
  createPromoEvent,
  deletePromoEvent,
  fetchPromoEvents,
  updatePromoEvent,
} from "../../api/client";
import { useI18n } from "../../i18n";
import type { CategoryOut, ProductItem, PromoEventOut } from "../../types/api";
import { CardSkeleton } from "../Skeleton";

interface Props {
  canWrite: boolean;
  categories: CategoryOut[];
  products: ProductItem[];
  onError: (msg: string | null) => void;
  onInfo: (msg: string | null) => void;
}

export function PromoCalendarTab({ canWrite, categories, products, onError, onInfo }: Props) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<PromoEventOut | null>(null);
  const [evName, setEvName] = useState("");
  const [evType, setEvType] = useState<"PROMO" | "HOLIDAY">("PROMO");
  const [evScope, setEvScope] = useState<"ALL" | "CATEGORY" | "PRODUCT">("ALL");
  const [evCatId, setEvCatId] = useState("");
  const [evProdId, setEvProdId] = useState("");
  const [evStart, setEvStart] = useState("2026-12-20");
  const [evEnd, setEvEnd] = useState("2026-12-31");
  const [evUplift, setEvUplift] = useState("25");

  const promosQuery = useQuery({
    queryKey: ["promo-events"],
    queryFn: () => fetchPromoEvents(true),
  });

  const openNew = () => {
    setEditing(null);
    setEvName("");
    setEvType("PROMO");
    setEvScope("ALL");
    setEvCatId("");
    setEvProdId("");
    setEvStart("2026-12-20");
    setEvEnd("2026-12-31");
    setEvUplift("25");
    setModalOpen(true);
  };

  const openEdit = (ev: PromoEventOut) => {
    setEditing(ev);
    setEvName(ev.name);
    setEvType(ev.event_type);
    setEvScope(ev.scope_type);
    setEvCatId(ev.category_id ? String(ev.category_id) : "");
    setEvProdId(ev.product_id ? String(ev.product_id) : "");
    setEvStart(ev.start_date);
    setEvEnd(ev.end_date);
    setEvUplift(String(ev.uplift_pct));
    setModalOpen(true);
  };

  const save = async () => {
    onError(null);
    try {
      const payload = {
        name: evName,
        event_type: evType,
        scope_type: evScope,
        category_id: evScope === "CATEGORY" && evCatId ? Number(evCatId) : null,
        product_id: evScope === "PRODUCT" && evProdId ? Number(evProdId) : null,
        start_date: evStart,
        end_date: evEnd,
        uplift_pct: Number(evUplift) || 0,
      };
      if (editing) await updatePromoEvent(editing.event_id, payload);
      else await createPromoEvent(payload);
      setModalOpen(false);
      onInfo("Promo event saved. Re-run pipeline to apply forecast uplift.");
      queryClient.invalidateQueries({ queryKey: ["promo-events"] });
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Failed to save promo event");
    }
  };

  const deactivate = async (ev: PromoEventOut) => {
    onError(null);
    try {
      await deletePromoEvent(ev.event_id);
      queryClient.invalidateQueries({ queryKey: ["promo-events"] });
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Failed to deactivate promo event");
    }
  };

  return (
    <div className="mt-4 space-y-3">
      <div className="flex justify-end">
        <button
          type="button"
          disabled={!canWrite}
          onClick={openNew}
          className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          <Plus className="h-3.5 w-3.5" />
          {t("promo.addEvent")}
        </button>
      </div>
      {promosQuery.isLoading ? (
        <CardSkeleton className="h-48" />
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
            <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
              <tr>
                <th className="px-3 py-2">Event</th>
                <th className="px-3 py-2">Type</th>
                <th className="px-3 py-2">Scope</th>
                <th className="px-3 py-2">Dates</th>
                <th className="px-3 py-2 text-right">Uplift %</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(promosQuery.data ?? []).map((ev) => (
                <tr key={ev.event_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                  <td className="px-3 py-2 font-medium">{ev.name}</td>
                  <td className="px-3 py-2">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        ev.event_type === "PROMO"
                          ? "bg-indigo-100 text-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300"
                          : "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                      }`}
                    >
                      {ev.event_type}
                    </span>
                  </td>
                  <td className="px-3 py-2">
                    {ev.scope_type}
                    {ev.category_name ? ` · ${ev.category_name}` : ""}
                    {ev.sku_code ? ` · ${ev.sku_code}` : ""}
                  </td>
                  <td className="px-3 py-2 font-mono">
                    {ev.start_date} → {ev.end_date}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums font-semibold">
                    {ev.uplift_pct >= 0 ? `+${ev.uplift_pct}%` : `${ev.uplift_pct}%`}
                  </td>
                  <td className="px-3 py-2">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        ev.is_active
                          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                          : "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                      }`}
                    >
                      {ev.is_active ? "ACTIVE" : "INACTIVE"}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right">
                    <div className="inline-flex gap-1.5">
                      <button
                        type="button"
                        disabled={!canWrite}
                        onClick={() => openEdit(ev)}
                        className="rounded border border-slate-300 p-1 hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
                      >
                        <Edit2 className="h-3 w-3" />
                      </button>
                      {ev.is_active && (
                        <button
                          type="button"
                          disabled={!canWrite}
                          onClick={() => deactivate(ev)}
                          className="rounded border border-red-200 p-1 text-red-600 hover:bg-red-50 disabled:opacity-40 dark:border-red-900 dark:hover:bg-red-950/40"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold">{editing ? "Edit Event" : "New Promo / Holiday"}</h3>
            <div className="mt-3 space-y-3 text-xs">
              <div>
                <label className="block font-medium">Name</label>
                <input
                  value={evName}
                  onChange={(e) => setEvName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium">Type</label>
                  <select
                    value={evType}
                    onChange={(e) => setEvType(e.target.value as "PROMO" | "HOLIDAY")}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="PROMO">PROMO</option>
                    <option value="HOLIDAY">HOLIDAY</option>
                  </select>
                </div>
                <div>
                  <label className="block font-medium">Scope</label>
                  <select
                    value={evScope}
                    onChange={(e) => setEvScope(e.target.value as "ALL" | "CATEGORY" | "PRODUCT")}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="ALL">ALL</option>
                    <option value="CATEGORY">CATEGORY</option>
                    <option value="PRODUCT">PRODUCT</option>
                  </select>
                </div>
              </div>
              {evScope === "CATEGORY" && (
                <div>
                  <label className="block font-medium">Category</label>
                  <select
                    value={evCatId}
                    onChange={(e) => setEvCatId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="">Select category...</option>
                    {categories.map((c) => (
                      <option key={c.category_id} value={String(c.category_id)}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}
              {evScope === "PRODUCT" && (
                <div>
                  <label className="block font-medium">Product SKU</label>
                  <select
                    value={evProdId}
                    onChange={(e) => setEvProdId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="">Select SKU...</option>
                    {products.map((p) => (
                      <option key={p.product_id} value={String(p.product_id)}>
                        {p.sku_code} — {p.product_name}
                      </option>
                    ))}
                  </select>
                </div>
              )}
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium">Start Date</label>
                  <input
                    type="date"
                    value={evStart}
                    onChange={(e) => setEvStart(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  />
                </div>
                <div>
                  <label className="block font-medium">End Date</label>
                  <input
                    type="date"
                    value={evEnd}
                    onChange={(e) => setEvEnd(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  />
                </div>
              </div>
              <div>
                <label className="block font-medium">Uplift % (-50 to 300)</label>
                <input
                  type="number"
                  min={-50}
                  max={300}
                  step={5}
                  value={evUplift}
                  onChange={(e) => setEvUplift(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
            </div>
            <div className="mt-4 flex justify-end gap-2 text-xs">
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                onClick={save}
                className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white"
              >
                {t("common.save")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
