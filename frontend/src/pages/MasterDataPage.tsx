import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Edit2, Plus, Power, Trash2, Upload } from "lucide-react";
import {
  createMasterCategory,
  createMasterProduct,
  createPromoEvent,
  createSupplier,
  createWarehouse,
  deleteMasterCategory,
  deletePromoEvent,
  deleteSupplier,
  deleteSupplierProduct,
  deleteWarehouse,
  fetchMasterCategories,
  fetchProducts,
  fetchProductSourcing,
  fetchPromoEvents,
  fetchSupplierScorecard,
  fetchSuppliers,
  fetchWarehouses,
  toggleMasterProductStatus,
  updateMasterCategory,
  updateMasterProduct,
  updatePromoEvent,
  updateSupplier,
  updateWarehouse,
  uploadImportCsv,
  upsertSupplierProduct,
} from "../api/client";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { formatCurrency } from "../lib/format";
import type { CategoryOut, ImportSummaryResponse, ProductItem, PromoEventOut, SupplierOut, WarehouseOut } from "../types/api";
import { CardSkeleton, ErrorBanner } from "../components/Skeleton";

interface Props {
  currencyCode?: string;
}

type MasterTab = "products" | "categories" | "suppliers" | "scorecard" | "sourcing" | "warehouses" | "promos" | "import";

