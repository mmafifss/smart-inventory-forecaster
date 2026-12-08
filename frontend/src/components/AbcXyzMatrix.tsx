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
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            ABC-XYZ Segmentation Matrix
          </h2>
          <p className="text-xs text-slate-500">
            Click a cell to filter the restock table (click again to clear)
          </p>
        </div>
        {selectedCell && (
          <button
            type="button"
            onClick={() => onSelectCell(null)}
            className="rounded-md border border-slate-300 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Clear ({selectedCell})
          </button>
        )}
      </div>

      <div className="mt-4 overflow-x-auto">
        <div className="grid min-w-[260px] grid-cols-[auto_1fr_1fr_1fr] gap-2 text-center">
          <div />
          {COLS.map((col) => (
            <div key={col} className="text-xs font-semibold text-slate-500">
              {col}
            </div>
          ))}

          {ROWS.map((row) => (
            <div key={row} className="contents">
              <div className="flex items-center justify-center pr-1 text-xs font-semibold text-slate-500">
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
                const bgAlpha = 0.08 + intensity * 0.45;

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
                        ? "border-blue-700 ring-2 ring-blue-500"
                        : "border-slate-200 hover:border-blue-400"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-slate-900">{code}</span>
                      <span className="text-xs font-semibold text-slate-700">
                        {cell.sku_count} SKU{cell.sku_count === 1 ? "" : "s"}
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-slate-700">
                      {cell.revenue_share_pct.toFixed(1)}% rev
                    </div>
                  </button>
                );
              })}
            </div>
          ))}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 border-t border-slate-100 pt-2.5 text-[11px] text-slate-500">
        <span>
          <strong>A/B/C:</strong> High / Med / Low revenue
        </span>
        <span>
          <strong>X/Y/Z:</strong> Stable / Seasonal / Erratic demand
        </span>
      </div>
    </div>
  );
}
