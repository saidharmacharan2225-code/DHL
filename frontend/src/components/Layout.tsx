import clsx from "clsx";
import { Activity, AlertOctagon, BarChart3, Bell, BrainCircuit, CloudLightning, LayoutDashboard, LogOut, Menu, Package, ShieldCheck, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDateTime } from "../lib/format";
import { useStream } from "../lib/stream";
import type { Notification, Page } from "../lib/types";
import { SimulatedTag } from "./ui";

const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/shipments", label: "Shipments", icon: Package },
  { to: "/exceptions", label: "Exceptions", icon: AlertOctagon },
  { to: "/disruptions", label: "Disruptions", icon: CloudLightning },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/models", label: "Risk model", icon: BrainCircuit },
];

function Brand() {
  return (
    <Link to="/" className="flex items-center gap-2.5 rounded-lg px-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500">
      <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden>
        <rect width="32" height="32" rx="8" fill="#172638" />
        <path d="M16 6l8 4v6c0 5-3.4 8.6-8 10-4.6-1.4-8-5-8-10v-6z" fill="none" stroke="#17A79F" strokeWidth="2.4" strokeLinejoin="round" />
        <circle cx="16" cy="15" r="2.6" fill="#17A79F" />
      </svg>
      <div className="leading-tight">
        <p className="font-display text-[15px] font-semibold tracking-[-0.02em] text-white">Sentinel</p>
        <p className="text-[10px] uppercase tracking-[0.16em] text-ink-400">Control tower</p>
      </div>
    </Link>
  );
}