export function MasterDataPage({ currencyCode = "USD" }: Props) {
  const queryClient = useQueryClient();
  const { t, locale } = useI18n();
  const { canWrite } = useAuth();
  const [tab, setTab] = useState<MasterTab>("products");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  // Category modal state
  const [catModalOpen, setCatModalOpen] = useState(false);
  const [editingCat, setEditingCat] = useState<CategoryOut | null>(null);
  const [catCode, setCatCode] = useState("");
  const [catName, setCatName] = useState("");
  const [catDesc, setCatDesc] = useState("");

  // Supplier modal state
  const [supModalOpen, setSupModalOpen] = useState(false);
  const [editingSup, setEditingSup] = useState<SupplierOut | null>(null);
  const [supCode, setSupCode] = useState("");
  const [supName, setSupName] = useState("");
  const [supEmail, setSupEmail] = useState("");
  const [supPhone, setSupPhone] = useState("");
  const [supLt, setSupLt] = useState("7");

  // Promo modal state
  const [promoModalOpen, setPromoModalOpen] = useState(false);
  const [editingPromo, setEditingPromo] = useState<PromoEventOut | null>(null);
  const [evName, setEvName] = useState("");
  const [evType, setEvType] = useState<"PROMO" | "HOLIDAY">("PROMO");
  const [evScope, setEvScope] = useState<"ALL" | "CATEGORY" | "PRODUCT">("ALL");
  const [evCatId, setEvCatId] = useState<string>("");
  const [evProdId, setEvProdId] = useState<string>("");
  const [evStart, setEvStart] = useState("2026-12-20");
  const [evEnd, setEvEnd] = useState("2026-12-31");
  const [evUplift, setEvUplift] = useState("25");

  // Warehouse modal state
  const [whModalOpen, setWhModalOpen] = useState(false);
  const [editingWh, setEditingWh] = useState<WarehouseOut | null>(null);
  const [whCode, setWhCode] = useState("");
  const [whName, setWhName] = useState("");
  const [whRegion, setWhRegion] = useState("");
  const [whDefault, setWhDefault] = useState(false);

  // Sourcing tab & modal state
  const [srcProdId, setSrcProdId] = useState<number>(1);
  const [srcModalOpen, setSrcModalOpen] = useState(false);
  const [srcSupId, setSrcSupId] = useState<string>("");
  const [srcCost, setSrcCost] = useState("15");
  const [srcLt, setSrcLt] = useState("7");
  const [srcMoq, setSrcMoq] = useState("10");
  const [srcPrimary, setSrcPrimary] = useState(false);
  const [srcTierMin, setSrcTierMin] = useState("100");
  const [srcTierDisc, setSrcTierDisc] = useState("5");

  // Product modal state
  const [prodModalOpen, setProdModalOpen] = useState(false);
  const [editingProd, setEditingProd] = useState<ProductItem | null>(null);
  const [pSku, setPSku] = useState("");
  const [pName, setPName] = useState("");
  const [pCatId, setPCatId] = useState<number>(1);
  const [pSupplierId, setPSupplierId] = useState<string>("");
  const [pCost, setPCost] = useState("10");
  const [pPrice, setPPrice] = useState("20");
  const [pStock, setPStock] = useState("50");
  const [pLt, setPLt] = useState("7");
  const [pMoq, setPMoq] = useState("1");
  const [pMult, setPMult] = useState("1");

  // CSV Import state
  const [importKind, setImportKind] = useState<"products" | "daily-sales">("products");
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importRes, setImportRes] = useState<ImportSummaryResponse | null>(null);
  const [importing, setImporting] = useState(false);

  const catsQuery = useQuery({
    queryKey: ["master-categories"],
    queryFn: () => fetchMasterCategories(true),
  });

  const prodsQuery = useQuery({
    queryKey: ["master-products"],
    queryFn: () => fetchProducts({ page: 1, page_size: 200, include_inactive: true }),
  });

  const supsQuery = useQuery({
    queryKey: ["master-suppliers"],
    queryFn: () => fetchSuppliers(true),
  });

  const scorecardQuery = useQuery({
    queryKey: ["supplier-scorecard"],
    queryFn: fetchSupplierScorecard,
    enabled: tab === "scorecard",
  });

  const promosQuery = useQuery({
    queryKey: ["promo-events"],
    queryFn: () => fetchPromoEvents(true),
    enabled: tab === "promos",
  });

  const whQuery = useQuery({
    queryKey: ["master-warehouses"],
    queryFn: () => fetchWarehouses(true),
    enabled: tab === "warehouses",
  });

  const sourcingQuery = useQuery({
    queryKey: ["product-sourcing", srcProdId],
    queryFn: () => fetchProductSourcing(srcProdId),
    enabled: tab === "sourcing" && srcProdId > 0,
  });

  const saveSourcingOffer = async () => {
    setErrorMsg(null);
    try {
      const tiers =
        Number(srcTierMin) > 0 && Number(srcTierDisc) > 0
          ? [{ min_qty: Number(srcTierMin), discount_pct: Number(srcTierDisc) }]
          : [];
      await upsertSupplierProduct({
        product_id: srcProdId,
        supplier_id: Number(srcSupId),
        unit_cost: Number(srcCost) || 0,
        lead_time_days: Number(srcLt) || 7,
        min_order_qty: Number(srcMoq) || 1,
        is_primary: srcPrimary,
        price_breaks: tiers,
      });
      setSrcModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ["product-sourcing", srcProdId] });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save supplier offer");
    }
  };

  const openNewWh = () => {
    setEditingWh(null);
    setWhCode("");
    setWhName("");
    setWhRegion("");
    setWhDefault(false);
    setWhModalOpen(true);
  };

  const openEditWh = (w: WarehouseOut) => {
    setEditingWh(w);
    setWhCode(w.code);
    setWhName(w.name);
    setWhRegion(w.region ?? "");
    setWhDefault(w.is_default);
    setWhModalOpen(true);
  };

  const saveWh = async () => {
    setErrorMsg(null);
    try {
      const payload = { code: whCode, name: whName, region: whRegion || null, is_default: whDefault };
      if (editingWh) await updateWarehouse(editingWh.warehouse_id, payload);
      else await createWarehouse(payload);
      setWhModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ["master-warehouses"] });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save warehouse");
    }
  };

  const handleDeactivateWh = async (w: WarehouseOut) => {
    setErrorMsg(null);
    try {
      await deleteWarehouse(w.warehouse_id);
      queryClient.invalidateQueries({ queryKey: ["master-warehouses"] });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to deactivate warehouse");
    }
  };

  const openNewPromo = () => {
    setEditingPromo(null);
    setEvName("");
    setEvType("PROMO");
    setEvScope("ALL");
    setEvCatId("");
    setEvProdId("");
    setEvStart("2026-12-20");
    setEvEnd("2026-12-31");
    setEvUplift("25");
    setPromoModalOpen(true);
  };

  const openEditPromo = (ev: PromoEventOut) => {
    setEditingPromo(ev);
    setEvName(ev.name);
    setEvType(ev.event_type);
    setEvScope(ev.scope_type);
    setEvCatId(ev.category_id ? String(ev.category_id) : "");
    setEvProdId(ev.product_id ? String(ev.product_id) : "");
    setEvStart(ev.start_date);
    setEvEnd(ev.end_date);
    setEvUplift(String(ev.uplift_pct));
    setPromoModalOpen(true);
  };

  const savePromo = async () => {
    setErrorMsg(null);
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
      if (editingPromo) {
        await updatePromoEvent(editingPromo.event_id, payload);
      } else {
        await createPromoEvent(payload);
      }
      setPromoModalOpen(false);
      setInfoMsg("Promo event saved. Re-run pipeline to apply forecast uplift.");
      queryClient.invalidateQueries({ queryKey: ["promo-events"] });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save promo event");
    }
  };

  const handleDeactivatePromo = async (ev: PromoEventOut) => {
    setErrorMsg(null);
    try {
      await deletePromoEvent(ev.event_id);
      queryClient.invalidateQueries({ queryKey: ["promo-events"] });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to deactivate promo event");
    }
  };

  const openNewSupplier = () => {
    setEditingSup(null);
    setSupCode("");
    setSupName("");
    setSupEmail("");
    setSupPhone("");
    setSupLt("7");
    setSupModalOpen(true);
  };

  const openEditSupplier = (s: SupplierOut) => {
    setEditingSup(s);
    setSupCode(s.supplier_code);
    setSupName(s.supplier_name);
    setSupEmail(s.contact_email ?? "");
    setSupPhone(s.contact_phone ?? "");
    setSupLt(String(s.default_lead_time_days));
    setSupModalOpen(true);
  };

  const saveSupplier = async () => {
    setErrorMsg(null);
    try {
      const payload = {
        supplier_code: supCode,
        supplier_name: supName,
        contact_email: supEmail || null,
        contact_phone: supPhone || null,
        default_lead_time_days: Number(supLt) || 7,
      };
      if (editingSup) {
        await updateSupplier(editingSup.supplier_id, payload);
      } else {
        await createSupplier(payload);
      }
      setSupModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ["master-suppliers"] });
      queryClient.invalidateQueries({ queryKey: ["master-suppliers-filter"] });
      queryClient.invalidateQueries({ queryKey: ["supplier-scorecard"] });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save supplier");
    }
  };

  const handleDeactivateSupplier = async (s: SupplierOut) => {
    setErrorMsg(null);
    try {
      await deleteSupplier(s.supplier_id);
      queryClient.invalidateQueries({ queryKey: ["master-suppliers"] });
      queryClient.invalidateQueries({ queryKey: ["master-suppliers-filter"] });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to deactivate supplier");
    }
  };

  const openNewCategory = () => {
    setEditingCat(null);
    setCatCode("");
    setCatName("");
    setCatDesc("");
    setCatModalOpen(true);
  };

  const openEditCategory = (c: CategoryOut) => {
    setEditingCat(c);
    setCatCode(c.code);
    setCatName(c.name);
    setCatDesc(c.description ?? "");
    setCatModalOpen(true);
  };

  const saveCategory = async () => {
    setErrorMsg(null);
    try {
      if (editingCat) {
        await updateMasterCategory(editingCat.category_id, {
          code: catCode,
          name: catName,
          description: catDesc || null,
        });
      } else {
        await createMasterCategory({ code: catCode, name: catName, description: catDesc || null });
      }
      setCatModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ["master-categories"] });
      queryClient.invalidateQueries({ queryKey: ["master-products"] });
      queryClient.invalidateQueries({ queryKey: ["product-categories"] });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save category");
    }
  };

  const handleDeactivateCategory = async (cid: number) => {
    setErrorMsg(null);
    try {
      await deleteMasterCategory(cid);
      queryClient.invalidateQueries({ queryKey: ["master-categories"] });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to deactivate category");
    }
  };

  const openNewProduct = () => {
    const firstActiveCat = catsQuery.data?.find((c) => c.is_active)?.category_id ?? 1;
    setEditingProd(null);
    setPSku("");
    setPName("");
    setPCatId(firstActiveCat);
    setPSupplierId("");
    setPCost("10");
    setPPrice("20");
    setPStock("50");
    setPLt("7");
    setPMoq("1");
    setPMult("1");
    setProdModalOpen(true);
  };

  const openEditProduct = (p: ProductItem) => {
    setEditingProd(p);
    setPSku(p.sku_code);
    setPName(p.product_name);
    setPCatId(p.category_id ?? catsQuery.data?.[0]?.category_id ?? 1);
    setPSupplierId(p.supplier_id ? String(p.supplier_id) : "");
    setPCost(String(p.unit_cost));
    setPPrice(String(p.selling_price));
    setPStock(String(p.current_stock));
    setPLt(String(p.lead_time_days));
    setPMoq(String(p.min_order_qty));
    setPMult(String(p.order_multiple));
    setProdModalOpen(true);
  };

  const saveProduct = async () => {
    setErrorMsg(null);
    const body = {
      sku_code: pSku,
      product_name: pName,
      category_id: pCatId,
      supplier_id: pSupplierId ? Number(pSupplierId) : null,
      unit_cost: Number(pCost),
      selling_price: Number(pPrice),
      current_stock: Number(pStock),
      lead_time_days: Number(pLt),
      min_order_qty: Number(pMoq),
      order_multiple: Number(pMult),
    };
    try {
      if (editingProd) {
        await updateMasterProduct(editingProd.product_id, body);
      } else {
        await createMasterProduct(body);
      }
      setProdModalOpen(false);
      setInfoMsg("Product saved. Re-run pipeline to update forecasts.");
      queryClient.invalidateQueries({ queryKey: ["master-products"] });
      queryClient.invalidateQueries({ queryKey: ["products-table"] });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save product");
    }
  };

  const handleToggleProduct = async (p: ProductItem) => {
    setErrorMsg(null);
    try {
      await toggleMasterProductStatus(p.product_id, !(p.is_active ?? true));
      queryClient.invalidateQueries({ queryKey: ["master-products"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to toggle product status");
    }
  };

  const handleUpload = async (dryRun: boolean) => {
    if (!importFile) return;
    setImporting(true);
    setErrorMsg(null);
    setImportRes(null);
    try {
      const res = await uploadImportCsv(importKind, importFile, dryRun);
      setImportRes(res);
      if (!dryRun && res.rows_failed === 0) {
        queryClient.invalidateQueries({ queryKey: ["master-products"] });
        queryClient.invalidateQueries({ queryKey: ["master-categories"] });
        queryClient.invalidateQueries({ queryKey: ["products-table"] });
      }
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "CSV upload failed");
    } finally {
      setImporting(false);
    }
  };

  return (
    <div className="space-y-4">
      {errorMsg && <ErrorBanner message={errorMsg} />}
      {infoMsg && (
        <div className="flex items-center justify-between rounded-xl border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs text-blue-800 dark:border-blue-900 dark:bg-blue-950/40 dark:text-blue-300">
          <span>{infoMsg}</span>
          <button type="button" onClick={() => setInfoMsg(null)} className="underline">
            {t("common.dismiss")}
          </button>
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {t("master.title")}
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">{t("master.subtitle")}</p>
          </div>

          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs dark:border-slate-700 dark:bg-slate-800">
            {(
              [
                ["products", t("master.tabProducts")],
                ["categories", t("master.tabCategories")],
                ["suppliers", t("suppliers.tabTitle")],
                ["scorecard", t("suppliers.scorecardTab")],
                ["sourcing", t("sourcing.tabTitle")],
                ["warehouses", t("warehouses.tabTitle")],
                ["promos", t("promo.tabTitle")],
                ["import", t("master.tabImport")],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setTab(key)}
                className={`rounded-md px-3 py-1.5 font-medium ${
                  tab === key
                    ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {tab === "products" && (
          <div className="mt-4 space-y-3">
            <div className="flex justify-end">
              <button
                type="button"
                onClick={openNewProduct}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
              >
                <Plus className="h-3.5 w-3.5" />
                {t("master.addProduct")}
              </button>
            </div>
            {prodsQuery.isLoading ? (
              <CardSkeleton className="h-64" />
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
                  <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                    <tr>
                      <th className="px-3 py-2">SKU</th>
                      <th className="px-3 py-2">Name</th>
                      <th className="px-3 py-2">Category</th>
                      <th className="px-3 py-2 text-right">Cost</th>
                      <th className="px-3 py-2 text-right">Price</th>
                      <th className="px-3 py-2 text-right">Stock</th>
                      <th className="px-3 py-2 text-right">LT</th>
                      <th className="px-3 py-2 text-right">Pack</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {(prodsQuery.data?.items ?? []).map((p) => (
                      <tr key={p.product_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                        <td className="px-3 py-2 font-mono font-semibold">{p.sku_code}</td>
                        <td className="max-w-[180px] truncate px-3 py-2">{p.product_name}</td>
                        <td className="px-3 py-2">{p.category}</td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {formatCurrency(p.unit_cost, currencyCode, locale)}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {formatCurrency(p.selling_price, currencyCode, locale)}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">{p.current_stock}</td>
                        <td className="px-3 py-2 text-right tabular-nums">{p.lead_time_days}d</td>
                        <td className="px-3 py-2 text-right tabular-nums">{p.order_multiple}</td>
                        <td className="px-3 py-2">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              p.is_active !== false
                                ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                                : "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                            }`}
                          >
                            {p.is_active !== false ? "ACTIVE" : "INACTIVE"}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-right">
                          <div className="inline-flex gap-1.5">
                            <button
                              type="button"
                              onClick={() => openEditProduct(p)}
                              aria-label={`Edit ${p.sku_code}`}
                              className="rounded border border-slate-300 p-1 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                            >
                              <Edit2 className="h-3 w-3" />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleToggleProduct(p)}
                              aria-label={`Toggle ${p.sku_code}`}
                              className="rounded border border-slate-300 p-1 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                            >
                              <Power className="h-3 w-3" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {tab === "categories" && (
          <div className="mt-4 space-y-3">
            <div className="flex justify-end">
              <button
                type="button"
                onClick={openNewCategory}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
              >
                <Plus className="h-3.5 w-3.5" />
                {t("master.addCategory")}
              </button>
            </div>
            {catsQuery.isLoading ? (
              <CardSkeleton className="h-48" />
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
                  <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                    <tr>
                      <th className="px-3 py-2">Code</th>
                      <th className="px-3 py-2">Name</th>
                      <th className="px-3 py-2">Description</th>
                      <th className="px-3 py-2 text-right">Active SKUs</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {(catsQuery.data ?? []).map((c) => (
                      <tr key={c.category_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                        <td className="px-3 py-2 font-mono font-semibold">{c.code}</td>
                        <td className="px-3 py-2 font-medium">{c.name}</td>
                        <td className="px-3 py-2 text-slate-500 dark:text-slate-400">
                          {c.description ?? "—"}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">{c.sku_count}</td>
                        <td className="px-3 py-2">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              c.is_active
                                ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                                : "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                            }`}
                          >
                            {c.is_active ? "ACTIVE" : "INACTIVE"}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-right">
                          <div className="inline-flex gap-1.5">
                            <button
                              type="button"
                              onClick={() => openEditCategory(c)}
                              className="rounded border border-slate-300 p-1 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                            >
                              <Edit2 className="h-3 w-3" />
                            </button>
                            {c.is_active && (
                              <button
                                type="button"
                                onClick={() => handleDeactivateCategory(c.category_id)}
                                className="rounded border border-red-200 p-1 text-red-600 hover:bg-red-50 dark:border-red-900 dark:hover:bg-red-950"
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
          </div>
        )}

        {tab === "import" && (
          <div className="mt-4 space-y-4 text-xs">
            <div className="flex flex-wrap items-center gap-3">
              <select
                aria-label="Import kind"
                value={importKind}
                onChange={(e) => {
                  setImportKind(e.target.value as "products" | "daily-sales");
                  setImportRes(null);
                }}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
              >
                <option value="products">Products CSV</option>
                <option value="daily-sales">Daily Sales CSV</option>
              </select>

              <a
                href={`/api/imports/templates/${importKind === "products" ? "products" : "daily_sales"}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                <Download className="h-3.5 w-3.5" />
                Download Template
              </a>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <input
                type="file"
                accept=".csv"
                onChange={(e) => setImportFile(e.target.files?.[0] ?? null)}
                className="text-xs"
              />
              <button
                type="button"
                disabled={!importFile || importing}
                onClick={() => handleUpload(true)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 font-medium hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                Dry Run
              </button>
              <button
                type="button"
                disabled={!importFile || importing}
                onClick={() => handleUpload(false)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-700 disabled:opacity-40"
              >
                <Upload className="h-3.5 w-3.5" />
                {importing ? "Uploading..." : "Import CSV"}
              </button>
            </div>

            {importRes && (
              <div
                className={`rounded-xl border p-4 ${
                  importRes.rows_failed > 0
                    ? "border-red-200 bg-red-50 dark:border-red-900 dark:bg-red-950/30"
                    : "border-emerald-200 bg-emerald-50 dark:border-emerald-900 dark:bg-emerald-950/30"
                }`}
              >
                <p className="font-semibold">
                  {importRes.dry_run ? "[DRY RUN] " : ""}
                  Total: {importRes.rows_total} · Upserted: {importRes.rows_inserted_or_updated} ·
                  Failed: {importRes.rows_failed}
                </p>
                {importRes.errors.length > 0 && (
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-red-700 dark:text-red-300">
                    {importRes.errors.slice(0, 15).map((e, i) => (
                      <li key={i}>
                        Row {e.row} ({e.field}): {e.message}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>
        )}

        {tab === "suppliers" && (
          <div className="mt-4 space-y-3">
            <div className="flex justify-end">
              <button
                type="button"
                disabled={!canWrite}
                onClick={openNewSupplier}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5" />
                {t("suppliers.addSupplier")}
              </button>
            </div>
            {supsQuery.isLoading ? (
              <CardSkeleton className="h-48" />
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
                  <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                    <tr>
                      <th className="px-3 py-2">Code</th>
                      <th className="px-3 py-2">Name</th>
                      <th className="px-3 py-2">Email</th>
                      <th className="px-3 py-2">Phone</th>
                      <th className="px-3 py-2 text-right">Default LT</th>
                      <th className="px-3 py-2 text-right">SKUs</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {(supsQuery.data ?? []).map((s) => (
                      <tr key={s.supplier_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                        <td className="px-3 py-2 font-mono font-semibold">{s.supplier_code}</td>
                        <td className="px-3 py-2 font-medium">{s.supplier_name}</td>
                        <td className="px-3 py-2 text-slate-500 dark:text-slate-400">
                          {s.contact_email ?? "—"}
                        </td>
                        <td className="px-3 py-2 text-slate-500 dark:text-slate-400">
                          {s.contact_phone ?? "—"}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">{s.default_lead_time_days}d</td>
                        <td className="px-3 py-2 text-right tabular-nums">{s.sku_count}</td>
                        <td className="px-3 py-2">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              s.is_active
                                ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                                : "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                            }`}
                          >
                            {s.is_active ? "ACTIVE" : "INACTIVE"}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-right">
                          <div className="inline-flex gap-1.5">
                            <button
                              type="button"
                              disabled={!canWrite}
                              onClick={() => openEditSupplier(s)}
                              className="rounded border border-slate-300 p-1 hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
                            >
                              <Edit2 className="h-3 w-3" />
                            </button>
                            {s.is_active && (
                              <button
                                type="button"
                                disabled={!canWrite}
                                onClick={() => handleDeactivateSupplier(s)}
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
          </div>
        )}

        {tab === "scorecard" && (
          <div className="mt-4">
            {scorecardQuery.isLoading ? (
              <CardSkeleton className="h-48" />
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-xs dark:divide-slate-800">
                  <thead className="bg-slate-50 text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                    <tr>
                      <th className="px-3 py-2">Supplier</th>
                      <th className="px-3 py-2 text-right">SKUs</th>
                      <th className="px-3 py-2 text-right">Recv / Open POs</th>
                      <th className="px-3 py-2 text-right">{t("suppliers.onTime")}</th>
                      <th className="px-3 py-2 text-right">{t("suppliers.inFull")}</th>
                      <th className="px-3 py-2 text-right">{t("suppliers.otif")}</th>
                      <th className="px-3 py-2 text-right">{t("suppliers.avgDelay")}</th>
                      <th className="px-3 py-2 text-right">Avg LT</th>
                      <th className="px-3 py-2 text-right">{t("suppliers.totalSpend")}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {(scorecardQuery.data ?? []).map((sc) => {
                      const otif = sc.otif_rate_pct;
                      const badgeCls =
                        otif === null
                          ? "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                          : otif >= 90
                          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                          : otif >= 75
                          ? "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                          : "bg-red-100 text-red-800 dark:bg-red-950/60 dark:text-red-300";
                      return (
                        <tr key={sc.supplier_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                          <td className="px-3 py-2">
                            <span className="font-mono font-semibold">{sc.supplier_code}</span>{" "}
                            <span className="text-slate-700 dark:text-slate-300">{sc.supplier_name}</span>
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">{sc.active_sku_count}</td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {sc.total_received_pos} / {sc.open_pos}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {sc.on_time_rate_pct !== null ? `${sc.on_time_rate_pct.toFixed(1)}%` : "—"}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {sc.in_full_rate_pct !== null ? `${sc.in_full_rate_pct.toFixed(1)}%` : "—"}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${badgeCls}`}>
                              {otif !== null ? `${otif.toFixed(1)}%` : "—"}
                            </span>
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {sc.avg_delay_days !== null ? `${sc.avg_delay_days.toFixed(1)}d` : "—"}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {sc.avg_actual_lead_time !== null
                              ? `${sc.avg_actual_lead_time.toFixed(1)}d`
                              : `${sc.default_lead_time_days}d`}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums font-medium">
                            {formatCurrency(sc.total_spend, currencyCode, locale)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
        {tab === "sourcing" && (
          <div className="mt-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <select
                value={srcProdId}
                onChange={(e) => setSrcProdId(Number(e.target.value))}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
              >
                {(prodsQuery.data?.items ?? []).map((p) => (
                  <option key={p.product_id} value={p.product_id}>
                    {p.sku_code} — {p.product_name}
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={!canWrite}
                onClick={() => setSrcModalOpen(true)}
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
          </div>
        )}

        {tab === "warehouses" && (
          <div className="mt-4 space-y-3">
            <div className="flex justify-end">
              <button
                type="button"
                disabled={!canWrite}
                onClick={openNewWh}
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
                              onClick={() => openEditWh(w)}
                              className="rounded border border-slate-300 p-1 hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
                            >
                              <Edit2 className="h-3 w-3" />
                            </button>
                            {w.is_active && !w.is_default && (
                              <button
                                type="button"
                                disabled={!canWrite}
                                onClick={() => handleDeactivateWh(w)}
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
          </div>
        )}

        {tab === "promos" && (
          <div className="mt-4 space-y-3">
            <div className="flex justify-end">
              <button
                type="button"
                disabled={!canWrite}
                onClick={openNewPromo}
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
                              onClick={() => openEditPromo(ev)}
                              className="rounded border border-slate-300 p-1 hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
                            >
                              <Edit2 className="h-3 w-3" />
                            </button>
                            {ev.is_active && (
                              <button
                                type="button"
                                disabled={!canWrite}
                                onClick={() => handleDeactivatePromo(ev)}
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
          </div>
        )}
      </div>

      {srcModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold">{t("sourcing.addOffer")}</h3>
            <div className="mt-3 space-y-3 text-xs">
              <div>
                <label className="block font-medium">Supplier</label>
                <select
                  value={srcSupId}
                  onChange={(e) => setSrcSupId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                >
                  <option value="">Select supplier...</option>
                  {(supsQuery.data ?? []).filter((s) => s.is_active).map((s) => (
                    <option key={s.supplier_id} value={String(s.supplier_id)}>
                      {s.supplier_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block font-medium">Unit Cost</label>
                  <input type="number" step="0.01" value={srcCost} onChange={(e) => setSrcCost(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
                </div>
                <div>
                  <label className="block font-medium">LT (d)</label>
                  <input type="number" min={1} max={45} value={srcLt} onChange={(e) => setSrcLt(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
                </div>
                <div>
                  <label className="block font-medium">MOQ</label>
                  <input type="number" min={1} value={srcMoq} onChange={(e) => setSrcMoq(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block font-medium">Break Min Qty</label>
                  <input type="number" min={0} value={srcTierMin} onChange={(e) => setSrcTierMin(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
                </div>
                <div>
                  <label className="block font-medium">Discount %</label>
                  <input type="number" min={0} max={50} step="0.5" value={srcTierDisc} onChange={(e) => setSrcTierDisc(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800" />
                </div>
              </div>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={srcPrimary} onChange={(e) => setSrcPrimary(e.target.checked)} />
                Primary Supplier
              </label>
            </div>
            <div className="mt-4 flex justify-end gap-2 text-xs">
              <button type="button" onClick={() => setSrcModalOpen(false)} className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700">
                {t("common.cancel")}
              </button>
              <button type="button" disabled={!srcSupId} onClick={saveSourcingOffer} className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white disabled:opacity-50">
                {t("common.save")}
              </button>
            </div>
          </div>
        </div>
      )}

      {whModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold">{editingWh ? "Edit Warehouse" : "New Warehouse"}</h3>
            <div className="mt-3 space-y-3 text-xs">
              <div>
                <label className="block font-medium">Code</label>
                <input
                  value={whCode}
                  onChange={(e) => setWhCode(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Name</label>
                <input
                  value={whName}
                  onChange={(e) => setWhName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Region</label>
                <input
                  value={whRegion}
                  onChange={(e) => setWhRegion(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={whDefault}
                  onChange={(e) => setWhDefault(e.target.checked)}
                />
                Default Warehouse
              </label>
            </div>
            <div className="mt-4 flex justify-end gap-2 text-xs">
              <button
                type="button"
                onClick={() => setWhModalOpen(false)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                onClick={saveWh}
                className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white"
              >
                {t("common.save")}
              </button>
            </div>
          </div>
        </div>
      )}

      {promoModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold">{editingPromo ? "Edit Event" : "New Promo / Holiday"}</h3>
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
                    {(catsQuery.data ?? []).map((c) => (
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
                    {(prodsQuery.data?.items ?? []).map((p) => (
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
                onClick={() => setPromoModalOpen(false)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                onClick={savePromo}
                className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white"
              >
                {t("common.save")}
              </button>
            </div>
          </div>
        </div>
      )}

      {supModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold">
              {editingSup ? "Edit Supplier" : "New Supplier"}
            </h3>
            <div className="mt-3 space-y-3 text-xs">
              <div>
                <label className="block font-medium">Code</label>
                <input
                  value={supCode}
                  onChange={(e) => setSupCode(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Name</label>
                <input
                  value={supName}
                  onChange={(e) => setSupName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Contact Email</label>
                <input
                  type="email"
                  value={supEmail}
                  onChange={(e) => setSupEmail(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Contact Phone</label>
                <input
                  value={supPhone}
                  onChange={(e) => setSupPhone(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Default Lead Time (days)</label>
                <input
                  type="number"
                  min={1}
                  max={45}
                  value={supLt}
                  onChange={(e) => setSupLt(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
            </div>
            <div className="mt-4 flex justify-end gap-2 text-xs">
              <button
                type="button"
                onClick={() => setSupModalOpen(false)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                onClick={saveSupplier}
                className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white"
              >
                {t("common.save")}
              </button>
            </div>
          </div>
        </div>
      )}

      {catModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold">
              {editingCat ? "Edit Category" : "New Category"}
            </h3>
            <div className="mt-3 space-y-3 text-xs">
              <div>
                <label className="block font-medium">Code</label>
                <input
                  value={catCode}
                  onChange={(e) => setCatCode(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Name</label>
                <input
                  value={catName}
                  onChange={(e) => setCatName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Description</label>
                <input
                  value={catDesc}
                  onChange={(e) => setCatDesc(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
            </div>
            <div className="mt-4 flex justify-end gap-2 text-xs">
              <button
                type="button"
                onClick={() => setCatModalOpen(false)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                onClick={saveCategory}
                className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white"
              >
                {t("common.save")}
              </button>
            </div>
          </div>
        </div>
      )}

      {prodModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-lg rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900">
            <h3 className="text-sm font-bold">{editingProd ? "Edit SKU" : "New SKU"}</h3>
            <div className="mt-3 grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block font-medium">SKU Code</label>
                <input
                  value={pSku}
                  onChange={(e) => setPSku(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Category</label>
                <select
                  value={pCatId}
                  onChange={(e) => setPCatId(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                >
                  {(catsQuery.data ?? [])
                    .filter((c) => c.is_active)
                    .map((c) => (
                      <option key={c.category_id} value={c.category_id}>
                        {c.name}
                      </option>
                    ))}
                </select>
              </div>
              <div className="col-span-2">
                <label className="block font-medium">Product Name</label>
                <input
                  value={pName}
                  onChange={(e) => setPName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div className="col-span-2">
                <label className="block font-medium">{t("suppliers.tabTitle")}</label>
                <select
                  value={pSupplierId}
                  onChange={(e) => setPSupplierId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                >
                  <option value="">—</option>
                  {(supsQuery.data ?? [])
                    .filter((s) => s.is_active)
                    .map((s) => (
                      <option key={s.supplier_id} value={String(s.supplier_id)}>
                        {s.supplier_name}
                      </option>
                    ))}
                </select>
              </div>
              <div>
                <label className="block font-medium">Unit Cost</label>
                <input
                  type="number"
                  step="0.01"
                  value={pCost}
                  onChange={(e) => setPCost(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Selling Price</label>
                <input
                  type="number"
                  step="0.01"
                  value={pPrice}
                  onChange={(e) => setPPrice(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Current Stock</label>
                <input
                  type="number"
                  value={pStock}
                  onChange={(e) => setPStock(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Lead Time (days)</label>
                <input
                  type="number"
                  min={1}
                  max={45}
                  value={pLt}
                  onChange={(e) => setPLt(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">MOQ</label>
                <input
                  type="number"
                  min={1}
                  value={pMoq}
                  onChange={(e) => setPMoq(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="block font-medium">Pack Size (Multiple)</label>
                <input
                  type="number"
                  min={1}
                  value={pMult}
                  onChange={(e) => setPMult(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
            </div>
            <div className="mt-4 flex justify-end gap-2 text-xs">
              <button
                type="button"
                onClick={() => setProdModalOpen(false)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 dark:border-slate-700"
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                onClick={saveProduct}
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
