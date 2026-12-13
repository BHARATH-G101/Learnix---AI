import { Info } from "lucide-react";
import {
  Area, Bar, BarChart, CartesianGrid, ComposedChart, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter,
  ScatterChart, Tooltip, XAxis, YAxis, ZAxis,
} from "recharts";
import { ALGO_LABELS, formatDate, num, pct } from "../lib/format";
import { useChartColors } from "../lib/theme";
import type { Metrics, MLModel } from "../lib/types";
import { ChartBox, ChartLegend, useAxisProps, useTooltipProps } from "./charts";
import { Badge, MetricTile, StatusBadge } from "./ui";

export function primaryMetric(m: MLModel): { label: string; value: string; raw: number | null } {
  const x = m.metrics ?? {};
  switch (m.task) {
    case "classification": return { label: "F1 (weighted)", value: num(x.f1), raw: x.f1 ?? null };
    case "regression": return { label: "R²", value: num(x.r2), raw: x.r2 ?? null };
    case "clustering": return { label: "Silhouette", value: num(x.silhouette), raw: x.silhouette ?? null };
    case "anomaly": return { label: "Anomaly rate", value: pct(x.anomaly_rate), raw: x.anomaly_rate ?? null };
    case "forecast": return { label: "MAE", value: num(x.mae), raw: x.mae ?? null };
    default: return { label: "-", value: "-", raw: null };
  }
}

