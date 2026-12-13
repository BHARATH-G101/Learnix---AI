import { motion } from "framer-motion";
import { GitCompareArrows, History, Play, Sparkles, Wand2 } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartBox, useAxisProps, useTooltipProps } from "../components/charts";
import { Badge, Button, Card, EmptyState, MetricTile, PageHeader, Progress, Tabs } from "../components/ui";
import { api } from "../lib/api";
import { timeAgo } from "../lib/format";
import { useAsync } from "../lib/hooks";
import { errMsg, useToast } from "../lib/toast";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Result = Record<string, any>;

const SAMPLE = `Dr. Amina Khan, Chief Data Scientist at Horizon Analytics Ltd, announced on 14 March 2025 in London that the company will invest $4.2 million in renewable energy forecasting. The new machine learning platform predicts solar and wind output 48 hours ahead and reduced forecasting errors by 23% in pilot projects across Germany and Pakistan. "Accurate forecasts help grid operators cut costs and emissions," Khan said. However, the team warned that poor data quality remains a serious risk. Contact the press office at press@horizon-analytics.example for more details.`;

const LABEL_TONE: Record<string, "blue" | "purple" | "green" | "amber" | "cyan" | "red" | "gray"> = {
  PERSON: "blue", ORGANIZATION: "purple", LOCATION: "green", DATE: "amber", MONEY: "cyan", PERCENT: "cyan",
  EMAIL: "gray", URL: "gray", PHONE: "gray", MISC: "red", ORG: "purple", GPE: "green", LOC: "green",
};

function Highlighted({ text, entities }: { text: string; entities: { text: string; label: string; start: number; end: number }[] }) {
  const parts: ReactNode[] = [];
  let last = 0;
  [...entities].sort((a, b) => a.start - b.start).forEach((e, i) => {
    if (e.start < last) return;
    parts.push(text.slice(last, e.start));
    parts.push(
      <mark key={i} className="rounded bg-brand-500/15 px-1 text-inherit dark:bg-brand-500/25">
        {text.slice(e.start, e.end)}<sup className="ml-0.5 text-[9px] font-bold text-brand-600 dark:text-brand-400">{e.label}</sup>
      </mark>,
    );
    last = e.end;
  });
  parts.push(text.slice(last));
  return <p className="whitespace-pre-wrap text-sm leading-7">{parts}</p>;
}

