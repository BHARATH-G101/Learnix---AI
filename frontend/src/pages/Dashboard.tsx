import { Activity, BookOpen, Bot, BrainCircuit, FileCheck2, HeartPulse, LayoutDashboard, PieChart as PieIcon, TrendingUp, UploadCloud } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ActivityItem, HealthPanel } from "../components/ActivityItem";
import { ChartBox, ChartLegend, useAxisProps, useTooltipProps } from "../components/charts";
import { Card, EmptyState, ErrorBox, PageHeader, Skeleton, StatCard, Tabs } from "../components/ui";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { compact } from "../lib/format";
import { useAsync, useInterval } from "../lib/hooks";
import { useChartColors } from "../lib/theme";
import type { Activity as Act, Health } from "../lib/types";

interface DashboardData {
  totals: Record<string, number>;
  growth: { date: string; new_entries: number; total_entries: number; documents: number; trainings: number; predictions: number; nlp: number }[];
  categories: { name: string; count: number }[];
  sources: { name: string; count: number }[];
  model_tasks: { name: string; count: number }[];
  recent_activity: Act[];
  health: Health;
}

export default function Dashboard() {
  const { user } = useAuth();
  const [days, setDays] = useState<"14" | "30" | "90">("30");
  const { data, error, loading, reload } = useAsync(() => api.get<DashboardData>(`/dashboard${qs({ days })}`), [days]);
  useInterval(() => void reload(true), 20000);
  const c = useChartColors();
  const tooltip = useTooltipProps();
  const axis = useAxisProps();

  const t = data?.totals;
  const fmtDate = (d: string) => new Date(d).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  const empty = t && t.knowledge_entries === 0 && t.models_trained === 0;

  return (
    <div>
      <PageHeader icon={LayoutDashboard} title={`Welcome back, ${user?.full_name.split(" ")[0]}`}
                  description="A live overview of what Learnix AI has learned and how it is being used."
                  actions={<>
                    <Link to="/acquisition" className="btn-primary"><UploadCloud className="h-4 w-4" /> Add knowledge</Link>
                    <Link to="/assistant" className="btn-secondary"><Bot className="h-4 w-4" /> Ask the assistant</Link>
                  </>} />
      {error && <div className="mb-4"><ErrorBox message={error} onRetry={() => void reload()} /></div>}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-6 [&>*]:min-w-0">
        {loading && !t ? Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-[118px]" />) : t && <>
          <StatCard label="Knowledge entries" value={compact(t.knowledge_entries)} icon={BookOpen} tone="blue" hint={`${t.documents_total} sources`} />
          <StatCard label="Documents processed" value={compact(t.documents_processed)} icon={FileCheck2} tone="cyan" delay={0.04} hint="PDF, DOCX, TXT, CSV, JSON, text" />
          <StatCard label="Learning activities" value={compact(t.learning_activities)} icon={Activity} tone="purple" delay={0.08} hint={`${t.nlp_analyses} NLP analyses`} />
          <StatCard label="AI interactions" value={compact(t.ai_interactions)} icon={Bot} tone="green" delay={0.12}
                    hint={t.feedback_helpful + t.feedback_unhelpful ? `${Math.round((100 * t.feedback_helpful) / (t.feedback_helpful + t.feedback_unhelpful))}% rated helpful` : "No feedback yet"} />
          <StatCard label="Models trained" value={compact(t.models_trained)} icon={BrainCircuit} tone="amber" delay={0.16} hint="Evaluated on held-out data" />
          <StatCard label="Predictions made" value={compact(t.predictions_made)} icon={TrendingUp} tone="blue" delay={0.2} hint={`${t.prediction_runs} prediction runs`} />
        </>}
      </div>

      {empty && (
        <Card className="mt-6">
          <EmptyState icon={UploadCloud} title="Your knowledge base is empty"
                      description="Upload documents or paste text to start the learning process. Sample files are included in the project's samples/ folder."
                      action={<Link to="/acquisition" className="btn-primary">Start acquiring knowledge</Link>} />
        </Card>
      )}

      <div className="mt-6 grid gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2" icon={TrendingUp} title="Knowledge growth" subtitle="Cumulative knowledge entries indexed per day"
              action={<Tabs segmented value={days} onChange={setDays} tabs={[{ id: "14", label: "14d" }, { id: "30", label: "30d" }, { id: "90", label: "90d" }]} />}>
          {data ? (
            <ChartBox height={280}>
              <ResponsiveContainer>
                <AreaChart data={data.growth} margin={{ left: -10, right: 8, top: 8 }}>
                  <defs>
                    <linearGradient id="gGrowth" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor={c.primary} stopOpacity={0.5} />
                      <stop offset="100%" stopColor={c.primary} stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke={c.grid} vertical={false} />
                  <XAxis dataKey="date" tickFormatter={fmtDate} {...axis} minTickGap={24} />
                  <YAxis {...axis} allowDecimals={false} />
                  <Tooltip {...tooltip} labelFormatter={(l) => fmtDate(String(l))} />
                  <Area type="monotone" dataKey="total_entries" name="Total entries" stroke={c.primary} strokeWidth={2.5} fill="url(#gGrowth)" />
                  <Area type="monotone" dataKey="new_entries" name="New entries" stroke={c.secondary} strokeWidth={1.5} fill="transparent" />
                </AreaChart>
              </ResponsiveContainer>
            </ChartBox>
          ) : <Skeleton className="h-[280px]" />}
        </Card>

        <Card icon={PieIcon} title="Knowledge by category" subtitle="Automatic topic classification">
          {data && data.categories.length ? (
            <>
              <ChartBox height={200}>
                <ResponsiveContainer>
                  <PieChart>
                    <Pie data={data.categories} dataKey="count" nameKey="name" innerRadius={55} outerRadius={85} paddingAngle={3} stroke="none">
                      {data.categories.map((_, i) => <Cell key={i} fill={c.series[i % c.series.length]} />)}
                    </Pie>
                    <Tooltip {...tooltip} />
                  </PieChart>
                </ResponsiveContainer>
              </ChartBox>
              <div className="mt-3 space-y-1.5">
                {data.categories.slice(0, 6).map((cat, i) => (
                  <div key={cat.name} className="flex items-center justify-between text-sm">
                    <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: c.series[i % c.series.length] }} />{cat.name}</span>
                    <span className="muted font-medium">{cat.count}</span>
                  </div>
                ))}
              </div>
            </>
          ) : data ? <EmptyState icon={PieIcon} title="No categories yet" description="Categories appear as knowledge is acquired." /> : <Skeleton className="h-[260px]" />}
        </Card>
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2" icon={Activity} title="Learning activity" subtitle="Daily processing, training, prediction and NLP events"
              action={<ChartLegend items={[{ label: "Documents", color: c.series[0] }, { label: "Trainings", color: c.series[1] },
                                           { label: "Predictions", color: c.series[2] }, { label: "NLP", color: c.series[3] }]} />}>
          {data ? (
            <ChartBox height={240}>
              <ResponsiveContainer>
                <BarChart data={data.growth} margin={{ left: -10, right: 8, top: 8 }}>
                  <CartesianGrid stroke={c.grid} vertical={false} />
                  <XAxis dataKey="date" tickFormatter={fmtDate} {...axis} minTickGap={24} />
                  <YAxis {...axis} allowDecimals={false} />
                  <Tooltip {...tooltip} labelFormatter={(l) => fmtDate(String(l))} />
                  <Bar dataKey="documents" name="Documents" stackId="a" fill={c.series[0]} />
                  <Bar dataKey="trainings" name="Trainings" stackId="a" fill={c.series[1]} />
                  <Bar dataKey="predictions" name="Predictions" stackId="a" fill={c.series[2]} />
                  <Bar dataKey="nlp" name="NLP" stackId="a" fill={c.series[3]} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </ChartBox>
          ) : <Skeleton className="h-[240px]" />}
        </Card>

        <Card icon={HeartPulse} title="System health" subtitle={data ? `v${data.health.version} · up ${Math.floor(data.health.uptime_seconds / 60)} min` : undefined}>
          {data ? <HealthPanel h={data.health} /> : <Skeleton className="h-[240px]" />}
        </Card>
      </div>

      <Card className="mt-6" icon={Activity} title="Recent learning activity" action={<Link to="/activity" className="text-sm font-semibold text-brand-600 dark:text-brand-400 hover:underline">View all</Link>}>
        {data && data.recent_activity.length ? (
          <div className="grid divide-y divide-slate-100 dark:divide-white/5 md:grid-cols-2 md:divide-y-0 md:gap-x-8">
            {data.recent_activity.map((a) => <div key={a.id} className="border-slate-100 dark:border-white/5 md:border-b"><ActivityItem a={a} compact /></div>)}
          </div>
        ) : data ? <EmptyState icon={Activity} title="No activity yet" description="Activities appear as documents are processed and models are trained." /> : <Skeleton className="h-40" />}
      </Card>
    </div>
  );
}
