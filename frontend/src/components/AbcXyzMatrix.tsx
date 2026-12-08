import { useI18n } from "../i18n";
import type { AbcXyzCell } from "../types/api";
import { CardSkeleton } from "./Skeleton";

interface Props {
  matrix?: AbcXyzCell[];
  selectedCell: string | null;
  onSelectCell: (cell: string | null) => void;
  isLoading: boolean;
}

const ROWS = ["A", "B", "C"] as const;
const COLS = ["X", "Y", "Z"] as const;

export function AbcXyzMatrix({
  matrix,
  selectedCell,
  onSelectCell,
  isLoading,
}: Props) {
  const { t } = useI18n();
  if (isLoading) {
    return <CardSkeleton className="h-80" />;
  }

  const byCell = new Map<string, AbcXyzCell>();
  (matrix ?? []).forEach((c) => byCell.set(c.cell, c));

  const maxShare = Math.max(
    1,
    ...(matrix ?? []).map((c) => c.revenue_share_pct)
  );

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            {t("matrix.title")}
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {t("matrix.subtitle")}
          </p>
        </div>
        {selectedCell && (
          <button
            type="button"
            onClick={() => onSelectCell(null)}
            className="rounded-md border border-slate-300 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            {t("matrix.clear")} ({selectedCell})
          </button>
        )}
      </div>

      <div className="mt-4 overflow-x-auto">
        <div className="grid min-w-[260px] grid-cols-[auto_1fr_1fr_1fr] gap-2 text-center">
          <div />
          {COLS.map((col) => (
            <div key={col} className="text-xs font-semibold text-slate-500 dark:text-slate-400">
              {col}
            </div>
          ))}

          {ROWS.map((row) => (
            <div key={row} className="contents">
              <div className="flex items-center justify-center pr-1 text-xs font-semibold text-slate-500 dark:text-slate-400">
                {row}
              </div>
              {COLS.map((col) => {
                const code = `${row}${col}`;
                const cell = byCell.get(code) ?? {
                  cell: code,
                  sku_count: 0,
                  revenue: 0,
                  revenue_share_pct: 0,
                };
                const intensity = Math.min(1, cell.revenue_share_pct / maxShare);
                const isSelected = selectedCell === code;
                const bgAlpha = 0.1 + intensity * 0.45;

                return (
                  <button
                    key={code}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => onSelectCell(isSelected ? null : code)}
                    style={{
                      backgroundColor: `rgba(37, 99, 235, ${bgAlpha.toFixed(2)})`,
                    }}
                    className={`rounded-lg border p-2.5 text-left transition ${
                      isSelected
                        ? "border-blue-700 ring-2 ring-blue-500 dark:border-blue-400"
                        : "border-slate-200 hover:border-blue-400 dark:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-slate-900 dark:text-slate-100">{code}</span>
                      <span className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                        {cell.sku_count} SKU{cell.sku_count === 1 ? "" : "s"}
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-slate-700 dark:text-slate-300">
                      {cell.revenue_share_pct.toFixed(1)}% rev
                    </div>
                  </button>
                );
              })}
            </div>
          ))}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 border-t border-slate-100 pt-2.5 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
        <span>
          <strong>A/B/C:</strong> {t("matrix.abcLegend")}
        </span>
        <span>
          <strong>X/Y/Z:</strong> {t("matrix.xyzLegend")}
        </span>
      </div>
    </div>
  );
}
