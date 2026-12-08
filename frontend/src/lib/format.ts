import type { PlannedItemOut, ProductItem } from "../types/api";

const CURRENCY_CODE = import.meta.env.VITE_CURRENCY_CODE || "USD";

const currencyFormatter = new Intl.NumberFormat(undefined, {
  style: "currency",
  currency: CURRENCY_CODE,
  maximumFractionDigits: 2,
});

const numberFormatter = new Intl.NumberFormat(undefined, {
  maximumFractionDigits: 2,
});

export function formatCurrency(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return currencyFormatter.format(value);
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return numberFormatter.format(value);
}

function escapeCsvCell(val: string | number | null | undefined): string {
  const s = val === null || val === undefined ? "" : String(val);
  if (s.includes(",") || s.includes('"') || s.includes("\n") || s.includes("\r")) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

export function buildPurchaseOrderCsv(items: ProductItem[]): string {
  const headers = [
    "sku_code",
    "product_name",
    "category",
    "abc_xyz",
    "current_stock",
    "on_order_qty",
    "reorder_point",
    "recommended_order_qty",
    "unit_cost",
    "estimated_cost",
    "lead_time_days",
    "risk_status",
  ];

  const rows = items.map((item) => {
    const qty = item.recommended_order_qty ?? 0;
    const estCost = (qty * item.unit_cost).toFixed(2);
    const abcXyz = `${item.abc_class ?? ""}${item.xyz_class ?? ""}`;
    return [
      item.sku_code,
      item.product_name,
      item.category,
      abcXyz,
      item.current_stock,
      item.on_order_qty,
      item.reorder_point ?? 0,
      qty,
      item.unit_cost.toFixed(2),
      estCost,
      item.lead_time_days,
      item.risk_status ?? "",
    ]
      .map(escapeCsvCell)
      .join(",");
  });

  // Prepend UTF-8 BOM for Excel compatibility
  return "\uFEFF" + [headers.join(","), ...rows].join("\r\n");
}

export function buildApprovedPlanCsv(items: PlannedItemOut[]): string {
  const headers = [
    "sku_code",
    "product_name",
    "category",
    "abc_xyz",
    "current_stock",
    "on_order_qty",
    "reorder_point",
    "recommended_order_qty",
    "unit_cost",
    "estimated_cost",
    "lead_time_days",
    "risk_status",
    "approved_qty",
    "is_partial",
  ];

  const rows = items.map((item) => {
    const qty = item.approved_qty ?? item.recommended_order_qty;
    const estCost = (qty * item.unit_cost).toFixed(2);
    const abcXyz = `${item.abc_class ?? ""}${item.xyz_class ?? ""}`;
    return [
      item.sku_code,
      item.product_name,
      item.category,
      abcXyz,
      item.current_stock,
      item.on_order_qty,
      item.reorder_point,
      item.recommended_order_qty,
      item.unit_cost.toFixed(2),
      estCost,
      item.lead_time_days,
      item.risk_status,
      qty,
      item.is_partial ? "true" : "false",
    ]
      .map(escapeCsvCell)
      .join(",");
  });

  return "\uFEFF" + [headers.join(","), ...rows].join("\r\n");
}
