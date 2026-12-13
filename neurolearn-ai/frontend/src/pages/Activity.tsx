import clsx from "clsx";
import { Activity as ActivityIcon, Download, Info, ThumbsDown, ThumbsUp } from "lucide-react";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ACTIVITY_META, ActivityItem } from "../components/ActivityItem";
import { ChartBox, ChartLegend, useAxisProps, useTooltipProps } from "../components/charts";
import { Button, Card, EmptyState, ErrorBox, PageHeader, Spinner, StatCard } from "../components/ui";
import { api, download, qs } from "../lib/api";
import { useAsync, useInterval } from "../lib/hooks";
import { useChartColors } from "../lib/theme";
import { errMsg, useToast } from "../lib/toast";
import type { Activity } from "../lib/types";
import { Select } from "../components/Select";

interface ActivityPage { total: number; summary: Record<string, number>; items: Activity[] }
interface GrowthDay { date: string; new_entries: number; documents: number; trainings: number; predictions: number; nlp: number }
interface Dash { totals: Record<string, number>; growth: GrowthDay[] }

const PAGE = 25;

export default function ActivityPageView() {
  const toast = useToast();
  const c = useChartColors();
  const axis = useAxisProps();
  const tooltip = useTooltipProps();
  const [type, setType] = useState("");
  const [level, setLevel] = useState("");
  const [page, setPage] = useState(0);
  const [days, setDays] = useState(30);
  const list = useAsync(() => api.get<ActivityPage>(`/activity${qs({ type, level, limit: PAGE, offset: page * PAGE })}`), [type, level, page]);
  const dash = useAsync(() => api.get<Dash>(`/dashboard?days=${days}`), [days]);
  useInterval(() => { void list.reload(true); }, 15000);

  const t = dash.data?.totals;
  const helpful = t?.feedback_helpful ?? 0;
  const unhelpful = t?.feedback_unhelpful ?? 0;
  const series = [
    { key: "new_entries", label: "Knowledge entries", color: c.series[0] },
    { key: "documents", label: "Documents", color: c.series[1] },
    { key: "nlp", label: "NLP analyses", color: c.series[2] },
    { key: "trainings", label: "Model trainings", color: c.series[3] },
    { key: "predictions", label: "Prediction runs", color: c.series[4] },
  ];
  const exportReport = async (format: "pdf" | "csv") => {
    try { await download(`/reports/activity?format=${format}`); } catch (e) { toast.error("Export failed", errMsg(e)); }
  };
  const pages = Math.max(1, Math.ceil((list.data?.total ?? 0) / PAGE));

  return (
    <div>
      <PageHeader icon={ActivityIcon} title="Learning Activity" description="A transparent record of everything the system has learned, analysed and trained."
                  actions={<>
                    <Button variant="secondary" icon={Download} onClick={() => void exportReport("pdf")}>PDF</Button>
                    <Button variant="secondary" icon={Download} onClick={() => void exportReport("csv")}>CSV</Button>
                  </>} />

      <div className="mb-6 flex items-start gap-3 rounded-2xl border border-brand-500/20 bg-brand-500/5 p-4 text-sm">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-brand-600 dark:text-brand-400" />
        <div>
          <p className="font-semibold">How Learnix learns</p>
          <p className="muted mt-1">
            New documents and notes are cleaned, analysed, embedded and added to the knowledge base, so the assistant can retrieve them immediately.
            Machine-learning models learn only when you train or retrain them on a dataset. Chat feedback is stored to measure answer quality.
            The underlying language model's weights are <b>not</b> changed by conversations - continuous learning happens through the growing, indexed knowledge base.
          </p>
        </div>
      </div>

      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Total activities" value={t?.learning_activities ?? "-"} icon={ActivityIcon} />
        <StatCard label="Knowledge entries" value={t?.knowledge_entries ?? "-"} icon={ACTIVITY_META.knowledge_acquired.icon} tone="cyan" delay={0.05} />
        <StatCard label="Models trained" value={t?.models_trained ?? "-"} icon={ACTIVITY_META.model_trained.icon} tone="green" delay={0.1} />
        <StatCard label="Answer feedback" value={helpful + unhelpful ? `${Math.round((100 * helpful) / (helpful + unhelpful))}%` : "-"}
                  hint={`${helpful} helpful · ${unhelpful} not helpful`} icon={ThumbsUp} tone="purple" delay={0.15} />
      </div>

      <Card icon={ActivityIcon} title="Learning timeline" subtitle="Events per day"
            action={<Select className="input !w-auto !py-1.5 text-xs" value={days} onChange={(e) => setDays(Number(e.target.value))}>
              {[7, 30, 90].map((d) => <option key={d} value={d}>Last {d} days</option>)}</Select>}
            className="mb-6">
        {dash.error ? <ErrorBox message={dash.error} onRetry={() => void dash.reload()} /> : !dash.data ? <Spinner /> : (
          <>
            <ChartBox height={260}>
              <ResponsiveContainer>
                <BarChart data={dash.data.growth} margin={{ left: -20, right: 10, top: 10 }}>
                  <CartesianGrid stroke={c.grid} vertical={false} />
                  <XAxis dataKey="date" {...axis} tickFormatter={(d: string) => d.slice(5)} minTickGap={20} />
                  <YAxis {...axis} allowDecimals={false} />
                  <Tooltip {...tooltip} />
                  {series.map((s, i) => <Bar key={s.key} dataKey={s.key} name={s.label} stackId="a" fill={s.color} radius={i === series.length - 1 ? [4, 4, 0, 0] : undefined} />)}
                </BarChart>
              </ResponsiveContainer>
            </ChartBox>
            <ChartLegend items={series.map((s) => ({ label: s.label, color: s.color }))} />
          </>
        )}
      </Card>

      <Card icon={ActivityIcon} title="Activity log" subtitle={list.data ? `${list.data.total} events` : undefined}
            action={<Select className="input !w-auto !py-1.5 text-xs" value={level} onChange={(e) => { setLevel(e.target.value); setPage(0); }}>
              <option value="">All levels</option><option value="info">Info</option><option value="warning">Warnings</option><option value="error">Errors</option></Select>}>
        <div className="mb-3 flex flex-wrap gap-1.5">
          <FilterChip active={!type} onClick={() => { setType(""); setPage(0); }} label="All" />
          {Object.entries(ACTIVITY_META).map(([k, m]) => (
            <FilterChip key={k} active={type === k} onClick={() => { setType(k); setPage(0); }} label={m.label} count={list.data?.summary[k]} />
          ))}
        </div>
        {list.error && <ErrorBox message={list.error} onRetry={() => void list.reload()} />}
        {list.loading && !list.data ? <Spinner /> : list.data?.items.length ? (
          <>
            <div className="divide-y divide-slate-100 dark:divide-white/5">{list.data.items.map((a) => <ActivityItem key={a.id} a={a} />)}</div>
            {pages > 1 && (
              <div className="mt-4 flex items-center justify-between text-sm">
                <Button variant="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button>
                <span className="muted">Page {page + 1} of {pages}</span>
                <Button variant="ghost" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</Button>
              </div>
            )}
          </>
        ) : <EmptyState icon={unhelpful ? ThumbsDown : ActivityIcon} title="No activity matches" description="Upload knowledge, run an analysis or train a model to see events here." />}
      </Card>
    </div>
  );
}

function FilterChip({ active, label, count, onClick }: { active: boolean; label: string; count?: number; onClick: () => void }) {
  return (
    <button onClick={onClick} className={clsx("chip border transition", active ? "border-brand-500 bg-brand-500/10 text-brand-600 dark:text-brand-400" : "muted border-slate-200 hover:border-brand-500/40 dark:border-white/10")}>
      {label}{count != null && <span className="opacity-60">{count}</span>}
    </button>
  );
}
