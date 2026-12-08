import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { ArrowLeft, CheckCircle2, Leaf, Plane, Ship, TrainFront, Truck } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import NetworkMap from "../components/NetworkMap";
import { Button, Card, ErrorState, RiskBadge, SimulatedTag, Spinner, StatusPill } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDateTime, fmtKg, fmtPct, fmtRelative, fmtUsd, GRACE_HOURS, hoursBetween, titleCase } from "../lib/format";
import { useStream } from "../lib/stream";
import type { Hub, MitigationOption, ShipmentDetail as Detail } from "../lib/types";

const MODE_ICON = { air: Plane, ocean: Ship, road: Truck, rail: TrainFront };

function RiskPanel({ s }: { s: Detail }) {
  const max = Math.max(0.01, ...s.risk_factors.map((f) => Math.abs(f.impact)));
  return (
    <Card title="Delay risk" subtitle={s.last_scored_at ? `Scored ${fmtDateTime(s.last_scored_at)}` : undefined}>
      <div className="px-5 py-4">
        <div className="flex items-end justify-between">
          <p className="font-display text-[40px] font-semibold leading-none tracking-[-0.03em] tabular-nums text-ink-900">{fmtPct(s.risk_score)}</p>
          <RiskBadge band={s.risk_band} />
        </div>
        <p className="mt-2 text-xs leading-5 text-ink-500">
          Probability of arriving more than {GRACE_HOURS[s.service_level]} h after the promised time ({s.service_level} grace window).
        </p>
        {s.risk_factors.length > 0 ? (
          <>
            <p className="mt-4 text-[11px] font-medium uppercase tracking-[0.08em] text-ink-500">What drives it</p>
            <ul className="mt-2 space-y-2.5">
              {s.risk_factors.map((f) => (
                <li key={f.factor}>
                  <div className="flex justify-between gap-2 text-xs">
                    <span className="text-ink-700">{f.label}</span>
                    <span className="font-mono tabular-nums text-ink-900">{f.impact > 0 ? "+" : ""}{(f.impact * 100).toFixed(0)} pts</span>
                  </div>
                  <div className="mt-1 h-1.5 rounded-full bg-ink-100">
                    <div className={clsx("h-1.5 rounded-full", f.impact > 0 ? "bg-status-serious" : "bg-status-good")} style={{ width: `${(Math.abs(f.impact) / max) * 100}%` }} />
                  </div>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[11px] leading-4 text-ink-400">Points show how much the risk would fall if that factor were at a typical level.</p>
          </>
        ) : (
          <p className="mt-4 text-xs text-ink-500">{s.status === "delivered" ? "Shipment is closed." : "No single factor stands out at this risk level."}</p>
        )}
      </div>
    </Card>
  );
}

function Planner({ s }: { s: Detail }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [w, setW] = useState({ weight_time: 0.5, weight_cost: 0.3, weight_co2: 0.2 });
  const [applied, setApplied] = useState<string | null>(null);
  const opts = useQuery({
    queryKey: ["mitigation", s.id, w],
    queryFn: () => api<{ options: MitigationOption[] }>(`/shipments/${s.id}/mitigation-options`, { method: "POST", json: w }),
    retry: false,
  });
  const apply = useMutation({
    mutationFn: (option_id: string) => api<MitigationOption>(`/shipments/${s.id}/mitigate`, { method: "POST", json: { ...w, option_id } }),
    onSuccess: (r) => {
      setApplied(r.title);
      qc.invalidateQueries({ queryKey: ["shipment", s.tracking_no] });
      qc.invalidateQueries({ queryKey: ["mitigation", s.id] });
      qc.invalidateQueries({ queryKey: ["exceptions"] });
    },
  });

  const slider = (key: keyof typeof w, label: string) => (
    <label className="block min-w-[130px] flex-1 text-xs text-ink-600">
      <span className="flex justify-between"><span>{label}</span><span className="font-mono tabular-nums">{Math.round(w[key] * 100)}</span></span>
      <input type="range" min={0} max={1} step={0.1} value={w[key]} onChange={(e) => setW({ ...w, [key]: Number(e.target.value) })} className="mt-1 w-full accent-signal-700" />
    </label>
  );

  return (
    <Card title="Recovery planner" subtitle="Options are re-planned from the shipment's next hub and scored by the same risk model.">
      <div className="flex flex-wrap gap-4 border-b border-ink-100 px-5 py-3">
        {slider("weight_time", "Weight on arrival time")}
        {slider("weight_cost", "Weight on cost")}
        {slider("weight_co2", "Weight on CO2e")}
      </div>
      {applied && (
        <p role="status" className="flex items-center gap-2 border-b border-ink-100 bg-[#e9f7eb] px-5 py-2.5 text-sm text-status-goodText">
          <CheckCircle2 className="h-4 w-4" aria-hidden /> Applied: {applied}
        </p>
      )}
      {apply.isError && <p role="alert" className="border-b border-ink-100 bg-[#fdf1f1] px-5 py-2.5 text-sm text-[#a12627]">{(apply.error as Error).message}</p>}
      {opts.isLoading ? (
        <Spinner label="Planning options" />
      ) : opts.isError ? (
        <p className="px-5 py-8 text-center text-sm text-ink-500">{opts.error instanceof ApiError && opts.error.status === 409 ? opts.error.message : "Could not plan options."}</p>
      ) : (
        <ul className="divide-y divide-ink-100">
          {opts.data?.options.map((o) => (
            <li key={o.id} className={clsx("grid gap-3 px-5 py-3.5 md:grid-cols-[1fr_auto]", o.recommended && "bg-signal-50/60")}>
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-ink-900">
                  {o.title}
                  {o.recommended && <span className="rounded bg-signal-700 px-1.5 py-px text-[10px] font-medium uppercase tracking-wider text-white">Recommended</span>}
                  {o.pareto && !o.recommended && <span className="rounded border border-ink-200 px-1.5 py-px text-[10px] uppercase tracking-wider text-ink-500" title="No other option is better on risk, cost and CO2e at once">Pareto</span>}
                </p>
                <p className="mt-0.5 text-xs leading-5 text-ink-500">{o.description}</p>
                <p className="mt-1 truncate font-mono text-[11px] text-ink-400">{o.route.join("  ")}</p>
              </div>
              <div className="flex items-center gap-5 text-xs">
                <div><p className="text-ink-400">Risk</p><p className="font-mono tabular-nums text-ink-900">{fmtPct(o.risk)}</p></div>
                <div><p className="text-ink-400">Arrives in</p><p className="font-mono tabular-nums text-ink-900">{o.eta_hours.toFixed(0)} h</p></div>
                <div><p className="text-ink-400">Cost</p><p className="font-mono tabular-nums text-ink-900">{o.cost_delta_usd >= 0 ? "+" : ""}{fmtUsd(o.cost_delta_usd)}</p></div>
                <div><p className="flex items-center gap-1 text-ink-400"><Leaf className="h-3 w-3" aria-hidden />CO2e</p><p className="font-mono tabular-nums text-ink-900">{o.co2e_delta_kg >= 0 ? "+" : ""}{o.co2e_delta_kg.toFixed(0)} kg</p></div>
                {o.id !== "keep" && can("admin", "controller") && (
                  <Button size="sm" variant={o.recommended ? "primary" : "secondary"} loading={apply.isPending && apply.variables === o.id} onClick={() => apply.mutate(o.id)}>Apply</Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
      {opts.data && opts.data.options.length === 1 && (
        <p className="border-t border-ink-100 px-5 py-2.5 text-xs leading-5 text-ink-500">
          No alternative from the next hub beats the current plan on risk or arrival time. Consider informing the customer or escalating with the carrier.
        </p>
      )}
      {!can("admin", "controller") && <p className="border-t border-ink-100 px-5 py-2.5 text-xs text-ink-500">Your analyst role can compare options. Applying one needs a controller.</p>}
    </Card>
  );
}

export default function ShipmentDetail() {
  const { ref = "" } = useParams();
  const { simNow } = useStream();
  const q = useQuery({ queryKey: ["shipment", ref], queryFn: () => api<Detail>(`/shipments/${ref}`), meta: { live: true } });
  const hubs = useQuery({ queryKey: ["hubs"], queryFn: () => api<Hub[]>("/network/hubs") });

  if (q.isError) return <Card><ErrorState error={q.error} onRetry={() => q.refetch()} /></Card>;
  if (!q.data) return <Spinner />;
  const s = q.data;
  const live = s.status !== "delivered";
  const slip = s.predicted_eta ? hoursBetween(s.promised_eta, s.predicted_eta) : 0;

  return (
    <div className="animate-rise space-y-4">
      <Link to="/shipments" className="inline-flex items-center gap-1 rounded text-xs font-medium text-ink-500 hover:text-ink-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:opacity-70">
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> Shipments
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="font-mono text-[24px] font-medium tracking-[-0.02em] text-ink-900">{s.tracking_no}</h1>
            <StatusPill status={s.status} />
            {s.mitigated && <span className="rounded bg-signal-100 px-1.5 py-0.5 text-[11px] font-medium text-signal-800">Re-planned</span>}
            <SimulatedTag />
          </div>
          <p className="mt-1 text-sm text-ink-500">
            {s.customer} · {titleCase(s.service_level)} · {s.commodity} · {fmtKg(s.weight_kg)} · {fmtUsd(s.value_usd)} declared
          </p>
        </div>
        {s.open_case_id && (
          <Link to={`/exceptions/${s.open_case_id}`} className="rounded-lg border border-[#f1c4c4] bg-[#fdf1f1] px-3 py-2 text-sm font-medium text-[#a12627] transition-colors hover:bg-[#fbe3e3] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:scale-[0.98]">
            Open exception #{s.open_case_id}
          </Link>
        )}
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          ["Promised", fmtDateTime(s.promised_eta), fmtRelative(s.promised_eta, simNow)],
          [live ? "Predicted" : "Delivered", fmtDateTime(live ? s.predicted_eta : s.actual_arrival), live ? (slip > 0.5 ? `${slip.toFixed(1)} h after promise` : "within promise") : s.delay_hours != null && s.delay_hours > 0 ? `${s.delay_hours.toFixed(1)} h after promise` : "on time"],
          ["Cost", fmtUsd(s.cost_usd), `${s.legs.length} legs`],
          ["CO2e", `${s.co2e_kg.toFixed(0)} kg`, s.cross_border ? (s.docs_complete ? "Customs documents complete" : "Customs documents incomplete") : "Domestic"],
        ].map(([label, value, hint]) => (
          <div key={label} className="rounded-xl border border-ink-200/70 bg-white px-4 py-3 shadow-base">
            <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-ink-500">{label}</p>
            <p className="mt-1 text-sm font-medium text-ink-900">{value}</p>
            <p className={clsx("text-xs", String(hint).includes("incomplete") || String(hint).includes("after") ? "text-[#a12627]" : "text-ink-500")}>{hint}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-4 xl:grid-cols-[1fr_340px]">
        <Card title="Route" className="overflow-hidden">
          {hubs.data && <NetworkMap hubs={hubs.data} route={{ legs: s.legs, currentLeg: s.current_leg, delivered: !live }} height={340} />}
          <ol className="divide-y divide-ink-100 border-t border-ink-100">
            {s.legs.map((l, i) => {
              const Icon = MODE_ICON[l.mode];
              const state = !live || i < s.current_leg || (i === s.current_leg && s.status === "at_hub") ? "done" : i === s.current_leg && s.status === "in_transit" ? "active" : "next";
              return (
                <li key={i} className="flex items-center gap-3 px-5 py-2.5 text-sm">
                  <span className={clsx("flex h-7 w-7 shrink-0 items-center justify-center rounded-full", state === "done" ? "bg-ink-100 text-ink-500" : state === "active" ? "bg-signal-700 text-white" : "border border-ink-200 text-ink-500")}>
                    <Icon className="h-3.5 w-3.5" aria-hidden />
                  </span>
                  <span className="font-mono text-xs text-ink-900">{l.from} → {l.to}</span>
                  <span className="hidden text-xs text-ink-500 sm:inline">{l.carrier}</span>
                  <span className="ml-auto text-xs tabular-nums text-ink-500">{l.distance_km.toFixed(0)} km · {l.planned_hours.toFixed(0)} h planned</span>
                </li>
              );
            })}
          </ol>
        </Card>
        <RiskPanel s={s} />
      </div>

      {live && <Planner s={s} />}

      <Card title="Tracking events">
        {s.events.length === 0 ? (
          <p className="px-5 py-6 text-sm text-ink-500">Historical records keep the outcome only, not individual scans.</p>
        ) : (
          <ol className="relative px-5 py-4">
            {[...s.events].reverse().map((e) => (
              <li key={e.id} className="relative flex gap-4 pb-4 pl-5 last:pb-0">
                <span className="absolute left-0 top-1.5 h-2 w-2 rounded-full bg-signal-600 ring-4 ring-signal-50" aria-hidden />
                <span className="absolute left-[3px] top-4 h-[calc(100%-8px)] w-px bg-ink-200" aria-hidden />
                <div>
                  <p className="text-sm text-ink-800">{e.description}</p>
                  <p className="text-xs text-ink-500">{fmtDateTime(e.ts)} {e.hub_code && `· ${e.hub_code}`}</p>
                </div>
              </li>
            ))}
          </ol>
        )}
      </Card>
    </div>
  );
}
