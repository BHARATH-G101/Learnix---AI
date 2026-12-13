import clsx from "clsx";
import { BarChart3, BrainCircuit, Database, Eye, FlaskConical, GitCompare, Table2, Trash2, UploadCloud } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartBox, useAxisProps, useTooltipProps } from "../components/charts";
import { ModelDetail, primaryMetric } from "../components/ModelDetail";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Modal, PageHeader, Spinner, StatusBadge } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { ALGO_LABELS, num, timeAgo } from "../lib/format";
import { useAsync } from "../lib/hooks";
import { useChartColors } from "../lib/theme";
import { errMsg, useToast } from "../lib/toast";
import type { Dataset, MLModel } from "../lib/types";
import { Select } from "../components/Select";

type Task = "classification" | "regression" | "clustering" | "anomaly";
const TASKS: { id: Task; label: string; text: string }[] = [
  { id: "classification", label: "Classification", text: "Predict a category" },
  { id: "regression", label: "Regression", text: "Predict a number" },
  { id: "clustering", label: "Clustering", text: "Find natural groups" },
  { id: "anomaly", label: "Anomaly detection", text: "Spot unusual records" },
];

export default function MachineLearning() {
  const { can } = useAuth();
  const toast = useToast();
  const c = useChartColors();
  const axis = useAxisProps();
  const tooltip = useTooltipProps();
  const datasets = useAsync(() => api.get<Dataset[]>("/ml/datasets"), []);
  const algos = useAsync(() => api.get<Record<string, { id: string; label: string }[]>>("/ml/algorithms"), []);
  const models = useAsync(() => api.get<MLModel[]>("/ml/models"), []);
  const [dsId, setDsId] = useState<number | null>(null);
  const [task, setTask] = useState<Task>("classification");
  const [algorithm, setAlgorithm] = useState("");
  const [target, setTarget] = useState("");
  const [features, setFeatures] = useState<string[]>([]);
  const [nClusters, setNClusters] = useState("auto");
  const [contamination, setContamination] = useState("auto");
  const [busy, setBusy] = useState<"" | "train" | "compare" | "upload">("");
  const [detail, setDetail] = useState<MLModel | null>(null);
  const [preview, setPreview] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const ds = datasets.data?.find((d) => d.id === dsId) ?? null;
  useEffect(() => { if (!dsId && datasets.data?.length) setDsId(datasets.data[0].id); }, [datasets.data, dsId]);
  useEffect(() => { setAlgorithm(algos.data?.[task]?.[0]?.id ?? ""); }, [task, algos.data]);

  const usable = useMemo(() => ds?.profile.columns.filter((col) => ["numeric", "categorical", "datetime"].includes(col.kind)) ?? [], [ds]);
  const targetOptions = useMemo(() => {
    if (!ds) return [];
    if (task === "classification") return ds.profile.columns.filter((col) => col.kind === "categorical" || (col.kind === "numeric" && col.unique <= 20));
    if (task === "regression") return ds.profile.columns.filter((col) => col.kind === "numeric");
    if (task === "anomaly") return ds.profile.columns.filter((col) => col.unique <= 2);
    return [];
  }, [ds, task]);
  useEffect(() => {
    const t = targetOptions[targetOptions.length - 1]?.name ?? "";
    setTarget(task === "anomaly" ? "" : t);
  }, [targetOptions, task]);
  useEffect(() => { setFeatures(usable.map((u) => u.name).filter((n) => n !== target)); }, [usable, target]);

  const upload = async (f: File | undefined) => {
    if (!f) return;
    setBusy("upload");
    try {
      const fd = new FormData(); fd.append("file", f);
      const d = await api.upload<Dataset>("/ml/datasets", fd);
      toast.success("Dataset uploaded", `${d.rows.toLocaleString()} rows profiled.`);
      await datasets.reload(true); setDsId(d.id);
    } catch (e) { toast.error("Upload failed", errMsg(e)); } finally { setBusy(""); }
  };

  const params = () => {
    if (task === "clustering") return { n_clusters: nClusters === "auto" ? "auto" : Number(nClusters) };
    if (task === "anomaly") return { contamination: contamination === "auto" ? "auto" : Number(contamination) };
    return {};
  };

  const train = async () => {
    if (!ds) return;
    if ((task === "classification" || task === "regression") && !target) { toast.warning("Choose a target column"); return; }
    if (!features.length) { toast.warning("Select at least one feature"); return; }
    setBusy("train");
    try {
      const m = await api.post<MLModel>("/ml/train", { dataset_id: ds.id, task, algorithm, target: target || null, features, params: params() });
      toast.success("Model trained", `${primaryMetric(m).label}: ${primaryMetric(m).value}`);
      void models.reload(true);
      setDetail(await api.get<MLModel>(`/ml/models/${m.id}`));
    } catch (e) { toast.error("Training failed", errMsg(e)); void models.reload(true); } finally { setBusy(""); }
  };

  const compare = async () => {
    if (!ds || !target) return;
    setBusy("compare");
    try {
      const r = await api.post<MLModel[]>("/ml/compare", { dataset_id: ds.id, task, target, features });
      toast.success(`Trained and compared ${r.length} algorithms`);
      void models.reload(true);
    } catch (e) { toast.error("Comparison failed", errMsg(e)); } finally { setBusy(""); }
  };

  const removeModel = async (m: MLModel) => {
    if (!confirm(`Delete model "${m.name}"?`)) return;
    try { await api.del(`/ml/models/${m.id}`); toast.success("Model deleted"); void models.reload(true); } catch (e) { toast.error("Delete failed", errMsg(e)); }
  };
  const removeDataset = async (d: Dataset) => {
    if (!confirm(`Delete dataset "${d.name}"? Models trained on it are kept.`)) return;
    try { await api.del(`/ml/datasets/${d.id}`); setDsId(null); void datasets.reload(true); } catch (e) { toast.error("Delete failed", errMsg(e)); }
  };
  const open = async (m: MLModel) => { try { setDetail(await api.get<MLModel>(`/ml/models/${m.id}`)); } catch (e) { toast.error("Could not load model", errMsg(e)); } };

  const comparison = useMemo(() => (models.data ?? [])
    .filter((m) => m.status === "ready" && m.dataset_id === dsId && m.task === task && (task === "clustering" || task === "anomaly" || m.target === target))
    .map((m) => ({ name: `${ALGO_LABELS[m.algorithm] ?? m.algorithm} #${m.id}`, value: primaryMetric(m).raw ?? 0 }))
    .slice(0, 12), [models.data, dsId, task, target]);

  return (
    <div>
      <PageHeader icon={BrainCircuit} title="Machine Learning" description="Upload datasets, train classification, regression, clustering and anomaly-detection models, and evaluate them on held-out data." />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[320px_minmax(0,1fr)] [&>*]:min-w-0">
        <Card icon={Database} title="Datasets" action={can("analyst") && (
          <><Button variant="secondary" className="!py-1.5 text-xs" loading={busy === "upload"} icon={UploadCloud} onClick={() => fileRef.current?.click()}>Upload</Button>
            <input ref={fileRef} type="file" accept=".csv,.json" className="hidden" onChange={(e) => { void upload(e.target.files?.[0]); e.target.value = ""; }} /></>)}>
          {datasets.loading && !datasets.data ? <Spinner /> : datasets.data?.length ? (
            <div className="space-y-1.5">
              {datasets.data.map((d) => (
                <div key={d.id} className={clsx("group flex items-center gap-2 rounded-xl border px-3 py-2.5 transition",
                  d.id === dsId ? "border-brand-500 bg-brand-500/5" : "border-transparent hover:bg-slate-100 dark:hover:bg-white/5")}>
                  <button className="min-w-0 flex-1 text-left" onClick={() => setDsId(d.id)}>
                    <p className="truncate text-sm font-semibold">{d.name}</p>
                    <p className="muted text-[11px]">{d.rows.toLocaleString()} rows · {d.profile.columns.length} columns · {timeAgo(d.created_at)}</p>
                  </button>
                  {can("analyst") && <button className="muted hidden hover:text-rose-500 group-hover:block" onClick={() => void removeDataset(d)} aria-label="Delete dataset"><Trash2 className="h-4 w-4" /></button>}
                </div>
              ))}
            </div>
          ) : <EmptyState icon={Database} title="No datasets" description="Upload a CSV or JSON file. Samples are in samples/datasets." />}
        </Card>

        <div className="min-w-0 space-y-6">
          {ds ? (
            <Card icon={Table2} title={ds.name} subtitle={`${ds.rows.toLocaleString()} rows · ${ds.filename}`}
                  action={<button className="btn-ghost !py-1.5 text-xs" onClick={() => setPreview(true)}><Eye className="h-3.5 w-3.5" /> Preview rows</button>}>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px]">
                  <thead><tr className="border-b border-slate-200 dark:border-white/5">
                    {["Column", "Type", "Missing", "Unique", "Summary"].map((h) => <th key={h} className="table-head">{h}</th>)}
                  </tr></thead>
                  <tbody>
                    {ds.profile.columns.map((col) => (
                      <tr key={col.name} className="border-b border-slate-100 last:border-0 dark:border-white/[.03]">
                        <td className="table-cell font-medium">{col.name}</td>
                        <td className="table-cell"><Badge tone={col.kind === "numeric" ? "blue" : col.kind === "categorical" ? "purple" : col.kind === "datetime" ? "amber" : "gray"}>{col.kind}</Badge></td>
                        <td className="table-cell">{col.missing}</td>
                        <td className="table-cell">{col.unique}</td>
                        <td className="table-cell muted text-xs">
                          {col.kind === "numeric" ? `min ${num(col.min)} · mean ${num(col.mean)} · max ${num(col.max)}`
                            : col.top_values ? Object.entries(col.top_values).slice(0, 3).map(([k, v]) => `${k} (${v})`).join(", ") : col.sample.join(", ")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          ) : null}

          {ds && can("analyst") && (
            <Card icon={FlaskConical} title="Train a model" subtitle="Metrics are computed on a 20% hold-out set the model never sees during training">
              <div className="mb-5 grid grid-cols-2 gap-2 lg:grid-cols-4">
                {TASKS.map((t) => (
                  <button key={t.id} onClick={() => setTask(t.id)}
                          className={clsx("rounded-xl border p-3 text-left transition", task === t.id ? "border-brand-500 bg-brand-500/5 ring-4 ring-brand-500/10" : "border-slate-200 hover:border-brand-500/40 dark:border-white/10")}>
                    <p className="text-sm font-semibold">{t.label}</p><p className="muted text-xs">{t.text}</p>
                  </button>
                ))}
              </div>
              <div className="grid gap-4 md:grid-cols-3">
                <Field label="Algorithm">
                  <Select className="input" value={algorithm} onChange={(e) => setAlgorithm(e.target.value)}>
                    {algos.data?.[task]?.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
                  </Select>
                </Field>
                {(task === "classification" || task === "regression") && (
                  <Field label="Target column" hint={!targetOptions.length ? `No suitable ${task} target in this dataset` : undefined}>
                    <Select className="input" value={target} onChange={(e) => setTarget(e.target.value)}>
                      {targetOptions.map((t) => <option key={t.name} value={t.name}>{t.name}</option>)}
                    </Select>
                  </Field>
                )}
                {task === "anomaly" && (
                  <Field label="Label column (optional)" hint="Used only to validate detections">
                    <Select className="input" value={target} onChange={(e) => setTarget(e.target.value)}>
                      <option value="">None</option>
                      {targetOptions.map((t) => <option key={t.name} value={t.name}>{t.name}</option>)}
                    </Select>
                  </Field>
                )}
                {task === "clustering" && (
                  <Field label="Number of clusters">
                    <Select className="input" value={nClusters} onChange={(e) => setNClusters(e.target.value)}>
                      <option value="auto">Auto (best silhouette)</option>
                      {[2, 3, 4, 5, 6, 7, 8].map((k) => <option key={k} value={k}>{k}</option>)}
                    </Select>
                  </Field>
                )}
                {task === "anomaly" && (
                  <Field label="Expected anomaly share">
                    <Select className="input" value={contamination} onChange={(e) => setContamination(e.target.value)}>
                      <option value="auto">Auto (label rate, else 5%)</option>
                      {["0.01", "0.02", "0.03", "0.05", "0.1"].map((v) => <option key={v} value={v}>{Number(v) * 100}%</option>)}
                    </Select>
                  </Field>
                )}
              </div>
              <div className="mt-4">
                <p className="label">Features ({features.length} selected)</p>
                <div className="flex flex-wrap gap-1.5">
                  {usable.filter((u) => u.name !== target).map((u) => {
                    const on = features.includes(u.name);
                    return (
                      <button key={u.name} onClick={() => setFeatures(on ? features.filter((f) => f !== u.name) : [...features, u.name])}
                              className={clsx("chip border transition", on ? "border-brand-500 bg-brand-500/10 text-brand-600 dark:text-brand-400" : "muted border-slate-200 dark:border-white/10")}>
                        {u.name}
                      </button>
                    );
                  })}
                </div>
              </div>
              <div className="mt-5 flex flex-wrap gap-2">
                <Button loading={busy === "train"} disabled={!!busy} icon={BrainCircuit} onClick={() => void train()}>Train model</Button>
                {(task === "classification" || task === "regression") && (
                  <Button variant="secondary" loading={busy === "compare"} disabled={!!busy || !target} icon={GitCompare} onClick={() => void compare()}>Train & compare all algorithms</Button>
                )}
              </div>
            </Card>
          )}

          {comparison.length > 1 && (
            <Card icon={BarChart3} title="Model comparison" subtitle={`${comparison.length} models · ${primaryMetric({ task } as MLModel).label} on held-out data`}>
              <ChartBox height={260}>
                <ResponsiveContainer>
                  <BarChart data={comparison} margin={{ left: -10, right: 10, top: 10 }}>
                    <CartesianGrid stroke={c.grid} vertical={false} />
                    <XAxis dataKey="name" {...axis} interval={0} angle={-15} textAnchor="end" height={60} />
                    <YAxis {...axis} />
                    <Tooltip {...tooltip} formatter={(v: unknown) => num(v)} />
                    <Bar dataKey="value" name={primaryMetric({ task } as MLModel).label} radius={[6, 6, 0, 0]}>
                      {comparison.map((_, i) => <Cell key={i} fill={c.series[i % c.series.length]} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </ChartBox>
            </Card>
          )}

          <Card icon={BrainCircuit} title="Trained models" subtitle="Training history">
            {models.error && <ErrorBox message={models.error} />}
            {models.data?.filter((m) => m.task !== "forecast").length ? (
              <>
              <div className="space-y-2.5 md:hidden">
                {models.data.filter((m) => m.task !== "forecast").map((m) => {
                  const pm = primaryMetric(m);
                  return (
                    <div key={m.id} className="rounded-2xl border border-white/80 bg-white/50 p-3.5 dark:border-white/10 dark:bg-white/[.04]">
                      <div className="flex items-start justify-between gap-2">
                        <button className="min-w-0 text-left" onClick={() => void open(m)}>
                          <p className="truncate font-semibold">{m.name}</p>
                          <p className="muted text-xs">#{m.id} · {ALGO_LABELS[m.algorithm]} · {timeAgo(m.created_at)}</p>
                        </button>
                        <StatusBadge status={m.status} />
                      </div>
                      <div className="mt-2.5 flex items-center justify-between gap-2">
                        <span className="text-sm"><Badge tone="purple">{m.task}</Badge>{m.status === "ready" && <> <span className="muted ml-1 text-xs">{pm.label}</span> <b>{pm.value}</b></>}</span>
                        <span className="flex shrink-0">
                          <button className="btn-ghost !p-2" onClick={() => void open(m)} aria-label="View evaluation"><Eye className="h-4 w-4" /></button>
                          {can("analyst") && <button className="btn-ghost !p-2 hover:!text-rose-500" onClick={() => void removeModel(m)} aria-label="Delete model"><Trash2 className="h-4 w-4" /></button>}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
              <div className="hidden overflow-x-auto md:block">
                <table className="w-full min-w-[720px]">
                  <thead><tr className="border-b border-slate-200 dark:border-white/5">
                    {["Model", "Task", "Key metric", "Status", "Trained", ""].map((h) => <th key={h} className="table-head">{h}</th>)}
                  </tr></thead>
                  <tbody>
                    {models.data.filter((m) => m.task !== "forecast").map((m) => {
                      const pm = primaryMetric(m);
                      return (
                        <tr key={m.id} className="border-b border-slate-100 last:border-0 hover:bg-slate-50 dark:border-white/[.03] dark:hover:bg-white/[.02]">
                          <td className="table-cell"><button className="font-semibold hover:text-brand-600 dark:hover:text-brand-400" onClick={() => void open(m)}>{m.name}</button><p className="muted text-xs">#{m.id} · {ALGO_LABELS[m.algorithm]}</p></td>
                          <td className="table-cell"><Badge tone="purple">{m.task}</Badge></td>
                          <td className="table-cell text-sm">{m.status === "ready" ? <><span className="muted text-xs">{pm.label}</span> <b>{pm.value}</b></> : "-"}</td>
                          <td className="table-cell"><StatusBadge status={m.status} /></td>
                          <td className="table-cell muted text-xs">{timeAgo(m.created_at)}</td>
                          <td className="table-cell text-right">
                            <button className="btn-ghost !p-2" onClick={() => void open(m)} aria-label="View evaluation"><Eye className="h-4 w-4" /></button>
                            {can("analyst") && <button className="btn-ghost !p-2 hover:!text-rose-500" onClick={() => void removeModel(m)} aria-label="Delete model"><Trash2 className="h-4 w-4" /></button>}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              </>
            ) : <EmptyState icon={BrainCircuit} title="No models yet" description="Select a dataset and train your first model." />}
          </Card>
        </div>
      </div>

      <Modal open={!!detail} onClose={() => setDetail(null)} title={detail ? `${detail.name} - evaluation` : ""} wide>
        {detail && <ModelDetail model={detail} />}
      </Modal>
      <Modal open={preview && !!ds} onClose={() => setPreview(false)} title={`Preview - ${ds?.name}`} wide>
        {ds && (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead><tr>{Object.keys(ds.profile.preview[0] ?? {}).map((k) => <th key={k} className="table-head !px-2">{k}</th>)}</tr></thead>
              <tbody>{ds.profile.preview.map((r, i) => <tr key={i} className="border-t border-slate-100 dark:border-white/5">{Object.values(r).map((v, j) => <td key={j} className="px-2 py-1.5">{String(v ?? "")}</td>)}</tr>)}</tbody>
            </table>
          </div>
        )}
      </Modal>
    </div>
  );
}
