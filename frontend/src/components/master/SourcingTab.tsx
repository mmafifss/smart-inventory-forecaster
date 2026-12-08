import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import {
  deleteSupplierProduct,
  fetchProductSourcing,
  upsertSupplierProduct,
} from "../../api/client";
import { useI18n } from "../../i18n";
import { formatCurrency } from "../../lib/format";
import type { ProductItem, SupplierOut } from "../../types/api";
import { CardSkeleton } from "../Skeleton";

interface Props {
  canWrite: boolean;
  currencyCode: string;
  products: ProductItem[];
  suppliers: SupplierOut[];
  onError: (msg: string | null) => void;
}

export function SourcingTab({ canWrite, currencyCode, products, suppliers, onError }: Props) {
  const { t, locale } = useI18n();
  const queryClient = useQueryClient();
  const [srcProdId, setSrcProdId] = useState<number>(products[0]?.product_id ?? 1);
  const [modalOpen, setModalOpen] = useState(false);
  const [supId, setSupId] = useState("");
  const [cost, setCost] = useState("15");
  const [lt, setLt] = useState("7");
  const [moq, setMoq] = useState("10");
  const [primary, setPrimary] = useState(false);
  const [tierMin, setTierMin] = useState("100");
  const [tierDisc, setTierDisc] = useState("5");

  const sourcingQuery = useQuery({
    queryKey: ["product-sourcing", srcProdId],
    queryFn: () => fetchProductSourcing(srcProdId),
    enabled: srcProdId > 0,
  });

  const saveOffer = async () => {
    onError(null);
    try {
      const tiers =
        Number(tierMin) > 0 && Number(tierDisc) > 0
          ? [{ min_qty: Number(tierMin), discount_pct: Number(tierDisc) }]
          : [];
      await upsertSupplierProduct({
        product_id: srcProdId,
        supplier_id: Number(supId),
        unit_cost: Number(cost) || 0,
        lead_time_days: Number(lt) || 7,
        min_order_qty: Number(moq) || 1,
        is_primary: primary,
        price_breaks: tiers,
      });
      setModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ["product-sourcing", srcProdId] });
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Failed to save supplier offer");
    }
  };

  return (
    <div className="mt-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <select
          value={srcProdId}
          onChange={(e) => setSrcProdId(Number(e.target.value))}
          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
        >
          {products.map((p) => (
            <option key={p.product_id} value={p.product_id}>
              {p.sku_code} — {p.product_name}
            </option>
          ))}
        </select>
        <button
          type="button"
          disabled={!canWrite}
          onClick={() => setModalOpen(true)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          <Plus className="h-3.5 w-3.5" />
          {t("sourcing.addOffer")}
        </button>
      </div>
      {sourcingQuery.isLoading ? (
        <CardSkeleton className="h-48" />
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
            <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
              <tr>
                <th className="px-3 py-2">Supplier</th>
                <th className="px-3 py-2 text-right">Base Cost</th>
                <th className="px-3 py-2 text-right">LT</th>
                <th className="px-3 py-2">Price Breaks</th>
                <th className="px-3 py-2 text-right">Optimal EOQ</th>
                <th className="px-3 py-2 text-right">Annual Cost</th>
                <th className="px-3 py-2 text-right">Savings</th>
                <th className="px-3 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(sourcingQuery.data?.offers ?? []).map((o) => {
                const isBest = sourcingQuery.data?.recommended_supplier_id === o.supplier_id;
                return (
                  <tr key={o.sp_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                    <td className="px-3 py-2 font-medium">
                      <span className="font-mono font-semibold">{o.supplier_code}</span> {o.supplier_name}
                      {isBest && (
                        <span className="ml-1.5 rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
                          BEST
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {formatCurrency(o.unit_cost, currencyCode, locale)}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">{o.lead_time_days}d</td>
                    <td className="px-3 py-2 font-mono text-[11px]">
                      {o.price_breaks.length > 0
                        ? o.price_breaks.map((tb) => `≥${tb.min_qty}: -${tb.discount_pct}%`).join(", ")
                        : "—"}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums font-semibold">
                      {o.eval.optimal_qty} ({o.eval.applied_discount_pct > 0 ? `-${o.eval.applied_discount_pct}%` : "base"})
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {formatCurrency(o.eval.total_annual_cost, currencyCode, locale)}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-emerald-700 dark:text-emerald-400">
                      {formatCurrency(o.eval.annual_savings, currencyCode, locale)}
                    </td>
                    <td className="px-3 py-2 text-right">
                      {canWrite && (
                        <button
                          type="button"
                          onClick={async () => {
                            await deleteSupplierProduct(o.sp_id);
                            queryClient.invalidateQueries({ queryKey: ["product-sourcing", srcProdId] });
                          }}
                          className="rounded border border-red-200 p-1 text-red-600 hover:bg-red-50 dark:border-red-900 dark:hover:bg-red-950/40"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold">{t("sourcing.addOffer")}</h3>
            <div className="mt-3 space-y-3 text-xs">
              <div>
                <label className="block font-medium">Supplier</label>
                <select
                  value={supId}
                  onChange={(e) => setSupId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                >
                  <option value="">Select supplier...</option>
                  {suppliers.filter((s) => s.is_active).map((s) => (
                    <option key={s.supplier_id} value={String(s.supplier_id)}>
                      {s.supplier_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block font-medium">Unit Cost</label>
                  <input type="number" step="0.01" value={cost} onChange={(e) => setCost(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
                </div>
                <div>
                  <label className="block font-medium">LT (d)</label>
                  <input type="number" min={1} max={45} value={lt} onChange={(e) => setLt(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
                </div>
                <div>
                  <label className="block font-medium">MOQ</label>
                  <input type="number" min={1} value={moq} onChange={(e) => setMoq(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block font-medium">Break Min Qty</label>
                  <input type="number" min={0} value={tierMin} onChange={(e) => setTierMin(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
                </div>
                <div>
                  <label className="block font-medium">Discount %</label>
                  <input type="number" min={0} max={50} step="0.5" value={tierDisc} onChange={(e) => setTierDisc(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
                </div>
              </div>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={primary} onChange={(e) => setPrimary(e.target.checked)} />
                Primary Supplier
              </label>
            </div>
            <div className="mt-4 flex justify-end gap-2 text-xs">
              <button type="button" onClick={() => setModalOpen(false)} className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700">
                {t("common.cancel")}
              </button>
              <button type="button" disabled={!supId} onClick={saveOffer} className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white disabled:opacity-50">
                {t("common.save")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
