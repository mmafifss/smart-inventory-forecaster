import { useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowUp, RotateCcw, Sliders } from "lucide-react";
import { simulateProduct } from "../api/client";
import { formatCurrency } from "../lib/format";
import type { ProductItem, RiskStatus, SimulateResponse } from "../types/api";
import { CardSkeleton, ErrorBanner } from "./Skeleton";

interface Props {
  product?: ProductItem;
  isLoading: boolean;
}

const SERVICE_LEVELS = [
  { label: "90%", z: 1.28 },
  { label: "95%", z: 1.65 },
  { label: "97.5%", z: 1.96 },
  { label: "99%", z: 2.33 },
] as const;

function nearestServiceIdx(abcClass: string | null): number {
  if (abcClass === "A") return 2; // 97.5% -> 1.96
  if (abcClass === "B") return 1; // 95% -> 1.65
  return 0; // 90% -> 1.28
}

function riskBadgeCls(status: RiskStatus): string {
  switch (status) {
    case "CRITICAL":
      return "bg-red-100 text-red-800";
    case "WARNING":
      return "bg-orange-100 text-orange-800";
    case "OVERSTOCK":
      return "bg-amber-100 text-amber-800";
    default:
      return "bg-emerald-100 text-emerald-800";
  }
}

function DeltaArrow({ value }: { value: number }) {
  if (value === 0) return <span className="text-xs text-slate-400">0</span>;
  if (value > 0) {
    return (
      <span className="inline-flex items-center text-xs font-semibold text-amber-700">
        <ArrowUp className="h-3 w-3" />+{value}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center text-xs font-semibold text-emerald-700">
      <ArrowDown className="h-3 w-3" />
      {value}
    </span>
  );
}

export function WhatIfSimulator({ product, isLoading }: Props) {
  const [leadTime, setLeadTime] = useState<number>(7);
  const [leadTimeStd, setLeadTimeStd] = useState<number>(0);
  const [slIdx, setSlIdx] = useState<number>(1);
  const [policy, setPolicy] = useState<"COVERAGE" | "EOQ">("EOQ");
  const [simResult, setSimResult] = useState<SimulateResponse | null>(null);
  const [simError, setSimError] = useState<string | null>(null);
  const [simPending, setSimPending] = useState<boolean>(false);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!product) return;
    const lEff = product.lead_time_mean ?? product.lead_time_days;
    setLeadTime(Math.min(30, Math.max(1, Math.round(lEff))));
    setLeadTimeStd(Math.min(10, Math.max(0, Number((product.lead_time_std ?? 0).toFixed(1)))));
    setSlIdx(nearestServiceIdx(product.abc_class));
    setPolicy(product.order_policy === "COVERAGE" ? "COVERAGE" : "EOQ");
    setSimResult(null);
    setSimError(null);
  }, [product?.product_id]);

  useEffect(() => {
    if (!product) return;
    const zVal = SERVICE_LEVELS[slIdx].z;
    const timer = window.setTimeout(() => {
      abortRef.current?.abort();
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      setSimPending(true);
      setSimError(null);

      simulateProduct(
        product.product_id,
        {
          lead_time_days: leadTime,
          service_level_z: zVal,
          current_stock_override: null,
          lead_time_std_days: leadTimeStd,
          order_policy: policy,
        },
        ctrl.signal
      )
        .then((res) => {
          setSimResult(res);
          setSimPending(false);
        })
        .catch((err: unknown) => {
          if (err instanceof DOMException && err.name === "AbortError") return;
          setSimError(err instanceof Error ? err.message : "Simulation failed");
          setSimPending(false);
        });
    }, 300);

    return () => {
      window.clearTimeout(timer);
    };
  }, [product?.product_id, leadTime, leadTimeStd, slIdx, policy]);

  if (isLoading) {
    return <CardSkeleton className="h-80" />;
  }

  if (!product) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-500 shadow-sm">
        Select a SKU to run What-If simulations.
      </div>
    );
  }

  const handleReset = () => {
    const lEff = product.lead_time_mean ?? product.lead_time_days;
    setLeadTime(Math.min(30, Math.max(1, Math.round(lEff))));
    setLeadTimeStd(Math.min(10, Math.max(0, Number((product.lead_time_std ?? 0).toFixed(1)))));
    setSlIdx(nearestServiceIdx(product.abc_class));
    setPolicy(product.order_policy === "COVERAGE" ? "COVERAGE" : "EOQ");
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Sliders className="h-4 w-4 text-blue-600" />
          <div>
            <h2 className="text-base font-semibold text-slate-900">What-If Simulator</h2>
            <p className="text-xs text-slate-500">{product.sku_code}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={handleReset}
          className="inline-flex items-center gap-1 rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <RotateCcw className="h-3 w-3" />
          Reset
        </button>
      </div>

      <div className="mt-4 space-y-4">
        <div>
          <div className="flex justify-between text-xs font-medium text-slate-700">
            <label htmlFor="sim-lead-time">Supplier Lead Time</label>
            <span>{leadTime} days</span>
          </div>
          <input
            id="sim-lead-time"
            type="range"
            min={1}
            max={30}
            step={1}
            value={leadTime}
            onChange={(e) => setLeadTime(Number(e.target.value))}
            className="mt-1.5 w-full accent-blue-600"
          />
        </div>

        <div>
          <div className="flex justify-between text-xs font-medium text-slate-700">
            <label htmlFor="sim-service-level">Target Service Level</label>
            <span>
              {SERVICE_LEVELS[slIdx].label} (Z = {SERVICE_LEVELS[slIdx].z})
            </span>
          </div>
          <input
            id="sim-service-level"
            type="range"
            min={0}
            max={3}
            step={1}
            value={slIdx}
            onChange={(e) => setSlIdx(Number(e.target.value))}
            className="mt-1.5 w-full accent-blue-600"
          />
          <div className="mt-1 flex justify-between text-[11px] text-slate-400">
            {SERVICE_LEVELS.map((s) => (
              <span key={s.label}>{s.label}</span>
            ))}
          </div>
        </div>
        <div>
          <div className="flex justify-between text-xs font-medium text-slate-700">
            <label htmlFor="sim-lt-std">Lead-Time Variability σ_L</label>
            <span>{leadTimeStd.toFixed(1)} days</span>
          </div>
          <input
            id="sim-lt-std"
            type="range"
            min={0}
            max={10}
            step={0.5}
            value={leadTimeStd}
            onChange={(e) => setLeadTimeStd(Number(e.target.value))}
            className="mt-1.5 w-full accent-blue-600"
          />
        </div>

        <div className="flex items-center justify-between">
          <span className="text-xs font-medium text-slate-700">Order Policy</span>
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs">
            {(["COVERAGE", "EOQ"] as const).map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setPolicy(p)}
                className={`rounded-md px-2.5 py-1 font-medium ${
                  policy === p
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {p}
              </button>
            ))}
          </div>
        </div>
      </div>

      {simError && (
        <div className="mt-3">
          <ErrorBanner message={simError} />
        </div>
      )}

      {simResult && (
        <div className="mt-4 space-y-2 border-t border-slate-100 pt-3 text-sm">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Metric</span>
            <span>Baseline → Simulated (Δ)</span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-700">Safety Stock</span>
            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-500">{simResult.baseline.safety_stock}</span>
              <span className="font-semibold text-slate-900">
                → {simResult.simulated.safety_stock}
              </span>
              <DeltaArrow value={simResult.delta.safety_stock} />
            </div>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-700">Reorder Point</span>
            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-500">{simResult.baseline.reorder_point}</span>
              <span className="font-semibold text-slate-900">
                → {simResult.simulated.reorder_point}
              </span>
              <DeltaArrow value={simResult.delta.reorder_point} />
            </div>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-700">Order Qty</span>
            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-500">
                {simResult.baseline.recommended_order_qty}
              </span>
              <span className="font-semibold text-slate-900">
                → {simResult.simulated.recommended_order_qty}
              </span>
              <DeltaArrow value={simResult.delta.recommended_order_qty} />
            </div>
          </div>

          <div className="flex items-center justify-between pt-1">
            <span className="text-xs font-medium text-slate-700">Risk Status</span>
            <div className="flex items-center gap-1.5">
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${riskBadgeCls(
                  simResult.baseline.risk_status
                )}`}
              >
                {simResult.baseline.risk_status}
              </span>
              <span className="text-xs text-slate-400">→</span>
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${riskBadgeCls(
                  simResult.simulated.risk_status
                )}`}
              >
                {simResult.simulated.risk_status}
              </span>
            </div>
          </div>

          {/* [P2-FE-04] Cost panel */}
          <div className="mt-3 rounded-lg bg-slate-50 p-2.5 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-600">EOQ / Cycle</span>
              <span className="font-semibold text-slate-900">
                {simResult.simulated.eoq} units
                {simResult.simulated.order_cycle_days !== null
                  ? ` (${simResult.simulated.order_cycle_days}d)`
                  : ""}
              </span>
            </div>
            <div className="mt-1 flex items-center justify-between">
              <span className="text-slate-600">Est. Annual Cost</span>
              <div className="flex items-center gap-1.5">
                <span className="font-semibold text-slate-900">
                  {formatCurrency(simResult.simulated.annual_cost_policy)}
                </span>
                {simResult.delta.annual_cost_policy !== 0 && (
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${
                      simResult.delta.annual_cost_policy < 0
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {simResult.delta.annual_cost_policy > 0 ? "+" : ""}
                    {formatCurrency(simResult.delta.annual_cost_policy)}
                  </span>
                )}
              </div>
            </div>
          </div>

          {simPending && (
            <p className="text-right text-[11px] text-slate-400">Updating...</p>
          )}
        </div>
      )}
    </div>
  );
}
