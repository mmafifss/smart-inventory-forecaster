import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, History, Save, ShieldAlert, Trash2, Upload } from "lucide-react";
import {
  commitDataPrepFile,
  deleteImportProfile,
  dismissQuarantineRow,
  fetchImportBatches,
  fetchImportProfiles,
  fetchQuarantineRows,
  inspectDataPrepFile,
  previewDataPrepFile,
  resolveQuarantineRow,
  saveImportProfile,
} from "../../api/client";
import type {
  DataPrepCommitResponse,
  DataPrepInspectResponse,
  DataPrepPreviewResponse,
  QuarantineRowOut,
} from "../../types/api";

interface Props {
  canWrite: boolean;
  onError: (msg: string | null) => void;
  onInfo: (msg: string | null) => void;
}

const TARGET_FIELDS: Record<"products" | "daily_sales", { key: string; label: string; required?: boolean }[]> = {
  daily_sales: [
    { key: "sku_code", label: "SKU Code", required: true },
    { key: "sale_date", label: "Sale Date", required: true },
    { key: "quantity_sold", label: "Quantity Sold", required: true },
    { key: "revenue", label: "Revenue" },
    { key: "is_promo", label: "Is Promo" },
    { key: "end_stock", label: "End Stock (Snapshot)" },
    { key: "status", label: "Order Status (Filter)" },
  ],
  products: [
    { key: "sku_code", label: "SKU Code", required: true },
    { key: "product_name", label: "Product Name", required: true },
    { key: "category", label: "Category" },
    { key: "unit_cost", label: "Unit Cost", required: true },
    { key: "selling_price", label: "Selling Price", required: true },
    { key: "current_stock", label: "Current Stock" },
    { key: "lead_time_days", label: "Lead Time (Days)" },
    { key: "min_order_qty", label: "Min Order Qty (MOQ)" },
  ],
};

