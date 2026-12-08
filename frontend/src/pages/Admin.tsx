import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Button, Card, ErrorState, Input, Label, PageHeader, Pagination, Select, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDateTime } from "../lib/format";
import type { AuditEntry, Page, Role, User } from "../lib/types";

function CreateUser() {
  const qc = useQueryClient();
  const empty = { email: "", full_name: "", role: "analyst" as Role, password: "" };
  const [f, setF] = useState(empty);
  const [done, setDone] = useState<string | null>(null);
  const create = useMutation({
    mutationFn: () => api<User>("/users", { method: "POST", json: f }),
    onSuccess: (u) => {
      setDone(`Created ${u.email}`);
      setF(empty);
      qc.invalidateQueries({ queryKey: ["users"] });
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setDone(null);
    create.mutate();
  };
  return (
    <form onSubmit={submit} className="space-y-3 px-5 py-4">
      <div><Label htmlFor="nu-name">Full name</Label><Input id="nu-name" required minLength={2} value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></div>
      <div><Label htmlFor="nu-email">Email</Label><Input id="nu-email" type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></div>
      <div>
        <Label htmlFor="nu-role">Role</Label>
        <Select id="nu-role" className="w-full" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value as Role })}>
          <option value="analyst">Analyst (read only)</option>
          <option value="controller">Controller (works exceptions)</option>
          <option value="admin">Admin</option>
        </Select>
      </div>
      <div>
        <Label htmlFor="nu-pw">Initial password</Label>
        <Input id="nu-pw" type="password" autoComplete="new-password" required minLength={10} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
        <p className="mt-1 text-[11px] text-ink-500">At least 10 characters with letters and digits.</p>
      </div>
      {create.isError && <p role="alert" className="text-sm text-[#a12627]">{(create.error as Error).message}</p>}
      {done && <p role="status" className="text-sm text-status-goodText">{done}</p>}
      <Button type="submit" variant="primary" className="w-full" loading={create.isPending}>Create user</Button>
    </form>
  );
}

export default function Admin() {
  const { user: me } = useAuth();
  const qc = useQueryClient();
  const [auditPage, setAuditPage] = useState(1);
  const [action, setAction] = useState("");
  const users = useQuery({ queryKey: ["users"], queryFn: () => api<Page<User>>("/users?page_size=200") });
  const audit = useQuery({
    queryKey: ["audit", auditPage, action],
    queryFn: () => api<Page<AuditEntry>>(`/audit?page=${auditPage}&page_size=20${action ? `&action=${action}` : ""}`),
    placeholderData: keepPreviousData,
  });
  const update = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Partial<User> }) => api<User>(`/users/${id}`, { method: "PATCH", json: body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });

  return (
    <div className="animate-rise">
      <PageHeader title="Administration" description="Accounts, roles and the audit trail of every sign-in and change." />
      {update.isError && <p role="alert" className="mb-3 text-sm text-[#a12627]">{(update.error as Error).message}</p>}
      <div className="grid gap-4 xl:grid-cols-[1fr_340px]">
        <Card title="Users">
          {users.isError ? <ErrorState error={users.error} onRetry={() => users.refetch()} /> : !users.data ? <Spinner /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-ink-50/60 text-[11px] uppercase tracking-[0.06em] text-ink-500">
                  <tr>{["Name", "Role", "Last sign-in", "Status"].map((h) => <th key={h} scope="col" className="px-4 py-2 text-left font-medium">{h}</th>)}</tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {users.data.items.map((u) => (
                    <tr key={u.id}>
                      <td className="px-4 py-2.5"><p className="font-medium text-ink-900">{u.full_name}{u.id === me?.id && <span className="ml-1 text-xs text-ink-400">(you)</span>}</p><p className="text-xs text-ink-500">{u.email}</p></td>
                      <td className="px-4 py-2.5">
                        <Select aria-label={`Role for ${u.full_name}`} value={u.role} disabled={u.id === me?.id} onChange={(e) => update.mutate({ id: u.id, body: { role: e.target.value as Role } })}>
                          <option value="analyst">Analyst</option>
                          <option value="controller">Controller</option>
                          <option value="admin">Admin</option>
                        </Select>
                      </td>
                      <td className="px-4 py-2.5 text-xs text-ink-600">{u.last_login_at ? fmtDateTime(u.last_login_at) : "Never"}</td>
                      <td className="px-4 py-2.5">
                        <Button size="sm" variant={u.is_active ? "secondary" : "primary"} disabled={u.id === me?.id} onClick={() => update.mutate({ id: u.id, body: { is_active: !u.is_active } })}>
                          {u.is_active ? "Deactivate" : "Reactivate"}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
        <Card title="Add a user"><CreateUser /></Card>
      </div>

      <Card
        title="Audit log"
        className="mt-4"
        action={
          <Select aria-label="Filter audit actions" value={action} onChange={(e) => { setAction(e.target.value); setAuditPage(1); }}>
            <option value="">All actions</option>
            <option value="auth.">Sign-ins</option>
            <option value="case.">Exception cases</option>
            <option value="shipment.">Mitigations</option>
            <option value="disruption.">Disruptions</option>
            <option value="user.">Users</option>
            <option value="model.">Models</option>
          </Select>
        }
      >
        {audit.isError ? <ErrorState error={audit.error} onRetry={() => audit.refetch()} /> : !audit.data ? <Spinner /> : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-ink-50/60 text-[11px] uppercase tracking-[0.06em] text-ink-500">
                  <tr>{["When (UTC)", "Actor", "Action", "Entity", "Detail"].map((h) => <th key={h} scope="col" className="px-4 py-2 text-left font-medium">{h}</th>)}</tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {audit.data.items.map((a) => (
                    <tr key={a.id}>
                      <td className="whitespace-nowrap px-4 py-2 text-xs text-ink-600">{fmtDateTime(a.created_at)}</td>
                      <td className="px-4 py-2 text-xs">{a.actor_email ?? <span className="text-ink-400">system</span>}</td>
                      <td className="px-4 py-2 font-mono text-xs">{a.action}</td>
                      <td className="px-4 py-2 text-xs text-ink-600">{a.entity_type}{a.entity_id && ` #${a.entity_id}`}</td>
                      <td className="max-w-[360px] truncate px-4 py-2 font-mono text-[11px] text-ink-500" title={JSON.stringify(a.detail)}>{JSON.stringify(a.detail)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={auditPage} pageSize={20} total={audit.data.total} onPage={setAuditPage} />
          </>
        )}
      </Card>
    </div>
  );
}
