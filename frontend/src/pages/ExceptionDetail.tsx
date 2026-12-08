import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { Button, Card, ErrorState, Label, RiskBadge, Select, SeverityBadge, Spinner, StatusPill } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { CAUSE_LABEL, fmtDateTime, fmtPct, fmtRelative } from "../lib/format";
import type { CaseDetail } from "../lib/types";
import { bandOf } from "./Exceptions";

const RESOLUTIONS = ["rerouted", "customs_cleared", "customer_informed", "carrier_escalated", "false_alarm", "other"];

export default function ExceptionDetail() {
  const { id } = useParams();
  const { can, user } = useAuth();
  const qc = useQueryClient();
  const [note, setNote] = useState("");
  const [resolution, setResolution] = useState("rerouted");
  const [resolutionNote, setResolutionNote] = useState("");
  const [closing, setClosing] = useState<"resolved" | "dismissed" | null>(null);

  const q = useQuery({ queryKey: ["exceptions", "detail", id], queryFn: () => api<CaseDetail>(`/exceptions/${id}`), meta: { live: true } });
  const users = useQuery({ queryKey: ["directory"], queryFn: () => api<{ id: number; full_name: string; role: string }[]>("/users/directory") });

  const patch = useMutation({
    mutationFn: (body: Record<string, unknown>) => api<CaseDetail>(`/exceptions/${id}`, { method: "PATCH", json: body }),
    onSuccess: (data) => {
      qc.setQueryData(["exceptions", "detail", id], data);
      qc.invalidateQueries({ queryKey: ["exceptions", "list"] });
      setClosing(null);
    },
  });
  const addNote = useMutation({
    mutationFn: (body: string) => api(`/exceptions/${id}/notes`, { method: "POST", json: { body } }),
    onSuccess: () => {
      setNote("");
      qc.invalidateQueries({ queryKey: ["exceptions", "detail", id] });
    },
  });

  if (q.isError) return <Card><ErrorState error={q.error} onRetry={() => q.refetch()} /></Card>;
  if (!q.data) return <Spinner />;
  const c = q.data;
  const operator = can("admin", "controller");
  const closed = c.status === "resolved" || c.status === "dismissed";

  const submitNote = (e: FormEvent) => {
    e.preventDefault();
    if (note.trim()) addNote.mutate(note.trim());
  };

  return (
    <div className="animate-rise space-y-4">
      <Link to="/exceptions" className="inline-flex items-center gap-1 rounded text-xs font-medium text-ink-500 hover:text-ink-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:opacity-70">
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> Exception queue
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="font-display text-[24px] font-semibold tracking-[-0.03em] text-ink-900">Case #{c.id}</h1>
            <SeverityBadge severity={c.severity} />
            <StatusPill status={c.status} />
          </div>
          <p className="mt-1 max-w-3xl text-sm leading-[1.7] text-ink-600">{c.summary}</p>
        </div>
        <Link to={`/shipments/${c.tracking_no}`} className="rounded-lg bg-signal-700 px-4 py-2 text-sm font-medium text-white transition-[background-color,transform] hover:bg-signal-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 focus-visible:ring-offset-2 active:scale-[0.97]">
          Open recovery planner
        </Link>
      </div>

      {patch.isError && <p role="alert" className="rounded-lg border border-[#f1c4c4] bg-[#fdf1f1] px-3 py-2 text-sm text-[#a12627]">{(patch.error as Error).message}</p>}

      <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
        <div className="space-y-4">
          <Card title="Details">
            <dl className="grid grid-cols-2 gap-x-6 gap-y-3 px-5 py-4 text-sm md:grid-cols-3">
              {[
                ["Shipment", <Link key="s" to={`/shipments/${c.tracking_no}`} className="rounded font-mono text-signal-700 hover:text-signal-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500">{c.tracking_no}</Link>],
                ["Lane", <span key="l" className="font-mono">{c.lane}</span>],
                ["Service", c.service_level],
                ["Root cause", CAUSE_LABEL[c.root_cause] ?? c.root_cause],
                ["Risk at open", fmtPct(c.risk_score_at_open)],
                ["Risk now", closed ? "n/a" : <RiskBadge key="r" band={bandOf(c.current_risk)} score={c.current_risk} />],
                ["Opened", fmtDateTime(c.opened_at)],
                ["SLA due", <span key="d" className={c.sla_breached ? "font-medium text-[#a12627]" : ""}>{fmtDateTime(c.sla_due_at)}{!closed && ` (${fmtRelative(c.sla_due_at, new Date().toISOString())})`}</span>],
                ["Resolved", c.resolved_at ? `${fmtDateTime(c.resolved_at)} · ${c.resolution_code?.replace(/_/g, " ")}` : "n/a"],
              ].map(([k, v]) => (
                <div key={String(k)}>
                  <dt className="text-[11px] font-medium uppercase tracking-[0.08em] text-ink-500">{k}</dt>
                  <dd className="mt-0.5 text-ink-900">{v}</dd>
                </div>
              ))}
            </dl>
            {c.resolution_note && <p className="border-t border-ink-100 px-5 py-3 text-sm text-ink-700">{c.resolution_note}</p>}
          </Card>

          <Card title="Notes">
            <ul className="divide-y divide-ink-100">
              {c.notes.length === 0 && <li className="px-5 py-5 text-sm text-ink-500">No notes yet.</li>}
              {c.notes.map((n) => (
                <li key={n.id} className="px-5 py-3">
                  <p className="text-sm leading-[1.7] text-ink-800">{n.body}</p>
                  <p className="text-xs text-ink-500">{n.author_name} · {fmtDateTime(n.created_at)}</p>
                </li>
              ))}
            </ul>
            {operator && (
              <form onSubmit={submitNote} className="border-t border-ink-100 p-4">
                <Label htmlFor="note">Add a note</Label>
                <textarea id="note" value={note} onChange={(e) => setNote(e.target.value)} rows={3} maxLength={2000} className="w-full rounded-lg border border-ink-200 px-3 py-2 text-sm hover:border-ink-300 focus-visible:border-signal-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-200" placeholder="What did you do, who did you talk to?" />
                <div className="mt-2 flex justify-end">
                  <Button type="submit" size="sm" variant="primary" loading={addNote.isPending} disabled={!note.trim()}>Add note</Button>
                </div>
              </form>
            )}
          </Card>
        </div>

        <div className="space-y-4">
          <Card title="Actions">
            <div className="space-y-4 px-5 py-4">
              {!operator && <p className="text-sm text-ink-500">Analysts can read cases. Controllers and admins work them.</p>}
              {operator && (
                <>
                  <div>
                    <Label htmlFor="assignee">Owner</Label>
                    <Select
                      id="assignee"
                      className="w-full"
                      value={c.assignee_id ?? ""}
                      disabled={patch.isPending}
                      onChange={(e) => patch.mutate(e.target.value ? { assignee_id: Number(e.target.value) } : { unassign: true })}
                    >
                      <option value="">Unassigned</option>
                      {users.data?.map((u) => <option key={u.id} value={u.id}>{u.full_name}{u.id === user?.id ? " (you)" : ""}</option>)}
                    </Select>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {c.status === "open" && <Button size="sm" onClick={() => patch.mutate({ status: "acknowledged" })} loading={patch.isPending}>Acknowledge</Button>}
                    {(c.status === "open" || c.status === "acknowledged") && <Button size="sm" onClick={() => patch.mutate({ status: "mitigating" })}>Mark mitigating</Button>}
                    {!closed && <Button size="sm" variant="primary" onClick={() => setClosing("resolved")}>Resolve</Button>}
                    {(c.status === "open" || c.status === "acknowledged") && <Button size="sm" variant="danger" onClick={() => { setClosing("dismissed"); setResolution("false_alarm"); }}>Dismiss</Button>}
                    {closed && <Button size="sm" onClick={() => patch.mutate({ status: "open" })}>Reopen</Button>}
                  </div>
                  {closing && (
                    <form
                      className="space-y-2 rounded-lg border border-ink-200 bg-ink-50 p-3"
                      onSubmit={(e) => {
                        e.preventDefault();
                        patch.mutate({ status: closing, resolution_code: resolution, resolution_note: resolutionNote || undefined });
                      }}
                    >
                      <Label htmlFor="resolution">Resolution</Label>
                      <Select id="resolution" className="w-full" value={resolution} onChange={(e) => setResolution(e.target.value)}>
                        {RESOLUTIONS.map((r) => <option key={r} value={r}>{r.replace(/_/g, " ")}</option>)}
                      </Select>
                      <textarea aria-label="Resolution note" value={resolutionNote} onChange={(e) => setResolutionNote(e.target.value)} rows={2} maxLength={2000} placeholder="Optional note" className="w-full rounded-lg border border-ink-200 px-3 py-2 text-sm focus-visible:border-signal-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-200" />
                      <div className="flex justify-end gap-2">
                        <Button type="button" size="sm" variant="ghost" onClick={() => setClosing(null)}>Cancel</Button>
                        <Button type="submit" size="sm" variant="primary" loading={patch.isPending}>Confirm {closing === "resolved" ? "resolve" : "dismiss"}</Button>
                      </div>
                    </form>
                  )}
                </>
              )}
            </div>
          </Card>
          <Card title="Mitigations applied">
            <ul className="divide-y divide-ink-100">
              {c.actions.length === 0 && <li className="px-5 py-5 text-sm text-ink-500">None yet. Use the recovery planner on the shipment.</li>}
              {c.actions.map((a) => (
                <li key={a.id} className="px-5 py-3 text-sm">
                  <p className="text-ink-900">{a.title}</p>
                  <p className="text-xs text-ink-500">Risk {fmtPct(a.risk_before)} to {fmtPct(a.risk_after)} · {fmtDateTime(a.applied_at)}</p>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}