function NavItems({ onNavigate }: { onNavigate?: () => void }) {
  const { can } = useAuth();
  const items = can("admin") ? [...NAV, { to: "/admin", label: "Administration", icon: ShieldCheck }] : NAV;
  return (
    <nav aria-label="Main" className="flex flex-col gap-0.5">
      {items.map(({ to, label, icon: Icon, ...rest }) => (
        <NavLink
          key={to}
          to={to}
          end={"end" in rest}
          onClick={onNavigate}
          className={({ isActive }) =>
            clsx(
              "group flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-[background-color,color] duration-150",
              "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:opacity-80",
              isActive ? "bg-white/[0.08] text-white" : "text-ink-300 hover:bg-white/[0.04] hover:text-white",
            )
          }
        >
          {({ isActive }) => (
            <>
              <Icon className={clsx("h-4 w-4", isActive ? "text-signal-500" : "text-ink-400 group-hover:text-ink-200")} aria-hidden />
              {label}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  );
}

function LiveIndicator() {
  const { status, simNow } = useStream();
  const tone = status === "live" ? "bg-status-good" : status === "connecting" ? "bg-status-warning" : "bg-status-critical";
  return (
    <div className="flex items-center gap-3 text-xs text-ink-600">
      <span className="flex items-center gap-1.5" aria-live="polite">
        <span className="relative flex h-2 w-2">
          {status === "live" && <span className={clsx("absolute inset-0 rounded-full animate-pulseDot", tone)} />}
          <span className={clsx("relative h-2 w-2 rounded-full", tone)} />
        </span>
        <span className="font-medium">{status === "live" ? "Live" : status === "connecting" ? "Connecting" : "Stream offline, retrying"}</span>
      </span>
      {simNow && (
        <span className="hidden font-mono tabular-nums text-ink-500 sm:inline" title="Simulation clock">
          {fmtDateTime(simNow)}
        </span>
      )}
    </div>
  );
}

function Notifications() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const qc = useQueryClient();
  const navigate = useNavigate();
  const count = useQuery({ queryKey: ["notifications", "count"], queryFn: () => api<{ count: number }>("/notifications/unread-count"), refetchInterval: 30000 });
  const list = useQuery({ queryKey: ["notifications", "list"], queryFn: () => api<Page<Notification>>("/notifications?page_size=12"), enabled: open });
  const markAll = useMutation({
    mutationFn: () => api("/notifications/read", { method: "POST", json: [] }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, []);

  const unread = count.data?.count ?? 0;
  return (
    <div className="relative" ref={ref}>
      <button
        aria-label={`Notifications, ${unread} unread`}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="relative flex h-9 w-9 items-center justify-center rounded-lg text-ink-600 transition-[background-color,transform] hover:bg-ink-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:scale-95"
      >
        <Bell className="h-[18px] w-[18px]" aria-hidden />
        {unread > 0 && (
          <span className="absolute right-1 top-1 min-w-[16px] rounded-full bg-status-critical px-1 text-center font-mono text-[10px] leading-4 text-white">{unread > 99 ? "99+" : unread}</span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-[1100] mt-2 w-[360px] max-w-[calc(100vw-2rem)] origin-top-right animate-rise rounded-xl border border-ink-200 bg-white shadow-floating">
          <div className="flex items-center justify-between border-b border-ink-100 px-4 py-2.5">
            <p className="font-display text-sm font-semibold">Notifications</p>
            <button onClick={() => markAll.mutate()} disabled={unread === 0} className="rounded text-xs font-medium text-signal-700 hover:text-signal-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:opacity-70 disabled:text-ink-300">
              Mark all read
            </button>
          </div>
          <ul className="max-h-[420px] overflow-y-auto">
            {list.isLoading && <li className="px-4 py-6 text-center text-xs text-ink-500">Loading</li>}
            {list.data?.items.length === 0 && <li className="px-4 py-6 text-center text-xs text-ink-500">Nothing yet. High and critical exceptions show up here.</li>}
            {list.data?.items.map((n) => (
              <li key={n.id}>
                <button
                  onClick={() => {
                    setOpen(false);
                    if (n.link) navigate(n.link);
                  }}
                  className={clsx("block w-full border-b border-ink-100 px-4 py-2.5 text-left transition-colors hover:bg-ink-50 focus-visible:bg-ink-50 focus-visible:outline-none active:bg-ink-100", !n.read && "bg-signal-50/60")}
                >
                  <p className="flex items-center gap-1.5 text-[13px] font-medium text-ink-900">
                    <span className={clsx("h-1.5 w-1.5 shrink-0 rounded-full", n.level === "critical" ? "bg-status-critical" : "bg-status-serious")} aria-hidden />
                    {n.title}
                  </p>
                  <p className="mt-0.5 line-clamp-2 text-xs leading-5 text-ink-500">{n.body}</p>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export default function Layout() {
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  useEffect(() => setMobileOpen(false), [location.pathname]);

  return (
    <div className="min-h-screen lg:pl-[232px]">
      <aside className="atmosphere fixed inset-y-0 left-0 z-[1000] hidden w-[232px] flex-col px-3 py-5 lg:flex">
        <div className="px-2">
          <Brand />
        </div>
        <div className="mt-8 flex-1">
          <NavItems />
        </div>
        <div className="rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2.5 text-[11px] leading-5 text-ink-400">
          <Activity className="mb-1 h-3.5 w-3.5 text-signal-500" aria-hidden />
          Every shipment, disruption and outcome here comes from the scenario simulator. None of it is real DHL data.
        </div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-[1200] lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <button aria-label="Close navigation" className="absolute inset-0 bg-ink-950/50" onClick={() => setMobileOpen(false)} />
          <div className="atmosphere absolute inset-y-0 left-0 w-[260px] animate-rise px-3 py-5">
            <div className="flex items-center justify-between px-2">
              <Brand />
              <button aria-label="Close navigation" onClick={() => setMobileOpen(false)} className="rounded-lg p-1.5 text-ink-300 hover:bg-white/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:scale-95">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="mt-8">
              <NavItems onNavigate={() => setMobileOpen(false)} />
            </div>
          </div>
        </div>
      )}

      <header className="sticky top-0 z-[900] flex h-14 items-center justify-between gap-3 border-b border-ink-200/70 bg-paper/85 px-4 backdrop-blur-md sm:px-6">
        <div className="flex items-center gap-3">
          <button aria-label="Open navigation" onClick={() => setMobileOpen(true)} className="rounded-lg p-1.5 text-ink-700 hover:bg-ink-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:scale-95 lg:hidden">
            <Menu className="h-5 w-5" />
          </button>
          <LiveIndicator />
          <span className="hidden md:inline-flex">
            <SimulatedTag />
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          <Notifications />
          <div className="ml-1 hidden text-right leading-tight sm:block">
            <p className="text-[13px] font-medium text-ink-900">{user?.full_name}</p>
            <p className="text-[11px] capitalize text-ink-500">{user?.role}</p>
          </div>
          <button aria-label="Sign out" title="Sign out" onClick={logout} className="ml-1 flex h-9 w-9 items-center justify-center rounded-lg text-ink-600 transition-[background-color,transform] hover:bg-ink-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:scale-95">
            <LogOut className="h-[18px] w-[18px]" aria-hidden />
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-[1440px] px-4 py-6 sm:px-6 lg:px-8">
        <Outlet />
      </main>
    </div>
  );
}