function ConfusionMatrix({ labels, matrix }: { labels: string[]; matrix: number[][] }) {
  const max = Math.max(1, ...matrix.flat());
  return (
    <div className="overflow-x-auto">
      <table className="text-xs">
        <thead>
          <tr><th className="p-1" /><th colSpan={labels.length} className="muted p-1 text-center font-semibold">Predicted</th></tr>
          <tr><th className="muted p-1 text-right font-semibold">Actual</th>{labels.map((l) => <th key={l} className="p-1 font-medium">{l}</th>)}</tr>
        </thead>
        <tbody>
          {matrix.map((row, i) => (
            <tr key={i}>
              <td className="p-1 pr-2 text-right font-medium">{labels[i]}</td>
              {row.map((v, j) => (
                <td key={j} className="p-0.5">
                  <div className="grid h-11 min-w-[44px] place-items-center rounded-md font-semibold"
                       style={{ background: `rgba(${i === j ? "226,189,85" : "196,105,61"},${0.1 + (0.8 * v) / max})`, color: v / max > 0.5 ? "#1F1606" : undefined }}>
                    {v}
                  </div>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Projection({ points, colorBy }: { points: { x: number; y: number; label: string | number }[]; colorBy: "cluster" | "anomaly" }) {
  const c = useChartColors();
  const axis = useAxisProps();
  const tooltip = useTooltipProps();
  const groups = Array.from(new Set(points.map((p) => String(p.label)))).sort();
  const color = (g: string, i: number) => (colorBy === "anomaly" ? (g === "anomaly" ? "#C4693D" : c.primary) : c.series[i % c.series.length]);
  return (
    <>
      <ChartBox height={300}>
        <ResponsiveContainer>
          <ScatterChart margin={{ left: -10, right: 10, top: 10 }}>
            <CartesianGrid stroke={c.grid} />
            <XAxis type="number" dataKey="x" name="PC1" {...axis} />
            <YAxis type="number" dataKey="y" name="PC2" {...axis} />
            <ZAxis range={[28, 28]} />
            <Tooltip {...tooltip} />
            {groups.map((g, i) => <Scatter key={g} name={colorBy === "cluster" ? `Cluster ${g}` : g} data={points.filter((p) => String(p.label) === g)}
                                           fill={color(g, i)} fillOpacity={0.7} />)}
          </ScatterChart>
        </ResponsiveContainer>
      </ChartBox>
      <ChartLegend items={groups.map((g, i) => ({ label: colorBy === "cluster" ? `Cluster ${g}` : g, color: color(g, i) }))} />
    </>
  );
}

export function ForecastChart({ history, forecast, test }: { history: Metrics[]; forecast: Metrics[]; test?: Metrics[] }) {
  const c = useChartColors();
  const axis = useAxisProps();
  const tooltip = useTooltipProps();
  const data = [
    ...history.map((h) => ({ date: h.date, actual: h.actual, fitted: h.fitted })),
    ...forecast.map((f) => ({ date: f.date, forecast: f.forecast, band: [f.lower, f.upper] })),
  ];
  return (
    <>
      <ChartBox height={320}>
        <ResponsiveContainer>
          <ComposedChart data={data} margin={{ left: 0, right: 10, top: 10 }}>
            <CartesianGrid stroke={c.grid} vertical={false} />
            <XAxis dataKey="date" {...axis} minTickGap={30} />
            <YAxis {...axis} tickFormatter={(v) => num(v, 0)} width={60} />
            <Tooltip {...tooltip} formatter={(v: unknown) => (Array.isArray(v) ? `${num(v[0])} – ${num(v[1])}` : num(v))} />
            <Area dataKey="band" name="95% interval" stroke="none" fill={c.band} fillOpacity={1} />
            <Line dataKey="actual" name="Actual" stroke={c.primary} strokeWidth={2} dot={false} />
            <Line dataKey="fitted" name="Model fit" stroke={c.tertiary} strokeWidth={1.5} strokeDasharray="4 3" dot={false} />
            <Line dataKey="forecast" name="Forecast" stroke={c.secondary} strokeWidth={2.5} dot={{ r: 2 }} />
            {test?.length ? <ReferenceLine x={test[0].date} stroke={c.axis} strokeDasharray="3 3" label={{ value: "hold-out", fill: c.axis, fontSize: 10 }} /> : null}
          </ComposedChart>
        </ResponsiveContainer>
      </ChartBox>
      <ChartLegend items={[{ label: "Actual", color: c.primary }, { label: "Model fit", color: c.tertiary }, { label: "Forecast", color: c.secondary }, { label: "95% interval", color: c.band }]} />
    </>
  );
}

export function ModelDetail({ model }: { model: MLModel }) {
  const m = model.metrics ?? {};
  const c = useChartColors();
  const axis = useAxisProps();
  const tooltip = useTooltipProps();
  const tiles: [string, string, string?, boolean?][] = [];
  if (model.task === "classification") {
    tiles.push(["Accuracy", pct(m.accuracy), `baseline ${pct(m.baseline_accuracy)}`, m.accuracy > m.baseline_accuracy],
      ["Precision", num(m.precision), "weighted"], ["Recall", num(m.recall), "weighted"], ["F1-score", num(m.f1), `macro ${num(m.f1_macro)}`]);
    if (m.roc_auc != null) tiles.push(["ROC AUC", num(m.roc_auc)]);
  } else if (model.task === "regression") {
    tiles.push(["R²", num(m.r2), "variance explained", m.r2 > 0], ["RMSE", num(m.rmse), `baseline ${num(m.baseline_rmse)}`, m.rmse < m.baseline_rmse],
      ["MAE", num(m.mae)], ["MAPE", m.mape != null ? `${num(m.mape, 1)}%` : "-"]);
  } else if (model.task === "clustering") {
    tiles.push(["Clusters", String(m.n_clusters)], ["Silhouette", num(m.silhouette), "-1 to 1, higher is better"],
      ["Davies-Bouldin", num(m.davies_bouldin), "lower is better"], ["Calinski-Harabasz", num(m.calinski_harabasz, 1), "higher is better"]);
  } else if (model.task === "anomaly") {
    tiles.push(["Anomalies", String(m.anomalies)], ["Anomaly rate", pct(m.anomaly_rate), m.contamination_source ? `expected ${pct(m.contamination)}: ${m.contamination_source}` : undefined], ["Rows", String(m.rows)]);
    if (m.label_validation) tiles.push(["Recall vs labels", num(m.label_validation.recall)], ["Precision vs labels", num(m.label_validation.precision)]);
  } else if (model.task === "forecast") {
    tiles.push(["MAE", num(m.mae), `naive ${num(m.baseline_mae)}`, m.mae < m.baseline_mae], ["RMSE", num(m.rmse), `naive ${num(m.baseline_rmse)}`],
      ["MAPE", m.mape != null ? `${num(m.mape, 1)}%` : "-"], ["Frequency", m.frequency, `${m.periods} periods`]);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={model.status} />
        <Badge tone="purple">{model.task}</Badge>
        <Badge tone="blue">{ALGO_LABELS[model.algorithm] ?? model.algorithm}</Badge>
        {model.target && <Badge>target: {model.target}</Badge>}
        <span className="muted text-xs">Trained {formatDate(model.created_at, true)} · {num(model.training_seconds, 2)} s</span>
      </div>
      {model.error && <p className="rounded-xl bg-rose-500/10 p-3 text-sm text-rose-500">{model.error}</p>}
      {tiles.length > 0 && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
          {tiles.map(([l, v, h, g]) => <MetricTile key={l} label={l} value={v} hint={h} good={g} />)}
        </div>
      )}
      <p className="muted flex items-start gap-1.5 text-xs"><Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
        Evaluation: {m.evaluation ?? "-"}{m.test_rows ? ` (${m.train_rows} training rows, ${m.test_rows} test rows)` : ""}.
        {m.cv ? ` ${m.cv.folds}-fold cross-validation ${m.cv.metric}: ${num(m.cv.mean)} ± ${num(m.cv.std)}.` : ""}
      </p>

      <div className="grid gap-6 lg:grid-cols-2">
        {m.confusion_matrix && (
          <div><p className="label">Confusion matrix (test set)</p><ConfusionMatrix labels={m.labels} matrix={m.confusion_matrix} /></div>
        )}
        {m.feature_importance?.length > 0 && (
          <div>
            <p className="label">Feature importance (permutation, held-out)</p>
            <ChartBox height={Math.max(180, Math.min(12, m.feature_importance.length) * 26)}>
              <ResponsiveContainer>
                <BarChart data={m.feature_importance.slice(0, 12)} layout="vertical" margin={{ left: 10, right: 10 }}>
                  <XAxis type="number" {...axis} />
                  <YAxis type="category" dataKey="feature" width={130} {...axis} />
                  <Tooltip {...tooltip} />
                  <Bar dataKey="importance" fill={c.secondary} radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </ChartBox>
          </div>
        )}
        {m.actual_vs_predicted && (
          <div>
            <p className="label">Actual vs predicted (test set)</p>
            <ChartBox height={280}>
              <ResponsiveContainer>
                <ScatterChart margin={{ left: 0, right: 10, top: 10 }}>
                  <CartesianGrid stroke={c.grid} />
                  <XAxis type="number" dataKey="actual" name="Actual" {...axis} tickFormatter={(v) => num(v, 0)} />
                  <YAxis type="number" dataKey="predicted" name="Predicted" {...axis} tickFormatter={(v) => num(v, 0)} width={60} />
                  <ZAxis range={[24, 24]} />
                  <Tooltip {...tooltip} />
                  <Scatter data={m.actual_vs_predicted} fill={c.primary} fillOpacity={0.7} />
                </ScatterChart>
              </ResponsiveContainer>
            </ChartBox>
          </div>
        )}
        {m.projection && (
          <div><p className="label">2-D PCA projection ({pct((m.explained_variance?.[0] ?? 0) + (m.explained_variance?.[1] ?? 0))} variance)</p>
            <Projection points={m.projection} colorBy={model.task === "anomaly" ? "anomaly" : "cluster"} /></div>
        )}
        {m.k_search?.length > 0 && (
          <div>
            <p className="label">Choosing k (silhouette by number of clusters)</p>
            <ChartBox height={220}>
              <ResponsiveContainer>
                <LineChart data={m.k_search} margin={{ left: -10, right: 10, top: 10 }}>
                  <CartesianGrid stroke={c.grid} vertical={false} />
                  <XAxis dataKey="k" {...axis} /><YAxis {...axis} /><Tooltip {...tooltip} />
                  <Line dataKey="silhouette" stroke={c.primary} strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </ChartBox>
          </div>
        )}
        {m.cluster_profiles && (
          <div className="overflow-x-auto">
            <p className="label">Cluster profiles (feature means)</p>
            <table className="w-full text-xs">
              <thead><tr>{Object.keys(m.cluster_profiles[0]).map((k) => <th key={k} className="table-head !px-2">{k}</th>)}</tr></thead>
              <tbody>{m.cluster_profiles.map((p: Metrics, i: number) => <tr key={i} className="border-t border-slate-100 dark:border-white/5">{Object.values(p).map((v, j) => <td key={j} className="px-2 py-1.5">{num(v, 2)}</td>)}</tr>)}</tbody>
            </table>
          </div>
        )}
        {m.top_anomalies && (
          <div className="overflow-x-auto lg:col-span-2">
            <p className="label">Most anomalous rows</p>
            <table className="w-full text-xs">
              <thead><tr>{Object.keys(m.top_anomalies[0] ?? {}).map((k) => <th key={k} className="table-head !px-2">{k}</th>)}</tr></thead>
              <tbody>{m.top_anomalies.map((r: Metrics, i: number) => <tr key={i} className="border-t border-slate-100 dark:border-white/5">{Object.values(r).map((v, j) => <td key={j} className="px-2 py-1.5">{num(v, 3)}</td>)}</tr>)}</tbody>
            </table>
          </div>
        )}
      </div>
      {model.task === "forecast" && m.history && <ForecastChart history={m.history} forecast={m.forecast ?? []} test={m.test_predictions} />}
      {m.excluded_columns?.length > 0 && (
        <p className="muted text-xs">Not used as features: {m.excluded_columns.map((e: Metrics) => `${e.column} (${e.reason})`).join("; ")}</p>
      )}
    </div>
  );
}
