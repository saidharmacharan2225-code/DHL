const usd0 = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });
const int = new Intl.NumberFormat("en-US");

export const fmtUsd = (v: number) => usd0.format(v);
export const fmtCompactUsd = (v: number) => "$" + compact.format(v);
export const fmtInt = (v: number) => int.format(Math.round(v));
export const fmtPct = (v: number | null | undefined, digits = 0) => (v == null ? "n/a" : `${(v * 100).toFixed(digits)}%`);
export const fmtKg = (v: number) => (v >= 1000 ? `${(v / 1000).toFixed(1)} t` : `${v.toFixed(v < 10 ? 1 : 0)} kg`);

// API timestamps are naive UTC (shipments use the simulation clock, case workflow the real clock).
const asUtc = (iso: string) => new Date(iso.endsWith("Z") ? iso : iso + "Z");

export const fmtDateTime = (iso: string | null | undefined) =>
  iso
    ? asUtc(iso).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }) + " UTC"
    : "n/a";

export const fmtDate = (iso: string) => asUtc(iso).toLocaleDateString("en-GB", { day: "2-digit", month: "short", timeZone: "UTC" });

export function fmtRelative(iso: string, nowIso: string | null): string {
  if (!nowIso) return fmtDateTime(iso);
  const h = (asUtc(iso).getTime() - asUtc(nowIso).getTime()) / 3_600_000;
  const abs = Math.abs(h);
  const txt = abs < 1 ? `${Math.round(abs * 60)} min` : abs < 48 ? `${abs.toFixed(abs < 10 ? 1 : 0)} h` : `${(abs / 24).toFixed(1)} d`;
  return h >= 0 ? `in ${txt}` : `${txt} ago`;
}

export const hoursBetween = (a: string, b: string) => (asUtc(b).getTime() - asUtc(a).getTime()) / 3_600_000;

export const titleCase = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

/** Mirrors the backend grace windows (app/sim/groundtruth.py). */
export const GRACE_HOURS: Record<string, number> = { express: 3, standard: 6, economy: 12 };

export const CAUSE_LABEL: Record<string, string> = {
  congestion: "Hub congestion",
  disruption: "Disruption",
  customs: "Customs",
  schedule_slip: "Schedule slip",
  carrier: "Carrier reliability",
  capacity: "Capacity",
};
