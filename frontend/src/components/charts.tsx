/**
 * Chart conventions (light surface): recessive grid #e7e7e7, axis ink #666666,
 * 2px lines, 4px rounded bar ends, categorical slots in fixed order
 * (#257de0, #f47230, #00b894), tooltips on every chart, legend when >= 2 series.
 */
import type { ReactNode } from "react";
import type { TooltipProps } from "recharts";

export const SERIES = ["#257de0", "#f47230", "#00b894"];
export const GRID = "#e7e7e7";
export const AXIS = "#666666";
export const axisProps = { stroke: "#c2c2c2", tick: { fill: AXIS, fontSize: 11 }, tickLine: false } as const;

export function ChartTooltip({ active, payload, label, format }: TooltipProps<number, string> & { format?: (v: number, name: string) => string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-ink-200 bg-white px-3 py-2 text-xs shadow-floating">
      {label !== undefined && <p className="mb-1 font-medium text-ink-900">{label}</p>}
      {payload.map((p) => (
        <p key={String(p.dataKey)} className="flex items-center gap-2 text-ink-700">
          <span className="h-2 w-2 rounded-full" style={{ background: p.color }} aria-hidden />
          <span>{p.name}</span>
          <span className="ml-auto pl-3 font-mono tabular-nums text-ink-900">{format ? format(Number(p.value), String(p.name)) : p.value}</span>
        </p>
      ))}
    </div>
  );
}

export function Legend({ items }: { items: [string, string][] }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-600">
      {items.map(([label, color]) => (
        <span key={label} className="flex items-center gap-1.5">
          <span className="h-0.5 w-3.5 rounded" style={{ background: color }} aria-hidden />
          {label}
        </span>
      ))}
    </div>
  );
}

/** Accessible table view that sits behind every chart. */
export function DataTable({ caption, columns, rows }: { caption: string; columns: string[]; rows: ReactNode[][] }) {
  return (
    <details className="group border-t border-ink-100 px-5 py-2 text-xs">
      <summary className="cursor-pointer select-none rounded py-1 text-ink-500 hover:text-ink-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500">Show data table</summary>
      <div className="max-h-64 overflow-auto">
        <table className="mt-2 w-full">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr>{columns.map((c) => <th key={c} scope="col" className="py-1 pr-3 text-left font-medium text-ink-500">{c}</th>)}</tr>
          </thead>
          <tbody className="font-mono tabular-nums text-ink-800">
            {rows.map((r, i) => <tr key={i} className="border-t border-ink-100">{r.map((v, j) => <td key={j} className="py-1 pr-3">{v}</td>)}</tr>)}
          </tbody>
        </table>
      </div>
    </details>
  );
}
