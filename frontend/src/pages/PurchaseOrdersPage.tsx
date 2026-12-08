import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Play, Plus, RefreshCw, XCircle } from "lucide-react";
import {
  approvePurchaseOrder,
  cancelPurchaseOrder,
  createPurchaseOrders,
  fetchProducts,
  fetchProductSourcing,
  fetchPurchaseOrders,
  fetchSuppliers,
  fetchWarehouses,
  receivePurchaseOrder,
  rejectPurchaseOrder,
} from "../api/client";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { formatCurrency } from "../lib/format";
import type { PurchaseOrderOut } from "../types/api";
import { CardSkeleton, ErrorBanner } from "../components/Skeleton";

interface Props {
  currencyCode?: string;
  onRunPipeline: () => void;
  isPipelineRunning: boolean;
}

export function PurchaseOrdersPage({ currencyCode = "USD", onRunPipeline, isPipelineRunning }: Props) {
  const { t, locale } = useI18n();
  const { canWrite, isAdmin } = useAuth();
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [supplierFilter, setSupplierFilter] = useState("");
  const [page, setPage] = useState(1);
  const [receiveTarget, setReceiveTarget] = useState<PurchaseOrderOut | null>(null);
  const [recvQty, setRecvQty] = useState("");
  const [recvDate, setRecvDate] = useState("");
  const [recvLotCode, setRecvLotCode] = useState("");
  const [recvExpiryDate, setRecvExpiryDate] = useState("");
  const [actionBusy, setActionBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [analyticsStale, setAnalyticsStale] = useState(false);

  // Reject PO modal state
  const [rejectTarget, setRejectTarget] = useState<PurchaseOrderOut | null>(null);
  const [rejectReason, setRejectReason] = useState("");

  // Manual Create PO modal state
  const [newPoOpen, setNewPoOpen] = useState(false);
  const [newPoProdId, setNewPoProdId] = useState<string>("");
  const [newPoSupId, setNewPoSupId] = useState<string>("");
  const [newPoWhId, setNewPoWhId] = useState<string>("");
  const [newPoQty, setNewPoQty] = useState<string>("10");

  const prodsQuery = useQuery({
    queryKey: ["all-products-selector"],
    queryFn: () => fetchProducts({ page: 1, page_size: 200 }),
    enabled: newPoOpen,
  });

  const whQuery = useQuery({
    queryKey: ["master-warehouses"],
    queryFn: () => fetchWarehouses(false),
    enabled: newPoOpen,
  });

  const sourcingQuery = useQuery({
    queryKey: ["product-sourcing", Number(newPoProdId)],
    queryFn: () => fetchProductSourcing(Number(newPoProdId)),
    enabled: newPoOpen && Number(newPoProdId) > 0,
  });

  const suppliersQuery = useQuery({
    queryKey: ["master-suppliers-filter"],
    queryFn: () => fetchSuppliers(false),
  });

  const poQuery = useQuery({
    queryKey: ["purchase-orders", statusFilter, supplierFilter, page],
    queryFn: () =>
      fetchPurchaseOrders({
        status: statusFilter || undefined,
        supplier_id: supplierFilter ? Number(supplierFilter) : undefined,
        page,
        page_size: 15,
      }),
  });

  const openReceiveModal = (po: PurchaseOrderOut) => {
    setReceiveTarget(po);
    setRecvQty(String(po.quantity_ordered));
    setRecvDate("");
    setRecvLotCode("");
    setRecvExpiryDate("");
    setActionError(null);
  };

  const handleReceive = async () => {
    if (!receiveTarget) return;
    setActionBusy(true);
    setActionError(null);
    try {
      const res = await receivePurchaseOrder(receiveTarget.po_id, {
        quantity_received: Math.max(0, Number(recvQty) || 0),
        received_date: recvDate ? recvDate : null,
        lot_code: recvLotCode.trim() ? recvLotCode.trim() : null,
        expiry_date: recvExpiryDate ? recvExpiryDate : null,
      });
      setReceiveTarget(null);
      if (res.analytics_stale) setAnalyticsStale(true);
      queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to receive PO");
    } finally {
      setActionBusy(false);
    }
  };

  const handleCancel = async (poId: number) => {
    setActionError(null);
    try {
      await cancelPurchaseOrder(poId);
      queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to cancel PO");
    }
  };

  const handleApprove = async (poId: number) => {
    setActionError(null);
    try {
      await approvePurchaseOrder(poId);
      queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to approve PO");
    }
  };

  const handleConfirmReject = async () => {
    if (!rejectTarget) return;
    setActionError(null);
    try {
      await rejectPurchaseOrder(rejectTarget.po_id, rejectReason.trim() || undefined);
      setRejectTarget(null);
      setRejectReason("");
      queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to reject PO");
    }
  };

  const handleCreateManualPo = async () => {
    if (!newPoProdId) return;
    setActionBusy(true);
    setActionError(null);
    try {
      await createPurchaseOrders([
        {
          product_id: Number(newPoProdId),
          quantity: Math.max(1, Number(newPoQty) || 1),
          warehouse_id: newPoWhId ? Number(newPoWhId) : null,
          supplier_id: newPoSupId ? Number(newPoSupId) : null,
        },
      ]);
      setNewPoOpen(false);
      queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to create PO");
    } finally {
      setActionBusy(false);
    }
  };

  const totalPages = poQuery.data
    ? Math.max(1, Math.ceil(poQuery.data.total / poQuery.data.page_size))
    : 1;

  return (
    <div className="space-y-4">
      {analyticsStale && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          <span>{t("po.staleHint")}</span>
          <button
            type="button"
            disabled={isPipelineRunning}
            onClick={() => {
              onRunPipeline();
              setAnalyticsStale(false);
            }}
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 font-medium text-white hover:bg-amber-700 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {isPipelineRunning ? t("table.pipelineRunning") : t("table.rerunPipeline")}
          </button>
        </div>
      )}

      {actionError && <ErrorBanner message={actionError} />}

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">{t("po.title")}</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {t("po.subtitle")}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              aria-label="Filter PO status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            >
              <option value="">{t("table.allStatuses")}</option>
              <option value="PENDING_APPROVAL">PENDING_APPROVAL</option>
              <option value="OPEN">OPEN</option>
              <option value="RECEIVED">RECEIVED</option>
              <option value="CANCELLED">CANCELLED</option>
              <option value="REJECTED">REJECTED</option>
            </select>
            <select
              aria-label="Filter by supplier"
              value={supplierFilter}
              onChange={(e) => {
                setSupplierFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            >
              <option value="">{t("suppliers.allSuppliers")}</option>
              {(suppliersQuery.data ?? []).map((s) => (
                <option key={s.supplier_id} value={s.supplier_id}>
                  {s.supplier_name}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => poQuery.refetch()}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              {t("po.refresh")}
            </button>
            {canWrite && (
              <button
                type="button"
                onClick={() => {
                  setNewPoProdId("");
                  setNewPoSupId("");
                  setNewPoWhId("");
                  setNewPoQty("10");
                  setNewPoOpen(true);
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
              >
                <Plus className="h-3.5 w-3.5" />
                {t("po.newPo")}
              </button>
            )}
          </div>
        </div>

        {poQuery.isLoading ? (
          <div className="mt-4">
            <CardSkeleton className="h-64" />
          </div>
        ) : poQuery.isError || !poQuery.data ? (
          <div className="mt-4">
            <ErrorBanner message="Failed to load purchase orders." onRetry={() => poQuery.refetch()} />
          </div>
        ) : poQuery.data.items.length === 0 ? (
          <div className="mt-6 rounded-lg border border-dashed border-slate-200 py-10 text-center text-sm text-slate-500 dark:border-slate-700 dark:text-slate-400">
            No purchase orders found.
          </div>
        ) : (
          <>
            <div className="mt-4 overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
                <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                  <tr>
                    <th className="px-3 py-2.5 font-semibold">PO #</th>
                    <th className="px-3 py-2.5 font-semibold">SKU</th>
                    <th className="px-3 py-2.5 font-semibold">Status</th>
                    <th className="px-3 py-2.5 font-semibold">Ordered</th>
                    <th className="px-3 py-2.5 font-semibold">Expected</th>
                    <th className="px-3 py-2.5 font-semibold">Received</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Qty</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Total Cost</th>
                    <th className="px-3 py-2.5 font-semibold text-right">LT</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {poQuery.data.items.map((po) => (
                    <tr key={po.po_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                      <td className="px-3 py-2.5 font-mono font-semibold">#{po.po_id}</td>
                      <td className="px-3 py-2.5">
                        <div className="font-mono font-semibold text-slate-900 dark:text-slate-100">
                          {po.sku_code}
                        </div>
                        <div className="max-w-[180px] truncate text-[11px] text-slate-500 dark:text-slate-400">
                          {po.product_name}
                          {po.supplier_name ? ` · ${po.supplier_name}` : ""}
                          {po.warehouse_name ? ` · ${po.warehouse_name}` : ""}
                        </div>
                      </td>
                      <td className="px-3 py-2.5">
                        <span
                          className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                            po.status === "PENDING_APPROVAL"
                              ? "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                              : po.status === "OPEN"
                              ? "bg-blue-100 text-blue-800 dark:bg-blue-950/60 dark:text-blue-300"
                              : po.status === "RECEIVED"
                              ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                              : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                          }`}
                        >
                          {po.status}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 text-slate-600 dark:text-slate-400">{po.order_date}</td>
                      <td className="px-3 py-2.5 text-slate-600 dark:text-slate-400">{po.expected_date}</td>
                      <td className="px-3 py-2.5 text-slate-600 dark:text-slate-400">{po.received_date ?? "—"}</td>
                      <td className="px-3 py-2.5 text-right tabular-nums">{po.quantity_ordered}</td>
                      <td className="px-3 py-2.5 text-right tabular-nums">
                        {formatCurrency(po.quantity_ordered * po.unit_cost, currencyCode, locale)}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">
                        {po.actual_lead_time_days !== null ? `${po.actual_lead_time_days}d` : "—"}
                      </td>
                      <td className="px-3 py-2.5 text-right">
                        {po.status === "PENDING_APPROVAL" && isAdmin && (
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => handleApprove(po.po_id)}
                              className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2 py-1 text-[11px] font-medium text-white hover:bg-emerald-700"
                            >
                              <Check className="h-3 w-3" />
                              {t("po.approve")}
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setRejectTarget(po);
                                setRejectReason("");
                              }}
                              className="inline-flex items-center gap-1 rounded border border-red-300 px-2 py-1 text-[11px] font-medium text-red-700 hover:bg-red-50 dark:border-red-900 dark:text-red-300 dark:hover:bg-red-950/40"
                            >
                              <XCircle className="h-3 w-3" />
                              {t("po.reject")}
                            </button>
                          </div>
                        )}
                        {po.status === "OPEN" && canWrite && (
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => openReceiveModal(po)}
                              className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2 py-1 text-[11px] font-medium text-white hover:bg-emerald-700"
                            >
                              <Check className="h-3 w-3" />
                              {t("po.receive")}
                            </button>
                            <button
                              type="button"
                              onClick={() => handleCancel(po.po_id)}
                              className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                            >
                              <XCircle className="h-3 w-3" />
                              {t("po.cancel")}
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3 text-xs text-slate-600 dark:border-slate-800 dark:text-slate-400">
              <span>Total: {poQuery.data.total} POs</span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage(page - 1)}
                  className="rounded-md border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
                >
                  {t("table.previous")}
                </button>
                <span>
                  {poQuery.data.page} / {totalPages}
                </span>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage(page + 1)}
                  className="rounded-md border border-slate-300 px-2.5 py-1 disabled:opacity-40 dark:border-slate-700"
                >
                  {t("table.next")}
                </button>
              </div>
            </div>
          </>
        )}
      </div>

      {receiveTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              Receive PO #{receiveTarget.po_id} ({receiveTarget.sku_code})
            </h3>
            <div className="mt-3 space-y-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700 dark:text-slate-300">Quantity Received</label>
                <input
                  type="number"
                  min={0}
                  value={recvQty}
                  onChange={(e) => setRecvQty(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 dark:text-slate-300">
                  Received Date (optional, defaults to AS_OF_DATE + 1)
                </label>
                <input
                  type="date"
                  value={recvDate}
                  onChange={(e) => setRecvDate(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-slate-700 dark:text-slate-300">
                    Lot Code (optional)
                  </label>
                  <input
                    type="text"
                    placeholder="LOT-..."
                    value={recvLotCode}
                    onChange={(e) => setRecvLotCode(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                  />
                </div>
                <div>
                  <label className="block font-medium text-slate-700 dark:text-slate-300">
                    Expiry Date (optional)
                  </label>
                  <input
                    type="date"
                    value={recvExpiryDate}
                    onChange={(e) => setRecvExpiryDate(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                  />
                </div>
              </div>
            </div>
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setReceiveTarget(null)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 dark:border-slate-700 dark:text-slate-200"
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                disabled={actionBusy}
                onClick={handleReceive}
                className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                {actionBusy ? "Saving..." : "Confirm Receive"}
              </button>
            </div>
          </div>
        </div>
      )}

      {rejectTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-sm rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              {t("po.rejectTitle")} #{rejectTarget.po_id}
            </h3>
            <div className="mt-3 text-xs">
              <label className="block font-medium text-slate-700 dark:text-slate-300">
                {t("po.rejectReason")}
              </label>
              <input
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>
            <div className="mt-4 flex justify-end gap-2 text-xs">
              <button
                type="button"
                onClick={() => setRejectTarget(null)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                onClick={handleConfirmReject}
                className="rounded-lg bg-red-600 px-3 py-1.5 font-medium text-white hover:bg-red-700"
              >
                {t("po.reject")}
              </button>
            </div>
          </div>
        </div>
      )}

      {newPoOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              {t("po.newPo")}
            </h3>
            <div className="mt-3 space-y-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700 dark:text-slate-300">Product SKU</label>
                <select
                  value={newPoProdId}
                  onChange={(e) => {
                    setNewPoProdId(e.target.value);
                    setNewPoSupId("");
                  }}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                >
                  <option value="">Select SKU...</option>
                  {(prodsQuery.data?.items ?? []).map((p) => (
                    <option key={p.product_id} value={String(p.product_id)}>
                      {p.sku_code} — {p.product_name} (MOQ {p.min_order_qty}, mult {p.order_multiple})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700 dark:text-slate-300">Supplier</label>
                <select
                  value={newPoSupId}
                  onChange={(e) => setNewPoSupId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                >
                  <option value="">Default Product Supplier</option>
                  {(sourcingQuery.data?.offers ?? []).map((o) => (
                    <option key={o.supplier_id} value={String(o.supplier_id)}>
                      {o.supplier_name} ({formatCurrency(o.unit_cost, currencyCode, locale)} · LT {o.lead_time_days}d)
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-slate-700 dark:text-slate-300">
                    {t("po.targetWarehouse")}
                  </label>
                  <select
                    value={newPoWhId}
                    onChange={(e) => setNewPoWhId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="">Default</option>
                    {(whQuery.data ?? []).map((w) => (
                      <option key={w.warehouse_id} value={String(w.warehouse_id)}>
                        {w.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-medium text-slate-700 dark:text-slate-300">Quantity</label>
                  <input
                    type="number"
                    min={1}
                    value={newPoQty}
                    onChange={(e) => setNewPoQty(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  />
                </div>
              </div>
            </div>
            <div className="mt-4 flex justify-end gap-2 text-xs">
              <button
                type="button"
                onClick={() => setNewPoOpen(false)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                disabled={actionBusy || !newPoProdId}
                onClick={handleCreateManualPo}
                className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-700 disabled:opacity-50"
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
