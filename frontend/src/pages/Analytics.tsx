import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { axisProps, ChartTooltip, DataTable, GRID, Legend, SERIES } from "../components/charts";
import { Card, ErrorState, PageHeader, Select, SimulatedTag, Skeleton } from "../components/ui";
import { api } from "../lib/api";
import { CAUSE_LABEL, fmtDate, fmtInt, fmtPct } from "../lib/format";

interface Trend { date: string; delivered: number; late: number; on_time_rate: number; avg_delay_hours: number; co2e_kg: number }
interface Causes { delivered_late: { cause: string; count: number; avg_delay_hours: number }[]; exception_cases: { cause: string; count: number }[] }
interface LanePerf { lane: string; shipments: number; late_rate: number; avg_delay_hours: number; avg_co2e_kg: number }
interface Emission { mode: string; shipments: number; co2e_tonnes: number; g_per_tkm: number | null }
interface ServiceLevel { service_level: string; shipments: number; on_time_rate: number; avg_cost_usd: number }

function Box({ loading, error, retry, children, h = 260 }: { loading: boolean; error: unknown; retry: () => void; children: React.ReactNode; h?: number }) {
  if (error) return <ErrorState error={error} onRetry={retry} />;
  if (loading) return <div className="p-5"><Skeleton className="w-full" /><div style={{ height: h }} /></div>;
  return <>{children}</>;
}

