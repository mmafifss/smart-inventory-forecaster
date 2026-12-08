import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Edit2, Plus, Trash2 } from "lucide-react";
import {
  createWarehouse,
  deleteWarehouse,
  fetchWarehouses,
  updateWarehouse,
} from "../../api/client";
import { useI18n } from "../../i18n";
import type { WarehouseOut } from "../../types/api";
import { CardSkeleton } from "../Skeleton";

interface Props {
  canWrite: boolean;
  onError: (msg: string | null) => void;
}

export function WarehousesTab({ canWrite, onError }: Props) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<WarehouseOut | null>(null);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [region, setRegion] = useState("");
  const [isDefault, setIsDefault] = useState(false);

  const whQuery = useQuery({
    queryKey: ["master-warehouses"],
    queryFn: () => fetchWarehouses(true),
  });

  const openNew = () => {
    setEditing(null);
    setCode("");
    setName("");
    setRegion("");
    setIsDefault(false);
    setModalOpen(true);
  };

  const openEdit = (w: WarehouseOut) => {
    setEditing(w);
    setCode(w.code);
    setName(w.name);
    setRegion(w.region ?? "");
    setIsDefault(w.is_default);
    setModalOpen(true);
  };

  const save = async () => {
    onError(null);
    try {
      const payload = { code, name, region: region || null, is_default: isDefault };
      if (editing) await updateWarehouse(editing.warehouse_id, payload);
      else await createWarehouse(payload);
      setModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ["master-warehouses"] });
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Failed to save warehouse");
    }
  };

  const deactivate = async (w: WarehouseOut) => {
    onError(null);
    try {
      await deleteWarehouse(w.warehouse_id);
      queryClient.invalidateQueries({ queryKey: ["master-warehouses"] });
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Failed to deactivate warehouse");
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
          {t("warehouses.addWarehouse")}
        </button>
      </div>
      {whQuery.isLoading ? (
        <CardSkeleton className="h-48" />
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
            <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
              <tr>
                <th className="px-3 py-2">Code</th>
                <th className="px-3 py-2">Name</th>
                <th className="px-3 py-2">Region</th>
                <th className="px-3 py-2 text-right">SKUs</th>
                <th className="px-3 py-2 text-right">Total Units</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(whQuery.data ?? []).map((w) => (
                <tr key={w.warehouse_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                  <td className="px-3 py-2 font-mono font-semibold">{w.code}</td>
                  <td className="px-3 py-2 font-medium">
                    {w.name}
                    {w.is_default && (
                      <span className="ml-1.5 rounded bg-blue-100 px-1.5 py-0.5 text-[10px] font-semibold text-blue-800 dark:bg-blue-950/60 dark:text-blue-300">
                        DEFAULT
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2">{w.region ?? "—"}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{w.sku_count}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{w.total_units}</td>
                  <td className="px-3 py-2">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        w.is_active
                          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                          : "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                      }`}
                    >
                      {w.is_active ? "ACTIVE" : "INACTIVE"}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right">
                    <div className="inline-flex gap-1.5">
                      <button
                        type="button"
                        disabled={!canWrite}
                        onClick={() => openEdit(w)}
                        className="rounded border border-slate-300 p-1 hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
                      >
                        <Edit2 className="h-3 w-3" />
                      </button>
                      {w.is_active && !w.is_default && (
                        <button
                          type="button"
                          disabled={!canWrite}
                          onClick={() => deactivate(w)}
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
            <h3 className="text-sm font-bold">{editing ? "Edit Warehouse" : "New Warehouse"}</h3>
            <div className="mt-3 space-y-3 text-xs">
              <div>
                <label className="block font-medium">Code</label>
                <input
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Name</label>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Region</label>
                <input
                  value={region}
                  onChange={(e) => setRegion(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={isDefault}
                  onChange={(e) => setIsDefault(e.target.checked)}
                />
                Default Warehouse
              </label>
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
