import clsx from "clsx";
import { AlertTriangle, ChevronLeft, ChevronRight, Inbox, Loader2, RefreshCw } from "lucide-react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from "react";
import type { RiskBand } from "../lib/types";
import { ApiError } from "../lib/api";

export function Card({ className, children, title, action, subtitle }: { className?: string; children: ReactNode; title?: ReactNode; subtitle?: ReactNode; action?: ReactNode }) {
  return (
    <section className={clsx("rounded-xl border border-ink-200/70 bg-white shadow-base", className)}>
      {(title || action) && (
        <header className="flex items-start justify-between gap-3 border-b border-ink-100 px-5 py-3.5">
          <div className="min-w-0">
            {title && <h2 className="font-display text-[15px] font-semibold tracking-[-0.01em] text-ink-900">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-ink-500">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

type Variant = "primary" | "secondary" | "ghost" | "danger";
const variants: Record<Variant, string> = {
  primary: "bg-signal-700 text-white shadow-[0_1px_0_rgba(255,255,255,0.15)_inset,0_1px_2px_rgba(6,64,61,0.3)] hover:bg-signal-800 active:bg-signal-900",
  secondary: "bg-white text-ink-800 border border-ink-200 shadow-base hover:border-ink-300 hover:bg-ink-50 active:bg-ink-100",
  ghost: "text-ink-600 hover:bg-ink-100 hover:text-ink-900 active:bg-ink-200",
  danger: "bg-white text-[#b42324] border border-[#f1c4c4] hover:bg-[#fdf1f1] active:bg-[#fbe3e3]",
};

export function Button({ variant = "secondary", size = "md", loading, className, children, disabled, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md"; loading?: boolean }) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={clsx(
        "inline-flex select-none items-center justify-center gap-1.5 rounded-lg font-medium transition-[transform,background-color,border-color,color] duration-150 ease-out",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 focus-visible:ring-offset-2 active:scale-[0.97] disabled:pointer-events-none disabled:opacity-50",
        size === "sm" ? "h-8 px-3 text-xs" : "h-9 px-4 text-sm",
        variants[variant],
        className,
      )}
    >
      {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function Input({ className, ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...rest}
      className={clsx(
        "h-9 w-full rounded-lg border border-ink-200 bg-white px-3 text-sm text-ink-900 placeholder:text-ink-400 transition-[border-color] duration-150",
        "hover:border-ink-300 focus-visible:border-signal-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-200",
        className,
      )}
    />
  );
}

export function Select({ className, children, ...rest }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...rest}
      className={clsx(
        "h-9 rounded-lg border border-ink-200 bg-white pl-3 pr-8 text-sm text-ink-800 transition-[border-color] duration-150",
        "hover:border-ink-300 focus-visible:border-signal-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-200",
        className,
      )}
    >
      {children}
    </select>
  );
}

export function Label({ children, htmlFor }: { children: ReactNode; htmlFor?: string }) {
  return (
    <label htmlFor={htmlFor} className="mb-1 block text-xs font-medium text-ink-600">
      {children}
    </label>
  );
}

const BAND_STYLE: Record<RiskBand, { dot: string; text: string; bg: string; label: string }> = {
  low: { dot: "bg-status-good", text: "text-status-goodText", bg: "bg-[#e9f7eb]", label: "Low" },
  medium: { dot: "bg-status-warning", text: "text-[#7a5500]", bg: "bg-[#fff6df]", label: "Medium" },
  high: { dot: "bg-status-serious", text: "text-[#9a4017]", bg: "bg-[#fdeee6]", label: "High" },
  critical: { dot: "bg-status-critical", text: "text-[#a12627]", bg: "bg-[#fdeaea]", label: "Critical" },
};

/** Status colour always ships with a text label, never colour alone. */
export function RiskBadge({ band, score }: { band: RiskBand; score?: number }) {
  const s = BAND_STYLE[band];
  return (
    <span className={clsx("inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium", s.bg, s.text)}>
      <span className={clsx("h-1.5 w-1.5 rounded-full", s.dot)} aria-hidden />
      {s.label}
      {score !== undefined && <span className="font-mono tabular-nums opacity-80">{Math.round(score * 100)}%</span>}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: string }) {
  const band = (["low", "medium", "high", "critical"].includes(severity) ? severity : "medium") as RiskBand;
  return <RiskBadge band={band} />;
}

const STATUS_TONE: Record<string, string> = {
  booked: "bg-ink-100 text-ink-700",
  in_transit: "bg-[#e6f0fc] text-[#1b4f8f]",
  at_hub: "bg-[#eef0fb] text-[#3f3a8f]",
  customs: "bg-[#fff3df] text-[#7a4b00]",
  out_for_delivery: "bg-signal-50 text-signal-800",
  delivered: "bg-[#e9f7eb] text-status-goodText",
  open: "bg-[#fdeaea] text-[#a12627]",
  acknowledged: "bg-[#fff6df] text-[#7a5500]",
  mitigating: "bg-[#e6f0fc] text-[#1b4f8f]",
  resolved: "bg-[#e9f7eb] text-status-goodText",
  dismissed: "bg-ink-100 text-ink-600",
};

export function StatusPill({ status }: { status: string }) {
  return (
    <span className={clsx("inline-flex whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-medium", STATUS_TONE[status] ?? "bg-ink-100 text-ink-700")}>
      {status.replace(/_/g, " ")}
    </span>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 py-10 text-sm text-ink-500">
      <Loader2 className="h-4 w-4 animate-spin text-signal-700" aria-hidden />
      {label}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx("animate-pulse rounded-md bg-ink-100", className)} />;
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : "Something went wrong";
  const rid = error instanceof ApiError ? error.requestId : undefined;
  return (
    <div role="alert" className="flex flex-col items-center gap-2 px-6 py-10 text-center">
      <AlertTriangle className="h-5 w-5 text-status-critical" aria-hidden />
      <p className="text-sm font-medium text-ink-800">{msg}</p>
      {rid && <p className="font-mono text-[11px] text-ink-400">request {rid}</p>}
      {onRetry && (
        <Button size="sm" onClick={onRetry} className="mt-1">
          <RefreshCw className="h-3.5 w-3.5" aria-hidden /> Retry
        </Button>
      )}
    </div>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="flex flex-col items-center gap-1.5 px-6 py-12 text-center">
      <Inbox className="h-5 w-5 text-ink-300" aria-hidden />
      <p className="text-sm font-medium text-ink-700">{title}</p>
      {hint && <p className="max-w-sm text-xs text-ink-500">{hint}</p>}
    </div>
  );
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  return (
    <div className="flex items-center justify-between border-t border-ink-100 px-4 py-2.5 text-xs text-ink-500">
      <span className="tabular-nums">
        {from}-{to} of {total.toLocaleString()}
      </span>
      <div className="flex items-center gap-1">
        <Button size="sm" variant="ghost" aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          <ChevronLeft className="h-4 w-4" />
        </Button>
        <span className="px-2 tabular-nums">
          Page {page} / {pages}
        </span>
        <Button size="sm" variant="ghost" aria-label="Next page" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          <ChevronRight className="h-4 w-4" />
        </Button>
      </div>
    </div>
  );
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "default" | "alert" }) {
  return (
    <div className="rounded-xl border border-ink-200/70 bg-white px-4 py-3.5 shadow-base">
      <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-ink-500">{label}</p>
      <p className={clsx("mt-1.5 font-display text-[28px] font-semibold leading-none tracking-[-0.03em] tabular-nums", tone === "alert" ? "text-[#a12627]" : "text-ink-900")}>{value}</p>
      {hint && <p className="mt-1.5 text-xs text-ink-500">{hint}</p>}
    </div>
  );
}

export function SimulatedTag() {
  return (
    <span title="All operational data in this product is generated by the simulation engine. It is not real DHL data." className="inline-flex items-center rounded border border-dashed border-ink-300 px-1.5 py-px font-mono text-[10px] uppercase tracking-wider text-ink-500">
      Simulated data
    </span>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="font-display text-[26px] font-semibold tracking-[-0.03em] text-ink-900">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm leading-[1.7] text-ink-500">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Th({ children, className, onClick, sorted }: { children?: ReactNode; className?: string; onClick?: () => void; sorted?: "asc" | "desc" | null }) {
  const content = (
    <>
      {children}
      {sorted && <span aria-hidden className="ml-1 text-signal-700">{sorted === "asc" ? "↑" : "↓"}</span>}
    </>
  );
  return (
    <th scope="col" aria-sort={sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : undefined} className={clsx("whitespace-nowrap px-4 py-2.5 text-left text-[11px] font-medium uppercase tracking-[0.06em] text-ink-500", className)}>
      {onClick ? (
        <button onClick={onClick} className="rounded uppercase tracking-[0.06em] hover:text-ink-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:opacity-70">
          {content}
        </button>
      ) : (
        content
      )}
    </th>
  );
}
