import clsx from "clsx";
import { CalendarClock, Download, FileSpreadsheet, History, LineChart as LineIcon, Play, Sparkles, Target, UploadCloud } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartBox, useAxisProps, useTooltipProps } from "../components/charts";
import { ForecastChart, ModelDetail, primaryMetric } from "../components/ModelDetail";
import { Badge, Button, Card, EmptyState, Field, Modal, PageHeader, Spinner, Tabs } from "../components/ui";
import { api, download } from "../lib/api";
import { useAuth } from "../lib/auth";
import { ALGO_LABELS, num, pct, timeAgo } from "../lib/format";
import { useAsync } from "../lib/hooks";
import { useChartColors } from "../lib/theme";
import { errMsg, useToast } from "../lib/toast";
import type { Dataset, Metrics, MLModel, PredictionRun } from "../lib/types";
import { Select } from "../components/Select";

type Mode = "predict" | "forecast";

export default function Predictive() {
  const { can } = useAuth();
  const toast = useToast();
  const [mode, setMode] = useState<Mode>("predict");
  const models = useAsync(() => api.get<MLModel[]>("/ml/models"), []);
  const datasets = useAsync(() => api.get<Dataset[]>("/ml/datasets"), []);
  const runs = useAsync(() => api.get<PredictionRun[]>("/ml/predictions?limit=30"), []);
  const [run, setRun] = useState<PredictionRun | null>(null);
  const [detail, setDetail] = useState<MLModel | null>(null);

  const ready = (models.data ?? []).filter((m) => m.status === "ready");
  const supervised = ready.filter((m) => m.task !== "forecast");
  const forecasters = ready.filter((m) => m.task === "forecast");
  const modelName = (id: number) => models.data?.find((m) => m.id === id)?.name ?? `Model #${id}`;

  const onRun = (r: PredictionRun) => { setRun(r); void runs.reload(true); };
  const openRun = async (id: number) => { try { setRun(await api.get<PredictionRun>(`/ml/predictions/${id}`)); } catch (e) { toast.error("Could not load run", errMsg(e)); } };
  const exportRun = async (id: number, format: "pdf" | "csv") => {
    try { await download(`/reports/predictions/${id}?format=${format}`); } catch (e) { toast.error("Export failed", errMsg(e)); }
  };

  return (
    <div>
      <PageHeader icon={LineIcon} title="Predictive Analytics" description="Score new data with trained models, forecast time series, and compare model performance - all with honest uncertainty estimates."
                  actions={<Tabs value={mode} onChange={setMode} tabs={[{ id: "predict", label: "Predict", icon: Target }, { id: "forecast", label: "Forecast", icon: CalendarClock }]} />} />

      <div className="space-y-6">
        {mode === "predict"
          ? <PredictPanel models={supervised} loading={models.loading} onRun={onRun} onDetail={setDetail} />
          : <ForecastPanel models={forecasters} datasets={datasets.data ?? []} canTrain={can("analyst")}
                           onTrained={() => void models.reload(true)} onRun={onRun} onDetail={setDetail} />}

        {run && <RunResults run={run} modelName={modelName(run.model_id)} onExport={exportRun} />}

        <ModelComparison models={ready} onDetail={setDetail} />

        <Card icon={History} title="Prediction history" subtitle="Every scoring and forecasting run is stored and can be exported">
          {runs.loading && !runs.data ? <Spinner /> : runs.data?.length ? (
            <>
            <div className="space-y-2.5 md:hidden">
              {runs.data.map((r) => (
                <div key={r.id} className="rounded-2xl border border-white/80 bg-white/50 p-3.5 dark:border-white/10 dark:bg-white/[.04]">
                  <div className="flex items-start justify-between gap-2">
                    <button className="min-w-0 text-left" onClick={() => void openRun(r.id)}>
                      <p className="font-semibold">Run #{r.id} <span className="muted text-xs font-normal">· {r.input_rows} rows · {timeAgo(r.created_at)}</span></p>
                      <p className="muted truncate text-xs">{modelName(r.model_id)}</p>
                    </button>
                    <span className="flex shrink-0">
                      <button className="btn-ghost !px-2 !py-1 text-xs" onClick={() => void exportRun(r.id, "pdf")}>PDF</button>
                      <button className="btn-ghost !px-2 !py-1 text-xs" onClick={() => void exportRun(r.id, "csv")}>CSV</button>
                    </span>
                  </div>
                  <p className="muted mt-1.5 text-xs">{summaryText(r.summary)}</p>
                </div>
              ))}
            </div>
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full min-w-[640px]">
                <thead><tr className="border-b border-slate-200 dark:border-white/5">
                  {["Run", "Model", "Rows", "Summary", "When", "Export"].map((h) => <th key={h} className="table-head">{h}</th>)}
                </tr></thead>
                <tbody>
                  {runs.data.map((r) => (
                    <tr key={r.id} className="border-b border-slate-100 last:border-0 hover:bg-slate-50 dark:border-white/[.03] dark:hover:bg-white/[.02]">
                      <td className="table-cell"><button className="font-semibold hover:text-brand-600 dark:hover:text-brand-400" onClick={() => void openRun(r.id)}>#{r.id}</button></td>
                      <td className="table-cell text-sm">{modelName(r.model_id)}</td>
                      <td className="table-cell">{r.input_rows}</td>
                      <td className="table-cell muted text-xs">{summaryText(r.summary)}</td>
                      <td className="table-cell muted text-xs">{timeAgo(r.created_at)}</td>
                      <td className="table-cell whitespace-nowrap">
                        <button className="btn-ghost !px-2 !py-1 text-xs" onClick={() => void exportRun(r.id, "pdf")}>PDF</button>
                        <button className="btn-ghost !px-2 !py-1 text-xs" onClick={() => void exportRun(r.id, "csv")}>CSV</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            </>
          ) : <EmptyState icon={History} title="No predictions yet" description="Run a prediction or forecast to see it here." />}
        </Card>
      </div>

      <Modal open={!!detail} onClose={() => setDetail(null)} title={detail ? `${detail.name} - evaluation` : ""} wide>
        {detail && <ModelDetail model={detail} />}
      </Modal>
    </div>
  );
}

function summaryText(s: Metrics | null): string {
  if (!s) return "-";
  switch (s.task) {
    case "classification": return `${Object.entries(s.prediction_distribution ?? {}).map(([k, v]) => `${k}: ${v}`).join(", ")}${s.mean_confidence != null ? ` · mean confidence ${pct(s.mean_confidence)}` : ""}`;
    case "regression": return `mean ${num(s.mean_prediction)} (range ${num(s.min_prediction)} – ${num(s.max_prediction)})`;
    case "clustering": return Object.entries(s.cluster_counts ?? {}).map(([k, v]) => `cluster ${k}: ${v}`).join(", ");
    case "anomaly": return `${s.anomalies} anomalies (${pct(s.anomaly_rate)})`;
    case "forecast": return `${s.horizon} periods · mean ${num(s.mean_forecast)}`;
    default: return "-";
  }
}

function useFullModel(id: number | null) {
  const [model, setModel] = useState<MLModel | null>(null);
  useEffect(() => {
    let live = true;
    setModel(null);
    if (id) api.get<MLModel>(`/ml/models/${id}`).then((m) => live && setModel(m)).catch(() => undefined);
    return () => { live = false; };
  }, [id]);
  return model;
}

function ModelPicker({ models, value, onChange }: { models: MLModel[]; value: number | null; onChange: (id: number) => void }) {
  return (
    <Field label="Model">
      <Select className="input" value={value ?? ""} onChange={(e) => onChange(Number(e.target.value))}>
        {models.map((m) => <option key={m.id} value={m.id}>#{m.id} · {m.name} ({primaryMetric(m).label} {primaryMetric(m).value})</option>)}
      </Select>
    </Field>
  );
}

function PredictPanel({ models, loading, onRun, onDetail }:
  { models: MLModel[]; loading: boolean; onRun: (r: PredictionRun) => void; onDetail: (m: MLModel) => void }) {
  const toast = useToast();
  const [id, setId] = useState<number | null>(null);
  const [input, setInput] = useState<"file" | "manual">("file");
  const [values, setValues] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  useEffect(() => { if ((!id || !models.some((m) => m.id === id)) && models.length) setId(models[0].id); }, [models, id]);
  const model = useFullModel(id);
  const raw: string[] = useMemo(() => model?.metrics?.raw_features ?? model?.features ?? [], [model]);
  useEffect(() => { setValues({}); }, [id]);

  const scoreFile = async (f: File | undefined) => {
    if (!f || !id) return;
    setBusy(true);
    try {
      const fd = new FormData(); fd.append("file", f);
      const r = await api.upload<PredictionRun>(`/ml/models/${id}/predict-file`, fd);
      toast.success(`Scored ${r.input_rows} rows`); onRun(r);
    } catch (e) { toast.error("Scoring failed", errMsg(e)); } finally { setBusy(false); }
  };
  const scoreManual = async () => {
    if (!id) return;
    const row: Record<string, unknown> = {};
    for (const f of raw) {
      const v = (values[f] ?? "").trim();
      row[f] = v === "" ? null : !isNaN(Number(v)) ? Number(v) : v;
    }
    setBusy(true);
    try { const r = await api.post<PredictionRun>(`/ml/models/${id}/predict`, { rows: [row] }); toast.success("Prediction complete"); onRun(r); }
    catch (e) { toast.error("Prediction failed", errMsg(e)); } finally { setBusy(false); }
  };

  if (loading && !models.length) return <Card><Spinner /></Card>;
  if (!models.length) return <Card><EmptyState icon={Target} title="No trained models" description="Train a classification, regression, clustering or anomaly model on the Machine Learning page first." /></Card>;

  return (
    <Card icon={Sparkles} title="Score new data" subtitle="Uses the exact preprocessing pipeline fitted during training"
          action={model && <button className="btn-ghost !py-1.5 text-xs" onClick={() => onDetail(model)}>View evaluation</button>}>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1fr)_auto] [&>*]:min-w-0">
        <ModelPicker models={models} value={id} onChange={setId} />
        <div className="flex items-end"><Tabs value={input} onChange={setInput} tabs={[{ id: "file", label: "Upload file", icon: FileSpreadsheet }, { id: "manual", label: "Single record" }]} /></div>
      </div>
      {model && (
        <p className="muted mt-3 text-xs">
          <Badge tone="purple">{model.task}</Badge> {ALGO_LABELS[model.algorithm]}{model.target ? <> predicting <b>{model.target}</b></> : null} · required columns: {raw.join(", ")}
        </p>
      )}
      <div className="mt-5">
        {input === "file" ? (
          <div className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 px-6 py-8 text-center dark:border-white/10">
            <UploadCloud className="mb-2 h-8 w-8 text-brand-600 dark:text-brand-400" />
            <p className="text-sm font-medium">Upload a CSV or JSON file with the columns above</p>
            <p className="muted mb-4 text-xs">Up to 10,000 rows. Extra columns are ignored; missing values are imputed as in training.</p>
            <Button loading={busy} icon={UploadCloud} onClick={() => fileRef.current?.click()}>Choose file & predict</Button>
            <input ref={fileRef} type="file" accept=".csv,.json" className="hidden" onChange={(e) => { void scoreFile(e.target.files?.[0]); e.target.value = ""; }} />
          </div>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {raw.map((f) => (
                <Field key={f} label={f}>
                  <input className="input" value={values[f] ?? ""} placeholder="leave blank if unknown" onChange={(e) => setValues({ ...values, [f]: e.target.value })} />
                </Field>
              ))}
            </div>
            <Button className="mt-4" loading={busy} icon={Play} onClick={() => void scoreManual()}>Predict</Button>
          </>
        )}
      </div>
    </Card>
  );
}

function ForecastPanel({ models, datasets, canTrain, onTrained, onRun, onDetail }:
  { models: MLModel[]; datasets: Dataset[]; canTrain: boolean; onTrained: () => void; onRun: (r: PredictionRun) => void; onDetail: (m: MLModel) => void }) {
  const toast = useToast();
  const [dsId, setDsId] = useState<number | null>(null);
  const [dateCol, setDateCol] = useState("");
  const [target, setTarget] = useState("");
  const [horizon, setHorizon] = useState(12);
  const [agg, setAgg] = useState<"sum" | "mean">("sum");
  const [busy, setBusy] = useState<"" | "train" | "run">("");
  const [modelId, setModelId] = useState<number | null>(null);
  const timeDatasets = datasets.filter((d) => d.profile.columns.some((c) => c.kind === "datetime"));
  const ds = timeDatasets.find((d) => d.id === dsId) ?? null;
  useEffect(() => { if (!dsId && timeDatasets.length) setDsId(timeDatasets[0].id); }, [timeDatasets, dsId]);
  useEffect(() => {
    setDateCol(ds?.profile.columns.find((c) => c.kind === "datetime")?.name ?? "");
    const numeric = ds?.profile.columns.filter((c) => c.kind === "numeric").map((c) => c.name) ?? [];
    setTarget(numeric.find((n) => /revenue|sales|demand|amount|value|price|units|count/i.test(n)) ?? numeric[0] ?? "");
  }, [ds]);
  useEffect(() => { if ((!modelId || !models.some((m) => m.id === modelId)) && models.length) setModelId(models[0].id); }, [models, modelId]);
  const model = useFullModel(modelId);

  const trainF = async () => {
    if (!ds || !dateCol || !target) return;
    setBusy("train");
    try {
      const m = await api.post<MLModel>("/ml/forecast/train", { dataset_id: ds.id, date_column: dateCol, target, horizon, aggregation: agg });
      toast.success("Forecast model trained", `Hold-out MAE ${num(m.metrics.mae)} vs naive ${num(m.metrics.baseline_mae)}`);
      onTrained(); setModelId(m.id);
    } catch (e) { toast.error("Forecast training failed", errMsg(e)); } finally { setBusy(""); }
  };
  const runF = async () => {
    if (!modelId) return;
    setBusy("run");
    try { const r = await api.post<PredictionRun>(`/ml/models/${modelId}/forecast`, { horizon }); toast.success(`Forecast ${r.input_rows} periods`); onRun(r); }
    catch (e) { toast.error("Forecast failed", errMsg(e)); } finally { setBusy(""); }
  };

  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-[360px_minmax(0,1fr)] [&>*]:min-w-0">
      <Card icon={CalendarClock} title="Train a forecaster" subtitle="Trend + seasonality regression, validated on the most recent periods">
        {!canTrain ? <p className="muted text-sm">Analyst role required to train models.</p> : !timeDatasets.length ? (
          <EmptyState icon={CalendarClock} title="No time-series dataset" description="Upload a dataset with a date column (e.g. samples/datasets/monthly_sales.csv) on the Machine Learning page." />
        ) : (
          <div className="space-y-3">
            <Field label="Dataset">
              <Select className="input" value={dsId ?? ""} onChange={(e) => setDsId(Number(e.target.value))}>
                {timeDatasets.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </Select>
            </Field>
            <Field label="Date column">
              <Select className="input" value={dateCol} onChange={(e) => setDateCol(e.target.value)}>
                {ds?.profile.columns.filter((c) => c.kind === "datetime").map((c) => <option key={c.name}>{c.name}</option>)}
              </Select>
            </Field>
            <Field label="Value to forecast">
              <Select className="input" value={target} onChange={(e) => setTarget(e.target.value)}>
                {ds?.profile.columns.filter((c) => c.kind === "numeric").map((c) => <option key={c.name}>{c.name}</option>)}
              </Select>
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Horizon (periods)"><input type="number" min={1} max={365} className="input" value={horizon} onChange={(e) => setHorizon(Math.max(1, Math.min(365, Number(e.target.value) || 1)))} /></Field>
              <Field label="Aggregate duplicates">
                <Select className="input" value={agg} onChange={(e) => setAgg(e.target.value as "sum" | "mean")}><option value="sum">Sum</option><option value="mean">Mean</option></Select>
              </Field>
            </div>
            <Button className="w-full" loading={busy === "train"} disabled={!!busy} icon={Sparkles} onClick={() => void trainF()}>Train forecast model</Button>
          </div>
        )}
      </Card>

      <Card icon={LineIcon} title={model ? model.name : "Forecast"} subtitle={model ? `Hold-out MAE ${num(model.metrics.mae)} vs naive ${num(model.metrics.baseline_mae)} · ${model.metrics.frequency}` : "Train or select a forecasting model"}
            action={model && <button className="btn-ghost !py-1.5 text-xs" onClick={() => onDetail(model)}>Full evaluation</button>}>
        {models.length ? (
          <>
            <div className="mb-4 flex flex-wrap items-end gap-3">
              <div className="min-w-[240px] flex-1"><ModelPicker models={models} value={modelId} onChange={setModelId} /></div>
              <Button loading={busy === "run"} disabled={!!busy} icon={Play} onClick={() => void runF()}>Run & save forecast ({horizon})</Button>
            </div>
            {model?.metrics?.history ? <ForecastChart history={model.metrics.history} forecast={model.metrics.forecast ?? []} test={model.metrics.test_predictions} /> : <Spinner />}
          </>
        ) : <EmptyState icon={LineIcon} title="No forecasting models" description="Train one with the form on the left." />}
      </Card>
    </div>
  );
}

function RunResults({ run, modelName, onExport }: { run: PredictionRun; modelName: string; onExport: (id: number, f: "pdf" | "csv") => void }) {
  const rows = run.results ?? [];
  const s = run.summary ?? {};
  const isForecast = s.task === "forecast";
  const inputCols = !isForecast && rows[0]?.input ? Object.keys(rows[0].input).slice(0, 6) : [];
  return (
    <Card icon={Target} title={`Results - run #${run.id}`} subtitle={`${modelName} · ${run.input_rows} rows · ${summaryText(s)}`}
          action={<div className="flex gap-1.5">
            <Button variant="secondary" className="!py-1.5 text-xs" icon={Download} onClick={() => onExport(run.id, "pdf")}>PDF</Button>
            <Button variant="secondary" className="!py-1.5 text-xs" icon={Download} onClick={() => onExport(run.id, "csv")}>CSV</Button>
          </div>}>
      {s.uncertainty_method && <p className="muted mb-3 text-xs">Uncertainty: {s.uncertainty_method}</p>}
      <div className="max-h-[420px] overflow-auto">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-[#FBF8EE] dark:bg-[#121212]"><tr className="border-b border-slate-200 dark:border-white/5">
            {isForecast ? ["Date", "Forecast", "Lower 95%", "Upper 95%"].map((h) => <th key={h} className="table-head">{h}</th>)
              : <>{["#", ...inputCols].map((h) => <th key={h} className="table-head">{h}</th>)}<th className="table-head">Prediction</th><th className="table-head">Confidence / range</th></>}
          </tr></thead>
          <tbody>
            {rows.slice(0, 500).map((r, i) => (
              <tr key={i} className="border-b border-slate-100 last:border-0 dark:border-white/[.03]">
                {isForecast ? (
                  <><td className="table-cell">{r.date}</td><td className="table-cell font-semibold">{num(r.forecast)}</td><td className="table-cell">{num(r.lower)}</td><td className="table-cell">{num(r.upper)}</td></>
                ) : (
                  <>
                    <td className="table-cell muted">{r.row + 1}</td>
                    {inputCols.map((c) => <td key={c} className="table-cell text-xs">{String(r.input?.[c] ?? "")}</td>)}
                    <td className="table-cell"><span className={clsx("font-semibold", r.prediction === "anomaly" && "text-rose-500")}>{typeof r.prediction === "number" ? num(r.prediction) : String(r.prediction)}</span></td>
                    <td className="table-cell text-xs">
                      {r.confidence != null ? <ConfidenceBar value={r.confidence} />
                        : r.lower != null ? `${num(r.lower)} – ${num(r.upper)}`
                        : r.anomaly_score != null ? `score ${num(r.anomaly_score, 3)}`
                        : r.distance_to_centroid != null ? `distance ${num(r.distance_to_centroid, 3)}` : "-"}
                    </td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length > 500 && <p className="muted mt-2 text-xs">Showing first 500 of {rows.length} rows - export CSV for all.</p>}
      </div>
    </Card>
  );
}

function ConfidenceBar({ value }: { value: number }) {
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-slate-200 dark:bg-white/10">
        <div className={clsx("h-full rounded-full", value > 0.8 ? "bg-emerald-500" : value > 0.6 ? "bg-amber-500" : "bg-rose-500")} style={{ width: `${value * 100}%` }} />
      </div>
      {pct(value)}
    </div>
  );
}

function ModelComparison({ models, onDetail }: { models: MLModel[]; onDetail: (m: MLModel) => void }) {
  const c = useChartColors();
  const axis = useAxisProps();
  const tooltip = useTooltipProps();
  const tasks = Array.from(new Set(models.map((m) => m.task)));
  const [task, setTask] = useState<string>("");
  useEffect(() => { if (!tasks.includes(task) && tasks.length) setTask(tasks[0]); }, [tasks, task]);
  const rows = models.filter((m) => m.task === task);
  if (!models.length) return null;
  const data = rows.slice(0, 12).map((m) => ({ name: `#${m.id} ${ALGO_LABELS[m.algorithm] ?? m.algorithm}`, value: primaryMetric(m).raw ?? 0, model: m }));
  return (
    <Card icon={Target} title="Model performance comparison" subtitle={`${primaryMetric({ task } as MLModel).label}, measured on held-out data`}
          action={<Select className="input !w-auto !py-1.5 text-xs" value={task} onChange={(e) => setTask(e.target.value)}>{tasks.map((t) => <option key={t}>{t}</option>)}</Select>}>
      <ChartBox height={240}>
        <ResponsiveContainer>
          <BarChart data={data} margin={{ left: -10, right: 10, top: 10 }} onClick={(e) => { const p = e?.activePayload?.[0]?.payload; if (p) onDetail(p.model); }}>
            <CartesianGrid stroke={c.grid} vertical={false} />
            <XAxis dataKey="name" {...axis} interval={0} angle={-15} textAnchor="end" height={60} />
            <YAxis {...axis} />
            <Tooltip {...tooltip} formatter={(v: unknown) => num(v)} />
            <Bar dataKey="value" name={primaryMetric({ task } as MLModel).label} radius={[6, 6, 0, 0]} className="cursor-pointer">
              {data.map((_, i) => <Cell key={i} fill={c.series[i % c.series.length]} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </ChartBox>
      <p className="muted mt-2 text-xs">{task === "forecast" ? "Lower MAE is better." : task === "anomaly" ? "Anomaly rate is descriptive, not a quality score." : "Higher is better."} Click a bar for full metrics.</p>
    </Card>
  );
}