export default function NLPAnalysis() {
  const toast = useToast();
  const tooltip = useTooltipProps();
  const axis = useAxisProps();
  const [text, setText] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<"overview" | "entities" | "keywords" | "summary" | "tokens">("overview");
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [sim, setSim] = useState<Result | null>(null);
  const history = useAsync(() => api.get<Result[]>("/nlp/history"), []);

  const run = async () => {
    if (text.trim().length < 3) { toast.warning("Enter some text to analyse"); return; }
    setBusy(true);
    try {
      const r = await api.post<Result>("/nlp/analyze", { text });
      setResult(r); setTab("overview");
      void history.reload(true);
    } catch (e) { toast.error("Analysis failed", errMsg(e)); } finally { setBusy(false); }
  };
  const compare = async () => {
    if (!a.trim() || !b.trim()) { toast.warning("Enter both texts"); return; }
    try { setSim(await api.post<Result>("/nlp/similarity", { text_a: a, text_b: b })); } catch (e) { toast.error("Comparison failed", errMsg(e)); }
  };
  const loadHistory = async (id: number) => {
    try {
      const h = await api.get<Result>(`/nlp/history/${id}`);
      setText(h.input_preview); setResult(h.result); setTab("overview");
    } catch (e) { toast.error("Could not load analysis", errMsg(e)); }
  };

  const st = result?.stats;
  const sentimentTone = result?.sentiment?.label === "positive" ? "green" : result?.sentiment?.label === "negative" ? "red" : "gray";

  return (
    <div>
      <PageHeader icon={Sparkles} title="NLP Analysis" description="Tokenization, preprocessing, named entities, keywords, topic classification, sentiment, similarity and summarization." />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3 [&>*]:min-w-0">
          {/* One grid: cards in the same row share a height on wide screens; phones keep Input -> Results -> Similarity -> Recent */}
          <Card className="flex flex-col xl:col-span-2 xl:row-start-1" title="Input text" action={<button className="btn-ghost !py-1.5 text-xs" onClick={() => setText(SAMPLE)}><Wand2 className="h-3.5 w-3.5" /> Load sample</button>}>
            <textarea className="input min-h-[180px] flex-1" value={text} onChange={(e) => setText(e.target.value)} placeholder="Paste any text - an article, a report, customer feedback..." aria-label="Text to analyse" />
            <div className="mt-3 flex items-center justify-between">
              <span className="muted text-xs">{text.trim().split(/\s+/).filter(Boolean).length} words · {text.length} characters</span>
              <Button loading={busy} icon={Play} onClick={() => void run()}>Analyse text</Button>
            </div>
          </Card>

          {result ? (
            <Card className="xl:col-span-2 xl:row-start-2" title="Analysis results" subtitle={`Processed in ${result.elapsed_ms ?? "-"} ms`}
                  action={<Tabs value={tab} onChange={setTab} tabs={[{ id: "overview", label: "Overview" }, { id: "entities", label: "Entities" }, { id: "keywords", label: "Keywords" }, { id: "summary", label: "Summary" }, { id: "tokens", label: "Tokens" }]} />}>
              <motion.div key={tab} initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                {tab === "overview" && st && (
                  <div className="space-y-5">
                    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                      <MetricTile label="Words" value={st.words} hint={`${st.unique_words} unique`} />
                      <MetricTile label="Sentences" value={st.sentences} hint={`${st.avg_sentence_length} words avg`} />
                      <MetricTile label="Lexical diversity" value={st.lexical_diversity} hint="unique / total words" />
                      <MetricTile label="Reading ease" value={st.flesch_reading_ease} hint="Flesch score (higher = easier)" />
                    </div>
                    <div className="grid gap-5 md:grid-cols-2">
                      <div>
                        <p className="label">Topic classification</p>
                        <div className="space-y-3">
                          {result.classification?.labels.map((l: Result) => (
                            <div key={l.label}>
                              <div className="mb-1 flex justify-between text-sm"><span>{l.label}</span><span className="muted">{(l.relative_score * 100).toFixed(0)}%</span></div>
                              <Progress value={l.relative_score} />
                            </div>
                          ))}
                        </div>
                        <p className="muted mt-2 text-[11px]">Hybrid of category-prototype similarity ({result.classification?.embedder}) and topic-vocabulary overlap; relative scores, not calibrated probabilities.</p>
                      </div>
                      <div>
                        <p className="label">Sentiment</p>
                        <div className="flex items-center gap-3">
                          <Badge tone={sentimentTone} className="!text-sm capitalize">{result.sentiment?.label}</Badge>
                          <span className="muted text-sm">score {result.sentiment?.score} · {result.sentiment?.positive_terms} positive / {result.sentiment?.negative_terms} negative terms</span>
                        </div>
                        <p className="label mt-5">Entity types</p>
                        <div className="flex flex-wrap gap-1.5">
                          {Object.entries(result.entities?.counts ?? {}).map(([k, v]) => <Badge key={k} tone={LABEL_TONE[k] ?? "gray"}>{k}: {String(v)}</Badge>)}
                        </div>
                      </div>
                    </div>
                  </div>
                )}
                {tab === "entities" && (
                  result.entities?.items.length ? (
                    <div className="space-y-4">
                      {result.text && <div className="rounded-xl bg-slate-50 p-4 dark:bg-white/[.03]"><Highlighted text={result.text} entities={result.entities.items} /></div>}
                      <div className="flex flex-wrap gap-1.5">{result.entities.items.map((e: Result, i: number) => <Badge key={i} tone={LABEL_TONE[e.label] ?? "gray"}>{e.text} <span className="opacity-60">· {e.label}</span></Badge>)}</div>
                      <p className="muted text-[11px]">Engine: {result.entities.engine}</p>
                    </div>
                  ) : <EmptyState icon={Sparkles} title="No entities found" />
                )}
                {tab === "keywords" && (
                  result.keywords?.length ? (
                    <ChartBox height={Math.max(220, result.keywords.length * 26)}>
                      <ResponsiveContainer>
                        <BarChart data={result.keywords} layout="vertical" margin={{ left: 10, right: 20 }}>
                          <XAxis type="number" domain={[0, 1]} {...axis} />
                          <YAxis type="category" dataKey="keyword" width={170} {...axis} />
                          <Tooltip {...tooltip} />
                          <Bar dataKey="score" radius={[0, 6, 6, 0]}>
                            {result.keywords.map((_: unknown, i: number) => <Cell key={i} fill={i < 3 ? "#B7791F" : "#E2BD55"} />)}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </ChartBox>
                  ) : <EmptyState icon={Sparkles} title="No keywords extracted" />
                )}
                {tab === "summary" && (
                  <div className="space-y-3">
                    <div className="rounded-xl border-l-4 border-brand-500 bg-brand-500/5 p-4 text-sm leading-relaxed">{result.summary?.summary}</div>
                    <p className="muted text-xs">Extractive TextRank summary · {(result.summary?.compression * 100).toFixed(0)}% of original length</p>
                  </div>
                )}
                {tab === "tokens" && result.preprocessing && (
                  <div className="space-y-4 text-sm">
                    {[["Tokens", result.preprocessing.tokens], ["After stop-word removal", result.preprocessing.content_tokens], ["Stems", result.preprocessing.stems]].map(([label, toks]) => (
                      <div key={label as string}>
                        <p className="label">{label as string} ({(toks as string[]).length})</p>
                        <div className="flex max-h-40 flex-wrap gap-1 overflow-y-auto">{(toks as string[]).map((t, i) => <code key={i} className="rounded bg-slate-100 px-1.5 py-0.5 text-xs dark:bg-white/5">{t}</code>)}</div>
                      </div>
                    ))}
                    <div><p className="label">Top terms</p><div className="flex flex-wrap gap-1.5">{result.preprocessing.top_terms.map((t: Result) => <Badge key={t.term}>{t.term} × {t.count}</Badge>)}</div></div>
                  </div>
                )}
                {tab === "tokens" && !result.preprocessing && <p className="muted text-sm">Token details are not stored in history - re-run the analysis to see them.</p>}
              </motion.div>
            </Card>
          ) : (
            <Card className="xl:col-span-2 xl:row-start-2"><EmptyState icon={Sparkles} title="Run an analysis" description="Results include entities, keywords, topic, sentiment, readability and an automatic summary." /></Card>
          )}

          <Card className="xl:col-start-3 xl:row-start-1" icon={GitCompareArrows} title="Semantic similarity" subtitle="Compare two texts">
            <div className="space-y-3">
              <textarea className="input min-h-[80px]" placeholder="Text A" value={a} onChange={(e) => setA(e.target.value)} aria-label="Text A" />
              <textarea className="input min-h-[80px]" placeholder="Text B" value={b} onChange={(e) => setB(e.target.value)} aria-label="Text B" />
              <Button variant="secondary" className="w-full" onClick={() => void compare()}>Compare</Button>
              {sim && (
                <div className="space-y-3 rounded-xl bg-slate-50 p-3 dark:bg-white/[.03]">
                  <div><div className="mb-1 flex justify-between text-sm"><span>Embedding cosine</span><b>{sim.cosine_similarity}</b></div><Progress value={sim.cosine_similarity} /></div>
                  <div><div className="mb-1 flex justify-between text-sm"><span>Word overlap (Jaccard)</span><b>{sim.jaccard_similarity}</b></div><Progress value={sim.jaccard_similarity} tone="green" /></div>
                  {sim.shared_terms.length > 0 && <p className="muted text-xs">Shared: {sim.shared_terms.join(", ")}</p>}
                  <p className="muted text-[11px]">{sim.embedder}{sim.semantic ? " (neural)" : " (lexical)"}</p>
                </div>
              )}
            </div>
          </Card>
          <Card className="xl:col-start-3 xl:row-start-2" icon={History} title="Recent analyses">
            {history.data?.length ? (
              <div className="divide-y divide-slate-100 dark:divide-white/5">
                {history.data.map((h) => (
                  <button key={h.id} className="block w-full py-2.5 text-left hover:text-brand-600 dark:hover:text-brand-400" onClick={() => void loadHistory(h.id)}>
                    <p className="line-clamp-2 text-sm">{h.preview}</p>
                    <p className="muted mt-1 text-[11px]">{timeAgo(h.created_at)} · {h.stats?.words} words · {h.top_label} · {h.sentiment}</p>
                  </button>
                ))}
              </div>
            ) : <p className="muted text-sm">No saved analyses yet.</p>}
          </Card>
      </div>
    </div>
  );
}
