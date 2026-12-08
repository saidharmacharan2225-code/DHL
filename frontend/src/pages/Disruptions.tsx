import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import NetworkMap from "../components/NetworkMap";
import { Button, Card, EmptyState, ErrorState, Input, Label, PageHeader, Select, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDateTime, fmtPct, fmtRelative } from "../lib/format";
import { useStream } from "../lib/stream";
import type { Disruption, Hub } from "../lib/types";

const KINDS = [
  ["weather", "Weather"],
  ["congestion", "Congestion"],
  ["strike", "Labor action"],
  ["customs_outage", "Customs outage"],
  ["capacity", "Capacity shortfall"],
];

function InjectForm({ hubs }: { hubs: Hub[] }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({ kind: "weather", title: "", hub_code: hubs[0]?.code ?? "FRA", severity: 0.7, radius_km: 300, duration_hours: 24, description: "" });
  const [msg, setMsg] = useState<string | null>(null);
  const create = useMutation({
    mutationFn: () => api<Disruption>("/disruptions", { method: "POST", json: { ...form, title: form.title || `${KINDS.find((k) => k[0] === form.kind)?.[1]} at ${form.hub_code}` } }),
    onSuccess: (d) => {
      setMsg(`Created. ${d.affected_hubs.length} hub(s) and ${d.affected_shipments} live shipment(s) in range. Risk scores update on the next tick.`);
      qc.invalidateQueries({ queryKey: ["disruptions"] });
      qc.invalidateQueries({ queryKey: ["hubs"] });
    },
  });
  const set = (k: string, v: string | number) => setForm((f) => ({ ...f, [k]: v }));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setMsg(null);
    create.mutate();
  };
  return (
    <form onSubmit={submit} className="space-y-3 px-5 py-4">
      <div className="grid grid-cols-2 gap-3">
        <div>
          <Label htmlFor="kind">Type</Label>
          <Select id="kind" className="w-full" value={form.kind} onChange={(e) => set("kind", e.target.value)}>
            {KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </Select>
        </div>
        <div>
          <Label htmlFor="hub">Centred on</Label>
          <Select id="hub" className="w-full" value={form.hub_code} onChange={(e) => set("hub_code", e.target.value)}>
            {hubs.map((h) => <option key={h.code} value={h.code}>{h.code} {h.city}</option>)}
          </Select>
        </div>
      </div>
      <div>
        <Label htmlFor="title">Title</Label>
        <Input id="title" maxLength={140} placeholder="e.g. Typhoon warning, Pearl River Delta" value={form.title} onChange={(e) => set("title", e.target.value)} />
      </div>
      <div className="grid grid-cols-3 gap-3">
        <div>
          <Label htmlFor="sev">Severity {fmtPct(form.severity)}</Label>
          <input id="sev" type="range" min={0.05} max={1} step={0.05} value={form.severity} onChange={(e) => set("severity", Number(e.target.value))} className="w-full accent-signal-700" />
        </div>
        <div>
          <Label htmlFor="radius">Radius km</Label>
          <Input id="radius" type="number" min={1} max={2000} value={form.radius_km} onChange={(e) => set("radius_km", Number(e.target.value))} />
        </div>
        <div>
          <Label htmlFor="dur">Hours</Label>
          <Input id="dur" type="number" min={1} max={336} value={form.duration_hours} onChange={(e) => set("duration_hours", Number(e.target.value))} />
        </div>
      </div>
      {create.isError && <p role="alert" className="text-sm text-[#a12627]">{(create.error as Error).message}</p>}
      {msg && <p role="status" className="rounded-lg bg-signal-50 px-3 py-2 text-xs leading-5 text-signal-900">{msg}</p>}
      <Button type="submit" variant="primary" className="w-full" loading={create.isPending}>Inject disruption</Button>
    </form>
  );
}

export default function Disruptions() {
  const { can } = useAuth();
  const { simNow } = useStream();
  const qc = useQueryClient();
  const [showEnded, setShowEnded] = useState(false);
  const hubs = useQuery({ queryKey: ["hubs"], queryFn: () => api<Hub[]>("/network/hubs"), meta: { live: true } });
  const list = useQuery({ queryKey: ["disruptions", showEnded ? "ended" : "active"], queryFn: () => api<Disruption[]>(`/disruptions?active=${!showEnded}`), meta: { live: true } });
  const end = useMutation({
    mutationFn: (id: number) => api(`/disruptions/${id}/end`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["disruptions"] }),
  });

  return (
    <div className="animate-rise">
      <PageHeader
        title="Disruptions"
        description="Events that degrade hub performance. The simulator raises them on its own; controllers can also inject a scenario to see which shipments it would put at risk."
      />
      <div className="grid gap-4 xl:grid-cols-[1fr_380px]">
        <div className="space-y-4">
          <Card title="Footprint" className="overflow-hidden">
            {hubs.data ? <NetworkMap hubs={hubs.data} disruptions={list.data?.filter((d) => d.active)} height={360} /> : <Spinner />}
          </Card>
          <Card
            title={showEnded ? "Recently ended" : "Active disruptions"}
            action={
              <button onClick={() => setShowEnded((s) => !s)} className="rounded text-xs font-medium text-signal-700 hover:text-signal-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:opacity-70">
                {showEnded ? "Show active" : "Show ended"}
              </button>
            }
          >
            {list.isError ? (
              <ErrorState error={list.error} onRetry={() => list.refetch()} />
            ) : !list.data ? (
              <Spinner />
            ) : list.data.length === 0 ? (
              <EmptyState title={showEnded ? "Nothing has ended yet" : "No active disruptions"} />
            ) : (
              <ul className="divide-y divide-ink-100">
                {list.data.map((d) => (
                  <li key={d.id} className="flex flex-wrap items-start gap-4 px-5 py-3.5">
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium text-ink-900">{d.title}</p>
                      <p className="mt-0.5 text-xs text-ink-500">
                        {d.kind.replace("_", " ")} · {d.source === "manual" ? "injected by a controller" : "simulated"} · severity {fmtPct(d.severity)} · {d.radius_km.toFixed(0)} km
                      </p>
                      <p className="mt-0.5 text-xs text-ink-500">
                        {fmtDateTime(d.starts_at)} to {fmtDateTime(d.ends_at)}{d.active && ` (ends ${fmtRelative(d.ends_at, simNow)})`}
                      </p>
                      {d.active && d.affected_hubs.length > 0 && (
                        <p className="mt-1 text-xs text-ink-700">
                          Hubs: <span className="font-mono">{d.affected_hubs.join(", ")}</span> · {d.affected_shipments} live shipments routed through them
                        </p>
                      )}
                    </div>
                    {d.active && can("admin", "controller") && (
                      <Button size="sm" variant="secondary" loading={end.isPending && end.variables === d.id} onClick={() => end.mutate(d.id)}>End now</Button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
        {can("admin", "controller") ? (
          <Card title="Inject a scenario" subtitle="Marked as manual everywhere it appears">
            {hubs.data ? <InjectForm hubs={hubs.data} /> : <Spinner />}
          </Card>
        ) : (
          <Card title="Inject a scenario"><p className="px-5 py-4 text-sm text-ink-500">Controllers and admins can inject what-if disruptions.</p></Card>
        )}
      </div>
    </div>
  );
}
