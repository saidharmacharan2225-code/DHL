import { useQuery } from "@tanstack/react-query";
import { AlertOctagon, CloudLightning, PackageCheck, Route as RouteIcon, Sparkles } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import NetworkMap from "../components/NetworkMap";
import { Card, ErrorState, PageHeader, RiskBadge, Skeleton, Stat, StatusPill } from "../components/ui";
import { api } from "../lib/api";
import { fmtCompactUsd, fmtInt, fmtPct, fmtRelative } from "../lib/format";
import { useStream } from "../lib/stream";
import type { Case, Disruption, Hub, Overview as OverviewData, Page, ShipmentListItem, StreamMessage } from "../lib/types";

const live = { live: true };

function FeedItem({ m, now }: { m: StreamMessage; now: string | null }) {
  const d = m.data as Record<string, string | number>;
  const map: Record<string, { icon: typeof AlertOctagon; tone: string; text: string; link?: string }> = {
    "exception.opened": { icon: AlertOctagon, tone: "text-status-critical", text: String(d.summary), link: `/exceptions/${d.id}` },
    "disruption.started": { icon: CloudLightning, tone: "text-status-serious", text: `Disruption started: ${d.title}`, link: "/disruptions" },
    "disruption.ended": { icon: CloudLightning, tone: "text-ink-400", text: `Disruption cleared: ${d.title}` },
    "shipment.mitigated": { icon: RouteIcon, tone: "text-signal-700", text: `${d.tracking_no} re-planned (${d.option})`, link: `/shipments/${d.id}` },
    "shipment.event": { icon: PackageCheck, tone: "text-ink-400", text: `${d.tracking_no}: ${d.description}`, link: `/shipments/${d.id}` },
    "model.trained": { icon: Sparkles, tone: "text-series-1", text: `Model ${d.version} trained (ROC AUC ${d.roc_auc})`, link: "/models" },
  };
  const cfg = map[m.type];
  if (!cfg) return null;
  const Icon = cfg.icon;
  const body = (
    <>
      <Icon className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${cfg.tone}`} aria-hidden />
      <span className="min-w-0 flex-1">
        <span className="line-clamp-2 text-[13px] leading-5 text-ink-700">{cfg.text}</span>
        {m.type === "shipment.event" && d.ts && <span className="text-[11px] text-ink-400">{fmtRelative(String(d.ts), now)}</span>}
      </span>
    </>
  );
  return cfg.link ? (
    <Link to={cfg.link} className="flex gap-2.5 rounded-lg px-2 py-1.5 transition-colors hover:bg-ink-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:bg-ink-100">
      {body}
    </Link>
  ) : (
    <div className="flex gap-2.5 px-2 py-1.5">{body}</div>
  );
}

export default function Overview() {
  const navigate = useNavigate();
  const { feed, simNow } = useStream();
  const overview = useQuery({ queryKey: ["overview"], queryFn: () => api<OverviewData>("/analytics/overview"), meta: live });
  const hubs = useQuery({ queryKey: ["hubs"], queryFn: () => api<Hub[]>("/network/hubs"), meta: live });
  const disruptions = useQuery({ queryKey: ["disruptions", "active"], queryFn: () => api<Disruption[]>("/disruptions?active=true") });
  const atRisk = useQuery({
    queryKey: ["shipments", "at-risk"],
    queryFn: () => api<Page<ShipmentListItem>>("/shipments?scope=live&status=active&risk_band=high,critical&page_size=8&sort=risk"),
    meta: live,
  });
  const cases = useQuery({ queryKey: ["exceptions", "overview"], queryFn: () => api<Page<Case>>("/exceptions?status=active&page_size=200") });
  const activeShipments = useQuery({
    queryKey: ["shipments", "active-load"],
    queryFn: () => api<Page<ShipmentListItem>>("/shipments?scope=live&status=active&page_size=200"),
    meta: live,
  });

  const load: Record<string, number> = {};
  activeShipments.data?.items.forEach((s) => {
    load[s.origin_code] = (load[s.origin_code] ?? 0) + 1;
    load[s.dest_code] = (load[s.dest_code] ?? 0) + 1;
  });
  const o = overview.data;
  const byCause = (cases.data?.items ?? []).reduce<Record<string, number>>((acc, c) => ({ ...acc, [c.root_cause]: (acc[c.root_cause] ?? 0) + 1 }), {});

  return (
    <div className="animate-rise">
      <PageHeader title="Network overview" description="Live view of every shipment in flight, the hubs they pass through, and where the model expects trouble." />

      {overview.isError ? (
        <Card><ErrorState error={overview.error} onRetry={() => overview.refetch()} /></Card>
      ) : (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          {!o ? (
            Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-[92px] rounded-xl" />)
          ) : (
            <>
              <Stat label="Active shipments" value={fmtInt(o.active_shipments)} hint={`${o.by_status.in_transit ?? 0} moving, ${o.by_status.customs ?? 0} in customs`} />
              <Stat label="At risk" value={fmtInt(o.at_risk)} tone={o.at_risk > 0 ? "alert" : "default"} hint={`Risk at or above ${fmtPct(o.risk_threshold)}`} />
              <Stat label="Value at risk" value={fmtCompactUsd(o.value_at_risk_usd)} hint="Declared cargo value" />
              <Stat label="Open exceptions" value={fmtInt(o.open_exceptions)} tone={o.sla_breached > 0 ? "alert" : "default"} hint={o.sla_breached ? `${o.sla_breached} past SLA, unacknowledged` : "All within SLA"} />
              <Stat label="On time, 30 days" value={fmtPct(o.on_time_rate_30d, 1)} hint={`${fmtInt(o.delivered_30d)} delivered`} />
              <Stat label="CO2e, 30 days" value={`${fmtInt(o.co2e_tonnes_30d)} t`} hint={o.co2e_kg_per_shipment_30d ? `${o.co2e_kg_per_shipment_30d.toFixed(0)} kg per shipment` : undefined} />
            </>
          )}
        </div>
      )}

      <div className="mt-4 grid gap-4 xl:grid-cols-[1fr_340px]">
        <Card title="Hub network" subtitle="Marker size shows active shipment load. Red rings are active disruptions." className="overflow-hidden">
          {hubs.data ? (
            <NetworkMap hubs={hubs.data} disruptions={disruptions.data} load={load} height={420} onHubClick={(code) => navigate(`/shipments?origin=${code}`)} />
          ) : hubs.isError ? (
            <ErrorState error={hubs.error} onRetry={() => hubs.refetch()} />
          ) : (
            <Skeleton className="h-[420px] rounded-none" />
          )}
        </Card>
        <Card title="Live activity" subtitle="Streamed from the simulation engine">
          <div className="h-[420px] overflow-y-auto px-2 py-2" aria-live="polite">
            {feed.length === 0 ? <p className="px-2 py-8 text-center text-xs text-ink-500">Waiting for the next event</p> : feed.slice(0, 40).map((m, i) => <FeedItem key={`${m.emitted_at}-${i}`} m={m} now={simNow} />)}
          </div>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[1fr_340px]">
        <Card title="Highest risk shipments" action={<Link to="/shipments?risk_band=high,critical" className="rounded text-xs font-medium text-signal-700 hover:text-signal-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:opacity-70">View all</Link>}>
          {atRisk.isError ? (
            <ErrorState error={atRisk.error} onRetry={() => atRisk.refetch()} />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <tbody className="divide-y divide-ink-100">
                  {(atRisk.data?.items ?? []).map((s) => (
                    <tr key={s.id} className="cursor-pointer transition-colors hover:bg-ink-50" onClick={() => navigate(`/shipments/${s.tracking_no}`)}>
                      <td className="px-4 py-2.5">
                        <Link to={`/shipments/${s.tracking_no}`} className="rounded font-mono text-[13px] text-ink-900 hover:text-signal-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500" onClick={(e) => e.stopPropagation()}>
                          {s.tracking_no}
                        </Link>
                        <p className="text-xs text-ink-500">{s.customer}</p>
                      </td>
                      <td className="whitespace-nowrap px-4 py-2.5 font-mono text-xs text-ink-700">{s.origin_code} → {s.dest_code}</td>
                      <td className="px-4 py-2.5"><StatusPill status={s.status} /></td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-xs text-ink-500">ETA {fmtRelative(s.predicted_eta ?? s.promised_eta, simNow ?? o?.sim_now ?? null)}</td>
                      <td className="px-4 py-2.5 text-right"><RiskBadge band={s.risk_band} score={s.risk_score} /></td>
                    </tr>
                  ))}
                  {atRisk.data && atRisk.data.items.length === 0 && (
                    <tr><td className="px-4 py-10 text-center text-sm text-ink-500">No high-risk shipments right now.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </Card>
        <Card title="Open exceptions by cause">
          <ul className="space-y-2.5 px-5 py-4">
            {Object.entries(byCause).sort((a, b) => b[1] - a[1]).map(([cause, n]) => {
              const max = Math.max(...Object.values(byCause));
              return (
                <li key={cause}>
                  <Link to={`/exceptions?root_cause=${cause}`} className="block rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500">
                    <div className="flex justify-between text-xs"><span className="capitalize text-ink-700">{cause.replace("_", " ")}</span><span className="font-mono tabular-nums text-ink-900">{n}</span></div>
                    <div className="mt-1 h-1.5 rounded-full bg-ink-100"><div className="h-1.5 rounded-full bg-series-1" style={{ width: `${(n / max) * 100}%` }} /></div>
                  </Link>
                </li>
              );
            })}
            {cases.data && cases.data.items.length === 0 && <li className="py-6 text-center text-xs text-ink-500">No open exceptions</li>}
          </ul>
        </Card>
      </div>
    </div>
  );
}
