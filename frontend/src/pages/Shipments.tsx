import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Button, Card, EmptyState, ErrorState, Input, PageHeader, Pagination, RiskBadge, Select, Spinner, StatusPill, Th } from "../components/ui";
import { api, qs } from "../lib/api";
import { fmtDateTime, fmtKg, fmtUsd, GRACE_HOURS } from "../lib/format";
import type { Hub, Page, ShipmentListItem } from "../lib/types";

const FILTER_KEYS = ["q", "scope", "status", "risk_band", "service_level", "origin", "dest", "sort", "order", "page"] as const;

export default function Shipments() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const get = (k: string, d = "") => params.get(k) ?? d;
  const [search, setSearch] = useState(get("q"));
  const scope = get("scope", "live");
  const sort = get("sort", scope === "history" ? "created" : "risk");
  const order = get("order", "desc");
  const page = Number(get("page", "1")) || 1;

  const update = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    if (!("page" in patch)) next.delete("page");
    setParams(next, { replace: true });
  };

  useEffect(() => {
    const t = setTimeout(() => search !== get("q") && update({ q: search || null }), 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  const query = qs({
    q: get("q"), scope, status: get("status"), risk_band: get("risk_band"), service_level: get("service_level"),
    origin: get("origin"), dest: get("dest"), sort, order, page, page_size: 25,
  });
  const list = useQuery({ queryKey: ["shipments", "list", query], queryFn: () => api<Page<ShipmentListItem>>(`/shipments${query}`), placeholderData: keepPreviousData, meta: { live: scope !== "history" } });
  const hubs = useQuery({ queryKey: ["hubs"], queryFn: () => api<Hub[]>("/network/hubs") });

  const sortBy = (key: string) => update({ sort: key, order: sort === key && order === "desc" ? "asc" : "desc" });
  const sorted = (key: string) => (sort === key ? (order as "asc" | "desc") : null);
  const active = FILTER_KEYS.some((k) => !["scope", "sort", "order", "page"].includes(k) && params.get(k));

  return (
    <div className="animate-rise">
      <PageHeader title="Shipments" description="Search, filter and sort every shipment. Live shipments are re-scored by the risk model on each simulation tick." />
      <Card>
        <div className="flex flex-wrap items-end gap-2 border-b border-ink-100 p-3">
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-400" aria-hidden />
            <Input aria-label="Search by tracking number or customer" placeholder="Tracking number or customer" className="pl-9" value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <Select aria-label="Scope" value={scope} onChange={(e) => update({ scope: e.target.value, sort: null, order: null })}>
            <option value="live">Live</option>
            <option value="history">History</option>
            <option value="all">All</option>
          </Select>
          <Select aria-label="Status" value={get("status")} onChange={(e) => update({ status: e.target.value || null })}>
            <option value="">Any status</option>
            <option value="active">Any active</option>
            {["booked", "in_transit", "at_hub", "customs", "out_for_delivery", "delivered"].map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
          </Select>
          <Select aria-label="Risk band" value={get("risk_band")} onChange={(e) => update({ risk_band: e.target.value || null })}>
            <option value="">Any risk</option>
            <option value="critical">Critical</option>
            <option value="high,critical">High or critical</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </Select>
          <Select aria-label="Service level" value={get("service_level")} onChange={(e) => update({ service_level: e.target.value || null })}>
            <option value="">Any service</option>
            <option value="express">Express</option>
            <option value="standard">Standard</option>
            <option value="economy">Economy</option>
          </Select>
          <Select aria-label="Origin hub" value={get("origin")} onChange={(e) => update({ origin: e.target.value || null })}>
            <option value="">Any origin</option>
            {hubs.data?.map((h) => <option key={h.code} value={h.code}>{h.code} {h.city}</option>)}
          </Select>
          <Select aria-label="Destination hub" value={get("dest")} onChange={(e) => update({ dest: e.target.value || null })}>
            <option value="">Any destination</option>
            {hubs.data?.map((h) => <option key={h.code} value={h.code}>{h.code} {h.city}</option>)}
          </Select>
          {active && (
            <Button variant="ghost" size="sm" onClick={() => { setSearch(""); setParams({ scope }, { replace: true }); }}>
              <X className="h-3.5 w-3.5" aria-hidden /> Clear
            </Button>
          )}
        </div>

        {list.isError ? (
          <ErrorState error={list.error} onRetry={() => list.refetch()} />
        ) : !list.data ? (
          <Spinner />
        ) : list.data.items.length === 0 ? (
          <EmptyState title="No shipments match these filters" hint="Try a different status or clear the search." />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className={`w-full text-sm transition-opacity ${list.isFetching ? "opacity-70" : ""}`}>
                <thead className="bg-ink-50/60">
                  <tr>
                    <Th onClick={() => sortBy("tracking")} sorted={sorted("tracking")}>Tracking</Th>
                    <Th>Lane</Th>
                    <Th>Service</Th>
                    <Th>Status</Th>
                    <Th onClick={() => sortBy("value")} sorted={sorted("value")} className="text-right">Value</Th>
                    <Th onClick={() => sortBy("eta")} sorted={sorted("eta")}>Promised</Th>
                    <Th>{scope === "history" ? "Delay" : "Predicted"}</Th>
                    <Th onClick={() => sortBy("risk")} sorted={sorted("risk")} className="text-right">Risk</Th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {list.data.items.map((s) => (
                    <tr key={s.id} className="cursor-pointer transition-colors hover:bg-ink-50" onClick={() => navigate(`/shipments/${s.tracking_no}`)}>
                      <td className="px-4 py-2.5">
                        <Link to={`/shipments/${s.tracking_no}`} onClick={(e) => e.stopPropagation()} className="rounded font-mono text-[13px] text-ink-900 hover:text-signal-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500">{s.tracking_no}</Link>
                        <p className="text-xs text-ink-500">{s.customer}</p>
                      </td>
                      <td className="whitespace-nowrap px-4 py-2.5 font-mono text-xs">{s.origin_code} → {s.dest_code}</td>
                      <td className="px-4 py-2.5 text-xs capitalize text-ink-600">{s.service_level}<p className="text-ink-400">{s.commodity} · {fmtKg(s.weight_kg)}</p></td>
                      <td className="px-4 py-2.5"><StatusPill status={s.status} />{s.mitigated && <span className="ml-1.5 text-[11px] text-signal-700">re-planned</span>}</td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-right font-mono text-xs tabular-nums">{fmtUsd(s.value_usd)}</td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-xs text-ink-600">{fmtDateTime(s.promised_eta)}</td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-xs text-ink-600">
                        {s.status === "delivered"
                          ? s.delay_hours != null && (s.delay_hours > GRACE_HOURS[s.service_level] ? <span className="text-[#a12627]">+{s.delay_hours.toFixed(1)} h late</span> : <span className="text-status-goodText">on time</span>)
                          : fmtDateTime(s.predicted_eta)}
                      </td>
                      <td className="px-4 py-2.5 text-right">{s.status !== "delivered" ? <RiskBadge band={s.risk_band} score={s.risk_score} /> : <span className="text-xs text-ink-400">closed</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={page} pageSize={25} total={list.data.total} onPage={(p) => update({ page: String(p) })} />
          </>
        )}
      </Card>
    </div>
  );
}