export default function Analytics() {
  const [days, setDays] = useState(60);
  const trends = useQuery({ queryKey: ["analytics", "trends", days], queryFn: () => api<Trend[]>(`/analytics/trends?days=${days}`) });
  const causes = useQuery({ queryKey: ["analytics", "causes"], queryFn: () => api<Causes>("/analytics/delay-causes") });
  const lanes = useQuery({ queryKey: ["analytics", "lanes"], queryFn: () => api<LanePerf[]>("/analytics/lanes?limit=12&min_volume=15") });
  const emissions = useQuery({ queryKey: ["analytics", "emissions"], queryFn: () => api<Emission[]>("/analytics/emissions") });
  const service = useQuery({ queryKey: ["analytics", "service"], queryFn: () => api<ServiceLevel[]>("/analytics/service-levels") });
  const risk = useQuery({ queryKey: ["analytics", "risk"], queryFn: () => api<{ bucket: string; count: number }[]>("/analytics/risk-distribution"), meta: { live: true } });

  const raw = trends.data ?? [];
  const trendData = raw.map((t, i) => {
    const win = raw.slice(Math.max(0, i - 6), i + 1);
    const del = win.reduce((a, w) => a + w.delivered, 0);
    const late = win.reduce((a, w) => a + w.late, 0);
    return { ...t, label: fmtDate(t.date), on_time: t.delivered - t.late, rolling: del ? 1 - late / del : null };
  });
  const causeData = (causes.data?.delivered_late ?? []).map((c) => ({ ...c, label: CAUSE_LABEL[c.cause] ?? c.cause }));

  return (
    <div className="animate-rise">
      <PageHeader
        title="Analytics"
        description="Every figure is computed from the database on request: the synthetic delivery history plus everything the live simulation has delivered since."
        actions={
          <>
            <SimulatedTag />
            <Select aria-label="Date range" value={days} onChange={(e) => setDays(Number(e.target.value))}>
              <option value={30}>Last 30 days</option>
              <option value={60}>Last 60 days</option>
              <option value={90}>Last 90 days</option>
              <option value={120}>Last 120 days</option>
            </Select>
          </>
        }
      />
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="On-time delivery rate" subtitle="Share delivered within the service grace window" action={<Legend items={[["Daily", "#9dc8f7"], ["7-day rolling", SERIES[0]]]} />}>
          <Box loading={trends.isLoading} error={trends.error} retry={trends.refetch}>
            <div className="h-[260px] px-2 pt-4">
              <ResponsiveContainer>
                <LineChart data={trendData} margin={{ left: 0, right: 16, top: 4, bottom: 0 }}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="label" {...axisProps} minTickGap={28} />
                  <YAxis {...axisProps} axisLine={false} domain={[0, 1]} tickFormatter={(v) => fmtPct(v)} width={44} />
                  <Tooltip content={<ChartTooltip format={(v) => fmtPct(v, 1)} />} cursor={{ stroke: "#c2c2c2" }} />
                  <Line type="monotone" dataKey="on_time_rate" name="Daily" stroke="#9dc8f7" strokeWidth={1.5} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "#fff" }} />
                  <Line type="monotone" dataKey="rolling" name="7-day rolling" stroke={SERIES[0]} strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "#fff" }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <DataTable caption="On-time rate by day" columns={["Date", "Delivered", "Late", "On time", "7-day"]} rows={trendData.map((t) => [t.date, t.delivered, t.late, fmtPct(t.on_time_rate, 1), fmtPct(t.rolling, 1)])} />
          </Box>
        </Card>

        <Card title="Deliveries per day" subtitle="On time and late, stacked" action={<Legend items={[["On time", SERIES[0]], ["Late", SERIES[1]]]} />}>
          <Box loading={trends.isLoading} error={trends.error} retry={trends.refetch}>
            <div className="h-[260px] px-2 pt-4">
              <ResponsiveContainer>
                <BarChart data={trendData} margin={{ left: 0, right: 16, top: 4, bottom: 0 }} barCategoryGap={2}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="label" {...axisProps} minTickGap={28} />
                  <YAxis {...axisProps} axisLine={false} width={36} />
                  <Tooltip content={<ChartTooltip />} cursor={{ fill: "rgba(14,26,43,0.04)" }} />
                  <Bar dataKey="on_time" name="On time" stackId="a" fill={SERIES[0]} stroke="#fff" strokeWidth={1} />
                  <Bar dataKey="late" name="Late" stackId="a" fill={SERIES[1]} stroke="#fff" strokeWidth={1} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Box>
        </Card>

        <Card title="Why shipments were late" subtitle="Dominant delay cause on late deliveries, last 90 days">
          <Box loading={causes.isLoading} error={causes.error} retry={causes.refetch}>
            <div className="h-[260px] px-2 pt-4">
              <ResponsiveContainer>
                <BarChart data={causeData} layout="vertical" margin={{ left: 8, right: 24, top: 4, bottom: 0 }}>
                  <CartesianGrid stroke={GRID} horizontal={false} />
                  <XAxis type="number" {...axisProps} />
                  <YAxis type="category" dataKey="label" {...axisProps} axisLine={false} width={120} />
                  <Tooltip content={<ChartTooltip />} cursor={{ fill: "rgba(14,26,43,0.04)" }} />
                  <Bar dataKey="count" name="Late shipments" fill={SERIES[0]} radius={[0, 4, 4, 0]} barSize={18} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <DataTable caption="Late deliveries by cause" columns={["Cause", "Late shipments", "Avg hours late"]} rows={causeData.map((c) => [c.label, c.count, c.avg_delay_hours])} />
          </Box>
        </Card>

        <Card title="Live risk distribution" subtitle="Active shipments by predicted late probability, refreshed as the simulation runs">
          <Box loading={risk.isLoading} error={risk.error} retry={risk.refetch}>
            <div className="h-[260px] px-2 pt-4">
              <ResponsiveContainer>
                <BarChart data={risk.data} margin={{ left: 0, right: 16, top: 4, bottom: 0 }} barCategoryGap={2}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="bucket" {...axisProps} interval={0} tick={{ fill: "#666", fontSize: 10 }} />
                  <YAxis {...axisProps} axisLine={false} width={36} allowDecimals={false} />
                  <Tooltip content={<ChartTooltip />} cursor={{ fill: "rgba(14,26,43,0.04)" }} />
                  <Bar dataKey="count" name="Shipments" fill={SERIES[0]} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Box>
        </Card>

        <Card title="Lanes with the highest late rate" subtitle="Origin to destination, at least 15 deliveries">
          <Box loading={lanes.isLoading} error={lanes.error} retry={lanes.refetch} h={200}>
            <table className="w-full text-sm">
              <thead className="bg-ink-50/60 text-[11px] uppercase tracking-[0.06em] text-ink-500">
                <tr><th scope="col" className="px-5 py-2 text-left font-medium">Lane</th><th scope="col" className="px-3 py-2 text-right font-medium">Volume</th><th scope="col" className="px-3 py-2 text-left font-medium">Late rate</th><th scope="col" className="px-5 py-2 text-right font-medium">Avg delay</th></tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {lanes.data?.map((l) => (
                  <tr key={l.lane}>
                    <td className="px-5 py-2 font-mono text-xs">{l.lane}</td>
                    <td className="px-3 py-2 text-right font-mono text-xs tabular-nums">{l.shipments}</td>
                    <td className="px-3 py-2">
                      <div className="flex items-center gap-2">
                        <div className="h-1.5 w-24 rounded-full bg-ink-100"><div className="h-1.5 rounded-full bg-series-2" style={{ width: `${l.late_rate * 100}%` }} /></div>
                        <span className="font-mono text-xs tabular-nums">{fmtPct(l.late_rate)}</span>
                      </div>
                    </td>
                    <td className="px-5 py-2 text-right font-mono text-xs tabular-nums">{l.avg_delay_hours.toFixed(1)} h</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Box>
        </Card>

        <Card title="Emissions by primary mode" subtitle="Well-to-wheel CO2e on delivered shipments. Factors are illustrative GLEC-range defaults.">
          <Box loading={emissions.isLoading} error={emissions.error} retry={emissions.refetch} h={200}>
            <div className="h-[200px] px-2 pt-4">
              <ResponsiveContainer>
                <BarChart data={emissions.data} margin={{ left: 0, right: 16, top: 4, bottom: 0 }}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="mode" {...axisProps} />
                  <YAxis {...axisProps} axisLine={false} width={44} tickFormatter={(v) => `${v} t`} />
                  <Tooltip content={<ChartTooltip format={(v) => `${fmtInt(v)} t`} />} cursor={{ fill: "rgba(14,26,43,0.04)" }} />
                  <Bar dataKey="co2e_tonnes" name="CO2e" fill={SERIES[0]} radius={[4, 4, 0, 0]} barSize={36} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <table className="w-full border-t border-ink-100 text-xs">
              <thead className="text-ink-500"><tr><th scope="col" className="px-5 py-2 text-left font-medium">Mode</th><th scope="col" className="px-3 py-2 text-right font-medium">Shipments</th><th scope="col" className="px-3 py-2 text-right font-medium">t CO2e</th><th scope="col" className="px-5 py-2 text-right font-medium">g per tonne-km</th></tr></thead>
              <tbody className="divide-y divide-ink-100 font-mono tabular-nums">
                {emissions.data?.map((e) => (
                  <tr key={e.mode}><td className="px-5 py-1.5 font-sans capitalize">{e.mode}</td><td className="px-3 py-1.5 text-right">{fmtInt(e.shipments)}</td><td className="px-3 py-1.5 text-right">{fmtInt(e.co2e_tonnes)}</td><td className="px-5 py-1.5 text-right">{e.g_per_tkm ?? "n/a"}</td></tr>
                ))}
              </tbody>
            </table>
          </Box>
        </Card>

        <Card title="Service level performance" className="xl:col-span-2">
          <Box loading={service.isLoading} error={service.error} retry={service.refetch} h={120}>
            <div className="grid gap-px bg-ink-100 sm:grid-cols-3">
              {service.data?.map((s) => (
                <div key={s.service_level} className="bg-white px-5 py-4">
                  <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-ink-500">{s.service_level}</p>
                  <p className="mt-1 font-display text-2xl font-semibold tracking-[-0.03em] tabular-nums">{fmtPct(s.on_time_rate, 1)}</p>
                  <p className="text-xs text-ink-500">on time across {fmtInt(s.shipments)} deliveries · avg cost ${fmtInt(s.avg_cost_usd)}</p>
                </div>
              ))}
            </div>
          </Box>
        </Card>
      </div>
    </div>
  );
}