export function SmartImportTab({ canWrite, onError, onInfo }: Props) {
  const queryClient = useQueryClient();
  const [subTab, setSubTab] = useState<"wizard" | "quarantine" | "batches">("wizard");

  // Wizard state
  const [targetKind, setTargetKind] = useState<"products" | "daily_sales">("daily_sales");
  const [file, setFile] = useState<File | null>(null);
  const [sheetName, setSheetName] = useState<string>("");
  const [headerRowOverride, setHeaderRowOverride] = useState<string>("");
  const [inspected, setInspected] = useState<DataPrepInspectResponse | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [dateOrder, setDateOrder] = useState<"DMY" | "MDY" | "ISO">("DMY");
  const [decimalMode, setDecimalMode] = useState<"AUTO" | "ID_EU" | "US">("AUTO");
  const [negPolicy, setNegPolicy] = useState<"NET_OFF" | "CLAMP_ZERO" | "EXCLUDE">("NET_OFF");
  const [orphanPolicy, setOrphanPolicy] = useState<"QUARANTINE" | "AUTO_CREATE_DRAFT">("QUARANTINE");
  const [conflictMode, setConflictMode] = useState<"UPSERT" | "REPLACE_DATE_RANGE">("UPSERT");
  const [selectedProfileId, setSelectedProfileId] = useState<number | null>(null);
  const [newProfileName, setNewProfileName] = useState("");
  const [preview, setPreview] = useState<DataPrepPreviewResponse | null>(null);
  const [commitResult, setCommitResult] = useState<DataPrepCommitResponse | null>(null);
  const [busy, setBusy] = useState(false);

  // Quarantine modal state
  const [editingQ, setEditingQ] = useState<QuarantineRowOut | null>(null);
  const [qJsonText, setQJsonText] = useState("");

  const profilesQuery = useQuery({ queryKey: ["dp-profiles"], queryFn: fetchImportProfiles });
  const quarantineQuery = useQuery({ queryKey: ["dp-quarantine"], queryFn: () => fetchQuarantineRows("OPEN") });
  const batchesQuery = useQuery({ queryKey: ["dp-batches"], queryFn: fetchImportBatches });

  const cleaningRules = {
    date_order: dateOrder,
    decimal_mode: decimalMode,
    negative_qty_policy: negPolicy,
    aggregate_daily: true,
  };

  const handleInspect = async (overrideSheet?: string, overrideHeader?: string) => {
    if (!file) return;
    setBusy(true);
    onError(null);
    onInfo(null);
    setCommitResult(null);
    try {
      const hRow = overrideHeader !== undefined ? overrideHeader : headerRowOverride;
      const res = await inspectDataPrepFile(file, targetKind, {
        sheet_name: overrideSheet || sheetName || undefined,
        header_row: hRow.trim() !== "" ? Number(hRow) : undefined,
      });
      setInspected(res);
      setSheetName(res.selected_sheet ?? "");
      setHeaderRowOverride(String(res.detected_header_row));
      setMapping(res.suggested_mapping);
      setPreview(null);
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Failed to inspect file");
    } finally {
      setBusy(false);
    }
  };

  const handlePreview = async () => {
    if (!file) return;
    setBusy(true);
    onError(null);
    try {
      const res = await previewDataPrepFile(file, targetKind, mapping, cleaningRules, {
        sheet_name: sheetName || undefined,
        header_row: headerRowOverride.trim() !== "" ? Number(headerRowOverride) : undefined,
      });
      setPreview(res);
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Failed to preview cleaning");
    } finally {
      setBusy(false);
    }
  };

  const handleCommit = async () => {
    if (!file) return;
    setBusy(true);
    onError(null);
    try {
      const res = await commitDataPrepFile(file, targetKind, mapping, cleaningRules, {
        orphan_policy: orphanPolicy,
        conflict_mode: conflictMode,
        profile_id: selectedProfileId,
        sheet_name: sheetName || undefined,
        header_row: headerRowOverride.trim() !== "" ? Number(headerRowOverride) : undefined,
      });
      setCommitResult(res);
      onInfo(
        `Batch #${res.batch_id} (${res.status}): ${res.summary.clean_rows} clean row(s) committed, ${res.quarantine_count} quarantined.`,
      );
      queryClient.invalidateQueries({ queryKey: ["dp-quarantine"] });
      queryClient.invalidateQueries({ queryKey: ["dp-batches"] });
      queryClient.invalidateQueries({ queryKey: ["master-products"] });
      queryClient.invalidateQueries({ queryKey: ["data-health-summary"] });
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Commit failed");
    } finally {
      setBusy(false);
    }
  };

  const handleApplyProfile = (profileIdStr: string) => {
    const pid = Number(profileIdStr);
    if (!pid) {
      setSelectedProfileId(null);
      return;
    }
    const prof = (profilesQuery.data ?? []).find((p) => p.id === pid);
    if (!prof) return;
    setSelectedProfileId(prof.id);
    setTargetKind(prof.target_kind);
    setMapping(prof.column_mapping);
    const r = prof.cleaning_rules || {};
    if (r.date_order === "DMY" || r.date_order === "MDY" || r.date_order === "ISO") setDateOrder(r.date_order);
    if (r.decimal_mode === "AUTO" || r.decimal_mode === "ID_EU" || r.decimal_mode === "US") {
      setDecimalMode(r.decimal_mode);
    }
    if (r.negative_qty_policy === "NET_OFF" || r.negative_qty_policy === "CLAMP_ZERO" || r.negative_qty_policy === "EXCLUDE") {
      setNegPolicy(r.negative_qty_policy);
    }
  };

  const handleSaveProfile = async () => {
    if (!newProfileName.trim()) return;
    onError(null);
    try {
      const saved = await saveImportProfile({
        name: newProfileName.trim(),
        target_kind: targetKind,
        column_mapping: mapping,
        cleaning_rules: cleaningRules,
      });
      setSelectedProfileId(saved.id);
      setNewProfileName("");
      onInfo(`Saved mapping profile '${saved.name}'.`);
      queryClient.invalidateQueries({ queryKey: ["dp-profiles"] });
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Failed to save profile");
    }
  };

  const handleResolveQ = async () => {
    if (!editingQ) return;
    onError(null);
    try {
      const parsed = JSON.parse(qJsonText) as Record<string, unknown>;
      await resolveQuarantineRow(editingQ.id, parsed, orphanPolicy);
      setEditingQ(null);
      onInfo(`Quarantine row #${editingQ.id} resolved and committed.`);
      queryClient.invalidateQueries({ queryKey: ["dp-quarantine"] });
      queryClient.invalidateQueries({ queryKey: ["data-health-summary"] });
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Failed to resolve quarantine row");
    }
  };

  const openQCount = (quarantineQuery.data ?? []).length;

  return (
    <div className="mt-4 space-y-4 text-xs">
      {/* Sub-navigation & Quick Templates */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3 dark:border-slate-800">
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setSubTab("wizard")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium ${
              subTab === "wizard"
                ? "bg-blue-600 text-white"
                : "border border-slate-300 text-slate-700 dark:border-slate-700 dark:text-slate-200"
            }`}
          >
            <FileSpreadsheet className="h-3.5 w-3.5" />
            Smart Import Wizard
          </button>
          <button
            type="button"
            onClick={() => setSubTab("quarantine")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium ${
              subTab === "quarantine"
                ? "bg-amber-600 text-white"
                : "border border-slate-300 text-slate-700 dark:border-slate-700 dark:text-slate-200"
            }`}
          >
            <ShieldAlert className="h-3.5 w-3.5" />
            Quarantine ({openQCount})
          </button>
          <button
            type="button"
            onClick={() => setSubTab("batches")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium ${
              subTab === "batches"
                ? "bg-slate-800 text-white dark:bg-slate-200 dark:text-slate-900"
                : "border border-slate-300 text-slate-700 dark:border-slate-700 dark:text-slate-200"
            }`}
          >
            <History className="h-3.5 w-3.5" />
            Batch History
          </button>
        </div>

        <div className="flex items-center gap-2">
          <a
            href="/api/imports/templates/products"
            className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
          >
            <Download className="h-3 w-3" /> Products CSV
          </a>
          <a
            href="/api/imports/templates/daily_sales"
            className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
          >
            <Download className="h-3 w-3" /> Sales CSV
          </a>
        </div>
      </div>

      {/* Sub-tab 1: 3-Step Smart Wizard */}
      {subTab === "wizard" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-800/40">
            <div className="mb-2 font-semibold text-slate-800 dark:text-slate-100">
              1. Upload &amp; Auto-Sniff (.csv, .tsv, .xlsx)
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <select
                aria-label="Target dataset"
                value={targetKind}
                onChange={(e) => {
                  setTargetKind(e.target.value as "products" | "daily_sales");
                  setInspected(null);
                  setPreview(null);
                }}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
              >
                <option value="daily_sales">Daily Sales / POS Export</option>
                <option value="products">Products Master</option>
              </select>

              <input
                type="file"
                accept=".csv,.tsv,.txt,.xlsx,.xlsm"
                onChange={(e) => {
                  setFile(e.target.files?.[0] ?? null);
                  setInspected(null);
                  setPreview(null);
                  setCommitResult(null);
                }}
                className="text-xs"
              />

              <button
                type="button"
                disabled={!file || busy || !canWrite}
                onClick={() => handleInspect()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-700 disabled:opacity-40"
              >
                <Upload className="h-3.5 w-3.5" />
                {busy ? "Analyzing..." : "Inspect & Sniff"}
              </button>
            </div>
          </div>

          {inspected && (
            <div className="space-y-4 rounded-xl border border-slate-200 p-4 dark:border-slate-800">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-semibold text-slate-800 dark:text-slate-100">
                    2. Column Mapping &amp; Cleaning Rules
                  </span>
                  <p className="text-[11px] text-slate-500">
                    Detected: {inspected.file_type.toUpperCase()} ({inspected.encoding})
                    {inspected.delimiter ? ` · delim "${inspected.delimiter === "\t" ? "\\t" : inspected.delimiter}"` : ""}
                    {` · ${inspected.total_raw_rows} rows · ${inspected.stripped_footer_rows} footer(s) stripped`}
                  </p>
                </div>

                {/* Sheet & Header Row Overrides */}
                <div className="flex flex-wrap items-center gap-2">
                  {inspected.sheets.length > 1 && (
                    <select
                      aria-label="Excel sheet"
                      value={sheetName}
                      onChange={(e) => {
                        setSheetName(e.target.value);
                        handleInspect(e.target.value, undefined);
                      }}
                      className="rounded border border-slate-300 bg-white px-2 py-1 dark:border-slate-700 dark:bg-slate-900"
                    >
                      {inspected.sheets.map((s) => (
                        <option key={s} value={s}>
                          Sheet: {s}
                        </option>
                      ))}
                    </select>
                  )}
                  <label className="flex items-center gap-1 text-[11px]">
                    Header row:
                    <input
                      type="number"
                      min={0}
                      value={headerRowOverride}
                      onChange={(e) => setHeaderRowOverride(e.target.value)}
                      className="w-14 rounded border border-slate-300 bg-white px-1.5 py-0.5 dark:border-slate-700 dark:bg-slate-900"
                    />
                    <button
                      type="button"
                      onClick={() => handleInspect(undefined, headerRowOverride)}
                      className="rounded border border-slate-300 px-2 py-0.5 hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                    >
                      Re-read
                    </button>
                  </label>
                </div>
              </div>

              {/* Saved Profiles Bar */}
              <div className="flex flex-wrap items-center gap-2 rounded-lg bg-slate-50 p-2.5 dark:bg-slate-800/50">
                <select
                  aria-label="Load saved profile"
                  value={selectedProfileId ?? ""}
                  onChange={(e) => handleApplyProfile(e.target.value)}
                  className="rounded border border-slate-300 bg-white px-2 py-1 dark:border-slate-700 dark:bg-slate-900"
                >
                  <option value="">-- Load Saved Profile --</option>
                  {(profilesQuery.data ?? []).map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.target_kind})
                    </option>
                  ))}
                </select>
                {selectedProfileId && canWrite && (
                  <button
                    type="button"
                    onClick={async () => {
                      await deleteImportProfile(selectedProfileId);
                      setSelectedProfileId(null);
                      queryClient.invalidateQueries({ queryKey: ["dp-profiles"] });
                    }}
                    className="rounded border border-red-300 px-2 py-1 text-red-600 dark:border-red-900"
                    title="Delete profile"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
                <input
                  type="text"
                  placeholder="New profile name (e.g. POS Toko)"
                  value={newProfileName}
                  onChange={(e) => setNewProfileName(e.target.value)}
                  className="rounded border border-slate-300 bg-white px-2 py-1 dark:border-slate-700 dark:bg-slate-900"
                />
                <button
                  type="button"
                  disabled={!newProfileName.trim() || !canWrite}
                  onClick={handleSaveProfile}
                  className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 font-medium hover:bg-white disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
                >
                  <Save className="h-3 w-3" /> Save Profile
                </button>
              </div>

              {/* Column Mapping Grid */}
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {TARGET_FIELDS[targetKind].map((f) => (
                  <label key={f.key} className="block">
                    <span className="mb-1 block font-medium text-slate-700 dark:text-slate-300">
                      {f.label} {f.required && <span className="text-red-500">*</span>}
                    </span>
                    <select
                      value={mapping[f.key] ?? ""}
                      onChange={(e) => setMapping({ ...mapping, [f.key]: e.target.value })}
                      className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                    >
                      <option value="">-- Not mapped --</option>
                      {inspected.headers.map((h) => (
                        <option key={h} value={h}>
                          {h}
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
              </div>

              {/* Cleaning Rules */}
              <div className="grid grid-cols-2 gap-3 border-t border-slate-200 pt-3 sm:grid-cols-5 dark:border-slate-800">
                <label className="block">
                  <span className="block text-[11px] font-medium">Date Format</span>
                  <select
                    value={dateOrder}
                    onChange={(e) => setDateOrder(e.target.value as "DMY" | "MDY" | "ISO")}
                    className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 dark:border-slate-700 dark:bg-slate-900"
                  >
                    <option value="DMY">DD/MM/YYYY (ID/EU)</option>
                    <option value="MDY">MM/DD/YYYY (US)</option>
                    <option value="ISO">YYYY-MM-DD (ISO)</option>
                  </select>
                </label>
                <label className="block">
                  <span className="block text-[11px] font-medium">Number Locale</span>
                  <select
                    value={decimalMode}
                    onChange={(e) => setDecimalMode(e.target.value as "AUTO" | "ID_EU" | "US")}
                    className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 dark:border-slate-700 dark:bg-slate-900"
                  >
                    <option value="AUTO">Auto-Detect</option>
                    <option value="ID_EU">15.000,50 (ID/EU)</option>
                    <option value="US">15,000.50 (US)</option>
                  </select>
                </label>
                <label className="block">
                  <span className="block text-[11px] font-medium">Returns / Negative Qty</span>
                  <select
                    value={negPolicy}
                    onChange={(e) => setNegPolicy(e.target.value as "NET_OFF" | "CLAMP_ZERO" | "EXCLUDE")}
                    className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 dark:border-slate-700 dark:bg-slate-900"
                  >
                    <option value="NET_OFF">Net-off Daily Sales</option>
                    <option value="CLAMP_ZERO">Clamp to 0</option>
                    <option value="EXCLUDE">Exclude Returns</option>
                  </select>
                </label>
                <label className="block">
                  <span className="block text-[11px] font-medium">Unknown SKU Policy</span>
                  <select
                    value={orphanPolicy}
                    onChange={(e) => setOrphanPolicy(e.target.value as "QUARANTINE" | "AUTO_CREATE_DRAFT")}
                    className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 dark:border-slate-700 dark:bg-slate-900"
                  >
                    <option value="QUARANTINE">Send to Quarantine</option>
                    <option value="AUTO_CREATE_DRAFT">Auto-Create DRAFT SKU</option>
                  </select>
                </label>
                <label className="block">
                  <span className="block text-[11px] font-medium">Duplicate Dates</span>
                  <select
                    value={conflictMode}
                    onChange={(e) => setConflictMode(e.target.value as "UPSERT" | "REPLACE_DATE_RANGE")}
                    className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1 dark:border-slate-700 dark:bg-slate-900"
                  >
                    <option value="UPSERT">Upsert / Overwrite Day</option>
                    <option value="REPLACE_DATE_RANGE">Replace Date Range</option>
                  </select>
                </label>
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={handlePreview}
                  className="rounded-lg border border-slate-300 px-3.5 py-1.5 font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                >
                  3. Preview Cleaning
                </button>
                <button
                  type="button"
                  disabled={busy || !canWrite}
                  onClick={handleCommit}
                  className="rounded-lg bg-emerald-600 px-4 py-1.5 font-medium text-white hover:bg-emerald-700 disabled:opacity-40"
                >
                  Commit Clean Rows (Partial Import)
                </button>
              </div>
            </div>
          )}

          {preview && (
            <div className="space-y-3 rounded-xl border border-slate-200 p-4 dark:border-slate-800">
              <div className="flex flex-wrap gap-3 font-medium">
                <span className="rounded bg-emerald-50 px-2.5 py-1 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
                  Clean: {preview.summary.clean_rows}
                </span>
                <span className="rounded bg-blue-50 px-2.5 py-1 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300">
                  Auto-Fixed: {preview.summary.auto_fixed_rows}
                </span>
                <span className="rounded bg-slate-100 px-2.5 py-1 text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                  Skipped Status: {preview.summary.skipped_status_rows}
                </span>
                <span className="rounded bg-amber-50 px-2.5 py-1 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300">
                  Quarantined: {preview.summary.quarantined_rows}
                </span>
              </div>

              {preview.sample_quarantine_rows.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-3 dark:border-amber-900/50 dark:bg-amber-950/30">
                  <div className="mb-1 flex items-center gap-1 font-semibold text-amber-800 dark:text-amber-300">
                    <AlertTriangle className="h-3.5 w-3.5" /> Rows to be Quarantined (Sample)
                  </div>
                  {preview.sample_quarantine_rows.slice(0, 5).map((q) => (
                    <div key={q.row_number} className="text-[11px] text-amber-900 dark:text-amber-200">
                      Row {q.row_number} [{q.error_code}]: {q.error_message}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {commitResult && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-emerald-900 dark:border-emerald-900/50 dark:bg-emerald-950/40 dark:text-emerald-200">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4" />
                <span>
                  Batch #{commitResult.batch_id} ({commitResult.status}): {commitResult.summary.clean_rows} committed
                  {commitResult.summary.draft_skus_created ? `, ${commitResult.summary.draft_skus_created} DRAFT SKU(s) created` : ""}.
                </span>
              </div>
              {commitResult.quarantine_count > 0 && (
                <button
                  type="button"
                  onClick={() => setSubTab("quarantine")}
                  className="rounded bg-amber-600 px-2.5 py-1 text-[11px] font-medium text-white"
                >
                  Review {commitResult.quarantine_count} Quarantined
                </button>
              )}
            </div>
          )}
        </div>
      )}

      {/* Sub-tab 2: Quarantine Manager */}
      {subTab === "quarantine" && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-slate-700 dark:text-slate-200">
              Open Quarantine Rows ({openQCount})
            </span>
            <a
              href="/api/data-prep/quarantine/export"
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1 hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              <Download className="h-3.5 w-3.5" /> Export Quarantine CSV
            </a>
          </div>
          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
            <table className="min-w-full divide-y divide-slate-200 text-left dark:divide-slate-800">
              <thead className="bg-slate-50 dark:bg-slate-800/60">
                <tr>
                  <th className="px-3 py-2">Batch / Row</th>
                  <th className="px-3 py-2">Error</th>
                  <th className="px-3 py-2">Raw Payload</th>
                  <th className="px-3 py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(quarantineQuery.data ?? []).map((q) => (
                  <tr key={q.id}>
                    <td className="px-3 py-2 font-mono">
                      #{q.batch_id} · row {q.row_number}
                      <div className="text-[10px] text-slate-400">{q.source_name}</div>
                    </td>
                    <td className="px-3 py-2">
                      <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                        {q.error_code}
                      </span>
                      <div className="mt-0.5 text-[11px] text-slate-600 dark:text-slate-300">{q.error_message}</div>
                    </td>
                    <td className="max-w-md truncate px-3 py-2 font-mono text-[11px] text-slate-500">
                      {JSON.stringify(q.raw_payload)}
                    </td>
                    <td className="px-3 py-2 text-right">
                      {canWrite && (
                        <div className="inline-flex gap-1.5">
                          <button
                            type="button"
                            onClick={() => {
                              setEditingQ(q);
                              setQJsonText(JSON.stringify(q.raw_payload, null, 2));
                            }}
                            className="rounded bg-blue-600 px-2 py-1 text-[11px] font-medium text-white"
                          >
                            Fix &amp; Re-Import
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              await dismissQuarantineRow(q.id);
                              queryClient.invalidateQueries({ queryKey: ["dp-quarantine"] });
                            }}
                            className="rounded border border-slate-300 px-2 py-1 text-[11px] dark:border-slate-700"
                          >
                            Dismiss
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
                {openQCount === 0 && (
                  <tr>
                    <td colSpan={4} className="px-3 py-6 text-center text-slate-400">
                      No open quarantine rows.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Sub-tab 3: Batch History */}
      {subTab === "batches" && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
          <table className="min-w-full divide-y divide-slate-200 text-left dark:divide-slate-800">
            <thead className="bg-slate-50 dark:bg-slate-800/60">
              <tr>
                <th className="px-3 py-2">Batch</th>
                <th className="px-3 py-2">Source</th>
                <th className="px-3 py-2">Kind</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2 text-right">Clean / Fixed / Quarantined</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(batchesQuery.data ?? []).map((b) => (
                <tr key={b.id}>
                  <td className="px-3 py-2 font-mono">#{b.id}</td>
                  <td className="px-3 py-2">{b.source_name}</td>
                  <td className="px-3 py-2">{b.target_kind}</td>
                  <td className="px-3 py-2 font-semibold">{b.status}</td>
                  <td className="px-3 py-2 text-right font-mono">
                    {b.clean_rows} / {b.auto_fixed_rows} / {b.quarantined_rows}
                  </td>
                </tr>
              ))}
              {(batchesQuery.data ?? []).length === 0 && (
                <tr>
                  <td colSpan={5} className="px-3 py-6 text-center text-slate-400">
                    No smart import batches recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Inline Resolve Modal */}
      {editingQ && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-lg rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold">
              Fix Quarantine Row #{editingQ.id} ({editingQ.error_code})
            </h3>
            <p className="mt-1 text-[11px] text-amber-600 dark:text-amber-400">{editingQ.error_message}</p>
            <textarea
              rows={8}
              value={qJsonText}
              onChange={(e) => setQJsonText(e.target.value)}
              className="mt-3 w-full rounded-lg border border-slate-300 bg-slate-50 p-2 font-mono text-xs dark:border-slate-700 dark:bg-slate-800"
            />
            <div className="mt-3 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setEditingQ(null)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleResolveQ}
                className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white"
              >
                Validate &amp; Commit
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
