import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRightLeft, CheckCircle2, PackageCheck, Plus, Send, XCircle } from "lucide-react";
import {
  cancelTransfer,
  completeTransfer,
  consumeBatch,
  createBatch,
  createTransfer,
  dispatchTransfer,
  fetchBatches,
  fetchBatchesSummary,
  fetchProducts,
  fetchTransferRecommendations,
  fetchTransfers,
  fetchWarehouses,
} from "../api/client";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { formatCurrency } from "../lib/format";
import { CardSkeleton, ErrorBanner } from "../components/Skeleton";

interface Props {
  currencyCode?: string;
}

export function InventoryOpsPage({ currencyCode = "USD" }: Props) {
  const { t, locale } = useI18n();
  const { canWrite } = useAuth();
  const queryClient = useQueryClient();

  const [subTab, setSubTab] = useState<"transfers" | "batches">("transfers");
  const [statusFilter, setStatusFilter] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [newOpen, setNewOpen] = useState(false);
  const [prodId, setProdId] = useState("");
  const [fromWhId, setFromWhId] = useState("");
  const [toWhId, setToWhId] = useState("");
  const [qty, setQty] = useState("10");
  const [notes, setNotes] = useState("");

  // Batch modal state
  const [batchWhFilter, setBatchWhFilter] = useState("");
  const [batchModalOpen, setBatchModalOpen] = useState(false);
  const [bProdId, setBProdId] = useState("");
  const [bWhId, setBWhId] = useState("");
  const [bLot, setBLot] = useState("");
  const [bQty, setBQty] = useState("10");
  const [bExpiry, setBExpiry] = useState("2027-01-15");
  const [consumeTarget, setConsumeTarget] = useState<{ batch_id: number; lot_code: string; maxQty: number } | null>(null);
  const [consumeQty, setConsumeQty] = useState("1");

  const recsQuery = useQuery({
    queryKey: ["transfer-recommendations"],
    queryFn: fetchTransferRecommendations,
  });

  const transfersQuery = useQuery({
    queryKey: ["stock-transfers", statusFilter],
    queryFn: () => fetchTransfers(statusFilter || undefined),
  });

  const batchesSummaryQuery = useQuery({
    queryKey: ["batches-summary"],
    queryFn: fetchBatchesSummary,
    enabled: subTab === "batches",
  });

  const batchesQuery = useQuery({
    queryKey: ["batches-list", batchWhFilter],
    queryFn: () => fetchBatches(batchWhFilter ? Number(batchWhFilter) : undefined),
    enabled: subTab === "batches",
  });

  const whQuery = useQuery({
    queryKey: ["master-warehouses"],
    queryFn: () => fetchWarehouses(false),
  });

  const prodsQuery = useQuery({
    queryKey: ["all-products-selector"],
    queryFn: () => fetchProducts({ page: 1, page_size: 200 }),
  });

  function invalidateAll() {
    queryClient.invalidateQueries({ queryKey: ["transfer-recommendations"] });
    queryClient.invalidateQueries({ queryKey: ["stock-transfers"] });
    queryClient.invalidateQueries({ queryKey: ["master-warehouses"] });
    queryClient.invalidateQueries({ queryKey: ["products-table"] });
    queryClient.invalidateQueries({ queryKey: ["batches-list"] });
    queryClient.invalidateQueries({ queryKey: ["batches-summary"] });
  }

  async function handleCreateBatch() {
    setErrorMsg(null);
    try {
      await createBatch({
        product_id: Number(bProdId),
        warehouse_id: Number(bWhId),
        lot_code: bLot.trim(),
        quantity: Math.max(1, Number(bQty) || 1),
        expiry_date: bExpiry,
      });
      setBatchModalOpen(false);
      invalidateAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to register batch");
    }
  }

  async function handleConfirmConsume() {
    if (!consumeTarget) return;
    const n = Math.max(1, Math.min(consumeTarget.maxQty, Number(consumeQty) || 0));
    setErrorMsg(null);
    try {
      await consumeBatch(consumeTarget.batch_id, n);
      setConsumeTarget(null);
      invalidateAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to consume batch");
    }
  }

  async function handleQuickRequest(rec: {
    product_id: number;
    from_warehouse_id: number;
    to_warehouse_id: number;
    recommended_qty: number;
  }) {
    setErrorMsg(null);
    try {
      await createTransfer({
        product_id: rec.product_id,
        from_warehouse_id: rec.from_warehouse_id,
        to_warehouse_id: rec.to_warehouse_id,
        quantity: rec.recommended_qty,
        notes: "Auto rebalancing recommendation",
      });
      invalidateAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to request transfer");
    }
  }

  async function handleManualCreate() {
    setErrorMsg(null);
    try {
      await createTransfer({
        product_id: Number(prodId),
        from_warehouse_id: Number(fromWhId),
        to_warehouse_id: Number(toWhId),
        quantity: Math.max(1, Number(qty) || 1),
        notes: notes || null,
      });
      setNewOpen(false);
      invalidateAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to create transfer");
    }
  }

  async function handleAction(fn: (id: number) => Promise<unknown>, id: number) {
    setErrorMsg(null);
    try {
      await fn(id);
      invalidateAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Transfer action failed");
    }
  }

  return (
    <div className="space-y-6">
      {errorMsg && <ErrorBanner message={errorMsg} />}

      <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs dark:border-slate-700 dark:bg-slate-800">
        {(
          [
            ["transfers", t("transfers.title")],
            ["batches", t("batches.title")],
          ] as const
        ).map(([k, lbl]) => (
          <button
            key={k}
            type="button"
            onClick={() => setSubTab(k)}
            className={`rounded-md px-3 py-1.5 font-medium ${
              subTab === k
                ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100"
                : "text-slate-600 hover:text-slate-900 dark:text-slate-400"
            }`}
          >
            {lbl}
          </button>
        ))}
      </div>

      {subTab === "batches" ? (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-xs text-slate-500 dark:text-slate-400">Expired Batches</div>
              <div className="mt-1 text-2xl font-bold text-red-600 dark:text-red-400">
                {batchesSummaryQuery.data?.expired_batches ?? 0}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-xs text-slate-500 dark:text-slate-400">Expiring Soon</div>
              <div className="mt-1 text-2xl font-bold text-amber-600 dark:text-amber-400">
                {batchesSummaryQuery.data?.expiring_soon_batches ?? 0}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-xs text-slate-500 dark:text-slate-400">{t("batches.riskCapital")}</div>
              <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
                {formatCurrency(batchesSummaryQuery.data?.capital_at_expiry_risk ?? 0, currencyCode, locale)}
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <PackageCheck className="h-4 w-4 text-amber-600 dark:text-amber-400" />
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  {t("batches.title")}
                </h2>
              </div>
              <div className="flex items-center gap-2">
                <select
                  value={batchWhFilter}
                  onChange={(e) => setBatchWhFilter(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                >
                  <option value="">All Warehouses</option>
                  {(whQuery.data ?? []).map((w) => (
                    <option key={w.warehouse_id} value={String(w.warehouse_id)}>
                      {w.name}
                    </option>
                  ))}
                </select>
                {canWrite && (
                  <button
                    type="button"
                    onClick={() => setBatchModalOpen(true)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    {t("batches.register")}
                  </button>
                )}
              </div>
            </div>

            {batchesQuery.isLoading ? (
              <div className="mt-3">
                <CardSkeleton className="h-48" />
              </div>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
                  <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                    <tr>
                      <th className="px-3 py-2">Lot Code</th>
                      <th className="px-3 py-2">SKU</th>
                      <th className="px-3 py-2">Warehouse</th>
                      <th className="px-3 py-2 text-right">Qty</th>
                      <th className="px-3 py-2">Expiry Date</th>
                      <th className="px-3 py-2 text-right">Days Left</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2 text-right">Value</th>
                      <th className="px-3 py-2 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {(batchesQuery.data ?? []).map((b) => (
                      <tr key={b.batch_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                        <td className="px-3 py-2 font-mono font-semibold">{b.lot_code}</td>
                        <td className="px-3 py-2">
                          <span className="font-mono font-semibold">{b.sku_code}</span>{" "}
                          <span className="text-slate-500 dark:text-slate-400">{b.product_name}</span>
                        </td>
                        <td className="px-3 py-2">{b.warehouse_name}</td>
                        <td className="px-3 py-2 text-right tabular-nums">{b.quantity}</td>
                        <td className="px-3 py-2 font-mono">{b.expiry_date}</td>
                        <td className="px-3 py-2 text-right tabular-nums">{b.days_to_expiry}d</td>
                        <td className="px-3 py-2">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              b.expiry_status === "EXPIRED"
                                ? "bg-red-100 text-red-800 dark:bg-red-950/60 dark:text-red-300"
                                : b.expiry_status === "EXPIRING_SOON"
                                ? "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                                : "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                            }`}
                          >
                            {b.expiry_status}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {formatCurrency(b.capital_value, currencyCode, locale)}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {canWrite && (
                            <button
                              type="button"
                              onClick={() => {
                                setConsumeTarget({ batch_id: b.batch_id, lot_code: b.lot_code, maxQty: b.quantity });
                                setConsumeQty("1");
                              }}
                              className="rounded border border-slate-300 px-2 py-1 text-[11px] hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                            >
                              {t("batches.consume")}
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      ) : (
        <>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ArrowRightLeft className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {t("transfers.recommendations")}
            </h2>
          </div>
          {canWrite && (
            <button
              type="button"
              onClick={() => setNewOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
            >
              <Plus className="h-3.5 w-3.5" />
              {t("transfers.newTransfer")}
            </button>
          )}
        </div>

        {recsQuery.isLoading ? (
          <div className="mt-3">
            <CardSkeleton className="h-32" />
          </div>
        ) : (recsQuery.data ?? []).length === 0 ? (
          <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">
            All warehouses are balanced — no immediate transfer recommendations.
          </p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
              <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                <tr>
                  <th className="px-3 py-2">SKU</th>
                  <th className="px-3 py-2">From</th>
                  <th className="px-3 py-2">To</th>
                  <th className="px-3 py-2 text-right">Qty</th>
                  <th className="px-3 py-2 text-right">Est. PO Savings</th>
                  <th className="px-3 py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(recsQuery.data ?? []).slice(0, 10).map((r, i) => (
                  <tr key={`${r.product_id}-${r.from_warehouse_id}-${r.to_warehouse_id}-${i}`}>
                    <td className="px-3 py-2">
                      <span className="font-mono font-semibold">{r.sku_code}</span>{" "}
                      <span className="text-slate-500 dark:text-slate-400">{r.product_name}</span>
                    </td>
                    <td className="px-3 py-2">
                      {r.from_warehouse_name} ({r.donor_stock})
                    </td>
                    <td className="px-3 py-2">
                      {r.to_warehouse_name} ({r.receiver_stock})
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums font-semibold">
                      {r.recommended_qty}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-emerald-700 dark:text-emerald-400">
                      {formatCurrency(r.estimated_po_savings, currencyCode, locale)}
                    </td>
                    <td className="px-3 py-2 text-right">
                      {canWrite && (
                        <button
                          type="button"
                          onClick={() => handleQuickRequest(r)}
                          className="rounded bg-indigo-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-indigo-700"
                        >
                          {t("transfers.requestTransfer")}
                        </button>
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
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            {t("transfers.title")}
          </h2>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
          >
            <option value="">All Statuses</option>
            <option value="REQUESTED">REQUESTED</option>
            <option value="IN_TRANSIT">IN_TRANSIT</option>
            <option value="COMPLETED">COMPLETED</option>
            <option value="CANCELLED">CANCELLED</option>
          </select>
        </div>

        {transfersQuery.isLoading ? (
          <div className="mt-3">
            <CardSkeleton className="h-40" />
          </div>
        ) : (transfersQuery.data?.items ?? []).length === 0 ? (
          <p className="mt-4 text-xs text-slate-500 dark:text-slate-400">No stock transfers found.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
              <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                <tr>
                  <th className="px-3 py-2">#</th>
                  <th className="px-3 py-2">SKU</th>
                  <th className="px-3 py-2">Route</th>
                  <th className="px-3 py-2 text-right">Qty</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(transfersQuery.data?.items ?? []).map((tr) => (
                  <tr key={tr.transfer_id}>
                    <td className="px-3 py-2 font-mono font-semibold">#{tr.transfer_id}</td>
                    <td className="px-3 py-2">
                      <span className="font-mono font-semibold">{tr.sku_code}</span>{" "}
                      <span className="text-slate-500 dark:text-slate-400">{tr.product_name}</span>
                    </td>
                    <td className="px-3 py-2">
                      {tr.from_warehouse_name} → {tr.to_warehouse_name}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">{tr.quantity}</td>
                    <td className="px-3 py-2">
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold dark:bg-slate-800">
                        {tr.status}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right">
                      {canWrite && (tr.status === "REQUESTED" || tr.status === "IN_TRANSIT") && (
                        <div className="inline-flex gap-1.5">
                          {tr.status === "REQUESTED" && (
                            <button
                              type="button"
                              onClick={() => handleAction(dispatchTransfer, tr.transfer_id)}
                              className="inline-flex items-center gap-1 rounded bg-blue-600 px-2 py-1 text-[11px] font-medium text-white hover:bg-blue-700"
                            >
                              <Send className="h-3 w-3" /> Dispatch
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => handleAction(completeTransfer, tr.transfer_id)}
                            className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2 py-1 text-[11px] font-medium text-white hover:bg-emerald-700"
                          >
                            <CheckCircle2 className="h-3 w-3" /> Complete
                          </button>
                          <button
                            type="button"
                            onClick={() => handleAction(cancelTransfer, tr.transfer_id)}
                            className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-[11px] dark:border-slate-700"
                          >
                            <XCircle className="h-3 w-3" /> Cancel
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {newOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold">{t("transfers.newTransfer")}</h3>
            <div className="mt-3 space-y-3 text-xs">
              <div>
                <label className="block font-medium">Product SKU</label>
                <select
                  value={prodId}
                  onChange={(e) => setProdId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                >
                  <option value="">Select SKU...</option>
                  {(prodsQuery.data?.items ?? []).map((p) => (
                    <option key={p.product_id} value={String(p.product_id)}>
                      {p.sku_code} — {p.product_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium">From Warehouse</label>
                  <select
                    value={fromWhId}
                    onChange={(e) => setFromWhId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="">Select...</option>
                    {(whQuery.data ?? []).map((w) => (
                      <option key={w.warehouse_id} value={String(w.warehouse_id)}>
                        {w.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-medium">To Warehouse</label>
                  <select
                    value={toWhId}
                    onChange={(e) => setToWhId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="">Select...</option>
                    {(whQuery.data ?? []).map((w) => (
                      <option key={w.warehouse_id} value={String(w.warehouse_id)}>
                        {w.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div>
                <label className="block font-medium">Quantity</label>
                <input
                  type="number"
                  min={1}
                  value={qty}
                  onChange={(e) => setQty(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Notes</label>
                <input
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
            </div>
            <div className="mt-4 flex justify-end gap-2 text-xs">
              <button
                type="button"
                onClick={() => setNewOpen(false)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                disabled={!prodId || !fromWhId || !toWhId}
                onClick={handleManualCreate}
                className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white disabled:opacity-50"
              >
                {t("common.save")}
              </button>
            </div>
          </div>
        </div>
      )}
        </>
      )}

      {batchModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold">{t("batches.register")}</h3>
            <div className="mt-3 space-y-3 text-xs">
              <div>
                <label className="block font-medium">Product SKU</label>
                <select
                  value={bProdId}
                  onChange={(e) => setBProdId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                >
                  <option value="">Select SKU...</option>
                  {(prodsQuery.data?.items ?? []).map((p) => (
                    <option key={p.product_id} value={String(p.product_id)}>
                      {p.sku_code} — {p.product_name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium">Warehouse</label>
                <select
                  value={bWhId}
                  onChange={(e) => setBWhId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                >
                  <option value="">Select Warehouse...</option>
                  {(whQuery.data ?? []).map((w) => (
                    <option key={w.warehouse_id} value={String(w.warehouse_id)}>
                      {w.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium">Lot Code</label>
                  <input
                    value={bLot}
                    onChange={(e) => setBLot(e.target.value)}
                    placeholder="LOT-2027-01"
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  />
                </div>
                <div>
                  <label className="block font-medium">Quantity</label>
                  <input
                    type="number"
                    min={1}
                    value={bQty}
                    onChange={(e) => setBQty(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  />
                </div>
              </div>
              <div>
                <label className="block font-medium">Expiry Date</label>
                <input
                  type="date"
                  value={bExpiry}
                  onChange={(e) => setBExpiry(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
            </div>
            <div className="mt-4 flex justify-end gap-2 text-xs">
              <button
                type="button"
                onClick={() => setBatchModalOpen(false)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                disabled={!bProdId || !bWhId || !bLot.trim()}
                onClick={handleCreateBatch}
                className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white disabled:opacity-50"
              >
                {t("common.save")}
              </button>
            </div>
          </div>
        </div>
      )}

      {consumeTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-sm rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              {t("batches.consumeTitle")} ({consumeTarget.lot_code})
            </h3>
            <div className="mt-3 text-xs">
              <label className="block font-medium text-slate-700 dark:text-slate-300">
                {t("batches.consumeQty")} (max {consumeTarget.maxQty})
              </label>
              <input
                type="number"
                min={1}
                max={consumeTarget.maxQty}
                value={consumeQty}
                onChange={(e) => setConsumeQty(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>
            <div className="mt-4 flex justify-end gap-2 text-xs">
              <button
                type="button"
                onClick={() => setConsumeTarget(null)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                onClick={handleConfirmConsume}
                className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-700"
              >
                {t("batches.consume")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
