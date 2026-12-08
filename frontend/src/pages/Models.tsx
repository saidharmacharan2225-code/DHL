import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { axisProps, ChartTooltip, DataTable, GRID, Legend, SERIES } from "../components/charts";
import { Button, Card, ErrorState, PageHeader, Spinner, Stat } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDateTime, fmtInt, fmtPct } from "../lib/format";
import { useStream } from "../lib/stream";
import type { ModelVersion } from "../lib/types";

export default function Models() {
  const { can } = useAuth();
  const { subscribe } = useStream();
  const qc = useQueryClient();
  const [training, setTraining] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const models = useQuery({ queryKey: ["models"], queryFn: () => api<ModelVersion[]>("/models") });
  const retrain = useMutation({ mutationFn: () => api("/models/retrain", { method: "POST" }), onSuccess: () => setTraining(true) });
  const activate = useMutation({ mutationFn: (v: string) => api(`/models/${v}/activate`, { method: "POST" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["models"] }) });

  useEffect(
    () =>
      subscribe((m) => {
        if (m.type === "model.trained" || m.type === "model.failed") setTraining(false);
      }),
    [subscribe],
  );

  if (models.isError) return <Card><ErrorState error={models.error} onRetry={() => models.refetch()} /></Card>;
  if (!models.data) return <Spinner />;
  const active = models.data.find((m) => m.is_active);
  const shown = models.data.find((m) => m.version === selected) ?? active ?? models.data[0];
  const m = shown?.metrics ?? {};
  const topFeatures = (shown?.feature_importance ?? []).slice(0, 10);
  const maxImp = Math.max(0.0001, ...topFeatures.map((f) => f.importance));

  return (
    <div className="animate-rise">
      <PageHeader
        title="Risk model"
        description="Gradient-boosted trees predict whether a shipment will land outside its grace window, and how many more hours of delay to expect. Retraining uses every delivered shipment in the database, live ones included."
        actions={can("admin") && <Button variant="primary" loading={retrain.isPending || training} onClick={() => retrain.mutate()}>{training ? "Training" : "Retrain now"}</Button>}
      />
      {retrain.isError && <p role="alert" className="mb-3 text-sm text-[#a12627]">{(retrain.error as Error).message}</p>}
      {shown && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
            <Stat label="ROC AUC" value={m.roc_auc?.toFixed(3)} hint="Held-out 20% test split" />
            <Stat label="PR AUC" value={m.pr_auc?.toFixed(3)} hint={`Base late rate ${fmtPct(m.late_base_rate)}`} />
            <Stat label="Brier score" value={m.brier?.toFixed(3)} hint="Lower is better calibrated" />
            <Stat label="Precision" value={fmtPct(m.precision)} hint={`Recall ${fmtPct(m.recall)} at 0.5`} />
            <Stat label="Top 10% precision" value={fmtPct(m.precision_at_top10pct)} hint="Late share among riskiest decile" />
            <Stat label="Delay MAE" value={`${m.delay_mae_hours?.toFixed(1)} h`} hint="Regressor, remaining delay" />
          </div>
          <div className="mt-4 grid gap-4 xl:grid-cols-2">
            <Card title="Calibration" subtitle={`Predicted versus observed late rate by probability bin, ${shown.version}`} action={<Legend items={[["Model", SERIES[0]], ["Perfect calibration", "#8395A8"]]} />}>
              <div className="h-[280px] px-2 pt-4">
                <ResponsiveContainer>
                  <LineChart data={shown.calibration} margin={{ left: 0, right: 16, top: 4, bottom: 0 }}>
                    <CartesianGrid stroke={GRID} vertical={false} />
                    <XAxis dataKey="predicted" type="number" domain={[0, 1]} {...axisProps} tickFormatter={(v) => fmtPct(v)} />
                    <YAxis {...axisProps} axisLine={false} domain={[0, 1]} tickFormatter={(v) => fmtPct(v)} width={44} />
                    <Tooltip content={<ChartTooltip format={(v) => fmtPct(v, 1)} />} />
                    <Line data={[{ predicted: 0, ideal: 0 }, { predicted: 1, ideal: 1 }]} dataKey="ideal" name="Perfect calibration" stroke="#8395A8" strokeDasharray="4 4" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                    <Line dataKey="observed" name="Observed late rate" stroke={SERIES[0]} strokeWidth={2} dot={{ r: 4, strokeWidth: 2, stroke: "#fff", fill: SERIES[0] }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <DataTable caption="Calibration bins" columns={["Bin", "Predicted", "Observed", "Count"]} rows={shown.calibration.map((c) => [c.bin, fmtPct(c.predicted, 1), fmtPct(c.observed, 1), c.count])} />
            </Card>
            <Card title="What the model relies on" subtitle="Permutation importance: drop in ROC AUC when a feature is shuffled">
              <ul className="space-y-2 px-5 py-4">
                {topFeatures.map((f) => (
                  <li key={f.feature} className="grid grid-cols-[170px_1fr_56px] items-center gap-3 text-xs">
                    <span className="truncate font-mono text-ink-700">{f.feature}</span>
                    <div className="h-2 rounded-full bg-ink-100"><div className="h-2 rounded-full bg-series-1" style={{ width: `${Math.max(0, f.importance / maxImp) * 100}%` }} /></div>
                    <span className="text-right font-mono tabular-nums text-ink-900">{f.importance.toFixed(3)}</span>
                  </li>
                ))}
              </ul>
            </Card>
          </div>
        </>
      )}
      <Card title="Versions" className="mt-4">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-ink-50/60 text-[11px] uppercase tracking-[0.06em] text-ink-500">
              <tr>{["Version", "Trained", "By", "Rows", "ROC AUC", "Brier", ""].map((h) => <th key={h} scope="col" className="px-4 py-2 text-left font-medium">{h}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-ink-100">
              {models.data.map((v) => (
                <tr key={v.id} className={v.version === shown?.version ? "bg-signal-50/50" : ""}>
                  <td className="px-4 py-2.5">
                    <button onClick={() => setSelected(v.version)} className="rounded font-mono text-signal-700 hover:text-signal-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 active:opacity-70">{v.version}</button>
                    {v.is_active && <span className="ml-2 rounded bg-signal-700 px-1.5 py-px text-[10px] uppercase tracking-wider text-white">Active</span>}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-ink-600">{fmtDateTime(v.created_at)}</td>
                  <td className="px-4 py-2.5 text-xs text-ink-600">{v.trained_by}</td>
                  <td className="px-4 py-2.5 font-mono text-xs tabular-nums">{fmtInt(v.n_train)} / {fmtInt(v.n_test)}</td>
                  <td className="px-4 py-2.5 font-mono text-xs tabular-nums">{v.metrics.roc_auc.toFixed(4)}</td>
                  <td className="px-4 py-2.5 font-mono text-xs tabular-nums">{v.metrics.brier.toFixed(4)}</td>
                  <td className="px-4 py-2.5 text-right">{!v.is_active && can("admin") && <Button size="sm" loading={activate.isPending && activate.variables === v.version} onClick={() => activate.mutate(v.version)}>Activate</Button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
