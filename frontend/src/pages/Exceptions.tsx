import { keepPreviousData, useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Card, EmptyState, ErrorState, PageHeader, Pagination, RiskBadge, Select, SeverityBadge, Spinner, StatusPill, Th } from "../components/ui";
import { api, qs } from "../lib/api";
import { CAUSE_LABEL, fmtPct, fmtRelative } from "../lib/format";
import type { Case, Page, RiskBand } from "../lib/types";

const TABS = [
  { key: "active", label: "Active" },
  { key: "resolved,dismissed", label: "Closed" },
  { key: "all", label: "All" },
];

export default function Exceptions() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const wallNow = new Date().toISOString();
  const get = (k: string, d = "") => params.get(k) ?? d;
  const status = get("status", "active");
  const page = Number(get("page", "1")) || 1;
  const update = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    if (!("page" in patch)) next.delete("page");
    setParams(next, { replace: true });
  };
  const query = qs({ status, severity: get("severity"), root_cause: get("root_cause"), assignee: get("assignee"), page, page_size: 25 });
  const list = useQuery({ queryKey: ["exceptions", "list", query], queryFn: () => api<Page<Case>>(`/exceptions${query}`), placeholderData: keepPreviousData, meta: { live: true } });

  return (
    <div className="animate-rise">
      <PageHeader title="Exception queue" description="Cases open automatically when a shipment's late risk crosses the threshold. Sorted by severity, then SLA deadline. Response SLAs run on the real clock." />
      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b border-ink-100 p-3">
          <div role="tablist" aria-label="Case status" className="flex rounded-lg bg-ink-100 p-0.5">
            {TABS.map((t) => (
              <button
                key={t.key}
                role="tab"
                aria-selected={status === t.key}
                onClick={() => update({ status: t.key })}
                className={clsx(
                  "rounded-md px-3 py-1.5 text-xs font-medium transition-[background-color,color,transform] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:scale-[0.97]",
                  status === t.key ? "bg-white text-ink-900 shadow-base" : "text-ink-600 hover:text-ink-900",
                )}
              >
                {t.label}
              </button>
            ))}
          </div>
          <Select aria-label="Severity" value={get("severity")} onChange={(e) => update({ severity: e.target.value || null })}>
            <option value="">Any severity</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
          </Select>
          <Select aria-label="Root cause" value={get("root_cause")} onChange={(e) => update({ root_cause: e.target.value || null })}>
            <option value="">Any cause</option>
            {Object.entries(CAUSE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
          <Select aria-label="Assignee" value={get("assignee")} onChange={(e) => update({ assignee: e.target.value || null })}>
            <option value="">Anyone</option>
            <option value="me">Assigned to me</option>
            <option value="unassigned">Unassigned</option>
          </Select>
        </div>
        {list.isError ? (
          <ErrorState error={list.error} onRetry={() => list.refetch()} />
        ) : !list.data ? (
          <Spinner />
        ) : list.data.items.length === 0 ? (
          <EmptyState title="No cases here" hint="When the model flags a shipment, its case appears in this queue." />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-ink-50/60">
                  <tr><Th>Case</Th><Th>Severity</Th><Th>Cause</Th><Th>Status</Th><Th>Owner</Th><Th>SLA</Th><Th className="text-right">Risk now</Th></tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {list.data.items.map((c) => {
                    const closed = c.status === "resolved" || c.status === "dismissed";
                    return (
                      <tr key={c.id} className="cursor-pointer transition-colors hover:bg-ink-50" onClick={() => navigate(`/exceptions/${c.id}`)}>
                        <td className="max-w-[420px] px-4 py-2.5">
                          <Link to={`/exceptions/${c.id}`} onClick={(e) => e.stopPropagation()} className="rounded text-[13px] font-medium text-ink-900 hover:text-signal-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500">
                            #{c.id} · <span className="font-mono">{c.tracking_no}</span>
                          </Link>
                          <p className="truncate text-xs text-ink-500">{c.lane} · {c.service_level} · opened at {fmtPct(c.risk_score_at_open)}</p>
                        </td>
                        <td className="px-4 py-2.5"><SeverityBadge severity={c.severity} /></td>
                        <td className="whitespace-nowrap px-4 py-2.5 text-xs text-ink-700">{CAUSE_LABEL[c.root_cause] ?? c.root_cause}</td>
                        <td className="px-4 py-2.5"><StatusPill status={c.status} /></td>
                        <td className="whitespace-nowrap px-4 py-2.5 text-xs text-ink-600">{c.assignee_name ?? <span className="text-ink-400">Unassigned</span>}</td>
                        <td className={clsx("whitespace-nowrap px-4 py-2.5 text-xs", c.sla_breached ? "font-medium text-[#a12627]" : "text-ink-600")}>
                          {closed ? (c.sla_breached ? "Breached" : "Met") : c.sla_breached ? `Overdue ${fmtRelative(c.sla_due_at, wallNow).replace(" ago", "")}` : `Due ${fmtRelative(c.sla_due_at, wallNow)}`}
                        </td>
                        <td className="px-4 py-2.5 text-right">{closed ? <span className="text-xs text-ink-400">{c.resolution_code?.replace(/_/g, " ")}</span> : <RiskBadge band={bandOf(c.current_risk)} score={c.current_risk} />}</td>
                      </tr>
                    );
                  })}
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

export const bandOf = (p: number): RiskBand => (p >= 0.8 ? "critical" : p >= 0.6 ? "high" : p >= 0.3 ? "medium" : "low");
